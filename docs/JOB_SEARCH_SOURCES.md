# Job search source directory

This is a starting directory for configuring a job search. A link here does not mean that a site is connected or that automated access is allowed. Before enabling automation, check the site's current terms, access method, rate limits and geographic coverage. Prefer saved alerts, documented public feeds and employer career pages; use manual review when permission or feed support is unclear.

## India

| Source | URL | Suggested use |
|---|---|---|
| Naukri | https://www.naukri.com/ | Candidate-run searches and alerts; verify on the employer's page. |
| Foundit | https://www.foundit.in/ | Candidate-run searches and alerts; manual review unless a permitted integration is confirmed. |
| Indeed India | https://in.indeed.com/ | Alerts or candidate-run searches; no automated access without authorization. |
| LinkedIn Jobs | https://www.linkedin.com/jobs/ | Saved alerts and candidate-run searches; no scraping or automated applications without explicit authorization. |
| Glassdoor India | https://www.glassdoor.co.in/Job/index.htm | Supplemental search and alerts; verify on the employer's page. |
| iimjobs | https://www.iimjobs.com/ | Senior-management and specialist roles; alerts or manual review. |
| TimesJobs | https://www.timesjobs.com/ | Supplemental search and alerts; manual review unless an authorized feed is documented. |
| National Career Service | https://www.ncs.gov.in/ | Government of India employment services and listings; check overseas recruitment requirements where relevant. |
| Employment News | https://www.employmentnews.gov.in/ | Government and public-sector notices; check eligibility and closing dates in each notice. |

## Gulf and Middle East

| Source | URL | Suggested use |
|---|---|---|
| NaukriGulf | https://www.naukrigulf.com/ | Regional searches and alerts; verify roles on the employer's page. |
| GulfTalent | https://www.gulftalent.com/jobs | Gulf searches and alerts; check nationality and work-authorization conditions. |
| Bayt | https://www.bayt.com/en/international/jobs/ | Regional searches and alerts; verify employer and application destination. |
| Indeed UAE | https://ae.indeed.com/ | Candidate-run searches or alerts; no automated access without authorization. |
| Indeed Saudi Arabia | https://sa.indeed.com/ | Candidate-run searches or alerts; check nationality and work-authorization criteria. |
| Indeed Qatar | https://qa.indeed.com/ | Candidate-run searches or alerts. |
| LinkedIn Jobs | https://www.linkedin.com/jobs/ | Search countries separately and use alerts; keep access candidate-controlled unless authorized. |

## Other international and public employment services

| Source | URL | Suggested use |
|---|---|---|
| EURES (European Union) | https://eures.europa.eu/ | European job search and mobility information; confirm destination-country eligibility. |
| UK Find a Job | https://www.gov.uk/find-a-job | UK public job search; confirm visa and sponsorship requirements with the employer. |
| Germany Federal Employment Agency | https://www.arbeitsagentur.de/jobsuche/ | Germany public job search; check language, qualification recognition and work eligibility. |
| Canada Job Bank | https://www.jobbank.gc.ca/home | Canadian public job search; check work-permit and foreign-candidate eligibility. |
| Workforce Australia | https://www.workforceaustralia.gov.au/ | Australian employment service; confirm visa and sponsorship eligibility. |

This list is illustrative, not exhaustive. Some listings are restricted to residents or nationals. Check eligibility for each posting instead of assuming it from the job-board location.

## Employer career pages and public ATS feeds

Search the employer's own Careers page first. Public listing feed families include:

| Platform | Public listing route | Setup notes |
|---|---|---|
| Greenhouse | `https://job-boards.greenhouse.io/{board}` | Use a verified employer board identifier; listing access only. |
| Lever | `https://jobs.lever.co/{company}` | Use the employer's public company board; listing access only. |
| Ashby | `https://jobs.ashbyhq.com/{board}` | Use the employer's public board page or documented public posting endpoint. |

These are feed families, not monitored employers. Verify the board belongs to the employer and links to its canonical application page. Do not use submission endpoints or employer-only APIs.

Workday, SmartRecruiters, Oracle, SAP SuccessFactors, iCIMS, Taleo, Eightfold and other systems are not automatically supported by the Greenhouse/Lever/Ashby watcher. Do not claim a portal is monitored until its connector is implemented and feed verified. If a page requires login, CAPTCHA, or returns 403/429, stop and use an alert or manual review. Never evade a block.

## Maintaining a 100+ employer watchlist

Keep a private, candidate-specific employer list outside this public repository. Record for each employer: official careers URL; target region and job families; ATS type and public board identifier if confirmed; approved route (documented feed, saved alert or manual check); last-verified date; and access/terms limitations.

Only verified public feeds belong in the automated ATS configuration. Other employers can still be found through permitted alerts (`tools/alert_import.py --from-gmail` feeding `tools/discover.py --extra`), optional licensed APIs (`--jooble` with `JOOBLE_API_KEY`), and candidate-run searches. A company name alone is not evidence that its jobs are checked daily.

See [`DAILY_SCHEDULE.md`](DAILY_SCHEDULE.md), [`PIPELINE_IMPROVEMENTS.md`](PIPELINE_IMPROVEMENTS.md) and [`pipeline/DAILY_RUN.md`](../pipeline/DAILY_RUN.md) for workflow details.
