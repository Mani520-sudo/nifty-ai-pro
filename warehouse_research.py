"""Export one native interval from a released development snapshot for offline research."""
import argparse
import json
import os
from pathlib import Path
import tempfile

import pandas as pd

from pilot_sessions import INSTRUMENT
from warehouse_plan import EMBARGO, IST, RIGHTS, SCHEMA, calendar_day, split

METADATA = {'session', 'split', 'minutes', 'quality_status', 'snapshot_sha256',
            'source', 'instrument', 'rights_id', 'received_utc', 'inputs_received_utc'}


def close_grid(day, windows, minutes):
    return pd.DatetimeIndex([stamp for start, end in windows for stamp in pd.date_range(
        f'{day} {start}', f'{day} {end}', tz=IST, freq=f'{minutes}min', inclusive='right')], tz=IST)


def check_rows(frame, minutes, allow_unverified, *, full_grid):
    missing = (METADATA | {'timestamp'}).difference(frame.columns)
    if missing or (full_grid and frame.empty):
        raise ValueError(f'empty or incomplete warehouse input, missing {sorted(missing)}')
    if frame.empty:
        return  # No eligible feature rows, e.g. an evening-only session.
    if frame[list(METADATA)].isna().any().any():
        raise ValueError('warehouse metadata contains missing values')
    tiers = ['accepted', 'unverified'] if allow_unverified else ['accepted']
    if (type(minutes) is not int or minutes not in (1, 5)
            or not pd.api.types.is_integer_dtype(frame.minutes) or not frame.minutes.eq(minutes).all()
            or not frame.quality_status.isin(tiers).all()
            or not frame.source.eq('upstox').all() or not frame.instrument.eq(INSTRUMENT).all()
            or not frame.rights_id.eq(RIGHTS['upstox']['id']).all()):
        raise ValueError('ineligible warehouse quality, interval or lineage')
    ids = frame.snapshot_sha256
    if ids.nunique(dropna=False) != 1 or not ids.astype(str).str.fullmatch('[0-9a-f]{64}').all():
        raise ValueError('expected a single warehouse snapshot')
    if not isinstance(frame.timestamp.dtype, pd.DatetimeTZDtype):
        raise ValueError('warehouse close timestamps require an explicit timezone')
    local = frame.timestamp.dt.tz_convert(IST)
    if not frame.session.astype(str).eq(local.dt.date.astype(str)).all():
        raise ValueError('warehouse session disagrees with local close')
    received = pd.to_datetime(frame.received_utc, format='ISO8601')
    known = pd.to_datetime(frame.inputs_received_utc, format='ISO8601')
    if (received.hasnans or known.hasnans or received.dt.tz is None or known.dt.tz is None
            or (received < local).any() or (known < received).any()):
        raise ValueError('inconsistent warehouse receipt times')
    if local.hasnans or local.duplicated().any() or not local.is_monotonic_increasing:
        raise ValueError('invalid warehouse close sequence')
    for day, rows in frame.groupby(local.dt.date, sort=False):
        windows = calendar_day(day)['windows']
        partition = split(day)
        if (not windows or day in EMBARGO or partition not in ('development', 'validation')
                or not rows.split.eq(partition).all() or rows.quality_status.nunique() != 1):
            raise ValueError(f'ineligible warehouse session or split on {day}')
        expected = close_grid(day, windows, minutes)
        actual = pd.DatetimeIndex(rows.timestamp)
        if not actual.isin(expected).all() or (full_grid and len(actual) != len(expected)):
            raise ValueError(f'warehouse close grid mismatch on {day}')


def export(snapshot, output, minutes, *, include_unverified=False):
    import duckdb
    from pilot_budget import digest, encoded
    from warehouse_store import checksum_file

    if type(minutes) is not int or minutes not in (1, 5):
        raise ValueError('expected one native interval of 1 or 5 minutes')
    manifest = json.loads((snapshot/'manifest.json').read_bytes())
    identity = manifest['identity']
    database = snapshot/'catalog.duckdb'
    if (identity['scope'] != 'development_validation_probes' or identity['schema'] != SCHEMA
            or digest(encoded(identity)) != snapshot.name):
        raise ValueError('a released development snapshot is required')
    if checksum_file(database) != manifest['catalog_sha256']:
        raise ValueError('warehouse catalog checksum mismatch')

    queries = []
    for partition in ('development', 'validation'):
        for tier in (('accepted', 'unverified') if include_unverified else ('accepted',)):
            view = partition + ('_bars' if tier == 'accepted' else '_unverified_bars')
            queries.append(f"""SELECT session, split, minutes, '{tier}' AS quality_status,
                source, instrument, rights_id, received_utc, inputs_received_utc, bar_end_utc AS timestamp,
                CAST(open AS VARCHAR) AS open, CAST(high AS VARCHAR) AS high,
                CAST(low AS VARCHAR) AS low, CAST(close AS VARCHAR) AS close FROM {view}""")
    query = ' UNION ALL '.join(queries)
    with duckdb.connect(str(database), read_only=True) as db:
        db.execute("SET TimeZone='UTC'")
        frame = db.execute(f'SELECT * FROM ({query}) WHERE minutes=? AND session NOT IN (?,?) '
                           'ORDER BY timestamp', [minutes, *sorted(EMBARGO)]).fetchdf()
    frame['session'] = frame.session.dt.date
    frame['timestamp'] = frame.timestamp.dt.tz_convert(IST)
    frame['snapshot_sha256'] = snapshot.name
    check_rows(frame, minutes, include_unverified, full_grid=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=output.parent) as staged:
        frame.to_csv(staged, index=False)
        staged.flush()
        os.fsync(staged.fileno())
        os.link(staged.name, output)
    return len(frame)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--minutes', type=int, required=True, choices=(1, 5))
    parser.add_argument('--include-unverified', action='store_true')
    args = parser.parse_args()
    print(export(args.snapshot, args.output, args.minutes, include_unverified=args.include_unverified),
          'bars exported')
