"""Exercise accounting with generated trial-shaped objects, not model fitting."""
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import patch

import research_run_ledger as ledger
from research_ledger_hooks import RunAccounting, AccountingError
from test_research_run_ledger import manifest


class HookTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'run.db'; self.m=manifest()

    def start(self):
        return RunAccounting(self.path,self.m,((0,0),(0,None)),('frequency','logistic'))

    def trial(self, status='completed', model_status='ok'):
        model=NS(model_id='frequency')
        score=NS(model_id='frequency',status=model_status,scheduled=10,supplied=8,ready_labels=6,
                 predictions=7,scored=5,brier=.2,log_loss=.6,paired_frequency_brier=.25,paired_frequency_log_loss=.7)
        pred=NS(model=model,status=model_status,digest='e'*64)
        return NS(outer_index=0,inner_index=0,attempts=(NS(model_id='frequency',attempted=True),),
                  status=status,failure_stage='outcomes',outcomes_complete=status=='completed',
                  scores=(score,),predictions=NS(predictions=(pred,)),outcome_hash='f'*64)

    def test_plan_mismatch_no_creation(self):
        with self.assertRaises(ValueError): RunAccounting(self.path,self.m,((0,0),),('frequency','logistic'))
        self.assertFalse(self.path.exists())

    def test_reserve_before_success(self):
        h=self.start(); h.before_dispatch(0,0,'frequency')
        self.assertEqual(ledger.inspect(self.path,self.m)['counts']['reserved'],1)
        h.after_trial(self.trial()); self.assertEqual(h.summary()['counts']['completed'],1)

    def test_failed_trial(self):
        h=self.start(); h.before_dispatch(0,0,'frequency'); h.after_trial(self.trial('failed'))
        self.assertEqual(h.summary()['counts']['failed'],1)

    def test_model_failure(self):
        h=self.start(); h.before_dispatch(0,0,'frequency'); h.after_trial(self.trial(model_status='insufficient_classes'))
        self.assertEqual(h.summary()['counts']['failed'],1)

    def test_missing_reservation(self):
        h=self.start()
        with self.assertRaises(AccountingError): h.after_trial(self.trial())
        self.assertEqual(h.summary()['spent'],0)

    def test_persistence_failure_aborts(self):
        h=self.start()
        with patch('research_run_ledger.reserve',side_effect=OSError):
            with self.assertRaises(AccountingError): h.before_dispatch(0,0,'frequency')
        h.before_dispatch(0,0,'frequency')
        with patch('research_run_ledger.finish',side_effect=OSError):
            with self.assertRaises(AccountingError): h.after_trial(self.trial())
        with self.assertRaises(AccountingError): h.summary()
        self.assertEqual(ledger.inspect(self.path,self.m)['counts']['reserved'],1)

    def test_manifest_owned_copy(self):
        h=self.start(); self.m['folds'].clear(); h.before_dispatch(0,0,'frequency'); h.after_trial(self.trial())
        self.assertEqual(h.summary()['counts']['completed'],1)


if __name__=='__main__': unittest.main()
