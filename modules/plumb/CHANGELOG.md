# Changelog — plumb

## Unreleased

- `bench/stalls/score.py` (Jev gates split S15): scores shadow predictions against raising everything, with accuracy
  intervals, retry precision/recall, false-retry rate, AUROC, calibration and a threshold sweep. Landings after an
  uncertain re-put are counted as retry and left out in separate reports, each requiring 30 labelled Jev predictions.
  A landing with no build put since is its own outcome, `landed_without_reput`, and counts as a raise. Only stalls the
  shadow itself raised are scored, and an archive younger than the stall proves no missing re-put.
  Reads the daily moves archive offline; S10's owner-run key sync remains the live prerequisite and arming stays the owner's.
- The owner's time counts no reading (2026-12-30, `docs/owner-time-2026-12-29.md`): minutes assumed from each reply's length put days above
  the hours a display was on. They are gone, with `wpm` in `plumb/owner-time`
  (a line that still names it keeps the rest). VS Code's focused time is a full part instead: a
  break of 10 minutes or less in it counts, and what no session claims goes to the one acted in nearest
  (`owner_clock.worked`). `day-resources` reads a day counted the old way again, whatever its age, and takes no floor from it.
- `usage-report` (2026-12-30): report fences read the session taint a push retained (`.pushed-sessions`), and refuse where a
  record, run folder or calls folder that may prove a session confidential stands but does not open. They reuse the
  export's saved text verdicts. An export's holds are found by any spelling of its folder or of one host's in it, and a
  host folder that links to nothing refuses the report. The export's own rules are unchanged.
- `lib/families.py` (work-sizing S16): replaces `project_start`'s six cross-source matchers with one stretch assembly
  (`_assemble_stretches`, `_stretch_spans`, `_stretch_providers`) and one terminal timeline (`_project_terminal`,
  `_clean_timeline`, `_resolve_tip`). Enforces strict interval overlap (a 0s touching stretch no longer absorbs or prices
  an adjacent 1h stretch) and zero-work vendor pre-flight without dropping attached sources (preserving vendor `--end` logs
  beside `limit` rotations), chooses a rotation's record by both ends or nearest start, ignores a log's requeue when the
  same stretch's record states another end, judges `fallback` per stretch from its own rotation row, leaves minutes unknown
  when a legacy `has_started=False` rotation sits beside another stretch, keeps prior stops across interactive `ended=None`
  logs and `end_conflict` across later stretches, passes `clean is True` to `cut_short`, and returns `None` on tied
  conflicting `build_tip`s (`tests/trim_families.py`).
- `usage-report` (2026-12-30): reports rejudge exported `runs/*.json` and retain export session holds after source pruning.
  Export and report share hold-release rules; unread retained state refuses output, and reports never rewrite it.
- `usage-report` (2026-12-30): report fences now include session taint from available usage CSVs, sharing the export's
  row and session calculation. Missing calls inventories remain supported; metadata blanking alone does not taint a session.
- `usage-report` (2026-12-30): report fences include configured data, weekly rotation/run, core-log and dial records
  outside the displayed logs. Reports and exports share the record-location resolver.
- `usage-report` (2026-12-30): report fences collect session taint from available local and pulled records before
  scoring. They reuse the export's full-session, short-session and gate-run matching without requiring local calls.
- `usage-report` (2026-12-30): exposes `report_row_fence`, sharing the export judge and record-path fence with reports that
  have no local call-session inventory; one registry and peer snapshot refuses broken config and drops unsafe rows.
- `day-resources --fence KEY` (2026-12-29): each day keeps the key of the fence its sessions' titles were judged by; under another
  key a kept day's titles leave the file, and a reading that keeps its minutes takes no title nor scope from it.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- The owner's time is one clock (2026-12-29, `docs/owner-time-2026-12-29.md`): the daily report's `active_min` counted typed
  messages alone, 2 minutes a burst, and read about a third of a working day. It is now the union of what they typed,
  answered and pressed, the replies they read, Course pages, recordings, VS Code's focused time and the board's
  (`lib/owner_clock.py`, `owner_transcripts.py`, `owner_sources.py`), with `parts`, `by_scope`, `by_session_top` and
  `clock_span` beside it; a source that does not read has no minutes, never 0. A confidential scope's sessions count
  too: a reader started in the scope's own folder hands back numbers; for a run that may start none (inside any agent's session)
  `hooks/attention.py` logs their times and word counts on the prompt, a question's answer and Stop. What no reading can see is
  `misses`, not `partial`. `plumb/owner-time` sets the assumptions. A past day's time, and a confidential scope's in it, is never
  lowered by a run that read less (`tests/owner_clock_cases.py`, `day_attention_cases.py`).
- `hooks/attention.py`: a dialog a subagent raised says `agent` in its row, and the core is loaded only once the hook has let a
  prompt go on. `md_words` moved from `crew-report` into `lib/`.
- `day-resources` (2026-12-28): what each day cost, for helm's daily report: the owner's time and interruptions
  (`lib/day_attention.py`), infra in real dollars and tokens per vendor (`lib/day_spend.py`). A settled day is kept, and
  a source that does not read says so, never zero (`tests/day-resources.sh`, `day-attention.sh`, `day-spend.sh`). `--ships` prices a
  finished ship's branches on every machine; a confidential scope's transcripts are not opened for the messages.
  A machine list that did not read is asked again, up to four times, before the other machines go unasked. `day-report` and
  it wait up to 55 s for that list, not 5, and read it once a run: at launchd's priority on a loaded Mac it took up to 57 s
  (`tests/day_report_cases.py`).
  A vendor's row says `alone` where no other machine answered, so its figure is never taken for a usual day's.
  Codex or Antigravity read again with fewer logins answering keeps its fuller count: a finished day's tokens went down.
- `interruptions` and `day-resources` read each transcript once where login dirs link their `projects` to one folder;
  they read it once per login (`tests/interruptions.sh`, `day-attention.sh`).
- twin-green (2026-12-27): usage-report cases skip only the held trim overhead assertions on the public tree; verifier,
  early-signal attribution, fencing and cost assertions still run. The docs bench uses a neutral project name.
  One knowledge-numbers case is written so that macOS's bash 3.2 does not brace-expand its Python argument.
- `lib/families.py` judges a work family (work-sizing S15): `judged(rows, T)` gives what came of each by day 14 (`delivered`, `partial`,
  `moved`, `abandoned`, `open`, `active` or `unknown`), whether by its first try, how many of its build starts have a known
  outcome and size, its stops by cause, sizes, minutes and spend, with what came later apart. `trim collect` reads the logbook issues
  the works name for it (`issue_rows`): when each was closed or reopened and on what proof, behind the scope fence and with no comment or name kept.
  `day_fixed.disposition` tells a fix's proof from a duplicate, a bug that moved on, one that cleared and a hand's close.
- `trim report` prints "Original outcomes" (work-sizing S6, `lib/scorecard.py`): the shared goals by kind over the outcomes judged at day 14, each share with its coverage
  and its worst case, the holds by cause, plan against landed size for code, tests and docs apart, and spend at list and effective with how much of it was priced.
  `trim advise` may bring a trial of the planning ceiling `wharf-runs/bundle-units` once 20 steps and 20 bugs are read, and `trim judge` judges a change of it by the outcomes
  planned under each value. Both read a landing's band from its review's stamp; advice used its own cut by code lines.
- `knowledge-numbers` (ev26-knowledge-numbers): a transcript that vanishes no longer ends the report. One whose `stat`
  fails is skipped and counted on the sessions row (`transcripts_skipped` in `--json`); one that cannot be read is
  counted on the usage-limit row (`transcripts_unread`), so a missing read is no plain 0. `--no-interruptions` leaves out
  `bin/interruptions`, reporting it as left out rather than zero (`tests/knowledge-numbers.sh`).
- `step-report` finishes G3 to G6 and S12's deletion counts (queue-root-cause S27, `lib/step_verdict.py`,
  `lib/step_outcomes.py`, `bin/step-report`):
  G3 (`runs_per_step`, `G3_median_runs_per_step`, `G3_mean_runs_per_step`) counts confirmed `Step.runs` (`build`,
  `remedy`, `finish`, `yard`; a yard and the `/finish` it falls back to are two) through main merge per landed build
  step whose merge proof was logged in `[since, cutoff)` (partitioning adjoining windows on proof log time and
  advancing the step partition across `--next` replacement departures and unknown-base landings), reporting
  `landing_only`, `no_runs`, `unknown_base`, `cut_off`, `unread` (a start no receipt read here says ran or failed, left out of G3 and
  G5), `no_cohort` and `untimed` beside it;
  G4 (`parks`, `G4_parks_no_wake`) reads an optional `--queue FILE` (`dispatch-queue list --all --json`) through the scope's
  `Fence.slice` once `unreadable` and `bad_stores` say it is whole, reporting `parked`, `no_wake`, `person`,
  `person_no_wake`, `by_code`, `unplaced` and `counts` (null when absent or unread, or for a confidential scope with no entry of its own store there, 0 for an empty queue);
  G5 (`overhead`, `G5_median_wall_overhead_pct`, `G5_within_500_pct`) measures wall time from first build start through
  exact main merge less the union of `build` intervals over that build time, excluding builds under 6 minutes
  (`under_6m`), `untimed` merges and `unended_build` steps;
  G6 (`attempts`, `G6_refused_per_started`) divides distinct `failed` tries by confirmed runs across all steps (pre-claim
  capacity waits write no try, null on zero starts), with `unknown` tries and `unread` starts alongside;
  `retire` counts uses in `[since, cutoff)` of every `lander.json` road (`RETIRE_ROADS`, read from `moves` `put`/`held`
  lines alone, deduplicated per op; `step_outcomes` keeps non-`done` puts on their `state` rather than their
  `finish.road`), every closed park name (`GATES` plus `none` and `other`, reading `park_code`, `code` and `gate`
  together on `word` transitions into `parked`/`relayed` and `set` park-code reclasses, `branch-gone` among them,
  ignoring `redrive` and unchanged-code bookkeeping `set` lines; a park that names no code is `none`) and
  `queue-no-room` cards, zeros included, `tick_unsaid` (the tick's finish puts that name no road: a chain's, a ship's, or a
  lander's from an older host; the lander's `round` road is in no count) and `ci_waits_unanswered`, the in-run waits for a check that ended with no verdict
  (`outcome == "pending"` or `gate` in `ci`, `pending`, `vendor-ci-pending`): an answered one leaves no word.
- `crew-report` counts an `.ogg` recording, a Telegram voice note that Sparks filed.
- `step-report` scores G1 over S43's doc-step outcomes (queue-root-cause S26, `lib/step_outcomes.py`, `lib/step_verdict.py`):
  every distinct doc step first put in `[since, until)`, followed 48 h past `until`, classified on what is known first as
  `clean` (merged into main within 48 h with no person move and no person or unknown answer through the merge), `missed`,
  or `unknown` (in the denominator, including inexact bounds past 48 h or carrying a person move/answer that may be
  post-merge, and unknown merges). JSON adds `cohort` (`clean`, `missed`, `unknown`, `denominator`, `outstanding`, `pct`,
  `max_pct`, `inconclusive`, `why`, `observed`, `follow_until`) and populates `goals.G1_clean_48h_pct` and
  `goals.G1_inconclusive`, marking G1 inconclusive on immature follow-up (under 49 h past `until`: a merge is logged some minutes late), incomplete coverage or > 2 % unplaced captured
  moves (including lines kept without an unplaceable `cohort.repo`) over `[since, until + 49 h)`, fewer than 20 steps, or unknowns bracketing 70 % or 85 %.
- review-quality S5 (2026-12-26): `usage-report numbers` prints one weekly `Review readers` line under Tier mix (from
  `build-review compare --readers --json` over the last 28 days, asked once a pass, skipped on plain `--json`,
  `unmeasured` on exit 3) naming each slot's verdict and cost per unique A-catch (`tests/usage-report.sh`).
  `trim advise` reads `compare --readers --json` once a pass and advises a single `regatta limit set` command for a
  qualified reader drop (`wharf/review-readers`, only where every slot of that role at `rule.looks` looks says `drop`),
  landing pair swap (`wharf-runs/landing-reviewer`), or build-loop credit (`wharf-runs/builder-oversight`), respecting
  rails and floors (`tests/advise.py`). `trim judge` reads the three roll-back triggers on loosened reader-quality dials
  (a confirmed S1 on code the look read, CUSUM on A-misses per audited look, and `trim`'s `fails` on `rework_7d`),
  which `trim advise` surfaces immediately without waiting out the R14 window or `min-n` (`tests/judge.py`). A miss is
  what the first look after the judged one confirmed, a vendor's landing review included (/finish's then counts only
  where that review confirmed nothing), never a later round's find in a fix; a credited attended loop is judged under
  its vendor's arm as a build is, a numeric credit holds only for a landing known to be under it (by its newest line's count, whichever
  collect read it), a credit is the word the stage's own last round read, and a
  build or attended slice is judged by the loops its look read: never past the other stage's loop, nor by a fix round's
  that came after the look; a landing whose lane, not the dial, said who read it is outside a drop (a small one a
  dropped code-review, a docs-only one either, bar a dropped code-review past `one`); and a roll-back moves only the
  slots or arms that tripped, never one the change had tightened. A landing no
  build was dispatched for is read by the triggers alone, never by the rails. An S1 a later review finds on main is charged to the
  landing `git blame` names for that line at the commit the review read, and to nobody where it cannot be placed.
- `day-report` reads the host from the queue's `queue-host-off` card too (ev26-dead-waits, 2026-12-27).
- `step-report --write-limit --scope NAME --rollout T --since T` (queue-root-cause S24, `lib/step_publish.py`) publishes the
  fortnight's `pass` or `fail` as that scope's `wharf-runs/tug-s1`, through `dispatch-queue tug publish` alone. A person's own
  call: any mark of a job refuses it, its `--dry-run` too. `unread` publishes nothing, and so does a window that is not 14 days, opened before
  its rollout, is still open or closed over a week ago. A miss is told to the scope's live skipper on this host by one
  `hail`, counts and dates alone, then marked sent; where nobody took it the call fails (exit 5), the receipt keeps it owed, the scope
  stays dry, and the same line again delivers it with the counts as published, once.
- `day-report` (ship-at S6, 2026-12-27): `_HOST_RXS` now extracts the host from `ship-at-failed` Queue cards (`a scheduled ship failed on <host>` / `scheduled ship fire stopped on <host>`) so prior reports naming an unread host are withheld (`tests/day_report_cases.py`).
- `usage-report` and `overhead` read a build loop's `kind: early-unjudged` lines (early-redesign S22) as lines about one
  round, as they read its `early-redesign` ones: fenced by their own repo and vendor, never a loop of their own.
- park-wakes-redo S11 (2026-12-27): the step report no longer reads the queue's own end of a park as a wake.
- `lib/families.py` puts one family together per original outcome (work-sizing S14: `whole`, `assemble`). A fix round and dispatch's
  merge of main join the build they go on with, a step a review split off is a unit of its own under the same root, and a landing
  is a work's by a finish that names it or a review of the very commit that merged: ids and links alone, never a branch or a
  topic. Each landing is sized by the finish that landed it, else a review that ended on that commit, else its proved files. What no
  link ties, or two do, stays apart as missing coverage with its spend, so every start, landing and dollar is counted once.
  `trim report` says both counts in one line and judges nothing (`tests/trim_families.py`, `tests/trim_family_store.py`).
- git-256-wording (2026-12-29): `crew-report` reads git 2.56's words for a `.git` file whose folder is gone ("gitfile does not
  point to a valid repository") as it reads the older ones: that folder has no worktrees. With that git the week's census failed
  as unread. Any other git error still fails it.
- `trim collect` keeps the work families' facts (work-sizing S13, `lib/families.py`): `family`, `family-fact` and `family-seal` rows in
  the same weekly files hold every start, review, finish, pull request and day of usage it read, merged by set union, so a run
  record that expires or an id that comes later loses and doubles nothing. `read_ledger(facts=True)` and `families.ledger` hand them
  out; every other reader, count and report is as it was. A session a confidential scope holds leaves every week, and so do a pull
  request whose landing is redacted and all that names it (number, branch, commits), and a seal (a digest) keeps an old copy
  from bringing them back. A checkout elsewhere that only shares the repo's name gives none, and a source read in part claims
  no coverage (`tests/trim_family_store.py`).
- evolve-any-node-build S8 (2026-12-29): `usage-report pull --refs`, bare `pull`, and every host's `tick` at most hourly, whatever `pull`
  lists, fetch every host's published records into `<data>/refs/<host mark>/`, with a stamp of the last fetch the home answered and each copy's
  commit, time and host. No ssh source may be named `refs`. A published copy holds `copy.json`: the classes that did not read on its
  host (an exported copy that stands in for one too), whether rows were held back, and whether the ops verdicts hold a line that does not parse.
- `lib/families.py` (work-sizing S12): pure observation readers, canonical set-union evidence merge and start projections
  (`evidence`, `merge_evidence`, `merge_intervals`, `run_obs`, `rotation_obs`, `usage_obs`, `loop_row`, `fix_link_obs`,
  `finish_row`, `pr_obs`, `proof_obs`, `read_run_files`, `read_usage_files`, `project_start`, `start`, `minutes`, `spend`,
  `effective_of`, `session_spend`). Reads individual run records and per-file daily usage snapshots before last-row
  selection, merges observations by set union and coverage intervals by interval union (idempotent, commutative and
  associative across permutations, binary groupings and night cuts), keeps earliest stretch start fields (`kind` and `by`
  together), unique identity (conflicts and explicit null ids stay unknown), last terminal evidence, running-stretch
  minutes only across multi-day resumes, and deduplicated list/effective spend (leaving missing prices or effective ratios
  unknown). Leaves `collect`, the fix and overhead tables and advice unchanged (`tests/trim_families.py`).
- `lib/day_fixed.py` recognizes `ops bound`'s `Closed as not planned: pruned on proof (` comment in `AFTER_CLOSE` as a
  closer's disposition (`ops-prune` S1).

- `bench/stalls/score.py` (jev-gates-split S13): lists each stall helm's tick raised unsure while `plan.stall` runs in
  shadow, once, with the classifier's label, p, provider and model, from the tick's own log (`STALLS_LOG`) or `--stalls`
  files of several hosts. A log it cannot read exits 2, never reads as no stalls.
- `bench/stalls/score.py` (jev-gates-split S14) labels each of those stalls by what happened next on its repo and branch, from
  health's daily archive of the queue's moves (`STALLS_ARCHIVE`, `--moves`): landed, landed after a re-put with no proof of
  the same brief (counted once as a retry and once left out), reworked, dropped, or unlabelled where nothing proves an end.
- `crew-report` skips only a pulled host whole on its `unmirrored_interactive:` line (`mirror-push-split` S7): a host that
  pushes its own transcripts sends some of them, so its sessions that stayed home, or whose copies aged out, are counted
  there, while the header still names it among the mirrored hosts.
- `interruptions` reads other hosts' mirrored transcripts (wharf's `tend --mirror`) after this host's own: ask, hand-off
  and repeat rows, each once across hosts, the copy here and its answer first, every row naming its `host`. A row whose
  folder a confidential scope takes is blanked as one here is. A mirrored session's Stop repeats are `unattended` where
  dispatch, dispatch-rc or autofinish wrote its first prompt and `unknown` where that prompt was not copied, both outside the total; a fork's own
  blocks go by its own prompts. A hand-off sent again after an `unknown` one keeps its row, unless the reply before the block handed off too. knowledge-numbers' cell says when a result is partial. JSON gains
  `peers` (each host's copy age and its sessions of the last 8 days) and `coverage`, the closing line that names what
  stays this host's alone (mirror-push-split S8).
- S7 fix round (2026-12-28): what a publish does with a file that stands and does not read. The ref keeps its last copy
  only while what is fenced is as it was when that copy was sent (the fence print and the session-taint digest, kept in
  `.published` over a refusal and an error); once either changed, or none is recorded, the publish goes without the
  file, so a repo made confidential since leaves the ref, and names it in its line and the marker's `left_out` (D1).
  It is a root commit, so no parent keeps the rows it took back. On a node that has exported, the last exported copy of
  an unread file stands in, judged again, but never `themes.json`: its copy names no session, so an unread one refuses
  or is left out as on the push road, while the node's own export folder keeps the copy until the file is mended.
  An unread file may be the one that says a session is confidential, so while a log or a day file whose rows name
  sessions is (left out or stood in for, a rotation log included, and where every readable day row is fenced too) the
  publish adds no session the last copy lacked, nor `themes.json`, nor a dial change that names no session, and names
  the file in its line and the marker's `unproven`. A session the last copy held may still gain rows until the file is
  mended.
  Unread now covers a snapshot cut short, a dangling link and a `calls/` that does not list, on both roads, and the
  records of a host whose rows are all fenced; the ssh push and the node export keep a cut snapshot's last copy too. A
  day file counts only where a readable one would be sent. A publish refused on the export road has saved the session
  taint it found, and a dial row's `host` or `by` taints no session on a node named as a confidential repo;
  such a change is published with `host` as the neutral mark, and `by` stays off the ref. The node's own export folder still leaves out a dial change that
  names a confidential word, its own host's name included, as the ssh push does (`tests/usage-report.sh`).
- S7 fix round: a node's exported dial changes keep every field, as a push sends them, so `trim judge` folds the copies
  of one change; the fleet copy alone is cut to its closed keys. An overrule read from a memo, whose `session` is its
  doc's path, is judged by its repo and text, so the push road no longer drops them all (`tests/usage-report.sh`).
- S7 fix round, what a copy says of a confidential session: a theme only tainted sessions asked is left out on every
  road, any other counted and dated without them, its last day taken from the asks ledger, folded slugs included; a review-gate row, which
  names its session by `run` alone, is fenced with that session on every road, the ssh push included; a confidential
  scope's login loses its `weeks` figures as it lost its budget row, a second label signed in to it too; a sieve's theme id and a review's `run`, both unsalted hashes, leave the fleet copy keyed by the host's
  secret (`tests/usage-report.sh`).
- S7 last review round: a review-gate row of a confidential session known here only from a rotation log or a run record
  stays off the fleet copy and the ssh push. A node named as its confidential scope or repo publishes its own
  host-shaped dial changes, `line` no longer holding them back. An exported dial row is written escaped, so `trim judge`
  reads one whose `why` holds U+2028 or U+0085 whole (`tests/usage-report.sh`).
- S7 landing review: the fleet copy leaves out a confidential session's branch marker. On a node, a dial change of a
  confidential repository taints its session, as on the push road, and an `ops-verdicts` row naming only a `target` is
  kept. A host whose usage rows are all fenced publishes its records alone, so the older copy leaves the ref. A node's
  publish reuses the export's saved verdicts, and place-less rows past the window are left out unjudged on every road.
  A record log or a day file in the window that stands and does not read refuses the publish, so the ref keeps its last
  copy (until the fence changes: the fix round above). A dial change's text holding U+2028 or U+0085 no longer cuts its row in two, which stopped a node's export.
  A typed host or login word taints no session, and a retired key's word is read as on the push road. This host's own
  logs carry its mark under any earlier kernel name.
  Any error in publish stays one line of the tick, an interrupted write leaves no torn session secret, the ref and the
  host-shaped dial words carry the fleet's name for the host, and a pull excludes `.publish-secret*`
  (`tests/usage-report.sh`).
- S7 intake and staging fixes: intake labels keep only the six known issue kinds, preserving other row metadata.
  Intake-state repositories expire by their newest valid `since` or `reconciled` timestamp on both publication roads.
  Normal fleet staging replaces typed publisher-host fields before its first record check, retaining safe
  measurements when the hostname contains a confidential word; SSH hostname handling stays unchanged
  (`tests/usage-report.sh`).
- S7 privacy follow-up: fleet publication uses a strict text fence and replaces its typed host fields with
  `common.own_mark` of the normalized hostname, matching the records ref's neutral identifier. SSH exports retain
  their existing hostname exception. Published projects resolve to their longest registered repository key,
  preserving nested repositories and dropping unresolved projects (`tests/usage-report.sh`).
- S7 check follow-up: snapshot publication has its own helper, keeping the tree builder below the quality gate's
  100-line function limit while preserving privacy checks, retention windows and rejected-record counts
  (`tests/usage-report.sh`).
- S7 publication follow-up: node exports include dial changes through the existing typed limit fence; fleet publication applies their 14-day window. Gate caller paths are stripped while plain labels stay.
  CI snapshots and individual themes expire by their recorded timestamps; review logs keep their separate eight-day
  window (`tests/usage-report.sh`).
- S7 review fixes (2026-12-28): direct `usage-report publish --export` retains taint atomically under the export lock;
  asks and overrules both join eight-character producer ids to full session ids on push and export, including retained
  taint. Record windows use the newest row/round timestamp. Malformed persisted HMAC secrets refuse publication,
  and ops/CI budget accounts publish anonymous summary lists with no login keys (`tests/usage-report.sh`).
- `records_publish.py` (evolve-any-node-build S7 fix round): unknown limit shapes drop their `word` except `*`,
  so partial installs and retired keys cannot publish a login. Themes keep validated PR/commit ship references
  (including `PR 7`) and explicit nulls, dropping file paths and scalar shipping text (`tests/usage-report.sh`).
- `usage-report` (evolve-any-node-build S7 fix round): an asks ledger's eight-character session taint now fences
  matching full session ids in every node export, including run records, manager/launch metadata and dispatch logs.
  Upgrading digest-only `.pushed-sessions` backfills prefix taint before accepting open asks rows, retaining it after
  the source CSV ages out (`tests/usage-report.sh`).
- `usage-report publish` and `lib/records_publish.py` (evolve-any-node-build S7): builds this host's fenced, closed-key,
  windowed copy of its usage day files and record logs (14-day window, 8 days for `review-gate.jsonl` and
  `build-review.jsonl`) and pushes it onto `refs/regatta/records/<host>` through `dispatch-queue records put`
  (`usage-report tick` publishes at most every 6 hours; day's first push is a root commit, later pushes the same UTC day
  sit on it; prints raw and compressed sizes). Usage day CSVs drop `title` and `account`, normalize `project` to its repo
  key, and hash `session` with a host-local HMAC secret. Ops, intake, asks, gate, fence, CI and Evolve logs join
  `record_sources`, node export and `record_taints`, with place-less classes cut to their closed key lists and judged for
  confidential words before keeping (`tests/usage-report.sh`).
- `step-report` says who moved each stop on and when, and gives the window's verdict (queue-root-cause S23,
  `lib/step_verdict.py`): the stops by gate and by mover, those moved on from the very commit they stopped at, a person's
  moves by week, candidate doubles, runs by who started them, and the wait between a step's runs, a machine's and a
  person's apart (G2). The verdict is `pass`, `fail` or `unread` with why, its numerator, denominator, gates, coverage and
  window. `--json` holds every goal's key from now on, null with a reason where a later step measures it. In the timeline, a line that
  names its lease is no longer judged by an earlier claim, and a landing that ended while a launcher's own work ran keeps
  its late result.
- `step-report` counts what became of each doc step first put in the window (queue-root-cause S43, `lib/step_outcomes.py`):
  merged into main, by GitHub's time or by when the queue saw it; not merged, by where it stands; merge unknown, by why;
  who answered it; whether a person moved it. All of it is read from the moves log's own lines, with no git and no GitHub. A
  line whose step's doc is in another confidential scope's repo, or in one the registry cannot place, is left out and counted.
  Its fence now takes a confidential scope's absolute entry outside this host's projects folder by every tail of its path
  bar a bare `*`, in every input: such a line read as open before. An open repo with the same name as the tail now reads as the
  scope's, and one in a folder of that name is left out as `conflict`. A capture also keeps what a landed proof says on an entry's departure
  (`proved`), whose answer a wake carried (`answered`), and that a line's step was cut (`cohort_out`).
- backlog-flow S6 (2026-12-18): `day-report` (`lib/day_backlog.py`) gains the per-repo backlog bound line from the desk's
  `ops-verdicts.jsonl` (`event: bound`, read on the desk's host via `roles.desk` or `lighthouse/ops-host`, locally or over
  ssh through the fenced peer list, matching `ops_bound.line(row)` with `unread` printed as `unread`, never 0, and
  flagging passes stale past 3 h or over bound two passes in a row), plus beside it the filer's counts from
  `bug-filings.jsonl` across this host and open ssh peers (`not_here` by reason, own-diff class B, comment-left findings,
  and per-`(repo, branch, key)` refusals judged unfixed via `todo_gate.paths_patch` against the branch or landed PR head,
  null/missing patches unread). The desk keeps no row for a confidential or guarded repo and their private
  `<git-common-dir>/claude/bug-filings.jsonl` files are never read, so both are normally missing here; a stray row for one
  is counted and never named. `lib/day-report.html` renders the Backlog section.
  Cases: `tests/day-backlog.sh`.
- `trim judge` and `trim advise` now blame a thinly read new cohort's escapes floor only when it is also worse than its
  reference — the old cohort, else the four-week baseline (overhead-roi S14, D6-A). A crossed floor at or below its
  reference blames nothing, and a loosening with no readable reference reads `thin`, without masking a failing
  sub-`min-n` `landing-s1` rail, which still waits out the rework tail. A new cohort with no landing read stands on its
  own floor, the weeks' Traps alone, against a reference read per landing, and on the weeks' whole rate against another
  week rate; only that last comparison, its own floor not over the rail, can show a tightening improved its rail.
- `landing-report` judges G3 from both ends (`landing-g3-evidence` S1): keeps each activity row's `id` so same-second
  ordinary pushes stay apart, judges ordinary pushes alongside timeline force pushes with the same check proof and patch
  comparison, fetches missing edge heads by SHA from `origin` into the scratch store with the caller's git settings
  without writing `--repo` (retrying without any SHA the remote refuses), compares patches for every edge (not only
  proven-green ones), and prints `low` (rounded down) and `high` (rounded up, only where every landing's push log proves
  whole and matches the timeline's force pushes; else naming the PRs) beside S10's force-push `at_least`, setting
  `value` to `met`, `missed` or `unknown`. `ask()` reads `X-RateLimit-Remaining` and `X-RateLimit-Reset` from the
  refused reply's own headers before falling back to `rate_limit`.
- `hooks/attention.py` gains the `gate` channel (`GATE_KINDS`: `manager`, `deliverable:sent`, `deliverable:doc`,
  `deliverable:keel line`) for `StopGate` events from keel's Stop hook. `bin/interruptions` counts only those four
  labels on a row of their own, outside the total like `relay` (`repeat` already counts the block), ignores unknown
  kinds, keeps row text blank, and fences each row pathlessly as a `relay` row (stop-gate-redo S1).
- `usage-report`'s export carries a run record's `put_at`, `why`, `work`, `fix_round` and the links between the runs of one
  piece of work, and the export, the push and `trim`'s own reads take these and the sizing stamps of review-gate,
  build-review and the lander through one set of validators: closed words, counts, references and digests, unknown as
  null (work-sizing S9). `trim`'s pull requests carry their head, their repository and a `(code, tests)` pair, null where
  GitHub's file list does not prove it. A build that ran on an exporting node now has its put time from that record, so
  `trim`'s overhead report reads more landings' wall time; a record sent by a
  fenced session names it as `skipper`, no longer by its id, so its landings leave `trim report`'s G2; a
  skipper's share priced before it was fenced stands. A GitHub answer without a pull request's file list no longer stops a
  collect, and takes no size the ledger already holds. No other figure moves.
- `day-report` reads the host from the card of a landing that waits for room (`queue-no-room`, wharf-runs).
- `knowledge-numbers` G6 leaves out `keel open`'s approved plans: a plan ready to build is no open doc (keel-approve-split S1).
- `step-report` joins the queue's moves and the attempt receipts into one timeline a step (`lib/step_timeline.py`,
  queue-root-cause S22), which every later measure reads: a run counts from its confirmed receipt alone, a stop once however
  many records say it, and a wake ends a stop only where nothing shows that it came to nothing. The report prints the
  window's runs, failed starts and stops; `unread` and `unseen` count what the logs leave unknown.
- `step-report capture` (queue-root-cause S21) saves a dated copy of what a scope may read of this host's queue events and
  attempt receipts and of the moves log, with who took it, its bounds and the audit's word, no free text in it: beside the
  logs, or in a confidential scope's own `.git`. `install.sh --schedule-captures` takes two a week, off until someone runs
  it. The report takes `--since`, `--until` and `--days`, joins captures from any number of hosts into one row a line,
  leaves out lines whose copies disagree, and says whether the window is complete and, by count, which writers are missing.
- `landing-report` gives G3 the evidence GitHub states directly (landing-conflicts S10): every force-push event of a landed PR,
  once, with whether the head it replaced was green (each required context with one whole attempt that succeeded in a second
  before the push) and, with `--repo`, whether the patch changed. `at_least` is the unchanged ones over every landing, a lower
  bound; G3 itself stays unknown, and each edge that proves nothing is counted by reason. `--required` names the contexts, else
  pinned main's `.github/main-protection.json` does. Where GitHub's hourly request limit is spent, the report waits for the
  stated reset and goes on.
- The statusline's `asks N` leaves out a repo that helm's poll last scanned over an hour ago (`asks.json`'s `scan_t`): a poll
  of some repos keeps the others' rows, which are no fresher for it (asks-json-empty-poll).
- `day-report` leaves helm's records (`ship`, `step`, `job`, `jobs-day`; queue-issues S5) out of the logbook's opened,
  closed and open counts, its open machine issues and the week's completed issues.
- `usage-report` and `overhead` read a build loop's `kind: early-redesign` lines (early-redesign S16) as lines about one
  round, never as a loop.
- `landing-report --repo DIR` names what drives the re-test and tier 2 (landing-conflicts S9, R8): `retest_by_state` says
  how often pinned main's own rule fires at each k for a merge that is clean, conflicts in CHANGELOGs alone, in other lists,
  or for real; `retest_triggers` lists every path that alone fires it for every module, behind an earlier same-module reason
  too; `tier2_paths` gives the ten paths that lead driver conflicts at the week's k. A re-test that cannot be judged is unknown
  for its landing alone, and exits 2.
- `step-report` (new; queue-root-cause S20) reads the queue's events, moves log and attempt receipts through one fence
  (`lib/step_report.py`): each line's owner by its store, repo and spawn marker, a line whose owner is unknown, ambiguous
  or disputed counted and left out, a confidential scope's lines read by its own name alone. It prints counts only, for
  now; the measures follow in S21 to S27. An absent, torn or malformed registry is refused (`tests/step-report.sh`).
- The day report reads `ops judge`'s close of a bug whose code is gone as a closer's, not as nobody's (issue-loop S28).
- The day report reads `ops bound`'s close of an unseen bug as a closer's too (backlog-flow S3).
- `trim report` says under its Scorecard how many drawn arms that did not start their build were drawn again, by cause and
  by arms (wharf-runs' `dispatch-queue rotation redraws --cached`, this host's last fetch; queue-root-cause S37), since
  those assignments are not random.
  A queue that does not read, or a wharf-runs without the verb, is `not read here`, never a zero; a confidential scope's
  report leaves the line out (`tests/trim.sh`).
- attended-review-split S11 (2026-12-24): a review-gate line of phase `attended` counts as no landing's review in
  `usage-report`, `trim` and the fix counts. The weekly review-economy line pools these loops in its escapes, classes and
  spend, and says how many there were.
- issue-loop S36: `day_fixed` credits an issue to the newest proof of its closing cycle, since one that several writers hold
  gets a comment from each before the last of them closes it.
- issue-loop S35: `day_fixed` reads a closer's comment without the marker lines a topic note ends in, so a stall whose class
  moved stays `moved on`, out of the fixed share.
- `knowledge-numbers` counts the layer's checkout by `atlas/layer`, no longer by the overlay's root; an overlay without
  the key gets G4 and G5 as not measured (coding-scope S4).
- `landing-report` imports the core where it finds one, so its own gh skips the gh gate once a launcher puts one on
  PATH (vendor-github-parity-redo S9, R4).
- review-quality S1 (2026-12-20, R7): `usage-report`'s `fence_records` (push), `export_jsonl` (node export) and `pull` now strip
  host-local finding prose (`items`' `claim` and `members`, `pairs`' `a` and `b`) from `review-gate.jsonl` after running the confidential fence
  on the full row, keeping counts, locations and hashes on the fleet roll-up; a pull skips a record that is a link there. `tests/usage-report.sh` has the cases.
- `crew-report` counts the typed minutes of every host the transcript mirror holds, through the core's
  `mirror_transcripts`: a session under another username, or a Linux home, lands on its repo's row; a confidential
  scope's mirror is never read; `--this-host` reads none. The header names the mirrored hosts, and a new
  `unmirrored_interactive:` line names each host whose interactive calls are in the cost with no mirror here, so no
  minutes (evolve-mirror-readers). A confidential scope's node is `(confidential)` there, and `(confidential host)` in
  `usage-report`'s open surfaces, by the first label of its ssh alias too (`fort` of `agent@fort.<net>`).

- `bench/decisions` and `bench/sessions` (Jev gates split S18): store and pass unresolved absolute memo paths and last
  assistant cwds to `bin/jev` with S17 prior claims (preserving main's guarded declarations, old-row fallbacks,
  eligibility filter and label-only prompts); `collect.repo_of` resolves subfolder and worktree cwds via `jev.named()`.

- `usage-report` and `overhead` read a verifier's head whose path and `[S1|S2|S3]` tag sit on two lines, and one that
  names several paths, with the severity `build-review` reads. Until now an S1 or S2 written so, which main already had,
  was counted as no escape (s9-defects; the suite compares the two readers).
- redo-remedy-flip (2026-12-23): `day-report` shows a run that ended `remedied` with exit 0 (park-prevention S3's Claude
  remedy, its hold cleared) as done, its step back with its builder, not as a failure. `day_report_cases.py`.
- scope-host-names (2026-12-23): the day report reads a branch under a stand-in host word as the owner's only where
  every host's records were read, since the word hides which host made it.
- `day-report`: a done build whose launch was refused (parked with no hand-over) reads `done`, no longer
  `done; its landing handed over` (handover-switch-off; `tests/day_report_cases.py`).
- `trim report` prints "Bug fixes by arm" and `--json` carries it under `fixes` (fix-odds S2, `lib/fixes.py`): for each
  builder arm, the fixes drawn, landed on the first try and at all, held or capped and why, S1 and S2 findings and fix
  rounds a fix, median build minutes and cost (list and effective), and those that came back within 14 days. Runs that
  never started stand apart, a fix another arm finished is not landed for the arm drawn, and fixes a person pinned are
  outside the comparison. `trim collect` keeps one `unit: fix` row a fix; the vertical's new `sources.issues` (`logbook`
  or a JSON file) says where a fix's reopened issue is read.
- `usage-report tick --export` keeps how a run was cut short (a usage limit, a sign-out, an API error, a requeue, a stop,
  never started, a vendor start refused) in its run records (`end_reason`) and dispatch logs (the watcher's `ended session` line), as that fixed
  phrase alone, never the text around it, and whether a vendor's run committed its build (`built`): trim's bug-fix table
  reads a node's cut runs from them.
- `attention.py`: a row from a confidential scope (its cwd, the session's project dir or the writer's own folder), or one
  whose scope cannot be told (a torn registry, a judge that raises, a git that gives no answer), keeps `(confidential)` for its `detail`; the rest of the row stands, so
  `interruptions` counts as before. An unattended run's refusal waits on none of it: a child of the hook writes the row.
- `usage-report` and `overhead` read a build loop's early signals (`kind: diverge-early` in build-review.jsonl,
  early-redesign S5) as they read its `diverge` lines: attributed and fenced as their loop is, never a loop of their own.

- `trim`'s `gone_hosts` matches only commits made before a yard node's setup wrote `<login>@yard-node.invalid`
  (2026-12-22): that address names no host, so a later landing from a deleted node stays in the unjoined share, unnamed.
- `trim`: a builder run that ended `red` (its check red after the free build's one fix turn) or `no result` counts as its
  arm's failure, as `failed` and `cap` do (pipeline S2's new ends; `tests/trim_argon.py`).
- `day-report` reads the host off the queue's out-of-memory card, as off a silent host's (memory-refusal-silent).
- `crew-report` recordings: a written note (an `audio:` naming no audio file, or `source: written note` with no
  `size:`) is no recording; the new `notes_by` key (default `[]`, everyone's) leaves out a note whose `by:` names
  someone else, a note with no `by:` counting, and the Recordings line says how many it left out; a `notes` folder
  or audio file the process may not look into no longer ends the report (said, or counted by `size:`), and notes
  that cannot be read are counted there too.
- Asks' overrule fixture follows its existing interruptions/corpus scan through committed memos in workflow
  `records` directories outside `docs/`, checking both ledger entries and their proven answer dates.

- `crew-report --publish` hands its files to lighthouse's `publish` with `--dest drive`, as `usage-report` does:
  under launchd the network-volume copy never landed and waited in the queue every week.
- `day-report` (issue-loop S22): reads open non-bug logbook issues (paginating `-label:bug` past 100 open items) and
  lists silent machine-class outages still open (`machine_open` in JSON, Markdown and `lib/day-report.html`) from
  lighthouse's `lib/issue_classes.py`, with San Francisco times, confidential scopes, guarded repos and unread-host rows
  counted and never named (and tracked in `sessions.json` for older-day rejudging), and unavailable sources marked
  `unread`, never zero. A card whose repo no fence here can judge (none named, or one neither
  listed in the registry nor cloned here) is counted as unread too; a list that changed while it was read is `partial`. A class-module path that cannot be inspected leaves this source unread without stopping the report.
- idea-entry S3: `trim report --json` emits the Size block and per-arm priced vendor token stats as JSON (with landing
  count, newest sized landing date, band medians for list/effective cost and wall minutes, overhead slot-hours, and per-arm/vendor
  breakdowns, excluding fenced rows and unpriced vendor rows from dollar medians); `trim report --write` also writes
  `size.json` beside `report-<date>.md`, and read-only `trim report --night` falls back to a pulled sibling host's
  night ledger when the local host has none, naming that host on stderr. An arm-less landing whose vendor spend is
  unpriced counts as that vendor's in the per-arm rows, never Claude's.
- `trimlib` and `usage-report` follow the core's unified `shared_yard` rule: a confidential scope's
  shared-node yard named in its `berths` and positively known as shared on this host stays unfenced
  regardless of `fence` (dedicated nodes and folders without `ssh` remain fenced).

- `landing-report --repo DIR --main REF --pair BASE OLD TIP` exposes isolated plain and pinned-driver
  replay records (repeat `--pair`). Git 2.43+ is required; source refs, index, worktree and objects stay
  unchanged, missing commits or root trees stay unknown, and merge errors stay unread. Temporary trees and
  driver state are removed after reporting. Keel reads the supplied triple and its companions through scratch commits;
  peer discovery stays inside the pinned snapshot even beneath another checkout. Replay tests skip when
  optional peers are absent, preserving observation coverage. Version probes also strip inherited Git
  tracing before the first subprocess. A driven merge sees ours' `docs/` on disk, as a clone does, so a
  set keel cannot merge keeps its entry conflicted; a conflict naming no path reads as a conflict, not
  unread. Driver commands come from pinned main's own `driver_line`, preserving its union/text fallback
  on execution errors; older helpers leave unsupported Keel or traps attributes unconfigured, as a clone does.
  They start under the reporting process's own interpreter (PATH's where the temp root holds a colon), so a version manager's `python3` shim that needs the
  real HOME cannot turn a clean merge into a conflict. Verdicts use git's default conflict style, a clone another
  user owns is read where the caller's effective `safe.directory` trusts it (includes and `GIT_CONFIG_*` too), and a
  merge past its limit, or a replay ended by SIGTERM, SIGHUP or Ctrl-C, takes its drivers, their temporary files and its
  scratch folder with it; the signal is noted, then acts once the folder is gone. Pinned
  files ignore the commit's export attributes and the host's system attributes, and drivers that cannot start are refused,
  as are a tree entry that would write outside the scratch folder and a damaged blob. A partial clone is never fetched
  into on any git from 2.43, and a missing blob under `docs/` in any of a driven triple leaves that replay unread.
- `landing-report --repo DIR` replays each of the window's landings as if checked 1, 2, 5, 10, 20 and the week's own k
  landings behind main: G1 and G2 are GitHub's plain conflicts, G4 the conflicts the pinned drivers leave, less patches
  that edit only what the window added and conflicts no driver leaves to read (the publish allowlist, a directory rename
  split). Whether a patch edits only the window's text is read from git's own diff3 merge, whose commit-id labels tell its
  regions from an example of a conflict in the file. A file added to a folder the window made by a move is the window's too.
  What a driver alone holds beside such an edit still counts: the drivers run again on the patch without that edit.
  A landing counts only where main proves its range (one parent each, the PR's own
  first and last author times); a missing one keeps its place in the k count and in the total. Every rate carries its
  judged, unknown and total, and is null with nothing judged. `lag` is a patch's main commits behind at landing, `window`
  the landings in the 60 minutes before a merge. One replay that cannot be read counts unknown, and a clone
  whose history is cut leaves the measures unknown: the report still prints, names why and exits 2 (before, one ended it). G3 stays unknown.
- `landing-report`: a driven conflict's `name~<commit>` path is the name its own tree holds; a damaged companion doc, or a
  missing link on ours' side, leaves the replay unread instead of reading as deleted; `docs/` is kept on disk between
  driven merges and only its differences are written (about 0.8 s a merge from the second on, 4.5 s for the first).

- `trim collect` makes up to three attempts per PR search page on GitHub 5xx responses,
  with 1- and 2-second backoffs, before leaving the collection unanswered.

- coding-scope S7: `knowledge-numbers` reads the Course and Wharf goals' entry docs from the records' checkout,
  atlas's `atlas/records` key (`ATLAS_RECORDS` overrides), first, then the counted checkout's `docs/`; the
  counted checkout, whose code tree G4 and G5 read, is unchanged.
  `crew-report`'s added docs leave out a commit carrying `Records-moved-from:` (a move from another repo, written
  before it), and the decisions corpus reads the files such a commit adds as undated.
  With a path scope on the trailer (`-- docs/ :!docs/<step>/`, the core's `moved_scope`; logbook issue
  [moved-trailer-scope]) only the files it covers count as moved in: the same commit's own new docs are added in their
  week and dated by the corpus. With no scope every file the commit adds is, as before.

- `interruptions --scope` selects transcript folders and memo files by full member checkout
  paths before opening them, so another repo's transcripts and docs are never read, and rejects
  basename collisions (a flat archive folder that also holds a repo outside the scope, or a live
  folder, worktree folders included, of two registered repos whose paths slug alike, is omitted:
  `partial` in JSON, exit 0; so is an unreadable transcript source). Two same-named members share
  their archive; a linked member's archive is found under the name atlas files it by, and a member
  inside another repo's checkout takes none of that repo's worktrees. A member's transcript keeps the
  post-filter's rows, a session that moved to another repo or started in a member's subfolder
  included; lines written under another confidential scope's cwd are skipped unparsed, bar the
  answer to a question asked here. A session started outside the members that moved into one is no
  longer read. The shared logs no repo owns (the attention hook's monthly file, sessionpipe's
  outbox, dispatch's run records) are read and each record judged by the core fence, as before.
  `--timeout SECONDS` (none by default, at most 3600) bounds collection in a child, keeps completed
  fenced channels, marks a timeout partial in JSON and text (exit 4) and stops the worker's process
  group, on macOS too. Unscoped runs are unchanged.

- `crew-report` tells the owner's hours (crew-report-hours-tally, 2026-12-29). A launcher's prompt is judged by the core's
  `transcript.machine_start` too, so a skipper relaunched every 15 minutes, a merge run or a probe makes no owner time, nor
  do prompts under a second apart in two sessions. A new `replies` column adds the time spent reading the reply a prompt
  answers. Under the table: the week on one clock, the config's `overhead` projects spread over the others, and its `lines`
  (name, target, projects or scopes) against their targets, "not measured" where nothing measures one
  (`tests/crew-report-hours.sh`).
- `asks` strips browser-instruction blocks before its sieve and downstream model, theme and matcher inputs,
  including saved digests, match retries and baseline corpus replay. Long browser blocks cannot crowd the ask
  out of the model's length limit. Dispatch merge-run prompts read as machine through the core's shared rule.
  Browser-only saved turns stay out of owner counts and model calls. Saved and live forms share a normalized
  prompt ID: a raw-text row an exact replay names is rekeyed, keeping its model label, match and theme; a
  timestamp alone never aliases two turns. `golden add` resolves the IDs `run` emits from a saved browser turn. `baseline` merges model labels into its
  cache row by row, asks again a cached row with dimensions and no target (its dimensions too), and never sends
  a row the gate's own rule would refuse (a guarded repo's, or a confidential scope's once `evolve.ask` is off
  Anthropic): such a row keeps the sieve's stand and caches `{}`.

- `landing-report` links merged PRs' runs through commit-list and push-activity heads, with one Actions
  search per distinct SHA. Cursor paging rejects repeated activity ids or cursors; reused refs, fork PRs,
  missing or partial activity and capped commit lists remain explicit coverage counts. Ref-reuse exclusion applies
  only between base-repository PRs, so a fork's runs survive a same-named base branch. Head sources retain
  their stated sides and clocks without inferring visits; G1–G4 remain unknown.

- `landing-report OWNER/REPO --since ISO --until ISO [--json]` reports merged PR facts (PRs into the default
  branch GitHub states) and their retained Actions attempts. Missing fields, tied timestamps and coverage gaps stay visible; G1–G4 remain
  unknown until replay and direct replacement evidence are added. REST paging rejects repeated run IDs,
  including partial page overlaps, before reporting counts. Each rerun attempt is read from its own endpoint,
  attempts created after `--until` count as `after_until`, and no completion clock is reported (runs carry none).

- Day-report joins short builder row names (`-gpt`, `-agy`, reserved `-cc`) to their base hosts alongside legacy names, using the core table.

- `day-report` (S20 landing review 2): the TODO drain's FETCH_HEAD proof compares URLs as git writes them
  (no `user@`, no trailing `/` or `.git`), so an ssh or insteadOf origin vouches for a quiet repo's main again.
- model-aliases: `usage-report` prices Opus 5.6 and Sonnet 5.6, reads an id without its context suffix (`[1m]`), and
  prices an unlisted id at its own family's newest row instead of Opus 5's, still naming it in the report.
  `trim`'s rows gain `arm_served`, the exact ids behind an arm asked by alias, and its Scorecard counts them per arm.
- `day-report` (S20 review): launching-session fence dependencies survive exclusions and missing owner usage;
  historical issue fixes query their PR repositories through the existing fence without adding daily session rows.
  A finish with no recorded end uses its recorded `max_h` (16 hours by default), with the report's one-hour grace.
- `day-report` (S20 fix round): a typed finish joins its recorded launching session to a vouched owner session,
  including cold and warm handoffs that end before the merge. A bare `typed` label still proves no person;
  the launching session remains a fence dependency. TODO freshness also requires FETCH_HEAD's main URL to be
  origin's, as well as its branch and tracked commit. Cases use the real session → run → merge order and cover
  rider and duplicate proof collection and marks-only tokens.
- Work families (work-sizing S17): a copied review or rotation receipt links only its first stretch; later rounds need
  their own run record's receipt. Waiting draws keep disputed ids, and a forge alias proved by the merged head admits
  every finish under that name, including conflicting ones. Unresolved landings remain in the family's gaps.
- `day-report`'s landing review (S20): the word `typed` in a finish record is no person by itself (a session
  may launch `autofinish-run --by typed`), so a typed landing reads only through its launching session (the fix
  round's join above); ops' rider (`Closed on proof with …`) and duplicate closes take their lead PR's road;
  a task run whose reason merely quotes an issue is no fix evidence; the TODO drain trusts FETCH_HEAD only where it
  fetched main to the ref's own sha, reads move records from main's tip, and says once per repo where a landing did
  not read (no GitHub remote included); a token made only of `._-+` no longer hides a row.
- `day-report`'s completed issues join a session's `Issue:` dispatch through its run's own reason to its branch's
  merged PR (no PR body carries the brief's line), and a run naming the issue whose PR did not read keeps the owner's
  hand off; stalls_tick's multi-word class moves read `moved on`; ops' re-close after its own reopen follows the PR
  its current proof names; a folded `/finish` span running long past the merge reads `unplaced`, not typed; and a
  PR whose landing is not on main is skipped, not read as a failed drain attribution. An S6 reason naming the
  logbook by its bare name joins too, while a brief that only quotes an `Issue:` line does not; the owner's hand is
  read only where every host's records read and no pushed commit closed the issue; and the drain reads the repo's
  configured main (`.claude/workflow.json`) and says unread where that ref was not fetched since the day ended.
- node-sweep-starved (2026-12-13): `usage-report tick` takes a non-blocking `.tick.lock` per host so overrun
  ticks never stack, lowers its CPU and I/O priority in-process on Linux, and `install.sh --schedule-usage`
  sets `Nice=15` and `LowPriorityIO=true` in the scheduled plist.

- `day-report`'s completed work counts only fixes: a closer's disposition (superseded, a class moved, an
  episode reset, no longer read) or a not-planned close reads `moved on` and stays out of the fixed share. A
  merged PR is an issue's fix only on fix evidence (a closing keyword, its run's issue reason, ops' proof, the
  backlog's `bl-bug-<n>` topic), never a bare mention. A finish that stopped short of the merge, or whose
  record has no end past STALE, credits no landing; a typed `/finish` and the owner's hand are read only where
  every host vouches (a host found unasked late, or one a span session on the branch ran on, included); an
  issue's or TODO item's text naming a host the fence holds or a guarded repo (a punctuated name such as
  `_notes`, or one inside a longer word such as `_notes.git`, too) is never named. A yard landing reads
  `unplaced`: the yard writes no run record the report reads.
- `interruptions` documents when a move preserves an answer's proven date and when it may establish
  a new date, including re-dated memos and changed old answer boxes.
- `trim advise` judges its `escapes` rail relative to a standing change's `old` cohort or the four-week baseline before
  it (overhead-roi G5; `rework` and `landing-s1` keep their absolute bars), holds nothing back and tightens nothing when
  `escapes` has no cohort to compare, and prints confirmed S1/S2 apart from Traps in the considered list.
  The baseline uses four complete UTC merge weeks: Traps recorded in the change's week cannot raise its baseline,
  and a week inside the escape line's span with unread Traps stays unread, while a week before the line's first
  (an old standing change past its 52 weeks) is no comparison and holds nothing back; a change of some bands reads a
  baseline of those bands' landings alone (none under min-n: the line's week rate covers every band). A night whose
  `trim judge` was not read treats an escapes rail above its bar as unread; one whose judge could not read the limits
  files' git history (no limits checkout included) while a host reads its file default does too, though a standing
  change whose new cohort got worse still tightens first. The comparison is like with like: a week rate that counts unread
  landings as zero is no reference for a new cohort read per landing, and both cohorts leave out the change's own
  week (its Traps may be recorded on either side of the change). A judge revert R14 holds through the list's own window
  (read from the entry's own age where its hosts carry no `days`, the file-default road) waits and holds the
  loosenings, as a printed revert does; a night's landings past its time are not judged.
  A new cohort with fewer than min-n landings stamped per landing reads its floor rate (unread landings
  as zero escapes)
  and is blamed only as overhead-roi S14's entry says; the
  old cohort and the baseline never take it, and a floor below the old cohort never reads as a tightening that
  improved its rail. In `trim judge`, an escapes rail with no
  cohort to compare masks no other rail (a landing-s1 revert still fires) and only keeps a loosening from `held`.

- `day-report` excludes finishes that never started, keeps newer valid landing evidence ahead of old
  typed attempts, and requires fallback typed sessions to cover the merge. Completion joins include
  permitted active repositories outside the TODO registry and normalize GitHub repository identities.
  Markdown completion rows now distinguish done TODO items from moves to the logbook.

- `day-report` fences each removed TODO item's full text before displaying its shortened title, and
  includes late-discovered unread hosts when judging absent fix records. Automatic `ship`, `tidy` and
  `brief` landings count as unattended; branchless typed `/finish` and `/finish --here` use matching
  repository and recorded-branch evidence.

- `day-report` fences decoded completion fields and withholds historical completion pages when their
  session or host dependencies cannot be validated. Delayed closures retain fenced typed `/finish --here`
  evidence; current closer proofs stand independently of optional PR links, and merges before a reopen
  cannot credit a later closure. TODO drain attribution also verifies earlier rebase-landed commits
  through their introducing PR and main's ancestry.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- `day-report` lists completed issues and main's TODO drain by start and landing road, with an unattended
  closure headline and the preceding week's share (issue loop S20). Qualified issue references, merged PRs,
  closure proofs and retained run records supply the joins; missing or ambiguous evidence remains unplaced.
  Fenced fixes count without names, and historical session and host dependencies follow the report's taint checks.
  Typed `/finish` evidence matches the repository as well as the branch, so another repository's same-named
  branch cannot change a fix's landing road.
  A finish that stopped (its closing line waits, or it ended before the merge) proves no landing; the board's
  passkey land reads typed, autofinish-run's default `override` (a skipper's or the sweep's launch too) unplaced, and a
  typed `/finish` counts only through the launch join above. A build that lost its claim keeps the
  owner's hand off its branch, as does a launcher's record-less session on it, or one the fence blanks on a host
  never read; a builder login's records (`<host>-codex`) vouch for that login alone. Only the
  owner's login (`helm/mention`) is the owner's hand; a closer's proof is its writer's own form (the queue's sweep,
  `Cleared …:`, ops' budget "Superseded by #", helloworld's `Published:`, main_check's closing body line, deadman's
  post-close comment), so the owner's own words never read as one, and ops' "Closed on proof:" whose PR did not join
  reads unplaced (unread when the PR is outside the fence); stalls_tick's class-moved and reset closes are
  closers' too. A typed `/finish` under an AI title is read from the finish skill's span on the branch; a lander's fix
  round says nothing of who started a branch; the owner's hand is read from absent records only where the branch's
  own host was asked. An
  issue with no `Repo:` line is judged by its text, not fenced whole; a foreign PR only quoted in a comment spoils
  no join. The drain reads registered repos cloned on the host, lists no drain repo's PRs, and says unread when
  the registry is torn.

- Scoped discovery retains explicitly named physical members reached through unregistered links in the projects
  root, preserving configured project names, totals and memory mapping without listing unrelated targets.
- Scoped knowledge-numbers also discovers checkout links registered beneath the physical spelling of a linked
  projects root, retaining configured project and memory names, totals, pruning and confidential fence verdicts.
- Scoped discovery matches physically named members to registered checkout links outside the projects root,
  retaining their project rows, totals and memory names without listing unrelated folders.
- Scoped knowledge-numbers retains members named by their resolved path beneath an aliased projects root,
  keeping configured paths for discovery and memory-name mapping without listing unrelated folders.
- `knowledge-numbers --scope` discovers projects and memory names through member roots and their ancestors,
  leaving unrelated project folders unlisted; a member no path leads to is counted on stderr. Its interruptions child now has a deadline below the outer timeout;
  completed counts survive the collector's timeout and are labelled partial, D-items and trust dialogs as not read.
- `knowledge-numbers` gives `interruptions` 900 s, as `asks` does: reading each document's history before its
  moves took the memo channel to about 4 min warm on a loaded node, close to the old 300 s cut.
- The decision corpus dates a pick or answer first filled in at a followed move at that commit, and refuses a
  followed rename whose destination the whole commit pairs with another source.
- The decision corpus dates a D-item first added in the commit that moves its document at that commit,
  and a `git log` cut mid-entry ends one document's history instead of the whole memo channel.
- The decision corpus never follows a dated memo renamed to another date (`embark-2026-11-23.md` to
  `embark-2026-11-30.md`): the new memo written from its sibling's template starts its own history.
- The decision corpus detects renames before filtering deleted sources to Markdown, so moving a
  record to a non-Markdown path no longer leaves a separate document's initial dates unknown.
- The decision corpus checks followed renames against the whole commit's source pairing and the
  parent's decision document. A deleted brief, an excluded template or a source moved elsewhere
  starts the new document's own history, preserving its recommendation and answer dates.
- `asks` skips undated interruptions before collecting overrule weeks or replaying answer acceptance,
  including all-history (`--days 0`) reads, while retaining dated answers.
- `crew-report` judges the checkout git finds above a node's anchor as registered under any spelling of its
  registry key: an open repo registered by its absolute path no longer gets a confidential scope's exclude line
  and named report.
- `crew-report` asks each confidential scope alone whether its glob takes an unlisted checkout, so an open
  umbrella scope (`"*"`) listed first no longer leaves the glob's project, one not on disk included, named.
- `crew-report`'s census reads a registered checkout that is not on this host as having no worktrees: one
  confidential scope's repo checked out elsewhere no longer costs every scope its row and node report.
- `crew-report`'s glob census prunes a folder's children by name before it reads any, so a link elsewhere
  (into a hung mount) is never stat'ed, and never follows a link; with no link followed it meets no cycle.
  A link the glob could take is a suspect, never a census failure: its path, its target as the link names
  it and that target's worktrees (git in a child abandoned after 10 s). A suspect inside a folder the census
  read (a checkout's `.env` link) costs nothing; any other makes each project near it its own unattributed
  row, in no node, and no node report is written into it, while the rest of the census stands. A census that
  still fails fences by text every project a confidential glob could reach, so a project only the census
  would have fenced is never named. A glob's own folder name (`client-[x]`) and a folder above a literal
  entry are walked. git's paths are read as bytes (`worktree list --porcelain -z`, NUL-split).
- `crew-report` judges registry keys by folder without resolving them (a key that is a link by what it
  names), once a run. It refuses a node whose anchor sits in a registered open repo's outside worktree:
  the exclude line would go into that repo's own (issue [crew-report-wt-top]; crew-report.sh's "anchor in
  an open repo's outside worktree" case).
- `crew-report` takes a scope's roots from its checkouts and worktrees alone, so an open project
  holding the transcripts archive stays named; a checkout git cannot list fails the census.
- `crew-report`'s glob census stops at a matched checkout and counts folders only; a census that
  still cannot be read keeps each confidential project its own unattributed row and open projects
  named, writing no node report. It keeps a match inside each nested checkout, runs
  worktree discovery under ceilings at the projects folder and HOME, and the week's census (failed
  or not) judges the node reports.
- `crew-report` matches a relative scope entry against relative keys under the projects folder alone,
  never an absolute path, and no entry against a relpath that climbs out of that folder (a linked temp
  or projects folder spells one): a glob ending in the folder's own name (`*cts`) no longer takes the
  projects folder, and with it every open project, into a confidential row.
- `crew-report` writes a scope's node report only where the checkout git finds above the anchor is the
  anchor itself, a checkout the scope lists, or one the registry does not list: an anchor with no
  `.git` inside a registered open checkout no longer puts its exclude line and named report in that open repository. The census-failure line goes
  to stderr, so a report read from stdout never starts with it.
- `crew-report` takes a glob-matched folder with no `.git` of its own (`b-work/sub*`, `b-*/src`)
  as a scope root, so its containing checkout's worktrees are discovered: a mixed project stays
  out of the named reports and a destination in such a worktree is refused.
- `crew-report` retains full destination paths beneath a checkout's own worktrees folder when checking
  filename claims. Glob-owned checkouts are discovered from directory metadata before their
  worktrees; an incomplete directory census keeps confidential projects apart, unattributed, and
  withholds named reports.
- `crew-report` discovers worktrees from unregistered relative scope roots and aliases. Named
  report destinations use the same expanded roots and worktrees, including absolute-glob matches,
  refusing shared destinations before ignore-file changes or report writes.
- `crew-report` expands absolute scope globs before discovering Git worktrees, keeping mixed
  projects and their session openings out of another scope's named report.
- `crew-report` includes discovered Git worktrees in group containment, keeping mixed projects
  out of both scopes' named reports. Destination ownership covers each report filename, including
  `latest.md`, before ignore-file changes or writes, using both lexical and resolved paths.
- `crew-report` resolves other confidential scopes' unregistered linked entries and glob prefixes
  before authorizing a named node report, refusing anchors and report folders shared through an alias.
- `crew-report` checks unregistered glob descendants and resolved literal aliases when judging a
  mixed group's scope membership, keeping its name and session openings out of either scope's named report.
- `crew-report` includes unregistered literal descendants when judging a mixed group's confidential
  scope membership. Named node reports require verified Git ignore protection before writing;
  nested anchors' literal ignore metacharacters are escaped, and unprotected non-repo anchors are refused.
- usage-report's Traps count also reads `docs/traps/traps-*.md`, each trap's full text, which stands for the terse
  `.claude/rules` bullet of the same lead (context-diet, 2026-12-09): the terse move is no new trap and no re-date, and
  a recurrence's date recorded in the archive still counts.
- `crew-report` refuses named node reports when another confidential scope claims an unregistered
  parent of the anchor or reports folder. Linked group folders are checked by both lexical and
  resolved paths, keeping projects shared across scopes out of either scope's named report.
- `crew-report` judges confidential node reports from the week's registry snapshot, keeps an
  enclosing open repository's exclude untouched when an anchor has no checkout, and resolves linked
  absolute registry entries. Regression cases cover torn reads, shared anchors and external symlinks.
- crew-report's default exclude holds `.claude/rules/**` beside AGENTS.md, so the traps' files are no docs added
  (traps-scoped); the README's default block says so.
- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py`, migrated identical test helpers to `modules/regatta/tests/lib/suite.sh`, and documented `asks.sh` and `tier-check.sh`'s `check()` variants.
- `lib/judge.py`: `_needs_enrich()` now excludes `wharf-runs/landing-audit` alongside `wharf-runs/landing-road` when
  checking whether a landing already carries build-loop dials, so finish, skipped, and yard rows stamped with the audit
  share before `build-review.jsonl` arrives are still enriched (logbook #1019).
- Moving and converting an old answer box dates a changed answer at the move commit; an unchanged
  answer carries its prior provenance or stays undated.
- `interruptions` follows a decision document's historical paths, including edited renames, so moves
  preserve answer dates. Ambiguous delete/add and shallow histories stay undated and outside dated
  windows; all history retains them explicitly. The corpus includes the proven answer commit. A copy
  starts its own history, an item whose title changed across a rename starts fresh, and since the
  recommendation is now read from a document's real first commit, some rows' kinds change too.
- `knowledge-numbers` renders interruptions' summary and measured zeros; an unavailable reading names
  its timeout, exit, startup, empty-output or JSON failure in Markdown and JSON, without printing raw diagnostics.
- `day-report` prices each vendor builder's run (Codex, agy) on the day it ended, by its vendor's own ratio, in a `vendor`
  block beside the Claude spend and never in it, labelled by vendor, on the page, in the Markdown and in the JSON (issue
  loop S21; the shape D4-A's split named). A run that ended on an earlier day whose report is written and did not count it
  (its host's records were not read then) is counted on the day it settles, named `settled today, ran <date>`; an earlier
  day's report is never rewritten, and each report keeps digests of the runs it counted (`vendor_keys`, off the page) so a
  run is counted once. A run with no usage recorded reads unmeasured and one with no price reads so, never `$0.00`; a run
  with no end is counted, not priced; a fenced run on a host that reads is counted and never named, a host the fence holds is unnamed, and a confidential
  scope's own node is never asked, so its vendor runs make the figure "at least".
  A run whose last turn did not complete, that was held after a merge turn, or whose continuation failed, is priced from its completed turns and says "at least"; a report is written through a temp
  file and renamed, as another day's build reads it unlocked.
  The probe reads `mode`, `agent`, `review_model` and a vendor run's token usage, and vendor runs of the last two weeks.
  A builder login the fleet lists that no ssh alias reaches reads as an unread source, so the vendor figure says "at least" rather than looking exact; a run that ended at the review cap on a failed narrow round says its usage may not have been recorded.
  A run that ended before any vendor turn (its claim moved, its start refused before a turn) is counted and spent nothing, never
  unmeasured; runs that ran and none priced give no list figure; a report that did not read holds back only the runs it
  could have counted (those that ended on or before its day).
- The review economy's Traps count (`_traps_added`) reads AGENTS.md's Traps and every `.claude/rules/traps-*.md`
  at both ends of the window (traps-scoped, 2026-12-08): the move itself is no new trap, and one added to a file is.

- Trim's cases cover the Neon xhigh builder arm as `neon:xhigh`, with coin attribution and the existing Neon price.

- `interruptions`, `hooks/attention.py` and `bench/decisions/corpus.py`: `"as recommended"` (plain, relayed or with a
  non-contradicting note, and `"take the recommendation"`) counts as taking the recommendation rather than an
  overrule or free text; `"superseded, no pick"` (and `"superseded"` without picking a listed option) is classified as
  `superseded`, printed in its own column and left out of overrules, `predictable_pct`'s ranked denominator, `asks`'s
  overrule and CUSUM rows, and the decisions bench's `known` items; replies ending on `WAITING FOR SOMETHING` or
  `RELAYED TO` (marked or unmarked, addressed or unaddressed, an earlier `Do this now` block included) no longer
  count as hand-offs to the owner. An answer that names another option or takes the pick back ("as recommended, but
  B", "superseded in favour of B", "Recommended: Monday") still overrules, and a `corpus.py` that fails to load
  costs the memo channel and the ask channel's readings, never the other channels.
- `trim judge` (overhead-roi S10, `lib/judge.py`): evaluates every grouped overhead dial change in `limits.jsonl` /
  synced `limit-changes.jsonl` and each module's `limits` file git history against the dial stamps the landings' build
  rounds, finish/yard records and review gates read (`held`, `revert` or `thin`, in `trim judge`, `trim report`'s
  `## Dial changes — judged` section and one summary line per change; `--write` files `judge.json`, re-fenced by
  `--filed`). `trim collect` keeps each round's, finish/yard record's and finish gate's `dials` and `audit` stamps on
  the landing's `overhead` record (grading `landing-s1` on non-build finish reviews alone, joining `audit` across
  multi-round finishes so a fix commit's round-2 `False` never hides round 1's `True`, and excluding stamps from
  redacted confidential rows), and `trim advise` surfaces an un-reverted `revert` verdict as a one-word `take` line while
  holding new loosenings back. Refuses any confidential scope's repo and torn registries, fails closed on unreadable
  node folders, and strips confidential nodes, scope/builder logins, scopes and project words from every output.
- `day-report` folds tidy's daily census and candidate/overflow counts into its JSON, Markdown and page, read on
  tidy's weekly host (here, or by a read-only ssh probe where the fenced peer list holds it), C1 to C13 in order; a
  missing or torn census reads unread (issue loop S17; vendor spend left it for S21 by D4-A).
- `asks`' theme calls (`evolve.theme`) start `claude -p` in `gate.claude_env()`, so on a token login they carry its token
  (token-children).
- trim's fleet fence and usage-report's peer words skip a confidential scope's yard that is a shared node its berths
  name under the logins fence and that this host tells as a shared node (the core's `shared_yard`): no scope's node,
  so the shared node's open rows stay; a yard this host cannot tell stays fenced (logins-fenced-yard).
- overhead's check-end reader takes check's `PENDING` lines (`PENDING <n>/<m> by the linger`, `PENDING CI — …`), and
  `usage-report numbers`' review economy counts loops still `reviewed` (check owed) per phase and those `build-review
  checked` completed, said on its line only once there is one (finish-two-phase S1).
- `knowledge-numbers` skips keel's `branch_only` Course rows, whose path is a pin key: it counted each published backlog page
  as a Course doc and ran a failing `keel parse` on it every run.
- `day-report` reads S6's `why` as dispatch writes it (`{kind, ref, by}`, no text): issue, step and task place the run
  as the brief's own line would, finish as its landing, probe as upkeep, and its `by` shows as a fixed phrase, a
  skipper by its title, never a confidential or guarded manager's id.

- `day-report` serializes exclusion merging, report replacement and deployment under one writer lock, so a
  concurrent writer cannot republish a newly excluded session. Retained days keep private manager dependencies
  and leave the page when a referenced manager becomes excluded, even if that manager had no rows of its own.

- `usage-report branch-sessions backfill [--since D] [--dry-run]` writes `<host>/branch-sessions.jsonl` rows for the
  time before checkpoint's `record_branch_session` began logging (#970), read back from the host's own transcripts
  (every login dir's and the archive): the hook's signals (a branch made by `checkout -b` or `switch -c`, renamed,
  committed or changed by a git verb the hook counts, a file written in its worktree, a push naming it) and two it
  never records (`git worktree add -b`, EnterWorktree), each Bash call read by a port of the hook's own walker (heredocs,
  wrappers, `bash -c`, a subshell's `cd`). A refused call (an error with no `Exit code N`), a fork's
  inherited calls and the `api-request*` rows count nothing; a session that changed files only through scripts leaves
  no signal. Rows carry `"source": "backfill"` and their strongest `signal`, one per (session, repo, branch, kind) as the
  hook's per-worktree marker makes them, none a hook row holds already; a made-or-entered-only claim yields to a session
  that built the branch on this host. A run replaces the backfill rows an earlier run wrote (with `--since`, those from
  that day on) and keeps the hook's rows as written, carrying over a hook row appended meanwhile. It prints counts only.
  Each host's tick runs it once per rules' version (`.branch-sessions-backfilled` names `BF_VERSION`, so a later fix
  to the rules reruns on every host and corrects its rows), so every Mac and node fills its own past, and its push or
  export fences the rows as the hook's; a marker that cannot be written skips the run, never the push. trimlib reads them as any checkpoint row (rank 0.5, under a record, a log, a transcript or a CSV row).
- usage-report's suite names its export cases' confidential scope `qz-sealed`, not `zz`: a scope name is a fence word
  matched inside any text, the cases' record rows and Codex threads carry the suite's temp path, and five of them
  failed on a Linux runner whose temp path held "zz" (plumb-export-red). The fence is unchanged.
- `asks`, `trim` and the benches load the gate, jev, keel and usage-report through the core's `common.load_source`; `lib/overhead.py` keeps the checked `_load_source` copy. Python 3.15 removed load_module (code-quality S4).
- The bench's file reads (OSError) and JSON parses (RecursionError, ValueError) name their types; the hooks', the status line's and
  knowledge-numbers' peer calls, and the bench's normaliser and parser calls, carry a `cq: broad-silent` reason (code-quality S11).
- trim's builder join, the landing review's round 2: a checkpoint-joined session whose rows sit in another repo reads
  unmeasured, never a $0 landing; a skipper's hand is the manager of a run in this repo, so a session that skippers a
  run in another repo keeps its own build's spend; a run that renamed its branch to an alias head keeps its record;
  an absent typed builder beside an unshared one no longer lets a re-collect count one session twice; the confidential
  judge hands `scope_match` absolute paths only, never one read against trim's cwd; a build skippered by a
  confidential session keeps driver kind `session`.
- `trim advise`'s third landing review: a step is written `--on` the hosts it judged, never `--all` (which reached a
  confidential scope's node and unreached hosts); a line keeps every judged host's value and source as read (`was`, an
  align's owner host included) and a take re-reads the list, refusing a dial changed or pinned by hand since the night;
  `--standing` skips a run row whose repo or vertical does not read; `--write --dry-run` files nothing; the second live read gets
  what project_of's git call left of `--timeout`; advise's own reads skip the list's standing advice (`LIMIT_TRIM`
  none); a loosening over the night's max says so rather than counting as in flight.
- `trim advise`'s landing review: a run records the project words its values carried (`projects`), and the read-time
  fence judges those, never the run's prose; a confidential glob member fences its folder words, failing closed under a
  wildcard-only member; an unreachable host holds its dials; `--filed` and `--take` read this host's own run of a date;
  one `--timeout` bounds both live reads; the project is the primary checkout's folder, as the loops read it.
  Its second round: the `landing-s1` rail reads confirmed S1 alone (`wrong_s1`, a new grader trim's collect keeps),
  never every severity summed; a rail or budget step on hosts reading different values is written `--on` the hosts at
  the owner's value; a take refuses a line whose key a newer take set; a partly applied align opens no window; a change
  an unreached host's row read holds its dial; band values compare as numbers.
- `trim advise` (overhead-roi S9, lib/advise.py): the rules over the kinds table — align a dial the owner set on some
  hosts only (no step), tighten on a crossed rail before any budget line, loosen the step saving the most points a
  class-A forgone where a band is over its budget or a pass is dead — at most `max` lines a night, each with its
  evidence and n, the command that takes it and what judges it, and a considered list saying why every other rule
  printed none. No loosening while a rail has no reading or is crossed, below a floor, on a dial inside its window or
  with a loosening in flight. Its budget, rails and rules are three live limits in plumb's new `limits` file
  (`plumb/overhead-target`, `-rails`, `plumb/advise`; `trim limit` is their trial read). `--write` files the night's
  run in `advice.jsonl` beside the night ledger (never a night whose live values went unread); `--take N --run DATE`
  runs line N of that night's run through `regatta limit set` with its evidence as the why and `--skip N --run DATE`
  silences an align, both refused to an unattended caller (`--skip` re-fences the stored run like `--take`); `--filed` prints the newest run whole; `--standing` prints
  each repo's newest night line. A project-shaped dial (S5's round cap and narrow round) is read at the repo's own
  line, else `*:`; `--project` reads this repo's own change history while `align` keeps the whole value's `live` source; a shown command is shell-quoted. A confidential scope's repo is refused, and its rows, nodes and project lines never
  reach a line, the ledger or the standing read.
- trim's builder join, round 3: a session whose only tie to a branch is a checkpoint row, on a branch another
  builder's CSV rows or build record here already name (a finish claims nothing), is filed `seen` at no cost (a helper's `git -C` fix, a
  skipper's settle), never a builder with its whole spend or one that blanks the measured landing.
- `day-report` preserves guarded counts, spend and anonymous manager descriptions when regenerating a day with
  persisted exclusions. A new session exclusion matching another session's display prefix triggers an automatic
  rebuild before writing, so the first invocation produces the anonymous report without needing a manual retry.

- `day-report` applies persisted session exclusions before classifying a regenerated day and deriving manager
  descriptions. Excluded usage and record-only sessions stay anonymous with their costs counted; absent managers
  stay anonymous without adding a session. Writes refuse reports built without the current persistent fence.

- `day-report` fences record-less usage when probe taint is unread, matching host and folder aliases, and judges
  usage titles and branches for embedded confidential paths before aggregation. Confirmed session exclusions
  survive consecutive writes and restarts in a private hashed store; unread host uncertainty stays temporary.
  A merge is compared with a resume's own start, so an older merge cannot hide its owner ask or failure.

- `day-report` fences embedded confidential paths in record and brief text with repository context, and drops
  retained days naming a host whose push taint cannot be read. Missing days need a completed daily collect marker
  covering that date; later CSVs alone prove nothing. Capacity waits use the core's owner-ask exemptions, including
  Claude transcript replies; vendor builds keep their latest outcome and exit status so a clean success reads done.

- `day-report`, the daily report of sessions (the issue loop's S5, first cut): for one San Francisco day, the owner's
  sessions beside the ones a launcher started (the core's `machine_start`), each dispatched row with its reason (the run
  record and its brief from git: `Issue:`, `Steps:`, `Task:`, the manager, a landing, a fix round; `unstated` when nothing
  places it, counted), its cost as list and effective by the provider's ratio, its outcome and its pull request; the
  tools' own `sdk-cli` calls counted, not listed; a confidential scope counted, never named (usage-report's fence, by
  session over the 28 days its own report fences, then each run record's repo, origin and every word it shows; a hand-off from a fenced
  session names "a confidential session"; a host whose span holds an unreadable file has every session fenced; a peer
  tidy's fence blocks is not read). It reads every host's day CSVs, run records here and on the ssh peers,
  `gh` and the logbook; a host, a day file or a source that did not read says unread, and a sum over hosts that did not all read is marked a floor. It writes `report.json`, the
  Markdown and the page (`lib/day-report.html`, the prototype's renderer) and deploys the page to one stable space.
  usage-report's daily render on the rendering host runs it, and with no `--day` it writes each of the last two San
  Francisco days that ended 4 h or more ago and is not written yet, so the render's own clock never skips or doubles a day
  (`USAGE_DAY_REPORT=0` turns that off);
  the Fable 5.2 price row now cites the pricing page, re-read 2026-11-23 (unchanged). A host's day reads whole only
  after a write past the day's end; a host whose run records were not asked says so; the peers are asked at once,
  inside a read budget; an older day on the page that names a session fenced since leaves it; a session in a host's
  push taint (`.pushed-sessions`) is fenced as the push fenced it; a peer vouches only for its own label; a resumed
  session keeps its first run's brief (read from a record before the day too) and start, reads its newest run's outcome
  and is judged stale from its newest run's start; a hail-titled session is the owner's, unconfirmed, and a nudge-titled
  one with no record a dispatched run's, unstated; a run record that does not read keeps its session a launcher's,
  unread, fences it where it was spawned out of a scope, and, written near the day with no session to name, leaves its
  host's record-less sessions unread; a daily collect marker covering a missing day establishes it had no sessions; a
  cut `/pickup` prefill is a hand-off; a record's `why` is fenced word by word; an older day leaves the page once the
  push taint takes in a session it names (its whole ids kept beside it, never deployed).
  Its landing review: a guarded repo's sessions and run records (helm's K6, keel's `PRIVATE_REPOS`) are counted on a
  line of their own and never named, a hand-off from one names "a guarded session", and a guarded list that does not
  read refuses the deploy; pull requests merged on the day are searched for too, whatever their age; two due days
  share the read budget; a node's `-agent` peer vouches for its node's usage folder; a host ahead of the zone counts
  by its next day's file; a day written outside the page's two weeks rides on the page it deploys. A session with
  any row in a guarded repo is guarded whole, and an older day rides on the page only under the same guarded list (a
  digest, as the fence's); a source line names the files it read and the one that failed. The README describes
  `day-report`'s GitHub reads and its `--no-gh` option alongside `crew-report`'s offline operation.

- The usage suite's unreadable-node fixture keeps a scratch `regatta/log-dir` when switching config directories:
  `numbers` reads that directory alongside `USAGE_DATA`, so the case never probes the host's own state.

- install.sh judges a `label-prefix` (or `-previous`) that is a folder by `-f`, not by sed's exit: macOS 27's sed
  reads a folder as empty and exits 0, so the usage verbs scheduled under the default label, and main's crew-report
  suite failed three cases on every Mac at 27.2 (probed 27.2.1, 2026-11-25).
- trim: a builder run that never started (buildercoin's `never_started` row, the watcher's word) leaves every tally,
  its row, record and log line alike: no landing's builder and no arm's sample (coin-fixes-2). A row with no such key
  reads as started.
- `knowledge-numbers`' memory homes read a scope's members by the core's one rule (`entry_takes`), as atlas's
  `knowledge-home` links them: a repo a confidential scope lists by absolute path is no longer counted unlinked
  (memory-links), and one
  only another host's absolute path takes, or whose scope's flag is a string, is judged confidential.
- The node build-review regression now covers an unreadable source log: its last fenced export survives a
  night pull, and a later confidential fence removes that copy from the next pull.
- A node's `tick --export` carries `build-review.jsonl` beside its gate and rotation logs, so the night pull
  receives its build rounds too. The loop rows use the export's repo, text and session fence; a confidential
  loop also fences that session's calls and other records. Unread sources keep a rejudged exported copy,
  and a log removed by a later fence leaves the night copy on its next pull.
- The export keeps its embedded-path verdicts beside the held list (`.<host>.lines`, keyed by the fence and disk
  prints, as the push's line cache), so a tick no longer judges the whole loop log afresh; a loop's bare `diverge`
  row whose basename is a listed confidential key's fences its session, as the push does.
- trim's arm cases hold wharf-runs' new `opus-xhigh` builder arm apart from Opus High: its rows read `opus:xhigh`
  (by model and effort, or by the arm's name), never `opus:high`. No code change: arm_of already labels by effort.
- `trim-builder-join`: `usage-report` `push` and `export` fence `<host>/branch-sessions.jsonl` beside `RECORDS` (and
  feed `record_taints` on export), dropping confidential sessions whole and emitting only a session-less 16-hex
  `branch_id` digest for clean branches on open repos (`pull` carries it in `<host>/`); `trimlib.collect` joins
  outside-repo CSV rows (`"projects"`, home-relative `projects`, `"~"`, `"?"`) whose branch landed in the repo, joins
  `branch-sessions.jsonl` builds as `typed` (`checkpoint`, rank `0.5`), and files fenced-only landings redacted with
  `fenced_builder` (counted and never named in `trim report`, excluded from `verdict`'s `join_none_max` denominator).
  Only a confidential session's `write` rows, build record, draws, the branches its day-CSV rows name here or in a
  loose folder, and its transcript's top branch fence a landing (never a push or a branch its transcript only
  passed through); a tombstone matches by the repo key its own host hashed with; a loose branch another
  repo's rows name stays that repo's; a checkpoint-only join takes a session's whole spend only when nothing else
  could own it (never a run's manager), and a checkpoint row on an alias head never makes it the head's own run.
  A session the day CSVs fence by a loose label alone (the projects folder, the home folder, an unknown one; no
  scope's own rule) drops its rows but leaves no marker (`LOOSE_PROJECTS`), so its landing reads unjoined, never as
  built by a confidential session, on every push (`.pushed-sessions` keeps it as `csv_loose`); a typed builder with
  no day-CSV row now reads its total as unknown, never $0, and while a scope is confidential such a checkpoint-only
  session is never named: its landing stays unjoined until a collect that holds its CSV rows.
  A row counts as loose by its own verdict (a loose session's open rows after a `cd` keep it loose), the loose
  labels include this host's projects folder as trim's do, and trim judges a session confidential on every day
  the host holds, not the window alone. A typed builder known only from checkpoint's log starts the landing's wall at
  its first row on that branch (it read the finish's start), and a confidential judge that cannot be built, or a
  node folder or key that will not read, leaves the collect unanswered, writing nothing, as usage-report's push
  refuses (it filed every landing fenced, or read a confidential node's word as open).
  The landing review (2026-11-26): a checkpoint-joined typed builder whose day spend is another branch's reads
  unmeasured, never a $0 typed landing; a typed session's rows in another repo no longer take its spend off its
  transcript's branch here; a re-collect joined to another session never takes the old row's end context;
  `redact_named` keeps an already-fenced row whole, `fenced_builder` included (it dropped the flag from every repo's
  redacted rows); `trim report`'s Floor line names a `fenced_builder` breach as the verdict does; and the export's held
  list keeps a loose session's `(loose)` mark, so it leaves no marker once its day is read from the exported copy.
  The second landing review (2026-11-26): a run joined only by its own checkpoint row on a renamed branch reads
  unmeasured, never a $0 build under its arm; a skipper's hand on a branch is filed `other`, so it neither blanks a
  measured typed landing nor breaks an alias head's join to its base's run (alone on a branch it is still its typed,
  unmeasured builder); a re-collect puts an old cost back only for a session absent from the CSV, never one measured
  and filed elsewhere (it counted one session on two landings); a passer-by is never promoted over a fenced builder;
  and a held node folder (no `ssh`) no longer refuses the collect, as usage-report's CSV fence reads it.
- trim's kinds table (overhead-roi S3, R20): a landing's put is the earliest of this login's queue log and its build
  runs' records (`put_at`, on whichever host ran it) at or before the first build's start, and `put_from` says which;
  the overhead row is version 4, which an older trim keeps whole and this one merges with a version 3; a landing's overhead carries its loops
  (build-review's records, the vertical's new `build_review` source, `{usage_data}` its folder), its rounds' share of
  the first build's loop spend, the reviewing kinds' rounds and class-A, its judge's-path reading, its escapes and its
  check runs from the transcripts. `trim report` prints the kinds table by band, builder and judge's path with dollars a
  landing and per 1,000 code lines, the check's minutes against the wall, the put's reach a merge week (G3) and the
  repo's escape line (G5). A finish priced whole (its rotation row, its CSV share) or never read as a finish here
  reads neither its gate nor its main thread apart, on a row collected before S3 too; a landing's checks read only
  where every session holding its spend had its transcript read (`check_read`). A check run's end is the one its own call printed or read from its `--out` folder before
  the window's, a run with no end read keeps the session's next check on any branch as its bound, and a `$(…)` inside
  double quotes is parsed with its own quotes; typed branch spend past a finish's end reads both landing kinds unknown;
  the put's reach counts a stored row's put only at or before its first build; a plain collect resolves `{usage_data}`
  inside its bounded worker. The kinds table's dollar cells price each provider at its own ratio, as the Size
  table does, and an unquoted `$(…)` or backtick span is part of its word.
- knowledge-numbers reads the registry once with its tear verdict: a torn one lists `(registry unreadable)`
  among the unlinked memories instead of judging links against no scopes (code-quality S1).
- trim labels a build on a Gemini `-xhigh` id by its name's level whatever effort its record asked
  (`gemini-4-hydrogen-xhigh` is `hydrogen:xhigh`, never Hydrogen High's `hydrogen:high`), as agy runs such an id at
  xhigh: wharf-runs' new `hydrogen-xhigh` builder arm is its own arm in trim's rows.
- `usage-report push` refuses again when every row is dropped on the CSV fence's verdict alone, this push or a later
  one (that taint is saved apart, `csv_hot`, and vouches for no empty export), and a record that will not read keeps
  its old copy only at a target already sent, so a cleanup mirror removes it; the README names
  `.pushed-sessions` as the reset (overhead-roi S2's finish review). Its round 2: a record path is judged by its
  part after any `projects` folder (behind the home variable, `~user/projects/…`, `/srv/projects/…`), so an unlisted glob
  member of a confidential scope no longer leaves in those spellings; the line cache is keyed by where the
  confidential checkouts and worktrees sit now; and a push whose every row is dropped, some on the CSV's verdict
  alone, still sends its records with `calls/` excluded. Round 3: the disk print is read before the fence, so a
  worktree made mid-push only misses the cache; a `projects/./…` spelling is normalized; a line too deep to key is
  dropped rather than failing the push.

- usage-report prices Fable 5.2 (`claude-fable-5-2`, the `fable` alias since Claude Code 2.1.321) at its own
  row, $8 in, $40 out, $0.20 cache read, $10 and $16 cache writes; it had fallen to Opus 5's rates and the
  unknown-model list.
- `usage-report push` keeps a session's retained taint across a fence change (only `known` resets), writes
  `.pushed-sessions` whole and refuses the push when that file exists but will not read or cannot be written; one push
  reads the node folders once; each record line's embedded-path verdict is kept under the fence print, so an hourly
  push judges only new lines; a day CSV row outside the projects folder is judged as before S2 (kept, as the render
  quotes it); an unreadable Codex rollout taints its thread only while a scope is confidential; a malformed
  `account-orca.json` entry is skipped; a refused push still keeps the taint it found; a record line outside the
  projects folder is dropped itself but no longer taints its session out of the day CSVs; a pull spec naming no host
  folder (`peer:`) fails; render and `share` follow the same fence words and fail closed on an unreadable node folder
  (overhead-roi S2's landing review).

- google-models: trim prices a build's vendor tokens at the rate of its own day (its coin row's `started`, else `ts`,
  else `ended`), so a November landing keeps November's rate after Google's 2026-12-01 step; Neon and Hydrogen builds
  are priced and labelled `neon:<effort>` and `hydrogen:<effort>`, no longer one `gemini:high` arm.
- `hooks/tier_check.py` prints no budget warning: the week line is the reading alone (percent, day, pace, age), with
  no "Budget tight — be conservative … propose deferring" and no "past its pace, but … has room" past pace, and the
  project-share line (`usage-report share`, embark D10) is no longer printed. The owner, 2026-11-21: "remove the budget
  warnings altogether, this is not helpful". `AHEAD`, `LOW` and `room_elsewhere` stay for wharf's review-gate and wharf-runs' autofinish
  (`tightness()`). `usage-report share` stays as a reading with no caller, its "Say whether this task …" advice gone.

- `usage-report` fences colon-prefixed relative references while retaining their literal spelling.
  Expanded session taint invalidates each target's retained history until its cleanup transfer succeeds,
  with pending cleanup preserved across failed pushes and after source evidence ages out.

- `usage-report` judges parent-relative record references against the record's repo and worktree as well
  as the projects root, caching by context. Confidential record paths taint their session before any file
  is exported; CSVs and all record files share the taint, which is retained after the evidence ages out.

- `usage-report` fences both original and lexically normalized foreign paths, so `..` cannot hide a
  confidential path in record text. Pulls separate the SSH endpoint from the remote path before naming the
  host folder, so a top-level relative folder fetches its verified owner's missing parent and home records too.

- `usage-report push` and `pull` carry each host's `build-review.jsonl`, `review-gate.jsonl` and the core's dial log
  (`regatta limit`'s `limits.jsonl`, sent as `limit-changes.jsonl` beside `calls/`, since `limits.jsonl` there is the
  plan samples) so trim's night reads every host's loop and gate records (overhead-roi S2, R11, R18). The push reads
  the registry once, fails closed when the registry or a confidential node folder cannot be read, and fences the records
  as it fences the day CSVs (walking every confidential scope alone, so an umbrella scope hides none): a loop or gate
  line whose repo, worktree or project is a confidential scope's or outside the projects folder, a repository's dial
  change whose GitHub name is a confidential entry's or no entry's, a project-shaped dial change in a confidential scope
  (leaving login and provider dial words untouched unless they name a confidential scope's login, council login or node
  peer), a line whose session the calls or local Codex transcripts (across active and archived rollouts, Orca and
  registry Codex homes) fence or (bar single-worktree `codex` and `antigravity` build loops and their `diverge` rows)
  neither cumulative pushed session digests nor Codex transcripts know, one holding a confidential word, GitHub name,
  embedded glob-matched path or bare name (including Markdown emphasis, `file:line[:column]` and `#L` ranges), NUL byte or lone surrogate,
  and a line with no known place while a scope is confidential
  stay here. Unencodable strings are dropped before path resolution and divergence-context joins; a dangling link or unreadable
  record is named and kept at a target already sent. The hourly push repeats filtering even with unchanged CSVs and records,
  applying changes to Codex rollouts and thread stores. Verified session taint may clear every exported CSV row and
  record; unreadable registries still refuse the push. A pull stages the source folder and preserves its records;
  missing records come from parent/home logs only when a remote source's SSH hostname matches the
  requested host; a local source supplies its in-folder records only. Its staged merge uses checksums, replacing filtered
  records even with unchanged size and mtime. Relay logs never replace in-folder records. A node or
  builder host explicitly declared with `{"source": "...", "records_only": true}` that never supplied CSVs and holds
  at least one record, or a missing record on an answering host (rsync's exit 23 or openrsync's 1), is no failure.
  Every other missing CSV source fails the pull and holds the weekly ratio, even when its home dial log answers.

- `hooks/attention.py`: in an unattended run (`CLAUDE_UNATTENDED` / `REGATTA_UNATTENDED`), where `attention.py` runs on
  every `PermissionRequest` with no matcher, any non-worktree permission prompt in the run or its subagents is denied at
  once with `"refused: unattended run, no one to approve; take another road"`; attended sessions stay silent so the
  prompt reaches the owner (`unattended-ask-deny`).

- Count blueprint steps from new or legacy plan records in knowledge-numbers.

- `trim collect` runs inside a supervised worker process with a 600-second default
  deadline (`--timeout` overrides it; `--since` validates `YYYY-MM-DD`; `--json`
  emits rows without internal `_twin` markers on stdout and diagnostics on stderr).
  Timeouts and unanswered sources exit 4 without writing the ledger, unexpected
  worker crashes exit 1 with stderr preserved, `SIGTERM`/`SIGHUP`/`SIGINT` during
  worker startup are deferred until the worker process group is reaped and handlers
  are restored (preserving `SIG_IGN`), and normal exits skip signalling the reaped
  group. Nightly `--night` collection reads its watermark inside the same deadline
  from 14 days before the newest landing in UTC that already carries `overhead` (or
  is fenced), capped at the earliest in-window landing still lacking `overhead` and
  bounded below by `since`, so pre-overhead weeks backfill before advancing. Overhead collection indexes run records, queue
  enqueues, transcript calls, CSV session shares and finish rotation rows by branch
  once per run instead of rescanning full sources per landing, skips non-existent
  `<stem>/subagents` globs, byte-prefilters large or ANSI-escaped `tool_result`
  lines without regex backtracking, and streams dispatch logs line by line.

- Trim's `plan_branches` skips `standing_asks` records so a shipless relay's synthetic store never maps a
  `claude/*` branch to the standing record's id (framework-overhead S2).

- Trim prices Codex landings (the core's OpenAI price), so a GPT arm's verdict reads a real cost ratio; a vendor
  landing whose tokens have no price still counts in the Size table and G4 (`tokens only`); a vendor end row's
  `started` dates and orders its build; a fleet row holding a NUL or a lone surrogate is skipped, never a crash;
  and a ledger row left unpriced takes the cost of a later priced collect of a weaker join, where that collect saw
  the same build and every session the old row did (never one with no builder), session ids compared across kinds
  (a finish session refiled as `typed` is the same one), and only when both rows carry `sessions` (a redacted row
  proves none seen). Carbon builds and Carbon cross-reviews price from the core's `google` row while
  `wharf-runs/carbon-price` is unset, as Argon does without its key; OpenAI tokens price for gpt-6.1-sol alone, the
  model the core's row names. A vendor build that recorded no token count is unmeasured (the cost's `unmeasured`), so
  it stays out of the Size table and G4 rather than counting as `tokens only`.

- `usage-report numbers` prints the weekly review-economy signal (docs/review-economy-2026-11-10.md S3): G4's four
  escapes (the verifier's "main already has" `OK-BUT` blocks in `build-review.jsonl`, a later PR's fix to a landed PR's
  lines on `main`, `AGENTS.md` `## Traps` added on `main` and how many cite a review, and red nightlies by cause from
  `gh run list --workflow check.yml --event schedule`), A-class confirmed items by round (`r1`, `r2`, `r3+`), caps into a
  fix round (`phase=finish` loops ending `cap` vs total landing loops, plus `fixed-at-cap`), and review spend a branch.
  The text view always reads it; `--json` only with `--economy`, so lighthouse's 10 s cost read never waits on git or gh.
  The later-PR escape is an upper bound, rework of a landed PR's lines: a PR whose changed code lines `git blame` traces
  to another PR landed 10 minutes to 14 days before (curated subjects never say "fix"); Traps count titles new in the
  window plus old ones re-dated in it; the OK-BUT count takes the verifier's own S1/S2 OK-BUT blocks only, once a loop
  per path; a slow or missing git leaves a figure unmeasured.
  Cases in `tests/usage-report.sh`.

- Overhead compares a session's CSV floor with its raw calls over the whole session,
  every branch, and charges a landing only its raw share of the deficit: a typed
  session's work on main, which usage-report files under its branch, no longer
  reads as the landing's `unallocated`, and the ledger's merge keeps that floor beside
  the retained requests once a later collect finds the transcript gone. Unpriced Anthropic usage on a vendor end
  row keeps the total unknown.

- Overhead treats a CSV floor remainder under `$0.001` beside raw calls as
  4-place CSV rounding rather than uncovered spend, keeping `initial_cost` known
  and charging no `unallocated`.

- Overhead accepts synced checkout paths only through an explicit
  `transcript_roots` repository mapping. It retains CSV cost floors beside raw
  calls, assigning only their uncovered remainder to `unallocated`, and keeps
  finish-only peer observations until build evidence arrives.

- Overhead peer joins retain request coverage and select the earliest qualifying
  build before deriving initial and retry costs. Measured reviewer cuts retain
  their denominator when a peer can only infer a cut. Finish rotation prices are
  used once per session when raw calls and CSVs are unavailable, with null prices
  left unknown. Queue puts must match the full repository identity.

- Framework overhead removes inherited fork requests and markers before counting,
  matches puts to branch identity, falls back to CSV by branch coverage, and
  merges session costs independently of the initial cut. A provider first used
  in review contributes zero to a valid initial snapshot.

- Trim collects framework overhead per dispatched landing: first queue put to merge,
  initial work cut at the first reviewer spawn, wall and provider-cost buckets,
  skipper share and slot-hours. `trim report` and `usage-report numbers` show weekly
  aggregate cost overhead against 500%, put-to-merge hours and the wall ratio by
  size. Missing evidence stays unknown; raw-call deduplication, vendor snapshots,
  censored builds, peer-ledger deduplication and fences have synthetic cases.

- Trim labels `gemini-4-carbon*` builder runs as `carbon:<effort>` and prices Google tokens per model (`argon-price`
  for Argon, `carbon-price` for Carbon, including cross-vendor Antigravity review tokens via `review_model`;
  carbon-arm, 2026-11-10), never at Argon's key; since vendor-prices (above) the core's `google` row prices Carbon
  while `wharf-runs/carbon-price` is unset. Cases in `tests/trim_argon.py`.

- bench: the void gate, `bench void-check RUN_DIR` (exit 3 when void, VOID.md beside the run), and `bench
  score-doc`, which writes the owner's scoring items only once it passes; `bench table` runs it too and exits 3 on
  a void run.
- A yard node's builds join trim (trim-node-usage). `usage-report export`, and `tick --export` on a node's usage
  job, writes `<data>/export/<host>/`: the push's fenced day CSVs and the rotation, review-gate, run-record (trim's
  keys only) and dispatch-log rows trim joins by, each row judged by its own repo and text, never the node's scope;
  a registry that does not read writes nothing and the last export stands. What an export keeps from its last run
  (a day the node no longer holds, a source that does not read this tick) is judged again by that tick's fence, so a
  glob the registry's keys miss, an absolute one, or a checkout made later under a `*/name` entry re-fences it too
  (D5-B); a copy that does not read cannot be judged and goes. The sessions an export dropped are kept beside it
  (`<data>/export/.<host>.hot`, outside the pulled folder, with every day each was dropped from) and dropped from every
  day again while one of those days is judged from a copy or gone, so a day judged from its copy never lets the same
  session's open rows on another day out, and a drop that clears (a scope reverted, a walk that failed once) is decided
  afresh once its days are read from source; one export runs at a time (`.<host>.lock`); a row holding a NUL or a lone
  surrogate is dropped or written escaped, never a traceback each tick; a record row whose text names a path or repo
  a confidential scope takes stays here (`embedded_judge`, the push's embedded-path test lifted out of `fence_records`
  and shared); one set of sessions fences every part, as the push's session-wide rule does: a session the day CSVs
  drop leaves no record row, run record or dispatch block, and one a record row fences (its repo by the scope rule, never a
  disk walk that failed, its text, its writer's `confidential`) leaves no day-CSV row and stays held under `(records)`;
  a dispatch run whose start line (or, with none, its screen) names a dropped session leaves nothing, its header
  included, and a dropped session's text glued before a header (even text starting `== `) drops the run before it;
  a session whose Codex thread entered a confidential checkout (the push's rollout taint) is held as a record's is;
  a `**` that is not an entry's last part (`**/secret`, `a/**/b`) holds a folder only where a match exists below
  it; a node with nothing to export yet still has its export folder, which the pull reads; a row whose session is
  not a string, or whose text no path can be made of, is dropped, never a traceback; a dispatch session line glued to another run's
  output leaves cut at its own `== claude `; the node's `wharf-runs/host` name is excused as its kernel name is; files
  are placed only when they changed, through temp files beside the pulled folder; the whole export reads the registry and the node folders once (`peers_snapshot`), so a folder unreadable for a moment
  never fences every row and removes the exported days; an account label it blanks is `(confidential)`, which the
  weekly ratio leaves out as another login's; `numbers` and `share` fence every host name while a confidential node
  folder does not read, as the render does; `install.sh --remove-usage` boots out a moved
  prefix's job too, and refuses where nothing can unload it. trim reads the authors of a PR's first and last 100
  commits, and a PR longer than both reads as "gone host unknown" (`?`, counted apart in the report), never as none.
  A host's `pull` runs on any tick, at most hourly, not only before the render, with `--checksum` and, for an export source, `--delete` (mirroring what
  a later export blanked or dropped) and no parent or home record (the export is all it reads of the node); a source
  ending in this host's own folder name, or in `export` itself, is refused, and an export source's file the node removed
  mid-pull (rsync's exit 24) gets one more pass. A node's job collects its last day again at most hourly
  (`.collected-hour`), so the night has the node's day CSVs beside its records. collect reads every login dir's own
  `projects/` (`transcript_roots`, one root per real folder), and trim files a build with no day-CSV row as unknown,
  never $0. `install.sh --schedule-usage [--export]` loads the usage job off a Mac
  through wharf-runs' `systemd-launchctl`. `project_of` reads a Linux home's checkout as its repo key. trim reads
  the pulled exports, files a records-only landing no session built apart from the arms (`code.records_re`), and
  counts the landings built on a host gone before its records were read (`gone_hosts`, by commit author), left in
  the join share.
- usage-report: the weekly ratio prices Ultra from 2026-11-02 (`DEFAULT_PLAN`), so a Max 20x week, whose bag at
  list is about twice Ultra's, no longer halves Anthropic's effective ratio; a login's plan is its Claude Code
  `planDisplayName` where one is stored, since an Ultra login still reads the max_20x tier; `ratio` says "1 week"
  (cost-ratios-ultra-sol, the subscription-bags revision of 2026-11-11).
- Trim files a build under the effort its record says it ran (`effort_run`, else `effort`): an agy build asked
  `xhigh` on gemini-4-argon-high runs `high` and is filed `argon:high`, never an arm that never ran
  (agy-review-effort, 2026-11-11). A case in `trim_argon.py`.

- `interruptions` and the decision corpus read a relayed or taken D-item answer (`Relayed from <who> (…): B`,
  `Taken unattended (…): B`) as the pick after its head; every relay read as overruled before.
- Trim reads durable vendor end rows for arms and provider spend, including TypeSafe and any joined Claude
  usage. The scorecard shows build vendor shares and optional incumbent era cuts. Failed attempts and loops
  that exhaust their round cap count in builder looks without a landing; a later landing never counts that
  attempt twice; a failed attempt counts in the rates, never the cost median, and a stopped run is no outcome.
  Fallbacks leave every arm. A `fleet` builder source reads the configured SSH aliases, builder users
  included, but never a confidential scope's own node (by label, alias or yard), keeps a builder user's rows to
  its own agent's runs, skips a fleet row whose values do not read, and refuses to report a partial collect
  when a peer fails to answer. A confidential scope's yard fences a fleet line only in a node's peer form, and a
  build known only from another host's start row reads its spend as unknown, never $0.
  Unpriced tokens stay unknown, and confidential outcomes retain only fixed provider names and numbers.

- Trim preserves GPT model ids and efforts as distinct builder arms and excludes pre-flight fallback rows from arm verdict streams.

- `crew-report`: a confidential scope's projects are one row, `(confidential #n)` numbered per scope, not
  one per repo; each figure is the sum of its projects', so every total is unchanged. Its recordings,
  reading lines and first-prompt count follow the row, and an attribution row onto one of its repos lands
  there. `week --write` writes each such scope's own named per-repo report into its node,
  `<anchor>/reports/crew/`, never published. `"confidential_rows": "repo"` keeps a row per project
  (scope-rows, 2026-11-07).
- trim collects a confidential scope that rotates (scope-rotation, 2026-11-04; `trimlib.collect_fence`): each row is
  redacted to an allowlist (arm, pass, cost, wall and their kin) under an id no one outside the repo can guess (a digest of
  its merge commit or session), and counts in the Scorecard's arm tallies and the verdict alone — never the Size table, the
  goals, the floor list by id or intake; its bench rows, and rotation rows that do not say their scope, are left out. Its
  ledger holds fenced rows alone: a named row from before the scope turned confidential is redacted in place, and an open
  collect drops a named row's fenced twin (a scope open again). `--night` refuses every confidential repo, and aurora's
  night never runs one (TODO.md [trim-night-fenced]). A scope with `rotation: false` is refused as before.

- `asks` reads a launcher's prompt as machine by the core's `transcript.machine_start`, the rule week-digest shares
  (evolve-readers, the iteration-0 memo's D1): dispatch's brief ("You are an unattended session …", which the sieve's
  `You are (a|the) ` never matched, while it took an owner's "You are a great help, …" for a launcher's), autofinish-run's
  `/finish <branch> --unattended`, a seed's pickup tab and orientation, a skipper's brief, weekly-run's `/aurora`,
  `/sextant` and `/embark`, a `Task:` brief or the gate's labelling prompt, hail's frame, dispatch-rc's nudge, clock's
  head, dispatch's `--probe`; week-digest's own count of the prompts it left out joins the run's `machine`. The sieve's
  own list keeps what the owner types that is no ask (`/autofinish`, a bare `/finish`, `dispatch …`) and the older
  corpus frames no launcher writes (`Task:` in any case, `Read first:`, `kind: build`, `Unattended run`, `This is a
  dispatched`), which week-digest keeps as the owner's; both readers drop a launcher's prompt by one rule. `run` and `baseline` load the rule where the sieve runs: on an older
  core they exit 2 in one line, and `numbers`, `ship` and the rest still read the ledger. A replay of the last 7 days on the Linux node into fresh ledgers (sieve only):
  `owner_prompts` 55 before, 1 after (54 dispatch briefs; the laptop's is replayed there into a fresh `ASKS_STATE`:
  a plain `asks run` keeps the old ledger's machine rows, whose ids are never relabelled).
  Recall is printed beside what it was judged over, on evolve S11's names: each class's `eligible` (judged, not J),
  `judged_j` (the E and N asks the matcher judged J) and `unmatched_eligible` (`numbers`' line and knowledge-numbers'
  row). A detectable ask an earlier pass left without a verdict (the matcher failed, or no findings then) is judged
  again by a pass whose digest still holds its prompt (a re-run within the window; `match_retried` in `runs.jsonl`
  counts those a matcher's reply came back for, never a guarded repo's or a failed call's), and otherwise stays not
  yet matched, never silently dropped. An `anticipated` answer with no finding listed is recorded as `match_void` and
  never sent again. A prompt an earlier pass left to the sieve (the classifier off or failing) is put to the classifier
  again, under its own id, by every pass without `--no-model` (`relabelled` in `runs.jsonl` and the run line's "tried
  again" count the rows tried, labelled or not: TODO.md [evolve-readers-left] (f))
  (Ring 0: the owner merges it).
- `interruptions --json`: each channel's `in_total` beside its `n`, so `total` is their sum, and `outside_total`
  counts the relays and unattended repeats (a reader that summed `n` got 135 against 133); `rows_note` says why `rows`
  is empty without `--list`.
- `asks` (evolve S11, S1's follow-ups): `asks merge`, the theme ledger's merge pass over the model slugs, one
  `evolve.theme` call a month (`run` makes it when due and the ledger holds twenty slugs; a group of more than thirty
  is held; `theme-merges.json` keeps old → kept and `numbers`, `ship` and new runs follow it; its cost is its row in `theme-merges.jsonl`,
  which `numbers` adds to the week's spend; `runs.jsonl` stays the weekly pass's own log);
  `numbers` reports G1's rows apart, E and N (`g1_E`, `g1_N`; the headline `recall` is E's alone), residual asks per 100
  owner prompts and the J, unknown and not-yet-matched counts; lead time is now the finding's day minus the ask's
  (negative when the loop was first; it was the other way round, with no finding yet to carry it); `asks cusum` replays
  the memo-acceptance CUSUM on the owner's answers in timestamp order; `asks golden add|list|check` and
  `golden/manifest.json`: the Ring 0 fixture (ids and verified labels in git, the text in the state dir, refused
  under precision 0.80 or recall 0.85; `add` refuses a checkout on `main`, and every `golden` verb a manifest or a
  text file that does not read). `cusum` skips a free-text answer to a question that
  marked no pick; a merge pass whose row names another provider is said failed, never a traceback. `knowledge-numbers` prints the rows apart.
  A `theme-merges.json` that is there and does not read is refused, never read as empty (`merge` and `run` make no
  pass over it, `ship` refuses, `numbers` says `unreadable`); `run`, `ship` and the merge pass hold one lock on the
  ledger from read to write; an `evolve.match` that is off no longer stops `run`'s merge pass; a reply that is no
  JSON object is the call's failure, never a traceback, its spend counted all the same; `run --no-model` makes no
  merge pass, and `merge` judges the pass due again once it holds the ledger.
  A `themes.json` that does not read is refused the same way (`run`, `ship`, `merge`); folding keeps the newest
  shipped mark; a merge reply whose groups is no list is a failed call; `merge --dry-run` makes no paid call; `golden
  add` refuses a peer's unattended job and a manifest in no git checkout (an install's folder).
- `usage-report tick` keeps the last 6 lines of lighthouse's `account refresh`, not 4 (budgets-edges, 2026-11-02:
  the budgets link and its copy took the room), and its docstring names the budgets file.
- trim reads the builder rotation's rows (S6 of the Trim design): a vertical's `builders` source
  (`builder-rotation.jsonl`, dispatch's draw), joined by session to a landing's last build run, so a coin build is
  `arm_source: coin` with its drawn arm (a forced coin `pinned`, as the finisher's rows read) whether or not its
  run record is still here, and `trim report`'s scorecard shows `builder sonnet:high coin` once rows exist.
  `trim/coding.json` names the file.
- The tier check reads the session's effort at every prompt, from the tail of its transcript (the newest main-thread
  assistant entry; a subagent's and a `<synthetic>` one skipped), or the hook input's `effort.level` once Claude Code
  sends it to a prompt hook (2.1.316 does not), and at `xhigh`
  or `max` puts one line before the model: tell the owner first thing and suggest `/effort high`, unless the owner
  asked for it. Once per stretch at a value; the first prompt flags a settings pin at `xhigh` the same way (a `max` pin never runs: Claude Code keeps none in settings);
  quiet under an unattended run (xhigh-warning, 2026-11-01: `xhigh` was a third of four days' list spend).
- `usage-report numbers`: WRONG per 100 lines skips a build round's review-gate line (`phase: build`), so a branch's
  rate is its landing's gate (TODO.md [second-review]).
- `trim`: a review-gate `skipped` line is no review, so it never grades a branch as its first review.
- The limits widget: a line `<agent>:<family>` in `plumb/widget-hide` hides that bucket family of an agent's card, in the
  widget's call only (`antigravity:Claude/GPT`, account's `--hide`); with one family left its bars read `5h` and `week`,
  and each family's resets take one line, `Gemini: 5h resets … · week resets …` (2026-11-01).
- The limits widget: Antigravity's buckets in the Claude cards' words (`Gemini 5h`, `Claude/GPT week`), no second 5h
  bar beside a 5h bucket; a plan with no 5-hour window
  (account's `no_five_hour`: the primary's, Codex prolite) says "no 5h window" in its footer, not "5h unknown", and the
  tier check's account line says "no 5-hour window"; `plumb/widget-hide` names cards to leave out (2026-11-01).
- `trim verdict` takes the vertical file's `verdict.from_number`: a landing whose pull request is numbered below
  it is out of the join count and the arms (other units stay; a floor breach after `floor_since` still refuses, and a
  value that is not a whole number turns the window off with one stderr line). regatta's `trim/coding.json` sets 161,
  about where run records begin; before it 45 of the 53 unjoined landings refused every verdict, and the ones that
  joined are the dispatched subset only (trim-join-3; the skipper's call, 2026-11-01).
- `trim`: a finisher row's `fin_pass` is unknown for `nothing-to-land` and for a `no-landing` stop until
  `autofinish-run rotation --settle` proves it landed, then a pass (task-shape S1: failing every stop misread the
  arms by 27 points); a finish row with no arm drawn is no draw (no arm, out of the finisher verdict, counted
  apart in the report), and a landing's finisher names its model and effort, `pinned`. A landing's `gate_stops`
  leaves out the stops `fin_pass` reads as unknown (`fin_stop`).
- usage-report's trim line fences a key `repo_key` leaves absolute (outside this Mac's projects folder), where it
  tested `repo_key(key) == key`, which a worktree path from another Mac no longer met (S6's sixth landing review).
- `asks` reads a finding's `status["proposal"]` where S3/S5's three-family `status` object sits in
  `<log dir>/evolve/findings/*.json`, keeping a bare string as before (Evolve S5).
- `asks` (new; evolve S1): the owner's typed asks as the weekly loop's miss signal. `asks run` reads
  `week-digest --json`, takes the zero-token sieve as a pre-label, sends every owner prompt through the gate
  (one batched classify call per dimension per 50 prompts, per repo, on the row `evolve.ask`: target, kind, level,
  detectability; `unknown` allowed; a guarded repo's prompts are refused there and keep the sieve's labels), names
  each ask's theme with a slug on `evolve.theme`, matches detectable asks to findings dated before them on `evolve.match`
  (idle until findings exist) and writes ids, labels, counts, model slugs and short word hashes, never a prompt's text, to plumb's state dir (`asks.jsonl`,
  `themes.json`, the overrule ledger from `interruptions`, a run log with the spend). `numbers` prints asks per 100
  owner prompts, the detectable and judgement shares, the 60-day repeat share, recall and lead time, and the loop's
  cost; `baseline` replays the 60-day labelled corpus and prints the agreement per dimension. A gate that is off or
  failing is a sieve-only week the rows say. `knowledge-numbers` gains the row (`asks_7d` in `--json`).
- `trim`: the S1+S2 landing review's leftovers (trim-s1s2-leftovers, 2026-10-29). G1 is the cost per step (a
  landing's `steps` from its brief's `Steps:` line, one without), and G4 reads the Size table's own 300–999 row; `wrong_at_review` is the
  gate's first review of a branch, not the re-review; the PR search runs per 28-day window of merge dates and
  halves one over GitHub's 1,000; a ledger row is stamped `known_at` when it first has an arm and a pass or
  fail, and a look takes each arm's outcomes in that order, so a row that gains its arm or rework later never
  shifts a frozen slice; the diff detects renames (`-M`), so a pure move is no rework; a dispatch header keeps
  its zone, and a headless run joins by its `== started:` line, its topic cut as dispatch cuts it; a finisher row matches by its repo's path;
  helm's plans (the vertical's new `plans` source) name same-plan siblings; a floor check that never read
  (`floor_known`, the check by default) leaves a landing unknown, never a pass; `verdict --write --json` prints
  the JSON; `--night` writes under usage-report's data folder and host name, the folder `pull` carries; the
  intake reads the sextant entries of the 14 days to the look. `bin/trim`, `trimlib.py` and the core's
  `transcript.py` join `autofinish_leaks`: the fence decides whether a confidential scope's rows reach git.
- usage-report: a row's branch is part of its key, so a session that lands one branch and goes on to the next the
  same day files each, each row under its own calls' project. `branches` re-splits past days from the transcripts
  that still hold them under a lock shared with `collect`, and retries a failed or empty run the next day. The push
  keeps a known target's older days, matches a short fence word as a token only, and escapes an rsync name only
  when it holds a wildcard; the global report fences what the push strips. (trim-usage-key)
- trim's G2 line and statusline's and interruptions' prose say "skipper" (helm-vocabulary H2, 2026-10-29); the
  ledger's `driver.manager`, `manager_cost` and `manager_design` keys keep their names.

- `trim collect` joins four more kinds of landing (trim-join-3, 2026-10-29): a run `NOT_BUILD` reads as landing
  nothing (a `bench-` topic) builds its own branch when it was dispatched for it and nothing else built it; a run
  whose CSV rows never name its record's branch landed the branches they name, with the record's arm (never a
  branch another build run's record calls its own); a dispatched run with no record or log here (the other
  Mac's) reads its arm from its CSV's main-chain model and effort; a `<branch>-<digit>` head joins like `-land`.
  Either alias applies only while the head has no run of its own (a typed `/finish` that renamed it is none),
  the base never landed and no other run-less head shares the base; `landed` is read from the 14 days before
  the window too. A typed session's share is its rows in this repo alone (the CSV names the session's day branch
  on its rows in every repo, so a session that crossed into another one was counted whole). A branch only its
  transcript names joins as `seen`, typed only where nothing else ran on it, and the transcript counts a branch
  only on a line whose cwd is this repo's checkout or a worktree of it. A tie goes to the later name in the CSV
  and the transcript alike; a gate row is the newest of a head's names; rework's same-plan read finds a `-land`
  head's plan through its builder.
- trim.sh deletes under HOME through `rm_own` (the core's lint, 2026-10-27).
- `usage-report push` and a per-host `push` list in `plumb/usage.json` (trim-cross-host, 2026-10-27): a
  host the others cannot reach by ssh rsyncs its own `<data>/<host>/` to each target (`user@host:path/<host>/`),
  with pull's flags. The tick runs it after collect, at most once an hour, and only when the folder changed
  since the last push or that push failed; a failure is a `push …: FAILED` line, never the tick's. A target
  whose last folder is not this host's own name is refused (it would overwrite another host's day files).
  `push` by hand runs at once and exits 1 on a failure. A host without the key does nothing.
  It sends a scratch copy of the day CSVs alone (`calls/`; limits, accounts and the review gate's log stay),
  each without a row the global report would fence — a confidential scope's project or its group folder —
  and with an open title naming such a scope blanked; a torn registry sends nothing and fails the push. A dot
  file or a day file that does not parse stays here, named (the D1 relay: a scope's berth may be this host alone).
  The fence widened (the D2 relay, 2026-10-28): a row in a confidential scope's scratch folder is dropped (the core's
  `scope_match`), so is an open row whose project holds a confidential word, and an open row's branch, skill,
  agent or title holding one, as a substring, is blanked. The push is a mirror (`rsync --delete` into the
  target folder alone), so a stale copy there is removed by the first push. Where the overlay is installed and
  no registry file exists, the push refuses, as on a torn one. The third review (2026-10-28): a copy with no
  day file to send (no `calls/`, an empty one, only days that do not parse) is refused, so the mirror never
  empties the target; a day file that does not parse is excluded, so the target keeps its last good copy; and
  rsync compares content (`--checksum`), since a re-fenced day may keep its size and mtime.
  The landing review (2026-10-28): the fence is session-wide, in the push and in the global report alike
  (`fence_rows`): a session with one fenced row is fenced on every row and every day, so a worker's row after a
  `cd` to an open folder no longer carries the session's title and branch out. The push's due check reads
  `calls/` alone, and a push that raises still writes its marker, so it waits its hour.
- `crew-report` reads the core's attribution (attribution, 2026-10-27): a session, or every session
  under a folder glob (relative to `projects_root`, worktree part kept), attributed to another project by a row of
  the core's `attribution.jsonl` (`regatta attribution add|list`) moves its typed-prompt time and its model cost,
  a subagent's included. The rules live in the core's `common.attribution`; crew-report keeps none. The report
  adds `attributed: <n> sessions, <m> path rules — <min> min, <cost> moved`. No verb, file or config key of its
  own. usage-report's keys are unchanged; suite `tests/crew-report-attribution.sh`. Needs the core of the
  same release (`under_projects`, `projects_rel`, `attribution_match`): with an older core every report fails.
- `trim collect` joins a session to every `claude/*` branch its CSV rows name (trim-join-2, 2026-10-27), each
  landing with that branch's own rows' cost, review and first call; the rows naming none go with the branch it
  named most, so the shares sum to the session, and its end context goes with the branch it worked on last. A
  run record's branch is still the run's whole. The CSV names one branch per day and session, so the split serves a session that moved on a day later. A
  `<branch>-land` head, a skipper's hand rename of a seeded branch whose finish stopped on "not pushed", joins its builder under the name without it beside the finish that named it.
- `bench drive` is tethered (bench-tether, 2026-10-27; finding 6 of the night-landings digest): before
  each start it stops once the session that started it is gone (its claude, from `CLAUDE_PID` or the
  walk up `ps`), once `--until` passes, or once the runs' login is parked, locked or past its week
  ceiling by lighthouse's `account limits --cached`, matched by home, or not eligible there (overage on,
  `same_as`); a reading over 2 h old tells nothing; one `STOP:` line says why, exit 0.
  Run by hand with neither a session nor `--until`, the session stop is off as before.
- usage-report's day files gain a last column, `branch` (trim-join, 2026-10-27): the `claude/*` branch a
  session's main-chain calls name most that day, an agent's only where the main chain names none; a file
  from before it reads as empty. `usage-report branches [--days N]` fills it in this host's past files from
  the transcripts and the archive still here, changing no other cell, and the tick runs it once per host
  (`.branches-filled`). `trim collect` joins a session by it between the run record and the transcript
  (join `usage`), so a typed session whose transcript Claude Code pruned still finds its landing. `usage` ranks under
  `transcript` when a re-collect merges, and the verdict counts a landing with no readable arm with the unjoined.

- The week (trim S5, 2026-10-27): `trim … --night` keeps the ledger in the core's log dir,
  `<log dir>/<host>/trim/<repo>/<vertical>`, so Aurora's night never dirties a primary checkout and the host's
  folder `pull` copies carries it to the Mac that renders; `verdict --write` files the verdict as `verdict.json`
  beside it (refused or not) and prints its state in one line. usage-report's daily report carries one `Trim:`
  line in its headline from those files, every host's (`<data>/*/trim/`) and the log dir's: each verdict's state, marked stale
  past 8 days, a confidential scope's (or every one, the registry torn) counted and not named.
- `trim collect|report|verdict` (trim S1–S2, 2026-10-26): one row per outcome joined from the usage CSVs, run
  records, dispatch logs, transcripts, review-gate rows, merged PRs and their diffs, finisher and bench rows, as
  weekly JSONL records; a scorecard; the verdict (one-sided Beta bound over precommitted looks, cost ratio, CUSUM,
  a floor breach or an unjoined ledger refuses, exit 3). Refuses to collect for a confidential scope or a torn registry.
- usage-report's tier mix counts `principal-worker` and `principal-architect` as tiers of their own (principal
  tier S2), not "other agents".
- The reports rule (confidential-reach S3, 2026-10-26): crew-report reads the core's `gather_fence` as
  usage-report does — a confidential scope's project, its group folder's, their recordings and reading
  lines read `(confidential #n)` and still count in every total, a session opening in one counts as
  `(confidential)` among the first prompts, a torn registry fences every project. usage-report's global
  report gains "By scope" (an open scope by name, a confidential one `(confidential scope N)`), and
  `render` writes each confidential scope's own named report to `reports/usage/<day>.md` and `latest.md`
  in its anchor, only where the fence calls the folder confidential; never published. Past reports stay.
  A file there that is a link is replaced, never written through; `reports/usage/` goes into the anchor's
  `info/exclude` (untracked files would stop sync.py fast-forwarding its main); one scope's failure no
  longer costs the later scopes their report; an open-quoted row of a confidential glob names no project, skill or agent, and crew-report fences such an unregistered checkout too; the node report goes through a fresh `mkstemp` file, so a link at its temp name is not written through.

- usage-report's fence (the confidential stopgap, 2026-10-26): a row whose project is a confidential
  scope's (the core's `gather_fence`) counts in every total and is named nowhere — its project and title
  read `(confidential)` (a title numbered per session, `(confidential #1)`), a project's own skill or agent name too — in the report, the line and the log;
  a torn registry fences every row, and so does a session in a folder holding a confidential checkout;
  an open row's title that names a confidential scope or repo reads `(confidential)`. `numbers` keys a confidential scope's pass `(confidential)` unless
  `--scope` names it, which knowledge-numbers now passes. The CSVs and past reports are unchanged.
- usage-report's `extra_usage` sample is the core's `extra_usage()` parse, the one lighthouse's
  `account` reads its probe with (costs S8, 2026-10-24); the sample is unchanged.

- The usage tick runs lighthouse's `account refresh` first (orca-launcher S4, 2026-10-25): launchd starts it
  through claude-host every 15 min, so the hooks' local copies of the tenants and logins files stay fresh.
- `bench/builders/`: the builder bench — `bench run` rebuilds a landed task from its brief with one model
  arm in an isolated clone and grades it with the landed tests through wharf-runs' `check`; `drive` runs a
  plan under a budget ledger (2026-10-24).

- `usage-report` reads a `shares` list in `plumb/usage.json`: each watched project gets a "share of the
  week" row in the report's levers table, and `usage-report share --cwd DIR` prints one line when the
  project DIR is in has a `warn` mark and its last 7 days pass it; `tier_check` adds that line at the
  first prompt (embark 2026-10-24 D10). An entry whose `label` is not a string keeps its row under its
  project name, and one whose `warn` is not a finite number gets no line; a project
  written with slashes (`harbor/`) reads as the project. A row or a session in a watched project's
  subfolder counts as that project's, the longest watched match winning, unless the fence hides the
  subfolder itself (a confidential checkout a scope names by a glob).

- The plumb scrub (2026-10-22): the files B8 moved in are public. Their private values come through
  the config dir (README, "Private values"): `plumb/usage.json`, `plumb/dispatch-host` (G3's Mac, no
  longer the first line of `wharf-runs/ssh`), `plumb/tier-rules`, and the core's, atlas's and
  lighthouse's keys. The limits widget runs `regatta account`, found through the `home` file. The
  suites run on fixtures of their own config dir and need no overlay. Two dated runs left `bench/` as
  records (the design run of 2026-10-04, the reviewer model bench of 2026-09-29); `score.py` and
  `review_sheet.py` take the post-hoc rule's repos as `--apply`.
- Each scope pass's cost (knowledge-layers S5, 2026-10-22): `usage-report numbers` carries
  `scope_passes` — sessions and the API-price proxy per scope, from the sessions whose prompt is
  `/aurora dream --scope <scope>` — and `knowledge-numbers` prints it as one row (`--scope`: that
  scope's alone).
- Gather bounded (knowledge-layers S4, 2026-10-22): `interruptions` keeps a confidential scope's
  rows in every count with their text, file and project blanked (`(confidential)`), leaves them out
  of `--list`, and counts its untrusted repos unnamed; `knowledge-numbers` sums its repos into one
  `(confidential)` row and counts its unlinked memory the same way. Both take `--scope <scope>`
  (that scope's rows alone; knowledge-numbers hands it to interruptions).
- `interruptions` no longer crashes on a multiSelect answer stored as a list: it is joined, then
  judged (it failed on this Mac's week of 2026-10-22, so knowledge-numbers' row read "no output").
- The account registry and usage-report's config are read from the config dir only (2026-10-22):
  `lighthouse/accounts.json` ($ACCOUNTS_FILE over it) in `tier_check`, `usage-report`, `interruptions` and
  `knowledge-numbers`, and `plumb/usage.json` ($USAGE_CONFIG) in `usage-report`. The old fallback was a
  path into the owner's vault, which a work login is refused; the overlay links both into its `settings/`.
- The wharf rename's S6 (2026-10-20): `bench/`'s prose says launch for a merge, and "come in" for a run's
  result arriving.
- Carried from the overlay (the wharf rename's S5, 2026-10-20): `knowledge-numbers`' G4 list follows
  helm's files to their new names (`bin/helm`, `helmlib.py`, `helm_render.py`, `test_helm.sh`,
  `test_wharf.sh`; `bin/plan`, now a shim, printed beside); `interruptions` says launcher. A checkout
  from before S5 (no `bin/helm`, a `planlib.py`) counts the old names instead, so an overlay whose S5 has
  not landed keeps a comparable G4.
- `day-report` finds tidy's weekly host by the registry's role `night` before `aurora/host`.

## 0.4.2 — 2026-10-19

- `reports` defaults to `~/.local/state/regatta/crew-report` (was a folder under the projects
  folder that named one owner's layout). A deployment that publishes sets `reports` under the
  publish tool's root, which refuses a file outside it; without that, the weekly publish fails
  with one `publish FAILED` log line and the report stays local.

## 0.4.1 — 2026-10-19

The /finish review's fixes.
- The zone is the system's named zone (or `tz`, or `$TZ`), not today's fixed offset: weeks across
  a DST change meet with no hour lost or doubled.
- A fork (/fork, pickup's move) gives its inherited rows back to the source session, so the
  person's own lines after the move count; the default pickup pattern matches the prefill only.
- Cost: usage-report's keys go through crew's own project mapping (a subfolder's cost joins its
  repo); `--this-host` keeps this Mac's rows. A path in another user's home under the same root
  maps as this one's.
- Measured reading: a run across Sunday midnight keeps Sunday's side at any gap; `ts` as epoch
  seconds is read; `read_gap_minutes: 0` is applied; `drained: <time>` after a good drain and the
  stale line only without one; `Opened without a heartbeat (docs)` per project from keel's
  `opens.jsonl`. The drain runs in an empty folder with 300 s.
- `--write` writes latest.md only for the last complete week, refuses `--until`, and publishes only
  with `--publish`, which the job's plist carries. `install.sh --schedule` names the main checkout
  from a worktree and retries a bootstrap once.
- Not-counted tallies and first prompts are over the week alone; a text first prompt shows as a
  digest of its first 40 characters. The prompt-rule warning looks at prompts, not rows.
- Estimated reading: `reading.include`; two repos adding one path are two docs; the static HTML
  reading survives an unclosed `<head>` or `<tr>`; a Chrome render cannot abort the report (90 s).
- Recordings: est. and unresolved counts follow the kept files; unreadable note folders are said;
  an audio root matches whole path segments. Login dirs: the default one is read when the registry
  names none of its own.
- Peers can be pinned with `CREW_REPORT_KEEL`, `CREW_REPORT_PUBLISH`, `CREW_REPORT_USAGE_REPORT`.

## 0.4.0 — 2026-10-19

- `crew-report week`: measured reading. The heartbeats keel files for a doc's course page
  (`reads`, rows of `reads.jsonl`: doc, repo, branch, path, ts in UTC, who) are joined per project
  and doc at gaps up to `read_gap_minutes` (default 5) into runs spanning `[first - 1 min, last]`;
  tabs and docs of a project in one minute are one minute. The `reading` column is the project's
  measured minutes; the total is prompts, recordings and measured reading as one union, overlap
  counted once. The 10 / 30 columns move the prompt gap only. `est. reading` is unchanged and still
  never added.
- New config keys: `reads` (a list of files, default `["~/.local/state/memo/reads.jsonl"]`), `viewer`
  (the `who` to charge, `""` = every viewer, the distinct count printed) and `read_gap_minutes`.
  Another viewer's minutes print as `other viewers: n min` and are never charged.
- Under the table: `reading raw: n min` before overlap removal, `docs added: n; … with a course: m`
  per project, `last drain: <time>` (and a line when it is over 6 h old), and what is not measured.
- `week` first runs `keel sheep drain` once (120 s at most) and says in one line if keel is missing
  or the drain failed, then goes on; `CREW_REPORT_NO_DRAIN=1` skips it. keel's subcommand is built
  in another step: until it lands, the report carries `drain: failed — exit …`.
- G6 (the first week of heartbeats against opens) is checked by hand the Monday after this lands and
  its figures written here.

## 0.3.0 — 2026-10-19

- `crew-report week --write` publishes. New config key `publish`: `""` (local only, the default),
  `"vault"` or `"data"`, the scope of lighthouse's `publish` tool, found through `common.tool()`.
  The tool absent: the report says "local only"; a failure is one log line and never fatal.
- `install.sh --schedule` writes and loads one launchd agent running `crew-report week --write`
  on Mondays at 07:30 local; `--remove` unloads and deletes it; `--check` also says whether it is
  loaded. `PLUMB_LAUNCH_DIR`, `PLUMB_LAUNCHCTL` and `PLUMB_LABEL` override the plist folder, the
  launchctl and the label. Nothing is scheduled until `--schedule` is run.
- A weekly pass fits the 2-minute goal (G5). A cache folder (`cache`, default
  `~/.cache/regatta/plumb`, `""` = off): rendered HTML docs' word counts by text hash, and each
  transcript file's prompt candidates by path, size and mtime (digests where text would be, no
  prompt text). Docs are read with two git calls per repo, not two per doc, and Chrome renders four
  at a time. The 2026-W42 report printed the same table before and after. On a loaded Mac the
  pass took 1:43 before (2:54 on an earlier day), 1:28 with an empty cache and 0:06 with a warm one.
  An AskUserQuestion answer is now matched to its question within one transcript file only.

## 0.2.0 — 2026-10-19

- `crew-report week`: recordings. Notes (`notes`, `audio_roots`) selected by a project's `terms`,
  one recording per audio file, length from afinfo, ffprobe or the note's size, joined with the
  prompts as one union per project; the total column is that union.
- `crew-report week`: estimated reading, reference only and never in the total. The docs a
  project's repos added in the week (by author date, all refs, content at the newest ref),
  `exclude` and `reading.exclude`, 200 words a minute, HTML rendered by headless Chrome when found,
  else stripped statically; "docs added: n" per project under the table.
- New config keys: `notes`, `audio_roots`, `chrome`, `words_per_minute`, `exclude`,
  `projects.<name>.terms`, `.repos`, `.reading.exclude`.

## 0.1.0 — 2026-10-19

- First cut: `crew-report week`. Typed prompts per project from every login dir and the
  archive, deduped by uuid, with launchers' prompts dropped. One timeline, a 20-minute gap,
  10/30 beside it, ISO weeks in the local zone. The week's cost from usage-report when found.
- Replay of 2026-W42 cut at 2026-10-18 15:17 against this Mac's transcripts: the project of
  the hand run of that day reads 18 prompts and 52 min at gap 20 (the hand run: 52 min).
