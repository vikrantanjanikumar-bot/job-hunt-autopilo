# LinkedIn guest search (opt-in)

LinkedIn's User Agreement (section 8.2) forbids scraping and automated access to its site. The
candidate may still choose to run a small, personal guest search, as the ai-job-search
`linkedin-search` plugin does (it ships disabled for the same reason). That choice is the
candidate's, and so is the risk: LinkedIn can block the network address, and in principle object
in writing. No account is involved, so the candidate's LinkedIn profile is not at risk from it.

## Switch

In `tools/discover_config.json`:

```
"linkedin_guest_search": "candidate-accepts-linkedin-terms-risk"
```

Any other value (the example ships `"off"`) skips every LinkedIn search and makes
`tools/linkedin_jd.py` refuse to run.

## Limits when on (enforced in code)

- Guest pages only: never signed in, no cookies, no session reuse.
- At most 6 LinkedIn searches per `discover.py` run, and 15 job ids per `linkedin_jd.py` run,
  with the configured pause between requests.
- A failure or block (429, 999, empty pages) is not retried; the site is skipped for that run.
- Discovery only. Applying is done on the employer's own site; LinkedIn Easy Apply is the
  candidate's own action.

## Why not port the plugin itself

The plugin is TypeScript run by Bun and uses the same public guest endpoints that JobSpy in
`tools/discover.py` and `tools/linkedin_jd.py` already use. The switch above gives the same
reach without a second toolchain.
