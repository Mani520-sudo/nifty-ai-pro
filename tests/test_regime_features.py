"""Synthetic tests of experimental regime conventions."""
import unittest

import numpy as np
import pandas as pd

from regime_features import NUMERIC, OUTPUT, STATES, regimes

PARAMS = dict(minutes=5,trend_period=2,volatility_period=1,shock_period=1,
              sideways_max=.02,trend_min=.05,chop_max=.25,efficiency_min=.75,
              contraction=.5,expansion=2,shock_multiple=2)


def fixture(closes,start='2024-04-09 09:20',minutes=5):
    return pd.DataFrame({'timestamp':pd.date_range(start,periods=len(closes),
                         freq=f'{minutes}min',tz='Asia/Kolkata'),'close':closes})


class RegimeTests(unittest.TestCase):
    def test_trend_states_and_warmup(self):
        for closes,state,net,signed in (
                ([100,110,120],'up',.2,1),
                ([120,110,100],'down',-1/6,-1),
                ([100,100,100],'flat',0,0),
                ([100,110,101],'sideways',.01,1/19),
                ([100,130,110],'choppy',.1,.2),
                ([100,101,102],'mixed',.02,1)):
            with self.subTest(state=state):
                f = regimes(fixture(closes),**PARAMS)
                self.assertTrue(f.trend_state.iloc[:2].isna().all())
                self.assertEqual(f.trend_state.iloc[-1],state)
                self.assertAlmostEqual(f.net_return.iloc[-1],net)
                self.assertAlmostEqual(f.signed_efficiency.iloc[-1],signed)

    def test_volatility_and_shock_states(self):
        for closes,vol,shock,energy in (
                ([100,100,100],'flat','flat',np.nan),
                ([100,100,110],'expansion_from_zero','up_from_zero',1),
                ([100,100,90],'expansion_from_zero','down_from_zero',1),
                ([100,200,200],'contraction','ordinary',-1),
                ([100,200,300],'contraction','ordinary',-.6),
                ([100,200,600],'expansion','up',.6),
                ([100,200,400],'stable','ordinary',0)):
            with self.subTest(closes=closes):
                f = regimes(fixture(closes),**PARAMS)
                self.assertTrue(f.volatility_state.iloc[:2].isna().all())
                self.assertTrue(f.shock_state.iloc[:2].isna().all())
                self.assertEqual(f.volatility_state.iloc[-1],vol)
                self.assertEqual(f.shock_state.iloc[-1],shock)
                np.testing.assert_allclose(
                    [f.volatility_energy_contrast.iloc[-1],
                     f.shock_energy_contrast.iloc[-1]],[energy,energy])

    def test_nonoverlap_and_current_excluded(self):
        # returns 1, 1/2, -1/2, 1; both disjoint windows energy 5/4.
        d = fixture([10,20,30,15,30])
        f = regimes(d,**dict(PARAMS,volatility_period=2,shock_period=2))
        self.assertTrue(f.volatility_state.iloc[:4].isna().all())
        self.assertEqual(f.volatility_state.iloc[-1],'stable')
        self.assertEqual(f.volatility_energy_contrast.iloc[-1],0)
        # Baseline is (-1/2)^2 and (1/2)^2, RMS 1/2, current +1.
        self.assertEqual(f.shock_state.iloc[-1],'up')
        self.assertAlmostEqual(f.shock_energy_contrast.iloc[-1],.6)

    def test_inclusive_exact_thresholds(self):
        d = fixture([8,10,12])
        f = regimes(d,**dict(PARAMS,trend_min=.5,efficiency_min=1))
        self.assertEqual(f.trend_state.iloc[-1],'up')
        g = regimes(d,**dict(PARAMS,trend_min=np.nextafter(.5,1.).item(),
                             efficiency_min=1))
        self.assertEqual(g.trend_state.iloc[-1],'mixed')
        # Prior return 1/4, current -1/2: exactly twice baseline RMS.
        d = fixture([8,10,5])
        f = regimes(d,**PARAMS)
        self.assertEqual(f.shock_state.iloc[-1],'down')
        self.assertEqual(f.volatility_state.iloc[-1],'expansion')

    def test_gap_date_utc_prefix_and_index(self):
        for minutes in (1,5):
            a = fixture([100,110,102,105,106],minutes=minutes)
            b = fixture([80,90,70,75,80],'2024-04-09 11:00',minutes)
            c = fixture([40,50,60,70,80],'2024-04-10 09:20',minutes)
            d = pd.concat([a,b,c])
            d.index = pd.MultiIndex.from_tuples([('r',i) for i in d.index])
            old = d.copy(deep=True)
            p = dict(PARAMS,minutes=minutes)
            f = regimes(d,**p)
            pd.testing.assert_frame_equal(f,pd.concat([
                regimes(d.iloc[i:i+5],**p) for i in (0,5,10)]))
            for n in range(len(d)+1):
                pd.testing.assert_frame_equal(f.iloc[:n],regimes(d.iloc[:n],**p))
            utc = d.copy()
            utc['timestamp'] = utc.timestamp.dt.tz_convert('UTC')
            pd.testing.assert_frame_equal(f,regimes(utc,**p))
            pd.testing.assert_frame_equal(d,old)
        d = fixture([10,20,30],'2024-04-09 23:55')
        self.assertTrue(regimes(d,**PARAMS).isna().all().all())

    def test_extremes_and_exact_integer_inputs(self):
        u = np.finfo(np.float64).smallest_subnormal
        m = np.finfo(np.float64).max
        for value in (u,m):
            f = regimes(fixture([value]*3),**PARAMS)
            self.assertEqual(f.trend_state.iloc[-1],'flat')
            self.assertEqual(f.volatility_state.iloc[-1],'flat')
            self.assertEqual(f.shock_state.iloc[-1],'flat')
        f = regimes(fixture([u,2*u,4*u]),**PARAMS)
        g = regimes(fixture([1,2,4]),**PARAMS)
        pd.testing.assert_frame_equal(f,g)
        b = 2**53
        f = regimes(fixture([b,b+1,b+2]),**PARAMS)
        self.assertGreater(f.net_return.iloc[-1],0)
        self.assertEqual(f.signed_efficiency.iloc[-1],1)
        with self.assertRaisesRegex(ValueError,'finite'):
            regimes(fixture([u,2*u,m]),**PARAMS)

    def test_invalid_inputs_parameters_and_nullable(self):
        d = fixture([100,110,120])
        for key,value in (('minutes',True),('minutes',3),('trend_period',0),
                          ('volatility_period',2.),('shock_period',False),
                          ('sideways_max',.1),('trend_min',0),
                          ('chop_max',.75),('efficiency_min',1.1),
                          ('contraction',1),('expansion',1),
                          ('shock_multiple',float('nan')),('shock_multiple',1),
                          ('expansion',10**400),('sideways_max',True)):
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                regimes(d,**dict(PARAMS,**{key:value}))
        for bad in (d.iloc[::-1],pd.concat([d,d.iloc[-1:]]),
                    d.assign(timestamp=pd.NaT),
                    d.assign(timestamp=d.timestamp.dt.tz_localize(None)),
                    d.drop(columns='close'),pd.concat([d,d[['close']]],axis=1),
                    d.assign(close=True),d.assign(close='100'),
                    d.assign(close=0),d.assign(close=np.inf)):
            with self.assertRaises(ValueError):
                regimes(bad,**PARAMS)
        nullable = d.astype({'close':'UInt64'})
        pd.testing.assert_frame_equal(regimes(nullable,**PARAMS),regimes(d,**PARAMS))
        nullable.iloc[1,1] = pd.NA
        with self.assertRaises(ValueError):
            regimes(nullable,**PARAMS)

    def test_empty_and_huge_periods(self):
        d = fixture([100,110,120])
        f = regimes(d.iloc[:0],**PARAMS)
        self.assertEqual(f.columns.tolist(),list(OUTPUT))
        self.assertTrue(f.empty)
        self.assertTrue(all(f[n].dtype == np.dtype('float64') for n in NUMERIC))
        self.assertTrue(all(f[n].dtype == pd.StringDtype(storage='python') for n in STATES))
        f = regimes(d,**dict(PARAMS,trend_period=10**400,
                             volatility_period=10**400,shock_period=10**400))
        self.assertTrue(f.isna().all().all())
