"""Synthetic prior-only channel descriptors."""
import unittest

import numpy as np
import pandas as pd

from level_features import OUTPUT, levels


def fixture(rows, start='2024-04-09 09:16', minutes=1):
    t = pd.date_range(start,periods=len(rows),freq=f'{minutes}min',tz='Asia/Kolkata')
    d = pd.DataFrame(rows,columns=['open','high','low','close'])
    d['timestamp'] = t
    return d


class LevelTests(unittest.TestCase):
    def test_prior_only_and_expiry(self):
        d = fixture([(10,12,8,10),(10,11,9,10),(10,20,7,15),
                     (15,16,14,15),(15,17,13,16)])
        f = levels(d,minutes=1,lookback=2)
        self.assertTrue(f.iloc[:2].isna().all().all())
        self.assertEqual(f.prior_support.tolist()[2:], [8,7,7])
        self.assertEqual(f.prior_resistance.tolist()[2:], [12,20,20])
        self.assertEqual(f.close_state.iloc[2],'above_resistance')
        self.assertAlmostEqual(f.support_distance.iloc[2],7/8)
        self.assertAlmostEqual(f.resistance_distance.iloc[2],-3/12)
        self.assertAlmostEqual(f.channel_position.iloc[2],7/4)
        self.assertTrue(f.support_touched.iloc[2])
        self.assertTrue(f.resistance_touched.iloc[2])
        g = levels(d,minutes=1,lookback=1)
        self.assertEqual(g.prior_resistance.iloc[-1],16)

    def test_states_and_touches(self):
        cases = [(7,7,7,7,'below_support',False,False),
                 (13,13,13,13,'above_resistance',False,False),
                 (8,9,8,8,'at_support',True,False),
                 (12,12,11,12,'at_resistance',False,True),
                 (10,13,7,10,'inside',True,True)]
        for o,h,l,c,state,s,r in cases:
            with self.subTest(state=state):
                f = levels(fixture([(10,12,8,10),(o,h,l,c)]),
                           minutes=1,lookback=1)
                self.assertEqual(f.close_state.iloc[-1],state)
                self.assertEqual(f.support_touched.iloc[-1],s)
                self.assertEqual(f.resistance_touched.iloc[-1],r)
        f = levels(fixture([(10,10,10,10),(10,10,10,10)]),minutes=1,lookback=1)
        self.assertEqual(f.close_state.iloc[-1],'at_both')
        self.assertTrue(pd.isna(f.channel_position.iloc[-1]))
        self.assertTrue(f.support_touched.iloc[-1])
        self.assertTrue(f.resistance_touched.iloc[-1])

    def test_contiguous_gap_date_and_five_minutes(self):
        d = fixture([(10,12,8,10)]*5,minutes=5).drop(index=2)
        f = levels(d,minutes=5,lookback=1)
        self.assertEqual(f.prior_support.notna().tolist(),[False,True,False,True])
        a = fixture([(10,12,8,10)],start='2024-04-09 23:59')
        b = fixture([(10,12,8,10)]*2,start='2024-04-10 00:00')
        f = levels(pd.concat([a,b]),minutes=1,lookback=1)
        self.assertEqual(f.prior_support.notna().tolist(),[False,False,True])

    def test_absolute_date_boundary_resolution_invariance(self):
        cases = ((1,'2262-04-11 18:16',[False,True,True]),
                 (1,'2262-04-11 18:29',[False,False,True]),
                 (5,'2262-04-11 18:10',[False,True,True]),
                 (5,'2262-04-11 18:25',[False,False,True]))
        for minutes,start,expected in cases:
            reference = None
            for unit in ('s','ms','us','ns'):
                t = pd.date_range(start,periods=3,freq=f'{minutes}min',tz='UTC',unit=unit)
                for zone in ('UTC','Asia/Kolkata','America/New_York'):
                    with self.subTest(minutes=minutes,start=start,unit=unit,zone=zone):
                        d = fixture([(2,3,1,2)]*3).assign(timestamp=t.tz_convert(zone))
                        f = levels(d,minutes=minutes,lookback=1)
                        self.assertEqual(f.prior_support.notna().tolist(),expected)
                        if reference is None:
                            reference = f
                        else:
                            pd.testing.assert_frame_equal(f,reference)

    def test_exact_tick_cadence_and_long_gaps(self):
        for minutes in (1,5):
            for start in ('2024-04-09 03:46','2262-04-11 18:30'):
                t = pd.date_range(start,periods=3,freq=f'{minutes}min',tz='UTC',unit='ns')
                t = pd.DatetimeIndex([t[0],t[1]+pd.Timedelta(1,unit='ns'),
                                      t[2]+pd.Timedelta(1,unit='ns')])
                d = fixture([(2,3,1,2)]*3).assign(timestamp=t)
                f = levels(d,minutes=minutes,lookback=1)
                self.assertEqual(f.prior_support.notna().tolist(),[False,False,True])
            t = pd.DatetimeIndex(np.array(['1500-01-01T00:00:00',
                                          '2500-01-01T00:00:00'],
                                         dtype='datetime64[s]')).tz_localize('UTC')
            d = fixture([(2,3,1,2)]*2).assign(timestamp=t)
            self.assertTrue(levels(d,minutes=minutes,lookback=1).isna().all().all())

    def test_exact_large_integer_and_subnormal(self):
        b = 2**53
        d = fixture([(b,b,b,b),(b+1,b+1,b+1,b+1)])
        f = levels(d,minutes=1,lookback=1)
        self.assertEqual(f.close_state.iloc[-1],'above_resistance')
        self.assertEqual(f.support_distance.iloc[-1],2**-53)
        self.assertFalse(f.support_touched.iloc[-1])
        s = np.nextafter(0.,1.)
        f = levels(fixture([(s,s,s,s),(2*s,2*s,2*s,2*s)]),minutes=1,lookback=1)
        self.assertEqual(f.support_distance.iloc[-1],1.)
        self.assertEqual(f.resistance_distance.iloc[-1],-1.)
        m = np.finfo(float).max
        f = levels(fixture([(m,m,m,m),(m,m,m,m)]),minutes=1,lookback=1)
        self.assertEqual(f.close_state.iloc[-1],'at_both')
        with self.assertRaises(ValueError):
            levels(fixture([(s,s,s,s),(m,m,m,m)]),minutes=1,lookback=1)

    def test_prefix_alignment_and_timezone(self):
        d = fixture([(10+i,12+i,8+i,10+i) for i in range(12)])
        d.index = pd.MultiIndex.from_tuples([('a',i%3) for i in range(len(d))])
        before = d.copy(deep=True)
        f = levels(d,minutes=1,lookback=3)
        for n in range(len(d)+1):
            pd.testing.assert_frame_equal(f.iloc[:n],levels(d.iloc[:n],minutes=1,lookback=3))
        future = d.copy()
        future.iloc[7:,:4] *= 2
        pd.testing.assert_frame_equal(f.iloc[:7],levels(future,minutes=1,lookback=3).iloc[:7])
        utc = d.assign(timestamp=d.timestamp.dt.tz_convert('UTC'))
        pd.testing.assert_frame_equal(f,levels(utc,minutes=1,lookback=3))
        pd.testing.assert_frame_equal(d,before)

    def test_invalid_empty_and_huge_period(self):
        d = fixture([(10,12,8,10)]*3)
        for minutes,lookback in ((True,1),(3,1),(1,True),(1,0),(1,1.5)):
            with self.assertRaises(ValueError):
                levels(d,minutes=minutes,lookback=lookback)
        for bad in (d.iloc[::-1],pd.concat([d,d.iloc[-1:]]),
                    d.assign(timestamp=pd.NaT),
                    d.assign(timestamp=d.timestamp.dt.tz_localize(None)),
                    d.assign(high=0),d.assign(close=True),d.assign(close=np.nan),
                    d.drop(columns='low')):
            with self.assertRaises(ValueError):
                levels(bad,minutes=1,lookback=1)
        f = levels(d,minutes=1,lookback=10**400)
        self.assertTrue(f.isna().all().all())
        e = levels(d.iloc[:0],minutes=1,lookback=1)
        self.assertEqual(e.columns.tolist(),list(OUTPUT))
        self.assertEqual(str(e.support_touched.dtype),'boolean')
        self.assertEqual(str(e.close_state.dtype),'string')
        self.assertTrue(e.empty)
