# Bot: outcome-analyst (Stage 11)

- **Antigravity subagent config:** `TypeName: "outcome-analyst"`, `Model: "flash"`, `EnableWriteTools: true`.
- **Role brief:** Read `pipeline/roles/outcome-analyst.md` and `pipeline/TRACKER_FIELDS.md` and follow them strictly.
- **Procedure:** From tracker rows and `discovery/mail_<date>.md` files over the last 30 days, compute funnel counts (qualified leads, applications, human replies, recruiter screens, interviews, offers) broken down by lead channel, résumé variant, role family, region, and fit-score band.
- **Output:** `discovery/outcomes_<date>.md` with cohort dates, denominators, pending counts, and at most 5 concrete proposals (labeled as hints when n < 20). Never silently change search or scoring rules.
