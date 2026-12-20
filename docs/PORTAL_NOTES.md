# Portal notes (stages 6 and 7)

What the common application systems do, learned the slow way. Add your own.

## All portals

- Upload the résumé first. Then open the experience and education pages: importers split one
  employer into several jobs (one per project), list customers as employers, and guess degrees.
  Delete what they invented and keep one accurate entry per real job.
- Phone fields often reject a "+" or spaces: type digits only and pick the country code.
- A salary box that takes numbers only and is optional: leave it empty rather than invent.
- If a field fails twice, read its limits (maximum length, allowed values, error text) before
  trying another way of clicking.
- Never set a field's value by script on React-style forms; type it or pick it.
- Read every page back before submit. "Filled" means checked, not typed.

## Workday

- Flow: résumé autofill, My Information, My Experience, questions, disclosures, review.
- Dropdowns are buttons: click, then pick the option by its exact text (state names may carry
  accents).
- Speed: set all text inputs in one script (native value setter plus input/change events), and
  all dropdowns in one script (click `button[aria-haspopup=listbox]`, wait about 700 ms, click
  the `[role=option]` with the exact text). One round trip per page, not one per field.
- Searchable lists (Field of Study) do not filter without Enter; leave optional ones empty
  rather than pressing Enter in a multiselect.
- After submit, some employers show a "create a candidate profile" pop-up. That needs a
  password, so it is the candidate's; close it and note it.
- Language rows can need several levels each (overall, speaking, writing).
- A text box may hold hidden imported text: select all before typing.
- Degree lists differ by employer; choose the nearest honest level and put the real name in
  the school or grade field.
- Guest or account: some employers offer "Apply Manually" with no account, others go straight
  to "Create Account". Check with one click before starting a form bot; a bot that only
  discovers the account page wastes a full run.
- Résumé importers split one employer into several jobs (one per title or programme); delete
  the invented rows.
- Sign-ins expire quickly; fill the form straight after the candidate signs in.
- On the Review step, never click the bottom button by coordinates: `Save and Continue` turns
  into `Submit`. Read the exact button label and element reference before any click, and follow
  `docs/RECEIPTS.md` (`receipt_gate.py begin` and `consume`) before an authorized submission.

## SuccessFactors

- The profile keeps old documents: replace both résumé and cover letter each time.
- Uploading a résumé auto-populates parsed skill chips under `My Skills` and can include
  hallucinated terms; open `Skills`, remove every unverified chip, and clear `Search Skills Input`
  before clicking `Save`.
- Lightweight SuccessFactors portals may show only `My Documents` and `Job-Specific Information`
  with no Work Experience, Education, State, or Salary form fields; document absent portal fields
  honestly in `discovery/review/<JobID>.txt`.
- `"Sign in with Google"` fails in CDP/automated browsers (`"This browser or app may not be
  secure"`); use employer email + password or candidate LinkedIn sign-in instead.
- Education needs level and field from the employer's own scale.
- Re-typing the email address with different letter case can trigger an email verification
  code. Leave a matching email as it is.
- A saved draft is reached through Job Management > Saved Applications > the job > Apply >
  Next, after signing in again.
- Some forms show no consent box; the Data Privacy Statement is a button to read, not a tick.

## Eightfold

- Uploading a résumé raises a data-privacy consent before anything else.
- Screening questions are per job and long; answer from the facts file only.
- On repeat applications to the same employer, saved answers prefill the form: update `"applied before"` to `Yes` and leave optional disability-type lists blank.

## Phenom

- Keep uploaded résumé filenames under 55 characters (copy to a short slug before uploading if needed).
- Resume parsers can split internal programmes into separate job entries; keep only real employers and re-verify phone format.
- Leave optional SMS / email / WhatsApp marketing opt-ins unticked.

## Oracle Recruiting

- Email plus one-time code to start; ends with a typed-name e-signature. Both are the candidate's.
- Some sites skip the code when the email is already known ("You don't need to have an
  account") and open the form straight away.
- The whole form is one long page that autosaves; there is no Save button.
- Imported certificate rows often have an empty required field; delete them section by
  section with a bounded loop, then check that skills and languages are untouched.

## Naukri and similar boards

- "Apply" may use the saved profile and résumé. Review the profile yourself and update it only
  when information is outdated; do not re-upload just to create activity.
- "Apply on company site" only records a click; the real application is on the employer's page.
- On Indeed Apply, run one session per browser at a time; `"Preview what the employer sees"` is not a full editable multi-page draft — verify or swap the saved profile résumé before continuing, or click `Save and close` and hold if the wrong résumé version is attached.
- Company pages (`naukri.com/<company>-jobs`) can be a manual lead source. The current India
  terms were not verified in the latest research, so do not assume automated collection is
  allowed there.
- Profile key skills have a total character limit; when full, the add box silently ignores input.

## LinkedIn

- LinkedIn's current help center prohibits unauthorized crawlers and automation. Use saved
  alerts and candidate-controlled browsing; the candidate reviews and submits applications.
  Do not run `tools/linkedin_jd.py`, drive Easy Apply, or automate profile changes unless
  LinkedIn has authorized that exact access.
- For a manually completed application, Easy Apply may pre-fill answers from earlier
  applications; the candidate should read each field before submitting. Number-only answer
  boxes reject text such as "Negotiable".
- "Apply on company website" may open an employer's page in a new tab; handle that employer
  site according to its own terms and keep the candidate in control of submission.

## Profile edits (stage 12)

- Make candidate-approved corrections when information is outdated. Do not make activity-only
  edits or assume recent edits improve search ranking.
- Skill boxes usually accept only entries picked from their suggestion list (type, wait, click
  the suggestion; Enter does nothing) and may cap the total characters.
- Professional networks: add skills one at a time; a duplicate shows a small notice, not an error.
- Some profile pages take a resume through a hidden file field; others open the system file
  picker, which only the candidate can use.
- Leave anything the candidate wrote that is fuller than the approved text.

## Things only the candidate does

Signing in to accounts the candidate made, job-board and network accounts, SMS codes, CAPTCHAs,
e-signatures, and consents unless the facts file says the assistant may tick them. Career-site
accounts with email verification: see `docs/ACCOUNTS.md` (only when CLAUDE.md allows them).
