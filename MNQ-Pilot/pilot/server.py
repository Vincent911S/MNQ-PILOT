from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from datetime import datetime,timezone,timedelta
from dataclasses import asdict
import argparse,json,threading,time,secrets,webbrowser,os,tempfile
from urllib.parse import urlparse,parse_qs
from .domain import Config,stamp
from .engine import Engine
from .market import Market
from .sessions import paper_config, PRESETS, STRATEGIES
from .journal import Journal
from .feeds import demo_prints,read_csv
from .projectx import ProjectX,TradeStream
from .research import train_candidate
from .backtest_jobs import BacktestJobs
from .adaptive import AdaptiveLab,apply_selection
from .market_data import TradeEvent,observed_coverage
from .history_cache import HistoryCache,load_history
from .history_plan import plan_history,BudgetedHistoryClient,HistoryBudgetExceeded
from .coverage_calendar import default_calendar
from .market_state import HistoryCancellation,StreamEvidence,historical_handoff,reset_market
from .replay_bundle import BundleCapture
from .agent_contracts import EvaluationContext
from .agent_interfaces import capture_market_frame
from .visual_runtime import VisualAgentRuntime, visual_code_digest
from .visual_workspace import VisualWorkspaceError, visual_workspace_document

ROOT=Path(__file__).resolve().parent.parent

class App:
    def __init__(self,root=ROOT):
        self.root=root;self.lock=threading.RLock();self.token=secrets.token_urlsafe(32)
        (root/'data').mkdir(exist_ok=True)
        self.cfg=Config.load(root/'config.json');self.journal=Journal(root/'data'/'demo.sqlite')
        self.engine=Engine(self.cfg,self.journal,'demo');self.stop_feed=threading.Event();self.thread=None;self.stream=None
        self.speed=30;self.connection='Offline';self.feed_complete=False;self.last_received=None;self.contract=None
        preferences=json.loads((root/'paper-settings.json').read_text()) if (root/'paper-settings.json').exists() else {}
        self.research_report=None;self.paper_session=preferences.get('session','ny');self.paper_strategy=preferences.get('strategy','scalp')
        paper_config(self.cfg,self.paper_session,self.paper_strategy)
        self.recovery_since=None;self.recovery_prints=0;self.data_note=None
        self.backtests=BacktestJobs(root)
        self.lab=None
        self.adaptive_enabled=preferences.get('adaptive_enabled',True)
        self.bootstrap=False;self.history_status='History not loaded';self.history_buffer=[];self.history_thread=None;self.client=None
        self.history_quality=None;self.last_market_event=None;self.connection_id=None
        self.history_cancel=None;self.history_retry=False;self.receipt_sequence=0;self.gap_open=False;self.last_stream_evidence=None
        self.capture_requested=False;self.replay_capture=None;self.capture_error=None
        self.chart_history=[];self.history_diagnostic=None
        self.visual_code_version=visual_code_digest()
        self.visual_agents=VisualAgentRuntime(root)
        self.visual_observer_fallback=None

    def observe(self,method,*args,**kwargs):
        """Keep the additive observer outside the existing paper failure path."""
        try:return getattr(self.visual_agents,method)(*args,**kwargs)
        except Exception as error:
            self.visual_observer_fallback={
                'kind':type(error).__name__,'reason':'observer_hook_failed'}
            return False

    def trace(self,kind,**payload):
        if self.replay_capture:self.replay_capture.append(kind,**payload)

    def apply_print(self,p,event=None):
        if self.replay_capture:self.replay_capture.printed(p)
        market=self.engine.market
        prior_current=market.current.timestamp if market.current is not None else None
        try:self.engine.on_print(p)
        except Exception:
            if self.replay_capture:self.replay_capture.invalidate('Engine input failed during capture')
            raise
        market=self.engine.market
        completed=(prior_current is not None and market.current is not None and
                   market.current.timestamp!=prior_current and bool(market.bars) and
                   market.bars[-1].timestamp==prior_current)
        if not completed:return
        if event is None:
            # Historical bootstrap intentionally retains plain Prints.  Never
            # attach the newest receipt identity to an older buffered print.
            self.observe('record_missing_provenance',
                chart_bar_anchor=prior_current, source=self.engine.source)
            return
        frame=None
        try:
            evaluated_at=event.received_at
            expires_at=min(event.timestamp,event.received_at)+timedelta(seconds=self.engine.cfg.stale_seconds)
            context=EvaluationContext.for_event(
                event,self.engine.cfg,epoch_id=event.connection_id,
                evaluated_at=evaluated_at,expires_at=expires_at,
                input_basis=('synthetic_trade_replay' if event.provider=='synthetic'
                             else 'observed_trade_prints'),
                config_version='runtime-config-schema-v1',
                code_version=self.visual_code_version)
            frame=capture_market_frame(
                market,event,context,
                paused=self.engine.data_paused or self.stop_feed.is_set())
            self.observe('submit',frame,evaluated_at=evaluated_at)
        except Exception as error:
            self.observe('record_capture_error',
                reason='CAPTURE_ERROR_'+type(error).__name__.upper(),frame=frame)

    def paper_flatten(self,price,ts,reason='Manual flatten'):
        self.trace('flatten',price=price,timestamp=ts.isoformat(),reason=reason)
        self.engine.close_all(price,ts,reason)

    def replay_document(self):
        with self.lock:
            if any(w and w.is_alive() for w in (self.thread,self.history_thread)):
                raise ValueError('Stop the feed and wait for its workers before exporting')
            if not self.replay_capture:raise ValueError(self.capture_error or 'No replay capture; enable it before Connect')
            return self.replay_capture.export()

    def visual_workspace_document(self, requested_run=None):
        """Snapshot runtime identity briefly, then read evidence without App.lock."""
        with self.lock:
            runtime = self.visual_agents.snapshot()
            journal = runtime.get('journal') if isinstance(runtime, dict) else None
            active_run = journal.get('run_file') if isinstance(journal, dict) else None
        return visual_workspace_document(
            self.root, requested_run=requested_run, active_run=active_run,
            runtime=runtime)

    def replace_engine(self,path,cfg,source):
        """Transfer journal ownership only after the replacement is ready."""
        with self.lock:
            journal=Journal(path)
            try:engine=Engine(cfg,journal,source)
            except BaseException:
                journal.close()
                raise
            previous=self.journal
            self.journal=journal;self.engine=engine
            previous.close()

    def close(self):
        """Release a quiescent app's resources, without changing trading state.

        Stop and join feed/history/backtest workers and stop serving HTTP before
        calling this. Feed stop remains separate so the dashboard can still read
        the journal after a feed is stopped. Do not call while a watchdog runs.
        """
        with self.lock:
            workers=(self.thread,self.history_thread,self.backtests.thread)
            if any(worker and worker.is_alive() for worker in workers):
                raise RuntimeError('Stop and join application workers before closing journals')
            self.close_lab()
            self.visual_agents.close()
            self.journal.close()

    def close_lab(self):
        if self.lab:self.lab.close();self.lab=None

    def start_lab(self,history=None):
        self.close_lab()
        if self.adaptive_enabled and self.engine.source=='shadow' and self.contract:
            self.lab=AdaptiveLab(self.root,self.cfg,self.paper_session,self.contract['id'],history)

    def begin_history(self,client,contract):
        if not self.engine.position:
            self.trace('warmup')
            self.engine.armed=False;self.engine.cancel_pending('Historical warmup')
        if self.history_thread and self.history_thread.is_alive():
            self.history_retry=True
            self.history_status='Waiting for the obsolete history request to finish before recovery'
            return
        if self.engine.position:
            self.history_status='Recovered position: managing live prices; flatten before historical warmup'
            self.history_retry=True;self.start_lab();return
        self.history_retry=False
        self.close_lab();self.bootstrap=True;self.history_buffer=[];self.history_gap=False
        self.history_status='Loading prior-week history and buffering live trades'
        feed=self.stop_feed;cancel=HistoryCancellation();self.history_cancel=cancel
        def current():
            return not cancel.is_set() and not feed.is_set() and self.stop_feed is feed and self.history_cancel is cancel
        cutoff=datetime.now(timezone.utc).replace(second=0,microsecond=0)
        seam=cutoff+timedelta(minutes=1)
        def run():
            from .historical import download_tail,read_bars,EmptyDatasetError
            from .backfill import prepare_history
            plan=budget=None;stage='history_download';row_count=0
            try:
                calendar=default_calendar()
                plan=plan_history(self.engine.cfg,contract['id'],cutoff,calendar)
                budget=BudgetedHistoryClient(client,contract['id'],plan.limits,cancel)
                with tempfile.TemporaryDirectory(dir=self.root/'data') as folder:
                    tail=Path(folder)/'tail.csv'
                    def progress(fraction,message):
                        with self.lock:
                            if current():self.history_status=message+' · startup context'
                    start=plan.start
                    cache=HistoryCache(self.root/'data'/'history',contract['id'],plan.limits.cache_bytes)
                    rows,reused=load_history(budget,contract,start,cutoff,folder,cache,cancel,progress,
                                            calendar=calendar,budget=budget)
                    with self.lock:
                        if not current():return
                        # Display-only validated OHLC; never seed trading state before handoff.
                        self.chart_history=[asdict(b) for b in rows[-100:]]
                        row_count=len(rows)
                        self.history_diagnostic={'stage':'waiting_for_seam','downloaded_bars':row_count}
                        self.history_status='Finishing the first minute for a complete history/live handoff'
                    if cancel.wait(max(0,(seam-datetime.now(timezone.utc)).total_seconds())):return
                    budget.tail=True
                    stage='tail_download'
                    download_tail(budget,contract,cutoff,seam,tail,cancel,progress)
                    rows+=list(read_bars(tail));budget.check_rows(len(rows))
                    row_count=len(rows);stage='prepare_history'
                    context=prepare_history(rows,seam)
                    if cancel.is_set():return
                    quality=observed_coverage(rows,start,seam)
                    quality.update(contract_id=contract['id'],cache_reused_bars=reused,cache_saved=False)
                    quality.update(retrieval_plan=plan.report(rows,calendar),budget_used=budget.report())
                    try:quality['cache_saved']=cache.save(rows,start,seam,cancel)
                    except OSError:pass  # Cache availability cannot invalidate valid downloaded history.
                    with self.lock:
                        if not current():return
                        stage='live_handoff'
                        if self.history_gap:
                            raise ValueError('Live subscription did not cover the history handoff')
                        market,buffered=historical_handoff(self.engine.cfg,context,self.history_buffer,seam)
                        if self.replay_capture:
                            self.trace('history',seam=seam.isoformat(),applied_at=datetime.now(timezone.utc).isoformat(),
                                       contract_id=contract['id'],connection_id=self.connection_id,rows=[asdict(b) for b in rows])
                        self.observe('invalidate','HISTORY_HANDOFF_RESET')
                        self.engine.market=market
                        self.start_lab(context)
                        # All prints before seam are already summarized in the historical bars.
                        self.history_buffer=[]
                        for p in buffered:
                            self.apply_print(p)
                            if self.lab:self.lab.submit(p)
                        self.history_buffer=[];self.bootstrap=False
                        self.history_quality=quality
                        self.chart_history=[asdict(b) for b in rows[-100:]]
                        self.history_diagnostic={'stage':'complete','downloaded_bars':row_count}
                        self.history_status=f'Loaded {len(rows):,} bars · candle-based VWAP/profile approximation · live from {seam.isoformat()}'
            except Exception as error:
                with self.lock:
                    if not current():return
                    self.bootstrap=False;self.history_quality=None;self.history_status='Historical warmup unavailable; collecting live bars. Reconnect to retry.'
                    # Whitelisted stage/type only: provider exception messages may contain secrets.
                    self.history_diagnostic={'stage':'failed','failed_stage':stage,'downloaded_bars':row_count,
                                             'error_kind':'validation' if isinstance(error,ValueError) else 'operation'}
                    if isinstance(error,EmptyDatasetError):
                        self.history_diagnostic['reason']='empty_completed_history'
                    if isinstance(error,HistoryBudgetExceeded):
                        self.history_quality=dict(contract_id=contract['id'],retrieval_status='budget_exhausted',
                            reason=str(error),retrieval_plan=plan.report([],calendar),budget_used=budget.report())
                    # Missing history must not fabricate prices or order-flow evidence.
                    self.trace('reset');self.observe('invalidate','HISTORY_FAILURE_RESET')
                    self.engine.market=Market(self.engine.cfg);self.start_lab()
                    for p in self.history_buffer:
                        self.apply_print(p)
                        if self.lab:self.lab.submit(p)
                    self.history_buffer=[]
        self.history_thread=threading.Thread(target=run,daemon=True);self.history_thread.start()
    def change_source(self,source):
        if self.backtests.thread and self.backtests.thread.is_alive():raise ValueError('Finish or cancel the backtest task before starting a live feed')
        if self.thread and self.thread.is_alive():raise ValueError('Stop the current feed before changing source')
        if self.history_thread and self.history_thread.is_alive():raise ValueError('Wait for the history worker to stop before changing source')
        if self.engine.position:raise ValueError('Flatten the current paper position before changing source')
        self.observe('invalidate','SOURCE_CHANGED')
        self.replay_capture=None;self.capture_error=None
        self.chart_history=[];self.history_diagnostic=None
        self.close_lab()
        filename='shadow-independent.sqlite' if source=='shadow' and self.paper_session=='all' else f'{source}.sqlite'
        self.replace_engine(self.root/'data'/filename,paper_config(self.cfg,self.paper_session,self.paper_strategy) if source=='shadow' else self.cfg,source)
        self.feed_complete=False;self.stop_feed=threading.Event();self.last_received=None
        self.bootstrap=False;self.history_buffer=[];self.history_status='History not loaded'
        self.history_quality=None;self.last_market_event=None;self.connection_id=None
        self.history_cancel=None;self.history_retry=False;self.receipt_sequence=0;self.gap_open=False;self.last_stream_evidence=None
        self.recovery_since=None;self.recovery_prints=0;self.data_note=None
        self.client=None;self.contract=None

    def stream_evidence(self,kind,reason):
        if not self.contract or not self.connection_id:return
        evidence=StreamEvidence(self.contract['id'],self.connection_id,kind,datetime.now(timezone.utc),self.receipt_sequence,reason)
        self.last_stream_evidence=evidence.metadata()
        self.trace('stream',evidence=self.last_stream_evidence)
        self.journal.event('market_stream',self.last_stream_evidence,evidence.observed_at.isoformat())

    def invalidate_history(self):
        if self.history_cancel:self.history_cancel.set()
        self.bootstrap=False;self.history_buffer=[];self.history_quality=None

    def transport_disconnected(self,message):
        with self.lock:
            self.invalidate_history()
            self.pause_data(message)

    def transport_epoch(self,client,contract):
        with self.lock:
            self.invalidate_history()
            self.observe('invalidate','TRANSPORT_EPOCH_CHANGED')
            self.connection_id=secrets.token_hex(16);self.receipt_sequence=0;self.gap_open=False
            self.last_market_event=None;self.last_received=None
            self.stream_evidence('epoch_started','Trade subscription requested; acknowledgement/continuity not asserted')
            self.begin_history(client,contract)

    def pause_data(self,message):
        with self.lock:
            self.history_quality=None
            if not self.gap_open:
                self.stream_evidence('gap',message);self.gap_open=True
            if self.client and self.contract:self.history_retry=True
            if self.bootstrap:self.history_gap=True
            self.recovery_since=None;self.recovery_prints=0;self.data_note=message
            if not self.engine.data_paused:
                self.trace('gap_reset')
                self.engine.cancel_pending('Data gap cancelled the pending entry')
                self.engine.data_paused=True
                if self.lab:self.lab.gap.set()
                if self.engine.position:self.engine.position['data_gap']=True
                # Rewarm from an explicitly new observed segment; missing trades
                # must not silently contaminate full-session VWAP/price levels.
                self.observe('invalidate','MARKET_GAP_RESET')
                reset_market(self.engine)
                self.engine.event('data_pause',message+'; waiting for 10 seconds of fresh prints, then indicator warmup')
                self.engine.save()

    def check_feed(self):
        with self.lock:
            if self.engine.source=='shadow' and self.last_received is not None and time.monotonic()-self.last_received>self.cfg.stale_seconds:
                self.pause_data('Market data stale')

    def receive(self,p,event=None):
        with self.lock:
            if self.engine.source=='shadow':
                self.check_feed()
                now=datetime.now(timezone.utc)
                if (now-p.timestamp).total_seconds()>self.cfg.stale_seconds or (p.timestamp-now).total_seconds()>2:
                    self.pause_data('Stale or future-dated market print rejected');return
                if self.engine.last_timestamp and p.timestamp<self.engine.last_timestamp:
                    self.pause_data('Out-of-order market print rejected');return
                if self.history_retry and not self.bootstrap and not self.engine.position and not (self.history_thread and self.history_thread.is_alive()):
                    self.begin_history(self.client,self.contract)
                self.journal.record_print(p,event)
                if self.bootstrap:
                    if self.history_buffer and p.timestamp<self.history_buffer[-1].timestamp:
                        self.pause_data('Out-of-order startup print rejected');return
                    if len(self.history_buffer)>=200000:
                        self.stop_feed.set();self.bootstrap=False;self.history_buffer=[]
                        self.history_status='History buffer limit reached; stop and reconnect the feed'
                        self.trace('halt',message=self.history_status)
                        self.engine.halt_now(self.history_status);return
                    self.history_buffer.append(p);self.last_received=time.monotonic();return
                if self.engine.data_paused:
                    if self.recovery_since is None:self.recovery_since=time.monotonic()
                    self.recovery_prints+=1
                    if time.monotonic()-self.recovery_since>=10 and self.recovery_prints>=5:
                        self.engine.data_paused=False;self.data_note=None
                        self.gap_open=False
                        self.engine.event('data_resume','Fresh feed restored; entries still require warm indicators and all risk checks')
                self.connection='Receiving TopstepX trade prints'
                if self.lab:
                    selection=self.lab.snapshot()
                    # A delayed researcher cannot change current execution decisions.
                    if selection.get('last_print') and 0<=(p.timestamp-stamp(selection['last_print'])).total_seconds()<=90:
                        apply_selection(self.engine,selection)
                    else:apply_selection(self.engine,{'champion':None})
                    self.lab.submit(p)
            self.last_received=time.monotonic();self.apply_print(p,event=event)
    def receive_event(self,event):
        with self.lock:
            if self.stop_feed.is_set() or not self.contract or event.contract_id!=self.contract['id'] or event.connection_id!=self.connection_id:
                return
            # Receipt metadata is diagnostic; normal freshness/order checks remain in receive.
            self.last_market_event=event.metadata()
            p=event.to_print()
            if self.replay_capture:self.replay_capture.receipt(event,p)
            self.receive(p,event=event)
    def fault(self,message):
        with self.lock:
            self.trace('halt',message=message)
            self.connection=message;self.engine.halt_now(message)
    def status(self,message):
        with self.lock:self.connection=message
    def demo(self):
        self.change_source('demo')
        # Each demo is an isolated synthetic account, never a continuation of an earlier run.
        self.replace_engine(self.root/'data'/f'demo-{time.time_ns()}.sqlite',self.cfg,'demo')
        self.engine.armed=True;self.engine.halt=None;self.connection='Synthetic replay'
        self.contract={'name':'Synthetic MNQ demo','id':'MNQ-DEMO'}
        self.connection_id='synthetic-'+secrets.token_hex(16);self.receipt_sequence=0
        def run():
            try:
                for p in demo_prints():
                    if self.stop_feed.is_set():break
                    self.receipt_sequence+=1
                    self.receive_event(TradeEvent(
                        self.contract['id'],self.connection_id,self.receipt_sequence,
                        p.timestamp,p.timestamp,p.price,p.volume,p.side,
                        provider='synthetic'))
                    self.stop_feed.wait(1/self.speed)
                with self.lock:
                    self.feed_complete=True;self.engine.armed=False;self.engine.pending=None
                    if self.engine.position and self.engine.market.last:
                        p=self.engine.market.last;self.engine.close_all(p.price,p.timestamp,'Replay complete')
                    self.connection='Demo complete' if not self.stop_feed.is_set() else 'Stopped'
            except Exception as e:self.fault(str(e))
        self.thread=threading.Thread(target=run,daemon=True);self.thread.start()
    def connect(self):
        # The event identifies this connection generation as well as cancelling it.
        # Callback checks and state changes share the same lock as stop/replacement.
        def guarded(callback):
            def deliver(*args):
                with self.lock:
                    if not cancel.is_set() and self.stop_feed is cancel:
                        return callback(*args)
            return deliver
        def run():
            stream=None
            def received(p):
                self.receipt_sequence+=1
                self.receive_event(TradeEvent(contract['id'],self.connection_id,self.receipt_sequence,datetime.now(timezone.utc),p.timestamp,p.price,p.volume,p.side))
            try:
                if cancel.is_set():return
                with self.lock:
                    if cancel.is_set() or self.stop_feed is not cancel:return
                    self.journal.prepare_recording()
                client=ProjectX();contract=client.select_mnq()
                with self.lock:
                    if cancel.is_set() or self.stop_feed is not cancel:return
                    self.contract={'name':contract['name'],'id':contract['id']};self.client=client
                    if self.capture_requested:
                        try:self.replay_capture=BundleCapture(self.engine,contract['id'])
                        except Exception:self.capture_error='Replay capture unavailable: a fresh flat engine is required'
                    stream=TradeStream(client,contract['id'],guarded(received),guarded(self.status),guarded(self.fault),
                        on_disconnect=guarded(self.transport_disconnected),on_epoch=guarded(lambda:self.transport_epoch(client,contract)))
                    self.stream=stream
                # stop() can run here; TradeStream honours stop before/during run.
                if not cancel.is_set():stream.run()
            except Exception as e:guarded(self.fault)(str(e))
            finally:
                if stream:stream.stop()
        with self.lock:
            self.change_source('shadow');self.connection='Connecting to TopstepX (market data only)'
            cancel=self.stop_feed;self.stream=None
            connection_id=secrets.token_hex(16);self.connection_id=connection_id
            self.thread=threading.Thread(target=run,daemon=True);self.thread.start()
    def stop(self):
        with self.lock:
            self.observe('invalidate','FEED_STOPPED')
            self.stop_feed.set()
            record_stop=self.engine.source=='shadow' and not self.gap_open
            self.gap_open=True;self.history_retry=False
            self.invalidate_history()
            if self.stream:self.stream.stop()
            self.close_lab()
            self.bootstrap=False;self.history_buffer=[]
            self.history_quality=None
            if self.replay_capture and not any(r['kind']=='stop' for r in self.replay_capture.records):self.trace('stop')
            self.engine.armed=False;self.engine.cancel_pending('Feed stopped');self.connection='Stopping feed'
            if record_stop:self.stream_evidence('stopped','Feed stopped locally')
            if self.replay_capture:self.replay_capture.finish()
    def snapshot(self):
        with self.lock:
            self.check_feed()
            state=self.engine.snapshot()
            live=state['market']['bars']
            # Never overlap a live-built minute or fill a gap in the live stream.
            history=[b for b in self.chart_history if not live or stamp(b['timestamp'])<stamp(live[0]['timestamp'])]
            state['chart']={'bars':(history+live)[-100:],'historical_bars':len(history),
                            'basis':'Display-only historical OHLC and observed market bars; gaps are not filled',
                            'controls_trading':False}
            state['chart']['historical_bars']=min(len(history),max(0,100-len(live)))
            visual_desk=self.observe('snapshot',as_of=datetime.now(timezone.utc))
            if not isinstance(visual_desk,dict):
                visual_desk={'schema_version':1,'status':'failed','controls_trading':False,
                             'risk_approved':False,'execution_authorized':False,
                             'diagnostic':self.visual_observer_fallback}
            elif self.visual_observer_fallback:
                visual_desk={**visual_desk,'hook_diagnostic':self.visual_observer_fallback}
            state.update(connection=self.connection,feed_complete=self.feed_complete,contract=self.contract,
                 visual_desk=visual_desk,
                 adaptive={'enabled':self.adaptive_enabled,**(self.lab.snapshot() if self.lab else {'status':'Connect real data to run the research worker','champion':None})},
                 history_status=self.history_status,history_loading=self.bootstrap,
                 history_diagnostic=self.history_diagnostic,
                 market_data={'connection_id':self.connection_id,'last_received_event':self.last_market_event,
                              'replay_capture':{'enabled_for_next_connect':self.capture_requested,
                                                'records':len(self.replay_capture.records) if self.replay_capture else 0,
                                                'error':self.replay_capture.error if self.replay_capture else self.capture_error},
                              'stream_evidence':self.last_stream_evidence,'history_recovery_pending':self.history_retry,
                              'history_coverage':self.history_quality,'coverage_controls_trading':False,
                              'feature_readiness':self.engine.market.feature_readiness(
                                  as_of=datetime.now(timezone.utc) if self.engine.source=='shadow' else None,
                                  paused=self.engine.data_paused or self.stop_feed.is_set())},
                 eligible_trades=sum(t.get('source') in ('replay','shadow') for t in self.journal.trades()),
                 research=self.research_report,execution='Local paper only — no broker orders',version='0.7.0',paper_session=self.paper_session,
                 paper_strategy=self.paper_strategy,strategy_label=STRATEGIES[self.paper_strategy],data_note=self.data_note,
                 feed_age_seconds=round(time.monotonic()-self.last_received,1) if self.last_received is not None else None,
                 session_label=PRESETS[self.paper_session] if self.engine.source=='shadow' else PRESETS['ny'],
                 entry_window_open=self.engine.cfg.entry_allowed(datetime.now(timezone.utc)) if self.engine.source=='shadow' else None)
            return state
    def action(self,path,body):
        with self.lock:
            if path.startswith('/api/backtest/'):
                if path=='/api/backtest/cancel':self.backtests.cancel.set();return {'ok':True}
                if self.engine.position or self.engine.pending or self.engine.armed or (self.thread and self.thread.is_alive()):
                    raise ValueError('Pause entries, flatten, and stop the feed before backtesting or importing data')
                if path=='/api/backtest/import':self.backtests.import_csv(body)
                elif path=='/api/backtest/recorded':self.backtests.recorded(independent=self.paper_session=='all')
                elif path=='/api/backtest/download':self.backtests.download(body)
                elif path=='/api/backtest/run':self.backtests.run(body,self.cfg)
                elif path=='/api/backtest/train':self.backtests.train(body)
                else:raise ValueError('Unknown backtest action')
                return {'ok':True}
            if path=='/api/replay-capture':
                if any(w and w.is_alive() for w in (self.thread,self.history_thread)):raise ValueError('Stop the feed before configuring replay capture')
                if type(body.get('enabled')) is not bool:raise ValueError('Enabled must be true or false')
                self.capture_requested=body['enabled']
            elif path=='/api/demo':self.demo()
            elif path=='/api/adaptive':
                if self.bootstrap:raise ValueError('Wait for historical startup context before changing research settings')
                enabled=body.get('enabled')
                if not isinstance(enabled,bool):raise ValueError('Enabled must be true or false')
                if self.engine.position or self.engine.pending:raise ValueError('Wait until flat before changing adaptive selection')
                self.adaptive_enabled=enabled
                prefs={'session':self.paper_session,'strategy':self.paper_strategy,'adaptive_enabled':enabled}
                temp=self.root/'paper-settings.json.tmp';temp.write_text(json.dumps(prefs));temp.replace(self.root/'paper-settings.json')
                self.start_lab()
                if not enabled:apply_selection(self.engine,{'champion':None})
            elif path=='/api/connect':self.connect()
            elif path=='/api/pause':
                self.trace('pause');self.engine.armed=False;self.engine.cancel_pending('Entries paused by user')
            elif path=='/api/arm':
                if self.bootstrap or self.history_retry:raise ValueError('Historical startup/recovery is pending; wait for the handoff to finish')
                if not self.thread or not self.thread.is_alive():raise ValueError('Start a feed first')
                if self.engine.position and self.engine.halt:raise ValueError('Flatten the recovered position first')
                if self.engine.source=='shadow' and (not self.last_received or time.monotonic()-self.last_received>self.cfg.stale_seconds):raise ValueError('Fresh market data is required')
                self.trace('arm');self.engine.halt=None;self.engine.armed=True
            elif path=='/api/flatten':
                if not self.engine.market.last:raise ValueError('A market price is required; replay data to mark the recovered paper position')
                p=self.engine.market.last;self.paper_flatten(p.price,p.timestamp);self.engine.armed=False
                self.trace('pause')
            elif path=='/api/stop':
                if self.engine.position:raise ValueError('Flatten before stopping the feed')
                self.stop()
            elif path=='/api/session-mode':
                if self.replay_capture:self.replay_capture.invalidate('Session configuration changed during capture')
                if self.bootstrap:raise ValueError('Wait for historical loading to finish before changing session')
                if self.engine.armed or self.engine.position or self.engine.pending:
                    raise ValueError('Pause entries and flatten before changing the paper session')
                session=body.get('session')
                old_session=self.paper_session
                strategy=body.get('strategy',self.paper_strategy)
                cfg=paper_config(self.cfg,session,strategy)
                self.paper_session=session
                self.paper_strategy=strategy
                temp=self.root/'paper-settings.json.tmp'
                temp.write_text(json.dumps({'session':session,'strategy':strategy,'adaptive_enabled':self.adaptive_enabled},indent=2));temp.replace(self.root/'paper-settings.json')
                if self.engine.source=='shadow':
                    if (old_session=='all')!=(session=='all'):
                        self.replace_engine(self.root/'data'/('shadow-independent.sqlite' if session=='all' else 'shadow.sqlite'),cfg,'shadow')
                    self.observe('invalidate','SESSION_CONFIGURATION_RESET')
                    self.engine.cfg=cfg;self.engine.market=Market(cfg)
                    self.engine.last_signal=None;self.engine.last_reason='Session changed; collecting fresh bars for warmup'
                    self.engine.adaptive_key=None;self.engine.allowed_strategies=None
                    if self.client and self.thread and self.thread.is_alive():self.begin_history(self.client,self.contract)
                    else:self.start_lab()
                self.engine.event('session',f'Paper session: {PRESETS[session]}; models: {STRATEGIES[strategy]}')
            elif path=='/api/settings':
                if self.replay_capture:self.replay_capture.invalidate('Risk configuration changed during capture')
                if self.bootstrap:raise ValueError('Wait for historical loading to finish before changing settings')
                if self.engine.armed or self.engine.position or self.engine.pending:raise ValueError('Pause and flatten before changing settings')
                allowed={'base_trade_risk','max_trade_risk','bot_daily_loss','tp1_position_gross','runner_targets','commission_rt','max_contracts','entry_start','entry_end','flatten_time','max_trades_per_day','slippage_ticks'}
                if set(body)-allowed:raise ValueError('Unsupported setting')
                cfg=Config(**{**asdict(self.cfg),**body}).validate()
                temp=self.root/'config.json.tmp';temp.write_text(json.dumps(asdict(cfg),indent=2));temp.replace(self.root/'config.json')
                self.cfg=cfg;self.engine.cfg=paper_config(cfg,self.paper_session,self.paper_strategy) if self.engine.source=='shadow' else cfg
                self.engine.market.cfg=self.engine.cfg
                self.observe('invalidate','RISK_CONFIGURATION_CHANGED')
                self.engine.adaptive_key=None;self.engine.allowed_strategies=None
                if self.engine.source=='shadow' and self.client and self.thread and self.thread.is_alive():self.begin_history(self.client,self.contract)
                else:self.start_lab()
            elif path=='/api/train':
                self.research_report=train_candidate(self.journal.trades(),self.root/'data'/'candidate-model.json')
            else:raise ValueError('Unknown action')
            self.engine.save();return {'ok':True}

def handler(app):
    from .orderflow_service import WorkspaceRepository
    orderflow_workspace = WorkspaceRepository(app.root/'reports')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def valid_host(self):return self.headers.get('Host') in [f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}']
        def respond(self,status,body,content='application/json'):
            data=json.dumps(body,allow_nan=False).encode() if content=='application/json' else body
            self.send_response(status);self.send_header('Content-Type',content);self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if not self.valid_host():self.respond(403,{'error':'Local access only'});return
            parsed=urlparse(self.path)
            if parsed.path in ('/api/orderflow-workspace', '/api/practice-desk'):
                values = parse_qs(parsed.query, keep_blank_values=True)
                try:
                    if set(values)-{'run'} or len(values.get('run', [])) > 1:
                        raise ValueError('Invalid query')
                    selected = values.get('run', [None])[0]
                    if parsed.path == '/api/orderflow-workspace':
                        result = orderflow_workspace.document(selected)
                    else:
                        from .practice_desk import practice_document
                        result = practice_document(app.root/'reports'/'practice-runs', selected)
                    self.respond(200, result)
                except (OSError, ValueError, KeyError, TypeError):
                    self.respond(503, {'error': 'Evidence unavailable or invalid'})
                return
            if parsed.path=='/api/forward-paper':
                values=parse_qs(parsed.query,keep_blank_values=True)
                try:
                    from .forward_view import forward_document
                    if set(values)-{'run'} or len(values.get('run',[]))>1:raise ValueError('Invalid query')
                    self.respond(200,forward_document(getattr(app,'forward_reports_root',app.root/'reports'),values.get('run',[None])[0]))
                except ValueError:self.respond(400,{'error':'invalid_forward_run'})
                return
            if parsed.path=='/api/replay-bundle':
                try:self.respond(200,app.replay_document())
                except ValueError as e:self.respond(400,{'error':str(e)})
                return
            if parsed.path=='/api/visual-desk':
                values=parse_qs(parsed.query,keep_blank_values=True)
                try:
                    if set(values)-{'run'} or len(values.get('run',[]))>1:
                        raise VisualWorkspaceError('invalid_query',request_error=True)
                    self.respond(200,app.visual_workspace_document(
                        values.get('run',[None])[0]))
                except VisualWorkspaceError as e:
                    self.respond(400,{'error':e.code})
                return
            if parsed.path=='/api/research-team':
                if parsed.query:self.respond(400,{'error':'invalid_query'});return
                try:
                    from .research_team import team_document
                    self.respond(200,team_document(app.root))
                except Exception:
                    self.respond(500,{'error':'research_team_snapshot_failed'})
                return
            if parsed.path=='/api/supervision':
                if parsed.query:self.respond(400,{'error':'invalid_query'});return
                try:
                    from .research_supervisor import supervision_document
                    self.respond(200,supervision_document(app.root))
                except Exception:
                    self.respond(500,{'error':'supervision_snapshot_failed'})
                return
            if parsed.path=='/api/desk-research':
                if parsed.query:self.respond(400,{'error':'invalid_query'});return
                try:
                    from .desk_quant import research_snapshot
                    self.respond(200,research_snapshot(app))
                except Exception:
                    self.respond(500,{'error':'research_snapshot_failed'})
                return
            if parsed.path=='/api/backtest/state':self.respond(200,app.backtests.snapshot());return
            if parsed.path=='/api/backtest/report':
                try:self.respond(200,app.backtests.report(parse_qs(parsed.query).get('id',[''])[0]))
                except ValueError as e:self.respond(400,{'error':str(e)})
                return
            if parsed.path=='/api/backtest/dataset-csv':
                try:
                    metadata,path=app.backtests.dataset(parse_qs(parsed.query).get('id',[''])[0])
                    self.respond(200,path.read_bytes(),'text/csv; charset=utf-8')
                except ValueError as e:self.respond(400,{'error':str(e)})
                return
            if self.path=='/api/state':self.respond(200,app.snapshot());return
            if self.path=='/api/export':
                self.respond(200,{'trades':app.journal.trades(),'decisions':app.journal.decisions(),'source':app.engine.source,
                                 'version':'0.7.0','settings':asdict(app.engine.cfg),'recent_events':app.journal.recent()});return
            if self.path=='/api/session':self.respond(200,{'token':app.token});return
            files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','application/javascript'),'/backtest.js':('backtest.js','application/javascript'),'/desk.js':('desk.js','application/javascript'),'/forward-panel.js':('forward-panel.js','application/javascript'),'/neuron-field.js':('neuron-field.js','application/javascript'),'/interactive-chart.js':('interactive-chart.js','application/javascript'),'/vendor/lightweight-charts.js':('vendor/lightweight-charts.js','application/javascript'),'/style.css':('style.css','text/css')}
            files.update({('/'+name): (name, 'text/html; charset=utf-8' if name.endswith('.html') else 'text/css' if name.endswith('.css') else 'application/javascript')
                          for name in ('orderflow-workspace.html', 'orderflow-workspace.css', 'orderflow-workspace.js',
                                       'chart-tools.js', 'chart-indicators.js', 'practice-desk.html', 'practice-desk.css', 'practice-desk.js')})
            if parsed.path not in files:self.respond(404,{'error':'Not found'});return
            name,ctype=files[parsed.path];self.respond(200,(app.root/'dist'/name).read_bytes(),ctype)
        def do_POST(self):
            origin=self.headers.get('Origin')
            if not self.valid_host() or (origin and origin not in [f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}']) or self.headers.get('X-Pilot-Token')!=app.token:
                self.respond(403,{'error':'Request rejected'});return
            try:
                length=int(self.headers.get('Content-Length','0'))
                maximum=30*1024*1024 if self.path=='/api/backtest/import' else 100000
                if not 0<=length<=maximum:raise ValueError('Request too large')
                body=json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(body,dict):raise ValueError('Expected an object')
                self.respond(200,app.action(self.path,body))
            except (ValueError,TypeError,KeyError) as e:self.respond(400,{'error':str(e)})
            except Exception:self.respond(500,{'error':'Action failed; inspect local configuration and restart if needed'})
    return Handler

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args();app=App();http=ThreadingHTTPServer(('127.0.0.1',args.port),handler(app))
    print(f'MNQ Pilot: http://127.0.0.1:{args.port} — local paper execution. Ctrl+C to stop.')
    if not args.no_browser:webbrowser.open(f'http://127.0.0.1:{args.port}')
    # A watchdog must run independently of the dashboard being open.
    def watch():
        while True:
            time.sleep(1)
            with app.lock:
                if app.engine.source=='shadow':
                    now=datetime.now(timezone.utc)
                    app.check_feed()
                    if app.engine.cfg.must_flatten(now) and app.engine.position and app.engine.market.last:
                        app.paper_flatten(app.engine.market.last.price,now,'Scheduled paper flatten — last known price')
    threading.Thread(target=watch,daemon=True).start()
    try:http.serve_forever()
    except KeyboardInterrupt:app.stop()
    finally:
        http.server_close()
        # The legacy watchdog remains daemon-owned.  Close only the new
        # observer here so its bounded worker finishes before its journal.
        app.visual_agents.close()

if __name__=='__main__':main()
