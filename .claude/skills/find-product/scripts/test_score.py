"""Run: python3 .claude/skills/find-product/scripts/test_score.py"""
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import score as S

TODAY = date(2026, 12, 16)
CFG = json.loads((S.SKILL / 'settings.json').read_text())


def listing(sample, i, badge='300+', age=800, **kw):
    return {'sample': sample, 'position': str(i), 'asin': f'{sample}{i}', 'brand': f'brand{i}', 'seller': f's{i}',
            'seller_ratings': '50', 'sales_badge': badge, 'reviews': '300', 'brand_store': 'no', 'amazon_seller': 'no',
            'first_available': str(TODAY - timedelta(days=age)), 'status': 'active', 'source': 'test',
            'checked_on': str(TODAY), **kw}


def shelf(top=None, new=None):
    top = top if top is not None else [listing('top', i, age=200 if i > 15 else 800) for i in range(1, 21)]
    new = new if new is not None else [listing('new', i, '100+' if i <= 5 else 'none', 200) for i in range(1, 16)]
    return S.parse_listings(top + new)


def months(values, prices=None, key='ebay_units'):
    end = TODAY.year * 12 + TODAY.month - 1
    return {end - 24 + i: {key: v, 'ebay_avg_price': (prices or [30] * 24)[i]} for i, v in enumerate(values)}


def info(**kw):
    return {'name': 'Test', 'gates': {k: {'status': 'clear'} for k in S.GATES},
            'economics': {'price': 40, 'landed_unit_cost': 10, 'fulfillment_per_order': 6},
            'startup': {'samples': 50, 'minimum_order': 700, 'packaging': 100, 'first_shipment': 150, 'budget': 2000}, **kw}


def run(i=None, rows=None, m=None, **kw):
    return S.evaluate(i or info(), shelf() if rows is None else rows, months([100] * 12 + [115] * 12) if m is None else m,
                      TODAY, CFG, **kw)


class Scoring(unittest.TestCase):
    def test_settings_add_up(self):
        self.assertEqual(sum(CFG['weights'].values()), 100)
        for g in CFG['weights']:
            self.assertAlmostEqual(sum(p['share'] for n, p in CFG['parts'].items() if n.startswith(g + '.')), 1)
        self.assertEqual(set(CFG['parts']), set(S.PART_NAMES))

    def test_points(self):
        p = CFG['parts']
        self.assertAlmostEqual(S.points(0.20, p['trend.last_3_months']), 80)
        self.assertEqual(S.points(9, p['trend.last_3_months']), 100)
        self.assertEqual(S.points(-9, p['trend.last_3_months']), 0)
        self.assertAlmostEqual(S.points(0.52, p['competition.top3_brands']), 40)
        self.assertAlmostEqual(S.points(300, p['demand.median_sales']), 59.8, 1)
        self.assertEqual(S.points(0, p['demand.median_sales']), 0)
        self.assertEqual(S.points(0, p['competition.review_barrier']), 100)

    def test_explained_example_totals_61(self):
        single = {'new_shops.success_rate': 4 / 15, 'new_shops.sales_share': .10, 'demand.median_sales': 300,
                  'demand.total_sales': 9000, 'competition.top3_brands': .52, 'competition.official_share': .20,
                  'competition.review_barrier': 800, 'profit.margin': .30, 'startup.budget_share': .55}
        multi = {'trend.last_3_months': {'e': .20}, 'trend.last_12_months': {'e': .10}, 'trend.acceleration': {'e': .05},
                 'profit.price_change': {'e': -.05}, 'seasonality.peak_share': {'e': .35}}
        out = S.combine(single, multi, CFG)
        self.assertAlmostEqual(out['score'], 60.8, 1)
        self.assertAlmostEqual(out['coverage'], 1)

    def test_badges(self):
        for text, want in [('500+ bought in past month', (500, 599)), ('50+', (50, 99)), ('1K+', (1000, 1999)),
                           ('20K+', (20000, 29999)), ('none', (0, 49)), ('', None), ('0', (0, 49))]:
            self.assertEqual(S.sales_range(text, ''), want, text)
        for bad in ('200+ bought in past week', 'lots'):
            with self.assertRaises(S.DataError):
                S.sales_range(bad, '')


class Niches(unittest.TestCase):
    def test_growing_beats_declining(self):
        up, down = run(m=months([100] * 12 + [130] * 12)), run(m=months([130] * 12 + [100] * 12))
        self.assertGreater(up['low']['groups']['trend'], 60)
        self.assertLess(down['low']['groups']['trend'], 25)
        self.assertGreater(up['low']['score'], down['low']['score'])

    def test_holiday_spike_is_not_growth(self):
        year = [50] * 10 + [400, 400]
        r = run(m=months(year * 2))
        self.assertAlmostEqual(r['multi']['trend.last_3_months']['ebay_units'], 0)
        self.assertLess(r['low']['groups']['seasonality'], 10)
        # December 2024 starts the window, so the two busy months are October and November.
        self.assertIn(S.MONTHS[r['peaks']['ebay_units']], ('September', 'October'))

    def test_dominated(self):
        top = [listing('top', i, '10K+' if i <= 3 else '100+', brand='Giant' if i <= 3 else f'b{i}',
                       brand_store='yes' if i <= 3 else 'no', reviews='20000') for i in range(1, 21)]
        r = run(rows=shelf(top, [listing('new', i, 'none', 200) for i in range(1, 16)]))
        self.assertEqual(r['low']['groups']['competition'], 0)
        self.assertEqual(r['low']['groups']['new_shops'], 0)
        self.assertLess(r['low']['score'], 50)

    def test_new_sample_rules(self):
        new = [listing('new', i, '100+', 30) for i in range(1, 6)] + \
              [listing('new', i, '100+', 200, brand_store='yes') for i in range(6, 11)] + \
              [listing('new', i, 'none', 200) for i in range(11, 20)]
        r = run(rows=shelf(new=new))
        self.assertEqual(r['facts']['entrants'], 9)  # too young and official stores are left out
        self.assertNotIn('new_shops.success_rate', r['values'])
        self.assertEqual(r['confidence'], 'low')

    def test_gates_override_score(self):
        for key in S.GATES:
            r = run(info(gates={**info()['gates'], key: {'status': 'fail'}}))
            self.assertEqual(r['verdict'], 'REJECTED')
        r = run(info(gates={}))
        self.assertNotEqual(r['verdict'], 'REJECTED')
        self.assertEqual(len(r['open']), 3)

    def test_profit_target_boundary(self):
        # $40 less 15% fee, 10% ads, 5% returns leaves $28, so $18 of costs hits the $10 target exactly.
        econ = lambda c: {'price': 40, 'landed_unit_cost': c, 'fulfillment_per_order': 8}
        self.assertNotEqual(run(info(economics=econ(10)))['verdict'], 'REJECTED')
        self.assertEqual(run(info(economics=econ(10.01)))['verdict'], 'REJECTED')

    def test_missing_data_changes_confidence_not_score(self):
        full, part = run(), run(info(startup={}))
        self.assertLess(part['low']['coverage'], full['low']['coverage'])
        self.assertNotIn('startup', part['low']['groups'])
        for g, v in part['low']['groups'].items():
            self.assertAlmostEqual(v, full['low']['groups'][g])
        self.assertEqual(run(rows=[], m={})['verdict'], 'NOT ENOUGH DATA')

    def test_nothing_known(self):
        r = S.evaluate({}, [], {}, TODAY, CFG)
        self.assertEqual(r['verdict'], 'NOT ENOUGH DATA')
        S.report(r, CFG)

    def test_sources_averaged_and_partial_month_ignored(self):
        m = months([100] * 24)
        for i, row in enumerate(m.values()):
            row['google_interest'] = 50 if i < 12 else 65
        m[TODAY.year * 12 + TODAY.month - 1] = {'ebay_units': 1, 'google_interest': 1}
        r = run(m=m)
        self.assertAlmostEqual(r['low']['parts']['trend.last_12_months'], (40 + 100) / 2)

    def test_disagreeing_sources_are_flagged(self):
        m = months([100] * 12 + [80] * 12)
        for i, row in enumerate(m.values()):
            row['google_interest'] = 50 if i < 12 else 65
        self.assertIn('Demand sources disagree on direction', run(m=m)['flags'])
        self.assertNotIn('Demand sources disagree on direction', run()['flags'])

    def test_spike_that_has_ended_is_flagged(self):
        r = run(m=months([10] * 16 + [80, 60] + [10] * 6))
        self.assertAlmostEqual(r['multi']['trend.last_3_months']['ebay_units'], 0)
        self.assertTrue(any('Spike in eBay units: April 2026 was 8x' in f for f in r['flags']))
        self.assertFalse(any('Spike' in f for f in run()['flags']))

    def test_price_war_flag(self):
        r = run(m=months([100] * 24, [30] * 12 + [24] * 12))
        self.assertAlmostEqual(r['multi']['profit.price_change']['ebay_units'], -0.2)
        self.assertTrue(any('price war' in f for f in r['flags']))

    def test_follow_up_lifts_confidence_cap(self):
        self.assertEqual(run()['confidence'], 'medium')
        again = [listing('recheck', i, '100+' if i < 5 else 'none', 400, asin=f'new{i}',
                         status='gone' if i > 10 else 'active') for i in range(1, 16)]
        rows = shelf(new=[listing('new', i, 'none', 200, asin=f'later{i}') for i in range(1, 16)] + again)
        r = run(rows=rows, earlier=[(TODAY - timedelta(days=120), shelf())])
        self.assertEqual((r['survival']['selling'], r['survival']['gone']), (4, 5))
        self.assertEqual(r['confidence'], 'high')
        self.assertIsNone(run(rows=rows, earlier=[(TODAY - timedelta(days=30), shelf())])['survival'])


class Files(unittest.TestCase):
    def test_create_then_load_and_never_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            folder = S.create('Cable Clips!', Path(d), TODAY)
            data, rows, m = S.load(folder)
            self.assertEqual((folder.parent.name, rows, len(m)), ('cable-clips', [], 24))
            self.assertEqual(S.evaluate(data, rows, m, TODAY, CFG)['verdict'], 'NOT ENOUGH DATA')
            with self.assertRaises(S.DataError):
                S.create('Cable Clips!', Path(d), TODAY)

    def test_google_export(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'g.csv'
            f.write_text('Category: All categories\n\nWeek,clips: (United States)\n2026-01-04,40\n2026-01-11,60\n2026-02-01,<1\n')
            self.assertEqual(list(S.parse_google_export(f).values()), [50, 0.5])
            f.write_text('nothing useful\n')
            with self.assertRaises(S.DataError):
                S.parse_google_export(f)

    def test_bad_rows_are_refused(self):
        for bad in ({'brand_store': 'maybe'}, {'reviews': '-5'}, {'first_available': '1/2/26'}, {'asin': ''}):
            with self.assertRaises(S.DataError):
                S.parse_listings([listing('top', 1, **bad)])
        with self.assertRaises(S.DataError):
            S.parse_listings([listing('top', 1), listing('top', 1)])

    def test_examples(self):
        got = {}
        for niche, dated in S.runs(S.SKILL / 'examples').items():
            i, rows, m = S.load(dated[-1][1])
            self.assertTrue(i['fictional'])
            r = S.evaluate(i, rows, m, dated[-1][0], CFG)
            self.assertEqual(r['source_notes'], [])
            got[niche] = r['verdict']
        self.assertEqual(got, {'card-stand': 'REJECTED', 'drawer-dividers': 'LOOK CLOSER', 'steel-water-bottle': 'PASS ON IT'})


if __name__ == '__main__':
    unittest.main()
