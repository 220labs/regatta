# Changelog — meet-rig

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- meeting-recordings S16: new `meet-rig` module with `lib/meetlib.py` (`API = 1`, `PLATFORM = "meet"`,
  `listed`, `look`, `fetch`, `captions`, `notes`), `bin/meet-rig check [--json]` (no token, no file
  reads, refuses other verbs), and offline suite `tests/check.sh`. The three Drive calls are stubs until
  S17. `captions` parses SRT/WebVTT subtitle streams into timed named blocks preserving per-block times
  and colons inside words. `notes` cuts Gemini's next-steps/action section into `{text}` items, words
  as they stand with no owner, date or time, and returns a layout it does not know as one item.
  Planted instructions stay data.
