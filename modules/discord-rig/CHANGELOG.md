# Changelog

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- S7, the scheduled intake on a book in a cloud drive (2026-12-28, logbook #1773, #1603 [discord-ideas-lastrun]): the job never read a `comms/book.json` linked into a cloud drive, while `check` said only "no run here yet" and `install --check` said ok from the session's own access. The job now starts through `claude-host` and `rc-hosts --job discord-ideas` there (a plain book keeps the plain job); a scheduled run refused before its lock is recorded in `last-run.json`, bar another host's watch and a busy lock; `check` and `install --check` fail on a recorded failure and on a job two intervals old with no finished run.

- `bot set --from-vault`: the rig reads `DISCORD_BOT_TOKEN` from the vault file in its own process, so an attended session sets the credential with nothing typed or printed; `bot pair` runs from an attended session too (a typed `--id` still needs a terminal). An unattended caller is refused both: a marker, a `claude -p` (`CLAUDE_CODE_SESSION_ATTENDED=0`), or no session and no tty; `DISCORD_RIG_VAULT_FILE`, the tests' seam, holds only on a loopback API (the owner, 2026-12-13: "stop asking me to do busywork").

- S1, a real bot's answer: with the Message Content toggle off, a forward's snapshot in the DM reads empty, so `read --forwarded` refuses before reading the DM while the toggle is off, as `read` does, and the stand-in's DM blanks snapshots then. The probe's output and the four confirmed claims: `docs/discord-rig-2026-12-04/spec.md`, "What the real bot said".

- S11, `send --to <label> TEXT [--dry-run]`: send one message to a listed `group` channel in a server Discord reports as owned by the paired owner at send time (`owner_id`), refusing another's server regardless of bot permissions. Gates through `comms`' `decide(..., "send", ...)` before any call, signs through `comms`' `sign`, reuses S8's channel resolution and `send --self`'s exact-copy proof (`nonce`, `enforce_nonce`, empty `allowed_mentions`, 2,000 UTF-16 unit limit), and shares the account's daily cap in `sends.jsonl` while keeping `check`'s DM proof line scoped to `self` sends.

- S8, listed channels: `chats`, `read <label>` (`--last N`), `read --forwarded` and `handle <channel id>`; `check` adds one line a listed channel. A channel is a book `group` contact whose handle hashes its id; the bot's road resolves it among its servers, judges whose server from Discord's `owner_id` and whether it reads from the roles and overwrites; a confidential scope's entry reads only with `admin_yes`. Others' words appear in `read`'s output alone; `channels.json` holds a cursor a channel. The stand-in grows two servers, followed copies and forwards.

- Robot signature (owner, 2026-12-08): `send --to` appends a blank line and the robot's signature (`comms`' `sign`: `comms/signature`, joined across lines, by default `🤖 sent by an agent`) before the 2,000 UTF-16 unit check and exact-copy proof; a message already ending in it is not signed twice. `send --self` stays unsigned, a household scope (`comms/signature-unsigned`, or when absent any registry scope holding `household`) is never signed, nor is a message already ending in another system's fixed sign-off (`comms/signoffs`); there is no per-message opt-out.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- code-quality S6: `lib/find_core.py` is `modules/regatta/templates/find_core.py` byte-for-byte (the core's parity case).
- `install --schedule|--unschedule|--check|--dry-run` (LaunchAgent `dev.regatta.discord-rig.ideas` on macOS, `wharf-runs`' `systemd-launchctl` off macOS, 15-minute `StartInterval`, scope-free `WorkingDirectory`), quiet `bug` issue on `helm/logbook-repo` on failed scheduled runs, `ideas --report` filing-lag stats, `check` line 8 reading the plist, and `skills/discord/SKILL.md`.

- `ideas` and `ideas --dry-run`: the bot's DM after its cursor into the book account's Sparks inbox, on the watch host only, gated by `comms`' `ideas` and `watch`; note, state, cursor, then reaction, so a cut run files nothing twice; `ideas.json` and `last-run.json`, and `check`'s line 8 on the watch host reads the last run's age and exit.

- First release: `check`, `bot set`, `bot pair` and `send --self` over Discord's HTTP API v10 via stdlib `urllib`, wired into `comms` at API 1, with a strict loopback stand-in suite.
