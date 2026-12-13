---
name: daily-job-run
description: >-
  Execute the daily job-hunt routine: read RUN_STATE.md, scan recent mail, run permitted
  discovery and ATS feeds, score new postings, prepare and fill approved applications, draft
  follow-ups, and update logs. Use at the start of every daily run ("daily run", "run today's jobs").
---

# Daily Job Run

Read `pipeline/DAILY_RUN.md` and `ANTIGRAVITY.md` and follow the daily sequence in order:

1. Check `RUN_STATE.md` and priority deadlines (inside 5 days first).
2. Run `email-monitor` over the last 3 days of mail (`tools/mail_match.py`); tell the candidate about human replies first.
3. Run `job-hunter` against permitted sources and public ATS feeds (`tools/alert_import.py --from-gmail`, `tools/ats_watch.py`, `tools/discover.py --extra ...`, `tools/screen_jobs.py`).
4. Escalate coverage gaps to hunter-strategist. Run jd-verifier before fit-scorer. Hold missing evidence.
5. For top-scoring postings (> 50, no blocker), run `resume-tailor`, `cover-letter-writer`, and `document-reviewer` (`PASS` required).
6. Prepare `tools/answer_sheet.py` and run `form-filler` via the `browser` subagent one job at a time (staging PDFs in `<Artifact Directory Path>/browser_sandbox/uploads/`), then `application-reviewer` (`tools/review_check.py`).
7. Use tracker-reconciler for proposals. The coordinator alone checks and updates tracker rows, index and run state.

- Follow the 13 roles in ANTIGRAVITY.md. Run jd-verifier before fit-scorer. Skip empty queues.
- Only the coordinator writes checked tracker changes. Use tracker-reconciler proposals and hold ID conflicts.
- Follow docs/RECEIPTS.md before retrying. Missing or ambiguous evidence means hold. Require fresh approval for the specific job.
