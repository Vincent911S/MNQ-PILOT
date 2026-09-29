"""Read-only Practice evidence discovery. Never enables or dispatches orders."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import uuid

from .domain import CT, stamp
from .projectx import ProjectX, ProjectXError


class ReadOnlyPracticeClient(ProjectX):
    ENDPOINTS = frozenset({'Auth/loginKey', 'Account/search', 'Contract/available',
                          'Order/searchOpen', 'Order/search', 'Position/searchOpen', 'Trade/search'})

    def _request(self, path, payload):
        if path not in self.ENDPOINTS:
            raise ProjectXError('Practice preflight blocks all order mutations')
        return super()._request(path, payload)

    def call(self, path, payload):
        if path not in self.ENDPOINTS or path == 'Auth/loginKey':
            raise ProjectXError('Practice preflight endpoint refused')
        return super().call(path, payload)

    def verify_practice(self, account_id):
        raise ProjectXError('Preflight cannot enable Practice order permission')


def practice_account(accounts, account_id):
    if type(account_id) is not int or account_id < 1:
        raise ProjectXError('A positive exact Practice account ID is required')
    matches = [a for a in accounts if isinstance(a, dict) and a.get('id') == account_id]
    if len(matches) != 1:
        raise ProjectXError('Practice account identity is missing or ambiguous')
    account = matches[0]
    name = account.get('name', '')
    if (not isinstance(name, str) or 'practice' not in name.lower() or
            any(x in name.lower() for x in ('xfa', 'express', 'combine', 'live', 'funded')) or
            account.get('simulated') is not True or account.get('canTrade') is not True):
        raise ProjectXError('Selected account is not a verified tradeable Practice account')
    balance = account.get('balance')
    if type(balance) not in (int, float) or not math.isfinite(balance):
        raise ProjectXError('Account balance is missing or invalid')
    return {'id': account_id, 'name': name, 'simulated': True, 'canTrade': True, 'balance': balance}


def _rows(api, endpoint, field, account_id, extra=None):
    result = api.call(endpoint, {'accountId': account_id, **(extra or {})})
    if not isinstance(result, dict) or result.get('success') is not True or result.get('errorCode', 0) != 0:
        raise ProjectXError('Readback response was not successful')
    rows = result.get(field)
    if not isinstance(rows, list) or len(rows) > 2000:
        raise ProjectXError('Readback missing, malformed, or exceeds preflight bound')
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] <= 0 or
                type(row.get('accountId')) is not int or row['accountId'] != account_id or row['id'] in ids):
            raise ProjectXError('Readback identity is missing, duplicated or scoped to another account')
        ids.add(row['id'])
    # Store shape/count evidence, not raw account history or free-form server values.
    known = {'id', 'accountId', 'contractId', 'symbolId', 'creationTimestamp', 'updateTimestamp',
             'status', 'type', 'side', 'size', 'limitPrice', 'stopPrice', 'fillVolume', 'filledPrice',
             'customTag', 'price', 'profitAndLoss', 'fees', 'voided', 'orderId', 'averagePrice'}
    return {'count': len(rows), 'fields': sorted({k for row in rows for k in row if k in known}),
            'ids_sha256': hashlib.sha256(json.dumps(sorted(ids)).encode()).hexdigest()}


def collect_preflight(api, account_id, clock=None):
    """Discovery only: repeated REST observations are not atomic broker evidence."""
    now = clock or (lambda: datetime.now(timezone.utc))
    started = stamp(now())
    account = practice_account(api.accounts(), account_id)
    contract = api.select_mnq()
    local = started.astimezone(CT)
    session_start = local.replace(hour=17, minute=0, second=0, microsecond=0)
    if session_start > local:
        session_start -= timedelta(days=1)
    window = {'startTimestamp': session_start.astimezone(timezone.utc).isoformat(),
              'endTimestamp': started.isoformat()}
    first_orders = _rows(api, 'Order/searchOpen', 'orders', account_id)
    first_positions = _rows(api, 'Position/searchOpen', 'positions', account_id)
    history = _rows(api, 'Order/search', 'orders', account_id, window)
    trades = _rows(api, 'Trade/search', 'trades', account_id, window)
    second_orders = _rows(api, 'Order/searchOpen', 'orders', account_id)
    second_positions = _rows(api, 'Position/searchOpen', 'positions', account_id)
    final_account = practice_account(api.accounts(), account_id)
    finished = stamp(now())
    issues = []
    if not 0 <= (finished-started).total_seconds() <= 30:
        issues.append('READBACK_TIME_BOUND_EXCEEDED')
    if account != final_account:
        issues.append('ACCOUNT_CHANGED_DURING_READBACK')
    if any(s['count'] for s in (first_orders, first_positions, second_orders, second_positions)):
        issues.append('EXISTING_EXPOSURE_REQUIRES_OPERATOR_REVIEW')
    if history['count'] or trades['count']:
        issues.append('SESSION_ACTIVITY_REQUIRES_RISK_BASELINE_RECONCILIATION')
    return {'schema_version': 1, 'status': 'BLOCKED' if issues else 'READ_ONLY_PREFLIGHT_PASS',
            'started_at': started.isoformat(), 'finished_at': finished.isoformat(),
            'account': final_account, 'contract': {k: contract[k] for k in ('id', 'name', 'tickSize', 'tickValue')},
            'history_window': window, 'open_orders_before': first_orders, 'positions_before': first_positions,
            'session_orders': history, 'session_trades': trades,
            'open_orders_after': second_orders, 'positions_after': second_positions,
            'issues': issues, 'order_permission': False, 'certified': False,
            'account_snapshot_complete': False,
            'limitations': ['REST reads are sequential, not atomic; stable empty observations do not authorize orders.',
                            'Daily risk floor/counters and history completeness are not established by this check.',
                            'Native protection, actual fills and reconnect recovery remain untested.']}


def main():
    from .credentials import collect_credentials, CredentialInputError
    print('READ-ONLY PRACTICE CHECK. No orders, cancellations, or position changes are possible in this launcher.')
    try:
        username, key = collect_credentials()
        api = ReadOnlyPracticeClient(username, key)
        del username, key
        eligible = []
        for account in api.accounts():
            try:
                eligible.append(practice_account([account], account.get('id')))
            except ProjectXError:
                continue
        if not eligible:
            raise ProjectXError('No eligible Practice account was returned; no order permission enabled')
        print('Eligible Practice accounts (local display only):')
        for account in eligible:
            print(account['id'], account['name'])
        selected = input('Enter the exact Practice account ID to inspect: ').strip()
        if not selected.isdecimal():
            raise ProjectXError('Invalid Practice account ID')
        report = collect_preflight(api, int(selected))
        root = Path(__file__).resolve().parents[1]/'reports'/'practice-certification'
        root.mkdir(parents=True, exist_ok=True)
        path = root/f'preflight-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.json'
        with path.open('x', encoding='utf-8', newline='\n') as output:
            json.dump(report, output, indent=2, allow_nan=False)
        print(report['status'])
        print('Order permission: DISABLED. Certification: PENDING.')
        for issue in report['issues']:
            print(issue)
        print('Local report:', path)
    except (ProjectXError, CredentialInputError) as exc:
        print('Read-only check stopped:', str(exc))
        return 1
    except (KeyboardInterrupt, EOFError):
        print('Read-only check cancelled; no orders enabled.')
        return 1
    except Exception as exc:
        print('Read-only check stopped:', type(exc).__name__, '(details withheld; no orders enabled)')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
