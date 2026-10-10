"""Scaled resource-boundary tests use small synthetic receipts, never new evidence."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.confluence_dataset import build_dataset, examples
from pilot.confluence_pipeline import audit_sources
from pilot.confluence_research import load_dataset, chronological_split
from test_confluence_pipeline import capture, campaign


class ScalingTests(unittest.TestCase):
    def test_raw_corpus_can_exceed_derived_budget_without_changing_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [capture(root/'sources', i)/'receipts.jsonl' for i in range(3)]
            baseline = root/'baseline.jsonl'
            original = build_dataset(paths, baseline)
            budget = baseline.stat().st_size + 1024
            self.assertGreater(sum(p.stat().st_size for p in paths), budget)
            with patch('pilot.confluence_dataset.MAX_DATASET_BYTES', budget):
                scaled = build_dataset(paths, root/'scaled.jsonl')
            self.assertEqual(scaled, original)
            self.assertEqual(baseline.read_bytes(), (root/'scaled.jsonl').read_bytes())

    def test_fifteen_sources_keep_real_session_partition_and_stable_sort(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [capture(root/'sources', i)/'receipts.jsonl' for i in range(15)]
            first = build_dataset(paths, root/'first.jsonl')
            reversed_meta = build_dataset(list(reversed(paths)), root/'reverse.jsonl')
            self.assertEqual(first['dataset_sha256'], reversed_meta['dataset_sha256'])
            _, rows, _ = load_dataset(root/'first.jsonl')
            split = chronological_split(rows, 15)
            self.assertEqual(split['status'], 'ready')
            self.assertEqual([len(split['session_dates'][k]) for k in ('train','validation','holdout')], [9,3,3])
            self.assertEqual(len(rows), 30)

    def test_corpus_bound_rejects_before_replay_in_both_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = [capture(root/'sources', i) for i in range(2)]
            paths = [p/'receipts.jsonl' for p in sources]
            bound = sum(p.stat().st_size for p in paths)-1
            with patch('pilot.confluence_pipeline.MAX_CORPUS_BYTES', bound), patch('pilot.confluence_pipeline._audit_one') as replay:
                self.assertEqual(audit_sources(sources)['status'], 'invalid')
                replay.assert_not_called()
            with patch('pilot.confluence_dataset.MAX_CORPUS_BYTES', bound), patch('pilot.confluence_dataset.examples') as replay:
                with self.assertRaisesRegex(ValueError, 'Combined inputs'):
                    build_dataset(paths, root/'out.jsonl')
                replay.assert_not_called()
            self.assertFalse((root/'out.jsonl').exists())

    def test_individual_source_bound_stays_enforced(self):
        with tempfile.TemporaryDirectory() as directory:
            source = capture(Path(directory)/'sources')
            with patch('pilot.confluence_pipeline.MAX_FILE', 1):
                self.assertEqual(audit_sources([source])['status'], 'invalid')
            with patch('pilot.confluence_dataset.MAX_FILE', 1):
                with self.assertRaisesRegex(ValueError, 'Input exceeds'):
                    examples(source/'receipts.jsonl')

    def test_remaining_row_budget_counts_rejections_across_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [capture(root/'sources', i)/'receipts.jsonl' for i in range(2)]
            with patch('pilot.confluence_dataset.MAX_DATASET_RECORDS', 3):
                with self.assertRaisesRegex(ValueError, 'observation bound'):
                    build_dataset(paths, root/'out.jsonl')
            self.assertFalse((root/'out.jsonl').exists())
            # Rejections alone must also obey the extraction budget.
            raw = [json.loads(line) for line in paths[0].read_text().splitlines()]
            for row in raw:
                from datetime import datetime, timedelta
                at = datetime.fromisoformat(row['processed_at']) + timedelta(seconds=3)
                row['processed_at'] = at.isoformat()
            rejected = root/'rejected.jsonl'
            rejected.write_text(''.join(json.dumps(r)+'\n' for r in raw))
            with self.assertRaisesRegex(ValueError, 'rejected observation bound'):
                examples(rejected, max_records=1)

    def test_remaining_byte_budget_stops_extraction_and_retains_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = capture(root/'sources')/'receipts.jsonl'
            with self.assertRaisesRegex(ValueError, 'retained evidence byte bound'):
                examples(path, max_bytes=1)
            target = root/'out.jsonl'
            target.write_bytes(b'preserved')
            with self.assertRaises(FileExistsError):
                build_dataset([path], target)
            self.assertEqual(target.read_bytes(), b'preserved')

    def test_campaign_records_separate_limits_and_blocks_late_bad_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = [capture(root/'sources', i) for i in range(3)]
            final = sources[-1]/'FINAL.json'
            value = json.loads(final.read_text()); value['receipts_sha256'] = '0'*64
            final.write_text(json.dumps(value))
            with patch('pilot.confluence_pipeline.run_research') as research:
                result = campaign(sources, root)
            research.assert_not_called()
            self.assertEqual(result['status'], 'blocked')
            plan = json.loads(next((root/'reports'/'confluence-pipeline').glob('*/plan.json')).read_text())
            self.assertGreater(plan['resource_limits']['raw_corpus_bytes'], plan['resource_limits']['dataset_bytes'])
            self.assertEqual(plan['minimum_sessions'], 15)
