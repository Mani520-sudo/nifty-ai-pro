"""Offline regressions for the Phase 2C supervisor findings."""
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from architecture.phase2b_reference import fee_reference
import option_costs
import research
from pilot_sessions import INSTRUMENT
from warehouse_plan import EMBARGO, IST, RIGHTS, SEALED_START, VALIDATION_START, calendar_day
from warehouse_research import check_rows


class Phase2COfflineRepairTests(unittest.TestCase):
    def test_legacy_holiday_placeholders_do_not_count_as_embargo(self):
        days = pd.bdate_range('2023-01-01', periods=80).date
        self.assertEqual(days[63], date(2023, 3, 30))
        self.assertFalse(calendar_day(days[63])['windows'])
        train, validation, heldout = research.splits(pd.DataFrame({'session': days}))
        self.assertLess(train.session.max(), days[48])
        self.assertGreaterEqual(heldout.session.min(), days[64])
        for left, right in ((train, validation), (validation, heldout)):
            end, start = left.session.max(), right.session.min()
            with self.subTest(end=end, start=start):
                self.assertTrue(calendar_day(end)['windows'])
                self.assertTrue(calendar_day(start)['windows'])
                gap = [day for day in days if end < day < start]
                self.assertEqual(len(gap), 1)
                self.assertTrue(calendar_day(gap[0])['windows'])

    def test_fixed_edges_reserve_real_sessions_without_observed_rows(self):
        first, last = sorted(EMBARGO)
        self.assertTrue(calendar_day(first)['windows'])
        self.assertTrue(calendar_day(last)['windows'])
        self.assertGreaterEqual(first, VALIDATION_START)
        self.assertLess(last, SEALED_START)
        self.assertLess(first, last)
        self.assertTrue(all(not calendar_day(day.date())['windows'] for day in
                            pd.date_range(VALIDATION_START, first - timedelta(days=1))))
        self.assertTrue(all(not calendar_day(day.date())['windows'] for day in
                            pd.date_range(last + timedelta(days=1), SEALED_START - timedelta(days=1))))

    def test_registered_zero_window_closures_and_reopened_weekend(self):
        # Deliberately inject a synthetic close on closed dates, without opening
        # any catalog or touching an evaluator-held store.
        for day, close, eligible in (
            ('2023-03-30', '09:20', False),  # Annual weekday closure
            ('2024-05-20', '09:20', False),  # Exception closure
            ('2024-03-02', '11:35', True),   # Reopened Saturday, second window
            ('2024-03-02', '11:30', False),  # Window opening, not a bar close
        ):
            with self.subTest(day=day, close=close):
                rows = self.rows(day, close)
                if eligible:
                    check_rows(rows, 5, False, full_grid=False)
                else:
                    with self.assertRaises(ValueError):
                        check_rows(rows, 5, False, full_grid=False)

    @staticmethod
    def rows(day, close):
        return pd.DataFrame(dict(
            timestamp=[pd.Timestamp(f'{day} {close}', tz=IST)], session=day,
            split='development', minutes=5, quality_status='accepted',
            snapshot_sha256='a' * 64, source='upstox', instrument=INSTRUMENT,
            rights_id=RIGHTS['upstox']['id'], received_utc='2025-01-01T00:00:00Z',
            inputs_received_utc='2025-01-01T00:00:00Z'))

    def test_interval_metadata_rejects_coercion_and_naive_close(self):
        rows = self.rows('2024-04-09', '09:20')
        for minutes in (5.0, '5', True):
            with self.subTest(minutes=minutes), self.assertRaisesRegex(ValueError, 'interval'):
                check_rows(rows.assign(minutes=minutes), 5, False, full_grid=False)
        with self.assertRaisesRegex(ValueError, 'timezone'):
            check_rows(rows.assign(timestamp=rows.timestamp.dt.tz_localize(None)),
                       5, False, full_grid=False)

    def test_partial_warehouse_lineage_does_not_downgrade_to_generic_csv(self):
        bars = pd.DataFrame(dict(
            timestamp=pd.date_range('2024-04-09 09:20', periods=75, freq='5min', tz=IST),
            open=100, high=101, low=99, close=100))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.csv'
            bars.to_csv(path, index=False)
            self.assertEqual(len(research.load(path)), 75)
            for marker in ('rights_id', 'bar_open_utc'):
                with self.subTest(marker=marker):
                    bars.assign(**{marker: 'synthetic'}).to_csv(path, index=False)
                    with self.assertRaisesRegex(ValueError, 'incomplete warehouse input'):
                        research.load(path)

    def test_fee_components_ticks_and_cumulative_risk_against_frozen_reference(self):
        dated = option_costs.SNAPSHOT
        for buy, sell, orders in (('325', '500', (1, 1)), ('490.25', '360.15', (2, 3))):
            with self.subTest(buy=buy, sell=sell):
                actual = option_costs.ordinary_round_trip(
                    buy, sell, as_of=dated, buy_orders=orders[0], sell_orders=orders[1])
                self.assertEqual(asdict(actual), fee_reference.normal_round_trip(buy, sell, *orders))
        for target in ('0', '500'):
            self.assertEqual(option_costs.minimum_exit_tick('5', 65, '0.05', as_of=dated, target=target),
                             fee_reference.minimum_exit_tick('5', 65, '0.05', target))
        for consumed, expected in ((100, 'AFFORDABILITY_ONLY_PASS'), (101, 'REJECT_RISK')):
            reference = fee_reference.affordability(premium='5', lot=65, fee_bound=50,
                                                  consumed=consumed, reserved=25, cash=10000)
            actual = option_costs.screen_one_lot(adverse_entry='5', dated_lot=65, fee_bound=50,
                                                consumed_loss=consumed, reserved_loss=25, free_cash=10000)
            self.assertEqual(actual.status, reference)
            self.assertEqual(actual.status, expected)
