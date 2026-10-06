from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilot.practice_policy import account_path, entry_plan
from pilot.practice_records import RunJournal, write_once, digest, retained_runs, review_runs
from pilot.practice_recovery_check import collect
from pilot.practice_trade_resolution import resolve_trade
from test_practice_candidate import POLICY, NOW, snapshot, signal, prices, path


class TradeResolutionTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.j=RunJournal(self.root,POLICY,'execute',clock=lambda:NOW);self.addCleanup(self.j.close)
        plan={'mode':'execute','policy':asdict(POLICY),'created_at':NOW.isoformat()}
        write_once(self.j.path/'plan.json',plan);self.j.append('plan',digest=digest(plan))
        self.entry=entry_plan(POLICY,signal(),prices(),path(),NOW)
        self.tag='pilot-candidate-test'
        self.j.append('entry_plan',plan=self.entry,tag=self.tag)
        payload=POLICY.payload(23000.,16,40,self.tag,10)
        self.j.intent('entry-'+self.tag,'Order/place',payload)
        self.j.append('mutation_ack',key='entry-'+self.tag,order_id=1)
        self.final={'mode':'execute','status':'review_required','reconciled_flat':False,
            'entries':1,'losses':0,'trades':[],'order_ids':[],'trade_ids':[],
            'position':None,'orders':[],'start_balance':150000.,'end_balance':150000.,
            'snapshot_at':(NOW+timedelta(minutes=1)).isoformat(),'trading_day':'2026-10-05'}
        self.j.finish(self.final)
        s=snapshot(flat=True)
        class API:
            def accounts(inner):
                return [{'id':123,'name':POLICY.account_name,'simulated':True,'canTrade':True,
                         'balance':s['account']['balance']}]
            def call(inner,route,payload):
                key,kind={'Order/search':('orders','orders'),'Order/searchOpen':('open','orders'),
                          'Trade/search':('trades','trades'),'Position/searchOpen':('positions','positions')}[route]
                return {'success':True,kind:deepcopy(s[key])}
        self.report=collect(API(),POLICY,NOW,{self.tag},clock=lambda:NOW+timedelta(minutes=2))
        self.report['run_id']=self.j.path.name
        self.report_path=self.root/'recovery.json'

    def resolve(self):
        self.report_path.write_text(json.dumps(self.report),encoding='utf-8')
        return resolve_trade(self.root,self.j.path.name,self.report_path,
            manual_intervention_confirmed=True,clock=lambda:NOW+timedelta(minutes=3))

    def test_preserves_failure_carries_account_totals_and_excludes_strategy_performance(self):
        original={n:(self.j.path/n).read_bytes() for n in ('FINAL.json','plan.json','events.jsonl','receipts.jsonl')}
        reservation=self.j.reservation.read_bytes();resolution=self.resolve()
        for name,raw in original.items():self.assertEqual((self.j.path/name).read_bytes(),raw)
        self.assertEqual((self.j.path/'resolved-reservation.json').read_bytes(),reservation)
        self.assertFalse(self.j.reservation.exists())
        self.assertEqual(resolution['outcome']['trade']['net'],187.8)
        records=retained_runs(self.root);self.assertEqual(records[0]['status'],'review_required')
        p=account_path(records,150187.8,NOW+timedelta(minutes=4))
        self.assertEqual((p['net'],p['day_net'],p['entries'],p['losses']),(187.8,187.8,1,0))
        review=review_runs(records)
        self.assertIn('0 reconciled trades',review['observations'][1])
        self.assertTrue(any('excluded from strategy performance' in v for v in review['observations']))
        with self.assertRaises(ValueError):self.resolve()

    def test_loss_counts_toward_shared_limits(self):
        for item in self.report['reads']:
            if item['endpoint']=='Order/search':
                stop,target=item['rows'][1:]
                stop.update(status=2,fillVolume=10,filledPrice=23006.)
                target.update(status=3,fillVolume=0,filledPrice=None)
            elif item['endpoint']=='Trade/search':
                item['rows'][1].update(orderId=2,price=23006.,profitAndLoss=-120.)
        for account in self.report['accounts']:account['balance']=149867.8
        self.resolve();p=account_path(retained_runs(self.root),149867.8,NOW+timedelta(minutes=4))
        self.assertEqual((p['day_net'],p['entries'],p['losses']),(-132.2,1,1))

    def test_bad_or_nonflat_evidence_never_releases_reservation(self):
        original=deepcopy(self.report)
        for fault in ('open','position','balance','fills','round','fee','identity','stale','extra','parent','partial','permission'):
            self.report=deepcopy(original)
            if fault=='open':self.report['reads'][3]['rows']=[snapshot()['orders'][1]]
            if fault=='position':self.report['reads'][2]['rows']=[{'id':5}]
            if fault=='balance':self.report['accounts'][3]['balance']+=1
            if fault=='fills':self.report['reads'][1]['rows']=[]
            if fault=='round':self.report['reads'][4]['rows'][0]['limitPrice']+=.25
            if fault=='fee':
                for i in (1,5):self.report['reads'][i]['rows'][1]['fees']=0
            if fault=='identity':self.report['account_id']=999
            if fault=='stale':self.report['started_at']=(NOW-timedelta(minutes=1)).isoformat()
            if fault=='extra':
                for i in (0,4):self.report['reads'][i]['rows'].append({**snapshot(True)['orders'][1],'id':99})
            if fault=='parent':
                for i in (0,4):self.report['reads'][i]['rows'][0]['customTag']='other'
            if fault=='partial':
                for i in (0,4):self.report['reads'][i]['rows'][0]['fillVolume']=5
            if fault=='permission':self.report['orders_enabled']=True
            with self.subTest(fault=fault),self.assertRaises(ValueError):self.resolve()
            self.assertTrue(self.j.reservation.exists());self.assertFalse((self.j.path/'RESOLUTION.json').exists())

    def test_tampering_and_crash_remain_blocked(self):
        with patch.object(Path,'rename',side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError):self.resolve()
        self.assertTrue(self.j.reservation.exists())
        with self.assertRaises(FileNotFoundError):retained_runs(self.root)
        with self.assertRaises(FileExistsError):RunJournal(self.root,POLICY,'execute',clock=lambda:NOW)

    def test_verified_resolution_is_recomputed_on_every_read(self):
        self.resolve();p=self.j.path/'RESOLUTION.json';raw=p.read_bytes()
        for field in ('plan_digest','final_digest','journal_hash','readback_digest','reservation_sha256','outcome'):
            changed=json.loads(raw);changed[field]={} if field=='outcome' else 'tampered'
            p.write_text(json.dumps(changed),encoding='utf-8')
            with self.subTest(field=field),self.assertRaises(ValueError):retained_runs(self.root)
        p.write_bytes(raw)
        self.assertTrue(retained_runs(self.root)[0]['resolution_verified'])

    def test_expired_evidence_and_missing_manual_acknowledgement_refused(self):
        self.report_path.write_text(json.dumps(self.report),encoding='utf-8')
        for ack,when in ((False,NOW+timedelta(minutes=3)),(True,NOW+timedelta(hours=1))):
            with self.assertRaises(ValueError):resolve_trade(self.root,self.j.path.name,self.report_path,
                manual_intervention_confirmed=ack,clock=lambda:when)
        self.assertTrue(self.j.reservation.exists())


if __name__=='__main__':unittest.main()
