"""Stateless shadow arbitration. This module grants no trading authority."""
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from .agent_contracts import (
    AgentObservation, CandidateSignal, EvaluationContext, StrategyEvaluation,
    stable_id, stable_json,
)
from .domain import stamp
from .readiness import Status


def _text(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError('expected a nonempty trimmed string')


def _time(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('decision time must be timezone aware')
    return value.astimezone(timezone.utc)


def _tuple(value, kind):
    if not isinstance(value, (tuple, list)) or any(not isinstance(x, kind) for x in value):
        raise ValueError(f'expected a sequence of {kind.__name__}')
    return tuple(value)


@dataclass(frozen=True)
class FeatureRequirement:
    agent: str
    feature: str
    units: str
    input_bases: tuple[str, ...]

    def __post_init__(self):
        for value in (self.agent, self.feature, self.units):
            _text(value)
        bases = _tuple(self.input_bases, str)
        if not bases or len(set(bases)) != len(bases):
            raise ValueError('requirements need unique explicit input bases')
        for value in bases:
            _text(value)
        object.__setattr__(self, 'input_bases', tuple(sorted(bases)))


@dataclass(frozen=True)
class CandidateRule:
    agent: str
    strategy: str
    priority: int
    correlation_group: str
    requirements: tuple[FeatureRequirement, ...] = ()

    def __post_init__(self):
        for value in (self.agent, self.strategy, self.correlation_group):
            _text(value)
        if type(self.priority) is not int or self.priority < 0:
            raise ValueError('priority must be a nonnegative integer')
        requirements = _tuple(self.requirements, FeatureRequirement)
        keys = [(r.agent, r.feature) for r in requirements]
        if len(set(keys)) != len(keys):
            raise ValueError('duplicate feature requirement')
        object.__setattr__(self, 'requirements', tuple(sorted(requirements, key=stable_json)))


@dataclass(frozen=True)
class DecisionPolicy:
    version: str
    rules: tuple[CandidateRule, ...]
    schema_version: int = 1
    mode: str = 'shadow_only'

    def __post_init__(self):
        _text(self.version)
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError('unsupported decision policy schema')
        if self.mode != 'shadow_only':
            raise ValueError('M4 policies are shadow-only')
        rules = _tuple(self.rules, CandidateRule)
        keys = [(r.agent, r.strategy) for r in rules]
        if not rules or len(set(keys)) != len(keys):
            raise ValueError('policy requires unique candidate rules')
        object.__setattr__(self, 'rules', tuple(sorted(rules, key=stable_json)))

    @property
    def policy_id(self):
        return stable_id('decision-policy', self)


def continuation_policy():
    """No new feature/score gates on the characterized legacy candidate."""
    return DecisionPolicy('legacy-continuation-shadow-v1', tuple(
        CandidateRule('continuation-strategy-agent-v1', name, 100, 'legacy-continuation')
        for name in ('VWAP continuation', 'Profile continuation', 'Footprint rejection')
    ))


@dataclass(frozen=True)
class ObservationBinding:
    agent: str
    context: EvaluationContext

    def __post_init__(self):
        _text(self.agent)
        if not isinstance(self.context, EvaluationContext):
            raise ValueError('binding requires an EvaluationContext')


class Disposition(str, Enum):
    SELECTED = 'selected'
    REJECTED = 'rejected'
    SUPPRESSED = 'suppressed'


@dataclass(frozen=True)
class CandidateDisposition:
    candidate: CandidateSignal
    disposition: Disposition
    reasons: tuple[str, ...]
    related_candidate_id: str | None = None

    def __post_init__(self):
        if not isinstance(self.candidate, CandidateSignal) or not isinstance(self.disposition, Disposition):
            raise ValueError('invalid candidate disposition schema')
        reasons = _tuple(self.reasons, str)
        for reason in reasons:
            _text(reason)
        if not reasons:
            raise ValueError('candidate disposition requires reasons')
        object.__setattr__(self, 'reasons', reasons)
        if self.related_candidate_id is not None:
            _text(self.related_candidate_id)


@dataclass(frozen=True)
class ObservationCheck:
    observation: AgentObservation
    reasons: tuple[str, ...]

    def __post_init__(self):
        if not isinstance(self.observation, AgentObservation):
            raise ValueError('check requires an AgentObservation')
        reasons = _tuple(self.reasons, str)
        for reason in reasons:
            _text(reason)
        object.__setattr__(self, 'reasons', reasons)


@dataclass(frozen=True)
class DecisionRecord:
    decision_id: str
    policy: DecisionPolicy
    context: EvaluationContext
    evaluated_at: datetime
    expires_at: datetime
    evaluations: tuple[StrategyEvaluation, ...]
    bindings: tuple[ObservationBinding, ...]
    observation_checks: tuple[ObservationCheck, ...]
    candidates: tuple[CandidateDisposition, ...]
    reasons: tuple[str, ...]
    selected_candidate_id: str | None
    schema_version: int = 1
    execution_authorized: bool = False
    risk_approved: bool = False

    def __post_init__(self):
        _text(self.decision_id)
        if not isinstance(self.policy, DecisionPolicy) or not isinstance(self.context, EvaluationContext):
            raise ValueError('invalid decision attribution')
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError('unsupported decision schema')
        if self.execution_authorized is not False or self.risk_approved is not False:
            raise ValueError('decisions cannot authorize execution or risk')
        for name, kind in (('evaluations', StrategyEvaluation), ('bindings', ObservationBinding),
                           ('observation_checks', ObservationCheck),
                           ('candidates', CandidateDisposition), ('reasons', str)):
            object.__setattr__(self, name, _tuple(getattr(self, name), kind))
        for reason in self.reasons:
            _text(reason)
        object.__setattr__(self, 'evaluated_at', _time(self.evaluated_at))
        object.__setattr__(self, 'expires_at', _time(self.expires_at))
        if self.expires_at > self.context.expires_at:
            raise ValueError('decision cannot outlive its context')
        chosen = [r.candidate.candidate_id for r in self.candidates
                  if r.disposition is Disposition.SELECTED]
        if chosen != ([] if self.selected_candidate_id is None else [self.selected_candidate_id]):
            raise ValueError('decision selection disagrees with candidate dispositions')
        if self.selected_candidate_id is not None and self.evaluated_at >= self.expires_at:
            raise ValueError('cannot select an expired candidate')
        if self.selected_candidate_id is not None:
            selected = next(r.candidate for r in self.candidates
                            if r.disposition is Disposition.SELECTED)
            if (self.evaluated_at < self.context.evaluated_at or selected.context != self.context
                    or not any(e.candidate == selected for e in self.evaluations)):
                raise ValueError('selection lacks matching available source evidence')

    @property
    def selected_candidate(self):
        return next((r.candidate for r in self.candidates
                     if r.disposition is Disposition.SELECTED), None)

    def usable_at(self, as_of):
        """Validity of this shadow proposal only; never execution permission."""
        return (self.selected_candidate_id is not None and
                self.evaluated_at <= _time(as_of) < self.expires_at)


def _duplicates(values):
    return len(values) != len(set(values))


def _context_reasons(context, anchor, as_of, expiry):
    reasons = []
    if (context.provider, context.contract_id) != (anchor.provider, anchor.contract_id):
        reasons.append('CONTRACT_OR_PROVIDER_MISMATCH')
    if context.event_time > anchor.event_time or context.evaluated_at > as_of:
        reasons.append('FUTURE_INPUT')
    if as_of >= min(context.expires_at, expiry):
        reasons.append('INPUT_EXPIRED')
    return reasons


def _empirical(value):
    # Inspect archived evidence as well as the consumer-facing context label.
    from collections.abc import Mapping
    if isinstance(value, Mapping):
        if (value.get('provider_verified') is False or value.get('trading_authorized') is False
                or value.get('observation_policy') is not None
                or value.get('mode') == 'shadow_research_only'):
            return True
        return any(_empirical(item) for item in value.values())
    if isinstance(value, (tuple, list)):
        return any(_empirical(item) for item in value)
    return False


class DecisionEngine:
    """Pure function boundary; source ownership and journaling stay with caller."""

    def evaluate(self, context, evaluations, *, evaluated_at, observations=(),
                 bindings=(), policy=None):
        if not isinstance(context, EvaluationContext):
            raise ValueError('decision requires an EvaluationContext')
        policy = continuation_policy() if policy is None else policy
        if not isinstance(policy, DecisionPolicy):
            raise ValueError('decision requires a DecisionPolicy')
        as_of = _time(evaluated_at)
        evaluations = tuple(sorted(_tuple(evaluations, StrategyEvaluation), key=stable_json))
        observations = tuple(sorted(_tuple(observations, AgentObservation), key=stable_json))
        bindings = tuple(sorted(_tuple(bindings, ObservationBinding), key=stable_json))
        rules = {(r.agent, r.strategy): r for r in policy.rules}
        required_agents = {r.agent for r in policy.rules}
        global_reasons = _context_reasons(context, context, as_of, context.expires_at)
        supplied_agents = {e.agent for e in evaluations}
        global_reasons.extend(f'MISSING_STRATEGY_AGENT:{a}' for a in sorted(required_agents - supplied_agents))
        global_reasons.extend(f'UNREGISTERED_STRATEGY_AGENT:{a}' for a in sorted(supplied_agents - required_agents))
        ids = [e.observation_id for e in evaluations] + [o.observation_id for o in observations]
        candidates = [e.candidate for e in evaluations if e.candidate is not None]
        if (_duplicates(ids) or _duplicates([e.agent for e in evaluations]) or
                _duplicates([o.agent for o in observations]) or
                _duplicates([b.agent for b in bindings]) or
                _duplicates([c.candidate_id for c in candidates])):
            global_reasons.append('AMBIGUOUS_DUPLICATE_INPUT')
        pins = {b.agent: b.context for b in bindings}
        checks = []
        for observation in observations:
            reasons = _context_reasons(observation.context, context, as_of, observation.expires_at)
            if pins.get(observation.agent) != observation.context:
                reasons.append('SOURCE_BINDING_MISMATCH')
            if observation.status is not Status.READY:
                reasons.append(f'OBSERVATION_NOT_READY:{observation.status.value}')
            if _duplicates([f.name for f in observation.features]):
                reasons.append('AMBIGUOUS_FEATURE')
            if _empirical(observation.source_payload) or 'empirical' in observation.context.input_basis.lower():
                reasons.append('EMPIRICAL_DIAGNOSTIC_ONLY')
            checks.append(ObservationCheck(observation, tuple(reasons)))
        by_agent = {check.observation.agent: check for check in checks}
        candidate_reasons = {}
        deadlines = [context.expires_at]
        for evaluation in evaluations:
            reasons = _context_reasons(evaluation.context, context, as_of, evaluation.expires_at)
            if evaluation.context != context:
                reasons.append('STRATEGY_CONTEXT_MISMATCH')
            if evaluation.status not in (Status.READY, Status.UNAVAILABLE):
                reasons.append(f'STRATEGY_NOT_READY:{evaluation.status.value}')
            if evaluation.status is Status.UNAVAILABLE and evaluation.reasons != ('LEGACY_SIGNAL_RETURNED_NONE',):
                reasons.append('STRATEGY_UNAVAILABLE')
            if evaluation.status is Status.READY and evaluation.candidate is None:
                reasons.append('READY_STRATEGY_WITHOUT_CANDIDATE')
            # A failed expected source could conceal an opposing candidate.
            global_reasons.extend(f'{r}:{evaluation.agent}' for r in reasons)
            deadlines.append(evaluation.expires_at)
            candidate = evaluation.candidate
            if candidate is None:
                continue
            rejected = []
            rule = rules.get((candidate.agent, candidate.signal.strategy))
            if rule is None:
                rejected.append('UNREGISTERED_STRATEGY')
            if stamp(candidate.signal.timestamp) != context.event_time:
                rejected.append('SIGNAL_TIME_MISMATCH')
            if candidate.context != evaluation.context or candidate.observation_id != evaluation.observation_id:
                rejected.append('CANDIDATE_ATTRIBUTION_MISMATCH')
            for requirement in rule.requirements if rule else ():
                check = by_agent.get(requirement.agent)
                label = f'{requirement.agent}:{requirement.feature}'
                if check is None:
                    rejected.append(f'MISSING_REQUIRED_OBSERVATION:{label}')
                    continue
                if check.reasons:
                    rejected.extend(f'{r}:{label}' for r in check.reasons)
                    continue
                observation = check.observation
                feature = next((f for f in observation.features if f.name == requirement.feature), None)
                if feature is None:
                    rejected.append(f'MISSING_REQUIRED_FEATURE:{label}')
                elif feature.status is not Status.READY:
                    rejected.append(f'FEATURE_NOT_READY:{label}:{feature.status.value}')
                elif feature.units != requirement.units:
                    rejected.append(f'FEATURE_UNITS_MISMATCH:{label}')
                if observation.context.input_basis not in requirement.input_bases:
                    rejected.append(f'INPUT_BASIS_MISMATCH:{label}')
                deadlines.append(observation.expires_at)
            # Conflicting payloads can reuse an ID in an invalid batch. Keep
            # their individual rejection evidence rather than overwriting it.
            candidate_reasons[stable_json(candidate)] = rejected

        global_reasons = tuple(sorted(set(global_reasons)))
        eligible = [c for c in candidates if not candidate_reasons[stable_json(c)]] if not global_reasons else []
        conflict = len({c.signal.side for c in eligible}) > 1
        rank = lambda c: (rules[(c.agent, c.signal.strategy)].priority, c.candidate_id)
        representatives = {}
        if not conflict:
            for candidate in sorted(eligible, key=rank):
                group = rules[(candidate.agent, candidate.signal.strategy)].correlation_group
                representatives.setdefault(group, candidate)
        winner = min(representatives.values(), key=rank) if representatives else None
        outcomes = []
        for candidate in sorted(candidates, key=lambda c: (c.candidate_id, stable_json(c))):
            rejected = tuple(candidate_reasons[stable_json(candidate)])
            related = None
            if global_reasons:
                disposition, reasons = Disposition.REJECTED, global_reasons + rejected
            elif rejected:
                disposition, reasons = Disposition.REJECTED, rejected
            elif conflict:
                disposition, reasons = Disposition.REJECTED, ('OPPOSING_ELIGIBLE_CANDIDATES',)
            elif candidate == winner:
                disposition, reasons = Disposition.SELECTED, ('SELECTED_BY_PRIORITY_AND_STABLE_ID',)
            else:
                group = rules[(candidate.agent, candidate.signal.strategy)].correlation_group
                representative = representatives[group]
                disposition = Disposition.SUPPRESSED
                if candidate != representative:
                    reasons, related = ('CORRELATED_CANDIDATE_SUPPRESSED',), representative.candidate_id
                else:
                    reasons, related = ('LOWER_PRIORITY_OR_STABLE_TIE',), winner.candidate_id
            outcomes.append(CandidateDisposition(candidate, disposition, reasons, related))
        reasons = global_reasons or (('OPPOSING_ELIGIBLE_CANDIDATES',) if conflict else
                  ('CANDIDATE_SELECTED_SHADOW_ONLY',) if winner else
                  ('NO_ELIGIBLE_CANDIDATE',) if candidates else ('NO_CANDIDATE',))
        values = dict(policy=policy, context=context, evaluated_at=as_of,
                      expires_at=min(deadlines), evaluations=evaluations, bindings=bindings,
                      observation_checks=tuple(checks), candidates=tuple(outcomes), reasons=reasons,
                      selected_candidate_id=winner.candidate_id if winner else None)
        return DecisionRecord(stable_id('decision', values), **values)
