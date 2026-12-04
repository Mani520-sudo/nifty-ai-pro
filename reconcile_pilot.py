"""Replay the April 2024 comparison offline and print aggregate Markdown tables."""
import csv
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from quality import OHLC, ZONE, compare
from research import FEATURES, features

STORE = Path('data/phase2a')
DAY = '2024-04-10'
DIGEST = '1e8df9082b43c9effdf984007dd8445c84525c6ee4cf6c89d482c68f5a2e269d'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verified(path, digest):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == digest, f'hash mismatch: {path}')
    return raw


def cents(value):
    scaled = Decimal(value) * 100
    check(scaled == scaled.to_integral_value(), 'sub-hundredth input')
    return int(scaled)


def indexed(rows):
    return pd.DataFrame(rows, columns=['timestamp', *OHLC]).set_index('timestamp').sort_index()


def normalized(raw):
    records = csv.DictReader(StringIO(raw.decode()))
    return indexed([(pd.Timestamp(r['timestamp']).tz_convert(ZONE), *(cents(r[k]) for k in OHLC))
                    for r in records])


def roll(frame, minutes):
    return frame.resample(f'{minutes}min', label='right', closed='right').agg(
        dict(open='first', high='max', low='min', close='last'))


def load_inputs():
    audit = json.loads(verified(STORE/'pilot'/f'audit-{DIGEST}.json', DIGEST))
    public = {}
    for key, source in audit['inputs'].items():
        receipt = json.loads((STORE/'manifests'/(source['id']+'.json')).read_bytes())
        check(all(receipt[k] == source[k] for k in ('id','source','sha256')), 'NSE receipt mismatch')
        public[key] = verified(STORE/'objects'/source['sha256'], source['sha256'])
    daily = [r for r in csv.DictReader(StringIO(public['official_daily'].decode()))
             if r['Index Name'] == 'Nifty 50' and r['Index Date'] == '10-04-2024']
    check(len(daily)==1, 'daily reference identity')
    official = np.array([cents(daily[0][k]) for k in
                         ('Open Index Value','High Index Value','Low Index Value','Closing Index Value')])
    with ZipFile(BytesIO(public['index_sample'])) as z:
        lines = z.read(audit['member']).splitlines()
    seconds = pd.date_range(DAY+' 09:15', periods=22500, freq='s', tz=ZONE)
    check(len(lines)==len(seconds), 'second coverage')
    for line, t in zip(lines, seconds):
        check(len(line)==38 and line[:22]==t.strftime('IXCASH%Y%m%d%H:%M:%S').encode()
              and line[22:].isdigit(), 'unexpected IXCASH record')
    ticks = pd.Series([int(line[22:30]) for line in lines], index=seconds)
    sources = {}
    for minutes in (1,5):
        nse = ticks.resample(f'{minutes}min',label='right',closed='left').ohlc()
        key = audit[f'{minutes}m_sha256']
        cached = normalized(verified(STORE/'pilot'/f'{minutes}m-{key}.csv',key))
        check(nse.equals(cached),'NSE rebuild mismatch')
        b = audit['broker'][str(minutes)]
        r = json.loads((STORE/'manifests'/(b['receipt']+'.json')).read_bytes())
        check(r['status']=='stored' and r['id']==b['receipt'] and r['request']==dict(
            provider='upstox',instrument='NSE_INDEX|Nifty 50',day=DAY,minutes=minutes,segment='CASH')
            and r['sha256']==b['raw_sha256'], 'broker receipt mismatch')
        body = verified(STORE/'objects'/r['sha256'], r['sha256'])
        payload = json.loads(body,parse_float=Decimal)
        check(payload['status']=='success','unsuccessful raw response')
        rows = payload['data']['candles']
        check(all(len(row)==7 and row[5:]==[0,0] for row in rows),'unexpected volume/OI')
        interval = pd.Timedelta(minutes,unit='min')
        stamps = pd.DatetimeIndex([pd.Timestamp(row[0]).tz_convert(ZONE)+interval for row in rows])
        check(stamps[::-1].equals(nse.index),'source grid mismatch')
        up = indexed([(t,*(cents(v) for v in row[1:5])) for t,row in zip(stamps,rows)])
        normalized_bytes = verified(STORE/'candles'/r['id'],r['normalized_sha256'])
        check(up.equals(normalized(normalized_bytes)), 'Upstox normalized rebuild mismatch')
        for frame in (nse,up):
            check((frame>0).all().all() and frame.high.equals(frame.max(axis=1)) and
                  frame.low.equals(frame.min(axis=1)), 'OHLC bounds')
        flags = list(map(str,nse.index[nse.ne(up).any(axis=1)]))
        check(flags==b['differences'], 'audit flags disagree with integer reconstruction')
        check(flags==compare((nse/100).rename_axis('timestamp').reset_index(),
                             (up/100).rename_axis('timestamp').reset_index()),'comparator disagreement')
        sources[minutes] = nse,up
    for one,five in zip(sources[1],sources[5]):
        check(roll(one,5).equals(five),'within-source 1m rollup mismatch')
    return ticks,sources,official


def table(headers, rows):
    print('| '+' | '.join(headers)+' |')
    print('|'+'---|'*len(headers))
    for row in rows:
        print('| '+' | '.join(f'{x:.4f}' if isinstance(x,float) else str(x) for x in row)+' |')
    print()


def morning(frame):
    return frame.between_time('09:15','10:30', inclusive='right')


def feature_frame(frame, minutes, horizon, opening):
    data = (frame/100).rename_axis('timestamp').reset_index()
    data['session'] = data.timestamp.dt.date
    data.attrs['minutes'] = minutes
    return features(data,horizon,opening).set_index('timestamp')


def summarize():
    ticks,sources,official = load_inputs()
    fields, movement, patterns, timing, edge, fr, labels, daily = [],[],[],[],[],[],[],[]
    for m,(nse,up) in sources.items():
        for source,frame in [('NSE',nse),('Upstox',up)]:
            ohlc = np.array([frame.open.iloc[0],frame.high.max(),frame.low.min(),frame.close.iloc[-1]])
            daily.append([m,source,*(ohlc/100),*((ohlc-official)/100)])
        for period in ('full','morning'):
            a,b = (nse,up) if period=='full' else (morning(nse),morning(up))
            diff = b-a
            for field in OHLC:
                d = diff[field]/100
                ab = d.abs()
                fields.append([m,period,field,len(d),int((d==0).sum()),d.mean(),ab.mean(),
                               np.sqrt((d*d).mean()),*ab.quantile([.5,.95,.99]),ab.max(),
                               *(100*(diff[field].abs()<=bound).mean() for bound in (5,10,50,100,200,500))])
            ac,bc = a.close.pct_change().dropna()*10000,b.close.pct_change().dropna()*10000
            dr = bc-ac
            ra,rb = (a.high-a.low)/100,(b.high-b.low)/100
            da,db = np.sign(a.close-a.open),np.sign(b.close-b.open)
            movement.append([m,period,len(da),int((da==db).sum()),int((da*db<0).sum()),
                             int(((da==0)^(db==0)).sum()),len(dr),int((np.sign(ac)==np.sign(bc)).sum()),
                             dr.mean(),dr.abs().mean(),dr.abs().max(),ac.corr(bc),ra.mean(),rb.mean(),
                             (rb-ra).abs().mean()])
            patterns.append([m,period,*(int((diff.ne(0).sum(axis=1)==k).sum()) for k in range(5)),
                             int((b.high>a.high).sum()),int((b.high<a.high).sum()),int((b.low<a.low).sum()),
                             int((b.low>a.low).sum())])
        # Same interior decision times for every lag. Do not relabel source observations.
        x = up.close.to_numpy()[1:-1]
        for lag in (-1,0,1):
            y = nse.close.to_numpy()[1+lag:len(nse)-1+lag]
            timing.append([m,lag,len(x),np.mean(np.abs(x-y))/100])
        # Check endpoints against neighboring exchange seconds, excluding day edges.
        for field,seconds in [('open',0),('close',-1)]:
            base = up.index-pd.Timedelta(m,unit='min') if field=='open' else up.index
            base = base+pd.Timedelta(seconds,unit='s')
            base=base[1:-1]
            errs = []
            for lag in (-1,0,1):
                sample = ticks.loc[base+pd.Timedelta(lag,unit='s')].to_numpy()
                errs.append(np.mean(np.abs(up[field].to_numpy()[1:-1]-sample))/100)
            edge.append([m,field,len(base),*errs])
        for opening in (False,True):
            for horizon in (1,5,10,15,30):
                if horizon%m: continue
                a,b = [feature_frame(f,m,horizon//m,opening) for f in (nse,up)]
                check(a.index.equals(b.index),'unequal eligible label population')
                if horizon==m:
                    for name in (['range','body','minute'] if opening else FEATURES):
                        d=(b[name]-a[name])*(1 if name=='minute' else 10000)
                        fr.append([m,'opening' if opening else 'standard',name,len(d),int((d==0).sum()),
                                   d.mean(),d.abs().mean(),d.abs().max()])
                labels.append([m,'opening' if opening else 'standard',horizon,len(a),
                    int((a.target!=b.target).sum()),int((a.movement!=b.movement).sum()),
                    ((a.future_return-b.future_return).abs()*10000).mean()])
    print('### Price differences\n')
    table('min Window Field N Exact Signed MAE RMSE MedianAbs P95Abs P99Abs MaxAbs ≤0.05pt ≤0.10pt ≤0.50pt ≤1pt ≤2pt ≤5pt'.split(),fields)
    print('### Why rows were flagged\n')
    table('min Window Δ0 Δ1 Δ2 Δ3 Δ4 HigherHigh LowerHigh LowerLow HigherLow'.split(),patterns)
    print('### Direction, returns and range\n')
    table('min Window Bars SameDirection Opposite FlatMismatch Returns SameReturnSign SignedBP MAEbp MaxAbsBP ReturnCorr NSErange Uprange RangeMAE'.split(),movement)
    print('### Neighbor diagnostics\n')
    table(['min','NSE offset (bars)','Interior pairs','Close MAE (points)'],timing)
    table(['min','Endpoint','Interior pairs','−1 second MAE','Same second MAE','+1 second MAE'],edge)
    print('### Feature sensitivity\n')
    table('min Configuration Feature Eligible Exact MeanΔ MAE MaxAbs'.split(),fr)
    print('### Label sensitivity\n')
    table(['min','Configuration','Horizon (min)','Eligible','Binary changes','Three-way changes','Forward-return MAE (bp)'],labels)
    print('### Published daily reference\n')
    table('min Source O H L C ΔO ΔH ΔL ΔC'.split(),daily)


if __name__=='__main__':
    summarize()
