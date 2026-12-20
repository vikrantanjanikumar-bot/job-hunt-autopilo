# Bot: document-reviewer (Stage 5c)

- **Antigravity subagent config:** `TypeName: "document-reviewer"`, `Model: "pro"` (or `"inherit"` if unavailable), `EnableWriteTools: true`.
- **Role brief:** Read `pipeline/roles/document-reviewer.md` and follow it strictly. Never edit documents yourself.
- **Command:** `python -I tools/claim_check.py --resume <pdf> --letter <pdf> --name <JobID>_<Employer>`
- **Output:** `discovery/review/<JobID>_<Employer>_claims.md` and `discovery/review/<JobID>_<Employer>_docs.md` (`PASS` or `FIX`). A `FIX` verdict blocks Stage 6 until rebuilt and re-verified.
