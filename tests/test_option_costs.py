"""Synthetic accounting fixtures. No contract, quote, returned profit or fee cap is observed."""
import importlib.util
from datetime import date
from decimal import Decimal as D, localcontext
from fractions import Fraction
from pathlib import Path
import unittest

from option_costs import SNAPSHOT, minimum_exit_tick, ordinary_round_trip, screen_one_lot


def oracle():
    path = Path(__file__).resolve().parents[1]/'architecture/phase2b_reference/fee_reference.py'
    spec = importlib.util.spec_from_file_location('review_oracle', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CostTests(unittest.TestCase):
    def test_itemized_golden(self):
        actual = ordinary_round_trip('5000','5500',as_of=SNAPSHOT)
        self.assertEqual(vars(actual), {k:D(v) for k,v in dict(
            brokerage='40', stt='8.25', exchange='3.67815', sebi='.0105', ipft='.0525',
            stamp='.15', gst='7.873407', total='60.014557', gross='500', net='439.985443').items()})

    def test_independent_rational_and_review_oracle(self):
        ref = oracle()
        for buy,sell in [('5000','5500'),('325','325'),('325','300'),('1.2345','0.99')]:
            for nb,ns in [(1,1),(1,2),(2,3)]:
                with self.subTest(buy=buy,sell=sell,orders=(nb,ns)):
                    f = ordinary_round_trip(buy,sell,as_of=SNAPSHOT,buy_orders=nb,sell_orders=ns)
                    b,s = Fraction(buy),Fraction(sell)
                    # Derived from the published percentage numerators and tax base.
                    exact = ((20*(nb+ns)+(b+s)*Fraction(3563,10_000_000))*Fraction(118,100)
                             + s*Fraction(15,10_000) + b*Fraction(3,100_000))
                    self.assertEqual(Fraction(f.total),exact)
                    self.assertEqual(vars(f),ref.normal_round_trip(buy,sell,nb,ns))

    def test_partial_fills_and_extra_executed_exit(self):
        one=ordinary_round_trip(5000,2000+3500,as_of=SNAPSHOT)
        two=ordinary_round_trip(5000,5500,as_of=SNAPSHOT,sell_orders=2)
        self.assertEqual(two.total-one.total,D('23.60'))

    def test_minimum_tick_neighbors(self):
        for target,expected in [(0,'5.75'),(500,'13.45')]:
            p=minimum_exit_tick('5',65,'.05',as_of=SNAPSHOT,target=target)
            self.assertEqual(p,D(expected))
            self.assertEqual(p,oracle().minimum_exit_tick('5',65,'.05',target))
            self.assertGreaterEqual(ordinary_round_trip(325,p*65,as_of=SNAPSHOT).net,target)
            self.assertLess(ordinary_round_trip(325,(p-D('.05'))*65,as_of=SNAPSHOT).net,target)

    def test_schedule_and_domain(self):
        with self.assertRaises(ValueError):
            ordinary_round_trip(5000,5500,as_of=date(2024,4,10))
        for invalid in (0,-1,True,1.1,'NaN','Infinity','', '1e-12'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ordinary_round_trip('5000',invalid,as_of=SNAPSHOT)
        with self.assertRaises(ValueError):
            ordinary_round_trip(10,12,as_of=SNAPSHOT,sell_orders=False)
        with localcontext() as ctx:
            ctx.prec=4
            self.assertEqual(ordinary_round_trip(5000,5500,as_of=SNAPSHOT).net,D('439.985443'))

    def test_affordability_against_reference(self):
        for premium,bound,loss,reserve,cash,status in [
                ('5',50,0,0,10000,'AFFORDABILITY_ONLY_PASS'),('8',0,0,0,10000,'REJECT_RISK'),
                ('5',50,150,0,10000,'REJECT_RISK'),('5',50,0,126,10000,'REJECT_RISK'),
                ('5',50,125,0,375,'AFFORDABILITY_ONLY_PASS'),('5',50,0,0,'374.99','REJECT_CASH'),
                ('5',None,0,0,10000,'BLOCKED_UNKNOWN_FEE_BOUND')]:
            with self.subTest(status=status):
                r=screen_one_lot(adverse_entry=premium,dated_lot=65,fee_bound=bound,
                                 consumed_loss=loss,reserved_loss=reserve,free_cash=cash)
                self.assertEqual(r.status,status)
                self.assertEqual(r.status,oracle().affordability(premium=premium,lot=65,
                                 fee_bound=bound,consumed=loss,reserved=reserve,cash=cash))

    def test_unknown_and_invalid_risk_inputs(self):
        kw=dict(adverse_entry='5',dated_lot=None,fee_bound=50,consumed_loss=0,reserved_loss=0,free_cash=10000)
        self.assertEqual(screen_one_lot(**kw).status,'BLOCKED_UNKNOWN_LOT')
        for change in [dict(dated_lot=True),dict(dated_lot=1.5),dict(consumed_loss=-1),
                       dict(reserved_loss='NaN'),dict(free_cash=-1)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                screen_one_lot(**(kw | change))
