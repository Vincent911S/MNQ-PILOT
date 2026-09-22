import csv,shutil,tempfile,unittest
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
from pilot.domain import Config,Print,stamp
from pilot.sessions import paper_config
from pilot.market import Market,Bar
from pilot.backfill import prepare_history,seed_market,area
from pilot.server import App,ROOT

SEAM=stamp('2026-09-15T14:31:00Z')
def bar(ts,price=23000,volume=100):return Bar(ts.isoformat(),price,price+2,price-1,price+1,volume)
def recent():return [bar(SEAM-timedelta(minutes=i)) for i in range(20,0,-1)]

class HistoryMathTests(unittest.TestCase):
    def seeded(self,rows=None):
        m=Market(paper_config(Config(),'all','scalp'));seed_market(m,prepare_history(rows or recent(),SEAM));return m
    def test_completed_bars_warm_indicators_without_fake_orderflow(self):
        m=self.seeded();self.assertTrue(m.snapshot()['ready']);self.assertEqual(m.volume,2000)
        self.assertAlmostEqual(m.vwap,23000+2/3)
        self.assertFalse(m.footprint);self.assertTrue(all(b.classified==0 for b in m.bars))
        self.assertIsNone(m.current)
        self.assertAlmostEqual(sum(m.profile.values()),2000)
    def test_handoff_adds_live_volume_once_and_preserves_closed_bars(self):
        m=self.seeded();m.update(Print(SEAM,23010,7,1))
        self.assertEqual(m.volume,2007);self.assertEqual(len(m.bars),20)
        self.assertAlmostEqual(m.vwap,((23000+2/3)*2000+23010*7)/2007)
        self.assertEqual(m.current.volume,7);self.assertEqual(m.current.classified,7)
    def test_previous_day_and_week_use_futures_trading_dates(self):
        rows=[bar(stamp('2026-09-11T14:00:00Z'),22000),bar(stamp('2026-09-13T22:00:00Z'),22500)]+recent()
        m=self.seeded(rows);h=m.historical_levels
        self.assertEqual(h['previous_week']['days_available'],['2026-09-11'])
        self.assertEqual(h['previous_day']['days_available'],['2026-09-14'])
        self.assertEqual(h['week_to_date']['days_available'],['2026-09-14','2026-09-15'])
        self.assertIn(h['previous_day']['levels']['poc'],m.levels())
        self.assertIn(h['previous_week']['levels']['poc'],m.levels())
        self.assertLess(h['previous_week']['levels']['vah'],h['previous_day']['levels']['val'])
    def test_missing_tail_or_duplicate_history_rejected(self):
        for rows in (recent()[:-1],recent()+recent()[-1:],recent()+[bar(SEAM)]):
            with self.assertRaises(ValueError):prepare_history(rows,SEAM)
    def test_gap_only_warms_contiguous_tail(self):
        m=self.seeded(recent()[:10]+recent()[-2:]);self.assertEqual(len(m.bars),2);self.assertFalse(m.snapshot()['ready'])
    def test_new_session_resets_vwap_and_retains_prior_levels(self):
        m=self.seeded();m.update(Print(stamp('2026-09-15T22:00:00Z'),24000,4,1))
        self.assertEqual(m.vwap,24000);self.assertEqual(m.volume,4)
        self.assertEqual(m.historical_levels['previous_day']['days_available'],['2026-09-15'])
        self.assertFalse(m.snapshot()['ready'])
    def test_all_research_variants_receive_same_history_and_independent_budgets(self):
        from pilot.adaptive import AdaptiveLab
        with tempfile.TemporaryDirectory() as root:
            lab=AdaptiveLab(Path(root),Config(),'all','MNQ',prepare_history(recent(),SEAM))
            try:
                self.assertEqual(len(lab.engines),14)
                self.assertTrue(all(e.independent_trials and e.market.snapshot()['ready'] for e in lab.engines.values()))
                engines=list(lab.engines.values());engines[0].market.profile[23000]+=123
                self.assertNotEqual(engines[0].market.profile[23000],engines[1].market.profile[23000])
                self.assertTrue(all(not e.journal.trades() for e in lab.engines.values()))
            finally:lab.close()
    def test_zero_volume_and_value_area(self):
        self.assertEqual(area({1:10,2:80,3:10}),{'poc':2,'val':2,'vah':2})
        m=self.seeded([bar(SEAM-timedelta(minutes=i),volume=0) for i in range(20,0,-1)])
        self.assertIsNone(m.vwap);self.assertFalse(m.snapshot()['ready'])

class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        shutil.copy(ROOT/'config.json',self.root/'config.json');self.app=App(self.root)
        self.addCleanup(self.app.close)
        self.addCleanup(self.app.stop)
        self.app.paper_session='all';self.app.adaptive_enabled=False;self.app.change_source('shadow')
    def run_loader(self,gap=False,late=False,unavailable=False,seam=SEAM,epoch=False,tail_empty=False):
        a=self.app;cutoff=seam-timedelta(minutes=1);calls=[]
        with patch('pilot.server.datetime') as clock,patch('pilot.server.HistoryCancellation.wait',return_value=False):
            clock.now.return_value=cutoff+timedelta(seconds=10)
            def download(client,contract,start,end,path,cancel,progress):
                calls.append((start,end))
                if end<=cutoff:
                    ts=seam if late else cutoff+timedelta(seconds=10);clock.now.return_value=ts
                    a.receive(Print(ts,23002,9))
                    if gap:a.pause_data('Test disconnect')
                    if unavailable:raise ValueError('History unavailable')
                    rows=[bar(cutoff-timedelta(minutes=i)) for i in range(20,0,-1)]
                else:
                    if tail_empty and sum(right==seam for left,right in calls)==1:
                        from pilot.historical import EmptyDatasetError
                        raise EmptyDatasetError('Dataset contains no rows')
                    clock.now.return_value=seam+timedelta(seconds=1)
                    a.receive(Print(seam+timedelta(seconds=1),23010,7,1));rows=[bar(cutoff)]
                with path.open('w',newline='') as f:
                    w=csv.writer(f);w.writerow(['timestamp','open','high','low','close','volume'])
                    for b in rows:
                        if start<=stamp(b.timestamp)<end:w.writerow([b.timestamp,b.open,b.high,b.low,b.close,b.volume])
            with patch('pilot.historical.download_bars',side_effect=download):
                if epoch:
                    a.client=object();a.contract={'id':'MNQ'}
                    a.transport_epoch(a.client,a.contract)
                else:a.begin_history(object(),{'id':'MNQ'})
                a.history_thread.join(5)
                self.assertFalse(a.history_thread.is_alive())
        return calls
    def test_delayed_tail_publication_preserves_handoff_without_duplicate_volume(self):
        calls=self.run_loader(tail_empty=True)
        self.assertEqual(calls[-1],calls[-2])
        self.assertEqual(self.app.history_diagnostic['stage'],'complete')
        self.assertEqual(self.app.engine.market.current.volume,7)
        self.assertFalse(self.app.engine.armed)
        self.assertEqual(self.app.journal.trades(),[])
    def test_reconnect_reseeds_flat_market_and_preserves_existing_recovery_gate(self):
        self.run_loader(epoch=True);a=self.app;old=a.connection_id
        a.transport_disconnected('socket lost')
        self.run_loader(seam=SEAM+timedelta(minutes=2),epoch=True)
        self.assertNotEqual(a.connection_id,old)
        self.assertTrue(a.engine.market.history_seeded)
        self.assertFalse(a.bootstrap);self.assertFalse(a.history_retry)
        self.assertFalse(a.engine.armed);self.assertTrue(a.engine.data_paused)
        self.assertEqual(a.engine.market.current.volume,7)
        self.assertEqual(a.journal.trades(),[])
        self.assertEqual(a.history_quality['requested_end_exclusive'],(SEAM+timedelta(minutes=2)).isoformat())
    def test_bootstrap_deduplicates_overlap_and_never_trades_past_candles(self):
        calls=self.run_loader();m=self.app.engine.market
        self.assertEqual(calls[0][1]-calls[0][0],timedelta(days=14))
        self.assertTrue(m.history_seeded);self.assertTrue(m.snapshot()['ready'])
        self.assertEqual(m.volume,2107);self.assertEqual(m.current.volume,7)
        self.assertFalse(self.app.bootstrap);self.assertFalse(self.app.engine.armed)
        self.assertEqual(self.app.journal.trades(),[]);self.assertEqual(self.app.journal.decisions(),[])
        self.assertEqual(len(list((self.root/'data'/'history'/'v1').glob('*.json'))),1)
        self.assertEqual(self.app.history_quality['session_coverage'],'unverified')
        self.assertEqual(self.app.history_quality['contiguous_tail_minutes'],21)
        self.assertEqual(self.app.history_quality['retrieval_plan']['policy'],'coverage-history-v1')
        self.assertFalse(self.app.history_quality['retrieval_plan']['controls_trading'])
    def test_row_budget_failure_preserves_diagnostic_evidence_and_disarms(self):
        from pilot.history_plan import plan_history,HistoryLimits
        def limited(cfg,contract,cutoff,calendar):
            return plan_history(cfg,contract,cutoff,calendar,HistoryLimits(rows=10))
        with patch('pilot.server.plan_history',side_effect=limited):self.run_loader()
        self.assertFalse(self.app.engine.armed)
        self.assertFalse(self.app.engine.market.history_seeded)
        self.assertFalse(self.app.bootstrap)
        self.assertEqual(self.app.history_quality['retrieval_status'],'budget_exhausted')
        self.assertEqual(self.app.history_quality['reason'],'ROW_BUDGET')
        self.assertFalse(list((self.root/'data'/'history').rglob('*.json')))
        self.assertEqual(self.app.journal.trades(),[])
    def test_late_subscription_or_gap_falls_back_to_observed_live_data(self):
        self.run_loader(late=True);self.assertFalse(self.app.engine.market.history_seeded)
        self.assertIn('unavailable',self.app.history_status)
        self.assertEqual(self.app.engine.market.volume,16)
    def test_cached_startup_reuses_rows_and_preserves_handoff_features(self):
        self.run_loader()
        original=self.app.engine.market.snapshot()
        self.app.stop();self.app.change_source('shadow')
        cutoff=SEAM-timedelta(minutes=1);calls=[]
        available=[bar(cutoff-timedelta(minutes=i)) for i in range(20,0,-1)]+[bar(cutoff)]
        with patch('pilot.server.datetime') as clock,patch('pilot.server.HistoryCancellation.wait',return_value=False):
            clock.now.return_value=cutoff+timedelta(seconds=10)
            def download(client,contract,start,end,path,cancel,progress):
                calls.append((start,end))
                if end<=cutoff:
                    self.app.receive(Print(cutoff+timedelta(seconds=10),23002,9))
                else:
                    clock.now.return_value=SEAM+timedelta(seconds=1)
                    self.app.receive(Print(SEAM+timedelta(seconds=1),23010,7,1))
                with path.open('w',newline='') as f:
                    w=csv.writer(f);w.writerow(['timestamp','open','high','low','close','volume'])
                    for b in available:
                        if start<=stamp(b.timestamp)<end:w.writerow([b.timestamp,b.open,b.high,b.low,b.close,b.volume])
            with patch('pilot.historical.download_bars',side_effect=download):
                self.app.begin_history(object(),{'id':'MNQ'});self.app.history_thread.join(5)
                self.assertFalse(self.app.history_thread.is_alive())
        self.assertEqual(calls,[(cutoff-timedelta(days=14),cutoff-timedelta(minutes=20)),(cutoff,SEAM)])
        self.assertEqual(self.app.history_quality['cache_reused_bars'],20)
        self.assertEqual(self.app.engine.market.snapshot(),original)
        self.assertEqual(self.app.journal.decisions(),[])
        self.assertFalse(self.app.engine.armed)
    def test_disconnect_during_backfill_does_not_claim_complete_history(self):
        self.run_loader(gap=True);self.assertFalse(self.app.engine.market.history_seeded)
        self.assertTrue(self.app.engine.data_paused)
    def test_history_failure_falls_back_without_blocking_the_feed(self):
        self.run_loader(unavailable=True);self.assertFalse(self.app.bootstrap)
        self.assertFalse(self.app.engine.market.history_seeded);self.assertEqual(self.app.engine.market.volume,9)
    def test_cache_write_failure_does_not_discard_valid_history(self):
        with patch('pilot.server.HistoryCache.save',side_effect=PermissionError('test read-only cache')):
            self.run_loader()
        self.assertTrue(self.app.engine.market.history_seeded)
        self.assertFalse(self.app.history_quality['cache_saved'])
    def test_arming_and_mode_changes_blocked_during_handoff(self):
        self.app.bootstrap=True
        for path,body in [('/api/arm',{}),('/api/session-mode',{'session':'ny'}),('/api/adaptive',{'enabled':True})]:
            with self.assertRaises(ValueError):self.app.action(path,body)
    def test_recovered_position_is_not_replaced_by_backfill(self):
        self.app.engine.position={'remaining':1};m=self.app.engine.market
        self.app.begin_history(object(),{'id':'MNQ'})
        self.assertIs(self.app.engine.market,m);self.assertFalse(self.app.bootstrap)
        self.assertIn('Recovered position',self.app.history_status)
        self.app.engine.position=None

if __name__=='__main__':unittest.main()
