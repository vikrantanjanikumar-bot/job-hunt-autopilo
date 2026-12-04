# What to install

The agent walks you through this list on the first run. For each item it runs the check and
tells you what is missing. Install what is missing, then say "done" and it checks again.

## 1. Agent app and browser extension

- **Claude Code** desktop app (or the CLI). Check: open this folder in it and ask "what is in
  this folder?".
- **Claude in Chrome** extension, signed in with the same account as Claude Code.
  Check: ask the agent to list your browser tabs. It should answer without an error.
  - Keep the extension's tab group open while bots work.
  - It can sign out after Chrome restarts. Open the extension and sign in again.

## 2. Python

- Python 3.10 or newer. Check: `python --version`.
- Make a virtual environment **outside** any cloud-synced folder (OneDrive, Dropbox, iCloud).
  Sync tools lock files and slow everything down.

```
python -m venv <folder-outside-sync>/venv
<folder-outside-sync>/venv/Scripts/pip install python-jobspy==1.4.1 reportlab pypdf requests beautifulsoup4
```

(On macOS or Linux the path is `venv/bin/pip`.)
Check: `<venv>/python -I tools/discover.py --help` prints usage and no import error.

## 3. Connectors (MCP)

Add each in the app's connector settings and sign in. Each one switches on a stage. If you
skip one, the manual fallback applies.

| Connector | Enables | Required? | Manual fallback |
|---|---|---|---|
| Firecrawl | reading job pages and careers sites (stages 1, 4) | optional | the browser reads the page. Free daily credits run out; the browser is the fallback. |
| Gmail | alerts, replies, follow-up drafts (stage 9) | optional | you paste replies into the chat. Drafts only; the agent never sends. |
| Google Sheets | the tracker (stages 3, 8) | optional | the agent keeps `tracker.csv` in this folder. |
| Google Drive | run reports and backups | optional | reports stay in this folder. |
| Indeed connector | searching Indeed without a browser (stage 1) | optional | `tools/discover.py` or the browser. |

Check each one: ask the agent for one small read, such as "read the first row of my tracker"
or "list my last three emails".

## 3b. Skills and plugins

**Comes with the repo (nothing to install):**

- The skill `.claude/skills/job-pipeline` holds the procedure; the stages and gates are in
  `pipeline/STAGES.md`.
- The bots in `pipeline/roles/` (job-hunter, fit-scorer, resume-tailor, and the rest).
  Claude Code picks both up when you open this folder. Check: type `/agents` and see the
  bots listed; ask "what skills do you have?" and see `job-pipeline`.

**Built-in Anthropic skills the pipeline uses:**

| Skill | Used for |
|---|---|
| chrome-browser | working in Claude in Chrome: new tabs, site permissions, when to stop and ask |
| pdf and docx | reading your old résumés (PDF or Word) |
| google-workspace | creating or editing Google Sheets and Docs (the tracker, reports) |
| schedule | cloud scheduled tasks. These run without your computer, so they cannot use your signed-in browser. Use the local **Scheduled** tasks in section 6 for browser work. |

If a skill is missing from `/skills`, update the app or add it from the plugin directory.

**Adding connectors and plugins:**

- Claude desktop app: **Settings > Connectors**. Add Gmail, Google Drive / Sheets and the
  Indeed connector, then sign in when asked.
- Firecrawl: get an API key at firecrawl.dev. Add it as a connector, or in a terminal:
  `claude mcp add firecrawl -e FIRECRAWL_API_KEY=<your-key> -- npx -y firecrawl-mcp`
- Verify: type `/mcp` to see each server and its state, or ask the agent to list its tools.
  Then do one small read per connector, as in section 3.

## 4. Job-board accounts

You sign in yourself, in Chrome. The agent never types your password or a one-time code.

- LinkedIn, Naukri, Indeed, Glassdoor, and the regional boards for your countries
  (for example NaukriGulf, Bayt, Seek, StepStone). Use only the ones you need.
- Upload your résumé once on each. For LinkedIn Easy Apply, set the default résumé at
  https://www.linkedin.com/jobs/application-settings/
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

In the desktop app, open **Scheduled** and add tasks. Scheduled tasks:

- run only while the app is open;
- run on your computer, because they need your signed-in browser;
- may ask for tool approvals on the first run. Press **Run now** once and approve, so later
  runs go through.

**Task 1: résumé refresh on the main board.** Twice a week, 08:30 (for example Monday and
Thursday).

```
Open a new tab in Chrome. On <main job board>, re-upload my default résumé from uploads/
so my profile shows as recently updated. Do not change any text. Stop and tell me if there
is a sign-in, a code, or a captcha. Report what you did in two lines.
```

**Task 2: full profile refresh.** Weekly, Sunday 19:00.

```
Run the profile-refresher bot. For each job board I use, update headline, summary, key
skills and résumé from the approved text in PROFILE_TEXT.md. Stop on any sign-in, code,
or captcha and report it. Report what changed, per board.
```

**Task 3 (optional): daily run.** Every day at a time you choose.

```
Follow CLAUDE.md and the job-pipeline skill. Run stages 1-4 and 9 only: find new postings,
score them, log them, check mail for replies. Do not fill forms. Write the queue to
RUN_STATE.md and stop.
```

## 7. Usage and limits

- Your plan has a usage window of about 5 hours. Heavy browser work uses it fast.
- Before any form bot, check usage. Start a form only if the window is at most 60% used.
  Do the no-browser stages first.
- Most bots run on a smaller, cheaper model (`model: sonnet` in each agent file). Only the
  browser bots that fill forms keep the strongest model.
- Never resume a bot that was cut off. Start a fresh one; it reads the saved progress.
