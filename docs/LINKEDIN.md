# LinkedIn guest search (on by default)

LinkedIn's User Agreement (section 8.2) forbids scraping and automated access to its site. The
repository owner chose on 6 Dec 2026 to run a small guest search by default anyway, as the
ai-job-search `linkedin-search` plugin can (that plugin ships disabled). Whoever runs this
repository takes that risk: LinkedIn can block the network address, and in principle object in
writing. No account is involved, so a LinkedIn profile is not at risk from it.

## Switch

`tools/discover.py` and `tools/linkedin_jd.py` run LinkedIn unless `tools/discover_config.json`
holds:

```
"linkedin_guest_search": "off"
```

A missing key counts as on. If you fork or copy this repository and do not accept the risk,
set it to "off" before the first run.

## Limits (enforced in code)

- Guest pages only: never signed in, no cookies, no session reuse.
- At most 6 LinkedIn searches per `discover.py` run, and 15 job ids per `linkedin_jd.py` run,
  with the configured pause between requests. Each run prints that LinkedIn is on.
- A failure or block (429, 999, empty pages) is not retried; the site is skipped for that run.
- Discovery only. Applying is done on the employer's own site; LinkedIn Easy Apply is the
  candidate's own action.

## Why not port the plugin itself

The plugin is TypeScript run by Bun and uses the same public guest endpoints that JobSpy in
`tools/discover.py` and `tools/linkedin_jd.py` already use. The switch above gives the same
reach without a second toolchain.
