"""Synthetic validation for provider-neutral depth input contracts."""
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pilot.depth_contracts import (
    MAX_LEVELS_PER_SIDE,
    BookLevel,
    BookSide,
    DepthCapabilityEvidence,
    DepthEnvelope,
    DepthOperation,
    DepthScope,
    DepthSnapshot,
    DepthUpdate,
)


NOW = datetime(2026, 9, 18, 12, tzinfo=timezone(timedelta(hours=-4)))


def envelope(**changes):
    values = dict(provider='synthetic', contract_id='MNQZ6', connection_id='connection-1',
                  epoch_id='epoch-1', event_time=NOW, received_at=NOW+timedelta(milliseconds=5),
                  receipt_sequence=1, provider_sequence=None)
    values.update(changes)
    return DepthEnvelope(**values)


class EnvelopeTests(unittest.TestCase):
    def test_normalizes_aware_times_to_utc_and_keeps_sequences_distinct(self):
        value = envelope(receipt_sequence=7, provider_sequence=42)
        self.assertEqual(value.event_time.tzinfo, timezone.utc)
        self.assertEqual(value.event_time.hour, 16)
        self.assertEqual((value.receipt_sequence, value.provider_sequence), (7, 42))

    def test_rejects_naive_times_invalid_identity_sequences_and_schema(self):
        invalid = (
            dict(event_time=datetime(2026, 1, 1)), dict(received_at=datetime(2026, 1, 1)),
            dict(provider=''), dict(contract_id=' MNQZ6'), dict(connection_id=''), dict(epoch_id=' '),
            dict(receipt_sequence=0), dict(receipt_sequence=True), dict(provider_sequence=-1),
            dict(provider_sequence=True), dict(schema_version=2), dict(schema_version=True),
        )
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                envelope(**change)

    def test_is_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            envelope().receipt_sequence = 2


class SnapshotTests(unittest.TestCase):
    def test_bounded_snapshot_copies_mutable_inputs(self):
        bids = [BookLevel(100, 2), BookLevel(99, 3)]
        asks = [BookLevel(101, 4), BookLevel(102, 5)]
        value = DepthSnapshot(envelope(), Decimal('0.25'), DepthScope.BOUNDED_DEPTH, bids, asks)
        bids.clear(); asks.append(BookLevel(103, 6))
        self.assertEqual(value.bids, (BookLevel(100, 2), BookLevel(99, 3)))
        self.assertEqual(value.asks, (BookLevel(101, 4), BookLevel(102, 5)))
        self.assertIsInstance(value.bids, tuple)

    def test_level_rejects_nonpositive_and_bool_values(self):
        for args in ((0, 1), (-1, 1), (True, 1), (1, 0), (1, -1), (1, True)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                BookLevel(*args)

    def test_tick_size_requires_finite_positive_decimal(self):
        for tick_size in (0.25, Decimal('0'), Decimal('-0.25'), Decimal('NaN'),
                          Decimal('Infinity'), Decimal('-Infinity')):
            with self.subTest(tick_size=tick_size), self.assertRaises(ValueError):
                DepthSnapshot(envelope(), tick_size, DepthScope.BOUNDED_DEPTH, (), ())

    def test_rejects_unsorted_duplicate_crossed_or_malformed_levels(self):
        cases = (
            ([BookLevel(99, 1), BookLevel(100, 1)], []),
            ([BookLevel(100, 1), BookLevel(100, 2)], []),
            ([], [BookLevel(102, 1), BookLevel(101, 1)]),
            ([], [BookLevel(101, 1), BookLevel(101, 2)]),
            ([BookLevel(102, 1)], [BookLevel(101, 1)]),
            ([object()], []),
        )
        for bids, asks in cases:
            with self.subTest(bids=bids, asks=asks), self.assertRaises(ValueError):
                DepthSnapshot(envelope(), Decimal('0.25'), DepthScope.BOUNDED_DEPTH, bids, asks)

    def test_locked_book_is_noncrossed_and_top_of_book_is_bounded(self):
        locked = DepthSnapshot(envelope(), Decimal('0.25'), DepthScope.TOP_OF_BOOK,
                               [BookLevel(100, 1)], [BookLevel(100, 2)])
        self.assertEqual(locked.bids[0].price_ticks, locked.asks[0].price_ticks)
        with self.assertRaises(ValueError):
            DepthSnapshot(envelope(), Decimal('0.25'), DepthScope.TOP_OF_BOOK,
                          [BookLevel(100, 1), BookLevel(99, 1)], ())

    def test_rejects_more_than_bounded_levels(self):
        bids = tuple(BookLevel(MAX_LEVELS_PER_SIDE+1-index, 1)
                     for index in range(MAX_LEVELS_PER_SIDE+1))
        with self.assertRaises(ValueError):
            DepthSnapshot(envelope(), Decimal('0.25'), DepthScope.BOUNDED_DEPTH, bids, ())

    def test_generator_consumption_stops_at_overbound_sentinel(self):
        consumed = []
        def levels():
            for index in range(MAX_LEVELS_PER_SIDE + 10):
                consumed.append(index)
                yield BookLevel(MAX_LEVELS_PER_SIDE + 10 - index, 1)
        with self.assertRaises(ValueError):
            DepthSnapshot(envelope(), Decimal('0.25'), DepthScope.BOUNDED_DEPTH, levels(), ())
        self.assertEqual(len(consumed), MAX_LEVELS_PER_SIDE + 1)

    def test_rejects_wrong_envelope_or_scope_type(self):
        with self.assertRaises(ValueError):
            DepthSnapshot(object(), Decimal('0.25'), DepthScope.BOUNDED_DEPTH, (), ())
        with self.assertRaises(ValueError):
            DepthSnapshot(envelope(), Decimal('0.25'), 'bounded_depth', (), ())


class UpdateTests(unittest.TestCase):
    def test_set_and_delete_have_one_exact_quantity_rule(self):
        set_update = DepthUpdate(envelope(), Decimal('0.25'), BookSide.BID, DepthOperation.SET, 100, 5)
        delete_update = DepthUpdate(envelope(receipt_sequence=2), Decimal('0.25'), BookSide.ASK,
                                    DepthOperation.DELETE, 101, None)
        self.assertEqual(set_update.quantity, 5)
        self.assertIsNone(delete_update.quantity)
        for operation, quantity in ((DepthOperation.SET, None), (DepthOperation.SET, 0),
                                    (DepthOperation.SET, True), (DepthOperation.DELETE, 0),
                                    (DepthOperation.DELETE, 1), (DepthOperation.DELETE, False)):
            with self.subTest(operation=operation, quantity=quantity), self.assertRaises(ValueError):
                DepthUpdate(envelope(), Decimal('0.25'), BookSide.BID, operation, 100, quantity)

    def test_rejects_invalid_price_and_untyped_enums(self):
        for side, operation, price in ((BookSide.BID, DepthOperation.SET, 0),
                                       (BookSide.BID, DepthOperation.SET, True),
                                       ('bid', DepthOperation.SET, 100),
                                       (BookSide.BID, 'set', 100)):
            with self.subTest(side=side, operation=operation, price=price), self.assertRaises(ValueError):
                DepthUpdate(envelope(), Decimal('0.25'), side, operation, price, 1)

    def test_update_tick_size_is_explicit_and_validated(self):
        for tick_size in (0.25, Decimal('0'), Decimal('NaN'), Decimal('Infinity')):
            with self.subTest(tick_size=tick_size), self.assertRaises(ValueError):
                DepthUpdate(envelope(), tick_size, BookSide.BID, DepthOperation.SET, 100, 1)


class CapabilityEvidenceTests(unittest.TestCase):
    def test_defaults_are_unknown_and_do_not_claim_live_readiness(self):
        evidence = DepthCapabilityEvidence('synthetic', 'MNQZ6')
        self.assertEqual((evidence.entitlement, evidence.snapshot_bootstrap,
                          evidence.update_semantics, evidence.continuity_recovery),
                         (None, None, None, None))
        self.assertFalse(hasattr(evidence, 'live_ready'))

    def test_each_known_status_requires_reviewed_evidence(self):
        for field in ('entitlement', 'snapshot_bootstrap', 'update_semantics', 'continuity_recovery'):
            for status in (True, False):
                with self.subTest(field=field, status=status), self.assertRaises(ValueError):
                    DepthCapabilityEvidence('synthetic', 'MNQZ6', **{field: status})
        evidence = DepthCapabilityEvidence('synthetic', 'MNQZ6', entitlement=True,
            snapshot_bootstrap=False, update_semantics=True, continuity_recovery=False,
            reviewed_evidence_id='review-2026-09-18')
        self.assertTrue(evidence.entitlement)
        self.assertFalse(evidence.snapshot_bootstrap)

    def test_rejects_non_bool_status_bad_evidence_and_schema(self):
        for changes in (dict(entitlement=1, reviewed_evidence_id='review'),
                        dict(entitlement='yes', reviewed_evidence_id='review'),
                        dict(reviewed_evidence_id=' '), dict(schema_version=2), dict(schema_version=True)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                DepthCapabilityEvidence('synthetic', 'MNQZ6', **changes)


if __name__ == '__main__':
    unittest.main()
