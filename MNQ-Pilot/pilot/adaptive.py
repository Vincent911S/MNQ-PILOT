"""Bounded, forward-only strategy selection for local paper execution.

Parallel simulated accounts observe real prints, including setups the main
account skips. No broker endpoint or arbitrary code generation exists here.
"""
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from datetime import timedelta
import hashlib,json,queue,threading
from .domain import stamp,trading_day
from .engine import Engine
from .journal import Journal
from .market import Market
from .sessions import paper_config
from .scalps import NAMES,PROFILES

REGISTRY={f'{i}-{profile}': {'strategy':name,'profile':profile}
          for i,name in enumerate(NAMES) for profile in PROFILES
          if i!=2 or profile in ('baseline','quality')}


def metrics(rows):
    days=defaultdict(float);wins=loss=net=peak=dd=0
    for t in rows:
        value=t['net'];net+=value;peak=max(peak,net);dd=max(dd,peak-net)
        days[trading_day(stamp(t['closed']))]+=value
        wins+=max(0,value);loss-=min(0,value)
    stress=net-sum(2*t['quantity'] for t in rows)
    return {'trades':len(rows),'days':len(days),'net':round(net,2),
            'extra_cost_net':round(stress,2),'drawdown':round(dd,2),
            'profit_factor':wins/loss if loss else None,
            'win_rate':sum(t['net']>0 for t in rows)/len(rows) if rows else None,
            'net_without_best':net-max((t['net'] for t in rows),default=0)}


def qualifies(m,min_trades,min_days):
    return (m['trades']>=min_trades and m['days']>=min_days and m['net']>0
            and m['extra_cost_net']>0 and m['net_without_best']>0
            and (m['profit_factor'] is None or m['profit_factor']>=1.2)
            and m['drawdown']<=400)


class Selector:
    """One candidate frozen per forward trial; failed periods are never reused."""
    def __init__(self,path):
        self.path=Path(path)
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {
            'champion':None,'challenger':None,'cycle_start':None,'validation_start':None,
            'promoted_at':None,'history':[],'last_evaluation_day':None}

    def save(self):
        temp=self.path.with_suffix('.tmp');temp.write_text(json.dumps(self.state,indent=2));temp.replace(self.path)

    def evaluate(self,history,ts):
        ts=stamp(ts);day=trading_day(ts);s=self.state
        if s['last_evaluation_day']==day:return
        s['last_evaluation_day']=day
        cutoff=max(ts-timedelta(days=90),stamp(s['cycle_start']) if s['cycle_start'] else ts-timedelta(days=90))
        def clean(key,since):
            return [t for t in history.get(key,[]) if not t.get('data_gap') and
                    stamp(t['opened'])>since and trading_day(stamp(t['closed']))<day]
        champion=s['champion']
        if champion:
            recent=clean(champion,stamp(s['promoted_at']))[-20:];m=metrics(recent)
            if m['trades']>=20 and m['days']>=5 and m['extra_cost_net']<=0:
                s['history'].append({'at':ts.isoformat(),'action':'demoted','variant':champion,'metrics':m})
                s['champion']=None
        challenger=s['challenger']
        if challenger:
            since=stamp(s['validation_start']);m=metrics(clean(challenger,since))
            # Evaluate once on the first completed-day window reaching the gate.
            enough=m['trades']>=50 and m['days']>=10
            expired=(ts-since).days>=60
            if enough or expired:
                current=metrics(clean(s['champion'],since)) if s['champion'] else None
                better=(current is None or (m['net']>max(0,current['net']*1.1) and m['drawdown']<=current['drawdown']*1.25+50))
                passed=enough and qualifies(m,50,10) and better
                if passed:s['champion']=challenger;s['promoted_at']=ts.isoformat()
                s['history'].append({'at':ts.isoformat(),'action':'promoted' if passed else 'validation failed',
                                     'variant':challenger,'metrics':m,'incumbent_metrics':current})
                s.update(challenger=None,validation_start=None,cycle_start=ts.isoformat())
        else:
            ranked=[]
            for key in REGISTRY:
                if key==s['champion']:continue
                m=metrics(clean(key,cutoff))
                if qualifies(m,100,20):ranked.append((m['extra_cost_net']/m['days'],key,m))
            if ranked:
                _,key,m=max(ranked)
                s.update(challenger=key,validation_start=ts.isoformat())
                s['history'].append({'at':ts.isoformat(),'action':'validation started','variant':key,'metrics':m})
        self.save()


class AdaptiveLab:
    def __init__(self,root,cfg,session,contract,history=None):
        identity={'version':'adaptive-1-no-timer','config':asdict(cfg),'session':session,'contract':contract,'registry':REGISTRY,'profiles':PROFILES,
                  'warmup':'historical-candles' if history else 'live-only'}
        sources=['adaptive.py','engine.py','market.py','scalps.py','domain.py','sessions.py','backfill.py']
        identity['engine_sha256']=hashlib.sha256(b''.join((Path(__file__).parent/name).read_bytes() for name in sources)).hexdigest()
        digest=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:16]
        self.folder=Path(root)/'data'/'adaptive'/digest;self.folder.mkdir(parents=True,exist_ok=True)
        (self.folder/'definition.json').write_text(json.dumps(identity,indent=2))
        self.selector=Selector(self.folder/'selection.json');self.engines={};self.histories={}
        for key,spec in REGISTRY.items():
            config=paper_config(cfg,session,'scalp');config.scalp_profile=spec['profile']
            journal=Journal(self.folder/f'{key}.sqlite');engine=Engine(config,journal,'adaptive_shadow')
            if history:
                from .backfill import seed_market
                seed_market(engine.market,history)
            engine.allowed_strategies={spec['strategy']};engine.halt=None;engine.armed=True
            if engine.position:engine.position['data_gap']=True
            self.engines[key]=engine;self.histories[key]=journal.trades()
        self.queue=queue.Queue(maxsize=10000);self.stop_event=threading.Event();self.gap=threading.Event()
        self.view_lock=threading.Lock();self.view={'status':'Collecting real prints','variants':len(REGISTRY),'champion':None}
        self.previous=None;self.last_minute=None
        self.stale_seconds=cfg.stale_seconds
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()

    def submit(self,p):
        if self.stop_event.is_set():return
        try:self.queue.put_nowait(p)
        except queue.Full:
            self.gap.set()
            # Drop the stale backlog as one explicitly invalidated segment.
            while True:
                try:self.queue.get_nowait()
                except queue.Empty:break
            self.queue.put_nowait(p)

    def snapshot(self):
        with self.view_lock:return dict(self.view)

    def close(self):
        self.stop_event.set();self.thread.join(5)
        if self.thread.is_alive():raise ValueError('Research worker is still stopping; try again shortly')

    def run(self):
        try:
            while not self.stop_event.is_set():
                try:p=self.queue.get(timeout=.25)
                except queue.Empty:continue
                if self.previous and p.timestamp<self.previous:continue
                broken=self.gap.is_set() or bool(self.previous and (p.timestamp-self.previous).total_seconds()>self.stale_seconds)
                if broken:
                    self.gap.clear()
                    for e in self.engines.values():
                        e.cancel_pending('Research feed gap');e.market=Market(e.cfg)
                        if e.position:e.position['data_gap']=True
                for key,e in self.engines.items():
                    e.on_print(p)
                    if e.last_completed:
                        self.histories[key].append(e.last_completed);e.last_completed=None
                self.previous=p.timestamp
                minute=p.timestamp.replace(second=0,microsecond=0)
                if minute!=self.last_minute:
                    self.last_minute=minute;self.selector.evaluate(self.histories,p.timestamp)
                    board=[{'id':k,**REGISTRY[k],**metrics([t for t in rows if not t.get('data_gap')][-100:])}
                           for k,rows in self.histories.items()]
                    with self.view_lock:self.view={'status':'Testing on live prints','variants':len(REGISTRY),
                        **self.selector.state,'leaderboard':board,'last_print':p.timestamp.isoformat(),'queued_prints':self.queue.qsize()}
        except Exception:
            with self.view_lock:self.view={'status':'Research paused after a worker error; reconnect the feed','champion':None,'variants':len(REGISTRY)}
            self.stop_event.set()
        finally:
            for e in self.engines.values():e.save();e.journal.db.close()


def apply_selection(engine,selection):
    """Change only future local-paper entries, never an open position or risk cap."""
    if engine.source!='shadow' or engine.position or engine.pending:return
    if getattr(engine.cfg,'paper_strategy',None)!='scalp':return
    champion=selection.get('champion')
    key=champion if champion in REGISTRY else None
    if getattr(engine,'adaptive_key',None)==key:return
    engine.adaptive_key=key
    engine.cfg.scalp_profile=REGISTRY[key]['profile'] if key else 'baseline'
    engine.allowed_strategies={REGISTRY[key]['strategy']} if key else None
    engine.event('adaptive',f'Paper strategy selected: {key}' if key else 'Paper selection returned to discovery baseline')
