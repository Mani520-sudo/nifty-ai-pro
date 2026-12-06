"""Exact rational feature rehearsal, not a real-data or as-of model adapter."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from fractions import Fraction

VERSION = 'synthetic-retrospective-features-v1'
CLASS = 'SYNTHETIC_RETROSPECTIVE_ARCHIVE_V1'
NAMES = ('body_over_open', 'range_over_open', 'close_location',
         'previous_close_return', 'lookback_close_return',
         'close_over_mean_minus_one', 'close_over_window_high_minus_one',
         'close_over_window_low_minus_one')


@dataclass(frozen=True)
class FeatureRow:
    day: str
    opening: str
    decision_utc: str
    hypothetical_anchor_close_utc: str | None
    status: str
    dependencies: tuple
    values: tuple | None
    evidence_class: str = CLASS


@dataclass(frozen=True)
class FeatureFixture:
    manifest_sha256: str
    calendar_sha256: str
    registration_sha256: str
    payload_sha256: str
    retrieved_utc: str
    minutes: int
    delay_native_bars: int
    lookback: int
    rows: tuple
    names: tuple = NAMES
    version: str = VERSION
    evidence_class: str = CLASS
    historical_release_authenticated: bool = False
    real_training_authorized: bool = False


def _settings(lookback, delay):
    if type(lookback) is not int or not 2 <= lookback <= 75:
        raise ValueError('bounded integer lookback required')
    if type(delay) is not int or delay not in (0, 1, 2):
        raise ValueError('unsupported hypothetical delay')


def _stamp(t):
    return t.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _calculate(history):
    # Adapter has already checked positive coherent Decimal OHLC. Fraction
    # avoids Decimal context rounding, including near-equal large prices.
    h = tuple(tuple(map(Fraction, bar)) for bar in history)
    o, high, low, c = h[-1]
    mean = sum(x[3] for x in h) / len(h)
    return ((c-o)/o, (high-low)/o,
            (c-low)/(high-low) if high!=low else None,
            c/h[-2][3]-1, c/h[0][3]-1, c/mean-1,
            c/max(x[1] for x in h)-1, c/min(x[2] for x in h)-1)


def _window_features(day, opening, grid, prices, *, morning_open, morning_end,
                     lookback, delay):
    """Internal: one registered native window; prices indexed by close time.

    Scheduled decisions are close slots within (09:15,10:30] IST, not
    delayed bar arrivals. The anchor is exactly delay slots earlier, not
    the last observed bar. All lookback slots must exist in the same window.
    No future input, gap bridging, stale substitution or outcome generation.
    """
    _settings(lookback, delay)
    rows = []
    for i, decision in enumerate(grid):
        if not morning_open < decision <= morning_end:
            continue
        j = i-delay
        anchor = grid[j] if j>=0 else None
        deps = ()
        values = None
        if j<0:
            status = 'delay_warmup'
        elif anchor not in prices:
            status = 'missing_anchor'
        elif j+1<lookback:
            status = 'lookback_warmup'
        else:
            required = grid[j-lookback+1:j+1]
            if any(t not in prices for t in required):
                status = 'missing_history'
            else:
                status = 'ready'
                deps = tuple(map(_stamp,required))
                values = _calculate(tuple(prices[t] for t in required))
        rows.append(FeatureRow(day,opening,_stamp(decision),
                    None if anchor is None else _stamp(anchor),status,deps,values))
    return tuple(rows)


def build_fixture_features(manifest, payload, *, expected_registration_sha256,
                           expected_manifest_sha256, expected_calendar_sha256,
                           delay_native_bars, lookback):
    """Replay raw generated price bytes; never accept caller-made feature frames.

    This is a small exact-rational baseline family, not the approved 68-field
    synthetic feature stack, actual archive admission or a model matrix.
    The fixture-month denominator includes empty morning windows. Full-study
    absent/excluded months are accounted for by a separate future integration.
    """
    from retrospective_prices import parse_price_fixture
    from retrospective_contract import IST, _day, _utc, scheduled_windows

    _settings(lookback,delay_native_bars)
    p = parse_price_fixture(manifest,payload,
            expected_registration_sha256=expected_registration_sha256,
            expected_manifest_sha256=expected_manifest_sha256,
            expected_calendar_sha256=expected_calendar_sha256,
            delay_native_bars=delay_native_bars)
    by = {}
    for bar in p.bars:
        by.setdefault((bar.session_day,bar.window_open),{})[_utc(bar.close_utc)] = bar.ohlc
    rows = []
    for w in p.windows:
        day = _day(w.session_day)
        start = datetime.combine(day,datetime.min.time(),IST).replace(hour=9,minute=15)
        end = start.replace(hour=10,minute=30)
        grid = next(g for opening,_,g in scheduled_windows(day,p.minutes)
                    if opening==w.window_open)
        rows.extend(_window_features(w.session_day,w.window_open,grid,
                    by.get((w.session_day,w.window_open),{}),morning_open=start,
                    morning_end=end,lookback=lookback,delay=p.delay_native_bars))
    return FeatureFixture(p.manifest_sha256,p.calendar_sha256,p.registration_sha256,
                          p.payload_sha256,p.retrieved_utc,p.minutes,p.delay_native_bars,
                          lookback,tuple(rows))
