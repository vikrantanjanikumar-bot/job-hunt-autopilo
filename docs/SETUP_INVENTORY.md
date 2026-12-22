# First-run tools and readiness

This guide helps the agent configure a new installation. Ask the candidate which capabilities they want, check what already works, and offer installation instructions for missing capabilities. Never install a paid service, enable outbound access, change security settings, or connect an account without the candidate's authorization.

## Start here

1. Open the repository in the chosen agent. Read AGENTS.md, the agent-specific entry file and docs/ONBOARDING.md.
2. Ask which agent, operating system, job families, locations and sources the candidate wants. Ask whether they want email monitoring, browser assistance, a cloud tracker or a schedule.
3. Run `python -I tools/setup_doctor.py`. This read-only check reports local Python modules, files and configuration shape. A passing result does not verify credentials, permissions, live feeds or candidate facts.
4. For optional capabilities, add flags such as `--feature browser --feature gmail --feature feeds`. When specifying flags, include `--feature discovery --feature documents` to retain the default checks. Use `--json` for machine-readable output.
5. Explain each missing item and the fallback. Ask the candidate to install or connect only the selected capabilities. Re-run the checks and verify each selected connector with a minimal read-only operation.
6. Collect and confirm candidate facts using ONBOARDING.md. Keep them private. Run `python -I tools/setup_doctor.py --mode live` after creating the private configuration files. Review placeholders and factual accuracy yourself.
7. Run offline tests, then a small permitted discovery smoke test. Inspect source coverage, a verified description and the separate scoring handoff. Show results and any gaps before enabling a schedule.

## Local environment

Install Python 3.10 or newer from python.org or your approved package manager. Create a virtual environment outside synced folders. The commands below use a Windows PowerShell example. Replace the environment path with a local path you control.

```powershell
python --version
python -m venv "$env:LOCALAPPDATA\job-hunt-venv"
$python = "$env:LOCALAPPDATA\job-hunt-venv\Scripts\python.exe"
& $python -m pip install requests beautifulsoup4 reportlab pypdf
& $python -I tools/setup_doctor.py
& $python -m unittest discover -s tests
```

On macOS or Linux use a local path such as `$HOME/.venvs/job-hunt`, then call its `bin/python` with the same arguments. Use the same interpreter for installation and execution. Do not commit virtual environments or secrets.

## Capability inventory

| Capability | Tool or support | Setup and verification |
|---|---|---|
| Agent | Codex, Claude Code or Antigravity | Open the repository in one agent. Read its entry file and portable role briefs. Check available tools and model limits in the app. |
| Local processing | Python, requests, Beautiful Soup | Install in the selected environment. Used for public-page parsing and discovery helpers. |
| Documents | ReportLab, pypdf | Install in the same environment. Build a sample résumé only after the candidate approves the facts. |
| Employer feeds | ats_watch.py and public Greenhouse, Lever or Ashby feeds | Configure verified board IDs in private ats_watch_config.json. Check each feed's published access rules and count actual successful scans. Other platforms need their own validated reader. |
| Employer sites | employer_watch.py, portal_search.py, hunter_enrichment.py, hunter_fallback.py | Configure verified portals and review per-source results. A listed careers URL does not mean its openings were scanned. |
| Job alerts | alert_import.py | Connect read-only Gmail through the agent or a locally authorized Gmail API client. Check a small alert sample. Keep OAuth material outside Git. |
| Gmail API option | google-api-python-client, google-auth-oauthlib | Install only for the local API route. Use your own OAuth client and read-only scope. The agent connector is a separate option. |
| Board search option | python-jobspy | Install only if the exact source and method permit automated access. Use saved alerts or manual search when access is restricted or uncertain. |
| Browser | Agent browser connector or Chrome DevTools MCP | Choose one supported browser route. For Node-based MCP install Node.js LTS, verify node and npx, then check the agent's MCP list. Use a separate profile and a narrowly scoped upload folder. Test an innocuous file on an approved test page. |
| Claude browser | Claude in Chrome, where available | Install the official extension only if using this route. Sign in to the matching account and verify tab listing. |
| Cloud tracker | Google Sheets connector | Optional. Verify access to the intended private sheet. Without it, use a local CSV and reconcile later. |
| Storage | Google Drive connector | Optional for private backups and reports. Verify the destination and sharing permissions. Local files work without it. |
| Page extraction | Firecrawl connector | Optional, may have usage charges. Use only with explicit approval and permitted sources. Prefer free local readers and public feeds. |
| Scheduling | Local agent scheduler or operating-system scheduler | Optional. Run a discovery-only test first. Confirm time zone, interpreter, working directory and availability of local files. |
| Version control | Git | Check status before editing. Keep candidate data, exports, credentials and logs private. Review sanitized changes before publishing. |

A connector being listed is not proof that it is authenticated or can perform the required action. If the agent has no connector, record the limitation and use the documented local fallback. Never ask for passwords or one-time codes in chat.

## Agent skills and roles

The repository includes the portable procedures in `pipeline/` and role briefs in `pipeline/roles/`. Claude wrappers live in `.claude/`, Codex guidance in `AGENTS.md` and `CODEX.md`, and Antigravity guidance in `GEMINI.md` and `ANTIGRAVITY.md`. The agent should verify which wrappers actually load.

Included skills cover the pipeline, daily run, fit ranking, portal playbooks, interview preparation, follow-up and outreach. The roles cover discovery, strategy, JD verification, scoring, résumé and letter preparation, document and application review, form preparation, mail monitoring, tracker reconciliation, outcomes and profile refresh. A role can be run sequentially by the main agent when subagents are unavailable.

Optional document-reading skills for PDF and Word can help extract an old résumé. Spreadsheet and presentation skills are useful only if those formats are needed. Ask the agent to list installed skills and consult its current official marketplace instructions. No external skill is required for the included Python tools.

## Script map

- `hunt_all.py` coordinates discovery stages. `discover.py`, `alert_import.py`, `ats_watch.py`, `employer_watch.py`, `portal_search.py`, `hunter_enrichment.py` and `hunter_fallback.py` handle source collection and recovery.
- `hunter.py`, `fetch_posting.py`, `page_decode.py`, `posting_guard.py`, `board_jd.py`, `linkedin_jd.py` and `jd_check.py` support parsing and verification. Supported access varies by source.
- `screen_jobs.py` orders the reading queue. The fit scorer reads the verified JD and candidate facts. `codex_route.py` routes work where used.
- `resume.py`, `tailor_resume.py`, `cover_letter.py` and `claim_check.py` generate and check documents from approved facts.
- `answer_sheet.py`, `review_check.py`, `receipt_gate.py` and `mail_match.py` support form review and receipt verification.
- `apply_queue.py`, `queue_verify.py`, `job_claims.py` and `tracker_preflight.py` support queue and tracker coordination where present. Check the installed version for availability.
- Private maintenance tools such as `export_public.py`, `careers_finder.py` and `issuer_watch.py` may be available only in the private workspace. They are not prerequisites for a new public installation.

## Troubleshooting

| Symptom | Next check |
|---|---|
| Python imports fail | Run the doctor with the same interpreter used for the failing command. Install missing packages into that environment. |
| No vacancies found | Check source health, completed pages, query scope and access status. A blocked or partial scan is not an empty result. |
| Missing descriptions | Check the official requisition and use the supported detail reader or a permitted alternative. Keep unresolved records in review. |
| Browser cannot upload | Check the selected browser profile and configured upload root. Test with a harmless file. Chrome DevTools accepts `--filesystemRoot` or its `--workspace` alias. |
| MCP fails on Windows | Check the command path and TOML syntax. Use a literal single-quoted Windows path or escape backslashes in a TOML basic string. Restart the client and verify its MCP list. |
| Mail or tracker unavailable | Verify the connected account and permissions. Use local reports until access is restored. Never paste tokens into chat or Git. |
| Duplicate or uncertain submission | Check the receipt and portal history before any retry. Hold uncertain cases. |
| Schedule did not run | Check the local app, computer availability, time zone, working directory and last run output. |

## Official references

- Python virtual environments https://docs.python.org/3/library/venv.html
- Codex MCP configuration https://developers.openai.com/learn/docs-mcp
- Chrome DevTools MCP options https://developer.chrome.com/docs/devtools/agents/get-started/configuration
- Claude Code extensions https://code.claude.com/docs/en/features-overview
- Source permissions and coverage https://docs.github.com/en/site-policy/github-terms/github-terms-of-service

Recheck the applicable source's own terms and the agent vendor's current instructions before enabling an integration.
