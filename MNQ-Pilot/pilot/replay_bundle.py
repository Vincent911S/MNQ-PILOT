"""Bounded, opt-in paper-engine traces and credential-free deterministic replay.

Bundles describe applied inputs, not provider delivery completeness. No pickle,
dynamic code, broker adapter, or writes to a source runtime journal are used.
"""
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from .backfill import prepare_history, seed_market
from .coverage_calendar import CoverageCalendar, default_calendar
from .domain import Print, stamp
from .engine import Engine
from .journal import Journal
from .market import Market
from .historical import validated_bars
from .market_data import TradeEvent
from .market_state import StreamEvidence, reset_market
from .sessions import PaperConfig, PRESETS, STRATEGIES
from .scalps import PROFILES

MAX_BYTES = 32 * 1024 * 1024
MAX_RECORDS = 50000
ACCOUNT = ('balance', 'floor', 'day', 'day_start', 'winning_days', 'day_count', 'loss_count', 'day_locked')
KINDS = {'stream', 'receipt', 'print', 'warmup', 'history', 'reset', 'gap_reset',
         'arm', 'pause', 'stop', 'halt', 'flatten'}
PAYLOADS = {'stream': {'evidence'}, 'receipt': {'event'}, 'print': {'receipt','controls'},
            'history': {'seam','applied_at','rows','contract_id','connection_id'}, 'halt': {'message'},
            'flatten': {'price','timestamp','reason'}}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def code_digest():
    # Normalize line endings so a Windows checkout and LF checkout identify alike.
    names = ('replay_bundle.py', 'server.py', 'engine.py', 'market.py', 'market_state.py',
             'backfill.py', 'domain.py', 'sessions.py', 'scalps.py', 'diagnostics.py',
             'readiness.py', 'coverage_calendar.py', 'historical.py', 'journal.py',
             'market_data.py', 'feeds.py', 'recording.py', 'history_plan.py', 'history_cache.py')
    return hashlib.sha256(b''.join(name.encode()+b'\0'+(Path(__file__).parent/name).read_bytes().replace(b'\r\n', b'\n') for name in names)).hexdigest()


def normalized(value):
    """UUID allocation and source labels are not economic or decision differences."""
    if isinstance(value, dict):
        return {k: normalized(v) for k, v in value.items() if k not in ('id', 'decision_id', 'source')}
    if isinstance(value, (list, tuple)):return [normalized(v) for v in value]
    return value


def outcome(engine, calendar, prior_decisions=(), prior_trades=()):
    return normalized({
        'market': engine.market.snapshot(),
        'readiness': engine.market.feature_readiness(calendar=calendar, paused=engine.data_paused),
        'account': {key: getattr(engine, key) for key in ACCOUNT},
        'armed': engine.armed, 'halt': engine.halt, 'data_paused': engine.data_paused,
        'pending': engine.pending, 'position': engine.position,
        'decisions': [d for d in engine.journal.decisions() if d['id'] not in prior_decisions],
        'trades': [t for t in engine.journal.trades() if t['id'] not in prior_trades],
    })


@dataclass(frozen=True)
class BundleRecord:
    ordinal: int
    kind: str
    payload: dict

    def __post_init__(self):
        if type(self.ordinal) is not int or self.ordinal < 1 or self.kind not in KINDS or not isinstance(self.payload, dict):
            raise ValueError('Invalid replay record')
        if set(self.payload) != PAYLOADS.get(self.kind,set()):raise ValueError('Invalid replay record payload')


class BundleCapture:
    """In-memory observer. Any loss invalidates export without interrupting trading."""
    def __init__(self, engine, contract_id):
        if engine.position or engine.pending or engine.market.last or engine.last_timestamp or engine.armed:
            raise ValueError('Capture requires a fresh, flat, disarmed engine before its first epoch')
        if not isinstance(engine.cfg, PaperConfig) or not contract_id:
            raise ValueError('Capture requires identified local-paper inputs')
        self.engine = engine
        self.calendar = default_calendar()
        self.prior_decisions = {d['id'] for d in engine.journal.decisions()}
        self.prior_trades = {t['id'] for t in engine.journal.trades()}
        self.header = {'format': 'mnq-pilot-replay', 'version': 1, 'contract_id': contract_id,
                       'provider': 'projectx', 'created_at': datetime.now(timezone.utc).isoformat(),
                       'config': asdict(engine.cfg), 'account': {k: getattr(engine, k) for k in ACCOUNT},
                       'calendar': self.calendar.spec, 'code_sha256': code_digest(),
                       'units': {'price': 'index_points', 'volume': 'contracts', 'time': 'UTC'},
                       'basis': 'applied paper-engine inputs; historical OHLCV remains approximate'}
        self.records = [];self.receipts = {};self.bytes = len(canonical(self.header));self.error = None;self.expected = None

    def invalidate(self, reason):
        self.error = self.error or reason
        self.receipts.clear()

    def append(self, kind, **payload):
        if self.error or self.expected is not None:return
        try:
            record = asdict(BundleRecord(len(self.records)+1, kind, payload))
            encoded = canonical(record)
            if len(self.records) >= MAX_RECORDS or self.bytes+len(encoded) > MAX_BYTES//2:
                self.invalidate('Capture limit reached; partial bundles cannot be exported');return
            self.records.append(json.loads(encoded));self.bytes += len(encoded)
        except Exception:
            self.invalidate('Capture serialization failed; bundle is incomplete')

    def receipt(self, event, p):
        self.append('receipt', event=asdict(event) | {'timestamp': event.timestamp.isoformat(), 'received_at': event.received_at.isoformat()})
        if not self.error and self.expected is None:self.receipts[id(p)] = (p, f'{event.connection_id}:{event.sequence}')

    def printed(self, p):
        if self.error or self.expected is not None:return
        entry = self.receipts.pop(id(p), None)
        if entry is None or entry[0] is not p:
            self.invalidate('Applied print has no recorded receipt identity');return
        e = self.engine
        self.append('print', receipt=entry[1], controls={'armed': e.armed, 'halt': e.halt,
                    'data_paused': e.data_paused, 'scalp_profile': e.cfg.scalp_profile,
                    'allowed_strategies': sorted(e.allowed_strategies) if e.allowed_strategies is not None else None})

    def finish(self):
        if self.error or self.expected is not None:return
        try:self.expected=json.loads(canonical(outcome(self.engine,self.calendar,self.prior_decisions,self.prior_trades)))
        except Exception:self.invalidate('Final outcome capture failed')
        self.receipts.clear()

    def export(self):
        if self.error:raise ValueError(self.error)
        if self.expected is None or not self.records or not any(r['kind']=='stop' for r in self.records):
            raise ValueError('Stop the captured feed before exporting its final outcome')
        payload = {'header': self.header, 'records': self.records,
                   'expected': self.expected}
        document = {'payload': payload, 'sha256': digest(payload)}
        if len(canonical(document)) > MAX_BYTES:raise ValueError('Bundle exceeds the export size limit')
        return document


def read_bundle(path):
    with Path(path).open('rb') as stream:
        data = stream.read(MAX_BYTES+1)
    if len(data) > MAX_BYTES:raise ValueError('Bundle exceeds the size limit')
    return json.loads(data)


def replay_bundle(document):
    """Replay only into disposable memory; reject drift and incomplete evidence."""
    if len(canonical(document)) > MAX_BYTES:raise ValueError('Bundle exceeds the size limit')
    payload = document['payload']
    if set(document) != {'payload', 'sha256'} or digest(payload) != document['sha256']:
        raise ValueError('Bundle checksum mismatch')
    if set(payload) != {'header', 'records', 'expected'}:raise ValueError('Invalid bundle sections')
    h = payload['header']
    if h['format'] != 'mnq-pilot-replay' or type(h['version']) is not int or h['version'] != 1 or h['provider'] != 'projectx':
        raise ValueError('Unsupported replay bundle version/provider')
    if h['code_sha256'] != code_digest():raise ValueError('Replay code differs from capture; use the recorded code revision')
    cfg = PaperConfig(**h['config']).validate()
    if cfg.paper_session not in PRESETS or cfg.paper_strategy not in STRATEGIES or cfg.scalp_profile not in PROFILES:
        raise ValueError('Invalid recorded paper configuration')
    if set(h['account']) != set(ACCOUNT):raise ValueError('Incomplete initial account state')
    calendar = CoverageCalendar(h['calendar'])
    records = payload['records']
    if not records or len(records)>MAX_RECORDS:raise ValueError('Invalid replay record count')
    with closing(Journal(':memory:')) as journal:
        journal.save('account', h['account'])
        engine = Engine(cfg, journal, 'replay')
        epoch = None;epochs = set();sequence = 0;receipts = {};used = set();stopped = False;history_seam = None
        for ordinal, value in enumerate(records, 1):
            record = BundleRecord(**value);kind, p = record.kind, record.payload
            if record.ordinal != ordinal:raise ValueError('Missing or reordered replay records')
            if stopped and kind != 'stream':raise ValueError('Applied input after capture stop')
            if kind == 'stream':
                raw = dict(p['evidence']);raw.pop('sequence_basis', None)
                evidence = StreamEvidence(**raw)
                if evidence.contract_id != h['contract_id']:raise ValueError('Mixed bundle contract identities')
                if evidence.kind == 'epoch_started':
                    if stopped or evidence.connection_id in epochs or evidence.last_sequence != 0:
                        raise ValueError('Invalid replay epoch start')
                    epoch = evidence.connection_id;epochs.add(epoch);sequence = 0
                elif evidence.connection_id != epoch or evidence.last_sequence != sequence:
                    raise ValueError('Gap evidence does not match the receipt watermark')
            elif kind == 'receipt':
                event = TradeEvent(**p['event'])
                if event.contract_id != h['contract_id'] or event.connection_id != epoch or event.sequence != sequence+1:
                    raise ValueError('Mixed, missing or out-of-order receipt identity')
                sequence = event.sequence;receipts[f'{epoch}:{sequence}'] = event
            elif kind == 'print':
                identity = p['receipt'];event = receipts.get(identity)
                if event is None or identity in used or event.connection_id != epoch:
                    raise ValueError('Missing, duplicate or obsolete applied receipt')
                if history_seam is not None and event.timestamp < history_seam:
                    raise ValueError('Applied receipt overlaps seeded historical coverage')
                used.add(identity)
                controls = p['controls']
                if set(controls) != {'armed', 'halt', 'data_paused', 'scalp_profile', 'allowed_strategies'}:
                    raise ValueError('Invalid replay controls')
                if type(controls['armed']) is not bool or type(controls['data_paused']) is not bool or controls['scalp_profile'] not in PROFILES:
                    raise ValueError('Invalid replay control values')
                if controls['halt'] is not None and not isinstance(controls['halt'], str):raise ValueError('Invalid halt')
                allowed = controls['allowed_strategies']
                if allowed is not None and (not isinstance(allowed, list) or any(not isinstance(v, str) for v in allowed)):
                    raise ValueError('Invalid strategy selection')
                engine.armed = controls['armed'];engine.halt = controls['halt'];engine.data_paused = controls['data_paused']
                engine.cfg.scalp_profile = controls['scalp_profile'];engine.allowed_strategies = set(allowed) if allowed is not None else None
                engine.on_print(event.to_print())
            elif kind == 'history':
                if not epoch or p['connection_id'] != epoch or p['contract_id'] != h['contract_id']:
                    raise ValueError('Historical context has a mismatched contract/epoch')
                if engine.position:raise ValueError('Historical reseed cannot replace an open position')
                seam = stamp(p['seam'])
                if stamp(p['applied_at']) < seam:raise ValueError('Historical handoff uses future candles')
                if len(p['rows'])>30000:raise ValueError('Historical context exceeds the row limit')
                if any(type(b['volume']) is not int or b.get('delta',0)!=0 or b.get('classified',0)!=0 for b in p['rows']):
                    raise ValueError('Historical OHLCV cannot supply classified order flow')
                rows = list(validated_bars(p['rows']))
                context = prepare_history(rows, seam)
                engine.market = Market(cfg);seed_market(engine.market, context);history_seam = seam
            elif kind == 'warmup':
                if engine.position:raise ValueError('Warmup cannot block an open position')
                engine.armed = False;engine.cancel_pending('Historical warmup')
            elif kind == 'reset':engine.market = Market(cfg);history_seam = None
            elif kind == 'gap_reset':
                engine.cancel_pending('Data gap cancelled the pending entry');engine.data_paused = True
                if engine.position:engine.position['data_gap'] = True
                reset_market(engine);history_seam = None
            elif kind == 'arm':engine.halt = None;engine.armed = True
            elif kind == 'pause':engine.armed = False;engine.cancel_pending('Entries paused by user')
            elif kind == 'halt':engine.halt_now(p['message'])
            elif kind == 'flatten':engine.close_all(p['price'], stamp(p['timestamp']), p['reason'])
            elif kind == 'stop':
                engine.armed = False;engine.cancel_pending('Feed stopped');stopped = True
        if not stopped or not epochs:raise ValueError('Incomplete capture lifecycle')
        actual = outcome(engine, calendar)
        matches = canonical(actual) == canonical(payload['expected'])
        return {'mode': 'offline_applied_input_replay', 'schema_version': 1, 'parity': matches,
                'records': len(records), 'applied_prints': len(used), 'epochs': len(epochs),
                'contract_id': h['contract_id'], 'outcome': actual,
                'warning': 'Applied-input parity does not prove provider completeness or strategy performance.'}
