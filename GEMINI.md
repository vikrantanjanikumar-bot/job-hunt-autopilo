# Job Hunt Autopilot (Google Antigravity)

First-run setup: read docs/SETUP_INVENTORY.md, run python -I tools/setup_doctor.py, and offer the candidate installation or connection steps for missing selected capabilities. Recheck before live work.

Always read `AGENTS.md`, `ANTIGRAVITY.md`, `CLAUDE.md`, and `pipeline/STAGES.md` before starting a job-search task.

Before editing any file, the tracker or git history, read [`docs/MAINTAINING.md`](docs/MAINTAINING.md): one operator at a time, append-only logs, no deletion, no history rewriting.

How to run each step (commands, browser technique, uploads, fallbacks): [`docs/OPERATOR_PLAYBOOK.md`](docs/OPERATOR_PLAYBOOK.md).

- Candidate facts and standing rules live in `CLAUDE.md` and `tools/form_facts.json` (shared across Claude Code, Codex, and Antigravity).
- If `CLAUDE.md` is missing, copy `CLAUDE.template.md` to `CLAUDE.md`, follow `docs/ONBOARDING.md`, and stop before searching or applying.
- All 13 Antigravity subagent bots live in `.agents/bots/` (registry: `.agents/bots/bots_manifest.json`) and follow the shared role briefs in `pipeline/roles/`.
- Browser application filling uses Antigravity's built-in `browser` subagent one job at a time, staging upload PDFs under `<Artifact Directory Path>/browser_sandbox/uploads/` and stopping before Submit, logins, CAPTCHAs, SMS codes, and e-signatures.
- The workspace safety plugin `.agents/plugins/job-hunt-autopilot/` runs a `PreToolUse` hook (`scripts/guard_submit.py`) to ask for confirmation before any submit, consent, e-sign, or outbound email action.

- Follow the 13 roles in ANTIGRAVITY.md. Run jd-verifier before fit-scorer. Skip empty queues.
- Only the coordinator writes checked tracker changes. Use tracker-reconciler proposals and hold ID conflicts.
- Follow docs/RECEIPTS.md before retrying. Missing or ambiguous evidence means hold. Require fresh approval for the specific job.

## Current workflow

Before document generation, use `tools/prepack_gate.py` with verified live status, duplicate evidence, confirmed blockers and the candidate's configured pay floor. Unknown pay is allowed; unknown live or duplicate evidence needs review. Use per-job claims for parallel applications. Check receipts before retrying. Each operator uses native tools and performs one factual document check and one form read-back. Follow the candidate's current authorizations and platform requirements. This section supersedes older instructions requiring duplicate review steps or a global application lock.
