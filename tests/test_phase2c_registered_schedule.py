"""Offline regressions for registered schedule authority through research entry points."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

import research
from warehouse_plan import IST, calendar_day


def synthetic_bars(timestamps):
    return pd.DataFrame(dict(timestamp=timestamps, open=100, high=101, low=99, close=100))


def regular_grid(day):
    return pd.date_range(f'{day} 09:20', periods=75, freq='5min', tz=IST)


class RegisteredScheduleTests(unittest.TestCase):
    def test_no_calendar_rejects_closed_and_wrong_special_grids(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            for day in ('2023-03-30', '2024-05-20'):
                with self.subTest(day=day):
                    synthetic_bars(regular_grid(day)).to_csv(path, index=False)
                    with self.assertRaisesRegex(ValueError, 'registered closure'):
                        research.load(path)
            for day in ('2022-10-24', '2023-11-12', '2024-03-02', '2024-05-18',
                        '2024-11-01', '2025-10-21', '2026-11-08'):
                with self.subTest(day=day):
                    synthetic_bars(regular_grid(day)).to_csv(path, index=False)
                    with self.assertRaisesRegex(ValueError, 'registered close grid'):
                        research.load(path)

    def test_supplied_calendar_cannot_widen_erase_or_shorten_registered_windows(self):
        day = '2024-03-02'
        columns = ['date', 'open', 'close', 'status', 'source']
        cases = (
            ([day, '09:15', '15:30', 'open', 'synthetic'], regular_grid(day)),
            ([day, '', '', 'closed', 'synthetic'], pd.DatetimeIndex([], tz=IST)),
            ([day, '09:15', '10:00', 'open', 'synthetic'], regular_grid(day)[:9]),
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            for row, stamps in cases:
                with self.subTest(window=row):
                    supplied = pd.DataFrame([row], columns=columns)
                    synthetic_bars(stamps).to_csv(path, index=False)
                    with self.assertRaisesRegex(ValueError, 'supplied calendar differs'):
                        research.load(path, supplied, day, day)

    def test_correct_split_session_grid_works_with_and_without_supplied_calendar(self):
        day = '2024-03-02'
        windows = [('09:15', '10:00'), ('11:30', '12:30')]
        stamps = pd.DatetimeIndex([t for start, end in windows for t in pd.date_range(
            f'{day} {start}', f'{day} {end}', freq='5min', inclusive='right', tz=IST)])
        supplied = pd.DataFrame(
            [[day, start, end, 'open', 'synthetic'] for start, end in windows],
            columns=['date', 'open', 'close', 'status', 'source'])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            synthetic_bars(stamps).to_csv(path, index=False)
            self.assertEqual(len(research.load(path)), 21)
            self.assertEqual(len(research.load(path, supplied, day, day)), 21)

    def test_date_only_labels_cannot_admit_unknown_or_inflate_eligibility(self):
        with self.assertRaisesRegex(ValueError, 'outside reviewed calendar'):
            research.splits(pd.DataFrame({'session': [date(2021, 12, 31)]}))
        days = pd.bdate_range('2023-01-01', periods=80).date
        with self.assertRaisesRegex(ValueError, '60 eligible sessions'):
            research.splits(pd.DataFrame({'session': days[:60]}))
        self.assertTrue(all(calendar_day(d)['windows'] for partition in
                            research.splits(pd.DataFrame({'session': days}))
                            for d in partition.session))

    def test_timestamped_legacy_holdout_excludes_synthetic_probe_rows(self):
        probe = date(2025, 12, 30)
        sessions = [day for day in pd.date_range('2025-08-01', probe).date
                    if calendar_day(day)['windows']]
        timestamps = [pd.Timestamp(f'{day} {calendar_day(day)["windows"][0][0]}', tz=IST)
                      + pd.Timedelta(5, unit='min') for day in sessions]
        frame = synthetic_bars(timestamps)
        frame['session'] = frame.timestamp.dt.date
        _, _, heldout = research.splits(frame)
        self.assertNotIn(probe, set(heldout.session))
        self.assertIn(sessions[-2], set(heldout.session))
