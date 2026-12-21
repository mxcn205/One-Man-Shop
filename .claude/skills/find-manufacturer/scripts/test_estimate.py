"""Run: python3 .claude/skills/find-manufacturer/scripts/test_estimate.py"""
import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import compare as C
import estimate as E

RATES = json.loads((E.SKILL / 'rates.json').read_text())
EACH = {'grams': 12.82, 'hours': 1633 / 3600, 'plates': 1}
SIX = {'grams': 74.5, 'hours': 8684 / 3600, 'plates': 1}


def before_shipping(name, together=SIX, units=6):
    return [round(sum(x[:3]), 2) for x in E.price(RATES['suppliers'][name], EACH, together, units, RATES)]


class Estimate(unittest.TestCase):
    def test_against_real_quotes(self):
        low, high = before_shipping('PrintPort3D')
        self.assertTrue(low <= 10.09 <= high, (low, high))
        self.assertAlmostEqual(before_shipping('Printie')[1], 11.20, delta=0.10)
        self.assertAlmostEqual(before_shipping('Printie', {**SIX, 'grams': 76.9, 'plates': 6})[1], 36, delta=1)

    def test_calibration_shapes(self):
        # Local weights and hours for each shape, compared with real prices for 25 copies.
        mine = {'cube-25': (6.15, .1967), 'plate-100x60x3': (14.53, .2972), 'tray-70x50x25': (20.59, .3925),
                'cylinder-20x80': (9.90, .5022), 'cup-60x70': (36.12, .7917), 'block-80x60x30': (42.72, .6947)}
        real = json.loads((E.SKILL / 'calibration/printport3d.json').read_text())
        rate = RATES['suppliers']['PrintPort3D']

        def ends(shape, units, material='PLA'):
            g, h = mine[shape]
            together = {'grams': g * units, 'hours': h * units, 'plates': 1}
            return [sum(x[:3]) for x in E.price(rate, {'grams': g, 'hours': h, 'plates': 1}, together, units, RATES, material)]
        checks = [(s['shape'], 25, 'PLA', s['price_25']) for s in real['shapes']]
        checks += [('block-80x60x30', 25, m, p) for m, p in real['block_material_price_25'].items()]
        checks.append(('block-80x60x30', 6, 'PLA', real['block_6_copies_price']))
        for shape, units, material, paid in checks:
            low, high = ends(shape, units, material)
            self.assertTrue(low <= paid <= high, (shape, units, material, low, paid, high))
            self.assertLess((high - low) / paid, 0.10)

    def test_complex_part_with_supports(self):
        real = json.loads((E.SKILL / 'calibration/printport3d.json').read_text())['organizer']['prices']
        each = {'grams': 45.44, 'hours': 1.6472, 'plates': 1, 'supports': True}
        for units, paid in ((int(n), p) for n, p in real.items()):
            low, high = [sum(x[:3]) for x in E.price(RATES['suppliers']['PrintPort3D'], each, each, units, RATES)]
            self.assertTrue(low <= paid <= high, (units, low, paid, high))
        for units, paid in ((1, 18), (4, 35)):
            self.assertEqual(sum(E.price(RATES['suppliers']['X3D Studios'], each, each, units, RATES)[1]), paid)

    def test_second_complex_part(self):
        each = {'grams': 52.3, 'hours': 1.8955, 'plates': 1, 'supports': True}
        prices = json.loads((E.SKILL / 'calibration/printport3d.json').read_text())['bracket']['prices']
        for n, paid in prices.items():
            low, high = [sum(x[:3]) for x in E.price(RATES['suppliers']['PrintPort3D'], each, each, int(n), RATES)]
            self.assertTrue(low <= paid <= high, (n, low, paid, high))
        for units, paid in ((1, 19), (4, 33)):
            self.assertEqual(sum(E.price(RATES['suppliers']['X3D Studios'], each, each, units, RATES)[1]), paid)

    def test_slant_formula_against_real_quotes(self):
        quotes = json.loads((E.SKILL / 'calibration/slant3d.json').read_text())['quotes']
        for name, quote in quotes.items():
            path = E.SKILL / f'calibration/{name}.stl'
            path = path if path.exists() else E.SKILL.parents[2] / f'{name}.stl'
            each = {'size': E.measure(path), 'supports': name in ('organizer', 'bracket')}
            goods = E.price(RATES['suppliers']['Slant 3D'], each, each, 1, RATES)[0][0]
            self.assertAlmostEqual(goods, quote['price'], delta=0.02, msg=name)
        self.assertEqual(E.price(RATES['suppliers']['Slant 3D'], each, each, 100, RATES)[0][2], 150)
        bracket = {'size': E.measure(E.SKILL / 'calibration/bracket.stl'), 'supports': True}
        self.assertEqual(E.price(RATES['suppliers']['Slant 3D'], bracket, bracket, 4, RATES)[0][0], 24.73)

    def test_slant_materials_and_colors(self):
        data, rate = json.loads((E.SKILL / 'calibration/slant3d.json').read_text()), RATES['suppliers']['Slant 3D']
        checks = [(s, m, 'black', p) for m, q in data['materials']['quotes'].items() for s, p in q.items()]
        checks += [('block-80x60x30', m, c, p) for m, q in data['block_by_color'].items() for c, p in q.items()]
        self.assertEqual(len(checks), 24 + 26)
        sizes = {s: E.measure(E.SKILL / f'calibration/{s}.stl') for s in {c[0] for c in checks}}
        for shape, material, color, paid in checks:
            each = {'size': sizes[shape], 'supports': shape in ('organizer', 'bracket')}
            goods = E.price(rate, each, each, 1, RATES, material, color)[0][0]
            self.assertAlmostEqual(goods, paid, delta=0.021, msg=(shape, material, color))

    def test_x3d_weights_by_material(self):
        data, r = json.loads((E.SKILL / 'calibration/x3d.json').read_text()), RATES['suppliers']['X3D Studios']
        misses = []
        for shape, weights in data['x3d_grams'].items():
            for m, real in weights.items():
                mine = E.math.ceil(round(data['bambu_studio_grams'][shape][m] * r['material_weight'].get(m, 1), 2))
                self.assertLessEqual(abs(mine - real), 1, (shape, m))
                misses += [(shape, m)] if mine != real else []
        self.assertLessEqual(len(misses), 1, misses)

    def test_printport_instant_price_for_other_materials(self):
        real = json.loads((E.SKILL / 'calibration/printport3d.json').read_text())['bracket_25_copies_instant_price']
        pla, slow = ({'grams': 52.32, 'hours': 1.947, 'plates': 1, 'supports': True},
                     {'grams': 50.32, 'hours': 2.307, 'plates': 1, 'supports': True})
        for m in ('PETG', 'PETG-CF', 'ABS', 'TPU'):
            low, high = [sum(x[:3]) for x in E.price(RATES['suppliers']['PrintPort3D'], slow, slow, 25, RATES, m, pla=pla)]
            self.assertTrue(low <= real[m] <= high, (m, low, real[m], high))

    def test_big_parts_get_no_quantity_discount(self):
        alone = E.price(RATES['suppliers']['PrintPort3D'], EACH, {**SIX, 'plates': 6}, 6, RATES)
        self.assertGreater(sum(alone[0]), sum(E.price(RATES['suppliers']['PrintPort3D'], EACH, SIX, 6, RATES)[0]))

    def test_fees_minimums_and_rounding(self):
        self.assertEqual(before_shipping('X3D Studios'), [14, 14])  # real quote: $9 + $5 fee
        self.assertEqual(before_shipping('PrintPort3D', EACH, 1), [5, 5])

    def test_every_supplier_is_complete(self):
        for name, r in RATES['suppliers'].items():
            self.assertTrue(all(r.get(k) for k in ('order_as', 'url', 'checked_on')) and (r.get('per_gram') or r.get('colors')), name)

    def test_shipping_bands(self):
        self.assertEqual(E.shipping('label', 454, RATES), (4, 7))
        self.assertEqual(E.shipping('label', 455, RATES), (7, 12))
        self.assertIsNone(E.shipping('label', 5000, RATES))

    def test_save_adds_estimates_but_keeps_quotes(self):
        with tempfile.TemporaryDirectory() as d:
            day = date(2026, 12, 21)
            folder = C.create('Stand', 6, 20.98, Path(d), day)
            row = {**dict.fromkeys(C.FIELDS, ''), 'supplier': 'Printie', 'goods_cost': '7.2', 'cost_proof': 'quoted'}
            with (folder / 'suppliers.csv').open('a', newline='') as f:
                csv.DictWriter(f, C.FIELDS).writerow(row)
            prices = {n: E.price(r, EACH, SIX, 6, RATES) for n, r in RATES['suppliers'].items() if n != 'Slant 3D'}
            for _ in range(2):
                done, kept = E.save(folder, prices, RATES, 6, day)
            self.assertEqual((sorted(done), kept), (['PrintPort3D', 'X3D Studios'], ['Printie']))
            rows = {s['name']: s for s in C.load(folder)[1]}
            self.assertEqual((len(rows), rows['Printie']['goods_cost'], rows['X3D Studios']['cost_proof']), (3, 7.2, 'claimed'))
            self.assertEqual(rows['PrintPort3D']['notes'].count('Automatic estimate'), 1)
            with self.assertRaises(C.DataError):
                E.save(folder, prices, RATES, 12, day)


if __name__ == '__main__':
    unittest.main()
