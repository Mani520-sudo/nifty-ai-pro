"""Synthetic tests for volatility conventions and causal warmups."""
from decimal import localcontext, ROUND_DOWN
from fractions import Fraction
import math
import subprocess
import sys
import unittest

import numpy as np
import pandas as pd

from volatility_features import OUTPUT, round_surd, volatility

PARAMS = dict(minutes=5, atr_period=2, realized_period=2,
              band_period=2, band_multiplier=2)
OHLC = ['open', 'high', 'low', 'close']


def fixture(rows, start='2024-04-09 09:20', minutes=5):
    d = pd.DataFrame(rows, columns=OHLC)
    d['timestamp'] = pd.date_range(start, periods=len(d),
                                   freq=f'{minutes}min', tz='Asia/Kolkata')
    return d


def prices_fixture():
    return fixture([[10, 12, 9, 11], [13, 14, 12, 13],
                    [12, 13, 10, 12], [12, 15, 11, 14],
                    [14, 14, 14, 14]])


class VolatilityTests(unittest.TestCase):
    def test_hand_calculated_atr_and_bands(self):
        f = volatility(prices_fixture(), **PARAMS)
        np.testing.assert_allclose(f.true_range, [3, 3, 3, 4, 0])
        np.testing.assert_allclose(f.atr, [np.nan, 3, 3, 3.5, 1.75])
        np.testing.assert_allclose(f.atr_fraction,
            [np.nan, 3/13, 3/12, 3.5/14, 1.75/14])
        np.testing.assert_allclose(f.bb_middle, [np.nan, 12, 12.5, 13, 14])
        np.testing.assert_allclose(f.bb_std, [np.nan, 1, .5, 1, 0])
        np.testing.assert_allclose(f.bb_upper, [np.nan, 14, 13.5, 15, 14])
        np.testing.assert_allclose(f.bb_lower, [np.nan, 10, 11.5, 11, 14])
        np.testing.assert_allclose(f.bb_width_fraction, [np.nan, 4/12, 2/12.5, 4/13, 0])

    def test_realized_and_nonoverlapping_ratio(self):
        f = volatility(prices_fixture(), **PARAMS)
        a = (2/11)**2+(1/13)**2
        b = (1/13)**2+(1/6)**2
        c = (1/6)**2
        np.testing.assert_allclose(f.realized_volatility,
                                   [np.nan, np.nan, a**.5, b**.5, c**.5])
        np.testing.assert_allclose(f.volatility_ratio,
                                   [np.nan]*4+[(c/a)**.5])
        d = fixture([[10]*4, [10]*4, [10]*4, [20]*4, [20]*4])
        g = volatility(d, **PARAMS)
        self.assertEqual(g.realized_volatility.iloc[-1], 1)
        self.assertTrue(g.volatility_ratio.isna().all())
        d = fixture([[10]*4, [20]*4, [20]*4, [20]*4, [20]*4])
        self.assertEqual(volatility(d, **PARAMS).volatility_ratio.iloc[-1], 0)

    def test_true_range_gap_and_period_one(self):
        d = fixture([[10]*4, [15]*4, [7]*4])
        f = volatility(d, **dict(PARAMS, atr_period=1, realized_period=1,
                                 band_period=1))
        np.testing.assert_array_equal(f.true_range, [0, 5, 8])
        np.testing.assert_array_equal(f.atr, f.true_range)
        np.testing.assert_allclose(f.realized_volatility, [np.nan, .5, 8/15])
        np.testing.assert_array_equal(f.bb_upper, d.close)
        np.testing.assert_array_equal(f.bb_lower, d.close)
        np.testing.assert_array_equal(f.bb_width_fraction, [0, 0, 0])

    def test_gap_date_utc_prefix_and_index(self):
        a = prices_fixture()
        b = a.copy()
        b['timestamp'] += pd.Timedelta(minutes=40)
        c = a.copy()
        c['timestamp'] += pd.Timedelta(days=1)
        d = pd.concat([a,b,c])
        d.index = pd.MultiIndex.from_tuples([('x', i) for i in d.index])
        old = d.copy(deep=True)
        f = volatility(d, **PARAMS)
        pd.testing.assert_frame_equal(f, pd.concat([
            volatility(d.iloc[i:i+5], **PARAMS) for i in (0,5,10)]))
        for n in range(len(d)+1):
            pd.testing.assert_frame_equal(f.iloc[:n], volatility(d.iloc[:n], **PARAMS))
        utc = d.copy()
        utc['timestamp'] = utc.timestamp.dt.tz_convert('UTC')
        pd.testing.assert_frame_equal(f, volatility(utc, **PARAMS))
        pd.testing.assert_frame_equal(old, d)
        # Isolate a date reset even across exactly one native time step.
        cross = fixture([[10]*4,[20]*4], '2024-04-09 23:55')
        g = volatility(cross, **PARAMS)
        np.testing.assert_array_equal(g.true_range, [0,0])
        self.assertTrue(g.atr.isna().all())

    def test_scale_and_decimal_context_independence(self):
        d = prices_fixture()
        f = volatility(d, **PARAMS)
        scaled = d.copy()
        scaled[OHLC] *= 4
        g = volatility(scaled, **PARAMS)
        absolute = ['true_range','atr','bb_middle','bb_std','bb_upper','bb_lower']
        relative = [c for c in OUTPUT if c not in absolute]
        np.testing.assert_allclose(g[absolute], f[absolute]*4)
        np.testing.assert_allclose(g[relative], f[relative])
        with localcontext() as ctx:
            ctx.prec = 3
            ctx.rounding = ROUND_DOWN
            pd.testing.assert_frame_equal(f, volatility(d, **PARAMS))

    def test_extreme_prices_and_large_integers(self):
        u = np.finfo(np.float64).smallest_subnormal
        m = np.finfo(np.float64).max
        for value in (u,m):
            f = volatility(fixture([[value]*4]*5), **PARAMS)
            np.testing.assert_array_equal(f.bb_middle.iloc[1:], [value]*4)
            np.testing.assert_array_equal(f.bb_upper.iloc[1:], [value]*4)
            np.testing.assert_array_equal(f.bb_lower.iloc[1:], [value]*4)
            np.testing.assert_array_equal(f.atr.iloc[1:], [0]*4)
            np.testing.assert_array_equal(f.realized_volatility.iloc[2:], [0]*3)
            self.assertTrue(f.volatility_ratio.isna().all())
        f = volatility(fixture([[u]*4,[2*u]*4,[3*u]*4]), **PARAMS)
        np.testing.assert_array_equal(f.true_range, [0,u,u])
        self.assertAlmostEqual(f.realized_volatility.iloc[-1], 1.25**.5)
        b = 2**53
        f = volatility(fixture([[b,b+1,b,b+1],[b+1,b+2,b+1,b+2]]), **PARAMS)
        np.testing.assert_array_equal(f.true_range, [1,1])
        self.assertEqual(f.bb_std.iloc[-1], .5)
        # An exactly zero lower band must not acquire cancellation residue.
        f = volatility(fixture([[1]*4,[3]*4]), **PARAMS)
        self.assertEqual(f.bb_lower.iloc[-1], 0)
        f = volatility(fixture([[1]*4,[3]*4]), **dict(PARAMS, band_multiplier=3))
        self.assertEqual(f.bb_lower.iloc[-1], -1)
        with self.assertRaisesRegex(ValueError, 'finite'):
            volatility(fixture([[u]*4,[m]*4]), **dict(PARAMS, realized_period=1))

    def test_invalid_inputs_and_parameters(self):
        d = prices_fixture()
        for key,value in [('minutes',True),('minutes',3),('atr_period',0),
                          ('realized_period',False),('band_period',2.0),
                          ('band_multiplier',True),('band_multiplier',0),
                          ('band_multiplier',float('nan')),('band_multiplier',float('inf')),
                          ('band_multiplier',10**400),('band_multiplier','2')]:
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                volatility(d, **dict(PARAMS, **{key:value}))
        for bad in (d.iloc[::-1], pd.concat([d,d.iloc[-1:]]),
                    d.assign(timestamp=d.timestamp.dt.tz_localize(None)),
                    d.assign(timestamp=pd.NaT), d.drop(columns='high'),
                    pd.concat([d,d[['high']]],axis=1), d.assign(high=0),
                    d.assign(open=True), d.assign(close='13'), d.assign(low=np.inf)):
            with self.assertRaises(ValueError):
                volatility(bad, **PARAMS)
        nullable = d.astype({c:'Int64' for c in OHLC})
        pd.testing.assert_frame_equal(volatility(nullable, **PARAMS),
                                      volatility(d, **PARAMS))
        nullable.iloc[1,0] = pd.NA
        with self.assertRaises(ValueError):
            volatility(nullable, **PARAMS)

    def test_empty_and_oversized_lookbacks(self):
        d = prices_fixture()
        f = volatility(d.iloc[:0], **PARAMS)
        self.assertTrue(f.empty)
        self.assertEqual(f.columns.tolist(), list(OUTPUT))
        self.assertTrue(all(dtype == np.dtype('float64') for dtype in f.dtypes))
        f = volatility(d, **dict(PARAMS, atr_period=10**400,
                       realized_period=10**400, band_period=10**400))
        self.assertTrue(f.iloc[:,1:].isna().all().all())

    def test_band_overflow_boundary_public_entry(self):
        m = sys.float_info.max
        d = fixture([[m]*4, [math.nextafter(m, 0.)]*4], minutes=1)
        params = dict(PARAMS, minutes=1, atr_period=3, realized_period=3)
        f = volatility(d, **dict(params, band_multiplier=math.nextafter(2.,0.)))
        self.assertEqual(f.bb_upper.iloc[-1], m)
        for multiplier in (2., math.nextafter(2., math.inf)):
            with self.subTest(multiplier=multiplier):
                with self.assertRaisesRegex(ValueError, 'finite'):
                    volatility(d, **dict(params, band_multiplier=multiplier))
        t = 2**1024-2**970
        d = fixture([[1]*4,[3]*4])
        self.assertEqual(volatility(d, **dict(PARAMS, band_multiplier=t-3))
                         .bb_upper.iloc[-1], m)
        for multiplier in (t-2, t-1):
            with self.subTest(multiplier=multiplier):
                with self.assertRaisesRegex(ValueError, 'finite'):
                    volatility(d, **dict(PARAMS, band_multiplier=multiplier))

    def test_subnormal_rational_midpoints(self):
        u = math.ulp(0.)
        f = volatility(fixture([[u]*4,[2*u]*4]), **PARAMS)
        self.assertEqual(f.bb_std.iloc[-1], 0.)
        self.assertEqual(f.bb_upper.iloc[-1], 2*u)
        self.assertEqual(f.bb_lower.iloc[-1], 0.)
        f = volatility(fixture([[2*u]*4,[3*u]*4]), **PARAMS)
        self.assertEqual(f.bb_std.iloc[-1], 0.)
        self.assertEqual(f.bb_upper.iloc[-1], 4*u)
        self.assertEqual(f.bb_lower.iloc[-1], 2*u)

    def test_exact_irrational_boundary_and_cancellation(self):
        t = Fraction(2**1024-2**970)
        # The radicands are not squares; their roots straddle the same
        # overflow boundary despite sharing a low-precision approximation.
        self.assertEqual(round_surd(Fraction(0), 1, t*t-1), sys.float_info.max)
        for sign in (-1,1):
            with self.assertRaisesRegex(ValueError, 'finite'):
                round_surd(Fraction(0), sign, t*t+1)
        # Direct Decimal subtraction loses this tiny nonzero result.
        q = Fraction(1)+Fraction(1,2**1000)
        self.assertEqual(round_surd(Fraction(1), -1, q), -2.**-1001)
        self.assertEqual(round_surd(Fraction(-1), 1, q), 2.**-1001)
        # A root immediately above or below the zero/subnormal midpoint.
        half = Fraction(1, 2**1075)
        u = math.ulp(0.)
        self.assertEqual(round_surd(Fraction(0),1,half*half*(1-Fraction(1,2**300))),0.)
        self.assertEqual(round_surd(Fraction(0),1,half*half*(1+Fraction(1,2**300))),u)

    def test_decimal_default_context_isolation(self):
        script = """
import decimal
import pandas as pd
from volatility_features import volatility
d = pd.DataFrame([[10]*4,[11]*4,[13]*4],
                 columns=['open','high','low','close'])
d['timestamp'] = pd.date_range('2024-04-09 09:20', periods=3,
                               freq='5min', tz='Asia/Kolkata')
params = dict(minutes=5, atr_period=2, realized_period=2,
              band_period=2, band_multiplier=2)
expected = volatility(d, **params)
decimal.DefaultContext.traps[decimal.Inexact] = True
decimal.DefaultContext.clamp = 1
with decimal.localcontext() as ctx:
    ctx.prec = 3
    ctx.rounding = decimal.ROUND_DOWN
    ctx.traps[decimal.Inexact] = True
    before = (ctx.prec, ctx.rounding, ctx.clamp, dict(ctx.traps), dict(ctx.flags))
    pd.testing.assert_frame_equal(expected, volatility(d, **params))
    assert before == (ctx.prec, ctx.rounding, ctx.clamp, dict(ctx.traps), dict(ctx.flags))
assert decimal.DefaultContext.traps[decimal.Inexact]
assert decimal.DefaultContext.clamp == 1
"""
        completed = subprocess.run([sys.executable, '-B', '-c', script],
                                   capture_output=True, text=True, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stderr)
