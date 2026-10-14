"""Optional causal Kronos/Qwen handoff and retained Nautilus shadow decisions."""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import subprocess
import sys
import uuid

from .combined_forecast import prepare_context
from .combined_policy import METHOD, VARIANTS, decide, risk_limits
from .learned_data import write_json, sha256_file, utc
from .research_team import atomic_status


def preflight(root):
    """Run in optional environment; retain every failure, never weaken OS policy."""
    root=Path(root);folder=root/'reports'/'combined-shadow';folder.mkdir(parents=True,exist_ok=True)
    out=folder/('preflight-'+uuid.uuid4().hex+'.json')
    result={'at':datetime.now(timezone.utc).isoformat(),'orders_enabled':False,'method':METHOD,
            'python':sys.version.split()[0],'status':'blocked'}
    try:
        from .combined_native import native_preflight
        native_preflight()
        from .kronos_research import verify_assets
        verify_assets(root/'.venv-learned'/'kronos-assets')
        result.update(status='ready',reason=None)
    except Exception as exc:
        result.update(reason=type(exc).__name__,detail=str(exc)[:500])
    write_json(out,result);atomic_status(folder/'status.json',result)
    return result


class CombinedShadow:
    """Preparation is on reader; bounded inference and decisions on its one worker.

    No native orders are submitted here. Frozen forward decisions are evaluated
    on subsequent retained quotes by the separate native replay command.
    """
    def __init__(self,root, *, on_result=None, continuation=None, observe_from=None):
        self.on_result = on_result
        self.continuation = continuation
        self.source_identity = None
        self.root=Path(root);self.folder=self.root/'reports'/'combined-shadow'
        self.folder.mkdir(parents=True,exist_ok=True)
        self.run=self.folder/('combined-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
        self.run.mkdir()
        write_json(self.run/'plan.json',{'method':METHOD,'orders_enabled':False,'variants':VARIANTS,
            'risk_limits':risk_limits(),'code':{p.name:sha256_file(p) for p in sorted(Path(__file__).parent.glob('*.py'))},
            'evaluation':'forward_decisions_then_later_quote_replay_not_live_broker_fills',
            'empty_run_continuation':continuation,
            'live_observe_from':observe_from})

    def prepare(self,packet,document,capture,now):
        identity = tuple(document['source'][k] for k in ('run_id','contract_id','connection_id'))
        if self.source_identity is not None and identity != self.source_identity:
            raise ValueError('New source requires a new explicitly started combined experiment')
        self.source_identity = identity
        packet=copy.deepcopy(packet);identity=uuid.uuid4().hex
        folder=self.run/identity;folder.mkdir()
        packet['combined_id']=identity
        packet['source_hashes'][str((self.run/'plan.json').resolve())]=sha256_file(self.run/'plan.json')
        if self.continuation:
            if packet['contract_id'] != self.continuation['contract_id']:
                raise ValueError('Continuation contract changed')
            packet['source_hashes'].update(self.continuation['source_hashes'])
        try:
            context,hashes=prepare_context(document,capture,now)
            source={'context':context,'contract_id':packet['contract_id'],
                    'source':document['source'],'input_as_of':document['as_of']}
            write_json(folder/'input.json',source)
            packet['source_hashes'].update(hashes)
            packet['source_hashes'][str((folder/'input.json').resolve())]=sha256_file(folder/'input.json')
            packet['kronos']={'status':'pending','context_bars':len(context)}
            from .market import Market, Bar
            observed = Market()
            observed.bars.extend(Bar(**{k: r[k] for k in ('timestamp','open','high','low','close','volume')}) for r in context)
            packet['combined_features'] = {'atr': {'status':'ready', 'value':observed.atr, 'units':'points',
                'basis':'shared_Market_atr_completed_history_bridge_and_capture', 'context_bars':len(context)}}
        except (ValueError,KeyError,TypeError,OSError) as exc:
            packet['kronos']={'status':'blocked','reason':str(exc)[:100]}
            write_json(folder/'blocked.json',{'status':'blocked','reason':packet['kronos']['reason'],'orders_enabled':False})
        packet['nautilus']={'status':'awaiting_future_quote_replay','orders_enabled':False}
        return packet

    def forecast(self,packet):
        from .combined_discovery import discover
        discover(self.root)  # One public feed/day, only on the slow serial worker.
        folder=self.run/packet['combined_id']
        if packet['kronos']['status']=='blocked':return packet
        output=folder/'forecast.json'
        python=self.root/('.venv-learned/Scripts/python.exe' if sys.platform=='win32' else '.venv-learned/bin/python')
        command=[str(python),'-B','-m','pilot.combined_forecast','--input',str(folder/'input.json'),
                 '--output',str(output),'--assets',str(self.root/'.venv-learned/kronos-assets')]
        # Whole child includes asset loading and inference. Timeout kills only this
        # research child; it never touches collector, Ollama or broker processes.
        with (folder/'forecast-process.log').open('xb') as log:
            try:
                subprocess.run(command,cwd=self.root,stdout=log,stderr=log,timeout=90,check=True,
                               creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                result=json.loads(output.read_text(encoding='utf-8'))
                packet['kronos']={'status':result['status'],'mean_predicted_close':statistics.mean(p[-1] for p in result['paths']),
                    'last_close':result['last_close'],'paths':result['paths'],'horizon_minutes':5,
                    'available_at':result['available_at'],'basis':'uncalibrated_frozen_forecast_not_profit_odds'}
                packet['source_hashes'][str(output.resolve())]=sha256_file(output)
                packet['evidence_ids'].append('kronos')
            except (subprocess.SubprocessError,OSError,ValueError,KeyError) as exc:
                packet['kronos']={'status':'failed','reason':type(exc).__name__}
                write_json(folder/'forecast-failure.json',{'status':'failed','reason':type(exc).__name__,'orders_enabled':False})
        return packet

    def finish(self,packet,team_run):
        folder=self.run/packet['combined_id'];at=datetime.now(timezone.utc)
        status=json.loads((team_run/'status.json').read_text(encoding='utf-8'))
        plan=json.loads((self.run/'plan.json').read_text(encoding='utf-8'))
        if any(sha256_file(Path(__file__).with_name(n))!=h for n,h in plan['code'].items()):
            raise ValueError('Combined research code changed during cycle')
        forecast=json.loads((folder/'forecast.json').read_text()) if (folder/'forecast.json').exists() else {'status':'unavailable'}
        manager=status.get('proposal') if status.get('status')=='completed' else None
        decisions=[decide(packet,forecast,manager or {},at,v) for v in VARIANTS]
        # No classifier approval without a complete same-packet Qwen cycle.
        if status.get('status')!='completed':
            decisions=[{**d,'status':'rejected','reason':'QWEN_CYCLE_INCOMPLETE'} for d in decisions]
        result={'method':METHOD,'status':'decisions_recorded','orders_enabled':False,
            'at':at.isoformat(),'run_id':self.run.name,'cycle_id':packet['combined_id'],
            'team_run':team_run.name,'team_status_sha256':sha256_file(team_run/'status.json'),
            'packet_sha256':sha256_file(team_run/'packet.json'),'decisions':decisions,
            'kronos':packet['kronos'],'nautilus':{'status':'awaiting_future_quote_replay'},
            'contract_id':packet['contract_id'],'source':packet['market']['source']}
        write_json(folder/'decisions.json',result)
        atomic_status(self.folder/'status.json',result)
        if self.on_result:
            self.on_result(copy.deepcopy(result), folder/'decisions.json')


def status_document(root):
    path=Path(root)/'reports'/'combined-shadow'/'status.json'
    if not path.exists():return {'status':'not_started','orders_enabled':False}
    from .research_team_evidence import read_json
    try:
        value,_=read_json(path,32000)
        if value.get('orders_enabled') is not False or value.get('method')!=METHOD:raise ValueError('Invalid shadow state')
        from .combined_discovery import queue_status
        live_path = path.parent/value.get('run_id','')/'live-simulation.json'
        if live_path.parent.parent == path.parent and live_path.exists():
            live,_ = read_json(live_path, 2*1024*1024)
            if live.get('run_id') == value.get('run_id') and live.get('orders_enabled') is False:
                value['nautilus'] = live
        return {**value,'research_queue':queue_status(root)}
    except (ValueError,OSError,TypeError):return {'status':'invalid','orders_enabled':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--preflight',action='store_true',required=True)
    p.parse_args();result=preflight(Path(__file__).resolve().parents[1]);print(json.dumps(result,indent=2))
    return 0 if result['status']=='ready' else 2


if __name__=='__main__':raise SystemExit(main())
