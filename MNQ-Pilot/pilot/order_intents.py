"""Durable, fail-closed intent records for an explicitly enabled adapter.

No broker I/O lives here. Existing runtime journals are never migrated.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import math
from pathlib import Path
import sqlite3

from .agent_contracts import FrozenMap, freeze, stable_id, stable_json
from .domain import TICK


class IntentError(RuntimeError):
    pass


def utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('an aware timestamp is required')
    return value.astimezone(timezone.utc)


def text_id(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError('nonempty trimmed identity required')


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError('invalid integer')


class IntentState(str, Enum):
    PREPARED = 'prepared'
    DISPATCHING = 'dispatching'
    ACKNOWLEDGED = 'acknowledged'
    UNKNOWN = 'unknown'
    RECONCILIATION_REQUIRED = 'reconciliation_required'
    PARTIALLY_FILLED = 'partially_filled'
    FILLED = 'filled'
    CLOSED = 'closed'


@dataclass(frozen=True)
class OrderIntent:
    account_id: int
    contract_id: str
    decision_id: str
    risk_id: str
    config_digest: str
    code_version: str
    created_at: datetime
    expires_at: datetime
    plan: FrozenMap
    mode: str = 'practice'

    def __post_init__(self):
        integer(self.account_id, 1)
        for name in ('contract_id', 'decision_id', 'risk_id', 'config_digest', 'code_version'):
            text_id(getattr(self, name))
        if len(self.config_digest) != 64 or any(c not in '0123456789abcdef' for c in self.config_digest):
            raise ValueError('invalid config digest')
        if self.mode != 'practice':
            raise ValueError('this intent schema supports Practice only')
        object.__setattr__(self, 'created_at', utc(self.created_at))
        object.__setattr__(self, 'expires_at', utc(self.expires_at))
        if self.expires_at <= self.created_at:
            raise ValueError('intent validity interval is empty')
        plan = freeze(self.plan)
        if not isinstance(plan, FrozenMap):
            raise ValueError('plan must be a mapping')
        integer(plan['quantity'], 1)
        if type(plan['side']) is not int or plan['side'] not in (-1, 1):
            raise ValueError('invalid side')
        if plan.get('kind', 'continuation') != 'continuation':
            raise ValueError('research/scalp plans cannot become Practice intents')
        prices = [plan['entry'], plan['stop']]
        targets = plan['targets']
        if not isinstance(targets, tuple) or not targets:
            raise ValueError('native bracket targets required')
        for target in targets:
            integer(target['quantity'], 1)
            if target.get('filled', 0) != 0:
                raise ValueError('new intent cannot contain previously filled targets')
            prices.append(target['price'])
        for price in prices:
            if (type(price) not in (int, float) or not math.isfinite(price) or price <= 0
                    or abs(price / TICK - round(price / TICK)) > 1e-6):
                raise ValueError('prices must be finite, positive and tick aligned')
        if ((plan['entry'] - plan['stop']) * plan['side'] <= 0 or
                any((t['price'] - plan['entry']) * plan['side'] <= 0 for t in targets)):
            raise ValueError('invalid native bracket geometry')
        if sum(t['quantity'] for t in targets) != plan['quantity']:
            raise ValueError('basket quantities do not match')
        object.__setattr__(self, 'plan', plan)

    @property
    def intent_id(self):
        # Different payloads for the same decision must collide and be refused.
        return stable_id('intent', (self.account_id, self.contract_id, self.decision_id))

    def tag(self, leg):
        integer(leg)
        if leg >= len(self.plan['targets']):
            raise ValueError('unknown leg')
        return f'pilot-{self.intent_id.split(":")[1][:24]}-{leg}'


@dataclass(frozen=True)
class LegReadback:
    tag: str
    order_id: int
    quantity: int
    filled_quantity: int
    status: str
    contract_id: str
    side: int

    def __post_init__(self):
        text_id(self.tag)
        text_id(self.contract_id)
        if type(self.side) is not int or self.side not in (-1, 1):
            raise ValueError('invalid readback side')
        integer(self.order_id, 1)
        integer(self.quantity, 1)
        integer(self.filled_quantity)
        if self.filled_quantity > self.quantity:
            raise ValueError('fill exceeds order size')
        if self.status not in ('working', 'filled', 'cancelled', 'rejected'):
            raise ValueError('unknown normalized broker status')
        if self.status == 'filled' and self.filled_quantity != self.quantity:
            raise ValueError('filled status requires full fill evidence')
        if self.status == 'rejected' and self.filled_quantity:
            raise ValueError('rejected order cannot contain fills')


@dataclass(frozen=True)
class ReconciliationEvidence:
    intent_id: str
    account_id: int
    contract_id: str
    evidence_id: str
    captured_at: datetime
    legs: tuple[LegReadback, ...]
    account_position_quantity: int
    account_open_order_count: int
    account_snapshot_complete: bool = False

    def __post_init__(self):
        for name in ('intent_id', 'contract_id', 'evidence_id'):
            text_id(getattr(self, name))
        integer(self.account_id, 1)
        integer(self.account_position_quantity)
        integer(self.account_open_order_count)
        if type(self.account_snapshot_complete) is not bool:
            raise ValueError('explicit account readback completeness required')
        object.__setattr__(self, 'captured_at', utc(self.captured_at))
        if not isinstance(self.legs, (list, tuple)) or any(not isinstance(x, LegReadback) for x in self.legs):
            raise ValueError('typed leg evidence required')
        legs = tuple(sorted(self.legs, key=lambda x: x.tag))
        if len({x.tag for x in legs}) != len(legs) or len({x.order_id for x in legs}) != len(legs):
            raise ValueError('duplicate reconciliation identity')
        object.__setattr__(self, 'legs', legs)


class IntentStore:
    """Short-lived connections; SQLite transactions own cross-process claims."""
    APPLICATION_ID = 0x4D4E5135
    VERSION = 1

    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.parent.is_dir():
            raise IntentError('intent store parent must already exist')
        created = False
        try:
            with self.path.open('xb'):
                created = True
        except FileExistsError:
            pass
        if created:
            with closing(sqlite3.connect(self.path)) as db:
                with db:
                    db.executescript('''
                        CREATE TABLE intents(id TEXT PRIMARY KEY, account INTEGER NOT NULL,
                            payload TEXT NOT NULL, state TEXT NOT NULL, updated TEXT NOT NULL);
                        CREATE TABLE legs(intent TEXT NOT NULL, number INTEGER NOT NULL,
                            tag TEXT NOT NULL UNIQUE, quantity INTEGER NOT NULL,
                            state TEXT NOT NULL, order_id INTEGER, filled INTEGER NOT NULL DEFAULT 0,
                            PRIMARY KEY(intent,number));
                        CREATE TABLE events(sequence INTEGER PRIMARY KEY, intent TEXT NOT NULL,
                            timestamp TEXT NOT NULL, code TEXT NOT NULL, evidence TEXT);
                    ''')
                    db.execute(f'PRAGMA application_id={self.APPLICATION_ID}')
                    db.execute(f'PRAGMA user_version={self.VERSION}')
        self._verify()

    def _verify(self):
        # Do not open an unrelated runtime database for writes or migrate it.
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as db:
            if (db.execute('PRAGMA application_id').fetchone()[0] != self.APPLICATION_ID or
                    db.execute('PRAGMA user_version').fetchone()[0] != self.VERSION or
                    db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok'):
                raise IntentError('unrecognized or damaged intent store; no migration performed')

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            if (db.execute('PRAGMA application_id').fetchone()[0] != self.APPLICATION_ID or
                    db.execute('PRAGMA user_version').fetchone()[0] != self.VERSION):
                raise IntentError('store identity changed; refusing mutation')
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE')
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _event(db, identity, now, code, evidence=None):
        db.execute('INSERT INTO events(intent,timestamp,code,evidence) VALUES(?,?,?,?)',
                   (identity, utc(now).isoformat(), code, evidence))

    def prepare(self, intent):
        if not isinstance(intent, OrderIntent):
            raise ValueError('typed intent required')
        payload = stable_json(intent)
        with self._transaction() as db:
            existing = db.execute('SELECT payload FROM intents WHERE id=?', (intent.intent_id,)).fetchone()
            if existing:
                if existing['payload'] != payload:
                    raise IntentError('decision identity reused with a different payload')
                return False
            if db.execute('SELECT 1 FROM intents WHERE account=? AND state<>?',
                          (intent.account_id, IntentState.CLOSED.value)).fetchone():
                raise IntentError('account has unresolved durable intent')
            db.execute('INSERT INTO intents VALUES(?,?,?,?,?)',
                       (intent.intent_id, intent.account_id, payload, IntentState.PREPARED.value,
                        intent.created_at.isoformat()))
            for i, target in enumerate(intent.plan['targets']):
                db.execute('INSERT INTO legs(intent,number,tag,quantity,state) VALUES(?,?,?,?,?)',
                           (intent.intent_id, i, intent.tag(i), target['quantity'], 'prepared'))
            self._event(db, intent.intent_id, intent.created_at, 'INTENT_PREPARED')
        return True

    def claim(self, intent, now):
        with self._transaction() as db:
            row = db.execute('SELECT * FROM intents WHERE id=?', (intent.intent_id,)).fetchone()
            if not row or row['payload'] != stable_json(intent):
                raise IntentError('intent not durably prepared or payload mismatch')
            if row['state'] != IntentState.PREPARED.value:
                raise IntentError('intent already attempted; reconcile without resend')
            if db.execute('SELECT 1 FROM intents WHERE account=? AND id<>? AND state<>?',
                          (intent.account_id, intent.intent_id, 'closed')).fetchone():
                raise IntentError('another account intent requires reconciliation')
            if not intent.created_at <= utc(now) < intent.expires_at:
                raise IntentError('intent is not fresh')
            db.execute('UPDATE intents SET state=?,updated=? WHERE id=?',
                       ('dispatching', utc(now).isoformat(), intent.intent_id))
            self._event(db, intent.intent_id, now, 'DISPATCH_CLAIMED')

    def abandon_unattempted(self, intent, now):
        """Explicit local cancellation; never applies to an attempted send."""
        with self._transaction() as db:
            row = db.execute('SELECT payload,state FROM intents WHERE id=?', (intent.intent_id,)).fetchone()
            if not row or row['payload'] != stable_json(intent) or row['state'] != 'prepared':
                raise IntentError('only an unattempted intent may be abandoned locally')
            if utc(now) < intent.created_at:
                raise IntentError('abandonment predates intent')
            db.execute("UPDATE intents SET state='closed',updated=? WHERE id=?",
                       (utc(now).isoformat(), intent.intent_id))
            self._event(db, intent.intent_id, now, 'UNATTEMPTED_INTENT_ABANDONED')

    def start_leg(self, identity, leg, now):
        with self._transaction() as db:
            state = db.execute('SELECT state,account FROM intents WHERE id=?', (identity,)).fetchone()
            if not state or state['state'] != 'dispatching':
                raise IntentError('basket is not dispatching')
            if db.execute('SELECT 1 FROM intents WHERE account=? AND id<>? AND state<>?',
                          (state['account'], identity, 'closed')).fetchone():
                raise IntentError('another account intent requires reconciliation')
            changed = db.execute("UPDATE legs SET state='dispatching' WHERE intent=? AND number=? AND state='prepared'",
                                 (identity, leg)).rowcount
            if changed != 1:
                raise IntentError('leg already attempted or absent')
            self._event(db, identity, now, f'LEG_{leg}_DISPATCHING')

    def acknowledge(self, identity, leg, order_id, now):
        integer(order_id, 1)
        with self._transaction() as db:
            if db.execute('SELECT 1 FROM legs WHERE intent=? AND order_id=? AND number<>?',
                          (identity, order_id, leg)).fetchone():
                raise IntentError('broker order identity reused across legs')
            changed = db.execute("UPDATE legs SET state='acknowledged',order_id=? WHERE intent=? AND number=? AND state='dispatching'",
                                 (order_id, identity, leg)).rowcount
            if changed != 1:
                raise IntentError('leg acknowledgement out of sequence')
            self._event(db, identity, now, f'LEG_{leg}_ACKNOWLEDGED_FILL_UNCONFIRMED')

    def finish(self, identity, now, *, uncertain=False):
        with self._transaction() as db:
            if not uncertain and db.execute("SELECT 1 FROM legs WHERE intent=? AND state<>'acknowledged'", (identity,)).fetchone():
                raise IntentError('basket contains unacknowledged legs')
            changed = db.execute("UPDATE intents SET state=?,updated=? WHERE id=? AND state='dispatching'",
                ('unknown' if uncertain else 'acknowledged', utc(now).isoformat(), identity)).rowcount
            if changed != 1:
                raise IntentError('basket completion out of sequence')
            if uncertain:
                db.execute("UPDATE legs SET state='unknown' WHERE intent=? AND state='dispatching'", (identity,))
            self._event(db, identity, now, 'SUBMISSION_UNCERTAIN' if uncertain else 'BASKET_ACKNOWLEDGED_FILL_UNCONFIRMED')

    def snapshot(self, identity):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute('SELECT * FROM intents WHERE id=?', (identity,)).fetchone()
            if row is None:
                raise IntentError('unknown intent')
            return freeze({'intent': dict(row),
                           'legs': [dict(x) for x in db.execute('SELECT * FROM legs WHERE intent=? ORDER BY number', (identity,))],
                           'events': [dict(x) for x in db.execute('SELECT * FROM events WHERE intent=? ORDER BY sequence', (identity,))]})

    def reconcile(self, intent, evidence, *, now, max_age_seconds=10):
        if not isinstance(evidence, ReconciliationEvidence):
            raise ValueError('typed reconciliation evidence required')
        if not evidence.account_snapshot_complete:
            raise IntentError('incomplete account readback cannot release or reconcile intent')
        integer(max_age_seconds, 1)
        if (evidence.intent_id, evidence.account_id, evidence.contract_id) != (
                intent.intent_id, intent.account_id, intent.contract_id):
            raise IntentError('reconciliation identity mismatch')
        age = (utc(now) - evidence.captured_at).total_seconds()
        if age < 0 or age >= max_age_seconds:
            raise IntentError('reconciliation evidence is stale or future')
        with self._transaction() as db:
            row = db.execute('SELECT * FROM intents WHERE id=?', (intent.intent_id,)).fetchone()
            if not row or row['payload'] != stable_json(intent):
                raise IntentError('unrecognized reconciliation intent')
            if row['state'] == 'prepared':
                raise IntentError('unattempted intent requires explicit abandonment, not broker inference')
            if evidence.captured_at < datetime.fromisoformat(row['updated']):
                raise IntentError('evidence predates the latest intent transition')
            stored = list(db.execute('SELECT * FROM legs WHERE intent=? ORDER BY number', (intent.intent_id,)))
            by_tag = {x.tag: x for x in evidence.legs}
            if set(by_tag) - {x['tag'] for x in stored}:
                raise IntentError('foreign order evidence')
            resolved = True
            terminal = True
            total_filled = 0
            for leg in stored:
                observed = by_tag.get(leg['tag'])
                if observed is None:
                    # A never-transmitted leg is known locally; missing attempted
                    # orders remain unresolved, even when the account looks flat.
                    if leg['state'] != 'prepared':
                        resolved = terminal = False
                    continue
                if (leg['state'] == 'prepared' or observed.quantity != leg['quantity'] or
                        observed.contract_id != intent.contract_id or observed.side != intent.plan['side'] or
                        leg['order_id'] is not None and observed.order_id != leg['order_id'] or
                        observed.filled_quantity < leg['filled']):
                    raise IntentError('contradictory broker evidence')
                db.execute('UPDATE legs SET state=?,order_id=?,filled=? WHERE intent=? AND number=?',
                    (observed.status, observed.order_id, observed.filled_quantity, intent.intent_id, leg['number']))
                total_filled += observed.filled_quantity
                terminal &= observed.status in ('filled', 'cancelled', 'rejected')
            if not resolved:
                state = IntentState.RECONCILIATION_REQUIRED
            elif terminal and evidence.account_position_quantity == 0 and evidence.account_open_order_count == 0:
                state = IntentState.CLOSED
            elif total_filled == intent.plan['quantity']:
                state = IntentState.FILLED
            elif total_filled:
                state = IntentState.PARTIALLY_FILLED
            else:
                state = IntentState.ACKNOWLEDGED
            db.execute('UPDATE intents SET state=?,updated=? WHERE id=?',
                       (state.value, evidence.captured_at.isoformat(), intent.intent_id))
            self._event(db, intent.intent_id, now, 'READBACK_' + state.name, stable_json(evidence))
            return state
