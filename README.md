# Job hunt autopilot

A shared job-search workflow for Claude Code and Codex, with experimental Google Antigravity
support. It finds and screens postings, helps score fit, prepares a tailored résumé and cover
letter, and prepares and reviews application forms. The candidate reviews and submits each
application. Automated email monitoring needs a connected Gmail tool; otherwise replies can be
reviewed manually. Browser steps depend on the app, configured tools and the site's rules.

The first implementation was built and used with Claude Code. Codex has its own documented
entry point and portable stage instructions. Everything personal has been removed; add your
own facts in the setup files.

## The stages

| # | Stage | Bot | What you get |
|---|---|---|---|
| 0 | Set up (once) | you + your agent | your facts file, résumé content, tracker sheet, search words |
| 1 | Hunt | `job-hunter` | new postings from permitted sources, saved alerts and employer feeds |
| 2 | Categorise | `job-hunter` | role family, region, seniority; noise dropped |
| 3 | Log | main session | one row per posting in your tracker sheet |
| 4 | Verify and match score | `fit-scorer` | posting confirmed open and genuine; fit out of 100 with honest blockers |
| 5 | Documents | `resume-tailor`, `cover-letter-writer` | 2-page résumé and 1-page letter per job |
| 6 | Prepare application | `form-filler` | a one-page answer sheet and candidate-ready checklist; browser assistance only where permitted |
| 7 | Review | `application-reviewer` | review page text compared with the sheet by script, then a check by eye of the screening answers |
| 8 | Apply and update | candidate or expressly authorized method | candidate-reviewed submission, with confirmation text in the tracker |
| 9 | Monitor and network | `email-monitor` | replies, deadlines, weekly referral/recruiter drafts and next actions |
| 10 | Interview prep | main session | a one-file pack per interview |
| 11 | Learn | `outcome-analyst` | which sources and résumé versions get replies |
| 12 | Profile review (on request) | `profile-refresher` | accurate profile text and candidate-approved updates |

The full rules are in [`pipeline/STAGES.md`](pipeline/STAGES.md).

For the application-to-interview funnel, see [`pipeline/NETWORKING.md`](pipeline/NETWORKING.md),
[`pipeline/TRACKER_FIELDS.md`](pipeline/TRACKER_FIELDS.md), and
[`pipeline/FOLLOW_UP.md`](pipeline/FOLLOW_UP.md). Messages are drafted for the candidate to
review and send; channel outcomes are measured with raw counts and cohort dates.

## Which tools it works with

| Tool | What it reads | Status |
|---|---|---|
| Claude Code | `CLAUDE.md`, `.claude/skills/`, `.claude/agents/` | **supported** - built and used on a real search |
| OpenAI Codex | `AGENTS.md`, `CODEX.md`, `pipeline/roles/` | supported; uses the portable role briefs and the shared Python tools, not Claude's skills or agents |
| Google Antigravity | `AGENTS.md`, `GEMINI.md`, `ANTIGRAVITY.md`, `.agents/` (skills, 10 bots, safety hook plugin), `.agent/workflows/job-pipeline.md` (run with `/job-pipeline`) | **supported** - uses Antigravity subagents, built-in `browser` subagent, and shared Python tools |

All three follow the same tool-neutral files: `pipeline/STAGES.md` (the stages and gates)
and `pipeline/roles/` (one brief per bot). Claude Code loads `.claude/skills/` and `.claude/agents/`;
Codex reads `AGENTS.md`, `CODEX.md` and the relevant role brief, then runs the roles in order.
The Python tools are shared. Where a tool has no sub-agents, browser, sheet
or mail connector, `AGENTS.md` says what to do instead (play the roles in turn, write a fill
sheet for the candidate, keep `tracker.csv`, paste replies). Reports and fixes from Codex and
Antigravity users are welcome as issues.

## First run

New here? Open the repository folder in your agent tool and follow [`docs/ONBOARDING.md`](docs/ONBOARDING.md)
and [`docs/SETUP.md`](docs/SETUP.md). Claude Code users may install Anthropic skills with
`/plugin marketplace add anthropics/skills`; Codex users do not need that plugin and should
start with `AGENTS.md` and `CODEX.md`. The first run guides you through the résumé, profile and
search settings before any applications are prepared.

## Tools and connectors

| Tool | Used for | Required or optional | Fallback |
|---|---|---|---|
| Claude Code, Codex or Antigravity | running the agent | required | none |
| Browser tool supported by your agent app | user-visible browser assistance for allowed forms and signed-in boards | optional; only use where the site allows it | you fill from the fill sheet |
| Python 3.10+ with JobSpy and PDF libraries | scripted discovery, résumé and letter PDFs | required for local scripts; JobSpy discovery is experimental | manual saved alerts, employer careers pages and documented public feeds |
| Firecrawl connector | reading careers sites and job pages | optional | browser reads the page |
| Gmail connector | alerts, replies, follow-up drafts | optional | paste replies by hand |
| Google Sheets connector | tracker | optional | `tracker.csv` |
| Google Drive connector | run reports | optional | reports kept in the folder |
| Indeed integration | search without a browser, only where the current account and Indeed explicitly permit it | optional | saved alerts and manual site search |
| Claude project skills and agents in `.claude/` | Claude Code procedures and role bots | required for Claude Code; included in the repo | — |
| `pipeline/STAGES.md` and `pipeline/roles/` | shared procedure and portable role briefs used by Codex and other agents | included; no Anthropic plugin required for Codex | read them directly |
| App-specific browser, PDF or workspace skills | tasks supported by that agent app | optional; availability differs by app | use the shared scripts or do the step manually |
| Scheduled tasks | permitted alerts/feeds and read-only funnel reports | optional | run by hand |

## Source permissions and improvements

Before running discovery or browser steps, read [`docs/PIPELINE_IMPROVEMENTS.md`](docs/PIPELINE_IMPROVEMENTS.md). It compares the workflow with current platform rules, documents lower-friction employer job feeds and country-specific eligibility checks, and ranks evidence-backed improvements. A scraper returning results is not permission to automate that source. Current LinkedIn and Indeed terms restrict unauthorized automation; use saved alerts and candidate-controlled site workflows unless the platform has expressly authorized the exact integration. The one exception is LinkedIn guest search, **on by default** (the repository owner's choice); it breaches LinkedIn's terms, so set `"linkedin_guest_search": "off"` if you do not accept that risk (`docs/LINKEDIN.md`).

## Codex setup

Open this repository in Codex and read `AGENTS.md`, `CODEX.md` and `pipeline/STAGES.md`.
Codex uses `pipeline/roles/` as portable role instructions; it does not load Claude's
`.claude/agents/` or Anthropic plugin skills. Set up the Python environment and optional
Gmail/Sheets connectors as described in [`docs/SETUP.md`](docs/SETUP.md).

For browser form assistance, configure the dedicated `chrome-devtools` MCP server described in
`CODEX.md`. It uses its own Codex-managed Chrome profile and does not control Claude's or your
regular Chrome session. File uploads are limited to its configured workspace. If that browser
tool is unavailable, Codex prepares a fill sheet for you instead. Applications remain
candidate-reviewed and candidate-submitted.

## Antigravity setup

Open this repository in Google Antigravity (Antigravity 2.0, Antigravity IDE, or `agy` CLI) and
read `AGENTS.md`, `GEMINI.md`, `ANTIGRAVITY.md`, and `pipeline/STAGES.md`. Antigravity
automatically loads `.agents/rules/`, 7 skills in `.agents/skills/`, all 10 bot definitions in
`.agents/bots/` (referencing `pipeline/roles/`), the `/job-pipeline` workflow in `.agent/`, and
the `.agents/plugins/job-hunt-autopilot/` `PreToolUse` submit/send safety hook. Browser steps
use Antigravity's built-in `browser` subagent with upload PDFs staged in
`<Artifact Directory Path>/browser_sandbox/uploads/`, or a configured `chrome-devtools` MCP server
scoped to `--workspace <repo>/uploads` when protected ATS portals block sandboxed uploads (full
quick-start snippet in [`ANTIGRAVITY.md`](ANTIGRAVITY.md)).

## What you need

- One agent tool: Claude Code, Codex Desktop, or Antigravity. Browser support differs by app;
  use only an available, permitted tool, otherwise create a fill sheet and enter the form yourself.
- Python 3.10+ and: `pip install python-jobspy==1.4.1 reportlab pypdf requests beautifulsoup4`. JobSpy is an experimental source adapter: run it only for sources and access methods allowed by their current terms. Manual discovery is a supported fallback.
- Connectors, if you want stages 3 and 9 automated: Google Sheets and Gmail (or do those by hand).
- Windows fonts Tahoma are used by the PDF builders; change the two font lines in
  `tools/resume.py` and `tools/cover_letter.py` on other systems.

## Set up (stage 0)

1. For Codex, read `AGENTS.md` and `CODEX.md` first. Copy `CLAUDE.template.md` to `CLAUDE.md` and fill in your facts and rules; this shared facts file keeps the pipeline scripts compatible with Claude Code.
2. Copy `tools/resume_content.example.json` to `tools/resume_content.json` and write your
   résumé there: up to three variants (headline, profile, skills) over one shared history.
   Build them: `python -I tools/resume.py tools/resume_content.json uploads _<date>` — each
   must come out at 2 pages.
3. Copy `tools/form_facts.example.json` to `tools/form_facts.json` and fill it in: the machine copy of your form facts. It feeds the per-job answer sheet and the review check. When you give a new answer, record it here and in `CLAUDE.md`.
4. Copy `tools/discover_config.example.json` to `tools/discover_config.json` and set your
   search terms, locations and the words that raise or lower a posting's reading order.
5. Create a tracker sheet with the columns listed in `CLAUDE.template.md`, and initialize
   `tools/tracker_index.csv` with the header `job|employer|role`. Add one row per job beneath it.
6. Optional: copy `tools/ats_watch_config.example.json` to `tools/ats_watch_config.json` and
   list the employers whose own career sites to watch.
7. Open the folder in your agent tool and say: **run the pipeline** (Antigravity: `/job-pipeline`).

## Keeping token use down

Forms are the expensive stage. These rules came from runs that were cut off by a usage limit:

- **Usage gate:** start a form only when the current usage window has room (the rule uses 60% used as the limit). Do the no-browser stages first.
- **Answer sheet:** `tools/answer_sheet.py` builds one small sheet per job from `tools/form_facts.json`; the form bot reads that, not your whole facts file.
- **Scripted review:** `tools/review_check.py` compares the review page text with the sheet and prints only what is missing, forbidden or worth a look.
- **Fresh bot, never resumed:** resuming a cut-off bot replays its whole history. Save each page as it is verified so a break loses one page at most.
- **Per-portal notes:** a bot reads only its portal's section of the portal notes.
- **Log and budgets:** record every bot run in `tools/bot_usage.csv` and compare with the budgets in `pipeline/STAGES.md`.
- **Cheaper model for most bots:** hunting, mail, scoring, résumé tailoring, cover letters, review and outcome analysis run on a smaller model (`model: sonnet` in each agent file). Browser work is attended and used only where the site's rules permit it.
- **Check guest or account first:** one click shows whether a portal allows a guest application. Start a form bot only when the form is reachable; a bot that only finds a "Create Account" page still costs a full run.
- **Small follow-ups in the main session:** answering one or two leftover questions is cheaper done directly than by resuming a large bot, which re-reads its whole history.
- **Simple forms:** prepare candidate-ready answers. The candidate reviews and submits on LinkedIn and Indeed unless the platform expressly authorizes the exact automation.
- **Every new answer saved:** each answer the candidate gives (years in a domain, travel, night shift, tool level) goes into `tools/form_facts.json` at once, so the next form does not stop on it.

## Finding more than the job boards show

- **Alert emails:** the mail bot sweeps job-alert emails (LinkedIn, Naukri, Indeed, Glassdoor
  and employer alerts) from subject lines, opening only a few digest mails.
- **Company watch list:** keep a list of target employers (similar companies to the ones you
  already like) in `discovery/company_watchlist.md`. Many careers sites cannot be read by
  search tools; the employer's page on a job board (for example `naukri.com/<company>-jobs`)
  usually can, and shows posting age.
- **Location hubs:** big project hubs near you (new plants, industrial cities) are worth a
  weekly location search of their own.
- **30-day rule:** skip postings whose original date is over 30 days, even when a board shows
  them as "reposted"; read the date on the employer's own page.

## Scheduled upkeep

Scheduled tasks can check permitted alerts and documented public employer feeds. Configure a
discovery-only daily run in Codex or Claude Code desktop, following
[docs/DAILY_SCHEDULE.md](docs/DAILY_SCHEDULE.md). Source links and automation limits are in
[docs/JOB_SEARCH_SOURCES.md](docs/JOB_SEARCH_SOURCES.md). A scheduled run builds a review queue;
it does not create accounts or submit applications.

| Task | When | What |
|---|---|---|
| Read-only alert/feed check | daily | check permitted alert emails and documented public employer feeds |
| Profile review | on request | `profile-refresher` checks accuracy and prepares candidate-approved edits; no activity-only edits |

Profile and résumé changes are candidate-controlled and should be made only when information
is outdated and the site's current rules permit that access method. Do not schedule activity-only
edits or repeated résumé uploads.

## Rules built into it

- **Truthful always.** No certificate, tool, degree or years of experience you do not hold.
  A question the facts file cannot answer is asked once, then recorded. Tool levels are
  stated as they are (for example "basic, currently learning" with 0 project years).
- **Salary rules in your facts file:** a number-only expected-salary box gets a figure from
  your own rule (for example a market band with a cap you set); text boxes get "Negotiable";
  jobs abroad get "Negotiable" only.
- **Tailoring never invents.** `tailor_resume.py` only reorders skills and bullets you approved,
  and lists the job's keywords your résumé lacks so you can decide what is true.
- **You hold the switch for accounts.** By default the bots never create accounts. If you set
  `Career-site accounts: ALLOWED` in `CLAUDE.md`, they make accounts on employers' own career
  sites only, with your own email, a unique password per site and email verification that
  refuses mails from the wrong sender (`docs/ACCOUNTS.md`). Codex uses its separate procedure in
  `docs/CODEX_ACCOUNT_SETUP.md`; job boards, CAPTCHAs, SMS codes and signatures stay yours.
- **Employers' own sites first.** `tools/ats_watch.py` reads documented public job feeds for
  Greenhouse, Lever and Ashby and hands them to the same scoring and de-duplication as the job
  boards. Workday, SmartRecruiters and Oracle are checked on their visible careers pages by a
  person because this tool has no documented public feed for them.
- **Postings checked before they are read.** `tools/posting_guard.py` (from ai-job-search)
  removes hidden text from a job posting and quotes any line aimed at an AI agent, before a bot
  reads or scores it.
- **Documents reviewed by a second bot.** `document-reviewer` runs `tools/claim_check.py` and
  checks every résumé line, number and certificate against your approved wording before a
  document is attached.
- **Checked before sent.** Résumé importers on job portals split one employer into several
  fake jobs and mislabel degrees; stage 7 reads every page back before submit.
- **One browser worker.** Search and scoring run in parallel; form filling runs alone.
- **Polite searching.** Low volume, no retry loops, no getting round blocks. Job sites'
  terms may restrict automated access; check them for the sites you use.

## Files

```
docs/SETUP.md                          what to install, with checks, permissions, scheduler
docs/ONBOARDING.md                     the first-run conversation with a new user
.claude/settings.example.json          example permission rules (allow / ask)
pipeline/STAGES.md                     the pipeline: stages, gates, commands (all tools)
pipeline/roles/*.md                    one brief per bot (all tools)
pipeline/DAILY_RUN.md                  the daily run procedure
pipeline/INTERVIEW_PREP.md             one-file interview pack
pipeline/FOLLOW_UP.md                  outcomes, follow-up drafts, learning
AGENTS.md                              entry point for Codex, Antigravity and other agents
GEMINI.md                              Antigravity workspace rule pointing to AGENTS.md and ANTIGRAVITY.md
ANTIGRAVITY.md                         Antigravity-only setup, subagent bots, browser sandbox, and hook notes
CODEX.md                               Codex-only setup, environment and fallback notes
.agents/                               Antigravity rules, 7 skills, 10 bot briefs, and submit-guard plugin
.agent/                                Antigravity rules and `/job-pipeline` slash workflow
.claude/skills/                        job-pipeline, daily-job-run, interview-prep, follow-up-and-outcomes (thin wrappers)
.claude/agents/                        the 10 bots (thin wrappers)
tools/discover.py                      search and de-duplicate (JobSpy)
tools/screen_jobs.py                   order new descriptions for reading; not a fit score
tools/ats_watch.py                     listed employers' published-job feeds (Greenhouse, Lever, Ashby)
tools/mail_match.py                    place application mails on tracker rows by rule
tools/portal_vault.py                  unique career-site passwords in a local vault (docs/ACCOUNTS.md)
tools/verify_link.py                   safe pick of a verification link or code from a mail
tools/linkedin_jd.py                   LinkedIn guest job pages; on by default, "off" stops it (docs/LINKEDIN.md)
tools/fetch_posting.py                 one employer job page; one robots.txt-checked retry after a 403
tools/posting_guard.py                 checks a posting for hidden text and instruction-like lines (from ai-job-search)
tools/claim_check.py                   résumé and letter against approved wording and facts
tests/                                 unit tests (python -m unittest discover tests)
tools/resume.py                        build 2-page résumé variants (PDF)
tools/tailor_resume.py                 per-job résumé from approved wording
tools/cover_letter.py                  one-page cover letters (PDF)
tools/answer_sheet.py                  per-job answer sheet for the form bot
tools/review_check.py                  scripted comparison of the review page with the sheet
tools/form_facts.example.json          machine copy of your form facts
docs/FIT_SCORING.md                    how the match score is built
docs/PORTAL_NOTES.md                   what each kind of job portal does
docs/ACCOUNTS.md                       when and how bots may make career-site accounts
docs/LINKEDIN.md                       LinkedIn guest search (on by default), its risk and limits
THIRD_PARTY_NOTICES.md                 credits and licence for code ported from ai-job-search
CLAUDE.template.md                     your facts and standing rules
```

## Licence

MIT. No warranty: you are responsible for every application sent in your name.
