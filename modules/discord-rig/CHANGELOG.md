# Changelog

## Unreleased

- `ideas` and `ideas --dry-run`: the bot's DM after its cursor into the book account's Sparks inbox, on the watch host only, gated by `comms`' `ideas` and `watch`; note, state, cursor, then reaction, so a cut run files nothing twice; `ideas.json` and `last-run.json`, and `check`'s line 8 on the watch host reads the last run's age and exit.

- First release: `check`, `bot set`, `bot pair` and `send --self` over Discord's HTTP API v10 via stdlib `urllib`, wired into `comms` at API 1, with a strict loopback stand-in suite.
