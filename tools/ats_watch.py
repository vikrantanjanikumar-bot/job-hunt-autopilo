"""Watch chosen employers' own career sites and list their new postings.

    python -I tools/ats_watch.py                 # all employers in tools/ats_watch_config.json
    python -I tools/ats_watch.py --days 7        # only postings from the last 7 days
    python -I tools/ats_watch.py --only KSB,UPM  # a few employers
    python -I tools/ats_watch.py --test          # check the parsers offline, no network

Why: the outcome review (Dec 2026) found that almost all employer replies came from
applications on employers' own Workday / SuccessFactors sites, and none from Naukri. Job
boards repost late and hide the original date; the employer's own site has the real one.

How: each employer in the config names its applicant system. By default only the documented
public published-job feeds are read: Greenhouse Job Board API, Lever Postings API, Ashby Job
Postings API (see docs/PIPELINE_IMPROVEMENTS.md). Workday has no documented public feed; its
careers page's own job list is read only if the candidate sets "workday_page_feed":
"candidate-approved" in the config, and then at one page per search term. SmartRecruiters and
Oracle are not read (their feeds need partner or employer credentials). Output is discovery/extra_watch_<date>.json in the format that
discover.py --extra reads, so scoring, de-duplication against the tracker and the shortlist
stay in one place:

    python -I tools/discover.py --extra-only --extra discovery/extra_watch_<date>.json

Politeness (do not change): one request at a time, a pause between employers, one page of
results per search term, and a host that answers 403 or 429 is skipped for the rest of the run
with no retry. Sites that sit behind a bot check are reported, never worked round. Run it from
your own computer: cloud machines are often refused by Workday.

Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "discovery"
UA = "Mozilla/5.0 (job-hunt-autopilot; personal job search; low volume)"


class NotAllowed(Exception):
    """This source is not used under the repository's source rules."""


class Refused(Exception):
    """The host said no (403/429/bot check). Do not retry it this run."""


def say(text):
    print(str(text).encode("ascii", "replace").decode(), flush=True)


def ssl_context():
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    return ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()


def fetch_json(url, body=None, timeout=25):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Accept": "application/json",
        **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as err:
        if err.code in (401, 403, 429, 503):
            raise Refused(f"HTTP {err.code}") from None
        raise
    try:
        return json.loads(raw)
    except ValueError:
        raise Refused("not JSON (bot check page?)") from None


# ---------- posted-date helpers ----------

def ago_to_date(text, today):
    """Workday 'Posted Today' / 'Posted Yesterday' / 'Posted 3 Days Ago' / '30+ Days Ago'."""
    t = (text or "").lower()
    if "today" in t:
        return today, False
    if "yesterday" in t:
        return today - dt.timedelta(days=1), False
    m = re.search(r"(\d+)(\+?)\s*day", t)
    if m:  # '30+' means at least 31 days: dropped by the default 30-day rule
        return today - dt.timedelta(days=int(m[1]) + (1 if m[2] else 0)), bool(m[2])
    return None, False


def iso_to_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):  # Lever: milliseconds since epoch
        return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).date()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value))
    return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None


def row(emp, title, location, posted, url, note=""):
    return {"site": f"career-site:{emp['system']}", "company": emp["name"], "title": title or "",
            "location": location or "", "posted": posted.isoformat() if posted else "",
            "url": url or "", "description": note}


# ---------- parsers (pure functions, tested by --test) ----------

def parse_workday(emp, data, today):
    base = f"https://{emp['host']}/{emp['site']}"
    out = []
    for job in data.get("jobPostings") or []:
        posted, plus = ago_to_date(job.get("postedOn"), today)
        note = "Workday shows 30+ days: check the original date" if plus else ""
        out.append(row(emp, job.get("title"), job.get("locationsText"), posted,
                       base + (job.get("externalPath") or ""), note))
    return out


def parse_greenhouse(emp, data, today):
    return [row(emp, j.get("title"), (j.get("location") or {}).get("name"),
                iso_to_date(j.get("first_published") or j.get("updated_at")), j.get("absolute_url"),
                "" if j.get("first_published") else "date is last update, not first posting")
            for j in data.get("jobs") or []]


def parse_lever(emp, data, today):
    return [row(emp, j.get("text"), (j.get("categories") or {}).get("location"),
                iso_to_date(j.get("createdAt")), j.get("hostedUrl")) for j in data or []]


def parse_ashby(emp, data, today):
    return [row(emp, j.get("title"), j.get("location"), iso_to_date(j.get("publishedAt")),
                j.get("jobUrl")) for j in data.get("jobs") or []]


# ---------- fetchers ----------

DOCUMENTED = ("greenhouse", "lever", "ashby")


def watch(emp, terms, today, workday_ok=False):
    system = emp["system"]
    if system == "workday" and not workday_ok:
        raise NotAllowed("Workday page feed not approved in config (workday_page_feed)")
    if system not in DOCUMENTED + ("workday",):
        raise NotAllowed(f"{system}: no documented public feed; check this employer by hand")
    if system == "workday":
        tenant = emp.get("tenant") or emp["host"].split(".")[0]
        url = f"https://{emp['host']}/wday/cxs/{tenant}/{emp['site']}/jobs"
        rows = []
        for i, term in enumerate(emp.get("terms") or terms):
            if i:
                time.sleep(2)
            body = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": term}
            rows += parse_workday(emp, fetch_json(url, body), today)
        return rows
    if system == "greenhouse":
        return parse_greenhouse(emp, fetch_json(
            f"https://boards-api.greenhouse.io/v1/boards/{emp['board']}/jobs"), today)
    if system == "lever":
        return parse_lever(emp, fetch_json(
            f"https://api.lever.co/v0/postings/{emp['company']}?mode=json"), today)
    if system == "ashby":
        return parse_ashby(emp, fetch_json(
            f"https://api.ashbyhq.com/posting-api/job-board/{emp['board']}"), today)
    raise ValueError(f"unknown system {system!r}")


def self_test():
    today = dt.date(2026, 12, 5)
    wd = {"name": "KSB", "system": "workday", "host": "ksb.wd3.myworkdayjobs.com",
          "site": "KSB_ExternalCareerSite"}
    r = parse_workday(wd, {"jobPostings": [
        {"title": "Project Manager for Defence Development Orders", "locationsText": "Pimpri",
         "externalPath": "/job/Pimpri/Project-Manager_JR_30997", "postedOn": "Posted 3 Days Ago"},
        {"title": "Old", "externalPath": "/job/x", "postedOn": "Posted 30+ Days Ago"}]}, today)
    assert r[0]["posted"] == "2026-12-02" and r[0]["url"].endswith("KSB_ExternalCareerSite/job/Pimpri/Project-Manager_JR_30997")
    assert "30+" in r[1]["description"] and r[1]["posted"] == "2026-11-04"
    gh = parse_greenhouse({"name": "X", "system": "greenhouse"}, {"jobs": [
        {"title": "PM", "location": {"name": "Pune"}, "updated_at": "2026-12-01T10:00:00-05:00",
         "absolute_url": "https://x/1"}]}, today)
    assert gh[0]["posted"] == "2026-12-01" and gh[0]["location"] == "Pune"
    lv = parse_lever({"name": "Y", "system": "lever"}, [
        {"text": "Program Manager", "createdAt": 1796342400000, "hostedUrl": "https://y/2",
         "categories": {"location": "Mumbai"}}], today)
    assert lv[0]["posted"] == "2026-12-04"
    for emp, ok in ((wd, False), ({"name": "S", "system": "smartrecruiters"}, True)):
        try:
            watch(emp, ["x"], today, workday_ok=ok)
        except NotAllowed:
            pass
        else:
            raise AssertionError(emp["system"])
    ab = parse_ashby({"name": "A", "system": "ashby"}, {"jobs": [
        {"title": "PMO Lead", "location": "Remote", "publishedAt": "2026-11-29", "jobUrl": "u"}]}, today)
    assert ab[0]["posted"] == "2026-11-29"
    say("self-test passed (4 parsers; Workday needs approval, SmartRecruiters not read)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(TOOLS / "ats_watch_config.json"))
    ap.add_argument("--days", type=int, default=30, help="drop postings older than this (30-day rule)")
    ap.add_argument("--only", default="", help="comma-separated employer names")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        self_test()
        return

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        sys.exit(f"No {cfg_path.name}. Copy tools/ats_watch_config.example.json to it and edit.")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    only = {s.strip().lower() for s in args.only.split(",") if s.strip()}
    today = dt.date.today()
    cutoff = today - dt.timedelta(days=args.days)
    pause = max(3, cfg.get("pause_seconds", 5))

    workday_ok = cfg.get("workday_page_feed") == "candidate-approved"
    kept, refused, failed, skipped, old, undated = [], {}, {}, {}, 0, 0
    for n, emp in enumerate(e for e in cfg["employers"] if not only or e["name"].lower() in only):
        host = emp.get("host") or emp["system"]
        if host in refused:
            continue
        if n:
            time.sleep(pause)
        try:
            rows = watch(emp, cfg.get("terms", ["project manager"]), today, workday_ok)
        except NotAllowed as err:
            skipped[emp["name"]] = str(err)
            continue
        except Refused as err:
            refused[host] = str(err)
            say(f"{emp['name']}: refused ({err}); skipped for this run")
            continue
        except Exception as err:  # one employer's change of layout must not stop the run
            failed[emp["name"]] = f"{type(err).__name__}: {err}"
            say(f"{emp['name']}: failed ({failed[emp['name']]})")
            continue
        seen = set()
        for r in rows:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            posted = iso_to_date(r["posted"])
            if posted and posted < cutoff:
                old += 1
                continue
            if not posted:
                undated += 1
            kept.append(r)
        say(f"{emp['name']}: {len(rows)} found, {len(seen)} unique")

    OUT.mkdir(exist_ok=True)
    path = OUT / f"extra_watch_{today.isoformat()}.json"
    path.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8")
    say(f"\n{len(kept)} postings kept ({undated} without a date), {old} older than {args.days} days dropped.")
    if refused:
        say("Refused (no retry): " + "; ".join(f"{h} {why}" for h, why in refused.items()))
    if skipped:
        say("Not read (source rules): " + "; ".join(f"{k} - {v}" for k, v in skipped.items()))
    if failed:
        say("Failed: " + "; ".join(f"{k} {v}" for k, v in failed.items()))
    say(f"Wrote {path.relative_to(ROOT)}. Next: python -I tools/discover.py --extra-only --extra {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
