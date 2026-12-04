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

RESERVE = 4 * 1024 * 1024


class Halt(Exception):
    pass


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
    def __init__(self, root, max_bytes):
        self.root = root
        self.cap = max_bytes
        self.lock = None
        self.db = None

    def __enter__(self):
        try:
            self.lock = (self.root / 'writer.lock').open('ab')
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.path = self.root / 'recorder.sqlite'
            self.disk_check()
            self.db = sqlite3.connect(self.path)
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('PRAGMA secure_delete=ON')
            self.db.execute('PRAGMA journal_mode=DELETE')
            self.db.execute(f'PRAGMA max_page_count={max(1, (self.cap - RESERVE) // (2 * 4096))}')
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS events(
                    id TEXT PRIMARY KEY, day TEXT NOT NULL, kind TEXT NOT NULL,
                    received INTEGER NOT NULL, payload BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS budgets(
                    day TEXT NOT NULL, kind TEXT NOT NULL, count INTEGER NOT NULL,
                    PRIMARY KEY(day, kind));
                CREATE TABLE IF NOT EXISTS masters(
                    day TEXT PRIMARY KEY, digest TEXT NOT NULL);
            """)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *exc):
        if self.db:
            self.db.close()
        if self.lock:
            self.lock.close()

    def disk_check(self, incoming=0):
        used = sum(p.stat().st_size for p in self.root.iterdir() if p.is_file())
        if used + 2 * incoming + RESERVE > self.cap or shutil.disk_usage(self.root).free < 2 * incoming + RESERVE:
            raise Halt('storage budget exhausted')

    @contextmanager
    def transaction(self):
        try:
            with self.db:
                yield
        except sqlite3.Error:
            raise Halt('storage transaction failed') from None

    def spend(self, day, kind, cap):
        self.disk_check()
        with self.transaction():
            row = self.db.execute('SELECT count FROM budgets WHERE day=? AND kind=?',
                                  (day, kind)).fetchone()
            count = 0 if row is None else row[0]
            if count >= cap:
                raise Halt('daily ' + kind + ' budget exhausted')
            self.db.execute('INSERT OR REPLACE INTO budgets VALUES (?, ?, ?)', (day, kind, count + 1))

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

    def prune(self, first_day):
        with self.transaction():
            for table in ('events', 'masters', 'budgets'):
                self.db.execute(f'DELETE FROM {table} WHERE day < ?', (first_day,))
