"""Synthetic full-scope selection checks; no original warehouse access."""
import fcntl
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrospective_fixture_launch import _generated
from retrospective_projection import PinnedFiles
from retrospective_projection_plan import _fixture_plan, plan_original, STORE


class ProjectionPlanTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); _generated(self.root)
        self.base=self.root/'generated'
        self.cfg=json.loads((self.root/'generated-config.json').read_text())
        self.store=self.base/'app/data/warehouse-v1'

    def plan(self):
        return _fixture_plan(self.base,**self.cfg)

    def test_exact_paths_and_no_raw_read(self):
        excluded=self.store/'sealed/raw/validation'
        excluded.mkdir(mode=0o700); (excluded/'sentinel').write_bytes(b'not allowed')
        read=PinnedFiles.read
        def guarded(p,dest):
            if dest[:len(STORE)+2]==STORE+('sealed','raw'):
                raise AssertionError('raw bytes read by planner')
            return read(p,dest)
        with patch.object(PinnedFiles,'read',guarded), self.plan() as p:
            paths=p.destinations()
            receipts=[d for d in paths if d[:len(STORE)+3]==STORE+('sealed','receipts','development')]
            raws=[d for d in paths if d[:len(STORE)+4]==STORE+('sealed','raw','development','upstox')]
            self.assertEqual(len(receipts),68)
            self.assertEqual(len(raws),68)
            self.assertEqual(len(paths),68+68+12+8+4)
            self.assertFalse(any('validation' in d or 'sentinel' in d for d in paths))
            self.assertFalse(any('upstox_2022-01-' in d[-1] or 'upstox_2024-04-' in d[-1] for d in receipts))
            self.assertEqual((self.store/'lock').stat().st_ino,os.fstat(p.descriptor(STORE+('lock',))).st_ino)
            fd=os.open(self.store/'lock',os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError): fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            finally: os.close(fd)

    def test_cannot_extend_selection(self):
        excluded=self.store/'sealed/raw/validation'
        excluded.mkdir(mode=0o700); (excluded/'sentinel').write_bytes(b'not allowed')
        with self.plan() as selected:
            self.assertFalse(hasattr(selected,'pin'))
            self.assertFalse(hasattr(selected,'_entries'))
            self.assertFalse(hasattr(selected,'read'))
            with self.assertRaises(KeyError):
                selected.descriptor(STORE+('sealed','raw','validation','sentinel'))
            self.assertEqual(len(selected.destinations()),160)
        with self.assertRaises(ValueError): selected.destinations()

    def test_tampered_receipt_before_raw_open(self):
        receipt=sorted((self.store/'sealed/receipts/development').iterdir())[-1]
        receipt.write_bytes(receipt.read_bytes()+b' ')
        pin=PinnedFiles.pin
        def guarded(p,root,parts,dest,cap):
            if parts[:2]==('sealed','raw'): raise AssertionError('raw opened')
            return pin(p,root,parts,dest,cap)
        with patch.object(PinnedFiles,'pin',guarded), self.assertRaises(ValueError):
            with self.plan(): self.fail('yielded invalid projection')

    def test_mutation_rejected_on_exit(self):
        with self.assertRaisesRegex(ValueError,'source changed'):
            with self.plan():
                raw=next((self.store/'sealed/raw/development/upstox').iterdir())
                raw.write_bytes(raw.read_bytes()+b' ')

    def test_original_disabled(self):
        with patch('retrospective_projection_plan._root',side_effect=AssertionError('opened')):
            with self.assertRaises(PermissionError): plan_original()


if __name__=='__main__': unittest.main()
