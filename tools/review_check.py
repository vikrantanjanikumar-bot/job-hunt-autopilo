"""Compare the text of a form's review page with the job's answer sheet, locally.

Usage:
    python -I tools/review_check.py <JobID> <review_page_text.txt>

Reads discovery/answers/<JobID>.json (written by answer_sheet.py). Prints one line per
expected value (OK / MISSING), every forbidden string found, and the lines that contain
words a person must look at (claims the candidate does not hold, importer-made employers).
Exit code 0 = PASS, 1 = FAIL. A PASS still needs the "LOOK" lines read by the reviewer.
"""
import json
import os
import re
import sys
import unicodedata
import argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def norm(s):
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace('&amp;', '&')
    return re.sub(r'\s+', ' ', s)


def degree_errors(raw, policy):
    """Check labelled bachelor fields only. A separate diploma must stay separate."""
    if not policy:
        return []
    bachelor = False
    errors = []
    lines = [norm(line).strip() for line in raw.splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if re.search(r"\b(diploma|associate degree|education \d+)\b", line):
            bachelor = False
        if re.search(r"\b(b\.?\s*tech|bachelor(?:'s)?|b\.?\s*e\.)\b", line):
            bachelor = True
        if not bachelor:
            continue
        field = re.search(r"\b(field of study|major|specialization|branch)\s*[:\-]?\s*(.*)", line)
        value = (field[2] or (lines[i+1] if i+1 < len(lines) else "")) if field else line
        if (field or re.search(r"\b(b\.?\s*tech|bachelor|degree)\b", line)) and any(
                norm(bad) in value for bad in policy.get("reject", [])):
            errors.append("Conflicting bachelor field: " + value)
        elif field:
            allowed = [policy["field"], *policy.get("categories", [])]
            if value in [norm(x) for x in allowed]:
                continue
            if value == norm(policy.get("other", "Other")) and any(
                    norm(policy["field"]) in x for x in lines[i+1:i+4]):
                continue
            errors.append("Verify bachelor field: " + value)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', help='Job ID whose saved answer sheet should be checked')
    parser.add_argument('review_page_text', help='Text copied from the portal review page')
    args = parser.parse_args()
    job, path = args.job, args.review_page_text
    with open(os.path.join(ROOT, 'discovery', 'answers', job + '.json'), encoding='utf-8') as fh:
        sheet = json.load(fh)
    with open(path, encoding='utf-8', errors='replace') as fh:
        raw = fh.read()
    text = norm(raw)
    digits = re.sub(r'(?<=\d)[\s().-]+(?=\d)', '', text)  # joins digit groups split by spaces or dashes

    fail = 0
    print('Review check %s - %s, %s (%d characters of page text)'
          % (job, sheet['employer'], sheet['role'], len(raw)))
    if len(raw) < 500:
        print('FAIL: page text is too short to be a review page.')
        sys.exit(1)
    for label, values in sheet['expect'].items():
        hit = next((v for v in values if norm(v) in text or norm(v) in digits), None)
        if hit:
            print('OK       %-18s %s' % (label, hit))
        else:
            fail += 1
            print('MISSING  %-18s expected one of: %s' % (label, ' | '.join(values)))
    for error in degree_errors(raw, sheet.get("degree_policy")):
        print("HOLD: " + error)
        fail += 1
    for bad in sheet['forbid']:
        if norm(bad) in text:
            fail += 1
            print('FORBIDDEN found: ' + bad)
    lines = [re.sub(r'\s+', ' ', l).strip() for l in raw.splitlines()]
    for word in sheet['look']:
        pat = re.compile(r'(?<![a-z0-9])' + re.escape(word.lower()) + r'(?![a-z0-9])')
        for i, l in enumerate(lines):
            if pat.search(norm(l)):
                nxt = lines[i + 1] if i + 1 < len(lines) else ''
                print(('LOOK     %s: %s | %s' % (word, l[:140], nxt[:60]))
                      .encode('ascii', 'replace').decode())
    print('RESULT: ' + ('FAIL - %d item(s) to fix' % fail if fail
                        else 'PASS on fixed fields - read the LOOK lines and screening answers'))
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    main()
