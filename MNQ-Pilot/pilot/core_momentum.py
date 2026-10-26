"""Frozen Core engineering baseline; no broker, model or discovery dependency."""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import math

from .combined_policy import number, risk_limits
from .practice_policy import VERSION as RISK_VERSION
from .domain import trading_day
from .learned_data import utc as parse_utc


def utc(value):
    return parse_utc(value.isoformat() if isinstance(value, datetime) else value)

METHOD = 'core-momentum-v1'
VARIANT = 'core_momentum'


@dataclass(frozen=True)
class MomentumPolicy:
    lookback: int = 3
    minimum_bars: int = 16
    minimum_move_atr: float = .25
    stop_atr: float = 1.5
    reward_risk: float = 2.5

    def __post_init__(self):
        if tuple(asdict(self).values()) != (3, 16, .25, 1.5, 2.5):
            raise ValueError('Core baseline is frozen; changes require a new version')


def decide(market, source, now, *, first_trade_at, policy=MomentumPolicy()):
    """Use completed observed bars and the shared Market ATR, never current OHLC."""
    result={'method':METHOD, 'variant':VARIANT, 'status':'rejected', 'reason':None,
            'decision_at':now.isoformat(), 'orders_enabled':False, 'source':dict(source),
            'risk_version':RISK_VERSION, 'side':None}
    def reject(reason): return {**result,'reason':reason}
    try:
        now=utc(now)
        bars=list(market.bars)[-policy.minimum_bars:]
        if len(bars)<policy.minimum_bars:return reject('INSUFFICIENT_COMPLETED_BARS')
        times=[utc(b.timestamp) for b in bars]
        first=utc(first_trade_at)
        complete_from=first.replace(second=0,microsecond=0)
        if first!=complete_from:complete_from+=timedelta(minutes=1)
        if (times[0]<complete_from or any(t.second or t.microsecond for t in times)
                or any(b-a!=timedelta(minutes=1) for a,b in zip(times,times[1:]))):
            return reject('INCOMPLETE_MINUTE_COVERAGE')
        if any(trading_day(t)!=trading_day(now) for t in times):return reject('SESSION_CHANGED')
        completed=times[-1]+timedelta(minutes=1)
        if not timedelta(0)<=now-completed<=timedelta(seconds=2):return reject('BAR_STALE_OR_FUTURE')
        for b in bars:
            if (not all(number(v) and v>0 and abs(v*4-round(v*4))<1e-6 for v in (b.open,b.high,b.low,b.close))
                    or b.low>min(b.open,b.close) or b.high<max(b.open,b.close)
                    or type(b.volume) is not int or b.volume<=0):
                return reject('INVALID_BAR')
        last=market.last
        if last is None or not timedelta(0)<=now-utc(last.timestamp)<=timedelta(seconds=2):
            return reject('TRADE_STALE_OR_FUTURE')
        reference=last.price
        atr=market.atr
        if not number(atr) or atr<=0:return reject('ATR_UNAVAILABLE')
        move=bars[-1].close-bars[-1-policy.lookback].close
        result.update(momentum_points=move,momentum_atr=move/atr,atr_points=atr,
                      feature_closed_at=completed.isoformat(),reference_price=reference)
        if abs(move)<max(.25,policy.minimum_move_atr*atr):return reject('MOMENTUM_BELOW_THRESHOLD')
        ticks=math.ceil(atr*policy.stop_atr/.25)
        if not 1<=ticks<=1000:return reject('STOP_GEOMETRY_OUT_OF_BOUNDS')
        return {**result,'status':'candidate','reason':'CORE_SHADOW_ONLY',
                'side':1 if move>0 else -1,'stop_ticks':ticks,
                'target_ticks':math.floor(ticks*policy.reward_risk),
                'expires_at':(now+timedelta(seconds=risk_limits()['entry_seconds'])).isoformat()}
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return reject('MALFORMED_EVIDENCE')
