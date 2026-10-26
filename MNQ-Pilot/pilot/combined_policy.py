"""Frozen research decisions and virtual-account limits. No broker authority."""
from dataclasses import dataclass, asdict, fields
from datetime import timedelta
import math
import statistics

from .domain import trading_day
from .learned_data import utc
from .practice_policy import PracticePolicy, RISK_COST, VERSION as RISK_VERSION

METHOD = 'kronos-flow-qwen-shadow-v1'
VARIANTS = ('kronos', 'kronos_flow', 'kronos_flow_qwen')


@dataclass(frozen=True)
class ShadowPolicy:
    context: int = 128
    horizon: int = 5
    paths: int = 4
    seed: int = 1729
    minimum_edge_points: float = 2.
    flow_threshold: float = .10
    stop_atr: float = 1.5
    reward_risk: float = 2.5

    def __post_init__(self):
        expected = (128, 5, 4, 1729, 2., .10, 1.5, 2.5)
        if tuple(asdict(self).values()) != expected:
            raise ValueError('Frozen shadow protocol cannot be retuned in place')


def risk_limits():
    names = ('min_contracts', 'max_contracts', 'max_entries', 'max_losses', 'trade_risk',
             'daily_loss', 'reserve', 'daily_profit', 'duration_minutes', 'hold_seconds', 'entry_seconds')
    return {f.name: f.default for f in fields(PracticePolicy) if f.name in names}


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def ready(features, name):
    value = features.get(name, {})
    return value.get('value') if value.get('status') == 'ready' and number(value.get('value')) else None


def decide(packet, forecast, manager, now, variant, policy=ShadowPolicy()):
    """Untrusted opinions only filter a deterministic candidate; never parse prose."""
    if variant not in VARIANTS:
        raise ValueError('Unknown comparison variant')
    result = {'method': METHOD, 'variant': variant, 'status': 'rejected', 'reason': None,
              'orders_enabled': False, 'decision_at': now.isoformat(), 'side': None}
    def reject(reason):
        return {**result, 'reason': reason}
    try:
        market = packet['market']; source = market['source']
        if (forecast.get('status') != 'completed' or forecast['contract_id'] != packet['contract_id']
                or forecast['source'] != source or forecast['input_as_of'] != market['as_of']):
            return reject('FORECAST_SOURCE_MISMATCH')
        cutoff = utc(market['as_of'])
        if not cutoff <= utc(forecast['available_at']) <= now < cutoff+timedelta(minutes=policy.horizon):
            return reject('FORECAST_EXPIRED_OR_FUTURE')
        if now >= utc(forecast['target_close_at']):
            return reject('FORECAST_TARGET_ALREADY_CLOSED')
        if trading_day(now) != trading_day(cutoff):
            return reject('SESSION_CHANGED')
        if not market.get('coverage', {}).get('contiguous') or not source.get('complete_read'):
            return reject('INCOMPLETE_COVERAGE')
        paths = forecast['paths']; last = forecast['last_close']
        if (not number(last) or last <= 0 or len(paths) != policy.paths or
                any(len(p) != policy.horizon or any(not number(v) or v <= 0 for v in p) for p in paths)):
            return reject('FORECAST_PATH_INVALID')
        move = statistics.mean(p[-1] for p in paths)-last
        if abs(move) < max(policy.minimum_edge_points, RISK_COST/2):
            return reject('FORECAST_BELOW_COST_THRESHOLD')
        side = 1 if move > 0 else -1
        if sum(side*(p[-1]-last) > 0 for p in paths) < 3:
            return reject('FORECAST_PATH_DISAGREEMENT')
        features = market['features']
        if variant != 'kronos':
            flow = ready(features, 'delta_ratio_60s')
            depth = ready(features, 'observed_n_level_imbalance')
            if flow is None or depth is None or market.get('depth_status') != 'ready':
                return reject('FLOW_DEPTH_UNAVAILABLE')
            if min(side*flow, side*depth) < policy.flow_threshold:
                return reject('FLOW_DEPTH_DISAGREEMENT')
        if variant == 'kronos_flow_qwen':
            if manager.get('stance') != ('bullish' if side == 1 else 'bearish'):
                return reject('QWEN_NO_MATCHING_DIRECTION')
        atr = (ready(packet['combined_features'], 'atr') if 'combined_features' in packet
               else ready(features, 'observed_atr_14'))
        if atr is None or atr <= 0:
            return reject('ATR_UNAVAILABLE')
        stop_ticks = math.ceil(atr*policy.stop_atr/.25)
        if not 1 <= stop_ticks <= 1000:
            return reject('STOP_GEOMETRY_OUT_OF_BOUNDS')
        return {**result, 'status': 'candidate', 'reason': 'SHADOW_ONLY', 'side': side,
                'forecast_move_points': move, 'reference_price': last,
                'stop_ticks': stop_ticks, 'target_ticks': math.floor(stop_ticks*policy.reward_risk),
                'expires_at': (now+timedelta(seconds=risk_limits()['entry_seconds'])).isoformat(),
                'source': source, 'risk_version': RISK_VERSION}
    except (KeyError, TypeError, ValueError, OverflowError):
        return reject('MALFORMED_EVIDENCE')


class VirtualAccount:
    """Standard envelope for one separate SIM run; never reads/writes broker balances."""
    def __init__(self, session, *, decision_method=METHOD):
        if decision_method not in (METHOD, 'core-momentum-v1'):
            raise ValueError('Unknown simulated decision method')
        self.decision_method = decision_method
        self.session = session
        self.net = 0.
        self.entries = self.losses = 0
        self.active = False
        self.censored = False
        self.limits = risk_limits()

    def size(self, decision, now, bid, ask):
        if (decision.get('method') != self.decision_method or decision.get('risk_version') != RISK_VERSION
                or decision.get('orders_enabled') is not False
                or type(decision.get('side')) is not int or decision['side'] not in (-1, 1)
                or type(decision.get('stop_ticks')) is not int or not 1 <= decision['stop_ticks'] <= 1000
                or type(decision.get('target_ticks')) is not int
                or decision['target_ticks'] != math.floor(decision['stop_ticks']*2.5)
                or not number(decision.get('reference_price'))):
            return 0, 'INVALID_DECISION'
        if (self.active or self.censored or trading_day(now) != self.session or
                decision.get('status') != 'candidate' or
                not utc(decision['decision_at']) <= now < utc(decision['expires_at'])):
            return 0, 'OWNER_SESSION_OR_EXPIRY'
        if not all(number(v) and v > 0 and abs(v*4-round(v*4)) < 1e-6 for v in (bid, ask)) or bid > ask:
            return 0, 'INVALID_QUOTE'
        # Candidate stays anchored; a slow inference result must not chase price.
        entry = ask if decision['side'] == 1 else bid
        if abs(entry-decision['reference_price']) > 1.:
            return 0, 'PRICE_MOVED_FROM_FORECAST_REFERENCE'
        l = self.limits
        if self.entries >= l['max_entries'] or self.losses >= l['max_losses']:
            return 0, 'DAILY_COUNT_LIMIT'
        if self.net >= l['daily_profit'] or self.net <= -l['daily_loss']:
            return 0, 'DAILY_PNL_LIMIT'
        room = min(l['trade_risk'], l['daily_loss']+self.net, self.net+2000-l['reserve'])
        target = decision['target_ticks']*.5-1.22
        if target <= 0:
            return 0, 'TARGET_BELOW_COST'
        quantity = min(l['max_contracts'], math.floor(room/(decision['stop_ticks']*.5+RISK_COST)),
                       math.floor((l['daily_profit']-self.net)/target))
        return (quantity, None) if quantity >= l['min_contracts'] else (0, 'MINIMUM_SIZE_EXCEEDS_RISK')

    def reserve(self):
        if self.active or self.censored:
            raise ValueError('Virtual account already owned or censored')
        self.entries += 1
        self.active = True

    def settle(self, net, *, flat_verified):
        if not self.active or not number(net) or not flat_verified:
            self.censored = True
            raise ValueError('Unverified virtual exit')
        self.net += net
        self.losses += int(net < 0)
        self.active = False
