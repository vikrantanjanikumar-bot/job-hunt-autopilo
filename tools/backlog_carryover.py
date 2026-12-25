"""Carry-over backlog builder (Item B, 23 Dec 2026).

Ensures no shortlisted job without a description or decision disappears between runs.
Subtracts rows already decided in discovery/decision_log.csv and exact employer+title
matches already in tools/tracker_index.csv, then sorts:
    1. Home state locations first
    2. Planning / Project Controls / Scheduler / PMO titles next
    3. Highest pre_score descending
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I does not add this folder
from decision_log import DEFAULT_LOG, is_open, latest_by_id  # noqa: E402
from jd_store import DEFAULT_ROOT as DEFAULT_JD_STORE, posting_id  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DEFAULT_BACKLOG = REPO / "discovery" / "unread_backlog_2026-12-23.csv"
DEFAULT_PLACES = REPO / "discovery" / "tracker_places.csv"
DEFAULT_TRACKER = REPO / "tools" / "tracker_index.csv"
DEFAULT_OUT = REPO / "discovery" / "carryover_queue.csv"

GUJARAT_RE = re.compile(r'(?:home_city|home_state)', re.I)
CONTROLS_RE = re.compile(
    r"\b(planning|planner|scheduler|scheduling|project controls?|cost control|pmo|controls manager|"
    r"turnaround|p6|primavera|control engineer)\b",
    re.I,
)
OUT_COLS = [
    "priority_bucket",
    "posting_id",
    "pre_score",
    "employer",
    "title",
    "location",
    "posted",
    "site",
    "text_held",
    "url",
]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


# These two sites are read at a fixed low volume. Older jobs there that still need a page read stay in
# the CSV for a person or an AI to pick from. The automatic feed takes none from LinkedIn, and from
# Naukri only the number given with --naukri (hunt_all: 10, Home state first; user decision, 23 Dec 2026).
PACED = re.compile(r"^https?://([\w-]+\.)*(naukri|linkedin)\.com/", re.I)


def shortlists(today: dt.date | None = None, days: int = 21) -> list[Path]:
    """Every shortlist of the last days, newest first, then the one-off backlog list."""
    today = today or dt.date.today()
    dated = []
    for f in (REPO / "discovery").glob("shortlist_*.csv"):
        m = re.search(r"(\d{4}-\d{2}-\d{2})", f.name)
        if m and 0 <= (today - dt.date.fromisoformat(m[1])).days <= days:
            dated.append(f)
    return sorted(dated, key=lambda f: f.name, reverse=True) + [DEFAULT_BACKLOG]


def _too_old(row: dict, today: dt.date, days: int = 30) -> bool:
    """Job-board postings only: an opening still listed by its employer has no age limit."""
    if str(row.get("site") or "").startswith("career-site"):
        return False
    try:
        return (today - dt.date.fromisoformat(str(row.get("posted") or "")[:10])).days > days
    except ValueError:
        return False


def _load_places(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    return dict(l.split("|", 1) for l in lines if "|" in l)


def _elsewhere(location: str, places: list[str]) -> bool:
    """True only when every tracked copy is known to be in another city."""
    import hunter
    return bool(places) and all(p and hunter.same_place(location, p) is False for p in places)


def _load_tracker_keys(tracker_path: Path, places_path: Path | None = None) -> dict[tuple[str, str], list[str]]:
    keys: dict[tuple[str, str], list[str]] = {}
    places = _load_places(places_path) if places_path else {}
    if not tracker_path.exists():
        return keys
    with open(tracker_path, encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            parts = line.strip().split("|")
            if len(parts) >= 3:
                keys.setdefault((_norm(parts[1]), _norm(parts[2])), []).append(places.get(parts[0], ""))
    return keys


def _priority(loc: str, title: str) -> tuple[int, str]:
    is_gj = bool(GUJARAT_RE.search(loc))
    is_ctrl = bool(CONTROLS_RE.search(title))
    if is_gj and is_ctrl:
        return 1, "P1_home_controls"
    if is_gj:
        return 2, "P2_home_other"
    if is_ctrl:
        return 3, "P3_controls_other"
    return 4, "P4_general"


def build_carryover(
    sources: list[Path],
    *,
    decision_path: Path = DEFAULT_LOG,
    tracker_path: Path = DEFAULT_TRACKER,
    jd_root: Path = DEFAULT_JD_STORE,
    out_path: Path = DEFAULT_OUT,
    places_path: Path | None = None,
    json_path: Path | None = None,
    top: int = 40,
    naukri: int = 0,
    today: dt.date | None = None,
) -> dict:
    today = today or dt.date.today()
    latest = latest_by_id(path=decision_path)
    decided = {k for k, r in latest.items() if not is_open(r)}
    tried = {k for k, r in latest.items() if r.get("who") == "hunt"}  # page visited before, no usable text
    tracked = _load_tracker_keys(tracker_path, places_path)
    skipped_old = 0
    seen: dict[str, dict] = {}
    skipped_decided = 0
    skipped_tracked = 0

    for src in sources:
        if not src.exists():
            continue
        with open(src, encoding="utf-8-sig", newline="", errors="replace") as f:
            for row in csv.DictReader(f):
                url = (row.get("url") or "").strip()
                if not url:
                    continue
                pid = posting_id(url)
                if pid in seen:
                    continue
                if pid in decided:
                    skipped_decided += 1
                    continue
                emp = (row.get("employer") or row.get("company") or "").strip()
                title = (row.get("title") or row.get("role") or "").strip()
                loc = (row.get("location") or row.get("city") or "").strip()
                key = (_norm(emp), _norm(title))
                if key in tracked and not _elsewhere(loc, tracked[key]):
                    skipped_tracked += 1
                    continue
                if _too_old(row, today):
                    skipped_old += 1
                    continue
                rank, bucket = _priority(loc, title)
                text_held = "yes" if (jd_root / f"{pid}.txt").exists() else "no"
                try:
                    ps = int(float(row.get("pre_score") or row.get("score") or 0))
                except ValueError:
                    ps = 0
                seen[pid] = {
                    "_rank": rank,
                    "priority_bucket": bucket,
                    "posting_id": pid,
                    "pre_score": ps,
                    "employer": emp,
                    "title": title,
                    "location": loc,
                    "posted": (row.get("posted") or "").strip(),
                    "site": (row.get("site") or "").strip(),
                    "text_held": text_held,
                    "url": url,
                }

    ordered = sorted(seen.values(), key=lambda r: (r["_rank"], -r["pre_score"], r["employer"].lower()))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUT_COLS)
        w.writeheader()
        for r in ordered:
            w.writerow({k: r[k] for k in OUT_COLS})

    if json_path:  # input for board_jd: the first rows, in the same shape as a descriptions snapshot
        picked, reads = [], 0
        for r in ordered:
            if PACED.match(r["url"]) and r["text_held"] != "yes":
                if not r["posting_id"].startswith("nk_") or r["posting_id"] in tried or reads >= naukri:
                    continue
                reads += 1
            picked.append(r)
        feed = [{"url": r["url"], "title": r["title"], "company": r["employer"], "location": r["location"],
                 "posted": r["posted"], "site": r["site"] or "carry-over", "score": r["pre_score"], "description": "",
                 "jd_status": "needs employer page", "review": "carried over",
                 "store_only": bool(PACED.match(r["url"])) and r["text_held"] == "yes"} for r in picked[:top]]
        json_path.write_text(json.dumps(feed, ensure_ascii=False, indent=1), encoding="utf-8")

    buckets: dict[str, int] = {}
    for r in ordered:
        b = r["priority_bucket"]
        buckets[b] = buckets.get(b, 0) + 1
    return {
        "out": str(out_path),
        "remaining": len(ordered),
        "skipped_decided": skipped_decided,
        "skipped_tracked": skipped_tracked,
        "skipped_old": skipped_old,
        "by_bucket": buckets,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", action="append", type=Path, help="Input shortlist/backlog CSV(s)")
    ap.add_argument("--decisions", type=Path, default=DEFAULT_LOG)
    ap.add_argument("--tracker", type=Path, default=DEFAULT_TRACKER)
    ap.add_argument("--jd-root", type=Path, default=DEFAULT_JD_STORE)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--json", type=Path, help="also write the first rows as input for board_jd.py")
    ap.add_argument("--top", type=int, default=40, help="rows in --json (default 40, keeps page reading low)")
    ap.add_argument("--naukri", type=int, default=0,
                    help="how many Naukri jobs without a saved text may go into --json (default 0; LinkedIn: never)")
    args = ap.parse_args()

    srcs = args.source or shortlists()
    res = build_carryover(
        srcs,
        decision_path=args.decisions,
        tracker_path=args.tracker,
        jd_root=args.jd_root,
        out_path=args.out,
        places_path=DEFAULT_PLACES,
        json_path=args.json,
        top=args.top,
        naukri=args.naukri,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
