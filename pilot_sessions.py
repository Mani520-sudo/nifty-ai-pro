"""Preregistered private development sessions. Calendar decisions reviewed 2026-12-03."""
from datetime import date

INSTRUMENT = 'NSE_INDEX|Nifty 50'
# Date -> NSE Capital Market (equities) holiday circular. All four have regular hours.
SESSIONS = {
    '2022-01-03': 'https://archives.nseindia.com/content/circulars/CMTR50560.pdf',
    '2025-12-30': 'https://nsearchives.nseindia.com/content/circulars/CMTR65587.pdf',
    '2026-01-06': 'https://nsearchives.nseindia.com/content/circulars/CMTR71775.pdf',
    '2026-12-02': 'https://nsearchives.nseindia.com/content/circulars/CMTR71775.pdf',
}
DEVELOPMENT_DATES = frozenset(map(date.fromisoformat, (*SESSIONS, '2024-04-10')))
HOURS = 'https://www.nseindia.com/resources/exchange-communication-holidays'
CAS_RULE = 'https://nsearchives.nseindia.com/web/mediaattachment/2026-11/FAQs_for_CM_and_FO_FOR_CAS_2.0_20261109152618.pdf'


def schedule_row(day):
    calendar = SESSIONS[day]
    if date.fromisoformat(day).weekday() >= 5:
        raise ValueError('unexpected weekend in fixed regular-session schedule')
    return dict(date=day, open='09:15', close='15:30', status='open',
                source=calendar, timing_source=HOURS, timezone='Asia/Kolkata')
