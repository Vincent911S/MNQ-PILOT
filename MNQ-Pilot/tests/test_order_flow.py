import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pilot.depth_contracts import (
    MAX_LEVELS_PER_SIDE, BookLevel, DepthCapabilityEvidence, DepthEnvelope,
    DepthScope, DepthSnapshot,
)
from pilot.market_data import TradeEvent
from pilot.order_flow import (
    ObservationalMetricMetadata, ProjectXTradeFlowAccumulator, TradeFlowReason,
    book_order_flow_metrics, observational_book_order_flow_metrics,
)
from pilot.readiness import Status


NOW = datetime(2026, 9, 23, 18, tzinfo=timezone.utc)


def depth_snapshot(*, provider='synthetic', contract='MNQZ6', scope=DepthScope.BOUNDED_DEPTH,
                   received_at=NOW, event_time=NOW, bids=None, asks=None):
    envelope = DepthEnvelope(provider, contract, 'connection-1', 'epoch-1', event_time,
                             received_at, 9, 27)
    bids = bids if bids is not None else (BookLevel(100, 6), BookLevel(99, 4))
    asks = asks if asks is not None else (BookLevel(101, 2), BookLevel(102, 8))
    return DepthSnapshot(envelope, Decimal('0.25'), scope, bids, asks)


def evidence(provider='synthetic', contract='MNQZ6', **changes):
    values = dict(entitlement=True, snapshot_bootstrap=True, update_semantics=True,
                  continuity_recovery=True,
                  reviewed_evidence_id='reviewed-synthetic-fixture')
    values.update(changes)
    return DepthCapabilityEvidence(provider, contract, **values)


def event(sequence, *, side=1, volume=2, received=None, timestamp=None,
          contract='MNQZ6', connection='connection-1'):
    received = received or NOW + timedelta(seconds=sequence)
    timestamp = timestamp or received - timedelta(milliseconds=2)
    return TradeEvent(contract, connection, sequence, received, timestamp,
                      20000.0, volume, side)


class BookOrderFlowMetricTests(unittest.TestCase):
    def test_golden_formulas_units_identity_and_immutable_outputs(self):
        result = book_order_flow_metrics(depth_snapshot(), evidence(), now=NOW,
                                         max_age_seconds=1, top_n=2)
        self.assertEqual(result.spread_ticks.value, Decimal('1'))
        self.assertEqual(result.spread_points.value, Decimal('0.25'))
        self.assertEqual(result.l1_volume_imbalance.value, Decimal('0.5'))
        self.assertEqual(result.weighted_mid_points.value, Decimal('25.1875'))
        self.assertEqual(result.observed_n_level_imbalance.value, Decimal('0'))
        self.assertEqual(result.observed_n_level_imbalance.observed_levels_per_side, 2)
        self.assertEqual((result.spread_points.units, result.spread_ticks.units),
                         ('points', 'ticks'))
        self.assertEqual((result.spread_ticks.provider, result.spread_ticks.contract_id,
                          result.spread_ticks.receipt_watermark,
                          result.spread_ticks.provider_watermark),
                         ('synthetic', 'MNQZ6', 9, 27))
        self.assertEqual(result.spread_ticks.capability_evidence_id,
                         'reviewed-synthetic-fixture')
        self.assertEqual(result.observed_n_level_imbalance.configured_levels_per_side, 2)
        self.assertEqual(result.spread_ticks.max_age_seconds, Decimal(1))
        with self.assertRaises(FrozenInstanceError):
            result.spread_ticks.value = Decimal(2)

    def test_capability_identity_and_reviewed_semantics_fail_closed(self):
        for cap, reason, status in (
            (evidence(contract='MESZ6'), 'CAPABILITY_IDENTITY_MISMATCH', Status.INVALID),
            (evidence(snapshot_bootstrap=None), 'CAPABILITY_NOT_VERIFIED', Status.UNAVAILABLE),
            (evidence(update_semantics=False), 'CAPABILITY_NOT_VERIFIED', Status.UNAVAILABLE),
            (evidence(continuity_recovery=None), 'CAPABILITY_NOT_VERIFIED', Status.UNAVAILABLE),
        ):
            with self.subTest(reason=reason):
                result = book_order_flow_metrics(depth_snapshot(), cap, now=NOW,
                                                 max_age_seconds=1)
                self.assertEqual((result.spread_ticks.status,
                                  result.spread_ticks.reasons), (status, (reason,)))
                self.assertIsNone(result.spread_ticks.value)

    def test_stale_locked_one_sided_and_top_n_insufficiency(self):
        stale = book_order_flow_metrics(
            depth_snapshot(received_at=NOW - timedelta(seconds=2),
                           event_time=NOW - timedelta(seconds=2)), evidence(),
            now=NOW, max_age_seconds=1)
        self.assertEqual(stale.spread_ticks.status, Status.STALE)
        locked = depth_snapshot(bids=(BookLevel(100, 1),), asks=(BookLevel(100, 1),))
        self.assertEqual(book_order_flow_metrics(locked, evidence(), now=NOW,
                         max_age_seconds=1).spread_ticks.reasons, ('LOCKED_BOOK',))
        one_sided = depth_snapshot(asks=())
        self.assertEqual(book_order_flow_metrics(one_sided, evidence(), now=NOW,
                         max_age_seconds=1).spread_ticks.reasons,
                         ('TWO_SIDED_BOOK_REQUIRED',))
        insufficient = book_order_flow_metrics(depth_snapshot(), evidence(), now=NOW,
                                               max_age_seconds=1, top_n=3)
        self.assertEqual(insufficient.observed_n_level_imbalance.status,
                         Status.UNAVAILABLE)
        top = depth_snapshot(scope=DepthScope.TOP_OF_BOOK,
                             bids=(BookLevel(100, 1),), asks=(BookLevel(101, 1),))
        result = book_order_flow_metrics(top, evidence(), now=NOW, max_age_seconds=1)
        self.assertEqual(result.spread_ticks.status, Status.READY)
        self.assertEqual(result.observed_n_level_imbalance.reasons,
                         ('BOUNDED_DEPTH_REQUIRED',))

    def test_argument_validation_and_deterministic_replay(self):
        snapshot = depth_snapshot()
        args = dict(now=NOW, max_age_seconds=1, top_n=2)
        self.assertEqual(book_order_flow_metrics(snapshot, evidence(), **args),
                         book_order_flow_metrics(snapshot, evidence(), **args))
        for changes in (dict(now=datetime(2026, 1, 1)), dict(max_age_seconds=0),
                        dict(top_n=0), dict(top_n=MAX_LEVELS_PER_SIDE + 1)):
            values = dict(args); values.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                book_order_flow_metrics(snapshot, evidence(), **values)

    def test_observational_calculation_independently_rejects_stale_input(self):
        snapshot = depth_snapshot(
            received_at=NOW - timedelta(seconds=2),
            event_time=NOW - timedelta(seconds=2),
        )
        metadata = ObservationalMetricMetadata(
            evidence_id='empirical-fixture',
            empirical_basis=('provider_semantics_assumed_for_research',),
            observation_policy='test-shadow-policy', observation_policy_version='1',
        )
        result = observational_book_order_flow_metrics(
            snapshot, now=NOW, max_age_seconds=1, top_n=2,
            status=Status.READY, reasons=(), metadata=metadata,
        )
        self.assertEqual(result.spread_ticks.status, Status.STALE)
        self.assertEqual(result.spread_ticks.reasons, ('MAX_AGE_EXCEEDED',))
        self.assertIsNone(result.spread_ticks.value)
        self.assertFalse(result.spread_ticks.provider_verified)


class TradeFlowAccumulatorTests(unittest.TestCase):
    def accumulator(self, **changes):
        values = dict(contract_id='MNQZ6', connection_id='connection-1', epoch_id='epoch-1',
                      session_id='2026-09-23', rolling_window_seconds=4,
                      max_age_seconds=2, max_events=10)
        values.update(changes)
        return ProjectXTradeFlowAccumulator(**values)

    def test_observed_segment_volumes_delta_and_fixed_window_rates(self):
        accumulator = self.accumulator(rolling_window_seconds=1)
        accumulator.apply(event(10, side=1, volume=3))
        accumulator.apply(event(11, side=-1, volume=1))
        view = accumulator.snapshot(now=NOW + timedelta(seconds=11))
        self.assertEqual((view.first_sequence, view.receipt_watermark), (10, 11))
        self.assertEqual(view.buy_volume.value, Decimal(3))
        self.assertEqual(view.sell_volume.value, Decimal(1))
        self.assertEqual(view.observed_segment_cumulative_delta.value, Decimal(2))
        self.assertEqual(view.rolling_trades_per_second.value, Decimal('1'))
        self.assertEqual(view.rolling_contracts_per_second.value, Decimal(1))
        self.assertEqual(view.observed_segment_cumulative_delta.units, 'contracts')
        self.assertEqual((view.rolling_window_seconds, view.max_age_seconds,
                          view.max_events), (Decimal(1), Decimal(2), 10))
        self.assertEqual(view.rolling_trades_per_second.rolling_window_seconds,
                         Decimal(1))
        with self.assertRaises(FrozenInstanceError):
            view.session_id = 'different'

    def test_unknown_side_makes_total_delta_unavailable_but_preserves_evidence(self):
        accumulator = self.accumulator()
        accumulator.apply(event(1, side=1, volume=3))
        accumulator.apply(event(2, side=0, volume=1))
        view = accumulator.snapshot(now=NOW + timedelta(seconds=2))
        self.assertEqual(view.unknown_volume.value, Decimal(1))
        self.assertEqual(view.observed_segment_cumulative_delta.status, Status.UNAVAILABLE)
        self.assertIsNone(view.observed_segment_cumulative_delta.value)
        self.assertEqual(view.classified_delta.value, Decimal(3))
        self.assertEqual(view.classified_volume_coverage.value, Decimal('0.75'))
        self.assertEqual(view.rolling_trades_per_second.status, Status.WARMING)
        self.assertIsNone(view.rolling_trades_per_second.value)

    def test_gap_ordering_foreign_reset_and_disconnect_latch_invalid(self):
        ordinary_seed = lambda: event(1)
        early_event_seed = lambda: event(1, timestamp=NOW - timedelta(seconds=10))
        cases = (
            (ordinary_seed, lambda: event(3), TradeFlowReason.RECEIPT_GAP),
            (ordinary_seed, lambda: event(1), TradeFlowReason.RECEIPT_DUPLICATE),
            (ordinary_seed, lambda: event(2, timestamp=NOW),
             TradeFlowReason.EVENT_TIME_REGRESSION),
            (early_event_seed,
             lambda: event(2, received=NOW, timestamp=NOW - timedelta(seconds=9)),
             TradeFlowReason.RECEIVED_AT_REGRESSION),
        )
        for make_seed, make_bad, reason in cases:
            with self.subTest(reason=reason):
                accumulator = self.accumulator(); accumulator.apply(make_seed())
                accumulator.apply(make_bad())
                view = accumulator.snapshot(now=NOW + timedelta(seconds=3))
                self.assertEqual((view.status, view.reasons),
                                 (Status.INVALID, (reason.value,)))
                with self.assertRaises(ValueError):
                    accumulator.apply(event(2))
        accumulator = self.accumulator(); accumulator.apply(event(1))
        before = accumulator.snapshot(now=NOW + timedelta(seconds=1))
        with self.assertRaises(ValueError):
            accumulator.apply(event(2, contract='MESZ6'))
        self.assertEqual(accumulator.snapshot(now=NOW + timedelta(seconds=1)), before)
        accumulator.invalidate(TradeFlowReason.DISCONNECTED)
        with self.assertRaises(ValueError):
            accumulator.apply(event(2))
        with self.assertRaises(ValueError):
            accumulator.reset_epoch(connection_id='connection-1', epoch_id='epoch-2',
                                    session_id='2026-09-23')
        accumulator.reset_epoch(connection_id='connection-2', epoch_id='epoch-2',
                                session_id='2026-09-23')
        accumulator.apply(event(20, connection='connection-2'))
        self.assertEqual(accumulator.snapshot(now=NOW + timedelta(seconds=20)).epoch_id,
                         'epoch-2')

    def test_bounded_window_pruning_overflow_and_freshness(self):
        accumulator = self.accumulator(max_events=2)
        accumulator.apply(event(1)); accumulator.apply(event(2))
        accumulator.apply(event(3))
        self.assertEqual(accumulator.snapshot(now=NOW + timedelta(seconds=3)).reasons,
                         (TradeFlowReason.BUFFER_OVERFLOW.value,))
        pruned = self.accumulator(max_events=2, max_age_seconds=10)
        pruned.apply(event(1))
        pruned.apply(event(2, received=NOW + timedelta(seconds=6),
                           timestamp=NOW + timedelta(seconds=5)))
        self.assertEqual(pruned.snapshot(now=NOW + timedelta(seconds=6)).status, Status.READY)
        exact_boundary = self.accumulator(max_events=1, max_age_seconds=10)
        exact_boundary.apply(event(1))
        exact_boundary.apply(event(2, received=NOW + timedelta(seconds=5),
                                   timestamp=NOW + timedelta(seconds=4)))
        exact_view = exact_boundary.snapshot(now=NOW + timedelta(seconds=5))
        self.assertEqual(exact_view.status, Status.READY)
        self.assertEqual(exact_view.rolling_trades_per_second.value, Decimal('0.25'))
        stale = self.accumulator(); stale.apply(event(1))
        stale_view = stale.snapshot(now=NOW + timedelta(seconds=6))
        self.assertEqual(stale_view.status, Status.STALE)
        self.assertIsNone(stale_view.rolling_trades_per_second.value)
        self.assertIsNone(stale_view.buy_volume.value)
        with self.assertRaises(ValueError):
            stale.apply(event(2))

    def test_session_boundary_and_elapsed_receipt_gap_latch_invalid(self):
        boundary = self.accumulator()
        next_session = NOW + timedelta(days=1)
        boundary.apply(event(1, received=next_session,
                             timestamp=next_session - timedelta(milliseconds=1)))
        self.assertEqual(boundary.snapshot(now=next_session).reasons,
                         (TradeFlowReason.SESSION_MISMATCH.value,))
        gap = self.accumulator(); gap.apply(event(1))
        gap.apply(event(2, received=NOW + timedelta(seconds=5),
                        timestamp=NOW + timedelta(seconds=4)))
        self.assertEqual(gap.snapshot(now=NOW + timedelta(seconds=5)).status, Status.STALE)

    def test_malformed_trade_quantity_invalidates_active_epoch(self):
        accumulator = self.accumulator()
        malformed = event(1)
        object.__setattr__(malformed, 'volume', 0)
        accumulator.apply(malformed)
        view = accumulator.snapshot(now=NOW + timedelta(seconds=1))
        self.assertEqual((view.status, view.reasons),
                         (Status.INVALID,
                          (TradeFlowReason.INVALID_TRADE_QUANTITY.value,)))
        invalid_side = self.accumulator()
        boolean_side = event(1)
        object.__setattr__(boolean_side, 'side', True)
        invalid_side.apply(boolean_side)
        self.assertEqual(invalid_side.snapshot(now=NOW + timedelta(seconds=1)).reasons,
                         (TradeFlowReason.INVALID_TRADE_SIDE.value,))

    def test_replay_equivalence(self):
        rows = (event(7, side=1, volume=2), event(8, side=-1, volume=3),
                event(9, side=1, volume=4))
        outputs = []
        for _ in range(2):
            accumulator = self.accumulator()
            trace = []
            for row in rows:
                accumulator.apply(row)
                trace.append(accumulator.snapshot(now=row.received_at))
            outputs.append(trace)
        self.assertEqual(outputs[0], outputs[1])


if __name__ == '__main__':
    unittest.main()
