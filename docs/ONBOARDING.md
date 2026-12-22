# First-run conversation

The agent runs this with a **new user**, in order. Ask one step at a time. Never invent a
fact: if the user has not said it, ask. Save each answer as soon as it is given.

## a. Install check

Read [SETUP_INVENTORY.md](SETUP_INVENTORY.md). Run the local setup doctor, ask which optional capabilities the candidate wants, and offer the official installation steps for each missing selected item. Recheck after installation. Verify connected tools with a small read-only test before using them.

Walk through `docs/SETUP.md`. Run each check. Ask the user to install anything missing.
Require the chosen agent and the Python packages needed for the selected stages. Browser access and connectors are optional for discovery; record unavailable capabilities and use the documented fallbacks.

## b. Collect inputs

Ask for:

- Old résumé or résumés (PDF or DOCX). Put them in `uploads/`.
- LinkedIn profile: export as PDF, or paste the text.
- Certificates and licences, with the exact name and year. Also ask which are **not** held.
- Notice period; current pay; the pay rule for expected pay (a number, "Negotiable", or a cap).
- Locations: home area, other cities, relocation, remote.

For every skill, tool, certificate and number of years, ask: "is this true?" Record only
what the user confirms.

## c. Build the résumé and the facts

1. Fill `tools/resume_content.json` from the inputs: up to three variants (headline,
   profile, skills) over one shared history.
2. Show the user the wording. Get a clear yes for every new claim.
3. Build the variants: `python -I tools/resume.py tools/resume_content.json uploads _<date>`.
   Each must be 2 pages. Fix and rebuild if not.
4. Fill `tools/form_facts.json` and the facts section of `CLAUDE.md` (copy from
   `CLAUDE.template.md`). Keep both in step.

## d. Find the industries

From the résumé, name the user's industry and two or three adjacent industries where the same
skills are paid for. Show the list with a one-line reason each. The user confirms, adds or
removes.

## e. Build the target list

For each chosen industry, list about 50 companies likely to hire for the user's role: market
leaders, mid-size firms, suppliers, and consultancies. Save as `discovery/company_watchlist.md`
with, for each company:

- name and country;
- careers-portal URL;
- job-board company page, for example `naukri.com/<company>-jobs`.

Mark which pages the search tools can read and which need the browser.

## f. Countries of interest

Ask which countries the user would consider. For each country:

1. Name the local job boards and search them.
2. Check the companies' local careers sites.
3. Keep only roles open to international applicants: English-language, visa sponsorship or
   "any nationality", with no citizenship, security-clearance or local-language requirement.
4. Note which application forms list the user's nationality, and which do not.

Save findings in `discovery/countries.md`, one section per country.

## g. Standing rules

Agree these with the user and write them into `CLAUDE.md`:

- Expected-pay rule (home country and abroad).
- What to skip: industries, titles, minimum fit score, posting age (30 days).
- Truthfulness: never answer Yes to something the user does not hold.
- Consents, passwords, one-time codes, account creation and e-signatures stay with the user.
- Mail: drafts only, never sent.
- When to ask: any form question the facts file cannot answer.

## h. First search

1. Run stages 1-4: `python -I tools/discover.py`, then score each posting.
2. Show the queue: employer, role, location, fit score, résumé variant.
3. Wait for the user to confirm or remove items **before** any form is filled.
4. Then run the pipeline from stage 5. Check usage first (60% rule in `docs/SETUP.md`).
