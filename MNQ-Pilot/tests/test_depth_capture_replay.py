"""Boundary and integration tests for offline provider-to-feature replay."""
from contextlib import redirect_stdout
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.depth_capture_replay import (
    envelope_for, main, replay_depth_capture, validated_rows,
)
from pilot.depth_semantics import SemanticsError, analyze_capture
from pilot.projectx_depth import ProjectXDepthAdapter
from pilot.readiness import Status
from test_depth_semantics import payload, rows_for


class DepthCaptureReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'capture.jsonl'

    def write(self, rows):
        self.path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')

    def test_replay_preserves_disagreement_and_never_promotes_provider_metrics(self):
        self.write(rows_for([
            payload(2, 100, 3, 0), payload(1, 101, 4, 0),
            payload(9, 100, 2, 0), payload(2, 100, 2, 0),
            payload(9, 100, 2, 0),
        ]))
        before = self.path.read_bytes()
        report = replay_depth_capture(self.path)
        self.assertFalse(report.ready)
        self.assertEqual(report.adapter_view.diagnostics.best_quantity_mismatches, 1)
        self.assertEqual(report.adapter_view.diagnostics.best_quantity_matches, 1)
        self.assertEqual(report.adapter_view.snapshot.bids[0].quantity, 2)
        self.assertIsNotNone(report.book_metrics)
        for metric in asdict(report.book_metrics).values():
            self.assertEqual(metric['status'], Status.UNAVAILABLE)
            self.assertIsNone(metric['value'])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(replay_depth_capture(self.path), report)
        self.assertIsNone(report.empirical_evidence)
        self.assertIsNone(report.empirical_book_metrics)

    def test_empirical_replay_is_opt_in_and_remains_provider_unverified(self):
        base = datetime(2026, 9, 21, 22, 40, 25, tzinfo=timezone.utc)
        values = []
        offsets = []
        for index in range(5):
            offsets.extend((index * .1, index * .1 + .05))
            values.extend((
                payload(2, 100 - index * .25, index + 1, 0),
                payload(1, 100.25 + index * .25, index + 2, 0),
            ))
        values.append(payload(0, 0, 0, 0))
        offsets.append(2.1)
        rows = rows_for(values)
        for row, offset in zip(rows[1:-1], offsets):
            timestamp = (base + timedelta(seconds=offset)).isoformat()
            row['payload']['timestamp'] = timestamp
            row['received_at'] = timestamp
        self.write(rows)

        strict = replay_depth_capture(self.path)
        self.assertIsNone(strict.empirical_evidence)
        empirical = replay_depth_capture(self.path, empirical=True)
        self.assertTrue(empirical.empirical_evidence.eligible)
        self.assertFalse(empirical.empirical_evidence.provider_verified)
        self.assertFalse(empirical.empirical_evidence.trading_authorized)
        self.assertFalse(empirical.empirical_evidence.snapshot_complete)
        self.assertEqual(empirical.empirical_book_metrics.spread_ticks.value, Decimal('1'))
        self.assertFalse(empirical.empirical_book_metrics.spread_ticks.provider_verified)

        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(['--capture', str(self.path), '--empirical']), 0)
        encoded = json.loads(output.getvalue())
        evidence = encoded['report']['empirical_evidence']
        self.assertTrue(evidence['eligible'])
        self.assertFalse(evidence['provider_verified'])
        self.assertFalse(evidence['trading_authorized'])

    def test_direct_serial_application_matches_file_replay(self):
        rows = rows_for([payload(6, 0, 0, 0), payload(2, 100, 5, 0),
                         payload(1, 101, 4, 0), payload(10, 101, 4, 0)])
        self.write(rows)
        report = replay_depth_capture(self.path)
        meta = rows[0]
        adapter = ProjectXDepthAdapter(
            meta['contract']['id'], meta['connection_id'], meta['run_id'],
            tick_size=Decimal('0.25'),
            entitlement_evidence_id='capture_sha256:' + report.capture_sha256,
        )
        for row in rows[1:-1]:
            adapter.apply(row['payload'], envelope_for(row), row['subscription_phase'])
        self.assertEqual(adapter.view(), report.adapter_view)

    def test_second_read_must_match_validated_hash(self):
        self.write(rows_for())
        original = analyze_capture

        def change_after_validation(path):
            report = original(path)
            self.path.write_text('not the validated input\n', encoding='utf-8')
            return report

        with patch('pilot.depth_capture_replay.analyze_capture', side_effect=change_after_validation):
            with self.assertRaisesRegex(SemanticsError, 'capture_changed_during_validation'):
                validated_rows(self.path)

    def test_abnormal_or_mixed_capture_is_rejected_before_adapter_construction(self):
        for mutation in ('identity', 'planned'):
            rows = rows_for()
            if mutation == 'identity':
                rows[1]['connection_id'] = 'another-connection'
            else:
                rows[-1]['termination_reason'] = 'planned_interruption'
            self.write(rows)
            with patch('pilot.projectx_depth.ProjectXDepthAdapter') as adapter:
                with self.assertRaises(SemanticsError):
                    replay_depth_capture(self.path)
                adapter.assert_not_called()

    def test_cli_failure_does_not_echo_untrusted_payload(self):
        self.path.write_text('private-provider-error', encoding='utf-8')
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(['--capture', str(self.path)]), 2)
        self.assertNotIn('private-provider-error', output.getvalue())
        self.assertFalse(json.loads(output.getvalue())['ok'])


if __name__ == '__main__':
    unittest.main()
