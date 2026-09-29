from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.research_evidence import EvidenceStore
from pilot.research_platform import digest, run_recording
from tools.validate_research import validate_report


class ResearchWorkflowTests(unittest.TestCase):
    def test_validation_plan_and_failures_are_registered_before_fit(self):
        report = {'dataset_sha256': '0'*64, 'candidates': [], 'outcomes': []}
        report['report_sha256'] = digest(report)
        plan = {'holdout_start': '2026-01-10T00:00:00Z', 'folds': []}
        with tempfile.TemporaryDirectory() as directory:
            with EvidenceStore(Path(directory)/'evidence.sqlite') as store:
                with patch.object(store, 'finish_run', wraps=store.finish_run) as finish:
                    with self.assertRaises(ValueError):
                        validate_report(report, plan, store)
                run = store.read_run(finish.call_args.args[0])
                self.assertEqual(run['status'], 'failure')
                self.assertEqual(run['definition']['plan'], plan)
                self.assertEqual(run['events'][-1]['kind'], 'run_failed')

    def test_tampered_report_is_rejected(self):
        report = {'dataset_sha256': '0'*64, 'candidates': [], 'outcomes': [], 'report_sha256': '1'*64}
        with tempfile.TemporaryDirectory() as directory:
            with EvidenceStore(Path(directory)/'evidence.sqlite') as store:
                with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                    validate_report(report, {}, store)

    def test_bad_recording_failure_is_retained_without_changing_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'invalid.csv'
            original = 'timestamp,price,volume\n2026-01-01T00:00:00Z,100,1\n'
            path.write_text(original, encoding='utf-8', newline='\n')
            with EvidenceStore(Path(directory)/'evidence.sqlite') as store:
                with patch.object(store, 'finish_run', wraps=store.finish_run) as finish:
                    with self.assertRaisesRegex(ValueError, 'identified'):
                        run_recording(path, store)
                self.assertEqual(store.read_run(finish.call_args.args[0])['status'], 'failure')
                self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_registered_walkforward_runs_real_shared_fitter(self):
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = {'dataset_sha256': '0'*64, 'candidates': [], 'outcomes': []}
        for partition, start in enumerate((1, 11, 21)):
            for i in range(6):
                cid = f'{partition}-{i}'
                observed = (base+timedelta(hours=start+i*.4)).isoformat()
                end = (base+timedelta(hours=start+i*.4, minutes=5)).isoformat()
                report['candidates'].append({'candidate_id': cid, 'available_at': observed,
                                             'features': [1. if i%2==0 else -1.]*7})
                report['outcomes'].append({'candidate_id': cid, 'observed_at': observed,
                                          'outcome_available_at': end, 'outcome_end': end,
                                          'status': 'closed', 'mode': 'research_independent',
                                          'net': 2. if i%2==0 else -1., 'r_multiple': 1. if i%2==0 else -.5})
        report['report_sha256'] = digest(report)
        fold = {'name': 'fixture'}
        for key, hour in zip(('train_start', 'train_end', 'validation_start', 'validation_end', 'test_start', 'test_end'),
                             (0, 10, 10, 20, 20, 30)):
            fold[key] = (base+timedelta(hours=hour)).isoformat()
        plan = {'folds': [fold], 'holdout_start': (base+timedelta(hours=40)).isoformat(), 'min_samples': 2}
        with tempfile.TemporaryDirectory() as directory:
            with EvidenceStore(Path(directory)/'evidence.sqlite') as store:
                result = validate_report(report, plan, store)
                self.assertEqual(store.read_run(result['run_id'])['status'], 'success')
                self.assertEqual(result['folds'][0]['partition_counts']['train'], 6)
                self.assertNotIn('account_equity', result['folds'][0]['test_all'])


if __name__ == '__main__':
    unittest.main()
