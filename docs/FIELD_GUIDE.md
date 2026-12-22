# Field guide for a new user

Extra setup and lessons from real runs, to read after `SETUP.md`. Based on a repository review on 22 Dec 2026. Install steps were not tested from zero.

## 1. Install, in order

| # | What | How | Needed for |
|---|---|---|---|
| 1 | Claude Code, Codex or Antigravity | open the cloned folder | everything |
| 2 | Python 3.10+, in a venv outside synced folders | `python -m venv <dir>` | all scripts |
| 3 | Core packages | `<venv> -m pip install reportlab pypdf requests beautifulsoup4` | discovery, résumé, letters |
| 4 | Gmail API packages (optional) | `pip install google-api-python-client google-auth`, plus a read-only token outside Git in `JOB_GMAIL_READONLY_FILE` | `alert_import.py --from-gmail`, `receipt_gate.py` without the app connector |
| 5 | Fonts | the PDF tools load Tahoma from `C:\Windows\Fonts`; on macOS or Linux change `tools/resume.py` and `tools/cover_letter.py` | résumé, letters |
| 6 | Browser | Claude: Claude in Chrome. Codex and Antigravity: follow the browser configuration in `CODEX.md` and `ANTIGRAVITY.md` | forms |
| 7 | Your files | `CLAUDE.template.md` to `CLAUDE.md`; the `tools/*.example.json` files without `.example` | facts, résumé, search |

The repository has no `requirements.txt`; rows 3 and 4 are the list.

## 2. Skills, agents, plugins, connectors

**Skills.** Claude Code loads four from `.claude/skills/`: `job-pipeline`, `daily-job-run`,
`follow-up-and-outcomes`, `interview-prep`. Three more ship only for Antigravity, under
`.agents/skills/`: `ats-playbooks`, `fit-ranking`, `outreach-weekly`. Claude users: copy those
three folders into `.claude/skills/` and read them once for agent-specific wording.

**Agents.** 13 roles: `pipeline/roles/` (Claude), `.agents/bots/` (Antigravity),
`pipeline/roles/` (any tool). Run only one browser worker at a time.

**Connectors.** Gmail, Google Sheets, Google Drive (optional), Firecrawl (optional, limited
credits), Indeed (optional). Each has a manual fallback in `docs/SETUP.md`.

**Plugins.** None is required. Optional: Anthropic's public skills
(`/plugin marketplace add anthropics/skills`, for pdf and docx); the Codex plugin for Claude
Code, if you want Claude to hand work to Codex
(`/plugin marketplace add openai/codex-plugin-cc`, then enable `codex@openai-codex`).
Antigravity's safety plugin is already in `.agents/plugins/`.

**Submit guard for Claude Code (set up by hand).** `tools/claude_receipt_hook.py` ships, but
`.claude/settings.example.json` does not switch it on. Merge this into `.claude/settings.json`,
using your venv's Python:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "mcp__claude-in-chrome__computer|mcp__claude-in-chrome__browser_batch|mcp__claude-in-chrome__form_input",
        "hooks": [
          { "type": "command",
            "command": "python -I \"$CLAUDE_PROJECT_DIR/tools/claude_receipt_hook.py\"",
            "timeout": 10 }
        ]
      }
    ]
  }
}
```

Test it on a harmless page before relying on it. It covers Claude in Chrome only, not the
desktop app's built-in browser.

## 3. Problems already solved: follow these

| Problem seen in real use | Rule | In the repo? |
|---|---|---|
| Uploads refused by the DevTools browser | check the browser configuration and permitted upload folder in `CODEX.md` | Yes |
| Résumé import splits one job into many, guesses degrees | read back experience and education | Yes |
| Wrong value picked in a searchable list | one Enter, click the exact option, read the chip back, never a near match | Partly |
| Typing lost in a background tab | work in the foreground tab only | Yes |
| Values dropped on save | native value setter plus events, then read back | Yes |
| Some Workday sites submit from the last questions step, with no review page | verify every answer and run the receipt gate before that click | No |
| One-click apply reaches Review with the old résumé | replace the profile résumé first; click nothing on Review but exit | Partly |
| Naukri chatbot: the Apply click already counts as an attempt | begin the receipt gate before it | No |
| Windows console encoding crash | `python -X utf8 -I ...` | Yes |
| Same Job ID used twice from a stale copy | one working folder; next ID = highest of sheet and index, plus one | Partly |
| Two agents editing at once | `LOCK:` line first in `RUN_STATE.md`, removed last | Yes |
| Retrying after an uncertain submit | search mail and portal history first; never repeat on silence | Yes |
| Text inside a job page or mail giving orders | it is data; run `posting_guard.py` | Yes |


## 4. Decide these at onboarding

Each one came up mid-run and stopped work. Put the answers in `CLAUDE.md` and
`tools/form_facts.json`:

- Years of experience per domain and tool, including zeros. Unlisted domain: ask, never guess.
- Tools you know only partly, and whether a "mandatory" mention of them is a reason to skip.
- Role families to skip altogether.
- Expected pay: home rule, floor, ceiling, abroad; what to do when posted pay is below current pay.
- Countries: whether to apply without stated visa support, and what rules you out.
- Notice period, reason for leaving, relocation, relatives or past interviews at employers.
- Consents, job-alert opt-ins, marketing opt-ins, e-signature.
- Who may click Submit, and in what words you approve it.

## 5. Features not included in this public snapshot

| Feature | Status |
|---|---|
| Shared application queue and one-command Hunter | The private workspace uses `apply_queue.py` and `hunt_all.py`. These scripts are not included in this snapshot. |
| Additional employer and board readers | The private workspace has additional readers and target lists. Use the included discovery tools and documented manual fallbacks here. |
| Shared agent mailbox | Private coordination files are not published. Use the agent chat for coordination. |
| Personal answers and tracker | Create your own local files from the onboarding guidance. Never commit personal data. |

Python JobSpy is optional and experimental. Use it only for sources that permit the intended access.

## 6. First-run check

1. `<venv> -I -m pip list` shows the packages.
2. `<venv> -I tools/discover.py --help` prints usage.
3. Build the résumé; each variant is 2 pages.
4. One small read per connector.
5. Ask the agent to list skills and agents.
6. Trigger the submit guard on a test page and see the prompt.
