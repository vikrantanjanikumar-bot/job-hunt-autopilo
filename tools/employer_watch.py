"""Low-cost employer watch. Run after daily discovery. Outputs are private and discovery-only."""
import csv
import datetime as dt
import html
import json
import os
from pathlib import Path
from collections import Counter
import re
import shutil
import sys
import tempfile
import time
from urllib.parse import urlencode, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ats_watch
import discover
import hunter
import employer_pages
import issuer_watch
import posting_guard

ROOT = HERE.parent
OUT = ROOT / "discovery"
REPORTS = ROOT / "codex_runs" / "employer_watch"
# Verified against the corresponding watchlist URLs. Never request arbitrary CSV links.
FEEDS = {}


def with_directory(targets, path):
    """Join by exact employer label. Preserve source links and unmatched new targets."""
    portals = {}
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                name = row["employer"].strip().casefold()
                url = row["careers_url"].strip()
                if name in portals and portals[name] != url:
                    raise ValueError("conflicting portal links")
                portals[name] = url
    return [dict(t, careers_url=portals.get(t["employer"].strip().casefold(), "")) for t in targets]


def feed(row):
    for url in (row.get("careers_url"), row.get("latest_source_or_portal_url")):
        if not url:
            continue
        try:
            link = urlsplit(url)
        except ValueError:
            continue
        slug = link.path.strip("/").split("/")[0]
        host = link.netloc
        if host == "careers.smartrecruiters.com":
            host = "jobs.smartrecruiters.com"
        if link.scheme == "https" and slug in FEEDS.get(host, set()):
            return host, slug


def read_feed(key, employer, since, fetch=ats_watch.fetch_json, pause=time.sleep):
    host, slug = key
    if slug not in FEEDS.get(host, set()):
        raise ValueError("unverified feed")
    if host == "jobs.lever.co":
        data = fetch(f"https://api.lever.co/v0/postings/{slug}?mode=json")
        if not isinstance(data, list):
            raise ValueError("unexpected Lever response")
        return ats_watch.parse_lever({"system": "lever", "name": employer}, data, since)
    offset, jobs = 0, {}
    while True:
        query = urlencode(dict(limit=100, offset=offset, destination="PUBLIC",
                               releasedAfter=since.isoformat() + "T00:00:00.000+0000"))
        data = fetch(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?{query}")
        page, total = data["content"], int(data["totalFound"])
        previous = len(jobs)
        for item in page:
            uid = str(item["id"])
            if not re.fullmatch("[a-zA-Z0-9-]+", uid):
                raise ValueError("invalid ID")
            loc = item.get("location") or {}
            location = ", ".join(str(loc[k]) for k in ("city", "region", "country") if loc.get(k))
            jobs[uid] = dict(site="career-site:smartrecruiters", company=employer,
                title=item["name"], location=location, posted=(item.get("releasedDate") or "")[:10],
                requisition_id=item.get("refNumber") or "",
                url=f"https://jobs.smartrecruiters.com/{slug}/{uid}", description="")
        offset += len(page)
        if offset >= total and len(jobs) >= total:
            return list(jobs.values())
        if previous == len(jobs) or offset >= total:
            raise ValueError("incomplete or repeated page")
        pause(3)


def due(last, today):
    return not last or (today - dt.date.fromisoformat(last)).days >= 2


def inputs(since, today):
    rows, errors, files = {}, [], []
    for p in sorted(OUT.glob("*.json")):
        m = re.fullmatch(r"(?:extra_(?!employer_watch_).*|descriptions_)(\d{4}-\d\d-\d\d)(?:_\d+)?\.json", p.name)
        if not m or not since <= dt.date.fromisoformat(m[1]) <= today:
            continue
        try:
            health = p.with_suffix(".health.json")
            if health.exists() and json.loads(health.read_text(encoding="utf8")).get("status") == "failed":
                raise ValueError("failed source")
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if not isinstance(data, list):
                raise ValueError("invalid data")
            for item in data:
                if isinstance(item, dict) and item.get("company") and item.get("url"):
                    rows[item["url"]] = dict(company=item["company"], location=item.get("location") or "")
            files.append(p.name)
        except (OSError, ValueError, TypeError, AttributeError):
            errors.append(p.name)
    return list(rows.values()), files, errors


def _temp_dir(path):
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "jobhunt"
    try:
        base.mkdir(parents=True, exist_ok=True)
        return base
    except OSError:
        return path.parent


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=_temp_dir(path), suffix=".tmp", delete=False, mode="w", encoding="utf8") as f:
            f.write(text)
            tmp_path = Path(f.name)
        for attempt in range(5):
            try:
                tmp_path.replace(path)
                tmp_path = None
                return
            except OSError as exc:
                if getattr(exc, "winerror", None) == 17 or exc.errno == 18:  # cross-device link
                    shutil.copyfile(tmp_path, path)
                    return
                if attempt == 4:
                    raise
                time.sleep(0.15 * (attempt + 1))
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def page_host(row):
    # Only configured hosts may be read. Directory URLs are never fetched.
    for site, company in employer_pages.HOSTS.items():
        if company.casefold() == row["employer"].strip().casefold():
            return site
    if row["employer"].startswith("Tata Electronics"):
        return "careers.tataelectronics.com"
    try:
        host = urlsplit(row.get("careers_url", "")).hostname
    except ValueError:
        return None
    return host if host in employer_pages.HOSTS else None


def smart_details(rows, fetch=ats_watch.fetch_json, pause=time.sleep):
    """Fetch descriptions only for shortlisted public feed rows."""
    tracker = discover.load_tracker()
    paused = False
    for row in rows:
        if row.get("site") != "career-site:smartrecruiters" or row.get("description"):
            continue
        match = re.fullmatch(r"https://jobs\.smartrecruiters\.com/([\w-]+)/([a-zA-Z0-9-]+)", row["url"])
        if not match or match[1] not in FEEDS["jobs.smartrecruiters.com"]:
            row["detail_check"] = "invalid posting URL"
            continue
        slug, uid = match.groups()
        prior = discover.in_tracker(row["company"], row["title"], tracker, row)
        if prior:
            row["tracker_check"] = prior
            if not prior.startswith(("review ", "elsewhere ")):
                row["detail_check"] = "already tracked"
                continue
        if paused:
            row["detail_check"] = "provider paused"
            continue
        pause(3)
        try:
            data = fetch(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{uid}")
            if (str(data["id"]) != uid or data["company"]["identifier"].lower() != slug.lower()
                    or discover.norm(data["name"]) != discover.norm(row["title"])):
                row["detail_check"] = "identity mismatch"
                continue
            if data.get("active") is not True:
                row["detail_check"] = "inactive or unconfirmed"
                continue
            sections = data["jobAd"]["sections"]
            body = sections["jobDescription"]["text"]
            if not body:
                row["detail_check"] = "empty duties"
                continue
            markup = "\n".join([body] + [(sections.get(k) or {}).get("text") or ""
                                         for k in ("qualifications", "additionalInformation")]
                               + rights_lines((sections.get("companyDescription") or {}).get("text")))
            text, findings = posting_guard.guard(markup, "html")
            if "review before continuing" in posting_guard.verdict(findings):
                row["detail_check"] = "posting guard review"
            elif len(text.strip()) < 200:
                row["detail_check"] = "insufficient text"
            else:
                row.update(description=text, detail_check="read")
        except ats_watch.Refused:
            paused = True
            row["detail_check"] = "provider refused"
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            row["detail_check"] = "unavailable: " + type(exc).__name__


def rights_lines(markup):
    """Work-permit lines from the company text. Some employers (Ramboll) state "no sponsorship" only there."""
    plain = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<(?:br|/p|/li|/h\d|/div)[^>]*>", "\n", markup or "")))
    return ["<p>" + html.escape(line.strip()) + "</p>" for line in plain.split("\n")
            if re.search(r"(?i)sponsorship|citizen|authori[sz]ed to work|right to work|work permit|\bvisas?\b|clearance", line)]


def scan_status(result):
    if result["error"]:
        if result["terms"]:
            return "partial"
        if result["error"] == "unrecognized listing":
            return "unrecognized layout"
        if result["error"] == "browser-built listing":
            return "browser-built list (robots blocks feed) - read with Firecrawl or browser"
        if result["error"] in {"ReadTimeout", "ConnectTimeout", "ConnectionError"}:
            return "connection failure"
        return "unavailable"
    return "listings" if result["rows"] else "zero openings returned"


def coverage(row, direct, pages):
    host = page_host(row)
    if host in pages:
        result = pages[host]
        status = scan_status(result) + f" - first page {len(result['terms'])}/{len(employer_pages.terms_for(host))} searches, {result['rows']} listings"
        return status + (" - " + result["error"] if result["error"] else "")
    return direct.get(feed(row), "no supported feed")


def portal_candidates(folder, today, since, names, cfg, seen, inventory):
    import portal_search

    def eligible(row):
        location = (row.get("location") or "").casefold()
        return row["url"] not in seen and (
            employer_pages.in_area(location, cfg)
            or re.search(r"\b(?:india|bangalore|bengaluru|mumbai|hyderabad|pune|chennai|ahmedabad|dubai|abu dhabi|riyadh|doha|muscat)\b", location)
        )

    # Thirty days: an opening that is still listed counts even if this employer was added, or
    # failed, after it was posted. URLs already handed over stay out through `seen`.
    start = min(since, today - dt.timedelta(days=30))
    data = portal_search.scan(folder, today, start, eligible, names)
    tracker = discover.load_tracker()
    jobs, health = {}, {}
    for company, (status, rows) in data.items():
        health[company] = status
        inventory.extend(rows)
        for job in rows:
            if not eligible(job):
                continue
            posted = ats_watch.iso_to_date(job["posted"])
            if posted and (posted < start or posted > today):
                continue
            if job.get("expires") and job["expires"] < str(today):
                continue
            if job.get("detail_check") == "listing only":
                continue
            match = discover.in_tracker(company, job["title"], tracker, job)
            if match:
                job["tracker_check"] = match
                if not match.startswith(("review ", "elsewhere ")):
                    continue
            jobs[job["url"]] = job
    return jobs, health


def portal_summary(status):
    if status["error"] and not status["terms"]:
        return "unavailable - " + status["error"]
    label = "partial" if status["error"] else "sample" if status["sample"] else "search complete"
    return f"{label} - {status['rows']} listings, {status['details'].get('read', 0)} descriptions"


def merge_descriptions(candidates, verified_input, seen, today):
    """Keep candidate metadata and forward newly recovered, guarded JDs."""
    by_url = {r["url"]: dict(r) for r in candidates}
    for row in verified_input:
        url = row.get("url")
        if not url or row.get("enrichment_status") != "read" or len((row.get("description") or "").strip()) < 200:
            continue
        old = by_url.get(url)
        if old is None:
            if url not in seen:
                by_url[url] = dict(row)
            continue
        if any(old.get(k) and row.get(k) and old[k] != row[k]
               for k in ("company", "title", "requisition_id", "location")):
            continue
        for k in ("posted", "expires", "requisition_id"):
            if row.get(k) and not old.get(k):
                old[k] = row[k]
        if len((old.get("description") or "").strip()) < 200:
            old.update(description=row["description"], enrichment_status="read", detail_check="read")
    return [r for r in by_url.values() if not r.get("expires") or r["expires"] >= str(today)]


def main(expand=False):
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    REPORTS.mkdir(parents=True, exist_ok=True)
    state_file = REPORTS / "state.json"
    state = json.loads(state_file.read_text(encoding="utf8")) if state_file.exists() else {}
    summary = REPORTS / f"summary_{today}.json"
    path = OUT / f"extra_employer_watch_{today}.json"
    resume = expand and state.get("last") == str(today)
    previous = json.loads(summary.read_text(encoding="utf8")) if resume else {}
    preserved = json.loads(path.read_text(encoding="utf8")) if resume else []
    if not resume and not due(state.get("last"), today):
        print("Employer coverage already checked. Next:", state["next"])
        queue = REPORTS / "fallback_queue.json"
        if queue.exists():
            import hunter_fallback
            print(json.dumps(hunter_fallback.collect(queue, today)))
        return
    last = dt.date.fromisoformat(state["last"]) if state.get("last") else today - dt.timedelta(days=2)
    since = min(last, today - dt.timedelta(days=2))
    watchlist = sorted(OUT.glob("company_portal_watchlist*.csv"))[-1]
    with watchlist.open(encoding="utf-8-sig", newline="") as f:
        targets = with_directory(csv.DictReader(f), OUT / "employer_portals.csv")
    names = list({t["employer"].strip().casefold(): t["employer"].strip()
                  for t in targets if t["employer"].strip()}.values())
    if not names:
        raise ValueError("empty watchlist")
    cfg = json.loads((HERE / "discover_config.json").read_text(encoding="utf8"))
    postings, files, errors = inputs(since, today)
    link_file = OUT / "issuer_links.csv"
    issuers = issuer_watch.read(link_file) if link_file.exists() else []
    aliases = {r["employer"]:r["target"] for r in issuers if r["priority"] and r["target"] != r["employer"]}
    stats = hunter.monitor(dict(priority_employers=names, employer_aliases=aliases,
                               location_scores=cfg["location_scores"]),
                           postings, discover.norm)
    matches = {discover.norm(s["employer"]): s["input_matches"] for s in stats}
    direct, scanned, paused, jobs = {}, {}, set(), {}
    if resume:
        scanned.update(previous["direct_feed_rows"])
        errors.extend(previous["errors"])
    inventory_path = REPORTS / f"vacancies_{today}.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf8")) if resume and inventory_path.exists() else []
    checkpoints = state.setdefault("successful", {})
    for row in targets:
        key = feed(row)
        if not key or key in direct:
            continue
        host, slug = key
        if slug in scanned:
            direct[key] = f"read {scanned[slug]}"
            continue
        if resume and any(e.startswith(slug + ":") for e in errors):
            direct[key] = "failed earlier"
            paused.add(host)
            continue
        if host in paused:
            direct[key] = "provider paused"
            continue
        start = min(since, dt.date.fromisoformat(checkpoints.get(slug, str(since))))
        try:
            if direct:
                time.sleep(3)
            results = read_feed(key, row["employer"], start)
            inventory.extend(results)
            scanned[slug] = len(results)
            direct[key] = f"read {len(results)}"
            for job in results:
                posted = ats_watch.iso_to_date(job["posted"])
                if posted and posted < start:
                    continue
                score, _ = discover.score(job["title"], job["company"], job["location"], "",
                                          posted, cfg, today)
                if score is not None and job["url"]:
                    jobs[job["url"]] = job
            checkpoints[slug] = str(today)
        except Exception as exc:
            checkpoints.setdefault(slug, str(start))
            errors.append(slug + ": " + type(exc).__name__)
            direct[key] = "failed"
            if isinstance(exc, ats_watch.Refused):
                paused.add(host)
    import portal_search
    import hunter_enrichment
    identification_targets = {r["employer"]: r["careers_url"] for r in targets
                              if r.get("careers_url") and r["employer"] not in portal_search.SITES
                              and not feed(r) and not page_host(r)
                              and not portal_search.platform(r["careers_url"])}
    identification_targets.update({n: portal_search.LANDINGS[n] for n in names
                                   if n in portal_search.LANDINGS and n not in portal_search.SITES})
    identified = hunter_enrichment.identify_portals(identification_targets, REPORTS)
    page_jobs, pages = employer_pages.scan(REPORTS, today, cfg, since)
    page_cache = REPORTS / f"pages_{today}.json"
    if page_cache.exists():
        for page in json.loads(page_cache.read_text(encoding="utf8")).values():
            inventory.extend(page["jobs"])
    jobs.update(page_jobs)
    for host, result in pages.items():
        if result["error"]:
            errors.append(host + ": " + result["error"])
    import portal_search
    # Every directory employer on a supported platform is read by that platform's standard reader.
    directory_names, browser_only = portal_search.register_directory(OUT / "careers_directory.csv")
    workday_names = portal_search.register_workday_config(HERE / "ats_watch_config.json")
    portal_names = list(dict.fromkeys(names + directory_names + workday_names))
    portal_jobs, portals = portal_candidates(REPORTS, today, since, portal_names, cfg, state.get("seen", {}), inventory)
    jobs.update(portal_jobs)
    for company, status in portals.items():
        if status["error"]:
            errors.append(company + ": " + status["error"])
    existing = {issuer_watch.key(company) for company, status in portals.items() if status["terms"]}
    existing |= {issuer_watch.key(r["employer"]) for r in targets if feed(r) or page_host(r)}
    notes, issuer_stats = issuer_watch.monitor(OUT, REPORTS, today, existing)
    with (REPORTS / f"coverage_{today}.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["employer", "source type", "direct scan", "recent input mentions", "careers_url", "issuer page check"])
        for row in targets:
            portal = portals.get(row["employer"])
            result = portal_summary(portal) if portal else coverage(row, direct, pages)
            writer.writerow([row["employer"], row["portal_type"], result,
                             matches.get(discover.norm(row["employer"]), 0), row["careers_url"], notes.get(issuer_watch.key(row["employer"]), "")])
    recent = {url: day for url, day in state.get("seen", {}).items()
              if (today - dt.date.fromisoformat(day)).days <= 60}
    new = [job for url, job in jobs.items() if url not in recent]
    smart_details(new)
    employer_pages.details(new, pages, today, cfg)
    new = list({job["url"]: job for job in preserved + new}.values())
    detail_status = Counter(r["detail_check"] for r in new if "detail_check" in r)
    new = [r for r in new if not r.get("expires") or r["expires"] >= str(today)]
    import portal_search
    import hunter_fallback
    fallback_file = REPORTS / "fallback_queue.json"
    gap_report = dict(portal_searches=portals, browser_only_employers=browser_only)
    queued = hunter_fallback.enqueue(fallback_file, hunter_fallback.gaps(gap_report, pages), today)
    alternate = hunter_fallback.collect(fallback_file, today) if queued["tasks"] else {}
    alternate_file = REPORTS / "fallback_vacancies.json"
    if alternate_file.exists():
        inventory.extend(json.loads(alternate_file.read_text(encoding="utf8")))
    inventory_count = portal_search.save_inventory(REPORTS, today, inventory + new)
    inventory_file = REPORTS / f"vacancies_{today}.json"
    complete_inventory = json.loads(inventory_file.read_text(encoding="utf8"))
    approved_hosts = {urlsplit(u).hostname for u in portal_search.LANDINGS.values()}
    approved_hosts.update(site[1] for site in portal_search.SITES.values())
    approved_hosts.update(employer_pages.HOSTS)
    approved_hosts.update(FEEDS)
    enrichment = hunter_enrichment.enrich(complete_inventory, REPORTS, approved_hosts)
    # Keep pre-enrichment evidence separately; create the downstream evidence handoff.
    handoff = hunter_enrichment.handoff(complete_inventory, REPORTS / "handoff", today)
    evidence = json.loads((REPORTS / "handoff" / "ready_for_verifier.json").read_text(encoding="utf8"))
    new = merge_descriptions(new, evidence, recent, today)
    detail_status = Counter(r["detail_check"] for r in new if "detail_check" in r)
    save(path, new)
    save(REPORTS / f"page_health_{today}.json", pages)
    next_day = str(today + dt.timedelta(days=2))
    report = dict(inventory_rows=inventory_count, portal_searches=portals, directory_platform_employers=len(directory_names), browser_only_employers=browser_only, issuer_checks=issuer_stats, rows=len(targets), distinct_names=len(names), inputs=files,
                  matches=sum(matches.get(discover.norm(n), 0)>0 for n in names),
                  linked_rows=sum(bool(t["careers_url"]) for t in targets), direct_feed_rows=scanned,
                  page_hosts_read=sum(bool(x["terms"]) for x in pages.values()),
                  page_status=Counter(map(scan_status, pages.values())),
                  detail_reads=detail_status, page_hosts_configured=len(pages), page_listings=sum(x["rows"] for x in pages.values()),
                  errors=sorted(set(errors)), new_candidates=len(new),
                  output=path.name, next=next_day)
    report.update(portal_identification=dict(Counter(x["status"] for x in identified.values())),
                  jd_enrichment=enrichment, evidence_handoff=handoff)
    report.update(fallback_queue=str(fallback_file), fallback_tasks=len(queued["tasks"]),
                  fallback_collection=alternate)
    save(REPORTS / f"summary_{today}.json", report)
    recent.update(dict.fromkeys([*jobs, *(r["url"] for r in new)], str(today)))
    state.update(last=str(today), next=next_day, seen=recent)
    save(state_file, state)
    print(json.dumps(report))


if __name__ == "__main__":
    main(expand="--expand" in sys.argv[1:])
