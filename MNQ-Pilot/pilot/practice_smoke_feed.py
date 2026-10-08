"""One-connection quote/trade observation for the isolated Practice diagnostic.

No orders, reconnect, warmup, strategy state or existing feed changes.
"""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import json
import math
import threading
import time

from .order_intents import utc


class FeedError(ValueError):
    """Only fixed local diagnostic messages; never raw server error text."""


def price(value):
    if (type(value) not in (int, float) or not math.isfinite(value) or value <= 0
            or abs(value * 4 - round(value * 4)) > 1e-6):
        raise FeedError('Invalid MNQ price')
    return float(value)


def event_time(value):
    if not isinstance(value, str) or len(value) > 64:
        raise FeedError('Missing event timestamp')
    try:
        return utc(datetime.fromisoformat(value.replace('Z', '+00:00')))
    except ValueError:
        raise FeedError('Invalid or naive event timestamp') from None


@dataclass(frozen=True)
class Prices:
    bid: float
    ask: float
    trade: float
    quote_at: datetime
    trade_at: datetime
    quote_received: datetime
    trade_received: datetime
    bid_at: datetime | None = None
    ask_at: datetime | None = None
    bid_received: datetime | None = None
    ask_received: datetime | None = None

    def checked(self, now):
        now = utc(now)
        for value in (self.bid, self.ask, self.trade):
            price(value)
        for when in (self.quote_at, self.trade_at, self.quote_received, self.trade_received,
                     self.bid_at or self.quote_at, self.ask_at or self.quote_at,
                     self.bid_received or self.quote_received, self.ask_received or self.quote_received):
            if not -1 <= (now - utc(when)).total_seconds() <= 2:
                raise FeedError('Stale or future market observation')
        if not 0 <= self.ask - self.bid <= 1:
            raise FeedError('Crossed or wide quote')
        if not self.bid - 1 <= self.trade <= self.ask + 1:
            raise FeedError('Trade and quote disagree')
        return self

    def evidence(self):
        return {k: v.isoformat() if isinstance(v, datetime) else v for k, v in asdict(self).items()}


class SmokeFeed:
    """A fault is latched: never silently resumes a disconnected order test."""
    def __init__(self, api, contract_id, *, connect=None, clock=None):
        self.api, self.contract_id = api, contract_id
        self.connect = connect
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.stop_event = threading.Event()
        self.lock = threading.RLock()
        self.socket = None
        self.thread = None
        self.fault = False
        self.fault_reason = None
        self.fault_at = self.fault_stage = None
        self.stage = 'not_started'
        self.last_frame_at = self.last_ping_at = None
        self.frames = 0
        self.server_close = None
        self.observations = []
        self.acks = set()
        self.bid = self.ask = self.trade = None

    def accept(self, message):
        with self.lock:
            if not isinstance(message, dict):
                raise FeedError('Malformed market message')
            if message.get('type') == 7:
                self.server_close = {'error_present': 'error' in message,
                                     'allow_reconnect': message.get('allowReconnect') if type(message.get('allowReconnect')) is bool else None}
                raise FeedError('Market connection closed')
            if message.get('type') == 3 and message.get('invocationId') in ('quotes', 'trades'):
                if 'error' in message:
                    raise FeedError('Subscription rejected')
                self.acks.add(message['invocationId'])
            if message.get('type') != 1 or self.acks != {'quotes', 'trades'}:
                return
            target = message.get('target')
            if target not in ('GatewayQuote', 'GatewayTrade'):
                return
            args = message.get('arguments')
            if not isinstance(args, list) or len(args) != 2 or args[0] != self.contract_id:
                raise FeedError('Market contract mismatch')
            received = utc(self.clock())
            events = args[1] if isinstance(args[1], list) else [args[1]]
            if not 1 <= len(events) <= 1000:
                raise FeedError('Invalid market batch')
            for row in events:
                if not isinstance(row, dict):
                    raise FeedError('Malformed market event')
                sample = {'kind': target, 'received': received.isoformat(),
                          'mnq_symbol': row.get('symbol') == 'F.US.MNQ',
                          'mnq_symbol_id': row.get('symbolId') == 'F.US.MNQ'}
                for key in ('bestBid', 'bestAsk', 'lastPrice', 'price', 'timestamp', 'lastUpdated'):
                    value = row.get(key)
                    sample[key + '_present'] = key in row
                    if key in ('timestamp', 'lastUpdated'):
                        try:
                            sample[key] = event_time(value).isoformat()
                        except ValueError:
                            sample[key + '_valid'] = False
                    elif type(value) in (int, float) and math.isfinite(value):
                        sample[key] = value
                self.observations.append(sample)
                self.observations = self.observations[-20:]
                if target == 'GatewayQuote':
                    if row.get('symbol') != 'F.US.MNQ':
                        raise FeedError('Quote symbol mismatch')
                    # Some observed quote patches contain metadata only. They
                    # cannot update BBO, refresh its age, or become a trade.
                    if 'bestBid' not in row and 'bestAsk' not in row:
                        continue
                    # Observed provider patches can repeat an unchanged side
                    # without event time. They convey no new price/freshness.
                    # Never use lastUpdated as a substitute event timestamp.
                    if 'timestamp' not in row:
                        unchanged = True
                        for field, side in (('bestBid', 'bid'), ('bestAsk', 'ask')):
                            if field in row:
                                value = price(row[field])
                                prior = getattr(self, side)
                                unchanged = unchanged and prior is not None and value == prior[0]
                        if unchanged:
                            sample['disposition'] = 'UNCHANGED_UNTIMED_QUOTE_IGNORED'
                            continue
                    when = event_time(row.get('timestamp'))
                    # GatewayQuote is a patch: absent sides are unchanged, not
                    # missing prices or proof that a previously seen side is fresh.
                    # Validate all present sides before publishing either one.
                    updates = {}
                    for field, side in (('bestBid', 'bid'), ('bestAsk', 'ask')):
                        if field not in row:
                            continue
                        value = price(row[field])  # explicit null/zero is invalid
                        prior = getattr(self, side)
                        if prior and when < prior[1]:
                            raise FeedError('Regressing quote side time')
                        updates[side] = (value, when, received)
                    for side, value in updates.items():
                        setattr(self, side, value)
                else:
                    if row.get('symbolId') != 'F.US.MNQ':
                        raise FeedError('Trade symbol mismatch')
                    when = event_time(row.get('timestamp'))
                    if self.trade and when < self.trade[1]:
                        raise FeedError('Regressing trade time')
                    self.trade = (price(row.get('price')), when, received)

    def snapshot(self):
        with self.lock:
            if self.fault or not self.bid or not self.ask or not self.trade or self.acks != {'quotes', 'trades'}:
                raise FeedError('Fresh quote/trade evidence unavailable')
            b, bt, br = self.bid
            a, at, ar = self.ask
            p, tt, tr = self.trade
            return Prices(b, a, p, min(bt, at), tt, min(br, ar), tr,
                          bt, at, br, ar).checked(self.clock())

    def diagnostics(self):
        with self.lock:
            return {'acknowledged': sorted(self.acks), 'fault': self.fault,
                    'fault_reason': self.fault_reason,
                    'fault_at': self.fault_at, 'fault_stage': self.fault_stage,
                    'stage': self.stage, 'last_frame_at': self.last_frame_at,
                    'last_ping_at': self.last_ping_at, 'frames': self.frames,
                    'server_close': self.server_close,
                    'has_quote': self.bid is not None and self.ask is not None,
                    'has_bid': self.bid is not None, 'has_ask': self.ask is not None,
                    'has_trade': self.trade is not None,
                    'observations': list(self.observations)}

    def start(self):
        if self.thread is not None:
            raise FeedError('Feed cannot restart')
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        with self.lock:
            self.fault = True
            ws = self.socket
        if ws:
            ws.close()
        if self.thread:
            self.thread.join(timeout=12)

    def _run(self):
        try:
            import websocket
            connect = self.connect or websocket.create_connection
            self.stage = 'connect'
            ws = connect('wss://rtc.topstepx.com/hubs/market',
                         header={'Authorization': 'Bearer ' + self.api.token},
                         timeout=1, enable_multithread=True)
            with self.lock:
                self.socket = ws
            if self.stop_event.is_set():
                return
            self.stage = 'handshake_send'
            ws.send('{"protocol":"json","version":1}\x1e')
            started = ping = time.monotonic()
            buffer, handshake = '', False
            while not self.stop_event.is_set():
                if time.monotonic() - started > 15 and self.acks != {'quotes', 'trades'}:
                    raise FeedError('Subscription timeout')
                try:
                    self.stage = 'receive'
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    raw = None
                if raw == '' or raw == b'':
                    raise FeedError('Socket closed')
                if raw is not None:
                    with self.lock:
                        self.frames += 1
                        self.last_frame_at = self.clock().isoformat()
                    self.stage = 'decode_frame'
                    if len(raw) > 1024 * 1024:
                        raise FeedError('Oversized market frame')
                    buffer += raw.decode('utf-8') if isinstance(raw, bytes) else raw
                    if len(buffer) > 1024 * 1024:
                        raise FeedError('Oversized partial market frame')
                    while '\x1e' in buffer:
                        item, buffer = buffer.split('\x1e', 1)
                        if not item:
                            continue
                        msg = json.loads(item)
                        if not handshake:
                            self.stage = 'handshake'
                            if msg != {}:
                                raise FeedError('Invalid handshake')
                            handshake = True
                            for kind in ('quotes', 'trades'):
                                self.stage = 'subscribe_' + kind
                                ws.send(json.dumps({'type': 1, 'invocationId': kind,
                                    'target': 'SubscribeContract' + kind.title(),
                                    'arguments': [self.contract_id]}) + '\x1e')
                        else:
                            self.stage = 'market_message'
                            self.accept(msg)
                if time.monotonic() - ping > 8:
                    self.stage = 'heartbeat_send'
                    ws.send('{"type":6}\x1e')
                    with self.lock:
                        self.last_ping_at = self.clock().isoformat()
                    ping = time.monotonic()
        except Exception as exc:
            with self.lock:
                self.fault = True
                # ValueError messages produced by parsing libraries can echo
                # provider data. Only our fixed FeedError text is retained.
                self.fault_reason = str(exc) if type(exc) is FeedError else type(exc).__name__
                self.fault_at, self.fault_stage = self.clock().isoformat(), self.stage
        finally:
            if self.socket:
                self.socket.close()
