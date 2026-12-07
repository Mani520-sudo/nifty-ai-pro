from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
import shutil
import os
import sqlite3
import unittest
from unittest.mock import patch

from test_retrospective_full_inspection import build
from retrospective_production_inspection import _bound, inspect_original


class ProductionTests(unittest.TestCase):
    def setUp(self):
        # Generated fixtures must satisfy custody regardless of caller umask.
        previous = os.umask(0o077)
        try:
            self._build_fixture()
        finally:
            os.umask(previous)

    def _build_fixture(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.base=Path(t.name); root,self.expected,self.pins=build(self.base)
        self.app=self.base/'app'; self.app.mkdir(); data=self.app/'data'; data.mkdir()
        self.root=data/'warehouse-v1'; root.rename(self.root)
        (self.root/'synthetic-fixture-marker').unlink()
        (self.base/'.store.registration-id').rename(data/'.warehouse-v1.registration-id')
        for f in (self.base/'engine').iterdir(): f.rename(self.app/f.name)
        self.refs=self.base/'references'; self.db=self.root/'sealed/requests.sqlite'
        stamp=datetime.fromisoformat('2026-12-03T00:00:00+00:00').timestamp()
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE INDEX attempts_by_job ON attempts(job,id)')
            db.execute('UPDATE attempts SET sent=?,finished=?',(stamp-1,stamp+1))
            self.charged=db.execute('SELECT sum(bytes) FROM attempts').fetchone()[0]
        db.close()
    def run_bound(self): return _bound(self.app,self.refs,expected=self.expected,pins=self.pins,charged=self.charged)
    def change(self,sql):
        with sqlite3.connect(self.db) as db: db.execute(sql)
        db.close()
    def test_disabled_before_any_io(self):
        with patch('retrospective_production_inspection._bound',side_effect=AssertionError('opened')):
            with self.assertRaisesRegex(PermissionError,'not approved'):
                inspect_original(reference_root=None,owner_attestation=None,independent_review_bytes=None)
    def test_original_layout_unchanged(self):
        before={p:p.read_bytes() for p in self.base.rglob('*') if p.is_file()}
        out=self.run_bound(); self.assertEqual((out['verified_receipts'],out['complete_consistent_sessions']),(68,34))
        self.assertFalse(out['independent_custody_authenticated']); self.assertFalse(out['real_training_authorized'])
        self.assertEqual(before,{p:p.read_bytes() for p in self.base.rglob('*') if p.is_file()})
    def test_private_month_aggregate_alteration_rejected(self):
        from retrospective_inspection import _inspect_month
        def changed(**kwargs):
            report=_inspect_month(**kwargs)
            report['different_5m']+=1
            return report
        with patch('retrospective_production_inspection._inspect_month',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'private month aggregate mismatch'):
                self.run_bound()

    def test_private_evidence_required_and_never_returned(self):
        from retrospective_inspection import _inspect_month
        def missing(**kwargs):
            kwargs.pop('local_evidence')
            return _inspect_month(**kwargs)
        with patch('retrospective_production_inspection._inspect_month',side_effect=missing):
            with self.assertRaisesRegex(ValueError,'private month evidence missing'):
                self.run_bound()
        out=self.run_bound()
        from retrospective_launcher import COUNT_FIELDS,FALSE_FIELDS,FIXED_COUNTS
        self.assertEqual(set(out),set(COUNT_FIELDS)|set(FALSE_FIELDS)|set(FIXED_COUNTS)|{'evidence_class'})
        self.assertTrue(all(type(v) in (str,int,bool) for v in out.values()))

    def test_extra_schema(self):
        self.change('CREATE TABLE extra(x)')
        with self.assertRaisesRegex(ValueError,'DDL mismatch'): self.run_bound()
    def test_missing_index(self):
        self.change('DROP INDEX attempts_by_job')
        with self.assertRaisesRegex(ValueError,'DDL mismatch'): self.run_bound()
    def test_receipt_clock(self):
        self.change('UPDATE attempts SET sent=1,finished=2')
        with patch('retrospective_production_inspection._inspect_month',side_effect=AssertionError('parsed')):
            with self.assertRaisesRegex(ValueError,'charge/time mismatch'): self.run_bound()
    def test_late_raw_tamper_preflight(self):
        import json
        p=next((self.root/'sealed/receipts/development').glob('upstox_2024-12-*_5.json'))
        r=json.loads(p.read_bytes()); raw=self.root/'sealed/raw/development/upstox'/r['sha256']; raw.write_bytes(raw.read_bytes()+b' ')
        with patch('retrospective_production_inspection._inspect_month',side_effect=AssertionError('parsed')):
            with self.assertRaisesRegex(ValueError,'raw payload mismatch'): self.run_bound()
    def test_wrong_total(self):
        self.charged+=1
        with self.assertRaisesRegex(ValueError,'charge total mismatch'): self.run_bound()
    def test_reference_pin(self):
        (self.refs/'PHASE_2C_WAREHOUSE_REPORT.md').write_text('changed')
        with self.assertRaisesRegex(ValueError,'reference digest mismatch'): self.run_bound()

if __name__=='__main__': unittest.main()
