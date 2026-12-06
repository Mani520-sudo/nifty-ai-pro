"""Generated-only selective mount preparation tests, no actual bwrap."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrospective_projection import PinnedFiles
from retrospective_selective_launch import _stage_projection,_load_manifest,_verify_projection
from retrospective_sandbox_probe import _child_mount_guard


class SelectiveMountTests(unittest.TestCase):
    def test_single_file_projection_no_copy(self):
        with TemporaryDirectory() as t, PinnedFiles() as p:
            root=Path(t); src=root/'generated'; src.mkdir(mode=0o700)
            (src/'app').mkdir(mode=0o700)
            (src/'app/a').write_bytes(b'generated')
            (src/'app/excluded').write_bytes(b'not selected')
            fd=os.open(src,os.O_RDONLY|os.O_DIRECTORY)
            try:
                p.pin(fd,('app','a'),('app','a'),20)
                view=p.freeze()
                with patch('retrospective_selective_launch.COUNT',1):
                    manifest,args=_stage_projection(src,root/'scaffold',view)
                    self.assertEqual(set(manifest),{'app/a'})
                    self.assertEqual(args,['--ro-bind',str(src/'app/a'),'/fixture/projected/app/a'])
                    self.assertEqual((root/'scaffold/app/a').read_bytes(),b'')
                    self.assertFalse((root/'scaffold/app/excluded').exists())
                    self.assertEqual(_load_manifest(json.dumps(manifest).encode()),manifest)
                    # Placeholders cannot pass the inode check even if readonly were simulated.
                    with self.assertRaisesRegex(ValueError,'identity'):
                        _verify_projection(root/'scaffold',manifest)
            finally: os.close(fd)

    def test_source_replacement_before_mount(self):
        with TemporaryDirectory() as t,PinnedFiles() as p:
            src=Path(t); (src/'app').mkdir(mode=0o700)
            f=src/'app/a'; f.write_bytes(b'x')
            fd=os.open(src,os.O_RDONLY|os.O_DIRECTORY)
            try:
                p.pin(fd,('app','a'),('app','a'),1)
                selected=p.freeze()
                f.rename(f.with_name('old')); f.write_bytes(b'x')
                with self.assertRaises(ValueError):
                    _stage_projection(src,src/'scaffold',selected)
            finally: os.close(fd)

    def test_manifest_rejects_invalid_paths_types_and_duplicates(self):
        with patch('retrospective_selective_launch.COUNT',1):
            for raw in (b'{"../escape":[0,0,0,0,0,0,0,0]}',
                        b'{"app/a":[true,0,0,0,0,0,0,0]}',
                        b'{"app/a":[0,0,0,0,0,0,0,0],"app/a":[0,0,0,0,0,0,0,0]}'):
                with self.assertRaises(ValueError): _load_manifest(raw)

    def test_mount_allowlist_exact(self):
        expected={'/','/fixture','/fixture/projected/app/a'}
        def rows(values):
            return b''.join(f'{i} 0 0:1 / {p} {mode} - tmpfs none {mode}\n'.encode()
                            for i,(p,mode) in enumerate(values,1))
        good=[(p,'ro') for p in sorted(expected)]
        self.assertTrue(_child_mount_guard(rows(good),expected))
        for bad in (good+[('/fixture/projected/app/excluded','ro')],good[:-1],good+[good[-1]],
                    good[:-1]+[(good[-1][0],'rw')]):
            self.assertFalse(_child_mount_guard(rows(bad),expected))


if __name__=='__main__': unittest.main()
