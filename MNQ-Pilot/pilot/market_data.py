"""Typed ingress and observed coverage; these do not authorize trading."""
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta

from .domain import Print, stamp


@dataclass(frozen=True)
class TradeEvent:
    contract_id: str
    connection_id: str
    sequence: int  # Local receipt order, NOT a provider sequence or deduplication key.
    received_at: datetime
    timestamp: datetime
    price: float
    volume: int
    side: int = 0
    provider: str = 'projectx'
    schema_version: int = 1

    def __post_init__(self):
        if not isinstance(self.contract_id,str) or not self.contract_id or not isinstance(self.connection_id,str) or not self.connection_id or type(self.sequence) is not int or self.sequence < 1:
            raise ValueError('Trade event requires contract, connection and positive receipt sequence')
        if self.provider not in ('projectx', 'synthetic') or self.schema_version != 1:
            raise ValueError('Unsupported trade event schema/provider')
        value = self.to_print()
        object.__setattr__(self, 'timestamp', value.timestamp)
        object.__setattr__(self, 'received_at', stamp(self.received_at))

    def to_print(self):
        return Print(self.timestamp, self.price, self.volume, self.side)

    def metadata(self):
        result = asdict(self)
        result['timestamp'] = self.timestamp.isoformat()
        result['received_at'] = self.received_at.isoformat()
        result['event_id'] = f'{self.connection_id}:{self.sequence}'
        return result


def observed_coverage(rows, start, end):
    """Describe absent minutes without guessing whether the exchange was open."""
    start, end = stamp(start), stamp(end)
    if start>=end or any(t.second or t.microsecond for t in (start,end)):
        raise ValueError('Coverage requires an ascending whole-minute interval')
    cursor = start
    gaps = []
    times = [stamp(row.timestamp) for row in rows]
    for ts in times:
        if not start <= ts < end or ts < cursor or ts.second or ts.microsecond:
            raise ValueError('Coverage rows must be ascending unique minutes within the requested range')
        if ts > cursor:
            gaps.append((cursor, ts))
        cursor = ts + timedelta(minutes=1)
    if cursor < end:
        gaps.append((cursor, end))
    tail = 0
    expected = end
    for ts in reversed(times):
        if ts + timedelta(minutes=1) != expected:
            break
        tail += 1
        expected = ts
    return {
        'requested_start': start.isoformat(), 'requested_end_exclusive': end.isoformat(),
        'first_bar': times[0].isoformat() if times else None,
        'last_bar': times[-1].isoformat() if times else None,
        'observed_bars': len(times), 'contiguous_tail_minutes': tail,
        'unobserved_intervals': [{'start': a.isoformat(), 'end_exclusive': b.isoformat()} for a, b in gaps],
        'unobserved_minutes': sum(int((b-a).total_seconds()/60) for a,b in gaps),
        'session_coverage': 'unverified',
        'basis': 'one-minute OHLCV; HLC3 VWAP and uniform profile are approximate',
        'note': 'Unobserved intervals may include market closures; no exchange calendar completeness is asserted.',
    }
