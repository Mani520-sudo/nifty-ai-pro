"""Generated-only regression tests for the shared mount/reader candidate."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import retrospective_mount_core as m
from retrospective_projection import PinnedFiles
from retrospective_release_preflight import launch_original, FILES


class MountCoreTests(unittest.TestCase):
    def test_original_gate_before_io(self):
        with patch.object(m,'_run_projection',side_effect=AssertionError('opened')):
            with self.assertRaises(PermissionError): launch_original()

    def test_two_source_roots_and_placeholder_inventory(self):
        old=os.umask(0o077)
        try:
            with TemporaryDirectory() as t, PinnedFiles() as p:
                root=Path(t); app=root/'app-source'; refs=root/'ref-source'
                app.mkdir(); refs.mkdir()
                (app/'a').write_bytes(b'a'); (refs/'b').write_bytes(b'b')
                (app/'excluded').write_bytes(b'x')
                af=os.open(app,os.O_RDONLY|os.O_DIRECTORY); rf=os.open(refs,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    p.pin(af,('a',),('app','a'),1); p.pin(rf,('b',),('references','b'),1)
                    manifest,binds=m._stage(app,refs,root/'projected',p.freeze())
                    self.assertEqual(set(manifest),{'app/a','references/b'})
                    self.assertEqual(binds,['--ro-bind',str(app/'a'),m.DEST+'/app/a',
                        '--ro-bind',str(refs/'b'),m.DEST+'/references/b'])
                    self.assertEqual((root/'projected/app/a').read_bytes(),b'')
                    self.assertFalse((root/'projected/app/excluded').exists())
                    with self.assertRaises(ValueError): m._verify_tree(root/'projected',manifest)
                finally: os.close(af); os.close(rf)
        finally: os.umask(old)

    def test_verified_inventory_matches_core(self):
        self.assertEqual(FILES,m.CODE)
        self.assertFalse(hasattr(m,'_fixed_candidate'))

    def test_exact_code_set(self):
        data={n:b'# fixture' for n in m.CODE}
        self.assertEqual(set(m._code_pins(data)),m.CODE)
        data['extra']=b'x'
        with self.assertRaises(ValueError): m._code_pins(data)

    def test_manifest_rejects_outside_and_duplicate(self):
        for raw in (b'{"../escape":[0,0,0,0,0,0,0,0]}',
                    b'{"app/a":[0,0,33152,0,1,0,0,0],"app/a":[0,0,33152,0,1,0,0,0]}'):
            with self.assertRaises(ValueError): m._manifest(raw)


if __name__=='__main__': unittest.main()
