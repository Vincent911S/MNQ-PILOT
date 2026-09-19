"""Deterministic tests for the synthetic-only bounded depth book."""
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pilot.depth_book import BookReason, BookStatus, SyntheticDepthBook
from pilot.depth_contracts import (
    MAX_LEVELS_PER_SIDE,
    BookLevel,
    BookSide,
    DepthEnvelope,
    DepthOperation,
    DepthScope,
    DepthSnapshot,
    DepthUpdate,
)


NOW = datetime(2026, 9, 18, 16, tzinfo=timezone.utc)
TICK = Decimal('0.25')


def envelope(receipt, provider_sequence=None, **changes):
    values = dict(provider='synthetic', contract_id='MNQZ6', connection_id='connection-1',
                  epoch_id='epoch-1', event_time=NOW+timedelta(seconds=receipt),
                  received_at=NOW+timedelta(seconds=receipt, milliseconds=5),
                  receipt_sequence=receipt, provider_sequence=provider_sequence)
    values.update(changes)
    return DepthEnvelope(**values)


def snapshot(receipt=1, provider_sequence=None, bids=None, asks=None, **changes):
    return DepthSnapshot(envelope(receipt, provider_sequence, **changes), TICK,
                         DepthScope.BOUNDED_DEPTH,
                         bids if bids is not None else (BookLevel(100, 2), BookLevel(99, 3)),
                         asks if asks is not None else (BookLevel(101, 4), BookLevel(102, 5)))


def update(receipt, side=BookSide.BID, operation=DepthOperation.SET,
           price=100, quantity=7, provider_sequence=None, **changes):
    return DepthUpdate(envelope(receipt, provider_sequence, **changes), TICK,
                       side, operation, price, quantity)


class SyntheticDepthBookTests(unittest.TestCase):
    def book(self, **changes):
        values = dict(contract_id='MNQZ6', connection_id='connection-1', epoch_id='epoch-1',
                      tick_size=TICK, max_age_seconds=5)
        values.update(changes)
        return SyntheticDepthBook(**values)

    def test_constructor_and_explicit_freshness_validation(self):
        for changes in (dict(contract_id=''), dict(connection_id=' connection-1'),
                        dict(tick_size=0.25), dict(tick_size=Decimal('NaN')),
                        dict(max_age_seconds=True), dict(max_age_seconds=0),
                        dict(max_age_seconds=float('nan')), dict(max_age_seconds=Decimal('Infinity'))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.book(**changes)
        book = self.book()
        self.assertEqual((book.view().status, book.view().reason),
                         (BookStatus.EMPTY, BookReason.AWAITING_SNAPSHOT))
        with self.assertRaises(ValueError):
            book.check_freshness(datetime(2026, 9, 18))
        for name, value in (('provider', 'projectx'), ('contract_id', 'MESZ6'),
                            ('connection_id', 'connection-2'),
                            ('epoch_id', 'epoch-2'), ('tick_size', Decimal('0.50')),
                            ('max_age_seconds', Decimal('10'))):
            with self.subTest(name=name), self.assertRaises(AttributeError):
                setattr(book, name, value)

    def test_bootstrap_is_observed_not_ready_and_view_is_immutable(self):
        book = self.book()
        view = book.bootstrap(snapshot())
        self.assertEqual((view.status, view.reason),
                         (BookStatus.OBSERVED, BookReason.SYNTHETIC_DEPTH_OBSERVED))
        self.assertEqual(view.bids, (BookLevel(100, 2), BookLevel(99, 3)))
        self.assertEqual(view.receipt_watermark, 1)
        self.assertEqual(view.seen_receipt_high_watermark, 1)
        with self.assertRaises(FrozenInstanceError):
            view.status = BookStatus.INVALID
        with self.assertRaises(AttributeError):
            view.bids.append(BookLevel(98, 1))

    def test_valid_set_delete_and_locked_book(self):
        book = self.book();book.bootstrap(snapshot())
        set_view = book.apply(update(2, price=100, quantity=9))
        self.assertEqual(set_view.bids[0], BookLevel(100, 9))
        delete_view = book.apply(update(3, side=BookSide.ASK, operation=DepthOperation.DELETE,
                                        price=101, quantity=None))
        self.assertEqual(delete_view.asks, (BookLevel(102, 5),))
        locked = book.apply(update(4, side=BookSide.BID, price=102, quantity=1))
        self.assertEqual((locked.bids[0].price_ticks, locked.asks[0].price_ticks), (102, 102))

    def test_update_before_bootstrap_and_foreign_inputs_do_not_poison(self):
        empty = self.book()
        with self.assertRaises(ValueError):
            empty.apply(update(1))
        self.assertEqual(empty.status, BookStatus.EMPTY)
        book = self.book();before = book.bootstrap(snapshot())
        foreign = (
            update(2, provider='projectx'), update(2, contract_id='MESZ6'),
            update(2, connection_id='connection-2'), update(2, epoch_id='epoch-2'),
        )
        for value in foreign:
            with self.subTest(value=value), self.assertRaises(ValueError):
                book.apply(value)
            self.assertEqual(book.view(), before)
        wrong_tick = DepthUpdate(envelope(2), Decimal('0.50'), BookSide.BID,
                                 DepthOperation.SET, 100, 7)
        with self.assertRaises(ValueError):
            book.apply(wrong_tick)
        self.assertEqual(book.view(), before)

    def test_sequence_and_timestamp_errors_invalidate_and_retain_watermarks(self):
        cases = (
            (update(1), BookReason.RECEIPT_DUPLICATE),
            (update(3), BookReason.RECEIPT_GAP),
            (update(2, event_time=NOW), BookReason.EVENT_TIME_REGRESSION),
            (update(2, received_at=NOW), BookReason.RECEIVED_AT_REGRESSION),
        )
        for bad, reason in cases:
            with self.subTest(reason=reason):
                book = self.book();book.bootstrap(snapshot())
                view = book.apply(bad)
                self.assertEqual((view.status, view.reason, view.bids),
                                 (BookStatus.INVALID, reason, ()))
                self.assertEqual(view.receipt_watermark, 1)
                with self.assertRaises(ValueError):
                    book.apply(update(2))
        book = self.book();book.bootstrap(snapshot());book.apply(update(2))
        self.assertEqual(book.apply(update(1)).reason, BookReason.RECEIPT_REGRESSION)

    def test_provider_sequence_mode_is_fixed_and_strict(self):
        for bad, reason in (
            (update(2, provider_sequence=None), BookReason.PROVIDER_SEQUENCE_MISSING),
            (update(2, provider_sequence=10), BookReason.PROVIDER_SEQUENCE_DUPLICATE),
            (update(2, provider_sequence=12), BookReason.PROVIDER_SEQUENCE_GAP),
        ):
            with self.subTest(reason=reason):
                book = self.book();book.bootstrap(snapshot(provider_sequence=10))
                self.assertEqual(book.apply(bad).reason, reason)
        book = self.book();book.bootstrap(snapshot())
        self.assertEqual(book.apply(update(2, provider_sequence=1)).reason,
                         BookReason.PROVIDER_SEQUENCE_MODE_SWITCH)
        book = self.book();book.bootstrap(snapshot(provider_sequence=10))
        book.apply(update(2, provider_sequence=11))
        self.assertEqual(book.apply(update(3, provider_sequence=9)).reason,
                         BookReason.PROVIDER_SEQUENCE_REGRESSION)

    def test_atomic_cross_delete_and_bound_failures_clear_levels(self):
        cases = (
            (lambda book: book.apply(update(2, side=BookSide.ASK,
                                            operation=DepthOperation.DELETE,
                                            price=103, quantity=None)), BookReason.DELETE_MISSING_LEVEL),
            (lambda book: book.apply(update(2, side=BookSide.BID, price=103, quantity=1)),
             BookReason.CROSSED_BOOK),
        )
        for operation, reason in cases:
            with self.subTest(reason=reason):
                book = self.book();book.bootstrap(snapshot())
                view = operation(book)
                self.assertEqual((view.status, view.reason, view.bids, view.asks),
                                 (BookStatus.INVALID, reason, (), ()))
                self.assertEqual(view.receipt_watermark, 1)

        bids = tuple(BookLevel(MAX_LEVELS_PER_SIDE-index, 1)
                     for index in range(MAX_LEVELS_PER_SIDE))
        book = self.book();book.bootstrap(snapshot(bids=bids, asks=()))
        view = book.apply(update(2, price=MAX_LEVELS_PER_SIDE+1, quantity=1))
        self.assertEqual((view.reason, view.bids), (BookReason.LEVEL_LIMIT_EXCEEDED, ()))

    def test_stale_and_manual_invalid_cannot_be_revived_by_update(self):
        book = self.book();book.bootstrap(snapshot())
        boundary = book.check_freshness(NOW+timedelta(seconds=6, milliseconds=5))
        self.assertEqual(boundary.status, BookStatus.OBSERVED)
        stale = book.check_freshness(NOW+timedelta(seconds=6, milliseconds=6))
        self.assertEqual((stale.status, stale.reason, stale.bids),
                         (BookStatus.STALE, BookReason.MAX_AGE_EXCEEDED, ()))
        with self.assertRaises(ValueError):
            book.apply(update(2))
        manual = self.book();manual.bootstrap(snapshot());manual.invalidate(BookReason.DISCONNECTED)
        with self.assertRaises(ValueError):
            manual.apply(update(2))
        typed = self.book();typed.bootstrap(snapshot())
        with self.assertRaises(ValueError):
            typed.invalidate('reset')
        self.assertEqual(typed.status, BookStatus.OBSERVED)
        recovery = book.bootstrap(snapshot(3))
        self.assertEqual(recovery.status, BookStatus.OBSERVED)

    def test_recovery_snapshot_must_advance_retained_watermarks_and_mode(self):
        book = self.book();book.bootstrap(snapshot(provider_sequence=10))
        book.invalidate(BookReason.RESET)
        duplicate = book.bootstrap(snapshot(provider_sequence=10))
        self.assertEqual(duplicate.reason, BookReason.RECEIPT_DUPLICATE)
        recovered = book.bootstrap(snapshot(3, provider_sequence=12))
        self.assertEqual((recovered.status, recovered.receipt_watermark,
                          recovered.provider_watermark), (BookStatus.OBSERVED, 3, 12))
        book.invalidate(BookReason.RESET)
        missing = book.bootstrap(snapshot(4))
        self.assertEqual(missing.reason, BookReason.PROVIDER_SEQUENCE_MISSING)

    def test_recovery_cannot_reuse_identity_of_atomic_failure(self):
        book = self.book();book.bootstrap(snapshot(provider_sequence=10))
        failed = book.apply(update(2, side=BookSide.BID, price=103, quantity=1,
                                   provider_sequence=11))
        self.assertEqual(failed.reason, BookReason.CROSSED_BOOK)
        reused = book.bootstrap(snapshot(2, provider_sequence=11))
        self.assertEqual(reused.reason, BookReason.RECEIPT_DUPLICATE)
        recovered = book.bootstrap(snapshot(3, provider_sequence=12))
        self.assertEqual((recovered.status, recovered.receipt_watermark,
                          recovered.provider_watermark), (BookStatus.OBSERVED, 3, 12))

    def test_matching_updates_while_invalid_advance_inspectable_high_water(self):
        book = self.book();book.bootstrap(snapshot(provider_sequence=10))
        book.invalidate(BookReason.RESET)
        with self.assertRaises(ValueError):
            book.apply(update(100, provider_sequence=100))
        retained = book.view()
        self.assertEqual((retained.receipt_watermark, retained.provider_watermark), (1, 10))
        self.assertEqual((retained.seen_receipt_high_watermark,
                          retained.seen_provider_high_watermark), (100, 100))
        rejected = book.bootstrap(snapshot(5, provider_sequence=50))
        self.assertEqual(rejected.status, BookStatus.INVALID)
        recovered = book.bootstrap(snapshot(101, provider_sequence=101))
        self.assertEqual(recovered.status, BookStatus.OBSERVED)

    def test_equal_timestamps_are_allowed_and_replay_is_deterministic(self):
        messages = (
            snapshot(provider_sequence=20),
            update(2, provider_sequence=21, event_time=NOW+timedelta(seconds=1),
                   received_at=NOW+timedelta(seconds=1, milliseconds=5)),
            update(3, BookSide.ASK, DepthOperation.DELETE, 101, None, 22,
                   event_time=NOW+timedelta(seconds=1),
                   received_at=NOW+timedelta(seconds=1, milliseconds=5)),
        )
        outputs = []
        for _ in range(2):
            book = self.book();trace = [book.bootstrap(messages[0])]
            trace.extend(book.apply(value) for value in messages[1:])
            outputs.append(trace)
        self.assertEqual(outputs[0], outputs[1])

    def test_top_of_book_snapshot_is_rejected_without_state_change(self):
        book = self.book()
        top = DepthSnapshot(envelope(1), TICK, DepthScope.TOP_OF_BOOK,
                            (BookLevel(100, 1),), (BookLevel(101, 1),))
        with self.assertRaises(ValueError):
            book.bootstrap(top)
        self.assertEqual(book.status, BookStatus.EMPTY)


if __name__ == '__main__':
    unittest.main()
