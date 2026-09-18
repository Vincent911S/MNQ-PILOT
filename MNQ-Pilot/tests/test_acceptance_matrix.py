"""Synthetic calendar and adaptive-selection acceptance at the live/replay boundary."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilot.adaptive import REGISTRY
from pilot.coverage_calendar import CoverageCalendar
from pilot.domain import stamp, tick_round
from pilot.market_data import TradeEvent
from pilot.replay_bundle import BundleCapture, replay_bundle
from pilot.server import App, ROOT
from test_scalps import FIXTURES
from test_calendar_policy import policy


@contextmanager
def captured(session='all', calendar=None):
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);shutil.copy(ROOT/'config.json',root/'config.json')
        app=App(root);app.paper_session=session;app.paper_strategy='scalp';app.adaptive_enabled=False
        app.change_source('shadow');app.contract={'id':'MNQ-synthetic','name':'Synthetic'};app.client=object()
        try:
            if calendar:
                with patch('pilot.replay_bundle.default_calendar',return_value=calendar):
                    app.replay_capture=BundleCapture(app.engine,app.contract['id'])
            else:app.replay_capture=BundleCapture(app.engine,app.contract['id'])
            with patch('pilot.server.datetime') as clock,patch.object(app,'begin_history'):
                clock.now.return_value=stamp('2026-01-01T00:00:00Z')
                app.transport_epoch(app.client,app.contract)
                def deliver(t,price=23000):
                    clock.now.return_value=t;app.receipt_sequence+=1
                    app.receive_event(TradeEvent(app.contract['id'],app.connection_id,app.receipt_sequence,t,t,price,10))
                yield app,deliver
        finally:
            app.stop();app.close()


def finish(case,app):
    app.stop();document=app.replay_document();result=replay_bundle(document)
    case.assertTrue(result['parity'])
    return document,result['outcome']


def window(deliver,start):
    for seconds in range(122):deliver(start+timedelta(seconds=seconds),23000+(seconds%3)*.25)


class CalendarReplayAcceptance(unittest.TestCase):
    def test_evidence_backed_synthetic_early_close_replays_with_calendar_identity(self):
        calendar=CoverageCalendar(policy({'2026-09-15':[['-1 18:00','0 13:00']]}))
        with captured(calendar=calendar) as (app,deliver):
            start=stamp('2026-09-15T12:59:00-04:00');window(deliver,start)
            document,state=finish(self,app)
            self.assertTrue(calendar.evidence_required)
            self.assertEqual(document['payload']['header']['calendar'],calendar.spec)
            self.assertEqual(state['readiness']['calendar_sha256'],calendar.digest)
            feature=state['readiness']['features']['session_vwap']
            self.assertEqual(feature['status'],'invalid')
            self.assertIn('OBSERVATION_OUTSIDE_SCHEDULE',feature['reasons'])

    def test_us_spring_dst_preserves_session_open_in_utc_and_ready_coverage(self):
        for local,expected in [('2026-03-05T18:00:00-05:00','2026-03-05T23:00:00+00:00'),
                               ('2026-03-08T18:00:00-04:00','2026-03-08T22:00:00+00:00')]:
            with self.subTest(local=local),captured() as (app,deliver):
                window(deliver,stamp(local))
                self.assertEqual(app.engine.market.anchor.isoformat(),expected)
                _,state=finish(self,app)
                self.assertEqual(state['readiness']['features']['session_vwap']['status'],'ready')
                self.assertEqual(state['readiness']['features']['session_vwap']['required_minutes'],2)

    def test_us_fall_dst_preserves_session_open_in_utc_and_ready_coverage(self):
        for local,expected in [('2026-10-29T18:00:00-04:00','2026-10-29T22:00:00+00:00'),
                               ('2026-11-01T18:00:00-05:00','2026-11-01T23:00:00+00:00')]:
            with self.subTest(local=local),captured() as (app,deliver):
                window(deliver,stamp(local));self.assertEqual(app.engine.market.anchor.isoformat(),expected)
                _,state=finish(self,app)
                self.assertEqual(state['readiness']['features']['session_vwap']['status'],'ready')

    def test_london_us_uk_dst_mismatch_weeks_use_london_anchor(self):
        for utc in ('2026-03-16T08:00:00Z','2026-03-30T07:00:00Z',
                    '2026-10-19T07:00:00Z','2026-10-26T08:00:00Z'):
            with self.subTest(utc=utc),captured('london') as (app,deliver):
                start=stamp(utc);window(deliver,start)
                self.assertEqual(app.engine.market.anchor,start)
                self.assertTrue(app.engine.cfg.entry_allowed(start))
                _,state=finish(self,app)
                self.assertEqual(state['readiness']['features']['session_vwap']['status'],'ready')

    def test_session_rollover_resets_current_volume_without_reusing_prior_anchor(self):
        with captured() as (app,deliver):
            deliver(stamp('2026-09-15T16:59:59-04:00'),23100)
            start=stamp('2026-09-15T18:00:00-04:00');window(deliver,start)
            self.assertEqual(app.engine.day,'2026-09-16')
            self.assertEqual(app.engine.market.volume,1220)
            self.assertEqual(app.engine.market.anchor,start)
            _,state=finish(self,app)
            self.assertEqual(state['readiness']['features']['current_profile']['status'],'ready')

    def test_weekend_reopen_does_not_invent_previous_day_coverage(self):
        with captured() as (app,deliver):
            deliver(stamp('2026-09-11T16:59:59-04:00'),23100)
            window(deliver,stamp('2026-09-13T18:00:00-04:00'))
            self.assertEqual(app.engine.day,'2026-09-14')
            _,state=finish(self,app)
            self.assertEqual(state['readiness']['features']['session_vwap']['status'],'ready')
            self.assertNotEqual(state['readiness']['features']['previous_day_poc']['status'],'ready')

    def test_missing_minute_stays_invalid_in_live_and_replay(self):
        with captured() as (app,deliver):
            start=stamp('2026-09-14T18:00:00-04:00')
            for seconds in list(range(60))+list(range(120,182)):deliver(start+timedelta(seconds=seconds))
            _,state=finish(self,app)
            feature=state['readiness']['features']['session_vwap']
            self.assertEqual(feature['status'],'invalid')
            self.assertIn('MISSING_MARKET_INTERVAL',feature['reasons'])

    def test_unverified_holiday_stays_unavailable(self):
        with captured() as (app,deliver):
            window(deliver,stamp('2026-09-07T18:00:00-04:00'))
            _,state=finish(self,app)
            feature=state['readiness']['features']['session_vwap']
            self.assertEqual(feature['status'],'unavailable')
            self.assertIn('HOLIDAY_SCHEDULE_UNVERIFIED:2026-09-08',feature['reasons'])

    def test_synthetic_shortened_session_calendar_is_retained_without_changing_risk_hours(self):
        calendar=CoverageCalendar({'version':'synthetic-short-session','timezone':'America/New_York',
            'valid_from':'2026-01-01','valid_through':'2026-12-31',
            'regular_intervals':[['-1 18:00','0 17:00']],
            'overrides':{'2026-09-15':[['-1 18:00','0 13:00']]}})
        with captured(calendar=calendar) as (app,deliver):
            start=stamp('2026-09-15T12:59:00-04:00');window(deliver,start)
            self.assertTrue(app.engine.cfg.entry_allowed(start+timedelta(minutes=2)))
            _,state=finish(self,app)
            self.assertEqual(state['readiness']['calendar_version'],'synthetic-short-session')
            feature=state['readiness']['features']['session_vwap']
            self.assertEqual(feature['status'],'invalid')
            self.assertIn('OBSERVATION_OUTSIDE_SCHEDULE',feature['reasons'])


class AdaptiveReplayAcceptance(unittest.TestCase):
    def test_fresh_champion_then_stale_selection_returns_to_baseline_with_parity(self):
        key=next(k for k,v in REGISTRY.items() if v['profile']=='quality')
        with captured() as (app,deliver):
            app.lab=Mock();start=stamp('2026-09-15T00:00:00Z')
            original=asdict(app.engine.cfg)
            app.lab.snapshot.return_value={'champion':key,'last_print':start.isoformat()}
            deliver(start)
            self.assertEqual(app.engine.cfg.scalp_profile,'quality')
            self.assertEqual(app.engine.allowed_strategies,{REGISTRY[key]['strategy']})
            app.lab.snapshot.return_value={'champion':key,'last_print':(start-timedelta(seconds=91)).isoformat()}
            deliver(start+timedelta(seconds=1))
            self.assertEqual(app.engine.cfg.scalp_profile,'baseline')
            self.assertIsNone(app.engine.allowed_strategies)
            self.assertEqual(asdict(app.engine.cfg),original)
            document,_=finish(self,app)
            controls=[r['payload']['controls'] for r in document['payload']['records'] if r['kind']=='print']
            self.assertEqual([v['scalp_profile'] for v in controls],['quality','baseline'])

    def test_unknown_champion_keeps_discovery_baseline(self):
        with captured() as (app,deliver):
            start=stamp('2026-09-15T00:00:00Z');app.lab=Mock()
            app.lab.snapshot.return_value={'champion':'not-a-registered-strategy','last_print':start.isoformat()}
            deliver(start)
            self.assertEqual(app.engine.cfg.scalp_profile,'baseline');self.assertIsNone(app.engine.allowed_strategies)
            finish(self,app)

    def test_selection_does_not_change_pending_entry_or_open_position(self):
        key=next(k for k,v in REGISTRY.items() if v['profile']=='quality')
        with captured() as (app,deliver):
            start=stamp('2026-09-15T00:00:00Z');deliver(start-timedelta(seconds=1))
            with patch.object(app,'thread',Mock(is_alive=Mock(return_value=True))):app.action('/api/arm',{})
            app.lab=Mock();saw_pending=saw_position=False
            for i,(o,h,l,c,v) in enumerate(FIXTURES['pullback']+[(111,125,110.75,122,100)]*4):
                for second in range(60):
                    t=start+timedelta(minutes=i,seconds=second)
                    blocked=bool(app.engine.pending or app.engine.position)
                    saw_pending|=bool(app.engine.pending);saw_position|=bool(app.engine.position)
                    before=app.engine.cfg.scalp_profile
                    app.lab.snapshot.return_value={'champion':key if blocked else None,'last_print':t.isoformat()}
                    knots=[o,h,l,c];index=min(second//20,2);part=min((second-index*20)/19,1)
                    deliver(t,tick_round(23000+knots[index]+(knots[index+1]-knots[index])*part))
                    if blocked:self.assertEqual(app.engine.cfg.scalp_profile,before)
            self.assertTrue(saw_pending);self.assertTrue(saw_position)
            _,state=finish(self,app)
            self.assertGreater(len(state['trades']),0)
