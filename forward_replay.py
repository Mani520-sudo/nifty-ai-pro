"""Synthetic integration of the forward budget with the existing candle fetch protocol.

No broker I/O: the only opener is an in-memory fixture. Production activation
requires separate custodian enforcement and independent review.
"""
from contextlib import closing, contextmanager
from hashlib import sha256
from io import BytesIO
import fcntl
import json
import os
import re
from pathlib import Path
import sqlite3

from forward_budget import Blocked, ForwardBudget, JOBS, RESERVATION

TOKEN = 'SYNTHETIC-FIXTURE-ONLY'


def snapshot(path):
    path = Path(path).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        if db.execute('SELECT purpose FROM fixture_identity').fetchall() != [('synthetic-only',)]:
            raise Blocked('synthetic fixture only')
        return sha256('\n'.join(db.iterdump()).encode()).hexdigest()


def initialize_witness(path, database):
    """One-time synthetic witness. Never recreate a missing production witness."""
    path = Path(path)
    state = snapshot(database)
    if path.resolve() == Path(database).resolve():
        raise Blocked('witness and database must differ')
    with path.open('x', encoding='ascii') as file:
        file.write(state+'\n')
        file.flush()
        os.fsync(file.fileno())


class WitnessedBudget:
    def __init__(self, budget, witness):
        self.budget, self.witness = budget, Path(witness)

    @contextmanager
    def guard(self):
        # Independent witness custody is simulated only. Lock spans check,
        # SQLite commit and append; interrupted transitions fail closed.
        if not self.witness.is_file() or self.witness.is_symlink():
            raise Blocked('original witness required')
        with self.witness.open('r+', encoding='ascii') as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            contents = file.read()
            lines = contents.splitlines()
            if not contents.endswith('\n') or any(not re.fullmatch('[0-9a-f]{64}', line) for line in lines):
                raise Blocked('invalid witness history')
            before = snapshot(self.budget.path)
            if not lines or lines[-1] != before:
                raise Blocked('ledger/witness mismatch; no rollback or reset')
            yield
            after = snapshot(self.budget.path)
            if after != before:
                file.seek(0, 2)
                file.write(after+'\n')
                file.flush()
                os.fsync(file.fileno())

    def reserve(self, day, minutes):
        with self.guard():
            return self.budget.reserve(day,minutes)

    def finish(self, ident, outcome, size=None):
        with self.guard():
            self.budget.finish(ident,outcome,size)

    def totals(self):
        with self.guard():
            return self.budget.totals()


class FixtureResponse(BytesIO):
    def __init__(self, code, body):
        super().__init__(body)
        self.code = code
        self.headers = {'Content-Length': str(len(body))}

    def getcode(self):
        return self.code


class FixtureOpener:
    def __init__(self, job, code, body):
        self.job, self.code, self.body = job, code, body
        self.calls = 0

    def open(self, request, timeout):
        if (request.full_url != self.job.url or request.get_method() != 'GET'
                or request.get_header('Authorization') != 'Bearer '+TOKEN):
            raise Blocked('unexpected fixture request')
        self.calls += 1
        return FixtureResponse(self.code,self.body)


class ReplayLedger:
    """Minimal synthetic journal protocol consumed by warehouse_fetch.fetch."""
    def __init__(self, witnessed, job):
        self.budget, self.job = witnessed, job
        self.attempt = None
        self.received = None
        self.state = 'pending'
        self.calls = 0
        self.receipt_value = None

    def check(self, job):
        day = str(job.day)
        route = f'https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CIndia%20VIX/minutes/{job.minutes}/{day}/{day}'
        if (job != self.job or job.source != 'upstox' or job.dataset != 'india_vix'
                or job.instrument != 'NSE_INDEX|India VIX' or type(job.minutes) is not int
                or (day,job.minutes) not in JOBS or job.url != route):
            raise Blocked('outside exact VIX fixture scope')

    def require_source_open(self, source):
        if source != 'upstox':
            raise Blocked('unexpected fixture source')
        self.budget.totals()

    def receipt(self, job):
        self.check(job)
        return self.receipt_value

    def raw(self, receipt):
        if receipt != self.receipt_value or self.received != receipt:
            raise Blocked('fixture receipt mismatch')
        return None

    def job_outcome(self, job):
        self.check(job)
        return self.state

    def reserve(self, job, sleep, approval_check):
        self.check(job)
        if approval_check is not None:
            approval_check()
        self.attempt = self.budget.reserve(str(job.day),job.minutes)
        self.calls += 1
        return self.attempt, RESERVATION-1, self.calls

    def reserve_probe_byte(self, ident):
        if ident != self.attempt:
            raise Blocked('probe outside reservation')
        return True  # already charged in full reservation

    def store(self, job, raw, received):
        self.check(job)
        self.received = sha256(raw).hexdigest()

    def finish(self, ident, state, code, size, retry_at=0):
        if ident != self.attempt:
            raise Blocked('settlement outside reservation')
        self.state = state
        # Interrupted reads retain the full reservation. All non-success
        # transport states stop the synthetic tranche, including 429/401.
        if state == 'interrupted':
            return
        if state == 'stored' and self.received is not None:
            self.budget.finish(ident,'success',size)
            self.receipt_value = self.received
        else:
            self.budget.finish(ident,'blocked',size)


def replay(job, witnessed, code=200, body=None):
    """Call actual existing transport logic with an in-memory opener only."""
    from warehouse_fetch import fetch
    ledger = ReplayLedger(witnessed,job)
    ledger.check(job)
    if body is None:
        body = json.dumps({'status':'success','data':{'candles':[]}}).encode()
    opener = FixtureOpener(job,code,body)
    return fetch(ledger,job,TOKEN,opener=opener,sleep=lambda _: None)
