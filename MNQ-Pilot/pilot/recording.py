"""Additive recording provenance with a verified, pre-migration SQLite backup."""
from contextlib import closing
from pathlib import Path
import sqlite3
import uuid

FIELDS = ('contract_id','connection_id','sequence','received_at','provider','schema_version')


def has_provenance(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='print_provenance'").fetchone() is not None


def prepare_recording(db, path):
    if has_provenance(db):
        return
    if db.in_transaction:
        raise RuntimeError('Recording migration requires a quiescent journal transaction')
    # SQLite backup includes committed WAL content; copying the .sqlite alone does not.
    folder = Path(path).parent / 'backups'
    folder.mkdir(parents=True, exist_ok=True)
    backup = folder / f'{Path(path).stem}-before-provenance-{uuid.uuid4().hex}.sqlite'
    try:
        with closing(sqlite3.connect(backup)) as target:
            db.backup(target)
            if target.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise RuntimeError('Recording backup integrity check failed')
        # Verify the closed backup can be reopened before changing the source schema.
        with closing(sqlite3.connect(backup.resolve().as_uri()+'?mode=ro',uri=True)) as restored:
            if restored.execute('SELECT COUNT(*) FROM prints').fetchone() != db.execute('SELECT COUNT(*) FROM prints').fetchone():
                raise RuntimeError('Recording backup verification failed')
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    with db:
        db.execute('''CREATE TABLE IF NOT EXISTS print_provenance(
            print_id INTEGER PRIMARY KEY REFERENCES prints(id),
            contract_id TEXT NOT NULL, connection_id TEXT NOT NULL,
            sequence INTEGER NOT NULL, received_at TEXT NOT NULL,
            provider TEXT NOT NULL, schema_version INTEGER NOT NULL,
            UNIQUE(connection_id,sequence))''')


def recording_groups(db):
    if not has_provenance(db):
        return [None]
    return [row[0] for row in db.execute('''SELECT DISTINCT p.contract_id FROM prints t
        LEFT JOIN print_provenance p ON p.print_id=t.id ORDER BY p.contract_id''')]


def recording_rows(db, contract_id):
    if not has_provenance(db):
        for row in db.execute('SELECT timestamp,price,volume,side FROM prints ORDER BY id'):
            yield (*row, *('' for _ in FIELDS))
        return
    yield from db.execute('''SELECT t.timestamp,t.price,t.volume,t.side,
        p.contract_id,p.connection_id,p.sequence,p.received_at,p.provider,p.schema_version
        FROM prints t LEFT JOIN print_provenance p ON p.print_id=t.id
        WHERE p.contract_id IS ? ORDER BY t.id''', (contract_id,))
