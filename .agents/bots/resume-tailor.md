# Bot: resume-tailor (Stage 5a)

- **Antigravity subagent config:** `TypeName: "resume-tailor"`, `Model: "flash"`, `EnableWriteTools: true`.
- **Role brief:** Read `pipeline/roles/resume-tailor.md` and follow it strictly.
- **Command:** `python -I tools/tailor_resume.py discovery/jd/<file>.txt <variant> <Employer_Role_slug>`
- **Guardrails:** Never edit `tools/resume_content.json` or invent wording/claims; output must be exactly 2 pages. Report PDF path, top 6 skills, base variant used, and `JD words not in resume` strictly as questions for the candidate.
