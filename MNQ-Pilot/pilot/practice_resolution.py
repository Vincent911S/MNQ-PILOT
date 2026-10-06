"""Append-only resolution of finalized zero-order Practice failures. No broker I/O."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path

from .domain import stamp
from .practice_preflight import practice_account
from .projectx import ProjectXError
from .practice_records import RUN, artifact, digest, retained_runs, verified_events, write_once


def validate_resolution(run, plan, final, events, resolution):
    """Validate historical proof, not a reusable permission to send orders."""
    if resolution.get('version') in (4, 6):
        from .practice_setup_resolution import validate_setup_resolution
        return validate_setup_resolution(run, plan, final, events, resolution)
    if resolution.get('version') == 3:
        from .practice_rejected_resolution import validate_rejected_resolution
        return validate_rejected_resolution(run, plan, final, events, resolution)
    if resolution.get('version') in (2, 5):
        from .practice_trade_resolution import validate_trade_resolution
        return validate_trade_resolution(run, plan, final, events, resolution)
    if (plan['mode'] != 'execute' or not final or final.get('status') != 'review_required' or
            final.get('entries') != 0 or final.get('losses') != 0 or
            final.get('trades') != [] or final.get('order_ids') != [] or final.get('trade_ids') != [] or
            final.get('position') is not None or final.get('orders') != [] or
            final['start_balance'] != final['end_balance']):
        raise ValueError('Only finalized zero-order failures can use this resolution')
    if any(e['event'] in ('mutation_intent', 'mutation_ack', 'entry_plan', 'trade_closed', 'entry_unfilled') for e in events):
        raise ValueError('Order activity requires separate operator reconciliation')
    if (resolution.get('version') != 1 or resolution.get('status') != 'zero_order_reconciled' or
            resolution.get('run_id') != run.name or resolution.get('plan_digest') != digest(plan) or
            resolution.get('final_digest') != digest(final) or
            resolution.get('journal_hash') != events[-1]['hash']):
        raise ValueError('Resolution does not match retained run evidence')
    before = artifact(run, 'preflight.json')
    if resolution.get('original_preflight_digest') != digest(before):
        raise ValueError('Original preflight changed')
    after = resolution['readback']
    if after.get('schema_version') != 1 or after.get('order_permission') is not False:
        raise ValueError('Expected read-only preflight evidence')
    account_id = plan['policy']['account_id']
    expected_name = plan['policy']['account_name']
    for evidence in (before, after):
        try:
            account = practice_account([evidence['account']], account_id)
        except ProjectXError:
            raise ValueError('Resolution account identity invalid') from None
        if (account['name'] != expected_name or account['balance'] != final['end_balance'] or
                evidence['contract']['id'] != plan['policy']['contract_id'] or
                any(evidence[key]['count'] != 0 for key in
                    ('open_orders_before', 'positions_before', 'open_orders_after', 'positions_after')) or
                set(evidence['issues']) - {'SESSION_ACTIVITY_REQUIRES_RISK_BASELINE_RECONCILIATION'}):
            raise ValueError('Resolution account, balance or exposure check failed')
    if before['history_window']['startTimestamp'] != after['history_window']['startTimestamp']:
        raise ValueError('Same-session history required; use separate cross-session reconciliation')
    for key in ('session_orders', 'session_trades'):
        if before[key] != after[key]:
            raise ValueError('Account history changed; zero-order resolution refused')
    began, ended = stamp(after['started_at']), stamp(after['finished_at'])
    created = stamp(resolution['created_at'])
    if (stamp(after['history_window']['endTimestamp']) != began or
            began < stamp(final['snapshot_at']) or not 0 <= (ended-began).total_seconds() <= 30 or
            not 0 <= (created-ended).total_seconds() <= 900):
        raise ValueError('Resolution requires a fresh post-failure read-only check')
    return True


def resolve_zero_order(root, run_id, preflight_path, clock=None):
    root = Path(root).resolve()
    if not RUN.fullmatch(run_id):
        raise ValueError('Invalid run identity')
    records = retained_runs(root)  # Verify all immutable plans, journals, finals and receipts.
    record = next(r for r in records if r['run_id'] == run_id)
    if record.get('resolution_verified'):
        raise ValueError('Run is already resolved')
    run = root/run_id
    if run.resolve().parent != root:
        raise ValueError('Run outside evidence root')
    plan = artifact(run, 'plan.json')
    final = artifact(run, 'FINAL.json')
    events = verified_events(run)
    account_id = plan['policy']['account_id']
    later = [r for r in records if r['run_id'] > run_id and r['mode'] == 'execute'
             and r['plan']['policy']['account_id'] == account_id]
    if later:
        raise ValueError('Later execution exists; manual account-path review required')
    reservation = root/f'account-{account_id}.reservation.json'
    if reservation.resolve().parent != root:
        raise ValueError('Reservation outside evidence root')
    raw = reservation.read_bytes()
    if json.loads(raw) != {'run_id': run_id, 'account_id': account_id}:
        raise ValueError('Reservation identity does not match failed run')
    archive = run/'resolved-reservation.json'
    if archive.exists() or (run/'RESOLUTION.json').exists():
        raise ValueError('Existing resolution artifacts require review; never overwrite')
    resolution = {'version': 1, 'status': 'zero_order_reconciled', 'run_id': run_id,
        'created_at': (clock or (lambda: datetime.now(timezone.utc)))().isoformat(),
        'plan_digest': digest(plan), 'final_digest': digest(final), 'journal_hash': events[-1]['hash'],
        'original_preflight_digest': digest(artifact(run, 'preflight.json')),
        'readback': json.loads(Path(preflight_path).read_text(encoding='utf-8')),
        'reservation_sha256': hashlib.sha256(raw).hexdigest()}
    validate_resolution(run, plan, final, events, resolution)
    # Persist proof before releasing the mutex. A crash between steps remains
    # blocked and requires review; neither operation is retried or overwritten.
    write_once(run/'RESOLUTION.json', resolution)
    reservation.rename(archive)
    if archive.read_bytes() != raw:
        raise ValueError('Archived reservation verification failed')
    retained_runs(root)
    return resolution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--preflight', required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]/'reports'/'practice-runs'
    resolve_zero_order(root, args.run, args.preflight)
    print('Zero-order failure reconciled. Original FINAL preserved; no orders enabled.')


if __name__ == '__main__': main()
