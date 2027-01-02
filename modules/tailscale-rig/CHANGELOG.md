# Changelog — tailscale-rig

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- Fleet drift resolves short and legacy builder rows through the core table, sharing their base host’s tailnet identity.

- First release (2026-11-28, S1): `tailscale-rig check|self|drift|devices` with the merged OAuth
  `Client` (one in-memory token per run, masked diagnostics naming job, keys and scope, redirects
  refused, loopback-only API override and no policy scope). `self`, `drift` and plain `check` read
  `tailscale status --json` with no credential; `drift` compares the fleet's host rows (by node id
  when present, else hostname) and flags fleet keys expiring within 14 days (exit 5). Offline suite
  (`tests/tailscale.py`) on macOS and Linux.
