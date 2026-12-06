"""Synthetic-only dataset contract. Not a data reader or training authorization."""
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
from math import isfinite

import numpy as np
import pandas as pd

from candle_features import OHLC
from external_context_features import utc_ticks
from research_integration import (BAR_COLUMNS, BASE_FEATURES, BOOL_COLUMNS,
    CATEGORY_COLUMNS, CONTEXT_NUMERIC, grid_for, require_text, schema)
from research_shape_integration import SHAPE_COLUMNS
from research_trend_integration import TREND_COLUMNS
from research_volatility_integration import VOLATILITY_COLUMNS
from research_regime_integration import REGIME_COLUMNS, REGIME_STATE_COLUMNS
from research_multiframe_integration import (MULTIFRAME_COLUMNS,
    MULTIFRAME_SCHEMA_VERSION, build_multiframe_candidate)
from research_outcomes import OUTPUT as OUTCOME_COLUMNS, direction_outcomes

DATASET_VERSION = 'synthetic-window-dataset-v2'
KEY_NAMES = ('snapshot_id','source','instrument','session_day','window_open',
             'native_minutes','bar_close_ns','cutoff_ns')
LABEL_KEY_NAMES = KEY_NAMES+('horizon_minutes',)


def _key_index(keys, *, labels=False):
    names = LABEL_KEY_NAMES if labels else KEY_NAMES
    arrays = [pd.Index([key[i] for key in keys],
                       dtype='object' if i<5 else 'int64')
              for i in range(len(names))]
    return pd.MultiIndex.from_arrays(arrays,names=names)


@dataclass(frozen=True)
class SyntheticDataset:
    # Frozen envelope; pandas tables are mutable, not a sealed artifact.
    X: pd.DataFrame
    provenance: tuple
    labels: pd.DataFrame | None
    feature_hashes: tuple
    label_hash: str | None
    predictor_schema: tuple
    original_index: pd.Index
    snapshot_id: str
    lineage: object
    feature_spec: object
    context_spec: object
    feature_parameters: tuple
    helper_versions: tuple
    price_representation: str
    outcome_spec: object
    scheduled_count: int
    schema_version: str = DATASET_VERSION


def predictor_schema(context_enabled):
    if type(context_enabled) is not bool:
        raise ValueError('explicit Python bool context mode required')
    names = (BASE_FEATURES+(CONTEXT_NUMERIC if context_enabled else ())+
             SHAPE_COLUMNS+TREND_COLUMNS+VOLATILITY_COLUMNS+REGIME_COLUMNS+
             MULTIFRAME_COLUMNS)
    booleans = set(BOOL_COLUMNS+SHAPE_COLUMNS)
    strings = set(CATEGORY_COLUMNS+REGIME_STATE_COLUMNS)
    strings.update(n for n in MULTIFRAME_COLUMNS
                   if n.endswith('_direction') or n.endswith('__agreement_state'))
    return tuple((n,'boolean' if n in booleans else
                  'string[python]' if n in strings else 'float64') for n in names)


def represented_bars(bars, representation):
    """Explicit boundary before numeric conversion.

    represented_numeric accepts already represented synthetic values only;
    it cannot authenticate precision lost before this call.
    decimal_exact_float64 accepts only original Decimal scalar OHLC and
    converts only when every price is exactly representable, positive and
    finite. No unit rescaling, decimal rounding or string inference.
    """
    schema(bars,BAR_COLUMNS,'bars')
    if type(representation) is not str or representation not in (
            'represented_numeric','decimal_exact_float64'):
        raise ValueError('explicit supported price representation required')
    if representation=='represented_numeric':
        return bars
    out = bars.copy(deep=True)
    for name in OHLC:
        values = []
        for value in bars[name]:
            if type(value) is not Decimal or not value.is_finite() or value<=0:
                raise ValueError('original positive finite Decimal price required')
            try:
                x = float(value)
            except (OverflowError, ValueError) as exc:
                raise ValueError('Decimal price outside exact float64 domain') from exc
            if not isfinite(x) or Decimal.from_float(x)!=value:
                raise ValueError('Decimal price outside exact float64 domain')
            values.append(x)
        out[name] = np.asarray(values,dtype='float64')
    return out


def _scalar(value):
    """Typed canonical serialization for the supported table values only."""
    if value is None or value is pd.NA or value is pd.NaT:
        return ['missing']
    if isinstance(value,pd.Timestamp):
        if value.tzinfo is None:
            raise ValueError('naive timestamp in dataset table')
        return ['utc_ns',str(value.as_unit('ns').value)]
    if isinstance(value,(bool,np.bool_)):
        return ['bool',bool(value)]
    if isinstance(value,(int,np.integer)):
        return ['int',str(int(value))]
    if isinstance(value,(float,np.floating)):
        x = float(value)
        if np.isnan(x):
            return ['missing']
        if not isfinite(x):
            raise ValueError('nonfinite dataset value')
        return ['float64',x.hex()]
    if type(value) is str:
        return ['str',value]
    if type(value) is tuple:
        return ['tuple',[_scalar(v) for v in value]]
    raise ValueError('unsupported dataset table scalar')


def table_digest(table):
    """Digest ordered keys, names, column and index-level dtypes and values.

    NaN/NA/None normalize; text must be strictly UTF-8 encodable.
    Unicode scalar values are preserved, without Unicode normalization.

    This is a table fingerprint, not a signature, source authentication,
    full experiment identity or authorization. Original caller index labels
    are retained separately and are not part of the fingerprint.
    """
    if not isinstance(table,pd.DataFrame) or not table.columns.is_unique:
        raise ValueError('unique table columns required')
    h = sha256()
    def feed(item):
        # Strict UTF-8 rejects surrogate code points everywhere in the
        # serialized record, including nested tuples and header strings.
        # ensure_ascii=True would collapse a supplementary code point and
        # an explicit surrogate pair into the same escaped JSON bytes.
        try:
            payload = json.dumps(item,ensure_ascii=False,separators=(',',':'),
                                 allow_nan=False).encode('utf-8',errors='strict')
        except UnicodeEncodeError as exc:
            raise ValueError('dataset text must contain only Unicode scalar values') from exc
        h.update(payload+b'\n')
    index_dtypes = ([repr(level.dtype) for level in table.index.levels]
                    if isinstance(table.index,pd.MultiIndex)
                    else [repr(table.index.dtype)])
    feed([DATASET_VERSION,list(table.index.names),index_dtypes,
          [[n,repr(d)] for n,d in zip(table.columns,table.dtypes)]])
    for key,row in zip(table.index,table.itertuples(index=False,name=None)):
        feed([_scalar(key),[_scalar(v) for v in row]])
    return h.hexdigest()


def _rekey(table, old, new):
    if not table.index.equals(old):
        raise ValueError('unaligned decision table')
    out = table.copy(deep=True)
    out.index = new.copy(deep=True)
    return out


def build_synthetic_dataset(bars, decisions, *, snapshot_id, price_representation,
        spec, lineage, context_spec, context, shape_spec, trend_spec,
        volatility_spec, regime_spec, multiframe_spec, outcome_spec):
    """Build features and optional separate outcomes from the same raw inputs.

    Synthetic declarations only: no real-data adapter, loaders, model fit,
    admission, account access or network. Snapshot ID is a caller-declared
    synthetic namespace, not proof of a snapshot digest. All input windows
    are checked by the reviewed builders. Stable opportunity keys are based
    on snapshot/source/instrument/window/cadence and exact close/cutoff ticks,
    not caller-local decision IDs or future labels. No fold/label in X.
    A partial scheduled prefix is retained as such, with full scheduled_count.
    Label keys append explicit horizon. There is no externally supplied
    mutable feature/label join: both ledgers are built from the same bars and
    decisions, alignment is checked before rekeying. Changing evaluation_asof
    cannot affect feature tables for valid inputs. No cross-window aggregation
    or model preprocessing; downstream concatenation must reject duplicate
    keys and freeze compatible schemas/specs independently.
    """
    require_text(snapshot_id,'snapshot ID',synthetic=True)
    grid_for(spec,lineage)
    b = represented_bars(bars,price_representation)
    f = build_multiframe_candidate(b,decisions,spec=spec,lineage=lineage,
        context_spec=context_spec,context=context,shape_spec=shape_spec,
        trend_spec=trend_spec,volatility_spec=volatility_spec,
        regime_spec=regime_spec,multiframe_spec=multiframe_spec)
    v = f.regime.volatility
    t = v.trend
    base = t.candidate
    expected = predictor_schema(context_spec is not None)
    if base.schema_version!=MULTIFRAME_SCHEMA_VERSION or list(base.X.columns)!=[
            n for n,_ in expected]:
        raise ValueError('unexpected predictor schema')
    for name,dtype in expected:
        actual = base.X[name].dtype
        if dtype=='string[python]':
            valid = isinstance(actual,pd.StringDtype) and actual.storage=='python'
        else:
            valid = actual==pd.api.types.pandas_dtype(dtype)
        if not valid:
            raise ValueError('unexpected predictor dtype')
    dt = utc_ticks(base.decisions['bar_close'],'decision close')
    dc = utc_ticks(base.decisions['cutoff'],'decision cutoff')
    prefix = (snapshot_id,lineage.source,lineage.instrument,spec.day.isoformat(),
              spec.window_open,spec.minutes)
    keys = [prefix+(a,c) for a,c in zip(dt,dc)]
    index = _key_index(keys)
    if not index.is_unique:
        raise ValueError('duplicate opportunity key')
    old = base.X.index
    X = _rekey(base.X,old,index)
    meta = base.decisions.copy(deep=True)
    meta.insert(0,'local_decision_id',old.to_numpy(copy=True))
    tables = (('decisions',meta),('trend',t.history),('volatility',v.history),
              ('regime',f.regime.history),('multiframe',f.history))
    provenance = tuple((n,_rekey(table,old,index)) for n,table in tables)
    hashes = tuple((n,table_digest(table)) for n,table in (('X',X),)+provenance)
    labels = None
    label_hash = None
    if outcome_spec is not None:
        z = direction_outcomes(b,decisions,spec=spec,lineage=lineage,
                               outcome_spec=outcome_spec)
        if (list(z.labels.columns)!=list(OUTCOME_COLUMNS)
                or z.spec!=base.spec or z.lineage!=base.lineage
                or z.scheduled_count!=base.scheduled_count
                or not z.original_index.equals(base.original_index)
                or utc_ticks(z.labels['origin_close_time'],'label origin')!=dt
                or utc_ticks(z.labels['decision_cutoff'],'label cutoff')!=dc):
            raise ValueError('outcomes do not match opportunity grid')
        label_index = _key_index(
            [k+(outcome_spec.horizon_minutes,) for k in keys],labels=True)
        labels = _rekey(z.labels,old,label_index)
        label_hash = table_digest(labels)
    return SyntheticDataset(X,provenance,labels,hashes,label_hash,expected,
        base.original_index.copy(deep=True),snapshot_id,lineage,spec,context_spec,
        (t.shape_spec,t.trend_spec,v.volatility_spec,f.regime.regime_spec,
         f.multiframe_spec),base.helper_versions,price_representation,
        outcome_spec,base.scheduled_count)
