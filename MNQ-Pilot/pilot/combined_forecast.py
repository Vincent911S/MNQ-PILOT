"""Causal snapshot-to-Kronos boundary; invoked only in the optional environment."""
import argparse
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time

from .combined_policy import ShadowPolicy, METHOD, number
from .domain import trading_day
from .historical import read_bars
from .kronos_research import KronosBackend
from .learned_data import utc, write_json, sha256_file
from .research_session_context import load_context


def prepare_context(document, capture, now, policy=ShadowPolicy()):
    """No synthetic seam: a partial first capture candle cannot bridge a gap."""
    source = document['source']
    history, hashes = load_context(capture, source['contract_id'], now)
    by_time = {}
    if history.get('status') in ('available', 'partial'):
        for b in read_bars(Path(capture)/'session-history.csv'):
            key = utc(b.timestamp).isoformat()
            by_time[key] = {**asdict(b), 'timestamp': key, 'available_at': history['available_at'], 'basis': 'downloaded_ohlcv'}
    first = utc(source['first_at'])
    from .research_history_bridge import load_bridge
    bridge, bridge_hashes = load_bridge(capture, source, now)
    hashes.update(bridge_hashes)
    for row in bridge:
        key = utc(row['timestamp']).isoformat()
        if key in by_time:
            raise ValueError('Unexpected bridge overlap with initial history')
        by_time[key] = {**row, 'timestamp': key}
    for b in document['candles']:
        start = utc(b['timestamp'])
        if b.get('complete') is not True or start < first or start+timedelta(minutes=1) > now:
            continue
        row = {k: b[k] for k in ('timestamp', 'open', 'high', 'low', 'close', 'volume')}
        row['timestamp'] = start.isoformat()
        # Conservatively available at this observed snapshot, never at a guessed close.
        row.update(available_at=document['as_of'], basis='completed_capture_candle')
        previous = by_time.get(row['timestamp'])
        if previous and any(previous[k] != row[k] for k in ('open','high','low','close','volume')):
            raise ValueError('HISTORY_CAPTURE_OVERLAP_CONFLICT')
        by_time[row['timestamp']] = row
    rows = sorted(by_time.values(), key=lambda row: utc(row['timestamp']))[-policy.context:]
    validate_context(rows, now, policy)
    return rows, hashes


def validate_context(rows, cutoff, policy=ShadowPolicy()):
    if len(rows) != policy.context:
        raise ValueError('INSUFFICIENT_CONTEXT')
    for i, row in enumerate(rows):
        at, available = utc(row['timestamp']), utc(row['available_at'])
        if at.timestamp() % 60 or not at+timedelta(minutes=1) <= available <= cutoff:
            raise ValueError('CONTEXT_NOT_AVAILABLE')
        if trading_day(at) != trading_day(cutoff):
            raise ValueError('CONTEXT_SESSION_MISMATCH')
        if i and at-utc(rows[i-1]['timestamp']) != timedelta(minutes=1):
            raise ValueError('CONTEXT_GAP')
        values = [row[k] for k in ('open','high','low','close')]
        if any(not number(v) or v <= 0 or abs(v*4-round(v*4)) > 1e-6 for v in values):
            raise ValueError('INVALID_CONTEXT_PRICE')
        if not row['low'] <= min(row['open'],row['close']) <= max(row['open'],row['close']) <= row['high']:
            raise ValueError('INVALID_CONTEXT_GEOMETRY')
        if not number(row['volume']) or row['volume'] < 0 or int(row['volume']) != row['volume']:
            raise ValueError('INVALID_CONTEXT_VOLUME')
    if not timedelta(0) <= cutoff-utc(rows[-1]['timestamp'])-timedelta(minutes=1) <= timedelta(seconds=90):
        raise ValueError('CONTEXT_LAST_BAR_STALE')


def forecast(input_path, output, assets, *, backend_factory=None, clock=lambda: datetime.now(timezone.utc)):
    before = sha256_file(input_path)
    packet = json.loads(Path(input_path).read_text(encoding='utf-8'))
    rows = packet['context']; policy = ShadowPolicy()
    cutoff = utc(packet['input_as_of'])
    validate_context(rows, cutoff, policy)
    if clock() < cutoff or clock()-cutoff > timedelta(minutes=policy.horizon):
        raise ValueError('FORECAST_INPUT_EXPIRED')
    backend = backend_factory() if backend_factory else KronosBackend(assets)
    timestamps = [(utc(rows[-1]['timestamp'])+timedelta(minutes=i)).isoformat() for i in range(1,policy.horizon+1)]
    started = time.monotonic()
    paths = [backend.forecast([dict(r) for r in rows],timestamps,policy.seed+i) for i in range(policy.paths)]
    if any(len(p) != policy.horizon or any(not number(v) or v <= 0 for v in p) for p in paths):
        raise ValueError('INVALID_FORECAST_OUTPUT')
    if sha256_file(input_path) != before:
        raise ValueError('FORECAST_INPUT_CHANGED')
    at = clock()
    if not cutoff <= at < cutoff+timedelta(minutes=policy.horizon):
        raise ValueError('FORECAST_FINISHED_TOO_LATE')
    result = {'method': METHOD, 'status': 'completed', 'input_sha256': before,
        'contract_id': packet['contract_id'], 'source': packet['source'],
        'input_as_of': packet['input_as_of'], 'available_at': at.isoformat(),
        'target_close_at': (utc(timestamps[-1])+timedelta(minutes=1)).isoformat(),
        'paths': paths, 'last_close': rows[-1]['close'], 'backend': backend.metadata,
        'seconds': time.monotonic()-started, 'weights_updated': False, 'orders_enabled': False}
    write_json(output,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('input','output','assets'): p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args()
    try: forecast(a.input,a.output,a.assets)
    except Exception as exc:
        write_json(a.output.with_suffix('.failed.json'),{'status':'failed','error_type':type(exc).__name__,
                                                      'orders_enabled':False})
        raise


if __name__ == '__main__': main()
