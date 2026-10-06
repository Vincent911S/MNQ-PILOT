import unittest,tempfile,json,math,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from pilot.domain import Config,Signal,Print,plan_trade,stamp,trading_day
from pilot.engine import Engine
from pilot.journal import Journal
from pilot.market import Market
from pilot.projectx import ProjectX,ProjectXError,UncertainOrder
from pilot.research import train_candidate

BASE=stamp('2026-09-10T14:00:00Z')
def signal(side=1,stop=10):
    return Signal('Test continuation',side,23000,23000-side*stop,.9,[.1,.4,.5,.1,1,5,4],[23000+side*x for x in [70,100,130,160]],'Test',BASE.isoformat())
def setup_engine(cfg=None):
    cfg=cfg or Config(base_trade_risk=200)
    e=Engine(cfg,Journal(':memory:'),'demo');e.armed=True;e.day=trading_day(BASE);e.last_timestamp=BASE
    return e
def enter(e,side=1):
    plan=plan_trade(signal(side),e.cfg,e.balance,e.floor,e.day_net)
    e.fill_entry(plan,Print(BASE+timedelta(seconds=1),23000-side*.25,20,side))
    return plan

class RiskTests(unittest.TestCase):
    def test_half_exact_and_budget_includes_costs(self):
        cfg=Config(base_trade_risk=200);p=plan_trade(signal(),cfg,0,-2000,0)
        self.assertEqual(p['quantity'],8)
        self.assertEqual(p['targets'][0]['quantity'],4)
        self.assertEqual(sum(x['quantity'] for x in p['targets']),8)
        self.assertLessEqual(p['risk'],200)
        self.assertEqual(p['targets'][0]['price'],23025)
        self.assertEqual(p['tp1_gross'],400)
    def test_unknown_confidence_never_increases_risk(self):
        p=plan_trade(signal(),Config(),0,-2000,0)
        self.assertLessEqual(p['risk'],100)
    def test_small_cushion_refuses_trade(self):
        self.assertIsNone(plan_trade(signal(),Config(),-1900,-2000,0))
    def test_remaining_daily_budget_refuses_trade(self):
        self.assertIsNone(plan_trade(signal(),Config(),0,-2000,-395))
    def test_large_stop_does_not_increase_contracts(self):
        self.assertIsNone(plan_trade(signal(stop=100),Config(),0,-2000,0))
    def test_no_runner_structure_skips(self):
        s=signal();s.levels=[]
        self.assertIsNone(plan_trade(s,Config(),0,-2000,0))
    def test_short_targets_decrease(self):
        p=plan_trade(signal(-1),Config(base_trade_risk=200),0,-2000,0)
        self.assertEqual([t['price'] for t in p['targets']],sorted([t['price'] for t in p['targets']],reverse=True))
    def test_settings_reject_nonfinite_and_excess_risk(self):
        for kw in [{'max_trade_risk':201},{'base_trade_risk':float('nan')},{'max_contracts':2.5},{'runner_targets':5},{'flatten_time':'16:30'},{'commission_rt':-1}]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):Config(**kw).validate()
    def test_dst_adjustment(self):
        c=Config()
        self.assertTrue(c.entry_allowed(stamp('2026-09-10T13:35:00Z')))
        self.assertFalse(c.entry_allowed(stamp('2026-12-10T13:35:00Z')))
        self.assertTrue(c.entry_allowed(stamp('2026-12-10T14:35:00Z')))
    def test_holiday_and_blackout(self):
        c=Config(closed_dates=['2026-09-10']);self.assertFalse(c.entry_allowed(BASE))
        c=Config(blackouts=[{'start':'2026-09-10T13:55:00Z','end':'2026-09-10T14:05:00Z'}]);self.assertFalse(c.entry_allowed(BASE))
    def test_early_close(self):
        self.assertTrue(Config(early_closes={'2026-09-10':'12:55'}).must_flatten(stamp('2026-09-10T16:56:00Z')))
    def test_naive_timestamp_refused(self):
        with self.assertRaises(ValueError):Print('2026-09-10T10:00:00',23000,1)

class ExecutionTests(unittest.TestCase):
    def test_tp1_realizes_200_and_keeps_runners(self):
        e=setup_engine();plan=enter(e)
        e.manage(Print(BASE+timedelta(seconds=5),plan['targets'][0]['price']+.25,50,1))
        self.assertEqual(e.position['remaining'],4)
        self.assertEqual(e.position['gross'],200)
        self.assertGreater(e.position['stop'],23000)
        self.assertFalse(e.day_locked)
    def test_short_tp1_protection(self):
        e=setup_engine();p=enter(e,-1)
        e.manage(Print(BASE+timedelta(seconds=5),p['targets'][0]['price']-.25,50,-1))
        self.assertEqual(e.position['gross'],200)
        self.assertLess(e.position['stop'],23000)
    def test_stop_never_widens(self):
        e=setup_engine();p=enter(e)
        e.manage(Print(BASE+timedelta(seconds=5),23026,50,1));old=e.position['stop']
        e.manage(Print(BASE+timedelta(seconds=6),23025.75,50,-1))
        self.assertGreaterEqual(e.position['stop'],old)
    def test_gap_stop_fills_at_worse_price(self):
        e=setup_engine();enter(e)
        e.manage(Print(BASE+timedelta(seconds=5),22970,50,-1))
        self.assertIsNone(e.position)
        t=e.journal.trades()[0];self.assertEqual(t['fills'][0]['price'],22969.5)
        self.assertLess(t['net'],-200)
    def test_all_fees_count_and_day_locks_after_flat(self):
        e=setup_engine();enter(e)
        e.close_all(23050,BASE+timedelta(minutes=1))
        t=e.journal.trades()[0]
        self.assertEqual(t['fees'],8*e.cfg.commission_rt)
        self.assertAlmostEqual(e.balance,t['net']);self.assertTrue(e.day_locked)
    def test_daily_lock_not_reset_by_pause(self):
        e=setup_engine();enter(e);e.close_all(23050,BASE+timedelta(minutes=1));e.armed=False;e.armed=True
        self.assertTrue(e.day_locked)
    def test_eod_floor_only_moves_up_and_caps_zero(self):
        e=setup_engine();e.balance=800
        e.rollover(Print(stamp('2026-09-11T14:00:00Z'),23000,1));self.assertEqual(e.floor,-1200)
        e.balance=400;e.rollover(Print(stamp('2026-09-14T14:00:00Z'),23000,1));self.assertEqual(e.floor,-1200)
        e.balance=2500;e.rollover(Print(stamp('2026-09-15T14:00:00Z'),23000,1));self.assertEqual(e.floor,0)
    def test_restart_never_rearms(self):
        e=setup_engine();enter(e);e.save();recovered=Engine(e.cfg,e.journal,'demo')
        self.assertFalse(recovered.armed);self.assertIsNotNone(recovered.halt);self.assertEqual(recovered.position['quantity'],8)
    def test_expired_limit_not_filled(self):
        e=setup_engine();e.pending=plan_trade(signal(),e.cfg,0,-2000,0)
        e.on_print(Print(BASE+timedelta(seconds=40),22999.75,1,-1));self.assertIsNone(e.position);self.assertIsNone(e.pending)
    def test_limit_requires_trade_through(self):
        e=setup_engine();e.pending=plan_trade(signal(),e.cfg,0,-2000,0)
        e.on_print(Print(BASE+timedelta(seconds=1),23000,1,1));self.assertIsNone(e.position)
        e.on_print(Print(BASE+timedelta(seconds=2),22999.75,1,-1));self.assertIsNotNone(e.position)
    def test_same_timestamp_cannot_fill_new_entry(self):
        e=setup_engine();e.pending=plan_trade(signal(),e.cfg,0,-2000,0)
        e.on_print(Print(BASE,22999.75,1,-1));self.assertIsNone(e.position)
    def test_unrealized_loss_triggers_account_guard(self):
        e=setup_engine();enter(e);e.floor=-100
        e.on_print(Print(BASE+timedelta(seconds=5),22999,1,-1));self.assertIsNone(e.position);self.assertTrue(e.day_locked)
    def test_session_flatten(self):
        e=setup_engine();enter(e)
        e.on_print(Print(stamp('2026-09-10T19:55:00Z'),23001,1,1));self.assertIsNone(e.position)

class DataTests(unittest.TestCase):
    def test_unknown_side_never_fakes_delta(self):
        m=Market();m.update(Print(BASE,23000,10,0));m.update(Print(BASE+timedelta(minutes=1),23001,5,0))
        self.assertEqual(m.bars[-1].delta,0);self.assertEqual(m.bars[-1].classified,0)
    def test_vwap_is_volume_weighted(self):
        m=Market();m.update(Print(BASE,23000,1,1));m.update(Print(BASE+timedelta(seconds=1),23010,3,-1))
        self.assertEqual(m.vwap,23007.5)
    def test_out_of_order_rejected(self):
        m=Market();m.update(Print(BASE,23000,1))
        with self.assertRaises(ValueError):m.update(Print(BASE-timedelta(seconds=1),23000,1))

class AdapterTests(unittest.TestCase):
    def test_funded_orders_blocked_even_when_simulated(self):
        for name in ['XFA-123','Express Funded','Trading Combine','Practice XFA']:
            a=ProjectX('x','y');a.accounts=lambda:[{'id':1,'name':name,'simulated':True,'canTrade':True}]
            with patch.dict(os.environ,{'PILOT_PRACTICE_ORDERS':'YES'}),self.assertRaises(ProjectXError):a.verify_practice(1)
    def test_writes_default_disabled(self):
        with self.assertRaises(ProjectXError):ProjectX('x','y').call('Order/place',{'accountId':1})
    def test_practice_requires_local_enable(self):
        a=ProjectX('x','y');a.accounts=lambda:[{'id':1,'name':'Practice','simulated':True,'canTrade':True}]
        with patch.dict(os.environ,{'PILOT_PRACTICE_ORDERS':''}),self.assertRaises(ProjectXError):a.verify_practice(1)
    def test_practice_bracket_payload(self):
        a=ProjectX('x','y');calls=[];a.call=lambda path,body:calls.append((path,body)) or {'orderId':5,'success':True}
        a.bracket(1,'MNQ',{'entry':23000,'stop':22990,'target':23025,'quantity':4,'side':1},'unique')
        body=calls[0][1];self.assertEqual(body['stopLossBracket'],{'ticks':-40,'type':4});self.assertEqual(body['takeProfitBracket'],{'ticks':100,'type':1})
    def test_stop_widening_blocked(self):
        a=ProjectX('x','y')
        with self.assertRaises(ProjectXError):a.tighten_stop(1,{'id':2,'type':4,'stopPrice':23000,'side':1},22999)
    def test_short_bracket_stop_stays_above_entry(self):
        a=ProjectX('x','y');calls=[];a.call=lambda path,body:calls.append(body) or {'orderId':5,'success':True}
        a.bracket(1,'MNQ',{'entry':23000,'stop':23010,'target':22975,'quantity':1,'side':-1},'unique')
        self.assertEqual(calls[0]['stopLossBracket'],{'ticks':40,'type':4})
        self.assertEqual(calls[0]['takeProfitBracket'],{'ticks':-100,'type':1})
    def test_order_id_does_not_override_rejection(self):
        import io
        class Response(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*args):pass
        with patch('pilot.projectx.urlopen',return_value=Response(b'{"success":false,"errorCode":2,"orderId":99}')):
            with self.assertRaises(ProjectXError):ProjectX('x','y')._request('Order/place',{})
    def test_uncertain_mutation_is_not_retried(self):
        from urllib.error import URLError
        with patch('pilot.projectx.urlopen',side_effect=URLError('offline')) as request:
            with self.assertRaises(UncertainOrder):ProjectX('x','y')._request('Order/place',{})
            self.assertEqual(request.call_count,1)

class ResearchTests(unittest.TestCase):
    def test_demo_excluded(self):
        with tempfile.TemporaryDirectory() as d,self.assertRaises(ValueError):
            train_candidate([{'source':'demo','features':[0]*7,'opened':BASE.isoformat(),'net':100}]*300,Path(d)/'model.json')
    def test_chronological_partitions_and_no_deployment(self):
        rows=[]
        for d in range(30):
            for i in range(10):
                rows.append({'source':'replay','features':[i/10,.1,.2,.3,1,5,4],'opened':(BASE+timedelta(days=d,minutes=i)).isoformat(),'net':200 if i>4 else -100})
        with tempfile.TemporaryDirectory() as d:
            r=train_candidate(rows,Path(d)/'candidate.json')
            self.assertLess(r['partitions']['train_days'][-1],r['partitions']['validation_days'][0])
            self.assertLess(r['partitions']['validation_days'][-1],r['partitions']['test_days'][0])
            self.assertIn('not deployed',r['status'])

if __name__=='__main__':unittest.main()
