from copy import deepcopy
from datetime import timedelta
import json
from unittest.mock import Mock, patch
import unittest

import test_practice_candidate as fixtures
import test_practice_trade_resolution as recovery
from pilot.practice_records import retained_runs, verified_events
from pilot.practice_policy import account_path
from pilot.practice_trade_resolution import resolve_trade


def lagged_snapshot():
    s = fixtures.snapshot()
    s['orders'] = []; s['trades'] = []
    s['open'][0]['customTag'] = 'pilot-candidate-test-SL'
    s['open'][1]['customTag'] = 'pilot-candidate-test-TP'
    return s


class VisibilityTests(unittest.TestCase):
    def setUp(self): fixtures.RunTests.setUp(self)

    def working_parent_snapshot(self):
        parent = fixtures.order(1, 1, 1, 1, 0, limit=23000., tag='pilot-candidate-test')
        return {'orders': [], 'trades': [], 'positions': [], 'open': [parent],
                'account': {'balance': 150000.}}

    def test_working_parent_only_waits_without_mutation_then_normal_fill_management(self):
        self.run.execute = True; self.run.monotonic = lambda: 2
        with patch.object(self.api, 'mutate') as mutation:
            self.run.observe(self.working_parent_snapshot())
            self.assertEqual(self.run.phase, 'entry_reconciling')
            self.assertFalse(self.run.state()['orders_enabled'])
            self.assertEqual(self.api.allowed_cancel, set()); self.assertFalse(self.api.close_allowed)
            self.assertFalse(self.run.active.get('parent_seen', False))
            self.run.monotonic = lambda: 5
            self.run.observe(fixtures.snapshot())
            self.assertEqual(self.run.phase, 'position_open')
            self.run.observe(fixtures.snapshot(True)); self.run.observe(fixtures.snapshot(True))
            mutation.assert_not_called()
        self.assertEqual(self.run.phase, 'observing'); self.assertIsNone(self.run.active)

    def test_working_parent_identity_conflicts_never_get_grace(self):
        for key, value in (('id',99),('customTag','other'),('side',0),('size',5),
                           ('limitPrice',23000.25),('type',4),('status',2),('fillVolume',1),
                           ('filledPrice',23000.),('stopPrice',23001.)):
            s = self.working_parent_snapshot(); s['open'][0][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'Parent absent'):
                self.run.observe(s)

    def test_working_parent_grace_does_not_extend_deadline_or_expiry(self):
        s = self.working_parent_snapshot()
        with patch.object(self.api, 'mutate') as mutation:
            self.run.monotonic = lambda: 7
            self.run.observe(s)
            self.run.monotonic = lambda: 8
            with self.assertRaisesRegex(ValueError, 'Parent absent'): self.run.observe(s)
            mutation.assert_not_called()
        self.assertEqual(self.run.active['sent'], 0)

    def test_history_catchup_restores_original_entry_expiry_without_resend(self):
        s = self.working_parent_snapshot(); self.run.monotonic = lambda: 2
        self.run.observe(s)
        s['orders'] = deepcopy(s['open'])
        with patch.object(self.api, 'mutate') as mutation:
            self.run.monotonic = lambda: 5; self.run.observe(s)
            mutation.assert_not_called()
            self.assertEqual(self.run.phase, 'entry_pending')
            self.run.monotonic = lambda: 15; self.run.observe(s)
            mutation.assert_called_once()
            self.assertEqual(mutation.call_args.args[1:], ('Order/cancel',
                {'accountId': fixtures.POLICY.account_id, 'orderId': 1}))

    def test_recorded_post_ack_shape_waits_read_only_then_manages_and_closes(self):
        self.run.execute = True; self.run.monotonic = lambda: 2
        with patch.object(self.api, 'mutate') as mutation:
            self.run.observe(lagged_snapshot())
            self.assertEqual(self.run.phase, 'entry_reconciling')
            self.assertIsNone(self.run.entry_snapshot)
            self.assertFalse(self.api.close_allowed); self.assertEqual(self.api.allowed_cancel, set())
            self.assertFalse(self.run.state()['orders_enabled'])
            self.assertIsNone(self.run.state()['metrics']['unrealized'])
            self.run.monotonic = lambda: 5
            self.run.observe(fixtures.snapshot())
            self.assertEqual(self.run.phase, 'position_open')
            self.assertEqual(self.run.active['fill_at'], 2)
            self.run.observe(fixtures.snapshot(True)); self.run.observe(fixtures.snapshot(True))
            mutation.assert_not_called()
        self.assertEqual(self.run.phase, 'observing'); self.assertFalse(self.run.stop_requested)
        self.assertEqual(len(self.run.trades), 1); self.assertIsNone(self.run.active)

    def test_missing_parent_deadline_does_not_slide_or_retry(self):
        with patch.object(self.api, 'mutate') as mutation:
            for at in (1, 4, 7):
                self.run.monotonic = lambda: at
                self.run.observe(lagged_snapshot())
            self.run.monotonic = lambda: 8
            with self.assertRaisesRegex(ValueError, 'Parent absent'): self.run.observe(lagged_snapshot())
            mutation.assert_not_called()
        self.assertEqual(sum(e['event']=='entry_history_pending' for e in verified_events(self.j.path)), 1)

    def test_changed_geometry_unowned_partial_or_history_activity_halts_immediately(self):
        for fault in ('tag','stop','size','side','position','trade','history','duplicate'):
            s = lagged_snapshot()
            if fault == 'tag': s['open'][0]['customTag'] = 'other-SL'
            elif fault == 'stop': s['open'][0]['stopPrice'] += .25
            elif fault == 'size': s['open'][0]['size'] = 5
            elif fault == 'side': s['open'][0]['side'] = 1
            elif fault == 'position': s['positions'][0]['size'] = 5
            elif fault == 'trade': s['trades'] = fixtures.snapshot()['trades']
            elif fault == 'history': s['orders'] = fixtures.snapshot()['orders'][1:]
            else: s['open'][1]['id'] = s['open'][0]['id']
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError,'Parent absent'):
                self.run.observe(s)

    def test_parent_disappearance_after_seen_has_no_grace(self):
        self.run.observe(fixtures.snapshot())
        with self.assertRaisesRegex(ValueError,'Parent absent'): self.run.observe(lagged_snapshot())

    def test_empty_outcome_stays_unknown_and_cannot_release_owner(self):
        s = lagged_snapshot(); s['positions'] = []; s['open'] = []
        self.run.observe(s)
        self.assertIsNotNone(self.run.active); self.assertFalse(self.api.close_allowed)
        self.assertEqual(self.api.allowed_cancel, set()); self.assertFalse(self.run.active['protection_seen'])

    def test_pending_worker_cannot_extend_visibility_deadline(self):
        self.run.observe(lagged_snapshot()); self.run.monotonic=lambda:9
        worker=Mock(); worker.pending=True; worker.close.return_value=True
        with patch('pilot.practice_candidate.ReadbackWorker',return_value=worker), \
             patch('pilot.practice_candidate.market_reason',return_value=None), \
             patch.object(self.feed,'snapshot',return_value=fixtures.prices()), \
             patch.object(self.api,'mutate') as mutation:
            result=self.run.run()
        self.assertEqual(result['status'],'review_required')
        self.assertEqual(result['reason'],'Parent absent; reconcile without resending')
        worker.take.assert_not_called(); mutation.assert_not_called()

    def test_two_completed_trades_return_to_scanning_without_resetting_counters(self):
        first_active = deepcopy(self.run.active)
        self.run.entries = self.run.path['entries'] = 1
        self.run.observe(fixtures.snapshot())
        self.run.observe(fixtures.snapshot(True)); self.run.observe(fixtures.snapshot(True))
        self.assertFalse(self.run.stop_requested)
        self.run.active = deepcopy(first_active)
        self.run.active.update(id=101, start_balance=150187.8, tag='pilot-candidate-second')
        self.run.entries = self.run.path['entries'] = 2
        def second(flat):
            s = fixtures.snapshot(flat)
            for o in s['orders']:
                o['id'] += 100
                if o['type'] == 1 and o['side'] == 1: o['customTag'] = 'pilot-candidate-second'
            for t in s['trades']: t['id'] += 100; t['orderId'] += 100
            s['account']['balance'] += 187.8
            return s
        self.run.observe(second(False)); self.run.observe(second(True)); self.run.observe(second(True))
        self.assertIsNone(self.run.active); self.assertEqual(self.run.phase, 'observing')
        self.assertFalse(self.run.stop_requested); self.assertEqual(len(self.run.trades), 2)
        self.assertAlmostEqual(self.run.path['net'], 375.6); self.assertEqual(self.run.path['entries'], 2)


class InterruptedResolutionTests(unittest.TestCase):
    def setUp(self): recovery.TradeResolutionTests.setUp(self)

    def test_interrupted_management_is_not_mislabeled_manual_or_automatic(self):
        self.report_path.write_text(json.dumps(self.report))
        result = resolve_trade(self.root, self.j.path.name, self.report_path,
            management_interrupted_confirmed=True, clock=lambda: fixtures.NOW+timedelta(minutes=3))
        self.assertEqual(result['version'], 5)
        self.assertFalse(result['manual_intervention_confirmed'])
        self.assertEqual(result['outcome']['classification'], 'interrupted_management')
        self.assertFalse(result['outcome']['strategy_performance_eligible'])
        records = retained_runs(self.root)
        self.assertEqual(account_path(records,150187.8,fixtures.NOW)['entries'],1)
        from pilot.practice_desk import recorded_history
        history=recorded_history(self.root,records,123)
        self.assertEqual(history['trades'][0]['classification'],'interrupted_management')
        self.assertFalse(history['trades'][0]['strategy_performance_eligible'])
        self.assertEqual(history['unresolved_runs'],[])


if __name__ == '__main__': unittest.main()
