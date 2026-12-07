"""Synthetic rehearsal of scoped Upstox receipt inspection. No disk/network/fit API."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
import re

VERSION = 'synthetic-upstox-inspection-v1'
INSTRUMENT = 'NSE_INDEX|Nifty 50'
IST = timezone(timedelta(hours=5, minutes=30))
CAP = 3 * 1024 * 1024
PROBE_MONTHS = {(2022, 1), (2024, 4)}


def _sha(raw):
    return sha256(raw).hexdigest()


def _hex(s):
    return type(s) is str and re.fullmatch('[0-9a-f]{64}', s) is not None


def _pairs(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError('duplicate JSON key')
        d[k] = v
    return d


def _constant(_):
    raise ValueError('nonfinite JSON number')


def _decode(raw, cap):
    if type(raw) is not bytes or len(raw) > cap:
        raise ValueError('bounded bytes required')
    try:
        return json.loads(raw.decode('utf-8'), parse_float=Decimal,
                          parse_constant=_constant, object_pairs_hook=_pairs)
    except (UnicodeError, RecursionError, ArithmeticError) as exc:
        raise ValueError('invalid JSON') from exc


def _micro(v):
    # Exact DECIMAL(18,6) domain of original warehouse; no context rounding.
    if type(v) not in (int, Decimal):
        raise ValueError('numeric price required')
    d = Decimal(v)
    if not d.is_finite() or not 0 < d < 10**12 or d.adjusted() < -6:
        raise ValueError('price outside domain')
    _, digits, exp = d.as_tuple()
    if len(digits) > 128:
        raise ValueError('oversized price lexeme')
    shift = exp + 6
    if shift < 0:
        if -shift >= len(digits) or any(digits[shift:]):
            raise ValueError('excess price precision')
        digits = digits[:shift]
        shift = 0
    return int(''.join(map(str, digits))) * 10**shift


def _stamp(s):
    if type(s) is not str or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.0{1,9})?\+05:30', s):
        raise ValueError('unexpected provider timestamp')
    return datetime.fromisoformat(s)


def _day(s):
    if type(s) is not str or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', s):
        raise ValueError('canonical date required')
    return date.fromisoformat(s)


def _month(y, m):
    if (type(y) is not int or type(m) is not int or not 2022 <= y <= 2024
            or not 1 <= m <= 12 or (y,m) in PROBE_MONTHS):
        raise ValueError('excluded monthly scope')
    return date(y,m,1), date(y,m,monthrange(y,m)[1])


def _grid(day, windows, minutes):
    out = []
    last = None
    step = timedelta(minutes=minutes)
    if type(windows) is not list:
        raise ValueError('registered windows required')
    for w in windows:
        if type(w) is not list or len(w)!=2 or any(type(t) is not str or not re.fullmatch(r'[0-9]{2}:[0-9]{2}',t) for t in w):
            raise ValueError('invalid window')
        a,b = (datetime.fromisoformat(f'{day}T{t}:00').replace(tzinfo=IST) for t in w)
        if b<=a or (b-a)%step or (last is not None and a<last):
            raise ValueError('invalid registered grid')
        out.extend(a+i*step for i in range((b-a)//step))
        last=b
    return set(out)


def _scope(registration, expected, y, m):
    a,b=_month(y,m)  # before any payload access
    if not _hex(expected) or type(registration) is not bytes or _sha(registration)!=expected:
        raise ValueError('registration mismatch')
    p=_decode(registration, 16*1024*1024)['plan']
    if (p['instrument']!=INSTRUMENT or p['start']!='2022-01-01'
            or p['split_policy']['development_end']!='2024-12-31'
            or p['rights']['upstox']['id']!='upstox-private-v1'):
        raise ValueError('incompatible plan')
    excluded={_day(d) for d in p['split_policy']['inspected']+p['split_policy']['embargo_sessions']}
    if any(a<=d<=b for d in excluded):
        raise ValueError('registered excluded batch')
    days={}
    for row in p['calendar']:
        d=_day(row['date'])
        if a<=d<=b:
            if d in days: raise ValueError('duplicate calendar date')
            days[d]=row['windows']
    if set(days)!={a+timedelta(days=i) for i in range((b-a).days+1)}:
        raise ValueError('incomplete calendar month')
    grids={n:{d:_grid(d,w,n) for d,w in days.items()} for n in (1,5)}
    jobs={n:(f'upstox_{a}_{b}_{n}',f'https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/{n}/{b}/{a}') for n in (1,5)}
    if any(p['routes'].count(url)!=1 for _,url in jobs.values()):
        raise ValueError('unregistered route')
    return a,b,grids,jobs


def _receipt(raw, anchored, expected, key, url):
    if not _hex(anchored) or type(raw) is not bytes or _sha(raw)!=anchored:
        raise ValueError('receipt index mismatch')
    r=_decode(raw,65536)
    if (r['job'],r['url'],r['source'],r['plan'],r['rights'])!=(key,url,'upstox',expected,'upstox-private-v1'):
        raise ValueError('receipt lineage mismatch')
    if not _hex(r['sha256']) or type(r['size']) is not int or not 0<=r['size']<=CAP:
        raise ValueError('invalid raw identity')
    received=datetime.fromisoformat(r['received_utc'])
    if received.utcoffset() is None: raise ValueError('naive retrieval')
    return r,received


def _bars(raw, a, b, minutes, received):
    doc=_decode(raw,CAP)
    inside=doc['data']
    if doc['status']!='success' or any(x.get('instrument_key',INSTRUMENT)!=INSTRUMENT for x in (doc,inside)):
        raise ValueError('provider or instrument mismatch')
    rows=inside['candles']
    if type(rows) is not list or len(rows)>12000:
        raise ValueError('bounded candle list required')
    by={}; order=[]
    for row in rows:
        if type(row) is not list or len(row) not in (6,7): raise ValueError('invalid candle row')
        t=_stamp(row[0])
        if not a<=t.date()<=b or t+timedelta(minutes=minutes)>received:
            raise ValueError('outside month or retrieval precedes completion')
        if t in by: raise ValueError('duplicate candle')
        o,h,l,c=map(_micro,row[1:5])
        if l>min(o,c) or h<max(o,c): raise ValueError('invalid OHLC')
        if any(v is not None and (type(v) is not int or not 0<=v<2**63) for v in row[5:]):
            raise ValueError('invalid auxiliary counter')
        by[t]=(o,h,l,c); order.append(t)
    if order!=sorted(order) and order!=sorted(order,reverse=True): raise ValueError('unordered candles')
    return by


def inspect_fixture_month(*, fixture_id, registration, expected_registration_sha256,
                          year, month, receipt_index, objects):
    """Generated fixtures only. Exact receipt/raw linkage, no market file access.

    objects is a dictionary of synthetic receipt/raw bytes keyed by the fixed
    relative warehouse paths. Excluded jobs are never looked up. Return counts
    only. A bad monthly response blocks the whole diagnostic; no partial pass.
    Caller index/registration are not independently authenticated. Real wrapper
    requires custody, owner attestation and independent review; not implemented.
    """
    if type(fixture_id) is not str or not re.fullmatch(r'synthetic:[a-z0-9_-]{1,64}',fixture_id):
        raise ValueError('synthetic fixture required')
    report = _inspect_month(registration=registration, expected_registration_sha256=expected_registration_sha256,
                            year=year, month=month, receipt_index=receipt_index, objects=objects)
    return dict(report,version=VERSION,evidence_class='SYNTHETIC_ONLY',
                independent_custody_authenticated=False,historical_release_authenticated=False,
                lifetime_accounting_authenticated=False,real_training_authorized=False)


def _empty_month_report():
    return {'scheduled_sessions':0,'complete_consistent_sessions':0,'incomplete_or_unexpected_sessions':0,
            'rollup_disagreement_sessions':0,'closed_days_with_candles':0,
            'scheduled_1m':0,'scheduled_5m':0,'observed_1m':0,'observed_5m':0,
            'missing_1m':0,'missing_5m':0,'unexpected_1m':0,'unexpected_5m':0,
            'compared_5m':0,'different_5m':0}


def _fold_month_records(a,b,records,sizes):
    """Private, bounded date records; derive classifications, never trust labels."""
    days={a+timedelta(days=i) for i in range((b-a).days+1)}
    if ((a,b)!=_month(a.year,a.month) or type(records) is not dict
            or set(records)!=days or type(sizes) is not tuple or len(sizes)!=2
            or any(type(x) is not int or not 0<=x<=12000 for x in sizes)):
        raise ValueError('private month coverage mismatch')
    out=_empty_month_report()
    for row in records.values():
        if type(row) is not tuple or len(row)!=10 or any(type(x) is not int or x<0 for x in row):
            raise ValueError('private session record mismatch')
        s1,o1,m1,u1,s5,o5,m5,u5,p,diff=row
        if s1!=5*s5 or s5>287 or not 0<=diff<=p:
            raise ValueError('private session grid mismatch')
        for n,s,o,m,u in ((1,s1,o1,m1,u1),(5,s5,o5,m5,u5)):
            if m>s or u>o or o!=s-m+u or u>86400-s or o>12000:
                raise ValueError('private session slot mismatch')
            for name,value in (('scheduled',s),('observed',o),('missing',m),('unexpected',u)):
                out[f'{name}_{n}m']+=value
        incomplete=bool(m1+u1+m5+u5)
        if p!=(s5 if s5 and not incomplete else 0):
            raise ValueError('private session comparison mismatch')
        if not s5:
            out['closed_days_with_candles']+=int(incomplete)
        else:
            out['scheduled_sessions']+=1
            if incomplete:
                out['incomplete_or_unexpected_sessions']+=1
            elif diff:
                out['rollup_disagreement_sessions']+=1
            else:
                out['complete_consistent_sessions']+=1
        out['compared_5m']+=p
        out['different_5m']+=diff
    if (out['observed_1m'],out['observed_5m'])!=sizes:
        raise ValueError('private month response count mismatch')
    return out


def _date_record(d,grids,native):
    # Primary record calculation from the parsed timestamp sets and exact OHLC.
    counts=[]
    complete=True
    for n in (1,5):
        g=grids[n][d]
        actual={t for t in native[n] if t.date()==d}
        counts.extend((len(g),len(actual),len(g-actual),len(actual-g)))
        complete &= g==actual
    p=diff=0
    if complete:
        for t in grids[5][d]:
            seq=[native[1][t+timedelta(minutes=i)] for i in range(5)]
            roll=(seq[0][0],max(x[1] for x in seq),min(x[2] for x in seq),seq[-1][3])
            p+=1
            diff+=roll!=native[5][t]
    return (*counts,p,diff)


def _verify_month_records(a,b,grids,native,records):
    """Check records against actual parsed bars and registered grids, in memory.

    This is an internal consistency check, not independent source authentication.
    The verified child code and its private memory remain trusted.
    """
    sizes=(len(native[1]),len(native[5]))
    out=_fold_month_records(a,b,records,sizes)
    days=set(records)
    if set(grids)!={1,5} or any(set(grids[n])!=days for n in (1,5)):
        raise ValueError('private registered date mismatch')
    # Partition the actual bars once and independently count membership.
    by={n:{d:{} for d in days} for n in (1,5)}
    for n in (1,5):
        for t,bar in native[n].items():
            if t.date() not in days:
                raise ValueError('private observed date mismatch')
            by[n][t.date()][t]=bar
    for d,row in records.items():
        g1,g5=grids[1][d],grids[5][d]
        expanded={t+timedelta(minutes=i) for t in g5 for i in range(5)}
        if (expanded!=g1 or len(g1)!=5*len(g5)
                or any(t.date()!=d for t in g1|g5)):
            raise ValueError('private registered grid mismatch')
        a1,a5=by[1][d],by[5][d]
        m1=sum(t not in a1 for t in g1)
        m5=sum(t not in a5 for t in g5)
        u1=sum(t not in g1 for t in a1)
        u5=sum(t not in g5 for t in a5)
        p=diff=0
        if g5 and not (m1+m5+u1+u5):
            for t in g5:
                o,h,l,c=a1[t]
                for i in range(1,5):
                    bar=a1[t+timedelta(minutes=i)]
                    h=max(h,bar[1]); l=min(l,bar[2]); c=bar[3]
                p+=1
                diff+=int((o,h,l,c)!=a5[t])
        want=(len(g1),len(a1),m1,u1,len(g5),len(a5),m5,u5,p,diff)
        if row!=want:
            raise ValueError('private session evidence mismatch')
    return out


def _inspect_month(*, registration, expected_registration_sha256, year, month, receipt_index, objects, local_evidence=None):
    """Pure internal diagnostic kernel. Caller must establish scope and authority."""
    a,b,grids,jobs=_scope(registration,expected_registration_sha256,year,month)
    if type(receipt_index) is not dict or type(objects) is not dict:
        raise ValueError('in-memory fixture dictionaries required')
    native={}
    for n,(key,url) in jobs.items():
        r,received=_receipt(objects[f'sealed/receipts/development/{key}.json'],receipt_index[key],expected_registration_sha256,key,url)
        raw=objects[f"sealed/raw/development/upstox/{r['sha256']}"]
        if type(raw) is not bytes or len(raw)!=r['size'] or _sha(raw)!=r['sha256']:
            raise ValueError('raw payload mismatch')
        native[n]=_bars(raw,a,b,n,received)
    records={d:_date_record(d,grids,native) for d in sorted(grids[1])}
    report=_verify_month_records(a,b,grids,native,records)
    if local_evidence is not None:
        # Internal caller only. Counts and dates never leave the isolated child.
        if type(local_evidence) is not list or local_evidence:
            raise ValueError('private evidence sink mismatch')
        local_evidence.append((records,(len(native[1]),len(native[5]))))
    return report
