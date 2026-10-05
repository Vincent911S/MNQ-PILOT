"""Pure validation and evaluation of bounded Practice smoke-test evidence.

This module performs no broker I/O.  Missing provider values remain ``None`` and
can never be converted into evidence of a zero fill, fee, or P&L.
"""
from datetime import datetime, timezone
import math


MAX_ROWS = 2000
TICK = .25
POINT_VALUE = 2.0
TERMINAL_STATUSES = frozenset({2, 3, 4, 5})

_FIELDS = {
    'orders': frozenset({'id', 'accountId', 'contractId', 'symbolId',
                         'creationTimestamp', 'updateTimestamp', 'status', 'type',
                         'side', 'size', 'limitPrice', 'stopPrice', 'fillVolume',
                         'filledPrice', 'customTag'}),
    'positions': frozenset({'id', 'accountId', 'contractId', 'creationTimestamp',
                            'type', 'size', 'averagePrice'}),
    'trades': frozenset({'id', 'accountId', 'contractId', 'creationTimestamp',
                         'price', 'profitAndLoss', 'fees', 'side', 'size',
                         'voided', 'orderId'}),
}


def _integer(value, name, *, minimum=1, allowed=None):
    if type(value) is not int or value < minimum or (allowed is not None and value not in allowed):
        raise ValueError(f'{name} is invalid')
    return value


def _number(value, name, *, positive=False, nullable=False):
    if value is None and nullable:
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'{name} is invalid')
    result = float(value)
    if positive and result <= 0:
        raise ValueError(f'{name} must be positive')
    return result


def _timestamp(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        raise ValueError(f'{name} is invalid')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError(f'{name} is invalid') from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f'{name} must include an offset')
    return parsed.astimezone(timezone.utc).isoformat()


def _tick_price(value, name, *, nullable=False):
    result = _number(value, name, positive=True, nullable=nullable)
    if result is not None and abs(result / TICK - round(result / TICK)) > 1e-8:
        raise ValueError(f'{name} is not MNQ tick aligned')
    return result


def _required(row, names):
    missing = [name for name in names if name not in row]
    if missing:
        raise ValueError('missing required field: '+missing[0])


def _base(row, account_id, contract_id):
    _required(row, ('id', 'accountId', 'contractId', 'creationTimestamp'))
    if row['accountId'] != account_id or type(row['accountId']) is not int:
        raise ValueError('accountId does not match the bounded account')
    if row['contractId'] != contract_id or not isinstance(row['contractId'], str):
        raise ValueError('contractId does not match the bounded contract')
    return {
        'id': _integer(row['id'], 'id'),
        'accountId': account_id,
        'contractId': contract_id,
        'creationTimestamp': _timestamp(row['creationTimestamp'], 'creationTimestamp'),
    }


def _average_price(value, name, quantity, *, nullable=False):
    result = _number(value, name, positive=True, nullable=nullable)
    if result is not None:
        _integer(quantity, 'average quantity')
        ticks = result * quantity / TICK
        if abs(ticks - round(ticks)) > .0001:
            raise ValueError(f'{name} cannot represent tick-aligned fills')
    return result


def _order(row, account_id, contract_id, *, allow_average_prices=False):
    _required(row, ('status', 'type', 'side', 'size', 'limitPrice', 'stopPrice',
                    'fillVolume', 'filledPrice', 'updateTimestamp', 'customTag'))
    result = _base(row, account_id, contract_id)
    updated = _timestamp(row['updateTimestamp'], 'updateTimestamp')
    if datetime.fromisoformat(updated) < datetime.fromisoformat(result['creationTimestamp']):
        raise ValueError('updateTimestamp precedes creationTimestamp')
    result.update({
        'updateTimestamp': updated,
        'status': _integer(row['status'], 'status', minimum=0, allowed=set(range(7))),
        'type': _integer(row['type'], 'type', allowed=set(range(1, 8))),
        'side': _integer(row['side'], 'side', minimum=0, allowed={0, 1}),
        'size': _integer(row['size'], 'size'),
        'limitPrice': _tick_price(row['limitPrice'], 'limitPrice', nullable=True),
        'stopPrice': _tick_price(row['stopPrice'], 'stopPrice', nullable=True),
        'fillVolume': _integer(row['fillVolume'], 'fillVolume', minimum=0),
        'filledPrice': (_average_price(row['filledPrice'], 'filledPrice', row['fillVolume'], nullable=True)
                        if allow_average_prices else _tick_price(row['filledPrice'], 'filledPrice', nullable=True)),
    })
    if result['fillVolume'] > result['size']:
        raise ValueError('fillVolume exceeds size')
    if result['fillVolume'] == 0 and result['filledPrice'] is not None:
        raise ValueError('unfilled order has filledPrice')
    if result['fillVolume'] > 0 and result['filledPrice'] is None:
        raise ValueError('filled order is missing filledPrice')
    tag = row['customTag']
    if tag is not None and (not isinstance(tag, str) or not tag or len(tag) > 128):
        raise ValueError('customTag is invalid')
    result['customTag'] = tag
    if 'symbolId' in row:
        symbol = row['symbolId']
        if symbol is not None and symbol != 'F.US.MNQ':
            raise ValueError('symbolId is invalid')
        result['symbolId'] = symbol
    return result


def _position(row, account_id, contract_id, *, allow_average_prices=False):
    _required(row, ('type', 'size', 'averagePrice'))
    result = _base(row, account_id, contract_id)
    result.update({
        'type': _integer(row['type'], 'type', allowed={1, 2}),
        'size': _integer(row['size'], 'size'),
        'averagePrice': (_average_price(row['averagePrice'], 'averagePrice', row['size'])
                         if allow_average_prices else _tick_price(row['averagePrice'], 'averagePrice')),
    })
    return result


def _trade(row, account_id, contract_id):
    _required(row, ('price', 'profitAndLoss', 'fees', 'side', 'size', 'voided', 'orderId'))
    result = _base(row, account_id, contract_id)
    if type(row['voided']) is not bool:
        raise ValueError('voided is invalid')
    result.update({
        'price': _tick_price(row['price'], 'price'),
        'profitAndLoss': _number(row['profitAndLoss'], 'profitAndLoss', nullable=True),
        'fees': _number(row['fees'], 'fees', nullable=True),
        'side': _integer(row['side'], 'side', minimum=0, allowed={0, 1}),
        'size': _integer(row['size'], 'size'),
        'voided': row['voided'],
        'orderId': _integer(row['orderId'], 'orderId'),
    })
    if result['fees'] is not None and result['fees'] < 0:
        raise ValueError('fees must not be negative')
    return result


def normalize_rows(rows, kind, account_id, contract_id, *, allow_average_prices=False):
    """Validate and sanitize one ProjectX readback collection.

    ``kind`` is one of ``orders``, ``positions``, or ``trades``. Unknown fields
    are discarded; missing or malformed evidence raises ``ValueError``.
    """
    if kind not in _FIELDS:
        raise ValueError('unsupported readback kind')
    _integer(account_id, 'account_id')
    if not isinstance(contract_id, str) or not contract_id:
        raise ValueError('contract_id is invalid')
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError('rows must be a list within the readback bound')
    parser = {'orders': _order, 'positions': _position, 'trades': _trade}[kind]
    normalized = []
    identities = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('readback row is not an object')
        item = (parser(row, account_id, contract_id, allow_average_prices=allow_average_prices)
                if kind in ('orders', 'positions') else parser(row, account_id, contract_id))
        if item['id'] in identities:
            raise ValueError('duplicate row id')
        identities.add(item['id'])
        normalized.append({key: value for key, value in item.items() if key in _FIELDS[kind]})
    return normalized


def _result(status, reasons, gross=None, fees=None, net=None, balance_change=None):
    return {'status': status, 'reasons': reasons, 'gross': gross, 'fees': fees,
            'net': net, 'balance_change': balance_change}


def summarize_closed(orders, trades, parent_id, limit_price, start_balance,
                     end_balance, protection_seen):
    """Evaluate already-normalized evidence for the single-contract round trip."""
    if type(parent_id) is not int or parent_id <= 0:
        raise ValueError('parent_id is invalid')
    limit_price = _number(limit_price, 'limit_price', positive=True)
    if abs(limit_price / TICK - round(limit_price / TICK)) > 1e-8:
        return _result('REVIEW_REQUIRED', ['ENTRY_LIMIT_OFF_TICK'])
    if type(protection_seen) is not bool:
        raise ValueError('protection_seen is invalid')
    if not isinstance(orders, list) or not isinstance(trades, list):
        raise ValueError('orders and trades must be normalized lists')
    if len({o.get('id') for o in orders}) != len(orders) or len({t.get('id') for t in trades}) != len(trades):
        raise ValueError('duplicate normalized evidence id')
    parent = next((order for order in orders if order.get('id') == parent_id), None)
    if parent is None:
        return _result('REVIEW_REQUIRED', ['PARENT_ORDER_MISSING'])
    filled_orders = [order for order in orders if order.get('status') == 2 or order.get('fillVolume', 0) > 0]
    clean_parent = (parent.get('status') in (3, 4) and parent.get('type') == 1 and
                    parent.get('side') == 0 and parent.get('size') == 1 and
                    parent.get('limitPrice') == limit_price and
                    parent.get('fillVolume') == 0 and parent.get('filledPrice') is None)
    if (clean_parent and not trades and not filled_orders and
            all(order.get('status') in TERMINAL_STATUSES for order in orders)):
        return _result('INCONCLUSIVE', ['ENTRY_UNFILLED_TERMINAL'])

    reasons = []
    if (parent.get('type') != 1 or parent.get('side') != 0 or parent.get('size') != 1 or
            parent.get('limitPrice') != limit_price):
        reasons.append('PARENT_LIMIT_ORDER_MISMATCH')
    if any(order.get('status') not in TERMINAL_STATUSES for order in orders):
        reasons.append('NONTERMINAL_ORDER')
    if any(trade.get('voided') is not False for trade in trades):
        reasons.append('VOIDED_TRADE')
    buys = [trade for trade in trades if trade.get('side') == 0]
    sells = [trade for trade in trades if trade.get('side') == 1]
    if len(buys) != 1 or len(sells) != 1 or len(trades) != 2:
        reasons.append('EXPECTED_ONE_BUY_AND_ONE_SELL_FILL')
    if any(trade.get('size') != 1 for trade in trades):
        reasons.append('FILL_QUANTITY_MISMATCH')

    by_id = {order.get('id'): order for order in orders}
    matched = []
    for trade in trades:
        order = by_id.get(trade.get('orderId'))
        if order is None:
            reasons.append('TRADE_ORDER_UNKNOWN')
            continue
        matched.append(order.get('id'))
        if (order.get('status') != 2 or order.get('fillVolume') != trade.get('size') or
                order.get('size') != trade.get('size') or order.get('side') != trade.get('side') or
                order.get('filledPrice') != trade.get('price')):
            reasons.append('ORDER_TRADE_MISMATCH')
    if parent_id not in matched or (buys and buys[0].get('orderId') != parent_id):
        reasons.append('PARENT_NOT_MATCHED_TO_BUY_FILL')
    if any(order.get('id') not in matched for order in filled_orders):
        reasons.append('UNKNOWN_FILLED_ORDER')
    if not protection_seen:
        reasons.append('NATIVE_PROTECTION_NOT_PROVEN')

    gross = fees = net = balance_change = None
    if len(buys) == 1 and len(sells) == 1:
        entry, exit_trade = buys[0], sells[0]
        if exit_trade.get('creationTimestamp', '') < entry.get('creationTimestamp', ''):
            reasons.append('EXIT_PRECEDES_ENTRY')
        if entry.get('price') > limit_price + 1e-8:
            reasons.append('ENTRY_ABOVE_LIMIT')
        if abs(entry.get('price') / TICK - round(entry.get('price') / TICK)) > 1e-8:
            reasons.append('ENTRY_FILL_OFF_TICK')
        if abs(exit_trade.get('price') / TICK - round(exit_trade.get('price') / TICK)) > 1e-8:
            reasons.append('EXIT_FILL_OFF_TICK')
        gross = round((exit_trade['price'] - entry['price']) * POINT_VALUE, 10)
        if entry.get('profitAndLoss') is not None or exit_trade.get('profitAndLoss') is None:
            reasons.append('PROVIDER_PNL_SCOPE_AMBIGUOUS')
        elif abs(exit_trade['profitAndLoss'] - gross) > .01:
            reasons.append('PROVIDER_PNL_MISMATCH')
        trade_fees = [trade.get('fees') for trade in trades]
        if any(value is None for value in trade_fees):
            reasons.append('FEES_MISSING')
        else:
            fees = round(sum(trade_fees), 10)
            net = round(gross - fees, 10)

    try:
        start = _number(start_balance, 'start_balance')
        end = _number(end_balance, 'end_balance')
    except ValueError:
        reasons.append('BALANCE_MISSING_OR_INVALID')
    else:
        balance_change = round(end - start, 10)
        if net is None or abs(balance_change - net) > .01:
            reasons.append('BALANCE_RECONCILIATION_MISMATCH')

    reasons = list(dict.fromkeys(reasons))
    return _result('PASS' if not reasons else 'REVIEW_REQUIRED', reasons,
                   gross, fees, net, balance_change)
