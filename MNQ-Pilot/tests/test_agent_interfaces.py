from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import unittest
from unittest.mock import patch

from pilot.agent_contracts import EvaluationContext
from pilot.agent_interfaces import (
    ContinuationStrategyAgent, OrderFlowAgent, RegimeAgent, TechnicalAgent,
    capture_market_frame,
)
from pilot.backtest import CandleMarket
from pilot.depth_contracts import (
    BookLevel, DepthCapabilityEvidence, DepthEnvelope, DepthScope, DepthSnapshot,
)
from pilot.domain import Config, trading_day
from pilot.empirical_depth import EmpiricalDepthObserver
from pilot.feeds import demo_prints
from pilot.market import Bar, Market
from pilot.market_data import TradeEvent
from pilot.order_flow import (
    BookOrderFlowMetrics, ProjectXTradeFlowAccumulator, book_order_flow_metrics,
)
from pilot.projectx_depth import SubscriptionPhase
from pilot.readiness import Status


NOW = datetime(2026, 9, 28, 18, tzinfo=timezone.utc)


def readiness(status='ready', basis='observed_trades'):
    names = (
        'atr', 'session_vwap', 'vwap_slope', 'ema5', 'ema9', 'current_profile',
        'previous_day_poc', 'previous_day_vah', 'previous_day_val',
        'previous_week_poc', 'previous_week_vah', 'previous_week_val',
        'week_to_date_profile',
    )
    return {
        'schema_version': 1, 'calendar_version': 'test-v1', 'calendar_sha256': 'x',
        'as_of': NOW.isoformat(), 'controls_trading': False,
        'features': {name: {'status': status, 'reasons': (), 'required_minutes': 1,
                            'observed_minutes': 1, 'missing_minutes': 0,
                            'basis': basis, 'window_start': None,
                            'window_end': None} for name in names},
    }


def market_for(side):
    market = Market(Config())
    start = NOW - timedelta(minutes=10)
    bars = []
    for index in range(9):
        price = 100.0
        bars.append(Bar((start + timedelta(minutes=index)).isoformat(),
                        price, price + 1, price - 1, price, 100, 0, 100))
    if side == 1:
        bars.append(Bar((start + timedelta(minutes=9)).isoformat(),
                        100, 102, 99, 101.5, 100, 30, 100))
        market.vwaps.extend((99.0, 100.0, 101.0))
    elif side == -1:
        bars.append(Bar((start + timedelta(minutes=9)).isoformat(),
                        100, 101, 98, 98.5, 100, -30, 100))
        market.vwaps.extend((101.0, 100.0, 99.0))
    else:
        bars.append(Bar((start + timedelta(minutes=9)).isoformat(),
                        100, 101, 99, 100, 100, 0, 100))
        market.vwaps.extend((100.0, 100.0, 100.0))
    market.bars.extend(bars)
    market.pv = 100.0
    market.volume = 1
    market.anchor = NOW.replace(hour=13, minute=30)
    market.last = TradeEvent('MNQZ6', 'trade-c', 10, NOW, NOW,
                             bars[-1].close, 1, side if side else 0).to_print()
    market.feature_readiness = lambda **kwargs: readiness()
    return market


def frame_for(side, *, sequence=10, basis='observed_trades'):
    market = market_for(side)
    event = TradeEvent('MNQZ6', 'trade-c', sequence, NOW, NOW,
                       market.last.price, market.last.volume, market.last.side)
    context = EvaluationContext.for_event(
        event, market.cfg, epoch_id='trade-e', evaluated_at=NOW,
        expires_at=NOW + timedelta(seconds=market.cfg.stale_seconds),
        input_basis=basis, config_version='config-v1', code_version='source-v1',
    )
    legacy = market.signal(market.cfg)
    with patch.object(market, 'signal', wraps=market.signal) as wrapped:
        frame = capture_market_frame(market, event, context)
        wrapped.assert_called_once_with(market.cfg)
    return market, frame, legacy


class MarketAgentTests(unittest.TestCase):
    def test_full_demo_continuation_golden_parity(self):
        market = Market(Config())
        signals = []
        frames = longs = shorts = 0
        for sequence, trade in enumerate(demo_prints(), 1):
            closed = market.update(trade)
            if closed is None:
                continue
            event = TradeEvent(
                'MNQ-DEMO', 'demo-connection', sequence, trade.timestamp,
                trade.timestamp, trade.price, trade.volume, trade.side,
            )
            context = EvaluationContext.for_event(
                event, market.cfg, epoch_id=trading_day(trade.timestamp),
                evaluated_at=trade.timestamp,
                expires_at=trade.timestamp + timedelta(seconds=10),
                input_basis='synthetic_demo_trades', config_version='config-v1',
                code_version='source-v1',
            )
            frame = capture_market_frame(market, event, context)
            evaluation = ContinuationStrategyAgent().evaluate(frame)
            frames += 1
            if evaluation.candidate is not None:
                frozen = evaluation.candidate.signal
                signals.append(frozen.to_dict())
                longs += frozen.side == 1
                shorts += frozen.side == -1
        digest = hashlib.sha256(json.dumps(
            signals, sort_keys=True, separators=(',', ':'), allow_nan=False,
        ).encode('utf-8')).hexdigest()
        self.assertEqual((frames, len(signals), longs, shorts), (1347, 140, 70, 70))
        self.assertEqual(
            digest, '028dc43b878d6d949ab27a3b90b7dccf1c301b65991304bbbc37bead8c474f20')

    def test_long_short_and_no_signal_exact_legacy_parity(self):
        for side in (1, -1, 0):
            with self.subTest(side=side):
                market, frame, legacy = frame_for(side)
                result = ContinuationStrategyAgent().evaluate(frame)
                self.assertEqual(market.last, frame.event.to_print())
                if legacy is None:
                    self.assertIsNone(result.candidate)
                    self.assertEqual(result.reasons, ('LEGACY_SIGNAL_RETURNED_NONE',))
                else:
                    self.assertEqual(result.candidate.signal.to_dict(), asdict(legacy))
                    self.assertEqual(result.candidate.signal.side, side)
                    self.assertFalse(result.candidate.execution_authorized)
                    self.assertFalse(result.candidate.risk_approved)

    def test_identical_replay_frames_and_outputs_have_stable_ids(self):
        _, first, _ = frame_for(1)
        _, second, _ = frame_for(1)
        self.assertEqual(first, second)
        self.assertEqual(TechnicalAgent().evaluate(first), TechnicalAgent().evaluate(second))
        self.assertEqual(ContinuationStrategyAgent().evaluate(first),
                         ContinuationStrategyAgent().evaluate(second))

    def test_frame_copies_state_and_later_reevaluation_cannot_renew_freshness(self):
        market, frame, legacy = frame_for(1)
        ready = ContinuationStrategyAgent().evaluate(frame)
        self.assertIsNotNone(ready.candidate)
        market.bars[-1].close = 77
        market.historical_levels['changed'] = {'levels': {'poc': 1}}
        self.assertEqual(frame.signal.to_dict(), asdict(legacy))
        later = frame.context.expires_at + timedelta(microseconds=1)
        stale = ContinuationStrategyAgent().evaluate(frame, as_of=later)
        technical = TechnicalAgent().evaluate(frame, as_of=later)
        self.assertEqual(stale.status, Status.STALE)
        self.assertIsNone(stale.candidate)
        self.assertTrue(all(feature.value is None for feature in technical.features))
        self.assertEqual(frame.context.evaluated_at, NOW)

    def test_capture_rejects_mismatch_config_and_future_bar(self):
        market, frame, _ = frame_for(1)
        wrong = replace(frame.context, config_digest='f' * 64)
        with self.assertRaisesRegex(ValueError, 'digest'):
            capture_market_frame(market, frame.event, wrong)
        market.bars.append(Bar(NOW.isoformat(), 100, 101, 99, 100, 1, 0, 0))
        with self.assertRaisesRegex(ValueError, 'future or unclosed'):
            capture_market_frame(market, frame.event, frame.context)

    def test_regime_is_explicitly_unavailable_and_technical_uses_shared_values(self):
        _, frame, _ = frame_for(1)
        technical = TechnicalAgent().evaluate(frame)
        values = {feature.name: feature for feature in technical.features}
        self.assertEqual(values['atr'].value, frame.atr)
        self.assertEqual(values['completed_bar_vwap_sample'].value, frame.vwap_samples[-1])
        regime = RegimeAgent().evaluate(frame)
        classification = next(x for x in regime.features if x.name == 'regime_classification')
        self.assertEqual(classification.status, Status.UNAVAILABLE)
        self.assertEqual(classification.reasons, ('REGIME_CLASSIFIER_NOT_APPROVED',))

    def test_candle_input_basis_never_claims_live_trade_vwap(self):
        market = CandleMarket(Config())
        start = NOW - timedelta(minutes=10)
        for index in range(10):
            market.append_bar(Bar((start + timedelta(minutes=index)).isoformat(),
                                  100, 101, 99, 100, 100, 0, 0))
        event = TradeEvent('MNQZ6', 'candle-c', 1, NOW, NOW, 100.0, 1, 0)
        context = EvaluationContext.for_event(
            event, market.cfg, epoch_id='candle-e', evaluated_at=NOW,
            expires_at=NOW + timedelta(seconds=10), input_basis='ohlc_approximation',
            config_version='config-v1', code_version='source-v1')
        market.feature_readiness = lambda **kwargs: readiness(basis='candle_approximation')
        frame = capture_market_frame(market, event, context)
        self.assertIn('OHLCV', frame.vwap_basis)
        self.assertNotIn('Received live trades only', frame.vwap_basis)
        technical = TechnicalAgent().evaluate(frame)
        self.assertTrue(all('candle_approximation' in item.basis
                            for item in technical.features))


def source_context(*, provider, contract, connection, epoch, receipt,
                   event_time, received_at, provider_watermark=None, evaluated_at=None):
    evaluated_at = evaluated_at or received_at
    return EvaluationContext(
        provider, contract, connection, epoch, receipt, provider_watermark,
        event_time, received_at, evaluated_at, received_at + timedelta(seconds=30),
        'observed_depth', 'test.Config', '1', '0' * 64, 'source-v1', 1,
        'agent-interfaces-v1',
    )


class OrderFlowAgentTests(unittest.TestCase):
    def strict_metrics(self):
        envelope = DepthEnvelope('synthetic', 'MNQZ6', 'depth-c', 'depth-e',
                                 NOW, NOW, 9, 27)
        snapshot = DepthSnapshot(
            envelope, Decimal('.25'), DepthScope.BOUNDED_DEPTH,
            (BookLevel(100, 6), BookLevel(99, 4)),
            (BookLevel(101, 2), BookLevel(102, 8)),
        )
        evidence = DepthCapabilityEvidence(
            'synthetic', 'MNQZ6', True, True, True, True, 'reviewed-fixture')
        metrics = book_order_flow_metrics(snapshot, evidence, now=NOW,
                                          max_age_seconds=10, top_n=2)
        context = source_context(
            provider='synthetic', contract='MNQZ6', connection='depth-c', epoch='depth-e',
            receipt=9, provider_watermark=27, event_time=NOW, received_at=NOW)
        return metrics, context

    def test_strict_metrics_preserve_units_identity_and_stale_fail_closed(self):
        metrics, context = self.strict_metrics()
        result = OrderFlowAgent().evaluate(context, metrics)
        self.assertEqual(result.status, Status.READY)
        self.assertEqual({x.name: x.units for x in result.features}['spread_ticks'], 'ticks')
        stale = OrderFlowAgent().evaluate(context.reevaluate(NOW + timedelta(seconds=11)), metrics)
        self.assertEqual(stale.status, Status.STALE)
        self.assertTrue(all(item.value is None for item in stale.features))

    def test_trade_flow_snapshot_preserves_unknowns_invalidity_and_evaluation_time(self):
        session = trading_day(NOW)
        accumulator = ProjectXTradeFlowAccumulator(
            contract_id='MNQZ6', connection_id='trade-c', epoch_id='trade-e',
            session_id=session, rolling_window_seconds=1, max_age_seconds=10,
            max_events=10,
        )
        first = TradeEvent('MNQZ6', 'trade-c', 1, NOW, NOW, 23000.0, 3, 1)
        second_time = NOW + timedelta(milliseconds=500)
        second = TradeEvent('MNQZ6', 'trade-c', 2, second_time, second_time,
                            23000.25, 2, 0)
        accumulator.apply(first)
        accumulator.apply(second)
        snapshot = accumulator.snapshot(now=second_time)
        context = source_context(
            provider='projectx', contract='MNQZ6', connection='trade-c', epoch='trade-e',
            receipt=2, event_time=second_time, received_at=second_time,
            evaluated_at=second_time)
        result = OrderFlowAgent().evaluate(context, snapshot)
        features = {item.name: item for item in result.features}
        self.assertEqual(features['unknown_volume'].value, Decimal(2))
        self.assertEqual(features['observed_segment_cumulative_delta'].status,
                         Status.UNAVAILABLE)
        self.assertIsNone(features['observed_segment_cumulative_delta'].value)

        later_snapshot = accumulator.snapshot(now=second_time + timedelta(seconds=1))
        with self.assertRaisesRegex(ValueError, 'evaluated after'):
            OrderFlowAgent().evaluate(context, later_snapshot)

        broken = ProjectXTradeFlowAccumulator(
            contract_id='MNQZ6', connection_id='trade-c', epoch_id='trade-e',
            session_id=session, rolling_window_seconds=1, max_age_seconds=10,
            max_events=10,
        )
        broken.apply(first)
        gap_time = NOW + timedelta(seconds=1)
        broken.apply(TradeEvent('MNQZ6', 'trade-c', 3, gap_time, gap_time,
                                23000.25, 1, -1))
        invalid_snapshot = broken.snapshot(now=gap_time)
        invalid_context = source_context(
            provider='projectx', contract='MNQZ6', connection='trade-c', epoch='trade-e',
            receipt=1, event_time=NOW, received_at=NOW, evaluated_at=gap_time)
        invalid = OrderFlowAgent().evaluate(invalid_context, invalid_snapshot)
        self.assertEqual(invalid.status, Status.INVALID)
        self.assertTrue(all(item.value is None for item in invalid.features))

    def test_mixed_identity_units_and_empirical_bypass_are_rejected(self):
        metrics, context = self.strict_metrics()
        changed = replace(metrics.spread_ticks, connection_id='foreign')
        with self.assertRaisesRegex(ValueError, 'identity'):
            OrderFlowAgent().evaluate(context, replace(metrics, spread_ticks=changed))
        changed = replace(metrics.spread_ticks, units='points')
        with self.assertRaisesRegex(ValueError, 'units'):
            OrderFlowAgent().evaluate(context, replace(metrics, spread_ticks=changed))
        empirical = replace(metrics.spread_ticks, empirical_basis=('observed',),
                            observation_policy='empirical', observation_policy_version='1',
                            provider_verified=False, trading_authorized=False)
        with self.assertRaisesRegex(ValueError, 'EmpiricalDepthView'):
            OrderFlowAgent().evaluate(context, replace(metrics, spread_ticks=empirical))

    def test_empirical_labels_and_side_freshness_survive_boundary(self):
        contract = 'CON.F.US.MNQ.Z26'
        observer = EmpiricalDepthObserver(
            contract, 'depth-c', 'depth-e', tick_size=Decimal('.25'),
            entitlement_evidence_id='local-capture')
        sequence = 1
        for index in range(5):
            for kind, price, seconds in (
                (2, 100 - index * .25, index * .1),
                (1, 100.25 + index * .25, index * .1 + .05),
            ):
                when = NOW + timedelta(seconds=seconds)
                observer.apply(
                    {'timestamp': when.isoformat(), 'type': kind, 'price': price,
                     'volume': index + 2, 'currentVolume': 0},
                    DepthEnvelope('projectx', contract, 'depth-c', 'depth-e',
                                  when, when, sequence), SubscriptionPhase.POST_ACK)
                sequence += 1
        when = NOW + timedelta(seconds=2.1)
        view = observer.apply(
            {'timestamp': when.isoformat(), 'type': 0, 'price': 0,
             'volume': 0, 'currentVolume': 0},
            DepthEnvelope('projectx', contract, 'depth-c', 'depth-e',
                          when, when, sequence), SubscriptionPhase.POST_ACK)
        self.assertTrue(view.evidence.eligible)
        context = source_context(
            provider='projectx', contract=contract, connection='depth-c', epoch='depth-e',
            receipt=sequence, event_time=when, received_at=when, evaluated_at=when)
        result = OrderFlowAgent().evaluate(context, view)
        self.assertEqual(result.status, Status.READY)
        evidence = result.source_payload['evidence']
        self.assertFalse(evidence['provider_verified'])
        self.assertFalse(evidence['trading_authorized'])
        self.assertFalse(evidence['snapshot_complete'])
        self.assertEqual(evidence['mode'], 'shadow_research_only')

        # A later best-price notification advances the envelope but must not renew
        # the older bid/ask side freshness clocks.
        sequence += 1
        recent = NOW + timedelta(seconds=9)
        view = observer.apply(
            {'timestamp': recent.isoformat(), 'type': 9, 'price': 100,
             'volume': 1, 'currentVolume': 0},
            DepthEnvelope('projectx', contract, 'depth-c', 'depth-e', recent,
                          recent, sequence), SubscriptionPhase.POST_ACK)
        context = source_context(
            provider='projectx', contract=contract, connection='depth-c', epoch='depth-e',
            receipt=sequence, event_time=recent, received_at=recent, evaluated_at=recent)
        self.assertEqual(OrderFlowAgent().evaluate(context, view).status, Status.READY)
        side_origin = min(
            view.evidence.last_bid_event_time, view.evidence.last_bid_received_at,
            view.evidence.last_ask_event_time, view.evidence.last_ask_received_at,
        )
        boundary = context.reevaluate(
            side_origin + timedelta(seconds=float(view.evidence.side_max_age_seconds)))
        expired = OrderFlowAgent().evaluate(boundary, view)
        self.assertEqual(expired.status, Status.STALE)
        self.assertTrue(all(feature.value is None for feature in expired.features))


if __name__ == '__main__':
    unittest.main()
