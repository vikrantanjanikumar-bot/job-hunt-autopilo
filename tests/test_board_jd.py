import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import board_jd as jd


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        self.job = dict(title="Project Manager", company="Example", location="Delhi",
                        site="linkedin", url="https://www.linkedin.com/jobs/view/123",
                        description="", jd_status="needs employer page")
        self.body = "Manage contractor schedules, purchase orders and reporting. " * 20

    def test_indeed_connector_requires_identity(self):
        job = dict(self.job, url='https://in.indeed.com/viewjob?jk=1234567890abcdef')
        result = dict(id='1234567890abcdef', company='Example', title='Project Manager',
                      location='Delhi', description=self.body)
        self.assertFalse(jd.indeed_evidence(job, dict(result, id='wrong')))
        self.assertFalse(jd.indeed_evidence(job, dict(result, location='Pune')))
        self.assertTrue(jd.indeed_evidence(job, result))
        self.assertEqual(job['jd_evidence'], 'Indeed connector export')

    def test_short_description_is_not_ready(self):
        row = dict(self.job)
        self.assertFalse(jd.accept(row, dict(row, description="Short job summary. " * 20), "board"))
        self.assertEqual(row["jd_status"], "snippet only")
        self.assertNotIn("jd_evidence", row)

    def test_keys(self):
        self.assertEqual(jd.key(self.job["url"]+"?trk=1"), "linkedin:123")
        self.assertEqual(jd.key("https://in.indeed.com/viewjob?jk=1234567890abcdef"), "indeed:1234567890abcdef")
        self.assertIsNone(jd.key("https://www.linkedin.com@other.example/jobs/view/123"))
        self.assertNotEqual(jd.key("https://www.linkedin.com.other.example/jobs/view/123"), "linkedin:123")

    def test_newest_wins(self):
        paths = [self.out / "a.json", self.out / "b.json"]
        jd.he.save(paths[0], [dict(self.job, jd_status="structured JD")])
        jd.he.save(paths[1], [self.job])
        rows = jd.batch(paths, None)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["snapshot"],paths[0].name)
        self.assertNotIn("jd_evidence",rows[0])

    def test_naukri(self):
        self.job.update(site="naukri", url="https://www.naukri.com/job-listings-pm-123456789012")
        info = dict(title=self.job["title"], companyDetail={"name":"Example"},
                    jobId="123456789012", description=self.body)
        for field, value in [("jobId","2"), ("title","Junior"), ("companyDetail",{"name":"Other"}),
                             ("description","Too short"), ("expired",True)]:
            self.assertNotEqual(jd.naukri_info(self.job, {**info,field:value}), "read")
            self.assertFalse(self.job["description"])
        self.assertEqual(jd.naukri_info(self.job,info), "read")

    def test_indeed(self):
        self.job.update(site="gmail-alert:indeed",url="https://in.indeed.com/viewjob?jk=1234567890abcdef")
        html = '<h1>Project Manager</h1><div data-testid="inlineHeader-companyName">Example</div><div id="jobDescriptionText">'+self.body+'</div>'
        self.assertNotEqual(jd.board_page(self.job,html.replace("Example","Other")), "read")
        self.assertEqual(jd.board_page(self.job,html),"read")

    def test_linkedin(self):
        obj = {"@type":"JobPosting","title":self.job["title"],
               "hiringOrganization":{"name":"Example"},"description":self.body}
        def html(x):
            return '<script type="application/ld+json">'+json.dumps(x)+'</script>'
        self.assertEqual(jd.board_page(self.job,html([obj,obj])), "ambiguous postings")
        self.assertEqual(jd.board_page(self.job,html(dict(obj,validThrough="2000-01-01"))),"expired")
        self.assertEqual(jd.board_page(self.job,html(obj)), "read")

    def test_pause(self):
        rows = [self.job,dict(self.job,url=self.job["url"]+"4")]
        with patch.object(jd.time,"sleep"), patch("linkedin_jd.opted_in",return_value=True), patch.object(jd.hunter,"read_page",side_effect=PermissionError("robots")) as reader:
            jd.public_boards(rows,self.out,reader)
            reader.assert_called_once()
        self.assertTrue(rows[1]["reason"].startswith("host paused"))

    def test_cache_identity(self):
        f = self.out/"cache.json"
        jd.he.save(f,[dict(self.job,company="Other",description=self.body)])
        jd.cached([self.job],[f])
        self.assertFalse(self.job["description"])

    def test_review_separate(self):
        row = dict(self.job,description=self.body,jd_evidence="board page",review="possible repost")
        jd.finish([row],self.out)
        self.assertEqual(len(jd.load(self.out/"review.json")),1)
        self.assertFalse(jd.load(self.out/"scoring_input.json"))


    def test_repeated_text(self):
        first = dict(self.job, description=self.body, jd_evidence="board page")
        second = dict(first, url=first["url"]+"5")
        with patch("discover.load_tracker",return_value=[]):
            jd.finish([first,second],self.out)
        self.assertEqual(len(jd.load(self.out/"scoring_input.json")),1)
        self.assertEqual(jd.load(self.out/"review.json")[0]["possible_repeat_of"],first["url"])

    def test_offline_resume(self):
        raw = self.out/"source.json"
        output = self.out/"results"
        jd.he.save(raw,[self.job])
        args = ["board_jd", str(output), str(raw)]
        with patch.object(sys,"argv",args), patch.object(jd,"recover") as reader:
            jd.main()
            args.append("--resume")
            jd.main()
            reader.assert_not_called()
        self.assertEqual(jd.load(raw),jd.load(output/raw.name))

    def test_existing_jd_enters_queue(self):
        f = self.out/"snapshot.json"
        jd.he.save(f,[dict(self.job,description=self.body,jd_status="source text (verify)")])
        rows = jd.batch([f],None)
        with patch("discover.load_tracker",return_value=[]):
            jd.finish(rows,self.out)
        self.assertEqual(jd.load(self.out/"scoring_input.json")[0]["description"].strip(),self.body.strip())

    def test_alias_match_and_board_isolation(self):
        import discover
        record = [("J001","other","different",dict(board_ids=["linkedin:123"]))]
        self.assertEqual(discover.in_tracker("Example","Manager",record,dict(
            url="https://www.linkedin.com/jobs/view/role-123?trk=a")), "J001")
        self.assertFalse(discover.in_tracker("Example","Manager",record,dict(
            url="https://www.linkedin.com/jobs/view/1234")))
        self.assertFalse(discover.in_tracker("Example","Manager",record,dict(
            url="https://www.linkedin.com.fake.example/jobs/view/123")))

    def test_id_from_receipt(self):
        import discover
        tools = self.out/"tools"
        receipts = self.out/"discovery"/"receipt_checks"
        receipts.mkdir(parents=True)
        jd.he.save(receipts/"J099.json",dict(job="J099",req="123456789012",domains=["naukri.com"]))
        with patch.object(discover,"TOOLS",tools):
            self.assertEqual(discover.tracker_tokens()["J099"],{"naukri:123456789012"})

    def test_salary_boundary(self):
        import screen_jobs as s
        self.assertTrue(s._low_pay_label(dict(max_annual_inr=1599999),16))
        self.assertFalse(s._low_pay_label(dict(max_annual_inr=1600000),16))
        self.assertFalse(s._low_pay_label(dict(description="Budget INR 20000-40000/month"),16))
        self.assertTrue(s._low_pay_label(dict(description="Salary Range: INR 30,000-45,000 per month"),16))
        self.assertFalse(s._low_pay_label(dict(description="Salary negotiable, P6 mandatory"),16))

    def test_expiry_and_parallel_req(self):
        job = dict(self.job,description=self.body,jd_evidence="board page")
        expired = dict(job,posting_end="2020-08-27T05:00:00+00:00",url=job["url"]+"1")
        similar = dict(job,title="Project Lead",url=job["url"]+"2")
        with patch("discover.load_tracker",return_value=[]):
            jd.finish([expired,job,similar],self.out)
        self.assertEqual(len(jd.load(self.out/"scoring_input.json")),1)
        self.assertEqual(jd.load(self.out/"excluded.json")[0]["hold"],"posting ended")
        self.assertEqual(len(jd.load(self.out/"review.json")),1)

    def test_chrome_identity_and_closure(self):
        item = dict(id='123', head='Example\nProject Manager\nDelhi\nApply',
                    closed=False,description=self.body)
        for bad in (dict(item,id='999'),dict(item,head='Example\nProject Manager\nMumbai\nApply'),
                    dict(item,description='short'),dict(item,head='Example\nProject Manager\nDelhi')):
            self.assertFalse(jd.chrome_evidence(self.job,bad))
        self.assertTrue(jd.chrome_evidence(self.job,dict(item,closed=True)))
        file=self.out/'chrome.json'
        jd.he.save(file,[self.job])
        fresh=dict(self.job)
        fresh.pop('board_closed')
        fresh.pop('jd_evidence')
        fresh['description']=''
        jd.cached([fresh],[file])
        jd.finish([fresh],self.out)
        self.assertEqual(jd.load(self.out/'excluded.json')[0]['hold'],'board closed')

    def test_chrome_monthly_upper_pay(self):
        self.job.update(site='indeed',url='https://in.indeed.com/viewjob?jk=1234567890abcdef')
        item=dict(id='1234567890abcdef',head='Example\nProject Manager\nDelhi\nApply\n\u20b910,000 - \u20b915,000 a month',
                  closed=False,description=self.body)
        self.assertTrue(jd.chrome_evidence(self.job,item))
        self.assertEqual(self.job['max_annual_inr'],180000)
