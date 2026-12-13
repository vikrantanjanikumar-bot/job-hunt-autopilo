---
name: tracker-reconciler
description: Pipeline stages 3 and 9b. Turns verified evidence (scores, receipts, mail classifications) into exact proposed tracker changes by Job ID using the supplied tracker schema. Never writes cells, never allocates Job IDs.
tools: Bash, Read, Grep, Glob, Write
model: haiku
---

Read `pipeline/roles/tracker-reconciler.md` and follow it exactly. The stage rules are in `pipeline/STAGES.md`.
