"""Disabled deployment candidate: trusted public code bundle verification only.

No warehouse access, installation, import of reader modules or activation.
A root-owned deployment and independent release decision are still required.
"""
from hashlib import sha256
import json
import importlib
import os
from pathlib import Path
import re
import stat
import sys

# Bootstrap lives outside the hashed bundle; avoid a circular self-pin.
BOOTSTRAP = Path('/opt/nifty-ai-pro/retrospective-bootstrap.py')
RELEASE_ROOT = Path('/opt/nifty-ai-pro/retrospective-release')
RELEASE_MANIFEST_SHA256 = None
EVALUATOR_UID = 997
FILES = frozenset({
    'retrospective_inspection.py',
    'retrospective_storage.py', 'retrospective_full_inspection.py',
    'retrospective_production_inspection.py', 'retrospective_journal.py',
    'retrospective_launcher.py', 'retrospective_projection.py',
    'retrospective_projection_plan.py', 'retrospective_sandbox_probe.py',
    'retrospective_mount_core.py',
})
MANIFEST = 'release-manifest.json'
CAP = 128 * 1024


def _hex(v):
    return type(v) is str and re.fullmatch('[0-9a-f]{64}', v) is not None


def _identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,
            s.st_mtime_ns,s.st_ctime_ns)


def _trusted_dir(s):
    return stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022


def _unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('duplicate manifest key')
        out[k]=v
    return out


def _read(fd,name):
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=fd)
    try:
        s=os.fstat(f)
        if (not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or s.st_nlink!=1
                or s.st_mode&0o7022 or not 0<s.st_size<=CAP):
            raise ValueError('untrusted release file')
        raw=bytearray()
        while len(raw)<=CAP:
            chunk=os.read(f,min(65536,CAP+1-len(raw)))
            if not chunk: break
            raw.extend(chunk)
        if (len(raw)!=s.st_size or _identity(os.fstat(f))!=_identity(s)
                or _identity(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_identity(s)):
            raise ValueError('release file changed')
        return bytes(raw)
    finally: os.close(f)


def _check_entries(fd, expected):
    """Reject unexpected entries without materializing an unbounded listing."""
    seen=set()
    with os.scandir(fd) as entries:
        for entry in entries:
            name=entry.name
            if name not in expected or name in seen or len(seen)>=len(expected):
                raise ValueError('release entries mismatch')
            seen.add(name)
    if seen!=expected:
        raise ValueError('release entries mismatch')


def _verify(root, manifest_sha256):
    """Private generated-test API; returns verified code bytes, never executes them."""
    if not _hex(manifest_sha256): raise ValueError('release manifest pin required')
    root=Path(root)
    if not root.is_absolute() or root==Path('/') or root.resolve(strict=True)!=root:
        raise ValueError('absolute stable release path required')
    fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:
        if not _trusted_dir(os.fstat(fd)): raise ValueError('untrusted release ancestry')
        for name in root.parts[1:]:
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
            os.close(fd); fd=child
            if not _trusted_dir(os.fstat(fd)): raise ValueError('untrusted release ancestry')
        expected=FILES|{MANIFEST}
        _check_entries(fd,expected)
        raw=_read(fd,MANIFEST)
        if sha256(raw).hexdigest()!=manifest_sha256: raise ValueError('release manifest mismatch')
        doc=json.loads(raw.decode('ascii'),object_pairs_hook=_unique)
        if (type(doc) is not dict or set(doc)!={'schema','files'} or doc['schema']!='nifty-release-v1'
                or type(doc['files']) is not dict or set(doc['files'])!=FILES
                or not all(_hex(v) for v in doc['files'].values())):
            raise ValueError('release manifest schema mismatch')
        verified={}
        for name,want in sorted(doc['files'].items()):
            data=_read(fd,name)
            if sha256(data).hexdigest()!=want: raise ValueError('release digest mismatch')
            verified[name]=data
        _check_entries(fd,expected)
        if _read(fd,MANIFEST)!=raw:
            raise ValueError('release changed')
        return verified
    finally: os.close(fd)


def verify_installed():
    # A valid manifest identifies bytes, not rights, review authority or activation.
    # No caller-controlled path, pin, environment flag or UID override.
    if RELEASE_MANIFEST_SHA256 is None:
        raise PermissionError('release not approved')
    if os.getuid()!=EVALUATOR_UID or os.geteuid()!=EVALUATOR_UID:
        raise PermissionError('fixed evaluator identity required')
    return _verify(RELEASE_ROOT,RELEASE_MANIFEST_SHA256)

 
def manifest_for_code(code):
    """Prepare a deterministic public manifest; does not confer release trust."""
    if type(code) is not dict or set(code)!=FILES or any(
            type(v) is not bytes or not 0<len(v)<=CAP for v in code.values()):
        raise ValueError('exact code inventory required')
    return json.dumps({'schema':'nifty-release-v1',
        'files':{name:sha256(data).hexdigest() for name,data in code.items()}},
        sort_keys=True,separators=(',',':')).encode('ascii')


def _fixed_candidate():
    """Private dispatch candidate, not an authorization interface.

    Called only after separately implemented local acceptance and rights
    checks. Public launch_original remains disabled. No caller-supplied
    code, path, manifest pin or report. Trusted root administrator, stable
    root-owned release directory and isolated interpreter assumed.
    """
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise PermissionError('isolated interpreter required')
    code=verify_installed()  # root-owned manifest and all executable bytes
    if type(code) is not dict or set(code)!=FILES:
        raise ValueError('verified release inventory mismatch')
    names={Path(name).stem for name in FILES}
    if names.intersection(sys.modules):
        raise PermissionError('release modules already imported')
    # The installed release is root-owned and verified before imports.
    # No importing executable code from a mutable research checkout.
    original_path=list(sys.path)
    sys.path.insert(0,str(RELEASE_ROOT))
    try:
        core=importlib.import_module('retrospective_mount_core')
        if core.CODE!=FILES:
            raise ValueError('verified core inventory mismatch')
        for name in names.intersection(sys.modules):
            mod=sys.modules[name]
            if getattr(mod,'__file__',None)!=str(RELEASE_ROOT/(name+'.py')):
                raise PermissionError('unexpected release module origin')
        from retrospective_production_inspection import APP,FINGERPRINT,PINS,CHARGED_BYTES
        return core._run_projection(APP,Path('/var/lib/nifty-evaluator/retrospective-references'),
            expected=FINGERPRINT,pins=PINS,charged=CHARGED_BYTES,
            reference_children=15,code=code)
    finally:
        sys.path[:]=original_path


def launch_original():
    # A later separately reviewed change must implement the full launcher.
    raise PermissionError('production activation disabled')
