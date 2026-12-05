"""Synthetic checks for experimental shape flags."""
import unittest

import numpy as np
import pandas as pd

from candle_patterns import shapes

PARAMS = dict(doji_max_body=.125, wick_max_body=.25,
              wick_min_dominant=.625, wick_max_opposite=.125,
              marubozu_min_body=.875)
OHLC = ['open', 'high', 'low', 'close']


class CandlePatternTests(unittest.TestCase):
    def fixture(self):
        return pd.DataFrame([
            [107, 108, 100, 108],  # doji and long lower wick at boundaries
            [106, 108, 100, 107],  # long lower wick: body .125, lower .75
            [101, 108, 100, 102],  # long upper wick
            [100, 108, 100, 107],  # bullish marubozu-like at boundary
            [107, 108, 100, 100],  # bearish counterpart
            [100, 100, 100, 100],  # truly flat, ineligible
            [103, 108, 100, 105],  # no shape
            [108, 108, 100, 107],  # same lower-wick geometry, opposite direction
        ], columns=OHLC, index=[4, 4, 2, 8, 0, 1, 7, 9])

    def test_expected_flags(self):
        d = self.fixture()
        f = shapes(d, **PARAMS)
        expected = [
            [True, True, True, False, False],
            [True, True, True, False, False],
            [True, True, False, True, False],
            [True, False, False, False, True],
            [True, False, False, False, True],
            [False, False, False, False, False],
            [True, False, False, False, False],
            [True, True, True, False, False],
        ]
        np.testing.assert_array_equal(f.to_numpy(), expected)
        pd.testing.assert_index_equal(f.index, d.index)
        self.assertTrue(all(dtype == np.dtype(bool) for dtype in f.dtypes))

    def test_thresholds_and_inclusive_boundaries(self):
        d = pd.DataFrame([[105, 108, 100, 107]], columns=OHLC)
        self.assertTrue(shapes(d, **PARAMS).long_lower_wick.iloc[0])
        self.assertFalse(shapes(d, **dict(PARAMS, wick_min_dominant=.75)).long_lower_wick.iloc[0])
        self.assertFalse(shapes(d, **dict(PARAMS, wick_max_opposite=.1)).long_lower_wick.iloc[0])
        self.assertFalse(shapes(d, **dict(PARAMS, wick_max_body=.2)).long_lower_wick.iloc[0])
        for changes in ({'doji_max_body': True}, {'doji_max_body': -1},
                        {'wick_min_dominant': float('nan')},
                        {'marubozu_min_body': float('inf')},
                        {'wick_max_body': '0.25'},
                        {'doji_max_body': .5}, {'marubozu_min_body': .25},
                        {'wick_max_opposite': .625}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                shapes(d, **dict(PARAMS, **changes))
        with self.assertRaises(TypeError):
            shapes(d)

    def test_causal_scale_index_and_immutability(self):
        d = self.fixture()
        d.index = pd.MultiIndex.from_tuples([('x', i) for i in d.index])
        original = d.copy(deep=True)
        f = shapes(d, **PARAMS)
        pd.testing.assert_frame_equal(f, shapes(d * 2, **PARAMS))
        changed = d.copy()
        changed.iloc[-1] = [100, 108, 100, 108]
        pd.testing.assert_frame_equal(f.iloc[:-1], shapes(changed, **PARAMS).iloc[:-1])
        pd.testing.assert_frame_equal(original, d)
        pd.testing.assert_index_equal(f.index, d.index)

    def test_empty_and_invalid(self):
        d = self.fixture()
        f = shapes(d.iloc[:0], **PARAMS)
        self.assertTrue(f.empty)
        self.assertEqual(f.columns.tolist(), shapes(d, **PARAMS).columns.tolist())
        self.assertTrue(all(dtype == np.dtype(bool) for dtype in f.dtypes))
        bad = d.astype('Int64')
        bad.iloc[0, 0] = pd.NA
        with self.assertRaises(ValueError):
            shapes(bad, **PARAMS)
        with self.assertRaises(ValueError):
            shapes(d.astype('object'), **PARAMS)
