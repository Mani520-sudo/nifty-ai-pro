"""Synthetic regressions for calendar precedence and warehouse CSV detection."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

import research
import warehouse_plan
from warehouse_plan import IST, calendar_day


def bars(days):
    stamps = [stamp for day in days for stamp in
              pd.date_range(f'{day} 09:20', periods=75, freq='5min', tz=IST)]
    return pd.DataFrame(dict(timestamp=stamps, open=100, high=101, low=99, close=100))


class CalendarPrecedenceTests(unittest.TestCase):
    def test_caller_calendar_cannot_open_registered_closures(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bars.csv'
            for day in ('2023-03-07', '2023-03-30', '2024-05-20'):
                with self.subTest(day=day):
                    bars([day]).to_csv(path, index=False)
                    supplied = pd.DataFrame([dict(date=day, open='09:15', close='15:30',
                                                  status='open', source='synthetic')])
                    with self.assertRaisesRegex(ValueError, f'registered closure on {day}'):
                        research.load(path, supplied, day, day)

    def test_unknown_bar_dates_fail_with_and_without_caller_calendar(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bars.csv'
            for day in ('2021-12-31', '2026-12-04'):
                bars([day]).to_csv(path, index=False)
                supplied = pd.DataFrame([dict(date=day, open='09:15', close='15:30',
                                              status='open', source='synthetic')])
                with self.subTest(day=day):
                    with self.assertRaisesRegex(ValueError, 'outside reviewed calendar'):
                        research.load(path)
                    with self.assertRaisesRegex(ValueError, 'outside reviewed calendar'):
                        research.load(path, supplied, day, day)
                    direct = bars([day]).assign(session=date.fromisoformat(day))
                    direct.attrs['exchange_calendar_audited'] = True
                    with self.assertRaisesRegex(ValueError, 'outside reviewed calendar'):
                        research.splits(direct)

    def test_legacy_bar_minimum_and_outputs_count_only_open_sessions(self):
        days = pd.bdate_range('2023-01-01', periods=80).date
        for length in (60, 80):
            frame = bars(days[:length])
            frame['session'] = frame.timestamp.dt.date
            # The retired flag must never override calendar authority, even
            # on a caller-constructed frame.
            frame.attrs['exchange_calendar_audited'] = True
            if length == 60:
                with self.assertRaisesRegex(ValueError, '60 eligible sessions'):
                    research.splits(frame)
                continue
            parts = research.splits(frame)
            appeared = set().union(*(set(part.session) for part in parts))
            self.assertTrue(appeared)
            self.assertTrue(all(calendar_day(day)['windows'] for day in appeared))
            for left, right in zip(parts, parts[1:]):
                self.assertTrue(any(calendar_day(day)['windows'] for day in days
                                    if left.session.max() < day < right.session.min()))

    def test_raw_bar_lineage_columns_cannot_fall_back_to_legacy(self):
        frame = bars(['2024-04-09'])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bars.csv'
            for marker in ('received_utc', 'raw_sha256', 'raw_volume', 'raw_oi'):
                with self.subTest(marker=marker):
                    frame.assign(**{marker: 'synthetic'}).to_csv(path, index=False)
                    with self.assertRaisesRegex(ValueError, 'incomplete warehouse input'):
                        research.load(path)

    def test_validation_edge_search_skips_closed_days_at_both_ends(self):
        closed = {date(2025, 1, 1), date(2025, 12, 31)}

        def schedule(day):
            return {'windows': ()} if day in closed else calendar_day(day)

        with patch.object(warehouse_plan, 'calendar_day', side_effect=schedule):
            self.assertEqual(warehouse_plan.validation_edges(),
                             {date(2025, 1, 2), date(2025, 12, 30)})
