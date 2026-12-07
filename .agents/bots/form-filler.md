# Bot: form-filler (Stage 6)

- **Antigravity execution:** Uses Antigravity's built-in `browser` subagent (`TypeName: "browser"`, `Model: "flash"`). **One browser worker at a time** — never run parallel form-filler sessions.
- **Role brief:** Read `pipeline/roles/form-filler.md`, `discovery/answers/<JobID>.md`, and **only** the target portal's section of `docs/PORTAL_NOTES.md`.
- **Pre-flight before invoking `browser`:**
  1. Confirm `document-reviewer` returned `PASS`.
  2. Generate answer sheet: `python -I tools/answer_sheet.py <JobID> <Employer> <Role> <portal> <resume.pdf> [cover.pdf]`.
  3. Stage upload PDF(s) into `<Artifact Directory Path>/browser_sandbox/uploads/<filename>.pdf` and reference answer sheet into `<Artifact Directory Path>/browser_sandbox/references/answers_<JobID>.md`. Pass only the bare `<filename>.pdf` for `setInputFiles`.
- **Browser boundaries:**
  - Stop before clicking **Submit** and before any sign-in (unless creating an employer career-site account explicitly authorized per `CLAUDE.md` + `docs/ACCOUNTS.md`), SMS OTP, CAPTCHA, or e-signature.
  - When paused for login/OTP/CAPTCHA, wait for the candidate to finish in the browser pane, then resume the **same** browser subagent via `send_message` with its `conversationId`.
  - Verify visited origins and screenshot evidence against `BROWSER_HOST_FACTS`.
  - If the browser is blocked or unsupported, write `discovery/fill_sheet_<JobID>.md` and let the candidate fill manually.
