"""Opt-in synthetic candle-shape extension of the reviewed P1 adapter."""
from dataclasses import dataclass, replace

import pandas as pd

from candle_patterns import PATTERN_VERSION, fraction_threshold, shapes
from research_integration import build_candidate_frame

SHAPE_SCHEMA_VERSION = 'synthetic-candidate-frame-shapes-v1'
SHAPE_NAMES = ('shape_eligible','doji_like','long_lower_wick',
               'long_upper_wick','marubozu_like')
SHAPE_COLUMNS = tuple('shapes__'+name for name in SHAPE_NAMES)


@dataclass(frozen=True)
class ShapeSpec:
    doji_max_body: float
    wick_max_body: float
    wick_min_dominant: float
    wick_max_opposite: float
    marubozu_min_body: float


@dataclass(frozen=True)
class ShapeCandidate:
    candidate: object
    shape_spec: ShapeSpec


def build_shape_candidate(bars, decisions, *, spec, lineage, context_spec,
                          context, shape_spec):
    """Extend P1 without changing its inputs, outputs or default behavior.

    Require explicit shape thresholds even for empty or unavailable data.
    Only bars whose version was visible at their original decision cutoff
    may contribute shape flags. Missing/unreleased current bars have five
    nullable missing flags; an admitted flat bar has five False flags.
    Geometry is already computed by P1 and the reviewed shape helper is
    applied only to released current versions. No pattern naming implies
    a trend or forecast. Preserve P1 context, metadata and row identity.
    Return the shape parameters separately, not as predictors. Synthetic
    only; no labels, real-data authentication, training or model activation.
    """
    if type(shape_spec) is not ShapeSpec:
        raise ValueError('explicit shape specification required')
    names = ('doji_max_body','wick_max_body','wick_min_dominant',
             'wick_max_opposite','marubozu_min_body')
    params = {name:fraction_threshold(name,getattr(shape_spec,name))
              for name in names}
    d,b,w,a,m = (params[name] for name in names)
    if not (d<=b<m and a<w):
        raise ValueError('inconsistent shape thresholds')
    canonical = ShapeSpec(**params)
    base = build_candidate_frame(bars,decisions,spec=spec,lineage=lineage,
                                 context_spec=context_spec,context=context)
    # P1 supplies visible stable version IDs, not row labels or rounded prices.
    pos = {v:i for i,v in enumerate(bars['version_id'])}
    visible = [(i,pos[v]) for i,v in enumerate(base.decisions['bar_version_id'])
               if not pd.isna(v)]
    selected = bars.iloc[[p for _,p in visible]]
    flags = shapes(selected,**params)
    X = base.X.copy(deep=True)
    for name,column in zip(SHAPE_NAMES,SHAPE_COLUMNS):
        values = [None]*len(X)
        for k,(i,_) in enumerate(visible):
            values[i] = flags[name].iat[k]
        X[column] = pd.array(values,dtype='boolean')
    out = replace(base,X=X,schema_version=SHAPE_SCHEMA_VERSION,
                  helper_versions=base.helper_versions+(PATTERN_VERSION,))
    return ShapeCandidate(out,canonical)
