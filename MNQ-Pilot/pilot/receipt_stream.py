"""Bounded, append-only physical chunks with one logical receipt byte stream.

The atomic manifest publishes only fsynced, complete transport-message batches.
Readers freeze that inventory and never follow a growing physical EOF.
"""
from __future__ import annotations

from bisect import bisect_right
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import time
from types import SimpleNamespace


MANIFEST = 'receipts-manifest.json'
MAX_TOTAL = 8 * 1024**3
CHUNK_TARGET = 64 * 1024**2
MAX_CHUNKS = 256
MIN_FREE = 2 * 1024**3
MAX_MANIFEST = 128 * 1024
_NAME = re.compile(r'receipts-(\d{6})\.jsonl\Z')
_HASH = re.compile(r'[a-f0-9]{64}\Z')


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('Duplicate receipt manifest key')
        result[key] = value
    return result


def _part(run, name):
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError('Invalid receipt chunk name')
    path = run/name
    if path.is_symlink() or path.resolve().parent != run.resolve():
        raise ValueError('Receipt chunk outside run')
    return path


def _inventory(run):
    manifest = run/MANIFEST
    if manifest.is_symlink() or manifest.resolve().parent != run.resolve():
        raise ValueError('Receipt manifest outside run')
    with manifest.open('rb') as handle:
        raw = handle.read(MAX_MANIFEST + 1)
        manifest_info = os.fstat(handle.fileno())
    if len(raw) > MAX_MANIFEST:
        raise ValueError('Receipt manifest exceeds bound')
    data = json.loads(raw, object_pairs_hook=_pairs)
    if ((run/'receipts.jsonl').exists() or (run/'receipts.jsonl').is_symlink() or
            not isinstance(data, dict) or type(data.get('schema_version')) is not int or
            data['schema_version'] != 1 or data.get('kind') != 'continuous_receipts'):
        raise ValueError('Invalid receipt manifest')
    chunks, active = data.get('chunks'), data.get('active')
    if not isinstance(chunks, list) or len(chunks) > MAX_CHUNKS or active is not None and not isinstance(active, dict):
        raise ValueError('Invalid receipt inventory')
    if active is None and not data.get('sealed'):
        raise ValueError('Unsealed receipt inventory without active chunk')
    if type(data.get('sealed')) is not bool or data['sealed'] and active is not None:
        raise ValueError('Invalid receipt seal')
    entries = chunks + ([active] if active is not None else [])
    if not entries or len(entries) > MAX_CHUNKS + 1:
        raise ValueError('Empty or excessive receipt inventory')
    total = 0
    chunk_stats = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {'name', 'bytes', 'sha256'}:
            raise ValueError('Invalid receipt chunk descriptor')
        if entry['name'] != f'receipts-{index:06d}.jsonl':
            raise ValueError('Reordered receipt chunk')
        size, digest = entry['bytes'], entry['sha256']
        if type(size) is not int or size < 0 or size > MAX_TOTAL or not isinstance(digest, str) or not _HASH.fullmatch(digest):
            raise ValueError('Invalid receipt chunk length or digest')
        if index < len(chunks) and size == 0 and not (len(entries) == 1 and data['sealed']):
            raise ValueError('Empty finalized receipt chunk')
        total += size
        if total > MAX_TOTAL:
            raise ValueError('Receipt byte bound')
        path = _part(run, entry['name'])
        info = path.stat()
        actual = info.st_size
        if actual < size or index < len(chunks) and actual != size or data['sealed'] and actual != size:
            raise ValueError('Truncated or rewritten receipt chunk')
        chunk_stats.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    if type(data.get('total_bytes')) is not int or data['total_bytes'] != total:
        raise ValueError('Receipt inventory total mismatch')
    return data, entries, manifest_info, chunk_stats


def _atomic_manifest(run, data):
    raw = (json.dumps(data, sort_keys=True, allow_nan=False, separators=(',', ':')) + '\n').encode()
    if len(raw) > MAX_MANIFEST:
        raise ValueError('Receipt manifest bound')
    target = run/MANIFEST
    temporary = run/(MANIFEST + '.tmp')
    with temporary.open('xb') as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    # Windows can briefly deny replacement while a dashboard reader has the
    # old manifest open. Retry only this local atomic metadata operation.
    for attempt in range(10):
        try:
            os.replace(temporary, target)
            return
        except PermissionError as error:
            if getattr(error, 'winerror', None) != 5 or attempt == 9:
                raise
            time.sleep(0.05)


class ChunkWriter:
    """One writer; write_batch publishes an entire provider message or none."""
    def __init__(self, run, *, target=CHUNK_TARGET, max_total=MAX_TOTAL, min_free=MIN_FREE,
                 rotate_after=1800, clock=time.monotonic, capture_state=None):
        self.run = Path(run)
        if type(target) is not int or target < 1 or target > MAX_TOTAL:
            raise ValueError('Invalid chunk target')
        if type(max_total) is not int or not 1 <= max_total <= MAX_TOTAL:
            raise ValueError('Invalid receipt total bound')
        if type(min_free) is not int or min_free < 0:
            raise ValueError('Invalid free-space bound')
        if type(rotate_after) is not int or not 1 <= rotate_after <= 1800:
            raise ValueError('Invalid receipt rotation interval')
        self.target, self.max_total, self.min_free = target, max_total, min_free
        self.rotate_after, self.clock = rotate_after, clock
        self.capture_state = capture_state
        self.opened_at = clock()
        self.chunks = []
        self.index = 0
        self.size = 0
        self.total = 0
        self.rows = 0
        self.part_hash = hashlib.sha256()
        self.digest = hashlib.sha256()
        self.closed = False
        self.sealed = False
        self.handle = _part(self.run, self.name).open('xb')
        self._publish(False)

    @property
    def name(self):
        return f'receipts-{self.index:06d}.jsonl'

    def _entry(self):
        return {'name': self.name, 'bytes': self.size, 'sha256': self.part_hash.hexdigest()}

    def _publish(self, sealed):
        _atomic_manifest(self.run, {'schema_version': 1, 'kind': 'continuous_receipts',
                         'chunks': self.chunks, 'active': None if sealed else self._entry(),
                         'total_bytes': self.total, 'sealed': sealed})

    def _rotate(self):
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.handle.close()
        self.chunks.append(self._entry())
        self.index += 1
        if self.index > MAX_CHUNKS:
            raise ValueError('Receipt chunk count bound')
        self.size = 0
        self.part_hash = hashlib.sha256()
        self.handle = _part(self.run, self.name).open('xb')
        self.opened_at = self.clock()
        self._publish(False)

    def publish(self):
        if self.closed:
            raise ValueError('Receipt writer is closed')
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self._publish(False)

    def write_batch(self, raw_rows, *, publish=True):
        if self.closed:
            raise ValueError('Receipt writer is closed')
        if not isinstance(raw_rows, (list, tuple)) or any(not isinstance(row, bytes) or
                not row.endswith(b'\n') or len(row) > 32768 for row in raw_rows):
            raise ValueError('Receipt batch must contain complete byte rows')
        batch = b''.join(raw_rows)
        if not batch:
            return
        if len(batch) > self.target or self.total + len(batch) > self.max_total:
            raise ValueError('Receipt batch/total byte bound')
        if shutil.disk_usage(self.run).free - len(batch) < self.min_free:
            raise ValueError('Receipt free-space reserve')
        if self.size and (self.size + len(batch) > self.target or
                          self.clock()-self.opened_at >= self.rotate_after):
            self._rotate()
        written = self.handle.write(batch)
        if written != len(batch):
            raise OSError('Short receipt write')
        self.part_hash.update(batch)
        self.digest.update(batch)
        self.size += len(batch)
        self.total += len(batch)
        self.rows += len(raw_rows)
        if publish:
            self.publish()

    def _clean_interrupt(self):
        """Only a fully accounted prefix may become a completed operator stop."""
        if self.capture_state is None or (self.run/(MANIFEST + '.tmp')).exists():
            return False
        try:
            self.handle.flush()
            os.fsync(self.handle.fileno())
            physical = _part(self.run, self.name).stat().st_size
            count, digest = self.capture_state()
            return (physical == self.size and count == self.rows and
                    digest == self.digest.hexdigest())
        except (OSError, ValueError, TypeError):
            return False

    def close(self, *, seal=True):
        if self.closed:
            return
        self.closed = True
        try:
            self.handle.flush()
            os.fsync(self.handle.fileno())
        finally:
            self.handle.close()
        if seal:
            self.chunks.append(self._entry())
            self._publish(True)
            self.sealed = True

    def __enter__(self):
        return self

    def __exit__(self, typ, value, traceback):
        clean_stop = typ is KeyboardInterrupt and self._clean_interrupt()
        self.close(seal=typ is None or clean_stop)


class FrozenReceiptReader(io.RawIOBase):
    def __init__(self, run, entries):
        super().__init__()
        self.run = run
        self.entries = tuple(dict(entry) for entry in entries)
        self.ends = []
        total = 0
        for entry in self.entries:
            total += entry['bytes']
            self.ends.append(total)
        self.length = total
        self.position = 0
        self.handle = None
        self.index = None

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_CUR:
            offset += self.position
        elif whence == io.SEEK_END:
            offset += self.length
        elif whence != io.SEEK_SET:
            raise ValueError('Invalid seek mode')
        if offset < 0:
            raise ValueError('Negative receipt seek')
        self.position = offset
        return offset

    def _at(self):
        index = bisect_right(self.ends, self.position)
        if index >= len(self.ends):
            return None
        if self.index != index:
            if self.handle is not None:
                self.handle.close()
            entry = self.entries[index]
            path = _part(self.run, entry['name'])
            self.handle = path.open('rb')
            self.index = index
            digest = hashlib.sha256()
            remaining = entry['bytes']
            while remaining:
                block = self.handle.read(min(1024*1024, remaining))
                if not block:
                    raise ValueError('Truncated receipt chunk')
                digest.update(block)
                remaining -= len(block)
            if digest.hexdigest() != entry['sha256']:
                raise ValueError('Receipt chunk digest mismatch')
        start = self.ends[index-1] if index else 0
        self.handle.seek(self.position-start)
        return index

    def read(self, size=-1):
        if size is None or size < 0:
            size = max(0, self.length-self.position)
        out = bytearray()
        while size > 0 and self.position < self.length:
            index = self._at()
            stop = min(size, self.ends[index]-self.position)
            block = self.handle.read(stop)
            if len(block) != stop:
                raise ValueError('Truncated receipt chunk')
            out.extend(block)
            self.position += len(block)
            size -= len(block)
        return bytes(out)

    def readinto(self, buffer):
        block = self.read(len(buffer))
        buffer[:len(block)] = block
        return len(block)

    def readline(self, size=-1):
        remaining = self.length-self.position if size is None or size < 0 else min(size, self.length-self.position)
        out = bytearray()
        while remaining > 0:
            index = self._at()
            stop = min(remaining, self.ends[index]-self.position)
            block = self.handle.readline(stop)
            if not block:
                raise ValueError('Truncated receipt chunk')
            out.extend(block)
            self.position += len(block)
            remaining -= len(block)
            if block.endswith(b'\n'):
                break
        return bytes(out)

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None
        super().close()


class ReceiptFile:
    """Path-like frozen logical identity for continuous receipt streams."""
    def __init__(self, run):
        self.run = Path(run)
        if self.run.is_symlink():
            raise ValueError('Linked receipt run forbidden')
        self.data, self.entries, self.manifest_info, self.chunk_stats = _inventory(self.run)
        self.path = self.run/MANIFEST

    def __str__(self): return str(self.path)
    def exists(self): return True
    def open(self, mode='rb'):
        if mode != 'rb':
            raise ValueError('Continuous receipts are read only')
        return FrozenReceiptReader(self.run, self.entries)

    def stat(self):
        # Stable identity across atomic manifest replacement; logical size is the
        # committed high-water mark, never the current physical tail.
        state = self.run.stat()
        return SimpleNamespace(st_size=self.data['total_bytes'], st_dev=state.st_dev,
                               st_ino=state.st_ino, st_mtime_ns=self.manifest_info.st_mtime_ns)

    def verify_active(self):
        if self.data['active'] is not None:
            entry = self.data['active']
            with _part(self.run, entry['name']).open('rb') as handle:
                digest = hashlib.sha256()
                remaining = entry['bytes']
                while remaining:
                    block = handle.read(min(1024*1024, remaining))
                    if not block:
                        raise ValueError('Truncated active receipt chunk')
                    digest.update(block)
                    remaining -= len(block)
                if digest.hexdigest() != entry['sha256']:
                    raise ValueError('Active receipt digest mismatch')

    def verify_prior_prefix(self, previous):
        """An append or rotation cannot rewrite previously published active bytes."""
        prior = previous.data['active']
        if prior is None:
            return
        index = int(_NAME.fullmatch(prior['name']).group(1))
        if index >= len(self.entries) or self.entries[index]['name'] != prior['name'] or self.entries[index]['bytes'] < prior['bytes']:
            raise ValueError('Receipt active chunk reordered or truncated')
        with _part(self.run, prior['name']).open('rb') as handle:
            digest = hashlib.sha256()
            remaining = prior['bytes']
            while remaining:
                block = handle.read(min(1024*1024, remaining))
                if not block:
                    raise ValueError('Truncated prior active receipt prefix')
                digest.update(block)
                remaining -= len(block)
            if digest.hexdigest() != prior['sha256']:
                raise ValueError('Rewritten active receipt prefix')

    @property
    def sealed(self): return self.data['sealed']


def receipt_path(run):
    run = Path(run)
    manifest = run/MANIFEST
    if manifest.exists() or manifest.is_symlink():
        return ReceiptFile(run)
    return run/'receipts.jsonl'


def open_receipt(run):
    return receipt_path(run).open('rb')


def receipt_sha256(run):
    """Hash the frozen logical stream and fail if its published inventory changes."""
    receipt = receipt_path(run)
    before = receipt.stat()
    with receipt.open('rb') as handle:
        digest = hashlib.file_digest(handle, 'sha256').hexdigest()
    after = receipt_path(run).stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError('Receipt stream changed during hash')
    if isinstance(receipt, ReceiptFile) and receipt.data != receipt_path(run).data:
        raise ValueError('Receipt inventory changed during hash')
    return digest


def receipt_limit(run):
    return MAX_TOTAL if isinstance(run if isinstance(run, ReceiptFile) else receipt_path(run), ReceiptFile) else 512*1024**2
