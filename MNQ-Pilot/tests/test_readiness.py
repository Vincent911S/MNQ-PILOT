"""Diagnostic coverage gates never authorize or modify trading decisions."""
from copy import deepcopy
from datetime import date,datetime,timedelta,time
import json
import unittest
from unittest.mock import patch

from pilot.backfill import prepare_history,seed_market
from pilot.backtest import CandleMarket
from pilot.coverage_calendar import CoverageCalendar,default_calendar
from pilot.domain import Config,Print,stamp,NY
from pilot.market import Market,Bar
from pilot.sessions import paper_config


def calendar(overrides=None,unknown=None):
    return CoverageCalendar({'version':'test-calendar-1','timezone':'America/New_York',
        'valid_from':'2025-01-01','valid_through':'2027-12-31',
        'regular_intervals':[['-1 18:00','0 16:15'],['0 16:30','0 17:00']],
        'overrides':overrides or {},'unverified_ranges':unknown or []})


def rows(start,count):
    return [Bar((start+timedelta(minutes=i)).isoformat(),23000,23002,22999,23001,100) for i in range(count)]


START=stamp('2026-09-14T18:00:00-04:00')
END=START+timedelta(minutes=20)


def market(data=None,seam=END):
    m=Market(paper_config(Config(),'all','mixed'))
    seed_market(m,prepare_history(rows(START,20) if data is None else data,seam))
    return m


class CalendarTests(unittest.TestCase):
    def test_regular_day_excludes_halt_and_maintenance(self):
        c=calendar();s=c.session('2026-09-15')
        required,unknown=c.expected(s.intervals[0][0],s.intervals[-1][1])
        self.assertFalse(unknown);self.assertEqual(len(required),1365)
        self.assertNotIn(int(stamp('2026-09-15T16:20:00-04:00').timestamp()/60),required)
        self.assertEqual(c.expected(stamp('2026-09-15T17:00:00-04:00'),stamp('2026-09-15T18:00:00-04:00'))[0],set())

    def test_weekend_and_sunday_evening(self):
        c=calendar()
        self.assertEqual(c.session('2026-09-12').intervals,())
        self.assertEqual(c.previous_session('2026-09-14').day,'2026-09-11')
        self.assertEqual(c.expected(stamp('2026-09-11T17:00:00-04:00'),stamp('2026-09-13T18:00:00-04:00'))[0],set())
        self.assertEqual(len(c.expected(stamp('2026-09-13T18:00:00-04:00'),stamp('2026-09-13T18:10:00-04:00'))[0]),10)

    def test_explicit_holiday_closure_and_shortened_session(self):
        c=calendar({'2026-09-14':[],'2026-09-15':[['-1 18:00','0 13:00']]})
        self.assertEqual(c.previous_session('2026-09-15').day,'2026-09-11')
        s=c.session('2026-09-15')
        self.assertEqual(len(c.expected(s.intervals[0][0],s.intervals[-1][1])[0]),19*60)
        self.assertEqual(c.expected(stamp('2026-09-15T13:00:00-04:00'),stamp('2026-09-15T16:00:00-04:00'))[0],set())

    def test_unverified_holiday_not_silently_skipped(self):
        c=calendar(unknown=[['2026-09-14','2026-09-14']])
        self.assertFalse(c.previous_session('2026-09-15').verified)
        self.assertEqual(c.previous_session('2026-09-15').day,'2026-09-14')

    def test_dst_uses_local_boundaries_and_utc_minutes(self):
        c=calendar()
        for day,utc_hour in [('2026-03-06',23),('2026-03-09',22),('2026-10-30',22),('2026-11-02',23)]:
            with self.subTest(day=day):
                s=c.session(day)
                self.assertEqual(s.intervals[0][0].hour,utc_hour)
                self.assertEqual(len(c.expected(s.intervals[0][0],s.intervals[-1][1])[0]),1365)

    def test_shipped_calendar_fails_closed_on_holidays_expiry_and_other_years(self):
        c=default_calendar()
        for day in ['2026-09-08','2026-09-18','2027-01-04']:
            with self.subTest(day=day):self.assertFalse(c.session(day).verified)
        self.assertTrue(c.session('2026-09-07').verified)
        self.assertTrue(c.session('2026-09-16').verified)

    def test_invalid_calendar_rejected(self):
        with self.assertRaises(ValueError):calendar({'2026-09-15':[['0 13:00','0 12:00']]})
        with self.assertRaises(ValueError):calendar({'2026-09-15':[['0 12:00:01','0 13:00']]})

    def test_missing_calendar_returns_unavailable_without_breaking_snapshot(self):
        default_calendar.cache_clear()
        try:
            with patch('pilot.coverage_calendar.Path.open',side_effect=FileNotFoundError):
                result=market().feature_readiness()
            self.assertEqual(result['calendar_version'],'unavailable-calendar')
            self.assertEqual(result['features']['session_vwap']['status'],'unavailable')
        finally:default_calendar.cache_clear()


class ReadinessTests(unittest.TestCase):
    def features(self,m,**kwargs):return m.feature_readiness(calendar=calendar(),**kwargs)['features']

    def test_full_current_coverage_ready_with_approximate_basis(self):
        result=self.features(market())
        for name in ['session_vwap','vwap_slope','current_profile','atr','ema5','ema9','range6']:
            with self.subTest(feature=name):
                self.assertEqual(result[name]['status'],'ready')
                self.assertEqual(result[name]['basis'],'candle_approximation')
        self.assertEqual(result['bar_delta']['status'],'unavailable')
        self.assertEqual(result['order_book']['status'],'unavailable')
        self.assertEqual(result['overnight_high']['status'],'unavailable')

    def test_many_bars_do_not_prove_vwap_session_coverage(self):
        m=market(rows(START+timedelta(minutes=60),100),START+timedelta(minutes=160))
        result=self.features(m)
        self.assertEqual(result['atr']['status'],'ready')
        self.assertEqual(result['session_vwap']['status'],'warming_up')
        self.assertEqual(result['session_vwap']['missing_minutes'],60)

    def test_internal_gap_invalidates_full_session_but_not_intact_recent_atr(self):
        data=rows(START,100);del data[20]
        result=self.features(market(data,START+timedelta(minutes=100)))
        self.assertEqual(result['session_vwap']['status'],'invalid')
        self.assertEqual(result['atr']['status'],'ready')
        self.assertEqual(result['ema9']['status'],'ready')  # seed_market retains only the contiguous tail.

    def test_live_ema_retained_gap_is_invalid_even_after_recent_atr_recovers(self):
        m=Market(paper_config(Config(),'all','mixed'))
        for i in range(101):
            if i!=20:m.update(Print(START+timedelta(minutes=i),23000,100,1))
        result=self.features(m)
        self.assertEqual(result['atr']['status'],'ready')
        self.assertEqual(result['ema9']['status'],'invalid')

    def test_atr_window_gap_is_not_hidden_by_bar_count(self):
        m=Market(paper_config(Config(),'all','mixed'))
        for i in range(31):
            if i!=25:m.update(Print(START+timedelta(minutes=i),23000,100,1))
        self.assertGreater(len(m.bars),15)
        self.assertEqual(self.features(m)['atr']['status'],'invalid')

    def test_intraday_halt_is_not_a_missing_bar(self):
        m=Market(paper_config(Config(),'all','mixed'))
        left=stamp('2026-09-15T16:00:00-04:00')
        for i in list(range(15))+list(range(30,36)):
            m.update(Print(left+timedelta(minutes=i),23000,100,1))
        self.assertEqual(self.features(m)['atr']['status'],'ready')

    def test_candle_coverage_retention_is_bounded(self):
        m=CandleMarket(paper_config(Config(),'all','mixed'))
        m.append_bar(rows(START,1)[0])
        later=START+timedelta(days=40)
        m.append_bar(rows(later,1)[0])
        self.assertEqual(len(m.coverage.minutes),1)

    def test_insufficient_bars_warm_and_future_input_invalid(self):
        m=market(rows(START,2),START+timedelta(minutes=2))
        self.assertEqual(self.features(m)['atr']['status'],'warming_up')
        self.assertEqual(self.features(m,as_of=START)['session_vwap']['status'],'invalid')

    def test_stale_and_paused_inputs_have_explicit_reasons(self):
        m=market()
        result=self.features(m,as_of=END+timedelta(seconds=11))
        self.assertEqual(result['session_vwap']['status'],'stale')
        self.assertIn('DATA_STALE',result['session_vwap']['reasons'])
        self.assertIn('DATA_PAUSED',self.features(m,paused=True)['atr']['reasons'])

    def test_unknown_calendar_prevents_ready_even_with_full_bars(self):
        c=calendar(unknown=[['2026-09-15','2026-09-15']])
        result=market().feature_readiness(calendar=c)['features']
        self.assertEqual(result['session_vwap']['status'],'unavailable')
        self.assertEqual(result['atr']['status'],'unavailable')

    def test_previous_session_cannot_substitute_older_available_profile(self):
        m=market();m.historical_levels['previous_day']={'levels':{'poc':23000},'days_available':['2026-09-11']}
        self.assertEqual(self.features(m)['previous_day_poc']['status'],'invalid')

    def test_complete_previous_session_ready_without_daily_pause_minutes(self):
        c=calendar();s=c.session('2026-09-14');prior=[]
        for left,right in s.intervals:prior+=rows(left,int((right-left).total_seconds()/60))
        m=market(prior+rows(START,20))
        result=self.features(m)
        for name in ['previous_day_poc','previous_day_vah','previous_day_val']:
            self.assertEqual(result[name]['status'],'ready')
            self.assertEqual(result[name]['required_minutes'],1365)

    def test_previous_week_requires_every_scheduled_session(self):
        c=calendar();data=[]
        for day in range(7,12):
            for left,right in c.session(f'2026-09-{day:02d}').intervals:
                data+=rows(left,int((right-left).total_seconds()/60))
        m=market(data+rows(START,20))
        self.assertEqual(self.features(m)['previous_week_poc']['status'],'ready')
        m.coverage.minutes.remove(int(stamp('2026-09-09T10:00:00-04:00').timestamp()/60))
        self.assertEqual(self.features(m)['previous_week_poc']['status'],'invalid')

    def test_shortened_session_coverage_does_not_require_post_close_minutes(self):
        c=calendar({'2026-09-14':[['-1 18:00','0 13:00']]})
        s=c.session('2026-09-14');left,right=s.intervals[0]
        m=market(rows(left,int((right-left).total_seconds()/60))+rows(START,20))
        self.assertEqual(m.feature_readiness(calendar=c)['features']['previous_day_poc']['status'],'ready')

    def test_unexpected_post_close_bar_invalidates_profile_value(self):
        c=calendar({'2026-09-14':[['-1 18:00','0 13:00']]})
        left,right=c.session('2026-09-14').intervals[0]
        data=rows(left,int((right-left).total_seconds()/60))+rows(right+timedelta(hours=1),1)+rows(START,20)
        result=market(data).feature_readiness(calendar=c)['features']['previous_day_poc']
        self.assertEqual(result['status'],'invalid')
        self.assertIn('OBSERVATION_OUTSIDE_SCHEDULE',result['reasons'])

    def test_live_replay_and_candle_adapter_share_diagnostic_contract(self):
        cfg=paper_config(Config(),'all','mixed');live=Market(cfg);replay=Market(cfg);candle=CandleMarket(cfg)
        for i in range(21):
            p=Print(START+timedelta(minutes=i),23000,100,1)
            live.update(p);replay.update(p)
            if i<20:candle.append_bar(Bar(p.timestamp.isoformat(),23000,23000,23000,23000,100))
        self.assertEqual(self.features(live),self.features(replay))
        self.assertEqual(self.features(live)['bar_delta']['status'],'ready')
        self.assertEqual(self.features(candle)['bar_delta']['status'],'unavailable')
        self.assertEqual(self.features(candle)['session_vwap']['status'],'ready')

    def test_readiness_is_deterministic_serializable_and_does_not_change_signals(self):
        m=market();before=deepcopy(m.snapshot());signals=m.signals(m.cfg)
        result=m.feature_readiness(calendar=calendar())
        json.dumps(result,allow_nan=False)
        self.assertFalse(result['controls_trading'])
        self.assertEqual(result,m.feature_readiness(calendar=calendar()))
        self.assertEqual(m.snapshot(),before)
        self.assertEqual(m.signals(m.cfg),signals)

    def test_no_observations_and_unimplemented_features_are_unavailable(self):
        m=Market()
        self.assertTrue(all(f['status']=='unavailable' for f in m.feature_readiness()['features'].values()))

    def test_day_rollover_does_not_reuse_yesterdays_vwap_coverage(self):
        m=market();next_open=START+timedelta(days=1)
        m.update(Print(next_open,24000,10,1))
        result=self.features(m)
        self.assertEqual(result['session_vwap']['status'],'warming_up')
        self.assertEqual(result['atr']['status'],'warming_up')


if __name__=='__main__':unittest.main()
