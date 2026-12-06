"""Regression coverage for the three R1 reader findings; generated fixtures only."""
from datetime import datetime, timezone
from fractions import Fraction
import json
import math
import os
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

import test_retrospective_production_inspection as fixtures
from retrospective_production_inspection import _in_attempt
from retrospective_journal import _inspect, _tokens, read_journal
from retrospective_storage import digest


class ReaderR2Tests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.ProductionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.db=self.fixture.db
        self.epoch=int(datetime(2026,12,3,tzinfo=timezone.utc).timestamp())

    def test_both_endpoints_exact_and_adjacent(self):
        t=self.epoch
        for stamp,lo,hi,ok in [
            ('2026-12-03T00:00:00+00:00',t,t+1,True),
            ('2026-12-03T00:00:00+00:00',t-1,t,True),
            ('2026-12-03T00:00:00+00:00',math.nextafter(t,math.inf),t+1,False),
            ('2026-12-03T00:00:00+00:00',t-1,math.nextafter(t,-math.inf),False),
            ('2026-12-03T00:00:00+00:00',math.nextafter(t,-math.inf),t+1,True),
            ('2026-12-03T00:00:00+00:00',t-1,math.nextafter(t,math.inf),True),
        ]:
            with self.subTest(stamp=stamp,lo=lo,hi=hi):
                self.assertEqual(_in_attempt(stamp,lo,hi),ok)

    def test_fractional_rounding_at_both_sides(self):
        t=self.epoch
        exact=Fraction(t)+Fraction(1,1000000)
        rounded=float(exact)
        self.assertLess(Fraction(rounded),exact)
        stamp='2026-12-03T00:00:00.000001+00:00'
        self.assertFalse(_in_attempt(stamp,t-1,rounded))
        self.assertTrue(_in_attempt(stamp,rounded,t+1))
        self.assertFalse(_in_attempt(stamp,math.nextafter(rounded,math.inf),t+1))
        self.assertTrue(_in_attempt(stamp,t-1,math.nextafter(rounded,math.inf)))

    def test_non_writer_timestamps(self):
        t=self.epoch
        for stamp in ('2026-12-03T00:00:00.000000001+00:00',
                      '2026-12-03T00:00:00.000000+00:00',
                      '2026-12-03T00:00:00.1+00:00',
                      '2026-12-03T00:00:00Z',
                      '2026-12-03T05:30:00+05:30'):
            self.assertFalse(_in_attempt(stamp,t-1,t+1))

    def test_realistic_receipt_boundary_before_parser(self):
        p=next((self.fixture.root/'sealed/receipts/development').iterdir())
        receipt=json.loads(p.read_bytes())
        receipt['received_utc']='2026-12-03T00:00:00.000001+00:00'
        body=json.dumps(receipt,separators=(',',':')).encode()
        p.write_bytes(body)
        with sqlite3.connect(self.db) as db:
            db.execute('UPDATE receipt_index SET digest=? WHERE job=?',(digest(body),receipt['job']))
            db.execute('UPDATE attempts SET finished=? WHERE job=?',(float(Fraction(self.epoch)+Fraction(1,1000000)),receipt['job']))
        db.close()
        with patch('retrospective_production_inspection._inspect_month',side_effect=AssertionError('parsed')):
            with self.assertRaisesRegex(ValueError,'charge/time mismatch'):
                self.fixture.run_bound()

    def test_fixture_custody_under_group_writable_umask(self):
        fixture=fixtures.ProductionTests()
        self.addCleanup(fixture.doCleanups)
        previous=os.umask(0o002)
        try:
            fixture.setUp()
            # setUp must restore the caller's umask, even while fixing fixture modes.
            self.assertEqual(os.umask(0o002),0o002)
            result=fixture.run_bound()
            self.assertEqual(result['verified_receipts'],68)
            self.assertEqual(result['complete_consistent_sessions'],34)
        finally:
            os.umask(previous)

    def test_declared_type_token_boundary(self):
        self.assertNotEqual(_tokens('INTEGER'),_tokens('I NTEGER'))
        with sqlite3.connect(self.db) as db:
            db.execute('PRAGMA writable_schema=ON')
            db.execute("UPDATE sqlite_master SET sql=replace(sql,'bytes INTEGER','bytes I NTEGER') WHERE name='attempts'")
            db.execute('PRAGMA writable_schema=OFF')
        db.close()
        with self.assertRaisesRegex(ValueError,'DDL mismatch'):
            read_journal(self.db.read_bytes())

    def test_over_cardinality(self):
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO attempts(job,source,sent,bytes,state,status,finished,approval_sha256) SELECT job,source,sent,bytes,state,status,finished,approval_sha256 FROM attempts LIMIT 1")
        db.close()
        with self.assertRaisesRegex(ValueError,'cardinality'):
            _inspect(self.db.read_bytes())
        with self.assertRaisesRegex(ValueError,'validation or execution budget'):
            read_journal(self.db.read_bytes())

    def test_vm_budget_exhaustion(self):
        with self.assertRaisesRegex(sqlite3.OperationalError,'interrupted'):
            _inspect(self.db.read_bytes(),steps=100)

    def test_subprocess_timeout_fails_closed(self):
        with patch('retrospective_journal._capture_worker',side_effect=subprocess.TimeoutExpired('worker',8)):
            with self.assertRaisesRegex(ValueError,'execution budget exhausted'):
                read_journal(self.db.read_bytes())


if __name__=='__main__': unittest.main()
