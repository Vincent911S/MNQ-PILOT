"""Offline tests for the fail-closed ProjectX depth observer."""
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pilot.depth_contracts import DepthEnvelope, MAX_LEVELS_PER_SIDE
from pilot.projectx_depth import (
    ProjectXDepthAdapter,
    ProjectXDepthStatus,
    SubscriptionPhase,
)


BASE = datetime(2026, 9, 23, 12, tzinfo=timezone.utc)
CONTRACT = "CON.F.US.MNQ.Z26"


def envelope(sequence, *, connection="connection-1", epoch="epoch-1", event_time=None,
             received_at=None, provider="projectx", contract=CONTRACT):
    return DepthEnvelope(
        provider=provider,
        contract_id=contract,
        connection_id=connection,
        epoch_id=epoch,
        event_time=event_time or BASE,
        received_at=received_at or BASE + timedelta(milliseconds=sequence),
        receipt_sequence=sequence,
    )


def payload(event_type, price=100.0, volume=1, *, timestamp="2026-09-23T12:00:00Z",
            current=0):
    return {
        "timestamp": timestamp,
        "type": event_type,
        "price": price,
        "volume": volume,
        "currentVolume": current,
    }


class ProjectXDepthAdapterTests(unittest.TestCase):
    def adapter(self, **changes):
        values = dict(
            contract_id=CONTRACT,
            connection_id="connection-1",
            epoch_id="epoch-1",
            tick_size=Decimal("0.25"),
        )
        values.update(changes)
        return ProjectXDepthAdapter(**values)

    def apply(self, adapter, sequence, value, phase=SubscriptionPhase.POST_ACK, **changes):
        return adapter.apply(value, envelope(sequence, **changes), phase)

    def test_absolute_volume_candidate_is_bounded_non_authoritative_and_never_ready(self):
        adapter = self.adapter()
        self.apply(adapter, 1, payload(2, 100, 3))
        view = self.apply(adapter, 2, payload(1, 100.5, 4))
        self.assertEqual(view.status, ProjectXDepthStatus.WARMING)
        self.assertFalse(view.ready or view.authoritative)
        self.assertEqual([(x.price_ticks, x.quantity) for x in view.snapshot.bids], [(400, 3)])
        self.assertEqual([(x.price_ticks, x.quantity) for x in view.snapshot.asks], [(402, 4)])
        self.assertEqual(view.snapshot.scope.value, "bounded_depth")
        self.assertIn("UPDATE_SEMANTICS_HYPOTHESIS", view.reasons)
        self.assertEqual(
            (view.capability_evidence.snapshot_bootstrap,
             view.capability_evidence.update_semantics,
             view.capability_evidence.continuity_recovery),
            (None, None, None),
        )
        with self.assertRaises(FrozenInstanceError):
            view.ready = True

    def test_same_ordered_payload_stream_and_replay_produce_identical_views(self):
        stream = [
            (payload(6, 0, 0), SubscriptionPhase.PRE_ACK),
            (payload(2, 99.75, 2), SubscriptionPhase.PRE_ACK),
            (payload(1, 100.25, 5), SubscriptionPhase.POST_ACK),
            (payload(2, 99.75, 4), SubscriptionPhase.POST_ACK),
            (payload(9, 99.75, 4), SubscriptionPhase.POST_ACK),
            (payload(5, 100.0, 1, current=1), SubscriptionPhase.POST_ACK),
        ]
        views = []
        for _ in range(2):
            adapter = self.adapter()
            for sequence, (value, phase) in enumerate(stream, 1):
                adapter.apply(value, envelope(sequence), phase)
            views.append(adapter.view())
        self.assertEqual(views[0], views[1])
        self.assertEqual(views[0].diagnostics.trade_at_price_observations, 1)

    def test_ack_and_sentinel_do_not_establish_readiness_or_freshness(self):
        adapter = self.adapter(entitlement_evidence_id="recovery-validation-2026-09-23")
        sentinel = "0001-01-01T00:00:00Z"
        first = self.apply(adapter, 1, payload(2, 100, 2, timestamp=sentinel),
                           SubscriptionPhase.PRE_ACK,
                           event_time=datetime(1, 1, 1, tzinfo=timezone.utc))
        second = self.apply(adapter, 2, payload(9, 100, 2, timestamp=sentinel),
                            SubscriptionPhase.POST_ACK,
                            event_time=datetime(1, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(second.diagnostics.sentinel_startup_observations, 2)
        self.assertIsNone(first.capability_evidence.entitlement)
        self.assertIsNone(second.capability_evidence.entitlement)
        self.assertEqual(second.status, ProjectXDepthStatus.WARMING)
        # Startup observations expire from their local receipt anchor, without
        # ever becoming a fresh post-ack entitlement reference.
        self.assertEqual(adapter.check_staleness(BASE + timedelta(minutes=5)).status,
                         ProjectXDepthStatus.STALE)
        self.assertIsNone(adapter.view().snapshot)

    def test_reviewed_post_ack_observation_can_record_entitlement_only(self):
        adapter = self.adapter(entitlement_evidence_id="controlled-post-ack-capture")
        view = self.apply(adapter, 1, payload(2, 100, 2))
        evidence = view.capability_evidence
        self.assertTrue(evidence.entitlement)
        self.assertEqual(evidence.reviewed_evidence_id, "controlled-post-ack-capture")
        self.assertIsNone(evidence.snapshot_bootstrap)
        self.assertIsNone(evidence.update_semantics)
        self.assertIsNone(evidence.continuity_recovery)

    def test_best_notifications_measure_disagreement_without_repair(self):
        adapter = self.adapter()
        self.apply(adapter, 1, payload(2, 100, 3))
        mismatch = self.apply(adapter, 2, payload(9, 100, 2))
        self.assertEqual(mismatch.snapshot.bids[0].quantity, 3)
        self.assertEqual(mismatch.diagnostics.best_quantity_mismatches, 1)
        self.assertEqual(mismatch.diagnostics.best_price_matches, 1)
        self.apply(adapter, 3, payload(2, 99.75, 4))
        price_mismatch = self.apply(adapter, 4, payload(9, 99.75, 4))
        self.assertEqual(price_mismatch.snapshot.bids[0].price_ticks, 400)
        self.assertEqual(price_mismatch.diagnostics.best_bid_price_mismatches, 1)
        self.assertEqual(price_mismatch.diagnostics.best_quantity_matches, 1)

    def test_zero_delete_of_absent_level_is_idempotent_observation(self):
        adapter = self.adapter()
        first = self.apply(adapter, 1, payload(2, 100, 0))
        second = self.apply(adapter, 2, payload(2, 100, 0))
        self.assertEqual(second.status, ProjectXDepthStatus.WARMING)
        self.assertIsNone(first.snapshot)
        self.assertEqual(second.diagnostics.absent_deletes, 2)
        self.assertEqual(second.diagnostics.level_deletes, 0)

    def test_reset_clears_candidate_and_starts_an_explicit_generation(self):
        adapter = self.adapter()
        self.apply(adapter, 1, payload(2, 100, 2))
        # Nonzero unused fields are not interpreted as a provider guarantee;
        # type 6 alone supplies the reset category.
        reset = self.apply(adapter, 2, payload(6, 123, 7, current=9))
        self.assertIsNone(reset.snapshot)
        self.assertEqual((reset.generation, reset.diagnostics.resets), (1, 1))
        later = self.apply(adapter, 3, payload(1, 101, 3))
        self.assertEqual(later.generation, 1)
        self.assertEqual(len(later.snapshot.asks), 1)
        self.assertFalse(later.ready)

    def test_ignored_and_trade_types_never_invent_level_mutations(self):
        adapter = self.adapter()
        for sequence, event_type in enumerate((0, 3, 4, 7, 8, 11, 5, 42), 1):
            price = 0 if event_type in (0, 3, 4, 7, 8, 11, 42) else 100
            self.apply(adapter, sequence, payload(event_type, price, 2, current=1))
        view = adapter.view()
        self.assertIsNone(view.snapshot)
        self.assertEqual(view.diagnostics.ignored_official_events, 6)
        self.assertEqual(view.diagnostics.trade_at_price_observations, 1)
        self.assertEqual(view.diagnostics.unknown_events, 1)

    def test_crossed_candidate_invalidates_and_latches_until_explicit_epoch(self):
        adapter = self.adapter()
        self.apply(adapter, 1, payload(1, 100, 2))
        invalid = self.apply(adapter, 2, payload(2, 100.25, 3))
        self.assertEqual(invalid.status, ProjectXDepthStatus.INVALID)
        self.assertEqual(invalid.reasons, ("CROSSED_CANDIDATE_BOOK",))
        self.assertIsNone(invalid.snapshot)
        still = self.apply(adapter, 3, payload(2, 99.75, 1))
        self.assertEqual(still, invalid)
        reset = adapter.begin_epoch("connection-1", "epoch-2")
        self.assertEqual(reset.status, ProjectXDepthStatus.UNAVAILABLE)
        restored = adapter.apply(payload(2, 99.75, 1),
                                 envelope(3, epoch="epoch-2"),
                                 SubscriptionPhase.POST_ACK)
        self.assertEqual(restored.status, ProjectXDepthStatus.WARMING)

    def test_receipt_gap_regression_and_receive_time_regression_fail_closed(self):
        cases = (
            envelope(3),
            envelope(1, received_at=BASE),
        )
        for bad in cases:
            with self.subTest(bad=bad):
                adapter = self.adapter()
                adapter.apply(payload(2, 100, 2), envelope(1, received_at=BASE + timedelta(seconds=1)),
                              SubscriptionPhase.POST_ACK)
                view = adapter.apply(payload(2, 99.75, 2), bad, SubscriptionPhase.POST_ACK)
                self.assertEqual(view.status, ProjectXDepthStatus.INVALID)
                self.assertIsNone(view.snapshot)
                self.assertEqual(view.diagnostics.receipt_discontinuities, 1)

    def test_provider_event_times_may_regress_without_reordering_receipt_mutations(self):
        adapter = self.adapter()
        late = datetime(2026, 9, 23, 12, 0, 1, tzinfo=timezone.utc)
        early = late - timedelta(seconds=1)
        adapter.apply(payload(2, 100, 2, timestamp=late.isoformat()),
                      envelope(1, event_time=late, received_at=late + timedelta(seconds=1)),
                      SubscriptionPhase.POST_ACK)
        view = adapter.apply(payload(2, 100, 5, timestamp=early.isoformat()),
                             envelope(2, event_time=early,
                                      received_at=late + timedelta(seconds=1, milliseconds=1)),
                             SubscriptionPhase.POST_ACK)
        self.assertEqual(view.status, ProjectXDepthStatus.WARMING)
        self.assertEqual(view.snapshot.bids[0].quantity, 5)
        self.assertEqual(view.last_envelope.event_time, early)

    def test_foreign_identity_is_rejected_without_poisoning_active_state(self):
        adapter = self.adapter()
        original = self.apply(adapter, 1, payload(2, 100, 2))
        for foreign in (
            dict(provider="other"), dict(contract="CON.F.US.MNQ.H27"),
            dict(connection="connection-2"), dict(epoch="epoch-2"),
        ):
            with self.subTest(foreign=foreign), self.assertRaisesRegex(ValueError, "foreign"):
                adapter.apply(payload(2, 99.75, 1), envelope(2, **foreign),
                              SubscriptionPhase.POST_ACK)
            self.assertEqual(adapter.view(), original)

    def test_malformed_active_input_invalidates_with_sanitized_reason(self):
        adapter = self.adapter()
        view = adapter.apply({"secret": "must-not-escape"}, envelope(1),
                             SubscriptionPhase.POST_ACK)
        self.assertEqual(view.status, ProjectXDepthStatus.INVALID)
        self.assertEqual(view.reasons, ("MALFORMED_ACTIVE_STREAM_INPUT",))
        self.assertNotIn("secret", repr(view))
        self.assertEqual(view.diagnostics.malformed_active_inputs, 1)

    def test_level_limit_invalidates_without_trimming(self):
        adapter = self.adapter()
        for sequence in range(1, MAX_LEVELS_PER_SIDE + 1):
            adapter.apply(payload(2, sequence * 0.25, 1), envelope(sequence),
                          SubscriptionPhase.PRE_ACK)
        view = adapter.apply(payload(2, (MAX_LEVELS_PER_SIDE + 1) * 0.25, 1),
                             envelope(MAX_LEVELS_PER_SIDE + 1), SubscriptionPhase.PRE_ACK)
        self.assertEqual(view.status, ProjectXDepthStatus.INVALID)
        self.assertEqual(view.reasons, ("CANDIDATE_LEVEL_LIMIT_EXCEEDED",))
        self.assertIsNone(view.snapshot)

    def test_explicit_staleness_and_disconnect_clear_candidate(self):
        adapter = self.adapter(stale_after=timedelta(seconds=2))
        self.apply(adapter, 1, payload(2, 100, 2), received_at=BASE)
        stale = adapter.check_staleness(BASE + timedelta(seconds=3))
        self.assertEqual(stale.status, ProjectXDepthStatus.STALE)
        self.assertIsNone(stale.snapshot)
        # Neither an update nor a Reset may resurrect an expired epoch.
        self.assertEqual(adapter.apply(payload(2, 99.75, 1), envelope(2),
                                       SubscriptionPhase.POST_ACK), stale)
        self.assertEqual(adapter.apply(payload(6, 0, 0), envelope(2),
                                       SubscriptionPhase.POST_ACK), stale)

        disconnected = self.adapter()
        self.apply(disconnected, 1, payload(2, 100, 2))
        unavailable = disconnected.disconnect()
        self.assertEqual(unavailable.status, ProjectXDepthStatus.UNAVAILABLE)
        self.assertEqual(unavailable.reasons, ("CONNECTION_UNAVAILABLE",))
        self.assertEqual(disconnected.apply(payload(2, 99.75, 1), envelope(2),
                                            SubscriptionPhase.POST_ACK), unavailable)

    def test_apply_detects_elapsed_receipt_staleness_without_explicit_check(self):
        adapter = self.adapter(stale_after=timedelta(seconds=2))
        adapter.apply(payload(2, 100, 2), envelope(1, received_at=BASE),
                      SubscriptionPhase.POST_ACK)
        view = adapter.apply(payload(2, 99.75, 1),
                             envelope(2, received_at=BASE + timedelta(seconds=3)),
                             SubscriptionPhase.POST_ACK)
        self.assertEqual(view.status, ProjectXDepthStatus.STALE)
        self.assertEqual(view.reasons, ("LOCAL_RECEIPT_GAP_STALE",))
        self.assertIsNone(view.snapshot)

    def test_phase_and_payload_envelope_time_disagreements_fail_closed(self):
        adapter = self.adapter()
        self.apply(adapter, 1, payload(2, 100, 2), SubscriptionPhase.POST_ACK)
        phase = self.apply(adapter, 2, payload(2, 99.75, 1), SubscriptionPhase.PRE_ACK)
        self.assertEqual((phase.status, phase.reasons),
                         (ProjectXDepthStatus.INVALID, ("SUBSCRIPTION_PHASE_REGRESSION",)))

        for event_time, received_at, expected in (
            (BASE + timedelta(seconds=1), BASE + timedelta(seconds=1),
             "MALFORMED_ACTIVE_STREAM_INPUT"),
            (BASE + timedelta(seconds=1), BASE, "FUTURE_EVENT_TIME"),
        ):
            with self.subTest(expected=expected):
                candidate = self.adapter()
                payload_time = BASE if expected == "MALFORMED_ACTIVE_STREAM_INPUT" else event_time
                value = payload(2, 100, 2, timestamp=payload_time.isoformat())
                view = candidate.apply(
                    value, envelope(1, event_time=event_time, received_at=received_at),
                    SubscriptionPhase.POST_ACK,
                )
                self.assertEqual(view.status, ProjectXDepthStatus.INVALID)
                self.assertEqual(view.reasons, (expected,))

    def test_epoch_identity_cannot_be_reused_and_same_connection_keeps_highwater(self):
        adapter = self.adapter()
        self.apply(adapter, 1, payload(2, 100, 2))
        with self.assertRaises(ValueError):
            adapter.begin_epoch("connection-1", "epoch-1")
        with self.assertRaisesRegex(ValueError, "new connection"):
            adapter.begin_epoch("connection-2", "epoch-2")
        reset = adapter.begin_epoch("connection-1", "epoch-2")
        self.assertEqual(reset.status, ProjectXDepthStatus.UNAVAILABLE)
        regressed = adapter.apply(payload(2, 99.75, 1),
                                  envelope(1, epoch="epoch-2"),
                                  SubscriptionPhase.POST_ACK)
        self.assertEqual(regressed.status, ProjectXDepthStatus.INVALID)
        self.assertEqual(regressed.reasons, ("LOCAL_RECEIPT_DISCONTINUITY",))

        fresh = self.adapter()
        self.apply(fresh, 1, payload(2, 100, 2))
        fresh.begin_epoch("connection-1", "epoch-2")
        continued = fresh.apply(payload(2, 99.75, 1), envelope(2, epoch="epoch-2"),
                                SubscriptionPhase.POST_ACK)
        self.assertEqual(continued.status, ProjectXDepthStatus.WARMING)
        with self.assertRaisesRegex(ValueError, "already used"):
            fresh.begin_epoch("connection-1", "epoch-1")

    def test_same_connection_epoch_preserves_receive_time_highwater(self):
        adapter = self.adapter()
        adapter.apply(payload(2, 100, 2),
                      envelope(1, received_at=BASE + timedelta(seconds=2)),
                      SubscriptionPhase.POST_ACK)
        adapter.begin_epoch("connection-1", "epoch-2")
        view = adapter.apply(payload(2, 99.75, 1),
                             envelope(2, epoch="epoch-2", received_at=BASE + timedelta(seconds=1)),
                             SubscriptionPhase.POST_ACK)
        self.assertEqual(view.status, ProjectXDepthStatus.INVALID)
        self.assertEqual(view.reasons, ("RECEIVE_TIME_REGRESSION",))

    def test_constructor_and_payload_numeric_boundaries_are_strict(self):
        for changes in (
            dict(contract_id=""), dict(connection_id=" connection"),
            dict(epoch_id=""), dict(tick_size=0.25),
            dict(stale_after=timedelta(0)), dict(entitlement_evidence_id=" "),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.adapter(**changes)
        for value in (
            payload(2, 100.1, 1), payload(2, 100, 1.5),
            payload(2, 100, True), payload(2, 100, -1),
        ):
            with self.subTest(value=value):
                adapter = self.adapter()
                self.assertEqual(
                    adapter.apply(value, envelope(1), SubscriptionPhase.POST_ACK).status,
                    ProjectXDepthStatus.INVALID,
                )


if __name__ == "__main__":
    unittest.main()
