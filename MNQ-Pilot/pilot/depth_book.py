"""Deterministic bounded order-book state for synthetic test messages only.

The book is deliberately a single-writer component: callers must serialize
access, and no lock or provider transport is hidden here.  ``OBSERVED`` means
only that a structurally valid synthetic snapshot and its subsequent updates
have been observed.  It is not evidence of provider completeness or readiness.

Freshness is never inferred during bootstrap or update.  A consumer must call
``check_freshness`` with an explicit aware time before relying on age metadata.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum

from .depth_contracts import (
    MAX_LEVELS_PER_SIDE,
    BookLevel,
    BookSide,
    DepthEnvelope,
    DepthOperation,
    DepthScope,
    DepthSnapshot,
    DepthUpdate,
)


class BookStatus(str, Enum):
    EMPTY = 'empty'
    OBSERVED = 'observed'
    INVALID = 'invalid'
    STALE = 'stale'


class BookReason(str, Enum):
    AWAITING_SNAPSHOT = 'awaiting_snapshot'
    SYNTHETIC_DEPTH_OBSERVED = 'synthetic_depth_observed'
    DISCONNECTED = 'disconnected'
    RESET = 'reset'
    RECEIPT_DUPLICATE = 'receipt_duplicate'
    RECEIPT_REGRESSION = 'receipt_regression'
    RECEIPT_GAP = 'receipt_gap'
    PROVIDER_SEQUENCE_MISSING = 'provider_sequence_missing'
    PROVIDER_SEQUENCE_MODE_SWITCH = 'provider_sequence_mode_switch'
    PROVIDER_SEQUENCE_DUPLICATE = 'provider_sequence_duplicate'
    PROVIDER_SEQUENCE_REGRESSION = 'provider_sequence_regression'
    PROVIDER_SEQUENCE_GAP = 'provider_sequence_gap'
    EVENT_TIME_REGRESSION = 'event_time_regression'
    RECEIVED_AT_REGRESSION = 'received_at_regression'
    DELETE_MISSING_LEVEL = 'delete_missing_level'
    LEVEL_LIMIT_EXCEEDED = 'level_limit_exceeded'
    CROSSED_BOOK = 'crossed_book'
    MAX_AGE_EXCEEDED = 'max_age_exceeded'


@dataclass(frozen=True)
class BookView:
    """Immutable copy of exposed synthetic book state and retained evidence."""

    status: BookStatus
    reason: BookReason
    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    tick_size: Decimal
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]
    last_envelope: DepthEnvelope | None
    receipt_watermark: int | None
    provider_watermark: int | None
    provider_sequence_mode: bool | None
    seen_receipt_high_watermark: int | None
    seen_provider_high_watermark: int | None
    seen_event_time_high_watermark: datetime | None
    seen_received_at_high_watermark: datetime | None


def _identity(value, name):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')


def _tick_size(value):
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise ValueError('tick_size must be a finite positive Decimal')


def _max_age(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError('max_age_seconds must be a positive finite number')
    try:
        normalized = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('max_age_seconds must be a positive finite number') from None
    if not normalized.is_finite() or normalized <= 0:
        raise ValueError('max_age_seconds must be a positive finite number')
    return normalized


def _utc(value, name):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be an aware datetime')
    return value.astimezone(timezone.utc)


class SyntheticDepthBook:
    """Bounded synthetic-only snapshot/update state machine.

    Identity and optional-provider-sequence mode are fixed for this object's
    lifetime.  Reconnects therefore require invalidating this instance and
    constructing a new one with the new connection/epoch identity.
    """

    def __init__(self, contract_id, connection_id, epoch_id, tick_size, max_age_seconds):
        for name, value in (('contract_id', contract_id), ('connection_id', connection_id),
                            ('epoch_id', epoch_id)):
            _identity(value, name)
        _tick_size(tick_size)
        self._provider = 'synthetic'
        self._contract_id = contract_id
        self._connection_id = connection_id
        self._epoch_id = epoch_id
        self._tick_size = tick_size
        self._max_age_seconds = _max_age(max_age_seconds)
        self._status = BookStatus.EMPTY
        self._reason = BookReason.AWAITING_SNAPSHOT
        self._bids = {}
        self._asks = {}
        self._last_envelope = None
        self._receipt_watermark = None
        self._provider_watermark = None
        self._provider_sequence_mode = None
        # Rejected in-identity messages also consume identities for recovery.
        # These bounds are deliberately separate from the last accepted view.
        self._seen_receipt = None
        self._seen_provider = None
        self._seen_event_time = None
        self._seen_received_at = None

    @property
    def provider(self):
        return self._provider

    @property
    def contract_id(self):
        return self._contract_id

    @property
    def connection_id(self):
        return self._connection_id

    @property
    def epoch_id(self):
        return self._epoch_id

    @property
    def tick_size(self):
        return self._tick_size

    @property
    def max_age_seconds(self):
        return self._max_age_seconds

    def view(self):
        bids = tuple(BookLevel(price, quantity)
                     for price, quantity in sorted(self._bids.items(), reverse=True))
        asks = tuple(BookLevel(price, quantity)
                     for price, quantity in sorted(self._asks.items()))
        return BookView(
            self._status,
            self._reason,
            self.provider,
            self.contract_id,
            self.connection_id,
            self.epoch_id,
            self.tick_size,
            bids,
            asks,
            self._last_envelope,
            self._receipt_watermark,
            self._provider_watermark,
            self._provider_sequence_mode,
            self._seen_receipt,
            self._seen_provider,
            self._seen_event_time,
            self._seen_received_at,
        )

    @property
    def status(self):
        return self._status

    def _reject_foreign(self, envelope, tick_size):
        if not isinstance(envelope, DepthEnvelope):
            raise ValueError('Depth message must carry a DepthEnvelope')
        if (envelope.provider != self.provider or envelope.contract_id != self.contract_id or
                envelope.connection_id != self.connection_id or envelope.epoch_id != self.epoch_id):
            raise ValueError('Depth message identity does not belong to this book')
        if tick_size != self.tick_size:
            raise ValueError('Depth message tick_size does not match this book')

    def _invalidate(self, reason):
        self._status = BookStatus.INVALID
        self._reason = reason
        self._bids = {}
        self._asks = {}
        return self.view()

    def invalidate(self, reason):
        if not isinstance(reason, BookReason) or reason not in (BookReason.DISCONNECTED,
                                                               BookReason.RESET):
            raise ValueError('Manual invalidation requires DISCONNECTED or RESET')
        return self._invalidate(reason)

    def _timestamp_reason(self, envelope):
        if self._seen_event_time is None:
            return None
        if envelope.event_time < self._seen_event_time:
            return BookReason.EVENT_TIME_REGRESSION
        if envelope.received_at < self._seen_received_at:
            return BookReason.RECEIVED_AT_REGRESSION
        return None

    def _retain_seen(self, envelope):
        self._seen_receipt = (envelope.receipt_sequence if self._seen_receipt is None else
                              max(self._seen_receipt, envelope.receipt_sequence))
        if envelope.provider_sequence is not None:
            self._seen_provider = (envelope.provider_sequence if self._seen_provider is None else
                                   max(self._seen_provider, envelope.provider_sequence))
        self._seen_event_time = (envelope.event_time if self._seen_event_time is None else
                                 max(self._seen_event_time, envelope.event_time))
        self._seen_received_at = (envelope.received_at if self._seen_received_at is None else
                                  max(self._seen_received_at, envelope.received_at))

    def _bootstrap_sequence_reason(self, envelope):
        if self._seen_receipt is not None:
            if envelope.receipt_sequence == self._seen_receipt:
                return BookReason.RECEIPT_DUPLICATE
            if envelope.receipt_sequence < self._seen_receipt:
                return BookReason.RECEIPT_REGRESSION
        present = envelope.provider_sequence is not None
        if self._provider_sequence_mode is not None and present != self._provider_sequence_mode:
            return (BookReason.PROVIDER_SEQUENCE_MISSING if self._provider_sequence_mode
                    else BookReason.PROVIDER_SEQUENCE_MODE_SWITCH)
        if present and self._seen_provider is not None:
            if envelope.provider_sequence == self._seen_provider:
                return BookReason.PROVIDER_SEQUENCE_DUPLICATE
            if envelope.provider_sequence < self._seen_provider:
                return BookReason.PROVIDER_SEQUENCE_REGRESSION
        return self._timestamp_reason(envelope)

    def bootstrap(self, snapshot):
        if not isinstance(snapshot, DepthSnapshot):
            raise ValueError('bootstrap requires a DepthSnapshot')
        self._reject_foreign(snapshot.envelope, snapshot.tick_size)
        if snapshot.scope is not DepthScope.BOUNDED_DEPTH:
            raise ValueError('SyntheticDepthBook requires BOUNDED_DEPTH snapshots')
        reason = self._bootstrap_sequence_reason(snapshot.envelope)
        if reason is not None:
            self._retain_seen(snapshot.envelope)
            return self._invalidate(reason)
        if self._provider_sequence_mode is None:
            self._provider_sequence_mode = snapshot.envelope.provider_sequence is not None
        self._bids = {level.price_ticks: level.quantity for level in snapshot.bids}
        self._asks = {level.price_ticks: level.quantity for level in snapshot.asks}
        self._retain_seen(snapshot.envelope)
        self._accept(snapshot.envelope)
        return self.view()

    def _update_sequence_reason(self, envelope):
        receipt = envelope.receipt_sequence
        expected = self._seen_receipt + 1
        if receipt == self._seen_receipt:
            return BookReason.RECEIPT_DUPLICATE
        if receipt < self._seen_receipt:
            return BookReason.RECEIPT_REGRESSION
        if receipt != expected:
            return BookReason.RECEIPT_GAP
        present = envelope.provider_sequence is not None
        if present != self._provider_sequence_mode:
            return (BookReason.PROVIDER_SEQUENCE_MISSING if self._provider_sequence_mode
                    else BookReason.PROVIDER_SEQUENCE_MODE_SWITCH)
        if present:
            provider = envelope.provider_sequence
            expected_provider = self._seen_provider + 1
            if provider == self._seen_provider:
                return BookReason.PROVIDER_SEQUENCE_DUPLICATE
            if provider < self._seen_provider:
                return BookReason.PROVIDER_SEQUENCE_REGRESSION
            if provider != expected_provider:
                return BookReason.PROVIDER_SEQUENCE_GAP
        return self._timestamp_reason(envelope)

    def _accept(self, envelope):
        self._last_envelope = envelope
        self._receipt_watermark = envelope.receipt_sequence
        if envelope.provider_sequence is not None:
            self._provider_watermark = envelope.provider_sequence
        self._status = BookStatus.OBSERVED
        self._reason = BookReason.SYNTHETIC_DEPTH_OBSERVED

    def apply(self, update):
        if not isinstance(update, DepthUpdate):
            raise ValueError('apply requires a DepthUpdate')
        self._reject_foreign(update.envelope, update.tick_size)
        if self._status is BookStatus.EMPTY:
            raise ValueError('A bounded snapshot is required before updates')
        if self._status is not BookStatus.OBSERVED:
            # A matching message seen after invalidation cannot make the book
            # usable, but its identity also cannot later be replayed as recovery.
            self._retain_seen(update.envelope)
            raise ValueError('An invalid or stale book requires a fresh snapshot')
        reason = self._update_sequence_reason(update.envelope)
        if reason is not None:
            self._retain_seen(update.envelope)
            return self._invalidate(reason)

        self._retain_seen(update.envelope)

        bids = dict(self._bids)
        asks = dict(self._asks)
        side = bids if update.side is BookSide.BID else asks
        if update.operation is DepthOperation.DELETE:
            if update.price_ticks not in side:
                return self._invalidate(BookReason.DELETE_MISSING_LEVEL)
            del side[update.price_ticks]
        else:
            side[update.price_ticks] = update.quantity

        if len(bids) > MAX_LEVELS_PER_SIDE or len(asks) > MAX_LEVELS_PER_SIDE:
            return self._invalidate(BookReason.LEVEL_LIMIT_EXCEEDED)
        if bids and asks and max(bids) > min(asks):
            return self._invalidate(BookReason.CROSSED_BOOK)
        self._bids, self._asks = bids, asks
        self._accept(update.envelope)
        return self.view()

    def check_freshness(self, now):
        now = _utc(now, 'now')
        if self._status is not BookStatus.OBSERVED:
            return self.view()
        if now < self._last_envelope.received_at:
            raise ValueError('now cannot precede the last accepted receipt time')
        age = Decimal(str((now - self._last_envelope.received_at).total_seconds()))
        if age > self.max_age_seconds:
            self._status = BookStatus.STALE
            self._reason = BookReason.MAX_AGE_EXCEEDED
            self._bids = {}
            self._asks = {}
        return self.view()
