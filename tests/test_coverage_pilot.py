"""Synthetic transport, prices and tokens solely for offline Phase 2C regression tests."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import pandas as pd

import coverage_pilot as pilot
import pilot_budget as transport
from pilot_budget import Budget, Stop
from research import splits



# Synthetic fixtures only: retain every probe, using actual registered open sessions.
def _duo_probe_fixture_dates(probe, count):
    from warehouse_plan import calendar_day, START, REVIEWED_THROUGH
    eligible = [d for d in pd.date_range(START, REVIEWED_THROUGH)
                if calendar_day(d.date())['windows']]
    preceding = [d for d in eligible if d.date() <= probe]
    # Earliest registered probe cannot have 65 preceding registered sessions.
    # It stays in the fixture, but cannot be a chronological holdout candidate.
    days = preceding[-count:] if len(preceding) >= count else eligible[:count]
    if len(days) != count or probe not in {d.date() for d in days}:
        raise AssertionError('probe fixture does not cover the registered probe')
    if len(preceding) >= count and days[-1].date() != probe:
        raise AssertionError('late probe must be the last chronological input')
    return pd.DatetimeIndex(days)

class Body(BytesIO):
    def __init__(self, data, code=200, length=None):
        super().__init__(data)
        self.code = code
        self.headers = {} if length is None else {'Content-Length':str(length)}
        self.read_sizes = []

    def read(self, size):
        self.read_sizes.append(size)
        return super().read(size)

    def getcode(self):
        return self.code


def reply(rows, **extra):
    return json.dumps({'status':'success','data':{'candles':rows, **extra}}).encode()


def bars(day, minutes):
    starts = pd.date_range(day+' 09:15', periods=375//minutes, freq=f'{minutes}min', tz=pilot.ZONE)
    return [[t.isoformat(),100,102,99,101,0,0] for t in reversed(starts)]


def daily(day):
    return ('Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n'
            f'Nifty 50,{date.fromisoformat(day):%d-%m-%Y},100,102,99,100.55\n').encode()


class CoveragePilotTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prior = self.root / 'prior'
        self.budget = Budget(self.root, pilot.plan())
        self.day = next(iter(pilot.SESSIONS))
        self.sample = pilot.task(self.day,1)[1]
        self.req = pilot.request(self.sample, 'synthetic-token')
        self.calendar = pd.DataFrame([pilot.schedule_row(self.day)])

    def test_shared_attempts_include_reference_errors_retries_and_restart(self):
        with patch.object(transport, 'ATTEMPTS', 3):
            opener = Mock()
            opener.open.side_effect = [Body(b'err',503), Body(b'reference'), Body(reply([]))]
            req = pilot.request(pilot.task(self.day,None)[1],None)
            self.budget.fetch(req,'ref','nse',opener, sleep=lambda _:None)
            resumed = Budget(self.root,pilot.plan())
            resumed.fetch(self.req,'1m','upstox',opener)
            with self.assertRaisesRegex(Stop,'allowance'):
                resumed.fetch(self.req,'5m','upstox',opener)
            self.assertEqual(opener.open.call_count,3)
            self.assertEqual(resumed.totals()['bytes_charged'],len(b'errreference')+len(reply([])))
            self.assertEqual(resumed.totals()['candle_http_200'],1)

    def test_eight_response_cap_counts_success_before_parsing(self):
        opener = Mock()
        opener.open.side_effect = [Body(reply([])) for _ in range(7)] + [Body(b'{}')]
        for i in range(7):
            self.budget.fetch(self.req,str(i),'upstox',opener)
        with self.assertRaisesRegex(Stop,'confirm success'):
            self.budget.fetch(self.req,'bad','upstox',opener)
        with self.assertRaisesRegex(Stop,'allowance'):
            self.budget.fetch(self.req,'extra','upstox',opener)
        self.assertEqual(self.budget.totals()['candle_slots'],8)
        self.assertEqual(opener.open.call_count,8)

    def test_streaming_cap_with_and_without_length(self):
        opener = Mock()
        first, second = Body(b'xxxx',length=4), Body(b'abcdefghi')
        opener.open.side_effect = [first,second]
        with patch.object(transport,'BYTE_LIMIT',9), patch.object(transport,'CHUNK',3):
            self.budget.fetch(pilot.request(pilot.task(self.day,None)[1],None),'ref','nse',opener)
            with self.assertRaisesRegex(Stop,'ceiling'):
                self.budget.fetch(self.req,'candles','upstox',opener)
            self.assertEqual(second.read_sizes,[3,2])
            self.assertEqual(self.budget.totals()['bytes_charged'],9)
            self.assertFalse((self.root/'upstox').exists())

    def test_declared_oversize_and_interrupted_read(self):
        opener = Mock()
        big = Body(b'123',length=transport.BYTE_LIMIT+1)
        opener.open.return_value = big
        with self.assertRaisesRegex(Stop,'declared'):
            self.budget.fetch(self.req,'large','upstox',opener)
        self.assertEqual(big.read_sizes,[])
        self.budget.reserve('interrupted','nse','fixed-url')
        with self.assertRaisesRegex(Stop,'interrupted'):
            Budget(self.root,pilot.plan()).reserve('next','nse','another-url')

    def test_auth_payment_and_redirect_stop_without_retry_or_token_leak(self):
        for status in (401,402,403,302):
            opener = Mock()
            opener.open.side_effect = HTTPError(self.req.full_url,status,'ignored',{},
                                                BytesIO(b'synthetic-token'))
            with self.assertRaisesRegex(Stop,'HTTP '+str(status)):
                pilot.collect(self.budget,self.prior,references_only=False,
                              token_reader=lambda:'synthetic-token',opener=opener)
            self.assertEqual(opener.open.call_count,1)
        self.assertNotIn('synthetic-token',self.budget.path.read_text())
        self.assertEqual(self.budget.totals()['candle_slots'],0)

    def test_broker_403_stops_remaining_plan(self):
        opener = Mock()
        opener.open.side_effect = [Body(daily(self.day)),Body(b'synthetic-token',403)]
        with self.assertRaisesRegex(Stop,'403'):
            pilot.collect(self.budget,self.prior,references_only=False,
                          token_reader=lambda:'synthetic-token',opener=opener)
        self.assertEqual(opener.open.call_count,2)
        self.assertEqual(self.budget.events[-1]['source'],'upstox')
        self.assertEqual(self.budget.totals()['candle_slots'],0)
        self.assertEqual(self.req.get_header('User-agent'),'NIFTY-AI-PRO/1.1')
        self.assertFalse(opener.open.call_args_list[0].args[0].has_header('Authorization'))

    def test_missing_session_gap_and_duplicate(self):
        _,empty=pilot.inspect_bars(reply([]),self.sample,self.calendar)
        self.assertEqual(empty['quality']['missing_sessions'],[self.day])
        self.assertEqual(len(empty['quality']['missing']),375)
        rows=bars(self.day,1)
        _,partial=pilot.inspect_bars(reply(rows[1:]),self.sample,self.calendar)
        self.assertEqual(len(partial['quality']['missing']),1)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            pilot.inspect_bars(reply(rows+rows[:1]),self.sample,self.calendar)

    def test_price_offset_instrument_and_auxiliary_validation(self):
        row=bars(self.day,1)[0]
        for field,value in ((1,True),(1,'NaN'),(2,50),(3,-5),(5,-1),(0,self.day+' 09:15:00')):
            bad=row.copy()
            bad[field]=value
            with self.assertRaises((ValueError,TypeError)):
                pilot.inspect_bars(reply([bad]),self.sample,self.calendar)
        with self.assertRaisesRegex(ValueError,'instrument'):
            pilot.inspect_bars(reply([],instrument_key='OTHER'),self.sample,self.calendar)
        with self.assertRaisesRegex(ValueError,'identity'):
            pilot.official(daily(self.day).replace(b'Nifty 50',b'Nifty Bank'),self.day)

    def test_eight_native_responses_offline_replay_hash_and_source_isolation(self):
        opener=Mock()
        replies=[]
        for day in pilot.SESSIONS:
            replies.extend([Body(daily(day)),Body(reply(bars(day,1))),Body(reply(bars(day,5)))])
        opener.open.side_effect=replies
        def collect():
            pilot.collect(self.budget,self.prior,references_only=False,
                          token_reader=lambda:'synthetic-token',opener=opener)
        collect()
        collect()
        self.assertEqual(opener.open.call_count,12)
        report=pilot.local_audit(self.budget,self.prior)
        for r in report['sessions'].values():
            self.assertEqual((r['daily_ohl'],r['within_upstox']),('PASS','PASS'))
            for m in (1,5):
                result=r['native'][m]
                self.assertEqual(result['rows'],375//m)
                self.assertEqual(result['auxiliary_fields']['volume']['zero'],375//m)
                self.assertEqual(result['final_observation_minus_published_close'],0.45)
                self.assertEqual(result['source'],'upstox')
            self.assertEqual(r['nse_reference']['source'],'nse')
        first=report['sessions'][self.day]['native'][1]
        path=self.root/'upstox'/'objects'/first['sha256']
        path.chmod(0o600)
        path.write_bytes(b'bad')
        with self.assertRaisesRegex(Stop,'checksum'):
            pilot.local_audit(self.budget,self.prior)

    def test_missing_native_series_cannot_be_filled_by_nse_or_rollup(self):
        opener=Mock()
        for m,body in ((None,daily(self.day)),(1,reply(bars(self.day,1)))):
            key,sample=pilot.task(self.day,m)
            opener.open.return_value=Body(body)
            self.budget.fetch(pilot.request(sample,'synthetic-token'),key,sample.provider,opener)
        result=pilot.local_audit(self.budget,self.prior)['sessions'][self.day]
        self.assertEqual(result['native'][5]['status'],'BLOCKED')
        self.assertEqual(result['within_upstox'],'BLOCKED')

    def test_future_holdout_excludes_every_registered_probe(self):
        self.assertEqual(set(pilot.plan()['excluded_from_final_holdout']),
                         {'2024-04-10',*pilot.SESSIONS})
        for probe in pilot.DEVELOPMENT_DATES:
            dates=_duo_probe_fixture_dates(probe,65).date
            data=pd.DataFrame({'session':dates})
            _,_,held=splits(data)
            self.assertNotIn(probe,set(held.session))
            self.assertIn(dates[-2],set(held.session))

    def test_numeric_text_and_non_ist_offsets_are_schema_failures(self):
        row = bars(self.day,1)[0]
        for field,value in ((1,'100'),(4,'101.0'),(5,'0'),(6,'0'),(2,None)):
            bad = row.copy()
            bad[field] = value
            with self.subTest(field=field,value=value), self.assertRaisesRegex(ValueError,'schema'):
                pilot.inspect_bars(reply([bad]),self.sample,self.calendar)
        _,details = pilot.inspect_bars(reply([row[:6]+[None]]),self.sample,self.calendar)
        self.assertEqual(details['auxiliary_fields']['open_interest']['missing'],1)
        for value in (float('nan'),float('inf')):
            bad = row.copy()
            bad[1] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,'invalid price'):
                pilot.inspect_bars(reply([bad]),self.sample,self.calendar)
        start = pd.Timestamp(row[0]).tz_convert('UTC')
        for stamp in (start.isoformat(),start.strftime('%Y-%m-%dT%H:%M:%SZ'),start.tz_localize(None).isoformat()):
            bad = row.copy()
            bad[0] = stamp
            with self.subTest(stamp=stamp), self.assertRaisesRegex(ValueError,'offset'):
                pilot.inspect_bars(reply([bad]),self.sample,self.calendar)

    def test_misaligned_extra_and_wrong_day_bars_fail_closed(self):
        rows = bars(self.day,1)
        shifted = [[pd.Timestamp(r[0]).replace(second=30).isoformat(),*r[1:]] for r in rows]
        _,result = pilot.inspect_bars(reply(shifted),self.sample,self.calendar)
        self.assertEqual(result['status'],'FAIL')
        self.assertEqual((len(result['quality']['missing']),len(result['quality']['unexpected'])),(375,375))
        def extra(start):
            return [pd.Timestamp(start,tz=pilot.ZONE).isoformat(),100,102,99,101,0,0]
        _,late = pilot.inspect_bars(reply([extra(self.day+' 15:30')]+rows),self.sample,self.calendar)
        _,early = pilot.inspect_bars(reply(rows+[extra(self.day+' 09:14')]),self.sample,self.calendar)
        self.assertEqual((late['status'],late['quality']['unexpected']),('FAIL',[self.day+' 15:31:00+05:30']))
        self.assertEqual((early['status'],early['quality']['unexpected']),('FAIL',[self.day+' 09:15:00+05:30']))
        self.assertEqual((late['quality']['missing'],early['quality']['missing']),([],[]))
        with self.assertRaisesRegex(ValueError,'outside requested session'):
            pilot.inspect_bars(reply(rows+[extra('2022-01-02 15:29')]),self.sample,self.calendar)

    def test_source_disagreements_are_reported_not_reconciled(self):
        five = bars(self.day,5)
        five[0] = [five[0][0],100,103,99,101,0,0]
        nse = daily(self.day).replace(b',100,102,99,',b',100.05,102,99,')
        opener = Mock()
        for minutes,body in ((None,nse),(1,reply(bars(self.day,1))),(5,reply(five))):
            key,sample = pilot.task(self.day,minutes)
            opener.open.return_value = Body(body)
            self.budget.fetch(pilot.request(sample,'synthetic-token'),key,sample.provider,opener)
        report = pilot.local_audit(self.budget,self.prior)
        result = report['sessions'][self.day]
        self.assertEqual((result['within_upstox'],result['differing_close_times']),
                         ('FAIL',[self.day+' 15:30:00+05:30']))
        self.assertEqual(result['daily_ohl'],'FAIL')
        self.assertEqual(result['native'][1]['ohl_minus_nse'],{'open':-0.05,'high':0.0,'low':0.0})
        self.assertEqual(result['native'][5]['ohl_minus_nse'],{'open':-0.05,'high':1.0,'low':0.0})
        self.assertEqual((result['nse_reference']['status'],result['nse_reference']['daily_ohlc']['open']),
                         ('PASS',100.05))
        for day in list(pilot.SESSIONS)[1:]:
            self.assertEqual(report['sessions'][day]['nse_reference']['status'],'BLOCKED')
        self.assertEqual({p.parent.parent.name for p in self.root.glob('*/objects/*')},{'nse','upstox'})
        self.assertEqual(len(list((self.root/'nse'/'objects').iterdir())),1)

    def test_references_only_fetches_nse_daily_files_without_token(self):
        opener = Mock()
        opener.open.side_effect = [Body(daily(day)) for day in pilot.SESSIONS]
        never = Mock(side_effect=AssertionError('token requested'))
        pilot.collect(self.budget,self.prior,references_only=True,token_reader=never,opener=opener)
        self.assertEqual(opener.open.call_count,4)
        self.assertEqual({e['source'] for e in self.budget.events},{'nse'})
        self.assertFalse(any(c.args[0].has_header('Authorization') for c in opener.open.call_args_list))
        never.assert_not_called()
        for session in pilot.local_audit(self.budget,self.prior)['sessions'].values():
            self.assertEqual(session['nse_reference']['status'],'PASS')
            self.assertEqual({session['native'][m]['status'] for m in (1,5)},{'BLOCKED'})

    def test_collect_without_interactive_confirmation_makes_no_request(self):
        store = self.root/'store'
        out,err = StringIO(),StringIO()
        with patch.object(pilot,'ROOT',store), patch.object(pilot,'PRIOR',self.prior), \
                patch.object(pilot.sys,'argv',['coverage_pilot.py','--collect']), \
                patch.object(pilot.sys,'stdin',Mock(isatty=Mock(return_value=False))), \
                patch.object(pilot.os,'umask'), \
                patch('builtins.input',side_effect=AssertionError('prompted without a terminal')), \
                patch.object(transport,'build_opener',side_effect=AssertionError('network')), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(pilot.main(),2)
        reason = 'permissions or zero-cost entitlement unconfirmed'
        self.assertIn(reason,err.getvalue())
        [path] = (store/'audits').glob('*.json')
        report = json.loads(path.read_text())
        self.assertEqual((report['stopped'],report['budget']['attempts']),(reason,0))
        self.assertEqual(set(report['implementation_sha256']),set(pilot.IMPLEMENTATION))
        for session in report['sessions'].values():
            self.assertEqual({session['nse_reference']['status'],session['native']['1']['status'],
                              session['native']['5']['status']},{'BLOCKED'})
