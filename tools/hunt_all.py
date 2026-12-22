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
  2. boards   - Naukri, Indeed (India + Gulf), Glassdoor, LinkedIn via JobSpy (tools/discover.py),
                with the email leads fed in through --extra so they are scored and de-duplicated
                together with the board results.
  3. companies- employer career sites and ATS feeds (tools/employer_watch.py; keeps its own
                two-day interval and checkpoints).
  4. targets  - target-employer scan, defence / aerospace list (tools/target_scan.py).
  5. jd       - recover pending descriptions, keeping the raw snapshot unchanged.
  6. screen   - reading-order screen of the enriched descriptions file (tools/screen_jobs.py).

Order: email, then companies and targets in parallel, then boards with the email, company and
target results merged in (--extra), so every source lands in ONE shortlist with the same title
filter, tracker check, de-duplication and scoring. Screen runs last. Company/target results up
to --reuse-days old are merged when the stage produced nothing new today (employer_watch keeps a
two-day interval). Alert rows already extracted by the email-monitor bot: --alerts-rows FILE.

    python -I tools/hunt_all.py
    python -I tools/hunt_all.py --alerts-json discovery/alert_mails_2026-12-16.json
    python -I tools/hunt_all.py --hours 48 --international --skip targets

Writes discovery/hunt_sources_<date>.md (one line per stage: status, time, result line, log)
and logs to codex_runs/hunt_all/<date>/<stage>.log.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
DISC = ROOT / "discovery"
STAGES = ("email", "boards", "companies", "targets", "jd", "screen")


TARGETS = ROOT / "codex_runs" / "defence100_20261214"


def newest(paths, days):
    """Newest file among paths modified within `days` days, else None (stale results are not merged)."""
    cutoff = time.time() - days * 86400
    paths = [p for p in paths if p.stat().st_mtime >= cutoff]
    return max(paths, key=lambda p: p.stat().st_mtime) if paths else None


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--alerts-json", type=Path, help="saved job-alert mails (Gmail connector export)")
    ap.add_argument("--alerts-rows", type=Path, action="append", default=[],
                    help="job rows already extracted from alert mails (keys site, title, company, "
                         "location, posted, url, description), e.g. by the email-monitor bot")
    ap.add_argument("--reuse-days", type=int, default=2,
                    help="merge company/target results up to N days old when today's run produced none "
                         "(employer_watch runs every two days; default 2)")
    ap.add_argument("--days", type=int, default=3, help="mail look-back in days (default 3)")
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
    logdir = ROOT / "codex_runs" / "hunt_all" / today
    logdir.mkdir(parents=True, exist_ok=True)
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
            src = ["--from-gmail", "--days", str(a.days)]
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
                                0, "Export alert mails with the Gmail connector (email-monitor bot) to "
                                   "discovery/alert_mails_<date>.json and pass --alerts-json", "")

    # 2-3. companies and targets in parallel ------------------------------------------------
    running = []
    if "companies" not in skip:
        running.append(Stage("companies", [py, "-I", str(TOOLS / "employer_watch.py")], logdir).start())
    if "targets" not in skip:
        running.append(Stage("targets", [py, "-I", str(TOOLS / "target_scan.py")], logdir).start())
    for st in running:
        st.wait()
        results[st.name] = ("ok" if st.code == 0 else f"FAILED (exit {st.code})",
                            st.seconds, last_line(st.log), str(st.log))
    for name in ("companies", "targets"):
        results.setdefault(name, ("skipped (--skip)", 0, "", ""))

    # 4. boards, with every other source merged in --------------------------------------------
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
    feed(newest(DISC.glob("extra_employer_watch_*.json"), a.reuse_days), "companies")
    feed(newest(TARGETS.glob("run*/vacancies_*.json"), a.reuse_days), "targets")
    before = {f: f.stat().st_mtime_ns for f in DISC.glob("descriptions_*.json")}
    if "boards" not in skip:
        cmd = [py, "-I", str(TOOLS / "discover.py"), "--hours", str(a.hours), *extra]
        if a.international:
            cmd.append("--international")
        if a.employers:
            cmd.append("--employers")
        st = Stage("boards", cmd, logdir).start()
        st.wait()
        results["boards"] = ("ok" if st.code == 0 else f"FAILED (exit {st.code})",
                             st.seconds, summary_line(st.log, " found, ") + " | merged: " + (", ".join(fed) or "none"),
                             str(st.log))
    else:
        results["boards"] = ("skipped (--skip)", 0, "", "")

    # Only enrich a snapshot created by this invocation. Keep raw discovery evidence intact.
    screen_args = []
    if "jd" in skip or "boards" in skip or results["boards"][0] != "ok":
        results["jd"] = ("skipped (disabled or no successful search)", 0, "", "")
    else:
        fresh = [f for f in DISC.glob("descriptions_*.json")
                 if f.stat().st_mtime_ns != before.get(f)]
        if len(fresh) != 1:
            results["jd"] = ("FAILED (no unique fresh snapshot)", 0, "", "")
        else:
            folder = logdir / ("jd_" + str(time.time_ns()))
            st = Stage("jd", [py, "-I", str(TOOLS / "board_jd.py"), str(folder),
                              str(fresh[0]), "--live"], logdir).start()
            st.wait()
            enriched = folder / fresh[0].name
            ok = st.code == 0 and enriched.is_file()
            results["jd"] = ("ok" if ok else "FAILED (raw input retained)", st.seconds,
                             last_line(st.log), str(st.log))
            screen_args = [str(enriched if ok else fresh[0])]

    # 6. screen ------------------------------------------------------------------------------
    if "boards" not in skip and (results["boards"][0] != "ok" or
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
        "boards": "Job boards (Naukri, Indeed India+Gulf, Glassdoor, LinkedIn) merged with email, "
                  "company and target results into one shortlist",
        "companies": "Employer career sites / ATS feeds (employer_watch)",
        "targets": "Target employers - defence / aerospace list (target_scan)",
        "screen": "Reading-order screen (screen_jobs)",
    }
    out = DISC / f"hunt_sources_{today}.md"
    lines = [f"# Hunter full run {today} ({dt.datetime.now():%H:%M})", "",
             "| Stage | Source | Status | Time | Result | Log |", "|---|---|---|---|---|---|"]
    for name in STAGES:
        status, secs, line, log = results[name]
        lines.append(f"| {name} | {labels[name]} | {status} | {secs}s | {line.replace('|', '/')} | {log} |")
    if screen_args:
        lines += ["", "Screen input: " + str(Path(screen_args[0]).relative_to(ROOT))]
        if results["jd"][0] == "ok":
            lines += ["Use scoring_input.json beside that input for eligible descriptions. See excluded.json for expired and low-pay jobs. "
                      "Check review.json for possible repeats and pending.json for missing descriptions."]
    lines += ["", "Outputs: discovery/shortlist_<date>.md (boards + email), codex_runs/employer_watch/"
              f"coverage_{today}.csv (companies), codex_runs/defence100_20261214/run_{today}/ (targets), "
              f"discovery/screen_<date>.json (screen)."]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    json.dump(results, open(logdir / "results.json", "w", encoding="utf-8"), indent=1)
    print(f"report -> {out}")
    failed = [n for n, r in results.items() if r[0].startswith(("FAILED", "SKIPPED"))]
    if failed:
        print("needs attention:", ", ".join(failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
