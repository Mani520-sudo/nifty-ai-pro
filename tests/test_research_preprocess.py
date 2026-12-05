"""Synthetic training-only preprocessing tests."""
import unittest
from dataclasses import replace
from fractions import Fraction

import numpy as np
import pandas as pd

from research_preprocess import Recipe,Window,prepare_fold,_fit,_transform
from research_dataset import table_digest
from research_multiframe_integration import MultiframeSpec
from research_integration import ContextSpec
from test_research_evaluation import config,day
from test_research_integration import fixture
from test_research_shape_integration import PARAMS
from test_research_trend_integration import PERIODS
from test_research_volatility_integration import V
from test_research_regime_integration import R


def recipe(minutes=1,cs=None):
    return Recipe('synthetic:snapshot','represented_numeric',minutes,2,minutes,
        'synthetic:feed','synthetic:index','index_points','fold-A',cs,
        PARAMS,PERIODS,V,R,MultiframeSpec(1))


def window(when,minutes=1,n=6,context=None):
    b,d,s,l = fixture(minutes,n=n,day=day(when))
    return Window(s,l,b,d,context)


def run(train,test,r=None,inner=None):
    return prepare_fold(train,test,recipe=recipe() if r is None else r,
        evaluation_spec=config(),outer_index=0,inner_index=inner,
        evaluation_asof=pd.Timestamp('2024-01-23 09:15',tz='Asia/Kolkata'))


class PreprocessTests(unittest.TestCase):
    def test_numeric_and_category_oracle(self):
        schema = (('v','float64'),('b','boolean'),('s','string[python]'),('z','float64'))
        x = pd.DataFrame(dict(v=[2.,4.,np.nan,-8.],b=pd.array([True,False,pd.NA,True],dtype='boolean'),
            s=pd.array(['b','a',pd.NA,'b'],dtype='string[python]'),z=[np.nan]*4))
        f = _fit(x,schema)
        self.assertEqual((f[0].median,f[0].scale,f[0].observed),(2.,8.,3))
        self.assertEqual(f[2].vocabulary,('a','b'))
        self.assertEqual((f[3].median,f[3].scale),(0.,1.))
        e = pd.DataFrame(dict(v=[np.nan,16.,0.],b=pd.array([pd.NA,True,False],dtype='boolean'),
            s=pd.array(['new',pd.NA,'a'],dtype='string[python]'),z=[3.,np.nan,0.]))
        a = _transform(e,f)
        expected = [[.25,1,0,1,0,0,1,0,3,0],
                    [2.,0,1,0,0,0,0,1,0,1],
                    [0.,0,0,0,1,0,0,0,0,0]]
        np.testing.assert_array_equal(a.to_numpy(),expected)

    def test_extreme_even_median(self):
        top = np.finfo('float64').max
        for values in ([top,top],[-top,top],[-top,-top],
                       [np.nextafter(0.,1.),np.nextafter(0.,1.)]):
            x = pd.DataFrame({'v':values})
            fit = _fit(x,(('v','float64'),))
            expected = float(sum(Fraction.from_float(float(v)) for v in values)/2)
            self.assertEqual(fit[0].median,expected)
            a = _transform(pd.DataFrame({'v':[top,-top,np.nan]}),fit)
            self.assertTrue(np.isfinite(a.to_numpy()).all())

    def test_train_only_and_order(self):
        for minutes in (1,5):
            a,b = window('01-18',minutes),window('01-19',minutes)
            e = window('01-23',minutes)
            f = run((b,a),(e,),recipe(minutes))
            changed = e.bars.copy()
            changed[['open','high','low','close']] *= 10
            g = run((a,b),(replace(e,bars=changed),),recipe(minutes))
            self.assertEqual(f.fit,g.fit)
            pd.testing.assert_frame_equal(f.train_X,g.train_X)
            pd.testing.assert_series_equal(f.train_y,g.train_y)
            self.assertNotEqual(dict(f.hashes)['evaluation_X'],dict(g.hashes)['evaluation_X'])
            self.assertEqual(f.train_X.index.names,f.evaluation_X.index.names)
            self.assertEqual(f.train_X.columns.tolist(),f.evaluation_X.columns.tolist())
            self.assertEqual(len(f.training_ledger),12)
            self.assertEqual(len(f.train_X),10)
            self.assertEqual(len(f.evaluation_X),6)
            self.assertEqual(sum(v.supplied for v in f.coverage if v.role=='train'),12)
            self.assertTrue(any(not v.present for v in f.coverage))
            self.assertEqual(f.train_y.tolist(),[1]*10)
            self.assertFalse(set(f.train_X.index)&set(f.evaluation_X.index))
            self.assertEqual(dict(f.hashes)['train_X'],table_digest(f.train_X))

    def test_purge_does_not_fit_excluded_rows(self):
        a = window('01-19')
        boundary = pd.Timestamp('2024-01-23 09:15',tz='Asia/Kolkata')
        changed = a.bars.copy()
        changed.loc[2,'available_at'] = boundary
        f = run((replace(a,bars=changed),),())
        self.assertEqual(f.training_ledger.training_state.iat[1],'purged_at_test_boundary')
        self.assertEqual(f.training_ledger.training_state.iat[2],'label_unavailable')
        self.assertEqual(len(f.train_X),3)
        self.assertEqual(len(f.evaluation_X),0)
        self.assertEqual(f.evaluation_X.columns.tolist(),f.train_X.columns.tolist())
        self.assertEqual(len(f.train_y),3)

    def test_scope_duplicate_and_no_training(self):
        a,e = window('01-19'),window('01-23')
        for train,test,r in (((a,a),(e,),recipe()),((a,),(e,e),recipe()),
            ((e,),(),recipe()),((a,),(a,),recipe()),((a,),(e,),recipe(5)),
            ((a,),(),replace(recipe(),source='synthetic:other')),
            ((),(e,),recipe()),((replace(a,decisions=a.decisions.iloc[:0]),),(),recipe())):
            with self.assertRaises(ValueError):
                run(train,test,r)
        for train,test in (((window('01-04'),),(window('01-08'),)),
                           ((window('01-04'),),(window('01-09'),))):
            f = run(train,test,inner=0)
            self.assertEqual(len(f.train_y),5)

    def test_context_and_empty_evaluation(self):
        a,e = window('01-19'),window('01-23')
        def ctx(w,value):
            t = w.bars.timestamp.iloc[:1]
            return pd.DataFrame(dict(observation_time=t,available_at=t,
                version_id=['c0'],value=[value]))
        cs = ContextSpec('synthetic:ctx','synthetic:feed','u',120)
        a = replace(a,context=ctx(a,2.))
        e = replace(e,context=ctx(e,200.))
        f = run((a,),(e,),recipe(cs=cs))
        g = run((a,),(replace(e,context=ctx(e,-200.)),),recipe(cs=cs))
        self.assertEqual(f.fit,g.fit)
        self.assertEqual(len(f.fit),71)
        pd.testing.assert_frame_equal(f.train_X,g.train_X)
        self.assertNotEqual(dict(f.hashes)['evaluation_X'],dict(g.hashes)['evaluation_X'])
