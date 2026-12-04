"""Synthetic inputs for the dtype and field-selection regressions."""
import unittest

import pandas as pd

from quality import OHLC, aggregate_five, compare


class ReconciliationTests(unittest.TestCase):
    def test_compare_numeric_text_extra_fields_and_equivalent_offsets(self):
        a = pd.DataFrame({'timestamp':['2024-04-10 09:16:00+05:30'],
                          'open':['99.0'],'high':['101'],'low':['98.95'],'close':['100']})
        b = a.copy()
        b[OHLC] = b[OHLC].astype(float)
        b.timestamp = pd.to_datetime(b.timestamp,utc=True)
        b['volume'] = 0
        b['open_interest'] = 0
        self.assertEqual(compare(a,b),[])
        b['low'] = 98.90
        self.assertEqual(compare(a,b),['2024-04-10 09:16:00+05:30'])

    def test_aggregation_uses_numeric_extrema(self):
        day = '2024-04-10'
        values = ['98','99','100','101','102']
        bars = pd.DataFrame({field:values for field in OHLC})
        bars['timestamp'] = pd.date_range(day+' 09:16',periods=5,freq='min',tz='Asia/Kolkata')
        calendar = pd.DataFrame([dict(date=day,open='09:15',close='09:20',status='open',source='fixture')])
        five = aggregate_five(bars,calendar,day,day)
        self.assertEqual(five[OHLC].iloc[0].tolist(),[98,102,98,102])
