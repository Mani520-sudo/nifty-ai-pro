"""Separate synthetic close-to-close outcomes; never model inputs or fills."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from candle_features import exact_price, price_kind
from external_context_features import utc_ticks
from research_integration import (BAR_COLUMNS, DECISION_COLUMNS, NS, FeatureSpec,
                                  SyntheticLineage, grid_for, identifiers, schema,
                                  validate_prices)

OUTCOME_VERSION = 'synthetic-direction-outcomes-v1'
OUTPUT = ('origin_close_time','decision_cutoff','target_end','outcome_state',
          'origin_close','target_close','future_return','movement','target',
          'outcome_available_at','origin_version_id','target_version_id',
          'dependency_version_ids')


@dataclass(frozen=True)
class OutcomeSpec:
    horizon_minutes: int
    deadline: pd.Timestamp
    evaluation_asof: pd.Timestamp


@dataclass(frozen=True)
class DirectionOutcomes:
    # Separate mutable table, not an authenticated training artifact.
    labels: pd.DataFrame
    original_index: pd.Index
    spec: FeatureSpec
    lineage: SyntheticLineage
    outcome_spec: OutcomeSpec
    schema_version: str
    scheduled_count: int


def instant(value, name):
    if type(value) is not pd.Timestamp or value.tzinfo is None:
        raise ValueError(f'{name} must be a timezone-aware Timestamp')
    try:
        return value.tz_convert('UTC').as_unit('ns').value
    except (OverflowError, ValueError) as exc:
        raise ValueError(f'{name} outside UTC nanosecond range') from exc


def finite_float(value):
    try:
        x = float(value)
    except OverflowError as exc:
        raise ValueError('outcome outside finite float64 range') from exc
    if not np.isfinite(x):
        raise ValueError('outcome outside finite float64 range')
    return x


def direction_outcomes(bars, decisions, *, spec, lineage, outcome_spec):
    """Return outcome labels separately, keyed by the original decision IDs.

    Same synthetic immutable-bar, one-window, fixture, partition and fold
    contract as P1. One version per native close. One decision per scheduled
    prefix slot, with close <= cutoff < next native close. All cutoffs must
    be at or before the explicit evaluation_asof. Horizon is elapsed minutes
    from the origin close, not from cutoff, and must be an integral number
    of native bars from the allowed 1/5/10/15/30-minute horizons.
    Deadline is explicit within the registered window, inclusive of the
    endpoint. No cross-window, cross-fold or cross-partition labels.

    Every decision remains in the table. Deterministic target_end is the
    planned endpoint, even for rejected outcomes. State precedence:
    outside_window, after_deadline, origin_unavailable (at original cutoff),
    target_not_reached (at evaluation_asof), outcome_unavailable (any missing
    or unreleased intervening/target slot), ready. Missing and unreleased
    versions are deliberately not distinguished. A late origin never becomes
    eligible for its past decision, even if it is available at evaluation.
    All payload fields are missing unless ready. For ready rows,
    outcome_available_at is the latest release among origin, every intervening
    native bar and target. All those version IDs are retained as an ordered
    immutable tuple, along with endpoint IDs. No label uses release after
    evaluation_asof. Eligibility may change for a later evaluation_asof, but
    this function never changes or returns a feature matrix.

    Future return is (target close - origin close) / origin close on exact
    represented prices, rounded only at emission. Movement is exact -1/0/1
    (not sign of rounded return); binary target is 1 for up, 0 for flat/down.
    Displayed endpoint prices are float64, not an exact price serialization.
    Origin close is a measurement, NOT a fill at decision cutoff. Outcomes
    measure index direction only, not option returns or trading profitability.
    Whole inputs are validated first, including malformed future rows.
    Synthetic assertions do not authenticate actual data or source rights.
    """
    opening,closing,step,grid = grid_for(spec,lineage)
    if type(outcome_spec) is not OutcomeSpec:
        raise ValueError('explicit outcome specification required')
    horizon = outcome_spec.horizon_minutes
    if type(horizon) is not int or horizon not in (1,5,10,15,30) or horizon%spec.minutes:
        raise ValueError('unsupported elapsed horizon for native cadence')
    deadline = instant(outcome_spec.deadline,'deadline')
    asof = instant(outcome_spec.evaluation_asof,'evaluation_asof')
    if not opening<=deadline<=closing:
        raise ValueError('deadline outside registered window')
    schema(bars,BAR_COLUMNS,'bars')
    schema(decisions,DECISION_COLUMNS,'decisions')
    versions = identifiers(bars['version_id'],'bar version ID')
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
    if any(not t<=c<t+step or c>asof for t,c in zip(dt,dc)):
        raise ValueError('invalid decision cutoff or evaluation precedes decision')
    validate_prices(bars)
    close_kind = price_kind(bars['close'].dtype)
    closes = [exact_price(v,close_kind) for v in bars['close']]
    pos = {t:i for i,t in enumerate(bt)}
    count = horizon//spec.minutes
    data = {name:[] for name in OUTPUT}
    for t,cutoff in zip(dt,dc):
        end = t+count*step
        j = pos.get(t)
        payload = (None,)*9
        if end not in grid_set:
            state = 'outside_window'
        elif end>deadline:
            state = 'after_deadline'
        elif j is None or ba[j]>cutoff:
            state = 'origin_unavailable'
        elif end>asof:
            state = 'target_not_reached'
        else:
            path = [pos.get(t+k*step) for k in range(count+1)]
            if any(p is None or ba[p]>asof for p in path):
                state = 'outcome_unavailable'
            else:
                k = path[-1]
                a,b = closes[j],closes[k]
                movement = int(b>a)-int(b<a)
                state = 'ready'
                payload = (finite_float(a),finite_float(b),finite_float((b-a)/a),
                           movement,int(movement>0),max(ba[p] for p in path),
                           versions[j],versions[k],tuple(versions[p] for p in path))
        for name,value in zip(OUTPUT,(t,cutoff,end,state,*payload)):
            data[name].append(value)
    index = pd.Index(ids,dtype='object',name='decision_id')
    result = pd.DataFrame(index=index)
    for name in OUTPUT:
        vals = data[name]
        if name in ('origin_close_time','decision_cutoff','target_end','outcome_available_at'):
            ticks = np.asarray([np.iinfo('int64').min if v is None else v for v in vals],dtype='int64')
            result[name] = pd.to_datetime(ticks,unit='ns',utc=True)
        elif name in ('origin_close','target_close','future_return'):
            result[name] = np.asarray(vals,dtype='float64')
        elif name in ('movement','target'):
            result[name] = pd.array(vals,dtype='Int8')
        elif name=='dependency_version_ids':
            result[name] = pd.Series(vals,index=index,dtype='object')
        else:
            result[name] = pd.array(vals,dtype='string[python]')
    return DirectionOutcomes(result,decisions.index.copy(),spec,lineage,outcome_spec,
                             OUTCOME_VERSION,len(grid))
