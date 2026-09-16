"""Typed diagnostic readiness. No feature arithmetic or trading gates live here."""
from dataclasses import dataclass, asdict, replace
from datetime import date, datetime, time, timedelta
from enum import Enum
from .domain import stamp, trading_day, NY
from .coverage_calendar import default_calendar


class Status(str,Enum):
    READY='ready'
    WARMING='warming_up'
    STALE='stale'
    UNAVAILABLE='unavailable'
    INVALID='invalid'


@dataclass(frozen=True)
class FeatureReadiness:
    status: Status
    reasons: tuple[str,...]
    required_minutes: int = 0
    observed_minutes: int = 0
    missing_minutes: int = 0
    basis: str = 'unavailable'
    window_start: str | None = None
    window_end: str | None = None


class CoverageLedger:
    """Minute presence is evidence, not proof of complete exchange tick delivery."""
    def __init__(self):
        self.minutes=set();self.candles=set();self.first_trade=None;self.last_trade=None
        self._pruned_day=None

    def bar(self, timestamp, candle=True):
        minute=int(stamp(timestamp).timestamp()//60)
        self.minutes.add(minute)
        if candle:self.candles.add(minute)
        self.prune(minute,trading_day(stamp(timestamp)))

    def prune(self,minute,day):
        if day!=self._pruned_day:
            cutoff=minute-35*24*60
            self.minutes={m for m in self.minutes if m>=cutoff}
            self.candles.intersection_update(self.minutes);self._pruned_day=day

    def trade(self,p):
        minute=int(p.timestamp.timestamp()//60)
        if self.first_trade is None:self.first_trade=p.timestamp
        if self.last_trade is not None:
            previous=int(self.last_trade.timestamp()//60)
            if minute>previous and self.first_trade.timestamp()<=previous*60:
                self.minutes.add(previous)
        self.last_trade=p.timestamp
        self.prune(minute,trading_day(p.timestamp))


def feature_readiness(m, as_of=None, calendar=None, paused=False, stale_seconds=10):
    calendar=calendar or default_calendar()
    now=stamp(as_of) if as_of is not None else (m.last.timestamp if m.last else None)
    empty=FeatureReadiness(Status.UNAVAILABLE,('NO_OBSERVATIONS',))
    names=['session_vwap','vwap_slope','current_profile','previous_day_poc','previous_day_vah','previous_day_val',
           'previous_week_poc','previous_week_vah','previous_week_val','week_to_date_profile',
           'atr','ema5','ema9','range6','bar_delta','overnight_high','overnight_low','order_book']
    features=dict.fromkeys(names,empty)
    meta={'schema_version':1,'calendar_version':calendar.version,'calendar_sha256':calendar.digest,
          'as_of':now.isoformat() if now else None,'controls_trading':False}
    def finish():return {**meta,'features':{key:asdict(value) for key,value in features.items()}}
    if now is None or m.last is None:return finish()
    day=date.fromisoformat(trading_day(now));end=now.replace(second=0,microsecond=0)
    ledger=m.coverage

    def coverage(start,stop,available=True):
        if stop<=start:return FeatureReadiness(Status.WARMING,('WINDOW_NOT_STARTED',))
        if stop-start>timedelta(days=35):return FeatureReadiness(Status.INVALID,('COVERAGE_RETENTION_EXCEEDED',))
        required,unknown=calendar.expected(start,stop)
        present=required & ledger.minutes;missing=required-present
        basis='candle_approximation' if required & ledger.candles else 'observed_trades'
        kwargs=dict(required_minutes=len(required),observed_minutes=len(present),missing_minutes=len(missing),
                    basis=basis,window_start=start.isoformat(),window_end=stop.isoformat())
        if unknown:return FeatureReadiness(Status.UNAVAILABLE,unknown,**kwargs)
        left_minute,right_minute=start.timestamp()/60,stop.timestamp()/60
        outside={minute for minute in ledger.minutes if left_minute<=minute<right_minute}-required
        if outside:return FeatureReadiness(Status.INVALID,('OBSERVATION_OUTSIDE_SCHEDULE',),**kwargs)
        if not required:return FeatureReadiness(Status.UNAVAILABLE,('NO_SCHEDULED_MINUTES',),**kwargs)
        if missing:
            internal=bool(present) and any(min(present)<x<max(present) for x in missing)
            return FeatureReadiness(Status.INVALID if internal else Status.WARMING,
                                    ('MISSING_MARKET_INTERVAL' if internal else 'INSUFFICIENT_COVERAGE',),**kwargs)
        if not available:return FeatureReadiness(Status.UNAVAILABLE,('FEATURE_VALUE_UNAVAILABLE',),**kwargs)
        return FeatureReadiness(Status.READY,(),**kwargs)

    start=stamp(datetime.combine(day-timedelta(days=1),time(18),NY))
    anchor=m.cfg.vwap_anchor(now)
    features['session_vwap']=coverage(anchor,end,m.vwap is not None)
    if m.anchor is not None and m.anchor!=anchor and features['session_vwap'].status==Status.READY:
        features['session_vwap']=replace(features['session_vwap'],status=Status.INVALID,reasons=('VWAP_ANCHOR_MISMATCH',))
    features['vwap_slope']=features['session_vwap']
    if features['vwap_slope'].status==Status.READY and len(m.vwaps)<3:
        features['vwap_slope']=replace(features['vwap_slope'],status=Status.WARMING,reasons=('VWAP_SAMPLES_PENDING',))
    features['current_profile']=coverage(start,end,bool(m.profile))
    if features['current_profile'].status==Status.READY and m.day!=day.isoformat():
        features['current_profile']=replace(features['current_profile'],status=Status.INVALID,reasons=('PROFILE_SESSION_MISMATCH',))
    previous=calendar.previous_session(day)
    if not previous.verified:
        prior=FeatureReadiness(Status.UNAVAILABLE,(previous.reason,))
    else:
        previous_end=stamp(datetime.combine(date.fromisoformat(previous.day),time(18),NY))
        prior=coverage(previous.intervals[0][0],previous_end,bool(m.historical_levels.get('previous_day',{}).get('levels')))
        selected=m.historical_levels.get('previous_day',{}).get('days_available',[])
        if selected and selected!=[previous.day]:prior=replace(prior,status=Status.INVALID,reasons=('PROFILE_SESSION_MISMATCH',))
    for suffix in ('poc','vah','val'):features['previous_day_'+suffix]=prior
    monday=day-timedelta(days=day.weekday())
    week_start=stamp(datetime.combine(monday-timedelta(days=8),time(18),NY))
    week_end=stamp(datetime.combine(monday-timedelta(days=1),time(18),NY))
    weekly=coverage(week_start,week_end,bool(m.historical_levels.get('previous_week',{}).get('levels')))
    selected=m.historical_levels.get('previous_week',{}).get('days_available',[])
    if any(not (monday-timedelta(days=7)).isoformat()<=d<monday.isoformat() for d in selected):
        weekly=replace(weekly,status=Status.INVALID,reasons=('PROFILE_WEEK_MISMATCH',))
    for suffix in ('poc','vah','val'):features['previous_week_'+suffix]=weekly
    wtd_start=stamp(datetime.combine(monday-timedelta(days=1),time(18),NY))
    features['week_to_date_profile']=coverage(wtd_start,end,bool(m.historical_levels.get('week_to_date',{}).get('levels')))

    bars=list(m.bars)
    for name,count in (('atr',15),('ema5',5),('ema9',9),('range6',6),('bar_delta',1)):
        if len(bars)<count:
            features[name]=FeatureReadiness(Status.WARMING,('INSUFFICIENT_CLOSED_BARS',),count,len(bars))
            continue
        selected=bars[-count:];left=stamp(selected[0].timestamp)
        if left>=end or end-left>timedelta(days=35):
            features[name]=FeatureReadiness(Status.INVALID,('INVALID_BAR_WINDOW',));continue
        result=coverage(left,end)
        actual={int(stamp(b.timestamp).timestamp()//60) for b in selected}
        expected,unknown=calendar.expected(left,end)
        if not unknown and (actual!=expected or len(actual)!=count):
            result=replace(result,status=Status.INVALID,reasons=('BAR_WINDOW_GAP_OR_UNSCHEDULED_BAR',))
        if name.startswith('ema'):
            # Existing EMA recomputes over all retained closes: validate that entire input span.
            result=coverage(stamp(bars[0].timestamp),end)
            if end-stamp(bars[0].timestamp)>timedelta(days=35):
                features[name]=result;continue
            all_actual={int(stamp(b.timestamp).timestamp()//60) for b in bars}
            all_expected,unknown=calendar.expected(stamp(bars[0].timestamp),end)
            if not unknown and all_actual!=all_expected:
                result=replace(result,status=Status.INVALID,reasons=('EMA_INPUT_WINDOW_GAP',))
        if name=='bar_delta' and (selected[-1].volume<=0 or selected[-1].classified!=selected[-1].volume):
            result=replace(result,status=Status.UNAVAILABLE,reasons=('CLASSIFIED_TRADE_DATA_INCOMPLETE',))
        features[name]=result
    for name in ('overnight_high','overnight_low','order_book'):
        features[name]=FeatureReadiness(Status.UNAVAILABLE,('FEATURE_NOT_IMPLEMENTED',))

    future=m.last is not None and m.last.timestamp>now
    stale=paused or (m.last is not None and (now-m.last.timestamp).total_seconds()>stale_seconds)
    for name,result in features.items():
        if 'FEATURE_NOT_IMPLEMENTED' in result.reasons:continue
        if future:features[name]=replace(result,status=Status.INVALID,reasons=('FUTURE_OBSERVATION',))
        elif stale and name not in ('previous_day_poc','previous_day_vah','previous_day_val','previous_week_poc','previous_week_vah','previous_week_val'):
            features[name]=replace(result,status=Status.STALE,reasons=('DATA_PAUSED' if paused else 'DATA_STALE',))
    return finish()
