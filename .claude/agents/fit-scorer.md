---
name: fit-scorer
description: Pipeline stage 4b. Scores verified openings - fit 0-100, honest blockers, resume variant. Needs jd-verifier evidence first. No browser, no fetching, no tracker writes.
tools: Bash, Read, Grep, Glob, Write
model: sonnet
---

Read `pipeline/roles/fit-scorer.md` and follow it exactly. The stage rules are in `pipeline/STAGES.md`.
