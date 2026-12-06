from dataclasses import replace
from decimal import Decimal, localcontext
from hashlib import sha256
from datetime import date, timedelta
import json
import unittest
from unittest.mock import patch

from retrospective_contract import CLASS, FixtureManifest, manifest_digest, scheduled_windows
from retrospective_coverage import calendar_digest
from retrospective_prices import PAYLOAD_KIND, parse_price_fixture

CALENDAR = calendar_digest()


def row(stamp='2024-05-02T03:45:00Z', prices=('100.01','101.00','99.98','100.02')):
    return [stamp,*prices]


def fixture(rows=(), **changes):
    raw = json.dumps(dict(evidence_class=CLASS,kind=PAYLOAD_KIND,bars=list(rows))).encode()
    m = FixtureManifest('synthetic:prices','2024-05-01','2024-05-31',1,
                        '2026-12-03T00:00:00Z','a'*64,sha256(raw).hexdigest())
    return replace(m,**changes),raw


def run(m,raw,delay=0,**changes):
    kw = dict(expected_registration_sha256=m.registration_sha256,
              expected_manifest_sha256=manifest_digest(m),expected_calendar_sha256=CALENDAR,
              delay_native_bars=delay)
    kw.update(changes)
    return parse_price_fixture(m,raw,**kw)


def window(out,day,opening='09:15'):
    return next(w for w in out.windows if (w.session_day,w.window_open)==(day,opening))


class PriceTests(unittest.TestCase):
    def test_exact_decimal_and_clock(self):
        for minutes in (1,5):
            m,raw=fixture((row(),),minutes=minutes)
            for delay in (0,1,2):
                out=run(m,raw,delay)
                b,=out.bars
                self.assertEqual(b.close_utc,f'2024-05-02T03:{45+minutes:02}:00Z')
                h,n=divmod(45+minutes*(1+delay),60)
                self.assertEqual(b.hypothetical_first_use_utc,f'2024-05-02T{3+h:02}:{n:02}:00Z')
                self.assertEqual(b.ohlc,tuple(map(Decimal,row()[1:])))
                self.assertEqual(b.original_price_text,tuple(row()[1:]))
                self.assertIsNone(b.historical_release_utc)
                self.assertFalse(hasattr(b,'available_at'))
                self.assertEqual(out.retrieved_utc,m.retrieved_utc)
                self.assertEqual(out.manifest_sha256,manifest_digest(m))
                self.assertFalse(out.real_training_authorized or out.quality_authenticated or out.historical_release_authenticated)

    def test_decimal_precision_not_ambient_context(self):
        prices=('9999999999999999.000000000001','9999999999999999.000000000003',
                '9999999999999999.000000000000','9999999999999999.000000000002')
        m,raw=fixture((row(prices=prices),))
        with localcontext() as ctx:
            ctx.prec=2
            b,=run(m,raw).bars
        self.assertEqual(tuple(str(x) for x in b.ohlc),prices)
        self.assertEqual(b.original_price_text,prices)

    def test_bad_price_and_ohlc(self):
        bad=(0,True,None,100.01,'0','-1','NaN','Infinity','1e2','01',' 100','100.',
             '1.1234567890123','10000000000000000','１')
        for v in bad:
            m,raw=fixture((row(prices=(v,'101','99','100')),))
            with self.subTest(v=v), self.assertRaises(ValueError):
                run(m,raw)
        for prices in (('100','99','98','100'),('100','102','101','102'),('100','101','102','100')):
            m,raw=fixture((row(prices=prices),))
            with self.assertRaisesRegex(ValueError,'OHLC'):
                run(m,raw)

    def test_scope_identity_before_decode(self):
        m,raw=fixture()
        with patch('retrospective_prices.json.loads',side_effect=AssertionError('decoded')):
            for changes in ({'expected_registration_sha256':'b'*64},
                            {'expected_manifest_sha256':'b'*64},{'expected_calendar_sha256':'b'*64}):
                with self.assertRaisesRegex(ValueError,'identity'):
                    run(m,raw,**changes)
            for a,b in (('2022-01-01','2022-01-31'),('2024-04-01','2024-04-30'),
                        ('2025-01-01','2025-01-31'),('2026-01-01','2026-01-31')):
                with self.assertRaisesRegex(ValueError,'scope'):
                    parse_price_fixture(replace(m,start=a,end=b),object(),
                        expected_registration_sha256='a'*64,expected_manifest_sha256='b'*64,
                        expected_calendar_sha256=CALENDAR,delay_native_bars=0)
            with self.assertRaisesRegex(ValueError,'payload digest'):
                run(m,raw+b' ')

    def test_wrong_class_schema_duplicate_and_injection(self):
        m,raw=fixture()
        for doc in (dict(evidence_class='AUTHENTIC_ASOF',kind=PAYLOAD_KIND,bars=[]),
                    dict(evidence_class=CLASS,kind='upstox',bars=[]),
                    dict(evidence_class=CLASS,kind=PAYLOAD_KIND,bars=[],available_at='2024-05-02'),
                    dict(evidence_class=CLASS,kind=PAYLOAD_KIND,bars=[row()+['extra']]),
                    dict(evidence_class=CLASS,kind=PAYLOAD_KIND,bars=[dict(timestamp=row()[0])])):
            raw=json.dumps(doc).encode()
            with self.assertRaises(ValueError):
                run(replace(m,payload_sha256=sha256(raw).hexdigest()),raw)
        for raw in (b'{"bars":[],"bars":[]}', b'\xff', b'['*2000+b']'*2000):
            with self.assertRaises(ValueError):
                run(replace(m,payload_sha256=sha256(raw).hexdigest()),raw)

    def test_bad_start_and_order(self):
        for stamps in (('2024-05-01T03:45:00Z',),('2024-05-04T03:45:00Z',),
                       ('2024-05-02T03:44:00Z',),('2024-05-02T10:00:00Z',),
                       ('2024-06-03T03:45:00Z',),('2024-05-02T03:45:01Z',),
                       ('2024-05-02T03:45:00+00:00',),('2024-05-18T04:30:00Z',),
                       ('2024-05-02T03:45:00Z',)*2,('2024-05-02T03:46:00Z','2024-05-02T03:45:00Z')):
            m,raw=fixture(tuple(row(t) for t in stamps))
            with self.subTest(stamps=stamps),self.assertRaises(ValueError):
                run(m,raw)
        m,raw=fixture((row('2024-05-02T03:46:00Z'),),minutes=5)
        with self.assertRaises(ValueError):
            run(m,raw)

    def test_missing_gaps_and_session_reset(self):
        m,raw=fixture(tuple(row(t) for t in ('2024-05-02T03:45:00Z','2024-05-02T03:46:00Z',
            '2024-05-02T03:49:00Z','2024-05-03T03:45:00Z')))
        out=run(m,raw)
        self.assertEqual(tuple(b.contiguous_run for b in out.bars),(1,1,2,1))
        self.assertEqual(tuple(b.slot for b in out.bars),(1,2,5,1))
        w=window(out,'2024-05-02')
        self.assertEqual((w.scheduled,w.observed,w.missing,w.contiguous_runs,w.status),(375,3,372,2,'partial_window'))
        self.assertEqual(window(out,'2024-05-06').status,'empty_window')
        self.assertEqual(sum(w.observed for w in out.windows),len(out.bars))
        self.assertEqual(sum(w.missing+w.observed for w in out.windows),sum(w.scheduled for w in out.windows))

    def test_split_window_end_delay_and_full_grid(self):
        for minutes in (1,5):
            step=timedelta(minutes=minutes)
            grids=scheduled_windows(date(2024,5,18),minutes)
            rows=tuple(row((t-step).isoformat().replace('+00:00','Z')) for _,_,grid in grids for t in grid)
            m,raw=fixture(rows,minutes=minutes)
            out=run(m,raw,1)
            a,b=window(out,'2024-05-18'),window(out,'2024-05-18','11:30')
            self.assertEqual((a.status,b.status),('complete_window','complete_window'))
            self.assertEqual((a.observed,b.observed),(45//minutes,60//minutes))
            self.assertEqual((a.contiguous_runs,b.contiguous_runs),(1,1))
            self.assertFalse(out.bars[a.observed-1].hypothetical_within_window)
            self.assertEqual(out.bars[a.observed].slot,1)
            self.assertEqual(out.bars[a.observed].contiguous_run,1)
            self.assertFalse(out.bars[-1].hypothetical_within_window)

    def test_evening_native_grid(self):
        m,raw=fixture((row('2024-11-01T12:30:00Z'),),start='2024-11-01',end='2024-11-30',minutes=5)
        out=run(m,raw)
        self.assertEqual(out.bars[0].window_open,'18:00')
        self.assertEqual(out.bars[0].close_utc,'2024-11-01T12:35:00Z')
        self.assertEqual(window(out,'2024-11-01','18:00').scheduled,12)

    def test_empty_and_no_partial_result_on_error(self):
        m,raw=fixture()
        out=run(m,raw)
        self.assertEqual(out.bars,())
        self.assertTrue(out.windows)
        self.assertTrue(all(w.status=='empty_window' and w.missing==w.scheduled for w in out.windows))
        m,raw=fixture((row(),row('2024-05-02T03:46:00Z',('0','101','99','100'))))
        with self.assertRaises(ValueError):
            run(m,raw)

    def test_limits_and_scenarios(self):
        m,raw=fixture()
        for d in (-1,3,True,1.0):
            with self.assertRaises(ValueError):
                run(m,raw,d)
        with patch('retrospective_prices.MAX_BYTES',1):
            with self.assertRaisesRegex(ValueError,'bounded'):
                run(m,raw)
        with patch('retrospective_prices.MAX_ROWS',0):
            m,raw=fixture((row(),))
            with self.assertRaisesRegex(ValueError,'schema'):
                run(m,raw)


if __name__=='__main__':
    unittest.main()
