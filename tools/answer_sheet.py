"""Build the answer sheet one form-filling bot needs for one job.

Usage:
    python -I tools/answer_sheet.py <JobID> <Employer> <Role> <portal> <resume.pdf> [cover.pdf]
           [--abroad] [--consent] [--url <apply link>]

portal: workday | successfactors | oracle | eightfold | linkedin | boards | other
Writes discovery/answers/<JobID>.md (the bot reads this instead of the whole facts file and
the whole portal playbook) and discovery/answers/<JobID>.json (used by review_check.py).
Every value comes from tools/form_facts.json; nothing is invented here.
"""
import json
import os
import sys
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORTALS = ('workday', 'successfactors', 'oracle', 'eightfold', 'linkedin', 'boards', 'other')


def degree_choice(policy, options, explanation=False):
    """Return the portal's original label. Never match on partial words or JD terms."""
    labels = {" ".join(o.split()).casefold(): o for o in options}
    for label in [policy["field"], *policy.get("categories", [])]:
        if label.casefold() in labels:
            return labels[label.casefold()]
    if explanation and policy.get("other", "").casefold() in labels:
        return labels[policy["other"].casefold()] + " / " + policy["field"]
    return None


def in_uploads(path):
    """Path below uploads/: a resume written for one job sits in uploads/<JobID>/."""
    parts = [p for p in path.replace('\\', '/').split('/') if p]
    if 'uploads' in parts:
        return '/'.join(parts[parts.index('uploads') + 1:])
    return parts[-1] if os.path.isabs(path) else '/'.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', help='Job ID used for the answer-sheet filenames')
    parser.add_argument('employer')
    parser.add_argument('role')
    parser.add_argument('portal', choices=PORTALS)
    parser.add_argument('resume', help='Resume in uploads/, with its job folder if it has one')
    parser.add_argument('cover', nargs='?', default='', help='Optional cover-letter filename in uploads/')
    parser.add_argument('--abroad', action='store_true', help='Use the international salary field')
    parser.add_argument('--consent', action='store_true', help='Record consent approved for this job')
    parser.add_argument('--url', default='', help='Canonical application link')
    parser.add_argument('--degree-option', action='append', help='Repeat for each B.Tech field option')
    parser.add_argument('--degree-explanation', action='store_true', help='Other allows explanation')
    parsed = parser.parse_args()
    job, employer, role = parsed.job, parsed.employer, parsed.role
    portal, resume, cover = parsed.portal, parsed.resume, parsed.cover
    abroad, consent, url = parsed.abroad, parsed.consent, parsed.url
    resume, cover = in_uploads(resume), in_uploads(cover)
    for f in (resume, cover):
        if f and not os.path.isfile(os.path.join(ROOT, 'uploads', f)):
            sys.exit('File not found in uploads: ' + f)
    with open(os.path.join(HERE, 'form_facts.json'), encoding='utf-8') as fh:
        facts = json.load(fh)

    fields = dict(facts['fields'])
    drop = 'Expected CTC (India)' if abroad else 'Expected salary (abroad)'
    fields.pop(drop, None)

    out = ['# Answer sheet %s - %s, %s' % (job, employer, role), '']
    if url:
        out += ['Apply link: ' + url, '']
    out += ['## Documents (folder uploads/)', '- Resume: ' + resume]
    out.append('- Cover letter: ' + (cover or 'none for this job'))
    out += ['- Remove any older resume or letter the portal has kept.', '',
            '## Portal notes', 'Read the %s section of `docs/PORTAL_NOTES.md` and the '
            '"All portals" list there. Nothing else.' % portal, '',
            '## Fields']
    out += ['- %s: %s' % kv for kv in fields.items()]
    out += ['', '## Standard answers']
    out += ['- %s: %s' % kv for kv in facts['standard_answers'].items()]
    policy = facts.get("degree_policy")
    if parsed.degree_option:
        choice = degree_choice(policy, parsed.degree_option, parsed.degree_explanation) if policy else None
        out.append("- B.Tech selection: " + (choice or "HOLD - no confirmed matching option"))
    out += ['', '## Years of experience by domain']
    out += ['- %s: %s' % kv for kv in facts['domain_years'].items()]
    out += ['', '## Rules']
    out += ['- ' + r for r in facts['rules']]
    out.append('- Consent ticks (privacy / terms of the application): '
               + ('AUTHORISED for this job.' if consent else 'NOT authorised - stop and report.'))
    out += ['- After each page: read every field back, fix what differs, then save the page.',
            '- Stop on the last page before submit. Do not submit.', '']

    expect = dict(facts['review_expect'])
    expect['Resume file'] = [os.path.basename(resume)]
    if cover:
        expect['Cover letter file'] = [os.path.basename(cover)]
    check = {'job': job, 'employer': employer, 'role': role, 'portal': portal,
             'expect': expect, 'forbid': facts['review_forbid'], 'look': facts['review_look']}

    if policy:
        check["degree_policy"] = policy
    d = os.path.join(ROOT, 'discovery', 'answers')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, job + '.md'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(out))
    with open(os.path.join(d, job + '.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(check, fh, ensure_ascii=False, indent=1)
    print('Wrote discovery/answers/%s.md (%d characters) and .json' % (job, len('\n'.join(out))))


if __name__ == '__main__':
    main()
