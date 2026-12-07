# Bot: cover-letter-writer (Stage 5b)

- **Antigravity subagent config:** `TypeName: "cover-letter-writer"`, `Model: "flash"`, `EnableWriteTools: true`.
- **Role brief:** Read `pipeline/roles/cover-letter-writer.md` and follow it strictly.
- **Inputs:** `discovery/jd/<JobID>_<Employer>.txt` and proof points in `CLAUDE.md`.
- **Command:** Write UTF-8 (no BOM) JSON entry (`out`, `to`, `role`, `paras`) and run `python -I tools/cover_letter.py <letters.json>`.
- **Guardrails:** Must print `1 page(s) OK`. Never claim any unapproved certificate, tool, domain, or number.
