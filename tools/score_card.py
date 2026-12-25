"""One way to score a job, whichever AI reads it.

The reader fills in judgement only. This tool checks the evidence, does the arithmetic and decides, so two
readers who understand a job the same way get the same score.

  python -I tools/score_card.py start --ids nk_123,in_456 --out card.csv   blank cards with the known facts
  python -I tools/score_card.py check card.csv [--log --who NAME]          score, decide, optionally log
  python -I tools/score_card.py pending scoring_input.json                 jobs nobody has decided (exit 1 if any)
  python -I tools/score_card.py compare a.csv b.csv [c.csv]                how far readers agree

Columns the reader fills:
  core          project (project, programme, planning, controls, PMO, NPI, production planning) | construction |
                software | oil_gas | procurement | finance | sales | quality | design | service |
                marketing | hr | other
  core_quote    exact words that show it
  main          main | half | small | none: is project or planning work the main job, one duty among many, minor?
  proven_by     the five biggest duties the candidate has really done:  duty words :: programme | duty words :: programme
                The words come from the posting, the programme from discovery/candidate_work.json. The tool counts them
                (proven, 0 to 5). Fewer than 2 (3 in a far industry) = not the candidate's kind of work = skip.
  industry      home | near | far, as candidate_work.json lists them (25 Dec 2026). It moves the score; alone it never skips
  industry_quote  words from the posting, its title or the employer's name that show the industry
  must_missing  what the text calls essential and the candidate lacks, as  item :: exact words | item :: exact words
  listed_missing  the same for items listed without "must", "required", "essential" (5 points each)
  force         optional: closed | pay | company_group | language | work_rights   with exact words in force_quote
                (closed: page address, date read and the notice)
  repeat_checked  Job ID the tool named, once opened and found to be a different job
Every quote must be in the stored job text. Nothing is fetched and no application is touched.
"""
import argparse
import csv
import html
import json
from pathlib import Path
import re
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I does not add this folder
import decision_log  # noqa: E402
import jd_store  # noqa: E402
from prepack_gate import P6, P6_FILLER  # noqa: E402
import screen_jobs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FACTS = ["posting_id", "url", "employer", "title", "location"]
JUDGED = ["core", "core_quote", "main", "proven", "proven_by", "industry", "industry_quote", "must_missing", "listed_missing", "force", "force_quote",
          "repeat_checked"]
RESULT = ["experience", "role", "level", "proof", "field", "hard", "place", "fit", "decision", "reason", "notes", "errors"]
SKIP_CORE = {"construction", "software", "oil_gas"}
OTHER_CORE = {"procurement", "finance", "sales", "quality", "design", "service", "marketing", "hr", "other"}
# 100 points: duties done 35, project work as the main job 15, industry 15, requirements 15, level 10, place 10.
# Until 25 Dec 2026 title, years and city alone reached 68, so jobs far from the candidate's work passed.
MAIN = {"main": 15, "half": 8, "small": 3, "none": 0}
INDUSTRY = {"home": 15, "near": 9, "far": 0}
PER_DUTY, LEAST_DUTIES = 7, {"home": 2, "near": 2, "far": 3}
WORK_FILE = ROOT / "discovery" / "candidate_work.json"  # private: programme names and industries
MUST = re.compile(r"\b(?:must|mandatory|required|requires?|key requirement|essential|minimum|at ?least|needed|"
                  r"compulsory|necessary|has to)\b", re.I)
SOFT = re.compile(r"\b(?:preferred|preferably|desirable|desired|advantage|advantageous|a plus|nice to have|"
                  r"good to have|helpful)\b", re.I)
NOT_MUST = re.compile(r"\bnot (?:be )?(?:a |an )?(?:absolute(?:ly)? )?(?:must|mandatory|required|requirement|essential|"
                      r"compulsory|necessary|needed)\b", re.I)
EITHER = re.compile(r"\b(?:or equivalent|or related|or similar|any of|any one of|one of|either)\b", re.I)
HOME_RE = re.compile(r"\bhome_city\b", re.I)
HEADING = re.compile(r"\b(?:requirements?|qualifications?|must|essential|required|preferred|desirable|skills|"
                     r"experience|education|responsibilities|duties|benefits|profile|about you)\b", re.I)
FORCE = {"closed", "pay", "company_group", "language", "work_rights"}


def norm(text):
    return re.sub(r"[\W_]+", " ", (text or "").lower()).strip()  # keeps Chinese, Greek, accented letters


def plain(text):
    """Job text without web code, one line per paragraph or bullet."""
    text = re.sub(r"(?i)<(?:br|/p|/li|/h\d|/div|/ul)[^>]*>", "\n", text or "")
    return html.unescape(re.sub(r"<[a-zA-Z/][^>]*>", " ", text))


def quoted(quote, text):
    """True when the quote is really in the text. Punctuation, case and line breaks do not matter."""
    q = norm(quote)
    if not q.isascii():  # Chinese and Japanese have no spaces between words
        return len(q) >= 8 and q in norm(text)
    return len(q) >= 8 and f" {q} " in f" {norm(text)} "


def is_heading(line):
    line = line.strip()
    return line.rstrip("*").endswith(":") or line.startswith(("#", "**")) or bool(
        line and line[0].isupper() and len(line.split()) <= 4 and line[-1] not in ".;," and HEADING.search(line))


def must_problem(item, quote, text):
    """Why a quote does not show a mandatory condition the candidate fails, or ''."""
    words = [re.escape(w) for w in re.findall(r"[A-Za-z0-9]+", quote)]
    m = re.search(r"[^A-Za-z0-9]+".join(words), text, re.I) if words else None
    if not m:
        return ""  # reported as a missing quote already
    tail = re.split(r"[.;\n]", text[m.end():m.end() + 150])[0]
    head = re.split(r"[.;\n]", text[max(0, m.start() - 150):m.start()])[-1]
    line = head + m.group(0) + tail
    if SOFT.search(line) or NOT_MUST.search(line):
        return "the text calls it preferred or not mandatory: take it out"
    if EITHER.search(line) and not item.lower().startswith("none of"):
        return "the text accepts alternatives: write 'none of ...' only if the candidate has none of them"
    # A bullet can take the word from its own heading ("Required qualifications:").
    heading = next((h for h in reversed(text[:m.start()].splitlines()[-40:]) if is_heading(h)), "")
    if not MUST.search(line) and not MUST.search(heading):
        return "no must, required or essential near it: move it to listed_missing"
    return ""


def only_p6(item):
    """Primavera alone never costs anything. An item that names P6 and something else still counts."""
    return bool(P6.search(item)) and not set(re.findall(r"[a-z]+", P6.sub(" ", item).lower())) - P6_FILLER


def items(cell):
    """'item :: words | item :: words' -> [(item, words)]"""
    out = []
    for part in (cell or "").split("|"):
        if part.strip():
            name, _, words = part.partition("::")
            out.append((name.strip(), words.strip()))
    return out


def place_points(location, title):
    loc = location or ""
    if HOME_RE.search(loc):
        points = 10
    elif screen_jobs.region_tier(loc) == 0:
        points = 8
    elif screen_jobs.region_tier(loc) == 1 or re.search(r"\b(mumbai|pune|thane)\b", loc, re.I):
        points = 6
    else:
        points = 4
    if re.search(r"\b(saudi|riyadh|jeddah|dammam|khobar|neom)\b", loc, re.I) and \
            re.search(r"\bproject (?:management )?(?:manager|director|engineer|specialist)\b", title or "", re.I):
        points -= 10
    return points


def level_points(asked):
    """Points for the years asked. The widest figure decides, as in screen_jobs.level."""
    if not asked:
        return 7, "not stated"
    low, high = max(asked, key=lambda a: (a[1] if a[1] is not None else a[0], a[0]))
    said = f"{low}-{high} years" if high else f"{low}+ years"
    if low > 18:
        return 4, said
    if low >= 10:
        return 10, said
    if low >= 7:
        return 8, said
    return 4, said


def tracker_rows(path=None):
    path = path or ROOT / "tools" / "tracker_index.csv"  # a missing file must fail: without it no repeat is seen
    rows = [line.split("|") for line in Path(path).read_text(encoding="utf-8-sig").splitlines()]
    return [(r[0], r[1], r[2]) for r in rows if len(r) >= 3 and re.fullmatch(r"J\d+", r[0])]


def repeat_of(employer, title, rows):
    """Job IDs with the same employer and nearly the same title."""
    first, words = norm(employer).split()[:1], set(norm(title).split())
    found = []
    for job, emp, role in rows:
        other = set(norm(role).split())
        if first and norm(emp).split()[:1] == first and words and other:
            same, small, big = len(words & other), *sorted((len(words), len(other)))
            if same / big >= 0.6 or (small >= 3 and same / small >= 0.8):
                found.append(job)
    return found


def programmes(path=None):
    """Names that count as proof. Without the private file any name of three letters is accepted."""
    path = path or WORK_FILE
    if not path.exists():
        return []
    return [p.lower() for p in json.loads(path.read_text(encoding="utf-8-sig"))["programmes"]]


def duties_done(cell, text, names):
    """(number of proven duties, problems). A duty counts once, with its words in the posting and a named programme."""
    done, problems = set(), []
    for words, proof in items(cell):
        if not quoted(words, text):
            problems.append(f"quote not found in the text: duty '{words[:50]}'")
        elif len(proof) < 3 or (names and not any(n in proof.lower() for n in names)):
            problems.append(f"name the programme that proves '{words[:50]}'")
        elif any(norm(words) in d or d in norm(words) for d in done):
            problems.append(f"the same duty twice: '{words[:50]}'")
        else:
            done.add(norm(words))
    return min(5, len(done)), problems


def score(card, text, rows, old=False, names=None):
    """The card with its result columns filled in. Errors mean: read again, nothing is decided.

    old=True reads cards from before 25 Dec 2026 (a bare number in proven, no industry) for comparison only."""
    r = {k: str("" if card.get(k) is None else card[k]).strip() for k in FACTS + JUDGED}
    errors, core, main = [], r["core"].lower(), r["main"].lower()
    text = plain(text)
    if not text:
        errors.append("no stored text: save it with jd_store.py first")
    if re.search(r"\bjob description\W+(?:is |as |see )?attach(?:ed|ment)\b", text, re.I):
        errors.append("the description is an attachment nobody has read: list it as unresolved")
    if core not in SKIP_CORE | OTHER_CORE | {"project"}:
        errors.append("core not filled")
    if main not in MAIN:
        errors.append("main not filled")
    industry = r["industry"].lower()
    if old and not r["proven_by"]:
        if not re.fullmatch(r"[0-5]", r["proven"]):
            errors.append("proven must be 0 to 5")
    else:
        count, problems = duties_done(r["proven_by"], text, programmes() if names is None else names)
        if r["proven_by"].lower() != "none" and not r["proven_by"]:
            errors.append("proven_by not filled: list the duties the candidate has done, or write none")
        elif r["proven_by"].lower() != "none":
            errors += problems
        r["proven"] = str(count)
    if industry not in INDUSTRY and not (old and not industry):
        errors.append("industry must be home, near or far")
    must = [(i, q) for i, q in items(r["must_missing"]) if not only_p6(i)]
    listed = [(i, q) for i, q in items(r["listed_missing"]) if not only_p6(i)]
    force = r["force"].lower()
    if force and force not in FORCE:
        errors.append("force must be one of " + ", ".join(sorted(FORCE)))
    checks = [("core_quote", r["core_quote"])] + [(i, q) for i, q in must + listed]
    if force == "closed":  # the closing notice is on the live page, not in the stored text
        if not re.search(r"https?://\S+", r["force_quote"]) or not re.search(r"\b20\d\d-\d\d-\d\d\b", r["force_quote"]):
            errors.append("closed needs the page address, the date it was read (yyyy-mm-dd) and the notice in force_quote")
    elif force == "company_group" and quoted(r["force_quote"], r["employer"]):
        pass
    elif force:
        checks.append((force, r["force_quote"]))
        if force == "language" and re.search("preferred", must_problem("language", r["force_quote"], text)):
            errors.append("language: the text calls it preferred or not mandatory: take it out")
    if industry and not quoted(r["industry_quote"], r["employer"] + " | " + r["title"]):
        checks.append(("industry_quote", r["industry_quote"]))
    for name, quote in checks:
        if text and not quoted(quote, text):
            errors.append(f"quote not found in the text: {name}")

    for item, quote in must:
        if problem := must_problem(item, quote, text):
            errors.append(f"{item}: {problem}")

    asked = screen_jobs.experience_asked(text)
    job = {"title": r["title"], "location": r["location"], "url": r["url"], "description": text}
    kind, said = screen_jobs.level(job)
    if not asked and (m := re.search(r"(\d+)-(\d+) years", said)):
        asked = [(int(m[1]), int(m[2]))]  # Naukri writes the range in the address
    r["level"], r["experience"] = level_points(asked)
    role = MAIN.get(main, 0)
    r["role"] = role if core == "project" else min(role, 5)
    r["proof"] = PER_DUTY * int(r["proven"]) if re.fullmatch(r"[0-5]", r["proven"]) else 0
    r["field"] = INDUSTRY.get(industry, INDUSTRY["near"])
    r["hard"] = max(0, 15 - 5 * len(must + listed))
    r["place"] = place_points(r["location"], r["title"])
    r["fit"] = max(0, r["role"] + r["level"] + r["proof"] + r["field"] + r["hard"] + r["place"])

    rights = screen_jobs.eligibility_blocker(r["title"] + "\n" + text, r["location"])  # "UAE Nationals Only" is often only in the title
    repeats = [j for j in repeat_of(r["employer"], r["title"], rows) if j not in re.findall(r"J\d+", r["repeat_checked"])]
    if errors:
        r["decision"], r["reason"] = "error", "read again"
    elif force:
        r["decision"], r["reason"] = "skip", f"{force}: {r['force_quote']}"
    elif core in SKIP_CORE:
        r["decision"], r["reason"] = "skip", f"{core}: {r['core_quote']}"
    elif rights:
        line = next((s for s in re.split(r"(?<=[.!?;])\s|\n", r["title"] + "\n" + text) if screen_jobs.eligibility_blocker(s, r["location"])), rights)
        r["decision"], r["reason"] = "skip", f"work rights: {line.strip()[:200]}"
    elif kind == "junior":
        r["decision"], r["reason"] = "skip", f"junior: {said}"
    elif must:
        r["decision"], r["reason"] = "skip", "mandatory, not held: " + "; ".join(f"{i} ({q})" for i, q in must)
    elif int(r["proven"]) < LEAST_DUTIES.get(industry, 2):
        r["decision"], r["reason"] = "skip", f"not the candidate's kind of work: {r['proven']} of the five biggest duties done before" + \
            (", industry far from the candidate's" if industry == "far" else "")
    elif r["fit"] <= 50:
        r["decision"], r["reason"] = "skip", f"fit {r['fit']}: {r['core_quote']}"
    elif repeats:
        r["decision"], r["reason"] = "hold", "possible repeat of " + ", ".join(repeats[-5:]) + ": open both" + \
            (f"; level: {said}" if kind == "check" else "")
    elif kind == "check":
        r["decision"], r["reason"] = "hold", f"level: {said}"
    else:
        r["decision"], r["reason"] = "apply", r["core_quote"]
    notes = ["industry far from the candidate's"] if industry == "far" else []
    notes += ["missing: " + i for i, _ in listed]
    if screen_jobs.region_tier(r["location"]) == 3 and not rights:
        notes.append("visa offered or discussed in the text: read it" if re.search(r"\b(?:visa|sponsorship)\b", text, re.I)
                     else "visa not stated")
    if P6.search(text):
        notes.append("scheduling tool asked; check the level in form_facts.json")
    r["notes"] = "; ".join(notes)
    r["errors"] = "; ".join(errors)
    return r


def read_cards(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_cards(path, rows, fields):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def undecided(jobs, latest):
    """Jobs from a scoring_input file that no reader has closed."""
    out = []
    for j in jobs:
        row = latest.get(jd_store.posting_id(j.get("url") or ""))
        if not row or decision_log.is_open(row):
            out.append(j)
    return out


def compare(names, sets):
    """Agreement on the jobs that every reader scored."""
    common = set.intersection(*[{k for k, v in s.items() if v.get("decision") not in ("", "error")} for s in sets])
    lines = [f"scored by all: {len(common)}"]
    for a in range(len(sets)):
        for b in range(a + 1, len(sets)):
            if common:
                same = sum(sets[a][k]["decision"] == sets[b][k]["decision"] for k in common)
                gaps = [abs(int(sets[a][k]["fit"]) - int(sets[b][k]["fit"])) for k in common]
                lines.append(f"{names[a]} / {names[b]}: same decision {same} of {len(common)}, "
                             f"average gap {statistics.mean(gaps):.1f}, largest {max(gaps)}")
    for k in sorted(common):
        if len({s[k]["decision"] for s in sets}) > 1:
            lines.append(f"  differs: {k} {sets[0][k]['employer'][:20]} | {sets[0][k]['title'][:40]}: " +
                         ", ".join(f"{n} {s[k]['fit']} {s[k]['decision']} ({s[k]['reason'][:60]})"
                                   for n, s in zip(names, sets)))
    return lines


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--ids", required=True, help="posting IDs or addresses, separated by commas")
    p.add_argument("--out", required=True)
    p = sub.add_parser("check")
    p.add_argument("card")
    p.add_argument("--log", action="store_true", help="write the decisions to the shared decision log")
    p.add_argument("--who", default="")
    p.add_argument("--texts", type=Path, default=jd_store.DEFAULT_ROOT, help="folder of job texts (frozen copy for a test)")
    p.add_argument("--old", action="store_true", help="re-score cards from before 25 Dec 2026, for comparison only")
    p.add_argument("--tracker", type=Path, default=None, help="tracker index to check repeats against")
    p = sub.add_parser("pending")
    p.add_argument("scoring_input")
    p = sub.add_parser("compare")
    p.add_argument("cards", nargs="+")
    a = ap.parse_args()

    if a.cmd == "start":
        if Path(a.out).exists():
            ap.error("the output file exists; choose a new name so no filled card is lost")
        rows = []
        for key in filter(None, (x.strip() for x in a.ids.split(","))):
            text, meta = jd_store.get_jd(key)
            meta = meta or {}
            rows.append({"posting_id": meta.get("posting_id") or key, "url": meta.get("url", ""),
                         "employer": meta.get("company", ""), "title": meta.get("title", ""),
                         "location": meta.get("location", "")})
            if not text:
                print("no stored text:", key)
        write_cards(a.out, rows, FACTS + JUDGED)
        print(f"{len(rows)} cards in {a.out}")
        return 0
    if a.cmd == "check":
        if a.log and not a.who:
            ap.error("--log needs --who")
        if a.log and a.old:
            ap.error("--old is for comparison; fill proven_by and industry before logging")
        tracker, done = tracker_rows(a.tracker), []
        for c in read_cards(a.card):
            done.append(score(c, jd_store.get_jd(c.get("posting_id") or c.get("url") or "", root=a.texts)[0], tracker,
                              old=a.old))
        write_cards(a.card, done, FACTS + JUDGED + RESULT)
        for r in done:
            print(f"{r['fit']:>3} {r['decision']:<6} {r['employer'][:22]} | {r['title'][:45]} | "
                  f"{r['errors'] or r['reason'][:110]}")
        bad = [r for r in done if r["errors"]]
        if a.log:
            decision_log.append_decisions([
                {"posting_id": r["posting_id"], "url": r["url"], "employer": r["employer"], "title": r["title"],
                 "city": r["location"], "score": r["fit"], "decision": r["decision"], "reason": r["reason"],
                 "who": a.who} for r in done if not r["errors"]])
        print(f"{len(done)} cards, {len(bad)} to read again" + (", rest logged" if a.log else ""))
        return int(bool(bad))
    if a.cmd == "pending":
        jobs = json.loads(Path(a.scoring_input).read_text(encoding="utf-8-sig"))
        left = undecided(jobs, decision_log.latest_by_id())
        for j in left:
            print(jd_store.posting_id(j.get("url") or ""), "|", j.get("company", ""), "|", j.get("title", ""))
        print(f"{len(left)} of {len(jobs)} still to decide" + ("" if left else ": scoring is complete"))
        return int(bool(left))
    sets = [{r["posting_id"]: r for r in read_cards(c)} for c in a.cards]
    if len(sets) < 2:
        ap.error("compare needs two or more files")
    print("\n".join(compare([Path(c).stem for c in a.cards], sets)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
