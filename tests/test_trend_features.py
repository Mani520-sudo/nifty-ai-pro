"""Synthetic, hand-calculated and causality tests for close indicators."""
import unittest

import numpy as np
import pandas as pd

from trend_features import OUTPUT, trend

PARAMS = dict(minutes=5, fast=2, slow=3, signal=2,
              rsi_period=2, roc_period=2, efficiency_period=2)


def fixture(closes, start='2024-04-09 09:20'):
    return pd.DataFrame({
        'timestamp': pd.date_range(start, periods=len(closes), freq='5min',
                                   tz='Asia/Kolkata'),
        'close': closes,
    })


class TrendTests(unittest.TestCase):
    def test_ascending_and_warmups(self):
        f = trend(fixture([10, 12, 14, 16, 18, 20]), **PARAMS)
        self.assertEqual(f.columns.tolist(), list(OUTPUT))
        np.testing.assert_allclose(f.ema_fast, [np.nan, 11, 13, 15, 17, 19])
        np.testing.assert_allclose(f.ema_slow, [np.nan, np.nan, 12, 14, 16, 18])
        np.testing.assert_allclose(f.macd, [np.nan, np.nan, 1, 1, 1, 1])
        np.testing.assert_allclose(f.macd_signal, [np.nan]*3+[1]*3)
        np.testing.assert_allclose(f.macd_hist, [np.nan]*3+[0]*3, atol=1e-12)
        np.testing.assert_allclose(f.rsi, [np.nan]*2+[100]*4)
        np.testing.assert_allclose(f.roc, [np.nan]*2+[4/10, 4/12, 4/14, 4/16])
        np.testing.assert_allclose(f.efficiency_ratio, [np.nan]*2+[1]*4)

    def test_mixed_wilder_rsi_and_efficiency(self):
        f = trend(fixture([10, 12, 11, 13, 12]), **PARAMS)
        np.testing.assert_allclose(f.rsi,
            [np.nan, np.nan, 100*1/1.5, 100*1.5/1.75, 100*.75/1.375])
        np.testing.assert_allclose(f.roc, [np.nan, np.nan, .1, 1/12, 1/11])
        np.testing.assert_allclose(f.efficiency_ratio, [np.nan, np.nan, 1/3, 1/3, 1/3])
        # MACD signal must respond to a changing MACD, not copy it.
        expected_macd = [np.nan, np.nan, 0., 1/3, 1/9]
        np.testing.assert_allclose(f.macd, expected_macd, atol=1e-12)
        np.testing.assert_allclose(f.macd_signal, [np.nan]*3+[1/6, 7/54], atol=1e-12)
        np.testing.assert_allclose(f.macd_hist, [np.nan]*3+[1/6, -1/54], atol=1e-12)

    def test_flat_and_descending(self):
        f = trend(fixture([10]*6), **PARAMS)
        np.testing.assert_allclose(f.rsi.iloc[2:], 50)
        np.testing.assert_allclose(f.roc.iloc[2:], 0)
        np.testing.assert_allclose(f.efficiency_ratio.iloc[2:], 0)
        g = trend(fixture([20, 18, 16, 14, 12, 10]), **PARAMS)
        np.testing.assert_allclose(g.rsi.iloc[2:], 0)
        np.testing.assert_allclose(g.macd.iloc[2:], -1)
        np.testing.assert_allclose(g.efficiency_ratio.iloc[2:], 1)

    def test_gap_session_and_future_independence(self):
        first = fixture([10, 12, 14, 16])
        second = fixture([20, 19, 18, 17, 16], '2024-04-09 09:45')
        third = fixture([30, 31, 32, 33], '2024-04-10 09:20')
        d = pd.concat([first, second, third])
        d.index = pd.MultiIndex.from_tuples([('a', i) for i in d.index])
        old = d.copy(deep=True)
        f = trend(d, **PARAMS)
        pd.testing.assert_frame_equal(f, pd.concat(
            [trend(d.iloc[:4], **PARAMS), trend(d.iloc[4:9], **PARAMS),
             trend(d.iloc[9:], **PARAMS)]))
        self.assertTrue(f.iloc[[0, 4, 9]].isna().all().all())
        changed = d.copy()
        changed.iloc[-1, changed.columns.get_loc('close')] = 400
        pd.testing.assert_frame_equal(f.iloc[:-1], trend(changed, **PARAMS).iloc[:-1])
        pd.testing.assert_frame_equal(d, old)
        utc = d.copy()
        utc['timestamp'] = utc.timestamp.dt.tz_convert('UTC')
        pd.testing.assert_frame_equal(f, trend(utc, **PARAMS))

    def test_scale_and_period_one(self):
        d = fixture([10, 12, 11, 13, 12])
        f = trend(d, **PARAMS)
        scaled = d.copy()
        scaled['close'] *= 4
        g = trend(scaled, **PARAMS)
        np.testing.assert_allclose(g.iloc[:, :5], f.iloc[:, :5]*4)
        np.testing.assert_allclose(g.iloc[:, 5:], f.iloc[:, 5:])
        f = trend(d, **dict(PARAMS, fast=1, signal=1, rsi_period=1,
                            roc_period=1, efficiency_period=1))
        np.testing.assert_allclose(f.ema_fast, d.close)
        np.testing.assert_allclose(f.rsi, [np.nan, 100, 0, 100, 0])
        np.testing.assert_allclose(f.efficiency_ratio, [np.nan, 1, 1, 1, 1])
        np.testing.assert_allclose(f.macd_hist.iloc[2:], 0)

    def test_invalid_inputs_and_parameters(self):
        d = fixture([10, 12, 11, 13, 12])
        for key, value in [('minutes', True), ('minutes', 3), ('fast', 3),
                           ('slow', 0), ('signal', 2.0), ('rsi_period', False),
                           ('roc_period', -1), ('efficiency_period', '2')]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                trend(d, **dict(PARAMS, **{key: value}))
        for vals in ([10, None], [10, np.inf], [10, 0], [True, True],
                     ['10', '12'], [10+1j, 12+1j], [2**53, 2**53+1]):
            with self.subTest(vals=vals), self.assertRaises(ValueError):
                trend(fixture(vals), **PARAMS)
        nullable = d.astype({'close': 'Int64'})
        nullable.iloc[1, 1] = pd.NA
        with self.assertRaises(ValueError):
            trend(nullable, **PARAMS)
        for bad in (d.iloc[::-1], pd.concat([d, d.iloc[-1:]]),
                    d.assign(timestamp=d.timestamp.dt.tz_localize(None)),
                    d.assign(timestamp=pd.NaT)):
            with self.assertRaises(ValueError):
                trend(bad, **PARAMS)

    def test_empty_short_and_nonfinite_result(self):
        d = fixture([10, 12, 14])
        empty = trend(d.iloc[:0], **PARAMS)
        self.assertTrue(empty.empty)
        self.assertEqual(empty.columns.tolist(), list(OUTPUT))
        self.assertTrue(all(dtype == np.dtype('float64') for dtype in empty.dtypes))
        self.assertTrue(trend(d.iloc[:1], **PARAMS).isna().all().all())
        with self.assertRaisesRegex(ValueError, 'finite'):
            trend(fixture([1e-300, 1e300]), **dict(PARAMS, roc_period=1))

    def test_subnormal_rising_and_recursive_rsi(self):
        u = np.finfo(np.float64).smallest_subnormal
        f = trend(fixture([u, 2*u, 3*u, 4*u, 5*u]), **PARAMS)
        np.testing.assert_array_equal(f.rsi.iloc[2:], [100., 100., 100.])
        np.testing.assert_array_equal(f.efficiency_ratio.iloc[2:], [1., 1., 1.])
        normal = trend(fixture([1., 2., 3., 4., 5.]), **PARAMS)
        np.testing.assert_array_equal(f.iloc[:, 5:], normal.iloc[:, 5:])
        # The positive SMA gain is u/2, which cannot itself be represented
        # as a nonzero float64; the RSI ratio must still retain it.
        mixed = trend(fixture([u, 2*u, 2*u, u]), **PARAMS)
        np.testing.assert_array_equal(mixed.rsi.iloc[2:], [100., 100/3])

    def test_extreme_constant_series(self):
        for price in (np.finfo(np.float64).smallest_subnormal,
                      np.finfo(np.float64).max):
            with self.subTest(price=price):
                f = trend(fixture([price]*6), **PARAMS)
                np.testing.assert_array_equal(f.ema_fast.iloc[1:], [price]*5)
                np.testing.assert_array_equal(f.ema_slow.iloc[2:], [price]*4)
                np.testing.assert_array_equal(f.macd.iloc[2:], [0.]*4)
                np.testing.assert_array_equal(f.macd_signal.iloc[3:], [0.]*3)
                np.testing.assert_array_equal(f.macd_hist.iloc[3:], [0.]*3)
                np.testing.assert_array_equal(f.rsi.iloc[2:], [50.]*4)
                np.testing.assert_array_equal(f.roc.iloc[2:], [0.]*4)
                np.testing.assert_array_equal(f.efficiency_ratio.iloc[2:], [0.]*4)

    def test_extreme_prefix_invariance_and_oversized_period(self):
        d = fixture([1e-300, 2e-300, 1e-100, 2e-100, 1e100, 2e100])
        params = dict(PARAMS, roc_period=1)
        f = trend(d, **params)
        for n in range(len(d)+1):
            pd.testing.assert_frame_equal(f.iloc[:n], trend(d.iloc[:n], **params))
        huge = trend(d, **dict(params, slow=10**400, signal=10**400,
                               rsi_period=10**400, efficiency_period=10**400))
        self.assertTrue(huge[['ema_slow','macd','macd_signal','macd_hist',
                              'rsi','efficiency_ratio']].isna().all().all())
