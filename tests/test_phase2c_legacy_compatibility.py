"""Calendar-conforming counterpart to the preserved legacy pipeline fixture."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

import research
from warehouse_plan import IST, calendar_day


class LegacySyntheticCompatibilityTests(unittest.TestCase):
    def test_complete_synthetic_sessions_preserve_legacy_preparation(self):
        sessions = [
            day for day in pd.date_range('2023-01-01', '2023-05-31').date
            if calendar_day(day)['windows']
        ][:80]
        timestamps = [
            stamp for day in sessions for start, end in calendar_day(day)['windows']
            for stamp in pd.date_range(f'{day} {start}', f'{day} {end}', tz=IST,
                                       freq='5min', inclusive='right')
        ]
        frame = pd.DataFrame(dict(timestamp=timestamps, open=100, high=101, low=99, close=100))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            frame.to_csv(path, index=False)
            loaded = research.load(path)
            self.assertEqual(list(loaded.session.unique()), sessions)
            folds = research.splits(research.features(loaded))
        self.assertEqual([part.session.nunique() for part in folds], [47, 15, 16])
        for left, right in zip(folds, folds[1:]):
            gap = [day for day in sessions if left.session.max() < day < right.session.min()]
            self.assertEqual(len(gap), 1)
            self.assertTrue(calendar_day(gap[0])['windows'])
