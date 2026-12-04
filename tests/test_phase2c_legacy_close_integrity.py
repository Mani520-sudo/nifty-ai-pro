"""Synthetic regressions for legacy close identity at research entry points."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

import research
from warehouse_plan import IST


class LegacyCloseIntegrityTests(unittest.TestCase):
    def test_split_rejects_multiple_time_labels_for_one_session(self):
        labels = pd.date_range('2024-04-09 09:20', periods=75, freq='5min', tz=IST)
        with self.assertRaises(ValueError):
            research.splits(pd.DataFrame({'session': labels}))

    def test_legacy_csv_rejects_wrong_session_even_with_complete_grid(self):
        timestamp = pd.date_range('2024-04-09 09:20', periods=75, freq='5min', tz=IST)
        frame = pd.DataFrame(dict(timestamp=timestamp, session='2024-04-08',
                                  open=100, high=101, low=99, close=100))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            frame.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, 'session disagrees with local close'):
                research.load(path)
            frame.assign(session='2024-04-09').to_csv(path, index=False)
            self.assertEqual(len(research.load(path)), 75)

    def test_legacy_features_reject_invalid_direct_closes(self):
        cases = (
            ('2023-03-30', '09:20', 'registered closure'),
            ('2024-03-02', '11:30', 'registered close grid'),
            ('2021-12-31', '09:20', 'outside reviewed calendar'),
        )
        for day, time, reason in cases:
            with self.subTest(day=day, time=time):
                stamp = pd.Timestamp(f'{day} {time}', tz=IST)
                frame = pd.DataFrame(dict(timestamp=[stamp], session=stamp.date(),
                                          open=100, high=101, low=99, close=100))
                with self.assertRaisesRegex(ValueError, reason):
                    research.features(frame, opening=True)

    def test_legacy_features_use_ist_even_with_utc_closes(self):
        timestamp = pd.date_range('2024-04-09 09:20', periods=12, freq='5min', tz=IST)
        frame = pd.DataFrame(dict(timestamp=timestamp, session=timestamp.date,
                                  open=100, high=101, low=99, close=100))
        expected = research.features(frame, opening=True)
        self.assertEqual(expected.minute.iloc[0], 5)
        utc_frame = frame.assign(timestamp=timestamp.tz_convert('UTC'))
        pd.testing.assert_frame_equal(research.features(utc_frame, opening=True), expected)
