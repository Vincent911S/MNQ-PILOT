from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from pilot.agent_contracts import FrozenSignal, config_digest
from pilot.domain import Config, Signal
from pilot.order_intents import (
    IntentError, IntentState, IntentStore, LegReadback, OrderIntent, ReconciliationEvidence,
)
from pilot.practice_execution import (
    PracticeExecutionAdapter, UncertainExecution, assess_practice_risk,
)
from pilot.projectx import ProjectX, ProjectXError
from pilot.risk import AccountSnapshot
from pilot.sessions import PaperConfig


NOW = datetime(2026, 9, 28, 14, tzinfo=timezone.utc)


class FakeProjectX(ProjectX):
    """No network method is reachable; use the real bracket/verification guards."""
    def __init__(self):
        self.practice_id = None
        self.account = {'id': 1, 'balance': 50000.0, 'simulated': True,
                        'canTrade': True, 'name': 'Practice test'}
        self.orders = []
        self.exposure = []
        self.sent = []
        self.fail_on = None
        self.missing_id = False

    def accounts(self):
        return [self.account.copy()]

    def open_orders(self, account_id):
        return self.orders.copy()

    def positions(self, account_id):
        return self.exposure.copy()

    def call(self, path, payload):
        if path != 'Order/place' or payload['accountId'] != self.practice_id:
            raise AssertionError('unexpected mutation or unverified account')
        self.sent.append((path, payload.copy()))
        if len(self.sent) == self.fail_on:
            raise TimeoutError('synthetic lost response, must not be persisted')
        return {} if self.missing_id else {'orderId': len(self.sent), 'success': True}


class IntentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'intents.sqlite3'
        self.store = IntentStore(self.path)
        self.cfg = Config(base_trade_risk=200)
        self.account = AccountSnapshot('1', 'practice', NOW, NOW + timedelta(seconds=10),
            50000.0, 48000.0, 0.0, 0, 0, False, False, False, True, False, None, None,
            config_digest(self.cfg))
        self.signal = FrozenSignal.from_signal(Signal('test', 1, 23000, 22990, .8,
            [0] * 7, [23070, 23100, 23130, 23160], 'fixture', NOW.isoformat()))
        self.approval = self.assess()
        self.intent = self.approval.intent()
        self.api = FakeProjectX()
        self.adapter = PracticeExecutionAdapter(self.api, self.store, self.cfg,
                                                enabled=True, clock=lambda: NOW)
        self.env = patch.dict(os.environ, {'PILOT_PRACTICE_ORDERS': 'YES'})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        # IntentStore retains no SQLite connection; Windows cleanup must succeed.
        self.temp.cleanup()

    def assess(self, **changes):
        args = dict(contract_id='MNQZ6', decision_id='decision-1', code_version='test', as_of=NOW)
        args.update(changes)
        return assess_practice_risk(self.signal, self.cfg, self.account, **args)

    def evidence(self, *, filled=0, status='working', positions=0, orders=1, omit=(), now=NOW):
        stored = self.store.snapshot(self.intent.intent_id)['legs']
        legs = tuple(LegReadback(self.intent.tag(i), row['order_id'] or i + 1,
            row['quantity'], row['quantity'] if filled == 'all' else filled, status,
            self.intent.contract_id, self.intent.plan['side'])
            for i, row in enumerate(stored) if i not in omit)
        return ReconciliationEvidence(self.intent.intent_id, 1, 'MNQZ6', 'readback',
                                       now, legs, positions, orders, account_snapshot_complete=True)

    def test_native_payloads_preserve_original_basket_and_ack_is_not_fill(self):
        result = self.adapter.submit(self.approval)
        self.assertEqual(result['intent']['state'], 'acknowledged')
        self.assertEqual(sum(p['size'] for _, p in self.api.sent), 8)
        self.assertEqual(self.api.sent[0][1]['size'], 4)
        self.assertTrue(all(x['filled'] == 0 for x in result['legs']))
        self.assertTrue(all(p['stopLossBracket']['type'] == 4 for _, p in self.api.sent))
        self.assertFalse(any(x[0] in ('Order/cancel', 'Position/closeContract') for x in self.api.sent))

    def test_default_disabled_and_explicit_local_account_guards(self):
        disabled = PracticeExecutionAdapter(self.api, self.store, self.cfg)
        with self.assertRaises(IntentError):
            disabled.submit(self.approval)
        for name in ('Live account', 'Practice XFA', 'Combine'):
            self.api.account['name'] = name
            with self.assertRaises(ProjectXError):
                self.adapter.submit(self.approval)
        self.api.account['name'] = 'Practice'
        with patch.dict(os.environ, {'PILOT_PRACTICE_ORDERS': 'NO'}):
            with self.assertRaises(ProjectXError):
                self.adapter.submit(self.approval)
        self.assertEqual(self.api.sent, [])

    def test_plan_only_or_shadow_cannot_authorize_practice(self):
        with self.assertRaises(ValueError):
            self.adapter.submit(self.intent)
        with self.assertRaises(ValueError):
            PracticeExecutionAdapter(self.api, self.store, PaperConfig())
        for mode in ('paper', 'independent_trials'):
            with self.assertRaises(IntentError):
                assess_practice_risk(self.signal, self.cfg, replace(self.account, mode=mode),
                    contract_id='MNQZ6', decision_id='d', code_version='test', as_of=NOW)
        self.assertFalse(self.api.sent)

    def test_approval_is_recomputed_and_current_balance_must_match(self):
        plan = self.approval.plan.to_dict()
        plan['quantity'] += 2
        with self.assertRaises((IntentError, ValueError)):
            self.adapter.submit(replace(self.approval, plan=plan))
        self.api.account['balance'] -= 1
        with self.assertRaisesRegex(IntentError, 'balance changed'):
            self.adapter.submit(self.approval)
        self.assertFalse(self.api.sent)

    def test_expired_paused_and_config_changed_are_rejected(self):
        self.adapter.clock = lambda: self.approval.expires_at
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.adapter.clock = lambda: NOW
        self.cfg.max_contracts = 8
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.cfg.max_contracts = 10
        with self.assertRaises(IntentError):
            assess_practice_risk(self.signal, self.cfg, replace(self.account, data_paused=True),
                contract_id='MNQZ6', decision_id='d', code_version='test', as_of=NOW)
        self.assertFalse(self.api.sent)

    def test_unexpected_open_exposure_prevents_dispatch(self):
        self.api.exposure = [{'contractId': 'MNQZ6', 'size': 1}]
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.assertFalse(self.api.sent)

    def test_prepared_payload_is_immutable_and_conflicts_are_rejected(self):
        self.assertTrue(self.store.prepare(self.intent))
        self.assertFalse(self.store.prepare(self.intent))
        changed = replace(self.intent, code_version='other')
        self.assertEqual(changed.intent_id, self.intent.intent_id)
        with self.assertRaises(IntentError):
            self.store.prepare(changed)
        snap = self.store.snapshot(self.intent.intent_id)
        with self.assertRaises(TypeError):
            snap['legs'][0]['quantity'] = 99

    def test_two_connections_claim_only_once(self):
        self.store.prepare(self.intent)
        other = IntentStore(self.path)
        def claim(store):
            try:
                store.claim(self.intent, NOW)
                return True
            except IntentError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, [self.store, other]))
        self.assertEqual(sorted(results), [False, True])

    def test_restart_after_claim_does_not_resend(self):
        self.store.prepare(self.intent)
        self.store.claim(self.intent, NOW)
        reopened = IntentStore(self.path)
        adapter = PracticeExecutionAdapter(self.api, reopened, self.cfg, enabled=True, clock=lambda: NOW)
        with self.assertRaises(IntentError):
            adapter.submit(self.approval)
        self.assertFalse(self.api.sent)
        self.assertEqual(reopened.snapshot(self.intent.intent_id)['intent']['state'], 'dispatching')

    def test_no_send_before_durable_claim(self):
        with patch.object(self.store, 'claim', side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                self.adapter.submit(self.approval)
        self.assertFalse(self.api.sent)

    def test_lost_second_reply_stops_partial_basket_and_never_retries(self):
        self.api.fail_on = 2
        with self.assertRaises(UncertainExecution):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 2)
        snapshot = self.store.snapshot(self.intent.intent_id)
        self.assertEqual(snapshot['intent']['state'], 'unknown')
        self.assertEqual([x['state'] for x in snapshot['legs']],
                         ['acknowledged', 'unknown', 'prepared', 'prepared', 'prepared'])
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 2)
        self.assertNotIn('synthetic lost response', str(snapshot))

    def test_missing_order_id_is_uncertain_not_fill(self):
        self.api.missing_id = True
        with self.assertRaises(UncertainExecution):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.store.snapshot(self.intent.intent_id)['intent']['state'], 'unknown')

    def test_persistence_failure_after_send_preserves_no_retry(self):
        with patch.object(self.store, 'acknowledge', side_effect=OSError('disk unavailable')):
            with self.assertRaises(UncertainExecution):
                self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 1)
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 1)

    def test_uncertainty_persistence_failure_leaves_durable_dispatch_claim(self):
        self.api.fail_on = 1
        with patch.object(self.store, 'finish', side_effect=OSError('disk unavailable')):
            with self.assertRaises(UncertainExecution):
                self.adapter.submit(self.approval)
        self.assertEqual(self.store.snapshot(self.intent.intent_id)['intent']['state'], 'dispatching')
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 1)

    def test_mid_basket_expiry_stops_without_another_mutation(self):
        original = self.api.call
        def after_one(path, payload):
            result = original(path, payload)
            self.adapter.clock = lambda: NOW + timedelta(seconds=10)
            return result
        self.api.call = after_one
        with self.assertRaises(UncertainExecution):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.store.snapshot(self.intent.intent_id)['intent']['state'], 'unknown')

    def test_duplicate_order_id_stops_basket(self):
        original = self.api.call
        def same_id(path, payload):
            original(path, payload)
            return {'orderId': 1, 'success': True}
        self.api.call = same_id
        with self.assertRaises(UncertainExecution):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 2)
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.assertEqual(len(self.api.sent), 2)

    def test_restart_unknown_blocks_a_different_decision_on_same_account(self):
        self.api.fail_on = 1
        with self.assertRaises(UncertainExecution):
            self.adapter.submit(self.approval)
        with self.assertRaises(IntentError):
            IntentStore(self.path).prepare(self.assess(decision_id='new').intent())

    def test_missing_order_is_not_evidence_of_flat_or_rejection(self):
        self.adapter.submit(self.approval)
        evidence = self.evidence(orders=0, omit=(0,))
        state = self.store.reconcile(self.intent, evidence, now=NOW)
        self.assertEqual(state, IntentState.RECONCILIATION_REQUIRED)
        with self.assertRaises(IntentError):
            self.store.prepare(self.assess(decision_id='next').intent())

    def test_partial_and_full_fills_require_positive_evidence(self):
        self.adapter.submit(self.approval)
        evidence = self.evidence()
        first = replace(evidence.legs[0], filled_quantity=1)
        partial = replace(evidence, legs=(first,) + evidence.legs[1:], account_position_quantity=1)
        self.assertEqual(self.store.reconcile(self.intent, partial, now=NOW), IntentState.PARTIALLY_FILLED)
        complete = self.evidence(filled='all', status='filled', positions=8)
        self.assertEqual(self.store.reconcile(self.intent, complete, now=NOW), IntentState.FILLED)
        with self.assertRaises(IntentError):
            self.store.prepare(self.assess(decision_id='next').intent())
        self.assertEqual(len(self.api.sent), 5)

    def test_complete_terminal_flat_readback_releases_account_not_decision_id(self):
        self.adapter.submit(self.approval)
        state = self.store.reconcile(self.intent, self.evidence(status='cancelled', orders=0), now=NOW)
        self.assertEqual(state, IntentState.CLOSED)
        with self.assertRaises(IntentError):
            self.adapter.submit(self.approval)
        self.assertTrue(self.store.prepare(self.assess(decision_id='next').intent()))

    def test_reconciliation_is_readonly_for_broker_and_keeps_protection(self):
        self.adapter.submit(self.approval)
        before = list(self.api.sent)
        self.store.reconcile(self.intent, self.evidence(filled='all', status='filled', positions=8), now=NOW)
        self.assertEqual(self.api.sent, before)

    def test_late_exposure_readback_blocks_a_prepared_next_intent(self):
        self.adapter.submit(self.approval)
        self.store.reconcile(self.intent, self.evidence(status='cancelled', orders=0), now=NOW)
        next_intent = self.assess(decision_id='next').intent()
        self.store.prepare(next_intent)
        self.store.reconcile(self.intent,
            self.evidence(filled='all', status='filled', positions=8), now=NOW)
        with self.assertRaises(IntentError):
            self.store.claim(next_intent, NOW)

    def test_stale_future_wrong_identity_and_conflicting_order_are_rejected(self):
        self.adapter.submit(self.approval)
        evidence = self.evidence()
        variants = [replace(evidence, account_snapshot_complete=False),
                    replace(evidence, account_id=2), replace(evidence, contract_id='OTHER'),
                    replace(evidence, captured_at=NOW + timedelta(seconds=1)),
                    replace(evidence, captured_at=NOW - timedelta(seconds=10)),
                    replace(evidence, legs=(replace(evidence.legs[0], side=-1),) + evidence.legs[1:]),
                    replace(evidence, legs=(replace(evidence.legs[0], contract_id='OTHER'),) + evidence.legs[1:]),
                    replace(evidence, legs=(replace(evidence.legs[0], order_id=999),) + evidence.legs[1:])]
        for changed in variants:
            with self.assertRaises(IntentError):
                self.store.reconcile(self.intent, changed, now=NOW)
        self.assertEqual(self.store.snapshot(self.intent.intent_id)['intent']['state'], 'acknowledged')

    def test_fill_regression_and_duplicate_evidence_rejected(self):
        self.adapter.submit(self.approval)
        self.store.reconcile(self.intent, self.evidence(filled='all', status='filled', positions=8), now=NOW)
        with self.assertRaises(IntentError):
            self.store.reconcile(self.intent, self.evidence(), now=NOW)
        with self.assertRaises(ValueError):
            replace(self.evidence(), legs=self.evidence().legs * 2)

    def test_only_unattempted_intent_can_be_locally_abandoned(self):
        self.store.prepare(self.intent)
        self.store.abandon_unattempted(self.intent, NOW)
        with self.assertRaises(IntentError):
            self.store.claim(self.intent, NOW)
        next_intent = self.assess(decision_id='next').intent()
        self.store.prepare(next_intent)
        self.store.claim(next_intent, NOW)
        with self.assertRaises(IntentError):
            self.store.abandon_unattempted(next_intent, NOW)

    def test_unrelated_runtime_database_is_preserved_and_refused(self):
        path = Path(self.temp.name) / 'runtime.sqlite3'
        db = sqlite3.connect(path)
        try:
            db.execute('CREATE TABLE original(value TEXT)')
            db.execute("INSERT INTO original VALUES('preserve')")
            db.commit()
        finally:
            db.close()
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaises(IntentError):
            IntentStore(path)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
