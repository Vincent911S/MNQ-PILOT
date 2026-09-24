"""Deterministic, bounded order-flow observations.

This module has no transport, UI, strategy, risk, or execution dependency.  Book
features are a pure calculation over immutable depth contracts.  Trade-flow
state is deliberately single-writer and describes only the locally observed
segment; local receipt sequences are never presented as exchange continuity.
"""
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum

from .depth_contracts import (
    MAX_LEVELS_PER_SIDE,
    DepthCapabilityEvidence,
    DepthScope,
    DepthSnapshot,
)
from .domain import trading_day
from .market_data import TradeEvent
from .readiness import Status


SCHEMA_VERSION = 1
CALCULATION_VERSION = 'order-flow-v1'


def _identity(value: object, name: str) -> None:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be an aware datetime')
    return value.astimezone(timezone.utc)


def _positive_decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f'{name} must be a positive finite number')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f'{name} must be a positive finite number') from None
    if not result.is_finite() or result <= 0:
        raise ValueError(f'{name} must be a positive finite number')
    return result


@dataclass(frozen=True)
class OrderFlowMetric:
    """One immutable value plus sufficient identity to audit its inputs."""

    name: str
    status: Status
    value: Decimal | None
    units: str
    reasons: tuple[str, ...]
    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    event_time: datetime | None
    received_at: datetime | None
    receipt_watermark: int | None
    provider_watermark: int | None
    observed_levels_per_side: int | None = None
    capability_evidence_id: str | None = None
    evaluated_at: datetime | None = None
    max_age_seconds: Decimal | None = None
    rolling_window_seconds: Decimal | None = None
    configured_levels_per_side: int | None = None
    schema_version: int = SCHEMA_VERSION
    calculation_version: str = CALCULATION_VERSION


@dataclass(frozen=True)
class BookOrderFlowMetrics:
    spread_points: OrderFlowMetric
    spread_ticks: OrderFlowMetric
    l1_volume_imbalance: OrderFlowMetric
    weighted_mid_points: OrderFlowMetric
    observed_n_level_imbalance: OrderFlowMetric


def book_order_flow_metrics(
    snapshot: DepthSnapshot,
    capability: DepthCapabilityEvidence,
    *,
    now: datetime,
    max_age_seconds: int | float | Decimal,
    top_n: int = 5,
) -> BookOrderFlowMetrics:
    """Calculate bounded book features without inferring unavailable depth.

    Ready values require reviewed entitlement, snapshot-bootstrap, update
    semantics and continuity/recovery evidence.  ``top_n`` always means the first observed N levels on each side;
    it never means a complete exchange book.
    """
    if not isinstance(snapshot, DepthSnapshot):
        raise ValueError('snapshot must be a DepthSnapshot')
    if not isinstance(capability, DepthCapabilityEvidence):
        raise ValueError('capability must be DepthCapabilityEvidence')
    current = _utc(now, 'now')
    maximum_age = _positive_decimal(max_age_seconds, 'max_age_seconds')
    if type(top_n) is not int or not 1 <= top_n <= MAX_LEVELS_PER_SIDE:
        raise ValueError('top_n must be within the snapshot level bound')
    envelope = snapshot.envelope
    identity = dict(
        provider=envelope.provider,
        contract_id=envelope.contract_id,
        connection_id=envelope.connection_id,
        epoch_id=envelope.epoch_id,
        event_time=envelope.event_time,
        received_at=envelope.received_at,
        receipt_watermark=envelope.receipt_sequence,
        provider_watermark=envelope.provider_sequence,
    )

    def metric(name, units, status, reasons, value=None, levels=None):
        return OrderFlowMetric(name, status, value, units, tuple(reasons),
                               observed_levels_per_side=levels,
                               capability_evidence_id=capability.reviewed_evidence_id,
                               evaluated_at=current, max_age_seconds=maximum_age,
                               configured_levels_per_side=(
                                   top_n if name == 'observed_n_level_imbalance' else None),
                               **identity)

    feature_specs = (
        ('spread_points', 'points'),
        ('spread_ticks', 'ticks'),
        ('l1_volume_imbalance', 'ratio'),
        ('weighted_mid_points', 'points'),
        ('observed_n_level_imbalance', 'ratio'),
    )

    def all_failed(status, reason):
        values = [metric(name, units, status, (reason,)) for name, units in feature_specs]
        return BookOrderFlowMetrics(*values)

    if (capability.provider != envelope.provider or
            capability.contract_id != envelope.contract_id):
        return all_failed(Status.INVALID, 'CAPABILITY_IDENTITY_MISMATCH')
    required = (capability.entitlement, capability.snapshot_bootstrap,
                capability.update_semantics, capability.continuity_recovery)
    if required != (True, True, True, True) or capability.reviewed_evidence_id is None:
        return all_failed(Status.UNAVAILABLE, 'CAPABILITY_NOT_VERIFIED')
    if envelope.received_at > current or envelope.event_time > current:
        return all_failed(Status.INVALID, 'FUTURE_OBSERVATION')
    age = Decimal(str((current - envelope.received_at).total_seconds()))
    if age > maximum_age:
        return all_failed(Status.STALE, 'MAX_AGE_EXCEEDED')
    if not snapshot.bids or not snapshot.asks:
        return all_failed(Status.UNAVAILABLE, 'TWO_SIDED_BOOK_REQUIRED')

    bid, ask = snapshot.bids[0], snapshot.asks[0]
    if bid.price_ticks >= ask.price_ticks:
        reason = 'LOCKED_BOOK' if bid.price_ticks == ask.price_ticks else 'CROSSED_BOOK'
        return all_failed(Status.INVALID, reason)
    spread_ticks = ask.price_ticks - bid.price_ticks
    l1_total = bid.quantity + ask.quantity
    imbalance = Decimal(bid.quantity - ask.quantity) / Decimal(l1_total)
    # Opposite-size weighted L1 mid.  This is a deterministic proxy, not a
    # calibrated or fitted microprice estimate.
    weighted_mid_ticks = (Decimal(ask.price_ticks) * bid.quantity +
                          Decimal(bid.price_ticks) * ask.quantity) / Decimal(l1_total)
    values = [
        metric('spread_points', 'points', Status.READY, (),
               Decimal(spread_ticks) * snapshot.tick_size, 1),
        metric('spread_ticks', 'ticks', Status.READY, (), Decimal(spread_ticks), 1),
        metric('l1_volume_imbalance', 'ratio', Status.READY, (), imbalance, 1),
        metric('weighted_mid_points', 'points', Status.READY, (),
               weighted_mid_ticks * snapshot.tick_size, 1),
    ]
    if snapshot.scope is not DepthScope.BOUNDED_DEPTH:
        bounded = metric('observed_n_level_imbalance', 'ratio', Status.UNAVAILABLE,
                         ('BOUNDED_DEPTH_REQUIRED',))
    elif len(snapshot.bids) < top_n or len(snapshot.asks) < top_n:
        bounded = metric('observed_n_level_imbalance', 'ratio', Status.UNAVAILABLE,
                         ('INSUFFICIENT_OBSERVED_LEVELS',),
                         levels=min(len(snapshot.bids), len(snapshot.asks)))
    else:
        bid_quantity = sum(level.quantity for level in snapshot.bids[:top_n])
        ask_quantity = sum(level.quantity for level in snapshot.asks[:top_n])
        value = Decimal(bid_quantity - ask_quantity) / Decimal(bid_quantity + ask_quantity)
        bounded = metric('observed_n_level_imbalance', 'ratio', Status.READY, (),
                         value, top_n)
    return BookOrderFlowMetrics(*values, bounded)


class TradeFlowReason(str, Enum):
    AWAITING_TRADE = 'awaiting_trade'
    OBSERVED_SEGMENT = 'observed_segment'
    RECEIPT_DUPLICATE = 'receipt_duplicate'
    RECEIPT_REGRESSION = 'receipt_regression'
    RECEIPT_GAP = 'receipt_gap'
    EVENT_TIME_REGRESSION = 'event_time_regression'
    RECEIVED_AT_REGRESSION = 'received_at_regression'
    EVENT_AFTER_RECEIPT = 'event_after_receipt'
    FOREIGN_IDENTITY = 'foreign_identity'
    DISCONNECTED = 'disconnected'
    RESET = 'reset'
    BUFFER_OVERFLOW = 'buffer_overflow'
    MAX_AGE_EXCEEDED = 'max_age_exceeded'
    SESSION_MISMATCH = 'session_mismatch'
    INVALID_TRADE_QUANTITY = 'invalid_trade_quantity'
    INVALID_TRADE_SIDE = 'invalid_trade_side'


@dataclass(frozen=True)
class TradeFlowSnapshot:
    status: Status
    reasons: tuple[str, ...]
    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    session_id: str
    first_sequence: int | None
    receipt_watermark: int | None
    event_time: datetime | None
    received_at: datetime | None
    continuity_basis: str
    rolling_window_seconds: Decimal
    max_age_seconds: Decimal
    max_events: int
    buy_volume: OrderFlowMetric
    sell_volume: OrderFlowMetric
    unknown_volume: OrderFlowMetric
    observed_segment_cumulative_delta: OrderFlowMetric
    classified_delta: OrderFlowMetric
    classified_volume_coverage: OrderFlowMetric
    rolling_trades_per_second: OrderFlowMetric
    rolling_contracts_per_second: OrderFlowMetric
    schema_version: int = SCHEMA_VERSION
    calculation_version: str = CALCULATION_VERSION


class ProjectXTradeFlowAccumulator:
    """Single-writer observed-segment trade flow with bounded rolling storage."""

    def __init__(
        self,
        *,
        contract_id: str,
        connection_id: str,
        epoch_id: str,
        session_id: str,
        rolling_window_seconds: int | float | Decimal,
        max_age_seconds: int | float | Decimal,
        max_events: int,
    ) -> None:
        for name, value in (('contract_id', contract_id), ('connection_id', connection_id),
                            ('epoch_id', epoch_id), ('session_id', session_id)):
            _identity(value, name)
        try:
            parsed_session = date.fromisoformat(session_id)
        except ValueError:
            raise ValueError('session_id must be an ISO trading-day date') from None
        if parsed_session.isoformat() != session_id:
            raise ValueError('session_id must be an ISO trading-day date')
        if type(max_events) is not int or max_events < 1:
            raise ValueError('max_events must be a positive integer')
        self._provider = 'projectx'
        self._contract_id = contract_id
        self._connection_id = connection_id
        self._epoch_id = epoch_id
        self._session_id = session_id
        self._window = _positive_decimal(rolling_window_seconds, 'rolling_window_seconds')
        self._max_age = _positive_decimal(max_age_seconds, 'max_age_seconds')
        self._max_events = max_events
        self._events = deque()
        self._status = Status.WARMING
        self._reason = TradeFlowReason.AWAITING_TRADE
        self._first_sequence = None
        self._first_received_at = None
        self._last = None
        self._buy = 0
        self._sell = 0
        self._unknown = 0

    @property
    def epoch_id(self) -> str:
        return self._epoch_id

    @property
    def status(self) -> Status:
        return self._status

    def _invalidate(self, reason: TradeFlowReason, status: Status = Status.INVALID) -> None:
        self._status = status
        self._reason = reason
        self._events.clear()

    def invalidate(self, reason: TradeFlowReason) -> None:
        if reason not in (TradeFlowReason.DISCONNECTED, TradeFlowReason.RESET):
            raise ValueError('Manual invalidation requires DISCONNECTED or RESET')
        self._invalidate(reason)

    def reset_epoch(self, *, connection_id: str, epoch_id: str, session_id: str) -> None:
        """Explicitly begin a new empty observed segment; identities must change."""
        _identity(epoch_id, 'epoch_id')
        _identity(session_id, 'session_id')
        _identity(connection_id, 'connection_id')
        try:
            parsed_session = date.fromisoformat(session_id)
        except ValueError:
            raise ValueError('session_id must be an ISO trading-day date') from None
        if parsed_session.isoformat() != session_id:
            raise ValueError('session_id must be an ISO trading-day date')
        if epoch_id == self._epoch_id or connection_id == self._connection_id:
            raise ValueError('reset requires new connection_id and epoch_id')
        self._connection_id = connection_id
        self._epoch_id = epoch_id
        self._session_id = session_id
        self._events.clear()
        self._status = Status.WARMING
        self._reason = TradeFlowReason.AWAITING_TRADE
        self._first_sequence = None
        self._first_received_at = None
        self._last = None
        self._buy = self._sell = self._unknown = 0

    def apply(self, event: TradeEvent) -> None:
        if self._status in (Status.INVALID, Status.STALE):
            raise ValueError('Invalid trade flow requires an explicit new epoch')
        if not isinstance(event, TradeEvent):
            raise ValueError('event must be a TradeEvent')
        if (event.provider != self._provider or event.contract_id != self._contract_id or
                event.connection_id != self._connection_id):
            raise ValueError('Trade event identity does not belong to this accumulator')
        if type(event.volume) is not int or event.volume <= 0:
            self._invalidate(TradeFlowReason.INVALID_TRADE_QUANTITY)
            return
        if type(event.side) is not int or event.side not in (-1, 0, 1):
            self._invalidate(TradeFlowReason.INVALID_TRADE_SIDE)
            return
        if trading_day(event.timestamp) != self._session_id:
            self._invalidate(TradeFlowReason.SESSION_MISMATCH)
            return
        if event.timestamp > event.received_at:
            self._invalidate(TradeFlowReason.EVENT_AFTER_RECEIPT)
            return
        if self._last is not None:
            if event.sequence == self._last.sequence:
                self._invalidate(TradeFlowReason.RECEIPT_DUPLICATE); return
            if event.sequence < self._last.sequence:
                self._invalidate(TradeFlowReason.RECEIPT_REGRESSION); return
            if event.sequence != self._last.sequence + 1:
                self._invalidate(TradeFlowReason.RECEIPT_GAP); return
            if event.timestamp < self._last.timestamp:
                self._invalidate(TradeFlowReason.EVENT_TIME_REGRESSION); return
            if event.received_at < self._last.received_at:
                self._invalidate(TradeFlowReason.RECEIVED_AT_REGRESSION); return
            elapsed = Decimal(str((event.received_at - self._last.received_at).total_seconds()))
            if elapsed > self._max_age:
                self._invalidate(TradeFlowReason.MAX_AGE_EXCEEDED, Status.STALE); return
        cutoff = event.received_at.timestamp() - float(self._window)
        while self._events and self._events[0].received_at.timestamp() <= cutoff:
            self._events.popleft()
        if len(self._events) >= self._max_events:
            self._invalidate(TradeFlowReason.BUFFER_OVERFLOW)
            return
        self._events.append(event)
        if self._first_sequence is None:
            self._first_sequence = event.sequence
            self._first_received_at = event.received_at
        if event.side > 0:
            self._buy += event.volume
        elif event.side < 0:
            self._sell += event.volume
        else:
            self._unknown += event.volume
        self._last = event
        self._status = Status.READY
        self._reason = TradeFlowReason.OBSERVED_SEGMENT

    def snapshot(self, *, now: datetime) -> TradeFlowSnapshot:
        current = _utc(now, 'now')
        last = self._last
        identity = dict(provider=self._provider, contract_id=self._contract_id,
                        connection_id=self._connection_id, epoch_id=self._epoch_id,
                        event_time=last.timestamp if last else None,
                        received_at=last.received_at if last else None,
                        receipt_watermark=last.sequence if last else None,
                        provider_watermark=None, evaluated_at=current,
                        max_age_seconds=self._max_age)

        status, reason = self._status, self._reason
        if last is not None and current < last.received_at:
            status, reason = Status.INVALID, TradeFlowReason.RECEIVED_AT_REGRESSION
        elif last is not None and status is Status.READY:
            age = Decimal(str((current - last.received_at).total_seconds()))
            if age > self._max_age:
                self._invalidate(TradeFlowReason.MAX_AGE_EXCEEDED, Status.STALE)
                status, reason = self._status, self._reason

        def metric(name, units, value, metric_status=status, reasons=None, window=None):
            why = (reason.value,) if reasons is None and metric_status is not Status.READY else ()
            if reasons is not None:
                why = tuple(reasons)
            return OrderFlowMetric(name, metric_status, value, units, why,
                                   rolling_window_seconds=window, **identity)

        available = status is Status.READY
        value = lambda number: Decimal(number) if available else None
        total = self._buy + self._sell + self._unknown
        classified = self._buy + self._sell
        delta_status = status
        delta_reasons = None
        delta_value = value(self._buy - self._sell)
        if available and self._unknown:
            delta_status = Status.UNAVAILABLE
            delta_reasons = ('UNKNOWN_TRADE_SIDE_PRESENT',)
            delta_value = None
        cutoff = current.timestamp() - float(self._window)
        window_events = (tuple(event for event in self._events
                               if cutoff < event.received_at.timestamp() <= current.timestamp())
                         if available else ())
        rolling_volume = sum(event.volume for event in window_events)
        window_ready = (available and self._first_received_at is not None and
                        Decimal(str((current - self._first_received_at).total_seconds()))
                        >= self._window)
        rolling_status = Status.READY if window_ready else (
            Status.WARMING if available else status)
        rolling_reasons = () if window_ready else (
            ('ROLLING_WINDOW_WARMING',) if available else None)
        return TradeFlowSnapshot(
            status, (reason.value,), self._provider, self._contract_id,
            self._connection_id, self._epoch_id, self._session_id,
            self._first_sequence, last.sequence if last else None,
            last.timestamp if last else None, last.received_at if last else None,
            'local_receipt_order_only; provider_exchange_continuity_unverified',
            self._window, self._max_age, self._max_events,
            metric('buy_volume', 'contracts', value(self._buy)),
            metric('sell_volume', 'contracts', value(self._sell)),
            metric('unknown_volume', 'contracts', value(self._unknown)),
            metric('observed_segment_cumulative_delta', 'contracts', delta_value,
                   delta_status, delta_reasons),
            metric('classified_delta', 'contracts', value(self._buy - self._sell)),
            metric('classified_volume_coverage', 'ratio',
                   Decimal(classified) / Decimal(total) if available and total else None),
            metric('rolling_trades_per_second', 'trades/second',
                   Decimal(len(window_events)) / self._window if window_ready else None,
                   rolling_status, rolling_reasons, self._window),
            metric('rolling_contracts_per_second', 'contracts/second',
                   Decimal(rolling_volume) / self._window if window_ready else None,
                   rolling_status, rolling_reasons, self._window),
        )
