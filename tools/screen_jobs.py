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
INTERN_LABEL = 'intern/trainee'
INTERN_RE = re.compile(r'\b(?:intern|internship|co-?op|apprentice|student\s+worker|working\s+student)\b', re.I)
GUJARAT_RE = re.compile(r'(?:home_city|home_state)', re.I)
GULF_RE = re.compile(
    r'\b(?:uae|united arab emirates|dubai|abu dhabi|sharjah|qatar|doha|saudi|'
    r'riyadh|jeddah|dammam|neom|oman|muscat|kuwait|bahrain)\b', re.I
)
INDIA_RE = re.compile(
    r'\b(?:india|bengaluru|bangalore|pune|mumbai|navi mumbai|thane|hyderabad|chennai|'
    r'coimbatore|noida|delhi|gurugram|gurgaon|kolkata|jaipur|raipur|odisha|assam|'
    r'chhattisgarh|madhya pradesh|uttarakhand|andhra|haryana|tamil nadu|karnataka|'
    r'maharashtra|telangana|jharkhand|bihar|kerala|west bengal|uttar pradesh|'
    r'raigarh|korba|anuppur|roorkee|faridabad|singrauli|dhubri|bhiwani|thiruvarur|'
    r'mahendragarh|kalamb)\b|,\s*in\b', re.I
)


def region_tier(location):
    """0=Home state, 1=Gulf, 2=Rest of India, 3=Global/unknown."""
    loc = str(location or '')
    if GUJARAT_RE.search(loc):
        return 0
    if GULF_RE.search(loc):
        return 1
    if INDIA_RE.search(loc):
        return 2
    return 3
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


# Experience asked, against a candidate with 16 years. A range that ends at 11 or lower is junior, and so
# is an open "5+ years" of 6 or lower. A manager title gets the benefit of the doubt: a range that starts
# at 7 or more stays in, and an open low minimum is only marked for a look.
RANGE_TOP, OPEN_MIN, MANAGER_LOW = 11, 6, 7
YEARS_RE = re.compile(r'(?<![\d.,])(\d{1,2})\s*(\+)?\s*(?:(?:-|\u2013|\u2014|to)\s*(\d{1,2})\s*(\+)?\s*)?'
                      r'(?:years?|yrs?|\u00e5rs?|jahren?|ans|a\u00f1os|anos|jaar|anni)\b(\s*(?:or more|and above|plus|minimum))?', re.I)
MANAGER_RE = re.compile(r'\b(?:manager|head|director|general manager|dgm|agm|programme? lead)\b', re.I)


def experience_asked(text):
    """[(low, high or None)] for every years figure that is about experience."""
    found = []
    for m in YEARS_RE.finditer(text or ''):
        near = text[max(0, m.start() - 60):m.end() + 60]
        if not re.search(r'experien[cz]|exp\u00e9rience|\bexp\b|erfarenhet|erfaring|erfahrung|ervaring|esperienza',
                         near, re.I):
            continue
        low, high = int(m[1]), int(m[3]) if m[3] else None
        if m[4] or (m[5] and high):  # "7 to 8 years or more", "10-15+ years"
            high = None
        if low <= 30 and (high is None or low <= high <= 40):
            found.append((low, high))
    return found


def level(job):
    """('junior' | 'check' | '', what the posting asks). Junior jobs are not worth an application."""
    asked = experience_asked(str(job.get('description') or ''))
    if not asked:  # Naukri writes the range in the address
        m = re.search(r'-(\d{1,2})-to-(\d{1,2})-years', str(job.get('url') or ''))
        asked = [(int(m[1]), int(m[2]))] if m else []
    if not asked:
        return '', ''
    manager = bool(MANAGER_RE.search(str(job.get('title') or '')))
    top = max((h for _, h in asked if h is not None), default=0)
    open_min = max((l for l, h in asked if h is None), default=0)
    if top > RANGE_TOP or open_min > OPEN_MIN:
        return '', ''
    if top:
        low = max(l for l, h in asked if h == top)
        said = f'asks {low}-{top} years'
        return ('', said) if manager and low >= MANAGER_LOW else ('junior', said)
    said = f'asks {open_min}+ years'
    if region_tier(str(job.get('location') or '')) > 2:  # overseas postings often state a low open minimum
        return ('', said) if manager else ('check', said)
    return ('check' if manager else 'junior'), said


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


# Wording that rules out a candidate who needs a visa. India is left out: edit this for the country the candidate may work in.
_WHERE = r"(?:the )?(?:us|usa|uk|united states|united kingdom|eu|european union|canada|australia|ireland|new zealand)\b"
_NATION = r"(?:us|uk|united states|american|british|australian|canadian|eu)"
RIGHTS_RE = re.compile(
    r"(?<!every qualified candidate )\b(?:authori[sz]ed|eligible|entitled|permitted) to work in " + _WHERE +
    r"|\b(?:must|required to|need to)\b.{0,40}\bright to work\b(?!.{0,25}\bindia\b)"
    r"|\bright to work in " + _WHERE + r".{0,40}\b(?:required|essential|mandatory)\b"
    r"|\b(?:must|only)\b.{0,30}\b" + _NATION + r" (?:citizens?|nationals?)\b"
    r"|\b" + _NATION + r" citizen(?:s|ship)\b.{0,30}\b(?:required|mandatory|only)\b"
    r"|\bsole uk nationals?\b"
    r"|\b(?:unable|cannot|can not|will not|does not|do not|not currently|not able)\b.{0,60}"
    r"\b(?:(?:visa|permit|employment|immigration|work) sponsorship|sponsor (?:visas?|applicants|candidates|work))\b"
    r"|\b(?:unable|cannot|can not)\b.{0,60}\brequire (?:visa )?sponsorship\b"
    r"|\bno (?:visa |employment |work )?sponsorship (?:is |will be )?(?:available|provided|offered|possible)\b"
    r"|\bsponsorship\b.{0,40}\bnot (?:be )?(?:available|provided|offered|possible)\b"
    r"|\bwithout\b.{0,30}\b(?:visa|employer|employment) sponsorship\b")
CLEARANCE_RE = re.compile(r"\b(?:must|required|need) .{0,60}\b(?:sc|dv|secret|security) (?:security )?clearance\b"
                          r"|\bconditional (?:up)?on\b.{0,60}\bsecurity clearance\b")
# BPSS is a basic UK staff check, not a national security clearance.
CLEARANCE_OK = re.compile(r"\bbpss\b|desirable|preferred|advantage|helpful|interested in|background")


def eligibility_blocker(text, location=""):
    """location: a job in India never fails on a clearance line, because the candidate may work there (25 Dec 2026)."""
    in_india = bool(location) and region_tier(location) in (0, 2)
    # Require explicit eligibility language; mentions of clearance alone are ambiguous.
    text = re.sub(r"\bu\.\s?s\.(?:\s?a\.)?", "us ", re.sub(r"\bu\.\s?k\.", "uk ", text.lower()))
    for sentence in re.split(r"[.!?;\n]", re.sub(r"[ \t]+", " ", text)):
        offered = re.search(r"\b(?:we|can|will) (?:can |will )?(?:offer|provide|sponsor)\b.{0,30}(?:visa|sponsor|permit)",
                            sentence) and not re.search(r"\bnot\b|\bunable\b|\bcannot\b", sentence)
        if RIGHTS_RE.search(sentence) and not offered:
            return "explicit citizenship/work rights/clearance"
        if not in_india and CLEARANCE_RE.search(sentence) and not CLEARANCE_OK.search(sentence) and \
                not re.search(r"\b(?:no|not|without)\b", sentence):
            return "explicit citizenship/work rights/clearance"
        if re.search(r"\b(no|not|without)\b[^.]{0,35}\b(required|necessary|needed)\b", sentence):
            continue
        if re.search(r"\b(uae|saudi|qatari|omani|kuwaiti|emirati|gcc|us|uk) nationals? only\b|"
                     r"\b(?:must|only) (?:be|hold|have) (?:a |an )?(?:us|uk|american|british) citizen\b|"
                     r"\b(?:uk|us) right to work (?:is )?(?:required|essential)\b|"
                     r"\b(?:no visa sponsorship|sponsorship (?:is )?not (?:available|provided))\b", sentence) or (
                not in_india and re.search(
                     r"\b(?:security|sc) clearance (?:is )?(?:required|mandatory|essential)\b|"
                     r"\b(?:must|required to) (?:hold|have) (?:an? )?(?:active )?(?:security|sc) clearance\b", sentence)):
            return "explicit citizenship/work rights/clearance"
    return ""


def rate(job, preferred=None, min_lpa=None):
    title = str(job.get('title', ''))
    desc = re.sub(r'\s+', ' ', str(job.get('description', '') or ''))
    text = (title + ' ' + desc).lower()
    score, notes = 50, []
    eligibility = eligibility_blocker(text, str(job.get("location", "")))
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
    kind, said = level(job)
    if kind == 'junior':
        notes.append('junior: ' + said)
    elif kind == 'check' and JUNIOR_LABEL not in notes:
        notes.append(JUNIOR_LABEL)
    if any(n not in (PREFERRED_LABEL, 'no description', P6_LABEL, PMP_LABEL, JUNIOR_LABEL) for n in notes):
        score = min(score, 45)  # a named blocker keeps it below the reading line
    return max(0, min(95, score)), notes


def has_description(job):
    return (bool((job.get('description') or '').strip())
            and job.get('jd_status') not in ('snippet only', 'needs employer page'))


def screen(jobs, preferred=None, min_lpa=None, exclude_intern=False, region_first=False):
    out = []
    for j in jobs:
        s, notes = rate(j, preferred, min_lpa)
        title = str(j.get('title', '')).strip()
        if exclude_intern and INTERN_RE.search(title):
            if INTERN_LABEL not in notes:
                notes.append(INTERN_LABEL)
            s = min(s, 45)
        loc = str(j.get('location', '')).strip()
        out.append({'screen': s, 'title': title,
                    'company': str(j.get('company', '')).strip(),
                    'location': loc, 'site': j.get('site', ''),
                    'region_tier': region_tier(loc),
                    'url': j.get('url', ''), 'notes': notes, 'has_description': has_description(j),
                    'blocked': [n for n in notes if n not in (PREFERRED_LABEL, 'no description', P6_LABEL, PMP_LABEL, JUNIOR_LABEL)]})
    if region_first:
        out.sort(key=lambda r: (0 if r['screen'] >= 50 else 1, r['region_tier'], -r['screen']))
    else:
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
    ap.add_argument('descriptions', nargs='?', help='descriptions_<date>.json or scoring_input.json (default: newest)')
    ap.add_argument('--min', type=int, default=50, help='screen rating needed to be read (default 50)')
    ap.add_argument('--exclude-intern', action='store_true', help='cap intern/trainee/apprentice titles below --min')
    ap.add_argument('--region-first', action='store_true', help='sort passing rows Home state -> Gulf -> India -> Global')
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
    out = screen(jobs, exclude_intern=a.exclude_intern, region_first=a.region_first)
    base = os.path.basename(path)
    if base.startswith('descriptions_') and base.endswith('.json'):
        stamp = base[len('descriptions_'):-len('.json')]
    else:
        parent_date = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(path))))
        if re.fullmatch(r'\d{4}-\d\d-\d\d', parent_date):
            stamp = f"{parent_date}_scoring"
        else:
            stamp = os.path.splitext(base)[0]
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
