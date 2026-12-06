"""Synthetic multiframe extension; native schedule, explicit point-in-time cutoffs."""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from external_context_features import utc_ticks
from multiframe_features import FRAMES, FIELDS, MULTIFRAME_VERSION, multiframe
from research_integration import grid_for, NS
from research_regime_integration import RegimeCandidate, build_regime_candidate

MULTIFRAME_SCHEMA_VERSION = 'synthetic-candidate-frame-multiframe-v1'
MULTIFRAME_COLUMNS = tuple(f'multiframe__m{m}_{f}' for m in FRAMES
                           for f in FIELDS if f!='bar_close')+(
                           'multiframe__agreement_state',)


@dataclass(frozen=True)
class MultiframeSpec:
    lookback: int


@dataclass(frozen=True)
class MultiframeCandidate:
    regime: RegimeCandidate
    multiframe_spec: MultiframeSpec
    history: pd.DataFrame


def build_multiframe_candidate(bars, decisions, *, spec, lineage, context_spec,
                               context, shape_spec, trend_spec, volatility_spec,
                               regime_spec, multiframe_spec):
    """Append 25 descriptors; keep four actual bin closes and provenance outside X.

    No fixed-delay approximation: exact explicit scheduled decision cutoffs
    including absent current native bars. Higher completed bins may remain
    available on missing current rows until the next full bin is due. No
    substitution when the latest full bin is incomplete. All intervening
    bins required for return and direction. No finer synthesis or cross-window
    inputs. Separate per-axis readiness and ordered dependency IDs; only IDs
    actually used in emitted fields, current full bin alone if no return.
    No future presence distinction. Preserve all prior X and metadata.
    Raw price descriptors are experimental; later training-only selection
    and encoding required. Inherits strict synthetic admission and price
    domains, genuine requested output overflow rejects. No real data or fit.
    """
    if type(multiframe_spec) is not MultiframeSpec:
        raise ValueError('explicit multiframe specification required')
    lookback = multiframe_spec.lookback
    if type(lookback) is not int or lookback<1:
        raise ValueError('lookback must be a positive Python integer')
    prior = build_regime_candidate(bars,decisions,spec=spec,lineage=lineage,
        context_spec=context_spec,context=context,shape_spec=shape_spec,
        trend_spec=trend_spec,volatility_spec=volatility_spec,regime_spec=regime_spec)
    base = prior.volatility.trend.candidate
    explicit = base.decisions[['bar_close','cutoff']]
    result = multiframe(bars,minutes=spec.minutes,lookback=lookback,
                        decision_delay_seconds=None,decisions=explicit)
    X = base.X.copy(deep=True)
    history = pd.DataFrame(index=X.index.copy(deep=True))
    origin,_,step,_ = grid_for(spec,lineage)
    ticks = utc_ticks(bars['timestamp'],'bar close')
    ids = dict(zip(ticks,bars['version_id']))
    dt = utc_ticks(explicit['bar_close'],'decision close')
    for width in FRAMES:
        prefix = f'm{width}_'
        for field in FIELDS:
            if field!='bar_close':
                X['multiframe__'+prefix+field] = result[prefix+field].array.copy()
        ends = result[prefix+'bar_close']
        directions = result[prefix+'direction']
        states, dependencies = [],[]
        duration = width*60*NS
        for t,end,direction in zip(dt,ends,directions):
            bins = (t-origin)//duration
            if width<spec.minutes:
                state = 'unsupported'
            elif bins==0:
                state = 'not_due'
            elif pd.isna(end):
                state = 'bin_unavailable'
            elif bins<=lookback:
                state = 'warmup'
            elif pd.isna(direction):
                state = 'history_unavailable'
            else:
                state = 'ready'
            states.append(state)
            if pd.isna(end):
                dependencies.append(None)
            else:
                count = (width//spec.minutes)*(lookback+1 if state=='ready' else 1)
                end_ns = end.as_unit('ns').value
                dependencies.append(tuple(ids[end_ns-k*step]
                                          for k in range(count-1,-1,-1)))
        history[prefix+'bar_close'] = ends.array.copy()
        history[prefix+'state'] = pd.array(states,dtype='string[python]')
        history[prefix+'dependency_version_ids'] = pd.Series(
            dependencies,index=history.index,dtype='object')
    X['multiframe__agreement_state'] = result['agreement_state'].array.copy()
    candidate = replace(base,X=X,schema_version=MULTIFRAME_SCHEMA_VERSION,
                        helper_versions=base.helper_versions+(MULTIFRAME_VERSION,))
    updated = replace(prior,volatility=replace(prior.volatility,
        trend=replace(prior.volatility.trend,candidate=candidate)))
    return MultiframeCandidate(updated,MultiframeSpec(lookback),history)
