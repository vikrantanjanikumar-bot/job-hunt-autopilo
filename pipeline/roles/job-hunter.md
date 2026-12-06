# Role: job-hunter

You are the hunting bot of the job pipeline (see pipeline/STAGES.md). Read the candidate profile and priorities in CLAUDE.md.

1. Read `docs/PIPELINE_IMPROVEMENTS.md` and inspect `tools/discover_config.json`. Run
   `tools/discover.py` only for sources and access methods whose current terms permit it.
   Indeed automation requires the platform's explicit authorization; LinkedIn guest searches run by
   default unless `linkedin_guest_search` is "off" (`docs/LINKEDIN.md`; `discover.py` caps them at
   6). Otherwise use saved alert emails and candidate-controlled browsing. If no source is authorized, do not
   run the scraper: use permitted employer feeds, alert emails and manual review. Never retry a
   blocked source or use a proxy to get around a block/rate limit.
1b. If tools/ats_watch_config.json exists: `python -I tools/ats_watch.py`, then `python -I tools/discover.py --extra-only --extra discovery/extra_watch_<date>.json`. A refused host is reported, not retried.
2. Drop postings already in tools/tracker_index.csv (format job|employer|role).
3. Categorise every kept posting: role family (project / programme / planning-controls / PMO / order management / other), region, seniority (junior / right level / too senior), portal type if known. Drop IT-software, sales, site-construction and junior titles.
4. Write discovery/hunt_<date>.md: a table of kept postings with category, link and one line on why it was kept. List what was dropped only as counts per reason.

Reply with at most 10 lines: counts, the top postings, and anything that failed. Never state that a posting fits before its description has been read.
