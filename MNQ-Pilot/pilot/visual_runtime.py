"""Bounded observational runtime for the visual trading desk.

The runtime consumes immutable M3 frames and emits M4 shadow decisions.  It has
no account, risk, execution, broker, or mutable Market authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import queue
import secrets
import threading

from .agent_contracts import (
    AgentObservation, EvaluationContext, FrozenMap, MarketFrame,
    StrategyEvaluation, freeze, stable_id, stable_json,
)
from .agent_interfaces import (
    ContinuationStrategyAgent, OrderFlowAgent, RegimeAgent, TechnicalAgent,
)
from .decision import DecisionEngine, DecisionRecord, ObservationBinding
from .domain import stamp
from .empirical_depth import EmpiricalDepthView
from .order_flow import BookOrderFlowMetrics, TradeFlowSnapshot


RUNTIME_SCHEMA_VERSION = 1
RUNTIME_CODE_VERSION = 'visual-desk-runtime-v1'
_ZERO_HASH = '0' * 64


def visual_code_digest():
    """Hash the deterministic capture/evaluation owners with normalized newlines."""
    names = ('server.py', 'market.py', 'market_data.py', 'domain.py', 'scalps.py',
             'readiness.py', 'coverage_calendar.py',
             'agent_contracts.py', 'agent_interfaces.py', 'decision.py',
             'order_flow.py', 'empirical_depth.py', 'visual_runtime.py')
    root = Path(__file__).parent
    content = b''.join(
        name.encode('utf-8') + b'\0' +
        (root / name).read_bytes().replace(b'\r\n', b'\n')
        for name in names
    )
    return hashlib.sha256(content).hexdigest()


def _utc(value, name='time'):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f'{name} must be timezone aware')
    return value.astimezone(timezone.utc)


def _text(value, name):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f'{name} must be a nonempty trimmed string')
    return value


@dataclass(frozen=True)
class PinnedOrderFlowSource:
    """One explicitly identified M2 source; never implicitly joined to a frame."""

    context: EvaluationContext
    source: object

    def __post_init__(self):
        if not isinstance(self.context, EvaluationContext):
            raise ValueError('order-flow source requires an EvaluationContext pin')
        if not isinstance(self.source, (BookOrderFlowMetrics, TradeFlowSnapshot,
                                        EmpiricalDepthView)):
            raise ValueError('unsupported or mutable order-flow source')


@dataclass(frozen=True)
class AgentEvaluationBundle:
    frame_id: str
    evaluated_at: datetime
    technical: AgentObservation
    regime: AgentObservation
    strategy: StrategyEvaluation
    order_flow: AgentObservation | None
    bindings: tuple[ObservationBinding, ...]
    decision: DecisionRecord

    def __post_init__(self):
        _text(self.frame_id, 'frame_id')
        object.__setattr__(self, 'evaluated_at', _utc(self.evaluated_at, 'evaluated_at'))
        if not isinstance(self.technical, AgentObservation) or not isinstance(self.regime, AgentObservation):
            raise ValueError('bundle requires technical and regime observations')
        if not isinstance(self.strategy, StrategyEvaluation) or not isinstance(self.decision, DecisionRecord):
            raise ValueError('bundle requires strategy evaluation and decision')
        if self.order_flow is not None and not isinstance(self.order_flow, AgentObservation):
            raise ValueError('order_flow must be an AgentObservation or None')
        bindings = tuple(self.bindings)
        if any(not isinstance(value, ObservationBinding) for value in bindings):
            raise ValueError('bindings must contain ObservationBinding values')
        object.__setattr__(self, 'bindings', bindings)


def evaluate_market_frame(frame: MarketFrame, *, evaluated_at: datetime,
                          order_flow: PinnedOrderFlowSource | None = None) -> AgentEvaluationBundle:
    """Pure explicit-time M3/M4 evaluation suitable for live or offline replay."""
    if not isinstance(frame, MarketFrame):
        raise ValueError('frame must be a MarketFrame')
    as_of = _utc(evaluated_at, 'evaluated_at')
    context = frame.context.reevaluate(as_of)
    technical = TechnicalAgent().evaluate(frame, as_of=as_of)
    regime = RegimeAgent().evaluate(frame, as_of=as_of)
    strategy = ContinuationStrategyAgent().evaluate(frame, as_of=as_of)
    observations = [technical, regime]
    bindings = [ObservationBinding(technical.agent, technical.context),
                ObservationBinding(regime.agent, regime.context)]
    flow_observation = None
    if order_flow is not None:
        if not isinstance(order_flow, PinnedOrderFlowSource):
            raise ValueError('order_flow must be explicitly pinned')
        flow_context = order_flow.context.reevaluate(as_of)
        flow_observation = OrderFlowAgent().evaluate(flow_context, order_flow.source)
        observations.append(flow_observation)
        bindings.append(ObservationBinding(flow_observation.agent, flow_observation.context))
    decision = DecisionEngine().evaluate(
        context, (strategy,), evaluated_at=as_of,
        observations=tuple(observations), bindings=tuple(bindings),
    )
    return AgentEvaluationBundle(frame.frame_id, as_of, technical, regime, strategy,
                                 flow_observation, tuple(bindings), decision)


@dataclass(frozen=True)
class ActivityRecord:
    kind: str
    occurred_at: datetime
    generation: int
    status: str
    reason_codes: tuple[str, ...] = ()
    task_id: str | None = None
    frame_id: str | None = None
    chart_bar_anchor: str | None = None
    provider: str | None = None
    contract_id: str | None = None
    connection_id: str | None = None
    epoch_id: str | None = None
    receipt_watermark: int | None = None
    event_time: datetime | None = None
    received_at: datetime | None = None
    evaluated_at: datetime | None = None
    expires_at: datetime | None = None
    config_type: str | None = None
    config_version: str | None = None
    config_digest: str | None = None
    code_version: str | None = None
    calculation_version: str | None = None
    source_schema_version: int | None = None
    decision_id: str | None = None
    payload: FrozenMap = FrozenMap(())
    schema_version: int = RUNTIME_SCHEMA_VERSION

    def __post_init__(self):
        for name in ('kind', 'status'):
            _text(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', _utc(self.occurred_at, 'occurred_at'))
        if type(self.generation) is not int or self.generation < 0:
            raise ValueError('generation must be a nonnegative integer')
        reasons = tuple(self.reason_codes)
        for reason in reasons:
            _text(reason, 'reason_code')
        object.__setattr__(self, 'reason_codes', reasons)
        for name in ('event_time', 'received_at', 'evaluated_at', 'expires_at'):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _utc(value, name))
        if self.chart_bar_anchor is not None:
            stamp(self.chart_bar_anchor)
        if self.receipt_watermark is not None and (
                type(self.receipt_watermark) is not int or self.receipt_watermark < 1):
            raise ValueError('receipt_watermark must be positive')
        if not isinstance(self.payload, FrozenMap):
            value = freeze(self.payload)
            if not isinstance(value, FrozenMap):
                raise ValueError('payload must be a mapping')
            object.__setattr__(self, 'payload', value)
        if self.schema_version != RUNTIME_SCHEMA_VERSION:
            raise ValueError('unsupported activity schema')

    @classmethod
    def for_frame(cls, kind, occurred_at, generation, status, frame, **values):
        context = frame.context
        anchor = frame.bars[-1].timestamp if frame.bars else None
        fields = dict(
            kind=kind, occurred_at=occurred_at, generation=generation, status=status,
            frame_id=frame.frame_id, chart_bar_anchor=anchor,
            provider=context.provider, contract_id=context.contract_id,
            connection_id=context.connection_id, epoch_id=context.epoch_id,
            receipt_watermark=context.receipt_watermark,
            event_time=context.event_time, received_at=context.received_at,
            evaluated_at=context.evaluated_at, expires_at=context.expires_at,
            config_type=context.config_type, config_version=context.config_version,
            config_digest=context.config_digest, code_version=context.code_version,
            calculation_version=context.calculation_version,
            source_schema_version=context.schema_version,
        )
        fields.update(values)
        return cls(**fields)


class ActivityJournalError(RuntimeError):
    pass


class ActivityJournal:
    """Exclusive per-run hash-chained JSONL with a hard byte budget."""

    def __init__(self, directory: Path, *, byte_budget: int = 64 * 1024 * 1024):
        if type(byte_budget) is not int or byte_budget < 1024:
            raise ValueError('activity journal byte budget must be at least 1024')
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self.byte_budget = byte_budget
        self.bytes_written = 0
        self.records_written = 0
        self.previous_hash = _ZERO_HASH
        self._lock = threading.Lock()
        self._closed = False
        for _ in range(10):
            name = (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ') +
                    f'-{os.getpid()}-{secrets.token_hex(6)}.jsonl')
            path = directory / name
            try:
                self._file = path.open('x', encoding='utf-8', newline='\n')
                self.path = path
                break
            except FileExistsError:
                continue
        else:
            raise ActivityJournalError('could_not_create_exclusive_journal')

    @property
    def closed(self):
        return self._closed

    def append(self, record: ActivityRecord):
        if not isinstance(record, ActivityRecord):
            raise ValueError('activity journal accepts ActivityRecord values')
        with self._lock:
            if self._closed:
                raise ActivityJournalError('journal_closed')
            record_json = stable_json(record)
            digest = hashlib.sha256((self.previous_hash + record_json).encode('utf-8')).hexdigest()
            envelope = {
                'sequence': self.records_written + 1,
                'previous_hash': self.previous_hash,
                'record': json.loads(record_json),
                'record_hash': digest,
            }
            encoded = (json.dumps(envelope, sort_keys=True, separators=(',', ':'),
                                  ensure_ascii=True, allow_nan=False) + '\n').encode('utf-8')
            if self.bytes_written + len(encoded) > self.byte_budget:
                raise ActivityJournalError('journal_byte_budget_exhausted')
            try:
                self._file.write(encoded.decode('utf-8'))
                self._file.flush()
                os.fsync(self._file.fileno())
            except OSError as error:
                raise ActivityJournalError('journal_write_failed') from error
            self.bytes_written += len(encoded)
            self.records_written += 1
            self.previous_hash = digest
            return digest

    def close(self):
        with self._lock:
            if not self._closed:
                self._file.close()
                self._closed = True


def verify_activity_journal(path: Path):
    """Verify complete lines, sequence numbers, and the append-only hash chain."""
    path = Path(path)
    data = path.read_bytes()
    if data and not data.endswith(b'\n'):
        raise ActivityJournalError('truncated_final_record')
    previous = _ZERO_HASH
    count = 0
    for count, raw in enumerate(data.splitlines(), 1):
        try:
            envelope = json.loads(raw)
            record = envelope['record']
            expected = hashlib.sha256((previous + stable_json(record)).encode('utf-8')).hexdigest()
            if (envelope['sequence'] != count or envelope['previous_hash'] != previous or
                    envelope['record_hash'] != expected):
                raise ActivityJournalError('journal_chain_mismatch')
        except ActivityJournalError:
            raise
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise ActivityJournalError('invalid_journal_record') from error
        previous = expected
    return {'records': count, 'bytes': len(data), 'final_hash': previous}


@dataclass(frozen=True)
class _WorkItem:
    task_id: str
    generation: int
    frame: MarketFrame
    evaluated_at: datetime
    order_flow: PinnedOrderFlowSource | None


@dataclass(frozen=True)
class _Telemetry:
    record: ActivityRecord


class VisualAgentRuntime:
    """Single-worker bounded coordinator; lazy until the first captured frame."""

    def __init__(self, root: Path, *, queue_capacity: int = 32,
                 journal_byte_budget: int = 64 * 1024 * 1024,
                 clock=None, _evaluator_for_test=None):
        if type(queue_capacity) is not int or queue_capacity < 1:
            raise ValueError('queue_capacity must be positive')
        self.root = Path(root)
        self.queue_capacity = queue_capacity
        self.journal_byte_budget = journal_byte_budget
        self._evaluator = _evaluator_for_test or evaluate_market_frame
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._queue = queue.Queue(maxsize=queue_capacity)
        self._lock = threading.RLock()
        self._worker = None
        self._journal = None
        self._generation = 0
        self._closing = False
        self._closed = False
        self._halted = False
        self._status = 'idle'
        self._diagnostic = None
        self._latest = None
        self._submitted = self._completed = self._dropped = 0
        self._task_sequence = 0
        self._errors = self._missing_provenance = 0
        self._last_error = self._last_gap = None
        self._pending_overflow = None
        self._pending_telemetry_loss = 0

    @property
    def worker(self):
        return self._worker

    @property
    def journal(self):
        return self._journal

    @property
    def generation(self):
        return self._generation

    def _now(self):
        return _utc(self._clock(), 'clock result')

    def _ensure_journal(self):
        if self._journal is None:
            self._journal = ActivityJournal(
                self.root / 'data' / 'visual-desk', byte_budget=self.journal_byte_budget)
        return self._journal

    def _halt_storage(self, error):
        self._halted = True
        self._status = 'failed'
        self._diagnostic = {
            'kind': type(error).__name__,
            'reason': str(error) if isinstance(error, ActivityJournalError) else 'journal_operation_failed',
        }

    def _persist(self, record):
        """Worker-only durable append."""
        try:
            self._ensure_journal().append(record)
            return True
        except Exception as error:
            with self._lock:
                self._halt_storage(error)
            return False

    def _ensure_worker(self):
        if self._worker is None:
            self._worker = threading.Thread(
                target=self._run, name='visual-agent-runtime', daemon=True)
            self._worker.start()

    def submit(self, frame: MarketFrame, *, evaluated_at=None,
               order_flow: PinnedOrderFlowSource | None = None):
        if not isinstance(frame, MarketFrame):
            raise ValueError('frame must be a MarketFrame')
        if order_flow is not None and not isinstance(order_flow, PinnedOrderFlowSource):
            raise ValueError('order_flow must be explicitly pinned')
        requested = frame.context.evaluated_at if evaluated_at is None else _utc(evaluated_at)
        with self._lock:
            if self._closing or self._closed or self._halted:
                return False
            generation = self._generation
            self._task_sequence += 1
            task_values = {'generation': generation, 'frame_id': frame.frame_id,
                           'evaluated_at': requested, 'runtime': RUNTIME_CODE_VERSION,
                           'submission': self._task_sequence}
            task_id = stable_id('visual-task', task_values)
            self._ensure_worker()
            try:
                self._queue.put_nowait(_WorkItem(task_id, generation, frame, requested, order_flow))
            except queue.Full:
                self._dropped += 1
                self._status = 'gap'
                self._diagnostic = {'kind': 'QueueOverflow', 'reason': 'queue_capacity_exceeded'}
                self._last_gap = dict(self._diagnostic)
                if self._pending_overflow is None:
                    self._pending_overflow = {
                        'count': 1, 'generation': generation,
                        'first_task_id': task_id, 'first_frame_id': frame.frame_id,
                        'last_task_id': task_id, 'last_frame_id': frame.frame_id,
                    }
                else:
                    self._pending_overflow['count'] += 1
                    self._pending_overflow['last_task_id'] = task_id
                    self._pending_overflow['last_frame_id'] = frame.frame_id
                return False
            self._submitted += 1
            self._status = 'running'
            return True

    def record_missing_provenance(self, *, chart_bar_anchor, source, reason='MISSING_TRADE_EVENT'):
        with self._lock:
            if self._closing or self._closed or self._halted:
                return False
            payload = FrozenMap((('source', source),))
            record = ActivityRecord(
                'gap', self._now(), self._generation, 'skipped', (reason,),
                chart_bar_anchor=chart_bar_anchor, payload=payload,
            )
            self._ensure_worker()
            try:
                self._queue.put_nowait(_Telemetry(record))
            except queue.Full:
                self._pending_telemetry_loss += 1
                self._dropped += 1
            self._diagnostic = {'kind': 'MissingProvenance', 'reason': reason.lower()}
            self._last_gap = dict(self._diagnostic)
            self._missing_provenance += 1
            self._status = 'gap'
            return self._pending_telemetry_loss == 0

    def record_capture_error(self, *, reason, frame=None):
        reason = _text(reason, 'reason')
        with self._lock:
            if self._closing or self._closed or self._halted:
                return False
            if frame is not None:
                record = ActivityRecord.for_frame(
                    'error', self._now(), self._generation, 'capture_failed', frame,
                    reason_codes=(reason,), payload=FrozenMap(()),
                )
            else:
                record = ActivityRecord(
                    'error', self._now(), self._generation, 'capture_failed', (reason,),
                )
            self._ensure_worker()
            try:
                self._queue.put_nowait(_Telemetry(record))
            except queue.Full:
                self._pending_telemetry_loss += 1
                self._dropped += 1
            self._diagnostic = {'kind': 'CaptureError', 'reason': reason.lower()}
            self._last_error = dict(self._diagnostic)
            self._errors += 1
            self._status = 'error'
            return self._pending_telemetry_loss == 0

    def invalidate(self, reason):
        reason = _text(reason, 'reason')
        with self._lock:
            if self._closing or self._closed:
                return
            self._generation += 1
            self._status = 'invalidated'
            self._diagnostic = {'kind': 'GenerationInvalidated', 'reason': reason.lower()}
            if self._worker is not None and not self._halted:
                record = ActivityRecord(
                    'lifecycle', self._now(), self._generation, 'invalidated', (reason,),
                )
                try:self._queue.put_nowait(_Telemetry(record))
                except queue.Full:self._pending_telemetry_loss += 1

    def _persist_pending_loss(self):
        with self._lock:
            overflow = self._pending_overflow
            telemetry = self._pending_telemetry_loss
            self._pending_overflow = None
            self._pending_telemetry_loss = 0
        if overflow:
            record = ActivityRecord(
                'gap', self._now(), overflow['generation'], 'dropped',
                ('QUEUE_OVERFLOW',),
                task_id=overflow['last_task_id'], frame_id=overflow['last_frame_id'],
                payload=FrozenMap(tuple(overflow.items()) +
                                  (('queue_capacity', self.queue_capacity),)),
            )
            if not self._persist(record):
                return False
        if telemetry:
            record = ActivityRecord(
                'gap', self._now(), self._generation, 'dropped',
                ('TELEMETRY_QUEUE_OVERFLOW',),
                payload=FrozenMap((('lost_records', telemetry),
                                   ('queue_capacity', self.queue_capacity))),
            )
            if not self._persist(record):
                return False
        return True

    def _run(self):
        while True:
            try:
                item = self._queue.get(timeout=.1)
            except queue.Empty:
                self._persist_pending_loss()
                with self._lock:
                    if self._closing and self._queue.empty():
                        return
                continue
            try:
                if isinstance(item, _Telemetry):
                    self._persist(item.record)
                    continue
                try:
                    task = ActivityRecord.for_frame(
                        'task', self._now(), item.generation, 'submitted', item.frame,
                        task_id=item.task_id, evaluated_at=item.evaluated_at,
                        payload=FrozenMap((('runtime_code_version', RUNTIME_CODE_VERSION),
                                           ('order_flow_supplied', item.order_flow is not None))),
                    )
                    if not self._persist(task):
                        continue
                    bundle = self._evaluator(
                        item.frame, evaluated_at=item.evaluated_at, order_flow=item.order_flow)
                    with self._lock:
                        current = (item.generation == self._generation and
                                   not self._closing and not self._closed and not self._halted)
                    outcome = ActivityRecord.for_frame(
                        'outcome', self._now(), item.generation,
                        'completed' if current else 'invalidated', item.frame,
                        task_id=item.task_id,
                        evaluated_at=item.evaluated_at,
                        reason_codes=() if current else ('STALE_GENERATION',),
                        payload=FrozenMap((
                            ('technical', bundle.technical), ('regime', bundle.regime),
                            ('strategy', bundle.strategy), ('order_flow', bundle.order_flow),
                            ('chart', FrozenMap((
                                ('bars', item.frame.bars[-100:]),
                                ('price', item.frame.event.price),
                                ('basis', item.frame.context.input_basis),
                            ))),
                        )),
                    )
                    decision = ActivityRecord.for_frame(
                        'decision', self._now(), item.generation,
                        'current' if current else 'invalidated', item.frame,
                        task_id=item.task_id, decision_id=bundle.decision.decision_id,
                        evaluated_at=bundle.decision.evaluated_at,
                        reason_codes=() if current else ('STALE_GENERATION',),
                        payload=FrozenMap((('decision', bundle.decision),)),
                    )
                    if not self._persist(outcome) or not self._persist(decision):
                        continue
                    with self._lock:
                        self._completed += 1
                        if current and item.generation == self._generation and not self._halted:
                            self._latest = (item, bundle)
                            self._status = ('ready' if bundle.decision.usable_at(item.evaluated_at)
                                            else 'observed')
                except Exception as error:
                    # Exception text is intentionally excluded: provider or library
                    # messages can contain sensitive request data.
                    record = ActivityRecord.for_frame(
                        'error', self._now(), item.generation, 'evaluation_failed', item.frame,
                        task_id=item.task_id,
                        reason_codes=('EVALUATION_ERROR',),
                        payload=FrozenMap((('error_type', type(error).__name__),)),
                    )
                    self._persist(record)
                    with self._lock:
                        self._errors += 1
                        self._last_error = {
                            'kind': type(error).__name__, 'reason': 'evaluation_error'}
                        if item.generation == self._generation and not self._halted:
                            self._status = 'error'
                            self._diagnostic = dict(self._last_error)
            finally:
                self._queue.task_done()
                self._persist_pending_loss()

    def snapshot(self, *, as_of=None):
        current_time = self._now() if as_of is None else _utc(as_of, 'as_of')
        with self._lock:
            latest = self._latest
            generation = self._generation
            base = {
                'schema_version': RUNTIME_SCHEMA_VERSION,
                'runtime_code_version': RUNTIME_CODE_VERSION,
                'status': self._status,
                'scope': 'continuation_shadow_only',
                'generation': generation,
                'queue_depth': self._queue.qsize(),
                'queue_capacity': self.queue_capacity,
                'submitted': self._submitted,
                'completed': self._completed,
                'dropped': self._dropped,
                'errors': self._errors,
                'missing_provenance': self._missing_provenance,
                'controls_trading': False,
                'risk_approved': False,
                'execution_authorized': False,
                'order_flow_connected': False,
                'diagnostic': dict(self._diagnostic) if self._diagnostic else None,
                'last_error': dict(self._last_error) if self._last_error else None,
                'last_gap': dict(self._last_gap) if self._last_gap else None,
                'journal': None if self._journal is None else {
                    'run_file': self._journal.path.name,
                    'records': self._journal.records_written,
                    'bytes': self._journal.bytes_written,
                    'byte_budget': self._journal.byte_budget,
                },
                'latest': None,
            }
        if latest is None:
            return base
        item, original = latest
        generation_current = (item.generation == generation and not self._halted and
                              not self._closing and not self._closed)
        available = current_time >= max(
            original.evaluated_at, item.frame.context.received_at)
        is_current = generation_current and available
        fresh = current_time < original.decision.expires_at
        if not generation_current:
            view_status = 'invalidated'
        elif not available:
            view_status = 'not_yet_available'
        elif not fresh:
            view_status = 'stale'
        elif original.decision.selected_candidate_id is not None:
            view_status = 'ready'
        else:
            view_status = 'no_candidate'
        specialist_status = (lambda value: 'unavailable' if not available else
                              'stale' if not fresh else value.status.value)
        latest_value = {
                'current': is_current,
                'status': view_status,
                'task_id': item.task_id,
                'frame_id': item.frame.frame_id,
                'chart_bar_anchor': item.frame.bars[-1].timestamp if item.frame.bars else None,
                'provider': item.frame.context.provider,
                'contract_id': item.frame.context.contract_id,
                'connection_id': item.frame.context.connection_id,
                'epoch_id': item.frame.context.epoch_id,
                'receipt_watermark': item.frame.context.receipt_watermark,
                'event_time': item.frame.context.event_time.isoformat(),
                'received_at': item.frame.context.received_at.isoformat(),
                'original_evaluated_at': original.evaluated_at.isoformat(),
                'view_evaluated_at': current_time.isoformat(),
                'expires_at': item.frame.context.expires_at.isoformat(),
                'config_version': item.frame.context.config_version,
                'config_digest': item.frame.context.config_digest,
                'code_version': item.frame.context.code_version,
                'calculation_version': item.frame.context.calculation_version,
                'technical_status': specialist_status(original.technical),
                'regime_status': specialist_status(original.regime),
                'strategy_status': specialist_status(original.strategy),
                'order_flow_status': (specialist_status(original.order_flow)
                                      if original.order_flow else 'unavailable'),
                'order_flow_reason': None if original.order_flow else 'NO_PINNED_ORDER_FLOW_SOURCE',
                'decision_id': original.decision.decision_id,
                'decision_reasons': list(original.decision.reasons),
                'selected_candidate_id': (original.decision.selected_candidate_id
                                          if is_current and fresh else None),
                'archived_selected_candidate_id': original.decision.selected_candidate_id,
            }
        base['latest'] = latest_value
        if (generation_current and base['queue_depth'] == 0 and
                base['status'] in ('ready', 'observed')):
            base['status'] = view_status
        return base

    def close(self, timeout=5.0):
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError('timeout must be positive')
        with self._lock:
            if self._closed:
                return
            self._closing = True
            self._generation += 1
            worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout)
            if worker.is_alive():
                raise RuntimeError('visual observer worker did not stop; journal remains open')
        with self._lock:
            if self._journal is not None:
                self._journal.close()
            self._closed = True
            self._status = 'closed'
