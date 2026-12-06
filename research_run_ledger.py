"""Durable synthetic experiment dispatch ledger, not a training permission.

Trusted local directory, cooperating callers, SQLite rollback journal with FULL
synchronous commits. No repair, reset, retry, market access or model fitting.
An interrupted reservation remains spent. The ledger is not tamper-evident.
"""
import hashlib
import json
import math
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

VERSION = 'synthetic-dispatch-ledger-v1'
MODELS = ('frequency', 'logistic', 'hist_gradient')
# Matches research_experiment._losses; allow one rounding ULP for fsum/n.
LOSS_EPSILON = 1e-15
MAX_LOG_LOSS = math.nextafter(max(-math.log(LOSS_EPSILON),
    -math.log1p(-(1.-LOSS_EPSILON))), math.inf)
HEX = re.compile(r'[0-9a-f]{64}')
FAILURES = ('preprocessing', 'prediction', 'outcomes', 'scoring', 'interrupted',
            'insufficient_classes', 'fit_or_prediction_failed')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode('ascii')).hexdigest()


def _integer(x, low, high):
    return type(x) is int and low <= x <= high


def _manifest(m):
    if type(m) is not dict or set(m) != {'version', 'scope', 'recipe_sha256',
            'input_sha256', 'runtime_sha256', 'code_sha256', 'folds', 'models', 'max_attempts'}:
        raise ValueError('invalid manifest keys')
    if m['version'] != VERSION or m['scope'] != 'synthetic-only':
        raise ValueError('synthetic-only ledger required')
    for name in ('recipe_sha256', 'input_sha256', 'runtime_sha256', 'code_sha256'):
        if type(m[name]) is not str or not HEX.fullmatch(m[name]):
            raise ValueError('invalid manifest digest')
    folds, models = m['folds'], m['models']
    if type(folds) is not list or not 1 <= len(folds) <= 32:
        raise ValueError('invalid fold list')
    keys = []
    for f in folds:
        if (type(f) is not list or len(f) != 2 or not _integer(f[0], 0, 31)
                or not (f[1] is None or _integer(f[1], 0, 31))):
            raise ValueError('invalid fold key')
        keys.append((f[0], -1 if f[1] is None else f[1]))
    if len(set(keys)) != len(keys):
        raise ValueError('duplicate fold')
    if (type(models) is not list or not 1 <= len(models) <= 3
            or any(type(v) is not str or v not in MODELS for v in models)
            or len(set(models)) != len(models) or 'frequency' not in models):
        raise ValueError('invalid model list')
    if not _integer(m['max_attempts'], len(keys)*len(models), len(keys)*len(models)):
        raise ValueError('invalid dispatch budget')
    return _json(m), [(o, i, model) for o, i in keys for model in models]


def _result(result, model):
    if type(result) is not dict or set(result) != {'scheduled', 'supplied', 'ready',
            'predictions', 'scored', 'brier', 'log_loss', 'paired_frequency_brier',
            'paired_frequency_log_loss', 'prediction_sha256', 'outcome_sha256'}:
        raise ValueError('invalid score keys')
    s, u, r, p, n = (result[k] for k in ('scheduled', 'supplied', 'ready', 'predictions', 'scored'))
    if not all(_integer(v, 0, 20000) for v in (s,u,r,p,n)) or not (
            u <= s and r <= u and p <= u and max(0,r+p-u) <= n <= min(r,p)):
        raise ValueError('inconsistent score counts')
    for key in ('brier', 'log_loss', 'paired_frequency_brier', 'paired_frequency_log_loss'):
        v = result[key]
        if n == 0:
            if v is not None:
                raise ValueError('unscored losses must be null')
        elif type(v) not in (int,float) or not 0 <= v <= (1 if 'brier' in key else MAX_LOG_LOSS) or not math.isfinite(v):
            raise ValueError('invalid loss')
    if model == 'frequency' and (result['brier'] != result['paired_frequency_brier']
            or result['log_loss'] != result['paired_frequency_log_loss']):
        raise ValueError('contradictory frequency baseline losses')
    for key in ('prediction_sha256', 'outcome_sha256'):
        if type(result[key]) is not str or not HEX.fullmatch(result[key]):
            raise ValueError('invalid result digest')
    return _json(result)


@contextmanager
def _db(path):
    # mode=rw prevents silently creating an empty replacement ledger.
    if not os.path.lexists(path):
        raise FileNotFoundError('ledger not published')
    conn = sqlite3.connect(Path(path).absolute().as_uri()+'?mode=rw', uri=True,
                           timeout=5, isolation_level=None)
    try:
        conn.execute('PRAGMA synchronous=FULL')
        if conn.execute('PRAGMA journal_mode').fetchone() != ('delete',):
            raise ValueError('unexpected journal mode')
        conn.execute('BEGIN IMMEDIATE')
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def create(path, manifest):
    """Publish only a committed database; preserve failed staging files.

    The sibling .initializing path is reserved for this ledger. Trusted local
    directory and cooperating callers required. A reader before publication
    gets FileNotFoundError; it never opens the incomplete staging database.
    No power-loss or malicious-directory guarantee.
    """
    canonical, slots = _manifest(manifest)
    path = Path(path)
    if path.name.endswith('.initializing'):
        raise ValueError('reserved staging suffix')
    if os.path.lexists(path):
        raise FileExistsError(path)
    staging = path.with_name(path.name + '.initializing')
    fd = os.open(staging, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    # Recheck after claiming staging, in case another creator just published.
    if os.path.lexists(path):
        staging.unlink()
        raise FileExistsError(path)
    with _db(staging) as db:
        db.execute('CREATE TABLE manifest (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, digest TEXT NOT NULL)')
        db.execute('CREATE TABLE dispatch (outer_i INTEGER, inner_i INTEGER, model TEXT, state TEXT NOT NULL, result TEXT, PRIMARY KEY(outer_i,inner_i,model)) WITHOUT ROWID')
        db.execute('INSERT INTO manifest VALUES(1,?,?)', (canonical, _digest(manifest)))
        db.executemany("INSERT INTO dispatch VALUES(?,?,?,'planned',NULL)", slots)
    # Atomic no-replace publication on the same local filesystem. SQLite
    # has committed and closed the staging DB before the target is visible.
    os.link(staging, path)
    staging.unlink()
    return _digest(manifest)


def _check(db, manifest):
    canonical, slots = _manifest(manifest)
    if db.execute('SELECT id,body,digest FROM manifest LIMIT 2').fetchall() != [(1,canonical,_digest(manifest))]:
        raise ValueError('manifest mismatch')
    rows = db.execute('SELECT outer_i,inner_i,model,state,result FROM dispatch LIMIT 97').fetchall()
    if len(rows) != len(slots) or {row[:3] for row in rows} != set(slots):
        raise ValueError('dispatch scope mismatch')
    for _,_,model,state,body in rows:
        if state in ('planned','reserved') and body is None:
            continue
        if state == 'completed' and type(body) is str and _result(json.loads(body), model) == body:
            continue
        if state == 'failed' and body in FAILURES:
            continue
        raise ValueError('invalid dispatch state')
    return rows


def _published(path):
    if Path(path).name.endswith('.initializing'):
        raise ValueError('reserved staging suffix')
    return path


def _key(outer, inner, model):
    if (not _integer(outer,0,31) or not (inner is None or _integer(inner,0,31))
            or type(model) is not str or model not in MODELS):
        raise ValueError('invalid dispatch key')
    return outer, -1 if inner is None else inner, model


def reserve(path, manifest, outer, inner, model):
    """Commit reservation before dispatch. No second reservation after crash."""
    key = _key(outer,inner,model)
    with _db(_published(path)) as db:
        _check(db,manifest)
        changed = db.execute("UPDATE dispatch SET state='reserved' WHERE outer_i=? AND inner_i=? AND model=? AND state='planned'", key).rowcount
        if changed != 1:
            raise ValueError('dispatch unavailable or already spent')


def finish(path, manifest, outer, inner, model, *, result=None, failure=None):
    """One terminal summary per reservation; no raw rows or exception text."""
    key = _key(outer,inner,model)
    if result is not None and failure is None:
        state, body = 'completed', _result(result, model)
    elif result is None and type(failure) is str and failure in FAILURES:
        state, body = 'failed', failure
    else:
        raise ValueError('one valid terminal result required')
    with _db(_published(path)) as db:
        _check(db,manifest)
        changed = db.execute("UPDATE dispatch SET state=?,result=? WHERE outer_i=? AND inner_i=? AND model=? AND state='reserved'", (state,body,*key)).rowcount
        if changed != 1:
            raise ValueError('dispatch not reserved or already terminal')


def inspect(path, manifest):
    """Consistent read of ledger states, no recovery or training authorization."""
    with _db(_published(path)) as db:
        rows = _check(db,manifest)
        counts = {s:sum(row[3]==s for row in rows) for s in ('planned','reserved','completed','failed')}
        return {'manifest_sha256':_digest(manifest), 'counts':counts,
                'spent':len(rows)-counts['planned'], 'real_training_authorized':False}
