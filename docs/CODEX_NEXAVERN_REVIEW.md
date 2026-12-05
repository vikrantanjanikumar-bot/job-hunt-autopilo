# Codex review: Nexavern and account setup

Reviewed 5 December 2026. This is a product and workflow review, not an endorsement or a
completed account signup. Product details and offers can change; verify the linked pages before
using them.

## What Nexavern offers

Nexavern's site advertises job discovery across Indian company career pages, résumé matching and
per-job tailoring, application tracking, an employer-reply inbox, and automatic application
submission. It says the launch offer provides 100 applications per month without a card through
31 December 2026. These are vendor claims, not independently measured coverage or outcomes.

The site also describes optional creation of employer-site accounts using a generated password
and a Nexavern email address, followed by automatic handling of verification messages. It says
verification codes are retained for at most 30 minutes, employer emails for 180 days, and
generated employer-site passwords are encrypted and available to the user in Settings. Deleting
the Nexavern account does not close employer accounts already created; those must be closed on
each employer site. The Terms say enabling Auto apply lets Nexavern submit in the user's name
without showing each application first, and that employer-site terms still apply.

## Fit and limitations for this workflow

- The official privacy policy describes the service as matching résumés to **tech jobs in India**.
  That is narrower than this pipeline's India-and-Gulf search and its project, engineering,
  manufacturing and project-controls roles.
- Nexavern's account-creation and email-verification feature closely matches the requested
  convenience. The Codex workflow now implements a narrower version: create only the employer
  account required by a candidate-approved job, verify only its pending email, and keep
  credentials and codes out of the tracker and repository.
- The official privacy policy says Nexavern stores account and application data in Mumbai, while
  requests to OpenRouter and underlying model providers may be processed in other countries and
  encrypted backups may be stored by Cloudflare outside India. It describes collection of
  résumé content, extracted profile details, application answers, preferences and employer
  messages. Review the policy before uploading a résumé or enabling auto-apply.
- On 5 December 2026, the Chrome Web Store listing showed version 0.2.3 updated 3 December,
  27 users and no ratings. It identifies the publisher as RoleFrame and lists personally
  identifiable information, location and website content as handled data. The listing also says
  the developer does not sell data outside approved use and does not use it for unrelated
  purposes. A small user count and no ratings signal limited public track record, not proof of
  unsafe behavior.
- Chrome's documentation explains that extensions with site-data access can read or change
  information on the sites they are allowed to access. Review requested site permissions before
  installation.

## Recommendation

Keep the current pipeline as the source of truth for India and Gulf roles. Borrow Nexavern's
useful workflow ideas: a pending-account queue, short-lived email verification, per-job résumé
branches, reply classification, and a clear application status trail. Do not turn on unattended
application submission as a default. Keep each job candidate-approved and leave submission at the
existing review gate.

The account-creation implementation is Codex-only so the shared Claude Code rules and running
Claude setup remain unchanged. Account creation is limited to an official employer/ATS flow for a
job already approved in the pipeline. It does not create an account on Nexavern, a recruiter, or a
job board; those require separate user approval.

## First-party sources

- [Nexavern home and feature claims](https://nexavern.com/)
- [Nexavern Privacy Policy](https://nexavern.com/privacy), last updated 23 November 2026
- [Nexavern Terms](https://nexavern.com/terms), last updated 23 November 2026
- [Nexavern Apply in the Chrome Web Store](https://chromewebstore.google.com/detail/nexavern-apply/nkjifkabhcopgdogplciphlckfclfadp)
- [Google Chrome: extension site-data permissions](https://support.google.com/chrome_webstore/answer/2664769?hl=en)
