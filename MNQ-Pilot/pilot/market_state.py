"""Shared deterministic market reconstruction; no strategy or order decisions."""
from dataclasses import asdict, dataclass
from datetime import datetime
import threading

from .domain import stamp
from .market import Market
from .market_data import TradeEvent


@dataclass(frozen=True)
class StreamEvidence:
    contract_id: str
    connection_id: str
    kind: str
    observed_at: datetime
    last_sequence: int
    reason: str
    schema_version: int = 1

    def __post_init__(self):
        if not self.contract_id or not self.connection_id or self.kind not in ('epoch_started', 'gap', 'stopped'):
            raise ValueError('Invalid stream evidence identity/kind')
        if type(self.last_sequence) is not int or self.last_sequence < 0 or self.schema_version != 1:
            raise ValueError('Invalid stream evidence sequence/version')
        object.__setattr__(self, 'observed_at', stamp(self.observed_at))

    def metadata(self):
        value = asdict(self)
        value['observed_at'] = self.observed_at.isoformat()
        value['sequence_basis'] = 'local receipt order; not provider continuity'
        return value


class HistoryCancellation:
    """One history attempt, separately cancellable from the owning feed."""
    def __init__(self):
        self.event = threading.Event()

    def is_set(self):
        return self.event.is_set()

    def set(self):
        self.event.set()

    def wait(self, timeout):
        return self.event.wait(timeout)


def reset_market(engine, factory=Market):
    """Retain the last mark for position management, discard invalid features."""
    previous = engine.market.last
    engine.market = factory(engine.cfg)
    engine.market.last = previous


def historical_handoff(cfg, context, buffered, seam):
    """Build before publishing; replay only live prints not summarized by OHLCV."""
    from .backfill import seed_market
    seam = stamp(seam)
    if context['seam'] != seam:
        raise ValueError('Historical context belongs to a different handoff boundary')
    if not buffered or buffered[0].timestamp >= seam:
        raise ValueError('Live subscription did not cover the history handoff')
    if any(a.timestamp > b.timestamp for a, b in zip(buffered, buffered[1:])):
        raise ValueError('Out-of-order history handoff')
    market = Market(cfg)
    seed_market(market, context)
    return market, tuple(p for p in buffered if p.timestamp >= seam)


class ReplayContinuity:
    """Receipt epochs survive CSV export; absence of identity cannot prove continuity."""
    def __init__(self, stale_seconds):
        self.stale_seconds = stale_seconds
        self.previous = None
        self.connection_id = None

    def observe(self, row):
        epoch = row.connection_id if isinstance(row, TradeEvent) else None
        changed = self.connection_id is not None and epoch != self.connection_id
        gap = self.previous is not None and (row.timestamp-self.previous).total_seconds() > self.stale_seconds
        self.previous, self.connection_id = row.timestamp, epoch
        return changed or gap
