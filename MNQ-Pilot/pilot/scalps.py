"""Unvalidated research hypotheses, evaluated on completed one-minute bars only.

Price/volume models; classified trade delta is an optional veto, never invented OFI.
All thresholds are predeclared research defaults, not fitted or proven MNQ edges.
"""
import math
from dataclasses import asdict
from .domain import Signal, POINT, TICK, tick_round

VERSION = 'scalp-2-no-timer'
NAMES = ['EMA pullback scalp', 'Range breakout scalp', 'VWAP reclaim scalp']
PROFILES = {
    'baseline': {'label': 'Original entries · 1.8R target', 'quality': False, 'hold_seconds': 0, 'rr': 1.8},
    'quality': {'label': 'Quality entries · 1.8R target', 'quality': True, 'hold_seconds': 0, 'rr': 1.8},
    'base_13': {'label': 'Original entries · 1.3R target', 'quality': False, 'hold_seconds': 0, 'rr': 1.3},
    'base_24': {'label': 'Original entries · 2.4R target', 'quality': False, 'hold_seconds': 0, 'rr': 2.4},
    'quality_13': {'label': 'Quality entries · 1.3R target', 'quality': True, 'hold_seconds': 0, 'rr': 1.3},
    'quality_24': {'label': 'Quality entries · 2.4R target', 'quality': True, 'hold_seconds': 0, 'rr': 2.4},
}

def quality_rejection(name, side, context):
    """Predeclared research filters; never treated as a learned probability."""
    if context['close_location'] < .7:
        return 'Close outside the directional top 30% of the bar'
    if context['stop_atr'] > 1.5:
        return 'Structural stop exceeds 1.5 ATR'
    if name in NAMES[:2]:
        if context['directional_vwap_distance_atr'] <= 0 or context['directional_vwap_slope'] < 0:
            return 'Trend entry opposes VWAP position or direction'
        if context['trend_efficiency'] < .3:
            return 'Low ten-bar directional efficiency'
        if context['ema_separation_atr'] < .15 or context['fast_slope_atr'] < .15:
            return 'Weak EMA trend separation or slope'
        if context['directional_vwap_distance_atr'] > 2.5:
            return 'Trend entry more than 2.5 ATR from VWAP'
        if context['volume_ratio'] < (1.5 if name == NAMES[1] else .8):
            return 'Insufficient relative volume for quality profile'
    elif context['trend_efficiency'] > .35:
        return 'Reclaim fade in a directional market'
    return None

def ema(values, period):
    out=[]; value=values[0]; alpha=2/(period+1)
    for x in values:
        value += alpha*(x-value); out.append(value)
    return out

def scalp_signals(m,cfg):
    profile_key=getattr(cfg,'scalp_profile','baseline')
    profile=PROFILES[profile_key]
    bars=list(m.bars)
    if len(bars)<10 or len(m.vwaps)<3:return []
    # EMA(5)/EMA(9) are short research filters. No forming-bar OHLC is accessed.
    closes=[b.close for b in bars]; fast=ema(closes,5); slow=ema(closes,9)
    b=bars[-1]; prior=bars[-7:-1]; atr=m.atr
    if atr<2:return []  # costs dominate tiny ranges
    vwap=m.vwaps[-1]; slope=(vwap-m.vwaps[-3])/atr
    span=max(TICK,b.high-b.low); body=(b.close-b.open)/span
    delta=b.delta/max(b.volume,1); coverage=b.classified/max(b.volume,1)
    volume_ratio=b.volume/max(1,sum(x.volume for x in prior)/len(prior))
    high=max(x.high for x in prior); low=min(x.low for x in prior)
    recent=closes[-11:]
    travel=sum(abs(y-x) for x,y in zip(recent,recent[1:]))
    efficiency=abs(recent[-1]-recent[0])/travel if travel else 0
    proposals=[]
    for side in (1,-1):
        directional_body=body*side
        # Trend pullback: established EMA alignment, touch of the prior fast EMA,
        # then a close back on its trend side. Avoid extended/chasing entries.
        aligned=(fast[-2]-slow[-2])*side>.08*atr and (fast[-2]-fast[-4])*side>.08*atr
        touched=b.low<=fast[-2]+.15*atr if side==1 else b.high>=fast[-2]-.15*atr
        if (aligned and touched and (b.close-fast[-1])*side>0 and
            directional_body>=.25 and abs(b.close-fast[-1])<=atr and volume_ratio>=.6):
            proposals.append((NAMES[0],side,.70,'EMA trend; pullback touched fast average and closed back with trend',None))
        # Six-bar range breakout; require body and relative volume. Reject an
        # overextended close or a wide range instead of chasing the impulse.
        boundary=high if side==1 else low
        if (high-low<=3.5*atr and TICK<=(b.close-boundary)*side<=.75*atr and
            directional_body>=.45 and volume_ratio>=1.15 and (fast[-1]-slow[-1])*side>0):
            proposals.append((NAMES[1],side,.74,'Six-bar range broken with strong close and increased trade volume',None))
        # Mean reversion: flat VWAP, prior close displaced, wick outside the
        # recent range, then reclaim. Target the observed VWAP, never extrapolate it.
        displaced=(vwap-bars[-2].close)*side>=.7*atr
        sweep=b.low<low and b.close>low+TICK if side==1 else b.high>high and b.close<high-TICK
        if abs(slope)<=.08 and displaced and sweep and directional_body>=.25:
            proposals.append((NAMES[2],side,.72,'Flat VWAP; range sweep failed and price reclaimed the boundary',tick_round(vwap,-side)))
    signals=[]
    for name,side,score,reason,target in proposals:
        if coverage>=.9 and delta*side<-.35:continue
        if score<cfg.min_setup_score:continue
        entry=tick_round(b.close)
        extreme=min(x.low for x in bars[-2:]) if side==1 else max(x.high for x in bars[-2:])
        stop=tick_round(extreme-side*.5,-side); distance=(entry-stop)*side
        if not 2<=distance<=2.5*atr:continue
        if target is None:target=tick_round(entry+side*profile['rr']*distance,-side)
        context={'profile':profile_key,'volume_ratio':volume_ratio,'trend_efficiency':efficiency,
                 'ema_separation_atr':(fast[-2]-slow[-2])*side/atr,
                 'fast_slope_atr':(fast[-2]-fast[-4])*side/atr,
                 'directional_vwap_distance_atr':(entry-vwap)*side/atr,
                 'directional_vwap_slope':slope*side,
                 'close_location':(b.close-b.low)/span if side==1 else (b.high-b.close)/span,
                 'stop_atr':distance/atr,'target_atr':(target-entry)*side/atr,
                 'planned_gross_rr':(target-entry)*side/distance,
                 'score_is_probability':False}
        if profile['quality']:
            context['quality_rejection']=quality_rejection(name,side,context)
        features=[side*slope,side*delta,side*body,abs(entry-vwap)/atr,coverage,math.log1p(b.volume),atr]
        signals.append(Signal(name,side,entry,stop,score,features,[],reason,m.last.timestamp.isoformat(),
                              kind='scalp',target=target,max_hold_seconds=profile['hold_seconds'],setup_context=context))
    return signals

def plan_scalp(signal,cfg,balance,loss_floor,day_net):
    budget=min(50,cfg.base_trade_risk,cfg.max_trade_risk,balance-loss_floor-cfg.drawdown_reserve,
               cfg.bot_daily_loss+day_net,cfg.platform_daily_loss+day_net-cfg.drawdown_reserve)
    distance=(signal.entry-signal.stop)*signal.side
    reward=((signal.target or signal.entry)-signal.entry)*signal.side
    if not math.isfinite(distance) or distance<TICK:return None,'Scalp stop invalidated'
    # Budget both-side slippage even for a limit target. Actual fees and adverse
    # entry/stop slippage are also charged to simulated fills.
    cost=cfg.commission_rt+2*cfg.slippage_ticks*TICK*POINT
    if reward*POINT-cost < distance*POINT+cost:
        return None,'Scalp target offers less than 1:1 net reward/risk after estimated costs'
    quantity=min(cfg.max_contracts,math.floor(max(0,budget)/(distance*POINT+cost)))
    if quantity<1:return None,'Scalp risk budget cannot support one contract at the structural stop'
    return {'side':signal.side,'entry':signal.entry,'stop':signal.stop,'quantity':quantity,
            'risk':round(quantity*(distance*POINT+cost),2),'risk_budget':budget,
            'targets':[{'price':signal.target,'quantity':quantity,'filled':0,'label':'Scalp TP'}],
            'strategy':signal.strategy,'score':signal.score,'features':signal.features,'reason':signal.reason,
            'created':signal.timestamp,'tp1_gross':round(quantity*reward*POINT,2),
            'kind':'scalp','entry_type':'next_print','max_hold_seconds':signal.max_hold_seconds,
            'model_version':VERSION if signal.setup_context.get('profile','baseline')=='baseline' else VERSION+'-'+signal.setup_context['profile'],
            'setup_context':signal.setup_context,'signal':asdict(signal)},'Accepted: next-print scalp entry'
