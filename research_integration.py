"""Opt-in synthetic feature adapter; no real-data admission, labels or fitting."""
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from candle_features import GEOMETRY_VERSION, OHLC, FRACTIONS, exact_price, geometry, price_kind
from level_features import LEVEL_VERSION, NUMERIC, FLAGS, levels
from external_context_features import CONTEXT_VERSION, external_asof, utc_ticks
from warehouse_plan import EMBARGO, IST, calendar_day, split

SCHEMA_VERSION = 'synthetic-candidate-frame-v1'
BAR_COLUMNS = ('timestamp','available_at','version_id',*OHLC)
DECISION_COLUMNS = ('decision_id','bar_close','cutoff')
CONTEXT_COLUMNS = ('observation_time','available_at','version_id','value')
GEOMETRY_NUMERIC = tuple('geometry__'+name for name in FRACTIONS)
LEVEL_NUMERIC = tuple('levels__'+name for name in NUMERIC)
BOOL_COLUMNS = ('geometry__zero_range',)+tuple('levels__'+name for name in FLAGS)
CATEGORY_COLUMNS = ('levels__close_state',)
CONTEXT_NUMERIC = ('context__value','context__observation_age_seconds',
                   'context__release_age_seconds')
BASE_FEATURES = GEOMETRY_NUMERIC+LEVEL_NUMERIC+BOOL_COLUMNS+CATEGORY_COLUMNS
NS = 1000000000


@dataclass(frozen=True)
class FeatureSpec:
    minutes: int
    lookback: int
    day: date
    window_open: str


@dataclass(frozen=True)
class SyntheticLineage:
    fixture_id: str
    source: str
    instrument: str
    unit: str
    normalization: str
    release_basis: str
    partition: str
    fold: str


@dataclass(frozen=True)
class ContextSpec:
    series: str
    source: str
    unit: str
    max_age_seconds: int


@dataclass(frozen=True)
class CandidateFrame:
    # Frames are independent mutable copies, not a sealed training artifact.
    X: pd.DataFrame
    decisions: pd.DataFrame
    original_index: pd.Index
    spec: FeatureSpec
    lineage: SyntheticLineage
    context_spec: ContextSpec | None
    schema_version: str
    helper_versions: tuple
    scheduled_count: int


def require_text(value, name, *, synthetic=False):
    if (type(value) is not str or not value.strip() or value != value.strip()
            or (synthetic and (not value.startswith('synthetic:') or len(value)<=10))):
        raise ValueError(f'invalid {name}')


def schema(frame, columns, name):
    if (not isinstance(frame,pd.DataFrame) or not frame.columns.is_unique
            or set(frame.columns)!=set(columns)):
        raise ValueError(f'invalid {name} columns')


def identifiers(series, name):
    ids = list(series)
    for value in ids:
        require_text(value,name)
    if len(set(ids))!=len(ids):
        raise ValueError(f'duplicate {name}')
    return ids


def grid_for(spec, lineage):
    if type(spec) is not FeatureSpec or type(lineage) is not SyntheticLineage:
        raise ValueError('explicit synthetic spec and lineage required')
    if type(spec.minutes) is not int or spec.minutes not in (1,5):
        raise ValueError('native cadence must be 1 or 5')
    if type(spec.lookback) is not int or spec.lookback<1:
        raise ValueError('lookback must be a positive integer')
    if type(spec.day) is not date:
        raise ValueError('explicit calendar date required')
    for name in ('fixture_id','source','instrument'):
        require_text(getattr(lineage,name),name,synthetic=True)
    for name in ('unit','fold','partition','normalization','release_basis'):
        require_text(getattr(lineage,name),name)
    require_text(spec.window_open,'window_open')
    if (lineage.normalization!='represented_numeric_no_rescale'
            or lineage.release_basis!='synthetic_clock'):
        raise ValueError('only declared synthetic represented inputs supported')
    schedule = calendar_day(spec.day)
    if (schedule['regime']!='pre-CAS' or spec.day in EMBARGO
            or split(spec.day) not in ('development','validation')
            or lineage.partition!=split(spec.day)):
        raise ValueError('ineligible synthetic window partition or regime')
    matches = [(a,b) for a,b in schedule['windows'] if a==spec.window_open]
    if len(matches)!=1:
        raise ValueError('one registered window origin required')
    start,end = matches[0]
    opening = pd.Timestamp(f'{spec.day} {start}',tz=IST).tz_convert('UTC').as_unit('ns')
    closing = pd.Timestamp(f'{spec.day} {end}',tz=IST).tz_convert('UTC').as_unit('ns')
    step = spec.minutes*60*NS
    grid = list(range(opening.value+step,closing.value+1,step))
    return opening.value, closing.value, step, grid


def validate_prices(bars):
    # Whole-batch validation only: do not derive features from unreleased rows.
    cols = [bars[c] for c in OHLC]
    kinds = [price_kind(c.dtype) for c in cols]
    if any(c.isna().any() for c in cols):
        raise ValueError('missing OHLC price')
    for row in zip(*cols):
        o,h,l,c = (exact_price(v,k) for v,k in zip(row,kinds))
        if not 0<l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('invalid OHLC bounds')


def build_candidate_frame(bars, decisions, *, spec, lineage, context_spec, context):
    """Return namespaced X, decision metadata and provenance, never outcomes.

    Synthetic-only, one fixture/source/instrument/partition/fold/native cadence
    and one registered trading window per call. No real-data authentication.
    Bars have one immutable version per native close, unique version IDs and
    actual synthetic release instants; missing scheduled bars are allowed.
    Explicit decisions cover a contiguous prefix of the scheduled window,
    one unique ID per close, cutoff in [close, close+native step). A partial
    prefix is intentional; scheduled_count reports the full window size.
    Inputs may contain later valid bars, but no bar closing after the evaluated
    close contributes to its features. Comparisons use exact UTC integer ticks.

    Geometry requires the current version released by cutoff. Prior levels
    require the current and ALL preceding lookback native slots in this
    window released by cutoff. No stale substitution or gap compression.
    A dependency can recover after a delayed release; it cannot retroactively
    change a prior decision. Unavailable combines absent and unreleased at
    decision time, since their retrospective distinction is not then known.
    Warmup and flat/zero-width geometry are distinct. All opportunities retained.
    Whole inputs validated first; invalid future inputs may reject the batch.

    Optional context is one explicitly named synthetic series, restricted to
    event instants in this same registered window (no pre-roll or cross-fold
    history). Releases can be later; selection is as of cutoff, even when the
    price block is unavailable. Context is independent and is not authorization
    to use a row for training. Context state and stable source version ID are
    metadata, not predictors. No context enabled unless both arguments supplied.
    X contains only declared numeric, nullable boolean and string feature
    columns. No future labels, target-end times, IDs, receipts or timestamps in X.
    Original decision labels retained separately; alignment by unique ID.
    Represented numeric units unchanged; no conversion, imputation or estimator.
    """
    opening,closing,step,grid = grid_for(spec,lineage)
    schema(bars,BAR_COLUMNS,'bars')
    schema(decisions,DECISION_COLUMNS,'decisions')
    bar_ids = identifiers(bars['version_id'],'bar version ID')
    ids = identifiers(decisions['decision_id'],'decision ID')
    bt = utc_ticks(bars['timestamp'],'bar close')
    ba = utc_ticks(bars['available_at'],'bar release')
    dt = utc_ticks(decisions['bar_close'],'decision close')
    dc = utc_ticks(decisions['cutoff'],'decision cutoff')
    if any(a>=b for a,b in zip(bt,bt[1:])):
        raise ValueError('bars must have strictly increasing unique closes')
    grid_set = set(grid)
    if any(t not in grid_set for t in bt):
        raise ValueError('bar outside registered native window')
    if any(a<t for a,t in zip(ba,bt)):
        raise ValueError('bar release precedes close')
    if len(dt)>len(grid) or dt!=grid[:len(dt)]:
        raise ValueError('decisions must cover a contiguous scheduled prefix')
    if any(not t<=c<t+step for t,c in zip(dt,dc)):
        raise ValueError('decision cutoff outside native opportunity interval')
    validate_prices(bars)
    pos = {t:i for i,t in enumerate(bt)}
    index = pd.Index(ids,dtype='object',name='decision_id')
    numeric = GEOMETRY_NUMERIC+LEVEL_NUMERIC
    payload = {name:[] for name in BASE_FEATURES}
    meta = {name:[] for name in ('bar_state','levels_state','bar_version_id')}
    for i,(t,cutoff) in enumerate(zip(dt,dc)):
        j = pos.get(t)
        current = j is not None and ba[j]<=cutoff
        g = None
        lev = None
        state = 'current_unavailable'
        if current:
            g = geometry(bars.iloc[[j]])
            if i<spec.lookback:
                state = 'warmup'
            else:
                history = [pos.get(t-k*step) for k in range(spec.lookback, -1, -1)]
                if any(p is None or ba[p]>cutoff for p in history):
                    state = 'history_unavailable'
                else:
                    lev = levels(bars.iloc[history],minutes=spec.minutes,lookback=spec.lookback)
                    state = 'ready'
        for name in FRACTIONS:
            payload['geometry__'+name].append(np.nan if g is None else g[name].iat[0])
        payload['geometry__zero_range'].append(None if g is None else g['zero_range'].iat[0])
        for name in NUMERIC:
            payload['levels__'+name].append(np.nan if lev is None else lev[name].iat[-1])
        for name in (*FLAGS,'close_state'):
            payload['levels__'+name].append(None if lev is None else lev[name].iat[-1])
        meta['bar_state'].append('ready' if current else 'unavailable')
        meta['levels_state'].append(state)
        meta['bar_version_id'].append(bar_ids[j] if current else None)

    X = pd.DataFrame(index=index)
    for name in numeric:
        X[name] = np.asarray(payload[name],dtype='float64')
    for name in BOOL_COLUMNS:
        X[name] = pd.array(payload[name],dtype='boolean')
    for name in CATEGORY_COLUMNS:
        X[name] = pd.array(payload[name],dtype='string[python]')
    m = pd.DataFrame(index=index.copy(deep=True))
    m['bar_close'] = pd.to_datetime(dt,unit='ns',utc=True)
    m['cutoff'] = pd.to_datetime(dc,unit='ns',utc=True)
    for name,values in meta.items():
        m[name] = pd.array(values,dtype='string[python]')

    if (context_spec is None)!=(context is None):
        raise ValueError('context specification and observations must be paired')
    versions = (GEOMETRY_VERSION,LEVEL_VERSION)
    if context_spec is None:
        m['context_state'] = pd.array(['disabled']*len(dt),dtype='string[python]')
        m['context_version_id'] = pd.array([None]*len(dt),dtype='string[python]')
    else:
        if type(context_spec) is not ContextSpec:
            raise ValueError('explicit context specification required')
        for name in ('series','source'):
            require_text(getattr(context_spec,name),name,synthetic=True)
        require_text(context_spec.unit,'context unit')
        schema(context,CONTEXT_COLUMNS,'context')
        version_ids = identifiers(context['version_id'],'context version ID')
        et = utc_ticks(context['observation_time'],'context observation')
        if any(not opening<=t<=closing for t in et):
            raise ValueError('context event outside permitted window')
        out = external_asof(decisions['cutoff'],context,max_age_seconds=context_spec.max_age_seconds)
        for name,field in zip(CONTEXT_NUMERIC,('context_value','observation_age_seconds','release_age_seconds')):
            X[name] = out[field].to_numpy(dtype='float64')
        m['context_state'] = pd.array(out['context_state'],dtype='string[python]')
        m['context_version_id'] = pd.array(
            [None if pd.isna(p) else version_ids[int(p)] for p in out['source_position']],
            dtype='string[python]')
        versions += (CONTEXT_VERSION,)
    return CandidateFrame(X,m,decisions.index.copy(),spec,lineage,context_spec,
                          SCHEMA_VERSION,versions,len(grid))
