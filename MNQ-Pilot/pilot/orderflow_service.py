"""Bounded read-only chart projections of existing and new receipt archives."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import threading

from .domain import stamp
from .chart_context import context_document
from .market_data import TradeEvent
from .depth_contracts import DepthEnvelope
from .orderflow_workspace import OrderflowWorkspace
from .receipt_stream import ReceiptFile, receipt_path, receipt_limit


RUN = re.compile(r'(practice-run|forward-paper|orderflow)-\d{8}T\d{6}Z-[a-f0-9]{8}\Z')
MAX_LINE = 32768
MAX_FILE = 512*1024*1024
MAX_READ = 8*1024*1024


def safe_file(path, parent):
    if path.resolve().parent != parent.resolve() or path.is_symlink():
        raise ValueError('Artifact outside permitted directory')
    return path


def typed_trade(value):
    keys = ('contract_id', 'connection_id', 'sequence', 'received_at', 'timestamp', 'price', 'volume', 'side', 'provider', 'schema_version')
    if not isinstance(value, dict) or any(k not in value for k in keys):
        raise ValueError('Incomplete trade identity')
    source = {k: value[k] for k in keys}
    source['received_at'], source['timestamp'] = stamp(source['received_at']), stamp(source['timestamp'])
    return TradeEvent(**source)


def record_availability(row):
    """Conservative replay cutoff; never rewrites the original recorded clocks."""
    if not isinstance(row, dict):
        raise ValueError('Malformed receipt')
    kind = row.get('kind', 'trade')
    if kind == 'trade':
        event = typed_trade(row.get('identity', row.get('event')))
        event_at, received = event.timestamp, event.received_at
        times = [event_at, received]
    elif kind == 'depth':
        event_at, received = stamp(row['envelope']['event_time']), stamp(row['envelope']['received_at'])
        times = [event_at, received]
    elif kind == 'quote':
        event_at, received = stamp(row['timestamp']), stamp(row['received_at'])
        times = [event_at, received]
        for side in ('bid', 'ask'):
            if side+'_timestamp' in row:
                side_at, side_received = stamp(row[side+'_timestamp']), stamp(row[side+'_received_at'])
                if (side_at-side_received).total_seconds() > 1:
                    raise ValueError('Quote exceeds provider future-time bound')
                times.extend((side_at, side_received))
    else:
        raise ValueError('Unknown receipt kind')
    if (event_at-received).total_seconds() > 1:
        raise ValueError('Receipt exceeds provider future-time bound')
    if row.get('processed_at') is not None:
        times.append(stamp(row['processed_at']))
    return max(times)


def apply_record(engine, row):
    """Replay exact receipt availability; never substitute OHLC or reorder records."""
    if not isinstance(row, dict):
        raise ValueError('Malformed receipt')
    kind = row.get('kind', 'trade')
    if engine is not None and kind != 'depth':
        engine.depth_transport.require_complete()
    available = record_availability(row)
    if kind == 'trade':
        identity = row.get('identity', row.get('event'))
        event = typed_trade(identity)
        if engine is None:
            engine = OrderflowWorkspace(event.contract_id, event.connection_id, epoch_id=row.get('epoch_id'))
        if row.get('epoch_id', engine.epoch_id) != engine.epoch_id:
            raise ValueError('Mixed trade epoch')
        engine.apply_trade(event, available)
    elif kind == 'depth':
        env = dict(row['envelope'])
        env['event_time'], env['received_at'] = stamp(env['event_time']), stamp(env['received_at'])
        envelope = DepthEnvelope(**env)
        if engine is None:
            engine = OrderflowWorkspace(envelope.contract_id, envelope.connection_id, epoch_id=envelope.epoch_id)
        engine.apply_depth(row['payload'], envelope, row['phase'], processed_at=available,
                           transport_batch=row.get('transport_batch'))
    elif kind == 'quote':
        if engine is None:
            engine = OrderflowWorkspace(row['contract_id'], row['connection_id'], epoch_id=row.get('epoch_id'))
        if (engine.contract_id, engine.connection_id) != (row['contract_id'], row['connection_id']):
            raise ValueError('Mixed quote identity')
        if row.get('epoch_id', engine.epoch_id) != engine.epoch_id:
            raise ValueError('Mixed quote epoch')
        side_keys = ('bid_timestamp', 'bid_received_at', 'ask_timestamp', 'ask_received_at')
        if any(key in row for key in side_keys) and not all(key in row for key in side_keys):
            raise ValueError('Incomplete quote side timing')
        engine.apply_quote(row['bid'], row['ask'], row['timestamp'], row['received_at'],
                           processed_at=available,
                           side_times=[row[k] for k in side_keys] if all(k in row for k in side_keys) else None)
    else:
        raise ValueError('Unknown receipt kind')
    original = stamp(row['processed_at']) if row.get('processed_at') is not None else None
    if original is None or original < available:
        engine.conservative_availability_records += 1
    return engine


def empty_document(reason):
    return {'schema_version': 1, 'status': 'unavailable', 'reason': reason, 'source': {},
            'candles': [], 'footprints': [], 'profile': {'levels': [], 'total': 0},
            'liquidity': {'status': 'unavailable', 'levels': [], 'reason': reason},
            'features': {}, 'agents': [], 'coverage': {'accepted': 0, 'rejected': 0, 'issues': []},
            'research': {'status': 'unavailable', 'reason': 'No evaluated challenger', 'latest': None},
            'execution': {'status': 'disarmed', 'reason': 'Research model has no broker authority'}}


class WorkspaceRepository:
    """One bounded incremental reader per UI selection; serialized HTTP access."""
    def __init__(self, reports, *, receipt_observer=None):
        self.reports = Path(reports).resolve()
        self.receipt_observer = receipt_observer
        self.lock = threading.Lock()
        self.key = None
        self.engine = None
        self.offset = 0
        self.digest = hashlib.sha256()
        self.invalid = False
        self.file_identity = None
        self.finalized_identity = None
        self.receipt_snapshot = None

    def runs(self):
        result = []
        for folder, glob in ((self.reports/'practice-runs', 'practice-run-*'),
                             (self.reports, 'forward-paper-*'), (self.reports/'orderflow', 'orderflow-*')):
            if folder.is_symlink():
                continue
            for path in folder.glob(glob):
                if RUN.fullmatch(path.name) and not path.is_symlink() and path.resolve().parent == folder.resolve():
                    if (path/'receipts-manifest.json').exists() or (path/'receipts-manifest.json').is_symlink():
                        try:
                            receipt = receipt_path(path)
                        except (OSError, ValueError, TypeError):
                            receipt = None  # Keep a corrupt run visible as invalid.
                        result.append((path, receipt))
                    else:
                        receipt = safe_file(path/'receipts.jsonl', path)
                        if receipt.exists():
                            result.append((path, receipt))
        return sorted(result, key=lambda pair: pair[0].name.split('-', 2)[-1] if pair[0].name.startswith('practice-run') else pair[0].name.split('-', 1)[-1], reverse=True)[:60]

    def document(self, selected=None, now=None):
        supplied_clock = now is not None
        now = stamp(now or datetime.now(timezone.utc))
        with self.lock:
            if selected is not None and (not isinstance(selected, str) or not RUN.fullmatch(selected)):
                raise ValueError('Invalid run selection')
            runs = self.runs()
            summaries = [{'run_id': p.name, 'kind': p.name.split('-')[0]} for p, _ in runs]
            chosen = next((pair for pair in runs if pair[0].name == selected), None) if selected else next(iter(runs), None)
            if chosen is None:
                result = empty_document('No recorded market receipts' if selected is None else 'Run not found')
                return self._workflow({**result, 'runs': summaries}, now)
            path, receipt = chosen
            if receipt is None:
                self.key, self.invalid = str(path/'receipts-manifest.json'), True
                result = empty_document('Receipt manifest integrity/identity check failed; source preserved')
                result.update(status='invalid', runs=summaries)
                result['source'].update(run_id=path.name, integrity='invalid')
                return self._workflow(result, now)
            try:
                info = receipt.stat()
                if isinstance(receipt, ReceiptFile):
                    receipt.verify_active()
                    if self.key == str(receipt) and self.receipt_snapshot is not None:
                        previous = self.receipt_snapshot
                        if any(a != b for a, b in zip(previous.data['chunks'], receipt.data['chunks'])):
                            raise ValueError('Finalized receipt chunk descriptor changed')
                        if len(receipt.data['chunks']) < len(previous.data['chunks']):
                            raise ValueError('Finalized receipt inventory shrank')
                        if any(a != b for a, b in zip(previous.chunk_stats[:len(previous.data['chunks'])],
                                                     receipt.chunk_stats[:len(previous.data['chunks'])])):
                            raise ValueError('Finalized receipt chunk file changed')
                        receipt.verify_prior_prefix(previous)
            except (OSError, ValueError, TypeError):
                self.key, self.invalid = str(receipt), True
                result = empty_document('Receipt manifest integrity/identity check failed; source preserved')
                result.update(status='invalid', runs=summaries)
                result['source'].update(run_id=path.name, integrity='invalid')
                return self._workflow(result, now)
            if not supplied_clock:
                # Inventory/stat may take time on a growing capture. Freeze the
                # byte boundary first, then its real causal clock. Explicit
                # replay clocks remain untouched and deterministic.
                now = datetime.now(timezone.utc)
            if self.key != str(receipt):
                self.key, self.engine, self.offset = str(receipt), None, 0
                self.digest, self.invalid = hashlib.sha256(), False
                self.file_identity = (info.st_dev, info.st_ino)
                self.finalized_identity = None
                self.receipt_snapshot = None
                if self.receipt_observer is not None:
                    self.receipt_observer.reset()
            if (info.st_dev, info.st_ino) != self.file_identity or info.st_size < self.offset or info.st_size > receipt_limit(receipt):
                self.invalid = True
            final = any(safe_file(path/name, path).exists() for name in ('FINAL.json', 'STOPPED.json'))
            if final and isinstance(receipt, ReceiptFile) and not receipt.sealed:
                self.invalid = True
            pending_reason = None
            if not self.invalid:
                read = 0
                try:
                    with receipt.open('rb') as handle:
                        handle.seek(self.offset)
                        # Freeze this poll's byte high-water mark. Concurrent
                        # appends belong to the next poll, not a moving EOF that
                        # can make a fully consumed prefix look incomplete.
                        while read < MAX_READ and self.offset < info.st_size:
                            line = handle.readline(min(MAX_LINE+1, info.st_size-self.offset))
                            if not line:
                                break
                            if len(line) > MAX_LINE:
                                raise ValueError('Oversized receipt')
                            if not line.endswith(b'\n'):
                                pending_reason = 'partial_tail'
                                break  # Do not consume a concurrent partial append.
                            row = json.loads(line)
                            if not final and record_availability(row) > now:
                                pending_reason = 'future_receipt'
                                break  # Preserve future row unread until its causal cutoff.
                            self.engine = apply_record(self.engine, row)
                            self.offset += len(line)
                            read += len(line)
                            self.digest.update(line)
                            if self.receipt_observer is not None:
                                self.receipt_observer.capture(self.engine, row, {
                                    'run_id': path.name, 'receipt_sha256': self.digest.hexdigest(),
                                    'prefix_bytes': self.offset})
                        if self.offset < info.st_size and read >= MAX_READ:
                            pending_reason = 'byte_budget'
                except (OSError, ValueError, KeyError, TypeError, OverflowError):
                    self.invalid = True
            if isinstance(receipt, ReceiptFile) and not self.invalid:
                self.receipt_snapshot = receipt
            complete = self.offset == info.st_size
            integrity = 'prefix_only'
            if final and complete and not self.invalid:
                try:
                    if self.engine:
                        self.engine.depth_transport.require_complete()
                except ValueError:
                    self.invalid = True
                identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
                if self.finalized_identity is not None and identity != self.finalized_identity:
                    self.invalid = True
                elif self.finalized_identity is None:
                    try:
                        with receipt.open('rb') as handle:
                            final_hash = hashlib.file_digest(handle, 'sha256').hexdigest()
                        after = receipt_path(path).stat() if isinstance(receipt, ReceiptFile) else receipt.stat()
                        if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != identity or final_hash != self.digest.hexdigest():
                            raise ValueError('Finalized receipt changed during projection')
                        manifest = safe_file(path/'FINAL.json', path)
                        if manifest.exists():
                            with manifest.open('rb') as handle:
                                raw = handle.read(16*1024*1024+1)
                            if len(raw) > 16*1024*1024:
                                raise ValueError('Oversized final manifest')
                            final_data = json.loads(raw)
                            expected = final_data.get('receipts_sha256', final_data.get('receipt_sha256'))
                            if path.name.startswith('orderflow-') and expected is None:
                                raise ValueError('Order-flow final manifest is missing its receipt hash')
                            if expected is not None and expected != final_hash:
                                raise ValueError('Final manifest receipt hash mismatch')
                        self.finalized_identity = identity
                    except (OSError, ValueError, TypeError, AttributeError):
                        self.invalid = True
                integrity = 'finalized_bytes_verified' if not self.invalid else 'invalid'

            # Recorded archives are evaluated at their actual availability cutoff,
            # not made "live" merely because the browser opened them now.
            at = self.engine.available_at if final and self.engine and self.engine.available_at else now
            try:
                result = self.engine.snapshot(at, archived=final) if self.engine else empty_document('Waiting for valid trades')
            except (ValueError, TypeError, OverflowError):
                self.invalid = True
                result = empty_document('Unavailable or regressing stream time')
            if self.invalid:
                result = empty_document('Receipt integrity/identity check failed; source preserved')
                result['status'] = 'invalid'
            elif not complete:
                result['status'] = 'unavailable'
                result['reason'] = 'Reading bounded archive prefix; waiting for remaining receipts'
                for v in result['features'].values():
                    v.update(value=None, status='unavailable')
                result['liquidity'].update(status='unavailable', levels=[], reason='Incomplete archive prefix')
                for agent in result['agents']:
                    agent['status'] = 'unavailable'
            result.update(runs=summaries, as_of=at.isoformat())
            result['source'].update(run_id=path.name, receipt_sha256=self.digest.hexdigest(),
                                    prefix_bytes=self.offset, file_bytes=info.st_size, complete_read=complete,
                                    read_pending_reason=pending_reason, integrity=integrity)
            result['research'] = research_document(self.reports/'confluence')
            result['references'] = context_document(self.reports/'chart-context',
                                                     result['source'].get('contract_id'), at)
            return self._workflow(result, now)

    def _workflow(self, result, now):
        # Delayed import avoids the pipeline's shared receipt-reader dependency
        # forming a module initialization cycle. These projections never write.
        from .confluence_pipeline import pipeline_status
        from .confluence_status import shadow_status
        result['pipeline'] = pipeline_status(self.reports)
        result['shadow'] = shadow_status(self.reports, now)
        from .buildout_readiness import buildout_readiness
        result['readiness'] = buildout_readiness(result)
        return result


def research_document(folder):
    """Expose a small evaluated report, not executable models or private source data."""
    folder = Path(folder)
    unavailable = {'status': 'unavailable', 'reason': 'No evaluated challenger', 'latest': None}
    if folder.is_symlink():
        return unavailable
    paths = sorted((p for p in folder.glob('*/report.json') if not p.parent.is_symlink() and not p.is_symlink()),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    if not paths:
        return unavailable
    try:
        with paths[0].open('rb') as handle:
            raw = handle.read(16*1024*1024+1)
        if len(raw) > 16*1024*1024:
            return unavailable
        report = json.loads(raw)
        if not isinstance(report, dict):
            return unavailable
        claimed = report.pop('report_sha256', None)
        encoded = json.dumps(report, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()
        if claimed != hashlib.sha256(encoded).hexdigest() or report.get('schema_version') != 1:
            return unavailable
        if report.get('status') not in ('research_only', 'insufficient_data', 'holdout_already_consumed') or report.get('promotion_eligible') is not False:
            return unavailable
        # Trial details/weights stay local; verified summary stays bounded.
        public = {k: report[k] for k in ('schema_version', 'status', 'reason', 'dataset_sha256',
                   'input_file_sha256', 'source_status', 'split', 'selection', 'holdout_comparison',
                   'trial_summary', 'costs', 'session_count', 'limitations', 'promotion_eligible') if k in report}
        public['report_sha256'] = claimed
        if len(json.dumps(public, allow_nan=False)) > 262144:
            return unavailable
        return {'status': report['status'], 'reason': report.get('reason'), 'latest': public}
    except (OSError, ValueError, TypeError):
        return unavailable
