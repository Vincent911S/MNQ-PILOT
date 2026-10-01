from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from pilot.practice_preflight import ReadOnlyPracticeClient, collect_preflight, practice_account, account_discovery
from pilot.projectx import ProjectX, ProjectXError

NOW = datetime(2026, 9, 28, 20, tzinfo=timezone.utc)
ACCOUNT = {'id': 123, 'name': 'Practice', 'simulated': True, 'canTrade': True, 'balance': 50000}


class FakeAPI:
    def __init__(self):
        self.account = deepcopy(ACCOUNT)
        self.rows = {'orders': [], 'positions': [], 'trades': []}
        self.calls = []

    def accounts(self):
        return [deepcopy(self.account)]

    def select_mnq(self):
        return {'id': 'CON.F.US.MNQ.Z26', 'name': 'MNQZ6', 'tickSize': .25, 'tickValue': .5}

    def call(self, path, payload):
        self.calls.append((path, payload))
        field = 'orders' if path.startswith('Order/') else 'positions' if path.startswith('Position/') else 'trades'
        return {'success': True, 'errorCode': 0, field: deepcopy(self.rows[field])}


class PreflightTests(unittest.TestCase):
    def test_prac_v2_label_reaches_read_only_preflight(self):
        for name in ('PRAC-V2-123456 -78901234', 'PRAC-V2-123456-78901234', 'PRAC-V2-123456'):
            api = FakeAPI()
            api.account['name'] = name
            self.assertEqual(account_discovery([api.account])[0]['reasons'], [])
            report = collect_preflight(api, 123, lambda: NOW)
            self.assertEqual(report['status'], 'READ_ONLY_PREFLIGHT_PASS')
            self.assertFalse(report['order_permission'])
            self.assertFalse(report['certified'])

    def test_prac_v2_partial_prohibited_or_invalid_names_fail(self):
        for name in ('PRAC', 'PRAC-V2-', 'XFA-PRAC-V2-123-456',
                     'PRAC-V2-123-456-Funded', 'PRAC-V2-abc-456', 'PRAC-V2-123-456-extra'):
            with self.subTest(name=name), self.assertRaises(ProjectXError):
                practice_account([{**ACCOUNT, 'name': name}], 123)
        with self.assertRaises(ProjectXError):
            practice_account([{**ACCOUNT, 'name': 'PRAC-V2-123-456', 'simulated': False}], 123)

    def test_prac_alias_does_not_change_broker_authorization(self):
        api = ProjectX('local', 'local')
        with patch.dict('os.environ', {'PILOT_PRACTICE_ORDERS': 'YES'}), \
                patch.object(api, 'accounts', return_value=[{**ACCOUNT, 'name': 'PRAC-V2-123-456'}]):
            with self.assertRaises(ProjectXError):
                api.verify_practice(123)
            self.assertIsNone(api.practice_id)

    def test_discovery_explains_missing_fields_without_raw_names_or_secrets(self):
        account = {'id': 123, 'name': 'Private-Combine-name', 'canTrade': True, 'secret': 'never-output'}
        result = account_discovery([account])[0]
        self.assertIn('SIMULATED_FIELD_MISSING', result['reasons'])
        self.assertIn('PROHIBITED_ACCOUNT_CLASS', result['reasons'])
        self.assertIn('BALANCE_MISSING_OR_INVALID', result['reasons'])
        self.assertNotIn('Private-Combine-name', str(result))
        self.assertNotIn('never-output', str(result))
        self.assertEqual(account_discovery([ACCOUNT])[0]['reasons'], [])

    def test_discovery_empty_and_malformed_accounts_remain_blocked(self):
        self.assertEqual(account_discovery([]), [])
        self.assertEqual(account_discovery([None])[0]['reasons'], ['MALFORMED_ACCOUNT_ROW'])
        with self.assertRaises(ProjectXError):
            account_discovery(None)

    def test_empty_account_is_discovery_only_never_authority(self):
        api = FakeAPI()
        report = collect_preflight(api, 123, lambda: NOW)
        self.assertEqual(report['status'], 'READ_ONLY_PREFLIGHT_PASS')
        for key in ('certified', 'order_permission', 'account_snapshot_complete'):
            self.assertIs(report[key], False)
        self.assertEqual(len(api.calls), 6)
        self.assertTrue(all(path in ProjectX.READ for path, _ in api.calls))
        self.assertEqual(report['history_window']['startTimestamp'], '2026-09-27T22:00:00+00:00')

    def test_blocks_all_mutations_even_if_existing_flags_or_verified_id(self):
        with patch.dict('os.environ', {'PILOT_PRACTICE_ORDERS': 'YES'}):
            api = ReadOnlyPracticeClient('local', 'local')
            api.practice_id = 123
            with patch.object(ProjectX, '_request') as request:
                for path in ProjectX.WRITE:
                    with self.subTest(path=path), self.assertRaises(ProjectXError):
                        api.call(path, {'accountId': 123})
                    with self.assertRaises(ProjectXError):
                        api._request(path, {'accountId': 123})
                with self.assertRaises(ProjectXError):
                    api.verify_practice(123)
                request.assert_not_called()

    def test_rejects_ambiguous_nonpractice_and_bad_boolean_accounts(self):
        for field, value in [('name', 'Practice XFA'), ('name', 'Combine'), ('simulated', 1),
                             ('canTrade', False), ('balance', float('nan'))]:
            bad = {**ACCOUNT, field: value}
            with self.subTest(field=field, value=value), self.assertRaises(ProjectXError):
                practice_account([bad], 123)
        with self.assertRaises(ProjectXError):
            practice_account([ACCOUNT, ACCOUNT], 123)

    def test_exposure_and_session_activity_block_without_cleanup(self):
        api = FakeAPI()
        api.rows['orders'] = [{'id': 1, 'accountId': 123, 'customTag': 'not-persisted'}]
        report = collect_preflight(api, 123, lambda: NOW)
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertNotIn('not-persisted', str(report))
        self.assertIn('SESSION_ACTIVITY_REQUIRES_RISK_BASELINE_RECONCILIATION', report['issues'])
        self.assertTrue(all(path in ProjectX.READ for path, _ in api.calls))

    def test_malformed_wrong_account_duplicate_and_oversize_fail(self):
        for rows in (None, [{'id': 1, 'accountId': 999}], [{'id': 1}],
                     [{'id': 1, 'accountId': 123}]*2, [{}]*2001):
            api = FakeAPI()
            api.rows['orders'] = rows
            with self.subTest(rows_type=type(rows)), self.assertRaises(ProjectXError):
                collect_preflight(api, 123, lambda: NOW)

    def test_stale_and_changing_account_are_blocked(self):
        api = FakeAPI()
        with patch.object(api, 'accounts', side_effect=[[ACCOUNT], [{**ACCOUNT, 'balance': 50001}]]):
            report = collect_preflight(api, 123, lambda: NOW)
        self.assertIn('ACCOUNT_CHANGED_DURING_READBACK', report['issues'])
        clock = iter([NOW, NOW+timedelta(seconds=31)])
        report = collect_preflight(FakeAPI(), 123, lambda: next(clock))
        self.assertIn('READBACK_TIME_BOUND_EXCEEDED', report['issues'])

    def test_failed_read_is_not_interpreted_as_empty(self):
        api = FakeAPI()
        with patch.object(api, 'call', return_value={'success': False, 'orders': []}):
            with self.assertRaises(ProjectXError):
                collect_preflight(api, 123, lambda: NOW)


if __name__ == '__main__':
    unittest.main()
