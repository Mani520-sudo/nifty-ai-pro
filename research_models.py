"""Synthetic-only baseline estimators. No deployment, live data or model export."""
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from research_dataset import table_digest
from research_preprocess import prepare_fold

MODEL_VERSION = 'synthetic-direction-baselines-v1'
MODEL_IDS = ('frequency','logistic','hist_gradient')


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    seed: int


@dataclass(frozen=True)
class Prediction:
    model: ModelSpec
    status: str
    train_rows: int
    train_up: int
    probabilities: pd.DataFrame
    digest: str
    version: str = MODEL_VERSION


@dataclass(frozen=True)
class FoldPredictions:
    prepared: object
    predictions: tuple


def _validate_models(models):
    if type(models) is not tuple or not 1<=len(models)<=len(MODEL_IDS):
        raise ValueError('explicit bounded model tuple required')
    seen = set()
    for m in models:
        if (type(m) is not ModelSpec or type(m.model_id) is not str
                or m.model_id not in MODEL_IDS or m.model_id in seen
                or type(m.seed) is not int or not 0<=m.seed<2**32):
            raise ValueError('unsupported, duplicate or invalid model spec')
        seen.add(m.model_id)
    if 'frequency' not in seen:
        raise ValueError('frequency baseline is mandatory')


def _predict(prepared,model):
    """Internal helper used only with a freshly built fold in the public API."""
    x = prepared.train_X.to_numpy(dtype='float64',copy=True)
    e = prepared.evaluation_X.to_numpy(dtype='float64',copy=True)
    y = prepared.train_y.to_numpy(dtype='int64',copy=True)
    n,up = len(y),int(y.sum())
    if (n==0 or x.shape[0]!=n or x.shape[1]!=e.shape[1]
            or not np.isfinite(x).all() or not np.isfinite(e).all()
            or not np.isin(y,(0,1)).all()):
        raise ValueError('invalid prepared model input')
    # Fixed Laplace smoothing, estimated using eligible training outcomes only.
    freq = float(Fraction(up+1,n+2))
    state = 'ok'
    if model.model_id=='frequency':
        p = np.full(len(e),freq,dtype='float64')
    elif up in (0,n):
        # No silent substitution for a failed/two-class-ineligible candidate.
        state = 'insufficient_classes'
        p = np.full(len(e),np.nan,dtype='float64')
    else:
        with threadpool_limits(limits=1):
            if model.model_id=='logistic':
                estimator = LogisticRegression(C=1.,solver='lbfgs',max_iter=500,
                                                random_state=model.seed)
            else:
                estimator = HistGradientBoostingClassifier(max_iter=50,
                    learning_rate=.05,max_leaf_nodes=7,min_samples_leaf=10,
                    l2_regularization=1.,early_stopping=False,random_state=model.seed)
            # Deliberately no validation-dependent early stopping or search.
            # Convergence and numeric failures remain trial failures.
            import warnings
            from sklearn.exceptions import ConvergenceWarning
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error',ConvergenceWarning)
                    estimator.fit(x,y)
                    if estimator.classes_.tolist()!=[0,1]:
                        raise ValueError('unexpected classes')
                    p = (estimator.predict_proba(e)[:,1] if len(e)
                         else np.empty(0,dtype='float64'))
                if not np.isfinite(p).all() or np.any((p<0)|(p>1)):
                    raise ValueError('invalid probabilities')
            except (ValueError, FloatingPointError, OverflowError, ConvergenceWarning):
                state = 'fit_or_prediction_failed'
                p = np.full(len(e),np.nan,dtype='float64')
    out = pd.DataFrame({'p_up':p},index=prepared.evaluation_X.index.copy(deep=True))
    return Prediction(model,state,n,up,out,table_digest(out))


def predict_fold(training,evaluation,*,recipe,evaluation_spec,outer_index,
                 inner_index,evaluation_asof,models):
    """Fresh raw synthetic witnesses only; never accept external masks/fit.

    Fit a bounded set of fixed candidate recipes on one development fold.
    No market data reader, persistent fitted estimator, calibration, model
    promotion or investment action. Synthetic declarations cannot establish
    real provenance. Failed candidates retain every evaluation opportunity
    with NaN probability, and a distinct failure status. No forced fallback.
    """
    _validate_models(models)
    prepared = prepare_fold(training,evaluation,recipe=recipe,
        evaluation_spec=evaluation_spec,outer_index=outer_index,
        inner_index=inner_index,evaluation_asof=evaluation_asof)
    return FoldPredictions(prepared,tuple(_predict(prepared,m) for m in models))
