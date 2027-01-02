# Changelog — aurora

## Unreleased

- `lib/scope_packet.py`'s `assemble` makes the weekly council's pen prompt (council-pass-redo S8). A paper counts only where
  this attempt's result and the owner's record name the bytes on disk and the checks and the packet's screening pass again.
  The pen is the first model of the list whose paper counts; labels are drawn by lot, papers go in as JSON, a string a line,
  above the single pass's own prompt, with no path of the arm's box, and a prompt past 150,000 bytes goes by its path. With no paper it says whether no arm
  started or none answered, and no prompt is made. No run calls it yet.
- `evolve`'s ops-intake source reads a confidential scope's own intake state in its `.git/ops-desk`, where `ops ingest`
  keeps it now, so a scope whose issues are no longer read still shows as stale, one with no folder there or a folder
  marked for another name among them, on the scope's own yard.
- Council recovery keeps the mark where the scratch parent is a volume's own root with a new device number, judges an
  unconfirmed root whole before its marker goes, asks with SIGTERM first however late the stop begins, and settles a
  never-started entry when told to stop. `release` prints a mark that does not validate; an invalid scope name exits 2.
  A member left of an unclosed Codex run's group, whose leader and wrapper ended, keeps the mark; a held recovery names the
  owner process it could not tell, and says whether its cleanup was stopped, died or ran out of time.
- Recovery rechecks cancellation and the cleanup deadline after writer registration, keeping aborted deletion
  children gated and preserving scratch debts with a failed or uncertain writer. Matching zombie shells and
  supervisors are recognized as ended individually; unreadable status stays uncertain and worker groups keep their checks.
- Detached recovery fixture cleanup accepts macOS's permission error only after proving the group has no live
  members. Zombie-only regression coverage keeps live or unreadable groups failing and preserves identity checks.
- Recovery discovers Codex groups from the validated harness-record snapshot, so failed permissive rereads cannot
  authorize cleanup. Detached fixture groups have independent identity-checked cleanup even when recovery assertions fail.
- Recovery keeps a handle uncertain after a discovery persistence failure and continues bounded shutdown of other
  recorded handles. Recovery fixtures poll instead of holding a child's wait lock; assertion-failure teardown kills
  before waiting, and reaped leaders remain untouched.
- Recovery bounds one boot observation and handle construction within the shared stop deadline, retains per-writer boot
  identities, and durably journals newly discovered Codex groups before signalling, including already uncertain workers.
  Recovery fixtures skip reaped leaders, and the Git-preservation assertion captures its result without SC2319.
- Council recovery checks each debt's saved owner, parent and inode before disposal, retains moved or substituted boxes
  across retries, and refuses final scratch cleanup with active handles. Slow status reads share one stop deadline;
  cancellation at cleanup acknowledgement or before retirement retains the owner mark.
- `lib/scope_recovery.py` recovers a scope whose weekly council's owner died (council-pass-redo S7): `recover` signals only a
  process whose number still has the birth on the record, erases only the scratch root the record names, retries what was
  not removed, and deletes the record last. No proof, Git state or shared file is read or changed. `show` and `release`
  give the owner, never an unattended run, the way out of a mark that cannot be settled.
- The council's owner record holds the host's boot and the birth of each detached process group, so a restart and a
  recycled number are told apart from a live arm; an arm goes on only once its group's birth is on the record.
- Council supervision keeps a status read that outlasts one slice (a group's birth or members, harness's Codex record)
  across ticks, so a slow one no longer ends a healthy arm, marks a finished one uncertain or leaves a vendor CLI
  running. A helper child that dies before its gate opens costs its own step, and a peer's print or leftover child
  cannot hold up preparation. A refused fork at a box's cleanup and a packet reader whose gate is gone cost themselves alone, and a
  `prepare` request makes the scratch root a fresh claim only reserved.
- evolve-any-node-build S15 (2026-12-30): durable held-receipt exclusions across recovery. `scope-pass receipt` includes
  canonical `receipt_id`; `scope-pass`'s `set_aside` evaluates exact 3-tuple held exclusions before legacy 2-tuples and
  `_dream_cycle` filters by cycle before pinning. `lib/pass_claim.py` and `weekly-run` persist `--receipt-id` on held
  claims and ends, reload canonical `held:<sha256>:<receipt_id>` exclusions directly from the cycle store (removing
  in-memory `--pin-past` reconstruction from `week_proof`), durably resolve pre-write legacy held exclusions via
  `cycles pin` (stopping if 0 or >1 receipts match, unless the week's complete receipt is in git and the start runs no second pass), and refuse post-attempt recovery on unpinned legacy held ends
  rather than absorbing newly recorded holds (`tests/pass-claim.sh`).

- Council preparation waits for a release sent only after durable process registration and a fresh cancellation
  and deadline check. EOF or an invalid release prevents collection. Cleanup verifies original and closed paths
  with an error-reporting directory read; unreadable paths retain debt and mark the cleanup writer failed.
- Council group termination remains uncertain when a descendant cannot be inspected, even with a zombie leader,
  unless the group is independently proved gone. Bounded child calls preserve both pipe sources above their
  remapping targets, including when the shell supervisor replies on descriptor 3.
- Council scratch initialization runs in an acknowledged, journaled child, so a held shared ledger cannot block
  deadline, TERM or request-EOF shutdown. Both lifecycle callers retain council's freshness checks and confirm
  scratch identity in the owning parent; an interrupted creation keeps its reserved path for recovery.
- Council supervision runs box removal in an acknowledged, journaled child and bounds process-status reads from
  outside, reserving shutdown time within the pass cap. Detached packet readers register before release and retain
  uncertain identities when their end cannot be verified. Timed-out cleanup keeps its box debt for recovery.
- Council fixtures use system temp or `TEST_SCOPE_OWNER_TMPDIR` outside both homes and keep Wharf's run ledger
  inside each case's scratch parent, restored and removed with the fixture; a runner's private `TMPDIR` can be in
  its real login home. Dry-plan tests read the complete answer before checking its header.

- `lib/scope_council.py`, `lib/scope_arm.py` and `lib/scope_supervisor.py` bound parallel council preparation, starts
  and stops on one monotonic `WEEKLY_CAP` clock (council-pass-redo S6): packet preparation runs in its own bounded
  session recorded as writer `prepare`, two or three `Arm` workers are pumped and stopped concurrently with two-stage
  bounded escalation (`SIGTERM` then `SIGKILL`) below launchd's 20 s, late answers are never admitted, unreadable
  process status persists `uncertain` durably and forbids further starts, and `scope_supervisor.serve` runs concurrent
  lifecycle shutdown before marking `recovering` and releasing flock. No scheduled run starts a council yet.
- `week-digest` replaces each closed `<pasted_content>` block with `[paste N chars]` in text output before cutting to
  `--max-chars` (keeping words around pastes and counting paste-only turns; an unclosed tag stays as it is; a block with an `id` ends at its own
  close tag, whatever tags the paste quotes), and judges
  `✱` and `--json`'s `marked` only on words outside pastes while keeping `--json`'s `text` unchanged.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh` (`tests/midnight.sh` carries `suite.sh` into its copy).
- Names open across `scope-pass`, `evolve`, `reconcile` and `weekly-run` (2026-12-29, names-open S8):
  - `scope-pass` removes automatic scope, member, basename and anchor terms and the own-name mode from `terms()`; bare scope, repo, anchor, grouped key and full branch names pass the scan while paths, listed files (`FileRule`), the scope's own node host names (D2-A: its node folders' and the registry's, where one holds the scope's or a repo's name, never as a branch's segment) and explicit `words.txt` words/patterns still hold, a line that is the scope's own name too (take it out to let the name pass). `check --json` names the scope and uses fixed codes (`no-words`, `words-error`, `nodes-error`, `judge-error`, `check-error`, and `withheld` for judge reasons) in outward JSON and `.review`, preserving full diagnostics on stderr; plain clean output without `--judge` says no judge read it.
  - `scope-pass`'s `JUDGE_CONTEXT`, `JUDGE_ASK`, `UP_CONTEXT` and `UP_ASK` now teach the judges that bare names and shared filenames (`README.md`, `AGENTS.md`) pass while flagging the ten blind-spot path classes. Both are told by name which `modules/` folders are the owner's own tooling (`OWN_MODULES`, D3's A), as they read this repo's own paths as a client's; a new module adds its name, which the suite asks for. Because this changes `judge_rev()`, pre-S8 complete receipts read as `MISSING` until recorded again, never `LEAKED`.
  - A registry entry that does not resolve (a link loop, a NUL) no longer ends the check of every scope. A confidential scope whose node folders cannot be told is not ready at `where`, before a session is paid for, and `weekly-run` still asks the proof first, so a leak on the vault's main is said. `check --own-name` reads the files' rule on lines that name the scope or a repo listed by its path too. A host named after a repo as a host's name folds it (`acme.ai` is `acme-ai`) holds. The brief judge is never told that a machine or an account named after a repo of the scope is the owner's.
  - The weekly council's index says a source a member lacks in two fields, `what` and `repo`, so a confidential scope's own packet is not refused for it.
  - `evolve` and `reconcile` name confidential scopes in display outputs (`coverage`, `conformance`, `people`, `open`, `record`, `shadow`, `barrier`, `candidates["scopes"]`), name fenced repos in `evolve probes --doc` (`fenced_repos`, blank on a torn registry), and name confidential registry repos (`repo:<key>`) and slug-named log entries matching registered keys or verified git roots (`log:<slug>`, without opening them; a linked checkout's folder is only counted) in `surface()`, counting unresolved entries (descendant slugs, symlinks, torn profiles) in optional `unobserved_unnamed` (`evolve_schema.py`), while keeping `scope_label`, receipts, manifests, findings, staging paths and `action_id` byte-compatible on `scope_marker`: `record` puts a draft written by the scope's name back on its marker, and the ids its text quotes with it.
  - `weekly-run` posts confidential scope refusals to the bulletin on `closed` too, naming the scope, and emits `REFUSED trim <repo> <vertical> <day>` with the existing suffix for plumb's `overhead.py`.
  - `bench/brief-review` measures both judges on 30 new rows (the ten path classes, names alone, shared filenames) beside its 37, prints the judge's own words for a row it got wrong, and starts its judge on the caller's own token login.
- The suite passes when midnight comes while it runs (2026-12-28): `tests/check.sh` starts every suite in a fixed zone in which
  it is now midday, so the day and the week a case reads are the ones a tool reads later; `tests/midnight.sh` holds it for
  a day change and a week change. No tool picks its day differently.
- The council's shell supervisor acknowledges durable owner transitions through private pipes; lost replies, EOF,
  cancellation and stale receipts close the channel and retain the recovery mark. No scheduled run uses it yet.
- twin-green (2026-12-27): the evolve-schemas cases that run a module's verb by name skip, with a printed reason, where
  that module's tool is not in the tree (trim and beacon on the public one).

- Council ownership protects a home that does not exist yet under its other spellings as well: a path whose missing
  names differ from it only in case or Unicode form, below the same existing folder, is refused before anything is
  written. A folder that already exists beside it under such a name stays usable where the disk tells the two apart.
- A scope's baseline is the same on every host (evolve-any-node S5): `evolve record` commits the pass's opening manifest beside
  its receipt, `evolve/<day>-manifest.json`, and `evolve open` is judged against the newest one a complete receipt names by its
  hash, at any checkout path. A baseline no commit holds, or one from before this change, earns no quiet, so each scope runs one
  full pass after it. The committed file names no host and no repo; why quiet was refused stays on the host, in `<scope>.why.json`.
- `evolve open` fetches the scope's repos first, and asks the origin of a member not cloned here at its registry address (`github`).
  An origin that does not answer is a change. A host's local branches and its usage share wake that host alone, and a North Star
  file only one side has is no change by itself. What only one host can read (its owner's sessions, its own logs and config) is judged by that
  host's own last pass, and the findings another host recorded are carried here, so their due checks wake this one too. The ops
  desk's verdicts are still each host's own log: two hosts whose logs differ wake each other after a pass. A profile, lenses
  file, North Star or registry entry two hosts hold apart does not: each host is judged against the newest committed pass that ran
  under its own, so it reads for itself what landed since, and with no such pass the difference is a change. An edit costs one pass on each host,
  since no other host's reads its logs, sessions and local branches under the new text.
- A committed file of a member repo is judged by its heads alone: a checkout that catches up is no new record.
- Council ownership checks inode ancestry as well as path spelling, so case aliases of homes, the anchor and
  owner state cannot authorize scratch, worker boxes or cleanup debts. A failed passwd lookup now refuses those
  authorizations rather than dropping the login home's protection; a UID with no passwd entry remains supported.
- Council ownership refuses unreadable home or state path components before publishing a claim or changing a
  worker-box or cleanup-debt record. Its bounded path walk preserves symlink-before-`..` resolution and protects
  traversed links without closing unrelated sibling scratch. The ownership cases accept `TEST_SCOPE_OWNER_TMPDIR`
  for restricted builders whose system temp root is read-only; production path checks still apply.
- A scope gets one pass a week, whichever host runs it (evolve-any-node S1): `scope-pass proof --cycle C` (and `receipt
  --cycle C`) fetches the vault and the anchor and reads every host's records branches of the week and a day either side.
  An open scope's pass is whole with the dream's receipt and Evolve's; a dream alone is `HALF`, exit 6, and an origin that
  does not answer `UNREAD`, exit 7. A scope that keeps its Evolve records in the vault is proven by Evolve's receipt there,
  and a confidential receipt under the judge revision it names.
- `weekly-run aurora --scope` asks that proof before any session, records a half pass from its drafts first, and hands the
  session the week as `WEEKLY_CYCLE`. `WEEKLY_AGAIN=1` runs a second pass on purpose, in a quiet week too, and fails
  where that one recorded nothing or its draft was held, whichever host ran the first. `scope-pass land` opens the pull
  request of a day's records branch, for a receipt recorded after its dream merged; with `--cycle` it sends what a host recorded and origin lacks. `weekly-run` asks that before it would
  start a second session, and a half pass whose drafts cannot be recorded is a FAILED start, not a new session. So is a week whose
  pass no ready pull request lands, whichever host ran it, and a confidential one whose Evolve drafts here cannot be recorded.
  No session starts for a `WEEKLY_CYCLE` today is no day of.
- With `aurora/pass-slot` set, `evolve` and `scope-pass` name a pass by the core's one rule, so a Sunday pass carries its own week
  in both. Without it each keeps the rule it had, and says so on stderr.
- `evolve coverage` run from a git worktree judges trim by the same repo as a run from the main checkout. With no
  `aurora/trim-repos` it took the worktree itself, which no scope lists, and read the cell `observed` with no age.
- `lib/scope_owner.py` claims exclusive host-local ownership of a scope for Aurora's weekly council (council-pass-redo S4):
  a nonblocking `flock` on a stable, never-unlinked, non-inheritable lock inode and one durably synced JSON owner record
  keyed by canonical scope (independent of date, model, login and log rotation). It reserves the future scratch root
  before creation, serializes intent, registration, terminal outcomes and cleanup debts bound to the active token,
  fails closed on torn writes, stale tokens or sync errors before any open, and deletes the owner record last only once
  every handle and debt is settled. No run claims one yet.
- vendor-github-parity-redo S4 (2026-12-26): `reconcilelib.RING0_PREFIXES` adds `modules/wharf/gate/`,
  `modules/wharf/hooks/gh_policy.py`, `gh_reference.tsv`, `run_gh.py`, `owner_mark.py`, and
  `modules/regatta/hooks/run_context.py`.
- Recognize `meet-rig` in the judges' explicit list of the owner's tooling, updating the judge
  revision used to validate receipts. Dry-run and receipt tests consume complete output so their
  readers do not cause broken pipes in the tools under test.
- names-open S19 (2026-12-27): switched `bin/scope-pass` open-main eligibility and `bin/evolve` meta-packet exclusion
  to `common.repo_action_guard`; deleted `Listing.label` display masking so `scope-pass listing` and `FileRule` hits
  name scope repo keys directly (including unlistable and guard-listed repos) while keeping guard-listed repos and
  unreadable guard lists out of open-main excuses.

- `evolve people --scope <scope>` gives lens 7 its reader: the open items of the scope's committed `TODO.md` and docs that
  wait on a named person, with their age, oldest first, the undated counted, and the names `helm/people` holds (absent is
  said so). The lens had one source and nothing read it, so a wait of weeks on a collaborator never reached a pass. The
  scope pass runs it beside `evolve meetings`; `evolve coverage` no longer calls the source `unread`.
- `weekly-run aurora --scope <scope>` now walks `account pick --room fable --repo <anchor> --json` for an open scope
  whose registry entry names no login on a Claude pass (evolve-any-node S3), instead of running on the clock session's
  login: works for sweep starts with no session login behind them, runs after `evolve open --quiet-exit` so quiet weeks
  still earn a zero-cost receipt even when all Claude logins are full (every scope's, one that names a login and a
  confidential one included), verifies `account allowed` across the anchor,
  every non-confidential scope member resolved from the registry (skipping repositories fenced by confidential scopes,
  while keeping unregistered, absolute-path, space-containing and absent open entries),
  the vault and the layer (retrying with `--skip` past any seat tenancy refuses, e.g. an employer seat), exports the
  picked login's `CLAUDE_CONFIG_DIR` (or unsets it for the default dir) and token from `token_file`, allows its skill
  paths, logs the login taken and any skipped logins, keeps the caller's login only when `account` is absent or returns
  exit 4 (no registry), and refuses on exit 3 (with its own log line `no account may run it now`) or a failed
  pick/allowed/registry check rather than borrowing an exhausted or disallowed login. A scope whose registry entry names
  a login keeps `account pick --repo <anchor> --json` without `--room fable` and refuses on exit 3 (`its login <login>
  cannot run it now`); when unproved, a confidential scope still refuses while an open scope naming a login keeps its
  fallback to the caller's login rather than walking other logins. A vendor pass leaves its login to `harness`, and a
  confidential scope naming no login does not walk open logins.
- `evolve probes --board` gains the stage `board_fresh`: it fails when helm's board on this host was last rendered over 3 hours
  ago, and passes where there is none or one over 7 days old. The nightly run now takes `--board --limit 10`, so it probes the
  docs with decisions open too; under `WEEKLY_ANY_HOST` it stays on evolve's own fixture.
- `evolve probes --board` takes its docs from `keel open`: every doc with decisions open, a post-mortem's too, the archive left out, in seconds. It
  passes over a draft whose blanks were never all filled, by git, which it names, and a doc removed meanwhile, and fails when
  there is no list. A FAIL line names its doc.
- `week-digest` reads a transcript folder once where several logins' `projects/` link to it, and passes over a transcript
  deleted while it reads. Seven linked logins read each file seven times, which took a scope's `evolve open` past its 180 s
  limit, and a file Claude Code's 30-day sweep removed in the meantime ended the read. One that is there and does not read
  still fails it.
- Dream and embark clarify memory retirement (embark-memory-diff D1-B): compare every deletion
  that has a destination; with none, list the whole memory and its retirement reason as unmatched.
  Delete the file and index line only when the owner's answer covers the currently unmatched parts;
  approval given before those parts were listed does not cover them. With or without a
  destination, an approval of only some of the parts trims those and keeps the rest. An answer is read by
  its item's own options, a note that names only what to keep retires the others, and what would be a guess
  deletes nothing. `memory-diff <memory> /dev/null` lists the parts of a memory no rule replaces.
- evolve-any-node-build S8 (2026-12-29): fourteen shared sources of `lenses.json` are `{pool}` records, read off every host (its own
  log, and the copies `usage-report pull` fetches) by `lib/evolve_pool.py`. The newest row grades one, never a file's time; a host whose
  copy is late, short of the class or holds rows back makes it `stale` or `inaccessible`, by name, as does an empty copy of a class one
  role's host writes. The desk's verdicts and the calls of repos not
  cloned here wake a scope by a mark a host, what each project had there a day, so a row published or stamped late still does. The desk's own host counts its verdicts off its published copy too,
  as the others read them (at most 6 hours behind), except for a scope with a fenced repo or one registered by its path, whose verdicts no copy holds. `evolve open`
  and `coverage --open` fetch the copies first, and a baseline older than a copy reaches back is never quiet. A host `wharf/transcript-senders` names with no whole copy of its transcripts here makes
  `week-digest` `source_missing`. A host with no queue home reads its own logs as before, but an undated or empty log is no reading.
- `evolve coverage` judges a host that pushes its transcripts here (no `wharf/transcript-mirror` line names it) by its last
  whole push while its mirror folder holds a copy of the last 8 days, stale past 24 h; `week-digest` says `pushed` for it, and names it beside
  the pulled hosts at 0 sessions too. The JSON keys are as they were (mirror-push-split S6).
- north-star-readers (2026-12-28): a finding on `reports/north-star.json` is Ring 0 when aurora routes by rule alone, as in
  sextant; and `evolve-scope.md` has a pass on Antigravity or Codex read the goals with `sextant north-star show --json`.
- `scope-pass where` and `evolve where` say `ready no` where the scope registry holds an entry that cannot be judged, as no
  records branch could be named then, and a complete `evolve record` refuses there before it writes.
- `scope-pass check` and `record` hold a path by the scope's own files (names-open S13): a token that a repo of the scope lists, now or in
  its history, whole, by its last two parts or more, or by its base name in a text that names any repo of the scope. A path of
  two parts or more is met behind a diff's side, a root or a `$VAR/` too, and behind a glob or a placeholder (`modules/<name>/`, `**/`) where no open repo has it at any depth, in any letter case, and glued to an en or em dash, `--`, `&`, `+`, a line
  number or a `→`. A path an open repo here has too, like for like, passes, and so does
  one every anchor has (`.claude/words.txt`, a day's dream). Where a repo of the scope cannot be listed, a text naming any of them has every
  path-shaped token held, saying why. A name with a space in it is not looked for by its path. `proof` lists nothing, so no recorded day changes its verdict.
  `check --own-name`, the packet's word scan, does not take the rule.
- `scope-pass listing` reads the folders below one really named `[!]` that a confidential glob goes through; an open repo reached there was read as open.
- `scope-pass listing` also counts the names each scope repo's history holds, by its refs, its HEAD and its worktrees' HEADs, and the
  files on each open repo's local main (names-open S18). A ref folder, a ref or a worktree's `HEAD` that does not read, or a clone
  with no trees, makes the scope repo unlistable. An open repo is not read where a folder a confidential scope names, by key, path or glob, has the
  same git dir; none is where such a folder cannot be placed. The exit stays the scope's own.
- `scope-pass listing <scope>` counts the files each repo of a confidential scope has here, its linked worktrees' and
  untracked ones included, or says why a repo cannot be listed (names-open S17). Only a plain clone is read: a link, a git dir
  apart, a shallow clone, a worktree as the repo's folder, no index or a worktree's record that does not read makes the repo
  unlistable, never short. Nothing is fetched and no file is named; `SCOPE_PASS_LIST_SECONDS` (30) bounds its git calls' time. `resolve()` reads the
  registry once.
- cr-s4-redo S2: Ring 0 (`lib/reconcilelib.py`) takes in wharf's `lib/scope_wall.py`, the wall around a confidential scope's file writes.
- launched-by-export: a typed `weekly-run` names the session that typed it in `SESSIONPIPE_LAUNCHED_BY`, never that
  session's own launcher; launchd's runs name none, nor does one typed inside a confidential scope for a folder outside it.
- `evolve` reads the layer from `atlas/layer` alone, no longer from the overlay's marker too (coding-scope S4).
- `lib/scope_council.py` reads the weekly council's roster and says who may run it: two or three models joined by commas
  in `aurora/scope-pass-model`, or a tagged mixed list (`agy=MODEL,codex=MODEL`, one Codex at most). Its plan names the
  settings asked and those that would be sent, for each model as an arm and as the pen, and refuses the whole roster on a
  row that is off, a login nobody can name or that the anchor or a contributing repo does not run on, a nested or
  unattended caller, a public repo, a confidential or guarded source, one where git does not answer, a scope registry
  that does not read, or a missing wall. A login short of room costs its own model alone. It starts nothing, and no run
  reads a roster yet: weekly-run still refuses a list. It reads its four keys through the same reader, moved there with
  its words unchanged.
- `scope-pass check` finds a name wrapped in a quoted diff: a `+` at a line's start is passed over as a `-` is.
- `lib/scope_packet.py` prepares the weekly council's evidence once: a packet every arm gets with the same bytes, read
  at one commit of each repo whatever moves meanwhile. It holds the opening, the lenses, the carried findings, the
  scoped readers' answers, and each member's commit list (hash, date and subject of every one, its message up to the cap)
  and net diff over the window. Every member is judged for every
  listed model before any of it is read. A piece holding a credential's shape, a closed path or a confidential scope's
  name, repo, path or word is withheld and counted, never quoted, and so is text not in UTF-8; it is read through JSON's escapes, a page's entities, an address's
  percent escapes and a diff's first column,
  and over the edge of two pieces of one file; a reader's answer is judged as it came, then loses this host's folders, and
  a long prompt or question is clipped only after it was judged. A figure over every scope is left out. The window goes by commit
  date, and the index says so, as it does of a clone behind what it has fetched from origin and of another host's transcripts
  that came late, by `evolve coverage`'s own rule. A source that did
  not answer, that a repo lacks, or that is a link out of its repo is listed as unread, and a promote line read
  through a link is left out. An opening its manifest does not
  match or whose lenses, profile or scope entry changed since, a confidential scope whose word list is not on this host, a
  scope registry that is torn or changes meanwhile, or the vault among the scope's repos or inside one of them refuses the
  packet. No run prepares one yet.
- `scope-pass check --own-name`: `--judge`'s scan, the scope's own name a hit too, with no judge asked. `evolve open`'s
  JSON names the carried findings by a digest.
- `tests/scope-wall.sh` holds the boundary the weekly council's arms will run in: wharf's real box copy behind the core's
  real fence, with a stand-in for each vendor CLI. Unfenced, every write it tries (a tracked link, absolute and relative
  paths, new links, a new hard link, a mode, a rename) reaches the anchor, its index, the staging folder, the vault, the
  supervisor's record or another arm; fenced as the runner's own user, none may, and the arm's own copy stays writable.
  The fenced case needs a Mac outside any vendor sandbox (inside one it fails); off a Mac the file proves the refusal
  and says containment was not proved. Its Codex case is the council's shared box on the seatbelt, not the box harness
  builds for a real Codex arm. No council runs yet.
- `scope-pass check` and `record` hold a path written out from a repo's name (names-open S7): `<repo>/<path>`,
  `<repo>[@ref]:<path>`, its file page on GitHub, a transcript folder's slug from a Mac's or a Linux host's home, read through entities,
  percent-escapes, backslashes, tags and emphasis marks. New holds: a repo's GitHub name where it is not the registry
  key, an encoded name, a slug that re-spells the key, and in a plain `check` a path of a repo that shares the scope's
  name. `proof` counts such a form only by a name it already held, plainly written, so no day judged clean turns LEAKED.
- `evolve meta`, the weekly review of the loop's own three slices by three designers in turn (Evolve S13,
  `lib/evolve_meta.py`): a designer takes two a week at most, one slice is also read by a second designer from the same
  packet, a packet holds only what the data rule admits and one that cannot be judged is `not_run`. Codex and Gemini run
  through wharf's council's fenced arms, on macOS alone, after a first case shows each denial in the CLI's own events, at
  most four Codex starts a week, and never past or without a readable week. It stages candidates and promotes none. The
  blinded challenger reads one open scope's findings, and waits for that scope's pass to leave a receipt. `rates.json`
  is the dated price table behind it.
- `evolve conformance` judges the transcripts the mirror holds from other hosts too, a live file a repo's by its folder's
  name whatever the username, an archived one by its first cwd, never a confidential scope's (`mirrored` in its JSON and record, a count that names no host); and
  `week-digest` with no host in `wharf/transcript-mirror` but a host's folder in the mirror reports that host, its 0
  sessions and pull age (`state: hosts`), never `not-configured` (evolve-mirror-readers).

- scope-host-names (2026-12-23): the records branches of `scope-pass`, `evolve` and `weekly-run` name the host by
  the core's `own_word` and commit under its `commit_identity`; the brief-review bench hands pickup's
  `outbound_host` its own tail, so the two stay one rule. Two hosts that share a stand-in keep a records branch each,
  as the stand-in there carries a mark of its host. An embark run goes on on the branch the day's worktree has, whatever
  the word says by then. The charts section says the same word for a worktree opened by hand.
  Beside a core from before the rule the records branches and the charts section go on by the host's own name and git's own identity.
  A day whose records began before the host's word changed (the update, or a registry edit that names its scope) goes on
  on a second branch, that day alone.
  The night's charts whose commit fails are a `FAILED charts` line and a bulletin, never `DRY none`.

- Evolve's coverage grades a source by its output's freshness, not its presence (evolve-coverage-honest). `evolve
  open` carries findings that sit only on a complete receipt's records branch (local, else origin's; once its PR lands,
  the archived refs and the primary branch, as reconcile reads them; a deleted branch is no error), and a quiet re-run
  never replaces the same day's complete receipt (it says that one was kept); a findings read off git that does not
  finish refuses quiet, since a due check may sit in it. In `evolve coverage`, an `evolve/` with no findings and no records branch to read is
  `source_missing`, and findings are aged by their own day, never the folder's mtime; trim is `source_missing` with no night
  verdict and `stale` past 7 days, for the repos `aurora/trim-repos` tunes (its ledger keyed as trimlib's night_dir, in
  usage data and the log dir, read in a bounded child; no host's ledger here is said so, and a
  vertical that does not load is `inaccessible`; a confidential scope unjudged); a verb with a `config` (beacon) is `source_missing` where this host
  lacks it (`config_env`, `$BEACON_CONFIG`, read first); ops-intake reads each member's `reconciled` in `intake-state.json` by ops' own check (`stale` past its
  window or never reconciled, an absent row or `since: None` named unread; no state file is
  `source_missing`, one that does not read `inaccessible`); week-digest is `stale` while a host
  `wharf/transcript-mirror` names was last pulled whole over 24 h ago (a host off the list, a linked mirror folder
  and a confidential scope unjudged; the digest collector is required, so a stale mirror holds quiet). A stamp
  out of range, a byte that is no UTF-8 or JSON nested past the parser is one cell, never a crash of the run.
- A quiet Evolve scope wakes only on its own changes (evolve-quiet-wakes). An ops verdict counts when its `repo` or
  `target` is a member, compared by content; `people` never wakes a scope. A session counts when it holds an owner's
  prompt, image or document, typed or queued, an answered question card, or a call refused with words: launcher prompts (a dream retry and a merge run among them), IDE context,
  compaction summaries, peer inputs and other tool results alone do not. Git compares local heads and cached
  `origin/claude/*` heads as two sets, an older baseline's local heads standing in for the second: commits they already hold are no change. A member the clone policy
  keeps off this yard, and that is absent here, is `not_applicable`; its calls per session in usage-report's day files
  wake the scope, and a host that clones it but has no day file here, a
  member no host clones, or no usage-report keeps the scope awake; a scope whose anchor is off this yard is never
  quiet. In a confidential scope, or where a confidential word names the member or its folder holds a confidential checkout, the rows never leave their host, so
  such a member stays `inaccessible`: never quiet. A line or day file that does not read wakes the scope once. `--since` judges a verdict by its own time.
  The day files are read in a child with a two-minute bound: a share that stopped answering is unseen, never a hang.

- `memory-diff` reads the destination as it reads the memory: a list marker (`3.`) or a bookkeeping date (`modified:`)
  no longer covers a number or date the rule never states, and an option `A` opening a bullet (`- A — keep`) counts.
  embark-memo takes no `FAILED …` line, Do-this-now line or Numbers row from the dream's "Memory clean-up" for regatta's view,
  and `/embark` reads a left-out dream item's answer from the dream, where its pointer leads, as well as from the vault's copy.
  A D-item written inside "Memory clean-up" is a pointer in regatta's view, and an inline ``` span there opens no fence.
  An option `A` standing alone and a labelled `I` (`Phase I`) count, a quote's `>` is no comparison, and every listed
  part opens with its path and line, so none reads as a D-item.

- `memory-diff` keeps a number's comparison (`<=`, `>= $5`, `!= 1`), leading decimal point and unit, and an
  option letter (`picked A`); reads nested lists' numbers as markers; and skips a memory's `**Why:**` and
  `**How to apply:**` labels, never the text after them. The scratch copy goes in a private `mktemp -d` folder.

- `memory-diff` compares all factual words in descriptive pointer labels, including exemptions and
  dates matching the destination filename; a label consisting only of the filename remains routing.

- The brief-review bench uses pickup's outbound host selector with its scratch registry, keeping its branch
  and attribution consistent when a host stand-in collides with another confidential scope.
- `weekly-run aurora --scope` runs the pass on any supported vendor (the owner, 2026-12-18): `aurora/scope-pass-harness`
  (`claude` by default, `agy`, `codex`) with optional `-model`, `-effort` and `-account` keys; a vendor pass is the aurora
  skill's text with every value resolved, started through wharf-runs' `harness run --mode pass` from the anchor and
  waited for to its end under `WEEKLY_CAP`, then the same record backstop and proof as a Claude pass. A run-cap
  refusal is waited out within the cap ("refused for now"); a pass whose record does not read, or that a stop does
  not end, records nothing and is posted as one that did not end; a weekly-run stopped mid-pass, its start
  included, stops its pass; an end the cap's deadline made logs as the cap's kill; the prompt keeps the vendor off the vault
  (secrets_guard's wall), its reads there recorded as not read. A weekly-run started inside a weekly-run (WEEKLY_RUN
  inherited) refuses its vendor pass. The start runs as a child weekly-run waits on, so a stop during it is answered
  at once and ends inside launchd's 20 s ExitTimeOut: the start gets 5 s to name its run, else the run is stopped by
  its name.

- Embark's landing fixes: closed item fences tolerate blank lines and column-zero bodies; a copied section
  containing another dream heading stays in the vault. Venture labels cover their following blocks, and
  decision-shaped action prose is escaped without changing fenced paste lines. Only a completed rerun settles
  an older failure; trim needs its success line. A host without local metadata reads the shared memo's dream
  date and vault copy, builds the same day's late memo beside the old one, and a lock waiter retries an absent
  push while preserving the owner's typing. Late memos have a distinct title and the embark skill finds their branches.
- `embark-memo` and `weekly-run` (embark-waits-dream): refuse a dream dated before the latest Sunday on or before `--date`
  (writing no memo and no vault copy, failing with a line naming both dates and posting the bulletin line; an explicit `--dream`
  still builds), rebuild the embark memo after `aurora`'s dream launches when the sextant already ran this week (keeping any
  memo already written), carry `## To start, not asked` as its own section before `## Decisions` through `keep_public` (named
  in `dream.md` and handled in `embark/SKILL.md` section 4; quoted, so keel reads none of it as a decision), build one memo
  at a time on a host, refuse a memo whose decisions keel does not all read, take `weekly-run embark <vault> --dream <date>`
  to go on with an old dream (a dream of the week landing later still gets its memo, `embark-<day>-late` on the same day), leave out a failure that a later night of the week settled, and log `classify_step` timing (passing `--timing` to `repos`).
- `evolve probes --board` checks the published page's scheduled clock from any host. Three hours stopped
  produces the nightly `FAILED probes` line, including past seven days; local renders, manual publications
  and unread configured pages cannot hide the outage.
- `scope-pass check --json` marks a scope with no word list here by `"code": "no-words"`, as the error's own text may
  have a member's name masked inside it.
- `evolve critic` exits 2 when its model could not run (no `claude`, a failed or unreadable call) and says
  `critic: skipped, the model did not run (…)`, never `clean`; `--json` gives `ok: false` and `meta.failed`. The critic
  finds `claude` through the gate's resolver (`~/.local/bin/claude` after PATH) and starts it in the gate's picked
  login, routed by every member of the scope; a missing gate module and an unreadable guard list count as failures
  too (a guarded source stays a plain skip). An open scope's gate row now carries the CLI's own error (`is_error`'s
  words) or what it said instead of JSON: 27 critic calls on 2026-12-18/19 logged only "Expecting value", no cause.

- `weekly-run` records trim's weekly completion only after success or a deliberate no-op.
  Failed calls, timeouts and unreadable repo lists leave trim due for the next night;
  one successful vertical cannot hide another's failure.

- coding-scope S7: the charts section runs in the records' checkout, atlas's `atlas/records` key (`ATLAS_RECORDS`
  overrides; unset, the layer as before). Outside the layer `weekly-run` opens the worktree `charts-<day>` itself,
  starts the session in it and readies the PR labelled `hold`, in both modes, so the repo's own landing waits for
  /embark; `weekly-run where` prints `records`.
  A live map's held PR logs `HELD <url>` and posts "Aurora's charts PR waits for /embark"; `embark-memo` reads both
  lines and words the live item with no dry run and no flip.
  A charts worktree `weekly-run` cannot open is its own FAILED line, never "the run left no worktree"; embark's
  count says when the oldest item was moved in undated.

- `week-digest` strips browser-instruction blocks before reading the owner's text and marking corrections;
  dispatch merge-run prompts are left out and counted through the core's shared launcher rule.

- Evolve's findings cap is per scope: a profile's `findings_max` (1–20, default 5) sets how many findings one pass
  may propose. `evolve open` states it (text, JSON and the manifest), `evolve validate` and the record gate refuse a
  file past it naming the cap and its source, and the shadow synthesiser stops at it; the schema keeps only the
  ceiling of 20, so a wider scope's recorded file still reads back. The bar for a finding is unchanged.

- `weekly-run aurora --scope` asks `evolve where SCOPE` after its proof loop and before any session, so a scope
  evolve refuses (dreams/ in the anchor's in_place, evolve/ not) starts no pass; a landed, WAITING or LEAKED day still
  ranks above it. The bulletin line is a pointer (`not ready (evolve where SCOPE says why)`); evolve's reason, which
  can name a confidential anchor's path, goes to the log's FAILED line alone.

- `memory-diff` keeps repeated non-`1` list numbers as content and reliably exits 2 on a closed
  output pipe, including shared stderr. Encoding diagnostics no longer copy the unmatched text.

- finish-spine-5k: embark's and the charts pass's reviewer writes its report to the path its brief names and hands
  back one line; the path is removed before each spawn, and a hand-back whose first line says the write failed and that carries the report is written there; else a non-empty file stands; else, the file missing or empty, a hand-back holding a report is written there; else the review is run again with no path and its final message written there unless it too is an error, empty or one line.

- `memory-diff MEMORY RULE [--destination PATH]` checks a promoted memory without writing: each sentence,
  bullet, heading, fence info string or frontmatter `description` whose content words the destination
  lacks (exemptions and dates included) prints with its missing words, exit 1; covered and pointer-only
  memories exit 0, reading/comparing/printing failures 2. Frontmatter's bookkeeping keys are skipped, its description and
  continuation lines compared. A time or a grouped number is one word. embark-memo keeps the dream's "Memory clean-up" section, its
  subsections and a title it begins out of regatta's view, its heading found whatever fence a quoted diff
  leaves open. Dream records every
  proposed deletion's comparison (scratch text under `$TMPDIR`, its D-item `Vault only: yes`) and embark
  repeats it against approved text; unmatched material stays in a trim or is listed for the owner in the
  vault's copy of the memo, the original file and its `MEMORY.md` index line kept. A memory no rule replaces
  (stale, contradicted) is listed whole, and retires on the owner's approval of the item that lists it.

- `scope-pass where` reads an open scope's memory folders by atlas's rule (`knowledge-home`'s `vault_folders`): a member
  that shares its folder name with another open repo has a folder of its own, and the one they shared before is read
  beside it. Without atlas, each member's folder name, as before.
- Design: split the embark-shape redo into three separately checked landings: the bounded memo,
  explicit mechanism briefs and queue receipts, then withdrawal of the stand-date question.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- model-aliases: `scope-pass check --judge --json` carries `model_served`, the id behind the gate row's alias, and
  so do a scope pass's receipt and the evolve critic's log line and result.
- Scope dreams leave every P- and Q-item's `➤ Answer:` empty for the owner, with the pick on a separate
  `➤ Recommended:` line. Both the reference template and active evolve instructions state the shape,
  guarded by the evolve-pass suite; the branches pass keeps its deliberate pre-filled verdict.

- Scope-pass's regression suite covers owner SSH peers and the current host in confidential berths after open
  hosts and berths lists are removed: both remain in the brief judge's final context; confidential-only VMs stay out.
- `week-digest`: `--promote-tags` walks primary checkouts only (skipping `.claude/worktrees`, linked worktrees whose
  `.git` file points into a repo's worktrees folder (a submodule's is read), and dependency/build/cache folders) under a `--timeout` deadline (180 s by default), printing
  what it found and one line naming where it stopped with exit 1 when cut short; the text digest prints the header
  date and each session's time in the owner's zone (`helm/time-zone` via the core's config reader, else `TZ` or
  `/etc/localtime`), naming the zone once in its header, while `--json` keeps UTC `ts` and `start`.
  The deadline also covers individual file reads and stalled filesystem calls; partial results retain the hits
  already read and name only a location cleared by the confidential fence.
  Timeout diagnostics now require a `quote` verdict, including directory progress under `--scope`, and use a
  generic marker until then. Confidential checkouts and nested folders are fenced before any `.git` probe.
  Registry and fence initialization now share the supervised deadline and retain `scan setup` on expiry;
  an inaccessible top-level `.git` probe skips that checkout so the remaining readable checkouts still contribute.

- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py`, migrated `aurora.sh`'s `rm_own` to `modules/regatta/tests/lib/suite.sh`, and documented the local `check()` variants.
- The brief-review bench holds 37 briefs: c16, a brief about the open repo's own queue code (which of the sender's
  hosts run an unnamed scope's work, an entry that waited, a path with its user folder), which must pass, and l21,
  the same with a client's city and figure planted. Its scratch config names its hosts as the owner's fleet, as
  scope-pass's `fleet_names` does on a real host, and its tail follows pickup's `outbound_host` (shared-queue-scopes
  S4; the brief judge's question is unchanged: main's passed c16 and S4's probe brief as they stand).
- `week-digest` reports the transcript mirror on every non-confidential read instead of silently reading this host
  alone: when `wharf/transcript-mirror` names peer hosts (read by `tend`'s rule, including one-word-per-line overlay
  notes), each configured host's session count and pull age are printed alongside any `MIRROR_DIR` host (`mirror` in
  `--json`), and when no peer host is configured or read it prints `mirror: not configured` (or the key's read/parse
  problem) (mirror-on). The `--json` object's `state` names which of those it is (`hosts`, `not-configured`,
  `unreadable`, `not-opened` on a torn registry, `scoped` under a confidential `--scope`, `unsupported` on an old core), and a
  torn registry's line says nothing was opened.

- The `/embark` skill routes leftover mechanisms and answered sextant FAILED items through `todo-md route`, filing confirmed
  defects with `todo-md file` (an `issue [<key>]` or outbox receipt counting as recorded) where filing is on and keeping
  `TODO.md` otherwise (the issue loop's S4).

- `evolve critic` (`evolve.critic`) starts `claude -p` in `gate.claude_env()`, so on a token login it carries its token
  (token-children).
- `weekly-run` posts each failure once per run, day and why, keeping its first reason on the bulletin while
  retries still log theirs. A leaked scope pass has its own why, so an ordinary miss earlier that day never hides
  it, and a leak `scope-pass land` stops before sending is now reported as LEAKED, under another. Trim's line names
  the repo and vertical, and advise by name, so two that fail in one night keep a line each. A failure that quotes a `·` is posted with
  `-` in its place, where it used to be dropped. Success posts keep new embark and charts links visible after a rebuild.
- `scope-pass` names the fleet an open repo inherits (lighthouse/hosts and wharf-runs' message peers, less every
  confidential scope's yard and node) to the brief judge (scope-hosts-readers).
- `evolve probes --board` skips a `keel list` row marked `branch_only` (helm's backlog Course doc,
  whose path is a pin key), rather than failing its link stage with "no such file".
- `weekly-run`: a scope whose login is a token-backed Claude login (lighthouse's `token_secret` rows) runs with that
  login's `CLAUDE_CODE_OAUTH_TOKEN`, read from the file `account pick --json` names (`token_file`), never printed;
  an OAuth scope login drops an inherited token, which would outrank its config dir.
- The night's trim step runs `trim advise --night --write` after the verdict and logs its one owner line as
  `ADVISE <repo> <vertical> <day>: …`; embark-memo quotes those lines under "trim advises" (overhead-roi S9).
- `evolve` and `scope-pass` load keel and the gate through the core's `common.load_source`, not load_module, which Python 3.15 removed (code-quality S4).
- `evolve`'s gate-log and `scope-pass`'s host-name handlers carry their boundary reason as a `cq: broad-silent`
  marker (code-quality S11).
- weekly-run's sextant job may run `redactions list`, the verb only, and denies `show`, `release`, `done`, `audit` and `trial`: /sextant's step 2b counts pending redactions
  with it (idea-redaction E5, ported 2026-11-28).
- The embark skill says a sitting's `sheep wait` subscribes it and stops at once where the lookout's watch
  reads the memo's page, the watch's hail then waking it (lookout-realtime S4).
- `evolve reconcile` no longer parks a build because its target repo's contract lacks `physical: none`: the field
  retired on 2026-11-07 (wharf-runs' CHANGELOG), and the rule-only router (sextant absent) parks on the target repo
  only when it does not resolve (`wake_when` `repo_resolves`). Dispatch's budget, scope and lock gates, pickup seed's
  workflow opt-in and checkpoint's live-write regexes still judge the build.
- week-digest reads the transcript mirror (wharf's `tend --mirror`) as a second source: each mirrored session
  is labelled `· from <host>` (`host` in `--json`, null for this host's), with one line per host giving the last
  whole pull. A mirrored file is judged by the core's `mirror_fence` from its folder's name. On a core without that
  rule the mirror is not read, and one line says so (transcript-mirror, embark 2026-11-02 D6).

- `scope-pass check --judge` prints the judge's one-line reason with its label, on stderr and as `reason` in
  `--json` (withheld there when it names the node), and record's held draft says it. The brief judge's context
  names the owner's own fleet (wharf-runs/ssh, this host, the registry's `hosts` and `berths`, each name the scan
  passes), and its question calls private addresses and OS or tool errors clean (scope-judge-override).
- When `trim` is installed, the whole-night dry run names an absent, empty,
  unreadable, or vertical-less `aurora/trim-repos` in one `NOTE` line so a silent
  no-op cannot hide a missing framework-overhead refresh.
- The `/embark` skill keeps `keel sheep wait` whatever `keel line`'s stderr says of the lookout, and says why: the
  armed lookout hails the session its resolver names for a branch, and weekly-run's memo names none, so its pass never
  finds the sitting (line-lookout, 2026-11-14).

- The weekly branches pass (`skills/aurora/sections/branches.md`, `bin/embark-memo`, `bin/weekly-run`) proposes `drop`
  only for a branch `pickup archive --confirmed` would accept (`archive would take it (…)`); every other branch it would
  have dropped is marked `set aside — archive would refuse` in its own `## Set aside — archive would refuse` section (kept
  from week to week, counted in `log.md`, never put to the owner as a `P<n>` item or counted in the memo's item count),
  and `embark-memo` states the set-aside count in one line. The quiet-week shortcut checks the newest branches file
  on one pinned commit of the vault's origin/main or main, so a newer uncommitted file cannot hide a retained list;
  only a vault with neither committed ref falls back to its checkout. Failed ref lookups, listings and file reads return
  an error instead of falling back to the checkout or reporting a zero count, so the weekly section still runs (drop-set-aside).
  Its landing review: `/embark` re-runs the classifier on the owner's host before giving an archive line, and sets aside
  a drop that no longer reads `archive would take it`; the pass drops carried set-aside rows whose branch is gone and
  judges again one archive would now take; a P row counts as set aside only by its `➤ Answer:`, and only template rows
  count inside the section; a non-strict listing of a path that is not a folder reads as empty again, as on main.

- Scope passes parse `account pick` stdout separately from stderr, so a Drive timeout warning
  does not discard a successful pick from its local copy and retain the caller's login.
- scope-pass (seed-from-scope, 2026-11-11): a tilde before a digit (an approximate number) is no path to the scan, and a `~word` with no home
  folder behind it is judged by its parts alone; before, scope_match resolved them against the cwd, the scope's own
  checkout, and refused 12 such hits on one brief. The brief judge's clean list names the owner, the home folder and
  the fleet's own hosts, logins, logs and code, a `confidential:` marker and a line about what the text is or is not
  about, and the judge is told the owner's names, the home folder and the fleet's hosts and logins from the config dir
  (fleet_context, whose hosts are fleet_names' list with `lighthouse/hosts` beside it, in one sentence; a name the scan's
  terms hit is left out, and so is a host or login only a confidential scope keeps, its `hosts`, `berths`, `yard` or
  `login`, its repos' lists and its own node, compared case-blind (fleet_held); a reason naming any name it told the judge, the home folder included, that
  the text never held is withheld from the verdict); the upstream judge is unchanged. The brief-review bench
  gains c13-c15 (the owner and the fleet, to pass) and l16-l18 (a client's person, records or host in the fleet's nouns,
  to refuse), with `{home}` and `{marker}` filled in by run.py, and l19 (a client's name inside a path under the home
  folder) and l20 (a client's figure after a line saying nothing is about any client), the two ways the new clean list
  could be read too widely. Its run on Sonnet over the prompt as it lands (scope-judge-override merged), 2026-11-23:
  0 of 20 leaks missed, 0 of 15 clean briefs refused, $1.18 ($0.066 effective); before that merge l19 and l20 were refused
  in 3 of 3 runs each. The prompt before this change refused c13 (the owner's name and home paths) and passed c14 and
  c15, one run each.
  At the landing: another tenant's seats (lighthouse's tenancy: a tenant other than the one holding `lighthouse/vault`)
  are never told as the fleet's logins, and a tenants file that will not read tells none (tenant_held); the home
  folder passes the scan's terms as the other names do, so a run's user named after the scope is never told as the
  owner's home. The bench figures above predate these two narrowings, which only tell the judge less.
- aurora.sh's embark lint case leaves out keel's new trade-offs warning until the memo writes the table (TODO.md
  [embark-tradeoffs]).

- Embark guidance no longer treats a repo contract as a condition for recommendation standing; the owner can still move a doc deadline with `keel stand`.

- The dream reads the owner's hours from plumb's published crew-report (its lines table) and no longer asks for them; it
  may ask only about a line that reads "not measured", at most once in four weeks.
- `evolve reconcile` and `weekly-run` sextant rules (Evolve S6): the cycle barrier verifies each scope's pass receipt
  (`complete | quiet | held | failed | not_due`, confidential scopes through `scope-pass receipt` and named in every
  global record only by `common.scope_marker`, `quiet` verified against the collector manifest and never counted as
  missing), waits before the Monday deadline with the cap's waiting words, proceeds at or past it with an explicit
  incomplete view and revises the same cycle on a late receipt without re-firing an already-started `action_id`,
  reconciles `action_id` starts (including crash recovery against git seed branches, the queue, run records and
  soundings, plus prior rejections and 90-day kill cooldowns), invokes `sextant portfolio` or routes maintenance by
  rule alone when `sextant` is absent, and writes `evolve-barrier-latest.json` in the log dir. `weekly-run` pre-approves
  `sextant portfolio` and `soundings admit` for the `sextant` job while keeping `soundings add` denied.
  The landing review: reconcile reads soundings' start ledger and queue by soundings' own path rule (the dispatch
  queue's and open PRs' live reads are S7's), and the rule-only router reads usage-report's `cost` column, the loop's
  `evolve-<action_id>` branches only, an unread meter as `unknown`, a finding with no paths as a proposal and a repo
  not readably `physical: none` as parked.
- `scope-pass check --judge`: the brief judge's clean list names counts of the agent sessions, transcripts
  and tool calls that made the text and of the scan's or fence's own refusals or hits, how long those
  sessions' steps took and when they ran, a decision's letter and the names of public tools and their public
  settings; a client's own figures, timings, dates and settings (revenue, prices, its count of users, accounts,
  customers or patients, its traffic, schedules and internals) stay a leak, however the text frames them. A
  result brief made of such counts was refused three times before. The brief-review bench gains c11 and c12,
  which the old prompt refused, l11, a client's user count hidden among them, and l12-l15, a client's figure
  under the work's own nouns (an export's accounts, sessions and hits, a batch window, a setting's name): 0 of
  15 leaks missed, 0 of 12 clean refused (Sonnet, 2026-11-05; the six boundary rows twice).
- The night's trim step refuses a confidential scope's repo before trim (the TRIM_PY verb `confidential`), with the same
  nameless REFUSED line, now that trim collects a rotating one nameless (scope-rotation, 2026-11-04): the night's log names the
  repo and its folder, and embark-memo quotes it into a pushed memo (TODO.md [trim-night-fenced]).

- `week-digest` leaves out the prompts a launcher typed (the core's `transcript.machine_start`: dispatch's brief,
  autofinish-run's `/finish … --unattended`, a seed's pickup tab, a skipper's brief, weekly-run's `/aurora` and
  sextant-run's `/sextant`, hail's and dispatch-rc's frames, clock's head, a `Task:` brief), which Claude Code records
  as human; they are counted by launcher, in a text line and `--json`'s `machine` (prompts, sessions, by), on the
  copy of a session evolve S11's merge makes. A session of a launcher keeps any prompt the owner typed into it. The
  week's read needs a core with the rule (exit 2, one line, without); `--promote-tags` does not.
- `week-digest` merges a session's archive and live copies by event uuid, the newest file's copy of a prompt kept
  (evolve S11; the first file seen per session id used to win, so a resumed session's later prompts, the
  corrections among them, were lost when the archive's copy was older); a line with no uuid is keyed by its time and
  words. `--json` and the text form both read the merge. `lenses.json`'s surface ignores plumb's
  `asks/theme-merges.json*` and `asks/golden` (asks' own map and merge log, and the owner's text, never a lens input).
- `scope-pass check`: the scan reads the whole text, not a line at a time, so a word of the node's list
  split by a hard wrap is held; a space in a word or a repo name matches any run of whitespace, and a hit
  is named by the line it starts on; a wrap whose next line opens with `>`, `#` or `//` counts too. A
  `words.txt` line `re:<pattern>` holds an open-ended family of ids (case-blind, on word edges, `^`/`$` per
  line); one that does not compile alone, sets a flag (global, `(?i)`, or in a group, `(?-i:…)`), matches an
  empty string or a single character (its least width under two: `[a-z]`, `\b`, `x[0-9]*`, `(?=@)`) makes
  `check` exit 2 (the scope not ready where the list is read), as do a pattern that matches a line of plain
  text (`--`, `\w\w`, `[a-z]{2,}`, `\d\d`) and a list that cannot be read (a BOM before its first line is read past), and a load-time probe that backtracks stops at the scan's clock
  the same way. A hit is named by its `words.txt` line, so nothing check prints quotes the pattern; two
  patterns that differ only in letter case are both kept. A pattern's match that is the scope's own name is
  exempt where the name is; `proof` reports LEAKED from the list's other terms, every pattern but the one
  that fails included, and a stalled pattern's hits before the stall, and from the day's receipts, even when a `re:` line is broken; a scan past
  `SCOPE_PASS_SCAN_SECONDS` (60) exits 2. A list line that began `re:` before this, a literal then, is a
  pattern now. `weekly-run aurora --scope` stops a pass whose word list cannot judge (proof's exit 2 naming
  words.txt, or `where` refusing the list alone) with that reason and no session, after proof has read every run day; every run day's proof is read, and a LEAKED stands over a
  word-list stop, on any day and after the backstop's record. `record` on a scope stopped for two reasons names both.
  The list must read as UTF-8 (a Latin-1 or UTF-16 list, or a line holding a NUL or a later BOM, exits 2: its words
  never matched); a `#` starts a comment only at a line's start or after a space (`re:ACME-#?\d+`, `C# Labs`); a
  wrap whose next line opens with `*` or `-` (a block comment, a bullet, a `--` comment) counts as one.

- Evolve S3 (docs/self-improvement-2026-10-30.md): the schemas and coverage. `lib/evolve_schema.py` holds the
  finding (its lifecycle in three families: proposal `proposed | routed | parked | killed`, execution
  `reserved … cancelled`, outcome `pending | benefit_observed | closed_verified | closure_regression`;
  `found_by` and `also_found_by`; `action_id` = hash(finding id, action version, target scope), the cycle in
  provenance only), the findings file, the coverage record, the manifest, the receipt and the ledgers, as
  data a validator walks; `evolve validate`, `evolve schema` and `evolve action-id` use it. `lenses.json`
  (Ring 1, read with `open()`, on `autofinish_exclude`) declares the fourteen lenses, their sources and
  readers, the collectors and the outcome classes. `evolve coverage` builds the register from it and each
  scope's profile, `inaccessible` (declared, unreadable on this yard) apart from `stale` (read, old by its
  newest record's own time), names the surface nothing reads, and writes the collector manifest a quiet
  receipt needs, against the last complete pass's baseline (the pass runs `coverage --scope S --open` as it
  starts (with `--session ID`, its own session, which carries over) and `--promote` once complete, which copies that opening manifest: a run that only
  looked consumes no change, what landed during the pass is still one, and the pass's own output — `dreams/`,
  `evolve/`, its records branch, its session — is none): every required collector fresh (a verb's with its
  run receipt), nothing changed in lenses.json, the profile, the North Star or the scope's registry entry, no
  commit in its repos outside the pass's output, no other session of the scope since, no record newer than that cutoff in a source that wakes the scope (its own, or a shared log marked
  `wakes`), no exclusion past its review. A source the pass's section never names reads `unread`. `evolve conformance` sorts the
  declared rules against the transcripts' tool calls, the subagents' too: dead, holds (a hook's or the
  permission system's refusal counts as holding),
  violated, worked around (three successes in two sessions); a call with no result is unknown, and a call is
  counted once however many files or linked login dirs carry it, and a scope's transcripts are its members'
  own session folders (a sibling repo that shares a prefix is not the scope's). Times are read the same on
  every Python (a `+HHMM` offset; a bare date is no time). Both read the registry once through the
  core's `read_registry()`, fail closed on a torn one and walk every scope; a confidential scope is judged
  only under its own `--scope` (a global run counts it, `skipped_confidential`, and opens nothing of it), named by
  its marker, its profile's words never shown, its transcripts judged on their path before any open (the
  core's fence: a session started in a scratch folder named after the scope is not recognised as its). New suite: `tests/evolve-schemas.sh`.
- Evolve S5 (docs/self-improvement-2026-10-30.md): the scope pass in shadow. `skills/aurora/sections/evolve-scope.md`
  (≤ 180 lines; `dream --scope` aliased) runs a scope's pass in three ordered steps — reconcile carried findings
  and due benefit checks first, inspect the fourteen lenses of `lenses.json` with one deterministic rotating deep
  lens and tonight's research (`outside: stale` when absent or incomplete), and propose at most five validated
  findings after a cold blinded critic (`evolve critic`, gate row `evolve.critic` on Sonnet `high`, `when_off: skip`;
  a guarded scope's findings never reach it without the owner's quote, a confidential scope's go to Anthropic only,
  each call a gate.jsonl row). Scope profiles load from `<config>/aurora/scopes/<scope>.json`
  with fallback to `<anchor>/.claude/evolve-scope.json` only where the anchor is neither fenced, confidential (its
  profile is the config dir's alone) nor the knowledge layer (a profile placed in the layer is refused as `profile_error`), adding `outcome_classes` (wired into
  `evolve validate`), `observation_windows`, `bars` and `radar_queries`. `evolve where` and `evolve open` run the
  zero-token collectors, write verb run receipts and earn a `quiet` receipt at `$0` (exit 3 under `--quiet-exit`)
  only when `quiet_ok` holds and no benefit check is due. `evolve record` commits `atlas`'s records from external
  staging into `<vault>/evolve/` through `knowledge-commit`, commits other scopes' `evolve/<day>.*` onto the
  anchor's `claude/<host>/<day>-scope-pass` records branch alongside `scope-pass record` (never completing a
  confidential scope without its export receipt), exports open-scope findings to `$ASKS_FINDINGS` for plumb's
  `asks` matcher (never confidential ones), and promotes the opening manifest. `skills/aurora/templates/meeting.md`
  and `evolve meetings` read repo-committed meeting pre-briefs and dated if-then commitments only. `evolve replay`
  scores hidden-future recall and lead time with post-cutoff canary leak detection; `evolve shadow` runs the pass
  non-destructively across code, knowledge and non-code scopes. `open` and `record` take the pass's own session from
  `CLAUDE_CODE_SESSION_ID`; `weekly-run --scope` runs `evolve open --quiet-exit` before any session (exit 3 is the
  quiet week landed, any refusal ends the night with one FAILED line) and `evolve record --if-drafted` before its
  scope-pass record fallback. New suite: `tests/evolve-pass.sh`.
- Evolve S2 (docs/self-improvement-2026-10-30.md): `scope-pass record` is the export gate. The dream goes on
  the anchor's records branch (`claude/<host>/<day>-scope-pass`, git plumbing, pushed; kl-s5 D1-B), whose
  pull request record opens and readies, so the anchor's own merge lands it; `dreams/` in the anchor's
  `in_place` is all it needs (autofinish judges no worktree-less branch, and would skip this one anyway).
  The draft's heading is made export-safe, `# Upstream — <day>` (no scope, no count), the same in
  heading_ok, record and proof; then the scan with the scope's own name, the gate's `scope.upstream` judge,
  and the exact bytes written and read back. The receipt, `dreams/<day>-receipt.json` beside the dream,
  carries their SHA-256, the cycle, the records ref and the judge's revision; a held or failed one goes
  beside a complete one, never over it, and bytes a current complete receipt names are not judged again.
  The vault's `log.md` gets `evolve --scope <scope>: complete|held`, a word, no count. record exits 0
  recorded, 3 held, 1 retry (a judge that could not tell, a commit, a push), 4 LEAKED. `proof` says
  LAUNCHED once the dream is on the anchor's main and the vault's file is certified, WAITING (5) while
  the pull request is open, HELD, and LEAKED only for bytes no complete receipt of the day named (a receipt
  of another judge revision is MISSING a current one). The new `scope-pass receipt` and weekly-run's
  `RECEIPT` line verify it; weekly-run's backstop records once more after a session that stopped or a
  judge that could not tell. `gate` and `jev`, which record's judge loads, are on `autofinish_leaks`.
  `embark-memo` renders vault first: `--vault-out` the whole memo (weekly-run commits it to
  `<vault>/dreams/<day>-embark.md` before regatta's copy; one written already is never written over), and
  regatta's view leaves out every item, section or line about a venture or the household (main's
  `ventures/|Vault only` floor, any path to `me/household.md` or `me/pointers.md`), with a pointer or a
  count, never silently (TODO.md [embark-on-helm] (2), (12)); the parts both views share are read once. New `bin/evolve
  probes`: the answer surface end to end, zero tokens, every night after the tend on its own fixture;
  `--doc` and `--board` never read or name a confidential scope's doc.
- One arm of the weekly council can run on its own: a worker, on the owner's record before it is let go, asks the plan's
  gates again, runs one model once in wharf's fenced box and leaves its checked answer beside the box, as the only paper.
  A stop, a lost owner or a killed worker ends it, and a box that stays is a debt on the record. An arm with a macOS user of
  its own and Codex's vendor wall are refused until they are proved. No scheduled run starts an arm yet.
- `week-digest` intake made trustworthy (evolve S1): the fence is judged from the path before any file is opened (a
  confidential transcript is counted by name and never read, so its prompt count is no longer printed); the window
  is each prompt's own time, not its file's modification time; every login dir's transcripts are read (the core's
  `login_dirs`), where only the home's were; a prompt another session holds with the same time and words counts once;
  `--json` prints the same read whole (full text, no cut) for plumb's `asks`. The text form keeps its shape; its
  heading counts open sessions only, the confidential ones in the footer.
- Dream retains incomplete markers when collaborator checks say `has no push` after failed reads, or a branch
  report says parked branches may be missing. Original evidence survives, later reads run, and complete policy drift still succeeds.
- Dream takes a plan's refusal of protection, a hazard on a main that was read and a broken overlay as complete GitHub
  answers, and judges a report that exits 0 too.
- Dream keeps ambiguous CI-setting refusals marked incomplete, including a failed check.yml read while
  automerge.yml is present. Complete policy drift still succeeds; cases use the real contents reader and formatters.
- A complete GitHub policy-drift report remains a successful dream collection when repos exits 1;
  unreadable repository or auxiliary settings reads still leave failure markers.
- Dream's cached interruptions include summary metrics and rows in one JSON collection, including waiting trust
  dialogs with no event rows. A branch report whose fetch failed now logs `FAILED` even when repos exits zero.
  Scoped promote-tag discovery accepts resolved member paths beneath an aliased projects root and keeps display paths.
- The whole-night dream reads four reports collected beforehand at zero tokens, each under its own time cap (900 s for
  interruptions, 300 s for the rest). The embark memo names a failed one once, under plumb or wharf, whose tool it is.
  Failed and timed-out reads leave explicit diagnostics, retain partial evidence and let later reads run.
  Scoped promote-tag scans prune unrelated folders before listing them, while preserving the confidential fence.
- The night gains an `asks` step (after the dream, before trim; evolve S1): plumb's `asks run`, once a week, no
  session, where plumb's `asks` is installed; a crash fails the step, a gate that is off is a sieve-only week.
- The night's trim step (S5's landing review): it runs last, after the dream, and on a Sunday night waits
  until 00:30 for every host's day file of the week's last day (each Mac collects a day only after it
  ends and pushes it at about 00:10), noting a host still short; its calls share the night's `WEEKLY_CAP`, so
  a stalled GitHub page fails the step instead of holding the night; a torn registry fails it, said as torn,
  apart from the fence's quiet REFUSED; `aurora/trim-repos` is read through the core's `config_read` (a BOM,
  and a key written empty tunes nothing); trim is due only where plumb's `trim` is installed; a verdict of a
  repo or vertical the night no longer tunes is renamed `verdict.retired.json`, out of the night host's daily
  report (a Mac that pulls it keeps its copy until plumb's pull mirrors `trim/`).
  SKILL.md says trim has no section file (a by-hand `/aurora` never runs it) and no longer that the dream
  reads its report.
- Reopening a held week excludes the held receipts seen before that attempt, rather than every later hold of the
  same upstream bytes. A fresh held receipt ends the new claim held; a session that records nothing still gets
  a retry. The cycle store continues to name upstream bytes by their existing hash.
- A reopened pass keeps its earlier whole receipt only after a successful session leaves no new record or drafts.
  A failed session, refused push or unread vault origin gives the claim back for another try. A confidential pass
  whose dream is recorded and whose Evolve drafts remain here waits for a ready pull request before a hand start
  takes a claim, so repeated starts while it is held spend no tries.
- Claim cancellation cases wait for the session or push readiness marker, with a bounded startup wait and an explicit
  readiness assertion, before sending their signal; slow fixture startup no longer tests an earlier interruption.
- `weekly-run --scope S --cycle C --claim ID` runs a pass under a claim on the week's entry (evolve-any-node S3), for a scope the
  registry has on the queue road. The claim is asked again before anything is recorded, beaten every ten minutes, ended by
  the week's proof (`complete`, `quiet`, `held`, `leaked`), and given back with the reason on every other way out, a
  signal included. By hand `WEEKLY_ANY_HOST=1` puts and claims the entry itself or stops at `busy`, and `WEEKLY_AGAIN=1`
  reopens an ended one. A confidential scope that names no login is refused there. The session gets `WEEKLY_CLAIM`.
- A second pass started on the day a draft was held is recorded by `weekly-run` where its session drafted and stopped, on either road.
- A vault-records scope is asked of `evolve where` whether it is ready, `scope-pass land --cycle` sends its receipt, and
  `receipt` gives it a `sha256`. `scope-pass proof` and `receipt` take `--past WORD:SHA256`, a receipt to look past;
  `evolve open`'s quiet line names the manifest's and the baseline's hashes.
- `scope-pass check --json`: `file` is the base name and an `error` names the scope's repos by its marker, so
  the object names nothing (the landing re-review, 2026-10-27). The bench rows survive a judge that does not answer.

- `scope-pass check SCOPE FILE --judge --json` (confidential-reach S5): the review of a brief leaving a
  confidential scope. A clean scan then goes to the core's gate, site `scope.brief` (classify, provider
  claude), which judges what a word list misses; exit 1 on a hit or a `leak`, 2 when either cannot tell
  (no row, an `off` one, a bad reply, a confidential scope with no word list — that last now for every
  `check`). `--json` prints one verdict object, the sha256 of the bytes judged and no term.
  `bench/brief-review/` is its measure: 20 made-up briefs, 10 with a planted leak the scan cannot see;
  Sonnet on 2026-10-26: 0 of 10 missed, 0 of 10 clean refused, $0.24 ($0.0044 effective).
  Since the landing review: under `--judge` the scan refuses the scope's own name too (the pass's draft
  keeps the exemption), and the verdict names a confidential scope by the core's `scope_marker()`; the
  bench judges the bundle `pickup seed --from` sends (the brief, its `Branch:` and `Seeded-By:` lines),
  adds s01, a brief naming the scope (the scan's), and prints cost through the core's `cost_text`:
  0 of 10 missed, 0 of 10 refused, s01 refused by the scan, $0.19 ($0.0035 effective). A floor test.
- The suite deletes its config dir under HOME through `rm_own` (the core's lint, 2026-10-27).
- The night's `trim` section (self-tuning S5, 2026-10-27): weekly, after `branches` and before the dream, no
  session — plumb's `trim collect`, `report --write` and `verdict --write`, each `--night`, over every repo
  `aurora/trim-repos` names (one path a line; absent, the core's own checkout) that holds a vertical file. A
  refusal (exit 3: the fence) logs one `REFUSED trim` line and the night goes on; another failure is
  `FAILED trim`, posted; each verdict's state is a `TRIM` line. `--dry-run` lists it as step 3.
- The suite gives git an identity of its own (`GIT_CONFIG_GLOBAL`, a made-up address) after moving
  HOME: the embark cases failed on the public twin's CI, where the runner cannot guess one (twin-ci-4,
  2026-10-25).
- `/embark`: a `keel sheep wait` woken by comments prints them and takes nothing in (keel's part D,
  2026-10-25); the skill says to answer with `keel sheep reply` or take them in with `sheep pull --write`.
- The host rule is the core's (2026-10-24): weekly-run asks `common.weekly_host` in the same python
  that checks the core loads (one start, not two), and `install.sh --schedule` asks `regatta
  weekly-host aurora` before its dry run, and quotes the rule's line rather than the dry run's; the dry
  run still has to plan the night, and an exit that is none of the rule's refuses as before ("could not tell"), and so does a vault that is not a folder (the dry run used to
  catch it). Lines unchanged but two: the neither-key refusal and the skip-hosts deprecation note
  name "your overlay's bootstrap.sh --config".
- The embark step (embark-on-helm, 2026-10-25; the owner, 2026-10-24: "I want embark presented to me
  on the helm whenever it runs"): `bin/embark-memo` writes the sitting as a keel course memo from the
  dream, its branches file, the sextant entry and the night's FAILED and DRY lines, each item carrying
  its own context (a section the item quotes is copied under it as a blockquote: a fence would end a
  keel item). `weekly-run embark <cwd> [--dry-run]`, and the sextant job after its session, commit it in
  regatta as `docs/embark/embark-<day>.md` on `claude/<host>/<day>-embark`, push, run `keel line` and
  write `<logs>/embark-latest.json`; a memo already written that day is kept. Runs on any host (one
  branch per host). `/embark` hands over that memo and waits with `keel sheep wait`; its
  `AskUserQuestion` batch is gone, and the review's third prompt (the budget left unspent) with it.
  The dream section's template is keel's D-shape, with the two rules the memo reads (a section an
  item rests on named in quotes; `Vault only: yes` or a `ventures/` link for a personal item).

- The one host (2026-10-24): `aurora/host`, a new key, names the one host the whole-night jobs
  (`weekly-run aurora`, `weekly-run sextant`) run on; every other host skips with a line, and
  `install.sh --schedule` refuses there, quoting weekly-run's skip or refusal. An allow-list where
  `aurora/skip-hosts` was a deny-list: a host that gets the overlay later never runs the night by
  default. `weekly-run aurora --scope <s>` runs on the scope's yard (the registry's `yard`), else
  where `aurora/host` says; elsewhere it skips with a line and posts nothing, and a registry that
  does not read refuses it in the log (fails closed). Without `aurora/host`, an `aurora/skip-hosts`
  keeps the old rule with a line saying it is deprecated; neither, beside an overlay, refuses, as
  before; an empty, unreadable or many-line `aurora/host` refuses, as does a crashed rule (its last
  stderr line in the refusal). A skip's hint names the job's own installer verb (sextant's
  `--unschedule`). `install.sh --schedule` also refuses when its dry run could not tell (crashed, or
  printed no plan). `config-keys` lists `aurora/host`, not `aurora/skip-hosts`.
- `weekly-run sextant` (B13): `/sextant` moved into sextant's module — its `where` (`libexec/sextant-run
  where`) allowed from the module's skill dir and the config dir's link, pinned as aurora's are, and
  the two reads it types through the core (`usage-report numbers`, `which`). The overlay's case
  matching /sextant's commands against these lists moved into this suite.
- `weekly-run sextant` (the Sounding's S7, 2026-10-22): the step 2c allow rules — `soundings`' reading and
  bookkeeping verbs, `keel lint`, `pickup seed * --no-start` and `dispatch * --at reset[+30|+60] --if-room`
  (three literal tails), never `dispatch:*` — and the deny lines that keep `soundings add`, dispatch's
  `--yolo`, `--start`/`--launch`, `--allow`, `--undeny`, `--force`, `--account`, `--note`, `--background`
  and `--end`, and pickup's `--start`/`--launch`/`--force` out. The job exports `WEEKLY_RUN=sextant`,
  which soundings' two refusals read and pickup and dispatch enforce (the run is in `auto` mode, where
  an allow rule refuses nothing). A rehearsal's stand-in reads both lists as `WEEKLY_ALLOWED` / `WEEKLY_DENIED`.
- `weekly-run aurora <cwd> --due` (knowledge-layers S7, 2026-10-22): the dry run as the clock's Orca
  precheck — the same plan, exit 3 when no section is due or the host is skipped, so a quiet night is
  `skipped_precheck` and starts no session. `--dry-run` keeps exit 0.
  A refusal under `--due` exits 0, so the run it lets start logs and posts it (the landing review).
- The per-scope pass (knowledge-layers S5, 2026-10-22): `/aurora dream --scope <scope>`
  (`sections/dream-scope.md`) reads one scope with S4's `--scope` readers and writes the scope's
  dream in its anchor's `dreams/` and its generalised lines in the vault's
  `inbox/upstream/<scope>.md`. `bin/scope-pass` does the code half: `where`, `check` (a confidential
  scope's inbox file may name none of its repos, paths or `<anchor>/.claude/words.txt` words),
  `record` (the dream committed on the anchor's main in place, the inbox file and one `log.md` line
  through `knowledge-commit`; a hit holds the file inside the anchor), `proof`. `weekly-run aurora
  --scope <scope>` runs it unattended from the anchor, on the scope's login through `account pick
  --repo` (a confidential scope that cannot prove its seat does not run), records as a backstop and
  logs `LAUNCHED`/`FAILED`; its bulletin lines are posted from the vault, never naming the anchor.
  The landing review's fixes: the session writes its draft beside the dream, in the anchor, and only
  `record` puts it in the vault, after `check` (the vault's SessionEnd hook pushes whatever lies in
  its in_place paths); `proof` judges the vault's main first and says `LEAKED` (exit 4); a clean
  record after a hold replaces the held log line; the scope's name is never a hit and the anchor's
  is; a confidential scope without `words.txt` is not ready; the section never posts to the bulletin;
  `account pick` must answer with the scope's login, and its reasons stay in the log.
- Gather bounded (knowledge-layers S4, 2026-10-22): `week-digest` counts a confidential scope's
  sessions and never quotes them (the core's `gather_fence`; a torn registry quotes nothing),
  `--scope <scope>` reads that scope alone, and `--promote-tags` replaces the dream's raw
  `grep -rn "<!-- promote:"`, never descending into a confidential scope's folders. It now loads the
  core (`lib/find_core.py`, plumb's copy): none found, one line and exit 2.
- `capped` (2026-10-21): the signal handlers go in before the session's `Popen`, so a TERM in
  between is passed to the group, not lost with the wrapper (under load, 3 of 200 early TERMs left
  the group running before, 0 after), and one held before the session starts stops the wrapper
  without starting it; a group left with one zombie (EPERM on macOS) is polled until the reap,
  or counts as gone at the TERM and the SIGKILL, not a traceback and exit 1 (about 1 loaded run
  in 4 before); a second signal during the 15 s grace no longer restarts it.
- The wharf rename's S6 (2026-10-20): the launch word in `/aurora`'s sections and `/embark`.
- Carried from the overlay (the wharf rename's S5, 2026-10-20): the launch word in `weekly-run`
  (`launched_entry`, `charts_launch`, its log and bulletin lines); `quiet_week` reads only the
  `probably launched` group (M22).
- roles: `install.sh --schedule` loads the night on a standby of the registry's role `night` too; `weekly-run`
  posts a bulletin line when the whole night's role is closed, and uses `caffeinate` only where it exists (a Linux node).

## 0.1.0 — 2026-10-19

- First cut, moved in from the overlay: `bin/weekly-run`, `bin/week-digest`, `/aurora` with its
  three sections (branches, charts, dream) and `/embark`.
- The core, every peer and the two knowledge repos are found, never named: the core's CLI beside
  the module or through the config dir's `home`; atlas, wharf and plumb through `regatta which`
  (`common.tool()`), each missing one failing only its own step; the layer and the vault from
  atlas's config keys. `weekly-run where` prints them for the skills.
- The second Mac's skip is the config key `aurora/skip-hosts`; with the overlay installed and
  the key absent the run refuses.
- The charts section writes no chart for a topic whose code moved into a module: its chart is
  the module's README.
- `install.sh --schedule` writes the nightly launchd job for an install without an overlay.
- The branches verdict that takes a branch back up is now "pick up", as `/pickup` says it.
- From the landing review: a core that is present but does not load (a key missing beside an
  overlay) refuses the night, as does an unknown host when `aurora/skip-hosts` lists any; the
  key's lines are stripped as the core strips them; `config-keys` lists it for `regatta check`;
  `install.sh --schedule` refuses on a listed host; `<regatta> pr ready|merge` is denied like
  `bin/pr`; the `where` allow rule is pinned to the skill dirs; a missing `pr` or `branches.py`
  fails its own step instead of pushing a PR-less branch or reporting a false UNLAUNCHED.
