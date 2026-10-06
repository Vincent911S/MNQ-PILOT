import csv
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from pilot.historical import EmptyDatasetError
from pilot.practice_warmup import (PracticeWarmupIntegrityError,
                                   load_practice_warmup)


START = datetime(2026, 10, 5, 2, 34, 20, tzinfo=timezone.utc)
CONTRACT = {'id': 'CON.F.US.MNQ.Z26'}


class FakeTime:
    def __init__(self, current=START):
        self.current = current
        self.elapsed = 0.

    def clock(self):
        return self.current

    def monotonic(self):
        return self.elapsed

    def advance(self, seconds):
        self.current += timedelta(seconds=seconds)
        self.elapsed += seconds


class FakeCancel:
    def __init__(self, time, stopped=False):
        self.time = time
        self.stopped = stopped

    def is_set(self):
        return self.stopped

    def wait(self, seconds):
        self.time.advance(seconds)
        return self.stopped


class FakeClient:
    def call(self, _path, _payload):
        raise AssertionError('network transport must be mocked')


def write_rows(path, rows):
    with Path(path).open('w', newline='', encoding='utf-8') as stream:
        out = csv.writer(stream)
        out.writerow(['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        for ts in rows:
            out.writerow([ts.isoformat(), 23000., 23001., 22999., 23000.25, 10])


class PracticeWarmupTests(unittest.TestCase):
    def setUp(self):
        # Keep test artifacts inside the writable checkout on restricted Windows
        # runners; cleanup still verifies that no handle remains open.
        self.temp = TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.time = FakeTime()
        self.cancel = FakeCancel(self.time)
        self.feed = type('Feed', (), {})()
        self.feed.contract_id = CONTRACT['id']
        self.feed.fault = False
        self.feed.lock = threading.Lock()
        self.pulses = 0

    def pulse(self):
        self.pulses += 1

    def downloader(self, _client, _contract, start, end, path, _cancel, _progress):
        write_rows(path, (start + timedelta(minutes=i)
                          for i in range(int((end-start).total_seconds()//60))))

    def load(self, **kwargs):
        return load_practice_warmup(
            FakeClient(), CONTRACT, self.root, self.cancel, feed=self.feed,
            clock=self.time.clock, monotonic=self.time.monotonic,
            on_wait=self.pulse, **kwargs)

    def test_contiguous_history_returns_immutable_fixed_seam_context(self):
        with patch('pilot.practice_warmup.download_bars', side_effect=self.downloader), \
                patch('pilot.practice_warmup.download_tail', side_effect=self.downloader):
            result = self.load()
        self.assertEqual(result.status, 'ready')
        self.assertEqual(result.seam, datetime(2026, 10, 5, 2, 35, tzinfo=timezone.utc))
        self.assertEqual(len(result.rows), 90)
        self.assertEqual(result.rows[0].timestamp, '2026-10-05T01:05:00+00:00')
        self.assertEqual(result.rows[-1].timestamp, '2026-10-05T02:34:00+00:00')
        self.assertEqual(result.provenance_status, 'validated_completed_ohlcv')
        self.assertTrue(result.ready)
        self.assertEqual(len(set(result.archive_paths)), 2)
        self.assertTrue(all(path.parent == self.root and path.exists()
                            for path in result.archive_paths))
        self.assertEqual(len(result.archive_manifest), 2)
        for path, archived in zip(result.archive_paths, result.archive_manifest):
            self.assertEqual(archived.name, path.name)
            self.assertEqual(archived.bytes, path.stat().st_size)
            self.assertEqual(archived.sha256, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertGreater(self.pulses, 2)
        with self.assertRaises(Exception):
            result.rows[0].close = 1

    def test_insufficient_and_gapped_history_return_usable_contiguous_tail(self):
        for available, gap_at, expected in ((45, None, 45), (90, 40, 49)):
            with self.subTest(available=available, gap_at=gap_at):
                self.time = FakeTime()
                self.cancel = FakeCancel(self.time)

                def download(_client, _contract, start, end, path, _cancel, _progress):
                    rows = [start + timedelta(minutes=i)
                            for i in range(int((end-start).total_seconds()//60))]
                    if end-start > timedelta(minutes=1):
                        rows = rows[-max(0, available-1):]
                        if gap_at is not None:
                            rows = [row for i, row in enumerate(rows) if i != gap_at]
                    write_rows(path, rows)

                with patch('pilot.practice_warmup.download_bars', side_effect=download), \
                        patch('pilot.practice_warmup.download_tail', side_effect=download):
                    result = self.load()
                self.assertEqual(result.status, 'partial')
                self.assertEqual(len(result.rows), expected)
                self.assertEqual(result.failure_reason, 'INSUFFICIENT_CONTIGUOUS_HISTORY')
                self.assertEqual(result.rows[-1].timestamp, '2026-10-05T02:34:00+00:00')

    def test_partial_overlap_and_duplicate_archives_fail_closed(self):
        def malformed(kind):
            def download(_client, _contract, start, end, path, _cancel, _progress):
                rows = [start + timedelta(minutes=i)
                        for i in range(int((end-start).total_seconds()//60))]
                if end-start == timedelta(minutes=1):
                    if kind == 'partial':
                        rows = [end]
                    elif kind == 'overlap':
                        rows = [start-timedelta(minutes=1), start]
                    elif kind == 'duplicate':
                        rows = [start, start]
                write_rows(path, rows)
            return download

        for kind in ('partial', 'overlap', 'duplicate'):
            with self.subTest(kind=kind):
                self.time = FakeTime()
                self.cancel = FakeCancel(self.time)
                download = malformed(kind)
                with patch('pilot.practice_warmup.download_bars', side_effect=download), \
                        patch('pilot.practice_warmup.download_tail', side_effect=download), \
                        self.assertRaises(PracticeWarmupIntegrityError):
                    self.load()

    def test_unavailable_history_returns_structured_failure(self):
        with patch('pilot.practice_warmup.download_bars',
                   side_effect=EmptyDatasetError('no completed bars')), \
                patch('pilot.practice_warmup.download_tail',
                      side_effect=EmptyDatasetError('no completed tail')):
            result = self.load()
        self.assertEqual((result.status, result.failure_reason, result.rows),
                         ('unavailable', 'HISTORY_UNAVAILABLE', ()))
        self.assertEqual(result.provenance_status, 'history_unavailable')
        self.assertEqual(len(result.archive_paths), 2)

    def test_cancellation_before_download_is_structured_and_writes_nothing(self):
        self.cancel.stopped = True
        with patch('pilot.practice_warmup.download_bars') as download:
            result = self.load()
        download.assert_not_called()
        self.assertEqual((result.status, result.failure_reason),
                         ('cancelled', 'CANCELLED'))
        self.assertEqual(result.archive_paths, ())

    def test_feed_fault_during_wait_stops_before_tail_download(self):
        def pulse():
            self.pulses += 1
            if self.pulses == 4:
                with self.feed.lock:
                    self.feed.fault = True

        self.pulse = pulse
        with patch('pilot.practice_warmup.download_bars', side_effect=self.downloader), \
                patch('pilot.practice_warmup.download_tail') as tail:
            result = self.load()
        tail.assert_not_called()
        self.assertEqual((result.status, result.failure_reason),
                         ('feed_fault', 'FEED_FAULT_DURING_WARMUP'))

    def test_feed_fault_during_tail_cannot_publish_ready_context(self):
        def tail(*args):
            self.downloader(*args)
            with self.feed.lock:
                self.feed.fault = True

        with patch('pilot.practice_warmup.download_bars', side_effect=self.downloader), \
                patch('pilot.practice_warmup.download_tail', side_effect=tail):
            result = self.load()
        self.assertEqual((result.status, result.failure_reason, result.rows),
                         ('feed_fault', 'FEED_FAULT_DURING_WARMUP', ()))

    def test_trading_day_boundary_is_never_crossed(self):
        self.time = FakeTime(datetime(2026, 10, 5, 21, 59, 20,
                                     tzinfo=timezone.utc))
        self.cancel = FakeCancel(self.time)
        with patch('pilot.practice_warmup.download_bars', side_effect=self.downloader), \
                patch('pilot.practice_warmup.download_tail', side_effect=self.downloader):
            result = self.load()
        self.assertEqual(result.seam,
                         datetime(2026, 10, 5, 22, 0, tzinfo=timezone.utc))
        self.assertEqual((result.status, result.rows, result.failure_reason),
                         ('unavailable', (), 'LATEST_COMPLETED_MINUTE_UNAVAILABLE'))


if __name__ == '__main__':
    unittest.main()
