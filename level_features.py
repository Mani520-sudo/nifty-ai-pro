"""Experimental causal prior-range descriptors; not trading signals."""
from collections import deque
from datetime import datetime, timedelta, timezone
from math import isfinite

import numpy as np
import pandas as pd

from candle_features import OHLC, exact_price, price_kind
from trend_features import period
from warehouse_plan import IST

LEVEL_VERSION = 'contiguous-prior-range-v1'
NUMERIC = ('prior_support', 'prior_resistance', 'support_distance',
           'resistance_distance', 'channel_position')
FLAGS = ('support_touched', 'resistance_touched')
OUTPUT = NUMERIC + FLAGS + ('close_state',)


def emit(value):
    if value is None:
        return np.nan
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError('level output outside finite float64 range') from exc
    if not isfinite(result):
        raise ValueError('level output outside finite float64 range')
    return result


def levels(frame, *, minutes, lookback):
    """Describe current closed candle relative to a prior contiguous range.

    For current bar i, support=min(low[i-L:i]), resistance=max(high[i-L:i]).
    The current bar is excluded. A date change in IST or a nonnative step
    resets the history; the first L bars of each segment are warmup.
    UTC and IST civil datetime conversion must fit Python's years 1–9999.
    Distances are (close-support)/support and (resistance-close)/resistance,
    signed fractional distances; channel_position=(close-support)/(resistance-support)
    is unbounded outside the channel and missing if its width is exactly zero.
    Touch flags mean low <= level <= high (inclusive). A jump entirely over a
    level does not count as a touch. close_state is below_support, above_resistance,
    at_both, at_support, at_resistance, or inside, using exact comparisons.
    Warmup flags and state are nullable; numeric outputs are float64, with
    one rounding at emission and explicit overflow rejection. Direction and
    touch remain exact even when displayed levels round to the same float.
    No centered pivots, price forecasts, fitted thresholds, calendar admission,
    or order decisions. Caller supplies one instrument, completed and admitted
    point-in-time OHLC versions; the helper does not establish actual availability
    or session validity. The input is validated in full before computing values.
    """
    if type(minutes) is not int or minutes not in (1, 5):
        raise ValueError('minutes must be 1 or 5')
    period('lookback', lookback)
    if not frame.columns.is_unique or not {'timestamp', *OHLC}.issubset(frame.columns):
        raise ValueError('missing or duplicate required columns')
    t = frame['timestamp']
    if (not isinstance(t.dtype, pd.DatetimeTZDtype) or t.isna().any()
            or t.duplicated().any() or not t.is_monotonic_increasing):
        raise ValueError('timestamps must be ordered, unique, timezone-aware closes')
    # Underlying ticks are UTC regardless of the displayed source timezone.
    # Floor to whole seconds only for civil-date extraction; preserve ticks
    # at their original resolution for cadence comparisons.
    ticks_per_second = {'s':1, 'ms':1000, 'us':1000000, 'ns':1000000000}[t.dtype.unit]
    ticks = [int(v) for v in t.array.asi8]
    epoch = datetime(1970,1,1,tzinfo=timezone.utc)
    try:
        days = [(epoch+timedelta(seconds=v//ticks_per_second)).astimezone(IST).date()
                for v in ticks]
    except (OverflowError, ValueError) as exc:
        raise ValueError('timestamp outside supported civil datetime range') from exc
    columns = [frame[c] for c in OHLC]
    kinds = [price_kind(c.dtype) for c in columns]
    if any(c.isna().any() for c in columns):
        raise ValueError('missing OHLC price')
    prices = []
    for row in zip(*columns):
        o,h,l,c = (exact_price(v,k) for v,k in zip(row,kinds))
        if not (0 < l <= min(o,c) <= max(o,c) <= h):
            raise ValueError('invalid OHLC price or bounds')
        prices.append((h,l,c))

    # Monotone queues retain exact extrema, newest equal value wins.
    highs, lows = deque(), deque()
    data = {name: [] for name in OUTPUT}
    step = minutes*60*ticks_per_second
    start = 0
    for i,(stamp,day,(h,l,c)) in enumerate(zip(ticks,days,prices)):
        if i and (day!=days[i-1] or stamp-ticks[i-1]!=step):
            highs.clear()
            lows.clear()
            start = i
        while highs and highs[0][0] < i-lookback:
            highs.popleft()
        while lows and lows[0][0] < i-lookback:
            lows.popleft()
        if i-start < lookback:
            values = (None,)*len(OUTPUT)
        else:
            s,r = lows[0][1], highs[0][1]
            state = ('below_support' if c<s else 'above_resistance' if c>r
                     else 'at_both' if c==s==r else 'at_support' if c==s
                     else 'at_resistance' if c==r else 'inside')
            values = (s,r,(c-s)/s,(r-c)/r,
                      None if r==s else (c-s)/(r-s),
                      l<=s<=h,l<=r<=h,state)
        for name,value in zip(OUTPUT,values):
            data[name].append(emit(value) if name in NUMERIC else value)
        while highs and highs[-1][1] <= h:
            highs.pop()
        while lows and lows[-1][1] >= l:
            lows.pop()
        highs.append((i,h))
        lows.append((i,l))

    out = pd.DataFrame(index=frame.index)
    for name in NUMERIC:
        out[name] = np.asarray(data[name],dtype='float64')
    for name in FLAGS:
        out[name] = pd.array(data[name],dtype='boolean')
    out['close_state'] = pd.array(data['close_state'],dtype='string[python]')
    return out
