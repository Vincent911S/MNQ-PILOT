"""Offline import of user-exported TradingView VWAP CSV values.

This tool records receipt-time availability. Exported historical rows are never
represented as if this application had observed them at their chart timestamps.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import uuid

from .chart_context import canonical, tradingview_vwap
from .domain import stamp


MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20000
DEFAULT_FOLDER = Path(__file__).resolve().parents[1] / 'reports' / 'chart-context'


def _safe_path(path: Path) -> Path:
    path = Path(path)
    if '..' in path.parts:
        raise ValueError('Parent path traversal is not permitted')
    absolute = path.absolute()
    for item in (absolute, *absolute.parents):
        if item.is_symlink() or getattr(item, 'is_junction', lambda: False)():
            raise ValueError('Linked paths are not permitted')
    return absolute


def _identity(value: str, label: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 200 or value != value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f'Invalid {label}')
    return value


def _column(value: str, headers: list[str]) -> str:
    if not value or value not in headers:
        raise ValueError(f'CSV column absent: {value}')
    return value


def _price(value: str, label: str) -> float:
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'Invalid {label}') from None
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f'Invalid {label}')
    return result


def _write_new(path: Path, raw: bytes) -> None:
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def import_vwap_csv(input_path: Path, *, contract_id: str, source_symbol: str,
                    settings_id: str, settings: str, anchor: str, interval_seconds: int,
                    captured_at: str, timestamp_column: str, value_column: str,
                    upper_column: str | None = None, lower_column: str | None = None,
                    folder: Path = DEFAULT_FOLDER) -> Path:
    """Validate first, then preserve evidence and atomically publish one reference."""
    source = _safe_path(input_path)
    destination = _safe_path(folder)
    for label, value in (('contract ID', contract_id), ('source symbol', source_symbol),
                         ('settings ID', settings_id), ('anchor', anchor)):
        _identity(value, label)
    if (not isinstance(settings, str) or not settings.strip() or len(settings) > 2000 or
            any(ord(c) < 32 for c in settings)):
        raise ValueError('Explicit study settings description required')
    if type(interval_seconds) is not int or not 1 <= interval_seconds <= 86400:
        raise ValueError('Interval must be 1-86400 seconds')
    if source.suffix.lower() != '.csv' or not source.is_file():
        raise ValueError('Input must be a regular CSV file')
    with source.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    receipt = datetime.now(timezone.utc)
    if len(raw) > MAX_BYTES:
        raise ValueError('CSV exceeds bounded size')
    try:
        content = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('CSV must be UTF-8') from None
    if '\x00' in content:
        raise ValueError('CSV contains NUL byte')
    capture = stamp(captured_at)
    if capture > receipt:
        raise ValueError('Capture timestamp is after import receipt')
    try:
        reader = csv.DictReader(io.StringIO(content, newline=''), strict=True)
        headers = reader.fieldnames
        if not headers or len(headers) != len(set(headers)) or any(not h for h in headers):
            raise ValueError('CSV needs unique named columns')
        selected = [timestamp_column, value_column] + [c for c in (upper_column, lower_column) if c is not None]
        if len(selected) != len(set(selected)):
            raise ValueError('CSV column mappings must be distinct')
        for column in selected:
            _column(column, headers)
        values = []
        previous = None
        for row in reader:
            if len(values) >= MAX_ROWS:
                raise ValueError('CSV row bound exceeded')
            if None in row or any(v is None for v in row.values()):
                raise ValueError('Malformed CSV row')
            event = stamp(row[timestamp_column])
            if event > capture or (previous is not None and event <= previous):
                raise ValueError('Chart timestamps must be increasing and no later than capture')
            previous = event
            item = {'timestamp': event.isoformat(), 'available_at': receipt.isoformat(),
                    'value': _price(row[value_column], 'VWAP value')}
            for name, column in (('upper', upper_column), ('lower', lower_column)):
                if column is not None:
                    item[name] = _price(row[column], name)
            values.append(item)
    except csv.Error as error:
        raise ValueError(f'Malformed CSV: {error}') from error
    if not values:
        raise ValueError('CSV has no value rows')

    payload = {'schema_version': 1, 'kind': 'vwap_reference', 'source': 'tradingview',
               'capture_method': 'user_export', 'source_symbol': source_symbol,
               'contract_id': contract_id, 'settings_id': settings_id,
               'settings': settings, 'anchor': anchor, 'interval_seconds': interval_seconds,
               'captured_at': capture.isoformat(), 'imported_at': receipt.isoformat(),
               'input_sha256': hashlib.sha256(raw).hexdigest(), 'values': values}
    payload['sha256'] = hashlib.sha256(canonical(payload).encode('utf-8')).hexdigest()
    reference_raw = (json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + '\n').encode('utf-8')
    if len(reference_raw) > MAX_BYTES:
        raise ValueError('Generated reference exceeds bounded size')
    # Validate with the same reader used by the observational chart endpoint.
    # The source file stays untouched, even if a later filesystem write fails.
    destination.mkdir(parents=True, exist_ok=True)
    _safe_path(destination)
    lock = destination / '.import.lock'
    try:
        _write_new(lock, b'chart reference import in progress\n')
    except FileExistsError:
        raise ValueError('Another import or stale import lock exists') from None
    try:
        current = destination / 'tradingview-vwap.json'
        if current.is_symlink():
            raise ValueError('Linked current reference is not permitted')
        prior = None
        if current.exists():
            with current.open('rb') as stream:
                prior = stream.read(MAX_BYTES + 1)
            if len(prior) > MAX_BYTES:
                raise ValueError('Existing reference exceeds bounded size')
        snapshot = destination / 'imports' / (receipt.strftime('%Y%m%dT%H%M%S%fZ') + '-' + uuid.uuid4().hex[:12])
        _safe_path(snapshot.parent)
        snapshot.mkdir(parents=True, exist_ok=False)
        _write_new(snapshot / 'source.csv', raw)
        _write_new(snapshot / 'reference.json', reference_raw)
        if prior is not None:
            _write_new(snapshot / 'prior-reference.json', prior)
        manifest = {'schema_version': 1, 'kind': 'chart_reference_import',
                    'received_at': receipt.isoformat(), 'captured_at': capture.isoformat(),
                    'source_path_name': source.name, 'contract_id': contract_id,
                    'source_symbol': source_symbol, 'settings_id': settings_id,
                    'settings': settings, 'anchor': anchor, 'interval_seconds': interval_seconds,
                    'columns': {'timestamp': timestamp_column, 'value': value_column,
                                'upper': upper_column, 'lower': lower_column},
                    'files_sha256': {'source.csv': hashlib.sha256(raw).hexdigest(),
                                     'reference.json': hashlib.sha256(reference_raw).hexdigest()}}
        if prior is not None:
            manifest['files_sha256']['prior-reference.json'] = hashlib.sha256(prior).hexdigest()
        manifest['sha256'] = hashlib.sha256(canonical(manifest).encode('utf-8')).hexdigest()
        _write_new(snapshot / 'manifest.json', (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode('utf-8'))
        tradingview_vwap(snapshot / 'reference.json', contract_id, receipt)
        staged = destination / ('.tradingview-vwap-' + uuid.uuid4().hex + '.tmp')
        try:
            _write_new(staged, reference_raw)
            os.replace(staged, current)
        finally:
            staged.unlink(missing_ok=True)
        return snapshot
    finally:
        lock.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--contract-id', required=True)
    parser.add_argument('--source-symbol', required=True)
    parser.add_argument('--settings-id', required=True)
    parser.add_argument('--settings', required=True, help='Exact user-reported study inputs and band settings')
    parser.add_argument('--anchor', required=True)
    parser.add_argument('--interval-seconds', required=True, type=int)
    parser.add_argument('--captured-at', required=True, help='Explicit export capture time with UTC offset')
    parser.add_argument('--timestamp-column', required=True)
    parser.add_argument('--value-column', required=True)
    parser.add_argument('--upper-column')
    parser.add_argument('--lower-column')
    args = parser.parse_args(argv)
    try:
        snapshot = import_vwap_csv(args.input, contract_id=args.contract_id,
                                   source_symbol=args.source_symbol, settings_id=args.settings_id,
                                   settings=args.settings,
                                   anchor=args.anchor, interval_seconds=args.interval_seconds,
                                   captured_at=args.captured_at, timestamp_column=args.timestamp_column,
                                   value_column=args.value_column, upper_column=args.upper_column,
                                   lower_column=args.lower_column)
    except (ValueError, OSError) as error:
        parser.exit(2, f'Import rejected: {error}\n')
    print(f'Imported {snapshot / "reference.json"}')
    print(f'Current reference: {DEFAULT_FOLDER / "tradingview-vwap.json"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
