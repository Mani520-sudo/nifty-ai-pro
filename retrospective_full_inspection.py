"""Full-scope synthetic control rehearsal. No production entry point."""
from calendar import monthrange
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path, PurePosixPath
import os
import sqlite3
import re

from retrospective_storage import (fixture_storage, _read, _quiet, digest,
                                   MAX_DB, MAX_REG, MAX_RAW)
from retrospective_inspection import (_decode, _grid, _hex, _scope, _receipt,
                                      inspect_fixture_month, PROBE_MONTHS)

ENGINE = frozenset(('warehouse.py','warehouse_fetch.py','warehouse_plan.py',
    'warehouse_store.py','pilot_sessions.py','pilot_budget.py','coverage_pilot.py',
    'intraday_pilot.py','acquire.py','quality.py','requirements.lock','requirements-warehouse.lock'))
MANIFESTS = ('architecture/v1.1/SHA256SUMS.txt', 'architecture/phase2b_reference/SHA256SUMS.txt')
REPORTS = ('PHASE_2C_WAREHOUSE_REPORT.md','PHASE_2C_WAREHOUSE_OPUS_REVIEW.md','PHASE_2C_WAREHOUSE_FIX_REPORT.md')
COLUMNS = {'registration': ('fingerprint','ledger_id','evaluator_uid'),
    'attempts': ('id','job','source','sent','bytes','state','status','retry_at','finished','approval_sha256'),
    'receipt_index': ('job','digest'),
    'reviews': ('attempt_id','approval_sha256','reviewer','reviewed_utc')}
START, END = date(2022,1,1), date(2026,12,3)
MONTHS = tuple((y,m) for y in range(2022,2025) for m in range(1,13) if (y,m) not in PROBE_MONTHS)


def _parts(s):
    if type(s) is not str or not s or s.startswith('/') or any(p in ('','.','..') for p in s.split('/')):
        raise ValueError('unsafe manifest child')
    return tuple(s.split('/'))


def _references(fd, pins):
    # Synthetic pins are inputs to the rehearsal; real pins must be fixed
    # independently in the eventual reviewed production entry point.
    if type(pins) is not dict or set(pins)!=set(MANIFESTS+REPORTS) or not all(_hex(v) for v in pins.values()):
        raise ValueError('exact reference pin set required')
    children=0
    for name,want in sorted(pins.items()):
        parts=('references',)+_parts(name)
        body=_read(fd,parts,MAX_REG)
        if digest(body)!=want: raise ValueError('reference digest mismatch')
        if name in MANIFESTS:
            seen=set()
            for line in body.decode('utf-8').splitlines():
                h,child=line.split(maxsplit=1)
                key=_parts(child)
                if not _hex(h) or key in seen: raise ValueError('invalid manifest entry')
                seen.add(key)
                if len(seen)>256 or digest(_read(fd,parts[:-1]+key,MAX_REG))!=h:
                    raise ValueError('manifest child mismatch')
            if not seen: raise ValueError('empty manifest')
            if name==MANIFESTS[1] and ('fee_reference.py',) not in seen:
                raise ValueError('fee reference missing')
            children+=len(seen)
    if not _read(fd,('references','PHASE_2C_FINAL_REVIEW.md'),MAX_REG).decode('utf-8').strip():
        raise ValueError('missing final review text')
    return children


def _routes(reg,expected):
    if not _hex(expected) or digest(reg)!=expected: raise ValueError('registration mismatch')
    p=_decode(reg,MAX_REG)['plan']
    if (p['start'],p['end'])!=(str(START),str(END)): raise ValueError('wrong registered period')
    all_jobs={}
    for y in range(2022,2027):
        for m in range(1,13):
            a=date(y,m,1); b=min(date(y,m,monthrange(y,m)[1]),END)
            for n in (1,5):
                all_jobs[f'upstox_{a}_{b}_{n}']=f'https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/{n}/{b}/{a}'
    if sorted(u for u in p['routes'] if u.startswith('https://api.upstox.com/'))!=sorted(all_jobs.values()):
        raise ValueError('unexpected registered Upstox routes')
    days={}
    for row in p['calendar']:
        d=date.fromisoformat(row['date'])
        if d in days: raise ValueError('duplicate registered calendar day')
        days[d]=row['windows']
    if set(days)!={START+timedelta(days=i) for i in range((END-START).days+1)}:
        raise ValueError('incomplete registered calendar')
    scoped={}
    for y,m in MONTHS:
        _,_,_,jobs=_scope(reg,expected,y,m)
        scoped.update(jobs.values())
    if len(scoped)!=68 or not all(all_jobs.get(k)==v for k,v in scoped.items()):
        raise ValueError('wrong ordinary-development inventory')
    excluded=[d for d in days if (d.year,d.month) in PROBE_MONTHS]
    counts={'excluded_sessions':sum(bool(days[d]) for d in excluded)}
    for n in (1,5):
        counts[f'excluded_{n}m']=sum(len(_grid(d,days[d],n)) for d in excluded)
        counts[f'full_scheduled_{n}m']=sum(len(_grid(d,w,n)) for d,w in days.items() if d.year<=2024)
    counts['full_scheduled_sessions']=sum(bool(w) for d,w in days.items() if d.year<=2024)
    return all_jobs,scoped,counts


def _indexed(raw,expected,anchor,all_jobs):
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(raw); db.execute('PRAGMA trusted_schema=OFF'); db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise ValueError('journal integrity')
        for name,cols in COLUMNS.items():
            if db.execute('SELECT type FROM sqlite_master WHERE name=?',(name,)).fetchall()!=[('table',)] or tuple(r[1] for r in db.execute('PRAGMA table_info('+name+')'))!=cols:
                raise ValueError('journal schema mismatch')
        if db.execute('SELECT * FROM registration').fetchall()!=[(expected,anchor,os.geteuid())]: raise ValueError('anchor mismatch')
        # Fixed original 120-attempt inventory only; changes require review.
        if db.execute('SELECT count(*) FROM reviews').fetchone()[0]: raise ValueError('unexpected recovery review')
        attempts=db.execute('SELECT job,source,bytes,state,status,finished,sent,approval_sha256,retry_at FROM attempts').fetchall()
        charges={}
        for k,src,size,state,status,finish,sent,approval,retry in attempts:
            if (k not in all_jobs or k in charges or src!='upstox' or type(size) is not int or not 0<=size<=MAX_RAW or state!='stored' or status!=200 or type(finish) not in (int,float) or type(sent) not in (int,float) or not 0<sent<=finish<float('inf') or not _hex(approval) or retry!=0):
                raise ValueError('unexpected attempt history')
            charges[k]=size
        rows=db.execute('SELECT job,digest FROM receipt_index').fetchall()
        index=dict(rows)
        if set(charges)!=set(all_jobs) or set(index)!=set(all_jobs) or len(rows)!=120 or not all(_hex(v) for v in index.values()): raise ValueError('inventory mismatch')
        return index,charges


def inspect_full_fixture(root, *, expected_registration_sha256, reference_pins):
    """Generated fixture only, root named store, siblings engine/references/anchor.

    No production path or CLI. Holds one shared lock for entire run; all
    controls and receipt identities preflight before parsing. Returns counts
    only. Stable trusted ancestors/cooperating writers required.
    """
    root=Path(root)
    if root.name!='store': raise ValueError('synthetic layout required')
    with fixture_storage(root) as fd:
        parent=os.open(root.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            reg=_read(fd,('sealed','registration.json'),MAX_REG)
            all_jobs,scoped,counts=_routes(reg,expected_registration_sha256)
            impl=_decode(reg,MAX_REG)['implementation']
            if set(impl)!=ENGINE or not all(_hex(v) for v in impl.values()): raise ValueError('engine manifest mismatch')
            def controls():
                for name,want in impl.items():
                    if digest(_read(parent,('engine',name),MAX_REG))!=want: raise ValueError('engine digest mismatch')
                return _references(parent,reference_pins)
            children=controls()
            anchor=_read(parent,('.store.registration-id',),128).decode('ascii')
            if not re.fullmatch('[0-9a-f]{32}',anchor): raise ValueError('invalid anchor')
            raw_db=_read(fd,('sealed','requests.sqlite'),MAX_DB)
            index,charges=_indexed(raw_db,expected_registration_sha256,anchor,all_jobs)
            receipts={}
            for k,url in scoped.items():
                parts=('sealed','receipts','development',k+'.json')
                body=_read(fd,parts,65536)
                r,_=_receipt(body,index[k],expected_registration_sha256,k,url)
                if r['size']!=charges[k]: raise ValueError('receipt charge mismatch')
                receipts[k]=(parts,body,r)
            sums={}
            for y,m in MONTHS:
                _,_,_,jobs=_scope(reg,expected_registration_sha256,y,m)
                objects={}
                for k,_ in jobs.values():
                    parts,body,r=receipts[k]
                    raw_parts=('sealed','raw','development','upstox',r['sha256'])
                    raw=_read(fd,raw_parts,MAX_RAW)
                    if len(raw)!=r['size'] or digest(raw)!=r['sha256']: raise ValueError('raw payload mismatch')
                    objects['/'.join(parts)]=body; objects['/'.join(raw_parts)]=raw
                result=inspect_fixture_month(fixture_id='synthetic:full',registration=reg,
                    expected_registration_sha256=expected_registration_sha256,year=y,month=m,
                    receipt_index=index,objects=objects)
                for k,v in result.items():
                    if type(v) is int: sums[k]=sums.get(k,0)+v
            _quiet(fd)
            if (_read(fd,('sealed','registration.json'),MAX_REG)!=reg or _read(fd,('sealed','requests.sqlite'),MAX_DB)!=raw_db or _read(parent,('.store.registration-id',),128).decode('ascii')!=anchor or controls()!=children): raise ValueError('control state changed')
            for n in (1,5):
                if sums[f'scheduled_{n}m']+counts[f'excluded_{n}m']!=counts[f'full_scheduled_{n}m']: raise ValueError('denominator mismatch')
            if sums['scheduled_sessions']+counts['excluded_sessions']!=counts['full_scheduled_sessions']: raise ValueError('session denominator mismatch')
            return dict(counts,**sums,engine_matches=12,reference_children=children,verified_receipts=68,
                indexed_receipts=120,recorded_charged_bytes=sum(charges.values()),evidence_class='SYNTHETIC_ONLY',
                independent_custody_authenticated=False,historical_release_authenticated=False,
                lifetime_accounting_authenticated=False,real_training_authorized=False)
        finally:
            os.close(parent)
