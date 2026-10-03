"""Read-only, bounded projections of visual-desk activity journals.

The journal hash chain is an integrity check over locally recorded evidence.  It
is not authentication, and this module deliberately does not migrate or repair
runtime files.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import heapq
import json
import math
import re
import threading

from .agent_contracts import stable_json
from .domain import stamp


WORKSPACE_SCHEMA_VERSION = 2
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_LINE_BYTES = 2 * 1024 * 1024
MAX_RECORDS = 200
MAX_FRAMES = 60
MAX_RUNS = 100
_ZERO_HASH = '0' * 64
_RUN_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,253}\.jsonl\Z')
_HASH = re.compile(r'[0-9a-f]{64}\Z')
_CACHE_LIMIT = 4
_CACHE_ENTRY_BYTES = 8 * 1024 * 1024
_cache = OrderedDict()
_cache_lock = threading.Lock()


class VisualWorkspaceError(ValueError):
    """A sanitized request or evidence failure suitable for a local API."""

    def __init__(self, code, *, request_error=False):
        super().__init__(code)
        self.code = code
        self.request_error = request_error


def _is_symlink(path):
    return path.is_symlink()


def _safe_run_name(value):
    if not isinstance(value, str) or not _RUN_NAME.fullmatch(value):
        raise VisualWorkspaceError('invalid_run', request_error=True)
    if Path(value).name != value:
        raise VisualWorkspaceError('invalid_run', request_error=True)
    return value


def _journal_directory(root):
    supplied_root = Path(root)
    data_directory = supplied_root / 'data'
    directory = data_directory / 'visual-desk'
    try:
        if _is_symlink(data_directory) or _is_symlink(directory):
            raise VisualWorkspaceError('journal_directory_unavailable')
        root = supplied_root.resolve()
        resolved = directory.resolve()
        resolved.relative_to(root)
    except VisualWorkspaceError:
        raise
    except (OSError, ValueError):
        raise VisualWorkspaceError('journal_directory_unavailable') from None
    return directory, resolved


def _contained_file(directory, resolved_directory, name):
    _safe_run_name(name)
    path = directory / name
    try:
        if _is_symlink(path):
            raise VisualWorkspaceError('invalid_run', request_error=True)
        resolved = path.resolve(strict=True)
        resolved.relative_to(resolved_directory)
        if not resolved.is_file():
            raise VisualWorkspaceError('run_not_found', request_error=True)
    except FileNotFoundError:
        raise VisualWorkspaceError('run_not_found', request_error=True) from None
    except (OSError, ValueError):
        raise VisualWorkspaceError('invalid_run', request_error=True) from None
    return resolved


def _run_listing(directory, resolved_directory, active_run):
    if not directory.exists():
        return [], False
    candidates = []
    total = 0
    active_candidate = None
    try:
        entries = directory.iterdir()
        for path in entries:
            try:
                if not _RUN_NAME.fullmatch(path.name) or _is_symlink(path):
                    continue
                resolved = path.resolve(strict=True)
                resolved.relative_to(resolved_directory)
                stat = resolved.stat()
                if not resolved.is_file():
                    continue
            except (OSError, ValueError):
                continue
            candidate = (stat.st_mtime_ns, path.name, stat.st_size)
            total += 1
            if path.name == active_run:
                active_candidate = candidate
            if len(candidates) < MAX_RUNS:
                heapq.heappush(candidates, candidate)
            elif candidate > candidates[0]:
                heapq.heapreplace(candidates, candidate)
    except OSError:
        raise VisualWorkspaceError('journal_directory_unavailable') from None
    if (active_candidate is not None and candidates and
            all(value[1] != active_run for value in candidates)):
        heapq.heapreplace(candidates, active_candidate)
    candidates.sort(key=lambda value: (value[0], value[1]), reverse=True)
    truncated = total > MAX_RUNS
    return [
        {'id': name, 'active': name == active_run, 'bytes': size}
        for _, name, size in candidates[:MAX_RUNS]
    ], truncated


def _read_snapshot(path):
    """Read a stable-sized prefix without following a replacement path."""
    try:
        stat = path.stat()
        if stat.st_size > MAX_FILE_BYTES:
            raise VisualWorkspaceError('journal_too_large')
        with path.open('rb') as source:
            data = source.read(stat.st_size)
        if len(data) != stat.st_size:
            raise VisualWorkspaceError('journal_changed_during_read')
        return data, (str(path), stat.st_size, stat.st_mtime_ns)
    except VisualWorkspaceError:
        raise
    except OSError:
        raise VisualWorkspaceError('journal_read_failed') from None


def _cache_get(key):
    with _cache_lock:
        value = _cache.get(key)
        if value is None:
            return None
        _cache.move_to_end(key)
        return deepcopy(value)


def _cache_put(key, value):
    if key[1] > _CACHE_ENTRY_BYTES:
        return
    with _cache_lock:
        _cache[key] = deepcopy(value)
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_LIMIT:
            _cache.popitem(last=False)


def _verified_envelopes(data, *, active):
    partial_tail = bool(data and not data.endswith(b'\n'))
    if partial_tail:
        if not active:
            raise VisualWorkspaceError('truncated_final_record')
        boundary = data.rfind(b'\n') + 1
        if len(data) - boundary > MAX_LINE_BYTES:
            raise VisualWorkspaceError('journal_record_too_large')
        data = data[:boundary]
    previous = _ZERO_HASH
    envelopes = []
    for sequence, raw in enumerate(data.splitlines(), 1):
        if len(raw) > MAX_LINE_BYTES:
            raise VisualWorkspaceError('journal_record_too_large')
        try:
            envelope = json.loads(raw)
            if not isinstance(envelope, dict) or not isinstance(envelope.get('record'), dict):
                raise TypeError
            record = envelope['record']
            expected = hashlib.sha256(
                (previous + stable_json(record)).encode('utf-8')).hexdigest()
            if (type(envelope.get('sequence')) is not int or
                    envelope['sequence'] != sequence or
                    envelope.get('previous_hash') != previous or
                    envelope.get('record_hash') != expected or
                    not isinstance(envelope.get('record_hash'), str) or
                    not _HASH.fullmatch(envelope['record_hash'])):
                raise VisualWorkspaceError('journal_chain_mismatch')
        except VisualWorkspaceError:
            raise
        except (TypeError, ValueError, OverflowError, RecursionError,
                json.JSONDecodeError):
            raise VisualWorkspaceError('invalid_journal_record') from None
        envelopes.append({'sequence': sequence, 'record': record})
        previous = expected
    return envelopes, partial_tail


def _parse(path, *, active):
    data, key = _read_snapshot(path)
    cache_key = key + (active,)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    envelopes, partial_tail = _verified_envelopes(data, active=active)
    value = {
        'envelopes': envelopes,
        'partial_tail': partial_tail,
        'integrity': 'verified_complete_prefix' if partial_tail else 'verified',
    }
    _cache_put(cache_key, value)
    return deepcopy(value)


_SUMMARY_FIELDS = (
    'kind', 'occurred_at', 'status', 'reason_codes', 'frame_id', 'task_id',
    'generation', 'decision_id', 'chart_bar_anchor', 'provider', 'contract_id',
    'connection_id', 'epoch_id', 'receipt_watermark', 'event_time',
    'received_at', 'evaluated_at', 'expires_at',
)


def _bounded_details(value, depth=0):
    if depth >= 5:
        return None
    if value is None or isinstance(value, bool) or type(value) is int:
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return value[:1000]
    if isinstance(value, list):
        return [_bounded_details(item, depth + 1) for item in value[:100]]
    if isinstance(value, dict):
        return {
            str(key)[:200]: _bounded_details(item, depth + 1)
            for key, item in list(value.items())[:32]
        }
    return None


def _record_summary(envelope):
    record = envelope['record']
    if (not isinstance(record.get('kind'), str) or
            not isinstance(record.get('status'), str) or
            type(record.get('generation')) is not int or
            not isinstance(record.get('occurred_at'), str)):
        raise VisualWorkspaceError('invalid_activity_record')
    for name in _SUMMARY_FIELDS:
        value = record.get(name)
        if isinstance(value, str) and len(value) > 4096:
            raise VisualWorkspaceError('activity_record_field_too_large')
    reasons = record.get('reason_codes')
    if (not isinstance(reasons, list) or len(reasons) > 100 or
            any(not isinstance(value, str) or len(value) > 1000 for value in reasons)):
        raise VisualWorkspaceError('invalid_activity_record')
    result = {'sequence': envelope['sequence']}
    for name in _SUMMARY_FIELDS:
        value = record.get(name)
        if name == 'reason_codes':
            value = list(value) if isinstance(value, list) else []
        result[name] = deepcopy(value)
    if record['kind'] in ('error', 'gap', 'lifecycle') and record.get('payload'):
        result['details'] = _bounded_details(record['payload'])
    return result


def _same_frame(left, right):
    fields = (
        'task_id', 'frame_id', 'generation', 'provider', 'contract_id',
        'connection_id', 'epoch_id', 'receipt_watermark', 'event_time',
        'received_at', 'evaluated_at', 'expires_at', 'chart_bar_anchor',
    )
    return all(left.get(name) == right.get(name) for name in fields)


def _frozen_bars(chart):
    if not isinstance(chart, dict) or not isinstance(chart.get('bars'), list):
        return []
    result = []
    fields = ('timestamp', 'open', 'high', 'low', 'close', 'volume', 'delta', 'classified')
    for source in chart['bars'][-100:]:
        if not isinstance(source, dict) or any(name not in source for name in fields):
            raise VisualWorkspaceError('invalid_chart_context')
        result.append({name: deepcopy(source[name]) for name in fields})
    return result


def _frames(envelopes):
    outcomes = {}
    result = []
    for envelope in envelopes:
        record = envelope['record']
        kind = record.get('kind')
        task_id = record.get('task_id')
        if kind == 'outcome' and isinstance(task_id, str):
            outcomes[task_id] = record
            continue
        if kind != 'decision' or not isinstance(task_id, str):
            continue
        outcome = outcomes.get(task_id)
        if outcome is None or not _same_frame(outcome, record):
            continue
        outcome_payload = outcome.get('payload')
        decision_payload = record.get('payload')
        if not isinstance(outcome_payload, dict) or not isinstance(decision_payload, dict):
            continue
        decision = decision_payload.get('decision')
        if not isinstance(decision, dict):
            continue
        decision_id = record.get('decision_id')
        if not isinstance(decision_id, str) or decision.get('decision_id') != decision_id:
            continue
        chart = outcome_payload.get('chart')
        bars = _frozen_bars(chart)
        has_chart = isinstance(chart, dict)
        price = chart.get('price') if has_chart else None
        if isinstance(price, bool) or price is not None and not isinstance(price, (int, float)):
            raise VisualWorkspaceError('invalid_chart_context')
        if isinstance(price, float) and not math.isfinite(price):
            raise VisualWorkspaceError('invalid_chart_context')
        basis = chart.get('basis') if has_chart else 'missing_chart_context_phase1'
        if not isinstance(basis, str) or not basis:
            raise VisualWorkspaceError('invalid_chart_context')
        result.append({
            'frame_id': record.get('frame_id'),
            'decision_id': decision_id,
            'task_id': task_id,
            'generation': record.get('generation'),
            'contract_id': record.get('contract_id'),
            'connection_id': record.get('connection_id'),
            'provider': record.get('provider'),
            'event_time': record.get('event_time'),
            'received_at': record.get('received_at'),
            'evaluated_at': record.get('evaluated_at'),
            'occurred_at': record.get('occurred_at'),
            'expires_at': record.get('expires_at'),
            'chart_bar_anchor': record.get('chart_bar_anchor'),
            'recorded_status': record.get('status'),
            'current': False,
            'historical': True,
            'bars': bars,
            'price': price,
            'chart_basis': basis,
            'observations': {
                'technical': deepcopy(outcome_payload.get('technical')),
                'regime': deepcopy(outcome_payload.get('regime')),
                'order_flow': deepcopy(outcome_payload.get('order_flow')),
            },
            'strategy': deepcopy(outcome_payload.get('strategy')),
            'decision': deepcopy(decision),
        })
    return result


def _mark_current(frames, *, mode, runtime):
    latest = runtime.get('latest') if isinstance(runtime, dict) else None
    if mode != 'live' or not frames or not isinstance(latest, dict):
        return
    frame = frames[-1]
    if (frame.get('frame_id'), frame.get('task_id'), frame.get('decision_id')) != (
            latest.get('frame_id'), latest.get('task_id'), latest.get('decision_id')):
        return
    # Latest active-generation identity is separate from present usability.  It
    # must still be evaluated at wall time when stale, rather than being made to
    # look fresh by evaluating it at its historical recorded time.
    frame['_latest_live'] = True
    if (frame.get('generation') != runtime.get('generation') or
            latest.get('status') == 'invalidated' or
            runtime.get('status') == 'invalidated'):
        frame['_runtime_invalidated'] = True
        return
    if (not latest.get('current') or
            latest.get('status') in ('stale', 'invalidated', 'not_yet_available') or
            runtime.get('status') in ('failed', 'closed', 'invalidated', 'stale')):
        return
    frame['current'] = True
    frame['historical'] = False


def _add_sentiment(frames, *, mode, now):
    # Lazy import keeps the evidence reader independent from the optional
    # research/quant projection and avoids a module initialization cycle.
    from .desk_quant import directional_balance

    for frame in frames:
        latest_live = frame.pop('_latest_live', False)
        invalidated = frame.pop('_runtime_invalidated', False)
        as_of = now if latest_live else stamp(frame.get('evaluated_at'))
        evidence = ({**frame, 'recorded_status': 'invalidated'}
                    if invalidated else frame)
        frame['sentiment'] = directional_balance(
            evidence, as_of=as_of, historical=not latest_live)


def visual_workspace_document(root, *, requested_run=None, active_run=None,
                              runtime=None, now=None):
    """Build one isolated API document without holding the App state lock."""
    runtime = deepcopy(runtime) if isinstance(runtime, dict) else None
    if active_run is not None:
        active_run = _safe_run_name(active_run)
    directory, resolved_directory = _journal_directory(root)
    runs, runs_truncated = _run_listing(directory, resolved_directory, active_run)
    selected = _safe_run_name(requested_run) if requested_run is not None else active_run
    mode = 'live' if selected is None or selected == active_run else 'archive'
    base = {
        'schema_version': WORKSPACE_SCHEMA_VERSION,
        'mode': mode,
        'run_id': selected,
        'runs': runs,
        'runtime': runtime,
        'records': [],
        'frames': [],
        'truncated': runs_truncated,
        'integrity': 'not_available' if selected is None else 'failed',
    }
    if selected is None:
        return base
    path = _contained_file(directory, resolved_directory, selected)
    try:
        parsed = _parse(path, active=mode == 'live')
        summaries = [_record_summary(value) for value in parsed['envelopes']]
        frames = _frames(parsed['envelopes'])
    except VisualWorkspaceError as error:
        if error.request_error:
            raise
        base['error'] = error.code
        return base
    truncated = (runs_truncated or parsed['partial_tail'] or
                 len(summaries) > MAX_RECORDS or len(frames) > MAX_FRAMES)
    frames = frames[-MAX_FRAMES:]
    _mark_current(frames, mode=mode, runtime=runtime or {})
    instant = now or datetime.now(timezone.utc)
    _add_sentiment(frames, mode=mode, now=instant)
    base.update(
        records=summaries[-MAX_RECORDS:], frames=frames,
        truncated=truncated, integrity=parsed['integrity'],
    )
    return base
