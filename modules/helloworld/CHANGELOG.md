# Changelog — helloworld

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- The replay keeps each commit's published files alone and drops a file's body when the commit being judged lacks it. With the twin 3,700
  commits behind, a nightly run held 12 GB; 150 commits now peak at 0.4 GB instead of 1.8, with the same plan.
- `publish --pr` run again on a branch that is up with no open pull request opens it itself and pushes nothing;
  before, it printed a gh line to type. A branch whose commits say other words than this run would write is left, and a new one goes up. A nightly run holds instead where
  that pull request was closed.
- The replay and `check-message` drop `Ask-Session:` beside `Deployed:`, `Stood-By:`, `Stood-Item:` and `Marked-By:`
  (answer-echo).
- The replay and `check-message` drop `Stood-Item:` too, the line `build-review prepare` writes for an item keel's stand
  closed: its hash read as a commit sha, so a build with a stood item could not be prepared (no-skipper-stands).
- `install.sh` works off a Mac: the nightly's plist is loaded as a systemd user timer by wharf-runs' `systemd-launchctl`.
- `install.sh --schedule` leaves the job as it is where whether a night runs now does not read, and masks a private word its
  dry run found: a node's `up` shows that line to whoever ran it.
- `nightly --dry-run --no-replay` leaves out the commits a publish would send up, which a check prints and never judges;
  `install.sh --schedule` uses it. With the twin weeks behind, that plan alone ran past 15 minutes.
- A night that starts before this host has fetched the registry since its boot fetches it and asks its role again, for up
  to 30 minutes. It refused, and the night was lost.
- `helloworld nightly` store releases from the twin's CI (`lib/store_release.py`, `tests/release.py`):
  `.helloworld/nightly` gains `release-version: <twin path>` (JSON file whose semver `version` decides) and
  ordered `release: <workflow> <store>:<id>` lines (`vscode-marketplace:<publisher>.<name>`,
  `open-vsx:<namespace>/<name>`). Under `mode: on-green`, once a night's merge reads back — and on a retry
  night with nothing to merge whose twin `main` holds a version a store lacks — each line queries the store's
  public API (Marketplace gallery `extensionquery`, Open VSX `/api/<ns>/<name>`), waits on an unreadable store
  rather than treating it as older (a pre-release latest, which hides any stable version, reads unreadable,
  never absent), resolves twin `main` via `ls-remote` + `fetch --no-write-fetch-head --no-tags --refmap=`
  + `cat-file -e` (never touching `FETCH_HEAD`), re-reads twin `main`'s SHA via `ls-remote` right before each
  `gh workflow run <workflow> --repo <twin> --ref main` dispatch when absent or older, waits bounded by `--wait`
  for the new run on that SHA to finish green, and reads the store back. A line that reaches its dispatch with the
  shared `--wait` budget spent holds without starting the workflow (`--wait 0` starts none).
  Red, timed-out or unreadable lines stop immediately without running later lines and hold the night via the
  logbook naming the release; held-night issues close only once twin `main` and every configured store are
  current. `--dry-run` validates `release-version:` against the allowlist and prints each planned release and
  why without starting any workflow.

- Publish PR bodies stay below 60,000 characters: a file stat or replayed subject list too long for that keeps as many first rows as fit and says how many were omitted, the privacy scan and totals intact. The nightly counts distinct UTC held dates since the nightly last confirmed a complete publish beside its private publish log; from the seventh, its output and the held-night issue (or comment) carry an `ALARM:` line and mention the owner in `helm/mention` (the run says so when that key names nobody). Only confirmed recovery clears the count, a failed reset is reported without changing the successful result, and dry runs leave it untouched.
- `check --ref HEAD` (the contract's line, unchanged) judges a branch's change alone: only the published files added or changed since the merge base with origin/main (`--base` names another), with no dry replay (818 s of the 18 min a docs-only branch's check took). A change to the repo's words, exemptions, `CREDITS.yaml`, the gate's own code or the shared word list since the fork, a base it cannot read, or HEAD on main itself scans the whole tree, still without the replay; `--whole` is the plain check. `publish` and the nightly still scan everything.
- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- `helloworld nightly` (issue loop S13): closes open `helloworld nightly: <name> held` logbook issues once a subsequent `on-green` merge or up-to-date twin (`state: none`) proves recovery (idempotent, masked).
- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py`, migrated `name-check.sh` to `modules/regatta/tests/lib/suite.sh`, and documented `helloworld.sh`'s `check()` variant.
- The auto-merge gate no longer reads the bare word `automerge` on a whole-line YAML comment or in a
  one-line `runs-on: ${{ … }}` value, which held every nightly publish from 2026-11-09 to 2026-12-02;
  the merge verbs still refuse anywhere, and the word anywhere else.
- Without GitHub (github-optional S3, 2026-10-24): on a private repo whose forge is `none`, `check` at
  its default ref and `publish` refuse in one line naming `check --ref HEAD`; `publish --pr` says it
  needs GitHub when the twin is elsewhere.
- `.helloworld/words`: a repo's own private words, read from the reviewed ref and joined to the shared
  list in the tree, replay, PR, history and message scans and every mask, case-blind. Once the file
  was in a ref's history, a ref without it or with no entry in it is refused, naming the file; a repo
  that never had one scans as before. `check-message --repo` reads it for one message too.
- The replay and `check-message` drop `Marked-By:` beside `Deployed:` and `Stood-By:` (stuck-ships S6).
- `helloworld nightly` (twin-nightly, 2026-10-31): `publish --pr` of each checkout the config dir's
  `helloworld/nightly-repos` names, and where the repo's `.helloworld/nightly` says `mode: on-green`,
  a rebase merge pinned to the pushed head once the twin PR's checks and each `main-check:` on the
  private main are green. A held night (a refusal, a red or unfinished check, a refused merge) merges
  nothing and files one issue per twin on the logbook (`helm/logbook-repo`), its private words cut to
  two letters (a short one whole, the title too). The merging gh account's login and name are scanned
  before the merge, which writes them into the twin's history; a private word holds the night, and
  fails the dry run. Refuses on a CI runner, and a real night in an agent's shell; `--dry-run` is the
  agent's. `install.sh --schedule`, never from an unattended run, loads it as a launchd agent at 03:30 where its dry run passes;
  `--remove` unloads it; `--check` names the host's nightly repos and the schedule.
- The scan caches by blob: a blob is read once (one `cat-file --batch` per scan, a dict after; the replay re-reads one it dropped),
  and a file's findings, exemption counts and cut-list keys are kept per (path, blob, the word list
  less the credits, the file's exemptions, masking), so a replay re-scans only what changed. The
  same findings, byte for byte (the suite runs a span with and without, `HELLOWORLD_NO_CACHE=1`).
- git's stdin goes through a temporary file, never a pipe: a `cat-file --batch` fed the gate's
  object ids hung for hours on macOS 12 (git 2.37, Python 3.9). A temp dir that will not take the
  file is a refusal (exit 2).
- The replay judges every commit's tree with the reviewed ref's exemptions, and with that commit's
  own allowlist and credits: an exemption is text that goes public with the ref anyway, in the one
  file it names, so commits made before it was exempted no longer fold into the exemption's. A
  string the ref does not exempt, or exempts in another file, folds as before; an exemption an
  older commit had and the ref took back clears nothing.
- The log (S3, the design's D2-A): `publish --pr`'s PR body lists each replayed subject, oldest
  first and fenced, with the counts replayed, folded and refused (bodies dropped, subjects
  replaced by a reviewed line). The full report — the private-to-public sha map, each fold and
  why, every finding at file:line, each replaced subject, the exemptions' strings — goes indented
  under the PR's row in `<git dir>/helloworld/PUBLISHED.md`, also when the push went up but no PR
  opened or the read-back disagreed; in an agent's shell its text is masked as it prints, its shas
  never. `check` prints `pending: N commit(s) not yet public`, "publish soon" above 5 (G3).
- `publish --pr` replays (the design's D1-B): every private commit since the one whose allowlisted
  tree is the public main's goes up as its own public commit — its tree, its subject and body less
  the agent trailers and any Signed-off-by (by key), the publishing identity, its own dates at
  UTC — each scanned; `wip:` checkpoints, commits whose tree fails and commits whose lists hold an
  entry the reviewed ref took back fold into the next that passes, a failing body is dropped, a failing subject refuses until `.helloworld/messages` holds
  its reviewed line. No base squashes as before, said in the PR body; `--squash` asks for it.
  `check` prints the dry replay without counting its refusals.
- A replayed message meets its own patterns beside the word list (the owner's answer to D2 of the
  S2 digest, 2026-10-20): a sha-like token, a cross-repo ref (`owner/repo#N`, `repo#N`, `a/b/c#N`, any
  GitHub link into a repo) and a session id (a uuid, `session_<id>`) drop a body and refuse a
  subject; `publish --pr` scans its title and `--note` for them too. `Deployed:` and `Stood-By:`
  lines are dropped with the agent trailers. New verb `check-message --subject S
  [--body-file F]` / `--message-file F`: the same scan on one message, for the private commit's
  making; exit 1 on a finding, 2 for a file it cannot read; a `--message-file` loses git's `#`
  comment block first.
- `publish --pr` points at an open replay branch instead of pushing only when that branch's trees
  are the ones this run would push, each scanned with today's lists.
- `check-message --range A..B [--repo R]` (S7, publishable at the source): every commit of the
  range (`A..B`, a bare rev refused) meets that scan, each finding under its commit; skipped as the
  replay skips them: checkpoints, and commits whose published files equal their first parent's. A
  repo without `.helloworld/` at HEAD has nothing to scan and its word list is not read; a repo git
  cannot read exits 2. wharf's `/finish` runs it on the curated branch
  before the push, in any repo with a public twin. A Mac without the word list scans the patterns
  alone, says so in one line and in its last; a variable naming a missing list, or a default
  path or helloworld folder that is a broken link, still refuses.
- `Run-Owed:`, the lookout's line on a Save whose run another host starts, is dropped from a published message as the other
  workflow trailers are, and never read as a commit sha (lookout-no-road-to-peer).
- `helloworld nightly` publishes on the home of the registry's role `publish` alone where a line names it: elsewhere one skip line
  and exit 0, a closed role refused. `install.sh --schedule` loads on the home and its standbys.

## 0.1.0 — 2026-10-18

- First cut, moved in from the overlay's `bin/opensource`, `bin/name-check` and `/name`, renamed:
  the tool is `helloworld` (verbs unchanged); a repo opts in with `.helloworld/` (`.opensource/`
  still read, with a note); the word list is `$HELLOWORLD_WORDLIST` (`$OPENSOURCE_WORDLIST` still
  honoured), else the config dir's `helloworld/wordlist.txt`, else the old default; the git dir's
  `helloworld/` (`opensource/` read while only it exists); `publish --pr`'s pre-push guard comes
  from the wharf module through the core, and without it `--pr` refuses.
