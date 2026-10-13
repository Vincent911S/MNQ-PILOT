"""Versioned candle evidence for isolated learned research; never broker access."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re

MAX_BYTES = 64 * 1024 * 1024
MAX_BARS = 200_000
CONTRACT = re.compile(r'(?:CON\.F\.US\.MNQ\.[HMUZ]\d{2}|MNQ[HMUZ]\d{2}\.GLBX)\Z')


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, obj):
    encoded = json.dumps(obj, sort_keys=True, allow_nan=False, indent=2).encode('utf-8')
    if len(encoded) > MAX_BYTES:
        raise ValueError('Research artifact size bound')
    with Path(path).open('xb') as handle:
        handle.write(encoded + b'\n')


def utc(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp must include timezone')
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError('Timestamp must include timezone')
    return result.astimezone(timezone.utc)


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def validate_dataset(data):
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1:
        raise ValueError('Unsupported candle evidence schema')
    if not isinstance(data.get('contract_id'), str) or not CONTRACT.fullmatch(data['contract_id']):
        raise ValueError('Exact supported MNQ contract required; continuous symbols forbidden')
    interval = data.get('interval_seconds')
    if type(interval) is not int or interval not in (60, 300):
        raise ValueError('Only explicit one/five-minute candles supported')
    if data.get('source_status') not in ('exploratory', 'synthetic'):
        raise ValueError('Explicit exploratory or synthetic source status required')
    source = data.get('source')
    if not isinstance(source, dict) or not source.get('availability_basis') or not source.get('origin'):
        raise ValueError('Source origin and availability basis required')
    bars = data.get('bars')
    if not isinstance(bars, list) or not 1 <= len(bars) <= MAX_BARS:
        raise ValueError('Candle count outside research bounds')
    previous = available = None
    for bar in bars:
        if not isinstance(bar, dict):
            raise ValueError('Malformed candle')
        start, end = utc(bar['timestamp']), utc(bar['available_at'])
        if start.timestamp() % interval or end < start + timedelta(seconds=interval):
            raise ValueError('Partial/misaligned candle or premature availability')
        if previous is not None and (start <= previous or end <= available):
            raise ValueError('Duplicate/regressing candles or availability')
        previous, available = start, end
        bar['timestamp'], bar['available_at'] = start.isoformat(), end.isoformat()
        for key in ('open', 'high', 'low', 'close'):
            value = bar.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0 or abs(value*4-round(value*4)) > 1e-6:
                raise ValueError('Invalid MNQ tick-aligned OHLC')
        if not bar['low'] <= min(bar['open'], bar['close']) <= max(bar['open'], bar['close']) <= bar['high']:
            raise ValueError('Invalid candle geometry')
        volume = bar.get('volume')
        if type(volume) not in (int, float) or not math.isfinite(volume) or volume < 0 or int(volume) != volume:
            raise ValueError('Invalid contract volume')
    return data


def load_dataset(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Linked dataset forbidden')
    with path.open('rb') as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Dataset size bound')
    return validate_dataset(json.loads(raw, object_pairs_hook=_pairs))


def from_capture(folder, output):
    """Audit immutable receipts first, then reuse Market's existing candle builder."""
    from .confluence_pipeline import audit_sources, _revalidate
    from .market import Market
    from .orderflow_service import typed_trade, record_availability, MAX_LINE
    folder, output = Path(folder), Path(output)
    audit = audit_sources([folder], allow_practice=False)
    if audit['status'] != 'audited' or audit['source_counts']['accepted'] != 1:
        raise ValueError('Capture did not pass original integrity audit')
    source = audit['sources'][0]
    if source.get('trade_silence_observed'):
        raise ValueError('Capture has trade silence; no continuous candle claim')
    market, bars, first = Market(), [], None
    from .receipt_stream import open_receipt
    with open_receipt(folder) as handle:
        for raw in handle:
            if len(raw) > MAX_LINE:
                raise ValueError('Receipt size bound')
            row = json.loads(raw)
            if row.get('kind') != 'trade':
                continue
            event = typed_trade(row.get('identity', row.get('event')))
            at = record_availability(row)
            bucket = event.timestamp.replace(second=0, microsecond=0).isoformat()
            if first is None:
                first = bucket
            if market.current and market.current.timestamp != bucket and market.current.timestamp != first:
                bars.append({**asdict(market.current), 'available_at': at.isoformat()})
                if len(bars) > MAX_BARS:
                    raise ValueError('Candle count bound')
            market.update(event.to_print())
    _revalidate(audit)
    data = validate_dataset({'schema_version': 1, 'contract_id': source['contract_id'],
        'interval_seconds': 60, 'source_status': 'exploratory', 'bars': bars,
        'source': {'origin': folder.name, 'receipt_sha256': source['files']['receipts.jsonl'],
                   'availability_basis': 'next_trade_receipt_closes_prior_bar',
                   'initial_and_terminal_partial_bars_excluded': True,
                   'historically_exposed': True, 'full_session_coverage': False,
                   'audit_sha256': audit['sha256']}})
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, data)
    return data


def from_csv(path, output, contract_id, interval_seconds=60):
    """User-declared exact identity; historical candle availability is an assumption."""
    from .historical import read_bars
    path, output = Path(path), Path(output)
    before = sha256_file(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('CSV size bound')
    rows = []
    for bar in read_bars(path):
        rows.append({**asdict(bar), 'available_at': (utc(bar.timestamp)+timedelta(seconds=interval_seconds)).isoformat()})
        if len(rows) > MAX_BARS:
            raise ValueError('CSV row bound')
    if sha256_file(path) != before:
        raise ValueError('CSV changed during import')
    data = validate_dataset({'schema_version': 1, 'contract_id': contract_id,
        'interval_seconds': interval_seconds, 'source_status': 'exploratory', 'bars': rows,
        'source': {'origin': path.name, 'sha256': before, 'identity_basis': 'user_declared_not_provider_verified',
            'availability_basis': 'assumed_bar_close_not_historical_receipt_time',
            'historically_exposed': True, 'full_session_coverage': False}})
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, data)
    return data


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument('--capture', type=Path)
    modes.add_argument('--csv', type=Path)
    p.add_argument('--contract-id')
    p.add_argument('--interval-seconds', type=int, default=60)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(argv)
    result = from_capture(a.capture, a.output) if a.capture else from_csv(a.csv, a.output, a.contract_id, a.interval_seconds)
    print(json.dumps({'bars': len(result['bars']), 'source_status': result['source_status']}))


if __name__ == '__main__':
    main()
