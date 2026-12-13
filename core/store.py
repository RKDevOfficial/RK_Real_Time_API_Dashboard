"""SQLite storage, with one connection per operation."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

class Store:
    def __init__(self, path):
        self.path = str(path)
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS endpoints (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1);
                CREATE TABLE IF NOT EXISTS checks (
                    id INTEGER PRIMARY KEY, endpoint_id INTEGER NOT NULL REFERENCES endpoints(id) ON DELETE CASCADE,
                    checked_at TEXT NOT NULL, status_code INTEGER, latency_ms REAL NOT NULL,
                    ok INTEGER NOT NULL, error TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS idx_checks_endpoint ON checks(endpoint_id, id DESC);
            ''')

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            with db:
                yield db
        finally:
            db.close()

    def add(self, name, url):
        with self.connection() as db:
            if db.execute('SELECT COUNT(*) FROM endpoints').fetchone()[0] >= 30:
                raise ValueError('Maximum of 30 endpoints.')
            return db.execute('INSERT INTO endpoints(name,url) VALUES (?,?)', (name,url)).lastrowid

    def endpoints(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT * FROM endpoints ORDER BY id')]

    def toggle(self, ident, enabled):
        with self.connection() as db:
            return db.execute('UPDATE endpoints SET enabled=? WHERE id=?',(int(enabled),ident)).rowcount > 0

    def delete(self, ident):
        with self.connection() as db:
            return db.execute('DELETE FROM endpoints WHERE id=?',(ident,)).rowcount > 0

    def record(self, ident, result):
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM endpoints WHERE id=?',(ident,)).fetchone():
                return
            db.execute('INSERT INTO checks(endpoint_id,checked_at,status_code,latency_ms,ok,error) VALUES (?,?,?,?,?,?)',
                (ident,datetime.now(timezone.utc).isoformat(),result['status_code'],result['latency_ms'],int(result['ok']),result['error']))
            # Keep the most recent 2,000 observations per endpoint.
            db.execute('DELETE FROM checks WHERE endpoint_id=? AND id NOT IN (SELECT id FROM checks WHERE endpoint_id=? ORDER BY id DESC LIMIT 2000)',(ident,ident))

    def snapshot(self):
        with self.connection() as db:
            output=[]
            for endpoint in db.execute('SELECT * FROM endpoints ORDER BY id'):
                data=dict(endpoint)
                recent=[dict(r) for r in db.execute('SELECT * FROM checks WHERE endpoint_id=? ORDER BY id DESC LIMIT 100',(endpoint['id'],))]
                data['latest']=recent[0] if recent else None
                data['history']=list(reversed(recent[:30]))
                data['samples']=len(recent)
                data['uptime']=round(100*sum(r['ok'] for r in recent)/len(recent),1) if recent else None
                good=[r['latency_ms'] for r in recent if r['ok']]
                data['avg_ms']=round(sum(good)/len(good),1) if good else None
                output.append(data)
            return output

    def export(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT endpoints.name, endpoints.url, checks.checked_at, checks.status_code, checks.latency_ms, checks.ok, checks.error FROM checks JOIN endpoints ON endpoints.id=checks.endpoint_id ORDER BY checks.id DESC')]
