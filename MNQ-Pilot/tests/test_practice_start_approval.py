from contextlib import ExitStack
from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pilot.practice_candidate import main, validate_start_approval
from pilot.practice_policy import PracticeFault
from test_practice_candidate import NOW, POLICY


class StartApprovalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root/'candidate-manifest.json'
        self.manifest = {'policy': asdict(POLICY), 'source_sha256': {'test': 'hash'},
                         'expires_at': (NOW+timedelta(minutes=5)).isoformat()}
        self.path.write_text(json.dumps(self.manifest))

    def test_expiry_boundary_and_overlong_approval_rejected(self):
        for at in (NOW+timedelta(minutes=5), NOW+timedelta(hours=8), NOW-timedelta(days=2)):
            with self.subTest(at=at), patch('pilot.practice_candidate.now', return_value=at), \
                    patch('pilot.practice_candidate.source_hashes', return_value={'test':'hash'}):
                with self.assertRaisesRegex(PracticeFault, 'Approval expired'):
                    validate_start_approval(self.path, self.manifest)

    def test_revoked_or_replaced_manifest_rejected(self):
        changed = deepcopy(self.manifest)
        changed['policy']['approved'] = False
        self.path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(PracticeFault, 'Local approval changed'):
            validate_start_approval(self.path, self.manifest)

    def test_source_change_rejected(self):
        with patch('pilot.practice_candidate.source_hashes', return_value={'test':'changed'}):
            with self.assertRaisesRegex(PracticeFault, 'Code changed'):
                validate_start_approval(self.path, self.manifest)

    def exercise_main(self, delayed_stage=None, closed=False):
        clock = [NOW]
        preflight = {'account': {'id': POLICY.account_id, 'name': POLICY.account_name,
                      'simulated': True, 'canTrade': True, 'balance': 150000.},
                     'contract': {'id': POLICY.contract_id}, 'issues': [],
                     'session_orders': {}, 'session_trades': {}}
        from pilot.practice_candidate import baseline_fingerprint
        self.manifest['baseline_review'] = baseline_fingerprint(preflight)
        self.path.write_text(json.dumps(self.manifest))
        def delay(stage):
            if delayed_stage == stage:
                clock[0] += timedelta(hours=8)
        def credentials():
            delay('credentials')
            return 'synthetic', 'synthetic'
        reads = [0]
        def read(*args):
            reads[0] += 1
            delay('preflight' if reads[0] == 1 else 'fresh_preflight')
            return deepcopy(preflight)
        def consent(*args):
            delay('consent')
            return f'APPROVE CANDIDATE {POLICY.account_id} FIVE TO TEN MNQ'
        with ExitStack() as stack:
            for name,value in (('REPORTS',self.root),('now',lambda:clock[0]),
                               ('source_hashes',lambda:{'test':'hash'})):
                stack.enter_context(patch('pilot.practice_candidate.'+name,value))
            session = stack.enter_context(patch('pilot.practice_candidate.session_check'))
            if closed: session.side_effect = ValueError('closed')
            creds = stack.enter_context(patch('pilot.credentials.collect_credentials',side_effect=credentials))
            account = stack.enter_context(patch('pilot.practice_candidate.CandidateClient'))
            stack.enter_context(patch('pilot.practice_candidate.collect_preflight',side_effect=read))
            stack.enter_context(patch('pilot.practice_candidate.retained_runs',return_value=[]))
            feed = stack.enter_context(patch('pilot.practice_candidate.CandidateFeed'))
            runner = stack.enter_context(patch('pilot.practice_candidate.CandidateRun'))
            runner.return_value.run.return_value = {'status':'stopped'}
            stack.enter_context(patch('builtins.input',side_effect=consent))
            stack.enter_context(patch('builtins.print'))
            result = main(['--execute'])
            if delayed_stage or closed:
                self.assertEqual(result,1)
                feed.assert_not_called()
                runner.assert_not_called()
                account.return_value.mutate.assert_not_called()
                blocked = json.loads(next(self.root.glob('blocked-*.json')).read_text())
                self.assertFalse(blocked['order_attempt_possible'])
                self.assertIn('Session closed' if closed else 'Approval expired',blocked['reason'])
            else:
                self.assertEqual(result,0)
                feed.return_value.start.assert_called_once()
                runner.return_value.run.assert_called_once()
                self.assertEqual(session.call_count,5)
            if closed:
                creds.assert_not_called()
                self.assertFalse(list(self.root.glob('practice-run-*')))

    def test_expiry_during_credentials_prevents_provider_setup(self):
        self.exercise_main('credentials')

    def test_expiry_during_initial_preflight_prevents_consent_and_feed(self):
        self.exercise_main('preflight')

    def test_expiry_during_console_consent_prevents_feed(self):
        self.exercise_main('consent')

    def test_expiry_during_final_preflight_prevents_feed(self):
        self.exercise_main('fresh_preflight')

    def test_closed_session_rejected_before_credentials_or_reservation(self):
        self.exercise_main(closed=True)

    def test_current_approval_open_session_retains_normal_start(self):
        self.exercise_main()


if __name__ == '__main__': unittest.main()
