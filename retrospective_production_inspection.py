"""Review candidate: fixed original warehouse binding, disabled before acceptance."""
from contextlib import contextmanager, closing, ExitStack
from datetime import datetime, timezone, timedelta
from pathlib import Path
import fcntl
import os
import re
import sqlite3
import stat

from retrospective_storage import _read, _quiet, _file, _identity, digest, MAX_DB, MAX_REG, MAX_RAW
from retrospective_full_inspection import ENGINE, MANIFESTS, REPORTS, MONTHS, _routes, _indexed, _parts
from retrospective_inspection import _decode, _hex, _scope, _receipt, _inspect_month

APP = Path('/var/lib/nifty-evaluator/warehouse-app')
FINGERPRINT = '3342b5d4fed3e08187ec867e5587ca6a3d80f53b278554a8c451ae7bebe5b8da'
CHARGED_BYTES = 37192461
PINS = {
    MANIFESTS[0]: '7dbd8d4fd76ce00f5783a2496fc09b485376a2c0e8d8f61fdcf68a72811ba0b4',
    MANIFESTS[1]: 'f18e5b9455e562889d7695aee5d842dfa7fe3029aa80cabcccba0242f5d97532',
    REPORTS[0]: '54c132dfb31985c3c22f535e5e7c0d8754fa2c940166d7f18dd7c10b2b6c7247',
    REPORTS[1]: '31089d40986d011f67a522c49e275f0f4a9b015ed118792dc9b2d9cec9184d1b',
    REPORTS[2]: '78097b55761a5fb3deac4b5da50dd21a4e542ed51a6327997b972c2935faa845',
}
# Only a separately reviewed, explicit activation change can set this pin.
# No environment variable, CLI flag or synthetic marker overrides this gate.
RELEASE_REVIEW_SHA256 = None
SCHEMA_SQL = {
    'registration': 'CREATE TABLE registration (fingerprint TEXT PRIMARY KEY, ledger_id TEXT NOT NULL, evaluator_uid INTEGER NOT NULL)',
    'attempts': '''CREATE TABLE attempts (id INTEGER PRIMARY KEY, job TEXT NOT NULL, source TEXT NOT NULL, sent REAL NOT NULL, bytes INTEGER NOT NULL, state TEXT NOT NULL, status INTEGER, retry_at REAL NOT NULL DEFAULT 0, finished REAL, approval_sha256 TEXT)''',
    'receipt_index': 'CREATE TABLE receipt_index (job TEXT PRIMARY KEY, digest TEXT NOT NULL)',
    'reviews': 'CREATE TABLE reviews (attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id), approval_sha256 TEXT NOT NULL, reviewer TEXT NOT NULL, reviewed_utc TEXT NOT NULL)',
    'attempts_by_job': 'CREATE INDEX attempts_by_job ON attempts(job,id)',
}


@contextmanager
def _root(path, *, private=False):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError('stable absolute original directory required')
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        if st.st_uid != os.geteuid() or st.st_mode & 0o022 or (private and stat.S_IMODE(st.st_mode) != 0o700):
            raise ValueError('original directory custody mismatch')
        yield fd
        end = os.stat(path, follow_symlinks=False)
        if (st.st_dev, st.st_ino, st.st_uid, st.st_mode) != (end.st_dev, end.st_ino, end.st_uid, end.st_mode):
            raise ValueError('original directory replaced')
    finally:
        os.close(fd)


@contextmanager
def _locked(fd):
    lock = os.open('lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = _file(lock, 4096)
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        _quiet(fd)
        yield
        _quiet(fd)
        if _identity(os.stat('lock', dir_fd=fd, follow_symlinks=False)) != _identity(before):
            raise ValueError('original lock replaced')
    finally:
        os.close(lock)


def _original_refs(fd, pins):
    if set(pins) != set(MANIFESTS + REPORTS) or not all(_hex(v) for v in pins.values()):
        raise ValueError('exact reference pins required')
    count = 0
    for name, want in pins.items():
        parts = _parts(name)
        raw = _read(fd, parts, MAX_REG)
        if digest(raw) != want:
            raise ValueError('reference digest mismatch')
        if name in MANIFESTS:
            seen = set()
            for line in raw.decode('utf-8').splitlines():
                h, child = line.split(maxsplit=1)
                key = _parts(child)
                if not _hex(h) or key in seen or len(seen) >= 256 or digest(_read(fd, parts[:-1]+key, MAX_REG)) != h:
                    raise ValueError('manifest child mismatch')
                seen.add(key)
            if not seen or (name == MANIFESTS[1] and ('fee_reference.py',) not in seen):
                raise ValueError('incomplete reference manifest')
            count += len(seen)
    if not _read(fd, ('PHASE_2C_FINAL_REVIEW.md',), MAX_REG).decode('utf-8').strip():
        raise ValueError('missing historical final review')
    return count


def _schema_and_times(raw):
    # Exact original DDL, ignoring whitespace/case only, no extra objects.
    def normalize(s): return re.sub(r'\s+', '', s).lower()
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(raw)
        db.execute('PRAGMA trusted_schema=OFF'); db.execute('PRAGMA query_only=ON')
        rows = db.execute('SELECT type,name,tbl_name,sql FROM sqlite_master').fetchall()
        expected = {('index' if n == 'attempts_by_job' else 'table', n,
                     'attempts' if n == 'attempts_by_job' else n, normalize(s)) for n,s in SCHEMA_SQL.items()}
        expected |= {('index', 'sqlite_autoindex_'+n+'_1', n, None) for n in ('registration','receipt_index')}
        actual = {(t,n,table,normalize(s) if s is not None else None) for t,n,table,s in rows}
        if actual != expected or len(rows) != len(expected):
            raise ValueError('original journal DDL mismatch')
        return {key:(sent,finished) for key,sent,finished in db.execute('SELECT job,sent,finished FROM attempts')}


def _bound(app, refs, *, expected, pins, charged):
    """Private implementation body; only generated fixtures until activation.

    Assumes stable trusted parent directories and cooperating warehouse writers.
    No journal writes, raw output, or alternate-source/holdout payload reads.
    """
    app = Path(app); refs = Path(refs)
    data = app/'data'; root = data/'warehouse-v1'
    with ExitStack() as stack:
        afd = stack.enter_context(_root(app)); dfd = stack.enter_context(_root(data))
        fd = stack.enter_context(_root(root, private=True)); rfd = stack.enter_context(_root(refs))
        stack.enter_context(_locked(fd))
        reg = _read(fd, ('sealed','registration.json'), MAX_REG)
        all_jobs, scoped, counts = _routes(reg, expected)
        impl = _decode(reg, MAX_REG)['implementation']
        if set(impl) != ENGINE or not all(_hex(v) for v in impl.values()):
            raise ValueError('engine identity mismatch')
        def controls():
            for name,want in impl.items():
                if digest(_read(afd, (name,), MAX_REG)) != want:
                    raise ValueError('engine digest mismatch')
            return _original_refs(rfd, pins)
        children = controls()
        anchor = _read(dfd, ('.warehouse-v1.registration-id',), 128).decode('ascii')
        if not re.fullmatch('[0-9a-f]{32}', anchor): raise ValueError('original anchor invalid')
        db = _read(fd, ('sealed','requests.sqlite'), MAX_DB)
        times = _schema_and_times(db)
        index, charges = _indexed(db, expected, anchor, all_jobs)
        if type(charged) is not int or sum(charges.values()) != charged or not 0 < charged <= 192*1024*1024:
            raise ValueError('original charge total mismatch')
        # All allowed receipts and raw hashes preflight before ANY price parsing.
        objects = {}
        for key,url in scoped.items():
            parts = ('sealed','receipts','development',key+'.json')
            body = _read(fd, parts, 65536)
            r, received = _receipt(body, index[key], expected, key, url)
            sent, finished = times[key]
            if r['size'] != charges[key] or not sent <= received.timestamp() <= finished:
                raise ValueError('receipt charge/time mismatch')
            raw_parts = ('sealed','raw','development','upstox',r['sha256'])
            raw = _read(fd, raw_parts, MAX_RAW)
            if len(raw) != r['size'] or digest(raw) != r['sha256']:
                raise ValueError('raw payload mismatch')
            objects['/'.join(parts)] = body; objects['/'.join(raw_parts)] = raw
        sums = {}
        for y,m in MONTHS:
            result = _inspect_month(registration=reg,
                        expected_registration_sha256=expected, year=y, month=m, receipt_index=index, objects=objects)
            for k,v in result.items():
                if type(v) is int: sums[k] = sums.get(k,0)+v
        _quiet(fd)
        if (_read(fd, ('sealed','registration.json'), MAX_REG) != reg or _read(fd, ('sealed','requests.sqlite'), MAX_DB) != db
                or _read(dfd, ('.warehouse-v1.registration-id',), 128).decode('ascii') != anchor or controls() != children):
            raise ValueError('original controls changed')
        for n in (1,5):
            if sums[f'scheduled_{n}m']+counts[f'excluded_{n}m'] != counts[f'full_scheduled_{n}m']:
                raise ValueError('slot denominator mismatch')
        if sums['scheduled_sessions']+counts['excluded_sessions'] != counts['full_scheduled_sessions']:
            raise ValueError('session denominator mismatch')
        return dict(counts, **sums, verified_receipts=68, indexed_receipts=120, engine_matches=12,
                    reference_children=children, evidence_class='LOCAL_CHECKS_NOT_INDEPENDENT',
                    independent_custody_authenticated=False, historical_release_authenticated=False,
                    lifetime_accounting_authenticated=False, real_training_authorized=False)


def inspect_original(*, reference_root, owner_attestation, independent_review_bytes):
    """Disabled candidate. Future activation must pin the actual reviewed release.

    Documentary owner attestation is not a cryptographic identity check.
    The caller must preserve the original dated evidence privately.
    """
    if RELEASE_REVIEW_SHA256 is None:
        raise PermissionError('production inspection not approved')
    if type(independent_review_bytes) is not bytes or digest(independent_review_bytes) != RELEASE_REVIEW_SHA256:
        raise PermissionError('review pin mismatch')
    required = {'review_sha256','plan_sha256','attested_utc','own_account','applicable_terms_checked',
                'private_use_permitted','no_unresolved_material_restriction','inspection_only'}
    if type(owner_attestation) is not dict or set(owner_attestation) != required:
        raise PermissionError('owner attestation required')
    if (owner_attestation['review_sha256'] != RELEASE_REVIEW_SHA256 or owner_attestation['plan_sha256'] != FINGERPRINT
            or any(owner_attestation[k] is not True for k in required-{'review_sha256','plan_sha256','attested_utc'})):
        raise PermissionError('owner rights not attested')
    stamp = datetime.fromisoformat(owner_attestation['attested_utc'])
    now = datetime.now(timezone.utc)
    if stamp.utcoffset() != timedelta(0) or not now-timedelta(days=1) <= stamp <= now or os.geteuid() == 0:
        raise PermissionError('fresh local non-root attestation required')
    return _bound(APP, reference_root, expected=FINGERPRINT, pins=PINS, charged=CHARGED_BYTES)
