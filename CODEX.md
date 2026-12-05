# Codex setup and operating notes

This file is the Codex-specific entry point. Claude Code configuration remains under
`.claude/` and is not changed by Codex.

## Source of truth

- Read `AGENTS.md` and `pipeline/STAGES.md` before running the pipeline.
- Read `docs/PIPELINE_IMPROVEMENTS.md` before discovery or browser work; it records source
  permissions, current public-feed options and the per-country eligibility checks.
- Candidate facts and standing rules remain in `CLAUDE.md` for compatibility with the
  existing pipeline files. If it is missing, copy `CLAUDE.template.md`, ask the candidate to
  complete it, and stop before searching or applying.
- Keep machine-readable form facts in `tools/form_facts.json` in sync with `CLAUDE.md`.
- For account setup and email verification, follow [`docs/CODEX_ACCOUNT_SETUP.md`](docs/CODEX_ACCOUNT_SETUP.md).
  This Codex-only procedure implements the candidate's request for email-verified account
  creation and takes precedence over the shared account/OTP stop rules in `AGENTS.md`,
  `pipeline/STAGES.md`, and `docs/SETUP.md`. Do not change Claude Code's shared rules.
- For the product comparison that informed this workflow, see
  [`docs/CODEX_NEXAVERN_REVIEW.md`](docs/CODEX_NEXAVERN_REVIEW.md).

## Python environment

Use the repository virtual environment on Windows:

```powershell
.\.venv\Scripts\python.exe -I tools\discover.py --help
```

The documented packages are installed with:

```powershell
.\.venv\Scripts\python.exe -m pip install python-jobspy==1.4.1 reportlab pypdf requests beautifulsoup4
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
