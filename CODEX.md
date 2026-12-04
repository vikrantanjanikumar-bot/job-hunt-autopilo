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
- Without a mail connector, ask the candidate to paste or export replies.
- Never type passwords or one-time codes, create accounts, send email, or submit an application
  without the consent rule in `CLAUDE.md`.
- Use scheduled tasks for discovery, alerts and reports only when their local files and tools are
  available. Local desktop runs need the app/computer available; a cloud run does not inherit a
  signed-in local browser. Keep any browser application step attended and candidate-controlled.
