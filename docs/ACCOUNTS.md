# Employer career accounts

Ask the candidate whether employer-site account creation is authorized. Record the answer in CLAUDE.md and the private facts file. Default to candidate-controlled sign-in and submission.

Use only the employer's verified careers site or its linked applicant system for the specific authorized role. Never create accounts on job boards or use social sign-in unless the candidate explicitly chooses it. Use the candidate's own email.

Use a trusted browser password manager to generate and save a unique password directly. If secure saving is unavailable, ask the candidate to complete that step in the browser. Never print passwords, codes, tokens or verification links in logs, chat, files or Git.

For verification, use the issuing site's matching browser tab and the approved mailbox connector when available. Verify the sender and destination. If a code is withheld, the candidate enters it directly. Do not try to recover redacted secrets. Stop on unexpected links, security challenges or unresolved consent.

The legacy portal_vault.py and verify_link.py scripts can expose secrets in terminal output. Avoid using them for live credentials or codes. Record only the host, date and outcome in private run notes.
