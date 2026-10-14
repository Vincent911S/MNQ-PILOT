import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

from pilot.combined_continuation import empty_continuation
from pilot.combined_policy import METHOD, VARIANTS, risk_limits
from pilot.learned_data import write_json, sha256_file

NOW = datetime(2026,10,13,19,30,tzinfo=timezone.utc)
NAME = 'combined-20261013T191557Z-908457d5'


class EmptyContinuationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.run=self.root/'reports/combined-shadow'/NAME
        self.run.mkdir(parents=True)
        self.plan={'method':METHOD,'orders_enabled':False,'risk_limits':risk_limits()}
        write_json(self.run/'plan.json',self.plan)
        self.decision=self.run/('a'*32)/'decisions.json'; self.decision.parent.mkdir()
        write_json(self.decision,{'run_id':NAME,'orders_enabled':False,'contract_id':'CON.F.US.MNQ.Z26',
            'decisions':[{'decision_at':(NOW-timedelta(minutes=12)).isoformat()}]})
        self.final={'method':METHOD,'run_id':NAME,'status':'stopped','reason':'OBSERVER_STOPPED',
            'orders_enabled':False,'practice_activation_allowed':False,'at':NOW.isoformat(),
            'decision_hashes':{str(self.decision):sha256_file(self.decision)},
            'results':[{'variant':v,'attempts':0,'losses':0,'net_usd':0,'open_orders':0,
                'open_positions':0,'open_quantity':0,'censored':False,'fills':[],'orders':[]} for v in VARIANTS]}
        self.path=self.run/'live-final-test.json'; write_json(self.path,self.final)

    def test_empty_restart_keeps_earliest_clock_and_evidence(self):
        result=empty_continuation(self.root,NAME,NOW)
        self.assertEqual(result['risk_window_start'],(NOW-timedelta(minutes=12)).isoformat())
        self.assertEqual(len(result['source_hashes']),3)
        self.assertFalse(result['orders_enabled'])

    def test_traded_uncertain_and_mismatched_limits_reject(self):
        for key,value in [('attempts',1),('censored',True),('open_positions',1),('net_usd',-1),('fills',[{}])]:
            original=self.final['results'][0][key]
            self.final['results'][0][key]=value; self.path.write_text(json.dumps(self.final))
            with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW)
            self.final['results'][0][key]=original
        self.path.write_text(json.dumps(self.final))
        self.plan['risk_limits']['max_entries']=99
        (self.run/'plan.json').write_text(json.dumps(self.plan))
        with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW)

    def test_mutation_path_and_next_session_reject(self):
        with self.assertRaises(ValueError): empty_continuation(self.root,'../'+NAME,NOW)
        with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW+timedelta(days=1))
        self.decision.write_text(self.decision.read_text()+' ')
        with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW)

    def test_source_stale_recovery_requires_explicit_opt_in_and_empty_accounts(self):
        self.final['reason']='SOURCE_STALE'; self.path.write_text(json.dumps(self.final))
        with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW)
        result=empty_continuation(self.root,NAME,NOW,allow_source_stale=True)
        self.assertEqual(result['risk_window_start'],(NOW-timedelta(minutes=12)).isoformat())
        self.assertEqual(result['previous_stop_reason'],'SOURCE_STALE')
        for key,value in [('attempts',1),('censored',True),('open_orders',1),('orders',[{}])]:
            original=self.final['results'][0][key]
            self.final['results'][0][key]=value; self.path.write_text(json.dumps(self.final))
            with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW,allow_source_stale=True)
            self.final['results'][0][key]=original
        self.final['reason']='QUOTE_SIDE_TIMING_INVALID'; self.path.write_text(json.dumps(self.final))
        with self.assertRaises(ValueError): empty_continuation(self.root,NAME,NOW,allow_source_stale=True)
