"""Contract tests for the Google Antigravity integration alongside Claude Code and Codex."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
HOOK_DIR = ROOT / ".agents" / "plugins" / "job-hunt-autopilot" / "scripts"

sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(HOOK_DIR))

import claim_check  # noqa: E402
import alert_import  # noqa: E402
import discover  # noqa: E402
import guard_submit  # noqa: E402
import mail_match  # noqa: E402
import tailor_resume  # noqa: E402

ROLE_NAMES = (
    "job-hunter",
    "fit-scorer",
    "resume-tailor",
    "cover-letter-writer",
    "document-reviewer",
    "form-filler",
    "application-reviewer",
    "email-monitor",
    "outcome-analyst",
    "profile-refresher",
)

SKILL_NAMES = (
    "job-pipeline",
    "daily-job-run",
    "fit-ranking",
    "ats-playbooks",
    "interview-prep",
    "follow-up-and-outcomes",
    "outreach-weekly",
)


class AntigravityPipelineContractTests(unittest.TestCase):
    def test_all_three_assistants_coexist_without_deletions(self):
        # Claude Code setup preserved
        self.assertTrue((ROOT / ".claude" / "settings.example.json").is_file())
        self.assertTrue((ROOT / "CLAUDE.template.md").is_file())
        # Codex setup preserved
        self.assertTrue((ROOT / "CODEX.md").is_file())
        self.assertTrue((ROOT / "docs" / "CODEX_ACCOUNT_SETUP.md").is_file())
        self.assertTrue((ROOT / "tests" / "test_codex_pipeline_contract.py").is_file())
        # Antigravity setup added
        self.assertTrue((ROOT / "ANTIGRAVITY.md").is_file())
        self.assertTrue((ROOT / "GEMINI.md").is_file())
        self.assertTrue((ROOT / "AGENTS.md").is_file())
        self.assertTrue((ROOT / ".agent" / "workflows" / "job-pipeline.md").is_file())

    def test_all_ten_bots_exist_in_manifest_and_roles(self):
        manifest = json.loads(
            (ROOT / ".agents" / "bots" / "bots_manifest.json").read_text(encoding="utf-8")
        )
        bots = {b["name"]: b for b in manifest["bots"]}
        self.assertEqual(set(bots.keys()), set(ROLE_NAMES))
        for role in ROLE_NAMES:
            with self.subTest(role=role):
                self.assertTrue((ROOT / ".agents" / "bots" / f"{role}.md").is_file())
                self.assertTrue((ROOT / "pipeline" / "roles" / f"{role}.md").is_file())
                self.assertEqual(bots[role]["brief"], f".agents/bots/{role}.md")
                self.assertEqual(bots[role]["shared_role"], f"pipeline/roles/{role}.md")
        self.assertTrue(bots["form-filler"]["uses_browser_subagent"])
        self.assertEqual(bots["form-filler"]["concurrency"], 1)

    def test_all_seven_antigravity_skills_have_valid_frontmatter(self):
        for skill in SKILL_NAMES:
            with self.subTest(skill=skill):
                path = ROOT / ".agents" / "skills" / skill / "SKILL.md"
                self.assertTrue(path.is_file())
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\n"))
                self.assertIn(f"name: {skill}", text)
                self.assertIn("description:", text)

    def test_plugin_and_hooks_manifest_are_valid(self):
        plugin_dir = ROOT / ".agents" / "plugins" / "job-hunt-autopilot"
        plugin = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
        hooks = json.loads((plugin_dir / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], "job-hunt-autopilot")
        self.assertIn("submit-and-send-guard", hooks)
        pre_tool_use = hooks["submit-and-send-guard"]["PreToolUse"]
        self.assertTrue(pre_tool_use)
        cmd = pre_tool_use[0]["hooks"][0]["command"]
        self.assertIn("guard_submit.py", cmd)
        self.assertTrue((plugin_dir / "scripts" / "guard_submit.py").is_file())

    def test_guard_submit_blocks_unconfirmed_browser_submit_and_mail_send(self):
        risky_browser = guard_submit.evaluate({
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "TypeName": "browser",
                    "Role": "Portal Form Filler",
                    "Prompt": "Fill the Workday application and click Submit.",
                },
            }
        })
        self.assertEqual(risky_browser.get("decision"), "force_ask")

        safe_browser = guard_submit.evaluate({
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "TypeName": "browser",
                    "Role": "Portal Form Filler",
                    "Prompt": "Fill the Workday application and stop before submit.",
                },
            }
        })
        self.assertEqual(safe_browser, {})

        risky_mail = guard_submit.evaluate({
            "toolCall": {
                "name": "mcp__gmail__send_message",
                "args": {"to": "recruiter@example.com"},
            }
        })
        self.assertEqual(risky_mail.get("decision"), "force_ask")

        safe_cmd = guard_submit.evaluate({
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "python -I tools/discover.py --hours 48"},
            }
        })
        self.assertEqual(safe_cmd, {})

        risky_cdp_enter = guard_submit.evaluate({
            "toolCall": {
                "name": "call_mcp_tool",
                "args": {
                    "ServerName": "chrome-devtools",
                    "ToolName": "press_key",
                    "Arguments": {"pageId": 1, "key": "Enter"},
                },
            }
        })
        self.assertEqual(risky_cdp_enter.get("decision"), "force_ask")

        safe_cdp_upload = guard_submit.evaluate({
            "toolCall": {
                "name": "call_mcp_tool",
                "args": {
                    "ServerName": "chrome-devtools",
                    "ToolName": "upload_file",
                    "Arguments": {"pageId": 1, "uid": "24_3", "filePath": "uploads/resume.pdf"},
                },
            }
        })
        self.assertEqual(safe_cdp_upload, {})

    def test_antigravity_browser_sandbox_upload_instructions_and_readme_present(self):
        ag = (ROOT / "ANTIGRAVITY.md").read_text(encoding="utf-8")
        self.assertIn("browser_sandbox/uploads/", ag)
        self.assertIn("BROWSER_HOST_FACTS", ag)
        self.assertIn("send_message", ag)
        self.assertIn("chrome-devtools", ag)
        self.assertIn("--workspace", ag)
        readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("## antigravity setup", readme)

    def test_claim_checker_keeps_negation_scoped_to_the_claim(self):
        content = {"name": "Candidate", "profile": "Project manager with approved experience."}
        facts = {"not_held": ["PMP"]}
        resume = "Candidate\n" + ("Project manager with approved experience.\n" * 30)
        flags = claim_check.check(
            resume,
            "PMP is not required, but I am PMP certified.",
            content,
            facts,
            facts["not_held"],
            "Candidate",
        )
        self.assertTrue(any(kind == "not held" for kind, *_ in flags))

    def test_mail_match_leaves_duplicate_role_tie_unplaced(self):
        tracker = [("DUP-1", "Acme", "Project Manager"), ("DUP-2", "Acme", "Project Manager")]
        mail = {
            "from": "jobs@acme.com",
            "from_name": "Acme Careers",
            "subject": "Update on your Project Manager application",
        }
        self.assertIsNone(mail_match.match(mail, tracker))
        proposals, unplaced = mail_match.run([mail], tracker)
        self.assertEqual(proposals, [])
        self.assertEqual(unplaced[0][2], "no confident row")

    def test_resume_slug_is_path_safe(self):
        self.assertEqual(
            tailor_resume.safe_slug("Acme_Program-Manager_R033"),
            "Acme_Program-Manager_R033",
        )
        for slug in ("..", "../outside", "A/B", "A\\B", "", "x" * 81):
            with self.subTest(slug=slug):
                self.assertIsNone(tailor_resume.safe_slug(slug))

    def test_cli_help_commands_work_without_private_profile(self):
        for script in ("discover.py", "alert_import.py", "tailor_resume.py", "cover_letter.py", "answer_sheet.py", "review_check.py", "linkedin_jd.py"):
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, "-I", str(TOOLS_DIR / script), "--help"],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout.lower())

    def test_alert_import_and_jooble_parsers(self):
        alert_import.self_test()
        import datetime as dt
        sample = {"jobs": [{"title": "Planning Manager", "company": "Acme Mfg", "location": "Pune",
                            "link": "https://in.jooble.org/desc/123", "snippet": "EPC capex planning",
                            "updated": "2026-12-08T00:00:00"}]}
        rows = discover.parse_jooble(sample, "jooble: planning / Pune", dt.date(2026, 12, 8))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["site"], "jooble")
        cfg = json.loads((TOOLS_DIR / "discover_config.example.json").read_text(encoding="utf-8"))
        pts, why = discover.score("Project Manager", "Acme Mfg", "Surat", "", dt.date(2026, 12, 8), cfg, dt.date(2026, 12, 8))
        self.assertIsNotNone(pts)
        self.assertIn("no-desc neutral", why)


if __name__ == "__main__":
    unittest.main()
