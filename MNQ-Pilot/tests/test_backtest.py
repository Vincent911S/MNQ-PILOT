import csv,json,shutil,tempfile,threading,unittest
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
from pilot.domain import Config,Print,stamp,Signal,plan_trade_checked
from pilot.sessions import paper_config
from pilot.market import Bar
from pilot.journal import Journal
from pilot.backtest import CandleEngine,run_backtest,candidate_gate,summarize
from pilot.historical import inspect_dataset,download_bars,read_bars
from pilot.backtest_jobs import BacktestJobs
from pilot.research import FEATURES
from pilot.server import App,ROOT
from test_scalps import BASE,FIXTURES

def write_fixture(path):
    with path.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['timestamp','open','high','low','close','volume'])
        for i,row in enumerate(FIXTURES['pullback']+[(111,125,110.75,122,100)]*4):
            w.writerow([(BASE+timedelta(minutes=i)).isoformat(),*[23000+x for x in row[:4]],row[4]])

def positioned(side=1):
    cfg=paper_config(Config(),'all','scalp');e=CandleEngine(cfg,Journal(':memory:'),'backtest_bars');e.armed=True
    e.rollover(Print(BASE,23000,1))
    s=Signal('EMA pullback scalp',side,23000,23000-side*10,.7,[0]*7,[],'fixture',BASE.isoformat(),kind='scalp',target=23000+side*18,max_hold_seconds=180)
    plan,_=plan_trade_checked(s,cfg,0,-2000,0);e.fill_entry(plan,Print(BASE,23000,1))
    return e

class CandleTests(unittest.TestCase):
    def test_stop_wins_when_both_levels_cross_long_and_short(self):
        for side in (1,-1):
            e=positioned(side);e.manage_bar(Bar(BASE.isoformat(),23000,23030,22970,23000,100))
            t=e.journal.trades()[0]
            self.assertEqual(t['fills'][0]['reason'],'Stop loss')
            self.assertEqual(t['fills'][0]['price'],23000-side*10.5)
            self.assertLess(t['net'],0)

    def test_stop_gap_uses_open_not_stop_price(self):
        e=positioned();e.manage_bar(Bar(BASE.isoformat(),22970,22975,22960,22972,100))
        self.assertEqual(e.journal.trades()[0]['fills'][0]['price'],22969.5)

    def test_limit_requires_trade_through_not_touch(self):
        e=positioned();e.manage_bar(Bar(BASE.isoformat(),23000,23018,22999,23017,100));self.assertIsNotNone(e.position)
        e.manage_bar(Bar((BASE+timedelta(minutes=1)).isoformat(),23017,23018.25,23016,23018,100))
        self.assertEqual(e.journal.trades()[0]['fills'][0]['price'],23018)

    def test_no_timer_and_target_after_three_minutes(self):
        e=positioned();e.manage_bar(Bar((BASE+timedelta(minutes=3)).isoformat(),23001,23005,22999,23002,100))
        self.assertIsNotNone(e.position)
        e.manage_bar(Bar((BASE+timedelta(minutes=12)).isoformat(),23002,23018.25,23000,23018,100))
        self.assertEqual(e.journal.trades()[0]['fills'][0]['reason'],'Scalp TP')

    def test_future_bar_is_unseen_at_entry(self):
        e=positioned();e.position=None;e.balance=0;e.last_entry_time=None
        e.pending=plan_trade_checked(Signal('EMA pullback scalp',1,23000,22990,.7,[0]*7,[],'fixture',BASE.isoformat(),kind='scalp',target=23018,max_hold_seconds=180),e.cfg,0,-2000,0)[0]
        observed=[]
        original=e.fill_scalp
        def fill(plan,mark):observed.append((len(e.market.bars),e.market.atr,mark.price));original(plan,mark)
        with patch.object(e,'fill_scalp',side_effect=fill):e.on_bar(Bar(BASE.isoformat(),23000,25000,21000,24000,1000))
        self.assertEqual(observed,[(0,5.0,23000)])

    def test_missing_next_bar_cancels_pending(self):
        e=positioned();plan=dict(e.position);e.position=None;e.balance=0;e.pending=plan
        e.on_bar(Bar((BASE+timedelta(minutes=2)).isoformat(),23000,23005,22999,23002,100))
        self.assertIsNone(e.position);self.assertIsNone(e.pending)

    def test_bar_vwap_uses_hlc3_without_classified_volume(self):
        e=positioned();b=Bar(BASE.isoformat(),23000,23006,22997,23003,10)
        e.market.append_bar(b)
        self.assertEqual(e.market.vwap,23002)
        self.assertEqual(e.market.bars[-1].classified,0);self.assertFalse(e.market.profile)

class BacktestDataTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.path=self.root/'bars.csv';write_fixture(self.path)
    def tearDown(self):self.temp.cleanup()
    def test_repeatable_results_and_cost_accounting(self):
        meta=inspect_dataset(self.path,'bars');cfg=paper_config(Config(),'all','scalp')
        first=run_backtest(self.path,meta,cfg,'ema',threading.Event(),lambda *x:None)
        second=run_backtest(self.path,meta,cfg,'ema',threading.Event(),lambda *x:None)
        self.assertEqual(first['metrics'],second['metrics']);self.assertGreater(first['metrics']['trades'],0)
        self.assertAlmostEqual(first['metrics']['net'],first['metrics']['gross']-first['metrics']['fees'])
        self.assertTrue(all(t['source']=='backtest_bars' for t in first['trades']))
    def test_candle_rejects_unsupported_orderflow_continuation(self):
        with self.assertRaises(ValueError):run_backtest(self.path,inspect_dataset(self.path,'bars'),paper_config(Config(),'all'),'continuation',threading.Event(),lambda *x:None)
    def test_cancel_before_replay(self):
        cancel=threading.Event();cancel.set()
        with self.assertRaises(InterruptedError):run_backtest(self.path,inspect_dataset(self.path,'bars'),paper_config(Config(),'all'),'ema',cancel,lambda *x:None)
    def test_csv_rejects_naive_duplicate_and_non_tick_prices(self):
        valid=self.path.read_text()
        for broken in [valid.replace('+00:00',''),valid.replace('23100,','23100.1,'),valid+valid.splitlines()[1]+'\n']:
            self.path.write_text(broken)
            with self.assertRaises(ValueError):inspect_dataset(self.path,'bars')
    def test_dataset_hash_identifies_repeated_input(self):
        a=inspect_dataset(self.path,'bars');b=inspect_dataset(self.path,'bars');self.assertEqual(a['sha256'],b['sha256'])

class HistoricalTests(unittest.TestCase):
    def test_download_windows_sort_deduplicate_and_continue_after_empty(self):
        start=stamp('2026-09-07T00:00:00Z');calls=[]
        class Client:
            def call(self,route,body):
                calls.append((route,body));ts=stamp(body['startTime'])
                if len(calls)==1:return {'bars':[]}
                b={'t':ts.isoformat(),'o':23000,'h':23002,'l':22999,'c':23001,'v':10}
                later={**b,'t':(ts+timedelta(minutes=1)).isoformat()}
                return {'bars':[later,b,b]}
        cancel=threading.Event()
        with tempfile.TemporaryDirectory() as d,patch.object(cancel,'wait',return_value=False):
            path=Path(d)/'history.csv'
            meta=download_bars(Client(),{'id':'MNQ'},start,start+timedelta(days=2),path,cancel,lambda *x:None)
            self.assertEqual(len(calls),2);self.assertEqual(meta['rows'],2)
            self.assertEqual(calls[0][1]['unit'],2);self.assertFalse(calls[0][1]['includePartialBar'])
            self.assertEqual(meta['start'],(start+timedelta(days=1)).isoformat())
    def test_conflicting_duplicate_bars_fail(self):
        class Client:
            def call(self,*args):
                b={'t':'2026-09-07T00:00:00Z','o':23000,'h':23002,'l':22999,'c':23001,'v':10}
                return {'bars':[b,{**b,'v':11}]}
        with tempfile.TemporaryDirectory() as d,self.assertRaises(ValueError):
            download_bars(Client(),{'id':'MNQ'},'2026-09-07T00:00:00Z','2026-09-08T00:00:00Z',Path(d)/'h.csv',threading.Event(),lambda *x:None)

class JobTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.jobs=BacktestJobs(self.root)
        self.addCleanup(self.temp.cleanup)
        self.path=self.root/'input.csv';write_fixture(self.path)
    def join(self):
        self.jobs.thread.join(10);self.assertFalse(self.jobs.thread.is_alive());self.assertEqual(self.jobs.job['status'],'complete',self.jobs.job)
    def imported(self):
        self.jobs.import_csv({'kind':'bars','csv':self.path.read_text(),'name':'input.csv'});self.join();return self.jobs.job['dataset_id']
    def test_comparison_persists_independent_reports_and_preserves_config(self):
        identity=self.imported();cfg=Config();before=cfg.max_trades_per_day
        self.jobs.run({'dataset':identity,'model':'compare','session':'all','settings':{'max_trades_per_day':10}},cfg);self.join()
        r=self.jobs.report(self.jobs.job['report_id'])
        self.assertEqual(len(r['results']),4);self.assertEqual(cfg.max_trades_per_day,before)
        self.assertTrue(all(x['settings']['starting_balance']==0 for x in r['results']))
        self.assertEqual(len(BacktestJobs(self.root).snapshot()['reports']),1)
        self.assertEqual(len(self.jobs.snapshot()['datasets']),1)
    def test_modified_dataset_refused(self):
        identity=self.imported();meta,path=self.jobs.dataset(identity);path.write_text(path.read_text().replace('23100','23101'))
        self.jobs.run({'dataset':identity,'model':'ema','session':'all'},Config());self.jobs.thread.join(10)
        self.assertEqual(self.jobs.job['status'],'failed');self.assertFalse(list(self.jobs.folder.glob('*.report.json')))
    def test_path_traversal_refused(self):
        with self.assertRaises(ValueError):self.jobs.report('../../config')
    def test_no_recording_has_actionable_error(self):
        with self.assertRaisesRegex(ValueError,'Windows PC'):self.jobs.recorded()
    def test_active_feed_blocks_backtest_mutations(self):
        shutil.copy(ROOT/'config.json',self.root/'config.json');app=App(self.root);app.engine.armed=True
        self.addCleanup(app.close)
        with self.assertRaisesRegex(ValueError,'stop the feed'):app.action('/api/backtest/recorded',{})
    def test_bars_cannot_train_candidate(self):
        identity=self.imported();self.jobs.run({'dataset':identity,'model':'ema','session':'all'},Config());self.join()
        with self.assertRaisesRegex(ValueError,'tick replay'):self.jobs.train({'report':self.jobs.job['report_id'],'model':'ema'})

class CandidateTests(unittest.TestCase):
    def report(self):return {'threshold':.6,'model':{'features':FEATURES,'weights':[0]*8,'means':[0]*7,'scales':[1]*7},'partitions':{'train_days':['2026-08-01'],'validation_days':['2026-08-02'],'test_days':['2026-08-03']}}
    def test_overlap_rejected_and_later_data_allowed(self):
        with self.assertRaises(ValueError):candidate_gate(self.report(),'2026-08-03T23:00:00Z')
        gate=candidate_gate(self.report(),'2026-08-04T00:00:00Z')
        s=Signal('test',1,23000,22990,.7,[0]*7,[],'','2026-08-04T00:00:00Z')
        self.assertIn('filtered',gate(s))
    def test_invalid_scales_rejected(self):
        r=self.report();r['model']['scales'][0]=0
        with self.assertRaises(ValueError):candidate_gate(r,'2026-08-04T00:00:00Z')

if __name__=='__main__':unittest.main()
