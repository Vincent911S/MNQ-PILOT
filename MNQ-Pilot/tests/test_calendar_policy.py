"""Strict source-evidence validation for the shipped coverage calendar."""
from copy import deepcopy
from datetime import timedelta
import io
import json
import unittest
from unittest.mock import Mock,patch

from pilot.coverage_calendar import CoverageCalendar,default_calendar
from pilot.domain import stamp
from pilot.history_cache import load_history


def policy(overrides=None,unknown=None):
    overrides=overrides or {};unknown=unknown or [['2026-09-06','2026-09-08']]
    regular=[['-1 18:00','0 16:15'],['0 16:30','0 17:00']]
    sources=[
        {'id':'synthetic-regular-review','official_url':'https://www.cmegroup.com/test-regular',
         'reviewed_on':'2026-09-18','claim_scope':['regular_intervals','contract_expiry_rule']},
        {'id':'synthetic-calendar-review','official_url':'https://www.cmegroup.com/test-calendar',
         'reviewed_on':'2026-09-18','claim_scope':['holiday_affected_ranges','override_closure','override_intervals']},
    ]
    evidence={}
    for day,intervals in overrides.items():
        evidence[day]={'claim':'override_closure' if not intervals else 'override_intervals','intervals':intervals,
                       'applicable_from':day,'applicable_through':day,
                       'source_ids':['synthetic-calendar-review']}
    return {'version':'synthetic-evidence-v1','evidence_policy':{'schema_version':1,'required':True},
        'timezone':'America/New_York','valid_from':'2026-01-01','valid_through':'2026-12-31',
        'regular_intervals':regular,'unverified_ranges':unknown,'unverified_expiry_fridays':True,
        'overrides':overrides,'override_evidence':evidence,'sources':sources,
        'regular_evidence':{'claim':'regular_intervals','intervals':regular,'applicable_from':'2026-01-01',
                            'applicable_through':'2026-12-31','source_ids':['synthetic-regular-review']},
        'holiday_ranges_evidence':{'claim':'holiday_affected_ranges','ranges':unknown,
            'applicable_from':'2026-01-01','applicable_through':'2026-12-31','source_ids':['synthetic-calendar-review']},
        'expiry_evidence':{'claim':'contract_expiry_rule','rule':'quarterly_third_friday',
            'applicable_from':'2026-01-01','applicable_through':'2026-12-31','source_ids':['synthetic-regular-review']}}


class EvidencePolicyTests(unittest.TestCase):
    def test_shipped_policy_loads_in_required_mode_and_metadata_changes_hash(self):
        default_calendar.cache_clear()
        try:
            calendar=default_calendar();self.assertNotEqual(calendar.version,'unavailable-calendar')
            self.assertTrue(calendar.evidence_required)
            changed=deepcopy(calendar.spec);changed['sources'][0]['reviewed_on']='2026-09-16'
            self.assertNotEqual(calendar.digest,CoverageCalendar(changed).digest)
        finally:default_calendar.cache_clear()

    def test_shipped_labor_day_override_is_exact_and_nearby_dates_stay_unknown(self):
        default_calendar.cache_clear()
        try:
            calendar=default_calendar();session=calendar.session('2026-09-07')
            self.assertTrue(session.verified)
            self.assertEqual(session.intervals,((stamp('2026-09-06T22:00:00Z'),stamp('2026-09-07T17:00:00Z')),))
            close=session.intervals[0][1]
            expected,unknown=calendar.expected(session.intervals[0][0],stamp('2026-09-07T18:00:00Z'))
            self.assertEqual(len(expected),1140);self.assertEqual(unknown,())
            self.assertFalse(any(minute>=int(close.timestamp()//60) for minute in expected))
            self.assertFalse(calendar.session('2026-09-08').verified)
            self.assertEqual(calendar.previous_session('2026-09-08').day,'2026-09-07')
        finally:default_calendar.cache_clear()

    def test_legacy_synthetic_policy_and_replay_shape_remain_compatible(self):
        legacy={'version':'legacy','timezone':'UTC','valid_from':'2026-01-01','valid_through':'2026-12-31',
                'regular_intervals':[['-1 18:00','0 17:00']]}
        calendar=CoverageCalendar(legacy)
        self.assertTrue(calendar.session('2026-09-15').verified)
        self.assertEqual(calendar.spec,legacy)

    def test_exact_override_evidence_certifies_closure_but_not_expiry(self):
        closed={'2026-09-15':[],'2026-09-18':[]}
        calendar=CoverageCalendar(policy(closed))
        self.assertTrue(calendar.session('2026-09-15').verified)
        self.assertEqual(calendar.session('2026-09-15').intervals,())
        self.assertFalse(calendar.session('2026-09-18').verified)
        self.assertEqual(calendar.session('2026-09-18').reason,'CONTRACT_EXPIRY_SCHEDULE_UNVERIFIED')
        changed=policy(closed);changed['override_evidence']['2026-09-15']['intervals']=[['-1 18:00','0 13:00']]
        with self.assertRaisesRegex(ValueError,'bind'):CoverageCalendar(changed)

    def test_unknown_holiday_remains_unknown_and_zero_width_is_empty(self):
        calendar=CoverageCalendar(policy())
        self.assertFalse(calendar.session('2026-09-07').verified)
        point=stamp('2026-09-07T12:00:00-04:00')
        self.assertEqual(calendar.expected(point,point),(set(),()))

    def test_cross_session_minutes_are_not_dropped_at_analytical_boundary(self):
        calendar=CoverageCalendar(policy(unknown=[]))
        start=stamp('2026-09-13T18:00:00-04:00');end=start+timedelta(minutes=5)
        expected,unknown=calendar.expected(start,end)
        self.assertEqual(len(expected),5);self.assertEqual(unknown,())

    def test_missing_unknown_or_malformed_evidence_fails_closed(self):
        mutations=[]
        missing=policy();missing.pop('regular_evidence');mutations.append(missing)
        unknown=policy();unknown['sources'][0]['claim_scope'].append('unknown_claim');mutations.append(unknown)
        ref=policy();ref['expiry_evidence']['source_ids']=['missing'];mutations.append(ref)
        orphan=policy();orphan['override_evidence']['2026-09-15']={'claim':'override_closure','intervals':[],
            'applicable_from':'2026-09-15','applicable_through':'2026-09-15',
            'source_ids':['synthetic-calendar-review']};mutations.append(orphan)
        wrong_date=policy({'2026-09-15':[]});wrong_date['override_evidence']['2026-09-15']['applicable_from']='2026-09-16';mutations.append(wrong_date)
        wrong_regular=policy();wrong_regular['regular_evidence']['intervals']=[['-1 18:00','0 17:00']];mutations.append(wrong_regular)
        outside=policy();outside['regular_intervals']=[['-1 17:59','0 17:00']];outside['regular_evidence']['intervals']=outside['regular_intervals'];mutations.append(outside)
        basic_date=policy();basic_date['valid_from']='20260101';mutations.append(basic_date)
        boolean_version=policy();boolean_version['evidence_policy']['schema_version']=True;mutations.append(boolean_version)
        false_marker=policy();false_marker['evidence_policy']['required']=False;mutations.append(false_marker)
        query=policy();query['sources'][0]['official_url']+='?token=secret';mutations.append(query)
        overlap=policy(unknown=[['2026-09-06','2026-09-08'],['2026-09-08','2026-09-09']]);mutations.append(overlap)
        timezone=policy();timezone['timezone']='Invalid/Nowhere';mutations.append(timezone)
        root=[]
        for value in mutations+[root]:
            with self.subTest(value=type(value).__name__),self.assertRaises(ValueError):CoverageCalendar(value,require_evidence=True)

    def test_default_loader_requires_evidence_and_contains_bad_input(self):
        values=[policy()|{'evidence_policy':None}, {'version':[]}, ['not-an-object'], b'not json']
        for value in values:
            encoded=value if isinstance(value,bytes) else json.dumps(value).encode()
            default_calendar.cache_clear()
            with self.subTest(value=type(value).__name__),patch('pilot.coverage_calendar.Path.open',return_value=io.BytesIO(encoded)):
                self.assertEqual(default_calendar().version,'unavailable-calendar')
        default_calendar.cache_clear()
        with patch('pilot.coverage_calendar.Path.open',return_value=io.BytesIO(b' '*((128*1024)+1))):
            self.assertEqual(default_calendar().version,'unavailable-calendar')
        default_calendar.cache_clear()
        nested=('['*1100+'0'+']'*1100).encode()
        with patch('pilot.coverage_calendar.Path.open',return_value=io.BytesIO(nested)):
            self.assertEqual(default_calendar().version,'unavailable-calendar')
        default_calendar.cache_clear()

    def test_actual_override_date_rejects_dst_gap_or_fold(self):
        for day,boundary in [('2026-03-08','0 02:30'),('2026-11-01','0 01:30')]:
            value=policy({day:[[boundary,'0 17:00']]})
            with self.subTest(day=day),self.assertRaisesRegex(ValueError,'ambiguous|nonexistent'):
                CoverageCalendar(value)

    def test_strict_closure_skips_cache_download_while_unknown_retries(self):
        start=stamp('2026-09-14T18:00:00-04:00');end=start+timedelta(minutes=5)
        cache=Mock(contract_id='MNQ');cache.load.return_value=[]
        closed=CoverageCalendar(policy({'2026-09-15':[]}))
        with patch('pilot.historical.download_bars') as download:
            self.assertEqual(load_history(object(),{'id':'MNQ'},start,end,'.',cache,Mock(is_set=lambda:False),
                                                  lambda *a:None,calendar=closed),([],0))
        download.assert_not_called()
        unknown=CoverageCalendar(policy(unknown=[['2026-09-15','2026-09-15']]))
        with patch('pilot.historical.download_bars',side_effect=RuntimeError('requested')) as download:
            with self.assertRaisesRegex(RuntimeError,'requested'):
                load_history(object(),{'id':'MNQ'},start,end,'.',cache,Mock(is_set=lambda:False),
                             lambda *a:None,calendar=unknown)
        download.assert_called_once()


if __name__=='__main__':unittest.main()
