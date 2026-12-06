import fcntl
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from retrospective_projection import PinnedFiles


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root=Path(t.name); self.root.chmod(0o700)
        (self.root/'allowed').mkdir(mode=0o700)
        for name,body in [('allowed/data',b'abc'),('excluded',b'private sentinel'),('lock',b'')]:
            p=self.root/name; p.write_bytes(body); p.chmod(0o600)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY); self.addCleanup(os.close,self.fd)

    def test_exact_projection_and_deduplication(self):
        with PinnedFiles() as p:
            for _ in range(2): self.assertEqual(p.pin(self.fd,('allowed','data'),('dest',),3),3)
            self.assertEqual(p.destinations(),(('dest',),)); self.assertEqual(p.totals(),(1,3))
            self.assertEqual(p.read(('dest',)),b'abc'); p.recheck()
            self.assertFalse(os.get_inheritable(p.descriptor(('dest',))))
            with self.assertRaises(OSError): os.write(p.descriptor(('dest',)),b'x')
            self.assertEqual((self.root/'excluded').read_bytes(),b'private sentinel')

    def test_path_conflicts(self):
        with PinnedFiles() as p:
            p.pin(self.fd,('allowed','data'),('a','b'),3)
            for dest in (('a',),('a','b','c'),('a','b')):
                with self.assertRaises(ValueError): p.pin(self.fd,('excluded',),dest,100)
            for parts in (('..','excluded'),('allowed/data',),('',),('a\x00',)):
                with self.assertRaises(ValueError): p.pin(self.fd,parts,('x',),100)

    def test_symlink_hardlink_and_fifo_rejected(self):
        (self.root/'link').symlink_to('excluded'); os.link(self.root/'excluded',self.root/'hard')
        os.mkfifo(self.root/'fifo',0o600)
        with PinnedFiles() as p:
            for name in ('link','hard','fifo'):
                with self.subTest(name=name), self.assertRaises((OSError,ValueError)):
                    p.pin(self.fd,(name,),('x',),100)
            self.assertEqual(p.totals(),(0,0))

    def test_ancestor_permissions(self):
        (self.root/'allowed').chmod(0o777)
        with PinnedFiles() as p, self.assertRaises(ValueError): p.pin(self.fd,('allowed','data'),('x',),3)

    def test_replacement_and_inplace_change(self):
        for replace in (True,False):
            with self.subTest(replace=replace), PinnedFiles() as p:
                f=self.root/'allowed/data'; f.write_bytes(b'abc'); f.chmod(0o600)
                p.pin(self.fd,('allowed','data'),('x',),3)
                if replace: f.rename(f.with_name('old')); f.write_bytes(b'abc'); f.chmod(0o600)
                else: f.write_bytes(b'longer')
                with self.assertRaises(ValueError): p.recheck()

    def test_lock_inode_and_contention(self):
        with PinnedFiles() as p:
            p.pin(self.fd,('lock',),('lock',),0)
            fcntl.flock(p.descriptor(('lock',)),fcntl.LOCK_SH|fcntl.LOCK_NB)
            other=os.open(self.root/'lock',os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError): fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
            finally: os.close(other)
        other=os.open(self.root/'lock',os.O_RDONLY)
        try: fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
        finally: os.close(other)

    def test_frozen_selection(self):
        with PinnedFiles() as p:
            p.pin(self.fd,('allowed','data'),('x',),3)
            view=p.freeze()
            self.assertEqual(view.destinations(),(('x',),))
            self.assertEqual(os.pread(view.descriptor(('x',)),3,0),b'abc')
            self.assertFalse(hasattr(view,'pin'))
            self.assertFalse(hasattr(view,'_entries'))
            self.assertFalse(hasattr(view,'read'))
            with self.assertRaises(AttributeError): view.destinations=()
            with self.assertRaises(KeyError): view.descriptor(('excluded',))
            with self.assertRaises(ValueError): p.pin(self.fd,('excluded',),('excluded',),100)
            with self.assertRaises(ValueError): p.freeze()
            p.recheck()
        with self.assertRaises(ValueError): view.descriptor(('x',))
        with self.assertRaises(ValueError): view.destinations()

    def test_limits_and_cleanup(self):
        with PinnedFiles() as p:
            with self.assertRaises(ValueError): p.pin(self.fd,('allowed','data'),('x',),2)
            p.pin(self.fd,('allowed','data'),('x',),3); fd=p.descriptor(('x',))
            with patch('retrospective_projection.MAX_FILES',1), self.assertRaises(ValueError):
                p.pin(self.fd,('lock',),('l',),0)
            with patch('retrospective_projection.MAX_BYTES',3), self.assertRaises(ValueError):
                p.pin(self.fd,('excluded',),('y',),100)
        with self.assertRaises(OSError): os.fstat(fd)
        with self.assertRaises(ValueError): p.destinations()


if __name__=='__main__': unittest.main()
