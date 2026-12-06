"""Generated-only selective projection plan; not a launcher.

Reuse the existing bounded metadata checks before selecting individual raw
descriptors. No raw price reads here. A future reviewed namespace layer must
prove binding to these exact descriptors, and the child must verify all hashes.
No original-store CLI or permission grant.
"""
from contextlib import contextmanager, ExitStack
import fcntl
import re
from pathlib import Path

from retrospective_projection import PinnedFiles
from retrospective_production_inspection import _root, _journal, _in_attempt
from retrospective_full_inspection import ENGINE, MANIFESTS, REPORTS, _routes, _parts
from retrospective_inspection import _decode, _hex, _receipt
from retrospective_storage import digest, _quiet, MAX_REG, MAX_DB, MAX_RAW

APP = ('app',)
DATA = APP+('data',)
STORE = DATA+('warehouse-v1',)
REFS = ('references',)


@contextmanager
def _fixture_plan(base, *, expected, pins, charged):
    """Private helper for a newly generated layout only; no authenticity claim."""
    base=Path(base)
    if not base.is_absolute() or base.name!='generated':
        raise ValueError('generated fixture layout required')
    with _plan(base/'app',base/'references',expected=expected,pins=pins,charged=charged) as selected:
        yield selected


@contextmanager
def _plan(app, refs, *, expected, pins, charged):
    """Shared private kernel. Caller must establish authorization and stable roots."""
    app=Path(app); refs=Path(refs); data=app/'data'; root=data/'warehouse-v1'
    if set(pins)!=set(MANIFESTS+REPORTS) or not all(_hex(v) for v in pins.values()):
        raise ValueError('reference pins mismatch')
    with ExitStack() as stack:
        afd=stack.enter_context(_root(app))
        dfd=stack.enter_context(_root(data))
        fd=stack.enter_context(_root(root,private=True))
        rfd=stack.enter_context(_root(refs))
        p=stack.enter_context(PinnedFiles())
        def meta(source,parts,prefix,cap):
            dest=prefix+parts
            p.pin(source,parts,dest,cap)
            return p.read(dest)
        lock=STORE+('lock',)
        p.pin(fd,('lock',),lock,4096)
        fcntl.flock(p.descriptor(lock),fcntl.LOCK_SH|fcntl.LOCK_NB)
        _quiet(fd)
        reg=meta(fd,('sealed','registration.json'),STORE,MAX_REG)
        all_jobs,scoped,_=_routes(reg,expected)
        impl=_decode(reg,MAX_REG)['implementation']
        if set(impl)!=ENGINE or not all(_hex(v) for v in impl.values()):
            raise ValueError('engine identity mismatch')
        for name,want in sorted(impl.items()):
            if digest(meta(afd,(name,),APP,MAX_REG))!=want:
                raise ValueError('engine digest mismatch')
        for name,want in sorted(pins.items()):
            parts=_parts(name)
            raw=meta(rfd,parts,REFS,MAX_REG)
            if digest(raw)!=want: raise ValueError('reference digest mismatch')
            if name in MANIFESTS:
                seen=set()
                for line in raw.decode('utf-8').splitlines():
                    h,child=line.split(maxsplit=1)
                    key=_parts(child)
                    if not _hex(h) or key in seen or len(seen)>=256:
                        raise ValueError('reference child mismatch')
                    if digest(meta(rfd,parts[:-1]+key,REFS,MAX_REG))!=h:
                        raise ValueError('reference child mismatch')
                    seen.add(key)
                if not seen or (name==MANIFESTS[1] and ('fee_reference.py',) not in seen):
                    raise ValueError('incomplete reference manifest')
        if not meta(rfd,('PHASE_2C_FINAL_REVIEW.md',),REFS,MAX_REG).decode('utf-8').strip():
            raise ValueError('missing final review')
        anchor=meta(dfd,('.warehouse-v1.registration-id',),DATA,128).decode('ascii')
        if not re.fullmatch('[0-9a-f]{32}',anchor): raise ValueError('anchor mismatch')
        db=meta(fd,('sealed','requests.sqlite'),STORE,MAX_DB)
        index,charges,times=_journal(db,expected,anchor,all_jobs)
        if type(charged) is not int or sum(charges.values())!=charged or not 0<charged<=192*1024*1024:
            raise ValueError('charge mismatch')
        selected=[]
        # Validate every allowed receipt before opening any raw descriptor.
        for key,url in sorted(scoped.items()):
            parts=('sealed','receipts','development',key+'.json')
            body=meta(fd,parts,STORE,65536)
            r,_=_receipt(body,index[key],expected,key,url)
            if r['size']!=charges[key] or not _in_attempt(r['received_utc'],*times[key]):
                raise ValueError('receipt charge/time mismatch')
            selected.append((('sealed','raw','development','upstox',r['sha256']),r['size']))
        for parts,size in selected:
            if p.pin(fd,parts,STORE+parts,MAX_RAW)!=size:
                raise ValueError('raw size mismatch')
        p.recheck()
        _quiet(fd)
        selection=p.freeze()
        selected_paths=selection.destinations()
        yield selection
        if p.destinations()!=selected_paths:
            raise ValueError('projection selection changed')
        p.recheck()
        _quiet(fd)
        # Revalidate the checked metadata content that controls the raw paths.
        if (p.read(STORE+('sealed','registration.json'))!=reg or
                p.read(STORE+('sealed','requests.sqlite'))!=db or
                p.read(DATA+('.warehouse-v1.registration-id',)).decode('ascii')!=anchor):
            raise ValueError('projection controls changed')


def plan_original():
    raise PermissionError('production projection not authorized or implemented')
