"""Fail-closed observations from sanitized ProjectX depth payloads.

This adapter intentionally exposes only a bounded, non-authoritative candidate
ladder.  ProjectX has not supplied a snapshot-complete marker, a provider
sequence, certified level-update semantics, or continuity recovery evidence.
Consequently no view from this module can be ``ready``.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Mapping

from .depth_contracts import (
    MAX_LEVELS_PER_SIDE,
    BookLevel,
    DepthCapabilityEvidence,
    DepthEnvelope,
    DepthScope,
    DepthSnapshot,
)


ADAPTER_SCHEMA_VERSION = 1
SEMANTICS_VERSION = "projectx-observational-absolute-volume-v1"
PROVIDER = "projectx"
MAX_EPOCHS_PER_ADAPTER = 1000


class SubscriptionPhase(str, Enum):
    PRE_ACK = "pre_ack"
    POST_ACK = "post_ack"


class ProjectXDepthStatus(str, Enum):
    WARMING = "warming_up"
    UNAVAILABLE = "unavailable"
    STALE = "stale"
    INVALID = "invalid"


@dataclass(frozen=True)
class ProjectXDepthDiagnostics:
    observations: int = 0
    pre_ack_observations: int = 0
    post_ack_observations: int = 0
    sentinel_startup_observations: int = 0
    resets: int = 0
    level_sets: int = 0
    level_deletes: int = 0
    absent_deletes: int = 0
    trade_at_price_observations: int = 0
    ignored_official_events: int = 0
    unknown_events: int = 0
    best_bid_price_mismatches: int = 0
    best_ask_price_mismatches: int = 0
    best_quantity_mismatches: int = 0
    best_price_matches: int = 0
    best_quantity_matches: int = 0
    receipt_discontinuities: int = 0
    malformed_active_inputs: int = 0
    processed_future_observations: int = 0


@dataclass(frozen=True)
class ProjectXDepthView:
    """Immutable candidate state; ``snapshot`` never claims completeness."""

    status: ProjectXDepthStatus
    reasons: tuple[str, ...]
    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    tick_size: Decimal
    generation: int
    snapshot: DepthSnapshot | None
    diagnostics: ProjectXDepthDiagnostics
    capability_evidence: DepthCapabilityEvidence
    last_envelope: DepthEnvelope | None
    adapter_schema_version: int = ADAPTER_SCHEMA_VERSION
    semantics_version: str = SEMANTICS_VERSION
    authoritative: bool = False
    ready: bool = False


def _identity(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} must be a nonempty trimmed string")
    return value


def _aware_utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be an aware datetime")
    return value.astimezone(timezone.utc)


class ProjectXDepthAdapter:
    """Single-writer ProjectX candidate-ladder observer.

    ``volume`` is treated as an absolute level quantity and zero as deletion
    only as an observational hypothesis.  Type-9/10 best notifications compare
    with, but never repair, the candidate.  Type-5 is trade-at-price evidence,
    not an aggressor print.  Callers must serialize all method calls.
    """

    def __init__(
        self,
        contract_id: str,
        connection_id: str,
        epoch_id: str,
        *,
        tick_size: Decimal = Decimal("0.25"),
        stale_after: timedelta = timedelta(seconds=10),
        entitlement_evidence_id: str | None = None,
    ):
        self._contract_id = _identity(contract_id, "contract_id")
        self._connection_id = _identity(connection_id, "connection_id")
        self._epoch_id = _identity(epoch_id, "epoch_id")
        if type(tick_size) is not Decimal or not tick_size.is_finite() or tick_size <= 0:
            raise ValueError("tick_size must be a finite positive Decimal")
        if not isinstance(stale_after, timedelta) or stale_after <= timedelta(0):
            raise ValueError("stale_after must be a positive timedelta")
        if entitlement_evidence_id is not None:
            _identity(entitlement_evidence_id, "entitlement_evidence_id")
        self._tick_size = tick_size
        self._stale_after = stale_after
        self._entitlement_evidence_id = entitlement_evidence_id
        self._bids: dict[int, int] = {}
        self._asks: dict[int, int] = {}
        self._status = ProjectXDepthStatus.UNAVAILABLE
        self._reasons = ("NO_OBSERVATIONS",)
        self._generation = 0
        self._diagnostics = ProjectXDepthDiagnostics()
        self._last_envelope: DepthEnvelope | None = None
        self._transport_pending = False
        self._last_receipt_sequence: int | None = None
        self._last_received_at: datetime | None = None
        self._receipt_highwater = 0
        self._received_at_highwater: datetime | None = None
        self._last_fresh_post_ack: datetime | None = None
        self._observed_post_ack_reference = False
        self._seen_post_ack = False
        self._recovery_required = False
        self._used_epoch_ids = {epoch_id}

    def _capability(self) -> DepthCapabilityEvidence:
        if self._observed_post_ack_reference and self._entitlement_evidence_id:
            return DepthCapabilityEvidence(
                PROVIDER,
                self._contract_id,
                entitlement=True,
                snapshot_bootstrap=None,
                update_semantics=None,
                continuity_recovery=None,
                reviewed_evidence_id=self._entitlement_evidence_id,
            )
        return DepthCapabilityEvidence(PROVIDER, self._contract_id)

    def view(self) -> ProjectXDepthView:
        snapshot = None
        if self._status is ProjectXDepthStatus.WARMING and not self._transport_pending and (self._bids or self._asks):
            bids = tuple(BookLevel(price, quantity) for price, quantity in
                         sorted(self._bids.items(), reverse=True))
            asks = tuple(BookLevel(price, quantity) for price, quantity in
                         sorted(self._asks.items()))
            # Crossing is rejected before publication; this construction is an
            # additional structural boundary, not a readiness assertion.
            snapshot = DepthSnapshot(
                self._last_envelope, self._tick_size, DepthScope.BOUNDED_DEPTH, bids, asks
            )
        return ProjectXDepthView(
            self._status, self._reasons, PROVIDER, self._contract_id,
            self._connection_id, self._epoch_id, self._tick_size,
            self._generation, snapshot, self._diagnostics, self._capability(),
            self._last_envelope,
        )

    def _clear(self) -> None:
        self._bids.clear()
        self._asks.clear()

    def _invalidate(self, reason: str, *, malformed: bool = False,
                    discontinuity: bool = False) -> ProjectXDepthView:
        self._clear()
        self._status = ProjectXDepthStatus.INVALID
        self._reasons = (reason,)
        self._recovery_required = True
        changes = {}
        if malformed:
            changes["malformed_active_inputs"] = self._diagnostics.malformed_active_inputs + 1
        if discontinuity:
            changes["receipt_discontinuities"] = self._diagnostics.receipt_discontinuities + 1
        if changes:
            self._diagnostics = replace(self._diagnostics, **changes)
        return self.view()

    def _active_identity(self, envelope: DepthEnvelope) -> bool:
        return (
            envelope.provider == PROVIDER
            and envelope.contract_id == self._contract_id
            and envelope.connection_id == self._connection_id
            and envelope.epoch_id == self._epoch_id
        )

    def _price_ticks(self, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError
        try:
            price = Decimal(str(value))
            ticks = price / self._tick_size
        except (InvalidOperation, ValueError, ZeroDivisionError):
            raise ValueError from None
        integral = ticks.to_integral_value()
        if not price.is_finite() or price <= 0 or ticks != integral or integral > 2_147_483_647:
            raise ValueError
        return int(integral)

    @staticmethod
    def _quantity(value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            raise ValueError from None
        integral = number.to_integral_value()
        if not number.is_finite() or number < 0 or number != integral or integral > 1_000_000_000_000:
            raise ValueError
        return int(integral)

    @staticmethod
    def _bounded_number(value: object) -> Decimal:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            raise ValueError from None
        if not number.is_finite() or abs(number) > Decimal("1000000000"):
            raise ValueError
        return number

    @staticmethod
    def _event_time(value: object) -> datetime:
        if not isinstance(value, str) or not 1 <= len(value) <= 64:
            raise ValueError
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError from None
        return _aware_utc(parsed, "timestamp")

    def apply(
        self,
        payload: Mapping[str, object],
        envelope: DepthEnvelope,
        phase: SubscriptionPhase | str,
        *, processed_at: datetime | None = None, transport_pending: bool = False,
    ) -> ProjectXDepthView:
        """Apply one already-sanitized observation in local receipt order."""
        if isinstance(envelope, DepthEnvelope) and not self._active_identity(envelope):
            raise ValueError("foreign depth identity")
        if self._recovery_required:
            return self.view()
        if not isinstance(envelope, DepthEnvelope):
            return self._invalidate("MALFORMED_ACTIVE_STREAM_INPUT", malformed=True)
        if type(transport_pending) is not bool:
            raise ValueError('transport_pending must be a boolean')
        self._transport_pending = transport_pending
        # Optional recorded processing availability, used only by the research
        # collector/replay. Original event/receipt clocks remain unchanged. The
        # default strict path still rejects every event later than receipt.
        if processed_at is not None:
            processed_at = _aware_utc(processed_at, 'processed_at')
            if processed_at < max(envelope.event_time, envelope.received_at):
                return self._invalidate('DEPTH_NOT_YET_AVAILABLE')

        # Receipt order, not provider event time, is the mutation order.
        expected = self._receipt_highwater + 1
        if envelope.receipt_sequence != expected:
            self._receipt_highwater = max(envelope.receipt_sequence, self._receipt_highwater)
            return self._invalidate("LOCAL_RECEIPT_DISCONTINUITY", discontinuity=True)
        if self._received_at_highwater is not None:
            if envelope.received_at < self._received_at_highwater:
                self._receipt_highwater = envelope.receipt_sequence
                return self._invalidate("RECEIVE_TIME_REGRESSION", discontinuity=True)
            if envelope.received_at - self._received_at_highwater > self._stale_after:
                self._receipt_highwater = envelope.receipt_sequence
                self._received_at_highwater = envelope.received_at
                self._last_receipt_sequence = envelope.receipt_sequence
                self._last_received_at = envelope.received_at
                self._last_envelope = envelope
                self._clear()
                self._status = ProjectXDepthStatus.STALE
                self._reasons = ("LOCAL_RECEIPT_GAP_STALE",)
                self._recovery_required = True
                return self.view()
        self._last_receipt_sequence = envelope.receipt_sequence
        self._receipt_highwater = envelope.receipt_sequence
        self._received_at_highwater = envelope.received_at
        self._last_received_at = envelope.received_at
        self._last_envelope = envelope

        try:
            phase_value = phase if isinstance(phase, SubscriptionPhase) else SubscriptionPhase(phase)
            if not isinstance(payload, Mapping):
                raise ValueError
            if set(payload) != {"timestamp", "type", "price", "volume", "currentVolume"}:
                raise ValueError
            event_type = payload["type"]
            if isinstance(event_type, bool) or type(event_type) is not int or not -1000 <= event_type <= 1000:
                raise ValueError
            event_time = self._event_time(payload["timestamp"])
            if event_time != envelope.event_time:
                raise ValueError
            if event_time > envelope.received_at:
                if processed_at is None or event_time-envelope.received_at > timedelta(seconds=1):
                    return self._invalidate("FUTURE_EVENT_TIME")
                self._diagnostics = replace(self._diagnostics,
                    processed_future_observations=self._diagnostics.processed_future_observations+1)
            # All canonical fields remain structurally checked even where their
            # meaning is deliberately not used.
            self._bounded_number(payload["price"])
            price_ticks = (self._price_ticks(payload["price"])
                           if event_type in (1, 2, 5, 9, 10) else None)
            quantity = self._quantity(payload["volume"])
            self._quantity(payload["currentVolume"])
        except (ValueError, TypeError, ArithmeticError):
            return self._invalidate("MALFORMED_ACTIVE_STREAM_INPUT", malformed=True)

        pre = phase_value is SubscriptionPhase.PRE_ACK
        if pre and self._seen_post_ack:
            return self._invalidate("SUBSCRIPTION_PHASE_REGRESSION")
        if not pre:
            self._seen_post_ack = True
        sentinel = event_time.year == 1
        changes = {
            "observations": self._diagnostics.observations + 1,
            "pre_ack_observations" if pre else "post_ack_observations":
                (self._diagnostics.pre_ack_observations if pre else
                 self._diagnostics.post_ack_observations) + 1,
        }
        if sentinel:
            changes["sentinel_startup_observations"] = self._diagnostics.sentinel_startup_observations + 1
        self._diagnostics = replace(self._diagnostics, **changes)

        if not pre and not sentinel:
            self._last_fresh_post_ack = envelope.received_at
            if 0 <= event_type <= 11:
                self._observed_post_ack_reference = True

        if event_type == 6:
            self._clear()
            self._generation += 1
            self._diagnostics = replace(self._diagnostics, resets=self._diagnostics.resets + 1)
        elif event_type in (1, 2):
            side = self._asks if event_type == 1 else self._bids
            if quantity == 0:
                if price_ticks in side:
                    del side[price_ticks]
                    self._diagnostics = replace(
                        self._diagnostics, level_deletes=self._diagnostics.level_deletes + 1
                    )
                else:
                    self._diagnostics = replace(
                        self._diagnostics, absent_deletes=self._diagnostics.absent_deletes + 1
                    )
            else:
                if price_ticks not in side and len(side) >= MAX_LEVELS_PER_SIDE:
                    return self._invalidate("CANDIDATE_LEVEL_LIMIT_EXCEEDED")
                side[price_ticks] = quantity
                self._diagnostics = replace(
                    self._diagnostics, level_sets=self._diagnostics.level_sets + 1
                )
        elif event_type in (9, 10):
            side = self._bids if event_type == 9 else self._asks
            best = (max(side) if event_type == 9 else min(side)) if side else None
            price_field = "best_bid_price_mismatches" if event_type == 9 else "best_ask_price_mismatches"
            if best == price_ticks:
                self._diagnostics = replace(
                    self._diagnostics, best_price_matches=self._diagnostics.best_price_matches + 1
                )
            else:
                self._diagnostics = replace(
                    self._diagnostics, **{price_field: getattr(self._diagnostics, price_field) + 1}
                )
            if side.get(price_ticks) == quantity:
                self._diagnostics = replace(
                    self._diagnostics, best_quantity_matches=self._diagnostics.best_quantity_matches + 1
                )
            else:
                self._diagnostics = replace(
                    self._diagnostics,
                    best_quantity_mismatches=self._diagnostics.best_quantity_mismatches + 1,
                )
        elif event_type == 5:
            self._diagnostics = replace(
                self._diagnostics,
                trade_at_price_observations=self._diagnostics.trade_at_price_observations + 1,
            )
        elif event_type in (0, 3, 4, 7, 8, 11):
            self._diagnostics = replace(
                self._diagnostics,
                ignored_official_events=self._diagnostics.ignored_official_events + 1,
            )
        else:
            self._diagnostics = replace(
                self._diagnostics, unknown_events=self._diagnostics.unknown_events + 1
            )

        if not self._transport_pending and self._bids and self._asks and max(self._bids) > min(self._asks):
            return self._invalidate("CROSSED_CANDIDATE_BOOK")

        self._status = ProjectXDepthStatus.WARMING
        reasons = ["SNAPSHOT_BOOTSTRAP_UNKNOWN", "UPDATE_SEMANTICS_HYPOTHESIS",
                   "CONTINUITY_UNKNOWN", "CANDIDATE_NON_AUTHORITATIVE"]
        if pre:
            reasons.append("PRE_ACK_OBSERVATION")
        if sentinel:
            reasons.append("SENTINEL_EVENT_TIME")
        self._reasons = tuple(reasons)
        return self.view()

    def check_staleness(self, as_of: datetime) -> ProjectXDepthView:
        now = _aware_utc(as_of, "as_of")
        if self._status is ProjectXDepthStatus.INVALID:
            return self.view()
        if self._last_received_at is not None and now < self._last_received_at:
            raise ValueError("as_of precedes the last local receipt")
        if (self._last_fresh_post_ack is not None
                and now - self._last_fresh_post_ack > self._stale_after) or (
                    self._last_fresh_post_ack is None
                    and self._last_received_at is not None
                    and now - self._last_received_at > self._stale_after
                ):
            self._clear()
            self._status = ProjectXDepthStatus.STALE
            self._reasons = (("POST_ACK_DATA_STALE",) if self._last_fresh_post_ack is not None
                             else ("STARTUP_OBSERVATION_STALE",))
            self._recovery_required = True
        return self.view()

    def disconnect(self) -> ProjectXDepthView:
        if self._status is not ProjectXDepthStatus.INVALID:
            self._clear()
            self._status = ProjectXDepthStatus.UNAVAILABLE
            self._reasons = ("CONNECTION_UNAVAILABLE",)
            self._recovery_required = True
        return self.view()

    def begin_epoch(self, connection_id: str, epoch_id: str) -> ProjectXDepthView:
        """Explicitly begin a new local epoch, including after invalidation."""
        new_connection = _identity(connection_id, "connection_id")
        new_epoch = _identity(epoch_id, "epoch_id")
        if new_connection != self._connection_id:
            raise ValueError("a new connection requires a new adapter")
        if new_epoch in self._used_epoch_ids:
            raise ValueError("epoch identity was already used")
        if len(self._used_epoch_ids) >= MAX_EPOCHS_PER_ADAPTER:
            raise ValueError("epoch identity bound reached; create a new adapter")
        self._used_epoch_ids.add(new_epoch)
        self._epoch_id = new_epoch
        self._clear()
        self._status = ProjectXDepthStatus.UNAVAILABLE
        self._reasons = ("NEW_EPOCH_NO_OBSERVATIONS",)
        self._generation += 1
        self._last_envelope = None
        self._transport_pending = False
        self._last_receipt_sequence = None
        self._last_received_at = None
        self._last_fresh_post_ack = None
        self._observed_post_ack_reference = False
        self._seen_post_ack = False
        self._recovery_required = False
        return self.view()
