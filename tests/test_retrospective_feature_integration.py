"""Authored integration tests; execute with the pinned full candidate."""
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import unittest
from retrospective_features import build_fixture_features
from retrospective_contract import manifest_digest
from test_retrospective_prices import fixture, row, CALENDAR


def build(m, raw, delay=0, **changes):
    args = dict(expected_registration_sha256=m.registration_sha256,
                expected_manifest_sha256=manifest_digest(m),
                expected_calendar_sha256=CALENDAR,
                delay_native_bars=delay,lookback=2)
    args.update(changes)
    return build_fixture_features(m,raw,**args)


class FeatureIntegrationTests(unittest.TestCase):
    def test_raw_prices_to_features(self):
        for minutes in (1,5):
            t = datetime(2024,5,2,3,45,tzinfo=timezone.utc)
            stamps = [(t+timedelta(minutes=minutes*i)).isoformat().replace('+00:00','Z') for i in range(2)]
            m, raw = fixture((row(stamps[0],('100','104','98','102')),
                              row(stamps[1],('102','108','101','106'))),minutes=minutes)
            for delay in (0,1,2):
                out = build(m,raw,delay)
                rows = [r for r in out.rows if r.day=='2024-05-02']
                self.assertEqual(len(rows),75//minutes)
                self.assertEqual(rows[delay+1].values[3],Fraction(2,51))
                self.assertFalse(out.real_training_authorized or out.historical_release_authenticated)
                self.assertEqual(out.payload_sha256,m.payload_sha256)

    def test_empty_and_protected(self):
        m,raw=fixture()
        out=build(m,raw)
        self.assertTrue(out.rows)
        self.assertTrue(all(r.status=='missing_anchor' and r.values is None for r in out.rows))
        with self.assertRaises(ValueError): build(m,raw,expected_calendar_sha256='b'*64)
        with self.assertRaises(ValueError): build(m,raw+b' ')

    def test_split_and_evening(self):
        m,raw=fixture((row('2024-05-18T06:00:00Z'),))
        rows=build(m,raw).rows
        self.assertEqual(len([r for r in rows if r.day=='2024-05-18']),45)
        self.assertFalse(any(r.opening=='11:30' for r in rows))
        m,raw=fixture((row('2024-11-01T12:30:00Z'),),start='2024-11-01',end='2024-11-30')
        self.assertFalse(any(r.day=='2024-11-01' for r in build(m,raw).rows))
