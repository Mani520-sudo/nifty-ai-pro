"""Disabled release-launcher candidate. Only generated fixtures may be executed.

The production launch remains deliberately unavailable. A separately reviewed
activation must bind trusted runtime, exact code, reviewer and local rights.
"""
from calendar import monthrange
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import time

READER_FILES = frozenset({'retrospective_inspection.py', 'retrospective_storage.py',
    'retrospective_full_inspection.py', 'retrospective_production_inspection.py',
    'retrospective_journal.py'})
RELEASE = None
MAX_CODE = 128 * 1024
MAX_OUTPUT = 8192
FIXED_COUNTS = {'verified_receipts': 68, 'indexed_receipts': 120, 'engine_matches': 12,
    'full_scheduled_sessions': 743, 'full_scheduled_1m': 277140, 'full_scheduled_5m': 55428,
    'excluded_sessions': 40, 'excluded_1m': 15000, 'excluded_5m': 3000}
COUNT_FIELDS = frozenset({'reference_children', 'scheduled_sessions', 'complete_consistent_sessions',
    'incomplete_or_unexpected_sessions', 'rollup_disagreement_sessions', 'closed_days_with_candles',
    'scheduled_1m','scheduled_5m','observed_1m','observed_5m','missing_1m','missing_5m',
    'unexpected_1m','unexpected_5m','compared_5m','different_5m'})
FALSE_FIELDS = frozenset({'independent_custody_authenticated','historical_release_authenticated',
    'lifetime_accounting_authenticated','real_training_authorized'})


def _identity(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def _trusted(s, owner):
    return s.st_uid == owner and not (s.st_mode & 0o022)


def verify_bundle(root, pins, *, owner=0):
    """Review-only preflight; checks bytes, not reviewer identity or OS runtime.

    Production must use root-owned non-writable ancestors and trusted code under
    a read-only mount. The explicit owner override exists for generated tests;
    it is not a production authorization interface.
    """
    if type(pins) is not dict or set(pins)!=READER_FILES or not all(
            type(v) is str and re.fullmatch('[0-9a-f]{64}',v) for v in pins.values()):
        raise ValueError('exact reader pins required')
    root=Path(root)
    if not root.is_absolute() or root.resolve(strict=True)!=root:
        raise ValueError('absolute non-symlink release directory required')
    # Hold directory descriptors and never follow a symlink component.
    fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:
        if not _trusted(os.fstat(fd),owner): raise ValueError('untrusted release ancestor')
        for name in root.parts[1:]:
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
            os.close(fd); fd=child
            s=os.fstat(fd)
            if not _trusted(s,owner): raise ValueError('untrusted release ancestor')
        if set(os.listdir(fd))!=READER_FILES: raise ValueError('unexpected release entries')
        for name in sorted(READER_FILES):
            code=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=fd)
            try:
                s=os.fstat(code)
                if not _trusted(s,owner) or not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or not 0<s.st_size<=MAX_CODE:
                    raise ValueError('untrusted release file')
                raw=bytearray()
                while len(raw)<=MAX_CODE:
                    chunk=os.read(code,min(65536,MAX_CODE+1-len(raw)))
                    if not chunk: break
                    raw.extend(chunk)
                if (len(raw)!=s.st_size or _identity(s)!=_identity(os.fstat(code)) or
                    _identity(s)!=_identity(os.stat(name,dir_fd=fd,follow_symlinks=False)) or
                    sha256(raw).hexdigest()!=pins[name]):
                    raise ValueError('release file mismatch')
            finally: os.close(code)
        if set(os.listdir(fd))!=READER_FILES: raise ValueError('release entries changed')
    finally: os.close(fd)


def _unique(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError('duplicate report key')
        d[k]=v
    return d


def _packed_slots(sessions, months):
    # Each month holds at most 2400 comparisons. Eight 287-slot sessions
    # fit, then at most 104 more slots from a ninth. Concave marginal
    # capacity: distribute the first eight sessions before ninth sessions.
    return 287*min(sessions,8*months)+104*min(max(0,sessions-8*months),months)


def _monthly_capacity_possible(affected, complete, compared, rows1, rows5,
                               disagreement, different):
    """Necessary joint feasibility; not an exact calendar or source proof."""
    lengths=[monthrange(y,m)[1] for y in (2022,2023,2024) for m in range(1,13)
             if (y,m) not in {(2022,1),(2024,4)}]
    total_days=sum(lengths)
    possible=[1]+[0]*len(lengths)
    for length in lengths:
        for n in range(len(lengths),0,-1):
            possible[n] |= possible[n-1] << length
    consistent=complete-disagreement
    for inside in range(int(affected>0),min(len(lengths),affected)+1):
        outside=len(lengths)-inside
        inside_cap=min((12000*inside-rows1)//5,12000*inside-rows5)
        if inside_cap<0:
            continue
        lo=max(0,compared-inside_cap)
        hi=min(compared,2400*outside)
        if lo>hi:
            continue
        # First bound outside complete sessions with the R6 interval.
        min_c=max(0,(lo+286)//287,complete+lo-compared)
        max_c=min(complete,hi,(hi-compared+287*complete)//287)
        if min_c>max_c:
            continue
        # Union of feasible outside-session intervals over exact month lengths.
        candidates=0
        days=possible[outside]
        while days:
            bit=days & -days
            outside_days=bit.bit_length()-1
            days-=bit
            inside_days=total_days-outside_days
            if inside_days<affected:
                continue
            lower=max(min_c,complete-(inside_days-affected))
            upper=min(max_c,outside_days)
            if lower<=upper:
                candidates |= ((1 << (upper-lower+1))-1) << lower
        if not candidates:
            continue
        # Precompute whole-session packing ceilings. Even inside affected
        # months no individual monthly response can exceed 2400 comparisons.
        out_pack=[_packed_slots(n,outside) for n in range(complete+1)]
        in_pack=[min(inside_cap,_packed_slots(n,inside)) for n in range(complete+1)]
        # A fast necessary difference bound independent of date allocation.
        if different>max(out_pack[g]+in_pack[disagreement-g]
                         for g in range(disagreement+1)):
            continue
        while candidates:
            bit=candidates & -candidates
            c=bit.bit_length()-1
            candidates-=bit
            ci=complete-c
            p_lo=max(lo,c,compared-in_pack[ci])
            p_hi=min(hi,out_pack[c],compared-ci)
            if p_lo>p_hi:
                continue
            # Allocate whole disagreement sessions outside (g) and inside.
            # For fixed g, consistent sessions require one agreement each.
            # Eliminate outside differences and comparison counts by interval
            # intersection, retaining the same allocation for both budgets.
            for g in range(max(0,c-consistent),min(c,disagreement)+1):
                gi=disagreement-g
                so=c-g
                si=ci-gi
                fo=out_pack[g]
                fi=in_pack[gi]
                if fo<g or fi<gi or different>fo+fi:
                    continue
                if max(p_lo,different-fi+so)<=min(p_hi,compared-si+fo-different):
                    return True
    return False


def validate_report(raw):
    """Only the original scope's non-price counts and explicit limitations."""
    if type(raw) is not bytes or not 0<len(raw)<=MAX_OUTPUT:
        raise ValueError('report byte limit')
    report=json.loads(raw.decode('ascii'),object_pairs_hook=_unique)
    fields=set(FIXED_COUNTS)|COUNT_FIELDS|FALSE_FIELDS|{'evidence_class'}
    if type(report) is not dict or set(report)!=fields:
        raise ValueError('report schema mismatch')
    if any(type(report[k]) is not int or report[k]!=v for k,v in FIXED_COUNTS.items()):
        raise ValueError('fixed denominator mismatch')
    if any(type(report[k]) is not int or not 0<=report[k]<=408000 for k in COUNT_FIELDS):
        raise ValueError('invalid count')
    if not 1<=report['reference_children']<=512 or report['closed_days_with_candles']>1096-61-703:
        # Closed days are calendar days in 2022–24, not missing sessions.
        raise ValueError('invalid auxiliary count')
    if any(report[k] is not False for k in FALSE_FIELDS) or report['evidence_class']!='LOCAL_CHECKS_NOT_INDEPENDENT':
        raise ValueError('unsupported evidence assertion')
    if report['scheduled_sessions']+report['excluded_sessions']!=report['full_scheduled_sessions'] or sum(
        report[k] for k in ('complete_consistent_sessions','incomplete_or_unexpected_sessions','rollup_disagreement_sessions'))!=report['scheduled_sessions']:
        raise ValueError('session count mismatch')
    for n in (1,5):
        s,o,m,u=(report[f'{k}_{n}m'] for k in ('scheduled','observed','missing','unexpected'))
        if s+report[f'excluded_{n}m']!=report[f'full_scheduled_{n}m'] or m>s or u>o or s-m!=o-u:
            raise ValueError('slot count mismatch')
    if not report['rollup_disagreement_sessions']<=report['different_5m']<=report['compared_5m']<=report['scheduled_5m']:
        raise ValueError('comparison count mismatch')
    if report['compared_5m']<report['complete_consistent_sessions']+report['rollup_disagreement_sessions'] or bool(report['different_5m'])!=bool(report['rollup_disagreement_sessions']):
        raise ValueError('comparison flag mismatch')
    # Complete scheduled sessions have no missing slots and compare every 5m slot.
    # Unexpected candles on closed days remain separately accounted for.
    if report['incomplete_or_unexpected_sessions']==0 and (
            report['missing_1m'] or report['missing_5m'] or
            report['compared_5m']!=report['scheduled_5m']):
        raise ValueError('complete session count mismatch')

    # Aggregate implications of _inspect_month: complete scheduled sessions
    # compare all their slots; incomplete sessions compare none. Closed days
    # contribute unexpected candles only, never missing scheduled slots.
    incomplete=report['incomplete_or_unexpected_sessions']
    consistent=report['complete_consistent_sessions']
    disagreement=report['rollup_disagreement_sessions']
    closed=report['closed_days_with_candles']
    affected=incomplete+closed
    missing1,missing5=report['missing_1m'],report['missing_5m']
    unexpected1,unexpected5=report['unexpected_1m'],report['unexpected_5m']
    unexpected=unexpected1+unexpected5
    if (closed>unexpected or affected>missing1+missing5+unexpected or
            (unexpected and not affected)):
        raise ValueError('affected date count mismatch')

    compared=report['compared_5m']
    different=report['different_5m']
    lost=report['scheduled_5m']-compared
    # _grid accepts disjoint, same-date HH:MM windows of lengths divisible
    # by five. At most floor(1439/5)=287 five-minute slots fit per date.
    # Do not assume every registered session has the usual 75 slots.
    max_slots=287
    if (report['scheduled_1m']!=5*report['scheduled_5m'] or
            not incomplete<=lost<=max_slots*incomplete or
            not consistent+disagreement<=compared<=max_slots*(consistent+disagreement) or
            missing1>5*lost or missing5>lost):
        raise ValueError('comparison coverage mismatch')
    # A consistent session has at least one agreement; each disagreement
    # session has at least one and at most max_slots differing comparisons.
    if compared-different<consistent or different>max_slots*disagreement:
        raise ValueError('comparison outcome mismatch')

    # _stamp uses whole-second timestamps (fractional zeros only); _bars
    # rejects duplicates. Unexpected bars can occur only on affected dates
    # and cannot occupy any scheduled timestamp, including a missing one.
    if (unexpected1>86400*affected-5*lost or
            unexpected5>86400*affected-lost):
        raise ValueError('unexpected timestamp capacity mismatch')
    # Each of the 34 eligible monthly responses at either resolution has
    # at most 12000 rows. All unexpected and all observed scheduled bars
    # of incomplete sessions are in months containing affected dates.
    affected_month_cap=12000*min(34,affected)
    if (unexpected1+5*lost-missing1>affected_month_cap or
            unexpected5+lost-missing5>affected_month_cap):
        raise ValueError('affected month capacity mismatch')
    if not _monthly_capacity_possible(affected,consistent+disagreement,compared,
            unexpected1+5*lost-missing1,unexpected5+lost-missing5,disagreement,different):
        raise ValueError('joint monthly capacity mismatch')
    return report


def _bounded_fixture_command(argv, *, seconds=5, cap=MAX_OUTPUT):
    """Generated tests only. Bounded pipe, wall time, process group cleanup.

    Not a sandbox and not a general evaluator command interface. Real launcher
    must use a fixed independently reviewed namespace/rlimit wrapper, not user argv.
    """
    if type(cap) is not int or not 0<cap<=MAX_OUTPUT or not 0<seconds<=120:
        raise ValueError('invalid process budget')
    deadline=time.monotonic()+seconds
    p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                       start_new_session=True,close_fds=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    try:
        with closing(selectors.DefaultSelector()) as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            raw=bytearray()
            while True:
                remaining=deadline-time.monotonic()
                if remaining<=0 or not sel.select(remaining): raise ValueError('process wall budget exhausted')
                chunk=os.read(p.stdout.fileno(),min(4096,cap+1-len(raw)))
                if not chunk: break
                raw.extend(chunk)
                if len(raw)>cap: raise ValueError('process output budget exhausted')
        # Observe exit without reaping; keep the process-group leader PID
        # reserved until cleanup, avoiding signaling a recycled PID.
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0: raise ValueError('process wall budget exhausted')
            info=os.waitid(os.P_PID,p.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
            if info is not None: break
            time.sleep(min(.01,remaining))
        if info.si_code!=os.CLD_EXITED or info.si_status!=0:
            raise ValueError('inspection process failed')
        return bytes(raw)
    finally:
        # Kill any surviving group members, including on output/time failure.
        try: os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError: pass
        p.stdout.close()
        p.wait()


def launch_original():
    # No path, flag, environment variable or caller-supplied review can enable it.
    raise PermissionError('production launcher not approved or implemented')
