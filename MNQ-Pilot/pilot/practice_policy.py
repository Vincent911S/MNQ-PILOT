"""Versioned Practice experiment policy. No provider I/O or strategy tuning.

The first certification envelope is intentionally smaller than a Combine
deployment. Its constraints cannot be raised through a runtime manifest.
"""
from dataclasses import dataclass, asdict
from datetime import datetime
import math

from .domain import POINT, TICK, stamp, trading_day
from .practice_preflight import practice_account
from .practice_smoke_feed import price

VERSION = 'practice-candidate-v3'
CANDIDATE = 'cb7c153a766c62a6e1f9'
COMPARATOR = 'd88b167f7c26dd6791e6'
FEE_VERSION = 'topstep-mnq-2026-07-28-api-fees-plus-commission'
COMMISSION_SIDE = .25


class PracticeFault(ValueError):
    """Fixed local diagnostic text; no raw provider exceptions."""



@dataclass(frozen=True)
class PracticePolicy:
    account_id: int
    account_name: str
    contract_id: str
    approved: bool = False
    prior_review_complete: bool = False
    candidate_id: str = CANDIDATE
    max_contracts: int = 1
    max_entries: int = 3
    max_losses: int = 2
    trade_risk: float = 100.
    daily_loss: float = 1000.
    reserve: float = 200.
    daily_profit: float = 1500.
    duration_minutes: int = 120
    hold_seconds: int = 600
    entry_seconds: int = 15
    commission_side: float = COMMISSION_SIDE

    def __post_init__(self):
        if type(self.account_id) is not int or self.account_id <= 0:
            raise PracticeFault('Invalid account identity')
        self.account([{'id': self.account_id, 'name': self.account_name,
                       'simulated': True, 'canTrade': True, 'balance': 0.}])
        if self.contract_id != 'CON.F.US.MNQ.Z26' or self.candidate_id != CANDIDATE:
            raise PracticeFault('Only the frozen MNQZ6 band-2.5R experiment is implemented')
        if type(self.approved) is not bool or type(self.prior_review_complete) is not bool:
            raise PracticeFault('Explicit boolean approvals required')
        for key, expected in {'max_contracts': 1, 'max_entries': 3, 'max_losses': 2,
                              'duration_minutes': 120, 'hold_seconds': 600, 'entry_seconds': 15}.items():
            if type(getattr(self, key)) is not int or getattr(self, key) != expected:
                raise PracticeFault('Initial certification bounds cannot be changed: ' + key)
        for key, expected in {'trade_risk': 100., 'daily_loss': 1000., 'reserve': 200.,
                              'daily_profit': 1500., 'commission_side': .25}.items():
            if type(getattr(self, key)) not in (float, int) or getattr(self, key) != expected:
                raise PracticeFault('Initial certification bounds cannot be changed: ' + key)

    def account(self, accounts):
        row = practice_account(accounts, self.account_id)
        if row['name'] != self.account_name:
            raise PracticeFault('Pinned Practice account name changed')
        return row

    def payload(self, entry, stop_ticks, target_ticks, tag):
        price(entry)
        if any(type(v) is not int or not 1 <= v <= 1000 for v in (stop_ticks, target_ticks)):
            raise PracticeFault('Invalid native bracket distance')
        if stop_ticks * .5 + 3.22 > self.trade_risk or target_ticks != math.ceil(stop_ticks * 2.5) or entry - target_ticks * .25 <= 0:
            raise PracticeFault('Bracket exceeds the frozen geometry or risk limit')
        if not isinstance(tag, str) or not tag.startswith('pilot-candidate-') or len(tag) > 100:
            raise PracticeFault('Invalid bounded entry identity')
        # Frozen candidate is short-only. ProjectX short stop is positive;
        # target is an unsigned distance in the official short example.
        return {'accountId': self.account_id, 'contractId': self.contract_id,
                'type': 1, 'side': 1, 'size': 1, 'limitPrice': entry, 'customTag': tag,
                'stopLossBracket': {'ticks': stop_ticks, 'type': 4},
                'takeProfitBracket': {'ticks': target_ticks, 'type': 1}}


def account_path(records, balance, at):
    """Derive a continuous virtual $50K path from reconciled executed runs.

    Previews and independent forward accounts are never eligible. Missing runs,
    external balance changes and unfinished runs are blockers, not reset buttons.
    """
    if type(balance) not in (int, float) or not math.isfinite(balance):
        raise PracticeFault('Invalid broker balance')
    today = trading_day(at)
    base = balance
    previous = None
    totals = {}
    entries = losses = 0
    for record in records:
        if record.get('mode') != 'execute':
            continue
        if record.get('status') != 'stopped' or not record.get('reconciled_flat'):
            raise PracticeFault('Prior execution requires reconciliation; no reset or resume')
        start, end = record['start_balance'], record['end_balance']
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end)):
            raise PracticeFault('Invalid retained account path')
        if previous is None:
            base = start
        elif abs(start - previous) > .01:
            raise PracticeFault('Account path has an unexplained balance change')
        previous = end
        day = record['trading_day']
        if day > today:
            raise PracticeFault('Future account evidence')
        totals[day] = round(totals.get(day, 0.) + end - start, 2)
        if day == today:
            entries += record['entries']
            losses += record['losses']
    if previous is not None and abs(balance - previous) > .01:
        raise PracticeFault('Broker balance differs from the retained account path')
    peak, cumulative = 0., 0.
    for day in sorted(totals):
        cumulative += totals[day]
        if day < today:
            peak = max(peak, cumulative)
    floor = min(0., peak - 2000.)
    return {'baseline': base, 'net': round(balance - base, 2), 'floor': floor,
            'day_net': totals.get(today, 0.), 'entries': entries, 'losses': losses,
            'daily_totals': totals, 'trading_day': today}


def entry_plan(policy, signal, prices, path, now):
    """Risk applies to the whole account, never independently per candidate."""
    prices.checked(now)
    if signal.side != -1 or signal.setup_context.get('variant_id') != policy.candidate_id:
        raise PracticeFault('Signal is outside the approved candidate')
    if not 0 <= (stamp(now) - stamp(signal.timestamp)).total_seconds() <= 2:
        raise PracticeFault('Signal expired')
    if trading_day(now) != path['trading_day']:
        raise PracticeFault('Session changed; settle the run first')
    if path['entries'] >= policy.max_entries or path['losses'] >= policy.max_losses:
        raise PracticeFault('Daily entry or loss count reached')
    if path['day_net'] >= policy.daily_profit or path['day_net'] <= -policy.daily_loss:
        raise PracticeFault('Daily account limit reached')
    # Use the signal's exact limit/geometry. Never chase to the current quote.
    entry, stop, target = (price(v) for v in (signal.entry, signal.stop, signal.target))
    if not target < entry < stop or abs(entry - prices.bid) > 1.:
        raise PracticeFault('Signal geometry or quote distance invalid')
    stop_ticks = round((stop - entry) / TICK)
    target_ticks = round((entry - target) / TICK)
    risk = (stop - entry) * POINT + 1.22 + 2.  # fees + two ticks each side
    available = min(policy.trade_risk, policy.daily_loss + path['day_net'],
                    path['net'] - path['floor'] - policy.reserve)
    if risk > available:
        raise PracticeFault('Insufficient account risk headroom')
    if path['day_net'] + (entry - target) * POINT - 1.22 > policy.daily_profit:
        raise PracticeFault('Target would exceed the daily profit objective')
    return {'entry': entry, 'stop': stop, 'target': target, 'quantity': 1, 'side': -1,
            'stop_ticks': stop_ticks, 'target_ticks': target_ticks, 'risk': round(risk, 2),
            'candidate_id': policy.candidate_id, 'signal_at': signal.timestamp}


def reconcile_round_trip(orders, trades, parent_id, plan, start_balance, end_balance):
    """One MNQ: require order/fill attribution plus balance-verified total fees."""
    if any(o['status'] not in (2, 3, 4, 5) or
           (o['status'] == 2 and o['fillVolume'] != o['size']) or
           (o['status'] != 2 and o['fillVolume'] != 0) for o in orders):
        raise PracticeFault('Historical orders are not consistently terminal')
    parent = next((o for o in orders if o['id'] == parent_id), None)
    if not parent or parent['status'] != 2 or parent['fillVolume'] != 1:
        raise PracticeFault('Parent fill not established')
    if len(trades) != 2 or any(t['voided'] or t['size'] != 1 for t in trades):
        raise PracticeFault('Incomplete or unexpected fill history')
    entries = [t for t in trades if t['orderId'] == parent_id and t['side'] == 1]
    exits = [t for t in trades if t['orderId'] != parent_id and t['side'] == 0]
    if len(entries) != 1 or len(exits) != 1:
        raise PracticeFault('Trade ownership mismatch')
    if {o['id'] for o in orders if o['fillVolume']} != {t['orderId'] for t in trades}:
        raise PracticeFault('Filled order lacks matching trade evidence')
    entry, exit_trade = entries[0], exits[0]
    if stamp(exit_trade['creationTimestamp']) < stamp(entry['creationTimestamp']):
        raise PracticeFault('Exit precedes entry')
    for trade in trades:
        order = next((o for o in orders if o['id'] == trade['orderId']), None)
        if not order or any(order[k] != v for k, v in {'status': 2, 'fillVolume': 1,
                           'size': 1, 'side': trade['side'], 'filledPrice': trade['price']}.items()):
            raise PracticeFault('Order and fill evidence disagree')
    if entry['price'] < plan['entry'] or entry['profitAndLoss'] is not None:
        raise PracticeFault('Short limit fill or PnL scope invalid')
    gross = round((entry['price'] - exit_trade['price']) * POINT, 2)
    if exit_trade['profitAndLoss'] is None or abs(exit_trade['profitAndLoss'] - gross) > .01:
        raise PracticeFault('Provider gross PnL mismatch')
    if any(t['fees'] is None for t in trades):
        raise PracticeFault('Provider fees unavailable')
    if any(type(t['fees']) not in (int, float) or not math.isfinite(t['fees']) or
           abs(t['fees'] - .36) > .000001 for t in trades):
        raise PracticeFault('Provider fees differ from the pinned one-MNQ schedule')
    api_fees = round(sum(t['fees'] for t in trades), 2)
    # Never choose a fee model by fitting it to P&L. This is the pinned dated
    # schedule; a changed/double-inclusive provider value blocks further entries.
    fees = round(api_fees + 2 * COMMISSION_SIDE, 2)
    net = round(gross - fees, 2)
    if abs(net - (end_balance - start_balance)) > .01:
        raise PracticeFault('Balance/fee reconciliation failed')
    return {'candidate_id': plan['candidate_id'], 'side': -1, 'quantity': 1,
            'entry': entry['price'], 'exit': exit_trade['price'], 'gross': gross,
            'api_fees': api_fees, 'commission': .50, 'fees': fees, 'net': net,
            'fee_version': FEE_VERSION, 'closed': exit_trade['creationTimestamp'],
            'opened': entry['creationTimestamp'], 'source': 'broker',
            'entry_slippage_ticks': round((plan['entry'] - entry['price']) / TICK, 2)}
