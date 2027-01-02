# modules/sextant — strategy, and its ideas intake (Sparks)

Read `README.md` first: it is the chart. For an agent:

- Sparks reads private material (recordings, notes); nothing in this module names a person, a
  host, a vault or a path of the owner's. Private values come through the regatta config dir
  (`sextant/sparks.json`, `sextant/sextant.json`, `sextant/log`, `sextant/source`, `sextant/start-word`), test
  fixtures are made up (speakers `sam`, `alex`; addresses invented). This module is public.
- `agents/sounder.md`'s body below the `<!-- shared:` marker is the architects' (wharf's), byte for
  byte. Edit the body in wharf's `agents/architect.md` and copy it to all three.
- `bin/sparks --help` prints its calls and an unknown argument exits 2, but a bare `sparks` runs a
  pass on the Mac's own config. Use `sparks --route <note>`, `--inboxes`, `--dry-run`, `sparks drop … --dry-run` (a real drop writes the
  inbox: docs/contract/live.md), or the suite.
- `bin/redactions show` refuses inside Claude Code (`CLAUDECODE`): a transcript is read again by
  later sessions. Never work around it.
- The core is found by `lib/find_core.py`; a peer (`knowledge-commit`, `publish`) through
  `common.tool()`, never a path beside this file — and every peer has a one-line fallback with a
  case in `tests/sparks.sh`.
- A rebuilt launcher loses its Full Disk Access and Notes grants: change `launcher.c.in` only
  when the change is worth a person re-granting it.
- Sparks' `intake` must run before the first inbox listing, after the host check and under the
  pass lock; otherwise an empty inbox waits another pass, or concurrent passes import twice.
  Keep its portable cases in `tests/intake.py`: the audio suite is skipped outside macOS.
  Timeout cleanup stays nonblocking too: a child stuck in the kernel may not reap after SIGKILL.
  SIGINT, SIGTERM, SIGHUP and SIGQUIT must kill the intake group before the pass releases its lock, including
  startup. Supervise startup and execution under one deadline: Popen's exec-pipe read can
  block before returning a PID. A fork worker must close its inherited pass lock before exec.
  `--chain` (`lib/chainlib.py`) supervises each pass the same way, forwarding those signals
  (preserving any signal inherited as ignored), waiting boundedly before escalating to the pass's
  group, releasing `chain.lock` after the pass stops, and starting no remaining configs. The
  pass leads its own session (a background group stops at a terminal prompt), and signals
  reach its whole group, SIGTERM before SIGKILL on every exit: a killed git leaves `index.lock`. A SIGKILL
  of the pass (its intake runs on) or of the chain (its pass runs on) is out of reach of any handler.
  A signal the pass inherits as ignored stays ignored (nohup), and a shell starts a background
  job with SIGINT and SIGQUIT ignored, the check line's lanes included: a case that cancels a
  pass starts it with the four at default (`tests/intake.py`'s `default_signals`), or it passes
  in a terminal and times out on the runner (im-intake's landing, 2026-11-27).
  A caller may close any standard descriptor: after opening stdin and redirecting the logs,
  make all three inheritable explicitly. `dup2(fd, fd)` preserves close-on-exec, and closing
  the devnull fd when it is already 0 closes stdin (im-intake's fix round, 2026-12-01).
- `/sextant` (B13) names no path of its own: every value comes from `libexec/sextant-run where`,
  every tool of another module runs as `<regatta> <tool> …`. Aurora's `weekly-run` builds the
  unattended run's allow list from the commands the skill types, and aurora's suite matches them:
  a new `<regatta>` call in the skill needs its rule there (`modules/aurora/bin/weekly-run`).
- A launch peer absent (`pickup`, `dispatch`, `keel`) is `soundings next`'s `by hand` line, never a
  command that fails (G27); its case runs from a copy of the core and this module alone
  (`tests/soundings.sh`, the root AGENTS.md's "peer absent" trap).
- `libexec/` is what a live job runs (the weekly plist without aurora; `where`, which every weekly
  run calls): it is on the root `autofinish_exclude`.
- check: `bash modules/sextant/tests/check.sh`.
