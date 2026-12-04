"""Compressed immutable observations and transactional restart budget."""
from contextlib import contextmanager
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import fcntl
import shutil
import time

RESERVE = 4 * 1024 * 1024


class Halt(Exception):
    pass


class SessionStop(Halt):
    """Resume at the next reviewed session after rechecking all controls."""


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def private_directory(path):
    path = Path(path)
    checkout = Path(__file__).resolve().parents[1]
    if not path.is_absolute() or path.is_symlink() or path.resolve().is_relative_to(checkout):
        raise Halt('use an absolute private directory outside the checkout')
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Halt('storage directory must be owner-only')
    return path


class Journal:
    def __init__(self, root, max_bytes, *, store_id=None, provision=False, maintenance=False):
        self.store_id = store_id
        self.provision = provision
        self.maintenance = maintenance
        self.root = root
        self.cap = max_bytes
        self.lock = None
        self.db = None

    def __enter__(self):
        try:
            self.lock = (self.root / 'writer.lock').open('ab')
            for attempt in range(4 if self.maintenance else 1):
                try:
                    fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if not self.maintenance or attempt == 3:
                        raise SessionStop('writer busy; defer maintenance')
                    time.sleep(0.25)
            self.path = self.root / 'recorder.sqlite'
            self.witness = self.root / 'budget.checkpoint'
            if self.provision and (self.path.exists() or self.witness.exists()):
                raise Halt('existing store requires reconciliation')
            if self.store_id is not None and not self.provision and not (
                    self.path.is_file() and self.witness.is_file()):
                raise Halt('store or checkpoint missing; operator reconciliation required')
            if self.path.is_symlink() or self.witness.is_symlink():
                raise Halt('invalid store path')
            if not self.maintenance:
                self.disk_check()
            self.db = sqlite3.connect(self.path)
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('PRAGMA secure_delete=ON')
            self.db.execute('PRAGMA journal_mode=DELETE')
            self.db.execute(f'PRAGMA max_page_count={max(1, (self.cap - RESERVE) // (2 * 4096))}')
            if self.store_id is not None and not self.provision:
                self.verify_checkpoint()
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS retention(day TEXT PRIMARY KEY, until_day TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS identity(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS stops(kind TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(
                    id TEXT PRIMARY KEY, day TEXT NOT NULL, kind TEXT NOT NULL,
                    received INTEGER NOT NULL, payload BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS budgets(
                    day TEXT NOT NULL, kind TEXT NOT NULL, count INTEGER NOT NULL,
                    PRIMARY KEY(day, kind));
                CREATE TABLE IF NOT EXISTS masters(
                    day TEXT PRIMARY KEY, digest TEXT NOT NULL);
            """)
            if self.provision:
                with self.db:
                    self.db.execute('INSERT INTO identity VALUES (?)', (self.store_id,))
                self.checkpoint()
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *exc):
        if self.db:
            self.db.close()
        if self.lock:
            self.lock.close()

    def stamp(self):
        ident = self.db.execute('SELECT id FROM identity').fetchall()
        if ident != [(self.store_id,)]:
            raise Halt('unrecognized store identity')
        counts = self.db.execute('SELECT * FROM budgets ORDER BY day,kind').fetchall()
        stops = self.db.execute('SELECT * FROM stops ORDER BY kind').fetchall()
        retention = self.db.execute('SELECT * FROM retention ORDER BY day').fetchall()
        return sha256(canonical([self.path.stat().st_ino, ident, counts, stops, retention])).hexdigest()

    def verify_checkpoint(self):
        if self.witness.read_text() != self.stamp():
            raise Halt('budget checkpoint mismatch; independent reconciliation required')

    def checkpoint(self):
        if self.store_id is None:
            return
        temp = self.witness.with_suffix('.pending')
        with temp.open('w') as stream:
            stream.write(self.stamp())
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(self.witness)
        directory = os.open(self.root, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def stop(self, kind, value):
        with self.transaction():
            self.db.execute('INSERT OR REPLACE INTO stops VALUES (?,?)', (kind, value))
        self.checkpoint()

    def disk_check(self, incoming=0):
        used = sum(p.stat().st_size for p in self.root.iterdir() if p.is_file())
        db_size = self.path.stat().st_size if self.path.exists() else 0
        rollback_room = db_size + 2 * incoming + RESERVE
        if used + 2 * incoming + RESERVE > self.cap or shutil.disk_usage(self.root).free < rollback_room:
            raise Halt('storage budget exhausted')

    @contextmanager
    def transaction(self):
        try:
            with self.db:
                yield
        except sqlite3.Error:
            raise Halt('storage transaction failed') from None

    def spend(self, day, kind, cap, lifetime=None):
        self.disk_check()
        with self.transaction():
            row = self.db.execute('SELECT count FROM budgets WHERE day=? AND kind=?',
                                  (day, kind)).fetchone()
            count = 0 if row is None else row[0]
            total, = self.db.execute('SELECT COALESCE(SUM(count),0) FROM budgets WHERE kind=?',
                                     (kind,)).fetchone()
            if lifetime is not None and total >= lifetime:
                raise Halt('lifetime ' + kind + ' budget exhausted')
            if count >= cap:
                raise SessionStop('daily ' + kind + ' budget exhausted')
            self.db.execute('INSERT OR REPLACE INTO budgets VALUES (?, ?, ?)', (day, kind, count + 1))
        self.checkpoint()

    def write(self, day, kind, received, payload, identity=None):
        raw = canonical(payload)
        blob = gzip.compress(raw, mtime=0)
        event_id = sha256(canonical([day, kind, identity]) if identity is not None else raw).hexdigest()
        self.disk_check(len(blob))
        with self.transaction():
            if kind == 'master':
                self.db.execute('INSERT OR IGNORE INTO masters VALUES (?, ?)', (day, event_id))
                key, = self.db.execute('SELECT digest FROM masters WHERE day=?', (day,)).fetchone()
                if key != event_id:
                    raise Halt('daily contract master changed')
            return self.db.execute('INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?)',
                                   (event_id, day, kind, received, blob)).rowcount == 1

    def latest(self, day):
        row = self.db.execute("SELECT MAX(CAST(received AS INTEGER)) FROM events WHERE day=? "
                              "AND kind IN ('snapshot','update')", (day,)).fetchone()
        return row[0]

    def register_retention(self, day, days):
        from datetime import date, timedelta
        until = (date.fromisoformat(day) + timedelta(days=days)).isoformat()
        with self.transaction():
            self.db.execute('INSERT OR IGNORE INTO retention VALUES (?,?)', (day, until))
            if self.db.execute('SELECT until_day FROM retention WHERE day=?', (day,)).fetchone() != (until,):
                raise Halt('reviewed retention changed')
        self.checkpoint()

    def prune_reviewed(self, today):
        for day, in self.db.execute('SELECT day FROM retention WHERE until_day<=?', (today.isoformat(),)).fetchall():
            with self.transaction():
                self.db.execute('DELETE FROM events WHERE day=?', (day,))
                self.db.execute('DELETE FROM masters WHERE day=?', (day,))
