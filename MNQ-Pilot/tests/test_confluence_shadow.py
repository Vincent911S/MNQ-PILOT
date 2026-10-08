from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import unittest

from pilot.confluence_model import train_mlp
from pilot.confluence_shadow import observe
from pilot.orderflow_workspace import VERSION


NOW = datetime(2026, 10, 8, 16, tzinfo=timezone.utc)


class ShadowGateTests(unittest.TestCase):
    def setUp(self):
        model = train_mlp([{'x': -1.}, {'x': 1.}], [-1., 1.], ['x'], seed=10, epochs=2)
        self.artifact = {'schema_version': 1, 'artifact_kind': 'confluence_shadow_model',
                         'status': 'research_shadow_only', 'promotion_eligible': False,
                         'feature_names': ['x'], 'threshold': .6, 'model': model}
        self.artifact['artifact_sha256'] = hashlib.sha256(json.dumps(self.artifact, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        self.document = {'version': VERSION, 'status': 'live', 'as_of': NOW.isoformat(),
                         'source': {'contract_id': 'MNQ-test', 'connection_id': 'test',
                                    'last_at': NOW.isoformat(), 'complete_read': True},
                         'coverage': {'contiguous': True}, 'features': {'x': {'status': 'ready', 'value': 1.}}}

    def test_frozen_valid_model_produces_no_execution_authority(self):
        result = observe(self.artifact, self.document, NOW)
        self.assertEqual(result['status'], 'shadow_research_score')
        self.assertFalse(result['execution_authorized'])
        self.assertFalse(result['promotion_eligible'])
        self.assertNotIn('quantity', result)
        self.assertEqual(result['practice_gate']['status'], 'not_authorized')

    def test_stale_future_archived_and_missing_required_data_block(self):
        for key, value in (('status', 'archived'), ('status', 'stale'), ('version', 'other'),
                           ('features', {'x': {'status': 'unavailable', 'value': 1.}}),
                           ('features', {'x': {'status': 'ready', 'value': float('nan')}}),
                           ('coverage', {'contiguous': False})):
            with self.subTest(key=key, value=value):
                doc = deepcopy(self.document); doc[key] = value
                self.assertEqual(observe(self.artifact, doc, NOW)['status'], 'blocked')
        for offset in (-1, 3):
            self.assertEqual(observe(self.artifact, self.document, NOW+timedelta(seconds=offset))['status'], 'blocked')

    def test_model_or_artifact_tampering_rejected(self):
        broken = deepcopy(self.artifact); broken['threshold'] = .9
        with self.assertRaises(ValueError): observe(broken, self.document, NOW)
        broken = deepcopy(self.artifact); broken['model']['feature_names'] = ['other']
        with self.assertRaises(ValueError): observe(broken, self.document, NOW)


if __name__ == '__main__': unittest.main()
