#!/usr/bin/env python3
"""Full-reader namespace rehearsal on generated data only. No production mode."""
from contextlib import redirect_stdout
from hashlib import sha1, sha256
from io import StringIO
from pathlib import Path
import json
import os
import sqlite3
import stat
import sys
import tempfile
from datetime import datetime

BLOBS = {
    'retrospective_inspection.py':'5a3f5c3b66388be0b1ab2163d9be8d7ba1ca849a',
    'retrospective_storage.py':'54436340605c465c3df91350a767e0d100f909f3',
    'retrospective_full_inspection.py':'ceda6d759bf233cb60d0d216689dc47af93b1e6d',
    'retrospective_production_inspection.py':'f71efbc04f3568f741294b3a73381bd582fc51ef',
    'retrospective_journal.py':'6bab9cb4798d90be93600f6af1a71917c38d91f3',
    'retrospective_launcher.py':'158f62c367063f039c6dd7c37c8c40380b9f8264',
    'retrospective_sandbox_probe.py':'0753f53138f3f41fdb34895a70c1264e822683f0',
    'tests/test_retrospective_full_inspection.py':'f41b7646c4279285e8ae1731c933e8ac3b48bba8',
}
EXPECTED = dict(verified_receipts=68,indexed_receipts=120,engine_matches=12,
    reference_children=2,full_scheduled_sessions=36,excluded_sessions=2,
    scheduled_sessions=34,complete_consistent_sessions=34,
    incomplete_or_unexpected_sessions=0,rollup_disagreement_sessions=0,
    closed_days_with_candles=0,full_scheduled_1m=180,full_scheduled_5m=36,
    excluded_1m=10,excluded_5m=2,scheduled_1m=170,scheduled_5m=34,
    observed_1m=170,observed_5m=34,missing_1m=0,missing_5m=0,
    unexpected_1m=0,unexpected_5m=0,compared_5m=34,different_5m=0,
    evidence_class='LOCAL_CHECKS_NOT_INDEPENDENT',
    independent_custody_authenticated=False,historical_release_authenticated=False,
    lifetime_accounting_authenticated=False,real_training_authorized=False)


def _pinned(root):
    result = {}
    for name,want in BLOBS.items():
        raw = (root/name).read_bytes()
        if not 0 < len(raw) <= 128*1024 or sha1(
                b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()!=want:
            raise ValueError('fixture source mismatch')
        result[name]=raw
    return result


def _imports(root):
    # Only pinned, generated-fixture code paths. -I -S -B still required.
    sys.path.insert(0,str(root))
    sys.path.insert(1,str(root/'tests'))


def _snapshot(root):
    result={}
    for p in sorted(root.rglob('*')):
        if p.is_symlink():
            raise ValueError('unexpected fixture symlink')
        if p.is_file():
            result[str(p.relative_to(root))]=sha256(p.read_bytes()).hexdigest()
    return result


def _generated(root):
    # Single-threaded fixture builder: scope the process umask and restore it.
    old=os.umask(0o077)
    try:
        _build_generated(root)
    finally:
        os.umask(old)
    _private_generated(root/'generated')


def _private_generated(root):
    # Fail before launching if a generated fixture would violate custody.
    for p in (root,*root.rglob('*')):
        st=p.lstat()
        if (st.st_uid!=os.geteuid() or st.st_mode&0o077
                or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode))):
            raise ValueError('generated fixture custody mismatch')


def _build_generated(root):
    from test_retrospective_full_inspection import build
    from contextlib import closing
    base=root/'generated'; base.mkdir(mode=0o700)
    store,expected,pins=build(base)
    app=base/'app'; app.mkdir(); data=app/'data'; data.mkdir()
    original=data/'warehouse-v1'; store.rename(original)
    (original/'synthetic-fixture-marker').unlink()
    (base/'.store.registration-id').rename(data/'.warehouse-v1.registration-id')
    for f in (base/'engine').iterdir():
        f.rename(app/f.name)
    stamp=datetime.fromisoformat('2026-12-03T00:00:00+00:00').timestamp()
    with closing(sqlite3.connect(original/'sealed/requests.sqlite')) as db, db:
        db.execute('CREATE INDEX attempts_by_job ON attempts(job,id)')
        db.execute('UPDATE attempts SET sent=?,finished=?',(stamp-1,stamp+1))
        charged=db.execute('SELECT sum(bytes) FROM attempts').fetchone()[0]
    (root/'generated-config.json').write_text(json.dumps(
        dict(expected=expected,pins=pins,charged=charged)),encoding='ascii')


def _exact_report(report):
    if type(report) is not dict or set(report)!=set(EXPECTED):
        raise ValueError('fixture report schema mismatch')
    if any(type(report[k]) is not type(v) or report[k]!=v for k,v in EXPECTED.items()):
        raise ValueError('fixture report count mismatch')


def _child(uid, hidden, namespaces):
    root=Path('/fixture')
    _pinned(root)
    _imports(root)
    import retrospective_sandbox_probe as probe
    buf=StringIO()
    with redirect_stdout(buf):
        code=probe._child(uid,hidden,namespaces)
    if code!=0:
        raise ValueError('namespace checks failed')
    checks=probe._validate(buf.getvalue().encode('ascii'))
    from retrospective_production_inspection import _bound
    from retrospective_launcher import _unique
    cfg=json.loads((root/'generated-config.json').read_text('ascii'),object_pairs_hook=_unique)
    if set(cfg)!={'expected','pins','charged'}:
        raise ValueError('fixture config mismatch')
    report=_bound(root/'generated/app',root/'generated/references',**cfg)
    _exact_report(report)
    print(json.dumps(dict(checks=checks,report=report),sort_keys=True))


def run():
    if os.getuid()!=os.geteuid() or os.geteuid()==0:
        raise ValueError('normal user required')
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise ValueError('isolated interpreter required')
    source=Path(__file__).resolve().parent
    code=_pinned(source)
    # Import only from the disposable copy of the already verified bytes.
    # Never import the mutable original checkout after verifying its files.
    with tempfile.TemporaryDirectory(prefix='nifty-reader-rehearsal-') as t:
        parent=Path(t)
        fixture=parent/'fixture'; fixture.mkdir(mode=0o700)
        for name,raw in code.items():
            p=fixture/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw)
        _pinned(fixture)
        _imports(fixture)
        return _run_staged(parent,fixture)


def _run_staged(parent,fixture):
    import retrospective_sandbox_probe as probe
    from retrospective_launcher import _bounded_fixture_command, _unique
    for p in (probe.BWRAP,probe.PYTHON):
        s=os.stat(p)
        if s.st_uid!=0 or not stat.S_ISREG(s.st_mode) or s.st_mode&0o6022:
            raise ValueError('untrusted runtime')
    links=[]
    for name in ('/lib','/lib64'):
        if os.path.islink(name):
            target=os.path.realpath(name)
            if target not in ('/usr/lib','/usr/lib64'):
                raise ValueError('unsupported runtime layout')
            links.append((name,target[1:]))
        elif os.path.isdir(name):
            links.append((name,None))
    hidden=parent/'not-mounted'; hidden.write_bytes(probe.MARKER)
    (fixture/'marker').write_bytes(probe.MARKER)
    (fixture/'retrospective_fixture_launch.py').write_bytes(Path(__file__).read_bytes())
    _generated(fixture)
    before=_snapshot(fixture)
    ns=tuple(os.readlink('/proc/self/ns/'+n) for n in probe.NAMESPACES)
    sources={str(fixture),str(fixture.resolve()),probe.PYTHON,
             os.path.realpath(probe.PYTHON),'/usr/lib'}
    for name,target in links:
        sources.update((name,os.path.realpath(name)))
        if target: sources.add('/'+target)
    probe._host_mount_guard(probe._mountinfo(),sources)
    cmd=probe._argv(fixture,hidden,ns,os.getuid(),links)
    cmd[cmd.index('/fixture/probe.py')]='/fixture/retrospective_fixture_launch.py'
    raw=_bounded_fixture_command(cmd,seconds=30)
    result=json.loads(raw.decode('ascii'),object_pairs_hook=_unique)
    if type(result) is not dict or set(result)!={'checks','report'}:
        raise ValueError('unexpected child result')
    probe._validate(json.dumps(result['checks']).encode('ascii'))
    _exact_report(result['report'])
    if _snapshot(fixture)!=before or hidden.read_bytes()!=probe.MARKER:
        raise ValueError('fixture changed')
    return dict(status='PASS',evidence='FULL_GENERATED_READER_ONLY',
                namespace_checks=len(result['checks']),fixture_sessions=34,
                fixture_files_unchanged=True,real_inspection_authorized=False,
                real_training_authorized=False)


if __name__=='__main__':
    try:
        if len(sys.argv)==10 and sys.argv[1]=='--fixture-child':
            _child(int(sys.argv[2]),sys.argv[3],sys.argv[4:])
        elif len(sys.argv)==1:
            print(json.dumps(run(),indent=2,sort_keys=True))
        else:
            raise ValueError('unsupported arguments')
    except (OSError,ValueError,RuntimeError,sqlite3.Error,KeyError):
        # This CLI has no private inputs; expose diagnostics for generated
        # fixtures only. Production wrappers must not emit raw tracebacks.
        import traceback
        traceback.print_exc()
        print(json.dumps(dict(status='BLOCKED',reason='FIXTURE_REHEARSAL_FAILED')))
        sys.exit(2)
