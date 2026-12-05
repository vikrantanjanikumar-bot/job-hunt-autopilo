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

## Codex limitations and fallbacks

- Codex Desktop may provide browser or computer-use access, depending on app version, enabled
  connectors and permissions. Use only the candidate-visible, signed-in session and only where
  the site allows the access pattern. Without an available permitted browser tool, write a fill
  sheet under `discovery/` and stop before entering or submitting a form.
- Without a Sheets connector, keep the tracker in `tracker.csv`.
- Without a mail connector, ask the candidate to export application replies; the candidate
  handles verification messages themselves. Never ask them to paste a password or one-time code
  into chat.
- Create and verify employer-site accounts only under the scoped authorization and safeguards in
  `docs/CODEX_ACCOUNT_SETUP.md`. Never expose or log passwords or one-time codes. Email sending
  and application submission remain separate actions with their own approval rules.
- Use scheduled tasks for discovery, alerts and reports only when their local files and tools are
  available. Local desktop runs need the app/computer available; a cloud run does not inherit a
  signed-in local browser. Keep any browser application step attended and candidate-controlled.
