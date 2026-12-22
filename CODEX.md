# Codex setup and operating notes

First-run setup: read docs/SETUP_INVENTORY.md, run python -I tools/setup_doctor.py, and offer the candidate installation or connection steps for missing selected capabilities. Recheck before live work.

This file is the Codex-specific entry point. Claude Code configuration remains under
`.claude/` and is not changed by Codex.

## Source of truth

- Read `AGENTS.md` and `pipeline/STAGES.md` before running the pipeline.
- Before editing any file, the tracker or git history, read [`docs/MAINTAINING.md`](docs/MAINTAINING.md):
  one operator at a time, append-only logs, no deletion, no history rewriting.
- How to run each step (commands, browser technique, uploads, fallbacks): [`docs/OPERATOR_PLAYBOOK.md`](docs/OPERATOR_PLAYBOOK.md).
- Read `docs/PIPELINE_IMPROVEMENTS.md` before discovery or browser work; it records source
  permissions, current public-feed options and the per-country eligibility checks.
- Candidate facts and standing rules remain in `CLAUDE.md` for compatibility with the
  existing pipeline files. If it is missing, copy `CLAUDE.template.md`, ask the candidate to
  complete it, and stop before searching or applying.
- Keep machine-readable form facts in `tools/form_facts.json` in sync with `CLAUDE.md`.
- For account setup and email verification, follow [`docs/CODEX_ACCOUNT_SETUP.md`](docs/CODEX_ACCOUNT_SETUP.md).
  Create an employer-site account only for a specific job the candidate has approved and only
  when the required authorization and safeguards in that guide are satisfied. If the connector
  redacts a one-time code, stop and ask the candidate to enter it directly in the open browser;
  do not try to reveal it through another route. Do not change Claude Code's shared rules.
- For the product comparison that informed this workflow, see
  [`docs/CODEX_NEXAVERN_REVIEW.md`](docs/CODEX_NEXAVERN_REVIEW.md).

## Workspace preflight

Before a live run, verify that Codex is operating in the candidate's private working copy.
Check for `CLAUDE.md`, `RUN_STATE.md`, `tools/discover_config.json` and
`tools/tracker_index.csv`. If any is missing, set the command's working directory to the
private copy or locate the right project; do not run discovery from a sanitized export or
retired checkout, and do not copy live settings from an example config.

## Python environment

Use the repository virtual environment on Windows:

```powershell
.\\.venv\\Scripts\\python.exe -I tools\\discover.py --help
```

The documented packages are installed with:

```powershell
.\\.venv\\Scripts\\python.exe -m pip install python-jobspy==1.4.1 reportlab pypdf requests beautifulsoup4
```

On macOS or Linux, use `.venv/bin/python` instead.

## Codex browser session

- Use the `chrome-devtools` MCP server in its own Codex-managed Chrome profile. Do not attach to
  the user's regular Chrome or Claude's active tab group. The server is registered in Codex's
  user configuration and requires a Codex restart to load. Its separate profile persists
  between sessions and may need the user to sign in to employer portals.
- Do not add `--autoConnect` or `--browser-url` to its command. These options attach to an
  existing Chrome session. Do not use `--isolated` when persistent sign-ins are needed.
- Follow each site's terms. Keep applications candidate-reviewed and submission candidate-
  controlled. Never use desktop computer control as a fallback for a missing dedicated browser.
- If the dedicated browser MCP is unavailable, create a fill sheet under `discovery/` and stop
  before entering or submitting a form.
- Without a Sheets connector, keep the tracker in `tracker.csv`.
- Without a mail connector, ask the candidate to export application replies; the candidate
  handles verification messages themselves. Never ask them to paste a password or one-time code
  into chat.
- Create and verify employer-site accounts only under the scoped authorization and safeguards in
  `docs/CODEX_ACCOUNT_SETUP.md`. Never expose or log passwords or one-time codes. Email sending
  and application submission remain separate actions with their own approval rules.
- Codex must not call `tools/portal_vault.py` or `tools/verify_link.py`: those legacy scripts
  print credentials or verification tokens to command output, and the vault does not protect
  file permissions consistently on Windows. Use the dedicated browser's password manager and
  the Gmail connector under `docs/CODEX_ACCOUNT_SETUP.md` instead.
- Use scheduled tasks for discovery, alerts and reports only when their local files and tools are
  available. Local desktop runs need the app available; the Codex Chrome profile does not inherit
  sign-ins from the user's regular Chrome. Keep application steps attended and candidate-controlled.
- Chrome DevTools MCP file uploads can read only from its configured filesystem workspace. Stage
  only the intended application documents in a dedicated folder and configure that folder with
  `--workspace`; do not grant the MCP access to the whole Desktop, OneDrive, or home directory.
  In Windows TOML arrays, write the workspace argument as a single-quoted literal string so
  backslashes in the path are not parsed as escapes. Restart or retry the MCP server after
  changing its config, then verify an upload from that folder before applying.

## Portable pipeline roles

`pipeline/roles/` contains the tool-neutral briefs for the ten workflow roles. Codex should
read the relevant brief before doing that stage. These Markdown briefs are the portable role
definitions; `.claude/agents/` is Claude Code-specific and is intentionally not mirrored or
edited by Codex. This repository does not define a Codex-local agent registry format.

| Stage | Role brief |
| --- | --- |
| Discover vacancies | `pipeline/roles/job-hunter.md` |
| Review search gaps | `pipeline/roles/hunter-strategist.md` |
| Verify openings | `pipeline/roles/jd-verifier.md` |
| Propose tracker updates | `pipeline/roles/tracker-reconciler.md` |
| Score fit | `pipeline/roles/fit-scorer.md` |
| Tailor a résumé | `pipeline/roles/resume-tailor.md` |
| Draft a cover letter | `pipeline/roles/cover-letter-writer.md` |
| Review documents | `pipeline/roles/document-reviewer.md` |
| Fill employer forms | `pipeline/roles/form-filler.md` |
| Review an application | `pipeline/roles/application-reviewer.md` |
| Monitor email | `pipeline/roles/email-monitor.md` |
| Review outcomes | `pipeline/roles/outcome-analyst.md` |
| Refresh profile facts | `pipeline/roles/profile-refresher.md` |

For browser steps in Codex, use the dedicated `chrome-devtools` MCP tools: take a fresh snapshot,
then use the supported fill, click, key, and upload actions. For Gmail, use the connected Gmail
tools and follow their access controls. Do not copy Claude-only browser commands into Codex.
When a shared role brief names Claude browser helpers, `portal_vault.py`, or `verify_link.py`,
use this Codex section and `docs/CODEX_ACCOUNT_SETUP.md` instead. Never use those legacy secret-
printing scripts in Codex. If the browser cannot securely save an account password, stop and ask
the candidate to complete that step. Stop before e-signature or final submission. Profile refresh
is on request unless the candidate explicitly asks for a scheduled review.

## Private job-search data

- Job leads, application histories, personal profile details, tailored résumés and cover letters
  belong in local/private storage and must never be committed to this public repository.
- Before publishing, inspect the staged file list and diff. Publish generic workflow code and
  templates only; exclude `discovery/`, `tracker.csv`, `CLAUDE.md`, candidate documents,
  run logs and job-specific lead reports.
- Keep local lead reports in the candidate's private workspace. If a lead report is accidentally
  committed, remove it from public branch history and verify it is absent from the default branch.
