import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime,timezone
from pilot.core_desk import document

class CoreDeskTests(unittest.TestCase):
    def test_empty_unknown_and_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(document(d)['state'],'NO_EVIDENCE')
            with self.assertRaises(ValueError):document(d,'../other')
    def test_modes_and_unresolved_positions_stay_explicit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);run=root/'reports/core-shadow/core-20261026T010000Z-1234abcd';run.mkdir(parents=True)
            (run/'plan.json').write_text(json.dumps({'mode':'offline_recomputed','limits':{'entries':3}}))
            status={'method':'core-momentum-v1','orders_enabled':False,'updated_at':datetime.now(timezone.utc).isoformat(),'account':{'open_positions':1,'censored':True}}
            (run/'status.json').write_text(json.dumps(status))
            result=document(root);self.assertEqual(result['state'],'RUNNING');self.assertEqual(result['mode'],'offline_recomputed')
            (run/'FINAL.json').write_text(json.dumps(status))
            result=document(root);self.assertEqual(result['state'],'STOPPED');self.assertEqual(result['evidence']['account']['open_positions'],1)
            status['orders_enabled']=True;(run/'FINAL.json').write_text(json.dumps(status))
            with self.assertRaises(ValueError):document(root)
