"""Reproduce the Phase 1 NSE daily sample audit from archived responses."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from quality import prices, OHLC


def derivatives(raw, day, legacy):
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if len(members) != 1 or members[0].file_size > 30_000_000:
            raise ValueError('unexpected daily archive layout')
        with archive.open(members[0]) as stream:
            frame = pd.read_csv(stream,low_memory=False)
    columns = (['SYMBOL','INSTRUMENT','EXPIRY_DT','STRIKE_PR','OPTION_TYP','CONTRACTS','TIMESTAMP',
                'OPEN','HIGH','LOW','CLOSE','OPEN_INT'] if legacy else
               ['TckrSymb','FinInstrmTp','FininstrmActlXpryDt','StrkPric','OptnTp','TtlTradgVol','TradDt',
                'OpnPric','HghPric','LwPric','ClsPric','OpnIntrst'])
    names = ['symbol','kind','expiry','strike','side','volume','session',*OHLC,'oi']
    nifty = frame.loc[frame[columns[0]] == 'NIFTY',columns].copy()
    nifty.columns = names
    nifty['lot'] = None if legacy else frame.loc[nifty.index,'NewBrdLotQty']
    for field in ('session','expiry'):
        nifty[field] = pd.to_datetime(nifty[field],format='%d-%b-%Y' if legacy else '%Y-%m-%d').dt.date.astype(str)
    if nifty.empty or set(nifty.session) != {day}:
        raise ValueError('NIFTY daily coverage mismatch')
    return nifty


def audit_store(store):
    seen = set()
    for path in sorted((store/'manifests').glob('*.json')):
        record = json.loads(path.read_text())
        if record['status'] != 'stored' or record['request']['provider'] != 'nse':
            continue
        raw = (store/'objects'/record['sha256']).read_bytes()
        if sha256(raw).hexdigest()!=record['sha256']:
            raise ValueError('checksum mismatch')
        req = record['request']
        kind,day = req['instrument'],req['day']
        key = (kind,day,record['sha256'])
        if key in seen:
            continue
        seen.add(key)
        stats = dict(day=day,product=kind,sha256=record['sha256'],bytes=len(raw))
        if kind in ('derivatives','legacy-derivatives'):
            rows = derivatives(raw,day,kind.startswith('legacy'))
            traded = rows[rows.volume > 0]
            stats.update(rows=len(rows), zero_volume=int((rows.volume == 0).sum()),
                         duplicates=int(rows.duplicated(['kind','expiry','strike','side']).sum()),
                         traded_sides=traded.side.fillna('FUT').value_counts().to_dict(),
                         expired_before_session=int((rows.expiry < day).sum()),
                         lots_by_expiry={str(k):sorted(v.dropna().unique().tolist()) for k,v in rows.groupby('expiry').lot})
            valid = traded[OHLC]
            bad = ((valid <= 0).any(axis=1) | valid.isna().any(axis=1)
                   | valid.high.ne(valid.max(axis=1)) | valid.low.ne(valid.min(axis=1)))
            stats['traded_bad_ohlc'] = int(bad.sum())
        if kind == 'indices':
            rows = pd.read_csv(BytesIO(raw))
            nifty = rows.loc[rows['Index Name']=='Nifty 50']
            prices(nifty[['Open Index Value','High Index Value','Low Index Value','Closing Index Value']].set_axis(OHLC,axis=1))
            stats.update(index_rows=len(nifty),close=float(nifty['Closing Index Value'].iloc[0]))
        yield stats


if __name__ == '__main__':
    for item in audit_store(Path('data/phase1')):
        print(json.dumps(item,sort_keys=True))
