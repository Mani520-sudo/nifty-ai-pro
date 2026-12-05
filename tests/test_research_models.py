"""Tests for the bounded synthetic baseline prediction API."""
import unittest
from dataclasses import replace

import numpy as np
import pandas as pd

from research_models import ModelSpec,predict_fold
from research_dataset import table_digest
from test_research_preprocess import recipe,window
from test_research_evaluation import config

MODELS = (ModelSpec('frequency',7),ModelSpec('logistic',7),
          ModelSpec('hist_gradient',7))


def mixed(w):
    b = w.bars.copy()
    # Reverse coherent OHLC of alternating adjacent bars to produce both signs.
    values = b[['open','high','low','close']].to_numpy(copy=True)
    for i in range(0,len(values)-1,2):
        values[[i,i+1]] = values[[i+1,i]]
    b[['open','high','low','close']] = values
    return replace(w,bars=b)


def run(a,e,models=MODELS,minutes=1):
    return predict_fold(a,e,recipe=recipe(minutes),evaluation_spec=config(),
        outer_index=0,inner_index=None,
        evaluation_asof=pd.Timestamp('2024-01-23 09:15',tz='Asia/Kolkata'),
        models=models)


class ModelTests(unittest.TestCase):
    def test_single_class_explicit_failure(self):
        f = run((window('01-19'),),(window('01-23'),))
        self.assertEqual([p.status for p in f.predictions],
                         ['ok','insufficient_classes','insufficient_classes'])
        p = f.predictions[0]
        self.assertTrue((p.probabilities.p_up==6/7).all())
        for z in f.predictions[1:]:
            self.assertTrue(z.probabilities.p_up.isna().all())
            self.assertEqual(len(z.probabilities),6)

    def test_two_classes_and_determinism(self):
        for minutes in (1,5):
            a = mixed(window('01-19',minutes,n=24))
            e = window('01-23',minutes,n=6)
            f,g = run((a,),(e,),minutes=minutes),run((a,),(e,),minutes=minutes)
            self.assertEqual(set(f.prepared.train_y),{0,1})
            for p,q in zip(f.predictions,g.predictions):
                self.assertEqual(p.status,'ok')
                self.assertEqual(p.digest,q.digest)
                self.assertEqual(p.digest,table_digest(p.probabilities))
                self.assertTrue(p.probabilities.index.equals(f.prepared.evaluation_X.index))
                self.assertTrue(p.probabilities.p_up.between(0,1).all())
                self.assertEqual(list(p.probabilities),['p_up'])

    def test_empty_eval_and_scope(self):
        a = mixed(window('01-19'))
        f = run((a,),())
        self.assertTrue(all(p.probabilities.empty for p in f.predictions))
        for models in ((),(ModelSpec('logistic',0),),
                       (ModelSpec('frequency',True),),
                       (MODELS[0],MODELS[0]),
                       (MODELS[0],ModelSpec('unsupported',0))):
            with self.assertRaises(ValueError):
                run((a,),(),models=models)
        with self.assertRaises(ValueError):
            run((window('01-23'),),())
