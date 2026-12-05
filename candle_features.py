"""Experimental closed-candle geometry; not a signal or admission check."""
from fractions import Fraction
from math import isfinite

import numpy as np
import pandas as pd

GEOMETRY_VERSION = 'candle-geometry-v1'
OHLC = ('open', 'high', 'low', 'close')
FRACTIONS = ('signed_body_fraction', 'upper_wick_fraction',
             'lower_wick_fraction', 'close_position_fraction')
NULLABLE_INTS = (pd.Int8Dtype, pd.Int16Dtype, pd.Int32Dtype, pd.Int64Dtype,
                 pd.UInt8Dtype, pd.UInt16Dtype, pd.UInt32Dtype, pd.UInt64Dtype)
NULLABLE_FLOATS = (pd.Float32Dtype, pd.Float64Dtype)


def price_kind(dtype):
    if isinstance(dtype, np.dtype) and dtype.itemsize <= 8:
        if dtype.kind in ('i', 'u'):
            return 'int'
        if dtype.kind == 'f':
            return 'float'
    if isinstance(dtype, NULLABLE_INTS):
        return 'int'
    if isinstance(dtype, NULLABLE_FLOATS):
        return 'float'
    raise ValueError(f'unsupported OHLC dtype: {dtype}')


def exact_price(value, kind):
    # Widen each scalar separately; never coerce a mixed row to float64.
    if kind == 'int':
        return Fraction(int(value))
    value = float(value)
    if not isfinite(value):
        raise ValueError('nonfinite OHLC price')
    return Fraction.from_float(value)


def geometry(frame):
    """Compute row-local fractions from complete, positive, bounded OHLC.

    Accept NumPy integer and real floating dtypes of at most 64 bits, and
    pandas nullable integer/Float32/Float64 columns without missing values.
    Reject object, string, bool, complex, temporal and other dtypes.
    Differences and ratios use exact arithmetic on represented prices;
    final fractions are rounded to float64. This cannot recover precision
    lost upstream. A genuinely flat candle has four NaNs and zero_range=True.
    Caller must establish availability and admission; no future input is used.
    """
    if not frame.columns.is_unique or not all(c in frame for c in OHLC):
        raise ValueError('missing or duplicate OHLC columns')
    columns = [frame[c] for c in OHLC]
    kinds = [price_kind(c.dtype) for c in columns]
    if any(c.isna().any() for c in columns):
        raise ValueError('missing OHLC price')
    values = []
    flat = []
    # Iterate columns separately to preserve signed, unsigned and mixed types.
    for row in zip(*columns):
        o, h, l, c = (exact_price(v, k) for v, k in zip(row, kinds))
        if not (0 < l <= min(o, c) <= max(o, c) <= h):
            raise ValueError('invalid OHLC price or bounds')
        width = h - l
        flat.append(width == 0)
        if width == 0:
            values.append((np.nan,) * 4)
        else:
            values.append(tuple(float(x / width) for x in (
                c - o, h - max(o, c), min(o, c) - l, c - l)))
    out = pd.DataFrame(values, columns=FRACTIONS, index=frame.index, dtype='float64')
    out['zero_range'] = np.asarray(flat, dtype=bool)
    return out
