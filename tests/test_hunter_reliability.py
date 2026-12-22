import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import alert_import as mail
import discover
import hunter


class HunterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.job = dict(company="Example", title="Project Manager", location="East",
                        url="https://example.org/jobs/1", site="gmail-alert:test", posted="2020-01-01")
        self.msg = dict(subject="Project Manager at Example",
                        date="Wed, 12 Aug 2026 11:00:00 +0000",
                        html='<a href="https://www.linkedin.com/jobs/view/123456/">Project Manager</a>')

    def test_more_than_25_and_duplicate_page_boundary(self):
        service = Mock()
        service.list.return_value.execute.side_effect = [
            {"messages": [{"id": i} for i in range(100)], "nextPageToken": "next"},
            {"messages": [{"id": 99}, {"id": 100}]}]
        self.assertEqual(list(mail.gmail_pages(service, "q")), list(range(101)))
        self.assertEqual(service.list.call_args.kwargs["pageToken"], "next")

    def test_cli_expands_window(self):
        with patch.object(mail, "_cli_read", side_effect=[list(range(50)), list(range(100)), list(range(165))]):
            self.assertEqual(len(mail.fetch_from_gmail()), 165)

    def test_recovers_after_interruption(self):
        state = self.root / "cache"
        error = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            mail.import_window([("a", lambda: self.msg), ("b", error)], state)
        rows, stats, _ = mail.import_window([("a", error), ("b", lambda: self.msg)], state)
        self.assertEqual(error.call_count, 1)
        self.assertEqual(stats["cached"], 1)
        self.assertEqual(stats["duplicates"], 1)
        self.assertEqual(rows[0]["posted"], "")
        self.assertEqual(rows[0]["alert_received"], "2026-08-12")

    def test_repeated_token_stops(self):
        service = Mock()
        service.list.return_value.execute.return_value = {"nextPageToken": "x"}
        with self.assertRaises(RuntimeError):
            list(mail.gmail_pages(service, "q"))

    def test_tracker_missing_fields_requires_review(self):
        tracker = [("J001", "example", "project manager")]
        match = lambda: discover.in_tracker("Example", "Project Manager", tracker, self.job)
        self.assertEqual(match(), "review J001")
        tracker[0] += (dict(location="West"),)
        self.assertFalse(match())
        tracker[0][-1]["url"] = self.job["url"] + "?utm_source=news"
        self.assertEqual(match(), "J001")

    def test_structured_jd_and_freshness(self):
        body = json.dumps({"@type": "JobPosting", "description": "<p>Deliver projects</p>",
                           "datePosted": "2020-01-01"})
        reader = Mock(return_value='<script type="application/ld+json">' + body + '</script>')
        self.job["posted"] = None
        hunter.enrich(self.job, {"other.org"}, dt.date.today(), reader)
        reader.assert_not_called()
        self.assertEqual(hunter.enrich(self.job, {"example.org"}, dt.date.today(), reader), "structured JD")
        self.assertEqual(self.job["posted"], dt.date(2020, 1, 1))
        self.assertIn("Deliver projects", self.job["description"])

    def test_feed_block_stops_provider(self):
        import ats_watch
        path = self.root / "watch.json"
        path.write_text(json.dumps({"employers": [{"name": n, "system": "lever"} for n in "AB"]}))
        status = {}
        with patch.object(ats_watch, "watch", side_effect=ats_watch.Refused()), patch("time.sleep"):
            list(hunter.employer_feeds(path, dt.date.today(), True, status))
        self.assertEqual(status, {"A": "refused", "B": "provider paused"})

    def test_search_pagination(self):
        def frame(ids):
            return {n: {"job_url": str(n)} for n in ids}

        class Frame(dict):
            def iterrows(self):
                return self.items()

        scrape = Mock(side_effect=[Frame(frame([1, 2])), Frame(frame([3, 4])), Frame(frame([3, 4]))])
        warnings = []
        pages = list(hunter.search_pages(scrape, dict(site_name=["example"], results_wanted=2),
                                         Mock(messages=[]), 0, warnings))
        self.assertEqual(len(pages), 2)
        self.assertEqual([c.kwargs["offset"] for c in scrape.call_args_list], [0, 2, 4])
        self.assertIn("repeated page", warnings[0])

    def replay(self, rows):
        cfg = dict(searches=[], hours_old=24, shortlist_size=1, current_employer=[],
                   title_exclude=["excluded"], title_core=["project manager"], title_junior=[],
                   title_adjacent=[], title_senior=[], priority_employers=["example"],
                   location_scores=[], domain_words=[])
        (self.root / "discover_config.json").write_text(json.dumps(cfg))
        feed = self.root / "feed.json"
        feed.write_text(json.dumps(rows))
        argv = ["discover", "--offline", "--extra-only", "--extra", str(feed),
                "--extra", str(self.root / "missing.json")]
        with patch.object(discover, "TOOLS", self.root), patch.object(discover, "OUT", self.root), \
             patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            discover.main()
        def read(pattern):
            return json.loads(next(self.root.glob(pattern)).read_text(encoding="utf8"))
        return read("descriptions_*.json"), read("hunter_health_*.json")

    def test_cities_requisitions_and_reposts(self):
        rows, health = self.replay([
            dict(self.job, req_id="A"), dict(self.job, url="https://example.org/b", location="West"),
            dict(self.job, req_id="B", url="https://example.org/c"),
            dict(self.job, req_id="A", url="https://example.org/d"),
            dict(self.job, url=self.job["url"] + "?utm_medium=mail"),
            dict(self.job, url="https://example.org/e")])
        self.assertEqual(len(rows), 4)
        self.assertEqual(health["totals"]["shown"], 4)
        self.assertTrue(any("possible repost" in r["review"] for r in rows))
        self.assertTrue(all(not r["posted"] for r in rows))
        self.assertEqual(health["totals"]["failed searches"], 1)

    def test_malformed_and_empty_inputs(self):
        rows, health = self.replay([None, {}, dict(self.job, url="https://[abc")])
        self.assertEqual(rows, [])
        self.assertTrue(health["warnings"])
        self.assertEqual(health["exclusions"]["invalid URL"], 1)

    def test_old_post_has_no_recency_bonus(self):
        rows, _ = self.replay([dict(self.job, site="employer")])
        self.assertEqual(rows[0]["score"], 56)  # core 40 + priority 12 + no-description 4
        self.assertIn("older posting", rows[0]["review"])

    def test_watchlist_extends_priorities_without_cutoff(self):
        (self.root / "company_portal_watchlist.csv").write_text(
            "employer\n" + "".join(f"Company {i}\n" for i in range(80)))
        _, health = self.replay([self.job])
        self.assertEqual(len(health["employers"]), 81)
        self.assertFalse((self.root / "seen.json").exists())

    def test_failed_mail_does_not_replay_stale_rows(self):
        (self.root / "feed.health.json").write_text('{"status":"failed"}')
        rows, health = self.replay([self.job])
        self.assertEqual(rows, [])
        self.assertIn("feed.json: failed", health["warnings"])

    def test_connector_digest_titles_and_companies(self):
        a, b = ("https://www.linkedin.com/comm/jobs/view/" + n for n in ("123456", "654321"))
        payload = {"headers": [{"name": "Subject", "value": "Director at First"}], "parts": [
            {"mime_type": "text/html", "body": {"content":
                f'<a href="{a}"></a><a href="{a}">Director</a>'
                f'<a href="{b}"></a><a href="{b}">Lead - Project Planning - DC</a>'}},
            {"mime_type": "text/plain", "body": {"content":
                f"Director\nFirst\nEast\nView job: {a}\n----------------\n"
                f"Lead - Project Planning - DC\nSecond\nWest\nView job: {b}"}}]}
        rows = mail.extract_rows_from_messages([{"payload": payload}])
        self.assertEqual([(r["title"], r["company"], r["location"]) for r in rows],
                         [("Director", "First", "East"), ("Lead - Project Planning - DC", "Second", "West")])

    def test_filter_subscription_and_tracking_urls(self):
        url = "https://www.glassdoor.com/partner/jobListing.htm?guid=sample&jobListingId=123"
        self.assertEqual(mail.canonicalize_job_url(url)[1], url.replace("guid=sample&", ""))
        for link in ["https://www.glassdoor.com/job-listing/api/rjtRedirect?key=sample",
                     "https://in.indeed.com/pagead/clk?source=sample"]:
            self.assertEqual(mail.canonicalize_job_url(link), ("", ""))

    def test_existing_alert_formats(self):
        mail.self_test()

    def test_letter_date_does_not_authorize_body_claim(self):
        import claim_check
        def numbers(text):
            return [f for f in claim_check.check("", text, {}, {}, []) if f[0] == "number"]
        header = "Applicant\nContact\n13 December 2026\nHiring team\n"
        self.assertFalse(numbers(header))
        self.assertTrue(numbers(header + "Led 13 projects."))
        self.assertTrue(numbers("31 February 2026"))
