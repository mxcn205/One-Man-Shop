import unittest, csv, json
from datetime import date
from pilot import ROOT, review, num, common, home_cost
day=date(2026,12,16)
cfg={k:num(v) for k,v in json.loads((ROOT/'settings.json').read_text()).items()}
with (ROOT/'example.csv').open() as f:
    sample=next(csv.DictReader(f))
class Checks(unittest.TestCase):
    def case(self,**kw):
        return review([{**sample,**kw}],cfg,day)[-1]
    def test_ceiling(self):
        self.assertTrue(self.case(delivered_quote_usd='12.19').startswith('PASS'))
        self.assertTrue(self.case(delivered_quote_usd='12.20').startswith('HOLD'))
    def test_home(self):
        self.assertEqual(common(num('29.99'),cfg)[-1]-home_cost(cfg),num('7.64'))
    def test_dates(self):
        self.assertIn('ship date',self.case(vendor_ship_date='2026-12-24'))
        self.assertIn('expired',self.case(quote_valid_through='2026-12-15'))
    def test_bad_input(self):
        for k,v in [('sale_usd',''),('delivered_quote_usd','0'),('delivered_quote_usd','NaN'),('ship_by',''),('state','unpaid'),('sku','other'),('packs','2'),('sample_passed','no'),('rights_checked','no')]:
            self.assertTrue(self.case(**{k:v}).startswith('HOLD'))
    def test_dup(self):
        self.assertIn('0 passed',review([sample,sample],cfg,day)[0])
    def test_cap(self):
        self.assertIn('8 passed | 1 held',review([dict(sample,id=str(i)) for i in range(9)],cfg,day)[0])
    def test_skip(self):
        self.assertTrue(self.case(state='submitted').startswith('SKIP'))
if __name__=='__main__': unittest.main()
