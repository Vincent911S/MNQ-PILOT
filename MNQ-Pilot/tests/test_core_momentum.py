from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from pathlib import Path
import copy
import os
import tempfile
import unittest

from pilot.market import Market,Bar
from pilot.market_data import TradeEvent
from pilot.domain import Print,trading_day
from pilot.core_momentum import decide,METHOD,VARIANT,MomentumPolicy
from pilot.combined_policy import VirtualAccount
from pilot.core_shadow import CoreSession
from pilot.combined_native import simulate

AT=datetime(2026,10,26,1,20,tzinfo=timezone.utc)


def market(direction=1):
    m=Market()
    for i in range(16):
        px=100+direction*i*.5
        m.bars.append(Bar((AT-timedelta(minutes=16-i)).isoformat(),px,px+1,px-1,px,10))
    m.last=Print(AT,m.bars[-1].close,1)
    return m


def decision(direction=1):
    return decide(market(direction),{'run_id':'capture'},AT,first_trade_at=AT-timedelta(minutes=17))


class CoreMomentumTests(unittest.TestCase):
    def test_both_directions_without_crossovers_models_or_depth(self):
        for side in (-1,1):
            d=decision(side)
            self.assertEqual(d['side'],side);self.assertEqual(d['status'],'candidate')
            self.assertEqual(d['method'],METHOD);self.assertFalse(d['orders_enabled'])
            self.assertEqual(d['target_ticks'],int(d['stop_ticks']*2.5))

    def test_zero_momentum_withheld(self):
        d=decide(market(0),{},AT,first_trade_at=AT-timedelta(minutes=17))
        self.assertEqual(d['reason'],'MOMENTUM_BELOW_THRESHOLD')

    def test_missing_partial_stale_and_future_bars_reject(self):
        first=AT-timedelta(minutes=17)
        for mode in ('missing','partial','stale','future','nan'):
            m=market();now=AT
            if mode=='missing':del m.bars[4]
            if mode=='partial':first=AT-timedelta(minutes=16)+timedelta(seconds=1)
            if mode=='stale':now+=timedelta(seconds=3)
            if mode=='future':now-=timedelta(seconds=1)
            if mode=='nan':m.bars[-1].close=float('nan')
            with self.subTest(mode=mode):
                self.assertEqual(decide(m,{},now,first_trade_at=first)['status'],'rejected')
            first=AT-timedelta(minutes=17)

    def test_unclosed_candle_does_not_change_signal(self):
        m=market();before=decide(m,{},AT,first_trade_at=AT-timedelta(minutes=17))
        m.current=Bar(AT.isoformat(),100,500,1,500,10)
        self.assertEqual(before,decide(m,{},AT,first_trade_at=AT-timedelta(minutes=17)))

    def test_shared_risk_still_blocks_old_method_and_limits(self):
        d=decision();account=VirtualAccount(trading_day(AT),decision_method=METHOD)
        px=d['reference_price']
        self.assertGreaterEqual(account.size(d,AT,px,px+.25)[0],5)
        old=VirtualAccount(trading_day(AT))
        self.assertEqual(old.size(d,AT,px,px+.25)[1],'INVALID_DECISION')
        account.entries=3
        self.assertEqual(account.size(d,AT,px,px+.25)[1],'DAILY_COUNT_LIMIT')
        account.entries=0;account.losses=2
        self.assertEqual(account.size(d,AT,px,px+.25)[1],'DAILY_COUNT_LIMIT')
        account.losses=0;account.net=-1000
        self.assertEqual(account.size(d,AT,px,px+.25)[1],'DAILY_PNL_LIMIT')

    def test_policy_cannot_silently_retune(self):
        with self.assertRaises(ValueError):MomentumPolicy(minimum_move_atr=0)
        with self.assertRaises(ValueError):VirtualAccount(trading_day(AT),decision_method='anything')

    def test_session_records_one_decision_per_completed_bar(self):
        class Stream:
            def add_decisions(self,d):self.received.extend(d)
            def snapshot(self):return {'attempts':0,'open_positions':0}
            def close(self):pass
            received=[]
        with tempfile.TemporaryDirectory() as folder:
            s=CoreSession(Path(folder),'MNQ','c');s.stream=Stream()
            engine=SimpleNamespace(contract_id='MNQ',connection_id='c',market=market(),
                                   first=SimpleNamespace(timestamp=AT-timedelta(minutes=17)))
            row={'kind':'trade','processed_at':AT.isoformat(),
                 'identity':TradeEvent('MNQ','c',1,AT,AT,100,1,0).metadata()}
            for _ in range(3):s.capture(engine,row,{'run_id':'capture'})
            self.assertEqual(s.decisions,1);s.close('TEST_END')
            self.assertTrue((Path(folder)/'FINAL.json').exists())


    def test_live_history_warms_without_creating_decisions_or_account(self):
        with tempfile.TemporaryDirectory() as folder:
            s=CoreSession(Path(folder),'MNQ','c',observe_from=AT+timedelta(seconds=1),
                          factory=lambda *a,**k:self.fail('Historical account initialized'))
            engine=SimpleNamespace(contract_id='MNQ',connection_id='c',market=market(),
                                   first=SimpleNamespace(timestamp=AT-timedelta(minutes=17)))
            row={'kind':'trade','processed_at':AT.isoformat(),
                 'identity':TradeEvent('MNQ','c',1,AT,AT,100,1,0).metadata()}
            s.capture(engine,row,{'run_id':'capture'})
            self.assertEqual(s.decisions,0);self.assertIsNone(s.stream)
            s.close('TEST_END')

    def test_identity_change_rejected_and_open_evidence_retained_on_close(self):
        import json
        class Stream:
            closed=False
            def snapshot(self):return {'open_positions':1,'open_orders':2,'censored':True}
            def close(self):self.closed=True
        with tempfile.TemporaryDirectory() as folder:
            s=CoreSession(Path(folder),'MNQ','c');stream=Stream();s.stream=stream
            with self.assertRaises(ValueError):
                s.capture(SimpleNamespace(contract_id='OTHER',connection_id='c'),{}, {})
            s.close('CORE_FAULT_ValueError');s.close('DO_NOT_OVERWRITE')
            final=json.loads((Path(folder)/'FINAL.json').read_text())
            self.assertEqual(final['account']['open_positions'],1)
            self.assertEqual(final['reason'],'CORE_FAULT_ValueError')
            self.assertFalse(final['orders_enabled']);self.assertTrue(stream.closed)


@unittest.skipUnless(os.environ.get('MNQ_NAUTILUS_SMOKE')=='1','optional native runtime')
class CoreNativeTests(unittest.TestCase):
    def test_core_long_short_round_trip_and_second_entry(self):
        for side in (-1,1):
            d=decision(side);px=d['reference_price'];target=px+side*d['target_ticks']*.25
            rows=[{'available_at':(AT+timedelta(seconds=i)).isoformat(),'bid':p,'ask':p+.25}
                  for i,p in enumerate([px]*4+[target+side]*5)]
            result=simulate('CON.F.US.MNQ.Z26',rows,[d],VARIANT,decision_method=METHOD)
            self.assertEqual(len(result['fills']),2);self.assertFalse(result['censored'])
            self.assertEqual(result['open_positions'],0);self.assertEqual(result['open_orders'],0)
            self.assertEqual(result['attempts'],1)
            # A verified exit releases ownership for another fresh candidate.
            d2=copy.deepcopy(d);d2['decision_at']=(AT+timedelta(seconds=9)).isoformat()
            d2['expires_at']=(AT+timedelta(seconds=24)).isoformat()
            more=[{**r,'available_at':(AT+timedelta(seconds=9+i)).isoformat()} for i,r in enumerate(rows)]
            result=simulate('CON.F.US.MNQ.Z26',rows+more,[d,d2],VARIANT,decision_method=METHOD)
            self.assertEqual(result['attempts'],2);self.assertEqual(len(result['fills']),4)
            self.assertFalse(result['censored']);self.assertEqual(result['open_positions'],0)
