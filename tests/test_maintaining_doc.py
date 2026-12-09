"""Every agent entry file must point to docs/MAINTAINING.md."""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


class MaintainingDoc(unittest.TestCase):
    def test_entry_files_point_to_rules(self):
        for name in ('AGENTS.md', 'CODEX.md', 'ANTIGRAVITY.md', 'GEMINI.md'):
            self.assertIn('docs/MAINTAINING.md', read(name), name)

    def test_rules_keep_core_safeguards(self):
        text = read('docs', 'MAINTAINING.md')
        for must in ('LOCK:', 'git reset --hard', 'git revert', 'archive/',
                     'tracker_index.csv', 'public_templates'):
            self.assertIn(must, text, must)


if __name__ == '__main__':
    unittest.main()
