"""Bounded user-operated MNQ Practice candidate experiment; preview by default.

Single owner of signals, risk and broker state. UI and research never dispatch.
No automatic restart, retry, parameter adaptation or funded account support.
"""
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import argparse
import hashlib
import json
from pathlib import Path
import queue
import time
import uuid

from .domain import Config, CT, stamp, trading_day, tick_round
from .sessions import paper_config
from .forward_paper import load_candidates
from .practice_team import TeamMarket, TEAM, NAMES, required_minutes, select_candidate
from .practice_policy import PracticeFault, PracticePolicy, VERSION, FEE_VERSION, account_path, entry_plan, reconcile_round_trip, validate_fill_evidence
from .practice_records import RunJournal, write_once, checkpoint, digest, retained_runs, review_runs, CheckpointError, error_diagnostic
from .practice_candidate_client import CandidateClient
from .practice_candidate_feed import CandidateFeed, market_reason
from .practice_preflight import collect_preflight
from .practice_smoke import session_check
from .practice_readback import ReadbackWorker, read_candidate_snapshot
from .practice_entry_diagnostics import gate_reason

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT/'reports'/'practice-runs'


def now():
    return datetime.now(timezone.utc)


def source_hashes():
    paths = list((ROOT/'pilot').glob('*.py')) + [ROOT/'config'/'forward-shortlist.json', ROOT/'config'/'forward-settings.json']
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def baseline_fingerprint(preflight):
    return digest({key: preflight[key] for key in ('account', 'contract', 'session_orders', 'session_trades')})


def validate_start_approval(manifest_path, manifest, policy_type=PracticePolicy):
    """Revalidate after interactive/network waits; never carry stale consent forward."""
    if json.loads(manifest_path.read_text()) != manifest:
        raise PracticeFault('Local approval changed; restart and review required')
    policy = policy_type(**manifest['policy'])
    if not policy.approved or not policy.prior_review_complete:
        raise PracticeFault('Review and exact test approval required before execution')
    if manifest['source_sha256'] != source_hashes():
        raise PracticeFault('Code changed since local review')
    if not 0 < (stamp(manifest['expires_at'])-now()).total_seconds() <= 86400:
        raise PracticeFault('Approval expired or validity exceeds one day')
    try:
        session_check(now())
    except ValueError:
        raise PracticeFault('Session closed, near close, or calendar unverified') from None


class CandidateRun:
    def __init__(self, api, policy, journal, feed, cfg, spec, path, start_balance,
                 *, execute=False, preview_seconds=60, clock=now, monotonic=time.monotonic, sleep=time.sleep):
        self.api, self.policy, self.journal, self.feed = api, policy, journal, feed
        self.cfg, self.spec, self.path = cfg, spec, deepcopy(path)
        self.clock, self.monotonic, self.sleep = clock, monotonic, sleep
        self.execute, self.start_balance = execute, start_balance
        self.preview_seconds = preview_seconds
        self.account = {'id': policy.account_id, 'name': policy.account_name, 'balance': start_balance}
        if spec != policy.specs[0]:
            raise PracticeFault('Primary candidate differs from frozen policy')
        self.specs = policy.specs
        self.market = self.new_market(clock())
        self.since = clock() - timedelta(seconds=1)
        self.started = self.monotonic()
        self.active = None
        self.known_orders, self.known_trades = set(), set()
        self.trades, self.equity, self.events = [], [], []
        self.orders, self.position = [], None
        self.phase, self.reason = 'warmup', None
        self.prices = None
        self.last_event = None
        self.sequence = 0
        self.entries, self.losses = 0, 0
        self.start_day_net = path['day_net']
        self.start_net = path['net']
        self.stop_requested = False
        self.uncertain = False
        self.last_read = None
        self.flat_reads = 0
        self.last_signal = None
        self.market_verified = False
        self.readbacks = None
        self.entry_snapshot = None
        self.feed_fault = None
        self.last_signals = {}
        self.candidate_state = {}
        self.warm_start = {'status': 'not_requested', 'reason': None, 'seeded_minutes': 0}
        self.connection_id = None
        self.validate_approval = None
        self.clock_pending = None
        self.clock_wait_started = None
        self.clock_wait_count = 0

    def new_market(self, at):
        return TeamMarket(self.cfg, self.specs, at)

    def candidate_progress(self):
        count = len(getattr(getattr(self.market, 'features', None), 'bars', ()))
        return [{'candidate_id': spec.identity, 'name': NAMES[TEAM.index(spec)],
                 'direction': spec.direction, 'priority': TEAM.index(spec) + 1,
                 'completed_minutes': count, 'required_minutes': required_minutes(spec),
                 'history_ready': count >= required_minutes(spec),
                 'status': 'warming' if count < required_minutes(spec) else
                     self.candidate_state.get(spec.identity, {}).get('status', 'observing'),
                 'last_reason': self.candidate_state.get(spec.identity, {}).get('last_reason')}
                for spec in self.specs]

    def feature_progress(self):
        bars = getattr(getattr(self.market, 'features', None), 'bars', ())
        required = max(required_minutes(s) for s in self.specs)
        return {'completed_minutes': len(bars), 'required_minutes': required,
                'history_ready': len(bars) >= required}

    def capture_feed_fault(self):
        if self.feed_fault is None and self.feed.fault:
            self.feed_fault = self.feed.diagnostics()
            self.event('feed_fault', diagnostic=self.feed_fault)

    def event(self, kind, **data):
        self.journal.append(kind, **data)
        self.events.append({'at': self.clock().isoformat(), 'event': kind, **data})
        self.events = self.events[-100:]

    def state(self, status=None):
        actual = self.account['balance'] - self.start_balance
        unrealized = (None if self.phase == 'entry_reconciling' else
                      self.position.get('unrealized') if self.position else 0.)
        net = self.start_net + actual
        day_net = self.start_day_net + actual
        totals = {**self.path['daily_totals'], self.path['trading_day']: day_net}
        best = max([0.] + list(totals.values()))
        return {'schema_version': 1, 'mode': 'PRACTICE',
                'status': status or ('running' if self.execute else 'preview'),
                'snapshot_at': self.clock().isoformat(), 'run_id': self.journal.path.name,
                'orders_enabled': self.execute and not self.stop_requested and not self.uncertain
                                  and self.phase not in ('historical_warmup', 'entry_reconciling'),
                'phase': self.phase, 'reason': self.reason,
                'feed_fault': self.feed_fault, 'warmup': self.feature_progress(),
                'event_clock': {'wait_count': self.clock_wait_count,
                    'pending_identity': self.clock_pending.metadata() if self.clock_pending else None},
                'account_read_at': self.last_read.isoformat() if self.last_read else None,
                'account': self.account, 'contract_id': self.policy.contract_id,
                'candidate_id': self.policy.candidate_id, 'prices': self.prices,
                'test_profile': self.policy.test_profile,
                'candidates': self.candidate_progress(), 'warm_start': self.warm_start,
                'candidate_owner': self.active['plan']['candidate_id'] if self.active else None,
                'position': self.position, 'orders': self.orders,
                'metrics': {'closed_net': round(sum(t['net'] for t in self.trades), 2), 'day_net': round(day_net, 2),
                    'unrealized': unrealized, 'fees': round(sum(t['fees'] for t in self.trades), 2),
                    'trades': len(self.trades), 'wins': sum(t['net'] > 0 for t in self.trades),
                    'losses': self.losses, 'combine_net': round(net, 2), 'profit_target': round(max(3000., best/.5), 2),
                    'consistency_limit_pct': 50.,
                    'daily_profit_target': self.policy.daily_profit,
                    'loss_floor': 50000 + self.path['floor'],
                    'drawdown_headroom': round(net + unrealized - self.path['floor'], 2) if unrealized is not None else None,
                    'consistency_pct': round(100 * best / net, 2) if net > 0 else None},
                'trades': self.trades, 'equity': self.equity[-2000:], 'events': self.events,
                'limitations': ['Practice broker fills are simulated by the provider, not exchange fills.',
                    f'Approved envelope: 5–10 MNQ, {self.policy.max_entries} attempts/day, two losses/day, $250 planned risk, $1,000 daily stop; {self.policy.duration_minutes}-minute run.',
                    'Stops and profit objectives can overshoot during gaps, latency or uncertain execution.',
                    'Virtual $50K Combine tracking is separate from the actual Practice account balance.',
                    'No automatic strategy promotion or risk increases.']}

    def publish(self, status=None):
        checkpoint(self.journal.path/'status.json', self.state(status))

    def request_stop(self, reason):
        if not self.stop_requested:
            self.stop_requested = True
            self.reason = reason
            self.event('stop_requested', reason=reason)

    def consume(self, event):
        t = self.clock()
        if (event.sequence <= self.sequence or event.contract_id != self.policy.contract_id or
                (self.connection_id is not None and event.connection_id != self.connection_id)):
            raise PracticeFault('Trade identity or receipt order invalid')
        self.connection_id = event.connection_id
        self.sequence = event.sequence
        self.journal.receipt({'identity': event.metadata(), 'processed_at': t.isoformat()})
        age = (t - event.received_at).total_seconds()
        provider_age = (event.received_at - event.timestamp).total_seconds()
        gap = (event.timestamp - self.last_event.timestamp).total_seconds() if self.last_event else 0
        if not 0 <= age <= 2 or not -1 <= provider_age <= 2 or gap < 0 or gap > 10:
            self.market = self.new_market(t)
            self.candidate_state.clear()
            self.warm_start = {**self.warm_start, 'status': 'invalidated',
                               'reason': 'LIVE_CONTINUITY_RESET', 'seeded_minutes': 0}
            self.last_event = event
            self.phase = 'rewarming'
            self.event('coverage_reset', reason='STALE_QUEUED_OR_DISCONTINUOUS_TRADE',
                       local_age_seconds=age, provider_age_seconds=provider_age, event_gap_seconds=gap)
            if self.active:
                self.request_stop('MARKET_CONTINUITY_BREAK')
            return
        self.last_event = event
        self.market.receipt = max(event.received_at, event.timestamp)
        self.market.identity = event.metadata()
        self.market.update(event.to_print())
        if not self.active and not self.stop_requested:
            self.phase = 'observing' if self.feature_progress()['history_ready'] else 'warmup'
        self.evaluate_signals(self.market.signals(self.cfg), t)

    def drain_events(self):
        """FIFO market-event availability; no deferred trade-signal queue.

        Wait at most one monotonic second for the already tolerated provider
        clock lead. No bar/signal is produced until both timestamps are eligible.
        Account reads, protection management and stop checks continue meanwhile.
        """
        for _ in range(min(self.feed.events.qsize() + int(self.clock_pending is not None), 10000)):
            if self.clock_pending is None:
                self.clock_pending = self.feed.events.get_nowait()
                self.clock_wait_started = None
            event = self.clock_pending
            if self.stop_requested or self.uncertain or self.feed.fault:
                # Retain the not-yet-processed identity in FINAL; never release
                # its signal after a stop, fault, or later account restart.
                return
            now, mono = self.clock(), self.monotonic()
            due = max(event.timestamp, event.received_at)
            if self.clock_wait_started is not None and mono - self.clock_wait_started > 1:
                raise PracticeFault('Market event clock wait exceeded one second')
            if due > now:
                if (due - now).total_seconds() > 1:
                    raise PracticeFault('Market event exceeds provider clock tolerance')
                if self.clock_wait_started is None:
                    self.clock_wait_started = mono
                    self.clock_wait_count += 1
                return
            self.clock_pending = None
            self.clock_wait_started = None
            self.consume(event)

    def blocked(self, candidate_id, reason):
        self.candidate_state[candidate_id] = {'status': 'blocked', 'last_reason': reason}
        self.event('entry_blocked', candidate_id=candidate_id, reason=reason)

    def plan_entry(self, signal, at):
        return entry_plan(self.policy, signal, self.feed.snapshot(), self.path, at)

    def poll_decisions(self, at):
        """Legacy candidates are synchronous; optional isolated runners override."""

    def evaluate_signals(self, signals, t):
        if getattr(self.market, 'closed_batch', False):
            for spec in self.specs:
                self.candidate_state[spec.identity] = {'status': 'observing', 'last_reason': 'NO_SIGNAL'}
        eligible, by_id = {}, {}
        for signal in signals:
            cid = signal.setup_context.get('variant_id')
            # Legacy scalar remains for old single-candidate consumers/tests.
            previous = self.last_signal if len(self.specs) == 1 else self.last_signals.get(cid)
            if signal.timestamp == previous:
                continue
            self.last_signal = signal.timestamp
            self.last_signals[cid] = signal.timestamp
            self.event('candidate_observation', candidate_id=cid, signal=asdict(signal))
            if self.active or self.stop_requested:
                self.blocked(cid, 'POSITION_OR_STOP_ACTIVE')
                continue
            try:
                session_check(t)
                if not self.cfg.entry_allowed(t):
                    raise PracticeFault('Configured entry window or blackout')
                eligible[cid] = self.plan_entry(signal, t)
                by_id[cid] = signal
            except ValueError as error:
                self.blocked(cid, gate_reason(error))
        choice = select_candidate(eligible)
        for cid in eligible:
            if cid != choice.candidate_id:
                self.blocked(cid, choice.reason if choice.candidate_id is None else 'LOWER_FIXED_PRIORITY')
        if choice.candidate_id is None:
            return
        cid = choice.candidate_id
        plan, signal = eligible[cid], by_id[cid]
        self.candidate_state[cid] = {'status': 'selected', 'last_reason': choice.reason}
        self.event('candidate_selected', candidate_id=cid, reason=choice.reason)
        if not self.execute:
            self.event('preview_candidate', plan=plan)
            return
        self.dispatch(signal, plan)

    def dispatch(self, signal, plan):
        # Consume only a completed, reconciled snapshot. No HTTP on the
        # market-consumer path and no writes overlapping a snapshot batch.
        try:
            snapshot = self.entry_readback()
        except PracticeFault as error:
            self.blocked(plan['candidate_id'], str(error))
            return
        if snapshot['positions'] or snapshot['open']:
            raise PracticeFault('Existing exposure before entry')
        if (any(o['id'] not in self.known_orders for o in snapshot['orders']) or
                any(v['id'] not in self.known_trades for v in snapshot['trades'])):
            raise PracticeFault('Unexpected account activity before entry')
        if abs(snapshot['account']['balance'] - self.account['balance']) > .01:
            raise PracticeFault('Unexplained balance change before entry')
        try:
            plan = self.plan_entry(signal, self.clock())
        except ValueError as error:
            # Normal pre-intent quote/age drift rejects this signal only. After
            # ownership/intent is set, all uncertainty still halts as before.
            self.blocked(plan['candidate_id'], gate_reason(error))
            return
        tag = 'pilot-candidate-' + uuid.uuid4().hex
        payload = self.policy.payload(plan['entry'], plan['stop_ticks'], plan['target_ticks'], tag, plan['quantity'],
                                      candidate_id=plan['candidate_id'], side=plan['side'])
        self.api.entry_candidate_id = plan['candidate_id']
        self.api.entry_side = plan['side']
        self.api.entry_payload = deepcopy(payload)
        self.api.order_key = tag
        def before_entry(_):
            self.entry_readback()
            session_check(self.clock())
            if not self.cfg.entry_allowed(self.clock()):
                raise PracticeFault('Entry window changed')
            if self.plan_entry(signal, self.clock()) != plan:
                raise PracticeFault('Risk plan changed')
        self.api.before_entry = before_entry
        # Active identity is durable before dispatch; uncertain outcomes
        # retain it and cannot be retried or replaced by another signal.
        self.active = {'plan': plan, 'tag': tag, 'id': None, 'sent': self.monotonic(),
                       'start_balance': self.account['balance'], 'fill_at': None,
                       'protection_seen': False, 'settling_at': None, 'flat_reads': 0}
        self.event('entry_plan', plan=plan, tag=tag)
        response = self.api.mutate(self.journal, 'Order/place', payload)
        self.entry_snapshot = None
        self.active['id'] = response['orderId']
        self.entries += 1
        self.path['entries'] += 1
        self.phase = 'entry_pending'

    def read(self):
        s = read_candidate_snapshot(self.api, self.policy, self.since, self.clock)
        self.last_read = self.clock()
        self.journal.append('broker_readback', snapshot=s)
        return s

    def entry_readback(self):
        if self.readbacks and self.readbacks.pending:
            raise PracticeFault('ACCOUNT_READBACK_PENDING')
        if (self.entry_snapshot is None or self.last_read is None or
                not 0 <= (self.clock() - self.last_read).total_seconds() <= 2):
            raise PracticeFault('ACCOUNT_READBACK_STALE_OR_UNAVAILABLE')
        return self.entry_snapshot

    def mutate(self, path, **values):
        if (self.uncertain or not self.last_read or
                not 0 <= (self.clock() - self.last_read).total_seconds() <= 2 or
                (self.readbacks and self.readbacks.pending)):
            raise PracticeFault('Fresh owned readback required')
        self.entry_snapshot = None
        return self.api.mutate(self.journal, path, {'accountId': self.policy.account_id, **values})

    def observe(self, snapshot=None):
        s = self.read() if snapshot is None else snapshot
        self.entry_snapshot = None
        self.api.allowed_cancel = set()
        self.api.close_allowed = False
        current_orders = [o for o in s['orders'] if o['id'] not in self.known_orders]
        current_trades = [t for t in s['trades'] if t['id'] not in self.known_trades]
        self.orders = s['open']
        if not self.active:
            if s['positions'] or s['open'] or current_orders or current_trades:
                raise PracticeFault('Unexpected account activity')
            if abs(s['account']['balance'] - self.account['balance']) > .01:
                raise PracticeFault('Unexplained balance movement')
            self.account = s['account']
            self.flat_reads += 1
            self.entry_snapshot = deepcopy(s)
            return
        a = self.active
        quantity = a['plan']['quantity']
        side = a['plan']['side']
        entry_side = 0 if side == 1 else 1
        if s['positions'] or s['open'] or any(o['status'] not in (2, 3, 4, 5) for o in current_orders):
            a['flat_reads'] = 0
        p = next((o for o in current_orders if o['id'] == a['id']), None)
        if not p:
            from .practice_visibility import initial_history_pending
            if initial_history_pending(a, s, current_orders, current_trades, self.monotonic()-a['sent']):
                if self.phase != 'entry_reconciling':
                    self.event('entry_history_pending', reason='INITIAL_POST_ACK_HISTORY_NOT_VISIBLE')
                if s['positions']:
                    a.setdefault('first_position_observed', self.monotonic())
                self.phase = 'entry_reconciling'
                return  # Keep ownership and protection; next normal read only.
            raise PracticeFault('Parent absent; reconcile without resending')
        a['parent_seen'] = True
        if self.phase == 'entry_reconciling':
            self.phase = 'entry_pending'
        # Sequential REST collections are not an atomic broker snapshot. Never
        # authorize cancel/close from older history when later evidence differs.
        history = {o['id']: o for o in current_orders}
        identity_fields = ('side', 'size', 'type', 'status', 'fillVolume',
                           'filledPrice', 'limitPrice', 'stopPrice', 'customTag')
        for working in s['open']:
            prior = history.get(working['id'])
            if (working['status'] != 1 or working['fillVolume'] != 0 or prior is None or
                    any(working[k] != prior[k] for k in identity_fields)):
                raise PracticeFault('Open order conflicts with history; reconcile without mutation')
        if any(p[k] != v for k, v in {'customTag': a['tag'], 'side': entry_side, 'size': quantity,
                                      'type': 1, 'limitPrice': a['plan']['entry']}.items()):
            raise PracticeFault('Parent identity mismatch')
        if 0 < p['fillVolume'] < quantity:
            raise PracticeFault('Partial entry requires operator reconciliation; native protection retained')
        if p['fillVolume'] and (p['fillVolume'] != quantity or side * (p['filledPrice'] - a['plan']['entry']) > 0):
            raise PracticeFault('Entry fill violates limit')
        for row in current_orders + s['open']:
            if row['id'] == p['id']:
                continue
            if (row['side'] != 1 - entry_side or not 1 <= row['size'] <= quantity or row['type'] not in (1, 2, 4)
                    or (row['type'] == 2 and 'close-' + a['tag'] not in self.journal.used)):
                raise PracticeFault('Unexpected exit order')
            if 0 < row['fillVolume'] < row['size']:
                raise PracticeFault('Partial exit requires operator reconciliation; native protection retained')
        if len(s['positions']) > 1 or any(p['type'] != (1 if side == 1 else 2) or p['size'] != quantity for p in s['positions']):
            raise PracticeFault('Unexpected account position')
        validate_fill_evidence(current_orders, current_trades)
        self.account = s['account']
        if p['status'] in (2, 3, 4, 5) and any(o['id'] == p['id'] for o in s['open']):
            raise PracticeFault('Parent is both terminal and working')
        if p['status'] not in (2, 3, 4, 5):
            if p['fillVolume'] or s['positions']:
                raise PracticeFault('Unresolved partial fill')
            self.api.allowed_cancel = {p['id']}
            if self.stop_requested or self.monotonic() - a['sent'] >= self.policy.entry_seconds:
                if 'cancel-' + str(p['id']) not in self.journal.used:
                    self.mutate('Order/cancel', orderId=p['id'])
            return
        if p['status'] == 5:
            raise PracticeFault('Broker rejected entry; no retry')
        if p['status'] == 2 and s['positions']:
            if any(o['id'] != p['id'] and o['fillVolume'] for o in current_orders):
                raise PracticeFault('Exit fill conflicts with full position; reconcile without mutation')
            position = s['positions'][0]
            if abs(position['averagePrice'] - p['filledPrice']) > .000001:
                raise PracticeFault('Position average and parent fill disagree')
            if a['fill_at'] is None:
                a['fill_at'] = a.get('first_position_observed', self.monotonic())
            # Multi-price fills can have fractional-tick averages. Require
            # outward tick rounding; any other provider geometry stops this
            # experiment rather than silently accepting different protection.
            stop = tick_round(p['filledPrice'] - side * a['plan']['stop_ticks'] * .25, -side)
            target = tick_round(p['filledPrice'] + side * a['plan']['target_ticks'] * .25, side)
            exits = [o for o in s['open'] if o['id'] != p['id']]
            stops = [o for o in exits if o['type'] == 4 and o['stopPrice'] == stop]
            targets = [o for o in exits if o['type'] == 1 and o['limitPrice'] == target]
            protected = (len(stops) + len(targets) == len(exits) and
                         all(o['status'] == 1 and o['fillVolume'] == 0 for o in exits) and
                         sum(o['size'] for o in stops) == quantity and
                         sum(o['size'] for o in targets) == quantity)
            a['protection_seen'] |= protected
            self.api.close_allowed = True
            mark = self.prices['bid' if side == 1 else 'ask'] if self.prices else None
            unrealized = round((side*(mark - p['filledPrice'])*2 - .61)*quantity, 2) if mark is not None else None
            self.position = {'side': side, 'quantity': quantity, 'entry': p['filledPrice'],
                             'stop': stop if protected else None, 'target': target if protected else None,
                             'candidate_id': a['plan']['candidate_id'], 'unrealized': unrealized}
            self.phase = 'position_open'
            if not protected:
                self.request_stop('NATIVE_PROTECTION_NOT_VERIFIED')
            if self.monotonic() - a['fill_at'] >= self.policy.hold_seconds:
                self.request_stop('MAXIMUM_HOLD_REACHED')
            if unrealized is not None:
                delta = self.account['balance'] - self.start_balance + unrealized
                if (self.start_day_net + delta <= -self.policy.daily_loss or
                    self.start_day_net + delta >= self.policy.daily_profit or
                    self.start_net + delta <= self.path['floor'] + self.policy.reserve):
                    self.request_stop('ACCOUNT_RISK_OR_PROFIT_LIMIT')
            if self.stop_requested and 'close-' + a['tag'] not in self.journal.used:
                self.mutate('Position/closeContract', contractId=self.policy.contract_id)
            return
        if s['positions']:
            raise PracticeFault('Terminal unfilled parent but exposure remains')
        # A position disappearing alone is NOT a confirmed exit.
        filled_exits = [o for o in current_orders if o['id'] != p['id'] and o['status'] == 2 and o['fillVolume'] == o['size']]
        unfilled = p['status'] in (3, 4) and p['fillVolume'] == 0
        if not unfilled and (p['status'] != 2 or sum(o['fillVolume'] for o in filled_exits) != quantity):
            raise PracticeFault('Exit evidence incomplete')
        self.api.allowed_cancel = {o['id'] for o in s['open']}
        for o in s['open']:
            if 'cancel-' + str(o['id']) not in self.journal.used:
                self.mutate('Order/cancel', orderId=o['id'])
        if s['open']:
            return
        if all(o['status'] in (2, 3, 4, 5) for o in current_orders):
            a['flat_reads'] += 1
        if a['settling_at'] is None:
            a['settling_at'] = self.monotonic()
        if a['flat_reads'] < 2:
            if self.monotonic() - a['settling_at'] >= 15 and any(o['status'] not in (2, 3, 4, 5) for o in current_orders):
                raise PracticeFault('Historical working order conflicts with empty open-order readback')
            return
        try:
            if any(o['status'] not in (2, 3, 4, 5) for o in current_orders):
                raise PracticeFault('Historical working order conflicts with empty open-order readback')
            if unfilled:
                if current_trades or any(o['fillVolume'] for o in current_orders) or abs(self.account['balance']-a['start_balance']) > .01:
                    raise PracticeFault('Unfilled order has unexplained activity')
                self.event('entry_unfilled', candidate_id=a['plan']['candidate_id'])
            else:
                if not a['protection_seen']:
                    raise PracticeFault('Native protection was never observed')
                result = reconcile_round_trip(current_orders, current_trades, p['id'], a['plan'],
                                               a['start_balance'], self.account['balance'])
                self.trades.append(result)
                self.event('trade_closed', trade=result)
                if result['net'] < 0:
                    self.losses += 1
                    self.path['losses'] += 1
        except ValueError:
            if self.monotonic() - a['settling_at'] < 15:
                self.phase = 'reconciling'
                return
            raise
        self.known_orders.update(o['id'] for o in current_orders)
        self.known_trades.update(t['id'] for t in current_trades)
        self.active = self.position = None
        self.orders = []
        self.flat_reads = 2
        self.phase = 'observing'
        delta = self.account['balance'] - self.start_balance
        self.path['net'], self.path['day_net'] = self.start_net + delta, self.start_day_net + delta
        if self.path['entries'] >= self.policy.max_entries or self.path['losses'] >= self.policy.max_losses:
            self.request_stop('DAILY_ENTRY_OR_LOSS_COUNT')

    def run(self):
        next_read = next_publish = 0.
        deadline = self.started + (self.policy.duration_minutes * 60 if self.execute else self.preview_seconds)
        cleanup_deadline = None
        self.readbacks = ReadbackWorker(self.api, self.policy, self.since,
                                        clock=self.clock, monotonic=self.monotonic)
        self.api.readback_pending = lambda: self.readbacks.pending
        try:
            self.publish()
            if self.policy.experiment == 'three-candidate':
                from .practice_startup import warm_start_run
                warm_start_run(self)
                if self.validate_approval:
                    self.validate_approval()
                if not self.execute:
                    # Preview includes its full observation window after setup.
                    deadline = self.monotonic() + self.preview_seconds
            while True:
                mono, t = self.monotonic(), self.clock()
                if mono >= deadline:
                    self.request_stop('DURATION_LIMIT')
                if trading_day(t) != self.path['trading_day']:
                    self.request_stop('SESSION_ROLLOVER')
                reason = market_reason(self.feed, t)
                if reason:
                    self.capture_feed_fault()
                    self.prices = None
                    if self.active or self.feed.fault:
                        self.request_stop(reason)
                    self.phase = 'waiting_for_market' if not self.active else self.phase
                else:
                    p = self.feed.snapshot()
                    self.market_verified = True
                    self.prices = {'bid': p.bid, 'ask': p.ask, 'trade': p.trade, 'at': t.isoformat()}
                    if not self.active and not self.stop_requested and self.phase == 'waiting_for_market':
                        self.phase = 'observing' if self.feature_progress()['history_ready'] else 'warmup'
                try:
                    session_check(t)
                except ValueError:
                    self.request_stop('SESSION_CLOSED_OR_UNVERIFIED')
                if (self.phase == 'entry_reconciling' and self.active and
                        mono - self.active['sent'] >= 8):
                    raise PracticeFault('Parent absent; reconcile without resending')
                result = self.readbacks.take()
                if result is not None:
                    if result.error:
                        self.journal.append('broker_readback_failed',
                            readback_sequence=result.sequence, started_at=result.started_at.isoformat(),
                            completed_at=result.completed_at.isoformat(), elapsed_seconds=result.elapsed,
                            error=result.error, diagnostic=result.diagnostic)
                        raise PracticeFault('Account readback failed: ' + result.error)
                    if not 0 <= result.elapsed <= 10 or not 0 <= (self.clock() - result.completed_at).total_seconds() <= 2:
                        raise PracticeFault('Account readback expired or too slow')
                    self.last_read = result.completed_at
                    self.journal.append('broker_readback', snapshot=result.snapshot,
                        started_at=result.started_at.isoformat(), completed_at=result.completed_at.isoformat(),
                        elapsed_seconds=result.elapsed, readback_sequence=result.sequence)
                    self.observe(result.snapshot)
                    next_read = self.monotonic() + 1.
                if self.readbacks.pending and self.monotonic() - self.readbacks.requested_at > 10:
                    raise PracticeFault('Account readback deadline exceeded')
                self.drain_events()
                self.poll_decisions(self.clock())
                if self.stop_requested:
                    cleanup_deadline = cleanup_deadline or self.monotonic() + 120
                    if (not self.readbacks.pending and not self.active and not self.orders and
                            not self.position and self.flat_reads >= 2 and self.last_read and
                            0 <= (self.clock() - self.last_read).total_seconds() <= 2):
                        break
                    if self.monotonic() >= cleanup_deadline:
                        raise PracticeFault('Cleanup observation timeout')
                if mono >= next_publish:
                    state = self.state()
                    u = state['metrics']['unrealized']
                    self.equity.append({'at': t.isoformat(), 'net': round(self.account['balance'] - self.start_balance + u, 2) if u is not None else None})
                    self.publish()
                    next_publish = mono + 2
                if not self.readbacks.pending and self.monotonic() >= next_read:
                    self.readbacks.request()
                self.sleep(.05)
        except (Exception, KeyboardInterrupt) as error:
            self.uncertain = True
            self.capture_feed_fault()
            self.phase, self.reason = 'reconciliation_required', str(error) if isinstance(error, (PracticeFault, CheckpointError)) else type(error).__name__
            if type(getattr(error, 'diagnostic', None)) is dict:
                rejection = error.diagnostic
                if rejection.get('reason') in ('SHORT_TARGET_OFFSET_MUST_BE_NEGATIVE', 'LONG_STOP_OFFSET_MUST_BE_NEGATIVE', 'UNCLASSIFIED_PROVIDER_REJECTION'):
                    self.reason = rejection['reason']
            self.event('halt', reason=self.reason, native_protection_retained=True,
                       market_reason=market_reason(self.feed, self.clock()),
                       diagnostic=error_diagnostic(error))
            # No mutation after uncertain transport/readback, including Ctrl+C.
            # Preserve broker-side protection and persistent account reservation.
        finally:
            if not self.readbacks.close():
                self.uncertain = True
                self.phase, self.reason = 'reconciliation_required', 'READBACK_SHUTDOWN_TIMEOUT'
            # A surviving worker remains read-only and sees cancellation before
            # another endpoint. Keep the mutation guard latched on any shutdown.
            self.api.readback_pending = lambda: True
        if not self.market_verified:
            self.uncertain = True
            self.reason = 'NO_VALIDATED_MARKET_SNAPSHOT'
        status = 'review_required' if self.uncertain else 'stopped'
        if status == 'stopped':
            self.phase = 'completed' if self.reason == 'DURATION_LIMIT' else 'stopped_early'
        try:
            self.publish(status)
        except CheckpointError as error:
            # A locked UI snapshot must not prevent a separate immutable FINAL
            # report. This remains an abnormal halt; never release reservation.
            self.uncertain = True
            status = 'review_required'
            self.phase, self.reason = 'reconciliation_required', str(error)
            self.event('status_publish_failed', reason=self.reason, diagnostic=error_diagnostic(error))
        final = {**self.state(status), 'mode': 'execute' if self.execute else 'preview',
                 'start_balance': self.start_balance, 'end_balance': self.account['balance'],
                 'trading_day': self.path['trading_day'], 'entries': self.entries, 'losses': self.losses,
                 'reconciled_flat': not self.uncertain and self.active is None and self.flat_reads >= 2,
                 'policy_version': VERSION, 'fee_version': FEE_VERSION,
                 'market_verified': self.market_verified,
                 'order_ids': sorted(self.known_orders), 'trade_ids': sorted(self.known_trades)}
        self.journal.finish(final)
        return final


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--team', action='store_true', help='Separate approved three-candidate experiment')
    parser.add_argument('--learned', action='store_true', help='Separate Kronos/flow/Qwen Practice experiment')
    parser.add_argument('--overnight', action='store_true', help='Approved bounded six-attempt/six-hour Practice profile; requires --team')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--preview-seconds', type=int, default=60)
    args = parser.parse_args(argv)
    if args.learned and (args.team or args.overnight):
        parser.error('Learned Practice uses its own standard envelope')
    policy_type = PracticePolicy
    if args.learned:
        from .combined_practice_policy import CombinedPracticePolicy
        policy_type = CombinedPracticePolicy
    if args.overnight and not args.team:
        parser.error('Overnight profile requires --team')
    if not 60 <= args.preview_seconds <= 1200 or (args.execute and args.preview_seconds != 60):
        parser.error('Preview duration must be 60–1200 seconds and cannot override execution limits')
    REPORTS.mkdir(parents=True, exist_ok=True)
    manifest_path = REPORTS/('candidate-combined-manifest.json' if args.learned else
                           'candidate-overnight-manifest.json' if args.overnight else
                           'candidate-team-manifest.json' if args.team else 'candidate-manifest.json')
    if args.prepare:
        previous = json.loads((ROOT/'reports'/'practice-certification'/'smoke-manifest.json').read_text())
        policy = policy_type(previous['account_id'], previous['account_name'], previous['contract_id'],
                                experiment='combined-learned-v1' if args.learned else 'three-candidate' if args.team else 'single-band',
                                test_profile='overnight-v1' if args.overnight else 'standard',
                                max_entries=6 if args.overnight else 3, duration_minutes=360 if args.overnight else 120)
        write_once(manifest_path, {'policy': asdict(policy), 'source_sha256': source_hashes(),
                                  'baseline_review': None, 'expires_at': None})
        print('Created disarmed local manifest:', manifest_path)
        return 0
    journal = feed = api = None
    try:
        def validate_approval(full_review=False):
            validate_start_approval(manifest_path, manifest, policy_type)
            if args.learned:
                from .combined_practice_setup import validate_activation
                validate_activation(ROOT, manifest, full=full_review)
        manifest = json.loads(manifest_path.read_text())
        policy = policy_type(**manifest['policy'])
        if (policy.experiment == 'three-candidate') != args.team:
            raise PracticeFault('Launcher and approved candidate scope differ')
        if (policy.test_profile == 'overnight-v1') != args.overnight:
            raise PracticeFault('Launcher and approved test profile differ')
        if args.execute:
            validate_approval(full_review=True)
        else:
            policy = replace(policy, approved=False)
        if args.learned:
            from .combined_practice_setup import runtime_preflight
            runtime_preflight(ROOT)
            if (ROOT/'reports/research-team/automatic-owner.json').exists():
                raise PracticeFault('Stop automatic advisory before starting shared-feed Practice')
        retained_runs(REPORTS, policy.account_id)
        journal = RunJournal(REPORTS, policy, 'execute' if args.execute else 'preview')
        plan = {'policy': asdict(policy), 'version': VERSION,
            'mode': 'execute' if args.execute else 'preview', 'created_at': now().isoformat(),
            'preview_seconds': None if args.execute else args.preview_seconds,
            'source_sha256': source_hashes(), 'candidate_selection': 'frozen after exploratory forward and historical review'}
        write_once(journal.path/'plan.json', plan)
        journal.append('plan', digest=digest(plan))
        from .credentials import collect_credentials
        username, key = collect_credentials()
        api = CandidateClient(username, key, policy)
        del username, key
        if args.execute:
            validate_approval()
        preflight = collect_preflight(api, policy.account_id)
        policy.account([preflight['account']])
        fingerprint = baseline_fingerprint(preflight)
        write_once(journal.path/'preflight.json', {**preflight, 'baseline_fingerprint': fingerprint})
        issues = preflight['issues']
        if any(i != 'SESSION_ACTIVITY_REQUIRES_RISK_BASELINE_RECONCILIATION' for i in issues):
            raise PracticeFault('Account exposure or readback preflight failed')
        if preflight['contract']['id'] != policy.contract_id:
            raise PracticeFault('Pinned contract is no longer active')
        if args.execute and manifest.get('baseline_review') != fingerprint:
            raise PracticeFault('Account baseline differs from the reviewed preview')
        balance = preflight['account']['balance']
        # Refresh after acquiring the exclusive execution reservation and local
        # login. A just-finished run must not disappear from daily counters.
        previous_runs = [r for r in retained_runs(REPORTS, policy.account_id)
                         if r['run_id'] != journal.path.name]
        path = account_path(previous_runs, balance, now())
        specs, _ = load_candidates(ROOT/'config'/'forward-shortlist.json')
        if not args.learned and any(s not in specs for s in policy.specs):
            raise PracticeFault('Candidate set differs from the frozen shortlist')
        spec = policy.specs[0]
        cfg = paper_config(Config(**json.loads((ROOT/'config'/'forward-settings.json').read_text())), 'all', 'scalp')
        cfg.validate()
        if args.execute:
            validate_approval()
            scope = 'TEAM' if args.team else 'CANDIDATE'
            phrase = f'APPROVE {scope} {policy.account_id} FIVE TO TEN MNQ'
            if args.overnight:
                phrase = f'APPROVE OVERNIGHT TEAM {policy.account_id} SIX ATTEMPTS SIX HOURS'
            if args.learned:
                phrase = f'APPROVE COMBINED {policy.account_id} FIVE TO TEN MNQ'
            print('Practice:', policy.account_id, policy.account_name)
            if args.learned:
                print('Kronos + observed flow + Qwen, BOTH directions. Native shadow reviewed; no profitability certification.')
            elif args.team:
                print('MNQZ6: Band 2.5R SHORT, EMA30 BOTH, Channel10 SHORT; one account entry owner.')
                print('Opposing eligible signals skip; agreeing signals prioritize Band > EMA > Channel.')
                print('Historical bootstrap requests 90 minutes; no historical/catch-up entries.')
            else:
                print('MNQZ6 band 2.5R SHORT.')
            print(f'Shared: 5–10 contracts, max {policy.max_entries} attempts / 2 losses per trading day.')
            print(f'Already used today: {path["entries"]} attempts, {path["losses"]} losses; counters are not reset.')
            print('$250 maximum planned risk, $1,000 daily stop, $200 drawdown reserve; native bracket required.')
            print('Frozen ATR stops and candidate R/R retained; $500 profit is an objective, not a forced minimum.')
            print(f'{policy.duration_minutes}-minute run, 15-second entry expiry, 10-minute maximum hold; no mutation retries.')
            if args.overnight:
                print('Experimental overnight Practice: post-fix continuous provider management is not certified.')
            print('Keep account exclusive; Auto OCO mode required. Ctrl+C HALTS and may leave protected exposure.')
            if input('Type ' + phrase + ': ').strip() != phrase:
                raise PracticeFault('Local confirmation not supplied')
            # Interactive delay cannot carry stale preflight permission forward.
            validate_approval()
            fresh = collect_preflight(api, policy.account_id)
            if baseline_fingerprint(fresh) != fingerprint or any(i != 'SESSION_ACTIVITY_REQUIRES_RISK_BASELINE_RECONCILIATION' for i in fresh['issues']):
                raise PracticeFault('Account changed after consent')
            validate_approval()
        run_type = CandidateRun
        run_options = {}
        if args.learned:
            from .combined_practice_feed import SharedCaptureFeed
            from .combined_practice_run import CombinedPracticeRun
            feed = SharedCaptureFeed(api, preflight['contract'], ROOT,
                seconds=(policy.duration_minutes*60+180 if args.execute else args.preview_seconds+180))
            run_type = CombinedPracticeRun
            run_options = {'root':ROOT}
        else:
            feed = CandidateFeed(api, policy.contract_id)
        feed.start()
        run = run_type(api, policy, journal, feed, cfg, spec, path, balance,
                           execute=args.execute, preview_seconds=args.preview_seconds, **run_options)
        print('Practice', 'EXECUTION' if args.execute else 'READ-ONLY PREVIEW', 'started. Evidence:', journal.path, flush=True)
        if args.execute:
            run.validate_approval = validate_approval
        result = run.run()
        write_once(journal.path/'REVIEW.json', review_runs(retained_runs(REPORTS, policy.account_id)))
        print('Result:', result['status'], '; evidence retained:', journal.path)
        if result['status'] == 'review_required':
            print('Inspect Practice orders/positions locally. Do not resend or delete reservations.')
        return 0 if result['status'] == 'stopped' else 1
    except (Exception, KeyboardInterrupt) as error:
        reason = str(error) if isinstance(error, (PracticeFault, CheckpointError)) else type(error).__name__
        print('Practice run blocked:', reason)
        write_once(REPORTS/('blocked-' + uuid.uuid4().hex + '.json'), {
            'at': now().isoformat(), 'reason': reason, 'stage': 'setup', 'diagnostic': error_diagnostic(error),
            'order_attempt_possible': bool(journal and journal.used),
            'run_id': journal.path.name if journal else None})
        if journal:
            journal.append('blocked', reason=type(error).__name__, stage='setup')
            checkpoint(journal.path/'status.json', {'schema_version': 1, 'mode': 'PRACTICE',
                'status': 'review_required', 'run_id': journal.path.name, 'snapshot_at': now().isoformat(),
                'orders_enabled': False, 'phase': 'setup_blocked', 'reason': type(error).__name__})
        return 1
    finally:
        if feed:
            feed.stop()
        if api:
            api.token = api.api_key = api.username = None
        if journal:
            journal.close()


if __name__ == '__main__':
    raise SystemExit(main())
