"""Run: python3 .claude/skills/design-product/scripts/test_design.py"""
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check as C
import solid as S

SPEC = {**C.BLANK, 'references': [{'url': 'u', 'evidence': 'e', 'take': 't'}] * 3, 'different_because': 'Made up for this test only',
        'max_size': [40, 40, 40], 'max_grams': 50, 'max_hours': 2, 'print_turn': ['y', 90],
        'measure': [{'name': 'Wall', 'at': [2, 20, 20], 'along': [1, 0, 0], 'is': 'solid', 'min': 3.9, 'max': 4.1}],
        'fits': [{'name': 'Block', 'size': [30, 30, 50], 'at': [20, 35.8, 4], 'tilt': 0, 'grams': 40, 'min_tip_angle': 10}]}
SLICED = lambda *a: {'grams': 20, 'hours': 1, 'supports': False}


def tray(wall=4):
    return S.box(40, 40, 40) - S.box(40 - 2 * wall, 40 - 2 * wall, 40).move(wall, wall, 4)


def folder(part, spec):
    d = tempfile.TemporaryDirectory()
    Path(d.name, 'spec.json').write_text(json.dumps(spec))
    S.save(part, d.name)
    return d


class Design(unittest.TestCase):
    def volume(self, part):
        t = S.mesh(part)
        self.assertEqual(C.closed_and_pieces(t), (True, 1))
        return C.volume(t)

    def test_join_cut_and_overlap_have_exact_volumes(self):
        a, b = S.box(10, 10, 10), S.box(10, 10, 10).move(5, 5, 5)
        self.assertAlmostEqual(self.volume(a + b), 1875, places=2)
        self.assertAlmostEqual(self.volume(a - b), 875, places=2)
        self.assertAlmostEqual(self.volume(a & b), 125, places=2)

    def test_awkward_shapes_stay_closed(self):
        ring = 24 * 25 * math.sin(2 * math.pi / 48)  # area of the 48-sided hole
        self.assertAlmostEqual(self.volume(S.box(30, 30, 8) - S.cylinder(5, 20).move(15, 15, -5)), 7200 - ring * 8, places=1)
        part = S.bar((0, 0), (40, 0), 4, 30) + S.bar((10, 0), (20, 40), 3, 30) + S.cylinder(6, 30).turn('y', 90).move(0, 30, 5)
        self.volume(part - S.cylinder(4, 60).turn('x', 20).move(15, 30, -10))
        self.assertAlmostEqual(self.volume(S.extrude([(0, 0), (30, 0), (30, 10), (10, 10), (10, 30), (0, 30)], 5)), 2500, places=2)

    def test_measures_the_file(self):
        t = S.mesh(tray())
        self.assertEqual(C.measure(t, [2, 20, 20], [1, 0, 0])[0], 'solid')
        kind, gap = C.measure(t, [20, 20, 20], [1, 0, 0])
        self.assertEqual(kind, 'empty')
        self.assertAlmostEqual(gap, 32, places=2)
        self.assertAlmostEqual(C.tip_angles(S.mesh(S.box(20, 20, 20)))['forward'], 45, places=2)

    def test_good_part_passes_and_any_change_needs_a_new_check(self):
        with folder(tray(), SPEC) as d:
            report = C.check(d, slicer=SLICED)
            self.assertEqual([r for r in report['checks'] if not r['ok']], [])
            Path(d, 'report.json').write_text(json.dumps(report))
            self.assertEqual(C.approved(d)['material'], 'PLA')
            S.save(tray(4.05), d)
            with self.assertRaises(C.DesignError):
                C.approved(d)

    def test_wrong_parts_fail_the_right_check(self):
        cases = [(tray(6), {}, 'Wall'), (tray(6), {}, 'Block fits'), (tray() + S.box(5, 5, 5).move(60, 0, 0), {}, 'part.stl is one piece'),
                 (tray(), {'max_size': [30, 40, 40]}, 'Size x'), (tray(), {'max_grams': 10}, 'Weight'),
                 (tray(), {'references': []}, 'References with evidence')]
        for part, change, name in cases:
            with folder(part, {**SPEC, **change}) as d:
                self.assertIn(name, [r['check'] for r in C.check(d, slicer=SLICED)['checks'] if not r['ok']])

    def test_quick_check_never_passes(self):
        with folder(tray(), SPEC) as d:
            self.assertFalse(C.check(d, quick=True)['passed'])


if __name__ == '__main__':
    unittest.main()
