# A resume written for one job

Changing the order of lines does not raise the match with a posting. Writing the resume for the job does,
as long as every line still traces to wording the candidate has approved.

**When:** a strong fit on an employer's own form, a named recruiter, or an email to a person.

## Steps

1. Start from the job. List its main duties and requirements in its order (8 to 15) and, next to each, the approved line that proves it. Then list its requirement words as it writes them. Include what the candidate does not have. Where a line shows half of a requirement, add `"partly": "what is missing"`.
2. `python -I tools/rewrite_resume.py ids <variant>` prints the approved lines with their IDs.
3. Write `discovery/rewrites/<JobID>.json`: headline, profile, skills, highlights, role summary, role lines and programme lines. Put what the posting asks for first, first. Each line names the approved lines it comes from.
4. `python -I tools/rewrite_resume.py build discovery/rewrites/<JobID>.json <posting.txt>`. It refuses a line it cannot trace, a number or strong word the source does not have, and anything but two pages.
5. Read the change report in `discovery/review/`. For each line ask: could the candidate answer "tell me about that" in an interview?
6. `python -I tools/claim_check.py --resume <pdf> --letter <pdf> --rewrite discovery/rewrites/<JobID>.json --name <JobID>_<Employer>` must pass.

## Never changed

Employer, title, dates, programme names, education, certificates and the tools list.

## Page order and headings

- The job comes before the skills list.
- Headline: the posting's own job field first. Never a job title the candidate has not held.
- Profile: three or four lines, no list of keywords.
- Highlights: three or four, in the order of the posting's duties, each as `Label - what was done, with the number`.
- Leave out weak lines. Plain statements with a number beat strong adjectives.

## Honest wording

- Tools go in their own sentence unless an approved line ties them to that work.
- Never join facts from two programmes or two periods in one line.
- Keep "support", "work with", "monitor" and "member of".
- A neighbouring skill is not the same skill.
- What the candidate does not have stays on the "not in the resume" list.

Aim for about 15 points more keyword match than the base, or note why not. The number counts shared words; it does not predict any employer's software.
