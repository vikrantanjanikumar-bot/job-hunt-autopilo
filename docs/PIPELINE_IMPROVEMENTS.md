# Evidence-led improvements to the job-hunt pipeline

Research checked 4 December 2026. Recheck platform terms, APIs, quotas and visa rules before relying on them; they change. This document is generic and contains no candidate profile or application history.

## What the current pipeline already does well

The pipeline already has staged discovery, fit review, truthful résumé tailoring, an answer sheet, a second-pass application review, candidate-controlled consent and credential steps, confirmation-based submission logging, email follow-up, interview preparation and outcome analysis. The biggest improvement is to strengthen source permissions and diversify the human-facing channel mix, then measure whether the change helps. Adding more auto-apply agents is not supported by the evidence reviewed.

## Ranked improvements

Cost means incremental tool cost; evidence strength describes the source for the underlying claim, not a guarantee of results for a particular job seeker.

| Rank | Improvement | Cost | Effort | Evidence and limits |
|---:|---|---|---|---|
| 1 | Add a weekly referral and recruiter routine. The agent can identify relevant contacts, prepare a short sourced brief and draft a personalized message; the candidate reviews and sends it. | Free | Medium, ongoing | Ashby reports application-to-interview rates of 40% for referrals and 42% for agency applicants versus 3% for inbound in its ATS data. This is observational, not causal, and not an India/Gulf benchmark. |
| 2 | Reduce automated access to job boards. Prefer each board’s saved alerts delivered to email; parse the alert, retain the canonical link, and let the candidate use the board’s own interface. Do not scrape or automate LinkedIn or Indeed unless the platform has expressly authorized that exact tool and use. | Free | Low | LinkedIn prohibits third-party crawlers, bots and tools that automate its site. Indeed’s terms prohibit unauthorized automated access and application submission. Individual enforcement rates are not known. Current Naukri India terms could not be verified in this research run, so do not infer permission from a scraper working. |
| 3 | Add a target-employer feed scanner for known companies. First detect whether the company uses Greenhouse, Lever or Ashby; read only their documented published-job feed, then normalize and diff the IDs. Use one modest scheduled read per target, link back to the employer’s application page, and keep submissions in the candidate-facing form. | Free | Medium | Official docs describe public job-board reads for Greenhouse, Lever and Ashby. These feeds are per company, not a global search engine; the scanner needs a maintained target-company list. Do not use application POST endpoints: they require employer-side credentials or are intended for employer career sites. |
| 4 | Track the channel and evidence for each lead: alert, employer site/feed, referral, agency, recruiter or other. Add canonical requisition ID, original and employer URLs, first-seen date, last-verified date, and the evidence used for status. | Free | Low | This enables deduplication and a fair comparison of channels. A referral-rate advantage is a hypothesis to measure locally, not a guaranteed outcome. |
| 5 | Make international eligibility a per-job evidence check. Store `work_authorization = yes / no / unknown`, whether sponsorship is explicitly offered, the exact source text/link, and when it was checked. Do not mark a whole country “open” or “closed” based on one employer or a generic visa page. | Free | Low | Government rules depend on country, occupation, employer and permit route. For example, the UK Skilled Worker route requires an eligible occupation and an approved sponsor; UAE overseas work permits are applied for by the employer. |
| 6 | Add a Saudi occupation-code check before ranking Saudi project-management jobs. The current HRSD decision sets a 70% localisation rate, effective 14 February 2027, for covered private employers with three or more workers in specified project-management professions. Match the stated profession/occupation code and duties; do not automatically reject every job whose English title contains “project”, “planning” or “controls”. | Free | Low | Strong primary evidence for the rule and covered categories; uncertain whether a particular posting maps to them. Recheck the current HRSD guide near the effective date. |
| 7 | Tighten source freshness and duplicate checks. Deduplicate first by employer requisition ID and canonical employer URL; use normalized company/title/location as a fallback. Reopen the employer page before document tailoring and again before submission; log when the page says closed, expired or redirected. | Free | Low | Google’s job-posting guidance explains that expired postings can remain visible when expiry and removal are not maintained. Search-result presence is not proof that a role is open. |
| 8 | Calibrate fit scoring from the actual outcomes by role family, geography and channel. Keep hard eligibility blockers separate from soft preference points. Report sample counts and unknowns; do not tune a score from a handful of outcomes. | Free | Low | The current score is useful for ordering review, but a single cut-off is not a calibrated probability of interview. No India/Gulf outcome benchmark was found in the reviewed primary sources. |
| 9 | Preserve a résumé claim-to-evidence check. Compare each tailored bullet and screening answer against the approved fact bank; retain a source pointer to the profile item or original résumé. Add a parser regression check only as a warning, never as proof an employer’s ATS will rank a résumé well. | Free | Low to medium | Improves traceability; live cross-vendor ATS parsing accuracy is not established by the tools reviewed. |
| 10 | Strengthen form read-back on Workday and other multi-page portals: verify each selected dropdown/chip, resume upload, parsed employer history, degree, dates and consent state on the review page. Work only in the foreground job tab and stop at account creation, OTP, CAPTCHA, e-signature or a consent the candidate has not approved. | Free | Low | The repo’s existing answer sheet and review script are good foundations. No independently verified benchmark was found for a third-party agent’s Workday accuracy. |
| 11 | Use the candidate’s own board profile metrics as weekly feedback where available (for example, profile appearances, views or downloads). Record the metric and date; do not claim that a particular keyword edit caused a ranking boost without evidence. | Free | Low | Platform-provided metrics are more relevant than generic ranking tips, but they are not a controlled measure of profile edits. |
| 12 | Add India’s National Career Service international vacancies as a manual research source. Verify each employer, recruiter and job independently, and check the actual application destination. | Free | Low | NCS advertises international vacancies, but its disclaimer explicitly tells job seekers to do due diligence and says linked external information comes from varied sources; listing on NCS is not a guarantee. |
| 13 | Pilot a licensed job-search API only if target-country coverage is confirmed. Jooble documents country-specific API keys and a free limit of 100 requests/day per key; Adzuna documents keyword/location job-search APIs and requires an API key. Check coverage, reuse rights and actual results for India and each target country before adopting either. | Free to unknown | Low | Official API documentation exists, but current India/Gulf coverage, commercial terms and Adzuna free quotas were not confirmed for this specific search. Do not budget from third-party price claims. |
| 14 | Keep scheduled work to low-risk discovery, alerts, tracker hygiene and outcome reports. Keep browser application work attended and candidate-controlled. | Free | Low | Local desktop schedules can use local project files but require the machine/app to be available; cloud schedules do not inherit a signed-in local browser session. Verify the scheduler’s actual tool access before relying on it. |

## What the conversion numbers do and do not mean

Ashby’s referral analysis covers 38 million applications across 93,000 jobs from January 2021 to December 2024. It reports 3% application-to-interview for inbound candidates, 40% for referrals, 42% for agencies and 25% for sourced candidates. A separate Ashby report analyzes nearly 250,000 hires from January 2021 to June 2025 and shows inbound remains a major source of hires. These are different denominators and different outcomes.

The 3% figure is an interview rate, not a reply rate. It cannot establish whether a particular number of replies is “normal,” nor predict an individual candidate’s result. Ashby does not publish a directly comparable India/Gulf breakdown on those pages. The useful conclusion is narrower: test referral, recruiter and agency routes alongside applications, and track each channel separately.

## Tools: use, add, or skip

### Already in this project

| Tool | Keep for | Cautions |
|---|---|---|
| Python `python-jobspy` / `tools/discover.py` | Experimental discovery where source permissions and the current board terms allow it | Its ability to retrieve a page is not permission to automate that site. The JobSpy README advertises proxy support; do not use proxies to get around blocks, CAPTCHAs or rate limits. |
| Firecrawl | Reading public employer pages that permit the access pattern | Credits can run out; fall back to a human-readable browser check. It does not grant a job board’s permission. |
| Gmail alerts and tracker fallback | Collecting alerts, recording applications and classifying replies | Draft follow-ups for candidate review; do not send automatically. Keep personal facts and credentials out of public Git. |
| Browser/computer-use tools | Candidate-visible reading, form assistance and verification where platform rules allow | Not a reason to bypass login controls or automate a platform that forbids automation. Keep submission and consent candidate-controlled. |

### New tools worth piloting

1. **Greenhouse Job Board API, Lever Postings API and Ashby Job Postings API:** the strongest new addition for a curated employer watchlist. Use documented public posting reads only; store the source ID and open the employer’s canonical application form to verify and apply.
2. **Jooble REST API:** useful for low-volume country-specific discovery if the exact regional API returns relevant roles. The current official documentation says a separate API key is needed per country domain and documents 100 requests/day per key. Do not assume that every desired country or role family has useful coverage.
3. **Adzuna API:** worth a small coverage trial. Official docs support keyword/location search, but the current public documentation reviewed here did not confirm an India or Gulf free quota; verify before integrating.
4. **NCS International Jobs:** a no-cost manual source for overseas roles aimed at Indian job seekers, with independent employer and recruiter checks still required.

### Not recommended as a new dependency

- **LinkedIn auto-apply, scraping MCPs or browser bots:** LinkedIn’s current help page explicitly prohibits third-party crawlers and automation and warns accounts can be restricted.
- **Indeed scraping or third-party auto-apply:** Indeed’s current terms disallow unauthorized automated access and application submission. Use an expressly permitted integration if one becomes available for the account.
- **JobSpy MCP wrappers, additional scraping vendors or cookie-syncing autofill extensions:** these do not remove source-site restrictions and add maintenance or credential risk.
- **Oracle CE requisition endpoints as a public feed:** Oracle labels the CE endpoints internal use; the separate posted-jobs resource is restricted to approved Marketplace partners.
- **SmartRecruiters as an unauthenticated feed:** its documented public-job-board feed endpoint requires an `X-SmartToken`.
- **Undocumented Workday endpoints:** not a default integration. Use the visible employer careers page or an authorized source unless an employer’s documented interface is available.
- **Paid bulk auto-apply services and paid ATS-scoring products:** no sufficiently strong independent evidence reviewed here justifies their cost or account/data risks for this pipeline.

## Corrections after comparing the supplied Claude report with primary sources

1. **Ashby numbers:** confirmed as application-to-interview rates. The phrase “390 applications with a handful of replies is roughly normal” does not follow from those data: replies are not interviews, and the report does not provide the needed local baseline.
2. **Saudi localisation:** the 70% rate and 14 February 2027 effective date are confirmed on HRSD’s own page. The rule covers specified project-management professions and employers with three or more workers in those professions. Apply it using the official profession list and employer context, not a blanket title-word penalty.
3. **Greenhouse, Lever and Ashby:** the public posting reads are documented. Application submission endpoints are separate and require employer-side credentials or are intended for employer-built sites; this pipeline should not use them to apply.
4. **SmartRecruiters:** the official endpoint found requires `X-SmartToken`; it is not an anonymous public feed for this pipeline.
5. **Oracle:** the official docs explicitly mark the candidate-experience requisition endpoints as “only for Oracle internal use,” and the posted-jobs API as limited to approved Marketplace partners. Do not treat them as general public feeds.
6. **Naukri:** its current India terms page could not be read through the research browser. Until the full current terms or written authorization are checked, the repo should not describe JobSpy access as authorized there.
7. **Job-search outcomes:** the supplied total application count and reply count were not recomputed from the private tracker as part of this public-repo review. Keep personal outcome metrics private and do not publish them in this repo.

## Sources

- [Ashby: referred candidates and interview rates](https://www.ashbyhq.com/talent-trends-report/reports/referrals)
- [Ashby: source of hires, nearly 250K hires](https://www.ashbyhq.com/talent-trends-report/reports/inbound)
- [LinkedIn: prohibited software and extensions](https://www.linkedin.com/help/linkedin/answer/a1341387/prohibited-software-and-extensions)
- [Indeed India Terms of Service](https://in.indeed.com/legal?hl=en_IN)
- [Greenhouse Job Board API](https://docs.greenhouse.io/job-board)
- [Lever Postings API](https://github.com/lever/postings-api)
- [Ashby public Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- [SmartRecruiters: get published postings](https://developers.smartrecruiters.com/reference/postingsjsonstream-1)
- [Oracle: Recruiting CE Job Requisitions endpoints](https://docs.oracle.com/en/cloud/saas/human-resources/farws/api-recruiting-ce-job-requisitions.html)
- [Oracle: Job Site Posted Jobs endpoints](https://docs.oracle.com/en/cloud/saas/human-resources/farws/api-job-site-posted-jobs.html)
- [Adzuna API](https://developer.adzuna.com/)
- [Jooble REST API documentation, modified 11 November 2026](https://help.jooble.org/en/support/solutions/articles/60001448238)
- [National Career Service: International Jobs](https://www.ncs.gov.in/)
- [National Career Service disclaimer](https://ncs.gov.in/disclaimer)
- [Saudi HRSD: Project Management Professions localisation decision](https://www.hrsd.gov.sa/en/media-center/news/%D8%B1%D9%81%D8%B9-%D9%86%D8%B3%D8%A8-%D8%AA%D9%88%D8%B7%D9%8A%D9%86-%D9%85%D9%87%D9%86-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%A7%D9%84%D9%85%D8%B4%D8%A7%D8%B1%D9%8A%D8%B9)
- [Saudi HRSD: procedural guide](https://www.hrsd.gov.sa/en/knowledge-centre/decisions-and-regulations/regulation-and-procedures/%D8%A7%D9%84%D8%AF%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D8%A5%D8%AC%D8%B1%D8%A7%D8%A6%D9%8A-%D9%84%D8%AA%D9%88%D8%B7%D9%8A%D9%86-%D9%85%D9%87%D9%86-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%A7%D9%84%D9%85%D8%B4%D8%A7%D8%B1%D9%8A%D8%B9)
- [UK Skilled Worker: eligible occupation and sponsor requirements](https://www.gov.uk/guidance/immigration-rules/immigration-rules-appendix-skilled-worker)
- [UAE MOHRE: overseas work-permit service](https://www.mohre.gov.ae/en/services/recruiting-a-worker-from-overseas-2022)
- [Google Search Central: JobPosting structured data and expired jobs](https://developers.google.com/search/docs/appearance/structured-data/job-posting)
- [JobSpy source and supported sites](https://github.com/speedyapply/JobSpy)

## What remains unconfirmed

No India/Gulf source/channel interview-rate comparison was found. Current Naukri India terms could not be inspected through the research browser. Adzuna coverage and free quota for the target countries were not established from current official documentation. No independent live accuracy benchmark was found for Workday form-filling agents or commercial auto-apply tools. Saudi classification of planning and project-controls roles must be checked against the official occupation list and actual job duties.
