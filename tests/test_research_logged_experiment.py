"""End-to-end synthetic runner regression candidates. No market inputs."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import research_experiment as engine
import research_run_ledger as ledger
from research_ledger_hooks import AccountingError
from test_research_experiment import trial, BUDGET
from test_research_models import MODELS
from test_research_preprocess import recipe, window
from test_research_evaluation import config


class LoggedExperimentTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'run.db'
        self.manifest=dict(version=ledger.VERSION,scope='synthetic-only',
            recipe_sha256='a'*64,input_sha256='b'*64,runtime_sha256='c'*64,
            code_sha256='d'*64,folds=[[0,None]],
            models=[m.model_id for m in MODELS],max_attempts=3)

    def run_trial(self,t,minutes=1):
        return engine.run_logged_experiment((t,),recipe=recipe(minutes),
            evaluation_spec=config(),models=MODELS,budget=BUDGET,
            ledger_path=self.path,manifest=self.manifest)

    def test_success_and_equivalence(self):
        t=trial()
        reference=engine.run_experiment((t,),recipe=recipe(),evaluation_spec=config(),
            models=MODELS,budget=BUDGET)
        run,summary=self.run_trial(t)
        self.assertEqual(run.results[0].status,'completed',run.results[0].error)
        self.assertEqual(run.results[0].scores,reference.results[0].scores)
        self.assertEqual(run.results[0].outcome_hash,reference.results[0].outcome_hash)
        self.assertEqual(summary['counts'],dict(planned=0,reserved=0,completed=3,failed=0))
        self.assertFalse(run.real_training_authorized)
        self.assertEqual(summary,ledger.inspect(self.path,self.manifest))
        with self.assertRaises(FileExistsError): self.run_trial(t)

    def test_one_class(self):
        run,summary=self.run_trial(replace(trial(),training=(window('01-19'),)))
        self.assertEqual(run.results[0].status,'completed')
        self.assertEqual(summary['counts'],dict(planned=0,reserved=0,completed=1,failed=2))

    def test_dispatch_failure(self):
        original=engine._predict
        def fail_second(prepared,model):
            if model.model_id=='logistic': raise ValueError('fixture dispatch failure')
            return original(prepared,model)
        with patch.object(engine,'_predict',side_effect=fail_second):
            run,summary=self.run_trial(trial())
        self.assertEqual(run.results[0].failure_stage,'prediction')
        self.assertEqual(summary['counts'],dict(planned=1,reserved=0,completed=0,failed=2))

    def test_preprocessing_failure(self):
        t=trial(); w=t.training[0]
        run,summary=self.run_trial(replace(t,training=(replace(w,decisions=w.decisions.iloc[:0]),)))
        self.assertEqual(run.results[0].failure_stage,'preprocessing')
        self.assertEqual(summary['spent'],0)

    def test_reservation_failure_never_fits(self):
        with patch('research_run_ledger.reserve',side_effect=OSError), patch.object(engine,'_predict') as predict:
            with self.assertRaises(AccountingError): self.run_trial(trial())
            predict.assert_not_called()
        self.assertEqual(ledger.inspect(self.path,self.manifest)['spent'],0)

    def test_outcomes_failure(self):
        t=trial()
        run,summary=self.run_trial(replace(t,score_asof=t.train_asof))
        self.assertEqual(run.results[0].failure_stage,'outcomes')
        self.assertEqual(summary['counts'],dict(planned=0,reserved=0,completed=0,failed=3))

    def test_scorer_bound(self):
        self.assertEqual(engine.EPSILON,ledger.LOSS_EPSILON)
        for n in (1,2,3,750,20000):
            for y,p in ((1,0.),(0,1.)):
                _,loss=engine._losses([y]*n,[p]*n)
                self.assertLessEqual(loss,ledger.MAX_LOG_LOSS)


if __name__=='__main__': unittest.main()
