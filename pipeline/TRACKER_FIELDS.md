# Tracker fields for the application-to-interview funnel

Keep the live tracker private. Add these fields to the existing sheet or CSV without publishing
candidate details in Git. If a full tracker is not available, capture the same fields in the
private per-run report.

## Per-role fields

| Field | What to record |
|---|---|
| Job ID | Employer requisition ID; use canonical employer URL if no ID exists |
| Employer, role, location | As shown on the employer posting |
| Employer URL, discovery URL | Canonical application page plus where the lead was first found |
| First seen, last verified | Dates; reopen the employer page before tailoring and before submission |
| Lead channel | Employer feed/site, job alert, job board, referral, agency, recruiter, other |
| Contact or referrer | Name and professional contact source when applicable; private data only |
| Fit and blockers | Match score, must-have gaps, and eligibility as yes/no/unknown with evidence URL and check date |
| Résumé variant | Approved version used; do not infer that a version caused an outcome |
| Funnel dates | Applied, human reply, recruiter screen, interview rounds, offer, rejection/close |
| Next action and due date | Candidate-owned action; drafts can be prepared but are never sent automatically |
| Outcome evidence | Confirmation, message date/type, or employer status; distinguish auto-acknowledgements from human replies |

## Weekly funnel report

Report by application cohort and lead channel, using counts before percentages:

`qualified leads → candidate-approved applications submitted → human replies → recruiter screens → interviews → offers`

Also show each stage's denominator and time window. Exclude portal acknowledgements and instant
auto-rejections from human replies. Keep still-open applications visible as pending; do not treat
them as failures. Compare channels only after enough time has elapsed for that cohort to mature.
With small counts, show raw counts and label differences as directional.

Do not mix application-to-interview with application-to-reply, or interview-to-hire with
application-to-hire. State whether a metric is a count, a cohort rate or an external benchmark.
