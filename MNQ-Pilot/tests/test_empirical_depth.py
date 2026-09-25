import unittest
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pilot.depth_contracts import DepthEnvelope
from pilot.empirical_depth import EmpiricalDepthConfig, EmpiricalDepthObserver
from pilot.projectx_depth import SubscriptionPhase
from pilot.readiness import Status


BASE = datetime(2026, 9, 25, 18, tzinfo=timezone.utc)
CONTRACT = 'CON.F.US.MNQ.Z26'


def payload(kind, price, quantity, when):
    return {
        'timestamp': when.isoformat(), 'type': kind, 'price': price,
        'volume': quantity, 'currentVolume': 0,
    }


def envelope(sequence, when, *, connection='connection-1', epoch='epoch-1'):
    return DepthEnvelope(
        'projectx', CONTRACT, connection, epoch, when, when, sequence,
    )


class EmpiricalDepthObserverTests(unittest.TestCase):
    def observer(self, **changes):
        values = dict(
            contract_id=CONTRACT, connection_id='connection-1', epoch_id='epoch-1',
            tick_size=Decimal('0.25'), entitlement_evidence_id='local-capture',
        )
        values.update(changes)
        return EmpiricalDepthObserver(**values)

    def apply(self, observer, sequence, kind, price, quantity, seconds,
              phase=SubscriptionPhase.POST_ACK, connection='connection-1',
              epoch='epoch-1', event_seconds=None):
        received = BASE + timedelta(seconds=seconds)
        event_time = BASE + timedelta(
            seconds=seconds if event_seconds is None else event_seconds)
        return observer.apply(
            payload(kind, price, quantity, event_time),
            DepthEnvelope('projectx', CONTRACT, connection, epoch, event_time,
                          received, sequence),
            phase,
        )

    def populate(self, observer, *, phase=SubscriptionPhase.POST_ACK, start_sequence=1,
                 start_seconds=0, connection='connection-1', epoch='epoch-1'):
        view = None
        sequence = start_sequence
        for index in range(5):
            view = self.apply(observer, sequence, 2, 100 - index * .25, index + 1,
                              start_seconds + index * .1, phase, connection, epoch)
            sequence += 1
            view = self.apply(observer, sequence, 1, 100.25 + index * .25, index + 2,
                              start_seconds + index * .1 + .05, phase, connection, epoch)
            sequence += 1
        return view, sequence

    def eligible(self, observer=None):
        observer = observer or self.observer()
        _, sequence = self.populate(observer)
        view = self.apply(observer, sequence, 0, 0, 0, 2.1)
        return observer, view, sequence + 1

    def test_normal_eligibility_is_explicitly_empirical_and_never_authorized(self):
        _, view, _ = self.eligible()
        self.assertEqual(view.evidence.status, Status.READY)
        self.assertTrue(view.evidence.eligible)
        self.assertFalse(view.evidence.provider_verified)
        self.assertFalse(view.evidence.trading_authorized)
        self.assertFalse(view.evidence.snapshot_complete)
        self.assertEqual(view.evidence.minimum_observation_seconds, Decimal('2'))
        self.assertEqual(view.evidence.minimum_levels_per_side, 5)
        self.assertIsNotNone(view.book_metrics)
        self.assertEqual(view.book_metrics.spread_ticks.value, Decimal('1'))
        self.assertEqual(view.book_metrics.observed_n_level_imbalance.status, Status.READY)
        for metric in asdict(view.book_metrics).values():
            self.assertTrue(metric['empirical_basis'])
            self.assertFalse(metric['provider_verified'])
            self.assertFalse(metric['trading_authorized'])
            self.assertEqual(metric['observation_policy'], 'projectx-depth-shadow-research')

    def test_pre_ack_levels_and_short_warmup_do_not_become_eligible(self):
        pre = self.observer()
        _, sequence = self.populate(pre, phase=SubscriptionPhase.PRE_ACK)
        view = self.apply(pre, sequence, 0, 0, 0, 2.1)
        self.assertEqual(view.evidence.status, Status.WARMING)
        self.assertIn('POST_ACK_BID_SIDE_REQUIRED', view.evidence.reasons)
        self.assertIn('POST_ACK_ASK_SIDE_REQUIRED', view.evidence.reasons)

        warming = self.observer()
        _, sequence = self.populate(warming)
        view = self.apply(warming, sequence, 0, 0, 0, 1.5)
        self.assertEqual(view.evidence.status, Status.WARMING)
        self.assertIn('EMPIRICAL_OBSERVATION_WARMUP', view.evidence.reasons)
        self.assertIsNone(view.book_metrics.spread_ticks.value)

    def test_one_sided_and_delayed_side_events_cannot_warm_eligibility(self):
        one_sided = self.observer()
        for index in range(5):
            self.apply(one_sided, index + 1, 2, 100 - index * .25, 1, index * .1)
        view = self.apply(one_sided, 6, 0, 0, 0, 2.1)
        self.assertEqual(view.evidence.status, Status.WARMING)
        self.assertIn('ASK_LEVELS_REQUIRED', view.evidence.reasons)

        delayed = self.observer()
        view = self.apply(delayed, 1, 2, 100, 1, 11, event_seconds=0)
        self.assertEqual(view.evidence.status, Status.STALE)
        self.assertIn('BID_SIDE_EVENT_TIME_STALE', view.evidence.reasons)
        self.assertIsNone(view.evidence.last_bid_received_at)

    def test_side_freshness_latches_without_timer_and_unrelated_events_do_not_refresh(self):
        observer, ready, sequence = self.eligible()
        self.assertTrue(ready.evidence.eligible)
        self.apply(observer, sequence, 2, 100, 7, 5)
        self.apply(observer, sequence + 1, 0, 0, 0, 7)
        self.apply(observer, sequence + 2, 5, 100, 1, 8)
        stale = self.apply(observer, sequence + 3, 9, 100, 7, 10.45)
        self.assertEqual(stale.evidence.status, Status.STALE)
        self.assertEqual(stale.evidence.reasons, ('ASK_SIDE_STALE',))
        later = self.apply(observer, sequence + 4, 1, 100.25, 8, 10.5)
        self.assertEqual(later.evidence.status, Status.STALE)

    def test_sentinel_side_mutation_never_inherits_prior_side_freshness(self):
        observer, _, sequence = self.eligible()
        received = BASE + timedelta(seconds=2.2)
        sentinel = datetime(1, 1, 1, tzinfo=timezone.utc)
        view = observer.apply(
            payload(1, 100.25, 9, sentinel),
            DepthEnvelope('projectx', CONTRACT, 'connection-1', 'epoch-1',
                          sentinel, received, sequence),
            SubscriptionPhase.POST_ACK,
        )
        self.assertEqual(view.evidence.status, Status.INVALID)
        self.assertEqual(view.evidence.reasons, ('ASK_SIDE_SENTINEL_MUTATION',))
        self.assertIsNone(view.evidence.last_ask_received_at)
        self.assertFalse(view.evidence.eligible)

    def test_reset_restarts_warmup_and_gap_requires_explicit_epoch(self):
        observer, _, sequence = self.eligible()
        reset = self.apply(observer, sequence, 6, 0, 0, 2.2)
        self.assertEqual(reset.evidence.status, Status.WARMING)
        self.assertFalse(reset.evidence.eligible)
        self.assertIsNone(reset.evidence.first_post_ack_side_observation_at)
        self.assertIsNone(reset.adapter_view.snapshot)

        _, next_sequence = self.populate(
            observer, start_sequence=sequence + 1, start_seconds=2.3)
        still_warming = self.apply(observer, next_sequence, 0, 0, 0, 3)
        self.assertIn('EMPIRICAL_OBSERVATION_WARMUP', still_warming.evidence.reasons)

        gapped = self.apply(observer, next_sequence + 2, 2, 99, 1, 3.1)
        self.assertEqual(gapped.evidence.status, Status.INVALID)
        self.assertEqual(gapped.adapter_view.reasons, ('LOCAL_RECEIPT_DISCONTINUITY',))
        epoch = observer.begin_epoch('connection-1', 'epoch-2')
        self.assertEqual(epoch.evidence.status, Status.UNAVAILABLE)
        recovered = self.apply(
            observer, next_sequence + 3, 2, 100, 1, 3.2, epoch='epoch-2')
        self.assertEqual(recovered.evidence.status, Status.WARMING)

    def test_disconnect_and_fresh_reconnect_do_not_reuse_eligibility(self):
        observer, _, _ = self.eligible()
        disconnected = observer.disconnect()
        self.assertEqual(disconnected.evidence.status, Status.UNAVAILABLE)
        self.assertFalse(disconnected.evidence.eligible)

        replacement = self.observer(connection_id='connection-2', epoch_id='epoch-2')
        _, sequence = self.populate(
            replacement, connection='connection-2', epoch='epoch-2')
        warm = self.apply(
            replacement, sequence, 0, 0, 0, 1.5,
            connection='connection-2', epoch='epoch-2')
        self.assertEqual(warm.evidence.status, Status.WARMING)

    def test_foreign_and_malformed_input_cannot_poison_valid_wrapper_state(self):
        observer, before, sequence = self.eligible()
        with self.assertRaisesRegex(ValueError, 'foreign'):
            self.apply(
                observer, sequence, 2, 99, 1, 100,
                connection='connection-foreign')
        self.assertEqual(observer.view(now=BASE + timedelta(seconds=2.1)), before)

        malformed_time = BASE + timedelta(seconds=10.45)
        malformed = observer.apply(
            {}, envelope(sequence, malformed_time), SubscriptionPhase.POST_ACK)
        self.assertEqual(malformed.evidence.status, Status.INVALID)
        self.assertEqual(malformed.adapter_view.reasons,
                         ('MALFORMED_ACTIVE_STREAM_INPUT',))

    def test_view_rejects_time_before_last_receipt_without_latching(self):
        observer, ready, _ = self.eligible()
        with self.assertRaisesRegex(ValueError, 'precedes'):
            observer.view(now=BASE)
        self.assertEqual(observer.view(now=BASE + timedelta(seconds=2.1)), ready)

    def test_config_bounds_are_strict(self):
        for changes in (
            {'minimum_observation_seconds': Decimal('0')},
            {'minimum_observation_seconds': Decimal('NaN')},
            {'minimum_observation_seconds': 2},
            {'side_max_age_seconds': Decimal('86401')},
            {'minimum_levels_per_side': 0},
            {'policy_version': ' '},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                EmpiricalDepthConfig(**changes)

    def test_idle_timer_expires_and_explicit_epoch_can_recover(self):
        observer, _, sequence = self.eligible()
        expired = observer.check_staleness(BASE + timedelta(seconds=10.5))
        self.assertEqual(expired.evidence.status, Status.STALE)
        self.assertFalse(expired.evidence.eligible)
        self.assertIsNone(expired.book_metrics.spread_ticks.value)
        observer.begin_epoch('connection-1', 'epoch-2')
        # Recovery cannot reuse the stale book or bypass its new observation window.
        _, following = self.populate(
            observer, start_sequence=sequence, start_seconds=11, epoch='epoch-2')
        ready = self.apply(observer, following, 0, 0, 0, 13.1, epoch='epoch-2')
        self.assertTrue(ready.evidence.eligible)
        self.assertFalse(ready.evidence.provider_verified)

    def test_locked_book_cannot_be_repaired_by_a_later_level_update(self):
        observer, _, sequence = self.eligible()
        locked = self.apply(observer, sequence, 2, 100.25, 5, 2.2)
        self.assertEqual(locked.evidence.status, Status.INVALID)
        self.assertIn('LOCKED_OBSERVED_BOOK', locked.evidence.reasons)
        repaired = self.apply(observer, sequence + 1, 2, 100.25, 0, 2.3)
        self.assertEqual(repaired.evidence.status, Status.INVALID)
        self.assertIsNone(repaired.book_metrics.spread_ticks.value)

    def test_invalid_epoch_time_is_rejected_before_state_changes(self):
        observer, ready, _ = self.eligible()
        with self.assertRaisesRegex(ValueError, 'aware datetime'):
            observer.begin_epoch('connection-1', 'epoch-2', now=datetime(2026, 9, 25))
        self.assertEqual(observer.view(now=BASE + timedelta(seconds=2.1)), ready)


if __name__ == '__main__':
    unittest.main()
