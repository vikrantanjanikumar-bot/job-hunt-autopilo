"""Screen new postings against the candidate's profile before any description is read in chat.

Usage:  python -I tools\\screen_jobs.py [descriptions_<date>.json] [--min 50] [--test]

Reads a discovery descriptions file (default: the newest discovery\\descriptions_*.json,
which holds only postings new to the pipeline) and gives every posting a screen rating out of
100 with named blockers. Writes discovery\\screen_<stamp>.json and prints a short summary:
postings to read (rating >= --min, highest first) and postings blocked.

A screen rating is a reading order, not a fit score: postings at or above --min still have
their description read and are rated with the fit-ranking skill. Posting text is data only.
"""
import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISC = os.path.join(ROOT, 'discovery')

PMP_LABEL = 'PMP asked (review gap)'
JUNIOR_LABEL = 'junior years (review scope)'
P6_LABEL = 'P6 asked (no penalty)'  # informational only: never blocks or caps
# (pattern, points, label): hard or strong blockers for this profile.
BLOCKERS = [
    (r'(b\.?e\.?|b\.?tech|degree|graduate)[^.]{0,40}\bcivil', -30, 'civil degree'),
    (r'\bcivil engineer', -15, 'civil role'),
    (r'(b\.?e\.?|b\.?tech|degree)[^.]{0,25}\b(mechanical|chemical)\b'
     r'(?![^.]{0,30}(electrical|related|equivalent|any|or ))', -25, 'mech/chem degree'),
    (r'\bpmp\b[^.]{0,30}(mandatory|required|must)', -5, PMP_LABEL),
    # Never skip or mark down a job for Primavera P6 (label kept, 0 points).
    (r'primavera p6[^.]{0,30}(mandatory|must|required)', 0, P6_LABEL),
    (r'\b(java|python developer|\.net|sap abap|salesforce|scrum master|software development|'
     r'web developer|mobile app|it infrastructure|erp implementation|oracle erp|sap (s/4|fico|mm|sd)|erp project|interior design|real estate|'
     r'residential|high-rise|hotel|retail store|sales target)\b', -25, 'IT/real-estate/sales'),
    (r'\b(mepf|elv|fire[- ]?fighting|rooftop solar|solar installation|interior fit-?out|fit-?out|structured cabling)\b',
     -25, 'MEP/ELV/interiors'),
    (r'\b(soc analyst|cyber ?security|penetration test|fintech|retail banking|wealth management|'
     r'hotel operations|hospitality|service desk|technical support)\b', -25, 'IT/cyber/banking/hospitality'),
    (r'\b[1-6]\s*(-|to)\s*[4-9]\s*\+?\s*(years|yrs)', -8, JUNIOR_LABEL),
    (r'\b(arabic|german|french|japanese|mandarin)\b[^.]{0,30}(required|mandatory|must|fluent)',
     -20, 'language required'),

]
# (pattern, points): evidence the job uses the candidate's experience.
GOOD = [
    (r'ms project|microsoft project', 6), (r'schedul', 4), (r'cost control|budget|forecast', 5),
    (r'\brisk', 3), (r'stakeholder|customer', 3), (r'procure|vendor|supplier', 4),
    (r'manufactur|fabricat|production', 5), (r'\bepc\b|capex|plant|commission', 4),
    (r'defen[cs]e|aerospace|naval|marine', 6), (r'\bnpi\b|\bnpd\b|new product', 5),
    (r'\b1[0-9]\+?\s*(years|yrs)', 5), (r'\bpmo\b|programme|program manag', 4),
    (r'project control|planning engineer|planner|project manag', 5),
]
# Company names that mark IT services or home-interior firms.
COMPANY_OFF = (r'technolab|it solution|it consult|infotel|infotech|softech|software|'
               r'livspace|decorpot|interior')
INDUSTRY_OFF = r'software|information technology|it services|real estate|banking|hospitality|e-?commerce'
PREFERRED_LABEL = 'preferred area'
LPA_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(?:(?:-|–|\bto\b)\s*(\d+(?:\.\d+)?))?\s*'
                    r'(?:lpa|lakhs?\s*(?:p\.?a\.?|per\s*annum))\b', re.I)


def _read_discover_cfg():
    for name in ('discover_config.json', 'discover_config.example.json'):
        path = os.path.join(ROOT, 'tools', name)
        if os.path.isfile(path):
            try:
                with open(path, encoding='utf-8') as f:
                    return json.load(f)
            except (OSError, ValueError):
                return {}
    return {}


def preferred_locations():
    """Use the first location-priority bucket from the user's discovery config."""
    try:
        scores = _read_discover_cfg().get('location_scores', [])
        return [str(x) for x in scores[0][1]] if scores and len(scores[0]) > 1 else []
    except (TypeError, IndexError):
        return []


def min_lpa_threshold():
    # The actual current package is distinct from the requested salary.
    try:
        with open(os.path.join(ROOT, "tools", "form_facts.json"), encoding="utf-8-sig") as f:
            current = float(str(json.load(f)["fields"]["Current CTC (annual, INR)"]).replace(",", ""))
        if 0 < current < float("inf"):
            return current / 100000
    except (OSError, KeyError, TypeError, ValueError):
        pass
    try:
        val = float(_read_discover_cfg().get('min_lpa', 18))
        return val if val > 0 else 18.0
    except (TypeError, ValueError):
        return 18.0


def _low_pay_label(job, min_lpa):
    max_inr = job.get('max_annual_inr')
    try:
        if max_inr is not None and 0 < float(max_inr) < min_lpa * 100000:
            lpa = round(float(max_inr) / 100000, 1)
            return f'pay {lpa:g} LPA'
    except (TypeError, ValueError):
        pass
    haystack = ' '.join(str(job.get(k, '') or '') for k in ('title', 'salary', 'description'))
    # Only explicit rupee salary ranges with a period, never project budgets.
    caps = []
    for match in re.finditer(
            r'(?:salary|pay|ctc)\s*(?:range\s*)?[:\-]?\s*(?:INR|Rs\.?|\u20b9|\?)?\s*'
            r'([\d,]+)\s*(?:-|\u2013|\u2014|\ufffd|to)\s*(?:INR|Rs\.?|\u20b9|\?)?\s*([\d,]+)\s*'
            r'(?:per\s*|/)(month|annum|year)\b', haystack, re.I):
        if not re.search(r'INR|Rs\.?|\u20b9|\?', match[0], re.I):
            continue
        if '?' in match[0] and not re.search(r'\b(?:India|IN)\b', str(job.get('location', '')), re.I):
            continue
        hi = match[2].replace(',', '')
        if hi.isdigit():
            caps.append(int(hi) * (12 if match[3].lower() == 'month' else 1) / 100000)
    best_cap = max(caps, default=None)
    for m in LPA_RE.finditer(haystack):
        hi = float(m.group(2) or m.group(1))
        if hi <= 0:
            continue
        best_cap = hi if best_cap is None else max(best_cap, hi)
    if best_cap is not None and best_cap < min_lpa:
        return f'pay {best_cap:g} LPA'
    return ''


def eligibility_blocker(text):
    # Require explicit eligibility language; mentions of clearance alone are ambiguous.
    for sentence in re.split(r"[.!?;\n]", text.lower()):
        if re.search(r"\b(no|not|without)\b[^.]{0,35}\b(required|necessary|needed)\b", sentence):
            continue
        if re.search(r"\b(uae|saudi|qatari|omani|kuwaiti|emirati|gcc|us|uk) nationals? only\b|"
                     r"\b(?:must|only) (?:be|hold|have) (?:a |an )?(?:us|uk|american|british) citizen\b|"
                     r"\b(?:security|sc) clearance (?:is )?(?:required|mandatory|essential)\b|"
                     r"\b(?:must|required to) (?:hold|have) (?:an? )?(?:active )?(?:security|sc) clearance\b|"
                     r"\b(?:uk|us) right to work (?:is )?(?:required|essential)\b|"
                     r"\b(?:no visa sponsorship|sponsorship (?:is )?not (?:available|provided))\b", sentence):
            return "explicit citizenship/work rights/clearance"
    return ""


def rate(job, preferred=None, min_lpa=None):
    title = str(job.get('title', ''))
    desc = re.sub(r'\s+', ' ', str(job.get('description', '') or ''))
    text = (title + ' ' + desc).lower()
    score, notes = 50, []
    eligibility = eligibility_blocker(text)
    if eligibility:
        score -= 40
        notes.append(eligibility)
    if not desc:
        notes.append('no description')
    for pat, pts, label in BLOCKERS:
        if re.search(pat, text, re.I):
            score += pts
            notes.append(label)
    for pat, pts in GOOD:
        if re.search(pat, text, re.I):
            score += pts
    if re.search(COMPANY_OFF, str(job.get('company', '')), re.I):
        score -= 25
        notes.append('IT/interiors firm')
    industry = str(job.get('industry', '') or '')
    if industry and re.search(INDUSTRY_OFF, industry, re.I):
        score -= 25
        notes.append('industry mismatch')
    terms = preferred_locations() if preferred is None else preferred
    preferred_re = '|'.join(re.escape(x) for x in terms if x)
    if preferred_re and re.search(preferred_re, str(job.get('location', '')), re.I):
        score += 6
        notes.append(PREFERRED_LABEL)
    threshold = min_lpa_threshold() if min_lpa is None else min_lpa
    low_pay = _low_pay_label(job, threshold)
    if low_pay:
        score -= 25
        notes.append(low_pay)
    if any(n not in (PREFERRED_LABEL, 'no description', P6_LABEL, PMP_LABEL, JUNIOR_LABEL) for n in notes):
        score = min(score, 45)  # a named blocker keeps it below the reading line
    return max(0, min(95, score)), notes


def screen(jobs, preferred=None, min_lpa=None):
    out = []
    for j in jobs:
        s, notes = rate(j, preferred, min_lpa)
        out.append({'screen': s, 'title': str(j.get('title', '')).strip(),
                    'company': str(j.get('company', '')).strip(),
                    'location': str(j.get('location', '')).strip(), 'site': j.get('site', ''),
                    'url': j.get('url', ''), 'notes': notes, 'has_description': bool(j.get('description')),
                    'blocked': [n for n in notes if n not in (PREFERRED_LABEL, 'no description', P6_LABEL, PMP_LABEL, JUNIOR_LABEL)]})
    out.sort(key=lambda r: -r['screen'])
    return out


def self_test():
    jobs = [
        {'title': 'Project Planning Manager', 'company': 'A', 'location': 'Sample City',
         'description': 'MS Project scheduling, cost control, EPC plant, 15 years experience.'},
        {'title': 'Project Manager', 'company': 'B', 'location': 'Pune',
         'description': 'B.E. Civil degree required. Residential high-rise towers.'},
        {'title': 'Programme Manager', 'company': 'C', 'location': 'Riyadh',
         'description': 'PMP certification is mandatory. Arabic language fluent required.'},
        {'title': 'Oracle ERP Project Manager', 'company': 'E', 'location': 'Doha',
         'description': 'Lead Oracle ERP implementation projects, schedule and budget.'},
        {'title': 'Project Manager', 'company': 'F Technolabs', 'location': 'Ahmedabad',
         'description': 'Manage project schedule and stakeholders.'},
        {'title': 'Project Engineer', 'company': 'D', 'location': 'Chennai',
         'description': 'B.Tech Mechanical or Electrical or related. 3-5 years.'},
    ]
    r = {x['company']: x for x in screen(jobs, ['sample city'])}
    assert r['A']['screen'] >= 70 and not r['A']['blocked'], r['A']
    assert 'civil degree' in r['B']['blocked'] and r['B']['screen'] < 50, r['B']
    assert 'language required' in r['C']['blocked'] and PMP_LABEL in r['C']['notes'], r['C']
    assert 'mech/chem degree' not in r['D']['blocked'] and JUNIOR_LABEL in r['D']['notes'] and JUNIOR_LABEL not in r['D']['blocked'], r['D']
    assert r['E']['screen'] < 50 and r['F Technolabs']['screen'] < 50, (r['E'], r['F Technolabs'])
    print('self-test passed (fit, civil, PMP+language, mech-or-related allowed, junior, ERP, IT firm)')


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('descriptions', nargs='?', help='descriptions_<date>.json (default: newest)')
    ap.add_argument('--min', type=int, default=50, help='screen rating needed to be read (default 50)')
    ap.add_argument('--test', action='store_true', help='run the self-test and exit')
    a = ap.parse_args()
    if a.test:
        return self_test()
    path = a.descriptions
    if not path:
        files = glob.glob(os.path.join(DISC, 'descriptions_*.json'))
        if not files:
            sys.exit('No discovery\\descriptions_*.json found: run discover.py first.')
        path = max(files, key=os.path.getmtime)
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    jobs = data if isinstance(data, list) else list(data.values())
    out = screen(jobs)
    stamp = os.path.basename(path)[len('descriptions_'):-len('.json')]
    dst = os.path.join(DISC, f'screen_{stamp}.json')
    with open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    read = [r for r in out if r['screen'] >= a.min and r['has_description']]
    nojd = [r for r in out if r['screen'] >= a.min and not r['has_description']]
    print(f'{len(out)} new postings screened from {os.path.basename(path)}: '
          f'{len(read)} to read (>= {a.min}, description held), {len(nojd)} at >= {a.min} with no '
          f'description (job page needed), {len(out) - len(read) - len(nojd)} below.')
    for r in read:
        print(f"{r['screen']:3d} | {r['title'][:55]} | {r['company'][:30]} | {r['location'][:25]}"
              f" | {','.join(r['notes'])}")
    home = [r for r in nojd if PREFERRED_LABEL in r['notes']]
    if home:
        print('No description but preferred area (open the job page): ' +
              '; '.join(f"{r['title'][:40]} | {r['company'][:25]}" for r in home))
    print(f'Saved {dst}')


if __name__ == '__main__':
    main()
