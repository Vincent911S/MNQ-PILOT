"""Narrow read-only grace for initial post-ack history visibility, never a retry."""
from .domain import tick_round


def initial_history_pending(active, snapshot, orders, trades, elapsed):
    # Deadline is anchored to dispatch, never restarted by another incomplete read.
    if (active.get('id') is None or active.get('parent_seen') or
            active.get('fill_at') is not None or active.get('protection_seen') or
            not 0 <= elapsed < 8 or orders or trades):
        return False
    positions, working = snapshot['positions'], snapshot['open']
    if not positions and not working:
        return True  # Unknown outcome; retain owner, grant no mutation permission.
    if not positions and len(working) == 1:
        # The later open-order read can see the acknowledged working parent
        # before the earlier history query's end time includes its creation.
        # This is evidence for another bounded read, never a fill or permission
        # to cancel/resend. Require the exact full, unfilled owned limit order.
        parent = working[0]
        expected = {'id': active['id'], 'customTag': active['tag'],
                    'side': 0 if active['plan']['side'] == 1 else 1,
                    'size': active['plan']['quantity'], 'type': 1, 'status': 1,
                    'limitPrice': active['plan']['entry'], 'stopPrice': None,
                    'fillVolume': 0, 'filledPrice': None}
        return all(parent.get(key) == value for key, value in expected.items())
    if len(positions) != 1 or len(working) != 2:
        return False
    plan = active['plan']; position = positions[0]; side = plan['side']
    if (position['type'] != (1 if side == 1 else 2) or position['size'] != plan['quantity'] or
            side * (position['averagePrice'] - plan['entry']) > 0):
        return False
    stop = tick_round(position['averagePrice'] - side * plan['stop_ticks'] * .25, -side)
    target = tick_round(position['averagePrice'] + side * plan['target_ticks'] * .25, side)
    if len({o['id'] for o in working}) != 2 or active['id'] in {o['id'] for o in working}:
        return False
    for order in working:
        if (order['side'] != (1 if side == 1 else 0) or order['size'] != plan['quantity'] or
                order['status'] != 1 or order['fillVolume'] != 0 or order['filledPrice'] is not None):
            return False
    stops = [o for o in working if o['type'] == 4 and o['customTag'] == active['tag']+'-SL'
             and o['stopPrice'] == stop and o['limitPrice'] is None]
    targets = [o for o in working if o['type'] == 1 and o['customTag'] == active['tag']+'-TP'
               and o['limitPrice'] == target and o['stopPrice'] is None]
    return len(stops) == len(targets) == 1
