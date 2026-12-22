"""Run: python3 .claude/skills/find-manufacturer/scripts/test_choose.py"""
import json
import unittest
from datetime import date

import choose as H
from compare import FIELDS, parse, read_spec

CFG = json.loads((H.SKILL / 'settings.json').read_text())
SPEC = read_spec({'units_per_order': 6, 'max_delivered_cost': 20})
TODAY = date(2026, 12, 21)


def supplier(name, cost, **extra):
    row = {**dict.fromkeys(FIELDS, ''), 'supplier': name, 'quoted_units': 6, 'goods_cost': cost, 'packing_cost': 0, 'shipping_cost': 0,
           'duties_cost': 0, 'other_fees': 0, 'cost_proof': 'claimed', **extra}
    return {k: str(v) for k, v in row.items()}


def pick(*rows):
    ranked, out = H.choose(SPEC, parse(rows), TODAY, CFG)
    return [r['supplier'] for r in ranked], dict(out)


class Choose(unittest.TestCase):
    def test_cheapest_wins_and_next_is_backup(self):
        self.assertEqual(pick(supplier('B', 17), supplier('A', 12), supplier('C', 15))[0], ['A', 'C', 'B'])

    def test_near_ties_go_to_the_better_evidence(self):
        known = dict(production_days=2, transit_days=3, speed_proof='quoted')
        self.assertEqual(pick(supplier('A', 12), supplier('B', 12.5, **known))[0], ['B', 'A'])
        self.assertEqual(pick(supplier('A', 12), supplier('B', 13, **known))[0], ['A', 'B'])
        self.assertEqual(pick(supplier('A', 12), supplier('B', 12.5, cost_proof='quoted', quote_date='2026-12-20'))[0], ['B', 'A'])

    def test_unsuitable_suppliers_are_ruled_out_with_a_reason(self):
        names, out = pick(supplier('Dear', 21), supplier('Failed', 5, sample_status='failed'), supplier('Branded', 5, unbranded='no'),
                          supplier('Bulk', 5, min_order_units=100), supplier('Unpriced', ''), supplier('Fine', 19))
        self.assertEqual(names, ['Fine'])
        self.assertEqual(set(out), {'Dear', 'Failed', 'Branded', 'Bulk', 'Unpriced'})


if __name__ == '__main__':
    unittest.main()
