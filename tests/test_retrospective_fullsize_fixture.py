"""Pure full-size artificial calendar and price generator tests."""
import json
from datetime import date
import unittest
from retrospective_fullsize_fixture import _calendar,_body,EXCLUDED


class FullSizeFixtureTests(unittest.TestCase):
    def test_exact_denominators(self):
        days=_calendar()
        ordinary={d:v for d,v in days.items() if (d.year,d.month) not in EXCLUDED}
        excluded={d:v for d,v in days.items() if (d.year,d.month) in EXCLUDED}
        self.assertEqual((len(ordinary),sum(ordinary.values())),(703,262140))
        self.assertEqual((len(excluded),sum(excluded.values())),(40,15000))
        self.assertTrue(all(v>0 and v%5==0 and v<=375 for v in days.values()))

    def test_native_rollups(self):
        days=[(date(2022,2,1),375),(date(2022,2,2),75)]
        one=json.loads(_body(days,1))['data']['candles']
        five=json.loads(_body(days,5))['data']['candles']
        self.assertEqual((len(one),len(five)),(450,90))
        for i,row in enumerate(five):
            bars=one[i*5:i*5+5]
            self.assertEqual(row[:5],[bars[0][0],bars[0][1],
                max(x[2] for x in bars),min(x[3] for x in bars),bars[-1][4]])


if __name__=='__main__': unittest.main()
