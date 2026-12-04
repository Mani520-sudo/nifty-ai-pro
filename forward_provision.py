"""One-time custodian provisioning candidate. Do not run before independent
approval of implementation, registration history, rights and deployment.

Never generates approval/activation documents. No broker access. An interrupted
provision consumes the external registration marker and requires manual reviewed
recovery, not rerun. Install only reviewed code in root-controlled custody.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
import pwd
import sqlite3
import stat
import subprocess

from acquisition import check_permission, source_scopes
from forward_budget import Blocked
from forward_production import production_plan, verify_code
from forward_production_budget import (
    BASE, ACCOUNT, STORE, WITNESS, GATE, APPROVAL, READY, REGISTRATION,
    protected_parent, read_root_json, validate_gate,
)
from forward_witness import line
from pilot_budget import digest, encoded
from warehouse_fetch import Journal


def sync_dir(path):
    fd = os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path,data,mode,uid=0,gid=0):
    fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as file:
        os.fchown(file.fileno(),uid,gid)
        os.fchmod(file.fileno(),mode)
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    sync_dir(path.parent)


def make_database(path, statements, args, uid, gid):
    # Exclusive initial creation. Never connect in SQLite create mode.
    write_new(path,b'',0o600)
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)) as db:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        for sql,params in zip(statements,args,strict=True):
            db.execute(sql,params)
        db.commit()
    os.chown(path,uid,gid,follow_symlinks=False)
    sync_dir(path.parent)


def provision():
    if os.geteuid()!=0:
        raise Blocked('original custodian must provision reviewed code as root')
    os.umask(0o077)
    evaluator = pwd.getpwnam('nifty-evaluator')
    uid,gid = evaluator.pw_uid,evaluator.pw_gid
    if uid==0 or gid==0:
        raise Blocked('non-root evaluator required')
    plan,jobs = production_plan()
    verify_code(plan)
    protected_parent(GATE)
    info = BASE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=gid or stat.S_IMODE(info.st_mode)!=0o750:
        raise Blocked('root-owned base, evaluator group, mode 0750 required')
    # Existing genuine root-controlled documents required; no template or fallback.
    approval = read_root_json(APPROVAL)
    gate = read_root_json(GATE)
    plan_id = digest(encoded(plan))
    scope = source_scopes(jobs)['upstox']
    approval_id = check_permission(approval,plan_id,'upstox',scope)
    transition = validate_gate(gate,plan_id,approval_id,scope,uid,datetime.now(timezone.utc))
    anchor = Journal.anchor(STORE)
    protected_parent(REGISTRATION)
    for path in (REGISTRATION, READY, ACCOUNT, STORE, WITNESS, anchor):
        if os.path.lexists(path):
            raise Blocked('existing or partial provisioning; restore through independent review')
    # Missing paths alone do not prove no previous grant. The custodian's reviewed
    # registration_history_resolved flag must bind independently inspected records.
    marker = encoded({'transition':transition,'version':2})
    write_new(REGISTRATION,marker,0o644)
    # Keep evaluator locked out until the final stage; no temporary live state.
    ACCOUNT.mkdir(mode=0o700)
    STORE.mkdir(mode=0o700)
    make_database(ACCOUNT/'usage.sqlite',[
        'CREATE TABLE production_identity(purpose TEXT NOT NULL)',
        "INSERT INTO production_identity VALUES ('v1.2-single-forward-allocation')",
        "CREATE TABLE forward_policy(id INTEGER PRIMARY KEY CHECK(id=1),evidence TEXT NOT NULL,legacy_total TEXT NOT NULL CHECK(legacy_total='UNKNOWN'))",
        "INSERT INTO forward_policy VALUES (1,?,'UNKNOWN')",
        "CREATE TABLE forward_attempts(id INTEGER PRIMARY KEY,day TEXT NOT NULL,minutes INTEGER NOT NULL,bytes INTEGER NOT NULL CHECK(bytes>=0),outcome TEXT NOT NULL CHECK(outcome IN ('pending','success','failed','blocked')),receipt_sha256 TEXT)",
        'CREATE TABLE reservations(id INTEGER PRIMARY KEY,settled INTEGER NOT NULL)',
        'CREATE TABLE holds(source TEXT NOT NULL)',
        'CREATE TABLE cooldowns(source TEXT NOT NULL)',
    ],[(),(),(),(transition,),(),(),(),()],uid,gid)
    # Empty hold/reservation tables are permitted only after the genuine gate
    # confirms no unsettled legacy restriction/charge remains. No legacy state erased.
    make_database(STORE/'pilot.sqlite',[
        'CREATE TABLE registration(id TEXT PRIMARY KEY)',
        'INSERT INTO registration VALUES (?)',
        'CREATE TABLE attempts(id INTEGER PRIMARY KEY,job TEXT,source TEXT,sent REAL,bytes INTEGER,state TEXT,status INTEGER,retry_at REAL DEFAULT 0,finished REAL,approval_sha256 TEXT)',
        'CREATE TABLE reviews(attempt_id INTEGER PRIMARY KEY,approval_sha256 TEXT,reviewer TEXT,reviewed_utc TEXT)',
        'CREATE TABLE records(job TEXT PRIMARY KEY,receipt BLOB,receipt_hash TEXT,body BLOB,rows BLOB)',
    ],[(),(plan_id,),(),(),()],uid,gid)
    write_new(anchor,encoded(plan),0o640,gid=gid)
    write_new(WITNESS,line({'transition':transition,'version':2}).encode(),0o660,gid=gid)
    subprocess.run(['/usr/bin/chattr','+a',str(WITNESS)],check=True,
                   env={'PATH':'/usr/bin:/bin'},timeout=15)
    # Check actual flag; unsupported filesystem fails closed before READY.
    import fcntl,struct
    from forward_production_budget import FS_IOC_GETFLAGS,FS_APPEND_FL
    fd = os.open(WITNESS,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        flags = bytearray(struct.calcsize('l'))
        fcntl.ioctl(fd,FS_IOC_GETFLAGS,flags,True)
        if not struct.unpack('l',flags)[0]&FS_APPEND_FL:
            raise Blocked('append-only protection unavailable')
    finally:
        os.close(fd)
    for directory in (ACCOUNT,STORE):
        sync_dir(directory)
        os.chown(directory,uid,gid,follow_symlinks=False)
    sync_dir(BASE)
    # Revalidate exact unexpired documents immediately before ready marker.
    if (read_root_json(GATE)!=gate or read_root_json(APPROVAL)!=approval):
        raise Blocked('approval or gate changed during provisioning')
    check_permission(approval,plan_id,'upstox',scope)
    validate_gate(gate,plan_id,approval_id,scope,uid,datetime.now(timezone.utc))
    write_new(READY,marker,0o640,gid=gid)
    return {'status':'PROVISIONED_NOT_DISPATCHED','plan_sha256':plan_id}


if __name__=='__main__':
    print(json.dumps(provision(),indent=2))
