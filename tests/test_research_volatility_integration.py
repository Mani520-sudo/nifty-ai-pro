"""Synthetic volatility adapter regression tests."""
import unittest
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd

from research_volatility_integration import (VolatilitySpec,VOLATILITY_COLUMNS,
    VOLATILITY_SCHEMA_VERSION,build_volatility_candidate)
from research_trend_integration import TrendSpec
from volatility_features import volatility
from test_research_integration import fixture
from test_research_shape_integration import PARAMS
from test_research_trend_integration import PERIODS, run as trend_run

V = VolatilitySpec(3,2,4,2)


def run(b,d,s,l,v=V,p=PERIODS,cs=None,ctx=None):
    return build_volatility_candidate(b,d,spec=s,lineage=l,context_spec=cs,
        context=ctx,shape_spec=PARAMS,trend_spec=p,volatility_spec=v)


class VolatilityIntegrationTests(unittest.TestCase):
    def test_complete_parity(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            f = run(b,d,s,l)
            prior = trend_run(b,d,s,l)
            x = f.trend.candidate
            pd.testing.assert_frame_equal(x.X[list(prior.candidate.X)],prior.candidate.X)
            pd.testing.assert_frame_equal(x.decisions,prior.candidate.decisions)
            pd.testing.assert_frame_equal(f.trend.history,prior.history)
            expected = volatility(b,minutes=minutes,**vars(V))
            np.testing.assert_array_equal(x.X[list(VOLATILITY_COLUMNS)].to_numpy(),
                                          expected.to_numpy())
            self.assertEqual(f.history.volatility_state.tolist(),['warmup']*4+['ready']*4)
            self.assertEqual(x.schema_version,VOLATILITY_SCHEMA_VERSION)
            self.assertEqual(f.volatility_spec,V)

    def test_delayed_and_missing(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.loc[1,'available_at'] = d.cutoff.iat[4]
            f = run(b,d,s,l)
            self.assertEqual(f.history.volatility_state.iloc[:5].tolist(),
                ['warmup','current_unavailable','warmup','warmup','ready'])
            self.assertTrue(f.trend.candidate.X[list(VOLATILITY_COLUMNS)].iloc[1].isna().all())
            b.loc[1,'available_at'] += pd.Timedelta(1,unit='ns')
            g = run(b,d,s,l)
            self.assertEqual(g.history.volatility_state.iat[4],'warmup')
            self.assertEqual(g.history.volatility_state.iat[5],'ready')
            h = run(b.drop(index=1),d,s,l)
            self.assertEqual(h.history.volatility_state.iat[5],'warmup')
            self.assertEqual(h.history.volatility_state.iat[6],'ready')

    def test_flat_ratio_and_scope(self):
        for opening in ('09:15','11:30'):
            b,d,s,l = fixture(day=date(2024,3,2),opening=opening)
            for name in ('open','high','low','close'):
                b[name] = 100
            f = run(b,d,s,l)
            x = f.trend.candidate.X
            self.assertEqual(f.history.volatility_state.iat[4],'ready_ratio_undefined')
            self.assertTrue(np.isnan(x['volatility__volatility_ratio'].iat[4]))
            self.assertEqual(x['volatility__atr'].iat[4],0)
            self.assertEqual(x['volatility__bb_middle'].iat[4],100)
            self.assertEqual(x['volatility__realized_volatility'].iat[4],0)
            self.assertFalse(set(x)&set(f.history))

    def test_endpoint_historical_overflow(self):
        for minutes in (1,5):
            for delayed in (0,1):
                b,d,s,l = fixture(minutes,n=3,lookback=5)
                for name in ('open','high','low','close'):
                    b[name] = [np.nextafter(0.,1.),1.,1.]
                b.loc[delayed,'available_at'] = d.cutoff.iat[2]
                v,p = VolatilitySpec(1,1,1,2),TrendSpec(1,2,1,1,1,1)
                f = run(b,d,s,l,v,p)
                self.assertEqual(f.history.volatility_state.iat[2],'ready')
                expected = [0.,0.,0.,0.,1.,0.,1.,1.,0.,0.]
                np.testing.assert_array_equal(
                    f.trend.candidate.X[list(VOLATILITY_COLUMNS)].iloc[2].to_numpy(dtype='float64'),
                    expected)
                kwargs = dict(minutes=minutes,**vars(v))
                with self.assertRaises(ValueError):
                    volatility(b,**kwargs)
                with self.assertRaises(ValueError):
                    volatility(b.iloc[:2],endpoint_only=True,**kwargs)
                self.assertEqual(volatility(b,endpoint_only=True,**kwargs).realized_volatility.iat[0],0)
                prefix = run(b,d.iloc[:2],s,l,v,p)
                pd.testing.assert_frame_equal(prefix.trend.candidate.X,f.trend.candidate.X.iloc[:2])
                pd.testing.assert_frame_equal(prefix.history,f.history.iloc[:2])

    def test_standalone_endpoint_and_parameters(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            for frame in (b,b.drop(index=3),b.iloc[:0]):
                full = volatility(frame,minutes=minutes,**vars(V))
                end = volatility(frame,minutes=minutes,endpoint_only=True,**vars(V))
                pd.testing.assert_frame_equal(end,full.iloc[-1:])
            for bad in (None,replace(V,atr_period=True),replace(V,realized_period=0),
                        replace(V,band_multiplier=np.nan),replace(V,band_multiplier=True),
                        replace(V,band_multiplier=10**400),replace(V,band_period=np.int64(2))):
                with self.assertRaises(ValueError):
                    run(b,d.iloc[:0],s,l,bad)
            with self.assertRaises(ValueError):
                volatility(b,minutes=minutes,endpoint_only=np.bool_(True),**vars(V))

    def test_prefix_ownership_and_empty(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.index = pd.Index(['a']*len(b))
            d.index = pd.MultiIndex.from_tuples([('x',i%2) for i in range(len(d))])
            oldb,oldd = b.copy(deep=True),d.copy(deep=True)
            f = run(b,d,s,l)
            for n in range(len(d)+1):
                g = run(b.iloc[:n],d.iloc[:n],s,l)
                pd.testing.assert_frame_equal(f.trend.candidate.X.iloc[:n],g.trend.candidate.X)
                pd.testing.assert_frame_equal(f.trend.candidate.decisions.iloc[:n],g.trend.candidate.decisions)
                pd.testing.assert_frame_equal(f.trend.history.iloc[:n],g.trend.history)
                pd.testing.assert_frame_equal(f.history.iloc[:n],g.history)
            future = b.copy()
            future.iloc[4:,3:] *= 2
            future.iloc[4:,future.columns.get_loc('available_at')] += pd.Timedelta(1000,unit='s')
            g = run(future,d,s,l)
            pd.testing.assert_frame_equal(f.trend.candidate.X.iloc[:4],g.trend.candidate.X.iloc[:4])
            pd.testing.assert_frame_equal(f.history.iloc[:4],g.history.iloc[:4])
            f.trend.candidate.X.index.name = 'changed'
            self.assertEqual(f.history.index.name,'decision_id')
            self.assertEqual(f.trend.history.index.name,'decision_id')
            pd.testing.assert_frame_equal(b,oldb)
            pd.testing.assert_frame_equal(d,oldd)
