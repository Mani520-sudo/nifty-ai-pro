"""Offline v1.2 accounting candidate. No provider I/O or activation interface."""
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

OPERATIONS = 24
BYTES = 8 * 1024 * 1024
RESERVATION = 3 * 1024 * 1024 + 1
JOBS = frozenset((f'2024-04-{day:02d}', interval)
                 for day in (8, 12, 15, 16) for interval in (1, 5))


class Blocked(RuntimeError):
    pass


@contextmanager
def transaction(path):
    # Never create missing state on open. In production this needs a trusted
    # custodian and external rollback witness, not merely an SQLite file.
    path = Path(path).resolve(strict=True)
    db = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=15)
    try:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _fixture(db):
    if db.execute('SELECT purpose FROM fixture_identity').fetchall() != [('synthetic-only',)]:
        raise Blocked('offline synthetic fixture required')


def initialize_fixture(path, evidence):
    """Install once into an existing synthetic legacy-account fixture."""
    if not isinstance(evidence, str) or not re.fullmatch('[0-9a-f]{64}', evidence):
        raise Blocked('expected evidence fingerprint')
    with transaction(path) as db:
        _fixture(db)
        if db.execute("SELECT name FROM sqlite_master WHERE name IN ('forward_policy','forward_attempts')").fetchall():
            raise Blocked('allocation already registered or incomplete')
        if (db.execute('SELECT 1 FROM holds LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM cooldowns LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM reservations WHERE settled=0 LIMIT 1').fetchone()):
            raise Blocked('unresolved legacy restriction or reservation')
        db.execute('CREATE TABLE forward_policy (id INTEGER PRIMARY KEY CHECK(id=1), evidence TEXT NOT NULL, legacy_total TEXT NOT NULL CHECK(legacy_total=\'UNKNOWN\'))')
        db.execute("INSERT INTO forward_policy VALUES (1,?, 'UNKNOWN')", (evidence,))
        db.execute('''CREATE TABLE forward_attempts (
            id INTEGER PRIMARY KEY, day TEXT NOT NULL, minutes INTEGER NOT NULL,
            bytes INTEGER NOT NULL CHECK(bytes>=0), outcome TEXT NOT NULL
            CHECK(outcome IN ('pending','success','failed','blocked')) )''')


class ForwardBudget:
    """Synthetic reservations; all instances share the same existing fixture."""
    def __init__(self, path, evidence):
        self.path, self.evidence = Path(path), evidence
        with transaction(self.path) as db:
            self._check(db)

    def _check(self, db):
        _fixture(db)
        if db.execute('SELECT id,evidence,legacy_total FROM forward_policy').fetchall() != [(1,self.evidence,'UNKNOWN')]:
            raise Blocked('transition identity mismatch')
        if (db.execute('SELECT 1 FROM holds LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM cooldowns LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM reservations WHERE settled=0 LIMIT 1').fetchone()):
            raise Blocked('legacy restriction or reservation')

    def totals(self):
        with transaction(self.path) as db:
            self._check(db)
            return db.execute('SELECT count(*),coalesce(sum(bytes),0) FROM forward_attempts').fetchone()

    def reserve(self, day, minutes):
        if type(minutes) is not int or (day, minutes) not in JOBS:
            raise Blocked('out of scope')
        with transaction(self.path) as db:
            self._check(db)
            if db.execute("SELECT 1 FROM forward_attempts WHERE outcome IN ('pending','blocked') LIMIT 1").fetchone():
                raise Blocked('unsettled or blocked attempt; no automatic recovery')
            count, used = db.execute('SELECT count(*),coalesce(sum(bytes),0) FROM forward_attempts').fetchone()
            previous, success = db.execute("SELECT count(*),coalesce(sum(outcome='success'),0) FROM forward_attempts WHERE day=? AND minutes=?",(day,minutes)).fetchone()
            if success or previous >= 3 or count >= OPERATIONS or used + RESERVATION > BYTES:
                raise Blocked('job or allocation exhausted')
            return db.execute("INSERT INTO forward_attempts(day,minutes,bytes,outcome) VALUES (?,?,?,'pending')",(day,minutes,RESERVATION)).lastrowid

    def finish(self, ident, outcome, size=None):
        if type(ident) is not int or outcome not in ('success','failed','blocked'):
            raise Blocked('invalid settlement')
        if size is not None and (type(size) is not int or not 0 <= size <= RESERVATION):
            raise Blocked('invalid byte count')
        if outcome == 'success' and size is None:
            raise Blocked('successful response needs measured byte count')
        with transaction(self.path) as db:
            self._check(db)
            # Unknown size retains the pessimistic reservation. No retry of a
            # provider denial is implemented; blocked is globally terminal.
            row = db.execute("UPDATE forward_attempts SET bytes=?,outcome=? WHERE id=? AND outcome='pending'",(RESERVATION if size is None else size,outcome,ident))
            if row.rowcount != 1:
                raise Blocked('unknown or already settled reservation')
