from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
from .agent_contracts import config_digest
from .domain import POINT,TICK,stamp,trading_day
from .market import Market
from .paper_execution import PaperExecutionMixin
from .risk import AccountSnapshot, entry_block as risk_entry_block, plan_trade_checked

class Engine(PaperExecutionMixin):
    """Event-driven paper executor. No network order endpoint is called here."""
    def __init__(self,cfg,journal,source='demo'):
        self.cfg=cfg;self.journal=journal;self.source=source;self.market=Market(cfg)
        saved=journal.load('account',{})
        self.balance=saved.get('balance',cfg.starting_balance)
        self.floor=saved.get('floor',cfg.initial_loss_floor)
        self.day=saved.get('day');self.day_start=saved.get('day_start',self.balance)
        self.winning_days=saved.get('winning_days',0);self.day_count=saved.get('day_count',0)
        self.loss_count=saved.get('loss_count',0);self.day_locked=saved.get('day_locked',False)
        self.position=journal.load('position');self.pending=None
        self.armed=False;self.halt='Recovered open paper position; use Flatten before resuming' if self.position else None
        self.last_signal=None;self.last_reason='Start a demo or connect market data'
        self.last_timestamp=None;self.last_completed=None
        self.data_paused=False;self.last_entry_time=None
        self._saved_state={}
        self.allowed_strategies=None;self.signal_gate=None

    @property
    def day_net(self):return self.balance-self.day_start

    @property
    def independent_trials(self):
        from .sessions import PaperConfig
        return (self.source in ('shadow','replay','backtest_bars','adaptive_shadow')
                and isinstance(self.cfg,PaperConfig) and self.cfg.paper_session=='all')

    def plan_signal(self,signal):
        if self.independent_trials:
            # A fresh virtual risk budget for each trade; cumulative P&L is still recorded.
            return plan_trade_checked(signal,self.cfg,self.cfg.starting_balance,self.cfg.initial_loss_floor,0)
        return plan_trade_checked(signal,self.cfg,self.balance,self.floor,self.day_net)

    def unrealized(self,price=None):
        p=self.position
        if not p:return 0
        price=price if price is not None else self.market.last.price if self.market.last else p['entry']
        return (price-p['entry'])*p['side']*p['remaining']*POINT

    def save(self):
        values={'account':{k:getattr(self,k) for k in ['balance','floor','day','day_start','winning_days','day_count','loss_count','day_locked']},'position':self.position}
        for key,value in values.items():
            if key not in self._saved_state or value!=self._saved_state[key]:
                self.journal.save(key,value);self._saved_state[key]=deepcopy(value)

    def event(self,kind,message,**kw):
        self.journal.event(kind,{'message':message,**kw},self.last_timestamp.isoformat() if self.last_timestamp else None)

    def rollover(self,p):
        day=trading_day(p.timestamp)
        if day!=self.day:
            if self.position:self.close_all(p.price,p.timestamp,'Session boundary')
            if self.day:
                self.winning_days+=self.day_net>=self.cfg.winning_day_net
                if not self.independent_trials:self.floor=min(0,max(self.floor,self.balance-2000))
            self.cancel_pending('Trading day changed')
            self.day=day;self.day_start=self.balance;self.day_count=0;self.loss_count=0;self.day_locked=False
            self.save()

    def halt_now(self,message):
        self.cancel_pending(message);self.halt=message;self.armed=False;self.event('halt',message)

    def cancel_pending(self,reason,status='cancelled'):
        if self.pending:
            self.journal.decision_status(self.pending.get('decision_id'),status,reason)
            self.event('cancel',reason,decision_id=self.pending.get('decision_id'))
        self.pending=None

    def entry_block(self,ts):
        ts=stamp(ts)
        account=AccountSnapshot(
            account_id=f'paper:{self.source}',
            mode='independent_trials' if self.independent_trials else 'paper',
            captured_at=ts,expires_at=ts+timedelta(seconds=self.cfg.stale_seconds),
            balance=self.balance,floor=self.floor,day_net=self.day_net,
            day_count=self.day_count,loss_count=self.loss_count,day_locked=bool(self.day_locked),
            position_open=bool(self.position),pending_entry=bool(self.pending),armed=bool(self.armed),
            data_paused=bool(self.data_paused),halt=self.halt,last_entry_time=self.last_entry_time,
            config_digest=config_digest(self.cfg))
        return risk_entry_block(account,self.cfg,ts)

    def scan(self,ts):
        signals=self.market.signals(self.cfg)
        if self.allowed_strategies is not None:signals=[s for s in signals if s.strategy in self.allowed_strategies]
        if not signals:
            self.last_reason=self.entry_block(ts) or (f'Warming up: {min(len(self.market.bars),10)}/10 completed bars; 3 VWAP samples required'
                if len(self.market.bars)<10 or len(self.market.vwaps)<3 else 'Scanning completed bars for a qualified setup')
            return
        for signal in signals:
            payload=asdict(signal);self.last_signal=payload
            block=self.entry_block(ts)
            if not block and signal.setup_context.get('quality_rejection'):block='Quality filter: '+signal.setup_context['quality_rejection']
            if not block and self.signal_gate:block=self.signal_gate(signal)
            plan,reason=(None,block) if block else self.plan_signal(signal)
            status='blocked' if block else 'accepted' if plan else 'rejected'
            identity=self.journal.decision(payload,status,reason)
            self.event('signal',f'{signal.strategy}: {reason}',signal=payload,accepted=bool(plan),decision_id=identity)
            if plan:
                plan['decision_id']=identity;self.pending=plan
                self.last_reason=f'{signal.strategy}: {reason}'
            elif not self.pending:self.last_reason=f'{signal.strategy}: {reason}'

    def on_print(self,p):
        if self.last_timestamp and p.timestamp<self.last_timestamp:raise ValueError('Out-of-order print rejected')
        self.last_timestamp=p.timestamp;self.rollover(p)
        closed=self.market.update(p)
        if self.cfg.must_flatten(p.timestamp):
            self.cancel_pending('Trading session closed')
            if self.position:self.close_all(p.price,p.timestamp,'Scheduled flatten')
            self.last_reason='Outside trading hours';self.save();return
        equity=self.balance+self.unrealized(p.price)
        estimated_exit=(self.position['remaining']*self.cfg.commission_rt/2 if self.position else 0)
        if not self.independent_trials and (equity-estimated_exit<=self.floor+self.cfg.drawdown_reserve or
            self.day_net+self.unrealized(p.price)-estimated_exit<=-self.cfg.bot_daily_loss or
            self.day_net+self.unrealized(p.price)-estimated_exit<=-self.cfg.platform_daily_loss+self.cfg.drawdown_reserve):
            if self.position:self.close_all(p.price,p.timestamp,'Risk limit')
            self.day_locked=True;self.cancel_pending('Daily or account risk lock');self.last_reason='Daily or account risk lock';self.save();return
        if self.position:self.manage(p)
        if self.pending and not self.position:
            plan=self.pending
            expiry=5 if plan.get('entry_type')=='next_print' else self.cfg.limit_expiry_seconds
            if (p.timestamp-stamp(plan['created'])).total_seconds()>expiry:
                self.cancel_pending('Entry expired before an eligible fill','expired')
            elif not self.cfg.entry_allowed(p.timestamp) or not self.armed or self.data_paused or self.halt or (self.day_locked and not self.independent_trials):
                self.cancel_pending('Entry permission no longer available')
            elif p.timestamp>stamp(plan['created']) and plan.get('entry_type')=='next_print':
                self.fill_scalp(plan,p)
            elif p.timestamp>stamp(plan['created']) and (p.price-plan['entry'])*plan['side']<=-TICK:
                # Trade-through fills only. Cancel if price has already invalidated the stop.
                if (p.price-plan['stop'])*plan['side']<=0:self.cancel_pending('Setup invalidated before entry')
                else:self.fill_entry(plan,p)
        if closed:self.scan(p.timestamp)
        self.save()

    def snapshot(self):
        from .research import strategy_summary
        return {'source':self.source,'armed':self.armed,'halt':self.halt,'data_paused':self.data_paused,'reason':self.last_reason,
                'independent_trials':self.independent_trials,
                'balance':round(self.balance,2),'floor':round(self.floor,2),'day_net':round(self.day_net,2),
                'unrealized':round(self.unrealized(),2),'winning_days':self.winning_days,
                'today_qualifies':self.day_net>=self.cfg.winning_day_net,'day_locked':self.day_locked and not self.independent_trials,
                'trades_today':self.day_count,'position':self.position,'pending':self.pending,
                'last_signal':self.last_signal,'config':asdict(self.cfg),'market':self.market.snapshot(),
                'events':self.journal.recent(),'trades':self.journal.trades()[-100:],
                'diagnostics':self.journal.diagnostics(),
                'strategy_summary':strategy_summary(self.journal.trades()),
                'model':{'status':'Uncalibrated baseline','risk_mode':'Fixed base risk; model-based sizing disabled'}}
