"""Synthetic-only chronological fold planning and label availability purging."""
from dataclasses import dataclass
from datetime import date, timedelta, timezone

import numpy as np
import pandas as pd

from warehouse_plan import calendar_day, split, EMBARGO, IST
from research_dataset import (SyntheticDataset, DATASET_VERSION, KEY_NAMES,
    LABEL_KEY_NAMES, build_synthetic_dataset, table_digest)
from research_integration import grid_for
from research_outcomes import OutcomeSpec

EVALUATION_VERSION = 'synthetic-development-folds-v1'


@dataclass(frozen=True)
class SessionSpan:
    start: date
    end: date


@dataclass(frozen=True)
class FoldSpec:
    train: SessionSpan
    test: SessionSpan


@dataclass(frozen=True)
class OuterFold:
    fold: FoldSpec
    inner: tuple


@dataclass(frozen=True)
class EvaluationSpec:
    outer: tuple
    calibration: SessionSpan
    embargo_sessions: int


@dataclass(frozen=True)
class FoldPlan:
    train_days: tuple
    test_days: tuple
    embargo_days: tuple
    first_test_open_ns: int


@dataclass(frozen=True)
class EvaluationPlan:
    outer: tuple
    inner: tuple
    calibration_days: tuple
    calibration_embargo_days: tuple
    spec: EvaluationSpec
    version: str = EVALUATION_VERSION


def _days(start,end):
    return (start+timedelta(days=i) for i in range((end-start).days+1))


def _eligible(day):
    if type(day) is not date:
        raise ValueError('explicit date required')
    info = calendar_day(day)
    return bool(info['windows'] and info['regime']=='pre-CAS'
                and split(day)=='development' and day not in EMBARGO)


def _span(span):
    if type(span) is not SessionSpan or type(span.start) is not date or type(span.end) is not date:
        raise ValueError('explicit session span required')
    if span.start>span.end or not _eligible(span.start) or not _eligible(span.end):
        raise ValueError('span endpoints must be eligible development sessions')
    return tuple(day for day in _days(span.start,span.end) if _eligible(day))


def _gap(left,right,minimum):
    if left>=right:
        raise ValueError('chronological nonoverlapping spans required')
    # Count scheduled exchange sessions, not available data or weekdays.
    # Inspected/probe days may count as embargo days but never as study rows.
    gap = tuple(day for day in _days(left+timedelta(days=1),right-timedelta(days=1))
                if calendar_day(day)['windows'])
    if len(gap)<minimum:
        raise ValueError('insufficient whole-session embargo')
    return gap


def _fold(fold,minimum):
    if type(fold) is not FoldSpec:
        raise ValueError('explicit fold required')
    train,test = _span(fold.train),_span(fold.test)
    gap = _gap(train[-1],test[0],minimum)
    opening = calendar_day(test[0])['windows'][0][0]
    cutoff = pd.Timestamp(f'{test[0]} {opening}',tz=IST).as_unit('ns').value
    return FoldPlan(train,test,gap,cutoff)


def _expanding(plans):
    for prev,cur in zip(plans,plans[1:]):
        if (cur.train_days[0]!=prev.train_days[0]
                or cur.train_days[-1]<=prev.train_days[-1]
                or cur.test_days[0]<=prev.test_days[-1]):
            raise ValueError('expanding training and disjoint increasing test spans required')


def plan_evaluation(spec):
    """Plan nested development-only chronological selection, no observations.

    Explicit >=3 outer and >=3 inner folds per outer training span; no
    implicit shortening for inadequate sessions. Whole scheduled sessions
    separate train and test. Inner folds stay entirely in outer training.
    Later development calibration is disjoint from all selection tests and
    embargoed after the last. No fixed validation or evaluator-held dates.
    Calendar plan does not prove observed coverage, independence or adequacy.
    """
    if (type(spec) is not EvaluationSpec or type(spec.outer) is not tuple
            or len(spec.outer)<3 or type(spec.embargo_sessions) is not int
            or spec.embargo_sessions<1):
        raise ValueError('explicit nested folds and positive embargo required')
    outer,inner = [],[]
    for item in spec.outer:
        if type(item) is not OuterFold or type(item.inner) is not tuple or len(item.inner)<3:
            raise ValueError('at least three explicit inner folds required')
        op = _fold(item.fold,spec.embargo_sessions)
        ip = tuple(_fold(f,spec.embargo_sessions) for f in item.inner)
        _expanding(ip)
        allowed = set(op.train_days)
        if any(not set(p.train_days+p.test_days).issubset(allowed) for p in ip):
            raise ValueError('inner folds must stay within outer training')
        outer.append(op)
        inner.append(ip)
    _expanding(outer)
    calibration = _span(spec.calibration)
    gap = _gap(outer[-1].test_days[-1],calibration[0],spec.embargo_sessions)
    return EvaluationPlan(tuple(outer),tuple(inner),calibration,gap,spec)


def _verify_table(actual, reference, expected_hash, *, names):
    # The stored hash alone is not evidence. Compare against an independently
    # rebuilt table from the supplied same-input witness, including exact keys,
    # typed empty schema and signed zero in the canonical fingerprint.
    if (not isinstance(actual,pd.DataFrame)
            or not isinstance(actual.index,pd.MultiIndex)
            or tuple(actual.index.names)!=names or not actual.index.is_unique
            or table_digest(actual)!=expected_hash):
        raise ValueError('dataset table differs from source replay')
    try:
        pd.testing.assert_frame_equal(actual,reference,check_exact=True,
                                      check_index_type=True,check_column_type=True)
    except AssertionError as exc:
        raise ValueError('dataset table differs from source replay') from exc


def _offset_token(delta):
    """Canonical exact offset in integer nanoseconds, including DST.

    Python timedelta and pandas Timedelta are supported. Do not use
    total_seconds(), float conversion or microsecond-only components
    for pandas values. Equivalent duration units have the same token.
    Unsupported duration types or resolutions fail closed.
    """
    if delta is None:
        return None
    if type(delta) is pd.Timedelta:
        raw = delta.asm8
        unit, count = np.datetime_data(raw.dtype)
        scale = {'s': 10**9, 'ms': 10**6, 'us': 10**3, 'ns': 1}
        if unit not in scale or np.isnat(raw):
            raise ValueError('unsupported timezone offset precision')
        return int(raw.view('i8')) * count * scale[unit]
    if type(delta) is timedelta:
        return ((delta.days * 86400 + delta.seconds) * 10**6 + delta.microseconds) * 1000
    raise ValueError('unsupported timezone offset type')


def _timestamp_token(value):
    # Identity of the represented label, not the timezone's full rule set.
    # The exact offset is essential even when UTC ticks and names match.
    tz = value.tzinfo
    identity = None if tz is None else (type(tz).__module__,type(tz).__qualname__,str(tz))
    return ('timestamp',str(value.asm8.dtype),int(value.asm8.view('i8')),
            identity,value.tzname(),_offset_token(value.utcoffset()),
            _offset_token(value.dst()),int(value.fold))


def _label_token(value):
    """Exact typed scalar identity, without mixed numeric coercion.

    Supported original-label domain is deliberately bounded. Python and
    NumPy integers share exact integer tokens; floats up to binary64 share
    hexadecimal float tokens. NaNs normalize within the float kind. Missing
    kinds, booleans, integer/float kinds and signed zero remain distinct.
    """
    if value is None:
        return ('none',)
    if value is pd.NA:
        return ('NA',)
    if value is pd.NaT:
        return ('NaT',)
    if isinstance(value,pd.Timestamp):
        return _timestamp_token(value)
    if isinstance(value,pd.Timedelta):
        return ('timedelta',str(value.asm8.dtype),int(value.asm8.view('i8')))
    if isinstance(value,(bool,np.bool_)):
        return ('bool',bool(value))
    if type(value) is int or isinstance(value,np.integer) and not isinstance(value,np.timedelta64):
        return ('int',int(value))
    if type(value) is float or isinstance(value,np.floating) and value.dtype.itemsize<=8:
        return ('float',float(value).hex())
    if type(value) is str:
        return ('str',value)
    if type(value) is bytes:
        return ('bytes',value)
    if type(value) is tuple:
        return ('tuple',tuple(_label_token(v) for v in value))
    raise ValueError('unsupported original decision label type')


def _index_token(index):
    if type(index) not in (pd.Index,pd.RangeIndex,pd.MultiIndex,
                           pd.DatetimeIndex,pd.TimedeltaIndex):
        raise ValueError('unsupported original decision index type')
    names = tuple(_label_token(n) for n in index.names)
    if type(index) is pd.MultiIndex:
        # Compare the actual levels and codes, not tuples that pandas may
        # materialize through a lossy conversion of mixed numeric levels.
        return (type(index),names,tuple(_index_token(v) for v in index.levels),
                tuple(tuple(int(c) for c in codes) for codes in index.codes))
    # Range start/stop/step and temporal frequency metadata are not row
    # labels. Compare materialized values, index type, dtype and names.
    # For temporal dtypes, also distinguish fixed-offset timezone metadata
    # even when there are no rows.
    dtype = index.dtype
    tz = getattr(dtype,'tz',None)
    timezone_metadata = (None if tz is None else
        (type(tz).__module__,type(tz).__qualname__,str(tz),
         _offset_token(tz.utcoffset(None)) if type(tz) is timezone else None))
    return (type(index),names,dtype,timezone_metadata,
            tuple(_label_token(v) for v in index))


def _verify_original_index(actual,reference):
    if _index_token(actual)!=_index_token(reference):
        raise ValueError('original decision labels differ from source replay')
    try:
        pd.testing.assert_index_equal(actual,reference,exact=True,check_exact=True)
    except AssertionError as exc:
        raise ValueError('original decision labels differ from source replay') from exc


def _replay(dataset,bars,decisions,context):
    """Rebuild all seven tables from an explicit synthetic input witness.

    Does not authenticate the witness. This is intentionally not a cheap
    envelope-only integrity check: arbitrary separately hashed tables cannot
    establish that their contents were generated from one input set.
    """
    if (type(dataset.feature_parameters) is not tuple
            or len(dataset.feature_parameters)!=5
            or type(dataset.outcome_spec) is not OutcomeSpec):
        raise ValueError('explicit feature parameters and outcome required')
    shape,trend,volatility,regime,multiframe = dataset.feature_parameters
    reference = build_synthetic_dataset(bars,decisions,
        snapshot_id=dataset.snapshot_id,price_representation=dataset.price_representation,
        spec=dataset.feature_spec,lineage=dataset.lineage,
        context_spec=dataset.context_spec,context=context,shape_spec=shape,
        trend_spec=trend,volatility_spec=volatility,regime_spec=regime,
        multiframe_spec=multiframe,outcome_spec=dataset.outcome_spec)
    if (dataset.predictor_schema!=reference.predictor_schema
            or dataset.feature_parameters!=reference.feature_parameters
            or dataset.helper_versions!=reference.helper_versions
            or type(dataset.scheduled_count) is not int
            or dataset.scheduled_count!=reference.scheduled_count
            or dataset.feature_hashes!=reference.feature_hashes
            or dataset.label_hash!=reference.label_hash
            or type(dataset.provenance) is not tuple
            or len(dataset.provenance)!=len(reference.provenance)):
        raise ValueError('dataset envelope differs from source replay')
    _verify_original_index(dataset.original_index,reference.original_index)
    hashes = dict(reference.feature_hashes)
    _verify_table(dataset.X,reference.X,hashes['X'],names=KEY_NAMES)
    for actual,expected in zip(dataset.provenance,reference.provenance):
        if type(actual) is not tuple or len(actual)!=2 or actual[0]!=expected[0]:
            raise ValueError('dataset provenance differs from source replay')
        name,table = actual
        _verify_table(table,expected[1],hashes[name],names=KEY_NAMES)
    _verify_table(dataset.labels,reference.labels,reference.label_hash,
                  names=LABEL_KEY_NAMES)
    return reference


def training_eligibility(dataset, plan, *, outer_index, inner_index,
                         bars, decisions, context):
    """Synthetic row-selection ledger with mandatory same-input replay.

    All three witness arguments are required (context=None when disabled).
    Verify supplied feature, provenance and outcome tables against a fresh
    invocation of the approved dataset builder with the declared recipe.
    Selection uses only the replayed, not caller-supplied, tables. The
    reviewed P2 builder enforces ready payload, cutoff, session, deadline,
    immutable-version and release semantics directly from the witness.
    Keep every supplied opportunity and purge labels with endpoint or
    release at/after next test opening, using the rebuilt plan only. Scope
    checks precede replay. Original caller index must be in the supported
    exact-label domain documented by _label_token and _index_token; unsupported
    labels fail closed, even when the stored and replayed tables agree.
    Timestamp labels bind storage ticks/unit, observed timezone type/name,
    exact offset, DST and fold, not the complete timezone rule database.
    Range construction and temporal frequency metadata are not row identities.

    This intentionally costs another feature build; no external label join,
    fitting, real admission or test data access. Caller-declared synthetic
    inputs are not authenticated originals. Identical outputs from different
    inputs are acceptable; this verifies consistency with the witness, not
    provenance of the witness or authorization. Future actual admission must
    independently bind a verified source and recipe before any data reading.
    No claim of adequate sample coverage or production speed.
    """
    if type(plan) is not EvaluationPlan:
        raise ValueError('valid evaluation plan required')
    canonical = plan_evaluation(plan.spec)
    if canonical!=plan:
        raise ValueError('valid evaluation plan required')
    # Equality can admit an equal-valued float scalar. Never use caller
    # derived fields for scope or arithmetic; retain Python integer ticks.
    if type(outer_index) is not int or not 0<=outer_index<len(canonical.outer):
        raise ValueError('invalid outer fold index')
    if inner_index is None:
        fold = canonical.outer[outer_index]
    else:
        choices = canonical.inner[outer_index]
        if type(inner_index) is not int or not 0<=inner_index<len(choices):
            raise ValueError('invalid inner fold index')
        fold = choices[inner_index]
    if type(dataset) is not SyntheticDataset or dataset.schema_version!=DATASET_VERSION:
        raise ValueError('synthetic dataset required')
    s,l = dataset.feature_spec,dataset.lineage
    grid_for(s,l)
    if l.partition!='development' or s.day not in fold.train_days:
        raise ValueError('dataset outside selected training sessions')
    ref = _replay(dataset,bars,decisions,context)
    reasons = []
    for state,end,known in zip(ref.labels.outcome_state,ref.labels.target_end,
                               ref.labels.outcome_available_at):
        if state!='ready':
            reasons.append('label_unavailable')
        elif (end.as_unit('ns').value>=fold.first_test_open_ns
              or known.as_unit('ns').value>=fold.first_test_open_ns):
            reasons.append('purged_at_test_boundary')
        else:
            reasons.append('eligible')
    out = pd.DataFrame(index=ref.X.index.copy(deep=True))
    out['training_state'] = pd.array(reasons,dtype='string[python]')
    out['eligible'] = pd.array([r=='eligible' for r in reasons],dtype='boolean')
    return out
