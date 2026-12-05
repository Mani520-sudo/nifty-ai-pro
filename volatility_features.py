"""Experimental causal volatility features; not a signal or admission layer."""
from decimal import (Context, Decimal, DivisionByZero, InvalidOperation,
                     Overflow, ROUND_HALF_EVEN, localcontext)
from fractions import Fraction
from math import isfinite, isqrt
import struct

import numpy as np
import pandas as pd

from candle_features import OHLC, exact_price, price_kind
from trend_features import period, smooth
from warehouse_plan import IST

VOLATILITY_VERSION = 'contiguous-volatility-v1'
OUTPUT = ('true_range', 'atr', 'atr_fraction', 'realized_volatility',
          'bb_middle', 'bb_std', 'bb_upper', 'bb_lower', 'bb_width_fraction',
          'volatility_ratio')


def decimal_value(value):
    return Decimal(value.numerator) / Decimal(value.denominator)


# Positive finite binary64 encodings are monotonically ordered.
MAX_BITS = 0x7fefffffffffffff
# Midpoint between the maximum finite value and the next unbounded
# binary64-significand value. A tie rounds to overflow.
OVERFLOW_BOUNDARY = Fraction(2**1024 - 2**970)


def from_bits(bits):
    return struct.unpack('>d', struct.pack('>Q', bits))[0]


def to_bits(value):
    return struct.unpack('>Q', struct.pack('>d', value))[0]


def compare_surd(offset, sign, radicand, target):
    """Exact sign of offset + sign*sqrt(radicand) - target."""
    delta = target-offset
    if sign == 1:
        if delta < 0:
            return 1
        square = delta*delta
        return (radicand > square)-(radicand < square)
    if delta > 0:
        return -1
    square = delta*delta
    return (square > radicand)-(square < radicand)


def round_surd(offset, sign, radicand):
    """Round a rational plus/minus a square root to binary64, ties to even.

    Decimal supplies only a candidate. Exact comparisons decide the result,
    including overflow and subnormal midpoints. A bounded bit search is the
    fallback if the candidate is not inside its exact rounding interval.
    """
    # Rational roots need no Decimal approximation at all.
    n, d = isqrt(radicand.numerator), isqrt(radicand.denominator)
    if n*n == radicand.numerator and d*d == radicand.denominator:
        return emit(offset+sign*Fraction(n, d))

    negative = compare_surd(offset, sign, radicand, Fraction(0)) < 0
    if negative:
        offset, sign = -offset, -sign

    def compare(target):
        return compare_surd(offset, sign, radicand, target)

    if compare(OVERFLOW_BOUNDARY) >= 0:
        raise ValueError('volatility feature outside finite float64 range')

    approximate = abs(float(decimal_value(offset)+sign*decimal_value(radicand).sqrt()))
    bits = min(MAX_BITS, to_bits(approximate))
    candidate = Fraction.from_float(from_bits(bits))
    lower_ok = True
    if bits:
        lower_mid = (Fraction.from_float(from_bits(bits-1))+candidate)/2
        relation = compare(lower_mid)
        lower_ok = relation > 0 or (relation == 0 and bits % 2 == 0)
    upper_ok = True
    if bits < MAX_BITS:
        upper_mid = (candidate+Fraction.from_float(from_bits(bits+1)))/2
        relation = compare(upper_mid)
        upper_ok = relation < 0 or (relation == 0 and bits % 2 == 0)
    if not (lower_ok and upper_ok):
        lo, hi = 0, MAX_BITS
        while lo < hi:
            mid = (lo+hi+1)//2
            if compare(Fraction.from_float(from_bits(mid))) >= 0:
                lo = mid
            else:
                hi = mid-1
        bits = lo
        if bits < MAX_BITS:
            boundary = (Fraction.from_float(from_bits(bits))+
                        Fraction.from_float(from_bits(bits+1)))/2
            relation = compare(boundary)
            if relation > 0 or (relation == 0 and bits % 2):
                bits += 1
    result = from_bits(bits)
    return -result if negative else result


def sqrt_value(value):
    return round_surd(Fraction(0), 1, value)


def emit(value):
    if value is None:
        return np.nan
    result = float(value)
    if not isfinite(result):
        raise ValueError('volatility feature outside finite float64 range')
    return result


def cumulative(values):
    out = [Fraction(0)]
    for value in values:
        out.append(out[-1] + value)
    return out


def segment(rows, atr_period, realized_period, band_period, multiplier,
            *, endpoint_only=False):
    closes = [row[3] for row in rows]
    tr = []
    for i, (_, h, l, _) in enumerate(rows):
        # Do not manufacture an overnight or missing-bar gap return.
        tr.append(h-l if i == 0 else max(h-l, abs(h-closes[i-1]),
                                          abs(l-closes[i-1])))
    atr = smooth(tr, atr_period, 1, atr_period)
    squared_returns = [((b-a)/a)**2 for a, b in zip(closes, closes[1:])]
    rp = cumulative(squared_returns)
    cp = cumulative(closes)
    sq = cumulative(c*c for c in closes)
    positions = range(max(0,len(closes)-1),len(closes)) if endpoint_only else range(len(closes))
    for i in positions:
        close = closes[i]
        realized = ratio = None
        if i >= realized_period:
            current = rp[i]-rp[i-realized_period]
            realized = sqrt_value(current)
            if i >= 2*realized_period:
                previous = rp[i-realized_period]-rp[i-2*realized_period]
                if previous != 0:
                    ratio = sqrt_value(current/previous)

        mean = sd = upper = lower = width = None
        if i+1 >= band_period:
            start = i+1-band_period
            mean = (cp[i+1]-cp[start])/band_period
            variance = (sq[i+1]-sq[start])/band_period-mean*mean
            sd = sqrt_value(variance)
            spread_sq = multiplier*multiplier*variance
            upper = round_surd(mean, 1, spread_sq)
            lower = round_surd(mean, -1, spread_sq)
            width = sqrt_value(4*spread_sq/(mean*mean))
        yield tuple(emit(v) for v in (
            tr[i], atr[i], None if atr[i] is None else atr[i]/close,
            realized, mean, sd, upper, lower, width, ratio))


def volatility(frame, *, minutes, atr_period, realized_period,
               band_period, band_multiplier, endpoint_only=False):
    """Compute row-aligned features from completed OHLC bars.

    Periods count bars. First true range in a contiguous local-date segment
    is high-low; subsequent ranges include previous close. ATR uses Wilder
    smoothing with an SMA seed. atr_fraction is ATR / current close.
    Realized volatility is sqrt(sum of squared simple close returns), not
    centered, annualized or a forecast. Its ratio compares the current
    return window with the immediately preceding nonoverlapping equal window.
    An exactly zero previous window makes the ratio undefined (NaN).
    Bollinger bands use population variance (ddof=0), explicit positive
    multiplier and width (upper-lower)/mean; negative lower bands are valid.

    Prices and rational intermediates retain represented numeric precision.
    Square roots and bands use exact rational midpoint comparisons for
    binary64 rounding; a private Decimal context supplies candidate values
    only. Final underflow (including signed zero) is possible. Nonfinite
    output rejects the input. Warmups are NaN. All windows reset at a gap
    or local-date boundary. Caller establishes rights, completed-bar and
    exchange-calendar admission; no future prices, default trading settings,
    model integration or trading decisions. Explicit endpoint_only=True
    validates the entire frame but emits only the last row of its final
    contiguous segment, with exact historical states and no rounding of
    unused historical outputs. Empty input remains empty. Default False
    retains full-table behavior, including overflow of requested old rows.
    """
    if type(endpoint_only) is not bool:
        raise ValueError('endpoint_only must be a Python bool')
    if type(minutes) is not int or minutes not in (1, 5):
        raise ValueError('minutes must be 1 or 5')
    for name, value in (('atr_period', atr_period),
                        ('realized_period', realized_period),
                        ('band_period', band_period)):
        period(name, value)
    if type(band_multiplier) not in (int, float) or band_multiplier <= 0:
        raise ValueError('band_multiplier must be positive and finite')
    try:
        if not isfinite(float(band_multiplier)):
            raise ValueError('band_multiplier must be positive and finite')
    except OverflowError as exc:
        raise ValueError('band_multiplier must be positive and finite') from exc
    multiplier = Fraction(band_multiplier)

    if not frame.columns.is_unique or not {'timestamp', *OHLC}.issubset(frame.columns):
        raise ValueError('missing or duplicate required columns')
    t = frame.timestamp
    if (not isinstance(t.dtype, pd.DatetimeTZDtype) or t.isna().any()
            or t.duplicated().any() or not t.is_monotonic_increasing):
        raise ValueError('timestamps must be ordered, unique, timezone-aware closes')
    local = t.dt.tz_convert(IST)
    columns = [frame[c] for c in OHLC]
    kinds = [price_kind(c.dtype) for c in columns]
    if any(c.isna().any() for c in columns):
        raise ValueError('missing OHLC price')
    rows = []
    for row in zip(*columns):
        o, h, l, c = (exact_price(v, k) for v, k in zip(row, kinds))
        if not (0 < l <= min(o, c) <= max(o, c) <= h):
            raise ValueError('invalid OHLC price or bounds')
        rows.append((o, h, l, c))

    starts = [0]
    step = pd.Timedelta(minutes, unit='min')
    for i in range(1, len(local)):
        prev, curr = local.iloc[i-1], local.iloc[i]
        if prev.date() != curr.date() or curr-prev != step:
            starts.append(i)
    starts.append(len(rows))
    output = []
    try:
        # Do not depend on a caller's Decimal precision or rounding mode.
        with localcontext(Context(prec=80, rounding=ROUND_HALF_EVEN,
                                  Emin=-999999, Emax=999999, capitals=1,
                                  clamp=0, flags=[],
                                  traps=[InvalidOperation, DivisionByZero, Overflow])):
            segments = list(zip(starts, starts[1:]))
            if endpoint_only:
                segments = segments[-1:]
            for lo, hi in segments:
                output.extend(segment(rows[lo:hi], atr_period, realized_period,
                                      band_period, multiplier, endpoint_only=endpoint_only))
    except OverflowError as exc:
        raise ValueError('volatility feature outside finite float64 range') from exc
    index = frame.index[-1:] if endpoint_only else frame.index
    return pd.DataFrame(output, columns=OUTPUT, index=index, dtype='float64')
