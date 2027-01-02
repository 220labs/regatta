# Changelog — meet-rig

## Unreleased

- meeting-recordings S17: a failed download cleanup never prints a confidential store path from `fetch`; regressions cover
  successful downloads and checksum refusals, and preserve Drive's CLI warning.
- meeting-recordings S17: Drive's integration cases exchange HTTP byte streams through the real handler and response parser,
  so socket permissions are unnecessary. The suite passes in a restricted build.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- meeting-recordings S17: `listed`, `look` and `fetch` read Drive with the caller's token, on drive-rig's client and checked download;
  the module now depends on `drive-rig`. Shortcuts are followed, resource keys sent in Google's header, shared-drive files refused
  and counted. `Refused.why` is a closed word. Tested on a stand-in Drive, not yet on Google's.
- meeting-recordings S16: new `meet-rig` module with `lib/meetlib.py` (`API = 1`, `PLATFORM = "meet"`,
  `listed`, `look`, `fetch`, `captions`, `notes`), `bin/meet-rig check [--json]` (no token, no file
  reads, refuses other verbs), and offline suite `tests/check.sh`. The three Drive calls are stubs until
  S17. `captions` parses SRT/WebVTT subtitle streams into timed named blocks preserving per-block times
  and colons inside words. `notes` cuts Gemini's next-steps/action section into `{text}` items, words
  as they stand with no owner, date or time, and returns a layout it does not know as one item.
  Planted instructions stay data.
