"""Synthetic wire-format fixtures; these are never archived as market data."""
import io
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import pandas as pd
import acquire
import intraday_pilot as pilot


def pack(records):
    out = io.BytesIO()
    with ZipFile(out,'w') as archive:
        archive.writestr(pilot.MEMBER, b'\n'.join(records))
    return out.getvalue()


class PilotTest(TestCase):
    @classmethod
    def setUpClass(cls):
        times = pd.date_range('2024-04-10 09:15', periods=22500, freq='s')
        cls.rows = [f"IXCASH20240410{t:%H:%M:%S}{10000+i:08d}00001234".encode()
                    for i,t in enumerate(times)]
        cls.daily = (b'Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n'
                     b'Nifty 50,10-04-2024,99,325,98,324\n')

    def test_field_selection_bucket_edges_and_reconciliation(self):
        one,five,report = pilot.build_pilot(pack(self.rows),self.daily)
        self.assertEqual(one.open.iloc[0],100)
        self.assertEqual(one.close.iloc[0],100.59)
        self.assertEqual(one.open.iloc[1],100.60)
        self.assertEqual(one.timestamp.iloc[0].strftime('%H:%M %z'),'09:16 +0530')
        self.assertEqual(five.timestamp.iloc[-1].strftime('%H:%M'),'15:30')
        self.assertEqual((len(one),len(five)),(375,75))
        self.assertEqual(report['sample_minus_official']['open'],1)
        self.assertFalse(report['five_minute_differences'])
        self.assertEqual(report['minute_quality']['closed'],['2024-04-11'])

    def test_corrupt_samples_fail_closed(self):
        for rows in (self.rows[1:], [self.rows[0], *self.rows[:-1]],
                     [self.rows[0][:-1], *self.rows[1:]],
                     [self.rows[0].replace(b'20240410',b'20240411'), *self.rows[1:]]):
            with self.assertRaises(ValueError):
                pilot.index_ticks(pack(rows))

    def test_wrong_reference_and_request_date(self):
        with self.assertRaisesRegex(ValueError,'identity'):
            pilot.read_daily(self.daily.replace(b'10-04',b'11-04'))
        with self.assertRaisesRegex(ValueError,'covers'):
            acquire.NSEArchive().request(acquire.Sample('nse','cm-index-sample',date(2024,4,11)))

    def test_checked_archive_and_offline_refusal(self):
        with TemporaryDirectory() as tmp, patch.object(pilot,'STORE',Path(tmp)):
            with self.assertRaisesRegex(ValueError,'missing archived'):
                pilot.public_input('indices',False)
            digest = sha256(b'original').hexdigest()
            path = Path(tmp)/'objects'/digest
            path.parent.mkdir()
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'checksum'):
                pilot.verified_object(Path(tmp),dict(sha256=digest))

    def test_same_day_upstox_comparison(self):
        one,five,report=pilot.build_pilot(pack(self.rows),self.daily)
        def reply(req):
            minutes = 5 if '/minutes/5/' in req.full_url else 1
            frame = five if minutes==5 else one
            rows = [[(r.timestamp-pd.Timedelta(minutes,unit='min')).isoformat(),
                     r.open,r.high,r.low,r.close,0,0] for r in frame.itertuples()]
            return json.dumps({'status':'success','data':{'candles':rows[::-1]}}).encode()
        with TemporaryDirectory() as tmp, patch.object(pilot,'STORE',Path(tmp)), \
                patch.dict('os.environ',{'UPSTOX_ACCESS_TOKEN':'fixture-token'}), \
                patch('acquire.fetch',side_effect=reply):
            result=pilot.broker_comparison(one,five,report['official_daily'])
            for interval, count, first in [('1', 375, '09:16'), ('5', 75, '09:20')]:
                self.assertEqual(result[interval]['rows'], count)
                self.assertEqual(result[interval]['first_close_ist'], f'2024-04-10 {first}:00+05:30')
                self.assertEqual(result[interval]['last_close_ist'], '2024-04-10 15:30:00+05:30')
            self.assertEqual(result['broker_1m_vs_5m'],[])
            self.assertEqual(result['1']['differences'],[])
            self.assertEqual(result['5']['minus_official_daily'],report['sample_minus_official'])
