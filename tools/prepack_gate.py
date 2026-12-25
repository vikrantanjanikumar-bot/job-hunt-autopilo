"""Pre-pack decision from verified job evidence. Does not fetch or submit applications.

Input JSON: live (true/false/null), duplicate (true/false/null),
mandatory_blockers (list of confirmed conflicts), pay_upper_lpa (number/null).
The pay floor comes from "pay_floor_lpa" in the input, else in tools/discover_config.json.
experience_asked (text such as "4-7 years", or null when the posting states none), title, location.
Unknown pay is allowed. Unknown live/duplicate evidence requires review.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_jobs  # noqa: E402

P6 = re.compile(r"\b(?:oracle\s+)?(?:primavera(?:\s+p6)?|p6)\b", re.I)
P6_FILLER = set("""a an and are as at certificate certification certified experience expert expertise
hands in is knowledge mandatory minimum must have of on or proficiency proficient required requirement
skill skills software strong the tool user using with working year years yrs""".split())


def configured_floor():
    try:
        path = Path(__file__).with_name("discover_config.json")
        return json.loads(path.read_text(encoding="utf-8-sig")).get("pay_floor_lpa")
    except (OSError, ValueError):
        return None


def evaluate(job):
    if not isinstance(job, dict):
        raise ValueError("Expected a job object")
    for key in ("live", "duplicate"):
        if job.get(key) is not None and type(job[key]) is not bool:
            raise ValueError(key + " must be true, false or null")
    blockers = job.get("mandatory_blockers", [])
    if not isinstance(blockers, list) or any(not isinstance(x, str) for x in blockers):
        raise ValueError("mandatory_blockers must be a list of confirmed conflicts")
    pay = job.get("pay_upper_lpa")
    if pay is not None and (type(pay) not in (int, float) or not math.isfinite(pay) or pay < 0):
        raise ValueError("pay_upper_lpa must be a nonnegative number or null")
    # P6 is always informational under the candidate's standing rule.
    # An entry that names P6 *and* something else (e.g. PMP) goes to review, never silently dropped.
    mixed = [x for x in blockers if P6.search(x) and set(re.findall(r"[a-z]+", P6.sub(" ", x).lower())) - P6_FILLER]
    blockers = [x for x in blockers if x.strip() and not P6.search(x)]
    reasons = []
    if job.get("live") is False:
        reasons.append("posting closed")
    if job.get("duplicate") is True:
        reasons.append("duplicate confirmed")
    floor = job.get("pay_floor_lpa", configured_floor())
    if pay is not None and floor is not None and pay < floor:
        reasons.append("shown pay ceiling below the floor")
    kind = said = ""
    if job.get("experience_asked"):
        if not isinstance(job["experience_asked"], str):
            raise ValueError("experience_asked must be text or null")
        kind, said = screen_jobs.level({"title": job.get("title"), "location": job.get("location"),
                                        "description": job["experience_asked"] + " experience"})
    if kind == "junior":
        reasons.append("junior: " + said)
    reasons.extend(blockers)
    if reasons:
        return {"decision": "skip", "reasons": reasons}
    missing = ["split mixed requirement: " + x for x in mixed]
    if pay is not None and floor is None:
        missing.append("set pay_floor_lpa")
    if job.get("live") is None:
        missing.append("verify live posting")
    if job.get("duplicate") is None:
        missing.append("verify duplicate identity")
    if "mandatory_blockers" not in job:
        missing.append("review mandatory requirements")
    if "experience_asked" not in job:
        missing.append("record the experience asked (experience_asked)")
    if kind == "check":
        missing.append("low experience for a manager title, " + said + ": check level and pay")
    if missing:
        return {"decision": "review", "reasons": missing}
    return {"decision": "ready", "reasons": []}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", help="JSON file or - for stdin")
    a = p.parse_args()
    try:
        raw = sys.stdin.read() if a.input == "-" else Path(a.input).read_text(encoding="utf-8-sig")
        print(json.dumps(evaluate(json.loads(raw)), ensure_ascii=False))
    except (ValueError, OSError) as exc:
        p.exit(2, str(exc) + "\n")

if __name__ == "__main__":
    main()
