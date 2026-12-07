import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import screen_jobs  # noqa: E402


class ScreenJobsTest(unittest.TestCase):
    def test_self_test(self):
        screen_jobs.self_test()

    def test_sorted_and_capped(self):
        jobs = [{'title': 'Clerk', 'company': 'X', 'location': '', 'description': ''},
                {'title': 'Project Manager', 'company': 'Y', 'location': 'Sample City',
                 'description': 'MS Project schedule budget risk vendor manufacturing defence NPI '
                                'EPC 12 years PMO project controls stakeholder'}]
        out = screen_jobs.screen(jobs, ['Sample City'])
        self.assertEqual(out[0]['company'], 'Y')
        self.assertLessEqual(out[0]['screen'], 95)
        self.assertIn('no description', out[1]['notes'])


if __name__ == '__main__':
    unittest.main()
