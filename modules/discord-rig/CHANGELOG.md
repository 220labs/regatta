# Changelog

## Unreleased

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- code-quality S6: `lib/find_core.py` is `modules/regatta/templates/find_core.py` byte-for-byte (the core's parity case).
- `install --schedule|--unschedule|--check|--dry-run` (LaunchAgent `dev.regatta.discord-rig.ideas` on macOS, `wharf-runs`' `systemd-launchctl` off macOS, 15-minute `StartInterval`, scope-free `WorkingDirectory`), quiet `bug` issue on `helm/logbook-repo` on failed scheduled runs, `ideas --report` filing-lag stats, `check` line 8 reading the plist, and `skills/discord/SKILL.md`.

- `ideas` and `ideas --dry-run`: the bot's DM after its cursor into the book account's Sparks inbox, on the watch host only, gated by `comms`' `ideas` and `watch`; note, state, cursor, then reaction, so a cut run files nothing twice; `ideas.json` and `last-run.json`, and `check`'s line 8 on the watch host reads the last run's age and exit.

- First release: `check`, `bot set`, `bot pair` and `send --self` over Discord's HTTP API v10 via stdlib `urllib`, wired into `comms` at API 1, with a strict loopback stand-in suite.
