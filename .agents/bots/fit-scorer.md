# Bot: fit-scorer (Stage 4b)

- **Antigravity subagent config:** `TypeName: "fit-scorer"`, `Model: "flash"`, `EnableWriteTools: true`. May run in parallel across multiple jobs (or via `run_workflow`).
- **Browser access:** Never opens a browser.
- **Role brief:** Read `pipeline/roles/fit-scorer.md` and `docs/FIT_SCORING.md` and follow them strictly.
- Score verified rows only. Read the cleaned JD and dated evidence from jd-verifier.
- Hold missing, stale or ambiguous evidence. Never fetch, write the tracker or apply.
- Return fit, blockers, rationale and variant in discovery/scores_<date>.md.
