"""Experimental single-candle shape flags, not trend or trading signals."""
import pandas as pd

from candle_features import geometry

PATTERN_VERSION = 'single-candle-shapes-v1'
FLAGS = ('doji_like', 'long_lower_wick', 'long_upper_wick', 'marubozu_like')


def fraction_threshold(name, value):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError(f'{name} must be a Python int or float in [0, 1]')
    return float(value)


def shapes(frame, *, doji_max_body, wick_max_body, wick_min_dominant,
           wick_max_opposite, marubozu_min_body):
    """Return nonexclusive shape flags for admitted, completed candles.

    Thresholds must be explicit: these are experimental parameters, not
    recommendations. All comparisons are inclusive on geometry's float64
    outputs. Flat candles are ineligible and all their flags are False.
    Long-wick shapes are direction-neutral: hammer, hanging man, inverted
    hammer and shooting star require trend context not supplied here.
    """
    thresholds = {name: fraction_threshold(name, value) for name, value in (
        ('doji_max_body', doji_max_body), ('wick_max_body', wick_max_body),
        ('wick_min_dominant', wick_min_dominant),
        ('wick_max_opposite', wick_max_opposite),
        ('marubozu_min_body', marubozu_min_body))}
    d, b, w, a, m = (thresholds[name] for name in (
        'doji_max_body', 'wick_max_body', 'wick_min_dominant',
        'wick_max_opposite', 'marubozu_min_body'))
    if not (d <= b < m and a < w):
        raise ValueError('inconsistent shape thresholds')
    g = geometry(frame)
    eligible = ~g.zero_range
    body = g.signed_body_fraction.abs()
    upper = g.upper_wick_fraction
    lower = g.lower_wick_fraction
    return pd.DataFrame({
        'shape_eligible': eligible,
        'doji_like': eligible & body.le(d),
        'long_lower_wick': eligible & body.le(b) & lower.ge(w) & upper.le(a),
        'long_upper_wick': eligible & body.le(b) & upper.ge(w) & lower.le(a),
        'marubozu_like': eligible & body.ge(m),
    }, index=frame.index)
