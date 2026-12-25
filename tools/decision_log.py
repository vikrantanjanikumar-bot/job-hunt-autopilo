"""Shared decision log for all three AIs (Item C, 23 Dec 2026).

Columns (exact):
    posting_id, url, employer, title, city, score, decision, reason, who, date

Append-only CSV so full scoring/re-scoring history is preserved. `latest_by_id()`
returns the most recent row per posting_id.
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
from jd_store import posting_id  # noqa: E402

DEFAULT_LOG = Path(__file__).resolve().parent.parent / "discovery" / "decision_log.csv"
COLUMNS = [
    "posting_id",
    "url",
    "employer",
    "title",
    "city",
    "score",
    "decision",
    "reason",
    "who",
    "date",
]


# A keyword count is a reading order. It never closes a job, so it is stored as "estimate".
FORMULA = re.compile(r"\b(?:duties|domain)\s*=\s*\d+|automated estimate|screen score", re.I)
OPEN = {"", "estimate", "review", "recheck"}  # nobody has answered apply, skip, hold or closed yet


def is_open(row: dict) -> bool:
    """True when the job still needs somebody to read it and decide."""
    return (row.get("decision") or "").strip().lower() in OPEN or bool(FORMULA.search(row.get("reason") or ""))


def _ensure_header(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size == 0:
        with open(path, "w", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=COLUMNS).writeheader()


def append_decisions(rows: list[dict], *, path: Path = DEFAULT_LOG) -> int:
    """Append one or more decision records cleanly (auto-derives posting_id from url)."""
    _ensure_header(path)
    today = dt.date.today().isoformat()
    written = 0
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        for r in rows:
            url = str(r.get("url") or "").strip()
            pid = str(r.get("posting_id") or "").strip() or posting_id(url)
            decision = str(r.get("decision") or "").strip().lower()
            if FORMULA.search(str(r.get("reason") or "")):
                decision = "estimate"
            w.writerow({
                "posting_id": pid,
                "url": url,
                "employer": str(r.get("employer") or "").strip(),
                "title": str(r.get("title") or "").strip(),
                "city": str(r.get("city") or "").strip(),
                "score": str(r.get("score") if r.get("score") is not None else "").strip(),
                "decision": decision,
                "reason": str(r.get("reason") or "").replace("\n", " ").strip(),
                "who": str(r.get("who") or "").strip(),
                "date": str(r.get("date") or today).strip(),
            })
            written += 1
    return written


def read_all(*, path: Path = DEFAULT_LOG) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def latest_by_id(*, path: Path = DEFAULT_LOG) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in read_all(path=path):
        pid = (row.get("posting_id") or "").strip()
        if pid and not (pid in out and is_open(row) and not is_open(out[pid])):
            out[pid] = row  # a later estimate does not reopen a job somebody has decided
    return out


def summary(*, path: Path = DEFAULT_LOG) -> dict:
    latest = latest_by_id(path=path)
    counts: dict[str, int] = {}
    by_who: dict[str, int] = {}
    for r in latest.values():
        d = r.get("decision") or "blank"
        counts[d] = counts.get(d, 0) + 1
        w = r.get("who") or "unknown"
        by_who[w] = by_who.get(w, 0) + 1
    return {
        "path": str(path),
        "total_rows": len(read_all(path=path)),
        "unique_postings": len(latest),
        "by_decision": counts,
        "by_who": by_who,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--path", type=Path, default=DEFAULT_LOG)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--url", required=True)
    p_add.add_argument("--employer", default="")
    p_add.add_argument("--title", default="")
    p_add.add_argument("--city", default="")
    p_add.add_argument("--score", default="")
    p_add.add_argument("--decision", required=True)
    p_add.add_argument("--reason", default="")
    p_add.add_argument("--who", required=True)
    p_add.add_argument("--date", default="")

    p_get = sub.add_parser("lookup")
    p_get.add_argument("url_or_id")

    sub.add_parser("summary")
    args = ap.parse_args()

    if args.cmd == "add":
        append_decisions([vars(args)], path=args.path)
        print(json.dumps({"ok": True, "posting_id": posting_id(args.url)}))
        return 0
    if args.cmd == "lookup":
        latest = latest_by_id(path=args.path)
        key = args.url_or_id if args.url_or_id in latest else posting_id(args.url_or_id)
        print(json.dumps(latest.get(key) or {}, ensure_ascii=False))
        return 0 if key in latest else 1
    if args.cmd == "summary":
        print(json.dumps(summary(path=args.path), ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
