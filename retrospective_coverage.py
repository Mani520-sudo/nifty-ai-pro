"""Synthetic full-development calendar accounting; not admission or fitting."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json

from warehouse_plan import calendar_day, split, EMBARGO
from retrospective_contract import (CLASS, IST, PROBES, FixtureManifest,
    _digest, _scope, _utc, fixture_clocks, manifest_digest, scheduled_windows)

VERSION = 'synthetic-retrospective-coverage-v1'
START = date(2022, 1, 1)
END = date(2024, 12, 31)


@dataclass(frozen=True)
class FixtureBatch:
    manifest: FixtureManifest
    payload: bytes
    expected_manifest_sha256: str


@dataclass(frozen=True)
class WindowCoverage:
    day: str
    opening: str
    closing: str
    status: str
    scheduled: int
    observed: int
    missing: int
    morning_closes: int
    morning_observed: int
    hypothetical_timely: int


@dataclass(frozen=True)
class StudyCoverage:
    calendar_sha256: str
    registration_sha256: str
    minutes: int
    delay_native_bars: int
    fixture_manifest_sha256s: tuple
    windows: tuple
    evidence_class: str = CLASS
    version: str = VERSION
    historical_release_authenticated: bool = False
    real_training_authorized: bool = False


def _days():
    return (START+timedelta(days=i) for i in range((END-START).days+1))


def _excluded(day):
    return (split(day) != 'development' or day in EMBARGO or
            any((day.year, day.month)==(p.year, p.month) for p in PROBES))


def calendar_digest():
    """Fingerprint registered calendar plus exclusion policy; not a signature."""
    rows = [(calendar_day(d), split(d), _excluded(d)) for d in _days()]
    return sha256(json.dumps([VERSION, rows], sort_keys=True,
                             separators=(',', ':')).encode('utf-8')).hexdigest()


def study_coverage(batches, *, minutes, delay_native_bars,
                   expected_calendar_sha256, expected_registration_sha256):
    """One cadence, full 2022-24 denominator, generated clocks only.

    All batch identities/scope checked before payload processing. Missing and
    excluded months remain in the calendar denominator. Morning closes count
    closes in (09:15,10:30], within the actual window. Hypothetical timely counts
    observed morning closes with assumed first-use no later than both the
    window close and 10:30. This is not a model opportunity or label count.
    No prices, feature construction, quality certification or real availability.
    """
    if (type(minutes) is not int or minutes not in (1, 5)
            or type(delay_native_bars) is not int or delay_native_bars not in (0, 1, 2)
            or type(batches) is not tuple or len(batches)>34):
        raise ValueError('bounded synthetic study required')
    identity = calendar_digest()
    if _digest(expected_calendar_sha256)!=identity:
        raise ValueError('calendar identity mismatch')
    reg = _digest(expected_registration_sha256)
    by_month = {}
    for batch in batches:
        if type(batch) is not FixtureBatch:
            raise ValueError('explicit fixture batch required')
        m = batch.manifest
        a, _, _ = _scope(m)
        key = (a.year, a.month)
        if (key in by_month or m.minutes!=minutes or m.registration_sha256!=reg
                or manifest_digest(m)!=_digest(batch.expected_manifest_sha256)):
            raise ValueError('duplicate or incompatible fixture identity')
        by_month[key] = batch
    clocks = {}
    for key, batch in sorted(by_month.items()):
        clocks[key] = {_utc(c.bar_close_utc): _utc(c.hypothetical_first_use_utc)
                       for c in fixture_clocks(batch.manifest, batch.payload,
                           expected_registration_sha256=reg,
                           expected_manifest_sha256=batch.expected_manifest_sha256,
                           delay_native_bars=delay_native_bars)}
    rows = []
    for day in _days():
        key = (day.year, day.month)
        supplied = clocks.get(key, {})
        morning_open = datetime.combine(day, datetime.min.time(), IST).replace(hour=9, minute=15)
        morning_end = morning_open.replace(hour=10, minute=30)
        for opening, closing, grid in scheduled_windows(day, minutes):
            observed = [t for t in grid if t in supplied]
            morning = [t for t in grid if morning_open < t <= morning_end]
            morning_observed = [t for t in morning if t in supplied]
            deadline = min(grid[-1], morning_end)
            timely = sum(supplied[t]<=deadline for t in morning_observed)
            status = ('excluded_scope' if _excluded(day) else
                      'absent_batch' if key not in by_month else
                      'empty_window' if not observed else
                      'complete_window' if len(observed)==len(grid) else 'partial_window')
            rows.append(WindowCoverage(str(day), opening, closing, status,
                        len(grid), len(observed), len(grid)-len(observed),
                        len(morning), len(morning_observed), timely))
    return StudyCoverage(identity, reg, minutes, delay_native_bars,
                         tuple(b.expected_manifest_sha256 for _, b in sorted(by_month.items())),
                         tuple(rows))
