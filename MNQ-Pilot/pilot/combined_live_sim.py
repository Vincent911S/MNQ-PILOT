"""Receipt-driven, native SIM only. One reader thread owns every virtual account."""
import copy
from datetime import datetime, timezone
from pathlib import Path
import queue
import uuid

from .combined_native import simulate
from .combined_quotes import quote_observation, TIMING_POLICY
from .combined_policy import VARIANTS, METHOD
from .learned_data import sha256_file, utc, write_json
from .orderflow_service import record_availability
from .research_team import atomic_status
from .research_team_evidence import read_json


class LiveSimulation:
    def __init__(self, root, run, *, factory=simulate, observe_from=None):
        self.root, self.run, self.factory = Path(root), Path(run), factory
        self.observe_from = utc(observe_from) if observe_from is not None else None
        self.inbox = queue.Queue(maxsize=32)
        self.streams = {}
        self.quotes = []
        self.source = None
        self.contract = self.connection = None
        self.seen = set()
        self.decision_hashes = {}
        self.failure = None
        self.quote_timing_fault = None
        self.failure_details = None
        self.finished = False
        self.last_source = None
        self.status_path = self.run/'live-simulation.json'

    def deliver(self, result, path):
        # Model worker only delivers retained observations, never touches engines.
        if self.finished:
            write_json(self.run/('delivery-suppressed-'+uuid.uuid4().hex+'.json'), {
                'cycle_id':result['cycle_id'],'decision_sha256':sha256_file(path),
                'reason':'SIMULATION_ALREADY_STOPPED','orders_enabled':False})
            return
        try:
            self.inbox.put_nowait((copy.deepcopy(result), Path(path), sha256_file(path)))
        except queue.Full:
            self.failure = 'DECISION_HANDOFF_OVERFLOW'

    def reset(self):
        if self.source is not None:
            raise ValueError('Continuous simulation cannot switch or restart its source')

    def capture(self, engine, row, source):
        if self.finished or self.failure:
            return
        # Historical receipts still warm the shared feature workspace, but cannot
        # become live quotes or faults in an explicitly new observation segment.
        if self.observe_from is not None and record_availability(row) < self.observe_from:
            return
        identity = (source['run_id'], engine.contract_id, engine.connection_id)
        if self.source is None:
            self.source = identity
            self.contract, self.connection = engine.contract_id, engine.connection_id
        if identity != self.source:
            self.failure = 'SOURCE_CHANGED'; return
        self.last_source = dict(source)
        if row.get('kind') != 'quote':
            return
        at = record_availability(row)
        try:
            observation = quote_observation(row)
        except (ValueError, TypeError, KeyError, OverflowError):
            self.quote_timing_fault = {'available_at':at.isoformat(),
                'invalid_sides':{k:'missing' for k in
                    ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at') if k not in row},
                'reason':'INVALID_SIDE_TIMING','quote_forwarded_to_simulator':False}
            self.failure = 'QUOTE_SIDE_TIMING_INVALID'; return
        if observation.get('kind') == 'quote_gap':
            self.quote_timing_fault = dict(observation)
        if len(self.quotes) >= 20000:
            self.failure = 'QUOTE_BUFFER_LIMIT'; return
        self.quotes.append(observation)

    def advance(self, document, now=None):
        if self.finished:
            return
        now = now or datetime.now(timezone.utc)
        stage = 'decision_handoff'
        try:
            if document.get('status') == 'invalid':
                self.failure = 'SOURCE_INTEGRITY_INVALID'
            decisions = []
            while True:
                try: result, path, digest = self.inbox.get_nowait()
                except queue.Empty: break
                if sha256_file(path) != digest or read_json(path)[0] != result:
                    raise ValueError('Changed forward decision artifact')
                source = result['source']
                identity = (source['run_id'],result['contract_id'],source['connection_id'])
                if (identity != self.source or result['cycle_id'] in self.seen or
                        result['method'] != METHOD or result['orders_enabled'] is not False):
                    raise ValueError('Invalid live decision identity')
                self.seen.add(result['cycle_id'])
                self.decision_hashes[str(path)] = digest
                decisions.extend(result['decisions'])
            if self.failure:
                self.finish(self.failure, now); return
            if self.streams:
                stage = 'native_decision_delivery'
                for stream in self.streams.values(): stream.add_decisions(decisions)
            else:
                self.pending_initial = getattr(self,'pending_initial',[]) + decisions
                initial = self.pending_initial
                if initial:
                    earliest = min(utc(d['decision_at']) for d in initial)
                    self.quotes = [q for q in self.quotes if utc(q['available_at']) >= earliest]
                    # Start every variant's window at the same first review,
                    # even if that review rejected every candidate.
                if initial and self.quotes:
                    stage = 'native_initialization'
                    for variant in VARIANTS:
                        self.streams[variant] = self.factory(self.contract,self.quotes,initial,variant,streaming=True)
                    self.quotes = []
                    self.pending_initial = []
            if self.streams and self.quotes:
                stage = 'native_quote_delivery'
                for stream in self.streams.values(): stream.push(self.quotes)
            self.quotes.clear()
            stage = 'status_publication'
            if document.get('source',{}).get('integrity') == 'finalized_bytes_verified':
                self.finish('CAPTURE_FINALIZED', now); return
            # A stopped feed cannot leave an apparently healthy live position.
            if self.streams and self.last_source:
                last = next(iter(self.streams.values())).last_quote
                if last and (now-utc(last['available_at'])).total_seconds()>10:
                    self.finish('SOURCE_STALE', now); return
            degraded = any(s.gap_started is not None for s in self.streams.values())
            if degraded and any((now-s.gap_started).total_seconds()>10 for s in self.streams.values() if s.gap_started is not None):
                self.finish('SOURCE_STALE',now); return
            self.publish('waiting_for_fresh_quote' if degraded else ('running' if self.streams else 'waiting_for_candidate'), now)
        except Exception as exc:
            # Keep actionable location/batch evidence without exception payloads,
            # which may contain arbitrary provider/model text or credentials.
            trace = exc.__traceback__
            while trace and trace.tb_next:
                trace = trace.tb_next
            self.failure_details = {'stage':stage,'error_type':type(exc).__name__,
                'module':Path(trace.tb_frame.f_code.co_filename).name if trace else None,
                'line':trace.tb_lineno if trace else None,
                'pending_quote_count':len(self.quotes)}
            self.finish('SIMULATION_FAULT_'+type(exc).__name__,now)

    def publish(self, status, now, reason=None):
        rows = [s.snapshot() for s in self.streams.values()]
        self.last_document = {'schema_version':1,'method':METHOD,'run_id':self.run.name,
            'status':status,'reason':reason,'at':now.isoformat(),'source':self.last_source,
            'orders_enabled':False,'practice_activation_allowed':False,
            'evaluation':'ongoing_native_quote_simulation_not_broker_execution',
            'decision_hashes':self.decision_hashes,'results':rows,
            'quote_timing_fault':self.quote_timing_fault,'timing_policy':TIMING_POLICY,
            'failure_details':self.failure_details,
            'simulated_accounts_reset':False}
        atomic_status(self.status_path,self.last_document)

    def finish(self, reason='OBSERVER_STOPPED', now=None):
        if self.finished: return
        now = now or datetime.now(timezone.utc)
        try:
            self.publish('stopped',now,reason)
            write_json(self.run/('live-final-'+uuid.uuid4().hex+'.json'),self.last_document)
        finally:
            self.finished = True
            for stream in self.streams.values(): stream.close()

