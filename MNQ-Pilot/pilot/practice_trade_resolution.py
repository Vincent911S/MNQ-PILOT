"""Offline, append-only resolution of a manual trade or rejected Practice entry.

No broker I/O, automatic trade adoption, order permission or strategy acceptance.
"""
from datetime import datetime, timedelta, timezone
import argparse
import hashlib
import json
import math
from pathlib import Path

from .domain import stamp, trading_day
from .practice_policy import PracticePolicy, reconcile_round_trip
from .practice_records import RUN, artifact, digest, retained_runs, verified_events, write_once
from .practice_smoke_readback import normalize_rows


ROUTES = (('Order/search', 'orders'), ('Trade/search', 'trades'),
          ('Position/searchOpen', 'positions'), ('Order/searchOpen', 'orders'))


def recorded_entry_payload(policy, entry, tag, version):
    expected = policy.payload(entry['entry'], entry['stop_ticks'], entry['target_ticks'], tag,
                              entry['quantity'], candidate_id=entry['candidate_id'], side=entry['side'])
    # Historical v10 journals must be verified under their original wire format,
    # including its now-confirmed short-target sign defect. Never rewrite history.
    if version == 'practice-candidate-v10':
        expected['takeProfitBracket']['ticks'] = entry['target_ticks']
    return expected


def recovery_snapshot(run_id, plan, final, report, created):
    policy = PracticePolicy(**plan['policy'])
    if (report.get('schema_version') != 1 or report.get('mode') != 'READ_ONLY_RECOVERY' or
            report.get('orders_enabled') is not False or report.get('automatic_resume') is not False or
            report.get('run_id') != run_id or report.get('account_id') != policy.account_id or
            report.get('contract_id') != policy.contract_id):
        raise ValueError('Recovery evidence identity mismatch')
    began, ended, at = stamp(report['started_at']), stamp(report['finished_at']), stamp(created)
    if (began < stamp(final['snapshot_at']) or not 0 <= (ended-began).total_seconds() <= 30 or
            not 0 <= (at-ended).total_seconds() <= 900 or
            trading_day(began) != final['trading_day'] or trading_day(at) != final['trading_day']):
        raise ValueError('Require fresh same-session post-failure recovery evidence')
    accounts = report['accounts']
    if len(accounts) != 4:
        raise ValueError('Four balance observations required')
    for row in accounts:
        if (type(row['balance']) not in (int, float) or not math.isfinite(row['balance']) or
                row['balance'] != accounts[0]['balance'] or not began <= stamp(row['at']) <= ended):
            raise ValueError('Balance observations disagree')
    reads = report['reads']
    if len(reads) != 8:
        raise ValueError('Two complete readback rounds required')
    rounds = []
    previous = began
    for number in (1, 2):
        current = {}
        for offset, (route, kind) in enumerate(ROUTES):
            read = reads[(number-1)*4+offset]
            start, end = stamp(read['started_at']), stamp(read['finished_at'])
            if (read.get('round') != number or read.get('endpoint') != route or
                    read.get('validation') != 'PASS' or 'request_error' in read or
                    'validation_error' in read or not previous <= start <= end <= ended):
                raise ValueError('Incomplete or unordered readback evidence')
            previous = end
            rows = normalize_rows(read['rows'], kind, policy.account_id, policy.contract_id,
                                  allow_average_prices=True)
            for row in rows:
                if (stamp(row['creationTimestamp']) < stamp(plan['created_at']) or
                        stamp(row.get('updateTimestamp', row['creationTimestamp'])) > end+timedelta(seconds=1)):
                    raise ValueError('Recovery row outside the run window')
            current[route] = sorted(rows, key=lambda row: row['id'])
        rounds.append(current)
    if rounds[0] != rounds[1]:
        raise ValueError('Readback rounds changed; do not release ownership')
    snapshot = rounds[0]
    if snapshot['Position/searchOpen'] or snapshot['Order/searchOpen']:
        raise ValueError('Position or working orders remain; no automatic adoption')
    return snapshot, accounts[0]['balance']


def reconcile_evidence(run_id, plan, final, events, report, created):
    if (plan['mode'] != 'execute' or not final or final['status'] != 'review_required'
            or final['entries'] != 1 or final['trades'] != [] or final['losses'] != 0):
        raise ValueError('Require one interrupted, unsettled entry')
    policy = PracticePolicy(**plan['policy'])
    selected = [e for e in events if e['event'] == 'entry_plan']
    intents = [e for e in events if e['event'] == 'mutation_intent']
    acks = [e for e in events if e['event'] == 'mutation_ack']
    if (len(selected) != 1 or len(intents) != 1 or len(acks) != 1 or
            any(e['event'] in ('trade_closed', 'entry_unfilled') for e in events)):
        raise ValueError('Ambiguous order ownership; separate reconciliation required')
    chosen = selected[0]['data']; entry = chosen['plan']; tag = chosen['tag']
    intent, ack = intents[0]['data'], acks[0]['data']
    expected = recorded_entry_payload(policy, entry, tag, plan.get('version'))
    if (intent['endpoint'] != 'Order/place' or intent['payload'] != expected or
            intent['key'] != 'entry-'+tag or ack['key'] != intent['key'] or
            not selected[0]['sequence'] < intents[0]['sequence'] < acks[0]['sequence']):
        raise ValueError('Entry intent and acknowledgement mismatch')
    snapshot, end_balance = recovery_snapshot(run_id, plan, final, report, created)
    orders, trades = snapshot['Order/search'], snapshot['Trade/search']
    parent = next((o for o in orders if o['id'] == ack['order_id']), None)
    children = [o for o in orders if o['id'] != ack['order_id']]
    if (len(orders) != 3 or parent is None or parent['customTag'] != tag or
            parent['type'] != 1 or parent['side'] != expected['side'] or
            parent['limitPrice'] != entry['entry'] or
            sorted(o['type'] for o in children) != [1, 4] or
            any(o['side'] != 1-expected['side'] or o['size'] != entry['quantity'] or
                o['creationTimestamp'] != parent['creationTimestamp'] for o in children)):
        raise ValueError('Require uniquely matching parent and native bracket evidence')
    outcome = reconcile_round_trip(orders, trades, parent['id'], entry,
                                    final['start_balance'], end_balance)
    if trading_day(stamp(outcome['closed'])) != final['trading_day']:
        raise ValueError('Cross-session close requires separate account-path review')
    return {'classification': 'manual_intervention', 'strategy_performance_eligible': False,
            'reconciled_flat': True, 'entries': 1, 'losses': int(outcome['net'] < 0),
            'start_balance': final['start_balance'], 'end_balance': end_balance,
            'trading_day': final['trading_day'], 'trade': outcome}


def validate_trade_resolution(run, plan, final, events, resolution):
    interrupted = resolution.get('version') == 5
    if (resolution.get('version') not in (2, 5) or
            resolution.get('status') != ('interrupted_trade_reconciled' if interrupted else 'manual_trade_reconciled') or
            (resolution.get('management_interrupted_confirmed') is not True if interrupted else
             resolution.get('manual_intervention_confirmed') is not True) or
            resolution.get('run_id') != run.name or resolution.get('plan_digest') != digest(plan) or
            resolution.get('final_digest') != digest(final) or
            resolution.get('journal_hash') != events[-1]['hash'] or
            resolution.get('readback_digest') != digest(resolution['readback'])):
        raise ValueError('Trade resolution does not match immutable evidence')
    expected = reconcile_evidence(run.name, plan, final, events, resolution['readback'], resolution['created_at'])
    if interrupted:
        expected['classification'] = 'interrupted_management'
    if resolution.get('outcome') != expected:
        raise ValueError('Trade resolution outcome mismatch')
    return True


def resolve_trade(root, run_id, recovery_path, *, manual_intervention_confirmed=False, clock=None,
                  rejected_entry=False, management_interrupted_confirmed=False):
    if (sum(v is True for v in (manual_intervention_confirmed, rejected_entry, management_interrupted_confirmed)) != 1
            or not RUN.fullmatch(run_id)):
        raise ValueError('Exactly one explicit reconciliation classification required')
    root = Path(root).resolve(); run = root/run_id
    if run.resolve().parent != root:
        raise ValueError('Run outside evidence root')
    records = retained_runs(root)
    record = next(r for r in records if r['run_id'] == run_id)
    if record.get('resolution_verified'):
        raise ValueError('Run already resolved')
    plan, final, events = artifact(run, 'plan.json'), artifact(run, 'FINAL.json'), verified_events(run)
    account_id = plan['policy']['account_id']
    if any(r['run_id'] > run_id and r['mode'] == 'execute' and
           r['plan']['policy']['account_id'] == account_id for r in records):
        raise ValueError('Later execution requires separate account-path review')
    reservation = root/f'account-{account_id}.reservation.json'
    if reservation.resolve().parent != root:
        raise ValueError('Reservation outside root')
    raw = reservation.read_bytes()
    if json.loads(raw) != {'run_id': run_id, 'account_id': account_id}:
        raise ValueError('Reservation identity mismatch')
    archive = run/'resolved-reservation.json'
    if archive.exists() or (run/'RESOLUTION.json').exists():
        raise ValueError('Existing resolution must never be overwritten')
    report = json.loads(Path(recovery_path).read_text(encoding='utf-8'))
    created = (clock or (lambda: datetime.now(timezone.utc)))().isoformat()
    if rejected_entry:
        from .practice_rejected_resolution import reconcile_rejected_evidence, validate_rejected_resolution
    calculate = reconcile_rejected_evidence if rejected_entry else reconcile_evidence
    validate = validate_rejected_resolution if rejected_entry else validate_trade_resolution
    resolution = {'version': 3 if rejected_entry else 5 if management_interrupted_confirmed else 2,
        'status': ('rejected_entry_reconciled' if rejected_entry else
                   'interrupted_trade_reconciled' if management_interrupted_confirmed else 'manual_trade_reconciled'), 'run_id': run_id,
        'manual_intervention_confirmed': manual_intervention_confirmed is True, 'created_at': created, 'plan_digest': digest(plan),
        'final_digest': digest(final), 'journal_hash': events[-1]['hash'],
        'readback': report, 'readback_digest': digest(report),
        'reservation_sha256': hashlib.sha256(raw).hexdigest(),
        'outcome': calculate(run_id, plan, final, events, report, created)}
    if management_interrupted_confirmed:
        resolution['management_interrupted_confirmed'] = True
        resolution['outcome']['classification'] = 'interrupted_management'
    validate(run, plan, final, events, resolution)
    # Durable proof first. Interrupted release stays blocked; never overwrite/retry.
    write_once(run/'RESOLUTION.json', resolution)
    reservation.rename(archive)
    if archive.read_bytes() != raw:
        raise ValueError('Reservation archive verification failed')
    retained_runs(root)
    return resolution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--recovery', required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--manual-intervention', action='store_true')
    mode.add_argument('--rejected-entry', action='store_true')
    mode.add_argument('--interrupted-management', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]/'reports'/'practice-runs'
    resolve_trade(root, args.run, args.recovery, manual_intervention_confirmed=args.manual_intervention,
                  rejected_entry=args.rejected_entry, management_interrupted_confirmed=args.interrupted_management)
    print('Practice outcome reconciled. Original failure preserved; no orders enabled.')


if __name__ == '__main__': main()
