"""Background backtests, immutable dataset copies and saved reproducible reports."""
import csv,json,os,re,sqlite3,threading,uuid
from contextlib import closing
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
from .historical import inspect_dataset,download_bars,MAX_ROWS
from .backtest import run_backtest,MODELS
from .domain import Config
from .sessions import paper_config
from .projectx import ProjectX
from .research import train_candidate
from .scalps import PROFILES
from .diagnostics import trade_diagnostics
from .recording import FIELDS,recording_groups,recording_rows

def write_json(path,payload):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(payload,indent=2,allow_nan=False),encoding='utf-8');temp.replace(path)

class BacktestJobs:
    def __init__(self,root):
        self.root=Path(root);self.folder=self.root/'data'/'backtests';self.folder.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.thread=None;self.cancel=threading.Event()
        self.job={'status':'idle','progress':0,'message':'Choose a dataset to begin'}

    def snapshot(self):
        with self.lock:
            datasets=[json.loads(p.read_text()) for p in sorted(self.folder.glob('*.dataset.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:30]]
            reports=[json.loads(p.read_text()) for p in sorted(self.folder.glob('*.summary.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:30]]
            return {'job':dict(self.job),'datasets':datasets,'reports':reports,
                    'candidate_available':(self.root/'data'/'candidate-model.json').exists(),
                    'api_available':bool(os.environ.get('TOPSTEPX_USERNAME') and os.environ.get('TOPSTEPX_API_KEY'))}

    def progress(self,fraction,message):
        with self.lock:self.job.update(progress=min(1,max(0,fraction)),message=message)

    def start(self,kind,work):
        with self.lock:
            if self.thread and self.thread.is_alive():raise ValueError('A backtest task is already running')
            self.cancel=threading.Event();self.job={'status':'running','kind':kind,'progress':0,'message':'Starting…'}
            def run():
                try:
                    result=work()
                    if self.cancel.is_set():raise InterruptedError('Cancelled')
                    with self.lock:self.job.update({'status':'complete','progress':1,'message':'Complete',**result})
                except InterruptedError:
                    with self.lock:self.job.update(status='cancelled',message='Cancelled. Any already completed files remain available.')
                except (ValueError,KeyError,TypeError) as error:
                    with self.lock:self.job.update(status='failed',message=str(error))
                except Exception as error:
                    from .projectx import ProjectXError
                    message=str(error) if isinstance(error,ProjectXError) else 'Task failed. Check the input file, local disk space, and API connection.'
                    with self.lock:self.job.update(status='failed',message=message)
            self.thread=threading.Thread(target=run,daemon=True);self.thread.start()

    def identity(self,value):
        if not isinstance(value,str) or not re.fullmatch(r'[0-9a-f]{32}',value):raise ValueError('Invalid saved item ID')
        return value

    def dataset(self,identity):
        identity=self.identity(identity);path=self.folder/f'{identity}.dataset.json'
        if not path.exists():raise ValueError('Dataset not found')
        return json.loads(path.read_text()),self.folder/f'{identity}.csv'

    def report(self,identity):
        path=self.folder/f'{self.identity(identity)}.report.json'
        if not path.exists():raise ValueError('Report not found')
        report=json.loads(path.read_text())
        for result in report['results']:
            if 'diagnostics' not in result:
                result['diagnostics']=trade_diagnostics(result['trades'],result['decisions'],result['settings'])
        return report

    def store_dataset(self,path,metadata,label,extra=None):
        if self.cancel.is_set():raise InterruptedError('Cancelled')
        identity=uuid.uuid4().hex;path.replace(self.folder/f'{identity}.csv')
        metadata={**metadata,**(extra or {}),'id':identity,'label':label[:100],'created':datetime.now(timezone.utc).isoformat()}
        write_json(self.folder/f'{identity}.dataset.json',metadata)
        return {'dataset_id':identity}

    def import_csv(self,body):
        kind=body.get('kind');content=body.get('csv');label=body.get('name','Imported CSV')
        if kind not in ('ticks','bars') or not isinstance(content,str) or not isinstance(label,str):raise ValueError('Select tick or one-minute bar CSV')
        if not 0<len(content.encode('utf-8'))<=25*1024*1024:raise ValueError('Import supports CSV files up to 25 MB')
        def work():
            path=self.folder/f'{uuid.uuid4().hex}.importing'
            try:
                path.write_text(content,encoding='utf-8')
                return self.store_dataset(path,inspect_dataset(path,kind),Path(label).name,{'origin':'imported CSV','synthetic':False})
            finally:path.unlink(missing_ok=True)
        self.start('import',work)

    def recorded(self,independent=False):
        source=self.root/'data'/('shadow-independent.sqlite' if independent else 'shadow.sqlite')
        if not source.exists():raise ValueError('No recorded ticks on this device. Import a tick CSV exported from your Windows PC.')
        def work():
            path=self.folder/f'{uuid.uuid4().hex}.importing'
            try:
                identities=[]
                with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                    db.execute('BEGIN')  # One consistent snapshot across all contract exports.
                    if db.execute('SELECT COUNT(*) FROM prints').fetchone()[0]>MAX_ROWS:
                        raise ValueError('Recording exceeds 2 million rows; export a smaller date range')
                    for contract_id in recording_groups(db):
                        with open(path,'w',newline='',encoding='utf-8') as f:
                            w=csv.writer(f);w.writerow(['timestamp','price','volume','side',*FIELDS])
                            for i,row in enumerate(recording_rows(db,contract_id)):
                                if i%1000==0 and self.cancel.is_set():raise InterruptedError('Cancelled')
                                w.writerow(row)
                        label=f'Recorded ticks · {contract_id or "unknown legacy contract"}'
                        result=self.store_dataset(path,inspect_dataset(path,'ticks'),label,{'origin':'local recorder','synthetic':False})
                        identities.append(result['dataset_id'])
                if not identities:raise ValueError('Recording contains no rows')
                return {'dataset_id':identities[0],'dataset_ids':identities}
            finally:path.unlink(missing_ok=True)
        self.start('recording',work)

    def download(self,body):
        start,end=body.get('start'),body.get('end')
        if not isinstance(start,str) or not isinstance(end,str):raise ValueError('Select start and end dates')
        if not os.environ.get('TOPSTEPX_API_KEY'):raise ValueError('Restart using Connect-Topstep-Data to sign in before downloading history')
        def work():
            path=self.folder/f'{uuid.uuid4().hex}.downloading'
            try:
                client=ProjectX();contract=client.select_mnq()
                metadata=download_bars(client,contract,start,end,path,self.cancel,self.progress)
                return self.store_dataset(path,metadata,f'{contract["name"]} · {start[:10]} to {end[:10]}',
                    {'origin':'ProjectX history','synthetic':False,'contract':{'id':contract['id'],'name':contract['name']},
                     'requested_start':start,'requested_end':end})
            finally:path.unlink(missing_ok=True)
        self.start('download',work)

    def run(self,body,base_config):
        metadata,path=self.dataset(body.get('dataset'))
        selection=body.get('model','compare');session=body.get('session','all')
        profile=body.get('profile','baseline')
        profiles=list(PROFILES) if profile=='compare_profiles' else [profile]
        if any(p not in PROFILES for p in profiles):raise ValueError('Unknown research profile')
        keys=['ema','breakout','reclaim','scalps'] if selection=='compare' else [selection]
        if any(k not in MODELS for k in keys):raise ValueError('Unknown strategy selection')
        if metadata['kind']=='bars' and any(k in ('mixed','continuation') for k in keys):raise ValueError('Continuation comparisons require recorded tick data')
        overrides=body.get('settings',{})
        allowed={'base_trade_risk','max_trades_per_day','commission_rt','slippage_ticks'}
        if not isinstance(overrides,dict) or set(overrides)-allowed:raise ValueError('Unsupported backtest setting')
        cfg=paper_config(Config(**{**asdict(base_config),**overrides}).validate(),session,'scalp')
        use_candidate=body.get('candidate',False)
        if not isinstance(use_candidate,bool):raise ValueError('Invalid model filter option')
        if profiles!=['baseline'] and (use_candidate or any(k in ('continuation','mixed') for k in keys)):
            raise ValueError('Research profiles compare scalp rules only; uncheck the AI filter and select a scalp model')
        candidate=None
        if use_candidate:
            candidate_path=self.root/'data'/'candidate-model.json'
            if not candidate_path.exists():raise ValueError('Train a candidate first; no trained model is installed')
            candidate=json.loads(candidate_path.read_text())
            if candidate.get('strategy_scope') and any(k!=candidate['strategy_scope'] for k in keys):
                raise ValueError('Select the same strategy used to train this candidate; comparison mode uses different strategies')
        def work():
            current=inspect_dataset(path,metadata['kind'])
            if current['sha256']!=metadata['sha256']:raise ValueError('Dataset changed since import; import it again')
            results=[]
            experiments=[(key,p) for key in keys for p in profiles if key!='reclaim' or p in ('baseline','quality') or len(profiles)==1]
            for i,(key,p) in enumerate(experiments):
                callback=lambda fraction,message,i=i:self.progress((i+fraction)/len(experiments),message)
                results.append(run_backtest(path,metadata,cfg,key,self.cancel,callback,candidate,profile=p))
            if self.cancel.is_set():raise InterruptedError('Cancelled')
            identity=uuid.uuid4().hex;created=datetime.now(timezone.utc).isoformat()
            report={'id':identity,'created':created,'version':'0.7.0','dataset':metadata,'results':results,
              'experiment_count':len(experiments),
              'notes':['Every comparison starts with its own fresh paper account and the same dataset/settings.',
                       'Quality and holding-time profiles are unvalidated hypotheses. A profitable result on data used to design them is not out-of-sample evidence.',
                       'Replaying the same data is not additional independent evidence. No strategy is promoted automatically.',
                       'Known gaps reset indicators; gap-affected trades remain included and flagged in the report.',
                       'No trained AI is supplied. Candidate filters are evaluated only on later, non-overlapping dates.',
                       'Download covers one currently active contract; historical availability and missing sessions depend on the provider.']}
            write_json(self.folder/f'{identity}.report.json',report)
            write_json(self.folder/f'{identity}.summary.json',{'id':identity,'created':created,'label':metadata['label'],
                        'models':[r['label'] for r in results],'kind':metadata['kind']})
            return {'report_id':identity}
        self.start('backtest',work)

    def train(self,body):
        report=self.report(body.get('report'));key=body.get('model')
        if report['dataset']['kind']!='ticks':raise ValueError('Candidate training requires tick replay outcomes, not candle approximations')
        result=next((r for r in report['results'] if r['model']==key and r.get('profile','baseline')=='baseline'),None)
        if result is None or result['candidate_filter']:raise ValueError('Choose one unfiltered rules-based result for training')
        def work():
            output=self.root/'data'/'candidate-model.json'
            temp=self.folder/f'{uuid.uuid4().hex}.training'
            try:
                trained=train_candidate(result['trades'],temp)
                if self.cancel.is_set():raise InterruptedError('Cancelled')
                trained['dataset_sha256']=report['dataset']['sha256'];trained['strategy_scope']=key
                write_json(output,trained)
            finally:temp.unlink(missing_ok=True)
            return {'message':'Candidate saved for offline evaluation; live trading is unchanged'}
        self.start('training',work)
