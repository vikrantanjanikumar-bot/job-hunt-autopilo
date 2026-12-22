"""Read-only reconciliation of the application queue with a fresh tracker CSV."""
import csv
import hashlib
import json
import os
import re
import time
from pathlib import Path

TERMINAL = {"submitted", "skipped", "closed", "withdrawn"}
MAX_AGE = 7200


def norm(value):
    return " ".join(str(value or "").casefold().split())


def employer_name(value):
    # Legal suffixes are safe to omit; keep divisions and locations.
    return re.sub(r"\s+(?:india\s+)?(?:(?:private|pvt\.?|limited|ltd\.?)\s*)+$", "", norm(value)).strip()


def same_employer(a, b):
    a, b = employer_name(a), employer_name(b)
    if a == b:
        return True
    # A parenthetical acronym explicitly identifies the short name.
    return bool(re.fullmatch(r".+ \(" + re.escape(a) + r"\)", b)
                or re.fullmatch(r".+ \(" + re.escape(b) + r"\)", a))


def role_name(value):
    text = norm(value)
    # Queue notes sometimes append the city to the role and abbreviate common
    # titles. Keep locations out of role comparisons without collapsing distinct roles.
    text = re.sub(r"\s*\((?:noida|gurgaon|gurugram|bengaluru|bangalore|mumbai|pune|chennai|hyderabad|ahmedabad|vadodara|surat|dubai|abu dhabi|riyadh)\)\s*$", "", text)
    for short, full in (("sr", "senior"), ("assoc", "associate"), ("gm", "general manager"),
                        ("pm", "project management"),
                        ("engg", "engineering")):
        text = re.sub(r"\b" + short + r"\b\.?", full, text)
    return " ".join(re.findall(r"\w+", text))


def session_id():
    return os.environ.get("CODEX_THREAD_ID") or os.environ.get("CLAUDE_SESSION_ID") or str(os.getppid())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_tracker(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    header = next((i for i, r in enumerate(rows)
                   if r and norm(r[0]) == "job id" and len(r) >= 12), None)
    if header is None:
        raise ValueError("Tracker CSV must include the Job ID header and columns A:L")
    result = {}
    for r in rows[header + 1:]:
        if not r or not re.fullmatch(r"J\d+", str(r[0]).strip(), re.I):
            continue
        r += [""] * max(0, 15 - len(r))
        job = r[0].strip().upper()
        if job in result:
            raise ValueError("Duplicate tracker Job ID: " + job)
        result[job] = {"employer": r[2], "role": r[3], "location": r[4],
                       "req": r[6], "source": r[7], "action": r[10], "stage": r[11],
                       "priority": r[1]}
    return result


def identifiers(row):
    # Match a requisition only within the same employer. URL paths retain query
    # parameters because some portals put the requisition in the query.
    req = norm(row.get("req"))
    ids = set()
    if req and req not in {"n/a", "unknown", "not verified"}:
        ids.add(("req", norm(row.get("employer")), req))
    for field in ("req", "source", "action"):
        for url in re.findall(r"https?://[^\s<>\"']+", row.get(field) or "", re.I):
            ids.add(("url", url.rstrip(".,);")))
    return ids


def check_queue(queue, tracker, job=None):
    owners = {}
    for jid, row in tracker.items():
        for ident in identifiers(row):
            owners.setdefault(ident, set()).add(jid)
    results = []
    for q in queue:
        if q.get("status") != "queued" or (job and q.get("job", "").upper() != job.upper()):
            continue
        jid = q["job"].upper()
        row = tracker.get(jid)
        issues = []
        if row is None:
            issues.append("missing tracker row")
        else:
            stage = norm(row["stage"])
            if any(stage.startswith(t) for t in TERMINAL):
                issues.append("tracker stage: " + row["stage"])
            elif stage not in {"queued", "ready", "in progress", "review", "hold", "to apply"}:
                issues.append("review tracker stage: " + row["stage"])
            duplicates = set()
            for ident in identifiers(row):
                duplicates.update(owners.get(ident, set()) - {jid})
            if duplicates:
                issues.append("possible duplicate: " + ", ".join(sorted(duplicates)))
            if not same_employer(q.get("employer"), row["employer"]) or role_name(q.get("role")) != role_name(row["role"]):
                issues.append("employer/role mismatch")
            fit = re.search(r"\bfit\s*(\d+)", row["priority"], re.I)
            if fit and str(int(fit[1])) != str(q.get("fit")):
                issues.append("fit mismatch")
            lane = re.search(r"\((home|india|gulf|overseas|recheck)\)", row["priority"], re.I)
            if lane and lane[1].lower() != q.get("lane"):
                issues.append("lane mismatch")
        results.append((jid, row["stage"] if row else "", issues))
    return results


def record(stamp, sheet, queue_path):
    data = {"time": time.time(), "session": session_id(), "sheet": str(Path(sheet).resolve()),
            "sheet_hash": digest(sheet), "queue_hash": digest(queue_path)}
    Path(stamp).write_text(json.dumps(data), encoding="utf-8")


def fresh(stamp, queue_path):
    try:
        data = json.loads(Path(stamp).read_text(encoding="utf-8"))
        age = time.time() - data["time"]
        return (0 <= age <= MAX_AGE and data["session"] == session_id()
                and 0 <= time.time() - Path(data["sheet"]).stat().st_mtime <= MAX_AGE
                and digest(data["sheet"]) == data["sheet_hash"]
                and digest(queue_path) == data["queue_hash"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
