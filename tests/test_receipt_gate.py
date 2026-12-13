import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import receipt_gate as gate


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.job = "J900"
        self.state = root / "receipt_checks" / "J900.json"
        for key, value in (("ROOT", root), ("STATE", self.state.parent)):
            mock = patch.object(gate, key, value)
            mock.start()
            self.addCleanup(mock.stop)
        sheet = root / "discovery" / "answers" / "J900.json"
        sheet.parent.mkdir(parents=True)
        sheet.write_text(json.dumps(dict(job=self.job, employer="Example", role="Program Manager")))
        self.now = time.time()
        self.mail = dict(from_="Example HR <hr@portal.example>", subject="Application Received",
                         snippet="We have received your application for Program Manager.",
                         email_ts=self.now, thread_id="test-thread")
        self.assertEqual(self.call("begin", "--domain", "portal.example"), 0)

    def call(self, action, *flags, messages=None, **extra):
        argv = ["gate", action, self.job, *flags]
        batch = {}
        if messages is not None:
            argv.append("--connector")
            batch = dict(complete=True, searched_at=time.time(), job=self.job, emails=messages,
                         query=gate.search_query(self.read()["started"]))
            batch.update(extra)
        with patch.object(sys, "argv", argv), patch.object(sys, "stdin", io.StringIO(json.dumps(batch))), \
                patch.dict("os.environ", {"JOB_GMAIL_READONLY_FILE": ""}), \
                contextlib.redirect_stdout(io.StringIO()):
            return gate.main()

    def read(self):
        return json.loads(self.state.read_text())

    def test_success_is_sticky(self):
        self.assertEqual(self.call("check", messages=[self.mail]), 10)
        for verb in ["begin", "retry", "consume"]:
            self.assertEqual(self.call(verb, "--authorized", "--portal-clear", messages=[]), 10)
        self.assertNotIn("snippet", self.read())
        self.assertEqual(self.read()["thread_id"], "test-thread")

    def test_click_reservation_is_one_use(self):
        self.assertEqual(self.call("consume"), 0)
        self.assertEqual(self.call("consume"), 20)
        self.assertEqual(self.call("begin"), 20)

    def test_missing_stale_or_partial_mail_always_holds(self):
        self.assertEqual(self.call("check"), 20)
        for bad in (dict(complete=False), dict(next_page_token="next"),
                    dict(searched_at=1), dict(job="J901"), dict(query="wrong")):
            self.assertEqual(self.call("retry", "--authorized", "--portal-clear", messages=[], **bad), 20)
        self.assertEqual(self.call("consume"), 20)

    def test_no_receipt_never_suffices(self):
        self.assertEqual(self.call("retry", "--authorized", "--portal-clear", messages=[]), 20)
        state = self.read()
        state["last_attempt"] = state["started"] = self.now - 1200
        gate.save(self.state, state)
        self.assertEqual(self.call("retry", "--authorized", messages=[]), 20)
        self.assertEqual(self.call("retry", "--portal-clear", messages=[]), 20)
        self.assertEqual(self.call("retry", "--authorized", "--portal-clear", messages=[]), 0)
        self.assertEqual(self.call("consume"), 0)
        self.assertEqual(self.call("retry", "--authorized", "--portal-clear", messages=[]), 20)

    def test_ambiguous_or_untrusted(self):
        for change in (dict(from_="Example <hr@portal.example.invalid>"), dict(snippet="Another role"),
                       dict(thread_id=""), dict(subject="Application not received")):
            self.assertEqual(self.call("check", messages=[dict(self.mail, **change)]), 20)
            self.assertEqual(self.read()["status"], "review")
        self.assertEqual(self.call("check", messages=[]), 20)
        self.assertEqual(self.read()["status"], "review")

    def test_old_mail_and_unrelated_alerts(self):
        for mail in (dict(self.mail, email_ts=self.now-3600),
                     dict(self.mail, subject="Job alert", snippet="Program Manager")):
            self.assertEqual(gate.match(self.read(), mail, self.now), "ignore")

    def test_requisition_beats_similar_role(self):
        state = dict(self.read(), req="REQ1234")
        self.assertEqual(gate.match(state, dict(self.mail, snippet="REQ12345"), self.now), "review")
        self.assertEqual(gate.match(state, dict(self.mail, snippet="REQ1234"), self.now), "confirmed")

    def test_multiple_threads_need_review(self):
        self.assertEqual(self.call("check", messages=[self.mail, dict(self.mail, thread_id="another")]), 20)
        self.assertEqual(self.read()["status"], "review")

    def test_linkedin_and_workday(self):
        for subject in ("Your application was sent to Example",
                        "Your Example Job Application Has Been Received"):
            self.assertEqual(gate.match(self.read(), dict(self.mail, subject=subject,
                             snippet="Program Manager"), self.now), "confirmed")

    def test_interrupted_or_concurrent_check(self):
        self.state.with_suffix(".lock").touch()
        self.assertEqual(self.call("retry", messages=[]), 20)

    def test_chrome_blocks_repeat_click_even_after_restart(self):
        action = dict(action="left_click", action_summary="Submit application J900")
        data = dict(tool_name="chrome__computer", tool_input=action)
        consume = lambda job: self.call("consume")
        self.assertFalse(gate.submit_block(data, consume))
        self.assertTrue(gate.submit_block(data, consume))
        self.assertTrue(gate.submit_block(dict(tool_name="chrome__browser_batch",
                        tool_input={"actions": [{"input": action}]}), consume))

    def test_unrelated_activity(self):
        for summary in ("Read application", "Submit login code", "Save and continue"):
            self.assertFalse(gate.submit_block(dict(tool_name="chrome__computer",
                             tool_input=dict(action_summary=summary))))
