from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pilot.domain import Config, Signal
from pilot.practice_policy import PracticePolicy, CANDIDATE, entry_plan, account_path, reconcile_round_trip
from pilot.practice_records import RunJournal, write_once, digest, retained_runs, review_runs, verified_events
from pilot.practice_candidate_client import CandidateClient
from pilot.practice_candidate_feed import CandidateFeed, market_reason
from pilot.practice_candidate import CandidateRun
from pilot.practice_smoke_feed import Prices
from pilot.projectx import ProjectX, ProjectXError, UncertainOrder
from pilot.research_strategies import Variant
from pilot.sessions import paper_config
from pilot.market_data import TradeEvent

NOW = datetime(2026, 10, 5, 2, tzinfo=timezone.utc)
POLICY = PracticePolicy(123, 'PRAC-V2-123-456', 'CON.F.US.MNQ.Z26', True, True)
SPEC = Variant('band_reversion', 10, .25, .5, 2.5, 'short')


def prices():
    return Prices(23000., 23000.25, 23000., NOW, NOW, NOW, NOW)


def signal():
    return Signal('Research/band_reversion', -1, 23000., 23004., .7, [], [], 'test',
                  NOW.isoformat(), kind='scalp', target=22990., setup_context={'variant_id': CANDIDATE})


def path():
    return account_path([], 150000., NOW)


def order(oid, side, kind, status, fill, px=None, limit=None, stop=None, tag=None):
    return {'id': oid, 'accountId': 123, 'contractId': POLICY.contract_id,
            'creationTimestamp': NOW.isoformat(), 'updateTimestamp': NOW.isoformat(),
            'side': side, 'size': 10, 'type': kind, 'status': status, 'fillVolume': fill,
            'filledPrice': px, 'limitPrice': limit, 'stopPrice': stop, 'customTag': tag}


def snapshot(flat=False):
    parent = order(1, 1, 1, 2, 10, 23000., 23000., tag='pilot-candidate-test')
    stop = order(2, 0, 4, 3 if flat else 1, 0, stop=23004.)
    target = order(3, 0, 1, 2 if flat else 1, 10 if flat else 0, 22990. if flat else None, 22990.)
    trades = []
    for oid, side, px, pnl in ((1, 1, 23000., None), (3, 0, 22990., 200.)):
        if flat or oid == 1:
            trades.append({'id': 10+oid, 'accountId': 123, 'contractId': POLICY.contract_id,
                'creationTimestamp': NOW.isoformat(), 'orderId': oid, 'side': side, 'size': 10,
                'price': px, 'fees': 3.6, 'profitAndLoss': pnl, 'voided': False})
    return {'orders': [parent, stop, target], 'trades': trades, 'open': [] if flat else [stop, target],
            'positions': [] if flat else [{'id': 5, 'type': 2, 'size': 10, 'averagePrice': 23000.}],
            'account': {'id': 123, 'name': POLICY.account_name, 'balance': 150187.80 if flat else 149993.90}}


class PolicyTests(unittest.TestCase):
    def test_initial_bounds_cannot_be_raised_or_type_coerced(self):
        for kwargs in ({'max_contracts': 5}, {'max_contracts': True}, {'trade_risk': float('nan')},
                       {'daily_profit': 1540}, {'candidate_id': 'other'}, {'approved': 1},
                       {'commission_side': 0}, {'account_name': '50KTC-123'}, {'daily_loss':1001},
                       {'daily_loss':300}):
            with self.subTest(kwargs=kwargs), self.assertRaises((ValueError, ProjectXError)):
                replace(POLICY, **kwargs)

    def test_payload_uses_short_signed_stop_and_native_target(self):
        p = POLICY.payload(23000., 16, 40, 'pilot-candidate-test',10)
        self.assertEqual((p['side'], p['size'], p['stopLossBracket']['ticks'], p['takeProfitBracket']['ticks']), (1, 10, 16, -40))

    def test_plan_retains_signal_geometry_and_risk(self):
        p = entry_plan(POLICY, signal(), prices(), path(), NOW)
        self.assertEqual((p['entry'], p['stop'], p['target'], p['quantity']), (23000., 23004., 22990., 10))
        self.assertAlmostEqual(p['risk'], 117.20)

    def test_daily_and_trailing_limits_and_counts_block(self):
        for key, value in (('entries', 3), ('losses', 2), ('day_net', -995), ('day_net', -1000), ('day_net', 1500),
                           ('day_net', 1490), ('net', -1795), ('trading_day', '2026-10-04')):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                entry_plan(POLICY, signal(), prices(), {**path(), key: value}, NOW)

    def test_approved_daily_budget_does_not_relax_other_account_limits(self):
        self.assertEqual(POLICY.daily_loss,1000.)
        self.assertEqual(entry_plan(POLICY,signal(),prices(),{**path(),'day_net':-500},NOW)['quantity'],10)
        for limits in ({'day_net':-500,'net':-1795}, {'day_net':-500,'losses':2},
                       {'day_net':-500,'entries':3}):
            with self.assertRaises(ValueError):
                entry_plan(POLICY,signal(),prices(),{**path(),**limits},NOW)

    def test_stale_wrong_candidate_and_quote_distance_block(self):
        for s in (replace(signal(), timestamp=(NOW-timedelta(seconds=3)).isoformat()),
                  replace(signal(), side=1), replace(signal(), entry=23010.),
                  replace(signal(), setup_context={'variant_id': 'other'})):
            with self.assertRaises(ValueError):
                entry_plan(POLICY, s, prices(), path(), NOW)

    def test_virtual_floor_trails_prior_day_and_locks_at_zero(self):
        records = [{'mode':'execute', 'status':'stopped','reconciled_flat':True,
                    'start_balance':150000.,'end_balance':151500.,'trading_day':'2026-10-02',
                    'entries':3,'losses':0}]
        p = account_path(records,151500.,NOW)
        self.assertEqual((p['floor'],p['net'],p['day_net']),(-500.,1500.,0.))
        records.append({**records[0], 'start_balance':151500., 'end_balance':152500., 'trading_day':'2026-10-03'})
        self.assertEqual(account_path(records,152500.,NOW)['floor'],0.)

    def test_unfinished_external_balance_change_and_future_path_block(self):
        r={'mode':'execute','status':'stopped','reconciled_flat':True,'start_balance':150000.,
           'end_balance':150020.,'trading_day':'2026-10-05','entries':1,'losses':0}
        for change,balance in (({'status':'review_required'},150020.), ({},150021.),({'trading_day':'2027-01-01'},150020.)):
            with self.assertRaises(ValueError):account_path([{**r,**change}],balance,NOW)

    def test_same_day_runs_carry_counters_and_never_include_preview(self):
        r={'mode':'execute','status':'stopped','reconciled_flat':True,'start_balance':150000.,
           'end_balance':150020.,'trading_day':'2026-10-05','entries':3,'losses':1}
        p=account_path([{'mode':'preview'},r],150020.,NOW)
        self.assertEqual((p['entries'],p['losses'],p['day_net']),(3,1,20.))

    def test_fee_model_requires_actual_balance_reconciliation(self):
        s=snapshot(True)
        p=entry_plan(POLICY,signal(),prices(),path(),NOW)
        r=reconcile_round_trip(s['orders'],s['trades'],1,p,150000.,150187.80)
        self.assertEqual((r['fees'],r['net'],r['commission']),(12.20,187.80,5.))
        for change in ('balance','fees','voided','pnl','order','direction'):
            s=snapshot(True)
            balance=150187.80
            if change=='balance':balance+=.5
            if change=='fees':s['trades'][0]['fees']=None
            if change=='voided':s['trades'][0]['voided']=True
            if change=='pnl':s['trades'][1]['profitAndLoss']=21
            if change=='order':s['trades'][1]['orderId']=999
            if change=='direction':s['trades'][0]['side']=0
            with self.subTest(change=change),self.assertRaises(ValueError):
                reconcile_round_trip(s['orders'],s['trades'],1,p,150000.,balance)

    def test_changed_fees_block_even_when_balance_matches(self):
        s=snapshot(True)
        for t in s['trades']:t['fees']=5.
        with self.assertRaisesRegex(ValueError,'pinned per-contract schedule'):
            reconcile_round_trip(s['orders'],s['trades'],1,
                entry_plan(POLICY,signal(),prices(),path(),NOW),150000.,150185.00)


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def journal(self, mode='preview'):
        j=RunJournal(self.root,POLICY,mode,clock=lambda:NOW);self.addCleanup(j.close)
        p={'policy':asdict(POLICY),'mode':mode,'created_at':NOW.isoformat()}
        write_once(j.path/'plan.json',p);j.append('plan',digest=digest(p))
        return j

    def test_chain_final_and_receipt_integrity(self):
        j=self.journal();j.receipt({'price':23000});j.append('example',value=1)
        j.finish({'status':'stopped','reconciled_flat':True})
        self.assertEqual(len(retained_runs(self.root)),1)
        data=json.loads((j.path/'FINAL.json').read_text());data['status']='changed'
        (j.path/'FINAL.json').write_text(json.dumps(data))
        with self.assertRaises(ValueError):retained_runs(self.root)

    def test_journal_and_plan_tamper_rejected(self):
        j=self.journal();j.file.flush()
        p=json.loads((j.path/'plan.json').read_text());p['mode']='execute'
        (j.path/'plan.json').write_text(json.dumps(p))
        with self.assertRaises(ValueError):retained_runs(self.root)

    def test_receipt_tamper_blocks_new_account_path(self):
        j=self.journal();j.receipt({'price':23000});j.finish({'status':'stopped','reconciled_flat':True})
        with (j.path/'receipts.jsonl').open('a') as stream:stream.write('{}\n')
        with self.assertRaises(ValueError):retained_runs(self.root)

    def test_uncertain_reservation_survives_close(self):
        j=self.journal('execute');j.close()
        with self.assertRaises(FileExistsError):RunJournal(self.root,POLICY,'execute',clock=lambda:NOW)
        self.assertEqual(len(retained_runs(self.root)),1)
        self.assertEqual(len(list(self.root.glob('practice-run-*'))),1)

    def test_reconciled_finish_archives_reservation(self):
        j=self.journal('execute');j.finish({'status':'stopped','reconciled_flat':True})
        self.assertFalse((self.root/'account-123.reservation.json').exists())
        self.assertTrue((j.path/'released-reservation.json').exists())

    def test_learning_includes_failures_without_auto_promotion(self):
        r=review_runs([{'mode':'execute','status':'review_required'}])
        self.assertFalse(r['auto_promotion']);self.assertIn('1 require review',r['observations'][0])


class TransportTests(unittest.TestCase):
    def test_inherited_writes_and_unreviewed_policy_fail(self):
        c=CandidateClient('local','local',POLICY)
        payload=POLICY.payload(23000.,16,40,'pilot-candidate-test',10)
        for fn in (c.call,c._request):
            with self.assertRaises(ProjectXError):fn('Order/place',payload)
        c=CandidateClient('local','local',replace(POLICY,prior_review_complete=False))
        with self.assertRaises(ProjectXError):c.mutate(None,'Order/place',payload)

    def test_uncertain_mutation_is_durable_and_not_retried(self):
        with TemporaryDirectory() as tmp:
            j=RunJournal(tmp,POLICY,'execute',clock=lambda:NOW)
            try:
                c=CandidateClient('local','local',POLICY);c.token='local';c.token_time=1e20
                p=POLICY.payload(23000.,16,40,'pilot-candidate-test',10);c.entry_payload=p
                c.before_entry=lambda _:None
                with patch.object(ProjectX,'_request',side_effect=UncertainOrder('test')) as call:
                    with self.assertRaises(UncertainOrder):c.mutate(j,'Order/place',p)
                    with self.assertRaises(ValueError):c.mutate(j,'Order/place',p)
                    self.assertEqual(call.call_count,1)
                self.assertIsNone(c.practice_id);self.assertIsNone(c._ticket)
            finally:j.close()

    def test_wrong_account_size_and_unowned_cancel_block(self):
        c=CandidateClient('local','local',POLICY)
        p=POLICY.payload(23000.,16,40,'pilot-candidate-test',10);c.entry_payload=p
        for route,payload in (('Order/place',{**p,'size':2}),('Order/place',{**p,'accountId':999}),
                              ('Order/cancel',{'accountId':123,'orderId':999}),
                              ('Position/closeContract',{'accountId':123,'contractId':POLICY.contract_id})):
            with self.assertRaises((ValueError,ProjectXError)):c.mutate(None,route,payload)


class FeedTests(unittest.TestCase):
    def test_exact_stale_side_reason_and_ack_gate(self):
        f=CandidateFeed(None,POLICY.contract_id,clock=lambda:NOW)
        self.assertEqual(market_reason(f,NOW),'SUBSCRIPTION_PENDING')
        f.acks={'quotes','trades'};f.bid=(23000.,NOW-timedelta(seconds=3),NOW)
        f.ask=(23000.25,NOW,NOW);f.trade=(23000.,NOW,NOW)
        self.assertEqual(market_reason(f,NOW),'BID_EVENT_STALE_OR_FUTURE')

    def test_pre_ack_ignored_and_trade_identity_retained(self):
        f=CandidateFeed(None,POLICY.contract_id,clock=lambda:NOW)
        m={'type':1,'target':'GatewayTrade','arguments':[POLICY.contract_id,
            {'symbolId':'F.US.MNQ','timestamp':NOW.isoformat(),'price':23000.,'volume':1,'type':1}]}
        f.accept(m);self.assertTrue(f.events.empty())
        f.acks={'quotes','trades'};f.accept(m)
        event=f.events.get_nowait()
        self.assertEqual((event.contract_id,event.sequence,event.price),(POLICY.contract_id,1,23000.))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.j=RunJournal(self.tmp.name,POLICY,'preview',clock=lambda:NOW);self.addCleanup(self.j.close)
        self.api=CandidateClient('local','local',POLICY)
        self.feed=CandidateFeed(self.api,POLICY.contract_id,clock=lambda:NOW)
        self.run=CandidateRun(self.api,POLICY,self.j,self.feed,paper_config(Config(),'all','scalp'),
                              SPEC,path(),150000.,clock=lambda:NOW,monotonic=lambda:0)
        self.run.prices={'bid':23000.,'ask':23000.25,'trade':23000.,'at':NOW.isoformat()}
        self.run.active={'plan':entry_plan(POLICY,signal(),prices(),path(),NOW),
            'tag':'pilot-candidate-test','id':1,'sent':0,'start_balance':150000.,'fill_at':None,
            'protection_seen':False,'settling_at':None,'flat_reads':0}
        self.api.order_key='pilot-candidate-test'
        self.run.last_read=NOW

    def test_short_protection_then_two_read_flat_reconciliation(self):
        with patch.object(self.run,'read',return_value=snapshot()):self.run.observe()
        self.assertTrue(self.run.active['protection_seen']);self.assertEqual(self.run.position['stop'],23004.)
        with patch.object(self.run,'read',return_value=snapshot(True)):
            self.run.observe();self.run.observe()
        self.assertIsNone(self.run.active);self.assertEqual(self.run.trades[0]['net'],187.80)

    def test_shared_signal_passes_risk_and_dispatches_only_one_entry(self):
        self.run.active=None;self.run.execute=True
        self.run.market=SimpleNamespace(atr=4.,update=lambda _:None,signals=lambda _:[signal()])
        s={'positions':[],'open':[],'orders':[],'trades':[],'account':{'balance':150000.}}
        event=TradeEvent(POLICY.contract_id,'connection',1,NOW,NOW,23000.,1,-1)
        with patch.object(self.run.feed,'snapshot',return_value=prices()),patch.object(self.run,'read',return_value=s),patch.object(self.api,'mutate',return_value={'success':True,'orderId':1}) as dispatch:
            self.run.observe()
            self.run.consume(event)
            self.assertEqual(dispatch.call_count,1)
            payload=dispatch.call_args.args[2]
            self.assertEqual((payload['side'],payload['size'],payload['limitPrice']),(1,10,23000.))
            self.assertEqual(self.run.path['entries'],1)
            self.run.consume(TradeEvent(POLICY.contract_id,'connection',2,NOW,NOW,23000.,1,-1))
            self.assertEqual(dispatch.call_count,1)

    def test_preview_shared_signal_never_dispatches(self):
        self.run.active=None
        self.run.market=SimpleNamespace(atr=4.,update=lambda _:None,signals=lambda _:[signal()])
        with patch.object(self.run.feed,'snapshot',return_value=prices()),patch.object(self.api,'mutate') as dispatch:
            self.run.consume(TradeEvent(POLICY.contract_id,'connection',1,NOW,NOW,23000.,1,-1))
        dispatch.assert_not_called()
        self.assertEqual(self.run.events[-1]['event'],'preview_candidate')

    def test_intervening_account_activity_blocks_entry(self):
        self.run.active=None;self.run.execute=True
        self.run.market=SimpleNamespace(atr=4.,update=lambda _:None,signals=lambda _:[signal()])
        s={'positions':[],'open':[],'orders':[{'id':999}],'trades':[],'account':{'balance':150000.}}
        with patch.object(self.run.feed,'snapshot',return_value=prices()),patch.object(self.run,'read',return_value=s),patch.object(self.api,'mutate') as dispatch:
            with self.assertRaisesRegex(ValueError,'Unexpected account activity'):
                self.run.observe()
        dispatch.assert_not_called()

    def test_pending_or_stale_readback_blocks_signal_without_dispatch(self):
        for pending,age in ((True,0),(False,3),(False,-1)):
            self.run.active=None;self.run.execute=True;self.run.last_signal=None
            self.run.readbacks=SimpleNamespace(pending=pending)
            self.run.last_read=NOW-timedelta(seconds=age)
            self.run.entry_snapshot={'positions':[],'open':[],'orders':[],'trades':[],
                                     'account':{'balance':150000.}}
            self.run.market=SimpleNamespace(atr=4.,update=lambda _:None,signals=lambda _:[signal()])
            with patch.object(self.run.feed,'snapshot',return_value=prices()),patch.object(self.api,'mutate') as dispatch:
                self.run.consume(TradeEvent(POLICY.contract_id,'connection',self.run.sequence+1,NOW,NOW,23000.,1,-1))
            dispatch.assert_not_called()
            self.assertEqual(self.run.events[-1]['event'],'entry_blocked')

    def test_all_mutation_routes_block_during_readback_before_intent(self):
        self.api.readback_pending=lambda:True
        for route,payload in (('Order/place',{}),('Order/cancel',{}),('Position/closeContract',{})):
            with self.assertRaisesRegex(ValueError,'readback is pending'):
                self.api.mutate(self.j,route,payload)
        self.assertFalse(self.j.used)

    def test_missing_protection_requests_one_close_with_brackets_retained(self):
        s=snapshot();s['open']=[]
        with patch.object(self.run,'read',return_value=s),patch.object(self.run,'mutate') as mutate:
            self.run.observe()
        self.assertEqual(self.run.reason,'NATIVE_PROTECTION_NOT_VERIFIED')
        mutate.assert_called_once_with('Position/closeContract',contractId=POLICY.contract_id)

    def test_daily_stop_includes_open_mark_and_accumulated_session_loss(self):
        s=snapshot()
        self.run.start_day_net=-999
        self.run.prices['ask']=23000.25  # open mark plus entry/exit costs crosses -1000
        with patch.object(self.run,'read',return_value=s),patch.object(self.run,'mutate') as mutate:
            self.run.observe()
        self.assertEqual(self.run.reason,'ACCOUNT_RISK_OR_PROFIT_LIMIT')
        mutate.assert_called_once_with('Position/closeContract',contractId=POLICY.contract_id)

    def test_unknown_position_parent_or_exit_halts(self):
        for change in ('position','parent','exit'):
            s=snapshot()
            if change=='position':s['positions'][0]['size']=2
            if change=='parent':s['orders'][0]['customTag']='other'
            if change=='exit':s['positions']=[]
            with self.subTest(change=change),patch.object(self.run,'read',return_value=s),self.assertRaises(ValueError):self.run.observe()

    def test_flat_without_current_exposure_is_not_enough_for_exit(self):
        s=snapshot(True);s['orders'][2]['status']=3;s['orders'][2]['fillVolume']=0
        with patch.object(self.run,'read',return_value=s),self.assertRaises(ValueError):self.run.observe()

    def test_historical_working_sibling_prevents_flat_reconciliation(self):
        self.run.active['protection_seen']=True
        self.run.active['settling_at']=0
        self.run.monotonic=lambda:20
        s=snapshot(True);s['orders'][1]['status']=1
        with patch.object(self.run,'read',return_value=s):
            with self.assertRaises(ValueError):self.run.observe()
        self.assertIsNotNone(self.run.active)
        self.assertFalse(self.run.trades)

    def test_flat_confirmation_must_be_consecutive(self):
        self.run.active['protection_seen']=True
        with patch.object(self.run,'read',return_value=snapshot(True)):self.run.observe()
        self.assertEqual(self.run.active['flat_reads'],1)
        with patch.object(self.run,'read',return_value=snapshot()):self.run.observe()
        self.assertEqual(self.run.active['flat_reads'],0)
        with patch.object(self.run,'read',return_value=snapshot(True)):
            self.run.observe()
            self.assertIsNotNone(self.run.active)
            self.run.observe()
        self.assertIsNone(self.run.active)

    def test_entry_expiry_cancels_parent_only(self):
        s=snapshot();s['orders']=s['orders'][:1]
        p=s['orders'][0];p.update(status=1,fillVolume=0,filledPrice=None)
        s['positions']=[];s['trades']=[];s['open']=[p]
        self.run.monotonic=lambda:16
        with patch.object(self.run,'read',return_value=s),patch.object(self.run,'mutate') as mutate:self.run.observe()
        mutate.assert_called_once_with('Order/cancel',orderId=1)


if __name__=='__main__':unittest.main()
