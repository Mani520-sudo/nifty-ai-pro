"""Fixed read-only routes and strict normalization for the local acquisition pilot."""
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from io import StringIO
import json
import re
from urllib.parse import quote, urlsplit
import xml.etree.ElementTree as ET

from pilot_budget import digest, encoded
from warehouse_plan import IST, Job, SEALED_START, START, calendar_day
from warehouse_store import counter, grid, ohlc

DATASETS = (
    'india_vix', 'membership', 'constituent', 'fixed_option', 'expired_option',
    'expired_future', 'oi_volume', 'greeks', 'historical_quotes', 'depth',
    'institutional_flows', 'global_indices', 'crude', 'gold', 'fx', 'rbi',
    'macro', 'historical_news', 'live_news', 'corporate_announcements', 'event_calendar',
    'contract_master', 'corporate_actions', 'sessions',
)
SUPPORTED = {'india_vix', 'constituent', 'expired_option', 'expired_future'}
ARCHIVES = {'macro': ('worldbank', ('FP.CPI.TOTL.ZG', 'NY.GDP.MKTP.KD.ZG')),
            'fx': ('fred', ('DEXINUS',)), 'crude': ('fred', ('DCOILBRENTEU',)),
            'global_indices': ('fred', ('SP500', 'NIKKEI225')),
            'gold': ('fred', ('GOLDAMGBD228NLBM',))}
FEEDS = {'historical_news': ('rbi', 'https://www.rbi.org.in/pressreleases_rss.xml'),
         'rbi': ('rbi', 'https://www.rbi.org.in/pressreleases_rss.xml'),
         'corporate_announcements': ('nse', 'https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml')}
SUPPORTED.update(ARCHIVES)
SUPPORTED.update(FEEDS)
SUPPORTED.add('contract_master')
NSE_ARCHIVES = {'institutional_flows', 'corporate_actions'}
SUPPORTED.update(NSE_ARCHIVES)


@dataclass(frozen=True)
class PilotJob:
    key: str
    source: str
    url: str
    day: date
    dataset: str
    instrument: str
    minutes: int


def make_job(spec):
    dataset = spec['dataset']
    day = date.fromisoformat(spec['day'])
    if dataset in NSE_ARCHIVES:
        if (set(spec) != {'dataset','day','archive_sha256'} or not START <= day < SEALED_START
                or not calendar_day(day)['windows'] or not re.fullmatch(r'[0-9a-f]{64}', spec['archive_sha256'])):
            raise ValueError('invalid dated NSE archive')
        stamp = day.strftime('%d-%m-%Y')
        route = ('fiidiiTradeReact' if dataset == 'institutional_flows' else
                 f'corporates-corporateActions?index=equities&from_date={stamp}&to_date={stamp}')
        return PilotJob(digest(encoded(spec)), 'nse', 'https://www.nseindia.com/api/'+route, day, dataset, dataset, 0)
    if dataset in FEEDS:
        if (set(spec) != {'dataset','day','archive_sha256'} or not START <= day < SEALED_START
                or not re.fullmatch(r'[0-9a-f]{64}', spec['archive_sha256'])):
            raise ValueError('invalid dated feed archive')
        source, url = FEEDS[dataset]
        return PilotJob(digest(encoded(spec)), source, url, day, dataset, source, 0)
    if dataset == 'contract_master':
        if (set(spec) != {'dataset','day','kind','archive_sha256'} or not START <= day < SEALED_START
                or spec['kind'] not in ('option','future') or not re.fullmatch(r'[0-9a-f]{64}', spec['archive_sha256'])):
            raise ValueError('invalid archived contract lookup')
        url = (f"https://api.upstox.com/v2/expired-instruments/{spec['kind']}/contract"
               f'?instrument_key=NSE_INDEX%7CNifty%2050&expiry_date={day}')
        return PilotJob(digest(encoded(spec)), 'upstox', url, day, dataset, spec['kind'], 0)
    if dataset in ARCHIVES:
        source, series = ARCHIVES[dataset]
        if (set(spec) != {'dataset','day','instrument','archive_sha256'}
                or not START <= day < SEALED_START or spec['day'] != str(day)
                or spec['instrument'] not in series or not re.fullmatch(r'[0-9a-f]{64}', spec['archive_sha256'])):
            raise ValueError('invalid public series archive')
        instrument = spec['instrument']
        if source == 'worldbank':
            if (day.month, day.day) != (12, 31):
                raise ValueError('annual observation needs year-end period label')
            url = (f'https://api.worldbank.org/v2/country/IND/indicator/{instrument}'
                   f'?source=2&date={day.year}&format=json&page=1&per_page=1')
        else:
            url = (f'https://api.stlouisfed.org/fred/series/observations?series_id={instrument}'
                   f'&observation_start={day}&observation_end={day}&realtime_start={day}'
                   f'&realtime_end={day}&file_type=json')
        return PilotJob(digest(encoded(spec)), source, url, day, dataset, instrument, 0)
    if dataset not in SUPPORTED or day >= SEALED_START or not calendar_day(day)['windows']:
        raise ValueError('unavailable adapter, sealed date or closed session')
    fields = {'dataset', 'day'}
    if dataset == 'india_vix':
        route = Job('nse', day, day, 0).url
        source, instrument, minutes = 'nse', 'India VIX', 0
    else:
        fields.update(('instrument', 'minutes', 'master_sha256'))
        source, instrument, minutes = 'upstox', spec['instrument'], spec['minutes']
        if (type(minutes) is not int or minutes not in (1, 5)
                or not re.fullmatch(r'[0-9a-f]{64}', spec['master_sha256'])):
            raise ValueError('invalid interval or dated master digest')
        key = quote(instrument, safe='')
        if dataset == 'constituent':
            if not re.fullmatch(r'NSE_EQ\|IN[A-Z0-9]{9}[0-9]', instrument):
                raise ValueError('expected dated ISIN instrument')
            path = f'v3/historical-candle/{key}/minutes/{minutes}'
        else:
            fields.update(('expiry', 'lot'))
            expiry = date.fromisoformat(spec['expiry'])
            if (expiry < day or type(spec['lot']) is not int or spec['lot'] < 1
                    or not re.fullmatch(r'NSE_FO\|[0-9]+\|(?:' + str(expiry) + '|' + expiry.strftime('%d-%m-%Y') + ')', instrument)):
                raise ValueError('invalid expired instrument identity')
            if dataset == 'expired_option':
                fields.update(('strike', 'side'))
                if (spec['side'] not in ('CE', 'PE') or not re.fullmatch(r'[0-9]{1,9}(\.[0-9]{1,6})?', spec['strike'])
                        or Decimal(spec['strike']) <= 0):
                    raise ValueError('invalid option terms')
            path = f'v2/expired-instruments/historical-candle/{key}/{minutes}minute'
        route = f'https://api.upstox.com/{path}/{day}/{day}'
    if set(spec) != fields or str(day) != spec['day']:
        raise ValueError('unexpected job fields or noncanonical date')
    return PilotJob(digest(encoded(spec)), source, route, day, dataset, instrument, minutes)


def verify_master(spec, body):
    """Bind the requested terms to evidence available by the session opening."""
    if digest(body) != spec['master_sha256']:
        raise ValueError('dated evidence checksum mismatch')
    record = json.loads(body)
    day = date.fromisoformat(spec['day'])
    first_open = calendar_day(day)['windows'][0][0]
    opening = datetime.fromisoformat(f'{day}T{first_open}').replace(tzinfo=IST)
    known = datetime.fromisoformat(record['first_known_utc'])
    fields = ('dataset', 'instrument', 'expiry', 'lot', 'side', 'strike')
    if (not isinstance(record['source_reference'], str) or not record['source_reference'].strip()
            or record['universe'] != 'NIFTY 50' or known.utcoffset() is None or known > opening
            or not date.fromisoformat(record['valid_from']) <= day <= date.fromisoformat(record['valid_through'])
            or any(record[k] != spec[k] for k in fields if k in spec)):
        raise ValueError('dated evidence does not establish requested instrument')


def decode_nse_activity(job, body):
    rows = json.loads(body, parse_float=Decimal)
    if not isinstance(rows, list) or not rows:
        raise ValueError('missing dated report')
    result = {}
    for row in rows:
        if job.dataset == 'institutional_flows':
            label = row['category'].strip().rstrip('*').strip()
            if (label in result or label not in ('FII/FPI','DII')
                    or row['date'] != job.day.strftime('%d-%b-%Y')):
                raise ValueError('mixed or ambiguous institutional report')
            buy, sell, net = [Decimal(str(row[k])) for k in ('buyValue','sellValue','netValue')]
            if (not all(n.is_finite() for n in (buy,sell,net)) or min(buy,sell)<0
                    or abs(buy-sell-net)>Decimal('0.02')):
                raise ValueError('institutional totals inconsistent')
            result[label] = dict(category=label, session=str(job.day), buy_crore=str(buy),
                                 sell_crore=str(sell), net_crore=str(net))
        else:
            isin, subject = row['isin'], row['subject'].strip()
            key = (isin, subject)
            if (not re.fullmatch(r'IN[A-Z0-9]{9}[0-9]', isin) or not subject or key in result
                    or row['exDate'] != job.day.strftime('%d-%b-%Y')):
                raise ValueError('ambiguous corporate action')
            result[key] = dict(isin=isin, subject=subject, ex_date=str(job.day))
    if job.dataset == 'institutional_flows' and len(result)!=2:
        raise ValueError('incomplete institutional categories')
    return [result[k] for k in sorted(result)]


def decode_rss(job, body):
    # Small UTF-8 RSS 2.0 extracts only. Never load entities or fetch item links.
    xml = body.decode('utf-8-sig')
    if '\x00' in xml or '<!DOCTYPE' in xml or '<!ENTITY' in xml:
        raise ValueError('unsupported feed declaration')
    try:
        channel = ET.fromstring(xml).find('channel')
    except ET.ParseError:
        raise ValueError('invalid feed') from None
    if channel is None:
        raise ValueError('missing RSS channel')
    items = {}
    for item in channel.findall('item'):
        stamp = parsedate_to_datetime(item.findtext('pubDate') or '')
        if stamp.utcoffset() is None or stamp.astimezone(IST).date() != job.day:
            raise ValueError('publication outside reviewed day')
        title = (item.findtext('title') or '').strip()
        link = item.findtext('link') or ''
        url = urlsplit(link)
        domain = 'rbi.org.in' if job.source == 'rbi' else 'nseindia.com'
        if (not title or len(title)>2048 or link in items or url.scheme!='https' or url.username
                or not (url.hostname == domain or (url.hostname or '').endswith('.'+domain))):
            raise ValueError('ambiguous or unsupported feed item')
        items[link] = dict(published_utc=stamp.astimezone(timezone.utc).isoformat(), title=title, link=link)
    if not items:
        raise ValueError('empty feed')
    return [items[k] for k in sorted(items)]


def decode_contracts(job, body):
    payload = json.loads(body, parse_float=Decimal)
    if payload['status'] != 'success' or not isinstance(payload['data'], list) or not payload['data']:
        raise ValueError('missing contract master')
    records = {}
    for row in payload['data']:
        key, kind = row['instrument_key'], row['instrument_type']
        if (key in records or not re.fullmatch(r'NSE_FO\|[0-9]+\|(?:' + str(job.day) + '|' + job.day.strftime('%d-%m-%Y') + ')', key)
                or row['underlying_key'] != 'NSE_INDEX|Nifty 50' or row['exchange'] != 'NSE'
                or row['expiry'] != str(job.day) or type(row['lot_size']) is not int or row['lot_size'] < 1
                or kind not in (('CE','PE') if job.instrument == 'option' else ('FUT',))
                or type(row['tick_size']) not in (Decimal,int) or not 0 < row['tick_size'] < 100000):
            raise ValueError('inconsistent contract terms')
        records[key] = dict(instrument=key, expiry=str(job.day), lot=row['lot_size'],
                            kind=kind, tick_size=str(row['tick_size']))
        if kind in ('CE','PE'):
            if type(row['strike_price']) not in (Decimal,int) or not 0 < row['strike_price'] < 10**9:
                raise ValueError('invalid contract strike')
            records[key]['strike'] = str(row['strike_price'])
    return [records[k] for k in sorted(records)]


def decode_wdi(job, body):
    meta, records = json.loads(body, parse_float=Decimal)
    row, = records
    if (int(meta['total']) != 1 or int(meta['pages']) != 1 or int(meta['page']) != 1
            or str(meta['sourceid']) != '2' or row['countryiso3code'] != 'IND'
            or row['indicator']['id'] != job.instrument or row['date'] != str(job.day.year)
            or type(row['value']) not in (int, Decimal) or not Decimal(row['value']).is_finite()):
        raise ValueError('missing or wrong WDI observation')
    return [dict(period=row['date'], value=str(row['value']))]


def decode_fred(job, body):
    payload = json.loads(body)
    row, = payload['observations']
    if (int(payload['count']) != 1 or int(payload['offset']) != 0
            or any(row[k] != str(job.day) for k in ('date','realtime_start','realtime_end'))
            or not isinstance(row['value'], str) or not Decimal(row['value']).is_finite()):
        raise ValueError('missing observation or wrong vintage')
    return [dict(period=row['date'], vintage=row['realtime_start'], value=row['value'])]


def decode_daily_index(job, body):
    report = list(csv.DictReader(StringIO(body.decode('utf-8-sig'))))
    if any(r['Index Date'] != job.day.strftime('%d-%m-%Y') for r in report):
        raise ValueError('mixed dates in daily file')
    rows = [r for r in report if r['Index Name'].strip().casefold() == 'india vix']
    if len(rows) != 1 or rows[0]['Index Date'] != job.day.strftime('%d-%m-%Y'):
        raise ValueError('missing or ambiguous daily observation')
    prices = ohlc([Decimal(rows[0][k]) for k in (
        'Open Index Value', 'High Index Value', 'Low Index Value', 'Closing Index Value')])
    return [dict(session=str(job.day), ohlc=list(map(str, prices)))]


def decode_candles(job, body):
    payload = json.loads(body, parse_float=Decimal)
    data = payload['data']
    if (payload['status'] != 'success' or not isinstance(data['candles'], list)
            or any(x.get('instrument_key', job.instrument) != job.instrument for x in (payload, data))):
        raise ValueError('wrong provider identity or candle schema')
    expected = grid(job.day, calendar_day(job.day)['windows'], job.minutes)
    parsed = {}
    for row in data['candles']:
        if (not isinstance(row, list) or len(row) not in (6, 7)
                or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:00\+05:30', row[0])):
            raise ValueError('invalid native candle')
        stamp = datetime.fromisoformat(row[0])
        if stamp in parsed or stamp not in expected:
            raise ValueError('duplicate or off-grid candle')
        if row[5] is None:
            raise ValueError('missing traded volume')
        opening = stamp.astimezone(timezone.utc)
        parsed[stamp] = dict(open_utc=opening.isoformat(),
                             close_utc=(opening + timedelta(minutes=job.minutes)).isoformat(),
                             ohlc=list(map(str, ohlc(row[1:5]))), volume=counter(row[5]),
                             oi=counter(row[6]) if len(row) == 7 else None)
    if parsed.keys() != expected:
        raise ValueError('incomplete session')
    return [parsed[t] for t in sorted(parsed)]

def normalize(job, body):
    """Decode the reviewed route into candidate observations for one period."""
    if job.dataset in NSE_ARCHIVES:
        return decode_nse_activity(job, body)
    if job.dataset in FEEDS:
        return decode_rss(job, body)
    if job.dataset == 'contract_master':
        return decode_contracts(job, body)
    decoder = {'upstox': decode_candles, 'nse': decode_daily_index,
               'worldbank': decode_wdi, 'fred': decode_fred}[job.source]
    return decoder(job, body)
