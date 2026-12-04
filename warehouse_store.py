"""Rebuild deterministic local warehouse snapshots from approved jobs and immutable responses."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import csv
import hashlib
import io
import json
import os
import re
import tempfile

import duckdb
import pandas as pd

from acquire import publish
from pilot_budget import Stop, digest, encoded
from pilot_sessions import INSTRUMENT
from warehouse_plan import EMBARGO, IST, SCHEMA, calendar_day, job_splits, split

# Six decimal places are representable. Reject excess precision instead of rounding.
PRICE = 'DECIMAL(18,6)'
PRICES = ['open','high','low','close']
DDL = {
    'bars': f'''session DATE, source VARCHAR, instrument VARCHAR, minutes INTEGER,
        bar_open_utc TIMESTAMPTZ, bar_end_utc TIMESTAMPTZ, received_utc TIMESTAMPTZ,
        {", ".join(f'"{p}" {PRICE}' for p in PRICES)}, raw_volume BIGINT, raw_oi BIGINT,
        raw_sha256 VARCHAR, rights_id VARCHAR''',
    'daily_reference': f'''session DATE, source VARCHAR, instrument VARCHAR,
        {", ".join(f'"{p}" {PRICE}' for p in PRICES)}, received_utc TIMESTAMPTZ, raw_sha256 VARCHAR, rights_id VARCHAR''',
    'quality': '''session DATE, split VARCHAR, regime VARCHAR, schedule_source VARCHAR, flags VARCHAR,
        expected_1m INTEGER, observed_1m INTEGER, expected_5m INTEGER, observed_5m INTEGER,
        missing_1m INTEGER, unexpected_1m INTEGER, missing_5m INTEGER, unexpected_5m INTEGER,
        rollup_differences INTEGER, delta_open DECIMAL(18,6), delta_high DECIMAL(18,6),
        delta_low DECIMAL(18,6), last_minus_daily_close DECIMAL(18,6), inputs_received_utc TIMESTAMPTZ,
        quality_status VARCHAR''',
}
ORDER = {'bars':'session, minutes, bar_open_utc', 'daily_reference':'session','quality':'session'}


def price(value):
    if type(value) not in (Decimal,int):
        raise ValueError('invalid price type')
    p = Decimal(value)
    if not p.is_finite() or not 0 < p < 10**12 or p!=p.quantize(Decimal('.000001')):
        raise ValueError('invalid price or precision')
    return p


def ohlc(values):
    o,h,l,c = map(price,values)
    if l>min(o,c) or h<max(o,c):
        raise ValueError('invalid OHLC')
    return o,h,l,c


def counter(value):
    if value is None:
        return None
    if type(value) is not int or not 0<=value<2**63:
        raise ValueError('invalid auxiliary value')
    return value


def decode_month(raw, job):
    data = json.loads(raw,parse_float=Decimal)
    inside = data['data']
    if data['status']!='success' or any(obj.get('instrument_key',INSTRUMENT)!=INSTRUMENT for obj in (data,inside)):
        raise ValueError('provider or instrument mismatch')
    rows = inside['candles']
    if not isinstance(rows,list):
        raise ValueError('invalid candle container')
    per_day = defaultdict(dict)
    bad = defaultdict(set)
    order = []
    for row in rows:
        if not isinstance(row,list) or len(row) not in (6,7):
            raise ValueError('invalid candle record')
        # datetime truncates sub-microsecond digits. Refuse nonzero fractions before parsing.
        if not isinstance(row[0],str) or not re.fullmatch(
                r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.0+)?\+05:30',row[0]):
            raise ValueError('unexpected native timestamp')
        t = datetime.fromisoformat(row[0])
        d = t.date()
        if t.utcoffset()!=timedelta(hours=5,minutes=30) or not job.start<=d<=job.end:
            raise ValueError('unexpected timestamp or date outside partition')
        if t.second or t.microsecond:
            bad[d].add('off_grid_time')
        if t in per_day[d]:
            bad[d].add('duplicate')
        try:
            per_day[d][t] = (*ohlc(row[1:5]), counter(row[5]),counter(row[6]) if len(row)==7 else None)
        except (ValueError, InvalidOperation):
            bad[d].add('invalid_candle')
        order.append(t)
    if order!=sorted(order) and order!=sorted(order,reverse=True):
        raise ValueError('unordered monthly response')
    return per_day,bad


def decode_daily(raw, job):
    rows = [r for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))) if r['Index Name']=='Nifty 50']
    if len(rows)!=1 or rows[0]['Index Date']!=job.start.strftime('%d-%m-%Y'):
        raise ValueError('daily identity mismatch')
    return ohlc([Decimal(rows[0][key]) for key in
                 ('Open Index Value','High Index Value','Low Index Value','Closing Index Value')])


def grid(day, windows, minutes):
    times=set()
    for opening,closing in windows:
        start,end=(datetime.fromisoformat(f'{day}T{clock}').replace(tzinfo=IST) for clock in (opening,closing))
        step=timedelta(minutes=minutes)
        if end<=start or (end-start)%step:
            raise ValueError('invalid session grid')
        while start<end:
            times.add(start)
            start+=step
    return times


def aggregate(rows):
    return rows[0][0],max(r[1] for r in rows),min(r[2] for r in rows),rows[-1][3]


def quality_status(flags):
    if not flags:
        return 'accepted'
    unavailable={'missing_daily_reference','daily_reference_pending','daily_reference_absent','daily_reference_retry',
                 'daily_reference_exhausted','daily_reference_interrupted','daily_reference_credential'}
    if 'missing_daily_reference' in flags and flags<=unavailable:
        return 'unverified'
    return 'quarantine'


def job_scopes(job):
    return {partition=='sealed' for partition in job_splits(job)}


def probe_input(job):
    return f'{job.source}_{job.start:%Y-%m}_probe_{job.minutes}'


def month_records(journal, group, receipts, outcomes, *, sealed):
    native, issues, references, lineage = {}, defaultdict(set), {}, {}
    for job in group:
        receipt=receipts.get(job.key)
        if not receipt:
            for i in range((job.end-job.start).days+1):
                day=job.start+timedelta(days=i)
                if calendar_day(day)['windows']:
                    field=f'{job.minutes}m' if job.minutes else 'daily_reference'
                    issues[day].add(f'{field}_{outcomes[job.key]}')
            continue
        raw=journal.raw(receipt)
        try:
            if job.minutes:
                native[job.minutes],bad=decode_month(raw,job)
                # A probe can share a monthly raw object with the holdout. Its full
                # receipt and raw digest are resolved only inside evaluator custody.
                lineage[job.minutes]=(dict(receipt,sha256=None) if not sealed and len(job_scopes(job))>1 else receipt)
                for day,flags in bad.items():
                    issues[day].update(flags)
            else:
                references[job.start]=decode_daily(raw,job),receipt
        except (ValueError,KeyError,TypeError,IndexError,InvalidOperation,OverflowError):
            for i in range((job.end-job.start).days+1):
                issues[job.start+timedelta(days=i)].add('invalid_'+job.source+'_response')
    output={name:[] for name in DDL}
    # Process closed days too: a weekend response on an unregistered session is quarantined.
    start,end=group[0].start,group[0].end
    for i in range((end-start).days+1):
        day=start+timedelta(days=i)
        if (split(day)=='sealed')!=sealed:
            continue
        schedule=calendar_day(day)
        windows=schedule['windows']
        flags=issues[day]
        counts=[]
        gaps=[]
        rows={}
        if day==date(2022,1,3):
            flags.add('prior_ohl_disagreement')
        if windows and schedule['regime'].startswith('CAS'):
            flags.add('unresolved_CAS_index_series')
        for m in (1,5):
            times=grid(day,windows,m)
            values=native.get(m,{}).get(day,{})
            stamps=set(values)
            counts.extend((len(times),len(stamps)))
            gaps.extend((len(times-stamps),len(stamps-times)))
            if times-stamps:
                flags.add(f'missing_{m}m')
            if stamps-times:
                flags.add(f'unexpected_{m}m')
            rows[m]=values
            # Duplicate or malformed bars stay in immutable raw only for this day.
            if 'duplicate' in flags or 'invalid_candle' in flags:
                continue
            for t in sorted(stamps):
                origin=lineage[m]
                if datetime.fromisoformat(origin['received_utc']) < t+timedelta(minutes=m):
                    flags.add('receipt_before_bar_completion')
                output['bars'].append((day,'upstox',INSTRUMENT,m,t,t+timedelta(minutes=m),
                    datetime.fromisoformat(origin['received_utc']),*values[t],origin['sha256'],origin['rights']))
        if not windows and not flags and not rows[1] and not rows[5]:
            continue
        diffs=None
        deltas=(None,)*4
        if windows and not any(gaps) and not {'duplicate','invalid_candle'} & flags:
            diffs=sum(aggregate([rows[1][t+timedelta(minutes=j)] for j in range(5)])!=rows[5][t][:4]
                      for t in rows[5])
            if diffs:
                flags.add('native_rollup_disagreement')
        if day in references:
            daily,origin=references[day]
            output['daily_reference'].append((day,'nse','Nifty 50',*daily,datetime.fromisoformat(origin['received_utc']),
                                              origin['sha256'],origin['rights']))
            if diffs is not None:
                observed=aggregate([rows[1][t] for t in sorted(rows[1])])
                deltas=tuple(a-b for a,b in zip(observed,daily))
                if any(deltas[:3]):
                    flags.add('daily_ohl_disagreement')
        elif windows:
            flags.add('missing_daily_reference')
        input_times=[datetime.fromisoformat(r['received_utc']) for r in lineage.values()]
        if day in references:
            input_times.append(datetime.fromisoformat(references[day][1]['received_utc']))
        known_at=max(input_times) if input_times else None
        output['quality'].append((day,split(day),schedule['regime'],schedule['circular'],','.join(sorted(flags)),
                                  *counts,*gaps,diffs,*deltas,known_at,quality_status(flags)))
    return output


def checksum_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def sync_path(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def build(journal, *, reconstruct=False, sealed=False):
    receipts={}
    visible_receipts={}
    commitments={}
    outcomes={}
    visible_outcomes={}
    grouped=defaultdict(list)
    if any(key not in journal.allowed for key, in journal.conn.execute('SELECT DISTINCT job FROM attempts')):
        raise Stop('unexpected ledger job')
    for job in journal.allowed.values():
        scopes=job_scopes(job)
        if sealed not in scopes:
            continue
        mixed_probe=not sealed and len(scopes)>1
        key=probe_input(job) if mixed_probe else job.key
        receipt=journal.receipt(job)
        if receipt is not None:
            receipts[job.key]=receipt
            if mixed_probe:
                commitments[key]=digest(encoded(receipt))
            else:
                visible_receipts[key]=receipt
        outcomes[job.key]='stored' if receipt else journal.job_outcome(job)
        visible_outcomes[key]=outcomes[job.key]
        grouped[job.start.strftime('%Y-%m')].append(job)
    identity=dict(schema=SCHEMA,plan=journal.id,engine=duckdb.__version__,scope='sealed' if sealed else 'development_validation_probes',
                  receipts=visible_receipts,probe_commitments=commitments,outcomes=visible_outcomes)
    snapshot=digest(encoded(identity))
    custody=journal.sealed if sealed else journal.root
    folder=custody/'snapshots'
    folder.mkdir(exist_ok=True)
    sync_path(custody)
    final=folder/snapshot
    if final.exists():
        sync_path(folder)
        verify(journal,final)
        if not reconstruct:
            return final
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        stage=Path(scratch)/'snapshot'
        stage.mkdir()
        manifest=dict(identity=identity,parquet={},rows={name:0 for name in DDL})
        database=stage/'catalog.duckdb'
        with duckdb.connect(str(database),config={'threads':1}) as db:
            db.execute("SET TimeZone='UTC'")
            for name,ddl in DDL.items():
                db.execute(f'CREATE TABLE {name}({ddl})')
            for month,group in grouped.items():
                records=month_records(journal,group,receipts,outcomes,sealed=sealed)
                for name,rows in records.items():
                    if not rows:
                        continue
                    # Bind a typed table once per batch. Avoid pandas float conversion for nullable integer fields.
                    frame=pd.DataFrame(rows,dtype=object)
                    # Bind exact decimals as text; sampled pandas-object inference can
                    # otherwise infer a smaller scale than a later observation requires.
                    decimal_columns = {'bars':range(7,11),'daily_reference':range(3,7),'quality':range(14,18)}
                    for idx in decimal_columns[name]:
                        frame[idx]=pd.array([format(v,'f') if v is not None else None for v in frame[idx]],dtype='string')
                    if name=='bars':
                        for idx in (11,12):
                            frame[idx]=pd.array(frame[idx],dtype='Int64')
                    frame.columns=[f'c{i}' for i in range(len(frame.columns))]
                    db.register('incoming',frame)
                    db.execute(f'INSERT INTO {name} SELECT * FROM incoming')
                    db.unregister('incoming')
                    manifest['rows'][name]+=len(rows)
                lo=date.fromisoformat(month+'-01')
                period="session>=? AND session < ? + INTERVAL 1 MONTH"
                partitions=db.execute(f'SELECT DISTINCT split,quality_status FROM quality WHERE {period} ORDER BY 1,2',
                                      [lo,lo]).fetchall()
                for name in DDL:
                    table='quality q' if name=='quality' else f'quality q JOIN {name} USING(session)'
                    columns='q.*' if name=='quality' else f'{name}.*'
                    query=f'SELECT {columns} FROM {table} WHERE {period} AND q.split=? AND q.quality_status=?'
                    for partition,tier in partitions:
                        params=[lo,lo,partition,tier]
                        batch=db.sql(f"{query} ORDER BY {ORDER[name]}",params=params)
                        if not batch.limit(1).fetchone():
                            continue
                        rel=f'{name}/{partition}/{tier}/{month}.parquet'
                        path=stage/rel
                        path.parent.mkdir(parents=True,exist_ok=True)
                        batch.write_parquet(str(path),compression='zstd')
                        checksum=checksum_file(path)
                        pool=custody/'parquet-objects'/checksum
                        publish(pool,path.read_bytes())
                        path.unlink()
                        os.link(pool,path)
                        manifest['parquet'][rel]=checksum
            embargo_sql = ', '.join(f"DATE '{day.isoformat()}'" for day in sorted(EMBARGO))
            eligible_session = f'q.session NOT IN ({embargo_sql})'
            db.execute("CREATE VIEW accepted_bars AS SELECT b.*, q.split, q.inputs_received_utc FROM bars b JOIN quality q USING(session) "
                       f"WHERE q.flags='' AND q.split IN ('development','validation') AND {eligible_session}")
            db.execute("CREATE VIEW development_bars AS SELECT * FROM accepted_bars WHERE split='development'")
            db.execute("CREATE VIEW validation_bars AS SELECT * FROM accepted_bars WHERE split='validation'")
            for partition in (('sealed',) if sealed else ('development','validation','development_probe')):
                db.execute(f"""CREATE VIEW {partition}_unverified_bars AS SELECT b.*,q.split,q.inputs_received_utc
                    FROM bars b JOIN quality q USING(session) WHERE q.quality_status='unverified' AND q.split='{partition}'
                    AND {eligible_session}""")
            if sealed:
                db.execute("""CREATE VIEW sealed_bars AS SELECT b.*,q.split,q.inputs_received_utc
                    FROM bars b JOIN quality q USING(session) WHERE q.quality_status='accepted' AND q.split='sealed'""")
            db.execute('CREATE MACRO development_asof(t) AS TABLE SELECT * FROM development_bars '
                       'WHERE bar_end_utc<=t AND received_utc<=t AND inputs_received_utc<=t')
        sync_path(database)
        manifest['catalog_sha256']=checksum_file(database)
        publish(stage/'manifest.json',encoded(manifest))
        if final.exists():
            old=json.loads((final/'manifest.json').read_bytes())
            if (manifest['parquet'],manifest['rows'])!=(old['parquet'],old['rows']):
                raise Stop('reconstruction differs')
        else:
            # Parquet and manifest contents were fsynced by publish(). Persist
            # their directory entries before making the snapshot visible.
            for directory, _, _ in os.walk(stage, topdown=False):
                sync_path(directory)
            if manifest['parquet']:
                sync_path(custody/'parquet-objects')
                sync_path(custody)
            os.rename(stage,final)
            sync_path(folder)
    return final


def verify(journal, folder):
    manifest=json.loads((folder/'manifest.json').read_bytes())
    identity=manifest['identity']
    custody=journal.sealed if identity['scope']=='sealed' else journal.root
    if folder.parent!=custody/'snapshots':
        raise Stop('snapshot custody mismatch')
    if digest(encoded(identity))!=folder.name or identity['plan']!=journal.id or identity['schema']!=SCHEMA:
        raise Stop('snapshot identity mismatch')
    for key,r in identity['receipts'].items():
        job=journal.allowed[key]
        if journal.receipt(job)!=r:
            raise Stop('receipt changed')
        journal.raw(r)
    if identity['probe_commitments']:
        mixed={probe_input(job):job for job in journal.allowed.values() if len(job_scopes(job))>1}
        for key,commitment in identity['probe_commitments'].items():
            receipt=journal.receipt(mixed[key])
            if not receipt or digest(encoded(receipt))!=commitment:
                raise Stop('mixed-month probe lineage changed')
            journal.raw(receipt)
    if checksum_file(folder/'catalog.duckdb')!=manifest['catalog_sha256']:
        raise Stop('catalog checksum mismatch')
    actual={str(p.relative_to(folder)) for p in folder.rglob('*.parquet')}
    if actual!=set(manifest['parquet']):
        raise Stop('Parquet inventory mismatch')
    for rel,checksum in manifest['parquet'].items():
        if checksum_file(folder/rel)!=checksum:
            raise Stop('Parquet checksum mismatch')
