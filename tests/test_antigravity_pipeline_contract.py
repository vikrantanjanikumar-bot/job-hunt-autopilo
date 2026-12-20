"""Contract tests for the Google Antigravity integration alongside Claude Code and Codex."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
HOOK_DIR = ROOT / ".agents" / "plugins" / "job-hunt-autopilot" / "scripts"

sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(HOOK_DIR))

import claim_check  # noqa: E402
import alert_import  # noqa: E402
import discover  # noqa: E402
import tracker_preflight
import guard_submit  # noqa: E402
import mail_match  # noqa: E402
import receipt_gate  # noqa: E402
import tailor_resume  # noqa: E402

ROLE_NAMES = (
    "job-hunter",
    "hunter-strategist",
    "jd-verifier",
    "tracker-reconciler",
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

    def test_tracker_drift_holds(self):
        row = dict(job_id="J001", role="Manager", employer="Example",
                   requisition="R123", values={"stage": "Queued"})
        self.assertTrue(tracker_preflight.matches(row, row.copy()))
        for change in (dict(job_id="J002"), dict(requisition="R321"), dict(employer="Other"),
                       dict(values={"stage": "Submitted"}), dict(values={})):
            self.assertFalse(tracker_preflight.matches(row, dict(row, **change)))
        self.assertFalse(tracker_preflight.matches({}, {}))

    def test_stale_approval_cannot_suppress_confirmation(self):
        for prompt in (
            "Click Submit on this application.",
            "Resubmit application J900 using saved draft.",
            "Re-apply on the portal for J900.",
        ):
            with self.subTest(prompt=prompt):
                result = guard_submit.evaluate({
                    "approved": True,
                    "approved_at": "2000-01-01",
                    "toolCall": {"name": "invoke_subagent", "args": {
                        "TypeName": "browser", "Prompt": prompt}},
                })
                self.assertEqual(result.get("decision"), "force_ask")

    def test_ambiguous_or_multiple_receipts_hold(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        ans = root / "discovery" / "answers" / "J901.json"
        ans.parent.mkdir(parents=True)
        ans.write_text(json.dumps({"job": "J901", "employer": "Example", "role": "Program Manager"}), encoding="utf-8")
        now = time.time()
        state_dir = root / "receipt_checks"
        mail = {
            "from_": "Example HR <hr@portal.example>",
            "subject": "Application Received",
            "snippet": "We received your application for Program Manager.",
            "email_ts": now,
            "thread_id": "thr-1",
        }
        with patch.object(receipt_gate, "ROOT", root), patch.object(receipt_gate, "STATE", state_dir), \
                patch.dict("os.environ", {"JOB_GMAIL_READONLY_FILE": ""}):
            with patch.object(sys, "argv", ["gate", "begin", "J901", "--domain", "portal.example"]), \
                    patch.object(sys, "stdin", io.StringIO("{}")), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(receipt_gate.main(), 0)
            state = json.loads((state_dir / "J901.json").read_text(encoding="utf-8"))
            query = receipt_gate.search_query(state["started"])
            for emails in (
                [{**mail, "from_": "Example <hr@portal.example.invalid>"}],
                [{**mail, "thread_id": ""}],
                [mail, {**mail, "thread_id": "thr-2"}],
            ):
                payload = json.dumps({"job": "J901", "query": query, "searched_at": time.time(), "complete": True, "emails": emails})
                with patch.object(sys, "argv", ["gate", "check", "J901", "--connector"]), \
                        patch.object(sys, "stdin", io.StringIO(payload)), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(receipt_gate.main(), 20)
                self.assertEqual(json.loads((state_dir / "J901.json").read_text(encoding="utf-8"))["status"], "review")

    def test_verification_precedes_scoring(self):
        for path in (".agent/workflows/job-pipeline.md",
                     ".agents/skills/daily-job-run/SKILL.md",
                     ".agents/skills/job-pipeline/SKILL.md"):
            text = (ROOT / path).read_text(encoding="utf8")
            self.assertIn("jd-verifier before fit-scorer", text)
            self.assertIn("tracker-reconciler", text)
            self.assertIn("docs/RECEIPTS.md", text)

    def test_all_thirteen_bots_exist_in_manifest_and_roles(self):
        manifest = json.loads(
            (ROOT / ".agents" / "bots" / "bots_manifest.json").read_text(encoding="utf-8")
        )
        bots = {b["name"]: b for b in manifest["bots"]}
        self.assertEqual(len(manifest["bots"]), 13)
        self.assertEqual(set(bots.keys()), set(ROLE_NAMES))
        for name in ("jd-verifier", "tracker-reconciler", "hunter-strategist"):
            for key in ("enable_write_tools", "enable_mcp_tools", "enable_subagent_tools",
                        "uses_browser_subagent"):
                self.assertIs(bots[name][key], False)
            self.assertIn(bots[name]["shared_role"], (ROOT / bots[name]["brief"]).read_text(encoding="utf8"))
        for role in ROLE_NAMES:
            with self.subTest(role=role):
                self.assertTrue((ROOT / ".agents" / "bots" / f"{role}.md").is_file())
                self.assertTrue((ROOT / "pipeline" / "roles" / f"{role}.md").is_file())
                self.assertEqual(bots[role]["brief"], f".agents/bots/{role}.md")
                self.assertEqual(bots[role]["shared_role"], f"pipeline/roles/{role}.md")
        self.assertTrue(bots["form-filler"]["uses_browser_subagent"])
        self.assertEqual(bots["form-filler"]["concurrency"], 1)
        reasoning_bots = {"hunter-strategist", "jd-verifier", "fit-scorer", "document-reviewer", "application-reviewer"}
        for name, bot in bots.items():
            expected_model = "pro" if name in reasoning_bots else "flash"
            self.assertEqual(bot["model"], expected_model)
        self.assertIn("13", (ROOT / "GEMINI.md").read_text(encoding="utf-8"))
        self.assertNotIn("All 10", (ROOT / "GEMINI.md").read_text(encoding="utf-8"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("10 bot", readme)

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
        pts, why = discover.score("Project Manager", "Acme Mfg", "Example City", "", dt.date(2026, 12, 8), cfg, dt.date(2026, 12, 8))
        self.assertIsNotNone(pts)
        self.assertIn("no-desc neutral", why)


if __name__ == "__main__":
    unittest.main()
