"""Public, tool-neutral checks for Codex workflow wiring."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import claim_check  # noqa: E402
import mail_match  # noqa: E402
import tailor_resume  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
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


class CodexPipelineContractTests(unittest.TestCase):
    def test_readme_separates_codex_from_claude_setup(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("## codex setup", readme)
        self.assertIn("codex users do not need that plugin", readme)
        self.assertIn("dedicated `chrome-devtools` mcp server", readme)
        self.assertIn("does not control claude's or your", readme)

    def test_claim_checker_keeps_negation_scoped_to_the_claim(self):
        content = {"name": "Candidate", "profile": "Project manager with approved experience."}
        facts = {"not_held": ["PMP"]}
        resume = "Candidate\n" + ("Project manager with approved experience.\n" * 30)
        flags = claim_check.check(resume, "PMP is not required, but I am PMP certified.",
                                  content, facts, facts["not_held"], "Candidate")
        self.assertTrue(any(kind == "not held" for kind, *_ in flags))

    def test_claim_checker_flags_unapproved_single_digit_numbers(self):
        content = {"name": "Candidate", "profile": "Project manager with approved experience."}
        resume = "Candidate\n" + ("Project manager with approved experience.\n" * 30)
        flags = claim_check.check(resume, "I managed 7 projects.", content, {}, [], "Candidate")
        self.assertTrue(any(kind == "number" and "7" in reason for kind, reason, *_ in flags))

    def test_mail_match_leaves_duplicate_role_tie_unplaced(self):
        tracker = [("DUP-1", "Acme", "Project Manager"), ("DUP-2", "Acme", "Project Manager")]
        mail = {"from": "jobs@acme.com", "from_name": "Acme Careers",
                "subject": "Update on your Project Manager application"}
        self.assertIsNone(mail_match.match(mail, tracker))
        proposals, unplaced = mail_match.run([mail], tracker)
        self.assertEqual(proposals, [])
        self.assertEqual(unplaced[0][2], "no confident row")

    def test_resume_slug_is_path_safe(self):
        self.assertEqual(tailor_resume.safe_slug("Thales_Program-Manager_R033"), "Thales_Program-Manager_R033")
        for slug in ("..", "../outside", "A/B", "A\\B", "", "x" * 81):
            with self.subTest(slug=slug):
                self.assertIsNone(tailor_resume.safe_slug(slug))

    def test_all_portable_role_briefs_are_present_and_routed(self):
        codex = (ROOT / "CODEX.md").read_text(encoding="utf-8")
        for role in ROLE_NAMES:
            with self.subTest(role=role):
                self.assertTrue((ROOT / "pipeline" / "roles" / f"{role}.md").is_file())
                self.assertIn(f"pipeline/roles/{role}.md", codex)

    def test_codex_email_verification_documents_redaction_fallback(self):
        setup = (ROOT / "docs" / "CODEX_ACCOUNT_SETUP.md").read_text(encoding="utf-8").lower()
        self.assertIn("redact", setup)
        self.assertIn("enter the code directly", setup)
        self.assertIn("do not try to defeat redaction", setup)

    def test_codex_overrides_legacy_account_and_browser_helpers(self):
        codex = (ROOT / "CODEX.md").read_text(encoding="utf-8").lower()
        self.assertIn("portal_vault.py", codex)
        self.assertIn("verify_link.py", codex)
        self.assertIn("stop before e-signature or final submission", codex)

    def test_codex_browser_uploads_use_a_narrow_workspace(self):
        codex = (ROOT / "CODEX.md").read_text(encoding="utf-8").lower()
        self.assertIn("configured filesystem workspace", codex)
        self.assertIn("--workspace", codex)
        self.assertIn("single-quoted literal string", codex)
        self.assertIn("verify an upload from that folder", codex)

    def test_resume_and_cover_letter_help_do_not_require_private_profile(self):
        scripts = ("tailor_resume.py", "cover_letter.py")
        for script in scripts:
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, "-I", str(ROOT / "tools" / script), "--help"],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout.lower())

    def test_form_helper_help_is_successful(self):
        for script in ("answer_sheet.py", "review_check.py"):
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, "-I", str(ROOT / "tools" / script), "--help"],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout.lower())

    def test_linkedin_job_reader_help_has_no_file_side_effect(self):
        output_dir = ROOT / "discovery"
        before = {p.name: p.stat().st_mtime_ns for p in output_dir.glob("linkedin_jd_*.json")}
        result = subprocess.run(
            [sys.executable, "-I", str(ROOT / "tools" / "linkedin_jd.py"), "--help"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
        after = {p.name: p.stat().st_mtime_ns for p in output_dir.glob("linkedin_jd_*.json")}
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage:", result.stdout.lower())
        self.assertEqual(after, before, "--help must not create or rewrite discovery output")


if __name__ == "__main__":
    unittest.main()
