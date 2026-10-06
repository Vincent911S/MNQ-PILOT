"""Offline proof of one definitively rejected, unfilled Practice entry."""
from .domain import stamp
from .practice_policy import PracticePolicy
from .practice_records import digest
from .practice_trade_resolution import recorded_entry_payload, recovery_snapshot


def reconcile_rejected_evidence(run_id, plan, final, events, report, created):
    if (plan['mode'] != 'execute' or not final or final['status'] != 'review_required' or
            final['entries'] != 0 or final['losses'] != 0 or final['trades'] != [] or
            final['start_balance'] != final['end_balance']):
        raise ValueError('Require an interrupted unacknowledged entry')
    selected = [e for e in events if e['event'] == 'entry_plan']
    intents = [e for e in events if e['event'] == 'mutation_intent']
    if (len(selected) != 1 or len(intents) != 1 or
            any(e['event'] in ('mutation_ack', 'trade_closed', 'entry_unfilled') for e in events)):
        raise ValueError('Ambiguous mutation ownership')
    policy = PracticePolicy(**plan['policy'])
    entry, tag = selected[0]['data']['plan'], selected[0]['data']['tag']
    intent = intents[0]['data']
    expected = recorded_entry_payload(policy, entry, tag, plan.get('version'))
    if (intent['endpoint'] != 'Order/place' or intent['payload'] != expected or
            intent['key'] != 'entry-'+tag or selected[0]['sequence'] >= intents[0]['sequence']):
        raise ValueError('Rejected entry intent mismatch')
    snapshot, balance = recovery_snapshot(run_id, plan, final, report, created)
    orders = snapshot['Order/search']
    if len(orders) != 1 or snapshot['Trade/search'] or balance != final['start_balance']:
        raise ValueError('Require one rejected order, no fills and unchanged balance')
    parent = orders[0]
    if (parent['status'] != 5 or parent['fillVolume'] != 0 or parent['filledPrice'] is not None or
            parent['customTag'] != tag or parent['type'] != expected['type'] or
            parent['side'] != expected['side'] or parent['size'] != expected['size'] or
            parent['limitPrice'] != expected['limitPrice'] or parent['stopPrice'] is not None or
            stamp(parent['creationTimestamp']) < stamp(intents[0]['at'])):
        raise ValueError('Rejected parent does not match the owned attempt')
    # Dispatch already consumed a transport slot before the failure. Preserve
    # that conservative attempt count across restarts; do not count a fill/win.
    return {'classification': 'rejected_entry', 'reconciled_flat': True,
            'entries': 1, 'entry_attempts': 1, 'executed_entries': 0, 'losses': 0,
            'start_balance': balance, 'end_balance': balance,
            'trading_day': final['trading_day'], 'rejected_order_id': parent['id']}


def validate_rejected_resolution(run, plan, final, events, resolution):
    if (resolution.get('version') != 3 or resolution.get('status') != 'rejected_entry_reconciled' or
            resolution.get('run_id') != run.name or resolution.get('plan_digest') != digest(plan) or
            resolution.get('final_digest') != digest(final) or
            resolution.get('journal_hash') != events[-1]['hash'] or
            resolution.get('readback_digest') != digest(resolution['readback'])):
        raise ValueError('Rejected-order proof differs from immutable evidence')
    expected = reconcile_rejected_evidence(run.name, plan, final, events, resolution['readback'], resolution['created_at'])
    if expected != resolution.get('outcome'):
        raise ValueError('Rejected-order outcome mismatch')
    return True
