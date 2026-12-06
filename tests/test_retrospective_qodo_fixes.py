"""Generated mount-table and actual bounded IPC regressions; no market inputs."""
import os
import sqlite3
import subprocess
import sys
import unittest

from retrospective_journal import SCHEMA_SQL, _capture_worker, read_journal
from retrospective_sandbox_probe import _mount_rows, _host_mount_guard, _child_mount_guard


def mountinfo(entries):
    return b''.join(f'{i} 0 0:1 / {path} {mode} - tmpfs none {mode}\n'.encode()
                    for i, (path, mode) in enumerate(entries, 1))


class QodoFixTests(unittest.TestCase):
    def test_nested_host_mounts(self):
        for path in ('/usr/lib', '/usr/lib/private', r'/usr/lib/vendor\040private', '/fixture/nested'):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'submount'):
                _host_mount_guard(mountinfo([('/', 'rw'), (path, 'ro')]), {'/usr/lib', '/fixture'})

    def test_host_ancestor_and_prefix_not_nested(self):
        _host_mount_guard(mountinfo([('/', 'rw'), ('/usr', 'ro'), ('/usr/libextra', 'rw')]), {'/usr/lib'})

    def test_child_mount_exactness(self):
        good = [('/', 'ro'), ('/usr/lib', 'ro'), ('/proc', 'ro'), ('/fixture', 'ro')]
        expected = {p for p, _ in good}
        self.assertTrue(_child_mount_guard(mountinfo(good), expected))
        for bad in (good+[('/usr/lib/private', 'ro')], good+[('/usr/lib', 'ro')], good[:-1], good[:-1]+[('/fixture', 'rw')]):
            self.assertFalse(_child_mount_guard(mountinfo(bad), expected))

    def test_mountinfo_malformed(self):
        self.assertEqual(_mount_rows(mountinfo([(r'/usr/lib/a\134b\040c', 'ro')])), [('/usr/lib/a\\b c', True)])
        for raw in (b'', b'not mountinfo', mountinfo([(r'/usr/lib/a\041b', 'ro')]), mountinfo([('/a/../b', 'ro')]), mountinfo([('/x', 'ro,rw')])):
            with self.assertRaises(ValueError): _mount_rows(raw)

    def run_child(self, code, raw=b'x', **kwargs):
        return _capture_worker([sys.executable, '-I', '-S', '-B', '-c', code], raw, **kwargs)

    def test_stream_output_exact_cap_and_overflow(self):
        self.assertEqual(self.run_child('import sys; sys.stdin.buffer.read(); sys.stdout.buffer.write(b"a"*256)', cap=256), (0,b'a'*256))
        with self.assertRaisesRegex(ValueError, 'output budget'):
            self.run_child('import sys; sys.stdin.buffer.read(); sys.stdout.buffer.write(b"a"*1000000)', cap=256)

    def test_duplex_pipe_no_deadlock(self):
        # Child fills output pipe before consuming input. Parent must drain both.
        result = self.run_child('import sys; sys.stdout.buffer.write(b"a"*131072); sys.stdout.flush(); d=sys.stdin.buffer.read(); print(len(d))', b'b'*1048576)
        self.assertEqual(result, (0,b'a'*131072+b'1048576\n'))

    def test_actual_timeout_and_early_stdin_close(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_child('import time; time.sleep(10)', timeout=.2)
        with self.assertRaisesRegex(ValueError,'closed input early'):
            self.run_child('import os; os.close(0)', b'x'*1048576)

    def test_real_journal_worker(self):
        with sqlite3.connect(':memory:') as db:
            for ddl in SCHEMA_SQL.values(): db.execute(ddl)
            db.execute('INSERT INTO registration VALUES(?,?,?)', ('a'*64,'b'*32,os.geteuid()))
            for i in range(120):
                db.execute('INSERT INTO attempts(job,source,sent,bytes,state,status,finished,approval_sha256) VALUES(?,?,?,?,?,?,?,?)', (str(i),'upstox',1,1,'stored',200,2,'a'*64))
                db.execute('INSERT INTO receipt_index VALUES(?,?)',(str(i),'a'*64))
            db.commit(); raw=db.serialize()
        reg, attempts, index = read_journal(raw)
        self.assertEqual((len(reg), len(attempts), len(index)),(1,120,120))


if __name__=='__main__': unittest.main()
