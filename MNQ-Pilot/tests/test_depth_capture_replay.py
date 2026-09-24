"""Boundary and integration tests for offline provider-to-feature replay."""
from contextlib import redirect_stdout
from dataclasses import asdict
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
