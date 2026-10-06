from copy import deepcopy
from dataclasses import asdict, replace
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from pilot.practice_candidate_client import CandidateClient
from pilot.practice_policy import account_path, entry_plan, VERSION
from pilot.practice_records import RunJournal, write_once, digest, retained_runs, verified_events, review_runs
from pilot.practice_recovery_check import collect
from pilot.practice_trade_resolution import resolve_trade, recorded_entry_payload
from pilot.projectx import ProjectX, ProjectXError
from pilot.projectx_rejection import rejection_diagnostic
from test_practice_candidate import POLICY, NOW, signal, prices, path, order


class ShortTargetTests(unittest.TestCase):
    def test_all_candidate_directions_encode_offsets_and_reject_opposite_target_sign(self):
        policy=replace(POLICY,experiment='three-candidate')
        for spec in policy.specs:
            for side in ((-1,1) if spec.direction=='both' else (-1,)):
                with self.subTest(candidate=spec.identity,side=side):
                    distance=int(16*spec.reward_risk)
                    payload=policy.payload(23000.,16,distance,'pilot-candidate-test',10,candidate_id=spec.identity,side=side)
                    self.assertEqual(payload['takeProfitBracket']['ticks'],side*distance)
                    self.assertEqual(payload['stopLossBracket']['ticks'],-side*16)
                    api=CandidateClient('local','local',policy);api.entry_candidate_id=spec.identity;api.entry_side=side
                    bad=deepcopy(payload);bad['takeProfitBracket']['ticks']*=-1;api.entry_payload=bad
                    with patch.object(ProjectX,'call') as transport,self.assertRaisesRegex(ValueError,'Invalid candidate order'):
                        api.mutate(Mock(),'Order/place',bad)
                    transport.assert_not_called()

    def test_shared_practice_bracket_target_sign_and_long_unchanged(self):
        api=ProjectX('local','local')
        for side in (-1,1):
            with patch.object(api,'call',return_value={}) as call:
                api.bracket(123,POLICY.contract_id,{'side':side,'entry':23000.,'stop':23000.-side*4,'target':23000.+side*8,'quantity':1},'test')
            payload=call.call_args.args[1]
            self.assertEqual(payload['takeProfitBracket']['ticks'],side*32)
            self.assertEqual(payload['stopLossBracket']['ticks'],-side*16)

    def test_rejection_metadata_keeps_fixed_reason_not_provider_prose(self):
        response={'success':False,'errorCode':2,'orderId':55,
                  'errorMessage':'Invalid take profit ticks (28). Ticks should be less than zero when going short.'}
        api=ProjectX('local','local');wire=Mock();wire.__enter__=Mock(return_value=wire);wire.__exit__=Mock(return_value=False)
        wire.read.return_value=json.dumps(response).encode()
        with patch('pilot.projectx.urlopen',return_value=wire),self.assertRaises(ProjectXError) as caught:
            api._request('Order/place',{})
        self.assertEqual(caught.exception.diagnostic['reason'],'SHORT_TARGET_OFFSET_MUST_BE_NEGATIVE')
        self.assertEqual(caught.exception.diagnostic['orderId'],55)
        response.update(errorMessage='private secret',errorCode='private secret',orderId='private secret',token='private secret')
        safe=rejection_diagnostic('Order/place',response)
        self.assertNotIn('private secret',json.dumps(safe))
        self.assertEqual(safe['reason'],'UNCLASSIFIED_PROVIDER_REJECTION')

    def test_failed_mutation_is_recorded_without_retry(self):
        with TemporaryDirectory() as tmp:
            j=RunJournal(tmp,POLICY,'execute',clock=lambda:NOW)
            try:
                api=CandidateClient('local','local',POLICY);api.token='local';api.token_time=time.monotonic();api.before_entry=lambda _:None
                payload=POLICY.payload(23000.,16,40,'pilot-candidate-test',10);api.entry_payload=payload
                failure=ProjectXError('private text',diagnostic=rejection_diagnostic('Order/place',{'errorCode':2,'orderId':55}))
                with patch.object(ProjectX,'_request',side_effect=failure) as transport:
                    with self.assertRaises(ProjectXError):api.mutate(j,'Order/place',payload)
                    with self.assertRaises(ValueError):api.mutate(j,'Order/place',payload)
                    self.assertEqual(transport.call_count,1)
                events=verified_events(j.path)
                self.assertEqual([e['event'] for e in events],['mutation_intent','mutation_failed'])
                self.assertNotIn('private text',json.dumps(events))
                self.assertEqual(events[-1]['data']['diagnostic']['errorCode'],2)
            finally:j.close()


class RejectedResolutionTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.j=RunJournal(self.root,POLICY,'execute',clock=lambda:NOW);self.addCleanup(self.j.close)
        plan={'mode':'execute','version':'practice-candidate-v10','policy':asdict(POLICY),'created_at':NOW.isoformat()}
        write_once(self.j.path/'plan.json',plan);self.j.append('plan',digest=digest(plan))
        entry=entry_plan(POLICY,signal(),prices(),path(),NOW);tag='pilot-candidate-test'
        self.j.append('entry_plan',plan=entry,tag=tag)
        self.j.intent('entry-'+tag,'Order/place',recorded_entry_payload(POLICY,entry,tag,plan['version']))
        self.final={'mode':'execute','status':'review_required','reconciled_flat':False,'entries':0,'losses':0,
                    'trades':[],'start_balance':150000.,'end_balance':150000.,
                    'snapshot_at':(NOW+timedelta(minutes=1)).isoformat(),'trading_day':'2026-10-05'}
        self.j.finish(self.final)
        parent=order(1,1,1,5,0,limit=23000.,tag=tag)
        class API:
            def accounts(inner):return [{'id':123,'name':POLICY.account_name,'simulated':True,'canTrade':True,'balance':150000.}]
            def call(inner,route,payload):
                kind='trades' if route=='Trade/search' else 'positions' if route=='Position/searchOpen' else 'orders'
                return {'success':True,kind:[deepcopy(parent)] if route=='Order/search' else []}
        self.report=collect(API(),POLICY,NOW,{tag},clock=lambda:NOW+timedelta(minutes=2));self.report['run_id']=self.j.path.name
        self.report_path=self.root/'recovery.json'

    def resolve(self):
        self.report_path.write_text(json.dumps(self.report),encoding='utf-8')
        return resolve_trade(self.root,self.j.path.name,self.report_path,rejected_entry=True,clock=lambda:NOW+timedelta(minutes=3))

    def test_legacy_unsigned_rejection_preserved_and_attempt_count_carried(self):
        original={n:(self.j.path/n).read_bytes() for n in ('plan.json','FINAL.json','events.jsonl','receipts.jsonl')}
        raw=self.j.reservation.read_bytes();resolution=self.resolve()
        self.assertEqual(resolution['status'],'rejected_entry_reconciled')
        for name,data in original.items():self.assertEqual((self.j.path/name).read_bytes(),data)
        self.assertEqual((self.j.path/'resolved-reservation.json').read_bytes(),raw)
        records=retained_runs(self.root);p=account_path(records,150000.,NOW+timedelta(minutes=4))
        self.assertEqual((p['net'],p['entries'],p['losses']),(0.,1,0))
        self.assertTrue(any('rejected entries reconciled' in s for s in review_runs(records)['observations']))
        self.assertFalse(self.j.reservation.exists())
        with self.assertRaises(ValueError):self.resolve()

    def test_uncertain_or_filled_or_changed_evidence_keeps_lock(self):
        original=deepcopy(self.report)
        for fault in ('empty','working','filled','different_tag','balance','partial','round','trades'):
            self.report=deepcopy(original)
            if fault=='balance':
                for a in self.report['accounts']:a['balance']+=1
            elif fault=='trades':self.report['reads'][1]['rows']=[{'id':99}]
            else:
                for i in (0,4):
                    rows=self.report['reads'][i]['rows']
                    if fault=='empty':rows.clear()
                    elif fault=='working':rows[0]['status']=1
                    elif fault=='filled':rows[0].update(status=2,fillVolume=10,filledPrice=23000.)
                    elif fault=='different_tag':rows[0]['customTag']='other'
                    elif fault=='partial':rows[0].update(fillVolume=1,filledPrice=23000.)
                    elif fault=='round' and i==4:rows[0]['id']=99
            with self.subTest(fault=fault),self.assertRaises(ValueError):self.resolve()
            self.assertTrue(self.j.reservation.exists());self.assertFalse((self.j.path/'RESOLUTION.json').exists())

    def test_interrupted_archive_release_remains_blocked(self):
        with patch.object(Path,'rename',side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError):self.resolve()
        self.assertTrue(self.j.reservation.exists())
        with self.assertRaises(FileNotFoundError):retained_runs(self.root)

    def test_tampered_proof_fails_validation(self):
        self.resolve();p=self.j.path/'RESOLUTION.json';value=json.loads(p.read_text());value['outcome']['entries']=0
        p.write_text(json.dumps(value))
        with self.assertRaises(ValueError):retained_runs(self.root)


if __name__=='__main__':unittest.main()
