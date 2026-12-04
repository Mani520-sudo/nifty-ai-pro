"""Bounded read-only historical acquisition. Fixed HTTPS data endpoints only."""
import argparse
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

import pandas as pd
from quality import OHLC, ZONE, aware, prices

LIMIT = 10_000_000
NSE = 'https://archives.nseindia.com/'
PUBLIC = {
    'indices': 'content/indices/ind_close_all_{dmy}.csv',
    'derivatives': 'content/fo/BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip',
    'lot-circular': 'content/circulars/FAOP70616.pdf',
    'fo-calendar': 'content/circulars/FAOP65588.pdf',
    'cm-index-sample': 'web/sites/default/files/inline-files/Sample_CMsegment.zip',
    'order-trade-sample': 'web/sites/default/files/inline-files/Sample_FOsegment.zip',
}


@dataclass(frozen=True)
class Sample:
    provider: str
    instrument: str
    day: date
    minutes: int = 1
    segment: str = 'CASH'


class NSEArchive:
    def request(self, sample):
        if sample.instrument == 'cm-index-sample' and sample.day != date(2024, 4, 10):
            raise ValueError('published CM sample covers 2024-04-10 only')
        if sample.instrument == 'legacy-derivatives':
            month = sample.day.strftime('%b').upper()
            name = f'fo{sample.day.day:02}{month}{sample.day.year}bhav.csv.zip'
            path = f'content/historical/DERIVATIVES/{sample.day.year}/{month}/{name}'
        else:
            path = PUBLIC[sample.instrument].format(dmy=sample.day.strftime('%d%m%Y'),
                                                    ymd=sample.day.strftime('%Y%m%d'))
        return Request(NSE + path)


def bearer(env):
    token = os.environ.get(env)
    if not token:
        raise ValueError(f'configure {env} locally')
    return {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}


class Groww:
    def request(self, s):
        if not re.fullmatch(r'NSE-NIFTY(?:-[A-Za-z0-9.-]+)?', s.instrument):
            raise ValueError('expected Groww NIFTY symbol from dated instrument list')
        params = dict(exchange='NSE', segment=s.segment, groww_symbol=s.instrument,
                      start_time=f'{s.day} 09:00:00', end_time=f'{s.day} 23:59:59',
                      candle_interval=f'{s.minutes}minute')
        return Request('https://api.groww.in/v1/historical/candles?' + urlencode(params),
                       headers={**bearer('GROWW_ACCESS_TOKEN'), 'X-API-VERSION':'1.0'})


class Upstox:
    def request(self, s, *, token=None):
        key = quote(s.instrument, safe='')
        if s.instrument == 'NSE_INDEX|Nifty 50':
            route = f'v3/historical-candle/{key}/minutes/{s.minutes}'
        elif re.fullmatch(r'NSE_FO\|[A-Za-z0-9._|-]+', s.instrument):
            route = f'v2/expired-instruments/historical-candle/{key}/{s.minutes}minute'
        else:
            raise ValueError('expected NIFTY index or expired contract key')
        headers = bearer('UPSTOX_ACCESS_TOKEN') if token is None else {
            'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}
        return Request(f'https://api.upstox.com/{route}/{s.day}/{s.day}',
                       headers={**headers, 'User-Agent': 'NIFTY-AI-PRO/1.1'})


class DhanRolling:
    """Descriptor is the verified NIFTY underlying security ID, series and relative strike."""
    def request(self, s):
        match = re.fullmatch(r'(\d+):(WEEK|MONTH):([0123]):(ATM(?:[+-](?:10|[1-9]))?):(CALL|PUT)',s.instrument)
        if not match:
            raise ValueError('expected underlying-id:WEEK|MONTH:expiry-code:ATM-offset:CALL|PUT')
        security, series, code, strike, side = match.groups()
        token = os.environ.get('DHAN_ACCESS_TOKEN')
        if not token:
            raise ValueError('configure DHAN_ACCESS_TOKEN locally')
        body = dict(securityId=int(security),exchangeSegment='NSE_FNO',instrument='OPTIDX',
                    expiryFlag=series,expiryCode=int(code),strike=strike,drvOptionType=side,
                    requiredData=['open','high','low','close','iv','volume','strike','oi','spot'],
                    fromDate=str(s.day),toDate=str(s.day+timedelta(days=1)),interval=s.minutes)
        return Request('https://api.dhan.co/v2/charts/rollingoption',data=json.dumps(body).encode(),
                       headers={'access-token':token,'Content-Type':'application/json'})


ADAPTERS = {'nse': NSEArchive(), 'dhan': DhanRolling(), 'groww': Groww(), 'upstox': Upstox()}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(req, opener=None, sleep=time.sleep):
    opener = opener or build_opener(NoRedirect())
    for attempt in range(3):
        delay = 2**attempt
        try:
            with opener.open(req, timeout=25) as response:
                body = response.read(LIMIT+1)
            if not body or len(body) > LIMIT:
                raise ValueError('empty or oversized response')
            return body
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise ValueError(f'HTTP {exc.code}') from None
            retry = exc.headers.get('Retry-After')
            if retry:
                delay = (int(retry) if retry.isdecimal() else
                         (parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds())
                if delay > 60:
                    raise ValueError('defer until provider retry window expires')
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise ValueError('network unavailable') from None
        sleep(max(0, delay))
    raise AssertionError('unreachable')


def publish(path, data):
    """Publish complete content once. Hard link prevents concurrent replacement."""
    path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
        os.chmod(temp.name, 0o400)
        try:
            os.link(temp.name, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ValueError('immutable object conflict')


def candles(raw, sample, groww_boundary=None, groww_zone=None):
    payload = json.loads(raw)
    groww = sample.provider == 'groww'
    if str(payload.get('status')).lower() != 'success':
        raise ValueError('provider did not report success')
    rows = payload['payload' if groww else 'data']['candles']
    if groww and (groww_boundary not in ('open','close') or groww_zone != ZONE):
        raise ValueError('verify Groww timezone and boundary before normalization')
    records = []
    for row in rows:
        stamp = pd.Timestamp(row[0])
        if stamp.tzinfo is None and groww:
            stamp = stamp.tz_localize(groww_zone)
        stamp = aware(stamp)
        if not groww or groww_boundary == 'open':
            stamp += pd.Timedelta(sample.minutes,unit='min')
        if stamp.date() != sample.day:
            raise ValueError('outside requested session')
        if len(row) not in (6,7):
            raise ValueError('unexpected candle schema')
        records.append((stamp,*row[1:6],row[6] if len(row)==7 else None))
    frame = pd.DataFrame(records,columns=['timestamp',*OHLC,'volume','open_interest'])
    frame[OHLC] = prices(frame)
    if frame.timestamp.duplicated().any():
        raise ValueError('duplicate candle')
    if not (frame.timestamp.is_monotonic_decreasing or frame.timestamp.is_monotonic_increasing):
        raise ValueError('unordered provider series')
    return frame.sort_values('timestamp')


def acquire(sample, store, *, imported=None, groww_boundary=None, groww_zone=None):
    if sample.minutes not in (1,5) or sample.segment not in ('CASH','FNO'):
        raise ValueError('invalid interval or segment')
    if sample.day >= pd.Timestamp.now(tz=ZONE).date():
        raise ValueError('only past dates accepted')
    request = ADAPTERS[sample.provider].request(sample)
    record = {'id':uuid4().hex,'request':asdict(sample),'source':request.full_url,
              'time_utc':datetime.now(timezone.utc).isoformat(),'method':request.get_method(),
              'transport':'local import' if imported else 'HTTPS',
              'boundary':groww_boundary, 'source_zone':groww_zone}
    if request.data:
        record['query'] = json.loads(request.data)
    if sample.provider == 'nse':
        record['request']['minutes'] = None
        record['request']['segment'] = None
    try:
        if imported and sample.provider != 'nse':
            raise ValueError('local import only supports published archive files')
        if imported:
            with imported.open('rb') as stream:
                raw = stream.read(LIMIT+1)
        else:
            raw = fetch(request)
        if not 0 < len(raw) <= LIMIT:
            raise ValueError('sample size out of bounds')
        for name in ('Authorization','Access-token'):
            secret = request.get_header(name,'').removeprefix('Bearer ')
            if secret and secret.encode() in raw:
                raise ValueError('response contains credential material')
        digest = sha256(raw).hexdigest()
        publish(store/'objects'/digest,raw)
        record.update(sha256=digest, bytes=len(raw))
        if sample.provider == 'dhan':
            side = 'ce' if sample.instrument.endswith(':CALL') else 'pe'
            fields = json.loads(raw)['data'][side]
            required = [*OHLC,'volume','strike','oi','iv','spot','timestamp']
            frame = pd.DataFrame({k:fields[k] for k in required})
            frame['timestamp'] = pd.to_datetime(frame.timestamp,unit='s',utc=True).dt.tz_convert(ZONE)
            prices(frame)
            if frame.timestamp.duplicated().any() or not frame.timestamp.dt.date.eq(sample.day).all():
                raise ValueError('duplicate or outside requested day')
            record.update(series='rolling relative strike',rows=len(frame),first=str(frame.timestamp.min()),
                          last=str(frame.timestamp.max()),boundary='unverified')
        elif sample.provider != 'nse':
            frame = candles(raw, sample, groww_boundary, groww_zone)
            record.update(rows=len(frame),first=str(frame.timestamp.min()),last=str(frame.timestamp.max()))
            normalized = frame.to_csv(index=False).encode()
            record['normalized_sha256'] = sha256(normalized).hexdigest()
            if sample.provider == 'upstox':
                record.update(boundary='open', normalized_boundary='close', normalized_zone=ZONE)
            publish(store/'candles'/record['id'],normalized)
        elif sample.instrument == 'indices':
            from io import BytesIO
            from datetime import datetime as dt
            df = pd.read_csv(BytesIO(raw))
            nifty = df[df['Index Name']=='Nifty 50']
            if len(nifty)!=1 or dt.strptime(nifty.iloc[0]['Index Date'],'%d-%m-%Y').date()!=sample.day:
                raise ValueError('unexpected index report')
            values = nifty[['Open Index Value','High Index Value','Low Index Value','Closing Index Value']]
            prices(values.set_axis(OHLC, axis=1))
            record.update(rows=len(df),first=str(sample.day),last=str(sample.day))
        elif sample.instrument in ('fo-calendar','lot-circular'):
            if not raw.startswith(b'%PDF-'):
                raise ValueError('expected PDF')
        elif not raw.startswith(b'PK\x03\x04'):
            raise ValueError('expected ZIP archive')
        record['status'] = 'stored'
    except Exception as error:
        record.update(status='failed',error=type(error).__name__)
        raise
    finally:
        publish(store/'manifests'/f"{record['id']}.json",
                json.dumps(record,default=str,sort_keys=True,indent=2).encode())
        print(json.dumps({k:record[k] for k in ('id','status','provider') if k in record}
                         | {'provider':sample.provider}))
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider', choices=ADAPTERS)
    parser.add_argument('instrument')
    parser.add_argument('day', type=date.fromisoformat)
    parser.add_argument('--minutes',type=int,choices=[1,5],default=1)
    parser.add_argument('--segment',choices=['CASH','FNO'],default='CASH')
    parser.add_argument('--groww-boundary',choices=['open','close'])
    parser.add_argument('--groww-zone',choices=[ZONE])
    parser.add_argument('--import-nse-file',type=Path)
    args = parser.parse_args()
    acquire(Sample(args.provider,args.instrument,args.day,args.minutes,args.segment),
            Path('data/phase1'),imported=args.import_nse_file,
            groww_boundary=args.groww_boundary,groww_zone=args.groww_zone)
