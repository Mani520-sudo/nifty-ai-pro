"""Bounded synthetic experiment rehearsal; never a real-data training gate."""
from dataclasses import dataclass, replace
from datetime import timezone
from decimal import Decimal
from math import fsum,log,log1p

import numpy as np
import pandas as pd

from research_dataset import table_digest
from research_evaluation import plan_evaluation, _label_token, _offset_token
from research_outcomes import OutcomeSpec,instant
from research_integration import grid_for
from research_preprocess import _build,_recipe,_expected,_windows,_prepare_fold,WindowCount
from research_models import FoldPredictions,_predict,_validate_models

EXPERIMENT_VERSION = 'synthetic-bounded-rehearsal-v3'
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
class ModelAttempt:
    model_id: str
    attempted: bool
    status: str


@dataclass(frozen=True)
class OutcomeWindow:
    day: object
    opening: str
    status: str
    rows: int | None
    ready: int | None
    digest: str | None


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
    failure_stage: str | None
    coverage: tuple
    attempts: tuple
    input_rows: int
    input_windows: int
    outcome_windows: tuple
    outcomes_complete: bool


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

    @property
    def attempted_models(self):
        return sum(a.attempted for r in self.results for a in r.attempts)

    @property
    def skipped_models(self):
        return self.reserved_attempts-self.attempted_models


def _budget(b):
    if type(b) is not Budget:
        raise ValueError('explicit experiment budget required')
    for val,cap in ((b.max_trials,32),(b.max_model_attempts,96),
                    (b.max_input_rows,20000),(b.max_windows,128)):
        if type(val) is not int or not 1<=val<=cap:
            raise ValueError('budget outside synthetic rehearsal limits')


def _raw_token(v):
    if type(v) is Decimal:
        return ('decimal',v.as_tuple())
    return _label_token(v)


def _dtype_token(dtype):
    # Include actual dtype equality, not just repr. Fixed timezone offsets
    # can share a displayed name even when their durations differ.
    tz = getattr(dtype,'tz',None)
    meta = (None if tz is None else
            (type(tz).__module__,type(tz).__qualname__,str(tz),
             _offset_token(tz.utcoffset(None)) if type(tz) is timezone else None))
    return (dtype,repr(dtype),meta)


def _evidence(table):
    """Exact represented column values; positional caller index is not market identity."""
    if table is None:
        return None
    if not table.columns.is_unique or not all(type(c) is str for c in table.columns):
        raise ValueError('invalid witness columns')
    cols = sorted(table.columns)
    return (tuple((c,_dtype_token(table[c].dtype)) for c in cols),
            tuple(tuple(_raw_token(v) for v in row)
                  for row in table[cols].itertuples(index=False,name=None)))


def _capture(table):
    if table is None:
        return None
    if type(table) is not pd.DataFrame:
        raise ValueError('ordinary raw witness frame required')
    out = table.copy(deep=True)
    out.index = table.index.copy(deep=True)
    out.columns = table.columns.copy(deep=True)
    return out


def _bind(w,registry):
    """One fixed market witness per window, all roles and vintages.

    Permit compatible decision prefixes and different as-of visibility of
    the same raw evidence. Do not merge different raw bar or context
    snapshots: even a missing native slot can change a ready outcome.
    Reuse with more bars/context records needs a new experiment snapshot.
    """
    key = (w.spec.day,w.spec.window_open)
    bars,context,decisions = (_evidence(w.bars),_evidence(w.context),_evidence(w.decisions))
    old = registry.get(key)
    if old is not None:
        ob,oc,od = old
        n = min(len(od[1]),len(decisions[1]))
        if (bars!=ob or context!=oc or decisions[0]!=od[0]
                or decisions[1][:n]!=od[1][:n]):
            raise ValueError('inconsistent reused window evidence')
        if len(od[1])>=len(decisions[1]):
            return
    registry[key] = (bars,context,decisions)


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
    seen,counts,registry,captured = set(),[0,0],{},[]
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
        roles,coverage,local = [],[],[0,0]
        for role,windows,days in (('train',t.training,f.train_days),
                                   ('evaluation',t.evaluation,f.test_days)):
            expected = _expected(days,recipe.minutes)
            wmap = _windows(windows,expected,recipe)
            owned = []
            for k,scheduled in expected.items():
                w = wmap.get(k)
                if w is None:
                    coverage.append(WindowCount(role,*k,scheduled,0,
                        0 if role=='train' else None,False))
                    continue
                local[1] += 1
                for name,table in (('bars',w.bars),('decisions',w.decisions),('context',w.context)):
                    if table is None and name=='context':
                        continue
                    if type(table) is not pd.DataFrame:
                        raise ValueError('ordinary raw witness frame required')
                    local[0] += len(table)
                if (counts[0]+local[0]>budget.max_input_rows
                        or counts[1]+local[1]>budget.max_windows):
                    raise ValueError('input budget exceeded')
                owned_w = replace(w,bars=_capture(w.bars),
                                  decisions=_capture(w.decisions),context=_capture(w.context))
                _bind(owned_w,registry)
                owned.append(owned_w)
                coverage.append(WindowCount(role,*k,scheduled,len(owned_w.decisions),
                    0 if role=='train' and len(owned_w.decisions)==0 else None,True))
            roles.append(tuple(owned))
        counts[0] += local[0]
        counts[1] += local[1]
        captured.append((replace(t,training=roles[0],evaluation=roles[1]),
                         tuple(coverage),*local))
    # Canonical order, never ordering trials by observed scores.
    order = {k:i for i,k in enumerate(planned)}
    ordered = tuple(sorted(captured,key=lambda item:order[(item[0].outer_index,item[0].inner_index)]))
    return plan,planned,ordered,attempts,*counts


def _empty_outcomes(prepared):
    return pd.DataFrame({'outcome_state':pd.array([],dtype='string[python]'),
                         'target':pd.array([],dtype='Int8')},
                        index=prepared.evaluation_X.index[:0].copy(deep=True))


def _completed_outcomes(tables,prepared):
    return (pd.concat(tables,verify_integrity=True) if tables
            else _empty_outcomes(prepared))


def _evaluation_outcomes(t,recipe,prepared,progress,tables):
    # Private progress sinks retain only validated completed window artifacts.
    # A failing window never contributes an unverified table to the result.
    for w in sorted(t.evaluation,key=lambda w:(w.spec.day,w.spec.window_open)):
        key = (w.spec.day,w.spec.window_open)
        try:
            _,close,_,_ = grid_for(w.spec,w.lineage)
            o = OutcomeSpec(recipe.horizon_minutes,pd.Timestamp(close,unit='ns',tz='UTC'),
                            t.score_asof)
            f = _build(w,recipe,o)
            index = f.labels.index.droplevel('horizon_minutes')
            eval_index = prepared.evaluation_X.index
            expected = eval_index[(eval_index.get_level_values('session_day')==
                                   w.spec.day.isoformat()) &
                                  (eval_index.get_level_values('window_open')==
                                   w.spec.window_open)]
            if not index.identical(expected):
                raise ValueError('window outcomes not aligned to prediction opportunities')
            out = f.labels[['outcome_state','target']].copy(deep=True)
            out.index = index.copy(deep=True)
            digest = table_digest(out)
            ready = int(out.outcome_state.eq('ready').sum())
            record = OutcomeWindow(*key,'completed',len(out),ready,digest)
        except (ValueError,OverflowError,FloatingPointError):
            progress[key] = OutcomeWindow(*key,'failed',None,None,None)
            raise
        tables.append(out)
        progress[key] = record
    z = _completed_outcomes(tables,prepared)
    if not z.index.equals(prepared.evaluation_X.index):
        raise ValueError('evaluation labels not aligned to prediction opportunities')
    return z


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

    Reserve one dispatch per model per selected fold; track actual dispatches
    (including one-class skips inside a model), unattempted models, failure
    stage and known coverage. No search, retry, score-based selection or
    fit on test outcomes. Capture ordinary DataFrames before execution;
    caller must not mutate them during initial capture. Subsequent ordinary
    caller edits cannot change captured market evidence. This is not a
    hostile-object sandbox. All reused windows must have identical bars and
    context evidence and compatible decision prefixes. Separate scenarios
    or differing raw market snapshots require separate experiment IDs.
    Scoring labels are built only after predictions. Verified per-window
    eligibility counts and completed outcome windows survive later failures.
    Partial outcome tables carry a digest and explicit incomplete status;
    never compute whole-trial scores from them. Absent, unprocessed, failed
    and completed outcome windows have distinct records. Completeness means
    all supplied evaluation windows were processed, not full market coverage.
    Scores are descriptive, not evidence of economic value or readiness.

    Budget counts logical witness rows including reuse across trials, not
    bytes, CPU time or actual market-data permissions. Caller supplies only
    generated synthetic fixtures. No data reader, account access, persistent
    model artifact, validation/holdout, execution, or actual admission.
    """
    return _run_experiment(trials,recipe=recipe,evaluation_spec=evaluation_spec,
                           models=models,budget=budget)


def run_logged_experiment(trials,*,recipe,evaluation_spec,models,budget,ledger_path,manifest):
    """Synthetic-only candidate. Return experiment and durable accounting counts.

    Manifest digests are caller declarations, not provenance authentication.
    Requires a fresh ledger; no resumption. No actual-data admission or fitting
    authorization. The existing unlogged rehearsal API is unchanged.
    """
    return _run_experiment(trials,recipe=recipe,evaluation_spec=evaluation_spec,
                           models=models,budget=budget,ledger_config=(ledger_path,manifest))


def _run_experiment(trials,*,recipe,evaluation_spec,models,budget,ledger_config=None):
    plan,planned,ordered,attempts,rows,windows = _preflight(
        trials,recipe,evaluation_spec,models,budget)
    requested = tuple((t.outer_index,t.inner_index) for t,_,_,_ in ordered)
    accounting = None
    if ledger_config is not None:
        from research_ledger_hooks import RunAccounting
        accounting = RunAccounting(*ledger_config,requested,tuple(m.model_id for m in models))
    results = []
    for t,coverage,input_rows,input_windows in ordered:
        verified_counts = {}
        outcome_progress = {(c.day,c.opening):OutcomeWindow(c.day,c.opening,
                            'not_processed' if c.present else 'absent',
                            None,None,None) for c in coverage if c.role=='evaluation'}
        completed_tables = []
        outcomes_complete = False
        p = None
        z = None
        zh = None
        scores = ()
        prepared = None
        predictions = []
        actual = [ModelAttempt(m.model_id,False,'not_dispatched') for m in models]
        stage = 'preprocessing'
        status,error,failure = 'completed',None,None
        try:
            prepared = _prepare_fold(t.training,t.evaluation,recipe=recipe,
                evaluation_spec=evaluation_spec,outer_index=t.outer_index,
                inner_index=t.inner_index,evaluation_asof=t.train_asof,
                verified_counts=verified_counts)
            coverage = prepared.coverage
            stage = 'prediction'
            for i,m in enumerate(models):
                if accounting is not None:
                    accounting.before_dispatch(t.outer_index,t.inner_index,m.model_id)
                actual[i] = ModelAttempt(m.model_id,True,'dispatch_failed')
                result = _predict(prepared,m)
                predictions.append(result)
                actual[i] = ModelAttempt(m.model_id,True,result.status)
            p = FoldPredictions(prepared,tuple(predictions))
            stage = 'outcomes'
            z = _evaluation_outcomes(t,recipe,prepared,outcome_progress,completed_tables)
            zh = table_digest(z)
            outcomes_complete = True
            stage = 'scoring'
            scheduled = sum(c.scheduled for c in coverage if c.role=='evaluation')
            scores = _scores(p.predictions,z,scheduled)
        except (ValueError,OverflowError,FloatingPointError) as exc:
            status,error,failure = 'failed',type(exc).__name__+': '+str(exc),stage
            if prepared is not None and p is None:
                p = FoldPredictions(prepared,tuple(predictions))
            if stage=='preprocessing':
                coverage = tuple(verified_counts.get((c.day,c.opening),c)
                                 if c.role=='train' else c for c in coverage)
            if stage=='outcomes' and completed_tables:
                z = _completed_outcomes(completed_tables,prepared)
                zh = table_digest(z)
            # A dispatch is a model-level invocation, not necessarily an
            # estimator.fit call (frequency and insufficient classes differ).
        results.append(TrialResult(t.outer_index,t.inner_index,t.train_asof,
            t.score_asof,status,p,z,zh,scores,error,failure,coverage,
            tuple(actual),input_rows,input_windows,tuple(outcome_progress.values()),
            outcomes_complete))
        if accounting is not None:
            accounting.after_trial(results[-1])
    result = Experiment(recipe,evaluation_spec,models,budget,planned,requested,
                        tuple(results),attempts,rows,windows)
    if accounting is not None:
        return result,accounting.summary()
    return result
