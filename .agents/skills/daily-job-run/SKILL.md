---
name: daily-job-run
description: >-
  Execute the daily job-hunt routine: read RUN_STATE.md, scan recent mail, run permitted
  discovery and ATS feeds, score new postings, prepare and fill approved applications, draft
  follow-ups, and update logs. Use at the start of every daily run ("daily run", "run today's jobs").
---

# Daily Job Run

Read `pipeline/DAILY_RUN.md` and `ANTIGRAVITY.md` and follow the daily sequence in order:

1. Check `RUN_STATE.md` (lock + next free row), `APPLY_QUEUE.md` (`tools/apply_queue.py next --n 10` when present), and priority deadlines (inside 5 days first).
2. Run `email-monitor` over the last 3 days of mail (`tools/mail_match.py`); tell the candidate about human replies first.
3. Run `job-hunter`: prefer `tools/hunt_all.py` (when present) to cover email, companies, targets, boards, JD recovery, and screen into one shortlist (`discovery/hunt_sources_<date>.md`), respecting the 3-hour board-search cooldown; fall back to individual scripts only to re-run one source.
4. Escalate coverage gaps (`FAILED`/`SKIPPED` sources) to hunter-strategist. Run jd-verifier before fit-scorer. Hold missing evidence; skip postings whose stated pay ceiling is below the candidate's floor in `CLAUDE.md`.
5. For top-scoring postings (> 50, no blocker), add to `APPLY_QUEUE.csv` via `tools/apply_queue.py add` (when present), then run `resume-tailor`, `cover-letter-writer`, and `document-reviewer` (`PASS` required).
6. Prepare `tools/answer_sheet.py`, confirm posted pay, and run `form-filler` via the `browser` subagent one job at a time (one Indeed session at a time; Phenom filenames < 55 chars; PDFs staged in `<Artifact Directory Path>/browser_sandbox/uploads/`), then `application-reviewer` (`tools/review_check.py`).
7. Use tracker-reconciler for proposals. The coordinator alone checks and updates tracker rows, index, `APPLY_QUEUE.csv` (`done`/`hold`/`open` via `tools/apply_queue.py`), and run state.

- Follow the 13 roles in ANTIGRAVITY.md. Run jd-verifier before fit-scorer. Skip empty queues.
- Only the coordinator writes checked tracker changes. Use tracker-reconciler proposals and hold ID conflicts.
- Follow docs/RECEIPTS.md before retrying. Missing or ambiguous evidence means hold. Require fresh approval for the specific job.
