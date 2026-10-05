"""User-operated, bounded live-data collector for frozen paper research only."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import threading
import time
import uuid

from .credentials import collect_credentials
from .domain import Config, NY
from .forward_paper import ForwardStudy, VERSION, file_digest, load_candidates
from .market_data import TradeEvent
from .projectx import ProjectX, ProjectXError, TradeStream
from .sessions import paper_config
from .strategy_search import write_once

ROOT = Path(__file__).resolve().parents[1]


class MarketOnlyClient(ProjectX):
    ROUTES = frozenset({'Auth/loginKey', 'Contract/available'})

    def call(self, path, payload):
        if path not in self.ROUTES:
            raise ProjectXError('Forward research permits market data only')
        return super().call(path, payload)

    def _request(self, path, payload):
        if path not in self.ROUTES:
            raise ProjectXError('Forward research transport refuses this endpoint')
        return super()._request(path, payload)


def utcnow():
    return datetime.now(timezone.utc)


def checkpoint(path, report):
    temporary = path.with_suffix('.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump(report, stream, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hours', type=float, default=20)
    parser.add_argument('--max-events', type=int, default=2_000_000)
    parser.add_argument('--session', choices=('ny', 'all'), default='ny')
    args = parser.parse_args(argv)
    if not 0 < args.hours <= 24 or not 1 <= args.max_events <= 2_000_000:
        parser.error('Bounded run requires 0–24 hours and 1–2,000,000 events')
    specs, shortlist_hash = load_candidates(ROOT / 'config' / 'forward-shortlist.json')
    frozen = json.loads((ROOT / 'config' / 'forward-settings.json').read_text())
    cfg = paper_config(Config(**frozen), args.session, 'scalp')
    cfg.validate()
    output = ROOT / 'reports' / ('forward-paper-' + utcnow().strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8])
    output.mkdir(parents=True, exist_ok=False)
    start = utcnow()
    write_once(output / 'plan.json', {
        'version': VERSION, 'created_at': start.isoformat(), 'candidates': [asdict(s) for s in specs],
        'shortlist_sha256': shortlist_hash, 'settings': asdict(cfg),
        'max_hours': args.hours, 'max_events': args.max_events,
        'contract_policy': 'unique active MNQ; pinned per run; no roll or historical backfill',
        'warmup': 'observed complete minutes only; no missing opening range or VWAP anchor is invented',
        'paper_session': args.session,
        'session_comparison': 'extended-session experiment; not NY baseline' if args.session == 'all' else 'NY baseline',
        'study_policy': 'all eighteen fixed candidates, no selection or parameter adaptation',
        'broker_orders_enabled': False, 'promotion_eligible': False,
        'code_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'pilot').glob('*.py')}})
    client = stream = worker = study = None
    records = None
    events = queue.Queue(maxsize=10000)
    overflow = threading.Event()
    epoch = None
    sequence = 0
    stop_reason = 'duration_limit'

    def enqueue(value):
        try:
            events.put_nowait(value)
        except queue.Full:
            overflow.set()

    def new_epoch():
        nonlocal epoch, sequence
        epoch, sequence = uuid.uuid4().hex, 0
        enqueue({'kind': 'boundary', 'reason': 'acknowledged_connection', 'at': utcnow().isoformat()})

    def trade(p):
        nonlocal sequence
        if epoch is None:
            overflow.set()
            return
        sequence += 1
        event = TradeEvent(contract['id'], epoch, sequence, utcnow(), p.timestamp, p.price, p.volume, p.side)
        enqueue({'kind': 'trade', 'event': event.metadata()})

    try:
        print('PAPER RESEARCH ONLY. No account access or broker order permission.')
        print('Output:', output, flush=True)
        username, key = collect_credentials()
        client = MarketOnlyClient(username, key)
        del username, key
        contract = client.select_mnq()
        write_once(output / 'contract.json', {k: contract[k] for k in ('id', 'name', 'tickSize', 'tickValue')})
        study = ForwardStudy(cfg, specs, contract['id'], utcnow())
        records = (output / 'inputs.jsonl').open('x', encoding='utf-8', newline='\n')
        stream = TradeStream(client, contract['id'], trade, lambda _: None,
                             lambda _: enqueue({'kind': 'boundary', 'reason': 'stream_fault', 'at': utcnow().isoformat()}),
                             on_disconnect=lambda _: enqueue({'kind': 'boundary', 'reason': 'disconnect', 'at': utcnow().isoformat()}),
                             on_epoch=new_epoch)
        worker = threading.Thread(target=stream.run, name='forward-market-stream', daemon=True)
        worker.start()
        print('Collecting', contract['name'], 'for 18 isolated paper candidates. Ctrl+C stops safely.', flush=True)
        print('Session:', args.session, '; rolling candidates warm up from now. Opening/VWAP candidates require their full anchor history.', flush=True)
        deadline = time.monotonic() + args.hours * 3600
        next_report, next_flush = time.monotonic(), time.monotonic()
        count = 0
        while time.monotonic() < deadline:
            now = utcnow()
            if overflow.is_set():
                stop_reason = 'queue_overflow'
                break
            if count >= args.max_events:
                stop_reason = 'event_limit'
                break
            if not worker.is_alive() and events.empty():
                stop_reason = 'stream_worker_stopped'
                break
            try:
                row = events.get(timeout=.5)
            except queue.Empty:
                row = None
            processed = utcnow()
            if row:
                row['processed_at'] = processed.isoformat()
                records.write(json.dumps(row, allow_nan=False) + '\n')
                count += 1
                if row['kind'] == 'boundary':
                    study.boundary(row['reason'], row['at'])
                else:
                    value = dict(row['event'])
                    value.pop('event_id')
                    study.accept(TradeEvent(**value), processed)
            if study.previous and (processed-study.previous.received_at).total_seconds() > cfg.stale_seconds:
                row = {'kind': 'boundary', 'reason': 'receipt_silence', 'at': processed.isoformat(), 'processed_at': processed.isoformat()}
                records.write(json.dumps(row) + '\n')
                study.boundary(row['reason'], processed)
            if time.monotonic() >= next_flush:
                records.flush()
                os.fsync(records.fileno())
                next_flush = time.monotonic()+1
            if time.monotonic() >= next_report:
                checkpoint(output/'status.json', study.report())
                print(f'Observed eligible prints: {study.count}; censored candidates: {len(study.censored)}; local time: {now.astimezone(NY):%H:%M:%S} NY', flush=True)
                next_report = time.monotonic()+30
            local = now.astimezone(NY)
            if args.session == 'ny' and study.count and (local.hour, local.minute) >= (15, 56):
                stop_reason = 'rth_end'
                break
    except KeyboardInterrupt:
        stop_reason = 'operator_stop'
    except Exception as error:
        stop_reason = 'error_' + type(error).__name__
        # Provider exception text and credentials must never enter artifacts.
        print('Stopped:', stop_reason, flush=True)
    finally:
        if stream:
            stream.stop()
        if worker:
            worker.join(timeout=20)
            if worker.is_alive():
                stop_reason = 'stream_shutdown_timeout'
        if records:
            records.flush()
            os.fsync(records.fileno())
            records.close()
        if study:
            try:
                report = study.report(final=True)
                report['stop_reason'] = stop_reason
                report['inputs_sha256'] = file_digest(output/'inputs.jsonl')
                write_once(output/'FINAL.json', report)
            finally:
                study.close()
        write_once(output/'STOPPED.json', {'reason': stop_reason, 'at': utcnow().isoformat(),
                                         'broker_orders_enabled': False, 'pending_queue_events': events.qsize()})
        if client:
            client.api_key = client.username = client.token = None
    print('Forward run stopped:', stop_reason, '\nEvidence:', output)
    return 1 if stop_reason.startswith('error_') or stop_reason in ('queue_overflow', 'stream_shutdown_timeout', 'stream_worker_stopped') else 0


if __name__ == '__main__':
    raise SystemExit(main())
