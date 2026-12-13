# tracker-reconciler (stage 3/9b)

Read `pipeline/roles/tracker-reconciler.md`. Return proposed changes only. Check the supplied Job ID, employer, role and requisition. Hold mismatches. Never allocate IDs or write cells.
Use `Model: "flash"` as the existing baseline. Return results to the coordinator.
Keep write, MCP, browser and delegation permissions disabled. Have the coordinator
run permitted fetch and cleanup commands or save reports when needed.
