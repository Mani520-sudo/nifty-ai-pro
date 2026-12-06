import json
import os
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import retrospective_release_preflight as p


class GateTests(unittest.TestCase):
    def test_disabled_before_io(self):
        with patch.object(p,'_verify',side_effect=AssertionError('opened')):
            with self.assertRaises(PermissionError): p.verify_installed()
            with self.assertRaises(PermissionError): p.launch_original()

    def test_fixed_dispatch_rejects_before_import(self):
        flags=SimpleNamespace(isolated=1,no_site=1,dont_write_bytecode=1)
        with patch.object(p.sys,'flags',flags), patch.object(p,'verify_installed',
                side_effect=PermissionError('no verified release')), patch.object(
                p.importlib,'import_module',side_effect=AssertionError('imported')):
            with self.assertRaises(PermissionError): p._fixed_candidate()
        with self.assertRaises(TypeError): p._fixed_candidate({})

    def test_manifest_generation_exact_and_deterministic(self):
        data={name:b'# generated placeholder' for name in p.FILES}
        a=p.manifest_for_code(data)
        self.assertEqual(a,p.manifest_for_code(dict(reversed(list(data.items())))))
        self.assertEqual(set(json.loads(a)['files']),p.FILES)
        self.assertIn('retrospective_mount_core.py',json.loads(a)['files'])
        data.pop('retrospective_mount_core.py')
        with self.assertRaises(ValueError): p.manifest_for_code(data)

    def test_wrong_uid(self):
        with patch.object(p,'RELEASE_MANIFEST_SHA256','a'*64), patch.object(p.os,'getuid',return_value=0), patch.object(p,'_verify',side_effect=AssertionError('opened')):
            with self.assertRaises(PermissionError): p.verify_installed()

    def test_scan_stops_on_first_unexpected(self):
        @contextmanager
        def scan(_):
            def entries():
                yield SimpleNamespace(name='unexpected')
                raise AssertionError('scanned past first unexpected entry')
            yield entries()
        with patch.object(p.os,'scandir',scan), self.assertRaisesRegex(ValueError,'entries mismatch'):
            p._check_entries(0,{'allowed'})

    def test_scan_duplicate_missing_and_exact(self):
        for names,valid in ((['a','b'],True),(['a'],False),(['a','a'],False),(['a','b','c'],False)):
            @contextmanager
            def scan(_):
                yield (SimpleNamespace(name=n) for n in names)
            with self.subTest(names=names), patch.object(p.os,'scandir',scan):
                if valid: p._check_entries(0,{'a','b'})
                else:
                    with self.assertRaisesRegex(ValueError,'entries mismatch'):
                        p._check_entries(0,{'a','b'})

    def test_untrusted_ancestry(self):
        with TemporaryDirectory() as t:
            with self.assertRaises(ValueError): p._verify(Path(t),'a'*64)


@unittest.skipUnless(os.geteuid()==0,'root-owned generated directory required')
class BundleTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(dir='/root'); self.addCleanup(t.cleanup)
        self.root=Path(t.name); self.data={n:b'# generated fixture\n' for n in p.FILES}
        for n,b in self.data.items(): (self.root/n).write_bytes(b)
        self.doc={'schema':'nifty-release-v1','files':{n:sha256(b).hexdigest() for n,b in self.data.items()}}
        self.pin=self.write_manifest(json.dumps(self.doc).encode('ascii'))

    def write_manifest(self,raw):
        (self.root/p.MANIFEST).write_bytes(raw)
        return sha256(raw).hexdigest()

    def test_exact_bytes(self):
        self.assertEqual(p._verify(self.root,self.pin),self.data)

    def test_wrong_pin_and_changed_code(self):
        with self.assertRaisesRegex(ValueError,'manifest mismatch'): p._verify(self.root,'0'*64)
        (self.root/next(iter(p.FILES))).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'digest mismatch'): p._verify(self.root,self.pin)

    def test_extra_entries_and_untrusted_mode(self):
        extra=self.root/'extra'; extra.write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'entries mismatch'): p._verify(self.root,self.pin)
        extra.unlink(); f=self.root/next(iter(p.FILES)); f.chmod(0o666)
        with self.assertRaisesRegex(ValueError,'untrusted release file'): p._verify(self.root,self.pin)

    def test_symlink_and_hardlink(self):
        f=self.root/next(iter(p.FILES)); f.unlink(); f.symlink_to('/etc/passwd')
        with self.assertRaises(OSError): p._verify(self.root,self.pin)
        f.unlink(); other=self.root/next(n for n in p.FILES if n!=f.name); os.link(other,f)
        with self.assertRaisesRegex(ValueError,'untrusted release file'): p._verify(self.root,self.pin)

    def test_duplicate_and_missing_manifest_keys(self):
        raw=json.dumps(self.doc).encode('ascii')
        pin=self.write_manifest(raw[:-1]+b',"schema":"nifty-release-v1"}')
        with self.assertRaisesRegex(ValueError,'duplicate'): p._verify(self.root,pin)
        self.doc['files'].pop(next(iter(p.FILES)))
        pin=self.write_manifest(json.dumps(self.doc).encode('ascii'))
        with self.assertRaisesRegex(ValueError,'schema mismatch'): p._verify(self.root,pin)


if __name__=='__main__': unittest.main()
