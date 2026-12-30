# modules/plumb — measure

Read `README.md` first. For an agent:

- `CREW_REPORT_NO_DRAIN=1 crew-report week` (no `--write`) changes nothing but the cache; run it
  freely. Plain `week` drains keel's rooms first (a write to keel's state), and `--publish` is the
  weekly job's alone (one publisher per published file).
- The typed-prompt rule rests on probes of real transcripts. Change it only with a new probe and
  a fixture in `tests/crew-report.sh` or `tests/crew_report_hours_cases.py` that fails before the change
  and passes after. A launcher's words go in the core's `transcript.MACHINE_STARTS`, never in a list here.
- Two fixture sessions typed at the same second read as a launcher's prompts and drop out: stagger them.
- The transcript cache stores `classify`'s verdict per line. A change to `classify`, `extract_file`
  or the entry format bumps `TranscriptCache.VERSION`, else a warm cache keeps answering with the
  old rule. Same for the word rules and `RenderCache`: a new rule gets a new `CACHE_FILE` name.
- Every fixture is synthetic: never a real name, project, path or prompt, not even in a test
  (this module is public, every file of it on `.helloworld/allowlist.txt` since the plumb scrub,
  2026-10-22, bar those docs/allowlist-holds.md lists as off it: trim's and day-report's). Private names, terms and paths come through the config dir (README, "Private
  values"); a suite writes its own (`REGATTA_CONFIG="$T/config"`), never this Mac's.
- A case that switches config directories carries `regatta/log-dir` into the new one too: `numbers`
  reads `common.LOG_DIR` alongside `USAGE_DATA`, so setting the latter alone still probes the host's state.
- A run bound to its cases and the owner's repos is a record, not a bench: it goes to the private
  repo's `docs/plumb/`, kept as written (the design run of 2026-10-04, the reviewer bench of 2026-09-29).
- The core is found by `lib/find_core.py`; a peer (usage-report, keel, publish) through
  `common.tool()`, and its absence is a line in the report, never a stack trace. The suite pins
  each peer with `CREW_REPORT_<NAME>` (a stub, or `none`), never through the lookup.
- A decision's date comes from its introducing commit at that commit's path. `git log --follow`
  alone is insufficient if every blob is read at today's path. Keep an unproved date unknown
  through the interruptions window and its report; the recommendation's date cannot replace it.
- check: `bash modules/plumb/tests/check.sh`.
