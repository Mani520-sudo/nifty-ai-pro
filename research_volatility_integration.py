"""Opt-in synthetic volatility extension of the approved trend adapter."""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from research_trend_integration import build_trend_candidate, TrendCandidate
from volatility_features import OUTPUT, VOLATILITY_VERSION, volatility

VOLATILITY_SCHEMA_VERSION = 'synthetic-candidate-frame-volatility-v1'
VOLATILITY_COLUMNS = tuple('volatility__'+name for name in OUTPUT)


@dataclass(frozen=True)
class VolatilitySpec:
    atr_period: int
    realized_period: int
    band_period: int
    band_multiplier: int | float


@dataclass(frozen=True)
class VolatilityCandidate:
    trend: TrendCandidate
    volatility_spec: VolatilitySpec
    history: pd.DataFrame


def build_volatility_candidate(bars, decisions, *, spec, lineage, context_spec,
                               context, shape_spec, trend_spec, volatility_spec):
    """Append ten volatility fields using the same admitted suffix as trend.

    All parameters explicit; no defaults or fitting. The reviewed trend
    extension establishes one synthetic window and a contiguous visible
    suffix at each decision. Its immutable ordered dependency IDs identify
    the exact rows for volatility. Replay their exact state, emitting only
    the current endpoint. Never use a retrospectively finalized history.
    Late releases may restore history at later decisions only.

    Missing current produces ten NaNs. State warmup means the suffix has
    not reached all required periods (including both realized windows).
    ready_ratio_undefined means every period has matured but the preceding
    realized window has zero energy; its ratio remains NaN, never imputed.
    ready means every field is finite. Keep the state outside X; dependency
    IDs are already retained in the trend history, not duplicated in X.
    Whole-batch validation and genuine endpoint overflow still reject.
    The stacked candidate retains the trend family's exact-close domain.
    No real data admission, trading, model activation or labels in X.
    """
    if type(volatility_spec) is not VolatilitySpec:
        raise ValueError('explicit volatility specification required')
    params = {name:getattr(volatility_spec,name) for name in
              ('atr_period','realized_period','band_period','band_multiplier')}
    prior = build_trend_candidate(bars,decisions,spec=spec,lineage=lineage,
                                  context_spec=context_spec,context=context,
                                  shape_spec=shape_spec,trend_spec=trend_spec)
    # Validate all explicit parameters even with no visible decision.
    # Do not cast an integer multiplier to float: preserve represented value.
    volatility(bars.iloc[:0],minutes=spec.minutes,endpoint_only=True,**params)
    required = max(params['atr_period'],2*params['realized_period']+1,
                   params['band_period'])
    pos = {v:i for i,v in enumerate(bars['version_id'])}
    rows,states = [],[]
    for ids in prior.history['trend_dependency_version_ids']:
        if ids is None:
            rows.append((np.nan,)*len(OUTPUT))
            states.append('current_unavailable')
            continue
        result = volatility(bars.iloc[[pos[v] for v in ids]],minutes=spec.minutes,
                            endpoint_only=True,**params)
        row = tuple(result[name].iat[-1] for name in OUTPUT)
        rows.append(row)
        states.append('warmup' if len(ids)<required else
                      'ready_ratio_undefined' if np.isnan(row[-1]) else 'ready')
    base = prior.candidate
    X = base.X.copy(deep=True)
    for i,name in enumerate(VOLATILITY_COLUMNS):
        X[name] = np.asarray([row[i] for row in rows],dtype='float64')
    history = pd.DataFrame(index=X.index.copy(deep=True))
    history['volatility_state'] = pd.array(states,dtype='string[python]')
    candidate = replace(base,X=X,schema_version=VOLATILITY_SCHEMA_VERSION,
                        helper_versions=base.helper_versions+(VOLATILITY_VERSION,))
    return VolatilityCandidate(replace(prior,candidate=candidate),
                               VolatilitySpec(**params),history)
