"""Synthetic-only archive boundary. No filesystem, market reader or fit API."""
from calendar import monthrange
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import re

from warehouse_plan import calendar_day, split, EMBARGO

CLASS = 'SYNTHETIC_RETROSPECTIVE_ARCHIVE_V1'
# Frozen ordinary-development probe dates from the proposed protocol's calendar.
PROBES = (date(2022, 1, 3), date(2024, 4, 10))
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class FixtureManifest:
    fixture_id: str
    start: str
    end: str
    minutes: int
    retrieved_utc: str
    registration_sha256: str
    payload_sha256: str
    evidence_class: str = CLASS


@dataclass(frozen=True)
class FixtureClock:
    fixture_manifest_sha256: str
    bar_close_utc: str
    retrieved_utc: str
    hypothetical_first_use_utc: str
    delay_native_bars: int
    evidence_class: str = CLASS
    historical_release_utc: None = None
    real_training_authorized: bool = False


def _digest(value):
    if type(value) is not str or not re.fullmatch(r'[0-9a-f]{64}', value):
        raise ValueError('canonical SHA-256 required')
    return value


def _day(value):
    if type(value) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value, re.ASCII):
        raise ValueError('canonical date required')
    return date.fromisoformat(value)


def _utc(value):
    if type(value) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', value, re.ASCII):
        raise ValueError('canonical whole-second UTC required')
    return datetime.fromisoformat(value[:-1] + '+00:00')


def _scope(m):
    if (type(m) is not FixtureManifest or m.evidence_class != CLASS
            or type(m.evidence_class) is not str
            or type(m.fixture_id) is not str
            or not re.fullmatch(r'synthetic:[a-z0-9_-]{1,64}', m.fixture_id)
            or type(m.minutes) is not int or m.minutes not in (1, 5)):
        raise ValueError('synthetic native fixture required')
    a, b = _day(m.start), _day(m.end)
    if (not date(2022, 1, 1) <= a <= b <= date(2024, 12, 31)
            or a.day != 1 or b != a.replace(day=monthrange(a.year, a.month)[1])
            or any(a <= d <= b for d in PROBES)):
        raise ValueError('outside ordinary development monthly scope')
    _digest(m.registration_sha256)
    _digest(m.payload_sha256)
    retrieval = _utc(m.retrieved_utc)
    if retrieval <= datetime.combine(b + timedelta(days=1), datetime.min.time(), IST):
        raise ValueError('retrieval must follow the complete fixture month')
    return a, b, retrieval


def manifest_digest(m):
    _scope(m)
    return sha256(json.dumps(asdict(m), sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True).encode('ascii')).hexdigest()


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError('duplicate JSON key')
        out[k] = v
    return out


def scheduled_windows(day, minutes):
    """Registered native close grids; calendar-only, including excluded days."""
    if (type(day) is not date or not date(2022, 1, 1) <= day <= date(2024, 12, 31)
            or type(minutes) is not int or minutes not in (1, 5)):
        raise ValueError('development calendar and native cadence required')
    result = []
    step = timedelta(minutes=minutes)
    for opening, closing in calendar_day(day)['windows']:
        a = datetime.fromisoformat(f'{day}T{opening}:00').replace(tzinfo=IST)
        b = datetime.fromisoformat(f'{day}T{closing}:00').replace(tzinfo=IST)
        if b <= a or (b-a) % step:
            raise ValueError('unsupported registered native window')
        grid = tuple((a+i*step).astimezone(timezone.utc)
                     for i in range(1, (b-a)//step+1))
        result.append((opening, closing, grid))
    return tuple(result)


def fixture_clocks(m, payload, *, expected_registration_sha256,
                   expected_manifest_sha256, delay_native_bars):
    """Verify generated clock-only JSON fixture, not a market data payload.

    Expected digests are synthetic trust inputs, not signed custody evidence.
    Scope/identity checked before payload processing. No price rows, calendar
    certification, admission authority, real availability or fitting. The
    clock list uses exact registered session close grids and whole-second UTC.
    Completeness is accounted for separately; gaps are not filled.
    """
    a, b, retrieval = _scope(m)
    identity = manifest_digest(m)
    if (_digest(expected_registration_sha256) != m.registration_sha256
            or _digest(expected_manifest_sha256) != identity):
        raise ValueError('fixture identity mismatch')
    if type(delay_native_bars) is not int or delay_native_bars not in (0, 1, 2):
        raise ValueError('unsupported hypothetical timing scenario')
    if type(payload) is not bytes or len(payload) > 1024 * 1024:
        raise ValueError('bounded in-memory fixture bytes required')
    if sha256(payload).hexdigest() != m.payload_sha256:
        raise ValueError('fixture payload digest mismatch')
    doc = json.loads(payload.decode('utf-8'), object_pairs_hook=_pairs)
    if (type(doc) is not dict or set(doc) != {'evidence_class', 'bar_closes_utc'}
            or doc['evidence_class'] != CLASS or type(doc['bar_closes_utc']) is not list
            or len(doc['bar_closes_utc']) > 12000):
        raise ValueError('clock-only synthetic payload required')
    allowed = {stamp for i in range((b-a).days+1)
               for day in (a+timedelta(days=i),)
               if split(day)=='development' and day not in EMBARGO
               for _, _, grid in scheduled_windows(day, m.minutes) for stamp in grid}
    previous = None
    result = []
    for stamp in doc['bar_closes_utc']:
        close = _utc(stamp)
        if (close not in allowed or close >= retrieval
                or (previous is not None and close <= previous)):
            raise ValueError('invalid fixture clock sequence')
        assumed = close + timedelta(minutes=m.minutes * delay_native_bars)
        result.append(FixtureClock(identity, stamp, m.retrieved_utc,
                      assumed.isoformat().replace('+00:00', 'Z'), delay_native_bars))
        previous = close
    return tuple(result)
