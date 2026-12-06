"""Synthetic registered-session aggregation and availability tests."""
import unittest

import numpy as np
import pandas as pd

from multiframe_features import OUTPUT, multiframe

PARAMS = dict(minutes=1,lookback=1,decision_delay_seconds=0)


def fixture(n,start='2024-04-09 09:16',minutes=1,closes=None):
    c = np.arange(100,100+n,dtype='int64') if closes is None else np.asarray(closes)
    t = pd.date_range(start,periods=n,freq=f'{minutes}min',tz='Asia/Kolkata')
    return pd.DataFrame({'timestamp':t,'available_at':t,
                         'open':c,'high':c,'low':c,'close':c})


class MultiframeTests(unittest.TestCase):
    def test_full_bins_alignment_and_trend(self):
        d = fixture(65)
        f = multiframe(d,**PARAMS)
        self.assertTrue(f.m5_bar_close.iloc[:4].isna().all())
        self.assertTrue(f.m15_bar_close.iloc[:14].isna().all())
        self.assertTrue(f.m30_bar_close.iloc[:29].isna().all())
        self.assertEqual(f.m5_bar_close.iloc[4],d.timestamp.iloc[4])
        self.assertEqual(f.m5_bar_close.iloc[8],d.timestamp.iloc[4])
        np.testing.assert_array_equal(f[['m5_open','m5_high','m5_low','m5_close']]
                                      .iloc[4], [100,104,100,104])
        self.assertAlmostEqual(f.m5_net_return.iloc[9],5/104)
        self.assertTrue(f.agreement_state.iloc[:59].isna().all())
        self.assertEqual(f.agreement_state.iloc[59],'all_up')
        self.assertEqual(f.m30_bar_close.iloc[64],d.timestamp.iloc[59])
        self.assertAlmostEqual(f.m30_net_return.iloc[59],30/129)

    def test_native_five_and_no_finer_synthesis(self):
        d = fixture(12,'2024-04-09 09:20',5)
        f = multiframe(d,**dict(PARAMS,minutes=5))
        self.assertTrue(f.filter(regex='^m1_').isna().all().all())
        self.assertEqual(f.m15_close.iloc[2],102)
        self.assertEqual(f.m30_close.iloc[5],105)
        self.assertEqual(f.agreement_state.iloc[-1],'all_up')

    def test_missing_latest_bin_and_lookback(self):
        d = fixture(25).drop(index=6)
        f = multiframe(d,**PARAMS)
        # The 09:25 bin has a missing 09:22 constituent; never reuse 09:20.
        self.assertTrue(f.loc[9:13,'m5_bar_close'].isna().all())
        self.assertEqual(f.loc[14,'m5_close'],114)
        self.assertTrue(pd.isna(f.loc[14,'m5_net_return']))
        self.assertEqual(f.loc[19,'m5_direction'],'up')
        g = multiframe(d,**dict(PARAMS,lookback=2))
        self.assertTrue(pd.isna(g.loc[19,'m5_net_return']))
        self.assertEqual(g.loc[24,'m5_direction'],'up')

    def test_availability_and_late_recovery(self):
        d = fixture(12)
        d.loc[2,'available_at'] = d.loc[6,'timestamp']
        f = multiframe(d,**PARAMS)
        self.assertTrue(f.loc[4:5,'m5_bar_close'].isna().all())
        self.assertEqual(f.loc[6,'m5_close'],104)
        self.assertEqual(f.loc[9,'m5_direction'],'up')
        g = multiframe(d,**dict(PARAMS,decision_delay_seconds=120))
        self.assertEqual(g.loc[4,'m5_close'],104)
        # Even with a long delay, later closing bars are excluded.
        h = multiframe(d,**dict(PARAMS,decision_delay_seconds=3600))
        self.assertTrue(h.m30_close.isna().all())
        self.assertEqual(h.loc[4,'m5_close'],104)

    def test_registered_breaks_special_window_and_tail(self):
        # Registered 2024-03-02 DR session: 09:15–10:00 and 11:30–12:30.
        a = fixture(45,'2024-03-02 09:16')
        b = fixture(60,'2024-03-02 11:31')
        d = pd.concat([a,b],ignore_index=True)
        f = multiframe(d,**PARAMS)
        self.assertEqual(f.m30_bar_close.iloc[44],a.timestamp.iloc[29])
        self.assertTrue(f.iloc[45:74].m30_bar_close.isna().all())
        self.assertTrue(pd.isna(f.m30_net_return.iloc[74]))
        self.assertEqual(f.m30_direction.iloc[-1],'up')
        # Registered evening session uses its own origin.
        e = fixture(30,'2024-11-01 18:01')
        g = multiframe(e,**PARAMS)
        self.assertEqual(g.m30_bar_close.iloc[-1],e.timestamp.iloc[-1])
        # Regular session has 375 minutes; last full 30-minute bin at 15:15.
        r = fixture(375)
        h = multiframe(r,**PARAMS)
        self.assertEqual(h.m30_bar_close.iloc[-1],r.timestamp.iloc[359])

    def test_agreement_conflict_mixed_flat(self):
        f = multiframe(fixture(60,closes=[100]*60),**PARAMS)
        self.assertEqual(f.agreement_state.iloc[-1],'all_flat')
        c = list(range(100,160))
        c[-1] = 158
        f = multiframe(fixture(60,closes=c),**PARAMS)
        self.assertEqual(f.agreement_state.iloc[-1],'mixed')
        c[-1] = 157
        f = multiframe(fixture(60,closes=c),**PARAMS)
        self.assertEqual(f.agreement_state.iloc[-1],'conflict')
        c = list(range(200,140,-1))
        f = multiframe(fixture(60,closes=c),**PARAMS)
        self.assertEqual(f.agreement_state.iloc[-1],'all_down')

    def test_prefix_future_utc_index_and_no_mutation(self):
        d = fixture(65)
        d.index = pd.MultiIndex.from_tuples([('r',i%7) for i in range(len(d))])
        old = d.copy(deep=True)
        f = multiframe(d,**PARAMS)
        for n in (0,1,4,5,14,15,29,30,59,60,65):
            pd.testing.assert_frame_equal(f.iloc[:n],multiframe(d.iloc[:n],**PARAMS))
        future = d.copy()
        future.iloc[60:,2:] *= 2
        pd.testing.assert_frame_equal(f.iloc[:60],multiframe(future,**PARAMS).iloc[:60])
        utc = d.copy()
        for col in ('timestamp','available_at'):
            utc[col] = utc[col].dt.tz_convert('UTC')
        pd.testing.assert_frame_equal(f,multiframe(utc,**PARAMS))
        pd.testing.assert_frame_equal(d,old)

    def test_absolute_cutoff_boundary(self):
        t = pd.Timestamp('2024-04-09 03:46:00', tz='UTC').as_unit('ns')
        d = fixture(1)
        for seconds in (7510717876, 7510717877, 7510737676):
            cutoff = t+pd.Timedelta(seconds=seconds)
            for available, expected in ((t, True), (cutoff, True),
                                        (cutoff+pd.Timedelta(1, unit='ns'), False)):
                for zone in ('UTC', 'Asia/Kolkata'):
                    with self.subTest(seconds=seconds, available=available, zone=zone):
                        frame = d.assign(timestamp=pd.DatetimeIndex([t]).tz_convert(zone),
                                         available_at=pd.DatetimeIndex([available]))
                        result = multiframe(frame, **dict(PARAMS, decision_delay_seconds=seconds))
                        if expected:
                            self.assertEqual(result.m1_close.iloc[0], 100)
                            self.assertEqual(result.m1_bar_close.iloc[0], d.timestamp.iloc[0])
                        else:
                            self.assertTrue(pd.isna(result.m1_close.iloc[0]))
                            self.assertTrue(pd.isna(result.m1_bar_close.iloc[0]))
        with self.assertRaisesRegex(ValueError, 'decision cutoff outside supported range'):
            multiframe(d, **dict(PARAMS, decision_delay_seconds=7510737677))

    def test_precision_invalid_and_empty(self):
        b = 2**53
        f = multiframe(fixture(2,closes=[b,b+1]),**PARAMS)
        self.assertEqual(f.m1_direction.iloc[-1],'up')
        self.assertGreater(f.m1_net_return.iloc[-1],0)
        d = fixture(3)
        for key,value in [('minutes',True),('minutes',3),('lookback',0),
                          ('lookback',False),('decision_delay_seconds',-1),
                          ('decision_delay_seconds',1.0),
                          ('decision_delay_seconds',10**400)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                multiframe(d,**dict(PARAMS,**{key:value}))
        for bad in (d.iloc[::-1],pd.concat([d,d.iloc[-1:]]),
                    d.assign(timestamp=pd.NaT),
                    d.assign(available_at=pd.NaT),
                    d.assign(available_at=d.available_at.dt.tz_localize(None)),
                    d.assign(available_at=d.available_at-pd.Timedelta(seconds=1)),
                    d.drop(columns='high'),d.assign(high=0),d.assign(close=True),
                    fixture(3,'2024-04-09 09:15'),
                    fixture(3,'2024-04-09 09:16:01'),
                    fixture(3,'2024-04-06 09:16'),
                    fixture(3,'2026-08-04 09:16')):
            with self.assertRaises(ValueError):
                multiframe(bad,**PARAMS)
        empty = multiframe(d.iloc[:0],**PARAMS)
        self.assertEqual(empty.columns.tolist(),list(OUTPUT))
        self.assertTrue(empty.empty)
        f = multiframe(d,**dict(PARAMS,lookback=10**400))
        self.assertTrue(f.filter(regex='net_return|direction|agreement').isna().all().all())
