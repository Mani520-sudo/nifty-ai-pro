"""Warehouse-only journal and transport. No pilot ledger or pilot cache is opened."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException, IncompleteRead
import json
import csv
from io import StringIO
import os
from pathlib import Path
import re
import sqlite3
import ssl
import stat
import time
from uuid import uuid4
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

from acquire import NoRedirect, publish
from pilot_budget import Stop, digest, encoded, now
from warehouse_plan import CAPS, RIGHTS, jobs, raw_split


def engine_identity():
    here = Path(__file__).resolve().parent
    names = ('warehouse.py','warehouse_fetch.py','warehouse_plan.py','warehouse_store.py',
             'pilot_sessions.py','pilot_budget.py','coverage_pilot.py','intraday_pilot.py',
             'acquire.py','quality.py','requirements.lock','requirements-warehouse.lock')
    return {name:digest((here/name).read_bytes()) for name in names}


def freeze(plan):
    return encoded(dict(plan=plan, implementation=engine_identity()))


def authorized(document, plan_id, source):
    try:
        issued = datetime.fromisoformat(document['issued_utc'])
        expires = datetime.fromisoformat(document['expires_utc'])
        instant = datetime.now(timezone.utc)
        valid = (document['plan_sha256']==plan_id and document['independent_review_approved'] is True
                 and document['incremental_inr']==0 and type(document['incremental_inr']) is int
                 and document['calendar_and_exceptions_reviewed'] is True
                 and document['local_only'] is True and document['reviewer'].strip()
                 and document['permissions'][source]['bulk_local_use'] is True
                 and document['permissions'][source]['evidence'].strip()
                 and issued <= instant < expires and expires-issued <= timedelta(days=30))
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        valid = False
    if not valid:
        raise Stop('independent plan, calendar, cost and source-specific permission approval required')
    return digest(encoded(document))


class Journal:
    """Call under the warehouse directory lock. SQLite commits reservations before I/O."""
    @staticmethod
    def anchor(root):
        return root.with_name('.'+root.name+'.registration-id')

    @staticmethod
    def require_private_owner(path):
        if not path.is_dir() or path.resolve()!=path:
            raise Stop('evaluator must provision a private local warehouse directory')
        info = path.stat()
        if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:
            raise Stop('warehouse custody requires its owner and directory mode 0700')

    @classmethod
    def initialize(cls, root, plan):
        cls.require_private_owner(root)
        if any(p.name!='lock' for p in root.iterdir()):
            raise Stop('warehouse already used; restore the reviewed control state')
        manifest = freeze(plan)
        ledger_id = uuid4().hex
        # Outside the store so that losing even the entire store cannot renew its budget.
        try:
            with cls.anchor(root).open('x') as guard:
                guard.write(ledger_id)
                guard.flush()
                os.fsync(guard.fileno())
        except FileExistsError:
            raise Stop('registration already consumed; restore the reviewed control state') from None
        parent_fd = os.open(root.parent, os.O_RDONLY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
        sealed = root/'sealed'
        sealed.mkdir(mode=0o700)
        publish(sealed/'registration.json',manifest)
        conn = sqlite3.connect(sealed/'requests.sqlite')
        try:
            conn.execute('PRAGMA synchronous=FULL')
            conn.execute('CREATE TABLE registration (fingerprint TEXT PRIMARY KEY, ledger_id TEXT NOT NULL, evaluator_uid INTEGER NOT NULL)')
            conn.execute('INSERT INTO registration VALUES (?,?,?)',(digest(manifest),ledger_id,os.geteuid()))
            conn.execute('''CREATE TABLE attempts (
                id INTEGER PRIMARY KEY, job TEXT NOT NULL, source TEXT NOT NULL, sent REAL NOT NULL,
                bytes INTEGER NOT NULL, state TEXT NOT NULL, status INTEGER, retry_at REAL NOT NULL DEFAULT 0,
                finished REAL, approval_sha256 TEXT)''')
            conn.execute('CREATE INDEX attempts_by_job ON attempts(job,id)')
            conn.execute('CREATE TABLE receipt_index (job TEXT PRIMARY KEY, digest TEXT NOT NULL)')
            conn.execute('''CREATE TABLE reviews (attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id),
                approval_sha256 TEXT NOT NULL, reviewer TEXT NOT NULL, reviewed_utc TEXT NOT NULL)''')
            conn.commit()
        finally:
            conn.close()

    def __init__(self, root, plan):
        from datetime import date
        self.root = root
        self.sealed = root/'sealed'
        self.require_private_owner(root)
        if not self.sealed.is_dir():
            raise Stop('missing warehouse control state; restore the reviewed ledger')
        self.require_private_owner(self.sealed)
        self.plan = plan
        manifest = freeze(plan)
        self.id = digest(manifest)
        self.allowed = {j.key:j for j in jobs(date.fromisoformat(plan['start']),date.fromisoformat(plan['end']))}
        marker, db = self.sealed/'registration.json', self.sealed/'requests.sqlite'
        if not all(p.is_file() for p in (marker,db,self.anchor(root))):
            raise Stop('missing warehouse control state; register once or restore the reviewed ledger')
        if marker.read_bytes()!=manifest:
            raise Stop('warehouse registration or implementation changed')
        self.conn = sqlite3.connect(db.as_uri()+'?mode=rw',uri=True)
        self.conn.execute('PRAGMA synchronous=FULL')
        tables = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'registration','attempts','receipt_index','reviews'} <= tables or self.conn.execute(
                'SELECT fingerprint,ledger_id,evaluator_uid FROM registration').fetchall()!=[(self.id,self.anchor(root).read_text(),os.geteuid())]:
            self.conn.close()
            raise Stop('invalid or replaced warehouse journal')

    def close(self):
        self.conn.close()

    def check(self, job):
        if self.allowed.get(job.key)!=job or type(job.minutes) is not int:
            raise Stop('outside fixed warehouse request allowlist')

    def receipt(self, job):
        self.check(job)
        path = self.sealed/'receipts'/raw_split(job)/(job.key+'.json')
        anchor = self.conn.execute('SELECT digest FROM receipt_index WHERE job=?',(job.key,)).fetchone()
        if not path.exists():
            if anchor:
                raise Stop('anchored receipt is missing')
            stored = self.conn.execute("SELECT 1 FROM attempts WHERE job=? AND state='stored'",(job.key,)).fetchone()
            if stored:
                raise Stop('stored receipt is missing')
            return None
        body = path.read_bytes()
        if anchor and anchor[0]!=digest(body):
            raise Stop('receipt checksum mismatch')
        r = json.loads(body)
        if (r['job'],r['url'],r['source'],r['plan'],r['rights']) != (
                job.key,job.url,job.source,self.id,RIGHTS[job.source]['id']):
            raise Stop('receipt lineage mismatch')
        stamp = datetime.fromisoformat(r['received_utc'])
        if stamp.utcoffset() is None or not re.fullmatch('[a-f0-9]{64}',r['sha256']):
            raise Stop('invalid receipt time or digest')
        # A crash after immutable receipt publication may precede the index commit.
        if not anchor:
            self.raw(r)
            with self.conn:
                self.conn.execute('INSERT INTO receipt_index VALUES (?,?)',(job.key,digest(body)))
        return r

    def raw(self, receipt):
        job = self.allowed[receipt['job']]
        raw = (self.sealed/'raw'/raw_split(job)/job.source/receipt['sha256']).read_bytes()
        if digest(raw)!=receipt['sha256'] or len(raw)!=receipt['size']:
            raise Stop('raw integrity failure')
        return raw

    def totals(self):
        return self.conn.execute('SELECT count(*), coalesce(sum(bytes),0) FROM attempts').fetchone()

    def blocker(self, source):
        return self.conn.execute("""SELECT a.id,a.finished,a.approval_sha256 FROM attempts a LEFT JOIN reviews r ON a.id=r.attempt_id
            WHERE a.source=? AND a.state IN ('denied','invalid') AND r.attempt_id IS NULL ORDER BY a.id LIMIT 1""",
            (source,)).fetchone()

    def require_source_open(self, source):
        block = self.blocker(source)
        if block:
            raise Stop(f'{source} suspended by attempt {block[0]}; fresh independent review required')

    def review(self, source, approval):
        approval_sha=authorized(approval,self.id,source)
        block = self.blocker(source)
        if not block:
            raise Stop('source has no pending denial or invalid response')
        try:
            record = approval['recovery']
            reviewed = datetime.fromisoformat(record['reviewed_utc'])
            valid = (approval_sha!=block[2] and record['source']==source
                     and type(record['attempt_id']) is int and record['attempt_id']==block[0]
                     and reviewed.utcoffset() is not None and block[1] < reviewed.timestamp() <= time.time())
        except (KeyError,TypeError,ValueError,OverflowError):
            valid = False
        if not valid:
            raise Stop('fresh source approval must reference the pending attempt and postdate it')
        with self.conn:
            self.conn.execute('INSERT INTO reviews VALUES (?,?,?,?)',
                              (block[0],approval_sha,approval['reviewer'],record['reviewed_utc']))

    def job_outcome(self, job):
        last = self.conn.execute("""SELECT a.state,r.attempt_id FROM attempts a
            LEFT JOIN reviews r ON r.attempt_id=a.id WHERE job=? ORDER BY a.id DESC LIMIT 1""",(job.key,)).fetchone()
        if not last:
            return 'pending'
        state = 'reviewed' if last[1] is not None else last[0]
        if state in ('credential','reviewed','interrupted','retry'):
            count, = self.conn.execute('SELECT count(*) FROM attempts WHERE job=?',(job.key,)).fetchone()
            if count>=CAPS['per_job_attempts']:
                return 'exhausted'
        return state

    def reserve(self, job, sleep, approval_check=None):
        self.check(job)
        self.require_source_open(job.source)
        count,used = self.totals()
        prior = self.conn.execute('SELECT state,retry_at FROM attempts WHERE job=? ORDER BY id',(job.key,)).fetchall()
        if count>=CAPS['attempts'] or used>=CAPS['response_bytes'] or len(prior)>=CAPS['per_job_attempts']:
            raise Stop('warehouse attempt or byte budget exhausted')
        last, = self.conn.execute('SELECT coalesce(max(sent),0) FROM attempts').fetchone()
        retry_at, = self.conn.execute('SELECT coalesce(max(retry_at),0) FROM attempts').fetchone()
        wait = max(last+1,retry_at)-time.time()
        if wait>60:
            raise Stop('provider retry window still active')
        if wait>0:
            sleep(wait)
        # Reserve a whole response before dispatch. Crashes retain that pessimistic charge.
        maximum = CAPS['candle_response_bytes' if job.source=='upstox' else 'reference_response_bytes']
        allowance = min(maximum, CAPS['response_bytes']-used)
        approval_sha=approval_check() if approval_check else None
        with self.conn:
            cur = self.conn.execute("INSERT INTO attempts(job,source,sent,bytes,state,approval_sha256) VALUES(?,?,?,?,'interrupted',?)",
                                    (job.key,job.source,time.time(),allowance,approval_sha))
        return cur.lastrowid,allowance,len(prior)+1

    def reserve_probe_byte(self, ident):
        # Caller holds the store lock. Reserve before reading even the EOF probe.
        if self.totals()[1] >= CAPS['response_bytes']:
            return False
        with self.conn:
            self.conn.execute('UPDATE attempts SET bytes=bytes+1 WHERE id=?', (ident,))
        return True

    def finish(self, ident, state, code, size, retry_at=0):
        with self.conn:
            self.conn.execute('UPDATE attempts SET state=?,status=?,bytes=?,retry_at=?,finished=? WHERE id=?',
                              (state,code,size,retry_at,time.time(),ident))

    def store(self, job, raw, received):
        self.check(job)
        checksum = digest(raw)
        partition = raw_split(job)
        publish(self.sealed/'raw'/partition/job.source/checksum,raw)
        receipt = dict(job=job.key, source=job.source, url=job.url, rights=RIGHTS[job.source]['id'],
                       plan=self.id, sha256=checksum, size=len(raw), received_utc=received)
        body = encoded(receipt)
        publish(self.sealed/'receipts'/partition/(job.key+'.json'),body)
        with self.conn:
            self.conn.execute('INSERT OR IGNORE INTO receipt_index VALUES (?,?)',(job.key,digest(body)))
        return receipt


class BodyFailure(Stop):
    def __init__(self, message, state, size):
        super().__init__(message)
        self.state = state
        self.size = size


def read_body(response, limit, reserve_probe=lambda: True):
    length = response.headers.get('Content-Length')
    if length is not None:
        if not length.isascii() or not length.isdecimal() or response.headers.get('Transfer-Encoding'):
            raise BodyFailure('invalid response framing', 'invalid', 0)
        digits = length.lstrip('0') or '0'
        if len(digits) > len(str(limit)) or int(digits) > limit:
            raise BodyFailure('excessive response length', 'oversize', 0)
        length = int(digits)
    deadline = time.monotonic() + 90
    buf = bytearray()
    while length is None or len(buf) < length:
        if time.monotonic() >= deadline:
            raise BodyFailure('response time allowance exhausted', 'slow', len(buf))
        size = min(65536, (limit if length is None else length) - len(buf))
        if size == 0:
            if not reserve_probe():
                raise BodyFailure('no global byte allowance to confirm EOF', 'exhausted', len(buf))
            size = 1
        try:
            chunk = response.read1(size)
        except IncompleteRead as exc:
            raise BodyFailure('truncated response', 'interrupted', len(buf)+len(exc.partial)) from None
        except TimeoutError:
            raise BodyFailure('response read timed out', 'slow', len(buf)) from None
        except (HTTPException, OSError):
            raise BodyFailure('transport interrupted', 'interrupted', len(buf)) from None
        buf.extend(chunk)
        if len(buf) > limit or len(chunk) > size:
            raise BodyFailure('response byte allowance exhausted', 'oversize', len(buf))
        if time.monotonic() >= deadline:
            raise BodyFailure('response time allowance exhausted', 'slow', len(buf))
        if not chunk:
            if length is not None:
                raise BodyFailure('truncated response', 'interrupted', len(buf))
            break
    return bytes(buf)


def fetch(journal, job, token=None, *, opener=None, sleep=time.sleep, approval_check=None, pre_dispatch_check=None):
    journal.check(job)
    journal.require_source_open(job.source)
    receipt = journal.receipt(job)
    if receipt:
        journal.raw(receipt)
        return 'cached'
    outcome = journal.job_outcome(job)
    if outcome in ('absent','exhausted','oversize','slow'):
        return outcome
    headers = {}
    if job.source=='upstox':
        if not isinstance(token,str) or not re.fullmatch('[!-~]+',token,re.ASCII):
            raise Stop('valid private token required')
        headers = {'Authorization':'Bearer '+token,'Accept':'application/json','User-Agent':'NIFTY-AI-PRO/1.1'}
    elif token is not None:
        raise Stop('NSE reference cannot receive a credential')
    opener = opener or build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))
    while True:
        ident,allowance,attempt = journal.reserve(job,sleep,approval_check)
        size_read = 0
        code = None
        request = Request(job.url,headers=headers,method='GET')
        # A failed final authorization retains the durable pessimistic reservation.
        # No request is opened and a production resume must reject the pending attempt.
        if pre_dispatch_check is not None:
            pre_dispatch_check()
        try:
            try:
                response = opener.open(request,timeout=20)
            except HTTPError as exc:
                response = exc
            with response:
                code = response.getcode()
                if code==401:
                    journal.finish(ident,'credential',code,0)
                    raise Stop('HTTP 401; check credentials before resuming')
                if code in (402,403) or 300<=code<400:
                    journal.finish(ident,'denied',code,0)
                    raise Stop(f'HTTP {code}; stopped before following any redirect or reading error text')
                body = read_body(response,allowance,lambda: journal.reserve_probe_byte(ident))
                size_read = len(body)
                retry = response.headers.get('Retry-After')
        except BodyFailure as exc:
            journal.finish(ident,exc.state,code,exc.size)
            raise
        except (URLError,OSError,HTTPException):
            journal.finish(ident,'interrupted',code,size_read)
            raise Stop('transport interrupted') from None
        if code in (429,500,502,503,504):
            delay = 2**attempt
            if retry:
                try:
                    instant = datetime.now(timezone.utc)
                    if retry.isascii() and retry.isdecimal():
                        digits = retry.lstrip('0') or '0'
                        if len(digits) > 12:
                            raise ValueError('unrepresentable retry window')
                        resume = instant + timedelta(seconds=int(digits))
                    else:
                        resume = parsedate_to_datetime(retry)
                    delay = max(delay,(resume-instant).total_seconds())
                except (TypeError,ValueError,OverflowError):
                    journal.finish(ident,'invalid',code,len(body))
                    raise Stop('invalid retry window') from None
            state = 'exhausted' if attempt>=CAPS['per_job_attempts'] else 'retry'
            journal.finish(ident,state,code,len(body),time.time()+delay)
            if state=='exhausted':
                return state
            if delay>60:
                raise Stop('provider retry window still active')
            continue
        if code==404:
            journal.finish(ident,'absent',code,len(body))
            return 'absent'
        if code!=200 or not body or (token and token.encode() in body):
            journal.finish(ident,'invalid',code,len(body))
            raise Stop('invalid status or unsafe response')
        if job.source=='upstox':
            try:
                payload = json.loads(body)
                ok = payload['status']=='success' and isinstance(payload['data']['candles'],list)
            except (KeyError,TypeError,ValueError):
                ok=False
            if not ok:
                journal.finish(ident,'invalid',code,len(body))
                raise Stop('provider did not confirm data access')
        else:
            try:
                fields = csv.DictReader(StringIO(body.decode('utf-8-sig'))).fieldnames or []
                looks_like_report = {'Index Name','Index Date','Open Index Value','High Index Value',
                                     'Low Index Value','Closing Index Value'}.issubset(fields)
            except (ValueError,csv.Error):
                looks_like_report = False
            if not looks_like_report:
                journal.finish(ident,'invalid',code,len(body))
                raise Stop('unexpected NSE response; review source access')
        journal.store(job,body,now())
        journal.finish(ident,'stored',code,len(body))
        return 'stored'
