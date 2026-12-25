"""Shared apply queue for every AI (Claude, Codex, Antigravity).

Master file: APPLY_QUEUE.csv in the AI JOB root. Human view: APPLY_QUEUE.md (rebuilt on
every change). The tracker Sheet stays the master for the stage of each application; this
queue is the to-do list of jobs scored above 50 that are not yet applied, so none is missed.

Commands (run from the AI JOB root with the jobtools venv python, -I):
  list [--all] [--n N]          ordered work list (default: open rows only)
  next [--n N]                  top N open rows to work on now (default 5)
  add J123 --fit 72 --employer X --role Y --location Z [--lane home|india|gulf|overseas|recheck]
          [--deadline YYYY-MM-DD] [--note TEXT] --by Claude
  hold J123 --note "needs employer login" --by Claude     waiting on candidate (stays visible)
  open J123 --by Claude                                 back to queued
  done J123 --stage "Submitted" --by Claude             finished (Submitted, Skipped - ..., Closed ...)
  rescore J123 --fit 58 [--note TEXT] --by Claude       update fit (and optional note), keep status
  render                                                rewrite APPLY_QUEUE.md only

Order: deadline within 5 days first, then lane (home, india, gulf, overseas, recheck),
then jobs added in the last 7 days before older ones, then fit (high first), then Job ID (newest
first). Rows are never deleted: done rows stay in the CSV with their stage and date.
"""
import time
import argparse
import csv
import datetime as dt
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import queue_verify as qv

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "APPLY_QUEUE.csv"
MD_PATH = ROOT / "APPLY_QUEUE.md"
VERIFY_STAMP = ROOT / "discovery" / ".queue_verify.json"
FIELDS = ["job", "fit", "lane", "employer", "role", "location", "status", "deadline",
          "note", "added", "updated", "by", "stage"]
LANES = ["home", "india", "gulf", "overseas", "recheck"]
STATUSES = ["queued", "hold", "done"]


def today():
    return dt.date.today().isoformat()


def load(path=CSV_PATH):
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def save(rows, path=CSV_PATH, md_path=MD_PATH):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    for attempt in range(5):  # OneDrive or the virus scanner can hold the file for a moment
        try:
            tmp.replace(path)
            break
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.3 * (attempt + 1))
    render(rows, md_path)


def job_num(job):
    try:
        return int(job.lstrip("Jj"))
    except ValueError:
        return 0


def sort_key(r, ref=None):
    ref = ref or dt.date.today()
    urgent = 1
    if r.get("deadline"):
        try:
            urgent = 0 if (dt.date.fromisoformat(r["deadline"]) - ref).days <= 5 else 1
        except ValueError:
            pass
    lane = LANES.index(r["lane"]) if r.get("lane") in LANES else len(LANES)
    try:  # a posting found this week still has a hiring team reading applications
        older = 0 if (ref - dt.date.fromisoformat(r.get("added") or "")).days <= 7 else 1
    except ValueError:
        older = 1
    try:
        fit = -int(r.get("fit") or 0)
    except ValueError:
        fit = 0
    return (urgent, lane, older, fit, -job_num(r["job"]))


def ordered(rows, include_done=False):
    keep = [r for r in rows if include_done or r.get("status") != "done"]
    return sorted(keep, key=sort_key)


def find(rows, job):
    job = job.upper()
    for r in rows:
        if r["job"].upper() == job:
            return r
    return None


def render(rows, md_path=MD_PATH):
    open_rows = [r for r in ordered(rows) if r["status"] == "queued"]
    held = [r for r in ordered(rows) if r["status"] == "hold"]
    done = sorted((r for r in rows if r["status"] == "done"),
                  key=lambda r: (r.get("updated", ""), job_num(r["job"])), reverse=True)[:30]
    out = [
        "# APPLY QUEUE - shared by every AI (generated; do not edit by hand)",
        "",
        "Master: `APPLY_QUEUE.csv`. Change it only with `tools\\apply_queue.py`.",
        "Claim each job with `tools/job_claims.py` before applying. Check live status, duplicates,",
        "shown pay and receipts before retrying. After each job: `done` or `hold`.",
        "",
        f"Open {len(open_rows)} | waiting on candidate {len(held)} | rebuilt {today()}",
        "",
        "## Open - work top down",
        "| # | Job | Fit | Lane | Employer | Role | Location | Deadline | Note |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(open_rows, 1):
        out.append(f"| {i} | {r['job']} | {r['fit']} | {r['lane']} | {r['employer']} | {r['role']} | "
                   f"{r['location']} | {r.get('deadline', '')} | {r.get('note', '')} |")
    out += ["", "## Waiting on candidate (login, code, account, decision)",
            "| Job | Fit | Employer | Role | Why | Since |", "|---|---|---|---|---|---|"]
    for r in held:
        out.append(f"| {r['job']} | {r['fit']} | {r['employer']} | {r['role']} | {r.get('note', '')} | "
                   f"{r.get('updated', '')} |")
    out += ["", "## Done recently (last 30)", "| Job | Employer | Stage | Date | By |",
            "|---|---|---|---|---|"]
    for r in done:
        out.append(f"| {r['job']} | {r['employer']} | {r.get('stage', '')} | {r.get('updated', '')} | "
                   f"{r.get('by', '')} |")
    md_path.write_text("\n".join(out) + "\n", encoding="utf-8")


def show(rows):
    for i, r in enumerate(rows, 1):
        extra = f" [{r['status']}: {r.get('note', '')}]" if r["status"] != "queued" else (
            f" ({r['note']})" if r.get("note") else "")
        print(f"{i:>3}. {r['job']} fit {r['fit']:>3} {r['lane']:<8} {r['employer']} - {r['role']}, "
              f"{r['location']}{extra}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Shared apply queue")
    p.add_argument("cmd", choices=["list", "next", "add", "hold", "open", "done", "rescore", "render", "verify"])
    p.add_argument("job", nargs="?")
    p.add_argument("--sheet-export", type=Path, help="Fresh tracker CSV (columns A:O)")
    p.add_argument("--n", type=int)
    p.add_argument("--all", action="store_true")
    p.add_argument("--fit", type=int)
    p.add_argument("--employer")
    p.add_argument("--role")
    p.add_argument("--location")
    p.add_argument("--lane", choices=LANES)
    p.add_argument("--deadline")
    p.add_argument("--note")
    p.add_argument("--stage")
    p.add_argument("--by")
    a = p.parse_args(argv)
    rows = load()

    if a.cmd == "verify":
        if not a.sheet_export:
            p.error("verify requires --sheet-export from the current tracker")
        try:
            import time
            if not 0 <= time.time() - a.sheet_export.stat().st_mtime <= qv.MAX_AGE:
                print("WARNING: tracker export is older than two hours; refresh it")
                return 2
            tracker = qv.read_tracker(a.sheet_export)
            checks = qv.check_queue(rows, tracker, a.job)
            if a.job and not checks:
                print("No queued row for " + a.job)
                return 1
            for jid, stage, issues in checks:
                print(f"{jid} | {stage or 'missing'} | " + ("; ".join(issues) or "OK"))
            if not a.job:
                qv.record(VERIFY_STAMP, a.sheet_export, CSV_PATH)
            return int(any(issues for _, _, issues in checks))
        except (OSError, ValueError) as exc:
            print("Verification failed: " + str(exc))
            return 2

    if a.cmd == "next":
        if not qv.fresh(VERIFY_STAMP, CSV_PATH):
            print("Verification required: export the current tracker, then run verify --sheet-export <csv>.")
            return 2
        import json
        stamp = json.loads(VERIFY_STAMP.read_text(encoding="utf-8"))
        checks = qv.check_queue(rows, qv.read_tracker(stamp["sheet"]))
        blocked = {jid for jid, _, issues in checks if issues}
        if blocked:
            print(f"WARNING: {len(blocked)} queued rows need tracker review; excluded below.")
        rows = [r for r in rows if r["job"].upper() not in blocked]

    if a.cmd in ("list", "next"):
        rows_o = ordered(rows, include_done=a.all)
        if a.cmd == "next":
            rows_o = [r for r in rows_o if r["status"] == "queued"][: a.n or 5]
        elif a.n:
            rows_o = rows_o[: a.n]
        show(rows_o)
        return 0
    if a.cmd == "render":
        render(rows)
        return 0

    if not a.job or not a.by:
        p.error(f"{a.cmd} needs a Job ID and --by <operator>")
    job = a.job.upper()
    r = find(rows, job)

    if a.cmd == "add":
        if r:
            print(f"{job} already in queue ({r['status']}); nothing added")
            return 1
        missing = [n for n in ("fit", "employer", "role", "lane") if getattr(a, n) in (None, "")]
        if missing:
            p.error("add needs --" + ", --".join(missing))
        rows.append({"job": job, "fit": str(a.fit), "lane": a.lane, "employer": a.employer,
                     "role": a.role, "location": a.location or "", "status": "queued",
                     "deadline": a.deadline or "", "note": a.note or "", "added": today(),
                     "updated": today(), "by": a.by, "stage": ""})
    else:
        if not r:
            print(f"{job} is not in the queue")
            return 1
        if a.cmd == "hold":
            if not a.note:
                p.error("hold needs --note (what candidate must do)")
            r.update(status="hold", note=a.note)
        elif a.cmd == "open":
            r.update(status="queued")
            if a.note is not None:
                r["note"] = a.note
        elif a.cmd == "done":
            if not a.stage:
                p.error("done needs --stage (the tracker stage written, e.g. Submitted)")
            r.update(status="done", stage=a.stage)
            if a.note is not None:
                r["note"] = a.note
        elif a.cmd == "rescore":
            if a.fit is not None:
                r["fit"] = str(a.fit)
            for key in ("employer", "role", "location", "lane", "deadline"):
                value = getattr(a, key)
                if value is not None:
                    r[key] = value
            if all(getattr(a, key) is None for key in ("fit", "employer", "role", "location", "lane", "deadline", "note")):
                p.error("rescore needs at least one field to update")
            if a.note is not None:
                r["note"] = a.note
        r.update(updated=today(), by=a.by)
    save(rows)
    print(f"{job}: {a.cmd} ok")
    return 0


def _locked_main():
    """Serialize the whole read-modify-write (incl. render) across operators with an OS file lock."""
    import os, time
    lockp = Path(__file__).resolve().parent.parent / "codex_runs" / "apply_queue.lock"
    lockp.parent.mkdir(exist_ok=True)
    fh = open(lockp, "a+")
    start = time.time()
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.time() - start > 60:
                print("apply_queue: lock busy for 60 s, try again", file=sys.stderr)
                return 2
            time.sleep(0.25)
    try:
        return main()
    finally:
        fh.close()


if __name__ == "__main__":
    sys.exit(_locked_main())
