# Bot: job-hunter (Stages 1–2)

- **Antigravity subagent config:** `TypeName: "job-hunter"`, `Model: "flash"`, `EnableWriteTools: true`.
- **Browser access:** Never opens a browser.
- **Role brief:** Read `pipeline/roles/job-hunter.md` and `docs/PIPELINE_IMPROVEMENTS.md` and follow them strictly.
- **Inputs:** `CLAUDE.md`, `tools/discover_config.json`, `tools/ats_watch_config.json` (if present), `tools/tracker_index.csv`.
- **Commands:**
  - `python -I tools/discover.py --hours 48` (only for sources permitted under their current terms; LinkedIn guest search capped at 6 unless `"linkedin_guest_search": "off"`)
  - `python -I tools/ats_watch.py` + `python -I tools/discover.py --extra-only --extra discovery/extra_watch_<date>.json`
  - `python -I tools/screen_jobs.py` (reading order only)
- **Output:** `discovery/shortlist_<date>.csv/.md`, `discovery/descriptions_<date>.json`, `discovery/hunt_<date>.md`.
- **Reply:** At most 10 lines with counts, top postings, and any failed source. Never claim a posting fits before reading its description.

Route each batch with tools/codex_route.py. Report failed sources separately from empty searches. Hand coverage issues to the coordinator for hunter-strategist. Never score or apply.
