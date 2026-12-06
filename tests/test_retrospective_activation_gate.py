"""Activation decision and attestation regressions: no original paths opened."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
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

    def test_dispatch_cannot_bypass_authorization(self):
        flags=SimpleNamespace(isolated=1,no_site=1,dont_write_bytecode=1)
        with patch.object(p.sys,'flags',flags),patch.object(p,'_authorize',
                side_effect=PermissionError('not authorized')),patch.object(p,'verify_installed',
                side_effect=AssertionError('verified before gate')):
            with self.assertRaises(PermissionError): p._fixed_candidate()


if __name__=='__main__': unittest.main()
