from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from fractions import Fraction
import unittest

from retrospective_features import _calculate, _window_features, NAMES

START = datetime(2024,5,2,3,45,tzinfo=timezone.utc)


def grid(minutes=1,n=8):
    return tuple(START+timedelta(minutes=minutes*i) for i in range(1,n+1))


def bar(c):
    return tuple(map(Decimal,(c,c,c,c)))


def run(g,p,lookback=2,delay=0,end=None):
    return _window_features('2024-05-02','09:15',g,p,morning_open=START,
           morning_end=end or START+timedelta(minutes=75),lookback=lookback,delay=delay)


class FeatureCoreTests(unittest.TestCase):
    def test_exact_oracle(self):
        a=tuple(map(Decimal,('100','104','98','102')))
        b=tuple(map(Decimal,('102','108','101','106')))
        self.assertEqual(_calculate((a,b)),(Fraction(2,51),Fraction(7,102),Fraction(5,7),
            Fraction(2,51),Fraction(2,51),Fraction(1,52),Fraction(-1,54),Fraction(4,49)))
        self.assertEqual(len(NAMES),8)

    def test_flat_and_precision(self):
        with localcontext() as ctx:
            ctx.prec=2
            a=bar('9999999999999999.000000000001')
            b=bar('9999999999999999.000000000002')
            f=_calculate((a,b))
            self.assertIsNone(f[2]); self.assertGreater(f[3],0)
            self.assertEqual(f[3], Fraction(1,9999999999999999000000000001))
            self.assertEqual(_calculate((a,a)),(0,0,None,0,0,0,0,0))

    def test_delay_native_and_denominator(self):
        for m in (1,5):
            g=grid(m); p={t:bar(str(100+i)) for i,t in enumerate(g)}
            for d in (0,1,2):
                rows=run(g,p,delay=d)
                self.assertEqual(len(rows),len(g))
                self.assertEqual([r.status for r in rows],['delay_warmup']*d+['lookback_warmup']+['ready']*(7-d))
                self.assertEqual(rows[d+1].dependencies[-1],g[1].isoformat().replace('+00:00','Z'))

    def test_gap_reset_and_no_stale_anchor(self):
        g=grid();p={t:bar('100') for t in g if t!=g[2]}
        rows=run(g,p)
        self.assertEqual([r.status for r in rows],['lookback_warmup','ready','missing_anchor','missing_history']+['ready']*4)
        self.assertTrue(all(r.values is None for r in rows if r.status!='ready'))
        self.assertEqual(rows[4].dependencies,tuple(t.isoformat().replace('+00:00','Z') for t in g[3:5]))

    def test_future_prefix_invariance(self):
        for m in (1,5):
            g=grid(m)
            for d in (0,1,2):
                for k in range(1,len(g)+1):
                    prefix={t:bar('100') for t in g[:k]}
                    full={**prefix,**{t:bar('999') for t in g[k:]}}
                    self.assertEqual(run(g,prefix,delay=d)[:k],run(g,full,delay=d)[:k])

    def test_morning_and_empty(self):
        g=grid(5,80); rows=run(g,{})
        self.assertEqual(len(rows),15)
        self.assertTrue(all(r.status=='missing_anchor' for r in rows))
        self.assertEqual(run(g[20:],{}),())

    def test_window_isolation(self):
        g=grid(); p={g[0]:bar('100'), g[1]:bar('101')}
        rows=run(g[1:],p)
        self.assertEqual(rows[0].status,'lookback_warmup')
        self.assertEqual(rows[1].status,'missing_anchor')

    def test_strict_settings(self):
        for k in (0,1,76,True,2.0):
            with self.assertRaises(ValueError):run(grid(),{},lookback=k)
        for d in (-1,3,True,1.0):
            with self.assertRaises(ValueError):run(grid(),{},delay=d)

if __name__=='__main__': unittest.main()
