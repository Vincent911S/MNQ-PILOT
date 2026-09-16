import shutil
from contextlib import closing
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from pilot.domain import Config, Print, stamp
from pilot.sessions import paper_config
from pilot.market import Market
from pilot.server import App, ROOT

class SessionTests(unittest.TestCase):
    def test_hawaii_evening_and_cross_midnight(self):
        for mode in ['all','asia']:
            cfg=paper_config(Config(),mode)
            for instant in ['2026-09-09T16:43:00-10:00','2026-09-10T00:43:00-04:00']:
                self.assertTrue(cfg.entry_allowed(stamp(instant)))
                self.assertFalse(cfg.must_flatten(stamp(instant)))
        self.assertFalse(Config().entry_allowed(stamp('2026-09-09T16:43:00-10:00')))

    def test_weekend_and_daily_cutoff(self):
        cfg=paper_config(Config(),'all')
        for instant in ['2026-09-11T18:30:00-04:00','2026-09-12T12:00:00-04:00','2026-09-13T17:59:00-04:00','2026-09-10T15:55:00-04:00','2026-09-10T17:59:00-04:00']:
            self.assertTrue(cfg.must_flatten(stamp(instant)),instant)
        for instant in ['2026-09-13T18:00:00-04:00','2026-09-10T18:00:00-04:00']:
            self.assertTrue(cfg.entry_allowed(stamp(instant)),instant)

    def test_session_ends_flatten_and_london_dst(self):
        asia=paper_config(Config(),'asia')
        self.assertTrue(asia.must_flatten(stamp('2026-09-10T02:00:00-04:00')))
        london=paper_config(Config(),'london')
        for date,offset in [('2026-09-10','+01:00'),('2026-11-10','+00:00')]:
            self.assertFalse(london.entry_allowed(stamp(f'{date}T07:59:00{offset}')))
            self.assertTrue(london.entry_allowed(stamp(f'{date}T08:00:00{offset}')))
            self.assertTrue(london.must_flatten(stamp(f'{date}T16:00:00{offset}')))

    def test_holidays_early_close_and_blackouts(self):
        cfg=Config(closed_dates=['2026-09-10'])
        self.assertFalse(paper_config(cfg,'all').entry_allowed(stamp('2026-09-09T20:00:00-04:00')))
        cfg=Config(early_closes={'2026-09-10':'12:55'})
        self.assertTrue(paper_config(cfg,'all').must_flatten(stamp('2026-09-10T12:55:00-04:00')))
        cfg=Config(blackouts=[{'start':'2026-09-10T01:00:00Z','end':'2026-09-10T02:00:00Z'}])
        self.assertFalse(paper_config(cfg,'all').entry_allowed(stamp('2026-09-10T01:30:00Z')))

    def test_overnight_vwap_warmup_and_reset(self):
        m=Market(paper_config(Config(),'all'))
        start=stamp('2026-09-09T23:55:00-04:00')
        for i in range(11):m.update(Print(start+timedelta(minutes=i),20000+i*.25,2,1))
        self.assertTrue(m.snapshot()['ready'])
        self.assertEqual(m.volume,22)
        self.assertEqual(m.vwap,20001.25)
        m.update(Print(stamp('2026-09-10T18:00:00-04:00'),21000,3,1))
        self.assertEqual(m.volume,3)
        self.assertEqual(m.vwap,21000)
        self.assertFalse(m.snapshot()['ready'])

    def test_session_switch_preserves_risk_and_account(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copy(ROOT/'config.json',root/'config.json')
            with closing(App(root)) as app:
                app.change_source('shadow')
                app.engine.day_locked=True;app.engine.loss_count=2;app.engine.save()
                app.action('/api/session-mode',{'session':'all'})
                self.assertFalse(app.engine.day_locked)
                self.assertEqual(app.engine.loss_count,0)
                self.assertTrue(app.engine.independent_trials)
                app.action('/api/session-mode',{'session':'ny'})
                self.assertTrue(app.engine.day_locked)
                self.assertEqual(app.engine.loss_count,2)
                self.assertFalse(app.engine.independent_trials)
                self.assertEqual(app.engine.cfg.max_trade_risk,200)
                self.assertEqual(app.engine.cfg.bot_daily_loss,400)
                self.assertNotIn('paper_session',Config.load(root/'config.json').__dict__)
                app.engine.armed=True
                with self.assertRaises(ValueError):app.action('/api/session-mode',{'session':'asia'})
                app.engine.armed=False
                with self.assertRaises(ValueError):app.action('/api/session-mode',{'session':'bad'})
                app.engine.position={'remaining':2}
                with self.assertRaises(ValueError):app.action('/api/session-mode',{'session':'ny'})

    def test_live_ticks_reach_algorithm_overnight_without_broker_orders(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copy(ROOT/'config.json',root/'config.json')
            with closing(App(root)) as app:
                app.action('/api/session-mode',{'session':'all','strategy':'continuation'});app.change_source('shadow')
                app.engine.armed=True
                start=stamp('2026-09-09T22:43:00-04:00')
                with patch('pilot.server.datetime') as clock, patch.object(app.engine.market,'signal',return_value=None) as signal:
                    for i in range(12):
                        ts=start+timedelta(minutes=i);clock.now.return_value=ts
                        app.receive(Print(ts,20000+i*.25,2,1))
                    self.assertTrue(app.engine.market.snapshot()['ready'])
                    self.assertGreater(signal.call_count,0)
                    self.assertEqual(app.engine.last_reason,'Scanning completed bars for a qualified setup')
                    self.assertFalse(app.engine.cfg.must_flatten(ts))

if __name__=='__main__':unittest.main()
