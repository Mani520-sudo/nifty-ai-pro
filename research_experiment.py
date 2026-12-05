"""Bounded synthetic experiment rehearsal; never a real-data training gate."""
from dataclasses import dataclass
from math import fsum,log,log1p

import numpy as np
import pandas as pd

from research_dataset import table_digest
from research_evaluation import plan_evaluation
from research_outcomes import OutcomeSpec,instant
from research_integration import grid_for
from research_preprocess import _build,_recipe,_expected,_windows
from research_models import predict_fold,_validate_models

EXPERIMENT_VERSION = 'synthetic-bounded-rehearsal-v1'
EPSILON = 1e-15
BLOCKERS = ('synthetic_inputs_only','original_artifacts_not_authenticated',
            'historical_release_and_rights_not_authenticated',
            'independent_custody_and_admission_required',
            'statistical_and_executable_option_economics_not_validated',
            'independent_final_approval_required')


@dataclass(frozen=True)
class Budget:
    max_trials: int
    max_model_attempts: int
    max_input_rows: int
    max_windows: int


@dataclass(frozen=True)
class Trial:
    outer_index: int
    inner_index: int | None
    training: tuple
    evaluation: tuple
    train_asof: pd.Timestamp
    score_asof: pd.Timestamp


@dataclass(frozen=True)
class Score:
    model_id: str
    status: str
    scheduled: int
    supplied: int
    ready_labels: int
    predictions: int
    scored: int
    brier: float | None
    log_loss: float | None
    paired_frequency_brier: float | None
    paired_frequency_log_loss: float | None


@dataclass(frozen=True)
class TrialResult:
    outer_index: int
    inner_index: int | None
    train_asof: pd.Timestamp
    score_asof: pd.Timestamp
    status: str
    predictions: object | None
    outcomes: pd.DataFrame | None
    outcome_hash: str | None
    scores: tuple
    error: str | None


@dataclass(frozen=True)
class Experiment:
    recipe: object
    evaluation_spec: object
    models: tuple
    budget: Budget
    planned_folds: tuple
    requested_folds: tuple
    results: tuple
    reserved_attempts: int
    input_rows: int
    input_windows: int
    blockers: tuple = BLOCKERS
    real_training_authorized: bool = False
    version: str = EXPERIMENT_VERSION


def _budget(b):
    if type(b) is not Budget:
        raise ValueError('explicit experiment budget required')
    for val,cap in ((b.max_trials,32),(b.max_model_attempts,96),
                    (b.max_input_rows,20000),(b.max_windows,128)):
        if type(val) is not int or not 1<=val<=cap:
            raise ValueError('budget outside synthetic rehearsal limits')


def _preflight(trials,recipe,spec,models,budget):
    _recipe(recipe)
    _validate_models(models)
    _budget(budget)
    plan = plan_evaluation(spec)
    if type(trials) is not tuple or not 1<=len(trials)<=budget.max_trials:
        raise ValueError('explicit bounded trial tuple required')
    attempts = len(trials)*len(models)
    if attempts>budget.max_model_attempts:
        raise ValueError('model attempt budget exceeded')
    planned = tuple((i,j) for i,p in enumerate(plan.inner)
                    for j in (*range(len(p)),None))
    seen,counts = set(),[0,0]
    for t in trials:
        if (type(t) is not Trial or type(t.outer_index) is not int
                or (t.inner_index is not None and type(t.inner_index) is not int)):
            raise ValueError('invalid trial')
        key = (t.outer_index,t.inner_index)
        if key not in planned or key in seen:
            raise ValueError('unknown or duplicate trial fold')
        seen.add(key)
        if instant(t.train_asof,'train_asof')>instant(t.score_asof,'score_asof'):
            raise ValueError('scoring precedes training evaluation')
        f = (plan.outer[t.outer_index] if t.inner_index is None
             else plan.inner[t.outer_index][t.inner_index])
        for windows,days in ((t.training,f.train_days),(t.evaluation,f.test_days)):
            wmap = _windows(windows,_expected(days,recipe.minutes),recipe)
            counts[1] += len(wmap)
            for w in wmap.values():
                for name,table in (('bars',w.bars),('decisions',w.decisions),('context',w.context)):
                    if table is None and name=='context':
                        continue
                    if not isinstance(table,pd.DataFrame):
                        raise ValueError('raw witness frame required')
                    counts[0] += len(table)
        if counts[0]>budget.max_input_rows or counts[1]>budget.max_windows:
            raise ValueError('input budget exceeded')
    # Canonical order, never ordering trials by observed scores.
    order = {k:i for i,k in enumerate(planned)}
    ordered = tuple(sorted(trials,key=lambda t:order[(t.outer_index,t.inner_index)]))
    return plan,planned,ordered,attempts,*counts


def _evaluation_outcomes(t,recipe,prepared):
    # Scoring receives fresh raw evaluation witnesses after model predictions.
    # Build outcomes using exactly the common recipe and separate scoring
    # as-of. Evaluation labels never enter preprocessing or estimator fit.
    tables = []
    for w in sorted(t.evaluation,key=lambda w:(w.spec.day,w.spec.window_open)):
        _,close,_,_ = grid_for(w.spec,w.lineage)
        o = OutcomeSpec(recipe.horizon_minutes,pd.Timestamp(close,unit='ns',tz='UTC'),
                        t.score_asof)
        f = _build(w,recipe,o)
        tables.append(f.labels)
    if not tables:
        return pd.DataFrame({'outcome_state':pd.array([],dtype='string[python]'),
                             'target':pd.array([],dtype='Int8')},
                            index=prepared.evaluation_X.index.copy(deep=True))
    z = pd.concat(tables,verify_integrity=True)
    index = z.index.droplevel('horizon_minutes')
    if not index.equals(prepared.evaluation_X.index):
        raise ValueError('evaluation labels not aligned to prediction opportunities')
    out = z[['outcome_state','target']].copy(deep=True)
    out.index = index.copy(deep=True)
    return out


def _losses(y,p):
    if not len(y):
        return None,None
    brier = fsum((float(a)-float(b))**2 for a,b in zip(y,p))/len(y)
    # Explicit numerical clipping for log loss only, not Brier or predictions.
    q = [min(1.-EPSILON,max(EPSILON,float(v))) for v in p]
    ll = -fsum(log(v) if a==1 else log1p(-v) for a,v in zip(y,q))/len(y)
    return brier,ll


def _scores(predictions,labels,scheduled):
    n = len(labels)
    y = labels.target.to_numpy(dtype='float64',na_value=np.nan)
    ready = labels.outcome_state.eq('ready').to_numpy(dtype=bool)
    if not np.array_equal(ready,np.isfinite(y)) or not np.isin(y[ready],(0,1)).all():
        raise ValueError('invalid ready scoring outcomes')
    freq = next(v for v in predictions if v.model.model_id=='frequency')
    baseline = freq.probabilities.p_up.to_numpy(dtype='float64')
    if not np.isfinite(baseline).all():
        raise ValueError('frequency baseline unavailable')
    scores = []
    for pred in predictions:
        if (not pred.probabilities.index.equals(labels.index)
                or table_digest(pred.probabilities)!=pred.digest):
            raise ValueError('invalid prediction alignment')
        p = pred.probabilities.p_up.to_numpy(dtype='float64')
        valid = np.isfinite(p)
        if np.any((p[valid]<0)|(p[valid]>1)):
            raise ValueError('invalid prediction probability')
        mask = ready&valid
        brier,ll = _losses(y[mask],p[mask])
        bb,bl = _losses(y[mask],baseline[mask])
        scores.append(Score(pred.model.model_id,pred.status,scheduled,n,
                            int(ready.sum()),int(valid.sum()),int(mask.sum()),
                            brier,ll,bb,bl))
    return tuple(scores)


def run_experiment(trials,*,recipe,evaluation_spec,models,budget):
    """Run predeclared synthetic folds, with a bounded attempt/input budget.

    Every requested model is attempted once per selected fold, no search or
    retry, no score-based selection and no fit on test outcomes. All planned
    fold identities are retained even if not requested. A failure is retained,
    never replaced by a fabricated result. Separate label and prediction
    coverage denominators are explicit. Scores are descriptive synthetic
    point estimates, not evidence of economic value or readiness.

    Budget counts logical witness rows including reuse across trials, not
    bytes, CPU time or actual market-data permissions. Caller supplies only
    generated synthetic fixtures. No data reader, account access, persistent
    model artifact, validation/holdout, execution, or actual admission.
    """
    plan,planned,ordered,attempts,rows,windows = _preflight(
        trials,recipe,evaluation_spec,models,budget)
    results = []
    for t in ordered:
        p = None
        try:
            p = predict_fold(t.training,t.evaluation,recipe=recipe,
                evaluation_spec=evaluation_spec,outer_index=t.outer_index,
                inner_index=t.inner_index,evaluation_asof=t.train_asof,models=models)
            z = _evaluation_outcomes(t,recipe,p.prepared)
            scheduled = sum(c.scheduled for c in p.prepared.coverage if c.role=='evaluation')
            scores = _scores(p.predictions,z,scheduled)
            results.append(TrialResult(t.outer_index,t.inner_index,t.train_asof,
                t.score_asof,'completed',p,z,table_digest(z),scores,None))
        except (ValueError,OverflowError,FloatingPointError) as exc:
            # Record invalid synthetic inputs or numerical failures. Do not
            # silently retry or substitute a candidate. Unexpected programming
            # exceptions propagate so the regression suite can expose them.
            results.append(TrialResult(t.outer_index,t.inner_index,t.train_asof,
                t.score_asof,'failed',p,None,None,(),type(exc).__name__+': '+str(exc)))
    requested = tuple((t.outer_index,t.inner_index) for t in ordered)
    return Experiment(recipe,evaluation_spec,models,budget,planned,requested,
                      tuple(results),attempts,rows,windows)
