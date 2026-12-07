import json
import random
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from hashlib import sha256
from retrospective_launcher import (READER_FILES,FIXED_COUNTS,FALSE_FIELDS,COUNT_FIELDS,
    verify_bundle,validate_report,_bounded_fixture_command,launch_original)


def report():
    d=dict(FIXED_COUNTS,**{k:0 for k in COUNT_FIELDS},**{k:False for k in FALSE_FIELDS})
    d.update(reference_children=20,scheduled_sessions=703,complete_consistent_sessions=703,
             scheduled_1m=262140,scheduled_5m=52428,observed_1m=262140,observed_5m=52428,
             compared_5m=52428,evidence_class='LOCAL_CHECKS_NOT_INDEPENDENT')
    return d


def enc(x): return json.dumps(x).encode('ascii')


class LauncherTests(unittest.TestCase):
    def test_disabled_before_io(self):
        with patch('retrospective_launcher.subprocess.Popen',side_effect=AssertionError('launched')):
            with self.assertRaises(PermissionError): launch_original()
    def test_valid_report(self): self.assertEqual(validate_report(enc(report())),report())
    def test_extra_fields_and_duplicate_keys(self):
        d=report(); d['prices']=[100]
        with self.assertRaisesRegex(ValueError,'schema'): validate_report(enc(d))
        with self.assertRaisesRegex(ValueError,'duplicate'): validate_report(enc(report())[:-1]+b',"verified_receipts":68}')
    def test_boolean_and_false_claim(self):
        for k,v in [('reference_children',True),('real_training_authorized',True),('historical_release_authenticated',0)]:
            d=report(); d[k]=v
            with self.assertRaises(ValueError): validate_report(enc(d))
    def test_denominator_and_reconciliation(self):
        for k,v in [('full_scheduled_sessions',744),('missing_1m',1),('complete_consistent_sessions',702),('different_5m',1),('compared_5m',52429)]:
            d=report(); d[k]=v
            with self.assertRaises(ValueError): validate_report(enc(d))
    def test_complete_sessions_require_all_comparisons(self):
        d=report(); d['compared_5m']=703
        with self.assertRaisesRegex(ValueError,'complete session count'): validate_report(enc(d))
    def test_complete_sessions_cannot_have_missing_slots(self):
        for n in (1,5):
            with self.subTest(resolution=n):
                d=report(); d[f'missing_{n}m']=1; d[f'observed_{n}m']-=1
                with self.assertRaisesRegex(ValueError,'complete session count'): validate_report(enc(d))
    def test_complete_sessions_allow_rollup_disagreements(self):
        d=report(); d.update(complete_consistent_sessions=702,rollup_disagreement_sessions=1,different_5m=1)
        self.assertEqual(validate_report(enc(d)),d)
    def test_complete_sessions_allow_closed_day_candles(self):
        d=report(); d.update(closed_days_with_candles=1,unexpected_1m=1,observed_1m=262141)
        self.assertEqual(validate_report(enc(d)),d)
    def test_incomplete_session_allows_missing_and_fewer_comparisons(self):
        d=report(); d.update(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                             missing_1m=1,observed_1m=262139,compared_5m=52353)
        self.assertEqual(validate_report(enc(d)),d)
    def test_r4_impossible_aggregate_reports(self):
        cases=[
            dict(closed_days_with_candles=1),
            dict(unexpected_1m=1,observed_1m=262141),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,compared_5m=52353),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 missing_1m=1,observed_1m=262139),
            dict(complete_consistent_sessions=0,incomplete_or_unexpected_sessions=703,
                 missing_5m=703,observed_5m=51725,compared_5m=1),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 missing_5m=2,observed_5m=52426,compared_5m=52427),
            dict(complete_consistent_sessions=702,rollup_disagreement_sessions=1,different_5m=52428),
        ]
        for children in (15,20):
            for change in cases:
                with self.subTest(children=children,change=change):
                    d=report(); d.update(reference_children=children,**change)
                    with self.assertRaises(ValueError): validate_report(enc(d))

    def test_aggregate_capacity_boundaries(self):
        cases=[
            # One unexpected candle cannot explain two affected dates.
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 closed_days_with_candles=1,unexpected_1m=1,observed_1m=262141,compared_5m=52427),
            # Closed dates require unexpected candles, not missing slots.
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 closed_days_with_candles=1,missing_1m=2,observed_1m=262138,compared_5m=52427),
            # Five observed scheduled minutes are needed per comparison.
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 missing_1m=6,observed_1m=262134,compared_5m=52427),
            # The daily grid cannot contain 288 five-minute slots.
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 missing_1m=1,observed_1m=262139,compared_5m=52140),
            dict(complete_consistent_sessions=1,incomplete_or_unexpected_sessions=702,
                 missing_5m=702,observed_5m=51726,compared_5m=288),
            dict(complete_consistent_sessions=702,rollup_disagreement_sessions=1,different_5m=288),
            # One affected day is in only one bounded monthly response.
            dict(closed_days_with_candles=1,unexpected_5m=12001,observed_5m=64429),
            # Unique whole-second timestamps on a single closed day.
            dict(closed_days_with_candles=1,unexpected_5m=86401,observed_5m=138829),
        ]
        for change in cases:
            with self.subTest(change=change):
                d=report(); d.update(change)
                with self.assertRaises(ValueError): validate_report(enc(d))

    def test_valid_aggregate_boundary_controls(self):
        cases=[
            # A short session may contribute just one comparison.
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 missing_1m=5,observed_1m=262135,compared_5m=52427),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 unexpected_1m=1,observed_1m=262141,compared_5m=52427),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 closed_days_with_candles=1,missing_1m=1,observed_1m=262140,
                 unexpected_1m=1,compared_5m=52427),
            dict(complete_consistent_sessions=0,incomplete_or_unexpected_sessions=703,
                 missing_5m=703,observed_5m=51725,compared_5m=0),
            dict(complete_consistent_sessions=0,rollup_disagreement_sessions=703,different_5m=52428),
            dict(complete_consistent_sessions=702,rollup_disagreement_sessions=1,different_5m=287),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 missing_5m=287,observed_5m=52141,compared_5m=52141),
        ]
        for change in cases:
            with self.subTest(change=change):
                d=report(); d.update(change)
                self.assertEqual(validate_report(enc(d)),d)

    def test_generated_session_aggregation(self):
        # Derive aggregates from individual generated dates, independently
        # of the validator. Include short sessions and every outcome category.
        rng=random.Random(20261207)
        slots=[75]*698+[15,15,16,16,16]
        self.assertEqual(sum(slots),52428)
        for _ in range(250):
            d=report()
            for k in ('complete_consistent_sessions','incomplete_or_unexpected_sessions',
                      'rollup_disagreement_sessions','compared_5m','different_5m'):
                d[k]=0
            for nslots in slots:
                kind=rng.randrange(4)
                if kind<2:
                    d['complete_consistent_sessions']+=1
                    d['compared_5m']+=nslots
                elif kind==2:
                    d['rollup_disagreement_sessions']+=1
                    d['compared_5m']+=nslots
                    d['different_5m']+=rng.randint(1,nslots)
                else:
                    d['incomplete_or_unexpected_sessions']+=1
                    m1=rng.randint(0,5*nslots); m5=rng.randint(0,nslots)
                    u1=rng.randrange(4); u5=rng.randrange(4)
                    if not (m1+m5+u1+u5): u1=1
                    d['missing_1m']+=m1; d['missing_5m']+=m5
                    d['unexpected_1m']+=u1; d['unexpected_5m']+=u5
            for _ in range(rng.randrange(20)):
                d['closed_days_with_candles']+=1
                d['unexpected_5m']+=rng.randint(1,4)
            for n in (1,5):
                d[f'observed_{n}m']=d[f'scheduled_{n}m']-d[f'missing_{n}m']+d[f'unexpected_{n}m']
            self.assertEqual(validate_report(enc(d)),d)

    def test_r5_joint_monthly_counterexamples(self):
        cases=[
            dict(closed_days_with_candles=12,unexpected_1m=144000,observed_1m=406140),
            dict(closed_days_with_candles=12,unexpected_5m=144000,observed_5m=196428),
            dict(closed_days_with_candles=30,unexpected_5m=350000,observed_5m=402428),
            dict(complete_consistent_sessions=702,incomplete_or_unexpected_sessions=1,
                 compared_5m=52353,missing_1m=1,unexpected_1m=143626,
                 observed_1m=405765,closed_days_with_candles=11),
        ]
        for children in (15,20):
            for change in cases:
                with self.subTest(children=children,change=change):
                    d=report(); d.update(reference_children=children,**change)
                    with self.assertRaisesRegex(ValueError,'joint monthly capacity'):
                        validate_report(enc(d))

    def test_joint_monthly_capacity_neighbors(self):
        # 22 longest eligible months have 680 dates. With 12 affected
        # months, at least 23 complete sessions must share their capacity.
        for n,days,limit in ((1,11,132000),(5,11,132000),
                             (1,12,143885),(5,12,143977),(5,30,317172)):
            for delta in (0,1):
                # The 11-month saturation control has no invalid +1 case
                # for this guard (the older affected-month cap rejects it).
                d=report(); d['closed_days_with_candles']=days
                d[f'unexpected_{n}m']=limit+delta
                d[f'observed_{n}m']+=limit+delta
                with self.subTest(n=n,days=days,delta=delta):
                    if delta:
                        with self.assertRaises(ValueError): validate_report(enc(d))
                    else:
                        self.assertEqual(validate_report(enc(d)),d)

    def test_joint_monthly_randomized_impossibilities(self):
        rng=random.Random(6051702)
        for _ in range(120):
            n=rng.choice((1,5))
            extras=144000-rng.randrange(115 if n==1 else 23)
            d=report(); d['closed_days_with_candles']=12
            d[f'unexpected_{n}m']=extras; d[f'observed_{n}m']+=extras
            with self.assertRaisesRegex(ValueError,'joint monthly capacity'):
                validate_report(enc(d))
        for _ in range(120):
            k=rng.randint(20,33)
            extras=rng.randint(12000*k+2400*(34-k)-52428+1,
                               min(12000*k,408000-52428))
            d=report(); d.update(closed_days_with_candles=k,unexpected_5m=extras,
                                 observed_5m=52428+extras)
            with self.assertRaisesRegex(ValueError,'joint monthly capacity'):
                validate_report(enc(d))

    def test_joint_monthly_constructive_reports(self):
        from calendar import monthrange
        rng=random.Random(6051701)
        lengths=[monthrange(y,m)[1] for y in (2022,2023,2024)
                 for m in range(1,13) if (y,m) not in {(2022,1),(2024,4)}]
        slots=[75]*698+[15,15,16,16,16]
        for _ in range(250):
            rng.shuffle(slots)
            d=report(); d.update(complete_consistent_sessions=0,compared_5m=0)
            offset=0
            for length in lengths:
                month1=month5=0
                n=min(21,len(slots)-offset)
                for size in slots[offset:offset+n]:
                    if rng.randrange(4):
                        d['compared_5m']+=size
                        month1+=5*size; month5+=size
                        diff=rng.randrange(size+1)
                        d['different_5m']+=diff
                        d['rollup_disagreement_sessions' if diff else 'complete_consistent_sessions']+=1
                    else:
                        d['incomplete_or_unexpected_sessions']+=1
                        m1=rng.randint(1,5*size); m5=rng.randint(0,size)
                        d['missing_1m']+=m1; d['missing_5m']+=m5
                        month1+=5*size-m1; month5+=size-m5
                offset+=n
                for _ in range(length-n):
                    if rng.randrange(6)==0:
                        u1=rng.randint(0,min(500,12000-month1))
                        u5=rng.randint(0,min(500,12000-month5))
                        month1+=u1; month5+=u5
                        d['unexpected_1m']+=u1; d['unexpected_5m']+=u5
                        d['closed_days_with_candles']+=bool(u1+u5)
                self.assertLessEqual(max(month1,month5),12000)
            self.assertEqual(offset,703)
            for n in (1,5):
                d[f'observed_{n}m']=d[f'scheduled_{n}m']-d[f'missing_{n}m']+d[f'unexpected_{n}m']
            self.assertEqual(validate_report(enc(d)),d)

    def test_r6_disagreement_monthly_packing(self):
        for children in (15,20):
            for n,extras in ((1,143885),(5,143977)):
                for different in (50700,50799):
                    d=report()
                    d.update(reference_children=children,closed_days_with_candles=12,
                             complete_consistent_sessions=526,rollup_disagreement_sessions=177,
                             different_5m=different)
                    d[f'unexpected_{n}m']=extras
                    d[f'observed_{n}m']+=extras
                    with self.subTest(children=children,n=n,different=different):
                        with self.assertRaisesRegex(ValueError,'joint monthly capacity'):
                            validate_report(enc(d))
                d=report()
                d.update(reference_children=children,closed_days_with_candles=12,
                         complete_consistent_sessions=527,rollup_disagreement_sessions=176,
                         different_5m=50512)
                d[f'unexpected_{n}m']=extras
                d[f'observed_{n}m']+=extras
                self.assertEqual(validate_report(enc(d)),d)

    def test_disagreement_packing_negative_family(self):
        for n,extras in ((1,143885),(5,143977)):
            for different in range(50640,50800):
                d=report()
                d.update(closed_days_with_candles=12,complete_consistent_sessions=526,
                         rollup_disagreement_sessions=177,different_5m=different)
                d[f'unexpected_{n}m']=extras
                d[f'observed_{n}m']+=extras
                with self.subTest(n=n,different=different):
                    with self.assertRaisesRegex(ValueError,'joint monthly capacity'):
                        validate_report(enc(d))

    def test_whole_session_packing_direct_oracle(self):
        from retrospective_launcher import _packed_slots
        # Direct dynamic programming over all monthly session allocations.
        # The previous row holds an independently calculated maximum.
        previous=[0]+[-10**9]*100
        for months in range(1,12):
            current=[max(previous[n-j]+min(287*j,2400) for j in range(n+1))
                     for n in range(101)]
            for n,want in enumerate(current):
                self.assertEqual(_packed_slots(n,months),want)
            previous=current

    def test_joint_monthly_packing_constructive_helper(self):
        from calendar import monthrange
        from retrospective_launcher import _monthly_capacity_possible
        rng=random.Random(706703)
        lengths=[monthrange(y,m)[1] for y in (2022,2023,2024) for m in range(1,13)
                 if (y,m) not in {(2022,1),(2024,4)}]
        for _ in range(1000):
            affected=complete=compared=rows1=rows5=disagreement=different=0
            for days in lengths:
                row1=row5=0
                for day in range(days):
                    kind=rng.randrange(6)
                    if kind in (0,1): continue
                    if kind==2:
                        u1=rng.randrange(min(1000,12000-row1)+1)
                        u5=rng.randrange(min(1000,12000-row5)+1)
                        if u1+u5:
                            affected+=1; rows1+=u1; rows5+=u5
                            row1+=u1; row5+=u5
                        continue
                    pmax=min(287,(12000-row1)//5,12000-row5)
                    if not pmax: continue
                    p=rng.randint(1,pmax)
                    d=rng.randrange(p+1) if kind==3 else 0
                    complete+=1; compared+=p; disagreement+=bool(d); different+=d
                    row1+=5*p; row5+=p
                self.assertLessEqual(max(row1,row5),12000)
            self.assertTrue(_monthly_capacity_possible(affected,complete,compared,
                                                       rows1,rows5,disagreement,different))

    def test_actual_process_success(self):
        self.assertEqual(_bounded_fixture_command([sys.executable,'-I','-S','-c','print("ok")']),b'ok\n')
    def test_actual_output_overflow(self):
        with self.assertRaisesRegex(ValueError,'output budget'):
            _bounded_fixture_command([sys.executable,'-I','-S','-c','print("x"*1000000)'],cap=100)
    def test_actual_timeout(self):
        start=time.monotonic()
        with self.assertRaisesRegex(ValueError,'wall budget'):
            _bounded_fixture_command([sys.executable,'-I','-S','-c','import time; time.sleep(10)'],seconds=.2)
        self.assertLess(time.monotonic()-start,3)
    def test_eof_then_hang(self):
        with self.assertRaisesRegex(ValueError,'wall budget'):
            _bounded_fixture_command([sys.executable,'-I','-S','-c','import os,time; os.close(1); time.sleep(10)'],seconds=.2)
    def test_nonzero_exit(self):
        with self.assertRaisesRegex(ValueError,'process failed'):
            _bounded_fixture_command([sys.executable,'-I','-S','-c','raise SystemExit(7)'])
    @unittest.skipUnless(os.geteuid()==0,'root-owned trusted fixture ancestors needed')
    def test_bundle_pins_and_files(self):
        with tempfile.TemporaryDirectory(dir='/root') as t:
            root=Path(t); pins={}
            for n in READER_FILES:
                raw=b'# generated fixture\n'; (root/n).write_bytes(raw); pins[n]=sha256(raw).hexdigest()
            verify_bundle(root,pins)
            p=root/next(iter(READER_FILES)); p.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'mismatch'): verify_bundle(root,pins)
            p.write_bytes(raw); p.chmod(0o666)
            with self.assertRaisesRegex(ValueError,'untrusted'): verify_bundle(root,pins)
            p.chmod(0o644); p.unlink(); p.symlink_to('/etc/passwd')
            with self.assertRaises(OSError): verify_bundle(root,pins)
            p.unlink(); p.write_bytes(raw); (root/'extra.py').write_text('')
            with self.assertRaisesRegex(ValueError,'entries'): verify_bundle(root,pins)
    def test_untrusted_ancestor_and_pinset(self):
        with tempfile.TemporaryDirectory() as t:
            pins={n:'0'*64 for n in READER_FILES}
            with self.assertRaisesRegex(ValueError,'ancestor'): verify_bundle(Path(t),pins)
            with self.assertRaisesRegex(ValueError,'pins'): verify_bundle(Path(t),{})

if __name__=='__main__': unittest.main()
