"""Point-in-time external chart references, separate from executable features.

Input is a deliberately explicit local interchange contract. It is not a
TradingView API client and does not assert that MCP supplies chart study values.
No scraping, inferred institutional identity or invented options positioning.
"""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

from .domain import stamp


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def verified_document(path, *, kind):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Reference symlinks are not permitted')
    with path.open('rb') as handle:
        raw = handle.read(8*1024*1024+1)
    if len(raw) > 8*1024*1024:
        raise ValueError('Reference exceeds bounded size')
    document = json.loads(raw)
    if not isinstance(document, dict):
        raise ValueError('Reference must be an object')
    claimed = document.pop('sha256', None)
    if claimed != hashlib.sha256(canonical(document).encode()).hexdigest():
        raise ValueError('Reference content hash mismatch')
    if document.get('schema_version') != 1 or document.get('kind') != kind:
        raise ValueError('Reference schema mismatch')
    for key in ('source', 'source_symbol', 'contract_id', 'settings_id'):
        value = document.get(key)
        if not isinstance(value, str) or not value or len(value) > 200:
            raise ValueError('Reference identity missing')
    return document


def tradingview_vwap(path, contract_id, now):
    """Only actual supplied values are returned; caller does not compute substitutes."""
    document = verified_document(path, kind='vwap_reference')
    if document['source'] != 'tradingview' or document['contract_id'] != contract_id:
        raise ValueError('TradingView reference contract mismatch')
    if document.get('capture_method') not in ('official_connector', 'user_export'):
        raise ValueError('Document TradingView reference capture method')
    if type(document.get('interval_seconds')) is not int or not 1 <= document['interval_seconds'] <= 86400:
        raise ValueError('Reference interval required')
    if not isinstance(document.get('anchor'), str) or not document['anchor']:
        raise ValueError('Explicit VWAP anchor required')
    current = stamp(now)
    rows = document.get('values')
    if not isinstance(rows, list) or len(rows) > 20000:
        raise ValueError('Reference row bound')
    output = []
    previous = None
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Reference row must be an object')
        event, available = stamp(row['timestamp']), stamp(row['available_at'])
        if available < event or (previous and event <= previous):
            raise ValueError('Reference availability/order mismatch')
        previous = event
        for name in ('value', 'upper', 'lower'):
            value = row.get(name)
            if value is None and name != 'value':
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError('Invalid reference VWAP/band')
        if row.get('upper') is not None and row['upper'] < row['value']:
            raise ValueError('Upper band below VWAP')
        if row.get('lower') is not None and row['lower'] > row['value']:
            raise ValueError('Lower band above VWAP')
        if available <= current:
            output.append({k: row[k] for k in ('timestamp', 'available_at', 'value', 'upper', 'lower') if k in row})
    age = (current-stamp(output[-1]['available_at'])).total_seconds() if output else None
    chart_age = (current-stamp(output[-1]['timestamp'])).total_seconds() if output else None
    return {'status': 'available' if output else 'unavailable', 'source': 'TradingView',
            'capture_method': document['capture_method'], 'source_symbol': document['source_symbol'],
            'contract_id': contract_id, 'settings_id': document['settings_id'], 'anchor': document['anchor'],
            'interval_seconds': document['interval_seconds'], 'age_seconds': age,
            'recent_reference': (age is not None and 0 <= age <= 2 and
                                 chart_age is not None and 0 <= chart_age <= 2 * document['interval_seconds']),
            'provider_verified': False,
            'values': output[-2000:], 'execution_authorized': False}


def gamma_context(path, contract_id, now):
    document = verified_document(path, kind='gamma_context')
    if document['contract_id'] != contract_id:
        raise ValueError('Gamma target contract differs')
    current = stamp(now)
    at, available, expires = (stamp(document[k]) for k in ('timestamp', 'available_at', 'expires_at'))
    if not at <= available < expires or not available <= current < expires:
        raise ValueError('Gamma context is not currently available')
    # Gamma is an options-derived estimate, not identified institutional orders.
    for field in ('units', 'positioning_assumption', 'underlying_mapping'):
        if not isinstance(document.get(field), str) or not document[field]:
            raise ValueError('Gamma units and modeling assumptions required')
    if type(document.get('exposure')) not in (int, float) or not math.isfinite(document['exposure']):
        raise ValueError('Finite gamma exposure required')
    levels = document.get('levels', [])
    if not isinstance(levels, list) or len(levels) > 100:
        raise ValueError('Gamma level bound')
    for row in levels:
        if not isinstance(row, dict):
            raise ValueError('Gamma level must be an object')
        if (type(row.get('price')) not in (int, float) or not math.isfinite(row['price']) or row['price'] <= 0
                or row.get('kind') not in ('gamma_flip', 'positive_gamma', 'negative_gamma')):
            raise ValueError('Invalid modeled gamma level')
    return {k: document[k] for k in ('source', 'source_symbol', 'contract_id', 'settings_id', 'timestamp',
            'available_at', 'expires_at', 'units', 'exposure', 'positioning_assumption', 'underlying_mapping')} | {
            'status': 'modeled_context', 'levels': levels, 'execution_authorized': False,
            'institutional_identity_verified': False}


def context_document(folder, contract_id, now=None):
    folder = Path(folder)
    now = stamp(now or datetime.now(timezone.utc))
    result = {'tradingview_vwap': {'status': 'unavailable', 'reason': 'Actual TradingView study values not connected', 'values': []},
              'gamma': {'status': 'unavailable', 'reason': 'Point-in-time options context not supplied', 'levels': []}}
    for name, filename, function in (('tradingview_vwap', 'tradingview-vwap.json', tradingview_vwap),
                                      ('gamma', 'gamma-context.json', gamma_context)):
        path = folder/filename
        if path.exists():
            try:
                result[name] = function(path, contract_id, now)
            except (ValueError, TypeError, KeyError, OSError):
                result[name]['reason'] = 'Reference failed identity, time or integrity checks'
    return result
