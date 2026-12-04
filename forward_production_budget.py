"""Production candidate: custodian-owned append-only witness and fixed grant.

No provisioning, token handling or network I/O here. Root is the trusted
custodian boundary; the evaluator may append but cannot rewrite the witness.
Requires a separately reviewed Linux deployment supporting FS_APPEND_FL.
"""
import fcntl
import hashlib
import json
import os
import pwd
import re
import sqlite3
import stat
import struct
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from forward_budget import Blocked, ForwardBudget, OPERATIONS, BYTES
from forward_witness import replay, line, transition_event

BASE = Path('/var/lib/nifty-forward-v12')
ACCOUNT = BASE/'account'
STORE = BASE/'candidates'
WITNESS = BASE/'account.witness'
GATE = BASE/'activation.json'
APPROVAL = BASE/'approval.json'
REGISTRATION = BASE.parent/'.nifty-forward-v12-registration'
READY = BASE/'provisioned.json'
FS_APPEND_FL = 0x20
# Linux FS_IOC_GETFLAGS uses sizeof(long), architecture-dependent.
FS_IOC_GETFLAGS = 0x80006601 | (struct.calcsize('l') << 16)
HEX = re.compile('[0-9a-f]{64}')


def canonical(value):
    return json.dumps(value,sort_keys=True,indent=2,allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def protected_parent(path):
    for parent in path.parents:
        info = parent.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022):
            raise Blocked('custodian directory must be root-owned and not group/other writable')


def read_root_json(path):
    protected_parent(path)
    fd = os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as file:
        info = os.fstat(file.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_nlink != 1 or info.st_mode & 0o022):
            raise Blocked('untrusted custodian document')
        data = file.read(131073)
    if len(data)>131072:
        raise Blocked('oversize custodian document')
    return json.loads(data)


def validate_gate(gate,plan_sha,approval_sha,scope_sha,uid,instant):
    """Validate bindings, not reviewer identity; root must authenticate originals."""
    try:
        flags = ('independent_policy_accepted','implementation_reviewed',
                 'owner_final_accepted','legacy_dispatch_retired',
                 'registration_history_resolved','provider_restrictions_resolved',
                 'entitlement_and_zero_cost_verified','retention_and_use_reviewed',
                 'witness_custody_verified','legacy_records_preserved')
        issued = datetime.fromisoformat(gate['issued_utc'])
        expires = datetime.fromisoformat(gate['expires_utc'])
        ok = (gate['policy']=='v1.2' and gate['legacy_lifetime_usage']=='UNKNOWN'
              and gate['plan_sha256']==plan_sha and gate['approval_sha256']==approval_sha
              and gate['scope_sha256']==scope_sha and type(gate['evaluator_uid']) is int
              and gate['evaluator_uid']==uid and uid>0
              and type(gate['operations']) is int and gate['operations']==OPERATIONS
              and type(gate['bytes']) is int and gate['bytes']==BYTES
              and type(gate['incremental_inr']) is int and gate['incremental_inr']==0
              and all(gate[k] is True for k in flags)
              and all(isinstance(gate[k],str) and HEX.fullmatch(gate[k]) for k in
                      ('legacy_evidence_sha256','review_evidence_sha256','deployment_evidence_sha256',
                       'plan_sha256','approval_sha256','scope_sha256'))
              and isinstance(gate['reviewer'],str) and bool(gate['reviewer'].strip())
              and issued.utcoffset() is not None and expires.utcoffset() is not None
              and issued<=instant<expires and expires-issued<=timedelta(days=30))
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
        ok = False
    if not ok:
        raise Blocked('missing, expired or incompatible independently reviewed activation')
    return sha(canonical(gate))


def evaluator_uid():
    uid = pwd.getpwnam('nifty-evaluator').pw_uid
    if os.geteuid()!=uid or uid==0:
        raise Blocked('run only as the original evaluator, never root or developer')
    return uid


def require_private(path,uid):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=uid or stat.S_IMODE(info.st_mode)!=0o700:
        raise Blocked('private evaluator directory required')
    protected_parent(path)


class ProductionBudget(ForwardBudget):
    """Existing reservation algorithm on a separately provisioned real ledger.

    No automatic initialization. The gate digest is the frozen transition ID.
    The legacy evidence remains outside this ledger and unknown totals stay unknown.
    """
    def _check(self,db):
        if db.execute('SELECT purpose FROM production_identity').fetchall()!=[('v1.2-single-forward-allocation',)]:
            raise Blocked('production registration required')
        if db.execute('SELECT id,evidence,legacy_total FROM forward_policy').fetchall()!=[(1,self.evidence,'UNKNOWN')]:
            raise Blocked('production transition mismatch')
        if (db.execute('SELECT 1 FROM holds LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM cooldowns LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM reservations WHERE settled=0 LIMIT 1').fetchone()):
            raise Blocked('unresolved restriction or prior charge')


def production_snapshot(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_nlink!=1 or info.st_mode & 0o077):
        raise Blocked('private registered account database required')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        return sha('\n'.join(db.iterdump()).encode())


def accounting_rows(path):
    production_snapshot(path)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        return db.execute('SELECT id,day,minutes,bytes,outcome FROM forward_attempts ORDER BY id').fetchall()


class ProtectedBudget:
    def __init__(self,budget,witness,gate_check):
        self.budget,self.witness,self.gate_check = budget,witness,gate_check

    @contextmanager
    def guard(self):
        self.gate_check()
        protected_parent(self.witness)
        fd = os.open(self.witness,os.O_RDWR|os.O_APPEND|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'a+',encoding='ascii') as file:
            info = os.fstat(file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1
                    or info.st_mode & 0o007):
                raise Blocked('invalid root witness custody')
            flags = bytearray(struct.calcsize('l'))
            fcntl.ioctl(file.fileno(),FS_IOC_GETFLAGS,flags,True)
            if not struct.unpack('l',flags)[0]&FS_APPEND_FL:
                raise Blocked('root witness is not filesystem append-only')
            fcntl.flock(file,fcntl.LOCK_EX)
            file.seek(0)
            data = file.read(65537)
            expected = replay(data,self.budget.evidence)
            before = accounting_rows(self.budget.path)
            if before!=expected:
                raise Blocked('ledger rollback or incomplete commit')
            self.gate_check()
            yield
            after = accounting_rows(self.budget.path)
            if after!=before:
                entry = line(transition_event(before,after))
                if replay(data+entry,self.budget.evidence)!=after:
                    raise Blocked('invalid witness transition')
                file.write(entry)
                file.flush()
                os.fsync(file.fileno())

    def totals(self):
        with self.guard():
            return self.budget.totals()

    def reserve(self,day,minutes):
        with self.guard():
            return self.budget.reserve(day,minutes)

    def finish(self,ident,outcome,size=None):
        with self.guard():
            self.budget.finish(ident,outcome,size)
