"""Causal artifact binding and the boundary between simulation and activation."""
from datetime import timedelta
import copy
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.combined_policy import METHOD, VARIANTS, decide
from pilot.combined_replay import load_decisions, replay, evaluation_code_hashes
from pilot.combined_practice_setup import validate_shadow_result, validate_activation
from pilot.learned_data import write_json, sha256_file
from pilot.practice_policy import PracticeFault
from test_combined_practice import NOW, POLICY


class FrozenReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.run = self.root/'reports/combined-shadow/combined-20261013T020000Z-12345678'
        self.capture = self.root/'reports/orderflow/orderflow-20261013T015000Z-12345678'
        self.cycle = self.run/('a'*32)
        self.team = self.root/'reports/research-team/team-20261013T020000Z-12345678'
        for folder in (self.cycle, self.capture, self.team): folder.mkdir(parents=True)
        import pilot.combined_shadow as module
        self.code = {p.name: sha256_file(p) for p in Path(module.__file__).parent.glob('*.py')}
        write_json(self.run/'plan.json', {'method':METHOD, 'orders_enabled':False, 'code':self.code})
        source = {'run_id':self.capture.name, 'contract_id':POLICY.contract_id,
                  'connection_id':'one', 'complete_read':True, 'prefix_bytes':100, 'receipt_sha256':'f'*64}
        self.packet = {'contract_id':POLICY.contract_id, 'combined_id':self.cycle.name,
            'expires_at':(NOW+timedelta(seconds=180)).isoformat(),
            'source_hashes':{str(self.run/'plan.json'):sha256_file(self.run/'plan.json')},
            'market':{'source':source, 'as_of':NOW.isoformat(), 'coverage':{'contiguous':True},
                'depth_status':'ready', 'features':{
                    'observed_atr_14':{'status':'ready','value':4.},
                    'delta_ratio_60s':{'status':'ready','value':.3},
                    'observed_n_level_imbalance':{'status':'ready','value':.3}}}}
        self.forecast = {'status':'completed', 'contract_id':POLICY.contract_id, 'source':source,
            'input_as_of':NOW.isoformat(), 'available_at':NOW.isoformat(),
            'target_close_at':(NOW+timedelta(minutes=5)).isoformat(),
            'last_close':100., 'paths':[[104.]*5]*4}
        self.manager = {'stance':'bullish'}
        write_json(self.cycle/'forecast.json',self.forecast)
        self.packet['source_hashes'][str(self.cycle/'forecast.json')] = sha256_file(self.cycle/'forecast.json')
        write_json(self.team/'packet.json',self.packet)
        write_json(self.team/'status.json',{'status':'completed','proposal':self.manager})
        self.doc = {'method':METHOD, 'orders_enabled':False, 'run_id':self.run.name,
            'cycle_id':self.cycle.name, 'team_run':self.team.name, 'at':NOW.isoformat(),
            'contract_id':POLICY.contract_id, 'source':source,
            'packet_sha256':sha256_file(self.team/'packet.json'),
            'team_status_sha256':sha256_file(self.team/'status.json'),
            'decisions':[decide(self.packet,self.forecast,self.manager,NOW,v) for v in VARIANTS]}
        write_json(self.cycle/'decisions.json',self.doc)

    def test_forward_decisions_reproduce_without_model_reinference(self):
        docs,digest = load_decisions(self.root,self.run,self.capture)
        self.assertEqual(docs[0][0],self.doc)
        self.assertEqual(digest,sha256_file(self.run/'plan.json'))

    def test_modified_model_output_or_packet_rejected(self):
        for path in (self.cycle/'forecast.json',self.team/'packet.json',self.team/'status.json'):
            original = path.read_bytes()
            with self.subTest(path=path.name):
                path.write_text('{}')
                with self.assertRaises(ValueError):load_decisions(self.root,self.run,self.capture)
            path.write_bytes(original)

    def test_recorded_candidate_cannot_be_edited_after_inference(self):
        changed=copy.deepcopy(self.doc);changed['decisions'][-1]['side']=-1
        (self.cycle/'decisions.json').write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError,'reproduced'):
            load_decisions(self.root,self.run,self.capture)

    def test_other_capture_or_path_traversal_not_accepted(self):
        other=self.capture.with_name('orderflow-20261013T015000Z-87654321');other.mkdir()
        with self.assertRaisesRegex(ValueError,'No frozen'):
            load_decisions(self.root,self.run,other)
        with self.assertRaisesRegex(ValueError,'outside'):
            replay(self.root,self.root/'outside',self.capture)
        self.assertFalse((self.root/'outside').exists())

    def test_changed_code_plan_fails_before_replay(self):
        (self.run/'plan.json').write_text(json.dumps({'method':METHOD,'orders_enabled':False,'code':{'combined_policy.py':'0'*64}}))
        with self.assertRaises(ValueError):load_decisions(self.root,self.run,self.capture)

    def test_only_evaluator_code_can_differ_from_frozen_forward_plan(self):
        plan_path = self.run/'plan.json'
        plan = json.loads(plan_path.read_text())
        for name in evaluation_code_hashes():
            plan['code'][name] = '0'*64
        plan_path.write_text(json.dumps(plan))
        self.packet['source_hashes'][str(plan_path)] = sha256_file(plan_path)
        (self.team/'packet.json').write_text(json.dumps(self.packet))
        self.doc['packet_sha256'] = sha256_file(self.team/'packet.json')
        (self.cycle/'decisions.json').write_text(json.dumps(self.doc))
        self.assertEqual(len(load_decisions(self.root,self.run,self.capture)[0]), 1)
        plan['code']['combined_policy.py'] = '0'*64
        plan_path.write_text(json.dumps(plan))
        with self.assertRaises(ValueError):
            load_decisions(self.root,self.run,self.capture)

    def test_activation_rejects_changed_evaluator_even_with_rebound_result(self):
        report = self.native_report()
        plan_path = report.parent/'plan.json'
        plan = json.loads(plan_path.read_text())
        plan['evaluation_code_sha256']['combined_native.py'] = '0'*64
        plan_path.write_text(json.dumps(plan))
        result = json.loads(report.read_text())
        result['replay_plan_sha256'] = sha256_file(plan_path)
        report.write_text(json.dumps(result))
        with self.assertRaises(PracticeFault):
            validate_shadow_result(self.root,report)

    def native_report(self, **changes):
        receipt=self.capture/'receipts.jsonl';receipt.write_text('retained raw evidence\n')
        if not (self.capture/'FINAL.json').exists():
            write_json(self.capture/'FINAL.json',{'broker_orders_enabled':False,'receipts_sha256':sha256_file(receipt)})
        folder=self.run/'replay-test';folder.mkdir()
        write_json(folder/'plan.json',{'method':METHOD,'orders_enabled':False,
            'evaluation_code_sha256':evaluation_code_hashes(),
            'evaluation':'forward_decisions_later_native_quote_replay',
            'decision_hashes':{str(self.cycle/'decisions.json'):sha256_file(self.cycle/'decisions.json')},
            'retained_decisions':self.doc['decisions'],
            'combined_plan_sha256':sha256_file(self.run/'plan.json'),
            'final_sha256':sha256_file(self.capture/'FINAL.json'),'receipt_sha256':sha256_file(receipt)})
        row={'variant':'kronos_flow_qwen','engine':'NautilusTrader','version':'1.231.0',
             'censored':False,'open_orders':0,'open_positions':0,'unconsumed_decisions':0,
             'fills':[{'test':'entry'},{'test':'exit'}],'net_usd':-12.2,**changes}
        write_json(folder/'result.json',{'method':METHOD,'status':'completed','orders_enabled':False,
            'replay_plan_sha256':sha256_file(folder/'plan.json'),
            'practice_activation_allowed':False,'results':[row]})
        return folder/'result.json'

    def test_engineering_acceptance_does_not_require_profit_or_arm_orders(self):
        report=self.native_report()
        review=validate_shadow_result(self.root,report)
        self.assertEqual(review['net_usd'],-12.2)
        self.assertIn('not_strategy_profitability',review['scope'])
        validate_activation(self.root,{'combined_shadow_review':review,'policy':{'contract_id':POLICY.contract_id}})
        report.write_text('{}')
        with self.assertRaises(PracticeFault):
            validate_activation(self.root,{'combined_shadow_review':review},full=False)

    def test_incomplete_native_lifecycle_cannot_authorize(self):
        for changes in ({'fills':[]},{'censored':True},{'open_orders':1},
                        {'open_positions':1},{'unconsumed_decisions':1},{'engine':'mock'}):
            with self.subTest(changes=changes):
                report=self.native_report(**changes)
                with self.assertRaises(PracticeFault):validate_shadow_result(self.root,report)
                # Each case keeps its evidence rather than reusing an output name.
                report.parent.rename(report.parent.with_name('retained-'+str(len(list(self.run.glob('retained-*'))))))

    def test_new_decisions_after_replay_require_new_replay(self):
        report=self.native_report()
        updated=copy.deepcopy(self.doc);updated['diagnostic']='retained later change'
        (self.cycle/'decisions.json').write_text(json.dumps(updated))
        with self.assertRaisesRegex(PracticeFault,'current frozen decision set'):
            validate_shadow_result(self.root,report)

    def test_wrong_contract_cannot_arm_practice(self):
        report=self.native_report()
        with self.assertRaisesRegex(PracticeFault,'contract differs'):
            validate_shadow_result(self.root,report,contract_id='CON.F.US.MNQ.H27')

    def test_result_cannot_be_paired_with_different_plan(self):
        report=self.native_report()
        plan_path=report.parent/'plan.json'
        plan=json.loads(plan_path.read_text());plan['quote_count']=999
        plan_path.write_text(json.dumps(plan))
        with self.assertRaisesRegex(PracticeFault,'frozen native forward replay plan'):
            validate_shadow_result(self.root,report)

    def test_omitted_source_code_is_not_a_valid_frozen_plan(self):
        plan={'method':METHOD,'orders_enabled':False,'code':{}}
        (self.run/'plan.json').write_text(json.dumps(plan))
        with self.assertRaisesRegex(ValueError,'complete frozen plan'):
            load_decisions(self.root,self.run,self.capture)

    def test_real_shared_receipt_reader_reaches_all_native_variants(self):
        rows=[]
        for delta in (-1,1,2):
            at=(NOW+timedelta(seconds=delta)).isoformat()
            rows.append({'kind':'quote','contract_id':POLICY.contract_id,'connection_id':'one',
                'bid':100.,'ask':100.25,'timestamp':at,'received_at':at,'processed_at':at,
                **{k:at for k in ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at')}})
        lines=[(json.dumps(r)+'\n').encode() for r in rows]
        receipt=self.capture/'receipts.jsonl';receipt.write_bytes(b''.join(lines))
        write_json(self.capture/'FINAL.json',{'broker_orders_enabled':False,'receipts_sha256':sha256_file(receipt)})
        source=self.doc['source']
        source.update(prefix_bytes=len(lines[0]),receipt_sha256=hashlib.sha256(lines[0]).hexdigest())
        self.packet['market']['source']=source;self.forecast['source']=source
        (self.cycle/'forecast.json').write_text(json.dumps(self.forecast))
        self.packet['source_hashes'][str(self.cycle/'forecast.json')]=sha256_file(self.cycle/'forecast.json')
        (self.team/'packet.json').write_text(json.dumps(self.packet))
        self.doc['packet_sha256']=sha256_file(self.team/'packet.json')
        self.doc['decisions']=[decide(self.packet,self.forecast,self.manager,NOW,v) for v in VARIANTS]
        (self.cycle/'decisions.json').write_text(json.dumps(self.doc))
        calls=[]
        def backend(contract,quotes,decisions,variant):
            calls.append((contract,quotes,decisions,variant))
            return {'variant':variant,'status':'synthetic_backend_fixture_only'}
        out=replay(self.root,self.run,self.capture,backend=backend)
        self.assertEqual(len(calls),3)
        self.assertEqual([v[3] for v in calls],list(VARIANTS))
        self.assertEqual(len(calls[0][1]),2)
        self.assertGreater(calls[0][1][0]['available_at'],NOW.isoformat())
        result=json.loads((out/'result.json').read_text())
        self.assertEqual(result['replay_plan_sha256'],sha256_file(out/'plan.json'))
        self.assertFalse(result['practice_activation_allowed'])


if __name__=='__main__':unittest.main()
