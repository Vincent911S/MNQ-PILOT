import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.learned_data import load_dataset, validate_dataset, write_json, from_csv
from pilot.kronos_research import run_benchmark, windows, verify_assets
from pilot.kronos_setup import CODE_REVISION, MODEL_REVISION, TOKENIZER_REVISION, FILES
from pilot.learned_data import sha256_file


def dataset(count=40):
    start = datetime(2026, 10, 12, 0, 0, tzinfo=timezone.utc)
    return {'schema_version': 1, 'contract_id': 'CON.F.US.MNQ.Z26', 'interval_seconds': 60,
        'source_status': 'synthetic', 'source': {'origin': 'test', 'availability_basis': 'synthetic_bar_close'},
        'bars': [{'timestamp': (start+timedelta(minutes=i)).isoformat(),
                  'available_at': (start+timedelta(minutes=i+1)).isoformat(),
                  'open': 20000+i*.25, 'high': 20001+i*.25, 'low': 19999+i*.25,
                  'close': 20000+i*.25, 'volume': 20} for i in range(count)]}


class FakeModel:
    metadata = {'name': 'test_double_not_Kronos'}

    def __init__(self):
        self.calls = []

    def forecast(self, context, timestamps, seed):
        self.calls.append(copy.deepcopy((context, timestamps, seed)))
        return [context[-1]['close']+.25 for _ in timestamps]


class LearnedDataTests(unittest.TestCase):
    def test_rejects_bad_identity_geometry_and_availability(self):
        mutations = [lambda d: d.update(contract_id='MNQ1!'),
            lambda d: d['bars'][0].update(high=1),
            lambda d: d['bars'][0].update(volume=True),
            lambda d: d['bars'][0].update(close=float('nan')),
            lambda d: d['bars'][0].update(open=20000.1),
            lambda d: d['bars'][0].update(available_at=d['bars'][0]['timestamp']),
            lambda d: d['bars'][0].update(timestamp='2026-10-12T00:00:00'),
            lambda d: d['bars'].__setitem__(1, d['bars'][0].copy())]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                value = dataset(); mutate(value)
                with self.assertRaises(ValueError):
                    validate_dataset(value)

    def test_duplicate_json_and_non_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'data.json'
            path.write_text('{"schema_version":1,"schema_version":1}', encoding='utf-8')
            with self.assertRaises(ValueError): load_dataset(path)
            with self.assertRaises(FileExistsError): write_json(path, {})

    def test_timezone_normalization(self):
        value = dataset(1)
        value['bars'][0].update(timestamp='2026-10-11T14:00:00-10:00', available_at='2026-10-11T14:01:00-10:00')
        self.assertEqual(validate_dataset(value)['bars'][0]['timestamp'], '2026-10-12T00:00:00+00:00')

    def test_csv_requires_explicit_identity_and_labels_assumed_availability(self):
        with tempfile.TemporaryDirectory() as folder:
            path, out = Path(folder)/'bars.csv', Path(folder)/'out.json'
            path.write_text('timestamp,open,high,low,close,volume\n2026-10-12T00:00:00Z,20000,20001,19999,20000,10\n', encoding='utf-8')
            with self.assertRaises(ValueError): from_csv(path, out, None)
            result = from_csv(path, out, 'CON.F.US.MNQ.Z26')
            self.assertEqual(result['source_status'], 'exploratory')
            self.assertIn('assumed_bar_close', result['source']['availability_basis'])


class KronosResearchTests(unittest.TestCase):
    def test_future_prices_never_enter_predictor_and_baselines_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); path = root/'data.json'; fake = FakeModel()
            value = dataset(); write_json(path, value)
            report = run_benchmark(path, root/'first', context=16, horizon=2, paths=2,
                                   max_windows=1, backend_factory=lambda: fake)
            self.assertEqual(len(fake.calls), 2)
            self.assertEqual(fake.calls[0][0], value['bars'][:16])
            value['bars'][16]['high'] += 100; value['bars'][16]['close'] += 100
            second_path = root/'changed.json'; write_json(second_path, value)
            second = FakeModel()
            run_benchmark(second_path, root/'second', context=16, horizon=2, paths=2,
                          max_windows=1, backend_factory=lambda: second)
            self.assertEqual(fake.calls, second.calls)
            self.assertEqual(set(report['metrics']), {'kronos', 'persistence', 'linear_drift'})
            self.assertFalse(report['promotion_eligible'])
            self.assertFalse(report['weights_updated'])

    def test_missing_intervals_and_sessions_are_excluded(self):
        value = dataset()
        value['bars'].pop(10)
        self.assertEqual(next(windows(value, 16, 2, 2))[2], 'missing_interval')
        value = dataset(20)
        start = datetime(2026, 10, 11, 21, 50, tzinfo=timezone.utc)
        for i, bar in enumerate(value['bars']):
            bar['timestamp'] = (start+timedelta(minutes=i)).isoformat()
            bar['available_at'] = (start+timedelta(minutes=i+1)).isoformat()
        self.assertEqual(next(windows(value, 16, 2, 2))[2], 'session_boundary')

    def test_delayed_publication_is_not_forecast_as_future(self):
        value = dataset()
        value['bars'][15]['available_at'] = value['bars'][18]['available_at']
        self.assertEqual(next(windows(value, 16, 2, 2))[2], 'delayed_context_past_first_target_close')

    def test_insufficient_data_does_not_load_model(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); write_json(root/'data.json', dataset(5))
            with patch('pilot.kronos_research.KronosBackend', side_effect=AssertionError('must not load')):
                result = run_benchmark(root/'data.json', root/'out')
            self.assertEqual(result['status'], 'insufficient_contiguous_bars')

    def test_failure_retains_plan_and_partial_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); write_json(root/'data.json', dataset())
            fake = FakeModel()
            fake.forecast = lambda *args: [float('nan')]
            with self.assertRaises(ValueError):
                run_benchmark(root/'data.json', root/'out', context=16, horizon=1,
                              backend_factory=lambda: fake)
            self.assertTrue((root/'out'/'FAILED.json').exists())
            self.assertTrue((root/'out'/'plan.json').exists())
            self.assertTrue((root/'out'/'partial-predictions.json').exists())

    def test_bounds_do_not_create_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); write_json(root/'data.json', dataset())
            with self.assertRaises(ValueError):
                run_benchmark(root/'data.json', root/'out', paths=16, max_windows=256, horizon=30)
            self.assertFalse((root/'out').exists())

    def test_input_mutation_retains_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); path = root/'data.json'; write_json(path, dataset())
            fake = FakeModel()
            def mutate(context, timestamps, seed):
                path.write_text('{}', encoding='utf-8')
                return [20000.]*len(timestamps)
            fake.forecast = mutate
            with self.assertRaisesRegex(ValueError, 'changed'):
                run_benchmark(path, root/'out', context=16, max_windows=1, backend_factory=lambda: fake)
            self.assertTrue((root/'out'/'FAILED.json').exists())

    def test_unknown_asset_revision_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder); write_json(path/'assets.json', {'code_revision':'main'})
            with self.assertRaises(ValueError): verify_assets(path)

    def test_asset_file_mutation_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inventory = {}
            for relative, url in FILES.items():
                path = root/relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'fixture, never imported')
                inventory[relative] = {'url': url, 'sha256': sha256_file(path)}
            write_json(root/'assets.json', {'code_revision': CODE_REVISION,
                'model_revision': MODEL_REVISION, 'tokenizer_revision': TOKENIZER_REVISION,
                'files': inventory})
            verify_assets(root)
            (root/'vendor/model/kronos.py').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'digest'):
                verify_assets(root)


if __name__ == '__main__':
    unittest.main()
