import datetime as dt
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import alert_import


class ShineAlertImportTest(unittest.TestCase):
    def test_default_query_collects_shine(self):
        self.assertIn('from:shine.com', alert_import.DEFAULT_QUERY.format(days=7))

    def test_job_urls_normalize_and_deduplicate(self):
        path = '/jobs/project-manager/example-engineering/20175608'
        messages = [{'from': 'alerts@shine.com', 'subject': 'New jobs for Project Manager',
                     'html': '<a href="https://www.shine.com' + path + '?src=email">'
                             'Project Manager | Example Engineering | Sample City</a>'
                             '<a href="https://www.shine.com' + path + '">Apply Now</a>'}]
        rows = alert_import.extract_rows_from_messages(messages, dt.date(2026, 12, 12))
        self.assertEqual(1, len(rows))
        self.assertEqual('gmail-alert:shine', rows[0]['site'])
        self.assertEqual('https://www.shine.com' + path, rows[0]['url'])

    def test_rejects_non_jobs_and_lookalike_domains(self):
        for url in ('https://www.shine.com/free-job-alerts',
                    'https://www.shine.com/job-search/project-manager-jobs',
                    'https://www.shine.com/myshine/job-alerts',
                    'https://shine.com.evil.example/jobs/manager/company/123',
                    'https://notshine.com/jobs/manager/company/123'):
            with self.subTest(url=url):
                self.assertEqual(('', ''), alert_import.canonicalize_job_url(url))


if __name__ == '__main__':
    unittest.main()
