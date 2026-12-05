"""Synthetic shape integration; no model or data acquisition."""
import unittest
from dataclasses import replace
import numpy as np
import pandas as pd

from candle_patterns import shapes
from research_shape_integration import (ShapeSpec, SHAPE_COLUMNS,
                                         SHAPE_SCHEMA_VERSION, build_shape_candidate)
from research_integration import ContextSpec
from test_research_integration import fixture, build

PARAMS = ShapeSpec(.1,.3,.55,.15,.85)


def run(b,d,s,l,p=PARAMS,cs=None,ctx=None):
    return build_shape_candidate(b,d,spec=s,lineage=l,context_spec=cs,
                                 context=ctx,shape_spec=p)


class ShapeIntegrationTests(unittest.TestCase):
    def test_base_parity_and_shapes(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            f = run(b,d,s,l)
            base = build(b,d,s,l)
            pd.testing.assert_frame_equal(f.candidate.X[list(base.X)],base.X)
            pd.testing.assert_frame_equal(f.candidate.decisions,base.decisions)
            self.assertEqual(f.candidate.X.columns.tolist(),list(base.X)+list(SHAPE_COLUMNS))
            expected = shapes(b,**vars(PARAMS))
            for name,col in zip(expected.columns,SHAPE_COLUMNS):
                self.assertEqual(f.candidate.X[col].tolist(),expected[name].tolist())
                self.assertEqual(str(f.candidate.X[col].dtype),'boolean')
            self.assertEqual(f.shape_spec,PARAMS)
            self.assertEqual(f.candidate.schema_version,SHAPE_SCHEMA_VERSION)

    def test_flat_unavailable_and_exact_cutoff(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=5)
            for col in ('open','high','low','close'):
                b.loc[0,col] = 100
            b.loc[1,'available_at'] = d.cutoff.iat[1]
            b.loc[2,'available_at'] = d.cutoff.iat[2]+pd.Timedelta(1,unit='ns')
            f = run(b.drop(index=3),d,s,l).candidate.X[list(SHAPE_COLUMNS)]
            self.assertEqual(f.iloc[0].tolist(),[False]*5)
            self.assertTrue(f.iloc[1].notna().all())
            self.assertTrue(f.iloc[2:4].isna().all().all())
            self.assertTrue(f.iloc[4].notna().all())

    def test_repeated_index_and_future_isolation(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.index = pd.Index(['a']*len(b))
            d.index = pd.MultiIndex.from_tuples([('x',i%2) for i in range(len(d))])
            oldb,oldd = b.copy(deep=True),d.copy(deep=True)
            full = run(b,d,s,l).candidate
            for n in range(len(d)+1):
                p = run(b.iloc[:n],d.iloc[:n],s,l).candidate
                pd.testing.assert_frame_equal(full.X.iloc[:n],p.X)
                pd.testing.assert_frame_equal(full.decisions.iloc[:n],p.decisions)
            future = b.copy()
            future.iloc[4:,3:] *= 2
            future.iloc[4:,future.columns.get_loc('available_at')] += pd.Timedelta(1000,unit='s')
            g = run(future,d,s,l).candidate
            pd.testing.assert_frame_equal(full.X.iloc[:4],g.X.iloc[:4])
            pd.testing.assert_frame_equal(full.decisions.iloc[:4],g.decisions.iloc[:4])
            self.assertTrue(full.original_index.equals(d.index))
            pd.testing.assert_frame_equal(b,oldb)
            pd.testing.assert_frame_equal(d,oldd)

    def test_context_and_empty_schema(self):
        b,d,s,l = fixture()
        cs = ContextSpec('synthetic:test','synthetic:feed','u',120)
        ctx = pd.DataFrame(dict(observation_time=[b.timestamp.iat[0]],
                               available_at=[d.cutoff.iat[0]],version_id=['ctx0'],
                               value=[-0.0]))
        f = run(b,d,s,l,cs=cs,ctx=ctx).candidate
        base = build(b,d,s,l,cs,ctx)
        pd.testing.assert_frame_equal(f.X[list(base.X)],base.X)
        pd.testing.assert_frame_equal(f.decisions,base.decisions)
        self.assertTrue(np.signbit(f.X['context__value'].iat[0]))
        z = run(b.iloc[:0],d.iloc[:0],s,l,cs=cs,ctx=ctx.iloc[:0]).candidate
        self.assertTrue(z.X.empty)
        self.assertEqual(z.X.columns.tolist(),f.X.columns.tolist())
        self.assertTrue(all(str(z.X[c].dtype)=='boolean' for c in SHAPE_COLUMNS))

    def test_explicit_parameters_even_empty(self):
        b,d,s,l = fixture()
        for bad in (None,replace(PARAMS,doji_max_body=True),
                    replace(PARAMS,wick_min_dominant=np.nan),
                    replace(PARAMS,wick_max_opposite=np.array([.1])),
                    replace(PARAMS,doji_max_body=.9),
                    replace(PARAMS,marubozu_min_body=.2)):
            with self.assertRaises(ValueError):
                run(b,d.iloc[:0],s,l,bad)
        p = ShapeSpec(0,.3,.55,.15,1)
        self.assertEqual(run(b,d,s,l,p).shape_spec,p)

    def test_exact_prices_and_separation(self):
        b,d,s,l = fixture(n=3,lookback=1)
        k = 2**53
        for col,vals in (('open',[k,k,k]),('high',[k+2,k+2,k]),
                         ('low',[k,k,k]),('close',[k+1,k,k])):
            b[col] = pd.Series(vals,dtype='UInt64')
        f = run(b,d,s,l).candidate
        self.assertEqual(f.X['shapes__shape_eligible'].tolist(),[True,True,False])
        self.assertEqual(f.X['shapes__doji_like'].tolist(),[False,True,False])
        self.assertFalse(set(f.X)&{'target','future_return','cutoff','version_id'})
        f.X.index.name = 'changed'
        self.assertEqual(f.decisions.index.name,'decision_id')
