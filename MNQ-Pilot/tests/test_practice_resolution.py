from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilot.practice_records import RunJournal, write_once, digest, retained_runs, review_runs
from pilot.practice_resolution import resolve_zero_order
from pilot.practice_policy import account_path
from test_practice_candidate import POLICY, NOW


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.j = RunJournal(self.root, POLICY, 'execute', clock=lambda: NOW)
        self.addCleanup(self.j.close)
        plan = {'mode': 'execute', 'policy': asdict(POLICY), 'created_at': NOW.isoformat()}
        write_once(self.j.path/'plan.json', plan)
        self.j.append('plan', digest=digest(plan))
        self.before = {'schema_version': 1, 'order_permission': False,
            'account': {'id': POLICY.account_id, 'name': POLICY.account_name,
                        'balance': 150000., 'simulated': True, 'canTrade': True},
            'contract': {'id': POLICY.contract_id}, 'issues': [],
            'history_window': {'startTimestamp': (NOW-timedelta(hours=1)).isoformat(),
                               'endTimestamp': NOW.isoformat()},
            'started_at': NOW.isoformat(), 'finished_at': (NOW+timedelta(seconds=1)).isoformat()}
        for key in ('open_orders_before','positions_before','open_orders_after','positions_after',
                    'session_orders','session_trades'):
            self.before[key] = {'count': 0, 'fields': [], 'ids_sha256': digest([])}
        write_once(self.j.path/'preflight.json', self.before)
        self.fresh = deepcopy(self.before)
        self.fresh['started_at'] = (NOW+timedelta(minutes=2)).isoformat()
        self.fresh['history_window']['endTimestamp'] = self.fresh['started_at']
        self.fresh['finished_at'] = (NOW+timedelta(minutes=2,seconds=2)).isoformat()
        self.fresh_path = self.root/'read-only.json'
        self.final = {'mode': 'execute', 'status': 'review_required', 'reconciled_flat': False,
            'entries': 0, 'losses': 0, 'trades': [], 'order_ids': [], 'trade_ids': [],
            'position': None, 'orders': [], 'start_balance': 150000., 'end_balance': 150000.,
            'snapshot_at': (NOW+timedelta(minutes=1)).isoformat(), 'trading_day': '2026-10-05'}

    def finish(self):
        self.j.finish(self.final)
        write_once(self.fresh_path, self.fresh)

    def resolve(self):
        return resolve_zero_order(self.root, self.j.path.name, self.fresh_path,
                                  clock=lambda: NOW+timedelta(minutes=3))

    def test_resolution_preserves_failed_final_journal_and_account_path(self):
        self.finish()
        original = {name:(self.j.path/name).read_bytes() for name in ('FINAL.json','events.jsonl','plan.json')}
        reservation = self.j.reservation.read_bytes()
        self.resolve()
        for name, raw in original.items(): self.assertEqual((self.j.path/name).read_bytes(), raw)
        self.assertEqual((self.j.path/'resolved-reservation.json').read_bytes(), reservation)
        self.assertFalse(self.j.reservation.exists())
        rows = retained_runs(self.root)
        self.assertEqual(rows[0]['status'], 'review_required')
        self.assertFalse(rows[0]['reconciled_flat'])
        self.assertTrue(rows[0]['resolution_verified'])
        p = account_path(rows,150000.,NOW+timedelta(minutes=4))
        self.assertEqual((p['net'],p['entries'],p['losses']), (0.,0,0))
        self.assertIn('0 require review', review_runs(rows)['observations'][0])
        self.assertTrue(any('failed zero-order runs reconciled' in v for v in review_runs(rows)['observations']))
        with self.assertRaises(ValueError): self.resolve()

    def test_unresolved_run_remains_blocked(self):
        self.finish()
        with self.assertRaises(ValueError): account_path(retained_runs(self.root),150000.,NOW)

    def test_any_mutation_intent_refuses_automatic_zero_order_resolution(self):
        self.j.intent('entry-test', 'Order/place', {})
        self.finish()
        with self.assertRaisesRegex(ValueError, 'Order activity'): self.resolve()
        self.assertTrue(self.j.reservation.exists())
        self.assertFalse((self.j.path/'RESOLUTION.json').exists())

    def test_nonzero_trade_or_balance_outcome_refused(self):
        self.final['end_balance'] += .01
        self.finish()
        with self.assertRaisesRegex(ValueError, 'zero-order'): self.resolve()

    def test_fresh_account_exposure_history_identity_and_time_are_required(self):
        self.finish()
        for fault in ('balance','position','history','day','stale','too_early','account','permission','window'):
            fresh = deepcopy(self.fresh)
            if fault=='balance': fresh['account']['balance'] += 1
            if fault=='position': fresh['positions_after']['count'] = 1
            if fault=='history': fresh['session_orders']['ids_sha256'] = 'changed'
            if fault=='day': fresh['history_window']['startTimestamp'] = NOW.isoformat()
            if fault=='stale': fresh['finished_at'] = (NOW-timedelta(hours=1)).isoformat()
            if fault=='too_early':
                fresh['started_at'] = NOW.isoformat()
                fresh['finished_at'] = (NOW+timedelta(seconds=1)).isoformat()
                fresh['history_window']['endTimestamp'] = NOW.isoformat()
            if fault=='account': fresh['account']['id'] += 1
            if fault=='permission': fresh['order_permission'] = True
            if fault=='window': fresh['history_window']['endTimestamp'] = NOW.isoformat()
            self.fresh_path.write_text(json.dumps(fresh))
            with self.subTest(fault=fault),self.assertRaises(ValueError): self.resolve()
            self.assertTrue(self.j.reservation.exists())
            self.assertFalse((self.j.path/'RESOLUTION.json').exists())

    def test_expired_readback_does_not_release_reservation(self):
        self.finish()
        with self.assertRaisesRegex(ValueError,'fresh'):
            resolve_zero_order(self.root,self.j.path.name,self.fresh_path,clock=lambda: NOW+timedelta(hours=1))
        self.assertTrue(self.j.reservation.exists())

    def test_modified_resolution_or_original_evidence_blocks_readback(self):
        self.finish(); self.resolve()
        p = self.j.path/'RESOLUTION.json'
        original = p.read_bytes()
        for key in ('plan_digest','final_digest','journal_hash','original_preflight_digest','reservation_sha256'):
            changed = json.loads(original); changed[key] = 'changed'
            p.write_text(json.dumps(changed))
            with self.subTest(key=key),self.assertRaises(ValueError): retained_runs(self.root)
        p.write_bytes(original)
        self.assertTrue(retained_runs(self.root)[0]['resolution_verified'])

    def test_crash_before_reservation_archive_stays_blocked(self):
        self.finish()
        with patch.object(Path,'rename',side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError): self.resolve()
        self.assertTrue(self.j.reservation.exists())
        with self.assertRaises(FileNotFoundError): retained_runs(self.root)
        with self.assertRaises(FileExistsError): RunJournal(self.root,POLICY,'execute',clock=lambda:NOW)

    def test_wrong_reservation_is_not_released(self):
        self.finish()
        self.j.reservation.write_text(json.dumps({'run_id':'other','account_id':POLICY.account_id}))
        with self.assertRaisesRegex(ValueError, 'Reservation identity'): self.resolve()
        self.assertTrue(self.j.reservation.exists())


if __name__ == '__main__': unittest.main()
