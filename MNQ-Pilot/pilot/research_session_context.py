"""Bounded earlier-session OHLCV context; never creates trades, depth or VWAP."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import threading

from .coverage_calendar import default_calendar
from .domain import stamp, trading_day
from .historical import download_bars, read_bars
from .learned_data import sha256_file
from .practice_records import write_once
from .research_team_evidence import read_json

METHOD = 'mnq-earlier-session-ohlcv-v1'


def summarize(bars):
    if not bars:
        return None
    return {'bars': len(bars), 'start': bars[0].timestamp, 'last_bar': bars[-1].timestamp,
            'open': bars[0].open, 'high': max(b.high for b in bars),
            'low': min(b.low for b in bars), 'close': bars[-1].close,
            'change_points': bars[-1].close-bars[0].open,
            'volume': sum(b.volume for b in bars), 'basis': 'completed_ohlcv_not_trade_flow'}


def capture_context(client, contract, folder, *, now=None, calendar=None):
    """One historical request before stream startup; failure retains its evidence."""
    folder = Path(folder)
    now = stamp(now or datetime.now(timezone.utc))
    end = now.replace(second=0, microsecond=0)
    calendar = calendar or default_calendar()
    session = calendar.session(trading_day(now))
    result = {'schema_version': 1, 'method': METHOD, 'status': 'unavailable',
              'contract_id': contract['id'], 'session_day': session.day,
              'requested_end': end.isoformat(), 'calendar_version': calendar.version,
              'calendar_digest': calendar.digest, 'controls_trading': False,
              'reason': 'SESSION_CALENDAR_UNAVAILABLE', 'summary': None}
    path = folder/'session-history.csv'
    try:
        intervals = [(a,b) for a,b in session.intervals if a < end]
        if session.verified and intervals:
            start = min(a for a,b in intervals)
            if not timedelta(0) < end-start <= timedelta(days=1):
                raise ValueError('Session history bound')
            result['requested_start'] = start.isoformat()
            class OneRequest:
                calls = 0
                def call(self, route, payload):
                    if self.calls or route != 'History/retrieveBars' or payload.get('contractId') != contract['id']:
                        raise ValueError('Historical context request bound')
                    self.calls += 1
                    return client.call(route, payload)
            download_bars(OneRequest(), contract, start, end, path, threading.Event(), lambda *args: None)
            if path.stat().st_size > 512_000:
                raise ValueError('Historical context byte bound')
            bars = list(read_bars(path))
            if len(bars) > 1440:
                raise ValueError('Historical context row bound')
            expected, unknown = calendar.expected(start, end)
            observed = {int(stamp(b.timestamp).timestamp()//60) for b in bars}
            if observed-expected or unknown:
                raise ValueError('Historical context calendar mismatch')
            result.update(status='available' if observed == expected else 'partial', reason=None,
                          summary=summarize(bars), missing_minutes=len(expected-observed),
                          csv_sha256=sha256_file(path))
    except Exception as exc:
        # No credentials/provider messages in retained failure diagnostics.
        result.update(status='unavailable', reason='HISTORY_'+type(exc).__name__, summary=None)
    result['available_at'] = datetime.now(timezone.utc).isoformat()
    write_once(folder/'session-context.json', result)
    return result


def load_context(folder, contract_id, now):
    """Validate the local immutable sidecar and its CSV before presenting context."""
    folder = Path(folder)
    path = folder/'session-context.json'
    unavailable = {'status': 'unavailable', 'reason': 'NO_EARLIER_SESSION_CONTEXT'}
    if not path.exists():
        return unavailable, {}
    try:
        if path.is_symlink():
            raise ValueError('Linked context')
        doc, digest = read_json(path, 16384)
        if (doc.get('method') != METHOD or doc.get('controls_trading') is not False
                or doc.get('contract_id') != contract_id or doc.get('session_day') != trading_day(now)
                or stamp(doc['available_at']) > now or stamp(doc['requested_end']) > now):
            raise ValueError('Context identity or availability mismatch')
        hashes = {str(path.resolve()): digest}
        if doc['status'] in ('available', 'partial'):
            csv = folder/'session-history.csv'
            if csv.is_symlink() or csv.stat().st_size > 512_000 or sha256_file(csv) != doc['csv_sha256']:
                raise ValueError('Context hash mismatch')
            bars = list(read_bars(csv))
            if (not 1 <= len(bars) <= 1440 or summarize(bars) != doc['summary']
                    or any(not stamp(doc['requested_start']) <= stamp(b.timestamp) < stamp(doc['requested_end']) for b in bars)):
                raise ValueError('Context summary mismatch')
            hashes[str(csv.resolve())] = doc['csv_sha256']
        return doc, hashes
    except (OSError, ValueError, TypeError, KeyError):
        return {'status': 'invalid', 'reason': 'EARLIER_CONTEXT_FAILED_VALIDATION'}, {}
