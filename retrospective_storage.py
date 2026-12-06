"""Candidate storage boundary; generated temporary stores only, no real CLI."""
from contextlib import contextmanager, closing
from hashlib import sha256
from pathlib import Path
import fcntl
import os
import re
import sqlite3
import stat

MAX_DB = 16 * 1024 * 1024
MAX_REG = 16 * 1024 * 1024
MAX_RAW = 3 * 1024 * 1024
MARKER = b'SYNTHETIC_WAREHOUSE_FIXTURE_V1\n'


def digest(raw):
    return sha256(raw).hexdigest()


def _hex(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def _identity(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_nlink,
            st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def _file(fd, cap):
    st = os.fstat(fd)
    if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid()
            or st.st_nlink != 1 or st.st_mode & 0o022 or not 0 <= st.st_size <= cap):
        raise ValueError('unsafe fixture file')
    return st


@contextmanager
def _directory(root_fd, parts):
    fd = os.dup(root_fd)
    try:
        for part in parts:
            if type(part) is not str or part in ('', '.', '..') or '/' in part or '\x00' in part:
                raise ValueError('unsafe directory component')
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            os.close(fd)
            fd = child
            st = os.fstat(fd)
            if st.st_uid != os.geteuid() or st.st_mode & 0o022:
                raise ValueError('unsafe fixture directory')
        yield fd
    finally:
        os.close(fd)


def _read(root_fd, parts, cap):
    if type(parts) is not tuple or not parts or type(cap) is not int or cap < 0:
        raise ValueError('invalid bounded read')
    name = parts[-1]
    if type(name) is not str or name in ('', '.', '..') or '/' in name or '\x00' in name:
        raise ValueError('unsafe file component')
    with _directory(root_fd, parts[:-1]) as parent:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent)
        try:
            before = _file(fd, cap)
            raw = bytearray()
            while len(raw) <= cap:
                chunk = os.read(fd, min(65536, cap + 1 - len(raw)))
                if not chunk:
                    break
                raw.extend(chunk)
            if (len(raw) != before.st_size or len(raw) > cap
                    or _identity(os.fstat(fd)) != _identity(before)
                    or _identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != _identity(before)):
                raise ValueError('fixture file changed during read')
            return bytes(raw)
        finally:
            os.close(fd)


def _quiet(root_fd):
    with _directory(root_fd, ('sealed',)) as sealed:
        for suffix in ('-wal', '-shm', '-journal'):
            try:
                os.stat('requests.sqlite' + suffix, dir_fd=sealed, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise ValueError('unsettled journal sidecar')


def _journal(raw, expected, anchor, keys):
    # Read a private, bounded in-memory copy, never connect to original file.
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(raw)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise ValueError('journal integrity failure')
        for name in ('registration', 'attempts', 'reviews', 'receipt_index'):
            if db.execute('SELECT type FROM sqlite_master WHERE name=?', (name,)).fetchall() != [('table',)]:
                raise ValueError('unexpected journal schema')
        if db.execute('SELECT fingerprint,ledger_id,evaluator_uid FROM registration').fetchall() != [(expected, anchor, os.geteuid())]:
            raise ValueError('registration anchor mismatch')
        if db.execute("SELECT count(*) FROM attempts WHERE finished IS NULL OR state='reserved'").fetchone()[0]:
            raise ValueError('unfinished journal attempt')
        if db.execute("SELECT count(*) FROM attempts a LEFT JOIN reviews r ON a.id=r.attempt_id WHERE a.state IN ('denied','invalid') AND r.attempt_id IS NULL").fetchone()[0]:
            raise ValueError('unresolved journal hold')
        result = {}
        for key in keys:
            rows = db.execute('SELECT digest FROM receipt_index WHERE job=?', (key,)).fetchall()
            if len(rows) != 1 or not _hex(rows[0][0]):
                raise ValueError('missing or invalid receipt index')
            result[key] = rows[0][0]
        return result


@contextmanager
def fixture_storage(root):
    """Synthetic marker is a rehearsal convention, not proof of data origin.

    The caller must supply a generated temporary store. No production wrapper
    or authority check is provided here. Existing lock is never created.
    Root ancestors must be stable under the owner's custody; same-UID hostile
    writers are outside this boundary. Fail closed on detected changes.
    """
    root = Path(root)
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError('absolute non-symlink fixture root required')
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    lock = None
    try:
        st = os.fstat(fd)
        if st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o700:
            raise ValueError('private fixture root required')
        if _read(fd, ('synthetic-fixture-marker',), 128) != MARKER:
            raise ValueError('synthetic fixture marker required')
        lock = os.open('lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=fd)
        before = _file(lock, 4096)
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        _quiet(fd)
        yield fd
        _quiet(fd)
        if _identity(os.stat('lock', dir_fd=fd, follow_symlinks=False)) != _identity(before):
            raise ValueError('lock changed during inspection')
    finally:
        if lock is not None:
            os.close(lock)
        os.close(fd)


def inspect_fixture_store(root, *, year, month, expected_registration_sha256):
    """Run only on generated synthetic stores, not the real evaluator store.

    Integrates the candidate parser through its exact scope and receipt checks.
    Real engine/reference checks, actual external anchor, full-study counts,
    owner attestation and independent policy approval remain outside this API.
    """
    from retrospective_inspection import _month, _scope, _receipt, inspect_fixture_month
    _month(year, month)  # reject protected months before opening root
    if not _hex(expected_registration_sha256):
        raise ValueError('expected registration fingerprint required')
    with fixture_storage(root) as fd:
        reg = _read(fd, ('sealed', 'registration.json'), MAX_REG)
        _, _, _, jobs = _scope(reg, expected_registration_sha256, year, month)
        # Synthetic anchor deliberately lives inside fixture, never touches
        # the real adjacent registration-id file.
        anchor = _read(fd, ('synthetic-anchor',), 128).decode('ascii')
        if not re.fullmatch('[0-9a-f]{32}', anchor):
            raise ValueError('invalid fixture anchor')
        journal = _read(fd, ('sealed', 'requests.sqlite'), MAX_DB)
        index = _journal(journal, expected_registration_sha256, anchor,
                         tuple(key for key, _ in jobs.values()))
        objects = {}
        for key, url in jobs.values():
            parts = ('sealed', 'receipts', 'development', key + '.json')
            receipt = _read(fd, parts, 65536)
            r, _ = _receipt(receipt, index[key], expected_registration_sha256, key, url)
            raw_parts = ('sealed', 'raw', 'development', 'upstox', r['sha256'])
            raw = _read(fd, raw_parts, MAX_RAW)
            if len(raw) != r['size'] or digest(raw) != r['sha256']:
                raise ValueError('raw payload mismatch')
            objects['/'.join(parts)] = receipt
            objects['/'.join(raw_parts)] = raw
        # Recheck control bytes before parser execution and after it returns.
        def stable():
            _quiet(fd)
            if (_read(fd, ('sealed', 'registration.json'), MAX_REG) != reg
                    or _read(fd, ('sealed', 'requests.sqlite'), MAX_DB) != journal
                    or _read(fd, ('synthetic-anchor',), 128).decode('ascii') != anchor):
                raise ValueError('control state changed')
        stable()
        result = inspect_fixture_month(fixture_id='synthetic:storage', registration=reg,
                    expected_registration_sha256=expected_registration_sha256,
                    year=year, month=month, receipt_index=index, objects=objects)
        stable()
    return result
