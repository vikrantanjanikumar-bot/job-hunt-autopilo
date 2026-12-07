"""Public, tool-neutral checks for Codex workflow wiring."""
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROLE_NAMES = (
    "job-hunter",
    "fit-scorer",
    "resume-tailor",
    "cover-letter-writer",
    "form-filler",
    "application-reviewer",
    "email-monitor",
    "outcome-analyst",
    "profile-refresher",
)


class CodexPipelineContractTests(unittest.TestCase):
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
