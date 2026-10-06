"""Append-only, hash-chained Practice evidence and passive cross-run review."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid

from .domain import stamp

RUN = re.compile(r'practice-run-\d{8}T\d{6}Z-[a-f0-9]{8}')
REPLACE_DELAYS = (.01, .02, .04)  # At most 70 ms; no broker/journal retries.


class CheckpointError(OSError):
    """Sanitized local storage failure; never includes payloads or full paths."""
    def __init__(self, error, operation, path, attempts):
        self.diagnostic = {
            'exception': type(error).__name__, 'operation': operation,
            'artifact': path.name if path.name in ('status.json', 'candidate-manifest.json') else 'checkpoint',
            'errno': error.errno, 'winerror': getattr(error, 'winerror', None),
            'attempts': attempts,
        }
        super().__init__(f"Checkpoint {operation} failed: {self.diagnostic['artifact']} "
                         f"({type(error).__name__}, errno={error.errno}, "
                         f"winerror={getattr(error, 'winerror', None)})")


def error_diagnostic(error):
    if isinstance(error, CheckpointError):
        return dict(error.diagnostic)
    result = {'exception': type(error).__name__}
    from .projectx_rejection import safe_diagnostic
    provider = safe_diagnostic(getattr(error, 'diagnostic', None))
    if provider:
        result['provider'] = provider
    if isinstance(error, OSError):
        result.update(errno=error.errno, winerror=getattr(error, 'winerror', None))
        # Identify the failing application operation without exception prose,
        # absolute paths, provider response bodies or frame locals.
        trace = error.__traceback__
        while trace:
            file = Path(trace.tb_frame.f_code.co_filename).name
            if file in ('practice_candidate.py', 'practice_records.py'):
                result.update(module=file, operation=trace.tb_frame.f_code.co_name,
                              line=trace.tb_lineno)
            trace = trace.tb_next
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def write_once(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, allow_nan=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())


def checkpoint(path, value):
    path = Path(path)
    # Same directory preserves atomic rename. Exclusive unique staging prevents
    # collisions with an old failed snapshot; failed staging remains evidence.
    tmp = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    operation = 'create_temp'
    try:
        with tmp.open('x', encoding='utf-8', newline='\n') as stream:
            operation = 'write_temp'
            json.dump(value, stream, allow_nan=False)
            stream.flush()
            operation = 'fsync_temp'
            os.fsync(stream.fileno())
    except OSError as error:
        raise CheckpointError(error, operation, path, 1) from None
    for attempt in range(len(REPLACE_DELAYS) + 1):
        try:
            tmp.replace(path)
            return
        except OSError as error:
            # Windows read handles/AV/sync can temporarily deny replacement.
            # Genuine ACL errors also stop after this short bound. Disk-full,
            # write/fsync and non-Windows failures are never retried here.
            if (isinstance(error, PermissionError) and
                    getattr(error, 'winerror', None) in (5, 32, 33) and
                    attempt < len(REPLACE_DELAYS)):
                time.sleep(REPLACE_DELAYS[attempt])
                continue
            raise CheckpointError(error, 'replace', path, attempt + 1) from None


def artifact(run, name, limit=32*1024*1024):
    path = run/name
    if path.resolve().parent != run.resolve() or path.stat().st_size > limit:
        raise ValueError('Invalid Practice artifact')
    return json.loads(path.read_text(encoding='utf-8'))


def run_paths(root):
    root = Path(root).resolve()
    return sorted(p for p in root.glob('practice-run-*')
                  if RUN.fullmatch(p.name) and p.is_dir() and p.resolve().parent == root)


def verified_events(run):
    path = run/'events.jsonl'
    if path.resolve().parent != run.resolve() or path.stat().st_size > 64*1024*1024:
        raise ValueError('Invalid Practice journal')
    previous, count, result = '0'*64, 0, []
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            claimed = row.pop('hash')
            count += 1
            if row['sequence'] != count or row['previous'] != previous or digest(row) != claimed:
                raise ValueError('Practice journal integrity failed')
            previous = claimed
            result.append({**row, 'hash': claimed})
    return result


def retained_runs(root, account_id=None, *, verify_receipts=True):
    results = []
    for path in run_paths(root):
        plan = artifact(path, 'plan.json')
        if account_id is not None and plan['policy']['account_id'] != account_id:
            continue
        events = verified_events(path)
        if not events or events[0]['event'] != 'plan' or events[0]['data']['digest'] != digest(plan):
            raise ValueError('Run plan does not match journal')
        final = artifact(path, 'FINAL.json') if (path/'FINAL.json').exists() else None
        if final:
            if not events or events[-1]['event'] != 'final' or digest(final) != events[-1]['data']['digest']:
                raise ValueError('Final report does not match journal')
            if verify_receipts:
                raw_path = path/'receipts.jsonl'
                if raw_path.resolve().parent != path.resolve():
                    raise ValueError('Receipt file outside run')
                checksum = hashlib.sha256()
                with raw_path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024*1024), b''):
                        checksum.update(chunk)
                if checksum.hexdigest() != final['receipt_sha256']:
                    raise ValueError('Retained receipt integrity failed')
        unfinished = {'status': 'review_required', 'reconciled_flat': False}
        if not final and (path/'status.json').exists():
            live = artifact(path, 'status.json')
            age = (datetime.now(timezone.utc) - stamp(live['snapshot_at'])).total_seconds()
            if -1 <= age <= 10 and live.get('status') in ('running', 'preview'):
                unfinished['status'] = live['status']
        resolution = None
        if (path/'RESOLUTION.json').exists():
            from .practice_resolution import validate_resolution
            resolution = artifact(path, 'RESOLUTION.json')
            validate_resolution(path, plan, final, events, resolution)
            archive = path/'resolved-reservation.json'
            if archive.resolve().parent != path.resolve():
                raise ValueError('Resolved reservation outside run')
            raw = archive.read_bytes()
            if (hashlib.sha256(raw).hexdigest() != resolution['reservation_sha256'] or
                    json.loads(raw) != {'run_id': path.name, 'account_id': plan['policy']['account_id']}):
                raise ValueError('Resolved reservation mismatch')
        results.append({'run_id': path.name, 'mode': plan['mode'], 'plan': plan,
                        **(final or unfinished),
                        'resolution_verified': resolution is not None, 'resolution': resolution,
                        'at': plan['created_at']})
    return results


class RunJournal:
    def __init__(self, root, policy, mode, clock=None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.path = self.root/('practice-run-' + self.clock().strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8])
        self.previous, self.sequence = '0'*64, 0
        self.used = set()
        self.receipt_hash = hashlib.sha256()
        self.receipt_count = 0
        self.last_receipt_flush = self.clock()
        self.reservation = None
        self.file = self.receipts = None
        self.mode = mode
        try:
            if mode == 'execute':
                self.reservation = self.root/f'account-{policy.account_id}.reservation.json'
                write_once(self.reservation, {'run_id': self.path.name, 'account_id': policy.account_id})
            # A normal refused second launch must not expose a malformed run.
            self.path.mkdir(exist_ok=False)
            self.file = (self.path/'events.jsonl').open('x', encoding='utf-8', newline='\n')
            self.receipts = (self.path/'receipts.jsonl').open('x', encoding='utf-8', newline='\n')
        except BaseException:
            if self.file:
                self.file.close()
            if self.receipts:
                self.receipts.close()
            raise

    def receipt(self, value):
        raw = json.dumps(value, allow_nan=False) + '\n'
        self.receipts.write(raw)
        self.receipt_hash.update(raw.encode())
        self.receipt_count += 1
        if (self.clock() - self.last_receipt_flush).total_seconds() >= 1:
            self.receipts.flush()
            os.fsync(self.receipts.fileno())
            self.last_receipt_flush = self.clock()

    def append(self, event, **data):
        row = {'sequence': self.sequence + 1, 'previous': self.previous,
               'at': self.clock().isoformat(), 'event': event, 'data': data}
        row['hash'] = digest(row)
        self.file.write(json.dumps(row, allow_nan=False) + '\n')
        self.file.flush()
        os.fsync(self.file.fileno())
        self.sequence, self.previous = row['sequence'], row['hash']

    def intent(self, key, path, payload):
        if key in self.used:
            raise ValueError('Mutation was already attempted; do not retry')
        self.used.add(key)
        self.append('mutation_intent', key=key, endpoint=path, payload=payload)

    def finish(self, result):
        self.receipts.flush()
        os.fsync(self.receipts.fileno())
        result.update(receipt_sha256=self.receipt_hash.hexdigest(), receipt_count=self.receipt_count)
        write_once(self.path/'FINAL.json', result)
        self.append('final', digest=digest(result))
        # Release only after a durable, reconciled-flat final. Preserve the
        # reservation bytes inside the run instead of deleting its evidence.
        if self.reservation and result.get('reconciled_flat') and result['status'] == 'stopped':
            self.reservation.rename(self.path/'released-reservation.json')

    def close(self):
        self.file.close()
        self.receipts.close()


def review_runs(records):
    """Descriptive review only. Never chooses parameters or writes configuration."""
    executed = [r for r in records if r.get('mode') == 'execute']
    complete = [r for r in executed if r.get('status') == 'stopped' and r.get('reconciled_flat')]
    active = [r for r in executed if r.get('status') == 'running']
    resolved = [r for r in executed if r.get('resolution_verified') and r.get('status') == 'review_required']
    unresolved = len(executed) - len(complete) - len(active) - len(resolved)
    trades = [t for r in complete for t in r.get('trades', [])]
    days = {r.get('trading_day') for r in complete}
    losses = [t for t in trades if t['net'] < 0]
    wins = [t for t in trades if t['net'] > 0]
    observations = [f'{len(executed)} execution runs retained; {unresolved} require review; {len(active)} in progress.',
                    f'{len(trades)} reconciled trades across {len(days)} trading sessions.']
    if resolved:
        zero = sum(r['resolution']['status'] == 'zero_order_reconciled' for r in resolved)
        manual = sum(r['resolution']['status'] == 'manual_trade_reconciled' for r in resolved)
        interrupted = sum(r['resolution']['status'] == 'interrupted_trade_reconciled' for r in resolved)
        if interrupted:
            observations.append(f'{interrupted} trades with interrupted management financially reconciled; excluded from strategy performance.')
        rejected = sum(r['resolution']['status'] == 'rejected_entry_reconciled' for r in resolved)
        setup = sum(r['resolution']['status'] == 'expired_setup_reconciled' for r in resolved)
        if setup:
            observations.append(f'{setup} expired startups reconciled before preflight; no orders attempted.')
        provider_setup = sum(r['resolution']['status'] == 'provider_setup_reconciled' for r in resolved)
        if provider_setup:
            observations.append(f'{provider_setup} provider setup failures reconciled before completed preflight; no orders attempted.')
        if zero:
            observations.append(f'{zero} failed zero-order runs reconciled; original outcomes retained.')
        if rejected:
            observations.append(f'{rejected} rejected entries reconciled with no fills; attempts retained in account limits.')
        if manual:
            observations.append(f'{manual} manually intervened trades financially reconciled; excluded from strategy performance.')
    proposals = []
    if unresolved:
        proposals.append('Reconcile interrupted or uncertain executions before another order run.')
    if len(days) < 20 or len(trades) < 30:
        proposals.append('Collect additional prospectively frozen sessions; evidence is insufficient for promotion.')
    if trades:
        observations.append(f"Verified closed net ${sum(t['net'] for t in trades):.2f}; {len(wins)} wins / {len(losses)} losses.")
        observations.append(f"Mean entry slippage {sum(t.get('entry_slippage_ticks', 0) for t in trades)/len(trades):.2f} ticks.")
        if sum(t['net'] for t in trades) < 0:
            proposals.append('Investigate costs and session dependence offline; retain losing evidence unchanged.')
    cohorts = {}
    for r in complete:
        identity = digest({'source': r.get('plan', {}).get('source_sha256'),
                           'policy': r.get('plan', {}).get('policy'),
                           'fee_version': r.get('fee_version')})
        cohort = cohorts.setdefault(identity, {'runs': [], 'trades': 0, 'net': 0.})
        cohort['runs'].append(r.get('run_id'))
        cohort['trades'] += len(r.get('trades', []))
        cohort['net'] = round(cohort['net'] + sum(t['net'] for t in r.get('trades', [])), 2)
    return {'version': 'practice-review-v1', 'status': 'insufficient_evidence',
            'observations': observations, 'proposals': proposals, 'auto_promotion': False,
            'cohorts': cohorts, 'input_digests': {r.get('run_id', str(i)): digest(r) for i, r in enumerate(records)}}
