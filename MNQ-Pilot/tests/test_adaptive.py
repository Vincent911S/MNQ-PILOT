import json,re,tempfile,threading,time,unittest
from pathlib import Path
from datetime import timedelta
from dataclasses import asdict
from pilot.adaptive import Selector,AdaptiveLab,REGISTRY,apply_selection,metrics
from pilot.domain import Config,Print,stamp
from pilot import __version__
from test_scalps import engine,FIXTURES,BASE


def trades(start,days,per_day,negative=False):
    rows=[]
    for day in range(days):
        for i in range(per_day):
            ts=stamp(start)+timedelta(days=day,hours=i)
            rows.append({'opened':ts.isoformat(),'closed':(ts+timedelta(minutes=10)).isoformat(),
                         'net':-10 if negative or i%3==0 else 30,'quantity':1})
    return rows


class SelectorTests(unittest.TestCase):
    def test_discovery_cannot_promote_and_forward_validation_can(self):
        with tempfile.TemporaryDirectory() as root:
            s=Selector(Path(root)/'state.json');key=next(iter(REGISTRY))
            history={key:trades('2026-07-01T12:00:00Z',20,5)}
            s.evaluate(history,'2026-08-01T00:00:00Z')
            self.assertEqual(s.state['challenger'],key);self.assertIsNone(s.state['champion'])
            # Reusing discovery trades on a later evaluation is not forward evidence.
            s.evaluate(history,'2026-08-02T00:00:00Z');self.assertIsNone(s.state['champion'])
            history[key]+=trades('2026-08-03T12:00:00Z',10,5)
            s.evaluate(history,'2026-08-20T00:00:00Z')
            self.assertEqual(s.state['champion'],key)
            self.assertEqual(Selector(Path(root)/'state.json').state,s.state)

    def test_failed_validation_is_consumed_not_retried_until_lucky(self):
        with tempfile.TemporaryDirectory() as root:
            s=Selector(Path(root)/'state.json');key=next(iter(REGISTRY))
            history={key:trades('2026-07-01T12:00:00Z',20,5)}
            s.evaluate(history,'2026-08-01T00:00:00Z')
            history[key]+=trades('2026-08-03T12:00:00Z',10,5,True)
            s.evaluate(history,'2026-08-20T00:00:00Z')
            self.assertIsNone(s.state['champion']);self.assertIsNone(s.state['challenger'])
            s.evaluate(history,'2026-08-21T00:00:00Z')
            self.assertIsNone(s.state['challenger']);self.assertIn('failed',s.state['history'][-1]['action'])

    def test_gap_outcomes_cannot_qualify(self):
        with tempfile.TemporaryDirectory() as root:
            s=Selector(Path(root)/'state.json');key=next(iter(REGISTRY))
            rows=trades('2026-07-01T12:00:00Z',20,5)
            for t in rows:t['data_gap']=True
            s.evaluate({key:rows},'2026-08-01T00:00:00Z')
            self.assertIsNone(s.state['challenger'])

    def test_deterioration_demotes_on_new_post_promotion_trades(self):
        with tempfile.TemporaryDirectory() as root:
            s=Selector(Path(root)/'state.json');key=next(iter(REGISTRY))
            s.state.update(champion=key,promoted_at='2026-08-01T00:00:00Z',cycle_start='2026-08-01T00:00:00Z')
            s.evaluate({key:trades('2026-08-02T12:00:00Z',5,4,True)},'2026-08-10T00:00:00Z')
            self.assertIsNone(s.state['champion']);self.assertEqual(s.state['history'][0]['action'],'demoted')

    def test_selection_never_changes_open_trade_or_risk(self):
        e=engine();before=asdict(e.cfg);key='0-quality_24'
        e.position={'stop':23000};apply_selection(e,{'champion':key})
        self.assertEqual(asdict(e.cfg),before)
        e.position=None;apply_selection(e,{'champion':key})
        self.assertEqual(e.cfg.scalp_profile,'quality_24')
        self.assertEqual(e.cfg.max_trade_risk,before['max_trade_risk'])
        self.assertEqual(e.cfg.max_losing_trades,2)
        self.assertEqual(e.allowed_strategies,{REGISTRY[key]['strategy']})
        apply_selection(e,{'champion':None});self.assertIsNone(e.allowed_strategies)


class WorkerTests(unittest.TestCase):
    def test_distinct_trades_at_same_timestamp_are_not_dropped(self):
        with tempfile.TemporaryDirectory() as root:
            lab=AdaptiveLab(root,Config(),'all','test')
            try:
                lab.submit(Print(BASE,23000,1));lab.submit(Print(BASE,23000.25,2))
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    first=next(iter(lab.engines.values()))
                    if first.market.current and first.market.current.volume==3:break
                    time.sleep(.01)
                self.assertEqual(first.market.current.volume,3)
            finally:lab.close()

    def test_parallel_worker_records_real_print_simulations_and_persists(self):
        with tempfile.TemporaryDirectory() as root:
            lab=AdaptiveLab(root,Config(),'all','test-contract')
            try:
                self.assertEqual(len(lab.engines),14)
                rows=FIXTURES['pullback']+[(111,125,110.75,122,100)]*4
                for i,(o,h,l,c,v) in enumerate(rows):
                    for sec,price in [(0,o),(15,h),(30,l),(45,c)]:
                        # Regular one-second observations avoid artificial gaps.
                        for offset in range(15):lab.submit(Print(BASE+timedelta(minutes=i,seconds=sec+offset),23000+price,1))
                deadline=time.monotonic()+10
                while lab.previous!=BASE+timedelta(minutes=len(rows)-1,seconds=59) and time.monotonic()<deadline:time.sleep(.01)
                self.assertEqual(lab.previous,BASE+timedelta(minutes=len(rows)-1,seconds=59))
                self.assertGreater(sum(len(v) for v in lab.histories.values()),0)
                self.assertIsNone(lab.snapshot()['champion'])
                self.assertTrue(all(e.cfg.max_losing_trades==2 for e in lab.engines.values()))
                folder=lab.folder
            finally:lab.close()
            self.assertEqual(len(list(folder.glob('*.sqlite'))),14)
            again=AdaptiveLab(root,Config(),'all','test-contract')
            try:self.assertGreater(sum(len(v) for v in again.histories.values()),0)
            finally:again.close()

    def test_contract_or_cost_change_separates_learning_history(self):
        with tempfile.TemporaryDirectory() as root:
            folders=[]
            for contract,cost in [('one',1.5),('two',1.5),('two',2)]:
                lab=AdaptiveLab(root,Config(commission_rt=cost),'ny',contract)
                folders.append(lab.folder);lab.close()
            self.assertEqual(len(set(folders)),3)

    def test_frontend_and_server_versions_match(self):
        from pilot.server import ROOT,App
        source=(ROOT/'dist/app.js').read_text()
        self.assertIn("s.version!=='"+__version__+"'",source)
        self.assertNotIn('Expected 0.4.0',source)
        self.assertIn("version='"+__version__+"'",(ROOT/'pilot/server.py').read_text())


if __name__=='__main__':unittest.main()
