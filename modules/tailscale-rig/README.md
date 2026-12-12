# tailscale-rig — the fleet's tailnet, from a session

tailscale-rig owns a Regatta fleet's Tailscale integration in one module: checking the local CLI
and OAuth credentials, reading this machine's node id and key expiry without opening a secret,
comparing the fleet's host register against the local tailnet view for drift, and listing devices
through Tailscale's API. Removal by node id, key-expiry control and auth-key joins build on the
same client in later steps.

| Piece | What it does |
| --- | --- |
| `bin/tailscale-rig check [--api]` | checks the local `tailscale` CLI, login and `Self.ID`, plus config files under `tailscale-rig/`; `--api` opens the secrets file and verifies each configured OAuth client's token and scope |
| `bin/tailscale-rig self` | prints this machine's node id, MagicDNS label, OS hostname, online state, tags and key expiry from `tailscale status --json`; `--json` |
| `bin/tailscale-rig drift --fleet FILE` | compares `dispatch-queue hosts get --cached` against `tailscale status --json` (or `--status FILE`); exits 0 clean, 5 when drift or an expiring-soon fleet key is found; `--counts`, `--json` |
| `bin/tailscale-rig devices` | lists the tailnet's devices through Tailscale's API (`GET /tailnet/-/devices`) using the removals OAuth client; `--json` |
| `tests/check.sh` | offline suite against a loopback API stub and a stand-in `tailscale` CLI; macOS and Linux |

## Credentials, jobs and boundaries

- **No secret for local reads.** `self`, `drift` and a plain `check` read `tailscale status --json`
  from the local CLI (`tailscale` on `PATH`, or `/Applications/Tailscale.app/Contents/MacOS/Tailscale`
  on macOS). None of them opens the secrets file or calls Tailscale's API.
- **One OAuth client per write job.** Two jobs are defined in the secrets file (by default
  `$REGATTA_CONFIG/regatta/secrets/regatta.env`, under `.config/regatta` in the home folder):
  - `removals`: `TAILSCALE_OAUTH_CLIENT_ID` and `TAILSCALE_OAUTH_CLIENT_SECRET` (scope `devices:core`;
    `devices` requires `devices:core:read` or `devices:core`).
  - `joins`: `TAILSCALE_JOIN_CLIENT_ID` and `TAILSCALE_JOIN_CLIENT_SECRET` (scope `auth_keys`, optional
    while joins run by browser sign-in).
- **One token per run, never printed.** Each `Client` exchanges its client credentials once at
  `POST /api/v2/oauth/token`, keeps the bearer token in memory, refuses redirects, and masks every
  credential, token and key before formatting or truncating any diagnostic. A refused call names the
  job, its key names, the secrets file and the scope needed.
- **Loopback-only base override.** `TAILSCALE_RIG_API` may override `https://api.tailscale.com/api/v2`
  only with a literal loopback address (`127.0.0.0/8` or `::1`), so no environment variable can
  direct a credential to another host.
- **No policy scope.** The rig asks for no `policy_file` scope and calls no `/acl` endpoint.

## Config

Optional plain-text files under `$REGATTA_CONFIG/tailscale-rig/`:

- `secrets` — absolute path to an alternate `.env` file holding the OAuth keys.
- `tag` — single `tag:<name>` entry for minted auth keys.
- `protected` — device names or node ids that removal verbs must never delete.

Any config file that exists on disk (including a broken link) and cannot be read fails closed (exit 2).

## Exit codes

- `0` — done (or no drift).
- `2` — refused (missing or stopped CLI, missing `Self.ID`, unreadable config or secrets, HTTP 4xx
  other than 429, missing scope, non-loopback API override, or bad arguments).
- `3` — a write could not be proved on read-back.
- `4` — Tailscale's API did not answer (network error, timeout, HTTP 429, HTTP 5xx, truncated or
  unparseable body).
- `5` — `drift` found fleet/tailnet drift or a fleet machine whose key expires within 14 days.
- `1` — reserved for an uncaught Python exception ("could not tell").

Install as a plugin: `claude plugin install tailscale-rig@regatta` (requires `regatta`).
