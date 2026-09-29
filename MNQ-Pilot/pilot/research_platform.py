"""Offline M6 candidate research. No broker transport or production activation."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import statistics

from .domain import POINT, Config, stamp
from .engine import Engine
from .feeds import read_events
from .journal import Journal
from .market import Market
from .market_data import TradeEvent
from .research import FEATURES
from .scalps import PROFILES
from .sessions import paper_config


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def source_manifest():
    """Hash every Python owner, including extracted risk and paper execution."""
    root = Path(__file__).parent
    result = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(root.glob('*.py'))}
    for name in ('run_research.py', 'validate_research.py'):
        path = root.parent/'tools'/name
        result[f'tools/{name}'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def file_digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


@dataclass(frozen=True)
class ResearchPolicy:
    session: str = 'ny'
    strategy: str = 'continuation'
    scalp_profile: str = 'baseline'
    horizon_seconds: int = 3600
    max_events: int = 2_000_000
    max_candidates: int = 20_000
    max_active_trials: int = 256

    def __post_init__(self):
        if self.session not in ('ny', 'all', 'asia', 'london'):
            raise ValueError('Unknown research session')
        if self.strategy not in ('continuation', 'scalp', 'mixed'):
            raise ValueError('Unknown research strategy')
        if self.scalp_profile not in PROFILES:
            raise ValueError('Unknown predeclared scalp profile')
        for name in ('horizon_seconds', 'max_events', 'max_candidates', 'max_active_trials'):
            if type(getattr(self, name)) is not int or getattr(self, name) <= 0:
                raise ValueError(f'{name} must be a positive integer')


@dataclass(frozen=True)
class CandidateObservation:
    """Immutable detached JSON value; callers receive copies, never mutable state."""
    candidate_id: str
    evidence_json: str

    @classmethod
    def capture(cls, payload):
        candidate_id = digest(payload)
        return cls(candidate_id, canonical({**payload, 'candidate_id': candidate_id}))

    def to_dict(self):
        return json.loads(self.evidence_json)


class ResearchEngine(Engine):
    """Explicit offline policy; keep all legacy paper arithmetic and lifecycle."""
    def __init__(self, cfg, independent):
        self._independent = independent
        super().__init__(cfg, Journal(':memory:'), source='m6_offline')
        self.armed = True

    @property
    def independent_trials(self):
        return self._independent

    def scan(self, ts):
        # Only the shared candidate collector dispatches; never rescan here.
        pass

    def offer(self, signal, candidate_id):
        block = self.entry_block(stamp(signal.timestamp))
        if not block and signal.setup_context.get('quality_rejection'):
            block = 'Quality filter: ' + signal.setup_context['quality_rejection']
        plan, reason = (None, block) if block else self.plan_signal(signal)
        status = 'blocked' if block else 'accepted' if plan else 'rejected'
        decision_id = self.journal.decision(asdict(signal), status, reason)
        if plan:
            plan['decision_id'] = decision_id
            plan['candidate_id'] = candidate_id
            self.pending = plan
        return status, reason

    def close(self):
        self.journal.close()

    def fill_entry(self, plan, p):
        # Scalp repricing rebuilds the plan in the shared owner; retain its link.
        plan['candidate_id'] = plan.get('candidate_id') or (self.pending or {}).get('candidate_id')
        super().fill_entry(plan, p)


class Trial:
    def __init__(self, candidate_id, observed_at, engine, horizon_seconds, owned=False):
        self.candidate_id = candidate_id
        self.observed_at = observed_at
        self.engine = engine
        self.owned = owned
        self.horizon_seconds = horizon_seconds
        self.mae = self.mfe = 0.0
        self.entry = self.opened = self.initial_risk = None
        self.decision_id = (engine.pending or {}).get('decision_id')

    def observe(self, p):
        pos = self.engine.position
        if pos is None:
            return
        if self.entry is None:
            self.entry, self.opened, self.initial_risk = pos['entry'], pos['opened'], pos['risk']
        excursion = (p.price-self.entry)*pos['side']
        self.mae = min(self.mae, excursion)
        self.mfe = max(self.mfe, excursion)

    def advance(self, p):
        self.observe(p)  # Include the exit-trigger print before Engine closes it.
        self.engine.on_print(p)
        self.observe(p)  # Include the fill print, with modeled entry slippage.
        if self.opened and self.engine.position:
            if (p.timestamp-stamp(self.opened)).total_seconds() >= self.horizon_seconds:
                self.engine.close_all(p.price, p.timestamp, 'M6 declared holding horizon')

    def outcome(self, end, status=None, reason=None):
        trade = self.engine.last_completed
        if trade and trade.get('candidate_id') != self.candidate_id:
            trade = None
        decisions = self.engine.journal.decisions()
        decision = next((d for d in decisions if d['id'] == self.decision_id), None)
        if decision is None and decisions:
            decision = decisions[0]
        closed = status is None and trade is not None
        status = status or ('closed' if closed else 'unfilled')
        reason = reason or (trade['fills'][-1]['reason'] if closed else
                            decision['reason'] if decision else 'No eligible fill')
        return {
            'candidate_id': self.candidate_id, 'observed_at': self.observed_at,
            'outcome_end': trade['closed'] if closed else end.isoformat(),
            'status': status, 'reason': reason, 'opened': self.opened,
            'net': trade['net'] if closed else None,
            'fees': trade['fees'] if closed else None,
            'quantity': trade['quantity'] if closed else None,
            'initial_risk': self.initial_risk,
            'r_multiple': trade['net']/self.initial_risk if closed and self.initial_risk else None,
            'mae_points': self.mae if self.entry is not None else None,
            'mfe_points': self.mfe if self.entry is not None else None,
            'excursion_basis': 'observed_trade_price_not_executable_quote',
            'fills': deepcopy(trade['fills']) if closed else [],
        }


def distribution(outcomes):
    closed = [x for x in outcomes if x['status'] == 'closed']
    nets = [x['net'] for x in closed]
    gains, losses = sum(max(0, n) for n in nets), -sum(min(0, n) for n in nets)
    rs = [x['r_multiple'] for x in closed if x['r_multiple'] is not None]
    return {
        'counts': dict(sorted(Counter(x['status'] for x in outcomes).items())),
        'closed_samples': len(closed), 'net_expectancy': statistics.mean(nets) if nets else None,
        'profit_factor': gains/losses if losses else None,
        'average_r': statistics.mean(rs) if rs else None,
        'net_sample_stdev': statistics.stdev(nets) if len(nets)>1 else None,
        'fees': sum(x['fees'] for x in closed),
        'uncertainty': 'Descriptive only; overlapping trials and repeat datasets are dependent. No IID confidence claim.',
    }


def evaluate(events, cfg, policy=ResearchPolicy(), *, candidate_sink=None, outcome_sink=None):
    """Consume once. Caller must register immutable dataset/config before this call.

    Sinks append observations before outcomes. Exceptions must be recorded as run
    failures by the caller; this function never opens a runtime database.
    """
    cfg = paper_config(deepcopy(cfg).validate(), policy.session, policy.strategy)
    cfg.scalp_profile = policy.scalp_profile
    market = Market(cfg)
    account = ResearchEngine(cfg, False)
    active, observations, outcomes = [], [], []
    account_trial = None
    account_valid = True
    previous = None
    identity = None
    sequences = {}
    event_hash = hashlib.sha256()
    equity, peak, drawdown = [], cfg.starting_balance, 0.0
    gaps = []

    def record(trial, end, mode, status=None, reason=None):
        result = trial.outcome(end, status, reason)
        result['mode'] = mode
        result['outcome_available_at'] = event.received_at.isoformat()
        outcomes.append(result)
        if outcome_sink:
            outcome_sink(trial.candidate_id, mode, result)
        if trial.owned:
            trial.engine.close()

    try:
        for index, event in enumerate(events, 1):
            if index > policy.max_events:
                raise ValueError('Research event bound exceeded; run incomplete')
            if not isinstance(event, TradeEvent):
                raise ValueError('M6 requires identified trade prints; unknown provenance/OHLC unsupported')
            current_identity = (event.provider, event.contract_id, event.schema_version)
            if identity and current_identity != identity:
                raise ValueError('Mixed recording identity')
            identity = current_identity
            if event.received_at < event.timestamp:
                raise ValueError('Receipt predates event; clock integrity unresolved')
            if previous and (event.timestamp < previous.timestamp or event.received_at < previous.received_at):
                raise ValueError('Out-of-order event/receipt time')
            if event.sequence <= sequences.get(event.connection_id, 0):
                raise ValueError('Duplicate/out-of-order receipt identity')
            if previous and event.connection_id != previous.connection_id and event.connection_id in sequences:
                raise ValueError('Obsolete connection epoch')
            gap = previous and (event.connection_id != previous.connection_id or
                                event.sequence != previous.sequence+1 or
                                (event.timestamp-previous.timestamp).total_seconds() > cfg.stale_seconds)
            sequences[event.connection_id] = event.sequence
            event_hash.update((canonical(event.metadata())+'\n').encode())
            p = event.to_print()
            if gap:
                gaps.append({'after': previous.metadata()['event_id'], 'before': event.metadata()['event_id']})
                for trial in active:
                    record(trial, previous.timestamp, 'research_independent', 'censored', 'Data continuity gap')
                active.clear()
                if account_trial:
                    record(account_trial, previous.timestamp, 'account_simulation', 'censored', 'Data continuity gap')
                    # A missing interval could have filled a pending hypothetical
                    # entry too; neither exposure nor no-fill can be established.
                    account_valid = False
                    account.cancel_pending('Data continuity gap')
                    account_trial = None
                market = Market(cfg)
                account.market = Market(cfg)
            if account_valid:
                if account_trial:
                    account_trial.advance(p)
                    if not account.position and not account.pending:
                        record(account_trial, p.timestamp, 'account_simulation')
                        account_trial = None
                else:
                    account.on_print(p)
                mark = account.balance+account.unrealized(p.price)
                peak = max(peak, mark)
                drawdown = max(drawdown, peak-mark)
                equity.append({'timestamp': p.timestamp.isoformat(), 'equity': mark})
            for trial in list(active):
                trial.advance(p)
                if not trial.engine.position and not trial.engine.pending:
                    record(trial, p.timestamp, 'research_independent')
                    active.remove(trial)
            closed = market.update(p)
            if closed:
                for ordinal, signal in enumerate(market.signals(cfg)):
                    if len(observations) >= policy.max_candidates:
                        raise ValueError('Research candidate bound exceeded; run incomplete')
                    payload = {
                        'schema_version': 1, 'observed_at': p.timestamp.isoformat(),
                        'available_at': event.received_at.isoformat(), 'event': event.metadata(),
                        'signal': asdict(signal), 'features': list(signal.features),
                        'feature_schema': {'version': 1, 'names': FEATURES,
                                           'units': ['ratio', 'fraction', 'ratio', 'ATR_multiple',
                                                     'fraction', 'log1p_contracts', 'index_points']},
                        'readiness': market.feature_readiness(p.timestamp),
                        'session': policy.session, 'regime': 'unavailable',
                        'config_sha256': digest(asdict(cfg)), 'ordinal': ordinal,
                    }
                    observation = CandidateObservation.capture(payload)
                    candidate_id = observation.candidate_id
                    payload = observation.to_dict()
                    observations.append(payload)
                    if candidate_sink:
                        candidate_sink(candidate_id, observation.to_dict())
                    independent = ResearchEngine(cfg, True)
                    independent.market = deepcopy(market)
                    independent.rollover(p)
                    independent.last_timestamp = p.timestamp
                    trial = Trial(candidate_id, payload['observed_at'], independent, policy.horizon_seconds, True)
                    try:
                        status, reason = independent.offer(signal, candidate_id)
                        trial.decision_id = (independent.pending or {}).get('decision_id')
                        if status == 'accepted':
                            if len(active) >= policy.max_active_trials:
                                raise ValueError('Research overlap bound exceeded; run incomplete')
                            active.append(trial)
                        else:
                            record(trial, p.timestamp, 'research_independent', 'candidate_rejected', reason)
                    except BaseException:
                        independent.close()
                        raise
                    if not account_valid:
                        excluded = Trial(candidate_id, payload['observed_at'], account, policy.horizon_seconds)
                        record(excluded, p.timestamp, 'account_simulation', 'portfolio_excluded', 'Account invalid after censored exposure or intent')
                    else:
                        status, reason = account.offer(signal, candidate_id)
                        offered = Trial(candidate_id, payload['observed_at'], account, policy.horizon_seconds)
                        if status == 'accepted':
                            account_trial = offered
                        else:
                            record(offered, p.timestamp, 'account_simulation', 'portfolio_excluded', reason)
            previous = event
        if previous is None:
            raise ValueError('Empty recording')
        for trial in active:
            record(trial, previous.timestamp, 'research_independent', 'censored' if trial.engine.position else 'unfilled', 'End of recording')
        active.clear()
        if account_trial:
            record(account_trial, previous.timestamp, 'account_simulation', 'censored' if account.position else 'unfilled', 'End of recording')
            if account.position:
                account_valid = False
        by_mode = {mode: [o for o in outcomes if o['mode'] == mode]
                   for mode in ('research_independent', 'account_simulation')}
        independent_metrics = distribution(by_mode['research_independent'])
        account_metrics = distribution(by_mode['account_simulation'])
        account_metrics.update(valid=account_valid, equity_curve=equity if account_valid else None,
                               max_drawdown=drawdown if account_valid else None,
                               net=account.balance-cfg.starting_balance if account_valid else None)
        candidate_strategies = {c['candidate_id']: c['signal']['strategy'] for c in observations}
        strategy_metrics = {name: distribution([o for o in by_mode['research_independent']
                                               if candidate_strategies[o['candidate_id']] == name])
                            for name in sorted(set(candidate_strategies.values()))}
        return {'schema_version': 1, 'status': 'offline_research_only',
                'event_count': index, 'events_sha256': event_hash.hexdigest(),
                'identity': list(identity), 'policy': asdict(policy), 'config': asdict(cfg),
                'costs': {'commission_rt_per_contract': cfg.commission_rt, 'slippage_ticks': cfg.slippage_ticks,
                          'fill_policy': 'existing paper trade-through / next-print; no queue or BBO evidence',
                          'account_rules_version': 'baseline-config-v1-not-complete-provider-program'},
                'candidates': observations, 'outcomes': outcomes, 'gaps': gaps,
                'metrics': {'research_independent': independent_metrics, 'account_simulation': account_metrics},
                'strata': {'session': policy.session, 'regime': 'unavailable', 'strategy': strategy_metrics},
                'limitations': ['Trade-price excursions are not executable bid/ask MAE/MFE.',
                                'Receipt continuity is local evidence, not exchange completeness.',
                                'Readiness is archived diagnostically; existing signal gates are preserved.',
                                'Synthetic fixtures and repeated recordings do not establish profitability.',
                                'No automatic promotion or broker execution.']}
    finally:
        for trial in active:
            trial.engine.close()
        account.close()


def run_recording(path, store, cfg=None, policy=ResearchPolicy()):
    """Register reproducible offline evidence and retain failed evaluation runs."""
    path = Path(path)
    cfg = cfg or Config()
    before = file_digest(path)
    definition = {'schema_version': 1, 'policy': asdict(policy), 'config': asdict(cfg),
                  'sources': source_manifest(), 'evaluation_modes': ['research_independent', 'account_simulation']}
    experiment_id = store.register_experiment(definition)
    run_id = store.start_run(experiment_id, {'file_sha256': before, 'format': 'identified_trade_csv_v1'})
    try:
        report = evaluate(read_events(path), cfg, policy,
                          candidate_sink=lambda cid, data: store.append_candidate(run_id, cid, data),
                          outcome_sink=lambda cid, mode, data: store.append_outcome(run_id, cid, mode, data))
        if file_digest(path) != before:
            raise ValueError('Recording changed during evaluation')
        report['experiment_id'] = experiment_id
        report['dataset_sha256'] = before
        report['report_sha256'] = digest(report)
        store.finish_run(run_id, 'succeeded', {'report_sha256': report['report_sha256'], 'metrics': report['metrics']})
        return run_id, report
    except Exception as exc:
        store.finish_run(run_id, 'failed', {'error_type': type(exc).__name__,
                                          'reason': 'Offline evaluation failed; input/bounds/integrity require review'})
        raise


def validation_rows(report):
    """Join immutable features/labels using receipt availability for split cutoffs."""
    candidates = {c['candidate_id']: c for c in report['candidates']}
    return [{**deepcopy(outcome), 'market_observed_at': outcome['observed_at'],
             'observed_at': candidates[outcome['candidate_id']]['available_at'],
             'outcome_end': outcome['outcome_available_at'],
             'features': deepcopy(candidates[outcome['candidate_id']]['features'])}
            for outcome in report['outcomes'] if outcome['mode'] == 'research_independent']
