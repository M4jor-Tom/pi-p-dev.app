## RTK — Rust Token Killer

Token-optimized CLI proxy (60-90% savings on development operations).

Meta-commands, to be entered exactly as shown:

```bash
rtk gain              # Token savings analytics
rtk gain --history    # Command history with savings
rtk discover          # Find missed opportunities
rtk proxy <cmd>       # Run a raw command without filtering (debug)
```

All other commands are automatically rewritten by
`extensions/rtk.ts`: `git status` becomes `rtk git status` before execution.
No need to add a prefix manually. `rtk hook check "<cmd>"` shows the rewrite
without applying it.

⚠ Name collision: if `rtk gain` fails, reachingforthejack/rtk (Rust Type Kit)
is probably installed instead.

## Bash commands

Prefer these tools over the defaults. Fall back silently if unavailable.

- **Content search**: `rg` rather than `grep`
- **File search**: `fd` rather than `find`
- **JSON**: `jq` for all parsing, filtering or transformation
- **YAML/TOML**: `yq`
- **GitHub**: `gh` for PRs, issues, reviews, CI, releases. Do not scrape
  github.com or call the REST API when `gh` is sufficient.
- **GitLab**: `glab` for MRs, issues, reviews, CI, releases. Same rule.
