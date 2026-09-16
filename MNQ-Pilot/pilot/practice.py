"""Experimental local Practice-only automation. Never accepts an XFA account.

Uses native order-attached OCO brackets. The dashboard's paper engine remains separate.
Start only after reading docs/PRACTICE.md and checking the day's market calendar.
"""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import os,json,time,threading,uuid,math
from .domain import Config,NY,CT,stamp,trading_day,plan_trade,TICK,POINT,tick_round
from .market import Market
from .projectx import ProjectX,ProjectXError,TradeStream,UncertainOrder

class PracticeSession:
    def __init__(self,api,cfg,account,contract,state_path):
        self.api=api;self.cfg=cfg;self.account=account;self.account_id=account['id'];self.contract=contract['id']
        self.path=Path(state_path);self.market=Market();self.lock=threading.RLock()
        self.started=datetime.now(timezone.utc);self.day=trading_day(self.started)
        self.balance_start=float(account['balance']);self.balance=self.balance_start
        self.floor=self.balance_start-2000;self.basket=None;self.count=0;self.losses=0;self.halted=False
        self.last_received=None;self.latest_signal=None;self.last_signal_time=None;self.sequence=uuid.uuid4().hex[:10];self.cleanup_started=False
        if self.path.exists():raise ProjectXError('A previous Practice session journal exists. Reconcile it and archive it before a new session.')
        if api.open_orders(self.account_id) or api.positions(self.account_id):raise ProjectXError('Practice automation requires an empty account with no open orders')
        day_start=(self.started.astimezone(CT).replace(hour=17,minute=0,second=0,microsecond=0))
        if day_start>self.started:day_start-=timedelta(days=1)
        trades=api.call('Trade/search',{'accountId':self.account_id,'startTimestamp':day_start.astimezone(timezone.utc).isoformat(),'endTimestamp':self.started.isoformat()}).get('trades')
        if trades is None or trades:raise ProjectXError('Use a Practice account with no trading activity in the current trading day')
        self.save('Practice session initialized; no order submitted')

    def save(self,message):
        payload={'started':self.started.isoformat(),'message':message,'account_id':self.account_id,'contract':self.contract,
                 'basket':self.basket,'halted':self.halted,'trades':self.count,'losses':self.losses,
                 'starting_balance':self.balance_start,'balance':self.balance}
        temp=self.path.with_suffix('.tmp');temp.write_text(json.dumps(payload,indent=2));temp.replace(self.path)
        print(datetime.now().strftime('%H:%M:%S'),message,flush=True)

    def on_print(self,p):
        with self.lock:
            now=datetime.now(timezone.utc)
            if abs((now-p.timestamp).total_seconds())>self.cfg.stale_seconds:
                self.halted=True;return
            closed=self.market.update(p);self.last_received=time.monotonic()
            if closed:self.latest_signal=self.market.signal(self.cfg)

    def on_fault(self,message):
        with self.lock:self.halted=True;self.save(message+' Native brackets remain with the platform; inspect the account.')

    def submit(self,plan):
        # Check account state immediately before a basket; don't infer exclusivity from stale state.
        if self.halted:raise ProjectXError('Session halted; entry refused')
        if plan['risk']>self.cfg.max_trade_risk or sum(t['quantity'] for t in plan['targets'])!=plan['quantity']:raise ProjectXError('Basket risk or quantities invalid')
        if self.api.open_orders(self.account_id) or self.api.positions(self.account_id):raise ProjectXError('Unexpected exposure; entry refused')
        self.basket={'plan':plan,'parents':[],'submitted':datetime.now(timezone.utc).isoformat(),
                     'balance_before':self.balance,'tp1_done':False,'filled':False,'entry_price':None}
        self.count+=1;self.save('Recording basket intent before transmitting orders')
        try:
            for i,t in enumerate(plan['targets']):
                if self.halted:raise ProjectXError('Feed fault during basket submission')
                leg={**plan,'quantity':t['quantity'],'target':t['price']}
                result=self.api.bracket(self.account_id,self.contract,leg,f'pilot-{self.sequence}-{self.count}-{i}')
                self.basket['parents'].append(result['orderId']);self.save(f'Practice entry leg {i+1} accepted; fill unconfirmed')
        except Exception:
            # No placement retry. Native protective brackets cover any accepted fills.
            self.halted=True;self.save('Basket submission failed or is uncertain; reconciliation required')
            raise

    def cancel_and_flatten(self,reason):
        if self.cleanup_started:raise ProjectXError('Cleanup already attempted; reconcile instead of retrying uncertain mutations')
        self.cleanup_started=True
        self.halted=True;self.save(reason+' — requesting Practice flatten')
        # This Practice account is reserved exclusively for this process.
        for order in self.api.open_orders(self.account_id):
            if self.basket and order.get('contractId')==self.contract and order.get('side')==(0 if self.basket['plan']['side']==1 else 1):
                self.api.call('Order/cancel',{'accountId':self.account_id,'orderId':order['id']})
        if self.basket:
            entry_side=0 if self.basket['plan']['side']==1 else 1
            if any(o.get('contractId')==self.contract and o.get('side')==entry_side for o in self.api.open_orders(self.account_id)):
                raise ProjectXError('Entry cancellations not yet confirmed; protection retained')
        positions=self.api.positions(self.account_id)
        if any(p['contractId']==self.contract and p.get('size',0)>0 for p in positions):
            self.api.call('Position/closeContract',{'accountId':self.account_id,'contractId':self.contract})
        # Do not cancel protection until confirmed flat. A rejected/uncertain flatten stops here.
        if any(p['contractId']==self.contract and p.get('size',0)>0 for p in self.api.positions(self.account_id)):
            raise ProjectXError('Practice flatten not confirmed; native protection retained')
        for order in self.api.open_orders(self.account_id):
            if order.get('contractId')==self.contract:self.api.call('Order/cancel',{'accountId':self.account_id,'orderId':order['id']})
        self.basket=None;self.save('Practice account confirmed flat; session halted')

    def step(self):
        now=datetime.now(timezone.utc)
        with self.lock:
            stale=self.last_received is None or time.monotonic()-self.last_received>self.cfg.stale_seconds
            mark=self.market.last.price if self.market.last else None
            signal=self.latest_signal
            atr=self.market.atr
        if self.halted or stale:
            if self.basket:self.cancel_and_flatten('Halt or stale data')
            elif stale and self.last_received:self.halted=True;self.save('Stale data; no new entries')
            return
        accounts=self.api.accounts();account=next((a for a in accounts if a['id']==self.account_id),None)
        if not account or not account.get('canTrade'):raise ProjectXError('Practice account is no longer tradeable')
        self.balance=float(account['balance']);day_net=self.balance-self.balance_start
        positions=self.api.positions(self.account_id)
        if any(p['contractId']!=self.contract for p in positions):raise ProjectXError('Unexpected instrument in reserved Practice account')
        position=next((p for p in positions if p['contractId']==self.contract and p.get('size',0)>0),None)
        unreal=0
        if position:
            side=1 if position['type']==1 else -1
            unreal=(mark-position['averagePrice'])*side*position['size']*POINT
        if self.cfg.must_flatten(now) or trading_day(now)!=self.day:
            if self.basket or position:self.cancel_and_flatten('Scheduled session end')
            else:self.halted=True
            return
        if day_net+unreal<=-self.cfg.bot_daily_loss+self.cfg.drawdown_reserve or self.balance+unreal<=self.floor+self.cfg.drawdown_reserve:
            self.cancel_and_flatten('Practice risk buffer reached');return
        if not self.basket:
            if position or self.api.open_orders(self.account_id):raise ProjectXError('Unexpected exposure; manual reconciliation required')
            if day_net>=self.cfg.winning_day_net or self.count>=self.cfg.max_trades_per_day or self.losses>=self.cfg.max_losing_trades:
                self.halted=True;self.save('Daily entry policy reached; no further trades');return
            if signal and signal.timestamp!=self.last_signal_time and self.cfg.entry_allowed(now):
                self.last_signal_time=signal.timestamp
                if (now-stamp(signal.timestamp)).total_seconds()>5:return
                plan=plan_trade(signal,self.cfg,self.balance,self.floor,day_net)
                if plan:self.submit(plan)
            return
        b=self.basket;plan=b['plan'];age=(now-stamp(b['submitted'])).total_seconds()
        orders=self.api.call('Order/search',{'accountId':self.account_id,'startTimestamp':b['submitted'],'endTimestamp':now.isoformat()})['orders']
        by_id={o['id']:o for o in orders};parents=[by_id.get(i) for i in b['parents']]
        if any(o and o.get('status')==5 for o in parents):self.cancel_and_flatten('An entry was rejected');return
        filled=bool(parents) and all(o and o.get('status')==2 for o in parents)
        if not filled:
            if position and age>3:self.cancel_and_flatten('Uneven or partial basket fill; conservative abort');return
            if age>self.cfg.limit_expiry_seconds:self.cancel_and_flatten('Entry timed out');return
            return
        open_orders=self.api.open_orders(self.account_id)
        if position:
            actual_side=1 if position['type']==1 else -1
            if actual_side!=plan['side'] or position['size']>plan['quantity']:self.cancel_and_flatten('Unexpected position direction or size');return
            b['filled']=True;b['entry_price']=position['averagePrice']
            exits=[o for o in open_orders if o['contractId']==self.contract and o['side']!=(0 if plan['side']==1 else 1)]
            stops=[o for o in exits if o.get('type')==4 and o.get('stopPrice') is not None]
            if sum(o['size']-o.get('fillVolume',0) for o in stops)!=position['size']:
                self.cancel_and_flatten('Protective stop coverage does not match the open position');return
            # Only filled native limit EXITS count as profit-taking; a smaller position alone is insufficient.
            limit_fills=[o for o in orders if o['id'] not in b['parents'] and o.get('contractId')==self.contract and o.get('type')==1 and o.get('status')==2 and o.get('side')!=(0 if plan['side']==1 else 1) and o.get('filledPrice') is not None and (o['filledPrice']-b['entry_price'])*plan['side']>0]
            if sum(o['size'] for o in limit_fills)>=plan['quantity']//2:b['tp1_done']=True
            if b['tp1_done']:
                be=tick_round(b['entry_price']+plan['side']*(self.cfg.commission_rt/POINT+self.cfg.slippage_ticks*TICK),plan['side'])
                trail=tick_round(mark-plan['side']*atr*self.cfg.trail_atr_multiple,-plan['side'])
                new=max(be,trail) if plan['side']==1 else min(be,trail)
                if (mark-new)*plan['side']<=0:self.cancel_and_flatten('Market crossed proposed protective stop');return
                for stop in stops:
                    if (new-stop['stopPrice'])*plan['side']>=TICK:self.api.tighten_stop(self.account_id,stop,new)
            self.save('Managing native Practice brackets'+('; runners protected' if b['tp1_done'] else ''))
        else:
            # Every entry was filled and position is now flat: remove any surviving exit orders.
            for order in open_orders:
                if order['contractId']==self.contract:self.api.call('Order/cancel',{'accountId':self.account_id,'orderId':order['id']})
            self.balance=float(next(a for a in self.api.accounts() if a['id']==self.account_id)['balance'])
            self.losses+=self.balance<b['balance_before'];self.basket=None;self.save('Practice basket closed; actual account balance reconciled')

def main():
    cfg=Config.load(Path('config.json'))
    expected=os.environ.get('PILOT_PRACTICE_ACCOUNT_ID','')
    if not expected.isdigit():raise SystemExit('Set PILOT_PRACTICE_ACCOUNT_ID to the intended Practice account ID')
    # A deliberate per-session calendar review is required for this experimental adapter.
    today=datetime.now(NY).date().isoformat()
    if os.environ.get('PILOT_REVIEWED_SESSION_DATE')!=today:
        raise SystemExit('Review holidays, early close and news blackouts; set PILOT_REVIEWED_SESSION_DATE to today’s New York date')
    api=ProjectX();account=api.verify_practice(int(expected));contract=api.select_mnq()
    Path('data').mkdir(exist_ok=True)
    session=PracticeSession(api,cfg,account,contract,'data/practice-session.json')
    stream=TradeStream(api,contract['id'],session.on_print,lambda s:print(s,flush=True),session.on_fault)
    threading.Thread(target=stream.run,daemon=True).start()
    print('PRACTICE ONLY. Keep this console running; Ctrl+C requests cancellation and flattening.')
    try:
        while not session.halted:
            session.step();time.sleep(1)
    except KeyboardInterrupt:
        session.cancel_and_flatten('Operator stopped Practice session')
    except Exception as e:
        session.halted=True;session.save(f'Execution stopped: {type(e).__name__}. Inspect the Practice account immediately.')
        if not session.cleanup_started:
            try:session.cancel_and_flatten('Execution fault')
            except Exception:print('Flatten could not be confirmed. Inspect native orders and position in TopstepX immediately.',flush=True)
    finally:
        if session.basket and not session.cleanup_started:
            try:session.cancel_and_flatten('Session shutdown')
            except Exception:print('Shutdown: native position/order reconciliation is still required in TopstepX.',flush=True)
        stream.stop()

if __name__=='__main__':main()
