import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import codex_route


class PublicRouting(unittest.TestCase):
    def test_partition(self):
        job = dict(url="https://example.org", description="Private evidence " * 20)
        jobs = [job, dict(job, url=""), dict(job, tracker_check="check"),
                dict(job, description=""), dict(job, title="Review")]
        with patch.object(codex_route.screen_jobs, "rate", side_effect=[(60, [])] * 4 + [(40, [])]):
            rows = codex_route.route(jobs)
        self.assertEqual([r["row"] for r in rows], list(range(5)))
        self.assertEqual([r["queue"] for r in rows], [
            "verify", "missing_link", "duplicate_review", "needs_evidence", "screen_review"])
        self.assertNotIn("Private evidence", str(rows))

    def test_portable_agents(self):
        agents = ROOT / ".claude/agents"
        for path in agents.glob("*.md"):
            data = path.read_text(encoding="utf8")
            self.assertNotRegex(data, r"mcp__[-0-9a-f]{36}__")
            self.assertNotIn("DATA_STANDARD.md", data)
        mail = (agents / "email-monitor.md").read_text(encoding="utf8")
        self.assertNotIn("create_draft", mail)
        for name in ("hunter-strategist", "jd-verifier", "tracker-reconciler"):
            self.assertTrue((agents / (name + ".md")).exists())
            self.assertTrue((ROOT / "pipeline/roles" / (name + ".md")).exists())

    def test_no_personal_targets(self):
        import json
        cfg = json.loads((ROOT / "tools/discover_config.example.json").read_text(encoding="utf8"))
        self.assertEqual([], cfg["priority_employers"])
        self.assertEqual([], cfg["searches"])
        self.assertEqual([[25, ["your city"]], [20, ["your region"]]], cfg["location_scores"])
