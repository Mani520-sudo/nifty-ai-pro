"""Regression for actual 14-field chronyc tracking CSV; no daemon or network."""
import subprocess
import unittest
from unittest.mock import patch

from prospective.controls import sync_clock
from prospective.store import SessionStop

# Synthetic values in the documented chronyc tracking column order.
ROW = ('C0000201', 'ntp.example.invalid', '3', '1796300000.0',
       '-0.00025', '0.00011', '0.00020', '12.1', '0.2', '0.05',
       '0.008', '0.001', '64.0', 'Normal')


class ClockTrackingTests(unittest.TestCase):
    def measure(self, row):
        result = subprocess.CompletedProcess([], 0, stdout=','.join(row)+'\n')
        with patch('prospective.controls.subprocess.run', return_value=result):
            return sync_clock()

    def test_real_format_positions_and_units(self):
        value = self.measure(ROW)
        self.assertAlmostEqual(value['offset_ms'], -0.25)
        self.assertAlmostEqual(value['uncertainty_ms'], 5.0)

    def test_invalid_tracking_fails_closed(self):
        cases = [ROW[:-1], ROW+('extra',)]
        for index, value in ((0, '7F7F0101'), (0, '00000000'),
                             (2, '0'), (2, '16'), (4, 'NaN'),
                             (10, '-0.1'), (11, 'inf'),
                             (13, 'Not synchronised')):
            row = list(ROW)
            row[index] = value
            cases.append(row)
        for row in cases:
            with self.subTest(row=row), self.assertRaises(SessionStop):
                self.measure(row)

    def test_missing_or_unresponsive_chrony_fails_closed(self):
        for exc in (FileNotFoundError(), subprocess.TimeoutExpired('chronyc', 3)):
            with self.subTest(exc=type(exc)), patch(
                'prospective.controls.subprocess.run', side_effect=exc
            ), self.assertRaises(SessionStop):
                sync_clock()
