import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from prepack_gate import evaluate

class PrepackTests(unittest.TestCase):
    def test_decisions(self):
        base = dict(live=True, duplicate=False, mandatory_blockers=[], pay_floor_lpa=20, experience_asked=None)
        self.assertEqual(evaluate(base)["decision"], "ready")
        for change in (dict(live=False), dict(duplicate=True), dict(pay_upper_lpa=19),
                       dict(mandatory_blockers=["Required UK clearance"])):
            with self.subTest(change=change):
                self.assertEqual(evaluate(dict(base, **change))["decision"], "skip")
        self.assertEqual(evaluate(dict(base, pay_upper_lpa=20))["decision"], "ready")
        self.assertEqual(evaluate(dict(base, pay_floor_lpa=None, pay_upper_lpa=1))["decision"], "review")
        self.assertEqual(evaluate(dict(base, mandatory_blockers=["Primavera P6 mandatory"]))["decision"], "ready")
        self.assertEqual(evaluate(dict(base, live=None))["decision"], "review")
        for text in ("8 years of Oracle Primavera P6 certification required", "P6 expert"):
            self.assertEqual(evaluate(dict(base, mandatory_blockers=[text]))["decision"], "ready", text)
        mixed = dict(base, mandatory_blockers=["PMP and Primavera P6 certification mandatory"])
        self.assertEqual(evaluate(mixed)["decision"], "review")
        self.assertEqual(evaluate({"live": True, "duplicate": False})["decision"], "review")
    def test_junior_jobs_stop_here(self):
        base = dict(live=True, duplicate=False, mandatory_blockers=[], title="Project Controls Engineer", location="Pune, India")
        for asked, want in (("3+ years", "skip"), ("4-7 years", "skip"), ("6-11 years", "skip"),
                            ("12-18 years", "ready"), ("10+ years", "ready"), (None, "ready")):
            with self.subTest(asked=asked):
                self.assertEqual(evaluate(dict(base, experience_asked=asked))["decision"], want)
        self.assertEqual(evaluate(base)["decision"], "review")  # nobody looked at the level
        self.assertEqual(evaluate(dict(base, title="Program Manager", experience_asked="3+ years"))["decision"], "review")
        self.assertEqual(evaluate(dict(base, title="Program Manager", experience_asked="8-10 years"))["decision"], "ready")

    def test_invalid(self):
        for job in ({"live": "yes"}, {"pay_upper_lpa": -1}, {"mandatory_blockers": "none"}):
            with self.subTest(job=job), self.assertRaises(ValueError):
                evaluate(job)

if __name__ == "__main__":
    unittest.main()
