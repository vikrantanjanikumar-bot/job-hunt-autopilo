"""Convert job-alert emails into normalized JSON for ``tools/discover.py --extra``.

Reads one of:
  1. A saved JSON file of emails (``[{"subject", "from", "date", "body"|"html"}, ...]`` or Gmail API JSON)
  2. Live Gmail alert emails via ``--from-gmail`` using the installed ``gmail`` CLI (read-only)
  3. Paginated Gmail via --gmail-api with an existing private read-only OAuth file

Usage:
    python -I tools/alert_import.py --from-gmail --days 7
    python -I tools/alert_import.py discovery/alert_mails_2026-12-08.json
    python -I tools/alert_import.py --test

Outputs ``discovery/extra_alerts_<date>.json`` with keys expected by
``python -I tools/discover.py --extra <file>``.
"""
import argparse
import hashlib
import os
import shutil
import tempfile
import time
import base64
import datetime as dt
import email.utils
import html as html_lib
from html.parser import HTMLParser
import json
from pathlib import Path
import quopri
import re
import shutil
import subprocess
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "discovery"

DEFAULT_QUERY = (
    'newer_than:{days}d ('
    'from:jobalerts-noreply@linkedin.com OR from:jobs-listings@linkedin.com OR '
    'from:naukri.com OR from:indeed.com OR from:glassdoor.com OR from:foundit.in OR from:shine.com OR '
    'from:naukrigulf.com OR from:successfactors.com OR from:myworkday.com OR from:iimjobs.com OR '
    'from:bayt.com OR from:gulftalent.com OR from:michaelpage.co.in'
    ')'
)

NOISE_TEXT = re.compile(
    r"^(?:apply(?:\s+now)?|view\s+(?:job|all|more)|view/edit\s+application.*|see\s+more|"
    r"create(?:\s+job\s+alert)?|unsubscribe|manage\s+alerts?|help|privacy|terms|settings|"
    r"download|get\s+the\s+app|sign\s+in|learn\s+more)$",
    re.I,
)
NOISE_URL = re.compile(
    r"(unsubscribe|preferences|privacy|terms|help\.|support\.|settings|notification|"
    r"email/oneClick|rjtRedirect|fbja_viewApp|subNavBarLevel=JOB_APPLIED|mailto:|tel:|"
    r"facebook\.com|instagram\.com|twitter\.com|x\.com|youtube\.com|play\.google\.com|apps\.apple\.com)",
    re.I,
)


class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors = []
        self._href = None
        self._buf = []
        self._in_ignored = 0

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in ("script", "style"):
            self._in_ignored += 1
            return
        if t == "a":
            attr_map = dict(attrs)
            href = (attr_map.get("href") or "").strip()
            if href:
                self._href = href
                self._buf = []

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("script", "style") and self._in_ignored:
            self._in_ignored -= 1
            return
        if t == "a" and self._href is not None:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self.anchors.append((self._href, text))
            self._href = None
            self._buf = []

    def handle_data(self, data):
        if self._in_ignored or self._href is None:
            return
        self._buf.append(data)


def _decode_b64url(data: str) -> str:
    if not data:
        return ""
    padded = data + "=" * ((4 - len(data) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:
        return ""
    return raw.decode("utf-8", "replace")


def _extract_payload_bodies(payload: dict, html_parts: list, text_parts: list) -> None:
    if not isinstance(payload, dict):
        return
    mime = (payload.get("mimeType") or payload.get("mime_type") or "").lower()
    body = payload.get("body") or {}
    decoded = body.get("content") or _decode_b64url(body.get("data") or body.get("base64_url_content"))
    if decoded and not payload.get("filename"):
        if "text/html" in mime:
            html_parts.append(decoded)
        elif "text/plain" in mime or not mime:
            text_parts.append(decoded)
    for part in payload.get("parts") or []:
        _extract_payload_bodies(part, html_parts, text_parts)


def _headers_map(payload: dict) -> dict:
    out = {}
    for h in (payload or {}).get("headers") or []:
        if isinstance(h, dict) and h.get("name"):
            out[h["name"].lower()] = str(h.get("value") or "")
    return out


def _normalize_message(msg: dict) -> dict:
    if "payload" in msg and isinstance(msg["payload"], dict):
        payload = msg["payload"]
        hdrs = _headers_map(payload)
        html_parts, text_parts = [], []
        _extract_payload_bodies(payload, html_parts, text_parts)
        return {
            "subject": hdrs.get("subject", msg.get("subject", "")),
            "from": hdrs.get("from", msg.get("from", "")),
            "date": hdrs.get("date", msg.get("date", "")),
            "html": "\n".join(html_parts),
            "body": "\n".join(text_parts) or str(msg.get("snippet") or ""),
        }
    return {
        "subject": str(msg.get("subject") or ""),
        "from": str(msg.get("from") or ""),
        "date": str(msg.get("date") or ""),
        "html": str(msg.get("html") or ""),
        "body": str(msg.get("body") or ""),
    }


def canonicalize_job_url(url: str):
    """Return ``(site_source, canonical_url)`` for supported job-alert links, else ``('', '')``."""
    raw = html_lib.unescape((url or "").strip())
    if not raw.startswith(("http://", "https://")) or NOISE_URL.search(raw):
        return "", ""
    try:
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return "", ""
    if parsed.username is not None:
        return "", ""
    path = parsed.path or ""
    qs = urllib.parse.parse_qs(parsed.query)

    # Unwrap common tracking redirect query params (?url=... or ?u=...)
    for key in ("url", "u", "dest", "redirect", "target"):
        if key in qs and qs[key] and qs[key][0].startswith(("http://", "https://")):
            inner = canonicalize_job_url(qs[key][0])
            if inner[1]:
                return inner

    if (host == "linkedin.com" or host.endswith(".linkedin.com")):
        m = re.search(r"/(?:comm/)?jobs/view/(\d+)", path)
        if m:
            return "gmail-alert:linkedin", f"https://www.linkedin.com/jobs/view/{m.group(1)}"
        return "", ""

    if (host == "naukri.com" or host.endswith(".naukri.com")) and "/job-listings-" in path.lower():
        return "gmail-alert:naukri", f"https://www.naukri.com{path}"

    if (host == "naukrigulf.com" or host.endswith(".naukrigulf.com")) and "-jid-" in path.lower():
        return "gmail-alert:naukrigulf", f"https://www.naukrigulf.com{path}"

    if (host == "indeed.com" or host.endswith(".indeed.com")):
        jk = (qs.get("jk") or qs.get("vjk") or [""])[0].strip()
        if jk:
            return "gmail-alert:indeed", f"https://{host}/viewjob?jk={urllib.parse.quote(jk)}"
        # Tracking-only links have no stable vacancy identity.
        return "", ""

    if re.fullmatch(r"(?:[a-z0-9-]+\.)*glassdoor\.(?:com|co\.in|co\.uk|ae|ca|de|fr|com\.au|sg|ie|nl)", host):
        listing = next((v[0] for k, v in qs.items() if k.lower() in ("joblistingid", "jl")), "")
        if listing.isdigit() and (path == "/partner/jobListing.htm" or "/job-listing/" in path.lower()):
            key = "jobListingId" if path == "/partner/jobListing.htm" else "jl"
            return "gmail-alert:glassdoor", f"https://{host}{path}?{key}={listing}"
        if "/job-listing/" in path.lower() and "/api/" not in path.lower():
            return "gmail-alert:glassdoor", f"https://{host}{path}"
        return "", ""

    if (host == "foundit.in" or host.endswith(".foundit.in")) and "/job/" in path.lower():
        return "gmail-alert:foundit", f"https://www.foundit.in{path}"

    # Shine alerts link to individual jobs; exclude category/search and account pages.
    hostname = (parsed.hostname or "").lower()
    if hostname == "shine.com" or hostname.endswith(".shine.com"):
        if re.fullmatch(r"/jobs/(?:[^/]+/)+\d+/?", path):
            return "gmail-alert:shine", f"https://www.shine.com{path.rstrip('/')}"
        return "", ""

    if (host == "iimjobs.com" or host.endswith(".iimjobs.com")) and "/j/" in path.lower():
        return "gmail-alert:iimjobs", f"https://www.iimjobs.com{path}"

    if (host == "bayt.com" or host.endswith(".bayt.com")) and re.search(r"/jobs/[^/]+-\d+/?$", path):
        return "gmail-alert:bayt", f"https://www.bayt.com{path}"
    if (host == "gulftalent.com" or host.endswith(".gulftalent.com")) and re.search(r"/jobs/[^/]+-\d+/?$", path):
        return "gmail-alert:gulftalent", f"https://www.gulftalent.com{path}"
    # Most Michael Page mail links are per-recipient click trackers; only the direct ones count here
    # (its full list is read by your own page reader).
    if re.fullmatch(r"(?:www\.)?michaelpage\.(?:co\.in|ae|com)", host) and "/job-detail/" in path:
        return "gmail-alert:michaelpage", f"https://{host}{path}"

    if (host == "myworkdayjobs.com" or host.endswith(".myworkdayjobs.com")) and "/job/" in path.lower():
        return "gmail-alert:workday", f"https://{host}{path}"
    if (host == "greenhouse.io" or host.endswith(".greenhouse.io")) and "/jobs/" in path.lower():
        return "gmail-alert:greenhouse", f"https://{host}{path}"
    if (host == "jobs.lever.co" or host.endswith(".jobs.lever.co")) and path.count("/") >= 2:
        return "gmail-alert:lever", f"https://{host}{path}"
    if (host == "jobs.ashbyhq.com" or host.endswith(".jobs.ashbyhq.com")) and path.count("/") >= 2:
        return "gmail-alert:ashby", f"https://{host}{path}"
    if re.fullmatch(r"(?:[a-z0-9-]+\.)*(?:successfactors\.(?:com|eu|cn)|sapsf\.(?:com|eu))", host) and ("jobReqId" in parsed.query or "career_job_req_id" in parsed.query):
        return "gmail-alert:successfactors", raw

    return "", ""


def _parse_email_date(date_str: str, fallback_date: dt.date) -> str:
    if date_str:
        try:
            parsed = email.utils.parsedate_to_datetime(date_str)
            if parsed is not None:
                return parsed.date().isoformat()
        except Exception:
            pass
    return ""


_GD_EST_TAIL = re.compile(
    r"(?:Easy\s*Apply|(?:\$|₹|£|€)\s*[\d,.]+[KkMm]?\s*(?:-\s*(?:\$|₹|£|€)\s*[\d,.]+[KkMm]?)?\s*\((?:Employer|Glassdoor)\s+est\.?\)|\b\d+[dhw]\b).*$",
    re.I,
)
_GD_SALARY_SPLIT = re.compile(r"\s*(?:\$|₹|£|€)\s*[\d,.]+[KkMm]?(?:\s*[-–]\s*(?:\$|₹|£|€)?\s*[\d,.]+[KkMm]?)?.*$")
_GD_LOC_GLUE = re.compile(
    r"^(.*?[a-z\u00c0-\u024f0-9.)])([A-Z\u00c0-\u024f][a-zA-Z\u00c0-\u024f .'-]+(?:,\s*[A-Z]{2})?)$"
)
_GD_KNOWN_LOC_TAIL = re.compile(
    r"^(.*?(?:[a-z\u00c0-\u024f0-9.)]|\b(?:II|III|IV|V)))("
    r"United States|United Kingdom|India|Remote|"
    r"[A-Z][a-zA-Z\u00c0-\u024f]+(?:\s+[A-Z][a-zA-Z\u00c0-\u024f]+)*,\s*[A-Z]{2}|"
    r"[A-Z][a-zA-Z\u00c0-\u024f]+(?:\s+[A-Z][a-zA-Z\u00c0-\u024f]+)*,"
    r"\s*[A-Z][a-zA-Z\u00c0-\u024f]+"
    r")$"
)
_INDEED_CO_NOISE = re.compile(r"^(.+?)\.\s+\d+\s+[^.]+?\bjobs?\s+in\s+(.+)$", re.I)


def _split_glued_location(text: str, allow_bare_city: bool = False):
    """Split Glassdoor glued '<Title><City>' like 'Senior Project EngineerExample City'."""
    t = (text or "").strip()
    if not t:
        return "", ""
    m = _GD_KNOWN_LOC_TAIL.match(t)
    if m and len(m.group(1).strip()) >= 4:
        return m.group(1).strip(), m.group(2).strip()
    m = _GD_LOC_GLUE.match(t)
    if m:
        left, right = m.group(1).strip(), m.group(2).strip()
        # Only split single-word/city-like tails when left looks like a job title or caller confirms context.
        if (len(left) >= 8 and len(right) >= 3
                and (allow_bare_city or re.search(r"\b(?:manager|engineer|lead|coordinator|analyst|director|specialist|architect|controller|administrator|head|officer|work|shift|supervisor|consultant|planner|developer|executive)\b", left, re.I))):
            return left, right
    return t, ""


def _parse_glassdoor_glued(clean: str):
    """Parse Glassdoor card anchors lacking a star rating or pipe separator."""
    if not re.search(r"(?:Easy\s*Apply|\((?:Employer|Glassdoor)\s+est\.?\)|(?:\$|₹)\s*\d+[Kk]?\s*-\s*(?:\$|₹)?\s*\d+)", clean, re.I):
        return None
    # Split off trailing salary/estimate/Easy Apply block first.
    body = _GD_SALARY_SPLIT.sub("", clean).strip()
    body = _GD_EST_TAIL.sub("", body).strip(" |-•·")
    if not body:
        return None
    # Pattern: "CompanyName - Location: ..." or "Company - $51 (Employer est.)"
    if " - " in body:
        parts = [p.strip() for p in body.split(" - ") if p.strip()]
        if len(parts) >= 2 and re.match(r"^(?:Location:|(?:\$|₹)\d)", parts[1], re.I):
            company = parts[0]
            rest = re.sub(r"^Location:\s*[^)]+\)\s*", "", parts[1], flags=re.I).strip()
            title, loc = _split_glued_location(rest)
            return title, company, loc
    # Pattern: "Tharu TechnologiesProject Manager IIHorn Lake, MS"
    m_role = re.search(
        r"^(.+?[a-z\u00c0-\u024f0-9.])("
        r"(?:Senior|Sr\.?|Junior|Jr\.?|Principal|Lead|Staff|Associate|Assistant|Regional|Global|Technical|Deputy|Chief|Field|Balance|Project|Program|Programme|Planning|Accountant|Process|Site|Operations|Manufacturing|Engineering|Maintenance|Delivery)\b.*"
        r")$",
        body,
    )
    if m_role:
        company = m_role.group(1).strip(" .-")
        rest = m_role.group(2).strip()
        title, loc = _split_glued_location(rest)
        return title, company, loc
    title, loc = _split_glued_location(body)
    return title, "", loc


def _clean_indeed_company(company: str, location: str):
    """Strip digest noise like 'UMANG INFRASTRUCTURE. 1 project manager job in Bihar'."""
    c = (company or "").strip()
    loc = (location or "").strip()
    m = _INDEED_CO_NOISE.match(c)
    if m:
        c = m.group(1).strip()
        if not loc:
            loc = m.group(2).strip()
    return c, loc


def _infer_meta(anchor_text: str, subject: str):
    """Extract best-effort (title, company, location) from anchor text and email subject."""
    clean = re.sub(r"\s+", " ", (anchor_text or "")).strip(" |-•·")
    title, company, location = "", "", ""

    # Glassdoor card anchor: "Novolex 2.9 ★Regional Continuous Improvement Manager..."
    m_gd = re.match(r"^(.+?)\s+\d\.\d\s*★\s*(.+)$", clean)
    if m_gd:
        company = m_gd.group(1).strip()
        rest = re.split(r"(?:Easy Apply|\$\d+K|₹[\d,]+K|\b\d+[dh]\b)", m_gd.group(2), maxsplit=1)[0].strip()
        if " | " in rest:
            title = rest.split(" | ")[0].strip()
        else:
            title, location = _split_glued_location(rest)
        return title, company, location

    # Glassdoor glued cards without stars (check before generic " - " split so "$50 - $51" stays intact)
    gd_glued = _parse_glassdoor_glued(clean)
    if gd_glued is not None:
        return gd_glued

    # Pattern like: "Role | Company | Location" or "Role - Company - Location"
    for sep in (" | ", " · ", " • "):
        if sep in clean:
            parts = [p.strip() for p in clean.split(sep) if p.strip()]
            if parts:
                title = parts[0]
                if len(parts) >= 2 and not re.match(r"^(?:IT|Full-time|Part-time|Contract)$", parts[1], re.I):
                    company = parts[1]
                if len(parts) >= 3:
                    location = parts[2]
                if company and not location:
                    title, location = _split_glued_location(title)
                company, location = _clean_indeed_company(company, location)
                return title, company, location

    m_at = re.match(r"^(.+?)\s+at\s+([^,;|]+?)(?:\s+in\s+(.+))?$", clean, re.I)
    if m_at:
        return m_at.group(1).strip(), m_at.group(2).strip(), (m_at.group(3) or "").strip()

    if " - " in clean:
        parts = [p.strip() for p in clean.split(" - ") if p.strip()]
        if len(parts) >= 2:
            if len(parts) >= 3:
                t_tail, loc_tail = _split_glued_location(parts[-2], allow_bare_city=True)
                if loc_tail:
                    t = " - ".join(parts[:-2] + [t_tail])
                    c, loc = _clean_indeed_company(parts[-1], loc_tail)
                    return t, c, loc
            t, c = parts[0], parts[1]
            loc = parts[2] if len(parts) >= 3 else ""
            if c and not loc:
                t, loc = _split_glued_location(t)
            c, loc = _clean_indeed_company(c, loc)
            return t, c, loc

    if clean and not NOISE_TEXT.match(clean):
        title = clean

    # Subject fallback ONLY for single-job alerts (avoid digest subjects like "Role at X. 29 more jobs")
    sub = re.sub(r"\s+", " ", (subject or "")).strip()
    is_digest = bool(re.search(r"\b\d+\s+more\s+jobs|\bnew\s+jobs\s+for\b", sub, re.I))
    if not is_digest and (not title or not company):
        m_sub = re.match(r"^(.+?)\s+(?:role|job|position)?\s*at\s+([^:|–-]+)", sub, re.I)
        if m_sub:
            title = title or m_sub.group(1).strip()
            company = company or m_sub.group(2).strip()
        elif not title and sub:
            title = re.sub(r"^[\"']|[\"']$", "", sub)[:120]

    return title, company, location


def linkedin_cards(body):
    """Join the first three plain-text card lines to the actual vacancy ID."""
    cards = {}
    for chunk in re.split(r"(?m)^-{10,}\s*$", body):
        before, marker, link = chunk.partition("View job:")
        if not marker or not link.strip():
            continue
        site, url = canonicalize_job_url(link.strip().split()[0])
        if site != "gmail-alert:linkedin":
            continue
        lines = before.splitlines()
        start = next((i + 1 for i, line in enumerate(lines) if "Manage alerts:" in line), 0)
        fields = [line.strip() for line in lines[start:] if line.strip()][:3]
        if len(fields) == 3 and all("://" not in field for field in fields):
            cards[url] = tuple(fields)
    return cards


def extract_rows_from_messages(messages: list, today: dt.date = None) -> list:
    """Extract deduplicated job rows from normalized or raw Gmail alert message dicts."""
    today = today or dt.date.today()
    rows, seen_urls = [], set()
    for raw in messages or []:
        if not isinstance(raw, dict):
            continue
        msg = _normalize_message(raw)
        subject = msg["subject"]
        received = _parse_email_date(msg["date"], today)
        body_html = msg["html"] or msg["body"]
        if "=3D" in body_html and "<a " not in body_html.lower():
            try:
                body_html = quopri.decodestring(body_html.encode("utf-8", "replace")).decode("utf-8", "replace")
            except Exception:
                pass

        parser = _AnchorParser()
        try:
            parser.feed(body_html)
        except Exception:
            pass

        candidates = list(parser.anchors)
        # Fallback plain-text URLs when email had no <a> tags
        if not candidates:
            for u in re.findall(r"https?://[^\s<>\"')]+", msg["body"] + "\n" + body_html):
                candidates.append((u, ""))

        cards = linkedin_cards(msg["body"])
        candidates.extend((url, card[0]) for url, card in cards.items())
        # An image and its title often point to the same vacancy. Prefer titled links.
        candidates.sort(key=lambda pair: not pair[1].strip() or bool(NOISE_TEXT.match(pair[1].strip())))
        links = [(canonicalize_job_url(href), anchor) for href, anchor in candidates]
        digest = len({url for (_, url), _ in links if url}) > 1
        for (site, canon), anchor_text in links:
            if not canon or canon in seen_urls:
                continue
            if anchor_text and NOISE_TEXT.match(anchor_text.strip()):
                # Keep single-job alert CTA links (e.g. "Apply Now") only when Subject names the role/employer.
                if re.search(r"\b\d+\s+more\s+jobs|\bnew\s+jobs\s+for\b", subject, re.I) or not re.search(r"\bat\s+[A-Z]", subject):
                    continue
            title, company, location = _infer_meta(anchor_text, "" if digest else subject)
            if (site in ("gmail-alert:linkedin", "gmail-alert:indeed") and " - " in anchor_text
                    and not any(sep in anchor_text for sep in (" | ", " · ", " • "))):
                # These boards use title-only anchors. Hyphens are part of the job title.
                title = anchor_text.strip()
                company = location = ""
            if canon in cards and cards[canon][0].casefold() == title.casefold():
                title, company, location = cards[canon]
            if site == "gmail-alert:indeed":
                company, location = _clean_indeed_company(company, location)
            if not title:
                continue
            seen_urls.add(canon)
            rows.append({
                "site": site,
                "title": title,
                "company": company,
                "location": location,
                "posted": "",
                "alert_received": received,
                "url": canon,
                "description": "",
                "search": f"alert: {subject[:80]}",
            })
    return rows


def _temp_dir(path):
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "jobhunt"
    try:
        base.mkdir(parents=True, exist_ok=True)
        return base
    except OSError:
        return path.parent


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=_temp_dir(path), suffix=".tmp", delete=False, mode="w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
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


def gmail_pages(service, query, limit=0):
    """List IDs across the full rolling window. Never assume the first page is complete."""
    token, tokens, ids = None, set(), set()
    while True:
        result = service.list(userId="me", q=query, pageToken=token, maxResults=100).execute()
        for item in result.get("messages", []):
            if item["id"] not in ids:
                ids.add(item["id"])
                yield item["id"]
                if limit and len(ids) >= limit:
                    return
        token = result.get("nextPageToken")
        if not token:
            return
        if token in tokens:
            raise RuntimeError("Repeated Gmail page token")
        tokens.add(token)


def api_messages(service, query, limit):
    for mid in gmail_pages(service, query, limit):
        yield mid, lambda mid=mid: service.get(userId="me", id=mid, format="full").execute()


PARSER_VERSION = 2


def import_window(items, checkpoint):
    # Keep parsed results, never raw mail. Commit each completed message so a
    # failed page can be retried without downloading the same bodies again.
    # Bump PARSER_VERSION whenever parsing logic changes so stale cached rows re-parse.
    raw_cache = json.loads(checkpoint.read_text(encoding="utf8")) if checkpoint.exists() else {}
    if raw_cache.get("__parser_version__") != PARSER_VERSION:
        cache = {"__parser_version__": PARSER_VERSION}
    else:
        cache = raw_cache
    active, rows = {}, {}
    stats = dict(messages=0, cached=0, no_links=0, duplicates=0, sources={})
    for mid, read in items:
        key = hashlib.sha256(str(mid).encode()).hexdigest()
        if key in active:
            continue
        if key in cache and isinstance(cache[key], list):
            stats["cached"] += 1
        else:
            msg = read()
            if not isinstance(msg, dict) or not any(k in msg for k in ("payload", "body", "html")):
                raise ValueError("Expected full messages, not just IDs or snippets")
            parsed = extract_rows_from_messages([msg])
            cache[key] = parsed
            write_json(checkpoint, cache)
        active[key] = cache[key]
        stats["messages"] += 1
        if not active[key]:
            stats["no_links"] += 1
        for row in active[key]:
            if row["url"] in rows:
                stats["duplicates"] += 1
                continue
            rows[row["url"]] = row
            source = row["site"]
            stats["sources"][source] = stats["sources"].get(source, 0) + 1
    stats["unique_links"] = len(rows)
    return list(rows.values()), stats, active


def fetch_from_gmail(days: int = 7, max_msgs: int = 0, query: str = "") -> list:
    # Legacy CLI only exposes --max. Widen in bounded steps so large HTML digests do not hit timeout.
    size = max_msgs or 50
    while True:
        messages = _cli_read(days, size, query)
        if max_msgs or len(messages) < size:
            return messages
        size *= 2


def _cli_read(days, max_msgs, query):
    gmail_bin = shutil.which("gmail")
    if not gmail_bin:
        raise RuntimeError("gmail CLI not found on PATH; export alert JSON or connect the Gmail plugin.")
    q = query.strip() or DEFAULT_QUERY.format(days=max(1, int(days)))
    proc = subprocess.run(
        [gmail_bin, "readonly", "read", q, "--max", str(max(1, int(max_msgs))), "--json"],
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=180,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gmail CLI exited {proc.returncode}")
    data = json.loads(proc.stdout or "[]")
    if isinstance(data, dict) and (data.get("nextPageToken") or data.get("next_page_token")):
        raise RuntimeError("CLI returned a partial page. Use --gmail-api for page tokens.")
    if isinstance(data, dict) and isinstance(data.get("messages"), list):
        return data["messages"]
    if not isinstance(data, list):
        raise ValueError("Unexpected Gmail response")
    return data


def self_test() -> None:
    sample_html = """
    <html><body>
      <a href="https://www.linkedin.com/comm/jobs/view/4498969274?trk=eml-jobs">Project Lead | Rolls-Royce | Bengaluru, India</a>
      <a href="https://www.linkedin.com/comm/jobs/view/4498969274?trk=dup">Apply Now</a>
      <a href="https://www.naukri.com/job-listings-planning-manager-abc-corp-example-city-10-to-15-years-081226001?src=alert">Planning Manager - ABC Corp - Example City</a>
      <a href="https://in.indeed.com/rc/clk?jk=b18d9d09c0b68555&from=ja">Project Engineering Manager at Atlas Copco in Pune</a>
      <a href="https://www.linkedin.com/comm/psettings/email-unsubscribe">Unsubscribe</a>
    </body></html>
    """
    b64_html = base64.urlsafe_b64encode(sample_html.encode("utf-8")).decode("ascii").rstrip("=")
    msgs = [{
        "payload": {
            "mimeType": "text/html",
            "headers": [
                {"name": "Subject", "value": "3 new jobs for Project Manager"},
                {"name": "From", "value": "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>"},
                {"name": "Date", "value": "Tue, 8 Dec 2026 02:30:00 +0000"},
            ],
            "body": {"data": b64_html},
        }
    }]
    rows = extract_rows_from_messages(msgs, dt.date(2026, 12, 8))
    assert len(rows) == 3, rows
    assert rows[0]["url"] == "https://www.linkedin.com/jobs/view/4498969274", rows[0]
    assert rows[0]["company"] == "Rolls-Royce" and rows[0]["location"] == "Bengaluru, India", rows[0]
    assert rows[1]["url"] == "https://www.naukri.com/job-listings-planning-manager-abc-corp-example-city-10-to-15-years-081226001", rows[1]
    assert rows[2]["url"] == "https://in.indeed.com/viewjob?jk=b18d9d09c0b68555", rows[2]
    print("self-test passed (LinkedIn, Naukri, Indeed normalization + dedup + unsubscribe skip)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input_json", nargs="?", help="Saved alert emails JSON file")
    ap.add_argument("--from-gmail", action="store_true", help="Read recent job-alert emails via gmail CLI")
    ap.add_argument("--days", type=int, default=7, help="Look back N days with --from-gmail (default: 7)")
    ap.add_argument("--max", type=int, default=0, dest="max_msgs", help="Max emails to read via --from-gmail")
    ap.add_argument("--query", default="", help="Custom Gmail search query when using --from-gmail")
    ap.add_argument("--out", default="", help="Output JSON path (default: discovery/extra_alerts_<date>.json)")
    ap.add_argument("--test", action="store_true", help="Run offline self-test and exit")
    ap.add_argument("--gmail-api", type=Path, help="Private authorized-user OAuth file for read-only Gmail")
    args = ap.parse_args()

    if args.test:
        self_test()
        return 0

    if sum(map(bool, (args.input_json, args.from_gmail, args.gmail_api))) != 1 or args.max_msgs < 0:
        ap.error("Choose one mail source and a nonnegative --max")
    today = dt.date.today()
    dst = Path(args.out) if args.out else OUT / f"extra_alerts_{today.isoformat()}.json"
    health = dst.with_suffix(".health.json")
    query = args.query.strip() or DEFAULT_QUERY.format(days=max(1, args.days))
    origin = str(args.gmail_api or args.input_json or "cli")
    digest = hashlib.sha256(("cards-v3:" + origin + query).encode()).hexdigest()[:16]
    checkpoint = dst.parent / f".alert_cache_{digest}.json"
    try:
        if args.gmail_api:
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            creds = Credentials.from_authorized_user_file(
                str(args.gmail_api), ["https://www.googleapis.com/auth/gmail.readonly"])
            service = build("gmail", "v1", credentials=creds, cache_discovery=False).users().messages()
            items = api_messages(service, query, args.max_msgs)
        else:
            if args.from_gmail:
                messages = fetch_from_gmail(args.days, args.max_msgs, query)
            else:
                raw = json.loads(Path(args.input_json).read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict) and (raw.get("nextPageToken") or raw.get("next_page_token")):
                    raise ValueError("Incomplete export. Combine all pages first.")
                messages = raw["messages"] if isinstance(raw, dict) else raw
            if not isinstance(messages, list):
                raise ValueError("Expected a list of messages")
            items = ((json.dumps(m, sort_keys=True), lambda m=m: m)
                     for m in messages[:args.max_msgs or None])
        rows, stats, active = import_window(items, checkpoint)
        stats["status"] = ("limited" if args.max_msgs and stats["messages"] >= args.max_msgs
                           else "empty" if not rows else "review" if stats["no_links"] else "ok")
        write_json(dst, rows)
        write_json(health, stats)
        write_json(checkpoint, active)
    except Exception as exc:
        write_json(health, {"status": "failed", "reason": type(exc).__name__})
        detail = str(exc) if type(exc) in (RuntimeError, ValueError, ModuleNotFoundError) else type(exc).__name__
        sys.stderr.write(f"Mail import failed: {detail}. Retry with the same input.\n")
        return 1
    print(f"{stats['status']}: {len(rows)} unique jobs from {stats['messages']} emails -> {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
