import shutil
import tempfile
import unittest
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
from pilot.domain import Config,Print,Signal,stamp,plan_trade_checked,trading_day
from pilot.sessions import paper_config
from pilot.market import Market,Bar
from pilot.scalps import scalp_signals
from pilot.engine import Engine
from pilot.journal import Journal
from pilot.server import App,ROOT
from pilot.research import strategy_summary

BASE=stamp('2026-09-10T00:00:00Z')
FIXTURES={
 'pullback':[(100+i,102+i,98+i,101+i,100) for i in range(11)]+[(108,112,105,111,100)],
 'breakout':[(101,105,100,102+(i%3)*.5,100) for i in range(11)]+[(103,107,100.5,106.5,180)],
 'reclaim':[(105,108,100,105,100) for i in range(11)]+[(99,105,98,104,100)]}

def market(name='pullback',side=1):
    cfg=paper_config(Config(),'all','scalp');m=Market(cfg)
    for i,(o,h,l,c,v) in enumerate(FIXTURES[name]):
        values=[23000+x if side==1 else 23400-x for x in (o,h,l,c)]
        o,h,l,c=values
        if side==-1:h,l=l,h
        m.bars.append(Bar((BASE+timedelta(minutes=i)).isoformat(),o,h,l,c,v,0,0))
    vw=23115 if side==1 else 23285
    m.vwaps.extend([vw]*3);m.last=Print(BASE+timedelta(minutes=12),m.bars[-1].close,1)
    return m

def engine():
    m=market();e=Engine(m.cfg,Journal(':memory:'),'shadow');e.market=m
    e.armed=True;e.day=trading_day(m.last.timestamp);e.last_timestamp=m.last.timestamp
    return e

class ScalpModelTests(unittest.TestCase):
    def test_each_model_long_and_short_has_budgeted_entry(self):
        for name,expected in [('pullback','EMA pullback scalp'),('breakout','Range breakout scalp'),('reclaim','VWAP reclaim scalp')]:
            for side in (1,-1):
                with self.subTest(name=name,side=side):
                    m=market(name,side);signals=scalp_signals(m,m.cfg)
                    s=next(s for s in signals if s.strategy==expected)
                    self.assertEqual(s.side,side)
                    plan,reason=plan_trade_checked(s,m.cfg,0,-2000,0)
                    self.assertIsNotNone(plan,reason);self.assertLessEqual(plan['risk'],50)
                    self.assertEqual(len(plan['targets']),1)
                    self.assertEqual(plan['targets'][0]['quantity'],plan['quantity'])

    def test_forming_bar_does_not_change_signal(self):
        m=market();before=scalp_signals(m,m.cfg)
        m.current=Bar(m.last.timestamp.isoformat(),23000,30000,100,29000,999999,-999999,999999)
        self.assertEqual(before,scalp_signals(m,m.cfg))

    def test_no_signals_before_warmup(self):
        m=market();m.bars.pop();m.bars.pop();m.bars.pop()
        self.assertEqual(scalp_signals(m,m.cfg),[])

    def test_unknown_delta_is_not_an_orderflow_veto(self):
        m=market();self.assertTrue(scalp_signals(m,m.cfg))
        m.bars[-1].classified=100;m.bars[-1].delta=-100
        self.assertFalse(scalp_signals(m,m.cfg))

    def test_original_planner_explains_missing_runner(self):
        m=market();s=scalp_signals(m,m.cfg)[0];s.kind='continuation'
        plan,reason=plan_trade_checked(s,m.cfg,0,-2000,0)
        self.assertIsNone(plan);self.assertIn('No structural runner level',reason)

    def test_scalps_not_available_to_broker_config(self):
        m=market();s=scalp_signals(m,m.cfg)[0]
        self.assertIsNone(plan_trade_checked(s,Config(),0,-2000,0)[0])

    def test_one_contract_and_high_cost_rejection(self):
        m=market();m.cfg.max_contracts=1;s=scalp_signals(m,m.cfg)[0]
        plan,_=plan_trade_checked(s,m.cfg,0,-2000,0)
        self.assertEqual(plan['quantity'],1)
        m.cfg.commission_rt=10
        plan,reason=plan_trade_checked(s,m.cfg,0,-2000,0)
        self.assertIsNone(plan);self.assertIn('after estimated costs',reason)

class ScalpExecutionTests(unittest.TestCase):
    def test_complete_print_stream_builds_indicators_and_trades(self):
        from pilot.domain import tick_round
        e=Engine(paper_config(Config(),'all','scalp'),Journal(':memory:'),'demo');e.armed=True
        rows=FIXTURES['pullback']+[(111,125,110.75,122,100)]*4
        for i,(o,h,l,c,v) in enumerate(rows):
            knots=[o,h,l,c]
            for sec in range(60):
                index=min(sec//20,2);part=min((sec-index*20)/19,1)
                price=tick_round(23000+knots[index]+(knots[index+1]-knots[index])*part)
                e.on_print(Print(BASE+timedelta(minutes=i,seconds=sec),price,10))
        if e.position:e.close_all(e.market.last.price,e.market.last.timestamp,'Synthetic fixture end')
        self.assertEqual(len(e.journal.trades()),2)
        self.assertEqual(e.journal.diagnostics()['counts']['filled'],2)
        self.assertTrue(all(t['source']=='demo' for t in e.journal.trades()))

    def test_detect_to_next_print_to_target_records_fees(self):
        e=engine();p=e.market.last;e.scan(p.timestamp)
        self.assertIsNotNone(e.pending);self.assertIsNone(e.position)
        entry=e.pending['entry'];e.on_print(Print(p.timestamp+timedelta(seconds=1),entry,10))
        self.assertIsNotNone(e.position);self.assertEqual(e.position['entry'],entry+.5)
        self.assertLessEqual(e.position['risk'],50)
        target=e.position['targets'][0]['price'];quantity=e.position['quantity']
        e.on_print(Print(p.timestamp+timedelta(seconds=2),target+.25,10))
        self.assertIsNone(e.position)
        trade=e.journal.trades()[0]
        self.assertEqual(trade['fees'],quantity*e.cfg.commission_rt)
        self.assertAlmostEqual(e.balance,trade['net'])
        self.assertEqual(e.journal.decisions()[0]['status'],'filled')

    def test_next_print_entry_never_fills_same_timestamp(self):
        e=engine();p=e.market.last;e.scan(p.timestamp)
        e.on_print(Print(p.timestamp,p.price,10));self.assertIsNone(e.position)

    def test_expired_signal_is_never_filled(self):
        e=engine();p=e.market.last;e.scan(p.timestamp)
        e.on_print(Print(p.timestamp+timedelta(seconds=6),p.price,10))
        self.assertIsNone(e.position);self.assertIsNone(e.pending)
        self.assertEqual(e.journal.decisions()[0]['status'],'expired')

    def test_adverse_gap_or_invalid_stop_cancels(self):
        for change in (50,-50):
            e=engine();p=e.market.last;e.scan(p.timestamp)
            e.on_print(Print(p.timestamp+timedelta(seconds=1),p.price+change,10))
            self.assertIsNone(e.position);self.assertIsNone(e.pending)
            self.assertEqual(e.journal.decisions()[0]['status'],'cancelled')

    def test_fill_rechecks_cost_ratio(self):
        e=engine();p=e.market.last;e.scan(p.timestamp)
        e.on_print(Print(p.timestamp+timedelta(seconds=1),p.price+1,10))
        self.assertIsNone(e.position)
        self.assertIn('Fill recheck',e.journal.decisions()[0]['reason'])

    def test_time_exit_and_gap_stop_charge_slippage(self):
        for stop in (True,False):
            e=engine();p=e.market.last;e.scan(p.timestamp)
            e.on_print(Print(p.timestamp+timedelta(seconds=1),p.price,10))
            pos=dict(e.position)
            price=pos['stop']-5 if stop else pos['entry']
            ts=p.timestamp+timedelta(seconds=2 if stop else 181)
            e.manage(Print(ts,price,10))
            if not stop:
                self.assertIsNotNone(e.position);self.assertEqual(e.journal.trades(),[]);continue
            trade=e.journal.trades()[0]
            self.assertEqual(trade['fills'][0]['price'],price-.5)
            self.assertEqual(trade['fills'][0]['reason'],'Stop loss')

    def test_blocked_signals_recorded_without_bypassing_locks(self):
        for attr,value in [('armed',False),('data_paused',True),('day_locked',True),('loss_count',2),('day_count',3),('balance',150)]:
            with self.subTest(attr=attr):
                e=engine();e.cfg.paper_session='asia';setattr(e,attr,value);e.scan(e.market.last.timestamp)
                self.assertIsNone(e.pending);self.assertEqual(e.journal.decisions()[0]['status'],'blocked')

    def test_multiple_candidates_cannot_create_multiple_positions(self):
        e=engine();s=scalp_signals(e.market,e.cfg)[0]
        with patch.object(e.market,'signals',return_value=[s,s]):e.scan(e.market.last.timestamp)
        self.assertEqual(sorted(x['status'] for x in e.journal.decisions()),['accepted','blocked'])

    def test_both_directions_execute_with_adverse_entry_slippage(self):
        e=engine();e.market=market(side=-1);p=e.market.last;e.scan(p.timestamp)
        e.on_print(Print(p.timestamp+timedelta(seconds=1),p.price,10))
        self.assertEqual(e.position['entry'],p.price-.5)

class DataRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        shutil.copy(ROOT/'config.json',root/'config.json');self.app=App(root)
        self.addCleanup(self.app.close)
        self.app.action('/api/session-mode',{'session':'all','strategy':'scalp'})
        self.app.change_source('shadow');self.app.engine.armed=True

    def tick(self,clock,elapsed,price=23000):
        ts=BASE+timedelta(seconds=elapsed)
        with patch('pilot.server.datetime') as dt:
            dt.now.return_value=ts;clock.return_value=elapsed
            self.app.receive(Print(ts,price,1))

    def test_stale_cancels_pending_preserves_intent_rewarms_and_recovers(self):
        a=self.app
        with patch('pilot.server.time.monotonic') as clock:
            self.tick(clock,0);a.engine.pending={'decision_id':None}
            clock.return_value=11;a.check_feed()
            self.assertTrue(a.engine.armed);self.assertTrue(a.engine.data_paused)
            self.assertIsNone(a.engine.pending);self.assertFalse(a.engine.market.snapshot()['ready'])
            for i in [12,14,16,18,20]:self.tick(clock,i)
            self.assertTrue(a.engine.data_paused)
            self.tick(clock,22);self.assertFalse(a.engine.data_paused)
            self.assertFalse(a.engine.market.snapshot()['ready']);self.assertIsNone(a.engine.halt)

    def test_recovery_never_overrides_manual_pause_or_daily_lock(self):
        a=self.app
        with patch('pilot.server.time.monotonic') as clock:
            self.tick(clock,0);a.engine.day_locked=True;clock.return_value=11;a.check_feed()
            a.action('/api/pause',{})
            for i in [12,14,16,18,20,22]:self.tick(clock,i)
            self.assertFalse(a.engine.armed);self.assertTrue(a.engine.day_locked)
            self.assertFalse(a.engine.data_paused)

    def test_stale_timestamp_does_not_refresh_feed_or_fill(self):
        a=self.app
        with patch('pilot.server.datetime') as dt,patch('pilot.server.time.monotonic',return_value=100):
            dt.now.return_value=BASE+timedelta(seconds=30)
            a.receive(Print(BASE,23000,1))
            self.assertIsNone(a.last_received);self.assertTrue(a.engine.data_paused)

    def test_preferences_persist_without_modifying_broker_config(self):
        a=self.app;a.engine.armed=False
        a.action('/api/session-mode',{'session':'asia','strategy':'mixed'})
        loaded=App(a.root)
        self.addCleanup(loaded.close)
        self.assertEqual((loaded.paper_session,loaded.paper_strategy),('asia','mixed'))
        self.assertNotIn('paper_strategy',Config.load(a.root/'config.json').__dict__)

    def test_gap_marks_open_trade_and_summary_excludes_it(self):
        a=self.app;a.engine.position={'quantity':1,'remaining':1,'entry':23000,'side':1}
        a.pause_data('gap');self.assertTrue(a.engine.position['data_gap'])
        rows=[{'strategy':'Scalp','quantity':1,'net':10}, {'strategy':'Scalp','quantity':1,'net':100,'data_gap':True}]
        r=strategy_summary(rows)[0]
        self.assertEqual(r['trades'],1);self.assertEqual(r['excluded_gap_trades'],1)
        self.assertEqual(r['net'],10);self.assertEqual(r['extra_2_ticks_each_side_net'],8)

if __name__=='__main__':unittest.main()
