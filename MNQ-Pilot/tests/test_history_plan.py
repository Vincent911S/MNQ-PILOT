"""Offline acquisition policy and hard budget failure paths."""
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from pilot.coverage_calendar import CoverageCalendar
from pilot.domain import Config, stamp
from pilot.history_cache import HistoryCache, load_history
from pilot.history_plan import HistoryLimits, HistoryBudgetExceeded, BudgetedHistoryClient, plan_history
from pilot.market import Bar


def calendar(**changes):
    spec = dict(version='synthetic-v1', timezone='America/New_York', valid_from='2026-01-01',
                valid_through='2026-12-31', regular_intervals=[['-1 18:00','0 17:00']])
    spec.update(changes)
    return CoverageCalendar(spec)


def bar(ts):
    return Bar(ts.isoformat(),23000,23001,22999,23000,1)


class PlanTests(unittest.TestCase):
    def test_normal_plan_preserves_fourteen_day_context_and_contract(self):
        cutoff=stamp('2026-09-15T14:30:00Z')
        c=calendar();p=plan_history(Config(),'MNQ',cutoff,c)
        self.assertEqual(p.start,cutoff-timedelta(days=14))
        report=p.report([],c)
        self.assertEqual(report['contract_id'],'MNQ')
        self.assertFalse(report['controls_trading'])
        self.assertTrue(all(w['coverage']=='incomplete' for w in report['windows']))

    def test_extended_verified_closure_retrieves_actual_previous_session(self):
        closed={(date(2026,9,1)+timedelta(days=i)).isoformat():[] for i in range(14)}
        p=plan_history(Config(),'MNQ',stamp('2026-09-15T00:00:00Z'),calendar(overrides=closed))
        self.assertEqual(p.start,stamp('2026-08-30T22:00:00Z'))
        self.assertLess(p.start,p.cutoff-timedelta(days=14))

    def test_lookback_limit_does_not_claim_older_required_session_observed(self):
        closed={(date(2026,8,17)+timedelta(days=i)).isoformat():[] for i in range(28)}
        c=calendar(overrides=closed);p=plan_history(Config(),'MNQ',stamp('2026-09-14T00:00:00Z'),c)
        self.assertEqual(p.start,p.cutoff-timedelta(days=28))
        prior=next(w for w in p.report([],c)['windows'] if w['feature']=='previous_day_profile')
        self.assertIn('LOOKBACK_BUDGET',prior['reasons'])
        self.assertEqual(prior['coverage'],'incomplete')

    def test_unknown_previous_session_is_not_skipped(self):
        c=calendar(unverified_ranges=[['2026-09-14','2026-09-14']])
        p=plan_history(Config(),'MNQ',stamp('2026-09-15T14:30:00Z'),c)
        prior=next(w for w in p.report([],c)['windows'] if w['feature']=='previous_day_profile')
        self.assertEqual(prior['coverage'],'unverified')
        self.assertIn('HOLIDAY_SCHEDULE_UNVERIFIED',prior['reasons'])

    def test_monday_after_dst_uses_local_sunday_session_boundary(self):
        c=calendar();p=plan_history(Config(),'MNQ',stamp('2026-03-09T14:30:00Z'),c)
        windows={w.feature:w for w in p.windows}
        self.assertEqual(windows['current_profile'].start,stamp('2026-03-08T22:00:00Z'))
        self.assertEqual(windows['previous_day_profile'].start,stamp('2026-03-05T23:00:00Z'))
        self.assertEqual(windows['previous_week_profile'].start,stamp('2026-03-01T23:00:00Z'))

    def test_calendar_revision_mismatch_rejected(self):
        p=plan_history(Config(),'MNQ',stamp('2026-09-15T14:30:00Z'),calendar())
        with self.assertRaisesRegex(ValueError,'changed'):
            p.report([],calendar(version='other'))

    def test_future_cash_anchor_and_out_of_schedule_rows_are_not_observed_coverage(self):
        c=calendar();p=plan_history(Config(),'MNQ',stamp('2026-09-15T10:00:00Z'),c)
        vwap=next(w for w in p.report([],c)['windows'] if w['feature']=='session_vwap')
        self.assertEqual(vwap['coverage'],'incomplete')
        self.assertIn('WINDOW_NOT_STARTED',vwap['reasons'])
        p=plan_history(Config(),'MNQ',stamp('2026-09-15T21:30:00Z'),c)
        profile=next(w for w in p.report([bar(stamp('2026-09-15T21:15:00Z'))],c)['windows']
                     if w['feature']=='current_profile')
        self.assertIn('OBSERVATION_OUTSIDE_SCHEDULE',profile['reasons'])

    def test_invalid_limits_rejected(self):
        for kwargs in ({'requests':1},{'rows':True},{'baseline_days':29},{'cache_bytes':0},{'lookback_days':36}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):HistoryLimits(**kwargs)


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.cancel=threading.Event();self.client=Mock()
        self.client.call.return_value={'bars':[{}]}
        self.budget=BudgetedHistoryClient(self.client,'MNQ',HistoryLimits(requests=3,rows=4),self.cancel)

    def call(self):return self.budget.call('History/retrieveBars',{'contractId':'MNQ'})

    def test_reserves_tail_and_never_calls_provider_after_exhaustion(self):
        self.call();self.call()
        with self.assertRaisesRegex(HistoryBudgetExceeded,'REQUEST_BUDGET'):self.call()
        self.assertEqual(self.client.call.call_count,2)
        self.budget.tail=True;self.call()
        with self.assertRaisesRegex(HistoryBudgetExceeded,'REQUEST_BUDGET'):self.call()
        self.assertEqual(self.client.call.call_count,3)

    def test_failed_request_still_consumes_budget(self):
        self.client.call.side_effect=OSError('offline')
        with self.assertRaises(OSError):self.call()
        self.assertEqual(self.budget.requests,1)

    def test_cached_and_raw_provider_rows_share_budget(self):
        self.budget.reuse(4)
        with self.assertRaisesRegex(HistoryBudgetExceeded,'ROW_BUDGET'):self.call()
        self.assertEqual(self.budget.report(),dict(requests=1,downloaded_rows=1,cached_rows=4))

    def test_cancellation_and_wrong_contract_do_not_call_provider(self):
        with self.assertRaises(ValueError):self.budget.call('Order/place',{'contractId':'MNQ'})
        with self.assertRaises(ValueError):self.budget.call('History/retrieveBars',{'contractId':'OTHER'})
        self.cancel.set()
        with self.assertRaises(InterruptedError):self.call()
        self.client.call.assert_not_called()

    def test_real_download_pagination_obeys_request_and_row_limits(self):
        from pilot.historical import download_bars
        start=stamp('2026-09-08T14:00:00Z');end=start+timedelta(days=3)
        def response(endpoint,payload):
            return {'bars':[{'t':payload['startTime'],'o':23000,'h':23001,'l':22999,'c':23000,'v':1}]}
        self.client.call.side_effect=response
        with tempfile.TemporaryDirectory() as root,patch.object(self.cancel,'wait',return_value=False):
            with self.assertRaisesRegex(HistoryBudgetExceeded,'REQUEST_BUDGET'):
                download_bars(self.budget,{'id':'MNQ'},start,end,Path(root)/'bars.csv',self.cancel,lambda *a:None)
        self.assertEqual(self.client.call.call_count,2)
        self.assertEqual(self.budget.downloaded_rows,2)


class BoundedCacheTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cancel=threading.Event();self.cache=HistoryCache(self.root,'MNQ')

    def test_oversized_save_preserves_existing_file_and_load_is_bounded(self):
        start=stamp('2026-09-15T14:00:00Z');end=start+timedelta(minutes=1)
        self.assertTrue(self.cache.save([bar(start)],start,end,self.cancel))
        previous=self.cache.path.read_bytes();self.cache.max_bytes=len(previous)-1
        self.assertFalse(self.cache.save([bar(start)],start,end,self.cancel))
        self.assertEqual(self.cache.path.read_bytes(),previous)
        self.assertEqual(self.cache.load(start,end),[])
        self.assertFalse(list(self.root.rglob('*.tmp')))

    def test_verified_weekend_hole_does_not_download(self):
        start=stamp('2026-09-11T20:59:00Z');end=stamp('2026-09-13T22:01:00Z')
        rows=[bar(start),bar(end-timedelta(minutes=1))]
        self.cache.save(rows,start,end,self.cancel)
        with patch('pilot.historical.download_bars') as download:
            actual,reused=load_history(object(),{'id':'MNQ'},start,end,self.root,self.cache,
                                      self.cancel,lambda *a:None,calendar=calendar())
        download.assert_not_called();self.assertEqual(actual,rows);self.assertEqual(reused,2)

    def test_unknown_or_missing_scheduled_hole_is_requested(self):
        start=stamp('2026-09-15T14:00:00Z');end=start+timedelta(minutes=3)
        self.cache.save([bar(start),bar(end-timedelta(minutes=1))],start,end,self.cancel)
        for c in (calendar(),calendar(unverified_ranges=[['2026-09-15','2026-09-15']])):
            with patch('pilot.historical.download_bars',side_effect=RuntimeError('requested')) as download:
                with self.assertRaisesRegex(RuntimeError,'requested'):
                    load_history(object(),{'id':'MNQ'},start,end,self.root,self.cache,
                                 self.cancel,lambda *a:None,calendar=c)
            self.assertEqual(download.call_args.args[2:4],(start+timedelta(minutes=1),start+timedelta(minutes=2)))
