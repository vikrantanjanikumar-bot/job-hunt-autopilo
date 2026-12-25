"""Private public vacancy listing reader. No authentication, browser or model calls."""
import datetime as dt
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

import ats_watch
import discover

PREFIX = {}
HOSTS = {}
# Confirmed non-SuccessFactors hosts (e.g. HTTP 303 -> JS/Phenom landing page); keep out of HOSTS.
NON_SUCCESSFACTORS_HOSTS = {}
TERMS = ("project", "program", "planning", "PMO")


def terms_for(host):
    if host == "southasiacareers.deloitte.com":
        return TERMS + ("capital projects", "infrastructure PMU", "manufacturing excellence", "OpEx")
    return TERMS


def job_path(host, path):
    """SuccessFactors job links: /job/... or one company segment first (/andritz/job/..., /TataPowerDelhi/job/...)."""
    if host in PREFIX:
        return path.startswith(PREFIX[host] + "/job/")
    return bool(re.match(r"(?:/[A-Za-z0-9_-]+)?/job/[^/]", path))


def in_area(text, cfg):
    """Whole-word place match, so 'Indiana' is not read as 'India'."""
    area = (text or "").casefold()
    return any(re.search(r"\b" + re.escape(place.casefold()) + r"\b", area)
               for _, places in cfg["location_scores"] for place in places)


def date_text(text):
    for pattern in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%Y-%m-%d", "%d.%m.%Y", "%d-%b-%Y"):
        try:
            return dt.datetime.strptime(text.strip(), pattern).date().isoformat()
        except ValueError:
            continue
    return ""


def parse(host, html):
    soup = BeautifulSoup(html, "html.parser")
    if re.search(r"captcha|access denied|verify you are human|just a moment|one moment, please",
                 soup.get_text(" ", strip=True), re.I):
        raise ats_watch.Refused("challenge")
    jobs = {}
    for row in soup.select("tr.data-row, div.job-row, li.job-tile, .job-tile-cell"):
        a = row.select_one("a.jobTitle-link[href]")
        if not a:
            continue
        u = urlsplit(urljoin("https://" + host + "/", a["href"]))
        if u.scheme != "https" or u.netloc != host or not job_path(host, u.path):
            continue
        title = a.get_text(" ", strip=True)
        if not title:
            continue
        loc = row.select_one(".jobLocation, .section-field.location")
        stamp = row.select_one(".jobDate, .section-field.date")
        url = "https://" + host + u.path
        jobs[url] = dict(site="career-site:public-list", company=HOSTS[host], title=title,
                         location=re.sub(r"^Location\s*:?[ ]*", "", loc.get_text(" ", strip=True)) if loc else "",
                         posted=date_text(stamp.get_text(strip=True)) if stamp else "",
                         url=url, description="", requisition_id="")
    if not jobs and not re.search(r"no (?:matching )?(?:jobs|results) (?:were )?found|no open positions|0 jobs found",
                                  soup.get_text(" ", strip=True), re.I):
        # Newer SuccessFactors pages build the list in the browser from /services/,
        # which their robots.txt disallows. Say so instead of "unrecognized".
        if soup.select_one('link[href*="/services/rss/job/"]') and not soup.select("a.jobTitle-link"):
            raise ValueError("browser-built listing")
        raise ValueError("unrecognized listing")
    return jobs


def search(host, get=requests.get, pause=time.sleep, completed_terms=()):
    if host not in HOSTS:
        raise ValueError("unknown domain")
    root = "https://" + host
    jobs, completed = {}, []
    def read(path, **kwargs):
        r = get(root + path, timeout=12, headers={"User-Agent": ats_watch.UA},
                allow_redirects=False, **kwargs)
        if r.status_code == 303 and r.headers.get("Location"):
            loc = urljoin(root + path, r.headers["Location"])
            dest = urlsplit(loc)
            if dest.scheme == "https" and dest.netloc == host:
                next_path = dest.path + (f"?{dest.query}" if dest.query else "")
                r = get(root + next_path, timeout=12, headers={"User-Agent": ats_watch.UA},
                        allow_redirects=False, **kwargs)
        if r.status_code == 404 and path == "/robots.txt":
            return ""
        if r.status_code != 200:
            raise ats_watch.Refused("HTTP " + str(r.status_code))
        return r.content.decode("utf-8", "replace")
    try:
        policy = RobotFileParser()
        raw = read("/robots.txt")
        if "<html" in raw.lower():
            raise ats_watch.Refused("robots unreadable")
        policy.parse(raw.splitlines())
        for term in terms_for(host):
            if term in completed_terms:
                continue
            params = {"q": term, "locationsearch": ""}
            url = requests.Request("GET", root + PREFIX.get(host, "") + "/search/", params=params).prepare().url
            if not policy.can_fetch(ats_watch.UA, url):
                raise ats_watch.Refused("robots")
            pause(max(3, policy.crawl_delay(ats_watch.UA) or 0))
            jobs.update(parse(host, read(PREFIX.get(host, "") + "/search/", params=params)))
            completed.append(term)
        return jobs, completed, ""
    except (requests.RequestException, ValueError, ats_watch.Refused) as exc:
        return jobs, completed, type(exc).__name__ if isinstance(exc, requests.RequestException) else str(exc)


def scan(folder, today, cfg, since):
    # Cache completed hosts, including refusals, so a restart won't retry them today.
    file = folder / f"pages_{today}.json"
    cache = json.loads(file.read_text(encoding="utf8")) if file.exists() else {}
    for host in HOSTS:
        prior = cache.get(host, {})
        done = prior.get("terms", [])
        if prior.get("error") or set(done) >= set(terms_for(host)):
            continue
        if cache:
            time.sleep(3)
        jobs, terms, error = search(host, completed_terms=done)
        merged = {r["url"]: r for r in prior.get("jobs", [])}
        merged.update(jobs)
        cache[host] = dict(terms=done + terms, error=error, jobs=list(merged.values()))
        tmp = file.with_suffix(".part")
        tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf8")
        tmp.replace(file)
        print(host, len(terms), len(jobs), error, flush=True)
    candidates, health = {}, {}
    for host, item in cache.items():
        health[host] = dict(terms=item["terms"], error=item["error"], rows=len(item["jobs"]))
        for job in item["jobs"]:
            posted = ats_watch.iso_to_date(job["posted"])
            if posted and posted < min(since, today - dt.timedelta(days=7)):
                continue
            score, _ = discover.score(job["title"], job["company"], job["location"], "", posted, cfg, today)
            if score is not None:
                candidates[job["url"]] = job
    return candidates, health


def public_detail(html, expected):
    from posting_guard import guard
    soup = BeautifulSoup(html, "html.parser")
    titles = soup.select('[itemprop="title"]')
    parts = soup.select('[itemprop="description"]')
    if len(titles) != 1 or discover.norm(titles[0].get_text(" ", strip=True)) != discover.norm(expected):
        return {}, "title mismatch or missing"
    if len(parts) != 1:
        return {}, "description missing or ambiguous"
    text, findings = guard(str(parts[0]), "html")
    if not findings["verdict"].startswith("posting_guard: clean") or len(text) < 200:
        return {}, "manual review"
    result = dict(description=text)
    for key, prop in (("posted", "datePosted"), ("expires", "validThrough")):
        tag = soup.select_one(f'[itemprop="{prop}"]')
        if tag:
            value = tag.get("content") or tag.get("datetime") or tag.get_text(strip=True)
            stamp = date_text(value) or date_text(value.split("T")[0])
            if stamp:
                result[key] = stamp
    return result, "read"


def details(rows, health, today, cfg, reader=None, pause=time.sleep):
    import hunter
    tracker = discover.load_tracker()
    reader = reader or hunter.read_page
    stopped = {h for h, info in health.items() if info["error"]}
    for row in rows:
        url = urlsplit(row["url"])
        host = url.hostname
        if host not in HOSTS or url.netloc != host or url.scheme != "https" or not job_path(host, url.path):
            continue
        if not (in_area(row["location"], cfg)
                or re.search(r", (IN|AE|SA|OM|QA|KW|BH)(?:,|$)", row["location"])
                or re.match(r"/job/(Abu-Dhabi|Dubai|Ahmedabad|Pune|Riyadh|Doha)-", url.path, re.I)):
            continue
        match = discover.in_tracker(row["company"], row["title"], tracker, row)
        if match:
            row["tracker_check"] = match
            if not match.startswith(("review ", "elsewhere ")):
                row["detail_check"] = "already tracked"
                continue
        if host in stopped:
            row["detail_check"] = "host paused"
            continue
        pause(max(3, cfg.get("pause_seconds", 3)))
        try:
            fields, status = public_detail(reader(row["url"]), row["title"])
            row["detail_check"] = status
            if fields.get("posted", "") > str(today):
                fields.pop("posted")
            row.update(fields)
        except (PermissionError, requests.RequestException, ValueError, OSError) as exc:
            stopped.add(host)
            row["detail_check"] = "unavailable: " + type(exc).__name__
