"""Synthetic regime extension; descriptive states, not predictions or orders."""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from research_volatility_integration import (VolatilityCandidate,
    build_volatility_candidate)
from regime_features import NUMERIC, STATES, REGIME_VERSION, regimes

REGIME_SCHEMA_VERSION = 'synthetic-candidate-frame-regime-v1'
REGIME_NUMERIC_COLUMNS = tuple('regime__'+name for name in NUMERIC)
REGIME_STATE_COLUMNS = tuple('regime__'+name for name in STATES)
REGIME_COLUMNS = REGIME_NUMERIC_COLUMNS+REGIME_STATE_COLUMNS


@dataclass(frozen=True)
class RegimeSpec:
    trend_period: int
    volatility_period: int
    shock_period: int
    sideways_max: int | float
    trend_min: int | float
    chop_max: int | float
    efficiency_min: int | float
    contraction: int | float
    expansion: int | float
    shock_multiple: int | float


@dataclass(frozen=True)
class RegimeCandidate:
    volatility: VolatilityCandidate
    regime_spec: RegimeSpec
    history: pd.DataFrame


def build_regime_candidate(bars, decisions, *, spec, lineage, context_spec,
                           context, shape_spec, trend_spec, volatility_spec,
                           regime_spec):
    """Append four numeric contrasts/returns and three categorical descriptors.

    All parameters explicit, checked even for empty decisions. Reuse the
    admitted contiguous suffix IDs from the trend adapter; recompute only
    its endpoint. No stale fallback, future releases, or invented gap returns.
    Preserve exact represented threshold types and the inherited input domain.
    All seven fields missing when current bar is unavailable. Partial warmups
    retain their per-field masks. At maturity, a zero/zero energy contrast
    is undefined and its corresponding flat descriptor remains informative.
    Readiness is separate from the three market-state predictors, which are
    nullable strings requiring an explicit future train-only encoder.
    No label, dependency ID, period, or readiness flag is a predictor.
    Synthetic only, no training, real-data admission or trading.
    """
    if type(regime_spec) is not RegimeSpec:
        raise ValueError('explicit regime specification required')
    params = {name:getattr(regime_spec,name) for name in (
        'trend_period','volatility_period','shock_period','sideways_max',
        'trend_min','chop_max','efficiency_min','contraction','expansion',
        'shock_multiple')}
    prior = build_volatility_candidate(bars,decisions,spec=spec,lineage=lineage,
        context_spec=context_spec,context=context,shape_spec=shape_spec,
        trend_spec=trend_spec,volatility_spec=volatility_spec)
    regimes(bars.iloc[:0],minutes=spec.minutes,endpoint_only=True,**params)
    required = max(params['trend_period']+1,2*params['volatility_period']+1,
                   params['shock_period']+2)
    pos = {v:i for i,v in enumerate(bars['version_id'])}
    numbers, categories, readiness = [],[],[]
    for ids in prior.trend.history['trend_dependency_version_ids']:
        if ids is None:
            numbers.append((np.nan,)*len(NUMERIC))
            categories.append((pd.NA,)*len(STATES))
            readiness.append('current_unavailable')
            continue
        result = regimes(bars.iloc[[pos[v] for v in ids]],minutes=spec.minutes,
                         endpoint_only=True,**params)
        row = tuple(result[name].iat[-1] for name in NUMERIC)
        numbers.append(row)
        categories.append(tuple(result[name].iat[-1] for name in STATES))
        readiness.append('warmup' if len(ids)<required else
                         'ready_undefined_contrast' if any(np.isnan(v) for v in row)
                         else 'ready')
    base = prior.trend.candidate
    X = base.X.copy(deep=True)
    for i,name in enumerate(REGIME_NUMERIC_COLUMNS):
        X[name] = np.asarray([row[i] for row in numbers],dtype='float64')
    for i,name in enumerate(REGIME_STATE_COLUMNS):
        X[name] = pd.array([row[i] for row in categories],dtype='string[python]')
    history = pd.DataFrame(index=X.index.copy(deep=True))
    history['regime_readiness'] = pd.array(readiness,dtype='string[python]')
    candidate = replace(base,X=X,schema_version=REGIME_SCHEMA_VERSION,
                        helper_versions=base.helper_versions+(REGIME_VERSION,))
    return RegimeCandidate(replace(prior,trend=replace(prior.trend,
        candidate=candidate)),RegimeSpec(**params),history)
