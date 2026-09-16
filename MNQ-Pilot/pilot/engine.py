from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
import uuid
from .domain import POINT,TICK,stamp,trading_day,tick_round,plan_trade,plan_trade_checked,Signal
from .market import Market

class Engine:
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
        if self.halt:return self.halt
        if self.data_paused:return 'Waiting for a stable fresh data feed'
        if not self.armed:return 'Entries paused by user'
        if not self.independent_trials:
            if self.day_net>=self.cfg.winning_day_net:return 'Winning-day target reached; new entries stopped'
            if self.day_count>=self.cfg.max_trades_per_day:return 'Maximum trades per day reached'
            if self.loss_count>=self.cfg.max_losing_trades:return 'Maximum losing trades reached'
            if self.day_locked:return 'Daily or account risk lock'
        if not self.cfg.entry_allowed(ts):return 'Waiting for selected entry window'
        if self.position:return 'Another position is open'
        if self.pending:return 'Another entry is pending'
        if not self.independent_trials and self.last_entry_time and (ts-self.last_entry_time).total_seconds()<60:return '60-second entry cooldown'
        return None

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

    def fill_scalp(self,plan,p):
        signal=Signal(**plan['signal']);original=signal.entry
        fill=tick_round(p.price+signal.side*self.cfg.slippage_ticks*TICK,signal.side)
        if (p.price-signal.stop)*signal.side<=0:
            self.cancel_pending('Scalp stop invalidated before fill');return
        if (fill-original)*signal.side>max(1,self.market.atr*.5):
            self.cancel_pending('Scalp price moved too far; entry chase cancelled');return
        signal.entry=fill
        updated,reason=self.plan_signal(signal)
        if not updated:self.cancel_pending('Fill recheck: '+reason);return
        updated['decision_id']=plan.get('decision_id');updated['signal_entry']=original
        self.fill_entry(updated,p)

    def fill_entry(self,plan,p):
        self.pending=None;self.day_count+=1
        self.last_entry_time=p.timestamp
        self.position=deepcopy(plan)
        self.position.update(id=str(uuid.uuid4()),remaining=plan['quantity'],opened=p.timestamp.isoformat(),gross=0.0,
                             fees=plan['quantity']*self.cfg.commission_rt/2,tp1_done=False,fills=[],source=self.source, paper_session=getattr(self.cfg,'paper_session','ny'),
                             evaluation_mode='independent_trials' if self.independent_trials else 'account_limits')
        self.balance-=self.position['fees']
        self.journal.decision_status(plan.get('decision_id'),'filled',f"Paper entry at {plan['entry']:.2f}")
        self.event('entry',f"{plan['strategy']}: {plan['quantity']} MNQ {'long' if plan['side']==1 else 'short'} filled",price=plan['entry'],decision_id=plan.get('decision_id'))

    def exit_qty(self,qty,price,ts,reason):
        p=self.position;qty=min(qty,p['remaining'])
        gross=(price-p['entry'])*p['side']*qty*POINT;fee=qty*self.cfg.commission_rt/2
        self.balance+=gross-fee;p['gross']+=gross;p['fees']+=fee;p['remaining']-=qty
        p['fills'].append({'timestamp':ts.isoformat(),'quantity':qty,'price':price,'reason':reason,'gross':gross,'fee':fee})
        self.event('exit',f'{reason}: {qty} MNQ',price=price,gross=round(gross,2))
        if p['remaining']==0:
            p['closed']=ts.isoformat();p['net']=round(p['gross']-p['fees'],2)
            self.journal.trade(p);self.last_completed=deepcopy(p)
            self.loss_count+=p['net']<0
            self.position=None
            if not self.independent_trials and (self.day_net>=self.cfg.winning_day_net or self.loss_count>=self.cfg.max_losing_trades or self.day_count>=self.cfg.max_trades_per_day):self.day_locked=True

    def close_all(self,price,ts,reason='Manual flatten'):
        self.cancel_pending(reason)
        if self.position:
            fill=tick_round(price-self.position['side']*self.cfg.slippage_ticks*TICK)
            self.exit_qty(self.position['remaining'],fill,ts,reason)
        self.save()

    def manage(self,p):
        pos=self.position
        if (p.price-pos['stop'])*pos['side']<=0:
            self.close_all(p.price,p.timestamp,'Trailing stop' if pos['tp1_done'] else 'Stop loss');return
        for i,target in enumerate(pos['targets']):
            if target['filled'] or (p.price-target['price'])*pos['side']<TICK:continue
            target['filled']=target['quantity']
            self.exit_qty(target['quantity'],target['price'],p.timestamp,target['label'])
            if self.position is None:return
            if i==0:
                pos['tp1_done']=True
                # Remaining contracts cover their own round trip and an exit slippage allowance.
                be=pos['entry']+pos['side']*(self.cfg.commission_rt/POINT+self.cfg.slippage_ticks*TICK)
                pos['stop']=tick_round(be,pos['side'])
                self.event('protect','TP1 filled; runner stop raised to cost-adjusted breakeven',stop=pos['stop'])
        if self.position and pos['tp1_done']:
            candidate=tick_round(p.price-pos['side']*self.market.atr*self.cfg.trail_atr_multiple,-pos['side'])
            if (candidate-pos['stop'])*pos['side']>0:pos['stop']=candidate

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
