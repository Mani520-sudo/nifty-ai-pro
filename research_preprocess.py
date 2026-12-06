"""Synthetic fold preprocessing, with no model fitting or real-data admission."""
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

import numpy as np
import pandas as pd

from warehouse_plan import calendar_day
from research_dataset import build_synthetic_dataset, predictor_schema, table_digest
from research_integration import grid_for, require_text
from research_evaluation import EvaluationSpec, plan_evaluation, training_eligibility
from research_outcomes import OutcomeSpec, instant

PREPROCESS_VERSION = 'synthetic-fold-preprocess-maxabs-v1'


@dataclass(frozen=True)
class Recipe:
    snapshot_id: str
    price_representation: str
    minutes: int
    lookback: int
    horizon_minutes: int
    source: str
    instrument: str
    unit: str
    fold: str
    context_spec: object
    shape_spec: object
    trend_spec: object
    volatility_spec: object
    regime_spec: object
    multiframe_spec: object


@dataclass(frozen=True)
class Window:
    spec: object
    lineage: object
    bars: pd.DataFrame
    decisions: pd.DataFrame
    context: pd.DataFrame | None


@dataclass(frozen=True)
class ColumnFit:
    name: str
    dtype: str
    median: float | None
    scale: float | None
    vocabulary: tuple
    observed: int


@dataclass(frozen=True)
class WindowCount:
    role: str
    day: object
    opening: str
    scheduled: int
    supplied: int
    eligible: int | None
    present: bool


@dataclass(frozen=True)
class PreparedFold:
    recipe: Recipe
    evaluation_spec: EvaluationSpec
    outer_index: int
    inner_index: int | None
    evaluation_asof: pd.Timestamp
    fit: tuple
    train_X: pd.DataFrame
    train_y: pd.Series
    evaluation_X: pd.DataFrame
    training_ledger: pd.DataFrame
    coverage: tuple
    helper_versions: tuple
    hashes: tuple
    version: str = PREPROCESS_VERSION


def _recipe(r):
    if type(r) is not Recipe:
        raise ValueError('explicit recipe required')
    for name in ('snapshot_id','source','instrument'):
        require_text(getattr(r,name),name,synthetic=True)
    for name in ('unit','fold'):
        require_text(getattr(r,name),name)
    if (type(r.minutes) is not int or r.minutes not in (1,5)
            or type(r.lookback) is not int or r.lookback<1
            or type(r.horizon_minutes) is not int
            or r.horizon_minutes not in (1,5,10,15,30)
            or r.horizon_minutes%r.minutes
            or type(r.price_representation) is not str
            or r.price_representation not in ('represented_numeric','decimal_exact_float64')):
        raise ValueError('invalid common recipe')


def _expected(days,minutes):
    out = {}
    for day in days:
        for opening,closing in calendar_day(day)['windows']:
            a = pd.Timestamp(f'{day} {opening}',tz='Asia/Kolkata')
            b = pd.Timestamp(f'{day} {closing}',tz='Asia/Kolkata')
            out[(day,opening)] = int((b-a)//pd.Timedelta(minutes,unit='min'))
    return out


def _windows(items,expected,r):
    if type(items) is not tuple:
        raise ValueError('explicit tuple of synthetic windows required')
    by = {}
    for w in items:
        if type(w) is not Window:
            raise ValueError('explicit raw window required')
        s,l = w.spec,w.lineage
        grid_for(s,l)
        key = (s.day,s.window_open)
        if (key not in expected or key in by or l.partition!='development'
                or (s.minutes,s.lookback,l.source,l.instrument,l.unit,l.fold)!=
                   (r.minutes,r.lookback,r.source,r.instrument,r.unit,r.fold)):
            raise ValueError('window outside selected role or incompatible recipe')
        by[key] = w
    return by


def _build(w,r,outcome):
    return build_synthetic_dataset(w.bars,w.decisions,snapshot_id=r.snapshot_id,
        price_representation=r.price_representation,spec=w.spec,lineage=w.lineage,
        context_spec=r.context_spec,context=w.context,shape_spec=r.shape_spec,
        trend_spec=r.trend_spec,volatility_spec=r.volatility_spec,
        regime_spec=r.regime_spec,multiframe_spec=r.multiframe_spec,
        outcome_spec=outcome)


def _concat(frames,empty):
    return pd.concat(frames,verify_integrity=True) if frames else empty.copy(deep=True)


def _fit(x,schema):
    if x.empty:
        raise ValueError('no eligible synthetic training opportunities')
    fit = []
    for name,dtype in schema:
        present = x[name].dropna()
        if dtype=='float64':
            values = sorted(float(v) for v in present)
            if not all(isfinite(v) for v in values):
                raise ValueError('nonfinite training feature')
            n = len(values)
            if n%2:
                median = values[n//2]
            elif n:
                median = float((Fraction.from_float(values[n//2-1])+
                                Fraction.from_float(values[n//2]))/2)
            else:
                median = 0.
            # No subtraction and no scale below one: no overflow on any
            # finite binary64 evaluation value. Underflow is possible and
            # documented. This is one baseline recipe, not an optimal scaler.
            scale = max(1.,max(map(abs,values),default=0.))
            fit.append(ColumnFit(name,dtype,0. if median==0 else median,scale,(),n))
        elif dtype=='boolean':
            fit.append(ColumnFit(name,dtype,None,None,(),len(present)))
        elif dtype=='string[python]':
            fit.append(ColumnFit(name,dtype,None,None,tuple(sorted(set(present))),len(present)))
        else:
            raise ValueError('unsupported predictor type')
    return tuple(fit)


def _transform(x,fit):
    # Internal only: callers cannot supply an external fitted vocabulary.
    cols = {}
    for f in fit:
        values = x[f.name]
        missing = values.isna().to_numpy(dtype=bool)
        prefix = f.name+'::'
        if f.dtype=='float64':
            a = values.to_numpy(dtype='float64',copy=True)
            a[missing] = f.median
            if not np.isfinite(a).all():
                raise ValueError('nonfinite evaluation feature')
            cols[prefix+'value'] = a/f.scale
        elif f.dtype=='boolean':
            cols[prefix+'value'] = values.fillna(False).to_numpy(dtype='float64')
        else:
            for i,category in enumerate(f.vocabulary):
                cols[prefix+'category:'+str(i)] = values.eq(category).fillna(False).to_numpy(dtype='float64')
            cols[prefix+'unknown'] = (~missing & ~values.isin(f.vocabulary).to_numpy(dtype=bool)).astype('float64')
        cols[prefix+'missing'] = missing.astype('float64')
    out = pd.DataFrame(cols,index=x.index.copy(deep=True))
    if not np.isfinite(out.to_numpy()).all():
        raise ValueError('nonfinite transformed feature')
    return out


def prepare_fold(training, evaluation, *, recipe, evaluation_spec,
                 outer_index, inner_index, evaluation_asof):
    """Public synthetic fold builder; no external fit or eligibility inputs."""
    return _prepare_fold(training,evaluation,recipe=recipe,
        evaluation_spec=evaluation_spec,outer_index=outer_index,
        inner_index=inner_index,evaluation_asof=evaluation_asof,
        verified_counts={})


def _prepare_fold(training, evaluation, *, recipe, evaluation_spec,
                  outer_index, inner_index, evaluation_asof, verified_counts):
    """Build and preprocess one synthetic development fold from raw witnesses.

    Common recipe fixes one snapshot, instrument/source, unit, cadence,
    context mode, all family parameters and elapsed outcome horizon.
    Training labels use the registered window close as inclusive deadline,
    one explicit evaluation instant for every training window, and the
    approved replay/purge gate. Fit only on eligible training opportunities.
    Evaluation windows are built after the fit with outcomes disabled.
    No externally supplied X, labels, masks or fitted parameters.

    Fit is median imputation (zero for all-missing), max-abs scaling with
    floor one, explicit missing indicators, boolean 0/1 and missing, and
    train-only sorted categorical vocabulary plus distinct missing/unknown
    indicators. No clipping, future refit, feature selection or target
    encoding. Floating underflow/rounding can occur. This is a candidate
    preprocessing recipe, not evidence of predictive value.

    Preserve all provided training opportunities in a separate ledger and
    all provided evaluation rows in evaluation_X. Coverage explicitly lists
    every expected registered window, even absent or partial; no assertion
    of sufficient coverage or permission to fit an actual model. Returned
    tables are mutable copies and hashes describe build-time contents.
    Internal verified_counts is a fresh experiment-owned progress sink,
    never a source of masks, inputs or fitted parameters. Publish a count
    only after the approved window replay and schema checks have succeeded.
    """
    _recipe(recipe)
    instant(evaluation_asof,'evaluation_asof')
    p = plan_evaluation(evaluation_spec)
    if type(outer_index) is not int or not 0<=outer_index<len(p.outer):
        raise ValueError('invalid outer index')
    if inner_index is None:
        fold = p.outer[outer_index]
    else:
        if type(inner_index) is not int or not 0<=inner_index<len(p.inner[outer_index]):
            raise ValueError('invalid inner index')
        fold = p.inner[outer_index][inner_index]
    r = recipe
    train_expected = _expected(fold.train_days,r.minutes)
    eval_expected = _expected(fold.test_days,r.minutes)
    train = _windows(training,train_expected,r)
    test = _windows(evaluation,eval_expected,r)
    schema = predictor_schema(r.context_spec is not None)
    rows,targets,ledgers,coverage = [],[],[],[]
    versions = None
    for key,scheduled in train_expected.items():
        w = train.get(key)
        if w is None:
            coverage.append(WindowCount('train',*key,scheduled,0,0,False))
            continue
        _,close,_,_ = grid_for(w.spec,w.lineage)
        o = OutcomeSpec(r.horizon_minutes,pd.Timestamp(close,unit='ns',tz='UTC'),evaluation_asof)
        f = _build(w,r,o)
        ledger = training_eligibility(f,p,outer_index=outer_index,inner_index=inner_index,
                                      bars=w.bars,decisions=w.decisions,context=w.context)
        if f.scheduled_count!=scheduled or f.predictor_schema!=schema:
            raise ValueError('unexpected training window schema or denominator')
        if versions is not None and versions!=f.helper_versions:
            raise ValueError('incompatible helper versions')
        versions = f.helper_versions
        mask = ledger.eligible.to_numpy(dtype=bool)
        count = WindowCount('train',*key,scheduled,len(ledger),int(mask.sum()),True)
        verified_counts[key] = count
        rows.append(f.X.iloc[mask].copy(deep=True))
        target = f.labels.target.iloc[mask].copy(deep=True)
        target.index = rows[-1].index.copy(deep=True)
        targets.append(target)
        ledgers.append(ledger)
        coverage.append(count)
    if not rows:
        raise ValueError('no supplied training windows')
    x = pd.concat(rows,verify_integrity=True)
    y = pd.concat(targets,verify_integrity=True)
    ledger = pd.concat(ledgers,verify_integrity=True)
    if not y.index.equals(x.index) or y.isna().any() or not y.isin((0,1)).all():
        raise ValueError('invalid aligned training targets')
    fit = _fit(x,schema)
    train_X = _transform(x,fit)
    # No evaluation feature values were read before training fit was frozen.
    evaluation_rows = []
    for key,scheduled in eval_expected.items():
        w = test.get(key)
        if w is None:
            coverage.append(WindowCount('evaluation',*key,scheduled,0,None,False))
            continue
        f = _build(w,r,None)
        if (f.labels is not None or f.scheduled_count!=scheduled
                or f.predictor_schema!=schema or f.helper_versions!=versions):
            raise ValueError('unexpected evaluation window schema or denominator')
        evaluation_rows.append(f.X)
        coverage.append(WindowCount('evaluation',*key,scheduled,len(f.X),None,True))
    raw_eval = _concat(evaluation_rows,x.iloc[:0])
    evaluation_X = _transform(raw_eval,fit)
    hashes = tuple((name,table_digest(table)) for name,table in (
        ('train_X',train_X),('train_y',y.to_frame()),('evaluation_X',evaluation_X),
        ('training_ledger',ledger)))
    return PreparedFold(r,evaluation_spec,outer_index,inner_index,evaluation_asof,
                        fit,train_X,y,evaluation_X,ledger,tuple(coverage),versions,hashes)
