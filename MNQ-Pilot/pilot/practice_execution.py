"""Opt-in durable native-bracket adapter; not wired to any launcher or M4.

Only an already explicitly enabled Practice integration may use this class.
All tests inject a fake ProjectX transport. No automatic mutation recovery.
"""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import math

from .agent_contracts import FrozenSignal, FrozenMap, config_digest, freeze, stable_id
from .domain import Config, POINT, TICK, stamp
from .order_intents import IntentError, IntentStore, OrderIntent, utc
from .projectx import ProjectX
from .risk import AccountSnapshot, entry_block, plan_trade_checked


class UncertainExecution(IntentError):
    pass


@dataclass(frozen=True)
class PracticeRiskApproval:
    """Local deterministic approval; still requires ProjectX account authorization."""
    account: AccountSnapshot
    signal: FrozenSignal
    contract_id: str
    decision_id: str
    code_version: str
    evaluated_at: datetime
    expires_at: datetime
    plan: FrozenMap

    def __post_init__(self):
        from .order_intents import text_id
        if not isinstance(self.account, AccountSnapshot) or self.account.mode != 'practice':
            raise ValueError('Practice account snapshot required')
        if not isinstance(self.signal, FrozenSignal):
            raise ValueError('frozen source signal required')
        for value in (self.contract_id, self.decision_id, self.code_version):
            text_id(value)
        if not self.account.account_id.isdecimal() or int(self.account.account_id) < 1:
            raise ValueError('Practice account id must be a positive numeric identity')
        object.__setattr__(self, 'evaluated_at', utc(self.evaluated_at))
        object.__setattr__(self, 'expires_at', utc(self.expires_at))
        if not self.account.captured_at <= self.evaluated_at < self.expires_at <= self.account.expires_at:
            raise ValueError('invalid approval validity')
        plan = freeze(self.plan)
        if not isinstance(plan, FrozenMap):
            raise ValueError('approval requires frozen plan')
        object.__setattr__(self, 'plan', plan)

    @property
    def risk_id(self):
        return stable_id('practice-risk', self)

    def intent(self):
        return OrderIntent(int(self.account.account_id), self.contract_id, self.decision_id,
                           self.risk_id, self.account.config_digest, self.code_version,
                           self.evaluated_at, self.expires_at, self.plan)


def assess_practice_risk(signal, cfg, account, *, contract_id, decision_id, code_version, as_of):
    """Opt-in account planner; cannot accept M4 shadow output as authorization."""
    if type(cfg) is not Config or not isinstance(account, AccountSnapshot) or account.mode != 'practice':
        raise IntentError('Practice risk requires account Config and Practice snapshot')
    if not isinstance(signal, FrozenSignal) or signal.kind != 'continuation':
        raise IntentError('Practice risk requires an existing continuation signal')
    cfg.validate()
    now = utc(as_of)
    expiry = min(account.expires_at, account.captured_at + timedelta(seconds=cfg.stale_seconds),
                 stamp(signal.timestamp) + timedelta(seconds=cfg.stale_seconds))
    if not account.captured_at <= now < expiry or stamp(signal.timestamp) > now:
        raise IntentError('account or signal evidence is stale or future')
    if account.config_digest != config_digest(cfg):
        raise IntentError('account configuration mismatch')
    reason = entry_block(account, cfg, now)
    if reason:
        raise IntentError(reason)
    if signal.setup_context.get('quality_rejection'):
        raise IntentError('source quality rejection')
    plan, reason = plan_trade_checked(signal.as_signal(), cfg, account.balance, account.floor, account.day_net)
    if plan is None:
        raise IntentError(reason)
    return PracticeRiskApproval(account, signal, contract_id, decision_id, code_version,
                                now, expiry, freeze(plan))


class PracticeExecutionAdapter:
    def __init__(self, api, store, cfg, *, enabled=False, clock=None):
        if not isinstance(api, ProjectX) or not isinstance(store, IntentStore):
            raise ValueError('ProjectX transport and dedicated IntentStore required')
        # Research configuration subclasses must not enter this account path.
        if type(cfg) is not Config:
            raise ValueError('Practice requires the account Config, not research settings')
        cfg.validate()
        if type(enabled) is not bool:
            raise ValueError('explicit boolean enable flag required')
        self.api, self.store, self.cfg = api, store, cfg
        self.enabled = enabled
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def _fresh(self, intent):
        now = utc(self.clock())
        if not intent.created_at <= now < intent.expires_at:
            raise IntentError('intent expired or not yet available')
        return now

    def submit(self, approval):
        if not self.enabled:
            raise IntentError('durable Practice adapter is disabled')
        if not isinstance(approval, PracticeRiskApproval):
            raise ValueError('deterministic Practice risk approval required')
        intent = approval.intent()
        if intent.config_digest != config_digest(self.cfg):
            raise IntentError('intent configuration mismatch')
        now = self._fresh(intent)
        self._recheck_risk(approval, now)
        if (intent.expires_at - intent.created_at).total_seconds() > self.cfg.stale_seconds:
            raise IntentError('intent exceeds the configured freshness bound')
        plan = intent.plan.to_dict()
        budget = plan.get('risk')
        cost = self.cfg.commission_rt + 2 * self.cfg.slippage_ticks * TICK * POINT
        actual_risk = round(plan['quantity'] * (abs(plan['entry'] - plan['stop']) * POINT + cost), 2)
        if (type(budget) not in (int, float) or not math.isfinite(budget) or
                budget != actual_risk or budget > self.cfg.max_trade_risk or
                plan['quantity'] > self.cfg.max_contracts):
            raise IntentError('intent risk or quantity invalid')
        # Existing verification enforces simulated/tradeable Practice name,
        # excludes XFA/Combine/Live, and checks the explicit local environment flag.
        account = self.api.verify_practice(intent.account_id)
        balance = account.get('balance')
        if (type(balance) not in (int, float) or not math.isfinite(balance)
                or balance != approval.account.balance):
            raise IntentError('account balance changed; fresh risk assessment required')
        if self.api.open_orders(intent.account_id) or self.api.positions(intent.account_id):
            raise IntentError('account exposure requires reconciliation')
        # Session owner supplies floor/day totals/counters; never infer these
        # from a current balance or import an independent research budget.
        self._recheck_risk(approval, self._fresh(intent))
        self.store.prepare(intent)
        self.store.claim(intent, self._fresh(intent))
        try:
            for number, target in enumerate(plan['targets']):
                now = self._fresh(intent)
                self._recheck_risk(approval, now)
                self.store.start_leg(intent.intent_id, number, now)
                leg = {**plan, 'quantity': target['quantity'], 'target': target['price']}
                reply = self.api.bracket(intent.account_id, intent.contract_id, leg, intent.tag(number))
                if not isinstance(reply, dict) or type(reply.get('orderId')) is not int or reply['orderId'] <= 0:
                    raise UncertainExecution('missing native order identity')
                self.store.acknowledge(intent.intent_id, number, reply['orderId'], utc(self.clock()))
            self.store.finish(intent.intent_id, utc(self.clock()))
        except Exception:
            # Even a local persistence failure after send is an uncertain result.
            # Keep dispatching state if recording UNKNOWN also fails; no retry.
            try:
                self.store.finish(intent.intent_id, utc(self.clock()), uncertain=True)
            except Exception:
                pass
            raise UncertainExecution('basket uncertain; reconcile durable intent without resending; native protection retained') from None
        return self.store.snapshot(intent.intent_id)

    def _recheck_risk(self, approval, now):
        checked = assess_practice_risk(approval.signal, self.cfg, approval.account,
            contract_id=approval.contract_id, decision_id=approval.decision_id,
            code_version=approval.code_version, as_of=now)
        if checked.plan != approval.plan:
            raise IntentError('approval plan differs from deterministic risk result')
