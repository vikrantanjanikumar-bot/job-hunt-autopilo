"""Every agent entry file must point to docs/OPERATOR_PLAYBOOK.md."""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


class OperatorPlaybookDoc(unittest.TestCase):
    def test_entry_files_point_to_playbook(self):
        for name in ('AGENTS.md', 'CODEX.md', 'ANTIGRAVITY.md', 'GEMINI.md'):
            self.assertIn('docs/OPERATOR_PLAYBOOK.md', read(name), name)

    def test_playbook_covers_known_failures(self):
        text = read('docs', 'OPERATOR_PLAYBOOK.md')
        for must in ('-X utf8', '--workspace', 'tracker_update_', 'LOCK:',
                     'Upload the résumé first', 'never pick a near option',
                     'review_check.py', 'Foreground tab only'):
            self.assertIn(must, text, must)


if __name__ == '__main__':
    unittest.main()
