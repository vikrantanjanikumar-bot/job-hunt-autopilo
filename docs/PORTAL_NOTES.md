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

## SuccessFactors

- The profile keeps old documents: replace both résumé and cover letter each time.
- Education needs level and field from the employer's own scale.
- Re-typing the email address with different letter case can trigger an email verification
  code. Leave a matching email as it is.
- A saved draft is reached through Job Management > Saved Applications > the job > Apply >
  Next, after signing in again.
- Some forms show no consent box; the Data Privacy Statement is a button to read, not a tick.

## Eightfold

- Uploading a résumé raises a data-privacy consent before anything else.
- Screening questions are per job and long; answer from the facts file only.

## Oracle Recruiting

- Email plus one-time code to start; ends with a typed-name e-signature. Both are the candidate's.
- Some sites skip the code when the email is already known ("You don't need to have an
  account") and open the form straight away.
- The whole form is one long page that autosaves; there is no Save button.
- Imported certificate rows often have an empty required field; delete them section by
  section with a bounded loop, then check that skills and languages are untouched.

## Naukri and similar boards

- "Apply" uses the saved profile and résumé; keep the profile current (re-upload the default
  résumé twice a week so the profile shows as recently updated).
- "Apply on company site" only records a click; the real application is on the employer's page.
- Company pages (`naukri.com/<company>-jobs`) list an employer's openings with posting age,
  and are easier to read than many careers sites.
- Profile key skills have a total character limit; when full, the add box silently ignores input.

## LinkedIn

- The Easy Apply dialog uploads only through the system file picker, which an agent cannot
  use. Upload résumés instead on https://www.linkedin.com/jobs/application-settings/ : that
  page has a normal file input. Saved résumés then appear in every Easy Apply.
- Easy Apply may pre-fill answers from earlier applications; read each field before typing.
- Number-only answer boxes reject text such as "Negotiable".
- Job cards in the feed are loaded only while on screen; use Jobs search, not the feed.
- "Apply on company website" opens the employer's page in a new tab; use that for tailored documents.

## Profile edits (stage 12)

- Boards rank and filter by recent activity; one true edit a week is enough.
- Skill boxes usually accept only entries picked from their suggestion list (type, wait, click
  the suggestion; Enter does nothing) and may cap the total characters.
- Professional networks: add skills one at a time; a duplicate shows a small notice, not an error.
- Some profile pages take a resume through a hidden file field; others open the system file
  picker, which only the candidate can use.
- Leave anything the candidate wrote that is fuller than the approved text.

## Things only the candidate does

Sign-ins, account creation, one-time codes, CAPTCHAs, e-signatures, and consents unless the
facts file says the assistant may tick them.
