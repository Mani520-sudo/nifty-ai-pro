import tempfile, unittest
from pathlib import Path
import numpy as np
import pandas as pd
from research import load, features, splits, run


# Synthetic fixtures only: use the frozen registered calendar, not generic weekdays.
def _duo_regular_fixture_dates(start, count):
    from warehouse_plan import calendar_day, REGULAR, REVIEWED_THROUGH
    days = [d for d in pd.date_range(start, REVIEWED_THROUGH)
            if calendar_day(d.date())['windows'] == REGULAR][:count]
    if len(days) != count:
        raise AssertionError('insufficient registered regular fixture sessions')
    return pd.DatetimeIndex(days)

def fixture():
    # Synthetic random numbers solely to test software. Not market evidence.
    rng=np.random.default_rng(42); rows=[]
    for day in _duo_regular_fixture_dates('2024-01-01',80):
        ts=pd.date_range(str(day.date())+' 09:20',periods=75,freq='5min',tz='Asia/Kolkata')
        c=22000+np.cumsum(rng.normal(0,8,75)); o=np.r_[c[0],c[:-1]]
        rows.extend(zip(ts,o,np.maximum(o,c)+1,np.minimum(o,c)-1,c))
    return pd.DataFrame(rows,columns=['timestamp','open','high','low','close'])
class ResearchTest(unittest.TestCase):
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.csv'; fixture().to_csv(path,index=False); d=load(path)
            f=features(d); a,b,c=splits(f); self.assertLess(a.session.max(),b.session.min()); self.assertLess(b.session.max(),c.session.min())
            self.assertTrue((f.minute+10<=75).all())
            result,preds=run(d); self.assertGreater(len(preds),0); self.assertIn('heldout',result['splits'])
    def test_missing_candle_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'bad.csv'; fixture().drop(index=10).to_csv(path,index=False)
            with self.assertRaises(ValueError): load(path)
    def test_future_price_does_not_change_earlier_features(self):
        d=fixture(); d['session']=d.timestamp.dt.date; f=features(d); d2=d.copy(); d2.loc[20:,'close']*=1.01; g=features(d2)
        cutoff=d.timestamp.iloc[19]; from research import FEATURES
        pd.testing.assert_frame_equal(f.loc[f.timestamp<=cutoff,FEATURES].reset_index(drop=True),g.loc[g.timestamp<=cutoff,FEATURES].reset_index(drop=True))
    def test_intraday_gap_resets_feature_lookbacks(self):
        timestamps = pd.date_range('2024-04-09 09:20', '2024-04-09 10:30',
                                   freq='5min', tz='Asia/Kolkata').delete(3)
        close = np.arange(len(timestamps), dtype=float) + 100
        d = pd.DataFrame(dict(timestamp=timestamps, session=timestamps.date,
                              open=close, high=close+1, low=close-1, close=close))
        d.attrs['minutes'] = 5
        original = features(d, horizon=2)
        self.assertEqual(original.timestamp.iloc[0],
                         pd.Timestamp('2024-04-09 10:10', tz='Asia/Kolkata'))
        self.assertEqual(original.timestamp.iloc[-1],
                         pd.Timestamp('2024-04-09 10:20', tz='Asia/Kolkata'))
        changed = d.copy()
        changed.loc[changed.index[:3], ['open','high','low','close']] *= 2
        from research import FEATURES
        pd.testing.assert_frame_equal(
            original[['timestamp', *FEATURES]].reset_index(drop=True),
            features(changed, horizon=2)[['timestamp', *FEATURES]].reset_index(drop=True))

    def test_opening_features_do_not_label_across_gap(self):
        timestamps = pd.date_range('2024-04-09 09:20', '2024-04-09 09:50',
                                   freq='5min', tz='Asia/Kolkata').delete(3)
        close = np.arange(len(timestamps), dtype=float) + 100
        d = pd.DataFrame(dict(timestamp=timestamps, session=timestamps.date,
                              open=close, high=close+1, low=close-1, close=close))
        d.attrs['minutes'] = 5
        result = features(d, horizon=2, opening=True)
        from warehouse_plan import IST
        expected = pd.DatetimeIndex(['2024-04-09 09:20', '2024-04-09 09:40'],
                                    tz=IST)
        self.assertTrue(pd.DatetimeIndex(result.timestamp).equals(expected))
        np.testing.assert_allclose(result.future_return, [102/100-1, 105/103-1])

if __name__=='__main__': unittest.main()
