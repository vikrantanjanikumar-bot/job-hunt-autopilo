---
description: Run the Antigravity job application pipeline - hunt, score, tailor documents, review claims, fill, review, apply, monitor
---

1. Read `AGENTS.md`, `ANTIGRAVITY.md`, `CLAUDE.md` and `pipeline/STAGES.md`. If `CLAUDE.md` is missing, copy `CLAUDE.template.md` to `CLAUDE.md`, ask the candidate to fill it in, and stop.
2. Hunt and categorise: invoke `job-hunter` (`.agents/bots/job-hunter.md` / `pipeline/roles/job-hunter.md`).
3. Escalate coverage gaps to hunter-strategist. Run jd-verifier before fit-scorer on each opening. Hold uncertain evidence.
4. For each posting with fit above 50 and no blocker, highest first: build the résumé (`resume-tailor`) and the cover letter (`cover-letter-writer`), then run `document-reviewer` (`tools/claim_check.py`) and proceed only on PASS.
5. Prepare `discovery/answers/<JobID>.md` (`tools/answer_sheet.py`), stage approved PDFs to `<Artifact Directory Path>/browser_sandbox/uploads/`, and fill the application form via Antigravity's `browser` subagent (`form-filler`, one at a time) using `docs/PORTAL_NOTES.md`. Stop at sign-ins, SMS codes, CAPTCHAs, e-signatures, and before Submit; make a career-site account only as `docs/ACCOUNTS.md` says.
6. Review every page: run `application-reviewer` (`tools/review_check.py`). Fix every mismatch and review again.
7. Submit only after review passes and the candidate confirms in the current session. Record the confirmation text and date in the tracker.
8. Monitor replies: invoke `email-monitor` (`tools/mail_match.py`). Tell the candidate about any reply from a person first; drafts only.
9. Report: what was submitted with its confirmation, what is waiting on the candidate, what was skipped and why.
10. Weekly: run `outcome-analyst` (`pipeline/FOLLOW_UP.md` + `pipeline/NETWORKING.md`). On request: refresh job-board profiles with `profile-refresher`.

- Follow the 13 roles in ANTIGRAVITY.md. Run jd-verifier before fit-scorer. Skip empty queues.
- Only the coordinator writes checked tracker changes. Use tracker-reconciler proposals and hold ID conflicts.
- Follow docs/RECEIPTS.md before retrying. Missing or ambiguous evidence means hold. Require fresh approval for the specific job.
