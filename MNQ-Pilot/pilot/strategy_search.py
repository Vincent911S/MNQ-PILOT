"""Bounded offline candle screening; never registers or promotes live strategies."""
from copy import deepcopy
from dataclasses import asdict
from datetime import date, datetime, time, timezone
import hashlib
import json
from pathlib import Path
from statistics import fmean

from .backtest import CandleEngine, summarize
from .domain import NY, stamp
from .historical import read_bars
from .journal import Journal
from .research_strategies import FAMILIES, VERSION, ResearchMarket, build_tapes, variants
from .sessions import paper_config


def write_once(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, allow_nan=False, sort_keys=True, separators=(',', ':'))
        stream.write('\n')


class ResearchEngine(CandleEngine):
    def __init__(self, cfg, journal, spec, tape):
        super().__init__(cfg, journal, 'offline_family_search')
        self.spec, self.tape = spec, tape
        self.market = ResearchMarket(cfg, spec, tape)

    def plan_signal(self, signal):
        plan, reason = super().plan_signal(signal)
        if plan:
            plan['model_version'] = VERSION + '/' + self.spec.identity
        return plan, reason


def evaluate(bars, cfg, spec, tape):
    """Reuse all fill/risk mechanics; never fill across absent data or partitions."""
    journal = Journal(':memory:')
    try:
        engine = ResearchEngine(cfg, journal, spec, tape)
        engine.armed = True
        curve, censoring = [], []
        previous = None
        gaps = 0
        for bar in bars:
            ts = stamp(bar.timestamp)
            if previous is not None and (ts-previous).total_seconds() != 60:
                gaps += 1
                engine.cancel_pending('Research data gap; pending entry censored')
                if engine.position:
                    censoring.append({'reason': 'gap_with_open_exposure',
                                      'last_observed_at': previous.isoformat(),
                                      'position': deepcopy(engine.position)})
                    break
                engine.market = ResearchMarket(cfg, spec, tape)
            engine.on_bar(bar)
            equity = engine.balance + engine.unrealized(bar.close)
            if engine.position:
                equity -= engine.position['remaining'] * cfg.commission_rt / 2
            curve.append({'timestamp': engine.last_timestamp.isoformat(), 'equity': round(equity, 2)})
            previous = ts
        if engine.position and not censoring:
            censoring.append({'reason': 'end_with_open_exposure', 'position': deepcopy(engine.position)})
        engine.cancel_pending('Research partition ended; no cross-partition entry')
        trades, decisions = journal.trades(), journal.decisions()
        metrics = summarize(trades, curve, decisions, cfg.starting_balance)
        multiples = [t['net']/t['risk'] for t in trades if t.get('risk', 0) > 0]
        metrics['average_net_r'] = fmean(multiples) if multiples else None
        metrics['r_basis'] = 'net P&L / planned filled risk including estimated costs'
        observations = [json.loads(row[0]) for row in journal.db.execute(
            "SELECT payload FROM events WHERE kind='signal' ORDER BY id")]
        return {'variant': asdict(spec), 'variant_id': spec.identity,
                'account_path_valid': not censoring, 'censoring': censoring,
                'metrics': metrics if not censoring else None,
                'partial_closed_trade_metrics': metrics if censoring else None,
                'trades': trades, 'observations': observations, 'decisions': decisions,
                'equity_curve': curve, 'gap_resets': gaps,
                'evaluation_mode': 'legacy_account_limits',
                'fill_policy': 'shared CandleEngine: next open, stop-first, target trade-through',
                'drawdown_basis': 'candle close; intrabar maximum unavailable',
                'mae_mfe': {'status': 'unavailable', 'reason': 'OHLC cannot order excursions within entry/exit bars'},
                'promotion_eligible': False}
    finally:
        journal.close()


def rank_key(row):
    m = row['metrics']
    return (m['extra_2_ticks_each_side_net'] - m['max_sampled_equity_drawdown'],
            m['net'], row['variant_id'])


def shortlist(rows, per_family=3):
    picked = []
    for family in FAMILIES:
        candidates = [r for r in rows if r['variant']['family'] == family
                      and r.get('metrics') and r['metrics']['trades'] >= 3]
        picked.extend(sorted(candidates, key=rank_key, reverse=True)[:per_family])
    return picked


def partitions(path, development, confirmation):
    if (not development or not confirmation or len(set(development)) != len(development)
            or len(set(confirmation)) != len(confirmation)):
        raise ValueError('Declare nonempty unique chronological date sets')
    for day in development + confirmation:
        if date.fromisoformat(day).isoformat() != day or date.fromisoformat(day).weekday() >= 5:
            raise ValueError('Research date must be an ISO weekday; exclude holidays explicitly')
    if max(development) >= min(confirmation):
        raise ValueError('Confirmation must be strictly after development')
    groups = {day: [] for day in development + confirmation}
    for total, bar in enumerate(read_bars(path), 1):
        if total > 200_000:
            raise ValueError('Source exceeds bounded 200,000-row screen; use a scoped export')
        local = stamp(bar.timestamp).astimezone(NY)
        day = local.date().isoformat()
        if day in groups and time(9, 30) <= local.time() <= time(15, 55):
            groups[day].append(bar)
    if any(not rows for rows in groups.values()):
        raise ValueError('Every declared date must contain RTH bars')
    return ([b for d in sorted(development) for b in groups[d]],
            [b for d in sorted(confirmation) for b in groups[d]],
            {d: len(b) for d, b in groups.items()})


def run_search(path, output, cfg, development, confirmation, progress=print, specs=None):
    path, output = Path(path), Path(output)
    specs = tuple(variants() if specs is None else specs)
    if not 1 <= len(specs) <= 4000 or len({v.identity for v in specs}) != len(specs):
        raise ValueError('Need 1–4,000 unique predeclared variants')
    cfg.validate()
    selected = paper_config(cfg, 'ny', 'scalp')
    original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    train, later, counts = partitions(path, development, confirmation)
    output.mkdir(parents=True, exist_ok=False)
    plan = {'version': VERSION, 'created_at': datetime.now(timezone.utc).isoformat(),
            'source_sha256': original_hash, 'source_name': path.name,
            'provenance_status': 'unknown', 'contract_id': None, 'provider': None,
            'classification': 'exploratory_only; previously exposed legacy data; no untouched holdout',
            'development_dates': development, 'confirmation_dates': confirmation,
            'session': 'NY configured entry hours; input 09:30–15:55 ET',
            'rows_by_date': counts, 'settings': asdict(selected),
            'variants': [asdict(v) for v in specs], 'variant_count': len(specs),
            'selection': 'top 3 per family with >=3 closed trades; stressed net minus sampled DD',
            'readiness_gate': 'No promotion: identity/coverage and independent history not certified',
            'scientific_support_floor': {'development_sessions': 60, 'development_trades': 100,
                                         'confirmation_sessions': 20, 'confirmation_trades': 30},
            'support_floor_is_sufficiency_claim': False,
            'source_manifest': {str(p.relative_to(Path(__file__).parent)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in sorted(Path(__file__).parent.rglob('*.py'))}}
    write_once(output / 'plan.json', plan)
    rows, failures = [], []
    try:
        tapes = build_tapes(train, selected, specs)
        with (output / 'trials.jsonl').open('x', encoding='utf-8', newline='\n') as ledger:
            for i, spec in enumerate(specs, 1):
                try:
                    result = evaluate(train, selected, spec, tapes[spec.entry_key])
                    write_once(output / (spec.identity + '.json'), result)
                    row = {key: result[key] for key in ('variant', 'variant_id', 'metrics', 'account_path_valid')}
                    row['status'] = 'complete' if result['account_path_valid'] else 'censored'
                except Exception as exc:
                    row = {'variant': asdict(spec), 'variant_id': spec.identity,
                           'status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc)}
                    failures.append(row)
                rows.append(row)
                ledger.write(json.dumps(row, allow_nan=False, sort_keys=True) + '\n')
                ledger.flush()
                if i % 100 == 0 or i == len(specs):
                    progress(f'{i}/{len(specs)} development trials recorded')
        chosen = shortlist(rows)
        # Selection is frozen before any later-period outcomes are calculated.
        write_once(output / 'shortlist.json', chosen)
        chosen_specs = [v for v in specs if v.identity in {r['variant_id'] for r in chosen}]
        later_tapes = build_tapes(later, selected, chosen_specs)
        comparisons = []
        by_id = {r['variant_id']: r for r in chosen}
        for spec in chosen_specs:
            result = evaluate(later, selected, spec, later_tapes[spec.entry_key])
            write_once(output / (spec.identity + '-confirmation.json'), result)
            stressed = deepcopy(selected)
            stressed.slippage_ticks = min(20, selected.slippage_ticks + 2)
            stressed_result = evaluate(later, stressed, spec, later_tapes[spec.entry_key])
            write_once(output / (spec.identity + '-stress.json'), stressed_result)
            comparisons.append({'variant': asdict(spec), 'variant_id': spec.identity,
                                'development': by_id[spec.identity]['metrics'],
                                'confirmation': result['metrics'],
                                'confirmation_stress': stressed_result['metrics'],
                                'confirmation_valid': result['account_path_valid']})
        if hashlib.sha256(path.read_bytes()).hexdigest() != original_hash:
            raise ValueError('Source changed during experiment; results invalid')
        families = {}
        for family in FAMILIES:
            family_rows = [r for r in rows if r['variant']['family'] == family]
            valid = [r for r in family_rows if r.get('metrics')]
            families[family] = {'trials': len(family_rows), 'valid': len(valid),
                                'positive_development_net': sum(r['metrics']['net'] > 0 for r in valid),
                                'best_development': max(valid, key=rank_key) if valid else None}
        report = {'version': VERSION, 'classification': plan['classification'],
                  'trials': len(rows), 'failed': len(failures),
                  'censored': sum(r['status'] == 'censored' for r in rows),
                  'families': families, 'shortlist_comparison': comparisons,
                  'promotion_eligible': 0, 'source_unchanged': True,
                  'neural_network_trained': False, 'prop_firm_simulation': False}
        write_once(output / 'summary.json', report)
        return report
    except BaseException as exc:
        write_once(output / 'FAILED.json', {'type': type(exc).__name__, 'message': str(exc)})
        raise
