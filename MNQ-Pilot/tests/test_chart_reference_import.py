from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilot.chart_context import context_document
from pilot.chart_reference_import import import_vwap_csv


class ChartReferenceImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / 'reports' / 'chart-context'
        self.source = self.root / 'export.csv'
        self.capture = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.event = self.capture - timedelta(minutes=2)
        self.args = dict(contract_id='MNQZ2026', source_symbol='CME_MINI:MNQZ2026',
                         settings_id='session-vwap-1', settings='source=hlc3; bands=standard_deviation_1',
                         anchor='exchange_session',
                         interval_seconds=60, captured_at=self.capture.isoformat(),
                         timestamp_column='Chart time', value_column='VWAP',
                         upper_column='Upper 1', lower_column='Lower 1', folder=self.folder)
        self.write('Chart time,VWAP,Upper 1,Lower 1\n'
                   f'{self.event.isoformat()},31205.5,31212.25,31198.75\n'
                   f'{(self.event + timedelta(minutes=1)).isoformat()},31206.25,31213,31199.5\n')

    def write(self, raw):
        self.source.write_text(raw, encoding='utf-8')

    def test_archive_and_receipt_availability(self):
        original = self.source.read_bytes()
        before = datetime.now(timezone.utc)
        snapshot = import_vwap_csv(self.source, **self.args)
        after = datetime.now(timezone.utc)
        self.assertEqual((snapshot / 'source.csv').read_bytes(), original)
        manifest = json.loads((snapshot / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['files_sha256']['source.csv'], hashlib.sha256(original).hexdigest())
        manifest_hash = manifest.pop('sha256')
        from pilot.chart_context import canonical
        self.assertEqual(manifest_hash, hashlib.sha256(canonical(manifest).encode()).hexdigest())
        reference = json.loads((snapshot / 'reference.json').read_text(encoding='utf-8'))
        self.assertEqual(reference['settings'], self.args['settings'])
        self.assertEqual(manifest['files_sha256']['reference.json'],
                         hashlib.sha256((snapshot / 'reference.json').read_bytes()).hexdigest())
        self.assertEqual((self.folder / 'tradingview-vwap.json').read_bytes(),
                         (snapshot / 'reference.json').read_bytes())
        for row in reference['values']:
            self.assertGreaterEqual(datetime.fromisoformat(row['available_at']), before)
            self.assertLessEqual(datetime.fromisoformat(row['available_at']), after)
            self.assertGreater(datetime.fromisoformat(row['available_at']), datetime.fromisoformat(row['timestamp']))
        observed = context_document(self.folder, 'MNQZ2026', after)
        self.assertEqual(observed['tradingview_vwap']['status'], 'available')
        self.assertFalse(observed['tradingview_vwap']['provider_verified'])
        self.assertFalse(observed['tradingview_vwap']['execution_authorized'])
        self.assertFalse(observed['tradingview_vwap']['recent_reference'])
        self.assertEqual(context_document(self.folder, 'wrong-contract', after)['tradingview_vwap']['status'], 'unavailable')

    def test_previous_reference_survives_replacement(self):
        first = import_vwap_csv(self.source, **self.args)
        old = (self.folder / 'tradingview-vwap.json').read_bytes()
        self.write('Chart time,VWAP,Upper 1,Lower 1\n'
                   f'{self.event.isoformat()},31207,31214,31200\n')
        second = import_vwap_csv(self.source, **self.args)
        self.assertNotEqual(first, second)
        self.assertEqual((second / 'prior-reference.json').read_bytes(), old)
        self.assertEqual((first / 'reference.json').read_bytes(), old)
        self.assertNotEqual((self.folder / 'tradingview-vwap.json').read_bytes(), old)

    def test_failed_atomic_replace_keeps_prior_reference_and_archives_attempt(self):
        import_vwap_csv(self.source, **self.args)
        old = (self.folder / 'tradingview-vwap.json').read_bytes()
        self.write('Chart time,VWAP,Upper 1,Lower 1\n'
                   f'{self.event.isoformat()},31207,31214,31200\n')
        with patch('pilot.chart_reference_import.os.replace', side_effect=OSError('injected replace fault')):
            with self.assertRaises(OSError):
                import_vwap_csv(self.source, **self.args)
        self.assertEqual((self.folder / 'tradingview-vwap.json').read_bytes(), old)
        snapshots = list((self.folder / 'imports').iterdir())
        self.assertEqual(len(snapshots), 2)
        self.assertTrue(all((folder / 'manifest.json').exists() for folder in snapshots))
        self.assertFalse((self.folder / '.import.lock').exists())

    def test_bad_rows_and_mapping_never_replace_current(self):
        import_vwap_csv(self.source, **self.args)
        old = (self.folder / 'tradingview-vwap.json').read_bytes()
        bad = [
            'Chart time,VWAP,Upper 1,Lower 1\n2026-10-08T01:00:00,1,2,1\n',
            f'Chart time,VWAP,Upper 1,Lower 1\n{self.event.isoformat()},NaN,2,1\n',
            f'Chart time,VWAP,Upper 1,Lower 1\n{self.event.isoformat()},1,2,1\n{self.event.isoformat()},1,2,1\n',
            f'Chart time,VWAP,VWAP,Lower 1\n{self.event.isoformat()},1,2,1\n',
            f'Chart time,VWAP,Upper 1,Lower 1\n{self.event.isoformat()},1,2\n',
            f'Chart time,VWAP,Upper 1,Lower 1\n{self.event.isoformat()},31205.5,31204,31199\n',
        ]
        for raw in bad:
            with self.subTest(raw=raw[:70]):
                self.write(raw)
                with self.assertRaises(ValueError):
                    import_vwap_csv(self.source, **self.args)
                self.assertEqual((self.folder / 'tradingview-vwap.json').read_bytes(), old)
        self.write('Chart time,VWAP,Upper 1,Lower 1\n'
                   f'{self.event.isoformat()},31205.5,31212.25,31198.75\n')
        for change in ({'value_column': 'Missing'}, {'contract_id': ''}, {'settings': ''},
                       {'captured_at': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()},
                       {'captured_at': (self.event - timedelta(seconds=1)).isoformat()}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                import_vwap_csv(self.source, **(self.args | change))
        self.assertEqual((self.folder / 'tradingview-vwap.json').read_bytes(), old)

    def test_link_traversal_and_size_rejected(self):
        with self.assertRaises(ValueError):
            import_vwap_csv(self.root / '..' / 'export.csv', **self.args)
        linked = self.root / 'link.csv'
        try:
            linked.symlink_to(self.source)
        except (OSError, NotImplementedError):
            pass
        else:
            with self.assertRaises(ValueError):
                import_vwap_csv(linked, **self.args)
        self.source.write_bytes(b'x' * (8 * 1024 * 1024 + 1))
        with self.assertRaises(ValueError):
            import_vwap_csv(self.source, **self.args)
        self.assertFalse((self.folder / 'tradingview-vwap.json').exists())


if __name__ == '__main__':
    unittest.main()
