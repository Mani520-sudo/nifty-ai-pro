"""Opt-in synthetic point-in-time trend extension; no estimator or signals."""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from candle_features import exact_price, price_kind
from external_context_features import utc_ticks
from research_integration import NS
from research_shape_integration import ShapeSpec, build_shape_candidate
from trend_features import OUTPUT, TREND_VERSION, period, trend

TREND_SCHEMA_VERSION = 'synthetic-candidate-frame-trend-v1'
TREND_COLUMNS = tuple('trend__'+name for name in OUTPUT)


@dataclass(frozen=True)
class TrendSpec:
    fast: int
    slow: int
    signal: int
    rsi_period: int
    roc_period: int
    efficiency_period: int


@dataclass(frozen=True)
class TrendCandidate:
    candidate: object
    shape_spec: ShapeSpec
    trend_spec: TrendSpec
    history: pd.DataFrame


def build_trend_candidate(bars, decisions, *, spec, lineage, context_spec,
                          context, shape_spec, trend_spec):
    """Extend approved P1/shape output with eight causal trend indicators.

    All six periods are explicit positive Python integers, fast < slow.
    Whole-batch close domain matches the reviewed trend helper: positive
    finite prices exactly representable in binary64. Other OHLC validation
    remains P1's responsibility. No lossy cast of integer close prices.

    At each decision independently reconstruct the longest contiguous native
    suffix ending at its current bar, from versions released by that cutoff,
    within this single registered window. An absent or unreleased slot is a
    barrier; no compressed history. A later release may restore a longer
    suffix on later decisions only. Never reuse a retrospectively calculated
    indicator or a stale current value. Recursive smoothing seeds restart at
    the suffix origin, and replay when previously unavailable history becomes
    usable. This is not a claim of live feed authenticity.

    Missing current means eight NaNs. Visible current may have partial or full
    indicator warmup; each field retains the helper's own warmup. History
    state and ordered immutable dependency IDs are returned separately from X.
    No future presence distinction, labels, fitting, data fetch or activation.
    Whole-batch malformed inputs may reject even earlier decisions. Replaying
    every suffix prioritizes correctness over throughput; dense work is
    quadratic in the number of scheduled bars, with exact arithmetic costs
    depending on values and periods. Scope is one registered window only.
    """
    if type(trend_spec) is not TrendSpec:
        raise ValueError('explicit trend specification required')
    names = ('fast','slow','signal','rsi_period','roc_period','efficiency_period')
    params = {name:period(name,getattr(trend_spec,name)) for name in names}
    if params['fast']>=params['slow']:
        raise ValueError('fast must be shorter than slow')

    shaped = build_shape_candidate(bars,decisions,spec=spec,lineage=lineage,
                                   context_spec=context_spec,context=context,
                                   shape_spec=shape_spec)
    base = shaped.candidate
    kind = price_kind(bars['close'].dtype)
    for value in bars['close']:
        exact = exact_price(value,kind)
        if float(exact)!=exact:
            raise ValueError('close must be exactly representable in float64')

    bt = utc_ticks(bars['timestamp'],'bar close')
    ba = utc_ticks(bars['available_at'],'bar release')
    dt = utc_ticks(base.decisions['bar_close'],'decision close')
    dc = utc_ticks(base.decisions['cutoff'],'decision cutoff')
    pos = {t:i for i,t in enumerate(bt)}
    step = spec.minutes*60*NS
    ids = bars['version_id'].tolist()
    values, states, dependencies = [], [], []
    for t,cutoff in zip(dt,dc):
        path = []
        cursor = t
        while cursor in pos and ba[pos[cursor]]<=cutoff:
            path.append(pos[cursor])
            cursor -= step
        path.reverse()
        if not path:
            values.append((np.nan,)*len(OUTPUT))
            states.append('current_unavailable')
            dependencies.append(None)
            continue
        result = trend(bars.iloc[path],minutes=spec.minutes,endpoint_only=True,**params)
        row = tuple(result[name].iat[-1] for name in OUTPUT)
        values.append(row)
        states.append('ready' if all(np.isfinite(x) for x in row) else 'warmup')
        dependencies.append(tuple(ids[p] for p in path))

    X = base.X.copy(deep=True)
    for i,name in enumerate(TREND_COLUMNS):
        X[name] = np.asarray([row[i] for row in values],dtype='float64')
    history = pd.DataFrame(index=X.index.copy(deep=True))
    history['trend_state'] = pd.array(states,dtype='string[python]')
    history['trend_dependency_version_ids'] = pd.Series(
        dependencies,index=history.index,dtype='object')
    out = replace(base,X=X,schema_version=TREND_SCHEMA_VERSION,
                  helper_versions=base.helper_versions+(TREND_VERSION,))
    return TrendCandidate(out,shaped.shape_spec,TrendSpec(**params),history)
