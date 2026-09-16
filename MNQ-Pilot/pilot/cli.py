import argparse,json,csv
from pathlib import Path
from .domain import Config
from .engine import Engine
from .journal import Journal
from .feeds import read_csv,write_demo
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
    args=p.parse_args();Path('data').mkdir(exist_ok=True)
    if args.command=='demo-data':write_demo(args.output);print(args.output)
    elif args.command=='preflight':
        api=ProjectX();accounts=api.accounts();contract=api.select_mnq()
        print(json.dumps({'orders_enabled':False,'accounts':[{k:a.get(k) for k in ['id','name','simulated','canTrade','balance']} for a in accounts],'mnq_contract':contract},indent=2))
    elif args.command=='replay':
        if Path(args.database).exists():raise SystemExit('Use a new database path for each replay to avoid mixing runs')
        cfg=paper_config(Config.load(Path('config.json')),args.session,args.strategy);j=Journal(args.database);e=Engine(cfg,j,'demo' if args.synthetic else 'replay');e.armed=True
        count=0;last=None
        for last in read_csv(args.csv):e.on_print(last);count+=1
        if last and e.position:e.close_all(last.price,last.timestamp,'End of replay')
        trades=j.trades();net=sum(t['net'] for t in trades)
        print(json.dumps({'prints':count,'trades':len(trades),'net':round(net,2),'ending_balance':e.balance,'loss_floor':e.floor,
              'source':e.source,'warning':'Paper fills are approximations, not proof of a trading edge'},indent=2))
    elif args.command=='train':print(json.dumps(train_candidate(Journal(args.database).trades(),args.output),indent=2))
    elif args.command=='export-ticks':
        j=Journal(args.database)
        with open(args.output,'w',newline='') as f:
            w=csv.writer(f);w.writerow(['timestamp','price','volume','side'])
            for row in j.db.execute('SELECT timestamp,price,volume,side FROM prints ORDER BY id'):w.writerow(row)
        print(args.output)

if __name__=='__main__':main()
