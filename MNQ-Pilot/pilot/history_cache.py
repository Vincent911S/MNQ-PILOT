"""Disposable contract-specific OHLCV cache. Never trust legacy CSV filenames."""
import csv
import hashlib
import io
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .domain import stamp
from .historical import read_bars


class HistoryCache:
    def __init__(self, root, contract_id, max_bytes=8*1024*1024):
        if not isinstance(contract_id, str) or not contract_id:
            raise ValueError('Cache requires an explicit contract ID')
        self.root = Path(root)
        self.contract_id = contract_id
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError('Cache byte budget must be positive')
        self.max_bytes = max_bytes
        digest = hashlib.sha256(contract_id.encode()).hexdigest()
        self.path = self.root / 'v1' / (digest + '.json')

    def load(self, start, end):
        """Any incompatible/corrupt cache becomes a miss, never partial trusted data."""
        try:
            with self.path.open('rb') as source:
                encoded = source.read(self.max_bytes + 1)
            if len(encoded) > self.max_bytes:
                return []
            document = json.loads(encoded)
            if any(document.get(k) != v for k,v in self.identity().items()):
                return []
            content = document['csv']
            if hashlib.sha256(content.encode()).hexdigest() != document['sha256']:
                return []
            # Reuse the same validation as provider downloads/replay imports.
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'bars.csv'
                path.write_text(content, encoding='utf-8')
                rows = list(read_bars(path))
            stored_end = stamp(document['end_exclusive'])
            stored_start = stamp(document['start'])
            if stored_end > stamp(document['saved_at']).replace(second=0,microsecond=0):
                return []
            if stored_start >= stored_end or any(not stored_start <= stamp(b.timestamp) < stored_end for b in rows):
                return []
            return [b for b in rows if stamp(start) <= stamp(b.timestamp) < stamp(end)]
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            return []

    def identity(self):
        return {'schema_version': 1, 'provider': 'projectx', 'contract_id': self.contract_id,
                'resolution_seconds': 60, 'timestamp_convention': 'bar_open', 'include_partial': False}

    def save(self, rows, start, end, cancel):
        if cancel.is_set():
            return False
        start, end = stamp(start), stamp(end)
        now = datetime.now(timezone.utc)
        if end > now.replace(second=0,microsecond=0) or start >= end:
            raise ValueError('Only completed historical intervals can be cached')
        content = io.StringIO(newline='')
        writer = csv.writer(content)
        writer.writerow(['timestamp','open','high','low','close','volume'])
        for bar in rows:
            if not start <= stamp(bar.timestamp) < end:
                raise ValueError('Cached bar outside requested interval')
            writer.writerow([bar.timestamp,bar.open,bar.high,bar.low,bar.close,bar.volume])
        content = content.getvalue()
        document = dict(self.identity(), start=start.isoformat(), end_exclusive=end.isoformat(),
                        saved_at=now.isoformat(), sha256=hashlib.sha256(content.encode()).hexdigest(), csv=content)
        encoded = json.dumps(document, allow_nan=False).encode('utf-8')
        if len(encoded) > self.max_bytes:
            return False  # Preserve the previous cache rather than truncate/evict it.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.path.parent,
                                             suffix='.tmp', delete=False) as output:
                temporary = Path(output.name)
                output.write(encoded)
                output.flush()
                os.fsync(output.fileno())
            if cancel.is_set():
                return False
            temporary.replace(self.path)
            return True
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def missing_ranges(rows, start, end):
    """Do not cache absence: gaps, including closures, are requested again."""
    cursor, end = stamp(start), stamp(end)
    result = []
    for row in rows:
        ts = stamp(row.timestamp)
        if ts < cursor or ts >= end:
            raise ValueError('Cached rows must be ascending unique minutes in range')
        if cursor < ts:
            result.append((cursor, ts))
        cursor = ts + timedelta(minutes=1)
    if cursor < end:
        result.append((cursor, end))
    return result


def load_history(client, contract, start, end, folder, cache, cancel, progress, calendar=None, budget=None):
    """Reuse completed rows; download missing runs with existing provider validation."""
    from .historical import download_bars
    if contract['id'] != cache.contract_id:
        raise ValueError('History request contract does not match cache contract')
    rows = cache.load(start, end)
    reused = len(rows)
    ranges = missing_ranges(rows, start, end)
    if calendar is not None:
        # Only a wholly verified closure can be omitted. Unknown is not closed.
        ranges = [(a,b) for a,b in ranges if any(calendar.expected(a,b))]
    # Highly fragmented recordings should not create thousands of tiny requests.
    if len(ranges) > 14:
        rows, reused, ranges = [], 0, [(stamp(start), stamp(end))]
    if budget is not None:
        budget.reuse(reused)
    for index, (left, right) in enumerate(ranges):
        if cancel.is_set():
            raise InterruptedError('Cancelled')
        if index and cancel.wait(.7):
            raise InterruptedError('Cancelled')
        path = Path(folder) / f'chunk-{index}.csv'
        download_bars(client, contract, left, right, path, cancel, progress)
        if cancel.is_set():
            raise InterruptedError('Cancelled')
        downloaded = list(read_bars(path))
        if any(not left <= stamp(b.timestamp) < right for b in downloaded):
            raise ValueError('Downloaded history outside requested interval')
        rows.extend(downloaded)
        if budget is not None:
            budget.check_rows(len(rows))
    rows.sort(key=lambda b: stamp(b.timestamp))
    return rows, reused
