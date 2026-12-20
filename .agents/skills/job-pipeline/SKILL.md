---
name: job-pipeline
description: >-
  Run the full 13-stage Antigravity job-application pipeline (hunt, score, tailor documents,
  review claims, prepare and fill forms via the browser subagent, review, apply, monitor,
  learn, and refresh profiles). Use when the user says "run the pipeline" or runs /job-pipeline.
---

# Job Pipeline Orchestrator (Antigravity)

Read `AGENTS.md`, `ANTIGRAVITY.md`, `CLAUDE.md`, and `pipeline/STAGES.md` before starting.
If `CLAUDE.md` does not exist, copy `CLAUDE.template.md` to `CLAUDE.md`, follow `docs/ONBOARDING.md`, and stop until the candidate confirms their facts and résumé wording.

## Subagent Wiring (All 13 Bots)

Load `.agents/bots/bots_manifest.json`. For each stage, define/invoke the corresponding subagent bot using `define_subagent` and `invoke_subagent` (or `run_workflow` for parallel `fit-scorer` / `resume-tailor` fan-out):

1. **Stages 1–2 (`job-hunter`):** `EnableWriteTools: true`, `Model: "flash"`. Brief: `.agents/bots/job-hunter.md` (prefer `tools/hunt_all.py` when present; respect 3-hour board cooldown).
2. Ask tracker-reconciler for stage 3 proposals (`Model: "flash"`). The coordinator checks IDs, allocates new IDs, and adds >50 rows via `tools/apply_queue.py add` (when present).
3. Run `jd-verifier` (`Model: "pro"` or `"inherit"`) first, escalating failed/thin coverage to `hunter-strategist` (`Model: "pro"` or `"inherit"`). Only verified rows reach `fit-scorer` (`Model: "pro"` or `"inherit"`).
4. **Stage 5a (`resume-tailor`):** `EnableWriteTools: true`, `Model: "flash"`. Brief: `.agents/bots/resume-tailor.md`.
5. **Stage 5b (`cover-letter-writer`):** `EnableWriteTools: true`, `Model: "flash"`. Brief: `.agents/bots/cover-letter-writer.md`.
6. **Stage 5c (`document-reviewer`):** `EnableWriteTools: true`, `Model: "pro"` (or `"inherit"`). Brief: `.agents/bots/document-reviewer.md`. Blocks Stage 6 unless verdict is `PASS`.
7. **Stage 6 (`form-filler`):** Build `discovery/answers/<JobID>.md` with `tools/answer_sheet.py`. Stage approved PDFs into `<Artifact Directory Path>/browser_sandbox/uploads/` and invoke Antigravity's built-in `browser` subagent (`Model: "flash"`, **one job at a time**) with `.agents/bots/form-filler.md` and the portal's section of `docs/PORTAL_NOTES.md`. If protected ATS file uploads block `browser_sandbox`, switch to configured `chrome-devtools` MCP (`upload_file` with `--workspace <repo>/uploads`). Avoid `"Sign in with Google"` in automated browsers; audit and delete unverified auto-parsed `Skills` chips after uploading a résumé; never click Workday Review bottom buttons by coordinates (`Save and Continue` becomes `Submit`); and stop before Submit, CAPTCHAs, SMS OTPs, and e-signatures (automated email+password registration/verification applies only where `Career-site accounts: ALLOWED` per `docs/ACCOUNTS.md`).
8. **Stage 7 (`application-reviewer`):** Save review page text to `discovery/review/<JobID>.txt`, invoke `application-reviewer` (`Model: "pro"` or `"inherit"`), run `tools/review_check.py`, and verify by eye against `discovery/answers/<JobID>.md`.
9. **Stage 8 (Submit & update):** Check posted pay first; candidate reviews and submits. Before any authorized submit or retry, run `tools/receipt_gate.py begin` / `consume` / `check --connector` per `docs/RECEIPTS.md`. Record confirmation text and date in tracker and update `tools/apply_queue.py` (`done` / `hold` / `open`) when present.
10. Ask email-monitor for read-only classification. Send evidence to tracker-reconciler for proposed changes.
11. **Stage 10 (`interview-prep`):** Activate the `interview-prep` skill (`pipeline/INTERVIEW_PREP.md`).
12. **Stage 11 (`outcome-analyst`):** Weekly funnel review using `.agents/bots/outcome-analyst.md`.
13. **Stage 12 (`profile-refresher`):** On request only, using `.agents/bots/profile-refresher.md`.

- Follow the 13 roles in ANTIGRAVITY.md. Run jd-verifier before fit-scorer. Skip empty queues.
- Only the coordinator writes checked tracker changes. Use tracker-reconciler proposals and hold ID conflicts.
- Follow docs/RECEIPTS.md before retrying. Missing or ambiguous evidence means hold. Require fresh approval for the specific job.
