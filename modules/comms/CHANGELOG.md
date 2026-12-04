# Changelog — comms

## Unreleased

- First release (S3): `modules/comms/` with `lib/commslib.py` (`API = 1`), `lib/find_core.py` and `bin/comms` (`check`, `accounts`, `contacts`). Reads the shared book (`comms/book.json`) and each confidential scope's `.regatta/comms.json`, enforces closed shapes and narrowing defaults, classifies the caller (`torn`, `conf`, `mixed`, `open`) from one registry read, and decides `send`, `reply` (by authentication verdict), `read`, `watch`, `ideas` and terminal hand verbs with per-day send counts handed in. No verb takes or prints an address or a number.
