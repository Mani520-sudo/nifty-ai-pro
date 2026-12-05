"""Deterministic synthetic trial orchestration and score checks."""
import unittest
from dataclasses import replace
from math import log

import pandas as pd
import numpy as np

from research_experiment import (Budget,Trial,run_experiment,_losses)
from research_models import ModelSpec
from test_research_preprocess import recipe,window
from test_research_models import mixed,MODELS
from test_research_evaluation import config


BUDGET = Budget(4,12,500,16)


def trial(minutes=1,inner=None):
    train = '01-19' if inner is None else '01-04'
    test = '01-23' if inner is None else '01-08'
    return Trial(0,inner,(mixed(window(train,minutes,n=12)),),
        (window(test,minutes),),pd.Timestamp('2024-01-23 09:15',tz='Asia/Kolkata'),
        pd.Timestamp('2024-01-23 15:30',tz='Asia/Kolkata'))


def run(trials,minutes=1,models=MODELS,budget=BUDGET):
    return run_experiment(trials,recipe=recipe(minutes),evaluation_spec=config(),
                          models=models,budget=budget)


class ExperimentTests(unittest.TestCase):
    def test_score_oracle(self):
        b,l = _losses(np.array([0,1]),np.array([.25,.75]))
        self.assertEqual(b,.0625)
        self.assertAlmostEqual(l,-log(.75))
        self.assertEqual(_losses([],[]),(None,None))
        b,l = _losses([1,0],[0.,1.])
        self.assertEqual(b,1.)
        self.assertTrue(np.isfinite(l))

    def test_combined_fold_and_coverage(self):
        for minutes in (1,5):
            t = trial(minutes)
            x = run((t,),minutes)
            self.assertFalse(x.real_training_authorized)
            self.assertEqual(len(x.planned_folds),12)
            self.assertEqual(x.requested_folds,((0,None),))
            self.assertEqual(x.reserved_attempts,3)
            r = x.results[0]
            self.assertEqual(r.status,'completed',r.error)
            self.assertEqual(len(r.outcomes),6)
            f = r.scores[0]
            self.assertEqual(f.ready_labels,5)
            self.assertEqual(f.supplied,6)
            self.assertEqual(f.scored,5)
            self.assertEqual(f.scheduled,2*375//minutes)
            p = r.predictions.predictions[0].probabilities.p_up.iat[0]
            self.assertAlmostEqual(f.brier,(1-p)**2)
            self.assertAlmostEqual(f.log_loss,-log(p))
            self.assertEqual(f.brier,f.paired_frequency_brier)
            self.assertGreater(len(x.blockers),0)

    def test_scoring_asof_no_prediction_feedback(self):
        t = trial()
        f = run((t,))
        # Only the outcome evaluation vintage changes.
        early = replace(t,score_asof=t.evaluation[0].decisions.cutoff.iat[-1])
        g = run((early,))
        self.assertEqual(g.results[0].status,'completed',g.results[0].error)
        self.assertEqual([v.digest for v in f.results[0].predictions.predictions],
                         [v.digest for v in g.results[0].predictions.predictions])
        # Earlier than all decision cutoffs is not a valid P2 vintage.
        bad = run((replace(t,score_asof=t.train_asof),))
        self.assertEqual(bad.results[0].status,'failed')
        self.assertEqual(bad.reserved_attempts,3)

    def test_budgets_order_and_scope(self):
        t,u = trial(),trial(inner=0)
        a = run((t,u),models=(MODELS[0],))
        self.assertEqual(a.requested_folds,((0,0),(0,None)))
        self.assertTrue(all(r.status=='completed' for r in a.results))
        for trials,b in (((t,t),BUDGET),((t,),replace(BUDGET,max_model_attempts=2)),
                         ((t,),replace(BUDGET,max_input_rows=1)),
                         ((t,),replace(BUDGET,max_windows=1)),
                         ((replace(t,outer_index=True),),BUDGET),
                         ((replace(t,training=t.evaluation),),BUDGET)):
            with self.assertRaises(ValueError):
                run(trials,budget=b)
        with self.assertRaises(ValueError):
            run((t,),budget=replace(BUDGET,max_trials=True))

    def test_missing_and_failed_models(self):
        t = trial()
        one = replace(t,training=(window('01-19'),))
        r = run((one,)).results[0]
        self.assertEqual(r.status,'completed',r.error)
        self.assertEqual(r.scores[1].status,'insufficient_classes')
        self.assertEqual(r.scores[1].scored,0)
        self.assertIsNone(r.scores[1].log_loss)
        empty = run((replace(one,evaluation=()),)).results[0]
        self.assertEqual(empty.status,'completed',empty.error)
        self.assertEqual(empty.scores[0].supplied,0)
        self.assertEqual(empty.scores[0].scheduled,750)
        self.assertIsNone(empty.scores[0].brier)
