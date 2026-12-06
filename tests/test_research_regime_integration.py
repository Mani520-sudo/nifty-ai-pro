"""Synthetic regime integration regression tests."""
import unittest
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd

from research_regime_integration import (RegimeSpec,REGIME_COLUMNS,
    REGIME_SCHEMA_VERSION,build_regime_candidate)
from research_trend_integration import TrendSpec
from research_volatility_integration import VolatilitySpec
from regime_features import regimes
from test_research_integration import fixture
from test_research_shape_integration import PARAMS
from test_research_trend_integration import PERIODS
from test_research_volatility_integration import V, run as vol_run

R = RegimeSpec(2,2,2,.01,.02,.25,.75,.5,2,2)


def run(b,d,s,l,r=R,v=V,p=PERIODS,cs=None,ctx=None):
    return build_regime_candidate(b,d,spec=s,lineage=l,context_spec=cs,
        context=ctx,shape_spec=PARAMS,trend_spec=p,volatility_spec=v,
        regime_spec=r)


class RegimeIntegrationTests(unittest.TestCase):
    def test_complete_parity(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            f = run(b,d,s,l)
            prior = vol_run(b,d,s,l)
            x = f.volatility.trend.candidate
            base = prior.trend.candidate
            pd.testing.assert_frame_equal(x.X[list(base.X)],base.X)
            pd.testing.assert_frame_equal(x.decisions,base.decisions)
            pd.testing.assert_frame_equal(f.volatility.trend.history,prior.trend.history)
            pd.testing.assert_frame_equal(f.volatility.history,prior.history)
            expected = regimes(b,minutes=minutes,**vars(R))
            expected.columns = REGIME_COLUMNS
            expected.index = x.X.index.copy()
            pd.testing.assert_frame_equal(x.X[list(REGIME_COLUMNS)],expected)
            self.assertEqual(f.history.regime_readiness.tolist(),['warmup']*4+['ready']*4)
            self.assertEqual(x.schema_version,REGIME_SCHEMA_VERSION)
            self.assertEqual(f.regime_spec,R)

    def test_delayed_recovery_and_missing(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.loc[1,'available_at'] = d.cutoff.iat[4]
            f = run(b,d,s,l)
            self.assertEqual(f.history.regime_readiness.iloc[:5].tolist(),
                ['warmup','current_unavailable','warmup','warmup','ready'])
            self.assertTrue(f.volatility.trend.candidate.X[list(REGIME_COLUMNS)].iloc[1].isna().all())
            b.loc[1,'available_at'] += pd.Timedelta(1,unit='ns')
            self.assertEqual(run(b,d,s,l).history.regime_readiness.iat[4],'warmup')
            self.assertEqual(run(b,d,s,l).history.regime_readiness.iat[5],'ready')
            g = run(b.drop(index=1),d,s,l)
            self.assertEqual(g.history.regime_readiness.iat[5],'warmup')
            self.assertEqual(g.history.regime_readiness.iat[6],'ready')

    def test_flat_states_and_window(self):
        for opening in ('09:15','11:30'):
            b,d,s,l = fixture(day=date(2024,3,2),opening=opening)
            for name in ('open','high','low','close'):
                b[name] = 100
            f = run(b,d,s,l)
            x = f.volatility.trend.candidate.X
            self.assertEqual(f.history.regime_readiness.iat[4],'ready_undefined_contrast')
            self.assertTrue(np.isnan(x['regime__volatility_energy_contrast'].iat[4]))
            self.assertTrue(np.isnan(x['regime__shock_energy_contrast'].iat[4]))
            self.assertEqual(x['regime__trend_state'].iat[4],'flat')
            self.assertEqual(x['regime__volatility_state'].iat[4],'flat')
            self.assertEqual(x['regime__shock_state'].iat[4],'flat')
            self.assertTrue(pd.isna(x['regime__trend_state'].iat[0]))

    def test_endpoint_overflow_recovery(self):
        for minutes in (1,5):
            for delayed in (0,1):
                b,d,s,l = fixture(minutes,n=3,lookback=5)
                for name in ('open','high','low','close'):
                    b[name] = [np.nextafter(0.,1.),1.,1.]
                b.loc[delayed,'available_at'] = d.cutoff.iat[2]
                r = replace(R,trend_period=1,volatility_period=1,shock_period=1)
                f = run(b,d,s,l,r,VolatilitySpec(1,1,1,2),TrendSpec(1,2,1,1,1,1))
                x = f.volatility.trend.candidate.X
                self.assertEqual(f.history.regime_readiness.iat[2],'ready')
                self.assertEqual(x['regime__net_return'].iat[2],0.)
                self.assertEqual(x['regime__volatility_energy_contrast'].iat[2],-1.)
                self.assertEqual(x['regime__shock_energy_contrast'].iat[2],-1.)
                kwargs = dict(minutes=minutes,**vars(r))
                with self.assertRaises(ValueError):
                    regimes(b,**kwargs)
                with self.assertRaises(ValueError):
                    regimes(b.iloc[:2],endpoint_only=True,**kwargs)
                self.assertEqual(regimes(b,endpoint_only=True,**kwargs).net_return.iat[0],0.)

    def test_endpoint_and_strict_params(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            for frame in (b,b.drop(index=3),b.iloc[:0]):
                full = regimes(frame,minutes=minutes,**vars(R))
                end = regimes(frame,minutes=minutes,endpoint_only=True,**vars(R))
                pd.testing.assert_frame_equal(end,full.iloc[-1:])
            for bad in (None,replace(R,trend_period=True),replace(R,volatility_period=0),
                        replace(R,expansion=1),replace(R,contraction=1),
                        replace(R,chop_max=1),replace(R,trend_min=np.nan),
                        replace(R,shock_multiple=np.float64(2))):
                with self.assertRaises(ValueError):
                    run(b,d.iloc[:0],s,l,bad)
            with self.assertRaises(ValueError):
                regimes(b,minutes=minutes,endpoint_only=np.bool_(True),**vars(R))

    def test_prefix_and_ownership(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.index = pd.Index(['a']*len(b))
            d.index = pd.MultiIndex.from_tuples([('x',i%2) for i in range(len(d))])
            oldb,oldd = b.copy(deep=True),d.copy(deep=True)
            f = run(b,d,s,l)
            for n in range(len(d)+1):
                g = run(b.iloc[:n],d.iloc[:n],s,l)
                pd.testing.assert_frame_equal(f.volatility.trend.candidate.X.iloc[:n],g.volatility.trend.candidate.X)
                pd.testing.assert_frame_equal(f.history.iloc[:n],g.history)
            future = b.copy()
            future.iloc[4:,3:] *= 2
            future.iloc[4:,future.columns.get_loc('available_at')] += pd.Timedelta(1000,unit='s')
            g = run(future,d,s,l)
            pd.testing.assert_frame_equal(f.volatility.trend.candidate.X.iloc[:4],g.volatility.trend.candidate.X.iloc[:4])
            pd.testing.assert_frame_equal(f.history.iloc[:4],g.history.iloc[:4])
            f.volatility.trend.candidate.X.index.name = 'changed'
            self.assertEqual(f.history.index.name,'decision_id')
            self.assertEqual(f.volatility.history.index.name,'decision_id')
            pd.testing.assert_frame_equal(b,oldb)
            pd.testing.assert_frame_equal(d,oldd)
