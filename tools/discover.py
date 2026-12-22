"""Find fresh job postings for the candidate and write a ranked shortlist.

Run with the JobSpy environment (outside OneDrive):
    python -I tools\\discover.py

Options:
    --hours N         look back N hours (default: hours_old in discover_config.json)
    --sites a,b       only these sites (indeed, naukri, linkedin, glassdoor)
    --max-searches N  stop after N searches (for a quick test)
    --limit N         max postings in markdown shortlist and seen update (default: all)
    --jooble          also run jooble_searches using JOOBLE_API_KEY env var (optional licensed API)
    --all             list postings already shown in an earlier shortlist too

What it does: runs the searches in tools\\discover_config.json through JobSpy, drops
titles that are clearly not project/programme/planning roles, gives each posting a
rough 0-100 pre-score (title, location, employer, domain words, freshness), flags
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
from collections import Counter, defaultdict
import json
import logging
import os
import re
import ssl
import time
import urllib.error
import urllib.request
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunter
from jd_check import hard_flags  # noqa: E402  (hard-requirement flags)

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


COOLDOWN_FILE = OUT / "board_cooldown.json"


def cooldown_gate(searches, cfg, now=None, state=None):
    """Drop searches for sites searched less than `site_cooldown_hours` ago (default 3).

    Back-to-back runs (scheduled run, then a manual Hunter run 20 minutes later on 18 Dec 2026)
    got Indeed, Glassdoor and LinkedIn refusing every search. Skipping a recently searched site
    is safer than hitting it again: its results are already in the earlier shortlist.
    Returns (kept searches, notes)."""
    hours = float(cfg.get("site_cooldown_hours", 3))
    now = now or time.time()
    if state is None:
        try:
            state = json.loads(COOLDOWN_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
    recent = {site: ts for site, ts in state.items()
              if isinstance(ts, (int, float)) and now - ts < hours * 3600}
    kept = [s for s in searches if s["site"] not in recent]
    notes = [f"{site}: skipped, searched {round((now - ts) / 60)} min ago (cooldown {hours:g} h; "
             f"its results are in the earlier shortlist; --ignore-cooldown to override)"
             for site, ts in sorted(recent.items()) if any(s["site"] == site for s in searches)]
    return kept, notes


def record_cooldown(sites, now=None):
    try:
        state = json.loads(COOLDOWN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    for site in sites:
        state[site] = now or time.time()
    COOLDOWN_FILE.write_text(json.dumps(state, indent=1), encoding="utf-8")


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


def tracker_tokens():
    # Private cross-board links confirmed by an operator, plus job-specific receipts.
    tokens = defaultdict(set)
    root = TOOLS.parent / "discovery"
    aliases = root / "tracker_board_links.json"
    if aliases.is_file():
        for job, links in json.loads(aliases.read_text(encoding="utf8")).items():
            for url in links:
                token = hunter.board_id(url)
                if token:
                    tokens[job].add(token)
    for path in (root / "receipt_checks").glob("J*.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if not isinstance(item, dict) or item.get("job") != path.stem:
            continue
        req = str(item.get("req") or "")
        domains = item.get("domains") or []
        for platform in ("linkedin", "naukri"):
            if req.isdigit() and any(d in domains for d in (platform+".com", "www."+platform+".com")):
                tokens[path.stem].add(platform+":"+req)
    return tokens


def load_tracker():
    rows = []
    tokens = tracker_tokens()
    path = TOOLS / "tracker_index.csv"
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="|"):
                row["board_ids"] = sorted(tokens.get(row["job"], ()))
                rows.append((row["job"], norm_company(row["employer"]), norm(row["role"]), row))
    return rows


def in_tracker(company, title, tracker, candidate=None):
    comp, ttl = norm_company(company), norm(title)
    possible = ""
    urls = hunter.identity(candidate) if candidate else set()
    for job, t_comp, t_ttl, *details in tracker:
        other = details[0] if details else {}
        if urls.intersection(other.get("board_ids", ())) or urls.intersection(hunter.identity(other)):
            return job
        if not comp or not ttl:
            continue
        if candidate and comp == t_comp and hunter.requisition(candidate):
            if hunter.requisition(candidate) == hunter.requisition(other):
                return job
        same_comp = comp == t_comp or (
            min(len(comp), len(t_comp)) >= 3
            and (f" {comp} " in f" {t_comp} " or f" {t_comp} " in f" {comp} "))
        if not same_comp:
            continue
        if ttl == t_ttl or (min(len(ttl), len(t_ttl)) >= 8 and (ttl in t_ttl or t_ttl in ttl)) \
                or difflib.SequenceMatcher(None, ttl, t_ttl).ratio() >= 0.8:
            if not candidate:
                return job
            if hunter.compare(candidate, other) != "distinct":
                possible = possible or "review " + job
    return possible


def score(title, company, location, description, posted, cfg, today):
    """Return (score, reasons) or (None, why_dropped)."""
    t = " " + " ".join(title.lower().split()) + " "
    c = f" {company.lower()} "
    loc = f" {location.lower()} "
    if hits(cfg["current_employer"], c):
        return None, "current employer"
    if hits(cfg.get("employer_exclude", []), c):
        return None, "excluded employer (IT/banking/consulting)"
    bad = hits(cfg["title_exclude"], t)
    if bad:
        return None, f"excluded title word: {bad[0].strip()}"
    it_words = cfg.get("description_it_words", [])
    if it_words and description.strip():
        body = f" {title.lower()} {description[:6000].lower()} "
        if (len(hits(it_words, body)) >= cfg.get("description_it_min", 3)
                and not hits(cfg["domain_words"] + cfg.get("description_it_exempt", []), body)):
            return None, "IT/software description"
    reasons = []
    if hits(cfg["title_core"], t) or re.search(
        r"\b(?:project co-?ordination|program(?:me)? administrator|planning (?:&|and) control)\b", t
    ):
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
                reasons.append("Home area" if value >= 25 else "Home state")
            elif value >= 14:
                reasons.append("Mumbai/Pune/Gulf")
            break
    if hits(cfg["priority_employers"], c):
        pts += 12
        reasons.append("priority employer")
    words = hits(cfg["domain_words"], f" {title.lower()} {description[:6000].lower()} ")
    if words:
        pts += min(12, 3 * len(words))
        reasons.append("domain: " + ", ".join(words[:3]))
    elif not description.strip():
        # Keep description-less boards (e.g. Naukri/LinkedIn) competitive with Indeed snippets.
        pts += 4
        reasons.append("no-desc neutral")
    if posted and posted <= today:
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
            posted=None,  # update time is not a publication date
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
                    help="max rows in shortlist_<date>.md and seen.json (default: all)")
    ap.add_argument("--jooble", action="store_true",
                    help="also query jooble_searches using JOOBLE_API_KEY env var")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--extra", action="append", default=[],
                    help="JSON list of postings read by Firecrawl (Foundit, NaukriGulf); "
                         "keys site, title, company, location, posted, url, description")
    ap.add_argument("--extra-only", action="store_true", help="skip the JobSpy searches")
    ap.add_argument("--international", action="store_true",
                    help="also run international_searches (Nordics, Netherlands, Switzerland, ...)")
    ap.add_argument("--employers", action="store_true", help="include all configured documented ATS feeds")
    ap.add_argument("--offline", action="store_true", help="skip employer JD reads with --extra-only")
    ap.add_argument("--ignore-cooldown", action="store_true",
                    help="search a board even if it was searched within site_cooldown_hours")
    args = ap.parse_args()
    if args.offline and args.employers:
        ap.error("--offline cannot fetch --employers")
    if args.offline and not args.extra_only:
        ap.error("--offline needs --extra-only")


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
    cooldown_notes = []
    if searches and not args.ignore_cooldown:
        searches, cooldown_notes = cooldown_gate(searches, cfg)
        for note in cooldown_notes:
            say(note)
    if searches:
        from jobspy import scrape_jobs
        import pandas as pd
    today = dt.date.today()
    tracker = load_tracker()
    OUT.mkdir(exist_ok=True)
    seen_path = OUT / "seen.json"
    seen = json.loads(seen_path.read_text(encoding="utf-8")) if seen_path.exists() else {}

    found, failures, fails_by_site = {}, [], {}
    sources, skipped, jd = Counter(), Counter(), Counter()
    mail = {}
    warnings = []
    if li_note:
        warnings.append(li_note)
    warnings.extend(cooldown_notes)

    def collect(row):
        site = row["site"]
        sources[site] += 1
        if not row["url"] or not row["title"]:
            skipped["missing title or URL"] += 1
            return
        try:
            key = hunter.canonical(row["url"])
            if row.get("direct_url"):
                try:
                    hunter.canonical(row["direct_url"])
                except ValueError:
                    row["direct_url"] = ""
                    warnings.append(f"{site}: invalid employer link")
        except ValueError:
            skipped["invalid URL"] += 1
            return
        if key in found:
            skipped["same URL"] += 1
            existing = found[key]
            for field in ("company", "location", "posted", "description", "direct_url",
                          "alert_received", "requisition_id"):
                if not existing.get(field) and row.get(field):
                    existing[field] = row[field]
            return
        found[key] = row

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
            for df in hunter.search_pages(scrape_jobs, kw, error_capture, cfg["pause_seconds"], warnings):
                say(f"[{i}/{len(searches)}] {site}: {len(df)} rows")
                for _, r in df.iterrows():
                    posted = pd.to_datetime(r.get("date_posted"), errors="coerce")
                    collect(extract_jobspy_row(r, site, f"{s['term']} / {s['location']}",
                                               None if pd.isna(posted) else posted.date()))
            fails_by_site[site] = 0
        except Exception as exc:
            fails_by_site[site] = fails_by_site.get(site, 0) + 1
            failures.append(f"{site}: search {i} failed ({type(exc).__name__}: {str(exc)[:160]})")
        finally:
            jobspy_logger.removeHandler(error_capture)
            time.sleep(cfg["pause_seconds"])

    if searches:
        # Start the cooldown for every board actually contacted, failed or not: a site that
        # refused us needs the rest just as much as one that answered.
        record_cooldown({s["site"] for s in searches})

    feeds = {}
    config = TOOLS / "ats_watch_config.json"
    if config.exists():
        try:
            for row in hunter.employer_feeds(config, today, args.employers, feeds):
                row["posted"] = parse_posted(clean(row["posted"]), today)
                row["search"] = "employer feed"
                collect(row)
        except (ValueError, OSError, TypeError, KeyError) as exc:
            failures.append(f"employer config: {type(exc).__name__}")
    elif args.employers:
        failures.append("missing ats_watch_config.json")

    if args.jooble and not args.extra_only:
        api_key = os.environ.get("JOOBLE_API_KEY", "").strip() or clean(cfg.get("jooble_api_key"))
        j_searches = cfg.get("jooble_searches", [])
        if api_key and j_searches:
            j_rows, j_errs = fetch_jooble(j_searches, api_key, today, cfg.get("pause_seconds", 2))
            failures.extend(j_errs)
            say(f"jooble: {len(j_rows)} rows from {len(j_searches)} searches")
            for row in j_rows:
                collect(row)
            if not j_rows:
                warnings.append("jooble: no rows")
        elif args.jooble:
            warnings.append("jooble: skipped (set JOOBLE_API_KEY env var and jooble_searches in discover_config.json)")

    for extra in args.extra:
        try:
            sidecar = Path(extra).with_suffix(".health.json")
            if sidecar.exists():
                stats = json.loads(sidecar.read_text(encoding="utf8"))
                mail[Path(extra).name] = stats
                if stats.get("status") != "ok":
                    warnings.append(f"{Path(extra).name}: {stats.get('status')}")
                if stats.get("status") == "failed":
                    continue  # stale output from before a failed import
            rows = json.loads(Path(extra).read_text(encoding="utf-8-sig"))
            if not isinstance(rows, list):
                raise ValueError
        except (ValueError, OSError, AttributeError) as exc:
            failures.append(f"{Path(extra).name}: input error ({type(exc).__name__})")
            continue
        if not rows:
            warnings.append(f"{Path(extra).name}: zero results")
        for r in rows:
            if not isinstance(r, dict):
                skipped["invalid input row"] += 1
                continue
            site = clean(r.get("site")) or "extra"
            # Older exports tagged the email's timestamp as posted.
            date = r.get("posted")
            if site.startswith("gmail-alert:") and "alert_received" not in r:
                date = None
            try:
                posted = parse_posted(clean(date), today)
            except (ValueError, OverflowError):
                posted = None
                warnings.append(f"{site}: invalid publication date")
            collect(dict(site=site, url=clean(r.get("url")), direct_url=clean(r.get("direct_url")),
                         title=clean(r.get("title")), company=clean(r.get("company")),
                         location=clean(r.get("location")), industry=clean(r.get("industry")),
                         salary=clean(r.get("salary")), max_annual_inr=r.get("max_annual_inr"),
                         description=clean(r.get("description")), posted=posted,
                         alert_received=clean(r.get("alert_received")),
                         requisition_id=hunter.requisition(r),
                         search=clean(r.get("search")) or Path(extra).name))

    kept, dropped, dupes, seen_before = [], {}, [], 0
    groups, urls, reqs = defaultdict(list), set(), set()
    approved = set(cfg.get("employer_jd_hosts", []))
    if not args.offline:
        approved.update(("jobs.lever.co", "jobs.ashbyhq.com", "boards.greenhouse.io",
                         "job-boards.greenhouse.io"))
    else:
        approved.clear()
    paused = set()
    candidates = []
    for job in found.values():
        pts, why = score(job["title"], job["company"], job["location"], job["description"],
                         job["posted"], cfg, today)
        if pts is None:
            dropped[why] = dropped.get(why, 0) + 1
            continue
        candidates.append((pts, job))
    for pts, job in sorted(candidates, key=lambda pair: -pair[0]):
        comp, ttl = norm_company(job["company"]), norm(job["title"])
        req = hunter.requisition(job)
        links = hunter.identity(job)
        if links & urls or (comp and req and (comp, req) in reqs):
            skipped["same direct URL or requisition"] += 1
            continue
        match = in_tracker(job["company"], job["title"], tracker, job)
        if match and not match.startswith("review "):
            job["tracker"] = match
            dupes.append(job)
            continue
        if not args.all and seen.get(job["url"], str(today)) != str(today):
            seen_before += 1
            continue
        notes = [match] if match else []
        if match:
            job["tracker_review"] = match.split(" ", 1)[1]
        if comp and any(hunter.compare(job, other) == "review" for other in groups[comp, ttl]):
            notes.append("possible repost")
        status = "source text (verify)"
        if len(job["description"].strip()) < 200:
            host = hunter.urlsplit(job.get("direct_url") or job["url"]).hostname
            try:
                if host in approved and host not in paused:
                    time.sleep(max(1, cfg.get("pause_seconds", 2)))
                status = hunter.enrich(job, approved - paused, today)
            except Exception as exc:
                paused.add(host)
                status = "JD read failed: " + type(exc).__name__
            if status != "structured JD":
                notes.append("JD pending")
        jd[status] += 1
        if job.get("expires", today) < today:
            skipped["expired"] += 1
            continue
        if job["posted"] and job["posted"] > today:
            job["posted"] = None
        if not job["posted"]:
            notes.append("age unknown")
        elif (today - job["posted"]).days > cfg.get("max_age_days", 30):
            notes.append("older posting: check live status")
        pts, why = score(job["title"], job["company"], job["location"], job["description"],
                         job["posted"], cfg, today)
        flags = hard_flags(job["description"])
        if flags:
            notes.append("FLAG: " + ", ".join(flags))
        job.update(score=pts, why="; ".join([why] + notes), flags=flags, jd_status=status)
        kept.append(job)
        groups[comp, ttl].append(job)
        urls.update(links)
        if comp and req:
            reqs.add((comp, req))
    # Same employer and title as a tracker row with no requisition/location proof that it is a
    # different vacancy: keep it (it may be a new opening) but out of the main reading list, so
    # jobs already applied to do not reappear as new leads (regression seen 14-17 Dec 2026).
    maybe = [j for j in kept if j.get("tracker_review")]
    kept = [j for j in kept if not j.get("tracker_review")]
    maybe.sort(key=lambda j: -j["score"])
    home = [loc for pts, places in cfg.get("location_scores", []) if pts >= 20 for loc in places]
    kept.sort(key=lambda j: (not hits(home, j["location"].lower()), -j["score"], j["company"].lower()))
    limit = args.limit or len(kept)
    top = kept[:limit]
    # Mark seen only for postings surfaced in shortlist_<date>.md so truncated overflow stays discoverable.
    for j in top:
        # A title-only lead must be able to reappear with its full description.
        if j["jd_status"] in ("source text (verify)", "structured JD"):
            seen.setdefault(j["url"], str(today))


    stamp = today.isoformat()
    output_stamp = next_output_stamp(OUT, today)
    skipped.update(dropped)
    skipped.update({"tracker confirmed": len(dupes), "seen before": seen_before})
    for name, status in feeds.items():
        if status.startswith(("failed", "refused", "zero", "provider")):
            warnings.append(f"{name}: {status}")
    if not found:
        warnings.append("No usable inputs. Check source access and parsing.")
    if jd["needs employer page"]:
        warnings.append("Missing JDs require employer verification.")
    monitor_config = dict(cfg)
    watchlists = sorted(OUT.glob("company_portal_watchlist*.csv"))
    if watchlists:
        try:
            with watchlists[-1].open(encoding="utf-8-sig", newline="") as f:
                names = [r["employer"].strip() for r in csv.DictReader(f) if r.get("employer")]
            if not names:
                warnings.append("Employer watchlist empty or missing employer column")
            monitor_config["priority_employers"] = list(cfg.get("priority_employers", [])) + names
        except (OSError, ValueError, csv.Error) as exc:
            warnings.append(f"Employer watchlist unreadable: {type(exc).__name__}")
    health = {"feeds": feeds, "sources": dict(sources), "warnings": warnings + failures, "mail": mail,
              "JD status": dict(jd), "exclusions": dict(skipped),
              "employers": hunter.monitor(monitor_config, found.values(), norm),
              "totals": {"source rows": sum(sources.values()), "unique URLs": len(found),
                         "passed title": len(candidates), "shortlisted": len(kept),
                         "shown": len(top), "unknown date": sum(not j["posted"] for j in kept),
                         "failed searches": len(failures)}}
    hunter.report(OUT, output_stamp, health)
    with (OUT / f"shortlist_{output_stamp}.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["score", "title", "company", "location", "posted", "site", "salary",
                    "industry", "why", "url", "direct_url", "found by search", "flags",
                    "alert_received", "requisition_id", "jd_status"])
        for j in kept + maybe:
            w.writerow([j["score"], j["title"], j["company"], j["location"], j["posted"] or "",
                        j["site"], j.get("salary", ""), j.get("industry", ""),
                        j["why"], j["url"], j.get("direct_url", ""), j["search"], "; ".join(j["flags"]),
                        j.get("alert_received", ""), hunter.requisition(j), j["jd_status"]])

    # Descriptions (Naukri and Indeed supply them; LinkedIn does not) for the fit-ranking read.
    (OUT / f"descriptions_{output_stamp}.json").write_text(json.dumps(
        [dict(score=j["score"], title=j["title"], company=j["company"], location=j["location"],
              site=j["site"], url=j["url"], direct_url=j.get("direct_url", ""),
              salary=j.get("salary", ""), max_annual_inr=j.get("max_annual_inr"),
              industry=j.get("industry", ""), posted=str(j["posted"] or ""),
              alert_received=j.get("alert_received", ""), requisition_id=hunter.requisition(j),
              jd_status=j["jd_status"], review=j["why"], flags=j.get("flags", []), description=j["description"])
         for j in kept], ensure_ascii=False, indent=1), encoding="utf-8")

    lines = [f"# Discovery shortlist - {stamp}", "",
             f"{len(searches)} searches, last {hours} hours: {len(found)} postings found, "
             f"{len(kept)} new and relevant by title, {len(dupes)} probably already in the tracker, "
             f"{len(maybe)} same employer and title as a tracker row (listed separately below), "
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
    if maybe:
        lines += ["", "## Same employer and title as a tracker row - new vacancy or the same one? "
                  "(open the tracker row before applying)", "",
                  "| Tracker | Score | Role | Employer | Location | Posted | Site |", "|---|---|---|---|---|---|---|"]
        lines += [f"| {j['tracker_review']} | {j['score']} | [{j['title'].replace('|', '/')}]({j['url']}) | "
                  f"{j['company'].replace('|', '/') or '-'} | {j['location'].replace('|', '/') or '-'} | "
                  f"{j['posted'] or '-'} | {j['site']} |" for j in maybe]
    if dropped:
        lines += ["", "## Dropped by title", ""] + [f"- {k}: {v}" for k, v in sorted(dropped.items())]
    if failures:
        lines += ["", "## Searches that failed", ""] + [f"- {f}" for f in failures]
    (OUT / f"shortlist_{output_stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if seen:
        seen_path.write_text(json.dumps(seen, indent=0), encoding="utf-8")
    say(f"Health: hunter_health_{output_stamp}.md")
    say(f"\n{len(found)} found, {len(kept)} new and relevant, {len(dupes)} in tracker, "
        f"{len(maybe)} same as a tracker row (separate list), "
        f"{seen_before} seen before, {len(failures)} failed searches")
    for j in top[:15]:
        say(f"  {j['score']:3} | {j['title'][:55]} | {j['company'][:28]} | {j['location'][:28]} | {j['site']}")
    say(f"Shortlist: {OUT / ('shortlist_' + output_stamp + '.md')}")


if __name__ == "__main__":
    main()
