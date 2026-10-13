"""One bounded market-only connection for synchronized trades, quotes and depth.

Credentials stay local. There is no account selection, order permission, retry,
automatic reconnect or model activation. Original receipt timestamps are retained.
"""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import time
import uuid

from .credentials import collect_credentials
from .depth_contracts import DepthEnvelope
from .depth_probe import _sanitize_depth, MARKET_URL
from .forward_live import MarketOnlyClient
from .practice_candidate_feed import CandidateFeed
from .practice_smoke_feed import FeedError
from .practice_records import write_once
from .domain import trading_day
from .receipt_stream import ChunkWriter, MAX_TOTAL


ROOT = Path(__file__).resolve().parents[1]


class ResearchMarketClient(MarketOnlyClient):
    """Collector-only history permission; account and order routes stay forbidden."""
    ROUTES = MarketOnlyClient.ROUTES | {'History/retrieveBars'}


class CaptureProtocol:
    """Uses the already-tested quote/trade parser; depth has its own local sequence."""
    def __init__(self, contract_id, connection_id, clock, *, sleep=time.sleep):
        self.contract_id, self.connection_id, self.clock = contract_id, connection_id, clock
        self.feed = CandidateFeed(None, contract_id, clock=clock)
        self.feed.connection_id = connection_id
        self.sleep = sleep
        self.depth_sequence = 0
        self.depth_message_id = 0
        self.depth_ack = False
        self.last_quote = None
        self.pre_ack_depth = 0

    def _available(self, *times):
        # Preserve event/receipt times; processing time is always an actual clock
        # reading after a bounded wait, never a synthetic future timestamp.
        target = max(times)
        now = self.clock()
        if (target-now).total_seconds() > 1:
            raise FeedError('Market event exceeds future-time bound')
        waited = 0.0
        while now < target:
            delay = min(0.01, (target-now).total_seconds())
            if waited + delay > 1.001:
                raise FeedError('Market availability wait exhausted')
            self.sleep(delay)
            waited += delay
            now = self.clock()
        return now

    @property
    def ready(self):
        return self.depth_ack and self.feed.acks == {'quotes', 'trades'}

    def accept(self, message):
        if not isinstance(message, dict):
            raise FeedError('Malformed market frame')
        if message.get('type') == 3 and message.get('invocationId') == 'depth':
            if 'error' in message:
                raise FeedError('Depth subscription rejected')
            self.depth_ack = True
            return []
        if message.get('type') == 1 and message.get('target') == 'GatewayDepth':
            args = message.get('arguments')
            if not isinstance(args, list) or len(args) != 2 or args[0] != self.contract_id:
                raise FeedError('Depth contract mismatch')
            values = args[1] if isinstance(args[1], list) else [args[1]]
            if not 1 <= len(values) <= 10000:
                raise FeedError('Depth batch limit')
            received = self.clock()
            self.depth_message_id += 1
            message_id = self.depth_message_id
            result = []
            for index, value in enumerate(values):
                payload = _sanitize_depth(value)
                self.depth_sequence += 1
                envelope = DepthEnvelope('projectx', self.contract_id, self.connection_id, self.connection_id,
                                         datetime.fromisoformat(payload['timestamp'].replace('Z', '+00:00')),
                                         received, self.depth_sequence)
                serialized = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in asdict(envelope).items()}
                phase = 'post_ack' if self.depth_ack else 'pre_ack'
                self.pre_ack_depth += not self.depth_ack
                result.append({'kind': 'depth', 'envelope': serialized, 'payload': payload, 'phase': phase,
                               'transport_batch': {'schema_version': 1, 'local_message_id': message_id,
                                                   'index': index, 'count': len(values),
                                                   'basis': 'local_transport_group_not_exchange_atomicity'},
                               'processed_at': self._available(envelope.event_time, received).isoformat()})
            return result
        self.feed.accept(message)
        result = []
        while True:
            try:
                event = self.feed.events.get_nowait()
            except queue.Empty:
                break
            result.append({'kind': 'trade', 'identity': event.metadata(), 'epoch_id': self.connection_id,
                           'processed_at': self._available(event.timestamp, event.received_at).isoformat(),
                           'availability_basis': 'actual_processing_clock_after_bounded_wait; not_trading_dispatch'})
        if self.feed.bid and self.feed.ask:
            bid, ask = self.feed.bid, self.feed.ask
            pair = (bid, ask)
            if pair != self.last_quote:
                self.last_quote = pair
                # Carry conservative oldest side times; one fresh side cannot
                # rejuvenate an old quote. No quote is built from trade prices.
                result.append({'kind': 'quote', 'contract_id': self.contract_id,
                               'connection_id': self.connection_id, 'epoch_id': self.connection_id,
                               'bid': bid[0], 'ask': ask[0], 'timestamp': min(bid[1], ask[1]).isoformat(),
                               'received_at': min(bid[2], ask[2]).isoformat(),
                               'bid_timestamp': bid[1].isoformat(), 'ask_timestamp': ask[1].isoformat(),
                               'bid_received_at': bid[2].isoformat(), 'ask_received_at': ask[2].isoformat(),
                               'processed_at': self._available(bid[1], bid[2], ask[1], ask[2]).isoformat()})
        return result


def capture(client, output, *, seconds=1800, max_events=1_000_000, connect=None, stop_event=None,
            observer=None, continuous=False):
    if type(continuous) is not bool:
        raise ValueError('Continuous mode must be explicit')
    if type(seconds) is not int or not 10 <= seconds <= (86400 if continuous else 21600):
        raise ValueError('Capture duration outside mode bound')
    if type(max_events) is not int or not 1 <= max_events <= (50_000_000 if continuous else 2_000_000):
        raise ValueError('Capture event bound outside mode bound')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    clock = lambda: datetime.now(timezone.utc)
    connection = uuid.uuid4().hex
    plan = {'schema_version': 1, 'created_at': clock().isoformat(),
            'mode': 'market_only', 'seconds': seconds, 'max_events': max_events,
            'connection_id': connection, 'broker_orders_enabled': False,
            'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'pilot').glob('*.py'))}}
    if continuous:
        plan.update(continuous=True, receipt_byte_limit=MAX_TOTAL)
    write_once(output/'plan.json', plan)
    socket = None
    count = 0
    reason = 'setup_failed'
    digest = hashlib.sha256()
    protocol = None
    bridge = None
    writer = None
    try:
        import websocket
        contract = client.select_mnq()
        write_once(output/'contract.json', {k: contract[k] for k in ('id', 'name', 'tickSize', 'tickValue')})
        from .research_session_context import capture_context
        print('Loading bounded earlier-session candle context; no orders.', flush=True)
        context = capture_context(client, contract, output)
        print('Earlier-session context:', context['status'], flush=True)
        from .research_history_bridge import BridgeWorker
        bridge = BridgeWorker(client, contract, connection, output)
        protocol = CaptureProtocol(contract['id'], connection, clock)
        if observer is not None:
            observer.bind(protocol)
        socket = (connect or websocket.create_connection)(MARKET_URL,
                  header={'Authorization': 'Bearer ' + client.token}, timeout=1, enable_multithread=True)
        socket.send('{"protocol":"json","version":1}\x1e')
        start = ping = flush = last_frame = time.monotonic()
        session = trading_day(clock())
        handshake = False
        buffer = ''
        reason = 'duration_limit'
        writer = (ChunkWriter(output, capture_state=lambda: (count, digest.hexdigest()))
                  if continuous else (output/'receipts.jsonl').open('xb'))
        with writer as handle:
            print('Order-flow capture started. Market data only; no orders.', flush=True)
            while time.monotonic()-start < seconds:
                if continuous and trading_day(clock()) != session:
                    reason = 'session_rollover'; break
                if stop_event is not None and stop_event.is_set():
                    reason = 'owner_stop'; break
                if count >= max_events:
                    reason = 'event_limit'; break
                if time.monotonic()-start >= 15 and not protocol.ready:
                    raise FeedError('Subscription timeout')
                if time.monotonic()-last_frame > 30:
                    raise FeedError('Market heartbeat timeout')
                if time.monotonic()-ping > 8:
                    socket.send('{"type":6}\x1e'); ping = time.monotonic()
                try:
                    raw = socket.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                if not raw:
                    raise FeedError('Market socket closed')
                last_frame = time.monotonic()
                if len(raw) > 1024*1024:
                    raise FeedError('Market frame bound')
                buffer += raw.decode('utf-8') if isinstance(raw, bytes) else raw
                if len(buffer) > 1024*1024:
                    raise FeedError('Partial frame bound')
                while '\x1e' in buffer:
                    item, buffer = buffer.split('\x1e', 1)
                    if not item:
                        continue
                    message = json.loads(item)
                    if not handshake:
                        if message != {}:
                            raise FeedError('Handshake rejected')
                        handshake = True
                        for kind, target in (('trades', 'SubscribeContractTrades'), ('quotes', 'SubscribeContractQuotes'), ('depth', 'SubscribeContractMarketDepth')):
                            socket.send(json.dumps({'type': 1, 'invocationId': kind, 'target': target,
                                                    'arguments': [contract['id']]})+'\x1e')
                        continue
                    rows = protocol.accept(message)
                    bridge.observe(rows)
                    if continuous and any(trading_day(datetime.fromisoformat(row['processed_at'])) != session for row in rows):
                        reason = 'session_rollover_before_atomic_batch'
                        break
                    if count+len(rows) > max_events:
                        reason = 'event_limit_before_atomic_batch'
                        break
                    raw_rows = [(json.dumps(row, allow_nan=False, separators=(',', ':'))+'\n').encode() for row in rows]
                    if continuous:
                        handle.write_batch(raw_rows, publish=False)
                        digest = handle.digest.copy()
                        count += len(raw_rows)
                    else:
                        for raw_row in raw_rows:
                            handle.write(raw_row); digest.update(raw_row); count += 1
                    if observer is not None:
                        observer.capture(rows)
                    if time.monotonic()-flush >= 1:
                        if continuous:
                            handle.publish()
                        else:
                            handle.flush(); os.fsync(handle.fileno())
                        flush = time.monotonic()
                if reason in ('event_limit_before_atomic_batch', 'session_rollover_before_atomic_batch'):
                    break
            if not continuous:
                handle.flush(); os.fsync(handle.fileno())
    except KeyboardInterrupt:
        reason = 'operator_stop'
    except Exception as error:
        # Never retain provider exception text or credentials.
        reason = 'capture_fault_' + type(error).__name__
    finally:
        if bridge:
            bridge.close()
        if socket:
            try:
                socket.close()
            except Exception:
                reason = 'capture_fault_socket_cleanup'
        client.token = client.username = client.api_key = None
        final = {'schema_version': 1, 'status': 'archived', 'stop_reason': reason,
                 'finished_at': clock().isoformat(), 'receipts': count, 'receipts_sha256': digest.hexdigest(),
                 'subscriptions_acknowledged': protocol.ready if protocol else False,
                 'pre_ack_depth': protocol.pre_ack_depth if protocol else 0, 'broker_orders_enabled': False}
        if continuous:
            final.update(continuous=True, receipts_sealed=writer.sealed if writer else False)
        write_once(output/'FINAL.json', final)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connect', action='store_true')
    parser.add_argument('--continuous', action='store_true', help='One bounded market-only session, rotated receipts')
    parser.add_argument('--seconds', type=int)
    parser.add_argument('--max-events', type=int)
    args = parser.parse_args()
    if not args.connect:
        parser.error('--connect explicitly permits local login and market data only')
    # Do not request credentials until local inputs are valid.
    seconds = args.seconds if args.seconds is not None else (86400 if args.continuous else 1800)
    max_events = args.max_events if args.max_events is not None else (20_000_000 if args.continuous else 1_000_000)
    if not 10 <= seconds <= (86400 if args.continuous else 21600) or not 1 <= max_events <= (50_000_000 if args.continuous else 2_000_000):
        parser.error('Invalid bounded capture settings')
    username, key = collect_credentials()
    client = ResearchMarketClient(username, key)
    del username, key
    run = 'orderflow-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
    result = capture(client, ROOT/'reports'/'orderflow'/run, seconds=seconds,
                     max_events=max_events, continuous=args.continuous)
    print('Capture finished:', result['stop_reason'], '; receipts:', result['receipts'])


if __name__ == '__main__':
    main()
