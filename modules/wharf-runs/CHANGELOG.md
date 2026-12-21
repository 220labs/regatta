# Changelog — wharf-runs

## Unreleased

- agy-fix-round-harness (2026-12-20): `build-review park`'s fix round keeps an Antigravity build on agy. run-vendor exports
  `REGATTA_BUILD_AGENT=antigravity` (the cli name), park compared it with `agy`, so no `--harness` was passed and, with
  `DISPATCH_ARM=-`, the fix round ran on Claude (bl-bug-3026, bl-bug-3122, bl-bug-2986 and gates-read-not-names all
  ended at a vendor cap this way). `antigravity` (and `agy`) now map to `--harness agy`, `codex` to `--harness codex`,
  tier conditions as before. `test_build_review.sh`'s antigravity case expects the harness, its principal-architect row
  meets the principal gate with `antigravity`, and `test_vendor.py`'s Antigravity round-cap case expects `--harness agy`.
- evolve-attended-ci-checks (2026-12-19): attended checks with declared CI refuse untargeted `--local`, `--full`
  and `--fresh` runs unless `--local-why TEXT` explains the local run. The flag selects local execution and logs a
  nonblank, single-line reason to stdout and the summary; such a run keeps its CI coverage metadata, and
  `--main-red` reads the logged reason as metadata, not a verdict. `--local --only`, unattended checks and clones
  without a CI declaration keep their existing roads; local CI-green reuse remains available unattended.
  The vendor launcher's merge check gives its no-suite fallback a reason (`--local-why`), as an attended
  dispatch reaches it with no unattended marker. `tests/test_check_ci.sh`, `tests/test_check.sh`, `tests/test_after.sh`
  and `tests/test_vendor.py` have the cases.
- park-land-on-green (2026-12-19, the owner's yes): `build-review park` gains a third road. A Claude build's loop that
  reached its cap (as many rounds as `loop_cap` allows, `end`'s own at-cap test: an `end --outcome cap` below it takes
  park's fix round, as the rounds it still had would have read its fixes) with its last round's real findings all fixed
  (`left` an int 0 and `fixed` at least its found and at_bar, so never a narrow round that confirmed one, and a recorded
  fix shows in the code since the commit its review read, `fix_slice`, narrow's own test) and its check green on the
  code still at HEAD (only prose after that round's tip), no UNVERIFIABLE S1 left by any round and no armed hit on the
  round ref, lands instead of dispatching a fix round or asking a Cap park D-item: a `land … by=park` trailer on the
  round ref (restarting the park budget and ending the step's count, pushed only once the record saved, best effort as a
  Redesign? answer's is; carrying a build clean's `steps=` and `doc=`, which `standing_split` reads as it reads a build
  clean, so a split this step's fix round lands under keeps standing), `landed` on the record (gate's cap hold lifted),
  and the run marks the brief's steps done, then, as after a clean end, writes the next step's brief and runs
  `dispatch --next` where there is a next step, else ends on the hand-over line. It comes ahead of the ceiling and the
  progress test, never on a park this session counted unrecorded. The last round's fixes are unreviewed: /finish's
  review reads them, as covers vouches only for a clean loop, with the narrow round on or off (a narrow round the run
  did not take cannot run once the loop ended cap: `narrow` and `round` refuse an ended loop). PR 1196 sat parked with 0
  left and a green check because its park count failed to push. `--dry` says `would land: …`; dispatch's build prompt
  names the road and exempts it from "a stopped loop schedules no next step". helm's run-end digest reads a loop whose
  `landed` equals its end as `landed`, never a stop owed the owner. A vendor's cap is unchanged (run-vendor has no
  hand-over after park). `test_build_review.sh`, `test_dispatch.sh` and helm's `test_digest.sh` cases.
- evolve-pr-rerun-owner (2026-12-20): `autofinish-run`'s `FINISH_TOOLS` now explicitly includes `wharf/libexec/pr
  rerun-red` and `regatta/bin/regatta pr rerun-red`, so unattended landings pre-approve `/finish`'s one automatic CI
  rerun under both `libexec/pr` and C1's `regatta pr` spellings without widening merge, close or stuck permissions.
  `tests/test_autofinish_run.sh` has the case.
- arm-no-row (2026-12-18): dispatch drops fresh and carried vendor arms when no builder row of that vendor
  carries the repo under the queue's berth rule (`dispatch-queue fresh --carry-only`). The sweep returns stranded
  legacy, resumed and owed vendor entries to Claude once, recording the reason in the queue's moves history and
  clearing old stall marks. Temporary builder unavailability keeps its wait; placement constraints and retry budgets
  stay intact. A local feature file can prove a carrier but never fleet-wide absence: absence needs a bound, explicit
  repo hosts or scope berths (custom hosts of that policy included) or, for a repo whose fleet is inherited, berth's
  own rule keeping the vendor's builder rows off it (berth's `builder_takes_read`, which tells a rule that failed
  closed on an unread tenancy or accounts file from one that read: the first proves nothing, and so does an
  Antigravity bar a parked login or a confinement label that does not read makes, a vault key that is a dangling
  link, or a registry file that is not there), plus a cached fleet
  inventory with readable features for every known host (a plain host declaring the need that berth's candidates
  leave out, its row past the freshness bound, reads unknown); else carry reads unknown and the arm stands, with no
  inventory read paid. An admitted builder row of the vendor whose feature is off for now (builder-host takes it off
  on a failed check) reads unknown too, never absence. Only the dispatch host's sweep turns an entry (never a builder row, whose registry is a copy, and nowhere
  while the `wharf-runs/dispatch-host` key does not read),
  a coin that will not load turns nothing and stops no sweep, a typed vendor run's Opus pin names the turn as its
  reason, and a dispatch hard-pinned to a builder row is refused for good rather than put as a Claude entry there
  (a fired one-shot removing its own job first; a `--harness` run keeps main's road), while a queued entry pinned to one
  (typed, by login, or held by its worktree's work) keeps its wait and is never turned.
  Malformed `arm_need` and arm values are skipped, so the sweep still reaches valid queued work.

- landing-workflow-scope (2026-12-19): a host whose GitHub token lacks the `workflow` scope no longer claims a build
  or landing whose branch changes `.github/workflows` (a node's landing ran whole and stopped at G11 on GitHub's
  "refusing to allow an OAuth App to create or update workflow … without `workflow` scope", then parked). A new code
  need, `workflow-scope` (CODE_NEEDS, never a features line): eligibility reads the branch on this host (a finish at
  its tip, fetched once when missing and only by a host lacking the scope; a build at its branch as the clone last
  fetched it) against main, three dots, and only then asks `gh auth status --json hosts` once per process, for a
  repo git pushes with gh's token alone; only a listed scope set without `workflow` holds work. The cheap read stays
  off the network (`GIT_NO_LAZY_FETCH`, a partial clone unread); a host lacking the scope re-judges against
  origin's main now, once per tip. `--needs workflow-scope` types it. A landing GitHub still refuses says
  `finished --fault workflow-scope` (autofinish-run's `host_fault`, from the stop's lines or a push's answer in
  git's shape, where the tree changes a workflow file), and `finish_result` records the host (`wf_refused`) and
  queues it again, that host skipped, instead of parking it; a pinned one parks. `test_queue_ledger.py` and
  `test_autofinish_run.sh` cases.
- evolve-clock-launcher (2026-12-19): `clock schedule` and `clock check` now ask `rc-hosts --launcher <argv0>` for
  every CLAIMERS script (`dispatch`, `dispatch-rc`, `weekly-run`, `autofinish`, `usage-report`) on this Mac once
  claude-host is granted, refusing (schedule) or failing (check) when the script path is outside claude-host's
  allowlist and naming the allowed shim path; `clock schedule --launchd` enforces the same rule. `rc-hosts --agents
  --fix` (and `--grant`'s closing pass) now rewrites an enabled OUTSIDE Orca automation's launcher line (and matching
  seam-P precheck) to the allowed shim (`clock.rewrite_automation`: one `automations edit` in place, so the id, the run
  history and every other field stay and a rerun after a cut-short run is safe, then a re-read confirms it; refuses if
  the shim is missing or not executable, leaves disabled automations untouched, and leaves every automation OUTSIDE
  for an unattended caller), while `rc-hosts --agents` stays read-only. Where the allowed path holds no shim, `clock
  check` says so instead of naming a file that is not there. Cases in `test_clock.sh` and `test_rc_hosts.sh`.
- work-sizing S1 review fix: pinned blueprint sizing uses the loader's effective repository key,
  so a yard does not resolve the sender's inaccessible path. The real loader's legacy case with
  no estimates or configured dial is covered by a regression test. The landing's review: an unset
  `bundle-units` serves its declared `shadow` (it read `unknown`, so no counterfactual was ever
  logged), pair fields are read before `· status:` alone and a legacy step's warning is main's, and
  a Course doc in any worktree reads its primary checkout's project.

- work-sizing S1: Course steps and blueprint work steps accept strict `test_lines` and `doc_lines`
  beside unchanged `lines`. `wharf check --json` exposes the shared pair and shadow counterfactuals;
  `bundle-units` supplies a project limit's trial read, bounded to `shadow|1|2|3`, with no live write.
  Missing/malformed limits preserve legacy behavior. Planning cases cover both formats, unknowns,
  invalid pairs, exact boundaries, project/live precedence and the architects' shared instructions.

- token-login-first-row (2026-12-19): `yard-node up --node <node> --label <dir>=<label>` takes an existing login dir
  that holds no credential (the default login dir included, and the settings files an earlier `up` wrote) when
  account-tokens' `--vault-check` says the vault holds a token it can deliver to that node; it writes the walk row
  `owed-token` and prints `owed login … — account-tokens deliver --label <label> --host <node>`. Once deliver writes
  the token, the next `up` reads the dir signed in by the walk row's label and clears the mark.
- hosts-row-contended (2026-12-19): a live host's `Hosts.put` pushes `refs/regatta/hosts` under that ref's own lease
  instead of coupling every sample to an atomic push of `refs/regatta/queue`, and retries hosts-ref bursts up to
  `HOSTS_PUT_TRIES` (8) within `HOSTS_PUT_BUDGET` (75 s; `Hosts.put_rotation` takes the same bounded loop). Every
  row sample raced every queue write fleet-wide and gave up after `TRIES` (3), so busy builders read `silent` past
  30 min while claiming and running builds. The retirement guard moves to the hosts ref: `Fleet.do` leases it at the
  very tip `retirement_sample` judged, and `Hosts.put` refuses a host `retired.json` there names (exit 2 in `hosts
  put`) only where the queue's register, which claims and `unretire` read, names it too; where the copy is absent,
  does not parse or contradicts the queue's (a queue ref deleted and made again), it writes the copy from the queue's
  register in that commit, failing closed when neither reads. A quiet host's put (its row absent or `RETIRE_GUARD_S`,
  30 min, old: half the lowest retire floor, whose bound rises from 600 s to 3600 s for it) still moves the queue ref
  too, so a retirer on older code, fenced by the queue lease alone, judges again while the fleet fast-forwards main
  host by host (older code still takes a 600 s floor: the fence holds while no host configures one under 1 h, and
  none does). Each try reads the register afresh. `hosts get --cached` reads the hosts ref's copy where
  no queue ref is cached. `test_sweep_starved.py` (`HostsPutContendedTests`) and lighthouse's `hosts.sh` cases.
- ag-verdict-budget (2026-12-19, issue [ag-verdict-budget]): when the owner's Antigravity refresh spends
  `AG_PROBE_BUDGET`, a skipped repo keeps its last fresh routing verdict (with per-repo/per-login `at` bounded by
  `PEER_FRESH` and `SLOT_FRESH`, refreshing `bars`/`room` and login identity from `_probe_labels`) instead of
  `owner routing verdict unavailable`; missing, stale or real check failures still fail closed. `_order_ag_repos`
  probes repos with running, then queued, Antigravity work first across all labels. Carried logins are published under
  `carried`, each with its `at`, apart from the fresh `logins` an older builder reads alone. A label whose own probe carries a
  refusal account's `routing_fence` applies to every repo (a missing or shared home, a parked row) carries nothing and
  reads refused, and a carried refusal of that kind the probe no longer shows reads unknown; with no probe row, a login
  is carried only when its registry row names it. On a builder, a running build's or a home's login whose carried
  verdict is still published but aged out is the owner unable to say (`OwnerUnsure`, a requeue), not "no longer
  authorized" or "not an authorized login". `test_vendor.py` cases.
- merge-judge-hunks (2026-12-20, issue [merge-judge-hunks]): when a merge's path-scoped diffs still exceed the judge's
  cap (plain and compacted), `remedy.py`'s `diffs()` and `too_large()` now take a third rung (`hunk_scoped()`,
  `HUNK_PROMPT`, `scoped: "hunks"`): the three diffs scoped to the conflicted hunks and every hunk the merge decided
  (not one side's change carried verbatim, mode losses and stray edits included) with bounded 3-line context, plain then
  compacted with every changed character kept. A conflict in a few hunks of a 20,000-line file now reaches its judge
  instead of holding with `no judge`, while a merge whose decided hunks still pass the cap holds as before. Unchanged:
  judge models, caps, limits, logins and host claiming. `test_remedy.py` and `test_vendor.py` cases.
- review-reach (2026-12-19): the native review rubric owes reads in the build's own repository alone. A file outside
  it that the reviewer's sandbox refuses (another checkout the repo's code loads at run time) and a commit, branch or
  link the build intent cites that the clone does not hold (one a force push orphaned) are no missing read: the
  reviewer judges the repository's side of that boundary and the intent's words, and the reviewer role names what it
  could not read on a `Not read: …` line after its report. Two correct vendor builds had parked for the owner on such
  an INCOMPLETE. The reviewer's fence is unchanged, a refused read inside the repository still holds the round, and
  a declaration a reviewer still makes holds as before.
- redesign-vendor-loop (2026-12-19): a claimed vendor entry whose pre-flight falls back on a positively confirmed
  unanswered Redesign? question or Cap park item (`open for the owner: <doc> <D>`) now parks on the owner's ask
  (`dispatch-queue vendor-fallback --park-ask`: park code `ask`, wake `answer`, cls `person`, attempt code
  `vendor-preflight` so resumed coin draws keep redraw eligibility, carded and turned to Claude, spending no attempt
  budget or breaker strike), whether its vendor was drawn (`arm_apply` leaves fire-time questions on claimed vendor
  entries to `run_vendor`'s pre-flight) or typed (`--harness`, `--model`), so no builder row claims it again until the
  ask is answered; a builder-row hard pin (`typed`/`login`) is refused for good rather than stranded unclaimable after
  resume. `build-review hit --item` (skipping `split_armed_round` hits) and `parked --read --vendor` surface
  `open for the owner: <doc> <D>` when open and `answered by the owner: <doc> <D>` when already answered, so answered
  Redesign?/Cap park B/C items and non-ask standing hits (split road, unwritten item, non-default `--doc`, unreadable
  brief) hand back to Claude via regular `vendor-fallback` instead of parking on `ask`. A dirty brief or doc, an
  answer that does not read, or a Redesign? or Cap park answer whose writer cannot be told or whose owner's relay
  line origin's record did not read names no item (an ask park written after a committed answer would never wake); a
  non-ledger entry, which holds no park keel's answer wake reads, takes the plain Claude fallback; run-vendor reads branch state before the host's own pre-flight, so a
  spent login or limit never hides the question; a typed one-shot, with no entry to park, waits on a Cap park item an
  A answer may let its vendor take (open, or a state a commit fixes), is refused for good on a Redesign? question or a
  B/C answer, and under draw-override `claude` keeps main's local Opus fallback whatever the item says
  (`test_vendor.py`, `test_queue_ledger.py`).
- force-carry (2026-12-19, the owner: "force priority should transfer, looks like the designer failed me"): priority-carry
  now carries force as force. The step-down to high is gone from a built job's landing (`ledger_to_finish`,
  `carried_rank` loses its `step`), a put over a started run (`inherit_rank`), a sweep's tip-word requeue (the
  requeue op's old "force spent its slot" branch), a `--resume-entry` (the op's rank cap, and the absent case's
  fallback and `resume-record`, which made force high) and helm's stall retry (`prio_of`, outside an unattended or
  in-session caller, which carry none and leave the rank to the queue's inherit). A force run's own record passes
  `--priority force` for its own branch alone (`dispatch-queue own-force`, read by `raise_refusal`, dispatch's checks
  and autofinish-run's `prio_refusal`); another branch, a later ship step included, is refused as before, and a
  `--next` of a force run still goes at high (`caller-prio`): the queue cannot verify from the record and a put that
  the put is a step of the caller's ship. Unchanged: a typed `--priority`, force's slot over the cap, the claim rules
  and `lift_ranks`' lend of at most high. `test_priority_carry.py`, `test_queue_keeps.py`,
  `test_vendor.py`, `test_priority.sh`, `test_resume_queue.sh` and helm's `test_helm.sh` cases.
- reviewer-host-fault (2026-12-19): a declared reviewer that is not ready on this host (a missing CLI, a signed-out
  login, "no agy feature declared on this builder host") is the host's fault, so the finished build now ends `limit`
  (vendorlib.HostNotReady, a LimitStop) and the queue puts it back with its work kept, this host skipping it the hour
  and another taking it at once, as for a spent limit, instead of a hold that parks the entry for the owner
  (queue-root-cause-s3, 2026-12-19: an agy build on a builder row that built all day ended "held: declared antigravity
  reviewer not ready"). A fence's `held`, the owner's refusals, the builder's own unknown limits and a refused
  same-login pick still hold; the owner's could-not-tell stays owner-verdict-wait's `OwnerUnsure`, judged first. The
  end says `host not ready: `, failure code `vendor-host-not-ready`, settled `wait` as `vendor host not ready`. A
  reviewer on the builder's own CLI no longer reads the feature line a second time (vendorreview.ready: the build's
  pre-flight proved it), so a line the host lost mid-run cannot strand the review of a build it carried; a resume
  after a limit asks the cross-vendor reviewer's readiness the same way. `test_vendor.py` cases.
- owner-verdict-wait (2026-12-19): an Antigravity build met the owner's fence unable to say after its pre-flight passed
  (`owner's fence: owner routing verdict unavailable`, a bare LimitsHeld from the limits gate, a turn or the vendor home)
  and ended `held`, hold code `other`, parked for the owner, though dispatch had classed the same answer at the
  pre-flight as `wait:vendor-owner-unsure`. vendorlib's `OwnerUnsure` (a LimitStop) now stands for the owner's could-not-tell
  words (`owner's fence: … limits unknown …`, `owner routing verdict unavailable`, also a reviewer's pre-flight form) at
  every stage: run-vendor ends it `limit` (failure class `wait`, code `vendor-owner-unsure`), and the queue puts the build
  back with its snapshot published, this host skipping it the hour, settled `wait` with its own code `vendor owner
  unsure`. The builder's own `own login: limits unknown` and the owner's refusals stay plain holds. `test_vendor.py` cases.
- raise-running (2026-12-18, the owner: "raising priority should be allowed for running tasks"): `dispatch BRANCH --priority high|force`
  given alone now raises a claimed, waiting or running entry in place, a build (`dispatch-queue raise --builds`) or a
  finish, instead of `kept … (it is running …)` and the put road's "one branch, one host" refusal. The run goes on
  untouched (no claim, no re-put, no brief lack judged); its requeue, retry, unpark or landing inherits the rank
  (inherit_rank). Never lowered; force still needs the owner's word and spends the mark. `test_priority.sh` cases.
- topic-re-mirrors-backup (2026-12-18): pickup's seed-topic pattern lives in one file, `lib/topicname.py`
  (BACKUP_SUFFIX, BACKUP_NAME, TOPIC_RE, and SHAPE_RE, the shape alone), which pickup, `bin/blueprintlib.py`
  (SEED_TOPIC_RE) and `libexec/tidy` (FIX_TOPIC_RE) import. Their copies had kept refusing only `-raw` after pickup's
  grew the backup suffixes (-prerebase, -pre-reset, -local-pre-reset, -stale-<sha>), so a blueprint's claude-code
  step could carry a topic that `pickup seeds` then skips by name. `bin/door.py` reads SHAPE_RE, as wide as the fence
  guard's door shape: a backup-named seed the guard passes as the door goes through it, and pickup refuses it inside
  the node, the caller seeing the door's phrase (refused on pickup's open road instead, it fetched in the scope's repo
  and its words reached the outside caller). tests/test_door.sh has both, and no reader keeps a copy.
- `test_dispatch.sh` prints the captured command output when the `--next` login-inheritance assertion
  fails, preserving its exit code so an intermittent CI refusal includes its reason in the job log.

- builder-key-hint (2026-12-18): Mac builder-host's missing sink-key hints resolve the owner's shared `.env`
  links and name the per-host sibling when present, falling back to the original shared path. Both make and
  check use the same hint; file contents and stdin key ingestion are unchanged.

- merge-judge-small (2026-12-18): the merge judge abbreviates only unchanged characters in scoped hunks, so small
  edits on long lines fit its existing cap while additions, deletions and newline edits remain visible. Preflight
  resolves source refs before its bare view reads them, giving a named tip the same size verdict as its SHA.
  Oversize holds lead with the judge, measured input, cap and running core commit before the conflicted paths.
  Merge failure cases assert the cause-first held line for failed resolution, refused commits and linked verdicts.
  Repetitive long lines use bounded character matching, so tiny edits at both ends and three long-line hunks fit too.
- backlog-flow S2 (2026-12-18): dispatch's filing line in the build loop's prompt says a small defect in a file the
  branch changed is fixed in the round's own fix commit, never filed, and names each filed issue as
  `next: desk — issue [<key>] checked: todo-md file → filed`, never an `ask?`. The fix-here clause holds only while a
  round can still take the fix, else the defect is filed; where filing is off, unfixed findings go under their own
  `Not filed (filing off here):` list, never a carried heading.
- rubric-holds (2026-12-18): the native review rubric no longer makes an ordinary review declare INCOMPLETE. A trap
  file the repo does not have, a build intent nobody supplied, and a file over 2,000 lines read by its changed hunks
  with their enclosing functions are no missing read; a verifier marks a candidate whose cited file is gone or
  unreadable UNVERIFIABLE for that item instead of holding the round. A declaration's hold reason has its control
  characters replaced, since it rides on run-vendor's `end --why` command line, where a NUL raised ValueError and
  skipped the end handling (the finish review of review-vendors S1).
- reviewer-limit-parks (2026-12-18): an Antigravity reviewer's pre-flight usage limit requeues the committed build
  through the existing limit wait, keeping its work and resume flag without parking for a person; the resume asks a
  cross-vendor reviewer first and stops before any turn while it is still spent. Other reviewer refusals, a Codex
  reviewer's refused login pick among them, still hold.

- force-standing (2026-12-18): two wider force grants beside the one-run mark, which works as before. A message
  whose every asking force mention takes several items next ("force them all", "force both", "use the force on all
  of them", "force the fixes") writes the mark with a `multi` line: it passes as a one-run mark does and stays
  unspent until its turn ends or a revoke is typed (read from the transcript; MARK_AGE
  bounds it only where none reads), so the turn may force each item; a many word typed mid-turn is heard from the transcript alike. A message sent between turns that is exactly
  "use the force" (only VS Code's open-file block and the browser client's block cut; a selection beside it is one
  run) writes `force/<session>.standing` and no one-run mark; `force_refusal` honours it with no age and nothing
  spends it, until the owner revokes it, erring to revoke ("stop the force", quoted too, or any force mention
  with a refusing or ending word within three words), by the hook or, typed mid-turn, from the transcript. The hook
  tells the session which grant it wrote; force's refusal names both; `dispatch`'s spend goes through
  `dispatch-queue force-spend`; "quit" joins the refusing words. Cases in `test_priority.sh` and `test_dispatch.sh`.

- rc-refresh-log (2026-12-18): the detached Antigravity refresh (`dispatch-rc refresh`, started by `refresh_soon`)
  no longer runs on DEVNULL: its stdout and stderr append to `~/.local/state/wharf-runs/ag-refresh.log` (0600,
  `DISPATCH_AG_LOG`; moved to `.1` past 256 KiB), with a line as each starts and, from the verb, a line per probe
  (verdict, seconds, load, whether claude-host is its responsible process) plus each failed label probe and the
  failed per-repo reads by cause, with the first line the call wrote on stderr. An `account limits` call that left
  no reading now publishes how in fixed words instead of a bare "limits unknown": `limits unknown (owner account
  check exited N | timed out after N s | not started: the refresh's budget was spent | would not start: ERRNO |
  printed nothing | printed unreadable output | listed no row)`, and a fence "owner routing verdict unavailable
  (owner account check …)"; the sanitizer keeps those words (and a joined list of them), never stderr.
- Code-vs-test line sizing (via `regatta`'s `hooks/size_split.py`, `1.5x` code and `4x` tests):
  - `bin/autofinish` (`FIX_MAX_INSERTED = 100`, `SMALL_LINES = 100`): bug-fix size cap now allows `150` inserted code
    lines and `400` inserted test lines (reading `fix_riders` only when either is passed, and growing both caps per
    fixed rider); Rule B takes branches under `150` code and `400` test inserted lines; hold and skip lines name which
    count was exceeded.
  - `bin/build-review` (`YARD_VENDOR_LINES = 100`): yard vendor credit now allows under `150` code and `400` test
    changed lines (inserted + deleted, still failing closed on binary), naming which count was reached.
  - Updated `dispatch` prompt cap text, `limits`, `README.md`, `tests/test_autofinish.sh`, `tests/test_issue_fix.py`,
    and `tests/test_build_review.sh`.
- builder-room (2026-12-18): a builder user's row bounds its own runs and reservations, and its Mac's total (its
  owner's published cap) bounds every user's runs together, so a builder claims while its own count is under its row
  and the Mac's under the total. Until now it counted its whole Mac against its row: on a laptop at 5 of 7 owner runs a
  builder whose row is 2 logged `no-room` (`busy 5, cap 2`) nine times in four hours with 37 agy steps waiting, and
  `wharf-runs/own-cap` reserved builder room no builder could take. dispatch-rc's `peer_slots` counts the other users'
  runs on a builder only past the room its cap leaves (`peer_slack`), so busy(), `dispatch-rc live`, `dispatch --slots`
  and harness's room judge both bounds with no cap value changed, the slack taken from the cap each count is judged
  against; force keeps one run over its row, the Mac's total, or both at once, never a second. A builder's
  run-cap refusal (the claim's `no-room`, with `bound: own|machine`, and dispatch's start, through `dispatch-rc
  cap-bound`) and the queue's `takers:` line name the bound that held. The owner keeps a slot for a live peer under its
  own published cap whatever the Mac holds, its own count stopping at its cap less the slots kept (agy-claim-stall's
  keep had stopped at the peer's whole-Mac cap). tests/test_builder_room.py, run by test_builder_host.sh.

- seeds-skip-backups (2026-12-18, logbook #3014): `pickup seeds` no longer lists a backup branch as a seed
  (names ending `-raw`, `-prerebase`, `-pre-reset`, `-local-pre-reset` or `-stale-<sha>`, each with an optional
  `-N`), by its name alone: a copy of a seed's tip passes the seed test, so `seeds --open` tried a tab on each, and a
  copy whose base GitHub deleted and sync pruned would start a second build. `pickup seed` refuses a topic ending so
  (one pattern for both, as `-raw` was refused before), so no seed made from now on is skipped. Within one run a
  `code -n` that showed no window is not tried again for the same folder, so later rows no longer wait
  `PICKUP_VSCODE_WAIT` (20 s) each. Case in `test_pickup.sh`.
- covers-lines-dropped (2026-12-18): run-vendor's prepare keeps a build's `Covers:`, `Duplicate:` and `Left:` lines
  in its curated message, in the key form `Covers: issue [<key>]` the publish gate's message scan passes
  (`vendor_claims`, a ref's key read from the brief), and the lander's size cap (`fix_riders`) counts a key-form
  `Covers:` line through the seed brief's `Rider:` line of that key, reading the seed's own brief (the first add by a
  `Seed:` commit, from `<branch>-raw` first; a restored brief is no seed). dispatch's prepare prompt asks a Claude build for the key form.
- landing-conflicts S1 (2026-12-16): `check --ci --ci-no-merge` now starts on a head behind `origin/main` unless
  GitHub reads the PR `DIRTY`, instead of refusing every moved main at the start. When the open PR already holds the
  local head, `check_ci.py` reads `mergeable_state` (retrying `UNKNOWN` twice as the ready road does) and fails with
  `FAILED main moved;` only on `DIRTY`; otherwise (including no PR or another head on it) `needs_merge` is cleared so
  the local tip is pushed as it stands with no merge of main and no `rehead()`, and a conflict found during the wait
  still answers `FAILED main moved;` through `retake()`. Updated `check`'s usage header, `check_ci.py`'s header,
  `README.md`, and `test_check_ci.sh`.
- noop-build-split S1 (2026-12-18): a fresh vendor turn that returns without moving HEAD holds once as `no-commit`,
  with no automatic retry or wake. Its bounded answer excerpt is fenced before clipping and kept out of hold
  classification. Supervisor and sweep settlement preserve the hold for ledger and legacy jobs. A continuation
  the limits stopped takes the limit road (main failed and retried it); any other refused continuation and an
  unreadable resume keep main's retry road.

- vendor-for-now-blind (2026-12-18): dispatch carries run-vendor's printed pre-flight refusal or recorded start
  refusal into the queue's reason. A third identical for-now refusal on the same builder row in the current
  step settles as a host failure with an hour skip, including pinned entries, so peers can take the work and
  repeated faults spend the step's host budget. Another cause or step resets the streak; other rows do not.
  Reasons normalize before shortening, and attempts keep a digest of the full cause so scrubbed reasons
  still escalate without conflating different causes that share a displayed prefix.

- `autofinish-run` carries its caller's session through `dispatch --start --why-session` into the run's
  `why.session`, separately from the new finish session. Local starts and local or peer queue claims keep this
  reporting provenance, which grants no permission; old callers keep their existing record shape.
- builder-short-names (2026-12-18, fix round review): dispatch refuses a queued hard pin to a builder row by the
  core's suffix table, so a `-gpt` or `-agy` row is refused for good as a legacy row is, never queued where no host
  claims it. `dispatch-rc`'s `peer_row` keeps a custom fleet-ssh binding first but ranks a binding to a table row
  behind the row the features (then the run-cap) name, so a binding left on the other generation mid-move no longer
  keys a shared slot under a row with no feature line.

- builder-short-names (2026-12-18, fix round): a node builder kept under a row the node user's fleet-ssh binds to
  `<vendor>@localhost` is served as a table row is: the node's kick sends that row to the builder's receiver, so the
  kick no longer exits 2 there, and node-up's `own_rows` lists it, so a timer pass's `--config` puts its features
  line back. Cases for Codex and Antigravity in each binding form.

- builder-short-names (2026-12-18, landing review): builder-host keeps a builder's own host key only when it is this
  host's table row for that vendor (either generation) or one the owner's fleet-ssh binds to it; any other row reads
  as unread, so a plain make refuses it and check shows the drift. Unread, check, repos and a dry run show the row the
  owner's config gives (a fleet-ssh binding, then a table row its run-cap or features name) before the new default,
  and say so in an `owed` line.

- builder-short-names (2026-12-18): node builder cleanup drops fleet-SSH comments and compares complete alias values
  before treating a row as locally owned. Commented bindings and aliases with extra words leave unrelated rows'
  vendor features intact; regressions cover Codex and Antigravity against the core's binding parser.

- vendor-merge-judge (2026-12-17): a one-vendor builder row judges merges on its own CLI with another model.
  Cross-vendor judges remain first where declared; the resolver's model (including Gemini effort variants) and
  Claude on builder rows remain excluded. Both vendor launchers cover successful same-CLI judged merges.

- raise-skips-spawn-gate (2026-12-13): `dispatch BRANCH --priority high|force` given alone raises a queued build in
  place (`dispatch-queue raise --builds`: its priority, the --priority its args carry and the carried mark, nothing
  else), so the confidential spawn gate, which judges what a run is handed, no longer refuses a raise that hands it
  nothing (the gate now runs after the raise, on the put road only when nothing waits). With no `--repo`, the raise
  takes the repo the queue's entry names (`--repo-default`, as cancel reads it back: a confidential scope's own
  entry alone, several repos refused naming them all, a sibling's fleet entry named and left to the put road), never
  the default repo, and only where the default repo holds no ref of the branch (one it holds is its own step, put as
  ever). A queued build whose brief names a predecessor or a need its entry lacks (an `After:` or `needs:` line edited
  since the put) is no plain raise: the put road re-puts it with them. The force mark is also heard from the session's transcript (`force_said_this_turn`): the owner's newest
  message, typed mid-turn included, asking for force while its turn goes on (a Stop its hooks let end, an API error, an interrupt or a turn no owner typed ends it), not
  older than 6 h and not spent (`force/<session>.spent`, written beside the mark's removal), so a long turn no longer
  loses the word at the mark's 30 minutes. test_dispatch.sh's last section holds the cases.

- builder-short-names (2026-12-17): shared-slot regressions cover run-cap and features naming opposite
  generations of a builder row, for both vendors in both directions, through discovery and claim reservations.
  Successful starts under custom local peer rows reset reservation grace. A node whose builder account is absent
  withdraws the vendor feature from short, legacy and locally bound rows. Rename guidance reads spaced run-cap
  colons and every fleet-SSH binding using those keys' actual tokenizers, while features retain line-based parsing.

- answered-park-vendor (2026-12-16): a validated Cap park answer A allows a vendor build, whose task is the brief's
  Build fix round section and whose session records the answer as taken. B, C, unanswered and unread answers
  retain the Claude road; preflight records no take. Park helpers keep the launcher and answer reader within
  the quality gate's file and function limits; the receipt regression leaves the initial A read untaken.

- fence-unsure-is-wait (2026-12-16): dispatch classes an Antigravity pre-flight refused because the owner's fence could
  not say (its routing verdict unavailable, its `limits unknown` forms) as `wait:vendor-owner-unsure`, drawn or typed,
  with this host's hour skip. These pre-start waits never strike builder breakers or mark the step's arm as run; the
  owner's draw-override `claude` keeps its Opus fallback; definite fence refusals, usage limits and the builder's own
  faults (`own login: limits unknown (…)`, and on a builder row its account pick failing) keep their classes.
- agy-why-drain-lift (2026-12-16): slot-share publication preserves the judge's numeric drain-line reason for an
  eligible Antigravity row. The sanitizer still refuses free text in that phrase; real-judge cases cover `on` and
  `advise`, build and landing lifts, and local and fleet run counts.

- agy-rows-preflight (2026-12-16): queue history keeps each attempt's refusal reason, bounded and filtered by the
  existing credential and confidential-scope scan, so another claim no longer loses the cause left in the run log.
  `builder-host probe antigravity` runs the full vendor pre-flight as the builder on Mac and Linux, even without
  `--with-model` or a declared feature: login, guards and catalog failures are named before a model turn, with
  sandbox startup checked on Linux. macOS sandbox acceptance requires `probe --with-model` or a probe build.
  The agy pre-flight allows 300 s for its sequential stages; both root roads allow 600 s, or 1200 s with model probes.
  Disabled arms retain the existing strike-free re-draw road.

- review-vendors checks (2026-12-16): the Antigravity stand-in returns the JSON findings list for
  both native role prompts and legacy code-reviewer probes, keeping adapter regressions intact.

- review-vendors S1 (2026-12-15): vendor discovery and verification use self-contained native rubrics,
  replacing the Claude Skill wrapper in the second discovery slot. Existing planned slots, effort,
  block/JSON reports, deterministic merge and read-only adapters stay in use. A declared `INCOMPLETE`
  coverage line holds every discovery, reformat, code-review and verifier turn as `hold_code=other`
  with a bounded single-line summary, before repair or counting, and the whole answer is kept beside
  the round's reports (`reviewer.incomplete.md`, with the reviewer's own report ahead of a reformat
  turn's, `code_review.incomplete.md`, `verdicts.incomplete.md`). The line is judged per line rather
  than by a list of spellings: leading Markdown (list, quote, heading and table marks), any non-word or
  underscore prefix (`[\W_]*`: bullets, emoji, brackets, emphasis, code ticks) and an optional leading
  `<label>:` of one or two bounded words (other than `INCOMPLETE:` and a finding's own `evidence:`,
  `fix:`, `class:`, `summary:` and `failure_scenario:` fields) are dropped, and a line opening with
  `INCOMPLETE` (or, with no label dropped, mixed-case `Incomplete` before punctuation or end of line)
  holds, whatever follows it (an unspaced count and closing emphasis included), except a path's or
  identifier's start (`INCOMPLETE.md`, `INCOMPLETE_RE`, `INCOMPLETE-x`, where `_` before a letter or
  digit is exempt) and a finding head (`INCOMPLETE:12 — [S2] ...`, `:12, 14` and `:12:3` too). Closed fenced blocks are skipped as the core's fence reader reads them,
  unless a fence holds a `verdict:` line or wraps the whole answer; an unclosed block is judged as text.
  Both vendor stand-ins cover the flow.

- vcp-code-keys (2026-12-15): `vendorcheckpoint.code_trust` now hashes every row of the clone's, the worktree's and
  the per-worktree git config files (read through a link as git does, and any file an `include` or `includeIf` row
  names) except a branch's tracking lines in `push -u`'s shape (`branch.<name>.remote=origin`,
  `branch.<name>.merge=refs/heads/<name>`, and the `rebase=true` git's autoSetupRebase adds) and editor notes
  (`vscode-merge-base`, `github-pr-owner-number`, `github-pr-base-branch`, `gh-merge-base`), replacing the allow-by-default
  `CODE_KEY` regex (issue [vcp-code-keys]). Command-running keys the regex missed (`alias.*`, `pager.<cmd>`,
  `interactive.diffFilter`, `mergetool.<tool>.cmd`, `difftool.<tool>.cmd`, `trailer.<key>.cmd`, `submodule.<name>.update`,
  `gc.recentObjectsHook`), any key a newer git adds and any other upstream (`.`, another branch, another remote) now
  taint the turn. The digest carries a `v2:` prefix; a run recorded with the old bare digest is judged by the old
  reading, so its rescue or requeue is not refused for the format change alone.

- start-budget-one-ask (2026-12-16): start retries exclude measured ask time from the contention budget, keeping
  the six-ask cap so a slow fetch-and-push can lose twice and still win. Every unanswered start reports its ask
  count and total seconds. A flush replay's lost lease is cleared before the start's own read, so an unavailable
  home stays unconfirmed rather than being retried and reported as contention (start-flush-contended).
  Queued finishes budget `mine` for the six-lease-loss cap and one unanswered retry, including each view, all three
  fetch/push cycles for both permission and outbox flush, clone-lock waits and pauses. Slow grants past 15 minutes
  reach the launcher and exhausted contention keeps its attempt refund; other queue words retain their 120-second timeout.

- keel-letter-condition (2026-12-15): build-review's Redesign? answer (`pick_kind`) and the Cap park read take keel's
  judged grants, so the owner's `B - <words>` under intake's judged line reads its letter there as in keel; passed only when set, so an older keel still reads the rest.
- size-checks (2026-12-16): `blueprintlib.plan_steps` and `wharf check <doc>` now warn on unsized and under-300 code
  steps (`session` or `project`, not `human` and not `lines: 0`; a plan with one code step is exempt from the under-300
  warning) in addition to steps at or past 1,000 (the window is 300–999, so 1,000 itself now warns; a done or human step
  keeps the old past-1,000 bound). `dispatch --ship DOC` refuses when any open code step has no `lines:` or a
  size outside 300–999, listing each offending step; `--size-why TEXT` lets it through and carries the reason on each
  queued entry (`size_why`, `--size-why`, shown in `dispatch --queue`). The reason records the steps it let through
  (`<reason> [sized <the doc's tag>: S1=1250 …]`), and a plain re-ship of that doc reuses it from any proved branch of the plan (including pinned
  steps) for those very steps alone: a step held, resized or added since is refused until a `--size-why` of its own.
  The reason survives a branch-level re-dispatch, a `--person` unpark, a plain put over a relayed or ended build and a
  `--replace`, and is no step-changing word to a vendor build's retry and CI-backoff state.

- budgets-to-nodes (2026-12-16): `yard-node words` carries the vault's `regatta/budgets.json` to each named node's
  `lighthouse/budgets.json` on the hourly fleet pass (FLEET_ALSO), by a fleet value's rules: hash-compared, mode 600,
  the vault's mtime, never over a copy edited on the node later. The vault file is each such path's one source: a copy
  at the same path in `regatta/fleet/` is ignored and said so; a vault file that is a link is refused, never followed.
  A node copy edited after the vault's ("newer there") still converges only when the vault file is saved again.

- vendor-local-cap-ci-wake (2026-12-15): a build capped during a local check keeps its work pending with a person hold.
  The check's recorded road decides the hold code, including a fallback from CI; after its two timed waits the queue
  honors that code, cards a person and schedules no CI wake. A recorded CI road keeps its existing wake. The park
  marks itself pending, so the card's `dispatch <branch> --person` resumes the build that stands on the branch.
- Autofinish accepts additions of the two traps-folder `merge=traps` patterns in `.gitattributes`
  through the ordinary hand-over road. Other attributes, broader patterns and removed or reordered
  old lines retain their holds.

- berth-builder-self-vouch (2026-12-16): `berth.fleet_hosts` (and `candidates`' `-antigravity` confinement filter)
  keep a builder-suffixed row under `builders=False` (or `antigravity_takes=False`) only when `me == here()`, never
  when another host judges that row through `dispatch-queue`'s `eligibility(e, me)` (issue [berth-builder-self-vouch]).
  Before, any `wharf-runs/features`-listed builder row (`<host>-codex`, `<host>-antigravity`) vouched for itself on
  every host's put, so a vendor put for another tenant's repo or an `agy`-confined repo still passed enqueue and waited
  unclaimable in the queue instead of being refused at the put (`scope_hosts.py`; `test_fleet_switch.py` and
  `test_queue.sh`'s `agy-claim-stall` now give their builder-named scratch fixtures an open-scope `repos.json`).

- park-vendor-harness (2026-12-16): capped Codex and agy builds keep their vendor for fix rounds without drawing a builder coin; Claude builds and principal-tier briefs keep the Claude road.
  Launcher integration cases assert the explicit Codex harness in both ordinary and prepared builds.

- agy-trust-hooks (2026-12-15): an Antigravity turn's after-turn git trust accepts a mid-turn refresh of a fleet-managed
  hook in the clone's common `hooks/` folder (`pre-push` as a `0755` single-linked regular file matching wharf's
  `pre-push` template, or on a knowledge repo `pre-push-knowledge` and `pre-commit` as the exact symlink to wharf's
  `pre-commit-knowledge`), read from the regatta main checkout's working tree when no folder handed to the turn
  holds it (never a ref or blob in a git dir, which another agy turn building regatta may write), so a host sweep
  refreshing a stale hook mid-turn no longer holds agybuild's check (a launched build turn also passes
  vendorcheckpoint's, whose fix is its own). A planted, edited, deleted, re-moded, hard-linked or mis-kinded hook,
  template bytes under any other hook name or in the worktree's own git dir, template bytes written in the turn's
  working tree, and a template newer on `origin/main` than the checkout still hold it. An unchanged digest whose
  managed hook only lost a hard link no longer holds.

- Short-name review fixes: shared-slot reservations and the peer cap name a peer's row through one reader
  (`dispatch-rc`'s `peer_row`: fleet-SSH binding, then the table's row the run-cap or features name), and a start
  under either suffix generation settles the slot; a failed or foreign builder-row probe on a node withdraws the
  builder's own feature and its node grants; `yard-node up` on the shared guest sends the login road too. Rename
  guidance reads run-cap words as dispatch folds them and prints `dispatch-queue retire OLD --why …`; an unreadable
  row refuses only a real make without `--host`. Past the review's cap: the reservations take the row the features name
  first (the row their feature gate reads), the rename road compares rows as `host_name()` folds them, and node-up
  reads a fleet-ssh binding split one word per line and names a foreign builder row in its FAIL.

- Builder rows use the core suffix table (`-gpt`, `-agy`, reserved `-cc`), with legacy suffixes still accepted by placement, lane switches and kicks. A plain builder-host make and node-up keep an installed row; an explicit rename names the old/new rows and outstanding owner entries, including retirement.

- vendor-cap-next-check (2026-12-16): a vendor cap releases its recorded next only when the capped session put it
  between the loop's end and park's receipt, using the same judge as Claude. Vendor receipts now keep the loop end
  and session; older receipts and unrelated next puts leave the cap parked. A failed coin read while turning an
  answer park to Claude keeps that park on its vendor road, logs the failure and lets the write's other operations
  finish (cap-park-turn-guard). A put with different step arguments also leaves the pending and limit built flags,
  retry counts and pending retry times behind; a re-put changing only priority keeps them (vendor-pending-carry).
  That comparison reads the pairs in any order, includes a note the put inherits, and leaves out the queue's own
  words (`--resumed`, a vendor retry's model flags where the put names none); malformed saved or incoming arguments
  and object-shaped history remain replaceable and never interrupt the write's other operations.

- chrome-hang-budget (2026-12-15): test_vendor's `CHROME_HANG` stand-in stays alive until the relay kills it, its
  parent is gone, or 300 s pass. Its old 60 s sleep ended inside the 120 s render budget, so a relay that never
  recognized completed output could pass on the stand-in's normal exit. Completion cases now require the relay to end
  the render itself, and a test Python killed mid-render no longer leaves the stand-in running.

- vendor-last-round-moved (2026-12-15): a cap raised while the last round is recorded grants another review when the
  check repair moved code past the reviewed head. A docs-only repair still ends capped without a refused extra round.
- vendor-merge-trust (2026-12-15): a builder's merge turn now runs inside checkpoint trust checks, without the snapshot
  watcher on its unmerged index. A changed Git hook taints the run before the launcher stages or publishes the merge.

- relaunch-forced-pin, forced-landing-unclaimed (2026-12-15; D1-A of docs/queue-robust-2026-12-15.md, the owner: a
  force travels with the landing to every relaunch, and a forced landing no host can take on its login is refused at the
  put, never left queued). A landing that ran on its owner's force (`--account L --force` on its build, carried by
  built-park-landing) records it in its autofinish.json as `forced` (and its refused relaunch's `prev_stop`, the
  lander's kept stop, a peer run's record that tomb_state writes), and a chain relaunch (`autofinish-run --by
  chain`), a lander road and the drain's rebuilt finish (`drain_land`) read it there and run on L again, whoever
  calls: the force rides in the process (`FORCE_CARRIED`), never in an env a caller could set. Two roads still move off it,
  as off any login: the lander's limit road, and a chain relaunch whose pick skips L (a limit stop on L, until its
  reset). A queued relaunch carries it as `finish.login`; the queue vouches for it (`force_attended`) on an attended
  put, or on an unattended relaunch's put only where the branch's entry already holds that force from an attended
  word (`force_vouched`: its build's, or its landing's or tombstone's); an unattended put naming a login no attended
  force of its branch holds is queued unforced, the force dropped and said, never refused at every relaunch for a
  record that keeps naming it; a claim trusts a vouched force whoever put it. The waiter's own limit re-put carries
  no unattended marker, so the queue judges it as an attended put, its force from the landing's own record. A forced landing whose login is not
  set up on the putting host is now refused at the put on every road (exit 3, the road said: sign it in there, or
  `autofinish-run <worktree> --by typed --account L --force` where it is set up): an unpinned put, which the peers
  passed with their logins unread, and a build's settle into its landing (`ledger_to_finish`), which judged nothing
  and now parks built with the cause; a login that does not read (account slow) is a wait, queued as before. Missing
  for a judge of the peers: the hosts ref carries no host's login list (a row names a run's login only), so a put
  reads this host's logins alone.
  The landing's review: a run that moved off the force (the limit road, a chain's skip) records it as `forced_off`,
  carried as `finish.forced_off` on its put and vouched the same way (an unvouched one is dropped, never refused); a
  vouch is read from this branch's own entry only, never a same-topic sibling's that shares its key; a peer's tombstone
  names the forced login as its `account`, so helm's stalls skip it after a limit stop there; and the refusal puts its
  cause last, where autofinish-run's 300-character tail keeps it. A relaunch on the force runs in paid overage too, as
  its first landing did. Not carried yet: the sweep's retry, and the drain's rebuilt finish of a run off the force.
  Its fix round (D1-A, D2-A): the suspension records when it lapses, `forced_off_until` (the limit road's reset as
  `reput_skip` reads it, a chain skip's `skip_until`), carried through the put (`finish.forced_off_until`), the claim
  and the tombstone, and no relaunch goes back to L before it (L's recorded reset as reput_skip reads it, else 5
  hours from the stop; a chain skip with no deadline records none). Once it has passed, the relaunch asks the put
  (`finish.forced_resume`), and the put judges it (`resume_force`): forced on L where the branch's entry vouches and L
  is set up and reads on the putting host; where L is not set up or does not read there, queued unforced with the
  suspension kept, so the claimer of a run off L, which may lack L, never meets a refusal at every later put; where no
  entry of this branch vouches (its tombstone aged out, a same-topic sibling holds the key), dropped, as an unvouched
  `forced_off` is. Without a queue home, or where the queue does not take the put, a run goes back only where L's row
  here is set up, signed in and not denied. A home that does not answer refuses an unattended put carrying a
  suspended force (exit 3, the next relaunch asks again) rather than dropping the force for good. A build's settle
  with a recorded next step judges no forced landing it never puts.

- `builder-host` delegates `agy_login_held` to `common.builder_tenancy_refusal` and picks each label's enabled
  Antigravity row before judging confinement or hold status, resolving held-row mismatches and parked-first rows.

- builder-config-strikes (2026-12-16): a builder row whose own rotation key, odds or registry copy cannot be read at
  fire returns its claimed vendor entry as a host failure (`vendor-preflight`), keeping the draw for another row that
  can fire it. `buildercoin.py arm --repo` says so with its own exit, 5 (ARM_UNREAD), on a builder row alone: the row's
  copy counts against its host breaker and spends a host attempt of the step's budget, with no arm strike or vendor
  turn; where no other row can fire it, the entry meets the host-failure cap. A value that reads but is malformed (an
  `until` line, a `rotation` that is no bool, odds that do not parse) came from the owner unchanged and reaches every
  in-sync row, so on a builder row it is owed (exit 4) to the dispatch host's re-draw instead, never a strike on a
  healthy row (the landing review). Off a builder row both stay exit 1, the draw-stands road. A one-shot, a typed
  harness and draw-override `claude` keep their earlier roads; dead and owed arms keep theirs. Cases cover an
  unreadable rotation key and odds (the host road, queue history and both arm breaker rings), a malformed rotation line
  and a non-boolean registry rotation (owed), and `arm`'s exits on and off a builder row.

- vendor-preflight-loop (2026-12-16): dispatch draws no builder arm and keeps none when `build-review stands`
  confirms a Redesign? question or an open Cap park item, on plain and next-step dispatches as on ask's resume;
  a Cap park answered A (`stands --vendor`, as `parked --vendor` accepts it) keeps the draw, so its fix round may still
  run on a vendor. A question
  appearing after enqueue retires the carried arm at fire, returning the same job without its arm or vendor need
  and without a breaker strike. Dead arms pinned by type or login to a builder-only host retain their permanent
  refusal. An unconfirmed hand-back keeps its wait class and skips the host for an hour. A judge that cannot read
  the branch keeps the existing fault road. Before enqueue, suppressing an arm refuses a hard pin to a builder row
  (this host's by its `only` file, a queued pin of another host's by its `-codex`/`-antigravity` name) and removes explicit codex/agy needs while retaining other needs. An unqueued one-shot keeps its question's
  cancellation reason so the local Opus fallback still runs, or on a builder row is handed back as a wait with no
  vendor harness or need. The regression checks the real queue arguments, retaining other needs. A dry run never
  asks `build-review stands`, whose sync writes the round ref.

- head-moved-own-push (2026-12-15): a landing whose own push after its ready merged before its session ended keeps
  that head as its own. `record()` counted the head the session ended on only while origin's branch still held it
  (`pushed`), and the merge had already deleted the branch, so the finished word carried no `--heads` and the queue's
  landed road parked it person-class "head moved" (regatta#1542: readied 6f7ed6c, `pr merge` refused a conflict, its
  own rebase pushed f115246, automerge landed it). The session's own last push report alone now vouches for the head it
  ended on; an up-to-date push, a push of another sha, or none still vouches for nothing, and R5 still parks them.

- builder-host-row (2026-12-15): a make, check or repos with no `--host` and no `DISPATCH_HOST` takes the host row from
  the owner's `wharf-runs/host` before the core's host name. Root under sudo has no config dir of its own, so the core
  read the kernel's name, which on a node need not be its fleet name: a bare make there wrote `<kernel name>-<vendor>`
  rows, failed its check and took both builders off the fleet until a make with `--host` put them back. probe reads the row
  the same way (the key's first non-blank line, as the core reads it), and a new builder row with no row of its own in the
  owner's run-cap table now seeds its cap from the node's own row, as `default_cap` always meant.

- Cloud-node DHCP, OOM, and provider-reset resilience (`node/`, `yard-node watch`, `dispatch-queue` `watch_tend`):
  `node/net-resilience.sh`, which `yard-node up` applies as root over `sudo -n` (owed, with the line, where sudo
  asks), writes `KeepConfiguration=dhcp` drop-ins (systemd 255) for every DHCP `.network` unit, adds
  `yard-node-net-watchdog.timer` (reconfigures links after a lost default route for 10 min, rebooting at most twice in
  6 h if recovery fails), protects `systemd-networkd` (`OOMScoreAdjust=-900`, `MemoryLow=64M`) and `ssh`
  (`MemoryLow=64M`), and adds a host swap/zram cushion (`yard-node-swap`, never shared by runner containers whose
  `--memory-swap` equals `--memory`); `node/runner/ci-setup.sh` caps the runner login's user slice (`MemoryHigh=65%`,
  `MemoryMax=75%`). `yard-node watch` (`lib/yard_watch.py`, wired into `dispatch-queue`'s sweep via `watch_tend`)
  resets a configured cloud VM when all its GitHub runners read offline for 30 min while its provider reads it RUNNING
  and its ssh alias does not connect, logs rows to `yard-watch.jsonl`, saves a 6 h cooldown before each reset, and
  files a logbook `bug` on a second miss within cooldown.
- queue-fire-race (2026-12-15): a start word (`mine`, `started`) whose write keeps losing the queue ref's lease to
  other hosts' writes is asked again with a growing jittered pause for up to `START_CONTEND_S` (60 s) and
  `START_LOST_MAX` (6) asks, the whole question re-read each time; an unanswered push keeps its one more ask. Exhausted
  on contention alone it says `contended: …` (exit 4 as before), and dispatch (`queue_unsure`, `claim_back`) and
  autofinish-run's queued half hand the claim back held with `refused --contended`, which gives the claim's attempt
  back, so a crowded-out start never counts toward the queue-stuck card. About 60 stall alerts on every host
  (2026-12-01..15) were such starts. Also: autofinish-run's queued half hands back a claim `mine` could not tell
  about (4, 5) instead of leaving it claimed (queue-claim-finish-mine); a claim's job carries the lease its own round
  minted, never `lease_n + 1` (queue-claim-lease-guess); a by-hand requeue's hour skip survives the login clear in
  the same op (requeue-skip-wiped, requeue-skip-cleared); a claimed finish a stuck lander key refuses waits
  `STUCK_BACKOFF_S` (an hour) before any claim (stuck-key-requeue); a signal between a queued finish's start fence
  and its CLI hands it back held, never tombstoned (s5-finish-fence-signal).

- cap-split (2026-12-15): `test_finish_queue.sh` proves a waiting finish meets each claim's cap, never the cap at its
  put: put at cap 3 with 3 busy it waits and a claim at a raised 4 starts it; put at cap 4 with 4 busy, one run ended,
  a claim at a lowered 3 leaves it. Each step is one a claim judging by the put's cap would answer the other way (the
  case docs/cap-split-2026-11-02.md asked of finish-as-task; logbook issue [live-cap-case]'s config-driven half stays open).

- `dispatch-queue` labels retry times, moves, removals and watch/log timestamps with the host's time zone so
  queue reports read on another host keep their clock clear. Epochs and machine-readable records stay as before.

- Each host claims in its own order, and the laptop is no host's default (shared-queue-scopes S3; the owner,
  2026-11-16). `rank_here` sorts priority first (a `low` aged as `rank()` ages it), then the entry's tier on this host:
  0 for an entry in one of its own scopes' stores, 1 pinned here, 2 preferring here, 3 the rest. Then finish before
  build, age and key. A host's own scopes are the confidential scopes whose `berths` name it; a laptop has none, and a
  torn registry gives none. The claim, `list` (each queued row says `tier N`, `--json` carries `tier`), enqueue's
  `rank` and each `claimed` line use it. The slot kept for a queued landing narrows a tier-0 build only for a landing
  ranked ahead of it, and no build ranked ahead of such a tier-0 build (bar a live run's own `--next`) is narrowed for
  a landing behind it; a preference this host released keeps tier 2 here. The tiers order only what a host's claim
  floor (`wharf-runs/claim-floor`) already lets it claim, under the priority `rank()`'s priority-carry lift gives. On a laptop, every
  road that prefers the putting host unasked now asks `laptop_prefer`, which names the dispatch host where it may take
  the entry, else none, logged `prefer-rerouted` once its write holds (`apply_op`'s fallback logs none). Those roads are
  autofinish-run's finish put, an unattended `--next`, a fired one-shot, a held pin let go, `apply_op`'s fallback to
  the live run's host and `migrate_local`'s drained landing. `held_here` is asked first. A typed `--on here`
  passes enqueue's new `--typed`, and its one-shot carries `DISPATCH_HOST_PREFER_TYPED`, which a peer's typed `--on`
  sets too. Cases: test_rank's order section; the laptop's in test_finish_queue, test_dispatch and test_scope_queue.
- agy-trust-config (2026-12-15): an Antigravity turn's after-turn git trust reads the clone's common config row by
  row and leaves out what a sibling run's `push -u` writes there (`branch.<name>.remote` = origin, `.merge` =
  refs/heads/<name>, at those values only) and editors' branch notes git never reads (VS Code's merge base, the
  GitHub Pull Requests extension's and gh's PR keys), so a sibling's push on the same clone mid-turn no longer
  discards the turn as tainted. The turn's own branch is hashed whole; another value, `pushRemote`, `rebase`,
  `mergeOptions` and every other key still move the trust; a row naming an include also hashes the file it
  names; a config git cannot parse, or one that is not a plain file, is hashed whole.

- berth-builder-tenancy (2026-12-15): berth offers the builder rows for an open repo only where no tenant but the
  owner's may hold it, as builder-host's `_open_repos` keeps such a repo off every builder's queue-repos and clones
  (yard-node's `untenanted` over the non-owner tenants; the owner's tenant holds `lighthouse/vault`, on a node also the
  one `wharf-runs/node/owner-tenant` names). Before, a put with a vendor need for such a repo passed eligibility
  (berth listed the builders), every builder's `fleet_fence` refused its claim, and it waited queued, carded
  `queue-unclaimed` or parked "unclaimable". No vault key makes every tenant another's; a tenancy that does not read
  (no file and no local copy holding an object, JSON null included) or names two owner tenants offers no builder,
  the codex rows included (fails closed, as builder-host's own list holds nothing). The tenants file is read once a
  process for both rules (`_tenancy`), a plain file before its local copy as builder-host reads it; a link only
  through its copy.

- Branch-state vendor pre-flight refusals (a Redesign? question or a Cap park item) take the Claude fallback even
  while a builder draw stands, for a builder's coin draw only: a vendor typed with `--harness`, `--model` or
  `--effort` keeps its arm fault, which its breaker counts, as before. They settle as waits, including an unconfirmed fallback, so
  they cannot trip the vendor arm breaker; vendor setup failures, and a `build-review` that could not judge (its
  crash, and a `parked --read` exit 2 without its new stands line, such as no git checkout, have their own words,
  never a Cap park item's), keep their arm classification and standing draw. Waiting answers' unconfirmed fallback
  is a wait too (was `arm/vendor-fallback`); either one skips the host the hour, pinned there or not. An entry pinned
  by type or login to a builder row is refused for good with its card, as waiting answers are, never queued as a
  Claude job no host claims. On a builder row with no fleet entry such a refusal is handed back to the queue as
  before, never refused for good.

- issue-loop S23: a fix branch's size cap grows by one `FIX_MAX_INSERTED` for each rider its commits name on a
  `Covers: <ref>[ [<key>]]` line (not its own bug's) that its own seed brief's `Rider:` lines carried on the logbook
  (`helm/logbook-repo`; the brief read from the branch's history or its `-raw` backup), at most `helm/bug-group-max`
  as lighthouse's one reader reads it; nothing where the brief, the logbook key or the cap does not read.
- disabled-arm-strikes (2026-12-15): a claimed entry whose drawn vendor arm cannot fire goes back to the queue as a
  wait (code `arm-redrawn`), never a strike on the claiming builder's arm breaker. One such entry had been handed back
  46 times, holding every Antigravity builder's breaker open. `buildercoin.py arm --repo` grades a drop: exit 3, dead
  (the owner's switch ended or absent, a firm fence; or, in dispatch, the brief or flags leave the coin), back with no
  arm; exit 4, owed (the owner's weight of 0, or on a builder row, whose keys are copies, the switch, a 0 or a firm
  fence), the word kept and marked `redraw_owed`, which no claim takes; exit 1, could not tell, as before. A word
  drawn under a window that ended fires re-dated while the switch runs on. The dispatch host's sweep (any host off a
  builder row where `wharf-runs/dispatch-host` is unset) judges one owed entry a pass on the owner's own keys: the
  same word put back re-dated where the owner's odds still weigh it, else a draw; an empty draw strips the arm only
  on a firm verdict. A word handed back owed 3 times, or a mark no sweep settles in 6 sweeps, keeps its word and gets
  one `queue-arm-owed` card (the logbook told): never a Claude build by itself unless draw-override says `claude`.
  `dispatch-queue redraw` to the arm an owed entry holds settles its mark.

- vendor-flakes (2026-12-15): a headless run's lifetime watchdog is a poll with no TERM trap. A TERM landing between
  its `sleep &` and `wait` ran only when the 8 h wait returned, and the `pkill -P … sleep` against that missed a
  sleep not yet exec'd, so a stub run sat at its case's 300 s bound on a loaded runner. The new watchdog ends at its
  TERM at once, ends by itself once the session has, still cuts at the cap counted in awake time (its own sleeps, as
  the old sleep and dispatch-rc's watcher count), and, once a cut starts, defers TERM with a command trap (never an
  ignore the push's children would inherit), so the run's end waits for the pre-end push and the cut then sends no
  TERM of its own to a session that has ended. Neither it, the session nor caffeinate holds the caller's fds 3 and 4. test_vendor: the full vendor builds' bound is 300 s (a 92 s run on a loaded runner met 90); the
  `security` stand-in runs under a 300 s bound; a `dump-dom` case whose stand-in exits 3 no longer reads a complete
  dump first; a bound that runs out prints the output so far, the run log's tail and what still runs under the
  suite's folder; the suite's EXIT trap restores a mode-000 folder a cut slice left, and a failed run prints the
  disk's free space.

- vendor-ci-wait (2026-12-15): a vendor build's CI wait no longer ends PENDING on what clears by itself. Under
  `check --builder`, a `gh` read refused on a rate limit, an HTTP 5xx or the network is read again while the
  `--ci-wait` window lasts, never counted against the three refusals in a row (a rate limit pauses 60, 120, then
  300 s; `CHECK_CI_RATE_BACKOFF`), and a window that ends on one names it; an auth or unclassified refusal keeps the
  three tries, then PENDING with its cause. The wait reads CI every 15 s for its first ten minutes, then every 60 s
  (`CHECK_CI_POLL`), cutting a long wait's calls on the login every build on a host shares by three quarters. The
  PENDING line says what follows ("the queue looks at CI again by itself": the requeue, then the `ci` wake), where
  it said "held until it is dispatched again", which stall cards quoted. run-vendor passes the check a `--ci-wait`
  of what is left of the build's cap less 300 s (at most 120 min), and a cap the check meets ends the build
  `pending`, its work kept, never `failed` (logbook #1388). A refused `gh pr checks` on a PR that reads DIRTY is no
  context reported, so the DIRTY road takes it (#913); reds each a run cancelled whole or a job never started are no
  verdict (#915); the DIRTY retake names a refused label write, never a push it did not try (#2136).
  `CHECK_CI_WAIT_S` stands in for `--ci-wait`'s minutes in the suites.

- yard-host-agent-agent (2026-12-15): `yard-node up` and `add` refuse a named node whose `name` key holds its guest's
  own row, `<folder>-agent` (`add` before it writes anything), instead of passing `--host <folder>-agent-agent` to
  node-up, which failed against the row the node held and left its walk unwritten. The row stays `<name>-agent`, the
  rule every fleet reader uses; the refusal says to remove the key and names what an earlier run left (the fleet-ssh
  line, the node's own row). An ephemeral node and the shared node are exempt; `guest_host` stays a formatter, so
  render and cloud read the name as it stands. `add` also refuses a kept `name` that is no hostname before it writes
  anything: a standing node's add refused it only after writing its keys and alias, and an ephemeral node's took it
  until `launch --node` refused it.

- unproved-reason (2026-12-15): a build whose completion proof fails no longer parks on the bare words "its build
  completion could not be proved". `_head_origin_tip` leaves its refusal in `<state>.proof-why` (dirty, origin,
  unread, judge, error; worded in `handover.next_action`'s phrases, a hung git included), and both settle roads, the
  Claude build's and a vendor build's fallback, append it to the park's why. On both roads a clean tip on origin
  whose last reply the hand-over judge refused only for an owner's question ("open for the owner", "its last reply
  stops for", an unanswered relayed or waiting question: queue_declined's prefixes; judged again without the
  questions, so an open brief step or a cut closing line still parks unproved, named first) settles built with code
  ask (dispatch-queue's `asked_built`: carded at once, woken by the answer) instead of an unproved park with no
  wake; the run record's note names the same question. An item already answered with a hold, and a ⚠ stop, still
  park unproved, now named. 19 unproved ends since 2026-12-06 (9 still parked on 2026-12-15) read as one park; most
  were a finished build handing over D-items, a ⚠ stop or a brief's open step.
- pin-needs-reason (2026-12-15): a typed root `dispatch --pin HOST --why TEXT` pins only when TEXT starts with a reason id
  HOST declares in `wharf-runs/pin-reasons` (`host:id description`). Otherwise it becomes `--on HOST`, with one line naming
  the accepted ids and declaration key; the owner declares a new reason before retrying. `--queue` marks existing typed
  build pins with undeclared reasons (`pin_reason_undeclared` in JSON) without changing them; inherited `--next` pins,
  held worktrees, stall retries and internal finish pins keep their rules. Review round 1: a module declares a reason in
  its `settings/pin-reasons.json` for branches its pattern matches (shakedown's `canary`), a bare `host:id` declares, and
  `DISPATCH_HOST_PIN=1` is honoured only on dispatch's own hops (a fired plist, `DISPATCH_HOP=peer` on the ssh hand-off,
  `DISPATCH_HOP=lander` on the fix-round build); a caller's marker reads as a typed `--pin`. Harness `--on` sends
  `--pin … --why "harness: …"` and records `pin_demoted`; blueprints print `blueprint:`; the gate runs after the
  remote-less block, the builder draw and the confidential swap see the judged pin. A demoted root pin carries its intent through scheduling, enqueue and a live ledger job's deferred `next`
  or `replace`, so replacing an older step cannot restore its typed pin; internal peer pins leave the caller's local
  worktree lock untouched, or restore it after a successful peer call with fallback. `test_autofinish_run.sh` keeps its
  lock fixture's holder alive through slow groups and reaps it after the group and on early exit.
- check-void-cancel-rerun (2026-12-15): when every required red is a job cancelled before any step ended,
  `check` reruns the linked Actions runs' failed jobs once and waits within its original CI window, including
  stale cancellation rows after GitHub accepts the rerun. A second unrun cancellation or refused rerun keeps
  the existing local fallback (or builder's pending result). Jobs that ran before cancellation are never rerun,
  and a rerun that fails stays red. Regressions cover run and job links, duplicate rows, green suites beside
  the cancellation, stale reads, repeat cancellations, refusals, timeouts, and the builder road.
  Review fixes: stale job links resolve distinct replacement IDs before history is judged, keeping an active
  rerun pending. Workflow-wide reruns validate nonrequired jobs too, falling back when any candidate ran.
  Landing review: a run-link status stays pending while the rerun run has not moved past its attempt or holds
  no finished non-green job of a newer attempt (the poster and the jobs list lag the run); another head's run is never rerun; a replacement job's
  conclusion is bucketed as every other row; the rerun notice goes to stdout, not the summary; a window that
  ends after an accepted rerun is the window's end, so `--ci-pending` still says PENDING.
- clock: helm's scope-console job (`dev.regatta.helm.scope-console`, every 5 min) is a script job by default, so
  `clock check` no longer fails it as an agent-run calendar job (scope-console S3). An overlay that sets its own
  `wharf-runs/clock-scripts` adds the label there before the job is installed.

- S15 review fixes: a proved vendor canary build in the reserved `claude/shakedown/` namespace releases its builder pin when converted to a finish, preserving ordinary typed pins and explicit landing placement. The check-scope fixture counts the required shakedown fence alongside plugin, TODO and quality commands.

- park-prevention S3's build fix round (2026-12-15): a remedy's ancestor proof (`_check_remedy_ancestor`) runs
  before either remedy merges, never only on its early return, and judges every commit HEAD would push: an unpushed
  merge of a main tip any ledger row of the branch ran a session on (any slot, any tip; a `waiting` row started none)
  holds unless it is a proven head or a clean merge (`clean_merge`: its tree is git's conflict-free merge of its
  parents, git 2.38 or newer, else a hold); HEAD already on `origin/<branch>` is judged no further; a sandbox retry
  takes its proven commit under clean merges of main (dispatch's base merge between an interrupted push and the retry).

- park-prevention S3's landing fix round (2026-12-15): a claimed remedy entry defers an `origin/main` fire-time
  conflict to `run-vendor`'s merge (`merge_for=vendor`) rather than running `dispatch`'s Claude start-merge road
  ahead of `run_remedy` (which bypassed `REMEDY_READY` and `remedy_merge` and could park the entry with its arm
  unrestored); `run_remedy` re-checks `start_floor_gate claude` under the start lock and issues/cleans up a one-use
  `merge-receipt` (`DISPATCH_MERGE_RECEIPT`) for its nested `dispatch --start`; `run-vendor`'s `merge_run` treats a
  remedy's ledger row as a Claude start-merge's (`interrupted` stopped or dead-pid rows retry, a live launcher and
  repeated start refusals wait with exit 4 instead of holding and spending the job's one remedy); `remedy_launch()` rejects
  any builder row (`wharf-runs/only` present or unreadable), checks `merge_live` and pre-existing `MERGE_HEAD`
  (holding `other` without aborting), marks `MERGE_LIVE` around `merge_run`, proves `is_ancestor` early returns
  against `merge-runs.json` (and origin/ledger head for `sandbox`), and propagates `launcher stopped by signal`
  unchanged across fetch, `planmerge`, and `protected_dropped`; and `vendorcheckpoint.spent_dirt` checks every
  ancestor with `lstat` + `S_ISDIR` and suppresses `NotADirectoryError` before unlinking untracked paths so a
  restored file or symlink never aborts cleanup or deletes through a restored symlink.

- gate-pass-memory-base (2026-12-15): `check`'s remembered pass for a command naming HEAD (the publish gate) is keyed
  on HEAD's merge base with origin/<primary> too (the primary branch as the gate reads it; the local one without a
  remote), recorded as `<HEAD>@<merge base>`, read at the lookup and before and after the command runs (a pass whose
  fork moved while it ran is not remembered). The gate judges a branch's change from that fork and scans the whole tree once
  HEAD is in main, so a delta pass is no longer reported PASSED after main fast-forwards onto that HEAD, while a
  main that moves elsewhere keeps it. `--verify` and autofinish-run's handover receipts match the commit alone,
  any fork: they ask whether a branch's head passed before it lands. An autofinish-run started before this landed
  holds the old reader and refuses a new receipt (fail-safe) until it restarts.

- unproved-reason: `builder-host` copies `regatta/owner` into a vendor builder's config dir. Without it a builder's
  `asklib.owner()` reads "owner", so a D-item "Relayed from <owner>" reads unsettled, keel reopens it and the
  hand-over judge refuses the build (a Codex builder's S15, 2026-12-14). Each builder takes it at its next
  `builder-host make`, which `check` shows as owed until then; it also addresses the builder's closing lines.

- lander-limit-pin (2026-12-15): a chain relaunch onto a ready PR (`chain_holds`, pinned to the putting host for its
  relaunch hold) after a usage-limit stop stays pinned only while a login there has room: where this host's own pick
  (cached, the relaunch's skipped logins left out) says no login may run it, the put goes to the fleet unpinned, as
  every other usage-limit relaunch goes, unheld. Before, it waited pinned to the spent login's host until the week's
  reset (11 h until a person relaunched it from another Mac). A pick that could not tell keeps the pin: under the
  relaunch's login skip, account_pick raises `PickUnanswered` (a `NoAccount`, so a start still refuses it) for no
  account tool, a failed or timed-out pick and no registry. The trade: the relaunch then runs on the claiming host
  unheld, so automerge may merge the ready PR's head before its relaunched landing's review ends (TODO.md
  [finish-ladder]).

- handover-gaps (2026-12-15): the lander's done road consents to a vendor build by the landing switch now (its record
  never carries `handed`) when the build started in mode `default` (its `dispatch_mode`; one started in ask, yolo or
  dnd and lowered since is the owner's /finish) and, for a resumed session, reads the build's own record that says `handed` rather than
  the resume's newer one (`done_build_consent`; logbook #1816, #1815).
- handover-gaps (2026-12-15): a brief's trailing `## Open feedback` heading, which keel keeps last and a stop doc's
  section is written above, no longer hides its fix round from `handover.fix_round` or `shipqueue.fix_round`
  (logbook #2614).
- handover-gaps (2026-12-15): `build-review narrow` and `end` judge one move: a below-bar capped round's fix
  still uncommitted counts its paths as moved (`below_road`), so narrow never says "end it clean" over a gated or
  unnamed path that `end` then refuses once the fix is committed (logbook #2008, #1117).
- handover-gaps (2026-12-15): a clean vendor build hands its landing over from its state, whatever words its last reply
  ended on (`vendorhandover.prepare_handover`): its outcome clean, its review record clean on the tip, no D-item or open
  step the branch adds and no ask, ⚠ or Do-this-now in the reply (`handover.judge`, as dispatch's Claude road already
  judged). Before, a Codex build that ended on prose ("Next: …") was declined "its last reply did not end on the
  hand-over line" and sat until a person ran /finish (5 S6 stalls, 2026-12-05..14). Only a handed line still waives a
  built step's owed stamp.
- handover-gaps (2026-12-15): `autofinish-run`'s queue put no longer loses the finish to the warm run it just ended
  (logbook #1309, #988, #3). While the ended run's build entry still reads live (`busy … on …: a build step of the
  branch`, the seconds its dispatch shell takes to write the end), the put is made again, up to `WARM_PUT_TRIES` (4),
  `WARM_PUT_PAUSE` (10 s) apart and inside the start's budget; it used to say "not confirmed … (exit 3)" or held, and
  nothing put the finish. The same answer for a build this start did not end is held at once, as before.
- handover-gaps (2026-12-15): a hand-over's landing, and a mode `default` launch's, is no longer pinned to the host that
  put it (logbook #1153 [landing-pin-waits]) when the ladder holds nothing: its verdict rides in the entry whole, so
  any host with room claims it, this one first for its grace (`ladder_travels`). 14 high landings had sat pinned to
  one Mac running 2 at a time, the oldest 17 h. A ladder hold (a binary, an unreadable mode) keeps its pin: carried as
  `--hold` it would become the keel's sticky no on the claiming worktree, outliving its cause. A merge by mode (yolo,
  dnd, rule M), mode ask, a ship, a brief, the lander, a chain onto a ready PR, prepared evidence and a typed `--on
  here` keep their pin too.
- handover-gaps (2026-12-15): a hand-over's build that ended on a usage limit or an API error records a wait ("no
  launch — it ended idle on an API error, half done: …; to land: …"; a login's window "on a login with room", any other
  API error, a per-model limit among them, "a limit no login's window covers is the owner's"), never its landing's refusal: dispatch's failed settle (cls arm) queues it again, and the declined note
  had read to helm as "S6 handed over, its launch never started" (chat-picks-gate, 2026-12-14).

- queue-no-eat S14 (2026-12-15): one judged merge road for every builder. A merge run (ships-default S2's, on
  `dispatch`'s `--after` and base-merge roads and in a vendor build's own launcher) is no longer committed on the
  resolver's word: the launcher proves the worktree's state, runs the conflicted modules' suites itself (`check
  --only`, else `--local`), then has a judge of another model read main's, the branch's and the merge's diffs against
  the merge base (the new `bin/remedy.py`, D4-A) on a commit no branch holds; only a `pass` with both sides kept is
  committed, as the very tree and parents judged. The pairing is one table in `run-vendor` (`MERGE_JUDGES`): Opus over
  the Claude merge run (on the login dispatch picked for it), the other vendor's CLI over a builder row's own merge
  turn, never a Claude on a builder row, and only a CLI this host declares; where none may judge, the merge holds
  before a resolver is paid. A failed check, `fail` or `unsure` parks in `merge-conflict` with S11's wake and spends
  the tip's one run; a judge that gave no result is the host's (exit 3, the ledger row `unjudged`, run again next
  fire). A person's merge state on the start road (a merge already open: run-vendor `--merge-run`'s new exit 5; a
  merge run left alive) parks in its own code `merge-left`, never `merge-conflict`'s wake. Seed evidence: S13's ten
  merges passed and ten `-s ours` controls refused by the Opus judge; the vendor judges have none yet.
  Its review's fixes: the judge reads the whole diffs when they fit, else the three scoped to the paths the merge
  decided (`remedy.decided`), so main moving many files outside the conflict no longer holds a merge; each judge has
  its own input cap (the Claude judge's characters, a vendor CLI's 64 KiB message, agy's JSON line), asked before the
  resolver is paid, and over cap holds, never retries. The Claude judge runs on the merge run's own login (its run
  record's `config_dir`, else the default login, every inherited credential dropped), no writes wall here is the
  host's before any spend, a vendor judge's CLI is pre-flighted before any spend, and a check or judge that could not
  run or finish here (a time-out, no time left, a git or folder failure, a login that would not start) is the host's
  (`unjudged`; three on one tip hold it), never a hold. The launcher's own check runs on the host's slots, outside the
  turn's sandbox.

- lookout-unknown-sub (2026-12-13): `dispatch-queue has --repo R --each` answers the branches on stdin, a JSON line
  each (`branch`, `rc`, `line`, as `has --branch` answers it), from one read of each store, for keel's lookout, which
  asked one branch at a time, each call fetching every store under the queue clone's lock. `has --branch` is
  unchanged, its walk still stopping at a hit before reading a later store. A branch whose answer raises answers
  for itself (`rc` 5, a refusal's or a torn store's own code), and a store whose read raised answers so for every
  branch that reaches it, never "no entry" for the branches after the first.

- Recognize shakedown's isolated trial-config writer in orca-host's node-folder inventory, retaining the fence against dispatch, berth, pickup and landing readers.

- handback-host-queue (2026-12-15, D1-A of docs/handback-host-queue-2026-12-08.md): `dispatch BRANCH --pin HOST --why`
  of another host, run now (no `--at`, no `--fallback here`) with a queue home here, is put on the queue pinned to HOST,
  with no ssh road. Before, it scheduled a one-shot over ssh: a sleeping HOST queued nothing (exit 255), and one with
  no `wharf-runs/ssh` line was refused. Now HOST claims it from the queue once awake (past its claim floor, as every
  pin), and a host known only by its feature line is reached too. The put (dispatch-queue's `remote_pin_refusal`)
  refuses, never queued, a host this copy's config does not name for the repo or one eligibility refuses, one marked
  `queue-mode: writes` here, and a branch whose copy here holds what its run needs (held_here); a refused put gets no
  one-shot here in its place. `--dry-run` runs the put's own judgements up to the pin's (the new `enqueue --dry-run`),
  writing nothing. `--at`, `--fallback here`, no queue home, a branch the queue never takes (no `claude/*` one) and a
  put that would land in this host's own folder (a scope with no shared store: the new `dispatch-queue pin-road`) keep
  the one-shot road; `--wait`, `--replace` and `--person` ride such a put as a run here. Cases: tests/test_pin_queue.sh
  (run by test_queue.sh), and test_scope_queue.sh's pin to another berth (a confined put included). As every typed pin,
  a `--why` that starts with no id HOST declares in `wharf-runs/pin-reasons` is demoted to `--on HOST` and never put
  pinned. harness's `--on HOST` and a blueprint step's `dispatch --pin HOST` take the queue road too, and a
  direct `dispatch-queue enqueue --pin HOST` of a build is judged as the put is. `pin-road --origin` takes the spawn's
  marker, so a spawn whose source scope has a shared store is put on it. `pin-road --pin HOST` answers `local` for a confined or spawn put
  that no berth of its scope may take pinned to HOST (enqueue moves it to this host's folder), so it keeps the one-shot
  road; a pin put into this host's own transferring folder of the branch moves into the shared store at once, and
  dispatch's queued line says where it waits when that move did not land. `enqueue --resume --dry-run` is refused.
- `dispatch`: an interactive dispatched run now merges `"permissions":{"denyInsteadOfPrompting":true}` into its
  single `--settings` JSON (`{"remoteControlAtStartup":false,"permissions":{"denyInsteadOfPrompting":true}}`) in
  `runner_text` (covering both the live screen launch and `--start --dry-run`), so a tool call that would raise a
  permission prompt is refused rather than left waiting at an unattended terminal: a backstop to plumb's
  `attention.py`, which already refuses an unattended run's prompts, where that hook is missing or fails. Under the
  key a streak of refusals ends the turn, auto mode's billed-classifier fallback refuses every classified call, and
  an EnterWorktree outside the run's own repo's `.claude/worktrees/` is refused (no hook may answer that ask), read
  from the CLI's code, not probed live (Claude Code 2.1.347 does start with the merged JSON: `claude -p --settings …`
  exited 0 with no settings warning, 2026-12-15). Attended sessions and headless `-p` launches (which have no
  interactive prompt to wait on) are unchanged. A new live limit, `wharf-runs/deny-prompting` (`on` by default;
  `dispatch --deny-prompting` is its trial reader), drops the key fleet-wide with `off`, no landing needed, should a
  refusal streak end dispatched turns early.

- `check --ci` polls check runs, commit statuses and PR heads through REST, retaining each page's ETag, body and
  pagination link for 304 responses. PR lookup and mergeability reads use REST too. Required-context buckets,
  missing-check waits and head verification keep their existing meaning. A rate-limit refusal waits once within
  the CI deadline (the primary reset, or at least a minute for a secondary limit), then retries a read once;
  PR writes are never replayed. Captured headers and error bodies stay out of fallback diagnostics.
- agy-fence-domain (2026-12-14): the owner's Antigravity block in its slot-share `runs.json` is refreshed whatever a
  sweep's length. `dispatch-rc refresh_soon` (cheap: two file reads, a non-blocking lock, at most one detached
  `refresh`) is now called at every count (`peer_slots`, the pending poll's minute room check too) and by a ticker
  every `AG_TEND` (60 s) for as long as a sweep runs (dispatch-queue's `ag_tend` around `cmd_sweep`), beside the
  sweep's start, a watcher's start and `publish`. Before, only a sweep's start triggered it, and on a Linux node whose
  sweeps ran 10-30 min back to back, the block reached 1423 s, past agybuild's `SLOT_FRESH` (1200): every agy build
  and review there held "owner's fence: limits unknown (… stale …)". The bound is now `AG_REFRESH` + the longer of
  `AG_TEND` and the gap to the next sweep (at most `SWEEP`) + `AG_PROBE_BUDGET` + the publish wait (300 + 600 + 120 +
  60 = 1080 at most, whatever a sweep's length). A child this process started that still runs stops a second start; a
  ticker that cannot start is said once and the sweep runs on. A label probe or read whose output does not decode
  reads "limits unknown", as on main, never a lost publication.
  One refresh now probes its labels at once, then makes every per-repo `account limits --repo --cached` read
  `AG_POOL` (8) at a time, after its label's probe as before, and starts none past `AG_PROBE_BUDGET` less one read's
  25 s timeout: a pair not read reads "limits unknown" (fail closed) for that refresh. An owner with 53 open repos and
  two agy rows asked 108 `account` processes one after another (6+ min at load; the block's `at` is stamped at the
  probe's start, so it aged meanwhile); with a stand-in sleeping 0.2 s a call, 28.4 s one after another, 4.9 s now.

- main-red-records (2026-12-14): `check --main-red` ignores root TODO.md, CHANGELOG.md and docs/ prose when judging
  failing-suite ownership. Missing-key diagnostics from the host's env file can share main's red despite a check
  script edit, unless the branch introduced that key in a changed `.env.example`. Mixed failures, new diagnostics,
  unreadable manifests, exit codes and incomplete runs retain their existing stops. Regression cases cover both rules.
  Review fixes preserve literal whitespace and newlines in Git paths, and compare unchanged manifest links through
  their committed targets so a target edit cannot hide an introduced key; unresolved targets retain a stop.
  Scope comparison refuses filenames containing newlines rather than splitting them into unrelated paths. Prose-only
  and empty changes skip manifest ownership validation, while still comparing failures, exit codes and complete runs.
  The waiver reads `bootstrap.sh --check`'s real relay (a `⚠ secrets check:` header above secrets' indented `!!`
  lines, compared with main's line by line), is asked only where ownership would stop (an unreadable manifest then
  leaves that stop standing, naming why), and the record and report name the commands and keys it waived.
  Landing review: under the waiver the `!!` lines are compared both ways, so a check edit that drops a line main
  reports stops; a manifest where base had a file reads as no manifest there; a non-UTF-8 path is written to the
  record as its escape rather than crashing the write.

- telegram-rig S3 (2026-12-14): clock's `DEFAULT_SCRIPTS` holds `dev.regatta.telegram-rig.ideas`, the rig's 15-minute
  ideas intake, so `clock check` reads it as a script job where no overlay's `wharf-runs/clock-scripts` replaces the list.
- agy-walk-order (2026-12-14): an agy builder tries its homes in the order the owner publishes its logins (the
  registry's walk), each home placed by its sign-in's address (agy's log, unless a cached reading is newer, the
  rule the builder's gate judges by), instead of agy's own home first. On the Macs that home holds the second login,
  so builds ran on it while the walk's first had room. A home whose address reads neither way goes first (a probe
  that answers teaches it); one signed in as no authorized login, last; an order that does not read keeps the folder
  order. Ordering only: every home is still judged in full.

- `yard-node up` retains its parent's node folder, configured name and guest identity for local
  token exclusions; a mismatched or unreadable saved identity stops setup before the handover.

- `rc-hosts`: a token-capable login keeps Remote Control eligibility while its local setup-token
  file is absent or unreadable and its home holds its own OAuth sign-in, the stored account's e-mail
  the row's (one with neither, or another account's, is held, never installed); a valid delivered
  token still holds its Remote Control host, including when the row excludes this host from future
  token delivery. `builder-host check` reads an agy row whose `token_skip_hosts` names the builder's
  host as `--`, never owed.

- planmerge's git and keel calls take up to 180 s each, not 30 s: on a loaded Linux runner a recount cut at 30 s
  held a clean merge of main for a person ("merged plan headers could not be recounted", main's nightly of
  2026-12-13 and two pull requests' reruns, a different test_vendor case each time), and a settle cut there sent a
  header-only conflict to a merge run. RenderRelayTests' broker gets a 120 s render budget instead of 20 s, which a
  stand-in's plain `--dump-dom` overran on a loaded runner (rc 124).

- chain-login-draw (2026-12-14): login inheritance between steps is deleted. `dispatch --next` inherits no Claude login
  or `bound` pin (typed `--account bound` stays only where a caller types it, including same-step resumes, requeues and
  dead-entry re-puts); `--resumed` puts and re-puts (`requeue`, dead-entry `reput_dead`, fired jobs) drop an inherited
  login while a typed preference stays (a usage-limit requeue still drops it), so every step draws its own
  login at fire time by the normal walk. Dead inheritance code (`acct_why`'s chain branch, `lends_out`, `login_free`,
  the inherited-label vendor refusal, `DISPATCH_PIN=bound` on child sessions) is removed, while typed `--account` /
  `--account-pin` and confidential-scope / tenant walk rules stay. `dispatch-queue`'s sweep, claim, resume, requeue
  and re-put strip `--account`, `--login-prefer`/`--login-pin` and `--account-why`, with the `inelig_*`, `refused_by`
  and `refused_until` recorded under that login, from entries carrying `chain: preserve the inherited login` or
  `legacy typed login: queued before model-pin-why`, so they walk freely.

- ci-churn (2026-12-13): `check --ci` asks for a round unless `/finish`'s marker or `--ci-full` says full. A round
  labels the PR `ci-round`, and check-linux runs only the suites the change since an earlier judged head reaches,
  posting `check-linux: round`, which no rule requires, so a round green never lands a PR; a round's wait reads that
  status (else the required one). A full ask takes the label off before its push. `check_scope.py` places
  `.claude/workflow.json` in the core's suites alone (`ROOT_READERS`; the core's `classes.sh` reads it), instead of
  the whole line (docs/ci-churn-2026-12-13.md).

- Owner stops preserve their stop doc's Course handover outside the clipped PR quote and in
  the ended-run detail, relayed stops too; a stop that asks no D-item (a PR's tap, a Do-this-now step)
  carries no stop-doc line, and an older, fully answered stop doc is not handed over again. Cap parks
  name the source step and include the Course line or a named page failure in their closing line,
  without marking their brief a stop doc (the answer's fix round prepares that brief).
  Autofinish starts finish for owner-answered questions; an unanswered stop doc is the owner's hold
  (`DEAD_ROAD_RC`), never a retrying wait. Preparation refuses to remove
  a marked stop brief, including an older brief of the same topic, before its answers are folded.
  An ordinary fix-round park still dispatches when optional Keel is absent. The owner-question road
  reports the unavailable Course page and retains the findings without guessing a D-item number.

- node-sweep-starved (2026-12-13): keep a loaded node's hosts row fresh and prevent overrun sweeps and
  housekeeping jobs from stacking:
  - `dispatch-queue sweep` now takes a non-blocking `sweep.lock` (so overlapping sweeps skip cleanly), runs the
    hosts sample (`sample_soon(refresh=True, wait=120)`) **first and bounded** before store fetches, canaries,
    claims or audit (killing the sampler's whole process group on timeout and kicking a post-claim non-blocking
    update only when work was claimed), defers `primary_ff_soon` into `cmd_sweep`'s `finally:` with
    `close_fds=True`, and passes `--no-wait` to background `rotation put` and `drain copy` helpers.
  - `systemd-launchctl` maps plist `Nice` (plus `CPUWeight=20` when `Nice >= 10`) and `LowPriorityIO`
    (`IOSchedulingClass=best-effort`, `IOSchedulingPriority=7`, `IOWeight=20`) into systemd units and transient
    runs while leaving `ProcessType=Background` unmapped so `queue-sweep` stays at normal priority above heavy
    housekeeping; `KillMode=process` is retained so intentionally detached helpers survive normal unit exit,
    with stacking prevented by non-blocking per-job locks and bounded process-group kills.
  - `autofinish --sweep` records the `sweep.lock` holder's UTC `lstart` beside its PID and refuses to steal a lock
    past `LOCK_TTL` while the same process is still alive (still taking over a dead or reused PID); a disarmed
    sweep takes its own non-blocking `verdict.lock` instead of `sweep.lock`, which tidy's starts take too; on Linux
    its git reads and `pr restack` run under a nice/ionice prefix (`low_prio`), while the sweep's own process and its
    job keep normal priority: a landing it starts on the direct road descends from it and would inherit a lowered one.
  - `yard-link.service` (in both `agent.payload.yaml` and `node-up.py`) and `yard-tidy.service` run at low CPU
    and I/O priority (`Nice=15`, `CPUWeight=20`, `IOSchedulingClass=best-effort`, `IOSchedulingPriority=7`,
    `IOWeight=20`), and `node-up.py clones` lowers its own priority in-process on Linux.

- codex-sandbox-tmp (2026-12-12): a Codex build's, harness run's or Orca worker's scratch (its TMPDIR) is made, on a
  Mac, under the home folder's `.rcx/<checkout digest>` (`codex.scratch_parent`), on HOME's walk, instead of in
  `/private/var/folders` or `/private/tmp`, which the fence denies whole. A denied root refuses its own `stat`, and
  macOS `mkdir -p`, `install -d`, `realpath` and git's `init` stat every ancestor, so no suite could run inside a
  Codex build (queue-no-eat S11 and S5). The temp roots stay denied whole; what a run can newly read is a scratch
  made after its start, of its own checkout or of one whose first run starts later (the fence digest's D2, option C).
  A killed run's leftover goes at the next Codex start once 7 days old, in any checkout's folder; an Orca worker's
  stays (its terminal has no bound). Linux, and a checkout outside HOME, keep the temp root. jobguard counts the
  folder as a temp one, so a suite's leaked job there is still swept. test_vendor.sh, test_harness.sh and node.sh take
  the run's TMPDIR where /tmp is refused. Still refused inside a Codex run: binding a Unix socket and a
  second seatbelt, which a few suites' cases need. A live `codex sandbox` case with a temp-root control runs in the Mac shard where codex is installed.

- park-prevention S3's confirmed review fixes: remedies remain disabled in the queue and launcher until S11's
  intent judge and checkout/scratch write boundary are built and tested. Cleanup preserves a distinct staged
  version unless its index tree is independently saved as HEAD or the published snapshot. The remedy dispatcher
  initializes its session before the claim fence; the unreleased launcher publishes its exact validated tip and
  reads origin back even when a retry starts on an already-committed remedy. S3 lands so, gated (its D5-B: R9
  revised): queue-no-eat S11 sets `holdcode.REMEDY_READY` once its judge and wall pass; fixtures alone exercise the gated internals.

- park-prevention S3's fix round (2026-12-14): with the remedy gate off, a failed vendor end coded `merge` or
  `sandbox` keeps its budgeted retry on its arm as before (it had parked); only a held one parks. Behind the gate:
  a sandbox remedy holds when its snapshot omits a tracked protected path, the builder's dirty-tree pin is dropped
  only on a builder row, a push that only failed is tried three times in the run before it holds while a rejected
  push holds at once, and a no-conflict merge failure the next claim would repeat holds `merge`, as does a path main
  adds that stands untracked or ignored. A tainted end reads no git for its `hold_main`. The sandbox remedy judges
  the builder's work from the snapshot's parent with no rename detection, a merge remedy settles and recounts keel
  plan headers as the arm's merge does, and spending builder dirt counts both paths of a moved file. Its review
  rounds: a sandbox remedy counts a marker line as its own only where neither parent (HEAD, which the fire's base
  merge may have moved, and the snapshot) has it, and a remedy whose mode was torn at its fire reads it unreadable
  and starts no merge run, as the arm's own run does.

- The Claude adapter reports a current-turn `terminal_limit` independently of the last reply's words and
  API-error flag, so Helm can recognize a waiting limit stop without treating a superseded stop as current, and
  that stop row's own time (`terminal_limit_at`), which Helm's 30-minute bound counts from. A transcript row whose
  `message` is not an object no longer fails the session's status: a user row reads as an empty prompt, an assistant
  row is skipped, as dispatch-rc's limit reader reads them.

- ci-ask-pin: `check_ci.py` pins `ci-asked` to the asked head SHA in the PR body (`<!-- ci-asked: <sha> -->`) on
  existing-PR pushes, created drafts, `lander-hold` waits, and DIRTY retakes, so a later checkpoint push on a held
  WIP PR skips the Linux share and leaves the asked run going. Asking for an already-pushed head whose `ci-asked`
  was pinned to an older head updates the pin and bounces the label so `labeled` wakes the trigger (while an ask
  already pinned to `HEAD` leaves its in-flight run undisturbed); `hold()` preserves existing labels in memory;
  `unask_ci` re-reads the live PR body and removes `ci-asked` and its pin only when no newer head superseded it;
  `has_asked` (reuse / existing red) claims cleanup only for an unpinned ask or one pinned to that head.
  `build-review`'s `preparation_ask` now calls `pr ask-ci` whenever `ci-asked` is not already pinned to `HEAD`.
  `ask_ci` writes the pin onto a live read of the PR (body, labels, head), never the copy `check()` read before a
  wait, so an edit made meanwhile (the board's hold) stays; it keeps the live head local to the bounce test (leaving
  the caller's head for `wait()`, skipping writes on a `lander-hold` wait when the PR has already moved, and refusing
  before any PR edit on pushing roads when the live head proves the upcoming lease or fast-forward push cannot land),
  skips rewriting a body already pinned to `HEAD` (trailing newline or CRLF included), and a bounce takes the label
  off alone before the pin goes with the add. The live read goes through `patient()` like every other PR read, a
  refusal on a moved head names itself (`HeadMoved`: the head it found, never "a label … did not land"), and the pin
  helpers share pr's line grammar (the trigger's jq: split on `\n`, one trailing `\r` dropped; a body with no pin
  comes back unchanged), as does `preparation_ask`'s read. Regressions in `test_check_ci.sh` and
  `test_landing_ready.py`.

- `landed.py`'s walk of main reads one `git log` a branch instead of a tree a commit (up to 300 processes a branch:
  280 s to 17 s over 40 branches, the same answers), and a hit is still proved on the commit's own tree. The Claude
  adapter's `keep(seconds)` lets one pass over many sessions share one read of the registry, the live runs and the
  logins' project folders; nobody else's read is kept.

- CI success-path fixtures allow real Git/Python startup time: stale-DIRTY-after-push uses the normal per-call budget while keeping its simulated polling clock, and the merged-contract linger case gives setup thirty seconds while its local command runs longer. A refused call reports `ci-unavailable` instead of masking its reason with a missing-summary error; timeout-specific cases retain their shortened budget.
- bug-1701 build review: a content memo's "no match" is taken only from the user's own file or, on a builder login,
  its owner's; a builder's planted one never stops the owner's proof. Any unreadable peer file (deep JSON's
  RecursionError included) is skipped, never stopping a pass, and a gate retries a failed fetch of an observed tip
  once per pass, as it does an unanswered origin.
  An origin that did not answer (its heads, or a fetch of an observed tip) proves nothing in a sweep: a landed,
  deleted branch is no longer parked `branch-gone` because one fetch of main's tip failed.
- bug-1701 landing review: the content memo's lock covers its file reads and write alone, never the scan or a
  peer's check, so one process's git work no longer makes every other scan on the Mac wait; two racing processes
  may scan one key each. tidy also turns `SCAN_CACHE_WRITE` off, as every read-only reader does.

- bug-1701 dependency review: `after_holds` confirms current origin before keeping a permanent landed marker.
  A moved predecessor refreshes the shared snapshot and is judged again; unanswered origin or another move
  keeps the dependent waiting. Previously confirmed markers retain their existing permanence.

- bug-1701 review fixes: parked and queued sweep completion confirms live origin before accepting a landing,
  including builds without a recorded tip and entries still naming the old tip. Both content-proof returns
  confirm again after reading their snapshot's commits. The slow failed-put test checks the moved origin SHA
  across the valid refusal paths, rather than requiring one refusal phrase.

- bug-1701 fix round: the regression proves both rewritten tips by content and exercises the claim's completion
  gate with the raw queued tip also held locally and archived. Completed work stays done across curation without
  requiring ancestry between the rewritten histories; every positive gate still confirms current origin.

- A sweep's landed, closed or gone proof stands only while a live read of origin's branch agrees with the pass's
  snapshot, so work pushed mid-pass runs; a queued copy from before a rewrite is proved by origin's landed tip, as
  before. A content-scan lock held past its bound and one unserved tip in a combined fetch no longer turn a proof
  `unknown`, and read-only callers can disable all content-memo writes.
- Landing proofs preserve CR and CRLF in filenames by decoding raw tree bytes. Tidy's read-only census
  bypasses persistent content-scan memos as well as after-landed proof writes.
- The landing judge's reads in queue sweeps and claims take all of a repository's origin heads in one read per pass
  (the tombstone and relayed readers still read their own branch). Content scans are memoized by
  branch tip, fork and main tip, including unchanged waiting branches, and users sharing a Mac's slot-share reuse
  the same scans under one lock. Tree reads use bounded arguments and are reused across branches. Fresh origin,
  required-tip and vacuous-proof checks still guard every verdict; failed reads never become cached proofs.

- The move skill: a 🛑 line asking a command typed has the reply carry it in a Do this now block, as keel's new Stop
  check asks (stop-backref-redo).

- finish-spine-5k: dispatch's build prompt names each review agent's report path in its brief (the verifier's too);
  the agent writes the report and hands back one line, each path named per round and removed before its
  spawn, and a hand-back whose first line says the write failed and that carries the report is written there; else a non-empty file stands; else, the file missing or empty, a hand-back holding a report is written there; else the review is run again with no path and its final message written there unless it too is an error, empty or one line.

- The vendor pending-answer regression explicitly tests both protocols: a seeded protocol-3 host
  retains the refused job as parked, while the disabled ledger removes it with its failure card.
  Both preserve the stored answer; readiness no longer depends on an asynchronous host sample.
- park-prevention S3's confirmed review fixes: spending builder dirt refuses ignored descendants beneath a
  directory HEAD would replace, preserving the worktree and index. A snapshot-fetch timeout returns exit 4
  without spending the remedy, and the fetch runs under `LC_ALL=C` so missing refs remain terminal sandbox holds
  under an inherited non-English locale. Regressions cover preservation, timeout settlement and retry, and locale.

- park-prevention S3's fix round: a sandbox remedy judges new conflict markers against its pushed snapshot,
  allowing marker-shaped fixture text already there. The proof covers every path the remedy changed, including
  files outside the snapshot; new markers hold the remedy and leave origin untouched. Merge holds retain their
  existing whole-file marker proof. Builder cleanup also retains dirty protected files: their omission from a
  snapshot proves none of their unpublished content.

- The watcher's idle-end reason rechecks the next-run marker after its idle checks, so a successor arriving during those checks is named. A deterministic regression reproduces the dispatch-2 missing-reason failure without processes or sockets.
- `dispatch --ship` keeps owner picks (ship-steps S3): `--step SN=BRANCH`, `--skip`, `--only` and
  `--clear-picks`, stored on origin's `refs/ship-picks/<doc path>-<sha256>` as an orphan commit under the store's
  own git identity, pushed through the normal pre-push hook with an exact lease (a moved store says to plan again,
  a hook decline names `repos --hooks`); a clear writes empty picks, never a deletion. Everything is checked before
  any write, and a run stops only where a step would start twice: a typed pin meets the running entry of its own
  step's branch, the branch the step's status line or discovery would give it included, and a clear checks every
  readable pin of the old payload (a legacy or invalid store too) and the pins of steps the doc dropped. A pin
  decides its step until it is replaced: one whose branch landed part done or is gone holds the step. Dry runs
  preview unattended picks; typed picks need an attended caller.

- queue-no-eat S11, two of its three parts: a vendor build cut at its lifetime goes on as the same job on its
  arm, twice, once its snapshot is published and its retirement acknowledged; the third cut parks, where every
  unfinished end parked at once. A step parked because its `--after` merge of
  main conflicted at its start carries a wake: any host's sweep queues it again once git's dry merge of origin's two tips is clean
  (`merge-tree --write-tree`, git 2.38 or newer, with wharf's merge drivers), at most twice a step and once a pair
  of tips, oldest-asked first, starting proofs until they have spent 120 s of a sweep. It is still carded at once. The remedy
  run, which would resolve such a conflict, is not built: the conflict parks.

- finish-two-phase S3: `autofinish-run lander verdict (--worktree W | --repo R --branch B) [--dry]` moves a handed-over verdict record one step
  per call (exits 0, 3, 8 `DEAD_ROAD_RC`, 9 `STUCK_RC`): settles a merge at the recorded head (`launched` in
  `autofinish.json` with `merged_at`, `autofinished`, day's log `via=verdict`, `landing: settled` + `merged_at` in
  `finisher-rotation.jsonl`, `pr carried --launched-via`, and clears the record), follows a verified `pr restack` push
  (`<!-- pr-restack pushed=... -->` from an own login plus `pr carry`, moving a clean worktree with it), clears foreign
  pushes, closed PRs and drafts with `DEAD_ROAD_RC`, waits on `hold`/`lander-hold` and DIRTY PRs, merges an unarmed
  green once after 10 min via `pr merge --verdict --head` (refusing held launches through `pr`'s re-judge, re-reading a
  head that moved during the merge rather than raising a dead road; a followed restack leaves the tree where a path
  the new head adds stands untracked or ignored, and a DIRTY followed head tries the tree's follow again, raising `overdue:` after 30 min), raises `overdue:` on pending heads past `wharf-runs/verdict-wait` (new plain limit, default
  6 h, bounds 1–168, reader `autofinish-run verdict-wait`), routes never-started required jobs (`common.job_not_started`)
  to `verdict_local_road` rather than red, and starts `--by lander --road red` (cap 1 in `ROADS`/`FINISH_ROADS`, then
  `STUCK_RC`, taking `lander-hold` and disarming auto-merge before any push) once a real red has no `pr restack` move left.
  The restack proof is `pr carry --restack` (restack's own, not CI's, which runs a same-module main change again), and a
  carry git cannot answer waits rather than clearing; a core without `job_not_started` waits rather than taking the red
  road; a settle read before the run's rotation row exists waits up to 10 min, then names the missing row. Every wait
  for a head with no verdict (a protection rule or check that does not read, an unknown conclusion) raises `overdue:`
  past `verdict-wait`, as a pending one does, the local road's placeholder and a red still waiting on `pr restack`
  included, the clock from the hand-over (`first_at`, carried through restack follows); a PR or restack proof that does
  not read waits without a raise (the S4 carry note lists them). By `--repo R --branch B`, a merged PR whose worktree
  sync.py removed settles from the primary's common dir and its record clears; an open one there is `DEAD_ROAD_RC`, the
  record kept. A settle is idempotent (a failed clear, or sync's own launched line, writes no second `autofinished` or
  day-log line); GitHub's "Base branch was modified" 405 is a transient merge refusal and a bare number is not; the red
  start's fault or exit is a wait with its words on stderr and main()'s environment put back; a follow's `stale_move`
  line goes to stderr, so the verb's line is its stream's last (the S3 finish review).
- Parked-job cards read the committed park after settlement and verify its job and lease before offering
  retry, cancel and changed-brief commands. A moved park supplies no card; a park whose home does not answer keeps
  its card, without those commands; a road that cards that park again (a finish pending, a built park or a wake past
  its bound, a retirement) says it with them once the home reads, and an ordinary park's answer-less card stays as
  said (its body still names `dispatch <branch> --person` and `--cancel`). That failed read no longer passes for an
  unsent write, nor empties the store's retirements, removals and leases.

- Owner retry and changed-brief answers clear earlier claim/refusal counters and start their queue wait at
  the answer's timestamp, keeping the job identity, lease and history through replay. As a person's put, they carry
  no held tip, no spent vendor retry's words and no unattended mark; a retried landing keeps its tip's death count.
  A build parked on its CI resumes. A landing that stopped on its tip is offered no same-tip retry, and refused one.

- A typed `--why` on `unpark` or a park's `cancel` is refused inside a confidential scope, as `repin --why` is.

- Queue no-eat S10: owner retry/cancel/changed-brief answers name the job, park and lease, preserving
  history and guarding replay. `health --cached` reads no live switch or network and adds 24-hour activity counts.

- ci-solid S13: a failed CI check rechecks the PR head after downloading failure logs and immediately before
  clearing `ci-asked`. A moved or unreadable head keeps the label and the original red verdict, so an older
  check cannot make a newer held head's Linux share skip. Regression covers an unchanged head and both races.

- `yard-node up` without `--node` makes a render-less shared guest's builders over agent-ssh (node-up's
  `shared-up`: steps 8 and 9 over its checkouts), cloning nothing into the node user's projects: a repo the node
  lacks is the rendering Mac's tenancy verdict, which the node cannot read. A guest with a clone plan or scope (one
  rendered with `--node`) refuses it, and its builders reach the open repos through `yard-node up --node NAME` from
  the Mac holding its node folder, which builder-host's repair hint now names first (logbook #1715). Dry runs
  contact no host, unattended writes still refuse, and an empty `--node ""` is refused as before.
- built-park-landing (2026-12-10): a build put over a built park is refused, a person's included, with both roads: the
  landing (`autofinish-run <worktree> --by typed`, a person's finish put, which takes a built park at any tip, with
  `--account L --force` where the build's entry forced its login) and a deliberate rebuild (`dispatch <branch> --cancel`,
  then the put). A person's put had cleared the park and the claim ran the build again, a whole fix round on a login at
  87% of its week, which ended built and was declined again (two landings, 2026-12-08..10). A built park is a
  `land`, `launch-declined` or `no-handover` park whose last attempt settled `built`: an end not yet settled, even one its
  landing judge reclassified, and a decline its build's own review gate wrote (dispatch's `--launch-fixable`: a loop
  stopped by its cap, held or never ended, findings open) still take a person's build put, which runs the fix round.
  dispatch prints the two roads, and `dispatch --queue` and the park's card name them in place of `--person`.
- `yard-node up` labels a node's Claude home with the Claude login where an Antigravity login shares its e-mail
  in the logins file: the walk's provider ranks the labels, a tie goes to the later row as before; `agy_route_emails`
  reads the logins file by label.
- `check_scope.py` counts `.github/workflows/types.yml` as wharf's suite's input beside check.yml and check-linux.yml:
  test_quality runs that workflow's two scripts, so a change to it alone no longer skips wharf's suite in a local
  scoped check (code-quality S14's landing review). test_check covers it.
- agy-two-logins S2: each Antigravity login's own bar reaches the builders. The owner's slot-share publication carries,
  beside each authorized login ref of a repo, that login's own narrowing bars as its registry row writes them (`bars`;
  never budgets.json or a live week line) and the
  owner's limits verdict there (dispatch-rc `_antigravity_room`: `room` true, false with its sanitized reason, or
  absent where the owner cannot say). agybuild judges a builder home's own probe by those bars and skips a home whose
  login is past its bar or refused by the owner's reading (spent, so the next home runs and a build with none
  requeues; a bar that does not read, a shared login or paid overage holds), which the builder's default rules would
  pass: a login at 71% of its own 70% week no longer runs on a builder. builder-host make and check report each labelled
  login of the owner's registry in the builder's own `.regatta-logins/<label>/.gemini`: `ok`, `owed` naming
  `account-tokens --label <label>` (never a sign-in; a bad file too, never the whole builder's FAIL), or `--` (another
  tenant's login, one no repo the builder takes may run, or on a node one in no home of its own, which the Mac's check
  reads).

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs. Newer suites use the shared helpers while keeping their output variants.

- dispatch writes Sheepfold's child link (ported from the overlay's dispatch, whose branch never landed before the
  move, the owner's keep of 2026-11-25): a run a session starts nests under that session in Sheepfold's list. The
  session's call makes the child's session id, and writes `<child id>.json` = `{"parent": "<session id>"}` into the
  home folder's `.sheepfold/children/` on its own host once the run is put (queued, scheduled, or taken by a peer over
  ssh), tmp + rename, pruning links over 14 days. The parent and the id ride every road as `DISPATCH_PARENT` and
  `DISPATCH_SID` (the queue entry's env, which the queue holds to their patterns; the one-shot's plist; the ssh line),
  never into the session; the run's host links it again where it starts, and its record gains `parent`. The queue's
  first claim spends the id in the stored entry, so whatever hands the entry out again (a refusal, a requeue, a
  re-put, a vendor retry, a resume copy), a never-busy retry and an id a record here already names take a new one; a
  resume rebuilt from a record keeps that record's parent, never the session relaying the answer. `--start` links only
  a calling session, a plain `--resume` links nothing, and a probe or a dry run neither. A live run that records the
  caller's `--next` links it on the caller's host before returning, and a one-shot that fires and puts its entry
  writes its link again first (the prune runs at 14 days). A link lives on the host its caller ran on and where the
  run runs, so a chain's steps run elsewhere, or a step handed back after its first claim and run elsewhere, show
  un-nested on the first caller's machine; helm's stall retry and a run through the confidential door carry no
  parent. A host on an older checkout skips such an entry silently, with no card, until it fast-forwards. Header:
  The child link.

- `rc-hosts --owed` stays quiet on a Mac that names no launcher folder (no `wharf-runs/launcher-bin`, no overlay):
  since S2 wharf-runs carries claude-host.c itself, and the launcher `--grant` would build from it names a folder
  that Mac's jobs do not run from.

- `dispatch` keeps its default target repo tied to the overlay marker when `launcher-bin` points elsewhere.
  The launcher folder selects only the executable; a data-only overlay does not need a `bin/` directory.

- The invitation regression uses strict resolution to assert a symlink-loop error across Python versions;
  Python 3.13+ may return the unresolved path from non-strict resolution instead of raising.

- With a pre-S2 core, blueprint history still accepts Task specs naming the overlay's `bin/check`; unchanged
  pending Tasks are not cancelled and recreated as specification drift.

- built-park-landing: a build its owner forced onto a login (`--account L --force`, its entry's `--login-pin … --force`),
  put by an attended caller, hands its landing that login. dispatch's launch gate no longer declines it "no account may
  run it", the hand-over passes `AUTOFINISH_FORCED_LOGIN`, autofinish-run skips its pick and starts `dispatch --start
  --account L --force`, and a queued landing carries it as `finish.login` with the entry's `account` (finish_bad checks
  the pair; the put's verdicts judge that login, so a put no host meets is refused). A person's `autofinish-run
  --account L --force` says the same for a landing typed by hand (refused to an unattended caller). An unattended
  caller's `--force` (the put's record, `force_attended`, which the claim passes as `DISPATCH_FORCE_ATTENDED`; a bare
  `AUTOFINISH_FORCED_LOGIN` in its env), an unforced pin and a pick keep autofinish-run's own pick (the 2026-10-08
  review's wall). A forced landing runs in paid overage as its forced build did: start_env drops the unattended
  markers, so dispatch's refusal of an unattended `--force` past overage does not fire on this road. Its two limits,
  a relaunch picking its own login and a forced landing queued where no host has the login, are closed by
  relaunch-forced-pin and forced-landing-unclaimed (2026-12-15).
- built-park-landing: `build-review restore-brief`, where the receipt road answers 3, restores the brief from the
  branch's history when HEAD keeps exactly one `.review` of the topic, its brief is the newest of the topic HEAD's
  history held, and that brief's last version before its removal hashes to the review's `sha256`: committed as those
  bytes (no clean filter), the committed blob compared with the review's sha256 before the branch moves. Anything less
  (an older step's brief, a version edited after the review, bytes only another ref holds) keeps exit 3 and dispatch's
  `no-brief`; a git read that does not answer, or a blob that is not those bytes, is exit 2 (regatta-logbook issue
  1029's requeue road; four manual restores on 2026-12-08..10). A brief under a git clean filter is committed right
  but leaves its working file dirty; no repo filters its briefs.

- gh-quota-5: a sweep reads every landing entry's PR of a repo in one GraphQL query (`prefetch_prs`, 50 a query, one
  point each), shaped as the REST answer `landing_sweep_op` reads, which then makes no REST call. Every sweeper (about
  nine, every 10 minutes) had read each of about 74 PRs by REST, and a PR's body changes whenever main moves, so the
  core's ETag cache could not save it: the sweeps were half of the machine login's REST hour. The REST read stays for a
  PR the query did not answer, an open PR GitHub has not judged, a merge with no merge commit and an answer older than
  15 minutes; a query answering short writes a `pr-prefetch` event. An "unknown" merge state no longer clears a
  landing's `dirty_since`.

- The Linux command-count regression includes Wharf's three new shards when counting expected
  shard commands, matching the expanded Linux list instead of failing with 22 expected versus 25.

- The claim's `--after` test asks GitHub of a predecessor through the sweep's stamp, about hourly per branch and clone,
  not on every claim: `after_holds` called `judge()` with GitHub always on, 56 predecessors a claim on every clone, and
  that was most of the machine account's 5,000 an hour once the sweep and helm were held (gh-quota-3, 2026-12-09,
  measured by api.github.com connections per process on every machine-login host). A cached reader now reads one page
  of GitHub's newest closed pull requests a process (landed.py's `recent_merges`) and asks at once of a branch whose PR
  merged since its last ask, so a long recheck never holds a successor or a card on a fresh merge; a branch that left
  origin is asked at once, as before.
- landed.py's `GH_RECHECK`, the default for every cached GitHub reader (helm's board, stalls and ask poll; the
  queue's claim and re-put reads), is 3000 s, not 600: once the sweep was held hourly, those readers asked each
  branch every 10 minutes on every host and still spent the machine account's 5,000 an hour (gh-quota-2). A merge
  a reader sees late holds a stall or a card up to 50 minutes longer; `bin/pr merge`'s record still proves at once.
- `build-review park` dispatches further fix rounds while the final confirmed finding count falls between capped
  loops, up to three rounds since the last clean, owner continue, land or split. The first round needs no comparison;
  no progress, unreadable counts or the ceiling asks through the existing Cap park item, with the counts or bound
  in its reason. The lander's own caps and the owner's A/B/C answer roads stay unchanged.
  Every capped end records its final count and identity on the shared ref, including ask-only parks; interrupted
  reviews never replace that comparison count. The baseline must be the loop that handed this one its round: a
  cap missing from the ref or replayed at an older fork point asks rather than let an older loop's count stand in.
  A replayed cap keeps its original fork position, and each park selects its own session and source's cap and
  the preceding distinct loop from that order, so a cap another host replays late cannot grant a round when
  findings rose; missing replay ordering evidence asks. An answer's `park-taken` names the loop that asked
  (`from=`, read from the Cap park item's Ask commit) and binds the next comparison to that loop's cap; a
  `park-taken` naming no loop asks.

- fire-merge-main (2026-12-09): every dispatched run starts on current main. A fired run with no `--after` merges
  `origin/<main>` into its branch before it starts (`base_merge`, after the landed proof and once the brief is found,
  restore-brief included, by `after_merge`'s road:
  landed.py's main, the fetch, the clone's list-merge drivers, `merge --no-ff`), so a branch seeded before a main
  change no longer runs on its seed's base (#1344 cut AGENTS.md from 173 KB to 60 KB while 98 queued branches with no
  `--after` carried the old one into every turn). Never a stop: a conflict is aborted and named (`== base merge: …
  unmerged a b c`), and a failed fetch or a merge git refuses with no conflict is one line too; the run starts on its
  own base either way. Left as it stands, with a line: a worktree with uncommitted tracked work or an open merge, a
  topic whose screen is still listed, a worktree a live session's lock holds (checkpoint's owner.json, not handed
  over, within its TTL: run-vendor's rule; a lock that does not read fails closed), and an ignored or untracked file where main adds a path (from the merge
  base, so a path the branch deleted is none). The merge sets
  `user.useConfigOnly`, so a host with no identity says so. A merge no session took is taken back by `reset --keep`
  (a commit on top keeps it, said): a refusal or hand-back before the launch (the cap, memory, the login, the spawn
  check, a start lock given up on) before the queue's word, a session ended before any turn (a claim that moved,
  run-vendor's refusal for now, a screen that never started, twice) too, so the queue's `held_here` never pins a
  requeued step to a host for it. Kept on purpose where a reset would move a tree under a live run (a second run
  refused while the topic's screen is listed, a lost claim's session still alive after 10 s): there `held_here` may
  hold the step to the host until that run ends. The spawn judgement reads the tip before the merge: `--cc` lists a file both sides
  changed. The switch is read by a fresh `dispatch --base-merge` at each fire, trimmed and lower-cased, so a job
  already waiting sees an `off`; its stdout alone, so the startup's own warnings (a run-cap line that is no cap)
  never hide the word. `--after` keeps its strict merge, FAILED on a conflict. The live limit
  `wharf-runs/base-merge` (`off` skips it; `dispatch --base-merge` is its reader) turns it off. Vendor builds take it
  as Claude runs do: run-vendor already installs the drivers and merges main before its checks. Cases in
  `test_after.sh`.

- The queue sweep asks GitHub of a queued or parked branch at most about hourly per clone (`SWEEP_GH_RECHECK`, its own
  `gh_sweep_checked` stamp in landed.py's proof file): its landing pass and a park's landed and closed-PR reads went
  through `judge(github=True)` and an uncached `closed_unmerged`, about 116 calls a sweep on every host each 10
  minutes, and spent the machine account's 5,000 an hour from 2026-12-06 (gh-quota). An ask is skipped only while
  the branch is on origin, or where GitHub's last word (`<stamp>_said`, per known-tips set) was given with it already
  off origin: a branch leaving origin is asked about once, so no branch-gone park rests on a stale answer, and a
  skip after a failed ask reads `unknown`, never `gone`. A park that finds origin's branch gone after judge read it
  live judges it again first. A launched finish's one judgement before its legacy park still asks fresh. A parked
  entry with a recorded PR still reads `/pulls/N` each sweep. `judge` takes `recheck` and `stamp` and reuses GitHub's
  answer in one process for 5 minutes, a tip seen but not here refusing it alike. `closed_unmerged` takes `recheck`
  and never says superseded beside a merged PR that holds the branch's known work.

- `node-up.py` now runs the core's `repos --accept` before cloning on a node — both inside `clone_added` and on the
  `step_clones` path (refreshing the core and registry checkouts under `clones.lock` first, falling back to `clone_keys()`
  and `--overlay`'s `repos.json` before Step 4 links `CFG/home` and `CFG/wharf/repos.json`, and retrying `yard-clone.service`
  once on a first-boot repository-not-found failure after accepting invitations; noting a pre-PR `bin/repos` fallback rather
  than passing silently) — so pending machine-account invitations are accepted automatically; a clone or fetch that still says
  "not found" (or a first-boot `yard-clone.service` failure whose invocation-scoped journal reports a repository not found,
  never exit 5 / missing unit) names the missing invitation in its `FAIL` line (invite-accept-auto, 2026-12-07).

- Per-shard scope (`bin/check_scope.py`, `.github/ci/share.sh`; ci-linux-scope S3): a `tests/check.sh --shard <name>`
  command now gets its verdict from that shard's own scripts (and any delegated Mac-part script under `dirname "$0"`),
  `wharf-runs` files outside `tests/` (plus shared `tests/` helpers no shard owns), and the peers each names
  (`tools/scope_replay.py`'s rule), falling back to module-wide scope when `--list-shards` is absent or unreadable.
  `share.sh whole --scoped` now passes only the RUN shards as `--shard` arguments when any shard is SKIPped instead of
  collapsing to the bare `check.sh` (collapsing only when every shard runs). Unsharded `check.sh` keeps module-wide
  scope; replay and fixture cases in `tests/test_check.sh` and `tests/test_shards.sh`.
  The partial-suite lookup preserves a guarded command's closing `; }` too, keeping skipped shards out of
  `whole --scoped`; regression cases cover guarded partial and whole runs. Delegates are followed through, cycles
  ended, in any spelling a script that resolves its own folder names a tests/ file by (`"$D/x.py"` too: keel's
  `plan_merge.sh` runs `test_plan_merge.py`, which runs wharf's list-merge), and `tests/check.sh` is shared reach
  (its explicit peers: Aurora's `scope-pass` reaches pickup). Every module's peer rule also reads a pathlib join off a
  modules folder (`B.parents[1] / "helm/bin"`, `… / "modules" / "helm"`), never one off a config or log root
  (`common.CONFIG / "lighthouse"`, a key). A shard whose script carries `check-scope: judges every shard's scripts`
  (test_check.sh's tools, test_shards.sh's core) runs on any change under its module's tests/; the replay sample
  sits beside the suite (`tests/scope-replay-prs.json`) so a refresh reaches every shard. keel's and helm's
  `--list-shards` take the same per-shard scope.
- `test_check.sh` holds its queue-position fixture until explicitly released, so a slow third waiter still
  sees the queued predecessor instead of racing a two-second sleep.
- code-quality S6: taught `check_scope.py` that `modules/regatta/tests/lib/` is deep (running dependent modules' suites on changes to the shared suite library), unified `lib/core_path.py` to the core's canonical `templates/find_core.py` (using `find_hooks()` in `bin/hail` and the core-path test probes), migrated identical suites and `config_fixture.sh` to `suite.sh`, and documented `test_dispatch.sh`'s `check()` variant.
- `check_scope.py`: a change to `.claude/rules/*.md` (the traps, read by no suite; traps-scoped, 2026-12-08) reaches no
  suite, as one under `docs/` does, where it ran the whole line, CI's Linux jobs included.
- priority-carry (the owner, 2026-12-08): a raised or lowered build's rank goes on with what pushes its branch through.
  A built job's landing (`ledger_to_finish`) takes its build's priority, force read as high, unless the landing was
  given its own; a put that names no priority (`dispatch-queue enqueue --inherit-priority`, which dispatch sends when
  no `--priority` was typed or inherited and autofinish-run when its landing has none) takes the rank its branch's
  entry holds, low included (a re-put, a retry, an unpark, a lander's re-launch); a typed `--priority` is still the
  caller's word, and so is a typed `--replace`, which inherits nothing. A queued step that waits on another branch (`--after`, a ship's later step) lends its rank to that
  branch's build and landing in the claim's order and the listing (`lift_ranks`), through the whole chain; the cap,
  the force slot and the floors still read each entry's own priority. The landing floor holds a carried low only until
  `rank()` promotes it (LOW_AGE), never for good.

- A hail to a Codex thread or Orca Codex worker on a confidential or guarded path is judged by the thread's own
  login: its recorded one, else the row whose home it runs in (the native home included); a home no one row holds
  refuses. Orca's ledger records each Codex worker's picked login and home. A resumed thread with no recorded
  login prefers the row whose home its store is.
- Typed dispatches schedule directly or enqueue without `helm send` or a sender-side lay (ships-default S5).
  Their puts name their ships and scopes for yard adoption; `--skipper`, worktree lock handover and wharf's
  `start_sent` for ships already laid remain supported.

- coding-scope S2: `rc-hosts`, `dispatch`, `dispatch-rc` and `blueprintlib.py` read `common.launcher_bin()`
  (`wharf-runs/launcher-bin`, else the overlay's `bin/`) instead of equating the overlay's checkout with the compiled
  launcher path. `autofinish` takes `LAUNCHER` from `common.launcher_repo()` (the compiled path in wharf-runs'
  `claude-host.c`), never from `launcher-bin` or `overlay_root()`. D3-B: `board_keys_change` holds changes to
  `board-keys` (and `bootstrap.sh`'s `regatta/board-keys` until S3) in both `LAUNCHER` and `regatta-overlay` by name
  across all six callers, independent of any host's overlay marker; `boardsign.py` reads `board-keys` (and the old
  `bootstrap.sh` heredoc until S3), never `values`.
- coding-scope S2: `bin/claude-host.c`, the host launcher's source, copied byte-identical from the layer's `bin/` (off the
  allowlist, on `autofinish_exclude`): `rc-hosts`' `source()` and `common.launcher_repo()` read this copy, so the gates no
  longer follow the overlay marker; `test_rc_hosts` asserts its bytes and `source_sha()` equal the layer's where an
  overlay is named.

- A landing whose PR merges at a head it made itself ends `done: landed`, no longer parked person-class "head moved"
  (logbook #1746: park-prevention S1 and S2 on 2026-12-08). The queue entry keeps every head its landing owns: each
  head its `pr ready` readied (`ready_heads`) and the head its session ended on where its own push sent it, which `autofinish-run` sends as
  `dispatch-queue finished --heads`. The landed road also follows `pr restack`'s receipts on the PR (a comment naming
  the pushed head and the head it was rebased from, posted by a login `pr restack` runs as: the repo's OWNER, the registry's
  `machine_account` or the sweeping token's own; any host reads it alike), as on S2's red-road restack. A head
  none of these name still parks (R5); a comments page GitHub does not answer proves and parks nothing that sweep.
- `dispatch-rc` ends and requeues a main-chain usage-limit or sign-out stop when Claude Code reports the session
  as `waiting`, on its first watcher pass as for `idle` (logbook #1803). Exhaustion and sign-out marks, priority,
  requeue contention and fresh-stop checks use the existing recovery roads. Ordinary waiting sessions, model
  quotations and sidechain stops stay parked; recovery does not depend on the dialog's `waitingFor` shape.
  The final registry record and its captured stop determine both grace and recovery, so a cleared stop cannot
  end a waiting session without requeueing or give a resumed ordinary idle turn zero grace.
  Recovery tests isolate HOME, config, queue and watcher clock for each status, reap bounded fixture
  processes concurrently and clean them up at helper exit. Readiness and completion waits allow
  dispatch preflight on a loaded runner; an unexpected extra terminal-stop poll fails at once.
- `dispatch-queue redraw QID ARM --why TEXT [--dry-run]`: the owner moves a queued build's drawn builder arm in place
  (rank, --after holds, skipper and history kept), the word marked forced so trim never counts it as a draw. Every
  vendor feature need (agy, codex) is swapped for the new arm's, typed ones included. Refused to an unattended caller,
  and for an arm the live odds weigh 0, a started or kept step, an entry off the coin (a typed --model), a confidential
  scope's entry and a pinned one (the owner, 2026-12-08: "redraw queued builds in place"). To a vendor arm it lowers an inherited yolo or
  dnd mode and drops a login preference, and refuses --if-room, a bound Claude login, a step whose arm already ran (a
  ledger attempt, a continue, a vendor retry) and needs no host meets; the draw-override's sweep counts a redrawn
  entry's age from the redraw.
- `build-review prepare`'s PR-hold read says what it got (logbook #1765): the HTTP status with GitHub's message and a
  spent rate limit's reset, a refused or timed-out network, or no token, and where the token came from, where it
  said only "the PR hold does not read". It keeps the host's proxies but a loopback one (a vendor box's door is the
  turn's), and tries a failure a short wait may clear (no answer, 5xx, 429, a rate-limited 403) three times, 5 and
  15 s apart (`BUILD_REVIEW_HOLD_WAITS`); a stop meanwhile ends it as the stop.
- Classify `dev.regatta.gmail-rig.watch.*` as script jobs in clock's defaults, with a classification regression for a hashed per-account label (comms S15).
- `yard-node up` hands each routed Antigravity row's expected address to the node on stdin (`AGY_EMAILS`), so the
  node's routing row names the login its builder signs in as.
- agy's moved HOME keeps both global git files, through a generated file that includes each in git's order.

- The yard landing road (`autofinish-run --by yard`) closes three findings of overhead-s8's review (logbook #1108): it
  declines when main changed any file of `.helloworld/` or the legacy `.opensource/` since the tip's fork (exemptions
  and words, not the allowlist alone); a `pr ready` that never started (Popen or its output file failing) goes on as the
  handed start, nothing held, instead of a held or unheld stop; and a `pr restack` that exits 0 is
  followed by a read of the PR's `mergeable_state`, held and handed on to /finish while it reads `unknown` (up to four
  reads) or `dirty`, never recorded `launched`; a PR automerge merged meanwhile reads as launched, never as a
  hold that finds no PR.
- A vendor build held `merge` or `sandbox` (park-prevention S3) gets the road to one Claude remedy run of the same job,
  built and switched off (D5-B: such a hold parks for the owner until queue-no-eat S11 sets `holdcode.REMEDY_READY`); once on: the queue turns the entry to the Claude road for one step (never a builder row's), and
  `run-vendor --remedy` on that host merges origin's main, or opens the builder's pushed snapshot (`refs/wip/<branch>`)
  as a merge, a conflict or the unfinished work taken by one Claude run through `dispatch --start`. The launcher proves
  and commits what the run left before anything is pushed; then the step goes back to its drawn arm, resuming, and
  the arm's rotation row names the remedy (`remedied_by`). Once per job, code and main tip: a second hold, the remedy's
  own hold or an unpushed snapshot parks as before. The builder that held a sandbox remedy keeps its uncommitted
  work until dispatch's next fire there, which resets it once origin's branch holds it as a snapshot. A branch whose own name holds a confidential scope's name falls back
  to Claude at its pre-flight, even while a draw stands. A wall on the remedy's writes outside its checkout waits for
  queue-no-eat S11.
- Built work is shown as built, then landed (park-prevention S5, D4-C): a finished build (proved, or a clean vendor end)
  parked for its landing (`land`, `launch-declined`, `no-handover`) is never carded; past `LAND_PARK_BOUND` its own
  host's sweep puts its landing on dispatch's hand-over road (`autofinish-run <worktree> --by handed --rule C`), every
  gate still run, where the landing switch is on: a `default` build only (ask, yolo, dnd, no mode or an unread one
  decline; a clean vendor end is left to a person), a try a bound, three at most, the try and what came of it on the
  entry (`land_put`) and in the listing; a put that started is never tried again (`not confirmed` and `held:` are no
  start, a put past its 300 s is). `dispatch --queue` lists it `built`, its reason and
  its landing; `list --json` says so on its row (`shown_built`) and `health` counts it apart. An end that proved nothing
  (a person's `--end`) and a review gate's decline (`fixable`: findings open) stay parks, carded past the bound. A build put over
  a proved build, `--person` included, exits 3 `busy built: its landing takes it`, with built-park-landing's roads, and
  a person's typed `--replace` (the put's `person_replace` mark, never the resume road's own replace) joins them: the
  same job built again, its budget restarted (refused to a skipper's scope too, as `--person` is); an owner's answer still wakes it on
  both answer roads. It stays `parked` with its code, leaves by its landing's put, and the sweep's
  `park_spent` ends it once its branch landed or its pull request closed unmerged.
  S5's review: before a put the lander judges the build's last reply (its run record here, dispatch-rc's `last_answer`)
  with `handover.reply_stop` (now judge()'s own first step) and autofinish's `reply_veto`, since a `no-handover` park's
  build was never judged: a ⚠, a Do-this-now step, a note for the owner, a WAITING or RELAYED line, a trailing
  question, an API-error end or a reply that does not read declines, a try spent and said. A vendor's end that settled
  built is never put either; built work whose park host (`by`, else where it ran) is none or retired is carded by that
  host, as the lander reads it (`land_orphan`); and with the switch off, an entry already said to wait spends none of a
  pass's two puts, so every due entry gets its `land-put-waits`.
- The lander's `done` road starts a completed build's first finish after a transient review-loop hold or host loss,
  once per tip, with current queue and local run absence required. The existing landing gates and holds still apply;
  a closed or merged PR of this tip with none open, or a branch origin lacks, is never revived, and an ended loop needs
  nothing but prose past its last recorded round. It takes only a first landing the build's hand-over would have
  handed to dispatch (a `default` branch whose run record says `handed`, the landing switch still on or a fix round), waits on a live session of the build
  or the worktree lock's live holder, on uncommitted work or a git operation mid-way (a run cut mid-turn), and on an
  autofinish.json that does not read, and reads build CI's marked `hold` as the build's own.
  Under the queue ledger (queue-no-eat S3) a loop held "main moved twice" parks its build job `review-held` and cards
  it: dispatch-queue's `parked_put` now takes a `--by lander --road done` finish over that park at its tip when its
  reason is one of the road's transient words (queue_holds' `done_held_park`, the one home of `DONE_TRANSIENT`), and the
  road reads that park, a job `done` and a `land` or `no-handover` park as no competing step; `launch-declined`, relayed
  and every other park still hold. A build whose host died is requeued by the queue itself. Mode `ask` and an unended
  loop whose last check was red take no done road.

- `bin/build-review` and `bin/autofinish-run` (logbook #1019): `covers --road yard` lists changed paths with `-z` and
  case-folded matching, reads `autofinish_exclude`, `autofinish_leaks`, `review_xhigh`, and `in_place` from both base
  and primary `.claude/workflow.json` (normalizing mixed leading `/` and `./` prefixes and failing closed on non-UTF-8
  bytes in both `in_place()` and `gated_paths()`), always treats
  `.claude/workflow.json`, `.github/workflows/`, and `.github/ci/` as gated, refuses every builder on any
  `plan["lane"]["warning"]` (or missing lane), and binds `wharf-runs/builder-oversight`'s `claude` word on the yard
  road (vendors on yard keep D3-C); `coverage()` draws the audit share once and reuses `covers`'s plan lane band;
  `audit_share()` fails closed to 100 on stderr when the core does not load; audit docstrings and headers clarify that
  the draw is host-independent while the share is the covering host's and that `audit` records the draw itself;
  `autofinish-run` imports `ROAD_BANDS` from `limit_values.BANDS`, ignores `docs=yard` on `landing-road --band any`,
  keeps `dials` in `OPTIONAL_KEYS` so `autofinish.json` persists yard dials, and stamps `wharf-runs/landing-audit` in
  `landing_dials`.
- A Claude build whose review loop ends at its cap now starts the fix round `build-review park` dispatched with
  `--next`: dispatch hands park's receipt (`build-review show`'s `parked`) to `dispatch-queue ended --cap-park`, and
  the settle ends the step `ended` (`cap fix-round`: no failure counted, nothing built) and frees the recorded next,
  as a vendor cap's does, where that session put it between the loop's cap end and park's record. A cap whose park
  asked (its fix rounds spent), or whose next park did not write, still parks for a person. Once the queue took the
  round, the run's launch note says "a next step is queued", which helm's stalls read as the queue's, not the
  cap refusal's S6 (logbook #1277).
- `ci-solid` S13 (`ci-linux-scope` S5 and shard-grain test scoping): `check_ci.py` ensures and adds `ci-asked` right
  before pushing (after merge/rebase and refresh, including DIRTY retake lease pushes and `--label hold,ci-asked` on
  created drafts) and removes it best-effort once `wait()` returns a verdict on the same head (kept on timeout or
  moved head); `build-review prepare` passes a `preparation_ask` callback to `landingready.prepare()` that runs
  `pr ask-ci` on open non-draft PRs right before force-pushing so `synchronize` keeps `pr carry`. Per-shard scope
  landed first with ci-linux-scope S3; S13 adds only that `check_scope.py` keeps a module's `CHANGELOG.md`
  shard-neutral beside a test edit (alone it still runs every shard) (covered in `test_check_ci.sh`,
  `test_landing_ready.py` and `test_check.sh`).
  The build review's fixes: a launched PR whose only hold is the lander's is asked on its own head (its hook push
  was skipped, so the wait had no `check-linux` coming), and `preparation_ask` reads a tool that cannot run or a
  timeout as a note, never a rolled-back preparation. A green's `ci-asked` comes off after the head's last read, so
  a slow removal never spends `--ci-pending`'s window; green reuse and `existing_red` also clear an already-set
  `ci-asked` (from `pr ask-ci` or an earlier timed-out check) once the verdict stands on the same head, keeping
  `--reuse-only` read-only.

- `clock` reads discord-rig's 15-minute ideas job, `dev.regatta.discord-rig.ideas`, as a script job by default, not as
  an agent-run one that fails `clock check`.
- `dispatch --ship` finds a hand-started step's branch from its `claude/*` commit messages past `origin/<main>`
  (`messages_naming`: `… (<slug> S<n>)`, `build(s) S<n> of/in <doc>`, `Ship:`, `Steps:`, `keel step`, ignoring revert
  commits and fenced/indented blocks), using `git log --stdin` and `git for-each-ref --contains` filtered to active
  tips so large ref counts never hit `ARG_MAX`, shared commits credit every containing branch, and stale local refs
  never bleed in, failing closed on git errors (the base goes on stdin as `^<base>`, which git before 2.42 takes).
  A date-less `(<slug> S<n>)` subject match is refused where that commit's tree holds another doc of the slug and not
  this one, or its branch names another doc of the slug; a branch stacked on the naming commit is credited only with
  the steps its own brief names, and a step branch is read both here and on origin. Backup copies (including stacked `-raw`, `-raw<n>`,
  `-stale-<sha>`, `-local-pre-reset`, `-local-pre-reset-<n>`) fold to their owning branch in brief, commit, and direct
  branch discovery and drop when that branch is absent; a step whose `elsewhere` discovery names two or more distinct
  branches is held naming them until settled by the doc's status line or own topic (ship-steps S1, 2026-12-07).
- A hail to a Codex thread on another login row queues it in that row's `CODEX_HOME`, never the native store;
  research and council scratch homes stay unnamed.

- test-env S1, named nodes generally: a `provider` of `incus` takes the shared node's `user` and `ssh-keys`; an empty
  `marketplace` file adds no marketplace (it read as the twin); an empty `size` file refuses (it read as the default).
  `launch --node` refuses `YARD_NODE_LAUNCH_WAIT=0` before any ssh call, and a printed sign-in line names the reach
  file's absolute path where the run knows it.
  A failed launch whose own undo cannot run ssh (an exec failure under fork pressure) ends on exit 6 naming the guest
  that may stand, never a traceback, so shakedown drops it (D1-A).
- test-env S1 (`yard-node`, `node/profiles/shakedown/`): `yard-node launch --node NAME` launches a named render on
  the Incus hypervisor marked `user.regatta.ephemeral` (refused under R19's `guest size + 2 GiB` `MemAvailable` floor
  read from the hypervisor, exit 3; exit 5 where the guest stands), attaches its persistent empty `<name>-signins` (the guest's hostname)
  volume at `/mnt/signins` and the R18 `shakedown-out` network ACL (denying RFC 1918, the tailnet's CGNAT range,
  link-local and every hypervisor address bar bridge DHCP/DNS), reads back the guest's IPv4 address from Incus,
  writes a `ProxyJump` `Host` block with a per-run `0600` known-hosts file into the folder `YARD_NODE_SSH_CONFIG`
  names (leaving the live `.ssh` folder untouched), and waits over that reach for ssh (`true`) and clean
  `cloud-init status` done without pinning `bootcmd`'s first host keys (a degraded or error end fails on its own
  line, never a clean pass, and any failed launch removes the guest and reach it made, or exits 6 where removal
  failed). `yard-node drop --node NAME` refuses unless both the node folder and the guest's Incus config say
  ephemeral (never dropping the shared `agent` guest; a guest already gone has its reach cleared, a create still pending is waited for), and removes the guest, its `Host` block and its known-hosts
  file while keeping the sign-in volume. Added `node/profiles/shakedown/` (no `registry` phase, no `spacesheep`, no
  `tailscale`, bare origin `regatta ./origin/regatta.git` cloned without `gh` auth).
- test-env S1's landing review, round 2: `drop --node` refuses a shared guest name (the folder's or its `name`'s) once,
  before any hypervisor read, as its dry run did; `words --all` skips a folder whose `ephemeral` is present at all (a
  link whose target moved, a folder), as account-tokens and hail's peers do; `check` reports a `size` file that will
  not read on the role's FAIL line and runs on; a pending create is one whose Incus operation has not ended; and the
  reach file's hypervisor block sets `BatchMode yes` and `ConnectTimeout 30` before its `Include`, since no `-o` on
  the command line reaches a `ProxyJump` hop. The sign-in volume is `<name>-signins`, after the guest's hostname.
- ci-solid S3: updated `tests/test_check.sh` workflow matrix cases for `.github/ci/linux-routing.py` emitting bare-lane rows
  for every requested id (light-only, disabled and `CI_LINUX_ROUTING=off`), while keeping the empty-include fallback check.
- The owner's claim keeps a slot for a slot-share peer (`<host>-antigravity`, `<host>-codex`) whose entry ranks ahead:
  an entry this host lacks a feature for, which a live peer on this Mac would take, holds one slot per peer at its rank.
  Until now the owner skipped it, so every slot its runs freed went to its next Claude entry at once, ranked behind; on
  2026-12-06 no agy lane claimed for over eight hours while 26 `needs agy` entries waited, every builder row reading its
  shared cap full with no run of its own (agy-claim-stall). Only the open fleet's entries keep one, never a run's own
  `--next`, a finish or an entry needing no feature the peer's line grants, nor an agy step while the owner's own
  publication carries no Antigravity block (its builders refuse those, dispatch-rc's `agy_block_refusal`). The owner
  stops at the lower of its cap and the peer's published one (the peer counts the whole Mac against it), less the slots
  kept; a stop only the landing slot makes holds builds alone, so a landing behind still takes its slot. A peer that
  starts no run within `PEER_GRACE` (20 min) of passes that kept its slot in a row (a claim that dies before its run
  starts is no start) is passed over for an hour; a stale publication, a peer at its own cap, a switched-off lane or a
  record (`run-seed/peer-holds.json`) that will not read or write keeps nothing, and a slot is recorded before it is
  kept. queue.jsonl's `peer-slot-kept` and the no-room line name the peer and the entry.
- queue-no-eat S7: blame and bounds for the ledger queue (`bin/queue_blame.py`, `bin/dispatch-queue`, `limits`).
  Per-`(host, kind)`, `(host, arm:<arm>)` and `(*, arm:<arm>)` breakers fold from the moves log, coalescing S8's
  provisional supervisor `settle` and `finish-result` once per lease; opening a host breaker strikes that host's
  failures from job budgets, clears its host skips and unparks jobs parked on that host's evidence alone, filing a
  `queue-breaker` logbook issue from the second trip on. Past cool-down, the sweep runs a canary probe (`canary-probe`
  for Claude, `vendorlib.preflight` for vendor arms) before claiming, admitting one trial claim while half-open and
  clearing the trial on any end
  (closing on a clean settle, re-opening with doubled cool-down and striking the attempt on failure; fleet-wide arm
  breakers close on the canary directly). The poison rule parks a job after three identical failures across two hosts
  that went on to finish other work, unless the fleet-code rule sees three other jobs fail with the same code inside
  the window (recording `move: "fleet-fault"` and filing `queue-fleet-fault` instead). Exponential step backoff and
  per-host skip, the 6-hour unclaimed
  park (`wharf-runs/queue-unclaimed`), one `ls-remote` per parked branch per sweep pass, the `wharf-runs/queue-ledger`
  switch, 25 live `limits` rows (`dispatch-queue limit <key>`), and `dispatch-queue health [--json] [--store NAME]`
  complete S7. A run's plain `ended` is a good end for the host rings, a landing gate's stop blames no finish host
  (a finish-result line carries its attempt's own class), a poison park's line says so (`park_poison`) so the fold
  trips what the live round tripped, a claim clears `nohost_since`, and the Claude canary probes one login without
  beating the daily job (`canary-probe --no-job-beat`). A vendor canary reads a builder's refusal, a spent quota or
  an unconfigured builder as unread, a peer's `inelig_` word proves no sole host, a park a trip undid in its round
  files no card, a raw arm word folds to its own arm, a same-second put keeps a trial claim's marker, and a failed
  finish tombstone classed `unknown` (claim_final's pre-start refusals) blames no host, live or in the fold. Covered
  by 20 seeded simulation scenarios and store/CLI cases in `tests/test_queue_blame.py`.
- `run-vendor` / `dispatch-queue` / `dispatch` / `check` / `check_ci.py` (`vendor-pending-retry`): `CheckPending` (a
  refused `gh` read or no CI verdict within `--ci-wait`) ends `pending` (`failure_class="wait"`,
  `failure_code="vendor-ci-pending"`) rather than `held`, and `vendor_end_op` requeues the entry as a timed wait
  (`not_before` `1800` s out, at most twice per step, with its work, pin, draw, arguments and sticky
  `vendor_pending_built` resume flag kept across limit/retry transitions and no failure budget spent) before parking on
  the third `pending` end (`report_end` stays silent while requeued and comments once parked or unconfirmed; a person's
  unpark resets the pending wait count). `check_ci.py` sorts refused `gh` calls into fixed shapes (`rate limit`, `auth`,
  `server error`, `network`) without echoing `stderr`. `run-vendor`'s sandboxed merge turn gives `check --only` an `--out`
  and `CHECK_SLOT_DIR` (`CHECK_PASS_TTL=0`, `CHECK_NO_PS=1`) inside the worktree's `.merge-check-<id>` scratch folder and
  unstages and removes it before proving the merge, so sandboxes that deny the home folder's caches, temp parent folders
  or macOS's setuid `/bin/ps` never hold the merge.

- One path still holds on every unattended road: a change to `regatta/board-keys` in the overlay's `bootstrap.sh`
  (`board_keys_change`), the passkey pin boardsign trusts, lands by a person's `/finish` only. It compares the two
  sides' files (boardsign's `committed_words` and every line naming the key), never a diff's text, so a `-diff`
  attribute, a NUL byte or a colour setting cannot hide it; `autofinish landing` reads it too, so the board says
  held where the sweep skips.
- The fleet queue counts hosts once and bounds hand-backs (docs/park-prevention-2026-12-06.md S4, its D3-B). A host
  or lost end spends a step's budget once per host (`HOST_ONCE` in `queue_blame.counted`, which a breaker's unpark reads
  too), so one broken host no longer parks a job that another host could run; every end still counts toward the ceiling
  of ten, and a job only one host may take parks by S7's only-host rule. An end naming no host, and every `unknown` end,
  counts each time, as before.
- A claimed finish that autofinish-run hands back unstarted, for a cause no host waits out, names a code: `stuck-key`,
  `pr-held`, `hold-no-record` or `tip-held` (a `for_tip` refusal of another host's put). Each cause is one host's, so
  the queue counts each code per host (on the tip; across tips for a held pull request or a stuck key) and skips only the refusing host, starting at 10 minutes and doubling
  to at most 2 hours; another host may take the finish at once. That host's fifth parks the finish (class `handback`)
  with the park's own logbook card, which names the code's wake (the queue-stuck card may come first, as on main), bar a `tip-held`, the claimer's own stop record, which holds that
  host off for a week and parks only an entry pinned to it, so the putter still lands it. The sweep proves the wake and
  queues the job again with a fresh count, through `autofinish-run lander wake` (a new read-only verb: the lander key
  reset, the other road's hold record lifted or ended, or the parked road's own unstarted one at the PR's head,
  `lander-hold` off the PR or a record standing under it, read by its label alone (`--label-only`) where another host
  judges a retired putter's park; a draft or no open pull request, which the start's hold lets through, wakes it too),
  with its claim counters afresh;
  origin's tip moving proves the job superseded. A hand-back park stands where its queued entry stood: a run of the
  branch live on a host when it parks, or started while it stands, holds the branch there (`park.live_on`) as that
  entry's `running_on` did, kept by every road that frees the park (a waking put, a build's too, the sweep's wake,
  a proof, a cancel) within `retire-floor` of its last sighting, which that host's sweep writes each pass while the
  run lives; that run's end or its host's sweep finding it over clears it and pins the step there where that worktree
  holds what origin lacks, the host's retirement clears it, and the fleet refuses a retired host's word that would
  set it; a woken finish keeps its place and better rank, bar a `--replace`. A person's attended put (a typed
  `/finish`, or an override) of any tip clears the count and its skips and wakes a park, and a run's start clears
  it too; a landing put of another tip wakes a tip's park, while a pull request's hold and a stuck key outlast the tip
  (a stuck key's park wakes on another host's landing put, a person's or the lander's: autofinish's own sweep holds
  its put while the park stands, left to S6). A landing unclaimed past `queue-unclaimed` while a host holds its tip off
  parks as that `tip-held` (its wake the tip moving), never as a wakeless `unclaimed`. Today's `start-refused` for this
  host's own state is unchanged. The bounds are three `limits` rows, two waits in seconds, `wharf-runs/handback-wait` and
  `-wait-max`, and the count `-park`, read by `dispatch-queue limit` as every queue limit is. A stuck key's own refusal now takes this road
  ahead of stuck-key-requeue's fleet-wide hour: only the stuck host waits, and another host may claim the landing at
  once; a `STUCK_RC` with no code (a road's cap spent) keeps the hour.
- ships-default S2: every build starts on origin's main, and a Claude build's real conflict there goes to the widened
  merge-run road (`run-vendor --merge-run`, a child the job's signal trap stops; merge-hold-heal D1-B), which puts back
  the owner lock it replaced. Two roads lead to it: `base_merge` (fire-merge-main, below), the one road with no
  `--after`, and `after_merge` behind predecessors (the fix round's D1-A). Only what the merge run refuses (exit 2)
  parks in `merge-conflict` with its unmerged paths named; any other exit, a crash's 1 included, is this host's failure.
  A claimed build says `waiting` for its merge run, which leaves the claim's slot out of its own count
  (`DISPATCH_MERGE_QID`), and reads its claim again after it. The merge a merge run made stays though no run follows, as
  its ledger reads the tip merged. A vendor build's conflict is left to run-vendor's own merge, and behind predecessors
  the ship reads then take main's doc; one that fell back to Claude takes the Claude road. With no predecessor a
  conflict beside untracked files starts the run on its own base (a merge run takes a clean tree only).
  The merge run is started in the mode the run itself fires by (an `ask` scope, ship or step starts none), under the
  build's own start floor, and stops with its job, claimed or not; a refused start always waits, and a stopped or killed
  one is tried again on the same main tip. Behind predecessors, the no-pick hold is read on the branch and on main.
  A `started` ledger row names its launcher by pid and start time: a launcher that may still run makes the next fire
  wait, never park, and a pid another process holds now reads as a run cut short. The merge run's nested start passes
  the floor on the one-use receipt its build's floor check leaves in the worktree's git dir (`DISPATCH_MERGE_RECEIPT`),
  claimed or not, and its count leaves the build's claim out on that receipt alone: an unclaimed build's run at a
  raised floor no longer waits for the floor to drop, and a typed `DISPATCH_MERGE_QID` passes nothing. The receipt
  carries the build's priority, so a force build's merge run starts in force's room (its slot over the cap, its lower
  memory floor), never at the plain cap. While a launcher
  works it marks the worktree (`merge-run-live`), and either road's fire waits on it (`run-vendor --merge-live`) before
  reading the lock and open merge its run holds; a zombie launcher, or a row past the run's own bound, reads as gone.
  A gone launcher's mark beside an open merge or a live lock marks the tree left alive (its session may outlive it),
  naming the tip to reset to; the mark is spent once judged, so no later merge or lock is blamed on that launcher.
  A `-raw` backup ref that does not read is an unknown curated state, never no backup, and so is a `merge-base` that
  fails beside a launched record (only a commit the clone no longer holds is an old landing's).
- ships-default S2: neither road merges main into a curated branch (`landed.py curated`, R11: a `-raw` backup, a
  launched record the tip has not moved past, or a ready PR by check_ci's rule; a build's own `check --ci` PR, labelled hold with its mark, is no
  curation). A state that does not read skips the base merge, and a step behind predecessors waits; either road asks
  it only where there is main to merge, so a step that holds main never waits on GitHub. A worktree with a
  merge run left alive starts nothing. A fire-time `After:` line on a repo with no remote is refused for good, as the
  put does.

- A dispatched run's skipper is no longer the session that typed the dispatch (ships-default S3, R12, the owner's D2 A):
  where the send road is not taken, the run has no skipper and its environment names its ship and its scope
  (`DISPATCH_SHIP`/`DISPATCH_PLAN`, `DISPATCH_SCOPE`, on both roads and in the queue's entry, its record's `ship_scope`),
  so its asks go to that scope's skipper on the yard; a scope with no yard names none (its asks the owner's). The ship id
  is `bin/shipid.py`'s rule, one per (repo, Course doc) or per (repo, branch), which helm's net loads; a ship a caller
  names that is no such id (a wharf ship's step) is kept. A typed caller is told in one line who hears the run.
  `--skipper` still makes this session the run's skipper; the fallback line now says only that the send road was not
  taken. `DISPATCH_SKIPPER_TYPED` is no longer written by a typed dispatch without `--skipper`. In a ship the yard
  adopted, the fire's mode is lowered by the ship's, while the run's `DISPATCH_MODE` and its record's `task_mode`
  keep its own word (`helmlib.own_mode`), so a ship the owner raises again later reaches the run.
- `dispatch-queue`: a sweep's `inelig_<host>` stamp carries its reason beside it (`inelig_why_<host>`, one line of at
  most 160 characters, rewritten only when its words change, filled in where an older host wrote the stamp alone,
  cleared with it), and the unclaimed card quotes it; `dispatch --queue` names, for a queued entry this host may not
  take whose needs include a feature, each host the config lets take it and why it has not (`takers:` — its own
  refusal, its fire-time refusal within the hour, a preference, its lane switch, a silent row, `full: B of C slots
  busy` with a builder's own runs and reservations, since a builder counts its whole Mac against its cap, or room),
  a hold every lane meets said once, read from the copies here with no fetch (agy-lanes-idle, 2026-12-07). 35 agy
  steps waited while three Macs' Antigravity lanes sat full of their owners' runs and two refused for a reason
  written nowhere, and the queue line named only the reading host's verdict. docs/agy-lanes-idle-2026-12-07.md.

- A dispatched run asks for no Remote Control session any more (the owner never connected to one): `dispatch` drops
  `--remote-control` from every visible run and passes `--settings '{"remoteControlAtStartup":false}'`, since a login
  whose settings turn that key on opens one by itself (the overlay sets it for one laptop host; the owner's own
  sessions there keep it), a landing's and a probe's included; the session keeps its `-n
  <verb>-<topic>` name, its screen and its window. The run's record no longer carries `rc_name` or `no_rc`, its
  log's `== claude` line says `name "<session>"`, and `autofinish-run`'s lines and notice name the window alone
  (`window "<name>"`); cold_prompt reads both that and the older "window and Remote Control" wording.
- The open-repo rule (builder-open-repos, the owner's of 2026-12-06): `builder-host make` writes a builder's
  `wharf-runs/queue-repos` with every open-scope repo (the core's `open_scope_repos`, less the vault's repo and any
  repo another tenant may hold; on a node, less any the node user has no checkout of) and clones each as the builder;
  a registry or tenancy that does not read writes regatta alone. `builder-host check` and the new read-only
  `builder-host repos` FAIL on a builder missing one, naming it (exit 1, the feature kept), and `yard-node check` runs
  `repos` as root in each running guest that holds a builder. berth offers builder rows for every open scope's repo,
  not Regatta alone. Each clone is made beside its place (`.<name>.cloning`) and renamed in once git ends well,
  so a killed clone is drift and no claim meets a half-made checkout; `yard-node up` sends the owner tenant's opaque
  name (`OWNER_TENANT`), which node-up records as `wharf-runs/node/owner-tenant` and builder-host reads on a node that
  clones no vault (the landing review). A clone in the builder's projects folder that the rule no longer admits (a
  scope turned confidential, the vault's repo, another tenant's) is named and never deleted: make says it as owed,
  check and `repos` FAIL on it, which holds the feature until a person moves it aside (the fix round's D1-A; lstat
  only, as deep as the registry's deepest key, never through a link or inside a checkout; a walk that cannot finish
  is a FAIL from check). A guarded repo (the registry's or the owner's `regatta/guarded`) stays off builders, as the
  vendor fence refuses vendor runs on it; a scope's absolute entries are read against the owner's `regatta/projects`;
  berth offers builder rows only for repos the rule gives a builder (never the vault's, a guarded or a GitHub-less
  one); `yard-node up` sends the owner tenant's name with every tenancy it hands, so a node drops an old one. On a Mac, make
  itself fails on a stale clone and takes the feature off; a finished clone is renamed in as the builder.
  The second fix round's build review: an Antigravity builder's set (and berth's offer of its row) follows the owner's
  routing confinement of its agy rows, the core's `antigravity_confinement`, so no agy build is claimed only to be
  held at agybuild's start gate (regatta alone today); a Mac's stale-clone hold runs whatever the clone steps did; a
  check whose tenancy does not read still walks clones against the registry alone; a node's missing open repos, a
  `pinned` key, an unsafe key and a crashed check are named; an empty open set writes a line naming no repo.
- `dispatch-queue`: a builder whose owner's fresh slot-share publication carries no Antigravity block (or the
  publisher's "no enabled antigravity row" answer) is ineligible for an agy step at claim, said on its queue line,
  and its sweep's `inelig_<host>` word names why on the card; its claim lets go of a preference for the step
  (`prefer_off`), so another agy host may take it (agy-owner-publish, 2026-12-06).
  agybuild's fence gate held every agy build and review there, and each claimed step parked for a person's word
  (ships-default S2 on a yard node's builder). The gate's fail-closed rule is unchanged: a block that holds for another
  reason (a torn registry, a repo's own refused verdict) is still the pre-flight's. A builder's sweep no longer turns a
  held-pinned vendor entry to the Claude road its `only` line refuses. `dispatch-rc`'s `builder_agy_refusal` reads it.
- `yard-node up` grows a confidential scope's node's clones as it does a shared node's (the owner tenant's open-scope
  repos and the untenanted ones) while a login of its `logins` key walks beside the scope's own (the owner, 2026-11-24:
  that node takes the owner tenant's repos beside its scope's). The extras' verdict (`scope_extras`) is judged before
  the expansion; the handover keeps the scope's repos on its login and the owner tenant's on that tenant's logins, and
  no other confidential scope's repo is added, nor one of its own scope the render's set lacks; a node whose own login
  the open repos' Codex hold would take does not expand. With no `logins` key, or no extra login walking, a node never
  expanded keeps its scope and carry list and reads no owner tenancy, as before (an expanded one's way back is not
  built: node-up's shrink guard refuses the render's set while the expanded checkouts stand). `up` now reads such a
  node's `clones.open` too; where that read fails, the scope's own login keeps its fence unless this Mac's tenants
  file is there but does not read. The Codex hold that lets the node expand is judged again after that read.
- Codex store discovery, live-goal lookup and wrapper observations exclude research and council scratch homes.
  Ordinary runs continue reading their recorded login homes; arm-written databases and rollout paths stay unread.

- A picked Antigravity row bypasses the macOS builder credential guard only when its sign-in file exists.
  Fileless native rows retain the builder-file or builder-keychain requirement.

- `build-review park` no longer strands a spawn's branch (council-hardstop-fix, 2026-12-06): a brief whose `.review`
  names a confidential origin has the text the park writes into it (the fix round's section, the cap's D-item)
  re-judged through pickup's `review_brief`, the seed's own scan and judge, and its `.review` rewritten in the same
  commit, so the spawn gate's claim from inside the scope reads a brief its review vouches for. Where the judge will
  not pass it, or the host's registry does not name the origin, no round is dispatched and the park asks, saying why
  without the scope; before, the fix round ran into "not the text … reviewed" and the branch was refused for good.
- A vendor hold carries a code of a closed table (park-prevention S2, `bin/holdcode.py`): `merge`, `sandbox`,
  `scope-word`, `ci`, `cap`, `ask` or `other`. `run-vendor` records it as `hold_code` where the run ends (MergeHeld,
  CheckPending and the launcher's merge wraps name theirs, a builder's own hold is `ask`, and the holds a person must end (a merge run left alive, a merge already open, a check with no CI and no room) are `other`; the rest by the end's words, a redesign only in the
  launcher's own `D<n> redesign`), and the queue's settle and park take it as their code, where
  queue-no-eat S8 said `vendor-held`, `vendor-review-cap` or `vendor-failed`; S8's class (`unfinished`, `unknown`)
  stays the settle's class, and its `failure_code` the run record's and a spent retry's `vendor_next`. A vendor hold's, a job's and a declined landing's park keep the sentence that says why (`park.why`, 200 characters), scanned as the vendor fence
  scans a verdict: one holding a credential shape or a confidential scope's name, or one the scan cannot judge, is its
  code alone, on the park, the settle's words, the moves log and the card. A job park keeps its refusal's sentence, where it
  kept `the job cannot run as put: <code>`; a spent budget's keeps its last attempt's beside the count. `dispatch
  --queue` prints the sentence and the parked card names the code. vendor-pending-retry's park after its CI
  waits is this `ci` park (it was `vendor-ci-pending`, a person's), and the run records `hold_code` `ci` for a pending
  end. A `ci` park names the wake `ci`: it files no card,
  the sweep of the host it names reads the tip's required checks (main's committed rule first, as check_ci reads it, each required check on its own; a
  stale run, a job GitHub never started, or a cancel check_ci's void_cancel reads as no test's is no verdict, while a timeout's cancel is a red), and green or red queues the same step again with the held tip dropped. The woken
  run resumes (`vendor_wake`, handed on as `DISPATCH_VENDOR_WAKE`): the build is on the branch, and its check and review
  loop go on (green: its review; red: its fix round). Unproved after 48 hours, one card asks a person (any host's after
  96, where the park's own host stopped sweeping; the card goes with its mark's own write, never outboxed, so one fleet-wide); a re-put over a woken job keeps its wake count and resume word; a step woken twice parks its next hold for a person. lighthouse's
  hosts page says "waits for its CI" for such a park, and "waits for an answer" only for a park an answer wakes.
  The second landing review: a woken step that builds drops its wake (its resume word never rides into a landing
  or a fix round, and a finish put carries no build's wake); the third pending end's own word is its park's (its
  `ci` wake), never a person's `vendor-ci-pending` line; a required status context whose run still goes on, or whose
  failed jobs never started or were cancelled before any test failed, is no verdict, as check_ci reads it;
  `queue_holds` says a `ci` park waits on its wake, which helm queues.
- `pickup restamp BRANCH --repo PATH`, run from inside a confidential scope, has the text regatta appended to a seed's
  reviewed brief (build-review park's Build fix round and Cap park item, the owner's answer) scanned and judged alone,
  then rewrites the `.review` to vouch for the whole, adding a `restamps` entry; an edit of the reviewed text is
  refused. `build-review parked --read` prints a `wake:` line on an answer of A or B: the restamp, where a seed's review
  stands, then `dispatch <branch> --repo <repo> --person`, for the attended session holding the answer to run, so the
  owner types no dispatch by hand (park-wake-review, 2026-12-06). `pickup brief`'s branch roads are shared helpers.
  `--read` also reads origin's round ref, into a ref of its own it removes, so an answer a run on another host took
  reads taken there too, and prints no second wake line (park-wake-fix, 2026-12-07). A reviewed bare `➤ Answer:` line
  that keel's merge fills in place (a Cap park item park_vouch vouched for) is restamped, the filled line judged; a
  line only a restamp vouched for may change, judged again, the seed's own lines still standing.
- The landed gate (park-prevention S1): a claim with room proves a queued build done before any run when its own
  branch landed (`landed`), or, for an entry an unattended caller put, when a closed unmerged pull request covers its
  known work (`superseded`); an unattended build put on such a branch queues nothing and answers `already landed` or
  `closed unmerged`, exit 0, which dispatch says as done. A person's put is never refused by it, and a person's put on
  a closed branch runs. A brief committed past the landed head, an older copy of the branch in the claimer's clone, a
  held pin and a recorded `--next` never prove it done. `park_spent` shares the read (`landed_or_closed`); a job read
  as neither is read again after `LANDED_RECHECK`. pickup and wharf read dispatch's `proved done, nothing runs` (wharf: a landed step `done`, a closed one raised).
- `yard-node`: a scope node walks its node folder's `logins` key beside its scope's login (the owner, 2026-12-06: a
  second token login on a scope node). A label another confidential scope's login names refuses the render.
  `up` walks such a login only where the tenancy it hands over keeps every repo of the scope off it (`scope_extras`),
  else holds it off the node with an owed line, and names it in `FENCE_HOLD_UNBOUND` so node-up keeps it off its
  fence where the handover does not stand. A scope node's existing `logins` key, ignored until now, is read from this
  change: a scope node with none walks its scope's login alone, as before.
- `lander reset --reset-id ID --if-reset-id PREVIOUS` replays a journalled reset without
  clearing later counts, and refuses when another reset has changed its previous identity. A plain reset
  writes no identity, so prune still drops a reset-only entry.

- queue-no-eat S8 landing review: a landing whose PR stays conflicted past two sweeps (`DIRTY_WAIT`, restack's
  chance) unlands to the lander's wake; only a lander-wake finish park is taken by an unattended put, a person-class
  one (head moved, branch-gone, a spent budget) by a person's alone; a finish stop spends no step budget; an
  outcome-less tombstone converts after a sweep, a failed one under its own words with no second card; the sweep
  cards the park an op made, from one host for `finish-pending`; `park_spent`'s (road, why) keeps main's landed and
  closed-PR proofs, and only a gone branch parks branch-gone; a parked vendor cut keeps its own arguments.
- queue-no-eat S8 review: supervisor-only and retirement death tombstones retain the first retry and same-tip
  death cap when converted to parks. Repeated vendor retries retain their step's earlier build marker. The
  supported `landed` result alias now passes the same completion verification as `launched`.

- queue-no-eat S8 review: first-death finish parks reach the existing same-tip retry, while a second death
  and a refused same-tip person put stay held. Queued local-only builds and failed finish pushes retain
  their provenance. Non-GitHub finishes settle from their owning session's final head verified on local
  main (`none`) or current origin main (`git`), including recovery of older missing-proof parks.

- one-sandbox S9: updated `README.md` to record `hooks/vendorbox.py` composition for `vendorlib.py`, `agybuild.py`,
  `codex.py`, `agy.py` and `orca.py`, `fence.profile` for `renderrelay.py`, and the S1/S6 seatbelt verdicts per arm.

- `pickup seed` judges only the branches its topic can clash with (`collect(..., only=)`), before the seed and
  when it reads back the branch it made, never the whole listing: on a repo of 802 branches and 318 worktrees each
  listing took minutes, so `dispatch --ship`'s 300 s seed timeout failed every seed (seed-fast, 2026-12-05). A
  fresh topic's dry run now takes about 6 s there; a taken topic still refuses.
- queue-no-eat S5 (docs/queue-no-eat-2026-11-16.md): the reservation and the returning host (R7–R10, R16, R18).
  - `mine`, `started` and `settle` name `(job_id, lease_n)` (`DISPATCH_QUEUE_LEASE`, `--lease-n`), and the reducer
    refuses stale or mismatched ones; `takeover` is explicitly refused (D2-A).
  - `dispatch`'s start fence makes one pre-spawn compare-and-swap (`claimed`/`waiting` -> `running`) before any CLI is
    spawned on every start road (`--from-queue` builds across headless/rc/vendor, and `--start --queued` finishes); a
    stale-info rejection retries once, else hands the claim back `queued` with no CLI spawned and no tombstone.
  - Added live limit `wharf-runs/reserve-ttl` (1–240 min, default 30; reader `dispatch-queue reserve-ttl`): any peer
    sweep expires an unstarted ledger claim past that TTL (`expire-reservation`, parking at 3 expiries) while leaving
    running leases to their holder, their host's own sweep, or owner `retire`.
  - Returning host self-stop and salvage (R10): `dispatch-queue lease-check`, `dispatch-rc watch`'s periodic lease
    check, a retired or moved-lease host's sweep, and a late `settled: stale` end stop the local run (`SIGTERM` then
    `SIGKILL`) and push unpushed commits to `refs/wip/<branch>--<host>-<n>` without touching `refs/wip/<branch>`.
    A requeue's or `dispatch --end`'s own end reason stays the record's (`lease_lost_why` says the lost lease), and a
    claim made before S5 (its job's env naming no lease) still starts by its job id and its own claim label.
  - `dispatch-queue list` (text and `--json`) marks running entries unseen past two sweeps as `uncertain`; one
    `queue-host-silent` logbook issue per silent host at `RETIRE_FLOOR` replaces per-claim `queue-silent` cards, and the
    card closer shuts it once that host writes its hosts row again or is retired; shadow
    `would-take` / `came-back` lines log at 30, 45, 60 and 90 min in `queue.jsonl` for D2-B's measurement.
- finish-over-park: a person's attended typed `/finish` now lands a branch whose build sits parked in the fleet queue
  (vendor cap, held, budget, or any non-finish park) with no hand step: `dispatch-queue`'s `parked_put` lets a person's
  finish put (`--person`, refused to unattended callers and `SKIPPER_SCOPE`, keeping the `queued_op_at` replay guard)
  replace any parked non-finish job of the same branch with a fresh step budget; `autofinish-run` passes `--person` on
  `dispatch --queue-finish` only for an attended `--by typed` put; `autofinish-run` treats an rc 3 `busy ...` / `ran ...`
  JSON answer (even with `qid`) as the queue's word instead of `"not confirmed"`: a finish or landing in hand, a tip
  landed or its landing launched, or an answer where a run of the branch may be going (a live or queued build step, another session's queued
  finish, a finish whose end is not recorded, a park whose work is held on another host, which the put never replaces; from the holding host itself it does)
  exits 0 with its own `queued:`, `landed:` or `held:` line, which `cold_prompt.py` blocks on (a typed put's implicit
  `--person` clears no `finish-pending` park before `UNSAID_S`, and an answer read offline from the cached view stays
  "not confirmed", and a launch that parked again says its landing stopped, never read as landed); only an answer where
  nothing of the branch runs (a park, another branch's job on the key, this tip's recorded end) prints the queue's
  reason word for word with the next step and exits 3, so a typed `/finish` runs in the tab; `dispatch --cancel` and `dispatch-queue cancel` cancel parked/ended-parked
  non-finish ledger entries, resolve linked worktrees passed via `--repo` to their primary checkout, and propagate
  unexpected `dispatch-queue cancel` failures non-zero instead of exiting 0 silently (exit 6, before any
  `DISPATCH_CANCEL_CONFIRM` receipt). Any other landing still takes a parked build only at a built park (`LAND_PARKS`).
- Tidy's census skips a typed `--since`, `--all` or `--until` pass, names its file by day-report's own day
  (`DAY_REPORT_TZ`, else San Francisco's), and reads a crashed online lint as unread and an offline failure beside an
  unread online read as failed (S17 build review).
- Tidy writes its daily census after the ledger and the mark, catching any failure as unverified; an overflow
  read that fails no longer holds C9's count or the window's mark; a CRLF issue body reads (S17 landing review).
- Cancellations requested with `DISPATCH_CANCEL_CONFIRM=1` return a completion receipt only
  after the queue and every peer confirm them; pending jobs, outboxes and unread stores
  return 4. Ordinary cancellation keeps its existing exit contract. A journalled lander reset
  carries its identity and a plain one none, which still retires an earlier action's own reset receipt.

- `autofinish-run lander stuck` records a stable episode time, cleared by the existing
  resets, so Helm can distinguish another cap reached between two ticks from the old episode.

- queue-no-eat S8: finish outcomes carry their readied head, pull request, job and lease into the ledger. A launched
  finish waits in `landing` for that head's merge; another head, a closed PR or 48 hours without proof parks it.
  A start that ran no turn queues again. The sweep proves hand landings, parks an unproved missing branch and
  expires only done jobs. Stopped landings keep their gates and the existing capped lander wakes; fix builds get
  their own step budget. Vendor holds and caps are classed, pre-flight fallback settles the same job, and vendor
  failure retries spend its shared budget/backoff without skipping their sole builder for an hour. Confidential
  jobs and their moves stay in their own store.

- finish-two-phase S2 review: hand-over preflight inspects review refs without fetching, replaying or publishing,
  including logged-skip coverage. Unsent rounds stay local; diverged or unavailable remote history refuses
  until the ordinary review workflow synchronizes it. Dry runs and later fact refusals leave the refs untouched.

- `autofinish-run` reads a lost queue claim as `never-started` at `refused` even when the session wrote a
  reply, so a requeued claim can start on the same tip, as long as the run left nothing behind: no closing line,
  ⚠ or launch marker, no login or limit end, no push and HEAD unmoved. Anything else keeps its outcome; the
  lander cases cover both end-reason fields, retry permission and those preserved outcomes.
- Dispatch settles lifetime cuts as `unfinished`, continuing them within the existing two-retry budget.
  A declined landing records its reason on the queue park; owner questions wake on an answer, while
  landing refusals and missing hand-overs still admit a finish put. A missing brief on a proved landed
  tip settles done; other missing briefs refuse for good. The sweep proves parked jobs landed even
  while their branches remain, or superseded by a closed unmerged PR that covers their known work.
  The judge's refusal travels atomically with its built settle, and asks preserve local work. The fresh
  queue handler normalizes older supervisors' `--park` words too, retaining the same budget and answer wake.

- Codex and Antigravity caps run `build-review park`, including on builder rows: one Claude fix round on the
  fleet, then a committed and relayed Cap park item when the round is spent or cannot start. The vendor record
  keeps the park receipt; queue settlement takes the recorded next step or parks with `wake: answer`.
  A refused park keeps the cap and spends no vendor failure retry; a refused end push skips the park. A repaired green
  check on the loop's last round is recorded green, so it can grant the narrow review over that fix; below the cap it
  stays red, so its review is granted.
  The supervisor's generic cap flags preserve receipt-backed fix-round and answer settlements; CLI cases cover
  both vendor arms. An answered cap question resumes on the Claude road, which alone acts on a Cap park answer.
  Sweep recovery also takes a cap's recorded fix round without spending failure budget; clean ends still require
  completion proof, including clean retries carrying an older cap receipt.
- harness's Codex research mode ends its codex (as the arm's user where it has one) when its waiter gets TERM, INT
  or HUP, and fails saying it was stopped, never leaving codex to its deadline (council-hardstop); a stop in the
  slot wait or the box's setup ends through the box's close, and a stopped turn's record still names its files for
  council's F7 scan. A codex that ended by itself before the stop keeps its answer: an exited leader not yet
  reaped (`ps` Z; macOS's killpg answers EPERM there) is never signalled, and either road waits up to the kill
  grace for the wrapper's end and takes back only the stop's own `ending`; a turn that completed and exited 0 with
  its reply before a delivered signal reads as ended by itself too (council-hardstop-fix2).
- A yard node installs its own lookout (node-ask-poll, 2026-12-05): node-up's `up` schedules helm's ask poll, which runs
  keel's 15-minute lookout pass, and arms the lookout where it is not armed, which also writes and loads its watch. A node
  rebuilt from its definition had neither until both were run by hand. An armed node is never armed again, since a new arm
  moves the answers the next pass counts. The config key `keel/node-lookout` set to `off` leaves the arm to the owner.
  A node whose queue is paused (`wharf-runs/queue-repo` off) stays disarmed until the up after the pause, since with no
  queue home an armed pass would start runs on it. `up`'s verdict fails a node with no ask-poll timer, or one disarmed
  without that key or a pause (a key present that will not read counts as off, and says so).
- No landing road holds a gated path for a typed `/finish` any more (the owner, 2026-12-05): the sweep's rules
  A, B, D, E and L start a branch touching the launcher's own files, a repo's `in_place` or its
  `autofinish_exclude`; `held_slice` (yolo and dnd), `brief_held` and `handed_held` hold none of them; `tidy`'s
  own landing neither. The lists now mean review-gate's top tier. Still held: mode `ask`, dnd's money, publish and
  data slice, a binary, an unread diff or config, a fix branch's size cap.
- dnd's public-publish hold reads the branch's own `.helloworld/allowlist.txt` beside the base's (`published()`):
  a new file plus its allowlist line holds for the owner's tap, and so does a line that lists a file the branch
  leaves alone; a line's removal alone does not (the owner's D1-B, no-typed-finish's landing, 2026-12-06: the
  removed gated-path hold had been the only thing holding it).
- Builder routing binds an authorized row to the selected home's email before prompts, with no labels or
  addresses in the shared publication. Nested agy review homes restore the outer login, and resumes prefer
  their recorded account. Orca Codex workers construct their fence and terminal command with the authorized
  `CODEX_HOME`. Research harness fixtures bootstrap the core path for the shared login module.
- An agy run or resume judges its prompt cap, mode, wall and sandbox flag before the live login pick, as before
  the login road, and the guards entry in the picked home after it. A Codex resume with no enabled row runs in the
  native home only: a conversation recorded in a row's own home, the row since parked, is refused.
- When agy's home moves HOME (Linux, a second row), its turn keeps the real home's Python user site and gh config
  beside the git identity. `yard-node up` keeps a routed agy label's home its own when a new route is listed ahead
  of it, so neither label loses its row for an up.

- one-sandbox S7: the Codex adapter's `APPS_OFF` and `ARM_VENDOR_OFF` are gone: an exec run, an Orca worker and a
  research turn read their column of the core's one table (`codex.use_argv`, `codex.off_argv`), and agy's `_argv` its
  agy column (`fence.AGY_USE`). `builder-user` makes the account through wharf's `vendoruser.py`, so it runs from a
  checkout, never a copy in /tmp. agy.py's header no longer says a build never passes `--dangerously-skip-permissions`.

- queue-no-eat S6, the audit: `dispatch-queue audit --no-eat` judges the fleet's store and each scope store this host
  reaches by bin/no_eat.py's rules (N1 a proof on every departure, N2 none from a live state, N3 every put an entry or
  a departure, N4 no lease number twice, N5 no two unended starts of one branch, `cut` a moves-log line lost);
  exit 3 on a finding, an entry from before the ledger's N1 and N2 listed as LEGACY, never failed. Every claiming host's sweep runs it
  at most hourly, after its claim, and writes `queue-audit.json` for `regatta check`; the weekly host files new
  findings in one `queue-audit` logbook issue. A migration's removal of a ledger copy now departs proved `transferred`,
  a second `--replace` over a held one names the one it dropped, an outbox put replayed once the ledger is on takes
  its job (`ledger_stamp`), a kick heard during the hourly audit is claimed after it, a cancelled finish tombstone departs proved `cancelled`, and `moves --audit` names the
  ledger's switch. A builder login writes its verdict and files no card, and a store read from this host's last
  fetch is named in the verdict.
- queue-no-eat S4's landing over account-drain S5: a vendor run's usage limit before any turn, at its pre-flight or
  run-vendor's own refusal, settles `wait vendor-limit` with its host skip, as S5's after-turn limit does, never a
  classless refusal; the sweep hands a claimed vendor entry's `limit` end to S5's limit settle, no budget counted.
- Vendor builds carry the picked login home into their CLI/box. Antigravity conversations retain that row and
  stop when the picker moves to another login; Codex uses the selected persistent per-host home. Node walks
  allocate separate agy homes for multiple routed rows and preserve their individual confinement on repeated ups,
  each folder they make 0700 under a node's umask. A vendor build's live Codex pick meets the scope gate Codex's
  own start applies (a torn registry, or a fenced repo on a row its tenant does not own, starts nothing), and an
  agy run pins git's global config only where its HOME moves, to the XDG file where no `.gitconfig` exists.
  Ordinary harness starts carry the row's home too, Codex checks the live row's ownership for protected
  repos, and resumes retain the original login home.

- The builder coin appends `neon-xhigh` as coin 10 (`gemini-4-neon-xhigh`, xhigh, agy). Every word grammar
  accepts the two-digit coin; positional odds accept eleven places, and older values give the new arm 0.
  Its base weight is 1, including unsized briefs. The owner's 2026-12-05 size defaults move sr-worker's
  Hydrogen 2:1 to Neon High/xhigh and give workers Neon High and both Hydrogens at 1 each. Other weights stay.
  Dispatch carries the arm through vendor routing, agy needs and inherited-mode handling. No live odds change.

- finish-two-phase S2 review: hand-over refuses an unanswered or unreadable round ref, and an unreadable or
  malformed finish-review record cannot borrow logged-skip coverage. PR details must still be open and unmerged
  after the list read. The imported review gate is now covered by `autofinish_leaks`.
- finish-two-phase S2 review: every `UNRUN` command needs a fresh check pass receipt for the exact hand-over
  head and tree. A failed or timed-out `pr ready` keeps its verdict unless a fresh PR read confirms that head
  is still draft or held with auto-merge disarmed; a lost ready response can no longer erase tracking.
- finish-two-phase S2: `autofinish-run lander handover --worktree W --summary CHECK_OUT --body-file REPORT`
  reads the unattended finish's ownership, clean published head, review or logged skip, pending check and live
  protection before recording a verdict and calling `pr ready` with its existing rights. A refused ready restores
  the previous verdict. `--dry` writes nothing; `lander armed --road verdict` stays off until helm's tick carries
  `VERDICT_ROAD`. Verdict records survive the store's refusal-count pruning.
- dispatch's final confidential-scope refusal names, for a direct caller, the caller's folder that put it inside a
  confidential scope, its shell's or its session's (`(asked from <dir>)`): a paste run from a confidential repo's folder
  read as a spawn out of that scope, and the words never said why (overhead-roi's landings, 2026-12-03). No folder
  decided (an open caller's refusal), no suffix; a fired or claimed run's line is unchanged.
- drain-overlay (account-drain S2's follow-ups): `dispatch-queue hosts put` reads a host row's `drain` counts (lifts,
  grants, starved, a rolling day's) as a gauge, keeping only its mode and `unread` in `row_sig`, so a moved count no
  longer pushes the hosts ref (ROW_REFRESH carries it within a sweep); agybuild's own-login gate judges its native agy
  row with `rules.drain` false, as that home may be signed in to someone else's account.
- queue-no-eat S4's landing review: a queued finish whose start ends with no class and no FAILED line of its own (a
  crash) is handed back `host crashed`, never tombstoned; a stopped run's record says why no landing started.
- queue-no-eat S4's landing review, round 2: a build settle answered only `settled: stale` (another entry of the
  branch) hands over outside a queue job as main did, on the spec and vendor roads too; the sweep calls `vendor_end_op` in
  every live state again, so a clean retry whose started word was lost keeps its end; the land-park card names a host.
- queue-no-eat S4's landing review: a fire-path `wait` refusal with no `--wait-s` (run cap, own cap, headroom, a
  login's limits) skips only the refusing host, never a fleet-wide backoff; a bare `ended` word (a person's
  `dispatch --end`, dispatch's fallback, a supervisor started before S4) and a clean vendor record with no word of its
  own keep S3's ended settle, parked for a person; a handed build's landing-only WAITING line goes to the hand-over
  judge; a claimed finish's host-state refusals carry `arm`, `wait` or `host`; dispatch reads the finish spec from its
  last JSON line and says `parked` when a refusal parked the job.
- The vendor steer (account-drain S5): a Codex or Antigravity build stopped on a usage limit (agy's own login judged
  spent on a ceiling, lock or cooldown, `agybuild.LimitsSpent`, or the vendor's own spent-plan words in a failed turn: vendorlib's `LimitStop`) ends `limit` and goes back to the queue with its
  work kept, no failure retry spent (before any turn: the launcher's exit 4 hand-back); the host that met it skips it an
  hour, a ledger job too (a `wait` settle), and a held-here pin stays. A limit before any turn (agy's pre-flight words
  `usage limit:`, or the launch's `limit` outcome) skips its host the hour, pinned there or not, as a pick past its
  limits does. `dispatch-queue requeue --why limit|login` puts a confidential scope's own
  run back into its scope's shared store, claimable by its berths alone (a scope with no shared store is left); a torn registry re-queues nothing and says so.
  `drain put` takes the plan's `vendors` (a weight per vendor, ¼ to 4). buildercoin multiplies the owner's odds by the
  published weight under lighthouse/drain `mode=on`, logs it alone in `advise` (a `steer` row in drain.jsonl), weighs 1
  under `off` or with no fresh copy; the fire path records the weight in force (`steer` in the arm), and `buildercoin.py
  steer` prints what a draw would read. A limit stop after the build turn committed marks the entry
  `vendor_limit_built`, so the next run resumes (a turn that adds nothing is no failure); the quota words need "daily"
  (an older agy's empty-wallet words stay a failure).
- one-sandbox S6's round 1: research and `--probe-wall` refuse a core older than S6, exit 2, never a traceback.
- one-sandbox S6: test_harness's darwin part checks a Codex arm's rows over a council-shaped box with `codex sandbox`
  (no model call): the copy read and written, git run, the staged install read, an earlier box refused, and a box
  made after the rows still readable, the gap that keeps the arm on the seatbelt. The research wall fixture writes
  its run record as council does, and a group-writable record is one more damage the candidate guard refuses.

- one-sandbox S6 review: research's `--probe-wall` is restricted to a verified monthly fences candidate,
  in both the harness guard and the adapter. Ordinary research cannot override empty or broken verdicts.
  Future-sibling probe failures retain the seatbelt, or refuse when its verdict is broken.

- one-sandbox S6: Codex research selects its host's held vendor wall, otherwise the seatbelt. Vendor turns pin
  approval policy never, combine the arm and build feature exclusions, and let Codex's command proxy chain to the
  arm's upstream proxy. A failed door falls back only to an unbroken, freshly probed seatbelt. Records keep the
  actual wall and fallback reason; `--probe-wall` is research-only and a candidate probe never falls back.

- `yard-node up` (`node-open-clones`): `up_clones` and `expansion` now add open-scope repos that no tenant of the
  tenants file holds beside the owner tenant's open-scope repos, still gated by `repo_host_policy` and excluding
  confidential scopes (logins-fenced included), `hosts: []` and repos held by another tenant. The tenancy handover
  leaves untenanted open-scope repos in no tenant on the node (open to every login of its walk, as on the Mac), and
  `yard-node` passes them in `CLONES_OPEN` so `node-up.py`'s `step_expand` admits them once tenancy stands while still
  refusing unlisted repos and malformed or node-own tenancy. Its landing review: node-up records the keys it admitted
  open (`clones.open`) and refuses a later handover that leaves one neither open nor held while it stands checked out;
  a tenant entry account reads as a folder (an empty, `.` or `..` segment) leaves nothing untenanted; a Codex login a
  tenant confines is held off the node's fence while open repos ride; an added row no template takes is owed and left
  out rather than failing the expansion; the tenants file is no longer read as untenanted when a second read fails.
  Its second round: `up` reads the node's clones.open and keeps a standing open key a tenant now holds in the plan
  (`CLONES_KEPT`, recorded while the plan holds it), so that tenant is handed and binds it (closed where it has no login
  there) rather than the node refusing every up; a kept key passes up_clones' own fences (a confidential scope, `hosts:
  []`, a host policy leaving the node out: owed, the owner moves it aside) and node-up never clones one anew; a key
  the render's own rows now name is never loose; clones.open holds only what the current plan admits open and goes with
  the expansion's mark; the Codex hold also covers a tenant whose confinement does not read and a node where an open
  key still stands. Its fix round: `up` reads `clones.open` on every non-builder, non-confidential node `up`
  (non-expanding and empty-handover ones included) and holds tenant-confined Codex logins off the fence in both
  handover branches while any standing open key is untenanted, unbound in the plan, or `clones.open` fails to read;
  `node.sh` also exercises `node-up.py`'s `CLONES_KEPT` handling directly.
  The landing's review: a walk that does not read holds every login a tenant confines (the whole fence where the
  tenants file does not read either), a `clones.open` that exists but does not read is unknown on both sides, and
  node-up refuses the handover and the expansion on it before writing the plan or cloning anything.
  Its third round: node-up records an open key that stands checked out before writing the tenancy that leaves it
  in no tenant, the hand road (`--clone --replace-clones`) keeps the record's open keys its plan still lists, and a
  torn walk holds a shut tenant's own logins. A kept key two tenants hold is bound closed on the node; an owner-held
  key a second tenant takes is still refused until the owner moves it aside (main's rule).
  Its fourth round (the owner's one more cap): a standing open key the plan no longer takes and no tenant may keep
  (a confidential scope, a host policy, the registry, no tenant) rides in `CLONES_CLOSED`, owed on the Mac; node-up
  binds it in a handed entry with no login, takes it off the clones file and keeps it in `clones.open` while it
  stands, so a refused handover never leaves it open to every login or still pulled. The hand road counts a key a
  handed entry binds as no open key, so a typed tenancy that leaves a kept key's tenant out is refused as on main.
  A tenant entry naming a folder inside a repo leaves that repo tenanted. `FENCE_HOLD_UNBOUND` names the Codex
  logins the hold would take were no standing key bound, and node-up keeps them off its fence where the tenancy
  did not stand. A `clones.open` that is not UTF-8 reads as unknown on the Mac too.
  Its fifth round: a hand repair keeps a closed key on the record, a render-only up with no mark prunes the record
  to the checkouts that stand, and a standing key the handover closes (two tenants, or no login of its tenant)
  stays in the plan as a kept key rather than dropping into no tenant; a closed key holds no Codex login back.

- An arm broker that closes stdout before exiting retains its stderr in the startup refusal: a bounded
  collection replaces the process-status check that could lose the diagnostic.

- `check --ci-pending` bounds metadata refresh by the remaining linger and refreshes local-input obligations after
  merging or rebasing. The fallback rereads the current contract and requires a passing result or explicit scope
  skip for every current input before PENDING. A refused PR operation after a confirmed push still judges the local
  inputs and keeps their red, without starting the local fallback when all inputs pass.
- `build-review checked` accepts a successful whole run whose commands were all skipped by scope (`DONE 0/0`),
  with the existing clean-tree, whole-run metadata and no-UNRUN requirements.

- `build-review checked` binds its clean write to the exact round-ref tip whose armed stop it inspected, including
  a local-ref fallback after a failed sync. A newer round refuses the write and keeps the reviewed record and stop.
- `check --ci-pending` bounds setup calls and final head verification once CI is established, using the remaining
  linger and wait windows. Local abort/reset recovery retains its own timeout when those windows have expired.

- `check --ci-pending` stops local inputs running beside CI at the finish's linger, including after CI already
  answered green. An input stopped at that window supplies no pass, even when its TERM handler exits zero;
  unjudged inputs leave the check interrupted instead of a late PENDING or DONE (finish-two-phase S1).
- S1's landing review: a merge of origin/main that only ran out of the window is aborted and read as no answer, never
  FAILED as a conflict; the linger bounds the fallback line wherever the CI road was reached, its inputs' list read or
  not; a confirmed DIRTY withdraws `ci-local-passed` at once, and a cut red judgement keeps PENDING off. `build-review
  checked` refuses a run that read untracked files (`.check-run.json`'s new `untracked`), and pushes its clean commit
  only after re-reading the record and saving it.

- The lander's stand road refuses overruled docs as a dead road with the redo and record owed;
  `keel landing`'s `overruled:` and `unread answer:` lines are final holds too. Rule D carries the reason.

- Tidy keeps repository-limited passes out of the global daily census and publishes a report when review overflow
  findings are its only evidence (S17 review).
- queue-no-eat S4's second landing review: that host-local wait writes no skip where the entry is pinned to the
  refusing host or only prefers it (the preference is released), unless it carries a login's skip, which still skips a
  pinned entry's only host (the narrow round); a host's login refusal (`arm` with its skip) sets no
  fleet backoff; a new refusal replaces the host's old deadline; a warm run autofinish ends for its landing reads as a
  stop, never a counted failure; a claimed finish refused by its host's state is a `wait` (a crash and a failed fetch
  are `host`); the never-started retry keeps its `host` class past the start lock; the hand-over judge's decline
  stays the record's reason unless a next step took the branch; another store's `settled: stale` line no longer hides a confirmed built park.
- `autofinish-run --finish-spec --priority high|force` returns its JSON without raising an existing
  queued finish, claiming work or spending the caller's force mark.
- `dispatch-queue drain put|get|copy` (account-drain S4): the desk's drain plan as `drain.json` at refs/regatta/hosts'
  root, put by lighthouse's `drain apply` alone and validated before any fetch; every other writer of the ref keeps it.
  Each sweep copies it into the log dir (`drain-copy.json`, at most every 5 min, detached; a torn plan copied as torn)
  for account's picks. The put also refuses a host other than `lighthouse/ops-host`. autofinish's week reads a loan by
  held room (`overdraw.lend`) as no tight week, and hands its login to no runner (autofinish-run's own pick logs it);
  dispatch's pick passes `--lend` and words a loan as one.
- `build-review` / `dispatch`: a diverge trip on a branch with no brief (a typed session's branch) now judges D11's
  live-system exception from the branch's own `Deployed:` commit record (`common.deployed` over `base..tip`, failing
  closed when `git log` or the core does not read), while a brief that exists and fails to read remains the owner's, and
  so does any trip where a dispatched build may have stood (`dispatch` writes a `Build-review: dispatched` commit on
  `refs/build-review/<branch>` via `build-review dispatched` at fire time — pushed to origin unless `forge none` — so
  builds with `Review: finish only`, no `review-gate`, or `forge none` leave a travelable trace too; `build_trace` reads
  that trace, a matching brief removal in `HEAD` or `<branch>-raw` since `origin/main` that `gone_brief` could not
  read, a brief in `HEAD`'s tree or the index missing from disk, a `<branch>-raw` holding the brief or origin's
  `refs/build-intent/<branch>`, any unreadable local/origin round ref, plus on a landing round a build-phase record on
  this host or a build-phase round on the round ref; todo-routes-trips D2-A). A briefless branch dated before
  `TRACE_SINCE` (2026-12-13, a week after the trace reached the fleet) counts as a trace by its date: a build an
  old dispatch fired wrote none.
- Vendor checkpoints, the landing review's round: a live turn's snapshot stays local (no hook, clean filter,
  signer or push) and publishes after the turn's trust check; the trust digest covers hooks and code-running
  config keys by value, so a sibling's `push -u` no longer taints a turn. The queue's two vendor holds end
  `died` with a card after six sweeps or an hour; rescue refuses records with no trust digest, skips settled
  ends and unchanged worktrees, and merges its keys into the record on disk. Divergent or conflicting
  snapshots go to a recovery ref and the build starts from the tip; a cut continuation is never restored.
  A signal stop is never swallowed, the launcher's state is written under its lock, a restart owing
  retirement is held, a superseded completion consumes its snapshot, and a setext heading no longer reads as
  a conflict marker (one `CONFLICT_RE`, in vendorlib).

- `.github/ci/share.sh` expands a guarded command, `{ [ ! -f F ] || bash <path>; }`, whose script answers
  `--list-shards` into one id per shard, the guard on each (suite-cap-split / `ci-solid` S2): keel's and helm's check
  line commands, now `keel-<shard>` and `helm-<shard>` on the Linux list and CircleCI's matrix. `whole` still runs such
  a command once, unsharded. `test_shards` covers the expansion, the guard and `whole`, and `test_check` verifies matrix
  expansion when `routing` is empty.
- `tests/test_vendor.sh` (`ci-solid` S2, R16): when `TEST_VENDOR_JOBS` is unset, defaults to `min(6, cgroup CPU quota)`
  via `regatta`'s `hooks/cgroup.py`.
- `tests/test_agy.sh` (`ci-solid`'s fix round): the harness waits stay deadlines a starting run never meets (30, 30
  and 10 s, from 10, 5 and 2), so a loaded runner's slow start no longer fails "starts" with exit 1.

- `dispatch-queue` / `dispatch` (issue loop S10): built-in `landings` need (`--needs landings`) requires a host whose
  `autofinish` landing switch is on (bypassed only on a vendor arm's build, whose finish hands off to a landing host;
  rejected on an `only` host). When no host currently has the landing switch on, enqueueing with `--needs landings` still
  queues the entry instead of refusing and reports the landing-switch hold on output (`elig_hold`).
- `dispatch --ship`'s puts pass the new `dispatch --queue-only`, which refuses (exit 2) a run now that the queue cannot
  take, a clash with another branch's entry of its topic included, rather than scheduling a one-shot (a named default
  peer's ssh road too, while the default `auto` road's put keeps its `--prefer-berth`): two hosts' runs
  seeding one step at once build it once, the loser's row held; and a re-run reads the step on the branch its queue
  entry names, never the loser's newer seed put again. A plain chain's `--next` schedules nothing where a ship seed not
  landed builds the step its next brief names, whatever that seed's `After:` line waits on (ship-queue's fix round,
  logbook #1323 and #1324). A cancelled (done) job of a step's branch queues nothing, so the doc's mark holds the
  step; a seed or a put that does not answer holds its row, said; pickup reads next-guard's could-not-tell refusal as the
  queue's hold; and the session start's seed reaper asks the queue only for a branch nothing else keeps.
- A ship step's fire refuses, for good, a step whose same-doc `after:` step its doc stamps neither done nor superseded
  (`shipqueue.py waits`, exit 6, never a crash's 1), and `dispatch --ship` pushes a step branch origin lacks before its
  put, holding the step when that push fails (pickup seed exits 0 when its own push fails; the landing review of
  2026-12-04).
- A ship step stamped done or superseded on origin's main since `dispatch --ship` queued it is refused for good at its
  fire (`shipqueue.py waits` exit 7; the branch's own stamp, a fix round's, is no refusal); `dispatch --ship` on a host
  with no queue home is refused before any seed is pushed; queue_holds' read ends within its bound when a descendant
  holds its pipes past the group's kill; a same-doc qualified `after:` (`<slug> S3`) defers its step in the plan as a
  bare one does; and a ship note never reads another checkout's doc (ship-queue's build fix round).
- `dispatch --ship` holds a wip (`part done`), blocked or unreadable-status (`in progress`) step whose first branch landed,
  and its dependents with it, rather than reading the landing as the step's end; holds a blocked step's seed with no
  entry, attended too; and `dispatch --cancel` of a ship step says the doc is what keeps it cancelled (its sixth
  landing review).
- Tidy reads paginated review overflow comments, including closed issues, as evidence for later passes; its apply
  pass runs `todo-md lint --online` and saves a count-only daily census for day-report, cut on San Francisco's day.
  Scoped passes keep the open snapshot, and unread sources keep unknown counts (issue loop S17).
- Vendor requeues and automatic retries keep their claim while a completed snapshot's retirement
  publication is owed. Finalization records that failure, deferred queue operations keep the same hold,
  and acknowledged retirement releases the retry without spending it early.

- Interrupted reviews preserve explicit API, usage-limit and process failures for retries; an explicit
  review cap still parks. Relay and priority fixtures exercise the current classifier and refusal gates.
- A claim that ends before starting keeps its branch on the host of an earlier live run, including
  when `mine` promotes a waiting replacement. A timed-out wait releases no peer start until that run ends.
- Build completion accepts the queue's prescribed pending ending for a recorded continuation and the
  hand-over judge's stamp-only exceptions on both supervisor roads. Atomic finishes start at normal
  priority unless explicitly overridden, so a build's spent force grants no extra finish slot.
- Dispatcher preflight fixtures read the current embedded judge; Helm's ceiling fixture records a first
  sight separately from a spent retry, so it reaches the build account gate.
  The dispatcher hand-off fixture waits for its claim receipt before publishing a synthetic start,
  avoiding a fixed-delay race with slower preflight checks.
- `check_scope.py` (evolve-in-place's landing review): a path under an in_place entry the base's own .gitignore ignores
  (`pr route`'s local state: a scope pass's records PR) reaches no suite, as docs/ does, judged by wharf's `pr`
  base_ignores; share.sh's macOS scope names the base as `CHECK_SCOPE_BASE=HEAD^1`. Regatta's records PRs ran the whole line.
- `dispatch-rc trusted` reads a repo whose external-imports dialog is unanswered in that login's `.claude.json` as
  untrusted (answered: shown before, or a Yes), so dispatch's trust road runs `trust-projects` first and, where the
  answer still does not read, fails the run as a host failure, never starting a session that waits at the dialog
  (regatta#1047). Remote Control hosts still wait for trust alone: `rc-hosts`' `trusted(…, imports=True)` is dispatch's.
- A yard node's `link-logins` runs lighthouse's `trust-projects` in every login dir holding a `.claude.json` (the
  default one's beside it in the home folder) on each pass, so a login made after boot gets trust and the imports
  answer within minutes. A pass that changes nothing says nothing; a failure is printed, never failing the script.
- A deferred build hand-over, including the yard road, launches only after its built park is confirmed.
  `ended --outcome built` reports its settle even without a finish spec; a stale or unreadable settle
  suppresses the separate launcher. Queue handler cases retain the confirmed park's successful launch.
- `dispatch` (host-store): a brief's `needs:` line (its leading `---` block) joins `--needs` on every road that
  reads the brief here, a plain dispatch, `--next` and a re-dispatch included; only `pickup seed` and the yard's send
  carried it before. The branch's newest brief is read, so a later step's or fix round's own brief repeats the line.
  A step whose data stays on one host, preferred there, was claimed by another host once that host sat at its cap and
  the preference lapsed (2026-11-30); a need on that host's own feature never lapses, so the entry waits for it.
  `dispatch-queue` builds that feature in: host H alone meets `H-store`, with no `wharf-runs/features` line, so every
  host's copy judges it alike (`needs: host-a-store` for `host-a`). A `needs:` line that is not names refuses the dispatch, and on a
  fired one-shot or a claimed entry settles it (`FAILED: refused for good`) and removes its job.
- `autofinish-run` stamps `dials` (`wharf-runs/landing-road`, `wharf-runs/build-review-rounds` for 0-round docs landings,
  and `wharf-runs/landing-audit` on yard launches) onto `finisher-rotation.jsonl` rows and launched yard records so
  `trim collect` and `trim judge` match landing-road and 0-round docs cohorts by dial stamp (overhead-roi S10, R3).
- A shared named node may walk a confidential scope's login (the owner, 2026-12-02: an employer's login may serve
  Regatta and the other open scopes there): `yard-node`'s payload and `add` no longer refuse it, and such a login runs
  the node's open repos only. A shared node carrying a repo of that login's own scope (checked via `scope_of_repo` so
  absolute-path entries hold too) still refuses it, and a scope's Antigravity route stays on its own node. When no
  tenancy handover reads on the Mac, `up` keeps any confidential scope's login off a shared node's `--fence` and
  `--label`/`--mapped` args (sending a lone `--fence=` if nothing remains); `node-up` writes an empty fence and drops a
  prior Claude or Codex walk row for that login with FAIL (an Antigravity row of the node's own stays, inert without an
  agy builder) until tenancy reads and `--label` restores it. With tenancy handed, such a login a tenant on the Mac
  confines is held the same way, as the handover carries no Codex confinement, and every such login is held where a
  tenant's confinement does not read (account's tenant_closed, one predicate with `trim_tenant`; TODO.md [node-employer-codex]).
- `check --ci-pending MIN` bounds an unattended finish's CI wait (finish-two-phase S1, the owner's D1-A): past MIN minutes
  from its start, with the head pushed and its PR open, the summary ends `PENDING CI — …` and check exits 4, no slot held
  and no local line; a red inside the window stays `FAILED`, a job GitHub never started, a DIRTY PR and a run cancelled
  whole still fall back, and a fallback
  line from the CI road is stopped at the window by check's own trap (`PENDING <n>/<m> by the linger`; its local inputs run first, and one not passed by then is
  `INTERRUPTED … by the linger`, exit 75), its slot given
  back. A confidential scope's line, or any checkout the CI road never reached, runs whole. `check --linger` reads the new
  limit `wharf-runs/finish-linger` (30 minutes; 0 off). Refused with `--builder`, `--local` and the local-only options.
- `build-review end --outcome reviewed` ends a loop whose last round found nothing while its check is owed (no `--check`
  recorded), under every rule of a clean end but the green; it vouches for nothing (`covers` says no, no clean commit on
  the round ref). `build-review checked <worktree> --summary DIR` completes it to `clean` on the green a check run's
  folder holds (`DONE n/n`, no UNRUN, a whole line's run of a commit on the branch with the same code), from any session; `gate` passes a reviewed loop, and its own session reopens it with its next round.
- A hard-crashed vendor keeps its queue claim until that sweep confirms rescue publication, including
  untracked-only work and failures before an end marker. Dead-run rescue takes the final-offer road.
  Restarts reconcile pending retirement before selecting snapshots, and already-incorporated snapshots
  record adoption so a completed turn retires them on both restore paths.

- `run-vendor --discard-wip` retires both remote and unpublished local snapshots through the durable
  completion receipt. A failed retirement holds the start until publication succeeds, with dead-worktree
  rescue retrying it; finalization and later builds cannot bring discarded work back.

- `dispatch --account LABEL` (account-drain S3) prefers that login at fire time and walks on when it has no room.
  Queue eligibility accepts hosts without the preferred login; a usage-limit requeue clears the preference from
  both arguments and account metadata. `--account-pin LABEL` keeps an explicit bind; probes, forced named picks,
  bound work and older queued binds retain their existing rules. New preference entries refuse older claim readers.
  Both named forms take `--account-why`, and the preference's reason leaves with it at that requeue; an `--on HOST`
  call carrying `--login-pin` first checks the peer knows it (exit 3, as for the reason flags).
  A named login on `--start --resume` stays a bind (the transcript is that login's); `--account-pin` refuses
  `auto` and `bound`.
  A preference asks no overdraw (only the caller's own auto does), and clock's gates read `--account-pin` beside
  `--account` (its reason, given twice, a confidential pass's login).

- A diverged hold stays held until a read of origin answers: the sweep keeps it over an unread verdict, a silent origin
  marks a local reason unread, a put from another session keeps it on a typed pin, and `repin` refuses it; held_here's
  origin half is `origin_verdict`, and its fetch writes no FETCH_HEAD (model-pin-why's fourth landing).
- `bin/check --main-red <out>` (finish-red-main; the finish-stops study's D2-B, the owner's pick): a landing whose check
  is red the way main's is red no longer stops. `check_compare.py` runs the red run's UNRUN commands on the branch, the
  red commands on a detached checkout of the branch's base on this host (each through `check --local --fresh --only`),
  and lands only when every failing case of the branch's run also fails on main's (by case, never by exit code; counts
  and every case main's run passed or failed present, a repeated label keyed by its occurrence), the branch touches
  none of the failing commands' files (a module folder for a path under `modules/<m>/`, the scope map's globs from main
  where it names the command, else the whole tree, and the whole tree for a command with a `.` word, map or not; and
  check's own scope must not reach the command), and every
  command ran to a verdict. A red CI line or a command CI's line covers stays a stop: main's protection refuses that
  merge, and no override is taken. The verdict record is `<out>/main-red.json` and `main-red.md`, with a copy in the
  worktree's `<git dir>/claude/`. Every check run now writes `.check-run.json` (host, login, mode, HEAD, base, which
  commands CI covers) and `.check-commands.tsv` (rc, log, command) beside its summary, as `check_ci.py` does for its
  local commands. 55 stops over 43 PRs in 33 days were a red main shared. The branch's run must speak for its whole line: `.check-run.json`
  also names the run's commands and whether it ran part of them (`--only`, `--builder`), and a run that did, or whose
  summary names no line for one of its commands (a CI road's FAILED run ends before its UNRUN lines), stops. Main's
  scope map is read through a link, as check's unattended road reads it, and names a command with no path word by its
  first word, as check_scope.py does; an `--main-red` under `nohup` keeps its hangups ignored. What it lands today is
  nothing (the landing review, probed): regatta has no scope map and every command CI's line leaves out holds a `.`,
  and the overlay has neither map nor modules/, so check's scope runs every command there (TODO.md [main-red-yield]).
  A run with UNRUN lines needs `--hand-failed <command>` (each whose hand run failed) or `--hand-all-passed`, and a
  named one that passes on the compare's rerun stops, whatever else is red. A command word that is a glob or brace, a
  redirect, a short flag's attached value, a response file or a `:`-joined list reads the whole tree, and a
  `--flag=path` value counts as a path; the case reader takes node:test's ✖ and ✔ (and ❌, ×), and folds a traceback
  only into unittest's own FAIL:/ERROR: block.
  The rules that need no main run are judged first, so a red that cannot land makes no main checkout; the meta is
  written in argparse's `=` form (a `--builder` partial wrote none), counts tracked changes only, names the UNRUN
  commands, and is read again after check_ci.py merges origin/main; a local input killed from outside reads as no
  verdict, a summary line names its command exactly, and a compare killed outright leaves a checkout the next one sweeps.
- Automatic vendor retries retain their claim until the snapshot reaches origin; deferred retry
  operations cannot replay an unpaid receipt. Resumed turns retire the adopted snapshot even without
  a new mid-turn receipt, and failed retirement publications remain durable for finalization and rescue.
  Reading a side ref grants no replacement lease until adoption succeeds or saved work is explicitly
  discarded. Merge drivers install before a restored turn captures git trust. The record-reader fixtures
  now pass the vendor run record and verify snapshot recovery without rewriting the brief.

- Vendor snapshots handle file/directory and directory/symlink replacements without recursively
  staging protected children or following a replaced directory outside the worktree. Existing submodule
  pointers, staged deletions and the builder's own index remain intact. Restoration accepts replaced tracked
  directories while preserving ignored local files; both vendors cover these cases.

- `yard-node up` clones on a shared node each repo of a scope fenced by its logins whose `berths` name the node
  and whose own registry `hosts` list names it too, held by a handed tenant (`hosted_fenced`): the registry's word
  for what a per-Mac `carry` line said; berths alone still add nothing (logins-fenced-yard).
- A node's `yard-link.timer` pass (`node-up.py clones`) runs the overlay's `--config` again where the overlay's clone
  moved since its last run there (`regatta/.config-at`, which `up` writes too), inside `up`'s put-backs: the node's
  pause, its own walk, never the Macs' kick keys, and this node's own `wharf-runs/features` rows as node-up last
  wrote them; bounded, one at a time with `up`, a failure said once. `yard-node words` also pushes the Drive vault's
  `regatta/fleet/` values into each node's config dir at the same path, by the word list's rules (hash-compared,
  0600, never over a later edit there), the vault read in a bounded child (config-on-move, 2026-12-02).
- A landing red the way main is red on its host waits on one card (red-main-card, the 11-30 sitting's D3-A parts 1-2):
  where `check --main-red` stops, `bin/main_red.py compare` judges the red main's by check_compare's own case rule
  (never its touched-files or CI rule: a wait, not a land), opens one helm card and fix brief per repo, host and
  command, and ends on an ⏳ line; health's `main_red.py refresh` clears a card once its command passes on main there
  under the card's login and mode (or main's line dropped it), and the lander's new `main-red` road (one start per
  branch) re-puts each waiting landing. Only a host with a refresh in the last 26 h waits; a card past 48 h, and any
  other `main-red` wait, is bound by the tick's raise. A repo's AGENTS.md
  `- check-needs: macos,host-config` on main is every entry's need, judged by the claiming host itself: `macos` on
  Darwin alone, `host-config` while lighthouse's health veto does not withhold it. Only the autofinish-run landing's
  own session waits on a card (a typed `/finish` records no stop the road re-puts), and a failed git read of
  AGENTS.md holds the repo's work at the claim (the put still queues it) and is asked again, never cached as no
  declaration. A branch whose check ran before /finish's rebase is not stopped for cases main added since its fork.

- Vendor snapshot publication uses an explicit remote lease, so a returning dead host cannot
  replace a successor's work. A conflicting snapshot stays on a separate recovery ref. Saved
  edits merge over unrelated descendant commits and dispatch's `--after` merge, preserving the
  advanced tip and holding on conflicts. The checkpoint helper joins both autofinish gate lists.

- Vendor builds checkpoint uncommitted and untracked work to `refs/wip/<branch>` during long turns and
  on termination, through wharf's existing side-ref push lock and cadence. A temporary index leaves
  the builder's HEAD and index untouched; protected paths and conflict markers remain fenced. A cut
  continuation is saved before its reset. The record and end line name the snapshot and its file/line
  counts; failed publication keeps a local ref for retry. The queue sweep rescues dead vendor worktrees,
  and the next build restores unfinished work by default, with its source in the prompt (`--discard-wip`
  opts out). Codex and Antigravity cases cover spacing, caps, signals, crashes, continuation cuts,
  cross-clone restoration, exclusions, unchanged indexes, renames and failed publication.
  Vendor requeues skip Claude's cut-turn commit and brief rewrite; a deferred queue entry waits
  for its stopped vendor's snapshot to reach origin before another host may continue it.

- one-sandbox S5: `bin/renderrelay.py` compiles each render's macOS wall with `fence.profile()` (deleting
  `wall_profile()` and `default_deny()` so one seatbelt compiler remains), splits read roots (`roots`) from
  writable output roots (`out_roots`) in `plan()`, scrubs Chrome's environment (`_chrome_env`), adds
  `renderrelay.py serve`, `arm_chrome()` (headless shell only), and `ArmBroker` / `arm_broker()` (staging
  `chrome-relay` read-only at `box/.relay/chrome-relay` and tearing down the user's process group cleanly on exit).
  Enables the relay for Codex builds (`vendorlib.py`, `run-vendor`), `codex` and `agy` harness runs (including
  Codex `research` non-review arms on their own user, passing `Box.relay_env` into `research_argv()`, and stripping
  inherited relay variables in `codex.child_env()`), and Orca's Codex
  terminal (`orca.py` via `Box.command(..., relay=...)`), loading `renderrelay.py` through shared
  `lib/renderrelay_path.py` while keeping `lib/core_path.py` identical to `wharf`'s copy.

- queue-no-eat S4: `dispatch` (`fromq` builds and `--start --queued` finishes) passes `--cls`/`--code`/`--wait-s` at
  every `FAILED:` and refusal site, and `dispatch-queue refused` settles ledger entries via `settle_op`/`ledger_settle`
  while keeping legacy `op="refuse"` for non-ledger entries (`--start-held` records `until=0` so unblocked entries can
  reclaim at once). Hand-over is judged before `ended` (`_classify_build_end`, `yolo_judge --finish-spec`,
  `run-vendor --handover-spec`, `autofinish-run --finish-spec`); a `built` settle atomically records the finish landing
  (`ledger_to_finish`, preferring `ran_on` when unpinned and stamping `freed_at`), takes `--next` (`ledger_take_next`)
  without replacing a running entry, or parks (`land`). `after()` settles live previous-run wait timeouts as `wait`
  (`prev-running`); owner waits park as asks, `DISPATCH_MAX_H`/`MAX_S` cuts retry within their unfinished budget,
  and `cap-review` parks as `unfinished`. Both `dispatch` and `dispatch-rc` (`JOB_ENV`) drop `DISPATCH_QUEUE_JOB` and `DISPATCH_QUEUE_SPAWN`
  from child sessions.
- queue-no-eat S3 leftovers: fire-path `FAILED: refused for good` settles as `job`; `mine` refuses claimed/waiting jobs
  holding `replace` (settling `wait`/`replaced`, unreserving, exit 3); `_sweep` files R18 `queue-parked` after
  `LAND_PARK_BOUND` (3600s) and settles claimed/waiting entries whose run record is `ended` as `host`/`unknown`;
  `park_spent` `no_origin` ignores foreign hosts; `outbox_ops`/`flush` handle valid non-dict JSON; `stale` counts
  ledger refusals; `branch_elsewhere` and `cmd_branch_word` ignore `DONE` ledger jobs.
- S4 completion proof also checks the current clean HEAD and the final reply when a landing cannot start;
  dirty, unpublished or unread completion parks as unfinished. A vendor record cannot lend its tip to a later
  HEAD, including through the proof fallback, and a finish spec reads origin back after publication. A supervisor lost before its completion settle
  leaves an unknown end after one sweep, never a built park; a stale or unreadable settle launches no separate
  landing. Handler cases cover cancellation, retirement, the spawn gate, dead runs and an answer held as a replacement.
- Capacity, memory, floors and pre-start login limits settle `wait`, preserving the job's failure budget;
  broken worktrees remain host failures, and logged-out logins and flagged API errors are arm failures.
  Reaching the old host-failure cap preserves the fire path's explicit class and code on a ledger settle.
- S4's fix round: a claimed finish's final refusal with no class keeps its tombstone, as before S4; a queued
  finish's own wait or arm at its start skips only this host; a build whose finish is refused parks built in the
  same write, never left running; the built park keeps a vendor end's words. A login's refusal of a queued
  finish skips this host for the hour; a direct run's proved end frees the queued entry it marked live; the sweep
  reads dispatch-rc's never-started end reason as a host end; a vendor hand-over stopped by a signal writes its note.
  The login refusal goes to the queue whole, not as the log's FAILED line cut at 200 characters, so the host skip
  lasts until the earliest login's cooldown even when that login's row comes last.
  Its build review: a start word's unanswered hand-back (claim_back) is a `wait`, spending no budget, as the start
  lock's give-up is; a default or ask build's no-hand-over note stays its record's reason; a vendor build's cap end
  parks with the vendor record's words, so its card names the round record.
  Its second round: a fire-time `mine` left unanswered (queue_unsure) is the same uncounted wait, and a queued
  finish's start traps its signals, so one stopped by a signal is handed back (`host signal`), never tombstoned.
- The host policy's readers (scope-hosts-readers): rc-hosts, blueprintlib's `hosts_of`, yard-node's `registry_owed` and
  builder-host's printed registry row read the core's `repo_host_policy`, so a registry without the open repos' `hosts`
  retires no Remote Control host and refuses no blueprint host, and `berths: []` admits nobody. berth keeps an unread
  hosts ref 10 s, drops rows a day old and counts `wharf-runs/features` hosts; dispatch-queue ranks the dispatch host
  first in an unordered fleet for the berth preference and the kick hold-back (`berth_rank`); yard-node reads no owner
  tenancy on a confidential scope's node.
- `check --ci` reads a PR's `mergeStateStatus` (a read of its own, on a ready PR whose main moved and in the wait while
  no required context reports), so a PR GitHub reads DIRTY (it conflicts with
  main, and GitHub runs no CI for it) is said at once rather than after the 120-minute wait and a whole local line
  (four issue-loop runs were cut at their lifetime so on 2026-11-29). Where the caller owns the branch (check's mark,
  a hold note or /finish's curation, never an unheld launch) check takes main once and waits on the new head: a curated
  PR is rebased onto origin/main and pushed with a lease on the head it read (undone on refusal, kept when a timed-out
  push's `ls-remote` cannot tell), a build's PR merges main as on its start;
  a conflict is aborted and named, FAILED; `--ci-no-merge` reads it as `FAILED main moved;`, the prefix run-vendor prepares again on. Anyone else's PR takes the
  fallback (PENDING under `--builder`) with the DIRTY reason named. A required run cancelled whole (every failed job
  `cancelled` by a person, a newer run or before any step ended, check-linux's empty-log suites; one GitHub cut at its
  timeout-minutes, by its annotation, stays red), once every other required context has ended, is no CI verdict, never FAILED: PENDING under `--builder`, the stated
  fallback otherwise (dirty-pr-ci-wait).
- dispatch's `--after` merge and run-vendor's merge of main install the clone's union and keel merge drivers first
  (after-merge-drivers), with wharf's `list-merge install`, as sync.py does at a session start. A builder clone no session
  opened had neither, so a seed's `Routed:` line and a landing's `Status:` line, adjacent in one plan header, conflicted as
  text and the fleet queue dropped one-sandbox S5's seed twice (2026-12-01), where an owner's clone merges them clean.
  Quiet: a failed install is no stop, the attribute then merges as text, as before. run-vendor already settled a
  header-only conflict through `planmerge.settle`; the drivers spare a mixed conflict's header the merge run and merge
  TODO.md and CHANGELOG.md by item, so an item both sides edited differently now conflicts there, as in an owner's clone,
  where git's union kept both copies. The first install on a clone writes its shared git config, which can hold a sibling
  run's agy turn once (issue [builder-clone-drivers]). Cases in `test_after.sh` (a driverless clone's header conflict: FAILED with no
  install, clean with it) and `test_vendor.py` (the start merge leaves the clone's keel driver set).
- A landing lives 16 h, a build 8 (D3-B of docs/finish-stops-2026-11-30.md: 30 of 59 check-wait stops were cut at 8 h).
  autofinish-run starts its /finish with `dispatch --start … --life finish`, and dispatch ends such a run at
  `DISPATCH_FINISH_MAX_H` (default 16) on both roads: the headless watchdog and dispatch-rc's watcher, which now reads
  the run record's `max_h` (a record without one is `DISPATCH_MAX_H`'s, 8). The record says `life: finish`; the log
  lines name the variable that set the cap; the end reason stays `max lifetime …`.
- The queue test shard runs as two Linux jobs, `queue-1` (test_queue alone) and `queue-2` (its other six
  suites), and check-linux's suite step takes 60 minutes, its job 70 (queue-halves): the slower self-hosted runners
  ran the whole shard past its 40-minute step. Both halves keep rabbit-holes S8's 110-minute step (job 120), in
  check.yml's twin `suite` and `nightly-linux` jobs too.
- `autofinish-run` kickstarts helm's backlog job at a landing's end on the backlog's host (where its plist is in the
  login's LaunchAgents and `weekly_host("backlog")` says run), so a doc's next step need not wait the hour (backlog S4); a board land kicks it too.
- The `/pickup` skill checks a repo's open logbook `bug` issues beside `TODO.md` when no branch fits and `todo-md route`
  says `issues`, and routes follow-ups found during pickup through `/todo` (the issue loop's S4).

- `check --ci` runs 220labs.dev's private-word scan, `python3 scripts/private_words.py`, beside the CI wait: it
  joins check_ci.py's `LOCAL_COMMANDS`, since its word list (helloworld's) lives outside every repo and no CI job
  can read it (private-word-scan, 2026-11-27). Before, the site's scan ran nowhere. A vendor build (`--builder`)
  skips it as landing-only, as it skips the publish gate: the vendor user has no word list.

- `build-review` (rabbit-holes S8's fix round, 2026-12-01): a landing meeting a build's unwritten split exits 5,
  the owner's Redesign? road, including after committing its own fixes. Finish-phase `split` and `end land-split`
  require a recorded round from that session's finish loop; the takeover end that kept an empty loop open is removed.

- A board land refuses a PR no `pr ready` curated (a `WIP:` title, or a tool's hold note in its body), and exits 4,
  `unclear: …`, where `pr merge --board` gave no refusal headline (a crash, a timeout, `pr: merge unclear`): it may
  have merged, so no `refused` row is written and the board says it could not tell.
- A board land reads the keel's `merge: no` from the PR's own body too (the mark `pr ready` writes for a keel-held
  launch), so a land pressed on any worktree of the branch, on any host, is held, never merged; its record and log
  writes after the merge never change the land's exit.
- `shipqueue.ship_tier(text, read)`: the tier a Ship: brief's step holds in its doc, which `fired` and review-gate's
  plan both read. test_ship's non-UTF-8 path case builds its branch by plumbing, as APFS refuses such a file name.
- `handover.facts` reads a changed docs/ file holding a `keel choice` scaffold blank as open, as autofinish's landing
  does: the handed and yard roads read that list alone, so a done build carrying a blank doc no longer hands over.
- `test_check.sh`'s workflow model expands a matrix whose keys or `include` are expressions, reads a job id holding a
  hyphen and text with expressions inside it, so it judges the nightly's Linux jobs one per suite: a heavy id on the
  lane's labels plus `.github/ci/linux-fast.json`'s, any other on the lane's plus its `rest_labels` (the lane's alone where it has none).
- dispatch denies a Claude run `gh`'s writes, no longer every `gh` call: `Bash(gh:*)` left its literal `denied=(…)`
  line, and after the path fence it appends wharf's `hooks/run_gh.py claude-rules --core … --repo …` (each verb by
  the command's start, after a space and by a path, and the registry's gh fence for a run outside a confidential
  scope). A list that will not read, or a registry or core that will not, denies all of `gh` as before, said in the
  run's log. A Codex or Antigravity run never receives the list and stays denied every gh call by checkpoint
  (runs-gh-split S1, 2026-12-01).
- The lander's stand road reads autofinish's own scaffold-blank hold (`_open_d_items`) as the owner's, DEAD_ROAD_RC,
  whatever keel's stand list says: an answered scaffold with a blank row, or an unfilled one the list omits, no longer
  spends a relaunch the same hold stops.
- `dispatch --ship`'s build review: `fired` keeps a brief's principal `Tier:` line (the doc raises a tier, never lowers
  a principal one) and rewrites the line blueprintlib reads; an absolute `Ship:` doc is read in the step's worktree;
  `project_of` reads keel's `| project` column; a refused put holds every step its branch names; the plan's fetch prunes
  gone step branches; `--ship` refuses `--person`.
- `dispatch --ship`, its fifth landing review's second round: one branch whose brief names two steps is the first
  step's, and the second puts nothing; an `after:` naming a doc moved to `docs/record/` reads it there; a re-put seed's
  brief is read from origin's tip where it holds the local one, and origin already holding the refreshed brief is
  agreement; a fenced `Steps:` line names its step, as keel reads it; a plain line at a carry note's indent ends it.
  `queue_holds` stops a list past its timeout as a whole process group, so no fetch goes on writing the queue clone.
- `dispatch --ship`'s fifth landing review: a seed put again has its brief's `After:` line made the plan's first
  (`pickup brief --no-route`), so a predecessor seeded anew never leaves it waiting on a gone branch; a `Ship:`,
  `Steps:` or heading line quoted in a fence or an indented block names no step; a set's entry is the shortest
  same-date prefix that links the component, as keel reads it; a dependent held behind a refused put names that
  reason; next-guard's "could not tell" keeps off the cap's waiting words, so helm never re-fires a ship step's seed.
- `dispatch --ship`'s fourth landing review: a ship step's tier is read at fire from its step in the doc as the
  worktree holds it (`shipqueue.py fired`), so a step an earlier one raised runs at the new tier; a ship step's `--next`
  on the very seed brief its run started from schedules nothing, matched by the brief's stored blob (a CRLF brief
  included); a torn local store holding one of the ship's own step keys refuses the ship; `shipqueue.py queue --json`
  needs `--dry-run`; `pickup seed --dry-run --base-origin` names origin's main as the base.
  A plain branch `--ship` took over as a step (a hand seed, an old `--next` chain) has its `--next` refused when
  its next brief names a step whose ship seed already waits on it (`After:`), so that step is never built twice;
  `landed.changed` reads a valid name holding U+FFFD, refusing only a name that is not UTF-8.
- `dispatch-queue`'s `job_label` appends subsecond microsecond digits and the claim attempt count to its `.q` stamp so
  two claims of an entry within the same second keep distinct digit-only job labels (`test_queue_start_retry.py`).
- Open scopes without `berths` admit all fleet hosts, including nodes present only on the cached
  hosts ref; retired rows are excluded, and builders stay eligible for Regatta alone. Missing repo `hosts` inherit
  scope policy, and explicit lists still narrow it. `yard-node up` expands a non-builder node's clones to
  the open scopes' repos the owner tenant (the one holding lighthouse/vault) holds, through scope-anywhere-2's one
  tenancy handover: the owner tenant goes in `TENANTS_HANDOVER` trimmed to the expanded set, under its opaque name and
  with the confinement of an Antigravity route it alone confines, and the plan rides beside it on stdin
  (`CLONES_HANDOVER`, never argv). node-up writes the handover before the clones (after its host row) and the plan only
  once it holds every clone the plan adds, cloning the added rows itself (the clone unit is never re-armed); unread or
  linked tenancy, a tenant of the node's own or walk-level tenants refuse the expansion alone (FAIL; the rest of up
  runs), a refused expansion still hands the render's tenancy (refused on a node an expansion wrote), a plan adding nothing
  beyond the render's set takes a never-expanded node back to nothing and an expanded one back to that set (its mark
  removed), a node not yet cloned takes its plan at the next up, and an added repo no login of the node may run is left out. The render's own scope and carry rows stay binding (a carried repo of a scope
  fenced by its logins whose berths name the node included), and a confidential scope, one fenced by its logins too,
  never inherits the fleet. It writes queue-repos only when explicitly configured (an empty fence as `--queue-repo=`),
  and `add --like` no longer copies a queue fence. Builder clone sets remain unchanged.
- Every road that rewrites a held pin keeps a diverged hold over a verdict that proves nothing about origin's branch
  (`keep_diverged`): a run's end, a guarded resume and a scope's migration as the sweep did, and a verdict read while
  origin has no such branch (a landed branch GitHub deleted) is marked so (model-pin-why's fifth landing).
- one-sandbox S4: harness's research mode (the council's Codex arm) raises its seatbelt through the core's vendorbox
  `Box` in place of its inline composition; the proxy now starts after the box is shared and the CLI staged, as
  council's arms always did. test_harness gains a two-process case: an arm's box under a council run root, made
  before or after a build's start, lies under a denied row of the build's.
- `build-review` (rabbit-holes S8's landing review, 2026-11-30): a split-road trip whose round's check is not green is
  the owner's Redesign? (exit 5), as D11-B lands only what passes; `split --phase finish` asks `end`'s move check before
  it writes, so a refused land-split leaves no committed step behind, and that check passes the files of the doc's
  keel set the split's own commit stamps; a landing round refused for an unwritten split reads its own report first,
  and an S1 or a `Reversible: no` choice there exits 5; a build's clean trailer names its doc beside its steps, and a
  split stands only through a clean of its own doc's steps; an F split with no findings in its trip round names rule F;
  `narrow`, `cap-action` and `end`'s refusals after a split-road hit name the split it owes.
  An `end --outcome land-split` refused because its log would not write is ended by a retry, on the split trailer
  it already wrote, never a second.

- The checks a session started are stopped at its end (orphan-check-slot, 2026-12-01): a finish's nohup'd `check --ci` outlived
  its session by 11 h holding a check slot. Every end of a run (dispatch-rc's finish(), and `dispatch-rc stop-checks`
  on the headless road) SIGTERMs, by pid, each wharf-runs check on the run's worktree whose `--out` lies in that
  session's own scratch folder; check's traps write INTERRUPTED and give the slot back. Another session's check, or one
  whose `--out` names no session, is left alone, and so is every check of a session that lives on: in another run, or
  in a claude a person resumed by its id (a live pid in any login's session registry). The cap's end stops its spared
  check too. working_under now finds a session's tasks on a Linux node (Claude Code's temp root, no longer `/private/tmp`).
- `autofinish-run`: the rotation row's `main_red` holds this run's compare verdict and counts (`main_red_of`), null
  when the run made none.
- The yard road leaves a branch with board feedback waiting in an intake to `/finish`, whose step 4 runs `ask apply`;
  `held_here` reads a sibling's intake with a cut byte replaced, as keel does.
- A builder's local-input bounds run while CI waits, rather than at its later verdict. If a watcher thread cannot
  start, the input is bounded synchronously. Timeout and signal cleanup also kills TERM-ignoring children after
  their parent exits, so a stopped check leaves no such input running, and the helper's own last wait is bounded, so a
  signal with no watcher thread ends it. A local input already red on the tree stays FAILED when CI then gives no
  verdict, never PENDING; one killed from outside (a code below 0) is no verdict, and one past its bound beside a red is
  said with that red. A second signal mid-cleanup is ignored, so it never skips a group's SIGKILL. Regression cases in
  `test_check_ci.sh`.
- overhead-roi S8, the yard lands: `wharf-runs/landing-road` takes a word per trim size band (docs, lt100, lt300, lt1000,
  ge1000; one word still serves every band), declared in the overhead group with its bounds (`finish|yard per band`); the
  yard lands only a change whose own band (review-gate's, now in `covers --json` as `band`) reads `yard`, and dispatch asks
  `landing-road --band any`. On the yard road a gated path (the base's `autofinish_exclude`, read failing closed, or
  review-gate's gated reading with `review_xhigh`) is /finish's for every builder, Claude's included. A new project-shaped
  dial, `wharf-runs/landing-audit` (0-100, default 0: none), is the audit share: `covers` refuses that percent of covered
  clean loops on either road ("the audit share: …"), drawn from a hash of the loop record's own session id and start, so
  the branch cannot steer it and every host draws alike; `covers --json` carries `audit` {share, draw, audited}. The
  lean and standard presets set it to 20, thorough to 100. A share that does not read audits every loop.
- `bin/wharf`: in mode yolo a gate whose open `Pick: any` item recommends no set waits on the owner, as keel yolo stops on it; an older keel without the mark reads as before (keel-answer-shapes S2, 2026-11-29).
- `bin/check` (check-fallback-load): the `--ci` road's local fallback now asks the CPU as well as memory. A 5-minute
  load average over `CHECK_FALLBACK_LOAD` per core (default 1.5) is no room: no local line, `INTERRUPTED 0/0 by no
  room`, exit 75, as headroom's exit 3 already did. A 4-vCPU node at load 11 with memory to spare had sent two
  landings into whole local lines of 3.5 h and more, one after a `git rev-parse` timed out under that load. No
  reading falls back as before; `--builder` and the local-only options never ask. `CHECK_LOADAVG` stands in for tests.

- hosted-ci-never-blocks: `check --ci` reads a required context whose Actions job GitHub never started (the core's
  `job_not_started`; a run link counts when each failed job of its run never started) as CI unavailable, "hosted CI did
  not start: <context> — <GitHub's reason>", and runs the local line under its slots, on the PR's existing head and while
  waiting alike; a job that ran and failed, a cancel or a skip stays FAILED (in a status's run too, a timeout
  included), and a cause that will not read stays red. A red status whose run is still going (gather's job finishing
  after its post, one job rerun) reads as pending until the run ends, and a later read that proves a never-started job
  clears an earlier red that could not tell. A
  required job queued past `CHECK_CI_QUEUE_BOUND` (600 s) with no runner, on labels that all name a GitHub-hosted image
  (`ubuntu-latest`), is the same; a self-hosted queue (`[macOS, <label>]` included) and a running job are waited for
  as before. `Timeout` and `--ci-wait` `Deadline` in `never_started` (its `annotations` lookup included) and
  `run_going` propagate to `ci-unavailable` instead of turning into a hard failure.
  The fallback after a job GitHub never started runs the whole line (`check: scope — the whole line (hosted CI did not
  start: …)`), so `pr merge`'s `check --verify` finds a pass of every command; a hosted queue past its bound and a
  `--builder` run keep the scoped line, as no landing stands on either. A red stands when its job lookup runs out of
  time (FAILED, "CI was red on this tree, then could not answer"), when a rerun of a red read on this tree sits in the
  hosted queue, when an earlier attempt of the never-started job ran and failed (`jobs?filter=all`, every page), and when
  an earlier run of the context on the same head ran and failed, back to its newest green (a reopen or a draft toggle
  re-runs the head; the landing review's S1); 12 cases.
- `yard-node`'s `userns_read()` compares the generated AppArmor profile against `/etc/apparmor.d/yard-codex` without
  piping `printf` into `cmp -s`, avoiding `dash`'s `printf: I/O error` on stderr when `SIGPIPE` is ignored and `cmp`
  closes stdin early on a missing or differing profile (`tests/node.sh` N15).
- `tests/test_queue.sh` and `tests/test_queue_start_retry.py` (queue-suite-red): the queue clone repack fixture now
  verifies its restored stale `multi-pack-index` with `git multi-pack-index verify` (git 2.20+, below the repo's 2.31
  floor) after confirming the repack replaced at least one indexed pack, and prints `git --version` and `fsck
  --connectivity-only`'s pre-collect rc, keeping all post-collect assertions (including `fsck --connectivity-only`
  passing after `collect()`) intact; `test_queue_start_retry.py` steps `DISPATCH_QUEUE_NOW` between the initial claim,
  hand-back and re-claim and checks `attempts` alongside the new job label so fast Linux runners never flake when the
  zero-sleep "down" retry shape lands two whole-second `.q<YYYYmmddHHMMSS>` labels in the same wall-clock second.
- typed-send's re-landing: a brief's own `needs:` names, which pickup passes on as `--needs`, no longer turn a typed
  dispatch off the send road (the yard reads them from the same brief), and a typed session starting its own ship's
  block with no live skipper on the lease says in one line that it stays the run's typed skipper.
- build-review's `in_place` reads the vault by `pr route`'s judge (review-gate's `vault_route`), never any in_place key: a scope's knowledge home, its in_place git-ignored, takes a PR repo's review, preparation and prose rules (evolve-in-place-followups): landingready's preparation takes
  build-review's `vault_judge` (no judge, or one that fails: any in_place keeps its own road, as before), and dispatch's
  build prompt names the vault by wharf's `pr route`, by its path, with an allow rule for that verb alone.
- A board land (helm-board-ux S5, D3-A): `autofinish-run WORKTREE --by board --signed FILE` lands one ready PR as it
  stands on the owner's passkey, with no session. The new `bin/boardsign.py` verifies the WebAuthn assertion (ES256 through
  `openssl`, user verified, relying party `localhost`, an `http://localhost` origin outside any frame) over canonical JSON
  of the PR's repo slug, branch, number and head as GitHub has them, the press's id and time; against the key the
  overlay's `bootstrap.sh` commits as `regatta/board-keys` on its `main` (in its `config_table`, or `config_values` in the older shape) (a config-dir copy that differs, or a key there
  alone, pins nothing); once per id (`<common git dir>/claude/board-lands`, claimed under a lock; the re-judge takes only an
  id started minutes ago and never refused, and the signed file is removed once `pr` answers). landing() judges `--by board` by that alone,
  at most five minutes old, and then the keel's `merge: no`; mode ask does not hold it. The worktree must be at the signed
  head and the PR (read whole, for `mergeable`) merge clean (a tip that must be rebased first is refused), then `pr merge
  --board` re-judges it. A
  refusal writes no `autofinished` line, a land writes `launched` (an id already landed, handed on again, reads landed).
  `board` is never in BY_WORDS, PERSON_BY or MERGE_BY, and an unattended caller is refused: its REGATTA_CONFIG could name a
  trust root of its own making. The slug signed is the one GitHub's PR names, never the remote's spelling.
  Tests: `tests/board_cases.py` (from test_autofinish_run.sh) and `tests/board_fixture.py`, a stand-in authenticator.
- `retire`'s tailnet step keeps a device while an unretired row `H-agent` (or a builder row of it) is on the fleet
  (retire-renamed-row): a row renamed to its agent name runs on the machine whose tailnet hostname is still H, as
  a Linux runner's row does, which only `online` kept on 2026-11-28. A stopgap until removal goes by node id
  (docs/tailscale-rig-2026-11-27.md, S2); it errs to keeping and owes nothing.
- dispatch: a typed session's run goes helm send's road (typed-send; the owner, 2026-10-31: "Send, never
  skipper"). A typed caller with no skipper of its own runs `helm send <branch> --handoff --detach`, on the direct
  road and the queue's alike: the branch is laid on its scope's yard, whose skipper holds the lease and is the run's
  skipper there, nothing is scheduled here, and this session only listens. `--skipper` keeps today's road, this
  session the run's skipper. Where the send road is not taken (a later `--at`, a typed `--on` or `--pin`, a flag no
  sent block carries, no helm, no scope or yard, a branch that is no seed, a yard that does not answer) one stderr
  line says why and today's road runs; a send that crashes stops the dispatch, nothing scheduled beside a ship that
  may be laid. A typed skipper on today's road is marked `DISPATCH_SKIPPER_TYPED` (the plist, the queue's entry,
  the run record's `manager_typed`, a chain's next step), which helm's deaf rule reads. A typed dispatch hands this
  session's checkpoint lock on the branch's worktree to the run (`handover`, as pickup next does), so the run's
  first write takes it, tagged `handover_by: dispatch` so no prompt there takes it back for OWNER_TTL (2 h) from the hand-over. `--skipper`'s own skipper is not marked: it asked to answer. A send that stops once its
  commit may be on origin, or a branch sent already (helm send's exit 6), stops the dispatch. A ship's own start
  (`DISPATCH_SHIP`) never takes the send road, and a repo two scopes list takes today's. A ship's block whose lease's
  scope has a live skipper on this host (read by `helmlib.host()`) names it the run's skipper, with
  `DISPATCH_SKIPPER_SCOPE`, so bin/ask never takes the file road to it. dispatch-queue carries both variables
  (`ENV_OK`, `REC_ENV`). New suite `tests/test_typed_send.sh`, Linux-proven.

- keel-requirements S7 (D2-B, R13, R15): `dispatch`'s build prompt and `run-vendor`'s (`BUILDER_CUT_RULE`) gain the same two
  sentences beside `keel step … done` saying what a builder may drop and how it writes each cut — in a conflict the lower
  priority (`must` over `should` over `could`) gives way and two of the same priority become a D-item; a builder may drop a
  `could`, and a `should` only where it breaks a `must` or the step's size window, never a `must` (leaving the step open and
  parking it on a D-item), and writes each cut with its reason as a `- not met: R<n> — why` sub-bullet under the step, never in
  its status note, which `keel step` rewrites whole. Cases in `test_dispatch.sh` and `test_vendor.py`.
- The issue loop's S6 (docs/issue-loop-2026-11-21.md R7, R16, G5). Every run record dispatch writes carries `why`,
  `{kind, ref, by}` (the new `bin/runwhy.py`, from dispatch's `chain_record`, so the headless, rc and vendor roads
  alike, read from the brief as it fires): the brief's `Issue:`, `Steps:` or `Task:` line, in that order, else
  `none` and the topic; a `--start`'s NAME verb (`finish`) or `work`; `probe`. `by` is the start's new `--why-by`
  (autofinish-run passes its landing's `--by`, any shape dispatch would refuse left out), else `skipper:<id>`,
  `next` (a run's `--next`) or `dispatch`. A brief with an `Issue:` line names its session `fix-<topic>`. The build
  prompt's review loop ends on S2's filer: a defect it confirmed and leaves unfixed goes through `todo-md route`
  and `todo-md file --loop <branch>`, never a hand-written TODO.md line (both verbs allowed for a build).
- A fix branch (topic `bl-bug-…`) lands under its scope's `ops_mode` (autofinish's `ops_mode`: `yolo` only where
  every scope listing the repo that sets the key says so; absent, another value, a torn registry or none: `dnd`).
  `handed_held` judges such a branch by `held_slice` under it, at the start (autofinish-run passes the branch) and at
  `pr`'s re-judge; `held_slice` judges a fix branch's mode launch under the lower of its mode and `ops_mode`. In
  either mode a fix holds past `FIX_MAX_INSERTED` (100) inserted lines, on a diff unread in part, and on any
  symlink. The marker is the topic alone: it survives /finish's curation, and without it nothing changes.
  Cases: tests/test_issue_fix.py (from test_autofinish.sh), test_dispatch's record and name cases.
- The fleet queue's callers settle (queue-no-eat S3): `dispatch-queue` speaks protocol 3, which turns S2's job ledger
  on once every live host's row reads it, from refs fetched fresh. Every road that ended a lease or took an entry off
  the queue now sends a ledger job a ledger word instead of `remove`. A run's end takes its holder's recorded `--next`,
  or parks the job built until its landing's put takes it. A RELAYED end stays relayed, and its answer (the resume op)
  wakes it as the same job; an answer to a live run waits as its replacement. A dead run, a retirement and the
  host-failure cap are host ends and go back queued; a failed start is an unknown end, backed off; the spawn gate's
  final refusal parks. A finish keeps its tombstone, and a put over it follows today's rules with the job carried. A
  cancel is the ledger's own word; an expired tombstone and a gone branch are proved `superseded` and leave from done
  a week later, and a migration's superseded copy is proved and leaves in the same round. The outbox keeps what it cannot send, read or replay in `kept/` with
  a `queue-kept` logbook card. dispatch's new `--person` flag is a person's word on a parked job (refused unattended),
  and a busy parked or landing answer gets its own words. autofinish holds a branch whose ledger job is relayed or parked
  but not for its landing, since the queue would refuse its finish put each tick.
- A vendor build's check never runs the local line once CI is its road (builder-ci-only). Under `check --builder`, a
  CI with no verdict (the `--ci-wait` window, a gh that stops answering, no PR, the helper killed by a signal) ends the summary
  `PENDING CI — <why>` and exits 75, never FAILED; run-vendor ends the build held on it at once, with no retry and no
  fix turn, until the step is dispatched again; up to three refused gh reads in a row are tried again first. A repo with no CI road for
  the checkout (no CI line, no PR workflow, no gh, a confidential scope) still runs its local line, its only check.
  A required job GitHub never started (hosted-ci-never-blocks) is no road either: it keeps the scoped local line.
  The local-input commands (overlay_refs, beside CI) carry their own time: their seconds were stamped once CI's wait
  ended, so a 5 s lint read as 25 to 90 min on a node; under `--builder` one past `CHECK_CI_LOCAL_BOUND` (1800 s) is
  stopped and PENDING, and a signal to the helper stops them too. A red on a suite main's nightly fails too stays the
  branch's: TODO.md [builder-main-reds].
- `check --ci`'s fallback says why (ci-fallback-why). A refused or silent call names itself and its exit code,
  `command refused: gh pr create (exit 1)` or `command could not answer: gh pr checks (timed out)`: the program and
  its verb words only, never an argument past them, so no URL, ref, sha or token reaches `ci-unavailable`. An
  unreadable answer names its call (`CI response did not read: gh pr list`), and an OSError, ValueError, TypeError,
  KeyError or AttributeError check_ci did not expect names its type and line (any other exception stays red, as before) (`internal error: KeyError at check_ci.py:<n> in hold`), so a bug no longer reads as an
  outage. When check falls back is unchanged.
- model-pin-why's finish review: a typed model pin with its reason takes today's road, not main's typed-send road,
  which carries no reason; `held_here` keeps a pending-answers hold when the landing receipt does not read; the sweep
  judges a typed pin's diverged hold again, clearing only its reason; `--account` reads a crashed scope probe as
  could-not-tell, with the waiting words; and a typed login carried without a reason rides with legacy words. Its second round: a put
  that meets a typed pin keeps a diverged copy's hold beside it (`drop_held`), and a reason's 2000 are counted in
  characters under a C locale too.
- model-pin-why's landing review: a requeued entry queued before the reason contract keeps the typed pair its own
  args hold, with the machine reason `legacy typed pin: queued before model-pin-why` (`run_flags`), as dispatch's
  header promises queued entries their old contract; and `--on HOST`'s ssh call, when it sends `--model-why` or
  `--account-why`, first checks the peer's dispatch knows them, so an older peer exits 3 (`--fallback here` takes the
  run) rather than 2 on an unknown option. Cases in `test_builder_coin.sh` and `test_dispatch.sh`.

- Every load_module call outside the suites is gone (Python 3.15 removed it; code-quality S4): a tool that imports the core calls `common.load_source` (run-vendor and vendorreview through vendorlib's), and build-review, harness (a bare copy on a peer has no core), handover, vendorhandover and landingready keep the checked `_load_source` copy; dispatch's `--if-room` heredoc, node-up's control probe and the node payload's sheep read load with the loader's own steps, so a node whose core predates load_source still runs them. test_vendor patches the new loaders.
- The Orca adapter asks for the whole record (`--full`) on every orchestration call where Orca's help lists it
  (Orca 1.4.259 at the latest prints a concise view by default, which left every ship's Tasks unmatched and
  orphaned), and under `--full` a non-zero exit fails the call, bar Orca's unobserved turn start; apply also reads
  task-create's flat `{taskId, status}` answer (orca-taskid).
- `check --ci` takes PR CI in a confidential scope where main says its PR CI runs the whole check line (the owner,
  2026-11-27: "ci yes"): origin/main (else main) holds a `pull_request` workflow and a `.github/ci/line` declaring
  every command of its AGENTS.md check line, each exactly. The branch's own files never widen it; a guarded repo,
  or a confidential one without that declaration, still runs locally, its reason saying what main lacks.

- `hail --kind moved` (lookout-realtime S8, R11): keel's watch tells a session its work moved to a fresh run on
  another host. The file road goes first and always, a line kept for the session's next prompt on this host whether
  its process lives or not (helm's asklib with `keep`, marked `kind: moved`), then the socket road while the session is
  live (a working one through its `--when idle` subscription, which writes no second line); a held post leaves the line
  standing, and no Talk or mailbox road is taken. It names the session by its full id, refuses the sending session's own before
  its line is kept, and refuses `--host`, `--thread` and `--no-file`.
- `regatta tidy --apply` sorts the TODO items and files the takeable ones into the backlog (tidy-pass S7, D3's answer).
  On the repo's weekly host, and only under the week guard, every open TODO.md item goes whole to Sonnet through the
  core's gate (`tidy.todo`, 50 items a call, on the login `account pick` names for the repo) as `auto`, `owner` or
  `stale`. Each `auto` item is filed in the log dir's `tidy/last-report.json`, which `helm backlog` already reads and
  folds into its TODO item, with `auto_since` and `auto_sorts` for a rule that waits for two sorts a day apart. The
  pass starts no build of an item and writes no TODO.md; the report lists each class's ids and the calls' cost. The
  retired `wharf-runs/tidy-todo-starts` limit is gone (`helm/backlog-todo-starts` is the starts' bound). One sort of
  this repo's 385 items measured 8 calls and $1.56 ($0.027 effective). A typed run stays dry and calls no model.

- Concurrent ends of a visible run serialize cleanup and the end record under a stable per-record lock,
  which the watcher's poll save and `--end`'s `ending` writes hold too: the poll no longer saves back a copy
  read before the end record, and an `--end` that meets a run ended its own way writes no `ending` onto it and drops the hold its own push wrote
  (the finish review's picks, 2026-11-26). Other writers of the record do not take the lock yet. The fence walk's
  comparison checks the test fixture's permissions and profile flags, so another suite changing a shared
  temp directory cannot fail it (keel-answer-shapes S1 validation repairs, 2026-11-26).
- overhead-roi S5: `wharf-runs/build-review-rounds` is banded by trim's size bands (docs, lt100, lt300, lt1000, ge1000,
  by review-gate's inserted lines and its docs rule, never trim's `code_added`; a plain number still serves every band)
  and project-shaped with narrow, bar and cap-action (a live value written while they were plain reads as `*:`). Its file
  default is the owner's live cap of 2, with the lane's one round under 100 lines spelt out (`docs=0,lt100=1,lt300=2,
  lt1000=2,ge1000=2`): a host with no live value runs 2 rounds where it ran 3. A judge's or a leak gate's own file never
  takes fewer than the ge1000 word, and a code band never under 1 (the floors, D2-B). `wharf-runs/builder-oversight`
  replaces `trust-vendor-review` for `covers` (per builder family, `all` or a line count; a vendor's loop on a judge's or a
  gated path is never credited); the old key is read only while
  the new one has no value, and its `on` now credits a vendor loop under 100 inserted lines, not at any size. A loop
  latches the full lane, every band it read and its floor path at every round, so a fix that shrinks or grows the diff
  keeps the largest word it read (a first read whose band did not read, a binary, stays unread), prose outside the docs
  lane (an `in_place` repo) takes its code band, and a narrow round pins the cap it was granted at until a continuation
  counts its cap afresh. The gated cap fix's next-step texts name the step that lifts each
  refusal (TODO's overhead-s5-left, closed); a plain `cap-action` keeps a green check recorded on its tip, and
  `--check green` once the key reads stop records the stop (exit 5).

- `autofinish-run` ignores leftover token files on known OAuth rows, preserves explicit caller tokens and uses
  the home-file fallback only when registry lookup finds no row. Pickup's masking assertion reads the assigned
  token inside a child shell, and the node-reader check recognizes fenced token delivery.
  dispatch's visible-run case names Remote Control on an OAuth start, and a caller's token start is its own case
  (the token reaches the run, `--remote-control` stays off); autofinish-run's inherited-directory case tells the
  picker's `pick` call from the cached `limits` metadata read through the same `run_group`. dispatch's guarded-resume
  case pins `DISPATCH_HOST`, which a whole run's earlier part unsets.
- `clock` reads whatsapp-rig's daily ideas job, `dev.regatta.whatsapp-rig.ideas`, as a script job by default, not as
  an agent-run one that fails `clock check`.
- A claimed finish whose branch origin deleted ends on its first claim (finish-gone-branch): a queued tip
  proved landed becomes a launched tombstone; otherwise one failure card names the missing branch. Network,
  authentication and timeout fetch failures hand it back, the origin gate's fetches included, which ended it before.
  The missing ref is final only where the put saw origin hold its tip (`origin_has_tip` in the rights); a put whose
  push failed, or one made before the field, is handed back as before. A typed `/finish` that meets the missing branch
  is told never to `/finish --here` onto its copy.
- `held_here` gives a verdict beside a sibling worktree with no readable `.git`, a torn line in a sibling on another
  branch, a batch an apply took mid-read, or a sibling's intake that will not read or decode. The lander's stand road goes on to the `/finish` when board feedback waits
  in the landing's own worktree, and gives the owner a card when it waits elsewhere, never a wait no road ends.
- autofinish's start rule no longer skips a branch whose only hold is board feedback waiting in its own worktree:
  the `/finish` it starts applies it at G4, and the landing's allow rules name helm's `ask apply` for it.
- `held_here` reads each worktree's git dir from its `.git` (6-20 s a call over 589 worktrees, now under 1 s).
- Rotated pending-answer batches keep a branch's automatic fleet pin until intake is consumed. Feedback's recorded
  branch ownership is checked across local worktrees, so changing a worktree's checkout cannot relocate its intake.
- `tests/test_harness.sh` accepts `TEST_HARNESS_TMPDIR` for sandbox fixtures outside a linked
  worktree; ordinary runs keep `/tmp`. Its stalled-walk cases force a scratch HOME listing, so they
  exercise the timeout even when the sandbox refuses the parent temp directory's listing.
- `rc-hosts`: a host runs at ProcessType Interactive, with no Nice or LowPriorityIO, as every session it spawns
  inherits it (`--check` FAILs a loaded host still at Background); `--capacity` defaults to 2, not 8; and a scope's
  leaves get no host where its anchor has one, the anchor's host counting as in use while any of the scope's repos is;
  such an anchor spawns `same-dir` with a `--settings` file naming its leaves in `permissions.additionalDirectories`,
  so a session may work in any cloned repo of its scope but an `"rc": false` one; `--check` FAILs a loaded host whose
  settings file is missing or changed, and a plain run or the reaper writes it back in place, no session ended.
- The broad-and-silent handlers outside the vendor loop are triaged (code-quality S11): `dispatch-queue`'s two
  stderr notes, `dispatch-rc`'s time zone (a malformed TZif's `struct.error` and `AssertionError` and a deep key's
  `RecursionError` among them, with cases in test_dispatch.sh) and `orca-host`'s plist read name their types; the rest carry a
  `cq: broad-silent` boundary reason. `agybuild.py`, `harness_adapters/agy.py` and `builder-host` are held (D3-A).
- `tests/test_dispatch.sh`: the resume-entry section sets its fixture host explicitly, so guarded resumes
  keep the synthetic laptop pin on every machine and in the separate dispatch shard.
- Harness run/resume requests carry model/login reasons through the Claude adapter; resumed queue copies
  retain both top-level reason fields (model-pin-why review, 2026-11-26). Transport tests cover the source
  projections, and stale queue/dispatch/vendor-refusal expectations now reflect the reason requirement.
- Explicit dispatch model/effort pins require `--model-why`; named logins require `--account-why`
  (model-pin-why, 2026-11-25). Reasons travel with queue entries, scheduled jobs and peer calls, appear in the
  queue and Engine room, and system callers state their own reasons. Normal briefs name an agent tier;
  `/later` and `/todo` no longer prescribe model flags. Retries preserve a recorded reason or drawn arm and
  stop promoting an unreasoned default to a permanent pin. Diverged held work raises a reconciliation card
  naming local-only commits and blocks automatic starts, preserving both tips; a cached tracking ref no longer
  hides a remote rewrite. Existing queued entries and scheduled jobs remain compatible at fire time; odds and arms are
  unchanged.
- A confidential scope's own login on its repo carries a machine reason, so clock's scheduled passes keep firing;
  `held_here` keeps local work's hold when a later origin read fails, and a diverged copy's entry reason holds both
  tips and a count, the commit subjects staying in this host's card event; queue reasons are read in flag/value
  pairs; a blueprint's start row and canary-probe's dry run carry the reasons dispatch sends; `harness resume` takes
  no `--account-why` (model-pin-why's build review, 2026-11-27).
- Pickup's fresh dispatch records its requested login's reason; divergence cards also take precedence over
  dirty work and pending answers, and failed ancestry reads preserve the hold (model-pin-why, 2026-11-26).
- A claimed finish refused at its start for a reason no wait fixes on its tip ends its fleet entry at the first claim
  (`failed`, a `queue-failed` card naming the move first), never back to `queued`: chain_refusal's words but "has not
  ended" carry `Refusal.for_tip`, which `claim_final` reads where this host put the finish (finish-refusal-loop: a chain
  finish of a never-started tip was claimed and refused 2,053 times on one host, each claim taking its slot and a queue
  write). A claim of another host's put judged the claimer's own record, so it is still handed back. The tombstone holds
  that tip for the sweep's and the chain's puts; a new commit is put afresh. A wait's refusal (the run cap, a lock, an
  account, a run not ended, on any tip) is handed back as before. A chain start that lost its queue claim before
  queue-claim-dead (recorded `never-started` at `never-started`, no earlier stop kept) is refused for good, not let go
  as refusal()'s plain road lets it: vault-push's entry is that record, and gets its `queue-failed` card at its next
  claim (a new commit on the branch, or `/finish` typed in its worktree, lands it).
- `regatta tidy --apply` moves this host's stale worktrees (tidy-pass S6, D2-A). A stale worktree is C4's: its branch
  is ahead of origin's rewritten copy and behind it. A move needs this host's own `wharf-runs/tidy-worktrees` line to
  say `on` (a new live limit, `host` shape, default off; a `*:` line reads off). The worktree must be clean, unlocked,
  idle, held neither by the queue nor by a `hold` or `lander-hold` label, and need no untracked or ignored file
  overwritten. Its whole change must be in origin's tip by S5's content test (wharf's `pr` `lacked_by_head`), and
  every commit of it one origin's branch held (stalecopy's history test: a commit never pushed stays). The old tip goes
  first to `refs/backup/tidy/<branch>/<date>` and is read back. The worktree then moves, through a tree write that is
  never killed, and only after it the branch, by compare-and-swap from the judged tip; a worktree that does not follow
  leaves the branch where it was. Each move is listed in the report. Nothing is pushed, no run starts, no start counts, and a pass writes no other host's worktree.
- The build loop's divergence rules take D11-B's road when armed (rabbit-holes S8; the owner, 2026-11-25: set
  standards "so that it doesn't come to me for a wild guess"): the step's first trip continues one more cap by itself,
  and a second trip, or a next loop that did not fall (rule F), lands what passes and splits the rest. `build-review
  split` writes the round's open findings into the Course doc as a new step, `end --outcome land-split` lifts the stop,
  and the landing's verifier reads those findings as that step's (`carried`, `verdict: CARRIED`, never an S1). An open
  S1, a live system or a `Reversible: no` choice stays the owner's `Redesign?`. Three new limits beside `diverge-*`:
  `diverge-road` (split, or ask: every trip the owner's), `diverge-second` and `diverge-flat`; the ratio starts at 2.0,
  S4's measure. Nothing acts until `diverge-mode` is armed, and a vendor build takes exit 6 to the owner's road. Review
  round-2 fixes preserve a carried split across a `/finish` clean end (`source=finish`), block `pre_clean` on an open
  S1, guard `split()` against unparseable Course docs and unknown step IDs, preserve an earlier unanswered `ask` hit
  across mixed replays, require evidence on `Reversible: no` blocks in `owners_trip()`, and use integer comparison in
  `flat_loop()`.
  The landing review's fixes: a split that refuses falls to the owner's `Redesign?` with a `road … road=ask` trailer on
  the round ref, so `answer` and `round` read the owner's answer on every host; `split` reads a brief's steps from its
  `Task:` line as `doc_of` reads the doc (`Run S13 of`, `Build step S2 in`); `end --outcome land-split` takes a split
  another host committed from its section's heading; `compare` counts a landing's own land-split.
  Round 2: a landing's split that would land a gated fix unreviewed is the owner's (exit 5), as fixed-at-cap refuses
  one; a fix round's clean end of the split's own step keeps the carried findings standing (the clean trailer names
  its brief's `steps=`, the split's its `from=`); another host's committed split keeps its section's fixed count and
  heads for the PR body; `cap <wt> --lane` gives run-vendor the lane's cap without a continue's grant.
- `.github/workflows/check-linux.yml` gives `wharf-runs-queue` a 110-minute step timeout (120-minute job): the seven
  queue suites pass in 5175 s on Linux, past the 40-minute default (`TODO.md` `[queue-shard-cap]`).
- ask-resume-road S7: every build's fire reads the answer store through helm's `ask stored`. A vendor build with
  answers waiting takes the Claude road (on a builder row, an entry pinned there by type or login fails with its card);
  the Claude road writes the rows into the worktree before the start lock and names each in the prompt; the run's end
  drops what origin answers. A store that does not read, or no helm, hands a `--resumed` entry back for now and lets any
  other fire go on. `--resumed` is a known queue flag now, so resumed entries are claimed. With no queue home,
  `--resume-entry --answer` makes the run's worktree, writes the row with `ask pend`, then loads the one-shot. A vendor
  run whose builder ended on its RELAYED line keeps its entry `relayed`, and the sweep turns a held-pinned vendor entry to
  Claude when this host fails it only on a vendor need.
- The overlay's own checkout no longer counts as public for Codex and agy (the owner, 2026-11-24: the
  overlay is no public repo): `harness`'s `public_repo` refuses only `projects/oss/` and the folder names
  `wharf-runs/public-repos` lists, so a Codex or agy run, a vendor build and an Orca Codex step build the overlay's work as
  any private repo's, under the same vendor fence and run cap.
- The slot publication no longer holds dispatch's start lock for minutes (publish-lock-convoy, 2026-11-25: on an owner
  Mac at load 15, one `publish_slots` held its flock 105 of 118 s, probing the Antigravity row with two `account limits
  --repo` calls per open repo, and 122 of 141 queue no-room events read "the start lock is held"). A count (`live`,
  `--slots`, busy() in a claim) never probes: it carries the last runs.json's `antigravity` block, `at` and `fence.at`
  unchanged (a stale block still reads stale at agybuild), and waits `COUNT_WAIT` (3 s) at most for the publish flock,
  then counts without publishing. Only `dispatch-rc refresh` probes, before the flock and under a non-blocking
  `.antigravity.lock`, once the block is `AG_REFRESH` (300 s) old; the sweep, the watcher's start and the `publish` verb
  start it detached (`refresh_soon`). The fence and the eligibility loop share each `--repo` read (N calls, not 2N).
  Cases: test_vendor.py's `PublishLockTests`.

- `check` scopes any repo on the workflow through its own map, `.claude/check-scope.json` (check-scope-repos; regatta#159's
  reader rebuilt on today's code): `{"commands": {"<command>": [<glob>, …]}, "untested": [<glob>, …]}`, a key naming a
  command as `--only` does. A command the map names runs when a changed path matches its globs and is a SKIP otherwise;
  one it does not name runs every time; a changed path no glob places runs the whole line, so a stale map fails safe. In
  regatta the map adds to the module rule. Unattended the map is read from the ref the check line came from, so a
  branch cannot widen its own skips; with a map the module rule covers only modules holding a plugin.json on that ref
  whose own suite is on the line, and
  docs/, .github/ and root Markdown are placed only where the map places them, so a plain or branch-made modules/ folder
  narrows nothing. An unreadable map (a dangling link included) runs the whole line, said, and a key naming no command
  is a `check: note`; a map that is a link, or under a `.claude` that is one, is read through it, one level. `.claude/check-scope.json` joins `autofinish_exclude`: it decides what a
  landing's check skips. `check_scope.py` reads it only when its caller passes `CHECK_MAP_SRC`, so share.sh's verdicts, and
  which suites regatta's PR CI runs, are unchanged (208 change sets compared with main's on regatta's own line).

- Dispatch's watch fixture publishes a newer step atomically, so a slow test host never exposes a temporary
  empty queue row (keel-answer-shapes S1 check repair, 2026-11-26).
- Autofinish shares its records path test with keel's stand sweep and documents why a due doc beside code waits
  for the lander's G4 stand outside `dnd` and `yolo`. An unfilled scaffold's `blank` verdict holds rule D
  (ad-hoc-decisions S2, 2026-11-26), and the lander's stand road reads it as a stand that never comes (DEAD_ROAD_RC).
  `autofinish landing` holds a changed doc whose `keel parse` reads blanks, which an unfilled scaffold parses as no item.
- `rc-hosts --owed` says, in one line, when a Mac owes its claude-host sitting: a job there starts claude bare and
  `--grant` never ran, so macOS asks the privacy prompts again after every Claude Code update. Every other reader stays
  quiet before a Mac's sitting by design, and a second laptop went a week so (the owner, 2026-11-25: "make sure this is
  not skipped in the next laptop config"). wharf's sync.py says it at every session start; the overlay's setup and check
  read the same state. `--grant` refuses an unattended caller (the sitting is the owner's, at the screen).
- The builder coin's rows measure what they claim (coin-fixes-2, re-seeding regatta#529's first two fixes on today's
  code). A visible run's row is written by its watcher once its start is known (dispatch-rc's `coin_row`): at busy,
  `never_started: false`, or at its never-started end, `never_started: true`, a row trim drops and no step keeps; never
  at the start, where every run that sat at a first-run dialog wrote a row as if it ran. A headless run's row stays at
  its start (`never_started` null), and a vendor end row says `false` (a new step's vendor run that ended before its
  first turn writes one saying `true`, so its `new` still ends the step's walk). One arm per step: a re-dispatch, a retry, a
  requeue or another host's claim of a step runs the arm its first started draw ran (`kept_from` in the row,
  DISPATCH_ARM_STEP beside the word on every road, `arm_step` in the record); a `--next` (or helm's S2 start of the
  next step) draws its own coin (`new`); a weight of 0 now, or a confidential scope with a kept vendor arm, draws afresh
  (`redrawn`). Each host's builder rows, fenced (a confidential scope's stay, counted; a torn registry sends nothing),
  go onto the hosts ref as `rotation/<host>.json` (`dispatch-queue rotation put|get`; the sweep at most hourly, each
  row at once, detached), which another host's draw reads. The row's once-a-run mark is read and saved under the
  record's lock, as the watcher's poll is since main's record lock. Finisher rows needed no change: a never-started
  finish is voided already.
- `dispatch-queue retire HOST` also removes the host's machines from the tailnet (retire-tailnet, 2026-11-25): each
  device whose OS hostname is HOST (a second registration's `HOST-<n>` included) that reads offline and was unseen six
  hours is deleted through Tailscale's API, with the OAuth client in the config dir's `regatta/secrets/regatta.env`. A
  device online, recent, never seen, shared in, not proven offline, named HOST by its machine name alone or carrying
  another fleet host's name is kept, as is every device of HOST's while an unretired builder row `HOST-<vendor>` stands
  on the fleet, and every other device. No client is one `owed:` line, never a failure; a host retired already
  runs this step alone. `tests/test_retire_tailnet.py`, a stub API on localhost.
- The five existing overhead limits declare their group and current bounds for `regatta limit list --group overhead`;
  their readers and defaults stay at their current values until the overhead ROI readers step.
- Per-repo open-PR work-in-progress brake (`wharf-runs/wip-limit`, mega-tidy D6-A, 2026-11-25): while a repo has more
  than `N` open pull requests (`regatta limit get wharf-runs/wip-limit`, fleet value with optional `<repo>=<n>`
  overrides; `0` or unset is `15`), an unattended start of a new design step (`Steps: S<n>`, `Task: … S<n> … <doc>`,
  `Build [step] S<n> of|in|from <doc>`, or an un-negated `keel step <doc> S<n>`, started by `--next`, an unattended
  caller, or a seed's own first start) stays queued as `held: <repo> has N open PRs (limit 15)` in the cap's waiting
  words (and refuses in those words without a queue home), starting once open PRs drop to `N`. Fix rounds, finishes,
  requeues, resumed relays, mid-step continuations and attended dispatches (door.py's child among them, marked
  `--wip-caller attended`) still go; a Task that leads with work on a started step (Fix, Continue, Amend, Review …)
  names no new step, and a brief read from origin's tracking ref alone waits for the fire's fetched brief; open PRs are counted once per repo
  per decision (`gh pr list --state open --limit 1000 --json number` with `common.token()`, else GitHub's paged pulls
  REST API), and an unreadable count prints one stderr line and lets the
  step go. `dispatch --dry-run` prints the held or go line with the count read. A fired step is judged on its tip
  before fire-merge-main's base merge, whose main files would read as work after the brief. Suite: `tests/test_wip_limit.py`.
- `dispatch host` leaves out a retired host (host-list-retired, 2026-11-25): its hosts row stays on the ref, so the
  seven gone cloud nodes and a renamed runner read "on" for days. The list reads the register's copy on the same
  ref, names the retired hosts in one closing line (and `--json`'s `retired`), and still shows a retired host whose
  own switch holds it (a lane off, or an entry that does not read).
- A start that loses the queue ref's swap no longer leaves its claim `claimed` with no run on dispatch's roads (queue-claim-dead,
  2026-11-25: nine such starts on one host in two days, each relaunched by hand; autofinish-run's own first `mine` is
  TODO.md [queue-claim-finish-mine]). dispatch-queue's `mine` and `started`
  words ask once more from a fresh read when their write loses the lease or a push goes unanswered (`start_retry`,
  a `start-retry` line in queue.jsonl; never on the home's own refusal), and a second loss exits 4 as before. dispatch
  then hands the claim back (`claim_back`: `refused --start-held`, its own conditional write, no host's hour's skip)
  from its start fence, from a claimed finish's `mine` before the lock and from an unconfirmed `started` word, said as
  `queued again` for a build (never FAILED, which helm's follow-up starts again); a moved or gone claim is still not
  its to move. autofinish-run reads a run dispatch ended on its lost claim (`never started: its claim moved`) as
  `never-started` at `refused`, and refusal() lets such a tip start again, an older record's too through its run
  record. Suites: `tests/test_queue_start_retry.py` (the three shapes, each against both words: a retry that wins, a
  hand-back claimed again), test_dispatch's claim-lost cases, test_scope_queue's scoped permission, lander_cases'.
- A setup-token run names no Remote Control door: dispatch's log says so and its record carries `no_rc` in place of
  `rc_name`, and autofinish-run's notice then says "its window" alone.
- `berth` reads the cached hosts ref once a minute per process, not once per candidate judgement
  (a claim pass judges every queue entry; each read took 1.4-2.4 s on a node).
- The hand-over's suite covers a skipper's relayed pick (relay-letter, 2026-11-24): answered on a `Reversible: yes`
  item, and a free-text reopen that a builder's reply never releases. build-review's `pick_kind` and `parked` pass the
  item's shape to keel's `pick_of`, and its no-answer message names the owner's own roads (GitHub, the page) only.
- dispatch-rc's start test reads a continued run (`dispatch --start --resume`, a fork too) by its own entries alone: those
  stamped from its record's `started` on (`resumed_since`). A continued transcript holds earlier answers, so such a run
  read as busy at once and one stuck before its first turn was ended idle after 10 minutes, never "never busy" (exit 3);
  keel's lookout wake (lookout-realtime S6) starts runs by this road.
- A confidential scope fenced by its logins (the core's `scope_fence`, the registry's `"fence": "logins"`;
  scope-anywhere, regatta#707's want rebuilt on the per-scope store): a host claims an entry of such a scope's repo,
  from any store, only where lighthouse's `account tenancy` finds a login of the tenant holding that repo, for the
  entry's own CLI (a finish's: Claude), set up and signed in here (`logins_fence`, in `claimable` and the sweep's own
  word); asked once per repo and CLI a pass, its words fixed and naming no tenant (the tool's answer in this host's
  `queue.jsonl`, `tenancy-refused`), an account that does not answer no verdict. A spawn into an open repo is judged by
  its berths alone. Nothing of a scope rides the open fleet ref.
- yard-node: a shared node (never a scope node) may carry a repo of a scope fenced by its logins when the scope's `berths` name the node's
  host (any other confidential scope's repo, and a scope's own login, stay refused there); `up` hands the node this
  host's Claude tenancy (`tenants_payload`): each tenant holding a repo the node clones, under an opaque `tenant-<hex>`
  name, with only those clone keys and the logins of the node's walk, in the script's first line on stdin, never argv
  (no routing confinement: the node's `agy-routing` entry stays that road's, and a routing login a tenant confines
  is never handed; a tenant whose confinement does not read hands its Claude seats alone), and names `owed` a clone no login of the
  node may run, with the owner's sign-in step. node-up writes the handed tenants into the node's tenants file beside
  `agy-routing` and any tenant of its own, replacing an earlier up's whole (`step_tenants`; `--tenants` by hand); the
  agy road's plan keeps them as they stand, a failed write said FAIL with the rest of up still run. No tenants file
  read on the Mac: the node keeps what it holds.
- Runs without GitHub (github-optional S4): `autofinish` reads the forge (`forge_of`, the core's `forge()`; a GitHub
  slug, the test fixture or a fault read `github`) and replaces its GitHub rule off GitHub (A4): on `git` the branch
  pushed and origin's tip ours, no PR read, and only where `pr merge` could push main (wharf's A2 door: the
  opt-in on main, a pre-push carrying the judge; detection alone skips); on `none` no remote check, its base local main (`base_ref`) and nothing
  fetched. `dispatch` on `none` runs every step here, pinned (a peer's name, `--after` and a vendor build's `--harness`
  refused), pushes and fetches nothing, and makes the worktree from the local branch; the hand-over reads its facts against local main and asks no
  origin to vouch, and the build has no review loop of its own (`/finish` reviews it). A `"forge": "none"` on main
  beside an origin keeps `none` at the put and the fire alike. dispatch-queue spends a remote-less clone's finish
  tombstone once its local branch moves on or goes, and its requeue keeps such a run's branch here, asking no origin.
  `autofinish-run`: the yard declines off GitHub, before `pr ready`; on `none` origin's tip is the local tip and a
  queued finish stays pinned here (refused where this host claims no finish). `check --verify` counts a base command
  whose script the commit dropped from its line and its tree as `DROPPED`, and names a command only the commit's line
  has as an attended `--full`'s.
- The fence's one door (fence-start-door, 2026-10-31): `bin/door.py`, which `pickup seed` and `dispatch --next`
  ask first. An attended caller not proven inside a confidential scope (proven only by its transcript's first cwd
  in the scope's own registered checkouts; a vendor shell or a terminal is outside) may run `pickup seed TOPIC --file BRIEF --no-start --repo REPO` and `dispatch BRANCH --next --repo
  REPO` into it, REPO a checkout of the scope's repos and BRIEF outside every scope: the tool runs again as a child
  (REGATTA_DOOR), its words written as it runs to `<REPO's git dir>/claude/door/`, and the caller sees pickup's own
  `seeded …` and blueprint lines rebuilt from names alone (helm send and wharf read them) with the `dispatch --next`
  that starts it (Bash timeout 300000), or for dispatch started or queued, or a refusal's fixed phrase.
  dispatch's child takes `--account auto`, so the scope's `login` runs it, and runs without the caller's session id
  or any DISPATCH_SKIPPER*, so the outside session never becomes the run's skipper. pickup's `dispatch_fresh`
  sets REGATTA_DOOR on its own dispatch call, which reads dispatch's words. Exit 75 means "not the door's": every
  other flag (wharf's `--no-blueprint`, an `--on` host), every unattended caller (run-vendor's chained --next)
  and a core that does not load go on exactly as before. Suite: `tests/test_door.sh`, in the `pickup` shard and
  on the Linux list (it passed on an ubuntu node, 2026-11-24); lighthouse's guard lets the same two shapes
  through. Border row 50.
- `check --verify [--commit <rev>] [--base <rev>]` (github-optional S2, 2026-10-24; the owner's A3): runs
  nothing, and says whether the pass memory holds the whole line — the commit's and the base's, joined —
  for one commit's tree (`VERIFIED`, exit 0; `MISSING` lines and exit 1 otherwise). The gate wharf's
  `pr merge` and pre-push take where no GitHub CI stands before a merge; refused beside `--builder`, `--ci-wait`,
  `--ci-merge-main` or `--ci-no-merge`.

- Token-backed Claude logins (`"token_secret"` rows, `<home>/.oauth-token`): every launcher reads a picked token row's
  `CLAUDE_CODE_OAUTH_TOKEN` from the file account's JSON names (`token_file`; account never prints the token): `dispatch`
  through a `0600` temp file into the run's env (stripping any inherited token on OAuth rows), runs its detached
  `screen` session without `--remote-control` (which inference-only setup-tokens refuse), passes `--chrome` to
  `account pick` when `--needs chrome` is set, and refuses `--account LABEL --needs chrome` on a token row;
  `autofinish-run` picks and inherits registered token rows while keeping ad-hoc caller token handling distinct; `pickup`
  reads the token file via shell substitution in `--dry-run` and Terminal opens; `orca.py`'s `_login_terminal`
  execs token rows through `account run <label>` so secrets never sit on `orca terminal create`; `rc-hosts` holds
  confidential Remote Control hosts on token rows; and `yard-node`, `node-up.py` and `link-logins` recognize
  `.oauth-token` Claude homes.
- `pickup seed` carries its brief's Course doc: where a doc the brief names for its steps (a `Steps: … of`, a
  `Task: Build S<n> of` line, a `keel step <doc> S<n>`) is not on local main but is on the caller's branch (the cwd's
  checkout, or the worktree an absolute doc path names), the seed bases on that branch's tip, the `--beside` road with
  its Seeded-From trailer and carries pointer, and its commit says so in a `Based on <branch>'s tip: …` line. Where no
  branch it may base on has the doc (or a `--beside` tip lacks it), the seed refuses naming the doc and the branches that
  hold it (never a seed's own tip), or says to fast-forward local main where origin's has it; a `Task:` line gates only
  in its `Build S<n> of <doc>` form, a `../` doc is another repo's, and a doc written as a Markdown link is read as its
  path. On 2026-11-24 four seeds of a skipper's Course doc were made off main without it. The reader is
  `bin/briefdocs.py`, shared with build-review's `brief_docs`. wharf's `past_seed` measures a sent seed made beside
  another branch from that branch's tip (its `Seeded-From:` trailer), so helm send's seed of such a step starts.
- `dispatch --ship <doc> [--repo DIR] [--dry-run]` (ship-queue, 2026-11-24; bin/shipqueue.py): a Course doc's whole Action
  plan on the fleet queue at once. Each step not done or superseded, with no branch or queue entry yet, is seeded
  (`<slug>-s<n>`, pickup seed's road) with a brief that points at the doc's step (`Steps:`, `Ship: <doc> S<n>`, `Tier:`,
  `After:` the branches of the steps its `after:` names that are not done), and put on the queue, so one stall holds
  only its dependents and independent steps run side by side; a human step, another project's, one after an
  unanswered D, a held step or a step no session builds (a `project` or kindless one) stays off, named. Each seed bases
  on origin/<main> and writes no `Routed:` line (`pickup seed --base-origin --no-route`: keel's gate still runs), so
  siblings' seeds never conflict over the doc. A re-run seeds and queues only what is missing: a step whose brief on any
  claude/* branch (at its tip, `-raw`, `refs/build-intent/claude/*`, `status:`/commit record, or history past
  origin/<main>) names it, whatever the topic, is that branch's, and a seed past dispatch's `--after` merge is still a
  seed. A ship step's run, Claude's or a vendor's (run-vendor reads DISPATCH_SHIP_NOTE), is
  given the carry notes earlier steps landed for it (a `carry:` sub-bullet, or `<stem>/carry/S<n>-from-S<m>.md`, one file
  per writer so siblings never conflict), writes its own, re-runs --ship to queue what was held, and its `--next`
  schedules nothing and exits 6 (bar build-review park's fix round, the step's own seed brief, a restart, and a brief
  for the rest of its own step other than the one the run started from, which must carry its Ship: line or is refused,
  exit 2, as its run would start with no ship context), its marker `<doc> S<n> <branch>` counting for
  that branch alone; run-vendor reads the 6 as no next and hands the landing over (held, where its vendor wrote a later
  step's brief anyway). A queue that does not read refuses the ship; its last line is a closing line of its kind, the
  owner's where every open step is held. `tests/test_ship.sh`, in the queue shard.
  Its landing review: a brief naming its step only by `keel step <doc> S<n>` (or an absolute path, or a subject ending
  `(<slug> S<n>)`) is that step's, as keel reads it; an unattended `--ship` never puts a seed whose entry is gone again
  (the owner's cancel and a cut-short first run look alike), it says to run it attended; a refused put holds its
  dependents; the vendor's note asks it to name a continuation brief; next-guard reads a brief that is not UTF-8
  (`landed._git` decodes leniently for every reader). Round 2: an `after: <slug> D<n>` names a file of the doc's own
  set first (keel's rule), a `G<n>` is no hold, a step held on an unanswered D or a human part ends the run on the
  owner's line, and a keel that will not run is a refusal. Round 3 (after typed-send's rebase): a typed `--ship`'s
  puts carry no session id, so none takes typed-send's road (sent to a yard, or that session every step's skipper);
  `--ship` refuses `--skipper`; a `--no-route` seed carries no routed last step; next-guard reads a brief's steps as
  keel does; `step` and `note` read files leniently and exit 3 for no Ship: line, dispatch saying any other failure;
  `landed.changed` reads a path that is not UTF-8 as unknown; only a store that could route this repo refuses the ship.
- A tenth builder arm, `opus-xhigh`: Opus 5.5 at xhigh (`claude-opus-5-5`, the Claude road, as a principal tier's
  run), appended to the coin so a value written before it reads it 0; the word grammar is `[0-9]` in every copy
  (dispatch's two, dispatch-queue's, helm's stalls_tick), and dispatch's fire drops an `opus-xhigh` word for a brief size
  that weighs it 0, as it drops Opus High's and Sonnet's; the vendor case lists do not name it. The default odds are the
  owner's 2026-11-24 values: `builder-odds` 1:1:0:1:1:1:1:1:1:1, `builder-odds-worker` 1:2:0:1:2:0:1:1:0:0 (never Opus
  xhigh), `builder-odds-sr-worker` 3:0:0:1:1:1:0:2:1:1 (Opus xhigh 1, Opus High 3, Sol xhigh 1, Sol high 1, Hydrogen
  High 2, Hydrogen xhigh 1, Carbon 1; 4:0:0:2:0:1:0:1:1 before). The owner's ask named sr-worker only for Opus xhigh,
  but an unsized brief draws by `builder-odds` alone, so its 1 there draws that arm for an unsized brief too. Positional
  live values take up to ten places.
- The lander's `unblocked` road (never-block S2, docs/never-block-redesign-2026-11-24.md): a /finish ⚠ stop
  that waits on a doc item the owner answers records it with `autofinish-run lander wait --worktree W --on item
  --what <doc>#D<n>` (only where `lander armed` says a road moves it and the landing is not held), and helm's tick
  starts the landing once, `--by lander --road unblocked`, when origin's branch answers the item (helm's
  asklib.ask_answered). Its cap is 1 per wait, never per branch or tip; a restart that stops again on the same
  wait sets the key `stuck`. HEAD may hold the stop's tip plus the answer's commits on the waited doc, nothing else.
  The stop then names the owner's one move, no lander line. Main's red records no such wait: the branch's own `main`
  wait (main's checks and nightly read a second time) was folded into main_red.py's shared card and the `main-red`
  road when it was ported onto main (2026-12-15), so `--on main` is a usage error. cold_prompt hands every host's
  typed /finish over with `--merge`: step 11.4 merges on every host.
- A Codex run's reasoning effort has a ceiling, `xhigh` by default (the owner, 2026-11-09: GPT-6 Astra had run at
  `ultra` in hand-run panels): `wharf-runs/codex-effort-max`, a live limit (`regatta limit set`). An ask above it runs at
  it, said on stderr, never refused; a level the adapter does not know reads as above every known one. Every road the
  codex adapter and Orca's Codex terminal give an effort on passes it: the council's Codex arm, the builder arms. A
  run's record and a vendor turn's result name the effort sent (`effort_run`, read back from the command), never the
  ask it lowered, and the council's Receipt says `<level> sent (codex-effort-max)` where the ceiling lowered its arm.
- `pickup seed --beside`: the carries record is opened before the seed's `update-ref`, a stash folder of the old
  name moved aside first (`branches.free_carried`), so a record that cannot be written refuses the seed with no
  branch made, never a half-made seed after the ref.
- one-sandbox S3: harness run and resume for Codex and agy, and Orca's Codex terminal, compose through the core's
  `vendorbox.Box`, keeping each adapter's flags, environment and fence. Detached Codex wrappers own their scratch
  through every exit; Orca's terminal keeps its scratch until its CLI exits, then removes it.
- A stale copy settles by history (stalecopy-history): with the branch named (dispatch's build road and the landing's
  origin gate), a copy whose every commit origin's branch held here resets to origin's tip, whatever that tip's content,
  as the roads that curate a branch prove origin's tip is in what they replace (framework overhead S7; a bare lease or
  a hand force-push proves nothing, and the copy it replaced is reset too). Two guards: REMOTE must be origin's branch
  as the host holds it, and origin's change must touch a path the copy changed (a branch name made again). The
  content test from every pushed snapshot is gone: it refused copies whose lines the branch's own later rounds rewrote
  (trim-node-usage's fix round, refused for good on four hosts, 2026-11-23). A commit origin never held still refuses,
  a dirty copy too, and the backup branch keeps every old tip; the content test stays for `judge` without a branch.
- A ninth builder arm, `hydrogen-xhigh`: Gemini 4 Hydrogen at xhigh (`gemini-4-hydrogen-xhigh`, the agy road, every
  turn at `--effort xhigh`), appended to the coin so a value written before it reads it 0; the word grammar is `[0-8]`
  in every copy (dispatch's two, dispatch-queue's, helm's stalls_tick), and dispatch's vendor case lists name it. The
  default odds are the owner's 2026-11-23 values: `builder-odds` 1:1:0:1:1:1:1:1:1 (Neon High 1, Hydrogen xhigh 1),
  `builder-odds-worker` 1:2:0:1:2:0:1:1:0 (Neon High 1), `builder-odds-sr-worker` 4:0:0:2:0:1:0:1:1 (Hydrogen High and
  xhigh 1 each). The owner's ask named sr-worker only for Hydrogen xhigh, but an unsized brief draws by `builder-odds`
  alone, so its 1 there draws that arm for an unsized brief too; a worker brief never draws it (its size weighs it 0).
  Positional live values take up to nine places.
- The sign-out road's last two edges (signout-midrun-edges-2): a queue run whose entry does not read (a synthetic
  entry) is not put back on a sign-out, as its count is unknown, and ends with its sign-in card; and the probe after a
  cleared stop logs the record's own login, by label or by its config dir, never another login still marked.
- `systemd-launchctl` maps launchd's `KeepAlive` (keel's lookout watch, lookout-realtime S5): a standing job is a unit
  file, enabled (`WantedBy=default.target`) and started at load, `Restart=always` with `StartLimitIntervalSec=0` and
  `RestartSec=` the plist's `ThrottleInterval` (10 s by default); `SuccessfulExit` false alone is `on-failure`, true
  `on-success`, `Crashed` true alone `on-abnormal` (enabled and started at load only with RunAtLoad); each `PathState` path an `ExecCondition=/usr/bin/test -e`, which
  systemd tests on every restart (a `ConditionPathExists=` it never re-tests on one), so the job stays down once its
  path is gone. A dict launchd would OR (two conditions), or Crashed false, fails the bootstrap rather than map
  wrongly; one with no condition in effect keeps nothing alive. bootout disables it. jobguard's `keeps_alive` is the
  one predicate both read, and counts systemctl alone for such a plist. `print` reads a unit waiting out
  `RestartSec=` (`auto-restart`, `auto-restart-queued`) as not running.
- `regatta tidy` meets the lander (tidy-pass S8, stuck-ships S1 and S4): its PR census reads `pr stuck --json --dry-run` once a
  repo on the host that command names as owner and attaches each row to the C1, C2 and C3 item of its PR (`stuck`: kind, reason,
  request, worktree; a row at another head is `moved`; a read that gave no judgement is a Not verified line). `--apply`'s C2
  starts `autofinish-run <worktree> --by lander --road refinish` where the row carries a refinish request at the PR's own head
  and `lander armed` holds, under the same cap, week, busy-branch and sweep-lock guards as C1, with the stopped run's own
  `--rule` as the tick passes it (a rule-M stop is never judged as rule C); the lander's own predicate and cap (exit 8, 9) decide
  the rest, a C2 it took has no `ask: finish`, and an open `finish` ask on that PR is withdrawn. The pass's argv guard lets
  exactly that one `--by lander --road refinish` (with at most one `--rule <letter>`) through besides `--by tidy`, and a guarded
  repo's C2 rows leave the pushed report as C1's do. C1 asks the lander's dry `lander_round` first and leaves a PR whose fix
  round an armed tick here would dispatch, or that the lander holds stuck, to the lander; a `lander armed` that cannot tell (any exit but 0 or 3) holds C1 back a pass. The lander itself is unchanged (`lander round|hold|lift|reset` still refuse an
  unattended caller). Cases: `tests/test_tidy.sh` section 16.
- `regatta tidy` runs on a schedule (tidy-pass S4): `--scheduled` is the daily 06:00 Pacific run, the open `--apply` pass and then
  one `--apply --scope NAME` for each scope `--shards` lists (a confidential scope this host is the yard of), each its own
  process, the first failure's exit code the run's. The overlay's launchd job runs it on every Mac but a laptop, and `node-up`
  writes and enables `yard-tidy.timer` on a node (`OnCalendar` in `America/Los_Angeles`, `Persistent`, one daemon-reload
  with the login links' units; the verdict names a missing timer). A scoped pass keeps its report inside its scope, on the
  scope's anchor repo (the first entry of its `repos`; a glob there, or an anchor the pass did not read, means no report), and
  ignores `wharf-runs/tidy-report-repo`. The fleet-wide keys (C4's laptop, C5, C6) are asked on the repo's weekly host alone,
  since every host writes a report branch of its own (`fleet_asks` in the JSON; a host that is not the weekly host never
  closes one either, but withdraws, with a `done:` reply, one it opened before). The open pass refuses a confidential scope's yard
  or own node (exit 3) and `--scheduled` skips it there, running only the shards, so such a host's name never reaches an open
  repo's report branch. Each pass prunes `docs/tidy/tidy-<date>*.md` more than 30 days old from its report branch, in the pass's
  own commit (`ledger.pruned`, set once the push went; the history keeps them), never the newest report whose window read whole. Cases: `tests/test_tidy.sh` section 15, `tests/node.sh`.
- The answer store and the resume put (ask-resume-road S2, docs/ask-resume-road-2026-11-06.md, D1-B): a skipper's
  answer to a run that ended on its RELAYED line waits in `refs/regatta/answers` on the queue's home, one file per
  branch in `Hosts`' mould (`dispatch-queue answers add|get|drop|took`; each row checked, stamped `unattended` for an
  unattended caller, 24 waiting rows a branch; the fences `caller_scopes` and `fenced_scopes` on one registry read;
  its own down mark, no outbox), and the sweep removes a row past 7 days by its own age, a file whose branch is gone
  from origin and a torn one, each with a `queue-failed` card naming doc and item, never the line; that pass runs
  after the sweep's claim, so its origin reads never hold a queued build back. `dispatch B
  --resume-entry [--answer JSON] [--on here] [--needs X]` adds the answer first, then resumes the branch's entry from
  the queue's own copy (`enqueue --resume`: a relayed or live entry copied with its args, env, needs, mode and pin, a
  queued build kept, an ended finish or no entry rebuilt from this host's newest record, else plain), under the
  branch's mode now (a raise dropped, none readable → dnd and yolo to default), `force` made `high`, `--resumed`
  added; `--on here`, the guarded road, pins it here by a held pin at default, turns a vendor-road entry to Claude and
  judges this host first. An entry in another scope's store is refused for good, a queued or live finish of the branch
  for now; a confined or spawn's put no berth of its scope may take, and a guarded one from a host off its berths, goes
  to this host's own folder, as `enqueue`'s does: judged by this host and reserved in the scope's store first; this
  host's own local fallback is resumed in its folder, its reservation re-keyed; a node-local folder is judged by this
  host, a scope's shared store by its berths. Exit 0 queued, kept or in hand; 7 refused for good (a repo that is not
  there included: the road reads no brief's Tier: or After: line and never exits 2); 4 refused for now. No entry, op
  or arg holds an answer. `--resumed` stays unknown to `bad_args` until S7, so no host claims a resumed entry before its fire
  reads the store; nothing calls `--answer` before S3.
- autofinish-run's stand road reads keel landing's `must not met:` lines as keel's refusal, beside `open step:` and `left:` (keel-requirements S6): a done step naming a must not met is the owner's, never keel failing to answer, and the refusal says it is a cut.
- The done-build hand-over (`handover.facts`) holds a done step naming a must not met, read by keel's `landing_unmet` and, for a brief preparation removed, `must_cuts`: never a waivable stamp, so dispatch launches no `--by handed` landing G4 would refuse (keel-requirements S6's finish review).

- The builder coin's default odds give Gemini 4 Hydrogen High Argon's draw (google-models D1-B, live on every reachable
  host since 2026-11-22): `ODDS_DEFAULT`, the worker fallback in `SIZE_ODDS` and the `limits` rows read Argon 0 and
  Hydrogen 1, so a host with no live line draws what the others do. sr-worker briefs stay on Carbon.
- `dispatch-queue`'s reducer learns the job ledger (queue-no-eat S2, docs/queue-no-eat-2026-11-16.md): an entry with a
  `job_id` carries its lease number (`lease_n`, from the key's high-water mark), its step and its attempts (`history`);
  `settle` ends a lease by job, lease number and holder, with a class of the closed list, and the step's budget parks it;
  the states `parked`, `landing` and `done`, with `prove`, `cancel` and `unpark`; the put rules over a parked, live,
  landing or done job (`enqueue --person`, refused to an unattended caller, and `--wake`; a build's park cleared keeps
  what a put over a queued entry keeps, and a person's waiting `--replace` takes the key at a cancel, a refusal or a
  hand-back, held where the run may still be live); `remove` of a ledger entry
  that is not done is refused; `mine` names the job (`--job-id`, or the claim's `DISPATCH_QUEUE_JOB`); every ledger
  entry needs `keep`, which only code on protocol 3 meets. The queue protocol is 2; the ledger's fields are written only once
  every live host reads 3 (`ledger_ready`), which S3 raises once every caller settles, so nothing changes live yet.
  `protocol_ready` keeps a host whose runs still beat entries from reading as retired, and holds for a host that writes
  the queue with no row (`moves --audit` judges it the same way). A resume put (`enqueue --resume`) over a ledger job
  follows its put rules: a queued one is kept, a done one is the absent case, a ledger job's first put once the switch is on
  with its lease number carried, any other is refused busy; `--resume` refuses `--person` and `--wake`. A same-host put
  never replaces a ledger job's run, a replayed `--replace` moves nothing, a departing job carries its proof into the
  moves log and the removal log, a built settle's landing drops the build's held pin and vendor fields, a done job's
  host hold ends with its host's retirement or retire's floor, and a scope migration's superseded copy is no transfer.
  A replayed `--next` or `--replace` over a queued job that still holds it moves nothing; a put of another kind or tip
  carries the job but not the old step's backoff, `continue` or host skips; a cancel's host hold counts from the run's
  last sighting, never the cancel's own time; a landing put over a built park starts a budget of its own; a waiting
  `--replace` keeps a typed pin and prefers the host it ran on at any settle; a built `--next` and a replacement stamp
  `freed_at` at the run's end; and a scope's retirement reads each op's own result. A replay is judged first in every
  state; a person's word drops an earlier `--next`; a cancel of a queued job keeps its hold behind a live run, and a
  resume over a done job is held as a put is; `resume` and the scope migration read a done ledger job as holding no
  run, the migration holding a parked one, said; another branch's done job leaves its lease number; and `moves
  --audit` labels a host by the switch's own set. A same-host put over a waiting job answers `claimed here` as today;
  the scope migration supersedes a copy older than its job's park or done word and keeps a newer one unclaimable here
  (`migrate_parked`), and drops a copy whose transfer landed before its drop; `ledger_ready` judges the fleet, never a
  scope's store.
- `dispatch` hands the caller's own checkpoint lock on the branch's worktree to the run on every put, not only `--next`:
  a one-shot, a queued or at-once start, pinned here or not, marks it handed over (the core's `hand_over_lock`) before the
  put, says so in one line with the ExitWorktree advice, and takes it back when dispatch ends before any road put the
  run (each road disarms the take-back once its put landed or may have), its `seen` kept. A lock naming another
  session, one outside the worktree the run takes, or a hard pin to another host with no `--fallback here`, is never touched (seed-lock-handover, 2026-11-22: a skipper's eight
  plain `--pin here` puts left the first claimed run refused every write for 2 h).
- dispatch-queue: the queue closes its own logbook cards on proof (issue loop S12): the sweep, hourly per host, closes
  a `Queue: fleet:… ended|not queued` card once the entry of its own branch was claimed again and its run started
  since its newest death, or its branch landed,
  read again before closing so two hosts close it once; a dead fleet entry is put again once, a sweep later, under the
  queue's compare-and-swap into an empty key, and a death after that re-put comments on the open card and is never put
  a third time. `dispatch-queue closers [--dry-run]` runs the closer now or lists what it would close.
- autofinish-run: a landing dispatch-rc's lifetime cap (`DISPATCH_MAX_H`, any check grace spent) cut while its session
  was still at work is an S4 stop, relaunched on a tip not relaunched before. Four landings on one loaded Mac (#420,
  #645, #703, #798, 2026-11-21/22) were cut mid-tool-call at 8 or 10 h (polling the check, merging the review, a suite
  after a rebase); each read as an ordinary `no-landing` stop that nothing retries, and each cost a new commit.
  `read_outcome` leads such a stop with `Cut at its lifetime cap while still at work (<end reason>)`, read from the run
  record's `end_reason`, only for a reply that never closed (no closing line, no network, sleep, usage-limit or login
  stop); `S4_RE` gains it, `chain_refusal` allows it while the tip's chain relaunches of any cause number under
  `CUT_RELAUNCHES` (1), and the waiter's `limit_reput` puts it into the fleet at once with no login skipped. A cut is
  left to the tick or the owner while origin lacks its HEAD, a check the cap cut still runs, or a rebase or merge is
  mid-way (that last now holds a limit stop's re-put too); a `ps` that does not answer holds it as a running check
  (dispatch-rc's `checks_on(strict=True)`). The PR comment says which. The cap itself is unchanged (finish-turn-end).
- The sign-out road's edges (signout-midrun-edges): a fleet entry refused here because its login is marked logged out
  waits for another host rather than failing for good (dispatch's `host_local`); a sign-out re-put is counted on the
  entry (`login_requeues`, kept by a replacing put and counted by a peer's tip-word requeue too) and given once,
  however long the login's mark lasts; and a requeue that finds the stop
  cleared probes the mark it wrote (`account logged-out --probe`), so a login signed in again is not left parked.
- tests: test_landing_ready builds its fixtures under the resolved temp folder, so `doc_of`'s cases pass on the
  self-hosted runners, whose TMPDIR passes through a link (main's nightly lane 1, 2026-11-22: 3 of 117 failed).
- dispatch's re-armed one-shot keeps its source job's `DISPATCH_PUT_AT` (overhead-roi S3): a re-arm is the same request
  judged again, so on a host with no queue home its record's put is the first one, never the new fire (up to an hour
  late); a re-armed fire that enqueues is still put at that fire by the queue. trim reads the earliest put at or before
  the first build's start; a run a peer receives over ssh is still put at its fire there, about 105 s after the request.
- `test_dispatch.sh` takes `TEST_DISPATCH_PART=k/n` (n up to 4; unset: whole, as before): four numbered sections of
  its cases, each part self-contained, the curated-branch fixture replayed silently in the others (`QUIET`). The
  `dispatch` shard is four, `dispatch-1` to `dispatch-4`, each its own Linux job (2,025 cases whole and summed; 183 to
  223 s each at once in the local Linux image, against 774 s whole; dispatch-split, 2026-11-22).
- one-sandbox S2: both builders' turns compose their box through the core's `vendorbox` with no behaviour change:
  `vendorlib.turn`'s Codex turn (its `vendor-turn.` scratch, environment and stop) and `agybuild.turn`'s (its
  `agy-tmp.` folder, the render relay's broker passed as a factory, its process group and stop), and `agybuild.home`'s
  per-run home through `vendorbox.home`. Every name `test_vendor.py` patches stays on agybuild and vendorlib. Two
  differences: a Codex turn's `vendor-turn.` folder is removed as agy's always was (no mode changed, nothing raised
  over the turn's answer, so a folder the turn shut stays where tempfile forced it out), and a stop's EPERM from
  the group kill no longer escapes before the git dir's trust is read again.

- node-unattended-suites: two causes of a node landing's local check failing main's suites. A newly built agent
  guest installs `lsof` (a minimal image lacked it, and test_pickup's VS Code window cases failed there, 18 or 19 of them);
  test_pickup refuses once, naming it, where it is missing (config_fixture.sh's `require_tool`, cased in test_shards;
  it and `require_process_probe` print `  FAIL `, so check.sh's failure summary shows the cause, not a bare exit 2);
  test_clock lists its beat files bytewise, as glibc's `en_US.UTF-8` put the login's beat file first.
- Start lighthouse's primary-checkout upkeep from every scheduled queue sweep, including writes-only hosts; builder jobs use the same pass before refreshing their hooks.

- The queue's moves log (queue-no-eat S1, which is queue-issues S1): every write that moves an entry appends a line per
  move to `log/<day>/<host>.jsonl` on the queue ref, in the same commit: a put (job id, kind, priority, branch and the
  brief's `Steps:`), a claim (its lease number), a start, a word, a set, a departure, a retirement. Each write builds its
  host's file from its round's own read, so a lost round leaves no line and two writers on one host never reorder it; a
  host's copy under its queue cache restores what an older writer's commit dropped; 14 days kept. `leases.json` keeps each
  key's high-water lease number 60 days past its last claim or its departure, so a re-put after expiry claims above it. `dispatch-queue moves`
  (`--audit`: this host's copy against the ref, and which hosts speak the queue protocol) and `dispatch --queue --moves`
  read it from any host; `features` prints the protocol (1), which lighthouse's `hosts sample` puts in each host's row:
  the switch S2's new fields wait on (protocol_ready, a host unseen six hours counting as retired).
  Each host keeps its newest 14 day files, none past 28 days, and a write past every day on the ref drops none, so a clock
  off drops nothing the fleet keeps; a foreign file name never stops the log or `moves`;
  a round whose log will not build keeps its lines in this host's copy for the next write; a finish's put reads the brief
  a prepared build saved in its worktree; `retire` clears a host whose row is torn (never one whose row failed to read).
- cold_prompt prices a Fable re-write at Fable 5.2's 1-hour write, $16 per million tokens (the `fable` alias
  since Claude Code 2.1.321); a Fable 5.1 transcript keeps its own $20 row. Sonnet's row moves from $6 to Sonnet 5.5's
  $4 and Opus 5 gets its own $10, so every row is its usage-report 1-hour write.
- dispatch-rc's watcher ends a run whose last turn is a sign-out line (Not logged in, Please run /login, a login's time
  limit, a revoked or expired OAuth token): it marks the login (`account logged-out --set`), ends the run and re-puts it
  through `dispatch --requeue --why login` at its own priority, whose `(login)` end claims the freed slot at once; a login
  it cannot mark puts nothing back (S10 of the orca-logins design).
- tests: the three nightly reds of 2026-11-18 to 11-21 (nightly-fixes, 2026-11-21). check.sh's lanes are rebalanced on
  main's nightly times: lane 3 held 6115 of the 11-20 run's 9016 suite-seconds, while lanes 1 and 2 ended at 1704 and
  1197 s; on the same nights the longest lane now reads about 2500, 2500 and 3393 s. A one-lane run (a shard's job)
  prints as it runs, so a job cut at its timeout shows its last case. test_tidy's zero-writes case runs its census
  without bytecode: Apple's python3 wrote the launcher's `.pyc` under the suite's HOME, a snapshot root, on every Mac
  run. check-linux.yml gives the dispatch shard 75 min (its job 85): two of the self-hosted Linux runners take about
  twice the fastest runners' time.
- The yard lands a covered tip (framework-overhead S8, D3-C): `autofinish-run --by yard`, which dispatch's hand-over takes where
  this host's new `wharf-runs/landing-road` limit says `yard` (default `finish`, set live by no one in this build), readies,
  restacks and leaves to automerge a tip `build-review covers --road yard` vouches for, with no session or model call, and
  goes on as `--by handed` for anything else. `covers --road yard` demands the very code hash the loop's last whole review read,
  and credits a Codex or Antigravity loop only in the small lane under 100 changed lines off the judges' paths (no vendor
  hand-over reaches the yard yet: TODO.md [overhead-s8-vendor-yard]). It leaves to /finish what /finish would still do:
  rule L, an unprepared tip, open or landing-only D-items, a publish allowlist main moved since the tip's base.
- The PR check's Mac share runs only what needs macOS (ci-parallel, vendor-linux, harness-linux, mac-light; 2026-11-22).
  `test_check_ci` and `test_handover` are the Linux shard `check-ci`. All of `test_vendor` is the Linux shard `vendor`,
  in `TEST_VENDOR_JOBS` slices at once (unset: 6; `TEST_VENDOR_PART=k/n` and `TEST_VENDOR_CLASSES`/`_EXCLUDE` in
  `test_vendor.py`), each with its own scratch HOME, config dir and CODEX_HOME; `VendorTests` pins codex's builder wall
  to the Mac's answer in-process and through a `sitecustomize` on its children's PYTHONPATH (never in `bin/`), as
  AntigravityTests pins its platform. `test_harness` and `test_rc_hosts` take `TEST_HARNESS_PART` and `TEST_RC_HOSTS_PART`
  (`portable`, `darwin`; unset on a Mac: both, as before): their portable parts (453 and 128 cases) join the Linux shard
  `tools`, and the Mac shard `macos` runs `test_harness_mac.sh`, `test_rc_hosts_mac.sh` and `test_vendor_mac.sh` (the
  seatbelt research cases, claude-host's codesign build, and three real-Chrome cases). One after another, `macos` was
  4,503 s of a PR's 79-minute Mac job, `test_vendor` 3,850 of it (regatta#873's run); the parts left on the Mac took
  about 150 s here.
- `dispatch host on` keeps the switch entry rather than removing it: its `on` records who opened each lane (host,
  session, unattended, when, `--why`), `dispatch host` prints it beside the host (`on — switched on by …`), and every
  switch commit's message names the word and its host (switch-wiped, 2026-11-21: a host's off was erased twice by an
  `on`, read in a queue clone's objects, and nothing said whose; every put, start permission and register copy has
  kept the file since each's first release). An entry with no lane off reads as on to every reader, #868's included;
  a record that does not read is dropped, never a hold.
- autofinish and autofinish-run no longer count a busy session as on a worktree it has left:
  its transcript's newest cwd is outside the worktree, and it wrote nothing there for 40 min.
  The worktree's lock frees only at SessionEnd, so a session that recovered a dispatched build
  and went on to other work held that build's landing as `skip: busy` for 4 h (overhead-roi S1,
  2026-11-19). An unknown cwd, a write inside the 40 min (a background subagent writes under
  its parent's id), a tool call naming the worktree (by any spelling of its folder's
  tail, `../<topic>` among them) or made from inside it, recent by its start, result or end, or still unfinished (running,
  a permission prompt open, a background task — asked for, moved there by the CLI, a Monitor or an
  async Agent — with no final-status notification and no confirmed stop), a prompt naming it inside them (typed between turns or queued
  mid-turn), or a `shell` status still reads as busy. Only the conversation's own transcript rows
  count: the CLI's stampless `api-request-blob` copies of every call read as work for good until
  the landing review (2026-11-21). A task's end is a notification block, in the conversation's input
  (never a tool's output quoting one), that holds the task's id and a final status, never an agent's
  interim "is waiting on …" `completed`; a finished foreground Agent is no background task, though its
  result carries an `agentId` (the landing review's second round, 2026-11-22). wharf's yard road takes such a holder's lock as autofinish-run does.
- dispatch-queue's prepared-only put pins the step here when its worktree's git dir does not read, rather than
  reading "nothing held" and sending a step only this host's receipt can restore to the fleet (overhead-s7's landing
  review).
- `builder-host check` passes a builder's own run-cap row under the owner's (reef lowers it on the builder's load); only a builder row wider than the owner counts fails.
- `dispatch`'s default put (no `--on`, `--pin` or `--next` preference) passes `dispatch-queue enqueue --prefer-berth`:
  the entry prefers the repo's scope's first berth whose row on `refs/regatta/hosts` is under two sweeps old, not
  retired, not at its slots' cap and not out of memory headroom, when that berth is a peer the entry's pin, berths
  and features let take it (`berth_preference`); its slots count the puts that prefer it already. The preferred
  berth claims first; the Mac that put it, or any eligible host, claims once that berth's claim finds no room or
  refuses it (its fence included), or after `PREFER_GRACE` (S12's road). A node never kicks, so the Mac that put the
  entry keeps its pending poll loaded while a peer holds an entry it put (`poll_tend`'s `watched`, a local
  `prefer-watch.json` marking the grace's end), though a kick road reaches it, and while that berth's claim of it has
  not started its run, or the entry waits on its branch's run on a third host: it takes the entry within the poll's 60 s of the berth's release (at its claim, or its job's
  fire-time refusal), and within 60 s of the grace's end, never a sweep later.
  Before, a Mac with room claimed its own put at once, and the berths' order reached only the kick's hold-back. No
  preference over an entry of the branch already queued or live, where this host's worktree holds what origin lacks
  (`held_here`), with `--after` (the grace would lapse first), with the home down, with a named login (a `--next` that inherits one too: an attended `--next` from a session on an enabled secondary login keeps the old road, one with no login to inherit prefers the berth like any default put) or a `dnd` mode
  (no row says a peer holds the login or is armed), for a berth this host's `wharf-runs/queue-mode` calls writes-only,
  for a berth whose lane switch is off (or does not read) or that refused the entry within the hour, for a finish, when this host ranks first, or for a put this host could not take itself or could not claim now (by its own claim's rules: its builder refusal, fence, `only` line, claim floor, start floor, lane switch, room under its cap with a landing's slot kept, own-login cap and memory headroom: the berth's release would reach nobody, so the kick road stays, as before); a berth's slots count the puts preferring it and its claims since its row's sample; a re-put within the grace
  judges the berth again and keeps the first put's grace only for the same berth (`prefer_berth` on the entry), and
  keeps a release that landed after its view; a put that went to the outbox keeps no preference; a `--yolo` build keeps the
  old road, as the default host never applied to it; `queued as …: left to <berth>` says it, and queue.jsonl's
  `berth-preferred` or `berth-not-preferred` why.
- Kicks for a Linux node's Codex and Antigravity builder rows inherit the node's ssh road. Its receiver relays the
  host-only payload as each configured builder through the node user's existing sudo; the builder starts its own
  vendor-suffixed sweep in its lingering user manager. Direct aliases and explicit `none` keep their meaning, no
  builder ssh keys or node kick config are added, and local relay failures are logged. node.sh now runs --config
  replacing the features table with the overlay's, and the node's own line restored before its timers.
- A vendor build turn no longer ends on its own background suites (vendor-foreground, the owner's go of 2026-11-20:
  11 of 27 Google runs and 5 of 26 Codex runs since 2026-11-14 ended "Running X now; waiting for both suites to
  finish"). The build and fix-round prompts say to run every suite and check in the foreground and never end a turn
  while a command the builder started still runs; a turn that ends so anyway is continued once per round in its own
  conversation ("The suites you started are not yet read: …"), counted as a turn of that round, and a second wait is
  judged as before; the first turn's work is committed and pushed before its continuation (a refusal there sends no
  continuation), a continuation the limits or the vendor refuse leaves the first turn judged as before, the tree reset to the head pushed after the first turn (a commit an agy
  continuation made kept off the branch as `refs/vendor-continued/<topic>-<session>-t<turn>`, a nested repo it made removed with
  `git clean -ffd`, never committed as a gitlink; an undo that cannot be proven, HEAD off the pushed head or the tree
  dirty after a stale index lock or a folder it cannot empty, holds and pushes nothing, and a stop during it is a stop; the record's `continued` keeps
  `pushed`, `kept`, `discarded`, `undone`) (the time cap ends the run, as a cut turn does),
  and the continuation is told to end as the first prompt asked (a next brief named, or the hand-over line). run-vendor's `own_wait` reads the
  CLI's word first, then the text: codex, a `command_execution` item started and not completed by the turn's end
  (vendorlib; the shape of a recorded real turn, the council isolation probes' p5); agy, a `tool` step still ACTIVE
  when its stream ends (agybuild; unproven, as no recorded agy stream holds a background command). The text shapes, over the
  reply's last three lines: "running … now; waiting for …", "in the background", "continue once … completes",
  "waiting for its suites", "still running", an agy task id (`task-218`), and a pending house line naming its own
  suites (held until now). Never continued: a HOLD_RE or house waiting line, a done, handed or idle line, a pending
  line naming a decision, the owner's name or only the launcher, a wait whose sentence names the launcher. The run record keeps each as
  `continued[<prompted turn>]`: the round, the turn, the shape, the CLI's signal and a continuation's failure.
- `wharf-runs/builder-odds` defaults to every arm 1, `opus-high=1,sonnet-high=1,argon-high=1,gpt-big=1,gpt-mid=1,carbon-high=1`
  (the owner, 2026-11-14: "same odds for claude, codex, and agy - 2 models each"; 2026-11-20: "fix all the limits to be
  the same"). A host with no live value drew 1:2:0:1:1:2 until now and never Argon, while one host's live line was
  already every arm 1. Unsetting the live values that differ is owed after the landing, on each host
  (docs/record/vendor-foreground-2026-11-21.md). `SIZE_ODDS` takes the owner's 2026-11-17 "save Gemini tokens"
  values, live on several hosts since: worker `1:2:1:1:2:0` (Argon 2→1, Carbon →0), sr-worker `4:0:0:2:0:1` (Carbon
  2→1, Argon 1→0), in buildercoin and the `limits` file, so a host with no live size value draws them too (the
  skipper's pick, 2026-11-21, under the owner's 2026-11-20 "fix all the limits to be the same"). A size weight still
  multiplies the one base everywhere.
- `dispatch-queue hosts put` takes a row's optional `load_by` ({class: cores}, lighthouse's reef attribution), refuses
  another shape, and counts it a gauge: a change of it alone is no push.
- A build whose review loop ends at its cap gets a next move with no person in the loop (build-cap-park: tidy-pass
  S2's build parked with 7 real findings and sat idle until the 60-minute reaper ended it, and two more steps of the
  chain parked so). `build-review park <worktree>`, which dispatch's build prompt now runs after `end --outcome cap`,
  appends a `## Build fix round` section holding the last round's confirmed findings to the branch's brief, commits it
  and dispatches one fix round with `dispatch <branch> --next`, counted as a `park` trailer on the round ref (the
  lander's round cap of 1, every host's count, restarted by a clean end); once that round is spent, or when it cannot
  start (dispatch refused, a ship's step), it writes the park as a D-item in the brief (no Recommended line, so no yolo
  or stand takes a round past the cap), commits it with an `Ask:` trailer for ask poll's board card and relays it with
  helm's `bin/ask relay`. It prints the line the run ends on: dispatch's (the run is handed off) or the relay's
  (RELAYED or WAITING, both ends dispatch-rc ends a run on in a minute). The section is not a landing's `## Fix
  round`, so the landing switch still decides the build's landing (under a brief that is a landing's fix round the
  section goes one level down, keeping that round's hand-over). A brief keel cannot read gets no blind-numbered item:
  the findings and a WAITING line. dispatch allows `build-review park` for a build; a park that refuses ends the run on
  the WAITING line, and the yolo prompt names park as its one `--next`. A round dispatch put but could not confirm
  (the one-shot's NOT STARTED, the queue's could-not-tell; never a queue entry that is gone) asks nothing: the run ends on a WAITING line in the cap's waiting words.
  The park's D-item answers are carried out: `build-review parked <worktree>`, which dispatch's prompt has every run
  of the branch ask before the merge, reads the owner's answer to the newest Cap park item (its letter and its
  option's opening words) and prints the fix round's order (A), the split road to `pickup seed` with no code (B), or
  the line to end on at once with nothing changed (C; no D-id, no ask); exit 2 for an open item, 3 for none. A round
  dispatch refused says under the committed section that its order holds only on answer A; an item whose commit fails
  writes the findings alone and a WAITING line; a brief /finish removed is read through keel before an item is
  numbered.
  `parked` takes only a committed pick by the owner or a skipper's relay of it (the Redesign? road's `answer_source`,
  so a builder never lifts its own cap), reads a brief keel cannot parse as no item unless a Cap park title is in its
  text, and answers without a session id (its status read with fsmonitor off); run-vendor's pre-flight declines a vendor
  draw while a Cap park item stands (`parked_stands`, beside `redesign_stands`), which reaches a Claude run only under
  draw-override `claude` (so ask's resume draws no coin for it: D1-A, below). The section's findings lead each line with four spaces and `| `,
  so dispatch's `After:` and `Review: finish only` readers and keel's `brief_steps` never take a finding's line as the
  brief's; a park whose record lost its
  mark reads its own `park` trailer, dispatches nothing twice and asks (the trailer is written before dispatch); the lines it ends on name no branch and no D-id where
  nothing was relayed (the core's `unrelayed_ask` reads them as no ask).
  An answered park's run reaches Claude (D1-A, the skipper's pick, 2026-11-21): `build-review stands <repo> <branch>`
  reads, from the branch's refs in any checkout and with no worktree of it, whether a Redesign? hit or a Cap park item
  stands (exit 0, 3 none, 2 unread; origin's tip fetched into a ref of its own, removed after, with `--refmap=` so no
  remote-tracking ref moves), and helm's ask resume dispatches with no coin while it says so. A build's cap is never
  `cap-action`'s fix-and-land (a landing's): the build prompt says findings fixed at or after the cap still end cap and
  park, whose fix round reviews them (tidy S3's build fixed its capped findings and idled to the reaper, waiting for a
  person's /finish). test_vendor covers run-vendor's `parked_stands` and `redesign_stands`. The park's own fix round
  is dispatched with no coin too (a vendor arm's capped loop never parks, so its cap reached nobody); a park whose count
  did not reach origin asks rather than dispatch (another host would count none and dispatch again); `stands` reads a
  failed origin fetch as no answer (2), as this host's copy may predate the park. The landing review: `stands` reads
  every copy of the branch (origin's fetched tip, its remote-tracking ref, the local branch), never the first that
  resolves; and a session's `parked` records an answer it reads as the owner's as a `park-taken` trailer on the round
  ref, which later calls trust, so a prepare that drops the answer's commit and a restore that brings the brief back in
  an agent's commit never re-ask it. run-vendor's pre-flight asks `parked --read`, which records nothing.

- chrome-run-gaps: `--after REPO:BRANCH` names a predecessor in another repo, judged in that repo's clone (landed.py's
  `after_word`), and a bare one never seen on the repo's origin says how to name another repo's; `dispatch <branch>
  --cancel` with no `--repo` reads the entry's repo back from the queue (`cancel --repo-default`) and asks the queue
  with no fleet home, so a confidential scope's entry goes; a `needs: chrome` run marks Claude in Chrome's one-time
  intro done in its login's `.claude.json` before claude starts (`dispatch-rc chrome-onboard`). Its landing and build reviews'
  fixes: a confidential scope's repo is named as a predecessor only by that scope's own entry (`after_fence`); a cancel's
  read-back is decided once for its two legs — the dispatch host's leg is marked `DISPATCH_CANCEL_EXACT=1` (as `--on
  HOST`'s is where `--repo` was typed) and reads nothing back, and this side reads back only where neither leg found the
  primary's job or entry (a tombstone counts as none) and the peer answered; typed `--after` words take the queue's
  spelling with or without a brief; a brief's `After:` line is read by `landed.py brief-afters` (glued names each count, a
  link's URL only where its text names no branch, a reader that fails refuses, a cancel reads none); another host's
  projects folder reads as this one's; a host with no clone of the predecessor's repo says so in its overdue card; and the
  merge's message counts other repos' predecessors without naming them.
- A run's own launchd jobs leave the home's `Library/LaunchAgents` (quiet-dispatch, the owner 2026-11-18: "stop showing
  notifications for dispatches"): dispatch's one-shots (a `--at`, a direct run's minute, a re-armed spawn) and the
  queue's claimed starts are written to and bootstrapped from the run jobs' folder, `.local/state/wharf-runs/jobs`
  under the home (`jobguard.py`'s `JOBS`), which macOS's Background Task Management does not register, so no run
  raises "may run in the background". What LaunchAgents gave, a reload at each login, is the login loader's: one
  RunAtLoad `<prefix>.jobs-load` in LaunchAgents (written beside the first run job a Mac writes, so registered
  once) runs `dispatch --load-jobs` → `jobguard.py load`, which bootstraps each plist there launchd does not hold
  and that is two minutes old (a younger one is its writer's own; looked at once more when old enough). Darwin only:
  systemd-launchctl's timers outlive a reboot themselves. The guard takes the real user's run jobs' folder as it
  takes its LaunchAgents. Every reader and remover of a run's plist (dispatch's `jobs`, `--cancel`, the fired job's
  cleanup and refusals, the queue's reservations and cancels, autofinish's scheduled-step hold, `rc-hosts --agents`
  and its `--fix`, `clock list` and `board`) reads both folders, so a job written before this change still fires
  and clears. `rc-hosts --agents` never counts the loader unloaded nor loads it (it waits for a login by design); the
  loader is never rewritten bare when `rc-hosts --launcher` does not answer once, a previous prefix's loader is
  dropped, and a plist dated ahead of the clock (one stepped back since) is loaded, not waited on. The standing
  jobs (the sweep, the poll, the tidier, the listeners) stay in LaunchAgents.

- `hail subs --fulfil` preserves an expired subscription's kind and frame in its failure log, so helm's
  on-change charter pass can retry an expired report without treating the expiry as session-lapse evidence.
- override-intent S1: dispatch's direct road (its log's `==` line), the queue's claim and harness file the core's `override_notice` where their spawn gate passed an owner override. wharf's Orca start hands its `--dry-run` to harness's spawn gate, so helm's disarmed tick files none. test_seed_from.sh resets `ASK_GH_API` beside main's `REGATTA_UNATTENDED`, and covers the verdict and the notice's text.
- Vendor builds that fail, hold or reach the round cap report their end on the
  existing PR and keep the outcome and reason in the queue. A failure after a
  vendor turn retries once on its original arm, carrying its priority, needs,
  routing and note; a second failure stays ended. Signal stops, queue stops and
  before-turn waits keep their existing handling.
- `yard-node up` carries a node's Antigravity routing row with its confinement: the Mac hands node-up each
  Antigravity row's `confined` entries from its tenants file (`--agy-route`), and on a node with an agy builder
  node-up writes the overlay's row and the confinement as the node's `lighthouse/tenants.json` entry `agy-routing`,
  so the builder passes the owner's fence without a hand edit. An Antigravity row no route confines is dropped
  there, never left unconfined; on 2026-11-19 every agy build on one node was refused for want of that row.
- `wharf-runs/own-cap` optionally reserves machine room for builder users by capping the owner's own busy runs and reservations separately from the shared `run-cap` total. Queue claims and direct starts meet both ceilings; builders continue using the published total. The live limit supports set, get and unset.
  Missing cap files leave this ceiling off; unreadable base or live layers, including dangling links, hold starts.
  Each layer's entries must be valid before merging. If the core cannot load, starts require both cap files to be absent.
  Split notes and layered split host rows retain their values, a time, date or label inside a note included; a host
  word that names no host (`*:`) is malformed. Ordinary and research vendor harness starts, Orca retries and a
  ship's Orca workers meet own-cap too (a ship's worker by an unlocked pre-check, as its total check is): `harness`'s
  agy and Orca starts count under the start lock and then hold a queue reservation until their own record counts the
  run, the lock given back; Codex counts and spawns under the lock in its wrapper. A Codex
  startup timeout cancels the pending wrapper before returning a waiting refusal, so it cannot start after the
  caller has left; a refused or cancelled start reads canceled, never failed, and leaves no scratch dir. Research
  also acknowledges or cancels before releasing its slot. Orca resumes reuse their target's freshly counted busy
  slot, while parked workers still need room. A queued landing keeps the last own slot as it keeps the machine's.
  With no own-cap file the queue is never loaded for a vendor start. `dispatch-rc own-cap` refuses (exit 2) a
  config that does not read. Builders retain their exemption.
- overhead-s7 D7-A (the skipper's pick, 2026-11-19): preparation keeps a spawn's `.review` on the curated tip and its
  seed commit as the first curated commit (`landingready.seed_commit`: the seed's reviewed brief and `.review` on the
  fork, a fixed message), so the core's spawn gate judges a prepared spawn on its tip as on main, on every host's put and
  claim, both fire checks and the vendor fence, a next step's brief included; kept, the `.review` alone would have
  refused it for good (the commit adding it held no brief). The restore and `reviewed_seed_group` rebuild no seed while
  the `.review` is on the branch, and the readers of a brief the branch removed (`gone_brief`, review-gate's
  `principal_brief`) skip a brief the commit removing it left its `.review` beside (`seed_kept`). Cases: test_landing_ready's prepared
  spawn judged by the core's gate on the tip, after a restore and after a next brief. Its build review: a removed
  brief counts as the seed's when the commit that removed it still holds its `.review` (`seed_kept`), so /finish step
  5's removal of the kept `.review` no longer turns the seed's text back into the branch's brief; dispatch's fire hands a
  restore refused for now (exit 2: origin did not say, a source commit only another host holds) back to the queue
  (`host_fail`), never failing the entry for good.
- `finish-claim-lost-end`: dispatch's `finish_ended` (the `--start --queued` road) sends no end word once its claim is
  lost, as the build roads' `queue_ended` since S14 (`test_dispatch.sh`: a `started` push that landed but read as down
  no longer has dispatch tombstone the entry). autofinish-run's waiter still sends its own `finished` word for that
  session, which ends the entry as on main, so the sweep's hand-back is not reached yet: TODO.md [finish-lost-finished].
  And `build-review` reads a verifier's lowered head (`[S3, was S2]`) as its first token, never as a severity that does
  not read, which held the cap action on an "S1" (`test_build_review.sh`).
- dispatch reads lighthouse's login-end refusal (`login ends in …`, `login ended …`) as host-local, as the login
  guard's: a fleet entry this host's logins refuse that way alone is queued again for another host, and a `--next`
  never inherits a login whose `limits --json` gives `login_end_off` (its fire-time pick walks on). `--force` never lifts
  it on a named login; autofinish-run keeps no caller's login it refuses once its pick answers (the pick moves the landing); and the queue's
  claim gate reads a refusing end once more (`account expiring --label`), so a renewal claims. canary-probe skips a
  login whose row gives `login_end_off` once its end, read again (`account expiring --label`), still refuses, with its
  reason, as it skips one the login guard refuses.
- Merge-turn review fixes: `-merge`, `merge=binary` and symlink stages join the unchanged-conflict guard; the marker
  proof reads each path's `conflict-marker-size`, retaining the size captured before the turn. Submodule conflicts
  hold persistently with their path before any working-directory or blob read, instead of repeatedly refusing for
  now. Codex and agy cases cover untouched conflicts, explicit choices, configured markers and absent/directory
  gitlinks.
- google-models S3: the builder coin gains `neon-high` (`gemini-4-neon-high`) and `hydrogen-high`
  (`gemini-4-hydrogen-high`), appended as coins 6 and 7 (agent `antigravity`, need `agy`), each weighing 0 in
  `ODDS_DEFAULT`, `SIZE_ODDS` and the `limits` file's three defaults, so nothing draws them until TODO.md
  [google-odds-d1b]'s live writes; the word's grammar is `[0-7]` in every copy (dispatch's two, dispatch-queue's
  `ARM_WORD`), dispatch's three vendor case lists name both, and a positional odds value may run to eight places.
  A typed `--harness agy` with no model, and with it the cross-vendor Antigravity review (`agybuild.MODEL`), runs
  `gemini-4-neon-high` (was Carbon). The agy adapter sends a Neon or Hydrogen turn asked `xhigh` (or `max`) as that
  family's `-xhigh` id at `--effort xhigh` (`model_for`), where it sent `-high` beside `--effort high`; Argon and
  Carbon still top at `high`.
- `dispatch host [on|off [HOST] [--lane builds|finishes] [--why TEXT]]` (`dispatch-queue switch`): each host's lanes on or
  off in real time from any host, through `switches.json` on the fleet's hosts ref; a host's name covers its builder rows,
  an unreadable switch holds (fail closed), an unattended run turns on only what its own session turned off, and
  `dispatch --queue --all` ends on which hosts are off (fleet-switch, the owner, 2026-11-19).
- `pickup seed --from --override`: the owner's own word this turn ("override"/"overrule", the overrule mark
  force_mark.py now writes beside the force mark) passes the brief judge's `leak`, recorded `override: owner`
  with the judge's reason, and spends the mark; never a scan hit, a judge that could not tell, or an
  unattended run. Every `.review` carries the judge's `reason`, and a leak's refusal names it
  (scope-judge-override).
- `clock canary check`: a stale beat gets a note naming its cause where Orca's records hold one: the newest run, when Orca skipped it before any precheck (its status, error and folded count; a run skipped for no Orca window names the closed window that skips every automation of an Orca app not under `orca serve` on macOS, and `open -a Orca`), a run Orca never moved past (an evaluate error it folds, a dispatch that hangs) whatever its age, or no run inside the hourly window though its next run is overdue (Orca's scheduler started none); a manual Run now is never read as its run. The FAIL line keeps its words, which helm hashes into the stall's episode. Before, the FAIL named no hop beside the last fired run's `ok`, which still prints (a Mac's canary, dead for two days, 2026-11-20).
- `builder-host check` passes the keys a run on the builder seeds by itself (`SEEDED`; `keys` lists them): helm's backlog priors failed check on a node's agy builder and kept its row off the queue for five days.
- A builder's merge turn cannot pass an untouched non-text conflict through the launcher's staging: working file
  hashes and index stages are captured before the turn and compared before staging. Binary, modify/delete and
  binary add/add conflicts left unchanged hold with the path; a changed file, deletion or explicit staged choice
  keeps the resolution road. Codex and agy cases cover untouched and settled conflicts.
- `node/crash-capture.sh`: a yard node's host records its crashes (kdump-tools armed, journald syncing every 15 s, efi_pstore where the host boots UEFI); idempotent, `--check` compares only.
- The stamps and the put (overhead-roi S1, R3, R19): each `build-review round` records `dials` (the rounds, narrow, bar
  and cap-action values that call read), the `cap` it judged by, and review-gate's `band`, `judge_path`, `judge` and
  `audit` for the diff the round's review read. dispatch's run record keeps `put_at`, the put's own time, from the
  fired job's `DISPATCH_PUT_AT` on both roads: the claimed entry's `put_at` (dispatch-queue's `start_job`) or the
  one-shot plist's write where there is no queue home; no record without a plist label, and a word that is no epoch
  records none. dispatch drops the variable from the session (its `env -u` lists) and dispatch-rc from a claim inside a
  run (`JOB_ENV`); both read `put_at` as a number. A one-shot that enqueues at its fire carries that entry's put, not
  its own earlier one. On the direct road a run asked for now (a
  bare dispatch, a `--next`) is put now, a scheduled one-shot (`--at`) at its fire and a rearm at its new fire, so one
  request records one put on either road; a claimed finish's start (`--queued`) records its entry's put too.
- `regatta tidy --apply` writes the report and the ledger (tidy-pass S3): `docs/tidy/tidy-<date>.md`, only when something
  was found, and the rolling `docs/tidy/asks.md` (one D-item per key, a key being class, repo and PR, branch or host, the
  one word as option A, an empty answer) on this host's report branch `claude/<host>/<date>-tidy-report`, in the
  `tidy-report` worktree of the repo `wharf-runs/tidy-report-repo` names (else the checkout `tidy` runs
  from); pushed, never a PR, then `keel line` for an open ask. The follow-ups carry their keys. Answers come back only
  through `keel pull`, which the pass runs first; the file is data, so no line of it is ever a command, and an answer
  starts something only for a class with a road for its word (`ASK_VERBS`, none yet: S6 and S8 add theirs). An item
  whose key leaves the census gets a `done:` reply, by the class's whole read (never a failed read, a host seen through
  GitHub, or the laptop's offline stand-in) and, for C2, by the PR's own state, since its census rests on the window's
  restack logs, and only where the key's repo was read this pass (a host closes only if sampled with its memory read). The mark (`.local/state/regatta/tidy/<repo>.json` under the home folder, else the newest delivered whole report's
  `Window:` line; the earliest over the repos) moves to the window's end only over a default window (never a typed
  `--since`, `--all` or `--until`) every read of which finished and whose report reached its branch; a typed run and a
  refused report leave it. The report branch is marked (`docs/tidy/.tidy-report`, written when tidy makes the worktree): a branch or worktree that only shares the name (a session's fresh worktree included), or holds a
  session's staged work, is never written on (one under another day's name holds today's branch back no longer), a worktree
  whose marker did not write is taken back with the branch it made, the untracked marker counts as no worktree's dirt, the commit takes its own paths alone, and a branch behind origin's (keel pull's
  rebase met the pass's own earlier commit) is backed up to `refs/backup/tidy/<branch>/<stamp>` and reset to origin's; an edit left
  under `docs/tidy/` (an answer typed in the local file, a report a failed pass left) is committed before `keel pull`, so neither
  the pull's refusal nor the reset loses it, and a report name is taken only when the branch's HEAD holds it. The asks file sends
  answers to GitHub's editor: a Save on the course page is not read. A guarded repo's rows (keel's `sheep_gate`, the one
  definition, found beside tidy or in keel's own install) never reach the asks file, which `keel line` puts on a course
  page, nor the pushed report, which renders from a copy of the census without them and prints one count line in their
  place (`N rows of guarded repos, not named`, a guarded PR's C2 and C3 rows counted as two), its findings judged on that copy, so a pass whose findings are all
  guarded pushes no report; a guarded report repo keeps its own rows in its report, never another guarded repo's (the
  owner's D1, C+A, 2026-11-22); stdout and `--json` keep every row. Where the guard does not read (a torn registry,
  `regatta/guarded` unread, confidential roots unread, as helm's `guard_unread`), no report or ask is written, and a guarded repo's open ask is withdrawn with its own `done:` reply, never "resolved". A closed item is
  struck out of keel's D-item shape, its heading rebuilt from its number and key (`> ~~D<n> — <key>~~ (closed)`) under a
  `---` line, its body quoted (so no line of it, an answer included, reads as an item of its own), so the open item above
  it keeps its own answer and replies for keel and the board, and keel's reopen of a no-pick answer never outlives the close; a `done:` line tidy did not write
  closes nothing. A typed `--repo` or `--scope` pass's `Window:` line never says `whole`. The no-mark fallback reads origin's report branch from the repo itself, a report
  worktree deleted by hand is added again (quiet on a report key that does not read: the writer says it once), a pass with nothing new still pushes what it committed before the mark moves (a branch origin lacks included), a repo's mark is read from the file it writes alone (a nested repo never takes a top-level namesake's), `keel line` also runs on the pass that closed the last ask, a key whose repo label holds a space reads whole, and C10/C12 skip only the report branch that holds the marker. Asks
  are `Reversible: no`, so keel's stand never answers one for the owner (a plain `yolo` still would). keel's `list` (so helm's board) reads `docs/tidy/`, in a checkout
  and in a worktree. Cases: `tests/test_tidy.sh` 14, keel's `tests/keel.sh` (`list`).
- `regatta tidy --apply` (tidy-pass S2): C1's red automerge PR is labelled `lander-hold`, a fix seeded beside its
  branch and the seed dispatched, never a push onto the PR; C8's stray briefs go on one cleanup branch off origin's
  main, landed through `autofinish-run --rule A --by tidy` (rule B only where the sweep starts B: the laptop, past its
  launch door); C9's stall issues whose every branch landed close through
  the tick's road under its issue_hold, five a pass, never a bug, budget or contact. Every command runs under
  `REGATTA_UNATTENDED=1`, `--repo <absolute path>` on each, never `--merge`, `--yolo`, `--force`, a pin or a priority;
  no write to a branch with an open ready PR; judged by origin's head and the PR's headRefOid; a locked or live branch
  skipped; nothing cancelled in the queue. Starts stop at the live `wharf-runs/tidy-max-starts` (4; `--max-starts`
  lowers it) and while `account pick` finds no login under `lighthouse/week-max`; tidy's own lock, and autofinish's
  `sweep.lock` around each start. `tidy --limit KEY` is the limits' trial read; `wharf-runs/tidy-todo-starts` (1) is
  read for S7. `tidy` joins `BY_WORDS` and `FINISH_BY`, never `PERSON_BY` or `MERGE_BY`. A typed run stays dry.
  The build review's fixes: the fix brief names no `.md` path (pickup would route the design doc to every seed); a
  fix topic is cut to fit pickup's 40 characters; a seed not pushed or not dispatched gives `lander-hold` back, and any
  C1 attempt that wrote counts against the cap; a branch whose host was never read is skipped as unknown; C8 refuses an
  unread PR list and sees an earlier day's unlanded cleanup on origin or in a worktree; C9 closes under the tick's road
  lock, never an issue this host's tick holds open, and an issue naming a fenced branch never reads all landed.
  Round two: C1 labels only where origin's automerge.yml reads `lander-hold` (the lander's own test) and never beside an
  earlier unstarted fix seed; any host whose worktrees did not read leaves every branch unknown; C8 lands only where the
  sweep would (the repo's mode read, rule A or B by its paths, a gate never); C9 reads the cap's room under the road lock,
  counts every try, and writes each comment where the tick's `phone_pushes` counts it; no caller's `GIT_*` or login
  rides into a write or a start; seeds are named by the local date, as pickup names them; an unopenable state folder
  says so.
  The landing's review: an earlier day's cleanup worktree holds C8 back only while its branch never reached origin (a
  landed cleanup's kept worktree no longer does), and the stray-brief lists read `ls-tree -z`, never a C-quoted path.
  Its fix round (D1-A): C8's rule B, a stray that is no text record such as a brief's `.review` sibling, is the
  laptop's only and waits for the sweep's launch door, as the sweep starts B, so off the laptop it is listed, never
  landed; an earlier fix seed holds C1 back only while open (on origin, or here and never pushed), so a topic reused
  after its seed landed is seeded again; and a C9 close whose comment failed counts no phone push. Its build review:
  C8's cleanup worktree is added `--no-track`, so a cleanup whose push failed holds the next pass back rather than
  reading as pushed; a binary stray is never landed, as the sweep never lands one; a stray's path is matched as git
  holds it; and `--help` says the tool acts under `--apply`. Its landing review: C8 starts nothing on a host whose
  sweep is disarmed, as the sweep starts nothing there; a branch the laptop's name carries, read only through its GitHub
  stand-in, is skipped as unknown (a live session there cannot be seen); and a start cap present that does not read is
  0, never the default.
- Tidy's re-landing review: a confidential scope's yard, retired, stays counted and never named; a stall lands only on a
  merged PR whose head holds a ref this repo holds, asked per branch (`--head`), and a read that failed prints its
  landed count as unknown; C10 and C12 read unknown where an open-PR list failed, was skipped or cut at its limit, or a
  host's worktrees did not read; incomplete restack logs and unread hold labels mark C2 and C7; a live session in a
  subfolder or a nested worktree is that worktree's alone; a never-pushed branch is unpushed, never origin gone; the
  shared scope queues are read and counted as confidential; a PR red before every main run read is skipped as main
  unknown; an unparsed log stamp is outside the window; an unread TODO.md, queue or hosts ref prints unknown.
- Tidy's landing review: a finish pinned to a host the fence blocks is counted, never named, with or without a row
  in the hosts ref, while a retired open host keeps its pin's unpin ask and is no confidential host; no laptop key
  makes no `laptop` host; an unread fleet ref probes no ssh peer (a configured laptop's stand-in says why); a local
  probe that never answered reads unknown, a restack-log failure alone voids no worktree count; a diverged laptop
  branch is stale, never a push ask; a merged list that did not read withholds landed-stall claims.
- `yard-node mounts [--node NAME] [--check | --apply]`: a Linux node's NFS mounts come from the config dir, not a
  hand-edited fstab (the owner, 2026-11-18). The node's `nfs` key lists its shares; `wharf-runs/nfs/server`, `root`,
  `options` and `refuse` say where from, where to and what never. It renders one fstab block; `--check` sends
  `node/nfs-mounts.py` over ssh, read only, and reports ok/owed per step (the client, each fstab line compared field by
  field with a hand-made one said equal or not, each mount point, each automount unit); `--apply` makes them under sudo
  over `ssh -t`, a copy of the old fstab kept beside it, stops the units of a share its block dropped (keeping a
  `# dropped: <path>` marker in the block if a stop fails until a later run stops it, while leaving hand mounts and
  NFSv4 submounts under the root alone), and refuses unattended as every write verb; block markers that do not pair are
  a FAIL with nothing written, and a crash on the node is exit 3, never a verdict. An empty `nfs` takes a node's block
  out. `yard-node check` judges a node's mounts too.
- The D5-A round's build review (overhead-s7): landingready's `step_open` finds keel through the core's `tool()` first,
  so a plugin installed in its own folder no longer reads every step as open; the hand-over reads a saved brief's
  `Steps:` lines only, as G4 does, never a `keel step` command it mentions; a refused push of the restored brief after a
  held or capped vendor end keeps the outcome and says so in its reason, where the run read as failed (a stop during that
  push stays a stop). Its round 2: `prepare` writes the published receipt on the curated tip before `publish_intent`'s
  network calls, so a kill there no longer leaves a receipt read as an earlier history's (restore-brief found nothing).
  Its D6-B round: a stop during that push no longer ends the review record a second time (a held end kept its reason,
  where the stop's replaced it); a scope's shared-store claim and dispatch's first gate read this berth's own
  preparation again, as before round 2's skip, which let a spawn whose `.review` left with its prepared brief run open
  (the tip mismatch is TODO.md [overhead-s7-next]'s). Its review: a vendor build merges main by the start merge's road
  (planmerge, one merge run) before each preparation, so a main that moved with a conflict during the build or under a
  round's check is settled as main's launcher settles it, where it held as a rebase conflict; restore-brief waits (exit
  2) on a preparation source commit not on this host, where it refused for good. That merge holds on a fetch blip or a
  merge run that cannot start, as check_once's does, never a `failed` build charged to the arm.
- scope-queue's landing review: a put of the branch from the host holding its local fallback (the run's own `--next`, a
  re-dispatch) goes to that folder instead of "busy transferring"; an unread reservation drops its staged intent, so
  exit 4 means nothing will run; a transferring local entry can be cancelled; retirement removes a gone host's
  reservation with a card; a scope's own run live off the berths puts its next step in this host's folder; and a host
  with no fleet home claims nothing from a scope's store, whose start `mine` would refuse. A failed reservation puts
  back whatever local entry its put replaced, an active fallback's reservation is re-keyed in one conditional write
  rather than released first, and a reservation's origin is compared by `url_key`, so a respelled origin still
  releases it. `held_here`'s comparison of a local branch with no worktree applies to open-fleet puts and run ends too,
  live at merge, not only once a scope names `queue_repo`.
- `builder-host check` accepts a kept run-cap row above the owner's published cap, explaining that dispatch
  enforces the lower cap. Zero and invalid rows still fail, with a live-limit repair that overrides them and a
  Mac's explicit `make --cap` alternative for a base row; a bare make or another `yard-node up` keeps the row.
  Matching owner and builder rows stay valid when the shared cap drops; the repair uses the effective cap so
  its live-limit read-back passes too. An owner row that would undercount the builder still fails check.
- `build-review prepare` keeps a carried brief by its (path, text) pair: a text on the path of the intent or of an
  older brief leaves only when that one names every step it does (the same brief, edited), so origin's second text on a
  shared path no longer goes at the next preparation. A restore refuses (`prepared_restorable`) a carried text on a path
  it fills that names a step the text put there does not, and the preparation stays the evidence (overhead-s7 D4-A).
  Only an open step counts: a done or superseded one's text neither rides nor refuses, so a same-day `--next` written
  over a done step's brief still ends cap, held or diverging. `prepared_behind` reads an earlier step's preparation
  while a newer brief of the topic is on HEAD (a next step that runs no preparation), for keel's G4 and for the spawn
  readers: a spawn whose `.review` left with its prepared brief is judged, for an open caller, on the validated source
  that holds it, as main judged the seed; a node queue's caller is still refused. An earlier step's receipt counts as behind when its path
  holds another text (a same-day next brief written over it), and an edit a no-brief preparation takes as the new intent
  carries the old one, judged by the same rule. On such a path keel's G4 reads the newer brief alone, and `--mark`
  that receipt's text only when it owes an open step the newer brief does not name (keel's D5-A line).
- Round 2 of the D3-A round's build review: a refused intent publication sets this clone's word to what origin holds
  (fetched) or drops it where origin holds none; `fetch_carried` parses the intent commit it fetched rather than fetching
  again; a stop inside a branch push that landed says the preparation was published.
- Round 1 of the D3-A round's build review: a stop marked outside a git call (during the message scan) stops
  preparation's next git call before it starts, so the push never runs after it; a stop during the push or the intent's
  publication is raised once the published receipt is written, never swallowed; an end with no receipt beside a live
  published intent keeps that intent's obligations in its tombstone; a publication origin refused puts this clone's
  intent ref back on what origin holds; origin's differing text of a carried brief rides after this host's rather than
  being dropped; and the vendor launcher hands `prepare` its stop as SIGTERM and waits (`run_stoppable`), never
  subprocess.run's SIGKILL.
- overhead-s7's D3-A round: `build-review prepare --keep-brief`, which the vendor launcher passes whenever it names no
  brief, keeps a brief at the receipt's path that differs from the saved intent on the branch (the launcher's rewritten
  next brief, for `--next`) and takes off only the intent's own text; the Claude road still takes an edited restored brief
  off as the new intent. A chained step's preparation keeps this host's text of a carried brief ahead of origin's copy
  on a shared path, so a restore brings back the local one.
- Round 2 of that review: the build prompt merges origin/main and settles conflicts before `prepare` again, and a
  rebase conflict at preparation is merged and settled once rather than held; a chained step's preparation reads
  origin's obligations beside an older receipt here; the `-raw` backup moves only once the receipt naming it is
  written; an older brief that brings back the spawn's `.review` gets its reviewed seed commit too; a re-preparation
  takes an edited restored brief off as the new intent (a restore rebuilds the seed from it); and a finishing marker
  removed meanwhile no longer fails a published preparation.
- Round 1 of that round's build review: a restore that brings back a spawn's `.review` commits it first beside the
  text it vouches for, read from the original seed under the pinned source (`reviewed_seed_group`), so the spawn
  gate's seed still passes after the brief was edited or a Redesign? item was written into it; and a loop's end
  leaves its preparation's obligations on origin's intent ref (`carried.json`, nothing that restores), which a
  preparation on a host with no receipt of the branch takes as `carried` (`fetch_carried`), so a chained step
  claimed elsewhere keeps the earlier step's brief.
- node-up has a `uv` want (node-uv, 2026-11-19): uv and uvx, installed as the node user into its `.local/bin` by
  Astral's standalone installer at the pin `0.13.7` (`UV_INSTALL_DIR`, `UV_NO_MODIFY_PATH`, `UV_DISABLE_UPDATE`: no
  rc edits, no receipt for `uv self update`, though one an earlier install left still allows it: the verdict then fails
  it and `up` puts the pin back), said `ok`, `made` or `FAIL` as spacesheep and agy are, and read by the
  verdict against the pin with uvx at the pin beside it. The `finish` profile wants it, so a finish node can run the
  checks of repos that test with `uvx pytest -q`; `scope` does not (its repos are its confidential scope's, none named
  as needing it). `up` reads the node folder's own `wants`, copied from the profile only at `add --role`: a node made
  before this change (or `--like` one) gets uv once `uv` is added to its folder's `wants`
  (`wharf-runs/nodes/<name>/wants`) before its next `yard-node up`.

- A dispatched run whose needs name `chrome` starts its claude with `--chrome` and allows the extension's tools; any other
  run gets neither. Its prompt's first act calls the extension's tab tool once, and a run the extension does not answer
  ends on one waiting line (relayed where the run has a skipper's road), never blind. Before this the queue routed the run by the host's feature line and the
  session started without the extension's tools (logins turn Claude in Chrome off by default). Where several browsers
  are connected, the gate selects the first local one itself (`select_browser`) instead of stopping on "none is
  selected", and asks for its tab group with `createIfEmpty` (probed on iPro, two browsers, 2026-11-18).

- Scope queue Local fallbacks reserve shared branch ownership before becoming claimable; existing shared activity
  or an unread write grants no local ownership. Durable intents recover interrupted reservations, and local ends
  and migration release or convert their own reservation conditionally. Scoped start authorization now fences
  retirement with an atomic fleet lease update and host-only start activity beside the hosts rows. Migration checks
  held work and origin possession for ordinary unpinned local finishes too. Regression cases exercise both orders
  of the retirement race, existing peer ownership, interrupted fallback publication and unsafe finish migration.
  The finish queue fixture explicitly replaces reused scratch branches on origin instead of silently keeping an
  earlier tip after a rejected push (`test_scope_queue.sh`, `test_finish_queue.sh`).

- Scope queue retirement also checks scoped activity in each fleet lease attempt. After the declaration, scoped
  claims are recovered conditionally by entry, claim, job and activity; retries, sweeps and peer claims complete
  interrupted cleanup. `held_here` compares a local branch with origin even without a checked-out worktree, so
  unpushed heads stay protected. `has` uses the same conservative offline-scope routing as `queue_holds`, returning
  unknown for omitted cached keys that could belong to the scope. Writes-only migration rechecks automatic finish
  pins and releases them once held work and the landing's tip reach origin, preserving genuine held work and typed
  pins. Cases cover recent activity, unread queues, a lost fleet lease, interrupted cleanup, a newer claim, a peer's
  recovery claim, unchecked local heads, omitted cached keys and finish pins (`test_scope_queue.sh`).

- Scope queue review fixes: migration reserves each local entry durably as `transferring` before publishing, holding
  the local lock through publication and removal. The shared copy and a permanent migration receipt make interrupted
  transfers recoverable even after another berth consumed the entry. Scoped start permission freshly checks the
  fleet's retirement word and fails closed when it cannot read. Scoped puts inspect held work independently of local
  feature eligibility and keep an inconclusive put local. Writes-only sweeps replay scope outboxes and migrate local
  entries while claims stay disabled. Offline scope holds follow routing; absent cached keys prove no absence.
  Regression cases include interleaved claims, interruptions before and after publication, an aged receipt, retirement
  during authorization, an ineligible putting berth and an unread worktree (`test_scope_queue.sh`).
- `pickup`'s move reads every laptop in `regatta/laptops` as one: from a Mac that is no laptop, a move to the second
  laptop is prepared here and finished there; between the two laptops it still needs an ssh alias, as neither pulls
  from the other; `/move --to-<this host in another case>` is this machine. The move skill's closing line names the
  laptop the move goes to; `rc-hosts` names each laptop a machine (docs/two-laptops-2026-11-19.md).
- Tidy retains origin, mergeability, tip and branch-enumeration read failures as uncertainty, withholding
  unverified PR plans and landed-stall claims. Peer probes use the configured projects root and registered
  Claude account homes, including host-specific Orca homes; unreadable project configuration is incomplete.
- A host's queue claim and the claimed job's start count room the same way (claim-start-room, 2026-11-19; a build
  Mac claimed finishes on 2026-11-17 that its own start then refused, "4 other runs are busy" at a cap of 3, and handed
  back a sweep later). A finish's start is `finish-<topic>`'s and counts its branch's build run like any other, so the
  claim counts it too (`start_topic`) and never reserves a finish `waiting` on that run's slot; a finish behind a busy
  build run on a full host now stays queued with the cap's words. The claim waits on dispatch's start lock 10 s, not
  150 s (`CLAIM_LOCK_WAIT`): no claim while a run is starting here. A start of the queue's (a fired build, a claimed
  finish's `--start --queued`, a vendor build) that gives up on the start lock goes back `refused --start-held`, held
  only until this host's next claim, never removed with a card nor left claimed until the sweep reads it as stalled.
  A claim that gives up on the lock leaves `claim-owed` beside it, and the start holding the lock claims once after its
  record (`owed_claim`), so the slot that claim found does not sit idle until the next sweep.
- autofinish no longer waits on the week's pace (the owner, 2026-11-17: "remove budget guard from autofinish … it
  should, however, pick an account using the normal dispatch logic"): rules A, B, E and M start on a tight week, the
  `skip: week tight` line and `landing`'s `waits|week-tight` are gone, and dispatch's yolo launch no longer declines a
  tight week. The account pick is unchanged — `account pick --for finish --repo <repo> --overdraw`: no login with room
  still skips (`skip: no account`), and an overdraw is a start whose runner takes it by its own `--overdraw` pick.
  `week_tight()` keeps its `tight` verdict for the build gates that read it (dispatch `--if-room`, keel lookout,
  wharf's ship steps, helm's build redispatch).

- `claude_code.py`'s `status()` reports `pending_tool` (`{"tool", "call", "at"[, "subagent"]}`) when a session's newest
  transcript entry across `<session>.jsonl` and `<session>/subagents/*.jsonl` is a `tool_use` with no matching
  `tool_result`, so `helm`'s `stalls.py` surfaces an unanswered `tool_use` older than 35 minutes at once; stand-in
  unattended subagent permission-ask and adapter tests in `test_dispatch.sh` and `test_harness.sh`
  (`unattended-ask-deny`).

- The fix round for overhead-s7's three findings left at the cap (D2-A): a stop pending when prepare's rollback, or a
  failed rebase's abort, begins never skips the rest (`stops_deferred`; the refusal still names the stop), and a held,
  capped, asked or Redesign? restore brings back the earlier chained steps' briefs (`carried`) with the dispatch brief
  (`prepared_restorable`), so keel's landing gate still holds their steps; a carried brief with no safe path refuses it.
- Round 2 of that review: a SIGTERM during `prepare` only marks the stop, and landingready's `git()` raises `Stopped`
  once the running git ends (no child killed holding its index.lock), which every best-effort catch re-raises; a
  chained step's preparation carries the earlier briefs (`carried` in the receipt and its published payload, which
  still reads without it), so keel's landing gate and handover hold their steps as main did with both briefs on
  the branch; a git timeout in the saved intent's read is a restore for now, not for good; the vendor's curated
  message leaves out the launcher's checkpoint and restore subjects.
- The build review of overhead-s7's D1-B round: `prepared_unread` waits on any reader error (a git timeout, a
  refusal), restore-brief exits 5 for evidence no retry fixes and dispatch's fire says "refused for good" for it,
  the build prompt asks for the lane before `prepare` (a docs lane prepares nothing), `prepare` replaces a
  `finishing` marker older than two hours and turns a SIGTERM into a refusal so its rollback runs, and a curation
  that changed the tree is refused in its own words, never git's diff text.
- A failed module check ends with a bounded summary naming the failed suites and their assertions, shell errors
  or nonzero exits, including failures before the lanes start. The vendor launcher's 30-line excerpt now carries
  the failure through later passing suites (2026-11-16); stand-in shard tests cover each path.
- `node-git-identity`: `node-up` and `builder-host make` write the node and builder logins' git identity where absent (`yard node agent`,
  `<login>@<the tailnet DNS name>`, or `@yard-node.invalid` until tailscale names one, made over once it does; an
  identity someone set is kept, as is a builder's earlier `Regatta builder` pair). Placeholder upgrades also work with both global Git config files present, preserving
  unrelated XDG settings and included identities. Its verdict fails a login `git var GIT_COMMITTER_IDENT` refuses: a host name with
  no domain gives git none. The node's setup and verdict ignore temporary Git environment overrides and the caller's
  clone, so a conditional identity cannot hide missing global defaults. `builder-host check` also verifies the builder's saved identity,
  disabling Git's automatic identity guessing even when the login's config permits it. dispatch's `after_merge` tells a conflict
  (unmerged paths) from any other refusal, which it says in git's words as a host failure that hands a claimed entry
  back, never dropping it as "conflicts" (`tests/node.sh`, `tests/test_builder_host.sh`, `tests/test_after.sh`).
  Both identity writers preserve another writer's newly acquired config lock during cleanup and repair empty included
  identity fields idempotently, verifying the effective value before reporting success.
- Workspace trust reads the repo's real path beside the path as written, the key Claude Code reads: a repo named
  through a link reads trusted when its physical path is, and a key spelled through a link never vouches for the
  physical repo, which Claude Code would stop at its trust dialog (`test_dispatch.sh`).
- landingready dates every source pin it makes (`record_pin`, a `claude/pins` line in the common git dir), so wharf's
  archive pass can prune it after the archive's TTL (overhead-s7 D1-B, 2026-11-17).
- council-allowlist: harness's research mode, for a council's run (`--council`), passes a confidential home whose scope's
  council allowlist names codex, on that login alone (bin/jev's council_scope, the vendor fence's login=); every other
  research run, and the copy's own judgement, as before.
- Node clone and up passes heal sessionpipe's eligible control folders. An unpaired node names the
  exact owner pairing command; a name differing from sessions fails with the sheep gate repair. No
  pairing is automated.
- `dispatch-queue claimable [--json]`: how many queued entries this host could claim now, lighthouse's reef's run
  demand. Each is judged by `claimable()` as the claim calls it (the start floor, a refusal here and a need the host
  lacks keep an entry out), a live run's own `--next` counts none (busy holds its run), an `--after` counts once the
  after test's last word here, said since the entry's put, names no hold (read, never judged again), and a host that
  claims nothing (queue-mode writes, a DarkWake, retired) or a store that did not read counts none.

- The builder coin weighs sized briefs per arm (`SIZE_ODDS`, times `wharf-runs/builder-odds`): a worker or Sonnet
  brief draws, at equal odds, Opus 1, Sonnet 2, Argon 2, GPT big 1, GPT mid 2, Carbon 1, so smaller builds sometimes get the larger
  models; an sr-worker or Opus one Opus 4, Argon 1, GPT big 2, Carbon 2, GPT halved for spend. Replaces 2026-11-14's
  whole vendor share per size. dispatch's fire-time size drop follows: an Opus word on a worker brief now fires (vendor
  words already fired as drawn); rows carry `sized_odds`, a sized brief's weights as the host
  reads them at the row. The weights are live limits, `wharf-runs/builder-odds-worker` and `builder-odds-sr-worker` (`SIZE_KEYS`;
  `SIZE_ODDS` is their default), so `regatta limit set` retunes them with no build. The owner, 2026-11-16.

- `node-builder-fixes`: four faults a node's builder probes hit (2026-11-16). (1) node-up's step 9 runs `builder-host make`
  with no `--cap`: an existing builder row stays, and make seeds a new one from the owner's `wharf-runs/run-cap` row for
  the builder's row, else this host's, else 1 (`default_cap`): the fixed 1 started a vendor build only while the node ran
  nothing. (2), the owner's Antigravity row missing from a node's walk, is `node-agy-walk`'s: its routing row carries the
  Mac's confinement, where this branch's carry wrote the owner's row unconfined, so the carry was dropped in the merge.
  (3) step 8 writes and loads the Codex builder's `yard-codex-<builder>` profile wherever `/etc/apparmor.d` is (the payload's
  `yard-codex-userns` asks for `apparmor_parser`, which the load needs too), never gated on the userns sysctl's reading (every up on that node took its "rule is off" road), and
  `yard-node check` fails a running guest whose Codex builder lacks the profile or its load. (4), a failed vendor build's
  Claude retry losing its pin and needs, is `vendor-end-loud`'s: its one retry is the entry itself, which a case proves
  through the real `free_fields` (`tests/node.sh`, `test_builder_host.sh`, `test_vendor.py`).
- `node-screen`: the agent guest installs `screen`, where dispatch starts every run; a node made from a minimal image
  (ubuntu/24.04/cloud) failed each build it claimed, "screen did not start" (`tests/node.sh`).
- `run-vendor`: a moved main that conflicts with a vendor build's branch, at its start merge or the check's CI-road
  merge, after keel's plan-header settle, goes to one merge run (`merge_run`, merge-hold-heal) instead of a hold that
  pages. On a builder row (`wharf-runs/only` names the arm: every vendor build's host) it is one fresh turn of the
  build's own CLI and model on the launcher's open merge (docs/merge-hold-heal-2026-11-17.md D1-B), which resolves,
  runs the conflicted modules' suites through `check --only` and writes its verdict; elsewhere a Claude run
  (`dispatch --start`, Sonnet `high`, named `merge-<topic>`) that merges and leaves the merge open. The launcher proves
  it (the verdict, no unmerged path, no conflict marker, nothing unstaged or untracked), commits it with a
  `Merge-run: suites passed` line, and the build goes on; anything else is aborted and reset off the branch (a commit
  kept as `refs/merge-runs/<session>`) and holds with the run's reason. One run per (branch, main tip) in the common
  git dir's `claude/merge-runs.json` (a refused Claude start waits, exit 4, and holds after `VENDOR_MERGE_WAITS`, 3);
  none starts with under `VENDOR_MERGE_FLOOR` (900 s) of the build's time left; an `ask` branch holds; a time-out or
  the launcher's own stop ends a Claude run's session (`dispatch --end`) and resets, and one `--end` cannot end keeps
  its merge open, a commit it made kept as a ref with the branch moved back, the build's end pushing nothing.
  Such a run left alive also marks the worktree (`claude/merge-run-left` in its git dir): every later merge of main
  and every push there refuses until a person removes the mark, so a squash its session commits is never published;
  the start merge merges the main sha it read, so a fetch between the read and the merge never spends the run.
  A refusal before a builder's CLI starts (agy's limits, the fence) spends no merge run; a proof or commit that fails,
  a non-UTF-8 file included, holds and resets; a merge already open when the launcher starts holds, never aborted.
  Every merge and commit the launcher makes takes commit_dirty's identity guard (a builder login with no
  `user.email` merges and commits as its vendor), and a commit refused anyway (a hook) aborts the merge, resets to
  the old tip, spends the tip's merge run as `held` and holds with git's words. The verdict is read without
  following a link (a link holds, its target never quoted) and taken out of the index if the turn staged it; the
  conflict list is read NUL-separated (a non-ASCII name is staged and proven) and named capped in the prompt; the
  marker proof is commit_dirty's `CONFLICT_RE`; a stop before the turn's CLI started, and an agy turn that sent
  nothing (its start is the send, not its pid), spend no merge run.
  `dispatch` records a merge run's `merge_for` (`DISPATCH_MERGE_FOR`) and `no_push`, which dispatch-rc's `push_run`
  honours on every end road, turns its checkpoint's push off, and knows the `merge` verb.
- A confidential scope's queue is shared by its berths (scope-queue): where the registry names a scope's `queue_repo`
  (one of the scope's own repos, in no other confidential scope, cloned with an origin that is not the fleet's home)
  and its `berths`, `dispatch-queue` keeps the scope's runs, the spawns out of it and its landings on that repo's
  origin (the fleet's ref, CAS and lease; its own cache clone and outbox), claimable by the scope's berths alone and by
  any of them, so a putting host that is down, full or claims only force work never holds the scope's queue. A torn
  registry refuses both the put and the claim; a spawn is marked and judged as one at claim, and `dispatch` reads a
  `scope=<marker hex>` queue id as a caller inside the scope. Each sweep moves a `queue-local/<scope>/` (or `_spawn`)
  folder's queued entries into the scope's store once it has one, one `scope-migrated` event each, never over a newer
  word of the branch there (a live entry, a departure or a relay since the put, a tombstone that ran the finish's tip:
  the local copy goes; an older unclaimed put there is replaced). It keeps here, judged again each sweep, a drained
  landing until origin holds its tip, an entry no berth of the scope may take, and a folder two scopes' names spell.
  A claim takes nothing from a scope's store in a pass whose fleet retirement read failed; `has` answers 4 for a
  branch an unreachable scope store's last fetch names; `cancel` answers 4 under a torn registry, `find` and the listing
  each judging one registry read (cancel's outbox flush reads its own first). A scope store's cache clone and outbox are named by the scope's marker, never its spelling; a
  drained landing of a scope goes through its folder here; a step a host off the berths holds work for stays in its folder there, pinned (never in the store, where no berth
  has the work); a guarded older put's busy answer supersedes the local copy; scope names fold case only on a
  case-blind disk (probed); `dispatch --queue` names a migration's hold per entry. A spawn or confined put no berth may
  take, or one beside a live run here off the berths, queues in this host's folder as on main; reef's `claimable` judges a
  scope store by its fence; `started`/`ended` under a torn registry answer 4; the migration replaces only the older put
  it judged (`expect`). Every put to a scope's store is judged for held work, `--prefer` or not, including a fire-time
  refused put, whose refusal history stays. The migration discards a superseded local copy before checking its holds;
  otherwise it holds an entry while that branch runs here, never for another branch sharing its topic. A claim and
  dispatch's first fire-time judgement use the tree the run uses: an ahead local head, origin for a behind or absent
  head, and origin on divergence with a final refusal handed back. A worktree that could not be judged is said unknown,
  never work origin lacks. A relative `queue_repo` origin resolves against its repo; reef counts no scope entry in a
  pass whose fleet read failed, or on a retired host even when the fleet queue has no entries.
  A scope without one
  keeps the local folder, and `dispatch --queue` names it and why per entry (`store_note` in `--json`). An offline
  scope repo holds the branches routing could place there, with cached keys proving presence only (`queue_holds`). A landing of a scope whose berths leave out
  its putting host is claimed by a berth (closes TODO.md's land-berths). A shared store's queue id names the scope's
  marker (`scope=<marker hex>`), never its name, as an open caller sees a spawn's.
- `dispatch-queue`'s push reads a lost race as `lost` (the round tries again), never as the home's refusal: a lease word
  (`stale info`, `cannot lock ref … but expected`, `incorrect old value`, a held lock) on a line that names no refusal
  wins whatever else the text holds, `[remote rejected]` alone is no longer a refusal word, and a rejected ref that names
  no refusal is lost; `refused` takes the home's own words only (a decline, permission, authentication, 403, a rule).
  A ref the home's own reason refuses (`(pre-receive hook declined)`) is refused whatever the hook's `remote:` lines say.
  The `write-refused`, `hosts-put-failed` and a down round's `outbox` event keep push's whole text (`push`, up to 2 KB; a
  contended `outbox` event's `error` is that text, capped the same), and a refusal's `why` is the line that refused, not
  git's closing `failed to push some refs` (queue-refused-race-fix).
- Framework overhead S7's fix round (`overhead-s7`): the put-time spawn readers (the queue's route and claim, dispatch's
  first judgement) judge a prepared branch's source commit when its tip lacks the brief (`build-review prepared-source`,
  D4-A), so a stopped spawn's re-dispatch queues in `local=_spawn` again; a spawn whose `.review` left with its prepared
  brief and that gained a newer brief since is refused for good there rather than read as open (TODO.md
  [overhead-s7-next]); preparation also takes the older briefs of the topic, recording them as it took them, and a restore
  brings them back a commit per brief in date order before the dispatch brief's, all in one move of the branch; a capped or reopening end (held, diverging, asked) restores the brief it retires on origin; the queue keeps
  its pin after a clean end; a branch push that landed but read as failed keeps the curated tip; a re-preparation keeps
  the earlier curated commit's lines; `intent_bundle` refuses an encoded bundle past `BUNDLE_CAP`; `redesign` and
  `answer` refuse an unreadable receipt with 2.
- `finish-stale-tip` follow-ups (b)–(g) (`fst-followups`): (b) a behind worktree whose warm dispatch run will not end
  inside `tip_gate` keeps exit `ORIGIN_RC` (6, so `cold_prompt` blocks rather than start `/finish` in its tab on a tip
  origin moved past beside a busy run), its refusal now names origin's ahead tip (`not fast-forwarded yet:`), and
  `cold_prompt` drops the `/finish --here` hint there; (c) a tree move requires `TREE_MOVE_FLOOR_S` (10 s) of check
  budget and is waited on up to `TREE_MOVE_MAX_S` (60 s) inside `RUNNER_TIMEOUT` and `START_LOCK_S`, never killed
  (`stalecopy.tree_move`: past its wait git finishes on its own, the start is refused, and `cold_prompt` says to wait for
  it); `stalecopy.settle` judges inside one deadline from the gate and as before from its CLI (dispatch's build road), `strict` origin reads stay inside the caller's wait (`strict_left`), and
  `cold_prompt` bounds `origin_moved` to one 10 s deadline and deducts elapsed hook time from its 45 s wait and
  `AUTOFINISH_SEND_BUDGET` (`DROP_JOB` strips it before `dispatch --start`); (d) `--dry` meeting an unfetched origin
  commit checks `follow`, `end_warm` (`--dry-run`) and `porcelain_dirty` before predicting a start (ancestry/content
  still waits for a real start's fetch); `enqueue`'s local fallback re-checks `HEAD` (a move
  there a plain refusal), refusals and `tip_gate(follow=False)` after re-taking the start lock, and `cold_prompt` blocks a
  start whose budget ran out before its gate when it saw origin move; (e) and (f) went with `peer-start` and `land_queue`; (g) `porcelain_dirty` (`--no-optional-locks`: a status cut short leaves no `index.lock`), `tip_relation` (`ancestor_clean`) and
  `fast_forward` share the worktree checks across `tip_gate`, `queued_worktree` and `stale_move`, `autofinish-run` reads
  origin once per start unless `end_warm` stopped a run or `HEAD` moved, and `ORIGIN_RC` reads from `common`. Cases in
  `cold_prompt.sh`, `test_autofinish.sh`, `test_autofinish_run.sh` and `test_finish_queue.sh`.

- `dispatch-rc` ends a dispatched run whose last turn hit Claude Code's usage-limit stop (`"You've hit your 5-hour limit
  · resets …"`, `"weekly limit"`, or `"session limit"`) on the first idle watcher pass (`idle_limit` 0 s, `warm` False),
  writes the login's `exhaustion.jsonl` (matching `account`'s seat deduplication across orgs, weekday reset parsing, and
  default-home resolution) so `account pick` skips the exhausted login, and re-queues an unpinned or host-pinned build run
  via `dispatch --requeue <topic> --repo <repo> --why limit` at its existing priority (`keep_priority`, no host skip,
  leaving login-pinned `--account` entries untouched, and claiming the freed slot on the next eligible login); a landing
  (`finish-…`) or non-requeued run ends on pass 1 with `"idle 0 min, its last turn hit a usage limit"` (classified as
  `"failed"` in `claude_code` and guarded against `yolo_launch` in `dispatch`) and keeps the lander's stop road, while an
  ordinary idle run keeps the 60-minute reap. Only a synthetic or flagged stop on the current main turn counts:
  quoted limit messages and sidechains cannot cut a run, and later assistant activity clears the stop.
  A contended host requeue lock retains the run and entry until a later watcher pass or orphan reap can retry.
  Exhaustion deduplication uses account's five-minute reset tolerance, and expired records never suppress an active
  reset. The Claude adapter also requires synthetic/error provenance before marking a quoted limit as an error.
  Reset wording is resolved at the transcript entry's timestamp, so delayed observations keep expired resets expired.
  Before ending an automatic limit requeue, the command revalidates the same session and stop turn; a resumed session
  or a newer turn returns `LIMIT_STOP_CLEARED` (exit 5), drops its pending outbox op and keeps the watcher running.
  The landing reader requires the API error flag for non-synthetic limit text, and the adapter skips sidechains.
  After a refused or timed-out requeue, both watcher and orphan fallbacks reload the run and require the same
  identity, idle status and exact stop turn before ending it; resumed, replaced or unreadable runs are retained.
- `autofinish-run`'s put fallback (the queue's exit 1 or 6 with no JSON) asks `finish_runs_here()` before calling
  `start_here`: on a host closed to finishes (`-finish-queue`, a builder, an unprepared node) it never starts the
  landing here and exits 3, printing the `dispatch --queue-finish …` line to run again on its own line. It puts no
  second time: an exit 6 already holds the queue's own tries (S14), and an exit 1 (no home, a bad argument) does not
  change. A host that runs finishes keeps the fallback. Cases in `test_finish_queue.sh` and `test_autofinish.sh`.

- dispatch-queue's job install and sweep/poll ensure, dispatch's one-shot and its re-arm, dispatch-rc's tidy-soon and
  `systemd-launchctl` load no temp HOME's job into the real launchd (rc-hosts' tidier loader, clock, builder-host,
  orca-serve-agent and `install.sh --schedule` are not guarded yet, nor other modules' launchd installs: the `install.sh` of
  helloworld, plumb, lighthouse, aurora, sextant (two jobs) and helm, helm's skipperlib and lighthouse's hookwatch; check's sentinel sees rc-hosts' and orca-serve-agent's bare `launchctl`, while
  clock calls `/bin/launchctl` and builder-host sets its own PATH, so only their suites' stubs hold those). `bin/jobguard.py` holds the rule: with the real
  launcher (the bare word `launchctl`, a path to `/bin/launchctl`, or `systemd-launchctl` while a command its
  bootstrap of that plist runs is real: `systemctl` always, `systemd-run` for a transient unit) a plist outside the real user's `Library/LaunchAgents` is refused, the home read from the
  password database (`pwd.getpwuid(os.getuid()).pw_dir`), never `$HOME`; any other word is a stub and the rule does
  not apply. dispatch-queue's job install (`start_job`, the start-failed road) and its sweep/poll ensure (`job_load`,
  a `job-refused` event), dispatch's one-shot and its re-arm, and dispatch-rc's tidy-soon ask it before a bootstrap,
  each refusal one line naming the plist and the real home; `systemd-launchctl` asks it too, and holds its unit folder
  to the real home's `.config/systemd/user`. Each sweep pass also boots out any job launchd holds under this host's
  prefixes (current and previous, and the code's default `org.regatta.claude`, which any call naming no `--prefix` uses whatever the config: the
  2026-11-14 leak was a bare `claim`) whose `launchctl print` path is under `/var/folders`, `/private/var/folders`, `/tmp`
  or `/private/tmp` (`drop_leaks`, a `job-leak-dropped` event in `queue.jsonl`; the plist in the real LaunchAgents is
  left: the pass's poll tending loads the poll again, and the next `jobs` the sweep, as `job_load` now reloads a label
  launchd holds from any other path; builder-host's `$TMPDIR` probe is never dropped). And tests/check.sh puts a sentinel `launchctl` (and, off macOS,
  `systemctl` and `systemd-run`) first on every suite's PATH that refuses and records a job-changing verb, so a case
  that reaches the real launcher fails the check. On 2026-11-14 two hosts' checks loaded
  `org.regatta.claude.queue-poll` from a temp HOME's plist; launchd gave the job the real HOME, and on one host it ran
  an unlanded worktree's `dispatch --poll` against the live fleet queue for hours (90 passes, 5 real claims) until the
  owner booted both out by hand. The case was test_queue's host retirement: its `retire.py` ran a bare
  `dispatch-queue claim`, whose poll tending loaded the default prefix's poll through the real launchctl; it passes the
  suite's stub and the fixture prefix now (found by a probe on the bootstrap roads, 2026-11-15).
- A fix round lands itself (framework-overhead S11). A `default` run whose brief's last `#` or `##` section is a
  `## Fix round …` one, bar a `## D-list` after it (its D-items in keel's `- **D<n> — …**` lines; a D-item written as
  a heading, which keel never reads, makes no fix round), with CommonMark fences skipped (`handover.fix_round`), hands its done build's landing to dispatch whatever this Mac's landing
  switch says, at the build's start and at its launch alike, since its landing was asked already: dispatch logs
  `== fix round: …`, its prompt says why it hands over, its record carries `fix_round=1` beside `handed=1`
  (dispatch-rc types it too), and its launch (`autofinish-run --by handed`) skips the switch, carrying the brief's
  blob as the run read it in `HANDOVER_FIX_ROUND`. `autofinish landing --state` reads that record, ended or not,
  as handed with the switch off, so the week and account gates still apply. autofinish-run's put carries the blob
  as the finish entry's `fix_round`, which `finish_bad` takes on a handed finish alone; dispatch-queue's eligibility
  and autofinish-run's claim (judged once its worktree holds the tip) pass the switch only where that blob is a fix
  round's brief that a commit up to the entry's tip wrote (`fix_round_brief`), so the entry's word alone never does
  and a round that appends to its own brief keeps it. A first build keeps the switch's word ("no hand-over: the
  landing switch was off"), and mode ask still holds. A Codex or agy run's fix round is not covered yet (TODO.md
  [s11-vendor-fix-round]). On 2026-11-13 two fix rounds pushed clean and sat 2–4 h unlanded on a laptop with the
  switch off.
- Dispatch login and host pins are independent (2026-11-11; the owner: "I asked to pin to log in, not to the host.
  These should be independent pins."). `--account LABEL` records the login without a host pin; each host skips
  it unless that login is enabled, set up and signed in there. `--pin` and `--on` keep their host rules alongside
  the login, and `--next` keeps its inherited login without adding a host pin. A local sign-in lost after a claim
  returns the entry without a host failure. Known cooldown ends bound refusal skips instead of an extra hour;
  unknown ends keep the ordinary hour. Named entries carry `--login-pin` so older readers skip them before
  claiming; local duplicate rows skip too, and stale logout markers get bounded, label-scoped local authentication recovery.
  Malformed legacy login values skip before the cached lookup, leaving the claim pass free to inspect later entries.
  Compatibility markers are recognized at flag positions, so a note equal to `--login-pin` retains a separate marker.
  Cooldown text is anchored to the account result's observation time (`--refused-at`), so delayed processing
  keeps an expired end expired; a replacement refusal with no skip clears the prior refusal timestamp.
  Mixed refusals use the earliest reset or cooldown, retaining the ordinary retry for unreadable recovery times;
  a cooldown's printed minute is a floor, so its retry is the minute after, and a `resets` row (a soft ceiling, which
  week pace may lift sooner) never holds an entry past the ordinary hour. A login `account` cannot read is no
  verdict on the host (no inelig stamp, the preference kept); an unknown or disabled label reads as not set up.
  A malformed entry's args or deadline map is skipped, never a crash of the claim pass. A typed `--needs` vendor
  draw with a Claude login is refused in its own words, never the queue's waiting ones, and helm's cooling-login
  card for an unpinned entry comes from the host that put it alone.
  A vendor build carrying a Claude login constraint is refused before enqueue; only the dispatcher's permitted
  coin fallback may turn it into a Claude build. Regression cases keep login and host pins independent.
  Existing live entries are untouched. Cases in `test_queue.sh` and `test_dispatch.sh`.

- Run-vendor's initial merge and check's later main merge resolve header-only plan conflicts through
  keel when their git driver is unavailable. Other conflicts still abort and hold, and no partial
  resolution is committed when another file conflicts (plan-header-merge).
  Both merge paths recount complete affected sets after a clean merge too, committing derived
  header changes before checking so components Git skipped as identical get current counts. Only docs
  git content-merged are recounted, and a failed recount reads as a merge hold, never a red check.
  A recount refuses an index that is not clean before keel runs, and commits keel's headers with a plain
  commit of the index, no pathspec (the fix round, 2026-11-16).
  The recount commit carries a `Marked-By: keel recount` trailer, so keel never reads it as the owner's edit,
  and holds only the paths keel staged.
- A prepared build's brief comes back on any host (overhead-s7 D2-C, the skipper's pick): preparation publishes its
  saved intent (`landingready.intent_bundle` beside the receipt's fields) to origin's `refs/build-intent/<branch>`,
  and `build-review restore-brief` on a host with no receipt of the branch adopts it (the bundle verified, the brief
  checked against its source commit, a published tip outside the branch's history here skipped) before restoring.
  The queue pins a prepared step to the receipt's host only where that publication failed. The review loop's `end`
  replaces the ref with an empty tree under a lease, and wharf's archive of the branch deletes it. A preparation the
  branch's history no longer holds (an earlier loop's receipt or ended record) gives way to origin's intent at the
  fire, or restores nothing. The vendor launcher's curated message carries the brief's task and the build's commit
  subjects, each line the message scan would refuse left out. Cases in `test_landing_ready.py` and `test_vendor.py`.

- S12's landing review: the chain cap counts a stop's lineage, so a relaunch on a stop's curated or pushed tip keeps the
  count of the tip it stopped from (`chain_runs`); and a usage-limit chain put keeps this host first where dispatch-queue's
  `held_here` holds the branch here (pending answers, uncommitted work, origin unproved, or no verdict: `fleet_held`).
  Cases in `test_autofinish_run.sh`.

- A finished relaunch or re-finish no longer blocks the next road (framework-overhead S15: a relaunch that moved its
  PR's head before hitting a usage limit left `lander-hold` refusing every later road). The road itself takes over a
  started `relaunch` or `refinish` hold whose session has ended (stopped, launched, `never-started` or buried `died`)
  with no run live on the branch (`hold_over`), with the label left on, so a head that run published unreviewed stays
  held until the new road's own `/finish` reviews it and its `pr ready` lifts it; a refused start, a label that will
  not go on or a disarm that never comes gives the old hold back as found. `lander settle` lifts such a hold only
  where the PR's head is the held head (a taken-over hold's `lift_at`, the head its first road held) and the worktree
  is not ahead of it, as before; `settle` and a road's take share a per-branch hold lock (`hold_locked`), so a lift
  never lands between a road's takeover and its start. `hold_started` records the started `session` in `lander.json`'s `hold` (`lander hold
  --session SID` on the CLI); a pre-S15 record without `session` is never taken over and settles by the worktree's
  ended state at or after `at`. A `round` hold keeps its rule (`pr ready` alone). Unreadable dispatch records, denied
  state or owner lookups, and a live hold's or later session's run all keep the hold; an absent record still allows
  release on matching ended state; completion uses the newest normalized record with a stable path tie-breaker.
  Cases in `lander_cases.py` and `test_lander.sh`.

- `dispatch-queue` creates and configures a cold cache clone under its clone lock. An initializing marker keeps
  other readers waiting until setup completes and makes failed setup retryable, while `Fleet.cached()` returns `""`
  without locking or re-running `ensure()` when `HEAD` is absent or `clone.initializing` stands, and `watch_read()`,
  `cmd_poll()` and `cmd_fresh()` handle `Unreachable` from `ensure()` / offline retirement reads cleanly. Concurrent
  cold-fetch and failed-`ensure()` cases cover initialization overlap, recovery and offline fallbacks; the moving-home
  fetch case now prints its failures for diagnosis.

- A build that prepared for its landing and stopped before its review loop's end (a limit, a crash, a restart,
  helm's stall road) is re-dispatchable again: dispatch's fire restores the brief preparation curated away from the
  worktree's validated receipt, through `build-review restore-brief`, with its `.review` and `.save` (a spawn keeps
  its origin), and commits them before reading it; a receipt that does not validate refuses the fire with its
  reason. A put made on the host holding the receipt pins the step there (`held_here`, a put that prefers no host
  included) while the receipt stands, published or preparing, its loop has not ended on it and origin's tip lacks
  the brief (overhead-s7 D1-B). A put made on another host restores through origin's intent ref (D2-C). Any stop of a
  preparation before its push returns the branch to its raw tip, a scan's timeout included. A prepared build's
  handed landing on a host that claims no finish is refused with its reason, never queued unclaimable.

- A refused preparation (a rebase conflict, a held message scan, a lost lease) puts the branch back on its raw
  tip, so a retry or a dispatch fire finds the branch origin holds; origin's tip outside the build is refused by
  name. A reopened loop's preparation removes a brief a held or capped end restored. The build prompt reads a
  `FAILED main moved` check as no red: prepare again and check once more. The source pin is `refs/build-intent/`.
- The retained-history regression exercises `pr strays`, `ready` and `merge` with an accepted prose
  addition, stale-main edits and invalid baselines, while preserving the original raw backup.

- The finish-readiness suite seeds a real scratch Git checkout before probing preparation evidence.
  Its empty `.git` fixture previously failed outside a surrounding checkout, as on the Linux runner.

- Prepared landings keep their source host because ordinary finish puts do not transport saved
  intent. Held and capped builds restore and commit that validated brief for redispatch; vendor
  launchers publish the restoration. Preparation rechecks both workflows after fetching. The vendor
  ledger regression matches the run's repository as well as its session, which test classes can reuse.

- Vendor preparation and review-record commits use the launcher's fallback Git identity when
  configuration lacks one, as its checkpoint commits do. Configured identities and explicit
  author/committer variables stay authoritative; the regression case disables Git's identity guess.

- Vendor builds in `in_place` repositories retain checks and whole review without preparation.
  Saved brief decisions and owner holds remain hand-over gates after curation. Preparation pins
  and saves recoverable intent before removing a brief, writes receipts atomically, and refuses
  unreadable evidence instead of dropping restrictions or recording a clean end without it.

- Redesign restores and commits a prepared dispatch brief even when its question goes into an
  existing Course. Claude hand-over reads the validated intent, and vendor hand-over transports
  the source objects in a bounded, verified Git bundle before the receiver records evidence.
  Reseeded briefs supersede old preparation evidence; reused vendor fixtures seed independent fires.

- S7's review fixes: preparation pins the original brief's source commit across later curation, so
  principal and hand-over readers can validate its branch and text after removal. The vendor launcher
  reprepares and retries a moved-main CI refusal before any builder repair or review round, and holds
  if main moves again. Vendor fixtures create their own docs directory and judge the launcher's raw
  checkpoint separately from the final curated message. Cases cover saved principal intent, durable
  coverage, retained-history publication, moved main, docs repairs and owed step stamps.

- Builds finish their wrap-up and prepare history before each whole review (framework overhead S7).
  `build-review prepare` keeps the raw backup, saves the brief's intent, removes its sidecars, proves
  the curated tree, rebases and publishes the branch with an exact lease after checking remote containment.
  A conflict, remote edit or refused message scan holds; nothing readies or merges a PR. The vendor launcher
  owns the same preparation and supplies saved intent to its reviewers. Checks of prepared tips forbid
  merging main. Build ends ask the live coverage judge and save a versioned `coverage` object and the
  preparation receipt in both records and the durable log; `covers --json` rejudges the current tip.
  Self-credit, vendor policy, principal and in-place holds remain. Cases in `test_landing_ready.py`,
  `test_build_review.sh`, `test_dispatch.sh` and `test_vendor.py`.

- An up-to-date push is attributed only when origin matches the captured owned HEAD; the recorder never
  substitutes a later writer's HEAD. Inferring a stopped login's aliases and reset preserves unrelated explicit
  exclusions, carrying them as `finish.skip_always` through the queue so only the inferred exclusions expire.
  Explicit deadlines keep their existing whole-list meaning. Cases in `test_autofinish_run.sh` and `test_finish_queue.sh`.

- `node-up`'s `up` writes the node user's `wharf-runs/host` (canonical stripped lower-cased `--host`, `<name>-agent`)
  when absent, leaves an equal value alone, and fails before any mutating step when another or unreadable value is
  there, passing the canonical host name through every downstream step and verdict so a cloud guest agent resetting the
  kernel's transient hostname never renames a node's queue row. Cases in `tests/node.sh`.
- `build-review picks` reads what a pick does (framework overhead S13): keel's held classes are read over the whole
  block's options, the picked option's own text naming the class, so a held class in another option makes the pick an
  ask, never a take (no word list decides what an option points at). Every money and deletion hit stands, including
  a fraction-of-a-cent tolerance and a test stub line: the skipper's D1-C drops both free-text clearances. A
  `Reversible: yes` pick naming a listed option, held by its class or its
  condition, prints `ask <head> — <pick> — <why>` (exit 6 when nothing stops) for the run's skipper to answer;
  `cap-action` exits 6 with the asked end it owes when asks alone hold the cap and every row is an ask; a pick naming no listed option stays a
  stop. `build-review end` takes `--outcome asked` for that road, refused unless the last round's picks hold an ask,
  no stop, no open S1 and no cap hold but its asks. A narrow round recomputes that judgment at the end, without relying
  on a saved cap verdict, so an ask beside an unfixed mechanical finding keeps its fix round. Reopened as `held` is,
  and read by helm's stalls as an ask, never a fix round.
  Ordinary rounds may end `asked` only once their fixed count covers every non-ask finding and their remaining count
  fits within the asks; unfinished mechanical fixes still end `held` or `cap` for recovery.
- The landing waiter and dead-waiter recovery use the session-bound HEAD captured before ownership release
  (SessionEnd included), leaving `end_tip` unknown without a matching snapshot. A handed chain claim takes
  precedence over an older local lander run and keeps its own empty waiver list. Cases in
  `test_autofinish_run.sh` and `test_finish_queue.sh` cover both interleavings and the local-lander claim.

- A landing's `end_tip` is captured before ownership is released, including dead-waiter recovery, so a later
  writer's commit cannot enter the stopped run's limit road. An active login skip always uses the account
  picker for inherited directories too, including the default row that `account which` omits. Cases in
  `test_autofinish_run.sh`.

- S12's peer-stop record keeps a handed claim's own waived steps, including an empty or omitted list; an older
  local landing on the same tip cannot add waivers after the peer stops. Explicit lists override the legacy
  continuation fallback too. Cases in `test_finish_queue.sh`.

- S12's handed chain claims use their entry's waived stamps even when that list is empty; an older local landing
  cannot supply extra waivers. A relaunch with an active login skip refuses failed or unreadable account picks
  before ending its warm run, including a failed cached retry or a missing account tool. Ordinary picks retain
  their existing fallback. Cases in `test_finish_queue.sh` and `test_autofinish_run.sh`.

- Tidy fences registry GitHub identities without requiring a clone and replaces fenced store errors
  with generic hold reasons. Discovery keeps the census registry snapshot, empty repo selections stay
  empty, offline laptop worktree counts and unread log/C8 reads stay unknown, and C9 checks archived
  work as well as live refs before accepting a merged PR.
- Tidy preserves failed Git probes as unknown, joins session and queue branches by their repository,
  and checks both local and origin tips before calling a stall landed. Its census reads existing queue,
  outbox, local-store and host snapshots without refreshing or initializing caches, and uses branch hints
  that require no temporary index. Unreadable host refs or samples keep pinned-finish room unknown.
- Tidy's C2 counts a ready DIRTY PR only when its newest restack result in the window reports a code
  conflict. Other DIRTY PRs stay listed separately as restack's, with their conflict unjudged and no
  finish ask; G2 excludes them and stays unknown when restack logs could not be read. C7 keeps its
  refusal totals while retaining the newest result, successful list restacks included.
- `libexec/tidy` (`regatta tidy`, tidy-pass S1; under `libexec/` per C1 because macOS ships `/usr/bin/tidy`):
  read-only windowed census over thirteen classes (`C1`–`C13`) and metrics `G2`–`G4` across `--repo` and the
  window, printing a Markdown digest or `--json` and writing nothing anywhere. Reads `queue_holds` once before
  any count, checks C1 red automerge PRs against main's `check.yml` state, attributes the window's `pr restack`
  refusals by kind per unheld PR (`G3`), gates GitHub reads on `weekly_host("tidy")`, reads peer and laptop
  worktrees and dispatched runs over `ssh … bash -s` with nothing copied (UI sessions listed only, unpushed
  dispatched laptop branches marked `ask: push`, origin/GitHub standing in when the laptop does not answer),
  and walks every scope from one `read_registry()` snapshot, failing closed (exit 5) on any tear or malformed
  narrowing and counting confidential repos, `local=*` entries and hosts without naming them. Suite in
  `tests/test_tidy.sh`.
- `dispatch-queue`'s cache clone has one repacker, under its lock. Every git call in the clone runs with
  `maintenance.auto=false`, `maintenance.autoDetach=false` and `gc.autoDetach=false` (`CLONE_CONFIG`, through the
  environment, and written into the clone's own config at each collection for older code or a hand-run git there),
  so no fetch or push starts a background maintenance and the sweep's gc stays in the foreground. A call that times
  out kills git's children too, found in the process table (`_clone_run`); git stays in its caller's process group,
  so a group kill aimed at the caller still reaches it. The sweep's collection (`Fleet.collect`, 60 s at most) first
  drops what a background repacker or a killed writer left: a multi-pack-index, and `.keep` files and a maintenance
  lock over an hour old. A fresher maintenance lock (a repacker still running) holds the collection, and so does a
  failed or timed-out one, for 6 hours (`sweep-gc-held`), so a gc that cannot finish never takes the lock every
  sweep. A failed collection is a `sweep-gc-failed` event; an error inside one skips it, never the sweep's claims. A
  laptop clone held a stale multi-pack-index, 9 stale keeps and 2,718 packs, and every gc on it had failed for hours;
  on a copy the collection took it to 2 packs in 29.5 s.
- queue-cache-heal, beside main's `Fleet.heal` (TODO.md [queue-clone-dangling]), which drops a clone ref whose commit
  is lost: a fetch that worked now checks its own tip is whole (`Fleet.whole`, one `rev-list --objects`) and
  refetches it with `git fetch --refetch` when a tree or blob under a present commit is lost (`Fleet.mend`, a
  `clone-ref-refetched` or `clone-ref-short` event), since such a tip fetches "fine" and read Torn for good. And
  `heal` writes each ref it drops to `clone.dropped.json` beside the clone's lock (written whole, before the
  delete), which `cached()` reads for a dropped ref the home has not given back, so a cached read is Torn, never
  empty: a drop the home did not answer, a reader without the lock mid-fetch and a process killed mid-fetch all read
  the queue empty before, and a deferred word judged against it was lost. `--watch` and the pending poll compare the
  home's tip with the ref the clone holds (`Fleet.fetched_tip`, never the note's), so they fetch a dropped ref; and a
  `whole()` walk that times out is unjudged, never a refetch. Cases in `test_queue.sh`.
- The queue keeps what it is given (S14 of docs/framework-overhead-2026-11-12.md). A put the queue home refuses is tried
  three times in all (`PUT_TRIES`, `PUT_PAUSE` apart), then `enqueue` exits 6, not queued, with a `queue-not-queued`
  card filed in the logbook; dispatch refuses the run in the cap's waiting words and schedules no one-shot in its place
  (a fired one-shot's own put still runs the step here, and autofinish-run still starts a finish here). A build's claim
  whose run has not started one sweep after it goes back to the queue: the claimer's sweep boots a stalled job out (no
  more the 15-minute lease, nor a job held for good while launchd ran it). A foreign sweep requests recovery by full
  queue and claim identity; a live-only host sample cannot prove whether that claim never started or already ended.
  The owner reconciles all records, with an unreadable record treated as unknown, and only hands back a claim after
  fencing and acknowledging its job's cancellation under dispatch's start lock. Its conditional write names the
  entry, original state and job, so a concurrent start wins. A finish and a waiting step keep the lease. A
  build's job whose `started` word reads moved or gone ends its run, as a claimed finish's did, and a vendor build
  exits before run-vendor starts. A claimed start must publish its permission, never defer it; every launcher rechecks its
  claim under the start lock, and the owner's sweep stops obsolete jobs and releases only their own reservations.
  Every departure from the fleet queue is written into the ref's own
  `removals.jsonl` in the commit that makes it (when, key, entry id, prior state, action, writing host, why; 500 lines,
  14 days), and `dispatch-queue removals [--key K]` reads it from any host: four entries left the queue on
  2026-11-13/14 with no line one login could read.
  Its fix round: a lost claim's record moves `queue` to `lost_queue` on every start road, so a later claim on the
  same host cannot inherit that ended run. A vendor loss ends as `never started: its claim moved (S14)`, which
  helm ignores as a stall. Recovery uses full claim identity instead of display-topic text, of any type or length.
  Its landing's review: the rc road's retry after a never-started first try takes that try's `running` word back
  (`dispatch-queue unstart`, by its job and session) and moves its record's `queue` aside, so the retry's fence
  authorizes it again and a twice-failed start goes back to the queue, never stays running under a dead session;
  the sweep reads records strictly only where they may be the claim's own (one torn record of an older run holds no
  hand-back), and the record rewrites S14 adds (the lost-claim move, the headless and vendor ends) go by tmp and rename (record() and note_launch still write in place); a record whose claim was lost is no run of it.
  Its second round: a run that lost its claim ends as `never started: its claim moved (S14)` on every road (helm cards
  no S1 for it) and, on the build roads (headless, rc, vendor), sends no end word (the finish road still does: TODO.md
  [finish-claim-lost-end]), and the claimer's sweep queues again a running entry whose session's run lost
  its claim and is over (a `started` push that landed but read as down, or a retry whose take-back did not land).
- Keep legacy in-memory blueprint dictionaries readable by `blueprintlib.diff`, with `steps` taking precedence over `blocks`; covers the macOS check's pending-spec regression.

- Read legacy ledger rows independently of Helm's version, preserving shell completion and retry history during a partial plugin update.

- Use blueprint steps in checks, applies and seeded briefs. Read steps or legacy blocks, refuse both together, preserve accepted digests and public API aliases, and write only step fields.
- The builder coin draws by vendor for sized briefs whatever the Claude weights: a worker or Sonnet brief draws
  among Sonnet, GPT mid and the agy arms, an sr-worker or Opus one among Opus, GPT big and the agy arms, each vendor
  at its whole share of `wharf-runs/builder-odds` (`sized_weights`), so 1:1:1:1:1:1 is a third per vendor. Before,
  any positive Claude weight sent sr-worker and Opus-line briefs to plain Opus (7 of 8 builds on 2026-11-08).
  dispatch drops a carried Claude word whose arm does not take the brief's size at fire (a Sonnet word on a brief now
  sr-worker); a vendor word fires as drawn, as dropping its arm under draw-override `none` would requeue it for good.
  wharf check judges a claude-code block by the same size (`blueprintlib.brief_size`), and the draw's line names
  the size's odds. The owner, 2026-11-14: "same odds for claude, codex, and
  agy - 2 models each".

- A landing stopped by a login's usage limit goes back to the fleet at once, not at its host's next tick or that
  login's reset (framework overhead S12). `record()` saves the worktree's `end_tip` at the stop, and the waiter's end
  (`limit_reput`) starts the relaunch the tick would: for a clean `no-landing` stop on a named window (5-hour, weekly
  or session) where the relaunch gate is on and origin holds the worktree's HEAD, `autofinish-run --by chain
  --skip-login <the stopped login>` puts an unpinned finish in the fleet queue with no host preference, claimable at
  once by any host whose login has room, its claim's account pick leaving that login out until its window's recorded
  reset (`finish.skip` and `finish.skip_until`, checked by `finish_bad`; a config dir as the state's account is mapped
  to its row's label). A handed landing (`--by handed`) and a `default` or `ask` helm mode unpin on that usage-limit
  chain relaunch too (`finish.chain_by: "handed"` keeps the claim gated on `--landings` and judged by `handed_held`
  with its `owed` stamps, and a local hold rides as `finish.hold`; mode launches `yolo`/`dnd`, `brief`, `ship`, `lander`
  and a ready PR's `lander-hold` stay pinned: TODO.md [finish-ladder]). Where this host holds work origin lacks —
  including a `/finish` that curated locally to `end_tip` before hitting the limit — `--by lander --road limit` starts
  here at once on another login with room (`moved_since_stop`, `tip_gate` and `enqueue` accept the stop's unpushed
  `end_tip`, and `chain_refusal` accepts its `pushed` tip). Cases in `test_autofinish_run.sh`, `test_finish_queue.sh`
  and `lander_cases.py`.

- node-up's `clones` verb fast-forwards a node's clones and nothing else, one pass at a time (`clones.lock`), quiet
  unless one moves or a failure is new (exit 3, said once; the same failure next pass says nothing). link-logins runs
  it on yard-link.timer's 5-minute pass, and where node-up cannot run at all it fast-forwards the core alone. Until
  now only a Claude session's start or `yard-node up` moved a node's checkouts, and one node ran queue code 75 commits
  old after a fix had landed.
- `dispatch-queue`'s fetch now heals a cache clone ref that names an object the clone lacks (`Fleet.heal`). Under
  the clone's lock, before each fetch, the queue ref and the hosts ref are asked in one `cat-file --batch-check`, and
  any ref it calls missing that still resolves is dropped, so the fetch copies the home's tip again. A ref or
  packed-refs lock left standing is removed first, and the delete names the judged sha. Each drop writes a
  `clone-ref-dropped` event with the ref, its sha and the store that owns the ref; a delete that left the ref writes
  `clone-ref-stuck` instead. Such a ref never healed by itself: one build host's clone failed every sweep, claim
  and queue read for hours, twice on 2026-11-14, until a hand repair. Cases in `test_queue.sh`, loose and packed.

- `autofinish-run`'s `MERGED_RE` reads `pr merge`'s line in both forms, `merged #N` and `merged [repo#N (title)](url)`.
- council-arm-users: harness's codex research mode runs codex as the arm's own user where `fence.arm_user("codex")` names one: the box is shared to it, codex staged, the probe and withdrawal run as it, and a KILL goes as it (`_killpg`). It refuses a `--arm-user` that differs from its own read. `builder-user` learned `claude`, the council's Claude arm's user (no CLI, gh or login; `--check` fails on a login in its home). Its new `--runner USER` writes the sudoers rule the council's road needs, checked by `visudo -c`.
- S6's landing review: a loop whose first round was recorded in the full lane keeps the configured cap when a
  fix takes the diff under 100 inserted lines (`loop_full` in the record), so a paid round is never refused; a
  finish-only or docs vendor pass is bounded by the configured cap, not the lane's one review round; a docs-only
  hand-over's receiver fetches main once before it judges the builder's base; dispatched builds may run
  `build-review cap`. Cases in `test_review_lane.py`, `test_vendor.py` and `test_dispatch.sh`.
  Its second round: a `cap <wt>` read in the full lane marks this session's loop full, `cap` reads only this
  session's record (`--phase build|finish`, build by default; the finish skill passes `--phase finish`), the docs
  lane's passes take the configured cap, and a small vendor build whose review was clean and whose check was only
  fixed after it records that round green and ends clean where the lane cut the loop below the configured cap, /finish
  reviewing the fix. Its fix round: the docs-lane
  exemption in `rounds_cap` applies to `build` only so `--phase finish` caps `< 100`-line docs branches at 1; a
  full-lane `cap <wt>` read before round 1 saves a 0-round stub (`loop_full: true`) so a round-1 fix that shrinks
  the diff under 100 lines still gets the configured cap; and `run-vendor`'s lane-cut check repair reads the cap
  after the fix turn so a fix that grows past 100 lines runs round 2 and ends clean. Cases in
  `test_review_lane.py` and `test_vendor.py`.

- Antigravity builders without an accounts registry judge their own native agy quota, cache and exhaustion
  records. The owner's fresh slot publication decides only routing through a separate fence verdict;
  holds distinguish `own login:` from `owner's fence:`, and an unavailable own reading fails closed.

- `wharf-runs/claim-floor`, a host-scoped live limit (`<host>:low|normal|high|force`, `*:` for a host without a line,
  default `low`): the lowest priority a host claims from any queue, fleet or node-local. An entry pinned to the host
  is claimed whatever its priority; a floor that does not read (a value outside the four, a line with no host,
  several values on one line, an empty or undecodable file, the live layer included) leaves the host claiming pins
  only. `dispatch --queue` names the refusal as the entry's `not here`; `regatta limit set wharf-runs/claim-floor
  force --on <host>` reaches a builder user's row too. The sweep's `queue-unclaimed` card names the floor where
  no other host may take the entry, and a malformed floor (`is malformed here`, unlike an unreadable file's `does not
  read here`) still lets an entry that prefers the host go to its peers. Ten cases in `tests/test_claim_floor.py`, run
  by `test_queue.sh`.
- `build-review compare --utility` folds `docs/review-economy-2026-11-10/scripts/measure.py` and `slice.py`'s tables
  into `build-review` (`--since`, `--verified-since`, `--repo`, `--logs`, `--json`; review-economy S3): loop counts and
  outcomes, found per round and S1/S2 yield, per-branch round totals, raw `review-gate.jsonl` severities by phase, the
  verifier's blocks by verdict, heuristic class (`code-defect`, `test-gap`, `comment-nit`, `doc-nit`, `design-text`) and
  verifier class (`A`–`D`), WRONG and code S1/S2 rates per round, joined review spend and reviewer share of `calls/*.csv`,
  and the slice table (confirmed code S1/S2 catches at rounds after the first — inside or outside the previous round's
  fix hunks of `git diff -U0`, D2's population, and landing round 1 by build outcome). Costs print through the core's
  `cost_text`; a bad `--since` exits 2; `--logs DIR` reads DIR's gate log in both views; a call row's project joins by
  its basename, so a Linux node's HOME-relative project rows price their branches (plain `compare` too). Cases in `test_build_review.sh`.

- `build-review cap-action` keeps a gated path's cap fix inside the finish run (framework-overhead S5, D4-C):
  `fix-and-review` fixes the verified items, records the committed fix's green check with `cap-action --check green`,
  then grants one narrow round over that fix. A clean review ends clean and lands; a real finding holds, with no
  further fix or round. S1s, stop picks, unreadable paths, the vault and armed divergence still hold. Other paths
  keep `fix-and-land`. Cases cover the slice, checked tip, scope, one-round limit and holds in `test_build_review.sh`.
  On that gated road a narrow key that does not read (`off.`) reads as off and holds, where elsewhere it is the default, on.
  A `continue` now grants one cap counted from its own round (the cap plus the round it was given at), where it
  multiplied the cap by one plus the grants: at cap 3, a continue at round 2 now runs to round 5, not 6.

- `harness run --mode research --wait-slot [S]` (or `HARNESS_SLOT_WAIT`): an unattended research run that finds
  this Mac's run cap full polls for a slot, up to S s (600 s by default) and never past half its turn, then runs; on
  the bound it refuses with the cap's waiting words and `(waited N s)`. Plain calls still refuse at once.
- Autofinish ignores standing ask records in its direct task scan: a shipless run keeps the
  dispatch mode that controls its landing, including an owner-only `ask` hold (overhead S2).
- `rc-hosts --probe-all` and `--grant` run again: their check that the overlay's `bin/rc-hosts` knows `--tcc-run`
  follows the B14b source shim to the core file it runs (`$REGATTA_HOME`, else the config dir's `home`), where it read
  the shim's own text and refused on every Mac. A shim into a core from before the walk, or one whose core file is
  missing, still refuses; three cases in `tests/test_rc_hosts.sh`.
- `rc-hosts --probe-all` and `--grant` on macOS 27.2 (fda-probe-27, 2026-11-14): 27.2 keeps no user
  TCC.db in the home Library, so every Mac read Full Disk Access and App Management as
  denied. The Full Disk Access row reads the first of the user and system TCC.db that is there (`FDA_TARGETS`; the
  system one opens only with the grant, proven on the build Mac by a bare launchd job against the TCC job under
  claude-host). A target missing on this macOS reads `unproven (… not on this macOS)`, never denied. App Management,
  and a library's own row, read unproven when the user database is gone. `--grant` checks the grant through that row
  (`fda_held`) and asks claude-host's own `--probe`, which still reads only the user database (TODO.md
  [claude-host-probe-27]), only when the row cannot say. New cases in `test_rc_hosts.sh`.

- Reusing a vendor run record no longer restores an old initial measurement
  through disk backfill. Other writers' fields, including `ending`, remain kept.

- Vendor loops rejudge the lane after a check repair before recording its round and applying the cap:
  a green docs-only result closes that round even below 100 inserted lines, with unresolved findings
  still held. Docs-only hand-over collection validates the current run's proof before omitting another
  session's review record from a reused worktree; current-run evidence stays. Cases in `test_vendor.py`
  include a small repair without findings and a reused-worktree hand-over through queue and receipt (S6).

- Docs-only vendor builds carry their green check's tip and docs base through hand-over collection,
  queue validation and receipt; the receiving owner rejudges the lane before importing the run, without
  inventing review credit. A check repair that leaves only docs records the green check and ends an
  existing review loop, preserving unresolved-finding holds. Cases include a red check with over 100
  docs lines and a hand-over to a separate linked worktree in `test_vendor.py` (framework overhead S6).

- S6 review fixes: lane selection uses the primary checkout's configured main ref, including a linked
  worktree with only `origin/trunk`. A completed build review is recorded and can end clean when all its
  findings are fixed, its check is green and the branch now holds only docs; unfixed items still hold.
  The explicit vendor-review test commits code to review instead of expecting vendor cost for a docs seed.

- Build loops read the planner's small lane after building: docs-only diffs run the check without
  reviewers or a round record; below 100 inserted lines `build-review cap WORKTREE` and `round`
  enforce one full round per loop, including on gated paths and in finish loops. The existing narrow
  round and answered continue still apply. Dispatch and vendor reviews follow the planned agents;
  vendor loops re-read the lane if a check fix introduces code. Cases in `test_dispatch.sh`,
  `test_build_review.sh`, `test_vendor.py` and wharf's `test_review_lane.py` (framework overhead S6).
- `dispatch-queue retire HOST --why TEXT [--dry-run]` frees a gone host's running entries and claims
  after six hours unseen, by the owner's declaration only. A running finish keeps its `died`
  tombstone; a running build gets WIP recovery instructions before re-dispatch. The shared retirement
  register hides its hosts row and refuses later claims under the queue's lease; `unretire` restores
  sampling and claims without reviving ended work. Silent and gone cards name WIP recovery, and a
  silent host past the floor gets the retirement command. Queue cases cover refusal, dry run,
  every live state, the finish retry, persistence, a racing lease and un-retirement. Each retirement
  lease attempt rechecks the hosts sample, so a host that returns during contention is refused too.
  Host samples now atomically lease the hosts and queue refs together, closing the race before a
  first retirement push too. Peer-held queued steps get the silent-host recovery notice; lightweight
  sweep callers without a context still reach their cleanup and word-list tending.
  Offline fleet claims and starts wait for a current retirement read, including outbox-only tasks.
  Every watch replay path respects retirement, and an offline read without a cached queue ref
  preserves unknown retirement status instead of reporting an empty register.
  Both retirement verbs fence caller reasons from confidential or unreadable scopes. A fleet
  job's `mine` check publishes fresh activity under its current ownership before permitting a start,
  so retirement cannot return that claim to a peer beside a job resuming from an old claim.
  A host sample copies the queue's tree unread, so one torn entry no longer stops every host's
  sample; `mine` flushes its outbox before judging its claim; a register an older writer erased is
  read from its copy on the hosts ref, which retire and unretire write in the same push; `hosts get`
  reads the cached register once its hosts fetch failed; a queued step with no sighting (older code's)
  gets no silent card.

- node-up's builder sign-in probe starts `codex login status` through `env`, not `sh -c '… exec …'`: a Codex that
  cannot start reads exit 127 on Macs and Linux alike (macOS bash 3.2's exec builtin said exit 1, "Undefined error:
  0"), and node.sh's case asserts 127; a builder home holding `=`, which env would read as an assignment, is refused
  (nightly-red-1113, 2026-11-13).
- `pickup`'s `carried_hint` delegates to `wharf`'s `branches.carried_hint`, sharing one rule between `pickup archive` and
  `repos --branches --classify`. An older wharf peer without that helper stops review and archive's hint path with
  "update the wharf plugin", through pickup's controlled error path (drop-set-aside).

- Enqueue events carry the branch and entry id so overhead cannot join a prior
  lifecycle of the same topic. Vendor builds without review cut initial wall
  at the last builder call, before the final check wait.

- Vendor builder end rows preserve `started` and `initial` (first review time and
  provider usage before it), so trim can measure the same initial-build cut as
  Claude builds, plus provider usage split by initial work, review and fixes.
  Runs with no review record their whole span under
  `no-review-in-run`; the snapshot stays fixed through later fixes and rounds.

- `yard-node up` keeps a shared node's own Antigravity walk row outside the render's fence while its directory
  exists, and reports a native Antigravity sign-in as `antigravity`. Other providers and scope nodes still meet
  the fence; an absent or unreadable scope marker grants no exception. Step 9 seeds
  a builder's cap at 1 only when that builder has no run-cap row; later runs omit `--cap`, and `builder-host make`
  without that flag keeps the builder's existing row and its text. An explicit `--cap` still sets the cap.
- The sixth builder arm, `carbon-high` (`gemini-4-carbon-high` at `high` on `antigravity`, coin 5; carbon-arm,
  2026-11-10): appended to `buildercoin.ARMS` so coins 2–4 keep their arms (`argon-high`, `gpt-big`, `gpt-mid`), with
  `WORD_GRAMMAR` widened to `[0-5]` in `buildercoin.py`, `dispatch` and `dispatch-queue`, and default
  `wharf-runs/builder-odds` moved from `1:2:2:1:1` to `1:2:0:1:1:2` (`opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=2`
  in `limits` and `ODDS_DEFAULT`; 3-, 5- and 6-weight positional values and older named lines without `carbon-high`
  still read). `agybuild.MODEL` moves to `gemini-4-carbon-high`, so `--harness agy` and cross-vendor Antigravity review
  run Carbon by default while an `argon-high` draw or record still runs `gemini-4-argon-high` (`run-vendor` reads the
  record's arm model ahead of the CLI default, keeps a same-vendor review on the build's model, and records a
  cross-vendor reviewer's `review_model` on the end row for per-model Google pricing). Cases in `test_builder_coin.sh`
  and `test_vendor.py`.
  At fire, only a written `builder-odds` value's 0 drops a carried word: a host with no value (a builder row holds
  none) reads the default, whose Argon 0 would have refused every queued `argon-high` word there and, with
  `draw-override` `none`, handed it back to the queue on every claim (the landing review). sextant's
  `portfoliolib` keeps `gemini-4-argon` as a model-less Gemini record's default: nothing writes those logs, so no
  model-less record means Carbon.

- pickup (seed-from-scope, 2026-11-11): `seed --from`'s own-name refusal names the scope's marker to write in its
  place, which a build session reads back with `regatta scope-of`; a brief naming its origin by the marker seeds.
- Dispatch keeps its documented fallback when the optional account tool is absent, while a present
  tool's failed pick still refuses. An early failed pick's dry-run refusal reaches the terminal.
- A vendor review turn's prompt leads with its own name, `see-<role>-<topic>` (review, code, reformat, verify;
  review-turn-names, 2026-11-11): agy titles a conversation by its prompt's first line, and the review, code and verify
  turns sent a reviewer agent's file whole, front matter first, so sheepfold listed them as `---`; the reformat turn
  is named alike. The role rides in the verb, so a long first topic word stays, and a detached HEAD reads as the
  worktree's folder, never `head`.
- A tenants or logins read timeout returned as an exit-3 JSON refusal is SHORT too; a fleet entry stays queued
  while tenancy remains closed, and malformed tenancy still fails plainly.
- Dispatch refuses a crashed `account pick` or an invalid answer with SHORT, keeping the queue entry
  for another host instead of starting on the default login. Exit 4 still means no account registry.
- `check --builder` takes the PR's CI first (check-ci-every-repo S2, 2026-11-11; the owner: "This should extend to all
  builders, not just claude"): every Codex and Argon round run-vendor checks went to local suites on a Mac before.
  A landing-only command (plugin validate, the publish gate) CI's line covers is CI's; one it does not is a `SKIP`
  line (`CHECK_CI_SKIP`), never run beside CI nor UNRUN. The PR is labelled `hold` before `pr ready`, as on the
  default road. run-vendor's fix turn after a red CI carries each failing context's line and its `ci-<n>.log`;
  a conflict merging main on the CI road, or a head moved under its wait, holds the run, as run-vendor's start merge
  does. A builder never meets #664's headroom gate: its local fallback waits for a slot as before; a 75 from
  check is still one wait and then a hold, never a fix turn.
  Cases in `test_check_ci.sh` and `test_vendor.py`.

- node-up schedules the node's usage job (plumb's `install.sh --schedule-usage --export`: usage-report's tick and
  the node's fenced export for trim) beside the autofinish sweep, and its verdict fails a node without that timer
  under the label prefix (trim-node-usage). The agent image installs rsync, the far end of the rendering host's
  `usage-report pull`, and the verdict fails a node without it.

- Role profiles and the profile switches (builder provisioning S2, 2026-11-12): `node/profiles/<role>/` (finish,
  codex-builder, agy-builder, scope, the two Mac builders and the CI add-on), one key per file in a closed vocabulary
  (`yard-node`'s `read_profile`: no `features`, no host or label as a value). `yard-node add --role ROLE` writes the
  profile's `role`, `only`, `wants`, `config` and `logins` (by provider, this host's walk row; refused empty or
  ambiguous) before `--like`'s keys, refusing a kept value that differs, a `held` role (agy-builder), a Mac's, and a
  builder `--like` a scope node; `--like` is optional with `--role`; `--with addon-ci-runner` writes `runner`. The render
  writes `only` into the guest's `wharf-runs/only` at first boot. `up` reads Codex's AppArmor profile without root and
  runs `sudo -n yard-codex-userns` only where it is stale (the template's on stdin where a node lacks the script),
  hands node-up `--fence`, `--want` and `--profile-config 'orca off'`, and names the `queue-repo` pause on a red verdict
  of a registered host. node-up writes the fence where it differs, installs `spacesheep@1.36.2` and agy into
  the node user's `.local`, turns Orca's unit off, reads each want by `--version`, and on any node with `wharf-runs/only` starts no
  spacesheep login, its sink the carried sessions key (named `ok` or `owed`). Cases in `tests/node.sh` N18 and N20.
- `check` reads any repo's CI line from `.github/ci/line` where it has no `.github/ci/share.sh` (ci-line-every-repo,
  the owner's 2026-11-11 ask: "all the CI-capable checks on CI … for all the repos"): one AGENTS.md command per line,
  matched exactly, origin/main's when unattended; what it leaves out is UNRUN. A repo without either falls back
  locally, its reason now `no .github/ci/share.sh line or .github/ci/line to compare`.
- A Linux node's Codex builder gets its own host row on agy's road (linux-builder-host): node-up's step 8 makes a
  `codex` user beside `antigravity` where the node user has Codex (npm install as the builder at the node user's
  release, its own AppArmor userns profile `yard-codex-codex`, its own device-flow sign-in), and step 9 runs
  `builder-host make codex` for the row `<host>-codex`, whose `codex` feature waits for its check, `codex login
  status` and the vendor road's pre-flight as the builder (a refused pre-flight fails make; make's root finds sudo off
  the system path, never the builder's). node-up removes a builder's own `.local/bin/codex` that is no npm link before
  reinstalling, which npm refuses as EEXIST. `builder-host` reads npm's link into the builder's own package as step 8's Codex, judges the
  sign-in as the builder, and on Linux `probe codex` adds the vendor road's own pre-flight and one sandboxed write;
  only Codex's own not-signed-in answer reads owed there. `vendorlib.preflight` meets agybuild's `builder_wall` for
  Codex on Linux (the adapter's wall takes the vendor's name). `check` or `probe` run as the builder reads the label
  prefix from make's copy in its own config dir, where the owner's is behind the wall. `NODE_UP_LINUX=0` stands a
  Mac in on Linux for node.sh's cases before the builders' stand-in world.
- An agy turn never asks for an effort above what its model's name carries (agy-review-effort, 2026-11-11):
  review-gate plans `xhigh` for a gated path or a large diff, and agy 1.5.5 refuses `--effort xhigh` beside
  `gemini-4-argon-high`, so an Argon build here died at its first review with no fallback (argon-starved, 2026-11-10).
  The agy adapter's `_argv` sends the name's own level for a request above it (`effort_for`; one at or below it is
  kept), on every road: the build turn, each review turn, REFORMAT, the verifier and `harness run`. The review round
  and the run record say the effort run beside the one planned (`efforts.txt`, `merged.md`'s tail, `review_efforts`,
  `effort_run`, the round's note), so no receipt claims `xhigh`. `harness status|list` reports the effort run, the asked one
  as `native.requested_effort`, as Codex's adapter does. Codex's road is unchanged. Cases in
  `test_vendor.py` and `test_agy.sh`.

- A builder user refreshes its registry copy itself (builder-registry-refresh, 2026-11-11): every change of the owner's
  repos.json stopped each Mac builder's claims until the owner typed `sudo builder-host make` per builder (twice that
  day). The owner's publication (`dispatch-rc publish`) now also writes the registry's bytes into a drop folder per
  builder that `make` makes in the owner's share folder (`for-<builder>`, the owner's, the builder's group, 02750),
  and the builder's sweep re-copies them before its claims when the owner's published digest moves
  (`builder_refresh`, also `dispatch-rc builder-refresh`): a regular file of the owner's uid, not group- or
  other-writable, its sha256 the fresh `runs.json`'s, parsed whole and renamed into place, the copy before the
  receipt; anything else keeps the old copy and claims stay refused. Whole bytes, not a slice: every reader on a
  builder, the confidential fence included, reads the one copy make also writes. `builder-host check` says a copy the
  sweep will refresh is `owed`, and FAILs a builder with no drop folder: one more `make` per builder after this lands.
  Cases in `test_builder_host.sh`.
- The cap's end (review-economy S2, D4-B): after /finish's narrow round confirms real findings, `build-review
  cap-action <worktree> --phase finish` reads `wharf-runs/build-review-cap-action` (`fix-and-land` by default, `stop`
  the loop before S2) and the round's picks: under `fix-and-land`, with no `stop` pick, no S1, no head on an
  `autofinish_exclude` path (or none), no UNVERIFIABLE S1 left and no vault, the landing fixes each `fix` and `take`,
  checks it green and ends the loop `--outcome fixed-at-cap --check green`, which `end` takes only after that verdict, on
  a clean tree, with every move since the narrow round's review the fix (each finding's own file moved, no other code
  bar a suite `covers` vouches past, none gated; a key or core that does not read is `stop`); it prints the
  PR body's **Fixed unreviewed at the cap** block, kept on the record, and the landing lands with no fix round.
  Anything that holds ends cap as before, so autofinish-run's G1r stop and `lander round`, which read `held` and
  `cap` only, run for the held case alone. The finish skill's step 1 says so; `limits` gains the key. Cases in
  `test_build_review.sh` and `test_autofinish_run.sh`.

- The pending poll stays loaded on any host that claims from the fleet while it has room (poll-always, the owner's
  word, 2026-11-11: "claiming builds once every 10 minutes won't work"): `poll_tend` no longer waits for the ref to
  hold an entry this host may take, so a put another host makes is claimed here within one `POLL` (60 s), not at the
  next 10-minute sweep. It goes only at a full cap (on a builder, `shared_cap`, or its own `run_cap` while the owner's
  publication is stale so the next poll pass claims once it refreshes), on a host a kick road reaches (today's rule),
  or where the host's config claims nothing from the fleet (`claims_here` off — booted out by the sweep and the poll's
  own pass without touching the ref — or `fleet_closed`: `queue-repos` naming no repo cloned here (a word-form fence included) or not reading, an `only` line
  naming no feature or not reading, or none its features line grants). `poll_tend` reads no ref now, and in the
  poll's own pass rebuilds and reloads no plist; the pass is otherwise as before, one `ls-remote` a minute and a claim
  pass only when the ref moved or an entry is claimable here, plus the room check each idle claiming host now pays
  every minute (`busy()` with its vendor and peer slots, `fleet_closed`, the builder reads: about 0.1 s in an idle
  fixture); the ref moves on every sweep's `seen_at` too, so an idle host's claim pass runs a few times per sweep.
  That room check counts a slot share's peers without publishing this user's own runs (`busy(publish=False)`, through
  `peer_slots`; the owner's D1-A, 2026-11-13): a publication on an owner Mac with an enabled Antigravity row probes
  `account limits` once per open key, about 40 processes, which an idle minute must not pay. For the same reason the
  poll's claim pass samples this host's row (lighthouse's sampler, whose `dispatch --slots` publishes) only when it
  claimed something; the sweep's refresh sample keeps the row within a sweep. The sweep's sampler, claims and
  watchers still publish, within `PEER_FRESH` (20 min), so the slot share's other users read this user's runs as of its
  last sweep, claim or watcher; this host's own count is unchanged. A retired host's poll goes too (the sweep's
  retirement read, or the poll's claim pass skipping for it). Still paid per pass while idle, as main's loaded poll
  paid it: the `claimable` scan (an entry naming a login asks `account limits <label> --cached`), and offline a
  `poll-unreachable` line a minute. The poll hears the fleet ref only: a put to a scope's shared queue is claimed at
  the next fleet-ref move or sweep, as before. `may_take` is gone. Cases in `test_queue.sh`.

- `build-review answer` and `continue --answer` take a pick under a `Redesign?` item only from the commit that wrote
  it where that commit is the owner's (keel's `owners_commit`: no agent trailer, a page Save whose viewers are all the
  owner) or helm's `bin/ask apply` relay, its `Ask-Answered: <doc>#D<n>` trailer naming that doc and item (rabbit-holes
  S7, D9-A). A builder's own commit of a pick, a relay of another item or under an agent's trailer, a merge that wrote
  the pick itself or a doc version in the answer's own window that does not parse reads as no answer, exit 2, with a
  line saying why; a merge that pulled in the owner's commit is followed into its side, a move of the doc to its old
  path, and no version older than the one before the answer is read. A letter is read by `redesign`'s fixed order
  too (A split, B continue, C land), so an option edited after the pick is no answer either. Cases in
  `test_build_review.sh`.

- `tests/test_harness.sh` run directly off macOS says it is skipped, as `tests/check.sh` does there, rather than failing
  its 34 research cases on the "no seatbelt here" refusal (`TEST_HARNESS_OFF_MAC=1` runs it anyway); on a Mac, a
  refused first research case prints harness's own words. main-red-harness, 2026-11-11: no merge made #664's red Mac
  share (no harness or fence code moved before #673's Mac share passed on it). #673's next Mac run went red the same
  way and printed why: the fence's start probe did not end within its 20 s on the runner Mac, so every research start
  failed closed; the third named the case, `ls /var/db/CoreDuet` in its outside run, which the core now bounds
  (the core's CHANGELOG).

- check: the core's `python3 modules/regatta/tests/overlay_refs.py .` joins `LOCAL_COMMANDS`, run on the Mac beside CI as
  the publish gate is: its name kind reads the caller's overlay marker, which no CI job has (coding-deps-test).
  A command only main's line names, whose script the branch predates, reads `ABSENT` on the CI road too, as on the
  local one, never python3's exit 2 as a failed gate; each local command's log is named after its script.

- clock: `dev.regatta.wharf.transcript-mirror` (wharf's hourly `tend --mirror`, rsync and no agent) joins the
  default script labels, so a Mac with no overlay does not fail check on it (transcript-mirror).

- Start-floor sets and unsets normalize `agy` to `antigravity`, replacing either live spelling together. Lowering a floor no longer leaves an older alias holding starts, and aliases share the limit history guard.

- The review loops' bar (review-economy S1, D1-B): `build-review round` grants a round for a confirmed finding only when it
  meets `wharf-runs/build-review-bar` (`code` by default: a confirmed S1 or S2 on a code path, docs and `tests/` bar a
  runner left out; `any`, `s1`, `class-a`), an `autofinish_exclude` path under every bar; a round whose confirmed findings
  all sit below it ends clean, its fixes in passing unread by another round (a build's `covers` sends /finish to them),
  where its check is green and the fixes touch no `autofinish_exclude` path (in a finish loop, only the findings' own
  paths); elsewhere it grants as before. A narrow round's confirmed findings keep the cap whatever the bar.
  The red-check, moved-code, items-left and reopened grants stand. The verifier writes `class: A|B|C|D` after each
  verdict (dispatch's build prompt, `build-review review --cli`); each round keeps `bar`, `at_bar`, `wrong` and
  `classes`, `compare` prints class columns, the vendor loop ends at the same bar, and `limits` gains lines for
  `build-review-rounds` and `build-review-bar`, which `build-review limit` reads.
- `check --ci` waits out a slow `gh` (check-ci-patience): a call that times out is tried again after 15, 30, then 60 s
  inside `--ci-wait` (gh reads, the fetch and the push of this head only), and a red read on the tree stays red until a rerun reads green; before any local
  fallback it asks `headroom`, and on a host over its memory limits runs no local line, ending `INTERRUPTED 0/0 by no
  room — …` with exit 75. Why: one timed-out call on a swapping laptop sent #648's landing to a 4 h 30 min local line.
- build-review's `vouchable` reads a suite by the stem its folder declares: `tests/suites` (one stem per line, `#`
  comments) is wharf-runs' list of suites, which its `tests/check.sh` now reads for `SUITES` and refuses to run without,
  and `vouchable` looks the suite's stem up in it (`declared_stems`), only where the folder's runner holds check.sh's two
  lines that read the list, and never a word a glob would expand. A tests-only fix to such a suite after the last
  review lets the loop end clean at the cap, where every wharf-runs suite ended `cap` before (regatta#531's start-floor,
  2026-11-10: the runner named stems and `"$D/$s.sh"`, so neither the base name nor a glob was in its text). A stem that
  matches only a longer word (`test_queue` beside `test_queue_holds`), a comment, a runner, a helper, a sourced or
  imported file, a deleted suite and the list itself (no suite: its change is always reviewed) are still refused. The
  runner's bash is never read for a stem: an earlier build parsed it with an allow-list of statements, and four review
  rounds each found spellings it granted wrongly (AGENTS.md Traps: a free-text matcher that grants leaks one way per
  round), so the list replaced it (vouchable-stem D1-A). A suite the runner skips off macOS (`test_harness`) is in the
  list and vouches; the Mac share runs it. Other modules' runners keep main's behaviour until each adopts the file.
- `hail` waits by default (hail-wait-default, the owner's word, 2026-11-10): a target at work, idle under 60 s or at a
  prompt is held as a `--when idle` subscription, verdict `queued`, exit 0, and `hail subs --fulfil` sends it once
  the target idles; `--when now` keeps the old refusal for a caller with its own retry. Two refusals in one evening
  were dead ends for a sender that never typed the flag. Only a refusal its road marks `busy` waits so (the socket's
  two, Orca's two terminal ones, Codex's mid-turn): the old by-road test also subscribed the Orca road's vendor-fence
  refusal, which no wait fixes; it stays refused (`waits()`). Cases in `test_hail.sh`.
- The Codex fence's walk is bounded (`fence_bounded`): it runs in a child of its own that may take
  `HARNESS_FENCE_WAIT` seconds (30 by default), past which the start fails closed, exit 1, naming the path the walk
  waited at, and no run record or scratch is left; vendorlib's turn refuses on it and Orca's Codex worker fails on it.
  A stat a mount answers late waits in the kernel, where no signal reaches it: the runner's macOS check sat 98 and
  120 minutes in `test_harness`'s held-run block (the call it sat in was not read; tidy-codex-fence-hang).
  `test_harness.sh`'s bound is a supervisor now, not an inherited alarm: past `H_LIMIT` it leaves the call, notes
  what it was doing (its processes, a macOS `sample`, the Python stack) and fails the suite with that note;
  `dispatch-rc live` is bounded too, and the late-start case waits 20 s for its run to end, not 4 (a loaded Mac's
  extra stall card). The forked walk child holds none of the caller's descriptors (a child left in the kernel past
  its kill would keep `$(harness run …)` open), the suite's bound pumps the call's stdout as it does stderr, a whole
  profile is taken where the child cannot be waited on (SIGCHLD ignored), and a Codex installed in a home other
  than HOME (an Orca profile's) is kept readable against that home, which the walk now denies the entries of.
  A homes root the run needs nothing in (no kept path, not HOME's, no spared folder there) is denied whole and never
  listed: the root cause, read in PR 660's CI once the walk was bounded, was a Mac's `/home`, autofs, whose listing
  never returned to a launchd runner (the walk waited at that `/home`'s real path). A homes root reached through a
  link (HOME an entry of it that links elsewhere, a linked spared prefix) is judged by the spelling the run was given too, and a
  link in a walked folder to a folder that holds a kept path outside every walk is walked by its real path, its other entries
  denied, as main's row on the link denied them.
- The Codex fence never walks a caller's `TMPDIR` that is the checkout's own root: walked, it denied `.git` and git in a
  linked worktree under it failed. `test_harness.sh` stops when `/tmp` refuses its scratch, never deleting the
  caller's folder, and its linked-homes-root case reads its own profile.
- `lander round` records `round_at`, the spend's time, in the same locked write (its refund clears it;
  `entry_problem` refuses one that is no time, and `prune_entries` keeps an entry holding one): helm's tick reads a
  round sent outside it as out by that time against the stop, so a draft PR's round, which takes no hold, is not set
  stuck, and an earlier stop's leftover hold no longer marks a later stop's round out (stuck-ships S3's fix round).
- A Linux node's agy builder gets its own host row (agy-linux-host): node-up's new step 9 writes the node's
  `wharf-runs/slot-share` and runs `builder-host make antigravity` through the node user's sudo (a cap of 1; the gh
  account `wharf-runs/builder-gh-as` names). `builder-host` gains a Linux road for agy alone: it reads the user
  node-up's step 8 made, shares the owner's gh token where named, writes the config dir, clone and agy's home as the
  builder, judges the sign-in by `fence.builder_signin_read`, runs the sweep as a timer in the builder's lingering user
  manager (through its clone's `systemd-launchctl`), and writes the builder's `agy` feature only once its own check
  passes, taking it off when one does not; node-up mirrors the row in the node's own features. `check` reads the
  wall by modes and, as the builder, the kernel's answer; `probe` runs as the builder through sudo. The harness road
  (`dispatch BRANCH --harness agy`) meets the vendor road's wall on Linux (the adapter's `builder_wall`, which
  agybuild and `agy_here` share), and dispatch-queue's `jobs` leaves a Linux builder's own sweep single. A second make
  that changes nothing says `ok` for the CLI's home too, on a Mac as well.
- chrome-headless-shell on yard nodes (node-chrome): `renderrelay` pins linux64 and linux-arm64 beside the Macs' builds
  (each zip's sha256 read from the zip, its md5 matched to Google's storage) and reads `/opt/regatta-chrome` on Linux.
  The install moved out of `builder-host` into `bin/chromeshell.py` (`install`, `probe`), which `builder-host make` and
  `node-up.py` share; on Linux it installs the apt packages the shell's `ldd` reads as not found, and a font where none is
  listed. `node-up.py up` runs it on every up (read as the node user, installed through sudo where short), takes one
  headless screenshot as the node user and writes `chrome-shell` on the host's features line only on that PNG (never
  `chrome`, which names the Claude in Chrome extension since needs-chrome), a typed one
  too; `node-up.py chrome --host HOST` runs that step alone, refused under an unattended caller as `up` is. `shell_platform()` names Linux builds (it read a Linux x86_64
  as `mac-x64` before). On Linux the relay runs the shell with Chrome's own sandbox off (Ubuntu's AppArmor refuses it a
  user namespace) and no file wall, so a node's agy builder turns get no relay (`renderrelay.broker_chrome()`, None)
  until the builder's config holds `wharf-runs/linux-relay` reading `on`, which the owner writes in their own config
  (a `builder-host` copy key: make copies it, turns a builder copy off when the owner's has none, and check fails a
  builder's own `on`) once TODO.md
  [node-relay-wall]'s probe shows agy's own sandbox already reads what the relay could (the landing review: node-up
  installs the shell on every up, and nodes carry agy today); keel's own renders on a node use the shell at once.
  `builder-host check` on a node screenshots as the builder through the relay's own command line, owed while the key
  is off or no shell is installed (it said the renders skip there); a failed one is a check FAIL, which holds the
  builder's agy feature as any other does.
  `apt-get update` is tried again while another apt holds the lists' lock, and one that still fails is named in the
  FAIL; the libraries are judged by the `ldd` after the install alone, and one that does not run reads as a failure,
  never `made`.
- The render relay (`renderrelay`) refuses its broker's own folder in any case or Unicode form a page or a written
  flag spells it: the check folds both, as a Mac's APFS does, where `REGATTA-RENDER.X/<id>.res` passed and was
  written. A `--dump-dom` past `OUT_MAX` still ends rc 0 with its stdout cut, now saying so on stderr
  (`chrome-relay: stdout cut at N bytes`).
- `vendorlib`'s review rewrite (`review_read_only`) finds the worktree's row as `fence_profile` spells it, escaped
  where the path holds `[`, `*` or `?`: unescaped, it matched nothing and the row stayed `write` under `:read-only`.
  `test_vendor.sh` keeps its T in `/tmp`, as test_harness does: the fence walks a temp root that holds HOME or the
  checkout, a row per entry, and the runner's `$TMPDIR` ran the profile past the argument limit (Errno 7). A link
  whose text past a provider's folder names a kept path itself gets no row, as a plain link to it gets none. The live
  fence cases give git `/dev/null` as its global config, since the suite's own sits in the denied `$T`.

- A queued build's `--note` outlives a re-put that brings none (dispatch-keep-note): `dispatch-queue`'s put keeps it
  across a plain re-dispatch, a `--priority` raise and a `--replace` of the queued entry, so the fresh run `ask answer`
  queued still carries the owner's answer; a put with its own `--note` replaces it. Never carried: a running or ended
  entry's note (read already), a finish's (none), one into a confined entry of a node's queue or of a scope's shared
  store that is no spawn (its claim refuses a note from inside the scope; a spawn's is kept), one across a spawn and a
  non-spawn entry of one key (nothing judges a spawn's note), or one past a typed pin the put moved (a guarded resume's note
  names that host's worktree); a claimed or waiting entry's is not carried yet (TODO.md [dispatch-keep-note]).
- A login made on a yard node after boot gets the modules' skills and agents within 5 minutes, with no reboot or hand
  step (node-login-links): the link step moved from the payload's root-owned `yard-node-clone` into the core
  (`node/link-logins`, which the clone unit now runs), and the payload's new `yard-link.timer` runs it every 5 minutes;
  `node-up.py` writes and enables the same two units on a node made before them, and its verdict names the timer and
  each login dir without the /finish skill. `autofinish-run` keeps a caller's `CLAUDE_CONFIG_DIR` only where it holds
  the /finish skill; one without it goes to the pick (which skips it), and is kept as before only where no pick can
  answer.
- `builder-host make` runs the vendor road's guard pre-flight (`vendorlib.codex_guards`, `agybuild.guards`) as the
  builder after its reporting step, and fails a home the road would refuse. node-up's `up` re-runs the payload's
  session-reporting road on every up (sessionpipe `install --claude-code --backfill 0` where none is installed, then
  `sheep gate`), so a Codex home made after first boot is gated; it owes the install while sessionpipe's config holds a live web sink
  (builder-reporting; the agy pair probe on 1.5.2 in docs/builder-reporting-2026-11-08.md).
- The render relay runs chrome-headless-shell before full Chrome (builder-headless-shell): `renderrelay.py` pins
  Chrome for Testing's build and each Mac zip's sha256, `builder-host make` installs it root's and read only into
  `/Users/Shared/regatta-chrome`, refusing a zip whose hash is not the pin's or that holds a link or a path outside
  its folder, and `check` reads it and takes its walled screenshot through it. Full Google Chrome segfaulted as a
  builder on a Mac with no display and a locked console. A shell any other login could write is never run.

- stuck-ships S3: `autofinish-run lander armed --worktree W` also says no where the lander's roads are dead in that
  repo (its `automerge.yml` on origin's main does not read `lander-hold`); `--road refinish` on a draft PR is
  DEAD_ROAD_RC (no road readies a draft); a start's spend refuses a key set `stuck` while it was judged (STUCK_RC,
  under the store's lock); a stored `null` counter or `relaunches` no longer reads as 0.

- A build whose run ended on its RELAYED line keeps its queue entry in state `relayed`, its args, env, needs and pin
  intact (ask-resume-road S1): dispatch-rc records the closing line's kind as the run record's `closing` key (watcher and
  reaper, read before claude ends; `end_reason` untouched), dispatch's screen-road `queue_ended` passes it as
  `dispatch-queue ended --closing`, and the sweep reads it for a run whose dispatch is gone. No host claims a relayed
  entry; any put of the branch (or another branch's of its key) replaces it; `--cancel` removes it as a queued one; `watch`
  exits 3 on it; the sweep drops it after 7 days or once origin's branch is gone, and releases its held pin once pushed.
  `queue_holds` and autofinish read it as no next step. The headless and vendor roads keep none, as before.
- `build-review`'s cap judges the branch's own change (finish-cap-rebase): a finish at the cap ends clean on a
  tests-only move read as each tip against its merge base with main, so a rebase onto a main that moved under
  `modules/` no longer counts main's commits as a code move. A path main did not move is compared by its exact
  entry, one main moved by what one `git merge-file` of the reviewed change onto main's blob makes, and only where
  that conflicts by a replay of the commits a rebase keeps, trusted when it rebuilds the reviewed head and agrees
  with a replay of every own commit; so at the cap, once a tests-only fix follows the review, a move of the
  branch's own code past the reviewed head still refuses, a binary's, a guard moved between like functions, a
  merge's hand resolution lost in the rebase and a fix main holds a patch-equivalent of included. `branch_moved`
  and `covers` still compare diff text, which hides a guard moved between like functions and a binary's change
  (unchanged; TODO.md [branch-moved-text]).
- A stale copy resets to origin and runs (fst-reset-origin, finish-stale-tip (a) and (h)): where a host's worktree
  holds only changes origin's tip already holds (a peer's `/finish` curated and force-pushed the branch), the landing's
  origin gate (`autofinish-run`'s `tip_gate`) and dispatch's build road reset it to origin, the old tip kept on a
  local backup branch `<branch>-local-pre-reset[-N]`, never pushed, and run; both share `bin/stalecopy.py`, which
  judges history first (every commit since the fork one origin's branch held here once, by its remote-tracking
  reflog) and then content (a three-way merge per path, never patch-id), from the fork and again from every value
  origin's branch held here and every first-parent commit, so a revert another host pushed and a curation never took
  in is work origin lacks, within one deadline. A commit origin never held, or a copy holding any line origin lacks,
  is refused as before, the refusal naming the commits or paths.
- A vendor run's end row says whether it was stopped (`stopped`: `dispatch --end`, a requeue or a signal), and a
  signal during the narrow review round past the cap ends the run as every other stop does, never as the cap; trim
  reads a stopped run as no arm's failure.
- A typed pin carries its reason (pin-why): `dispatch BRANCH --pin HOST|here` exits 2 without `--why TEXT`, one line
  saying a pin is for a run only that host can do; `--on` stays reasonless. The reason rides on the queue entry as
  `pin_why` (a re-put, a `--next` and a `--replace` keep or drop it with the typed pin itself), on a one-shot's plist
  and ssh line as `DISPATCH_HOST_PIN_WHY`, and prints in `dispatch --queue` beside `pinned <host>`. `dispatch-queue
  repin HOST` writes `repinned by hand (dispatch-queue repin)` unless given `--why` (the board's Pin passes `pinned from
  the board`). Every machine pin passes its own: autofinish-run's self-host pin (its ladder's reason) and the lander's
  fix round, the harness adapter's `--on`, a blueprint's named host. A `--pin PEER --why` from inside a confidential
  scope to a reviewed spawn keeps its pin, and the peer records a fixed reason in place of the text; a `--pin here`'s
  stays in the scope's local queue.

- A claimed queue entry that fails before its record for a reason only its host meets (a stale, dirty or foreign
  worktree, no worktree add, no fetch of `--after`'s base, no trust, no screen or claude, a CLI that never started
  interactively) goes back to the queue, refused on that host and counted (`dispatch-queue refused
  --host-failure`), where it was ended fleet-wide; no Fable login with room is a wait (handed back, skipped here the
  hour, uncounted); the entry's own failures (no brief, not on origin, the depth, a
  conflicting merge, a refusal for good) still end it. A cap ends it with a `queue-host-failed` card at three host
  failures or once every host eligible for it has failed it; that card and `queue-failed` also file a stall issue in
  helm's `helm/logbook-repo` through helm's `ask` (claim-host-failure).
- builder-host: a builder whose own agy sign-in file is there reads `ok` at make's sign-in step and at check, and
  is asked for no `--signin-stdin` (the keychain stays the fallback); a link or an empty file in its place fails check,
  as fence refuses a run on it; probe's keychain roads copy the file into a per-run box. agybuild accepts either
  road (agy-builder-signin).
- A missing start-floor keeps its low default when an incomplete core config prevents the queue judge from loading; a present or unreadable floor still fails closed. The dispatch fence can therefore keep running with its wide deny under a broken config.
- test_check.sh judges check.yml's jobs as GitHub runs them: every event, road and carry verdict gets
  one live `check`, a carried head's from the `carried` job on the automerge lane, and no skipped job
  would read as `check` (carry-quick-lane). It keeps PyYAML's user site when it moves HOME.
- build-review: the question's road (rabbit-holes S2). The round ref is the stop's only store (D8-D): a round, clean end,
  continue or land writes its commit first and is refused, nothing recorded, when it cannot; the record-side retries,
  carries and hold-backs are gone. `redesign` writes the `Redesign?` D-item (split and redo, continue one more cap, land as
  is; `Reversible: no`, no Recommended line, D1-A) from the round ref's evidence and commits it; `answer DOC Dn` acts on
  the owner's pick, judged by keel's pick_of: split leaves the branch held and names `pickup seed`, continue is
  `continue`, land is a `Build-review: land` commit that ends the step's count and lifts the stop. `continue` wants
  `--answer DOC Dn` from an unattended caller and never lifts a newer hit; one answer per diverging end. After an armed hit
  only a diverging end is taken. `gate` and `covers` fetch origin's ref first and refuse one that does not read (a ref
  holding no commit included). The replay holds a reset back only behind a hit this host never saw, copies a step's
  stale rounds as no rounds, and refuses where origin's trailers do not read; one fetch per call, ssh in batch mode. A
  shadow hit is logged only, never printed to the builder (S4's false stops unbiased). The item's title names its hit
  (`Redesign? <topic> at <sha>`), and `answer [DOC Dn]` judges the answer from the round ref and the doc, on any host and
  after either phase's stop, never from a host's record; `redesign` names the hit's item when it is written already
  (`answered` when the owner answered it), numbers past every head keel reads and refuses a doc keel cannot read; `hit`
  prints the open hit (exit 3 for none), and run-vendor's pre-flight falls back to a Claude run while one stands (S2's
  review round 1). A hit's identity is the commit it was first written as, so a replay keeps its item and answer bound
  (round 2). The item's doc is the Course doc a brief names in any form keel reads (a `Steps: … of`, a `keel step`
  call, a `Task: Build S<n> of`), a curated-away brief read from `<branch>-raw`; `redesign` stamps the doc's Status
  line in the item's commit, leaving a set file with uncommitted edits unstamped; run-vendor records whether the
  relay reached a skipper (the D9 run's round 1). `answer` with no DOC Dn exits 4 for a hit whose item was never
  written, and the build prompt then writes it (round 2). A `Review: finish only` brief's prompt reads a Redesign?
  answer too, and a set file a failed stamp touched is put back (round 3).
- dispatch's build prompt: a round's exit 5 is the Redesign? road (redesign, end diverging, relay, the RELAYED line),
  never a repeated round, and a woken run, finding the question by `build-review hit`, acts on the answer through
  `build-review answer`; `redesign`, `answer`, `continue` and `hit` have allow rules for a build. run-vendor reads exit 5 the same way (until now a refusal, the build
  `failed`); autofinish-run's FINISH_TOOLS allows `redesign … --phase finish`.

- `autofinish-run lander stand --worktree W [--dry]` (stuck-ships S6, the G4 road): under the start lock,
  keel's `landing --mark`, then `keel stand --apply` on every doc keel lists once each open item is standable
  and every doc `due`; exit 0 stood (the `--road stand` start judges the rest), 3 a wait, DEAD_ROAD_RC the
  owner's (an item no stand takes, a doc with no link, a step the mark left open, an automerge.yml that does not read
  `lander-hold`: S5's rule, before anything is written), STUCK_RC stuck or spent;
  `--dry` carries keel's `would mark:` lines beside what it would stand.
  The stand road reads keel's own `stand --list` and `landing` instead of a copy of keel's item pattern
  (S1's finding 11), accepts a mark commit beside a stand's, and lifts a G4 stop whose only open item was
  a step the mark has since closed. `build-review ended <worktree>` prints the durable log's newest build
  loop for the branch, keel's read for the mark.
- dispatch's unattended prompt names the D-item's trade-offs table beside `Reversible:` (d-tradeoffs, 2026-11-08).

- A review loop that reaches its round cap with that round's real findings all fixed and its check green gets one
  narrow round past the cap (the owner's pick of 2026-11-08, docs/finish-second-review-2026-11-02.md D2): `build-review
  narrow <worktree> [--phase finish] [--json]` grants it (exit 0, the range from the capped round's reviewed head to
  the fix tip and the slice its reviewers read; exit 3 and why when the cap stands), `round` records it (its range in
  the record, `(narrow)` and `narrow=<from>..<to>` on its round-ref commit), a clean narrow round ends the loop clean
  (`reached_by: narrow` in the log line) and a finding keeps the cap. The build prompt, the vendor loop (`run-vendor`,
  its reviewers prompted with the slice) and /finish's loop all run it; `wharf-runs/build-review-narrow` (on; `off`
  turns it off) is a plain limit in the `limits` file. The divergence rules judge it as any round.

- test_check.sh's jobs model reads `format()` and a job's matrix, and expects a scheduled run on the runners
  to run the check job as the nightly's parts, `check (nightly N/3)`, with no job reporting `check`
  (nightly-split).
- `pickup seed --save FILE` passes the lookout's Save payload to `keel held` and commits `<brief>.save` beside the
  seed's brief so `dispatch`'s fire-path `keel held` judges the Save before the run pulls it in (refused to
  unattended callers and `--from`); `dispatch --next`'s hold refusal now directs the run to `bin/ask relay`
  (rabbit-holes S5, D4-B).
- Dnd gates work with either Keel version during independent updates. Recorded and pinned blueprints tolerate the retired key without changing their digests; the seed refusal fixture uses the workflow opt-out and covers success without a contract.

- An agy builder turn can render: headless Chrome refused to start inside agy's
  seatbelt (helm-ui S9's Argon round), so the turn's `KEEL_CHROME` and `CHROME`
  now name `chrome-relay`, and a broker the launcher runs beside the turn,
  outside the seatbelt, runs the real Chrome on a listed set of flags, headless,
  one local page under the worktree or the turn's own temp folder (its TMPDIR),
  no network, writing into the launcher's cache and copied into those roots by a
  walk that follows no link. Every render gets a fresh profile of the broker's
  own, whose downloads land in the call's own folder: without one, a page's
  scripted download reached the builder's Downloads folder. On a Mac a `sandbox-exec` file wall keeps Chrome
  and its helpers from reading the builder's home and the launcher's temp folder (where the run's agy box keeps
  its sign-in token, which a worktree page read by XHR and by an iframe) outside the roots and the call's own
  folder, with Chrome's own sandbox off under it. A render ends at complete output, the timeout
  (what it wrote kept), its caller's lost heartbeat or the turn's end.
  `--sandbox` stays on; reviewers get no relay. `builder-host make` installs PyYAML for the builder's python3s (the
  wharf-runs suite was red on a builder without it) and `check` reads it and
  takes one Chrome screenshot as the builder (builder-render-env).
- `builder-host make` installs session reporting in a Mac builder's home: sessionpipe's install as the builder with
  `--backfill 0 --claude-code`, then the builder's own `sheep gate`, so its Codex and agy sessions reach spacesheep
  through the gate. The sessions-only key comes on stdin (`--sessions-key-stdin`) and reaches the gate's environment
  alone; without it the sink is owed. `check` fails a CLI hooks file without keel's gated entries, with an ungated
  or extra one, a seed that is not the builder's own launcher, an ungated Codex notify or a config.toml root may not
  read, keel's own sink rule, sessionpipe's self-update on, or a builder without `regatta/guarded` or its registry
  (make installs no reporting without them). The builder's config dir gains `regatta/guarded`, and a sweep whose fast-forward moved the clone
  runs `sheep gate` after `vendor-hooks apply`. agy's pair of hooks was probed first
  (docs/agy-hook-pair-probe-2026-11-07.md).
- dispatch reads lighthouse's login guard refusals (not signed in, signed in as another account, its login cannot
  be checked) as host-local on a walk of a claimed fleet entry the claim does not pin here: it is queued again for a
  host that may run it, never dropped with a card. A named login, a pinned entry or a host-local store's fails as
  before; dispatch-queue's claim tells its job which with `DISPATCH_QUEUE_HERE`.
  autofinish-run no longer keeps a caller's own login the guard refuses: like a locked or parked row, the pick moves it.
- node-up's verdict and `builder-host check` read lighthouse's `vendor-hooks sessions` (vendor-hooks-gated): a Codex
  or agy hooks file keel's sheep reads never hooked where the node gates sessions FAILs, naming the file and `sheep
  gate`; a gate refused there (a scope node, no sessionpipe) is `--` (node-up and builder-host). `vendor-hooks
  apply`, which `make`, its sweep and node-up's vendor step run, gates such a file itself, a builder user's included
  (D1 of docs/vendor-hooks-gated-2026-11-07.md, built B: the pre-flights trust exactly sheep's gated entries).
- Codex and Antigravity builder preflights accept the exact session reporting hooks keel's `sheep gate` writes beside Regatta's guards. Keel's writer supplies the expected entries and installed gate path; additional hooks, commands and events still refuse a headless build.
- Remove the `physical:` contract and blueprint field from dispatch, pickup, harness, vendor builds, ship starts, verifier picks and automatic landing holds. Existing workflow, live-write, budget, scope and lock gates still apply.
- A handed finish needs the claiming host's landing switch, and a yolo or dnd
  finish its armed switch, Claude's and a vendor's alike: the queue judges both
  in `eligibility()`, so a fleet where no host may take one shows the unclaimed
  card naming the switch rather than a silent queued entry.
- The builder coin: with both Claude weights 0 and a sized brief's GPT arm at 0 too (Codex off), a worker
  or sr-worker brief draws among the other vendor arms by weight (Argon), never the other GPT size and never the
  Claude arms (with no fresh Argon host it still falls back to Opus), and dispatch keeps that word where it fires,
  a builder host without the odds included; before, it drew nothing and ran today's builder (gpt-zero-argon).
- `autofinish-run lander spend` refuses a stuck key under the store lock, so CI reruns and fix rounds
  cannot spend an unused counter after the ship has escalated.

- A lander closing line ends an idle finish after `NEXT_IDLE` (one minute) and keeps the sweep
  from starting a competing landing, including after the finish session ends (stuck-ships S7).
- Vendor-only nodes need no spacesheep CLI or sign-in: a nonempty login fence naming
  exclusively known vendor accounts makes its verdict `--` and starts no device login.
  An `only` claim filter grants no exemption to a node whose fence includes Claude.
- `yard-node up` requires spacesheep to be signed in on shared nodes, showing only the
  handle. A missing CLI names its user-prefix install command; an unsigned CLI starts
  a detached device flow and prints the approval link. Confidential nodes get neither
  a spacesheep verdict nor a login; dry runs start nothing. Codex's sandbox probe now
  uses the vendor road's own `fence_profile` and child environment, so a plain workspace
  probe passing cannot hide a failure under the build's actual fence.
  A node whose scope cannot be told (no or unreadable registry, a dangling marker, an
  unknown scope or node, a core that crashes) FAILs `not judged` instead of staying
  silent, still with no whoami or login; a pending login is reused only while its pid
  is still this user's `spacesheep login`; one that has printed no link within 5 s is ended,
  its whole group, before a new one starts, never left running unrecorded. A core without
  the Codex adapter says so, never blaming the probe's folder. A pending flow past 5 minutes
  is ended and started anew, never its link handed out with seconds left; the node alone
  decides vendor-only, so a Mac whose fence disagrees with the node's logins file still asks.
- builder-host check no longer crashes run as a builder on a Mac with a second
  builder or a CI user: another home's deny entry refuses even its stat, which
  raised PermissionError in the wall's loop (on Python 3.14 the same home was
  skipped silently); it now reads as the wall holding (run as that builder) or
  a FAIL naming who to run check as.

- run-vendor no longer reads a builder's wait on the launcher's own next stage
  as a hold: three Codex builds ended "WAITING FOR launcher checks and review."
  (the prompt says the launcher runs them), and each stopped before its review
  loop. The hold rule skips only a bare line that is nothing but a wait on the
  launcher (and its checks, review or CI); a bare "WAITING FOR review", any other
  word (a D-item, the owner, a reason) and the house line still hold. The build
  prompt asks a hold to name its doc and D-item, and a finished build to end on
  its summary.
- The launcher-wait rule reads both forms the same way: a wait, bare or in the
  house line's pending form, that opens on the launcher releases the build unless
  it also names a D-item, a doc or a person (`launcher_only`); a stage-word
  allowlist held the prompt's own "checks or reviews" (S5's landing review). The
  hand-over's queue put now times out (300 s) and declines, and helm's stall
  card waits on a clean vendor run's hand-over for 30 minutes at most.

- `autofinish-run lander armed` also needs helm's tick to road a lander stop (`stalls_tick.LANDER_ROADS`, S3's
  to set), so a gate and an armed tick before S3 still end a stop 🛑; dispatch's yolo launch and the hand-over
  judge hold a lander line as they hold pending work (S7's landing review).
- Support Linux agy builds from the builder user's own native sign-in; require confirmed native sandbox startup before sending a task, refusing agy's fail-open AppArmor path.
- An agy build never runs as a node's own user (the Argon design's D1, answered B for Linux nodes, 2026-11-07):
  on Linux `agybuild.builder_wall` refuses, before any turn, a uid with no make receipt, the receipt's owner, or one
  that can list or search its owner's home. `node-up` takes `agy` off the node's own row (a typed one fails the
  verdict) and, where agy is installed, makes the `antigravity` builder user through the node user's sudo (no other
  group, none shared, no sudo, home 0700, the node user's closed to others, agy copied by the builder itself, its
  sign-in owed), then probes the wall as the builder. Its own host row is TODO.md [agy-linux-host].
- Maintain node codex features from vendor readiness and apply vendor guards.

- The Codex fence keeps Codex's own install folder readable: a home-installed
  Codex (npm's user prefix in the home on a Linux node) failed every vendor start with
  `bwrap: execvp …/codex: Permission denied`, since its sandbox helper re-runs
  Codex inside the profile that denied the whole home but the checkout.

- `yard-node up` asks no Claude login on a vendor-only node (a fence that names only the walk's
  non-Claude rows, a Codex builder) and prints that node a sign-in line without `claude auth login`;
  a node where no signed-in login meets the fence is refused before anything reaches it.
- Vendor road fixes (2026-11-06): `run-vendor` commits a builder turn's dirty tree before pushing (`<topic>: <vendor>
  turn <n> — committed by the launcher`, why in the body, `Co-Authored-By` from `vendor_hook.py`'s `VENDORS`,
  `launcher_commits: N` in the run record), still refusing conflict markers or a failed commit and holding any path the
  vendor fence closes; the build prompt starts with `session_name("build", topic)` alone, names no private path, and
  carries the `keel step <doc> S<n> done --branch <branch> --stamp` rule; `harness_adapters/agy.py`'s `git_dirs`, which
  `agybuild.py` passes, names the worktree's `--git-dir` and `--git-common-dir` via `--add-dir` so `agy --sandbox` can lock and commit in a linked worktree.

- Antigravity builds use the shared vendor launcher: stdin stream-json turns in
  one conversation, fresh vendor reviews and verifier, checks and fix rounds
  through a clean end or the cap, with no Claude process. Every typed or drawn
  fire repeats the vendor fence. The builder's per-run keychain, domain and
  model pre-flight fail before sending a task; started failures stay vendor
  failures. Records and coin end rows retain provider tokens and the result.
  The sign-in is read from agy's own log against `wharf-runs/agy-domain` (`account pick` prints no address, and an
  open repo needs no pick: a builder host keeps no accounts registry); an agy reviewer gets no git dir and is held if
  it changes a tracked or untracked file; a turn that changes the git dir's config or hooks is held and the launcher
  runs no more git there (no push) — this run only, as the check runs the branch's code unsandboxed anyway; the
  launcher's git runs with `core.fsmonitor=false`; the turn's guards read the launcher's config dir; a declared
  reviewer that is not ready holds the loop; an unreadable features file waits at pre-flight; a confidential scope
  runs no vendor build, typed or drawn, whatever the tenant's logins (the landing review, 2026-11-06).

- `run-vendor` / `agybuild.py` / `dispatch-rc`: enforce the Antigravity row's 5-hour and weekly ceilings (`window_max`, pace, `week_max`, cooldown/locks) and per-repo tenancy/confinement/`lend_max` rules on the vendor builder road (`run-vendor --preflight` and before turns in `run-vendor` / `vendorlib.turn`), holding with `account`'s `judge()` words when over ceiling and holding fail-closed when no fresh reading is available; on a builder host without `lighthouse/accounts.json`, `dispatch-rc`'s `publish_slots` publishes sanitized per-repo Antigravity verdicts (`{at, probed_at, eligible, why, repos}`) into `<slot-share>/<owner>/runs.json` for `agybuild` to enforce, covered by `AntigravityTests` cases in `test_vendor.py`.
- `harness_adapters/agy.py`: match `Print mode: authenticated as …` and `Headless auth: authenticated as "…"` beside `OAuth: authenticated successfully as …` when checking `agy`'s native login against the `email` lighthouse's `account pick --provider antigravity --json` emits from `logins.json` (or the row), and cover `harness run --harness agy` against the real `bin/account` with no stand-in in `test_agy.sh`.
- yard-node: a node runs Codex's sandbox (node-codex-sandbox, 2026-11-05). Ubuntu 24.04's AppArmor refuses an unconfined
  program a user namespace (`kernel.apparmor_restrict_unprivileged_userns=1`), so every command under Codex's own bwrap
  failed "bwrap: loopback: Failed RTM_NEWADDR" on the Azure node, Ubuntu's bubblewrap too. The guest's new
  `yard-codex-userns USER`, run after Codex's install, loads `/etc/apparmor.d/yard-codex`: `userns` for Codex's native
  binary and what it runs (its bwrap; a path its user owns, who has sudo in the guest anyway), the restriction kept
  for every other program; a second run rewrites nothing. node-up's verdict probes
  `codex sandbox -P :workspace` with a write in its folder (no model) and names the fix on bwrap's failure. Probed on the
  Azure node: a write in the workspace runs, one in the home and the network are refused. `yard-node up` sends the same
  script as root (`sudo -n sh -s USER`) before node-up, so a node rendered before it gets it too. The `codex` feature in
  the host's `wharf-runs/features` line, the need dispatch-queue gives a GPT arm's entry, is node-up's own: added where
  the sandbox runs and the vendor road's own pre-flight (`vendorlib.preflight("codex")`: a codex builder user, regatta's
  guards, a login, the model) passes, taken off where it does not unless `--feature` typed it, and the verdict fails a
  line that disagrees. A node's own user is no builder user (the Argon design's D1), so a node's own row never carries
  it: a builder row's own line does (TODO.md [codex-row]); a claim with the feature and no road fell each GPT entry back
  to Opus (the landing review). The line is the claim side only: a draw reads the drawing host's own features file.
- `dispatch-queue`, `autofinish-run` (landing-slot): from a run cap of 2 up, a claim of a build (any kind
  but `finish`) below `force` leaves a host's last free slot while a queued `finish` this host could claim
  now waits (`_claim`, the claim's alone), naming a still-waiting landing's key in `no-room` in the cap's
  waiting words while `force` keeps its one slot over the cap and a cap of 1 still lets builds run (a landing whose
  build runs here, live and not parked, waits on that run's slot and keeps none, as does one whose attempt in the
  pass failed, its held builds reclaimed in the same pass when no other landing waits and the pass met no held start
  lock, and one this host handed back within the hour, `handed_back_at`, per host, which still claims by rank; such a
  live run's own `--next` is never narrowed; a no-room why that names a node-local entry reaches a fleet entry's
  `prefer_why` as "a node-local entry"); and a claimed finish whose worktree on the claiming
  host is clean, held by no busy session (`lock_refusal`) or unended run, and at a HEAD that has diverged cleanly from
  the queued tip, on a claim of another host's put, is moved past the start's refusals, before `landing()`
  (`stale_move`; a refusal in `start_here` leaves it moved, as a fast-forward is): it saves `<branch>-stale-<head7>`
  locally, resets the worktree to the queued tip (`reset --keep`), logs the backup branch in the run's log and
  starts, keeping today's refusals for a dirty tree, a live holder, the primary checkout, a HEAD ahead of the
  queued tip (or whose ancestry against it cannot be read), a HEAD apart from the tip of this host's own put and a
  tip origin lacks. Cases in `tests/test_rank.sh` and `tests/test_finish_queue.sh`.
- Vendor readers and hand-over (Argon S5): dispatch reads the launcher's reply record before a Claude transcript; clean final builds queue an unpinned finish after releasing their build claim. Builder users never claim finishes. The finish carries the vendor run, build review and gate rows into the claiming owner's logs. `wharf-runs/trust-vendor-review` is off by default, preserving the full Claude landing review and its fix rounds; both loops retain their verifier findings for comparison.

- The `queue` shard runs on Linux: its finish cases judge a prepared host by stand-ins (`config_fixture.sh`'s
  `fixture_finish_ready`: a scheduler that says loaded, a one-word list, `/finish` in each login dir), so a claim's
  finish readiness reads as a Mac's on any host, and test_queue's `systemctl` stand-in answers for a systemd user
  manager (the self-hosted runners have none); `wharf-runs-queue` joins the Linux list and `LINUX_OK`, and only
  `macos` stays in the PR's Mac share (mac-share-speed, 2026-11-06).
- Antigravity builds use the shared vendor launcher: stdin stream-json turns in
  one conversation, fresh vendor reviews and verifier, checks and fix rounds
  through a clean end or the cap, with no Claude process. Every typed or drawn
  fire repeats the vendor fence. The builder's per-run keychain, domain and
  model pre-flight fail before sending a task; started failures stay vendor
  failures. Records and coin end rows retain provider tokens and the result.
  The sign-in is read from agy's own log against `wharf-runs/agy-domain` (`account pick` prints no address, and an
  open repo needs no pick: a builder host keeps no accounts registry); an agy reviewer gets no git dir and is held if
  it changes a tracked or untracked file; a turn that changes the git dir's config or hooks is held and the launcher
  runs no more git there (no push) — this run only, as the check runs the branch's code unsandboxed anyway; the
  launcher's git runs with `core.fsmonitor=false`; the turn's guards read the launcher's config dir; a declared
  reviewer that is not ready holds the loop; an unreadable features file waits at pre-flight; a confidential scope
  runs no vendor build, typed or drawn, whatever the tenant's logins (the landing review, 2026-11-06).

- `builder-host`: add the `codex` vendor (`<host>-codex`, feature `codex`, `only=codex`, the builder's `.codex` hooks and `AGENTS.md`, written again by the sweep after a fast-forward that moves the clone, another `CODEX_HOME` refused, `codex login status` with missing login `owed`, no model call in `probe`, its own sweep LaunchDaemon label, and a shared slot folder across builders on one Mac).
- `dispatch-queue`: no host claims a landing (a `finish` entry) below `normal` priority (landing-floor, 2026-11-06).
  A `low` finish stays queued and the listing says why and how to lift it (`autofinish-run <worktree> --priority
  high`); a landing takes a normal run slot, and builds keep no floor.
- dispatch: a drawn GPT arm's step no longer inherits its session's login label (which pinned it to a host with no codex),
  unless the primary may not run the repo; a vendor fallback the queue did not take waits rather than dropping the entry.

- Vendor pre-flight fallback preserves hard pins, including login and held-worktree pins: changing to Claude never lets another host claim a build pinned elsewhere. A vendor-only pinned host leaves its fallback queued.

- `autofinish-run`: a branch entry stored as `null` in `lander.json` refuses automatic starts as unreadable,
  including before the origin gate moves a tree on a newer tip. Only a missing key reads as an empty entry;
  a person's start and a claim using another host's store retain their existing behavior.

- `wharf-runs-pickup` is back on the Linux list (runner-lsof, 2026-11-06): the self-hosted runners' image has `lsof` (reinstalled by hand, read back on all 13), so `test_pickup` and `test_seed_from` rejoin `LINUX_OK`, the shard rejoins `.github/ci/linux-ids` and CircleCI's matrix, and test_shards expects eight Linux shards.

- dispatch pushes a run's branch before it ends it at DISPATCH_MAX_H (run-push-midturn: the S6 run of 2026-11-01 was
  ended with 22 commits GitHub never saw): `dispatch-rc push STATE`, wharf's `checkpoint.py push`, never --force, on
  all three roads (watch's end, the headless watchdog, `dispatch --end`) as `push --end` (an unheld ready PR is not pushed), the outcome logged; a refused push is
  a line and the end goes on; a `dispatch --end` that cannot end the session drops the hold it wrote. pickup's /move
  pushes neither a HEAD `push --end` held back (its commit of a held run's leftovers carries the hold to the new HEAD) nor, on a peer older than the hold, fails on it. end-warm (a landing ending warm runs) does not push: their Stop did, the landing does.
- A `--next` no longer inherits a login that lends to its repo (lighthouse's lend bar, 2026-11-05): where `account
  limits LABEL --repo`'s `lends` is true, the step walks (auto), on both roads, so past the bar another repo's work
  moves on rather than wait there for the week's reset. A typed `--account` rides as typed.
- GPT coin builds refuse `--if-room` before enqueue or schedule, as explicit Codex builds do: the flag judges Claude's week and must not hold vendor work on a Claude login.

- Owner peer counts resolve custom builder host names through the owner's local fleet-ssh binding, so `make --host` keeps the configured builder cap and leaves room for owner runs. Peer-supplied host names and caps remain ignored.

- The vendor road's landing review (S8): a review turn is a plain `codex exec` under the read-only rewrite, as `codex exec
  review` ignores the format it is given; a `NO_FINDINGS` trailer passes; the fix turn carries the failing commands and log
  tails; a check's exit 3 is green with a note and its exit 2 holds the build; `Held` decides a hold, never a word in the
  text; a run's note reaches the first turn; a `Review: finish only` brief runs the check alone; a blip before any turn
  writes no rotation row; a failed turn keeps the vendor's words; a crashed pre-flight is a wait; a drawn GPT word stays on
  the coin for a brief of its size on a row without the live odds; `dispatch --status` reads a vendor run. Round 6: a review
  turn's base profile is `:read-only`, as `:workspace` grants the cwd whatever its entry says; only `turn.failed` fails a
  turn; a hold is the last line, never a mention, and precedes the dirty-tree refusal; a turn that commits nothing is a
  failure; the run keeps its mode and task for `--next`; a merge with no conflict is a wait; a fallback clears a pin.
  Round 7: a reviewer's report with no verdict and no word is asked for again in one short turn, as a clean report in
  prose is the common shape.
- yard-node: a new named node comes up from the scripts alone (node-up, 2026-11-05: the first Azure node took a dozen hand
  steps). `node/post-install.sh` writes the datasource as `99_zz-yard-node.cfg` (Azure's `90_dpkg.cfg` sorted after the old
  `90-yard-node.cfg` and won), replaces this boot's ds-identify pick in `/run/cloud-init/cloud.cfg` so no reboot is needed,
  reads cloud-init's merged config back and stops before the seed when it would not boot it, keeps the provider's ssh host
  keys (`ssh_deletekeys: false`) and prints their fingerprints. The guest installs Codex (pinned) and puts the user's
  `.local/bin` first in its `.bashrc`, above Ubuntu's interactive guard. `yard-node add --node NAME --like OTHER --address IP` writes this
  host's side (the node folder, its ssh alias, its `regatta/fleet-ssh` line) and prints the post-install, sign-in and `up`
  lines; `yard-node up --node NAME`, after the owner's one sign-in, sends `node/node-up.py` over ssh: the clones
  fast-forwarded, the first run marked done, `wharf-runs/features` (the folder's names only, none by default: a capable
  node meets `finish-queue` by its own readiness, and `add` never copies it) and `queue-repos`, the overlay's `bootstrap.sh --config`,
  the node's own `lighthouse/accounts.json` (a file, its rows the signed-in logins with the walk's rules, re-written after
  every `--config`), `--hooks` and `repos --hooks`, both timers under the label prefix, then a verdict; it copies the word
  list and names what the registry's hosts and berths still lack. The node's own narrowing survives every `up` (the fix
  round's D1-A, 2026-11-06): its row's `repos.deny` joins the walk's, its `tenant`, `routed` and `enabled` win, and once
  the node holds a file a login it lacks is written only from a `--label` typed by hand: `up` sends a label it mapped from
  an e-mail as `--mapped`, and a file that does not read writes no login; a road that writes no walk puts the node's own
  rows back over `--config`'s link, the node's walk-level `tenants` is kept beside the overlay's, and a node's `off` in
  `wharf-runs/queue-repo` is written back after `--config`, however `--config` ends, and the verdict wants no sweep timer
  where the queue has no home. A login of a provider the node's fence lacks (a scope node's Codex home) is left out on the
  Mac, never refused; `add`'s ssh alias carries every key the like alias names, each quoted. tests/node.sh N2, N10, N18, N19.

- `check` never holds a PR `/finish` launched (check-ci-default's landing review, 2026-11-06): with CI the default, a plain
  check on a ready, curated, unheld PR labelled it `hold` again, which nothing took off; now its own head is only waited on,
  and a newer local tip falls back to the local line, naming `pr hold`.
- The runner berth (free CI S6, 2026-11-04): with `wharf-runs/node/runner` naming a login, `yard-node render agent` makes
  the guest a CI runner's berth (`node/runner/`): that login with no sudo, password or group and its ssh keys restricted;
  podman, uidmap, slirp4netns and nftables; its subordinate ids, linger, the user instance's cgroup controllers delegated,
  podman's AppArmor profile where the apparmor package ships none; and an nftables fence on its own sockets that drops the
  tailnet, private networks, loopback, link-local and ULA, the metadata service among them, but for DNS to the guest's
  resolvers. The runner itself is wharf's `ci-provider --runner install` over ssh as that login. tests/node.sh N16.
- `wharf-runs/start-floor` is a fleet limit (`<provider>:low|normal|high|force`, `*:` for providers without a line,
  a bare floor for `*:`, default `low`): the queue leaves entries below their provider's floor queued on the
  claiming host, and the direct fire path checks it too. Finishes pass; a line that does not read holds that
  provider's starts below force. Queue lines,
  the shared queue reader and helm's board name the hold, which lifts at the next claim after the floor drops.
  A Codex or Antigravity build on the vendor road (`run_vendor`) meets its CLI's floor under the start lock, and
  a vendor arm that falls back to Opus meets Claude's floor before its login pick. The landing floor
  (`floor_refusal`: no claim of a finish below normal) is a separate rule with its own words.
  A finish passes by its kind or autofinish-run's receipt, never by a typed `finish-queue` need, and a floor word that
  names no provider, or several values on one line, holds every provider below force.
- The network-stop fixture in `test_autofinish_run.sh` retries a confirmed pre-start dispatch
  refusal at most twice and prints each refusal, before testing the chain's retry policy.
- Finish readiness checks only enabled Claude login dirs, including Orca's local switches. A disabled login
  without `/finish` no longer holds every landing on an otherwise capable host; the installer uses the same walk.
- An unreadable features file holds finishes, including the launcher's choice of pin, so a configured
  `-finish-queue` cannot disappear on a failed read. Host samples advertise grants with negations applied,
  keeping the host row valid when finishes are disabled; unreadable features are reported as unknown.
- `builder-host check` uses enforcement's run-cap parser, so comments cannot hide an invalid live row or misreport a narrowed cap; normalized host names and live precedence agree with dispatch.
- Landing preflights in the sweep and dispatch's completed-build handover use finish picks too,
  so a login between its build and finish ceilings reaches the launcher. Build `--if-room` checks
  retain their normal ceiling and a separate cached verdict. The typed handoff test expects the finish marker.

- The Engine room's S4 (docs/engine-room-2026-11-02.md), the page's queue verbs: `dispatch-queue repin QID HOST|any
  [--dry-run]` pins a queued fleet entry to a host (a typed pin, as `--pin` writes) or unpins it, refused to an
  unattended caller, for a scope's store, an entry not queued (a finish's tombstone included) or held for a live run
  of its branch, a held pin (`pinned_why`, no kind) or one of no known kind, a pinned finish of any kind (autofinish-run
  pins one only where that host must judge or run it), a pin of a finish (`any` alone drops a finish's
  preference: a pin of it would read held, and eligibility meets `finish-queue` for any peer, a Linux berth's own claim
  never), and a host the config does not name for it or that `eligibility` refuses; `dispatch-queue cancel QID` cancels a fleet entry by its id (a finish through `end_op`, leaving
  its tombstone; a finish claimed here whose job is starting its run refused, exit 3), refused to an
  unattended caller in the cap's waiting words, exit 3 when nothing was cancelled, 4 when its write waits in the outbox;
  repin never moves a pin whose run names a login, clears the target's hour's skip and the sweeps' `inelig_` stamps, and kicks the hosts
  that may take it; the branch road refuses an unattended caller another session's entry it would remove here (its own
  run's step, by its record found by ancestry, stays its own; an unattended caller's peer leg over ssh, the dispatch host's or
  `--on HOST`'s, carries `DISPATCH_CANCEL_BY=<its run's session, or ->` and judges every store there as that caller
  (`cancel --for-session SID`; `dispatch-queue caller-session` names it), its own step claimed or waiting there booted
  out, with `--fleet-only` first on `--on HOST`: the design's D4, answered A, widened at its landing review); the branch
  road exits 2 when any entry was refused; repin refuses a host whose queue-mode is `writes`; cancel by id refuses a
  key that names a path; `dispatch-queue features
  [--host H]` prints a host's feature names for its row. `dispatch-rc settle --stale [--older-than H] [--dry-run]` ends
  this host's records of /finish runs sent to a peer that show "sent, no end here yet" past 24 h (never under 9) with
  no waiter alive here and no answer from the peer within the age (the old peer road's leftovers: main makes none, and
  no sweep ends them, so a landing state with no end keeps none), copying the landing state's end where it
  has one, and keeping a record whose peer answered or whose landing state moved since it was judged, and the gate it held;
  `peer_records()` is the one judgement, which lighthouse's `hosts` counts. `hosts put`'s row check takes the
  row's new `checks` ({busy, cap, waiting}) and `features`, refusing a malformed one; `checks` is a gauge, outside
  `row_sig`. A caller unattended here is judged by its own run record: an inherited `DISPATCH_CANCEL_BY` or a
  `--for-session` naming another session refuses that session's entries (its own: the step it put, or the run it is),
  and `dispatch <branch> --cancel` exits 2 for an entry refused; `dispatch-queue cancel`'s branch road answers 4 for a
  cancel that waits in the outbox, which dispatch says and exits 0 on, as main did (keel's lookout reads non-zero as
  refused); a peer leg marked `DISPATCH_CANCEL_BY` exits 5 for an entry refused, which its sender reads as 2, apart from
  any dispatch's usage or no-repo 2; `--cancel --on HOST` keeps the local fleet judgement's refusal. Cases in `tests/test_queue.sh`.

- A GPT arm cancelled at fire skips vendor pre-flight and uses its Opus fallback. Any vendor fence refusal during a coin draw's pre-flight also falls back (exit 3), including a public repo; typed Codex harness and GPT model selections keep exit 2.

- The vendor road's landing review fixes, round 2: run-vendor's pre-flight probes the worktree's lock and live owner, so a wait hands the entry back before it is marked started, and a race past it ends in the cap's waiting words with the entry kept (exit 4); a registry that does not walk is a wait too; a typed vendor refusal's FAILED line is run-vendor's verdict alone, never a peer's stderr note before it; a GPT arm cancelled at fire on a brief now principal runs the Claude principal build at its own model and effort; a failure before any commit queues its Claude retry with the run's skipper, mode, depth, note and origin, without the codex need; a typed codex run requeued from its record comes back a codex build (`entry_of_record`). Round 3: a wait on the real call hands the claimed entry back queued (it was removed by the sweep's end), and any fence or pre-flight refusal there is such a wait, the next fire's pre-flight deciding; a cancelled arm keeps the model its tier gave it; `--harness codex`'s parse-time refusals end a fired job's entry and plist (`codex_refuse`); the launcher lock is released before `--next`, whose pre-flight probes it. Round 4: a Tier line's tier word decides the GPT class alone (an architect or main brief naming Opus keeps its Claude route); a launcher failure before any vendor turn (a fetch) is a wait, exit 4; the fallback's login pick refuses as the main road does; `--next` reads only this topic's own brief name.
- The vendor road's landing review fixes: a typed `--harness codex` names its codex need the harness's own, so a pre-flight fallback to Claude drops it; a typed yolo or dnd with codex is refused and an inherited one dropped (a GPT arm's too); an ended held, cap or failed run frees its worktree's lock; a merge of main that conflicts is aborted and the run held; a stop (`--end`, `--requeue`, a signal) asks no Claude retry and keeps its reason; a refusal a wait fixes (a torn registry, a live launcher) exits 4 in the cap's waiting words; an edit of the builder's own brief schedules no `--next`; a refused `--next` no longer crashes the launcher; vendor rows carry their brief class.

- Vendor dispatch reserves its host slot through launcher preflight. A fallback keeps caller-required host features, bar codex (only a codex builder row has it, and it has no Claude login); a code reviewer's NO_FINDINGS reads as []. A vendor turn holds on a checkout with a `.codex/` path or a builder home whose hooks.json holds any hook but regatta's PreToolUse handler; a confidential scope name holds at least what the publish gate holds (5+ characters anywhere, a shorter one at a token's start); run-vendor merges the main checkout's main (workflow.json's `main`); the house WAITING line holds with no name, a spaced or an accented one; a check refused under load runs once more; a principal next-step brief no longer fails the review; a turn keeps its DISPATCH_DEPTH; `--harness codex` takes no `--if-room`; a typed codex dry run names the model it will run; cross-vendor reviews read spaced and split-line feature lists. Origin checks match only the current topic's review, and zero-Claude-weight builds read bulleted Tier lines with the shared brief parser so each GPT arm keeps its size.

- Vendor launchers accept an abandoned worktree owner after the shared lease TTL, while the advisory launcher lock still excludes a live run. Checks and continuation keep the skipper, ship and relay address without carrying the old fired job's identity into the next step.

- Vendor review fixes: launchers mark checks unattended so they read main's contract; a check-only fix needs a fresh review, including at the round cap. A committed next brief is dispatched with its branch while the launcher still owns the worktree. Launcher merges no longer suppress a separate Claude retry after a vendor fails before committing.

- The builder sign-in retry preserves the selected owner, so running make through another administrator's sudo cannot switch whose configuration it copies.

- A feature-restricted GUI host keeps its run cap and can claim eligible builds without a builder receipt; only a user-domain restriction or an existing receipt requires builder state.

- Published run caps normalize configured and requested host names as dispatch does, so a live override using an underscore still narrows the owner's publication and its builder's cap.

- Slot publications re-read the queue's held reservations when no count is supplied: spent or expired claims stop holding the peer's cap even when no new queued build is eligible here.

- `check` defaults to PR CI, reusing required greens on the exact tree before a push or local
  slot. `--local` selects local suites; `--only`, `--full` and `--fresh` rerun locally. Missing
  protection files use the API, unavailable CI explains its fallback, and the private publish
  gate runs beside CI without slots and counts in its verdict. `--ci-no-merge` protects a curated tip.
  Unattended checks keep the listed local gates from both main and the branch, and wait through
  gh's initial "no checks reported" response while CI starts.

- `check --ci` marks a checkpoint draft's body before readying it, keeping later CI checks able
  to merge a newer main without mistaking the build PR for a curated landing.
- Finish picks carry `--for finish` and an internal one-use receipt, on autofinish-run's direct and
  claimed queue roads, its cached retry, and dispatch's auto and bound start picks. Dispatch consumes
  its receipt before the session starts, so a later build inherits no finish allowance.

- `check --ci` records ownership of the `hold` it adds; `/finish`'s `pr ready` releases it during
  curation so automerge can finish after a CI wait times out. A pre-existing manual hold stays owned by its owner.
- `check --ci` returns red immediately for a failed required context, even when another is pending
  or missing, so a timeout cannot replace a known CI failure with a passing local fallback.

- `check <worktree> --ci` uses the branch's held, non-draft PR CI for build loops: the Linux
  matrix and scoped macOS share run in parallel, with required contexts read from origin/main's
  protection file, else the API, and a verdict tied to the pushed head. Main is merged only for builds
  (with main moved, a ready landing answers locally; `--ci-merge-main` is the owner's yes, refused
  unattended), conflicts abort and report their files, failed jobs print their failing log lines,
  and a signal ends the helper with INTERRUPTED. Unavailable CI, a branch already landed, or a
  confidential or guarded repo falls back locally. Commands neither CI's line (`.github/ci/share.sh
  line`) nor check's explicit local-input list covers stay `UNRUN`, exit 3; a repo without that CI
  line checks locally. A new PR opens as a draft, labelled before it is readied. build-review counts
  a clean merge of main as no new code (`branch_moved`), so it owes no extra review round.
  `--ci-wait MIN` defaults to 120. Dispatch's shared build prompt names this road for Claude Code
  and Codex. This spends CI minutes and may open or ready a PR labelled hold.

- Tests: prepare Linux candidates with portable date, sed, plist and mtime operations, an isolated
  git identity across HOME moves, and a named stuck-hook process on each OS. `tests/check.sh`
  accepts `--list-shards` and `--shard NAME` (off macOS still `LINUX_OK`'s suites only;
  `WHARF_RUNS_LINUX_PROOF=1` runs a shard whole, to prove it). The check line names the suite once;
  share.sh splits it into ten `wharf-runs-<shard>` ids. Eight passed on GitHub's ubuntu (#500);
  eight joined the Linux list and `LINUX_OK` (`pickup` after its runners got `lsof`, runner-lsof), `queue` and `macos`
  stay in the Mac share. `share.sh whole` runs the suite once, in its lanes, not shard by shard.

- `autofinish-run`: an inherited hold survives a retry that dispatch refused or whose waiter could not detach
  (stuck-ships S1). Those starts record `never-started` at a refused gate, which previously lost the died run's
  hold at the next retry. A record carries a hold only where it was carried (`hold_from`: a chain or lander relaunch,
  a retry, a lander's own hold that is no mode ask), whether or not the retry's own judgement also holds, until a
  person's typed or merge launch; a hold a run judged by the mode's ask is judged again, so a mode raised since is
  read. A stuck key or a dead road tombstones a claim's tip `failed` only for a lander's claim of this host's own put
  (`claim_final`); another launch it refused is handed back, so `lander reset` lets it go again. Cases record repeated dispatch refusals through
  `record()`, repeat failed detaches through `give_back()`, and check the retry's prompt and the person's release.

- The builder coin's and the finisher's rotation fences ask the core's `scope_rotates` (scope-rotation, 2026-11-04): a
  confidential scope draws unless it says `"rotation": false` (the owner: one scope opts out, the others draw); a `rotation` that is no
  bool fences. Each rotation row (`builder-rotation.jsonl`, `finisher-rotation.jsonl`) carries `scope` and `confidential`, and
  `autofinish-run rotation` counts a rotating confidential scope's rows.

- A Codex start a caller with no harness ctx makes fails with its own message and exit code, never an
  AttributeError over it; ProfileTests walk the fence in their own process, inside their patched roots (a runner
  Mac's busy TMPDIR made the stand-in's exec fail E2BIG), and own-cap's lock case stubs the flags `_launch` makes.
  `_build_hook_flags` loads `vendor-hooks` via `common.load_source` (no `load_module`; `code-quality` S4),
  `test_codex_profile.py`/`test_harness.sh` follow suit with short fixture tokens for `helloworld` and drop unused locals,
  and `test_vendor.py` writes `.gitconfig` inside `T`'s home (`codex.child_env` clears `GIT_CONFIG_GLOBAL`) and clears
  `SHEEP_POLICY_HOME` beside the other caller session markers.
- The Codex fence denies the known container daemons' sockets the machine has, by their real paths, egress on or off
  (codex-build-network's G1 hold): Docker's, podman's, containerd's (k3s's too), incus's (its user socket too) and lxd's
  known paths, and a `docker.sock`, `podman.sock`, `containerd.sock`, `crio.sock`, `buildkitd.sock` or `libvirt-sock`
  in `/run` or `/var/run` or one folder down, and the socket a
  `unix://` `DOCKER_HOST` or `CONTAINER_HOST` of the caller names, wherever it sits. Whoever connects
  runs a container that mounts any host path, past every other row: a sandboxed curl on the Linux node got the
  Docker daemon's `_ping` answer with egress on (Codex 0.166.0), and none under the row (with egress off Linux's
  seccomp refuses every AF_UNIX connect, row or not). A link (a Mac's `/var/run/docker.sock` into its home) is judged
  by its target, and one already under a denied folder gets no nested row. test_harness adds stand-in cases and a
  live one wherever Codex is: a listener of the suite's own, refused by its row with egress off and on, answering
  with no row and egress on, and this machine's own daemon socket where one accepts a connect. Not yet run on a
  Mac: Codex's seatbelt with egress on allows `network-outbound` whole (its source at rust-v0.166.0), and whether a
  file row refuses a unix-socket connect there is what that live case answers on the first Mac that runs it.
  A resumed build-home thread mends its home first (no config.toml, the links remade), or does not resume; a Library
  in HOME that is a link gets no row of its own (Codex would resolve it onto the target, which the walk judged already).
- The network gate keeps egress off when the registry's `guarded` is no list of names (the core's reader drops
  it and would read open), and a build home made beside another start never starts offline over a file the
  other start removed first.
- Codex builds and Orca's Codex terminals enable the `regatta-fence` network setting only for an open repo,
  on Codex 0.166.0+, with the exact installed guards entry reported enabled (the owner, 2026-11-04: "open codex's network").
  An unreadable or absent scope registry, confidential or guarded repo, old or unknown CLI, or absent, stale
  or disabled guards keeps egress off. The launcher's hook-trust flag is used only when the entire hook set is the single vetted
  guards group. A local `hooks/list` query checks every active config source before that flag is added,
  including project hooks, inline TOML hooks and plugins; no thread or model turn starts. An incomplete
  or failed query, or any additional handler or event, keeps egress off and retains normal hook trust checks;
  the flag never approves foreign hooks or bypasses sandbox approvals. Inherited credentials and SSH agent channels are removed; shells use
  the core environment with the run's markers and check paths set explicitly.
  Orca terminal commands start from `env -i` with named keys only, explicitly pinning HOME and CODEX_HOME even
  when unchanged in the harness; the pane's shell expands its own TERM, locale and the `ORCA_*` keys Orca's Codex
  hook gates on, and neither terminal-only credentials nor unlisted launcher variables reach the worker.
  Their `CHECK_LOGS` is inside their own scratch folder, overriding any inherited
  destination; shared check logs, remembered passes and slots stay denied with the rest of Library.
  A harness run preserves its logs beside its record as `.checks` before removing scratch. Pass memory is
  off in the child. Network access alone does not run the whole contract check: shared scheduling and
  private inputs still need the outside checker, wharf-runs' `check <worktree> --ci` run outside the sandbox by the session
  that started the build or by the landing's /finish: a Codex build runs no contract check itself; commits and git fetch
  may need approval for git writes.
  Egress stays off on every platform for now, saying so (D1-A, the owner, 2026-11-19: off until a live case proves the
  fence there; TODO.md [codex-egress-live]): the read fence has never run under Codex's Linux sandbox, where bwrap keeps
  the host's network namespace once egress is on (the daemons' sockets are denied since the G1 fix), and on the runner
  Mac (PR CI, 2026-11-25) a stand-in daemon's socket answered a sandboxed curl past its own deny row with egress on:
  Codex's seatbelt does not refuse a unix-socket connect by a file row, so Docker Desktop's socket would answer too.
  test_harness's darwin leg expects that answer; when it reads refused, the Mac's gate may lift. A build whose network verdict is
  otherwise yes starts from its own CODEX_HOME, `regatta-build` in the login's (D2-A): the login's sign-in, its lock and
  AGENTS.md linked, the vetted guards written as its whole hooks.json, no config.toml; so a login home carrying Orca's or
  sheep_gate's entries no longer keeps every build offline, and those entries (session reporting, never a guard) do not
  run in a build. Its thread resumes there, behind those guards or not at all; a build home that cannot be made (no
  sign-in file: a keyring login) or does not check starts the build offline from the login's home, as before. An offline
  build and an Orca worker keep the login's home (Orca's hook reports the worker), so a worker on a mixed home stays offline.
  The guard check rests on a live `hooks/list`: test_codex_profile.py runs the real CLI where Codex 0.166+ is installed
  (read on Linux, 0.166.0: the build home's one hook, ours, `enabled` while `untrusted`).
  The read-fence prerequisite from evolve-codex-fence is included: other homes, mounted volumes and temp
  roots and a Mac's shared folder are denied, walking checkout ancestors so git can stat them and keeping the run's scratch writable.
  A `TMPDIR` beneath a system prefix (such as `/dev/shm`) is denied too, including through a symlink;
  only the system prefixes themselves, their ancestors and a folder that is or holds one of the caller's PATH folders
  (main's `/usr/local`, an Intel Mac's Homebrew) are spared as needed by commands.
  `/dev/shm` itself is no deny root: Codex's bwrap mounts a fresh `/dev`, so other sessions' files are not there,
  and a row on it broke POSIX semaphores in every Linux build (probed, 0.166.0). HOME's `Library` row is written only
  inside a walked HOME (a deny nested in HOME's own stopped bwrap from starting). A vendor turn names its own flags,
  the network off, so its hook-trust insert is never repeated. Codex's own env sign-in (`CODEX_API_KEY`,
  `CODEX_ACCESS_TOKEN`) stays with an exec build's codex process (an Orca worker's starts from `env -i` without it); a build's and an Orca worker's shells never get it
  (`inherit="core"`), while a vendor turn's shells keep main's policy. A hail queues on the thread's own home, and
  `harness status`/`list` read the build home's store beside the login's.
  Links, glob-like names, unreadable walks and cloud-provider folders keep that fence's handling.
- Message peers for hail (node-hail): `bin/message_peers.py` adds the fleet hosts ref's fresh bare names (`dispatch-queue
  hosts get --cached`, no fetch), `wharf-runs/kick-ssh` and the node folders' aliases to the configured `wharf-runs/ssh`
  peers, so direct hails and mailbox pulls reach nodes with no node on `wharf-runs/ssh` and no change to placement. An
  added name that is a confidential scope's yard or own node (the core's `nodes_here`, `<scope>-agent`) is skipped by
  automatic walks, and so is a host whose fleet row is torn or carries a `scope` marker that is no open scope here, however old the row; a node folder whose `scope` names no open scope here is blocked, and a builder user's row (`builder: true`) is added only by a configured alias; a kick alias alone is added only while a fresh, unmarked row vouches for it (a sample up to 5 min ahead of the reader's clock reads fresh); a registry, yard or node folder that does not read drops every added name; an explicit `--host`
  keeps its exception. Mail pulls reserve their settle time; the generated ssh bundle carries the core locator, and its
  peer half judges the sender's transmitted fence verdict (a typed `--peer-half` still judges its own cwd).

- Queue departures are logged by both stores before they can land, then confirmed with `removed`, `replaced`
  or `tombstoned`, including sweep cleanup and outbox replay (queue-entry-vanish). Each event names the entry,
  its prior state and why; fleet events carry the candidate commit. A log that cannot be appended never holds
  the write: it lands, named on stderr. A lost lease logs preparation alone. Delayed run cleanup built from an older entry
  (an outbox replay) also checks the entry id, so it cannot delete a replacement; the sweep's and a fired job's
  own cleanups read the entry at their write and still can, on the same host in the same second, as before. The finish queue suite covers
  these roads and a pinned build replacing a stopped finish tombstone.

- A capable non-Mac host now meets `finish-queue` without a feature line: the loaded autofinish schedule,
  publish gate's word list and `/finish` in every login dir are checked by the same function as `install.sh --check`,
  once per queue pass. Claims and queue rows name missing prerequisites. Darwin keeps its grant; an explicit
  `finish-queue` still grants it, and `<host>:-finish-queue` overrides either grant (finish-capable).
  The launcher's ladder pin uses these rules too: a disabled Mac hands its finish to the fleet, and a capable
  non-Mac can keep the pin without a feature line, so the launcher and claim agree.

- `builder-host` after the S9 landing's last review: a builder is held by leaving its row off regatta's `hosts` or the scope's `berths`, which `make` and `check` leave alone; `make` prints the owner's `wharf-runs/run-cap` row as owed and `check` compares it with the builder's (a row that differs fails, an absent one under a narrowed builder is owed); `make`'s closing steps and `check`'s remedies carry `--owner` and a given `--host`, bar the sign-in line; a builder keychain not made yet stays `owed` in `check`, as `make` reported it.
- The S9 landing review's fixes: `builder-host check` runs the keychain line only as root or the builder and the ssh line only as root or the owner (the caller's own command without sudo, the other owed), so a non-root check never FAILs on sudo; a probe daemon's plist is removed whether its run ended or timed out, and any one left is retired, so no probe runs again at a boot; an old sweep plist launchd never loaded is unlinked without a bootout; a builder's `wharf-runs/launchd-domain` is read bounded (no link, no FIFO), so root's check never blocks on one; a force entry keeps its one slot over the cap, on a builder over its shared cap and on any host over a cap of 0 (none for a builder that refuses claims); check fails a builder row only above the owner's published cap, a lower one reading narrowed, and a row dispatch reads as no cap (`0`, `01`) as no cap; `make --cap` outside 1 to 999 is refused (a run cap of 0 is no pause); `make --dry-run` never sudoes for the sign-in; the owner's count of a peer is never narrowed by a cap that peer published.

- Harden the builder host make road and remove its S9 hold: explicit owner preflight, clone-gated daemon installation, safe sweep replacement, verified CLI signatures and keychain items, Remote Login membership and an owner-side SSH check. User jobs carry Background session keys; root probes through a one-shot LaunchDaemon. Slot publications preserve reservations and carry registry digests and caps; stale registry copies refuse claims, builder caps follow the lower owner cap, and unverified peer pids expire.

- overdraw (2026-11-04, lighthouse's account): dispatch's fire-time pick, every autofinish-run pick and autofinish's
  week() pass `--overdraw`, so with no login under its week bar a run or landing starts past one (week() reads it as
  tight); a build asks only at `--priority` high or force, a finish at any of its ranks (normal up; the owner, 2026-11-05). The pick only decides; dispatch logs it with `account overdraw-log` once the session began, its own pick's
  object or the one autofinish-run hands its `dispatch --start` (ACCOUNT_OVERDRAW_PICK, never passed to a session),
  and says so in an `== overdraw:` line.
- A node's Orca refusal and its Linux suite (yard-orca-serve, 2026-11-05; on the orca adapter's Linux road below): on
  Linux, `wharf apply`'s gate, `harness run`, `wharf status --orphans` and the tick's per-pass reads (`orca_reads`; orca-hint-rest, 2026-11-09) say "Orca is not running here" naming the headless server and its host (`systemctl --user
  start orca-serve`; installing it, `modules/wharf-runs/bin/orca-serve-agent here`, is the owner's) instead of the Mac's app, and `harness run` with no
  `orca-ide` on PATH says so on its own; a Mac's words are unchanged, every caller's now from `not_running_hint(caller, machine)` (`reads` keeps the status and reads' "the app's runtime answers the CLI").
  `HARNESS_ORCA_PROC` stands in for `/proc`. `tests/test_orca_runtime.sh` (on the Linux list, as test_harness's argv
  cases are not): each OS's road and every refusal's whole words through the adapter, wharf's own gate, its reads and `wharf apply`'s gate on a blueprint, with
  stand-ins for pgrep, orca, orca-ide and the process table. docs/yard-orca-serve-2026-11-05.md.
- pickup: past `run()`'s refused-exec answer (126/127, the `run()` entry below), three of pickup's four `ps` calls go
  through `ps()`, None when ps cannot run (`own_outputs` keeps its own guard) (sandboxed-seed; docs/sandboxed-seed-2026-11-04.md): `running()` reads a live pid whose start it cannot read
  (ps refused, timed out, or blank with exit 0) as running, and a blank with exit 1 (no such process) as gone (as an entry with no `procStart`: the session
  lock it gates stays held), and the VS Code walks read as no window and the PATH's `code`. The seed path's own fences
  read no `ps`; the tests' `ps_refused.py` refuses every `ps` with EPERM and shows each still refusing, the seed laying.
- Codex builders (Argon S8, ahead of S4): `run_vendor` drives one fenced conversation through build, fresh reviews, verified fixes and checks; the launcher owns Git network steps, the lock and PID record, provider token totals and the end row. `build-review review --cli codex|antigravity` adds the CLI review verb (Antigravity is the S4 seam). Two Sol arms, `gpt-big` at xhigh and `gpt-mid` at high, widen default odds to 1:2:2:1:1; named and positional values read. Zero Claude weights route worker/Sonnet and sr-worker/Opus briefs to their matching GPT size, preserving principal tiers and restoring the old rule with any positive Claude weight. `builder-user codex` shares the trusted source user's plan login without copying the Homebrew CLI. Vendor checks leave the two landing-only commands to /finish; fallback entries return to the fleet and never enter arm samples. Principal tiers are refused again at fire time; a failure before any commit queues its separate Claude retry only after the current claim ends.

- The builder coin's third arm, Gemini 4 Argon (S3 of docs/argon-builder-arm-2026-11-03.md): `buildercoin.py`'s `ARMS`
  gain an `agent` column (`claude`, Argon's `antigravity`) and `argon-high`; the word's one grammar is its
  `WORD_GRAMMAR` (`buildercoin.py grammar`), the coin 0 to 2, and dispatch's two tests and dispatch-queue's
  `ARM_WORD` (with helm's) are held to it by a case each. The odds are the fleet limit `wharf-runs/builder-odds`
  (named weights, default `opus-high=1,sonnet-high=2,argon-high=2`, the owner's D2; its trial read is
  `buildercoin.py odds`), read at the draw and again at fire, where a weight of 0 runs today's builder; the row
  writes them as `o:s:a`, and `odds_of` reads that and #459's `3/5`. An Argon draw asks `dispatch-queue fresh` for
  a builder host (a `wharf-runs/features` line naming `agy`, eligible for the repo, its row on the hosts ref
  `VENDOR_FRESH` young) and adds `--needs agy`; with none it draws Opus under Argon's coin (`opus-high:2:…`), and
  the record and row say `fallback`, with the row's new `agent` and `drawn`. While dispatch has no road for agy
  (`ROADS`, until `run_vendor`, S4) Argon weighs 0 at the draw, so `1:2:2` draws as `1:2` and the row's odds say
  so, never Opus in Argon's place; a note after `#` or `(` in the limit is no text. The fire path falls back the same way, and every host's sweep draws a
  queued Argon entry no host claimed within `REDRAW_AGE` again as that Opus word, `agy` dropped from its needs.
  A requeued Argon run needs `agy` again (`entry_of_record`).
- node-reef (2026-11-04): a named node joins the fleet by itself once its config names a queue home: the clone
  unit runs `dispatch --queue-jobs` (new: the queue's jobs alone, denied a dispatched run as `dispatch-queue jobs` is) and
  asks once for lighthouse's reef seed, which the first sweep takes (`reef apply --seed`); a `yard-join.path` unit
  reruns it when `wharf-runs/queue-repo` or an overlay's marker is written.
- A builder host (the Argon arm's S2, docs/argon-builder-arm-2026-11-03.md, "The builder host"): `bin/builder-host`
  `make VENDOR` (as root, one ssh line; `--dry-run`), `check` (read only) and `probe` (the real user's verdicts:
  G3's reads of the owner's home, `launchctl bootstrap user/<uid>`, the keychain roads; `--with-model` for agy's
  `--dangerously-skip-permissions` and `--sandbox` probes) and `keys` (the builder's config keys and what each
  reveals). make calls `builder-user`, writes only the listed keys, clones regatta over https with wharf's pre-push
  template, runs vendor-hooks as the builder (hooks.json holds `regatta` alone, GEMINI.md), fills fence's builder
  keychain, puts the sweep in a LaunchDaemon with `UserName` and `DISPATCH_HOST=<host>-VENDOR`, and prints the
  owner's side (the registry's hosts line, `wharf-runs/features`, `wharf-runs/slot-share`, `regatta/fleet-ssh`).
  `builder-user` gains its suite's seams (`BUILDER_USER_STUBS`, `BUILDER_USER_HOMES`) and finds gh on PATH.
- `yard-node cloud` learns `provider: oci` (free-ci S5): `tofu/oci/` makes one pay-as-you-go `VM.Standard.A1.Flex`
  (4 OCPU / 24 GB, Ubuntu 24.04 aarch64, as Oracle lists no 26.04) with a 150 GB boot volume under `prevent_destroy`,
  its own VCN with ssh from the tailnet only (`ssh-from` opens one address, briefly), the A1 quota pinned to 4 cores and 24 GB and
  a one-dollar budget alert, both before the instance; the render goes as its user-data, base64 of its gzip. Oracle's API key reaches tofu as
  `TF_VAR_*` only, from the node's secrets file. The guest's Node and Orca installers pick their build by `uname -m`,
  the arm64 Node pinned by its own sha256. A stand-in user-data (a render that refused, for a recorded instance)
  applies only through a saved plan that creates no instance; a region with more than one availability domain is refused.
- `build-review` counts a branch's review rounds and judges two divergence rules (rabbit-holes S1,
  docs/rabbit-holes-2026-11-02.md; the owner's D2 B, 2026-11-03): each `round` writes a commit on the branch's round
  ref, `refs/build-review/<branch>` (an empty tree, `Review round N — …` with a `Build-review: round N found=…
  added=… tip=…` trailer), never on the branch itself, so an amend, a rebase, `/finish`'s curation, a seed and every
  reader of the branch's tip see none (S1's landing review, the skipper's pick: it replaced empty commits on the
  branch). Each call fetches origin's copy into `refs/build-review-origin/<branch>` and fast-forwards this host's, so
  a re-clone or another host reads the rounds back; each write on a claude/* branch pushes the ref (wharf's pre-push
  allows `refs/build-review/claude/**` since this step), a failed push said and retried at the next sync or write; a host
  whose ref diverged from origin's copies its own commits onto origin's tip (`Replayed-From:`), an unpushed clean or
  continue copied as no restart, and pushes at once. `gate` and `covers` also read this host's round ref and refuse
  while an armed hit stands after its last clean or continue, whichever session asks. `rounds_on_branch()` counts from the last `Build-review: clean` (a
  clean `end` writes it) or `Build-review: continue`, a landing's own rounds (`--phase finish`, written `source=finish`)
  counted beside the build's (the owner's pick, 2026-11-07: landing loops were where branches went round most), either
  phase's unwritten armed round holding the other's readers until a round or end writes it, and `continue` refused
  meanwhile; a ref that lost one of the
  record's rounds says `branch count unavailable` and judges the session's rounds. Rule A: round 3 or later, real
  findings at least `wharf-runs/diverge-floor` (5) and over half of round 1's; rule B: the branch's code lines added,
  read at the commit the round's review read (the newest review-gate line's head of the round's phase, else HEAD), at least
  `diverge-ratio` (1.5) times round 1's and `diverge-lines` (200) more. `diverge-mode` `shadow` (the default)
  records and logs a hit and runs on; `arm` exits 5 with the evidence block and writes `armed=` in the round's
  trailer, and until a `continue` every session's `round` is refused (exit 5, nothing recorded) and so is a clean
  `end`; `end --outcome diverging` is taken only after an armed hit. Outcome `diverging` (reopened as `held` is;
  `gate` refuses it, `covers` never vouches past it, `compare` counts every diverging end and each hit, a loop's that
  never ended included), `continue` (by any session: the record's cap raised, the rules' count restarted; given again only where the ref lacks
  it and reads, one whose commit failed written by the worktree's next round or end, any session's, and none written
  where the ref holds a continue after the armed round the end answers; an armed round whose commit failed written the
  same way, after the record's continue and carried into a record that replaces it, and holding every session, `gate`
  and `covers` until it is) and `limit
  KEY`, the four keys' trial read: all four are plain limits in `limits`, so `regatta limit set diverge-mode
  <host>:arm` arms a host with no build (arm only once S2 has landed: no build prompt reads exit 5 before it). The
  core is imported once per call. docs/rabbit-holes-2026-11-02's `loops.py` reads a `kind: diverge` line as a hit,
  never a loop.

- A done build hands its landing over without asking: dispatch reads its changed docs, accepts an idle ending, a legacy landing-only D-item or a wait solely for a step stamp (waived only when the Course doc is not on the branch, or the ⏳ line names that doc and step and keel reads it as wip; an unstarted, blocked or missing step always holds; a landing question counts only where the branch added it), and checks that origin holds the exact tip. Real asks, warnings, review holds and unfinished waits still stop it. The finish prompt removes obsolete landing questions and names owed doc/step stamps in the PR. Every refusal records what would make it land for helm's card; the build prompt and scheduling skill forbid landing questions.
- A question the build relayed and nobody answered holds its hand-over on any ending, its doc changed or not. A done `default` or `ask` build with no hand-over (the landing switch off at its start) records that in its run, so helm cards it for `/finish`.
- `autofinish-run` no longer lets the landing ladder pin a mode or hand-over finish to a host that cannot claim one:
  where this host lacks `finish-queue` (off a Mac with no feature line), that pin is dropped, the entry goes to the
  fleet, and a hold the ladder judged here rides in its rights as a ready PR. A node's handed landing waited for a
  person before (principal tier S4, 2026-11-04). A typed `--on here`, a ship, a brief, a lander (its caps stay in this
  host's `lander.json`) and a chain that resolved to
  another launch stay pinned and still wait there (TODO.md [finish-ladder]), as does dispatch-queue's own pin at the
  put (`held_here`).

- orca adapter: knows a Linux Orca. `_app_up()` looked only for the Mac bundle's binary, so on the yard node (`orca-ide
  serve --pairing-address …`, which runs as `/opt/Orca/orca-ide …/out/cli/index.js serve …`) `wharf apply` over ssh said
  "Orca is not running here" and exited 3 before the first compile, and the tick's `--once` apply then refused the plan
  for having no Run (2026-11-04). On Linux it reads `/proc`'s argv (no exec): `orca-ide` with no CLI script (the app)
  or with `cli/index.js serve` (the server); a CLI call in flight, the launcher's bash step and GNOME's `orca` read down.
  The Mac pattern is anchored, so a shell naming the path no longer reads as Orca. `_bin()` takes `orca-ide` alone on
  Linux, as orca-host and kicklib do, and `ORCA_DATA` is `~/.config/orca` there.
- The macOS share's scope (free-ci S3's landing review): the suites name the peers they run by name, so a change to
  keel or wharf-runs runs sextant's and one to lighthouse, plumb, aurora, atlas or helloworld runs this module's;
  `share.sh linux-ids` no longer lets an edited `check_scope.py` cut the Linux matrix.
- `check`'s scope (`check_scope.py`): a change under `.github/ci/`, where share.sh, linux-tools.sh and the Linux
  list moved from `.circleci/` (free CI's S2, 2026-11-04), runs the whole line, as `.circleci/` did; a change to
  `.github/workflows/check.yml` or `check-linux.yml` runs wharf's suite, which reads both. `autofinish`'s brief
  hold holds `.github/ci/` beside `.github/workflows/`.
- `autofinish-run`'s detached waiter execs a fresh interpreter (`autofinish-run waiter`, its spec in
  `AUTOFINISH_WAITER_SPEC`) instead of running in the forked image: once the caller had resolved a name, the
  waiter's next getaddrinfo died in Apple's Network framework (fourteen waiters on the laptop, 2026-11-01/03), and a
  local landing ended with an empty dispatch log (waiter-fork-crash, 2026-11-03). `detach()` returns only once the
  waiter says "ok" over a pipe, its spec read and its arguments bound: an exec that fails, or a waiter that dies at
  its start or says nothing in 60 s (the run's own budget, if less, never under 10 s), is the caller's OSError, so
  the lock is given back. An "ok" decides it whatever else the pipe says, the pipe is read once more at the deadline
  and polled (no FD_SETSIZE limit), the spec is ASCII JSON, no descriptor lands on 0-2, and a waiter whose caller
  died mid-wait runs on rather than stop on the broken pipe (the finish review).
- orca-serve-agent: its Linux stop and wait match the server's own process (`^…/orca-ide …/cli/index.js serve`);
  `orca-ide serve` was only the launcher's brief bash step, so a server started by hand was never stopped.
- pickup: `run()` returns a failed CompletedProcess (126, 127 for a missing program) on an OSError, never a raise, and
  `ssh_bytes` the same; `git()` still raises, as `out()` reads stdout alone. A sandboxed session may not exec `ps`, and
  the PermissionError crashed `pickup seed`, so `helm send --text` from every confidential scope's session. `running()`
  trusts `kill(0)` when ps cannot be executed; a ps that runs and prints nothing reads as running unless it exits 1
  (sandboxed-seed, above).

- kicklib: the sheep kick road presses over spacesheep's stream socket (kick-socket; TODO.md [sheep-kick], the owner's
  "yes, websockets", 2026-11-02), as the page runtime does: the full key's web session, the socket of the space
  `wharf-runs/kick-space` names (its page declares `kick/*`), `sub` then `send`, ok at the listener's first ack that
  its button began. The POST route S8 guessed (404) is gone. Its client is the `websockets` package's blocking one
  (14.0+), imported inside the road: a python3 without it, or a host with no space or key, writes one line in
  `kicks.jsonl` and the kick goes on to orca, ssh or the poll; `dispatch --roads` notes whether this host can
  press. A refused stream, a space with no press, nothing listening and no ack in time are each a verdict inside the
  road's 15 s, which the mint and the connect share; no press is sent once it is spent. 14.0 is the floor: older
  sync clients hang or wait out the close (the landing review). `tests/test_kick_socket.sh` (on the Linux list): the frame road against a stand-in
  socket, the package missing, the space key, and the whole press against a local stub server where the package
  imports. `kick-roads` names `sheep` nowhere until `kick_probe.py --peer` lands a press from each kicker.
- `wharf-runs/only` (dispatch-queue's `claimable()`, this host's own): a host claims nothing whose needs lack one
  of its features, and never a finish; a file that names none, or will not read, claims nothing.
- The launchd domain is a seam: dispatch, dispatch-queue, dispatch-rc and kicklib load jobs into the core's
  `launchd_domain()` (`user/<uid>` where `wharf-runs/launchd-domain` says `user`, else `gui/<uid>` as before);
  systemd-launchctl takes both. dispatch-queue's `jobs` leaves the sweep to a builder's LaunchDaemon.
- One Mac's run cap is shared by its users: `wharf-runs/slot-share` names a root-owned folder holding one folder per
  user, where each publishes its live runs' pids at each count and each run's watcher start (dispatch-rc's
  `publish_slots`); the cap counts another user's runs only from its own folder and file (no link, no FIFO), each a
  live process of that user's uid with its recorded start (`peer_slots`, read by `busy()` and `live`).
- `wharf-runs/host` names this host's row where it is not the Mac's name (a builder's `<host>-<vendor>`): the core's
  `host_name()` and dispatch's `local_host` read it first, so a job the builder's sweep claimed fires as that row.
- builder-host writes nothing under the builder's home as root: every file and folder there is written by the builder
  itself (a link the builder planted leads only where it could write anyway), root reads there only regular files
  (O_NOFOLLOW, O_NONBLOCK), the sweep fast-forwards the builder's clone at each pass, and builder-user never runs
  the builder's CLI as root and writes its copy and its `.zprofile` line as the builder.
  `check` reads the builder's home only as plain files (a FIFO or a link there fails it, never hangs it), judges the
  sweep by launchd's `print` as well as the plist (make retries a bootstrap once and removes a plist that will not
  load), passes the live limits `regatta limit set --all` writes, refuses an owner who is the builder, and, run as the
  builder, takes its row from `wharf-runs/host` unsuffixed. The sweep's log is opened by its own shell, as the builder.
  A shared cap's file carries `slots`, the user's whole count (other CLIs' runs, research, the parked overflow), which
  the other user counts past the pids it verifies, 64 at most; those slots expire after two sweep passes, a claim's
  reservations ride in them, a headless run publishes after its record, and a blank `ps` for a live pid still counts.
  make takes the pre-push from its own checkout and reads the owner's live cap before the base.
- tests/test_builder_host.sh, portable (in `LINUX_OK`). The three files stay off the publish allowlist until a scrub.

- The builder coin draws 3 in 5 Sonnet 5.5 `high` (was 1 in 5), and plain-Opus briefs join it: a `Tier:` line naming Opus alone, no tier word and no effort but `high` (blueprintlib's `brief_rotates`). Plain Opus is the rules' default line and nothing more (`PLAIN_OPUS_RE`: a reason, another model or effort keeps a brief off). The rotation row's `brief_class` says `specced` or `plain` and its `odds` the draw's; `buildercoin.py rotates` reads a brief's class. The owner, 2026-11-03: more Sonnet rows sooner, fewer credits.

- agy-road (2026-11-04, the owner: "let it run agy builds"): `dispatch BRANCH --harness agy` builds a seeded branch with
  Google's agy CLI. The entry needs `agy`, which only a builder host meets: its `wharf-runs/features` line names `agy` (the owner's rows
  never do: D1 of docs/argon-builder-arm-2026-11-03.md, an agy build never runs as the owner's user nor a node's own),
  and that host judges its own agy (`.local/bin/agy` in the home folder, else PATH: the new adapter's `exe()`, with the
  guards entry and `--sandbox`; dispatch-queue's `eligibility`, and `dispatch-queue agy-host` at the fire, a one-shot's
  included). An agy installed with no such line meets nothing, so only such a host claims it, and
  `--harness agy` rides on the entry as a flag (FLAGS; a host on older code skips it). The fired run skips Claude's
  login pick, trust and tier, keeps the spawn gate, the cap and memory under the start lock, and starts `harness run
  --harness agy` in the worktree with a prompt naming the brief by path; it waits for agy's end, records it beside a
  Claude run (mode `agy`, `harness_run`), leaves the edits uncommitted for the owner's session and hands no landing.
  Refused with `--start`, `--probe`, `--headless`, `--yolo`, `--account LABEL`, modes yolo and dnd, a principal tier.
  A fired job those refuse fails its entry with a card and removes its plist; a `--next` agy step inherits no login. The tenant's fence
  is for good only for a confidential scope: a guarded repo's goes back to the queue, as another host's agy login may own it.
- agy-road's finish review (2026-11-05): the `agy` need follows the owner's D1 on main — a builder host's feature
  line, never an agy installed for the council; `dispatch-queue agy-host` judges this host (exit 3: no builder, the
  fire's "refused for good"; 4: its agy not ready); an inherited dnd or yolo is dropped before the entry is put; a
  blank `ps` start reads as agy still running in the adapter and in dispatch's poll; the wrapper's start is recorded
  beside its pid; the init watchdog never kills after init was seen; agy's guards group must match every tool;
  `vendor_slots` counts each adapter on its own; a refused fired job boots out of `$DOM`, as main's other roads do.
- `bin/harness_adapters/agy.py`, ported from the stranded agy-machines-port branch's `antigravity.py`: agy in print
  mode under a detached wrapper (stream-json both ways, the prompt as one stdin event, `--sandbox` on every run), in a
  `.claude/worktrees/` worktree on a claude/* branch, on `account pick --provider antigravity`'s login (an e-mail the
  pick names is checked against agy's log before the prompt goes in), refused without vendor-hooks' guards entry in
  agy's hooks.json, a prompt over 160 KB, or an agy whose --help lacks --sandbox; `wharf-runs/agy-mode` picks
  `accept-edits` (the default) or `auto`. harness's guard gives it the vendor fence (provider `antigravity`), the
  public-repo rule, the spawn gate and the caps; dispatch-rc counts its live runs, less one dispatch started (its
  record's `dispatched`). Left behind on the branch: the overlay's permission project (agy's hooks carry the guards
  now), the e-mail binding of account rows, the host registry work in rc-hosts, repos and sheep.
- `tests/test_agy.sh`, portable (on the Linux list): a stand-in agy that checks the arguments the real CLI takes.
- The agy road's landing review (2026-11-05): `dispatch --requeue` (and the lid's) leaves an agy build, whose edits a
  cut would commit and push as a wip; the adapter holds its live pick to the fence's `owns` on a fenced repo; a
  dispatched agy run leaves harness's count only while dispatch's record is open; agy gets the chain's env and the mode
  that ran, never the plist's `DISPATCH_MODE`; the peer road sends an agy build's mode only when typed; a principal
  tier and the entry's own arguments are refused before queueing, a claimed entry failed with a card, not requeued.
- The agy road's build review (2026-11-05): the adapter refuses a guards entry whose vendor_hook.py is gone (vendor-hooks'
  launcher would allow every tool call), and so does the queue's agy need; its fence refusal says "in confidential
  scope", as the core's does, so a confidential scope's live-pick refusal is for good; a torn mode read puts no
  `DISPATCH_MODE` on agy's env; harness's stderr goes to the run log and its file is removed. Round 2: past
  `DISPATCH_MAX_H` the run is ended only once agy no longer runs (a pid that outlives its stop by
  `DISPATCH_AGY_GRACE`, 60 s, is killed), never beside a live agy a second writer could join; dispatch-rc counts a live
  agy record whose start ps could not read, as a headless one. Round 3: `--harness agy` refuses `--if-room` (it judges
  the Claude week); at the cap's grace check a start ps could not read for a live agy is read again (four polls), never
  taken for its end, and a pid whose start differs has ended.

- `wharf apply --yard` refuses a node's peer (`<name>-agent`) it has no alias for by naming it a node's, never a
  `wharf-runs/ssh` row, the key the node fence forbids (2026-11-03).
- `yard-node`'s named-node payload writes `wharf-runs/node/scope`, the scope the node serves (empty on a shared
  node): the core's `nodes_here` reads it to tell the node as its scope's own yard (scopes-node-yard).

- deny-drift (2026-11-03): the orca adapter's refusal of a named login in a repo routed off it passes `account`'s own
  reason (tenancy or a scope) rather than naming a deny list; comments in dispatch, pickup, autofinish and
  autofinish-run say the same, and the suites' fixtures route by tenancy.

- `dispatch` (at `--next` and on the fire path) and `pickup` (`seed`, `brief`) refuse a step the brief names that
  waits on an answer picking no listed option, by keel's `held` (exit 3), or one keel could not judge (exit 4: its
  doc another repo's, absent, not parsing, or without the step); any other exit, a crash's 1, passes with a note. The
  fire path's FAILED line says "refused for good", as no retry releases it — the owner's new Answer or a fresh
  architect's design pass does (rabbit-holes S3, D3-A). `--next` says no "for good":
  the run ends on a WAITING line naming the doc and the item (D4-B, until S5's `ask relay`). keel is found at its
  own module's `bin/`, and `pickup brief --unroute` is never held. A seed out of a confidential scope is not judged
  here (pickup's `if scope:` road reads no brief through keel): the fire path judges it as it fires. On exit 4
  `--next` refuses with the cap's waiting words and pickup with the fix named.

- stuck-ships S1, the lander's record (docs/stuck-ships-2026-10-31.md): `autofinish-run --by lander --road
  refinish|login|limit|stand`, the road a stopped branch's next move takes, each lifting today's same-tip refusal
  only while its predicate holds — a ready DIRTY PR with no `hold` label on this worktree's HEAD after main moved
  past it (a launched run, a ready no-landing stop or G11), a login failure, a usage-limit end past the reset its login
  recorded, a G4 stop whose items stood, never taken by keel yolo (judged on the stop, never on a refused start's record). Judged in order: a
  `stuck` key or a store that does not read (refused for every start that is not a person's), a run not ended (a wait, exit 3), the road's cap (exit 9), the predicate (exit 8 when it can never hold:
  a `hold` label, no exhaustion row, no D-list doc), then the same-tip test. One store per Mac, `lander.json` in autofinish's state
  dir, keyed `<repo>/<branch>`, every write under its flock: the caps (re-finishes 2, a relaunch per class 1, reruns 2,
  rounds 1), the same-tip refusals per tip (logged once an hour, never into `autofinish.json`), the lander's hold and
  the state. A road is spent before the run's state is written (a store that does not write refuses the start) and
  refunded on a refusal, one dispatch made after an unconfirmed verdict included, so every exit-0 verdict
  spends it; each text a lander start is refused with is logged once an hour; a person's
  start (typed, or with `--merge`, no unattended caller) resets the counts. `autofinish-run lander show|hold|lift|
  stuck|reset|spend|armed` are the store's verbs for the tick, `pr stuck` and the finish (S3–S5). A lander start lands
  as a typed `/finish` (task-shape D1-C), judged as `handed` is at its start and at `pr`'s re-judge, held again where
  the stopped run was held, the mode is `ask` or unreadable; on finish-as-task's road it is a fleet finish pinned to its host, as `handed` is
  (its caps that host's `lander.json`), its entry naming `road` and the `land_by` its put judged (dispatch-queue's
  `finish_bad` reads both; a claim keeps a flag only where its own judgement agrees), the put spending nothing and
  the claimed start spending the road; the queue lets it past the tombstone of its own tip only when that stop ran on
  the putting host and was no cancel (`tomb_holds`), and the migration of `_land` carries its road and flag; it keeps a chain relaunch `lander`, and carries
  `--yolo`/`--dnd` through the record's new `land_by` while the branch's mode still says so (as does the sweep's retry
  of a died one). The record also gains `automerge`, the PR's auto-merge request at the run's end, and `road`. Cases:
  `tests/test_lander.sh` (Linux eligibility awaits a recorded pass there), the lander's in `tests/test_finish_queue.sh`.
  The stand road reads nested Markdown docs as keel's stand sweep does and accepts only consecutive commits with
  `Stood-By: autofinish` and Markdown changes, including set Status stamps without D-items. Every died lander retry
  keeps its inherited hold after HEAD moves, including later retries recorded as `sweep`; a person's typed or
  merge launch can release it. Every automatic start checks a stuck or unreadable cap store before ending a warm
  run or following origin.
- free-ci S3 (the owner's D1 answer, E with A, 2026-11-04): the Macs' PR `check` job is scoped. check.yml's macOS-share
  step runs `.github/ci/share.sh macos --scoped`: `check_scope.py`'s verdicts over what the pull request's merge commit
  adds to its base (HEAD^1..HEAD; the checkout's fetch-depth is 2 on a pull request), a `SKIP <id>` line for each suite
  the change does not reach. A head whose change cannot be read (HEAD no merge, git or `check_scope.py` failing, a verdict
  list that does not match) or that touches `.github/workflows/`, `.github/ci/` or `check_scope.py` runs the whole share. A push, the nightly run and a hand start
  never take the step and run the whole line (a scope miss shows in the nightly run). Cases in `tests/test_check.sh`; `share.sh macos-scope` says the verdicts,
  nothing run.
- The armed sweep's last step runs wharf's `pr restack --all` in each repo (`restack_dirty()`): a ready claude/* PR
  GitHub marks DIRTY on a list file alone is restacked and pushed, anything else gets its finding on the PR; one
  `restack <repo> #<n> <branch>: …` line each, printed and logged (dirty-pr-rebase, 2026-11-04).

- build-review (landing-fixes-in-run): the loop's last review reads the tip it hands over — each round keeps
  `reviewed`, the head its review read; a round after one that confirmed nothing is still granted when the code
  moved past that head, and a clean end is refused while it has (docs, TODO.md and a CHANGELOG never count).
  `--phase finish` keeps the landing's own loop in `build-review-finish.json`, never the build's record, and a
  `--phase` given twice is refused (the landing's allow rule names it once). `picks <file> <worktree>` reads a
  verifier's report as fix, take or stop per real finding (HELD kept equal to keel's DND_HOLDS by the suite).
  `covers` vouches past a change since the reviewed head that touches only tests/ (a landing's check fix), never
  a suite runner (`tests/check.sh`). autofinish-run keeps the landing's `priority` in its state, puts a review
  stop's (G1r) fix round on the PR comment as `dispatch <branch> --repo <primary> --priority <the landing's, else
  high>` with quoted shell arguments, and allows the finish's `build-review round|end <worktree> --phase finish`,
  `picks` and `cap`. The landing review's fixes: a pick is taken only when it names a listed option by its letter
  with no hedge after it, and two Reversible marks that disagree stop; four more option shapes and `either … or`
  read as a choice; a clean end reads the last recorded round's head, refuses an uncommitted change, counts prose
  in a repo with `in_place`, and an UNVERIFIABLE S1 from any finish round; the landing's own session never writes
  the build's record; `covers` vouches past a suite alone (never a sourced fixture, a helper or a fixtures/ file),
  and nothing when `autofinish_exclude` does not read; `compare` reports a landing's first finish pass.
- finish-as-task (the owner's D3 of node-lands: "The finish should be handled like any other task"): a `/finish` is
  one fleet entry of kind `finish` under its branch's own key, carrying its tip and its rights (by, rule, merge, hold,
  from, a ship's digest; `finish_bad()` reads each, never a prompt or an allow list). `autofinish-run` puts it through
  `dispatch --queue-finish` and writes nothing of the run on the putting host; the build's claim takes it on any host
  with room (pinned where only that host can judge or run it: `--on here`, the landing ladder, a tip origin lacks), its
  job `dispatch --finish` execs `autofinish-run queued QID`, which reads the entry under its claim (`mine --json`),
  finds or makes the worktree from origin at the tip, and starts the run with `dispatch --start --queued QID --job L`
  (the claim's slot, `mine` again under the start lock, `started`, and `ended` at its end). A finish ranks ahead of a
  build of the same priority. One run per tip from the queue alone: a live finish is busy to any second put, a run's
  end leaves a tombstone (`state: ended`, `ran_on`, and the outcome `autofinish-run`'s record() writes with
  `dispatch-queue finished`) that refuses the same tip (bar a run that died, a person's launch over a cancel, a chain
  relaunch over a no-landing stop), a cancel leaves one too, and the sweep reads it (`queue_holds.ended()`); ENDED_TTL
  7 days. `dispatch-queue raise` replaces `land-raise`. Removed: the Mac-local landing queue (`queue-local/_land`,
  `land`, `land-wait`, `land-raise`, dispatch's `land_queue` and `is_landing`), and autofinish-run's peer road
  (`peer-start`, `peer-sync`, the ticket and the waiter that held a lock for a run on the peer, `wharf-runs/finish-on`).
  The sweep moves each old `_land` entry whose waiting dispatch is gone into the fleet, pinned (`drain_land`). Cases:
  `tests/test_finish_queue.sh` (new), `tests/test_rank.sh`, `tests/test_priority.sh`, `tests/test_after.sh`,
  `tests/test_autofinish_run.sh`, `tests/test_dispatch.sh`. From its finish review: a skipper's put is no person, a
  finish needs a Mac or a `finish-queue` feature line, a pinned finish claimed late takes its clean worktree, a
  `failed` start holds no person's launch, `dispatch-queue finished` is denied to a session, stamps compare as instants.

- A claimed entry's job that fails before its run starts claims the next entry for the slot it frees
  (claim-after-failed-start): dispatch's exit (`cleanup`) runs the run end's `queue_claim` once the queue's `failed`
  word took, and the fire path's own end claim leaves a job with no record to it, so one slot is claimed for once.
  One claim per chain: what that claim starts carries a mark (`dispatch-queue claim --exit-claim`, the job's
  `DISPATCH_EXIT_CLAIMED`), and a marked job's failed exit claims nothing, so a host-wide failure (origin down, a
  broken `worktree add`) fails at most the slots free when that one exit claim ran, per claim that began the chain
  (a sweep's, a watcher's, a run end's), never a cascade through the queue; while the failure lasts, each claim pass
  still loses about twice what main lost. The exit claim's `--event-at` is the `failed` word's time. Never after a refusal (said or
  not, a login refused for good included), a start lock given up, a signal once the run's record exists, `waiting` alone, a probe or a requeued end; a one-shot not
  from the queue claims nothing at its exit, and the never-started retry that cannot take the lock again claims
  nothing (a claim waits on that lock). The fire path's second spawn judgement, a for-good refusal of this
  entry alone, claims at its exit: the next entry is another's. Not covered: the first spawn judgement's final
  refusal, which says `failed` before the exit trap is set, the never-started-twice retry's plain claim (TODO.md
  [exit-claim-main]), and a stale job's exit, which frees its reservation without a `failed` word:
  both still wait for the sweep. A claimed job's TERM, HUP or INT before its word is said by a trap (bash 3.2 gives
  an EXIT trap the last command's status, never 128+n), and its exit then claims nothing; the trap goes before cleanup's bootout; `after()` runs as a child
  the job `wait`s on, so a signal ends a long wait at once. Before, the next entry waited for the pending poll,
  another run's end or the 10-minute sweep. Cases: `tests/test_dispatch.sh`.
- `harness` research mode builds the Codex arm's seatbelt with its scratch `config.toml`, `AGENTS.md`, `hooks.json`
  and `auth.json` read-only (the core's `fence.codex_ro`), as council's `arm_home` names them; it named none.
- dispatch-rc ends any run idle a minute on its closing line — done, WAITING, RELAYED, the hand-over; not WAITING
  FOR SOMETHING — unless a person typed into it since its start (`used_again`), its slot back to the queue (the
  owner, 2026-10-31: "They should exit as soon as their work is done"); one with no closing line keeps
  `DISPATCH_IDLE`. A build's prompt says the run ends after its RELAYED or WAITING line and starts no listener
  (runs-exit-when-done; cases: `tests/test_dispatch.sh`). A run's environment carries its step's `--needs` as
  `DISPATCH_NEEDS`, which helm's `ask relay` names on the road back.
- node-road (2026-11-02): orca-host's fence case names helm send as a reader of a node folder (its
  yard's ssh), beside orca-host and yard-node.
- `yard-node words --node NAME | --all [--check] [--dry-run]` (node-lands D1, carried by node-lands-base): the publish
  gate's word list to a named node over its ssh alias, hash-compared, mode 600, never over a copy edited later there;
  dispatch-queue's sweep runs `words --all` hourly on a host that names a node (`words_tend`), called from
  `cmd_sweep` so a writes-only host's early return tends it too (the node-lands landing review's finding 9).
  `cloud apply`'s hand-steps name it. Each ssh call is bounded (60 s); the copy goes live only when its sha256 is the
  list's; `--check` exits 1 on a `newer there` copy too. Cases: `tests/node.sh` N13, N13b.
- `yard-node`'s live writes (`apply`, `launch`, `snap`, `cloud apply`, `words`) refuse under `REGATTA_UNATTENDED`
  as under `CLAUDE_UNATTENDED`. `install.sh --schedule` and `--remove` off a Mac boot out the
  `<label-prefix-previous>.autofinish` job when the prefix moved. Cases: `tests/node.sh`, `tests/test_autofinish.sh`.
- Off a Mac (the Linux node; node-lands round 1, carried by node-lands-base): the suite's macOS-only lines say they are
  not run on the host and, in regatta, run by the pull request's macOS check, which `pr merge` waits for, and its end
  names every suite so left. `install.sh --schedule` schedules the sweep there through `bin/systemd-launchctl`, beside
  an overlay too (whose `bootstrap.sh --schedule` writes launchd jobs only), under the overlay's
  `<wharf-runs/label-prefix>.autofinish` label. `install.sh --check` names what a `/finish` needs on the host: the
  publish gate's word list and the `finish` skill in each login dir. Cases: `tests/test_autofinish.sh`.
- A build round's real findings are a verifier's word, never the builder's (verified-rounds): `build-review round`
  takes `--verdicts FILE`, the report of a fresh `reviewer-high` given only the round's S1, S2 and WRONG items, and
  counts its `WRONG` blocks that carry evidence (an `[S3]` head left out) as `found`, every block as `raised`;
  `--found` takes 0 alone. A round past the first is granted only when the round before confirmed a finding or its
  check was red (exit 4 otherwise). dispatch's build prompt spawns the verifier before any fix, keeps a pre-existing or
  intended finding out of the loop, and re-runs once a failing case the branch cannot reach before calling the check red.
  The landing review's round: evidence wrapped onto the next lines counts and one that says there is none does not;
  a claim that merely names `[S3]` stays counted; a held loop reopened by the answer is granted its round; a round with
  no `--check` grants none; exit 4 is asked before the cap's 3; an `[S1]` the verifier calls `UNVERIFIABLE` is kept as
  `open_s1` and `covers` will not vouch past it. The verifier reads the brief, writes a block for every item, keeps an
  S3's tag and takes a failed merge's S? items as S2. A build already running when this lands keeps its old prompt, and
  its `round --found N` is refused with the verifier's road named.
- dispatch-rc: past `DISPATCH_MAX_H`, a run whose own `check` still runs on its worktree is spared up to
  `DISPATCH_CHECK_GRACE_H` (2) more, unless its last turn hit a usage limit; an end at the cap records what it
  cut (the check's pid and out folder, the limit line) in the record's `cut` and the log. send-road-start was
  ended with its check waiting on a slot, which then passed 7/7 with no session to read it (2026-11-02). Once
  the check exits the run keeps `DISPATCH_CHECK_READ_S` (900) more inside the grace to read its summary, and an
  end after that names the check in `cut.checks_done`. This is the rc road's watcher only; the headless road's
  watchdog still ends a run at the cap. `last_answer` reads a transcript mid-write without dying on a split
  character.
- stuck-ships S1 after the merge of main (its landing review): `STUCK_RC` is 9 (main's origin gate took 6, which
  `cold_prompt` blocks on); the road's stop is `road_stop` (main's `judged_stop` is the origin gate's); a lander start
  is judged whole before the origin gate, so the refinish road's launched leg lives; a lander start is judged as
  `--by handed` is, at its start and at `pr`'s re-judge (`handed_held`; rule M or a carried mode flag a mode launch);
  the refinish road reads "main moved" from git, never the run's `base_tip`, and refuses a PR labelled `hold`
  (`DEAD_ROAD_RC`) or a draft; no road starts on a HEAD with work its stop never saw; a G4 stop with no D-list doc,
  or one keel refuses, is a dead road; a chain relaunch of a lander run that never started judges the kept
  stop; a store key in a shape no writer makes refuses as an unreadable store; a road reads its own stop's
  `autofinished` line only; `lander armed` needs helm's tick armed past its dry hours.
- stuck-ships S1's build review, three rounds: a refinish keeps the tip its run pushed on a kept stop, and with none
  recorded a HEAD off its start is a dead road; a lander's mode flag rides only while the branch's mode says it
  (`flag_rides`, one predicate for the start and `landing()`; never E12's standing yes, which is a person's); a
  chain relaunch of a lander run keeps that run as the stop; the keel's no and a died lander run's hold carry over;
  the stand road takes commits on D-list docs keel reads items in, and reads keel's own `memo:` refusal as a dead
  road, anything else as a wait; `lander reset --aside` sets a store that does not parse aside (a plain reset never
  does); entries holding only old refusal counts are pruned; the store is probed before a warm run ends, and the
  origin gate never moves the tree for a lander start; a skipper is no person to the lander; `lander armed` takes
  `armed` or `landings`.
- autofinish: a root `.gitattributes` that only adds `TODO.md` / `CHANGELOG.md merge=union` lines (and blanks or
  comments) no longer holds a handed landing, and rides with records under rule A: a repo's first `/todo` writes
  one (todo-driver, 2026-11-02). Any other added line, or a removed one, holds as before.
- The hand-over for mode `default` (task-shape S3, docs/task-shape-2026-10-29.md, D1-C): this Mac's landing switch,
  `autofinish arm --landings` (`~/.local/state/autofinish/landings`; off by default, refused unattended, a plain
  `disarm` turns it off with `armed`), read once at a `default` build's prompt. On, the prompt names the hand-over line
  for a done last step and the run's record says `handed=1`; dispatch-rc ends it a minute after a reply of the
  `handed` kind and leaves its slot to the landing (`idle_limit`, `lands_after`), while a WAITING or RELAYED line
  launches nothing and claims at parking (it ends a minute after, as any run on its closing line: runs-exit-when-done); `yolo_launch` starts `autofinish-run --by handed --rule C` (rule L for a deployed branch),
  needing the switch at the launch, not `armed`, and tries a cap refusal once more after `NEXT_IDLE`. Off, nothing
  changes. dispatch-rc's `last_answer` (the watcher, `ask_guard`, dispatch-queue's requeue quote) and the harness's
  `last_reply` (helm) read past Claude Code's unflagged `<synthetic>` "No response requested.", as `yolo_launch` did;
  any other synthetic entry (an API error, a limit) is the reply they read, its words kept, so a turn that ended on one
  never reads as the turn before's closing line; `yolo_launch` declines on it, naming it. Cases: `tests/test_dispatch.sh`, `tests/test_autofinish.sh`.
- Builders on the coin (S6 of the Trim design, its D2-A): while `wharf-runs/builder-rotation` says `until YYYY-MM-DD`,
  `dispatch` draws the builder of a specced brief (a `Tier:` line naming `worker` and no other model, or Sonnet
  alone; a blueprint block's `tier: worker` only through that line, which `wharf check` warns on when they differ) once where it enqueues or schedules the run, 1 in 5 Sonnet 5.5 `high`, else Opus 5.5 `high`, by
  full id. The draw rides every road as `DISPATCH_ARM` (the queue's entry, which `dispatch-queue` now accepts, the
  peer's ssh line, the one-shot's plist), never into the run's session; the fire path re-reads the brief and runs
  the arm only while it is still specced and no `--model` or `--effort` was given, records it as the run's `arm`
  and `arm_source`, and writes one row to the log dir's `builder-rotation.jsonl`. A typed model or effort, a
  principal tier, `sr-worker`, any other tier, a confidential scope, a repo in no scope and a registry that does
  not read draw nothing; a fence closed at fire time writes no row. No key, a passed day or a garbled line: dispatch
  as before, said nothing. A requeued coin run carries its arm on, not a typed model. `DISPATCH_COIN=0|1` forces the
  coin (the tests). New `bin/buildercoin.py`; `blueprintlib.brief_specced`; cases: `tests/test_builder_coin.sh`
  (portable, on the Linux list).
- `build-review covers <worktree> [--base REF]`: exit 0 when the build's loop ended clean (kept by another session)
  and the commit its last build-phase review read carries the same code change as HEAD (a hash of the diff text,
  whitespace kept; docs/, TODO.md and CHANGELOGs left out), on a clean tree and no principal build, so `/finish` may
  skip its review; never in an `in_place` repo, read at the base. `autofinish-run` allows that verb alone, and
  dispatch gives `round` and `end` to build runs only (TODO.md [second-review]'s D1-B and its landing review).
- `build-review compare` counts a held loop that was reopened once, and keeps a finish's unsorted `S?` findings.
- The build loop's round cap is `build-review cap`: the config key `wharf-runs/build-review-rounds`, 1 to 20, read at
  each round, default 3 (was a fixed 5; D2-B). dispatch's build prompt states the cap it reads.
- `build-review compare [--json]`: per branch, the build loop's rounds and outcomes beside the finish's review lines and
  the review agents' spend, split at the build's end (TODO.md [second-review], `docs/finish-second-review-2026-11-02.md`). dispatch's
  build prompt passes `--phase build` to `review-gate merge`.
- tests: the lanes make stdout and stderr blocking before they print, so a pipe left O_NONBLOCK (CI's, by the claude CLI)
  no longer cuts each lane's printout near 64 KiB; test_queue's stale-retry stand-in fires the other host's write
  when the put enters the outbox, not on the 4th sleep, which a held clone lock moved (runner-interference, 2026-11-02).

- Live limits (live-limits, 2026-11-01): the `limits` file names the run cap, check slots, headroom and the load
  rule for `regatta limit`; `check --slots`, `headroom limits` and `berth --load-key` are their trial reads; `check`
  reads the live layer before the config, as the core's readers do. `dispatch` reads the cap again at each
  judgement (`refresh_cap`): a landing waiting in the queue recounts at the cap of now, never its start's.
- dispatch: a principal tier that runs Fable (principal-architect) takes a login with Fable room (the principal
  tier's S6). The first pick is the plain one; once the fire-time brief read names a Fable tier, auto and bound
  pick again with `--room fable` and refuse when that names no login (no registry, or no `account` tool at all, runs as before). A full
  Fable week, or an unknown Fable room, queues as a full week does. A dry run names the room pick's login.
  `--account bound` scheduled for a Fable tier is refused at once when the primary's cached reading has no Fable
  room (a plan without Fable: no reset lifts it). The `== tier` line names what ran: the login and its Fable room;
  for a named `--account`, its Fable as its cached limits read it ("asked, not what ran" where it has none).
- `wharf apply` starts a claude-code block whose branch is already on origin with its brief — a sent ship's
  pinned branch, or one the block names, whose topic is the block's id — by a plain `dispatch <branch>`, never
  `pickup seed` (send-road-start; the first `helm send --text` ships after the cutover never started on their
  yard, 2026-11-01: pickup refused the topic already open on the sender's branch). Plain, not `--next`: helm
  send commits the blueprint after the seed's brief. The ship's env and the `seed` ledger line as the seed road
  writes them, `seeded_branch` the sent branch, a line a crash cut off judged by dispatch's own mark; a refusal
  that only waits (the cap's words, a queue that does not read) is marked `waited` and spends none of the
  block's starts and keeps one ledger line however long it lasts; a branch there with no brief, or holding
  work past it, is raised to the skipper and never dispatched, no start spent. The lookup and the call fit inside the start's
  400 s, so the yard's tick (at most about 545 s left for wharf) starts it. `WHARF_DISPATCH` and `WHARF_PICKUP` name stand-ins for the suite.
  The block's own `model:` and `effort:` go to dispatch; a brief or a tree that did not read waits a pass, never
  read as absent; a branch this ship dispatched before that a run has since committed on is recorded started, not
  raised; the old road's seeds pickup refused for the open topic spend no start, so a ship they stalled starts.
- The Codex fence covers the temp roots and the other homes (Evolve's packet probe, PR 314's D1-A): `fence_profile()`
  denies each entry of `/Users` and `/home` but HOME, and `/Volumes`, the temp roots and the caller's `TMPDIR` whole by
  their real paths, on every Codex start. A kept path inside a denied root stands (the digest's D1-B), so a file made
  there after the start is denied too; a root holding HOME, the checkout or CWD is walked instead, as git in a linked
  worktree cannot stat a denied ancestor. Codex resolves a link's row, so a link to a kept or system path gets none. `/` is never denied, and a `TMPDIR` that is
  a system folder is left out.
  A bare repo's worktree keeps its common dir, never that dir's parent, and a name past the BMP no longer breaks the
  profile's TOML. A path holding `*`, `?` or `[` is escaped, which Codex reads as a glob (a denied `br[a]ck` was
  readable, on main too); `/Users/Shared` stays open. What the denied temp roots cost a Mac run (the digest's D2-A):
  Node's `realpathSync` through TMPDIR fails, a clang or Swift module cache under `/private/var/folders` may, and a
  tool writing `/private/tmp` directly is refused. The Linux paths are unprobed. Cases: `tests/test_harness.sh`.
  The walk types each entry from its listing and resolves a link by `lstat` and `readlink`, never inside a cloud
  provider's folder (`Library/CloudStorage`, `Library/Mobile Documents`) that holds no kept path: such a link keeps
  main's row by its own path, unless its path to the folder and its text past it name one the run needs (the self-hosted runner's `codex V1` stalled for 90 minutes, 2026-11-02). That text
  is never trusted past a `..` that cancels a name inside a provider's own folder, or one after the climb back out:
  that name may be a link, and the row main writes would go (the other Mac's unpushed round, carried). The suite
  bounds each harness call at a minute (`H_LIMIT`, exit 142); its real-roots case expects a homes root that cannot be
  listed (`/home` under launchd) denied whole.
- `harness`'s research mode (the isolation design's S3): the copy rules (`council_copy_why`, the ~, home-repo,
  other-repo and dot rules) give way to the core's `fence.box_why`, the box a council arm's; the adapter's
  `config_why`, `CODEX_SAFE_KEYS` and `_toml_key` to `managed_why`, which refuses while an `/etc/codex/*.toml` or a
  managed-config key of `com.openai.codex` is set. `--timeout` must be finite; `--deadline` takes the caller's
  clock; the per-council and per-day counts (`research_counts`) read the records by mtime before dispatch's start
  lock; the deadline timer's `ending` is written only while the record has no end. `autofinish-run`'s
  `unattended_caller` is the core's rule. Both headers name the fences F1–F7.
- `harness`'s research mode keeps codex's shell whatever the account holds: the plugin gate and `--text-only`
  are gone. Its proxy withdraws the box's `auth.json` at codex's first request to its vendor (F7), its record's
  `credential` says when and what was on disk at the first command, and `files` names what the turn wrote
  outside the arm's dir, for council's scan.
- `harness`'s research mode starts codex under the core's fence (the council isolation design's S1): the
  seatbelt, a proxy for the turn, the box's scratch CODEX_HOME and an allowlisted environment, its own sandbox
  off (`--dangerously-bypass-approvals-and-sandbox`, which its help reserves for an external sandbox) and every
  feature judged off turned off; refused while a feature on is unjudged, and its shell while the account holds
  a plugin of the owner's. `--text-only` (shell and code mode off too) and `--web` (the proxy opens to the web).
  The permissions profile, its deny roots and the macOS-only probe list are gone with it.
- `harness run --harness codex --mode research` (principal tier S3): one read-only Codex turn over a
  scratch copy, in the foreground with a `--timeout`, under a permissions profile that extends
  `:read-only`, denies ~, the login's own home, every account's home (`/Users`; `/home` and `/root` on
  Linux), `/private/tmp`, macOS's per-user temp folders and `/Volumes` and reads the copy back in (probe 7,
  re-run with `/Users` denied); macOS only, where it was probed. `--ephemeral`, never `--approve-for-me`;
  `--review BASE` runs `codex exec review`. Judged by `--repo` (the contract, the public-repo refusal) and
  by the copy (the confidential rule on both; outside ~, outside the repo and inside no other repo, under a
  0700 run dir the council marked, never a clone); the guarded-source rule on `--repo` and the prompt file
  (`--approved`, the owner's quote for OpenAI, never from an unattended caller); Codex's `config.toml`
  holding only keys known to open nothing (no MCP server, sandbox or approval setting); `--timeout` at most
  a day.
  Unattended (CLAUDE_UNATTENDED or AUTOFINISH_CALLER_UNATTENDED) only with `--timeout` (at most 1800 s),
  `--council RUN:VERB`, at most two Codex runs per council run and twelve a day on the Mac (their counts
  and the cap read from the defaults, bar beside a stand-in codex), and a free slot under `dispatch --cap`,
  the queue's reservations counted, under dispatch's start lock until codex runs; `dispatch-rc`'s cap
  counts a running one (`research_live()`, through `running()`, from the last day's records). A Codex
  run's record now sums `usage` over every `turn.completed` and keeps each `command_execution` it ran; the
  wrapper's deadline thread and its loop write the record under one lock, each with a temp file of its
  own, and a turn that ends as its deadline fires is recorded completed (the landing reviews, 2026-10-28).
- `autofinish-run` never starts a `/finish` on a tip origin's branch has moved past (finish-stale-tip; a run on a
  seed went on though its build sat five commits ahead on origin). An origin gate on both roads, after what no tree
  moves under and before the refusals that read the tip: the branch's warm run is ended, a clean worktree behind
  origin is fast-forwarded, one line, and a person's launch lands that tip and sends it; a dirty one, or a tip apart
  from origin, is refused with the new exit 6, nothing started, where the send used to say "stays on this Mac" and go
  on. Every other caller's gates judged the old tip, so it moves the tree and stops: its next start judges the new
  one, on either road. The commits a fast-forward took in head the run's bundle (the next start's too, after a stop),
  since /finish's own step then finds nothing to take in, with the diff that shows a memo's answers.
  The peer's job, and the send's inline fallback after a peer could not take the run, refuse rather than move the tip
  the sending Mac recorded; so does a re-read once a warm run ended. Origin that cannot be read stays a start, with a
  line, unless a warm run was ended or a push refused first. `cold_prompt` blocks a typed `/finish` on exit 6, and sends a warm session on such a tip to the runner rather
  than ask for a summary commit on it.
- `autofinish-run --by chain` relaunches a landing stopped at `no-landing` on a login's usage limit ("You've
  hit your 5-hour limit · resets …"), as it does a network or sleep stop: `S4_RE` gains the limit's form,
  anchored as before, and only for the windows `account pick` judges (5-hour, weekly; a per-model, credit or
  spend limit stays S5). The relaunch picks its login afresh, a pick no row passes refuses before any session
  and spends none of the tip's two relaunches; a relaunch the peer could not take gives its counted id back
  (`uncount_chain`), so a peer whose own run on the tip had ended (adopt) leaves no relaunch spent
  (queue-followthrough; landings stopped so on 2026-10-31, seven in one Mac's records alone). The bare
  "You've hit your limit", Claude Code's extra-usage-rejected form of any window, stays S5.
- The block rule in `wharf check` (trim S4, 2026-11-02; docs/self-tuning-2026-10-26.md, "Granularity"): a block's
  optional `lines:` key, its expected code lines, shown on its graph line; a warning (never a refusal) for a block past
  1,000 and for two or more work blocks none of which waits on another (by `depends_on`, directly or through a decision). `wharf check <doc.md>` reads a Course doc's Action
  plan: each step's `· lines: <n>`, a warning past 1,000, a step with no size listed and never an error. The window is
  `BLOCK_LINES = (300, 1000)` in `bin/blueprintlib.py`, the pin trim re-reads. Cases: `tests/test_wharf.sh`.
- hail's mailbox road (the charterer design's S2, docs/charterer-2026-11-01.md): `hail REF --host PEER` that no
  ssh reaches writes a row in this Mac's `hail-mailbox.jsonl`; PEER's bell pulls it with `hail mail --pull` over
  its own alias (`--take`, recorded on the sender before any post, then `--settle`), posts it by the socket road
  under its idle and read-back rules, and reads `ended` back for a session gone on PEER. The roads and their
  order follow helm's surfaces.json row `hail.roads`. Cases: `tests/test_hail.sh` (two hosts through a stand-in
  ssh, two logins on one Mac).
- A host's run cap can differ from the default: `wharf-runs/run-cap`, `<host>:<n>`, read by `dispatch` under
  `DISPATCH_MAX_RUNS` and over its default of 3, which stays dispatch's alone (the owner, 2026-10-31: the Linux node
  at 4; 2026-11-01: a Mac at 5 by its own line, which this landing makes live, from 3). The node's 4 was a variable only its user manager held, so a peer's `--slots` over ssh read 3.
  Cases: `tests/test_systemd.sh` (runs on Linux), `tests/test_dispatch.sh`.
- The kick's ssh road can reach a host `wharf-runs/ssh` must not name: `wharf-runs/kick-ssh`, `<host>:<alias>`, read
  by kicklib alone, so a scope's node gets the kick without joining berth's probes, pickup, stalls or `account doctor`
  (docs/node-cap-kick-2026-10-31.md has the reader-by-reader audit). Cases: `tests/test_systemd.sh`, `tests/test_queue.sh`.
- A kick heard on Linux starts the sweep through `systemd-launchctl kickstart`, as on a Mac through launchctl: it no longer
  waits on the unit, and `tests/test_systemd.sh` runs it. kicklib's `<host>:<value>` keys read a value split one word per
  line, and a note after `#` is no text.
- task-shape S2, `--by handed` — the landing side (docs/task-shape-2026-10-29.md, D1-C): `autofinish-run` takes
  `--by handed` (and `peer-start` too) for a done build dispatch hands over; `landing()` judges it by `bin/autofinish`'s
  new `handed_held`, whose slice `HANDED_SLICE` is empty under D1-C (`"exclude"` is D1-A, `"brief"` D1-B), so it
  lands what a typed `/finish` lands, bar a diff or config that will not read, a binary, a `.gitattributes` change,
  the launcher's own gates and a mode that will not read; it reads paths only. Never in `PERSON_BY` or `MERGE_BY`: mode `ask` holds it, `--merge` exits 2, and
  rule M makes it a mode launch, held as one. `CHAIN_KEEPS` keeps it on a chain relaunch; `ladder_stay` keeps it on
  this Mac. dispatch's side is S3.
- Session names (the owner, 2026-11-01): dispatch names a run `build-<topic>`, `design-<topic>` (a brief at an
  architect tier), `probe-<topic>`, or a `--start`'s NAME with its own verb (`finish-<topic>`, else `work-<topic>`),
  never `run-<topic>`; every landing read `run-finish` before. Remote Control is that name plus ` · <machine>`; the
  window keeps `run · <topic> · <repo>`, which dispatch-rc matches. autofinish-run quotes the session name, read by
  dispatch's own call; its NAME to dispatch is unchanged. pickup's `<repo>: <topic>` names stay whole.
- The Engine room's S2 (docs/fleet-page-2026-11-01.md): `dispatch-queue hosts put|get` on `refs/regatta/hosts`, the
  queue ref's lease and tries with `REF` a `Fleet` parameter; a put rewrites its own host's row only, and only when it
  changed or its copy is 9 min old; the sweep's sample puts it whatever it says (`--refresh`). Every claim starts lighthouse's `hosts sample --put` detached, at most once in
  30 s, and the sweep after its claims whatever the gap (`wharf-runs/hosts-sample` off: never; the suites' fixture sets it).
  A run's record gains `login`, the label `account pick` gave it, the default login's included (`config_dir` is
  written only for another login), so the row names every run's login; the harness's Claude adapter reads it as `account`. `queue_live.sh` refuses the hosts ref too.
- task-shape S1, the ledger reads a landing (docs/task-shape-2026-10-29.md): `autofinish-run` writes a
  finisher-rotation row for every finish run, `arm` null when none was drawn (the model and effort dispatch ran),
  counted apart by `rotation`; the record and the row gain `pushed` (the sha the run's own push sent, read from
  the transcript and checked against origin at the end), `base` and `base_tip`. `rotation --settle` settles a
  `no-landing` row to `launched (settled)` only on nine conditions against the PR (a case each); a row from
  before S1 never settles; condition 9 also counts a peer Mac's run by its `autofinished` line and compares repos
  by real path. A push that found origin "Everything up-to-date" still records `pushed` (the worktree at origin's
  head); an arm-less row records the finish skill's effort. `gate_of` reads step 1 as G1r only when the review is
  the stop it names, else G1, and the gate words as words with their forms: "checkpoint" is no check, "alive" no
  live system, while "deployment", "unmerged", "automerge", "redeploy" and "deadlocked" still read. A later run
  that never started is no later run (condition 9).
- A Linux host's run log no longer prints the sleep lines as failures (linux-power-noise, 2026-11-01): off macOS
  `powerlib.listen` says `power: no sleep notice off macOS (a node that never sleeps needs none)` and returns None,
  where it printed IOKit's `AttributeError: … undefined symbol: IORegisterForSystemPower`; `hold_awake` asks the OS
  before `which`, so another tool named `caffeinate` (Ubuntu's `caffeine` package lists one) is never run, and says
  `caffeinate: not used off macOS`; dispatch's `-p` road runs caffeinate on Darwin only. The macOS road and its lines
  are unchanged. The OS question is `sys.platform` starting with `darwin`, case-blind; `DISPATCH_POWER_OS` stands in
  for it in `powerlib.on_macos()`, `hold_awake` and, for `$OSTYPE`, dispatch's `-p` road (which has no case of its
  own). `power_start`'s loader survives a powerlib that will not load (any exception, one line). Cases:
  `tests/test_queue.sh` (S10(c)), on the stand-in on either OS: a Mac runs the Linux road, Linux CI the macOS road. The record, with the three
  one-shot jobs still under the retired label: `docs/linux-power-noise-2026-11-01.md`.
- The dispatch host's run cap is 3, from 6, the same as every other Mac (the owner, 2026-10-31: "drop dispatch to 3
  actually, the default"). `dispatch --cap` still answers it for wharf and helm, and `--slots` for berth, harness and ops.
- A named node's clone unit links the modules' skills and agents into every login dir (the default `.claude` and
  each `.claude-*` beside it), one link per entry into the core its home file names, on every start of the unit: the first scope
  node had none, so every dispatched `/finish` there ended "Unknown command: /finish" and the review gate found no
  reviewer agents (2026-10-31). A `.claude-*` dir counts only with a `.claude.json`; its missing `skills/` or `agents/`
  becomes a link to the default dir's, as `account add` makes it, and one that is a link already is left alone, as is
  any entry already there bar a dangling link into a core's modules, which is removed (and linked again where a module
  still has the name). A home file naming no core says so in the unit's log. A named node's printed hands say to run
  `yard-node-clone` after a `claude login` made later. Cases: `tests/node.sh`.
- The queue's rank holds on every claim road (queue-rank, 2026-10-31): a live run's own `--next` (a re-dispatch of
  a busy branch, `replaced`) is no longer claimed past an entry ranked ahead of it that found no room. Claimed, it
  was reserved `waiting` and took its run's slot the moment that run parked, ahead of landings queued for hours;
  now it waits like any entry, and the slot goes to the best one. An entry ahead that is itself own (a landing
  whose build run still has a record) now stops the entries behind it too, and so does an `--after` entry the room
  filter sets aside on a full host once its predecessor has landed (judged only when a live run's own `--next` is
  behind it; one still waiting on its predecessor
  stops nothing); judged landed, it takes the locked count like any entry, and its stop names it in `no_room`. Cases: `tests/test_rank.sh`, one per
  road (enqueue --claim, claim, claim --event-at, sweep, poll), and the label a claim through dispatch builds.
- dispatch-queue S12, pins only where required (the owner, 2026-10-31: "making dispatches drop host pin, unless it's
  required"): `dispatch --on HOST|here` is a preference with a queue home — the entry's `prefer`; the preferred host
  claims it first, and any eligible host with room once `PREFER_GRACE` (one sweep) has passed since its put, or at
  once when the preferred host's claim found no room (it marks the entry `prefer_off`, once) or it refused it at fire
  time. `dispatch --pin HOST|here` keeps the hard pin, for a run only that host can do; `--on` with `--pin` is
  refused. An unattended run's `--next` prefers its host instead of pinning it: `running_on` holds the step there
  while the run lives, which is all `after()` needs; a put that replaces a live entry keeps its own pin, or the
  run's own typed `--pin` (`pin_kind`). A
  named login (`--account LABEL`) stays pinned, and an entry pinned before S12 is honoured. One-shots carry
  `DISPATCH_HOST_PREFER` or `DISPATCH_HOST_PIN`; `--queue` and `--status` say `prefers HOST`.
  `dispatch-queue enqueue --prefer HOST`. The run's end pins the next step to its host only when that worktree
  holds what the step needs (commits origin lacks, uncommitted work, pending answers: `held_here`; the sweep's free of a
  dead run's branch alike, and a put preferring this host, so helm's stall retry keeps `--on`), and restarts
  the grace (`freed_at`); a `--pin` run's `--next` keeps the pin; a put beside a live run with no entry is held
  by `running_on`; a preferred host that will not take an entry for its own state releases it; a release kicks
  the peers. The harness adapter's `--on`, `/later`'s named host and a blueprint block's named `host:` pass
  `--pin`; a held pin outlives a re-dispatch and each sweep of its host judges it again.
- An attended dispatch reaches the fleet queue unpinned unless a host or a login is typed (the owner, 2026-10-31:
  "all dispatches go to a shared queue unless there is a strong reason to pin to a specific host"): the login label
  `--next` inherits (`account which`) rides on a queue entry only when this host pins or prefers the entry
  already (an unattended run's `--next`, a typed `--on here` or `--pin here`; the label keeps such a preference a pin, as on main), since enqueue pins any named label to its host, or when the primary
  row may not run the repo (`account limits --all --repo`'s `denied`: a deny list, a scope's login, a tenant's repos;
  a registry that cannot tell, torn, absent or with no primary, counts as may not), which keeps main's pin: another
  host's auto pick there may have no row it may run. On a host whose registry has no primary row (the yard node's)
  the label and its pin stay. Dropped, the fired
  run's pick is `auto`; the one-shot a refusing queue falls back to keeps the label. A typed `--account LABEL` still
  pins, `bound` and `auto` ride as before, and an unattended chain's `--next` is unchanged. A plain dispatch never
  inherited the login. Cases: `tests/test_dispatch.sh` ("an inherited login pins nothing").
- A requeued run goes back to the queue at `force`, whatever its rank was (the owner, 2026-10-30: "we want to get them
  as soon as possible, so they don't block other work"): the verb's `requeue` op (`force`) sets the entry's priority and
  its `--priority` arg, while the sweep's D8-B op keeps the rank (force as high), and a run with no entry gets its put at force (`entry_of_record`). Force's own rules apply at the
  claim (one slot over the cap, a second force entry first in line, the force floor); an unattended caller's own
  `--priority force` stays refused. Cases: `tests/test_dispatch.sh` (S10), `tests/test_priority.sh`.
- confidential-reach S6's seventh review (the landing's, 2026-10-31): dispatch fetches a branch it has not seen into
  its own remote ref and judges that, never `FETCH_HEAD` (two dispatches at once judged each other's tip); every
  launch drops `DISPATCH_SPAWN_HELD`; the queue's claim drops a host-local entry whose branch this host has not got,
  `--origin` or not, rather than hand it back hourly.
- build-review (the owner, 2026-10-30: "Review inside the build"): dispatch's build prompt has every run loop
  review, fix and check in its own session before its last line: merge `origin/<main>` in once (a merge, never a rebase:
  the branch is on origin and the checkpoint push never forces), run the reviewers `/finish` step 1 runs as
  `review-gate plan --base origin/<main>` names them (a prose-only diff skips them, as `/finish` does), fix each real
  S1, S2 and WRONG, run `check <worktree>`, and repeat until a round finds nothing real and the check is green, at
  most 5 rounds; then mark its steps done. A capped or held loop ends on the WAITING line, never the hand-over line,
  in every mode. The new `bin/build-review` keeps the record (`<git dir>/claude/build-review.json`, per session: each
  round's tip, reviewers, found, fixed, left, check), refuses a sixth round (exit 3) and logs the ended loop to
  `build-review.jsonl` beside review-gate.jsonl (project and branch keys), for the later decision on `/finish`'s
  second review (docs/task-shape-2026-10-29.md phase 2, TODO.md [second-review]). A brief's `Review: finish only` line opts its run
  out. `/finish` keeps its own review. On `autofinish_exclude`. Cases: test_dispatch (the loop's text, the opt-out),
  test_build_review (the record, a dead run's rounds, the cap, a clean end borne out, a held one reopened, the log).
- force_mark (the fourth landing review, 2026-10-31): VS Code's `<ide_*>` blocks are cut as not the owner's words,
  a dash before force is the flag named, a determiner beyond the/a, a compound noun ("task force", "in force") or
  code (`force=True`, `force.py`) is talk, and dispatch-queue's refusal and checkpoint's deny no longer grant
  the mark when pasted back.
- confidential-reach S6's sixth landing review (2026-10-31): dispatch refuses for now a branch whose fetch fails
  because origin does not answer, and reads the tip again on the fire path (`spawn_tip`, `spawn_verdict`); a node
  session that dispatches a reviewed spawn is not made its skipper; a torn registry's `--origin` refusal says the
  waiting words; the spawn re-arm uses `dateat`. harness refuses for now a named branch this host has not got.
  The queue's `route()` refuses a caller in two scopes for an open repo; `--kick` and `--requeue --why` judge the
  caller by the core's resolver and `caller_dirs` (`caller_scopes`; `toplevel` and `confidential_scope` gone).
  pickup's `seed --from` refuses a session in more than one scope, and reads the gate's refusal only on a
  `dispatch:` line, before any other reading of dispatch's text, with the `--origin` retry line.
  The loop's later passes: a spawn asked from inside a scope gets no skipper, an inherited one included (a
  node's own run keeps its own); a held `--origin` marker rides into the queue as given; route's final
  refusals say "refused for good"; a `_spawn` entry whose branch this host has not got is dropped with a card;
  wharf judges an Orca block's own branch (refused for now when origin has it and this host has not).
- confidential-reach S6's fifth landing review, on the owner's accident standard (2026-10-30): every ordinary
  road asks the gate. `pickup next` and `pickup open --note` ask `confined_refusal` first, before anything is
  written; `wharf apply`'s Orca block asks the spawn gate; the queue's `route()` refuses a caller in two
  scopes for a repo of one, and a typed `enqueue` reads its session's folder; a fired one-shot's first final
  refusal writes `FAILED: refused for good`; dispatch fetches a branch it has not seen whatever its
  `--origin`; harness judges the worktree's own HEAD, refuses when its core did not import (a peer's stdin
  copy still judges nothing), and a refusal a wait fixes says the cap's waiting words. `topic_of` is the
  core's `branch_topic`. The forges (a brief at another date, an edited blueprint, an empty commit's message)
  are rows 46-48 of the border inventory, for S6b.
- The S8 review's second pass: `kick-listen install` and `remove` refuse a host whose `kick-stream` names a shared
  listener (use `--shared`); `dispatch --roads` never prints `<host>:none` for this host; the watchdog moves a refused
  plist out of LaunchAgents; `REGATTA_UNATTENDED` joins the refusal marks; the mid-pass flush survives a torn ref;
  the hold-back never reads the cached view; `program()` keeps only a completed `rc-hosts --launcher` answer; the receiver kickstarts the previous label prefix's sweep while a label move drains.
- dispatch-queue S8, the kick roads (docs/dispatch-queue-kick-2026-10-25.md; `bin/kicklib.py`): a host that enqueues
  a fleet entry it does not take kicks every eligible peer, in parallel and detached, over the first road
  `wharf-runs/kick-roads` names for it (`sheep`: a press on its spacesheep stream; `orca`: one terminal on its serve,
  `; exit`, waited for and closed; `ssh`: its alias, the core from its own `home` file), else what exists (orca where
  `orca-pairs` pairs this way, ssh where `wharf-runs/ssh` has the alias). The payload is `{kick, from, full}`, host
  names only; each verdict goes to `claude-weekly/kicks.jsonl`. The kick is off where no `kick-roads` file is.
  `dispatch --kick QID` by hand, refused for a node-local entry and from a confidential checkout (and on a torn
  registry). The receiver, `dispatch --claim --full HOSTS --from HOST` (the sheep button: `--claim --from-stream`,
  which parses SS_STREAM_DATA), notes the kick and kickstarts the host's own queue-sweep job; the sweep holds back
  3 s per higher-ranked berth of unknown room, 9 s at most, then claims. `dispatch-rc kick-listen install|remove|status
  [--shared DIR]`: the listener's button, one bounded proving run, the CLI's own `--service` in its own
  SPACESHEEP_CONFIG_DIR (refused unattended; exit 3 names the owner's key step); the sweep's watchdog boots out a
  listener its log shows refused. `dispatch --roads` prints the lines what exists gives. Carried from the S2a review:
  `hash-object --no-filters` (7.5), the sweep claims past a busy clone lock (7.3), rc-hosts asked once per process
  (7.9), `poll_tend` reads no ref when nothing can change (8), the deny list names `--kick` and says its rules are
  habit guards (11), `reached()` stated (12), the git-count label (7.10).
  The landing review's fix round: the hold-back fetches once and counts only berths the entry lets take it; a
  kick heard mid-sweep gets one more hold and claim; the Orca road reads the receiver's exit code and closes with
  `--tab`; kick threads run to their roads' own bounds; `kick-roads` reads a value split one word per line, a
  note after `#` or `(`, a host's first line (the core's check alike), and `--roads` prints notes on `#` lines;
  the confidential fence (`confidential_scope`, so `route()` too) walks every scope; the watchdog counts refused
  starts since the listener last listened and moves the plist aside, and an install starts a fresh log;
  `kick-listen` writes refuse every unattended mark, and a run's deny list names them; a refusal counts as full
  for its hour only; the core's listener row is a note off macOS.
- Every node guest gets sessionpipe (the owner, 2026-10-30: "keep sessionpipe installed, and update the machine
  builders"): `sessionpipe-install` puts Node v22.23.4 (checked against a committed sha256) and sessionpipe 0.5.0
  into `/usr/local` at first boot, and a named node's clone unit installs sessionpipe's hooks with no backfill and
  gates them at once with keel's `sheep gate` (a failed install or gate takes them out again). With no key, no sink
  is written: the node's sessions reach spacesheep once the owner puts `SPACESHEEP_SESSIONS_KEY` in the config dir's
  `regatta/.env` and runs `sheep gate` again, now one of the hands `yard-node` names after a launch or an apply.
- A named node's clone unit writes the core's `home` file, best effort (TODO.md [node-pair] (b)): from a clone the clones list
  carried that holds the core whole, else the marketplace clone `known_marketplaces.json` records; a home that names
  a core is kept, and a node with no core still finishes rather than retrying every minute.
- dispatch-queue S7's Linux half: `bin/systemd-launchctl`, launchctl's verbs over systemd's user manager, is the
  default launcher off macOS for dispatch, dispatch-queue and the core's `regatta check` (a RunAtLoad plist is a
  transient unit, run with `--expand-environment=no`, an interval or calendar plist a unit pair with an enabled
  timer, `Persistent=true` on a calendar one; the plist stays the job's definition, so every reader of it is
  unchanged, and Darwin runs launchctl as before). Its `manager` verb asks whether a user manager answers here. `dispatch-queue jobs`
  installs the sweep as a user timer there. dispatch reads the host name (`local_host`), dates (`dateat`,
  `epochof`) and caffeinate portably; dispatch-rc's watcher holds no caffeinate where there is none. The fleet
  fence on every host: a fleet entry for a confidential scope's repo is never claimed, a torn registry claims
  nothing from the fleet, and the new optional key `wharf-runs/queue-repos` narrows what a host claims
  (`<key> pinned`: only entries pinned to it; an unreadable file claims nothing). Each run is denied Read, Edit
  and Bash on every path `scope_paths()` names for each confidential repo cloned beside it (checkouts, worktrees,
  transcripts, each login dir's auto-memory), and, when the registry does not read or the fence cannot be drawn,
  every other checkout in the projects folder bar the run's own and its tools', at every level. New suite `tests/test_systemd.sh`
  (on LINUX_OK).
- `rc-hosts` reads an optional `wharf-runs/rc-hosts` key, the Macs that run Remote Control hosts (names, lower-case
  compared; absent: every Mac, as before). A Mac it leaves out wants no host and holds none, so the existing converge
  road retires each host once empty, a busy one waiting for its last session; `--check` says the key keeps hosts off
  (not "missing"), and `--agents` shows a host plist unwanted only for this as `--` pending while the hourly reaper is
  scheduled (a FAIL without it).
- `check`'s scope moves to `bin/check_scope.py`, unchanged, so `.circleci/share.sh scope` (the Linux PR check's
  trigger, docs/circleci-oauth-2026-10-30.md) asks the same rules the Macs' check uses.
- `force_mark` takes any wording that asks for force (the owner, 2026-10-30): "use the force", or force or forcing
  as a word ("help force anything", "force it through"). No mark: a refusing word within six words either side, punctuation
  ignored ("no force, high is enough", "Force? No.", "Don't, under any circumstances, force it"), a flag or rank named (`--force`, `--priority force`), a
  description ("forced to rebase", "brute force"), a word inside another, and git's or the OS's force verbs with
  any spacing (force push, force-delete, force restart, force-with-lease…). dispatch-queue's refusal says so.
  The third review: a force verb as a prefix (force-pushed, force quits), the feature's own nouns (the force mark,
  floor, rank, force-ok), a question ("why did you force it?"), a contraction without its apostrophe ("dont force it"),
  "rather than"/"instead of" force, any spelling of `--priority`, and a refusal just before any mention vetoes the
  whole message. checkpoint's deny says any wording.
- `pickup seed --beside`'s wording has its case (routed comments S5, TODO.md [routed-s4] (e)): no "behind origin" for a seed off a
  branch's tip, and a blueprint already on that branch is said to be on it.
- dispatch-queue S10, the requeue (docs/dispatch-queue-requeue-2026-10-25.md): `dispatch --requeue TOPIC|--all
  [--why] [--dry-run]` hands this Mac's busy runs back to the queue with their work saved — each op in the outbox
  first, every run ended at once (`requeued …` its reason, which the fire path, `finish()` and the sweep pass by),
  its turn's files committed through checkpoint's path, a `## Continue from here` section on its brief (its commits,
  its WIP files, its last reply quoted, a `transcript:` pointer) committed as `Requeue: <topic> from <host>`,
  pushed, and the entry queued again once origin holds that tip, else owed in the outbox, whose replay pushes the
  branch first. Refused unattended, and offline by hand (exit 3, nothing ended); warm, waiting, pinned-here,
  confidential and `--start` runs named and left (a warm one by hand gets its normal idle end). The watcher
  registers for the sleep notice (`bin/powerlib.py`): at `kIOMessageSystemWillSleep` the first watcher to take the
  host's lock runs `--requeue --all --why lid`, holding the sleep up to 20 s. The sweep reads a silent host's
  branch tip: its own `Requeue:` commit, newer than the claim, queues the entry again (D8-B). `wharf-runs/queue-mode`
  `writes` gives a sleeping host a home for its own writes; no host claims in a DarkWake. `pickup transcript
  BRANCH` fetches the cut run's log from the local archive, then the origin host's over ssh. Cases:
  `tests/test_dispatch.sh`, `tests/test_queue.sh`, `tests/test_pickup.sh`.

- dispatch hands a run the marked hand-over and queue lines (⏳); the autofinish, pickup and move skills state
  theirs with ✅ (🛑 for move's wait).
- dispatch-queue S9, after-landed and landings in the queue (docs/dispatch-queue-2026-10-25.md, the owner's "add
  after-landed"): `dispatch BRANCH --after BRANCH2` (repeatable, on `--next` too, and a seed brief's `After:` line)
  waits in the queue until `bin/landed.py` proves BRANCH2 on origin/<main> — by its content at some main commit,
  `bin/pr merge`'s record, or GitHub's merged PR, kept in the repo's `claude/after-landed.json`, with every vacuous
  proof refused (no net change, a tip on main with no fork recorded before, a gone ref) — and the fired run
  merges origin/main first (a merge, never a rebase). A predecessor archived or deleted unlanded, or waited on
  past 48 h, files one card naming both branches; the entry holds. With no queue home, `--after` runs only once
  landed. A landing (`dispatch --start`'s /finish) with no room waits in `queue-local/_land` for this Mac's first
  free slot, ranked above every build but force by its kind, its prompt and merge rights never in the entry;
  `autofinish-run` reports it `queued`. Cases: `tests/test_after.sh`.

- `pickup seed --beside` no longer warns that local main is behind origin (its base is the branch's tip), and a
  blueprint already on the base names that branch, not main (routed comments S3's fourth pass, fixed in S4).

- dispatch-queue S5, eligibility (docs/dispatch-queue-2026-10-25.md): `wharf-runs/features` (`<host>:<name>,<name>`),
  `dispatch --needs a,b` and a seed brief's `needs:` line (`pickup seed` passes it on). A host claims an entry only
  if the pin, the scope's `berths` and the repo's clone `hosts` (berth's own filters), and its feature line
  allow it, all in `dispatch-queue`'s one `eligibility()`, which `claimable()` calls; a need no host that may
  take the repo meets is `enqueue` exit 3 (dispatch: exit 2, the waiting words) and never queued, and the
  sweep cards an entry no host's config lets claim (`queue-unclaimed`, each host's reason). With a queue home
  berth's load pick retires for a run now (the queue places it); berth keeps its filters and peer probe for
  `--status` and for a one-shot. Cases: `tests/test_queue.sh`, `test_dispatch.sh`, `test_pickup.sh`.
- A label move (label-move, 2026-10-30): `wharf-runs/label-prefix-previous` names the prefix the jobs had
  before; every reader of `wharf-runs/label-prefix` takes its jobs as ours while they drain. `dispatch`'s
  `jobs()` finds a branch's job under it (`--cancel`, a reschedule, yolo's "a next step is scheduled") and
  hands it to the queue (`--prefix-previous`), whose `jobs` drops that prefix's `queue-sweep` and `queue-poll`
  once the new sweep loads, never while that job runs (launchd asked: python does not read `XPC_SERVICE_NAME` reliably); `dispatch-rc` counts a tidier under it
  as installed (tidy-soon) and `refresh-tidy` relabels it once idle; `rc-hosts` relabels each host under it
  to the new prefix, and the reaper (a plain run and `--reap`'s converge; `--check` and `--reap --dry-run`
  say it), ending a host's sessions as the owner accepted, and reports the count; `--agents` reads its jobs
  as ours. New jobs take the new prefix only. `wharf-runs/launcher-id` sets claude-host's codesign
  identifier (default `<label-prefix>-host`, as before), so a move leaves the build's stamp and its grants
  until the next signing. The run cap counts run records, never labels: a run under the old prefix counts
  as before. clock reads its own `clock-labels` globs (list both prefixes while the old jobs drain).
  The relabel notes each session it ends as a planned close, leaves a host this run is a session of for the
  hourly `--reap`, moves no untrusted host, counts only the hosts that loaded, and drops the old reaper (and
  the old tidier and its tidy-soon) only once the new one is loaded and the old one is not running;
  `--restart NAME` relabels NAME first, and `--agents --fix` never reloads a job under the previous prefix;
  `dispatch-queue jobs` that drops the old poll tends the new one at once.
- "manager" is "skipper" in wharf-runs' words and names (helm-vocabulary H2, 2026-10-29): dispatch's
  `skipper_env`, `skipper_chain`, `skipper_plist` and its `skipper`/`sk*` variables, the prompt's "your skipper",
  dispatch-rc's "failed: ended on … with skipper … live" and its status line, hail's `standing_skipper` call,
  "the tick" for "the chain manager's tick" in autofinish-run. Env names and run-record keys keep theirs.
- dispatch-queue S4, priorities and the force (docs/dispatch-queue-2026-10-25.md, D2-A and D3-A): a `force`
  entry is claimed one slot over the host's cap (at most one run ever above it; a second force entry waits
  first in line) and on headroom's force floor, `headroom check --floor 5` (avail 5 %, swap and rate kept);
  dispatch's fire path counts against the same cap (`dispatch-queue cap`). An unattended caller never
  raises: `--priority force` is refused, `high` passes only when its own run's record is high, and a `--next`
  with no `--priority` inherits its run's rank (force as high) — the record whose claude is an ancestor of
  the dispatch (`dispatch-queue caller-prio`), never a session id; no DISPATCH_LABEL exception (a fired job carries no CLAUDE_UNATTENDED), and the
  unattended refusal runs in dispatch's own bash before any queue verb. An attended session's `--priority force` needs the force mark, which
  the new UserPromptSubmit hook `hooks/force_mark.py` writes when the owner's typed message says "use the
  force" (a quoted, pasted, framed or subagent prompt never does) and dispatch spends on use; outside any
  session the flag is the owner's typing. The hook is to be wired by one line in the overlay's `bootstrap.sh --hooks` (TODO.md [queue-s4]).
- One reader of "does the queue hold this branch", `bin/queue_holds.py`, for autofinish, helm's stalls and
  sextant's soundings (one `list --all --json` each; soundings asked `has` per entry); `list --json` names the
  stores that did not read (`bad_stores`), and a torn store holds only the branches routed to it.
- From S3's reviews: a waiter from another host is live by its `put_at`, never a claim's `event_at`; the sweep
  refreshes `by_seen` each sweep; a fire-time requeue (`enqueue --refused`) is guarded, and a live
  session's queued step is kept ("queued again: … waits in the queue already"); `--if-room`'s refusal of a
  claimed entry is an `if-room-skip` line, not a `queue-failed` card; `watch` follows its step re-put while
  queued whatever its `queued_at`; a `--next`'s watch read from the last fetch is "could not tell"; a typed
  `--on auto` beside `--wait`/`--replace` with a queue home is dropped, not refused; an unattended `--next`'s
  one-shot fallback keeps its host pin. Cases: `tests/test_priority.sh`.

- `autofinish-run` says what dispatch did, not "started" before it knows (autofinish-outcome, night-landings finding 1):
  after the detach it reads the run's dispatch log — `started: …` only once the `== claude … session …` header is
  there and names this run's session, `not started: <FAILED text>` when it refused and the waiter recorded the end
  (never-started at `refused`, the lock given back, the cap's waiting words added for a room refusal), and
  `not confirmed after N s: …` on stdout past `AUTOFINISH_VERDICT_S` (120 s, less what the caller's own wait leaves).
  The peer road reads the same from the peer's job by peer-sync. Exit 5 refused; started and not confirmed exit 0,
  so cold_prompt still blocks a second /finish and dispatch still leaves the slot to the landing.
- `pickup seed --beside BRANCH`, routed comments S3's base off a branch's tip, was `--from BRANCH` until
  confidential-reach S5 took `--from SCOPE`; the two refuse together (scope-pass reviews the brief alone, never
  the commits a base off another branch would carry out). Routed S3's fix round 3.
- `dispatch` refuses the unreviewed (confidential-reach S6): a spawn — an `--origin`, a branch carrying
  `docs/handoff/*.review`, or a caller's directory in a confidential scope the repo is not in — exits 2, in
  its own words (never the cap's waiting words), unless its seed's review vouches for the brief: before
  any write, and again on the tree the run launches. A branch's review supplies its origin, so a `--next`
  or a re-dispatch of a spawn (helm's included) carries it unasked. The run is not confined: it starts
  with no inward `--settings`, for the outward fence's D5 was answered A (the rules file, the sandbox and
  the fence), not E (the seeded run sandboxed inward, which would cost it the ssh its own `dispatch
  --next` pushes over). A torn registry refuses whatever may be a spawn. dispatch-queue's claim judges a
  spawn again on the claiming host (`claim_refusal`) and hands a failing entry back `refused`; an entry
  asked from inside a node for an open repo is `confined` too, a routing flag (node-local) and no more.
- S6's landing review (2026-10-28): a caller inside a confidential scope — by the core's `scope_resolver`,
  so one in an unregistered repo a confidential glob takes counts — is refused unless the newest brief
  dispatch hands the run is the reviewed one, and refused any `--note` or `--start` prompt; an open
  caller is judged by the seed commit's own brief, so a spawned run's same-day `--next`, a re-dispatch and
  the lander's `--start` go on after the run writes its next brief over the reviewed path. A refusal no wait
  fixes fails a queued entry (dropped, with a `queue-failed` card) rather than hand it back for an hourly
  retry; one this host cannot judge yet (a torn registry, a marker its registry lacks, a branch not
  fetched) is handed back. dispatch-queue's `claim_refusal` judges every entry with an `--origin` or a
  `.review` whatever its stored `confined` (entries from before S6), every entry of a node's own queue
  (its `--note` too), and a `_spawn` entry left with neither; `route()` reads scopes through the same
  resolver. One registry read per judgement (the origin's scope comes back with the verdict). The
  `dispatch` header's torn-registry line says what a torn registry refuses and what it lets go on.
- S6's fourth landing review (2026-10-30): a fired one-shot the spawn check cannot judge yet, which the queue
  cannot take back either (its `route()` refuses a torn registry too), is re-armed ten minutes on under a new
  label (`spawn_rearm`: its flags and `DISPATCH_ORIGIN` kept, `DISPATCH_SPAWN_HELD` counted, at most six),
  said `rescheduled`, never FAILED; a final refusal says "refused for good" (helm counts it a spent retry), a
  temporary one the cap's waiting words; `--dry-run` fetches nothing; a typed caller becomes a run's skipper
  only once the spawn gate passed. dispatch-queue's `has_review` reads the run's own topic's review (the
  core's rule), an unknown marker on a `local=` store's entry drops it once, a bad `repos` type is refused at
  enqueue, and a claim never stays claimed on a crash of the check. pickup opens no tab or window on a
  spawn-gate refusal, reads `branch_origin` by the topic rule, and judges a plain `seed` or `brief` caller as
  dispatch does (its session's folder, a confidential glob). harness asks the gate before an Orca worker, a
  Codex run, an Orca retry and a resume's next turn (`spawn_refusal`); claude-code runs go by dispatch's own.
- S6's third landing review (2026-10-29): dispatch judges a claimed job of a node's queue (`local=<scope>:…`)
  as asked from inside that scope, at both judgements, never launchd's `/`; the caller is inside a scope by
  the shell's folder or its session's own (`CLAUDE_CODE_SESSION_ID`'s record, so a node session's `cd <open
  repo> && dispatch …` stays inside), and that folder becomes `DISPATCH_ORIGIN` for the queue and a
  one-shot's plist. A refusal this host cannot judge yet says `queued again` without a `FAILED` beside it
  (`spawn_back`), and a fired one-shot's is handed back through the queue rather than its plist booted out;
  the refusal's words say whether dispatching again helps. dispatch-queue's `route()` reads the caller
  first — a caller in one scope for another scope's repo is refused, a repo in two scopes queues in the
  caller's — and the repo by its checkout, refusing a split; the claim's final drop checks its remove,
  catches a store that does not answer, and cards the entry as the claim holds it. `pickup seed --from
  … --note` is refused at its arguments (a case; seed takes no `--note`).
- S3's third landing review (docs/dispatch-queue-s3-review-2026-10-28.md): a `--next` put back in the queue at
  its start says queued and the closing line, never `started`; only a login refused for a limit that resets
  (the week, the 5-hour window, a cooldown, a lock) stays in the queue at fire time — extra usage on, same login
  as, limits unknown fail plainly, and the walk too when no row would reset; `--replace` refuses every
  unattended caller (`CLAUDE_UNATTENDED`, `AUTOFINISH_CALLER_UNATTENDED`), a `DISPATCH_LABEL` no exemption; a
  caller is handed off on the run's `== started:` line (printed past every refusal), never its header;
  `--wait`/`--replace` with no `--on` keep the run in this Mac's queue past the default host; a `--next`'s entry
  watch that crashes is "could not tell" (exit 2, not handed off); the busy refusal names `--replace` to an
  attended caller only; an outbox put refused at its replay files a `queue-dropped` card; the session registry
  is scanned once per process; autofinish's `queue_hold` ignores the branch's own `running` entry.
- The queue's caller contract (S3 of docs/dispatch-queue-2026-10-25.md; inert until `wharf-runs/queue-repo`
  is set): a queued step is exit 0 and one closing line for a direct run and a `--next` alike
  (`<the pending prefix>queued <branch> (<priority>); the next step waits for a run to end; the skipper
  finishes it`), the caller's own branch handed off (`common.handed_off`, as `--on` does); a branch
  claimed here already is exit 0 too. `--wait REASON` names the waiter in the entry and prints
  `dispatch --watch <entry>`; `dispatch --watch QID [--for MIN]` (dispatch-queue's `watch`) blocks,
  printing each state, 0 at running, 3 gone, 1 past `--for` (2 a refusal), and never writes. `--replace` takes a
  claimed, waiting or running entry (queued behind it, pinned to its host) or another live session's
  queued one, which a dispatch alone now refuses. A one-shot (`--at`) enters the queue at its fire
  time, aged from WHEN. A fire-time refusal the queue keeps says `queued again: <why>` in place of the
  FAILED line; a named `--account` past its limits at fire time is one of them (it was failed and its
  entry removed). A `--next` claimed here with no run header by `DISPATCH_NEXT_WAIT` is confirmed by its
  entry (waiting, running, or held by the queue), never NOT STARTED while the queue holds it. The
  header's Limits and headroom's line name the 2026-10-08 "refused, not queued" rule superseded.
- Readers read the queue first: autofinish holds a branch whose step is an entry, whatever its last reply
  said (`queue_hold`, session or none; one `list --all --json` per sweep); pickup never opens a tab for a step the queue
  holds, and says `queued as <entry>`; wharf's `runs_busy` counts the queue's reservations; `/later`
  schedules `--at reset --priority low`.
- S3's landing review fixes (docs/dispatch-queue-s3-review-2026-10-28.md): a named `--account` past its limits
  at fire time takes the hour's skip here though pinned here (`--skip-hour`), so the host no longer re-claims it
  every pass; autofinish asks the queue of every branch about to start, and holds on any answer but 0 and 3;
  pickup stops on dispatch's "the queue does not read"; `registry_dirs` reads every Orca profile's `sessions/`,
  so `--replace`'s live-session refusal sees them; a typed `--on`'s one-shot carries `DISPATCH_HOST_PIN` and enters
  the queue pinned; `--replace` refuses an unattended caller (dispatch and `enqueue`); `watch` asks `ls-remote`
  and fetches only when the ref moved; the "not queued" line says the real exit; keel's skill and `/later` say
  the queue applies only where `wharf-runs/queue-repo` is set.
- S3's second landing review fixes (the same doc, its second review): a queued run carries `--model`/`--effort`
  only when given, so a claimed job's brief decides its tier; another live session's queued step is refused inside
  the put's CAS round (`apply_op`'s guard), so racing enqueues keep its waiter; `--replace` keeps the put's own
  pin (a typed `--on here`, a host-local `--account`); a waiter put from another host is live by that host's sweep
  (`by_seen`) or for three sweeps, never for good; a one-shot meets the depth, physical and `--if-room` refusals
  before it enters the queue, so they file no queue card; a crashed `refused` or fire-time `enqueue` is FAILED,
  never "queued again" or a run beside the put; the caller's own branch claimed here is handed off once its run's
  header shows; `watch` follows the entry it first read and exits 1 past `--for` (2 a refusal); autofinish reads
  the queue once per sweep (`list --all --json`); `--wait`/`--replace` are refused with `--at` or `--on HOST` and
  said ignored with no queue home; the host pin is `DISPATCH_HOST_PIN`, apart from a bound run's `DISPATCH_PIN`.
- `pickup seed --from`, the landing re-review (2026-10-27): the target judged against one read of the registry,
  an unregistered repo a confidential glob takes, a tenancy file written but unreadable, and a repo dispatch
  does not take are refused before any write; a plain `seed` or `brief` out of a confidential scope is refused
  (it goes by `--from`); every start path reads the origin back from the branch's `.review` and opens no tab
  for one. `dispatch --origin` takes a name only when it is a confidential scope here, refuses a newline,
  and a fired job it refuses removes its own plist.
- `pickup seed TOPIC --from SCOPE --repo PATH --file BRIEF` (confidential-reach S5): the one write out of a
  confidential scope. Refused unless the cwd is in SCOPE, SCOPE is confidential and --repo names an open
  repo (in no confidential scope, not the vault, no tenant's); then aurora's `scope-pass check --judge`
  reviews the brief, the branch name and the Seeded-By line before any write, and the seed commit
  carries `docs/handoff/<date>-<topic>.review` (the brief's sha256, both verdicts, site, provider, model,
  cost, time). Nothing pushed names the scope: Seeded-By and the `.review`'s `origin` carry the core's
  `scope_marker()`, `confidential:<8 hex>`, and a brief or topic naming the scope is refused before the
  bundle is built (the landing review). The run starts by `dispatch --next --origin <marker>`, never a
  tab. A seed's brief is its `.md` alone, so `show` never names the `.review`.
- `dispatch --origin SCOPE|MARKER`: the confidential scope a seed came out of, carried as given to the
  dispatch host and a scheduled job (escaped into the plist); a marker is read back by this host's
  registry and refused when no confidential scope has it or the registry is torn; the run's record keeps
  the name as `origin` and the marker as `origin_mark`; refused given twice, with `--start` and under
  WEEKLY_RUN. Through the queue (dispatch-queue S1, the rebase's review): an entry given `--origin` routes
  node-local to `queue-local/_spawn/` as a `.review` seed does, never the fleet ref; it carries the marker
  alone, never the name it was given (`FLAGS` takes `--origin` only as `confidential:<8 hex>`); a claimed
  job refused on its origin hands the entry back (`refused`) rather than leaving it claimed with no job. The
  origin read judges the tear and the scopes from one `read_registry()` (the core's `confidential_scopes`
  and `scope_of_marker` take `reg=`), and the record keeps `origin_mark` for a name given too.
  WEEKLY_RUN. Through the queue (dispatch-queue S1) the entry carries the marker alone, never the name it
  was given: `FLAGS` takes `--origin` only as `confidential:<8 hex>`, since an entry is pushed to the home.
- The suites delete under HOME through `rm_own` (the core's entry, 2026-10-27).
- `orca-host`: a named yard node's folder carries its Orca pairing, so no overlay table holds a row per node.
  `wharf-runs/nodes/<name>/orca-pair` lists the hosts whose Orca holds the node's guest (`<name>-agent`, the
  hostname yard-node renders) as an environment; `pair`, `check` and `--on` take it beside `orca-pairs`, and
  `--on` reaches the node by the folder's own `ssh`, never `wharf-runs/ssh`, whose every reader would reach it.
  `check` faults a node peer `wharf-runs/ssh` names, or an `orca-pairs` or `finish-on` row (autofinish-run's landing
  peer); `ssh_alias` stays `wharf-runs/ssh` only, so clock never dials a node. A node folder or key that does not read
  (a link whose target moved included), an `orca-pair` line that is no bare host, or two folders giving one peer is
  an error naming it (node pairs, 2026-10-28).
- `pickup seed --beside`: a branch gone from origin that this machine saw there (a tracking ref still here, or
  a local branch whose upstream reads `[gone]`: landed and deleted, most likely) refuses rather than seeding
  off the stale tip (S3's second landing review).

- `pickup seed --beside`: a fetch of the branch that fails (bar the branch missing from origin) refuses,
  "could not fetch … run it again", rather than seeding off a stale tracking ref (S3's landing review).
- `pickup seed --beside <branch>` (routed comments S3): the seed bases on that branch's tip — fetched, the
  local one when ahead, refused when the two diverged — names it in a `Seeded-From:` trailer and writes the
  repo's carries pointer; such a seed is still listed as one.
- `check`: a run that holds its slot but has not yet dropped its queue ticket no longer also counts as
  ahead, which made a third check wait with three slots for three on a slow runner Mac; the slot's pid
  is written right after its start (ci-fleet follow-ups, 2026-10-27).
- The queue's S2, first half (docs/dispatch-queue-2026-10-25.md): what starts a queued entry with nobody
  retrying. A run's watcher (`dispatch-rc`) runs `dispatch --claim` when its run turns parked (its slot then free),
  once each parked stretch, never for a yolo or dnd run (its end hands the slot to its landing); an orphan's end
  claims too. The `queue-sweep` job (`dispatch --sweep` every 10 min) on every Mac with a queue home, installed by
  `dispatch-queue jobs` as each run starts and at each enqueue, removed with the home; `regatta check` says the
  home and fails a Mac without the sweep. The pending poll (`dispatch --poll`, every 60 s) loaded only on a Mac
  no kick road reaches (`wharf-runs/kick-roads`), with room, while the ref holds an entry it may yet take, and
  booted out otherwise; each pass is one `ls-remote` and claims only when the ref moved or an entry turned
  claimable. G3's `event_at`: the claim stamps when the slot freed (`--event-at`, or the last end here), and the
  run's `started` line in `queue.jsonl` carries it with `wait_s`. Carried from S1's reviews: a reservation is
  spent once its job's plist is gone (and a stale job gives it back at once, `dispatch-queue unreserve`); wharf's
  `runs_busy` counts reservations; a queue job's plist carries no year; a put that lost the lease thrice says so
  and is flushed once more; an inherited mode is no raise, and the raise refusal has the cap's waiting words;
  `Fleet.read` and `write` use one git process for all entries; fewer python starts in `qreserved` and
  `queue_dispatch`. The `helm/logbook-repo` fallback stays off until the queue is switched on. Cases:
  `tests/test_queue.sh`.
- The S2 finish review's fixes: the inherited-mode exemption reads the caller's run record, never its
  `DISPATCH_MODE`; a reservation whose claimer still runs is never spent; a slow `launchctl print` is "could not
  tell", never a reload; a raced load keeps its plist, and `job_out` boots out a job with none.
- `tests/queue_live.sh <queue repo url>`: the queue's live case, run by hand against a real home on a scratch
  `refs/regatta/*` ref, `dispatch-queue`'s write path re-done in shell (a hook-less bare clone, an orphan commit
  by `commit-tree`, `push --force-with-lease`). It proves the home takes and serves the ref, a
  stale lease loses (one after the other and racing), and the ref never grows, then deletes the ref. It is not
  part of `check.sh`, because it writes a live repo.
- `dispatch-queue`, and `dispatch` through it (S1 of docs/dispatch-queue-2026-10-25.md): once a queue home is
  configured (`wharf-runs/queue-repo`, set on purpose: no `helm/logbook-repo` fallback until S2), a run now on this Mac and a `--next` are
  enqueued on `refs/regatta/queue` and claimed by compare-and-swap (an orphan commit pushed
  `--force-with-lease`), then started at once by a `RunAtLoad` job (`--from-queue`, its load-to-start
  seconds logged); a full host leaves the entry queued. A fired run refused by the cap, memory or the account
  pick goes back into the queue with the refusing host noted, which skips it an hour. One entry per branch;
  a live run's `--next` is pinned to its host and survives that run's end; a branch live on one host is
  refused on another. A claim reserves its slot until its record exists (`--slots` and the cap count it). A
  write the home refuses waits in the outbox; a claim past its 15-minute lease is the claimer's to return,
  other hosts only card it (`queue-silent`). A confidential scope's runs, and a seed carrying a `.review`,
  queue node-local (`queue-local/<scope>/`); a torn registry refuses the enqueue. `--priority
  low|normal|high|force` rides in the entry and the record (an unattended caller cannot raise it);
  `dispatch --queue [--all] [--json]`, `--sweep`, `--status` rows, `--cancel` of a queued entry. Readers'
  rule: `dispatch-queue has` exits 4 on an unreadable queue, counted as an entry (yolo's launch gate reads
  it). `dispatch-rc unfinished`. No home: nothing changes.
  Its landing review's fix round (docs/dispatch-queue-s1-review-2026-10-26.md): a claim counts only once the
  home took it; the fired job checks the entry is still its claim (`dispatch-queue mine`), so a plist left by a
  reboot never reruns a step; enqueue refuses an unattended raise itself, and a run's denied list names
  `dispatch-queue enqueue` and `claim`; one commit per write (a nonce) and one reservation file per claim; room
  counted per candidate; a reservation spent once its run's record exists; the node-local store writes its
  claims; a key held by another branch is never replaced; a re-dispatch on the branch's host replaces its entry;
  `--cancel` there clears a live entry no run is behind; an entry naming a login is pinned to its host; a
  `--next` replaces the branch's pending one-shot; a one-shot refused at fire time queues by its caller's cwd
  (`DISPATCH_ORIGIN`); what only the queue refuses falls back to the one-shot (exit 1). `dispatch-rc live` and
  `unfinished` match a run's repo by its real path too, so the cap and after() see a run whatever spelling named it.
  Its second landing review's fix round (docs/dispatch-queue-s1-review-2-2026-10-26.md): every step of a write is
  checked and an empty commit never pushed (it was git's delete refspec), a tree that does not list is torn, never
  empty; fetches into the cache clone hold its lock (two at once read as the home being down) and a push moves the
  local ref; offline, the fired job's check accepts its own put and claim still in the outbox, so the offline claim
  runs; a dead claim here (no job, run or reservation) is replaced by a re-dispatch, `--cancel` sends the outbox
  first, a refusal keeps a live one-shot's mark, a reused pid or a live watcher is read as dispatch-rc reads it; a
  queue that does not read refuses `dispatch` (exit 2) rather than scheduling a one-shot; an unattended enqueue
  carries its chain depth and a `DISPATCH_LABEL` counts only for a running job; a run's end claims; a stale job's
  `failed` cards nothing and a card's reason comes from the job's own log bytes; a full host's pass logs one
  `no-room` line; "claimed here" has its own message; a run's denied list names `dispatch-queue sweep`.
  Its third landing review's fix round (docs/dispatch-queue-s1-review-3-2026-10-27.md): a gated flag given twice
  is refused and every mode on the line judged; no unattended caller is exempt by its `DISPATCH_LABEL`; one slot
  accounting (`held()`, the ref doc's Slots), counted under dispatch's start lock: a waiting `--next` keeps its
  reservation, counted once its predecessor's slot is free, and a pinned entry's refusal skips no hour on its
  only host; a home that refuses this host's push sends the run to the one-shot (exit 1), never "queued"; any
  crash exits 5, read by dispatch as "could not tell"; a `mine` that could not read hands the claim back;
  `--cancel` boots a claimed or waiting entry's job out; a torn store fails only its own part; git under
  `LC_ALL=C`; the clone's lock bounded and an offline home remembered per process; a scope's queue has one
  name; the landing peer is autofinish-run's `peer_of()`; a typed `--on here` pins; a one-shot refuses when
  its branch runs on another host through the queue; the claim at a run's end waits for its landing, and a
  `--start`'s end claims.
  Its fourth landing review (docs/dispatch-queue-s1-review-4-2026-10-27.md), fixed at `/finish`: the claim
  counts parked runs past `DISPATCH_MAX_PARKED` as the fire path does (`dispatch-rc counted()`, one function);
  a live run's `--next` is reserved as waiting from its claim; `enqueue --refused` of an entry pinned here
  skips no hour; a disarmed host never claims a yolo or dnd entry, landing peer or not; a `--next` the queue
  cannot take meets the cap and memory before its one-shot; a never-started retry that cannot relock ends
  its entry; `has` answers 4 for any torn scope store; a landed push waits a second, not 75, for the lock.
- dispatch gives a typed skipper with no plan page one at its first run (peer-manager-relay S1, D1-A): its
  `skipper_page` asks helm's `helm page` for the ship's space once every refusal has run (a refused dispatch
  publishes nothing) and carries it as `DISPATCH_PLAN_SPACE`, so the
  run record's `plan_space`, the relay's Talk road and keel's listen reminder have it, on the peer Mac with
  `--on` too. A skipper with a page reuses it; a run passing its skipper on, or a dry run, publishes nothing.
  A refusal (helm's publish budget, no Talk on the account) still starts the run, as before, and says so in
  one line. On 2026-10-26 a build-box run parked 3 h for a laptop skipper with no page.
- Principal tiers (principal tier S5, docs/principal-tier-2026-10-26.md): blueprintlib's TIERS gains
  `principal-architect` and `principal-worker`, with TIER_RUN (fable xhigh, opus xhigh): a block naming the tier
  alone runs at it (`run_of`), one naming a lower effort or another model is refused, and its key and its
  section's Tier: line must agree. `dispatch` reads the brief's Tier: line (early, and again at fire time, which
  decides) and runs a principal tier at its model and effort; a given --model or --effort wins for its half, and
  a job's plist or a peer's command carries only the flags given. From the landing review: a given flag below the
  tier is refused (`--effort max` allowed), a Tier: line is read case-blind and one that says principal unclearly
  refuses, each read starts from the given-or-default pair (a stale early read never outlives the fire-time one),
  WEEKLY_RUN writes opus/high into its job so a principal brief refuses there, a list or map `tier:` is a problem
  line again, and a claude-code block naming a principal tier's model or effort is refused (never shown and dropped).
- `yard-node` gains named nodes and a cloud twin (host-power S6, the Hostinger half). `--node NAME` reads
  `wharf-runs/nodes/<NAME>/*`; its render adds a payload (`node/agent.payload.yaml`): a user unit that clones
  the node's repos once `gh` is signed in, and adds the marketplace. A scope node clones its scope's repos and
  its `carry` list, and its walk knows its scope's login alone; a carry entry or a login in another confidential
  scope is refused, a shared node takes none, and a torn registry refuses the render. The node with no
  `--node` renders byte for byte as before. `render agent --node NAME --post-install` wraps the render in
  `node/post-install.sh` (a NoCloud seed, cloud-init over it, the provider's network left alone; at most 48 KB,
  its instance-id stable per content). `yard-node cloud plan|apply|show --node NAME` drives the new
  `tofu/hostinger/` module (provider 0.1.23, its lock file for four platforms): the token is read in-process
  from the secrets file and reaches tofu only, the state sits at `<config>/wharf-runs/tofu/<NAME>/` with 0600
  files, `apply` refuses under `CLAUDE_UNATTENDED`, without `--yes` (after printing plan, term, data center,
  template and price) and with its state outside a vault's `_secrets`; `show` writes the address. The VPS has
  `prevent_destroy` (destroy cancels the subscription) and ignores plan, template and script after create
  (an upgrade is made in place in the provider's panel). `tests/node.sh` N8–N12.
  Checked against a live account (2026-10-27): the default plan is `hostingercom-vps-kvm4-usd-2y` (a term is
  `-1m`, `-1y` or `-2y`; the guessed `-24m` was refused at plan), `order()` reads a `-Ny` term as months, the
  token is the file's last `HOSTINGER_API_TOKEN` line, as `source` reads it (the first was a note, answered
  401), and a wrong plan lists the account's VPS plans only, not its 2,000 catalogue ids.

- `rc-hosts --tcc-survey` counts a job Orca started (orca-launcher S7): a not-allowed privacy request whose
  responsible process is Orca while a child of it asks is listed as `via Orca: <accessing path>` beside the
  versioned-claude rows (Orca's own requests, the quiet services and allowed ones are not), so the Drive
  requests that stopped tonight's session name their accessor. dispatch-rc's screen capture reads a
  never-busy run's window with `hardcopy -h` (a plain `hardcopy` of a detached screen holding claude's UI wrote an
  empty file on the build Mac), takes the window's screen as it goes (`DISPATCH_SNAP_EVERY`, 60 s) so a window
  that closes before the end still leaves its last screen, and says why a read failed instead of
  `(no screen contents)`. A capture is read once two polls agree and renamed onto `<record>.screen.txt` only when it read, so a
  failed read keeps the last good file; a claude that ends before it is busy logs its last screen too. The survey
  takes the `requesting` process as the asker when a line has no `accessing` one, and counts none that names no
  asker. `clock canary check` says when Orca's run history did not read (`Orca not read (its run history: …)`),
  so helm's stall road closes no run-only failure on that pass.
- `rc-hosts`: a confidential scope's Remote Control host runs on its own login (confidential-reach
  S10). A repo of a `"confidential": true` scope gets a host only when its entry says `"rc": {…}` and
  the scope's `login` has a home of its own on this Mac; its plist then sets that login's
  `CLAUDE_CONFIG_DIR` (none for the default dir, where it would move `.claude.json`). Otherwise the
  host is held and `held  <name>: <why>` says why: no `rc` object, no login, a login the account
  registry lacks, one with no home here, or an Orca-held one (`via: orca`, until a launchd host is
  known to keep its sign-in). `"rc": false` still wins. `--check` FAILs a host whose plist names
  another login than its wanted one, and a held confidential host still loaded; a plain run leaves a
  running wrong-login host for `--restart`. A session's record is read from every login dir, so a
  host on another login has sessions the reaper and `--restart` can see. Its workspace trust is read
  from that login's own `.claude.json`, and a registry the core reads as torn (a `scopes` that is no
  object) stops every run before a host is written. Of two records for one pid, the newest is read: a
  dead session's leftover under a reused pid no longer hides a busy one from the reaper.
- `pickup seeds` lists a routed seed again: a doc its `Routed-By:` trailer names counts as the seed's when
  its diff is the `Routed:` line alone (`branches.seed_paths_ok`; routed comments S2's landing review).
- `pickup seed` and `pickup brief` route the paged docs a brief names (routed comments S2): each gets its
  `Routed:` line from keel's `routed line` in the seed's or brief's own commit, before any dispatch,
  with a `Routed-By:` trailer, and the brief ends with the run's own check (`keel routed check`) when it
  fits the caps. A seed runs keel's gate first and is refused while a thread on the page is unreflected,
  or when the gate cannot run; a brief is never gated. `brief --unroute` takes the line out (the
  lookout's released start). `PICKUP_KEEL` names keel (empty: none, the seed as before with a note).
  `seed --routing <thread…>` passes the threads the seed routes past the gate, and `--dry-run` (seed and
  brief) has keel log nothing (S2's finish review, findings 6 and 7).

- The per-login canary (S6 of docs/orca-launcher-2026-10-24.md, G3: no run handed to a login whose interactive
  start reaches no first turn). `bin/canary-probe` runs `dispatch main --probe --model haiku --account L --force
  --on here` for each enabled claude login set up on this Mac, one at a time, and waits for the beat; one
  retry after 10 min (none when dispatch refused to schedule it), then a FAIL line and exit 3; each run beats
  `probe` itself, the job's liveness. `dispatch --probe` with a login writes `clock canary
  start probe --login L` before its session starts, and its watcher beats `probe@L` (every 1440 min) when the
  session answered (a real reply, an API error that reached the API, or a usage-limit stop, flagged or not; a rejected login or an unflagged
  `<synthetic>` stand-in is no first turn, nor a turn the watcher's sign-out road reads as signed out, whatever
  its error kind, on the idle end; where claude exits by itself, the API-error kinds alone: TODO.md [orca-s6-canary] (z)):
  `dispatch-rc`'s `probe_verdict`; a probe that never starts leaves a start with no beat. A probe is never forced
  past paid overage, attended or not.
  `clock canary start PATH [--login L]` writes that start file; `canary check` (and `clock check`) judges
  the job's `probe` beat on any Mac that holds one, without an automation behind it (window: 24 h 30 min),
  notes a login's `probe@L` beat past that window (the job may have stopped probing it), and fails a start
  older than 15 min with no beat from after it. lighthouse's `account pick` reads the same two
  files and skips such a login. `install.sh --schedule-probe [--dry-run]` writes and loads the daily job
  `dev.regatta.canary-probe` (04:30, `WHARF_RUNS_PROBE_TIME`) on a Mac that runs unattended work (`--check`
  reports it on a Mac only: off one it asks no scheduler), and `--remove-probe` takes it and its beats away; `clock`'s default script jobs list its label (an overlay's
  `clock-scripts` replaces them: add it there).
- `clock canary beat|check` and the hourly canary (S5 of docs/orca-launcher-2026-10-24.md): the system
  finds a start path that stopped working before the owner does. `canary beat PATH [--login L] [--every
  MIN]` rewrites one beat file per PATH[@login] in a `canary/` folder of the weekly-log dir
  (`CLOCK_CANARY_DIR` names another; `CLOCK_LOG_DIR` does not move it): {at, path, login, host, via, fired, every} for the newest beat and
  `last`, the newest of each via. A beat under `clock fire`'s one-shot, whose plist names its fire in
  `CLOCK_FIRED` (for a `canary beat` alone: other jobs' children would inherit it), is via `launchd`;
  any other is via `session`. The canary automation's precheck is seam
  P's, `CLOCK fire canary --precheck -- CLOCK canary beat PATH`, so a scheduled run walks the road
  aurora's does and launchd's one-shot beats; a manual "Run now" beats at its session's first turn.
  `canary check` (and `clock check`, which carries the same lines) fails a beat older than its window
  (the cadence it declared, 60 min, plus the hourly grace; counted from this Mac's last wake when it woke
  since, so a laptop asleep is a note), one from the future, an unreadable or malformed file (a NaN,
  Infinity or overflowing time included), an enabled canary automation with no beat once it has run for
  over a window or is that overdue, the newest scheduled run whose fire the fire log lacks or whose
  one-shot never beat under that fire's name, and the newest session run with no session beat since it
  began, past the window, until a Run now reaches its first turn. A disabled canary's runs are not judged either. A beat no enabled canary automation on
  this Mac beats (a hand-run one, a disabled canary's) is a note while that Orca is read. `schedule`
  takes the canary line on `--trigger hourly` only, never `--launchd`, and asks the clock both the
  fire's and `canary beat`'s dry run; `rc-hosts --agents` reads the line as one that starts no claude,
  and names a canary beating through another checkout's clock OUTSIDE. The hourly automation is
  installed after this lands (`docs/orca-launcher-s5-2026-10-25.md`).

- `cold_prompt` hands a typed `/finish` to the runner with `--by typed --merge` on the laptop
  (`common.LAPTOP`), on the cold road and in the warm road's runner line: the owner's typed word is the
  yes there, and a run `autofinish-run` sends to the peer now carries it into that Mac's `/finish`
  (the night-landings digest's D3-A, 2026-10-25). On any other Mac no `--merge`. `peer-start` also
  refuses `--merge` beside `--unattended-caller`. Seam: `COLD_PROMPT_HOST`.
- `autofinish-run`'s day-named logs take `AUTOFINISH_DAY` when set (`log_day()`), and
  `test_autofinish_run.sh` pins it: five day-log cases failed when a CI run crossed local midnight (2026-10-26 00:00 PDT).
  `cold_prompt.sh` resets the run's inputs by pattern (`CLAUDE_UNATTENDED`, the background switch,
  every `DISPATCH_*`).
- `test_wharf.sh` gives git an identity of its own (`GIT_CONFIG_GLOBAL`, a made-up address) after
  moving HOME: its pinned-doc block committed without one, which only a Mac's hostname supplied
  (twin-ci-4, 2026-10-25; the suite is macOS-only on the twin, so the twin never saw it).
- `clock`'s seam P (S3 of docs/orca-launcher-2026-10-24.md, picked by its S1 findings): an automation's
  precheck fires its job and exits non-zero, so a scheduled run starts no claude in Orca, whose app holds
  no Drive grant. `clock fire NAME --precheck [--due] -- ARGV…` is that precheck: `--due` runs the job's
  own `weekly-run JOB CWD --due` first (exit 3 is "not due", anything else fires), then the fire, the
  outcome on stdout's first line, exit 1 (4 when nothing fired). Every fire appends a JSON line to
  `fire.log` in the log dir. `check` fails an automation whose precheck does not fire the job its
  launcher line names, through the line's own clock, and reads this Mac's last skipped run against
  `fire.log` (a manual run, which skips the precheck, is a note). `schedule` refuses the same, prints
  the precheck to give, and asks the clock the precheck names for that form's dry run, so a primary
  checkout older than this change cannot be wired in (every run would skip with nothing fired).
  `rc-hosts --agents` notes which automations start a claude in Orca, and counts a precheck firing
  through another checkout's clock OUTSIDE, as a line's is.

- `autofinish-run` sends a landing to the Mac's peer (`wharf-runs/finish-on`, else `orca-pairs`; ssh by
  `wharf-runs/ssh`), as `dispatch` sends a seeded run; `--on here` keeps it, and so does anything its
  `/finish` needs from this Mac (a caller's OAuth token, uncommitted files, a held or moded landing, a
  peer that cannot be reached), each said in one line. The peer starts it from a one-shot LaunchAgent
  (`peer-start`), this Mac's waiter asks it for the end (`peer-sync`) and writes it here as a run of its
  own would, and the laptop's approval travels with the run (`--from`, step 11.4). The second landing
  review's sixteen findings are in (2026-10-24): a chain relaunch is sent and judged where its stop
  happened; a peer's refusal for a run of its own on the tip records that run here, where it used to be
  re-sent every sweep; a silent peer is counted from the first unanswered ask, not from the start, so a
  Mac waking offline after a night buries nothing; the sweep refreshes this Mac's lock while the peer
  answers, and asks a hanging peer once a pass; a job starting late refuses at half the write-off time;
  ticket writes take a lock. Cases in `test_autofinish_run.sh` (its "Where" cases). The third landing
  review (2026-10-25): a sent chain is judged on the peer only by a stop its own run made there, never
  by one it refused or that died; a run passed over for a peer found down this pass counts as asked;
  `dead()` takes `apply`, and bin/autofinish's verdicts and `--dry-run` call it read-only (no ssh, no
  write). A `--by brief` launch stays on this Mac. The fourth (2026-10-25): `peer-start` refuses `--from`
  and `--merge` under `SKIPPER_SCOPE` as well, and `--run-session` is judged as a sent run only in the
  peer's job (`AUTOFINISH_JOB`); an unended run on the peer refuses the fast-forward of its tree, and
  the job's markers stay out of the `/finish` session's env.

- `cold_prompt` hands every typed `/finish` to a fresh run (costs S7, 2026-10-24), not only a cold or
  Fable one. Cold or Fable, as before: the hook starts the runner and blocks the prompt. Warm, on any
  other model: the prompt passes with a context line asking the session to write and commit the
  branch's commit summary, then run the same runner command itself; a refusal leaves the `/finish`
  to run there, and `/finish --here` always does. Why: a warm `/finish` re-reads the whole build
  context on every turn of the skill (docs/host-power-costs-2026-10-24.md). Its cases moved here
  from the overlay's `hooks/test_hooks.sh`, as `tests/cold_prompt.sh`. From the landing review: a
  `<synthetic>` or all-zero entry is no call; a tip the last fresh run started on stays in the session
  (the summary commit would dodge the runner's same-tip refusal); a model the price table lacks is
  named as written. `dispatch --account LABEL --force` past paid overage is refused under
  CLAUDE_UNATTENDED: that `--force` is a person's yes to money.
- The finisher rotation (S2 of docs/bench-continuous-2026-10-24.md; the owner's builders D1: A,
  2026-10-24). While the private value `wharf-runs/finisher-rotation` says `until YYYY-MM-DD` and the
  day has not passed, `autofinish-run` draws each finisher by a fair coin: Opus 5.5 or Sonnet 5.5, both
  at `medium`, by full model id. The one key is the switch and its end. A repo that is confidential in
  any of its scopes, in no scope, or behind a registry that does not read or walk keeps today's
  finisher and writes no row. Each run that drew an arm leaves one row in the log dir's
  `finisher-rotation.jsonl`: host, coin, arm, the models the transcript returned (a session that never
  answered in its arm's model is `voided: fallback`, one that returned none `voided: no-reply`),
  outcome, gate, PR and cost. `autofinish-run rotation [--json] [--settle]` reads the rows back, with
  each host's share, forced coins counted apart; `--settle` reads the commits within 48 h of a launch
  that touch its files, once origin/main has moved past the 48 h. The key reads in one line or as
  bootstrap.sh writes it, a word per line; set but off, the start line says `arm=off` and why. The
  suite's environment reset unsets DISPATCH_*, RUN_SEED_*, SKIPPER_*, HELM_* and AUTOFINISH_* by
  pattern. 42 cases.

- `cold_prompt`, `pickup` and the harness adapter read a transcript's last call through the core's `hooks/transcript.py` (needs a core that has it); the adapter reads a peer session's model from it.
- dispatch records `no launch — autofinish-run exit N` when the launcher refuses, instead of leaving
  `started`, so helm shows the hand-over (2026-10-25, finish review).
- A yolo or dnd run hands its landing to dispatch by one line (2026-10-25). The two prompts end the
  run, once its work is committed, on the core's `HANDOVER_LINE` (`<owner>, THIS SESSION IS WAITING FOR
  SOMETHING — dispatch's launch (autofinish-run)`), and `yolo_launch` launches on the core's `handed`
  kind: that line, or the two free forms the stuck runs wrote. A WAITING FOR SOMETHING line naming
  something else first still waits. Why: two yolo runs on 2026-10-24 ended naming dispatch's launch,
  dispatch read that as a wait, and neither landed until found by hand.
- The yolo launch's review fixes (2026-10-25, docs/yolo-launch-review-2026-10-25.md). Every outcome
  of `yolo_launch` goes into the run record as `launch`, which helm's card reads (D1). A dnd rc run ends
  10 minutes idle, as a yolo one does, and either ends at once on the hand-over line (D2). The launch
  gate failing (a crash) is a reason not to launch; it used to pass every gate (D3). The prompts no
  longer tell a yolo or dnd run to ask about landing. A yolo run hands over only when keel yolo stopped
  at nothing, and a dnd step with a next one scheduled ends on WAITING FOR SOMETHING naming that step
  (D4). The gate's transcript reader skips Claude Code's `<synthetic>` entries. `autofinish`'s sweep
  vetoes a hand-over while its session is live, as it does a pending line.
- One home for the claude-host launcher rule (2026-10-25): `bin/launcherlib.py` holds it (ask
  `rc-hosts --launcher <prog>`; an executable file means `[claude-host, prog, …argv]`, a non-zero or
  empty answer, a path that is no executable or no answer in 30 s means bare). `rc-hosts`' `through`,
  `clock`'s plist writer and helm's skipper runner each wrote it; they load it now (helm through the
  core's tool lookup). `rc-hosts --launcher claude` also exits 1 when the claude binary claude-host starts is missing
  or not executable: claude-host always starts that file, and its spawn failure reached only the screen.
- `clock check` (and `schedule`) judges a scope pass's host: `weekly-run aurora --scope S` on a host
  that is neither the scope's yard nor, with no yard, the one `aurora/host` names is a FAIL, as
  weekly-run would skip it every night. A peer's yardless pass is that Mac's own check's to judge.
- `check` is scoped and remembers (2026-10-23). A module's suite runs only when the checkout changed
  that module, or one it uses (its plugin.json `dependencies`, or a module its code names by path),
  since the fork from origin/main; every other command runs each time, and the whole line runs on a
  change outside modules/ that is not Markdown, docs/ or .github/, on no change at all, or with
  `--full`. Each suite left out is a `SKIP <command> — <why>` summary line, not counted in DONE. A
  script that passed is remembered per tree (`$CHECK_LOGS/passed/<tree>`, a day; `--fresh` runs it
  again, CHECK_PASS_TTL=0 turns the memory off) and a later run of the same tree reports it `PASSED
  <when> <command>`, counted as passed. Why: a full check took 58–80 min on the laptop and every
  landing ran it three or four times (docs/check-load-2026-10-23.md); CI still runs the whole line on
  the pull request, and the merge waits for it (the run on a push to main is skipped where the
  repository variable `CI_SKIP_MAIN_PUSH` says so; a nightly run on main remains). The dispatch run
  prompt names `check` for the project's check, as /finish does. After the landing review: a record
  carries the mode and HEAD, a rename counts on both sides, a change to a module's tests or prose
  runs its own suite alone, the core's suite runs on any module change, and what is remembered is
  said before any slot is taken; a skill or an agent file counts as behaviour, a module's other
  Markdown as its own.
- `bin/check`'s `script_of()` expands a `~/` path, or one led by the HOME variable, and skips a leading
  `NAME=value`; such a path, like a `/` one, is outside the branch: unattended, the command
  (`python3 ~/…/regatta check`) is run and counted when the file exists on the Mac, and fails with
  `rc=127 … this Mac has no …` when not, as the attended run would — before, it was looked up inside
  the worktree, always ABSENT, and the run still ended `DONE n/n` (B14b's prerequisites, 2026-10-24).
  `--only` matches its `~/` spelling too. Effect beyond regatta: the vault's check line
  (`~/…/bootstrap.sh --check`) now really runs on an unattended landing, where it was skipped.
  test_check's four cases.

- A host session rc-hosts closes (`--reap`, a broken host's restart, `--end`, `--restart`) is no
  longer logged as a bare fault: rc-hosts writes a note into the host's log first, and the new
  SessionEnd hook `close_reason.py` makes the session's own last line the reason, which the host
  quotes as "Session failed: …" (2026-10-24).
- The dispatch host's run cap is 6, from 10: 8 first (the owner, 2026-10-23), then 6 (2026-10-25: "it's
  too slow" at 8; runs already going finish, the cap only refuses new ones). At 10 the build Mac sat at load
  110–130 for hours (uptime that evening) beside its CI runner, and every check there took twice its
  quiet time. `dispatch --cap` prints this Mac's cap, and `bin/wharf` and helm's `stalls_tick.py` ask it
  instead of carrying their own copy, which went stale at every change (test_dispatch checks that neither
  holds a number). The 2026-10-23 evening the build Mac got a second CI runner instance for this
  repo, installed by hand with ci-provider's recipe (a verb for a second instance is owed): the one
  runner was the queue every landing waited in.
- `clock`, `yard-node`, `node/` and their suites are scrubbed, ready to list when they are (the
  shareable run, 2026-10-23). `clock`'s
  `clock-scripts` defaults to the modules' own script jobs (`dev.regatta.autofinish`, `.helm.ask-poll`,
  `.plumb.crew-report`), so a Mac with no overlay no longer fails check on its own upkeep; a peer's
  `launchctl` honours `CLOCK_LAUNCHCTL`, and the suite's fixture is `buildbox`.
- The yes at the brief after its landing review (autofinish-exclude, 2026-10-24): `brief_held` holds a
  binary, an unreadable or empty diff and `.github/workflows/`; the brief is used up when its run ends; a
  full name off the `claude/<host>/<date>-<topic>` shape, or whose topic a worktree carries, is refused,
  and in a session the typed `/autofinish` must name it; `runner_by` starts `override` only while the
  worktree's marker reads, else `brief`. A chain relaunch stays a brief or ship launch and keeps its hold.

- The second landing review of skipper-modes-followups-2 (2026-10-24): `dispatch --mode` replaces a
  `helm mode --branch` entry once its job is scheduled (`yield_branch_entry`), never drops it before a
  refusal; `read_mode` keeps the fallbacks for a helmlib without `fire_mode` or `torn_read`; a torn read
  writes no `DISPATCH_MODE` (the hint branches that never fired are gone); `yolo_launch` judges a taken doc
  by autofinish's `mode_asks`, the run's own seed aside. autofinish-run's `landing()` holds a mode it cannot
  read. `wharf apply` judges a blueprint's mode refusal and the tear from one read (`bp_mode_judge`).
- An unattended `/finish` is allowed one rule per tool the finish skill names in the regatta main
  checkout (`FINISH_TOOLS`), and dispatch denies `regatta pr ready` and `regatta pr merge` beside
  `bin/pr` and `libexec/pr` (B14b, 2026-10-23). rc-hosts finds `claude-host.c` in the overlay's
  `bin/`; blueprint specs made under the overlay's `bin/check` are no drift.
- A finished run is ended though it reads `shell` or sits in another login's registry (S13 of the crosstalk
  design, from S8's joint test: trial B's run finished at 04:23 and stayed `running (rc)` for 5 h). Its
  record said `last_status: no record`: the run was on an Orca login, whose `sessions/` is Orca's own dir,
  not a link to the default config dir's, and `dispatch-rc` read only that one. Now `dispatch` records the
  run's `config_dir` and `dispatch-rc` reads a record from it first, then the default dir's, then every login's
  (the core's `login_dirs`), each by pid with the session id checked; the nudge posts through that registry,
  and `sessions_live` reads them all. And a `shell` session whose only open background tasks are listeners
  (`sessionpipe wait`, `spacesheep talk listen`; read from its transcript: a `run_in_background` tool use,
  or a call moved to the background at its timeout, with no `<task-notification>` for it) reads `idle`;
  another shell, a background agent, `ask listen` (a relayed run waits on its answer), a chained command, a
  task that ended after the status was set, or no open task found keeps it busy. Cases in `test_dispatch.sh`.
- The on-main reads (skipper-resilience S9, 2026-10-23): wharf never rebuilds work already on main. Before a
  worker block starts, and before a retry of one, after one `git fetch origin <main>` a pass, `Ship.on_main`
  reads cheapest first: (1) done_when's `file` or `marker` on `origin/<main>` (`git cat-file -e`, then the
  blob; `check` and `memo_answered` need a worktree and are skipped); (2) a merged PR whose head is the
  block's branch (`common.api` on the closed pulls of that head, `merged_at` set; `PLAN_NO_GH` skips it);
  (3) every file the block's branch changed identical on main (`branches.prove`, the proof `bin/pr` carries
  a branch by; not for a branch never written to, nor while its worktree holds uncommitted work). A hit
  ends the block `launched via <sha>` or `launched via #N` and releases its builder. (4), before the first
  start only: an owned path (`owns:`, else the files its predecessors' branches changed) moved on main
  since the plan was made by a commit of no block of this ship (a session trailer naming one of its
  sessions, or the patch of one of its own branches' commits, makes it the ship's) raises `a sibling may
  have built this (<sha>)` to the skipper: a `waiting` report, held until the block's next report
  (`helm report --status planned` clears it, `--status launched` closes it). A fetch or API failure is no
  hit, with one line on stderr. A repo with no `origin` reads nothing. Read (1) is no evidence when the
  file or marker already held on main when the plan was made; read (3) counts a branch as written to only
  by a `commit` entry in its local reflog (a reset, rebase or rename onto main is none) and, for a
  file or marker done_when, only where it holds at one of the branch's tips. A `launch: finish` block whose
  predecessors the reads ended is launched too (its one branch proved on main also ends it), not raised
  as the skipper's. Cases in `test_wharf.sh`.
  From the landing review: a branch whose commits net to nothing, or whose commit a reset took away, is
  not proved (nothing was built); a marker counts only against its doc as main held it when the plan was
  made (first parents); a merged PR counts only when its head is the branch's newest tip; the launch
  block reads the task's `on_main` flag (while that report is still the latest), never the progress text a launch's own landing shares; a hit
  before any start releases no lock; the uncommitted veto is `branches.uncommitted`; read (4) leaves
  `AGENTS.md`, `CLAUDE.md`, `TODO.md`, `CHANGELOG.md` and `.helloworld/` out of its default paths, reads
  a landed predecessor from sync's `refs/archive/…`, stops at the first stranger and reports before it
  saves; the fetch keeps a caller's ssh command; and a new block branch starts from the origin/<main> the
  pass fetched when local main is behind it, tracking nothing.
- The yes at the brief (autofinish-exclude S7, D2-C, 2026-10-23): `autofinish override <claude/* branch>`
  for a branch no worktree carries yet writes `<common git dir>/claude/autofinish-briefs/<branch>.json`
  (refused unattended and outside a typed `/autofinish`, as the override; `now` refused). A worktree on
  that branch is judged by rule C and started `--by brief`; `autofinish-run`'s `landing()` holds it at a
  ready PR on `brief_held`: the launcher's gates, `in_place`, `.claude/workflow.json` and the base's
  `autofinish_leaks` (class 2; absent, every listed path). `override off` removes it.
- The follow-ups' landing review, its smaller findings (2026-10-23): a deployed dnd or yolo build with no
  taken doc launches `--rule L --by sweep`, as the sweep's start; `effective_mode` (bin/autofinish) is the
  one rule `landing()` and `pr`'s re-check read, and autofinish.json records `land_mode` beside `eff_mode`;
  dispatch reads the mode through one `read_mode` (helmlib.fire_mode) at fire time and at launch, keeps a
  torn registry's `ask` out of DISPATCH_MODE and the record (`mode_unread`), and a `--mode`/`--yolo` drops
  the branch's older `helm mode --branch` entry; wharf's apply keeps no `mode_refused` judged while torn.
- The yard's relays and landing call (skipper-resilience S6, 2026-10-22). A `skipper: scope` ship's
  Orca question is hailed to the scope's skipper while it holds the ship's lease (`hail <session> --kind
  ask --when idle --no-file`, its Talk page as `HAIL_SPACE`), in place of S5's Talk relay: a pointer naming
  the plan, the block and the question id, with the read and reply commands, under hail's 400 characters;
  the question's own words stay in Orca. A hail no road takes, or a ship the yard holds, is carded on the
  board, never the file queue a scope skipper never reads; a ship with a named skipper keeps its file
  relay. `hail --no-file` skips the file road, and a `--when idle` subscription keeps it and the page it
  was made under, so the tick's `hail subs --fulfil` posts there. On a
  scope's yard, the tick's `wharf apply --once --all` launches a `launch: finish` block whose predecessor
  ended: `autofinish-run <wt> --merge --by ship --digest <pin>` when the keel said merge, else `--by ship --hold`;
  off a yard, or from a session, a dispatched run, a skipper or a ship's block, the block is raised as
  before. `autofinish-run --by ship` takes the keel's yes only from the tick (refused under a session id,
  `CLAUDE_UNATTENDED`, `SKIPPER_SCOPE`, a dispatch depth or a ship's env) and only when the pinned copy at
  `--digest` does not say `merge: no`, the ship was laid attended, the keel did not say no and the worktree is
  in the pin's repo on one of the ship's block branches; `--hold` holds any launch at a ready PR (`/finish …
  --unattended --hold`), and the keel's hold sticks to the worktree's later launches (a sweep retry of a run
  that died); a held launch carries no `--merge`, and `--merge` is refused under `SKIPPER_SCOPE` as under
  `CLAUDE_UNATTENDED`. A `--by ship` launch is judged by the lander's `held_slice` (under `yolo` when the ship
  has no landing mode), so the launcher's gates and the repo's `autofinish_exclude`/`in_place` still hold it,
  and the keel's hold is its own state key (`keel_hold`), so a launch another rule held first keeps it.
  A hail that becomes a `--when idle` subscription is carded on the board as well. Cases in `test_wharf.sh`,
  `test_autofinish_run.sh` and `test_hail.sh`.
- The skipper-modes follow-ups (2026-10-23): autofinish's rule M takes a deployed dnd or yolo branch only
  when it holds a `taken` doc, else rule L launches it at once; `autofinish-run` writes `eff_mode`, the
  mode `landing()` judged a mode launch by, into autofinish.json; dispatch's fire-time and launch reads of
  the mode ask a `helm mode --branch` first; an attended `wharf apply` (and its dry run) says a standing
  `mode_refused` again with the `helm mode` line that lifts it; a pinned ship's doc taken under dnd reads
  `physical:` from the ship's main even where the doc's folder is not there yet.
- `orca-host` and `orca-serve-agent` run on Linux (the yard node's guest, or a cloud VM booted from
  `yard-node render agent`). `orca-host` there calls `orca-ide` only (GNOME's screen reader owns
  `/usr/bin/orca`), reads `~/.config/orca`, installs the release `.deb` through the guest's own
  installer or apt, restarts the server's systemd user unit, takes a pairing link only on stdin, and
  `--on` puts Homebrew on a peer's PATH only where the peer has it. `orca-serve-agent` there writes
  `orca-serve.service` with linger, the guest's `orca-serve-node` wrapper where it exists; both it and
  the guest's cloud-init now send the unit's output to null, as the LaunchAgent does, so the journal
  keeps no pairing link. Cases in `tests/orca-host.sh` and `tests/orca-serve-agent.sh`, run on macOS
  against stand-ins.
- `dispatch-rc watch` nudges a run whose last turn ended on an API error (2026-10-22: an unattended
  `/finish` ended on `API Error: Connection dropped (ECONNRESET)`, sat idle, and was ended 11 minutes
  later with its work committed and its check still running). A session idle a minute on a `server_error`
  stand-in (the `isApiErrorMessage` flag or the `<synthetic>` model, never a text alone; not a rate limit, an
  authentication failure or a safeguards flag) gets one post through the Claude Code adapter's `send()` (hail's
  socket road, read back from the receiver) saying who sent it and why: one a turn, two a run (`nudges` in
  the run record), a post that was refused or could not reach the session spends none. An end on any flagged
  API-error turn (a rate limit and the others too, though never nudged) reads `idle N min, its last turn ended on an API error`, which the harness reports `failed` and `--yolo`
  does not launch from. Cases in `test_dispatch.sh` and `test_harness.sh`.
- `wharf apply --yard` (skipper-resilience S2, 2026-10-22): a ship is laid on its scope's yard
  (`common.scope_yard`), pinned `{repo, branch, rel, digest}` from the committed and pushed blueprint
  (`push it first` otherwise), compiled on the yard or re-run there over its ssh alias with `--pinned`
  and `--laid-by` (who laid it, read on the caller: ssh carries no environment); those two flags are
  refused under a local session or `CLAUDE_UNATTENDED`, and a `laid_by.depth` past dispatch's cap. The
  pinned text is kept as the plan's `blueprint-<ship>.md`, so the tick drives it with no checkout; a pin
  another plan still drives is refused, naming it, and the tick drives one plan per pin. The fence: a
  plain apply (and `--watch`) of a ship whose scope has a yard is refused, off the yard and on it; a
  scope with no yard is refused nothing. Where the repo's scope has a yard, a block's `host:` must be
  some scope's yard. Blueprints take `merge: yes|no` and `sent_by`, and `skipper: scope` names no
  session until the lease; the keel's merge is recorded as plan.json's `merge: {value, why}`. `--gen` is
  taken for S4. Cases in `test_wharf.sh` with a stub ssh and a scratch origin.
- `bin/clock` (knowledge-layers S7, 2026-10-22): the calendar moves to Orca's scheduler. `schedule NAME
  --run LINE --trigger …` writes one Orca automation whose prompt is LINE under clock's fixed head, on
  `--model haiku`, in the neutral workspace (`wharf-runs/clock-workspace`), its grace the job's window
  (daily 180 min, weekly 1440), never Orca's 720; `--launchd` writes the plist instead (the OS form kept).
  A launcher line is `dispatch …`, or `clock fire NAME -- weekly-run …` for a job longer than a Bash call
  (`fire`: a RunAtLoad job in the user's `Caches/clock/fire` folder, never `LaunchAgents`, launchd owning it, through claude-host where
  allowed). `check` fails an agent-run calendar job still on launchd (the script jobs listed in
  `wharf-runs/clock-scripts`, a dated one-shot excepted), an automation off that shape, a confidential
  scope's pass without `--account <its login>`, a repo or scope the registry lacks, a declared job
  (`wharf-runs/clock-jobs`) with no automation, and a torn registry; `list` reads both Macs (the paired
  Orca, the peer's launchd over ssh); `board` writes one page, helm's model. `rc-hosts --agents` judges
  each automation's launcher line (OUTSIDE when it names a script outside the primary checkout).
  `tests/test_clock.sh`, stand-ins only. Private until a scrub of its own.
  The landing review (2026-10-23): a `#`, a gated flag given twice, `--start DIR` and weekly-run's cwd
  no longer pass the confidential gate, and weekly-run `--scope` of a confidential scope is refused; the
  reload waits out bootout; a peer's rows are notes and `--environment` needs `--workspace`; `check
  --json` is one document; `--replace` creates first; rc-hosts' automation notes are tagged `note`.
- `wharf` start fixes (skipper-resilience S1, 2026-10-22), found by the yard probe: `start_orca` trusts the
  picked login's config dir first, as dispatch does (`dispatch-rc trusted`, then lighthouse's
  `trust-projects`, read back; still untrusted is one failed start); a worktree git just made that Orca's
  list does not show yet defers the start one pass without counting it; a start waits for the studio brake
  (the brake's sentinel file in the home folder, or the stopped process of the job `wharf-runs/brake-label` names); and
  `wharf status --orphans` lists the Orca repos and Runs no plan here accounts for (paged; Orca's legacy row
  and `bin/harness run`'s Runs left out). A block on another host is not braked by this Mac's brake. Cases in
  `test_wharf.sh`.
- The scrub (2026-10-22): every file public. Hosts come from `wharf-runs/ssh` and the new
  `wharf-runs/dispatch-host` (`dispatch --on` takes any peer the key names, or `here`; an unknown one
  is refused naming the known ones; the run cap is 10 on the dispatch host), launchd labels from the
  new `wharf-runs/label-prefix`, the owner from the core's `regatta/owner`, the overlay from `legacy`,
  Codex's off-limits repos from the new `wharf-runs/public-repos`. The harness reads its launcher checkout from `HARNESS_LAUNCHER`. The suites use synthetic names only (`laptop`, `buildbox`, Sam, `shop`).
- `dispatch --if-room` (the Sounding's S7, 2026-10-22): at fire time, after the account pick, a run
  refuses to start when autofinish's `week_tight` says `tight` or `none`, or when reading it raises — for
  the sounding queue's runs at the weekly reset, which spend the week they fire in. No reading (no
  registry, no sample, last week's figure) is room, so at the reset `none` is what refuses in practice.
- `dispatch --at` given twice is refused (exit 2): the last one won, so a rule pinned to `--at reset`
  passed `--at reset --at <clock>` (S7's /finish review, R5).
- Under `WEEKLY_RUN` (aurora's weekly Sextant, in `auto` mode): `dispatch` takes only
  `<branch> --repo R --at reset|reset+30|reset+60 --if-room`, and `pickup seed` only with `--no-start`;
  anything else exits refused (S7's /finish review, F1).
- `bin/headroom` (2026-10-22): whether this host has the memory for one more run — % free, GB of swap
  in use and MB/s swapped over a 2 s sample, read from sysctl and vm_stat on macOS, /proc on Linux —
  against its line in `wharf-runs/headroom`. `dispatch` asks it beside the run cap at all four gates
  and refuses a run past it, refused not queued; a reading it cannot take goes ahead, said. One row
  per check in `headroom.jsonl`. Six runs had left a 16 GB host thrashing with four slots still free.
  `tests/test_headroom.sh`, Linux from a stand-in /proc. Private until the scrub.
- The skipper-modes landing review (2026-10-22): yolo holds `autofinish_exclude` and `in_place`
  too — it lands all the way bar what judges a landing and what every session's hooks run; a deployed
  dnd or yolo branch starts by rule M, not L (its taken docs and its held slice read); in mode `ask`
  rule D never stands a due doc; a `"merge": "auto"` repo's standing yes covers a yolo launch with no
  mode, from a caller without CLAUDE_UNATTENDED, only. dispatch: the unattended raise check bars on
  the target branch's mode (and the ship's task before it writes), `--yolo` is written to plan.json
  as `--mode yolo` is, a dry run asks berth with `--no-log`, and a cancel never sshes the Mac to
  itself. `wharf apply`: a refused blueprint mode stays refused (`mode_refused` in plan.json), and
  the helm tick's `--once` apply counts as unattended. berth: a torn registry is refused (exit 3);
  one load key set without `log` beside an unset one is enforced; the landing starts its log-only
  week, a dated TODO item ends it. Under `WEEKLY_RUN`, `--mode` is refused like every other flag.
- Default-path changes, intended (skipper-modes S6b, S1): berth's pick is the default host of a
  plain `dispatch` (one more ssh to a peer and a `dispatch: berth —` line on stderr).
- Every run record and launchd plist carries the mode: `DISPATCH_MODE` and `task_mode`, `default`
  when nobody set one.
- `autofinish-run --dry` prints a `mode …:` line before the account line.
- `bin/hail` and `hail subs` (Lookout and Hail, S2, 2026-10-21): one verb that delivers a pointer to any
  session `harness` names — Claude Code's inbox socket (S1's wire: an `auth` line with the key file's
  `peerToken`, then the `user` line; only to a session idle 60 s or more, re-read before the post;
  `delivered` read back from the receiver's transcript or status, `held` when nothing shows), `codex
  queue` by an explicit thread, Orca's mailbox or an idle worker's terminal, the adapter roads on a peer
  over ssh, else helm's Talk and file roads. A `send()` in each adapter. `--when idle` keeps a row in
  `hail-subs.jsonl` that `hail subs --fulfil` sends once the target is idle or gone (72 h, then dropped).
  The frame never carries an answer's words. `tests/test_hail.sh`, stubs only.
- `pickup brief BRANCH --text T|-` (Lookout and Hail, S4, 2026-10-21): commits
  `docs/handoff/<date>-<topic>.md` onto an existing `claude/*` branch by plumbing (no checkout), so a
  launchd job with no worktree can hand `dispatch` a run; fast-forwards from origin first, refuses a
  diverged branch, a dirty worktree and one held by another session, then pushes.
- `autofinish-run --merge` (Lookout and Hail, S10, 2026-10-21): the owner's up-front `/finish --merge`
  carried into the unattended run (`--by override|typed` only; sweep, chain and yolo refused);
  `autofinish.json` records `merge: true`.
- `orca-serve-agent` moves in from the overlay (D2-B, 2026-10-21): a Mac's Orca as a headless server
  under a LaunchAgent. The label is read from `wharf-runs/serve-label` on the Mac it installs on
  (default `org.regatta.orca-serve`), an older one from `wharf-runs/serve-label-previous`; the owner's
  own labels live in the overlay's config. New `--dry-run` prints the label, the plist and the commands.

- Landing on the mode's ladder (skipper-modes S3b; the owner: "dnd: I want to automerge as well"):
  autofinish's rule M starts a branch whose sent task is in `dnd` or `yolo` whatever its shape,
  `taken` docs included; `held_slice` names what a dnd landing holds at a ready PR (money in the prose,
  a physical repo, `autofinish_exclude`, a path the public twin publishes, a deleted data file, a
  yolo-taken answer) and what every mode holds (the launcher's own gates). `autofinish-run` reads the
  mode from plan.json itself — `--by` grants nothing — gains `--by dnd`, `--rule M`, `--hold`, the
  state's `hold` and gate `held`; mode `ask` holds every launch but a person's. dispatch launches a
  dnd run too (`--by dnd`), reads the mode again at launch, and refuses an unattended `--mode` or
  `--yolo` that raises the caller's mode; `wharf apply` records no raised blueprint mode unattended.
- Skipper modes (S1, S3, S6b; docs/skipper-modes-2026-10-21.md): `dispatch --mode
  default|ask|dnd|yolo` (the plist's DISPATCH_MODE, the record's `task_mode`, read again at fire time
  with plan.json first; `--yolo` is mode yolo) and its prompt gate per mode; a blueprint's `mode:`,
  recorded once by `wharf apply`, which resolves a decision gate as taken in dnd or yolo where
  nothing is held. `berth` (private-first): the host by the scope's `berths`, slots and load,
  log-only while a key ends `log`, a row in berth.jsonl; `dispatch --on auto` the default,
  `--slots`, peers by their `wharf-runs/ssh` alias; `host: auto` on a claude-code block; config-keys
  gain `wharf-runs/load-max` and `load-margin`.
- The wharf rename's S6 (2026-10-20), carried from the overlay: the launch word in `/later`, `/move`
  ("the arrival" for a move's own landing) and `/pickup`.
- `test_wharf` finds helm's console and the old `bin/plan` each where it lives: `libexec/helm` in helm's
  module (B12), the overlay's S5 shim for `plan`; without that shim the old names are skipped, said.
- The suites wait on state, not the clock (docs/wharf-runs-suite-time-2026-10-23.md): test_autofinish_run's
  claude stub writes its reply as compact JSON, so a reply run no longer waits out DISPATCH_START_WAIT and a
  screen snapshot (27 runs × 3 s a pass); test_dispatch and test_autofinish_run poll for a TERM'd stub to go;
  test_harness's hold stub steps 0.2 s. Minutes before → after, on this Mac at load 37–63 → 17–143:
  test_dispatch 7.0 → 5.1, test_autofinish_run 4.4 → 3.0 (an A/B at one load: 4.9 → 4.2), test_harness
  0.8 → 1.2, unchanged suites test_pickup 6.2 → 5.2, test_autofinish 9.5 → 3.9, test_wharf 10.3 → 5.4; about
  12.9 min estimated on the quiet build Mac (was 14.4), short of 7: the rest is process work, D1 there.
- `tests/check.sh` runs the suites in three lanes at once (D1-A of the same doc): test_dispatch alone,
  test_harness + test_pickup + test_autofinish, every other suite (a new one lands there by itself);
  each lane's log printed whole, in lane order, when it ends, with each suite's seconds; the exit fails
  if a lane fails or its log shows `bad substitution` or `command not found` (AGENTS.md Traps).
  `WHARF_RUNS_CHECK_LANES=1` (or 2: test_dispatch alone beside the rest) for fewer. On the build Mac, under
  `bin/check`'s slot, every case kept (4493 ok lines both ways): sequential 1680 s (28.0 min, load
  12–18) → lanes 869 s (14.5 min, load 11–12; lanes 466, 653, 868 s before test_harness moved to
  lane 2) → 830 s (13.8 min, load 8–12; lanes 413, 669, 830 s).
- force-any (the owner, 2026-10-30: "force should also increase priority of a finish if needed. let's not
  discriminate on the kind of task"): a landing takes `--priority` as a build does. `autofinish-run --priority
  high|force` passes it to `dispatch --start --priority` (and through `peer-start` to the peer's job); force is
  judged in autofinish-run's own process (never an unattended caller, else `dispatch-queue force-ok`, the mark
  spent once the run started, queued or was sent), since the detached waiter drops the caller's session.
  `dispatch-queue land --priority`: force ranks the landing above every landing, takes force's one slot over the
  cap and passes on the force's memory floor; high ranks it first among landings. `dispatch-queue land-raise`
  raises a landing already queued in place (one entry, its place and waiter kept, never lowered), reached by
  `dispatch BRANCH --priority high|force` on the Mac the landing waits on and by `autofinish-run --priority`;
  the waiting `--start` recounts at the rank claimed (`land-wait` names it). `dispatch --status` shows a run's
  priority above normal. Cases: `tests/test_priority.sh`, `tests/test_autofinish_run.sh`.
- `dispatch --end` past a loaded Mac's `ps`: an empty start-time read is no evidence, so `end_session` reads
  again while the pid lives (dispatch-rc's `proc_start_settled`: 1 s apart within 4 s, each re-read 2 s at least,
  a mismatch or a timed-out read never again), as `dispatch-queue land` does for its waiter's pid and `pstart` before a record is written.
  regatta#324's CI failed `--end` on a watched, busy run at load 12-35 (inferred: a blank `ps` read makes
  `end_session` refuse; the CI log was not read). force-any's fix rounds also: the
  waiter's no-account fallback keeps an attended high and drops force (re-judged there, it was always refused); a
  peer's raise over ssh is not refused for the sender's defaulted `--at` (`DISPATCH_AT_DEFAULT`), nor any raise for
  the brief's own `After:` predecessors; a raise refuses every flag it would drop (`--account`, `--if-room`,
  `--background`, `--wait`, `--origin`, `--fallback`, `--headless`, `--force`, `--yolo`); a "kept" raise spends no
  force mark, nor a waiting `--start` raised by another; `REGATTA_UNATTENDED` is read beside `CLAUDE_UNATTENDED` at
  autofinish-run's four other marker sites. Cases: `tests/test_dispatch.sh`, `tests/test_priority.sh`,
  `tests/test_autofinish_run.sh`.
- relay-lost-on-curate (2026-12-18): `build-review`'s answer judge (`answer_source`, behind `answer`, the Cap park
  and keel's stop docs) takes the owner's chat or GitHub pick in `ask answer`'s relay shape, `Relayed from <owner>
  (<owner>, chat|GitHub, <date>): …`, as the owner's whichever commit carries it, so a finish's history rewrite no
  longer turns it into no answer. The test is helm's `asklib.owner_relay_line` (the owner's name from `regatta/owner`)
  through keel's `owner_relay`; any other name, route or shape is judged by its commit as before.
- relay-line-bound (2026-12-18): that relay line's text is no longer proof by itself. Under another writer (a finish's
  curation recommits it under an agent's trailer) it is taken only where the relay commit `ask answer` or `ask apply`
  made (`Ask-Answered: <doc>#D<n>`, no agent trailer), or another commit S7 takes as the owner's, wrote it into this
  same item in a history of the branch a rewrite left behind: this host's `<branch>-raw` backup and the branch's
  reflogs first, then the tips GitHub records each force push of the branch replaced (`gh api graphql`, each fetched
  from origin by its id), so a finish on another host keeps it. A builder that types the line, or copies the owner's answer to another item, is judged by its own commit again
  (issue [relay-line-unbound]). The fetch falls back to one id at a time only where origin refused one, never
  after a timeout, and the GitHub read runs once a process. Cases: `tests/test_build_review.sh`.

## 0.2.0 — 2026-10-20

- The unattended runs move in (B7): `dispatch`, `dispatch-rc`, `run-seed`, `harness` and its adapters,
  `rc-hosts`, `autofinish`, `autofinish-run`, `pickup`, `blueprintlib`, `wharf`, `check`,
  `hooks/cold_prompt.py`, the skills `/autofinish`, `/later`, `/move`, `/pickup`, and their suites.
- They find the core by `lib/core_path.py` and their peers through `common.tool()`; the registry is
  the core's `repos_json()` (`autofinish` keeps `AUTOFINISH_REPOS`). Without lighthouse's `account`
  a run starts on the one login (G12); without helm's `ask` and `helm` a run's prompt drops their
  lines (G22). `install.sh --schedule` writes the autofinish sweep's agent; `bin/check` with no
  checkout named checks the caller's.

## 0.1.0 — 2026-10-19

- First piece, moved in from the overlay's history: `orca-host` and its suite. The pairs and the
  ssh aliases come from the config dir (`wharf-runs/orca-pairs`, `wharf-runs/ssh`), the registry
  from the core's `repos_json()`, `scopes` and `account` through `common.tool()`; `setup` without
  `account` skips the sync and says so.
- Against the original: `check` and `setup` print their whole report when a peer tool, the
  registry or a key is missing; host names compare lower-case; the app's bundled CLI is preferred
  to any `orca` on PATH; `--on … pair --link -` checks the link here before ssh; a dry `--on`
  pair keeps the clipboard; a pairing code or registry of the wrong shape is an error, never a
  traceback; the projects folder is resolved as Orca records it; `config-keys` names both keys
  for `regatta check`.
