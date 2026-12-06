"""Experimental point-in-time scalar context selection; not data admission."""
import numpy as np
import pandas as pd

from candle_features import exact_price, price_kind

CONTEXT_VERSION = 'external-observation-asof-v1'
OUTPUT = ('context_value', 'observation_age_seconds', 'release_age_seconds',
          'source_position', 'context_state')
NS = {'s':1000000000, 'ms':1000000, 'us':1000, 'ns':1}


def utc_ticks(series, name):
    if (not isinstance(series, pd.Series)
            or not isinstance(series.dtype, pd.DatetimeTZDtype)
            or series.isna().any()):
        raise ValueError(f'{name} must be a nonmissing timezone-aware Series')
    scale = NS[series.dtype.unit]
    return [int(v)*scale for v in series.array.asi8]


def external_asof(decisions, observations, *, max_age_seconds):
    """Select one scalar observation version at each explicit decision instant.

    Decisions are a timezone-aware Series ordered nondecreasingly; repeated
    instants and labels are supported. Observations are a DataFrame for ONE
    caller-defined series with observation_time, available_at and value.
    observation_time is the actual end/effective instant of the measured
    observation, not a future forecast target. available_at is the first
    instant the particular version was usable. It must not precede the
    observation. Reject duplicate (observation_time, available_at) pairs,
    even if their values match; no ambiguous revision ordering.
    Both times must be timezone-aware. Input observation order is arbitrary.

    Among versions released at or before a decision, select the largest
    observation time, then the latest available_at for that observation.
    Older-period revisions never displace newer observed periods. Require
    observation age <= explicitly supplied nonnegative integer max_age_seconds
    (inclusive, no default). No stale fallback, forward fill beyond that age,
    interpolation, or future versions. This is wall-clock elapsed age, not
    exchange-session age. A repeated decision produces the same result.
    Output: rounded finite float64 value and two elapsed ages in seconds,
    nullable Int64 zero-based input source row position (not a stable ID),
    and nonnullable string state ready/not_yet_available/stale.
    All measurements and position missing unless ready. Values may be signed
    or zero (including the sign of floating zero). Selection and staleness
    use exact integer epoch nanoseconds,
    including mixed resolutions; ages are rounded only at emission.
    Caller establishes source identity, lineage, availability evidence,
    rights, admission and decision cutoffs. No fetch, NLP, forecast or signal.
    Whole inputs validated before selection; valid-prefix causality does not
    imply that invalid future input is ignored.
    """
    if type(max_age_seconds) is not int or max_age_seconds < 0:
        raise ValueError('max_age_seconds must be a nonnegative Python integer')
    if not isinstance(observations,pd.DataFrame) or not observations.columns.is_unique:
        raise ValueError('observations must be a DataFrame with unique columns')
    if not {'observation_time','available_at','value'}.issubset(observations.columns):
        raise ValueError('missing observation columns')
    d = utc_ticks(decisions,'decisions')
    if any(a>b for a,b in zip(d,d[1:])):
        raise ValueError('decisions must be nondecreasing')
    t = utc_ticks(observations['observation_time'],'observation_time')
    a = utc_ticks(observations['available_at'],'available_at')
    if any(release<event for event,release in zip(t,a)):
        raise ValueError('availability precedes observation')
    if len(set(zip(t,a))) != len(t):
        raise ValueError('duplicate observation version')
    values = observations['value']
    kind = price_kind(values.dtype)
    if values.isna().any():
        raise ValueError('missing observation value')
    # Selection performs no arithmetic on a source float. Fraction would
    # erase the sign of zero; direct widening preserves its binary value.
    v = [float(x) if kind == 'float' else float(exact_price(x,kind))
         for x in values]
    if not all(np.isfinite(x) for x in v):
        raise ValueError('nonfinite observation value')
    order = sorted(range(len(t)),key=lambda i:(a[i],t[i]))
    cursor = 0
    best = None
    limit = max_age_seconds*1000000000
    data = {name:[] for name in OUTPUT}
    for now in d:
        while cursor<len(order) and a[order[cursor]]<=now:
            j = order[cursor]
            if best is None or (t[j],a[j])>(t[best],a[best]):
                best = j
            cursor += 1
        if best is None:
            row = (np.nan,np.nan,np.nan,None,'not_yet_available')
        elif now-t[best]>limit:
            row = (np.nan,np.nan,np.nan,None,'stale')
        else:
            row = (v[best],(now-t[best])/1000000000,
                   (now-a[best])/1000000000,best,'ready')
        for name,value in zip(OUTPUT,row):
            data[name].append(value)
    out = pd.DataFrame(index=decisions.index)
    for name in OUTPUT[:3]:
        out[name] = np.asarray(data[name],dtype='float64')
    out['source_position'] = pd.array(data['source_position'],dtype='Int64')
    out['context_state'] = pd.array(data['context_state'],dtype='string[python]')
    return out
