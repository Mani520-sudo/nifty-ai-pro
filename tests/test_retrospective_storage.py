import fcntl
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from datetime import date, timedelta

from retrospective_storage import MARKER, digest, inspect_fixture_store


def enc(x):
    return json.dumps(x, separators=(',', ':')).encode()


def build(root):
    def put(name, raw):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
        return p
    root.chmod(0o700)
    put('synthetic-fixture-marker', MARKER)
    put('lock', b'')
    anchor = '1'*32
    put('synthetic-anchor', anchor.encode())
    start, end = date(2024,5,1), date(2024,5,31)
    jobs = {n:(f'upstox_{start}_{end}_{n}',
            f'https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/{n}/{end}/{start}') for n in (1,5)}
    plan = dict(instrument='NSE_INDEX|Nifty 50', start='2022-01-01',
        split_policy=dict(development_end='2024-12-31', inspected=['2022-01-03','2024-04-10'], embargo_sessions=[]),
        rights={'upstox':{'id':'upstox-private-v1'}},
        calendar=[dict(date=str(start+timedelta(days=i)), windows=[['09:15','09:20']] if i==1 else []) for i in range(31)],
        routes=[url for _,url in jobs.values()])
    reg = enc(dict(plan=plan))
    expected = digest(reg)
    put('sealed/registration.json', reg)
    dbpath = root/'sealed/requests.sqlite'
    with sqlite3.connect(dbpath) as db:
        db.executescript('CREATE TABLE registration(fingerprint,ledger_id,evaluator_uid); CREATE TABLE attempts(id INTEGER PRIMARY KEY,job,source,bytes,state,finished); CREATE TABLE reviews(attempt_id INTEGER PRIMARY KEY); CREATE TABLE receipt_index(job TEXT PRIMARY KEY,digest);')
        db.execute('INSERT INTO registration VALUES(?,?,?)', (expected,anchor,os.geteuid()))
        for n,(key,url) in jobs.items():
            rows = [[f'2024-05-02T09:{15+i}:00+05:30',100,101,99,100,0,0] for i in range(0,5,n)]
            raw = enc(dict(status='success',data=dict(candles=rows)))
            body = enc(dict(job=key,url=url,source='upstox',plan=expected,rights='upstox-private-v1',sha256=digest(raw),size=len(raw),received_utc='2026-12-03T00:00:00+00:00'))
            put(f'sealed/receipts/development/{key}.json',body)
            put(f'sealed/raw/development/upstox/{digest(raw)}',raw)
            db.execute('INSERT INTO receipt_index VALUES(?,?)',(key,digest(body)))
            db.execute('INSERT INTO attempts(job,source,bytes,state,finished) VALUES(?,?,?,?,?)',(key,'upstox',len(raw),'stored',1))
    db.close()
    # Protected entries are deliberately poisonous if opened.
    put('sealed/receipts/sealed/poison',b'not a receipt')
    put('sealed/raw/validation/poison',b'not a payload')
    return expected


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.expected = build(self.root)

    def run_store(self, **changes):
        args = dict(year=2024,month=5,expected_registration_sha256=self.expected)
        args.update(changes)
        return inspect_fixture_store(self.root,**args)

    def change_db(self, sql):
        db = sqlite3.connect(self.root/'sealed/requests.sqlite')
        with db:
            db.execute(sql)
        db.close()

    def test_complete_read_only_and_scope(self):
        before = {p.relative_to(self.root): (p.read_bytes(),p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file()}
        out = self.run_store()
        after = {p.relative_to(self.root): (p.read_bytes(),p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before,after)
        self.assertEqual(out['complete_consistent_sessions'],1)
        self.assertFalse(out['real_training_authorized'])

    def test_protected_months_before_root_open(self):
        with patch('retrospective_storage.fixture_storage',side_effect=AssertionError('opened')):
            for y,m in ((2022,1),(2024,4),(2025,1),(2026,1)):
                with self.assertRaisesRegex(ValueError,'scope'):
                    self.run_store(year=y,month=m)

    def test_marker_missing_and_permissions(self):
        marker = self.root/'synthetic-fixture-marker'
        marker.unlink()
        with self.assertRaises(FileNotFoundError): self.run_store()
        marker.write_bytes(MARKER)
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError,'private fixture root'): self.run_store()

    def test_symlink_directory_and_file(self):
        receipt_dir = self.root/'sealed/receipts/development'
        real = receipt_dir.with_name('renamed')
        receipt_dir.rename(real)
        receipt_dir.symlink_to(real,target_is_directory=True)
        with self.assertRaises(OSError): self.run_store()
        receipt_dir.unlink(); real.rename(receipt_dir)
        p = next(receipt_dir.iterdir()); real = p.with_suffix('.copy')
        p.rename(real); p.symlink_to(real)
        with self.assertRaises(OSError): self.run_store()

    def test_hardlink_and_fifo(self):
        p = next((self.root/'sealed/raw/development/upstox').iterdir())
        alias = p.with_suffix('.alias'); os.link(p,alias)
        with self.assertRaisesRegex(ValueError,'unsafe fixture file'): self.run_store()
        alias.unlink(); p.unlink(); os.mkfifo(p)
        with self.assertRaisesRegex(ValueError,'unsafe fixture file'): self.run_store()

    def test_lock_contention_and_absence(self):
        with (self.root/'lock').open('rb') as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError): self.run_store()
        (self.root/'lock').unlink()
        with self.assertRaises(FileNotFoundError): self.run_store()
        self.assertFalse((self.root/'lock').exists())

    def test_sidecars_even_dangling_symlink(self):
        for suffix in ('-wal','-shm','-journal'):
            p = self.root/('sealed/requests.sqlite'+suffix)
            p.symlink_to(self.root/'missing')
            with self.assertRaisesRegex(ValueError,'sidecar'): self.run_store()
            p.unlink()

    def test_anchor_and_registration(self):
        (self.root/'synthetic-anchor').write_text('2'*32)
        with self.assertRaisesRegex(ValueError,'anchor mismatch'): self.run_store()
        (self.root/'synthetic-anchor').write_text('1'*32)
        with self.assertRaisesRegex(ValueError,'registration mismatch'):
            self.run_store(expected_registration_sha256='0'*64)

    def test_journal_hold_before_raw(self):
        for state, finished, message in [('reserved','NULL','unfinished'),('denied','1','hold')]:
            self.change_db(f"UPDATE attempts SET state='{state}',finished={finished}")
            with patch('retrospective_inspection.inspect_fixture_month',side_effect=AssertionError('parsed')):
                with self.assertRaisesRegex(ValueError,message): self.run_store()

    def test_missing_index_and_tamper(self):
        self.change_db('DELETE FROM receipt_index')
        with self.assertRaisesRegex(ValueError,'receipt index'): self.run_store()

    def test_raw_payload_tamper(self):
        for p in (self.root/'sealed/raw/development/upstox').iterdir():
            p.write_bytes(p.read_bytes()+b' ')
        with patch('retrospective_inspection.inspect_fixture_month',side_effect=AssertionError('parsed')):
            with self.assertRaisesRegex(ValueError,'raw payload mismatch'): self.run_store()

    def test_control_change_during_parser(self):
        def change(**kwargs):
            (self.root/'synthetic-anchor').write_text('2'*32)
            return {'fake':True}
        with patch('retrospective_inspection.inspect_fixture_month',side_effect=change):
            with self.assertRaisesRegex(ValueError,'control state changed'): self.run_store()


if __name__ == '__main__':
    unittest.main()
