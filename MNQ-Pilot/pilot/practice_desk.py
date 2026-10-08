"""Local read-only Practice workspace. No credentials, broker or application runtime."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
import math
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from .domain import stamp
from .forward_view import forward_document
from .practice_records import RUN, artifact, run_paths, retained_runs, review_runs

ROOT = Path(__file__).resolve().parents[1]


def recorded_history(root, records, account_id, *, selected=None, current=None):
    """Read-only account projection; never alters run evidence or risk state."""
    trades, events, included, unresolved = [], [], [], []
    identities = set()
    for record in records:
        if (record['plan']['policy']['account_id'] != account_id or record['mode'] != 'execute'
                or (selected is not None and record['run_id'] != selected)):
            continue
        run_id = record['run_id']; included.append(run_id)
        value = record
        if current is not None and current[0] == run_id:
            value = current[1]
        elif not (root/run_id/'FINAL.json').exists() and (root/run_id/'status.json').exists():
            value = artifact(root/run_id, 'status.json')
        resolution = record.get('resolution') if record.get('resolution_verified') else None
        manual = resolution is not None and resolution.get('status') in ('manual_trade_reconciled', 'interrupted_trade_reconciled')
        if record['status'] == 'review_required' and resolution is None:
            unresolved.append(run_id)
        source_trades = [resolution['outcome']['trade']] if manual else value.get('trades', [])
        for index, trade in enumerate(source_trades):
            if trade.get('source') != 'broker' or not trade.get('closed'):
                continue
            # One projection of each run; a resolved trade replaces its stale
            # original outcome rather than appending a duplicate.
            identity = (run_id, trade.get('candidate_id'), trade.get('opened'), trade['closed'])
            if identity in identities:
                raise ValueError('Duplicate retained trade identity')
            identities.add(identity)
            if any(type(trade.get(k)) not in (int, float) or not math.isfinite(trade[k])
                   for k in ('net', 'fees')):
                raise ValueError('Invalid retained trade totals')
            trades.append({**trade, 'run_id': run_id, 'ledger_id': f'{run_id}:{index}',
                           'classification': ('interrupted_management' if manual and resolution['status'] == 'interrupted_trade_reconciled'
                                              else 'manual_intervention' if manual else 'automated'),
                           'strategy_performance_eligible': not manual})
        events.extend({**event, 'run_id': run_id} for event in value.get('events', []))
        if manual:
            events.append({'at': resolution['created_at'], 'event': resolution['status'],
                           'run_id': run_id, 'reason': 'Broker fills and balance verified; interrupted/manual management excluded from strategy performance.'})
        elif resolution is not None and resolution.get('status') == 'rejected_entry_reconciled':
            events.append({'at': resolution['created_at'], 'event': 'rejected_entry_reconciled',
                           'run_id': run_id, 'reason': 'Rejected with no fills; balance unchanged; attempt counted.'})
    trades.sort(key=lambda trade: (stamp(trade['closed']), trade['ledger_id']))
    events.sort(key=lambda event: stamp(event['at']))
    net = 0.; equity = []
    if trades:
        equity.append({'at': min(trade['opened'] for trade in trades), 'net': 0.})
    for trade in trades:
        net = round(net+trade['net'], 2)
        equity.append({'at': trade['closed'], 'net': net})
    return {'trades': trades, 'equity': equity, 'events': events[-100:],
            'totals': {'closed_net': net, 'fees': round(sum(t['fees'] for t in trades), 2),
                       'trades': len(trades), 'wins': sum(t['net'] > 0 for t in trades),
                       'losses': sum(t['net'] < 0 for t in trades)},
            'scope': 'run' if selected else 'account', 'run_count': len(included),
            'unresolved_runs': unresolved, 'account_id': account_id,
            'basis': 'Recorded Practice execution history; previews and paper excluded'}


def practice_document(root, selected=None, now=None):
    root = Path(root).resolve()
    now = now or datetime.now(timezone.utc)
    if selected and not RUN.fullmatch(selected):
        raise ValueError('Invalid Practice run identity')
    paths = run_paths(root)
    # Risk/restart performs the full raw-receipt audit; the UI verifies the
    # small journal/final envelope without rereading every tick on each poll.
    records = retained_runs(root, verify_receipts=False)
    def summary_outcome(record):
        resolution = record.get('resolution') if record.get('resolution_verified') else None
        if resolution and resolution.get('status') == 'manual_trade_reconciled':
            return [resolution['outcome']['trade']], resolution['outcome']['trade']['net']
        return record.get('trades', []), record.get('metrics', {}).get('closed_net')

    summaries = [{'run_id': r['run_id'], 'status': r['status'], 'at': r['at'],
                  'trades': len(summary_outcome(r)[0]), 'net': summary_outcome(r)[1],
                  'candidate_id': r['plan']['policy']['candidate_id'], 'mode': r['mode']} for r in records]
    doc = {'schema_version': 1, 'mode': 'PRACTICE', 'status': 'not_started',
           'snapshot_at': None, 'age_seconds': None, 'run_id': None, 'orders_enabled': False,
           'phase': 'awaiting_local_preview', 'reason': None, 'account': None,
           'contract_id': None, 'prices': None, 'position': None, 'orders': [],
           'metrics': {}, 'trades': [], 'equity': [], 'events': [],
           'runs': list(reversed(summaries)), 'learning': review_runs(records),
           'limitations': ['Actual Practice observations appear after a local authenticated preview.',
                           'Paper candidate performance is a separate experiment, not this account.']}
    if not paths:
        if selected:
            raise ValueError('Practice run not found')
        return doc
    path = next((p for p in paths if p.name == selected), None) if selected else paths[-1]
    if path is None:
        raise ValueError('Practice run not found')
    file = 'FINAL.json' if (path/'FINAL.json').exists() else 'status.json'
    if not (path/file).exists():
        doc.update(run_id=path.name, phase='setup', status='review_required',
                   reason='Run has no status snapshot; inspect its local setup evidence.')
        return doc
    value = artifact(path, file)
    # Whitelist the workspace boundary; never forward raw journals or manifests.
    for key in ('status', 'snapshot_at', 'run_id', 'orders_enabled', 'phase', 'reason',
                'account', 'contract_id', 'candidate_id', 'prices', 'position', 'orders',
                'metrics', 'trades', 'equity', 'events', 'limitations', 'account_read_at', 'feed_fault', 'warmup',
                'candidates', 'candidate_owner', 'warm_start'):
        if key in value:
            doc[key] = value[key]
    age = (now - stamp(doc['snapshot_at'])).total_seconds()
    doc['age_seconds'] = round(max(0, age), 1)
    if age < -1 or (file != 'FINAL.json' and age > 10):
        doc.update(status='stale', orders_enabled=False,
                   reason='Practice snapshots stopped updating; current broker exposure is unknown.')
    if file == 'FINAL.json':
        doc['orders_enabled'] = False
    doc['is_final'] = file == 'FINAL.json'
    doc['reconciled_flat'] = doc['is_final'] and value.get('reconciled_flat') is True
    account_age = (now - stamp(doc['account_read_at'])).total_seconds() if doc.get('account_read_at') else None
    doc['account_snapshot_fresh'] = (not doc['is_final'] and account_age is not None and
                                     0 <= account_age <= 2 and doc['status'] in ('preview', 'running'))
    doc['mode'] = 'PRACTICE PREVIEW' if records[paths.index(path)]['mode'] == 'preview' else 'PRACTICE'
    account_id = records[paths.index(path)]['plan']['policy']['account_id']
    history = recorded_history(root, records, account_id, selected=selected, current=(path.name, value))
    doc['history'] = {k: v for k, v in history.items() if k not in ('trades', 'equity', 'events', 'totals')}
    if not selected or history['trades']:
        doc['trades'] = history['trades']
        doc['metrics'] = {**doc['metrics'], **history['totals']}
        doc['equity'] = history['equity']
        doc['equity_basis'] = 'closed_trade_net'
        doc['events'] = history['events']
    doc['learning'] = review_runs([r for r in records if r['plan']['policy']['account_id'] == account_id
                                      and (not selected or r['run_id'] == selected)])
    return doc


def make_handler(root=ROOT):
    root = Path(root)
    from .orderflow_service import WorkspaceRepository
    workspace = WorkspaceRepository(root/'reports')
    assets = {'/': ('practice-desk.html', 'text/html'),
              '/practice-desk.html': ('practice-desk.html', 'text/html'),
              '/practice-desk.js': ('practice-desk.js', 'text/javascript'),
              '/practice-desk.css': ('practice-desk.css', 'text/css'),
              '/orderflow-workspace.html': ('orderflow-workspace.html', 'text/html'),
              '/orderflow-workspace.js': ('orderflow-workspace.js', 'text/javascript'),
              '/orderflow-workspace.css': ('orderflow-workspace.css', 'text/css'),
              '/chart-tools.js': ('chart-tools.js', 'text/javascript'),
              '/chart-indicators.js': ('chart-indicators.js', 'text/javascript'),
              '/vendor/lightweight-charts.js': ('vendor/lightweight-charts.js', 'text/javascript')}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, value, mime='application/json'):
            data = json.dumps(value, allow_nan=False).encode() if mime == 'application/json' else value
            self.send_response(status)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            self.send(403, {'error': 'Practice workspace is read-only'})

        do_PUT = do_DELETE = do_PATCH = do_POST

        def do_GET(self):
            if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
                self.send(403, {'error': 'Local host required'})
                return
            parsed = urlsplit(self.path)
            try:
                if parsed.path in assets:
                    name, mime = assets[parsed.path]
                    self.send(200, (root/'dist'/name).read_bytes(), mime)
                elif parsed.path == '/api/practice-desk':
                    self.send(200, practice_document(root/'reports'/'practice-runs', parse_qs(parsed.query).get('run', [None])[0]))
                elif parsed.path == '/api/forward-paper':
                    self.send(200, forward_document(root/'reports'))
                elif parsed.path == '/api/orderflow-workspace':
                    self.send(200, workspace.document(parse_qs(parsed.query).get('run', [None])[0]))
                else:
                    self.send(404, {'error': 'Not found'})
            except (OSError, ValueError, KeyError, TypeError):
                self.send(503, {'error': 'Evidence unavailable or failed integrity checks'})
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18769)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), make_handler()) as server:
        print(f'Practice desk: http://127.0.0.1:{args.port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
