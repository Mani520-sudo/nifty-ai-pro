#!/usr/bin/env python3
"""Fixed Phase 2C Track A pilot. Default mode is a local, offline coverage audit."""
import argparse
from datetime import date, timedelta
from getpass import GetPassWarning, getpass
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import warnings

import pandas as pd

from acquire import NSEArchive, Sample, Upstox, candles, publish
from intraday_pilot import observed_daily
from pilot_budget import ATTEMPTS, BYTE_LIMIT, CANDLE_LIMIT, Budget, Stop, digest, encoded, exclusive
from pilot_sessions import CAS_RULE, DEVELOPMENT_DATES, INSTRUMENT, SESSIONS, schedule_row
from quality import OHLC, ZONE, aggregate_five, audit, compare, expected, prices

BASE = Path(__file__).resolve().parent
ROOT = BASE / 'data/phase2c'
PRIOR = BASE / 'data/phase1'
# Previously reviewed NSE daily objects. Verify both provenance and bytes on every replay.
PRIOR_REFS = {
    '2025-12-30': ('1222ed5a4d9a4d358ed1f1e6f4d04274', '7123c64e8774112aa40bdecc3f19d9daeeb53c62c43db96529b9b4b5b5e62937'),
    '2026-12-02': ('c98649773d674f15a96d8f10e4b828e8', 'be09d55d08d1158ab5ee0bde56705555897b0f8451ba3f36807ed851d12b1b75'),
}
UNAVAILABLE = ['bid', 'ask', 'bid_quantity', 'ask_quantity', 'depth', 'trade_volume',
               'measured_open_interest', 'IV', 'Greeks', 'exchange_sequence', 'original_feed_latency']
# Every local module that can change an audit result, plus the dependency lock.
IMPLEMENTATION = ('coverage_pilot.py', 'pilot_budget.py', 'pilot_sessions.py', 'acquire.py',
                  'quality.py', 'intraday_pilot.py', 'requirements.lock')


def plan():
    return dict(schema=1, purpose='Phase 2C private directional development only',
                primary='upstox', instrument=INSTRUMENT, intervals_minutes=[1, 5],
                sessions=[schedule_row(day) for day in SESSIONS], timing_change=CAS_RULE,
                excluded_from_final_holdout=sorted(map(str, DEVELOPMENT_DATES)),
                caps=dict(attempts=ATTEMPTS, response_body_bytes=BYTE_LIMIT, candle_responses=CANDLE_LIMIT),
                reference='NSE official daily Nifty 50 only')


def task(day, minutes):
    if day not in SESSIONS or minutes not in (None, 1, 5):
        raise Stop('outside registered scope')
    source = 'upstox' if minutes else 'nse'
    sample = Sample(source, INSTRUMENT if minutes else 'indices', date.fromisoformat(day), minutes or 1)
    return f'{source}-{day}-{minutes or "daily"}', sample


def request(sample, token):
    if sample.provider == 'nse':
        return NSEArchive().request(sample)
    if not token:
        raise Stop('a local Analytics Token is required')
    return Upstox().request(sample, token=token)


def verified(path, checksum):
    if len(checksum)!=64 or any(c not in '0123456789abcdef' for c in checksum):
        raise Stop('invalid receipt checksum')
    raw = path.read_bytes()
    if digest(raw) != checksum:
        raise Stop('cached checksum mismatch')
    return raw


def official(raw, day):
    frame = pd.read_csv(BytesIO(raw))
    index = frame[frame['Index Name']=='Nifty 50']
    if len(index)!=1 or index.iloc[0]['Index Date']!=date.fromisoformat(day).strftime('%d-%m-%Y'):
        raise ValueError('official daily identity or date mismatch')
    names = ['Open Index Value','High Index Value','Low Index Value','Closing Index Value']
    return prices(index[names].set_axis(OHLC, axis=1)).iloc[0].to_dict()


def record(root, prior, events, day, minutes):
    key, sample = task(day, minutes)
    # A dummy value constructs the canonical URL offline; no environment token lookup.
    url = request(sample, 'offline-url').full_url
    history = [e for e in events if e['key']==key]
    if any(e['source']!=sample.provider or e['url']!=url for e in history):
        raise Stop('receipt source or requested instrument mismatch')
    stored = [e for e in history if e['result']=='stored']
    if stored:
        if len(stored)!=1:
            raise Stop('ambiguous stored responses')
        entry = stored[0]
        checksum = entry['sha256']
        raw = verified(root / sample.provider / 'objects' / checksum, checksum)
        return raw, dict(source=sample.provider, url=url, sha256=checksum,
                         received_utc=entry['received_utc'], origin='Phase 2C HTTPS')
    if minutes is None and day in PRIOR_REFS:
        receipt_id, checksum = PRIOR_REFS[day]
        receipt_path = prior / 'manifests' / (receipt_id+'.json')
        if receipt_path.exists():
            r = json.loads(receipt_path.read_bytes())
            identity = dict(provider='nse', instrument='indices', day=day, minutes=None, segment=None)
            if (r['id'],r['status'],r['request'],r['source'],r['sha256']) != (
                    receipt_id,'stored',identity,url,checksum):
                raise Stop('prior official daily provenance mismatch')
            raw = verified(prior / 'objects' / checksum, checksum)
            return raw, dict(source='nse', url=url, sha256=checksum, origin='Phase 1 receipt',
                             receipt_id=receipt_id, received_utc=r['time_utc'])
    state = history[-1]['result'] if history else 'pending'
    return None, dict(source=sample.provider, url=url, state=state)


def inspect_bars(raw, sample, calendar):
    payload = json.loads(raw)
    data = payload['data']
    for obj in (payload, data):
        if 'instrument_key' in obj and obj['instrument_key'] != INSTRUMENT:
            raise ValueError('wrong instrument')
    rows = data['candles']
    if not isinstance(rows, list):
        raise ValueError('unexpected candle container')
    # V3 does not generally echo the instrument. Identity derives from the receipt URL.
    for row in rows:
        if not isinstance(row, list) or len(row) not in (6,7):
            raise ValueError('unexpected candle schema')
        if any(isinstance(v, bool) for v in row[1:]):
            raise ValueError('boolean numeric field')
        # JSON numbers only; pandas would otherwise coerce numeric text such as "101.5".
        if any(type(v) not in (int, float) for v in row[1:5]) or any(
                v is not None and type(v) not in (int, float) for v in row[5:]):
            raise ValueError('unexpected candle schema')
        if not isinstance(row[0], str) or pd.Timestamp(row[0]).utcoffset()!=timedelta(hours=5, minutes=30):
            raise ValueError('unexpected raw time offset')
    frame = candles(raw, sample)
    day = str(sample.day)
    issues = audit(frame, calendar, day, day, sample.minutes)
    stats = {}
    for field in ('volume', 'open_interest'):
        numeric = pd.to_numeric(frame[field], errors='raise')
        present = numeric.dropna()
        if not present.map(lambda v: 0 <= v < float('inf')).all():
            raise ValueError('invalid auxiliary field')
        stats[field] = dict(zero=int((present==0).sum()), missing=int(numeric.isna().sum()),
                            nonzero=int((present!=0).sum()), use='unusable as a spot index measurement')
    complete = not any(issues.values())
    return frame, dict(status='PASS' if complete else 'FAIL', rows=len(frame), quality=issues,
                       first_close_ist=str(frame.timestamp.iloc[0]) if len(frame) else None,
                       last_close_ist=str(frame.timestamp.iloc[-1]) if len(frame) else None,
                       returned_fields=['timestamp',*OHLC], auxiliary_fields=stats,
                       identity='response and request' if 'instrument_key' in data or 'instrument_key' in payload
                       else 'fixed request URL and acquisition receipt; provider does not echo identity')


def local_audit(budget, prior):
    report = dict(plan=plan(), budget=budget.totals(), sessions={}, unavailable_fields=UNAVAILABLE,
                  bar_semantics='Upstox native opening timestamp; normalized to exclusive close in IST',
                  independent_intraday_comparison='BLOCKED: only NSE daily references for these dates')
    for day in SESSIONS:
        calendar = pd.DataFrame([schedule_row(day)])
        result = dict(expected={m:len(expected(calendar, day, day, m)[0]) for m in (1,5)}, native={},
                      within_upstox='BLOCKED', daily_ohl='BLOCKED')
        report['sessions'][day] = result
        raw, ref = record(budget.root, prior, budget.events, day, None)
        result['nse_reference'] = ref
        daily = None
        if raw is None:
            ref['status'] = 'BLOCKED'
        else:
            try:
                daily = official(raw, day)
                ref.update(status='PASS', daily_ohlc=daily)
            except (KeyError, ValueError, TypeError):
                ref.update(status='FAIL', reason='invalid NSE daily schema, identity or prices')
        frames = {}
        comparisons = []
        for minutes in (1,5):
            _, sample = task(day, minutes)
            raw, receipt = record(budget.root, prior, budget.events, day, minutes)
            result['native'][minutes] = receipt
            if raw is None:
                receipt['status'] = 'BLOCKED'
                continue
            try:
                frame, details = inspect_bars(raw, sample, calendar)
                receipt.update(details)
            except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
                safe_reasons = {'wrong instrument', 'invalid price', 'invalid OHLC bounds', 'duplicate candle',
                                'unordered provider series', 'outside requested session', 'unexpected raw time offset',
                                'unexpected candle schema', 'boolean numeric field', 'invalid auxiliary field'}
                reason = str(exc) if str(exc) in safe_reasons else 'invalid candle identity, timestamp, OHLC or schema'
                receipt.update(status='FAIL', reason=reason)
                continue
            if receipt['status']!='PASS':
                continue
            normalized = frame.to_csv(index=False).encode()
            checksum = digest(normalized)
            publish(budget.root / 'upstox' / 'normalized' / checksum, normalized)
            receipt['normalized_sha256'] = checksum
            frames[minutes] = frame
            intraday = observed_daily(frame)
            receipt['observed_upstox_ohlc'] = intraday
            if daily is not None:
                delta = {k:round(float(intraday[k]-daily[k]), 10) for k in OHLC[:3]}
                receipt['ohl_minus_nse'] = delta
                comparisons.append(all(intraday[k]==daily[k] for k in OHLC[:3]))
                receipt['final_observation_minus_published_close'] = round(float(intraday['close']-daily['close']), 10)
        if len(frames)==2:
            flags = compare(aggregate_five(frames[1], calendar, day, day), frames[5])
            result.update(within_upstox='FAIL' if flags else 'PASS', differing_close_times=flags)
        if False in comparisons:
            result['daily_ohl'] = 'FAIL'
        elif len(comparisons)==2:
            result['daily_ohl'] = 'PASS'
    return report


def collect(budget, prior, *, references_only, token_reader=None, opener=None):
    token = None
    for day in SESSIONS:
        # Only fixed, past, calendar-reviewed regular sessions are requestable.
        calendar = pd.DataFrame([schedule_row(day)])
        if (date.fromisoformat(day)>=pd.Timestamp.now(tz=ZONE).date()
                or any(len(expected(calendar,day,day,m)[0])!=375//m for m in (1,5))):
            raise Stop('unconfirmed completed regular session')
        for minutes in ((None,) if references_only else (None,1,5)):
            key, sample = task(day, minutes)
            raw, metadata = record(budget.root, prior, budget.events, day, minutes)
            if raw is None and metadata['state']!='HTTP 404':
                if minutes and token is None:
                    token = token_reader()
                raw = budget.fetch(request(sample, token), key, sample.provider, opener)
            if raw is not None and minutes is None:
                try:
                    official(raw, day)
                except (KeyError, TypeError, ValueError):
                    raise Stop('unusable official daily response; verify source before continuing') from None


def hidden_token():
    if not sys.stdin.isatty():
        raise Stop('use an interactive private terminal')
    with warnings.catch_warnings():
        warnings.simplefilter('error', GetPassWarning)
        value = getpass('Read-only Upstox Analytics Token (hidden): ').strip()
    if not value or not value.isascii() or any(ord(c)<33 or ord(c)>126 for c in value):
        raise Stop('invalid token input')
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--collect', action='store_true', help='private interactive Track A run')
    modes.add_argument('--references-only', action='store_true', help='only missing published NSE daily files')
    args = parser.parse_args()
    os.umask(0o077)
    with exclusive(ROOT):
        budget = Budget(ROOT, plan())
        stopped = None
        try:
            if args.collect:
                if not sys.stdin.isatty() or input(
                    'Existing Standard read-only access, private local use and zero incremental cost confirmed? [yes/no] '
                ).strip().lower()!='yes':
                    raise Stop('permissions or zero-cost entitlement unconfirmed')
            if args.collect or args.references_only:
                collect(budget, PRIOR, references_only=args.references_only, token_reader=hidden_token)
        except Stop as exc:
            stopped = str(exc)
        report = local_audit(budget, PRIOR)
        report['stopped'] = stopped
        report['implementation_sha256'] = {name:digest((BASE/name).read_bytes()) for name in IMPLEMENTATION}
        content = encoded(report)
        output = ROOT / 'audits' / (digest(content)+'.json')
        publish(output, content)
        print('Local coverage audit:', output)
        print('Shared budget:', json.dumps(report['budget']))
        for day, row in report['sessions'].items():
            print(day, '1m', row['native'][1]['status'], '5m', row['native'][5]['status'],
                  'aggregation', row['within_upstox'], 'daily OHL', row['daily_ohl'])
        if stopped:
            print('Stopped:', stopped, file=sys.stderr)
            return 2
        if args.collect and any(s['within_upstox']!='PASS' or s['daily_ohl']!='PASS'
                                for s in report['sessions'].values()):
            return 2
        return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except Stop as error:
        sys.exit(str(error))
    except (OSError, ValueError, KeyError, TypeError, EOFError, GetPassWarning):
        sys.exit('Pilot stopped. Check the private store, terminal or input format.')
