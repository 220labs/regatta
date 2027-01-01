# modules/wharf-runs — runs across the fleet

Read `README.md` first: it is the chart. For an agent:

- Public since the scrub (2026-10-22): every file here is on `.helloworld/allowlist.txt`, and both
  scans (the gate, and the overlay's substring grep of its private-names list) must stay clean.
  Owner, host, login and overlay path are config keys (README, "What it reads"); fixtures use
  `laptop`, `buildbox` (alias `buildbox-ssh`), Sam, `shop`, `example.invalid`.
- Which Mac is which is config, never code: a host name, an ssh alias or a Tailscale address is
  a line in `${REGATTA_CONFIG}/wharf-runs/`, read through the core's `config_read`. Tests use
  made-up names (`laptop`, `buildbox`) and documentation addresses (192.0.2.0/24, 198.51.100.0/24).
- `orca-host` is the one file `--on` copies to a peer, so it finds the core itself (an inline
  copy of helloworld's `lib/find_core.py`) and imports nothing else from this module.
- A peer tool (`scopes`, `account`) is reached through `common.tool()`; its absence is the line
  the README names, never a stack trace.
- `orca-host` changes a live Orca: in a session, `check` and `--dry-run` only, unless the owner
  asked for the change.
- `orca-serve-agent` runs on the Mac it installs the agent on (over ssh for a peer), so it reads
  that Mac's `${REGATTA_CONFIG}/wharf-runs/serve-label` itself and imports nothing: no core, no
  module. On Linux it writes the unit `node/agent.user-data.yaml` writes, and its suite diffs the
  two line for line: a change to one is made in the other. Its text is ASCII only (bash under a C locale over ssh read a multibyte character after a
  variable as part of its name, 2026-10-19). In a session, `--dry-run` only: it installs an
  always-on service, which is the owner's to do.
- The tools beside `orca-host` find the core by `lib/core_path.py` (wharf's, byte for byte: the
  check compares them) and each peer through `common.tool()`; a hard peer missing (wharf) is one
  line and exit 2, an optional one the fallback `tests/peers.sh` pins.
- `dispatch`, `dispatch-rc` and `autofinish-run` run every unattended session, this one included:
  a change to them runs `tests/test_dispatch.sh` and `tests/test_autofinish_run.sh` before it is
  saved in the main checkout. Their launchd jobs name the overlay's shim path where an overlay is
  installed, else this module in the main checkout — never a worktree's copy.
- A main-chain terminal stop can leave Claude Code `waiting`, so a usage-limit or sign-out judge reads both
  `idle` and `waiting`, with the synthetic/API-error provenance rule intact. Bind grace and recovery to the final
  registry record and one captured stop; an intermediate stop cannot lend a resumed idle turn zero grace. Do not key recovery
  on the dialog's `waitingFor` shape. prose: registry status and transcript provenance are independent runtime facts.
- Give each recovery status case its own HOME, config and queue. The fixtures share a
  repository/branch key, so a different temp path can still reuse the prior entry or cached exhaustion.
  prose: retained queue and login state depend on which cases ran first.
- Mock watcher sleep through a separate clock object. Shared `time.sleep` also drives subprocess
  waiting; fixture children need concurrent reaping and exit cleanup.
  prose: pipe closure, child exit and reaping depend on scheduling.
- A new lander road updates the launcher's `ROADS`, `ROAD_CAPS` and `ROAD_PREDICATES`, the queue's
  independent `FINISH_ROADS` validator, and helm's `lander_tick.STALL_ROADS`, or, for a road the queue's sweep alone
  puts, `SWEEP_ROADS` in both the launcher and `lander_tick`. Prove both the stopped outcome and the queued put: a passing predicate alone can still leave the queue refusing
  every retry (`tests/test_main_red.sh`). prose: the protocol crosses independent readers and writers.
- An embedded Python heredoc inside `"$(…)"` in a bash file holds no apostrophe, not even in a
  comment: bash 3.2 parses quotes there and the whole substitution goes wrong.
- A missing index stage with a glob in its path can make `git show :2:<path>` exit 0 with empty
  output (merge-hold-heal's modify/delete fixture, Linux). Test stage presence with
  `git cat-file blob :2:<path>` instead; an empty blob and an absent stage are different states.
- A finish's missing origin branch is final only on git's explicit `couldn't find remote ref`, read under
  `LC_ALL=C`, and only where the put's rights say origin held its tip (`origin_has_tip`: a failed push may leave the
  entry unpinned); other fetch failures hand it back. A landed proof must hold the queued tip: pass `required_tip`
  to `landed.judge`, since an older local branch's content proof can stand for less work, and `seen` alone
  supplies no content candidate. prose: a branch's local and queued tips can differ across hosts.
- `hail` reaches live sessions: in a session, `--dry-run` only, unless the owner asked for the hail.
  Its socket road posts only to a session idle 60 s or more, re-read just before the post (a post
  mid-turn lands at the receiver's next tool boundary), and `delivered` is read back from the
  receiver, never from the socket, which answers nothing. Its suite, `tests/test_hail.sh`, posts to
  fake inboxes only. The peer bundle embeds sources with `ascii()`: Python 3.9 reading a long
  non-ASCII line from stdin fails "Non-UTF-8 code".
- `yard-node` and `node/` (the yard node's design, S2, 2026-10-22) drive a live host over
  `ssh <alias> incus …` and `yard-node watch` resets a wedged cloud VM from `wharf-runs/nodes/<name>/reset`: in a session `render`, `check`, `watch --dry-run` and `--dry-run` only, unless the owner asked.
  Every private value is a line under `${REGATTA_CONFIG}/wharf-runs/node/`; a template placeholder
  is `@@NAME@@`, and one alone on its line becomes one line per value. `agent.user-data.yaml` names
  nothing of Incus (its suite greps for it): the same file boots a cloud instance. All four files and
  `tests/node.sh` are off `.helloworld/allowlist.txt` until listed (root AGENTS.md, Rules) and
  written as if public; the suite replays both word scans on them (N6).
- A node's owner tenancy must stand before its clone list expands (`tests/scope_hosts.py`): an unowned
  repo is open to every login in `account`, including an employer's seat. The owner tenant travels in the one
  tenancy handover (`TENANTS_HANDOVER`, opaque, on stdin), never a second road beside it: two copies of one tenant
  holding the same repos close each other. node-up's step_expand writes the plan only once that handover stands
  (holding every non-open clone it adds, with untenanted open-scope repos named in `CLONES_OPEN` and left in no
  tenant on the node), and refuses unread, linked or node-own tenancy.
- The node-up receiver runs from stdin before a checkout may exist. A shared login helper travels as source
  in that same bundle; adding an import alone makes fresh nodes fail before their clone/setup steps. The direct
  script prefers its own checkout's table over a configured core that may still be older.
- **A node cannot vouch for a repo it does not clone.** Symptom: a shared `up` that cloned builder-host's
  `node_lacks` by the guest's own tenancy would have put a client tenant's repo, or one outside the render's
  verdict, on a node every login of its walk reaches (the bug-1715 landing review: two such repos on the shared
  yard node, none in its handed tenant). Cause: a node's tenancy names only the tenants of what it clones. Clone
  only through the rendering Mac's plan (`up --node NAME`: expansion and CLONES_OPEN); `yard-node up` without
  `--node` makes a render-less guest's builders over its checkouts and refuses a guest with a clone plan or
  scope, as one rendered with `--node` has.
  prose: which tenant holds a repo on the Mac is runtime state the node cannot read, exercised by `tests/shared_node.py`.
- `clock` (knowledge-layers S7) changes a live scheduler with `schedule` and `fire`: in a session,
  `list`, `check`, `board` and `--dry-run` only, unless the owner asked for the job. Like `yard-node`
  it is off the allowlist until listed and written as if public: hosts, labels, the workspace and the
  script-job list are `wharf-runs/clock-*` config keys (its header); without `clock-scripts` the
  modules' own script jobs are the default (`DEFAULT_SCRIPTS`). Its suite, `tests/test_clock.sh`, runs
  against stand-ins for orca, launchctl (here and on the peer), ssh and scutil only, with the
  fixture's `laptop` and `buildbox`.
- Claude Code deletes a claude version that a Remote Control host still runs, and the host then
  fails every new session `spawn error: ENOENT`. Its cleanup (every claude start) keeps the
  cleaner's own version, the symlink's, each locked one and the 2 newest others, and the version
  lock has a single holder: once the first process on a version exits, no other process protects
  it (2.1.309's bundle, read 2026-10-23). `rc-hosts --check` (exit 1) and `--broken` (exit 3) fail on
  such a host, and `--reap` restarts it once every session has been idle 10 minutes (on a Mac the
  `wharf-runs/rc-hosts` key leaves out, its hosts are unwanted: `--check` and `--reap` leave them to retire,
  and `--broken` alone still fails one). Two things the key does not reach (its landing review, 2026-10-30):
  a host whose repo's `rc.label` does not start with the label prefix is never retired, as `unwanted()`
  globs the prefix only, though `--check` says the key keeps hosts off; and a wanted confidential host on
  the wrong login is no FAIL on a Mac the key leaves out, since that host only retires there. The probes and D1
  (answered A: the cleanup is not held off; revisit if `--broken` posts monthly): the private repo's
  `docs/rc-hosts-versions-2026-10-23.md`.
- check: `bash modules/wharf-runs/tests/check.sh`.
- A conditional REST poll keeps pagination metadata with its cached body: a 304 may omit Link as well as the
  body. Dropping that metadata can silently lose required contexts past page one. `test_check_ci` exercises
  multi-page 304 reuse and separate head caches. prose: the headers GitHub returns vary with the response.
- Fleet pinning reads canonical and rotated pending-answer batches in every worktree. A row's recorded branch
  owns its intake even after a checkout switches branches; file presence on the currently checked-out branch alone
  cannot protect undelivered feedback. prose: retained intake outlives the consumer process and its checkout.
- A broker's stdout EOF can precede its process exit. Collect startup stderr with a bounded wait after EOF;
  `poll()` alone can discard the refusal's diagnostic. prose: pipe closure and process reaping can race.
- A vendor round's `check` records a repaired green check green only where the loop ends on it and on its last
  round, where the narrow round reads it: below the cap a green there, with nothing found and no code moved, makes
  build-review refuse the review the tree still owes, and the build ends failed. After a cap, keep park's receipt on the vendor record:
  the queue uses its fix-round or answer road, while an absent receipt retains the existing person hold.
  Test `ended --vendor-record` with the supervisor's cap flags too: its generic failure word must preserve
  the receipt's settlement, and a direct `vendor_end_op` case cannot prove that caller path.
  prose: the check result and the cap's next move depend on what the launcher actually ran.
- A supervisor's clean exit and a vendor record's published tip are no completion proof by themselves. Check
  the current clean HEAD, match a vendor record's tip even in a proof fallback, read origin back and judge
  the final reply before settling built. A rejected settle must never fall back to launching a separate
  landing; a deferred yard launch requires a successful settle exit and one confirmed built park, even
  without a finish spec. An ended clean record recovered by the sweep stays unproved;
  a capped record's fix-round receipt with a recorded next hands off that next without proving completion.
  A Claude cap's receipt is `ended --cap-park`, a vendor's `cap_park`; both keep the loop end and session from
  `build-review show`: judge the recorded next by who put it
  and when (the session's own put, between the loop's cap end and park's record), never by its presence, which an
  earlier --next or a park whose put was not recorded would also give (issue 1277).
  The queue's prescribed pending ending completes a build only with this run's recorded continuation;
  that continuation clears no open ask or owed stamp. Stamp-only pending endings keep the hand-over judge's waivers.
  prose: the worktree and lease can move between a record, its proof and the settle, which the S4 cases exercise.
- A ledger attempt keeps the fire path's explicit failure class and code even at an older retry cap:
  a counter reaching its bound does not change the cause that later accounting groups by. A class set before a
  helper that sets its own (take_lock's give-up) is said again after it, or the cap's settle keeps the helper's.
  prose: which class a run carries at its cap depends on the road it took there, which the handler cases replay.
- A pre-start claim's settle must preserve an earlier live run's branch host, including through a
  waiting replacement promoted by `mine`. Ending the claim releases its reservation; the earlier run releases the branch.
  prose: the earlier run can outlive the claim's wait bound, which the handler cases reproduce.
- An interrupted review round does not replace an explicit API, usage-limit or process failure's retry
  class. Only an explicit review-cap end takes precedence and parks. The classifier cases use the real
  review gate with both records. prose: the failure and the unfinished review coexist only at run time.
- Finish-spec generation bypasses priority raises and their claim shortcut. An explicit priority belongs
  in the returned JSON; generating it spends no force mark. prose: a queued finish makes the priority
  shortcut return before the normal spec path, which the CLI cases exercise.
- A synthetic dispatcher start waits for the current call's claim receipt before appending its header.
  A fixed delay can publish before `size0` is sampled, making that start look like old log output.
  prose: whether preflight outlasts the fixture's delay depends on the host's load.
- `_claim` reads an entry before `s.do([{"op": "claim", ...}])` mints the new `lease_n`, so passing the pre-claim
  entry straight to `start_job` writes a stale `DISPATCH_QUEUE_LEASE` and causes every fired job's `mine`/`started`
  check to refuse as stale; read back the post-claim `lease_n` before `start_job`.
  prose: whether the claim minted `lease_n` from 0 or a prior lease depends on the store state at the swap.
- A ledger end word that follows a settle meets its entry parked, not running: `ended --launch-reason` arrives after
  the build parked `land`, still carrying its claim's DISPATCH_QUEUE_JOB and _LEASE, so a stale guard keyed on
  `state != running` drops it; cmd_branch_word hands the reason to `launch_declined_op`, which fences itself, first.
  A test harness that extracts `queue_ended` stubs every function it calls (`lease_lost_end`, `_stale_salvage`).
  prose: which state an entry holds when a later word arrives is the order of two processes' writes.
- `records()` must attach `_record_file` in both strict and lenient reads: returning-host sweep handlers
  (`sweep_stop_retired_runs`, `sweep_reconcile_lost_leases`) pass that path to `dispatch-rc stop-lost`, so
  omitting `_record_file` when `strict=False` silently disables lost-lease self-stop and salvage.
  prose: the record path is only known while scanning the runs directory.
- Routing permission must retain the authorized login identity through the builder's home selection and
  pre-prompt identity check. Nested review homes restore the previous active login, rather than clearing it.
  prose: a cached verdict and an outer conversation can outlive a later pick or a nested context.
- The fresh queue handler owns lifetime retries and owner waits: an older supervisor may still send
  `--park` for either. `build_ended_op` keeps a cut in its unfinished budget and gives a wait its answer wake.
  prose: a long-lived shell keeps the policy text it opened before deployment.
- The landing judge runs before the build settle. Carry its refusal with that settle; an earlier standalone
  reclassification finds no park. Asked settles keep the freed host fields that protect unpublished work.
  prose: the judge, queue write and answer can interleave; the supervisor and ledger cases cover their order.
- A finish's supervisor end and its waiter result can arrive in either order. `finish-result` folds the second
  word into the same lease's history row; `pr ready` freezes its head in the owning finish's protected state,
  bound to session, branch and PR. A deleted branch alone parks, and a merged PR's different head stays parked across sweeps.
  Preserve the job/lease/session fence and the same-tip death count when adding a lander wake.
  A first-death park must reach the shared reader's tombstone retry, including a supervisor-only or retirement
  tombstone converted without a waiter. Preserve its `died` park code and count; a person's put still respects `tomb_holds`,
  except over a `finish-pending` park, which only an explicit `--person` put clears (R6). Only a finish park whose wake
  is `lander` (a stop, a death, a timeout, a closed or conflicted PR) is taken by the lander, a new tip or a fix round;
  `head moved`, `branch-gone` and a spent budget stay a person's, `tomb_holds` aside. An outcome-less tombstone converts
  only after a sweep. A finish stop spends no step budget (`finish_stop`); a conflicted landing unlands only after
  `DIRTY_WAIT`, restack's chance; `park_spent` answers (road, why), and only its gone answers park branch-gone.
  The supported `landed` result alias takes `launched`'s completion verification before any done transition.
  Queued origin absence is no deletion while the owning host holds work or a finish never proved its first push.
  prose: outcome ordering and another writer's head are runtime races covered by the S8 cases.
- A vendor lifetime cap must retain its marker through both adapters: Codex raises `TimeoutExpired`,
  while Antigravity raises a refusal at the deadline. Mark the shared deadline's expiry too; an earlier
  refusal keeps its own cause. prose: otherwise the same cut is unfinished on one arm and unknown on the other.
- A vendor retry's built marker stays sticky within its step: a later failed check or review may commit nothing
  while the earlier build remains. A fresh build put must not inherit it.
  prose: repeated retries can add no commits, which only the runtime records and branch reveal.
- Landing content memos include the branch, fork and main commit ids; a negative result changes when main moves
  too. The slot-share's users coordinate scans through its stable directory inode, since atomically replaced
  data files cannot carry a shared lock. Every pass still reads live origin; publication acknowledgements keep
  their fresh reads after writes. prose: remote rewrites and concurrent users cannot be inferred from tracking refs.
- A pass's origin snapshot cannot see a push made after it, and a build put records no tip to compare: every positive
  answer `landed_or_closed` gives (landed at the gate, a closed PR, a gone branch) is confirmed by one live read of
  origin's branch, and the gate judges origin's tip alone, never the queued one (an ancestry rule ran landed work again
  for copies from before /finish's rewrite: bug-1701's fix round). The gate fails toward a run, so it asks an
  unanswered origin once more per pass; a lock held past its bound means a fresh scan, never an `unknown`.
  Read-only callers disable `SCAN_CACHE_WRITE` before judging, including checks made through peer adapters.
  prose: concurrent puts, lock holders and a caller's write permission are runtime state.
- A content memo's "no match" cannot be checked short of the scan, so a reader takes one only from its own file or,
  on a builder login, from the owner its `builder-source` names; a positive from any user is re-checked locally.
  landed.py's every read of another user's memo or runs.json catches any exception (deep JSON raises RecursionError,
  no ValueError); an `unknown` from an unread origin (`ORIGIN_UNANSWERED`) proves nothing, a gone branch least.
  prose: which Unix user wrote a share's file, and what it holds, is runtime state.
- Pathnames from git's NUL-delimited output are decoded from bytes: text mode translates CR and CRLF even with
  `surrogateescape`, so exact-path filters can drop real files. prose: the affected bytes depend on runtime names.
- A completed build may have no `autofinished` line at all: its own finish never started. The tick's
  completed-build scan is separate from its finish-stop scan. `--road done` judges the build loop's
  exact tip and a current queue absence, never treats a free-text hold mentioning a transient fault
  as permission, and grants no review coverage (lander-done-builds, 2026-11-25). It starts a first landing,
  so it needs the consent the build's own hand-over needs (`done_build_consent`: a `default` branch whose run
  record says `handed`, the landing switch still on or a fix round), never `armed` alone; and a PR's `hold` is the owner's only without a `HOLD_NOTES`
  note in its body, since build CI labels every PR it checks `hold` itself (the build review, 2026-11-28).
