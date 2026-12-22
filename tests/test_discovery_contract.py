import datetime as dt
import sys
import unittest
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import discover
import screen_jobs
import scored_contract
import queue_verify
import hunt_all


class DiscoveryContractTests(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(current_employer=[], employer_exclude=["example bank", "example consulting"],
                        title_exclude=[], description_it_words=["software", "cloud", "devops"],
                        description_it_min=3, description_it_exempt=["hardware"],
                        title_core=["project manager", "program manager"], title_adjacent=[],
                        title_junior=["assistant"], title_senior=["senior"],
                        location_scores=[(20, ["homestate"]), (10, ["dubai"])],
                        priority_employers=[], domain_words=["manufacturing", "npi", "epc"])

    def score(self, title, company, location, description):
        return discover.score(title, company, location, description, None, self.cfg, dt.date.today())

    def test_board_fixtures(self):
        for location in ["Homestate", "India", "Dubai", "Singapore"]:
            score, _ = self.score("Project Manager", "Example Industrial", location,
                                  "Manufacturing EPC delivery and NPI")
            self.assertIsNotNone(score)
        for company in ["Example Bank", "Example Consulting"]:
            self.assertIsNone(self.score("Project Manager", company, "India", "")[0])
        self.assertIsNone(self.score("Project Manager", "Other", "India", "software cloud devops")[0])
        self.assertIsNotNone(self.score("Program Manager", "Other", "India",
                                        "hardware NPI software cloud devops")[0])
        base = self.score("Project Manager", "Other", "India", "")[0]
        junior = self.score("Assistant Project Manager", "Other", "India", "")[0]
        self.assertLess(junior, base)
        self.assertIsNotNone(junior)

    def test_pay_and_eligibility(self):
        self.assertTrue(screen_jobs._low_pay_label({"max_annual_inr": 1500000}, 20.0))
        self.assertFalse(screen_jobs._low_pay_label({}, 20.0))
        self.assertTrue(screen_jobs.eligibility_blocker("UK right to work is required"))
        self.assertFalse(screen_jobs.eligibility_blocker("No security clearance required"))
        self.assertFalse(screen_jobs.eligibility_blocker("Security clearance experience helpful"))

    def test_late_description_and_gap(self):
        self.cfg["description_it_words"] = []
        _, reasons = self.score("Project Manager", "Other", "India", "x " * 2200 + "manufacturing")
        self.assertIn("manufacturing", reasons)
        score, notes = screen_jobs.rate({"title": "Project Manager", "company": "Other",
                                         "description": "Manufacturing budget risk. PMP mandatory."},
                                        preferred=[], min_lpa=20.0)
        self.assertGreater(score, 45)
        self.assertIn(screen_jobs.PMP_LABEL, notes)

    def test_isolated_stage_writes_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            stage = hunt_all.Stage("unicode", [sys.executable, "-I", "-c", "print(chr(8377))"], Path(d))
            stage.start()
            self.assertEqual(stage.wait(), 0)
            self.assertIn(chr(8377), stage.log.read_text(encoding="utf-8"))

    def test_scoring_and_queue_contract(self):
        row = dict(n="1", fit="72", decision="apply", variant="Project_Controls_Planning",
                   why="Scope matches")
        self.assertEqual(scored_contract.validate([row]), [])
        self.assertTrue(scored_contract.validate([dict(row, why="")]))
        self.assertTrue(scored_contract.validate([dict(row, variant="Other")]))
        queue = [dict(job="J001", status="queued", employer="Acme", role="Project Manager",
                      fit="72", lane="india")]
        tracker = {"J001": dict(employer="Acme", role="Project Manager", stage="Submitted",
                                priority="Apply - fit 72 (India)", req="R1")}
        self.assertIn("tracker stage: Submitted", queue_verify.check_queue(queue, tracker)[0][2])


if __name__ == "__main__":
    unittest.main()
