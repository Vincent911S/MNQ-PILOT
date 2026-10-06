"""Read-only evidence for a halted Practice run. Never resumes or changes orders."""
from datetime import datetime, timezone, timedelta
import argparse
import math
from pathlib import Path
import re
import uuid

from .domain import stamp
from .practice_candidate import REPORTS
from .practice_policy import PracticePolicy
from .practice_preflight import ReadOnlyPracticeClient
from .practice_records import retained_runs, verified_events, write_once
from .practice_smoke_readback import normalize_rows, _FIELDS


def safe_rows(rows, kind, policy, owned_tags):
    """Only typed market/account fields; never unknown strings or response bodies."""
    if not isinstance(rows, list) or len(rows) > 2000:
        return None
    result = []
    for row in rows:
        if not isinstance(row, dict):
            result.append({'invalid_row_type': type(row).__name__})
            continue
        kept = {}
        for key in _FIELDS[kind]:
            if key not in row:
                continue
            value = row[key]
            if value is None or type(value) is bool or type(value) is int:
                kept[key] = value
            elif type(value) is float:
                kept[key] = value if math.isfinite(value) else {'invalid_number': True}
            elif isinstance(value, str):
                if key == 'contractId' and value == policy.contract_id:
                    kept[key] = value
                elif key == 'symbolId' and value == 'F.US.MNQ':
                    kept[key] = value
                elif key == 'customTag' and value in owned_tags:
                    kept[key] = value
                elif key in ('creationTimestamp', 'updateTimestamp') and len(value) <= 64:
                    try:
                        stamp(value)
                        kept[key] = value
                    except (TypeError, ValueError):
                        kept[key] = '[invalid_timestamp]'
                else:
                    kept[key] = '[redacted_string]'
            else:
                kept[key] = {'invalid_type': type(value).__name__}
        result.append(kept)
    return result


def collect(api, policy, since, owned_tags, clock=lambda: datetime.now(timezone.utc)):
    """Two sequential read-only rounds; not an atomic or certified snapshot."""
    report = {'schema_version': 1, 'mode': 'READ_ONLY_RECOVERY', 'orders_enabled': False,
              'started_at': clock().isoformat(), 'contract_id': policy.contract_id,
              'account_id': policy.account_id, 'reads': [], 'accounts': [],
              'automatic_resume': False}
    for round_number in (1, 2):
        account = policy.account(api.accounts())
        report['accounts'].append({'at': clock().isoformat(), 'balance': account['balance']})
        for endpoint, kind in (('Order/search', 'orders'), ('Trade/search', 'trades'),
                               ('Position/searchOpen', 'positions'), ('Order/searchOpen', 'orders')):
            payload = {'accountId': policy.account_id}
            if endpoint in ('Order/search', 'Trade/search'):
                payload.update(startTimestamp=since.isoformat(), endTimestamp=clock().isoformat())
            item = {'round': round_number, 'endpoint': endpoint, 'started_at': clock().isoformat()}
            try:
                response = api.call(endpoint, payload)
                if not isinstance(response, dict) or response.get('success') is not True or response.get('errorCode', 0) != 0:
                    raise ValueError('Readback unsuccessful')
                rows = response.get(kind)
                item['rows'] = safe_rows(rows, kind, policy, owned_tags)
                try:
                    normalized = normalize_rows(rows, kind, policy.account_id, policy.contract_id,
                                                allow_average_prices=True)
                    for row in normalized:
                        created = stamp(row['creationTimestamp'])
                        updated = stamp(row.get('updateTimestamp', row['creationTimestamp']))
                        if created < since or updated > clock() + timedelta(seconds=1):
                            raise ValueError('Readback timestamp outside the test window')
                    item['validation'] = 'PASS'
                except ValueError as error:
                    # These messages originate only in our fixed-field validators.
                    item['validation'] = 'FAIL'
                    item['validation_error'] = str(error)
            except Exception as error:
                item['request_error'] = type(error).__name__
            item['finished_at'] = clock().isoformat()
            report['reads'].append(item)
        account = policy.account(api.accounts())
        report['accounts'].append({'at': clock().isoformat(), 'balance': account['balance']})
    report['finished_at'] = clock().isoformat()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run')
    args = parser.parse_args()
    api = None
    try:
        records = retained_runs(REPORTS)
        executed = [r for r in records if r['mode'] == 'execute']
        record = next(r for r in executed if r['run_id'] == args.run) if args.run else executed[-1]
        if record['status'] != 'review_required':
            raise ValueError('Require a halted run; leave active runs untouched')
        policy = PracticePolicy(**record['plan']['policy'])
        events = verified_events(REPORTS/record['run_id'])
        tags = {e['data']['tag'] for e in events if e['event'] == 'entry_plan'}
        if any(not re.fullmatch(r'pilot-candidate-[a-f0-9]{32}', tag) for tag in tags):
            raise ValueError('Invalid retained entry identity')
        from .credentials import collect_credentials
        username, key = collect_credentials()
        api = ReadOnlyPracticeClient(username, key)
        del username, key
        print('READ-ONLY recovery check. Orders and manual brackets will not be changed.', flush=True)
        report = collect(api, policy, stamp(record['plan']['created_at']), tags)
        report['run_id'] = record['run_id']
        root = REPORTS.parent/'practice-recovery'
        root.mkdir(exist_ok=True)
        path = root/('recovery-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8] + '.json')
        write_once(path, report)
        for row in report['reads']:
            print('Round', row['round'], row['endpoint'], row.get('validation', 'REQUEST_FAILED'),
                  row.get('validation_error', row.get('request_error', '')))
        print('Evidence saved:', path)
        print('Automatic management remains stopped; no order permission enabled.')
        return 0
    except (Exception, KeyboardInterrupt) as error:
        print('Read-only recovery stopped:', type(error).__name__, '; no orders changed.')
        return 1
    finally:
        if api:
            api.token = api.api_key = api.username = None


if __name__ == '__main__':
    raise SystemExit(main())
