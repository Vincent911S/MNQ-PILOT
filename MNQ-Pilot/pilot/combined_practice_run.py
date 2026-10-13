"""Typed research handoff into the existing deterministic Practice order manager."""
from dataclasses import asdict
from pathlib import Path
import queue
import threading

from .combined_policy import decide, METHOD
from .combined_shadow import CombinedShadow
from .combined_practice_policy import CANDIDATE_ID
from .domain import Signal, tick_round
from .learned_data import utc, sha256_file
from .orderflow_service import WorkspaceRepository
from .practice_candidate import CandidateRun
from .practice_policy import PracticeFault, entry_plan
from .practice_smoke import session_check
from .research_live import AdvisoryService, AdvisoryUnavailable
from .research_team_evidence import read_json, revalidate


class EmptyMarket:
    """No legacy strategy evaluation in the new learned-only runner."""
    def update(self, value): pass
    def signals(self, cfg): return []


class PinnedRepository(WorkspaceRepository):
    def __init__(self, root, name):
        super().__init__(root); self.name = name
    def runs(self):
        return [pair for pair in super().runs() if pair[0].name == self.name]


class CombinedPracticeRun(CandidateRun):
    def __init__(self, *args, root, adapter=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.root = Path(root)
        self.inbox = queue.Queue(maxsize=1)
        self.seen_cycles = set()
        self.latest_combined = None
        self.decision_evidence = {}
        self.combined = CombinedShadow(root, on_result=self.deliver)
        if adapter is None:
            from .research_team_model import LocalTeamModel
            adapter = LocalTeamModel()
        self.advisory = AdvisoryService(root, adapter,
            PinnedRepository(self.root/'reports', self.feed.capture_path.name), combined=self.combined)
        self.advisory_thread = None

    def new_market(self, at): return EmptyMarket()
    def evaluate_signals(self, signals, at): pass  # No old candidates in this experiment.

    def feature_progress(self):
        ready = bool(self.latest_combined and self.latest_combined.get('kronos', {}).get('status') == 'completed')
        return {'completed_minutes':128 if ready else 0, 'required_minutes':128, 'history_ready':ready}

    def candidate_progress(self):
        return [{'candidate_id': CANDIDATE_ID, 'name':'Kronos + flow + Qwen', 'direction':'both',
                 'priority':1, **self.feature_progress(),
                 **self.candidate_state.get(CANDIDATE_ID, {'status':'warming', 'last_reason':'WAITING_FOR_FRESH_COMPOSITE'})}]

    def state(self, status=None):
        result = super().state(status)
        result['combined_strategy'] = self.latest_combined
        result['research_run'] = self.combined.run.name if hasattr(self, 'combined') else None
        return result

    def deliver(self, result, path):
        # Cross-thread handoff is bounded. Never execute from the model worker.
        try: self.inbox.put_nowait((result, path))
        except queue.Full:
            # Original immutable decisions remain on disk. No delayed execution.
            self.advisory.failure = 'Unconsumed combined decision; inspect evidence'

    def poll_decisions(self, at):
        try: result, path = self.inbox.get_nowait()
        except queue.Empty: return
        self.latest_combined = result
        self.decision_evidence.clear()  # Only this newly delivered decision may dispatch.
        cycle = result['cycle_id']
        if cycle in self.seen_cycles:
            raise PracticeFault('Repeated learned decision')
        self.seen_cycles.add(cycle)
        self.event('combined_observation', evidence_sha256=sha256_file(path), evidence_path=str(path),
                   decisions=result['decisions'], cycle_id=cycle)
        if self.active or self.stop_requested or self.uncertain or self.advisory.failure or self.advisory.stop.is_set():
            self.blocked(CANDIDATE_ID, 'OWNER_STOP_OR_RESEARCH_UNAVAILABLE'); return
        decision = next(d for d in result['decisions'] if d['variant'] == 'kronos_flow_qwen')
        if decision['status'] != 'candidate':
            self.blocked(CANDIDATE_ID, decision['reason']); return
        try:
            if (result['source']['run_id'] != self.feed.capture_path.name or
                    result['source']['connection_id'] != self.feed.connection_id or
                    result['contract_id'] != self.policy.contract_id):
                raise PracticeFault('Learned source differs from owned market connection')
            if not 0 <= (at-utc(decision['decision_at'])).total_seconds() <= 2:
                raise PracticeFault('Learned decision expired before dispatch')
            session_check(at)
            if not self.cfg.entry_allowed(at): raise PracticeFault('Entry window or blackout')
            prices = self.feed.snapshot()
            entry = prices.ask if decision['side'] == 1 else prices.bid
            if abs(entry-decision['reference_price']) > 1.:
                raise PracticeFault('Price moved from forecast reference')
            side = decision['side']
            signal = Signal(CANDIDATE_ID, side, entry, tick_round(entry-side*decision['stop_ticks']*.25),
                0., [], [], 'Frozen Kronos + flow + Qwen composite', decision['decision_at'],
                target=tick_round(entry+side*decision['target_ticks']*.25), max_hold_seconds=self.policy.hold_seconds,
                setup_context={'variant_id':CANDIDATE_ID, 'combined_cycle':cycle})
            self.decision_evidence[cycle] = (path, sha256_file(path), result, decision)
            plan = self.plan_entry(signal, at)
        except (ValueError, KeyError, OSError) as exc:
            self.blocked(CANDIDATE_ID, str(exc) if isinstance(exc, PracticeFault) else type(exc).__name__); return
        self.candidate_state[CANDIDATE_ID] = {'status':'selected', 'last_reason':'COMPOSITE_APPROVED_BY_DECISION_AGENT'}
        self.event('candidate_observation', candidate_id=CANDIDATE_ID, signal=asdict(signal))
        if not self.execute:
            self.event('preview_candidate', plan=plan); return
        self.dispatch(signal, plan)  # Existing account readback, durable intent, brackets and no-retry transport.

    def plan_entry(self, signal, at):
        path, digest, result, decision = self.decision_evidence[signal.setup_context['combined_cycle']]
        if sha256_file(path) != digest or self.advisory.failure or self.advisory.stop.is_set():
            raise PracticeFault('Learned decision evidence changed or supervisor stopped')
        team = self.root/'reports/research-team'/result['team_run']
        packet, packet_hash = read_json(team/'packet.json',128000)
        status, status_hash = read_json(team/'status.json',256000)
        if packet_hash != result['packet_sha256'] or status_hash != result['team_status_sha256'] or status['status'] != 'completed':
            raise PracticeFault('Learned report binding changed')
        revalidate(packet)
        # Called again by the existing manager immediately before durable dispatch.
        # Frozen source quality cannot hide a fault which arrived during inference.
        try:
            self.advisory.guard(packet, now=at)
        except AdvisoryUnavailable as exc:
            raise PracticeFault(str(exc)) from exc
        forecast = read_json(path.parent/'forecast.json')[0]
        expected = decide(packet, forecast, status['proposal'], utc(decision['decision_at']), 'kronos_flow_qwen')
        if expected != decision or at >= utc(forecast['target_close_at']) or at >= utc(packet['expires_at']):
            raise PracticeFault('Learned decision invalid or expired')
        if self.validate_approval:
            self.validate_approval()
        return entry_plan(self.policy, signal, self.feed.snapshot(), self.path, at)

    def run(self):
        if (self.root/'reports/research-team/automatic-owner.json').exists():
            raise PracticeFault('Stop the separate advisory service before combined Practice')
        def serve():
            try: self.advisory.serve()
            except Exception as exc: self.advisory.failure = 'Service ownership failure: '+type(exc).__name__
        self.advisory_thread = threading.Thread(target=serve, name='practice-research-reader')
        self.advisory_thread.start()
        try: return super().run()
        finally:
            self.advisory.stop.set()
            self.advisory_thread.join()  # Bounded model child; account management has already ended.
