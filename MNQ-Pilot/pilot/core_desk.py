"""Read-only Core evidence desk; no app runtime, credentials or broker access."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re
from urllib.parse import urlsplit, parse_qs
from .research_team_evidence import read_json
from .learned_data import utc

ROOT=Path(__file__).resolve().parents[1]
RUN=re.compile(r'core-\d{8}T\d{6}Z-[a-f0-9]{8}')

def document(root=ROOT, selected=None):
    folder=Path(root)/'reports/core-shadow'
    runs=sorted((p.name for p in folder.glob('core-*') if p.is_dir() and RUN.fullmatch(p.name)),reverse=True)
    if selected is None:selected=runs[0] if runs else None
    if selected is None:return {'runs':[], 'selected':None, 'state':'NO_EVIDENCE'}
    if not RUN.fullmatch(selected) or selected not in runs:raise ValueError('Unknown Core run')
    path=folder/selected
    plan,_=read_json(path/'plan.json')
    final=(path/'FINAL.json').exists()
    status,_=read_json(path/('FINAL.json' if final else 'status.json'),2*1024*1024)
    if status.get('method')!='core-momentum-v1' or status.get('orders_enabled') is not False:
        raise ValueError('Invalid Core evidence')
    age=max(0,(datetime.now(timezone.utc)-utc(status['updated_at'])).total_seconds())
    state='STOPPED' if final else 'STALE' if age>10 else 'RUNNING'
    return {'runs':runs,'selected':selected,'state':state,'age_seconds':round(age,1),
            'mode':plan['mode'],'limits':plan['limits'],'evidence':status}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=18773)
    args=parser.parse_args()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):self.send_error(405)
        def do_GET(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{args.port}',f'localhost:{args.port}'):
                self.send_error(403);return
            url=urlsplit(self.path)
            try:
                if url.path=='/' and not url.query:
                    body=(ROOT/'dist/core.html').read_bytes();mime='text/html; charset=utf-8'
                elif url.path=='/api/core':
                    query=parse_qs(url.query,strict_parsing=True)
                    if set(query)-{'run'} or any(len(v)!=1 for v in query.values()):raise ValueError('Query')
                    body=json.dumps(document(selected=query.get('run',[None])[0]),allow_nan=False).encode();mime='application/json'
                else:self.send_error(404);return
            except (ValueError,OSError,KeyError,TypeError):
                self.send_error(503,'Core evidence unavailable');return
            self.send_response(200);self.send_header('Content-Type',mime)
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print(f'Core read-only desk: http://127.0.0.1:{args.port}/',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass

if __name__=='__main__':main()
