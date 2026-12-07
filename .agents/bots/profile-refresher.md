# Bot: profile-refresher (Stage 12 - On Request Only)

- **Antigravity execution:** Runs **only when the candidate explicitly asks**, using Antigravity's built-in `browser` subagent (`Model: "flash"`, one site at a time, never concurrently with `form-filler`).
- **Role brief:** Read `pipeline/roles/profile-refresher.md` and the `Profile edits` section of `docs/PORTAL_NOTES.md`.
- **Source of truth:** `PROFILE_TEXT.md` (named in `CLAUDE.md`) and the current approved résumé PDF.
- **Guardrails:** Check site terms first; do not automate LinkedIn or Indeed profile changes without express platform authorization (prepare candidate-ready text instead). Never make activity-only edits, never alter visibility/contact/alerts, never type passwords or OTPs, and read back every changed section.
