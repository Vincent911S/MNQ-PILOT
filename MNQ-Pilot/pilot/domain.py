from __future__ import annotations
from dataclasses import dataclass, asdict, field
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import json, math

NY = ZoneInfo('America/New_York')
CT = ZoneInfo('America/Chicago')
POINT = 2.0
TICK = .25

def stamp(value):
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Timestamps must include a UTC offset')
    return dt.astimezone(timezone.utc)

def tick_round(price, direction=0):
    f = math.ceil if direction > 0 else math.floor if direction < 0 else round
    return f(price / TICK) * TICK

def trading_day(dt):
    local = stamp(dt).astimezone(CT)
    return (local.date() + timedelta(days=local.hour >= 17)).isoformat()

@dataclass
class Config:
    max_trade_risk: float = 200
    base_trade_risk: float = 100
    bot_daily_loss: float = 400
    platform_daily_loss: float = 1000
    starting_balance: float = 0
    initial_loss_floor: float = -2000
    drawdown_reserve: float = 100
    tp1_position_gross: float = 400
    winning_day_net: float = 150
    max_contracts: int = 10
    runner_targets: int = 4
    commission_rt: float = 1.5
    slippage_ticks: int = 2
    entry_start: str = '09:35'
    entry_end: str = '11:30'
    flatten_time: str = '15:55'
    max_trades_per_day: int = 3
    max_losing_trades: int = 2
    limit_expiry_seconds: int = 30
    stale_seconds: int = 10
    min_setup_score: float = .65
    trail_atr_multiple: float = 1.5
    blackouts: list = field(default_factory=list)
    closed_dates: list = field(default_factory=list)
    early_closes: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path):
        return cls(**json.loads(path.read_text())).validate()

    def validate(self):
        for key, value in asdict(self).items():
            if isinstance(value, (float, int)) and (isinstance(value, bool) or not math.isfinite(value)):
                raise ValueError(f'{key} must be a finite number')
        if not 0 < self.base_trade_risk <= self.max_trade_risk <= 200:
            raise ValueError('Risk must satisfy 0 < base <= maximum <= $200')
        if not 0 < self.bot_daily_loss <= 400 or self.platform_daily_loss != 1000:
            raise ValueError('This release supports a $1,000 DLL and a bot stop of at most $400')
        if self.initial_loss_floor >= self.starting_balance or self.initial_loss_floor > 0:
            raise ValueError('XFA floor must be below balance and no higher than zero')
        if self.drawdown_reserve < 50 or self.tp1_position_gross <= 0 or self.winning_day_net < 150:
            raise ValueError('Invalid reserve, TP1 or winning-day setting')
        for key, low, high in [('max_contracts',1,50),('runner_targets',1,4),('slippage_ticks',1,20),('max_trades_per_day',1,10),('max_losing_trades',1,2),('limit_expiry_seconds',1,120),('stale_seconds',2,30)]:
            x = getattr(self,key)
            if not isinstance(x,int) or not low <= x <= high:
                raise ValueError(f'{key} must be an integer in [{low}, {high}]')
        if not 0 < self.commission_rt <= 20 or not 0 < self.min_setup_score < 1 or not .5 <= self.trail_atr_multiple <= 5:
            raise ValueError('Invalid execution costs or strategy parameters')
        start, end, flat = map(time.fromisoformat, [self.entry_start,self.entry_end,self.flatten_time])
        if not time(9,30) <= start < end < flat <= time(16,0):
            raise ValueError('NY times must satisfy 09:30 <= start < end < flatten <= 16:00')
        for item in self.blackouts:
            if stamp(item['end']) <= stamp(item['start']): raise ValueError('Invalid blackout')
        for day, close in self.early_closes.items():
            datetime.fromisoformat(day)
            if time.fromisoformat(close) > flat: raise ValueError('Early close exceeds normal flatten time')
        for day in self.closed_dates: datetime.fromisoformat(day)
        return self

    def vwap_anchor(self, dt):
        local = stamp(dt).astimezone(NY)
        return stamp(datetime.combine(local.date(), time(9,30), NY))

    def entry_allowed(self, dt):
        dt = stamp(dt); local = dt.astimezone(NY)
        if local.weekday() >= 5 or local.date().isoformat() in self.closed_dates: return False
        if not time.fromisoformat(self.entry_start) <= local.time() < time.fromisoformat(self.entry_end): return False
        if self.must_flatten(dt): return False
        return not any(stamp(x['start']) <= dt <= stamp(x['end']) for x in self.blackouts)

    def must_flatten(self, dt):
        local = stamp(dt).astimezone(NY)
        close = self.early_closes.get(local.date().isoformat(), self.flatten_time)
        return local.weekday() >= 5 or local.date().isoformat() in self.closed_dates or local.time() >= time.fromisoformat(close)

@dataclass
class Print:
    timestamp: datetime
    price: float
    volume: int
    side: int = 0  # +1 buyer initiated, -1 seller initiated, 0 unknown
    def __post_init__(self):
        self.timestamp = stamp(self.timestamp)
        if not math.isfinite(self.price) or self.price <= 0 or self.volume <= 0 or self.side not in (-1,0,1):
            raise ValueError('Invalid trade print')
        if abs(self.price / TICK - round(self.price / TICK)) > 1e-5:
            raise ValueError('MNQ price must align to a 0.25 tick')

@dataclass
class Signal:
    strategy: str
    side: int
    entry: float
    stop: float
    score: float
    features: list
    levels: list
    reason: str
    timestamp: str
    kind: str = 'continuation'
    target: float | None = None
    max_hold_seconds: int = 0
    setup_context: dict = field(default_factory=dict)

def plan_trade(signal, cfg, balance, loss_floor, day_net, probability=None):
    return plan_trade_checked(signal,cfg,balance,loss_floor,day_net,probability)[0]

def plan_trade_checked(signal, cfg, balance, loss_floor, day_net, probability=None):
    """A setup score is NOT a probability. Only an explicitly supplied calibrated model can size risk."""
    if signal.kind == 'scalp':
        from .scalps import plan_scalp
        if not getattr(cfg,'paper_strategy',None):
            return None,'Scalp models are available only in local paper/replay mode'
        return plan_scalp(signal,cfg,balance,loss_floor,day_net)
    risk = cfg.base_trade_risk
    if probability is not None:
        if not 0 <= probability <= 1: raise ValueError('Invalid probability')
        risk = min(cfg.max_trade_risk, cfg.base_trade_risk * (1 + max(0, probability-.5)*2))
    risk = min(risk, cfg.max_trade_risk, balance-loss_floor-cfg.drawdown_reserve,
               cfg.bot_daily_loss+day_net, cfg.platform_daily_loss+day_net-cfg.drawdown_reserve)
    distance = (signal.entry - signal.stop) * signal.side
    if distance < TICK or not math.isfinite(distance): return None,'Invalid stop distance'
    cost = cfg.commission_rt + 2*cfg.slippage_ticks*TICK*POINT
    qty = min(cfg.max_contracts, math.floor(max(0,risk)/(distance*POINT+cost)))
    # Exact half exit requires an even position; never increase risk for a target template.
    qty -= qty % 2
    if qty < 2: return None,'Risk budget cannot support 2 contracts required for the half exit'
    tp1_ticks = math.ceil(cfg.tp1_position_gross/(qty*POINT*TICK))
    first = signal.entry + signal.side*tp1_ticks*TICK
    candidates = sorted({tick_round(x,signal.side) for x in signal.levels if (x-first)*signal.side >= TICK}, reverse=signal.side<0)
    # Structure-only targets: without a known level beyond TP1, reject the continuation setup.
    if not candidates: return None,f'No structural runner level beyond TP1 at {first:.2f} (${cfg.tp1_position_gross:g} position gross)'
    count = min(cfg.runner_targets, qty//2, len(candidates))
    sizes = [qty//2] + [(qty//2)//count + (i < (qty//2)%count) for i in range(count)]
    targets = [first]+candidates[:count]
    return {'side':signal.side, 'entry':signal.entry, 'stop':signal.stop, 'quantity':qty,
            'risk':round(qty*(distance*POINT+cost),2), 'targets':[
                {'price':p,'quantity':int(q),'filled':0,'label':f'TP{i+1}'} for i,(p,q) in enumerate(zip(targets,sizes))],
            'strategy':signal.strategy,'score':signal.score,'features':signal.features,'reason':signal.reason,
            'created':signal.timestamp,'tp1_gross':qty*abs(first-signal.entry)*POINT},'Accepted: continuation limit entry'
