# Daily run

The daily procedure: state, mail, discovery, rank, apply, follow-ups, log. Rules and facts
come from `CLAUDE.md`. If `RUN_STATE.md` says applications are paused, do steps 1-4 and 6-7
only and stop before any form.

## Ways to keep usage low

- **Usage gate.** Before any form, check the usage window. Start forms only if it is at most
  60% used. Do the no-browser steps first.
- **Cheaper models.** Hunting, mail, scoring, letters, review and analysis run on a smaller
  model. Only the browser bot that fills forms keeps the strongest one.
- **One browser worker.** Search and scoring may run in parallel; form filling runs alone,
  one form at a time, in fresh tabs. Never resume a cut-off bot; start a new one.
- Search, scoring and de-duplication run locally in Python. Only short summaries enter the
  conversation, never raw search results.
- Mail: list by subject and snippet; open a full alert mail only when it names a real lead.
- Read only the tracker rows needed, and write them in one call.
- Questions about years in a domain: check the facts file first. Ask the candidate once for
  all unknown domains, then record the answers.

## 1. State

- Read `RUN_STATE.md`. Read only the tracker rows it names; check the Job ID in each row.
- Deadlines inside 5 days go to the front of the queue.

## 2. Mail (last 3 days)

- Look for confirmations, rejections, interview invites, recruiter mail and job alerts.
- A reply from a person is a response: update the tracker row, tell the candidate first,
  and build an interview pack (`pipeline/INTERVIEW_PREP.md`) if it is an interview.
- Job-alert postings join the reading list for step 4.
- For a recruiter screen or interview, prepare the interview pack and record the next date and
  deadline. Draft replies only; the candidate sends them.
- Once a week, follow `pipeline/NETWORKING.md`: identify a small set of role-relevant
  contacts, prepare sourced drafts and next steps, and leave all sending to the candidate.

## 3. Discovery

Read `docs/PIPELINE_IMPROVEMENTS.md` and inspect `tools/discover_config.json` first. Run
automated discovery only against sources and methods whose current terms permit it. LinkedIn
and Indeed alerts may be read from Gmail; do not scrape or automate their sites without exact
platform authorization. If no configured source is authorized, use saved alert emails,
documented public employer feeds and manual review. Never use a proxy or retry to get around
a block, CAPTCHA, login or rate limit.

```
python -I tools/alert_import.py --from-gmail --days 7
python -I tools/discover.py --extra discovery/extra_alerts_<date>.json
```

- When Gmail job-alert digests are imported first via `tools/alert_import.py`, `discover.py` scores
  and deduplicates them alongside configured sources with zero `429` rate-limit risk.
- Pass `--jooble` only if you have configured `JOOBLE_API_KEY` and `jooble_searches`.
- When authorized sources are configured, writes a dated shortlist (markdown and CSV): those
  sources, last 72 hours, with postings already in the tracker or previously surfaced in `shortlist_<date>.md` removed.
- Search terms and score words live in `tools/discover_config.json`. A page reader is not an
  exemption from a site's access rules; use it only where the method is permitted.
- Employer-feed discovery should use documented public read endpoints (currently Greenhouse,
  Lever and Ashby where the employer exposes a board). Discovery does not submit applications.
- The tracker match is loose for group names: check the Job ID row before skipping a line.
- After adding tracker rows, append them to `tools/tracker_index.csv` (`job|employer|role`).

## 4. Rank

- Fetch each posting with `tools/fetch_posting.py` (or configured web search/extract tools for JS
  career sites, or the candidate's pasted text) and run `tools/posting_guard.py` and
  `tools/jd_check.py` on it; report any ⚠ verdict to the candidate.
- Before building `tools/answer_sheet.py`, look up the employer + role market compensation band
  via live web search (experience slice first, cross-checked against a second source).
- Read each cleaned posting from the top of the shortlist, score it (`docs/FIT_SCORING.md`), choose
  the résumé variant and add a tracker row for every posting above the threshold.
- Build the apply queue: deadlines first, then priority locations, then freshest.

## 5. Apply (unless paused)

- Tailored résumé and letter only after `document-reviewer` returns PASS (`tools/claim_check.py`).
- Read the portal's section of `docs/PORTAL_NOTES.md` first.
- Use candidate-controlled application flows. Do not automate LinkedIn or Indeed actions,
  including Easy Apply, absent exact platform authorization. Prepare answers and documents for
  the candidate to review and submit where automation is not permitted.
- Fresh browser tabs. Upload the chosen résumé variant first and replace any old résumé on
  the portal profile. One-page cover letter wherever there is a slot.
- Park any tab that needs a login, code, captcha, consent or signature, tell the candidate,
  and carry on in another tab. Do not stop to ask whether to continue.
- Mark "Submitted" only with a confirmation (page or email).

## 6. Follow-ups

- Follow `pipeline/FOLLOW_UP.md`. Drafts only; never send.

## 7. Log

- Tracker: stage, résumé variant, submitted date.
- One line in the run log (date, searched, applied, responses, blockers); save a run report.
- Rewrite `RUN_STATE.md`: queue, open forms, waiting on the candidate, next free row.

## 8. Tell the candidate

Lead with responses from people, then the submitted count, then what needs them (logins,
codes, drafts to send, decisions), one line each with the row and any deadline.
For the weekly review, include the funnel counts and cohort dates from
`pipeline/TRACKER_FIELDS.md` so application, reply, recruiter-screen and interview outcomes
remain distinct.
