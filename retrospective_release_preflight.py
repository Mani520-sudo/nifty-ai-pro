"""Disabled deployment candidate: trusted public code bundle verification only.

No enabled original-data entry: both approval pins remain unset.
A root-owned deployment and independently reviewed activation are required.
"""
from hashlib import sha256
from datetime import datetime, timedelta, timezone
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
ACTIVATION_SHA256 = None
APPROVAL_ROOT = Path('/opt/nifty-ai-pro/retrospective-approval')
ATTESTATION_ROOT = Path('/opt/nifty-ai-pro/retrospective-authorization')
EVALUATOR_UID = 997
EVALUATOR_GID = 986
PLAN_SHA256 = '3342b5d4fed3e08187ec867e5587ca6a3d80f53b278554a8c451ae7bebe5b8da'
GOVERNANCE_BLOB = '7d4c629e8bd528fe48b9ce10d772c842e697dfb3'
# Reported Mint binary identities; not an independent dependency-closure review.
RUNTIME = {
    '/usr/bin/python3':'6aadb2fdb67d93edade833a074619e6be6b060d25ef47b0cebb6f0aa952bd410',
    '/usr/bin/bwrap':'e318903862396f96de3df57264e0158682b952fd3fb53ac23d876413e7b30f71',
}
RUNTIME_POLICY = 'ROOT_ADMIN_REVIEWED_DISTRO_DEPENDENCIES_NO_UNREVIEWED_UPDATES'
RIGHTS = frozenset({'own_account','applicable_terms_checked','private_use_permitted',
    'no_unresolved_material_restriction','inspection_only','authorize_local_inspection'})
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
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_nlink,s.st_size,
            s.st_mtime_ns,s.st_ctime_ns)


def _trusted_dir(s):
    return stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022


def _unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('duplicate manifest key')
        out[k]=v
    return out


def _read(fd,name,*,owner=0,group=None,mode=None):
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=fd)
    try:
        s=os.fstat(f)
        if (not stat.S_ISREG(s.st_mode) or s.st_uid!=owner or s.st_nlink!=1
                or s.st_mode&0o7022 or (group is not None and s.st_gid!=group)
                or (mode is not None and stat.S_IMODE(s.st_mode)!=mode)
                or not 0<s.st_size<=CAP):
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


def _open_directory(path, *, owner):
    """Stable directory ancestry; root or the dedicated evaluator owns each part."""
    path=Path(path)
    if not path.is_absolute() or path==Path('/') or path.resolve(strict=True)!=path:
        raise ValueError('stable absolute control directory required')
    fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:
        if not _trusted_dir(os.fstat(fd)):
            raise ValueError('untrusted control ancestry')
        private_seen=False
        for name in path.parts[1:]:
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
            os.close(fd); fd=child
            st=os.fstat(fd)
            if (not stat.S_ISDIR(st.st_mode) or st.st_uid not in (0,owner)
                    or st.st_mode&0o022 or (private_seen and st.st_uid!=owner)):
                raise ValueError('untrusted control ancestry')
            if owner!=0 and st.st_uid==owner:
                private_seen=True
        end=os.fstat(fd)
        if end.st_uid!=owner or (owner!=0 and stat.S_IMODE(end.st_mode)!=0o700):
            raise ValueError('control directory custody mismatch')
        return fd
    except BaseException:
        os.close(fd)
        raise


def _approval(raw, review):
    """The root administrator's separately reviewed approval record."""
    if sha256(raw).hexdigest()!=ACTIVATION_SHA256:
        raise PermissionError('activation pin mismatch')
    doc=json.loads(raw.decode('ascii'),object_pairs_hook=_unique)
    expected=dict(schema='nifty-private-inspection-approval-v1',
        decision='ACCEPT_FOR_PRIVATE_INSPECTION',release_manifest_sha256=RELEASE_MANIFEST_SHA256,
        review_sha256=sha256(review).hexdigest(),plan_sha256=PLAN_SHA256,
        governance_blob=GOVERNANCE_BLOB,runtime_binaries=RUNTIME,
        runtime_dependency_policy=RUNTIME_POLICY)
    if type(doc) is not dict or doc!=expected or not review.strip():
        raise PermissionError('approval binding mismatch')
    # This is an externally reviewed root-owned decision, not a parser that
    # claims to establish the reviewer's identity or correctness of the review.
    return expected['review_sha256']


def _attestation(raw, review_pin, now):
    doc=json.loads(raw.decode('ascii'),object_pairs_hook=_unique)
    bindings=dict(schema='nifty-private-inspection-owner-v1',
        approval_sha256=ACTIVATION_SHA256,release_manifest_sha256=RELEASE_MANIFEST_SHA256,
        review_sha256=review_pin,plan_sha256=PLAN_SHA256,governance_blob=GOVERNANCE_BLOB)
    if (type(doc) is not dict or set(doc)!=set(bindings)|RIGHTS|{'attested_utc'}
            or any(doc[k]!=v for k,v in bindings.items())
            or any(doc[k] is not True for k in RIGHTS)
            or type(doc['attested_utc']) is not str):
        raise PermissionError('owner attestation mismatch')
    stamp=datetime.fromisoformat(doc['attested_utc'])
    if (stamp.utcoffset()!=timedelta(0) or stamp.isoformat()!=doc['attested_utc']
            or not now-timedelta(days=1)<=stamp<=now):
        raise PermissionError('fresh UTC owner attestation required')
    # Documentary account-holder statement only; never inferred from a prior
    # policy adoption, an API token or a successful local data test.


def _binary_digest(path):
    resolved=Path(path).resolve(strict=True)
    fd=_open_directory(resolved.parent,owner=0)
    try:
        f=os.open(resolved.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=fd)
        try:
            st=os.fstat(f)
            limit=32*1024*1024
            if (not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o7022
                    or not 0<st.st_size<=limit):
                raise ValueError('untrusted runtime binary')
            h=sha256(); total=0
            while total<=limit:
                block=os.read(f,min(65536,limit+1-total))
                if not block: break
                total+=len(block); h.update(block)
            if (total!=st.st_size or _identity(os.fstat(f))!=_identity(st)
                    or _identity(os.stat(resolved.name,dir_fd=fd,follow_symlinks=False))!=_identity(st)
                    or Path(path).resolve(strict=True)!=resolved):
                raise ValueError('runtime binary changed')
            return h.hexdigest()
        finally: os.close(f)
    finally: os.close(fd)


def _owner_statement(review_pin):
    """Read only an administrator-provisioned statement, never evaluator-written.

    The root administrator must install the account holder's actual explicit
    authorization. This is documentary custody, not cryptographic proof of
    the person's identity. Root and stable non-writable ancestry are trusted.
    """
    fd=_open_directory(ATTESTATION_ROOT,owner=0)
    try:
        st=os.fstat(fd)
        if (not _trusted_dir(st) or st.st_gid!=EVALUATOR_GID
                or stat.S_IMODE(st.st_mode)!=0o750):
            raise PermissionError('owner statement directory custody mismatch')
        _check_entries(fd,{'owner.json'})
        raw=_read(fd,'owner.json',owner=0,group=EVALUATOR_GID,mode=0o440)
        _attestation(raw,review_pin,datetime.now(timezone.utc))
        _check_entries(fd,{'owner.json'})
        if _read(fd,'owner.json',owner=0,group=EVALUATOR_GID,mode=0o440)!=raw:
            raise PermissionError('owner statement changed')
    finally: os.close(fd)


def _authorize():
    # All static pins must have been independently reviewed and installed.
    # Fail before opening even approval files when disabled.
    if not _hex(RELEASE_MANIFEST_SHA256) or not _hex(ACTIVATION_SHA256):
        raise PermissionError('production activation disabled')
    if os.getuid()!=EVALUATOR_UID or os.geteuid()!=EVALUATOR_UID:
        raise PermissionError('fixed evaluator identity required')
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise PermissionError('isolated interpreter required')
    if set(os.environ)-{'PATH','LC_ALL'}:
        raise PermissionError('clean launcher environment required')
    if Path(sys.executable).resolve(strict=True)!=Path('/usr/bin/python3').resolve(strict=True):
        raise PermissionError('fixed interpreter required')
    fd=_open_directory(APPROVAL_ROOT,owner=0)
    try:
        _check_entries(fd,{'approval.json','review.md'})
        raw=_read(fd,'approval.json')
        review=_read(fd,'review.md')
        review_pin=_approval(raw,review)
        _check_entries(fd,{'approval.json','review.md'})
        if _read(fd,'approval.json')!=raw or _read(fd,'review.md')!=review:
            raise PermissionError('approval changed')
    finally: os.close(fd)
    _owner_statement(review_pin)
    # Runtime dependencies are an explicit reviewed OS trust assumption, not
    # inferred from the two executable hashes. Package changes require review.
    if any(_binary_digest(path)!=want for path,want in RUNTIME.items()):
        raise PermissionError('runtime binary mismatch')


def _fixed_candidate():
    """Private dispatch candidate, not an authorization interface.

    Called only after separately implemented local acceptance and rights
    checks. Public launch_original remains disabled. No caller-supplied
    code, path, manifest pin or report. Trusted root administrator, stable
    root-owned release directory and isolated interpreter assumed.
    """
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise PermissionError('isolated interpreter required')
    _authorize()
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
    # No alternate path, code, CLI argument, token, flag or environment
    # variable can bypass the fixed approval and owner gates.
    return _fixed_candidate()


if __name__=='__main__':
    try:
        if Path(__file__)!=BOOTSTRAP or len(sys.argv)!=1:
            raise PermissionError('fixed installed bootstrap required')
        result=launch_original()
        print(json.dumps(result,sort_keys=True,separators=(',',':')))
    except Exception:
        # No traceback, receipt names, paths, market payload or token output.
        print('{"status":"BLOCKED","reason":"PRIVATE_INSPECTION_NOT_RELEASED_OR_FAILED"}')
        sys.exit(2)
