import json
import unittest
from decimal import Decimal, localcontext
from datetime import date, timedelta
from hashlib import sha256
from retrospective_inspection import inspect_fixture_month, _micro, INSTRUMENT


def enc(x): return json.dumps(x,separators=(',',':')).encode()
def digest(x): return sha256(x).hexdigest()
def fixture(one=None,five=None):
    if one is None: one=[[f'2024-05-02T09:{15+i}:00+05:30',100,101,99,100,0,0] for i in range(5)]
    if five is None: five=[['2024-05-02T09:15:00+05:30',100,101,99,100,0,0]]
    a=date(2024,5,1); b=date(2024,5,31)
    jobs={n:(f'upstox_{a}_{b}_{n}',f'https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/{n}/{b}/{a}') for n in (1,5)}
    p=dict(instrument=INSTRUMENT,start='2022-01-01',split_policy=dict(development_end='2024-12-31',inspected=['2022-01-03','2024-04-10'],embargo_sessions=[]),rights={'upstox':{'id':'upstox-private-v1'}},calendar=[dict(date=str(a+timedelta(days=i)),windows=[['09:15','09:20']] if i==1 else []) for i in range(31)],routes=[url for _,url in jobs.values()])
    reg=enc(dict(plan=p)); idx={}; objects={}
    for n,rows in [(1,one),(5,five)]:
        key,url=jobs[n]; raw=enc(dict(status='success',data=dict(candles=rows)))
        r=enc(dict(job=key,url=url,source='upstox',plan=digest(reg),rights='upstox-private-v1',sha256=digest(raw),size=len(raw),received_utc='2026-12-03T00:00:00+00:00'))
        idx[key]=digest(r); objects[f'sealed/receipts/development/{key}.json']=r
        objects[f'sealed/raw/development/upstox/{digest(raw)}']=raw
    return dict(fixture_id='synthetic:month',registration=reg,expected_registration_sha256=digest(reg),year=2024,month=5,receipt_index=idx,objects=objects)


class Tests(unittest.TestCase):
    def test_complete_and_no_prices(self):
        out=inspect_fixture_month(**fixture())
        self.assertEqual((out['complete_consistent_sessions'],out['compared_5m'],out['different_5m']),(1,1,0))
        self.assertFalse(out['real_training_authorized']); self.assertFalse(out['independent_custody_authenticated'])
        self.assertNotIn('bars',out)
    def test_missing(self):
        out=inspect_fixture_month(**fixture(one=[]))
        self.assertEqual((out['missing_1m'],out['incomplete_or_unexpected_sessions'],out['compared_5m']),(5,1,0))
    def test_rollup(self):
        out=inspect_fixture_month(**fixture(five=[['2024-05-02T09:15:00+05:30',100,102,99,100,0]]))
        self.assertEqual((out['different_5m'],out['rollup_disagreement_sessions']),(1,1))
    def test_closed_and_offgrid(self):
        out=inspect_fixture_month(**fixture(one=[['2024-05-01T09:15:00+05:30',100,101,99,100,0],['2024-05-02T09:15:01+05:30',100,101,99,100,0]]))
        self.assertEqual((out['closed_days_with_candles'],out['unexpected_1m']),(1,2))
    def test_scope_before_objects(self):
        for y,m in [(2022,1),(2024,4),(2025,1),(2026,1),(True,1)]:
            f=fixture(); f.update(year=y,month=m,objects=None)
            with self.assertRaisesRegex(ValueError,'scope'): inspect_fixture_month(**f)
    def test_registration_and_receipt_tamper(self):
        f=fixture(); f['registration']+=b' '
        with self.assertRaisesRegex(ValueError,'registration'): inspect_fixture_month(**f)
        f=fixture(); f['receipt_index'][next(iter(f['receipt_index']))]='a'*64
        with self.assertRaisesRegex(ValueError,'receipt index'): inspect_fixture_month(**f)
    def test_raw_tamper(self):
        f=fixture(); k=next(k for k in f['objects'] if '/raw/' in k); f['objects'][k]+=b' '
        with self.assertRaisesRegex(ValueError,'raw payload'): inspect_fixture_month(**f)
    def test_invalid_and_duplicate(self):
        r=['2024-05-02T09:15:00+05:30',100,101,99,100,0]
        for rows in [[r,r],[[r[0],100,99,98,100,0]],[[r[0],True,101,99,100,0]],[[r[0],100,101,99,100,-1]],[['2024-06-01T09:15:00+05:30',100,101,99,100,0]]]:
            with self.assertRaises(ValueError): inspect_fixture_month(**fixture(one=rows))
    def test_decimal_context_and_limits(self):
        with localcontext() as c:
            c.prec=2
            self.assertEqual(_micro(Decimal('999999999999.999999')),999999999999999999)
            self.assertEqual(_micro(Decimal('1.234567000')),1234567)
            for x in [Decimal('1.0000001'),Decimal('1e-99999'),Decimal('1e99999'),Decimal('NaN'),True,'100',0]:
                with self.assertRaises(ValueError): _micro(x)
    def test_private_records_checked_against_actual_bars(self):
        from unittest.mock import patch
        from retrospective_inspection import _date_record
        def changed(d,grids,native):
            row=_date_record(d,grids,native)
            if row[-2]:
                return (*row[:-1],row[-1]+1)
            return row
        with patch('retrospective_inspection._date_record',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'private session evidence'):
                inspect_fixture_month(**fixture())

    def test_private_month_missing_duplicate_and_extra_dates(self):
        from retrospective_inspection import _fold_month_records
        a=date(2024,5,1); b=date(2024,5,31)
        records={a+timedelta(days=i):(0,)*10 for i in range(31)}
        self.assertEqual(_fold_month_records(a,b,records,(0,0))['scheduled_sessions'],0)
        for altered in ({k:v for k,v in records.items() if k!=a},
                        dict(records,extra=(0,)*10)):
            with self.assertRaisesRegex(ValueError,'coverage'):
                _fold_month_records(a,b,altered,(0,0))
        with self.assertRaisesRegex(ValueError,'response count'):
            _fold_month_records(a,b,records,(1,0))

    def test_r7_constructive_month_boundary_and_alteration(self):
        from calendar import monthrange
        from retrospective_inspection import _fold_month_records
        months=sorted((monthrange(y,m)[1],y,m) for y in (2022,2023,2024)
                      for m in range(1,13) if (y,m) not in {(2022,1),(2024,4)})
        # 22 longest months, fully occupied. A 30-day month has nine
        # disagreement sessions: 8*287 + 83 differences and 21 agreements.
        outside=months[-22:]; inside=months[:-22]
        self.assertEqual(sum(n for n,_,_ in outside),680)
        allocation=[]
        for j,(length,y,m) in enumerate(outside):
            sizes=[287]*8+([83] if j==0 else [])
            rows=[(p,p) for p in sizes]+[(1,0)]*(length-len(sizes))
            allocation.append([length,y,m,rows])
        remaining=52428-23-sum(p for _,_,_,rows in allocation for p,_ in rows)
        for _,_,_,rows in allocation:
            free=2400-sum(p for p,_ in rows)
            for i,(p,diff) in enumerate(rows):
                if diff: continue
                add=min(287-p,free,remaining)
                rows[i]=(p+add,0); free-=add; remaining-=add
        self.assertEqual(remaining,0)
        for resolution in (1,5):
            total={}
            for j,(length,y,m) in enumerate(inside):
                n=1 if j==0 else 2
                allocation_inside=[(1,0)]*n
                # One affected closed date fills the remaining response.
                rows={date(y,m,d):(0,)*10 for d in range(1,length+1)}
                for d,(p,diff) in enumerate(allocation_inside,1):
                    rows[date(y,m,d)]=(5*p,5*p,0,0,p,p,0,0,p,diff)
                extra=12000-(5*n if resolution==1 else n)
                rows[date(y,m,n+1)]=(0,extra,0,extra,0,0,0,0,0,0) if resolution==1 else (0,0,0,0,0,extra,0,extra,0,0)
                sizes=(sum(r[1] for r in rows.values()),sum(r[5] for r in rows.values()))
                result=_fold_month_records(date(y,m,1),date(y,m,length),rows,sizes)
                for k,v in result.items(): total[k]=total.get(k,0)+v
            for j,(length,y,m,slots) in enumerate(allocation):
                rows={date(y,m,d):(5*p,5*p,0,0,p,p,0,0,p,diff)
                      for d,(p,diff) in enumerate(slots,1)}
                sizes=(sum(r[1] for r in rows.values()),sum(r[5] for r in rows.values()))
                result=_fold_month_records(date(y,m,1),date(y,m,length),rows,sizes)
                for k,v in result.items(): total[k]=total.get(k,0)+v
                if j==0:
                    # Raising the 83-slot disagreement by one requires one
                    # more slot in an already saturated monthly response.
                    key=date(y,m,9); p=84
                    rows[key]=(5*p,5*p,0,0,p,p,0,0,p,p)
                    with self.assertRaises(ValueError):
                        _fold_month_records(date(y,m,1),date(y,m,length),rows,(sizes[0]+5,sizes[1]+1))
            self.assertEqual((total['scheduled_sessions'],total['compared_5m'],
                              total['different_5m'],total['rollup_disagreement_sessions']),
                             (703,52428,50595,177))
            self.assertEqual(total[f'unexpected_{resolution}m'],143885 if resolution==1 else 143977)

    def test_reverse_order(self):
        rows=[[f'2024-05-02T09:{15+i}:00+05:30',100,101,99,100,0] for i in range(5)]
        self.assertEqual(inspect_fixture_month(**fixture(one=rows)),inspect_fixture_month(**fixture(one=rows[::-1])))
        with self.assertRaisesRegex(ValueError,'unordered'): inspect_fixture_month(**fixture(one=[rows[0],rows[2],rows[1]]))

if __name__=='__main__': unittest.main()
