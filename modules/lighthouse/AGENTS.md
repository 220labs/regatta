# modules/lighthouse — upkeep of the machines

Read `README.md` first: it is the chart, and its "Private values" table is the contract. For an
agent:

- Nothing here names a host, a login, an account or a person, not even in a test: a private value
  is a config-dir key (README), a peer is `common.tool(<name>)`, the overlay is the core's
  `overlay_root()`. Test names are made up (`work`, `main`, `privy`, `server`). Held off the allowlist until
  their scrub, the overlay's installer and its suite still do (`libexec/overlay`, `tests/overlay.sh`: docs/allowlist-holds.md).
- `bin/account` is read at start time by wharf-runs' dispatch and autofinish-run: prove
  `account pick --repo <repo>` and `account limits` through `modules/lighthouse/bin/account` in the main checkout before a change
  lands, or every unattended run stops.
- `account` typed over a plain ssh on the other Mac needs Claude Code's `.local/bin` on PATH first:
  without it `claude_bin()` is a bare `claude`, `auth status` cannot start, and orca-sync and
  doctor read a signed-in login as absent (a false "no login" on a work login, 2026-10-23). The
  laptop's doctor leg sets it; a hand-typed ssh does not.
- The deny hooks fail closed (README, "The guards"); `secrets_guard` imports no core on purpose.
  A hook's own refusal text is a test case (`tests/hooks.sh`).
- A key only the overlay writes (`lighthouse/accounts.json`, `lighthouse/vault`) is an error where
  the overlay is installed (the config dir's `regatta/overlay`), never "nothing to deny": `bin/account`'s
  `overlay_key_missing()`. An absent key read as empty is how a deny hook fails open (B9 review).
  A suite also unsets `SSH_CONNECTION` and the like when the tool reads them: dispatched runs come in over ssh.
- **`account pick --repo` and `limits --repo` take a key or a path, and refuse anything else.** Symptom:
  `pick --repo privy` returned a login whose deny list names `privy`, `skipped: []`, while
  the absolute path of its checkout skipped it (found 2026-10-24). Cause: `denied()` and `scope_login_of()` read a path;
  a bare key resolved against the cwd, matched no repo and no deny entry, and the walk ran as if no
  rule applied. Rule: `resolve_repo_arg` turns a key into its folder under the projects folder (a
  clone absent here still binds), keeps a path as it is and refuses the rest with exit 3, the one callers stop on
  (any other non-zero reads "could not tell" and starts the run; 4 is "no registry: start as before"); `pick --json`
  prints the refusal as JSON alone, as weekly-run reads stderr merged in (`limits` prints it on stderr). A name that is
  both a key and an existing relative path is refused. A path in no repo stays allowed (header); `allowed` takes a path only. A new verb taking a repo
  goes through it.
- A suite moves HOME and pins `REGATTA_CONFIG` to a scratch dir first; one that needs macOS
  (zsh, Apple clang) skips itself elsewhere with one line.
- A token login needs the same seat in `login_of` and `login_ids`: keep a stored OAuth seat when present,
  otherwise derive it from the protected token file, including without `.claude.json`, so exhaustion is recorded.
  A token sign-in fixture also needs a server usage response; the token's presence alone never proves sign-in.
- Scope-console facts come from `hosts --json --scope` inside the scope, never its public sampler,
  which gives a confidential run's repo, topic, state and times alone. Shared scope queue ids use the scope marker's hex (`scope=<hex>`),
  local ids its sanitized name (`local=<word>`); a store or origin only narrows repo membership.
  A facts reader needs a member clone; only the document writer needs the anchor. Health reads
  metadata on the yard, else the primary laptop, and emits scope names (a guard-listed one's marker), states and ages only. Scoped peers come
  from the scope's own yard, berths or repo hosts, never the fleet's alias lists: a fleet peer outside
  the scope hears its name and reads unread forever.
- Login facts belong to the core's `hooks/login_road.py`, including delivery support. Linux agy moves only
  with HOME: each row's state dir ends in `.gemini`. Orca's unnamed quota card proves only the native-home row;
  never reuse it for another home. A macOS keychain probe uses metadata only: exit 44 means no item, while an
  unread keychain is unknown and refuses, never permission to fall back to a file from another login.
- check: `bash modules/lighthouse/tests/check.sh`.
- `health` watches macOS `top` MEM, not RSS: compressed/swapped pages can dwarf RSS. Its footprint reader's
  warn/alarm/blind/n/a use distinct exit codes (10/20/30/40), so Python's crash exit 1 is always a blind watch.

## beacon, the support part

beacon (a site's contact form and its bot, one Cloudflare Worker) joined after the upkeep tools;
its chart is `beacon/README.md`.

- Off `.helloworld/allowlist.txt` until listed: `beacon/`, `bin/beacon`, `tests/beacon.sh`,
  `tests/dev.sh`, `tests/upstream_stub.py` and `tests/worker.test.mjs`. They passed the publish
  review (2026-10-24) and are held off until the extensions design decides beacon's home (it is no
  Claude Code plugin; the owner, 2026-10-24). The gate refuses an exemption for a file it does not
  publish, so their 99 exemptions (106 lines with headers) (example addresses, made-up home folders, test keys) left
  with them; the commit that listed them holds both, to carry wherever beacon goes:
  `git log -S beacon/README.md -- .helloworld/allowlist.txt` in the private repo, its oldest hit;
  run the gate afresh when they are carried, as an exemption quoting a changed line goes stale. What this file,
  `README.md`, `CHANGELOG.md`, `plugin.json` and `tests/check.sh` say of beacon is written for the
  twin. `.gitignore` stays off: it names deadman's build.
- Every site value comes from the site's config file, never from this module: a test or example
  uses `example` names, and a real site's config and persona live in that site's own repo.
- `beacon/lib/bot.js` is a library: no route, storage or secret in it. Its `PRICES` table is
  written as JSON, because `bin/beacon` reads it to check a config's model.
- The Worker must load under plain Node for `tests/worker.test.mjs`: no `cloudflare:*` import,
  so the Meter is a fetch-interface Durable Object, not RPC. `tests/dev.sh` (opt-in, downloads the
  pinned wrangler, never run by `tests/check.sh`) is where the Workers runtime itself is proved.
- A new sink is one entry in `beacon/worker/sinks.js`'s `SINKS` with its `needs`, mirrored in
  `bin/beacon`'s `SINK_NEEDS` (`tests/beacon.sh` holds the two equal). A sink that relays (`relay:
  true`, `telegram.js`) brings the hand-off routes, the webhook and the mail handler worker.js
  routes to; one that does not leaves them 503.
- postal-mime is beacon's one npm dependency, for the mail door: pinned in `bin/beacon`
  (`POSTAL_MIME`), written into the build dir's `package.json` and installed there by `deploy`,
  never into the module. `worker.js` takes the parser as `parseMail`, so the Node suite loads
  without it; `tests/dev.sh` runs the real one.
- beacon's Worker and `bin/beacon` are no live hook or shim: they stay out of the root
  `autofinish_exclude`. Its Node suite needs Node 22.13 or later (`node:sqlite`).

## deadman, the yards' switch

deadman (a dead-man's switch the unattended Macs ping, one Cloudflare Worker) joined after beacon;
its chart is `deadman/README.md`.

- Off `.helloworld/allowlist.txt` until listed, as beacon: `deadman/`, `bin/deadman`, `tests/deadman.sh`
  and `tests/deadman.test.mjs`; what this file, `README.md`,
  `CHANGELOG.md` and `tests/check.sh` say of it is written for the twin.
- Unlike beacon, `bin/deadman` is in the root `autofinish_exclude`: a yard's tick runs it after
  every pass (helm's `stalls_tick.deadman_ping`, skipper-resilience S11), so a broken `ping` silences every yard at once and opens an alarm for each.
- The Worker loads under plain Node, `entry.js` included: no `cloudflare:*` import anywhere, so
  `Yards` is a fetch-interface Durable Object, as beacon's Meter. Its Node suite runs the real class
  on node:sqlite and needs Node 22.13 or later.
- deadman imports `beacon/worker/outbound.js` (the App's JWT, Resend's send), and `bin/deadman build`
  copies it to the same relative path: a change there is a change to both Workers, so run both suites.
  It is off the allowlist with beacon until the extensions design decides beacon's home (TODO.md,
  beacon's item); a beacon that leaves this repo takes the file deadman imports, so that move carries it.
- Every yard, repo, mention and address comes from `lighthouse/deadman.json` or the config dir's
  `helm/logbook-repo` and `helm/mention`; a test uses made-up names (`alpha`, `beta`, `example/inbox`).
  The App's record and key and the ping secret live in the config dir at mode 600, never in the vault.
- **No stored value may stand for "an alarm exists" past a failed GitHub call.** Symptom: a yard
  goes silent and nothing is raised, or an issue opens at every cron. Cause: `open` kept after a
  refused close skipped the yard for good, and an `open` write lost after the POST raised again.
  GitHub decides: a ping ends the alarm and owes the close (`closing`), a raise adopts an open issue
  first, never one owed a close (finish review, 2026-10-22). A whole pass's write can be lost now
  (one `/apply`), leaving no error behind: a ping that ends a long silence looks the alarm up (S10b).
- **A pass is one read and one write; keep it so.** Every column is written only when it changes
  (`store().set` compares), and an adoption writes `open` before its comment mentions anyone. The
  Node suite asserts requests and rows written per path; a change that adds a write per yard per
  pass spends the account's 100,000 rows a day, which beacon's objects share.
