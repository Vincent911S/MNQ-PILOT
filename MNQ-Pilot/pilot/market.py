from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from datetime import time
import math
from .domain import Print, Signal, NY, trading_day, tick_round, Config
from .readiness import CoverageLedger,feature_readiness

@dataclass
class Bar:
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int = 0
    delta: int = 0
    classified: int = 0

class Market:
    def __init__(self, cfg=None):
        self.cfg = cfg or Config()
        self.vwap_first = None
        self.anchor = None
        self.bars = deque(maxlen=600)
        self.current = None
        self.profile = defaultdict(int)
        self.footprint = defaultdict(lambda:[0,0,0])
        self.prior_levels = []
        self.day = None
        self.rth_day = None
        self.pv = self.volume = 0
        self.vwaps = deque(maxlen=30)
        self.last = None
        self.day_profiles={};self.profile_bin_size=.25;self.history_seeded=False
        self.history_start=self.history_end=None;self.historical_levels={}
        self.vwap_basis='Received live trades only'
        self.coverage=CoverageLedger()

    def refresh_historical_levels(self):
        from .backfill import historical_levels
        from datetime import date,timedelta
        if self.day:
            oldest=(date.fromisoformat(self.day)-timedelta(days=21)).isoformat()
            self.day_profiles={d:p for d,p in self.day_profiles.items() if d>=oldest}
        self.historical_levels=historical_levels(self)
        if self.history_seeded:
            self.prior_levels=sorted({v for key in ('previous_day','previous_week')
                                      for v in (self.historical_levels.get(key,{}).get('levels') or {}).values()})

    @property
    def vwap(self): return self.pv/self.volume if self.volume else None

    def value_area(self):
        if not self.profile: return None
        levels = sorted(self.profile)
        poc = max(levels,key=lambda p:self.profile[p])
        lo=hi=levels.index(poc); total=self.profile[poc]; goal=sum(self.profile.values())*.70
        while total < goal and (lo>0 or hi<len(levels)-1):
            left=self.profile[levels[lo-1]] if lo>0 else -1
            right=self.profile[levels[hi+1]] if hi<len(levels)-1 else -1
            if left>=right: lo-=1;total+=left
            else: hi+=1;total+=right
        return {'poc':poc,'val':levels[lo],'vah':levels[hi]}

    def levels(self):
        candidates=list(self.prior_levels)
        area=self.value_area()
        if area: candidates.extend(area.values())
        # Confirmed pivots only: each has a fully closed bar to its right.
        b=list(self.bars)
        for i in range(1,len(b)-1):
            if b[i].high>b[i-1].high and b[i].high>b[i+1].high: candidates.append(b[i].high)
            if b[i].low<b[i-1].low and b[i].low<b[i+1].low: candidates.append(b[i].low)
        if b: candidates.extend([max(x.high for x in b),min(x.low for x in b)])
        return sorted(set(candidates))

    def update(self, p:Print):
        if self.last and p.timestamp < self.last.timestamp: raise ValueError('Out-of-order market data')
        day=trading_day(p.timestamp)
        if day!=self.day:
            self.prior_levels=self.levels()[-100:]
            self.day=day;self.profile=self.day_profiles.setdefault(day,defaultdict(int));self.bars.clear();self.current=None
            self.refresh_historical_levels()
        anchor=self.cfg.vwap_anchor(p.timestamp)
        if anchor != self.anchor:
            self.anchor=anchor;self.pv=0;self.volume=0;self.vwaps.clear();self.vwap_first=None
            self.vwap_basis='Received live trades only'
        bucket=p.timestamp.replace(second=0,microsecond=0).isoformat()
        closed=None
        if self.current and self.current.timestamp!=bucket:
            closed=self.current;self.bars.append(closed)
            if self.vwap is not None:self.vwaps.append(self.vwap)
            self.current=None;self.footprint.clear()
        if self.current is None:self.current=Bar(bucket,p.price,p.price,p.price,p.price)
        b=self.current;b.high=max(b.high,p.price);b.low=min(b.low,p.price);b.close=p.price
        b.volume+=p.volume;b.delta+=p.side*p.volume;b.classified+=p.volume*(p.side!=0)
        self.profile[math.floor(p.price/self.profile_bin_size)*self.profile_bin_size]+=p.volume
        self.footprint[p.price][0 if p.side==1 else 1 if p.side==-1 else 2]+=p.volume
        if p.timestamp >= anchor:
            if self.vwap_first is None:self.vwap_first=p.timestamp
            self.pv+=p.price*p.volume;self.volume+=p.volume
        self.last=p
        self.coverage.trade(p)
        if closed:self.refresh_historical_levels()
        return closed

    @property
    def atr(self):
        b=list(self.bars)[-15:]
        if not b:return 5.0
        return max(.5,sum(max(x.high-x.low,abs(x.high-b[i-1].close),abs(x.low-b[i-1].close)) if i else x.high-x.low for i,x in enumerate(b))/len(b))

    def signal(self, cfg):
        b=list(self.bars)
        if len(b)<10 or len(self.vwaps)<3:return None
        last,prev=b[-1],b[-2]
        # The decision uses the VWAP sampled BEFORE the first print of the new bar.
        vwap=self.vwaps[-1];slope=(vwap-self.vwaps[-3])/self.atr
        delta=last.delta/max(last.volume,1)
        coverage=last.classified/max(last.volume,1)
        body=(last.close-last.open)/max(last.high-last.low,.25)
        levels=self.levels();side=0;name='';reason=''
        if slope>.03 and last.low<=vwap+self.atr*.35 and last.close>vwap and body>.15:
            side=1;name='VWAP continuation';reason='Rising VWAP; pullback rejected; positive close'
        elif slope<-.03 and last.high>=vwap-self.atr*.35 and last.close<vwap and body<-.15:
            side=-1;name='VWAP continuation';reason='Falling VWAP; pullback rejected; negative close'
        else:
            # Break and retest of a known prior-session level, confirmed on completed bars.
            for level in self.prior_levels:
                if prev.close>level and last.low<=level+.25 and last.close>level+self.atr*.15 and body>.3:
                    side=1;name='Profile continuation';reason='Prior-session level held after an upside break';break
                if prev.close<level and last.high>=level-.25 and last.close<level-self.atr*.15 and body<-.3:
                    side=-1;name='Profile continuation';reason='Prior-session level held after a downside break';break
        if not side and coverage>=.9:
            near=[x for x in self.prior_levels if abs(x-last.close)<self.atr]
            if near and delta<-.25 and body>.4:side=1;name='Footprint rejection';reason='Selling imbalance failed to push the close lower at prior structure'
            elif near and delta>.25 and body<-.4:side=-1;name='Footprint rejection';reason='Buying imbalance failed to push the close higher at prior structure'
        if not side:return None
        if coverage>=.9 and side*delta<-.15 and name!='Footprint rejection':return None
        score=min(.95,.60+min(.15,abs(body)*.15)+min(.10,abs(slope)*.1)+max(0,side*delta)*.1)
        if score<cfg.min_setup_score:return None
        entry=tick_round(last.close)
        stop=tick_round(min(x.low for x in b[-3:])-.5,-1) if side==1 else tick_round(max(x.high for x in b[-3:])+.5,1)
        features=[side*slope,side*delta,side*body,abs(entry-vwap)/self.atr,coverage,math.log1p(last.volume),self.atr]
        return Signal(name,side,entry,stop,score,features,levels,reason,self.last.timestamp.isoformat())

    def signals(self,cfg):
        mode=getattr(cfg,'paper_strategy','continuation')
        result=[]
        if mode in ('scalp','mixed'):
            from .scalps import scalp_signals
            result.extend(scalp_signals(self,cfg))
        if mode in ('continuation','mixed'):
            signal=self.signal(cfg)
            if signal:result.append(signal)
        return sorted(result,key=lambda s:s.score,reverse=True)

    def feature_readiness(self,as_of=None,calendar=None,paused=False):
        return feature_readiness(self,as_of,calendar,paused,self.cfg.stale_seconds)

    def snapshot(self):
        return {'price':self.last.price if self.last else None,'timestamp':self.last.timestamp.isoformat() if self.last else None,
                'historical_levels':self.historical_levels,'vwap_basis':self.vwap_basis,'history_seeded':self.history_seeded,
                'vwap':self.vwap,'vwap_since':self.vwap_first.isoformat() if self.vwap_first else None,
                'vwap_anchor':self.anchor.isoformat() if self.anchor else None,
                'warmup_bars':len(self.bars),'warmup_required':10,
                'ready':len(self.bars)>=10 and len(self.vwaps)>=3,'atr':self.atr,'value_area':self.value_area(),
                'bars':[asdict(b) for b in list(self.bars)[-100:]]+([asdict(self.current)] if self.current else []),
                'profile':[{'price':k,'volume':v} for k,v in sorted(self.profile.items())],
                'footprint':[{'price':k,'buy':v[0],'sell':v[1],'unknown':v[2]} for k,v in sorted(self.footprint.items(),reverse=True)[:20]]}
