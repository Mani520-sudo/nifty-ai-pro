"""Dated NSE cash calendar, fixed research splits and independent warehouse request plan."""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from pilot_sessions import DEVELOPMENT_DATES, HOURS, INSTRUMENT

IST = ZoneInfo('Asia/Kolkata')
START = date(2022, 1, 1)
REVIEWED_THROUGH = date(2026, 12, 3)
CAS_START = date(2026, 8, 3)
BASE = 'https://nsearchives.nseindia.com/content/circulars/'
REGULAR = (('09:15', '15:30'),)
DR = (('09:15', '10:00'), ('11:30', '12:30'))
# Weekday closures in the annual Capital Market circulars. Amendments take precedence below.
ANNUAL = {
    2022: ('CMTR50560','0126 0301 0318 0414 0415 0503 0809 0815 0831 1005 1024 1026 1108'),
    2023: ('CMTR54757','0126 0307 0330 0404 0407 0414 0501 0628 0815 0919 1002 1024 1114 1127 1225'),
    2024: ('CMTR59722','0126 0308 0325 0329 0411 0417 0501 0617 0717 0815 1002 1101 1115 1225'),
    2025: ('CMTR65587','0226 0314 0331 0410 0414 0418 0501 0815 0827 1002 1021 1022 1105 1225'),
    2026: ('CMTR71775','0126 0303 0326 0331 0403 0414 0501 0528 0626 0914 1002 1020 1110 1124 1225'),
}
EXCEPTIONS = {
    '2022-10-24': ('CMTR54023', (('18:15','19:15'),)),
    '2023-06-28': ('CMTR57285', REGULAR), '2023-06-29': ('CMTR57285', ()),
    '2023-11-12': ('CMTR59124', (('18:15','19:15'),)),
    '2024-01-20': ('MSD60340', REGULAR), '2024-01-22': ('CMTR60338', ()),
    '2024-03-02': ('MSD60677', DR), '2024-05-18': ('MSD61893', DR),
    '2024-05-20': ('CMTR61518', ()), '2024-11-01': ('CMTR64628', (('18:00','19:00'),)),
    '2024-11-20': ('CMTR64960', ()), '2025-02-01': ('CMTR65729', REGULAR),
    '2025-10-21': ('CMTR70319', (('13:45','14:45'),)),
    '2026-01-15': ('CMTR72260', ()), '2026-02-01': ('CMTR72349', REGULAR),
    '2026-11-08': ('CMTR76941', (('14:20','15:30'),)),
}
RIGHTS = {
    'upstox': {'id':'upstox-private-v1', 'scope':'personal local history and research',
               'evidence':'https://upstox.com/developer/api-documentation/api-usage-policy/'},
    'nse': {'id':'nse-reference-v1', 'scope':'local independent reference only; archive-scale permission pending',
            'evidence':'https://www.nseindia.com/static/market-data/eod-historical-data-subscription'},
}
CAPS = dict(attempts=1800, response_bytes=192*1024**2, per_job_attempts=3,
            candle_response_bytes=3*1024**2, reference_response_bytes=128*1024)
SCHEMA = 2
VALIDATION_START = date(2025, 1, 1)
SEALED_START = date(2026, 1, 1)


def calendar_day(day):
    if not START <= day <= REVIEWED_THROUGH:
        raise ValueError('outside reviewed calendar')
    circular, holidays = ANNUAL[day.year]
    windows = () if day.weekday()>=5 or day.strftime('%m%d') in holidays.split() else REGULAR
    circular, windows = EXCEPTIONS.get(str(day), (circular, windows))
    return dict(date=str(day), windows=windows, circular=BASE+circular+'.pdf', timing_source=HOURS,
                regime='CAS-v1-index-series-unresolved' if day>=CAS_START else 'pre-CAS')


# The validation period is bounded by the development and evaluator-held periods.
# Reserve one scheduled session inside each edge, independent of observed coverage.
def validation_edges():
    left, right = VALIDATION_START, SEALED_START - timedelta(days=1)
    while not calendar_day(left)['windows']:
        left += timedelta(days=1)
    while not calendar_day(right)['windows']:
        right -= timedelta(days=1)
    return frozenset((left, right))


EMBARGO = validation_edges()


def latest_completed(instant):
    if instant.tzinfo is None:
        raise ValueError('as-of needs timezone')
    local = instant.astimezone(IST)
    day = min(local.date() - timedelta(days=1), REVIEWED_THROUGH)
    while day >= START:
        windows = calendar_day(day)['windows']
        if windows:
            return day
        day -= timedelta(days=1)
    raise ValueError('no completed session in scope')


def split(day):
    if day in DEVELOPMENT_DATES:
        return 'development_probe'
    if day < VALIDATION_START:
        return 'development'
    return 'validation' if day < SEALED_START else 'sealed'


@dataclass(frozen=True)
class Job:
    source: str
    start: date
    end: date
    minutes: int

    @property
    def key(self):
        return f'{self.source}_{self.start}_{self.end}_{self.minutes}'

    @property
    def url(self):
        if self.source=='nse' and self.minutes==0 and self.start==self.end:
            return 'https://archives.nseindia.com/content/indices/ind_close_all_'+self.start.strftime('%d%m%Y')+'.csv'
        if self.source=='upstox' and type(self.minutes) is int and self.minutes in (1,5):
            return ('https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/'
                    f'{self.minutes}/{self.end}/{self.start}')
        raise ValueError('unsupported job')


def job_splits(job):
    return {split(job.start+timedelta(days=i)) for i in range((job.end-job.start).days+1)}


def raw_split(job):
    # Monthly routes stay within one calendar year, but can contain a probe.
    partitions=job_splits(job)
    ordinary=partitions-{'development_probe'}
    return ordinary.pop() if ordinary else 'development_probe'


def jobs(start, end):
    if not START <= start <= end <= REVIEWED_THROUGH:
        raise ValueError('outside warehouse scope')
    first = start
    while first <= end:
        last = min(end, first.replace(day=monthrange(first.year,first.month)[1]))
        days = [first + timedelta(days=i) for i in range((last-first).days+1)]
        sessions = [day for day in days if calendar_day(day)['windows']]
        if sessions:
            for m in (1,5):
                yield Job('upstox',first,last,m)
            for day in sessions:
                yield Job('nse',day,day,0)
        first = last+timedelta(days=1)


def registration(start, end):
    return dict(schema=SCHEMA, instrument=INSTRUMENT, start=str(start), end=str(end),
                calendar=[calendar_day(start+timedelta(days=i)) for i in range((end-start).days+1)],
                caps=CAPS, rights=RIGHTS, intervals=[1,5], reviewed_on='2026-12-03',
                cas_methodology='https://nsearchives.nseindia.com/web/mediaattachment/2026-10/FAQs_on_Closing_Auction_Session_CAS_in_the_CM_and_changes_in_FO_Segment_ver3_20261023220345.pdf', split_policy={
                    'development_end':str(VALIDATION_START-timedelta(days=1)),
                    'validation_end':str(SEALED_START-timedelta(days=1)),
                    'sealed_from':str(SEALED_START),'embargo_sessions':sorted(map(str, EMBARGO)),
                    'inspected':sorted(map(str, DEVELOPMENT_DATES))},
                permanent_quality_flags={'2022-01-03':'prior daily OHL disagreement'},
                routes=[j.url for j in jobs(start,end)])
