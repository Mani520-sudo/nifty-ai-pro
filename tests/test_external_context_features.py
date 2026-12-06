"""Synthetic external context availability and revision ordering."""
import unittest

import numpy as np
import pandas as pd

from external_context_features import OUTPUT, external_asof


def times(seconds, unit='ns', zone='UTC'):
    origin = pd.Timestamp('2024-04-09 00:00:00',tz='UTC').as_unit(unit)
    return pd.Series(pd.DatetimeIndex([origin+pd.Timedelta(s,unit='s')
                                       for s in seconds]).as_unit(unit).tz_convert(zone))


def fixture(events, releases, values, unit='ns'):
    return pd.DataFrame({'observation_time':times(events,unit),
                         'available_at':times(releases,unit),'value':values})


class ExternalTests(unittest.TestCase):
    def test_release_revision_and_old_revision(self):
        o = fixture([20,10,10,20,10],[25,12,23,28,30],[20,10,11,21,99])
        f = external_asof(times([11,12,22,23,24,25,28,30]),o,max_age_seconds=100)
        self.assertTrue(pd.isna(f.context_value.iloc[0]))
        self.assertEqual(f.context_value.iloc[1:].tolist(),[10,10,11,11,20,21,21])
        self.assertEqual(f.source_position.iloc[1:].tolist(),[1,1,2,2,0,3,3])
        self.assertEqual(f.observation_age_seconds.iloc[-1],10)
        self.assertEqual(f.release_age_seconds.iloc[-1],2)

    def test_staleness_and_inclusive_edges(self):
        o = fixture([0,30],[5,35],[0,-2])
        f = external_asof(times([4,5,10,11,34,35,40,41]),o,max_age_seconds=10)
        self.assertEqual(f.context_state.tolist(),['not_yet_available','ready','ready',
                         'stale','stale','ready','ready','stale'])
        self.assertTrue(f.iloc[[0,3,4,7],:4].isna().all().all())
        self.assertEqual(f.context_value.iloc[1],0)
        self.assertEqual(f.context_value.iloc[5],-2)
        self.assertEqual(f.observation_age_seconds.iloc[5],5)
        self.assertEqual(f.release_age_seconds.iloc[5],0)
        o = fixture([0],[0],[1])
        d = times([0,0])
        d.iloc[1] += pd.Timedelta(1,unit='ns')
        f = external_asof(d,o,max_age_seconds=0)
        self.assertEqual(f.context_state.tolist(),['ready','stale'])

    def test_tied_release_and_row_order(self):
        o = fixture([0,1,2,1],[4,4,4,5],[0,1,2,10])
        f = external_asof(times([4,5,5]),o,max_age_seconds=100)
        self.assertEqual(f.context_value.tolist(),[2,2,2])
        shuffled = o.iloc[[3,2,0,1]]
        g = external_asof(times([4,5,5]),shuffled,max_age_seconds=100)
        pd.testing.assert_frame_equal(f.drop(columns='source_position'),
                                      g.drop(columns='source_position'))
        self.assertEqual(g.source_position.tolist(),[1,1,1])

    def test_mixed_resolution_and_exact_nanosecond(self):
        o = fixture([0],[1],[7],unit='s')
        d = times([1,1,2],unit='ns',zone='Asia/Kolkata')
        d.iloc[0] -= pd.Timedelta(1,unit='ns')
        f = external_asof(d,o,max_age_seconds=2)
        self.assertEqual(f.context_state.tolist(),['not_yet_available','ready','ready'])
        self.assertEqual(f.release_age_seconds.iloc[1],0)
        d.iloc[2] += pd.Timedelta(1,unit='ns')
        self.assertEqual(external_asof(d,o,max_age_seconds=2).context_state.iloc[-1],'stale')
        o['available_at'] = o.available_at.dt.tz_convert('America/New_York')
        self.assertEqual(external_asof(d,o,max_age_seconds=2).context_state.tolist(),
                         ['not_yet_available','ready','stale'])

    def test_absolute_tick_extremes(self):
        ticks = np.array([-9223372036854775807,9223372036854775807],dtype='int64')
        t = pd.Series(pd.DatetimeIndex(ticks.view('datetime64[ns]')).tz_localize('UTC'))
        o = pd.DataFrame({'observation_time':t.iloc[:1],
                          'available_at':t.iloc[:1],'value':[1]})
        f = external_asof(t,o,max_age_seconds=10**100)
        self.assertEqual(f.context_value.tolist(),[1,1])
        self.assertEqual(f.observation_age_seconds.iloc[-1],(2**64-2)/10**9)
        self.assertEqual(external_asof(t,o,max_age_seconds=0).context_state.tolist(),
                         ['ready','stale'])

    def test_prefix_future_and_alignment(self):
        o = fixture([1,2,2,3],[1,3,4,8],[10,20,21,30])
        d = times(list(range(10)))
        d.index = pd.MultiIndex.from_tuples([('x',i%3) for i in range(len(d))])
        old = o.copy(deep=True)
        before = d.copy(deep=True)
        f = external_asof(d,o,max_age_seconds=3)
        for n in range(len(d)+1):
            pd.testing.assert_frame_equal(f.iloc[:n],external_asof(d.iloc[:n],o,max_age_seconds=3))
        extra = fixture([3],[9],[99])
        g = external_asof(d,pd.concat([o,extra],ignore_index=True),max_age_seconds=3)
        pd.testing.assert_frame_equal(f.iloc[:9],g.iloc[:9])
        changed = o.copy()
        changed.loc[3,'value'] = 999
        pd.testing.assert_frame_equal(f.iloc[:8],external_asof(d,changed,max_age_seconds=3).iloc[:8])
        pd.testing.assert_frame_equal(o,old)
        pd.testing.assert_series_equal(d,before)

    def test_signed_zero_preserved_for_all_float_dtypes(self):
        for dtype in ('float16','float32','float64','Float32','Float64'):
            with self.subTest(dtype=dtype):
                o = fixture([0,0,2],[0,1,2],
                            pd.Series([-0.0,+0.0,-0.0],dtype=dtype))
                self.assertEqual(np.signbit(o.value.to_numpy(dtype='float64')).tolist(),
                                 [True,False,True])
                f = external_asof(times([-1,0,1,2,2,3]),o,max_age_seconds=1)
                self.assertEqual(f.context_state.tolist(),
                                 ['not_yet_available','ready','ready','ready','ready','ready'])
                self.assertEqual(f.context_value.iloc[1:].tolist(),[0.0]*5)
                self.assertEqual(np.signbit(f.context_value.iloc[1:].to_numpy()).tolist(),
                                 [True,False,True,True,True])
                self.assertEqual(f.source_position.iloc[1:].tolist(),[0,1,2,2,2])
                g = external_asof(times([4]),o,max_age_seconds=1)
                self.assertEqual(g.context_state.iloc[0],'stale')
                self.assertTrue(g.iloc[:,:4].isna().all().all())

    def test_validation_and_empty(self):
        o = fixture([1,2],[2,3],[1,2])
        d = times([1,2,3])
        for age in (-1,True,1.5):
            with self.assertRaises(ValueError):
                external_asof(d,o,max_age_seconds=age)
        for bad in (o.assign(value=True),o.assign(value=np.inf),o.assign(value=np.nan),
                    o.assign(available_at=times([0,0])),pd.concat([o,o]),
                    o.drop(columns='value'),o.assign(observation_time=pd.NaT),
                    o.assign(available_at=o.available_at.dt.tz_localize(None))):
            with self.assertRaises(ValueError):
                external_asof(d,bad,max_age_seconds=5)
        with self.assertRaises(ValueError):
            external_asof(d.iloc[::-1],o,max_age_seconds=5)
        e = external_asof(d.iloc[:0],o,max_age_seconds=5)
        self.assertEqual(e.columns.tolist(),list(OUTPUT))
        self.assertEqual(str(e.source_position.dtype),'Int64')
        self.assertTrue(e.empty)
        f = external_asof(d,o.iloc[:0],max_age_seconds=5)
        self.assertEqual(f.context_state.tolist(),['not_yet_available']*3)
        self.assertTrue(f.iloc[:,:4].isna().all().all())
