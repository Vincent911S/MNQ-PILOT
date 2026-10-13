"""Continuous receipt integrity and legacy compatibility checks."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.market_data import TradeEvent
from pilot.orderflow_collect import capture
from pilot.orderflow_service import WorkspaceRepository
from pilot.receipt_stream import ChunkWriter, ReceiptFile, receipt_path, receipt_limit, MAX_TOTAL


AT = datetime(2026, 10, 13, 2, tzinfo=timezone.utc)
RUN = 'orderflow-20261013T020000Z-12345678'


def row(number):
    at = AT + timedelta(seconds=number)
    event = TradeEvent('MNQ', 'c', number, at, at, 100 + number*.25, 1, 1)
    return (json.dumps({'kind': 'trade', 'identity': event.metadata(),
                        'processed_at': at.isoformat()}, separators=(',', ':'))+'\n').encode()


class ReceiptStreamTests(unittest.TestCase):
    def run_path(self, root):
        run = root/'orderflow'/RUN
        run.mkdir(parents=True)
        return run

    def test_rotation_retains_full_batches_offsets_and_final_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = self.run_path(root)
            batches = [[row(1), row(2)], [row(3), row(4)], [row(5), row(6)]]
            raw = b''.join(part for batch in batches for part in batch)
            with ChunkWriter(run, target=max(map(len, map(b''.join, batches)))+1, min_free=0) as writer:
                for batch in batches:
                    writer.write_batch(batch)
                self.assertEqual(writer.digest.hexdigest(), hashlib.sha256(raw).hexdigest())
                frozen = receipt_path(run)
                self.assertEqual(frozen.stat().st_size, len(raw))
                with frozen.open('rb') as handle:
                    self.assertEqual(handle.readline(), batches[0][0])
                    offset = len(batches[0][0]) + len(batches[0][1])
                    handle.seek(offset)
                    self.assertEqual(handle.readline(), batches[1][0])
                    handle.seek(0)
                    self.assertEqual(hashlib.file_digest(handle, 'sha256').hexdigest(), hashlib.sha256(raw).hexdigest())
            self.assertEqual(len(receipt_path(run).data['chunks']), 3)
            (run/'FINAL.json').write_text(json.dumps({'receipts_sha256': hashlib.sha256(raw).hexdigest()}))
            repo = WorkspaceRepository(root)
            document = repo.document(now=AT+timedelta(minutes=1))
            self.assertEqual(document['source']['prefix_bytes'], len(raw))
            self.assertEqual(document['source']['integrity'], 'finalized_bytes_verified')
            self.assertEqual(document['source']['receipt_sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(receipt_limit(run), MAX_TOTAL)

    def test_frozen_reader_does_not_follow_new_manifest_or_partial_tail(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            writer = ChunkWriter(run, target=1000, min_free=0)
            writer.write_batch([row(1)])
            frozen = receipt_path(run)
            first = row(1)
            with (run/'receipts-000000.jsonl').open('ab') as physical:
                physical.write(b'{"partial":')
            with frozen.open('rb') as handle:
                self.assertEqual(handle.read(), first)
                self.assertEqual(handle.read(), b'')
            # A failed write cannot make the uncommitted tail part of evidence.
            writer.close(seal=False)
            self.assertFalse(receipt_path(run).sealed)
            (run/'FINAL.json').write_text(json.dumps({'receipts_sha256': hashlib.sha256(first).hexdigest()}))
            self.assertEqual(WorkspaceRepository(Path(directory)).document(RUN)['status'], 'invalid')

    def test_unpublished_batch_waits_for_atomic_manifest_and_time_rotation(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            tick = [0]
            with ChunkWriter(run, target=4096, min_free=0, rotate_after=1,
                             clock=lambda: tick[0]) as writer:
                writer.write_batch([row(1)])
                frozen = receipt_path(run)
                writer.write_batch([row(2)], publish=False)
                self.assertEqual(frozen.stat().st_size, len(row(1)))
                self.assertEqual(receipt_path(run).stat().st_size, len(row(1)))
                writer.publish()
                self.assertEqual(receipt_path(run).stat().st_size, len(row(1))+len(row(2)))
                tick[0] = 2
                writer.write_batch([row(3)])
            self.assertEqual(len(receipt_path(run).data['chunks']), 2)

    def test_total_and_free_space_limits_precede_write(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            with ChunkWriter(run, target=4096, max_total=len(row(1)), min_free=0) as writer:
                writer.write_batch([row(1)])
                with self.assertRaisesRegex(ValueError, 'byte bound'):
                    writer.write_batch([row(2)])
                self.assertEqual(writer.total, len(row(1)))
            second = self.run_path(Path(directory)/'other')
            from types import SimpleNamespace
            with ChunkWriter(second, target=4096, min_free=2*1024**3) as writer, \
                 patch('pilot.receipt_stream.shutil.disk_usage', return_value=SimpleNamespace(free=1)):
                with self.assertRaisesRegex(ValueError, 'free-space'):
                    writer.write_batch([row(1)])
                self.assertEqual(writer.total, 0)

    def test_manifest_reorder_traversal_truncation_and_mutation_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = self.run_path(root)
            with ChunkWriter(run, target=len(row(1))+1, min_free=0) as writer:
                writer.write_batch([row(1)])
                writer.write_batch([row(2)])
            manifest = run/'receipts-manifest.json'
            original = json.loads(manifest.read_text())
            for bad in (
                lambda d: d['chunks'].reverse(),
                lambda d: d['chunks'][0].update(name='../escape.jsonl'),
                lambda d: d['chunks'][0].update(bytes=d['chunks'][0]['bytes']+1),
            ):
                data = json.loads(json.dumps(original))
                bad(data)
                manifest.write_text(json.dumps(data))
                self.assertEqual(WorkspaceRepository(root).document(RUN)['status'], 'invalid')
            repo = WorkspaceRepository(root)
            self.assertEqual(repo.document(RUN)['status'], 'invalid')
            manifest.write_text(json.dumps(original))
            self.assertEqual(repo.document(RUN)['status'], 'invalid')
            path = run/'receipts-000000.jsonl'
            raw = bytearray(path.read_bytes())
            raw[10] ^= 1
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                with receipt_path(run).open('rb') as handle:
                    handle.read()
            self.assertEqual(WorkspaceRepository(root).document(RUN)['status'], 'invalid')

    def test_live_append_cannot_rewrite_published_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = self.run_path(root)
            writer = ChunkWriter(run, target=4096, min_free=0)
            writer.write_batch([row(1)])
            repo = WorkspaceRepository(root)
            self.assertEqual(repo.document(RUN, now=AT+timedelta(seconds=5))['source']['prefix_bytes'], len(row(1)))
            writer.write_batch([row(2)])
            path = run/'receipts-000000.jsonl'
            raw = bytearray(path.read_bytes())
            raw[8] ^= 1
            path.write_bytes(raw)
            self.assertEqual(repo.document(RUN, now=AT+timedelta(seconds=5))['status'], 'invalid')
            writer.close(seal=False)

    def test_closed_chunk_metadata_mutation_invalidates_live_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = self.run_path(root)
            writer = ChunkWriter(run, target=len(row(1))+1, min_free=0)
            writer.write_batch([row(1)])
            writer.write_batch([row(2)])
            repo = WorkspaceRepository(root)
            self.assertNotEqual(repo.document(RUN, now=AT+timedelta(seconds=5))['status'], 'invalid')
            part = run/'receipts-000000.jsonl'
            before = part.stat()
            raw = bytearray(part.read_bytes())
            raw[8] ^= 1
            part.write_bytes(raw)
            os.utime(part, ns=(before.st_atime_ns, before.st_mtime_ns+1_000_000_000))
            self.assertEqual(repo.document(RUN, now=AT+timedelta(seconds=5))['status'], 'invalid')
            writer.close(seal=False)

    def test_windows_manifest_replace_retries_only_temporary_access_denial(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            real_replace = os.replace
            calls = []
            def replace_once(source, target):
                calls.append(1)
                if len(calls) == 1:
                    error = PermissionError('synthetic sharing violation')
                    error.winerror = 5
                    raise error
                return real_replace(source, target)
            with patch('pilot.receipt_stream.os.replace', side_effect=replace_once), \
                 patch('pilot.receipt_stream.time.sleep'):
                with ChunkWriter(run, min_free=0) as writer:
                    writer.write_batch([row(1)])
            self.assertGreaterEqual(len(calls), 3)
            self.assertTrue(receipt_path(run).sealed)

    def test_failed_manifest_replace_preserves_temp_and_unsealed_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            error = PermissionError('persistent synthetic sharing violation')
            error.winerror = 5
            with ChunkWriter(run, min_free=0) as writer:
                with patch('pilot.receipt_stream.os.replace', side_effect=error), \
                     patch('pilot.receipt_stream.time.sleep'):
                    with self.assertRaises(PermissionError):
                        writer.write_batch([row(1)])
                    # The failed batch remains physical but unpublished; do not
                    # silently overwrite or discard its failed manifest temp.
                    self.assertTrue((run/'receipts-manifest.json.tmp').exists())
                    writer.close(seal=False)
            self.assertFalse(receipt_path(run).sealed)
            self.assertEqual(receipt_path(run).stat().st_size, 0)

    def test_interrupt_after_write_before_collector_count_stays_unsealed(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            empty = hashlib.sha256().hexdigest()
            with self.assertRaises(KeyboardInterrupt):
                with ChunkWriter(run, min_free=0, capture_state=lambda: (0, empty)) as writer:
                    writer.write_batch([row(1)])
                    raise KeyboardInterrupt
            self.assertFalse(receipt_path(run).sealed)
            self.assertEqual(receipt_path(run).stat().st_size, len(row(1)))

    def test_clean_interrupt_with_accounted_rows_seals(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            raw = row(1)
            state = [0, hashlib.sha256().hexdigest()]
            with self.assertRaises(KeyboardInterrupt):
                with ChunkWriter(run, min_free=0,
                                 capture_state=lambda: tuple(state)) as writer:
                    writer.write_batch([raw], publish=False)
                    state[:] = [1, hashlib.sha256(raw).hexdigest()]
                    raise KeyboardInterrupt
            self.assertTrue(receipt_path(run).sealed)
            self.assertEqual(receipt_path(run).stat().st_size, len(raw))

    def test_interrupt_during_physical_write_stays_unsealed(self):
        with tempfile.TemporaryDirectory() as directory:
            run = self.run_path(Path(directory))
            raw = row(1)
            with self.assertRaises(KeyboardInterrupt):
                with ChunkWriter(run, min_free=0,
                                 capture_state=lambda: (1, hashlib.sha256(raw).hexdigest())) as writer:
                    writer.write_batch([raw])
                    writer.handle.write(b'incomplete')
                    raise KeyboardInterrupt
            self.assertFalse(receipt_path(run).sealed)
            self.assertEqual(receipt_path(run).stat().st_size, len(raw))
            self.assertGreater((run/'receipts-000000.jsonl').stat().st_size, len(raw))

    def test_legacy_path_and_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            path = run/'receipts.jsonl'
            path.write_bytes(b'{}\n')
            self.assertEqual(receipt_path(run), path)
            self.assertEqual(receipt_limit(run), 512*1024**2)

    def test_continuous_collector_is_market_only_and_seals_owner_stop(self):
        from types import SimpleNamespace
        class Stop:
            calls = 0
            def is_set(self):
                self.calls += 1
                return self.calls > 4
        class Socket:
            def __init__(self):
                self.sent = []
                self.frames = iter(['{}\x1e',
                    '{"type":3,"invocationId":"trades"}\x1e',
                    '{"type":3,"invocationId":"quotes"}\x1e',
                    '{"type":3,"invocationId":"depth"}\x1e'])
            def send(self, value): self.sent.append(value)
            def recv(self): return next(self.frames)
            def close(self): pass
        socket = Socket()
        client = SimpleNamespace(token='test-token', username='test', api_key='test-key',
                                 select_mnq=lambda: {'id':'MNQ','name':'MNQ','tickSize':.25,'tickValue':.5})
        with tempfile.TemporaryDirectory() as directory, \
             patch('pilot.research_session_context.capture_context', return_value={'status':'available'}), \
             patch('pilot.research_history_bridge.BridgeWorker'):
            run = Path(directory)/RUN
            result = capture(client, run, seconds=10, max_events=100, continuous=True,
                             connect=lambda *args, **kwargs: socket, stop_event=Stop())
            self.assertEqual(result['stop_reason'], 'owner_stop')
            self.assertTrue(result['receipts_sealed'])
            self.assertEqual(result['receipts'], 0)
            self.assertTrue(isinstance(receipt_path(run), ReceiptFile))
            self.assertFalse((run/'receipts.jsonl').exists())
            self.assertFalse(any('Order/' in message or 'Account/' in message for message in socket.sent))
            self.assertIsNone(client.token)

    def test_continuous_collector_clean_ctrl_c_seals_operator_stop(self):
        from types import SimpleNamespace
        class Socket:
            def __init__(self): self.sent = []
            def send(self, value): self.sent.append(value)
            def recv(self): raise KeyboardInterrupt
            def close(self): pass
        socket = Socket()
        client = SimpleNamespace(token='test-token', username='test', api_key='test-key',
                                 select_mnq=lambda: {'id':'MNQ','name':'MNQ','tickSize':.25,'tickValue':.5})
        with tempfile.TemporaryDirectory() as directory, \
             patch('pilot.research_session_context.capture_context', return_value={'status':'available'}), \
             patch('pilot.research_history_bridge.BridgeWorker'):
            run = Path(directory)/RUN
            result = capture(client, run, seconds=10, max_events=100, continuous=True,
                             connect=lambda *args, **kwargs: socket)
            self.assertEqual(result['stop_reason'], 'operator_stop')
            self.assertTrue(result['receipts_sealed'])
            self.assertTrue(receipt_path(run).sealed)
            self.assertEqual(result['receipts_sha256'], hashlib.sha256().hexdigest())
            self.assertFalse(any('Order/' in message or 'Account/' in message for message in socket.sent))


if __name__ == '__main__':
    unittest.main()
