# Changelog

## Unreleased

- S8, listed channels: `chats`, `read <label>` (`--last N`), `read --forwarded` and `handle <channel id>`; `check` adds one line a listed channel. A channel is a book `group` contact whose handle hashes its id; the bot's road resolves it among its servers, judges whose server from Discord's `owner_id` and whether it reads from the roles and overwrites; a confidential scope's entry reads only with `admin_yes`. Others' words appear in `read`'s output alone; `channels.json` holds a cursor a channel. The stand-in grows two servers, followed copies and forwards.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- code-quality S6: `lib/find_core.py` is `modules/regatta/templates/find_core.py` byte-for-byte (the core's parity case).
- `install --schedule|--unschedule|--check|--dry-run` (LaunchAgent `dev.regatta.discord-rig.ideas` on macOS, `wharf-runs`' `systemd-launchctl` off macOS, 15-minute `StartInterval`, scope-free `WorkingDirectory`), quiet `bug` issue on `helm/logbook-repo` on failed scheduled runs, `ideas --report` filing-lag stats, `check` line 8 reading the plist, and `skills/discord/SKILL.md`.

- `ideas` and `ideas --dry-run`: the bot's DM after its cursor into the book account's Sparks inbox, on the watch host only, gated by `comms`' `ideas` and `watch`; note, state, cursor, then reaction, so a cut run files nothing twice; `ideas.json` and `last-run.json`, and `check`'s line 8 on the watch host reads the last run's age and exit.

- First release: `check`, `bot set`, `bot pair` and `send --self` over Discord's HTTP API v10 via stdlib `urllib`, wired into `comms` at API 1, with a strict loopback stand-in suite.
