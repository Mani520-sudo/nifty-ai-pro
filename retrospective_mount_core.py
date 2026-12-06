"""Shared selective mount/reader core; private candidate, no activated entry.

Trust boundary: root-owned reviewed runtime and code, dedicated cooperating
evaluator, stable source ancestors, held source descriptors and shared lock.
Pathname mounts are checked against those descriptors in the child before
payload access. This is not a hostile same-UID or privileged-race guarantee.
"""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import json
import os
import stat
import sys
import tempfile

if __name__=='__main__':
    if (Path(__file__)!=Path('/fixture/retrospective_mount_core.py')
            or not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
            or len(sys.argv)!=11 or sys.argv[1]!='--fixture-child'):
        sys.exit(2)
    sys.path.insert(0,'/fixture')

from retrospective_projection import MAX_FILES, _identity, _parts
from retrospective_projection_plan import _plan
from retrospective_launcher import _bounded_fixture_command, _unique, validate_report
import retrospective_sandbox_probe as probe

CODE = frozenset({
    'retrospective_inspection.py','retrospective_storage.py',
    'retrospective_full_inspection.py','retrospective_production_inspection.py',
    'retrospective_journal.py','retrospective_launcher.py',
    'retrospective_projection.py','retrospective_projection_plan.py',
    'retrospective_sandbox_probe.py','retrospective_mount_core.py',
})
DEST='/fixture/projected'
MAX_MANIFEST=512*1024
MAX_CODE=128*1024


def _encoded(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def _read_cap(path,cap):
    with path.open('rb') as f:
        raw=f.read(cap+1)
    if not 0<len(raw)<=cap: raise ValueError('bounded file required')
    return raw


def _path(parts):
    parts=_parts(parts)
    if len(parts)<2 or parts[0] not in ('app','references'):
        raise ValueError('invalid projection destination')
    return '/'.join(parts)


def _stage(app,refs,scaffold,selection):
    """Mount only selected regular files; scaffold contains empty placeholders."""
    roots={'app':Path(app),'references':Path(refs)}
    scaffold.mkdir(mode=0o700)
    manifest={}; binds=[]
    for parts in selection.destinations():
        name=_path(parts)
        identity=_identity(os.fstat(selection.descriptor(parts)))
        source=roots[parts[0]].joinpath(*parts[1:])
        if (source.resolve(strict=True)!=source or
                _identity(source.lstat())!=identity or not stat.S_ISREG(identity[2])):
            raise ValueError('source identity mismatch')
        target=scaffold.joinpath(*parts)
        target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with target.open('xb'): pass
        if name in manifest: raise ValueError('duplicate projection destination')
        manifest[name]=list(identity)
        binds.extend(('--ro-bind',str(source),DEST+'/'+name))
    _manifest(_encoded(manifest))
    return manifest,binds


def _manifest(raw):
    if type(raw) is not bytes or not 0<len(raw)<=MAX_MANIFEST:
        raise ValueError('projection manifest budget')
    doc=json.loads(raw,object_pairs_hook=_unique)
    if type(doc) is not dict or not 1<=len(doc)<=MAX_FILES:
        raise ValueError('projection count')
    for name,identity in doc.items():
        if (_path(tuple(name.split('/')))!=name or type(identity) is not list
                or len(identity)!=8 or any(type(x) is not int for x in identity)
                or not stat.S_ISREG(identity[2])):
            raise ValueError('projection manifest entry')
    return doc


def _verify_tree(root,manifest):
    dirs={''}; seen_files=set(); seen_dirs=set()
    for name,identity in manifest.items():
        parts=tuple(name.split('/'))
        _path(parts)
        dirs.update('/'.join(parts[:i]) for i in range(1,len(parts)))
        p=root.joinpath(*parts)
        if (p.resolve(strict=True)!=p or _identity(p.lstat())!=tuple(identity)
                or not os.statvfs(p).f_flag&os.ST_RDONLY):
            raise ValueError('mounted identity mismatch')
    # Bounded by known paths, reject the first unexpected object, no rglob list.
    def walk(path,rel):
        s=path.lstat()
        if (rel not in dirs or rel in seen_dirs or not stat.S_ISDIR(s.st_mode)
                or s.st_uid!=os.geteuid() or stat.S_IMODE(s.st_mode)!=0o700):
            raise ValueError('projected directory mismatch')
        seen_dirs.add(rel)
        with os.scandir(path) as entries:
            for entry in entries:
                name=rel+'/'+entry.name if rel else entry.name
                if name in dirs:
                    walk(Path(entry.path),name)
                elif name in manifest and name not in seen_files:
                    if not entry.is_file(follow_symlinks=False):
                        raise ValueError('projected file mismatch')
                    seen_files.add(name)
                else: raise ValueError('extra projected entry')
    walk(root,'')
    if seen_files!=set(manifest) or seen_dirs!=dirs:
        raise ValueError('incomplete projection')


def _code_pins(code):
    if type(code) is not dict or set(code)!=CODE or any(
            type(v) is not bytes or not 0<len(v)<=MAX_CODE for v in code.values()):
        raise ValueError('exact verified code bytes required')
    return {k:sha256(v).hexdigest() for k,v in code.items()}


def _check_code(root,pins):
    if type(pins) is not dict or set(pins)!=CODE:
        raise ValueError('code inventory mismatch')
    for name,want in pins.items():
        if sha256(_read_cap(root/name,MAX_CODE)).hexdigest()!=want:
            raise ValueError('staged code mismatch')


def _links():
    links=[]
    for path in (probe.BWRAP,probe.PYTHON):
        s=os.stat(path)
        if s.st_uid!=0 or not stat.S_ISREG(s.st_mode) or s.st_mode&0o6022:
            raise ValueError('untrusted runtime binary')
    for name in ('/lib','/lib64'):
        if os.path.islink(name):
            target=os.path.realpath(name)
            if target not in ('/usr/lib','/usr/lib64'):
                raise ValueError('runtime layout mismatch')
            links.append((name,target[1:]))
        elif os.path.isdir(name): links.append((name,None))
    return links


def _child(uid,hidden,namespaces,config_pin):
    """Called inside the fixed namespace; no raw output or traceback."""
    root=Path('/fixture')
    raw=_read_cap(root/'launch-config.json',MAX_MANIFEST)
    if sha256(raw).hexdigest()!=config_pin: raise ValueError('config mismatch')
    cfg=json.loads(raw,object_pairs_hook=_unique)
    if type(cfg) is not dict or set(cfg)!={'pins','expected','charged','code','projection_sha256','reference_children'}:
        raise ValueError('config schema')
    _check_code(root,cfg['code'])
    raw=_read_cap(root/'projection.json',MAX_MANIFEST)
    if sha256(raw).hexdigest()!=cfg['projection_sha256']:
        raise ValueError('projection pin mismatch')
    manifest=_manifest(raw)
    buf=StringIO()
    with redirect_stdout(buf):
        status=probe._child(uid,hidden,namespaces,
            extra_mounts={DEST+'/'+name for name in manifest},full_size=True)
    if status!=0: raise ValueError('namespace checks failed')
    probe._validate(buf.getvalue().encode('ascii'))
    projected=Path(DEST)
    _verify_tree(projected,manifest)
    from retrospective_production_inspection import _bound
    report=_bound(projected/'app',projected/'references',
        expected=cfg['expected'],pins=cfg['pins'],charged=cfg['charged'])
    if report['reference_children']!=cfg['reference_children']:
        raise ValueError('reference count mismatch')
    validate_report(_encoded(report))
    _verify_tree(projected,manifest)
    print(_encoded(report).decode('ascii'))


def _run_projection(app,refs,*,expected,pins,charged,reference_children,code):
    """Private shared core. No authority claim. Caller must establish gate first.

    Only code and metadata are staged. Never stage copies of raw data.
    Return counts only after source lock and descriptor checks have succeeded.
    """
    if os.getuid()!=os.geteuid() or os.geteuid()==0:
        raise PermissionError('non-root reader required')
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise PermissionError('isolated interpreter required')
    if type(reference_children) is not int or not 1<=reference_children<=512:
        raise ValueError('reference count')
    code_pins=_code_pins(code)
    links=_links()
    old=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='nifty-count-reader-',dir='/tmp') as tmp:
            parent=Path(tmp); stage=parent/'code'; stage.mkdir(mode=0o700)
            for name,data in code.items(): (stage/name).write_bytes(data)
            (stage/'marker').write_bytes(probe.MARKER)
            hidden=parent/'not-mounted'; hidden.write_bytes(probe.MARKER)
            ns=tuple(os.readlink('/proc/self/ns/'+n) for n in probe.NAMESPACES)
            with _plan(app,refs,expected=expected,pins=pins,charged=charged) as selection:
                manifest,binds=_stage(app,refs,stage/'projected',selection)
                projection=_encoded(manifest)
                (stage/'projection.json').write_bytes(projection)
                cfg=_encoded(dict(expected=expected,pins=pins,charged=charged,
                    code=code_pins,projection_sha256=sha256(projection).hexdigest(),
                    reference_children=reference_children))
                (stage/'launch-config.json').write_bytes(cfg)
                sources={str(stage),probe.PYTHON,os.path.realpath(probe.PYTHON),'/usr/lib'}
                sources.update(binds[i+1] for i in range(0,len(binds),3))
                for name,target in links:
                    sources.update((name,os.path.realpath(name)))
                    if target: sources.add('/'+target)
                probe._host_mount_guard(probe._mountinfo(),sources)
                cmd=probe._argv(stage,hidden,ns,os.getuid(),links)
                pos=cmd.index('--proc'); cmd[pos:pos]=binds
                cmd[cmd.index('/fixture/probe.py')]='/fixture/retrospective_mount_core.py'
                cmd.append(sha256(cfg).hexdigest())
                report=validate_report(_bounded_fixture_command(cmd,seconds=120))
                if report['reference_children']!=reference_children:
                    raise ValueError('reference count mismatch')
                _check_code(stage,code_pins)
                if (_read_cap(stage/'launch-config.json',MAX_MANIFEST)!=cfg or
                        _read_cap(stage/'projection.json',MAX_MANIFEST)!=projection):
                    raise ValueError('staged controls changed')
            return report
    finally: os.umask(old)


def _fixed_candidate(code):
    """Private fixed-root production wiring; gated outside this module.

    No invocation of this function against real files is authorized. The
    reviewed bootstrap must enforce local acceptance and owner rights first.
    """
    from retrospective_production_inspection import APP,FINGERPRINT,PINS,CHARGED_BYTES
    if os.getuid()!=997 or os.geteuid()!=997:
        raise PermissionError('fixed evaluator required')
    return _run_projection(APP,Path('/var/lib/nifty-evaluator/retrospective-references'),
        expected=FINGERPRINT,pins=PINS,charged=CHARGED_BYTES,
        reference_children=15,code=code)


if __name__=='__main__':
    try:
        _child(int(sys.argv[2]),sys.argv[3],sys.argv[4:10],sys.argv[10])
    except Exception:
        sys.exit(2)
