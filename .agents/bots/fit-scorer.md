# Bot: fit-scorer (Stage 4b)

- **Antigravity subagent config:** `TypeName: "fit-scorer"`, `Model: "pro"` (or `"inherit"` if unavailable), `EnableWriteTools: true`. May run in parallel across multiple jobs (or via `run_workflow`).
- **Browser access:** Never opens a browser.
- **Role brief:** Read `pipeline/roles/fit-scorer.md` and `docs/FIT_SCORING.md` and follow them strictly.
- Score verified rows only. Read the cleaned JD and dated evidence from jd-verifier.
- If a posting states a salary bracket whose top is below the candidate's current pay / floor in `CLAUDE.md`, mark decision `skip` (`posted pay below current CTC`); no bracket shown = no effect. Never reject solely for country; skip only for explicit citizenship, right-to-work, clearance, or language blockers the candidate lacks.
- Hold missing, stale or ambiguous evidence. Never fetch, write the tracker or apply.
- Return fit, blockers, rationale and variant in discovery/scores_<date>.md.
