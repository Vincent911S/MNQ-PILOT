"""Local read-only Practice workspace. No credentials, broker or application runtime."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from .domain import stamp
from .forward_view import forward_document
from .practice_records import RUN, artifact, run_paths, retained_runs, review_runs

ROOT = Path(__file__).resolve().parents[1]


def practice_document(root, selected=None, now=None):
    root = Path(root).resolve()
    now = now or datetime.now(timezone.utc)
    if selected and not RUN.fullmatch(selected):
        raise ValueError('Invalid Practice run identity')
    paths = run_paths(root)
    # Risk/restart performs the full raw-receipt audit; the UI verifies the
    # small journal/final envelope without rereading every tick on each poll.
    records = retained_runs(root, verify_receipts=False)
    summaries = [{'run_id': r['run_id'], 'status': r['status'], 'at': r['at'],
                  'trades': len(r.get('trades', [])), 'net': r.get('metrics', {}).get('closed_net'),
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
    return doc


def make_handler(root=ROOT):
    root = Path(root)
    assets = {'/': ('practice-desk.html', 'text/html'),
              '/practice-desk.html': ('practice-desk.html', 'text/html'),
              '/practice-desk.js': ('practice-desk.js', 'text/javascript'),
              '/practice-desk.css': ('practice-desk.css', 'text/css')}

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
