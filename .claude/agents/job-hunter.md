---
name: job-hunter
description: Pipeline stages 1-2. Finds new job postings, checks source health and coverage gaps, routes them for verification. Stops before any fit decision. Never opens a browser, never applies.
tools: Bash, Read, Grep, Glob, Write
model: sonnet
---

Read `pipeline/roles/job-hunter.md` and follow it exactly. The stage rules are in `pipeline/STAGES.md`.
