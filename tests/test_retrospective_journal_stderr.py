"""Regression: worker requires no device node, and stderr is fail-closed."""
import os
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from retrospective_journal import SCHEMA_SQL, _capture_worker, read_journal


class JournalStderrTests(unittest.TestCase):
    def run_child(self, code, raw=b'x', **kwargs):
        return _capture_worker([sys.executable,'-I','-S','-B','-c',code],raw,**kwargs)

    def test_real_worker_no_devnull(self):
        with sqlite3.connect(':memory:') as db:
            for ddl in SCHEMA_SQL.values(): db.execute(ddl)
            db.execute('INSERT INTO registration VALUES(?,?,?)',('a'*64,'b'*32,os.geteuid()))
            for i in range(120):
                db.execute('INSERT INTO attempts(job,source,sent,bytes,state,status,finished,approval_sha256) VALUES(?,?,?,?,?,?,?,?)',(str(i),'upstox',1,1,'stored',200,2,'a'*64))
                db.execute('INSERT INTO receipt_index VALUES(?,?)',(str(i),'a'*64))
            db.commit(); raw=db.serialize()
        with patch.object(subprocess.Popen,'_get_devnull',side_effect=FileNotFoundError('/dev/null')):
            reg,attempts,index=read_journal(raw)
        self.assertEqual((len(reg),len(attempts),len(index)),(1,120,120))

    def test_stderr_rejected_not_forwarded(self):
        for code in ('import sys; sys.stderr.write("private-fixture-marker")',
                     'import os; os.write(2,b"x"*1000000)',
                     'import sys; sys.stdin.buffer.read(); print("ok"); sys.stderr.write("late")'):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError,'^unexpected journal worker stderr$'):
                self.run_child(code)

    def test_duplex_with_empty_stderr(self):
        self.assertEqual(self.run_child('import sys; sys.stdout.buffer.write(b"a"*131072); sys.stdout.flush(); print(len(sys.stdin.buffer.read()))',b'x'*1048576),(0,b'a'*131072+b'1048576\n'))

    def test_output_cap(self):
        self.assertEqual(self.run_child('import sys; sys.stdin.buffer.read(); print("abc",end="")',cap=3),(0,b'abc'))
        with self.assertRaisesRegex(ValueError,'output budget'):
            self.run_child('import sys; sys.stdin.buffer.read(); print("abcd",end="")',cap=3)

    def test_timeout(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_child('import time; time.sleep(10)',timeout=.2)


if __name__=='__main__': unittest.main()
