"""Run: python3 .claude/skills/product-pipeline/scripts/test_pipeline.py"""
import argparse
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import pipeline as P
import check

OPTIONS = {'niche': '', 'price': [20, 40], 'max_size': [100, 100, 100], 'max_grams': 30, 'material': 'PLA', 'color': 'black',
           'units': 6, 'max_startup': None, 'profit': 0.01, 'avoid': '', 'gap': 'required', 'stop_after': None}
SPEC = {'max_size': [50, 60, 70], 'max_grams': 25, 'material': 'PLA', 'units_per_order': 6, 'gap_addressed': 'tips-over'}


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.folder = P.start('Card stand', dict(OPTIONS), root / 'runs', date(2026, 12, 21))
        (root / 'research').mkdir()
        (root / 'research/niche.json').write_text('{}')
        for target, value in ((mock.patch.object(P, 'PROJECT', root), None),
                              (mock.patch.object(check, 'approved', lambda d: self.spec), None),
                              (mock.patch.object(check, 'fingerprint', lambda d: 'same'), None)):
            target.start()
            self.addCleanup(target.stop)
        self.spec = dict(SPEC)

    def change(self, **values):
        run = P.read(self.folder / 'run.json')
        options = {k: values.pop(k) for k in list(values) if k in OPTIONS and k != 'gap'}
        run['options'].update(options)
        run.update(values)
        (self.folder / 'run.json').write_text(json.dumps(run))

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(data))

    def ready(self):
        self.change(product='Card stand', research='research', selling_price=29.99, gap='tips-over')
        self.write('gaps/candidates.json', [{'issue': 'tips-over', 'status': 'OPEN GAP'}])
        self.write('design/manufacturer.json', {'design_fingerprint': 'same', 'max_cost': 20.98, 'color': 'black', 'backup': {'supplier': 'B'},
                                                'chosen': {'supplier': 'A', 'delivered': 15, 'price_is': 'an estimate'}})

    def test_stages_come_in_order(self):
        self.assertIn('find-product', P.status(self.folder)[2])
        self.change(product='Card stand', research='research', selling_price=29.99)
        self.assertIn('find-gaps', P.status(self.folder)[2])
        self.ready()
        done, problems, following = P.status(self.folder)
        self.assertEqual((done, problems), (list(P.STAGES), []))
        self.assertIn('Chosen: A', following)

    def test_limits_are_enforced(self):
        self.ready()
        self.change(selling_price=45)
        self.assertIn('outside', P.status(self.folder)[1][0])
        self.change(selling_price=29.99)
        for key, value in (('max_size', [150, 10, 10]), ('max_grams', 40), ('material', 'PETG'), ('units_per_order', 1), ('gap_addressed', '')):
            self.spec = {**SPEC, key: value}
            self.assertNotIn('design', P.status(self.folder)[0], key)

    def test_a_later_change_reopens_the_manufacturer_stage(self):
        self.ready()
        self.change(selling_price=25)
        done, problems, following = P.status(self.folder)
        self.assertNotIn('manufacturer', done)
        self.assertIn('choose.py', following)

    def test_required_gap_and_stopping_early(self):
        self.ready()
        self.write('gaps/candidates.json', [{'issue': 'tips-over', 'status': 'CHECK MORE'}])
        self.assertIn('no open gap', P.status(self.folder)[1][0])
        self.ready()
        self.change(stop_after='design')
        self.assertIn('stopped', P.status(self.folder)[2])

    def test_options_and_no_overwriting(self):
        self.assertEqual(P.max_cost(29.99, 0.01), 20.98)
        self.assertEqual(P.price_range('15-40'), [15, 40])
        for bad in (lambda: P.price_range('40-15'), lambda: P.size('10x10')):
            with self.assertRaises(argparse.ArgumentTypeError):
                bad()
        with self.assertRaises(P.RunError):
            P.start('Card stand', {}, self.folder.parents[1], date(2026, 12, 21))


if __name__ == '__main__':
    unittest.main()
