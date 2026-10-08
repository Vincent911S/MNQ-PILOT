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
from .practice_team import TEAM

VERSION = 'practice-candidate-v14'
CANDIDATE = 'cb7c153a766c62a6e1f9'
COMPARATOR = 'd88b167f7c26dd6791e6'
FEE_VERSION = 'topstep-mnq-2026-07-28-api-fees-plus-commission'
COMMISSION_SIDE = .25
# Per-contract cost budget: $1.22 fees, $2 execution allowance, plus
# one tick ($0.50) for native brackets rounded from a multi-fill average.
RISK_COST = 3.72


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
    min_contracts: int = 5
    max_contracts: int = 10
    max_entries: int = 3
    max_losses: int = 2
    trade_risk: float = 250.
    daily_loss: float = 1000.
    reserve: float = 200.
    daily_profit: float = 1500.
    duration_minutes: int = 120
    hold_seconds: int = 600
    entry_seconds: int = 15
    commission_side: float = COMMISSION_SIDE

    experiment: str = 'single-band'
    test_profile: str = 'standard'

    @property
    def specs(self):
        return TEAM if self.experiment == 'three-candidate' else TEAM[:1]

    def candidate(self, candidate_id, side):
        spec = next((s for s in self.specs if s.identity == candidate_id), None)
        if spec is None or type(side) is not int or side not in (-1, 1) or (side == 1 and spec.direction == 'short'):
            raise PracticeFault('Signal is outside the approved candidate')
        return spec

    def __post_init__(self):
        if type(self.account_id) is not int or self.account_id <= 0:
            raise PracticeFault('Invalid account identity')
        if self.experiment not in ('single-band', 'three-candidate'):
            raise PracticeFault('Unknown Practice experiment')
        if self.test_profile not in ('standard', 'overnight-v1'):
            raise PracticeFault('Unknown Practice test profile')
        overnight = self.test_profile == 'overnight-v1'
        if overnight and self.experiment != 'three-candidate':
            raise PracticeFault('Overnight profile requires the approved three-candidate team')
        self.account([{'id': self.account_id, 'name': self.account_name,
                       'simulated': True, 'canTrade': True, 'balance': 0.}])
        if self.contract_id != 'CON.F.US.MNQ.Z26' or self.candidate_id != CANDIDATE:
            raise PracticeFault('Only the frozen MNQZ6 band-2.5R experiment is implemented')
        if type(self.approved) is not bool or type(self.prior_review_complete) is not bool:
            raise PracticeFault('Explicit boolean approvals required')
        for key, expected in {'min_contracts': 5, 'max_contracts': 10, 'max_entries': 6 if overnight else 3, 'max_losses': 2,
                              'duration_minutes': 360 if overnight else 120, 'hold_seconds': 600, 'entry_seconds': 15}.items():
            if type(getattr(self, key)) is not int or getattr(self, key) != expected:
                raise PracticeFault('Initial certification bounds cannot be changed: ' + key)
        for key, expected in {'trade_risk': 250., 'daily_loss': 1000., 'reserve': 200.,
                              'daily_profit': 1500., 'commission_side': .25}.items():
            if type(getattr(self, key)) not in (float, int) or getattr(self, key) != expected:
                raise PracticeFault('Initial certification bounds cannot be changed: ' + key)

    def account(self, accounts):
        row = practice_account(accounts, self.account_id)
        if row['name'] != self.account_name:
            raise PracticeFault('Pinned Practice account name changed')
        return row

    def payload(self, entry, stop_ticks, target_ticks, tag, quantity, *, candidate_id=CANDIDATE, side=-1):
        spec = self.candidate(candidate_id, side)
        price(entry)
        if type(quantity) is not int or not self.min_contracts <= quantity <= self.max_contracts:
            raise PracticeFault('Quantity outside the approved 5–10 MNQ range')
        if any(type(v) is not int or not 1 <= v <= 1000 for v in (stop_ticks, target_ticks)):
            raise PracticeFault('Invalid native bracket distance')
        if quantity * (stop_ticks * .5 + RISK_COST) > self.trade_risk or target_ticks != math.floor(stop_ticks * spec.reward_risk) or min(entry - stop_ticks * .25, entry - target_ticks * .25) <= 0:
            raise PracticeFault('Bracket exceeds the frozen geometry or risk limit')
        if not isinstance(tag, str) or not tag.startswith('pilot-candidate-') or len(tag) > 100:
            raise PracticeFault('Invalid bounded entry identity')
        # ProjectX offsets are signed: stop opposes direction, target follows it.
        # Same long sign as the separately certified one-contract smoke test.
        return {'accountId': self.account_id, 'contractId': self.contract_id,
                'type': 1, 'side': 0 if side == 1 else 1, 'size': quantity, 'limitPrice': entry, 'customTag': tag,
                'stopLossBracket': {'ticks': -side * stop_ticks, 'type': 4},
                'takeProfitBracket': {'ticks': side * target_ticks, 'type': 1}}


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
        resolved_zero = (record.get('resolution_verified') is True and
                         record.get('resolution', {}).get('status') == 'zero_order_reconciled' and
                         record.get('entries') == 0 and record.get('losses') == 0 and
                         record.get('start_balance') == record.get('end_balance'))
        resolved_account = (record.get('resolution_verified') is True and
                           record.get('resolution', {}).get('status') in ('manual_trade_reconciled', 'interrupted_trade_reconciled', 'rejected_entry_reconciled', 'expired_setup_reconciled', 'provider_setup_reconciled'))
        if resolved_account:
            # Verified financial/attempt carry only; preserve original failed evidence.
            # A rejected dispatch still consumes its already-attempted entry slot.
            record = {**record, **record['resolution']['outcome']}
        if not (resolved_zero or resolved_account) and (record.get('status') != 'stopped' or not record.get('reconciled_flat')):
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
    candidate_id = signal.setup_context.get('variant_id')
    spec = policy.candidate(candidate_id, signal.side)
    side = signal.side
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
    if side * (entry - stop) <= 0 or side * (target - entry) <= 0 or abs(entry - (prices.ask if side == 1 else prices.bid)) > 1.:
        raise PracticeFault('Signal geometry or quote distance invalid')
    stop_ticks = round(abs(stop - entry) / TICK)
    target_ticks = round(abs(entry - target) / TICK)
    if target_ticks != math.floor(stop_ticks * spec.reward_risk):
        raise PracticeFault('Signal differs from frozen target geometry')
    per_contract_risk = abs(stop - entry) * POINT + RISK_COST
    available = min(policy.trade_risk, policy.daily_loss + path['day_net'],
                    path['net'] - path['floor'] - policy.reserve)
    per_contract_target = abs(entry - target) * POINT - 1.22
    if per_contract_target <= 0:
        raise PracticeFault('Target does not cover the pinned transaction costs')
    quantity = min(policy.max_contracts, math.floor(available / per_contract_risk),
                   math.floor((policy.daily_profit - path['day_net']) / per_contract_target))
    if quantity < policy.min_contracts:
        raise PracticeFault('Five contracts exceed available risk or daily target headroom')
    risk = quantity * per_contract_risk
    return {'entry': entry, 'stop': stop, 'target': target, 'quantity': quantity, 'side': side,
            'stop_ticks': stop_ticks, 'target_ticks': target_ticks, 'risk': round(risk, 2),
            'planned_net_target': round(quantity * per_contract_target, 2),
            'candidate_id': candidate_id, 'signal_at': signal.timestamp}


def validate_fill_evidence(orders, trades):
    """Require coherent fill ownership before permitting any broker mutation."""
    if len({t['id'] for t in trades}) != len(trades) or len({o['id'] for o in orders}) != len(orders):
        raise PracticeFault('Duplicate fill or order identity')
    if any(t['voided'] for t in trades):
        raise PracticeFault('Voided fill requires reconciliation')
    if {o['id'] for o in orders if o['fillVolume']} != {t['orderId'] for t in trades}:
        raise PracticeFault('Filled order lacks matching trade evidence')
    for order in orders:
        fills = [t for t in trades if t['orderId'] == order['id']]
        if not fills:
            continue
        size = sum(t['size'] for t in fills)
        average = sum(t['price'] * t['size'] for t in fills) / size
        if (order['status'] != 2 or order['fillVolume'] != size or order['size'] != size or
                any(t['side'] != order['side'] for t in fills) or
                abs(order['filledPrice'] - average) > .000001):
            raise PracticeFault('Order and fill evidence disagree')


def reconcile_round_trip(orders, trades, parent_id, plan, start_balance, end_balance):
    """Full approved quantity, potentially multiple fill rows, balance verified.

    Partial entry/exit snapshots are not certified by this bounded experiment.
    Preserve their evidence/protection and require operator reconciliation.
    """
    quantity = plan['quantity']
    side = plan['side']
    if side not in (-1, 1):
        raise PracticeFault('Invalid reconciled direction')
    entry_side = 0 if side == 1 else 1
    if type(quantity) is not int or not 5 <= quantity <= 10:
        raise PracticeFault('Reconciliation quantity outside the approved envelope')
    if any(o['status'] not in (2, 3, 4, 5) or
           (o['status'] == 2 and o['fillVolume'] != o['size']) or
           (o['status'] != 2 and o['fillVolume'] != 0) for o in orders):
        raise PracticeFault('Historical orders are not consistently terminal')
    parent = next((o for o in orders if o['id'] == parent_id), None)
    if not parent or parent['status'] != 2 or parent['fillVolume'] != quantity or parent['size'] != quantity:
        raise PracticeFault('Parent fill not established')
    if not trades or any(t['voided'] or type(t['size']) is not int or not 1 <= t['size'] <= quantity for t in trades):
        raise PracticeFault('Incomplete or unexpected fill history')
    validate_fill_evidence(orders, trades)
    entries = [t for t in trades if t['orderId'] == parent_id and t['side'] == entry_side]
    exits = [t for t in trades if t['orderId'] != parent_id and t['side'] == 1 - entry_side]
    if (len(entries) + len(exits) != len(trades) or sum(t['size'] for t in entries) != quantity or
            sum(t['size'] for t in exits) != quantity):
        raise PracticeFault('Trade ownership mismatch')
    if min(stamp(t['creationTimestamp']) for t in exits) < max(stamp(t['creationTimestamp']) for t in entries):
        raise PracticeFault('Exit precedes complete entry')
    if any(side * (t['price'] - plan['entry']) > 0 or t['profitAndLoss'] is not None for t in entries):
        raise PracticeFault('Limit fill or PnL scope invalid')
    entry_price = sum(t['price'] * t['size'] for t in entries) / quantity
    exit_price = sum(t['price'] * t['size'] for t in exits) / quantity
    gross = round(side * (exit_price - entry_price) * quantity * POINT, 2)
    if any(t['profitAndLoss'] is None for t in exits) or abs(sum(t['profitAndLoss'] for t in exits) - gross) > .01:
        raise PracticeFault('Provider gross PnL mismatch')
    if any(t['fees'] is None for t in trades):
        raise PracticeFault('Provider fees unavailable')
    if any(type(t['fees']) not in (int, float) or not math.isfinite(t['fees']) or
           abs(t['fees'] - .36 * t['size']) > .000001 for t in trades):
        raise PracticeFault('Provider fees differ from the pinned per-contract schedule')
    api_fees = round(sum(t['fees'] for t in trades), 2)
    # Never choose a fee model by fitting it to P&L. This is the pinned dated
    # schedule; a changed/double-inclusive provider value blocks further entries.
    commission = round(2 * COMMISSION_SIDE * quantity, 2)
    fees = round(api_fees + commission, 2)
    net = round(gross - fees, 2)
    if abs(net - (end_balance - start_balance)) > .01:
        raise PracticeFault('Balance/fee reconciliation failed')
    return {'candidate_id': plan['candidate_id'], 'side': side, 'quantity': quantity,
            'entry': entry_price, 'exit': exit_price, 'gross': gross,
            'api_fees': api_fees, 'commission': commission, 'fees': fees, 'net': net,
            'fee_version': FEE_VERSION, 'closed': max(exits, key=lambda t: stamp(t['creationTimestamp']))['creationTimestamp'],
            'opened': min(entries, key=lambda t: stamp(t['creationTimestamp']))['creationTimestamp'], 'source': 'broker',
            'entry_slippage_ticks': round(side * (entry_price - plan['entry']) / TICK, 2)}
