from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pilot.chart_context import canonical, tradingview_vwap, gamma_context, context_document


NOW = datetime(2026, 10, 8, 15, tzinfo=timezone.utc)


class ChartContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, value, name='tradingview-vwap.json'):
        value = dict(value)
        value['sha256'] = hashlib.sha256(canonical(value).encode()).hexdigest()
        path = self.root/name
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    def reference(self):
        return {'schema_version': 1, 'kind': 'vwap_reference', 'source': 'tradingview',
                'source_symbol': 'CME_MINI:MNQZ2026', 'contract_id': 'MNQ-test',
                'settings_id': 'session-v1', 'capture_method': 'user_export', 'anchor': 'exchange_session',
                'interval_seconds': 60, 'values': [
                    {'timestamp': (NOW-timedelta(minutes=1)).isoformat(), 'available_at': NOW.isoformat(),
                     'value': 100., 'upper': 101., 'lower': 99.},
                    {'timestamp': NOW.isoformat(), 'available_at': (NOW+timedelta(minutes=1)).isoformat(),
                     'value': 105., 'upper': 106., 'lower': 104.}]}

    def test_actual_reference_retained_without_future_values_or_live_certification(self):
        value = tradingview_vwap(self.write(self.reference()), 'MNQ-test', NOW)
        self.assertEqual([r['value'] for r in value['values']], [100.])
        self.assertFalse(value['provider_verified'])
        self.assertFalse(value['execution_authorized'])

    def test_recent_availability_does_not_make_old_chart_value_fresh(self):
        old = self.reference()
        old['values'] = [{'timestamp': (NOW-timedelta(hours=1)).isoformat(),
                          'available_at': NOW.isoformat(), 'value': 100.}]
        self.assertFalse(tradingview_vwap(self.write(old), 'MNQ-test', NOW)['recent_reference'])

    def test_contract_integrity_anchor_and_band_checks(self):
        path = self.write(self.reference())
        with self.assertRaises(ValueError): tradingview_vwap(path, 'other', NOW)
        original = json.loads(path.read_text()); original['values'][0]['value'] = 102
        path.write_text(json.dumps(original))
        with self.assertRaises(ValueError): tradingview_vwap(path, 'MNQ-test', NOW)
        for mutation in ({'anchor': ''}, {'values': [{'timestamp': NOW.isoformat(), 'available_at': NOW.isoformat(), 'value': 100., 'lower': 101.}]}):
            with self.assertRaises(ValueError):
                tradingview_vwap(self.write(self.reference() | mutation), 'MNQ-test', NOW)

    def test_missing_study_does_not_fabricate_vwap_or_gamma(self):
        doc = context_document(self.root, 'MNQ-test', NOW)
        self.assertEqual(doc['tradingview_vwap']['values'], [])
        self.assertEqual(doc['gamma']['status'], 'unavailable')

    def test_malformed_local_reference_is_unavailable_without_breaking_chart(self):
        path = self.root/'tradingview-vwap.json'
        for raw in ('[]', 'null', '42'):
            path.write_text(raw)
            self.assertEqual(context_document(self.root, 'MNQ-test', NOW)['tradingview_vwap']['status'], 'unavailable')
        self.write(self.reference() | {'values': [None]})
        self.assertEqual(context_document(self.root, 'MNQ-test', NOW)['tradingview_vwap']['status'], 'unavailable')

    def test_gamma_requires_time_mapping_units_and_positioning_assumption(self):
        value = {'schema_version': 1, 'kind': 'gamma_context', 'source': 'test_options_provider',
                 'source_symbol': 'NQ-options', 'contract_id': 'MNQ-test', 'settings_id': 'gex-v1',
                 'timestamp': NOW.isoformat(), 'available_at': NOW.isoformat(),
                 'expires_at': (NOW+timedelta(minutes=5)).isoformat(), 'units': 'USD_delta_per_1pct',
                 'positioning_assumption': 'hypothetical dealer sign convention',
                 'underlying_mapping': 'same NQ underlying; target MNQ points', 'exposure': -1e6, 'levels': []}
        path = self.write(value, 'gamma-context.json')
        self.assertEqual(gamma_context(path, 'MNQ-test', NOW)['status'], 'modeled_context')
        with self.assertRaises(ValueError): gamma_context(path, 'MNQ-test', NOW+timedelta(minutes=5))
        with self.assertRaises(ValueError):
            gamma_context(self.write(value | {'positioning_assumption': ''}, 'gamma-context.json'), 'MNQ-test', NOW)


if __name__ == '__main__': unittest.main()
