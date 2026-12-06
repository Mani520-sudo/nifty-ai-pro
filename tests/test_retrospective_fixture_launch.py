"""Generated-only custody regressions for the fixture launcher."""
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import retrospective_fixture_launch as launch


class FixturePermissionsTests(unittest.TestCase):
    def test_builder_under_group_writable_umask(self):
        with TemporaryDirectory() as t:
            root=Path(t)
            original=os.umask(0o002)
            try:
                launch._generated(root)
                launch._private_generated(root/'generated')
                for p in (root/'generated/app',root/'generated/app/data',
                          root/'generated/app/data/warehouse-v1',root/'generated/references'):
                    self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o700)
                observed=os.umask(0o002)
                self.assertEqual(observed,0o002)
            finally:
                os.umask(original)

    def test_umask_restored_after_failure(self):
        original=os.umask(0o002)
        try:
            with patch.object(launch,'_build_generated',side_effect=ValueError):
                with self.assertRaises(ValueError): launch._generated(Path('/unused'))
            self.assertEqual(os.umask(0o002),0o002)
        finally:
            os.umask(original)

    def test_reject_insecure_generated_directory(self):
        with TemporaryDirectory() as t:
            root=Path(t); child=root/'group-writable'
            child.mkdir(); child.chmod(0o775)
            with self.assertRaisesRegex(ValueError,'custody mismatch'):
                launch._private_generated(root)


if __name__=='__main__': unittest.main()
