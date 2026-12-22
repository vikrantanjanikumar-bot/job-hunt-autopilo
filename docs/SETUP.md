# What to install

Start with [SETUP_INVENTORY.md](SETUP_INVENTORY.md) for the complete capability inventory, local setup doctor and verification steps. Ask the candidate which optional tools to enable.

Read [FIELD_GUIDE.md](FIELD_GUIDE.md) for setup lessons, the optional submit guard, and features outside this public snapshot.

The agent walks you through this list on the first run. For each item it runs the check and
tells you what is missing. Install what is missing, then say "done" and it checks again.

Then read [FIELD_GUIDE.md](FIELD_GUIDE.md): packages, the submit guard, known traps and what is not
published yet.

## 1. Agent app and browser access

### Codex

Open the repository in Codex. It follows `AGENTS.md`; read `CODEX.md` for the Codex-specific
Python command, browser MCP setup and fallbacks. Codex uses the portable role briefs and does not
need Anthropic's Claude Code plugin or Claude-specific agent files. Claude Code continues to use
`CLAUDE.md` and `.claude/` exactly as before.

For browser assistance, use the dedicated `chrome-devtools` MCP server in its Codex-managed
Chrome profile, as described in `CODEX.md`. It does not attach to the user's regular Chrome or
Claude's Chrome session. Configure a narrow upload workspace for application documents. If the
MCP server is unavailable, create a fill sheet and let the candidate complete the form manually;
do not fall back to desktop control.

### Google Antigravity

Open the repository in Antigravity (`ANTIGRAVITY.md` and `GEMINI.md` apply alongside `AGENTS.md`).
Antigravity loads `.agents/` automatically without overwriting `.claude/` or `CODEX.md`:

- **Browser uploads on protected ATS portals:** Install Node.js LTS and configure
  `chrome-devtools-mcp@latest` in `mcp_config.json` with `--workspace "<PATH_TO_REPO>/uploads"`
  (full JSON snippet and OAuth/SuccessFactors notes in [`../ANTIGRAVITY.md`](../ANTIGRAVITY.md)).
- **Gmail / Drive / Sheets:** Install the **Gmail**, **Google Drive**, and **Google Sheets**
  plugins from Antigravity's Agent Marketplace (for Stage 3/8 tracker updates, Stage 6 email
  verification via the approved browser workflow, and Stage 9 reply monitoring).

### Claude Code

- **Claude Code** desktop app (or the CLI). Check: open this folder in it and ask "what is in
  this folder?".
- **Claude in Chrome** is Claude-specific. If using it, sign in with the same account as
  Claude Code and check that the agent can list tabs. Keep the relevant tab group open during
  authorized browser work; the extension may need signing in again after a browser restart.
- **Codex browser access** uses the configured `chrome-devtools` MCP server in its separate
  profile. Check the setup in `CODEX.md`; it does not inherit sign-ins from your regular Chrome.
  Do not install Claude's browser extension for Codex or use desktop control as a fallback.

## 2. Python

- Python 3.10 or newer. Check `python --version`.
- Create a virtual environment outside synced folders. Use the commands in
  [SETUP_INVENTORY.md](SETUP_INVENTORY.md) for your operating system.
- Install requests, beautifulsoup4, reportlab and pypdf in that environment for the
  default discovery and document checks. Install python-jobspy only for a permitted
  source and the local Gmail API libraries only if choosing that integration.
- Run the setup doctor with the same interpreter. It checks local files and packages
  without reading credentials or contacting external services.

## 3. Connectors (MCP)

Add each in the app's connector settings and sign in. Each one switches on a stage. If you
skip one, the manual fallback applies.

| Connector | Enables | Required? | Manual fallback |
|---|---|---|---|
| Firecrawl | reading job pages and careers sites (stages 1, 4) | optional | the browser reads the page. Use only with explicit approval for any charges; public feeds and local readers are alternatives. |
| Gmail | alerts, replies, follow-up drafts (stage 9) | optional | you paste replies into the chat. Drafts only; the agent never sends. |
| Google Sheets | the tracker (stages 3, 8) | optional | the agent keeps `tracker.csv` in this folder. |
| Google Drive | run reports and backups | optional | reports stay in this folder. |
| Indeed integration | searching without a browser, only when Indeed expressly permits that integration for your account and use (stage 1) | optional | saved alerts and manual search. |

Check each one: ask the agent for one small read, such as "read the first row of my tracker"
or "list my last three emails".

## 3a. Job source permissions and safer discovery

Read [`PIPELINE_IMPROVEMENTS.md`](PIPELINE_IMPROVEMENTS.md) before running discovery. A working scraper or browser bot does not mean that a site permits automated access. LinkedIn and Indeed restrict unauthorized automation; use their saved job alerts and normal candidate-facing workflows unless the platform has authorized the exact integration. Current Naukri India terms were not independently available during the latest source review, so do not assume JobSpy access is permitted there.

For a target-company list, prefer documented published-job feeds where available (Greenhouse, Lever and Ashby), or read the employer careers page. Use a feed to discover and verify the canonical posting; send the candidate to the employer's application form. Do not use employer-only API keys or submission endpoints to apply. Do not use proxies, retries, browser extensions or other tools to get around a block, login, CAPTCHA or rate limit. If access is denied or source terms are unclear, switch to saved alerts or manual review.

Keep connector keys outside Git. Never send a résumé or candidate facts to a third-party API unless the candidate has approved that service and its data handling.

## 3b. Skills and plugins

**Comes with the repo (nothing to install).** Claude Code picks these up when you open the folder.

| Skill | What it holds |
|---|---|
| `job-pipeline` | the 12-stage procedure and gates (`pipeline/STAGES.md`) |
| `daily-job-run` | the daily run (`pipeline/DAILY_RUN.md`) |
| `interview-prep` | one-file interview pack (`pipeline/INTERVIEW_PREP.md`) |
| `follow-up-and-outcomes` | outcomes, follow-up drafts, what works (`pipeline/FOLLOW_UP.md`) |

The conversion workflow also includes `pipeline/NETWORKING.md` (weekly, candidate-sent referral
and recruiter outreach) and `pipeline/TRACKER_FIELDS.md` (channel and funnel measures). Keep
contacts and live tracker data in private files.

Reference docs: `docs/FIT_SCORING.md` (how the match score is built) and `docs/PORTAL_NOTES.md`
(what each kind of portal does).

The 13 roles in `pipeline/roles/`: hunter-strategist, jd-verifier, tracker-reconciler, application-reviewer, cover-letter-writer, document-reviewer,
email-monitor, fit-scorer, form-filler, job-hunter, outcome-analyst, profile-refresher,
resume-tailor.
Check: type `/agents` and see them listed; ask "list your skills" and see the four above.

**Install Anthropic's public skills.**

1. In Claude Code run: `/plugin marketplace add anthropics/skills`
2. Run `/plugin` to browse the marketplace and install the packs you want:
   - document skills: **pdf**, **docx**, xlsx, pptx
   - example skills such as **skill-creator**
3. Check: ask "list your skills". The installed ones appear by name.

The Claude desktop app also ships some skills built in; they appear as `anthropic-skills:...`
(for example `anthropic-skills:pdf`). Claude in Chrome guidance and Google Workspace support
come with the app and its connectors, so there is nothing separate to install for them.

| Skill | Used for | Required? |
|---|---|---|
| pdf | reading old résumés in PDF | optional if the agent cannot read PDF directly |
| docx | reading old résumés in Word | optional if the agent cannot read Word directly |
| chrome-browser (built in) | working in Claude in Chrome: new tabs, permissions, when to stop | required for stages 6-8, 12 (comes with the app) |
| google-workspace (built in) | creating or editing Sheets and Docs (tracker, reports) | optional |
| xlsx, pptx | spreadsheets and slide decks | optional |
| skill-creator | writing your own skills | optional |
| schedule | cloud scheduled tasks. These run without your computer, so they cannot use your signed-in browser. Use the local **Scheduled** tasks in section 6 for browser work. | optional |

**Adding connectors and plugins**

- Open the chosen agent's connector or MCP settings. Add only the selected service and
  complete its official sign-in flow. Verify a minimal read operation afterward.
- For Firecrawl, review its current plan and permissions first. It is optional. Store any
  API key in the agent's secret configuration, never in Git, chat or a shell command.
- In Claude Code, use `/mcp` to inspect connections and `/plugin` to inspect installed
  plugins. In Codex, use `codex mcp list` when the CLI is installed.
- See [SETUP_INVENTORY.md](SETUP_INVENTORY.md) for browser, skill and connector checks.

## 4. Job-board accounts

You sign in yourself, in Chrome. Use the approved account workflow in ACCOUNTS.md. Never paste passwords or one-time codes into chat.

- LinkedIn, Naukri, Indeed, Glassdoor, and the regional boards for your countries
  (for example NaukriGulf, Bayt, Seek, StepStone). Use only the ones you need.
- Set up saved alerts where useful. Upload or update your résumé yourself. LinkedIn Easy Apply
  submission is candidate-controlled unless LinkedIn expressly authorizes the exact automation.
- Check: open each site in Chrome and confirm you are signed in.

## 5. Permission settings

Copy `.claude/settings.example.json` to `.claude/settings.json` and edit it.

- `allow` lists commands and read tools that run without a prompt: reading files, the
  pipeline scripts, reading the sheet, searching mail, creating mail **drafts**, Firecrawl,
  and the Chrome read tools.
- `ask` lists actions that always prompt: sending or replying to mail, uploading files in a
  form, running page scripts, changing scheduled tasks, pushing to git.
- Replace each `<...-connector>` with the real server name shown in your connector list.
- To let the agent create scheduled tasks for you, move the scheduled-tasks create rule
  from `ask` to `allow`.

Some things never change, whatever the settings:

- Consents, passwords, one-time codes, account creation and e-signatures stay with you.
- In auto mode the safety check blocks those steps anyway. The agent stops and asks you.

## 6. Scheduler (optional)

For setup steps, safe prompt text, source limits and the first-run review, see
[DAILY_SCHEDULE.md](DAILY_SCHEDULE.md). Create a local daily discovery task from the desktop
app's **Scheduled** panel. Choose the time and time zone there; run it once manually and review
its access and output before relying on recurrence. A cloud schedule cannot use local files or
inherit a signed-in local browser session.

Keep scheduled work to read-only alert review, permitted public-feed discovery, deduplication,
scoring and a local shortlist. Do not schedule account creation, consent, form filling, email
sending or final application submission.

Profile and résumé changes are candidate-controlled and should be made only when information
is outdated and the site's current rules permit that access method. Do not schedule activity-only
edits or repeated résumé uploads.

## 7. Usage and limits

- Your plan has a usage window of about 5 hours. Heavy browser work uses it fast.
- Before any form bot, check usage. Start a form only if the window is at most 60% used.
  Do the no-browser stages first.
- Claude uses Sonnet for daily discovery, Haiku for mail classification and tracker proposals, and Opus for weekly strategy or coverage failures. Python handles routine routing.
- Never resume a bot that was cut off. Start a fresh one; it reads the saved progress.

## Discovery and tracking

Run `python -I tools/codex_route.py discovery/descriptions_<date>.json` with the actual
file name. Keep generated queues in private `codex_runs/`. See [Hunter](../pipeline/roles/job-hunter.md)
for queue handling and escalation. Configure read-only Gmail access locally or have the
coordinator provide read-only results. Verify receipts before retrying any submission.
Only the coordinator writes checked tracker changes.

For a seven-day comparison, log the actual model, measured tokens where available,
new postings, verified fits above 50, successful scans, failures and interviews by source
privately. Leave missing observations blank. Compare tokens per relevant vacancy only
for measured runs with a positive denominator. Report interview counts by cohort.
