"""Classify application emails and match them to tracker rows (stage 9), without a model.

    python -I tools/mail_match.py discovery/mail_raw_<date>.json
    python -I tools/mail_match.py --test

Input: a JSON list the email-monitor saves from the mailbox search (summary view is enough),
each item {"thread_id", "from", "from_name", "subject", "date", "snippet"}.

Output: discovery/mail_<date>.md, a table of proposed tracker updates (Job ID, type, proposed
stage text, thread id), people's replies and deadlines first, and a list of mails the rules
could not place. The model then reads only those, instead of every mail.

Rules, not guesses: the type comes from fixed phrases; the row comes from the employer (sender
name, sender domain, subject) and the role words in the subject, matched against
tools/tracker_index.csv (job|employer|role). Nothing is written to the tracker by this script.
"""
import argparse
import csv
import datetime as dt
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from discover import norm, norm_company  # noqa: E402  (same normalising as the hunt)

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "discovery"

# Order matters: the first type whose phrase appears wins.
TYPES = [
    ("verification", ["verify your email", "verification code", "confirm your identity", "one-time",
                      "activate your account", "confirm your email", "otp"]),
    ("interview", ["interview", "schedule a call", "your availability", "shortlisted",
                   "next round", "meet with", "teams meeting", "zoom meeting"]),
    ("assessment", ["assessment", "online test", "hackerrank", "questionnaire to complete",
                    "complete the following", "psychometric"]),
    ("rejection", ["regret", "not been selected", "other candidates", "unsuccessful",
                   "does not fully meet", "not moving forward", "will not be progressing",
                   "position has been filled", "decided not to proceed", "not to move forward"]),
    ("survey", ["tell us about your application experience", "survey", "feedback on your experience"]),
    ("acknowledgement", ["received your application", "application received", "thank you for applying",
                         "thank you for your application", "application has been received",
                         "has been received", "successfully submitted", "under review"]),
    ("job alert", ["new jobs", "jobs for you", "job alert", "is hiring", "apply now", "recommended jobs"]),
]
STAGE = {
    "rejection": "Rejected ({employer} email, {date})",
    "interview": "Response - interview ({employer} email, {date})",
    "assessment": "Response - assessment ({employer} email, {date}; deadline: check mail)",
    "acknowledgement": "Acknowledged ({employer} receipt email, {date})",
}
# Sender domains that carry no employer name: take the employer from the display name or subject.
ATS_DOMAINS = ("myworkday.com", "successfactors", "oracle.com", "eightfold", "icims", "taleo",
               "smartrecruiters", "greenhouse", "lever.co", "ashbyhq", "jobs2web", "workablemail",
               "naukri", "linkedin", "indeed")
GENERIC = {"talent", "acquisition", "recruitment", "recruiting", "team", "careers", "jobs", "hr",
           "noreply", "no", "reply", "system", "ourworkday", "workday", "hiring", "people"}


def classify(text):
    t = f" {text.lower()} "
    for kind, phrases in TYPES:
        for p in phrases:
            if re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", t):
                return kind
    return "unknown"


def load_tracker(path=TOOLS / "tracker_index.csv"):
    rows = []
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="|"):
                rows.append((r["job"], r["employer"], r["role"]))
    return rows


def employer_hints(mail):
    """Words that may name the employer: display name, sender domain, subject."""
    sender = (mail.get("from") or "").lower()
    local, _, domain = sender.partition("@")
    hints = []
    name = norm_company(mail.get("from_name") or "")
    name = " ".join(w for w in name.split() if w not in GENERIC)
    if name:
        hints.append(name)
    if domain and not any(a in domain for a in ATS_DOMAINS):
        parts = [p for p in domain.split(".") if p not in ("com", "co", "in", "net", "org", "mail",
                                                           "email", "em", "careers", "talenthub", "jobs")]
        hints += parts[-1:]
    elif "myworkday.com" in domain and local not in GENERIC:
        hints.append(local)  # Workday sends as <tenant>@myworkday.com
    hints.append(norm_company(mail.get("subject") or ""))
    return [h for h in hints if h]


def match(mail, tracker):
    """Return the unique best row, or None when matching is ambiguous."""
    hints = employer_hints(mail)
    subject = norm(mail.get("subject") or "") + " " + norm(mail.get("snippet") or "")
    ranked = []
    for job, employer, role in tracker:
        emp = norm_company(employer)
        if not emp:
            continue
        first = emp.split()[0]
        if not any(f" {first} " in f" {h} " or f" {h} " in f" {emp} " for h in hints):
            continue
        r = norm(role)
        if r and f" {r} " in f" {subject} ":
            score = 1.0
        else:
            words = [w for w in r.split() if len(w) > 2]
            score = sum(w in subject.split() for w in words) / max(1, len(words))
            score = max(score, difflib.SequenceMatcher(None, r, subject[:len(r) + 20]).ratio() * 0.9)
        ranked.append((job, employer, role, round(score, 2)))
    if not ranked:
        return None
    ranked.sort(key=lambda row: row[3], reverse=True)
    if len(ranked) > 1 and ranked[0][3] == ranked[1][3]:
        return None
    return ranked[0]


def mail_date(value):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    d = dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None
    return f"{d.day} {d:%b %Y}" if d else str(value or "")


def run(mails, tracker):
    proposals, unplaced = [], []
    for m in mails:
        kind = classify(f"{m.get('subject', '')} {m.get('snippet', '')}")
        if kind in ("job alert", "survey", "verification"):
            unplaced.append((kind, m, "no tracker change"))
            continue
        hit = match(m, tracker)
        if not hit or hit[3] < 0.5:
            unplaced.append((kind, m, "no confident row" if hit is None else f"weak match {hit[0]} ({hit[3]})"))
            continue
        job, employer, role, conf = hit
        stage = STAGE.get(kind, "")
        proposals.append({"job": job, "employer": employer, "role": role, "type": kind,
                          "confidence": conf, "date": mail_date(m.get("date")),
                          "stage": stage.format(employer=employer, date=mail_date(m.get("date"))),
                          "subject": m.get("subject", ""), "thread": m.get("thread_id", "")})
    rank = {"interview": 0, "assessment": 1, "unknown": 2, "rejection": 3, "acknowledgement": 4}
    proposals.sort(key=lambda p: (rank.get(p["type"], 5), p["job"]))
    return proposals, unplaced


def write(proposals, unplaced, path):
    lines = [f"# Mail matched to tracker rows ({dt.date.today():%d %b %Y})", "",
             "Proposals only. Re-read each row before editing; new note first, then '||' and the old text.", "",
             "| Job | Employer | Type | Conf. | Proposed column L | Mail date | Subject | Thread |",
             "|---|---|---|---|---|---|---|---|"]
    for p in proposals:
        lines.append(f"| {p['job']} | {p['employer']} | {p['type']} | {p['confidence']} | {p['stage']} | "
                     f"{p['date']} | {p['subject']} | {p['thread']} |")
    lines += ["", "## Not placed (model reads these)", ""]
    for kind, m, why in unplaced:
        lines.append(f"- {kind}: {m.get('from_name') or m.get('from')} | {m.get('subject')} | {why} | {m.get('thread_id')}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def self_test():
    tracker = [("DEMO-1", "Example Manufacturing", "Program manager - Data Centre"),
               ("DEMO-2", "Example Energy", "Manager - Planning - Energy"),
               ("DEMO-3", "Example Materials", "Project Manager CAPEX investment"),
               ("DEMO-4", "Example Group", "Lead - Technical Projects"),
               ("DEMO-5", "Example Group", "Lead - Project Planning Control")]
    mails = [
        {"from": "noreply@careers.example.com", "from_name": "Example Manufacturing Talent", "thread_id": "a",
         "subject": "Update regarding your Example Manufacturing application", "date": "2026-12-04",
         "snippet": "Thank you for applying for the position of Program manager - Data Centre. We decided to move forward with other candidates"},
        {"from": "system@successfactors.example", "from_name": "Example Energy Jobs",
         "subject": "Example Energy - Your application for Manager - Planning - Energy",
         "date": "2026-12-04", "snippet": "We regret to inform you that your profile does not fully meet"},
        {"from": "materials@myworkday.com", "from_name": "OurWorkday",
         "subject": "Example Materials: Application Received", "date": "2026-12-04",
         "snippet": "We have received your application for the position of NB6027197 Project Manager"},
        {"from": "x@workflow.mail.em2.cloud.oracle.com", "from_name": "Example Group Talent Acquisition", "thread_id": "d",
         "subject": "Your recent job application for Lead - Technical (Projects)", "date": "2026-12-04",
         "snippet": "Your application for the position of Lead - Technical (Projects) has been received"},
        {"from": "noreply@glassdoor.com", "from_name": "Glassdoor", "thread_id": "e",
         "subject": "Maa Sales Corporate is hiring for Project Manager. Apply Now.", "snippet": ""},
    ]
    props, unplaced = run(mails, tracker)
    got = {p["job"]: p["type"] for p in props}
    assert got == {"DEMO-1": "rejection", "DEMO-2": "rejection", "DEMO-3": "acknowledgement",
                   "DEMO-4": "acknowledgement"}, got
    assert unplaced[0][0] == "job alert"
    ambiguous_tracker = [("DUP-1", "Acme", "Project Manager"),
                         ("DUP-2", "Acme", "Project Manager")]
    ambiguous_mail = {"from": "jobs@acme.com", "from_name": "Acme Careers",
                      "subject": "Update on your Project Manager application"}
    assert match(ambiguous_mail, ambiguous_tracker) is None
    ambiguous_props, ambiguous_unplaced = run([ambiguous_mail], ambiguous_tracker)
    assert not ambiguous_props and ambiguous_unplaced[0][2] == "no confident row"
    print("self-test passed (4 matched, 1 alert, ambiguous duplicate left unplaced)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mails", nargs="?")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        self_test()
        return
    if not args.mails:
        sys.exit("Give the saved mail list (JSON).")
    mails = json.loads(Path(args.mails).read_text(encoding="utf-8"))
    proposals, unplaced = run(mails, load_tracker())
    OUT.mkdir(exist_ok=True)
    path = OUT / f"mail_{dt.date.today().isoformat()}.md"
    write(proposals, unplaced, path)
    print(f"{len(proposals)} matched, {len(unplaced)} for the model. Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
