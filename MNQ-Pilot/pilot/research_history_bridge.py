"""Bounded completed-history publication repair; never rewrites live receipts."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import threading

from .domain import trading_day
from .historical import download_bars, read_bars, EmptyDatasetError
from .learned_data import utc, write_json, sha256_file
from .research_team_evidence import read_json

METHOD = 'completed-startup-candle-bridge-v2'
LEGACY_METHOD = 'completed-startup-candle-bridge-v1'
PUBLICATION_DELAYS = (2, 10, 30, 60)


class MissingCompletedMinutes(ValueError):
    """Valid response omits one or more requested completed minutes."""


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
        expected = [start+timedelta(minutes=i) for i in range(int((end-start).total_seconds()/60))]
        result['attempts'] = []
        for number, seconds in enumerate(PUBLICATION_DELAYS, 1):
            delay = max(0., (end+timedelta(seconds=seconds)-clock()).total_seconds())
            if delay > 65 or cancel.wait(delay) or cancel.is_set():
                raise InterruptedError('Bridge cancelled')
            if trading_day(clock()) != trading_day(start):
                raise ValueError('Bridge session changed')
            attempt = folder/('attempt-%02d' % number)
            attempt.mkdir()
            path = attempt/'history.csv'
            evidence = {'number': number, 'status': 'unavailable', 'requested_start': start.isoformat(),
                        'requested_end': end.isoformat(), 'controls_trading': False}
            class OneRequest:
                calls = 0
                def call(self, route, payload):
                    if (self.calls or route != 'History/retrieveBars' or
                            payload.get('contractId') != contract['id'] or
                            payload.get('startTime') != start.isoformat() or
                            payload.get('endTime') != end.isoformat() or
                            payload.get('includePartialBar') is not False):
                        raise ValueError('Bridge request bound')
                    self.calls += 1
                    return client.call(route, payload)
            retry = False
            try:
                download_bars(OneRequest(), contract, start, end, path, cancel, lambda *args: None)
                if cancel.is_set():
                    raise InterruptedError('Bridge cancelled')
                rows = list(read_bars(path))
                if [utc(b.timestamp) for b in rows] != expected:
                    raise MissingCompletedMinutes('Bridge missing completed minutes')
                evidence.update(status='available', bars=len(rows))
            except (EmptyDatasetError, MissingCompletedMinutes) as exc:
                evidence['reason'] = type(exc).__name__
                retry = True
            except Exception as exc:
                evidence.update(status='cancelled' if isinstance(exc, InterruptedError) else 'failed',
                                reason=type(exc).__name__)
                raise
            finally:
                evidence['available_at'] = clock().isoformat()
                if path.exists(): evidence['csv_sha256'] = sha256_file(path)
                write_json(attempt/'context.json', evidence)
                result['attempts'].append({'folder': attempt.name,
                    'context_sha256': sha256_file(attempt/'context.json')})
            if retry:
                result['reason'] = evidence['reason']
                continue
            # A new canonical copy is published only after complete validation.
            # Failed attempts and original history/receipts remain immutable.
            with (folder/'history.csv').open('xb') as target:
                target.write(path.read_bytes())
            result.update(status='available', reason=None, csv_sha256=sha256_file(folder/'history.csv'), bars=len(rows))
            break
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
            doc.get('method') not in (METHOD, LEGACY_METHOD) or doc.get('controls_trading') is not False or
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
    hashes = {str(path.resolve()): digest, str(csv.resolve()): doc['csv_sha256']}
    if doc['method'] == METHOD:
        attempts = doc.get('attempts')
        if not isinstance(attempts, list) or not 1 <= len(attempts) <= len(PUBLICATION_DELAYS):
            raise ValueError('Bridge attempts invalid')
        previous_at = None
        for number, item in enumerate(attempts, 1):
            if item.get('folder') != 'attempt-%02d' % number:
                raise ValueError('Bridge attempt path invalid')
            attempt = folder/item['folder']; meta = attempt/'context.json'; data = attempt/'history.csv'
            if attempt.is_symlink() or meta.is_symlink() or data.is_symlink():
                raise ValueError('Bridge attempt symlink')
            entry, entry_hash = read_json(meta, 4096)
            at = utc(entry['available_at'])
            if (entry_hash != item['context_sha256'] or entry.get('number') != number or
                    entry.get('controls_trading') is not False or
                    entry.get('requested_start') != doc['requested_start'] or
                    entry.get('requested_end') != doc['requested_end'] or
                    not end <= at <= utc(doc['available_at']) or
                    (previous_at is not None and at < previous_at) or
                    data.stat().st_size > 16384 or sha256_file(data) != entry.get('csv_sha256')):
                raise ValueError('Bridge attempt changed')
            if number < len(attempts):
                if entry.get('status') != 'unavailable' or entry.get('reason') not in ('EmptyDatasetError','MissingCompletedMinutes'):
                    raise ValueError('Bridge retried non-publication failure')
            elif entry.get('status') != 'available' or entry.get('csv_sha256') != doc['csv_sha256']:
                raise ValueError('Bridge final attempt mismatch')
            hashes.update({str(meta.resolve()): entry_hash, str(data.resolve()): entry['csv_sha256']})
            previous_at = at
    from dataclasses import asdict
    return [{**asdict(b), 'available_at': doc['available_at'], 'basis': 'completed_historical_bridge'} for b in rows], hashes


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
