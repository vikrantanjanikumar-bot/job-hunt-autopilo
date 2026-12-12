"""Quick check of one job before reading it in full or applying.

    python -I tools\\jd_check.py "<employer>" "<title>" [jd.txt | -]

Prints:
  - the tracker row it probably repeats (same employer + similar title, e.g. a repost
    under a new LinkedIn ID), from tools\\tracker_index.csv;
  - hard-requirement flags found in the description (PMP mandatory, a degree discipline
    the candidate does not hold, a domain he has 0 years in). A flag is not an automatic
    skip: the candidate may override it (confirmed in the session). It means
    "state the truth on the form and note the gap in the tracker".

hard_flags() is also used by discover.py to add a "flags" column to the shortlist.
"""
import re
import sys
from pathlib import Path

# (label, pattern). Patterns are matched case-insensitively on the description.
HARD = [
    ("PMP mandatory", r"(pmp|prince2)[^.\n]{0,60}(mandatory|must|required|essential)"
                      r"|(mandatory|must have|required)[^.\n]{0,40}(pmp|prince2)"),
    ("Civil degree", r"(b\.?\s?e\.?|b\.?\s?tech|bachelor'?s?|degree)[^.\n]{0,40}\bcivil\b"
                     r"(?![^.\n]{0,40}(mechanical|electrical|industrial|related|equivalent))"),
    ("Electrical degree", r"(b\.?\s?e\.?|b\.?\s?tech|bachelor'?s?|degree)[^.\n]{0,25}\belectrical\b"
                          r"(?![^.\n]{0,60}(mechanical|related|equivalent|engineering,|or other))"),
    ("Architecture/interior degree", r"degree in (architecture|interior)"),
    ("Chemical degree", r"(degree|diploma)[^.\n]{0,15}\(?chemical\)?(?![^.\n]{0,40}(mechanical|related))"),
    ("Full-time degree", r"full[- ]time (b\.?e|b\.?tech|degree|graduat)"),
    ("Wind experience", r"\d+\+?\s*years?[^.\n]{0,60}\bwind\b"),
    ("Primavera P6 years", r"\d+\+?\s*years?[^.\n]{0,40}(primavera|\bp6\b)"),
    ("CRO/CDMO background", r"\b(cro|cdmo)\b"),
    ("High-rise/real estate", r"high[- ]rise|real estate"),
]


def hard_flags(text):
    t = (text or "").lower()
    flags = [label for label, pat in HARD if re.search(pat, t)]
    # A proficiency requirement need not specify a number of years. Keep optional
    # skills and explicit MS Project alternatives out of this additional warning.
    for clause in re.split(r"[.;\n]", t):
        if not re.search(r"\b(?:primavera(?:\s+p6)?|p6)\b", clause):
            continue
        if re.search(r"\b(?:preferred|desirable|optional|advantage)\b|not required", clause):
            continue
        if re.search(r"\bor\s+(?:ms\s+project|microsoft\s+project)\b", clause):
            continue
        if re.search(r"\b(?:mandatory|required|essential|must|proficien(?:t|cy)|expert(?:ise)?)\b", clause):
            if "Primavera P6 years" not in flags:
                flags.append("Primavera P6 proficiency")
            break
    return flags


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    employer, title = sys.argv[1], sys.argv[2]
    text = ""
    if len(sys.argv) > 3:
        src = sys.argv[3]
        text = sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from discover import load_tracker, in_tracker  # noqa: E402
    job = in_tracker(employer, title, load_tracker())
    print(f"tracker: {'probably repeats ' + job if job else 'no matching row'}")
    if text:
        flags = hard_flags(text)
        print("flags: " + (", ".join(flags) if flags else "none"))
    return 0


def self_test():
    cases = {
        "PMP Certification is mandatory.": ["PMP mandatory"],
        "PMP®, PRINCE2®, or equivalent certification (mandatory).": ["PMP mandatory"],
        "PMP or equivalent certification desirable.": [],
        "Bachelor's degree in Civil engineering.": ["Civil degree"],
        "Bachelor's degree in Mechanical, Electrical, Chemical, Civil, Industrial Engineering or a related discipline.": [],
        "You hold a degree in BTech /MTech in Electrical.": ["Electrical degree"],
        "Degree / Diploma (Chemical)": ["Chemical degree"],
        "15+ years in high-rise residential": ["High-rise/real estate"],
    }
    for text, want in cases.items():
        got = hard_flags(text)
        assert got == want, (text, got)
    print(f"self-test passed ({len(cases)} cases)")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        sys.exit(main())
