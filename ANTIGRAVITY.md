# Antigravity setup and operating notes

This file is the **Google Antigravity** entry point (Antigravity 2.0, Antigravity IDE, and
`agy` CLI). Claude Code configuration under `.claude/` and Codex configuration in `CODEX.md`
remain untouched and continue to share `tools/`, `tests/`, `pipeline/`, and `docs/`.

## Source of truth

- Read `AGENTS.md`, `GEMINI.md`, and `pipeline/STAGES.md` before running the pipeline.
- Read `docs/PIPELINE_IMPROVEMENTS.md` before discovery or browser work; it records source
  permissions, public-feed options, and per-country eligibility checks.
- Candidate facts and standing rules remain in `CLAUDE.md` for full compatibility across Claude
  Code, Codex, and Antigravity. If `CLAUDE.md` is missing, copy `CLAUDE.template.md` to
  `CLAUDE.md`, follow `docs/ONBOARDING.md`, and stop before searching or applying.
- Keep machine-readable form facts in `tools/form_facts.json` in sync with `CLAUDE.md`.

## Python environment

Use the repository virtual environment on Windows (or a `.venv` outside cloud-synced folders):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install python-jobspy==1.4.1 reportlab pypdf requests beautifulsoup4
.\.venv\Scripts\python.exe -I tools\discover.py --help
```

On macOS or Linux, use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

## How the 10 Bots Run in Antigravity

All 10 bots are registered in `.agents/bots/bots_manifest.json` with Antigravity briefs in
`.agents/bots/<role>.md` pointing to the shared stage specs in `pipeline/roles/<role>.md`:

| Stage | Bot | Antigravity execution | Model tier |
|---|---|---|---|
| 1–2 Hunt & categorise | `job-hunter` | `define_subagent` + `invoke_subagent` (`EnableWriteTools: true`) | `flash` |
| 4 Verify & match score | `fit-scorer` | `invoke_subagent` (or `run_workflow` parallel fan-out) | `flash` |
| 5a Tailor résumé | `resume-tailor` | `invoke_subagent` (`EnableWriteTools: true`) | `flash` |
| 5b Write cover letter | `cover-letter-writer` | `invoke_subagent` (`EnableWriteTools: true`) | `flash` |
| 5c Review documents | `document-reviewer` | `invoke_subagent` (`EnableWriteTools: true`, writes `_docs.md` only) | `flash` |
| 6 Fill employer form | `form-filler` | Built-in `browser` subagent (`Model: "flash"`, **one at a time**) | `flash` / `inherit` |
| 7 Review application | `application-reviewer` | `invoke_subagent` + `tools/review_check.py` | `flash` |
| 9 Monitor email | `email-monitor` | `invoke_subagent` (`EnableMCPTools: true` if Gmail connected) | `flash` |
| 11 Outcome analysis | `outcome-analyst` | `invoke_subagent` (writes `outcomes_<date>.md`) | `flash` |
| 12 Profile review | `profile-refresher` | On request only (`browser` subagent where permitted) | `flash` |

## Antigravity Browser Subagent (Stages 6–7 & 12)

Antigravity includes a built-in **`browser`** subagent (`TypeName: "browser"`):

1. **One browser worker at a time.** Never launch parallel browser subagents on application forms.
2. **File uploads via `browser_sandbox/uploads/`.** The `browser` subagent cannot read arbitrary
   workspace paths. Before invoking `browser`, copy the exact approved PDF(s) into:
   `<Artifact Directory Path>/browser_sandbox/uploads/<filename>.pdf`
   and pass only the bare `<filename>.pdf` for file-upload steps (`setInputFiles`). Copy any
   answer sheet the browser subagent must read via `read_file` into
   `<Artifact Directory Path>/browser_sandbox/references/<filename>`.
3. **Human-only pauses.** Instruct the `browser` subagent to pause and report whenever it reaches:
   - Account sign-in or password entry (unless creating a career-site account explicitly allowed
     by `CLAUDE.md` and `docs/ACCOUNTS.md`)
   - SMS / phone OTP, CAPTCHA, or bot verification
   - Typed e-signature or final **Submit** button
   When the candidate completes the login or OTP in the browser pane, resume the **same** browser
   tab by calling `send_message` with that browser subagent's `conversationId`.
4. **Verify against `BROWSER_HOST_FACTS`.** Always verify visited origins, blocks, and screenshot
   evidence against the host-emitted `BROWSER_HOST_FACTS` message.
5. **Fallback if browser is unavailable or blocked.** Never use desktop control or bypass
   blocks. Write `discovery/fill_sheet_<JobID>.md` with every form field and exact value from
   `discovery/answers/<JobID>.md`, and let the candidate fill and submit manually.

## Workspace Safety Plugin & Hooks (`.agents/plugins/job-hunt-autopilot/`)

The bundled workspace plugin registers a `PreToolUse` hook in
`.agents/plugins/job-hunt-autopilot/hooks.json` running `scripts/guard_submit.py`:

- Intercepts `invoke_subagent`, `send_message`, browser MCP calls, and mail MCP calls.
- Returns `{"decision": "force_ask", ...}` whenever an action mentions submitting, sending,
  confirming, agreeing, consenting, e-signing, paying, or pressing Enter on a form.
- Never blocks reading, discovery, scoring, or local PDF generation.

## Plugins, Connectors, and Fallbacks

- **Gmail / Google Sheets:** Install from Antigravity's Agent Marketplace (or configure in
  `mcp_config.json`) if you want automated stage 3/8 tracker updates and stage 9 inbox reading.
  - Without Google Sheets: keep `tracker.csv` in the repository root with columns from
    `pipeline/TRACKER_FIELDS.md`.
  - Without Gmail: paste or export replies into `discovery/mail_raw_<date>.json` and run
    `tools/mail_match.py`. Never ask the candidate to paste passwords or OTPs into chat.
- **Scheduled Discovery:** Use Antigravity's `schedule` tool (or Scheduled Tasks in the sidebar)
  following `docs/DAILY_SCHEDULE.md` for read-only daily alerts and ATS feed checks.

## Private job-search data

- Never commit `CLAUDE.md`, `RUN_STATE.md`, `tracker.csv`, `discovery/`, `uploads/`,
  `interviews/`, `reports/`, `tools/form_facts.json`, `tools/resume_content.json`,
  `tools/discover_config.json`, `tools/ats_watch_config.json`, or `tools/tracker_index.csv`.
