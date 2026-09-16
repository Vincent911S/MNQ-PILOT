"""Descriptive trade diagnostics, not simulated outcomes for untraded setups."""
from collections import Counter, defaultdict
import math
from .domain import NY, stamp, POINT


def outcome_metrics(trades):
    n = len(trades)
    wins = [t['net'] for t in trades if t['net'] > 0]
    losses = [-t['net'] for t in trades if t['net'] < 0]
    avg_win = sum(wins) / len(wins) if wins else None
    avg_loss = sum(losses) / len(losses) if losses else None
    payoff = avg_win / avg_loss if avg_win is not None and avg_loss else None
    rate = len(wins) / n if n else None
    interval = None
    if n:
        z = 1.959963984540054
        center = (rate + z*z/(2*n)) / (1+z*z/n)
        half = z*math.sqrt(rate*(1-rate)/n+z*z/(4*n*n))/(1+z*z/n)
        interval = [max(0, center-half), min(1, center+half)]
    risk_returns = [t['net']/t['risk'] for t in trades if t.get('risk', 0) > 0]
    planned = [(t['targets'][0]['price']-t['entry'])*t['side'] /
               ((t['entry']-t['stop'])*t['side']) for t in trades
               if t.get('kind') == 'scalp' and t.get('targets') and
               (t['entry']-t['stop'])*t['side'] > 0]
    return {
        'trades': n, 'wins': len(wins), 'losses': len(losses),
        'breakeven_trades': n-len(wins)-len(losses), 'win_rate': rate,
        'win_rate_wilson_95': interval,
        'average_net_win': avg_win, 'average_net_loss': avg_loss,
        'realized_payoff_ratio': payoff,
        'breakeven_decisive_win_rate': 1/(1+payoff) if payoff is not None else None,
        'required_payoff_at_observed_win_rate': len(losses)/len(wins) if wins else None,
        'mean_planned_gross_rr': sum(planned)/len(planned) if planned else None,
        'mean_net_r': sum(risk_returns)/len(risk_returns) if risk_returns else None,
        'net': round(sum(t['net'] for t in trades), 2),
        'expectancy': sum(t['net'] for t in trades)/n if n else None,
        'profit_factor': sum(wins)/sum(losses) if losses else None,
        'extra_cost_net': round(sum(t['net']-2*t['quantity'] for t in trades), 2),
        'ambiguous_exit_bars': (sum(bool(t['ambiguous_exit_bar']) for t in trades)
                                if trades and all('ambiguous_exit_bar' in t for t in trades) else None),
    }


def trade_diagnostics(trades, decisions, settings):
    def groups(key):
        grouped = defaultdict(list)
        for t in trades:
            grouped[key(t)].append(t)
        return [{'label': str(label), **outcome_metrics(rows)}
                for label, rows in sorted(grouped.items())]

    hours = Counter(stamp(t['opened']).astimezone(NY).hour for t in trades)
    blocks = Counter(d['reason'] for d in decisions if d['status'] in ('blocked','rejected','cancelled','expired'))
    time_exits = sum(t.get('fills', [{}])[-1].get('reason') == 'Scalp time exit' for t in trades)
    notes = [
        'Strategy subgroups share the original position slot and evaluation policy. Removing one strategy requires a new replay.',
        'Realized payoff is average net winner / average net loser; it is not the configured target multiple.',
        'The Wilson interval treats trades as independent; clustered trades can have greater uncertainty.',
        'Exit groups describe what happened. They cannot identify profitable exits in advance.',
    ]
    if settings.get('paper_session') == 'all' and trades and not any(9 <= h < 16 for h in hours):
        notes.append('No entries during 09:00–16:00 ET. All-hours results do not evaluate New York entries; check date coverage, warmup, eligible signals and the recorded evaluation mode.')
    if trades and time_exits/len(trades) > .5:
        notes.append('More than half the trades ended at the time limit. Compare holding-time variants by replaying raw prices; later outcomes are unknown from this report.')
    return {
        'overall': outcome_metrics(trades),
        'by_strategy': groups(lambda t: t['strategy']),
        'by_exit': groups(lambda t: t.get('fills', [{}])[-1].get('reason', 'Unknown')),
        'entry_hours_et': dict(sorted(hours.items())),
        'top_block_reasons': [{'reason': k, 'count': v} for k,v in blocks.most_common(8)],
        'time_exit_fraction': time_exits/len(trades) if trades else None,
        'notes': notes,
    }
