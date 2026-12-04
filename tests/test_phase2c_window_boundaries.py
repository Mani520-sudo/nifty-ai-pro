"""A supplied schedule must preserve registered segment boundaries."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from quality import expected
import research
from warehouse_plan import IST


class WindowBoundaryTests(unittest.TestCase):
    def test_splitting_a_registered_window_is_rejected_even_with_the_same_grid(self):
        day = '2025-01-02'
        supplied = pd.DataFrame(
            [[day, '09:15', '10:00', 'open', 'synthetic'],
             [day, '10:00', '15:30', 'open', 'synthetic']],
            columns=['date', 'open', 'close', 'status', 'source'])
        closes = pd.date_range(f'{day} 09:20', f'{day} 15:30', freq='5min', tz=IST)
        supplied_grid, _ = expected(supplied, day, day, 5)
        self.assertTrue(closes.equals(supplied_grid.tz_convert(IST)))
        bars = pd.DataFrame(dict(timestamp=closes, open=100, high=101, low=99, close=100))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            bars.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, 'supplied calendar differs'):
                research.load(path, supplied, day, day)
