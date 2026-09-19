"""Display history must survive a rejected trading handoff without seeding it."""
import csv,unittest
from datetime import timedelta
from unittest.mock import patch
import test_history_startup as fixtures
from test_history_startup import SEAM, bar
from pilot.domain import Print


class ChartHistoryTests(unittest.TestCase):
    setUp=fixtures.StartupTests.setUp
    def test_empty_tail_keeps_validated_display_history_only(self):
        a=self.app;cutoff=SEAM-timedelta(minutes=1)
        def download(client,contract,start,end,path,cancel,progress):
            rows=[bar(cutoff-timedelta(minutes=2))] if end<=cutoff else []
            with path.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['timestamp','open','high','low','close','volume'])
                for b in rows:w.writerow([b.timestamp,b.open,b.high,b.low,b.close,b.volume])
            if not rows:raise ValueError('Dataset contains no rows')
        with patch('pilot.server.datetime') as clock,patch('pilot.server.HistoryCancellation.wait',return_value=False),patch('pilot.historical.download_bars',side_effect=download):
            clock.now.return_value=cutoff+timedelta(seconds=10)
            a.begin_history(object(),{'id':'MNQ'})
            a.history_thread.join(5)
        self.assertFalse(a.history_thread.is_alive())
        s=a.snapshot()
        self.assertFalse(s['market']['history_seeded'])
        self.assertEqual(s['market']['bars'],[])
        self.assertEqual(len(s['chart']['bars']),1)
        self.assertEqual(s['chart']['bars'][0]['timestamp'],(cutoff-timedelta(minutes=2)).isoformat())
        self.assertEqual(s['history_diagnostic']['failed_stage'],'tail_download')
        self.assertFalse(s['armed'])
        self.assertEqual(a.journal.trades(),[])

    def test_live_candles_replace_overlap_without_filling_missing_minutes(self):
        a=self.app
        from dataclasses import asdict
        a.chart_history=[asdict(bar(SEAM+timedelta(minutes=i))) for i in range(-2,4)]
        a.engine.market.update(Print(SEAM,23010,7,1))
        a.engine.market.update(Print(SEAM+timedelta(minutes=2),23012,3,1))
        s=a.snapshot();bars=s['chart']['bars']
        self.assertEqual([b['timestamp'] for b in bars],[(SEAM+timedelta(minutes=i)).isoformat() for i in (-2,-1,0,2)])
        self.assertEqual(bars[-2]['volume'],7)
        self.assertEqual(bars[-1]['volume'],3)
        self.assertFalse(s['market']['history_seeded'])
        self.assertFalse(s['chart']['controls_trading'])

    def test_successful_handoff_keeps_one_copy_of_each_minute(self):
        fixtures.StartupTests.run_loader(self)
        s=self.app.snapshot()
        self.assertEqual(s['chart']['bars'],s['market']['bars'])
        self.assertEqual(s['history_diagnostic']['stage'],'complete')
        self.assertEqual(len({b['timestamp'] for b in s['chart']['bars']}),len(s['chart']['bars']))

    def test_source_change_clears_display_history_and_diagnostics(self):
        self.app.chart_history=[{'timestamp':SEAM.isoformat()}]
        self.app.history_diagnostic={'stage':'failed'}
        self.app.change_source('demo')
        self.assertEqual(self.app.snapshot()['chart']['bars'],[])
        self.assertIsNone(self.app.history_diagnostic)
