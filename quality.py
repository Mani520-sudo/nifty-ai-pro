"""Audit closed bars against an explicit exchange schedule. Never infer prices."""
from datetime import date
import numpy as np
import pandas as pd

ZONE = 'Asia/Kolkata'
OHLC = ['open', 'high', 'low', 'close']


def aware(value):
    ts = pd.Timestamp(value)
    if pd.isna(ts) or ts.tzinfo is None:
        raise ValueError('timestamp requires an explicit offset')
    return ts.tz_convert(ZONE)


def prices(frame):
    values = frame[OHLC].apply(pd.to_numeric, errors='raise')
    if values.empty:
        return values.astype(float)  # Preserve the empty grid for calendar-based missing-session checks.
    if not np.isfinite(values).all().all() or (values <= 0).any().any():
        raise ValueError('invalid price')
    if ((values.high != values.max(axis=1)) | (values.low != values.min(axis=1))).any():
        raise ValueError('invalid OHLC bounds')
    return values


def expected(calendar, start, end, minutes):
    """Rows: date, open, close, status, source. Times are local exchange times."""
    if minutes not in (1, 5) or start > end:
        raise ValueError('invalid interval or period')
    grid = pd.DatetimeIndex([], tz=ZONE)
    closed = []
    for day in pd.date_range(start, end):
        key = day.date().isoformat()
        rows = calendar.loc[calendar.date.astype(str) == key]
        if rows.empty or rows.source.fillna('').eq('').any():
            raise ValueError(f'unknown exchange schedule: {key}')
        if rows.status.tolist() == ['closed']:
            closed.append(key)
            continue
        previous = None
        for row in rows.sort_values('open').itertuples():
            a, b = [pd.Timestamp(f'{key} {v}', tz=ZONE) for v in (row.open, row.close)]
            step = pd.Timedelta(minutes,unit='min')
            if row.status != 'open' or b <= a or (b-a) % step or (previous and a < previous):
                raise ValueError(f'invalid session segments: {key}')
            grid = grid.append(pd.date_range(a+step, b, freq=step))
            previous = b
    return grid, closed


def audit(frame, calendar, start, end, minutes, confirmed_no_trades=()):
    grid, closed = expected(calendar, start, end, minutes)
    values = pd.DatetimeIndex([aware(t) for t in frame.timestamp], tz=ZONE)
    prices(frame)
    absent = grid.difference(values)
    confirmed = pd.DatetimeIndex([aware(t) for t in confirmed_no_trades], tz=ZONE)
    if len(confirmed.difference(absent)):
        raise ValueError('no-trade evidence conflicts with data or calendar')
    return dict(missing=list(map(str, absent.difference(confirmed))), closed=closed,
                no_trades=list(map(str, confirmed)), unexpected=list(map(str, values.difference(grid))),
                duplicates=list(map(str, values[values.duplicated()])), unordered=not values.is_monotonic_increasing,
                missing_sessions=sorted(str(d) for d in set(grid.date)-set(values.date)))


def compare(left, right):
    """Compare verified close-stamped, same-contract frames on the union of timestamps."""
    def indexed(frame):
        numeric = prices(frame)
        idx = pd.DatetimeIndex([aware(t) for t in frame.timestamp])
        if idx.has_duplicates:
            raise ValueError('duplicate timestamps')
        return numeric.set_axis(idx)
    a, b = indexed(left).align(indexed(right))
    return list(map(str, a.index[(a != b).any(axis=1)]))


def aggregate_five(one, calendar, start, end):
    result = audit(one, calendar, start, end, 1)
    if any(result[k] for k in ('missing','duplicates','unexpected','unordered')):
        raise ValueError('incomplete or inconsistent minute grid')
    grid, _ = expected(calendar, start, end, 5)
    source = prices(one).set_axis([aware(t) for t in one.timestamp])
    rows = []
    for close in grid:
        group = source.loc[close-pd.Timedelta(4,unit='min'):close]
        rows.append((close, group.open.iloc[0], group.high.max(), group.low.min(), group.close.iloc[-1]))
    return pd.DataFrame(rows, columns=['timestamp', *OHLC])


def contract_at(master, contract_id, when):
    """Versioned contract master includes actual expiry, lot, source and known/effective times."""
    instant = aware(when)
    rows = master[master.contract_id == contract_id].copy()
    for field in ('known_at','effective_from'):
        rows[field] = rows[field].map(aware)
        rows = rows[rows[field] <= instant]
    if rows.empty:
        raise ValueError('contract unavailable at decision')
    rows = rows.sort_values(['effective_from','known_at'])
    row = rows.iloc[-1]
    if rows.duplicated(['effective_from','known_at']).any():
        raise ValueError('ambiguous contract history')
    if (date.fromisoformat(str(row.expiry)) < instant.date() or pd.isna(row.source)
            or not row.source or not float(row.lot).is_integer() or int(row.lot) < 1):
        raise ValueError('invalid or expired contract')
    return row


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description='Audit close-stamped bars of ONE named contract or index.')
    parser.add_argument('bars')
    parser.add_argument('calendar')
    parser.add_argument('start')
    parser.add_argument('end')
    parser.add_argument('--minutes',type=int,choices=[1,5],required=True)
    parser.add_argument('--five-minute-reference', help='independent five-minute CSV for the same instrument')
    args = parser.parse_args()
    schedule = pd.read_csv(args.calendar)
    bars = pd.read_csv(args.bars)
    result = audit(bars,schedule,args.start,args.end,args.minutes)
    if args.five_minute_reference:
        reference = pd.read_csv(args.five_minute_reference)
        five = aggregate_five(bars,schedule,args.start,args.end) if args.minutes==1 else bars
        result['source_or_aggregation_differences'] = compare(five,reference)
    print(json.dumps(result,indent=2))
    raise SystemExit(int(any(v for k,v in result.items() if k not in ('closed','no_trades'))))
