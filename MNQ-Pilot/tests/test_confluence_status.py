import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilot.confluence_shadow import observe, run_shadow
from pilot.confluence_status import shadow_status
import test_confluence_shadow as fixtures


class ShadowEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture = fixtures.ShadowGateTests(); fixture.setUp()
        self.artifact, self.document = fixture.artifact, fixture.document

    def write_run(self):
        run = self.root/'confluence-shadow'/'shadow-20261008T180000Z-12345678'
        run.mkdir(parents=True)
        raw = json.dumps(self.artifact).encode()
        (run/'model.json').write_bytes(raw)
        model_hash = hashlib.sha256(raw).hexdigest()
        row = observe(self.artifact, self.document, fixtures.NOW)
        raw_rows = (json.dumps(row)+'\n').encode()
        (run/'observations.jsonl').write_bytes(raw_rows)
        (run/'plan.json').write_text(json.dumps({'model_file_sha256': model_hash, 'execution_authorized': False}))
        (run/'FINAL.json').write_text(json.dumps({'model_file_sha256': model_hash,
            'execution_authorized': False, 'observations': 1, 'reason': 'duration_limit',
            'observations_sha256': hashlib.sha256(raw_rows).hexdigest()}))
        return run

    def test_verified_archived_shadow_has_no_execution_authority(self):
        self.write_run()
        doc = shadow_status(self.root)
        self.assertEqual(doc['status'], 'archived')
        self.assertEqual(doc['observations'], 1)
        self.assertEqual(doc['last_observation']['status'], 'shadow_research_score')
        self.assertFalse(doc['execution_authorized'])

    def test_modified_model_or_receipts_cannot_be_presented_as_verified(self):
        run = self.write_run()
        path = run/'observations.jsonl'
        path.write_bytes(path.read_bytes()+b'{}\n')
        self.assertEqual(shadow_status(self.root)['status'], 'invalid')
        (run/'model.json').write_text('{}')
        self.assertEqual(shadow_status(self.root)['status'], 'invalid')

    def test_shadow_runner_freezes_same_model_bytes_and_seals_observations(self):
        path = self.root/'input-model.json'
        raw = json.dumps(self.artifact).encode(); path.write_bytes(raw)
        with patch('pilot.confluence_shadow.WorkspaceRepository') as repo, \
             patch('pilot.confluence_shadow.time.monotonic', side_effect=[0, 0, 2]), \
             patch('pilot.confluence_shadow.time.sleep'):
            repo.return_value.document.return_value = self.document
            output = run_shadow(self.root, path, seconds=1)
        self.assertEqual((output/'model.json').read_bytes(), raw)
        doc = shadow_status(self.root/'reports')
        self.assertEqual(doc['status'], 'archived')
        self.assertEqual(doc['observations'], 1)
        self.assertFalse(doc['execution_authorized'])

    def test_empty_is_unavailable_not_zero_observations_or_ready(self):
        doc = shadow_status(self.root)
        self.assertEqual(doc['status'], 'unavailable')
        self.assertIsNone(doc['observations'])

    def test_nonfinal_old_snapshot_is_stale(self):
        from datetime import timedelta
        run = self.write_run()
        (run/'FINAL.json').unlink()
        row = observe(self.artifact, self.document, fixtures.NOW)
        (run/'status.json').write_text(json.dumps({**row, 'observations': 1}))
        doc = shadow_status(self.root, fixtures.NOW+timedelta(minutes=2))
        self.assertEqual(doc['status'], 'stale')

    def test_no_market_receipts_still_exposes_verified_workflow_status(self):
        from pilot.orderflow_service import WorkspaceRepository
        doc = WorkspaceRepository(self.root).document(now=fixtures.NOW)
        self.assertEqual(doc['pipeline']['status'], 'unavailable')
        self.assertEqual(doc['shadow']['status'], 'unavailable')
        self.assertFalse(doc['shadow']['execution_authorized'])
