"""Candle-based startup context. Never reconstructs classified ticks or footprints."""
from collections import defaultdict
from datetime import timedelta,datetime
import math
from .domain import stamp,trading_day,Print


def area(profile):
    if not profile:return None
    levels=sorted(profile);poc=max(levels,key=lambda p:profile[p]);lo=hi=levels.index(poc)
    total=profile[poc];goal=sum(profile.values())*.7
    while total<goal and (lo>0 or hi<len(levels)-1):
        left=profile[levels[lo-1]] if lo else -1
        right=profile[levels[hi+1]] if hi<len(levels)-1 else -1
        if left>=right:lo-=1;total+=left
        else:hi+=1;total+=right
    return {'poc':poc,'val':levels[lo],'vah':levels[hi]}


def prepare_history(rows,seam):
    seam=stamp(seam);rows=list(rows)
    if not rows or stamp(rows[-1].timestamp)+timedelta(minutes=1)!=seam:
        raise ValueError('Latest complete historical minute is unavailable; use live warmup or reconnect')
    if any(stamp(b.timestamp)>=seam for b in rows):raise ValueError('History overlaps the live interval')
    if any(stamp(a.timestamp)>=stamp(b.timestamp) for a,b in zip(rows,rows[1:])):
        raise ValueError('History must contain unique ascending minutes')
    profiles=defaultdict(lambda:defaultdict(float))
    for b in rows:
        if not b.volume:continue
        # Explicit one-point price bins; uniform distribution is an approximation.
        low,high=math.floor(b.low),math.floor(b.high)
        share=b.volume/(high-low+1)
        if high-low>10000:raise ValueError('Historical bar range is implausibly wide')
        for price in range(low,high+1):profiles[trading_day(stamp(b.timestamp))][float(price)]+=share
    return {'rows':rows,'profiles':dict(profiles),'seam':seam}


def seed_market(m,context):
    rows=context['rows'];seam=context['seam']
    for b in rows:m.coverage.bar(b.timestamp)
    m.coverage.first_trade=seam
    m.day=trading_day(seam);m.anchor=m.cfg.vwap_anchor(seam)
    m.day_profiles={d:defaultdict(float,p) for d,p in context['profiles'].items()}
    m.profile=m.day_profiles.setdefault(m.day,defaultdict(float));m.profile_bin_size=1
    m.history_seeded=True;m.history_start=rows[0].timestamp;m.history_end=seam.isoformat()
    # Only the contiguous tail warms EMA/ATR, not prices across an unknown gap.
    tail=[];expected=seam
    for b in reversed(rows):
        if stamp(b.timestamp)+timedelta(minutes=1)!=expected:break
        tail.append(b);expected=stamp(b.timestamp)
        if len(tail)==600:break
    m.bars.extend(reversed(tail));m.vwaps.clear();m.pv=m.volume=0
    for b in rows:
        if stamp(b.timestamp)<m.anchor:continue
        if m.vwap_first is None:m.vwap_first=stamp(b.timestamp)
        m.pv+=(b.high+b.low+b.close)/3*b.volume;m.volume+=b.volume
        if m.vwap is not None:m.vwaps.append(m.vwap)
    m.vwap_basis='Historical candle HLC3 × volume plus subsequent live trades; approximate'
    m.last=Print(seam,rows[-1].close,1)
    m.refresh_historical_levels()


def historical_levels(m):
    if not m.day or not m.day_profiles:return {}
    day=datetime.fromisoformat(m.day).date();monday=day-timedelta(days=day.weekday())
    previous=[d for d in m.day_profiles if d<m.day]
    def group(start,end):
        selected=[d for d in m.day_profiles if start<=d<end];hist=defaultdict(float)
        for d in selected:
            for price,volume in m.day_profiles[d].items():hist[price]+=volume
        return {'levels':area(hist),'days_available':sorted(selected)}
    return {
        'previous_day':group(max(previous),m.day) if previous else {'levels':None,'days_available':[]},
        'previous_week':group((monday-timedelta(days=7)).isoformat(),monday.isoformat()),
        'week_to_date':group(monday.isoformat(),(day+timedelta(days=1)).isoformat()),
        'basis':('Approximate profile: historical bar volume spread uniformly across 1-point bins; subsequent live trades use the same bins. Available data only; coverage may be incomplete.' if m.history_seeded else 'Observed live trade volume only; history has not been loaded.'),
        'history_start':m.history_start,'history_through':m.history_end,
    }
