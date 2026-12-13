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

    def test_description_pay_mep_and_industry_blockers(self):
        jobs = [
            {'title': 'Project Manager', 'company': 'M', 'location': 'Pune',
             'description': 'Package 6.19 - 12 LPA. MS Project scheduling.'},
            {'title': 'Project Manager', 'company': 'N', 'location': 'Pune',
             'description': 'Package 15 - 24 LPA. MS Project scheduling and vendor development.'},
            {'title': 'Project Manager MEPF', 'company': 'O', 'location': 'Mumbai',
             'description': 'ELV and fire fighting systems for commercial building.'},
            {'title': 'Project Manager', 'company': 'P', 'location': 'Pune',
             'industry': 'Information Technology and Services',
             'description': ''},
        ]
        out = {x['company']: x for x in screen_jobs.screen(jobs, ['Example City'], min_lpa=18)}
        self.assertLess(out['M']['screen'], 50)
        self.assertTrue(any('pay' in b for b in out['M']['blocked']))
        self.assertGreaterEqual(out['N']['screen'], 50)
        self.assertFalse(out['N']['blocked'])
        self.assertLess(out['O']['screen'], 50)
        self.assertIn('MEP/ELV/interiors', out['O']['blocked'])
        self.assertLess(out['P']['screen'], 50)
        self.assertIn('industry mismatch', out['P']['blocked'])


if __name__ == '__main__':
    unittest.main()
