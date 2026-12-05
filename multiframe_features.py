"""Experimental session-aligned multi-timeframe descriptors, not admission."""
from fractions import Fraction
from math import isfinite

import numpy as np
import pandas as pd

from candle_features import OHLC, exact_price, price_kind
from trend_features import period
from warehouse_plan import IST, calendar_day

MULTIFRAME_VERSION = 'registered-close-multiframe-v1'
FRAMES = (1, 5, 15, 30)
FIELDS = ('bar_close', 'open', 'high', 'low', 'close', 'net_return', 'direction')
OUTPUT = tuple(f'm{m}_{field}' for m in FRAMES for field in FIELDS)+(
    'agreement_state',)


def times(frame, name, zone=IST):
    s = frame[name]
    if not isinstance(s.dtype, pd.DatetimeTZDtype) or s.isna().any():
        raise ValueError(f'{name} must be timezone-aware and nonmissing')
    return s.dt.tz_convert(zone)


def emit(x):
    if x is None:
        return np.nan
    try:
        v = float(x)
    except OverflowError as exc:
        raise ValueError('multiframe output outside finite float64 range') from exc
    if not isfinite(v):
        raise ValueError('multiframe output outside finite float64 range')
    return v


def multiframe(frame, *, minutes, lookback, decision_delay_seconds, decisions=None):
    """One aligned output row per observed native close.

    Native input is one instrument and one cadence (1 or 5 minutes).
    Required timestamp is the actual bar CLOSE, available_at is the time
    its supplied OHLC version became available. Both are timezone-aware.
    At native close t, the decision cutoff is t + explicit nonnegative
    integer seconds. Never use a bar closing after t, even if the cutoff
    is later. A source version with available_at > cutoff is unavailable.

    Each registered exchange trading window is an independent origin.
    Use only full target-width bins ending at or before t, with exactly
    every native constituent, available by the cutoff. Never bridge a
    window/date, synthesize missing constituents, use partial final bins,
    or substitute an older bin if the latest scheduled full bin is absent.
    The latest full bin can be reused until the next full bin is due,
    including a trailing partial window. A late version can become usable
    at a subsequent decision. The 1-minute axis is always missing for
    native 5-minute inputs. No finer prices inferred from coarse bars.

    Net return compares closes lookback target bins apart and requires
    every intervening bin including endpoints to be complete at cutoff.
    Direction is up/down/flat by exact price difference. Agreement requires
    every supported axis ready: all equal => all_up/all_down/all_flat,
    opposing up/down => conflict, otherwise mixed. Unsupported axes do
    not count. No predictive interpretation or default thresholds.

    OHLC and return arithmetic uses exact represented prices; float64
    outputs round once, possibly underflow, and reject overflow. States
    are nullable strings; bar_close is the selected complete bin's IST
    close or NaT. Warmups are missing. Registered unresolved CAS windows
    are rejected rather than assumed complete. Caller must establish
    single-instrument lineage, version availability, source rights and
    admission; this is not a market data reader or live decision engine.
    No input mutation or existing feature-schema changes.
    Optional explicit decisions is a DataFrame with bar_close and cutoff,
    ordered unique native closes (including absent source bars), aware times,
    and close <= cutoff < close + native step. In this mode pass None for
    decision_delay_seconds. Output aligns to decision rows, not source rows.
    The default observed-close API and its delay semantics remain unchanged.
    """
    if type(minutes) is not int or minutes not in (1, 5):
        raise ValueError('minutes must be 1 or 5')
    period('lookback', lookback)
    if decisions is None:
        if type(decision_delay_seconds) is not int or decision_delay_seconds < 0:
            raise ValueError('decision delay must be nonnegative integer seconds')
        try:
            delay = pd.Timedelta(seconds=decision_delay_seconds)
        except (OverflowError, ValueError) as exc:
            raise ValueError('decision delay outside supported range') from exc
    elif decision_delay_seconds is not None:
        raise ValueError('explicit cutoffs and fixed delay are mutually exclusive')
    if not frame.columns.is_unique or not {
            'timestamp', 'available_at', *OHLC}.issubset(frame.columns):
        raise ValueError('missing or duplicate required columns')
    t = times(frame, 'timestamp')
    a = times(frame, 'available_at', 'UTC')
    if t.duplicated().any() or not t.is_monotonic_increasing:
        raise ValueError('timestamps must be ordered and unique')
    if (a < t).any():
        raise ValueError('available_at precedes bar close')
    columns = [frame[c] for c in OHLC]
    kinds = [price_kind(c.dtype) for c in columns]
    if any(c.isna().any() for c in columns):
        raise ValueError('missing OHLC price')
    rows = []
    for row in zip(*columns):
        o,h,l,c = (exact_price(v,k) for v,k in zip(row,kinds))
        if not (0 < l <= min(o,c) <= max(o,c) <= h):
            raise ValueError('invalid OHLC price or bounds')
        rows.append((o,h,l,c))

    # Establish registered window origin and native grid by local date.
    grids = {}
    step = pd.Timedelta(minutes=minutes)

    def origin_for(stamp):
        day = stamp.date()
        if day not in grids:
            schedule = calendar_day(day)
            if schedule['regime'] != 'pre-CAS':
                raise ValueError('unresolved registered session regime')
            grid = {}
            for start,end in schedule['windows']:
                opening = pd.Timestamp(f'{day} {start}', tz=IST)
                closing = pd.Timestamp(f'{day} {end}', tz=IST)
                for close in pd.date_range(opening+step, closing, freq=step):
                    if close in grid:
                        raise ValueError('overlapping registered windows')
                    grid[close] = opening
            grids[day] = grid
        if stamp not in grids[day]:
            raise ValueError('native close outside registered grid')
        return grids[day][stamp]

    # Validate every source location, including still-future rows.
    locations = [origin_for(stamp) for stamp in t]
    if decisions is None:
        decision_times = t
        cutoffs = None
        index = frame.index
    else:
        if (not isinstance(decisions,pd.DataFrame) or not decisions.columns.is_unique
                or set(decisions.columns)!={'bar_close','cutoff'}):
            raise ValueError('invalid explicit decision columns')
        decision_times = times(decisions,'bar_close')
        cutoffs = times(decisions,'cutoff','UTC')
        if decision_times.duplicated().any() or not decision_times.is_monotonic_increasing:
            raise ValueError('explicit decisions must be ordered and unique')
        for stamp,cutoff in zip(decision_times,cutoffs):
            if not stamp<=cutoff<stamp+step:
                raise ValueError('explicit cutoff outside native interval')
        locations = [origin_for(stamp) for stamp in decision_times]
        index = decisions.index

    # Mapping can include later rows but each lookup is explicitly bounded
    # by the current native close. Availability is tested at each decision.
    source = {stamp:(row,available) for stamp,row,available in zip(t,rows,a)}
    supported = tuple(m for m in FRAMES if m >= minutes)
    data = {name:[] for name in OUTPUT}

    def bin_at(end, width, origin, decision, limit):
        if end > limit or end-pd.Timedelta(minutes=width) < origin:
            return None
        count = width//minutes
        values = []
        for j in range(count):
            stamp = end-(count-1-j)*step
            item = source.get(stamp)
            if item is None or item[1] > decision:
                return None
            values.append(item[0])
        return (values[0][0],max(v[1] for v in values),
                min(v[2] for v in values),values[-1][3])

    for i,(stamp,origin) in enumerate(zip(decision_times,locations)):
        if cutoffs is None:
            try:
                # Cutoff is an absolute instant, not a local wall-clock value.
                decision = stamp.tz_convert('UTC').as_unit('ns')+delay
            except (OverflowError, ValueError) as exc:
                raise ValueError('decision cutoff outside supported range') from exc
        else:
            decision = cutoffs.iloc[i]
        directions = []
        for width in FRAMES:
            bar = end = ret = direction = None
            if width in supported:
                duration = pd.Timedelta(minutes=width)
                bins = (stamp-origin)//duration
                if bins:
                    candidate = origin+bins*duration
                    bar = bin_at(candidate,width,origin,decision,stamp)
                    if bar is not None:
                        end = candidate
                        # Check length before multiplying by a huge period.
                        if bins > lookback:
                            earlier = None
                            for j in range(1,lookback+1):
                                earlier = bin_at(end-j*duration,width,origin,
                                                 decision,stamp)
                                if earlier is None:
                                    break
                            if earlier is not None:
                                delta = bar[3]-earlier[3]
                                ret = (delta/earlier[3])
                                direction = ('up' if delta > 0 else
                                             'down' if delta < 0 else 'flat')
                directions.append(direction)
            prefix = f'm{width}_'
            data[prefix+'bar_close'].append(end)
            for j,field in enumerate(OHLC):
                data[prefix+field].append(emit(None if bar is None else bar[j]))
            data[prefix+'net_return'].append(emit(ret))
            data[prefix+'direction'].append(direction)
        agreement = None
        if all(d is not None for d in directions):
            unique = set(directions)
            if len(unique) == 1:
                agreement = 'all_'+directions[0]
            elif {'up','down'}.issubset(unique):
                agreement = 'conflict'
            else:
                agreement = 'mixed'
        data['agreement_state'].append(agreement)

    out = pd.DataFrame(index=index)
    for name,values in data.items():
        if name.endswith('_bar_close'):
            out[name] = pd.array(values,dtype=pd.DatetimeTZDtype(unit='ns',tz=IST))
        elif name.endswith('_direction') or name == 'agreement_state':
            out[name] = pd.array(values,dtype='string[python]')
        else:
            out[name] = np.asarray(values,dtype='float64')
    return out
