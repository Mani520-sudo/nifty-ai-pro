import copy
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from forward_budget import Blocked, BYTES, OPERATIONS
from forward_production_budget import validate_gate
from forward_production import production_plan, collect
from acquisition import source_scopes


class ProductionGateTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.gate = dict(policy='v1.2',legacy_lifetime_usage='UNKNOWN',
            plan_sha256='a'*64, approval_sha256='b'*64, scope_sha256='c'*64,
            legacy_evidence_sha256='d'*64, review_evidence_sha256='e'*64,
            deployment_evidence_sha256='f'*64, evaluator_uid=997,
            operations=OPERATIONS,bytes=BYTES,incremental_inr=0,
            reviewer='SYNTHETIC TEST ONLY',
            issued_utc=(self.now-timedelta(minutes=1)).isoformat(),
            expires_utc=(self.now+timedelta(minutes=1)).isoformat())
        for key in ('independent_policy_accepted','implementation_reviewed',
            'owner_final_accepted','legacy_dispatch_retired',
            'registration_history_resolved','provider_restrictions_resolved',
            'entitlement_and_zero_cost_verified','retention_and_use_reviewed',
            'witness_custody_verified','legacy_records_preserved'):
            self.gate[key]=True

    def check(self,g=None):
        return validate_gate(self.gate if g is None else g,'a'*64,'b'*64,'c'*64,997,self.now)

    def test_valid_fixture_gate(self):
        self.assertEqual(len(self.check()),64)

    def test_missing_or_false_review_blocks(self):
        for key,value in self.gate.items():
            if value is True:
                g=copy.deepcopy(self.gate)
                g[key]=False
                with self.subTest(key=key),self.assertRaises(Blocked): self.check(g)
                del g[key]
                with self.subTest(missing=key),self.assertRaises(Blocked): self.check(g)

    def test_wrong_identity_budget_or_digest(self):
        for key,value in (('evaluator_uid',1000),('operations',25),('bytes',BYTES+1),
                ('incremental_inr',1),('incremental_inr',False),('plan_sha256','0'*64),
                ('approval_sha256','0'*64),('scope_sha256','0'*64),('legacy_lifetime_usage','0')):
            g=dict(self.gate,**{key:value})
            with self.subTest(key=key,value=value),self.assertRaises(Blocked): self.check(g)

    def test_expired_or_long_approval(self):
        for expiry in (self.now-timedelta(seconds=1),self.now+timedelta(days=31)):
            with self.assertRaises(Blocked): self.check(dict(self.gate,expires_utc=expiry.isoformat()))

    def test_fixed_plan(self):
        plan,jobs=production_plan()
        self.assertEqual(len(jobs),8)
        self.assertEqual(plan['limits'],{'operations':24,'bytes':8388608})
        self.assertEqual(set(source_scopes(jobs)),{'upstox'})
        self.assertTrue(all(job.dataset=='india_vix' and str(job.day)[:4]=='2024' for job in jobs))
        self.assertIn('forward_production_budget.py',plan['engine'])

    def test_wrong_user_stops_before_token_or_fetch(self):
        with patch('forward_production.evaluator_uid',side_effect=Blocked('wrong uid')), \
             patch('forward_production.hidden_token') as token, \
             patch('forward_production.fetch') as fetch:
            with self.assertRaises(Blocked): collect()
            token.assert_not_called()
            fetch.assert_not_called()

    def test_missing_gate_stops_before_token_or_fetch(self):
        with patch('forward_production.evaluator_uid',return_value=997), \
             patch('forward_production.verify_code'), \
             patch('forward_production.require_private'), \
             patch('forward_production.read_root_json',side_effect=FileNotFoundError), \
             patch('forward_production.hidden_token') as token, \
             patch('forward_production.fetch') as fetch:
            with self.assertRaises(FileNotFoundError): collect()
            token.assert_not_called()
            fetch.assert_not_called()


if __name__=='__main__': unittest.main()
