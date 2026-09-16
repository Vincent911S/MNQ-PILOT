import sqlite3,json,threading
from datetime import datetime,timezone

class Journal:
    def __init__(self,path):
        self.path=path;self._recording_ready=False
        self.db=sqlite3.connect(str(path),check_same_thread=False)
        self.lock=threading.RLock()
        self.db.executescript('''PRAGMA journal_mode=WAL;
          PRAGMA synchronous=NORMAL;
          CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, timestamp TEXT, kind TEXT, payload TEXT);
          CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, payload TEXT);
          CREATE TABLE IF NOT EXISTS prints(id INTEGER PRIMARY KEY, timestamp TEXT, price REAL, volume INTEGER, side INTEGER);
          CREATE TABLE IF NOT EXISTS trades(id TEXT PRIMARY KEY, timestamp TEXT, source TEXT, net REAL, payload TEXT);
          CREATE INDEX IF NOT EXISTS idx_trades_timestamp ON trades(timestamp);
          CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY, timestamp TEXT, strategy TEXT, status TEXT, reason TEXT, payload TEXT);
        ''')
        self.db.commit()
    def close(self):
        """Release the connection; transaction contexts do not close SQLite."""
        with self.lock:self.db.close()

    def event(self,kind,payload,ts=None):
        with self.lock,self.db:
            self.db.execute('INSERT INTO events(timestamp,kind,payload) VALUES (?,?,?)',(ts or datetime.now(timezone.utc).isoformat(),kind,json.dumps(payload)))
    def save(self,key,value):
        with self.lock,self.db:self.db.execute('INSERT INTO state VALUES (?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload',(key,json.dumps(value)))
    def load(self,key,default=None):
        with self.lock:
            row=self.db.execute('SELECT payload FROM state WHERE key=?',(key,)).fetchone()
            return json.loads(row[0]) if row else default
    def prepare_recording(self):
        from .recording import prepare_recording
        with self.lock:
            if not self._recording_ready:
                prepare_recording(self.db,self.path);self._recording_ready=True

    def record_print(self,p,event=None):
        with self.lock:
            if event is not None:
                if event.to_print()!=p:raise ValueError('Recording event does not match print')
                self.prepare_recording()
            with self.db:
                cursor=self.db.execute('INSERT INTO prints(timestamp,price,volume,side) VALUES (?,?,?,?)',(p.timestamp.isoformat(),p.price,p.volume,p.side))
                if event is not None:
                    self.db.execute('INSERT INTO print_provenance VALUES (?,?,?,?,?,?,?)',
                        (cursor.lastrowid,event.contract_id,event.connection_id,event.sequence,event.received_at.isoformat(),event.provider,event.schema_version))
    def trade(self,t):
        with self.lock,self.db:self.db.execute('INSERT INTO trades VALUES (?,?,?,?,?)',(t['id'],t['closed'],t['source'],t['net'],json.dumps(t)))
    def recent(self):
        with self.lock:
            return [{'timestamp':t,'kind':k,**json.loads(p)} for t,k,p in self.db.execute('SELECT timestamp,kind,payload FROM events ORDER BY id DESC LIMIT 40')]
    def trades(self):
        with self.lock:return [json.loads(r[0]) for r in self.db.execute('SELECT payload FROM trades ORDER BY timestamp')]

    def decision(self,signal,status,reason):
        import uuid
        identity=str(uuid.uuid4())
        with self.lock,self.db:
            self.db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)',
                (identity,signal['timestamp'],signal['strategy'],status,reason,json.dumps(signal)))
        return identity

    def decision_status(self,identity,status,reason):
        if not identity:return
        with self.lock,self.db:
            self.db.execute('UPDATE decisions SET status=?, reason=? WHERE id=?',(status,reason,identity))

    def decisions(self,limit=None):
        with self.lock:
            query='SELECT id,timestamp,strategy,status,reason,payload FROM decisions ORDER BY timestamp DESC'
            rows=self.db.execute(query+(' LIMIT ?' if limit else ''),(limit,) if limit else ())
            return [dict(id=i,timestamp=t,strategy=s,status=st,reason=r,signal=json.loads(p)) for i,t,s,st,r,p in rows]

    def diagnostics(self):
        with self.lock:
            counts=dict(self.db.execute('SELECT status,COUNT(*) FROM decisions GROUP BY status'))
            return {'counts':counts,'total':sum(counts.values()),'recent':self.decisions(12)}
