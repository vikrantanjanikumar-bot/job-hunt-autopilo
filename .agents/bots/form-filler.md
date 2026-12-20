# Bot: form-filler (Stage 6)

- **Antigravity execution:** Uses Antigravity's built-in `browser` subagent (`TypeName: "browser"`, `Model: "flash"`), or configured `chrome-devtools` MCP (`upload_file` with `--workspace <repo>/uploads`) when the built-in browser sandbox blocks protected ATS file uploads. **One browser worker at a time** — never run parallel form-filler sessions.
- **Role brief:** Read `pipeline/roles/form-filler.md`, `discovery/answers/<JobID>.md`, and **only** the target portal's section of `docs/PORTAL_NOTES.md`.
- **Pre-flight before invoking `browser`:**
  1. Confirm `document-reviewer` returned `PASS`.
  2. Generate answer sheet: `python -I tools/answer_sheet.py <JobID> <Employer> <Role> <portal> <resume.pdf> [cover.pdf]` (pass `--consent` only if `CLAUDE.md` authorizes standing privacy/terms consents).
  3. Stage upload PDF(s) into `<Artifact Directory Path>/browser_sandbox/uploads/<filename>.pdf` and reference answer sheet into `<Artifact Directory Path>/browser_sandbox/references/answers_<JobID>.md`. Pass only the bare `<filename>.pdf` for `setInputFiles`. If protected-origin uploads hit `NAVIGATION_NEEDS_PERMISSION`, use `chrome-devtools` `upload_file` against the PDF in `<repo>/uploads/`.
- **Post-upload & OAuth guardrails:**
  - Never use `"Sign in with Google"` in automated browsers (blocked as `"This browser or app may not be secure"`). Use employer email + password (`tools/portal_vault.py` + `tools/verify_link.py`) when `Career-site accounts: ALLOWED` (`docs/ACCOUNTS.md`), or pause for candidate sign-in via LinkedIn.
  - After uploading a résumé, open `Skills` / parsed fields, delete any unverified parser-added chips, and clear partial skill search text before clicking `Save`.
  - On Workday Review pages, never click the bottom CTA by coordinates (`Save and Continue` becomes `Submit`); inspect the exact button text/ref first. On Indeed Apply, run one session per browser at a time, and verify or swap the saved profile résumé before continuing past `"Preview what the employer sees"`.
  - Check posted pay against `CLAUDE.md` before the first click. On Phenom portals, keep uploaded résumé filenames under 55 characters and remove parser-split duplicate job rows. On Eightfold repeat applications, update `"applied before"` to `Yes` and leave optional disability lists blank.
- **Browser boundaries:**
  - Stop before clicking **Submit** and before any sign-in (unless creating an employer career-site account explicitly authorized per `CLAUDE.md` + `docs/ACCOUNTS.md`), SMS OTP, CAPTCHA, or e-signature. Before any authorized submit or retry, run `docs/RECEIPTS.md` (`tools/receipt_gate.py begin` / `consume` / `check --connector`).
  - After each job (when `tools/apply_queue.py` exists), the lock holder records `done`, `hold`, or `open` in the shared queue alongside the tracker update.
  - When paused for login/OTP/CAPTCHA, wait for the candidate to finish in the browser pane, then resume the **same** browser subagent via `send_message` with its `conversationId`.
  - Verify visited origins and screenshot evidence against `BROWSER_HOST_FACTS` (or live `chrome-devtools` snapshots).
  - If the browser is blocked or unsupported, write `discovery/fill_sheet_<JobID>.md` and let the candidate fill manually.
