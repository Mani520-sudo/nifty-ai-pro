"""Inspect the single published NSE CM index session. Optional same-day broker comparison."""
import argparse
from datetime import date
from getpass import GetPassWarning, getpass
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import warnings
from zipfile import ZipFile

import pandas as pd

from acquire import Sample, acquire, candles, publish
from quality import OHLC, ZONE, aggregate_five, audit, compare, prices

DAY = date(2024, 4, 10)
DAY_TEXT = DAY.isoformat()
MEMBER = 'CM segment/CASH_Index_DDMMYYYY.txt'
HOLIDAYS = 'https://nsearchives.nseindia.com/content/circulars/CMTR59722.pdf'
HOURS = 'https://www.nseindia.com/static/market-data/market-timings'
STORE = Path('data/phase2a')


def schedule():
    return pd.DataFrame([
        [DAY_TEXT, '09:15', '15:30', 'open', HOURS],
        ['2024-04-11', '', '', 'closed', HOLIDAYS],
    ], columns=['date', 'open', 'close', 'status', 'source'])


def index_ticks(raw):
    with ZipFile(BytesIO(raw)) as archive:
        members = [m for m in archive.infolist() if m.filename == MEMBER]
        if len(members) != 1 or members[0].file_size > 2_000_000:
            raise ValueError('expected one bounded NSE index file')
        rows = archive.read(members[0]).splitlines()
    times, values = [], []
    for row in rows:
        if not re.fullmatch(rb'IXCASH20240410\d\d:\d\d:\d\d\d{16}', row):
            raise ValueError('unexpected IXCASH record, date or field width')
        times.append(row[14:22].decode('ascii'))
        values.append(int(row[22:30]))
    stamps = pd.to_datetime([DAY_TEXT+' '+t for t in times], format='%Y-%m-%d %H:%M:%S').tz_localize(ZONE)
    # This particular sample is one observation every second of one regular session.
    grid = pd.date_range(DAY_TEXT+' 09:15', periods=22_500, freq='s', tz=ZONE)
    if not stamps.equals(grid) or min(values) <= 0:
        raise ValueError('missing, duplicate, unordered, out-of-session or invalid index observation')
    return pd.Series(values, index=stamps, name='nifty50_hundredths')


def make_bars(ticks, minutes):
    # Bucket start inclusive, end exclusive. Only the end timestamp is actionable.
    return (ticks.resample(f'{minutes}min', closed='left', label='right').ohlc()
            .div(100).rename_axis('timestamp').reset_index())


def read_daily(raw):
    frame = pd.read_csv(BytesIO(raw))
    row = frame[(frame['Index Name'] == 'Nifty 50') & (frame['Index Date'] == '10-04-2024')]
    if len(row) != 1:
        raise ValueError('daily identity or date mismatch')
    fields = ['Open Index Value','High Index Value','Low Index Value','Closing Index Value']
    return prices(row[fields].set_axis(OHLC,axis=1)).iloc[0].to_dict()


def coverage(frame, minutes):
    return audit(frame, schedule(), DAY_TEXT, '2024-04-11', minutes)


def observed_daily(frame):
    return dict(open=frame.open.iloc[0], high=frame.high.max(), low=frame.low.min(),
                close=frame.close.iloc[-1])


def build_pilot(raw, daily):
    ticks = index_ticks(raw)
    one, five = make_bars(ticks, 1), make_bars(ticks, 5)
    rolled = aggregate_five(one, schedule(), DAY_TEXT, DAY_TEXT)
    official = read_daily(daily)
    observed = observed_daily(one)
    report = dict(session=DAY_TEXT, instrument='NSE NIFTY 50 cash index',
                  timezone=ZONE, label='close', tick_count=len(ticks),member=MEMBER,
                  first_tick=str(ticks.index[0]), last_tick=str(ticks.index[-1]),
                  minute_count=len(one), five_minute_count=len(five),
                  schedule_sources=[HOURS,HOLIDAYS], minute_quality=coverage(one,1),
                  five_minute_quality=coverage(five,5), five_minute_differences=compare(rolled,five),
                  sample_daily=observed, official_daily=official,
                  sample_minus_official={k:round(observed[k]-official[k],2) for k in OHLC})
    return one, five, report


def verified_object(store, receipt):
    digest = receipt['sha256']
    if not re.fullmatch('[0-9a-f]{64}',digest):
        raise ValueError('invalid object hash')
    raw = (store/'objects'/digest).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError('archived bytes failed checksum')
    return raw


def public_input(kind, download):
    receipts = []
    for path in sorted((STORE/'manifests').glob('*.json')):
        r = json.loads(path.read_text())
        req = r['request']
        if (r['status']=='stored' and req['provider']=='nse' and
                req['instrument']==kind and req['day']==DAY_TEXT):
            receipts.append(r)
    if not receipts:
        if not download:
            raise ValueError('missing archived source; use --fetch-public to acquire it')
        receipts.append(acquire(Sample('nse',kind,DAY), STORE))
    if len({r['sha256'] for r in receipts}) != 1:
        raise ValueError('multiple source revisions; reconcile before rebuilding')
    return receipts[0], verified_object(STORE,receipts[0])


def broker_comparison(one, five, official):
    results = {}
    frames = {}
    for minutes, reference in ((1,one),(5,five)):
        sample = Sample('upstox','NSE_INDEX|Nifty 50',DAY,minutes)
        receipt = acquire(sample, STORE)
        frame = candles(verified_object(STORE,receipt), sample)
        frames[minutes] = frame
        checks = coverage(frame,minutes)
        results[str(minutes)] = dict(receipt=receipt['id'], raw_sha256=receipt['sha256'],
                                     rows=receipt['rows'], first_close_ist=receipt['first'],
                                     last_close_ist=receipt['last'],
                                     quality=checks, differences=compare(reference,frame))
        if not any(checks[k] for k in ('missing','duplicates','unexpected','unordered','missing_sessions')):
            observed = observed_daily(frame)
            results[str(minutes)]['minus_official_daily'] = {k:round(observed[k]-official[k],2) for k in OHLC}
    checks = results['1']['quality']
    if not any(checks[k] for k in ('unexpected','duplicates','unordered','missing','missing_sessions')):
        results['broker_1m_vs_5m'] = compare(aggregate_five(frames[1], schedule(), DAY_TEXT, DAY_TEXT),frames[5])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch-public', action='store_true', help='download a missing NSE pilot source')
    parser.add_argument('--compare-upstox', action='store_true', help='fetch the two same-session index series')
    args = parser.parse_args()
    sample,raw = public_input('cm-index-sample',args.fetch_public)
    reference,daily = public_input('indices',args.fetch_public)
    one,five,report = build_pilot(raw,daily)
    report['inputs'] = {k:{field:r[field] for field in ('id','source','sha256')}
                        for k,r in [('index_sample',sample),('official_daily',reference)]}
    report['implementation_sha256'] = {f:sha256(Path(__file__).with_name(f).read_bytes()).hexdigest()
                                       for f in ('intraday_pilot.py','acquire.py','quality.py','requirements.lock')}
    output = STORE/'pilot'
    for minutes,frame in ((1,one),(5,five)):
        data = frame.to_csv(index=False).encode()
        digest = sha256(data).hexdigest()
        publish(output/f'{minutes}m-{digest}.csv',data)
        report[f'{minutes}m_sha256'] = digest
    if args.compare_upstox:
        prompt = not os.environ.get('UPSTOX_ACCESS_TOKEN')
        if prompt:
            if not sys.stdin.isatty():
                raise ValueError('use an interactive local terminal for the hidden token prompt')
            with warnings.catch_warnings():
                warnings.simplefilter('error', GetPassWarning)
                os.environ['UPSTOX_ACCESS_TOKEN'] = getpass('Upstox read-only Analytics Token (hidden): ')
        try:
            report['broker'] = broker_comparison(one,five,report['official_daily'])
        finally:
            if prompt:
                os.environ.pop('UPSTOX_ACCESS_TOKEN',None)
    encoded = json.dumps(report,indent=2,sort_keys=True).encode()
    path = output/f'audit-{sha256(encoded).hexdigest()}.json'
    publish(path,encoded)
    print(path)


if __name__ == '__main__':
    main()
