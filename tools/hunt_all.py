"""Full Hunter run: every discovery source in one command, so no source is silently left out.

Stages (each is the existing tool, run as its own process with its own log; one failing stage
never stops the others):
  1. email    - job-alert mails (LinkedIn, Naukri, Indeed, Glassdoor, Shine, Foundit, NaukriGulf,
                iimjobs, Workday) -> discovery/extra_alerts_<date>.json via tools/alert_import.py.
                Mail source, first that is available:
                  --alerts-json FILE   mails exported by Claude's Gmail connector / email-monitor bot
                  JOB_GMAIL_READONLY_FILE env var (read-only OAuth file) -> --gmail-api
                  installed `gmail` CLI -> --from-gmail
                Without any of these the stage is reported as SKIPPED (not as "no leads").
  2. pages    - NaukriGulf, Foundit, GulfTalent, iimjobs, Shine, Rigzone and the agencies
                Michael Page, NES Fircroft and Orion: read beforehand with the Firecrawl connector and
                turned into rows by your own page reader. Reported as NOT SEARCHED when nobody did.
  3. boards   - Naukri, Indeed (India + Gulf), Glassdoor, LinkedIn via JobSpy (tools/discover.py),
                with the email leads fed in through --extra so they are scored and de-duplicated
                together with the board results.
  4. companies- employer career sites and ATS feeds (tools/employer_watch.py; keeps its own
                two-day interval and checkpoints).
  5. targets  - target-employer scan, defence / aerospace list (tools/target_scan.py).
  6. jd       - recover pending descriptions, keeping the raw snapshot unchanged.
  7. screen   - reading-order screen of the enriched descriptions file (tools/screen_jobs.py).

Order: email and pages, then companies and targets in parallel, then boards with the email, page,
company and target results merged in (--extra), so every source lands in ONE shortlist with the same title
filter, tracker check, de-duplication and scoring. Screen runs last. Company/target results up
to --reuse-days old are merged when the stage produced nothing new today (employer_watch keeps a
two-day interval). Alert rows already extracted by the email-monitor bot: --alerts-rows FILE.

    python -I tools/hunt_all.py
    python -I tools/hunt_all.py --alerts-json discovery/alert_mails_2026-12-16.json
    python -I tools/hunt_all.py --hours 48 --international --skip targets

Writes discovery/hunt_sources_<date>.md (one line per stage: status, time, result line, log)
and logs to codex_runs/hunt_all/<date>/<stage>.log. A second run on the same day gets its own
folder and report (<date>_2, ...), so the first run's evidence is never overwritten.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
DISC = ROOT / "discovery"
STAGES = ("email", "ats", "pages", "boards", "companies", "targets", "jd", "screen")


TARGETS = ROOT / "codex_runs" / "defence100_20261214"


def newest(paths, days):
    """Newest file among paths modified within `days` days, else None (stale results are not merged)."""
    cutoff = time.time() - days * 86400
    paths = [p for p in paths if p.stat().st_mtime >= cutoff]
    return max(paths, key=lambda p: p.stat().st_mtime) if paths else None


def unique_path(path):
    """Avoid overwriting earlier same-day reports (e.g. hunt_sources_2026-12-23_2.md)."""
    if not path.exists():
        return path
    n = 2
    while True:
        cand = path.with_name(f"{path.stem}_{n}{path.suffix}")
        if not cand.exists():
            return cand
        n += 1


def run_stamp(folder, today):
    """'2026-12-23', then '2026-12-23_2', '_3' for later runs on the same day."""
    stamp, n = today, 1
    while (folder / stamp).exists():
        n += 1
        stamp = f"{today}_{n}"
    return stamp


def board_status(log_text, code):
    """'ok' only when every planned board search ran and none failed (on 22 Dec 2026 a run with every
    board in cooldown was reported as ok with 0 failed searches)."""
    if code:
        return f"FAILED (exit {code})"
    ran = re.search(r"Searches: (\d+) run, (\d+) not run", log_text)
    failed = re.search(r"(\d+) failed searches", log_text)
    done, waiting = (int(ran[1]), int(ran[2])) if ran else (0, 0)
    errors = int(failed[1]) if failed else 0
    if ran and not done:
        return f"NOT SEARCHED ({waiting} searches in cooldown)" if waiting else "NOT SEARCHED (no searches set)"
    parts = [f"{waiting} searches in cooldown"] * bool(waiting) + [f"{errors} failed"] * bool(errors)
    return f"PARTIAL ({', '.join(parts)})" if parts else "ok"


def page_status(path):
    """Status of the saved list pages (your own page reader writes the numbers beside the rows)."""
    if not path:
        return "NOT SEARCHED", ("NaukriGulf, Foundit, GulfTalent, iimjobs, Shine, Rigzone and the agencies: "
                                "read the addresses from `your own page reader --pages` with Firecrawl first")
    try:
        health = json.loads(path.with_suffix(".health.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        health = {}
    count = f"{health.get('rows', '?')} jobs from {health.get('pages', '?')} pages"
    gaps = [f"{len(health.get(key) or [])} {label}" for key, label in
            (("empty", "gave no jobs"), ("missing", "not read")) if health.get(key)]
    return f"PARTIAL ({', '.join(gaps)})" if gaps else "ok", count


def summary_line(path, marker):
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if marker in line:
                return line.strip()[:220]
    except OSError:
        pass
    return last_line(path)


def last_line(path):
    try:
        lines = [l.strip() for l in path.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
    except OSError:
        return ""
    return lines[-1][:220] if lines else ""


def console_text(value):
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    return str(value).encode(encoding, errors="replace").decode(encoding)


class Stage:
    def __init__(self, name, cmd, logdir, note=""):
        self.name, self.cmd, self.note = name, cmd, note
        self.log = logdir / f"{name}.log"
        self.proc, self.t0, self.seconds, self.code = None, 0.0, 0, None

    def start(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        self.t0 = time.time()
        self.fh = open(self.log, "w", encoding="utf-8")
        self.fh.write("$ " + " ".join(map(str, self.cmd)) + "\n")
        self.fh.flush()
        cmd = list(self.cmd)
        if len(cmd) > 1 and cmd[1] == "-I":
            # Isolated mode ignores PYTHONIOENCODING. Force UTF-8 for redirected logs.
            cmd[2:2] = ["-X", "utf8"]
        self.proc = subprocess.Popen(cmd, cwd=ROOT, stdout=self.fh, stderr=subprocess.STDOUT, env=env)
        print(f"[{dt.datetime.now():%H:%M:%S}] start {self.name}", flush=True)
        return self

    def wait(self):
        self.code = self.proc.wait()
        self.seconds = round(time.time() - self.t0)
        self.fh.close()
        print(f"[{dt.datetime.now():%H:%M:%S}] {self.name} {'ok' if self.code == 0 else 'FAILED'} "
              f"in {self.seconds}s: {console_text(last_line(self.log))}", flush=True)
        return self.code


def recent_fallback(path, today, days):
    """Filter by retrieval date per URL. Rewriting the cache does not renew older rows."""
    cutoff = today - dt.timedelta(days=days)
    rows = []
    for row in json.loads(path.read_text(encoding="utf-8-sig")):
        try:
            day = dt.date.fromisoformat(row.get("collected_on") or "")
        except (ValueError, TypeError):
            continue
        if cutoff <= day <= today and row.get("url") and row.get("title"):
            rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--alerts-json", type=Path, help="saved job-alert mails (Gmail connector export)")
    ap.add_argument("--alerts-rows", type=Path, action="append", default=[],
                    help="job rows already extracted from alert mails (keys site, title, company, "
                         "location, posted, url, description), e.g. by the email-monitor bot")
    ap.add_argument("--reuse-days", type=int, default=2,
                    help="merge company/target results up to N days old when today's run produced none "
                         "(employer_watch runs every two days; default 2)")
    ap.add_argument("--days", type=int, default=3, help="mail/ATS look-back in days (default 3)")
    ap.add_argument("--max-mails", type=int, default=25, help="max Gmail alert messages to fetch via CLI (default 25)")
    ap.add_argument("--hours", type=int, default=72, help="board look-back in hours (default 72)")
    ap.add_argument("--international", action="store_true", help="add international board searches")
    ap.add_argument("--employers", action="store_true", help="discover.py: include documented ATS feeds")
    ap.add_argument("--skip", default="", help=f"comma list of stages to skip: {','.join(STAGES)}")
    a = ap.parse_args()

    skip = {s.strip() for s in a.skip.split(",") if s.strip()}
    if skip - set(STAGES):
        ap.error(f"unknown stage(s): {', '.join(sorted(skip - set(STAGES)))}")
    py = sys.executable
    today = dt.date.today().isoformat()
    stamp = run_stamp(ROOT / "codex_runs" / "hunt_all", today)
    logdir = ROOT / "codex_runs" / "hunt_all" / stamp
    logdir.mkdir(parents=True)
    results = {}  # name -> (status, seconds, line, log)

    # 1. email -------------------------------------------------------------------------------
    alerts_out = DISC / f"extra_alerts_{today}.json"
    if "email" in skip:
        results["email"] = ("skipped (--skip)", 0, "", "")
    else:
        src, note = None, ""
        oauth = os.environ.get("JOB_GMAIL_READONLY_FILE")
        if a.alerts_json:
            if not a.alerts_json.exists():
                ap.error(f"--alerts-json not found: {a.alerts_json}")
            src = [str(a.alerts_json)]
            note = "mail export file"
        elif oauth and Path(oauth).exists():
            src = ["--gmail-api", oauth, "--days", str(a.days)]
            note = "read-only Gmail API"
        elif shutil.which("gmail"):
            src = ["--from-gmail", "--days", str(a.days), "--max", str(a.max_mails)]
            note = "gmail CLI"
        if src:
            st = Stage("email", [py, "-I", str(TOOLS / "alert_import.py"), *src, "--out", str(alerts_out)],
                       logdir, note).start()
            st.wait()
            results["email"] = ("ok" if st.code == 0 else f"FAILED (exit {st.code})",
                                st.seconds, last_line(st.log), str(st.log))
        elif a.alerts_rows:
            missing = [str(p) for p in a.alerts_rows if not p.exists()]
            if missing:
                ap.error(f"--alerts-rows not found: {', '.join(missing)}")
            n = sum(len(json.loads(p.read_text(encoding="utf-8-sig"))) for p in a.alerts_rows)
            results["email"] = ("ok (rows files)", 0, f"{n} job rows from alert mails in "
                                f"{len(a.alerts_rows)} file(s) -> merged into boards",
                                ", ".join(p.name for p in a.alerts_rows))
        else:
            results["email"] = ("SKIPPED - no mail source",
                                0, "Same boards are searched directly. To add mails without an AI, set "
                                   "JOB_GMAIL_READONLY_FILE; or pass --alerts-json / --alerts-rows", "")

    # 2. pages (read beforehand by an AI with Firecrawl; only today's file counts) -------------
    pages = newest([p for p in DISC.glob(f"extra_pages_{today}*.json")
                    if not p.name.endswith(".health.json")], 1)  # the .health.json beside it is newer
    if "pages" in skip:
        pages, results["pages"] = None, ("skipped (--skip)", 0, "", "")
    else:
        status, line = page_status(pages)
        results["pages"] = (status, 0, line, pages.name if pages else "")

    # 3-4. ats, companies and targets in parallel ------------------------------------------------
    running = []
    if "ats" not in skip:
        running.append(Stage("ats", [py, "-I", str(TOOLS / "ats_watch.py"), "--days", str(a.days)], logdir).start())
    if "companies" not in skip:
        running.append(Stage("companies", [py, "-I", str(TOOLS / "employer_watch.py")], logdir).start())
    if "targets" not in skip:
        running.append(Stage("targets", [py, "-I", str(TOOLS / "target_scan.py")], logdir).start())
    for st in running:
        st.wait()
        results[st.name] = ("ok" if st.code == 0 else f"FAILED (exit {st.code})",
                            st.seconds, last_line(st.log), str(st.log))
    for name in ("ats", "companies", "targets"):
        results.setdefault(name, ("skipped (--skip)", 0, "", ""))

    # 5. boards, with every other source merged in --------------------------------------------
    # One shortlist: email leads, company-site vacancies and target-employer vacancies go through
    # the same title filter, tracker check, de-duplication and scoring as the board results.
    extra, fed = [], []
    def feed(path, label):
        if path and path.exists() and path.stat().st_size > 2:
            extra.extend(["--extra", str(path)])
            fed.append(f"{label}: {path.name}")
    feed(alerts_out, "email")
    for rows in a.alerts_rows:
        feed(rows, "email rows")
    feed(newest(DISC.glob("extra_watch_*.json"), a.reuse_days), "ats")
    feed(pages, "pages")
    feed(newest(DISC.glob("extra_employer_watch_*.json"), a.reuse_days), "companies")
    feed(newest(TARGETS.glob("run*/vacancies_*.json"), a.reuse_days), "targets")
    # On refresh cooldown the fallback queue can still produce fresh results.
    fallback = ROOT / "codex_runs" / "employer_watch" / "fallback_vacancies.json"
    if fallback.exists() and "boards" not in skip:
        recent = recent_fallback(fallback, dt.date.today(), a.reuse_days)
        if recent:
            snapshot = logdir / f"fallback_{time.time_ns()}.json"
            snapshot.write_text(json.dumps(recent), encoding="utf-8")
            feed(snapshot, "employer fallback")
    before = {f: f.stat().st_mtime_ns for f in DISC.glob("descriptions_*.json")}
    boards_ran = False  # a run with boards in cooldown still merges and scores the other sources
    if "boards" not in skip:
        cmd = [py, "-I", str(TOOLS / "discover.py"), "--hours", str(a.hours), "--max-age-days", "30", *extra]
        if a.international:
            cmd.append("--international")
        if a.employers:
            cmd.append("--employers")
        st = Stage("boards", cmd, logdir).start()
        st.wait()
        boards_ran = st.code == 0
        results["boards"] = (board_status(st.log.read_text(encoding="utf-8", errors="replace"), st.code),
                             st.seconds, summary_line(st.log, " found, ") + " | merged: " + (", ".join(fed) or "none"),
                             str(st.log))
    else:
        results["boards"] = ("skipped (--skip)", 0, "", "")

    # Only enrich a snapshot created by this invocation. Keep raw discovery evidence intact.
    screen_args = []
    if "jd" in skip or not boards_ran:
        results["jd"] = ("skipped (disabled or no successful search)", 0, "", "")
    else:
        fresh = [f for f in DISC.glob("descriptions_*.json")
                 if f.stat().st_mtime_ns != before.get(f)]
        if len(fresh) != 1:
            results["jd"] = ("FAILED (no unique fresh snapshot)", 0, "", "")
        else:
            folder = logdir / ("jd_" + str(time.time_ns()))
            # Shortlisted earlier and still undecided: read again with today's jobs, so none is lost.
            carry = logdir / "carryover.json"
            st = Stage("carryover", [py, "-I", str(TOOLS / "backlog_carryover.py"), "--json", str(carry),
                                     "--naukri", "10"], logdir).start()
            carried = [str(carry)] if st.wait() == 0 and carry.is_file() else []
            carry_note = f" | carried over: {last_line(st.log)}" if carried else " | carry-over list FAILED, see carryover.log"
            st = Stage("jd", [py, "-I", str(TOOLS / "board_jd.py"), str(folder),
                              str(fresh[0]), *carried, "--live"], logdir).start()
            st.wait()
            enriched = folder / fresh[0].name
            scoring = folder / "scoring_input.json"
            ok = st.code == 0 and enriched.is_file()
            results["jd"] = ("ok" if ok else "FAILED (raw input retained)", st.seconds,
                             last_line(st.log) + carry_note, str(st.log))
            if ok and scoring.is_file():
                screen_args = [str(scoring), "--exclude-intern", "--region-first"]
            else:
                screen_args = [str(enriched if ok else fresh[0])]

    # 6. screen ------------------------------------------------------------------------------
    if "boards" not in skip and (not boards_ran or
                                  (results["jd"][0].startswith("FAILED") and not screen_args)):
        results["screen"] = ("skipped (no unambiguous fresh search)", 0, "", "")
    elif "screen" in skip:
        results["screen"] = ("skipped (--skip)", 0, "", "")
    else:
        st = Stage("screen", [py, "-I", str(TOOLS / "screen_jobs.py"), *screen_args], logdir).start()
        st.wait()
        # screen prints a summary line first, then one line per posting; keep the summary line
        try:
            lines = st.log.read_text(encoding="utf-8", errors="replace").splitlines()
            summary = next((l for l in lines if "postings screened" in l), last_line(st.log))
        except OSError:
            summary = ""
        results["screen"] = ("ok" if st.code == 0 else f"FAILED (exit {st.code})",
                             st.seconds, summary[:220], str(st.log))

    # report ---------------------------------------------------------------------------------
    labels = {
        "jd": "Job descriptions (board_jd, separate scoring input and review list)",
        "email": "Email alerts (LinkedIn, Naukri, Indeed, Glassdoor, Shine, Foundit, NaukriGulf)",
        "ats": "ATS public feeds (SmartRecruiters, Greenhouse, Lever, Ashby via ats_watch)",
        "pages": "List pages read with Firecrawl (NaukriGulf, Foundit, GulfTalent, iimjobs, Shine, Rigzone, "
                 "Michael Page, NES Fircroft, Orion)",
        "boards": "Job boards (Naukri, Indeed India+Gulf, Glassdoor, LinkedIn) merged with email, "
                  "company and target results into one shortlist",
        "companies": "Employer career sites / ATS feeds (employer_watch)",
        "targets": "Target employers - defence / aerospace list (target_scan)",
        "screen": "Reading-order screen (screen_jobs)",
    }
    out = unique_path(DISC / f"hunt_sources_{stamp}.md")
    lines = [f"# Hunter full run {stamp} ({dt.datetime.now():%H:%M})", "",
             "| Stage | Source | Status | Time | Result | Log |", "|---|---|---|---|---|---|"]
    for name in STAGES:
        status, secs, line, log = results[name]
        lines.append(f"| {name} | {labels[name]} | {status} | {secs}s | {line.replace('|', '/')} | {log} |")
    if screen_args:
        lines += ["", "Screen input: " + str(Path(screen_args[0]).relative_to(ROOT))]
        if results["jd"][0] == "ok":
            lines += ["Use scoring_input.json beside that input for eligible descriptions. See excluded.json for expired and low-pay jobs. "
                      "Check review.json for possible repeats and pending.json for missing descriptions.", "",
                      "The hunt is finished when `python -I tools/score_card.py pending <scoring_input.json>` lists nothing."]
    lines += ["", "Outputs: discovery/shortlist_<date>.md (boards + email), codex_runs/employer_watch/"
              f"coverage_{today}.csv (companies), codex_runs/defence100_20261214/run_{today}/ (targets), "
              f"discovery/screen_<date>.json (screen)."]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    json.dump(results, open(logdir / "results.json", "w", encoding="utf-8"), indent=1)
    print(f"report -> {out}")
    failed = [n for n, r in results.items() if r[0].startswith(("FAILED", "SKIPPED", "NOT SEARCHED", "PARTIAL"))]
    if failed:
        print("needs attention:", ", ".join(failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
