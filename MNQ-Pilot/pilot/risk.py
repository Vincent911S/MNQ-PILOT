"""Deterministic risk boundaries for paper and independent shadow evaluation.

This module never submits orders.  M4 decisions remain untrusted proposals until
they pass these local account, freshness, configuration, and sizing checks.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math

from .agent_contracts import FrozenMap, config_digest as digest_config, freeze, stable_id
from .decision import DecisionRecord
from .domain import Config, POINT, TICK, tick_round


def _text(value, name):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')
    return value


def _utc(value, name):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be an aware datetime')
    return value.astimezone(timezone.utc)


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')


def _digest(value, name='config_digest'):
    if (not isinstance(value, str) or len(value) != 64 or
            any(character not in '0123456789abcdef' for character in value)):
        raise ValueError(f'{name} must be a lowercase SHA-256 digest')


@dataclass(frozen=True)
class AccountSnapshot:
    """Immutable account inputs consumed by deterministic entry risk checks."""

    account_id: str
    mode: str
    captured_at: datetime
    expires_at: datetime
    balance: float
    floor: float
    day_net: float
    day_count: int
    loss_count: int
    day_locked: bool
    position_open: bool
    pending_entry: bool
    armed: bool
    data_paused: bool
    halt: str | None
    last_entry_time: datetime | None
    config_digest: str

    def __post_init__(self):
        _text(self.account_id, 'account_id')
        if self.mode not in ('paper', 'independent_trials', 'practice'):
            raise ValueError("mode must be 'paper', 'independent_trials', or 'practice'")
        captured = _utc(self.captured_at, 'captured_at')
        expires = _utc(self.expires_at, 'expires_at')
        if expires <= captured:
            raise ValueError('expires_at must be after captured_at')
        object.__setattr__(self, 'captured_at', captured)
        object.__setattr__(self, 'expires_at', expires)
        for name in ('balance', 'floor', 'day_net'):
            _number(getattr(self, name), name)
        for name in ('day_count', 'loss_count'):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f'{name} must be a nonnegative integer')
        for name in ('day_locked', 'position_open', 'pending_entry', 'armed', 'data_paused'):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f'{name} must be a boolean')
        if self.halt is not None:
            _text(self.halt, 'halt')
        if self.last_entry_time is not None:
            last = _utc(self.last_entry_time, 'last_entry_time')
            object.__setattr__(self, 'last_entry_time', last)
        _digest(self.config_digest)

    @property
    def snapshot_id(self):
        return stable_id('account-snapshot', self)


@dataclass(frozen=True)
class ShadowRiskDecision:
    """Frozen, opt-in risk result with no broker or execution permission."""

    risk_decision_id: str
    decision_id: str
    candidate_id: str | None
    account_snapshot_id: str
    account_id: str
    mode: str
    config_digest: str
    evaluated_at: datetime
    expires_at: datetime
    approved: bool
    reasons: tuple[str, ...]
    plan: FrozenMap | None
    schema_version: int = 1
    execution_authorized: bool = False

    def __post_init__(self):
        for name in ('risk_decision_id', 'decision_id', 'account_snapshot_id',
                     'account_id', 'mode'):
            _text(getattr(self, name), name)
        if self.candidate_id is not None:
            _text(self.candidate_id, 'candidate_id')
        if self.mode not in ('paper', 'independent_trials', 'practice'):
            raise ValueError('unsupported shadow risk mode')
        _digest(self.config_digest)
        object.__setattr__(self, 'evaluated_at', _utc(self.evaluated_at, 'evaluated_at'))
        object.__setattr__(self, 'expires_at', _utc(self.expires_at, 'expires_at'))
        if type(self.approved) is not bool:
            raise ValueError('approved must be a boolean')
        if (not isinstance(self.reasons, (tuple, list)) or not self.reasons or
                any(not isinstance(reason, str) or not reason for reason in self.reasons)):
            raise ValueError('reasons must contain at least one nonempty string')
        object.__setattr__(self, 'reasons', tuple(self.reasons))
        plan = freeze(self.plan) if self.plan is not None else None
        if plan is not None and not isinstance(plan, FrozenMap):
            raise ValueError('plan must be a mapping')
        object.__setattr__(self, 'plan', plan)
        if self.approved != (plan is not None):
            raise ValueError('approved shadow risk decisions require a frozen plan')
        if self.approved and self.evaluated_at >= self.expires_at:
            raise ValueError('approved shadow risk decision must remain fresh')
        if self.approved and self.mode == 'practice':
            raise ValueError('shadow risk cannot approve Practice mode')
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError('unsupported shadow risk schema')
        if self.execution_authorized is not False:
            raise ValueError('shadow risk cannot authorize execution')

    @property
    def risk_approved(self):
        return self.approved


def plan_trade(signal, cfg, balance, loss_floor, day_net, probability=None):
    return plan_trade_checked(signal, cfg, balance, loss_floor, day_net, probability)[0]


def plan_trade_checked(signal, cfg, balance, loss_floor, day_net, probability=None):
    """A setup score is NOT a probability. Only an explicitly supplied calibrated model can size risk."""
    if signal.kind == 'scalp':
        from .scalps import plan_scalp
        if not getattr(cfg, 'paper_strategy', None):
            return None, 'Scalp models are available only in local paper/replay mode'
        return plan_scalp(signal, cfg, balance, loss_floor, day_net)
    risk = cfg.base_trade_risk
    if probability is not None:
        if not 0 <= probability <= 1: raise ValueError('Invalid probability')
        risk = min(cfg.max_trade_risk, cfg.base_trade_risk * (1 + max(0, probability-.5)*2))
    risk = min(risk, cfg.max_trade_risk, balance-loss_floor-cfg.drawdown_reserve,
               cfg.bot_daily_loss+day_net, cfg.platform_daily_loss+day_net-cfg.drawdown_reserve)
    distance = (signal.entry - signal.stop) * signal.side
    if distance < TICK or not math.isfinite(distance): return None, 'Invalid stop distance'
    cost = cfg.commission_rt + 2*cfg.slippage_ticks*TICK*POINT
    qty = min(cfg.max_contracts, math.floor(max(0, risk)/(distance*POINT+cost)))
    # Exact half exit requires an even position; never increase risk for a target template.
    qty -= qty % 2
    if qty < 2: return None, 'Risk budget cannot support 2 contracts required for the half exit'
    tp1_ticks = math.ceil(cfg.tp1_position_gross/(qty*POINT*TICK))
    first = signal.entry + signal.side*tp1_ticks*TICK
    candidates = sorted({tick_round(x, signal.side) for x in signal.levels if (x-first)*signal.side >= TICK}, reverse=signal.side < 0)
    # Structure-only targets: without a known level beyond TP1, reject the continuation setup.
    if not candidates: return None, f'No structural runner level beyond TP1 at {first:.2f} (${cfg.tp1_position_gross:g} position gross)'
    count = min(cfg.runner_targets, qty//2, len(candidates))
    sizes = [qty//2] + [(qty//2)//count + (i < (qty//2)%count) for i in range(count)]
    targets = [first] + candidates[:count]
    return {'side': signal.side, 'entry': signal.entry, 'stop': signal.stop, 'quantity': qty,
            'risk': round(qty*(distance*POINT+cost), 2), 'targets': [
                {'price': p, 'quantity': int(q), 'filled': 0, 'label': f'TP{i+1}'} for i, (p, q) in enumerate(zip(targets, sizes))],
            'strategy': signal.strategy, 'score': signal.score, 'features': signal.features, 'reason': signal.reason,
            'created': signal.timestamp, 'tp1_gross': qty*abs(first-signal.entry)*POINT}, 'Accepted: continuation limit entry'


def entry_block(account, cfg, ts):
    """Return the first existing Engine entry gate, preserving legacy precedence."""
    if not isinstance(account, AccountSnapshot):
        raise ValueError('entry risk requires an AccountSnapshot')
    if not isinstance(cfg, Config):
        raise ValueError('entry risk requires a Config')
    ts = _utc(ts, 'ts')
    if account.halt: return account.halt
    if account.data_paused: return 'Waiting for a stable fresh data feed'
    if not account.armed: return 'Entries paused by user'
    if account.mode != 'independent_trials':
        if account.day_net >= cfg.winning_day_net: return 'Winning-day target reached; new entries stopped'
        if account.day_count >= cfg.max_trades_per_day: return 'Maximum trades per day reached'
        if account.loss_count >= cfg.max_losing_trades: return 'Maximum losing trades reached'
        if account.day_locked: return 'Daily or account risk lock'
    if not cfg.entry_allowed(ts): return 'Waiting for selected entry window'
    if account.position_open: return 'Another position is open'
    if account.pending_entry: return 'Another entry is pending'
    if (account.mode != 'independent_trials' and account.last_entry_time and
            (ts-account.last_entry_time).total_seconds() < 60):
        return '60-second entry cooldown'
    return None


def _shadow_result(record, account, as_of, expires_at, cfg_digest, approved, reasons, plan=None):
    values = dict(
        decision_id=record.decision_id,
        candidate_id=record.selected_candidate_id,
        account_snapshot_id=account.snapshot_id,
        account_id=account.account_id,
        mode=account.mode,
        config_digest=cfg_digest,
        evaluated_at=as_of,
        expires_at=min(record.expires_at, expires_at),
        approved=approved,
        reasons=tuple(reasons),
        plan=freeze(plan) if plan is not None else None,
    )
    return ShadowRiskDecision(stable_id('shadow-risk', values), **values)


def evaluate_shadow_risk(record, cfg, account, as_of):
    """Evaluate an M4 record without mutation, probability sizing, or broker authority."""
    if not isinstance(record, DecisionRecord):
        raise ValueError('record must be a DecisionRecord')
    if not isinstance(cfg, Config):
        raise ValueError('cfg must be a Config')
    if not isinstance(account, AccountSnapshot):
        raise ValueError('account must be an AccountSnapshot')
    cfg.validate()
    now = _utc(as_of, 'as_of')
    cfg_digest = digest_config(cfg)
    account_expiry = min(
        account.expires_at,
        account.captured_at + timedelta(seconds=cfg.stale_seconds),
    )
    if not record.usable_at(now):
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                              ('DECISION_NOT_USABLE_OR_FRESH',))
    if cfg_digest != account.config_digest or cfg_digest != record.context.config_digest:
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                              ('CONFIG_DIGEST_MISMATCH',))
    if now < account.captured_at:
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                              ('ACCOUNT_SNAPSHOT_FROM_FUTURE',))
    if now >= account_expiry:
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                              ('ACCOUNT_SNAPSHOT_EXPIRED',))
    if account.mode == 'practice':
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                              ('PRACTICE_MODE_NOT_ALLOWED_FOR_SHADOW_RISK',))
    if account.mode == 'independent_trials':
        from .sessions import PaperConfig
        if not isinstance(cfg, PaperConfig) or cfg.paper_session != 'all':
            return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                                  ('INDEPENDENT_TRIALS_REQUIRES_ALL_SESSION_PAPER_CONFIG',))
    block = entry_block(account, cfg, now)
    if block:
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False, (block,))
    quality_rejection = record.selected_candidate.signal.setup_context.get('quality_rejection')
    if quality_rejection:
        return _shadow_result(record, account, now, account_expiry, cfg_digest, False,
                              ('Quality filter: ' + quality_rejection,))
    signal = record.selected_candidate.signal.as_signal()
    if account.mode == 'independent_trials':
        plan, reason = plan_trade_checked(
            signal, cfg, cfg.starting_balance, cfg.initial_loss_floor, 0)
    else:
        plan, reason = plan_trade_checked(
            signal, cfg, account.balance, account.floor, account.day_net)
    return _shadow_result(record, account, now, account_expiry, cfg_digest, plan is not None,
                          (reason,), plan)
