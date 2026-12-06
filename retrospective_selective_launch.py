#!/usr/bin/env python3
"""Generated-only selective individual-file mount rehearsal. No real-store mode."""
from contextlib import redirect_stdout
from hashlib import sha1
from io import StringIO
from pathlib import Path
import json
import os
import resource
import time
import stat
import sys
import tempfile

BLOBS = {
    'retrospective_inspection.py':'5a3f5c3b66388be0b1ab2163d9be8d7ba1ca849a',
    'retrospective_storage.py':'54436340605c465c3df91350a767e0d100f909f3',
    'retrospective_full_inspection.py':'ceda6d759bf233cb60d0d216689dc47af93b1e6d',
    'retrospective_production_inspection.py':'f71efbc04f3568f741294b3a73381bd582fc51ef',
    'retrospective_journal.py':'6bab9cb4798d90be93600f6af1a71917c38d91f3',
    'retrospective_launcher.py':'158f62c367063f039c6dd7c37c8c40380b9f8264',
    'retrospective_sandbox_probe.py':'bebef8496c608222a89fe5af5892c9f8ad44cd3c',
    'retrospective_fixture_launch.py':'dddcc48e04b68062848d7b4c59143be9381a0781',
    'retrospective_fullsize_fixture.py':'bfef8a5b4e30dd562f3e33d29947b5d9c752556c',
    'retrospective_projection.py':'ffb5a6e42e0a2c6c1b83ef9dad491ce59bc65a80',
    'retrospective_projection_plan.py':'25e224b901568e045e90ca649824c4cfa6171a6f',
    'tests/test_retrospective_full_inspection.py':'f41b7646c4279285e8ae1731c933e8ac3b48bba8',
}
COUNT = 160
MAX_MANIFEST = 128*1024
DEST = '/fixture/projected'
SENTINELS = (
    'app/data/warehouse-v1/sealed/raw/validation/sentinel',
    'app/data/warehouse-v1/sealed/raw/sealed/sentinel',
    'app/data/warehouse-v1/sealed/raw/development/nse/sentinel',
    'app/data/warehouse-v1/sealed/receipts/development/upstox_2022-01-excluded.json',
    'app/data/warehouse-v1/sealed/receipts/development/upstox_2024-04-excluded.json',
)


def _pinned(root):
    out={}
    for name,want in BLOBS.items():
        raw=(root/name).read_bytes()
        if not 0<len(raw)<=128*1024 or sha1(
            b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()!=want:
            raise ValueError('selective source pin mismatch')
        out[name]=raw
    return out


def _imports(root):
    sys.path.insert(0,str(root))
    sys.path.insert(1,str(root/'tests'))


def _identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,
            s.st_mtime_ns,s.st_ctime_ns)


def _path(parts):
    if (type(parts) is not tuple or not parts or len(parts)>32 or any(
            type(p) is not str or not p or p in ('.','..') or '/' in p or '\x00' in p
            or len(os.fsencode(p))>255 for p in parts)
            or parts[0] not in ('app','references')):
        raise ValueError('invalid selected path')
    return '/'.join(parts)


def _stage_projection(source, scaffold, selection):
    """Create empty placeholders only; never copy even generated raw contents."""
    manifest={}; binds=[]
    scaffold.mkdir(mode=0o700)
    for parts in selection.destinations():
        name=_path(parts)
        ident=_identity(os.fstat(selection.descriptor(parts)))
        original=source.joinpath(*parts)
        if (original.resolve(strict=True)!=original or
                _identity(original.lstat())!=ident or not stat.S_ISREG(ident[2])):
            raise ValueError('projection source identity mismatch')
        target=scaffold.joinpath(*parts)
        target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        # Caller scopes umask 077 for the entire rehearsal.
        with target.open('xb'): pass
        if name in manifest:
            raise ValueError('duplicate destination')
        manifest[name]=list(ident)
        binds.extend(('--ro-bind',str(original),DEST+'/'+name))
    if len(manifest)!=COUNT:
        raise ValueError('unexpected generated selection count')
    return manifest,binds


def _load_manifest(raw):
    from retrospective_launcher import _unique
    if type(raw) is not bytes or not 0<len(raw)<=MAX_MANIFEST:
        raise ValueError('manifest size')
    doc=json.loads(raw,object_pairs_hook=_unique)
    if type(doc) is not dict or len(doc)!=COUNT:
        raise ValueError('manifest count')
    for name,ident in doc.items():
        if _path(tuple(name.split('/')))!=name or type(ident) is not list or len(ident)!=8 or any(
                type(x) is not int or x<0 for x in ident):
            raise ValueError('invalid manifest entry')
    return doc


def _verify_projection(root, manifest):
    """Check all identities and exact visible tree before reading payloads."""
    expected_dirs={''}
    for name,ident in manifest.items():
        parts=tuple(name.split('/'))
        _path(parts)
        expected_dirs.update('/'.join(parts[:i]) for i in range(1,len(parts)))
        p=root.joinpath(*parts)
        if (p.resolve(strict=True)!=p or _identity(p.lstat())!=tuple(ident)
                or not stat.S_ISREG(p.lstat().st_mode)
                or not os.statvfs(p).f_flag&os.ST_RDONLY):
            raise ValueError('mounted file identity or readonly mismatch')
    files=set(); dirs=set()
    for p in (root,*root.rglob('*')):
        st=p.lstat()
        rel='' if p==root else p.relative_to(root).as_posix()
        if stat.S_ISDIR(st.st_mode):
            if st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o700:
                raise ValueError('projected directory custody mismatch')
            dirs.add(rel)
        elif stat.S_ISREG(st.st_mode): files.add(rel)
        else: raise ValueError('unexpected projected object')
    if files!=set(manifest) or dirs!=expected_dirs:
        raise ValueError('projected tree mismatch')
    if any(os.path.lexists(root/name) for name in SENTINELS):
        raise ValueError('excluded path visible')


def _child(uid, hidden, ns, *, full_size=False):
    root=Path('/fixture')
    _pinned(root); _imports(root)
    import retrospective_sandbox_probe as probe
    from retrospective_fixture_launch import _exact_report
    if full_size:
        from retrospective_fullsize_fixture import exact_report as _exact_report
    from retrospective_production_inspection import _bound
    from retrospective_launcher import _unique
    with (root/'projection.json').open('rb') as f:
        manifest=_load_manifest(f.read(MAX_MANIFEST+1))
    extra={DEST+'/'+name for name in manifest}
    buf=StringIO()
    with redirect_stdout(buf):
        code=probe._child(uid,hidden,ns,extra_mounts=extra,full_size=full_size)
    if code!=0:
        raise ValueError('namespace or mount checks failed')
    checks=probe._validate(buf.getvalue().encode('ascii'))
    projected=Path(DEST)
    _verify_projection(projected,manifest)
    if os.path.lexists(root/'generated'):
        raise ValueError('original generated tree exposed')
    cfg=json.loads((root/'generated-config.json').read_text('ascii'),object_pairs_hook=_unique)
    if set(cfg)!={'expected','pins','charged'}:
        raise ValueError('fixture config mismatch')
    started=time.monotonic()
    report=_bound(projected/'app',projected/'references',**cfg)
    _exact_report(report)
    _verify_projection(projected,manifest)
    result=dict(checks=checks,report=report,projected_files=len(manifest))
    if full_size:
        usage=resource.getrusage(resource.RUSAGE_SELF)
        worker=resource.getrusage(resource.RUSAGE_CHILDREN)
        result['metrics']=dict(reader_wall_ms=round((time.monotonic()-started)*1000),
            reader_cpu_ms=round((usage.ru_utime+usage.ru_stime)*1000),
            reader_peak_rss_kib=usage.ru_maxrss,
            journal_children_cpu_ms=round((worker.ru_utime+worker.ru_stime)*1000),
            journal_children_peak_rss_kib=worker.ru_maxrss)
    print(json.dumps(result,sort_keys=True))


def _run_staged(parent,code,*,full_size=False):
    import retrospective_sandbox_probe as probe
    from retrospective_fixture_launch import _generated,_snapshot,_exact_report
    from retrospective_projection_plan import _fixture_plan
    from retrospective_launcher import _bounded_fixture_command,_unique
    for path in (probe.BWRAP,probe.PYTHON):
        st=os.stat(path)
        if st.st_uid!=0 or not stat.S_ISREG(st.st_mode) or st.st_mode&0o6022:
            raise ValueError('untrusted runtime')
    links=[]
    for name in ('/lib','/lib64'):
        if os.path.islink(name):
            target=os.path.realpath(name)
            if target not in ('/usr/lib','/usr/lib64'):
                raise ValueError('unsupported runtime layout')
            links.append((name,target[1:]))
        elif os.path.isdir(name): links.append((name,None))
    if full_size:
        from retrospective_fullsize_fixture import generate_full_size, exact_report as _exact_report
        eligible_bytes=generate_full_size(parent)
    else:
        _generated(parent)
    source=parent/'generated'
    # Deliberately plant excluded synthetic files in the unmounted source.
    for name in SENTINELS:
        p=source/name; p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        p.write_bytes(b'generated excluded sentinel\n')
    cfg_raw=(parent/'generated-config.json').read_bytes()
    cfg=json.loads(cfg_raw,object_pairs_hook=_unique)
    (code/'generated-config.json').write_bytes(cfg_raw)
    (code/'marker').write_bytes(probe.MARKER)
    hidden=parent/'not-mounted'; hidden.write_bytes(probe.MARKER)
    before=_snapshot(source)
    ns=tuple(os.readlink('/proc/self/ns/'+n) for n in probe.NAMESPACES)
    with _fixture_plan(source,**cfg) as selection:
        manifest,binds=_stage_projection(source,code/'projected',selection)
        raw=json.dumps(manifest,sort_keys=True).encode('ascii')
        _load_manifest(raw)
        (code/'projection.json').write_bytes(raw)
        sources={str(code),probe.PYTHON,os.path.realpath(probe.PYTHON),'/usr/lib'}
        sources.update(binds[i+1] for i in range(0,len(binds),3))
        for name,target in links:
            sources.update((name,os.path.realpath(name)))
            if target: sources.add('/'+target)
        probe._host_mount_guard(probe._mountinfo(),sources)
        cmd=probe._argv(code,hidden,ns,os.getuid(),links)
        pos=cmd.index('--proc')
        cmd[pos:pos]=binds
        cmd[cmd.index('/fixture/probe.py')]='/fixture/retrospective_selective_launch.py'
        # Fixed trusted generated-only command. No inherited source FDs.
        if full_size: cmd.append('--full-size')
        started=time.monotonic()
        result=json.loads(_bounded_fixture_command(cmd,seconds=120 if full_size else 60),object_pairs_hook=_unique)
        wall_ms=round((time.monotonic()-started)*1000)
        fields={'checks','report','projected_files'} | ({'metrics'} if full_size else set())
        if type(result) is not dict or set(result)!=fields or (
                type(result['projected_files']) is not int or result['projected_files']!=COUNT):
            raise ValueError('selective result mismatch')
        probe._validate(json.dumps(result['checks']).encode('ascii'))
        _exact_report(result['report'])
        if full_size:
            metrics=result['metrics']
            bounds=dict(reader_wall_ms=120000,reader_cpu_ms=60000,
                reader_peak_rss_kib=524288,journal_children_cpu_ms=4000,
                journal_children_peak_rss_kib=262144)
            if type(metrics) is not dict or set(metrics)!=set(bounds) or any(
                    type(metrics[k]) is not int or not 0<=metrics[k]<=v for k,v in bounds.items()):
                raise ValueError('generated resource report mismatch')
    if _snapshot(source)!=before or hidden.read_bytes()!=probe.MARKER:
        raise ValueError('generated originals changed')
    output=dict(status='PASS',evidence='SELECTIVE_GENERATED_READER_ONLY',
                namespace_checks=len(result['checks']),projected_files=COUNT,
                fixture_sessions=703 if full_size else 34,excluded_sentinels=len(SENTINELS),
                source_files_unchanged=True,real_inspection_authorized=False,
                real_training_authorized=False)
    if full_size:
        output.update(profile='FULL_SIZE_GENERATED',eligible_raw_bytes=eligible_bytes,
            generated_1m=262140,generated_5m=52428,
            sandbox_wall_ms=wall_ms,resource_metrics=metrics)
    return output


def run(*,full_size=False):
    if type(full_size) is not bool: raise ValueError('invalid fixture profile')
    if os.getuid()!=os.geteuid() or os.geteuid()==0:
        raise ValueError('normal user required')
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise ValueError('isolated interpreter required')
    source=Path(__file__).resolve().parent
    verified=_pinned(source)
    own=Path(__file__).read_bytes()
    old=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='nifty-selective-fixture-') as t:
            parent=Path(t); code=parent/'code'; code.mkdir(mode=0o700)
            for name,raw in verified.items():
                p=code/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw)
            (code/'retrospective_selective_launch.py').write_bytes(own)
            _pinned(code); _imports(code)
            return _run_staged(parent,code,full_size=full_size)
    finally: os.umask(old)


if __name__=='__main__':
    try:
        if sys.argv[1:2]==['--fixture-child'] and (
                len(sys.argv)==10 or (len(sys.argv)==11 and sys.argv[-1]=='--full-size')):
            _child(int(sys.argv[2]),sys.argv[3],sys.argv[4:10],full_size=len(sys.argv)==11)
        elif sys.argv[1:] in ([],['--full-size']):
            print(json.dumps(run(full_size=len(sys.argv)==2),indent=2,sort_keys=True))
        else: raise ValueError('unsupported arguments')
    except Exception:
        # Generated-only diagnostic. Never use this CLI on originals.
        import traceback
        traceback.print_exc()
        print(json.dumps(dict(status='BLOCKED',reason='SELECTIVE_FIXTURE_FAILED')))
        sys.exit(2)
