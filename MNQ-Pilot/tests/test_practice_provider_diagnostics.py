from contextlib import redirect_stdout
from dataclasses import asdict
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from pilot.practice_records import error_diagnostic
from pilot.practice_recovery_check import main, collect
from pilot.projectx import ProjectX, ProjectXError, UncertainOrder
from test_practice_candidate import POLICY, NOW


class ProviderDiagnosticsTests(unittest.TestCase):
    def request_rejection(self, response):
        wire = Mock()
        wire.__enter__ = Mock(return_value=wire)
        wire.__exit__ = Mock(return_value=False)
        wire.read.return_value = json.dumps(response).encode()
        with patch('pilot.projectx.urlopen', return_value=wire), self.assertRaises(ProjectXError) as caught:
            ProjectX('test', 'test')._request('Auth/loginKey', {})
        return caught.exception

    def test_auth_codes_are_actionable_without_provider_prose(self):
        for code, reason in ((3, 'AUTH_INVALID_CREDENTIALS'), (7, 'AUTH_AGREEMENTS_REQUIRED'),
                             (9, 'AUTH_SUBSCRIPTION_NOT_FOUND'), (10, 'AUTH_API_KEY_DISABLED')):
            with self.subTest(code=code):
                error = self.request_rejection({'success': False, 'errorCode': code, 'errorMessage': 'private-secret'})
                evidence = error_diagnostic(error)
                self.assertEqual(evidence['provider']['stage'], 'authentication')
                self.assertEqual(evidence['provider']['reason'], reason)
                self.assertEqual(evidence['provider']['errorCode'], code)
                self.assertNotIn('private-secret', str(error) + json.dumps(evidence))

    def test_untrusted_code_and_diagnostic_fields_are_not_saved(self):
        for code in ('private-secret', {}, [], True, -1):
            error = self.request_rejection({'success': False, 'errorCode': code, 'errorMessage': 'private-secret'})
            self.assertNotIn('private-secret', str(error) + json.dumps(error_diagnostic(error)))
            self.assertEqual(error_diagnostic(error)['provider']['reason'], 'AUTH_REJECTED')
        error = ProjectXError('private-secret', diagnostic={
            'stage': 'transport', 'endpoint': 'private-secret', 'reason': 'private-secret',
            'errorCode': 'private-secret', 'http_status': True, 'token': 'private-secret'})
        self.assertEqual(error_diagnostic(error), {'exception': 'ProjectXError', 'provider': {'stage': 'transport'}})

    def test_read_failures_have_metadata_but_mutations_remain_uncertain_without_retry(self):
        for failure, stage in ((HTTPError('https://example.invalid', 401, 'private-secret', {}, None), 'http'),
                               (URLError('private-secret'), 'transport'), (TimeoutError('private-secret'), 'transport')):
            for route in ('Account/search', 'Order/place'):
                with self.subTest(stage=stage, route=route):
                    expected = UncertainOrder if route == 'Order/place' else ProjectXError
                    with patch('pilot.projectx.urlopen', side_effect=failure) as request, self.assertRaises(expected) as caught:
                        ProjectX('test', 'test')._request(route, {})
                    self.assertEqual(request.call_count, 1)
                    if route == 'Account/search':
                        self.assertEqual(error_diagnostic(caught.exception)['provider']['stage'], stage)
                    self.assertNotIn('private-secret', json.dumps(error_diagnostic(caught.exception)))

    def test_blocked_recovery_saves_sanitized_diagnostic_and_clears_client(self):
        with TemporaryDirectory() as tmp:
            reports = Path(tmp)/'runs'; reports.mkdir()
            record = {'run_id': 'test-run', 'mode': 'execute', 'status': 'review_required',
                      'plan': {'policy': asdict(POLICY), 'created_at': NOW.isoformat()}}
            api = Mock(username='private-secret', api_key='private-secret', token='private-secret')
            api.accounts.side_effect = ProjectXError('private-secret', diagnostic={
                'stage': 'authentication', 'endpoint': 'Auth/loginKey',
                'reason': 'AUTH_INVALID_CREDENTIALS', 'errorCode': 3, 'token': 'private-secret'})
            output = StringIO()
            with patch('sys.argv', ['recovery']), patch('pilot.practice_recovery_check.REPORTS', reports), \
                    patch('pilot.practice_recovery_check.retained_runs', return_value=[record]), \
                    patch('pilot.practice_recovery_check.verified_events', return_value=[]), \
                    patch('pilot.credentials.collect_credentials', return_value=('test', 'test')), \
                    patch('pilot.practice_recovery_check.ReadOnlyPracticeClient', return_value=api), redirect_stdout(output):
                self.assertEqual(main(), 1)
            paths = list((Path(tmp)/'practice-recovery').glob('blocked-recovery-*.json'))
            self.assertEqual(len(paths), 1)
            saved = paths[0].read_text()
            self.assertNotIn('private-secret', saved + output.getvalue())
            self.assertFalse(json.loads(saved)['orders_enabled'])
            self.assertEqual(json.loads(saved)['diagnostic']['provider']['errorCode'], 3)
            api.call.assert_not_called()
            self.assertIsNone(api.username); self.assertIsNone(api.api_key); self.assertIsNone(api.token)

    def test_individual_read_failures_keep_endpoint_codes(self):
        api = Mock()
        api.accounts.return_value = [{'id': POLICY.account_id, 'name': POLICY.account_name,
                                      'balance': 150000., 'simulated': True, 'canTrade': True}]
        api.call.side_effect = ProjectXError('private-secret', diagnostic={
            'stage': 'http', 'endpoint': 'Order/search', 'http_status': 429, 'reason': 'HTTP_REQUEST_FAILED'})
        report = collect(api, POLICY, NOW, set(), clock=lambda: NOW)
        self.assertEqual(len(report['reads']), 8)
        self.assertTrue(all(r['diagnostic']['provider']['http_status'] == 429 for r in report['reads']))
        self.assertNotIn('private-secret', json.dumps(report))


if __name__ == '__main__': unittest.main()
