"""Versioned, observational dashboard analytics; no trading or promotion authority."""
from collections import OrderedDict, defaultdict
from datetime import datetime, timezone
import copy
import hashlib
import json
import math
import random
import threading

from .domain import stamp, trading_day
from .research import strategy_summary

BALANCE_METHOD = 'mnq-directional-balance-v1'
MC_METHOD = 'mnq-realized-session-moving-block-v1'
SEED = 20261002
SIMULATIONS = 1000
BLOCK_SESSIONS = 2
MAX_TRADES = 5000
MAX_SESSIONS = 500
_CACHE = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def directional_balance(frame, *, as_of, historical=False):
    """Read shared recorded features; percentages describe agreement, not odds."""
    result = {
        'status': 'unavailable', 'method': BALANCE_METHOD,
        'label': 'Technical directional balance — not a forecast probability',
        'horizon': 'Recorded completed-bar assessment; no forecast horizon',
        'as_of': stamp(as_of).isoformat(), 'historical': bool(historical),
        'bullish_pct': None, 'bearish_pct': None, 'neutral_pct': None,
        'coverage_pct': 0, 'components': [], 'reasons': [],
        'controls_trading': False, 'news_included': False, 'order_flow_included': False,
    }
    try:
        now = stamp(as_of)
        available = max(stamp(frame['evaluated_at']), stamp(frame['received_at']))
        if now < available:
            result['reasons'] = ['NOT_YET_AVAILABLE']; return result
        if now >= stamp(frame['expires_at']):
            result.update(status='stale', reasons=['FRAME_EXPIRED']); return result
        if frame.get('recorded_status') in ('invalidated', 'failed', 'error'):
            result.update(status='invalid', reasons=['INVALIDATED_FRAME']); return result
        if not historical and not frame.get('current', False):
            result['reasons'] = ['NOT_CURRENT_FRAME']; return result
        features = {v['name']: v for v in (frame.get('observations', {}).get('technical') or {}).get('features', [])}
        def feature(name):
            entry = features.get(name, {})
            return entry.get('value') if entry.get('status') == 'ready' and entry.get('units') == 'points' else None
        vwap, ema5, ema9 = feature('session_vwap'), feature('ema5'), feature('ema9')
        price = frame.get('price')
        bars = frame.get('bars', [])
        last = bars[-1] if bars else {}
        candle_valid = bool(last and stamp(last['timestamp']) <= stamp(frame['chart_bar_anchor']))
        # A closed candle must end before the anchor trade, not merely start before it.
        if candle_valid:
            candle_valid = (stamp(frame['event_time']) - stamp(last['timestamp'])).total_seconds() >= 60
        comparisons = (
            ('price_vs_session_vwap', price, vwap, 'session_vwap'),
            ('ema5_vs_ema9', ema5, ema9, 'ema5,ema9'),
            ('completed_candle_direction', last.get('close') if candle_valid else None,
             last.get('open') if candle_valid else None, 'completed_bar'),
        )
        for name, left, right, evidence in comparisons:
            ready = _finite(left) and _finite(right)
            direction = ('bullish' if left > right else 'bearish' if left < right else 'neutral') if ready else None
            result['components'].append({'name': name, 'status': 'ready' if ready else 'unavailable',
                                         'direction': direction, 'left': left if ready else None,
                                         'right': right if ready else None, 'evidence': evidence, 'weight': 1})
        ready_count = sum(v['status'] == 'ready' for v in result['components'])
        result['coverage_pct'] = round(ready_count * 100 / 3, 2)
        if ready_count != 3:
            result['reasons'] = ['ALL_THREE_COMPONENTS_REQUIRED']; return result
        counts = {name: sum(v['direction'] == name for v in result['components']) for name in ('bullish', 'bearish', 'neutral')}
        # Hundredth-percent largest-remainder allocation guarantees exactly 100%.
        percentages = {name: counts[name] * 10000 // 3 for name in counts}
        remainder = 10000 - sum(percentages.values())
        ranked = sorted(counts, key=lambda name: (-(counts[name] * 10000 % 3), name))
        for name in ranked[:remainder]: percentages[name] += 1
        result.update(status='ready', **{name + '_pct': value / 100 for name, value in percentages.items()})
        return result
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        result.update(status='invalid', reasons=['INVALID_EVIDENCE'], components=[], coverage_pct=0)
        return result


def _quantile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low = math.floor(position); high = math.ceil(position)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 2)


def _interval(values):
    return {name: _quantile(values, fraction) for name, fraction in (('p05', .05), ('p50', .5), ('p95', .95))}


def _drawdown(values):
    cumulative = peak = maximum = 0.0
    for value in values:
        cumulative += value; peak = max(peak, cumulative)
        maximum = max(maximum, peak - cumulative)
    return round(maximum, 2)


def _monte_carlo(rows, session_days):
    """Fixed two-observed-session moving blocks; preserve within-session order."""
    base = {'status': 'insufficient_data', 'reason': 'Need 30 eligible trades across 20 traded sessions',
            'method': MC_METHOD, 'seed': SEED, 'simulations': SIMULATIONS,
            'block_sessions': BLOCK_SESSIONS, 'horizon_sessions': len(session_days),
            'terminal_net': None, 'max_drawdown': None, 'paths': [], 'bands': [],
            'units': 'USD', 'minimum_trades': 30, 'minimum_sessions': 20}
    if len(rows) < 30 or len(session_days) < 20: return base
    if len(session_days) > MAX_SESSIONS:
        base.update(status='unavailable', reason='Session resource bound exceeded; no partial sample analyzed'); return base
    groups = defaultdict(list)
    for row in rows: groups[trading_day(row['closed'])].append(row['net'])
    sessions = [groups[day] for day in session_days]
    rng = random.Random(SEED)
    terminals, drawdowns, curves = [], [], []
    for _ in range(SIMULATIONS):
        sampled = []
        while len(sampled) < len(sessions):
            start = rng.randrange(len(sessions) - BLOCK_SESSIONS + 1)
            sampled.extend(sessions[start:start + BLOCK_SESSIONS])
        sampled = sampled[:len(sessions)]
        values = [value for session in sampled for value in session]
        path, total = [0.0], 0.0
        for session in sampled:
            total += sum(session); path.append(round(total, 2))
        curves.append(path); terminals.append(total); drawdowns.append(_drawdown(values))
    base.update(status='ready', reason=None, terminal_net=_interval(terminals),
                max_drawdown=_interval(drawdowns), paths=curves[:20],
                bands=[_interval([curve[index] for curve in curves]) for index in range(len(sessions) + 1)])
    return base


def strategy_research(trades, *, source, as_of):
    """Bounded analysis of one journal snapshot; retain exclusions and scope."""
    as_of = stamp(as_of)
    result = {'schema_version': 1, 'status': 'ready', 'source': source,
              'instrument': 'MNQ', 'generated_at': as_of.isoformat(), 'strategies': [],
              'controls_trading': False, 'excluded_trades': 0,
              'limitations': [
                  'Descriptive paper/replay results; no proven alpha or forecast probability.',
                  'Monte Carlo resamples observed traded sessions, excluding unknown/no-trade sessions.',
                  'Two-session moving blocks preserve only local dependence; regime changes and longer dependence remain unmodeled.',
                  'Net P&L includes recorded costs; the stress scenario adds two ticks each side per contract.',
                  'Resampled realized ledgers do not rerun sizing, fills, account locks or capital constraints.',
                  'Legacy trade rows may lack contract identity; unknown contracts remain labeled and are not joined to known contracts.',
                  'Simulations add no independent evidence. No multiple-testing adjustment or alpha significance test is claimed.',
              ]}
    if len(trades) > MAX_TRADES:
        result.update(status='unavailable', reason='Trade resource bound exceeded; no truncated history analyzed'); return result
    groups = defaultdict(list)
    seen = set()
    for row in trades:
        if not isinstance(row, dict):
            result['excluded_trades'] += 1; continue
        key = (str(row.get('strategy', 'Unknown')), str(row.get('paper_session', 'unknown')),
               str(row.get('model_version', 'baseline')), str(row.get('contract_id') or 'unknown'),
               str(row.get('evaluation_mode') or 'unknown'))
        valid = True
        try:
            identity = row['id']
            if not isinstance(identity, str) or not identity or identity in seen: valid = False
            seen.add(identity)
            if row.get('source') != source or row.get('instrument', 'MNQ') != 'MNQ': valid = False
            if (not _finite(row.get('net')) or abs(row['net']) > 1e12 or
                    type(row.get('quantity')) is not int or not 0 < row['quantity'] <= 1000000): valid = False
            if row.get('data_gap') or stamp(row['closed']) > as_of or stamp(row['opened']) > stamp(row['closed']): valid = False
        except (KeyError, TypeError, ValueError, OverflowError): valid = False
        groups[key].append((row, valid))
        if not valid: result['excluded_trades'] += 1
    for (name, session, version, contract, evaluation_mode), entries in sorted(groups.items()):
        rows = sorted([row for row, valid in entries if valid], key=lambda row: (stamp(row['closed']), row['id']))
        days = sorted({trading_day(row['closed']) for row in rows})
        shared = strategy_summary(rows)[0] if rows else {}
        risks = [row['net'] / row['risk'] for row in rows if _finite(row.get('risk')) and row['risk'] > 0]
        mc = _monte_carlo(rows, days)
        result['strategies'].append({
            'strategy': name, 'session': session, 'model_version': version, 'instrument': 'MNQ',
            'contract_id': contract, 'source': source,
            'evaluation_mode': evaluation_mode, 'simulation_basis': 'realized_trade_ledger',
            'status': 'ready' if rows else 'insufficient_data', 'reason': None if rows else 'No eligible closed trades',
            'eligible_trades': len(rows), 'excluded_trades': len(entries) - len(rows), 'sessions': len(days),
            'start': rows[0]['closed'] if rows else None, 'end': rows[-1]['closed'] if rows else None,
            'metrics': {'net': shared.get('net'), 'expectancy': shared.get('mean_net'),
                        'profit_factor': shared.get('profit_factor'), 'win_rate': shared.get('win_rate'),
                        'max_drawdown': _drawdown([r['net'] for r in rows]) if rows else None,
                        'extra_2_ticks_each_side_net': shared.get('extra_2_ticks_each_side_net'),
                        'average_r': round(sum(risks) / len(risks), 4) if risks else None, 'r_sample': len(risks)},
            'monte_carlo': mc,
            'validation': {'walk_forward': 'not_evaluated_here', 'holdout': 'not_evaluated_here',
                           'parameter_sensitivity': 'not_evaluated_here', 'alpha': 'not_established',
                           'multiple_testing': 'not_evaluated_here'},
        })
    if not result['strategies']: result.update(status='insufficient_data', reason='No closed strategy trades in this journal')
    return result


def research_snapshot(app):
    """Copy bounded rows under ownership, then calculate outside the market lock."""
    with app.lock:
        source = app.engine.source
        with app.journal.lock:
            stored = app.journal.db.execute('SELECT payload FROM trades ORDER BY timestamp LIMIT ?', (MAX_TRADES + 1,)).fetchall()
        rows = [json.loads(value[0]) for value in stored]
    now = datetime.now(timezone.utc)
    # Recompute at least once a minute: future-dated/corrected evidence must not
    # stay permanently excluded by a cache whose key ignores availability time.
    encoded = json.dumps({'rows': rows, 'source': source},
                         sort_keys=True, separators=(',', ':'), allow_nan=True)
    fingerprint = hashlib.sha256(encoded.encode()).hexdigest()
    cache_key = (fingerprint, now.replace(second=0, microsecond=0).isoformat())
    # Serializes only analytical requests; market/observer workers never own this lock.
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is None:
            cached = strategy_research(rows, source=source, as_of=now)
            cached['dataset_sha256'] = fingerprint
            _CACHE[cache_key] = cached
            while len(_CACHE) > 4: _CACHE.popitem(last=False)
        else: _CACHE.move_to_end(cache_key)
        return copy.deepcopy(cached)
