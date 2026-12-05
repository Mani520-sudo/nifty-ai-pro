"""Synthetic geometry checks, with no market data or fitting."""
import unittest

import numpy as np
import pandas as pd

from candle_features import geometry

OHLC = ['open', 'high', 'low', 'close']


class CandleGeometryTests(unittest.TestCase):
    def fixture(self):
        return pd.DataFrame([
            [100, 110, 90, 105],
            [105, 110, 90, 100],
            [100, 110, 90, 100],
            [100, 100, 100, 100],
        ], columns=OHLC, index=[4, 4, 2, 8])

    def test_geometry_and_flat_range(self):
        f = geometry(self.fixture())
        np.testing.assert_allclose(f.iloc[:3, :4].to_numpy(dtype=float), [
            [.25, .25, .50, .75],
            [-.25, .25, .50, .50],
            [0., .50, .50, .50],
        ])
        self.assertTrue(f.iloc[3, :4].isna().all())
        self.assertEqual(f.zero_range.tolist(), [False, False, False, True])
        self.assertEqual(f.index.tolist(), [4, 4, 2, 8])
        np.testing.assert_allclose(
            f.signed_body_fraction.iloc[:3].abs()
            + f.upper_wick_fraction.iloc[:3]
            + f.lower_wick_fraction.iloc[:3], 1.)

    def test_scale_and_future_independence(self):
        d = self.fixture()
        before = d.copy(deep=True)
        original = geometry(d)
        pd.testing.assert_frame_equal(original, geometry(d * 2))
        changed = d.copy()
        changed.iloc[-1] = [110, 120, 100, 115]
        pd.testing.assert_frame_equal(original.iloc[:-1], geometry(changed).iloc[:-1])
        pd.testing.assert_frame_equal(d, before)

    def test_invalid_and_empty_input(self):
        for row in ([100, 99, 90, 105], [0, 110, 90, 105],
                    [100, np.inf, 90, 105], [100, 110, 90, np.nan]):
            with self.subTest(row=row), self.assertRaises(ValueError):
                geometry(pd.DataFrame([row], columns=OHLC))
        empty = geometry(self.fixture().iloc[:0])
        self.assertTrue(empty.empty)
        self.assertEqual(empty.dtypes.astype(str).tolist(),
                         ['float64'] * 4 + ['bool'])
        with self.assertRaises(ValueError):
            geometry(self.fixture().drop(columns='open'))
        with self.assertRaises(ValueError):
            geometry(pd.concat([self.fixture(), self.fixture()[['open']]], axis=1))

    def test_nullable_missing_cells_rejected(self):
        for dtype in ('Int64', 'UInt64', 'Float32', 'Float64'):
            complete = self.fixture().astype(dtype)
            pd.testing.assert_frame_equal(geometry(complete), geometry(self.fixture()))
            for column in OHLC:
                bad = complete.copy()
                bad.iloc[1, bad.columns.get_loc(column)] = pd.NA
                with self.subTest(dtype=dtype, column=column):
                    with self.assertRaisesRegex(ValueError, 'missing'):
                        geometry(bad)
                    with self.assertRaisesRegex(ValueError, 'missing'):
                        geometry(bad.iloc[1:2])

    def test_large_integer_precision_and_unsigned_bearish(self):
        b = 2**53
        for dtype in ('int64', 'uint64', 'Int64', 'UInt64'):
            d = pd.DataFrame([[b, b+1, b, b+1],
                              [b+1, b+4, b, b+3],
                              [b+3, b+4, b, b+1]], columns=OHLC, dtype=dtype)
            f = geometry(d)
            with self.subTest(dtype=dtype):
                np.testing.assert_array_equal(f.iloc[:, :4].to_numpy(), [
                    [1., 0., 0., 1.],
                    [.5, .25, .25, .75],
                    [-.5, .25, .25, .25],
                ])
                self.assertFalse(f.zero_range.any())
        u = 2**64 - 1
        f = geometry(pd.DataFrame([[u-1, u, u-2, u-2]], columns=OHLC, dtype='uint64'))
        np.testing.assert_array_equal(f.iloc[0, :4].to_numpy(dtype=float),
                                      [-.5, .5, 0., 0.])

    def test_mixed_float_and_integer_precision(self):
        b = 2**53
        d = pd.DataFrame({'open': [float(b)], 'high': [b+1],
                          'low': [b], 'close': [b+1]})
        f = geometry(d)
        np.testing.assert_array_equal(f.iloc[0, :4].to_numpy(dtype=float),
                                      [1., 0., 0., 1.])
        self.assertFalse(f.zero_range.iloc[0])

    def test_unsupported_dtypes(self):
        for value in (True, np.bool_(True), pd.Timestamp('2024-01-01'),
                      pd.Timedelta(days=1), 1+2j, '100'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                geometry(pd.DataFrame([[value]*4], columns=OHLC))
        for dtype in ('object', 'string', 'boolean', 'category'):
            d = self.fixture().astype(dtype) if dtype != 'boolean' else pd.DataFrame(
                [[True]*4], columns=OHLC, dtype=dtype)
            with self.subTest(dtype=dtype), self.assertRaises(ValueError):
                geometry(d)
        bad = self.fixture().astype({'open': 'object'})
        with self.assertRaises(ValueError):
            geometry(bad)

    def test_multiindex_and_fraction_identities(self):
        d = self.fixture().iloc[:3].copy()
        d.index = pd.MultiIndex.from_tuples([('a', 1), ('a', 1), ('b', 2)])
        f = geometry(d)
        pd.testing.assert_index_equal(f.index, d.index)
        np.testing.assert_allclose(f.signed_body_fraction.abs()
                                   + f.upper_wick_fraction + f.lower_wick_fraction, 1.)
        np.testing.assert_allclose(f.close_position_fraction,
                                   f.lower_wick_fraction + f.signed_body_fraction.clip(lower=0))
