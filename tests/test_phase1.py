"""Synthetic fixtures for engineering checks only."""
import io
import json
import os
from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import pandas as pd

import acquire
import research
from quality import OHLC, ZONE, aggregate_five, audit, compare, contract_at, expected
from test_research import fixture

DAY = '2025-01-02'


def calendar():
    return pd.DataFrame([[DAY,'09:15','09:25','open','synthetic'],
                         ['2025-01-03','','','closed','synthetic'],
                         ['2025-01-04','18:00','18:05','open','synthetic']],
                        columns=['date','open','close','status','source'])


def bars(minutes=1):
    ts, _ = expected(calendar(), DAY, DAY, minutes)
    return pd.DataFrame({'timestamp':ts, 'open':100.,'high':101.,'low':99.,'close':100.})


class QualityTest(unittest.TestCase):
    def test_calendar_gaps_and_closures(self):
        for minutes in (1,5):
            frame = bars(minutes).iloc[1:]
            first = bars(minutes).iloc[0].timestamp
            res = audit(frame,calendar(),DAY,'2025-01-04',minutes,[first])
            self.assertEqual(res['no_trades'],[str(first)])
            self.assertEqual(res['closed'],['2025-01-03'])
            self.assertEqual(res['missing_sessions'],['2025-01-04'])
            self.assertEqual(len(res['missing']),5//minutes)
            with self.assertRaisesRegex(ValueError,'unknown'):
                audit(frame,calendar(),DAY,'2025-01-05',minutes)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'fixture.csv'
            # Keep the original short synthetic quality fixture above. Research
            # ingestion must reject it because the registered day is full length.
            bars(5).to_csv(path,index=False)
            with self.assertRaisesRegex(ValueError,'schedule mismatch'):
                research.load(path,calendar(),DAY,DAY)
            with self.assertRaisesRegex(ValueError,'schedule mismatch'):
                research.load(path,calendar(),DAY,'2025-01-04')

            # Explicit independent fixture for the registered 2025-01-02/03
            # regular sessions and 2025-01-04 closure (synthetic prices only).
            registered = pd.DataFrame([
                [DAY,'09:15','15:30','open','synthetic'],
                ['2025-01-03','09:15','15:30','open','synthetic'],
                ['2025-01-04','','','closed','synthetic'],
            ], columns=['date','open','close','status','source'])
            ts, _ = expected(registered, DAY, DAY, 5)
            pd.DataFrame({'timestamp':ts,'open':100.,'high':101.,
                          'low':99.,'close':100.}).to_csv(path,index=False)
            self.assertEqual(len(research.load(path,registered,DAY,DAY)),75)
            # Valid schedule but absent data for the second session must fail.
            with self.assertRaisesRegex(ValueError,'schedule mismatch'):
                research.load(path,registered,DAY,'2025-01-04')

    def test_ohlc_timezone_duplicates_and_holiday(self):
        frame = bars()
        bad = frame.copy()
        bad.loc[0,'high']=98
        with self.assertRaisesRegex(ValueError,'OHLC'):
            audit(bad,calendar(),DAY,DAY,1)
        dup = pd.concat([frame,frame.iloc[:1]])
        self.assertTrue(audit(dup,calendar(),DAY,DAY,1)['duplicates'])
        frame.timestamp = frame.timestamp.dt.tz_localize(None)
        with self.assertRaisesRegex(ValueError,'offset'):
            audit(frame,calendar(),DAY,DAY,1)
        frame.timestamp = frame.timestamp.dt.tz_localize('UTC')
        self.assertTrue(audit(frame,calendar(),DAY,DAY,1)['unexpected'])
        frame.timestamp += pd.Timedelta(1,unit='D')
        self.assertTrue(audit(frame,calendar(),DAY,'2025-01-03',1)['unexpected'])

    def test_interval_and_source_comparison(self):
        five = aggregate_five(bars(),calendar(),DAY,DAY)
        self.assertEqual(compare(five,bars(5)),[])
        altered = bars(5)
        altered.loc[1,'high']+=1
        self.assertEqual(len(compare(five,altered)),1)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            aggregate_five(bars().iloc[:-1],calendar(),DAY,DAY)

    def test_contract_revisions_only_when_known(self):
        master = pd.DataFrame(dict(contract_id=['id']*2,lot=[75,65],source=['fixture']*2,
            expiry=['2025-03-27','2025-03-25'],known_at=['2024-01-01T00:00Z','2025-01-02T06:00Z'],
            effective_from=['2024-01-01T00:00Z','2025-01-02T05:00Z']))
        before=contract_at(master,'id','2025-01-02T05:30Z')
        self.assertEqual((before.lot,before.expiry),(75,'2025-03-27'))
        after=contract_at(master,'id','2025-01-02T06:00Z')
        self.assertEqual((after.lot,after.expiry),(65,'2025-03-25'))
        with self.assertRaises(ValueError):
            contract_at(master,'id','2025-03-26T05:30Z')


class AcquisitionTest(unittest.TestCase):
    @patch.dict(os.environ, {'UPSTOX_ACCESS_TOKEN': 'fixture-token'})
    def test_upstox_request_headers(self):
        for instrument, minutes in [('NSE_INDEX|Nifty 50', 1), ('NSE_INDEX|Nifty 50', 5),
                                    ('NSE_FO|54452|24-04-2025', 5)]:
            with self.subTest(instrument=instrument, minutes=minutes):
                sample = acquire.Sample('upstox', instrument, date.fromisoformat(DAY), minutes)
                request = acquire.Upstox().request(sample)
                headers = {key.lower(): value for key, value in request.header_items()}
                self.assertEqual(headers['user-agent'], 'NIFTY-AI-PRO/1.1')
                self.assertEqual(headers['accept'], 'application/json')
                self.assertEqual(headers['authorization'], 'Bearer fixture-token')
                self.assertEqual(request.get_method(), 'GET')

    @patch.dict(os.environ,{'UPSTOX_ACCESS_TOKEN':'secret-test','GROWW_ACCESS_TOKEN':'secret-test','DHAN_ACCESS_TOKEN':'secret-test'})
    def test_adapters_and_storage(self):
        s = acquire.Sample('upstox','NSE_INDEX|Nifty 50',date.fromisoformat(DAY))
        raw=json.dumps(dict(status='success',data={'candles':[['2025-01-02T09:15:00+05:30',100,101,99,100,4,0]]})).encode()
        with tempfile.TemporaryDirectory() as tmp, patch('acquire.fetch',return_value=raw):
            store=Path(tmp)
            for _ in range(2):
                record=acquire.acquire(s,store)
                self.assertNotIn('secret-test',json.dumps(record,default=str))
            self.assertEqual(len(list((store/'objects').iterdir())),1)
            self.assertEqual(len(list((store/'manifests').iterdir())),2)
            self.assertIn('09:16',record['first'])
        groww=acquire.Sample('groww','NSE-NIFTY',s.day)
        self.assertIn('/historical/candles?',acquire.Groww().request(groww).full_url)
        raw=raw.replace(b'"data"',b'"payload"')
        with self.assertRaisesRegex(ValueError,'verify'):
            acquire.candles(raw,groww)
        self.assertEqual(acquire.candles(raw,groww,'open',ZONE).timestamp.iloc[0].minute,16)
        rolling=acquire.DhanRolling().request(acquire.Sample('dhan','13:WEEK:1:ATM:CALL',s.day))
        self.assertEqual(json.loads(rolling.data)['strike'],'ATM')
        self.assertTrue(rolling.full_url.endswith('/charts/rollingoption'))

    def test_retry_limit_and_auth_failure(self):
        opener=Mock()
        opener.open.side_effect=[HTTPError('x',429,'limit',{'Retry-After':'2'},None),io.BytesIO(b'abc')]
        sleep=Mock()
        self.assertEqual(acquire.fetch(None,opener,sleep),b'abc')
        sleep.assert_called_once_with(2)
        opener.open.reset_mock()
        sleep.reset_mock()
        opener.open.side_effect=HTTPError('x',403,'denied',{'Retry-After':'2'},None)
        with self.assertRaisesRegex(ValueError,'403'):
            acquire.fetch(None,opener,sleep)
        opener.open.assert_called_once()
        sleep.assert_not_called()


class ResearchFixes(unittest.TestCase):
    def test_opening_flat_and_all_horizons_causality(self):
        for minutes in (1,5):
            frame = fixture().iloc[:75].copy()
            frame.timestamp = pd.date_range(f'{DAY} 09:15',periods=76,freq=f'{minutes}min',tz=ZONE)[1:]
            frame['session']=frame.timestamp.dt.date
            frame.attrs['minutes']=minutes
            frame.loc[1,'close']=frame.loc[0,'close']
            for h in (1,5,10,15,30):
                if h%minutes:
                    continue
                base=research.features(frame,h//minutes,opening=True)
                self.assertEqual(base.minute.iloc[0],minutes)
                if h==minutes:
                    self.assertEqual(base.movement.iloc[0],0)
                altered=frame.copy()
                altered.loc[11:,OHLC]*=2
                future=research.features(altered,h//minutes,opening=True)
                fields=['range','body','minute']
                pd.testing.assert_frame_equal(base[fields].head(10),future[fields].head(10))

    def test_single_class_holdout_and_empirical_momentum(self):
        frame=fixture()
        frame['session']=frame.timestamp.dt.date
        frame.loc[frame.session>=sorted(frame.session.unique())[64],'close']=22000
        info,pred=research.run(frame)
        self.assertIsNone(info['models']['constant']['heldout']['balanced_accuracy'])
        self.assertTrue(pred.actual_movement.eq(0).all())
        train,_,_=research.splits(research.features(frame))
        rate=train.loc[train.r1.eq(0),'target'].mean()
        expected_rate=train.target.mean() if pd.isna(rate) else rate
        self.assertAlmostEqual(pred.loc[pred.model=='momentum','p_up_raw'].iloc[0],expected_rate)

    def test_unique_experiment_and_lock(self):
        from importlib.metadata import version
        for line in Path('requirements.lock').read_text().splitlines():
            package,ver=line.split('==')
            self.assertEqual(version(package),ver)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixture.csv'
            bars().to_csv(path,index=False)
            out=Path(tmp)/'runs'
            for _ in range(2):
                with patch.object(sys,'argv',['research.py',str(path),'--out',str(out)]):
                    with self.assertRaises(ValueError):
                        research.main()
            runs=list(out.glob('*/run.json'))
            self.assertEqual(len(runs),2)
            self.assertTrue(all(json.loads(p.read_text())['status']=='failed' for p in runs))
            # Held-out exclusions come from pilot_sessions.py, so its bytes are part of the run identity.
            self.assertTrue(all(set(json.loads(p.read_text())['code_and_lock'])==
                                {'research.py','quality.py','pilot_sessions.py','requirements.lock'} for p in runs))


class ArchiveAndRollingTest(unittest.TestCase):
    @patch.dict(os.environ,{'DHAN_ACCESS_TOKEN':'test-only-secret'})
    def test_rolling_provenance_and_error_redaction(self):
        from datetime import datetime, timezone
        s = acquire.Sample('dhan','13:WEEK:1:ATM:CALL',date.fromisoformat(DAY),1,'FNO')
        fields = {k:[100.] for k in [*OHLC,'volume','strike','oi','iv','spot']}
        fields['timestamp']=[int(datetime(2025,1,2,4,tzinfo=timezone.utc).timestamp())]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch('acquire.fetch',return_value=json.dumps({'data':{'ce':fields}}).encode()):
                r=acquire.acquire(s,root)
                self.assertEqual(r['series'],'rolling relative strike')
                self.assertEqual(r['rows'],1)
                self.assertFalse((root/'candles').exists())
            with patch('acquire.fetch',return_value=b'test-only-secret'):
                with self.assertRaisesRegex(ValueError,'credential'):
                    acquire.acquire(s,root)
            self.assertTrue(all(b'test-only-secret' not in p.read_bytes()
                                for p in root.rglob('*') if p.is_file()))

    def test_nse_import_validates_date_and_hash(self):
        from sample_audit import audit_store
        s = acquire.Sample('nse','indices',date.fromisoformat(DAY))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'store'
            source=Path(tmp)/'index.csv'
            source.write_text('Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n'
                              'Nifty 50,02-01-2025,100,102,99,101\n')
            for _ in range(2):
                acquire.acquire(s,root,imported=source)
            self.assertEqual([x['close'] for x in audit_store(root)],[101])
            source.write_text(source.read_text().replace('02-01-2025','03-01-2025'))
            with self.assertRaisesRegex(ValueError,'unexpected index'):
                acquire.acquire(s,root,imported=source)
            self.assertEqual(len(list((root/'manifests').glob('*.json'))),3)
