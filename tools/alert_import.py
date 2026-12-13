"""Convert job-alert emails into normalized JSON for ``tools/discover.py --extra``.

Reads either:
  1. A saved JSON file of emails (``[{"subject", "from", "date", "body"|"html"}, ...]`` or Gmail API JSON)
  2. Live Gmail alert emails via ``--from-gmail`` using the installed ``gmail`` CLI (read-only)

Usage:
    python -I tools/alert_import.py --from-gmail --days 7
    python -I tools/alert_import.py discovery/alert_mails_2026-12-08.json
    python -I tools/alert_import.py --test

Outputs ``discovery/extra_alerts_<date>.json`` with keys expected by
``python -I tools/discover.py --extra <file>``.
"""
import argparse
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
    'from:naukrigulf.com OR from:successfactors.com OR from:myworkday.com'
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
    mime = (payload.get("mimeType") or "").lower()
    body_data = (payload.get("body") or {}).get("data")
    if body_data:
        decoded = _decode_b64url(body_data)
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
    parsed = urllib.parse.urlparse(raw)
    host = parsed.netloc.lower()
    path = parsed.path or ""
    qs = urllib.parse.parse_qs(parsed.query)

    # Unwrap common tracking redirect query params (?url=... or ?u=...)
    for key in ("url", "u", "dest", "redirect", "target"):
        if key in qs and qs[key] and qs[key][0].startswith(("http://", "https://")):
            inner = canonicalize_job_url(qs[key][0])
            if inner[1]:
                return inner

    if "linkedin.com" in host:
        m = re.search(r"/(?:comm/)?jobs/view/(\d+)", path)
        if m:
            return "gmail-alert:linkedin", f"https://www.linkedin.com/jobs/view/{m.group(1)}"
        return "", ""

    if "naukri.com" in host and "/job-listings-" in path.lower():
        return "gmail-alert:naukri", f"https://www.naukri.com{path}"

    if "naukrigulf.com" in host and "-jid-" in path.lower():
        return "gmail-alert:naukrigulf", f"https://www.naukrigulf.com{path}"

    if "indeed.com" in host:
        jk = (qs.get("jk") or qs.get("vjk") or [""])[0].strip()
        if jk:
            return "gmail-alert:indeed", f"https://{host}/viewjob?jk={urllib.parse.quote(jk)}"
        if "/viewjob" in path or "/rc/clk" in path or "/pagead/clk" in path:
            return "gmail-alert:indeed", raw
        return "", ""

    if "glassdoor." in host:
        if "/job-listing/" in path.lower() or "joblistingid" in parsed.query.lower():
            return "gmail-alert:glassdoor", raw
        return "", ""

    if "foundit.in" in host and "/job/" in path.lower():
        return "gmail-alert:foundit", f"https://www.foundit.in{path}"

    # Shine alerts link to individual jobs; exclude category/search and account pages.
    hostname = (parsed.hostname or "").lower()
    if hostname == "shine.com" or hostname.endswith(".shine.com"):
        if re.fullmatch(r"/jobs/(?:[^/]+/)+\d+/?", path):
            return "gmail-alert:shine", f"https://www.shine.com{path.rstrip('/')}"
        return "", ""

    if "iimjobs.com" in host and "/j/" in path.lower():
        return "gmail-alert:iimjobs", f"https://www.iimjobs.com{path}"

    if "myworkdayjobs.com" in host and "/job/" in path.lower():
        return "gmail-alert:workday", f"https://{host}{path}"
    if "greenhouse.io" in host and "/jobs/" in path.lower():
        return "gmail-alert:greenhouse", f"https://{host}{path}"
    if "jobs.lever.co" in host and path.count("/") >= 2:
        return "gmail-alert:lever", f"https://{host}{path}"
    if "jobs.ashbyhq.com" in host and path.count("/") >= 2:
        return "gmail-alert:ashby", f"https://{host}{path}"
    if "successfactors" in host and ("jobReqId" in parsed.query or "career_job_req_id" in parsed.query):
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
    return fallback_date.isoformat()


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
            title = rest
        return title, company, location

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
                return title, company, location

    m_at = re.match(r"^(.+?)\s+at\s+([^,;|]+?)(?:\s+in\s+(.+))?$", clean, re.I)
    if m_at:
        return m_at.group(1).strip(), m_at.group(2).strip(), (m_at.group(3) or "").strip()

    if " - " in clean:
        parts = [p.strip() for p in clean.split(" - ") if p.strip()]
        if len(parts) >= 2:
            return parts[0], parts[1], parts[2] if len(parts) >= 3 else ""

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


def extract_rows_from_messages(messages: list, today: dt.date = None) -> list:
    """Extract deduplicated job rows from normalized or raw Gmail alert message dicts."""
    today = today or dt.date.today()
    rows, seen_urls = [], set()
    for raw in messages or []:
        if not isinstance(raw, dict):
            continue
        msg = _normalize_message(raw)
        subject = msg["subject"]
        posted = _parse_email_date(msg["date"], today)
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

        for href, anchor_text in candidates:
            site, canon = canonicalize_job_url(href)
            if not canon or canon in seen_urls:
                continue
            if anchor_text and NOISE_TEXT.match(anchor_text.strip()):
                # Keep single-job alert CTA links (e.g. "Apply Now") only when Subject names the role/employer.
                if re.search(r"\b\d+\s+more\s+jobs|\bnew\s+jobs\s+for\b", subject, re.I) or not re.search(r"\bat\s+[A-Z]", subject):
                    continue
            title, company, location = _infer_meta(anchor_text, subject)
            if not title:
                continue
            seen_urls.add(canon)
            rows.append({
                "site": site,
                "title": title,
                "company": company,
                "location": location,
                "posted": posted,
                "url": canon,
                "description": "",
                "search": f"alert: {subject[:80]}",
            })
    return rows


def fetch_from_gmail(days: int = 7, max_msgs: int = 25, query: str = "") -> list:
    gmail_bin = shutil.which("gmail")
    if not gmail_bin:
        raise RuntimeError("gmail CLI not found on PATH; export alert JSON or connect the Gmail plugin.")
    q = query.strip() or DEFAULT_QUERY.format(days=max(1, int(days)))
    proc = subprocess.run(
        [gmail_bin, "readonly", "read", q, "--max", str(max(1, int(max_msgs))), "--json"],
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gmail CLI exited {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:200]}")
    data = json.loads(proc.stdout or "[]")
    if isinstance(data, dict) and isinstance(data.get("messages"), list):
        return data["messages"]
    return data if isinstance(data, list) else []


def self_test() -> None:
    sample_html = """
    <html><body>
      <a href="https://www.linkedin.com/comm/jobs/view/4498969274?trk=eml-jobs">Project Lead | Rolls-Royce | Bengaluru, India</a>
      <a href="https://www.linkedin.com/comm/jobs/view/4498969274?trk=dup">Apply Now</a>
      <a href="https://www.naukri.com/job-listings-planning-manager-abc-corp-surat-10-to-15-years-081226001?src=alert">Planning Manager - ABC Corp - Surat</a>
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
    assert rows[1]["url"] == "https://www.naukri.com/job-listings-planning-manager-abc-corp-surat-10-to-15-years-081226001", rows[1]
    assert rows[2]["url"] == "https://in.indeed.com/viewjob?jk=b18d9d09c0b68555", rows[2]
    print("self-test passed (LinkedIn, Naukri, Indeed normalization + dedup + unsubscribe skip)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input_json", nargs="?", help="Saved alert emails JSON file")
    ap.add_argument("--from-gmail", action="store_true", help="Read recent job-alert emails via gmail CLI")
    ap.add_argument("--days", type=int, default=7, help="Look back N days with --from-gmail (default: 7)")
    ap.add_argument("--max", type=int, default=25, dest="max_msgs", help="Max emails to read via --from-gmail")
    ap.add_argument("--query", default="", help="Custom Gmail search query when using --from-gmail")
    ap.add_argument("--out", default="", help="Output JSON path (default: discovery/extra_alerts_<date>.json)")
    ap.add_argument("--test", action="store_true", help="Run offline self-test and exit")
    args = ap.parse_args()

    if args.test:
        self_test()
        return 0

    if args.from_gmail:
        try:
            messages = fetch_from_gmail(args.days, args.max_msgs, args.query)
        except Exception as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
    elif args.input_json:
        raw = json.loads(Path(args.input_json).read_text(encoding="utf-8"))
        messages = raw.get("messages", []) if isinstance(raw, dict) else raw
    else:
        ap.error("provide an input JSON file or pass --from-gmail (or --test)")
        return 2

    today = dt.date.today()
    rows = extract_rows_from_messages(messages, today)
    OUT.mkdir(exist_ok=True)
    dst = Path(args.out) if args.out else (OUT / f"extra_alerts_{today.isoformat()}.json")
    dst.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Extracted {len(rows)} unique job link(s) from {len(messages)} email(s) -> {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
