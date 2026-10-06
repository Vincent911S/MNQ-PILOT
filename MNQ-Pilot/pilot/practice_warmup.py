"""Bounded completed-bar warm-start for the isolated Practice candidate runner.

This module only retrieves and validates completed OHLCV bars.  It never turns
historical candles into trade receipts, signals, or execution permission.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import time
import uuid

from .domain import stamp, trading_day
from .historical import EmptyDatasetError, download_bars, download_tail, validated_bars
from .projectx import ProjectXError


VERSION = 'practice-warmup-v1'


class PracticeWarmupIntegrityError(ValueError):
    """Historical bytes or identities cannot be trusted for a warm-start."""


@dataclass(frozen=True)
class PracticeWarmupBar:
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass(frozen=True)
class PracticeWarmupArchive:
    name: str
    sha256: str
    bytes: int


@dataclass(frozen=True)
class PracticeWarmupContext:
    status: str
    seam: datetime
    rows: tuple[PracticeWarmupBar, ...]
    contract_id: str
    provenance_status: str
    requested_start: datetime
    requested_end_exclusive: datetime
    archive_paths: tuple[Path, ...]
    archive_manifest: tuple[PracticeWarmupArchive, ...]
    required_minutes: int
    failure_reason: str | None = None

    @property
    def ready(self):
        return self.status == 'ready'


def _noop(*_args):
    pass


def _feed_fault(feed):
    if feed is None:
        return False
    lock = getattr(feed, 'lock', None)
    if lock is None:
        return bool(getattr(feed, 'fault', False))
    with lock:
        return bool(getattr(feed, 'fault', False))


class _BoundedCancellation:
    """Compose caller cancellation, a deadline, feed failure and wait pulses."""
    def __init__(self, parent, deadline, monotonic, feed, on_wait):
        self.parent = parent
        self.deadline = deadline
        self.monotonic = monotonic
        self.feed = feed
        self.on_wait = on_wait

    def is_set(self):
        return (self.parent.is_set() or self.monotonic() >= self.deadline
                or _feed_fault(self.feed))

    def wait(self, seconds):
        finish = min(self.deadline, self.monotonic() + max(0., seconds))
        while True:
            self.on_wait()
            if self.is_set():
                return True
            remaining = finish - self.monotonic()
            if remaining <= 0:
                return self.is_set()
            if self.parent.wait(min(.1, remaining)):
                self.on_wait()
                return True


class _PulsedClient:
    """Expose the original transport while pulsing around each REST request."""
    def __init__(self, client, on_wait, cancel):
        self.client = client
        self.on_wait = on_wait
        self.cancel = cancel

    def call(self, path, payload):
        self.on_wait()
        if self.cancel.is_set():
            raise InterruptedError('Cancelled')
        try:
            return self.client.call(path, payload)
        finally:
            self.on_wait()


def _archive_path(folder, role):
    for _ in range(10):
        path = folder/f'{VERSION}-{role}-{uuid.uuid4().hex}.csv'
        if not path.exists():
            return path
    raise PracticeWarmupIntegrityError('Could not allocate a unique history archive')


def _read_archive(path, start, end):
    try:
        with path.open(newline='', encoding='utf-8-sig') as stream:
            reader = csv.DictReader(stream)
            if not {'timestamp', 'open', 'high', 'low', 'close', 'volume'} <= set(reader.fieldnames or ()):
                raise ValueError('Historical archive schema is invalid')
            bars = tuple(validated_bars(reader))
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise PracticeWarmupIntegrityError('Historical warm-start integrity validation failed') from error
    if any(not start <= stamp(row.timestamp) < end for row in bars):
        raise PracticeWarmupIntegrityError('Historical archive contains an out-of-range or partial bar')
    return bars


def _frozen(row):
    return PracticeWarmupBar(row.timestamp, row.open, row.high, row.low,
                             row.close, row.volume)


def _archive_manifest(paths):
    result = []
    for path in paths:
        if not path.is_file():
            continue
        checksum = hashlib.sha256()
        size = 0
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024*1024), b''):
                checksum.update(block)
                size += len(block)
        result.append(PracticeWarmupArchive(path.name, checksum.hexdigest(), size))
    return tuple(result)


def _result(status, seam, rows, contract_id, provenance, requested_start,
            archives, required_minutes, reason=None):
    return PracticeWarmupContext(
        status=status, seam=seam, rows=tuple(_frozen(row) for row in rows),
        contract_id=contract_id, provenance_status=provenance,
        requested_start=requested_start, requested_end_exclusive=seam,
        archive_paths=tuple(archives), archive_manifest=_archive_manifest(archives),
        required_minutes=required_minutes,
        failure_reason=reason)


def load_practice_warmup(client, contract, run_directory, cancel, *, feed=None,
                         clock=lambda: datetime.now(timezone.utc),
                         monotonic=time.monotonic, lookback_minutes=90,
                         required_minutes=60, startup_timeout_seconds=90,
                         progress=_noop, on_wait=_noop):
    """Retrieve a fixed-seam, contiguous completed-minute tail.

    The live feed must already be running. ``on_wait`` is called before and
    after every history request and at least every 100 ms while waiting, so the
    caller can move its bounded live queue into a larger bootstrap buffer.
    Expected availability failures return a non-ready context. Malformed data
    and identity conflicts raise :class:`PracticeWarmupIntegrityError`.
    """
    if (not isinstance(contract, dict) or not isinstance(contract.get('id'), str)
            or not contract['id']):
        raise PracticeWarmupIntegrityError('Practice warm-start contract identity is invalid')
    contract_id = contract['id']
    envelope = getattr(client, 'envelope', None)
    if envelope is not None and getattr(envelope, 'contract_id', contract_id) != contract_id:
        raise PracticeWarmupIntegrityError('Practice warm-start client identity mismatch')
    if feed is not None and getattr(feed, 'contract_id', contract_id) != contract_id:
        raise PracticeWarmupIntegrityError('Practice warm-start feed identity mismatch')
    if (type(lookback_minutes) is not int or type(required_minutes) is not int
            or not 1 <= required_minutes <= lookback_minutes <= 90
            or not 1 <= startup_timeout_seconds <= 120):
        raise ValueError('Practice warm-start bounds are invalid')
    if not all(hasattr(cancel, name) for name in ('is_set', 'wait')):
        raise TypeError('Practice warm-start requires a cancellable event')

    folder = Path(run_directory)
    if not folder.is_dir():
        raise ValueError('Practice run journal directory is unavailable')
    started = stamp(clock())
    seam = started.replace(second=0, microsecond=0) + timedelta(minutes=1)
    requested_start = seam - timedelta(minutes=lookback_minutes)
    prefix_end = seam - timedelta(minutes=1)
    archives = []
    deadline = monotonic() + startup_timeout_seconds
    bounded = _BoundedCancellation(cancel, deadline, monotonic, feed, on_wait)
    pulsed = _PulsedClient(client, on_wait, bounded)

    def stopped_result():
        if _feed_fault(feed):
            return _result('feed_fault', seam, (), contract_id, 'feed_fault',
                           requested_start, archives, required_minutes,
                           'FEED_FAULT_DURING_WARMUP')
        if cancel.is_set():
            return _result('cancelled', seam, (), contract_id, 'cancelled',
                           requested_start, archives, required_minutes, 'CANCELLED')
        return _result('unavailable', seam, (), contract_id, 'startup_timeout',
                       requested_start, archives, required_minutes, 'STARTUP_TIMEOUT')

    if bounded.is_set():
        return stopped_result()

    prefix_path = _archive_path(folder, 'prefix')
    archives.append(prefix_path)
    try:
        try:
            download_bars(pulsed, contract, requested_start, prefix_end,
                          prefix_path, bounded, progress)
        except EmptyDatasetError:
            # The final completed minute can still be available and is useful
            # evidence even when the earlier request legitimately has no rows.
            prefix = ()
        else:
            prefix = _read_archive(prefix_path, requested_start, prefix_end)
        while stamp(clock()) < seam:
            if bounded.wait(min(.1, (seam-stamp(clock())).total_seconds())):
                return stopped_result()
        if bounded.is_set():
            return stopped_result()
        tail_path = _archive_path(folder, 'tail')
        archives.append(tail_path)
        download_tail(pulsed, contract, prefix_end, seam, tail_path,
                      bounded, progress)
        if bounded.is_set():
            return stopped_result()
        tail = _read_archive(tail_path, prefix_end, seam)
        if bounded.is_set():
            return stopped_result()
    except InterruptedError:
        return stopped_result()
    except (EmptyDatasetError, ProjectXError):
        return _result('unavailable', seam, (), contract_id, 'history_unavailable',
                       requested_start, archives, required_minutes,
                       'HISTORY_UNAVAILABLE')
    except PracticeWarmupIntegrityError:
        raise
    except (KeyError, TypeError, ValueError) as error:
        raise PracticeWarmupIntegrityError(
            'Historical warm-start integrity validation failed') from error

    combined = prefix + tail
    try:
        times = tuple(stamp(row.timestamp) for row in combined)
    except (TypeError, ValueError) as error:
        raise PracticeWarmupIntegrityError(
            'Historical warm-start timestamp validation failed') from error
    if any(right <= left for left, right in zip(times, times[1:])):
        raise PracticeWarmupIntegrityError('Historical warm-start overlaps or duplicates bars')

    # Never bridge a market-data gap or futures trading-day boundary. Only the
    # exact completed tail can initialize candidate candle features.
    contiguous = []
    expected = seam
    seam_day = trading_day(seam)
    for row in reversed(combined):
        row_time = stamp(row.timestamp)
        if row_time + timedelta(minutes=1) != expected or trading_day(row_time) != seam_day:
            break
        contiguous.append(row)
        expected = row_time
        if len(contiguous) == lookback_minutes:
            break
    contiguous.reverse()
    if not contiguous:
        return _result('unavailable', seam, (), contract_id, 'history_unavailable',
                       requested_start, archives, required_minutes,
                       'LATEST_COMPLETED_MINUTE_UNAVAILABLE')
    if len(contiguous) < required_minutes:
        return _result('partial', seam, contiguous, contract_id,
                       'validated_partial_completed_ohlcv', requested_start,
                       archives, required_minutes, 'INSUFFICIENT_CONTIGUOUS_HISTORY')
    return _result('ready', seam, contiguous, contract_id,
                   'validated_completed_ohlcv', requested_start, archives,
                   required_minutes)
