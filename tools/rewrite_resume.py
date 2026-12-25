"""Resume rewritten for one job, with every rewritten line traced to an approved line.

Usage:
    python -I tools\\rewrite_resume.py ids <controls|npi|defence>
    python -I tools\\rewrite_resume.py build <rewrite.json> <jd.txt>

"ids" prints the approved lines with their IDs. "build" checks the rewrite and writes
uploads\\<job>\\<Name>_Resume_<employer>.pdf (a clean name: the recruiter sees it, so no job number
or date) and a before/after list, discovery\\review\\<job>_<employer>_changes.md. It stops with
exit 1 and writes no PDF when any line cannot be traced.

rewrite.json:
    {"job": "J123", "employer": "Employer_Name", "base": "npi",
     "requirements": [{"need": "a main duty or requirement, copied from the posting", "shown_in":
                       ["profile", "skills 1", "P1 line 2", "P3.0"]},
                      {"need": "...", "shown_in": ["P4.1"], "partly": "what is missing, e.g. exposure only"},
                      {"need": "not held", "shown_in": []}],
     "keywords": ["words copied from the posting: its real requirements, also those not held"],
     "headline":     {"text": "...", "from": ["HEAD"]},
     "profile":      {"text": "...", "from": ["PROFILE", "R3"], "means": {"new word": "approved words"}},
     "skills":       [{"text": "...", "from": ["S0"]}, ...],
     "highlights":   [...], "role_summary": {...}, "role_bullets": [...],
     "programmes":   {"P1": [{"text": "...", "from": ["P1.0", "P1.2"]}, ...]}}
"shown_in" names rewritten lines (headline, profile, role summary, skills 1, highlights 1, role_bullets 1,
P1 line 2) or the ID of an approved line that was kept. Leave a part out to keep the approved wording. Education, dates, title, employer, tools list and
certifications cannot be changed.

What is checked for each line:
  - numbers must be in the lines it comes from;
  - strong words (led, managed, designed, owned, trained ...) must be in the lines it comes from;
  - any other new word needs a "means" entry quoting the approved words it restates;
  - a programme line may only come from that programme, so results never move between programmes;
  - acts, limiting words, numbers and tools stay with the work they belong to (tools\\trace_rules.py);
  - terms in "not_held" (form_facts.json) are refused; the PDF must be two pages.
A pass shows where the words come from. A person or a second AI still reads the changes file.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from datetime import date, datetime

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))  # python -I does not add this folder
import tailor_resume as base_tool  # noqa: E402
import trace_rules  # noqa: E402

GLUE = set("""a an the and or of in on for to with by from at as is are be was were this that these those
its it their his her into across within through between under per via while during before after than
then also both each more other own such so up out off about against using use
used including include includes plus years year tool tools""".split()) - {"own"}
STRONG = set("""lead own direct head chair establish launch certify accredit expert master design develop
negotiate approve mentor coach recruit hire manage drive deliver build achieve win save increase reduce
pioneer transform train supervise create introduce global""".split())
FAMILY = {}  # word -> root, for forms that plain cutting of endings gets wrong
for root, words in {
    "manage": "manager managers management managing managed manages", "lead": "led leads leading leader leaders leadership",
    "coordinate": "coordinated coordinates coordinating coordination coordinator", "plan": "plans planned planning planner planners",
    "schedule": "schedules scheduled scheduling scheduler", "develop": "develops developed developing development developer",
    "deliver": "delivers delivered delivering delivery deliveries deliverable deliverables", "execute": "executed executing execution",
    "integrate": "integrated integrates integrating integration", "install": "installed installing installation",
    "implement": "implemented implementing implementation", "resolve": "resolved resolving resolution",
    "improve": "improved improving improvement improvements", "accept": "accepted acceptance", "prepare": "prepared prepares preparing preparation",
    "complete": "completed completing completion", "analyse": "analysis analyses analyze analyzed analysed analysing analyzing",
    "forecast": "forecasts forecasted forecasting", "certify": "certified certification certifications", "train": "trained training trains",
    "negotiate": "negotiated negotiation negotiations", "supervise": "supervised supervision supervisor supervisors",
    "program": "programme programmes programs", "ready": "readiness", "govern": "governance", "design": "designed designing designs designer",
    "monitor": "monitored monitoring monitors", "track": "tracked tracking tracks tracker", "report": "reported reporting reports",
    "collaborate": "collaborated collaborating collaboration collaborative", "digitise": "digitised digitized digitisation digitization digitising",
    "organise": "organised organized organize organising organizing", "own": "owned owns owner owning ownership",
    "drive": "drove driven drives driving", "build": "built builds building", "escalate": "escalated escalating escalation escalations",
    "mitigate": "mitigated mitigating mitigation", "commission": "commissioned commissioning", "inspect": "inspected inspection inspections inspecting",
    "launch": "launched launches launching", "reduce": "reduced reduces reducing reduction", "direct": "directed directs directing director directly",
    "create": "created creates creating creation", "establish": "established establishes establishing",
    "hire": "hired hires hiring", "save": "saved saves saving", "win": "won wins winning", "oversee": "oversaw overseen oversees overseeing",
    "approve": "approved approves approving approval approvals", "achieve": "achieved achieves achieving",
    "increase": "increased increases increasing", "introduce": "introduced introduces introducing introduction",
    "supervise": "supervised supervising supervision supervisor supervisors", "audit": "audited auditing audits",
}.items():
    for word in [root, *words.split()]:
        FAMILY[word] = root


def words_of(text):
    text = html.unescape(text).replace("&", " and ")
    return re.findall(r"[a-z][a-z0-9]*(?:/[a-z]+)?|\d[\d,.]*", text.casefold().replace("’", "'").replace("'s", ""))


def stem(word):
    if word in FAMILY:
        return FAMILY[word]
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith("es") and word[-3] in "sxzh":
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if word in FAMILY:
        return FAMILY[word]
    for end in ("ing", "ed"):
        if len(word) > len(end) + 3 and word.endswith(end):
            cut = word[:-len(end)]
            return cut[:-1] if len(cut) > 3 and cut[-1] == cut[-2] and cut[-1] not in "ls" else cut.rstrip("e")
    return word.rstrip("e") if len(word) > 4 else word


def stems(text):
    out = set()
    for w in words_of(text):
        out |= {stem(p) for p in w.split("/")}
    return out


STRONG_STEMS = {stem(w) for w in STRONG}


def numbers(text):
    return {n.rstrip(".,").replace(",", "") for n in re.findall(r"\d[\d,.]*", html.unescape(text))}


def approved_lines(content, base):
    """ID -> approved line for one base variant."""
    v = content["variants"][base]
    out = {"HEAD": v["headline"], "PROFILE": v["profile"], "TITLE": content["title"],
           "SUM": content["role_summary"], "TOOLS": content["tools"]}
    out.update({f"S{i}": t for i, t in enumerate(v["skills"])})
    out.update({f"H{i}": t for i, t in enumerate(content.get("highlights", []))})
    out.update({f"R{i}": t for i, t in enumerate(content.get("role_bullets", []))})
    for n, prog in enumerate(content["programmes"]):
        out[f"P{n}"] = prog["head"]
        out.update({f"P{n}.{i}": t for i, t in enumerate(prog["bullets"])})
    out.update({f"E{i}": t for i, t in enumerate(content["education"])})
    out.update({f"C{i}": t for i, t in enumerate(content["certifications"] + content["awards"])})
    return out


def check_line(where, line, lines, programme=None):
    """Problems with one rewritten line; an empty list means every word is accounted for."""
    text, sources = line.get("text") or "", line.get("from") or []
    if not text.strip() or not sources:
        return [f"{where}: needs text and from"]
    unknown = [s for s in sources if s not in lines]
    if unknown:
        return [f"{where}: unknown source {', '.join(unknown)}"]
    problems = []
    if programme and [s for s in sources if s.split(".")[0] != programme]:
        problems.append(f"{where}: may only come from {programme}")
    source = " ".join(lines[s] for s in sources)
    extra = sorted(numbers(text) - numbers(source))
    if extra:
        problems.append(f"{where}: number not in its sources: {', '.join(extra)}")
    known, means = stems(source), line.get("means") or {}
    explained = set()
    for new, old in means.items():
        if base_tool.plain(old) and " " + base_tool.plain(old) + " " in " " + base_tool.plain(source) + " ":
            explained |= stems(new)
        else:
            problems.append(f"{where}: '{old}' (meaning of '{new}') is not in its sources")
    for word in sorted(stems(text) - known):
        if word in GLUE or word[0].isdigit():
            continue
        if word in STRONG_STEMS:
            problems.append(f"{where}: strong word '{word}' is not in its sources")
        elif word not in explained:
            problems.append(f"{where}: new word '{word}' has no meaning entry")
    return problems + trace_rules.judge(where, line, lines, words_of, stem, STRONG, GLUE)[0]


def warnings_of(rewrite, content):
    """Lost limiting words in headline, profile and skills: allowed in a list of fields, but the writer must look."""
    lines, out = approved_lines(content, rewrite["base"]), []
    named = [(k, rewrite[k]) for k in ("headline", "profile") if k in rewrite]
    for where, line in named + [(f"skills {i + 1}", x) for i, x in enumerate(rewrite.get("skills", []))]:
        if all(i in lines for i in line.get("from") or []) and line.get("text"):
            out += trace_rules.judge(where, line, lines, words_of, stem, STRONG, GLUE)[1]
    return out


def portal_layout(new, rewrite):
    """Three portals read "Programme | 2023-2026" as separate employers. Tie the programmes
    to the employer, write the company's full name and keep awards apart from certificates. The job comes before the skills list, because readers look for titles
    and experience first; "skills_after_experience": false in the rewrite puts skills back on top. No claim changes."""
    new["skills_after_experience"] = rewrite.get("skills_after_experience", True) is not False
    if new.get("tools"):
        new["tools_line"] = "Tools and methods — " + new["tools"]
    if new.get("programmes_heading"):
        new["programmes_heading"] = "Programme assignments"
    for prog in new["programmes"]:
        prog["head"] = re.sub(r" \| (\d{4}\s*[–-]\s*(?:\d{4}|Present))$", r" (\1)", prog.get("head", ""))
    new["split_awards"] = True


def apply(content, rewrite):
    """Return (content for the PDF, problems, changes, approved lines left out). content is not modified."""
    base = rewrite["base"]
    lines = approved_lines(content, base)
    new = json.loads(json.dumps(content))
    v = dict(new["variants"][base])
    problems, changes = [], []

    def one(where, line, old, programme=None):
        problems.extend(check_line(where, line, lines, programme))
        text = line.get("text") or ""
        changes.append((where, old, text, line.get("from") or [], line.get("means") or {}))
        return html.escape(html.unescape(text), quote=False)  # the PDF builder reads markup

    if "headline" in rewrite:
        v["headline"] = one("headline", rewrite["headline"], v["headline"])
    if "profile" in rewrite:
        v["profile"] = one("profile", rewrite["profile"], v["profile"])
    if "role_summary" in rewrite:
        new["role_summary"] = one("role summary", rewrite["role_summary"], new["role_summary"])
    for key, target, holder in (("skills", "skills", v), ("highlights", "highlights", new),
                                ("role_bullets", "role_bullets", new)):
        if key in rewrite and not rewrite[key]:
            problems.append(f"{key}: an empty list would remove the section; leave the part out to keep it")
        elif key in rewrite:
            holder[target] = [one(f"{key} {i + 1}", item, " / ".join(lines.get(s, "?") for s in item.get("from", [])))
                              for i, item in enumerate(rewrite[key])]
    for pid, items in rewrite.get("programmes", {}).items():
        n = int(pid[1:]) if re.fullmatch(r"P\d+", pid) else -1
        if not 0 <= n < len(new["programmes"]) or not items:
            problems.append(f"{pid}: unknown programme or no lines")
            continue
        new["programmes"][n]["bullets"] = [
            one(f"{pid} line {i + 1}", item, " / ".join(lines.get(s, "?") for s in item.get("from", [])), pid)
            for i, item in enumerate(items)]
    allowed = {"job", "employer", "base", "keywords", "headline", "profile", "skills", "highlights", "role_summary",
               "role_bullets", "programmes", "note", "requirements", "skills_after_experience"}
    problems += [f"{k}: cannot be changed" for k in rewrite if k not in allowed]
    for prog in new["programmes"]:
        prog.pop("order", None)
    new.pop("role_order", None)
    new["variants"] = {"job": v}
    used = {s for _, _, _, src, _ in changes for s in src}
    touched = {k for k, name in (("S", "skills"), ("H", "highlights"), ("R", "role_bullets")) if name in rewrite}
    left_out = [i for i in lines if i not in used and
                (re.fullmatch(r"[SHR]\d+", i) and i[0] in touched or i.split(".")[0] in rewrite.get("programmes", {}) and "." in i)]
    return new, problems, changes, left_out


def requirement_map(rewrite, jd, changes, lines):
    """Which line answers each main requirement of the posting: (problems, rows for the review file, buried ones, warnings)."""
    named = {"profile": "PROFILE", "headline": "HEAD", "role summary": "SUM"}
    changed = {where for where, *_ in changes}
    kept = {i: t for i, t in lines.items() if i not in named.values() and not
            ("skills" in rewrite and i[0] == "S" or "highlights" in rewrite and re.fullmatch(r"H\d+", i)
             or "role_bullets" in rewrite and i[0] == "R"
             or "." in i and i.split(".")[0] in rewrite.get("programmes", {}))}
    for part, line_id in named.items():  # kept as approved: may be named either way
        if part not in changed:
            kept[part] = kept[line_id] = lines[line_id]
    places = {**kept, **{where: text for where, _, text, _, _ in changes}}
    restated = {where: " ".join(f"{new} {old}" for new, old in means.items()) for where, _, _, _, means in changes}
    posting, problems, rows, notes = " " + base_tool.plain(jd) + " ", [], [], []
    keywords = {base_tool.plain(k) for k in rewrite.get("keywords", [])}
    needs, seen = rewrite.get("requirements", []), set()
    if len(needs) < 8:
        problems.append("list at least 8 main requirements of the posting, in its order, also those not held")
    for item in needs:
        need, shown, partly = item.get("need") or "", item.get("shown_in") or [], item.get("partly") or ""
        plain = base_tool.plain(need)
        if not plain or " " + plain + " " not in posting:
            problems.append(f"requirement '{need[:60]}' is not in the posting")
        elif plain in seen:
            problems.append(f"requirement '{need[:60]}' is listed twice")
        elif len(plain.split()) < 2 and plain not in keywords:
            problems.append(f"requirement '{need[:60]}' is too short to say what is asked")
        seen.add(plain)
        unknown = [w for w in shown if w not in places]
        if unknown:
            problems.append(f"requirement '{need[:40]}': no such line in the resume: {', '.join(map(str, unknown)) or 'empty'}")
        elif shown and not (stems(need) - GLUE) & stems(" ".join(places[w] + " " + restated.get(w, "") for w in shown)):
            notes.append(f"'{need[:60]}': its lines share no word with it; does {', '.join(shown)} really answer it")
        rows.append((need, shown, " / ".join(places.get(w, "") for w in shown), partly))
    upper = "skills|S\\d" if rewrite.get("skills_after_experience") is False else "role|R\\d|SUM"
    on_page_one = lambda w: re.match(rf"(headline|profile|highlights|PROFILE|HEAD|H\d|{upper})", w)
    top = [r[0] for r in [r for r in rows if r[1]][:5] if not any(on_page_one(w) for w in r[1])]
    return problems, rows, top, notes


def coverage(keywords, text):
    return base_tool.matched(text, {base_tool.plain(k) for k in keywords})


def times(phrase, text):
    return len(re.findall(r"(?<!\S)" + re.escape(phrase) + r"(?!\S)", base_tool.plain(text)))


def too_long(folder):
    """Say how far a rewritten resume runs past page two, so the writer knows how much to cut."""
    from pypdf import PdfReader
    pages = [p.extract_text() or "" for p in PdfReader(folder / "job.pdf").pages]
    over = sum(len(p.split()) for p in pages[2:])
    return f"{len(pages)} pages; about {over} words run past page 2. Shorten the least relevant lines."


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ids"); p.add_argument("base", choices=("controls", "npi", "defence"))
    p = sub.add_parser("build"); p.add_argument("rewrite"); p.add_argument("jd")
    args = ap.parse_args()
    content = json.loads((HERE / "resume_content.json").read_text(encoding="utf8"))
    if args.cmd == "ids":
        for i, text in approved_lines(content, args.base).items():
            print(f"{i}: {html.unescape(text)}")
        return
    from claim_check import check
    from posting_guard import guard
    rewrite = json.loads(Path(args.rewrite).read_text(encoding="utf8"))
    job, employer = rewrite.get("job") or "", rewrite.get("employer") or ""
    if not (re.fullmatch(r"J\d{3,5}", job) and re.fullmatch(r"[A-Za-z0-9]+(_[A-Za-z0-9]+)*", employer)
            and rewrite.get("base") in content["variants"]):
        sys.exit("Hold: needs job (J123), employer (letters, digits, underscores) and base")
    jd, findings = guard(Path(args.jd).read_text(encoding="utf-8-sig"), "auto")
    if not findings["verdict"].startswith("posting_guard: clean"):
        sys.exit("Hold: the posting text needs a posting_guard review")
    facts = json.loads((HERE / "form_facts.json").read_text(encoding="utf8"))
    new, problems, changes, left_out = apply(content, rewrite)
    portal_layout(new, rewrite)
    keywords = rewrite.get("keywords", [])
    in_jd = base_tool.matched(jd, {base_tool.plain(k) for k in keywords})
    problems += [f"keyword '{k}' is not in the posting" for k in keywords if base_tool.plain(k) not in in_jd]
    if len(set(in_jd)) < 15:
        problems.append("give at least 15 keywords from the posting, also those he does not have")
    lines = approved_lines(content, rewrite["base"])
    missing_map, needs, low, notes = requirement_map(rewrite, jd, changes, lines)
    problems += missing_map
    if problems:
        print("\n".join(problems))
        sys.exit(f"Hold: {len(problems)} problems. No PDF written.")
    pdf = ROOT / "uploads" / job / (content["name"].replace(" ", "_") + "_Resume_" + employer + ".pdf")
    review = ROOT / "discovery" / "review" / f"{job}_{employer}_changes.md"
    with tempfile.TemporaryDirectory() as tmp:
        _, before = base_tool.render(content, rewrite["base"], Path(tmp))
        try:
            built, after = base_tool.render(new, "job", Path(tmp))
        except ValueError as err:
            sys.exit(f"Hold: {too_long(Path(tmp)) if 'two readable' in str(err) else err} No PDF written.")
        flags = check(after, "", new, facts, facts.get("not_held", []), content["name"])
        old, now = coverage(keywords, before), coverage(keywords, after)
        auto = base_tool.terms(jd)
        auto_old, auto_now = base_tool.matched(before, auto), base_tool.matched(after, auto)
        stuffed = [k for k in sorted(now) if times(k, after) > 8 and times(k, after) > 2 * times(k, before)]
        pct = lambda hit, total: round(100 * len(hit) / len(total)) if total else 0
        partly, held = [r for r in needs if r[1] and r[3]], [r for r in needs if r[1] and not r[3]]
        notes += warnings_of(rewrite, content)
        if len(html.unescape(new["variants"]["job"]["headline"])) > 66:
            notes.append("headline: over 66 characters, so it wraps onto a second line; shorten it")
        if len(now) < len(old) or len(now) == len(old) and len(auto_now) < len(auto_old):
            notes.insert(0, "this version matches the posting LESS than the approved resume; rework it or send the approved one")
        out = [f"# {job} {employer.replace('_', ' ')}: what changed ({date.today().isoformat()})", "",
               f"Keyword match with the posting: {pct(old, in_jd)}% -> {pct(now, in_jd)}% "
               f"({len(old)} -> {len(now)} of {len(in_jd)} requirement words); wider word list "
               f"{pct(auto_old, auto)}% -> {pct(auto_now, auto)}%.",
               "Text overlap only: no employer's screening software is being measured.",
               f"Main requirements: {len(held)} answered, {len(partly)} partly, {len(needs) - len(held) - len(partly)} not held, of {len(needs)}."
               + (f" Move higher, onto page one: {'; '.join(low)}." if low else ""), "",
               "Asked for, not in the resume: " + (", ".join(sorted(in_jd - now)) or "none") + ".",
               "Approved lines left out: " + (", ".join(left_out) or "none") + ".",
               *(f"Look at: {n}." for n in notes),
               "PDF fingerprint: " + hashlib.sha256(built.read_bytes()).hexdigest()[:16], "",
               "| What the job asks, in its order | Where the resume shows it | The line |", "|---|---|---|",
               *(f"| {n.replace('|', '/')} | {('PARTLY (' + half.replace('|', '/') + '): ' if w and half else '') + (', '.join(w) or 'NOT HELD')}"
                 f" | {html.unescape(t).replace('|', '/')} |" for n, w, t, half in needs), "",
               "| Part | Approved wording | Wording for this job | From | New words and what they restate |",
               "|---|---|---|---|---|"]
        cell = lambda t: html.unescape(t).replace("|", "/")
        out += [f"| {w} | {cell(o)} | {cell(t)} | {', '.join(s)} | "
                + "; ".join(f"{a} = {b}" for a, b in m.items()).replace("|", "/") + " |" for w, o, t, s, m in changes]
        review.parent.mkdir(parents=True, exist_ok=True)
        review.write_text("\n".join(out) + "\n", encoding="utf8")
        print("\n".join(out[2:out.index("| What the job asks, in its order | Where the resume shows it | The line |") - 1]))
        if flags or stuffed:
            print("\n".join(f"{k}: {why}: {t[:120]}" for k, why, t in flags))
            sys.exit(f"Hold: {len(flags)} claim flags; repeated too often: {', '.join(stuffed) or 'none'}. No PDF written.")
        pdf.parent.mkdir(parents=True, exist_ok=True)
        if pdf.exists():  # an earlier build may be what an employer already has
            (pdf.parent / "old").mkdir(exist_ok=True)
            shutil.move(pdf, pdf.parent / "old" / f"{datetime.now():%Y-%m-%d_%H%M%S}.pdf")
        shutil.copyfile(built, pdf)
    print(f"2 pages: {pdf.relative_to(ROOT)}\nRead before use: {review.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
