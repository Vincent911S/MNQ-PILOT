from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilot.practice_policy import account_path
from pilot.practice_records import RunJournal, digest, retained_runs, write_once
from pilot.practice_recovery_check import collect
from pilot.practice_setup_resolution import resolve_setup
from test_practice_candidate import POLICY, NOW


class SetupResolutionTests(unittest.TestCase):
    provider_failure = False

    def setUp(self):
        temp = TemporaryDirectory(); self.addCleanup(temp.cleanup); self.root = Path(temp.name)
        prior = RunJournal(self.root, POLICY, 'execute', clock=lambda: NOW-timedelta(minutes=5))
        try:
            plan = {'mode': 'execute', 'policy': asdict(POLICY), 'created_at': (NOW-timedelta(minutes=5)).isoformat()}
            write_once(prior.path/'plan.json', plan); prior.append('plan', digest=digest(plan))
            prior.finish({'status': 'stopped', 'reconciled_flat': True, 'entries': 2, 'losses': 0,
                          'start_balance': 149900., 'end_balance': 150000., 'trading_day': '2026-10-05'})
        finally: prior.close()
        self.j = RunJournal(self.root, POLICY, 'execute', clock=lambda: NOW)
        plan = {'mode': 'execute', 'policy': asdict(POLICY), 'created_at': NOW.isoformat()}
        write_once(self.j.path/'plan.json', plan); self.j.append('plan', digest=digest(plan))
        self.j.append('blocked', reason='ProjectXError' if self.provider_failure else 'PracticeFault', stage='setup'); self.j.close()
        self.blocked = {'run_id': self.j.path.name, 'stage': 'setup', 'at': NOW.isoformat(),
                        'order_attempt_possible': False, 'reason': 'ProjectXError' if self.provider_failure else 'Approval expired or validity exceeds one day'}
        class API:
            def accounts(inner):
                return [{'id': 123, 'name': POLICY.account_name, 'simulated': True, 'canTrade': True, 'balance': 150000.}]
            def call(inner, route, payload):
                kind = 'trades' if route == 'Trade/search' else 'positions' if route == 'Position/searchOpen' else 'orders'
                return {'success': True, kind: []}
        self.report = collect(API(), POLICY, NOW, set(), clock=lambda: NOW+timedelta(minutes=1))
        self.report['run_id'] = self.j.path.name
        self.at = NOW+timedelta(minutes=2)

    def resolve(self):
        bp = self.root/'blocked.json'; rp = self.root/'recovery.json'
        bp.write_text(json.dumps(self.blocked)); rp.write_text(json.dumps(self.report))
        return resolve_setup(self.root, self.j.path.name, bp, rp, clock=lambda: self.at,
                             provider_failure=self.provider_failure)

    def test_preserves_evidence_and_counters_without_fabricating_final(self):
        original = {p.name: p.read_bytes() for p in self.j.path.iterdir()}
        raw = self.j.reservation.read_bytes(); self.resolve()
        for name, data in original.items(): self.assertEqual((self.j.path/name).read_bytes(), data)
        self.assertFalse((self.j.path/'FINAL.json').exists())
        self.assertEqual((self.j.path/'resolved-reservation.json').read_bytes(), raw)
        self.assertFalse(self.j.reservation.exists())
        path = account_path(retained_runs(self.root), 150000., self.at)
        self.assertEqual((path['entries'], path['net'], path['losses']), (2, 100., 0))
        with self.assertRaises(ValueError): self.resolve()

    def test_rejects_activity_balance_change_or_unreliable_readback(self):
        original = deepcopy(self.report)
        for fault in ('balance', 'request', 'round', 'account', 'rows', 'stale'):
            self.report = deepcopy(original); self.at = NOW+timedelta(minutes=2)
            if fault == 'balance':
                for a in self.report['accounts']: a['balance'] += 10
            elif fault == 'request': self.report['reads'][0]['request_error'] = 'Timeout'
            elif fault == 'round': self.report['reads'].pop()
            elif fault == 'account': self.report['account_id'] += 1
            elif fault == 'rows': self.report['reads'][0]['rows'] = [{'id': 1}]
            else: self.at += timedelta(minutes=20)
            with self.subTest(fault=fault), self.assertRaises(ValueError): self.resolve()
            self.assertTrue(self.j.reservation.exists()); self.assertFalse((self.j.path/'RESOLUTION.json').exists())

    def test_preflight_or_receipts_or_final_cannot_use_setup_resolution(self):
        for name, value in (('preflight.json', b'{}'), ('FINAL.json', b'{}'), ('receipts.jsonl', b'{}\n')):
            p = self.j.path/name; original = p.read_bytes() if p.exists() else None; p.write_bytes(value)
            with self.subTest(name=name), self.assertRaises((ValueError, KeyError)): self.resolve()
            if original is None: p.unlink()
            else: p.write_bytes(original)
            self.assertTrue(self.j.reservation.exists())

    def test_order_intent_in_valid_hash_chain_refused(self):
        from pilot.practice_records import verified_events
        events = verified_events(self.j.path)
        row = {'sequence': 3, 'previous': events[-1]['hash'], 'at': NOW.isoformat(),
               'event': 'mutation_intent', 'data': {}}
        row['hash'] = digest(row)
        with (self.j.path/'events.jsonl').open('a') as stream: stream.write(json.dumps(row)+'\n')
        with self.assertRaises(ValueError): self.resolve()
        self.assertTrue(self.j.reservation.exists())

    def test_diagnostic_claim_or_tampered_outcome_refused(self):
        self.blocked['order_attempt_possible'] = True
        with self.assertRaises(ValueError): self.resolve()
        self.blocked['order_attempt_possible'] = False
        self.resolve(); p = self.j.path/'RESOLUTION.json'; proof = json.loads(p.read_text())
        proof['outcome']['entries'] = -2; p.write_text(json.dumps(proof))
        with self.assertRaises(ValueError): retained_runs(self.root)

    def test_archive_failure_preserves_lock_and_blocks_restart(self):
        with patch.object(Path, 'rename', side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError): self.resolve()
        self.assertTrue(self.j.reservation.exists())
        with self.assertRaises(FileNotFoundError): retained_runs(self.root)


class ProviderSetupResolutionTests(SetupResolutionTests):
    # Exercise the same preservation and refusal paths under the distinct proof.
    provider_failure = True

    def test_provider_classification_requires_explicit_matching_evidence(self):
        self.blocked['reason'] = 'Approval expired or validity exceeds one day'
        with self.assertRaises(ValueError): self.resolve()
        self.blocked['reason'] = 'ProjectXError'
        self.provider_failure = False
        with self.assertRaises(ValueError): self.resolve()
        self.provider_failure = True
        proof = self.resolve()
        self.assertEqual(proof['version'], 6)
        self.assertEqual(proof['status'], 'provider_setup_reconciled')
        self.assertEqual(proof['outcome']['classification'], 'provider_setup_failure')
        from pilot.practice_records import review_runs
        self.assertTrue(any('provider setup failures' in s for s in review_runs(retained_runs(self.root))['observations']))


if __name__ == '__main__': unittest.main()
