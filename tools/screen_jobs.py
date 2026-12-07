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

# (pattern, points, label): hard or strong blockers for this profile.
BLOCKERS = [
    (r'(b\.?e\.?|b\.?tech|degree|graduate)[^.]{0,40}\bcivil', -30, 'civil degree'),
    (r'\bcivil engineer', -15, 'civil role'),
    (r'(b\.?e\.?|b\.?tech|degree)[^.]{0,25}\b(mechanical|chemical)\b'
     r'(?![^.]{0,30}(electrical|related|equivalent|any|or ))', -25, 'mech/chem degree'),
    (r'\bpmp\b[^.]{0,30}(mandatory|required|must)', -25, 'PMP required'),
    (r'primavera p6[^.]{0,30}(mandatory|must|required)', -15, 'P6 required'),
    (r'\b(java|python developer|\.net|sap abap|salesforce|scrum master|software development|'
     r'web developer|mobile app|it infrastructure|erp implementation|oracle erp|sap (s/4|fico|mm|sd)|erp project|interior design|real estate|'
     r'residential|high-rise|hotel|retail store|sales target)\b', -25, 'IT/real-estate/sales'),
    (r'\b[1-6]\s*(-|to)\s*[4-9]\s*\+?\s*(years|yrs)', -20, 'junior years'),
    (r'\b(arabic|german|french|japanese|mandarin)\b[^.]{0,30}(required|mandatory|must|fluent)',
     -20, 'language required'),
    (r'\b(uae|saudi|qatari|omani|kuwaiti|emirati|gcc) nationals? only\b', -40, 'nationality'),
    (r'\b(security clearance|sc clearance|citizenship required)\b', -30, 'clearance/citizenship'),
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
PREFERRED_LABEL = 'preferred area'


def preferred_locations():
    """Use the first location-priority bucket from the user's discovery config."""
    path = os.path.join(ROOT, 'tools', 'discover_config.json')
    if not os.path.isfile(path):
        path = os.path.join(ROOT, 'tools', 'discover_config.example.json')
    try:
        with open(path, encoding='utf-8') as f:
            scores = json.load(f).get('location_scores', [])
        return [str(x) for x in scores[0][1]] if scores and len(scores[0]) > 1 else []
    except (OSError, ValueError, TypeError, IndexError):
        return []


def rate(job, preferred=None):
    title = str(job.get('title', ''))
    desc = re.sub(r'\s+', ' ', str(job.get('description', '') or ''))
    text = (title + ' ' + desc).lower()
    score, notes = 50, []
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
    terms = preferred_locations() if preferred is None else preferred
    preferred_re = '|'.join(re.escape(x) for x in terms if x)
    if preferred_re and re.search(preferred_re, str(job.get('location', '')), re.I):
        score += 6
        notes.append(PREFERRED_LABEL)
    pay = re.search(r'(\d+)\s*lpa', title, re.I)
    if pay and int(pay.group(1)) < 18:
        score -= 25
        notes.append(f'pay {pay.group(1)} LPA')
    if any(n not in (PREFERRED_LABEL, 'no description') for n in notes):
        score = min(score, 45)  # a named blocker keeps it below the reading line
    return max(0, min(95, score)), notes


def screen(jobs, preferred=None):
    out = []
    for j in jobs:
        s, notes = rate(j, preferred)
        out.append({'screen': s, 'title': str(j.get('title', '')).strip(),
                    'company': str(j.get('company', '')).strip(),
                    'location': str(j.get('location', '')).strip(), 'site': j.get('site', ''),
                    'url': j.get('url', ''), 'notes': notes, 'has_description': bool(j.get('description')),
                    'blocked': [n for n in notes if n not in (PREFERRED_LABEL, 'no description')]})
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
    assert {'PMP required', 'language required'} <= set(r['C']['blocked']), r['C']
    assert 'mech/chem degree' not in r['D']['blocked'] and 'junior years' in r['D']['blocked'], r['D']
    assert r['E']['screen'] < 50 and r['F Technolabs']['screen'] < 50, (r['E'], r['F Technolabs'])
    print('self-test passed (fit, civil, PMP+language, mech-or-related allowed, junior, ERP, IT firm)')


def main():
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
