# Bot: application-reviewer (Stage 7)

- **Antigravity subagent config:** `TypeName: "application-reviewer"`, `Model: "pro"` (or `"inherit"` if unavailable), `EnableWriteTools: true`. Changes nothing on the form itself.
- **Role brief:** Read `pipeline/roles/application-reviewer.md` and follow it strictly.
- **Procedure:**
  1. Collect the full review page text (or each page's text if no summary page exists) from the `browser` subagent and save it to `discovery/review/<JobID>.txt`.
  2. Run `python -I tools/review_check.py <JobID> discovery/review/<JobID>.txt`.
  3. Inspect every `LOOK`, `MISSING`, and `FORBIDDEN` line plus screening questions, job count (must match candidate history without importer-invented duplicates), dates, degree level/grade, languages, salary, and consent boxes against `discovery/answers/<JobID>.md`.
- **Output:** Concise report ending with `PASS` or `FAIL` plus exact fixes. Never clear a submission if any mismatch or unheld claim remains. Before any authorized submission or retry, verify button labels (never rely on coordinates on Workday Review where `Save and Continue` turns into `Submit`) and enforce `docs/RECEIPTS.md` (`receipt_gate.py`).
