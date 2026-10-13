"""Explicitly empirical ProjectX depth observations for shadow research.

This module composes the strict ProjectX candidate adapter.  It does not claim
provider verification, snapshot completion, exchange continuity, or trading
authorization.  Calls are single-writer and must remain serialized by callers.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Mapping

from .depth_contracts import MAX_LEVELS_PER_SIDE, DepthEnvelope
from .order_flow import (
    BookOrderFlowMetrics,
    ObservationalMetricMetadata,
    observational_book_order_flow_metrics,
)
from .projectx_depth import (
    ProjectXDepthAdapter,
    ProjectXDepthStatus,
    ProjectXDepthView,
    SubscriptionPhase,
)
from .readiness import Status


EMPIRICAL_SCHEMA_VERSION = 1
EMPIRICAL_SEMANTICS_VERSION = 'projectx-empirical-depth-observation-v1'
DEFAULT_EMPIRICAL_BASIS = (
    'volume_treated_as_absolute_level_quantity_empirical_assumption',
    'zero_treated_as_idempotent_level_delete_empirical_assumption',
    'reset_treated_as_candidate_clear_and_warmup_restart_empirical_assumption',
    'best_notifications_treated_as_independent_comparison_only',
    'eligibility_is_elapsed_two_sided_observation_not_snapshot_completion',
    'local_receipt_order_is_not_provider_or_exchange_continuity',
)


def _identity(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')
    return value


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be an aware datetime')
    return value.astimezone(timezone.utc)


def _bounded_positive_decimal(value: object, name: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise ValueError(f'{name} must be a positive finite Decimal')
    if value > Decimal('86400'):
        raise ValueError(f'{name} must not exceed one day')
    return value


@dataclass(frozen=True)
class EmpiricalDepthConfig:
    """Fixed heuristic policy; it is not a provider capability contract."""

    minimum_observation_seconds: Decimal = Decimal('2')
    minimum_levels_per_side: int = 5
    side_max_age_seconds: Decimal = Decimal('10')
    policy: str = 'projectx-depth-shadow-research'
    policy_version: str = '1'
    schema_version: int = EMPIRICAL_SCHEMA_VERSION

    def __post_init__(self):
        warmup = _bounded_positive_decimal(
            self.minimum_observation_seconds, 'minimum_observation_seconds')
        maximum = _bounded_positive_decimal(self.side_max_age_seconds, 'side_max_age_seconds')
        if warmup >= maximum:
            raise ValueError('minimum_observation_seconds must be less than side_max_age_seconds')
        if (type(self.minimum_levels_per_side) is not int or
                not 1 <= self.minimum_levels_per_side <= MAX_LEVELS_PER_SIDE):
            raise ValueError('minimum_levels_per_side must be within the depth bound')
        _identity(self.policy, 'policy')
        _identity(self.policy_version, 'policy_version')
        if type(self.schema_version) is not int or self.schema_version != EMPIRICAL_SCHEMA_VERSION:
            raise ValueError('unsupported empirical config schema version')


@dataclass(frozen=True)
class EmpiricalDepthEvidence:
    status: Status
    reasons: tuple[str, ...]
    eligible: bool
    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    generation: int
    evaluated_at: datetime
    event_time: datetime | None
    received_at: datetime | None
    receipt_watermark: int | None
    provider_watermark: int | None
    first_post_ack_side_observation_at: datetime | None
    last_bid_event_time: datetime | None
    last_bid_received_at: datetime | None
    last_ask_event_time: datetime | None
    last_ask_received_at: datetime | None
    observed_bid_levels: int
    observed_ask_levels: int
    minimum_observation_seconds: Decimal
    minimum_levels_per_side: int
    side_max_age_seconds: Decimal
    policy: str
    policy_version: str
    evidence_id: str
    empirical_basis: tuple[str, ...] = DEFAULT_EMPIRICAL_BASIS
    provider_verified: bool = False
    trading_authorized: bool = False
    snapshot_complete: bool = False
    mode: str = 'shadow_research_only'
    schema_version: int = EMPIRICAL_SCHEMA_VERSION
    semantics_version: str = EMPIRICAL_SEMANTICS_VERSION

    def __post_init__(self):
        if self.provider_verified is not False or self.trading_authorized is not False:
            raise ValueError('empirical evidence cannot authorize provider or trading use')
        if self.snapshot_complete is not False or self.mode != 'shadow_research_only':
            raise ValueError('empirical evidence cannot claim snapshot completion or live mode')


@dataclass(frozen=True)
class EmpiricalDepthView:
    adapter_view: ProjectXDepthView
    evidence: EmpiricalDepthEvidence
    book_metrics: BookOrderFlowMetrics | None


class EmpiricalDepthObserver:
    """Single-writer empirical metric wrapper for live or replayed observations."""

    def __init__(
        self,
        contract_id: str,
        connection_id: str,
        epoch_id: str,
        *,
        tick_size: Decimal = Decimal('0.25'),
        config: EmpiricalDepthConfig | None = None,
        entitlement_evidence_id: str | None = None,
    ) -> None:
        self._config = config if config is not None else EmpiricalDepthConfig()
        if not isinstance(self._config, EmpiricalDepthConfig):
            raise ValueError('config must be EmpiricalDepthConfig')
        self._adapter = ProjectXDepthAdapter(
            contract_id, connection_id, epoch_id, tick_size=tick_size,
            stale_after=timedelta(seconds=float(self._config.side_max_age_seconds)),
            entitlement_evidence_id=entitlement_evidence_id,
        )
        self._first_post_ack_side_observation_at: datetime | None = None
        self._last_bid_event_time: datetime | None = None
        self._last_bid_received_at: datetime | None = None
        self._last_ask_event_time: datetime | None = None
        self._last_ask_received_at: datetime | None = None
        self._latched_status: Status | None = None
        self._latched_reasons: tuple[str, ...] = ()
        self._last_evaluated_at: datetime | None = None

    def _clear_observation_window(self) -> None:
        self._first_post_ack_side_observation_at = None
        self._last_bid_event_time = None
        self._last_bid_received_at = None
        self._last_ask_event_time = None
        self._last_ask_received_at = None

    def _latch(self, status: Status, *reasons: str) -> None:
        priority = {Status.UNAVAILABLE: 1, Status.STALE: 2, Status.INVALID: 3}
        if (self._latched_status is None or
                priority.get(status, 0) > priority.get(self._latched_status, 0)):
            self._latched_status = status
            self._latched_reasons = tuple(reasons)

    def _expire_sides(self, as_of: datetime) -> None:
        if self._latched_status is not None:
            return
        maximum = self._config.side_max_age_seconds
        for side, event_time, received_at in (
            ('BID', self._last_bid_event_time, self._last_bid_received_at),
            ('ASK', self._last_ask_event_time, self._last_ask_received_at),
        ):
            if event_time is None or received_at is None:
                continue
            if as_of < event_time or as_of < received_at:
                self._latch(Status.INVALID, f'{side}_SIDE_TIME_REGRESSION')
                return
            event_age = Decimal(str((as_of - event_time).total_seconds()))
            receipt_age = Decimal(str((as_of - received_at).total_seconds()))
            if event_age >= maximum or receipt_age >= maximum:
                self._latch(Status.STALE, f'{side}_SIDE_STALE')
                return

    @staticmethod
    def _mapped_status(view: ProjectXDepthView) -> tuple[Status, tuple[str, ...]]:
        mapping = {
            ProjectXDepthStatus.UNAVAILABLE: Status.UNAVAILABLE,
            ProjectXDepthStatus.WARMING: Status.WARMING,
            ProjectXDepthStatus.STALE: Status.STALE,
            ProjectXDepthStatus.INVALID: Status.INVALID,
        }
        return mapping[view.status], view.reasons

    def _evaluate(self, view: ProjectXDepthView, now: datetime) -> EmpiricalDepthView:
        current = _utc(now, 'now')
        self._expire_sides(current)
        snapshot = view.snapshot
        if self._latched_status is not None:
            status, reasons = self._latched_status, self._latched_reasons
        else:
            status, reasons = self._mapped_status(view)
            if status is Status.WARMING:
                reasons_list = []
                if snapshot is None or not snapshot.bids:
                    reasons_list.append('BID_LEVELS_REQUIRED')
                if snapshot is None or not snapshot.asks:
                    reasons_list.append('ASK_LEVELS_REQUIRED')
                if self._last_bid_received_at is None:
                    reasons_list.append('POST_ACK_BID_SIDE_REQUIRED')
                if self._last_ask_received_at is None:
                    reasons_list.append('POST_ACK_ASK_SIDE_REQUIRED')
                if snapshot is not None:
                    if len(snapshot.bids) < self._config.minimum_levels_per_side:
                        reasons_list.append('MINIMUM_BID_LEVELS_NOT_OBSERVED')
                    if len(snapshot.asks) < self._config.minimum_levels_per_side:
                        reasons_list.append('MINIMUM_ASK_LEVELS_NOT_OBSERVED')
                    if snapshot.bids and snapshot.asks and (
                            snapshot.bids[0].price_ticks == snapshot.asks[0].price_ticks):
                        self._latch(Status.INVALID, 'LOCKED_OBSERVED_BOOK')
                        status, reasons_list = Status.INVALID, ['LOCKED_OBSERVED_BOOK']
                if self._first_post_ack_side_observation_at is None:
                    reasons_list.append('POST_ACK_OBSERVATION_REQUIRED')
                else:
                    elapsed = Decimal(str(
                        (current - self._first_post_ack_side_observation_at).total_seconds()))
                    if elapsed < self._config.minimum_observation_seconds:
                        reasons_list.append('EMPIRICAL_OBSERVATION_WARMUP')
                if status is Status.WARMING and not reasons_list:
                    status = Status.READY
                reasons = tuple(reasons_list)

        bids = len(snapshot.bids) if snapshot is not None else 0
        asks = len(snapshot.asks) if snapshot is not None else 0
        watermark = view.last_envelope.receipt_sequence if view.last_envelope else 0
        evidence_id = (
            f'empirical:{self._config.policy}:{self._config.policy_version}:'
            f'{view.connection_id}:{view.epoch_id}:{view.generation}:{watermark}'
        )
        evidence = EmpiricalDepthEvidence(
            status=status, reasons=reasons, eligible=status is Status.READY,
            provider=view.provider, contract_id=view.contract_id,
            connection_id=view.connection_id, epoch_id=view.epoch_id,
            generation=view.generation, evaluated_at=current,
            event_time=(view.last_envelope.event_time if view.last_envelope else None),
            received_at=(view.last_envelope.received_at if view.last_envelope else None),
            receipt_watermark=(
                view.last_envelope.receipt_sequence if view.last_envelope else None),
            provider_watermark=(
                view.last_envelope.provider_sequence if view.last_envelope else None),
            first_post_ack_side_observation_at=self._first_post_ack_side_observation_at,
            last_bid_event_time=self._last_bid_event_time,
            last_bid_received_at=self._last_bid_received_at,
            last_ask_event_time=self._last_ask_event_time,
            last_ask_received_at=self._last_ask_received_at,
            observed_bid_levels=bids, observed_ask_levels=asks,
            minimum_observation_seconds=self._config.minimum_observation_seconds,
            minimum_levels_per_side=self._config.minimum_levels_per_side,
            side_max_age_seconds=self._config.side_max_age_seconds,
            policy=self._config.policy, policy_version=self._config.policy_version,
            evidence_id=evidence_id,
        )
        metrics = None
        if snapshot is not None:
            metadata = ObservationalMetricMetadata(
                evidence_id=evidence.evidence_id,
                empirical_basis=evidence.empirical_basis,
                observation_policy=evidence.policy,
                observation_policy_version=evidence.policy_version,
            )
            metrics = observational_book_order_flow_metrics(
                snapshot, now=current,
                max_age_seconds=self._config.side_max_age_seconds,
                top_n=self._config.minimum_levels_per_side,
                status=status, reasons=reasons, metadata=metadata,
            )
        self._last_evaluated_at = current
        return EmpiricalDepthView(view, evidence, metrics)

    def view(self, *, now: datetime | None = None) -> EmpiricalDepthView:
        view = self._adapter.view()
        if now is None:
            if view.last_envelope is None:
                raise ValueError('now is required before the first observation')
            now = self._last_evaluated_at or view.last_envelope.received_at
        current = _utc(now, 'now')
        if view.last_envelope is not None and current < view.last_envelope.received_at:
            raise ValueError('now precedes the last local receipt')
        return self._evaluate(view, current)

    def apply(
        self,
        payload: Mapping[str, object],
        envelope: DepthEnvelope,
        phase: SubscriptionPhase | str,
        *, processed_at: datetime | None = None, transport_pending: bool = False,
    ) -> EmpiricalDepthView:
        before = self._adapter.view()
        active_identity = (
            isinstance(envelope, DepthEnvelope) and
            envelope.provider == before.provider and
            envelope.contract_id == before.contract_id and
            envelope.connection_id == before.connection_id and
            envelope.epoch_id == before.epoch_id
        )
        available = _utc(processed_at, 'processed_at') if processed_at is not None else None
        if active_identity:
            self._expire_sides(available or envelope.received_at)
        view = self._adapter.apply(payload, envelope, phase, processed_at=available,
                                   transport_pending=transport_pending)
        mapped_status, mapped_reasons = self._mapped_status(view)
        if mapped_status in (Status.INVALID, Status.STALE):
            self._latch(mapped_status, *mapped_reasons)
        accepted = isinstance(envelope, DepthEnvelope) and view.last_envelope == envelope
        try:
            phase_value = phase if isinstance(phase, SubscriptionPhase) else SubscriptionPhase(phase)
            event_type = payload.get('type') if isinstance(payload, Mapping) else None
        except ValueError:
            phase_value, event_type = None, None
        if accepted and event_type == 6:
            self._clear_observation_window()
        elif accepted and event_type in (1, 2) and (
                phase_value is not SubscriptionPhase.POST_ACK or envelope.event_time.year == 1):
            side = 'ASK' if event_type == 1 else 'BID'
            had_freshness = (self._last_ask_received_at is not None if event_type == 1
                             else self._last_bid_received_at is not None)
            if event_type == 1:
                self._last_ask_event_time = self._last_ask_received_at = None
            else:
                self._last_bid_event_time = self._last_bid_received_at = None
            self._first_post_ack_side_observation_at = None
            if (self._latched_status is None and had_freshness and
                    envelope.event_time.year == 1):
                self._latch(Status.INVALID, f'{side}_SIDE_SENTINEL_MUTATION')
        elif (accepted and self._latched_status is None and
              phase_value is SubscriptionPhase.POST_ACK and event_type in (1, 2)):
            delay = Decimal(str(((available or envelope.received_at) - envelope.event_time).total_seconds()))
            if delay < 0:
                self._latch(Status.INVALID, 'SIDE_EVENT_AFTER_RECEIPT')
            elif delay >= self._config.side_max_age_seconds:
                side = 'ASK' if event_type == 1 else 'BID'
                self._latch(Status.STALE, f'{side}_SIDE_EVENT_TIME_STALE')
            else:
                if self._first_post_ack_side_observation_at is None:
                    self._first_post_ack_side_observation_at = available or envelope.received_at
                if event_type == 1:
                    self._last_ask_event_time = envelope.event_time
                    self._last_ask_received_at = envelope.received_at
                else:
                    self._last_bid_event_time = envelope.event_time
                    self._last_bid_received_at = envelope.received_at
        if isinstance(envelope, DepthEnvelope):
            evaluated_at = available or envelope.received_at
        elif view.last_envelope is not None:
            evaluated_at = view.last_envelope.received_at
        else:
            evaluated_at = self._last_evaluated_at or datetime.now(timezone.utc)
        return self._evaluate(view, evaluated_at)

    def check_staleness(self, as_of: datetime) -> EmpiricalDepthView:
        current = _utc(as_of, 'as_of')
        view = self._adapter.check_staleness(current)
        mapped_status, mapped_reasons = self._mapped_status(view)
        if mapped_status in (Status.INVALID, Status.STALE):
            self._latch(mapped_status, *mapped_reasons)
        return self._evaluate(view, current)

    def disconnect(self) -> EmpiricalDepthView:
        view = self._adapter.disconnect()
        self._latch(Status.UNAVAILABLE, *view.reasons)
        now = self._last_evaluated_at or (view.last_envelope.received_at if view.last_envelope else datetime.now(timezone.utc))
        return self._evaluate(view, now)

    def begin_epoch(
        self, connection_id: str, epoch_id: str, *, now: datetime | None = None,
    ) -> EmpiricalDepthView:
        evaluated_at = (self._last_evaluated_at or datetime.now(timezone.utc)
                        if now is None else _utc(now, 'now'))
        view = self._adapter.begin_epoch(connection_id, epoch_id)
        self._clear_observation_window()
        self._latched_status = None
        self._latched_reasons = ()
        return self._evaluate(view, evaluated_at)
