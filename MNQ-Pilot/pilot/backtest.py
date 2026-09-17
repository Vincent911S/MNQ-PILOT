"""Offline, isolated strategy evaluation with explicit tick and OHLC fill policies."""
from collections import Counter
from dataclasses import asdict
from datetime import timedelta
import hashlib,json,math
from pathlib import Path
from .domain import Config,Print,POINT,TICK,stamp,tick_round,trading_day
from .engine import Engine
from .journal import Journal
from .market import Market
from .sessions import paper_config
from .scalps import NAMES, PROFILES
from .diagnostics import trade_diagnostics
from .research import FEATURES,predict
from .historical import read_bars
from .feeds import read_csv,read_events
from .market_data import TradeEvent
from .market_state import ReplayContinuity,reset_market

MODELS={'ema':NAMES[0],'breakout':NAMES[1],'reclaim':NAMES[2],
        'scalps':'All scalp models','continuation':'Original continuation','mixed':'Scalps + continuation'}

class CandleMarket(Market):
    def append_bar(self,b):
        start=stamp(b.timestamp);day=trading_day(start)
        if day!=self.day:
            self.day=day;self.bars.clear();self.prior_levels=[]
        anchor=self.cfg.vwap_anchor(start)
        if anchor!=self.anchor:
            self.anchor=anchor;self.pv=self.volume=0;self.vwaps.clear();self.vwap_first=None
        self.bars.append(b)
        if start>=anchor:
            if self.vwap_first is None:self.vwap_first=start
            self.pv+=(b.high+b.low+b.close)/3*b.volume;self.volume+=b.volume
            if self.vwap is not None:self.vwaps.append(self.vwap)
        # A close mark for valuation/signals, never passed through tick aggregation.
        self.last=Print(start+timedelta(minutes=1),b.close,1)
        self.coverage.bar(b.timestamp)

class CandleEngine(Engine):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.market=CandleMarket(self.cfg)

    def manage_bar(self,b):
        if not self.position:return
        p=self.position;p.setdefault('ambiguous_exit_bar',False)
        start=stamp(b.timestamp);end=start+timedelta(minutes=1)-timedelta(microseconds=1)
        side=p['side'];extreme=b.low if side==1 else b.high
        # The strongest of strategy stop and current account/daily guards wins.
        cash_floor=max(self.floor+self.cfg.drawdown_reserve,self.day_start-self.cfg.bot_daily_loss,
                       self.day_start-self.cfg.platform_daily_loss+self.cfg.drawdown_reserve)
        exit_fees=p['remaining']*self.cfg.commission_rt/2
        risk_price=p['entry']+side*(cash_floor-self.balance+exit_fees)/(p['remaining']*POINT)
        risk_first=(risk_price-p['stop'])*side>=0
        if self.independent_trials:risk_first=False
        stop=risk_price if risk_first else p['stop']
        if (b.open-stop)*side<=0:
            self.close_all(b.open,start,'Risk limit gap' if risk_first else 'Stop gap')
            if risk_first:self.day_locked=True
            return
        # If stop and target occur in the same bar, assume the stop was first.
        if (extreme-stop)*side<=0:
            target=p['targets'][0]['price']
            favorable=b.high if side==1 else b.low
            if (favorable-target)*side>=TICK:p['ambiguous_exit_bar']=True
            self.close_all(tick_round(stop,side),end,'Risk limit' if risk_first else 'Stop loss')
            if risk_first:self.day_locked=True
            return
        target=p['targets'][0];favorable=b.high if side==1 else b.low
        if (favorable-target['price'])*side>=TICK:
            self.exit_qty(p['remaining'],target['price'],end,'Scalp TP')

    def on_bar(self,b):
        start=stamp(b.timestamp);end=start+timedelta(minutes=1)
        mark=Print(start,b.open,1);self.last_timestamp=start;self.rollover(mark)
        self.market.last=mark
        if self.cfg.must_flatten(start):
            self.close_all(b.open,start,'Scheduled flatten')
        else:
            if self.pending and not self.position:
                plan=self.pending;self.pending=None
                block=self.entry_block(start)
                self.pending=plan
                if block:self.cancel_pending(block)
                elif start!=stamp(plan['created']):self.cancel_pending('Missing next bar; entry expired','expired')
                else:self.fill_scalp(plan,mark)
            self.manage_bar(b)
        self.market.append_bar(b);self.last_timestamp=end
        if self.cfg.must_flatten(end):self.close_all(b.close,end,'Scheduled flatten')
        else:self.scan(end)
        self.save()

def candidate_gate(report,dataset_start):
    model=report.get('model',{});threshold=report.get('threshold')
    if model.get('features')!=FEATURES:raise ValueError('Candidate feature schema does not match this build')
    for key,n in [('weights',8),('means',7),('scales',7)]:
        values=model.get(key)
        if not isinstance(values,list) or len(values)!=n or any(type(x) not in (int,float) or not math.isfinite(x) for x in values):
            raise ValueError('Invalid candidate model parameters')
    if any(x<=0 for x in model['scales']) or type(threshold) not in (int,float) or not 0<=threshold<=1:
        raise ValueError('Invalid candidate scale or threshold')
    used=[d for days in report.get('partitions',{}).values() for d in days]
    if not used or stamp(dataset_start).date().isoformat()<=max(used):
        raise ValueError('Candidate evaluation requires a dataset starting AFTER all model training, validation and test dates')
    return lambda s: None if predict(model,s.features)>=threshold else 'Candidate model filtered this setup'

def summarize(trades,curve,decisions,starting_balance):
    net=sum(t['net'] for t in trades);gains=sum(max(0,t['net']) for t in trades);loss=-sum(min(0,t['net']) for t in trades)
    peak=starting_balance;dd=0
    for point in curve:peak=max(peak,point['equity']);dd=max(dd,peak-point['equity'])
    realized=peak_r=0;closed_dd=0;streak=worst=0;days={}
    for t in trades:
        realized+=t['net'];peak_r=max(peak_r,realized);closed_dd=max(closed_dd,peak_r-realized)
        streak=streak+1 if t['net']<0 else 0;worst=max(worst,streak)
        day=trading_day(stamp(t['closed']));days[day]=days.get(day,0)+t['net']
    n=len(trades)
    return {'trades':n,'net':round(net,2),'gross':round(sum(t['gross'] for t in trades),2),
      'fees':round(sum(t['fees'] for t in trades),2),'win_rate':sum(t['net']>0 for t in trades)/n if n else None,
      'expectancy':round(net/n,2) if n else None,'profit_factor':round(gains/loss,3) if loss else None,
      'max_sampled_equity_drawdown':round(dd,2),'max_closed_trade_drawdown':round(closed_dd,2),
      'max_losing_streak':worst,'winning_days':sum(v>=150 for v in days.values()),'daily_net':days,
      'extra_2_ticks_each_side_net':round(net-sum(t['quantity']*2*2*.5 for t in trades),2),
      'decisions':dict(Counter(d['status'] for d in decisions)),
      'gap_affected_trades':sum(bool(t.get('data_gap')) for t in trades)}

def run_backtest(path,metadata,cfg,model_key,cancel,progress,candidate=None,profile='baseline'):
    kind=metadata['kind']
    if model_key not in MODELS:raise ValueError('Unknown strategy')
    if profile not in PROFILES:raise ValueError('Unknown research profile')
    if profile!='baseline' and (candidate or model_key in ('continuation','mixed')):
        raise ValueError('Research profiles require scalp rules without an AI candidate filter')
    if kind=='bars' and model_key in ('continuation','mixed'):
        raise ValueError('Original continuation/profile models require tick data in this backtester')
    selected=paper_config(cfg,cfg.paper_session,'continuation' if model_key=='continuation' else 'mixed' if model_key=='mixed' else 'scalp')
    selected.scalp_profile=profile
    j=Journal(':memory:');e=(CandleEngine if kind=='bars' else Engine)(selected,j,'backtest_bars' if kind=='bars' else 'replay')
    if model_key in ('ema','breakout','reclaim'):e.allowed_strategies={MODELS[model_key]}
    if candidate:e.signal_gate=candidate_gate(candidate,metadata['start'])
    elif PROFILES[profile]['quality']:
        e.signal_gate=lambda signal: ('Quality filter: '+signal.setup_context['quality_rejection']) if signal.setup_context.get('quality_rejection') else None
    e.armed=True;curve=[];previous=None;count=0;gap_resets=0;last_sample=None
    observed_peak=selected.starting_balance;observed_dd=0
    continuity=ReplayContinuity(selected.stale_seconds)
    try:
        for row in (read_bars(path) if kind=='bars' else read_events(path)):
            if count%250==0:
                if cancel.is_set():raise InterruptedError('Cancelled')
                progress(count/max(1,metadata['rows']),f'{MODELS[model_key]}: {count:,} / {metadata["rows"]:,} rows')
            ts=stamp(row.timestamp)
            gap=(previous is not None and (ts-previous).total_seconds()>60) if kind=='bars' else continuity.observe(row)
            if isinstance(row,TradeEvent):row=row.to_print()
            if gap:
                gap_resets+=1;e.cancel_pending('Recording gap; rewarming indicators')
                if e.position:e.position['data_gap']=True
                reset_market(e,CandleMarket if kind=='bars' else Market)
            if kind=='bars':e.on_bar(row)
            else:e.on_print(row)
            price=row.close if kind=='bars' else row.price
            equity=e.balance+e.unrealized(price)-(e.position['remaining']*selected.commission_rt/2 if e.position else 0)
            observed_peak=max(observed_peak,equity);observed_dd=max(observed_dd,observed_peak-equity)
            minute=e.last_timestamp.replace(second=0,microsecond=0)
            if minute!=last_sample:
                curve.append({'timestamp':e.last_timestamp.isoformat(),'equity':round(equity,2)});last_sample=minute
            previous=ts;count+=1
        if not count:raise ValueError('Dataset is empty')
        if e.position:e.close_all(price,e.last_timestamp,'Backtest end')
        e.cancel_pending('Backtest complete')
        curve.append({'timestamp':e.last_timestamp.isoformat(),'equity':round(e.balance,2)})
        trades=j.trades();decisions=j.decisions()
        metrics=summarize(trades,curve,decisions,selected.starting_balance)
        metrics['max_sampled_equity_drawdown']=round(max(observed_dd,observed_peak-e.balance),2)
        step=max(1,len(curve)//1500)
        source_files=['backtest.py','scalps.py','engine.py','market.py','market_state.py','feeds.py','domain.py','sessions.py','diagnostics.py','readiness.py','coverage_calendar.py']
        source_hash=hashlib.sha256(b''.join((Path(__file__).parent/name).read_bytes() for name in source_files)).hexdigest()
        return {'model':model_key,'label':MODELS[model_key]+' / '+PROFILES[profile]['label'],
                'profile':profile,'profile_spec':PROFILES[profile],'engine_sha256':source_hash,
                'evaluation_mode':'independent_trials' if e.independent_trials else 'account_limits',
                'metrics':metrics,'trades':trades,
                'feature_readiness':e.market.feature_readiness(),
                'diagnostics':trade_diagnostics(trades,decisions,asdict(selected)),
                'decisions':decisions,'equity_curve':curve[::step]+[curve[-1]],'gap_resets':gap_resets,
                'settings':asdict(selected),'candidate_filter':bool(candidate),
                'candidate_sha256':hashlib.sha256(json.dumps(candidate,sort_keys=True).encode()).hexdigest() if candidate else None,
                'fill_policy':'next bar open; stop-first ambiguous bars; HLC3 bar VWAP; no delta' if kind=='bars' else 'recorded ticks; trade-through limits; next-print scalp entry',
                'drawdown_basis':'bar-close marks and final equity' if kind=='bars' else 'every received tick and final equity'}
    finally:j.db.close()
