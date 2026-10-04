"""Offline hypotheses only; never imported by live strategy dispatch.

Reuse shared candle VWAP/ATR and EMA. The parameter grid is a versioned research
definition, not a trained neural network or a set of recommended trading rules.
"""
from dataclasses import asdict, dataclass
from datetime import timedelta
from itertools import product
import hashlib
import json
from statistics import fmean, pstdev

from .backtest import CandleMarket
from .domain import NY, Signal, TICK, stamp, tick_round
from .scalps import ema

VERSION = 'offline-family-grid-v1'
FAMILIES = ('opening_breakout', 'opening_reversal', 'channel_breakout',
            'ema_pullback', 'vwap_reversion', 'band_reversion')


@dataclass(frozen=True)
class Variant:
    family: str
    lookback: int
    buffer: float
    stop_atr: float
    reward_risk: float
    direction: str

    def __post_init__(self):
        if (self.family not in FAMILIES or type(self.lookback) is not int
                or self.lookback not in (5, 10, 15, 30)
                or self.buffer not in (0., .25, .5)
                or self.stop_atr not in (.5, .75, 1., 1.5)
                or self.reward_risk not in (1.5, 2., 2.5, 3.)
                or self.direction not in ('both', 'long', 'short')):
            raise ValueError('Variant outside the frozen research grid')

    @property
    def identity(self):
        payload = json.dumps({'version': VERSION, **asdict(self)}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:20]

    @property
    def entry_key(self):
        return self.family, self.lookback, self.buffer


def variants():
    return tuple(Variant(*x) for x in product(
        FAMILIES, (5, 10, 15, 30), (0., .25, .5),
        (.5, .75, 1., 1.5), (1.5, 2., 2.5, 3.), ('both', 'long', 'short')))


@dataclass(frozen=True)
class Observation:
    timestamp: str
    side: int
    close: float
    atr: float
    vwap: float | None
    measure: float


def observe(market, family, lookback, buffer):
    """Only the already-completed prefix is visible. No account state is used."""
    bars = list(market.bars)
    if len(bars) < max(16, lookback + 1):
        return None
    b, prev = bars[-1], bars[-2]
    now = market.last.timestamp
    if not market.cfg.entry_allowed(now):
        return None
    atr = market.atr
    if atr < 2:
        return None
    prior = bars[-lookback-1:-1]
    closes = [x.close for x in bars]
    side = 0
    measure = 0.
    if family.startswith('opening_'):
        opening = stamp(b.timestamp).astimezone(NY).replace(hour=9, minute=30)
        window = [x for x in bars if opening <= stamp(x.timestamp) < opening + timedelta(minutes=lookback)]
        # The complete fixed opening window is required, not N arbitrary bars.
        if len(window) != lookback or stamp(window[0].timestamp) != opening:
            return None
        if stamp(b.timestamp) < opening + timedelta(minutes=lookback):
            return None
        high, low = max(x.high for x in window), min(x.low for x in window)
        upper, lower = high + buffer * atr, low - buffer * atr
        if family == 'opening_breakout':
            side = 1 if prev.close <= upper < b.close else -1 if prev.close >= lower > b.close else 0
        else:
            side = -1 if prev.close >= upper and b.close < high else 1 if prev.close <= lower and b.close > low else 0
        measure = (high - low) / atr
    elif family == 'channel_breakout':
        high, low = max(x.high for x in prior), min(x.low for x in prior)
        side = 1 if b.close > high + buffer * atr else -1 if b.close < low - buffer * atr else 0
        measure = (high - low) / atr
    elif family == 'ema_pullback':
        if len(bars) < 2 * lookback:
            return None
        fast, slow = ema(closes, lookback), ema(closes, 2 * lookback)
        separation = (fast[-2] - slow[-2]) / atr
        side = (1 if separation > buffer and b.low <= fast[-2] < b.close and b.close > b.open
                else -1 if separation < -buffer and b.high >= fast[-2] > b.close and b.close < b.open else 0)
        measure = separation
    elif family == 'vwap_reversion':
        anchor = market.cfg.vwap_anchor(now)
        # A reset after a gap must not turn partial-session VWAP into full VWAP.
        if market.vwap_first != anchor or market.vwap is None:
            return None
        distance = (b.close - market.vwap) / atr
        travel = sum(abs(y.close-x.close) for x, y in zip(prior, prior[1:]))
        efficiency = abs(prior[-1].close-prior[0].close) / travel if travel else 0.
        if efficiency > .35:
            return None
        side = (-1 if distance > 1 + buffer and b.close < b.open
                else 1 if distance < -1-buffer and b.close > b.open else 0)
        measure = distance
    elif family == 'band_reversion':
        values = [x.close for x in prior]
        mean, deviation = fmean(values), pstdev(values)
        if deviation < TICK:
            return None
        z = (b.close - mean) / deviation
        side = (-1 if z > 1.5 + buffer and b.close < b.open
                else 1 if z < -1.5-buffer and b.close > b.open else 0)
        measure = z
    if not side:
        return None
    return Observation(now.isoformat(), side, b.close, atr, market.vwap, measure)


def build_tapes(bars, cfg, specs):
    """Cache causal entry observations, never future labels, across exit variants."""
    keys = sorted({v.entry_key for v in specs})
    tapes = {key: {} for key in keys}
    market = CandleMarket(cfg)
    previous = None
    for bar in bars:
        ts = stamp(bar.timestamp)
        if previous is not None and (ts-previous).total_seconds() != 60:
            market = CandleMarket(cfg)
        market.append_bar(bar)
        for key in keys:
            observation = observe(market, *key)
            if observation:
                tapes[key][observation.timestamp] = observation
        previous = ts
    return tapes


def signal_for(observation, spec):
    if observation is None:
        return []
    o = observation
    if (spec.direction == 'long' and o.side < 0) or (spec.direction == 'short' and o.side > 0):
        return []
    distance = max(2., spec.stop_atr * o.atr)
    stop = tick_round(o.close-o.side*distance, -o.side)
    actual_distance = (o.close-stop)*o.side
    target = tick_round(o.close+o.side*actual_distance*spec.reward_risk, -o.side)
    context = {'research_version': VERSION, 'variant_id': spec.identity,
               'parameters': asdict(spec), 'atr': o.atr, 'bar_vwap': o.vwap,
               'measure': o.measure, 'score_is_probability': False,
               'profile': 'baseline', 'provenance_status': 'unknown',
               'feature_units': {'atr': 'index_points', 'bar_vwap': 'index_points',
                                 'measure': 'family_defined_ratio'},
               'order_flow': 'unavailable'}
    # Keep the legacy model vector empty rather than inventing trade delta.
    return [Signal('Research/' + spec.family, o.side, o.close, stop, .7,
                   [], [],
                   'Offline hypothesis; not approved for trading', o.timestamp,
                   kind='scalp', target=target, setup_context=context)]


class ResearchMarket(CandleMarket):
    def __init__(self, cfg, spec, tape):
        super().__init__(cfg)
        self.spec, self.tape = spec, tape

    def signals(self, cfg):
        return signal_for(self.tape.get(self.last.timestamp.isoformat()), self.spec)
