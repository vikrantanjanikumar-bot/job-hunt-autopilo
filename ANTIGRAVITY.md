# Antigravity setup and operating notes

This file is the **Google Antigravity** entry point (Antigravity 2.0, Antigravity IDE, and
`agy` CLI). Claude Code configuration under `.claude/` and Codex configuration in `CODEX.md`
remain untouched and continue to share `tools/`, `tests/`, `pipeline/`, and `docs/`.

## Source of truth

- Read `AGENTS.md`, `GEMINI.md`, and `pipeline/STAGES.md` before running the pipeline.
- Before editing any file, the tracker or git history, read [`docs/MAINTAINING.md`](docs/MAINTAINING.md):
  one operator at a time, append-only logs, no deletion, no history rewriting.
- How to run each step (commands, browser technique, uploads, fallbacks): [`docs/OPERATOR_PLAYBOOK.md`](docs/OPERATOR_PLAYBOOK.md).
- Read `docs/PIPELINE_IMPROVEMENTS.md` before discovery or browser work; it records source
  permissions, public-feed options, and per-country eligibility checks.
- Candidate facts and standing rules remain in `CLAUDE.md` for full compatibility across Claude
  Code, Codex, and Antigravity. If `CLAUDE.md` is missing, copy `CLAUDE.template.md` to
  `CLAUDE.md`, follow `docs/ONBOARDING.md`, and stop before searching or applying.
- Keep machine-readable form facts in `tools/form_facts.json` in sync with `CLAUDE.md`.

## First-time Antigravity quick setup

Run these steps once on a clean checkout so discovery, PDF builds, ATS file uploads, and email
verification work out of the box:

1. **Facts & rules (`CLAUDE.md` + `tools/form_facts.json`):** Copy `CLAUDE.template.md` and the
   `*.example.json` files in `tools/`, then run onboarding (`docs/ONBOARDING.md`).
2. **Python venv:** Set up `.venv` (or a folder outside cloud sync) as shown below and verify
   `tools\discover.py --help`.
3. **Marketplace plugins (recommended):** Install **Gmail**, **Google Drive**, and
   **Google Sheets** from Antigravity's Agent Marketplace if you want automated tracker updates,
   Stage 9 reply checks, and automated employer email verification (`tools/verify_link.py`).
4. **`chrome-devtools` MCP for protected ATS file uploads (recommended):** Install Node.js LTS
   (`winget install OpenJS.NodeJS.LTS` on Windows, or Homebrew/nvm on macOS/Linux), add the server
   below to your Antigravity `mcp_config.json`, and restart Antigravity once:

   ```json
   "chrome-devtools": {
     "command": "npx",
     "args": [
       "-y",
       "chrome-devtools-mcp@latest",
       "--workspace",
       "<PATH_TO_REPO>/uploads"
     ]
   }
   ```

   On Windows, use `"command": "npx.cmd"` (or `"C:\\Program Files\\nodejs\\npx.cmd"`) so PowerShell
   ExecutionPolicy does not block `npx.ps1`. Scoping `--workspace` to `<PATH_TO_REPO>/uploads` lets
   `upload_file` attach tailored résumé and cover letter PDFs directly on portals where the built-in
   browser sandbox blocks uploads.
   *(Optional `--autoConnect` for Google Sign-In:* If you want `"Sign in with Google"` and your
   existing Chrome cookies inside `chrome-devtools` on Chrome `144+`, keep Chrome open with
   `chrome://inspect/#remote-debugging` turned **on** and add `"--autoConnect"` to `args` above;
   otherwise keep the default isolated profile and use email + password via `tools/portal_vault.py`
   or LinkedIn sign-in.)

## Python environment

Use the repository virtual environment on Windows (or a `.venv` outside cloud-synced folders):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install python-jobspy==1.4.1 reportlab pypdf requests beautifulsoup4
.\.venv\Scripts\python.exe -I tools\discover.py --help
```

On macOS or Linux, use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

## How the 13 Bots Run in Antigravity

All 13 bots are registered in `.agents/bots/bots_manifest.json` with Antigravity briefs in
`.agents/bots/<role>.md` pointing to the shared stage specs in `pipeline/roles/<role>.md`:

| Stage | Bot | Antigravity execution | Model tier |
|---|---|---|---|
| 1–2 Hunt & categorise | `job-hunter` | `define_subagent` + `invoke_subagent` (`EnableWriteTools: true`) | `flash` |
| 2b Strategy | `hunter-strategist` | Coverage failure or weekly review, proposals only | `pro` / `inherit` |
| 3/9b Tracker | `tracker-reconciler` | Propose changes only | `flash` |
| 4a Verify | `jd-verifier` | Verify official openings and duplicates | `pro` / `inherit` |
| 4b Score | `fit-scorer` | Verified evidence only | `pro` / `inherit` |
| 5a Tailor résumé | `resume-tailor` | `invoke_subagent` (`EnableWriteTools: true`) | `flash` |
| 5b Write cover letter | `cover-letter-writer` | `invoke_subagent` (`EnableWriteTools: true`) | `flash` |
| 5c Review documents | `document-reviewer` | `invoke_subagent` (`EnableWriteTools: true`, writes `_docs.md` only) | `pro` / `inherit` |
| 6 Fill employer form | `form-filler` | Built-in `browser` subagent or `chrome-devtools` MCP (**one at a time**) | `flash` |
| 7 Review application | `application-reviewer` | `invoke_subagent` + `tools/review_check.py` | `pro` / `inherit` |
| 9 Monitor email | `email-monitor` | `invoke_subagent` (`EnableMCPTools: true` if Gmail connected) | `flash` |
| 11 Outcome analysis | `outcome-analyst` | `invoke_subagent` (writes `outcomes_<date>.md`) | `flash` |
| 12 Profile review | `profile-refresher` | On request only (`browser` subagent where permitted) | `flash` |

Routine discovery, tailoring, mail classification, tracker proposals, and UI form entry run on
`flash`; strategy, JD verification, evidence-gated scoring, and critical document/form reviews use
the strongest supported reasoning tier (`pro`, or `inherit` if `pro` is unavailable).

## Antigravity Browser Subagent & `chrome-devtools` MCP (Stages 6–7 & 12)

Antigravity includes a built-in **`browser`** subagent (`TypeName: "browser"`), and can also use a
configured **`chrome-devtools`** MCP server scoped to `uploads/`:

1. **One browser worker at a time.** Never launch parallel browser sessions on application forms.
2. **File uploads via `browser_sandbox/uploads/` (built-in `browser`) or `--workspace` (`chrome-devtools`):**
   - When using the built-in `browser` subagent, copy the exact approved PDF(s) into:
     `<Artifact Directory Path>/browser_sandbox/uploads/<filename>.pdf`
     and pass only the bare `<filename>.pdf` for file-upload steps (`setInputFiles`). Copy any
     answer sheet the browser subagent must read via `read_file` into
     `<Artifact Directory Path>/browser_sandbox/references/<filename>`.
   - On authenticated ATS portals (such as SAP SuccessFactors, Workday, or Taleo), the built-in
     `browser` sandbox may block file uploads on protected origins (`NAVIGATION_NEEDS_PERMISSION`).
     When that happens, switch that tab to the configured **`chrome-devtools` MCP** server (with
     `--workspace` pointed strictly at `<PATH_TO_REPO>/uploads`) and use `upload_file` rather
     than asking the candidate to upload files manually.
3. **Avoid `"Sign in with Google"` in automated browsers.** Google OAuth blocks CDP/automated
   browsers (`"This browser or app may not be secure"`). When `Career-site accounts: ALLOWED` is set
   in `CLAUDE.md` (`docs/ACCOUNTS.md`), create or sign in with an **employer email + password**
   (`tools/portal_vault.py` + `tools/verify_link.py` + `gmail` CLI). Otherwise let the candidate
   sign in directly via **LinkedIn** or email/password in the browser window.
4. **Audit auto-parsed skills before saving.** After uploading a résumé on ATS portals (especially
   SuccessFactors), expand `Skills`, remove any parser-invented or unverified skill chips, and clear
   the skill-search box before clicking `Save`.
5. **Human-only pauses & receipt gate.** Pause and report whenever a form reaches:
   - Existing candidate sign-in when `Career-site accounts` is not allowed
   - SMS / phone OTP, CAPTCHA, or bot verification
   - Typed e-signature or final **Apply / Submit** button (unless explicit consent/submit rules allow)
   On Workday Review pages, never click the bottom CTA by coordinates (`Save and Continue` becomes
   `Submit` on Review); inspect the exact button text/ref first. Check posted pay against
   `CLAUDE.md` before the first click, run one Indeed Apply session at a time, and keep Phenom
   upload filenames under 55 characters. Before any authorized submit or retry, follow
   `docs/RECEIPTS.md` (`tools/receipt_gate.py begin`, `consume`, and `check --connector`).
   When `tools/apply_queue.py` exists in the workspace, pull work with `apply_queue.py next --n 10`
   and record `add` / `done` / `hold` / `open` alongside tracker updates (lock holder only).
   When the candidate completes login or OTP in the browser pane, resume the **same** browser tab
   by calling `send_message` with that browser subagent's `conversationId`.
6. **Verify against `BROWSER_HOST_FACTS`.** Always verify visited origins, blocks, and screenshot
   evidence against the host-emitted `BROWSER_HOST_FACTS` message when using the `browser`
   subagent (or inspect live `take_snapshot` / `evaluate_script` output when using `chrome-devtools`).
7. **Fallback if browser is unavailable or blocked.** Never use desktop control or bypass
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

- **Gmail / Google Drive / Google Sheets:** Install from Antigravity's Agent Marketplace (or
  configure in `mcp_config.json`) if you want automated stage 3/8 tracker updates, stage 6 email
  verification (`tools/verify_link.py`), and stage 9 inbox reading.
  - On Windows PowerShell with the `gmail` plugin CLI, run bare commands such as
    `gmail readonly search "<query>" --max 5` and `gmail readonly get <id>` directly without
    piping to POSIX tools (`grep`, `awk`), or use `python -I tools/alert_import.py --from-gmail`
    to feed `discover.py --extra`.
  - With the `gsheets` plugin CLI connected, prefer `gsheets mutate batch <ID> -f requests.json`
    (using `"data": [[...]]`) for clean tracker merges without CSV escaping errors.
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

## Coordinator checks

Use the manifest as configuration, and record actual model availability separately.
Follow pipeline/roles/job-hunter.md for the five queues and escalation criteria.
Run verification before scoring each opening. Parallel work may span independent jobs.
Use tools/tracker_preflight.py immediately before a proposed update with a fresh read
of the target row. Pass two JSON objects on stdin as expected and current, each with
job_id, employer, role, requisition (empty if unknown), and values (the old cells).
Any failure holds the write. Confirm evidence separately and read back after writing.

- Follow the 13 roles in ANTIGRAVITY.md. Run jd-verifier before fit-scorer. Skip empty queues.
- Only the coordinator writes checked tracker changes. Use tracker-reconciler proposals and hold ID conflicts.
- Follow docs/RECEIPTS.md before retrying. Missing or ambiguous evidence means hold. Require fresh approval for the specific job.
