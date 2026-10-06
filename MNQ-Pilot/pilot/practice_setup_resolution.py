"""Offline proof for a blocked startup before preflight; never enables orders."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from .domain import stamp, trading_day
from .practice_policy import account_path
from .practice_records import RUN, artifact, digest, retained_runs, verified_events, write_once
from .practice_trade_resolution import recovery_snapshot


def setup_outcome(run, plan, final, events, blocked, report, created, *, provider_failure=False):
    if (plan['mode'] != 'execute' or final is not None or
            (run/'FINAL.json').exists() or (run/'preflight.json').exists() or
            [e['event'] for e in events] != ['plan', 'blocked'] or
            events[0]['data'] != {'digest': digest(plan)} or
            events[1]['data'] != {'reason': 'ProjectXError' if provider_failure else 'PracticeFault', 'stage': 'setup'} or
            (run/'receipts.jsonl').read_bytes() != b''):
        raise ValueError('Require classified blocked startup before preflight with no activity')
    if (blocked.get('run_id') != run.name or blocked.get('stage') != 'setup' or
            blocked.get('order_attempt_possible') is not False or
            blocked.get('reason') != ('ProjectXError' if provider_failure else 'Approval expired or validity exceeds one day') or
            not stamp(plan['created_at']) <= stamp(blocked['at']) <= stamp(events[-1]['at'])):
        raise ValueError('Require matching blocked-startup diagnostic')
    # This is a recovery anchor, not a fabricated FINAL or historical balance.
    anchor = {'snapshot_at': events[-1]['at'],
              'trading_day': trading_day(stamp(events[-1]['at']))}
    snapshot, balance = recovery_snapshot(run.name, plan, anchor, report, created)
    if any(snapshot.values()):
        raise ValueError('Account activity requires separate reconciliation')
    return {'classification': 'provider_setup_failure' if provider_failure else 'expired_setup', 'reconciled_flat': True,
            'entries': 0, 'losses': 0, 'start_balance': balance, 'end_balance': balance,
            'trading_day': anchor['trading_day']}


def validate_setup_resolution(run, plan, final, events, proof):
    provider_failure = proof.get('version') == 6
    if (proof.get('version') not in (4, 6) or
            proof.get('status') != ('provider_setup_reconciled' if provider_failure else 'expired_setup_reconciled') or
            proof.get('run_id') != run.name or proof.get('plan_digest') != digest(plan) or
            proof.get('journal_hash') != events[-1]['hash'] or
            proof.get('blocked_digest') != digest(proof['blocked']) or
            proof.get('readback_digest') != digest(proof['readback'])):
        raise ValueError('Blocked-startup proof differs from retained evidence')
    outcome = setup_outcome(run, plan, final, events, proof['blocked'], proof['readback'], proof['created_at'], provider_failure=provider_failure)
    if proof.get('outcome') != outcome:
        raise ValueError('Blocked-startup outcome mismatch')
    return True


def resolve_setup(root, run_id, blocked_path, recovery_path, *, clock=None, provider_failure=False):
    if not RUN.fullmatch(run_id):
        raise ValueError('Invalid run identity')
    root = Path(root).resolve(); run = root/run_id
    if run.resolve().parent != root:
        raise ValueError('Run outside evidence root')
    records = retained_runs(root)
    record = next(r for r in records if r['run_id'] == run_id)
    if record.get('resolution_verified'):
        raise ValueError('Run already resolved')
    plan = artifact(run, 'plan.json'); events = verified_events(run)
    account_id = plan['policy']['account_id']
    if any(r['run_id'] > run_id and r['mode'] == 'execute' and
           r['plan']['policy']['account_id'] == account_id for r in records):
        raise ValueError('Later execution requires separate review')
    reservation = root/f'account-{account_id}.reservation.json'
    if reservation.resolve().parent != root:
        raise ValueError('Reservation outside evidence root')
    raw = reservation.read_bytes()
    if json.loads(raw) != {'run_id': run_id, 'account_id': account_id}:
        raise ValueError('Reservation identity mismatch')
    archive = run/'resolved-reservation.json'
    if archive.exists() or (run/'RESOLUTION.json').exists():
        raise ValueError('Never overwrite existing resolution')
    report = json.loads(Path(recovery_path).read_text(encoding='utf-8'))
    blocked = json.loads(Path(blocked_path).read_text(encoding='utf-8'))
    at = (clock or (lambda: datetime.now(timezone.utc)))()
    outcome = setup_outcome(run, plan, record if (run/'FINAL.json').exists() else None,
                            events, blocked, report, at.isoformat(), provider_failure=provider_failure)
    # Require continuity with all earlier evidence; changed balances stay blocked.
    account_path([r for r in records if r['run_id'] != run_id and
                  r['plan']['policy']['account_id'] == account_id], outcome['end_balance'], at)
    proof = {'version': 6 if provider_failure else 4,
             'status': 'provider_setup_reconciled' if provider_failure else 'expired_setup_reconciled', 'run_id': run_id,
             'created_at': at.isoformat(), 'plan_digest': digest(plan),
             'journal_hash': events[-1]['hash'], 'blocked': blocked, 'blocked_digest': digest(blocked),
             'readback': report, 'readback_digest': digest(report), 'outcome': outcome,
             'reservation_sha256': hashlib.sha256(raw).hexdigest()}
    validate_setup_resolution(run, plan, None, events, proof)
    write_once(run/'RESOLUTION.json', proof)
    reservation.rename(archive)
    if archive.read_bytes() != raw:
        raise ValueError('Reservation archive mismatch')
    retained_runs(root)
    return proof
