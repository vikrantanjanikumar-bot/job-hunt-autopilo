"""Read approved public vacancy searches. Never accept a host from a job advert."""
import csv
import datetime as dt
import json
import io
import os
import tempfile
from pathlib import Path
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit
from urllib.robotparser import RobotFileParser

import requests
import ats_watch
import posting_guard

SITES = {}
TERMS = ("project", "program", "planning")
COUNTRIES = {"India", "United Arab Emirates", "Saudi Arabia", "Qatar", "Oman", "Kuwait", "Bahrain"}
ROLE = re.compile(r"project|program(?!ming)|planning|pmo|scheduler|delivery manager|locali[sz]ation|\bnpi\b", re.I)


PAGES = {}
SITES.update({name: ("page", urlsplit(url).hostname, "") for name, (url, _, _) in PAGES.items()})


# Platforms whose public job lists refuse scripts (robots redirect, bot check, Forbidden,
# or a signed-in session). Read these in a browser or through job alerts; never work around them.
BROWSER_ONLY = {"darwinbox.in": "Darwinbox", "keka.com": "Keka", "peoplestrong.com": "PeopleStrong"}


def platform(url):
    """Map a careers link to (system, host, board) for a standard reader, ('browser', host, name)
    for platforms that refuse scripts, or None. Works for any employer: no per-company code."""
    from urllib.parse import parse_qs, unquote
    part = urlsplit((url or "").strip())
    if part.hostname and part.hostname.endswith("safelinks.protection.outlook.com"):
        inner = parse_qs(part.query).get("url", [""])[0]
        part = urlsplit(unquote(inner))
    host = (part.hostname or "").lower()
    if part.scheme != "https" or not host:
        return None
    segments = [s for s in part.path.split("/") if s]
    if re.fullmatch(r"[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com", host):
        if segments and re.fullmatch(r"[a-z]{2}-[A-Z]{2}", segments[0]):
            segments = segments[1:]
        board = segments[0] if segments else ""
        return ("workday", host, board) if re.fullmatch(r"[A-Za-z0-9_-]+", board) else None
    if re.fullmatch(r"[a-z0-9-]+\.fa\.[a-z0-9]+\.oraclecloud\.com", host):
        match = re.search(r"/sites/([A-Za-z0-9_]+)", part.path)
        return ("oracle", host, match.group(1)) if match else None
    if re.fullmatch(r"[a-z0-9-]+\.zohorecruit\.(?:in|com|eu)", host):
        match = re.search(r"/jobs/([A-Za-z0-9_-]+)", part.path)
        return ("zoho", host, match.group(1) if match else "Careers")
    for suffix, label in BROWSER_ONLY.items():
        if host.endswith("." + suffix):
            return ("browser", host, label)
    return None


def phenom_site(url):
    """Phenom career sites can't be told apart by host; the directory's platform column says so.
    Board is the locale prefix of the careers link, e.g. /global/en."""
    part = urlsplit((url or "").strip())
    if part.scheme != "https" or not part.hostname:
        return None
    match = re.match(r"(/[a-z]{2,6}/[a-z]{2}(?:_[a-z]{2})?)(?:/|$)", part.path)
    return ("phenom", part.hostname.lower(), match.group(1) if match else "/global/en")


def register_directory(path):
    """Add every directory employer on a supported platform to SITES/LANDINGS.
    Returns (names added, {name: platform label} for browser-only employers)."""
    added, browser = [], {}
    if not path.exists():
        return added, browser
    known = {(s, h, b) for s, h, b in SITES.values()}
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            name = (row.get("employer") or "").strip()
            site = platform(row.get("ats_url") or "") or platform(row.get("careers_url") or "")
            if not site and (row.get("ats") or "").lower() == "phenom":
                site = phenom_site(row.get("careers_url") or "")
            if not name or not site:
                continue
            if site[0] == "browser":
                browser[name] = site[2]
                continue
            if site in known or name in SITES:
                continue
            SITES[name] = site
            system, host, board = site
            LANDINGS.setdefault(name, f"https://{host}/" + (
                f"en-US/{board}" if system == "workday" else
                f"hcmUI/CandidateExperience/en/sites/{board}/jobs" if system == "oracle" else
                board.lstrip("/") if system == "phenom" else f"jobs/{board}"))
            known.add(site)
            added.append(name)
    return added, browser


def register_workday_config(path):
    """Register priority Workday employers from ats_watch_config.json into SITES/LANDINGS."""
    added = []
    if not path.exists():
        return added
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return added
    known = {(s, h, b) for s, h, b in SITES.values()}
    for emp in cfg.get("employers", []):
        system = emp.get("system")
        if system not in ("workday", "oracle"):
            continue
        name = (emp.get("name") or "").strip()
        host = (emp.get("host") or "").strip().lower()
        board = (emp.get("site") or "").strip()
        if not name or not host or not board:
            continue
        shape = r"[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com" if system == "workday" else r"[a-z0-9-]+(?:\.[a-z0-9]+)+\.oraclecloud\.com"
        if not re.fullmatch(shape, host) or not re.fullmatch(r"[A-Za-z0-9_-]+", board):
            continue
        site = (system, host, board)
        if site in known or name in SITES:
            continue
        SITES[name] = site
        LANDINGS.setdefault(name, f"https://{host}/en-US/{board}" if system == "workday"
                            else f"https://{host}/hcmUI/CandidateExperience/en/sites/{board}/jobs")
        known.add(site)
        added.append(name)
    return added


def cards(name, html, today):
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin

    page, selector, prefix = PAGES[name]
    soup = BeautifulSoup(html, "html.parser")
    jobs = {}
    for link in soup.select(selector):
        url = urljoin(page, link["href"])
        expected = urljoin(page, prefix)
        if not url.startswith(expected) or url == expected:
            continue
        title = link.get_text(" ", strip=True).replace("\ufeff", "").strip()
        if not title or title.lower() == "apply" and name != "Data Patterns":
            continue
        fields = list(link.parent.stripped_strings)
        posted = expires = uid = location = ""
        try:
            if name == "Data Patterns":
                cols = [td.get_text(" ", strip=True) for td in link.find_parent("tr").select("td")]
                uid, title, location = cols[0], cols[1], cols[5]
            elif name == "Saab":
                fields = list(link.find_parent("div", class_="item").stripped_strings)
                location = fields[1]
                expires = str(dt.datetime.strptime(fields[-1], "%d %B %Y").date())
            elif name == "Godrej Enterprises":
                location = fields[1]
                uid = url.split("SRNO=")[-1]
            elif name == "Aequs":
                title, location = fields[0], fields[-2]
            elif name.startswith("Sea Blue"):
                title, location = fields[0], " ".join(fields[1:]).replace(" ,", ",")
            elif name in ("Boeing", "Jabil"):
                fields = list(link.find_parent("li").stripped_strings)
                location = fields[1] if name == "Boeing" else fields[fields.index("Location") + 1]
                stamp = fields[2] if name == "Boeing" else fields[fields.index("Posted") + 1]
                posted = str(dt.datetime.strptime(stamp, "%m/%d/%Y").date())
        except (IndexError, ValueError, AttributeError):
            pass
        if url in jobs or not title:
            continue
        jobs[url] = dict(site="career-site:page", company=name, title=title, url=url,
                         location=location, posted=posted, expires=expires, requisition_id=uid,
                         description="", detail_check="listing only")
    if not jobs:
        raise ValueError("unrecognized listing")
    return list(jobs.values())


def page_scan(name, today, read):
    health = dict(terms=[], error="", rows=0, sample=["visible listings"], details={})
    rows = []
    try:
        rows = cards(name, read(PAGES[name][0]), today)
        health.update(terms=["visible listings"], rows=len(rows))
    except (OSError, PermissionError, ValueError) as exc:
        health["error"] = type(exc).__name__
    return health, rows


def path_is_page(path):
    """Phenom search and job pages are HTML; every other reader path returns JSON."""
    return bool(re.match(r"/[a-z]{2,6}/[a-z]{2}(?:_[a-z]{2})?/(?:search-results\?|job/)", path))


def phenom_data(html):
    """Phenom embeds the page's own data as phApp.ddo. A bot-check page is a refusal: stop."""
    if re.search(r"<title>Just a moment|challenges\.cloudflare\.com|captcha", html[:20000], re.I):
        raise PermissionError("challenge")
    match = re.search(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp", html, re.S)
    if not match:
        raise ValueError("no page data")
    return json.loads(match.group(1))


def client(host):
    root = "https://" + host
    headers = {"User-Agent": ats_watch.UA}
    response = requests.get(root + "/robots.txt", headers=headers, timeout=12, allow_redirects=False)
    if response.status_code not in (200, 404) or (response.ok and "<html" in response.text.lower()):
        raise PermissionError("robots unavailable")
    policy = RobotFileParser()
    policy.parse(response.text.splitlines() if response.ok else [])

    def read(path, body=None):
        url = root + path
        if not policy.can_fetch(ats_watch.UA, url):
            raise PermissionError("robots")
        time.sleep(max(3, policy.crawl_delay(ats_watch.UA) or 0))
        with requests.request("POST" if body else "GET", url, json=body, headers=headers,
                              allow_redirects=False, timeout=18, stream=True) as r:
            if r.status_code != 200:
                raise PermissionError("HTTP " + str(r.status_code))
            raw = r.raw.read(4000001, decode_content=True)
            if len(raw) > 4000000:
                raise ValueError("large response")
            if path_is_page(path):
                return phenom_data(raw.decode("utf-8", "replace"))
            return json.loads(raw)
    return read


def listing(title, location, uid, url, posted="", expires=""):
    if not title.strip() or not re.fullmatch(r"[a-zA-Z0-9_-]+", uid):
        raise ValueError("invalid listing")
    return dict(title=title, location=location or "", requisition_id=uid, url=url,
                posted=(posted or "")[:10], expires=(expires or "")[:10], description="")


def search(site, read, term, offset, facets):
    system, host, board = site
    root = "https://" + host
    rows = []
    if system == "oracle":
        path = ("/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
                f"&finder=findReqs;siteNumber={board},keyword={quote(term)},limit=20,"
                f"offset={offset},sortBy=POSTING_DATES_DESC&expand=requisitionList")
        data = read(path)["items"][0]
        if data["SiteNumber"] != board or data["Keyword"].lower() != term:
            raise ValueError("search mismatch")
        for j in data["requisitionList"]:
            uid = str(j["Id"])
            rows.append(listing(j["Title"], j["PrimaryLocation"], uid,
                                f"{root}/hcmUI/CandidateExperience/en/sites/{board}/job/{uid}",
                                j["PostedDate"], j.get("PostingEndDate")))
        return rows, int(data["TotalJobsCount"])
    if system == "workday":
        path = f"/wday/cxs/{host.split('.')[0]}/{board}/jobs"
        data = read(path, dict(appliedFacets=facets, limit=20, offset=offset, searchText=term))
        for j in data["jobPostings"]:
            suffix = j.get("externalPath") or ""
            title = j.get("title") or ""
            if not suffix or not title:
                continue  # an unfinished row has no public page yet; the rest of the list is fine
            if not suffix.startswith("/job/") or ".." in suffix or "?" in suffix:
                raise ValueError("invalid Workday listing")
            rows.append(listing(title, j.get("locationsText") or "", suffix.rsplit("_", 1)[-1],
                                f"{root}/en-US/{board}{suffix}"))
        return rows, int(data.get("total", 0))
    if system == "phenom":
        query = quote(f"{term} India")
        data = read(f"{board}/search-results?keywords={query}" + (f"&from={offset}" if offset else "")).get("eagerLoadRefineSearch", {})
        for j in data.get("data", {}).get("jobs", []):
            uid = str(j.get("jobId") or "")
            rows.append(listing(j.get("title") or "", j.get("location") or j.get("country") or "", uid,
                                f"{root}{board}/job/{uid}", (j.get("postedDate") or "")[:10]))
        return rows, int(data.get("totalHits") or 0)
    data = read("/recruit/v2/public/Job_Openings?pagename=" + board)
    if data.get("code") != "success":
        raise ValueError("unconfirmed listing")
    for j in data["data"]:
        url, uid = j["$url"], str(j["id"])
        if not url.startswith(f"{root}/jobs/{board}/{uid}/") or not j.get("Publish"):
            raise ValueError("unknown job link")
        rows.append(listing(j["Posting_Title"], ", ".join(filter(None, [j.get("City"), j.get("Country")])),
                            uid, url.split("?")[0]))
    return rows, len(rows)


def workday_facets(site, read):
    _, host, board = site
    data = read(f"/wday/cxs/{host.split('.')[0]}/{board}/jobs",
                dict(appliedFacets={}, limit=1, offset=0, searchText=""))
    # Tenants name the country filter differently (Location_Country, locationCountry, ...),
    # and some nest it one level down. Prefer any *country* facet, then hiringCompany.
    fields, pending = [], list(data.get("facets", []))
    while pending:
        field = pending.pop(0)
        if not isinstance(field, dict):
            continue
        values = field.get("values") or []
        if any(isinstance(v, dict) and "facetParameter" in v for v in values):
            pending.extend(values)
        elif field.get("facetParameter"):
            fields.append(field)
    ranked = sorted(fields, key=lambda f: (0 if "country" in f["facetParameter"].lower() else
                                           1 if f["facetParameter"] == "hiringCompany" else 2))
    for field in ranked:
        if field["facetParameter"].lower().find("country") < 0 and field["facetParameter"] != "hiringCompany":
            break
        ids = [v["id"] for v in field.get("values", [])
               if isinstance(v, dict) and v.get("id") and wanted(v.get("descriptor", ""), cities=False)]
        if ids:
            return {field["facetParameter"]: ids}
    # No country facet: use a location facet whose entries name India/Gulf countries or cities.
    for field in fields:
        if "location" not in field["facetParameter"].lower():
            continue
        ids = [v["id"] for v in field.get("values", [])
               if isinstance(v, dict) and wanted(v.get("descriptor", ""))]
        if ids:
            return {field["facetParameter"]: ids}
    return {}



def wanted(text, cities=True):
    """Whole-word India/Gulf match: 'Indianapolis' and 'Indiana' are not India."""
    countries = r"\b(?:" + "|".join(re.escape(c) for c in sorted(COUNTRIES)) + r")\b"
    return bool(re.search(countries, text, re.I) or (cities and PLACES.search(text)))


PLACES = re.compile(r"\b(?:India|IND|Gujarat|Ahmedabad|Vadodara|Surat|Pune|Mumbai|Bengaluru|Bangalore|Chennai|Hyderabad|"
                    r"Gurgaon|Gurugram|Noida|Delhi|Kolkata|Nagpur|Coimbatore|Dubai|Abu Dhabi|Riyadh|Jeddah|Dammam|"
                    r"Doha|Muscat|Kuwait|Manama|UAE|KSA)\b", re.I)


def detail(row, site, read):
    system, host, board = site
    uid = row["requisition_id"]
    if system == "workday":
        path = urlsplit(row["url"]).path.split("/job/", 1)[1]
        info = read(f"/wday/cxs/{host.split('.')[0]}/{board}/job/{path}")["jobPostingInfo"]
        actual = info["jobReqId"]
        if actual != uid:
            expected = f"https://{host}/{board}/job/{path}"
            if (not re.fullmatch(re.escape(actual) + r"-[0-9]+", uid)
                    or info.get("externalUrl") != expected or info.get("title") != row["title"]):
                raise ValueError("wrong requisition")
            row["requisition_id"] = actual
        markup = info["jobDescription"]
        row["posted"] = info.get("startDate") or ""
    elif system == "oracle":
        info = read("/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
                    f"?onlyData=true&expand=all&finder=ById;Id={uid},siteNumber={board}")["items"][0]
        if str(info["Id"]) != uid:
            raise ValueError("wrong requisition")
        if info.get("ExternalPostedEndDate"):
            row["posting_end"] = info["ExternalPostedEndDate"]
        markup = "\n".join(info.get(k) or "" for k in
                           ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))
    else:
        info = None
    if system == "phenom":
        job = read(f"{board}/job/{uid}").get("jobDetail", {}).get("data", {}).get("job", {})
        if str(job.get("jobId")) != uid:
            raise ValueError("wrong requisition")
        markup = job.get("description") or ""
    elif system == "zoho":
        info = read(f"/recruit/v2/public/Job_Openings/{uid}?pagename={board}")["data"][0]
        if str(info["id"]) != uid or info.get("Publish") is not True:
            raise ValueError("unconfirmed job")
        markup = info["Job_Description"]
        row["posted"] = info.get("Date_Opened") or ""
    text, findings = posting_guard.guard(markup, "html")
    if len(text) < 200 or "review before continuing" in posting_guard.verdict(findings):
        row["detail_check"] = "manual review"
        return
    row.update(description=text, detail_check="read")


def scan_one(name, today, since, eligible, factory=client, previous=None):
    site = SITES[name]
    system, host, _ = site
    health = dict(terms=[], error="", rows=0, sample=[], details={})
    found, candidates = {}, []
    try:
        read = factory(host)
        facets = workday_facets(site, read) if system == "workday" else {}
        health["filter"] = next(iter(facets), "all locations")
        for term in (("all",) if system == "zoho" else TERMS):
            offset, seen_pages = 0, set()
            while True:
                rows, total = search(site, read, term, offset, facets)
                signature = tuple(sorted(j["url"] for j in rows))
                if (not rows and total > offset) or (rows and signature in seen_pages):
                    health["sample"].append(term)
                    health.setdefault("pagination_gaps", {})[term] = "empty or repeated page"
                    break
                seen_pages.add(signature)
                found.update((j["url"], j) for j in rows)
                offset += len(rows)
                health.setdefault("pages", {})[term] = len(seen_pages)
                if system == "zoho":
                    health["sample"].append(term)  # this reader has no proven pagination contract
                    break
                if not rows or offset >= total:
                    break
            health["terms"].append(term)
        for row in found.values():
            row.update(company=name, site="career-site:" + system)
            if not ROLE.search(row["title"]):
                continue
            if ((row["expires"] and row["expires"] < str(today))
                    or (row["posted"] and row["posted"] < str(since)) or not eligible(row)):
                continue
            candidates.append(row)
        for row in candidates:
            try:
                cached = (previous or {}).get(row["url"])
                if cached and cached["title"] == row["title"] and cached.get("detail_check") == "read":
                    row.update(cached)
                else:
                    detail(row, site, read)
            except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
                row["detail_check"] = "verify manually: " + type(exc).__name__
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError) as exc:
        health["error"] = str(exc) if isinstance(exc, PermissionError) else type(exc).__name__
    health["rows"] = len(found)
    for row in candidates:
        status = row.setdefault("detail_check", "incomplete")
        health["details"][status] = health["details"].get(status, 0) + 1
    for row in found.values():
        row.update(company=name, site="career-site:" + system)
        row.setdefault("detail_check", "listing only")
    return health, list(found.values())


LANDINGS = {}


def public_rows(name, url, html):
    """Read job schema first, then explicit vacancy links on this same page."""
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    soup = BeautifulSoup(html, "html.parser")
    host = urlsplit(url).netloc
    jobs = {}
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except ValueError:
            continue
        pending = data if isinstance(data, list) else [data]
        for obj in pending:
            if not isinstance(obj, dict):
                continue
            for key in ("@graph", "itemListElement"):
                if isinstance(obj.get(key), list):
                    pending.extend(obj[key])
            if isinstance(obj.get("item"), dict):
                pending.append(obj["item"])
            if obj.get("@type") != "JobPosting" or not obj.get("url") or not obj.get("title"):
                continue
            link = urljoin(url, obj["url"])
            if not link.startswith("https://" + host + "/"):
                continue
            location = obj.get("jobLocation") or {}
            if isinstance(location, list):
                location = location[0] if location else {}
            address = location.get("address", {}) if isinstance(location, dict) else {}
            city = address.get("addressLocality", "") if isinstance(address, dict) else ""
            text, findings = posting_guard.guard(obj.get("description") or "", "html")
            clean = len(text) >= 200 and findings["verdict"].startswith("posting_guard: clean")
            identifier = obj.get("identifier") or {}
            jobs[link] = dict(company=name, site="career-site:schema", url=link, title=obj["title"],
                              description=text if clean else "", location=city,
                              requisition_id=identifier.get("value", "") if isinstance(identifier, dict) else "",
                              posted=str(obj.get("datePosted") or "")[:10], expires=str(obj.get("validThrough") or "")[:10],
                              detail_check="read" if clean else "listing only")
    if jobs:
        return "structured data", list(jobs.values())
    for tag in soup.select("a[href]"):
        link = urljoin(url, tag["href"]).split("#")[0]
        title = tag.get_text(" ", strip=True)
        if not link.startswith("https://" + host + "/") or not re.search(
                r"/(?:job|jobs|vacancies|job-details)/[^/?]+", urlsplit(link).path, re.I):
            continue
        if (len(title) < 6 or len(title) > 150 or
                re.search(r"^(?:apply|openings|search|view all|explore|learn more|browse|all jobs)", title, re.I)):
            continue
        if title.lower() in {"more details", "view details"}:
            title = urlsplit(link).path.rstrip("/").split("/")[-1].replace("-", " ").title()
        jobs[link] = dict(company=name, site="career-site:link", url=link, title=title, location="",
                          posted="", expires="", requisition_id="", description="", detail_check="link to verify")
    if jobs:
        return "vacancy links", list(jobs.values())
    notices = notice_rows(name, url, soup)
    return ("recruitment notices" if notices else "unresolved"), notices


NOTICE = re.compile(r"recruit|advertisement|advt|vacanc|notification|engagement|post of|positions?\b|openings?\b|"
                    r"manager|engineer|executive|officer|project|planning", re.I)
NOT_NOTICE = re.compile(r"result|answer key|admit card|call letter|corrigendum|tender|annual report|policy|"
                        r"brochure|csr|investor|privacy|terms|archive|hindi|abridged", re.I)


def notice_date(text, label):
    match = re.search(label + r"\s*[:\-]?\s*(\d{1,2})[./-](\d{1,2})[./-](20\d\d)\b", text, re.I)
    if not match:
        return ""
    try:
        return dt.date(int(match[3]), int(match[2]), int(match[1])).isoformat()
    except ValueError:
        return ""


def notice_rows(name, url, soup):
    """PSU and defence sites post PDF notices, not job pages. Keep same-site notices that name a
    recruitment, with nearby text as the title, for a person to open. Never scored on the title alone."""
    from urllib.parse import urljoin
    host = urlsplit(url).hostname or ""
    site = ".".join(host.split(".")[-3:] if host.endswith((".co.in", ".gov.in")) else host.split(".")[-2:])
    rows = {}
    for tag in soup.select("a[href]"):
        link = urljoin(url, tag["href"]).split("#")[0]
        part = urlsplit(link)
        if part.scheme != "https" or not ((part.hostname or "") == site or (part.hostname or "").endswith("." + site)):
            continue
        if not re.search(r"\.pdf$|/advertisement|/recruitment|/vacanc|/notification", part.path, re.I):
            continue
        holder = tag.find_parent(["tr", "li", "p", "div"])
        context = " ".join((holder or tag).stripped_strings)[:300]
        title = tag.get_text(" ", strip=True)
        if len(title) < 12 or title.lower() in {"download", "view", "click here", "pdf", "details", "apply"}:
            title = context
        title = re.sub(r"\s+", " ", title).strip()[:200]
        if not NOTICE.search(title) or NOT_NOTICE.search(title) or len(title) < 12:
            continue
        year = dt.date.today().year
        if not re.search(rf"\b(?:{year}|{year + 1})\b", title + " " + context + " " + part.path):
            continue  # undated or old notice: archives would flood the queue
        # A nearby unlabeled date may be the deadline, exam date or interview date.
        posted = notice_date(context, r"(?:posted|published|publication|issue)(?:\s+date|\s+on)?")
        expires = notice_date(context, r"(?:closing(?:\s+date)?|last\s+date|deadline)(?:\s+for\s+applications)?")
        rows[link] = dict(company=name, site="career-site:notice", url=link, title=title,
                          location="India" if host.endswith(".in") else "", posted=posted, expires=expires,
                          requisition_id="", description="", detail_check="notice to open")
    return list(rows.values())


def fallback(name, primary, read):
    """Only use the pinned careers URL. Refusals stop the chain."""
    health, rows = primary
    error = health.get("error", "")
    if rows or not error or error.startswith(("HTTP ", "robots", "PermissionError", "SSLError")):
        return primary
    if name not in LANDINGS:
        return primary
    url = LANDINGS[name]
    health["primary_error"] = error
    try:
        method, links = public_rows(name, url, read(url))
        health["fallback"] = method
        if links:
            health.update(error="", rows=len(links), terms=[method], sample=[method])
            return health, links
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        health["fallback"] = type(exc).__name__
    return health, []


def run_target(name, today, since, eligible, reader, factory=client):
    if name in PAGES:
        page, _, _ = PAGES[name]
        try:
            markup = reader(page)
        except (OSError, ValueError) as exc:
            return dict(terms=[], error=type(exc).__name__, rows=0, sample=[], details={}), []
        primary = page_scan(name, today, lambda _: markup)
        return fallback(name, primary, lambda _: markup)
    if name in SITES:
        primary = scan_one(name, today, since, eligible, factory)
    else:
        primary = dict(terms=[], error="no dedicated reader", rows=0, sample=[], details={}), []
    return fallback(name, primary, reader)


def extract_detail(row, html):
    """Use schema metadata, then an employer-specific description block."""
    import sys
    from pathlib import Path
    from bs4 import BeautifulSoup
    import discover

    extra = str(Path.home() / "jobtools" / "hunter_metadata")
    if extra not in sys.path:
        sys.path.append(extra)
    try:
        import extruct
    except ImportError:
        metadata = {}
    else:
        metadata = extruct.extract(html, base_url=row["url"], syntaxes=["json-ld", "microdata"], uniform=True)
    postings = [item for group in metadata.values() for item in group if item.get("@type") == "JobPosting"]
    source = "schema"
    title = row["title"]
    generic = title.lower() in {"more details", "view details"}
    info = {}
    if len(postings) == 1:
        info = postings[0]
        title = info.get("title") or ""
        if not title or (not generic and discover.norm(title) != discover.norm(row["title"])):
            return "title mismatch"
    elif postings:
        return "ambiguous metadata"
    markup = info.get("description")
    if not markup:
        selectors = {"www.saab.com": ".article-mainbody", "jobs.jabil.com": ".ats-description"}
        selector = selectors.get(urlsplit(row["url"]).hostname)
        if not selector:
            return "no description"
        page = BeautifulSoup(html, "html.parser")
        blocks = page.select(selector)
        if len(blocks) != 1 or not any(discover.norm(h.get_text(" ", strip=True)) == discover.norm(title)
                                       for h in page.select("h1")):
            return "verify layout"
        markup, source = str(blocks[0]), "employer HTML"
    text, findings = posting_guard.guard(markup, "html")
    if len(text) < 200 or not findings["verdict"].startswith("posting_guard: clean"):
        return "manual review"
    row.update(title=title, description=text, extraction=source)
    for key, field in [("posted", "datePosted"), ("expires", "validThrough")]:
        stamp = str(info.get(field) or "")
        for fmt in ("%Y-%m-%d", "%a %b %d %H:%M:%S UTC %Y"):
            try:
                row[key] = str(dt.datetime.strptime(stamp[:10] if fmt == "%Y-%m-%d" else stamp, fmt).date())
                break
            except ValueError:
                continue
    identifier = info.get("identifier")
    if isinstance(identifier, dict) and identifier.get("value"):
        row["requisition_id"] = str(identifier["value"])
    return "read"


def enrich_links(name, data, reader, pause=time.sleep):
    health, rows = data
    host = urlsplit(LANDINGS[name]).netloc
    if not rows or (name in SITES and name not in PAGES and not health.get("fallback")):
        return data
    for row in rows:
        if row.get("description") or urlsplit(row["url"]).netloc != host or row.get("site") == "career-site:notice":
            continue
        if not ROLE.search(row["title"] + " " + urlsplit(row["url"]).path):
            continue
        pause(3)
        try:
            html = reader(row["url"])
        except (OSError, ValueError) as exc:
            row["detail_check"] = type(exc).__name__
            health["detail_error"] = row["detail_check"]
            break
        try:
            row["detail_check"] = extract_detail(row, html)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            row["detail_check"] = "parse error"
    health["details"] = {"read": sum(bool(j.get("description")) for j in rows)}
    return data


def write_snapshot(path, text, encoding="utf8"):
    """Replace one complete file, tolerating transient Windows sync locks."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding=encoding, newline="", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        for attempt in range(6):
            try:
                os.replace(temporary, path)
                temporary = None
                return
            except OSError as exc:
                if not isinstance(exc, PermissionError) and getattr(exc, "winerror", None) not in (5, 32, 33):
                    raise
                if attempt == 5:
                    raise
                time.sleep(0.2 * (attempt + 1))
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_inventory(folder, today, rows):
    """Keep one listing per URL, including rows outside the scoring queue."""
    indexed = {}
    for row in rows:
        url = row.get("url")
        if not url:
            continue
        if url not in indexed or row.get("description"):
            indexed[url] = row
    records = list(indexed.values())
    target = folder / f"vacancies_{today}.json"
    write_snapshot(target, json.dumps(records, ensure_ascii=False, indent=1))
    fields = ["company", "title", "location", "requisition_id", "posted", "expires",
              "url", "site", "detail_check", "extraction", "description"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for row in records:
        values = {}
        for key in fields:
            value = str(row.get(key) or "")
            if value.lstrip().startswith(("=", "+", "-", "@")):
                value = "'" + value
            values[key] = value
        writer.writerow(values)
    write_snapshot(target.with_suffix(".csv"), stream.getvalue(), "utf-8-sig")
    return len(records)


def scan(folder, today, since, eligible, names):
    def run(name):
        site = SITES.get(name)
        host = site[1] if site else urlsplit(LANDINGS[name]).hostname
        file = folder / f"portal_{host}_{today}.json"
        if file.exists():
            return name, json.loads(file.read_text(encoding="utf8"))
        import hunter
        try:
            data = run_target(name, today, since, eligible, hunter.read_page)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            data = dict(terms=[], error=type(exc).__name__, rows=0, sample=[], details={}), []
        enrich_links(name, data, hunter.read_page)
        write_snapshot(file, json.dumps(data))
        return name, data

    with ThreadPoolExecutor(4) as pool:
        data = dict(pool.map(run, sorted(set(names) & LANDINGS.keys())))
    return data
