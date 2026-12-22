import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("setup_doctor", ROOT / "tools/setup_doctor.py")
doctor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(doctor)

class SetupDoctorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "tools").mkdir()

    def examples(self):
        for name in doctor.CONFIGS:
            (self.root / "tools" / (name + ".example.json")).write_text('{"example": true}', encoding="utf8")

    def run_check(self, features=(), mode="setup", available=True):
        return doctor.check(self.root, features, mode, lambda _: available, lambda _: None)

    def test_examples_are_not_live_configuration(self):
        self.examples()
        self.assertFalse(any(r["status"] == "missing" for r in self.run_check()))
        self.assertEqual(sum(r["status"] == "missing" for r in self.run_check(mode="live")), 3)

    def test_invalid_json_and_missing_modules(self):
        self.examples()
        (self.root / "tools/form_facts.example.json").write_text("{", encoding="utf8")
        rows = self.run_check(("documents",), available=False)
        self.assertTrue(any(r["name"] == "module reportlab" and r["status"] == "missing" for r in rows))
        self.assertTrue(any(r["name"] == "form_facts" and r["status"] == "missing" for r in rows))

    def test_optional_browser_is_not_claimed_connected(self):
        self.examples()
        rows = self.run_check(("browser", "gmail"))
        self.assertTrue(any(r["name"] == "browser connection" and r["status"] == "check" for r in rows))
        self.assertTrue(any(r["name"] == "Gmail authorization" and r["status"] == "check" for r in rows))

    def test_does_not_print_config_values(self):
        self.examples()
        (self.root / "tools/form_facts.json").write_text('{"secret": "private-value"}', encoding="utf8")
        self.assertNotIn("private-value", json.dumps(self.run_check()))

if __name__ == "__main__":
    unittest.main()
