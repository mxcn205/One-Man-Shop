"""Run: python3 .claude/skills/find-manufacturer/scripts/test_compare.py"""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import compare as C

TODAY = date(2026, 12, 21)
CFG = json.loads((C.SKILL / 'settings.json').read_text())
SPEC = {'name': 'Test', 'units_per_order': 6, 'max_delivered_cost': 20}
GOOD = dict(supplier='A', type='on_demand', min_order_units='1', unbranded='yes', business_verified='yes',
            years_in_business='5', quoted_units='6', goods_cost='8', packing_cost='0', shipping_cost='6',
            duties_cost='0', other_fees='0', monthly_fee='0', cost_proof='quoted', quote_date='2026-12-20',
            on_time_pct='99', on_time_proof='independent', review_rating='4.8', review_count='200',
            review_source='test', production_days='2', transit_days='4', speed_proof='quoted',
            covers_defects='yes', reply_days='1', terms_proof='quoted', sample_status='passed', sample_fit='5',
            sample_finish='4', sample_strength='5', sample_packing='4', source='test', checked_on='2026-12-20')


def run(spec=None, today=TODAY, **kw):
    return C.evaluate(C.parse([{**GOOD, **kw}])[0], C.read_spec({**SPEC, **(spec or {})}), today, CFG)


class Compare(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(sum(CFG['weights'].values()), 100)
        for g in CFG['weights']:
            self.assertAlmostEqual(sum(p['share'] for n, p in CFG['parts'].items() if n.startswith(g + '.')), 1)

    def test_complete_supplier(self):
        r = run()
        self.assertEqual((r['cost'], r['verdict'], r['confidence']), (14, 'READY FOR YOUR APPROVAL', 'high'))
        self.assertAlmostEqual(r['groups']['cost'], 75)
        self.assertAlmostEqual(r['groups']['reliability'], 100)
        self.assertAlmostEqual(r['coverage'], 1)

    def test_quote_for_one_never_stands_in_for_six(self):
        r = run(quoted_units='1', goods_cost='1.86', shipping_cost='6.84')
        self.assertIsNone(r['cost'])
        self.assertEqual(r['verdict'], 'NOT ENOUGH DATA')
        self.assertIn('is for 1, not 6', r['open'][0])

    def test_cost_needs_every_line_and_real_proof(self):
        for kw in ({'duties_cost': ''}, {'cost_proof': 'claimed'}, {'cost_proof': ''}, {'quote_valid_until': '2026-12-20'}):
            r = run(**kw)
            self.assertIsNone(r['cost'], kw)
            self.assertEqual(r['verdict'], 'NOT ENOUGH DATA')

    def test_limit_boundary(self):
        self.assertNotEqual(run(goods_cost='14')['verdict'], 'REJECTED')
        self.assertEqual(run(goods_cost='14.01')['verdict'], 'REJECTED')

    def test_partial_cost_over_limit_is_rejected(self):
        self.assertEqual(run(goods_cost='26.34', shipping_cost='')['verdict'], 'REJECTED')
        self.assertEqual(run(goods_cost='16.72', shipping_cost='')['verdict'], 'NOT ENOUGH DATA')
        self.assertEqual(run(goods_cost='26.34', shipping_cost='', cost_proof='claimed')['verdict'], 'NOT ENOUGH DATA')

    def test_monthly_fee(self):
        self.assertEqual(run({'expected_orders_per_month': 10}, monthly_fee='30')['cost'], 17)
        r = run(monthly_fee='30')
        self.assertEqual(r['cost'], 14)
        self.assertIn('$30.00 a month', r['notes'][0])

    def test_gates(self):
        for kw in ({'min_order_units': '100'}, {'unbranded': 'no'}, {'business_verified': 'no'}, {'sample_status': 'failed'}):
            self.assertEqual(run(**kw)['verdict'], 'REJECTED', kw)
        self.assertNotEqual(run({'must_be_unbranded': False}, unbranded='no')['verdict'], 'REJECTED')
        self.assertNotEqual(run({'largest_minimum_order': 500}, min_order_units='100')['verdict'], 'REJECTED')
        self.assertEqual(run({'max_days': 5})['verdict'], 'REJECTED')

    def test_unknown_gate_blocks_approval_not_scoring(self):
        for kw in ({'min_order_units': ''}, {'unbranded': ''}, {'business_verified': ''}):
            self.assertEqual(run(**kw)['verdict'], 'CONFIRM OPEN ITEMS', kw)

    def test_claims_do_not_score(self):
        r = run(on_time_proof='claimed', speed_proof='claimed', terms_proof='claimed')
        self.assertNotIn('reliability.on_time', r['values'])
        self.assertNotIn('speed', r['groups'])
        self.assertNotIn('terms', r['groups'])
        self.assertNotIn('reliability.on_time', run(on_time_proof='quoted')['values'])
        self.assertNotIn('reliability.rating', run(review_count='2')['values'])

    def test_no_sample_no_approval(self):
        r = run(sample_status='none', sample_fit='', sample_finish='', sample_strength='', sample_packing='')
        self.assertEqual((r['verdict'], r['confidence']), ('WORTH A SAMPLE', 'medium'))

    def test_old_quote_flagged(self):
        self.assertTrue(any('30 days old' in x for x in run(today=date(2027, 2, 1))['open']))

    def test_ranking_and_backup(self):
        results = [run(supplier='Rejected', unbranded='no'), run(supplier='Pricey', goods_cost='12'), run(supplier='Cheap')]
        self.assertEqual([r['supplier']['name'] for r in C.ranking(results)], ['Cheap', 'Pricey', 'Rejected'])
        self.assertIn('at least two', C.report(C.read_spec(SPEC), results[2:], TODAY, CFG))
        self.assertNotIn('at least two', C.report(C.read_spec(SPEC), results, TODAY, CFG))

    def test_thin_evidence_shows_no_score(self):
        r = run(cost_proof='claimed', goods_cost='20', on_time_pct='', review_rating='', years_in_business='', sample_status='')
        self.assertEqual(r['verdict'], 'NOT ENOUGH DATA')
        text = C.report(C.read_spec(SPEC), [r], TODAY, CFG)
        self.assertIn('| $26.00 (estimate) | -$6.00 (estimate) | too early |', text)

    def test_thin_rejected_supplier_shows_no_score(self):
        r = run(goods_cost='36', shipping_cost='', on_time_pct='', review_rating='', years_in_business='',
                production_days='', sample_status='')
        self.assertEqual(r['verdict'], 'REJECTED')
        self.assertIn('| too early |', C.report(C.read_spec(SPEC), [r], TODAY, CFG))

    def test_bad_input(self):
        for kw in ({'supplier': ''}, {'type': 'magic'}, {'cost_proof': 'sure'}, {'sample_fit': '6'}, {'goods_cost': '-1'}):
            with self.assertRaises(C.DataError):
                C.parse([{**GOOD, **kw}])
        with self.assertRaises(C.DataError):
            C.parse([GOOD, GOOD])
        with self.assertRaises(C.DataError):
            C.read_spec({'units_per_order': 6})

    def test_create_and_never_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            spec, rows = C.load(C.create('Card Stand', 6, 20.98, Path(d), TODAY))
            self.assertEqual((spec['units'], spec['limit'], rows), (6, 20.98, []))
            C.report(spec, [], TODAY, CFG)
            with self.assertRaises(C.DataError):
                C.create('Card Stand', 6, 20.98, Path(d), TODAY)


if __name__ == '__main__':
    unittest.main()
