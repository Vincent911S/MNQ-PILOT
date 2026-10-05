"""Local checkpoint fault injection; no authenticated broker access."""
from contextlib import contextmanager
from datetime import timedelta
import errno
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pilot.practice_records import (checkpoint, CheckpointError, error_diagnostic,
    RunJournal, write_once, digest, retained_runs, verified_events, REPLACE_DELAYS)
from pilot.practice_candidate import CandidateRun
from pilot.practice_candidate_client import CandidateClient
from pilot.practice_candidate_feed import CandidateFeed
from pilot.practice_readback import ReadbackResult
from pilot.practice_smoke_feed import Prices
from pilot.domain import Config
from pilot.sessions import paper_config
from test_practice_candidate import POLICY, SPEC, NOW, path
from test_practice_readback import flat


def sharing_error(code=5):
    error = PermissionError(errno.EACCES, 'private OS message', 'private path')
    error.winerror = code
    return error


@contextmanager
def windows_reader(path):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes, close.restype = [wintypes.HANDLE], wintypes.BOOL
    handle = create(str(path), 0x80000000, 0x1 | 0x2, None, 3, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    released = False
    def release():
        nonlocal released
        if not released:
            if not close(handle):
                raise ctypes.WinError(ctypes.get_last_error())
            released = True
    try:
        yield release
    finally:
        release()


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'status.json'
        checkpoint(self.path, {'sequence': 1})

    def test_transient_windows_replace_retries_only_same_staged_file(self):
        real = Path.replace
        attempts = []
        def replace(source, target):
            attempts.append(source)
            if len(attempts) < 3:
                raise sharing_error(32)
            return real(source, target)
        with patch.object(Path, 'replace', replace), patch('pilot.practice_records.time.sleep') as sleep:
            checkpoint(self.path, {'sequence': 2})
        self.assertEqual(len(set(attempts)), 1)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [.01, .02])
        self.assertEqual(json.loads(self.path.read_text()), {'sequence': 2})
        self.assertFalse(list(self.path.parent.glob('*.tmp')))

    def test_persistent_replace_is_bounded_keeps_old_snapshot_and_diagnostic(self):
        with patch.object(Path, 'replace', side_effect=sharing_error()) as replace, patch('pilot.practice_records.time.sleep') as sleep:
            with self.assertRaises(CheckpointError) as caught:
                checkpoint(self.path, {'sequence': 2})
        self.assertEqual(replace.call_count, 4)
        self.assertAlmostEqual(sum(c.args[0] for c in sleep.call_args_list), .07)
        self.assertEqual(json.loads(self.path.read_text()), {'sequence': 1})
        self.assertEqual(len(list(self.path.parent.glob('*.tmp'))), 1)
        detail = error_diagnostic(caught.exception)
        self.assertEqual((detail['artifact'], detail['operation'], detail['winerror'], detail['attempts']),
                         ('status.json', 'replace', 5, 4))
        self.assertNotIn('private', str(caught.exception))

    def test_non_windows_permission_and_disk_errors_do_not_retry(self):
        for error in (PermissionError(errno.EACCES, 'private'), OSError(errno.ENOSPC, 'private')):
            with patch.object(Path, 'replace', side_effect=error) as replace, patch('pilot.practice_records.time.sleep') as sleep:
                with self.assertRaises(CheckpointError): checkpoint(self.path, {})
            replace.assert_called_once()
            sleep.assert_not_called()

    def test_write_sync_failure_never_retries_or_replaces_snapshot(self):
        with patch('pilot.practice_records.os.fsync', side_effect=sharing_error()) as sync, patch.object(Path, 'replace') as replace, patch('pilot.practice_records.time.sleep') as sleep:
            with self.assertRaises(CheckpointError) as caught:
                checkpoint(self.path, {})
        self.assertEqual(caught.exception.diagnostic['operation'], 'fsync_temp')
        sync.assert_called_once()
        replace.assert_not_called()
        sleep.assert_not_called()
        self.assertEqual(json.loads(self.path.read_text()), {'sequence': 1})

    def test_exclusive_temp_names_do_not_reuse_failed_staging(self):
        with patch.object(Path, 'replace', side_effect=OSError(errno.ENOSPC, 'private')):
            with self.assertRaises(CheckpointError): checkpoint(self.path, {'sequence': 2})
        failed = list(self.path.parent.glob('*.tmp'))[0]
        original = failed.read_bytes()
        checkpoint(self.path, {'sequence': 3})
        self.assertEqual(failed.read_bytes(), original)
        self.assertEqual(json.loads(self.path.read_text()), {'sequence': 3})

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_real_windows_reader_lock_recovers_after_release(self):
        with windows_reader(self.path) as release:
            with patch('pilot.practice_records.time.sleep', side_effect=lambda _: release()) as sleep:
                checkpoint(self.path, {'sequence': 2})
            sleep.assert_called_once_with(REPLACE_DELAYS[0])
        self.assertEqual(json.loads(self.path.read_text()), {'sequence': 2})

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_real_persistent_windows_lock_preserves_old_snapshot(self):
        with windows_reader(self.path):
            with self.assertRaises(CheckpointError) as caught:
                checkpoint(self.path, {'sequence': 2})
            self.assertIn(caught.exception.diagnostic['winerror'], (5, 32, 33))
            self.assertEqual(caught.exception.diagnostic['attempts'], 4)
            self.assertEqual(json.loads(self.path.read_text()), {'sequence': 1})

    def test_journal_intent_permission_failure_is_not_retried(self):
        journal = RunJournal(self.path.parent, POLICY, 'execute', clock=lambda: NOW)
        self.addCleanup(journal.close)
        with patch.object(journal, 'file') as stream:
            stream.write.side_effect = sharing_error()
            with self.assertRaises(PermissionError): journal.intent('entry-one', 'Order/place', {})
            with self.assertRaises(ValueError): journal.intent('entry-one', 'Order/place', {})
            stream.write.assert_called_once()
        self.assertTrue(journal.reservation.exists())


class RunnerCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.journal = RunJournal(self.temp.name, POLICY, 'execute', clock=lambda: NOW)
        self.addCleanup(self.journal.close)
        plan = {'mode': 'execute', 'policy': {'account_id': POLICY.account_id}, 'created_at': NOW.isoformat()}
        write_once(self.journal.path/'plan.json', plan)
        self.journal.append('plan', digest=digest(plan))
        self.api = CandidateClient('local', 'local', POLICY)
        self.feed = CandidateFeed(self.api, POLICY.contract_id, clock=lambda: NOW)
        self.run = CandidateRun(self.api, POLICY, self.journal, self.feed,
            paper_config(Config(), 'all', 'scalp'), SPEC, path(), 150000., clock=lambda: NOW,
            execute=True, monotonic=lambda: 0, sleep=lambda _: None)
        self.worker = Mock(pending=False)
        self.worker.close.return_value = True
        self.quote = Prices(23000., 23000.25, 23000., NOW, NOW, NOW, NOW)

    def execute(self):
        with patch('pilot.practice_candidate.ReadbackWorker', return_value=self.worker), patch('pilot.practice_candidate.market_reason', return_value=None), patch.object(self.feed, 'snapshot', return_value=self.quote), patch.object(self.api, 'mutate') as mutation:
            result = self.run.run()
        mutation.assert_not_called()
        self.worker.close.assert_called_once()
        self.assertTrue(self.api.readback_pending())
        return result

    def test_locked_status_still_writes_review_final_and_retains_reservation(self):
        with patch.object(Path, 'replace', side_effect=sharing_error()), patch('pilot.practice_records.time.sleep'):
            result = self.execute()
        self.assertEqual(result['status'], 'review_required')
        self.assertFalse(result['reconciled_flat'])
        self.assertTrue(self.journal.reservation.exists())
        records = retained_runs(self.temp.name)
        self.assertEqual(records[0]['status'], 'review_required')
        events = verified_events(self.journal.path)
        faults = [e for e in events if e['event'] in ('halt', 'status_publish_failed')]
        self.assertEqual(len(faults), 2)
        self.assertTrue(all(e['data']['diagnostic']['operation'] == 'replace' for e in faults))
        self.assertNotIn('private', json.dumps(result))

    def test_final_publish_failure_cannot_release_flat_reservation(self):
        self.run.stop_requested = True
        self.run.flat_reads = 2
        self.run.last_read = NOW
        self.worker.take.return_value = None
        original = self.run.publish
        calls = []
        def publish(status=None):
            calls.append(status)
            if status == 'stopped':
                raise CheckpointError(sharing_error(), 'replace', Path('status.json'), 4)
            return original(status)
        with patch.object(self.run, 'publish', side_effect=publish): result = self.execute()
        self.assertEqual(calls, [None, 'stopped'])
        self.assertEqual(result['status'], 'review_required')
        self.assertFalse(result['reconciled_flat'])
        self.assertTrue(self.journal.reservation.exists())

    def test_transient_replace_recovers_without_marking_run_uncertain(self):
        self.run.stop_requested = True
        self.run.flat_reads = 2
        self.run.last_read = NOW
        self.worker.take.return_value = None
        original = Path.replace
        attempts = []
        def replace(source, target):
            attempts.append(source)
            if len(attempts) == 1: raise sharing_error()
            return original(source, target)
        with patch.object(Path, 'replace', replace), patch('pilot.practice_records.time.sleep'):
            result = self.execute()
        self.assertEqual(result['status'], 'stopped')
        self.assertTrue(result['reconciled_flat'])
        self.assertFalse(self.journal.reservation.exists())
        self.assertFalse(any(e['event'] == 'halt' for e in verified_events(self.journal.path)))


if __name__ == '__main__': unittest.main()
