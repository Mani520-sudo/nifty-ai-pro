"""Bounded private SQLite subprocess for the disabled inspection candidate."""
from contextlib import closing
import json
import math
from pathlib import Path
import re
import resource
import sqlite3
import subprocess
import sys
import time

MAX_DB = 16 * 1024 * 1024
MAX_OUTPUT = 256 * 1024
SCHEMA_SQL = {
    'registration': 'CREATE TABLE registration (fingerprint TEXT PRIMARY KEY, ledger_id TEXT NOT NULL, evaluator_uid INTEGER NOT NULL)',
    'attempts': 'CREATE TABLE attempts (id INTEGER PRIMARY KEY, job TEXT NOT NULL, source TEXT NOT NULL, sent REAL NOT NULL, bytes INTEGER NOT NULL, state TEXT NOT NULL, status INTEGER, retry_at REAL NOT NULL DEFAULT 0, finished REAL, approval_sha256 TEXT)',
    'receipt_index': 'CREATE TABLE receipt_index (job TEXT PRIMARY KEY, digest TEXT NOT NULL)',
    'reviews': 'CREATE TABLE reviews (attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id), approval_sha256 TEXT NOT NULL, reviewer TEXT NOT NULL, reviewed_utc TEXT NOT NULL)',
    'attempts_by_job': 'CREATE INDEX attempts_by_job ON attempts(job,id)',
}


def _tokens(s):
    tokens = re.findall(r'[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[(),]|[^\s]', s, re.ASCII)
    return tuple(tokens)  # preserve boundaries and case; unknown syntax cannot match


def _rows(db, sql, cap):
    rows = db.execute(sql).fetchmany(cap + 1)
    if len(rows) > cap:
        raise ValueError('journal cardinality limit')
    return rows


def _budget(db, seconds=2.0, steps=2000000):
    deadline = time.monotonic() + seconds
    remaining = steps
    def progress():
        nonlocal remaining
        remaining -= 100
        return int(remaining <= 0 or time.monotonic() >= deadline)
    db.set_progress_handler(progress, 100)
    for name, limit in [('LENGTH',65536),('SQL_LENGTH',16384),('COLUMN',32),
                        ('EXPR_DEPTH',32),('COMPOUND_SELECT',4),('VDBE_OP',25000),
                        ('ATTACHED',0),('TRIGGER_DEPTH',0),('WORKER_THREADS',0)]:
        category = getattr(sqlite3, 'SQLITE_LIMIT_' + name)
        db.setlimit(category, limit)
        if db.getlimit(category) > limit:
            raise ValueError('SQLite limit unavailable')


def _inspect(raw, *, seconds=2.0, steps=2000000):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_DB:
        raise ValueError('journal byte limit')
    with closing(sqlite3.connect(':memory:')) as db, closing(sqlite3.connect(':memory:')) as ref:
        for ddl in SCHEMA_SQL.values():
            ref.execute(ddl)
        db.deserialize(raw)
        _budget(db, seconds, steps)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA temp_store=MEMORY')
        db.execute('PRAGMA query_only=ON')
        def schema(conn):
            return {(t,n,table,_tokens(s) if s is not None else None)
                    for t,n,table,s in _rows(conn,'SELECT type,name,tbl_name,sql FROM sqlite_master LIMIT 8',7)}
        try:
            matched = schema(db) == schema(ref)
        except ValueError:
            matched = False
        if not matched:
            raise ValueError('original journal DDL mismatch')
        # Cross-check actual SQLite interpretation, not just stored DDL text.
        for table in ('registration','attempts','receipt_index','reviews'):
            for pragma in ('table_xinfo','foreign_key_list','index_list'):
                query = f'PRAGMA {pragma}({table})'
                if _rows(db,query,16) != _rows(ref,query,16):
                    raise ValueError('original journal DDL mismatch')
        for index in ('attempts_by_job','sqlite_autoindex_registration_1','sqlite_autoindex_receipt_index_1'):
            query = f'PRAGMA index_xinfo({index})'
            if _rows(db,query,16) != _rows(ref,query,16):
                raise ValueError('original journal DDL mismatch')
        if _rows(db,'PRAGMA quick_check(1)',1) != [('ok',)]:
            raise ValueError('journal integrity failure')
        registration = _rows(db,'SELECT fingerprint,ledger_id,evaluator_uid FROM registration LIMIT 2',1)
        attempts = _rows(db,'SELECT job,source,bytes,state,status,finished,sent,approval_sha256,retry_at FROM attempts LIMIT 121',120)
        index = _rows(db,'SELECT job,digest FROM receipt_index LIMIT 121',120)
        if _rows(db,'SELECT attempt_id FROM reviews LIMIT 1',0) or len(registration)!=1 or len(attempts)!=120 or len(index)!=120:
            raise ValueError('journal cardinality mismatch')
        # Bounded pipe result, independent of malformed SQLite cell content.
        for row in registration + attempts + index:
            for v in row:
                if (type(v) is str and len(v)<=128 and v.isascii()) or type(v) is int or (type(v) is float and math.isfinite(v)):
                    continue
                raise ValueError('invalid journal cell')
        return registration, attempts, index


def read_journal(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_DB:
        raise ValueError('journal byte limit')
    # Isolated Python, private pipe, fixed module path; no original file access.
    try:
        p = subprocess.run([sys.executable,'-I','-S','-B',str(Path(__file__).resolve())],
                           input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=8, check=False, env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    except subprocess.TimeoutExpired:
        raise ValueError('journal execution budget exhausted') from None
    if p.returncode or len(p.stdout)>MAX_OUTPUT:
        # Only fixed diagnostic codes from the worker; never echo cell data.
        if p.returncode==2 and p.stdout==b'DDL':
            raise ValueError('original journal DDL mismatch')
        raise ValueError('journal validation or execution budget failed')
    return json.loads(p.stdout)


def _worker():
    resource.setrlimit(resource.RLIMIT_AS,(256*1024*1024,256*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(3,4))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
    try:
        raw = sys.stdin.buffer.read(MAX_DB+1)
        result = json.dumps(_inspect(raw),separators=(',',':'),allow_nan=False).encode('ascii')
        if len(result)>MAX_OUTPUT:
            raise ValueError('journal output limit')
        sys.stdout.buffer.write(result)
    except Exception as exc:
        if isinstance(exc,ValueError) and str(exc)=='original journal DDL mismatch':
            sys.stdout.buffer.write(b'DDL')
        return 2
    return 0


if __name__=='__main__':
    sys.exit(_worker())
