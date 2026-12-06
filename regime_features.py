"""Experimental causal close-path regime descriptors, not trading signals."""
from fractions import Fraction
from math import isfinite

import numpy as np
import pandas as pd

from candle_features import exact_price, price_kind
from trend_features import period
from warehouse_plan import IST

REGIME_VERSION = 'contiguous-close-regime-v1'
NUMERIC = ('net_return', 'signed_efficiency', 'volatility_energy_contrast',
           'shock_energy_contrast')
STATES = ('trend_state', 'volatility_state', 'shock_state')
OUTPUT = NUMERIC + STATES


def threshold(name, value, *, minimum, maximum=None, strict=False):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {name}')
    try:
        valid = isfinite(float(value))
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f'invalid {name}')
    x = Fraction(value)
    if x < minimum or (strict and x == minimum) or (
            maximum is not None and x > maximum):
        raise ValueError(f'invalid {name}')
    return x


def contrast(current, previous):
    """Bounded relative energy difference; no information if both zero."""
    total = current+previous
    return None if total == 0 else (current-previous)/total


def output_value(value):
    if value is None:
        return np.nan
    result = float(value)
    if not isfinite(result):
        raise ValueError('regime feature outside finite float64 range')
    return result


def segment(closes, trend_period, volatility_period, shock_period,
            sideways_max, trend_min, chop_max, efficiency_min,
            contraction, expansion, shock_multiple, *, endpoint_only=False):
    zero = Fraction(0)
    # Prefix absolute price path is exact; return energy uses exact windows
    # rather than retaining all earlier denominators in a cumulative sum.
    moves = [b-a for a,b in zip(closes, closes[1:])]
    returns = [move/a for move,a in zip(moves, closes)]
    energy = [r*r for r in returns]
    path = [zero]
    for move in moves:
        path.append(path[-1]+abs(move))
    positions = range(max(0,len(closes)-1),len(closes)) if endpoint_only else range(len(closes))
    for i in positions:
        close = closes[i]
        net = signed = vc = sc = None
        trend_state = volatility_state = shock_state = None
        if i >= trend_period:
            delta = close-closes[i-trend_period]
            net = delta/closes[i-trend_period]
            length = path[i]-path[i-trend_period]
            signed = zero if length == 0 else delta/length
            if length == 0:
                trend_state = 'flat'
            elif abs(net) >= trend_min and abs(signed) >= efficiency_min:
                trend_state = 'up' if delta > 0 else 'down'
            elif abs(signed) <= chop_max:
                trend_state = 'sideways' if abs(net) <= sideways_max else 'choppy'
            else:
                trend_state = 'mixed'

        if i >= 2*volatility_period:
            current = sum(energy[i-volatility_period:i], zero)
            previous = sum(energy[i-2*volatility_period:i-volatility_period], zero)
            vc = contrast(current, previous)
            if previous == 0:
                volatility_state = 'flat' if current == 0 else 'expansion_from_zero'
            elif current <= contraction*contraction*previous:
                volatility_state = 'contraction'
            elif current >= expansion*expansion*previous:
                volatility_state = 'expansion'
            else:
                volatility_state = 'stable'

        if i >= shock_period+1:
            # Exclude the current return from the baseline mean square.
            current = energy[i-1]
            previous = sum(energy[i-1-shock_period:i-1], zero)/shock_period
            sc = contrast(current, previous)
            direction = 'up' if returns[i-1] > 0 else 'down'
            if previous == 0:
                shock_state = 'flat' if current == 0 else direction+'_from_zero'
            elif current >= shock_multiple*shock_multiple*previous:
                shock_state = direction
            else:
                shock_state = 'ordinary'
        yield (tuple(output_value(x) for x in (net,signed,vc,sc)),
               (trend_state,volatility_state,shock_state))


def regimes(frame, *, minutes, trend_period, volatility_period, shock_period,
            sideways_max, trend_min, chop_max, efficiency_min,
            contraction, expansion, shock_multiple, endpoint_only=False):
    """Row-aligned experimental descriptors from completed close prices.

    Periods count native bars (returns require one extra close). Trend uses
    signed fractional net return and signed net price change / absolute path.
    A flat path is distinct from a moving but sideways path. Up/down require
    both minimum net magnitude and minimum path efficiency. Low efficiency
    is sideways below the sideways magnitude threshold, otherwise choppy;
    other nonflat paths are mixed. All boundaries are inclusive as specified.
    Require 0 <= sideways_max < trend_min and 0 <= chop_max < efficiency_min
    <= 1. No default thresholds, training or profitability assumption.

    Volatility compares equal adjacent nonoverlapping windows of squared
    simple returns. Contraction/expansion thresholds are ratios of root
    energies, 0 < contraction < 1 < expansion. Shock compares the current
    absolute return with shock_multiple (>1) times the RMS of the preceding
    shock_period returns, excluding the current one. Zero baseline and
    zero/zero are distinct states. Energy contrasts (a-b)/(a+b) are bounded
    in [-1,1], missing when both energies are zero. No square-root rounding
    or rounded threshold decision. States are independent, not probabilities.

    Exact arithmetic on represented numeric prices and thresholds; final
    numeric outputs are float64, with possible final underflow and rejection
    of overflow. State strings use pandas nullable string dtype; warmup is
    missing, not an ordinary/flat label. Reset at gaps and IST date changes.
    Caller establishes source rights, exchange calendar and completed-bar
    availability. No integration, live decision or retrospective labeling.
    Explicit endpoint_only=True validates the whole input, then emits only
    the last row of its final contiguous segment without rounding unused
    historical outputs. Empty input stays empty. Default False retains the
    full-table behavior and errors for requested historical rows.
    """
    if type(endpoint_only) is not bool:
        raise ValueError('endpoint_only must be a Python bool')
    if type(minutes) is not int or minutes not in (1,5):
        raise ValueError('minutes must be 1 or 5')
    for name,value in (('trend_period',trend_period),
                       ('volatility_period',volatility_period),
                       ('shock_period',shock_period)):
        period(name,value)
    sideways_max = threshold('sideways_max',sideways_max,minimum=0)
    trend_min = threshold('trend_min',trend_min,minimum=0,strict=True)
    chop_max = threshold('chop_max',chop_max,minimum=0,maximum=1)
    efficiency_min = threshold('efficiency_min',efficiency_min,
                               minimum=0,maximum=1,strict=True)
    contraction = threshold('contraction',contraction,minimum=0,strict=True)
    expansion = threshold('expansion',expansion,minimum=1,strict=True)
    shock_multiple = threshold('shock_multiple',shock_multiple,
                               minimum=1,strict=True)
    if not (sideways_max < trend_min and chop_max < efficiency_min
            and contraction < 1):
        raise ValueError('inconsistent regime thresholds')

    if not frame.columns.is_unique or not {'timestamp','close'}.issubset(frame.columns):
        raise ValueError('missing or duplicate required columns')
    t = frame.timestamp
    if (not isinstance(t.dtype,pd.DatetimeTZDtype) or t.isna().any()
            or t.duplicated().any() or not t.is_monotonic_increasing):
        raise ValueError('timestamps must be ordered, unique, timezone-aware closes')
    local = t.dt.tz_convert(IST)
    kind = price_kind(frame.close.dtype)
    if frame.close.isna().any():
        raise ValueError('missing close price')
    closes = [exact_price(x,kind) for x in frame.close]
    if any(x <= 0 for x in closes):
        raise ValueError('close must be positive')

    starts = [0]
    step = pd.Timedelta(minutes,unit='min')
    for i in range(1,len(local)):
        prev,curr = local.iloc[i-1],local.iloc[i]
        if prev.date() != curr.date() or curr-prev != step:
            starts.append(i)
    starts.append(len(closes))
    values,states = [],[]
    try:
        segments = list(zip(starts,starts[1:]))
        if endpoint_only:
            segments = segments[-1:]
        for lo,hi in segments:
            for v,s in segment(closes[lo:hi],trend_period,volatility_period,
                               shock_period,sideways_max,trend_min,chop_max,
                               efficiency_min,contraction,expansion,shock_multiple,
                               endpoint_only=endpoint_only):
                values.append(v)
                states.append(s)
    except OverflowError as exc:
        raise ValueError('regime feature outside finite float64 range') from exc
    index = frame.index[-1:] if endpoint_only else frame.index
    out = pd.DataFrame(values,columns=NUMERIC,index=index,dtype='float64')
    for i,name in enumerate(STATES):
        out[name] = pd.array([row[i] for row in states],dtype='string[python]')
    return out
