"""Bounded, read-only projections of forward collector artifacts for the UI."""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re

RUN = re.compile(r'forward-paper-\d{8}T\d{6}Z-[a-f0-9]{8}')


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def read_json(path, limit):
    with path.open('rb') as stream:
        raw = stream.read(limit+1)
    if len(raw) > limit:
        raise ValueError('Artifact exceeds display bound')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('Expected object')
    return value


def forward_document(reports, selected=None, now=None):
    now = now or datetime.now(timezone.utc)
    reports = Path(reports).resolve()
    if selected is not None and not RUN.fullmatch(selected):
        raise ValueError('Invalid forward run')
    candidates = sorted((p for p in reports.glob('forward-paper-*')
                         if RUN.fullmatch(p.name) and p.is_dir() and p.resolve().parent == reports),
                        key=lambda p: p.name, reverse=True)[:30]
    document = {'schema_version': 1, 'status': 'unavailable', 'candidates': [],
                'runs': [p.name for p in candidates], 'selected_run': selected,
                'broker_orders_enabled': False, 'scope': 'Separate simulated candidate accounts; not a portfolio'}
    if not candidates:
        return document
    run = next((p for p in candidates if p.name == selected), None) if selected else candidates[0]
    if run is None:
        raise ValueError('Forward run not found')
    document['selected_run'] = run.name
    try:
        for file in ('plan.json', 'status.json', 'FINAL.json', 'STOPPED.json', 'contract.json'):
            if (run/file).exists() and (run/file).resolve().parent != run.resolve():
                raise ValueError('Artifact outside run')
        plan = read_json(run/'plan.json', 256*1024)
        final = (run/'FINAL.json').exists()
        stopped = (run/'STOPPED.json').exists()
        path = run/('FINAL.json' if final else 'status.json')
        if not path.exists():
            document['status'] = 'stopped_without_snapshot' if stopped else 'waiting_for_snapshot'
            return document
        report = read_json(path, 32*1024*1024)
        modified = path.stat().st_mtime
        age = max(0, now.timestamp()-modified)
        document.update(status='stopped' if final or stopped else 'stale' if age > 90 else 'recent_snapshot',
                        snapshot_at=datetime.fromtimestamp(modified, timezone.utc).isoformat(),
                        snapshot_age_seconds=round(age, 1),
                        paper_session=report.get('paper_session', plan.get('settings', {}).get('paper_session')),
                        accepted_prints=number(report.get('accepted_prints', report.get('accepted_rth_prints'))),
                        rejected_inputs=number(report.get('rejected_inputs')),
                        stop_reason=report.get('stop_reason'), collector_interval_seconds=30)
        if (run/'contract.json').exists():
            contract = read_json(run/'contract.json', 8192)
            document['contract'] = {k: contract.get(k) for k in ('id', 'name')}
        starting = number(plan.get('settings', {}).get('starting_balance'))
        rows = report.get('candidates')
        if not isinstance(rows, list) or len(rows) > 18:
            raise ValueError('Invalid candidate list')
        for row in rows:
            censored = row.get('status') == 'censored'
            metrics = row.get('metrics') or row.get('partial_closed_metrics') or {}
            closed = number(metrics.get('net'))
            curve = row.get('equity_curve') or []
            equity = number(curve[-1].get('equity')) if curve else None
            marked = round(equity-starting, 2) if equity is not None and starting is not None else closed if not row.get('open_position') else None
            position = row.get('open_position')
            if position:
                position = {k: position.get(k) for k in ('side', 'quantity', 'remaining', 'entry', 'stop', 'opened')}
                position['targets'] = [{'price': t.get('price'), 'quantity': t.get('quantity')}
                                       for t in row['open_position'].get('targets', [])[:5]]
            document['candidates'].append({
                'variant_id': row['variant_id'], 'variant': row['variant'],
                'status': row.get('status'), 'censored': censored,
                'marked_net': None if censored else marked, 'closed_net': closed,
                'open_net_estimate': round(marked-closed, 2) if marked is not None and closed is not None and not censored else None,
                'trade_count': len(row.get('trades') or []),
                'observation_count': len(row.get('observations') or []),
                'decision_count': len(row.get('decisions') or []),
                'feature_bars': number(row.get('completed_feature_bars')),
                'open_position': position, 'pending': bool(row.get('pending')),
                'censor_reason': (row.get('censoring') or {}).get('reason'),
                'trades': [{k: t.get(k) for k in ('id', 'side', 'quantity', 'entry', 'opened', 'closed', 'gross', 'fees', 'net')}
                           for t in (row.get('trades') or [])[-20:]],
                'last_decision': [{k: d.get(k) for k in ('status', 'reason', 'timestamp')}
                                  for d in (row.get('decisions') or [])[-1:]]})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        document.update(status='unavailable', candidates=[], error='Snapshot unavailable or invalid; no data inferred')
    return document
