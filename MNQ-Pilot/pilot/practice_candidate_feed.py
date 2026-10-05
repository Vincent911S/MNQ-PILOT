"""One acknowledged market connection; immutable receipts, bounded consumer queue."""
import queue
import uuid

from .market_data import TradeEvent
from .practice_smoke_feed import SmokeFeed, FeedError, event_time, price


class CandidateFeed(SmokeFeed):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.events = queue.Queue(maxsize=10000)
        self.connection_id = uuid.uuid4().hex
        self.sequence = 0

    def accept(self, message):
        super().accept(message)
        with self.lock:
            if (self.acks != {'quotes', 'trades'} or message.get('type') != 1
                    or message.get('target') != 'GatewayTrade'):
                return
            args = message['arguments']
            rows = args[1] if isinstance(args[1], list) else [args[1]]
            received = self.clock()
            for row in rows:
                volume = row.get('volume')
                if type(volume) is not int or volume <= 0:
                    raise FeedError('Invalid trade volume')
                self.sequence += 1
                event = TradeEvent(self.contract_id, self.connection_id, self.sequence,
                                   received, event_time(row['timestamp']), price(row['price']),
                                   volume, 1 if row.get('type') == 0 else -1 if row.get('type') == 1 else 0)
                try:
                    self.events.put_nowait(event)
                except queue.Full:
                    self.fault = True
                    self.fault_reason = 'Trade queue overflow'
                    raise FeedError('Trade queue overflow') from None


def market_reason(feed, now):
    """Fixed safe diagnostic codes; never provider exception prose."""
    with feed.lock:
        if feed.fault:
            return 'CONNECTION_FAULT'
        if feed.acks != {'quotes', 'trades'}:
            return 'SUBSCRIPTION_PENDING'
        for name in ('bid', 'ask', 'trade'):
            row = getattr(feed, name)
            if not row:
                return name.upper() + '_MISSING'
            if not -1 <= (now - row[1]).total_seconds() <= 2:
                return name.upper() + '_EVENT_STALE_OR_FUTURE'
            if not -1 <= (now - row[2]).total_seconds() <= 2:
                return name.upper() + '_RECEIPT_STALE_OR_FUTURE'
        if not 0 <= feed.ask[0] - feed.bid[0] <= 1:
            return 'QUOTE_CROSSED_OR_WIDE'
        if not feed.bid[0] - 1 <= feed.trade[0] <= feed.ask[0] + 1:
            return 'TRADE_QUOTE_DISAGREEMENT'
    return None
