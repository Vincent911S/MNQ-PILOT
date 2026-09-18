import argparse,json,csv,sqlite3
from contextlib import closing
from pathlib import Path
from .domain import Config
from .engine import Engine
from .journal import Journal
from .feeds import read_events,write_demo
from .market_data import TradeEvent
from .market_state import ReplayContinuity,reset_market
from .replay_bundle import read_bundle,replay_bundle
from .recording import FIELDS,recording_groups,recording_rows
from .recording_audit import AuditLimits,RecordingAuditError,audit_recording
from .projectx import ProjectX
from .research import train_candidate
from .sessions import paper_config,PRESETS,STRATEGIES

def main():
    p=argparse.ArgumentParser(description='MNQ Pilot local research tools')
    sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('replay');r.add_argument('csv');r.add_argument('--database',default='data/replay.sqlite');r.add_argument('--synthetic',action='store_true')
    r.add_argument('--session',choices=PRESETS,default='ny');r.add_argument('--strategy',choices=STRATEGIES,default='continuation')
    t=sub.add_parser('train');t.add_argument('--database',default='data/replay.sqlite');t.add_argument('--output',default='data/candidate-model.json')
    d=sub.add_parser('demo-data');d.add_argument('--output',default='data/synthetic-demo.csv')
    sub.add_parser('preflight')
    x=sub.add_parser('export-ticks');x.add_argument('--database',default='data/shadow.sqlite');x.add_argument('--output',default='data/recorded-ticks.csv')
    x.add_argument('--contract',help='Exact recorded contract ID; required for journals containing multiple identities')
    b=sub.add_parser('replay-bundle');b.add_argument('bundle');b.add_argument('--output',help='New report JSON path; existing files are never overwritten')
    a=sub.add_parser('audit-recording');a.add_argument('--database',required=True);a.add_argument('--output',help='New report JSON path; existing files are never overwritten')
    a.add_argument('--max-rows',type=int,default=2_000_000)
    args=p.parse_args()
    if args.command=='audit-recording':
        try:result=audit_recording(args.database,AuditLimits(max_rows=args.max_rows))
        except (RecordingAuditError,ValueError) as exc:raise SystemExit(str(exc)) from None
        if args.output:
            try:
                with Path(args.output).open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
            except FileExistsError:raise SystemExit('Output path already exists') from None
        print(json.dumps(result,indent=2,allow_nan=False))
        return
    Path('data').mkdir(exist_ok=True)
    if args.command=='replay-bundle':
        result=replay_bundle(read_bundle(args.bundle))
        if args.output:
            with Path(args.output).open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
        print(json.dumps({k:v for k,v in result.items() if k!='outcome'},indent=2))
        if not result['parity']:raise SystemExit('Replay outcome differs from captured outcome')
    elif args.command=='demo-data':write_demo(args.output);print(args.output)
    elif args.command=='preflight':
        api=ProjectX();accounts=api.accounts();contract=api.select_mnq()
        print(json.dumps({'orders_enabled':False,'accounts':[{k:a.get(k) for k in ['id','name','simulated','canTrade','balance']} for a in accounts],'mnq_contract':contract},indent=2))
    elif args.command=='replay':
        if Path(args.database).exists():raise SystemExit('Use a new database path for each replay to avoid mixing runs')
        cfg=paper_config(Config.load(Path('config.json')),args.session,args.strategy)
        with closing(Journal(args.database)) as j:
            e=Engine(cfg,j,'demo' if args.synthetic else 'replay');e.armed=True
            count=0;last=None;gaps=0;continuity=ReplayContinuity(cfg.stale_seconds)
            for row in read_events(args.csv):
                if continuity.observe(row):
                    gaps+=1;e.cancel_pending('Recording gap; rewarming indicators')
                    if e.position:e.position['data_gap']=True
                    reset_market(e)
                last=row.to_print() if isinstance(row,TradeEvent) else row
                e.on_print(last);count+=1
            if last and e.position:e.close_all(last.price,last.timestamp,'End of replay')
            trades=j.trades();net=sum(t['net'] for t in trades)
            print(json.dumps({'prints':count,'trades':len(trades),'net':round(net,2),'ending_balance':e.balance,'loss_floor':e.floor,
                  'source':e.source,'gap_resets':gaps,'warning':'CSV lacks historical context and controls; this is not live-session parity'},indent=2))
    elif args.command=='train':
        with closing(Journal(args.database)) as j:print(json.dumps(train_candidate(j.trades(),args.output),indent=2))
    elif args.command=='export-ticks':
        source=Path(args.database).resolve()
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('BEGIN')
            groups=recording_groups(db)
            if args.contract is None and len(groups)>1:raise SystemExit('Multiple recording identities; specify --contract or use the dashboard split export')
            contract=args.contract if args.contract is not None else groups[0]
            if contract not in groups:raise SystemExit('Requested contract is absent from this journal')
            with open(args.output,'x',newline='',encoding='utf-8') as f:
                w=csv.writer(f);w.writerow(['timestamp','price','volume','side',*FIELDS])
                w.writerows(recording_rows(db,contract))
        print(args.output)

if __name__=='__main__':main()
