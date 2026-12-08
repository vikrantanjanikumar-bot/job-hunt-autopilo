"""Find fresh job postings for the candidate and write a ranked shortlist.

Run with the JobSpy environment (outside OneDrive):
    python -I tools\\discover.py

Options:
    --hours N         look back N hours (default: hours_old in discover_config.json)
    --sites a,b       only these sites (indeed, naukri, linkedin, glassdoor)
    --max-searches N  stop after N searches (for a quick test)
    --limit N         max postings in markdown shortlist and seen update (default: shortlist_size)
    --jooble          also run jooble_searches using JOOBLE_API_KEY env var (optional licensed API)
    --all             list postings already shown in an earlier shortlist too

What it does: runs the searches in tools\\discover_config.json through JobSpy, drops
titles that are clearly not project/programme/planning roles, gives each posting a
rough 0-100 pre-score (title, location, employer, domain words, freshness), removes
postings that look like rows already in the tracker (tools\\tracker_index.csv) and
writes discovery\\shortlist_<date>.md and .csv. Same-day reruns get a numeric suffix so
earlier results are preserved.

The pre-score only orders the reading list. "Fit above 50" is still decided by
reading the job description. Run this only for sources and access methods whose current
terms permit automated collection. If permission is unclear or access is blocked, do not
run or retry that source; use saved alerts or manual review instead. Never use a proxy to
bypass a block or rate limit.

LinkedIn guest job search (no login) is ON by default (the repository owner's choice,
6 Dec 2026). "linkedin_guest_search": "off" in discover_config.json switches it off.
LinkedIn's User Agreement (section 8.2) forbids automated access; whoever runs this takes that
risk. At most LINKEDIN_MAX searches a run, never signed in, never applying through LinkedIn.
"""
import argparse
import csv
import datetime as dt
import difflib
import json
import logging
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "discovery"
STOP = {"ltd", "limited", "pvt", "private", "india", "inc", "llc", "group", "the", "co",
        "company", "corporation", "corp", "and", "llp", "plc", "gmbh"}


def say(text):
    print(str(text).encode("ascii", "replace").decode(), flush=True)


def norm(text):
    text = re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower())
    return re.sub(r"\s+", " ", text).strip()


def norm_company(text):
    return " ".join(w for w in norm(text).split() if w not in STOP)


def clean(value):
    """Turn NaN/None into an empty string."""
    if value is None:
        return ""
    text = str(value)
    return "" if text.lower() in ("nan", "nat", "none") else text.strip()


def hits(words, padded):
    return [w for w in words if w in padded]


def next_output_stamp(out, today):
    """Keep same-day reruns from replacing an earlier shortlist."""
    base = today.isoformat()
    candidate = base
    suffix = 2
    while any((out / f"{name}_{candidate}.{ext}").exists()
              for name, ext in (("shortlist", "md"), ("shortlist", "csv"), ("descriptions", "json"))):
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


class JobSpyErrorCapture(logging.Handler):
    """Capture JobSpy API errors that it logs instead of raising."""

    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_posted(text, today):
    """'2026-11-10', '10 Nov', 'Posted 9 days ago', '18 hrs ago', 'today' -> date or None."""
    t = text.lower()
    if not t:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    if re.search(r"today|just now|\d+\s*(hr|hour|min)", t):
        return today
    m = re.search(r"(\d+)\+?\s*day", t)
    if m:
        return today - dt.timedelta(days=int(m[1]))
    m = re.search(r"(\d+)\+?\s*week", t)
    if m:
        return today - dt.timedelta(weeks=int(m[1]))
    m = re.search(r"(\d{1,2})\s*([a-z]{3})", t)
    if m and m[2] in MONTHS:
        d = dt.date(today.year, MONTHS[m[2]], int(m[1]))
        return d if d <= today else d.replace(year=today.year - 1)
    return None


LINKEDIN_OPT_IN = "candidate-accepts-linkedin-terms-risk"
LINKEDIN_MAX = 6


def linkedin_gate(searches, cfg):
    """Drop LinkedIn searches unless the candidate opted in; cap them when he did."""
    li = [s for s in searches if s.get("site") == "linkedin"]
    if not li:
        return searches, ""
    other = [s for s in searches if s.get("site") != "linkedin"]
    if str(cfg.get("linkedin_guest_search", LINKEDIN_OPT_IN)).lower() == "off":
        return other, f"LinkedIn: {len(li)} searches skipped (linkedin_guest_search is off)"
    note = (f"LinkedIn guest search ON (default; LinkedIn's terms forbid automated access - set "
            f"linkedin_guest_search to \"off\" to stop): {min(len(li), LINKEDIN_MAX)} of {len(li)} searches run")
    return other + li[:LINKEDIN_MAX], note


def load_tracker():
    rows = []
    path = TOOLS / "tracker_index.csv"
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="|"):
                rows.append((row["job"], norm_company(row["employer"]), norm(row["role"])))
    return rows


def in_tracker(company, title, tracker):
    comp, ttl = norm_company(company), norm(title)
    if not comp or not ttl:
        return ""
    for job, t_comp, t_ttl in tracker:
        same_comp = comp == t_comp or (
            min(len(comp), len(t_comp)) >= 3
            and (f" {comp} " in f" {t_comp} " or f" {t_comp} " in f" {comp} "))
        if not same_comp:
            continue
        if ttl == t_ttl or (min(len(ttl), len(t_ttl)) >= 8 and (ttl in t_ttl or t_ttl in ttl)) \
                or difflib.SequenceMatcher(None, ttl, t_ttl).ratio() >= 0.8:
            return job
    return ""


def score(title, company, location, description, posted, cfg, today):
    """Return (score, reasons) or (None, why_dropped)."""
    t = f" {title.lower()} "
    c = f" {company.lower()} "
    loc = f" {location.lower()} "
    if hits(cfg["current_employer"], c):
        return None, "current employer"
    bad = hits(cfg["title_exclude"], t)
    if bad:
        return None, f"excluded title word: {bad[0].strip()}"
    reasons = []
    if hits(cfg["title_core"], t):
        pts = 40
        reasons.append("core title")
    elif hits(cfg["title_adjacent"], t):
        pts = 25
        reasons.append("adjacent title")
    else:
        return None, "title not a project/programme/planning role"
    if hits(cfg["title_junior"], t):
        pts -= 15
        reasons.append("junior wording")
    elif hits(cfg["title_senior"], t):
        pts += 8
    for value, places in cfg["location_scores"]:
        if hits(places, loc):
            pts += value
            if value >= 20:
                reasons.append("Home area" if value >= 25 else "Gujarat")
            elif value >= 14:
                reasons.append("Mumbai/Pune/Gulf")
            break
    if hits(cfg["priority_employers"], c):
        pts += 12
        reasons.append("priority employer")
    words = hits(cfg["domain_words"], f" {title.lower()} {description[:4000].lower()} ")
    if words:
        pts += min(12, 3 * len(words))
        reasons.append("domain: " + ", ".join(words[:3]))
    elif not description.strip():
        # Keep description-less boards (e.g. Naukri/LinkedIn) competitive with Indeed snippets.
        pts += 4
        reasons.append("no-desc neutral")
    if posted:
        age = (today - posted).days
        pts += 8 if age <= 1 else 5 if age <= 3 else 2 if age <= 7 else 0
    return max(0, min(100, pts)), "; ".join(reasons)


def _to_float(val):
    try:
        text = clean(val)
        return float(text) if text else None
    except ValueError:
        return None


def _annual_inr(min_amt, max_amt, currency, interval):
    """Return annualized upper-bound INR integer when clearly INR/yearly/monthly, else None."""
    top = max_amt if max_amt is not None else min_amt
    if top is None or top <= 0:
        return None
    cur = (currency or "").strip().upper()
    if cur not in ("", "INR", "RS", "RS."):
        return None
    iv = (interval or "yearly").strip().lower()
    if "month" in iv:
        top *= 12
    elif "week" in iv:
        top *= 52
    elif "hour" in iv:
        top *= 2000
    elif "year" not in iv and "ann" not in iv and iv != "":
        return None
    # Guard against lakh shorthand (e.g. 12 -> 12 LPA) only when explicitly tiny? No, leave raw >= 100000.
    return int(round(top)) if top >= 100000 else None


def format_salary(min_amt, max_amt, currency, interval):
    if min_amt is None and max_amt is None:
        return ""
    lo = str(int(min_amt)) if min_amt is not None and min_amt == int(min_amt) else (str(min_amt) if min_amt is not None else "")
    hi = str(int(max_amt)) if max_amt is not None and max_amt == int(max_amt) else (str(max_amt) if max_amt is not None else "")
    span = f"{lo}-{hi}" if lo and hi and lo != hi else (lo or hi)
    parts = [span]
    if currency:
        parts.append(currency)
    if interval:
        parts.append(interval)
    return " ".join(parts).strip()


def extract_jobspy_row(r, site, search_label, posted):
    min_amt = _to_float(r.get("min_amount"))
    max_amt = _to_float(r.get("max_amount"))
    currency = clean(r.get("currency"))
    interval = clean(r.get("interval"))
    return dict(
        site=site,
        url=clean(r.get("job_url")),
        direct_url=clean(r.get("job_url_direct")),
        title=clean(r.get("title")),
        company=clean(r.get("company")),
        location=clean(r.get("location")),
        industry=clean(r.get("company_industry")),
        salary=format_salary(min_amt, max_amt, currency, interval),
        max_annual_inr=_annual_inr(min_amt, max_amt, currency, interval),
        description=clean(r.get("description")),
        posted=posted,
        search=search_label,
    )


def parse_jooble(data, search_label, today):
    """Parse Jooble REST API JSON response into normalized discover.py rows."""
    out = []
    for item in (data or {}).get("jobs", []):
        if not isinstance(item, dict):
            continue
        url = clean(item.get("link"))
        if not url:
            continue
        out.append(dict(
            site="jooble",
            url=url,
            direct_url="",
            title=clean(item.get("title")),
            company=clean(item.get("company")),
            location=clean(item.get("location")),
            industry="",
            salary=clean(item.get("salary")),
            max_annual_inr=None,
            description=clean(item.get("snippet")),
            posted=parse_posted(clean(item.get("updated")), today),
            search=search_label,
        ))
    return out


def fetch_jooble(searches, api_key, today, pause_seconds=2):
    """Query Jooble REST API for configured jooble_searches (100 req/day/key documented limit)."""
    rows, errs = [], []
    ctx = ssl.create_default_context()
    for s in searches:
        term = clean(s.get("term"))
        loc = clean(s.get("location"))
        host = clean(s.get("host")) or "jooble.org"
        if not term:
            continue
        req = urllib.request.Request(
            f"https://{host}/api/{api_key}",
            data=json.dumps({"keywords": term, "location": loc}).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "job-hunt-autopilot/1.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            rows.extend(parse_jooble(data, f"jooble: {term} / {loc}", today))
        except (urllib.error.URLError, ValueError) as exc:
            errs.append(f"jooble: '{term}' / {loc}: {exc}")
        time.sleep(max(1, int(pause_seconds or 1)))
    return rows, errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=int)
    ap.add_argument("--sites", default="")
    ap.add_argument("--max-searches", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0,
                    help="max rows in shortlist_<date>.md and seen.json (default: shortlist_size)")
    ap.add_argument("--jooble", action="store_true",
                    help="also query jooble_searches using JOOBLE_API_KEY env var")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--extra", action="append", default=[],
                    help="JSON list of postings read by Firecrawl (Foundit, NaukriGulf); "
                         "keys site, title, company, location, posted, url, description")
    ap.add_argument("--extra-only", action="store_true", help="skip the JobSpy searches")
    ap.add_argument("--international", action="store_true",
                    help="also run international_searches (Nordics, Netherlands, Switzerland, ...)")
    args = ap.parse_args()

    from jobspy import scrape_jobs
    import pandas as pd

    config_path = TOOLS / "discover_config.json"
    if not config_path.exists():
        ap.error("missing tools/discover_config.json; copy tools/discover_config.example.json and set your searches")
    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        ap.error(f"invalid {config_path}: {exc}")
    hours = args.hours or cfg["hours_old"]
    sites = {s.strip().lower() for s in args.sites.split(",") if s.strip()}
    pool = cfg["searches"] + (cfg.get("international_searches", []) if args.international else [])
    searches = [s for s in pool if not sites or s["site"] in sites]
    searches, li_note = linkedin_gate(searches, cfg)
    if li_note:
        say(li_note)
    if args.max_searches:
        searches = searches[:args.max_searches]
    if args.extra_only:
        searches = []
    today = dt.date.today()
    tracker = load_tracker()
    OUT.mkdir(exist_ok=True)
    seen_path = OUT / "seen.json"
    seen = json.loads(seen_path.read_text(encoding="utf-8")) if seen_path.exists() else {}

    found, failures, fails_by_site = {}, [], {}
    for i, s in enumerate(searches, 1):
        site = s["site"]
        if fails_by_site.get(site, 0) >= 2:
            failures.append(f"{site}: skipped '{s['term']}' / {s['location']} (site failed twice)")
            continue
        kw = dict(site_name=[site], search_term=s["term"], location=s["location"],
                  results_wanted=cfg["results_per_search"], hours_old=hours, verbose=0)
        if site in ("indeed", "glassdoor"):
            kw["country_indeed"] = s.get("country", "india")
        error_capture = JobSpyErrorCapture()
        jobspy_logger = logging.getLogger("jobspy")
        jobspy_logger.addHandler(error_capture)
        try:
            df = scrape_jobs(**kw)
        except Exception as exc:  # noqa: BLE001 - keep going with the other searches
            jobspy_logger.removeHandler(error_capture)
            fails_by_site[site] = fails_by_site.get(site, 0) + 1
            failures.append(f"{site}: '{s['term']}' / {s['location']}: {type(exc).__name__}: {str(exc)[:120]}")
            say(f"[{i}/{len(searches)}] {site:8} {s['term']} / {s['location']}: FAILED")
            time.sleep(cfg["pause_seconds"])
            continue
        finally:
            if error_capture in jobspy_logger.handlers:
                jobspy_logger.removeHandler(error_capture)
        if error_capture.messages:
            fails_by_site[site] = fails_by_site.get(site, 0) + 1
            detail = error_capture.messages[0][:120]
            failures.append(f"{site}: '{s['term']}' / {s['location']}: JobSpy error: {detail}")
            say(f"[{i}/{len(searches)}] {site:8} {s['term']} / {s['location']}: FAILED (JobSpy error)")
            time.sleep(cfg["pause_seconds"])
            continue
        fails_by_site[site] = 0
        say(f"[{i}/{len(searches)}] {site:8} {s['term']} / {s['location']}: {len(df)} rows")
        for _, r in df.iterrows():
            url = clean(r.get("job_url"))
            if url and url not in found:
                posted = pd.to_datetime(r.get("date_posted"), errors="coerce")
                found[url] = extract_jobspy_row(
                    r, site, f"{s['term']} / {s['location']}",
                    None if pd.isna(posted) else posted.date(),
                )
        time.sleep(cfg["pause_seconds"])

    if args.jooble and not args.extra_only:
        api_key = os.environ.get("JOOBLE_API_KEY", "").strip() or clean(cfg.get("jooble_api_key"))
        j_searches = cfg.get("jooble_searches", [])
        if api_key and j_searches:
            j_rows, j_errs = fetch_jooble(j_searches, api_key, today, cfg.get("pause_seconds", 2))
            failures.extend(j_errs)
            say(f"jooble: {len(j_rows)} rows from {len(j_searches)} searches")
            for row in j_rows:
                if row["url"] not in found:
                    found[row["url"]] = row
        elif args.jooble:
            say("jooble: skipped (set JOOBLE_API_KEY env var and jooble_searches in discover_config.json)")

    for extra in args.extra:
        rows = json.loads(Path(extra).read_text(encoding="utf-8"))
        say(f"extra {Path(extra).name}: {len(rows)} postings")
        for r in rows:
            url = clean(r.get("url"))
            if url and url not in found:
                found[url] = dict(
                    site=clean(r.get("site")) or "extra", url=url,
                    direct_url=clean(r.get("direct_url")),
                    title=clean(r.get("title")),
                    company=clean(r.get("company")),
                    location=clean(r.get("location")),
                    industry=clean(r.get("industry")),
                    salary=clean(r.get("salary")),
                    max_annual_inr=r.get("max_annual_inr"),
                    description=clean(r.get("description")),
                    posted=parse_posted(clean(r.get("posted")), today),
                    search=clean(r.get("search")) or Path(extra).name,
                )

    kept, dropped, dupes, seen_before, by_key = [], {}, [], 0, set()
    for job in found.values():
        pts, why = score(job["title"], job["company"], job["location"], job["description"],
                         job["posted"], cfg, today)
        if pts is None:
            dropped[why.split(":")[0]] = dropped.get(why.split(":")[0], 0) + 1
            continue
        key = (norm_company(job["company"]), norm(job["title"]))
        if key in by_key:
            continue
        by_key.add(key)
        job.update(score=pts, why=why)
        match = in_tracker(job["company"], job["title"], tracker)
        if match:
            job["tracker"] = match
            dupes.append(job)
            continue
        if not args.all and seen.get(job["url"], str(today)) != str(today):
            seen_before += 1
            continue
        kept.append(job)
    kept.sort(key=lambda j: (-j["score"], j["company"].lower()))
    limit = args.limit or cfg["shortlist_size"]
    top = kept[:limit]
    # Mark seen only for postings surfaced in shortlist_<date>.md so truncated overflow stays discoverable.
    for j in top:
        seen.setdefault(j["url"], str(today))
    seen_path.write_text(json.dumps(seen, indent=0), encoding="utf-8")

    stamp = today.isoformat()
    output_stamp = next_output_stamp(OUT, today)
    with (OUT / f"shortlist_{output_stamp}.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["score", "title", "company", "location", "posted", "site", "salary",
                    "industry", "why", "url", "direct_url", "found by search"])
        for j in kept:
            w.writerow([j["score"], j["title"], j["company"], j["location"], j["posted"] or "",
                        j["site"], j.get("salary", ""), j.get("industry", ""),
                        j["why"], j["url"], j.get("direct_url", ""), j["search"]])

    # Descriptions (Naukri and Indeed supply them; LinkedIn does not) for the fit-ranking read.
    (OUT / f"descriptions_{output_stamp}.json").write_text(json.dumps(
        [dict(score=j["score"], title=j["title"], company=j["company"], location=j["location"],
              site=j["site"], url=j["url"], direct_url=j.get("direct_url", ""),
              salary=j.get("salary", ""), max_annual_inr=j.get("max_annual_inr"),
              industry=j.get("industry", ""), posted=str(j["posted"] or ""),
              description=j["description"])
         for j in kept], ensure_ascii=False, indent=1), encoding="utf-8")

    lines = [f"# Discovery shortlist - {stamp}", "",
             f"{len(searches)} searches, last {hours} hours: {len(found)} postings found, "
             f"{len(kept)} new and relevant by title, {len(dupes)} probably already in the tracker, "
             f"{seen_before} shown in an earlier shortlist.", "",
             "The score only orders the reading list (title, location, employer, domain words, "
             "freshness). Read the job description before deciding fit above 50.", "",
             "| Score | Role | Employer | Location | Posted | Site | Why |", "|---|---|---|---|---|---|---|"]
    for j in top:
        role = j["title"].replace("|", "/")
        lines.append(f"| {j['score']} | [{role}]({j['url']}) | {j['company'].replace('|', '/') or '-'} | "
                     f"{j['location'].replace('|', '/') or '-'} | {j['posted'] or '-'} | {j['site']} | {j['why']} |")
    if len(kept) > len(top):
        lines += ["", f"{len(kept) - len(top)} more, lower-scored, are in shortlist_{output_stamp}.csv."]
    if dupes:
        lines += ["", "## Probably already in the tracker (check the Job ID row before skipping)", ""]
        lines += [f"- {j['tracker']}: {j['title']} - {j['company']} ({j['site']})" for j in dupes[:30]]
    if dropped:
        lines += ["", "## Dropped by title", ""] + [f"- {k}: {v}" for k, v in sorted(dropped.items())]
    if failures:
        lines += ["", "## Searches that failed", ""] + [f"- {f}" for f in failures]
    (OUT / f"shortlist_{output_stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    say(f"\n{len(found)} found, {len(kept)} new and relevant, {len(dupes)} in tracker, "
        f"{seen_before} seen before, {len(failures)} failed searches")
    for j in top[:15]:
        say(f"  {j['score']:3} | {j['title'][:55]} | {j['company'][:28]} | {j['location'][:28]} | {j['site']}")
    say(f"Shortlist: {OUT / ('shortlist_' + output_stamp + '.md')}")


if __name__ == "__main__":
    main()
