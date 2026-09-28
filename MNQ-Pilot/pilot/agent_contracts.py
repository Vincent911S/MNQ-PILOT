"""Immutable contracts for opt-in deterministic agent observations.

These records describe observations and strategy candidates.  They do not grant
execution, account, or risk authority and are not broker commands.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass, fields, is_dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
import hashlib
import json
import math
from typing import Any

from .domain import Config, Signal, stamp
from .market_data import TradeEvent
from .readiness import Status


AGENT_SCHEMA_VERSION = 1
AGENT_CALCULATION_VERSION = 'agent-interfaces-v1'


def _identity(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')
    return value


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be an aware datetime')
    return value.astimezone(timezone.utc)


def _finite(value: object, name: str) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f'{name} must be finite')
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError(f'{name} must be finite')


def _number(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f'{name} must be a finite number')
    _finite(value, name)


@dataclass(frozen=True)
class FrozenMap(Mapping[str, Any]):
    """Tuple-backed mapping used where a normal dict would break deep immutability."""

    entries: tuple[tuple[str, Any], ...]

    def __post_init__(self):
        try:
            supplied = tuple(self.entries)
        except TypeError:
            raise ValueError('FrozenMap entries must be key/value pairs') from None
        if any(not isinstance(item, tuple) or len(item) != 2 for item in supplied):
            raise ValueError('FrozenMap entries must be key/value pairs')
        keys = tuple(key for key, _ in supplied)
        if any(not isinstance(key, str) for key in keys) or len(set(keys)) != len(keys):
            raise ValueError('FrozenMap keys must be unique strings')
        normalized = tuple(sorted((key, freeze(value)) for key, value in supplied))
        object.__setattr__(self, 'entries', normalized)

    def __getitem__(self, key: str) -> Any:
        for candidate, value in self.entries:
            if candidate == key:
                return value
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return (key for key, _ in self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def to_dict(self) -> dict[str, Any]:
        return {key: thaw(value) for key, value in self.entries}


def freeze(value: Any) -> Any:
    """Defensively copy supported values into immutable, finite structures."""
    _finite(value, 'value')
    if value is None or isinstance(value, (str, int, bool, Decimal, datetime)):
        _finite(value, 'value')
        if isinstance(value, datetime):
            return _utc(value, 'value')
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, Enum):
        return freeze(value.value)
    if isinstance(value, FrozenMap):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        body = [('__type__', f'{type(value).__module__}.{type(value).__qualname__}')]
        body.extend((field.name, getattr(value, field.name)) for field in fields(value))
        return FrozenMap(tuple(body))
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError('Frozen mappings require string keys')
        return FrozenMap(tuple((key, value[key]) for key in sorted(value)))
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    raise ValueError(f'Unsupported immutable value type: {type(value).__qualname__}')


def thaw(value: Any) -> Any:
    """Return a detached JSON-shaped copy, retaining Decimal and datetime values."""
    if isinstance(value, FrozenMap):
        return {key: thaw(item) for key, item in value.entries}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


def _canonical(value: Any) -> Any:
    if isinstance(value, FrozenMap):
        return {key: _canonical(item) for key, item in value.entries}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return _utc(value, 'value').isoformat()
    if isinstance(value, Decimal):
        _finite(value, 'value')
        return {'__decimal__': str(value)}
    if is_dataclass(value) and not isinstance(value, type):
        return {
            '__type__': f'{type(value).__module__}.{type(value).__qualname__}',
            **{field.name: _canonical(getattr(value, field.name)) for field in fields(value)},
        }
    if isinstance(value, Mapping):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    _finite(value, 'value')
    return value


def stable_json(value: Any) -> str:
    """Canonical serialization used by deterministic interface identifiers."""
    return json.dumps(_canonical(value), sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False)


def stable_id(namespace: str, value: Any) -> str:
    _identity(namespace, 'namespace')
    digest = hashlib.sha256(stable_json(value).encode('utf-8')).hexdigest()
    return f'{namespace}:{digest}'


def config_type_name(cfg: Config) -> str:
    if not is_dataclass(cfg) or isinstance(cfg, type):
        raise ValueError('cfg must be a dataclass configuration instance')
    return f'{type(cfg).__module__}.{type(cfg).__qualname__}'


def config_digest(cfg: Config) -> str:
    """Bind both concrete config type and recursively copied values."""
    return hashlib.sha256(stable_json({
        'type': config_type_name(cfg),
        'value': asdict(cfg),
    }).encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class EvaluationContext:
    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    receipt_watermark: int
    provider_watermark: int | None
    event_time: datetime
    received_at: datetime
    evaluated_at: datetime
    expires_at: datetime
    input_basis: str
    config_type: str
    config_version: str
    config_digest: str
    code_version: str
    schema_version: int
    calculation_version: str

    def __post_init__(self):
        for name in ('provider', 'contract_id', 'connection_id', 'epoch_id',
                     'input_basis', 'config_type', 'config_version', 'config_digest',
                     'code_version', 'calculation_version'):
            _identity(getattr(self, name), name)
        if type(self.receipt_watermark) is not int or self.receipt_watermark < 1:
            raise ValueError('receipt_watermark must be a positive local integer')
        if (self.provider_watermark is not None and
                (type(self.provider_watermark) is not int or self.provider_watermark < 0)):
            raise ValueError('provider_watermark must be a nonnegative integer or None')
        if type(self.schema_version) is not int or self.schema_version != AGENT_SCHEMA_VERSION:
            raise ValueError('unsupported agent context schema version')
        if (len(self.config_digest) != 64 or any(
                character not in '0123456789abcdef' for character in self.config_digest)):
            raise ValueError('config_digest must be a lowercase SHA-256 digest')
        times = {
            name: _utc(getattr(self, name), name)
            for name in ('event_time', 'received_at', 'evaluated_at', 'expires_at')
        }
        for name, value in times.items():
            object.__setattr__(self, name, value)
        if self.event_time > self.received_at:
            raise ValueError('event_time cannot be after received_at')
        if self.received_at > self.evaluated_at:
            raise ValueError('observation cannot be evaluated in the future')
        if self.expires_at < self.received_at:
            raise ValueError('expires_at cannot precede received_at')

    @property
    def fresh(self) -> bool:
        return self.evaluated_at <= self.expires_at

    def reevaluate(self, as_of: datetime) -> 'EvaluationContext':
        current = _utc(as_of, 'as_of')
        if current < self.evaluated_at:
            raise ValueError('as_of cannot precede the captured evaluation time')
        return replace(self, evaluated_at=current)

    @classmethod
    def for_event(
        cls, event: TradeEvent, cfg: Config, *, epoch_id: str,
        evaluated_at: datetime, expires_at: datetime, input_basis: str,
        config_version: str, code_version: str,
        schema_version: int = AGENT_SCHEMA_VERSION,
        calculation_version: str = AGENT_CALCULATION_VERSION,
        provider_watermark: int | None = None,
    ) -> 'EvaluationContext':
        if not isinstance(event, TradeEvent):
            raise ValueError('event must be a TradeEvent')
        maximum_expiry = min(event.timestamp, event.received_at) + timedelta(
            seconds=cfg.stale_seconds)
        if _utc(expires_at, 'expires_at') > maximum_expiry:
            raise ValueError('expires_at exceeds the configured market freshness bound')
        return cls(
            event.provider, event.contract_id, event.connection_id, epoch_id,
            event.sequence, provider_watermark, event.timestamp, event.received_at,
            evaluated_at, expires_at, input_basis, config_type_name(cfg),
            config_version, config_digest(cfg), code_version, schema_version,
            calculation_version,
        )


@dataclass(frozen=True)
class FrozenBar:
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    delta: int
    classified: int

    def __post_init__(self):
        if not isinstance(self.timestamp, str):
            raise ValueError('bar timestamp must be an ISO string')
        stamp(self.timestamp)
        for name in ('open', 'high', 'low', 'close'):
            _number(getattr(self, name), name)
        for name in ('volume', 'delta', 'classified'):
            if type(getattr(self, name)) is not int:
                raise ValueError(f'{name} must be an integer')
        if self.volume < 0 or not 0 <= self.classified <= self.volume or abs(self.delta) > self.classified:
            raise ValueError('bar volume/classification values are inconsistent')
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError('bar OHLC values are inconsistent')


@dataclass(frozen=True)
class FrozenSignal:
    strategy: str
    side: int
    entry: float
    stop: float
    score: float
    features: tuple[Any, ...]
    levels: tuple[Any, ...]
    reason: str
    timestamp: str
    kind: str
    target: float | None
    max_hold_seconds: int
    setup_context: FrozenMap

    def __post_init__(self):
        for name in ('strategy', 'reason', 'kind'):
            _identity(getattr(self, name), name)
        if type(self.side) is not int or self.side not in (-1, 1):
            raise ValueError('signal side must be -1 or 1')
        for name in ('entry', 'stop', 'score', 'target'):
            value = getattr(self, name)
            if value is not None:
                _number(value, name)
        if self.entry <= 0 or self.stop <= 0 or self.target is not None and self.target <= 0:
            raise ValueError('signal prices must be positive')
        if not 0 <= self.score <= 1:
            raise ValueError('signal score must be within [0, 1]')
        if type(self.max_hold_seconds) is not int or self.max_hold_seconds < 0:
            raise ValueError('max_hold_seconds must be a nonnegative integer')
        if not isinstance(self.timestamp, str):
            raise ValueError('signal timestamp must be an ISO string')
        stamp(self.timestamp)
        if not isinstance(self.features, (tuple, list)) or not isinstance(self.levels, (tuple, list)):
            raise ValueError('signal features and levels must be sequences')
        object.__setattr__(self, 'features', tuple(freeze(self.features)))
        object.__setattr__(self, 'levels', tuple(freeze(self.levels)))
        for value in self.features + self.levels:
            _number(value, 'signal feature or level')
        setup = freeze(self.setup_context)
        if not isinstance(setup, FrozenMap):
            raise ValueError('setup_context must be a mapping')
        object.__setattr__(self, 'setup_context', setup)

    @classmethod
    def from_signal(cls, signal: Signal) -> 'FrozenSignal':
        if not isinstance(signal, Signal):
            raise ValueError('signal must be a Signal')
        setup = freeze(signal.setup_context)
        if not isinstance(setup, FrozenMap):
            raise ValueError('signal setup_context must be a mapping')
        return cls(
            signal.strategy, signal.side, signal.entry, signal.stop, signal.score,
            tuple(freeze(signal.features)), tuple(freeze(signal.levels)), signal.reason,
            signal.timestamp, signal.kind, signal.target, signal.max_hold_seconds, setup,
        )

    def as_signal(self) -> Signal:
        return Signal(
            self.strategy, self.side, self.entry, self.stop, self.score,
            thaw(self.features), thaw(self.levels), self.reason, self.timestamp,
            self.kind, self.target, self.max_hold_seconds, self.setup_context.to_dict(),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self.as_signal())


@dataclass(frozen=True)
class MarketFrame:
    frame_id: str
    context: EvaluationContext
    event: TradeEvent
    bars: tuple[FrozenBar, ...]
    atr: float
    vwap: float | None
    decision_vwap: float | None
    vwap_samples: tuple[float, ...]
    vwap_basis: str
    vwap_anchor: datetime | None
    value_area: FrozenMap | None
    historical_levels: FrozenMap
    readiness: FrozenMap
    signal: FrozenSignal | None

    def __post_init__(self):
        _identity(self.frame_id, 'frame_id')
        _identity(self.vwap_basis, 'vwap_basis')
        if not isinstance(self.context, EvaluationContext) or not isinstance(self.event, TradeEvent):
            raise ValueError('MarketFrame requires typed context and event')
        try:
            bars = tuple(self.bars)
            samples = tuple(self.vwap_samples)
        except TypeError:
            raise ValueError('bars and vwap_samples must be iterable') from None
        if any(not isinstance(bar, FrozenBar) for bar in bars):
            raise ValueError('bars must contain FrozenBar values')
        bar_times = tuple(stamp(bar.timestamp) for bar in bars)
        if any(left >= right for left, right in zip(bar_times, bar_times[1:])):
            raise ValueError('bars must have unique ascending timestamps')
        if any(timestamp + timedelta(minutes=1) > self.event.timestamp for timestamp in bar_times):
            raise ValueError('frame contains a future or unclosed bar')
        event_identity = (
            self.event.provider, self.event.contract_id, self.event.connection_id,
            self.event.sequence, self.event.timestamp, self.event.received_at,
        )
        context_identity = (
            self.context.provider, self.context.contract_id, self.context.connection_id,
            self.context.receipt_watermark, self.context.event_time,
            self.context.received_at,
        )
        if event_identity != context_identity:
            raise ValueError('frame event does not match its evaluation context')
        object.__setattr__(self, 'bars', bars)
        object.__setattr__(self, 'vwap_samples', samples)
        for name in ('atr', 'vwap', 'decision_vwap'):
            value = getattr(self, name)
            if value is not None:
                _number(value, name)
        for value in samples:
            _number(value, 'vwap_sample')
        if self.vwap_anchor is not None:
            object.__setattr__(self, 'vwap_anchor', _utc(self.vwap_anchor, 'vwap_anchor'))
        for name in ('value_area', 'historical_levels', 'readiness'):
            value = getattr(self, name)
            if value is None and name == 'value_area':
                continue
            frozen = freeze(value)
            if not isinstance(frozen, FrozenMap):
                raise ValueError(f'{name} must be a mapping')
            object.__setattr__(self, name, frozen)
        if self.signal is not None and not isinstance(self.signal, FrozenSignal):
            raise ValueError('signal must be a FrozenSignal or None')
        if self.signal is not None and stamp(self.signal.timestamp) != self.context.event_time:
            raise ValueError('signal timestamp must match the frame decision event')


@dataclass(frozen=True)
class FeatureObservation:
    name: str
    status: Status
    value: Any
    units: str
    reasons: tuple[str, ...]
    basis: str

    def __post_init__(self):
        for name in ('name', 'units', 'basis'):
            _identity(getattr(self, name), name)
        if not isinstance(self.status, Status):
            raise ValueError('status must be a Status')
        if not isinstance(self.reasons, (tuple, list)):
            raise ValueError('reasons must be a sequence')
        reasons = tuple(self.reasons)
        object.__setattr__(self, 'reasons', reasons)
        if any(not isinstance(x, str) or not x for x in reasons):
            raise ValueError('reasons must be a tuple of strings')
        allowed_units = {
            'points', 'ticks', 'ratio', 'contracts', 'trades/second',
            'contracts/second', 'price_levels', 'label', 'timestamp',
            'count', 'boolean',
        }
        if self.units not in allowed_units:
            raise ValueError(f'unsupported feature units: {self.units}')
        frozen = freeze(self.value)
        object.__setattr__(self, 'value', frozen)
        if self.status is Status.READY and frozen is None:
            raise ValueError('ready features require a value')
        if self.status is not Status.READY and frozen is not None:
            raise ValueError('non-ready features cannot expose a usable value')


@dataclass(frozen=True)
class AgentObservation:
    observation_id: str
    agent: str
    status: Status
    reasons: tuple[str, ...]
    context: EvaluationContext
    expires_at: datetime
    features: tuple[FeatureObservation, ...]
    source_payload: FrozenMap | None = None

    def __post_init__(self):
        _identity(self.observation_id, 'observation_id')
        _identity(self.agent, 'agent')
        if not isinstance(self.status, Status):
            raise ValueError('status must be a Status')
        if not isinstance(self.reasons, (tuple, list)) or not isinstance(self.features, (tuple, list)):
            raise ValueError('reasons and features must be sequences')
        reasons = tuple(self.reasons)
        features = tuple(self.features)
        if any(not isinstance(item, str) or not item for item in reasons):
            raise ValueError('reasons must contain nonempty strings')
        if not isinstance(self.context, EvaluationContext):
            raise ValueError('context must be an EvaluationContext')
        object.__setattr__(self, 'reasons', reasons)
        object.__setattr__(self, 'features', features)
        if any(not isinstance(item, FeatureObservation) for item in features):
            raise ValueError('features must be a tuple of FeatureObservation')
        expiry = _utc(self.expires_at, 'expires_at')
        object.__setattr__(self, 'expires_at', expiry)
        if expiry > self.context.expires_at:
            raise ValueError('observation cannot outlive its evaluation context')
        if self.status in (Status.STALE, Status.INVALID) and any(
                feature.value is not None for feature in self.features):
            raise ValueError('stale or invalid observations cannot expose usable values')
        if self.source_payload is not None:
            payload = freeze(self.source_payload)
            if not isinstance(payload, FrozenMap):
                raise ValueError('source_payload must be a mapping')
            object.__setattr__(self, 'source_payload', payload)


@dataclass(frozen=True)
class CandidateSignal:
    candidate_id: str
    observation_id: str
    agent: str
    context: EvaluationContext
    signal: FrozenSignal
    score_basis: str = 'legacy_heuristic_not_probability'
    execution_authorized: bool = False
    risk_approved: bool = False

    def __post_init__(self):
        for name in ('candidate_id', 'observation_id', 'agent', 'score_basis'):
            _identity(getattr(self, name), name)
        if self.execution_authorized is not False or self.risk_approved is not False:
            raise ValueError('agent candidates cannot authorize execution or risk')
        if not isinstance(self.context, EvaluationContext) or not isinstance(self.signal, FrozenSignal):
            raise ValueError('candidate requires typed context and signal')


@dataclass(frozen=True)
class StrategyEvaluation:
    observation_id: str
    agent: str
    status: Status
    reasons: tuple[str, ...]
    context: EvaluationContext
    expires_at: datetime
    candidate: CandidateSignal | None
    readiness: FrozenMap

    def __post_init__(self):
        _identity(self.observation_id, 'observation_id')
        _identity(self.agent, 'agent')
        if not isinstance(self.status, Status):
            raise ValueError('status must be a Status')
        if not isinstance(self.context, EvaluationContext):
            raise ValueError('context must be an EvaluationContext')
        if self.candidate is not None and not isinstance(self.candidate, CandidateSignal):
            raise ValueError('candidate must be a CandidateSignal')
        expiry = _utc(self.expires_at, 'expires_at')
        object.__setattr__(self, 'expires_at', expiry)
        if expiry > self.context.expires_at:
            raise ValueError('strategy evaluation cannot outlive its context')
        if self.status is not Status.READY and self.candidate is not None:
            raise ValueError('non-ready strategy evaluations cannot expose candidates')
        if not isinstance(self.reasons, (tuple, list)):
            raise ValueError('reasons must be a sequence')
        reasons = tuple(self.reasons)
        if any(not isinstance(item, str) or not item for item in reasons):
            raise ValueError('reasons must contain nonempty strings')
        object.__setattr__(self, 'reasons', reasons)
        readiness = freeze(self.readiness)
        if not isinstance(readiness, FrozenMap):
            raise ValueError('readiness must be a mapping')
        object.__setattr__(self, 'readiness', readiness)
        if self.candidate is not None and (
                self.candidate.context != self.context or
                self.candidate.agent != self.agent or
                self.candidate.observation_id != self.observation_id):
            raise ValueError('candidate attribution does not match strategy evaluation')
