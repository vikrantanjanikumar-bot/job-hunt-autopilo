import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import queue_verify as q


class QueueVerifyTests(unittest.TestCase):
    def setUp(self):
        self.queue = [{"job": "J001", "status": "queued", "employer": "Acme",
                       "role": "Manager", "fit": "72", "lane": "india"}]
        self.row = {"employer": "Acme", "role": "Manager", "location": "India",
                    "req": "R123", "source": "", "action": "", "stage": "Queued",
                    "priority": "Apply - fit 72 (India)"}
        self.tracker = {"J001": self.row}

    def test_clean_and_terminal(self):
        self.assertEqual(q.check_queue(self.queue, self.tracker)[0][2], [])
        for stage in ("Submitted", "Skipped", "Closed", "Withdrawn"):
            self.row["stage"] = stage
            self.assertTrue(q.check_queue(self.queue, self.tracker)[0][2])

    def test_duplicates_and_different_employer(self):
        self.tracker["J002"] = dict(self.row)
        self.assertIn("possible duplicate: J002", q.check_queue(self.queue, self.tracker)[0][2])
        self.tracker["J002"]["employer"] = "Other"
        self.assertEqual(q.check_queue(self.queue, self.tracker)[0][2], [])

    def test_missing_and_mismatch(self):
        self.row["priority"] = "Apply - fit 60 (Gulf)"
        issues = q.check_queue(self.queue, self.tracker)[0][2]
        self.assertIn("fit mismatch", issues)
        self.assertIn("lane mismatch", issues)
        self.assertIn("missing tracker row", q.check_queue(self.queue, {})[0][2])

    def test_csv_and_freshness(self):
        with tempfile.TemporaryDirectory() as d:
            sheet, queue, stamp = [Path(d) / x for x in ("sheet.csv", "queue.csv", "stamp.json")]
            with sheet.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Job ID", "Priority", "Employer", "Role", "Location", "", "Requisition", "Source", "", "", "", "Stage"])
                w.writerow(["J001", "Apply - fit 72 (India)", "Acme", "Manager", "India", "", "R123", "", "", "", "", "Queued"])
            queue.write_text("queue", encoding="utf-8")
            self.assertIn("J001", q.read_tracker(sheet))
            q.record(stamp, sheet, queue)
            self.assertTrue(q.fresh(stamp, queue))
            with patch.object(q.time, "time", return_value=10**12):
                self.assertFalse(q.fresh(stamp, queue))
            queue.write_text("changed", encoding="utf-8")
            self.assertFalse(q.fresh(stamp, queue))
