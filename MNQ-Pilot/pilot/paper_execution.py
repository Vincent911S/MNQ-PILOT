"""Mechanical local-paper fill and position lifecycle extracted from Engine."""
from copy import deepcopy
import uuid

from .domain import POINT, TICK, Signal, tick_round


class PaperExecutionMixin:
    """Paper-only execution mechanics; subclasses provide state and journal hooks."""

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
