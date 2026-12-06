from dataclasses import replace
from datetime import date
import unittest

from retrospective_contract import fixture_clocks, manifest_digest, scheduled_windows
from retrospective_coverage import FixtureBatch, calendar_digest, study_coverage
from test_retrospective_contract import fixture, run


def batch(stamps=(), **kwargs):
    m, raw = fixture(stamps, **kwargs)
    return FixtureBatch(m, raw, manifest_digest(m))


def coverage(batches=(), minutes=1, delay=0, **kwargs):
    args = dict(minutes=minutes, delay_native_bars=delay,
                expected_calendar_sha256=calendar_digest(), expected_registration_sha256='a'*64)
    args.update(kwargs)
    return study_coverage(batches, **args)


def window(result, day, opening='09:15'):
    return next(w for w in result.windows if (w.day, w.opening)==(day, opening))


class CoverageTests(unittest.TestCase):
    def test_closed_dates_and_split_gap(self):
        for stamp in ('2024-05-01T03:46:00Z','2024-05-20T03:46:00Z',
                      '2024-05-04T03:46:00Z','2024-05-18T05:00:00Z'):
            m, raw = fixture((stamp,))
            with self.assertRaises(ValueError):
                run(m, raw)

    def test_special_windows(self):
        for minutes in (1,5):
            grid = scheduled_windows(date(2024,5,18),minutes)
            self.assertEqual(tuple(len(x[2]) for x in grid),(45//minutes,60//minutes))
            stamps = tuple(t.isoformat().replace('+00:00','Z') for _,_,g in grid for t in g)
            r = coverage((batch(stamps,minutes=minutes),),minutes=minutes)
            a,b = window(r,'2024-05-18'),window(r,'2024-05-18','11:30')
            self.assertEqual((a.status,b.status),('complete_window','complete_window'))
            self.assertEqual((a.morning_closes,b.morning_closes),(45//minutes,0))
            self.assertEqual(b.hypothetical_timely,0)

    def test_evening_and_special_saturday(self):
        stamps = ('2024-11-01T12:31:00Z',)
        r = coverage((batch(stamps,start='2024-11-01',end='2024-11-30'),))
        w = window(r,'2024-11-01','18:00')
        self.assertEqual((w.scheduled,w.observed,w.morning_closes),(60,1,0))
        self.assertEqual(len(scheduled_windows(date(2024,1,20),1)[0][2]),375)
        self.assertEqual(scheduled_windows(date(2024,1,22),1),())

    def test_missing_and_excluded_denominator(self):
        r = coverage()
        days = {w.day for w in r.windows}
        self.assertEqual(tuple(sum(d.startswith(str(y)) for d in days) for y in (2022,2023,2024)),
                         (248,246,249))
        self.assertEqual(len({w.day for w in r.windows if w.status=='excluded_scope'}),40)
        self.assertEqual(window(r,'2022-01-03').status,'excluded_scope')
        self.assertEqual(window(r,'2024-04-09').status,'excluded_scope')
        self.assertEqual(window(r,'2024-05-02').status,'absent_batch')
        self.assertEqual(sum(w.observed for w in r.windows),0)
        self.assertEqual(sum(w.missing for w in r.windows),sum(w.scheduled for w in r.windows))
        self.assertFalse(r.real_training_authorized)
        self.assertFalse(r.historical_release_authenticated)
        r5=coverage(minutes=5)
        self.assertEqual(sum(w.scheduled for w in r.windows),5*sum(w.scheduled for w in r5.windows))

    def test_partial_empty_and_delay(self):
        b = batch(('2024-05-02T03:46:00Z','2024-05-02T05:00:00Z'))
        r = coverage((b,),delay=1)
        w = window(r,'2024-05-02')
        self.assertEqual((w.status,w.scheduled,w.observed,w.missing),('partial_window',375,2,373))
        self.assertEqual((w.morning_closes,w.morning_observed,w.hypothetical_timely),(75,2,1))
        self.assertEqual(window(r,'2024-05-03').status,'empty_window')
        self.assertEqual(window(coverage((b,)),'2024-05-02').hypothetical_timely,2)

    def test_scope_and_identity_preflight(self):
        b=batch()
        for batches in ((b,b),(replace(b,expected_manifest_sha256='b'*64),),
                        (replace(b,manifest=replace(b.manifest,start='2025-05-01',end='2025-05-31')),)):
            with self.assertRaises(ValueError):
                coverage(batches)
        with self.assertRaisesRegex(ValueError,'calendar identity'):
            coverage((object(),),expected_calendar_sha256='b'*64)
        with self.assertRaises(ValueError):
            coverage((b,),minutes=5)
        with self.assertRaises(ValueError):
            coverage((b,),expected_registration_sha256='b'*64)

    def test_canonical_batch_order(self):
        a=batch(); b=batch(start='2024-06-01',end='2024-06-30')
        self.assertEqual(coverage((a,b)),coverage((b,a)))


if __name__=='__main__':
    unittest.main()
