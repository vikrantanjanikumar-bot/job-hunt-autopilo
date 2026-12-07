---
name: ats-playbooks
description: >-
  Portal-specific form-filling playbooks for Workday, SuccessFactors, Oracle Recruiting,
  Eightfold, Naukri, and LinkedIn, adapted for Antigravity's built-in browser subagent and
  browser_sandbox/uploads staging. Use before filling any application portal in stage 6.
---

# ATS Playbooks (Antigravity Browser Subagent)

Before touching any portal form:

1. Generate the job's answer sheet: `python -I tools/answer_sheet.py <JobID> <Employer> <Role> <portal> <resume.pdf> [cover.pdf]`.
2. Read **only** the target portal's section of `docs/PORTAL_NOTES.md` (Workday, SuccessFactors, Eightfold, Oracle Recruiting, Naukri, LinkedIn) plus `docs/ACCOUNTS.md` if account creation is needed.
3. Stage upload files into `<Artifact Directory Path>/browser_sandbox/uploads/<filename>.pdf` and pass only bare `<filename>.pdf` to Antigravity's `browser` subagent (`Model: "flash"`, one worker at a time).
4. Stage `discovery/answers/<JobID>.md` into `<Artifact Directory Path>/browser_sandbox/references/answers_<JobID>.md` if the `browser` subagent needs `read_file` access.
5. Pause on sign-in pages (unless creating a career-site account explicitly allowed by `CLAUDE.md` + `docs/ACCOUNTS.md`), SMS OTPs, CAPTCHAs, e-signatures, and the final **Submit** button. Resume the same browser tab with `send_message` once the candidate completes the step.
6. Verify visited origins and latest screenshot against `BROWSER_HOST_FACTS`, then run `application-reviewer` (`tools/review_check.py`).
