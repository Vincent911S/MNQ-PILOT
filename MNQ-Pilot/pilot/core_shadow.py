"""Single Core strategy, one native shadow account, no AI or broker dependency."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid

from .core_momentum import METHOD, VARIANT, MomentumPolicy, decide
from .combined_native import simulate, native_preflight
from .combined_quotes import quote_observation
from .combined_policy import risk_limits
from .domain import trading_day
from .learned_data import utc, sha256_file, write_json
from .orderflow_service import WorkspaceRepository, record_availability
from .research_team import atomic_status
from .research_team_evidence import read_json

ROOT=Path(__file__).resolve().parents[1]


class CoreSession:
    def __init__(self, run, contract, connection, *, observe_from=None, factory=simulate):
        self.run=Path(run);self.contract=contract;self.connection=connection
        self.observe_from=utc(observe_from.isoformat() if isinstance(observe_from,datetime) else observe_from) if observe_from else None
        self.factory=factory;self.stream=None;self.first_trade=None;self.last_bar=None
        self.last_at=None;self.latest_decision=None;self.decisions=0;self.source=None
        self.closed=False;self.failure=None
        self.log=(self.run/'decisions.jsonl').open('xb')
        self.log_digest=hashlib.sha256()

    def reset(self):
        if self.source is not None:raise ValueError('Core source cannot change')

    def capture(self, engine, row, source):
        if self.closed:return
        if (engine.contract_id,engine.connection_id)!=(self.contract,self.connection):
            raise ValueError('Core identity mismatch')
        if self.source and self.source['run_id']!=source['run_id']:raise ValueError('Core capture changed')
        self.source=dict(source)
        at=record_availability(row)
        if self.last_at and at<self.last_at:raise ValueError('Core receipt time regression')
        self.last_at=at
        if row.get('kind')=='trade' and self.first_trade is None:
            self.first_trade=engine.first.timestamp
        if self.observe_from and at<self.observe_from:return
        if row.get('kind')=='trade' and engine.market.bars:
            bar=engine.market.bars[-1].timestamp
            if bar!=self.last_bar:
                self.last_bar=bar
                decision=decide(engine.market,{**source,'contract_id':self.contract,
                    'connection_id':self.connection},at,first_trade_at=self.first_trade)
                # Catch-up records may warm features but cannot create live entries.
                if self.observe_from and (datetime.now(timezone.utc)-at).total_seconds()>2:
                    decision.update(status='rejected',reason='CATCHUP_NOT_LIVE')
                self.latest_decision=decision;self.decisions+=1
                if self.decisions>1500:raise ValueError('Core decision bound')
                raw=(json.dumps(decision,sort_keys=True,allow_nan=False)+'\n').encode()
                self.log.write(raw);self.log.flush();self.log_digest.update(raw)
                if self.stream:self.stream.add_decisions([decision])
                elif decision['status']=='candidate':
                    # No candidate can survive initialization without a prior quote.
                    raise ValueError('Candidate before native quote initialization')
        elif row.get('kind')=='quote':
            q=quote_observation(row)
            if self.stream:self.stream.push([q])
            elif q.get('kind')!='quote_gap':
                self.stream=self.factory(self.contract,[q],[],VARIANT,streaming=True,decision_method=METHOD)

    def snapshot(self, reason=None):
        now=datetime.now(timezone.utc)
        return {'schema_version':1,'method':METHOD,'run_id':self.run.name,
                'status':'stopped' if self.closed else 'running','reason':reason,
                'updated_at':now.isoformat(),'orders_enabled':False,'practice_activation_allowed':False,
                'evaluation':'live_shadow' if self.observe_from else 'offline_recomputed_not_forward_validation',
                'source':self.source,'last_receipt_at':self.last_at.isoformat() if self.last_at else None,
                'latest_decision':self.latest_decision,'decision_count':self.decisions,
                'decision_sha256':self.log_digest.hexdigest(),'failure':self.failure,
                'account':self.stream.snapshot() if self.stream else None}

    def publish(self):atomic_status(self.run/'status.json',self.snapshot())

    def close(self, reason):
        if self.closed:return
        self.closed=True
        try:
            self.log.flush()
            os.fsync(self.log.fileno())
            doc=self.snapshot(reason)
            atomic_status(self.run/'status.json',doc)
            write_json(self.run/'FINAL.json',doc)
        finally:
            self.log.close()
            if self.stream:self.stream.close()


def run(capture, *, live=False, root=ROOT):
    root=Path(root).resolve();capture=Path(capture).resolve()
    if capture.parent!=root/'reports/orderflow' or not re.fullmatch(r'orderflow-\d{8}T\d{6}Z-[a-f0-9]{8}',capture.name):
        raise ValueError('Explicit local capture required')
    plan,_=read_json(capture/'plan.json');contract,_=read_json(capture/'contract.json')
    if plan.get('mode')!='market_only' or plan.get('broker_orders_enabled') is not False:
        raise ValueError('Market-only source required')
    if live and (capture/'FINAL.json').exists():raise ValueError('Live mode requires an active source')
    if not live:
        from .confluence_pipeline import audit_sources
        audit=audit_sources([capture])
        if audit['source_counts']['accepted']!=1:raise ValueError('Finalized valid capture required')
    native_preflight()
    folder=root/'reports/core-shadow';folder.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc)
    if live:
        # A prior live experiment reserves this session even if it crashed.
        for prior in folder.glob('core-*/plan.json'):
            doc,_=read_json(prior)
            if doc.get('mode')=='live_shadow' and doc.get('session')==trading_day(now):
                raise ValueError('Existing same-session Core experiment requires review; no risk reset')
        # Preserve spent/unresolved same-session combined experiments too.
        for prior in (root/'reports/combined-shadow').glob('combined-*/live-simulation.json'):
            doc,_=read_json(prior,2*1024*1024)
            for result in doc.get('results',[]):
                anchor=result.get('risk_window_start')
                if anchor and trading_day(utc(anchor))==trading_day(now):
                    raise ValueError('Same-session combined simulation requires review before Core launch')
    lock=folder/'live-owner.lock'
    owner=None
    if live:
        owner=lock.open('x');owner.write(now.isoformat());owner.flush()
    session=None
    try:
        output=folder/('core-'+now.strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);output.mkdir()
        code={p.name:sha256_file(p) for p in Path(__file__).parent.glob('*.py')}
        from dataclasses import asdict
        write_json(output/'plan.json',{'schema_version':1,'method':METHOD,
            'mode':'live_shadow' if live else 'offline_recomputed','session':trading_day(now),
            'capture':capture.name,'source_plan_sha256':sha256_file(capture/'plan.json'),
            'policy':asdict(MomentumPolicy()),'limits':risk_limits(),'code':code,
            'orders_enabled':False,'created_at':now.isoformat()})
        session=CoreSession(output,contract['id'],plan['connection_id'],observe_from=now if live else None)
        repo=WorkspaceRepository(root/'reports',receipt_observer=session)
        reason='SOURCE_FINALIZED'
        read_deadline=time.monotonic()+300
        while True:
            document=repo.document(capture.name,now=datetime.now(timezone.utc))
            if document.get('status')=='invalid':raise ValueError('Source integrity rejected')
            source=document.get('source',{})
            session.publish()
            if source.get('integrity')=='finalized_bytes_verified':break
            if not live:
                if time.monotonic()>read_deadline:raise ValueError('Offline read bound exceeded')
                if source.get('complete_read'):raise ValueError('Final source not verified')
                continue
            current=datetime.now(timezone.utc)
            if trading_day(current)!=trading_day(now):reason='SESSION_ROLLOVER';break
            if not source.get('complete_read'):
                if (current-now).total_seconds()>120:
                    reason='INITIAL_READ_BOUND';break
                continue
            if (current-max(session.last_at or now,now)).total_seconds()>10:
                reason='SOURCE_STALE';break
            if current>now+timedelta(minutes=risk_limits()['duration_minutes']+11):
                reason='LIFECYCLE_TIME_BOUND';break
            time.sleep(.2)
        session.close(reason)
        return output
    except KeyboardInterrupt:
        if session:session.close('OPERATOR_STOP')
        raise
    except Exception as exc:
        if session:
            trace=exc.__traceback__
            while trace and trace.tb_next:trace=trace.tb_next
            session.failure={'type':type(exc).__name__,
                'module':Path(trace.tb_frame.f_code.co_filename).name if trace else None,
                'line':trace.tb_lineno if trace else None}
            session.close('CORE_FAULT_'+type(exc).__name__)
        raise
    finally:
        if owner:
            owner.close();lock.unlink()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',required=True,type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--replay',action='store_true');mode.add_argument('--live',action='store_true')
    args=parser.parse_args()
    try:print('Core evidence:',run(args.capture,live=args.live))
    except Exception as exc:print('Core stopped:',type(exc).__name__,'; evidence retained; no orders.');return 1
    return 0


if __name__=='__main__':raise SystemExit(main())
