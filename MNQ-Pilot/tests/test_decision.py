from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
import hashlib
from itertools import permutations
import json
import unittest

from pilot.agent_contracts import (
    AgentObservation, CandidateSignal, EvaluationContext, FeatureObservation,
    FrozenSignal, StrategyEvaluation, stable_json,
)
from pilot.agent_interfaces import (
    ContinuationStrategyAgent, OrderFlowAgent, RegimeAgent, TechnicalAgent, capture_market_frame,
)
from pilot.decision import (
    CandidateRule, DecisionEngine, DecisionPolicy, Disposition, FeatureRequirement,
    ObservationBinding, continuation_policy,
)
from pilot.domain import Config, trading_day
from pilot.feeds import demo_prints
from pilot.market import Market
from pilot.market_data import TradeEvent
from pilot.readiness import Status
from test_agent_interfaces import NOW, frame_for
import test_agent_interfaces as agent_fixtures


def context():
    event = TradeEvent('MNQZ6', 'c', 10, NOW, NOW, 100, 1, 1)
    return EvaluationContext.for_event(
        event, Config(), epoch_id='e', evaluated_at=NOW,
        expires_at=NOW + timedelta(seconds=10), input_basis='observed_trades',
        config_version='1', code_version='m4-tests')


def evaluation(agent='a', side=1, *, candidate_id=None, ctx=None, score=.7):
    ctx = context() if ctx is None else ctx
    signal = FrozenSignal('setup', side, 100, 99 if side == 1 else 101, score,
                          (), (), 'fixture', ctx.event_time.isoformat(),
                          'continuation', None, 0, {})
    candidate = CandidateSignal(candidate_id or agent, 'obs-' + agent, agent, ctx, signal)
    return StrategyEvaluation('obs-' + agent, agent, Status.READY, (), ctx,
                              ctx.expires_at, candidate, {})


def policy(*agents, groups=None, priorities=None, requirements=()):
    return DecisionPolicy('test-policy', tuple(
        CandidateRule(a, 'setup', (priorities or {}).get(a, 100),
                      (groups or {}).get(a, a), requirements)
        for a in agents))


def observation(*, ctx=None, status=Status.READY, feature_status=Status.READY,
                units='points', payload=None):
    ctx = context() if ctx is None else ctx
    feature = FeatureObservation('atr', feature_status,
                                 2 if feature_status is Status.READY else None,
                                 units, (), 'shared Market.atr')
    return AgentObservation('technical-obs', 'technical', status, (), ctx,
                            ctx.expires_at, (feature,), payload)


class DecisionTests(unittest.TestCase):
    def test_actual_technical_regime_and_orderflow_boundaries(self):
        _, frame, _ = frame_for(1)
        technical = TechnicalAgent().evaluate(frame)
        regime = RegimeAgent().evaluate(frame)
        strategy = ContinuationStrategyAgent().evaluate(frame)
        req = FeatureRequirement(technical.agent, 'atr', 'points', ('observed_trades',))
        p = DecisionPolicy('technical-shadow', (CandidateRule(strategy.agent,
            strategy.candidate.signal.strategy, 1, 'legacy', (req,)),))
        result = DecisionEngine().evaluate(frame.context, [strategy], evaluated_at=NOW,
            observations=[technical, regime], policy=p,
            bindings=[ObservationBinding(o.agent, o.context) for o in (technical, regime)])
        self.assertEqual(result.selected_candidate, strategy.candidate)
        missing_regime = replace(req, agent=regime.agent, feature='regime_classification', units='label')
        blocked = DecisionEngine().evaluate(frame.context, [strategy], evaluated_at=NOW,
            observations=[regime], bindings=[ObservationBinding(regime.agent, regime.context)],
            policy=replace(p, rules=(replace(p.rules[0], requirements=(missing_regime,)),)))
        self.assertIsNone(blocked.selected_candidate)

        metrics, ctx = agent_fixtures.OrderFlowAgentTests().strict_metrics()
        flow = OrderFlowAgent().evaluate(ctx, metrics)
        flow_req = FeatureRequirement(flow.agent, 'spread_ticks', 'ticks', (ctx.input_basis,))
        flow_eval = evaluation(ctx=ctx)
        joined = DecisionEngine().evaluate(ctx, [flow_eval], evaluated_at=NOW,
            observations=[flow], bindings=[ObservationBinding(flow.agent, ctx)],
            policy=policy('a', requirements=(flow_req,)))
        self.assertEqual(joined.selected_candidate, flow_eval.candidate)
        self.assertEqual(joined.expires_at, flow.expires_at)

    def run_decision(self, evaluations, **kwargs):
        return DecisionEngine().evaluate(context(), evaluations,
                                         evaluated_at=kwargs.pop('evaluated_at', NOW), **kwargs)

    def test_legacy_long_short_and_no_signal(self):
        for side in (1, -1, 0):
            _, frame, legacy = frame_for(side)
            result = DecisionEngine().evaluate(
                frame.context, [ContinuationStrategyAgent().evaluate(frame)], evaluated_at=NOW)
            if legacy is None:
                self.assertIsNone(result.selected_candidate)
                self.assertEqual(result.reasons, ('NO_CANDIDATE',))
            else:
                self.assertEqual(result.selected_candidate.signal, frame.signal)
                self.assertTrue(result.usable_at(NOW))
            self.assertFalse(result.execution_authorized)
            self.assertFalse(result.risk_approved)

    def test_priority_not_score_and_stable_tie(self):
        inputs = [evaluation('a', score=.01), evaluation('b', score=.99)]
        preferred = self.run_decision(inputs, policy=policy('a', 'b', priorities={'a': 1}))
        self.assertEqual(preferred.selected_candidate_id, 'a')
        tied = self.run_decision(inputs, policy=policy('a', 'b'))
        self.assertEqual(tied.selected_candidate_id, 'a')
        self.assertEqual(tied.candidates[1].related_candidate_id, 'a')
        changed = self.run_decision([replace(inputs[0], candidate=replace(
            inputs[0].candidate, signal=replace(inputs[0].candidate.signal, score=.99))), inputs[1]],
            policy=policy('a', 'b'))
        self.assertEqual(changed.selected_candidate_id, 'a')

    def test_opposing_signals_fail_closed_even_with_different_priorities(self):
        result = self.run_decision([evaluation('a'), evaluation('b', -1)],
                                   policy=policy('a', 'b', priorities={'b': 1}))
        self.assertIsNone(result.selected_candidate)
        self.assertEqual(result.reasons, ('OPPOSING_ELIGIBLE_CANDIDATES',))
        self.assertTrue(all(c.disposition is Disposition.REJECTED for c in result.candidates))

    def test_correlated_candidates_do_not_vote_and_retain_attribution(self):
        inputs = [evaluation(a) for a in ('a', 'b', 'c')]
        p = policy('a', 'b', 'c', groups={'a': 'same', 'b': 'same'}, priorities={'c': 1})
        result = self.run_decision(inputs, policy=p)
        self.assertEqual(result.selected_candidate_id, 'c')
        rows = {r.candidate.agent: r for r in result.candidates}
        self.assertEqual(rows['b'].reasons, ('CORRELATED_CANDIDATE_SUPPRESSED',))
        self.assertEqual(rows['b'].related_candidate_id, 'a')
        self.assertEqual({r.candidate for r in result.candidates}, {e.candidate for e in inputs})

    def test_correlation_cannot_hide_opposition(self):
        result = self.run_decision([evaluation('a'), evaluation('b', -1)],
            policy=policy('a', 'b', groups={'a': 'same', 'b': 'same'}))
        self.assertIsNone(result.selected_candidate)

    def test_input_permutations_and_policy_order_are_identical(self):
        inputs = [evaluation(a) for a in ('a', 'b', 'c')]
        p = policy('a', 'b', 'c')
        records = [self.run_decision(list(items), policy=p) for items in permutations(inputs)]
        self.assertTrue(all(r == records[0] for r in records))
        self.assertEqual(records[0], self.run_decision(inputs, policy=replace(p, rules=p.rules[::-1])))
        self.assertEqual(stable_json(records[0]), stable_json(records[-1]))

    def test_missing_strategy_blocks_batch_and_no_signal_is_distinct(self):
        p = policy('a', 'b')
        result = self.run_decision([evaluation()], policy=p)
        self.assertIn('MISSING_STRATEGY_AGENT:b', result.reasons)
        empty = replace(evaluation('b'), candidate=None, status=Status.UNAVAILABLE,
                        reasons=('LEGACY_SIGNAL_RETURNED_NONE',))
        result = self.run_decision([evaluation(), empty], policy=p)
        self.assertEqual(result.selected_candidate_id, 'a')

    def test_unready_strategy_can_conceal_conflict_so_blocks_batch(self):
        for status in (Status.STALE, Status.INVALID, Status.WARMING, Status.UNAVAILABLE):
            bad = replace(evaluation('b'), candidate=None, status=status, reasons=('NOT_AVAILABLE',))
            result = self.run_decision([evaluation(), bad], policy=policy('a', 'b'))
            self.assertIsNone(result.selected_candidate)

    def test_strategy_source_context_must_match_exactly(self):
        for field, value in (('connection_id', 'other'), ('epoch_id', 'other'),
                             ('receipt_watermark', 11), ('config_digest', 'f' * 64),
                             ('code_version', 'different'), ('input_basis', 'ohlc_approximation')):
            changed = replace(context(), **{field: value})
            result = self.run_decision([evaluation(ctx=changed)], policy=policy('a'))
            self.assertIsNone(result.selected_candidate)
            self.assertIn('STRATEGY_CONTEXT_MISMATCH:a', result.reasons)

    def test_expiry_and_future_cannot_be_refreshed(self):
        e = evaluation()
        for when in (NOW - timedelta(microseconds=1), e.expires_at, e.expires_at + timedelta(seconds=1)):
            self.assertIsNone(self.run_decision([e], policy=policy('a'), evaluated_at=when).selected_candidate)
        result = self.run_decision([e], policy=policy('a'))
        self.assertFalse(result.usable_at(result.expires_at))
        self.assertFalse(result.usable_at(NOW - timedelta(microseconds=1)))

    def test_duplicate_inputs_are_preserved_and_rejected(self):
        e = evaluation()
        result = self.run_decision([e, e], policy=policy('a'))
        self.assertEqual(len(result.evaluations), 2)
        self.assertEqual(len(result.candidates), 2)
        self.assertIn('AMBIGUOUS_DUPLICATE_INPUT', result.reasons)
        self.assertIsNone(result.selected_candidate)
        other = evaluation('b', candidate_id='a')
        self.assertIsNone(self.run_decision([e, other], policy=policy('a', 'b')).selected_candidate)
        other = replace(other, candidate=replace(other.candidate,
            signal=replace(other.candidate.signal, strategy='unapproved')))
        result = self.run_decision([e, other], policy=policy('a', 'b'))
        rows = {r.candidate.agent: r for r in result.candidates}
        self.assertNotIn('UNREGISTERED_STRATEGY', rows['a'].reasons)
        self.assertIn('UNREGISTERED_STRATEGY', rows['b'].reasons)

    def test_required_features_and_context_pin(self):
        requirement = FeatureRequirement('technical', 'atr', 'points', ('observed_trades',))
        p = policy('a', requirements=(requirement,))
        o = observation()
        good = self.run_decision([evaluation()], policy=p, observations=[o],
                                 bindings=[ObservationBinding('technical', o.context)])
        self.assertEqual(good.selected_candidate_id, 'a')
        for observations, bindings in (([], []), ([o], [])):
            result = self.run_decision([evaluation()], policy=p,
                                       observations=observations, bindings=bindings)
            self.assertIsNone(result.selected_candidate)

    def test_every_nonready_feature_fails_even_when_aggregate_is_ready(self):
        req = FeatureRequirement('technical', 'atr', 'points', ('observed_trades',))
        for status in (Status.WARMING, Status.STALE, Status.UNAVAILABLE, Status.INVALID):
            o = observation(feature_status=status)
            result = self.run_decision([evaluation()], policy=policy('a', requirements=(req,)),
                observations=[o], bindings=[ObservationBinding('technical', o.context)])
            self.assertIsNone(result.selected_candidate)
            self.assertIn(f'FEATURE_NOT_READY:technical:atr:{status.value}', result.candidates[0].reasons)

    def test_feature_units_basis_missing_and_ambiguous(self):
        req = FeatureRequirement('technical', 'atr', 'points', ('observed_trades',))
        original = observation()
        variants = [observation(units='ticks'), replace(original, features=()),
                    replace(original, features=original.features * 2),
                    observation(ctx=replace(context(), input_basis='ohlc_approximation'))]
        for o in variants:
            result = self.run_decision([evaluation()], policy=policy('a', requirements=(req,)),
                observations=[o], bindings=[ObservationBinding('technical', o.context)])
            self.assertIsNone(result.selected_candidate)

    def test_separate_socket_needs_explicit_pin_and_cannot_use_future_data(self):
        req = FeatureRequirement('technical', 'atr', 'points', ('observed_trades',))
        ctx = replace(context(), connection_id='other-socket', epoch_id='other-epoch', receipt_watermark=900)
        o = observation(ctx=ctx)
        p = policy('a', requirements=(req,))
        result = self.run_decision([evaluation()], policy=p, observations=[o],
                                   bindings=[ObservationBinding('technical', ctx)])
        self.assertIsNotNone(result.selected_candidate)
        for changed in (replace(ctx, contract_id='OTHER'), replace(ctx, provider='OTHER'),
                        replace(ctx, event_time=NOW + timedelta(seconds=1),
                                received_at=NOW + timedelta(seconds=1), evaluated_at=NOW + timedelta(seconds=1))):
            o = observation(ctx=changed)
            result = self.run_decision([evaluation()], policy=p, observations=[o],
                bindings=[ObservationBinding('technical', changed)], evaluated_at=NOW + timedelta(seconds=2))
            self.assertIsNone(result.selected_candidate)

    def test_required_observation_expiry_shortens_decision(self):
        o = replace(observation(), expires_at=NOW + timedelta(seconds=2))
        req = FeatureRequirement('technical', 'atr', 'points', ('observed_trades',))
        args = dict(policy=policy('a', requirements=(req,)), observations=[o],
                    bindings=[ObservationBinding('technical', o.context)])
        result = self.run_decision([evaluation()], **args)
        self.assertEqual(result.expires_at, o.expires_at)
        self.assertIsNone(self.run_decision([evaluation()], evaluated_at=o.expires_at, **args).selected_candidate)

    def test_empirical_evidence_diagnostic_only(self):
        o = observation(payload={'evidence': {'provider_verified': False,
                                              'trading_authorized': False, 'snapshot_complete': False}})
        args = dict(observations=[o], bindings=[ObservationBinding('technical', o.context)])
        optional = self.run_decision([evaluation()], policy=policy('a'), **args)
        self.assertIsNotNone(optional.selected_candidate)
        self.assertIn('EMPIRICAL_DIAGNOSTIC_ONLY', optional.observation_checks[0].reasons)
        self.assertFalse(optional.observation_checks[0].observation.source_payload['evidence']['provider_verified'])
        req = FeatureRequirement('technical', 'atr', 'points', ('observed_trades',))
        required = self.run_decision([evaluation()], policy=policy('a', requirements=(req,)), **args)
        self.assertIsNone(required.selected_candidate)

    def test_optional_bad_observation_does_not_change_legacy_selection(self):
        o = observation(ctx=replace(context(), contract_id='OTHER'))
        result = self.run_decision([evaluation()], policy=policy('a'), observations=[o])
        self.assertEqual(result.selected_candidate_id, 'a')
        self.assertIn('CONTRACT_OR_PROVIDER_MISMATCH', result.observation_checks[0].reasons)

    def test_unregistered_strategy_and_agent_are_explicit(self):
        wrong = replace(evaluation(), candidate=replace(evaluation().candidate,
                        signal=replace(evaluation().candidate.signal, strategy='unapproved')))
        result = self.run_decision([wrong], policy=policy('a'))
        self.assertEqual(result.candidates[0].reasons, ('UNREGISTERED_STRATEGY',))
        result = self.run_decision([evaluation('b')], policy=policy('a'))
        self.assertIn('UNREGISTERED_STRATEGY_AGENT:b', result.reasons)

    def test_policy_digest_changes_and_records_are_deeply_immutable(self):
        rules = [CandidateRule('a', 'setup', 1, 'a')]
        p = DecisionPolicy('v1', rules)
        rules.clear()
        result = self.run_decision([evaluation()], policy=p)
        self.assertEqual(len(p.rules), 1)
        with self.assertRaises(FrozenInstanceError):
            result.reasons = ()
        with self.assertRaises(ValueError):
            replace(result, execution_authorized=True)
        with self.assertRaises(ValueError):
            replace(result, expires_at=result.context.expires_at + timedelta(seconds=1))
        with self.assertRaises(ValueError):
            replace(result, evaluations=())
        with self.assertRaises(ValueError):
            replace(p, mode='live')
        self.assertNotEqual(p.policy_id, replace(p, version='v2').policy_id)
        self.assertNotEqual(result.decision_id, self.run_decision(
            [evaluation()], policy=replace(p, version='v2')).decision_id)

    def test_malformed_policy_and_input_are_rejected(self):
        with self.assertRaises(ValueError):
            DecisionPolicy('1', [])
        with self.assertRaises(ValueError):
            DecisionPolicy('1', [CandidateRule('a', 's', 1, 'a')] * 2)
        with self.assertRaises(ValueError):
            CandidateRule('a', 's', True, 'a')
        with self.assertRaises(ValueError):
            FeatureRequirement('a', 'atr', 'points', ())
        with self.assertRaises(ValueError):
            self.run_decision([object()])
        with self.assertRaises(ValueError):
            self.run_decision([], evaluated_at=NOW.replace(tzinfo=None))

    def test_nonempty_demo_m3_m4_golden_parity(self):
        market = Market(Config())
        engine = DecisionEngine()
        signals = []
        frames = 0
        for sequence, trade in enumerate(demo_prints(), 1):
            if market.update(trade) is None:
                continue
            event = TradeEvent('MNQ-DEMO', 'demo', sequence, trade.timestamp,
                               trade.timestamp, trade.price, trade.volume, trade.side)
            ctx = EvaluationContext.for_event(
                event, market.cfg, epoch_id=trading_day(trade.timestamp),
                evaluated_at=trade.timestamp, expires_at=trade.timestamp + timedelta(seconds=10),
                input_basis='synthetic_demo_trades', config_version='1', code_version='m4-tests')
            frame = capture_market_frame(market, event, ctx)
            evaluation = ContinuationStrategyAgent().evaluate(frame)
            result = engine.evaluate(ctx, [evaluation], evaluated_at=trade.timestamp)
            frames += 1
            self.assertEqual(result.selected_candidate, evaluation.candidate)
            if result.selected_candidate:
                signals.append(result.selected_candidate.signal.to_dict())
        self.assertEqual((frames, len(signals)), (1347, 140))
        digest = hashlib.sha256(json.dumps(signals, sort_keys=True, separators=(',', ':'),
                                           allow_nan=False).encode()).hexdigest()
        self.assertEqual(digest, '028dc43b878d6d949ab27a3b90b7dccf1c301b65991304bbbc37bead8c474f20')


if __name__ == '__main__':
    unittest.main()
