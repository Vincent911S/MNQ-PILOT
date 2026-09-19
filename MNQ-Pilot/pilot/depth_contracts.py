"""Provider-neutral immutable contracts for synthetic depth data.

These schemas describe inputs and reviewed capability evidence only.  They do
not reconstruct a book, derive order-flow metrics, or establish live readiness.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from itertools import islice


SCHEMA_VERSION = 1
MAX_LEVELS_PER_SIDE = 1000


class BookSide(str, Enum):
    BID = 'bid'
    ASK = 'ask'


class DepthOperation(str, Enum):
    SET = 'set'
    DELETE = 'delete'


class DepthScope(str, Enum):
    TOP_OF_BOOK = 'top_of_book'
    BOUNDED_DEPTH = 'bounded_depth'


def _identity(value, name):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')


def _utc(value, name):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be an aware datetime')
    return value.astimezone(timezone.utc)


def _optional_sequence(value, name):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f'{name} must be a nonnegative integer or None')


def _tick_size(value):
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise ValueError('tick_size must be a finite positive Decimal')


def _bounded_levels(values, name):
    try:
        levels = tuple(islice(iter(values), MAX_LEVELS_PER_SIDE + 1))
    except TypeError as error:
        raise ValueError(f'{name} must be an iterable collection of BookLevel') from error
    if len(levels) > MAX_LEVELS_PER_SIDE:
        raise ValueError('Depth snapshot exceeds the per-side level bound')
    return levels


@dataclass(frozen=True)
class DepthEnvelope:
    """Identity and timing shared by one received depth message.

    ``receipt_sequence`` is local receipt order within ``connection_id`` and
    ``epoch_id``.  It is deliberately separate from an optional provider
    sequence and is not evidence of provider continuity.
    """

    provider: str
    contract_id: str
    connection_id: str
    epoch_id: str
    event_time: datetime
    received_at: datetime
    receipt_sequence: int
    provider_sequence: int | None = None
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self):
        for name in ('provider', 'contract_id', 'connection_id', 'epoch_id'):
            _identity(getattr(self, name), name)
        if type(self.receipt_sequence) is not int or self.receipt_sequence < 1:
            raise ValueError('receipt_sequence must be a positive local integer')
        _optional_sequence(self.provider_sequence, 'provider_sequence')
        if type(self.schema_version) is not int or self.schema_version != SCHEMA_VERSION:
            raise ValueError('Unsupported depth schema version')
        object.__setattr__(self, 'event_time', _utc(self.event_time, 'event_time'))
        object.__setattr__(self, 'received_at', _utc(self.received_at, 'received_at'))


@dataclass(frozen=True)
class BookLevel:
    """One aggregated price level expressed without floating-point prices."""

    price_ticks: int
    quantity: int

    def __post_init__(self):
        if type(self.price_ticks) is not int or self.price_ticks <= 0:
            raise ValueError('price_ticks must be a positive integer')
        if type(self.quantity) is not int or self.quantity <= 0:
            raise ValueError('quantity must be a positive integer')


@dataclass(frozen=True)
class DepthSnapshot:
    """A bounded observed depth snapshot, never an implied complete book.

    ``tick_size`` must be a finite positive :class:`~decimal.Decimal`; floats
    are intentionally rejected so conversion policy is explicit at ingress.
    Input level iterables are consumed only through the configured bound and
    defensively copied to immutable tuples. A locked best bid/ask is structurally
    valid input but does not establish that the snapshot is trading-ready.
    """

    envelope: DepthEnvelope
    tick_size: Decimal
    scope: DepthScope
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]

    def __post_init__(self):
        if not isinstance(self.envelope, DepthEnvelope):
            raise ValueError('envelope must be a DepthEnvelope')
        _tick_size(self.tick_size)
        if not isinstance(self.scope, DepthScope):
            raise ValueError('scope must be a DepthScope')
        bids = _bounded_levels(self.bids, 'bids')
        asks = _bounded_levels(self.asks, 'asks')
        if self.scope is DepthScope.TOP_OF_BOOK and (len(bids) > 1 or len(asks) > 1):
            raise ValueError('top_of_book snapshots permit at most one level per side')
        if any(not isinstance(level, BookLevel) for level in bids + asks):
            raise ValueError('Snapshot levels must be BookLevel instances')
        bid_prices = tuple(level.price_ticks for level in bids)
        ask_prices = tuple(level.price_ticks for level in asks)
        if any(left <= right for left, right in zip(bid_prices, bid_prices[1:])):
            raise ValueError('Bids must be unique and strictly descending')
        if any(left >= right for left, right in zip(ask_prices, ask_prices[1:])):
            raise ValueError('Asks must be unique and strictly ascending')
        if bids and asks and bids[0].price_ticks > asks[0].price_ticks:
            raise ValueError('Depth snapshot must not be crossed')
        object.__setattr__(self, 'bids', bids)
        object.__setattr__(self, 'asks', asks)


@dataclass(frozen=True)
class DepthUpdate:
    """One level mutation.

    SET requires a positive quantity. DELETE requires ``quantity=None``;
    zero is rejected so there is one unambiguous deletion representation. A
    consumer may apply an update only to a snapshot with matching provider,
    contract, connection, epoch, and tick size. This contract does not perform
    that stateful match or authorize processing when snapshot units are unknown.
    """

    envelope: DepthEnvelope
    tick_size: Decimal
    side: BookSide
    operation: DepthOperation
    price_ticks: int
    quantity: int | None

    def __post_init__(self):
        if not isinstance(self.envelope, DepthEnvelope):
            raise ValueError('envelope must be a DepthEnvelope')
        _tick_size(self.tick_size)
        if not isinstance(self.side, BookSide) or not isinstance(self.operation, DepthOperation):
            raise ValueError('side and operation must use their depth enums')
        if type(self.price_ticks) is not int or self.price_ticks <= 0:
            raise ValueError('price_ticks must be a positive integer')
        if self.operation is DepthOperation.SET:
            if type(self.quantity) is not int or self.quantity <= 0:
                raise ValueError('SET requires a positive integer quantity')
        elif self.quantity is not None:
            raise ValueError('DELETE requires quantity=None')


@dataclass(frozen=True)
class DepthCapabilityEvidence:
    """Reviewed provider capability facts; this is not a readiness result.

    Each capability defaults to unknown. Any known true *or false* status must
    cite a nonempty reviewed evidence identifier. A received snapshot alone does
    not populate these fields or verify bootstrap/recovery semantics.
    """

    provider: str
    contract_id: str
    entitlement: bool | None = None
    snapshot_bootstrap: bool | None = None
    update_semantics: bool | None = None
    continuity_recovery: bool | None = None
    reviewed_evidence_id: str | None = None
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self):
        _identity(self.provider, 'provider')
        _identity(self.contract_id, 'contract_id')
        statuses = (
            self.entitlement,
            self.snapshot_bootstrap,
            self.update_semantics,
            self.continuity_recovery,
        )
        if any(value is not None and type(value) is not bool for value in statuses):
            raise ValueError('Capability statuses must be bool or None')
        if self.reviewed_evidence_id is not None:
            _identity(self.reviewed_evidence_id, 'reviewed_evidence_id')
        if any(value is not None for value in statuses) and self.reviewed_evidence_id is None:
            raise ValueError('Known capability statuses require reviewed evidence')
        if type(self.schema_version) is not int or self.schema_version != SCHEMA_VERSION:
            raise ValueError('Unsupported capability schema version')
