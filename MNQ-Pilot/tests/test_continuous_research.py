import json
from pathlib import Path
import tempfile
import unittest

from pilot.receipt_stream import ChunkWriter, receipt_sha256
from pilot.confluence_pipeline import audit_sources, _revalidate
from pilot.confluence_dataset import build_dataset
from pilot.learned_data import from_capture
from test_confluence_pipeline import capture, campaign


class ContinuousResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=capture(self.root/'sources',rows=190)
        raw=(self.path/'receipts.jsonl').read_bytes()
        raw=raw.replace(b'MNQZ26',b'CON.F.US.MNQ.Z26')
        contract=json.loads((self.path/'contract.json').read_text())
        contract['id']='CON.F.US.MNQ.Z26'
        (self.path/'contract.json').write_text(json.dumps(contract))
        # Synthetic fixture only: preserve identical logical bytes in small chunks.
        (self.path/'receipts.jsonl').unlink()
        with ChunkWriter(self.path,target=4096,min_free=0) as writer:
            for row in raw.splitlines(keepends=True): writer.write_batch([row])
        plan=json.loads((self.path/'plan.json').read_text())
        plan.update(continuous=True,seconds=86400,max_events=20_000_000)
        (self.path/'plan.json').write_text(json.dumps(plan))
        final=json.loads((self.path/'FINAL.json').read_text())
        final.update(continuous=True,receipts_sealed=True,receipts_sha256=writer.digest.hexdigest())
        (self.path/'FINAL.json').write_text(json.dumps(final))

    def test_rotated_capture_audit_revalidation_and_dataset_export(self):
        audit=audit_sources([self.path])
        self.assertEqual(audit['source_counts']['accepted'],1,audit)
        _revalidate(audit)
        result=build_dataset([self.path/'receipts.jsonl'],self.root/'examples.jsonl')
        self.assertTrue((self.root/'examples.jsonl').exists())
        self.assertEqual(audit['sources'][0]['files']['receipts.jsonl'],receipt_sha256(self.path))

    def test_rotated_candle_export_keeps_provenance(self):
        data=from_capture(self.path,self.root/'candles.json')
        self.assertEqual(data['contract_id'],'CON.F.US.MNQ.Z26')
        self.assertEqual(data['source']['receipt_sha256'],receipt_sha256(self.path))
        self.assertTrue(data['source']['initial_and_terminal_partial_bars_excluded'])
        self.assertFalse(data['source']['full_session_coverage'])
        self.assertEqual(len(data['bars']),2)

    def test_rotated_campaign_reaches_research_without_inventing_sessions(self):
        result=campaign([self.path],self.root)
        self.assertEqual(result['status'],'insufficient_data',result)
        self.assertEqual(result['eligible_sessions'],1)

    def test_revalidation_rejects_modified_closed_chunk(self):
        audit=audit_sources([self.path])
        part=next(self.path.glob('receipts-*.jsonl'))
        raw=part.read_bytes();part.write_bytes(raw.replace(b'1000',b'1001',1))
        with self.assertRaises(ValueError):_revalidate(audit)

