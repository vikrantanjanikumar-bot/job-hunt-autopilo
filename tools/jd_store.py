"""Shared job-description store keyed by canonical posting ID (Item D, 23 Dec 2026).

Invariant:
    An empty, short, refused, or error read (HTTP 403/406/429, Cloudflare, cookie gate)
    NEVER overwrites an already-saved valid job description.

Usage:
    python -I tools/jd_store.py save --url URL --text-file FILE [--title T] [--company C] [--source S]
    python -I tools/jd_store.py get --url URL
    python -I tools/jd_store.py stats
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "discovery" / "jd_store"
REFUSED_PATTERNS = re.compile(
    r"(cookies are not enabled|access denied|attention required|cloudflare|"
    r"just a moment\.\.\.|verify you are human|captcha|http\s*(403|406|429)|"
    r"too many requests|service unavailable|robot check|sign in to view)",
    re.I,
)
MIN_VALID_CHARS = 120
SHORTER = 0.7  # a new text under 70% of the saved length is taken as a cut-off read


def posting_id(url: str) -> str:
    """Return a canonical, stable posting ID for any job URL."""
    raw = (url or "").strip()
    if not raw:
        return "empty"
    p = urlparse(raw)
    host = (p.netloc or "").lower().removeprefix("www.")
    path = p.path or ""
    qs = parse_qs(p.query)

    # LinkedIn
    m = re.search(r"/(?:comm/)?jobs/view/(\d+)", path)
    if "linkedin.com" in host and m:
        return f"li_{m.group(1)}"

    # Indeed
    if "indeed." in host and qs.get("jk"):
        return f"in_{qs['jk'][0]}"

    # Naukri / NaukriGulf
    if "naukri" in host:
        m = re.search(r"(\d{9,})", path)
        if m:
            prefix = "ng" if "naukrigulf" in host else "nk"
            return f"{prefix}_{m.group(1)}"

    # Glassdoor
    if "glassdoor." in host:
        for k in ("jl", "jobListingId"):
            if qs.get(k):
                return f"gd_{qs[k][0]}"

    # SmartRecruiters
    m = re.search(r"/([^/]+)/(\d{10,})", path)
    if "smartrecruiters.com" in host and m:
        return f"sr_{m.group(1).lower()}_{m.group(2)}"

    # Workday
    if "myworkdayjobs.com" in host:
        m = re.search(r"([A-Za-z0-9]+[_-]\d{4,})", path)
        if m:
            return f"wd_{host.split('.')[0]}_{m.group(1)}"

    # Fallback: normalized URL hash
    norm = f"{host}{path.rstrip('/')}"
    if qs.get("job"):
        norm += f"?job={qs['job'][0]}"
    elif qs.get("SRNO"):
        norm += f"?SRNO={qs['SRNO'][0]}"
    return "url_" + hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def is_refused_or_empty(text: str) -> bool:
    """True if text is empty, too short, or looks like a block/refusal/cookie-gate page."""
    cleaned = (text or "").strip()
    if len(cleaned) < MIN_VALID_CHARS:
        return True
    if len(cleaned) < 1200 and REFUSED_PATTERNS.search(cleaned):
        return True
    return False


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.gettempdir()) / "jobhunt_jd_store"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(tmp_dir), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        try:
            os.replace(tmp_name, path)
        except OSError:
            # Cross-device fallback (e.g., Temp on C: vs OneDrive target)
            path.write_text(content, encoding="utf-8", newline="\n")
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _load_index(root: Path) -> dict[str, dict]:
    idx_path = root / "index.json"
    if not idx_path.exists():
        return {}
    try:
        return json.loads(idx_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_index(root: Path, index: dict[str, dict]) -> None:
    _atomic_write(root / "index.json", json.dumps(index, ensure_ascii=False, indent=2))


def save_jd(
    url: str,
    text: str,
    *,
    title: str = "",
    company: str = "",
    location: str = "",
    source: str = "",
    root: Path = DEFAULT_ROOT,
) -> dict:
    """Save JD text keyed by canonical posting ID. Never overwrites valid text with empty/refused."""
    pid = posting_id(url)
    root.mkdir(parents=True, exist_ok=True)
    txt_path = root / f"{pid}.txt"
    index = _load_index(root)

    existing_text = txt_path.read_text(encoding="utf-8") if txt_path.exists() else ""
    existing_valid = not is_refused_or_empty(existing_text)
    new_bad = is_refused_or_empty(text)

    if new_bad and existing_valid:
        return {
            "posting_id": pid,
            "action": "kept_existing",
            "reason": "new text empty/refused; preserved valid saved JD",
            "chars": len(existing_text),
            "path": str(txt_path),
        }
    if new_bad and not existing_valid:
        return {
            "posting_id": pid,
            "action": "rejected_bad",
            "reason": "text empty/refused and no valid JD stored",
            "chars": len((text or "").strip()),
            "path": str(txt_path),
        }

    cleaned = text.strip()
    if existing_valid and len(cleaned) < SHORTER * len(existing_text.strip()):
        return {
            "posting_id": pid,
            "action": "kept_existing",
            "reason": "new text much shorter than the saved one",
            "chars": len(existing_text),
            "path": str(txt_path),
        }
    _atomic_write(txt_path, cleaned)
    entry = {
        "posting_id": pid,
        "url": (url or "").strip(),
        "title": title,
        "company": company,
        "location": location,
        "source": source,
        "chars": len(cleaned),
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    index[pid] = entry
    _save_index(root, index)
    return {
        "posting_id": pid,
        "action": "updated" if existing_valid else "saved",
        "chars": len(cleaned),
        "path": str(txt_path),
    }


def save_many(rows: list[dict], *, source: str = "", root: Path = DEFAULT_ROOT) -> dict:
    """Save a whole run with one index write. Same rules as save_jd. Rows need url and description."""
    root.mkdir(parents=True, exist_ok=True)
    added, counts = {}, {"saved": 0, "kept": 0, "refused": 0}
    for row in rows:
        url, text = str(row.get("url") or "").strip(), str(row.get("description") or "").strip()
        if not url or is_refused_or_empty(text):
            counts["refused"] += 1
            continue
        pid = posting_id(url)
        path = root / f"{pid}.txt"
        old = path.read_text(encoding="utf-8").strip() if path.exists() else ""
        if old == text or (not is_refused_or_empty(old) and len(text) < SHORTER * len(old)):
            counts["kept"] += 1
            continue
        _atomic_write(path, text)
        added[pid] = {
            "posting_id": pid, "url": url, "title": row.get("title") or "",
            "company": row.get("company") or row.get("employer") or "", "location": row.get("location") or "",
            "source": source, "chars": len(text),
            "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        counts["saved"] += 1
    if added:
        index = _load_index(root)  # read late, so another AI's entries are kept
        index.update(added)
        _save_index(root, index)
    return counts


def get_jd(url_or_id: str, *, root: Path = DEFAULT_ROOT) -> tuple[str, dict | None]:
    pid = url_or_id if re.match(r"^(li|in|nk|ng|gd|sr|wd|url)_[A-Za-z0-9_-]+$", url_or_id) else posting_id(url_or_id)
    txt_path = root / f"{pid}.txt"
    index = _load_index(root)
    if not txt_path.exists():
        return "", index.get(pid)
    return txt_path.read_text(encoding="utf-8"), index.get(pid)


def stats(*, root: Path = DEFAULT_ROOT) -> dict:
    index = _load_index(root)
    txt_files = list(root.glob("*.txt"))
    return {"root": str(root), "indexed": len(index), "files": len(txt_files)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_save = sub.add_parser("save")
    p_save.add_argument("--url", required=True)
    p_save.add_argument("--text-file", required=True, type=Path)
    p_save.add_argument("--title", default="")
    p_save.add_argument("--company", default="")
    p_save.add_argument("--location", default="")
    p_save.add_argument("--source", default="")

    p_get = sub.add_parser("get")
    p_get.add_argument("url_or_id")

    sub.add_parser("stats")
    args = ap.parse_args()

    if args.cmd == "save":
        res = save_jd(
            args.url,
            args.text_file.read_text(encoding="utf-8", errors="replace"),
            title=args.title,
            company=args.company,
            location=args.location,
            source=args.source,
            root=args.root,
        )
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.cmd == "get":
        text, meta = get_jd(args.url_or_id, root=args.root)
        print(json.dumps({"chars": len(text), "meta": meta}, ensure_ascii=False))
        return 0 if text else 1
    if args.cmd == "stats":
        print(json.dumps(stats(root=args.root), ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
