"""Run: python3 .claude/skills/find-gaps/scripts/test_gaps.py"""
import unittest

import gaps as G


def data(people=5, products=2, checked=5, status='no', fix='yes', same_person=False):
    complaints = [{'issue': 'tips-over', 'product': f'P{i % products}', 'person': 'x' if same_person else f'u{i}',
                   'url': f'https://www.{"abc"[i % 2]}.com/{i}', 'date': '', 'summary': ''} for i in range(people)]
    issues = [{'issue': 'tips-over', 'problem': 'It falls over.', 'design_can_fix': fix, 'idea': 'Wider base'}]
    solutions = [{'issue': 'tips-over', 'product': f'S{i}', 'status': status if i == 0 else 'no', 'url': 'https://x.com', 'note': ''}
                 for i in range(checked)]
    return {'complaints.csv': complaints, 'issues.csv': issues, 'solutions.csv': solutions}


class Gaps(unittest.TestCase):
    def test_open_gap_and_too_few_checked(self):
        self.assertEqual(G.find(data())[0][0]['status'], 'OPEN GAP')
        self.assertEqual(G.find(data(checked=4))[0][0]['status'], 'CHECK MORE')

    def test_unknown_does_not_count_as_checked(self):
        self.assertEqual(G.find(data(status='unknown'))[0][0]['products_checked'], 4)

    def test_left_out(self):
        for case, why in ((data(status='solves'), 'already solved by S0'), (data(people=4), 'not shared'),
                          (data(products=1), 'not shared'), (data(same_person=True), 'not shared'), (data(fix='no'), 'design')):
            found, left = G.find(case)
            self.assertEqual(found, [])
            self.assertIn(why, left[0][1])

    def test_partly_solved_stays_with_a_note(self):
        self.assertEqual(G.find(data(status='partly'))[0][0]['partly_solved_by'], ['S0'])

    def test_bad_data_is_refused(self):
        bad = data()
        bad['issues.csv'] = []
        with self.assertRaises(G.GapError):
            G.find(bad)
        bad = data()
        bad['solutions.csv'][0]['url'] = ''
        with self.assertRaises(G.GapError):
            G.find(bad)


if __name__ == '__main__':
    unittest.main()
