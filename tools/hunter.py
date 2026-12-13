"""Discovery helpers. All outputs, including source health, stay in discovery/."""
import datetime as dt
import json
import re
import time
from collections import Counter
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def canonical(url):
    p = urlsplit(str(url).strip())
    if p.scheme not in ("https", "http") or not p.hostname or p.username is not None:
        raise ValueError("invalid job URL")
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("gclid", "fbclid", "trk")]
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"),
                       urlencode(sorted(query)), p.fragment if "/" in p.fragment else ""))


def requisition(row):
    for name in ("requisition_id", "req_id", "requisition"):
        if row.get(name):
            return str(row[name]).strip().casefold()
    for url in (row.get("direct_url"), row.get("url")):
        if not url:
            continue
        try:
            p = urlsplit(str(url))
        except ValueError:
            continue
        for k, value in parse_qsl(p.query):
            if k.lower() in ("jobreqid", "career_job_req_id", "requisitionid"):
                return value.strip().casefold()
        if p.hostname and p.hostname.endswith(".myworkdayjobs.com"):
            m = re.search(r"_([\w-]+)(?:/apply.*)?/?$", p.path)
            if m:
                return m[1].casefold()
    return ""


def identity(row):
    keys = set()
    for url in (row.get("url"), row.get("direct_url")):
        if url:
            try:
                keys.add(canonical(url))
            except ValueError:
                pass
    return keys


def compare(a, b):
    """Caller supplies rows for the same normalized employer and title."""
    x, y = requisition(a), requisition(b)
    if x and y:
        return "same" if x == y else "distinct"
    first, second = (r.get("location", "").strip().casefold() for r in (a, b))
    if first and second and first != second:
        return "distinct"
    # Missing identifiers are not proof of a duplicate.
    return "review"


def structured_job(markup):
    from bs4 import BeautifulSoup
    from posting_guard import guard
    page = BeautifulSoup(markup, "html.parser")
    jobs = []
    for script in page.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.get_text())
        except ValueError:
            continue
        pending = data if isinstance(data, list) else [data]
        for obj in pending:
            if not isinstance(obj, dict):
                continue
            if isinstance(obj.get("@graph"), list):
                pending.extend(obj["@graph"])
            if obj.get("@type") == "JobPosting":
                jobs.append(obj)
    if len(jobs) != 1:
        return {}, "missing or ambiguous job data"
    job = jobs[0]
    text, findings = guard(job.get("description") or "", "html")
    if not text or not findings["verdict"].startswith("posting_guard: clean"):
        return {}, "needs review"
    return {"description": text, "date": str(job.get("datePosted") or "")[:10],
            "expires": str(job.get("validThrough") or "")[:10]}, "structured JD"


def read_page(url):
    import requests
    from fetch_posting import HONEST_UA, is_challenge, robots_allows, MAX_BYTES

    def get(address, headers):
        with requests.get(address, headers=headers, allow_redirects=False,
                          stream=True, timeout=15) as response:
            body = response.raw.read(MAX_BYTES + 1, decode_content=True)
            if len(body) > MAX_BYTES:
                raise ValueError("oversize response")
            return response.status_code, body.decode("utf8", "replace")

    if not robots_allows(url, get):
        raise PermissionError("robots")
    status, body = get(url, {"User-Agent": HONEST_UA})
    if status != 200 or is_challenge(status, body):
        raise PermissionError("blocked or unavailable")
    return body


def enrich(job, approved, today, reader=read_page):
    """Only exact, locally approved HTTPS employer hosts; no automatic redirects."""
    from fetch_posting import BOARDS
    url = job.get("direct_url") or job["url"]
    p = urlsplit(url)
    if (p.scheme != "https" or p.netloc.lower() not in approved or p.hostname != p.netloc.lower()
            or any(board in p.hostname for board in BOARDS)):
        return "needs employer page"
    result, status = structured_job(reader(url))
    if result:
        job["description"] = result["description"]
        for src, key in (("date", "posted"), ("expires", "expires")):
            try:
                value = dt.date.fromisoformat(result[src])
            except ValueError:
                continue
            if key == "expires" or value <= today:
                job[key] = value
    return status


def search_pages(scrape, params, capture, pause, warnings):
    """Request further pages only when the last one was full and made progress."""
    offset, seen = 0, set()
    while True:
        frame = scrape(**params, offset=offset)
        if capture.messages:
            raise RuntimeError("provider logged a search error")
        if not len(frame):
            if not offset:
                warnings.append(f"{params['site_name'][0]}: zero results for {params['search_term']}")
            return
        urls = {str(row.get("job_url")) for _, row in frame.iterrows()}
        if offset and not urls.difference(seen):
            warnings.append(f"{params['site_name'][0]}: repeated page, coverage uncertain")
            return
        seen.update(urls)
        yield frame
        if len(frame) < params["results_wanted"]:
            return
        if params["site_name"] == ["linkedin"]:
            warnings.append("LinkedIn guest window full: use saved alerts for more coverage")
            return
        offset += len(frame)
        time.sleep(pause)


def employer_feeds(path, today, enabled, status):
    import ats_watch
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    refused = set()
    for emp in config["employers"]:
        name, system = emp["name"], emp["system"]
        if system not in ats_watch.DOCUMENTED:
            status[name] = "no supported feed; verify career page"
        elif not enabled:
            status[name] = "not requested"
        elif system in refused:
            status[name] = "provider paused"
        else:
            try:
                rows = ats_watch.watch(emp, today)
                status[name] = f"read {len(rows)}" if rows else "zero results"
                yield from rows
            except ats_watch.Refused:
                status[name] = "refused"
                refused.add(system)
            except Exception as exc:
                status[name] = "failed: " + type(exc).__name__
            time.sleep(max(3, config.get("pause_seconds", 5)))


def monitor(cfg, jobs, normalize):
    """Monitor evidence from all inputs. Silence never proves a careers site was scanned."""
    aliases = cfg.get("employer_aliases", {})
    unique = {}
    for raw in cfg.get("priority_employers", []):
        name = aliases.get(raw, raw)
        if normalize(name):
            unique.setdefault(normalize(name), name)
    names = list(unique.values())
    patterns = {name: [" " + normalize(alias) + " " for alias in [name] +
                       [k for k, v in aliases.items() if v == name]] for name in names}
    places = [loc for weight, locations in cfg.get("location_scores", []) if weight >= 20
              for loc in locations]
    counts = Counter()
    local = Counter()
    for job in jobs:
        company = " " + normalize(job["company"]) + " "
        for name in names:
            if any(pattern in company for pattern in patterns[name]):
                counts[name] += 1
                if any(place in job["location"].lower() for place in places):
                    local[name] += 1
    names.sort(key=lambda name: not local[name])
    return [{"employer": name, "input_matches": counts[name], "local": local[name],
             "status": "observed" if counts[name] else "check coverage"} for name in names]


def report(out, stamp, health):
    path = out / f"hunter_health_{stamp}"
    path.with_suffix(".json").write_text(json.dumps(health, indent=2), encoding="utf8")
    lines = ["# Hunter health " + stamp, "", "## Run totals"]
    for k, v in health["totals"].items():
        lines.append(f"- {k}: {v}")
    for section in ("sources", "exclusions", "JD status", "mail", "feeds"):
        lines += ["", "## " + section]
        for key, value in health[section].items():
            lines.append(f"- {key}: {value}")
    lines += ["", "## Attention required", *["- " + s for s in health["warnings"]],
              "", "## Employer signals (all inputs, before screening)",
              "No match means coverage is unconfirmed. It does not mean no vacancies."]
    for row in health["employers"]:
        lines.append(f"- {row['employer']}: {row['input_matches']} ({row['local']} local), {row['status']}")
    path.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf8")
