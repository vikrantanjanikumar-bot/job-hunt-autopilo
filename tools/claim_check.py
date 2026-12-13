"""Check a tailored résumé and cover letter against the approved wording and facts (stage 5).

    python -I tools/claim_check.py --resume uploads/<file>.pdf [--letter uploads/<letter>.pdf] --name <JobID>
    python -I tools/claim_check.py --test

The document-reviewer runs this first and then reads only what it flags. Idea from
ai-job-search's drafter-reviewer step (MIT, Mads Lorentzen), written fresh for this repo's
"reorder approved wording only" rule.

Checks:
1. Text layer: the PDF has extractable text and the candidate's name in it (an applicant
   system that cannot read the PDF ranks it as empty).
2. Résumé lines: every sentence of six words or more must come from the approved wording in
   tools/resume_content.json (exact after normalising, or a near-identical match). Anything
   else is new wording, which needs the candidate's approval.
3. Numbers: every number in the résumé or letter (years, counts, percentages, grades) must
   appear somewhere in the approved wording or tools/form_facts.json.
4. Things not held: any sentence naming a certificate, tool or degree the candidate does not
   hold ("not_held" in form_facts.json, or --not-held) is flagged unless it says so plainly
   ("not", "no", "basic", "learning").
5. Hidden text: white or tiny text cannot be seen in a text layer, so a résumé whose text layer
   holds job-description words that the approved wording does not is flagged by check 2 too.

Output: discovery/review/<name>_claims.md. Exit 1 when anything is flagged.
"""
import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "discovery" / "review"
NUMBER = re.compile(r"(?<![A-Za-z])\d[\d,]*(?:\.\d+)?\+?%?")


def norm(text):
    text = text.replace("–", "-").replace("—", "-").replace("’", "'")
    text = re.sub(r"[^a-z0-9%+.,'&/ -]+", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip(" .,;")


def pdf_text(path):
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8")
    try:
        from pypdf import PdfReader  # optional
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        return subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True,
                              text=True, check=False).stdout
    sys.exit("No PDF text extractor: pip install pypdf, or install poppler (pdftotext).")


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if not str(k).startswith("_"):
                yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def sentences(text):
    text = re.sub(r"-\n(?=[a-z])", "", text)            # re-join hyphenated line breaks
    text = re.sub(r"[ \t]*\n[ \t]*(?=[a-z(])", " ", text)  # re-join wrapped lines
    parts = re.split(r"(?<=[.;:!?])\s+|\n+|\s*[•▪●–-]\s+(?=[A-Z])", text)
    return [p.strip() for p in parts if p and p.strip()]


def approved(sentence, corpus_text, corpus_items):
    s = norm(sentence)
    if not s or s in corpus_text:
        return True
    return any(difflib.SequenceMatcher(None, s, c).ratio() >= 0.9 for c in corpus_items
               if abs(len(c) - len(s)) <= max(12, len(s) // 5))


def explicitly_not_held(sentence, term):
    """Only accept a denial that syntactically refers to this credential/skill."""
    t = re.escape(term)
    patterns = (
        rf"\b(?:do not|don't|does not|doesn't|did not|never)\s+(?:currently\s+)?"
        rf"(?:hold|have|possess|own|carry)\s+(?:an?\s+)?{t}\b",
        rf"\b(?:no|without)\s+(?:an?\s+)?{t}\b",
        rf"\b(?:not|never)\s+{t}(?:[- ](?:certified|qualified|licensed|held))?\b",
        rf"\b{t}\s+(?:is|are)\s+not\s+(?:held|owned|possessed|my\s+certification)\b",
        rf"\b(?:basic|learning|currently learning|working towards|working toward)\s+(?:an?\s+)?{t}\b",
        rf"\b{t}\s*\(\s*not held\s*\)",
    )
    return any(re.search(p, sentence, re.I) for p in patterns)


def check(resume_text, letter_text, content, facts, not_held, name=""):
    corpus_items = [norm(s) for s in strings(content)]
    corpus_items += [norm(p) for s in strings(content) for p in sentences(s)]
    corpus_text = " | ".join(corpus_items)
    fact_text = " | ".join(norm(s) for s in strings(facts))
    known_numbers = set(NUMBER.findall(corpus_text + " " + fact_text))
    known_numbers |= {n.rstrip("+%") for n in known_numbers}
    flags = []

    if len(resume_text.strip()) < 400:
        flags.append(("text layer", "résumé PDF has almost no extractable text", ""))
    if name and norm(name) not in norm(resume_text):
        flags.append(("text layer", f"name '{name}' not found in the résumé text layer", ""))

    for s in sentences(resume_text):
        if len(s.split()) >= 6 and not approved(s, corpus_text, corpus_items):
            flags.append(("new wording", "résumé sentence not in the approved wording", s))

    # A standalone date in the generated letter header is not a career claim.
    # Never add date numbers to the approved corpus for the rest of the letter.
    from datetime import datetime
    lines = letter_text.splitlines()
    header = [i for i, line in enumerate(lines) if line.strip()][:3]
    for i in header:
        line = lines[i].strip()
        if not re.fullmatch(r"\d{1,2} [A-Za-z]+ \d{4}", line):
            continue
        try:
            datetime.strptime(line, "%d %B %Y")
        except ValueError:
            continue
        lines[i] = ""
        break
    letter_text = "\n".join(lines)
    for label, text in (("résumé", resume_text), ("letter", letter_text)):
        for s in sentences(text):
            for n in NUMBER.findall(s):
                if n not in known_numbers and n.rstrip("+%") not in known_numbers:
                    flags.append(("number", f"{label}: {n} is not in the approved wording or facts", s))
            for term in not_held:
                if (re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", s, re.I)
                        and not explicitly_not_held(s, term)):
                    flags.append(("not held", f"{label}: names '{term}' without saying it is not held", s))
    seen, unique = set(), []
    for f in flags:
        if f not in seen:
            seen.add(f)
            unique.append(f)
    return unique


def write(flags, path, resume, letter):
    lines = [f"# Claim check: {path.stem.replace('_claims', '')}", "",
             f"Résumé: {resume}" + (f"  \nLetter: {letter}" if letter else ""), "",
             "PASS - nothing flagged." if not flags else f"{len(flags)} flagged. Fix or get the candidate's approval for each:", ""]
    if flags:
        lines += ["| Check | Finding | Text |", "|---|---|---|"]
        lines += [f"| {k} | {why} | {txt[:200].replace('|', '/')} |" for k, why, txt in flags]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def self_test():
    content = {"name": "Asha Rao", "headline": "Project Controls and Planning | 16 years",
               "programmes": [{"bullets": ["Controlled 1,500+ spare items through inspection, dispatch and ERP invoicing.",
                                           "Built daily shop-floor production schedules for 80+ suppliers."]}],
               "tools": "MS Project, Power BI"}
    facts = {"fields": {"Notice period": "90 days"}, "not_held": ["PMP", "Primavera P6"]}
    resume = ("Asha Rao\nProject Controls and Planning | 16 years\n"
              "Controlled 1,500+ spare items through inspection, dispatch and ERP invoicing.\n"
              "Built daily shop-floor production schedules for 80+ suppliers.\n") * 4
    assert check(resume, "", content, facts, facts["not_held"], "Asha Rao") == []
    bad = resume.replace("80+ suppliers", "120 suppliers") + "\nCertified PMP with hands-on Primavera P6 scheduling expertise.\n"
    kinds = {f[0] for f in check(bad, "I hold a PMP and led 25 projects.", content, facts, facts["not_held"], "Asha Rao")}
    assert {"new wording", "number", "not held"} <= kinds, kinds
    ok_letter = "I do not hold PMP; my scheduling is in MS Project, over 16 years."
    assert not [f for f in check(resume, ok_letter, content, facts, facts["not_held"])
                if f[0] in ("number", "not held") and "letter" in f[1]]
    separated_negation = "PMP is not required, but I am PMP certified."
    assert any(f[0] == "not held" and "PMP certified" in f[2]
               for f in check(resume, separated_negation, content, facts, facts["not_held"]))
    one_digit = "I managed 7 projects."
    assert any(f[0] == "number" and "7" in f[1]
               for f in check(resume, one_digit, content, facts, [], "Asha Rao"))
    assert check("x", "", content, facts, [], "Asha Rao")[0][0] == "text layer"
    print("self-test passed (approved text, new wording, unknown number, not-held claim, honest negation, empty PDF)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume")
    ap.add_argument("--letter", default="")
    ap.add_argument("--name", default="", help="Job ID and employer, for the report file name")
    ap.add_argument("--content", default=str(TOOLS / "resume_content.json"))
    ap.add_argument("--facts", default=str(TOOLS / "form_facts.json"))
    ap.add_argument("--not-held", default="", help="comma-separated, added to facts 'not_held'")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        return self_test()
    if not args.resume:
        ap.error("--resume is required")
    content = json.loads(Path(args.content).read_text(encoding="utf-8"))
    facts = json.loads(Path(args.facts).read_text(encoding="utf-8")) if Path(args.facts).exists() else {}
    not_held = list(facts.get("not_held", [])) + [t.strip() for t in args.not_held.split(",") if t.strip()]
    flags = check(pdf_text(args.resume), pdf_text(args.letter) if args.letter else "", content, facts,
                  not_held, content.get("name", ""))
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", args.name or Path(args.resume).stem)
    path = OUT / f"{name}_claims.md"
    write(flags, path, args.resume, args.letter)
    print(("PASS" if not flags else f"{len(flags)} flagged") + f" - {path.relative_to(ROOT)}")
    sys.exit(1 if flags else 0)


if __name__ == "__main__":
    main()
