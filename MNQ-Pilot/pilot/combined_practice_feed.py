"""One market connection shared by account management and recorded model evidence."""
from datetime import datetime, timezone
from pathlib import Path
import queue
import threading
import uuid

from .orderflow_collect import ResearchMarketClient, capture
from .orderflow_service import typed_trade
from .practice_smoke_feed import FeedError


class TokenHistoryClient(ResearchMarketClient):
    """Own token snapshot, no reauthentication, account routes or broker mutations."""
    ROUTES = frozenset({'History/retrieveBars'})
    def __init__(self, token, contract):
        super().__init__('unused', 'unused')
        self.username = self.api_key = None
        self.token = token
        self.contract = dict(contract)

    def select_mnq(self):
        return dict(self.contract)

    def call(self, route, payload):
        if route != 'History/retrieveBars' or payload.get('contractId') != self.contract['id']:
            raise FeedError('Shared research client permits pinned history only')
        return self._request(route, payload)


class SharedCaptureFeed:
    def __init__(self, api, contract, root, seconds=7200):
        self.api, self.contract = api, contract
        self.contract_id = contract['id']
        self.clock = lambda: datetime.now(timezone.utc)
        self.stop_event = threading.Event(); self.lock = threading.RLock()
        self.events = queue.Queue(maxsize=10000)
        self.thread = self.protocol = None
        self.fault = False; self.fault_reason = None
        name='orderflow-'+self.clock().strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
        self.capture_path = Path(root)/'reports/orderflow'/name
        self.seconds = seconds

    def bind(self, protocol):
        self.protocol = protocol
        self.lock = protocol.feed.lock

    def capture(self, rows):
        for row in rows:
            if row['kind'] == 'trade':
                try: self.events.put_nowait(typed_trade(row['identity']))
                except queue.Full: raise FeedError('Shared Practice trade queue overflow') from None

    @property
    def acks(self): return self.protocol.feed.acks if self.protocol else set()
    @property
    def bid(self): return self.protocol.feed.bid if self.protocol else None
    @property
    def ask(self): return self.protocol.feed.ask if self.protocol else None
    @property
    def trade(self): return self.protocol.feed.trade if self.protocol else None
    @property
    def connection_id(self): return self.protocol.connection_id if self.protocol else None

    def snapshot(self):
        if self.fault or not self.protocol:
            raise FeedError('Shared market source unavailable')
        return self.protocol.feed.snapshot()

    def diagnostics(self):
        return {'fault': self.fault, 'fault_reason': self.fault_reason,
                'capture':self.capture_path.name, 'connection_id':self.connection_id}

    def start(self):
        if self.thread: raise FeedError('Shared feed cannot restart')
        client = TokenHistoryClient(self.api.token, self.contract)
        def run():
            try:
                result = capture(client, self.capture_path, seconds=self.seconds,
                                 max_events=2_000_000, stop_event=self.stop_event, observer=self)
                self.fault_reason = result['stop_reason']
            except Exception as exc:
                self.fault_reason = type(exc).__name__
            finally:
                self.fault = True
        self.thread = threading.Thread(target=run, name='shared-practice-market')
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread: self.thread.join(timeout=20)
        self.fault = True
        if self.thread and self.thread.is_alive():
            raise FeedError('Shared capture shutdown incomplete')
