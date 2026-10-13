"""One completed historical repair at stream startup; never rewrites live receipts."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import threading

from .domain import trading_day
from .historical import download_bars, read_bars
from .learned_data import utc, write_json, sha256_file
from .research_team_evidence import read_json

METHOD = 'completed-startup-candle-bridge-v1'


def capture_bridge(client, contract, connection, capture, first_trade, cancel, *,
                   clock=lambda: datetime.now(timezone.utc)):
    """Only worker owns HTTP after initial history. Caller joins before clearing auth."""
    capture = Path(capture)
    folder = capture/'session-bridge'
    folder.mkdir(exist_ok=False)
    result = {'method': METHOD, 'status': 'unavailable', 'contract_id': contract['id'],
              'connection_id': connection, 'first_trade_at': first_trade.isoformat(),
              'controls_trading': False}
    try:
        original, digest = read_json(capture/'session-context.json', 16384)
        if original.get('contract_id') != contract['id'] or original.get('status') not in ('available', 'partial'):
            raise ValueError('Initial history unavailable')
        start = utc(original['requested_end'])
        end = first_trade.replace(second=0, microsecond=0)+timedelta(minutes=1)
        if not timedelta(0) < end-start <= timedelta(minutes=10) or trading_day(start) != trading_day(end):
            raise ValueError('Bridge range or session mismatch')
        result.update(requested_start=start.isoformat(), requested_end=end.isoformat(),
                      original_context_sha256=digest)
        # Give the provider two seconds to publish the completed minute. A missing
        # response is retained, never retried into a different range or fabricated.
        delay = max(0., (end+timedelta(seconds=2)-clock()).total_seconds())
        if delay > 65 or cancel.wait(delay):
            raise InterruptedError('Bridge cancelled')
        class OneRequest:
            calls = 0
            def call(self, route, payload):
                if (self.calls or route != 'History/retrieveBars' or
                        payload.get('contractId') != contract['id'] or payload.get('includePartialBar') is not False):
                    raise ValueError('Bridge request bound')
                self.calls += 1
                return client.call(route, payload)
        path = folder/'history.csv'
        download_bars(OneRequest(), contract, start, end, path, cancel, lambda *args: None)
        if cancel.is_set():
            raise InterruptedError('Bridge cancelled')
        rows = list(read_bars(path))
        expected = [start+timedelta(minutes=i) for i in range(int((end-start).total_seconds()/60))]
        if [utc(b.timestamp) for b in rows] != expected:
            raise ValueError('Bridge missing completed minutes')
        result.update(status='available', csv_sha256=sha256_file(path), bars=len(rows))
    except Exception as exc:
        result.update(status='cancelled' if isinstance(exc, InterruptedError) else 'unavailable',
                      reason=type(exc).__name__)
    result['available_at'] = clock().isoformat()
    write_json(folder/'context.json', result)
    return result


def load_bridge(capture, source, now):
    folder = Path(capture)/'session-bridge'
    path = folder/'context.json'
    if not path.exists():
        return [], {}
    doc, digest = read_json(path, 16384)
    if doc.get('status') != 'available':
        return [], {str(path.resolve()): digest}
    if utc(doc['available_at']) > now:
        return [], {}  # It did not exist yet at this replay cutoff.
    csv = folder/'history.csv'
    if (folder.is_symlink() or path.is_symlink() or csv.is_symlink() or
            doc.get('method') != METHOD or doc.get('controls_trading') is not False or
            doc.get('contract_id') != source['contract_id'] or
            doc.get('connection_id') != source['connection_id'] or
            utc(doc['first_trade_at']) != utc(source['first_at']) or
            sha256_file(Path(capture)/'session-context.json') != doc['original_context_sha256'] or
            csv.stat().st_size > 16384 or sha256_file(csv) != doc['csv_sha256']):
        raise ValueError('Bridge identity or hash mismatch')
    start, end = utc(doc['requested_start']), utc(doc['requested_end'])
    if (not timedelta(0) < end-start <= timedelta(minutes=10) or
            end > utc(doc['available_at']) or trading_day(start) != trading_day(now)):
        raise ValueError('Bridge chronology mismatch')
    rows = list(read_bars(csv))
    expected = [start+timedelta(minutes=i) for i in range(int((end-start).total_seconds()/60))]
    if [utc(b.timestamp) for b in rows] != expected or len(rows) != doc['bars']:
        raise ValueError('Bridge incomplete')
    from dataclasses import asdict
    return [{**asdict(b), 'available_at': doc['available_at'], 'basis': 'completed_historical_bridge'} for b in rows], {
        str(path.resolve()): digest, str(csv.resolve()): doc['csv_sha256']}


class BridgeWorker:
    def __init__(self, client, contract, connection, capture):
        self.cancel = threading.Event()
        self.args = client, contract, connection, capture
        self.thread = None

    def observe(self, rows):
        if self.thread is None:
            first = next((r['identity']['timestamp'] for r in rows if r['kind'] == 'trade'), None)
            if first:
                self.thread = threading.Thread(target=capture_bridge,
                    args=(*self.args, utc(first), self.cancel), name='historical-startup-bridge')
                self.thread.start()

    def close(self):
        self.cancel.set()
        if self.thread:
            self.thread.join()  # One bounded HTTP request; no token cleanup race.
