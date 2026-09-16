"""Recompute descriptive diagnostics from an exported report, without market data.

Usage: python -m pilot.analyze_report REPORT.json --output review
This never places orders, fits a model, or invents counterfactual trades.
"""
import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from .diagnostics import trade_diagnostics
from .domain import stamp, trading_day


def day_bootstrap(trades, repetitions=5000):
    days=defaultdict(list)
    for trade in trades:days[trading_day(stamp(trade['closed']))].append(trade['net'])
    blocks=list(days.values())
    if len(blocks)<2:return None
    rng=random.Random(20260911);values=[]
    for _ in range(repetitions):
        selected=[rng.choice(blocks) for _ in blocks]
        values.append(sum(sum(b) for b in selected)/sum(len(b) for b in selected))
    values.sort()
    return {'days_with_trades':len(blocks),'repetitions':repetitions,'seed':20260911,
            'expectancy_95_percentile_interval':[values[int(.025*repetitions)],values[int(.975*repetitions)]],
            'limitation':'Exploratory resampling of observed trade days; assumes day blocks are exchangeable. It omits days with no trades and is not a prediction interval.'}


def analyze(report):
    return {'source_report_id':report['id'],'dataset':report['dataset'],
            'results':[{'model':r['model'],'profile':r.get('profile','baseline'),
                        'diagnostics':trade_diagnostics(r['trades'],r['decisions'],r['settings']),
                        'day_bootstrap':day_bootstrap(r['trades'])} for r in report['results']],
            'limitation':'Original prices are absent. This analysis cannot rerun alternative entries, sessions, stops, targets or time limits.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();raw=args.report.read_bytes();result=analyze(json.loads(raw))
    result['source_report_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.mkdir(parents=True,exist_ok=True)
    path=args.output/'trade-diagnostics.json'
    path.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    for row in result['results']:
        d=row['diagnostics']['overall']
        print(f"{row['model']} / {row['profile']}: {d['trades']} trades; net ${d['net']:.2f}; payoff {d['realized_payoff_ratio']}")
    print(f'Diagnostics saved to {path}')


if __name__=='__main__':main()
