"""Activation decision and attestation regressions: no original paths opened."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import retrospective_release_preflight as p


def enc(d): return json.dumps(d,sort_keys=True).encode('ascii')


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,7,0,0,tzinfo=timezone.utc)
        self.review=b'generated review fixture only'
        self.review_pin=sha256(self.review).hexdigest()
        self.release='a'*64
        self.approval=dict(schema='nifty-private-inspection-approval-v1',
            decision='ACCEPT_FOR_PRIVATE_INSPECTION',release_manifest_sha256=self.release,
            review_sha256=self.review_pin,plan_sha256=p.PLAN_SHA256,
            governance_blob=p.GOVERNANCE_BLOB,runtime_binaries=p.RUNTIME,
            runtime_dependency_policy=p.RUNTIME_POLICY)
        self.raw=enc(self.approval); self.pin=sha256(self.raw).hexdigest()
        self.owner=dict(schema='nifty-private-inspection-owner-v1',approval_sha256=self.pin,
            release_manifest_sha256=self.release,review_sha256=self.review_pin,
            plan_sha256=p.PLAN_SHA256,governance_blob=p.GOVERNANCE_BLOB,
            attested_utc=self.now.isoformat(),**{key:True for key in p.RIGHTS})

    def pins(self):
        return patch.multiple(p,RELEASE_MANIFEST_SHA256=self.release,ACTIVATION_SHA256=self.pin)

    def test_disabled_before_any_control_io(self):
        with patch.multiple(p,RELEASE_MANIFEST_SHA256=None,ACTIVATION_SHA256=None), patch.object(
                p,'_open_directory',side_effect=AssertionError('opened')):
            with self.assertRaises(PermissionError): p._authorize()

    def test_approval_exact_release_and_review(self):
        with self.pins():
            self.assertEqual(p._approval(self.raw,self.review),self.review_pin)
            for raw,review in ((self.raw+b' ',self.review),(self.raw,b'other')):
                with self.assertRaises(PermissionError): p._approval(raw,review)
        for key,value in (('decision','CHANGES_REQUIRED'),('plan_sha256','b'*64),
                          ('runtime_dependency_policy','unchecked')):
            bad=enc(dict(self.approval,**{key:value}))
            with patch.multiple(p,RELEASE_MANIFEST_SHA256=self.release,
                                ACTIVATION_SHA256=sha256(bad).hexdigest()):
                with self.assertRaises(PermissionError): p._approval(bad,self.review)

    def test_fresh_owner_attestation(self):
        with self.pins():
            p._attestation(enc(self.owner),self.review_pin,self.now)
            for age in (timedelta(days=1,seconds=1),timedelta(seconds=-1)):
                bad=dict(self.owner,attested_utc=(self.now-age).isoformat())
                with self.assertRaises(PermissionError):
                    p._attestation(enc(bad),self.review_pin,self.now)

    def test_owner_denial_missing_binding_and_non_boolean(self):
        with self.pins():
            for key in p.RIGHTS:
                for value in (False,1,'true'):
                    with self.assertRaises(PermissionError):
                        p._attestation(enc(dict(self.owner,**{key:value})),self.review_pin,self.now)
            for key in ('approval_sha256','release_manifest_sha256','review_sha256','plan_sha256','governance_blob'):
                with self.assertRaises(PermissionError):
                    p._attestation(enc(dict(self.owner,**{key:'wrong'})),self.review_pin,self.now)
            bad=dict(self.owner); bad.pop('authorize_local_inspection')
            with self.assertRaises(PermissionError):
                p._attestation(enc(bad),self.review_pin,self.now)

    def test_duplicate_keys_rejected(self):
        with self.pins():
            raw=enc(self.owner)[:-1]+b',"own_account":true}'
            with self.assertRaises(ValueError): p._attestation(raw,self.review_pin,self.now)

    def test_owner_file_requires_root_and_exact_readonly_group(self):
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/'owner.json'
            file.write_bytes(enc(self.owner))
            fd=os.open(tmp,os.O_RDONLY|os.O_DIRECTORY)
            try:
                for uid,gid,mode in ((997,986,0o440),(0,986,0o660),(0,1,0o440),(0,986,0o444)):
                    st=SimpleNamespace(st_mode=stat.S_IFREG|mode,st_uid=uid,
                        st_gid=gid,st_nlink=1,st_size=1)
                    with self.subTest(uid=uid,gid=gid,mode=mode), patch.object(
                            p.os,'fstat',return_value=st),patch.object(p.os,'read',
                            side_effect=AssertionError('read before custody check')):
                        with self.assertRaises(ValueError):
                            p._read(fd,'owner.json',owner=0,group=986,mode=0o440)
            finally: os.close(fd)

    def test_owner_directory_requires_root_custody(self):
        for uid,gid,mode in ((997,986,0o750),(0,986,0o770),(0,1,0o750),(0,986,0o755)):
            st=SimpleNamespace(st_mode=stat.S_IFDIR|mode,st_uid=uid,st_gid=gid)
            with self.subTest(uid=uid,gid=gid,mode=mode),patch.object(
                    p,'_open_directory',return_value=123) as opened,patch.object(
                    p.os,'fstat',return_value=st),patch.object(p.os,'close'),patch.object(
                    p,'_read',side_effect=AssertionError('read before directory check')):
                with self.assertRaises(PermissionError): p._owner_statement(self.review_pin)
                opened.assert_called_once_with(p.ATTESTATION_ROOT,owner=0)

    def test_owner_statement_reads_only_root_controlled_copy(self):
        st=SimpleNamespace(st_mode=stat.S_IFDIR|0o750,st_uid=0,st_gid=986)
        raw=enc(self.owner)
        with patch.object(p,'_open_directory',return_value=123),patch.object(
                p.os,'fstat',return_value=st),patch.object(p.os,'close'),patch.object(
                p,'_check_entries'),patch.object(p,'_read',return_value=raw) as read,patch.object(
                p,'_attestation') as attest:
            p._owner_statement(self.review_pin)
            self.assertEqual(read.call_count,2)
            for call in read.call_args_list:
                self.assertEqual(call.args,(123,'owner.json'))
                self.assertEqual(call.kwargs,dict(owner=0,group=986,mode=0o440))
            self.assertEqual(attest.call_args.args[:2],(raw,self.review_pin))

    def test_dispatch_cannot_bypass_authorization(self):
        flags=SimpleNamespace(isolated=1,no_site=1,dont_write_bytecode=1)
        with patch.object(p.sys,'flags',flags),patch.object(p,'_authorize',
                side_effect=PermissionError('not authorized')),patch.object(p,'verify_installed',
                side_effect=AssertionError('verified before gate')):
            with self.assertRaises(PermissionError): p._fixed_candidate()


if __name__=='__main__': unittest.main()
