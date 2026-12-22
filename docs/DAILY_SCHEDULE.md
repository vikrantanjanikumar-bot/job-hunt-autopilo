# Daily discovery schedule setup

Use a schedule for low-risk discovery, alert review and shortlist preparation. Keep account creation, application forms, consent and final submission in an attended session. A schedule may not run if the app, computer, integrations or required permissions are unavailable.

## Before scheduling

Run the local setup doctor and verify the selected connectors before creating a schedule. See [SETUP_INVENTORY.md](SETUP_INVENTORY.md).

1. Complete [`SETUP.md`](SETUP.md) and [`ONBOARDING.md`](ONBOARDING.md).
2. Add the candidate's own facts and search preferences to private files. Never put personal details, credentials, one-time codes, a private employer list or tracker data in this public repository.
3. Review [`JOB_SEARCH_SOURCES.md`](JOB_SEARCH_SOURCES.md) and enable only sources whose current terms and access method have been checked.
4. Configure local tools and source files. `tools/ats_watch.py` supports configured Greenhouse, Lever and Ashby public feeds; other ATS career pages are not covered merely because a URL is known.
5. Run discovery manually once and review its output, duplicates and eligibility filters.

## Codex desktop

1. Open this repository folder in the Codex desktop app.
2. Open **Scheduled**, create a recurring task, and choose a daily time and local time zone.
3. Use this prompt template, adjusting local paths and sources for that installation:

   > Follow `AGENTS.md`, `CODEX.md`, `docs/DAILY_SCHEDULE.md`, `pipeline/DAILY_RUN.md` and the user's private facts. Read the latest run state and only the tracker rows needed. Check permitted alert emails and configured documented public employer feeds, run the configured discovery tool, deduplicate locally, verify likely matches on employer or official ATS pages, and score with `docs/FIT_SCORING.md`. Save a dated local shortlist and concise run note. Do not create accounts, fill forms, accept consents, send mail or submit applications. Do not access restricted sites or bypass login, CAPTCHA, 403, 429 or robots restrictions. Report meaningful matches, failures and user actions needed.

4. Keep the schedule local when it needs local files, a connected mailbox or a signed-in browser. A cloud schedule does not inherit local browser sessions or filesystem access.
5. Run once manually and review the first output and tool permissions before relying on the recurring task.

## Claude Code desktop

1. Open the project and select **Scheduled** in Claude Code.
2. Create a daily task with the same discovery-only boundaries. Reference `CLAUDE.md`, `pipeline/DAILY_RUN.md` and private preferences.
3. Run once manually, review tool access and output, then enable recurrence.

## Recommended run order

1. Read run state and check whether another operator holds the project lock.
2. Check relevant job-alert and recruiter email; keep mail read-only and do not send messages.
3. Search only permitted configured sources and public employer feeds.
4. Deduplicate locally before sending a small candidate set to a language model.
5. Read full descriptions only for likely matches. Verify employer, live status, requisition, location, eligibility and closing date.
6. Score with the existing rubric and save candidates for human review. Do not tailor application documents until the candidate selects a role.
7. Save results in the private dated discovery folder and update only local run state. Do not edit a cloud tracker without its configured connector and the candidate's workflow rules.

## Cost and reliability

- Keep searches narrow and filter/deduplicate locally before LLM review.
- Send only likely matches and concise evidence to the model; do not reload the full tracker or history every day.
- A list of 100+ employers is not 100+ working feeds. Track feed type, board identifier, access route and last-verified date.
- For unsupported or uncertain sources, use alerts or manual review and mark the source uncovered.
- Scheduled discovery creates a review queue; it does not apply to jobs automatically.

For source links and coverage boundaries, see [`JOB_SEARCH_SOURCES.md`](JOB_SEARCH_SOURCES.md).
