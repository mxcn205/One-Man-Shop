"""Run: python3 .claude/skills/find-product/scripts/test_analytics.py"""
import unittest
from unittest import mock

import analytics as A
from score import LISTING_FIELDS


class Analytics(unittest.TestCase):
    def test_off_by_default_and_keepa_is_only_a_placeholder(self):
        for provider in (None, 'keepa', 'other'):
            with self.assertRaises(A.NotConnected):
                A.fetch(['B000000000'], provider)

    def test_another_service_can_be_swapped_in(self):
        self.assertLessEqual(set(A.COLUMNS), set(LISTING_FIELDS))
        row = dict.fromkeys(A.COLUMNS, '')
        with mock.patch.dict(A.PROVIDERS, new=lambda asins: [row]):
            self.assertEqual(A.fetch(['B000000000'], 'new'), [row])
        with mock.patch.dict(A.PROVIDERS, new=lambda asins: [{'asin': 'x'}]), self.assertRaises(ValueError):
            A.fetch(['B000000000'], 'new')


if __name__ == '__main__':
    unittest.main()
