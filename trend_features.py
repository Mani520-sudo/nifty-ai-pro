"""Experimental causal close-price indicators; not an admission or signal layer."""
from fractions import Fraction
from math import isfinite

import numpy as np
import pandas as pd

from candle_features import exact_price, price_kind
from warehouse_plan import IST

TREND_VERSION = 'contiguous-close-trend-v1'
OUTPUT = ('ema_fast', 'ema_slow', 'macd', 'macd_signal', 'macd_hist',
          'rsi', 'roc', 'efficiency_ratio')


def period(name, value):
    if type(value) is not int or value < 1:
        raise ValueError(f'{name} must be a positive Python integer')
    return value


def finite(value):
    if not isfinite(value):
        raise ValueError('indicator outside finite float64 range')
    return value


def smooth(values, n, numerator, denominator):
    """SMA seed, then exact rational smoothing; None denotes warmup."""
    out = [None] * len(values)
    if len(values) < n:
        return out
    alpha = Fraction(numerator, denominator)
    state = sum(values[:n], Fraction(0)) / n
    out[n-1] = state
    for i in range(n, len(values)):
        state += alpha * (values[i] - state)
        out[i] = state
    return out


def output_value(value):
    if value is None:
        return np.nan
    return finite(float(value))


def segment_indicators(c, fast, slow, signal, rsi_period, roc_period, efficiency_period,
                       *, endpoint_only=False):
    a = smooth(c, fast, 2, fast+1)
    b = smooth(c, slow, 2, slow+1)
    macd = [None] * len(c)
    sig = [None] * len(c)
    hist = [None] * len(c)
    start = slow-1
    for i in range(start, len(c)):
        macd[i] = a[i]-b[i]
    if start < len(c):
        sig[start:] = smooth(macd[start:], signal, 2, signal+1)
    for i in range(start+signal-1, len(c)):
        hist[i] = macd[i]-sig[i]

    zero = Fraction(0)
    changes = [c[i]-c[i-1] for i in range(1, len(c))]
    gains = smooth([max(v, zero) for v in changes], rsi_period, 1, rsi_period)
    losses = smooth([max(-v, zero) for v in changes], rsi_period, 1, rsi_period)
    rsi = [None] * len(c)
    for i in range(rsi_period, len(c)):
        g, l = gains[i-1], losses[i-1]
        # Only an exactly zero gain AND loss is neutral.
        rsi[i] = Fraction(50) if g+l == 0 else 100*g/(g+l)

    roc = [None] * len(c)
    for i in range(roc_period, len(c)):
        roc[i] = (c[i]-c[i-roc_period])/c[i-roc_period]
    efficiency = [None] * len(c)
    # Exact cumulative path lengths give an O(n) rolling denominator.
    path = [zero]
    for move in changes:
        path.append(path[-1]+abs(move))
    for i in range(efficiency_period, len(c)):
        length = path[i]-path[i-efficiency_period]
        efficiency[i] = (zero if length == 0 else
                         abs(c[i]-c[i-efficiency_period])/length)
    # Round only at the output boundary, not in recursive states.
    columns = (a, b, macd, sig, hist, rsi, roc, efficiency)
    if endpoint_only:
        columns = tuple(column[-1:] for column in columns)
    return (tuple(output_value(v) for v in row) for row in zip(*columns))


def trend(frame, *, minutes, fast, slow, signal, rsi_period, roc_period,
          efficiency_period, endpoint_only=False):
    """Row-aligned float64 indicators on explicitly timestamped close prices.

    Require positive finite prices exactly representable in binary64; use
    existing numeric dtype allowlist, reject lossy integer conversion.
    Use exact rational arithmetic on represented prices and exact period weights.
    Round each final feature to binary64; output rounding/underflow is possible.
    Reject results whose conversion cannot produce a finite float64.
    EMA uses SMA seed; MACD is fast minus slow in price units, signal is
    EMA of available MACD, histogram is their difference. RSI uses Wilder
    smoothing on gains/losses, flat=50. ROC is fractional return, not percent.
    Efficiency is absolute net move / sum of absolute close changes, flat=0;
    it describes path straightness, not direction or probability.

    Periods count bars; warmups are NaN. Reset all indicators at each local
    session boundary or nonnative timestamp step. Caller establishes completed
    bars, exchange calendar, source rights and point-in-time eligibility.
    No model integration, defaults, future observations or trading decisions.
    With explicit endpoint_only=True, validate the entire input as usual,
    then emit only the final row of the final contiguous segment (empty input
    stays empty). Historical exact states are retained, but unused historical
    outputs are not converted to float64. Overflow at the requested endpoint
    remains an error. Default False retains the full-table contract.
    """
    if type(endpoint_only) is not bool:
        raise ValueError('endpoint_only must be a Python bool')
    if type(minutes) is not int or minutes not in (1, 5):
        raise ValueError('minutes must be 1 or 5')
    for name, value in (('fast', fast), ('slow', slow), ('signal', signal),
                        ('rsi_period', rsi_period), ('roc_period', roc_period),
                        ('efficiency_period', efficiency_period)):
        period(name, value)
    if fast >= slow:
        raise ValueError('fast must be shorter than slow')
    if not frame.columns.is_unique or not {'timestamp', 'close'}.issubset(frame.columns):
        raise ValueError('missing or duplicate required columns')
    t = frame.timestamp
    if (not isinstance(t.dtype, pd.DatetimeTZDtype) or t.isna().any()
            or t.duplicated().any() or not t.is_monotonic_increasing):
        raise ValueError('timestamps must be ordered, unique, timezone-aware closes')
    local = t.dt.tz_convert(IST)
    kind = price_kind(frame.close.dtype)
    if frame.close.isna().any():
        raise ValueError('missing close price')
    c = []
    for value in frame.close:
        exact = exact_price(value, kind)
        x = float(exact)
        if not isfinite(x) or x <= 0 or x != exact:
            raise ValueError('close must be positive and exactly representable in float64')
        c.append(exact)
    # A positional partition avoids index alignment and supports repeated
    # input row labels. Compare actual close instants, not index labels.
    step = pd.Timedelta(minutes, unit='min')
    starts = [0]
    for i in range(1, len(local)):
        prev, curr = local.iloc[i-1], local.iloc[i]
        if prev.date() != curr.date() or curr-prev != step:
            starts.append(i)
    starts.append(len(c))
    rows = []
    try:
        segments = list(zip(starts, starts[1:]))
        if endpoint_only:
            segments = segments[-1:]
        for lo, hi in segments:
            rows.extend(segment_indicators(c[lo:hi], fast, slow, signal,
                                           rsi_period, roc_period, efficiency_period,
                                           endpoint_only=endpoint_only))
    except OverflowError as exc:
        raise ValueError('indicator outside finite float64 range') from exc
    index = frame.index[-1:] if endpoint_only else frame.index
    return pd.DataFrame(rows, columns=OUTPUT, index=index, dtype='float64')
