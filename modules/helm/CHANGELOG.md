# Changelog — helm

## Unreleased

- idea-start S27 D1 (2027-01-02): a Course selection that only refreshes number leases' `seen` clocks keeps the origin
  proof valid. The revision still validates the whole state and covers idea event ids, offers, answers and stops;
  regression cases exercise a real selection refresh and substantive or unread lease changes.

- `ask answer` from an owner's route goes over a stand with no `--force` (keel-stood-saves): an item `keel stand` closed
  for want of an answer read as answered already, in the command, in a pending row at `ask apply`, in the answer store and
  on origin before a fresh run. The owner's word passes all four; a skipper's or an unattended caller's is refused as
  before, and no board shows the item as open. It needs a keel with `stood_waits`; with an older one nothing changes.
- idea-start S27 third landing review (2027-01-02): message peers read `wharf-runs/ssh` with the shared ssh-row reader, so a
  note or a split alias there never reaches ssh as the host; a bare word after a note on its own line of several words is
  again a row that refuses the roster, never a dropped one. The way to retire a board host detaches its room last.

- The B3 tick fixture registers the scratch checkout named by its run records and supplies an exact-key default-login pick for classification, preserving its classifier, cache and shadow assertions under the S20 registration fence.
- idea-start S27 fix verification (2027-01-02): reviewed the shared ssh-row reader and the restored IPv6 loopback handling
  against both saved findings and their cases. The room-retirement instructions now distinguish a missing cache pin
  from the `helm/board-space` fallback; S10's carry and the owner checklist include the missing-pin recovery.

- The backlog reads past a blank line in the desk's verdict log, where lighthouse's `ops ingest` took a confidential
  scope's row out; such a line used to read as a torn log and would have stopped every bug start.

- idea-start S8 (2027-01-01): `bin/backlog_attempt.py` splits one idea's start at each outside write (`begin`, `seed`,
  `send`, `settle`), each after the row holds what a later pass needs to find it again; nothing calls it before S10. An
  attempt on a row now keeps its size, home, brief digest, branch, tip and queue grant (`seeded`, `queue_grant` in
  `backlog_rows.py`), and a raw idea item prices each way (`way_usd`). A tapped choice that waits, or is kept after a
  refusal, now stands as a Go does: a second, different one stops the idea instead of replacing it
  (`backlog_answers.standing`). A yes refused under a stopped run no longer makes an old tab's stop read as a new one.
  `backlog_idea_brief.target` refuses a home that is not on the worktree workflow, where `pickup seed` could make no seed.
- Stall classification groups by the original `repo_path` or `dispatch.repo` and the previous short repo claim. Path-bearing Claude calls require one vetted registry key and a successful login pick; failed groups still raise independently, with the existing prediction cache, shadow log and key backoff (jev-gates-split S20).
- `ask poll` no longer starves the lookout (keel-stood-saves): it is the pass's last job, and where the tick and the board
  both ran to their limits nothing was left for it, two passes in three on a busy laptop. A pass after one that skipped
  or cut the lookout runs it before wharf's step, the tick's 520 s kept back, and not again at its end (`lookout_owed`, its
  note `lookout-owed` in the ask cache). One cut there too goes back to the end in the next pass, so it and wharf's step
  never starve each other for good. Every other pass keeps its order.

- idea-start S27 second landing review (2027-01-01): a cache root that lost its room's pin keeps that room open, where
  another root's drain closed it and every yes then waited; the fleet's ssh rows, for origins
  and asks alike, read past a note and take an alias from the next line; a peer's refusal says `board origin proof missing`, not that this host's state is unread.

- idea-start S27 root-lookup fix (2027-01-01): room retirement drops only roots proved absent by stat. A transient lookup
  failure keeps existing room epochs open, so recovery creates no false gap or signed-Save hold needing hand settlement.
  The regression exercises a real symlink loop, recovery, Save eligibility and later retirement of a truly absent root.

- idea-start S27 fix round (2027-01-01): a removed origin's saved ssh alias precedes a still-discovered bare name;
  peer drains take their timeout from the endpoint alarm's remaining time after imports and roster checks. Room retirement
  waits for two recorded drain days, so idle days cannot make the first returning drain close another live cache root's
  room. Regressions cover the real peer transport, remaining alarm budgets and a second root waking after three idle days.
  Documentation distinguishes a signed yes still owed from a room's non-authorizing forwarded answer.

- idea-start S27 landing fixes (2027-01-01): a backlog-only drain never saves another cache root's snoozes as its own;
  a repo registry that does not read is no proof that a host has no checkout; an answer from before the inbox waits for the
  writer to say whether its stop stands; vendor builders' ssh lines are no board origins; a retired host is still asked by
  the ssh alias it had; `helm/board-space` unread no longer falls back to an older pin, which closed the live room; a room
  a host comes back to goes on from its last event read; cache roots with rooms of their own leave each other's open
  (`actions.rooms.json`, beside the inbox; it closes no room in its first day). With no checkout, a room's yes ends as
  forwarded and a signed one is weighed again without a write, so it never stops a newer choice. A host whose board moved rooms holds every yes on the backlog until its
  lost-tail record is settled: run `helm inbox` there once, a day or more after its first drain on this version: the record
  closes no room before that. It also needs drains recorded on two different days before the closing pass.

- idea-start S27 review fixes (2026-12-31): admission rechecks the current strict room binding, so moving or losing
  that binding requires fresh collection outside the admission locks. Reassigning a closed room opens a new epoch,
  preserving its old cursor and attended settlements. Legacy stops keep their cutover timestamps.
  Backlog-only drains leave unrelated requeued answers for normal discovery and cleanup. Regressions run through
  `tests/test_board_proof.py` and the real S26 verifier; F4 repeats F2's closed-room defect.

- idea-start S27 (2026-12-31): `board_origins.collect` requires a fresh, request-bound local drain proof from every
  declared board origin, including offline hosts and removed hosts whose work remains unproved. The complete private
  inventory is checked against configured Macs and fleet SSH hosts on both sides. Peers drain backlog input alone;
  a host with no checkout needs fresh writer evidence before refusing its local Save. `recheck` compares local inbox
  positions/revision, Course revision and a monotone stop sequence under admission locks, without a network call.
  Identical Course Saves keep their sequence; an unread prior state cannot be overwritten by a stale in-memory copy.
  Moved rooms leave explicit lost-tail records that the existing attended settlement may cover. No starter is enabled.
  Cases: `tests/board_origin_cases.py`, through `tests/test_board_proof.py`.

- Reports (2026-12-30): the owner's time shows no assumed reading; its parts are typing, pages, recordings and VS Code.
- park-wakes-redo S17 (2026-12-31, docs/park-wakes-redo-2026-12-22.md): `tug_score.action` classifies S17 peer landing
  transfers (`op="redrive"`, `act="land"`, `state="queued"`) as `"land"` instead of `"resume"` (`tests/test_tug_score.py`).
- idea-start S26 (2026-12-30): `helm_render.act_drain` and `act_drain_fresh` now assemble and strictly verify a
  versioned local drain proof (`board_drain.assemble_proof`, `verify_proof`, `validate_child_result`) and return
  `complete`, safe fixed `blocked` reasons, `pending_stops` and `proof` alongside `drained`, `receipts` and `lines`.
  Every required source (`"log"`, any distinct cache log, and the active room or proved absence), exclusive `act.lock`
  ownership (failed `flock` now stops instead of running unlocked), deadline bounds, board-state copy writes
  (`write_board_state` now reports unwritten copies beside the log), committed inbox positions and revision, recognized
  terminal outcomes, and S28 by-hand settlement ranges (without private `by`/`why`) are checked; uncovered rooms,
  omitted handlers, and crashing, timed-out, malformed or mismatched-attempt children fail closed. `complete` speaks for
  the backlog's inputs and answers alone: a hail, a land or another doc the time budget left does not clear it. Waiting backlog
  answers now get fixed-reason `retry` receipts (naming `helm inbox` where a record must be settled); one for a room answer,
  or on a host with no clone of its repo, stays on that host (`local_only`), so it does not replace another host's `pushed` on
  the shared page. Every deploy now builds in `overview-whole/`, a board that strips guarded cards too, so
  `overview/` keeps those waits for this host's own board and the deployed page never holds one. `do_POST` distinguishes torn board/inbox files (`board_drain.torn_state_reason`) from busy, lock or
  partial waits. Cases: `tests/test_board_proof.py`, `tests/board_deliver_cases.py`.
- VS Code extension (2026-12-30): focused time runs on until 5 minutes after the Mac's last key, press or scroll
  (`src/input.ts`). VS Code's own `active` ends after about a minute and hears neither a webview nor a scroll, so reading in a chat panel was not logged.
- idea-start S25, the landing's review (2026-12-30): a waiting backlog answer the page sends again under a later time is a
  replay, no conflict (`board_inbox.digest` leaves its `at` out). The owner's signed yes to words a room answer had written
  already counts as the owner's when another choice comes. A local commit of a choice refused as conflicting, or of an answer
  origin holds by another commit, no longer goes out with the Course pass or leaves the branch diverged
  (`backlog_course.spent`). A viewer who is not the owner sees one refused receipt. The upgrade's notice goes only to the stop
  that holds the question, never over a pushed receipt. One delivery that raises leaves its own row owed and stops no other
  action, and deliveries take the drain's share of its deadline. After such a branch is dropped the Course pass reads on from
  where the two part, a rebase of the branch in any worktree counts as having it out, the upgrade's notice is saved before the
  pass goes on, and a room answer kept in the log is dated when it was kept.
  An answer another host pushes while two others on its question conflict reads as pushed. A backlog answer from the shared
  board counts in `helm act --stats` and the day report again, from `actions.counted.jsonl`, which the drain never reads. Two
  conflicting answers older than a release are refused without the word "held". Cases: `tests/board_deliver_cases.py`.
- ship-order S5 (2026-12-30, `docs/ship-order-2026-12-29.md`): `helm_render.py` (`ENGINE_ALLOW`) passes `ship_at` on
  queue entries and `engine_adapter.js` sorts the Engine room queue by priority band, finish before build, validated
  `ship_at` (`START_MAX`, not future, else `queued_at`), `queued_at`, and `qid`. A place lent by a waiting step, and a
  `low` entry aged to normal, are the claim's alone and not drawn (`tests/engine_proof.js`,
  `tests/test_engine.sh`).
- idea-start S25 S2 follow-up (2026-12-30): a retry of an unpushed backlog Save proves that the validated commit descends
  from the judged origin tip, then pushes that immutable commit with an exact lease on the tip. A deletion or rewind
  between validation and push leaves the answer owed; moving the local branch cannot send unjudged work. Missing tips or
  unread ancestry send nothing. The workflow drops two redundant exclusions already covered by `modules/helm/bin/` and
  retains both leak-list entries. Cases: `tests/board_deliver_cases.py`.
- idea-start S25 fix round (2026-12-30): upgrade stops keep a saved receipt naming their question, including a duplicate
  acknowledgement after a lost reply where the writer confirms the stop still stands. A requeued diverged answer already
  settled as pre-upgrade history by another cache asks for the answer again. Receipts recovered after a killed pass retain
  the answer's time, words, signed item hash and shared-board warning, and recover a settled requeued room answer even after
  its event is gone. The README names the old unpushed local commit that the next Save carries. Cases: `tests/board_deliver_cases.py`,
  now also runnable alone through `check --only`.
- idea-start S25 (2026-12-29): `helm_render.act_drain` now snapshots persistent and cache action logs (`board_input.take_logs`) and the bound room (`board_room.take_room`) into `board_inbox` before the general drain, delivers every un-narrowed backlog item to `backlog_board.deliver` (`board_drain.py`) before any backlog document Save, withholds backlog Saves while narrowing is unacknowledged and non-stop Saves while any source is incomplete or an unresolved blocker stands, stops conflicting signed choices instead of superseding them unseen, reconciles pre-upgrade history without replaying historical side effects, persists authoritative Save outcomes in `board_inbox` before writing `board-state.json` or pruning receipts, and keeps uncertain pushes, missing clones and retries past the display limit outstanding. The first write freezes what the board had drained and when (`cutover`): such an answer is told to the writer once more as `old`, a stop among them is named in the drain's lines, and none is saved to a page again. A file at the backlog doc's path on any other branch is a doc like the rest. Also settles S20's `backlog_rows.ledger_stop()` earlier-stops condition and S24's three remaining delivery regressions (`PLAN_NO_PEER`, `asklib.peer_alias`, far-side `WAIT` alarm). Cases: `tests/board_deliver_cases.py`, `tests/test_board_inbox.py`, `tests/backlog_board_cases.py`, `tests/backlog_row_cases.py`.
- The owner's time on the board and in VS Code (2026-12-29, `docs/owner-time-2026-12-29.md`): the extension appends each
  spell its local window is focused and in use to `state/helm/vscode-time/`, times, a digest of the checkout and the worktree's name, never a path
  (`vscode/src/spells.ts`). `bin/board_seen.js` and `board_seen.py` do the same for the board on screen, one room event an
  hour, the owner's own alone and bounded in number, length and time; `helm_render.py` loads the page's part and drains the
  events once it has the pass's answers. Cases: `tests/test_board_seen.py`. `idea_capture.py` takes its list of agents' marks from the core.
  The daily report shows the day's time as one bar by part, with the overhead said to be some of the same minutes, that
  reading is assumed and not measured, what no log saw, and the longest sessions with their links. `day_brief.owner_time`
  hands the board these fields alone: a session whose title or scope is confidential loses title and link, its minutes under
  "other sessions" or, for a confidential scope, in the one line "confidential scopes"; the model's packet holds totals. A day
  read under another fence names no session until it is read again: `day-resources` keeps the key with each day. A room that did
  not read is asked for viewing times again after 15 minutes, not at every pass. A day
  counted the old way renders as it did and is no usual figure for a new one.




- answer-to-merged-branch-redo S4 (2026-12-30): `ask.new_briefs` and `ask.brief_reused` prove post-landing brief-only
  branch reuse at the confirmed origin tip by bounded `HEAD` reflog creation order against the content match or strict
  ancestry past the newest merged PR head for the configured base, ignoring commit clocks and unrelated tip changes (by
  the reflog an original brief amended or committed again is not new, and one judgement asks GitHub at most once for all its briefs);
  `ask.branch_landed(..., confirm=True, fresh=True, reuse=...)` returns a separate reuse proof to writers without
  changing listener reads, `helmlib.doc_item_open` decodes non-UTF-8 blobs with `surrogateescape`, and
  `helm_render._drain_doc_road` re-judges remaining waiting items after partial main settlement
  (`tests/test_landed_answers.py`).

- queue-root-cause S45 (2026-12-28): `lander_tick` reads `tug_skip`, passes `--skip` to `pr stuck`, filters PR rows by
  `(repo, pr)`, marks repos unread when the claims store does not read, and acquires action-time CAS exclusion before
  driving `refinish`, lander roads and `upkeep` (`lander settle`, resolving the PR number from `autofinish.json` and
  `lander.json`) on tug-configured scopes (`tests/test_lander_tick.sh`).
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- answer-road-redo S6 (2026-12-29, `docs/answer-road-redo-2026-12-22.md`): `ask`'s `claude_question` now queries
  `build-review stands --vendor` (moved together with `dispatch`'s `claude_excepted` now that `Redesign? C` runs on
  vendors too), so resuming an answered `Redesign?` B or C no longer forces Claude (`tests/test_ask.sh`).
- answer-road-redo S6 owner intake (2026-12-30): an attended owner's answer carried by the open resume road
  defers a standing question's arm choice until fire applies and validates it. An empty `Redesign?` answered C
  through `ask answer --send-only` retains vendor eligibility; unread evidence still suppresses the draw.
- A question's card leaves out the receipt keel writes over a saved page note (keel-save-notes S1).

- idea-start S32 (2026-12-29): on the backlog's Course doc a room's yes gives way, on an idea and on a step, to a signed
  answer, a stop on either road, the owner's page Save and a guest's stop there. The owner's yes in the same words makes the
  answer the owner's. In one pass a signed stop stands over a room's stop, and that over a signed yes, whichever came last;
  an owner's answer is never replaced. A board hold on a release question answers it, so its number and box stay and the
  owner's later release on the page lifts it. A history that does not read leaves the answers for the next pass. Other docs' answers are judged as before. Cases: `tests/backlog_road_cases.py`
- idea-start S23 (2026-12-28): a board answer on the backlog's Course doc keeps its road and its event in the commit
  (`backlog_road.py`; `Board-Road:`, `Board-Item:`). Signed and room answers go in separate commits, only a signed one tied
  to its question grants, and the commit of a stop the idea took already holds nothing again after its release. Answers
  wait while a session holds the branch's worktree or left work unfinished in it, or while its git does not read (these two
  for seven days). A room's answer there leaves its card owed on the board. Other docs' commits are unchanged. Cases: `tests/backlog_road_cases.py`
- The daily report, second cut (2026-12-28, `docs/daily-report-2026-12-28.md`): Reports' Completed view opens on a short
  summary (achievements, issues with their blockers, anomalies) and the day's finished ships at full width, then the
  owner's time, infra and tokens per vendor. A landing joins its Course doc's step by the branch the step's stamp names,
  or by its topic, where all 592 landings of a week read "loose"; steps show once under their ship, and bug fixes and
  upkeep have sections of their own (`bin/day_ships.py`). Merges are read by update time, so a pull request open past
  the newest 300 is counted, and a late log line of an old merge no longer reads as a landing. `bin/day_brief.py` writes
  the summaries and collects the numbers in a job of its own; its model is the gate's `helm.day-brief` row, a repo the
  login walk routes elsewhere is never sent, and with no model the summary is counted (`tests/test_day_report.py`). The
  day's total and a finished ship's spend count every machine and vendor once read, where they were one Mac's rows.
  A fence set while the numbers are read holds before a model reads the day.
  A day read without a source (the CI machines, a vendor's other hosts) is no usual figure for one that has it, so a
  week half read no longer calls a normal day's spend an anomaly.
  A finished day keeps the steps still blocked at its last page build (`day_brief.put_blocked`), so its last summary, written
  an hour after it ends, names them.
- The daily report, third cut (2026-12-29, `docs/daily-report-v3-2026-12-29.md`): the summary opens on a headline and names
  what each project got done, up to 14 lines where five were allowed, written from the opening words of the day's pull
  requests as well as their titles; every achievement, issue and anomaly points at the ship, step or pull request it rests
  on. Blocked steps, stopped branches and answers carry their page's address, a finished ship its steps' dates and the
  pictures its own doc holds. A fork's clone reads its own pull requests (`bin/gh_prs.py`), where `gh` answered with the
  parent's and the fork's landings never showed. `bin/day_figures.py` finds a finished ship's pictures, up to two: its
  doc's own figure, its prototype's screen, its diagram; and draws a goal's numbers as bars where they compare.
  The page is drawn, not listed: the headline is its title, the top achievements are tiles, landings show by the hour and as
  dots per project, and a finished ship's card has its pictures, its goal bars and its steps on a timeline. A picture opens
  large on a click. The pictures are in `figures.json`, read once by key, so the state the page polls stays small.
  Export PDF prints the report alone, on A4 or Letter. No paragraph of a pull request, picture or caption that names a
  confidential scope is read or shown, and a changed fence removes every picture helm drew before it; keel's diagram cache,
  which drew a doc's Mermaid, keeps its copies.
- A confidential scope has the daily report too (2026-12-29, scope-console S9): `helm board --scope`'s `days` holds the whole
  day (landings by ship, finished ships and their docs' images, fixes, upkeep, orphans, stops, blocked steps, decisions,
  summary, resources), read inside the scope (`bin/scope_days.py`). `regatta helm report --scope NAME [--day DATE] [--open]`
  writes it as one page into the scope's `console/`, mode 0600, and is refused outside the scope. The summary runs on a login
  the scope may use, at most every 30 minutes a scope, its words kept in `console/day/` (`bin/scope_brief.py`): the scope's
  job, which started no model before, now starts that one. What is not read says so: other vendors' tokens, machines' cost.
  Ships and decisions read `unread` where the docs did not, and Claude's figure is a floor beside a machine that pushes its
  usage files, which leave a confidential scope's rows out. A part that fails costs itself, never the scope's document.
  The owner's time is the scope's total and its overhead, marked where it was split before the registry changed. In the report and
  on the scope's cards, another scope's ship with a step here shows as a token, never its topic or id.
  A ship's diagram and prototype are left out, as both are drawn through folders any session reads. The document has a
  fourth file, `figures.json`. The shared page's rows are unchanged (`tests/reports_rows_cases.py`); its readers now give git
  a doc's path by stdin, where a process list showed it. Cases: `tests/test_scope_days.py`.
- Reports list the fleet's own work alone (2027-01-01), on the shared board and in a scope's report: in a repo shared
  with other people a landing counts where its pull request was opened by the registry's `owner_account` or
  `machine_account` (a row read before authors were, by its `claude/<host>/<date>-` branch), and theirs are one line, "N
  merges by other people". A registry that names neither account counts every one. New list "Sent, not merged yet": ours,
  opened that day and still offered for a merge (no draft, no `WIP:`). The day's summary reads both rules, so a kept
  week is written once more.
- Include `meet-rig` in `tests/main_check_cases.py`'s nightly workflow suite-count checks (meeting-recordings S16).
- Backlog Course reads (2026-12-28): failed Git reads stop publication and keep page Saves pending for retry,
  preserving holds, answer authors and Open feedback. Missing documents and root parents remain empty; pruned
  dropped commits hold no pass. Releases dated beyond the clock allowance cover no later hold, including stored
  release times (issue [idea-release-ahead]). `tests/backlog_read_cases.py` covers the failures and retries.
  Legacy Go migration uses the branch history fallback when ancestry does not read, preserving its ledger word until proof succeeds.
  The existing transport-timeout fixture now measures its SSH call without counting Git's discovery probes.
  Failed-version regressions also check that the branch tip and page deployment stay untouched before retry.
  A plain `helm backlog` still lists an old Go whose proof does not read; only a pass waits for it. A dropped Save's commit
  git could not open holds the pass, a push that never started rewinds the branch, a Save waits where the state does not
  save, and the card of a hold no idea reads is kept while its Save waits.
- An unreadable classifier key holds the whole tick (2026-12-28): the first `unreadable:` failure ends the pass, one
  probe goes out every 30 minutes (`classifier-key.json` in the tick's state folder) and an answer ends the streak, where
  every repo and every new stall asked again. The line at a streak's start reaches `ask poll`'s log too. A repo that fails
  for its own reason keeps that reason, never holds the others and uses up no probe; every unsure stall is still raised, with
  the same words asked or skipped. The classifier is a module of its own, `bin/classify_tick.py` (`tests/test_helm.sh`).




- idea-entry S19 (2026-12-28): the composer reads the configured start word and time back while typing, distinguishes
  a trailing word that only asks from an unparsed time, and leaves the start decision to capture. Its parser preview
  is checked against sextant on both templates with a seeded parity corpus; the single draft and send lifecycle stay intact.
- idea-entry S9 (2026-12-28): the composer records on the local board. `board_voice.js` turns the microphone into a 16 kHz
  mono WAV in the page; `POST /idea-audio`, beside `/action` with its Origin and token, takes 10 MB at most and only a
  whole WAV, and files it with `sparks drop --audio`. The receipt is `kept`, since nobody has read the words yet, and
  Sparks stamps a start word in it `spoken`. The capture proof's road is `board recording (signed)`, bound to the upload's
  digest. The same send again is never dropped twice. Closing the composer stops the recording and keeps it, and
  the start word's read-back hides while there is one. Cases:
  `tests/idea_audio_cases.py`, `tests/idea_voice.py` and four reads per idea frame
- names-open S19 (2026-12-27): the Engine room keeps a host whose registry did not read as unread, in Needs too, now that
  `hosts` lists such a host's runs as unjudged rows; its card says how many were not judged, and neither the card nor
  the head calls them confidential. Where the host has no `dispatch-rc` either, both say so.
- idea-entry S18 (2026-12-28): the board's Idea button and I key open a single-draft composer. Sent words stay visible
  and locked until filing is confirmed; retries keep their id, refusals unlock the words, and uncertain outcomes
  require a warning before starting another idea. The configured word button sends a start request. Receipts and
  Course links show in the composer and toast; storage failures keep the draft in page memory. Decide opens the one
  unanswered idea. `tests/idea_composer.py` and the browser cases in `tests/board_selftest.js` cover the lifecycle,
  both roads, storage failure and a held Command-Return. Start-word read-back is deferred to S19. The landing's review
  tied that warning to the idea it was given for, showed a resend and a second failure, kept an idea's toast off one
  naming refused feedback, stopped a held I typing into the idea, and kept the phone's button in view over the save strip
  at any height. A held Return presses a composer button once, an answer in the press's own second is shown, an idea that may be filed offers
  no second send, and a page back from a full store never writes over another tab's words.
- The Engine executor's test guard refuses standalone calls even with an invalid bin argument, before importing the executor or writing fixtures.
- The daily report's summary is written in the last days of a week too (the owner, 2026-12-29): where no login is under its
  usual week ceiling, `day_brief.py`, and no other job, takes one under the bars a landing has: a login's finish
  ceiling, and its finish lend bar for another tenant's repo (`gate._finish_dir`), never past them in a login's last
  hours. The tenancy holds as before, and a scope's own report keeps the usual ceiling. Cases: `tests/test_day_report.py`.
- idea-start S4 (2026-12-28): the Course page, the backlog's JSON and the board's cached copy show an idea by its row alone
  (`backlog_answers.show`): its state, reason, time, amount and the questions it owes. A timed wait, a standing Go and a run
  owe none. A cached backlog is brought to the rows as they stand when it is written and when it is read
  (`backlog_course.refresh`), so a running idea never says waiting for Go; a row on another host, unreadable or of another
  revision reads `unread`. An open question now says to answer with its letter, for the page's `= recommended` holds it. The
  board ticks the choice that stands, else the recommended one. `tests/backlog_idea_cases.py`, `backlog_board_cases.py`, `backlog_proof.js`.
- idea-start S28 (2026-12-28): `regatta helm inbox` lists what the board's inbox owes that no drain recovers (a lost range of the
  room, an input that did not read, an answer whose number names nothing), without its words, and `--settle KEY --why TEXT`
  closes one record for an attended caller, with who, when, why and the positions it covers. A record that may name an idea
  waits for a stop on each one, read at the writer (`backlog_board.py`'s `standing`, over `deliver`'s road). New
  `board_settle.py`; `board_inbox.py`'s settled rows may hold `by`, `why` and `range`. `tests/board_settle_cases.py`.
- idea-start S31 (2026-12-28): `board_room.py` reads the room a second time where the first read does not follow on, and
  records what both show as lost: a `room_gap` with its first and last position, passed in the same replacement, or a
  reset, which closes the old source on a gap with no known end and opens `room:<space>#2` at zero. What one read alone lacks
  proves nothing, two reads that disagree save nothing past that place, and an emptied room is neither. An entry with no
  readable `seq` is kept with the event after it. An event that shows again inside an outstanding gap has the room read
  anew. A gap keeps `ok` False until S28 settles it. `tests/test_board_room.py`.
- idea-start S22 (2026-12-28): new `board_room.py` reads the board's room once a pass, from zero, each page overlapping the
  last by one event, and saves the unbroken run of events straight after the saved position with everything it owes. It
  stops at the first thing it cannot place (a hole, a first event past the next position, an entry with no readable `seq`,
  another event at the saved position, an end that is not the last event read, a page out of order or cut short), takes
  nothing past it and gives one fixed reason; `retained` still lists every action the read met. The pin and `helm/board-space` are read
  strictly: only a proved absence is no room. An unresolved record from the room is never cut (`board_input.py`'s cut stays for the
  logs); the room's claims at the top of its data and of a Save's items are stripped, and one that stands deeper is kept as evidence. A
  malformed event of a named sender who is surely not the owner is refused, never kept as work. Deciding that events are lost is S31's. Off `act_drain` until S25.
  `tests/test_board_room.py`.
- The landing reader's PR adapter forwards an optional recheck interval while retaining two-argument calls, so merged branches remain excluded from stalls (logbook #6949).
- The Engine room preserves spaced rule keys and full precision of compressor percentages when saving other headroom
  changes, verified through the real live-limit reader.
- The Engine room's Limits sheet displays and saves the complete headroom line, including a `segments` override.
- A venture note filed under the card's earlier words keeps them whole on the board when a private name equals one of
  their words, as the present words do (`backlog_ideas.public_proposal`; issue [old-venture-words]).
- The skipper's brief says what an ASK about a queued job behind a dead branch wants: a redo of that branch from main, the
  waiting job left as it is (`skipperlib.BRIEF`; park-wakes-redo S18).
- idea-entry S10 (2026-12-27): the VS Code extension's `regatta.idea` ("New Idea…", in the palette and on the Board view)
  asks for an idea in a text box and files it through `regatta helm idea --editor-act`, one JSON act on stdin. An act from a
  focused local window, handed over within two minutes by no unattended caller and no agent's shell, leaves a proof record
  with the road `editor (attended)`, bound to the act's id, text, time and dropped file, for idea-start S13; its start word
  answers `queued`. Any other act files too, and only asks; `--source editor` alone still grants nothing. An act's id files
  once. A text that was refused, or whose box closed, comes back in the next one; a second box takes over what the open one held; one whose outcome is unknown is never offered again. Running the CLI moved to
  `vscode/src/cli.ts`. `tests/idea_capture_cases.py`, `vscode/src/test/idea.test.ts`.
- `ask stored --entry <id>` keeps the rows that entry's own earlier fire put on origin until its run ends (`--end`), and
  counts none of them: dropped, a late resume put for one started a spare build (answer-road-redo S3).
- `ask stored --keep` reads the answer store and drops nothing: a fire's second read, after it merged main
  (answer-road-redo S3, 2026-12-27; `tests/test_ask.sh`).
- `stalls.judge_after_cards` drops an `after-gone` card once the queue says its predecessor can land again
  (`after-revived`), and shows the predecessor's merged redo as evidence of its own (ev26-dead-waits, 2026-12-27).
- idea-start S13 (2026-12-27): a closed capture eligibility test rechecks the keyed act, S5 guards, complete quote and
  plain build/research predicate, preserving every spoken text wait. Board token proof alone asks. An idea typed in VS Code is
  eligible where its attended record on this host matches the filed drop, was `queued` and holds no owner step, and asks
  otherwise, its card saying why;
  a memo without a library binding says why on its card. No admission is enabled. Starter and capture fixtures cover it.
- zero-limits-split S1 (2026-12-26): the Engine room says `paused` for a host whose run cap is 0, with the runs still going
  there, and an entry pinned to it says why it waits; it read as room, with a cap of `—`. The free slots are counted host by
  host, so a paused host's runs take none of another's (`tests/engine_proof.js`).
- `helm_render.memo_cards` now logs one stderr line and records a short `_MEMO_NOTE` line on `overview()`'s non-JSON
  output when `keel list` times out or returns an unreadable answer before returning `[]`, so `ask poll`'s `poll_board`
  writes it to `ask-poll.log` (`tests/test_doc_pages.py`; ev26-keel-walk).

- idea-start S24 (2026-12-27): `backlog_board.py`'s `deliver` brings one board answer to the backlog host's `board_stop`, here or
  over ssh within 30 seconds, by the configured fleet alias before a peer found by its name. It takes an outcome only from
  a whole reply bound to that event; a lost, late or foreign one leaves the answer owed, and the same one sent again stops
  its idea once. No tool calls it yet (S25). `asklib.peer_ssh` no longer raises on output that is no UTF-8. The fleet alias reader moved from `helm_render` to `asklib.fleet_alias`.
- park-wakes-redo S11 (2026-12-27): an adopted step whose build the queue ended because no brief came to its branch leaves
  its ship, though the branch still stands (`adoptlib._leaves`).
- `helm_render._drain_doc_saves` finds a branch's worktree by keel's `_branch_wt` where keel has it, and leaves board
  answers, takes and feedback undrained while that worktree is detached mid-rebase, held or not; one older than
  `RECEIPT_DAYS` is refused with a word that names the rebase (`tests/test_board.sh`; keel-approve-split S4).
- idea-entry S17 (2026-12-26): board and CLI idea capture without starting work (`bin/idea_capture.py`, `bin/helm_render.py`,
  `libexec/helm`). `act_drain` handles `kind: "idea"` through `sparks drop` (4,000-char cap, `--source board` on the local
  server's verified token road, `--source room` on the deploying host alone for room events so a room start word only asks,
  `--source board_log` on an unverified local log line), retries transient drop failures once, deduplicates second taps and
  purged-cache replays, never repeats a drop whose outcome is unknown (its receipt says it may be filed), refuses a room
  idea older than 7 days that this host has no record of, and stores durable MAC-bound token capture proof in `actions.idea-proofs.json` (mode `0600`) for
  idea-start S13 alongside non-secret `capture_proof` metadata on the `actions.jsonl` act. Added `regatta helm idea "<text>"`
  (`--start`, `--source`, `--config`, `--dry-run`, `--json`) and `queued`, `refused`, `yours` (keel's held-act floor) and
  `kept` receipts carrying no raw idea text or paths. `helm open` starts no board server under any marker that would
  record its ideas as unattended. `tests/test_board.sh`, `tests/idea_capture_cases.py`.
- idea-start S29 (2026-12-29): an idea typed in VS Code on another Mac is judged on the backlog host by the attended
  record of the Mac it was typed on. `eligibility()` asks that host over S24's ssh road for the one record of the
  drop, by file name and digests alone; the key stays there, and no answer, or any other answer, leaves the idea asking for Go with a
  reason that says which. `deliver` and this share `backlog_board.call_peer`. Nothing starts work.
- idea-start S5 (2026-12-27): `bin/backlog_idea_brief.py` prepares one idea's private brief and starts nothing. It reads
  the note again by key, judges its home, checkout, fences and public-repo lists afresh, and quotes the note as data under
  pickup's caps, without its start word, its `## Your notes` part or a fenced name. No caller yet: S8 seeds it.
- The ask poll keeps the time of each whole read of origin in its mirror (`regatta-origin-read`), one that found nothing
  moved included, for keel's `moved_since` (keel-approve-split S4).

- An answer, take or feedback given on the board's page and refused outlives its room and its receipt: the drain writes
  its words whole to `actions.jsonl` before it reads where they go, and takes them again from there until they are
  delivered. A refusal promises saved words only where a copy was written. A branch that moved or went from origin
  before the push keeps the answer waiting and is never made again (answer-to-merged-branch-redo S3).

- The tug's alarm regression intercepts the core's current `_gh_urlopen` transport and asserts that it was reached, preserving its check that an API read cannot swallow the pass deadline (gh-call-record, 2026-12-26).
- answer-echo (2026-12-26): the commit `ask answer` and `ask apply` write into the doc names the session that recorded
  the answer, in a trailer of its own, `Ask-Session:`, so keel's lookout does not hail that session about it. The core
  says which session that is, a vendor's own id before a Claude one; there is no trailer outside a session, where the id
  would leave a confidential scope, or on the commit put onto origin before a resume. `tests/test_ask.sh`.
- held-orphans-steps S5 (2026-12-26): an input of the held-orphans sweep that has not read for 24 h raises one card, on the
  new key kind `orphans` (`[orphans, repo, branch, input]`, source `orphans`). `lander_tick.Streaks` keeps the streak in
  the tick's log: a `wait` line when the input first fails, a `whole` line when it reads again or nothing is left to read.
  The reason may change each pass and starts nothing anew. A streak the pass did not come to (an earlier input of the repo
  failed, or no pass ran) neither ends nor raises, and `unread["orphan_keys"]` holds its card open. A read the pass makes
  once for every repo (the queue, keel) is one card for the host (`Unread.shared`). The registry or the guarded list unread
  is logged alike and opens no issue: the same fault shuts the escalation road, and the tick's own line names it. The sweep
  reads first the repos its last pass ran out of time on, asked or not, in the order they were cut, and last those that
  failed with time to spare or with the whole pass to themselves, so a lasting overrun leaves no repo
  surely this host's unread for good. The key holds the registry's own key, as two may share a last part. A reopened card's note gives the new reason.
  `tests/lander_tick_cases.py`, `tests/topic_cases.py`, `tests/test_orphans.py`.
- answer-to-merged-branch-redo S2 (2026-12-28): a Record, as keel's `record_banner` reads one, asks nothing. The ask poll lists
  none of its questions, a ship's relayed ask on it leaves the board and the stall alerts while the ship keeps its state
  (`asklib.ask_on_record`, main's copy once the branch landed), the hill counts none of its open items, and a waiting answer to
  one is kept without a card. A question the branch itself puts under the banner is still listed, `ask relay` refuses it, and a
  branch whose Record questions the poll drops stays in `ended` (`why: record`), so its waiting run is no new stall.
  `tests/test_landed_answers.py`.
- idea-start S20 (2026-12-27): `backlog_board.py`'s `board_stop` takes one board answer on the backlog host and stops its
  idea by the same reading as the page, before a drain acknowledges it. It never grants and never waits for the Course
  lock (`backlog_course.locked(wait=False)`). The stop, the event's id and the refusal card are one write. An answer on a
  note not read yet waits in the ledger under its id, through the switch to rows. A replay is known by that id on
  the same idea, after a release too. An answer whose number names nothing stays owed. No tool calls it yet (S24, S25).
- idea-start S21 (2026-12-26): checked persistent signed append (`board_input.append_action`, wired into `helm_render`'s
  `append_local_action` and `POST /action`): writes all bytes under an exclusive lock, rolls back short/failed writes,
  fsyncs `actions.jsonl` and its `actions.initialized` marker/directory before returning HTTP 200, refuses to recreate a
  missing initialized log, and deduplicates persistent/cache path aliases. New `board_input.py`: bounded `fstat`-capped
  log snapshots through complete newline boundaries with truncation/prefix-digest proofs (`board_inbox.py` optional
  `digests`), and one classifier for signed and room envelopes that strips room claims, preserves viewer checks,
  canonicalizes ids once, checks both `key` and `doc` before filtering, keeps feedback and well-formed non-backlog kinds
  (`idea` and any later kind) separate as unrelated, preserves valid Save siblings, and persists malformed or conflicting
  records by source position. Remains off `act_drain` until S25.
  `tests/test_board_input.py`.
- idea-start S19 (2026-12-26): a hold given before the owner's last release and read only after it no longer holds the idea
  again. It is recorded as seen when it is more than five minutes older than the release; closer than that it still holds.
  A hold Saved on the page counts from when it is pulled, and a release Saved there covers no late stop, for the pass knows
  only when it pulled it. A kill read late stops the idea and takes its Go, however old, unless a release or the recorded
  end of an earlier kill came ninety days or more after it was given; that end alone lifts no hold. A release time ahead
  of the host's clock is cut to it. A row keeps the two times (`released`, `kill_released`), and one without
  them reads as before. A stop is no older than the commits before it on the Course branch, so a wrong clock hides none; a
  release keeps its commit's own time, and one that reads as older than the standing stop is asked again.
- idea-start S3 (2026-12-26): a board drain (`helm act`) reads `board-state.json` and the drained and Later copies beside
  the action log strictly before it writes or acts. A torn or malformed one was read as empty and written over, and with
  the board file and the drained copy both torn every hail and Engine press in the log went again. Now the pass does
  nothing, says which file, and leaves it as it stands. A lost cache still reads both copies. The three files are synced
  to disk as they are written. A drain keeps the drained ids another cache root saved during its pass, and applies a
  snooze, done or bring-back that root drained to its own cache too, unless a newer press on that card was applied there.
  `helm open`'s page is told when a torn file stopped its press. An answer taken again after an old "diverged" refusal
  is retried after a failed push as any other. An event with an `at` past a double's reach, or half an emoji from the room, no
  longer fails every pass. New `board_inbox.py`: positions, owed work and settled ids of the board's input
  in one file replaced whole, with no reader yet. `durable.py` holds the strict read and the replacement it shares with
  `backlog_course.py`. `tests/test_board_inbox.py`.
- answer-to-merged-branch-redo S1 (2026-12-26): `ask.branch_landed` adds writer confirmation (`fresh=True`, `main_name`, `origin_tips`) without overriding configured `core.sshCommand`; `helm_render._drain_doc_saves` guards against landed, absent or unreadable destinations ahead of gone handling and holder fallback, recovers delivered `Board-Event` receipts first, catches `keel.AnswerGuardStop` from `plumb_where` as retry without draining or refusing, renders `answer_wait_cards`, and lets waiting Save rows past `lookout_cards`'s branch-end filter (`tests/test_landed_answers.py`). A slow landing reader ends at the caller's budget, a keel from before the guard leaves the answer waiting, a refusal that is over leaves the board, a branch used again after its landing is judged by origin's tip and not an old one kept here (`_older_tips`), a lost Save's card outlives its branch, and an answer whose words another host landed on main under the same question is delivered.

- jev-gates-split S11 (2026-12-26): `bin/stalls_tick.py` runs `plan.stall` in shadow (`CLASSIFY_SHADOW = True`),
  dropping "Prefer no when unsure" from `CLASSIFY_CONTEXT`, recording `model` alongside `label`, `p`, and
  `provider` in `classify()`, raising every unsure stall without retrying via `decide(..., shadow=...)`, and
  carrying a cached `classifier` dict onto a subsequent `raise` line after an earlier `wait`, a raise no retry
  could follow included, so the stalls bench finds the answer there; a dry or unarmed tick
  previews the raise. `tests/test_helm.sh`.
- held-orphans-steps S4 (2026-12-25): moved the tick's origin block from `stalls_tick.tick` into `lander_tick.origin_pass`
  (keeping `stalls_tick.py` under the 3,000-line gate) and wired `lander_tick.orphan_decisions` to raise one owner card
  per held-orphan branch on `[lander, repo, branch]` (run id `orphan:<head>`, source `orphans`), once per head and at
  most three new cards an armed pass (oldest head first; a dry tick lists every due row), on the repo's owning yard only
  while lander roads are live. Raises
  at 24 h for `run-owed`, `answered` (including mixed-class answers asking for review) and `unowned` (differing in card
  words alone), and at 7 d for unanimous `retired` stops; skips `waits-on-owner`, unexplained `hold` / `lander-hold`,
  branches held by `pr_held` or `pr stuck` or handed to a design revision, repos with no yard, and fenced overlap queries;
  a card of an open repo says how many confidential queues were not read, where a run may hold the branch; attaches S3's overlap hint
  after all decisions are chosen; keeps sweep unread sets (`orphan_repos`, `orphan_branches`) separate from `lander_repos`
  via `stalls_tick.orphan_gap` so `pr stuck` and `upkeep` are untouched; updates `stucklib.commit_of` and `_branch_tip`.
  `tests/lander_tick_cases.py`.
- backlog-flow S5 (2026-12-25): a bug start spends the bugs' own weekly line, `helm/bug-week-list-usd` (735), at the median
  landed fix of the usage records ($35 until ten are read), no longer the steps' envelope at a size's prior. The
  unattended starts a day follow the desk's 7-day mean of takeable filings up to that line, and an unread count starts none.
  Leads go by `Seen again` comments, then by the bugs on their file. A latent bug (class B, or labelled) rides only, after
  the takeable ones; one labelled `held` starts on an approve alone, whatever other label it has. Under `helm/backlog-arm on`
  a sailing item that starts nothing, a step the spent envelope holds too, gives its slot to the next ready bug, and two bug starts tried and refused in a pass, under
  `bugs` too, leave the ready bugs behind them, and the seeds to retry, for the next pass.
- Each pull request of the starter's bug runs gets `ops:auto`, a day on where the desk may follow the bug and label it
  first: none of the 64 merged between 2026-12-07 and 2026-12-25 had it, since the desk
  labels only those of the bugs it follows, and a bug that never wore `ops:takeable` is none.
- park-wakes-redo S13 (2026-12-25): `lander_tick.py` reads the lander's roads `stop` and `restart`, which the queue's sweep
  alone puts. The tick picks neither, and starts neither if a stall names one.
- answer-road-redo S2 (2026-12-25, docs/answer-road-redo-2026-12-22.md): `ask apply --branch <branch>` passes
  `--branch` through to `board_event_on_origin` so board-event deduplication works in detached disposable worktrees,
  and adds `--defer-store-drop` / `--drop-key` so `answerapply.py` drops refused store rows only after syncing the
  worktree's pending intake. A refused row sends one notice however often it comes back (`answers-told.json` holds the
  marks, no words), and an empty `--drop-key` exits 2 and applies nothing. Under `--defer-store-drop` an older stored row
  that lost to an answer written in the same run is deferred too, so it never goes in over the owner's newer no-pick (a
  newer stored row outranked only by a reserved `first` row stays in the store to apply next); a full
  disk (`ENOSPC`, `EDQUOT`, git's own words for either too) keeps a row as `may_pass_next_time`. `ask stored --write --outranked` also hands apply the
  kept rows a newer one beats on its item, the row that is the Answer in the worktree among them, so their keys leave
  the store instead of going in over the newer answer at a later fire. A store row is pended beside a copy of its line
  that has no key, so its key leaves the store with it. An `ask answer` that starts a fresh run takes
  the answer's time once, before its fetch and its other waits: the store's row, every new resume-outbox row, the drop of older
  outbox rows and a pending row written where the doc is carry it, and `ask pend` takes a row's own time, so neither a late retry nor a slow step raises an answer over one given since.
- backlog-flow S6 (2026-12-18): the board's Reports Day report (`helm_render.py`'s `DAY_ALLOW` and `board.js`'s
  `dayBacklog`) passes through and displays `day-report`'s per-repo backlog bound line and filer counts (`not_here` by
  reason, own-diff class B, comment-left, unfixed refusals), showing `unread` as unread and dropping unlisted fields.
- idea-start S2, its tail (2026-12-25): the README says that words that hold, said again after other words that hold,
  stand only until the idea is released (after a yes refused while a Go stood they still hold it). Four more
  cases of an old tab's Save after a refused yes; no answer reads differently.
- park-wakes-redo S7 (2026-12-25): a skipper's brief says what to do with an ASK about a parked job (its doc reads
  `queue:<store>:<key>`): no `ask answer`, as no D-item stands behind it, but one item in the owner's D-list with the remedy or redo.
  `asklib.no_scope_road(repo, bound)` says, with no ssh, why a host has no road to a scope's skipper.
  The stall for a step whose predecessor will not land reads the whole queue log, not its last 5,000 lines: the park pass now
  logs a line a park at every sweep, which pushed that card out within hours. It is raised only while the step still waits on
  that predecessor: none for a step that runs, ran, was put again without it, or whose predecessors all landed.
- fix-size-cap (2026-12-24): a bug fix's brief says each rider grows the size cap by a rider's share, not by a whole cap.
- `ask answer`, the apply road, the answer store and the backlog page's Saves know an answer that quotes a `reader-hide`
  tag: keel's `merge` writes such a tag as plain text (reader-page S7), so both sides are compared as it writes them.
- queue-issues S5: `helm issues pass` runs for an unattended caller too, on the issues host once `helm/issues-armed` reads
  `yes`; `timer --install` and `--remove` still ask for a person, in a file of their own now (`bin/issues_timer.py`). Seven faults of a role that moves or comes back are
  fixed: a job closed meanwhile opens at its next state however many comments or guarded passes come between, and on a run
  that leaves it as the log had it; a comment another host wrote with the tag of one lost here is that host's; a job
  another host moved hangs from its own step again, or stays where its issue says once no line says otherwise; a step a
  person opened after another host's sweep stays open; a failed job a person opened with its `stopped` label off stays
  open; and a moves log that does not read costs GitHub no call after a gap.
- chat-picks-gate-redo S1: the board still sees a session as waiting on the owner when the hand-over line under its WAITING
  line ends in `keel line`'s new note of a local course (`stalls.py`'s `facts`).
- park-wakes-redo S6 (2026-12-24): `asklib.scope_road(repo, bound)` finds the one skipper who hears of queued work in a
  repo: the bound one where it is that scope's and live, else the scope's on its yard (`yard_skipper`, one read over the
  yard's own ssh alias, which starts and notes nothing). A standing record that names another scope is no longer read as
  this one's, and a Talk reply that is an error or no object is no longer `sent`.
- queue-issues S4: `helm issues pass` opens a ship's issue at the first put that names a step of its doc: every step of the
  plan as a sub-issue (one done or superseded opens closed, with no comment), an open step blocked by the steps its `after:`
  names, and a table of each step with its line in the doc, its state, host and time, and a link that finds its PRs by
  branch. The table is edited every 15 minutes at most and only when it reads otherwise; a person's words around it stay.
  The ship closes when its doc on main reads built, measured or superseded (as not planned), and opens again if the doc
  goes back. Ships, steps and days stand on the Project `helm/ships-project` names, with `Status`, and a step's newest
  host in `Host`; never a job. With no Project, or one the token may not read, the labels alone carry the state, and it
  is asked again in an hour. A step no job ran closes when its plan drops it, and opens again once
  the plan names it, as one that opened closed does once its plan has it undone, on a new host too (there, not
  one opened closed as done that a person commented on). A GraphQL error is that one write's refusal; a rate limit there ends the pass and is waited out.
  A new host reads the ships back by their markers. `tests/test_issues_ships.py`.

- keel-table-options S3 (2026-12-23): the denial an unattended run gets for `AskUserQuestion` asks for the D-item's
  options as `- A — …` bullets, the trade-offs table under them. Cases: `ask relay` refuses an open item whose options
  are only a table's rows, and still relays a bulleted item beside an answered one.
- `ask poll` replaces in `asks.json` only the rows of the repos it scanned. A poll of `--repos DIR…`, or one whose
  repo registry did not read, keeps the other repos' `asks` and `ended` rows as they were; one that scanned no repo
  leaves the file alone and says why in one stderr line, and seeds no `seen.json` either. Before, both wrote a file
  without those rows, and keel's lookout let the pages go until the next full poll. A repo that left the registry
  loses its rows on a poll that read the registry whole; one still in it whose checkout is away keeps its asks until
  they are `ASK_POLL_DAYS` old, and its `ended` rows as long, or, where it had no ask, until it leaves the registry.
  One whose checkout git does not read is held to the same age. All three hold on a poll that scans nothing too.
  New keys: `scanned`, the repos read, and `whole`, true when the registry read and every repo of it cloned here was
  polled; `partial` also names a repo whose rows were kept; `scan_t`, when each repo with a row was last scanned, by
  which the statusline counts no repo's asks an hour after its last scan. A malformed `ASK_POLL_DAYS` reads as 7. A
  checkout git cannot read, one whose origin it cannot, or a mirror whose branch list it cannot, is a failed scan now, never a repo with nothing
  open. With no `asks.json` yet, or one that does not parse, a poll that scans nothing starts one with no rows, not `whole`. After an hour of polls
  that scan nothing the statusline shows no ask count, as for a poll that is off; a repo guarded since still loses its
  words from the file, and while the registry is torn, when no guard list reads, every row a poll did not scan does (asks-json-empty-poll).
- nightly-red-1220 (2026-12-24): `tests/test_board.sh` loads each shell, Decide and S6 frame in a Chrome run of its
  own. Four shell frames shared one page's 18 s deadline, and on a loaded Mac the last of them posted nothing; three Decide
  frames did the same under load. After two runs in a row that never come back, no other is started. The Mac's count of
  frame reads is 1121 now: the day report's two newest reads (S20's and S22's) had not been added to it.

- queue-root-cause S28: `bin/tug_score.py` scores the tug's dry week. `score()` takes the dated predictions, the queue's
  moves log and the pass log, and gives one result per decision, the counts and a verdict (`pass`, `fail`, `repeat` or
  `unread`). A repeated prediction never moves its deadline, a deadline still open at the week's end is counted and not
  scored, and the actor is reported beside the score. It reads and writes nothing; nothing calls it yet.
  `tests/test_tug_score.py`.

- A step or landing stall comments its branch's open logbook issue instead of opening a second one (issue-loop S36),
  whether the queue, another host or another row of this host filed it. The issue gets the label `topic-shared`, the row
  says `joined`, and the issue closes once every writer there says `cleared`. A class move on such an issue is a comment
  on it. A stall of the owner's classes joins no silent issue and opens its own, which mentions. A listing, label or note
  that does not go through opens an issue as before; a note that may have gone out is looked up on the next pass first.
- A writer that can post no note on a `topic-shared` issue (its repo fenced since, the guard list unread, a login that
  does not count) no longer closes it, tidy's C9 included. A `cleared` note known to be out stays known when a later pass
  cannot read whose token it holds.
- never-started-check review fix (2026-12-28): the tick explicitly raises a ready PR's `never-started` row to the
  owner, including a PR with no verdict record or automerge request. Its card retains `pr merge`, local-pass and
  admin-merge or rerun guidance, starts no recovery, and deduplicates unchanged guidance at the same head.
- queue-root-cause S5: the Engine room's queue digest counts built work and landings beside the parks
  (`built now N, landing now N`), where it dropped both. `bin/tug_score.py` reads the lander's put (`land`) as a landing.

- queue-issues S10: `helm issues pass` starts on a new host, or for another ships repo, with the map read back from GitHub.
  The arming lists the `step`, `jobs-day` and `job` issues and reads each row back from the issue's own marker, label and
  text, then folds the log's lines over it and writes nothing: an end no writer saw, or a move to the newest put's steps,
  is owed to the next pass. A rebuild cut short keeps no state and arms again, inside the time GitHub asked to wait. Lists
  are followed by GitHub's cursor, as it refuses a page number past 10,000 rows. A closed job that owes nothing leaves the
  map 60 days after its last word, a closed day with its last job, and entry ids past 5,000 by age, never an open job's.
  `pass --dry-run` runs on any host with no token, on a cursor and a map of its own, and prints each write a real pass
  would make. `helm issues report [--json] [--days N]` reads the delay of each line and the calls a day, a job and an hour
  from the writer's own record (`writes.jsonl`); a refused try is no line. `helm issues timer --plist | --check | --install
  | --remove` is the 60-second job: installed on the issues host alone (a standby of its role too), never by an unattended
  caller, and a failed install puts the job before it back, bar one the launcher is slow to let go. After 90 seconds
  with no pass on a host, the next one there reads the ships repo's newest job comment: where another host wrote it, this
  host's state goes aside (`state.left.json`) and the map is rebuilt; where it is its own, the cursor stays and the issues
  touched since go into the map. So a role that comes back does not write the other host's lines again, bar one case
  S5's carry note names, and a host that was only down loses no line. An issue a person closed or reopened stays so on a new host until a line changes the job's state: it is told by a
  state no line of the log ever gave the job.

- keel-table-options S4: a decision whose options are written only as a table's rows says so on its card. The poll sets
  `table_only` on the row of each open item keel's `table_options` names, on a doc's own item and on one an `Ask:`
  trailer names; the board's card then reads "No buttons yet: …" under the question and keeps its words box. No row is
  dropped, no other field moves, and beside a keel without the detector nothing is flagged. The flag is in a board's
  version and not in a card's hash, so no snoozed card wakes.

- held-orphans-steps S3: a row of `helm orphans` says where the branch's `hold` is unexplained and where its work stands already.
  `owner-hold` (`owner_hold` in `--json`) names a `lander-hold`, or a `hold` no tool's note in the PR's body explains.
  `overlap` counts the lines the branch adds that main has in the same files, or a later open PR where that adds more of
  them itself, and the lines it removes that still stand there. Neither changes a class or the exit code, and a fenced
  repo's row shows neither. A read that fails prints "overlap not read"; a later PR that does not list is
  counted so and the rest compared, as the mirror trails GitHub by minutes and never holds a fork's head. An open PR that comes with no body field
  leaves its repo unread.

- held-orphans-steps S8: `helm orphans` gives every readable row its final class and reason (`waits-on-owner`, `retired`,
  `run-owed`, `answered` or `unowned`) and prints the per-class breakdown after the totals. Closed, non-void standing
  answers about the branch (generated `Redesign?`/`Cap park:` titles naming it, and ordinary items in its topic's dated
  brief or `-ask` stop doc; a generated blank closed by reply alone is ignored, while an ordinary reply-only closure
  counts as `other`) decide by their common class without dating any answer: mixed classes yield `answered` with
  "answers disagree, check before acting" and list every source, D-number, kind and pick in path and numeric order on
  unfenced rows. With no standing own answer, an unfenced `##`/`### Build fix round` heading in the branch's brief gives
  `run-owed`, else `unowned`. Fenced rows stay closed to fence, class, age and entry state; unread repos and branches
  still exit 3.

- held-orphans-steps S7: `helm orphans` says which branches wait for the owner. A row reads `waits-on-owner (N open)`, and
  `open` holds the count in `--json`, where a doc the branch added or changed since it left main has an open D-item by keel's own word:
  no answer, a last `Reopened.`, or a no-pick answer nobody released. A template's, a test's and the backlog's items ask
  nobody. A doc, its history or keel that does not read leaves that branch `unread` with its age, and the verb exits 3.
  keel's gits share the pass's deadline, its batch read too, and a lost older version is a failed read, never a
  removed doc. A `main` in the mirror that names a lost commit, or whose file is empty, leaves the repo unread, where the
  `master` beside it was read in its place; so does a shallow mirror.

- held-orphans-steps S6: `helm orphans` checks each PR's head in the ask poll's mirror and shows that head's age, in place
  of the PR's own. A row reads `read`, or `unread` with the input and why: a branch the mirror lacks or holds at another
  head leaves its own row unread, the others judged. A missing, torn, partial or non-bare mirror, or one with no main,
  leaves its repo unread. Either makes the verb exit 3. Nothing is fetched. A caller's `git -c` and `GIT_DIR` are
  dropped, and six config keys are pinned over a login's. A fenced repo's row shows its class, age and entry's state alone.

- held-orphans-steps S1: `helm orphans [--json]` lists each open `hold` PR from a `claude/` branch that no live queue
  entry speaks for, with its age and why: no entry, or how its last one ended. A repo is judged on one snapshot, read
  whole or not at all: a torn registry, a host with no queue home, an unreadable queue store, an entry with no
  branch, a cut or moving PR list or an origin that is not the registry's leaves the repo unread by the input's name,
  and the verb exits 3. It writes nothing; a
  confidential or guarded repo's row names nothing. `bin/orphanlib.py`, `bin/orphan_reads.py`, `tests/test_orphans.py`.

- answer-road-redo S1: `ask apply` settles each pending answer on its own. An answer holding a quote, a fence, a
  heading, a rule or an item line goes in folded to one line, where it was kept for good as "did not take"; one that
  takes as given keeps its lines. Each answer is committed with `git commit --only`, so what the session staged stays
  staged; while a rebase, a merge or a conflict is open nothing is written and the row waits. An answer refused for
  good (the doc does not take it, a skipper's on a `Reversible: no` item, a no-pick hold) leaves the answer store too;
  one the doc would not take is kept in the git dir's `answers-dropped.jsonl`, with one logbook notice (none for a
  guarded repo or a confidential scope's), and stays in the store (or, with no store row, pending) while that notice
  cannot go out. An answer holding U+2028 or U+0085 is no longer lost without a word. `ask answer`'s owner intake on a
  held item takes the same shapes. New: `--json` (one object per row: `applied`, `dropped`, `may_pass_next_time`,
  `will_recur`), `--repo` and `--branch`, and `ASK_NO_ADOPT=1`. `tests/test_apply_rows.sh`.

- finish-quit-relaunch (2026-12-24): the board recognizes unexpected busy landing quits and names their cause when their shared cut retry budget is spent; the lander's refusal classifier retains the cap and cause from either output stream before long branch names shorten the displayed refusal.
- vendor-starved (2026-12-18, landed by merge-vendor-starved): one raised S6 card per positive-weight builder arm drawn
  in 24 hours without a started turn across local and peer records or the queue, with its latest refusal. A fallback is
  demand for its drawn arm. A redraw is demand for the arm it brings in alone: the replaced arm keeps the entry's own
  put time, so redrawing an aged entry cards no arm that nobody waits for. Antigravity needs its authenticated init
  as proof of a turn; an older vendor record uses `completed_turn` with `last_builder_call`. Guarded reasons stay
  hidden, and one yard owns the alarm: the dispatch host, else the laptop, else the first. Turns on hosts no ssh here
  reaches come from the hosts ref's rows; a peer, ledger, queue or ref that did not read, or a run going on an unread
  host, or ended there past what its copy on the ref shows, raises nothing and says so. An arm whose build provider is off is quiet, and an arm that starves again after a
  turn is an episode of its own. A hand-back of the Opus fallback is no refusal of the arm it stands in for. An arm
  weighs the largest of `wharf-runs/builder-odds`, a bug fix's own `wharf-runs/builder-odds-fix` and a principal
  brief's `wharf-runs/builder-odds-principal-worker`. An entry held on
  its repo's open PRs, its branch's live run or its retry time, or a guarded repo's (its host keeps the turn), keeps no arm waiting.
  A run whose own row is on the ref is seen though the copy was put a moment before its end.

- The Engine room still counts a confidential scope's runs and queue entries and lists none, now that `hosts` names them
  (names-open S10): `engine_guard` drops each row marked `confidential`, an open repo's too, and the adapter gives such an
  entry a state in fixed words and no action.
- `backlog start` skips its pass on a yard node whose own queue pause stands (`wharf-runs/queue-repo` `off`): with no queue
  home its starts would run on that very node. A Mac's `off`, and `--dry-run`, are as before.
- queue-issues S9: `helm issues pass` keeps to GitHub's limits and gets past what GitHub refuses. A 403, a 429 or a 422
  that says too fast keeps the time GitHub names (else 60 s), and no request goes out before it; a rolling hour takes at
  most 400 content writes, a comment 60 lines. An issue deleted or transferred is let go of once the ships repo still
  answers by its name (a 404 is asked twice): a job's opens again at its next put, its steps taking its labels meanwhile,
  and a day's or a step's is made anew, twice at most, with its open jobs under it.
  Any other 422 is that write's alone: a job or comment refused is counted (`N refused` on the pass's line), a state is
  tried for 10 passes and then left. A comment or an issue whose answer was lost, or whose pass was killed, is found by
  its marker and never sent twice. While the queue's home does not answer, passes go on over this host's last fetch and
  the lines written meanwhile are read after it; a line that took a lost line's index is written. No request
  follows a redirect any more (`issues.request`, `issues setup`'s too): a transferred issue's 301 is not read as done.
- issue-loop S35: the tick closes and reopens a stall's or an ask's issue through the core's topic notes
  (`escalation_state`): its row's note goes out, `cleared` or `open`, and the issue does what every writer's newest note
  asks, so a person's reopen stands and a person's close is followed by a new issue, never undone. A subject line names
  its writer, a row keeps the subject its issue was filed under, and what a lost reply left owed waits in
  `escalations-notes.json` for a later pass (new `bin/road_state.py`, with the road's lock and rungs file). An issue filed before keeps its road, as
  does every issue on a host whose own notes count for nothing (its token is neither login the config names).
  Owed notes are finished last in a pass, and `ESCALATE_LEFT` is 90 s, since a close by a note makes 16 calls, not 2.

- board-dead-reopened-asks (2026-12-28): the board asks no settled question and says before the click what it cannot
  answer. A ship's ask whose branch merged, closed or landed is no card, a merge past the 300 pull requests read too
  where this host keeps a proof of it; its record stays open, and a branch that moved on, or one with a Save waiting,
  keeps its card. An open item whose Answer box is filled (`signed_only`, the one predicate the drain refuses by)
  draws no option on a page without the local token: why, and the roads that can answer it (its Course page, `helm
  board --open`, chat). A words box the owner is in stays, beside why and the roads, until it lets go, so a poll that
  locks the question loses no word; ⌘⏎ there says the board cannot send it. A draft kept there is not sent, and stays
  readable on the card and in Copy. A `demo/` folder under `docs` asks nobody. Cases: `tests/ended_ask_cases.py`,
  `tests/test_board.sh` and eight reads in `tests/board_selftest.js`.
- queue-issues S8: a job whose put names steps (its brief's `Steps:` line) hangs from the first one's issue, made at that
  put with the label `planned`, and its body names every step by number. Each step takes its newest job's label, the
  issue read first: never an older job's, never once it is closed, a person's labels kept. A later put that names none
  (a landing, a fix round) follows its branch's steps; a re-put that names others moves the job to them, their issues
  made first, and a held `--next` does once it takes the key. An open step whose doc on main reads it done, by keel's
  own parser, is closed with one comment (superseded: as not planned), the docs read at most every 15 minutes (one
  archived under docs/record/ too); once seen closed with its doc done, a step a person opens again stays open, until its
  doc reads it undone and done again. A step its newest job left takes the label of the newest one still on it; one with
  none left (unless it reads `stopped` or `lost`), or whose newest job went with its work not done and no word why, reads
  `planned` again. A write a refusal left out is owed to the next pass.

- battery-disk-floor (2026-12-22): the board's Limits sheet shows and sets a host's `battery`, `swapuse` and `disk`
  headroom words; a start refused for its battery or disk is a wait, as one for memory is, never a raised stall.
  The Engine page shows a small cap's last slot as kept for high work: a normal entry waits there, and says so.

- idea-start S1: `bin/backlog_rows.py` holds one row per idea in the Course state: `transition()` is its only writer, and
  an event that does not fit changes nothing. A row is found by a digest of its note's location (`identity`, on this host
  alone), so an edited note keeps its holds and its spent start word. The Course state is validated whole on read and
  before each save, replaced by a synced temporary file, and marked by `backlog-course.initialized`, so a lost or torn state
  refuses the pass where a lost one read as a first run.

- idea-start S2: `bin/backlog_answers.py` reads every Course answer on an idea, from a Save, a commit, a doc that does not
  parse or `helm backlog hold`, and gives it to the idea's row. Only an offered word or its bare letter is a yes, on the
  current question and in the owner's commit; anything else holds the idea, on an old page too, before the Save is taken.
  A new question has a new number and an empty box. The first pass the ideas' source answers makes the rows from the words
  recorded before, and a stop on a note that does not read is kept until it does.

- `limit_wait` reads dispatch's `node-up tenancy is pending` refusal as a wait, on a named login too, so an entry a
  node's first handover turned away raises no stuck stall.

- redo-remedy-flip (2026-12-23): the stall watch reads a remedy as the queue's work. A run that ended `remedied`, and a
  `held` or `failed` end whose one Claude remedy run is queued, are queued ends ("remedy: queued again") while their
  entry waits, no S1 card, nor while the queue home is offline; an entry parked since, or gone, still raises one, and a
  hold no remedy can take (an ask, a scope word, a remedy's own, an end the outbox holds settled with no remedy) keeps
  its card through an outage. It reads them through
  the outbox's wrapped words too, and an end the sweep settled by the entry's own history. The run-end digest asks nobody
  for a decision on such a hold until its entry parks; an unread queue alone drops no digest row. While
  dispatch's shell is still telling the queue of such an end, it raises no card (30 minutes at most). The stuck cards
  read `remedy_at` as the claim it ended, and a remedy refused at the run cap or for memory as a wait,
  its own merge run's refusal quoted inside the cause too (a vendor build's and a start's alike), a login's limit, the
  start floor and the start lock among them, as dispatch closes those lines; never a floor judge that crashed.
  `test_vendor_records.sh` and `test_helm.sh` cases.
- scope-host-names (2026-12-23): the backlog Course's branch names the host by the core's `own_word` and a stuck
  landing's rescue branch by its `host_word`; their commits take `commit_identity`, as do `ask`'s and `helm send`'s, and the git road's
  message names the skipper's host by `host_word`, and so do the brief `helm send --text` seeds and the
  `sent_by` and `Sent-By:` of the blueprint `helm send` commits; a rejoin (`--plan`) of a ship this shell sent under the
  host's own name, with nothing else to change, keeps the line and so its digest.
  The board drops a card that only says another host's lookout acts,
  its branch under a stand-in, once each peer the word may stand for answers armed. Beside a core from before the rule
  each works by the host's own name and git's own identity.

- handover-switch-off (`bin/stalls.py`): a build that ended on the hand-over line and then parked with no hand-over (one
  its review loop prepared on a host whose landing switch is off) is carded `done, no hand-over: it waits for /finish`
  with its action kept, in a guarded repo too, where it raised no card. One that ended on its `Stamp owed:` line gets that card too, never a retry.
  `tests/landing.sh` cases.

- A guarded card drops its ship's name (`plan`) on the shared page; `plan_id` stays, for its lane. The relay row `ask`
  writes with no plumb keeps no `detail`. `ask answer` also records each answer in the doc's own repo
  (`.git/claude/answers.jsonl`), which the stall tick reads: a confidential scope's with its words, given from inside it or
  from an open folder; an open repo's by its item alone. Where the doc's repo cannot be
  told, the asking run's repo keeps the record. The rows are written aside, so a slow git holds no answer back.
- launched-by-export (2026-12-23): a scheduled skipper starts with no `SESSIONPIPE_LAUNCHED_BY` and none of the native
  session ids of whatever started it, on a core with or without the lineage helper: a yard's scheduled start has no
  launching session. A stalled build's retry keeps the launcher its first run recorded, or none, never the tick's own session.

- The Engine room says `waits for a login on <host>`, with the lift time, for a queued entry the host's row names in
  `login_holds` (wharf-runs' queue-root-cause S4), where it read `claimable: <host> has room`.

- queue-root-cause S14 (2026-12-23): helm says who moves a queue entry. An answer from the owner or an attended session
  is a person's, on its first try and when the poll replays it from the resume outbox (whose rows keep `actor`); any
  other row's retry is the tick's, one kept before this change included. A stall re-dispatch, a backlog start and a
  stuck ship's cancel and revision are the tick's; a signed Engine room press is a person's.
- idea-entry S4 landing review: stamped ideas and ones already answered Go spend none of the weekly allowance;
  `publish --only` (repeatable) refuses until a person has published the Course, builds with the starter's bar and
  reads its entries, and only a barred build of every repo feeds the board's cached backlog. An idea with an ask, a
  word or a start stamp outlives the 14-day note window; a homeless one takes no project's share; a scoped read leaves
  out other scopes' ideas. Proposal bindings are keyed by a host secret (`state/helm/backlog-binding-key`). Generated
  rows are recognised anywhere in their block and after a refused push, an off-page word or a late Save.
  An idea's answer box is judged by the lease its page was rendered with, so a taken letter or release is never quoted
  as unpicked; a proposal replaced after an expired kill was asked again gets its own seven days.

- queue-issues S7: a job's issue carries its queue state as one label (`queued`, `claimed`, `running`, `landing`,
  `stopped`, `lost`), closes at its entry's end by the outcome its line says and opens again at a re-put or when the
  same entry goes live again; a later outcome refines the close, and a tombstone's removal is a comment line only. The
  issue is read before each label write, the write gap waited out first, so a person's labels stay; a day's issue closes with its last job and opens
  with a new one by its state alone. A held or live replacement stays the same job; a build its settle made a landing
  reads `landing` once that runs, and a built park does until its landing takes it. A landing whose run ended stays
  open until its result is said. A build another job replaces closes completed only where it ran or was built, and
  never once it was cancelled or superseded, nor where its own review gate declined it; a landing it replaces never. A state a refused read or write left is owed
  and settled at the next pass's start, and so is one whose lines passed by while its repo was guarded. Each entry's
  lines are read in the order the queue wrote them, by the lease and the state each carries, where hosts' clocks stand
  up to two minutes apart, and a line of an entry already replaced never takes the job back. `helm issues setup --check` judges a Project filter by a completed job's `job`
  alone too. Still refused unattended and until `helm/issues-armed`.

- fix-odds S1 (2026-12-22): the backlog starter reads a bug's arms by the odds its fix is drawn by:
  `backlog_start.py` hands the seed's branch to `Reads.arms`, which weighs a bug fix by `wharf-runs/builder-odds-fix`
  alone where that limit is set (wharf-runs' `buildercoin.fix_weights`), else as before. `tests/test_backlog_start.py`.

- idea-entry S4 follow-up: urgent ideas keep ordinary offered cards visible. Validated opaque idea keys and
  leased Course action prefixes survive display scrubbing; private display text stays fenced. Explicit hold/kill
  still narrows after option-label edits, while widening words and letter answers require the offered options.

- idea-entry S4 fix round: Course rewrites preserve appended owner instructions and metadata-shaped owner notes.
  Exact generated rows are tracked per idea, so fenced Start fields no longer accumulate in feedback. Public
  proposals retain their canonical binding across home redaction, keeping the same lease and seven-day timeout.

- `helm_render._engine_limit_value` accepts `limit get`'s `(as <host>)` suffix for mid-rename builder rows on answered
  `live`/`config`/`default` rows, keeping Engine room Limits edits working during a rename (`tests/engine_act_cases.py`).

- issue-loop S29 landing review: an ask's commit, question hash, repo and branch come from its newest relay alone, so
  a re-relay whose HEAD did not read keeps no older commit, and a branch name cut to fit the line is dropped; what
  it left out reads `None`, which its subject leaves out too, never the task's branch in its place. A
  `queue-account` stall of a node-local or scope store's entry files a guarded issue, as the stuck-card stall does.

- issue-loop S29 review: fetch queue identities only for eligible after-cards, sharing the pass's
  membership snapshot; unrelated, expired and branchless cards cause no queue read.

- issue-loop S29 review: a symlink-loop `RuntimeError` while generating a subject omits the marker
  and preserves the notification; later notifications in the same escalation pass still run.

- `bin/ask` (`origin_item_answered`, `resume`): `--dry-run` checks `origin_item_answered` too, from the local
  `refs/remotes/origin/<branch>` without fetching (`fetch=False`), so it agrees with the real run. An attended owner
  (`owner_source`) resumes over a plain answer already on origin (a page Save `B` taken in by `keel sheep pull --write`
  or `keel serve`) only with the same pick; a different letter stays "answered already on origin", since the fire
  would drop its row; never over a skipper's relay or a take; nor while a run of the branch is queued or
  going, or its built work waits to land (`branch_past_answer`), as the resume would queue a second run; nor over a
  box a builder's commit filled (keel's `unowned_answers`), which it says, as build-review reads that as no answer. A build
  parked at its review cap resumes, as no Save's take-in wakes it. `= recommended`, as the page's Take button writes
  it, counts as the letter or set it names, and the queue read keeps to the resume's deadline.
  `tests/ask_s3_review.py` and `tests/test_ask.sh` cover dry-run parity, the same pick resuming and a different one refused.
- queue-root-cause S2: the dry tug. `helm tug --dry --project SCOPE` runs one pass over a scope's steps: each gets its next
  move, who makes it and by when, from the queue ref, GitHub's pull requests and the ask poll's answers. The pass logs
  them under the core's log dir (`tug/<scope's word>/<day>.jsonl`, kept 35 days) and moves nothing. It takes the scope's
  lease on the queue ref first, is cut a minute before its ten-minute period ends, and logs a failed pass too, with its
  time and GitHub's quota. `--peek` prints the same table with no lease and no log. `helm tug --report --since T` scores a
  week against the queue's ledger; `--log DIR` adds another berth's log, and `--publish --rollout T` writes the verdict
  (`off` for the middle band, nothing for an unread week), for an attended caller only. `install.sh --plist-tug SCOPE`
  prints the ten-minute job; nothing here loads it. `bin/tug.py`, `tests/test_tug.py`.
- idea-entry S4 review fixes: replacement proposals retire obsolete Go/way answers and get a fresh seven-day
  window; held and killed ideas keep their words. Unselected proposal metadata no longer accumulates as feedback.
  Off-page hold/kill shares the normal Go lease builder. Canonical template identifiers survive scope-word
  collisions in JSON and Course options; private names and owner additions stay scrubbed. A scoped urgent card
  preserves every existing question and its pending Save.

- idea-entry S4: import canonical idea proposals and size estimates from sparks; show generated fields and opaque
  keys on cards and Course items, holding guarded homes. Go and alternative ways use owner provenance and proposal
  leases; stamped questions bypass the weekly ask allowance, and seven days unanswered becomes hold. Scoped Course
  publication caches the card before a notification; no idea starts here.

- course-priority S1 (2026-12-20): the board takes a conditional recommendation as written (R, *Take it as written*), and
  its drain accepts that `= recommended` on a conditional item; other items keel makes yours still refuse it.
  A conditional's tier row always carries the third field (`reversible` where keel names no one-way class), and the board
  reads a conditional row without it, from a helmlib older than the field, as `unmarked`: R refuses it until the next poll, and a take already made waits for that poll.
  The card shows a conditional recommendation whole, where the poll cuts it at 80 characters. A take under typed words no
  longer comes back once a poll edited its item, and a letter on a one-way conditional asks for its confirm too.

- checks-ci-only (2026-12-22): the Engine room draws no Checks tile, host line or `check-slots` limit, as wharf-runs' check
  slots are gone; an older row's counts are dropped by the page's allowlist.
- Memo cards inherit keel's workflow `records` directory discovery. A board fixture runs the real keel command
  for memos under `docs/` and another record home, and checks legacy discovery when the key is absent.

- no-commit-lands (2026-12-22): a vendor build held `no-commit` on a branch with its own build, whose landing wharf-runs
  queued (or whose live watcher is still judging it, inside HANDOVER_GRACE), is no `S1` stall card; a declined one still
  is, as is one whose outboxed landing was refused at its replay (wharf-runs' sweep rewrites its `launch` to say so).
  The run-end digest reads a queued one as the yard's, no decision and no hail, never "its review loop stopped (held)".
  `test_vendor_records.sh` and `test_digest.sh` have the cases.
- The backlog starter grants no arm where only today's builder could run and Claude's builds are switched off, a
  confidential scope's included, as buildercoin's draw judges it. `test_backlog_start.py` cases.
- principal-draw (2026-12-23): a stalled run's retry carries its drawn arm's class (`arm_brief` or `brief_class`, as
  `DISPATCH_ARM_CLASS`), a fallback's with no arm word too, so a principal build's retry on a brief with no Tier line
  stays at xhigh.
- principal-draw (2026-12-22): the backlog start's arm read (`Reads.arms`) splits a principal-worker brief's slack by
  `builder-odds-principal-worker` alone, unsteered and whatever builder-odds reads, as buildercoin's draw rolls it, so
  a drain steer no longer charges Antigravity a sixth of a draw that is 1:1. `test_backlog_start.py` case.

- One scope yard rule across `helm send`, `helm charter`, `helm yard-on`, `helmlib.yard_hosts`,
  `adoptlib`, and `typedask`: access is judged once through the core's `common.scope_yard_allowed`
  and transport resolved separately in `sendlib.host_alias` (node folder `ssh` first, then
  `wharf-runs/node/agent-ssh`, never `wharf-runs/node/ssh`, then `wharf-runs/ssh`). Removed the
  confidential node-only refusal in `sendlib.yard_alias`, the logins-fenced-only `shared_alias` road,
  and `yardon.py`'s `-agent` refusal, so a confidential scope whose yard is a Mac in its `berths` can
  `helm send` and be chartered, `helm yard-on` reaches nodes too, and `helmlib.yard_hosts` /
  `adoptlib` / `typedask` enforce the same access rule. A confidential send never reaches a node by a
  `wharf-runs/ssh` row; the poll, the laptop's included, says when a scope names this host as its yard and the rule
  refuses it, and a stop on such a yard is raised rather than left to it. `helm yard-on` refuses a node named as another
  confidential scope's own before it dials.

- Include outlook-rig in the nightly workflow's suite-count checks, keeping every suite in exactly one part and matching the full check line.

- issue-loop S22 (`bin/ask`, `bin/stalls_tick.py`, `bin/helm_render.py`, `bin/board.js`, `README.md`): only the owner's
  classes in lighthouse's `lib/issue_classes.py` (plus unclassed titles, `override`/`deadman`/`contact` labels, or an
  unreadable table) lead `issue_open` and `issue_note` with `helm/mention`; machine-class outages file and comment
  silent with `@name` neutralized (`issue_state` neutralizes comments too), hold for no quiet hour or hourly phone-push
  cap on open, comment, reopen or close, and pass `DAY_ALLOW["machine_open"]` onto the board's Day report view.
  A silent card that becomes the owner's (an S5 landing that next stops at an owner gate) is a class move: a new issue
  that mentions follows it, never on a pass whose class table does not read, nor for a ship already stuck (one issue
  through its episode). A rung that failed is still carded where only a silent issue went through. An unguarded stall's body names its repo (`Repo:`), by which `day-report` places the card.
  An unreadable class-module path or symlink loop keeps the lead mention, as an unreadable table does.
- lookout-held-miss (2026-12-20): the ask poll tags each `ended` row of asks.json with its reason, `why: pr` (a merged or
  closed PR) or `why: reply` (an item a reply resolved, the branch's other items still open), so keel's `sub_asks`
  skips only a landed branch's subscribed docs.
- Work sizing S2's landing review: an earlier start row whose work record does not read skips that bug with the reason;
  the pass goes on to the next one, and a wharf-runs from before the pair leaves the sizing out. A bug sized above s, or unsized, neither leads nor rides: no measured prior packs it.
- Work sizing S2 round 4: a start row's `rider_items` keep the fields a retry reads, never the whole desk item (two
  bugs riding each other in one pass no longer crash it), and a fresh offer under an earlier row's frozen work
  refits its riders once the Work line is in, so none is reserved that the brief and marker leave out.
- Work sizing S2: retrying an existing seed retains its original rider reservations and marker membership,
  including riders already at sea through that lead. Only fresh offers recheck packing limits and eligibility.
  An unread legacy rider identity holds the retry instead of silently releasing its reservation.
- park-land-on-green (2026-12-19): the run-end digest's review read (`stalls.review`) reports a build loop whose
  `landed` equals its end (build-review park's land road after a cap, a Redesign? answered land as is) as
  `landed`, so `digestlib.owed` no longer names its run's hand-over a stopped loop the owner owes. `test_digest.sh` cases.
- no-skipper-stands: `ask relay` with no live skipper, or no road to one, stands the item on keel's road
  (`keel stand --now`) when keel would stand it, and the run goes on with no WAITING line. Its asks row is marked
  answered and logged as a relay answered, an earlier relay of it from this branch that was left waiting closes in the ship's events,
  and the branch's PR, where there is one, names it under "Stood". A run's own ask alone: where its scope has a yard the
  ask stays open for helm's tick, which takes it to that scope's skipper (ships-default S3), and a leased ship's for
  its next holder. `--no-stand` (/finish's, which ends on its ask) leaves it to the owner. Where an answer to the item
  already waits in the worktree nothing stands: the run is told to `ask apply` it.
  Every other item (`Reversible: no`, unmarked, conditional, reopened, too-big, mode ask, a word dnd holds), an attended
  caller's, a skipper's own escalation (`SKIPPER_SCOPE`) and a relay made for a run that is over or blocked
  (`ASK_NO_STAND`: the stall tick's, run-vendor's) wait for the owner as before; a live skipper's relay is unchanged.
- Work sizing S2 review fixes: fresh rider offers recheck current eligibility, group limits and reservations.
  Frozen work membership remains historical evidence. Course fixtures now resolve peers by name.
- Work sizing S2: rider packing uses pooled small-fix code/test priors without changing reservation prices.
  Briefs request the builder's own estimate and `Left:` shedding; starts record secondary-file matches in shadow
  and retain the original work identity, membership and estimate through retries and reseeds.
- `helm_render.done_cards(states, root=None, now=None)` and `_today(t, now=None)` take an explicit clock (`now`,
  defaulting once per `done_cards` call to `time.time()`), so a run crossing midnight reads both PR merges and
  `autofinished` launches against one day; `test_helm.sh`'s board-cleanup "Done today" fixture pins a noon clock and
  adds a 23:59 / post-midnight case. `overview_state` passes its render clock (`at`) to `done_cards` and to the
  roll-off and today's-cost reads, and to `plan_cards(st, fired=None, now=None)` for a task card's Done today, so one
  render judges one day.
- Reports and `host()` edges (reviews 23-24): the one Reports child is always under the current key. Its pid file
  names its key, and a pass that finds a live child under an older one (07:00's new window, another fence) kills its
  group before it builds inline or starts its own, once `ps` shows that leader is the pid file's own supervisor (a
  recycled pid is never killed; its stale record goes); the pid file's writes, that kill and a supervisor's removal of
  its own file share a lock. A stale child that fails removes only its own key's copy, and a fault on the poll's
  Reports road (a pid file that will not write) costs Reports alone: the kept copy and one `reports:` note. The child's bound stops at 1800 s;
  a hand-run keeps the kept copy's build time, or its own (60 s at least) where none is kept. A failed scutil probe
  serves scutil's last answer, saved beside the board's files (`host-name`), so saved records keep the name they were
  written under.
- The board's poll pass under load (2026-12-18: up to one pass in five killed at the poll's 240 s, at a load near 60):
  Reports, a week of history and a quarter of a slow pass, is kept between the poll's passes (`overview-reports.json`,
  keyed by its shape's version, the fence and the week's first window). Once it is 15 minutes old a pass with room for
  its last build plus a deploy rebuilds it inline, unless the child runs; one without starts a detached child (one at a
  time, its group killed at 600 s or four times the last build) and serves the copy meanwhile, saying its age in the
  board's output (`reports: <n>h old`) once it is over 2 hours old. A copy under another key, a blind fence or a failed
  build removes the copy; a build that fails costs Reports alone; a hand-run always rebuilds. `helmlib.host()` probes
  the machine's name once a process (625 scutil calls, 8 s of a slow pass): scutil's own answer, or the kernel's where
  scutil is absent, is kept for good, and a probe that failed gives the kernel's name for 60 s before scutil is asked
  again; PLAN_HOST and DISPATCH_HOST are still read at every call. The board writes its phase trail as it goes
  (`overview-phases.json`, the poll's alone), and a killed pass's line names the phase and the two slowest before it.
  Issue [board-late-line]: the data-alone line says its outcome first and its cause last, folded onto one line; the
  poll's line drops the overview's fixed path, so a 300-character cut keeps "(too late)"; a missing MCP key or an
  unread data file is refused before any call, so a late pass sends the whole page at once. A `--replace` whose call is
  lost on the way (its newest-version read) goes again once in the same pass, time allowing. The CLI deploy's answer is
  read in spacesheep 1.38.0's own words (`sha`, `merged`); an `outcome` it never prints still records nothing.
- A backlog step of a doc named `idea-v<number>…` gets the topic `bl-doc-idea-v…`: `bl-idea-v<number>` is reserved for an
  idea's own attempt, and the queue refuses any other put there. The daily report still joins it to its doc, and
  lighthouse's bug prune still knows its review (idea-start S6, `tests/test_backlog_start.py`,
  `tests/test_day_report.py`).
- size-checks (2026-12-16): the stalls board reads `--size-why`, wharf-runs' new free-text reason flag, as one
  carrying a value, so a reason that reads `--login-pin` or `--login-prefer` never flips an entry's login preference.
  A stalled step's retry (`stalls_tick.dispatch_cmd`) carries the run's `size_why` as `--size-why`, so the ship's
  reason outlives the run that held it.
- review-vendors (2026-12-18): `stalls.py`'s suggested fix-round line for a held/capped G1/G1r stop carries
  `--harness <codex|agy>` when the round is a vendor landing review (read from the branch's committed `## Fix round`
  brief via `handover.landing_review`, or from the finish loop's recorded reviewer wording when no brief is present).
- topic-re-mirrors-backup (2026-12-18): `helm send --text` judges its topic by pickup's own pattern, read through
  wharf-runs' blueprintlib (`lib/topicname.py`), never a copy: sendlib's had kept refusing only `-raw`, so a send could
  seed a topic ending `-prerebase` that `pickup seeds` skips. A backup-named topic, given by `--topic` or taken from
  the text, is refused, saying why, before anything is seeded. tests/test_helm.sh has the cases.
- backlog-flow S1 (2026-12-18): `tests/gh_bug_stub.py` supports issue `PATCH` (`state`, `state_reason`, `labels`,
  `closed_at`, `fail_patch_issue`), `/issues/<n>/labels` `POST` and `/issues/<n>/labels/<name>` `DELETE` (`fail_labels`),
  and bounded `is:closed label:bug label:expired closed:>=<ISO>` title searches beside `is:open` so `todo-md`'s 30-day
  `expired` search and `Seen again` state restoration run against the stand-in.
- The tick restarts stalled steps on a tight week, as it already does for landings, leaving login choice to the
  account walk. No eligible login still refuses, and so does a week only an overdraw can run
  for a step under priority high, which dispatch would refuse at its start; missing budget readings keep the existing fallback and unreadable
  picks still refuse. Regression cases cover the starts, refusals and the landing pick's purpose, including
  S12's retry/start matrix with and without a limit stop. The source's gate summary describes the same rule.
- idea-entry S3: `backlog.priors()` reads trim's Size block JSON with its landing count and date (falling back cleanly
  to the linear prior when absent or unreadable), and `backlog.estimate()` adds the size band, wall hours, overhead
  slot-hours, 2x reserve hold (`hold_list_usd`), list-only named real money (`money_items`), vendor arms' tokens at
  trim's per-arm price (`vendor_tokens`), explicit `unmeasured` owner minutes (never zero), per-figure basis metadata,
  and a one-line `estimate_line()` formatter, all projected and scrubbed through `public()`. A step with a session
  and a human part is estimated as its build (cost, one run, its checks, hours and hold), a `lines: 0` one too; only a
  hands-only step (no session) is $0, whatever its lines. With no arm named, the band median prices the fleet mix,
  its effective figure trim's own; a named `claude` reads its own row. `public()` takes each vocabulary key's own words, so a `tier` is scrubbed unless it is a tier.
  Wherever trim's night ledger reads, the starter's week envelope and project share spend those band medians; a bad
  `aurora/trim-repos` line (an unknown `~user`, a denied folder) or any failure of trim's read keeps the stored or
  linear prior, never a failed build. A band or arm row prices an estimate only from five priced landings; a stored
  `arms` block is checked even without `sizes`; and `sources.sizes` names why trim's table was not used (trim absent,
  no vertical, a timeout, no sized landings, no band with five priced ones: such a repo never hides a later one's table), with a peers.sh case for the edge.
- model-aliases: the skipper runs on `opus`, the newest its CLI knows; a card with no model recorded says Opus.
- queue-issues S3: `helm issues pass` writes each job's queue lines as one comment per pass under its San Francisco
  day's issue, keeping each moves file's cursor and index order (a cross-host claim after its put) and skipping
  guarded repos, checked against one validated scope registry snapshot. Queue text links and mentions nothing: Markdown
  and HTML are literal, and every `://`, bare `www.`, `issues/<n>`, `pull/<n>`, `GH-<n>` and `@name` (after a
  non-ASCII letter too, and an address's `@`, so no email autolinks) carries a zero-width space; a branch shows verbatim in its code span, and a job's marker percent-encodes
  `%`, `@` and `>`. The arming dates itself from before its read, less 120 s, so no line written meanwhile is lost; a
  stepped-back clock never stretches the one-second write gap, and a malformed zone file falls back to UTC. A state
  file that exists but does not read ends the pass at exit 4 with nothing written and the file kept; only a missing
  one, or one for another ships repo, arms afresh. It requires
  the issues host, the machine token, an attended caller and `helm/issues-armed=yes` until S5; state changes and
  recovery follow in S7–S10.
- queue-root-cause S3 (2026-12-16): added `"built"` to `helmlib.STATUSES` and `helmlib.BUILT` (outside `helmlib.DONE`)
  and updated `adoptlib.wanted()`, `helm compile`, `helmlib.task_ends()`, `helmlib.ladder()`, `helm_render`, and
  `board.js`/`board.css` so unmerged builds/finishes show `"built"` in `Running` (not `"done"` in `Done today`), end at
  `built_at` in the ladder and timeline, are not overwritten by `helm compile`, move to `"parked"`/`"relayed"` on
  parked/relayed finishes or `"running"` on reopened fix rounds, and launch only on `landed.py` proof.
  A built step still reads as finished work: a person's step after it is the owner's turn, it has no cost to go, overrun,
  open ask or skipper of its own, and the reports and the VS Code extension count it on its build day. A step wharf owns
  stays `"built"` while its landing parks.
  A sender's line reads `ended: built` for such a step, and `helm send`, the pickup mark, the yard row and `yard-on`
  count it as over.
- Charterer S7 preparation: `helm charter --notify-probe [--json]` checks attended local
  VS Code presence and primary Claude account eligibility. The extension publishes short-lived
  local window focus/activity samples. Neither channel has a sender yet: the live Claude
  tool and phone probes remain owed, split into S8.
- Charterer eligibility probes hold malformed, deeply nested JSON and looped account paths
  without disabling another channel or window; primary-account failures use explicit exception types.
- The `claude-app` rung's no-road reason names its call, `PushNotification` (charterer-s7 D1-A), and the
  phone-push observation still owed; the rung stays without a sender until an attended session sees one.
- `--notify-probe` holds every caller without `CLAUDE_CODE_SESSION_ATTENDED=1` (a `claude -p` one, or no marker) and
  sees VS Code's side panel (`CLAUDE_CODE_ENTRYPOINT=claude-vscode`) where no other terminal names itself.
- The extension publishes presence only where the regatta config dir exists; another account row's looped home no
  longer holds the primary's `claude-app` gate; a `when: present` rung's hold names charterer S8, where presence is wired.

- Added public twin OIDC store-release workflows (`.github/workflows/marketplace.yml`,
  `.github/workflows/openvsx.yml`, allowlisted; each split into a `build` job and a `publish` job, the only one with
  `id-token: write`, both gated on `220labs/regatta` `main`; Marketplace publishes with `@vscode/vsce@4.1.1`, whose
  OIDC exchange the Marketplace accepts, and the extension's devDependency moved to 4.1.1 with it, helm's suite
  holding the workflow's pin to the lock) and wired regatta's `.helloworld/nightly` for the helm VS Code
  extension (`modules/helm/vscode`, `220labs.regatta`; its `release:` lines commented out until each store's setup is done); live publishes wait on owner OIDC environment and store
  publisher setup (`TODO.md [marketplace-oidc-setup]`, `TODO.md [open-vsx-register]`).

- keel-letter-condition (2026-12-15): Reports' answer pick (`_answer_pick`, `_doc_answers`) and the backlog Course's
  word read keel's judged grants, so the owner's `B - <words>` under intake's judged line reads B there as in keel; the backlog passes them only when set, so an older keel still reads the rest.
- Builder peer reads, local ownership and queue-card routing accept both short and legacy suffixes from the core table.

- queue-fire-race (2026-12-15): stalls reads a start handed back because its start word lost the queue ref's lease
  to other hosts' writes at every ask (dispatch-queue's `contended:` line, `CONTENTION_WAIT`) as a wait, never a
  refused start toward S6's "claimed N times, last refused at its start"; an unread home stays raised.

- A guarded or confidential repo's Course docs are cards on the deployed board, whole: the ask poll scans their
  branches, and the board shows their title, Summary and pick, drains their Saves and shows their receipts, as any
  other repo's. `helm/board-guarded` brings the placeholders back for a board whose space someone besides the owner
  reads (K6): absent or `whole` shows them whole; `strip`, any other word, a key that does not read, a link to nothing
  and a core that does not load all strip. Every copy on the host stays stripped whatever the key says: the shared
  `asks.json` keeps a guarded repo's row as its keys alone (`fenced`), the whole row sitting in the checkout's own
  `.git` (`helm-asks.json`) beside the poll's mirror and PR cache (`helmlib.fenced_dir`); `overview/state.json`,
  its page and `helm board --json` hold placeholders (`local_view`); the deploy's whole files live in
  `overview-whole/` only while it runs; the local server frames no guarded doc; the poll's log line masks a guarded
  repo's ask, while the banner on the owner's screen stays whole. A guarded repo's run, wait, stall and lookout cards
  strip on every board, as before. Under strip the poll's banner and
  dry-run line name neither the repo, the title nor the branch. A guarded ship's relayed ask the poll also read is
  one card: the poll's whole one on the owner's board, the ship's placeholder under strip. Land and hold stay refused
  on a guarded repo, a relay's title stays masked, and its git road stays off.
- issue-loop S23: a bug's start carries up to `helm/bug-group-max` (a new limit, default 4) open bugs of its target
  repo whose `Where:` names the lead's file (a file-like word: an extension or a repo root), the unattended class
  first, then by rank, each passing the desk's gate as if it sailed alone (`ops:takeable` in the class; outside it only
  beside an approved lead, `Reversible: yes` and no `approve_why`); never one ops:failed, at sea, fenced, the lead's own
  alias, held or killed on the Course doc or refused by the start record, and none beside a lead the desk does not
  follow (approved, not takeable: issue [s19-desk-follow]). After the seed and before dispatch the starter posts a
  marker comment on the lead (the seed branch and a `Rider:` line each), the record the desk closes by; one that does
  not post gives the start back as a refused dispatch. `bug_group_max` reads through lighthouse's one reader. The brief
  names each on a `Rider:` line and quotes its title, Where and Done means as untrusted prose, and in place of "Do not
  broaden scope" says which to fix and the pull request's `Covers:` (the `Rider:` line's text copied, key optional),
  `Duplicate:` and `Left:` lines. A rider reads
  at sea while its lead does (the brief's `Rider:` lines, and the starter's record on its host), and goes back as it was
  when the group ends: its labels, verdicts and an approve untouched.
- The board's data alone goes up again (issue [board-data-conflict]): every version of the board's space builds on
  the one this Mac published last (`overview-version.txt`), the data's `create_version` as its `parent` and the
  whole page's CLI deploy as its `--base`. Without a parent spacesheep laid each data version on the MCP client's
  own last version and refused it, as a line clash with the CLI's newer page or as `no_base`, so the whole page went
  every pass. With no version recorded the data waits and the whole page replaces the live version (`--replace`).
  The record is cleared before each deploy and written once it returns, so a killed or failed one leaves none, and a
  whole deploy refused on its base goes again at once with `--replace` while the pass has time (any other failure, a
  cap or the network, goes once), and a `--replace` that cannot read the space's newest version goes with neither
  flag. A version the server merged, rebased or replayed with another writer's part is not recorded, and a
  spacesheep CLI older than 1.36.0 (no `--base` or `--replace`; a pre-release of it counts as older) deploys as
  before and records nothing, so the data road stays off there; one whose version does not read (a loaded Mac)
  builds on the record still, else on the version this Mac last read for it (`overview-cli.txt`). A replaced live
  version is said in the poll's log, and a data version refused near the pass's kill time leaves the whole page to
  the next pass. A failed deploy's log line quotes the CLI's `✗` message, its cause.
- issue-loop S24: a bug's seed brief quotes its filer's `Seen again` comments (every page, inside pickup's caps), and
  its Done means takes each sighting in: fixed, or named on a `Left:` line; a size or arm read never reads them.
  The rider pick (S23) takes a `Related:` line either way between lead and candidate as a reason to ride beside the
  shared file, said on the rider's block; every other gate is the same.

- A running job's unseen age (`unseen_s`) no longer redeploys an unchanged board; audit uncertainty still changes its signature.
  Nor does the day's put and done count aging out.

- Scope reports retain confidential adopted and completed ships across all seven report windows, dating completion
  by `built_at`. Landings follow the repo's forge as the core reads it: on GitHub one merged-since search per scope
  repo (its absolute entries included) counts each PR merged in the windows once, by url, a launch's or a hand
  merge's alike; off GitHub each launch line in the windows is the merge, at its own time. `landed` reads as
  `launched`, a line dated before the windows is skipped unjudged, an unread landing log or checkout stays unread,
  and historical Dream verdicts verify their matching committed exports (`unverified` on a host with no vault). The
  hosts read and the four report readers start before the shared pass, under one deadline 20 s before the child's
  kill; a timed-out child takes its process group with it, and its pipes are drained for 5 s at most. The writer is
  the yard, else the primary laptop, by health's rule (an empty yard is none). Spend judges each folder once and is unread when any host's
  `calls/` folder will not list; a skipper record's runs are no finished steps; a `"yard": null` scope writes on the
  primary laptop. Named-scope dry runs are refused before any document write.

- A current terminal usage-limit stop in a live waiting or idle session reaches limit handling before the
  prompt and warm-idle rules. For 5-hour, weekly and session limits the tick waits for dispatch to end its
  process while its watcher lives, and raises the card once dispatch has not ended it 30 minutes after the stop
  row's own time (a stop of unknown age at once); the board shows it in Blocked as a wait until then and in the
  owner's column after. With the watcher gone the old rules apply ("live: waiting" for a waiting session). Per-model and bare limits are
  raised to the owner, live or ended, under one rule, so dispatch's end raises nothing twice; helm never retries
  them with `--account auto`, whose pick judges no such window. A stop is judged, and shown in the card's evidence,
  by its first line, as the adapter and dispatch read it; a scoped run's open ask is still relayed while the stop waits, and a retry after dispatch ended
  the stop without a requeue, or a run carded earlier while it lived, waits out its backoff from the end. Ordinary
  prompts, model quotations and sidechains keep their existing behavior; a stop superseded by a new turn is no
  limit stop, live or ended.

- A confidential scope's document now includes its reports, backlog and weekly pass verdicts, with list and effective
  spend in separate fields and each unread source kept explicit. The separate scope-console job refreshes documents
  every five minutes on each scope's yard, or the configured primary laptop when it has no yard; its log names only
  scope markers. `install.sh --plist-scope` previews it; attended `--schedule-scope` installs it on macOS or Linux.

- handover-gaps (2026-12-15): a Claude build that ended on a usage limit and that the fleet queue holds again (a claim
  picks a login with room) is listed as queued, `limit: queued again`, never an S1, as the vendor road's limit already
  was (stalls' `judge_runs`).

- A Save on a Course page reads answered on the board only while the lookout's pass has not refused or held it, and
  only when it was the owner's (issue [page-rung-outcome]): keel's pass now notes what became of each Save, and its rung
  turns refused (set aside, with the why) or held (a worktree a session holds, a host rule overridden, a commit not
  pushed) on the card, which reads owed again with "You answered on its page … · held — …". A collaborator's Save,
  which keel takes in as no owner's answer, no longer drops a question from the decisions owed. A Save's outcome is
  matched to that Save alone, by its own time, so a seq a restarted room uses again never borrows another's; the run
  host's `taken` beats another host's `held` of the same Save, an item the pass kept the doc's own answer for reads
  refused with that why, and an older snapshot never turns a judged rung back to answered.
- The ask poll keeps `BOARD_RESERVE` (240 s) on the board host for `poll_board` and runs the board right after
  `poll_tick` (before the stand sweep, drain and lookout), so neither a slow tick (with or without a wharf step) nor a
  slow lookout can starve it, and `poll_board` reads the tick's kept judgment while fresh while handing unused time on
  to the lookout; `poll_board` kills its own process group on timeout or poll unwind and always names the limit it was
  given in its failure line, never cut off past 160 characters of command path (issue [board-pass-load]).

- The ask poll and board treat an empty Answer box with a closing reply (`> **Void.**`, `> **Done.**`, any
  reply) as answered, by keel's own `answered()`, and so do the ship hill's decision count and the listener's
  `ask_settled`; a last `> **Reopened.**` keeps the item open, and an
  earlier no-pick hold git still holds keeps it open until released. `ask relay` and `ask answer` refuse a
  reply-closed item as answered (a markerless one included, without a traceback). A branch whose asks a
  reply resolved goes into the poll's `ended` list, from a changed doc or an `Ask:` trailer alike, so its
  stopped WAITING run does not come back as an S6 stall card.

- An edited signed idea resend whose replacement shared claim fails keeps its verified wording and start
  alongside the original unfiled claim evidence. Later drains use the correction without resetting the retry bound.
- The same day's late embark memo leads the plain memo on the board and carries the Embark label,
  whether discovered as a memo card or through the lookout.
- A repeated signed idea POST whose new shared claim fails retains the verified unfiled retry's proof, claim id
  and attempt count until a replacement claim is confirmed.
- The idea composer's provisional takeover receipt yields to confirmed retries and refusals in both board receipt
  merging and draft settlement, across reloads and differing host clocks. A genuinely uncertain drop stays locked.
- A shared idea whose proved-unfiled retry lost its receipt write recovers on the claiming host's next drain or
  publication. Its verified capture proof names the exact claim and preserves the retry count across takeover;
  an older proof or an uncertain drop releases nothing. Existing capture proofs keep their original signature.
- Receipt pushes check their actual destination. A room-only host without the shared page's masking proof holds
  both drain and page-save pushes, including empty ones, while its independent local receipt view and room keep
  their own policy.
- A publishing backup's board says that main's scheduled check is not read on this host (board-fresh-anywhere D3-A).
  The notice appears in both page shells and changes the publication signature without adding an owner card.
- A fallback standing by or held still refreshes its local board. `board --deploy --open` creates or updates
  the local page while leaving the primary's publication untouched and retaining guarded-row masking. An error of
  the render itself fails the command as before, never read as a held publication.
- The shared board's claims, after review: a Hail or Hold claimed and never confirmed reads `unclear`, and one still
  running gets no answer from the other host; a host's own final outcome replaces the claim whose write was lost; a
  signed idea that got no claim keeps its proof, says it is not filed yet and goes on the next pass. The masking proof
  holds only what masks. An unread policy stops an outgoing receipt push instead of sending an empty one.
  A damaged local record of handled presses no longer stops the board: it publishes with the page's own press history,
  and only a page with none yet waits. At spacesheep's 24-hour publish cap a room Hail or Hold waits, and its receipt
  names the cap and the local board, where the press works at once; pressed there too on the publishing host, the held one
  is refused, not run (on another host's board both run). A Hold the cap outlasts says it will not run. A cap refusal on
  either road is kept in the publish log, so the next pass waits. One laptop alone is the shared page's primary, a backup
  stood down only reads the room, and a Hail never confirmed or refused is said on the page.
- A fallback verifies the primary's published masking policy before rendering and on both live deploy
  roads. Differing readable guarded lists, missing proof or a changed policy hold publication and
  outgoing receipts. The primary seeds the proof even when its cards have not changed.
- Shared-board ideas now carry durable claims and bounded retries across publishers, including ideas captured on
  the local token road. Unknown drop outcomes are never captured again. Receipt streams apply the shared page's
  effective guarded policy on every update, including listeners surviving hand-back. Published-state reads use the
  authenticated file API for private dashboard URLs, with chunked reads pinned to one deployed version.
- Shared-board room Hails and Holds belong to the published role. Consumed event IDs travel with both deploy
  roads across takeover and hand-back; each external action needs a confirmed shared claim, and an uncertain
  claim is never replayed. The publisher test now has its serial dispatcher label, and the backlog regression
  inspects the overview implementation behind its publisher wrapper.
- The board can use a configured fallback publisher while the laptop sleeps: one shared page and pin,
  takeover after its published clock lapses, immediate hand-back, live-version bases on both deploy roads,
  and guarded rows stripped on the backup. `helm board --published` reads the page's scheduled clock only.
- Keep the nightly workflow contract tests aligned with the separate shakedown canary fence command (test-env S15).

- The backlog reads a step's project as keel's lookout does (issue [backlog-s4-reads]): a backticked name in
  parentheses that holds a `/` is a path in prose, not another repo (`project `demo` (`bin/x` is born in …)` sails),
  and a session's placement `in <repo>/` counts only at its segment's start. A second repo written only as a path in
  parentheses reads as this repo's: write it as a name.

- chain-login-draw (2026-12-14): `stalls_tick.dispatch_cmd` keeps `--account bound` only when retrying the same bound
  step (`redispatch`), never when starting the next step after S2; `stalls.py` keeps reading `--login-prefer` on old
  entries.

- The backlog's fence spares an open repo's whole key from the scrub (issue [backlog-s4-reads]): a confidential word
  inside an open key (`acme` in an open `clients/acme-tools`) no longer renames it `<scope>-tools`, which made the next
  pass's refence drop that repo's items; a word that runs past the key is still masked.

- A receipt or a page Save marks a card answered only for the question it answered (issue [donemap-hash]): the drainer's
  receipt carries the item hash the answer was given on, a page Save the hash at the commit the page showed, and either
  must equal the card's. A question revised by a design pass, or cleared and asked again, under the same Dn stays owed.
  A receipt or page note written before the hash rode on it matches no card: the card reads owed until it ages out
  (6 h), one more look rather than a decision dropped unseen.
- An answer requeued after a "diverged" refusal is taken again only where the drain finds its envelope, in the log or
  the room read to its end (issue [requeue-diverged-gone]); one whose event the room no longer holds is refused for good
  with "its event is no longer in the room — answer again", where it read `sent` for a week and then "not drained — run
  helm act --drain", which could not help. A pass that could not read the room leaves it refused "diverged" for the next.
  The log's copy of a room event counts as its envelope for a requeued answer, so one whose room event aged out is still
  taken; a pass that put one back unread reports no drain of it; the room reads as read to its end only on an empty
  page in the shape the reader knows.

- The board's data deploys apart from its page: while the page itself (`board_page` with every snapshot left out) is
  the one last deployed whole, a change of cards, receipts or the Engine room sends `state.json`, `engine.json` and
  `backlog.json` alone, one background version that keeps `index.html` (`deploy_data`). A new page, a new space, an
  unrecorded address or a whole deploy older than a day still sends the whole page; the page reads its data at load
  as well as every 30 s.
- Temporary stop questions carry their own Course page and GitHub links on the board. A missing
  Course page is named on the card; a sibling branch's page cannot stand for the stop's answer form.

- `backlog_course.py`'s `deployable()` asks keel's page fence, `mirror_target` (sheep-mirror-default S1), before a pass marks a page pending, falling back to `never_mirrored` on an older keel. A refusal only that fence makes (a malformed registry `guarded` list) used to fire inside `keel.sheep` after `publication_pending` was saved, and every later first-publication pass then stopped at "identity unresolved".
- An answer is never left refused because this host's copy of its branch diverged from origin: keel now writes it onto
  origin's tip, and every answer an older drain refused "diverged" is taken again once. Each receipt carries the words
  given, and a card shows the answer last given for it, wherever it waits ("You answered here at 10:32: C · refused —
  …"), in every browser, until the doc's own Answer replaces the card (the owner, 2026-12-13: four board answers stayed
  refused and showed nowhere).
- The board never loses words silently: a refused Copy answers, a failed Save, a Save the room or the local server did not take, or a browser that keeps no picks opens a panel holding the drafts as text (a copy's focused for ⌘C), where a 2.6-second toast was the only word before.
- Answers reach the board as they are given (the owner's first week on the board, 2026-12-13). A Save on a Course page
  marks its questions "answered on its page" within seconds: keel's watch notes each Save it sees and holds the pages a
  reader has open, and the board's listener pushes the note to the shared board, a peer's note read over ssh every 15 s.
  A Save on the board drains within seconds: the ask poll keeps `helm act --listen` running on the host that deploys
  the board (it re-execs itself hourly; an unattended caller starts none; `helm/listen` set to `off` starts none and ends a running one at its hour's end), where it ran only beside a local `helm board --open`; the drain had waited for
  the poll's board step, which a loaded poll skipped. An answer the writer took reads "saved here · in git" where it
  stood, never owed again before the poll drops its card.
- Your saves, at the top of Decide: each answer saved on the board, from sent through the writer, committed and pushed
  to off the board, a refusal with its reason; folded at rest, open for ten minutes after a Save, kept a day once all
  are through. A Save's toast says where the answers went, never "saved in this browser".
- A doc keeps its group while its questions are picked or answered: one whose last question was picked moved to the end
  of the rest (some 21,000 px down a night's board) and read as gone before its Save. Only a mode's take moves a doc.

- The board's poll pass fits under load (issue [board-pass-load]): it stood still from 01:09 to 02:29 on 2026-12-13 at
  load 20. The board takes the stall judgment the tick made earlier in the same poll (`stalls.kept_judged`: this poll's,
  by its parent pid, under 10 minutes old) instead of judging the fleet again; `landed_on_main` keeps its answers across passes
  (`landed-proofs.json`: a landed tip stays landed for a day, a "not landed" holds an hour); and the backlog is built in
  a child of its own (issue [backlog-s4-reads]), which a supervisor kills whole, git and gh reads included, at its
  deadline. Under the poll the board starts it at most every 15 minutes (`HELM_BACKLOG_EVERY`), never waits for it, and
  shows the last build whole, proposals and evolve, tidy and bug rows included, while the registry and guards read as
  when it started and ended (as the starter's pass is taken), never one older than the page's; a hand-run waits up to
  `HELM_BACKLOG_DEADLINE` as before, for the poll's build when one runs.
- A skipper record's run card still `running` with no word for over `stall_days()` (7) is a header count, not a card,
  and its WIP PR counts idle: a run that died before it reported an end kept its card `running` for good (64 on
  2026-12-13, 56 past a week). A card waiting on the owner, blocked or parked keeps its place however old.
- A doc's link on the board opens its spacesheep page wherever one is, GitHub only where none is (helm-course-links): the
  board read this host's keel pins alone, so a doc handed over on another Mac or a node opened on GitHub. `bin/doc_pages.py`
  reads the peers' pins in the board host's poll; a doc ship (the board, the VS Code view) and a lookout card link the
  page too, and a doc shows one link, never Course and GitHub side by side. A page found changes no card's done or snooze.
- `stalls.py`: a vendor record held on a typed `blocked` result whose D-item run-vendor relayed to a skipper
  (pipeline S2's `relay.relayed`) is an ask, never a card; `red` and `no result`, the machine end's stalls, are S1
  cards. Cases in `test_vendor_records.sh`.
- `backlog_start.py` / `backlog_sources.py` / `backlog_course.py` (issue loop S19): your approve starts a logbook
  bug outside the unattended class (size `m` or `l`, the desk's rung 2 or 3, a failed attempt) by S10's road whole.
  The source marks such a bug `approvable` where R6 allows (`Reversible: yes`, the desk's verdict on its current
  `Repo` with its place, no alarm and no held class, filed by the machine account or you); the Course doc asks its
  approve; `helm backlog approve bug:<Key>` gives it from a session you attend on the backlog host, refusing every unattended marker and a
  skipper's, a bug at sea and one the starter's own bar refuses, into the Course state; `hold` and `kill` still reach an approved bug. The
  approve overrides the class's caps (`cost_auto`, `importance_auto_max`, rung 1's `labels` and `repos`), a time-based room cap waits unasked inside
  its window, an open-PR refusal needs a newer passing desk verdict, any other refused cap refuses, a start on either
  road spends the word
  (one approve, one run), the label swap takes `ops:failed` off where an attempt failed, and an `ops:failed` bug starts
  again only on an approve newer than its last attempt, never beside its open pull request or live queue entry. The
  board's decisions-week count takes an asked bug as it takes any askable word. A stale `ops:takeable` label left on
  a bug edited out of the unattended class comes off at the approved start and is restored if that start rolls back.
  The held classes are read in the issue's current text; a rung-1 bug held only by a tightened class cap is asked
  too; a fresh approve of a failed bug gets its own topic, and a label rollback that failed holds the bug through
  every later approve until its labels are checked. A refused seed or dispatch keeps its day's wait across a second
  approve; a failed bug's approve is refused while what reads it at sea is unread; an approved start needs `Done means`.
- The scope console's engine reports unread when any host's scoped facts could not be read,
  including an unavailable login reader or sleeping peer, while retaining the facts that answered.
- S9 review fix: account cards show both waiting draft and contact-proposal counts; proposal-only accounts remain visible and confidential proposals use the same guarded shared placeholder and private scope board.
- S9 review fix: confidential draft cards carry comms' validated scope anchor as `_cwd`, so the owning scope's board includes them. The shared overview still removes the path and exports a guarded placeholder; a regression exercises `scope_doc.build()` and the placeholder's shared key.
- S9: shows one count-only card per mail account with waiting drafts, using comms summaries without reading mail, draft ledgers or thread refs. Zero counts withdraw cards; confidential accounts use the existing guarded placeholder and salted key. Missing comms or unreadable summaries report a fixed stderr line.
- `dep_landed` passes the content-cache write gate to its freshly loaded landing peer; read-only dependency
  checks leave content memos untouched, while acting checks retain caching and the same verdicts.
- The landing judge honors its read-only and dry-run gate for content memos, including directory creation;
  acting ticks still persist scans.
- `ask_answered`'s landing proof (a rebase-landed answer) takes the same content-memo write gate.

- The shared board deploys again: `helm board --deploy` ran past the ask poll's 240 s on a host with hundreds of run
  records, so the page stood still from 2026-11-27 to 2026-12-12 (and the tick, the same judge, timed out beside it). The
  judge reads the registry, the runs and the logins' folders once a pass, the peers side by side and a worktree's git dir
  without a process; the board gets its kill time as `STALLS_DEADLINE`, reads the landed proofs the tick kept and keeps
  60 s of it for the deploy.
- The board reads true (helm-course-links): Fleet's headline counts runs that said something in the last day (64 of 82
  had been silent for longer) and names the rest apart; a PR two clones of one repo list counts once; a typed skipper's
  updates go by their last word, with the day when it is not today's; a doc ship shows no cost where none is recorded; a
  long title is cut at a word. On a phone a decision shows its page link and a long path no longer widens the page; a
  question's and an option's `code` is drawn as code.
  An open PR two clones list is one card too, and a landed one keeps its ship whichever clone the ship knows. Every link
  to a sibling branch's page names that branch; a memo read from a checkout links its page; hosts' deploy times compare
  as moments, not as each clock's text.

- While dispatch's queue does not read, the tick holds a dead build's retry and raise, keeps the issue it has open, and
  the pass notes the unread queue.

- Queue no-eat S10: build retries yield to every queue-held branch. Attended `ask answer queue:QID`
  answers an exact park; the Engine room shows landing and uncertain jobs, breakers and an audit-aware digest.

- The charter's answer road (docs/charterer-2026-11-01.md S6): `helm charter --answer PLAN DOC Dn "<words>"` takes the
  owner's answer from the charterer's chat to the ship's yard (`--answer-here`, which runs `ask answer … --source
  "<owner>, chat" --script` with the relay's road back). Refused (6): an unattended caller, words no whole message the
  owner typed in that session holds (its transcript here: a hail, a tool's output or a paraphrase never answers), and
  an item already answered (the ship's record, the doc or a pending answer), naming who, by the item's own Answer
  history, and where. First answer wins across board and charter: an accepted answer reserves its item under the
  intake lock, across batch rotation and failed applies, and a chat answer waiting in the yard's resume outbox
  refuses the next charter answer (a board or page Save after a chat answer handed to a fresh run can still win: the
  drains do not read the answer store yet). The doc is read from the run's worktree only while it is on the run's
  branch, with origin's copy judged too when origin holds commits the worktree lacks, else from origin (a failed fetch
  leaves it unread); a stale checkout uses the recorded remote
  reply road or refuses before `ask`. Relay lookup prefers an exact document path. Scripts keep resume/outbox
  delivery for dispatched workers; passive pending delivery is for typed holders. A `HAIL ask` leads with its ship's
  id; the pass tells a ship's charterers it ended before it leaves them. The board names each ship's charterers and,
  on a question's card, the rungs that fired for it, and drops closed predecessor issue numbers after a class change.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- Engine receipts rank server results above client clocks and provisional failures, including tied timestamps;
  final refusals carry their completion time. Escape closes focused Limits and Ceiling controls, switching hosts
  resets the previous Limits draft, and Ceiling reports partial completion only with evidence that a write occurred.
  With Limits and a Ceiling open together, Escape closes the control holding focus first, so a Ceiling's draft
  and focus never outlive an Escape typed in its field.
- Engine room Ceiling opens empty, never a made-up 90 %, says its line stands over budgets.json until `regatta limit
  unset`, and reads the login's own line first (naming what it replaced; a value it already holds is set again, the write being
  `--all`); a known host `--all` has no road to reads part done, named. A provisional receipt reads running, then outcome unknown, never a failure to clear and press again; a press no drain
  took in ten minutes says so; one Limits Save is one send. A load-max save on a berth log-only host is refused, Settle's
  exit 3 reads part done where records ended, a future-stamped verified line is refused, and the usage source's time is
  its newest sample's, never a file's mtime. A verb past its bound is killed with its process group and reads outcome
  unknown; one is started only with its bound left of a caller's deadline; a Ceiling retried after part done reaches
  every host again; load-max's refusal follows berth's own log-only rule (load-margin read too).
- Engine room Limits refuses an unread host reader even when `limit get` exits zero with a file value. Receipt
  merges keep newer Engine results over older preliminary failures, and the usage chart uses the shared source loader.
- Engine room actions refuse to start when their replay-prevention record cannot be saved. Limits also refuses a
  failed `regatta limit get`, even when its output still contains the file's value beside a failed reader's note.
- Engine room, the code review's round: the POST's drain bounds its verbs by its own kill time (a verified press that
  will not fit is refused in plain words), and a verified line waits for that drain's whole life before another refuses
  it; a padded id matches its handed one; the provisional receipt is stamped as its verbs start and names its bound;
  the Ceiling reads an overlay's `Login: 85` as the login's; the usage chart reads each sample file from its end, in a
  child the render abandons past 20 s (a stalled share); the load chart keeps its last 8 h and a lone sample draws a
  dot; leaving a tab or the Engine room, or pressing Ceiling again, closes the sheet or strip with its draft reset.
- Reports' Day report shows completed issues and TODO drain with their start and landing roads and the
  unattended closure headline (issue loop S20), through the report's field and GitHub-link allowlists.

- helmlib's GitHub merged-PR read falls back to a 3000 s recheck, as landed.py's `GH_RECHECK` now says, not 600
  (gh-quota-2: helm's readers on every host spent the machine account's hourly GitHub quota).
- Retire `helm send --handoff` and its brief-to-blueprint maker (ships-default S5). Explicit blueprint
  files, branches that add blueprints, `--text`, pickup, listeners and existing laid ships keep their roads.

- Scope console S2: the scope's engine and header use `hosts --scope` for runs, queue and login windows.
  Scope membership keeps relative repository keys whole and judges peer paths by every trailing key,
  closing S1's same-name leak for ships and stalls, including unlisted glob members (D5-C); a ship task's
  relative key reaches the judge whole through `_ship_private`.
- engine-room S5: `helm act` runs the Engine room's presses — Kick (`dispatch --kick`), Settle (`dispatch-rc settle
  --stale` on the host it names, a peer over `regatta/fleet-ssh`), Pin and Unpin (`dispatch-queue repin`), Cancel
  (`dispatch-queue cancel`), Limits (`regatta limit set KEY VALUE --on HOST`, after a `limit get` whose live value must
  be the one the page showed) and Ceiling (`regatta limit set week-hard-max LOGIN:PCT --all`) — each with a receipt the page
  shows where the button stood, a refusal in the verb's own words. A press is an unattended caller (the markers
  exported) and runs only on the host its envelope names; every verified kind (Pin, Unpin, Cancel, Limits, Ceiling) is
  refused off the token road; on it, it runs only for the ids the local server's POST handed its own drain, never for
  a line read back from the action log (any process of the login may append one), and never where the drain itself is
  an unattended caller. Kick names the deploying host; each verb's drained mark is saved as it ends. The page sends through the
  board's road (the token road where `helm open` served it), opens a host's Limits sheet (only changed fields sent,
  each with the value it showed; an empty field is never an unset) and a login's Ceiling strip, and the Hosts tab draws
  two charts: each host's load per core from its row's `history`, each login's week from usage-report's plan samples
  (`engine.json`'s new `usage` source), unread where a source did not read, never zero.
- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py`, migrated identical test helpers to `modules/regatta/tests/lib/suite.sh`, and documented `test_helm.sh`'s `check()` variant.
- The doc watch (`bin/doc_watch.py`, confidential-doc-watch): the ask poll reads keel's `sheep watch --json` on every
  host at most every half hour, and each confidential scope's page open beyond its Team (public, open, signed in, listed;
  a domain where get_space's answer names one) is one guarded Decide card naming doc, page, audience and since when (the board host's poll reads each peer's
  cache over ssh too, so a page pinned on another Mac or a yard is a card there): the notify ladder's lowest rung, the
  board alone (the shared board shows its placeholder, the scope's own document the page). `regatta helm doc-watch`
  lists the pages (`--all` with the hidden, `--json`), reads now (`poll`), and silences an alert for a span or for good
  (`silence <page> [--for 2h|3d|1w]`), hides it from the board and the list (`hide`) or lifts both (`unsilence`); the
  state is the cache's (ASK_CACHE_DIR's doc-watch.json), so it outlives restarts, and a change of the page's audience
  raises it again. The watch never deploys, shares or deletes. A read that has failed for a day is one card: this
  host's, a page whose audience never reads (silenced or hidden as "audience unknown" until it reads), a peer the board
  host cannot read or whose own poll stopped; a poll that cannot tell whether it is the board host keeps the peers'
  rows and the owner's silences of their pages as they are.

- The stall judge reads a vendor run parked on its sweep's `ci` wake (park-prevention S2: a third pending end) as
  queued, never an S1 at its park: wharf-runs' queue reader names such a park `its job waits on its wake`, which is
  no person's park; dispatch's queue cards it once the wake stays unproved past 48 hours.
- The Engine room shows built work as built (park-prevention S5): a queue row whose park reads `built: …` is
  `built · its landing takes it`, tone ok, its chip `no host: built`, its why naming the lander's put past the bound
  (D4-C); the board's queue schema passes hosts' `built`
  count; `adoptlib` reads a step as built from the queue row's `shown_built`: a landing the judge refused too, never an
  end that proved nothing. A build put or claimed again after its step read built (a person's `--replace`, an answer's
  wake; its put or claim newer than the step's `built_at`) reopens the step, `planned` or `running`, where it stayed
  `done` (S5's review); the run that reported it built while its job still runs, and a finish, never do.
- The board shows one "main is red on <host>: <command>" card per host and command (wharf-runs' `main_red.py`, read
  on peers too, its cases left out), naming its fix brief; a landing waiting on a shown card has no stall card of its own, and
  the tick's `main-red` road leaves "the card is open" unraised while every other wait on that road keeps the
  three-hour bound (red-main-card). A reopened card's opening joins its hash, so an earlier Done never files it under Later.

- keel-answer-shapes S11, the reply road: `state()` keeps the contract's `pick_mode` from every relay event as given
  (absent clears it, a re-relay `fit()` cut to its essential keys included) and guarded `public()` drops it; the
  scope skipper's re-hail and the git-road hail word ` — Pick: any` and the set's hint from it (a recommended `none`
  still offers the text; the git-road hail's short forms carry no hint). `--send-only` judges a set by the relay's
  own record (its newest event, or the asks.json row where that is newer) and the road, in place of S8's refusal of every set: a record saying `one` refuses it, `any` sends it,
  and with no record it goes, sorted, on Talk, whose kept line keel's intake judges at the run's apply, and is refused
  on SendMessage, which carries text alone; a refusal under `--branch` says which item it read (origin's, or the local branch's where origin was not fetched). A typed `A + C`
  that keel would read as no pick is refused naming `--pick A+C`. `--send-only`'s Reversible: no refusal reads the
  newest event naming the ask that carries one, a newer one carrying none deferring to the asks.json row, so it
  holds past an escalation's event (main's fail-open). test_ask's S9 cases compare resolved fixture paths.
- keel-answer-shapes S10: helm's board draws `Pick: any` checkbox rows and the "None of these" row through keel's
  controller (`board.js`), with `doc_decisions` exporting `pick_mode` and keel's recommended set (`A + C` or `none`,
  never empty for the empty set) as `rec`; `ASK_FIELDS`, `SKIPPER_ASK_COPY` and `BOARD_SIG_KEYS` carry `pick_mode`
  while `CARD_HASH_KEYS` omits it; `tierOf` reads sets and `none`, `no set` stops yolo, `takeIrr` picks through `KDC`,
  one-way confirmation persists across polls only while hash, tier and class stand, and Reports' `_answer_pick` reads
  marked answers with `pick_mode` so sets count as sets rather than words (`ANSWER_KEY` v8, `SEEN_KEY` s2).
- keel-answer-shapes S9: `ask relay` of a `Pick: any` item says so, ` — Pick: any` after its recommendation, and its
  reply offers `--pick <A+C|none> "<why>"`; the asks row and the ship's event carry the contract's `pick_mode`, `any`
  or `one` (an unmarked re-relay writes `one`). An unmarked relay's line is unchanged, byte for byte. The listener's
  `ASK_REPLY_RE` reads both hints, the skipper's brief and ask_guard's relay hint name the set beside the letter, and
  the `--send-only` set refusal offers `--branch B --repo R` only where it was not given.
- keel-answer-shapes S8: `ask answer --pick` takes a set on a `Pick: any` item, `A+C` or `none`, and writes it
  `A + C — session <id>` in listed order; it is written only where keel reads the finished line back as that set,
  so an unlisted or repeated letter, a set on an unmarked item, an old-shape item and a `Reversible: no` one are
  refused, on the local road and on origin's item before a fresh run is queued; a bare `--send-only`, which reads no
  item, refuses a set until S11, as does `--send-only --branch` where no fresh run takes the answer. Where the doc is read, a skipper's typed `A + C` on a marked item is no longer refused as
  a no pick. One letter's line is unchanged. The charter suite's timeout case gives only its deliberately slow head
  the short deadline (`test_charter.sh`).

- The tick discovers completed build loops with no finish record and starts the lander's capped `done` road,
  including a transient held end and an unended loop whose run is gone; active or unread fleet activity, a live
  session of the build and a first landing the Mac never handed over (the landing switch off, a yolo or dnd branch)
  hold it, and a wait on what did not read keeps the launches gap open. The judge lives in `stalls_done.py` (stalls.py
  stays under wharf's 3000-line gate), and a build whose PR was merged or closed by hand, whose branch origin lacks or
  whose PR carries the owner's `hold` raises no stall (the road's `done_let_go`), never a dead card for landed work.

- `stalls.py`: a vendor run record that ends `pending` (`vendor-pending-retry`: CI gave no verdict within `--ci-wait` or
  a `gh` read was refused) reads as queued (`pending: queued again`), as a retry or `limit` stop does, and `run_ends`
  emits no digest row for requeued vendor attempts in `queued_runs` while the queue holds the branch; once its CI waits
  are spent and it parks, it raises and digests as before.

- `tests/main_check_cases.py`: count `shakedown` among `.github/workflows/check.yml`'s nightly steps (test-env S2).

- `digestlib.py`: a run whose review loop ended at its cap and whose fix round the queue holds (build-review park's
  `--next`, taken by the settle since wharf-runs' cap fix-round road) owes its next step to the queue, no decision
  hailed; dispatch's launch note for it, "a next step is queued", already reads to `stalls.py` as the queue's
  (logbook #1277).
- `stalls.py` / `stalls_tick.py` / `helmlib.py`: ended or gone run records whose branches already landed (`landed.py`'s
  content, proof-file or `pr merge` roads, or a merged pull request via `landed.py` or `helmlib`'s PR cache, including
  pre-curation local tips before the merge) are skipped rather than emitted, whatever their class (`S1`, `S2`, `S3`,
  `S5`, `S6`, unsure); a fault in that check reads as unlanded. Unclosed `S3` (`max lifetime`) records older than
  `helm/s3-max-age-h` / `STALLS_S3_MAX_AGE_H` (default `48` hours) are skipped with a logged reason (`skip` in
  `stalls.jsonl`, once per record), counted on the board apart from its old stalls (`stalls_aged`, "N S3 past 48h, not retried") (a run-end digest, inside its 24 h horizon, owes the owner the cut work only
  where `helm/s3-max-age-h` is shorter than that);
  an `S3` that ended on a closing line or with open asks is still raised past the cap, and live unlanded
  `max lifetime` records still retry.

- A run with no skipper that named its scope at the put (ships-default S3: the record's `ship_scope`, dispatch's
  `DISPATCH_SCOPE`) is heard by that scope's skipper on the yard: `bin/ask relay` resolves to the scope's skipper live
  here when the ship's lease is not read yet, and helm's stalls (`scoped_asks`) take an open ask its relay found no
  skipper for on typed-send's road at once, while the run still builds as well as at its end, with no 15-minute deaf
  wait (a landed branch's open row moves nothing): relayed to the scope's skipper live here, or
  noted in the yard's moved store, which starts the skipper there. One no skipper takes within 30 minutes of its first
  note is raised to the owner (R16: the yard road's `wait`); a mode-ask question stays the owner's card. `adoptlib.py`
  loads the ship id rule from wharf-runs' `shipid.py`, and adopts a job whose put named a net id under that id;
  a run's task written into an adopted ship goes to the step of the run's own branch (`helmlib.adopted_task`: `helm
  report`, `bin/ask relay`, the tick's report and dispatch's `--mode`), and a report, a relay's event, a digest, an
  answer or a mode that no
  step holds writes nothing there (`helmlib.adopted_known`): a branchless task would keep the ship from ending; a
  relay's reply names such a ship (`--plan`) only once a step holds the branch and a skipper took its lease from the
  yard (`ask`'s `reply_plan`), so the ship's lease never fences the skipper's answer; that answer still closes the
  ask in the ship, found by the run's asks row, whoever holds the lease by then. An ask the scope's live skipper holds
  waits R16's 30 minutes before it is raised, and one whose holder rotated goes to the scope's current skipper under a
  stall key of its own. An adopted ship's mode is a ceiling over a run's own (`helmlib.run_task_mode`: its fire, its
  environment, its record) and over a `helm mode --branch` entry (`fire_mode`), never a word that raises it, and never
  written back as the run's own word (`helmlib.own_mode`); the skipper's side and `ask answer`'s ask-mode refusal
  read it the same way, so an ask-mode run's question in a yolo ship stays the owner's. The
  tick reports no scope-marked run whose ship is not on its host, and the Stop hook and the ask guard read the put's
  scope as `bin/ask relay` does. The deaf rule's readers moved
  from `stalls.py` (at 3000 lines) to `bin/typedask.py`; `stalls` names each as before.
- Stuck ships, the landing review's fixes: a drop's ended runs speak on stderr, never in the tick's JSON, and wait
  for a pass with time; a stuck key whose repo no longer resolves waits alone, named in the tick, while the others go
  on; an architect action whose caps were reset survives a fresh PR row until it is done; the revision's hold reads
  the key's newest architect row, and keeps it through a fresh PR row whether or not its reset's receipt was
  journalled; receipts and tips are read from stdout alone; the gh-api road's 404 and 422 read by message; the
  revision's dispatch waits for the tool's whole time and is tried again when it never started; an unchanged PR head
  is retired evidence; a finished drop's card says dropped; a stuck episode's stop is judged by its source and time,
  never its rule text, so a drop's own stop opens no second issue; a dead limit road's raise keeps the road's reason;
  the board's stuck card stands only for this Mac's stop cards on the branch. A stuck episode's evidence is the commit
  its runs name (a PR row's head and the landing stop's tip alike), so a drop after a PR row opened the issue opens no
  second one; a key stuck before `stuck_at` takes its episode from its first stop, or the ladder's first sight, and
  the label road's cutoff never moves with the row; a merged PR resets a branch behind its head or gone after the
  merge; the revision brief quotes the source's fix-round section, so dispatch never reads it as its own.

- `helm adopt` and `bin/adoptlib.py` (ships-default S1, the yard's net): ask poll's wharf step on a scope's yard (the
  tick where that step did not run) adopts every build job of a queue it reads into a ship (a Course doc's steps into
  that doc's one ship, read from the put's line or, as the put reads it, the branch's brief), held by the yard under a
  lease of kind `adopted` that `skipperlib.needs()` and the sidecar count only once a run asks (the stale-sidecar clock
  from that ask), and sets every task's status from the queue as its ledger reads it and from `landed.py`'s proof on
  main (`launched`); a built task stays built, and never `failed`. `helm/adopt` is `off` by default; `dry` logs the
  yard's pass while a hand `helm adopt` still acts, `on` acts. A confidential scope's adopted ship carries a fixed topic
  and is on no shared board, page or Talk, and named in no line or JSON row of the pass (a scope flagged since its
  adoption too), and a guarded repo's a fixed topic; `branch_mode` reads no mode from an adopted ship but an owner's,
  as a ceiling over every plan naming the branch. A step whose job is cancelled, or whose branch is off origin unproved,
  leaves its ship, which ends without it until a new job reopens both; the pass resumes where a cut pass stopped and
  judges a jobless unproved branch at most hourly, and the net takes only the wharf step's time past wharf's 520 s,
  the tick running it when the step had too little (`PLAN_ADOPT_OWED`, which ask's poll hands on). A guarded list that
  does not read adopts nothing; a repo listed by a confidential scope or guarded since its adoption fences its ship;
  an adopted ship the net ended rolls off the board the day after.

- Architect revisions are published and read back at their exact tip before dispatch.
  Their reset identity is journalled before execution, so a lost receipt resumes without
  clearing counts twice. Escalations retain the actual stop time separately from retry age.

- Replacing a stuck episode counts its issue's closing comment toward the hourly
  notification cap. A later explicit reset releases a completed architect revision's
  suppression of the old stop, including DIRTY PRs on that head.

- Stuck-issue promotion waits for notification policy, hourly allowance and deadline room.
  Closed episodes preserve fresh failures; a later explicit reset retires an unfinished
  architect action. Drop keeps its issue and lander hold until queue and peer cancellation
  are confirmed.

- Stuck ships keep one escalation issue per cap episode. Only label events from the
  configured owner take `drop` (end runs and transfer the PR to an owner hold) or
  `architect` (reset caps and seed a design revision). Resets and merged heads close
  the episode; without a notification road the store still supplies a board card.

- Stall retries retain the builder coin's `neon-xhigh:10:…` word, including its two-digit coin.

- `tests/check.sh` schedules test_helm's old/new narratives as separate bounded workers in the `ships` shard
  and plain runs, keeping both within a one-worker cgroup quota (ci-solid S2 review).
- The backlog's issue-reference fixture constructs its synthetic citation through a variable so online TODO
  lint does not treat its key as a real logbook dependency (S17 review).
- stalls: a vendor run record that ends `limit` (account-drain S5: a usage limit after a turn, exit 1, no retry flag) reads
  as queued, as a retry does, where the queue holds its branch: no S1 card for a build the queue put back.
- backlog: under lighthouse/drain `on`, the slack starts are split by the steered odds the draw rolls (account-drain
  S5), never the owner's unsteered ones.

- `backlog_start.py` / `backlog_sources.py` / `backlog.py` (issue loop S10): the backlog's starter now takes
  `ops:takeable` logbook bugs under `helm/backlog-todo-starts` and every starter budget; `helm/backlog-arm` gains
  `bugs` (bugs only, steps and TODOs stay dry without spending bug budgets). Before seeding, the starter records the
  attempt by GitHub `node_id` in `backlog-started.json` (kept for good past 30 days and branch deletion), swaps
  `ops:auto` on before removing `ops:takeable` (restoring `ops:takeable` before deleting `ops:auto` if seed or
  dispatch fails), seeds topic `bl-bug-<n>-<slug>` with a bounded brief (`Task`, `Issue`, `Backlog`, `Tier: worker`,
  optional `Where`, `Done means`, `Not this`, and quoted body prose — never comments), and dispatches at `normal`
  priority, unpinned, under `--needs landings`. The landing review added: no bug starts while the desk's verdict log
  is unread, or into a public repo (`projects/oss/`, `wharf-runs/public-repos`, an unset list holding all); under
  `bugs` a takeable bug in ready is judged too; a dispatch refusal records `dispatch_refused` and redispatches the
  same seed a day on (only while its own seed alone reads it at sea, at most three times; an unanswered dispatch keeps
  `ops:auto`), and the at-sea read keeps what put each bug at sea (`sea_by`). keel's `brief_docs` skips the brief's quoted prose, and todo-md's lint exempts the blueprint copy.
- `tests/check.sh` runs in shards (suite-cap-split / `ci-solid` S2): `--list-shards` prints the partition and `--shard NAME`
  runs one group, `ask-old` and `ask-new` (test_ask's two name halves, `HELM_NAMES=old|new`, which ran one after the
  other), `ships` (test_helm) and `rest` (every other part), so check-linux runs `helm-<shard>` jobs on the bare share
  lane. The whole suite ran 22.7 min (median) on the fastest Linux runner and up to its 40-minute step on the slower
  ones. A plain run is every part, as before; a part no shard names fails the script's partition check. Side-by-side
  jobs are bounded to `min(8, cgroup CPU quota)` via `regatta`'s `hooks/cgroup.py` (R16; `HELM_CHECK_JOBS` overrides).
  `HELM_CHECK_JOBS` takes 1 to 9999 without a leading zero (`00` or a twenty-digit count left the side loop spinning),
  and a shard `shard_parts` does not know fails the partition check.
  The side pool counts only parts still running, pruned once seen ended, so a reused pid holds no slot.
- test_ask's two outbox-timeout cases (a row that times out while another repo's is retried; two timeouts stop the
  pass) sleep only in the stand-in dispatch's own git call, which still outlasts the row's 1-s limit: the stub slept
  5 s on every git call naming the repo, the pass's own included, 170 s and 324 s of each name half on a Linux run
  and a source of their failures under load. Every assertion is unchanged.

- The backlog's starter reads its pass's room from `drain plan --json` (account-drain S6, the backlog seam): under this
  host's `lighthouse/drain` mode `on`, each start that every arm the builder odds draw holds its share of 3 points of
  slack for is one more, so `helm/backlog-starts-pass` and `-queue-max` rise for that pass to 6 at most (an owner's 0
  stays 0; Sailing next and its sail offers fill to them through the doc's `lift`; the doc's limits stay the owner's),
  and a start past the owner's `starts-pass` is taken only while every arm its brief may draw holds its share of the
  slack; `advise` and `off` log the room in the pass's `drain` row and start nothing more. A slack start's record keeps
  its charge, and a later pass charges each backlog entry still queued past the owner's `queue-max` first, as the plan
  counts live runs only. A typed `helm backlog publish` between passes builds with the last pass's lift while it is
  under two hours old. Every guard is unchanged; a sounding stays Sextant's road.
- `stalls.py` (issue loop S13): `S3` (`max lifetime`) retries via `ACTIONS` (`"S3": "retry"`, carrying `owner` and `cut.limit` when present) so the tick retries lifetime ends and closes escalated S3 issues on proof as it closes `S1` run-gone issues; a run the cap cut after a closing line or with open asks is still raised, never retried.
- `main_check_cases.py` counts `nightly gmail-rig` in `check.yml`'s nightly step list (`comms` S5).

- The stall judge raises no queued-on-a-cooling-login card for an entry that only prefers its login (`--login-prefer`,
  account-drain S3): a preference walks on at fire time.

- Backlog keeps a duplicate bug Key's issue identity across scoped reads, including when another member is
  fenced. A label confirmed by the desk's read-back and later removed says removed even after a lost write
  reply; the README describes the Course exception for releasing an existing bug hold.

- `main_check_cases.py` counts `nightly comms` in `check.yml`'s nightly step list (`comms` S3).
- The Engine room shows a typed pin's diverged hold as needing branch reconciliation, as a held pin's (model-pin-why's
  finish review).
- Backlog bugs: every bug word is shown and none takes an askable word's slot; a hold on a bug keeps its release
  and `helm backlog hold` refuses a new one (the desk's); bug rows offer no Course answer; a duplicate Key re-keys
  every member by its issue; a scoped read lists an open scope's bugs; the desk's failures read as unread.
- Backlog bugs: takeable needs the `ops:takeable` label (an unarmed desk's verdict says "label not written"); the
  Course doc asks no word for a bug; the todo skill's `Issue: owner/name#N [key]` line marks work at sea and a
  bare `#N` no longer does; a bug with no known target is counted on the source's state, not as confidential.
- Backlog rejects malformed bug headers before legacy fallback, matches issue/PR labels and
  qualified GitHub references regardless of case, and honors explicit PR issue identities over number-only matching.
- Backlog source fencing matches GitHub repository slugs regardless of casing. Failed bugs
  stay under Needs your word even when earlier fix labels, briefs or pull requests remain.
- Backlog lists open logbook bugs with Size estimates, an issue link, the desk's verdict and what
  each waits on. Takeable bugs need no owner decision; Issue briefs and `ops:auto` fix pull
  requests mark existing work at sea. Source and target scopes are fenced before publication.
- `helm backlog start [--dry-run]`, the backlog's starter (backlog S4): an hourly pass on `weekly_host("backlog")` (`install.sh
  --schedule-backlog`; a landing's end there kickstarts it) runs the Course pass, then starts Sailing next's items whose
  sail stood past the grace or that the owner answered, each guard judged afresh and every budget read live: the start
  floor of every drawable arm (D4-A), each arm's room, the week envelope and project shares at the estimate of the last
  week's starts, the backlog's own queued entries, the pass's starts and TODO starts. A start is the seed road, normal
  and unpinned, the chain's last run. `helm/backlog-arm` stays off: the pass logs what it would start (the dry
  fortnight) to `backlog/passes.jsonl` with a queue sample, and starts nothing.
  The non-dry pass fetches any queued or running entry's missing branch into its remote-tracking ref (`origin/<branch>`);
  the preview, the board's own build, standalone Course commands and `--dry-run` fetch no git refs and read a ref-less
  branch as unread. `--dry-run`, a session's form, pulls, publishes, fetches and writes nothing.
  Once the Course repo is bound, the starter's bar rides into the Course pass's own build (`publish` takes it), so an
  item the starter could never start shows blocked on the page and its Sailing next slot goes to the item behind it.
  A bug (issue loop S9's) is barred until S10 builds its start road, so a takeable bug holds no slot; a human step
  stays the owner's word. A start is held where the repo's checkout is behind origin's main, or where the step reads
  `done` on origin's main or an unmerged `claude/*` ref (a curated landing carries no brief), each line judged by
  keel's own step parse (no grep dialect: Apple git's `-E` has no `\s`) and barred before rank so its slot goes to
  the next item; a refused seed gives its slot and budget back to the next item.
- The board's Reports view has a second segment, Day report: plumb's `report.json` for each of the last days
  (`bin/dayview.py`), with a day switch, tiles, Needs you, Your sessions, Dispatched by reason and Logbook, and the
  page's stable link. Only the fields `helm_render`'s `DAY_ALLOW` names reach the page; confidential scopes and
  guarded repos are counted, never named. A day that did not read, or was written under another fence or guarded
  list, says why. Only the Mac that renders usage-report writes the reports, so another Mac's board says unread.
  No push (issue loop S16, D3-C).
- `helm send` reaches a logins-fenced scope's yard on the shared node this Mac drives (`wharf-runs/node/name`,
  peer `<name>-agent`) by its guest's alias, `wharf-runs/node/agent-ssh` (never `node/ssh`, the Incus host's), when the
  core's `berth_shared_nodes` admits it for the scope and for every other confidential scope taking the repo; a
  hosts-fenced confidential scope naming that node is still refused (logins-fenced-yard).
- A TODO item is takeable once tidy's sort called it `auto` twice a day apart on its text as it stands (D2-B).
- The backlog skips council drafts, papers and rounds (a `council*` folder) and a bench's arms (`docs/plumb/bench-*/`):
  their steps repeat their entry doc's, and two once ranked ready.
- A `claude/<branch> landed` dependency with no local or origin ref asks origin (`ls-remote`): a branch origin still
  holds keeps its tip, and an unread origin holds, rather than reading landed under any merged PR of that head name.
- The board reads the starter's last pass (two hours, judged again when the registry or guards changed) instead of
  building the backlog in every 5-minute ask poll.
- An hourly Course pass whose rewrite equals the branch tip commits, pushes and deploys nothing while the page and
  origin show that tip; a Save the pull committed since is pushed if keel could not, then redeployed, uncommitted.
- A non-human step of `lines: 0` is estimated at its fixed cost, never $0.
- `helm backlog --dry-run` without `start` is refused.
- A start judges the arms dispatch would draw for its brief (the rotation window, the repo's scope, the brief's size, a
  confidential scope's Claude arms), so a vendor arm outside the rotation never holds a Claude start; odds of all 0
  read as Claude's, not unread. A claimed or waiting queue entry reads at sea. An item the starter could never start is
  blocked before the rank fills Sailing next, so it holds no slot.
- An arm's room is judged for the item's repo (`account limits --repo`): another tenant's login grants none.
- A land whose autofinish-run neither landed nor refused (a crash, a timeout) reads "Land not confirmed", never
  "Land refused": read the PR before pressing again. An unattended run neither starts nor replaces the board's
  server, whose drains would carry its marker into every land.
- `test_main_check` counts `tailscale-rig`'s nightly check step alongside the other suites (tailscale-rig S1).
- `ask poll` runs wharf's pass as its own step, `helm tick --wharf-only`, before the repos' scan, the tick and the
  lookout, with up to 10 minutes of the poll's budget, and the tick then makes no second wharf pass (`PLAN_NO_WHARF`).
  Inside the tick wharf's pass came after the stall judge and the passes that run to the tick's deadline, so on
  a busy yard (226 stalls, the judge about 5 minutes, escalations to the deadline) it began with under a minute of the
  tick's 600 s, and every session start the send road laid was refused "it needs 400s" at every tick since
  2026-11-30. wharf's own time check still refuses a start that could not end before the step's kill; a step that
  exits non-zero, prints no answer or is cut off by the poll leaves the tick its wharf pass, as before, and a
  malformed `ASK_WHARF_TIMEOUT` or `ASK_WHARF_CMD` costs the step, never the poll. The step keeps 520 s of the
  budget (`TICK_FLOOR`) for the scan, the tick and the jobs after it, and is skipped (the tick keeps its pass) where
  what is left past that holds no session start. After a step the scan stops 460 s before the poll's deadline (a
  repo it cuts is carried from the last poll), so a mirror's compaction never eats the tick's floor and its ping,
  and the tick stops 120 s short of it (`REST_RESERVE`), so the lookout, the board and the resume outbox still run.
  A step the studio brake skipped hands the tick no `PLAN_NO_WHARF`, so the tick reads the brake again; any other
  ended step is the poll's one wharf pass (a start it refused for time waits a poll), so `TICK_STARTS` holds per poll.
  A skipper's hail the scan's deadline defers rings no owner's banner and is hailed the next poll. A poll that starts a session can ping up to
  the step's time later than the last: deadman's default grace is 1200 s since (lighthouse).
- Reports count from the records the work leaves (report-truth, 2026-11-25): Decided reads every answer written into a
  doc in git on any branch, who and pick by keel's own shapes (cached per commit); Finished reads every step a Course doc
  stamps done; Spend reads plumb's usage CSVs by ship, else repo, a confidential row's cost kept unnamed, and this Mac's
  days past the newest CSV priced live every 15 minutes (a day neither holds says "counted once collected", never $0); another
  Mac that collects once a day leaves the windows from the day before its newest CSV "counted once collected". The header's
  today reads the same window where it is counted, else the ships' own costs as before. Before, Finished and Spend read 0 all week and Decided only the board's own picks.
  An answer is dated by the first commit on any ref that brought it in after the newest that took it out, so a letter
  given again after a reopen counts anew and a rebased branch's old author time dates nothing; an answer made before
  the window is remembered for 60 days, so its landing stays a copy once the branch is pruned; a stash is no ref, and a
  read git would not answer is never cached as "no answers". A doc's answer reads as auto on a positive mark only (another
  viewer's page Save, a builder's `— session <id>`), never on an agent trailer alone, under which
  sessions commit the owner's Saves. The same
  letter another source gave the item earlier in the week is git's copy however late the doc's commit lands, and a
  relay is named by the checkout that holds its cwd (`ask` logs the doc's checkout), so a skipper's or a subfolder's
  relay is no second decision beside git's copy.
- The nightly workflow contract covers the shared temporary Linux routing override; nightly suite names and
  the main-check reader's verdicts stay stable.
- The Engine room shows a parked ledger job (queue-no-eat S3) as it shows a relayed one: its park in fixed words, Cancel only, never claimed or aged into Needs a hand; the built-in `keep` need is no chip, and the not-shown count names done jobs.
- The backlog Course page carries every line helm did not write: a paragraph typed on GitHub under the
  header, Other items or Refused answers, an owner's own heading, and a D-item the owner added with its
  answer move to Open feedback, quoted, at the next rewrite rather than vanishing.
  Words typed inside helm's own D-item (between its rows, after its title) or after an Other items or
  Refused answers row carry too; a line feedback already quotes is never carried twice.
- A page comment on the Refused answers heading no longer keeps that heading from closing early
  feedback, and a refused Save's card is saved as soon as keel's pull has taken the Save off the pin,
  so a later failure in the same pass cannot lose it.
- Backlog S3's landing review: one 14-day D-number lease window on every Course road. A GitHub edit
  and a session `helm backlog hold|kill` on an expired lease are refused, as a page Save already was.
  Each word is judged at its own commit's time, an unparseable commit's hold included, so a hold typed
  while its lease was live stands when the next pass comes later; an expired lease has its own card.
  `helm backlog hold|kill` refuses a tip that does not parse and a D-item whose action a hand edit
  changed, and a dropped Save's no-pick answer box carries to Open feedback.
- The board's Open feedback box is folded at rest, one button per doc, and opens on a click or a draft: an open box on
  each of a night's docs grew the feed past G8's ceiling. A receipt that trims the sent words keeps the caret in place.
  `ask apply` compares a doc with HEAD's as a checkout writes it, so a CRLF checkout takes feedback, and `ask stored`
  prunes a dead store row from an interrupted apply's batches too, which the next apply would replay.
- The drain leaves a board feedback Save undrained, with no receipt, while a `/finish` is landing the worktree that
  holds the branch (its `finishing` marker): that landing read the intake at G4 and its `ExitWorktree` would remove it.
  `/finish` reads `keel landing` again at step 6, right after the marker, and applies feedback saved since G4. An adopt that
  rewrites a sibling's batch keeps its mtime, so the batch keeps its replay order.
- The drain's feedback append judges the `finishing` marker again under the intake lock, and keel's landing read
  of the branch's own intake takes that lock, so a Save whose drain began before `/finish` touched the marker is held
  or seen by step 6, never appended after it.
- `ask apply` keeps a feedback row it drops (its doc gone at HEAD or out of the worktree) whole in the git dir's
  `claude/feedback-dropped.jsonl` and names it, since the board cleared the box already; a batch it cannot read stays
  for the next apply instead of being removed with the read ones.
- `ask apply` rotates its batches as `pending-answers.batch-*`, so a store prune's `<file>.<pid>` leftover is never
  replayed as one, and takes this branch's feedback left in a sibling worktree that has since checked out another
  branch (the landing review, round 2). A journaled sibling row is taken too and its journal retired; a sibling that
  will not read or lock, or a batch cut mid-character, ends no apply; one row's error keeps that row, never the batch.
  A same-day line identical to one already in the doc no longer proves an interrupted write landed. The held road
  records the branch the drain resolved, never the tree's checkout at write time.
- A board feedback Save the drainer refuses for good (a branch gone from origin, guarded, an invalid key: the
  answers' final refusals, never a viewer's) leaves the feedback outbox, so no later Save resends it; its words leave the
  box with the rest of the submitted text once the outbox is empty, and the toast quotes them (board-doc-feedback's
  landing fix round, D1-A). Words typed since that Save stay, unsaved.
- Backlog S3's second landing review: a word typed in an unparseable commit takes that commit's time
  for its lease and its stored time, and a pass whose cursor was left on such a commit never credits
  the fixing commit with what it held. The Course pass adopts a diverged origin only when origin moved
  on from the tip it last confirmed there (`origin_tip` in the Course state), so a force-push that drops
  a hold is refused rather than read. A dropped Save's no-pick words carry beside different words on
  the tip, and helm's own Open feedback heading after an owner's early marker is no longer quoted.
  Its second round: an origin rewound past the confirmed tip never moves it back, so a replay pushed on
  the rewound tip is refused too; a kill left as it was in a later unparseable commit keeps its first
  time (its cooldown no longer restarts); and `helm backlog hold|kill` carries a box's words that pick no
  word to Open feedback before writing its own word there.
- A stall's re-dispatch of a step that never drew (no recorded arm, no reasoned pin) opens its own coin step
  (`DISPATCH_ARM_STEP=new`), so dispatch's draw never keeps the branch's earlier step's arm (model-pin-why's landing
  review). Cases in `test_helm.sh`.
- The tick drops a yard's moved row (`helm skipper --moved … --drop`) once that ask is no longer open on the run's
  host, answered in the typed session or its run gone; nothing dropped it then, so the row kept or started a scope
  skipper on the yard for the rest of its 45 minutes with no question to relay.
- The file road keeps hail's moved notice for a gone session (lookout-realtime S8): asklib's file backend with `keep`
  writes the line for the session's next prompt on this Mac whether its process lives or not, never a peer's queue,
  and marks it with the line's `kind`; `ask_guard.py prompt` prints `kind: moved` lines first under their own header
  (stop, read the seed branch and the doc's `Routed:` line on origin, write nothing more on this branch), the relays
  after them under theirs.
- `helm send --handoff` refuses a ship's step seed (a brief headed `# <sid> — step of ship <name>`), which it would
  have laid as a second ship of the same branch, and a made blueprint whose name main already holds; both exit 2,
  so dispatch runs the branch on today's road.
- A board land (helm-board-ux S5, D3-A): a ready PR's card on the local board has **Land** and **Hold**. Land opens a
  sheet naming `repo#pr @ head`, and your passkey (Touch ID) signs that PR at that head; the drain hands it to
  `autofinish-run --by board`, which verifies it and lands it through `pr merge --board`. A land from the room, or with no
  passkey assertion (the token road alone), is refused before anything runs. Hold labels the PR `hold`, from either road,
  and takes a tool's hold note out of its body, so the next `pr ready` leaves the owner's label on.
  The page now opens as `http://localhost:<port>` (a passkey's relying party is a domain, never an IP address; drafts and
  modes kept under the old `127.0.0.1` origin stay there, once). The server serves `/enrol`, which makes this browser's
  passkey and shows the `regatta/board-keys` word to commit in the overlay, and names the pinned keys' credential ids in
  the page. A page that cannot sign (VS Code's Simple Browser frames it, where WebAuthn is off) offers to open the board in
  the default browser at that card instead (`POST /browser`, the token's and the Origin's checks). Pull-request and held
  cards carry the PR's slug, number and head (`land_facts`). Land is offered only where a worktree of the PR's branch on this host
  stands at that head (where the drain lands from), and a land's or a hold's answer — landed, held, or refused with its
  why — shows on its card and as a toast. The server holds `[::1]` on its port as well as `127.0.0.1`, and serves nothing
  when another process holds it, so nothing else answers as `localhost`.
- `ask answer` refuses a skipper's take that leads with a listed letter (by keel's own lead: "Option B …", "Yes, B, but …",
  never the article "A cron job …") and still reads as no pick to keel ("A — <reason>", "B, but <condition>"), saying to
  send that letter alone; intake had reopened such an answer for the owner and held the doc's later landings
  (one-sandbox's D2, 2026-11-24); `as recommended` is offered only where keel's `pick_letter` names that letter. A
  letter-led take whose `--from` or `--source` holds a ':', or whose header runs past 80 characters, is refused for
  that, since keel reads no pick under such a header. The owner's own words, words with no
  letter, and an item with no listed options read here pass as before; on `--send-only`, or a doc on another branch,
  the take is judged by the letters A–H alone. A take that doubts, refuses, hedges or conditions its letter (keel's own
  stop words: "A — not sure", "B, unless …") or names another is told to leave the item for the owner, never advised a
  letter; "A" before a listed verb or joiner ("A is fine, because …", "A because …") is the letter, before any other
  word ("A series of jobs", "A GitHub Action") the article; a `Reversible: no` item gets its own refusal, no letter. The
  refusal offers `--pick <letter> "<why>"` too where that road takes the item, and an answer given with `--pick` is not
  judged here (keel reads its shape as the letter). The file queue's relay hint names `--pick` and the letter alone.
- `helm send <branch> --handoff` (typed-send): dispatch's typed road. A seed's claude/* branch with its topic's
  brief and no blueprint of its own gets a one-block one made from the brief (pickup's shape, its block the topic),
  committed with the send's rewrite; `--model` and `--effort` go on its block; laid with `--detach`, the listener is
  offered, laid as unattended (a dispatch is no merge yes). Refused before anything is laid (exit 2, so dispatch keeps
  its own road) for a branch with no brief, one holding work past it (wharf's past_seed rule, which the yard's start
  applies), a blueprint of more than one block or none of the branch's topic, or `--plan`/`--text`; exit 6 for a
  branch sent already and any stop once its commit may be on origin (dispatch then stops too).
  A push refused under `--handoff` exits 6 too when origin gained a Send commit (its `Sent-By:` trailer) since the
  push's base, so a concurrent send from a host on another date is caught as well. The send builds on the origin tip it
  judged, never the tracking ref as it reads later, so a send fetched or pushed here meanwhile is caught too.
  A seed made beside another branch counts its blueprint from the source's tip, so the source's own is not taken for it.
- Every peer load (keel, branches, harness, launcherlib, landed, usage-report, ask, dispatch-rc) goes through the core's `common.load_source`, reached by helmlib's `_common()` where `peer()` already found the path; helm_render's load of ask beside it and the `ask_guard` hook, which loads helmlib itself, use the checked `_load_source` copy. Python 3.15 removed load_module (code-quality S4).
- ask-resume-road S4 (`docs/ask-resume-road-2026-11-06.md`): `cmd_relay`'s `reply_flags` drops `--mode` and keeps
  `--needs` alone for one release (for the absent case's fallback), `git_road` drops the `Ask-Resume` trailer and
  `scan_repo` drops the `resumes` read (`RESUME_TRAILER`, `RESUME_FLAGS_RE`, `resume_flags_of` removed); `poll_hail`
  calls `hail --json` and acts on the verdict table (`delivered` and `--when idle` `subs` subscriptions hailed with no
  banner; other `queued` roads and `held` recorded with the banner; exit 2 `refused` recorded for good with the banner;
  exit 3 `unreachable` or timeout retried across polls for up to `RESUME_OUTBOX_DAYS`, 3 days, in
  `cache_dir()/hail-retries.json`, deferring the banner until delivery, non-waking/refused verdict, skipper exit or
  expiry), and its text fallback cuts the prose first past hail's 400-character limit so `--branch` and `--repo` stay
  whole. `README.md`'s `bin/ask` row updated; `TODO.md` `[ask-outbox]` and `[resume-from-record]` closed naming the
  design doc.
- `tests/test_ask.sh`: the `ask-resume-road` S3 record-fallback case expects an unreasoned recorded model not to be
  carried, paired with a sibling case where `model_why` preserves the recorded model beside `--needs`
  (model-pin-why fix round 3, 2026-11-27).

- ask-resume-road S3: `ask answer`'s `resume()` hands an open repo's answer to `dispatch B --repo T --resume-entry --answer <json>`
  and a guarded or confidential repo's (`helmlib.guarded()`, `guard_unread()` or `common.fenced_scopes()`) to the worktree's
  pending rows (`add_pending(..., unattended=unattended_caller())`) and `dispatch B --repo T --resume-entry --on here`,
  after checking the item on `origin/<branch>` inside `resume()`'s single 100 s deadline (a 45 s origin-fetch cap subtracted
  from dispatch's remaining budget); exit 7 rings the banner naming why and whether the answer waits in the store for the
  branch's next run, while any exit other than 0 and 7 (or a timeout) is kept in `cache_dir()/resume-outbox.jsonl` with the
  caller's `origin`, `session`, `guarded` and `unattended` and retried as that caller by `poll_resume` at the end of `ask poll`
  on every host (3-day TTL, skipping a repo's remaining rows after one timeout and stopping the pass after two). `--mode` is
  accepted and ignored with a line, `--needs` is passed through to `--resume-entry` for one release, and `resume_extra`,
  `resumed_rows`, `record_resumed`, `RESUME_NOTE`, `GUARDED_NOTE`, `NOTE_MAX` and any `resumed.jsonl` in the cache are removed.
- helm's broad-and-silent handlers outside the ask relay are triaged (code-quality S11): `charterlib`'s PR cache
  read, `helmlib.host()` and the board's time zone name their types; the peer calls (keel, the adapters, the core,
  the sheep gate) and helm's own plan and doc reads carry a `cq: broad-silent` boundary reason. `ask`, `asklib.py` and `talk_nudge.py` are held (D3-A).
- One `trim` card in the owner's column carries trim's standing advice (plumb's `trim advise --standing --json`, a
  confidential scope's never), the first open repo's line and a count of the other open repos (a guarded repo never
  makes the card nor hides an open one's line); no card on a night with no line (overhead-roi S9).
- The lander tick raises every DIRTY ready PR `pr stuck` lists that no road takes, a worktree here or not, past 60
  minutes (a stale worktree after another host launched the PR reached no card), bar a stop outside S1's refinish
  predicate and a branch the same pass's own stalls drive or hold (stalls' `launch_held`, new in `judge()`'s answer);
  such a row counts its wait on its own run id, `pr:<head>:dirty` (a raise already made at that head stays raised while
  its issue is open, the line marked `carried`; its real start rides on the line as `dirty_since`), and a row `pr stuck` reads `unknown` leaves its repo
  unread for the pass, so a raised row's issue never closes while origin/main waits for its fetch (stuck-ships S3's
  landing review). A stop judge_launches leaves to a yard of its scope, or leaves for a registry that does not read, is
  held, so its DIRTY row gets no second card here; and a branch held only by a queue that did not read leaves its repo
  unread for the pass, so a raised row's issue is not closed and reopened around the outage.
- `ask apply` drops an answer row whose doc will not take it (keel's Stop) with a line, rather than ending every later
  apply on it. An interrupted feedback write that HEAD holds beside other edits of its doc settles without a second
  append; one whose doc a later commit left out resumes on the new HEAD.
- Held feedback is dated by its Save, not by the day a later run applies it; a feedback row whose doc resolves
  outside the worktree (a linked folder) is dropped with a line rather than held for good.
- Feedback writes journal their exact original and proposed documents before changing the worktree. Interrupted
  writes resume only against the matching branch, HEAD and index; subsequent edits remain untouched and pending.
  Board feedback replay checks complete branch history, including renamed documents, and waits on unread history.
- The Engine room's model and login pills sit beside an unconstrained entry's `any host` rather than replacing it
  (model-pin-why's build review, 2026-11-27).
- Stall records retain `model_why`, so the complete record-to-retry path preserves a reasoned model pin
  (model-pin-why review, 2026-11-26).
- Stall redispatches preserve a reasoned model pin or matching drawn arm; an unreasoned recorded default lets
  the brief choose again (model-pin-why, 2026-11-25). Engine room queue rows show model/login reasons as escaped
  tooltips and name a diverged copy's reconciliation hold without offering a kick or raise.
- ask-resume-road S7: `ask stored --repo R --branch B --worktree WT [--write | --end] [--entry ID]` reads the answer store
  (dispatch-queue `answers get`) at a fire, drops each row origin's branch answers (the item closed, the row's line already
  its Answer, or a non-owner row on an item a no-pick holds), and prints how many rows would apply in the worktree;
  `--write` writes them as pending rows and marks them taken, `--end` files one logbook notice per taken row nothing
  applied. `ask pend --worktree WT --answer JSON` writes a no-home host's answer as pending rows, checked as the store
  checks them and stamped `unattended` for an unattended caller. `ask apply` drops a stamped row on a held no-pick item
  (never ranking it as the owner's word) and a row whose line the item's Answer already holds.
- Engine room queue rows render `wip_hold` (`held: <repo> has N open PRs (limit 15)`) in wait tone and
  `stalls.limit_wait` treats fire-time WIP hand-backs as a wait rather than `queue-stuck` (`helm_render.py`,
  `engine_adapter.js`, `stalls.py`, 2026-11-25).
- `ask relay` refuses an unfinished choice scaffold before sending or recording an ask, with keel's hand-over
  refusal naming the blank lines; dry runs refuse too (ad-hoc-decisions S2, 2026-11-26).
- `ask apply --answer`, a heard ANSWER line, `ask pend`, `ask stored` (its count and `--write`), apply's turn for a row
  stamped unattended, and owner intake judge a no-pick hold by git (`git_held`, keel's `nopick_holds`): a box a builder
  emptied under the hold no longer reads as open, so an unattended run's owner-named line is dropped there and an
  owner's answer from another checkout goes by owner intake, committed before dispatch. A history that will not read
  counts as held for now for an unattended caller or a row stamped for one, never a drop for good: the stored row stays
  in the store, `ask pend` refuses for now, a heard line on an empty box is kept stamped, apply keeps the row and an unattended
  `apply --answer` fails loudly. An attended caller reads the box, as before, and an owner's `--branch` answer refuses
  where the branch's doc or its history does not read rather than queue a run that would refuse it; where origin's
  branch could not be fetched and no local copy shows the hold it is kept in the resume outbox, and `ask poll` judges the hold from origin before it queues the run, never committing owner intake itself, and a row origin holds is dropped and kept nowhere (no pending row where the doc is); the poll's fetch runs in its own process group, killed whole at its timeout;
  the guarded road falls back to the box where only the history does not read (ad-hoc-decisions S3, 2026-11-26).
- Pasted D-items in feedback above Other items keep the block's first marker, so both early
  and later owner feedback survive a rewrite and Session word inserts above the early block.
  A marker typed between D-items ends at the next D-item helm wrote, one typed under Other items
  at Refused answers (render's, above a card), and the next marker reopens it; a pasted title on
  an empty D-list or in trailing feedback moves nothing. A hold, a kill and the first publish's
  page-identity rewrite keep the Course doc's final newline.
- The backlog Course's finish review (2026-11-27): an answer typed in a commit whose doc does not parse keeps that
  commit as its author, so an owner's fixing edit never vouches for an agent's approve (a box whose title the broken
  doc shared is refused, to be retyped); an unparseable commit's boxes read as a parsed one's ("as recommended"
  included); words in a box that picked no word carry to Open feedback even when the item leaves the page or the
  previous page does not parse; `helm backlog kill` of an item off the page judges its hold from the state, not a
  stale release lease; and keel lists one Course row per page across linked worktrees.
- The backlog Course no longer drops the owner's words in four corners (backlog S3's build review, 2026-11-27):
  feedback typed in the page's header carries up to the next line helm wrote there; the words in an answer box
  that picked no word carry, quoted, into Open feedback as the box empties; a hold or kill typed in a GitHub edit
  that left the doc unparseable is taken (narrowing words only, read box by box under each unique title); and a
  `helm backlog hold|kill` whose push timed out after origin took it reports the word written. A Course branch
  this clone lost (a first pass refused before its first commit, its branch at main's tip, archived as merged) is
  made again from origin's copy, else at the cursor, instead of refusing every later pass.
- The ask poll and the board leave `docs/backlog/` out: the Course doc's D-items reach the owner
  through its memo card, under the weekly allowance, never as one ask each.
- A pass whose cursor sits on an unparseable Course commit reads answers against the newest one
  that parses, so the owner's fix is not credited with every answer already there; a push git
  gave up on whose ref origin holds counts as pushed, never rewinds the leases.

- The backlog Course keeps feedback typed above Other items, ends it before generated rows and
  resumes carrying notes and later feedback. Session word sections insert above that earlier
  marker, so a rewrite preserves the owner's words without quoting helm's rows as theirs.

- The backlog Course pass fast-forwards its branch from origin first and pushes each commit before
  its page shows it; a refused push rewinds the branch and cursor, so an owner's GitHub edit made
  during a pass is read by the next one instead of jamming the branch. A first publish keel could
  not start (no page key or CLI, a never-mirrored repo) is refused before it marks a page pending
  (backlog S3's landing fix round, D1-A and D2-A).

- A malformed skipper wake dial suppresses status reports while ended-session and fenced-ship
  charter cleanup continues. Unreadable live overrides refuse the dial instead of restoring a
  periodic base value; permission and UTF-8 failures have regression coverage.
- `helm/skipper-wake` joins the overhead limits: `on-change` (the existing default), `5min` or `off`.
  The charter pass and Talk listener read it through the live layer; questions and answers remain active.
  Held REPORTs and replayed script statuses are acknowledged by their confirmed Talk ids, so the next
  listen waits for new traffic. A virtual day covers quiet waits and real wakes for every value.
  `5min` counts from the sending pass's start with 120 s of slack, so a pass that starts up to 120 s earlier
  in its poll or a clock stepped back never skips a status, and a status queued in hail counts from its delivery
  only when that delivery came more than five minutes after the send; an empty
  dial file reads as `on-change`; the charter hint names the dial's cadence. A status `off` holds back is
  remembered by its Talk id, and one handed back again counts as a replay and pauses, so a listener never spins.
- Decide's trade-offs fold has regression coverage for unread or older peers, malformed tables and cell cap
  boundaries; a failed fold preserves the decision, and an edit beyond the visible cap still moves its hash
  (helm-tradeoffs fix review, 2026-11-25).
- `skipperlib.py` strips any inherited `CLAUDE_CODE_OAUTH_TOKEN` before applying a picked login's env, carries a token
  row's `CLAUDE_CODE_OAUTH_TOKEN` into `skipper-run` (`row_env`: read from the file account's JSON names, `token_file`),
  and omits `--remote-control` when starting a skipper on an inference-only setup-token login; that skipper's brief
  names its Talk page alone as its door.
- stalls: an S2 start of the next step (a `--next` the cap refused) sets DISPATCH_ARM_STEP=new, so its draw is the new
  step's own and never keeps the step before's arm; the tick's own DISPATCH_ARM_STEP never reaches a re-dispatch
  (coin-fixes-2).
- Decide folds a D-item's trade-offs table into its options, each row's Gets, Costs or risks and Outcome when inside
  its option's button, as keel's Course page does (`doc_decisions`' new `tradeoffs` field, doc text under K6); the
  question's context line no longer flattens the table into raw pipes (helm-tradeoffs, 2026-11-24).
- Pending document feedback commits only the clean document, preserving unrelated staged work and the original
  index on failure. Existing document edits retain intake, so an agent's Answer cannot become the owner's through
  a feedback commit. Applies recover interrupted batches under a consumer lock and preserve arrivals and retries.
- Board feedback held by a live worktree enters `ask apply` intake, with event deduplication and commit-failure
  recovery. Landing waits for intake to be consumed. Further Saves send only added feedback and preserve each
  outstanding event across delayed receipts. Typing in feedback no longer charges the ringed decision's metrics.
- Decide gives each document one Open feedback box, saved with its answers or on its own. The action drainer
  appends it through keel's Course merge with owner/date attribution and creates the section when absent;
  viewer checks, guarded-repo checks, branch commits and event deduplication follow the answer road. Feedback
  enters pending intake while a live session holds the worktree, and commits through `ask apply` before landing.
- Ships counts a Course doc's plan as a ship (doc-ships, 2026-11-24): a doc on an unguarded checkout whose Keel Status is
  `building` or `blocked` and whose plan has a step not done is a ladder row, its steps the bars (`after:` as their
  dependencies, superseded steps dropped), its page linking the doc in place of the mode switch. Read-only; nothing is
  read when the guard list or the registry cannot be trusted, and backlog's fence judges each doc, so a confidential
  folder inside an open repo, or a link into one, stays home; a doc a plan.json ship names (by repo and path, a
  worktree's copy, a rolled-off ship's, a guarded step's) stays that ship's. A scope's word in a doc ship's text is
  scrubbed as the Backlog scrubs it, and two docs titled alike carry their stems. Fleet draws no lane for a doc ship (no
  card rides one); the extension opens a doc ship's doc on GitHub, as `helm open` serves plan.json ships only. The board said 0 ships
  while builds dispatched from docs, which write no plan.json. Doc steps carry no times, so their ETAs are rough.
- `ask`'s `issue_open(mention=False)` is the quiet bug writer (the issue loop's S2): every `@name` and `@org/team` in the
  title and body broken with a zero-width space, an operation's marker (`op=`) in the body, any marker the caller's text quotes broken, the read after a lost reply
  (`issue_by_op`, every page) before anything is said, so a create that reached GitHub is never made twice, and a
  destination other than the logbook (`repo=`, a scope's own). Beside it `issue_comment` (post, or grow one comment),
  `issue_pages`, and the outbox (`bug_outbox`, `outbox_put|entries|done`), which the poll drains through wharf's
  `todo-md drain` when an entry waits; `tests/test_bug_writer.py` on `tests/gh_bug_stub.py`, a `gh api` stand-in that
  checks its arguments.
- `ask answer` refuses an owner's source route from an unattended caller before reading the doc or trying
  delivery, including dry runs, send-only replies and branch resumes. The guard and mode-ask's own check
  share the core's three-marker rule; attended chat answers still commit as the owner's own.
  The fallback handles missing imports and helpers explicitly; unrelated core errors propagate.
- stalls_tick's `ARM_WORD` reads wharf-runs' tenth builder arm, `opus-xhigh`, and its coin 9, as buildercoin's
  grammar does.
- The tick roads a stop that recorded its wait (`autofinish-run lander wait`, never-block S2) by the lander's
  `unblocked` road: judge_launches tags it where this Mac's store holds a wait that is the stop's own (its session),
  any gate bar a login stop's, G11 and main-red (main's red is the `main-red` road's card), a G4 stop included in
  place of the stand road; STUCK_RC sets the key stuck.
- asklib's `ask_answered` takes `unread`, what a read that could not be made returns (False by default, as
  before): the unblocked road passes None, so a failed fetch or read is a wait the tick cards, never "not answered".
- The board's S6 (`helm-board-ux` S6): **Skippers** (`?view=skippers`, `G` `K`) draws each active or won't-start skipper
  as a watch card across two balanced columns, troubled first, with its lease ring, context and age meters, ship
  coordinates, open asks inline on keel's decision component (Save and `⌘⏎`), recent updates and stream sheet, a
  400-character Hail pointer (`Stop` and `Hand over` drawn disabled until a verified author road), fenced for K6 and
  confidential scopes; **Reports** (`?view=reports`, `G` `R`, `←`/`→` and `[`/`]`) draws 7 days of 07:00-to-07:00
  windows in `board_tz()` with a 7-day bar strip, four summary tiles (`$e`), quiet-day banner, and Landed, Finished,
  Decided and Spend lists; **Later** (`G` `L`, `S` then `1`/`2`/`3` wake choices, `Bring back`) holds snoozed and done
  cards with their wake times; **VS Code** runs `code -n -g <path>:<line>` from the local server's signed `POST /action`
  (`kind: "open"`, resolved from `state.json`) and links `vscode://file/` off-server from a browser-local root. Also
  closes S4's two carry-overs: `open_page`'s early return starts the room listener, and a card whose doc no rendering
  host read keeps its `k<15>` digest for snooze while refusing answers as `no item hash` rather than `changed`.
- `ask answer --pick <letter> ["<why>"]`: a skipper's own take on a `Reversible: yes` item writes
  `Relayed from <who> (<source>, <date>): B — session <id>`, which keel reads as B, so intake no longer reopens
  it for the owner and the landing no longer stops on it (relay-letter, 2026-11-24: three such items on one branch,
  each a skipper's letter followed by its reasons, read as no listed option picked). The reason goes to the ask log,
  never the box: words the owner adds on the same line then read as theirs, not as the skipper's (landing review). The ASK line's reply and the
  skipper's prompt, the re-hail and the git road's hail name the flag where a skipper may take a pick (an item with
  options, a `➤ Recommended:` line and `Reversible: yes`, as far as each reads the item: `reply_hint`); the listener
  reads the old `"<text>"` reply too. Where the
  doc is read, `--pick` is refused with one of the owner's routes, on any other item, for a letter the item does not
  list, and with a `:` in `--from` or `--source` (keel would read no relay). A non-owner answer to a `Reversible: no`
  item is the owner's alone: refused here, on the branch's git and, with `--send-only`, on the relay's own record,
  dropped by `apply`, and an unattended session's owner route is refused too where the doc or the branch is read (it
  carries no yes; the owner answers on the page or GitHub). The owner's relayed words
  keep their lines.
- stalls_tick's `ARM_WORD` reads wharf-runs' ninth builder arm, `hydrogen-xhigh`, and its coin 8, as buildercoin's
  grammar does.
- The Course pass rewinds a push that stalls, and a hold/kill whose push is refused; restores the
  leases a refused pass chose; takes origin's branch over a keel Save commit it already read; holds
  a sail whose answer picks no word; restarts a sail's grace when it left the page; rewrites an
  unparseable tip; keeps the owner's notes and Open feedback; refuses a kill on a held item. keel's
  Save recovery keeps a Routed page's space (the fix round's build review). A held item's release
  D-item sits outside the page cap, so a full page never strands a hold; the carried feedback keeps
  the owner's own headings, and a note ends at a whole line render writes in its section, and Open feedback opens where keel reads it (review rounds 2 to 4).

- A held backlog item stays on the Course page as a `release` D-item; an owner's release lifts the
  hold, so a forged hold costs one answer. One unparseable Course commit is skipped with a refusal
  line instead of stopping every later read (backlog S3's landing review).

- Course Saves validate their original page's action, options and answer meaning before intake.
  Explicit owner confirmations retain per-item provenance, including unchanged answers; final
  decision rows recalculate their visibility after holds and approvals (backlog S3's third fix round).

- The backlog Course takes each Save into a separate commit, preserving earlier narrowing words
  and each viewer's attribution. Retained leases accept late hold/kill Saves from their original
  page version. Recommendation answers follow the committed letter; Course state and publication
  output pass through the final public scrub (backlog S3's second confirmed-findings round).

- Backlog Course fixes preserve answer provenance across title edits, accept Course handle URLs,
  synchronize CLI words with origin, and remove held/killed items before selecting sailing work.
  Page identity persists in state and `Routed:` metadata; unresolved pages hold rewrites. Branch-only
  memo cards link to the published page (backlog S3's confirmed findings).

- `helm backlog publish` maintains the rolling Course doc on its own branch without a worktree,
  pulling Saves before each rewrite and publishing through keel. D-numbers stay tied to item keys;
  sail, approve and raise require an owner commit, while hold and kill only narrow. The preview
  reads these words, the live grace and weekly allowance; attended `hold` and `kill` write the same
  ledger. No work starts here (backlog S3).

- `ask`'s `hand_over_own_lock` and `take_back_own_lock` use the core's `hand_over_lock` and `take_back_lock`, the rule
  dispatch now applies on its every put (seed-lock-handover, 2026-11-22).
- stalls: a landing cut at dispatch's lifetime cap while still at work (autofinish-run's `Cut at its lifetime cap while
  still at work`) is S4, as a network or limit stop is: `NET_RE` gains it, character for character autofinish-run's
  `S4_RE`, its curated `end_tip` counts as its own tip and its live waiter or queued re-put holds the card, as a limit
  stop's do; a cut whose head origin lacks is the owner's S5 (`--by chain` would push a half-done head, or
  meet "neither holds the other"), and so is a cut with a git operation mid-way; a cut whose check the cap cut
  still runs (its pid read as that check, as dispatch-rc reads one) gets no card for dispatch-rc's check grace and
  read time, then is the owner's, and a cut another host ran waits as long before its S4 (the tick's relaunch gate, `lander_tick.gate_open`,
  takes either switch for it; its `CHAIN_CAP_RE` reads a cut's spent relaunch, so that key goes stuck as an API-error
  end's does, and a `ps` that does not answer holds a cut as a running check). The
  S4 card and title name the lifetime cap (finish-turn-end).
- stalls: a run that ended on a sign-out and was not put back (its one re-put spent, a pinned login, no mark) is S5's
  sign-in card naming the login, never S1's API-error retry, which would meet the same login (signout-midrun-edges d).
- The main-check reader no longer reads a nightly step skipped before a step that ran in the same job as cut: a
  cut skips only what follows it. A weekday night with the Linux share on runs only `nightly macos-share` on the
  Mac and the Linux list in check.yml's `nightly-linux` jobs (`nightly <id>` each), so the Mac part's per-suite
  steps are skipped by their `if:` and run nowhere else that night (mac-light, 2026-11-22).
- `ask listen` survives a failed listen: it retries with a growing pause (5 s to 2 min) and ends after
  `LISTEN_FAILS` (8) failures in a row, or at once with no Talk CLI or a refused key. It answers the messages it
  drops as replays (`spacesheep talk reply "memo: …" --to <id>`, in a body that wakes nobody, once per id), and a
  message handed back whose Talk id the session already took is a replay of any kind, so the link stops handing
  back the backlog a listener never answered.
- The board's theme button walks keel's light → dark → night cycle (theme.js's `KTHEME`), shows the stars where a press
  goes to night, and carries night into a framed doc.

- `eligible_rows`, the skipper's last-resort login list, skips a row whose last per-login probe reached no
  first turn (`account limits`' `probe`, orca-launcher S6): the skipper would hang at that login's start.

- `ask`'s resume of an answer nothing listens for dispatches with no builder coin (`DISPATCH_ARM=-`) while wharf-runs'
  `build-review stands` says a Redesign? question or a Cap park item stands on the branch (build-cap-park D1-A): a coin
  could draw a vendor arm that run-vendor's pre-flight declines, and under draw-override `none` the queue re-queued that
  draw hourly, so the answer was never carried out. Any answer but `stands`' exit 3 is no coin; no build-review here,
  the draw as before, and a dry run names the read without making it (its round-ref sync is a write). A guarded
  refusal's hint carries `DISPATCH_ARM` beside the ship's variables.
- The board's card for a run re-put after a sign-out says its login was signed out and the next run draws another.
- The README's issue road names the owner-override notice (label `override`), filed through `ask`'s `issue_open` by the core's `override_notice`.
- The stall tick no longer raises a run to its owner while its retry still waits in dispatch's queue: every
  unsettled retry (queued at once, put back when it fired, a peer's one-shot) waits uncounted while the queue holds
  the branch, for at most six hours after its put, and counts as before when the queue does not read. A retry
  carries the stopped run's priority (force as high), retried once at normal where a queued finish of the branch
  makes dispatch refuse the flag; a retry whose run started later than its backoff backs off from that start; the
  tick reuses the judge's queue read. The digest names
  an API-error or usage-limit end in whole words.
- `ask`'s `issue_open` takes `mention=False`: a bug filed with no `helm/mention`, as the issue road's rule asks
  (lighthouse's dropped overflow runners, runner-overflow).
- `ask answer`, resuming a run with the doc in a checkout here, marks the caller's own checkpoint lock on that
  worktree handed over before the put (undone when the put is refused), so the fresh run is not refused its writes,
  and tells the caller to leave the worktree.
- Framework overhead S4 build-review fixes: `ship_sig` hashes only what the report says (an escalated or reworded
  question no longer sends an identical report); a mailbox charter's lapse reads the newest run of failed hails
  (gaps of at most `FAIL_GAP`, 45 minutes: the tick runs mid-poll, so two passes sit up to two `ask poll` budgets plus its interval apart), so silence between a stray failure and a new one is no span, and hail's
  own `error` verdicts (killed, no record) never count toward it; a replacement PR holds while the branch builds on
  its pushed head (`_pr_at_tip`).
  The charter hint says this host's `ask poll` renews a quiet charter only while that poll ran within
  `CHARTER_LAPSE` (its stamp `charter-poll-ran.json` beside `STALLS_LOG`); otherwise it tells the session to renew itself.
- `ask listen` no longer ends on replays alone (listen-replay-wake): `--replays` defaults to none, so a quiet
  link of old REPORTs keeps the listener up (its pause still a minute at most) where the old 30 ended it after about
  27 minutes and woke the skipper to re-arm it. `--replays N` still bounds it; a failed Talk CLI and a link stopped
  past `--max` still end it. The Stop check's `ask listen --session <id>` names no `--replays`, so it takes this default.
  A REPORT dropped for another reason (not JSON, not an object, a plan not on this Mac), which looped unsaid once
  replays stopped ending the listener, now wakes it once (a plan not on this Mac once a plan, whatever its
  reports say), kept in the heard record first; heard again it is said
  once a run and wakes nobody, and where the record cannot be written it is said, never woken on; each such line
  quotes the dropped line, labelled as data. A bare `ask listen` in a session runs with its own `--session`, so the
  Stop check's probe finds it between Talk calls too, rather than nagging a second listener into being.
  With no end on replays, a session's listener ends quietly at its next body once its session's `claude` has (a
  signal the sandbox refuses reads as alive), before it judges that body, so an orphan keeps no line as heard and
  stops matching the Stop check's probe.
- Framework overhead S4 review fixes: a cached replacement PR supersedes a retained task or digest PR when its
  head matches the current local branch tip. Host-side charter renewal uses the harness's configured fleet
  identity, bounds each yard independently within the poll deadline, and remembers attempt order in
  `charter-renew-tried.json` beside the local charter records so a stalled yard cannot starve the rest.
- Framework overhead S4 review fixes: the ordinary host's `ask poll` renews non-mailbox charters while the
  local harness lists their sessions live, independently of report delivery and without a model wake. Quiet
  socket, codex, orca, file and road-less charters keep subsequent change reports and questions; ended or
  unread sessions do not renew. Expired queued reports are retried unchanged, without counting TTL expiry
  toward a charter's lapse (`test_charter.sh --overhead-fixes`).
- Framework overhead S4 (docs/framework-overhead-2026-11-12.md D2-B), `bin/charterlib.py` and `libexec/helm`:
  `report_pass` hails a charterer (`hail --kind report --when idle`) only when its report changed since the last one
  sent — a ship's block state, lease, PR, check, or open question moved — remembering each ship's clock-free
  fingerprint (`ship_sig`) across ticks in `charter-reports.json` beside `STALLS_LOG` (cleared for a ship on a new
  `--join` or `--leave`); a mailbox charter's `CHARTER_LAPSE` is judged from the last report sent so a quiet charter
  does not lapse by silence, while failed hail attempts since then still lapse it once they span `CHARTER_LAPSE`
  (2026-11-16).
- google-models S3: stalls_tick's `ARM_WORD` reads the builder coin's eight arms (`neon-high`, `hydrogen-high`
  appended, coin `[0-7]`), as buildercoin's grammar does.
- `stalls` reads any laptop in `regatta/laptops` that does not answer as asleep, not only this Mac's laptop
  (docs/two-laptops-2026-11-19.md).
- `helm board --scope NAME` (`bin/scope_doc.py`, scope console S1) writes a confidential scope's own document, from inside
  that scope only: its cards whole, from the shared pass's own card list (a ship's from its copy before `public()`; a
  session, run, stall or ship task judged by its folder, bar the relative-key and peer-path cases D5 moved to S2), each guarded one with `shared_key` (the shared page's placeholder key, by
  `helm_render.guarded_digests`, the strip's own rule), its ships' asks grouped under their docs, titled by path; a card's host and costs
  (list and effective) as fields of their own; three files and a key, mode 0600, in `console/` of the anchor's git common
  dir. It refuses (exit 3) a torn registry, an open or unknown scope, a folder outside the scope or in two, a host without
  the anchor's own clone, and an anchor another confidential scope takes; a card two confidential scopes take is in
  neither document, counted. The shared pass and its four deployed files are unchanged (`tests/test_scope_doc.sh`).

- The Engine room's queue line says how many entries are queued on one host alone, in a confidential scope's local
  folder (lighthouse's `local_only`, scope-queue), naming none; `dispatch --queue` on that host names the scope and why.
- `stalls`'s tick relaunches a landing on a tight week (the owner, 2026-11-17: no budget guard on autofinish): the week
  stops a build's redispatch only; until then only a usage-limit S4's relaunch passed it. No login with room still
  refuses either. `week_refusal(repo, finish)` drops its `limit` argument.

- Talk nudges and Session-tab waiters honor valid `sheep.publish: all` policies and fail closed on
  unread policy. The board and backlog retain their confidential fence.

- `stalls` skips a vendor build's merge run (a record with `merge_for`, run-vendor's `merge_run`): its launcher
  judges it, and it is never the later record that hides the build it served (merge-hold-heal).
- `stalls`'s `judge_runs` cards a live run as an `S6` stall at once (`TOOL_USE_STALL`, 35 min, above dispatch's 30-min Bash cap) when its newest
  transcript entry — its subagents' (`subagents/agent-*.jsonl`) included, read through `claude_code.py`'s
  `pending_tool` — is a `tool_use` with no matching `tool_result` for over 35 minutes, naming the tool and the call on
  the card instead of waiting for the 8 h lifetime cap (`unattended-ask-deny`).

- `stalls`'s `judge_runs` reads `"its last turn hit a usage limit"` (`LIMIT_END`) and `LIMIT_RE` on a gone run as an
  `S1` usage-limit stop (`limit=True`), matching its handling of `API_ERROR_END`. Matching reply text requires
  error provenance from the adapter; ordinary assistant text quoting a limit stays unclassified.
  Adapter status ignores sidechain replies and errors, keeping a sidechain limit from causing a main-build retry.
- `ask poll`'s cache mirrors no longer pile up git's own upkeep (ask-mirror-repack: a build Mac, 2026-11-14, load 232, ~120
  detached repacks and lazy blob fetches in one mirror). A mirror is cloned whole (the old `--filter=blob:none`, which a
  local clone ignores but which made origin a promisor, so each later `git show` fetched its blob), and an old partial one is
  cloned again at the next poll; `maintenance.auto=false` and `gc.auto=0` are set at clone and at every poll; the poll
  repacks a mirror itself, in the foreground, past 20 packs or 2000 loose objects, and not again for 6 h in a mirror
  where that failed or timed out; and a poll ends while another holds `poll.lock` in the cache (after a second's wait,
  so a dry run's brief check never costs a tick). An old partial mirror is quieted before its re-clone, which may
  fail; and the git groups a poll starts are recorded in `poll.children`, so a poll killed outright (SIGKILL) has
  them reaped by the next one, only a recorded group with a live member that names the cache's mirrors
  folder and whose live leader, if any, started at the recorded time (never a group 0 or 1, nor the poll's own).
  A clone that fails or times out carries the repo for an hour rather than start again every poll; a dry run says it
  skips an old partial mirror, and the board reads the checkout instead of one, as a later doc reads empty there with
  lazy fetch off; a kept (`.keep`) pack never counts toward the repack threshold, and the prune after a repack runs
  only with time left, never marking a good repack failed. A full regatta mirror packs to 26 MB here.
- The charterer's side (docs/charterer-2026-11-01.md S5), `bin/charterlib.py`: `helm charter PLAN... [--scope S]`
  charters each ship on its yard, one ssh call per yard, refused (exit 6) under every unattended marker on this Mac
  before any call; a bare `helm charter --renew` renews every charter of this session's, the mailbox's included, joining
  again one the yard let lapse on the road its record names (never one left there), and a join with no `--road` keeps its record's road; `--release [PLAN...]` leaves, by any caller; `--status` lists them from this Mac's records. `helm send`
  charters what it sent by default (`--listen` keeps the pull, `--detach` neither), and `ask listen --wake report`
  shows a hail as a hail and renews this session's charters on each `HAIL report` before it wakes the session, at most
  once a minute across listeners, a failed try included; a replayed hail is said once and wakes nobody: a report when
  it repeats the last one heard from its yard (judged on the yard's newest in a body), an event, an ask or a run-end digest
  when heard before (each stamped with its own time inside hail's text cap, so a second one reads apart; an unstamped one,
  keel's page hail, when the body's lines from its sender and kind, in order, line up with those heard from it, so a
  new line between two alike wakes); `helm charter P1 --json P2` takes P2 as a PLAN, `--release P1 --json P2` both, and a
  mailbox charter's hint drops the 15-minute lapse but still renews on each hail, which rejoins one the pass lapsed (2026-11-05; the landing's reviews, 2026-11-14 and 2026-11-15; its fix round, 2026-11-16).
- The Engine room offers Pin and Unpin independently of a queue entry's named login (login-pin-independent).
  Known host pins can be removed with `pin_login` true or unknown; held pins, running entries and finishes
  keep their restrictions. The adapter/view proof covers both independent controls.
  The S6 cooling-login card for an unpinned named entry is raised by the host that put it alone, not one per host.

- Decide's landing review, round 2: `/doc` fails closed as K6 does (404 under `guard_unread`, for a guarded repo, and a
  guarded checkout is skipped); a relay's standing-asks record is no doc's ship; a nested repo's doc finds its ship and
  mode through its checkout's path, not its folder name.
- Decide's landing review, round 1: a kept `= recommended` stays while a poll could not read its row's tier (`no tier`), so
  it is no longer dropped for good; a mode picked on a doc with no ship, or a ship not on the timeline, is kept as
  `{mode, at, from}` and yields to a mode set since, as S12's rule does for a listed ship (a bare string kept before is ignored).
- `helm issues setup` (`bin/issues.py`, queue-issues S2): sets up and checks the GitHub Issues and Project home for ships, steps and jobs (`helm/ships-repo`, `helm/ships-project`, `helm/issues-host`, optional `helm/auto-add`). `--check` runs anywhere and reports `ok`, `made`, `owed` or `FAIL` across the keys, the 11 labels (`ship`, `step`, `job`, `jobs-day` and the 7 states), a private ships repo with Issues on, the Project, its `Status` and `Host` fields, its `Ships` board and `Steps` table views (`label:ship`, `label:step`; a view whose filter would take a `job` issue fails, D1-A), its workflows, the machine account's access and the machine token's `project` scope. GraphQL shows a workflow without its filter: an enabled `Auto-add sub-issues to project` fails, and any enabled workflow but the built-ins that add nothing stays `owed` until `helm/auto-add` records it as `<workflow name>: <filter>`. ProjectV2 has no collaborators field, so the machine account's access is its own token's `viewerCanUpdate`. `--create`, under the owner's login, creates the missing labels, Project, fields and views and grants `WRITER`; on a Project with no items it turns the default view into `Steps` (on one it did not create, only a lone unfiltered table named `View <n>`) and rewrites Status options (on one it did not create, keeping and naming every option it did not make), and it grants a role it could not read only on a Project the same run created.

- S12's landing review: the tick leaves a usage-limit stop alone while the stopped run's own waiter still runs
  (`_waiter_alive`), as its end may be putting the relaunch; no second start races it or spends a retry. Case in
  `test_helm.sh`.

- The usage-limit pacing exemption applies only to landing relaunches. Build retries and next steps still
  refuse a tight week, including ones marked as usage-limit stops. Cases in `test_helm.sh`.

- S12's tick checks current origin before applying local account capacity to a limit relaunch, so a stale
  `curated` hint cannot block a fleet put once origin holds HEAD. Limit-wait refusals are classified from the
  complete last stderr line before their display text is shortened; long quota diagnostics keep their backoff
  without spending the refusal cap. Cases in `test_helm.sh`.

- The run-end digest (framework overhead S3, `bin/digestlib.py`): the tick writes one digest per skippered run
  that ended — its outcome, the PR and its state, the check, the review loop's rounds, what is owed and by whom —
  into its ship (a `digest` task event; on another host, `helm report`'s Talk REPORT) and the board's task card,
  and hails the skipper (`hail --kind report --when idle`) only where a decision is owed that no relay carried: a
  done end, a hand-over, a queued step or a retry the tick takes itself wakes nobody. `stalls.py` lists the ends
  (`run_ends`, with the run's own build-review loop read on its host); `digests.jsonl` beside the stall log is the
  memory (a first pass seeds it; a hail the tick may not make yet stays owed, three tries at most). A guarded repo,
  or one the hail's fence holds, sends only the digest's words (who owes, the counts), never its line, PR or rule;
  an end waits until dispatch has written its launch, and the tick's own raise of a stall counts as one — on a
  later pass too: a digest that owed no decision is re-opened once, re-written and hailed. The PR comes from the
  PR cache alone (`repo_prs(cached_only=True)`, never a `gh` call inside the poll's kill time) and through
  `pr_state` with the branch's tip, so a PR the branch moved on after is none of the run's; the digest event moves
  no task's `updated`, and a run after it clears the card's digest. `tests/test_digest.sh`.

- `stalls.judge_launches` reads a landing loop ended `asked` (framework overhead S13: a pick relayed to the run's skipper)
  as it reads one ended `diverging`: an ask where the poll holds it, never the fix round's S5 card.
- A landing stopped by a login's usage limit acts at once in the tick too, and takes the `limit` road when the stop's
  worktree holds curated work origin lacks (framework overhead S12). `stalls.judge_launches` skips an S4 stop whose
  relaunch is already in `dispatch-queue`, keeps a usage-limit stop whose `/finish` curated locally (`end_tip`) or
  pushed (`pushed`) as S4 rather than S5's moved-tip card, and tags it with `limit`, `curated` and `af_account`.
  `stalls_tick` runs the first relaunch of a usage-limit S4 with no 10-minute initial wait, accepts the `--landings`
  switch beside `armed`, runs `autofinish-run --by lander --road limit` when origin lacks the worktree's HEAD and
  `--by chain --skip-login <login>` otherwise, backs off on `: the limit road waits` without spending `REFUSALS`, and
  raises once when a lander road exits spent or dead. Cases in `tests/test_helm.sh`.

- Preserve the original text and digest when rejoining an already-sent legacy blueprint, while writing steps when the send changes metadata.

- Preserve edits through legacy step aliases across plan saves. Refuse a send before seeding when the yard's helm predates steps (its `send --status --step` probe), and rewrite quoted legacy YAML keys by their parsed source spans.

- Blueprint units are steps in the console, send path and messages. Store readers accept legacy block fields and preserve state API aliases; new plan writes use step fields.
- `220labs.regatta` 0.1.1: a title-bar action (`regatta.board.openPublished`) and a top row
  "Board on spacesheep" in `regatta.board` open the published board through the spacesheep-page road
  (Sheepfold's mirror tab when active, else the browser), hidden when no URL is known. `helm board --deploy`
  records the pinned space's URL in `overview-url.txt` and `state.json`'s `header.board_url`; a host
  without a deploy reads optional `helm/board-url` from the regatta config dir.

- The board, as the owner saw it on 2026-11-14: a skipper's own record (`helm page` with no topic) is no ship,
  its runs' cards kept in the loose lane; every time reads the state's zone (`helm/time-zone`, else the Mac's);
  a step past its ETA projects half a step past now, never on the now line; the ladder's axis hides a label that
  would overlap another or the now pill; the head drops stalls' read counts; the Engine room leads with the
  machines that build, CI runners (`helm/ci-hosts`) grouped below and hosts quiet for two days folded last,
  counted in one Needs line with the retire verb.
- The charter pass (charterer S4): every tick pass on a yard hails each charterer session once, `hail --kind report
  --when idle`, one line per ship it charters (`bin/charterlib.py`); a ship that has ended is skipped and its charterers
  left, as a session hail's mailbox road logs `ended` is, and a ship of a guarded repo or confidential scope is never hailed. The mailbox is now in
  `CHARTER_SEES_END`, so a charter on that road does not lapse on idle silence, leaving as `lapsed` once post-renewal failed hails span `CHARTER_LAPSE`, a report has waited in the mailbox past
  hail's own 24-hour horizon for a Mac that has not pulled since, or the pass never hails it (a guarded ship read as
  such, no hail) and it was not renewed; a fence that could not tell neither hails nor lapses. The `charterer` rung of `notify.question` has its road:
  `hail --kind ask --about REPO:BRANCH:DOC#Dn` to each charterer of the question's ship, and a settled `event` hail to each once it is
  answered or cleared (`bin/ask` `push()` and `withdraw()`). `tests/test_charter.sh`, with a hail stand-in that checks hail's arguments.
- Standing asks survive their skipper: shipless relays keep a durable record, and typed sessions' ships
  fall to the owner when their skipper is gone or its remote registry cannot be read. The board cards
  the ask immediately; the tick's notify ladder mentions the owner in the logbook after a minimum
  15-minute hold, retaining its quiet hours, cap and answer withdrawal. The laptop covers these
  records even without a yard; leased ships keep their yard's road.
  Standing records stay out of branch-mode lookup, and a real ship keeps its answer routing.
  Fallback liveness reads share the tick's deadline; deferred ships remain unread. The acting tick
  records a document-only answer so the next relay starts a fresh hold without aging unanswered replays.
  Workers tend their local records through an asks-only tick; successful liveness observations restart
  the unread hold. View-only answers also refresh ask blockers and the open-ask count before rendering.
  Abandoned worktrees and normal branch cleanup can settle from newer cached answers, validated by
  question content and commit lineage (including archives and local landing proofs). Live writers and
  local edits retain their own doc. Leased asks keep their replacement skipper's board road, and older
  tick callers without an asks-only flag retain the dead-man reservation.
  A standing question or block older than the stall horizon (`HELM_STALL_DAYS`, 7 days) stays a card and
  opens no new rung (an issue already open stays), so typed ships made before the record are not mentioned all
  at once; a skipper whose newest record is live in any login's registry, an Orca profile's included, reads live;
  a standing record's cards name no ship on the board and keep their own keys; the record is written in one save.
  Standing blocks record successful live reads (`block_live`) and wait the full `RELAY_UNANSWERED` hold (`floor`
  and `after`); once a standing ask whose skipper reads gone is due, each acting pass fetches its branch once under
  `read_budget` and re-reads `ask_answered`, until it is answered or stale, so an answer sent from another host
  (`--send-only`) closes the record and withdraws its issue (D1-A). A dry or refused pass makes no such fetch, and
  a relay whose plans dir or record event log cannot be written keeps its asks row and closing line, losing only
  the standing record.

- `stalls_tick`'s `ARM_WORD` reads the builder coin's sixth arm, `carbon-high`, and its coin 0 to 5 (carbon-arm).
- Decide's landing review: a kept `= recommended` remembers the item's hash it was taken on and is dropped once a poll
  moves it, so an edited recommendation is never drawn as picked; yolo's confirm lists an unmarked question with a prose
  recommendation; an open sheet takes the focus, so Return or Space never picks the option ringed behind it; a doc with
  no Course page or GitHub address toasts on a deployed board rather than open the board again. `helm open` replaces
  only its own checkout's older server (another checkout's live one is reused), the framed doc's relative links resolve
  from its file, keel's tier, class and letter move the deploy check, and a doc's ship comes from its branch's plan task
  when no card of it carries one. A kept pick is voided only from a snapshot newer than the one it was taken on (a tab
  on an older one never deletes another tab's), a doc framed inline keeps its group, a doc with no address to open has
  no href, the server's code stamp covers helmlib and keel too, and a server that cannot be stopped is reused rather
  than doubled on a new port.
- `helm board --open` serves the board on the local server and prints its 127.0.0.1 address: only there does Decide's
  step 2 frame the whole doc from disk (D4-C). A pending R confirm on a prose recommendation survives the next poll, and a
  kept `= recommended` whose question a poll made yours (conditional, reopened, unmarked) is dropped, never counted or saved.
- The board's tab bar stacks icon over label up to 920 px (751 px of tabs, 32 of padding, 68 of spacesheep's reserves, and a margin for badges and a classic scrollbar), and a tab shrinks rather than widen the page: backlog S1's
  sixth tab made the row 766 px wide, so every width from 521 to 765 scrolled sideways (main's nightly 2026-11-10).
  The self-test counts six views (seven with the Engine room), reads every label whole, and adds a 921 px frame in spacesheep's reserves; the frames' deadline is 18 s for nine frames.
- stalls: the deaf rule for a typed skipper (typed-send). A RELAYED run whose skipper is a typed session kept on
  dispatch's own road (the record's `manager_typed`), its ask unanswered 15 min while that session sits idle, is
  an S6 stall: moved to the scope's skipper live here by the tick's relay (`bin/ask relay` with that skipper's road,
  once; every open ask judged; an ask-mode one raised, never moved), else raised to the owner saying why. A moved
  ask stays watched: raised when its skipper is gone, its move found no road, or it waits 15 min there too. bin/ask
  skips the file road for a skipper `DISPATCH_SKIPPER_SCOPE` names.
- A moved ask is a need (typed-send D1-B, the owner's pick). With no scope skipper live on the run's host, the deaf
  rule moves the ask to the scope's yard: the tick's relay act runs `helm skipper --moved SCOPE --ref DOC#Dn --from
  HOST --run NAME` there (over the yard's ssh alias, or at home on the yard) each pass, and relays with the skipper's
  road once one is live; raised when none is up 15 min after the first note (`YARD_START_WAIT`), and no refusal
  meanwhile. On the yard, skipperlib keeps the row in `<host>-<scope>.moved.json`: an open row (`MOVED_FOR`, 45 min
  from its first note) starts the skipper, keeps it past the belt, and lists on `helm skipper --ships`; the sidecar's
  `--hold` takes it, which counts as the start's take; the skipper's `bin/ask answer` drops it. The ask.json row keeps
  its `manager_host`, so a skipper on another host is called gone only when that host says so (the peer road).
  Since its build review: the moved relay speaks as the run (its reply resumes the branch, `--needs` kept); a run
  whose asks all moved is judged where they went once its typed session closes; a peer's typed run is left to its
  own host's tick; an ask answered by the resume road is never deaf (read from the Relay row bin/ask logs for every
  answer since the fifth re-landing, as main's ask-resume-road S3 removed the resumed.jsonl it read).

- The Engine room draws a `relayed` queue entry (ask-resume-road S1) as `relayed · waits for an answer`: tone wait,
  Cancel only, never aged into bad, in neither the queued nor the claimed count, never in Needs a hand.
- ask-listen-quiet: `ask listen` wakes nobody on an ask whose branch has landed — the reply's `--branch` (with
  `--repo`, by name or path), else the branch its doc's linked worktree here holds (never the primary checkout's, never a re-hail's fallback), proved by wharf-runs' `landed.py` as helm
  reads it (no fetch; GitHub's merged PR at most once per its recheck; a tip holding a `docs/handoff/` brief main lacks, a
  landed branch dispatched again, reads not landed) and whose item, same title, is on origin's main,
  said once as a replay; a verdict is judged again after 10 minutes. `ask answer`'s resume road refuses such a branch,
  its origin tip read fresh first (a branch pushed again resumes): exit 1, nothing queued, nothing written. Beside
  listen-replay-wake's endless listen, a replayed ASK, ANSWER or HAIL
  first seen mid-run is said once. `helmlib.dep_landed` takes `fresh=True` to judge past its memo.
- stuck-ships S3: the tick roads a stopped landing's next move (`bin/lander_tick.py`; `stalls_tick.LANDER_ROADS` is
  True) where the relaunch gate is on here (autofinish's `armed` or the `landings` switch, never the tick's own `armed`
  alone) and the tick is not disarmed: a login stop `autofinish-run W --by lander --road login`, a G4 stop `lander stand`
  then `--road stand`, a review stop past its finish loop `lander round` (asked once per stop; a round sent outside
  the tick is out when the store's `round_at` is since the stop, hold or none; raised once out 30 h with no new stop, 12 h until a landing could run 16 h), and a DIRTY ready PR that
  `pr stuck` requests `--road refinish`; `pr stuck`'s red, unarmed-with-no-rerun and orphan rows, and another host's
  DIRTY PR past 60 minutes, are raised once per head; a road's DEAD_ROAD_RC is raised once, its STUCK_RC sets the key
  `stuck` (`lander stuck`) and is raised once — all on the key `[lander, repo, branch]` (key_kind `lander`), bypassing
  decide()'s RETRIES and REFUSALS. An API-error end keeps today's chain relaunch; its RETRIES, or the chain's own cap
  text, sets the lander's key stuck instead of raising the landing key. Each armed pass settles this Mac's held PRs
  (`lander settle`) and resets a gone branch's spent caps (`lander reset`). One Mac roads a stop: a stop whose record
  ran on a yard of the repo's scope is that yard's; with no such yard it is raised here and roaded nowhere. With the
  gate off or the tick disarmed every such stop is raised on its landing key as before. decide()'s relaunch takes the
  same gate (the landings switch now arms a network S4's relaunch too), bar a yolo or dnd landing's, which waits for
  autofinish's `armed`. Cases: `tests/test_lander_tick.sh`.

- The Engine room's `--pin` chip shows the entry's `pin_why` on its tooltip and in the Unpin confirm; the Pin card
  records `pinned from the board`. `ask`'s guarded road pins with a fixed `--why` (pin-why).
- main-check's reader judges each suite across the nightly's parts (nightly-split): check.yml's scheduled run is three
  jobs at once, each skipping the others' `nightly <id>` steps, so a suite red in any part is red, green in one is green,
  and only a suite no part finished reads as cut.
- rabbit-holes S2: an ask card whose item is a build's `Redesign?` question carries the label `redesign?` (its own lane
  at the head of the owner's column), on the ship's cards and the poll's; stalls read a worktree whose build-review loop
  ended `diverging`, unanswered, as that ask, never a stall, where the poll holds its ask (a run gone after it) or a
  vendor build's relay reached a skipper (its `relayed`, not the relay's exit); a landing's fix-round card is skipped on
  its own loop's diverging end only, where the poll holds its ask. The ask poll reads a `Redesign?` item in a brief
  (`docs/handoff/`), and only that item of a brief.

- Backlog reads a step's whole kind segment: an `after:` behind `|` orders the step, a part it does not know
  (`module`, a pinned `host`, `live`) makes it a word owed, and a step whose status keel cannot read shows as a
  word owed, ranked after every real word, with the steps source marked partly unread.

- Backlog normalizes absolute and dot-relative brief paths against the repository root, preserves
  visible decision priority in final ranks, and excludes parked soundings from the allowance.

- ask_guard's deny names the D-item's trade-offs table beside `Reversible:` (d-tradeoffs, 2026-11-08).

- `ask listen` wakes nobody on a replayed ASK (helm-ask-replay): one this session's listener printed before
  (kept 30 days in the cache dir's `listen/`), or whose item is answered. The run's own doc decides when it is on
  this Mac (an answer waiting in its pending row counts); only where it is not do the other roads speak: the ship's
  `answered` event after the run's own relay (a re-hail's `--plan` read too; an open newer relay wakes, and a re-hail whose
  ship holds no local event for it — or recorded another host — reads as another Mac's, never reading a docless event's
  main-checkout fallback as the run's worktree); where the ship holds no relay of it,
  an answer this Mac committed or Talk delivered (`ask answer`'s new `listen/answered.jsonl`, scoped to that repo) after a listener here
  heard that same ASK (a new question under a reused D-number wakes); else the main checkout's copy (its file, its origin/main;
  never for a `--send-only` run, whose doc is another Mac's). A replayed ANSWER the listener printed before wakes
  nobody either, except a guarded answer's pointer, which names no item. `ask answer --send-only` writes the
  ship's `answered` only once the send went or was handed to the session's own SendMessage (an unreachable one leaves the ask open), and a failure to write it after the send went is said, never a traceback, with this Mac's delivered record still kept. Each is said once in
  a run of replays, as a replayed REPORT is; a check that fails wakes the session. The link's end line reads
  "only lines heard before (REPORTs, ASKs, ANSWERs)". The record matches a real run session only (a run with no
  session id, a Codex or Antigravity child's, keeps none, while its open ask in the ship still wakes), and the main checkout settles an ASK only by its newest
  copy (origin/main over a lagging file) and only for the same item title (a D-number reused in a revised doc wakes).
  An empty, deleted or unreadable doc at origin/main never falls back to an older answered file; the file decides
  only when there is no origin/main ref. A plain shell's `ask listen --session <id>` keeps a heard record of its own (`shell-heard-<id>.json`).
  An ANSWER heard before wakes again, and is kept, once this worktree relayed its item anew after the listener printed it.
- The board's fixture holds a card with a 60-character unbroken path in its title and ref; the 390 px frames read it
  wrapping inside its card, a guard on board.css's own wrap (`.cards` clips, so the page's scrollWidth would not see it).
- Remove the retired repo-wide physical class from the dnd ask-guard guidance and fixture contracts.

- A lander closing line belongs to the landing rules; the run rules never retry it as abandoned
  work or classify it as an unknown ending (stuck-ships S7).
- Vendor stalls read the launcher's end and last reply, including between turns with no vendor child. Builder hosts are read through `regatta/fleet-ssh`; failed, held and capped builds are raised from their recorded outcome, and a queued finish is left to its claiming owner's landing.

- `stalls_tick.LANDER_ROADS` (False until stuck-ships S3) says whether the tick roads a lander stop;
  `autofinish-run lander armed` reads it.
- Backlog fences optional JSON files before reading, preserves repository-link identities through
  fencing, and keeps external candidate destinations inside an explicit repository selection.

- Backlog reserves only the newest handoff for each branch's topic and retains unread-source
  verdicts across repositories. CI share target and runs-on moves select the share lane's price.

- Backlog normalizes project weights before calculating finite shares, fences TODO sources before
  either read, and checks original and resolved external locations before reducing their identities.

- Backlog toggle keys act only on focused item summaries, preserving link and filter activation.
  Escape closes the board's open sheets before handling the backlog item beneath them.

- Backlog applies Helm's guarded policy to shared exports and checks confidential document
  locations before reading them. Unread guards suppress the export; supplied null scopes are fenced.
- Explicitly blocked steps retain their hold, and scheduled soundings reserve their items at sea.

- Backlog's external sources retain confidential path identities and check every row and envelope
  scope label, including malformed values, before admitting an item to the shared view.
- Backlog previews present items in rank order across JSON, Markdown and the board. Invalid or
  duplicate project-share weights are refused before calculating the preview budgets. A project
  the share line does not name weighs as the named ones do on average.
- Backlog holds a step whose `after:` names two refs side by side (`S3 S1`), fences a root or a brief
  path that loops, and no longer counts the external rows a stale backlog drops as confidential.
  A set slug is read whole (`in-flight S2`); a malformed repo value, or an unreadable folder on a
  brief's path, skips that row or path alone; a scoped read counts no open repo as confidential,
  judging every label of a row before its count.
  A confidential scope's read runs only from inside that scope, its yard included, from a folder
  sheep_gate holds (never a worktree outside its checkout), and says so whole; an open scope's read
  follows the guarded policy and scrubs its own name, as the shared export does. A `--repo` worktree
  outside its checkout is judged by that checkout.

- `helm backlog` derives and fences candidate work, folds item keys, reads work at sea, and ranks
  four-currency estimates from state priors. Nine live limits have trial readers. The board's Backlog
  view publishes an allowlisted snapshot with disabled answer buttons; nothing starts or takes a word.

- The board takes keel's Porthole tokens (rounded type, pill chips) and rounder cards, timeline and comment sheet (28 px).
- Decide aligns its rows and focused cards with Porthole's 30 px wash look and 521–760 px tab bar, clears open Engine
  room confirms and keel's focus across view switches while keeping `Escape` while typing from cancelling an Engine
  confirm, and lets `_take_port` fall back cleanly when `ps` is sandbox-denied.
- Decide keeps picks in page memory when browser storage refuses a write, so Copy answers exports the latest picks
  and clears; Save retries their storage before marking them saved.
- The local whole-doc view reads ask poll's mirror before checkout refs, so a decision on a newly pushed branch
  opens before this checkout fetches, and a stale checkout ref cannot override the mirror's newer doc.
- Decide keeps distinct question keys in distinct form IDs, scopes local modes and yolo's confirmation by ship ID
  even when ships share a title, and recomputes each doc's group and wait label from decisions still owed.
- Decide re-sorts each group oldest first after a pick or mode switch moves a doc between groups, so its previous
  position cannot put a newer doc ahead of older ones.
- Decide's mode switch refolds what the new mode takes on every doc it rules, a question typed into and cleared
  included; the reconcile moves a doc that changes group, so one holding a field's draft is never drawn twice; the doc's
  age shares the repo's span, which the phone width hides as the prototype hides its date.
- Decide (helm-board-ux S11), to the helm council's round-6 prototype: the docs grouped by why (a step waits, one way
  or held, the rest oldest first, one-question docs batched), counted tabs (All, Decisions, To land, Stuck, Waiting,
  People, Later), the tier line, the Embark memo (read once, it leaves), each doc's skipper-mode switch (yolo behind a
  confirm listing what it would take) and Take N safe (the irreversible ones behind one more confirm). Every question
  is keel's decision component (S8's seams: `decision.css` and `window.KDC` inlined, one id per question across docs),
  keyed as on the Course page; picks are this browser's drafts until S4's writer, the switch too (`helm-modes`, per
  ship, else per doc, the poll's mode its start; a doc no task was sent on starts at ask). Space steps a question: its section, then the whole doc, which
  `helm open`'s server renders from disk at `/doc` (only a doc the board lists; the worktree's file, else the branch's
  blob; `helm open` replaces a server older than the route on the same port, so this browser's picks stay with the board) and the board frames beside the feed, or under the question below 1300 px; a deployed board opens the Course
  page's own tab (D4, answered C). `ask poll` rows carry keel's `tier` as S12's [tier, class] and its `rec`; a doc's group in `queue` its `ship` and `mode`, and a doc of a ship shares the ship's mode pick in this browser while starting from its own. G8 measured: the 106-card night is 17,515 px
  at 1440, under the prototype's own 19,816 px, and over the doc's six-screen target, which the prototype misses too.
- Decide's whole-doc frame takes the board's theme and keel's `embed` class at `/doc` (a frame with no script never ran
  either) and follows a theme switch; below 1300 px the page scrolls to the framed question. main's red check counts
  under Stuck; yolo's confirm lists no pick from a doc yolo stops at and names that doc; an item kept open only by
  git's no-pick hold reads reopened, never taken. `_take_port` matches its root as a whole word, and `/doc`'s git road
  decodes with replacement and reads a missing git as a miss. The frame has a doctype (keel's build has none: quirks
  mode before), opens its links in a new tab (GitHub refuses to be framed), keeps the theme it opened with in its
  address so a redraw never reloads it, and scrolls the page below its sticky title bar; yolo's stop on a board doc
  is the board's one judge, and a pending one-way pick whose question a poll made reversible, conditional or reopened
  is dropped, never written unasked. A pending confirm also ends when the poll moved the recommendation it named or
  dropped its letter, and when a search hides its question (both clear the drawn confirm); the frame's in-page links stay
  in the frame; a doc that moves into a group not drawn before keeps its inline frame.
- Ship pages include polled decisions from their compiled documents before a task asks, in For you and yolo's
  confirmation. A shared document belongs to each of its ships; a later task relay never repeats the pick there.
  Shipped receipts choose before, on time or after due from timestamps even when the slip rounds to zero.
- `helmlib.doc_decisions` carries keel's `decision_tier` for each open item (`tier`, an ask field the guarded drop
  covers), and yolo's confirmation reads it: a held class on a `Reversible: yes` pick is named, and a conditional the
  poll's 80-character `recommended` cut still stops its document, as does an open item with no pick (keel's
  `pre-filled`); keel's tier decides alone over a dnd relay's `held`, and a relay's `none` and `unmarked` read as
  keel reads them. `board_sig` hashes a ship's set due and shipped dates (S12's build review).
- `bin/ask relay`, `answer`, `apply` and `poll`, `skipperlib.doc_answer` and `helm_render.doc_decision_counts` treat
  an item intake reopened (`> **Reopened.** no listed option picked`) as open until a later owner Answer or
  `Design-pass:` releases its hold (`helmlib.doc_item_open`; `helmlib.doc_decisions` keeps its options for the card;
  `answer` and `apply` require an owner route to release it), so a run held at `dispatch --next` relays it
  (rabbit-holes S5, D4-B).
- `ask answer --branch` takes validated owner intake into an item reopened on a no-pick answer before
  resuming its run. Open repositories receive the intake commit on origin before dispatch judges the
  branch's hold; guarded answers stay in their unheld local checkout and resume pinned there. A failed
  intake or an Answer that still picks none starts no run.
- A run's listener keeps no pending row for a heard ANSWER on an item reopened on a no-pick (a heard line is no
  owner's yes) and says so, naming the local `ask answer` road; `ask_settled` judges the main checkout's copies with
  git; owner intake committed but not dispatched logs nothing and keeps the ask open, naming the `--send-only
  --branch` re-answer that logs the one row (a guarded repo's names the pinned `dispatch … --pin here` instead, its
  intake being local). On an open repo, owner intake is refused while a live session holds the branch's worktree on
  this Mac (its next commit would no longer hold origin's tip), a lock an ended run left not counting, and moves the
  caller's own checkout of the branch with the push; a live holder is read from every session registry, an Orca
  profile's included. A listener hearing an ANSWER whose owner row is pending already reads it kept. A guarded repo's
  refused dispatch after intake logs the one row and closes the ask (no re-answer can run there), its hint the refused
  put with its ship variables. `skipperlib.doc_held`: an item held on a no-pick is the owner's question
  (`owners_ask`, stalls' clock), never a skipper's to be chased for.
- A refused build's card puts dispatch's cause and next action first, so the evidence summary keeps them visible.
- Landing retries use the finish week ceiling in their preflight, so a login past its build ceiling
  can reach autofinish-run; build retries keep the normal ceiling.

- The Engine room shows a queued run's `held: below the start floor` verdict and the host whose floor holds it,
  and a low finish's landing-floor hold (`a finish below normal is held`) in its own words.

- Builder retry words recognize both GPT arms and reject pre-flight fallback arms.

- stalls: a review stop's card (gate G1r) names its fix round, `<dispatch's path> <branch> --repo <repo> --priority
  <the landing's, else high>`, never a plain normal build; the command quotes shell arguments (landing-fixes-in-run).
- `stalls_tick`'s `ARM_WORD` reads the builder coin's third arm, `argon-high`, and its coin 0 to 2 (the fallback's
  `opus-high:2:…` too), held to wharf-runs' `buildercoin.py` grammar by its suite (S3 of the Argon design).
- Fleet, Ships and a ship's page (helm-board-ux S12), to the helm council's round-6 prototype. Fleet is the ships
  board: a lane per ship (or repo, or whom), striped every other row, a column per status — what needs you, counted
  by kind with a link to Decide, blocked, running with its last report and spend, parked or relayed, done today — the
  idle and old counts under it, and one line to the Engine room. Ships is the ladder of ETAs on S2's data: one axis of
  calendar days, each ship's bar from its start to its ETA with the elapsed part in its hue, its due flag, the
  projected ETA's ring with the slip in days, a shipped ship's burst; a click unfolds its steps with their
  dependencies as elbows, a broken one red; below 520 px a card per ship. A ship's page (`?view=ship&ship=<id>`)
  carries its facts, the mode switch (a pick kept in this browser until S4's writer; yolo asks first, naming the
  irreversible picks it would take), its ladder on its own axis, its cards for you and its tasks; the first open of a
  shipped ship on this device sets off the fireworks. The timeline's rows gain `repo` (from the public copy: a guarded
  step's is `guarded`), `mode` and `skipper`; each bar `by`, `progress`, `started` and `updated`.
- The ship's yolo confirmation includes snoozed open asks and stops only the document containing a conditional,
  missing or reopened pick. Task asks keep their document identity without poll rows; Keel's reopened flag travels
  from the poll to the board and triggers a redeploy when it changes.
- Talk's peer relays and live-run reminders share hail's message peers (node-hail) through wharf-runs' shared reader,
  never the harness, so nodes need no placement alias; a reader that will not load keeps the configured ssh roads. They
  use the fleet host identity on Linux, and Stop-hook peer reads share one ten-second budget, every peer asked at once with the whole budget left.

- `bin/ask`'s `issue_note(title, body, note, labels)`: one logbook issue per title while it is open, a comment each
  time after (lighthouse's overdraw, 2026-11-04).
- The Engine room (docs/engine-room-2026-11-02.md S3): the board's sixth view, its own document. `helm board` runs
  lighthouse's `hosts --json`, `ops status --json` and `ops intake --json` (each ops verb once, shared with the board's
  ops line and Intake cards) and reads `ci-budgets.json` and `ci-budget-alarms.json`, keeps each through the page's
  field allowlist (`ENGINE_ALLOW`: no session id but a pin's first 8, no home, env, email, path, address, desk `why`,
  url or scope passes; a guarded repo's runs and entries are counted, never listed, as the board guards its cards) and
  writes `engine.json` beside `state.json`, each source with its own state (`ok`, `off`, `unread`) and `at`; the page
  inlines the first one and polls it every 30 s. `bin/engine_adapter.js` maps it onto the view, `bin/engine.js` draws
  the head, counted section tabs (`?sec=`), the capacity row with a source chip per feed, Needs a hand, the hosts, the
  fleet queue, the logins and CI budgets and Intake, and `bin/engine.css` styles it under `.eroom`. A source that did
  not read says unread, never zero. S4's fields (`checks`, `features`, `pin_kind`, `pinned_why`, `by`, `pin_login`) are
  read when present and as unknown when absent; Unpin only for a typed pin no login holds, no Pin on a finish; Pin,
  Unpin and the verified kinds by the token road only; a press is recorded on the page and said not sent (the executor
  is S5's). Fleet's line points at it with its counts; the view's badge counts what needs a hand. `board_sig` counts
  the Engine room without its clocks, gauges and history, so an unchanged fleet does not redeploy. `PLAN_NO_HOSTS`
  keeps a suite off `hosts --json`; `HELM_HOSTS` replaces it. `tests/test_engine.sh`: the adapter's and the view's
  proof in node (84 cases), the document's allowlist, states and sig, and under headless Chrome the view at 1440, 720
  and a true 390 in both themes and both roads (248 reads); `HELM_BOARD_ANY_OS=1` runs the Chrome frames off a Mac,
  here and in `test_board.sh`.
- A build whose hand-over recorded a launch refusal gets one S6 card with the refusal and its next action, whatever its closing line, so an idle or done ending no longer hides an unlanded build. A refusal another rule already judges keeps that rule: a queued step, a crash (S1's retry), an ask already carded, a relay its live skipper holds. A started landing gets no card, and a guarded repo's refusal text stays private.
- A done build that had no hand-over (dispatch's `no hand-over` note) gets one S6 card for `/finish`; its other endings keep their rules. A landing-only WAITING run whose launch a later gate refused is carded with that refusal, never hidden behind the landing ask.
- Main's nightly whole-line check has a reader in the laptop's `ask poll`: one board card and one logbook
  `bug` issue, no mention, naming failed or unfinished suites and linking the run; a green night closes it.
  The nightly workflow runs each suite in its own step past an earlier failure, but never after a failed setup
  step, a cancel or the job's cut, and only where a runner variable is set (the twin runs its line once).
  API outages preserve the finding and stop the pass at the first unanswered call; an issue write is tried,
  then retried once per run, and the card stays. A deleted, transferred or hand-closed issue is filed again or
  reopened; a lookup that finds nothing honours a changed `helm/logbook-repo`; a run with no jobs, a job
  skipped by its `if:`, a repository the poll left and a torn cache each read as what they are (the finish
  review's fix round, 2026-11-05). `main-red` cards group under Unstick on the board.
  Reads that keep failing card after a day, so a reader that cannot read never looks green; a git failure
  (exit 128) and a schedule at any indent or in flow form no longer read as a repository that left; a reply
  of the wrong shape spends its write; the guard is read once per pass (the second finish review, 2026-11-05).
- stalls: an agy build (`dispatch --harness agy`, agy-road) is an S1 card, raised, never retried as a Claude build;
  one that ended reads "ended N ago, its edits wait", one gone with no end "gone" (2026-11-04).
- `helm yard-on` refuses a node's peer (`<name>-agent`) it has no alias for by naming it a node's, never a
  `wharf-runs/ssh` row: it reaches no node yet, and `scopes set` writes a node yard meanwhile (2026-11-03).
- The board's shell (helm-board-ux S3), to the helm council's round-6 prototype: `bin/board.html`, `board.css` and
  `board.js` beside `helm_render.py`, which `board_page()` fills in one pass with keel's foundation (S10) and the
  first snapshot; `helm board` writes and deploys it, and falls back to the plain page, said on stderr, without keel
  or a shell file. The sky strip with its horizon carries a sloop per ship at the share of its steps done (a boat
  per tenth of the course past twelve), the time, the host, the week and today's spend; the views down the left
  with a count each (a tab bar below 1100 px), find, the theme, the `?` keys sheet, the save strip (drafts in this
  browser until S4) and the Engine room's nav slot; each view's head keeps the sheep, talk and stall notes. Until
  their own steps the views hold the board's cards in the new look. The 30 s poll reconciles each region by key and
  never replaces a focused field or one holding a draft, kept even when its card left. Prices are effective only
  (`$0.07e`, a spend `spent/total`), from the header's new `ratio`. `tests/test_board.sh`: the page's slots, the
  fallback, and under headless Chrome the shell at 1440, 720 and a true 390 in both themes and the reconcile case.
- The board's state for the Decide feed and the ship ladder (helm-board-ux S2): ask poll carries each open
  item's own section (the heading, the prose above, its options table, the item), its options, line, the steps
  that wait on it, a content hash, the worktree on this host and the doc's title and Summary; `helm board --json`
  gains `queue` (the docs in the feed's order with their reason, then the other cards by what they need) and
  `later` (a snooze or done from board-state.json while the card's hash stands), and every card in the owner's
  column a unique `key`; the deploy check moves with an item's hash, pick and lock. Each ship gains its
  `ladder`: start, due, a projected ETA along the dependency order (the skipper's ETAs, else the median built
  step) with its slip in days, the hill's counts (answered of the docs' decisions, built of the steps) and the
  money with where each number comes from; the timeline's bars end at the projected end, and `helm show`
  prints the row. The header's count of what needs the owner leaves out the cards Later holds.
- Asks outlive the asker (runs-exit-when-done): a dispatched run's relay carries `--branch`/`--repo`, and `ask answer`
  with nothing listening queues a fresh run of the branch whose note carries the answer (`ask apply --answer` writes
  it; a guarded repo's only where its doc is, from a pending row). A skipper on another host no backend reaches is
  asked by git (an empty commit with `Ask:` and `Ask-Skipper:` trailers, pushed), and `ask poll` on its host hails it.
  The road back names the run's mode (bar default) and its step's `--needs` (`--mode`, `--needs`; an `Ask-Resume:`
  trailer on the git road), and the fresh run takes them, the mode only where it is no raise over the branch's mode
  as the answering host reads it. A typed session holding the doc's worktree (no run record) gets the answer as a
  pending row, never a fresh run beside it, and a Codex child (`PLAN_HARNESS=codex`) relays as a typed session
  does. `asklib.this_host` falls back to the kernel's short name off macOS. Cases:
  `tests/test_ask.sh`.
- node-road (2026-11-02): `helm send` reaches a confidential scope's yard by its node folder's own
  `ssh` (orca-host's `node_peers`), never `wharf-runs/ssh`, and refuses one no node folder names; a node peer's
  yard goes the same way for any scope. In a sandboxed session (`SRT_SSH_PROXY_COMMAND`) its ssh is
  `$GIT_SSH_COMMAND`, run as git runs it. skipperlib and `install.sh` load the skipper and the ask poll through
  wharf-runs' `systemd-launchctl` off a Mac.
  A repo a confidential scope takes by a glob or an absolute entry is confidential too (the core's `entry_takes`),
  an `-Agent` yard in any case is a node's, `--listen` judges a record's repo under `--scope`, and a send dir that
  takes no file is refused before anything is laid.
- The notify ladder (charterer S3): `surfaces.json`'s `notify` seam takes a ladder per kind (`update`,
  `question`, `stall`), quiet hours and an hourly cap beside the old per-host rows, with the schema;
  the tick's stall road fires each rung at its own `after` in place of the fixed `ESCALATE_AFTER`, one
  `escalations.jsonl` row per rung (keyed `rung_of`, so a reader from before the ladder never takes one as its
  key's state), and withdraws an answered question on the second pass in a row that reads it answered. A kind
  with no ladder reads its `notify.<host>` row as one rung sent by `notice()`, as before. Quiet hours read in
  `quiet.tz` (an IANA zone) when it names one, and hold the issue machine's comments, a close's included.
  `orca-app` has no road: Orca 1.4.245's CLI names no call that notifies the app (probed); `spacesheep-app` is
  reserved. A `notify` seam that is no object, or a file that will not read, holds every phone rung (the
  defaults would drop quiet hours and the cap); any other seam that is no object reads as its defaults, as hail's
  S2 made it, and `ask backends` and `helm backends` print every problem as `  ! <problem>` (`surfaces.problems()`).
- The charterer design's S1 (docs/charterer-2026-11-01.md): a ship's charterers — the sessions the yard's charter
  pass (S4) will hail every 5 minutes — as three ship-level events in its `events.jsonl` (`chartered`, `charter
  renewed`, `charter left`); `state()` derives `charterers` and `charterers_gone`, a charter lapsing 15 minutes after
  its last renewal unless its road is one `CHARTER_SEES_END` names, a road the charter pass reads an end on (none
  today: hail's verdicts carry no `ended`), and only the verb's own lines counting; `public()` drops each one's session id and host,
  and rewrites a free-text why as `left`; `helm show` names them; `ask`'s REPORT intake drops a charter's keys. The yard's
  `helm charter --join|--renew|--leave PLAN… [--by SESSION] [--from HOST] [--road ROAD] [--why W] [--json]` writes
  them: a join or a renewal is refused (exit 6) under every unattended marker of a caller on the yard (the core's, a peer job's, a
  launchd label, no background tasks, a dispatch depth or ship) (ssh carries
  none of a remote caller's: S5 refuses on the charterer's Mac) and for an ended ship (every block launched, superseded,
  or done where done is its end — a person's, a shell or memo block — or its branch has landed; a failed block, or a
  built one not landed, is not, wharf's close at done notwithstanding), named with its end, read again under the
  plan's lock; a renewal of no charter exits 7 (join again); a bare renewal keeps the
  Mac its charterer joined from (and so needs no host name of this Mac's: only a join with no `--from` does);
  `charterers()` reads charter lines in the file's order (each written under the plan's lock), never sorted by time,
  `state()` included, so a clock that stepped back never reads a rejoin as before the leave it follows; a leave is any caller's; `--json` gives one verdict and cause per ship, and one
  ship's crash costs the others nothing.
- The VS Code extension `220labs.regatta` 0.1.0 in `vscode/` (regatta-vscode, 2026-11-02): Sheepfold 0.8.0's regatta
  (now `regatta.board`, "Board") and Meetings (`regatta.meetings`) views moved into their own activity-bar container,
  commands `regatta.board.*` and `regatta.meetings.*`, settings `regatta.cli`, `regatta.boardFile`, `regatta.perSection`
  and `regatta.nudges` (Sheepfold's `sheepfold.regatta.enabled` goes: disable the extension instead). It exports
  `RegattaApi` (apiVersion 1: `helmNotes()`, `onDidChangeHelmNotes`) and reads Sheepfold's `SheepfoldApi` when that is
  installed, neither in the other's `extensionDependencies`. Without Sheepfold a board row takes its card's title and a
  ThemeIcon and a session card opens its page in the browser. Beyond 0.8.0: helm's Intake column is its own
  section (not "Waiting on Intake"), a ship with a failed task shows ✗ and an error icon, a timed-out
  `regatta root` or `has` keeps what was known, and a failed calendar read is kept in the profile's shared
  answer so every window says it. Prepare the Brief is offered only for a meeting with a calendar event id
  (0.8.0 fell back to `navigate brief --next`); a look that could not tell looks again by itself, backing
  off from 30 s to 10 minutes. A setting left unset here takes its Sheepfold 0.8.0 value
  (`sheepfold.regatta.cli`, `.boardFile`, `.perSection`, `sheepfold.nudges`). Without the CLI the Board view says so and offers the
  walkthrough. helm's `tests/check.sh` runs `npm ci --ignore-scripts && npm run check` in a temp copy beside its two suites. Not installed or
  published: the owner's, at Regatta's release.
- `helm yard-on HOST SCOPE... [--dry-run] [--within H]` names HOST the yard of each scope once HOST's tick
  reads armed and no blueprint ship of those scopes is in flight here (bin/yardon.py). Moved from the overlay's
  `bootstrap.sh --yard-on`, with the hosts and scopes as arguments. Its in-flight check counts only ships wharf
  laid from a blueprint, the ones the fence would strand: a typed session's ship refused every arming before
  (TODO.md [arm-yard] (b)). A task's repo is looked up by its registry key as the fence does (a nested
  `org/repo` key included); a repo in no scope does not count, one whose scope cannot be told does.
- A TODO card drops the item's id (`- [porch-bulb] …`, wharf's `/todo` since 2026-10-31) from its words.
- A stalled run that ran its builder-rotation draw (dispatch's, trim S6) is retried on that draw: the stall record
  keeps the run's `arm`, and the re-dispatch hands it as `DISPATCH_ARM` in place of a typed `--model`/`--effort`,
  which would run the same model unrecorded and leave trim reading the landing as pinned. The tick's own
  `DISPATCH_ARM` and `DISPATCH_COIN` never reach a re-dispatch (`STRIP_ENV`).
- stalls' S3 (ended at max lifetime) names what the cap cut, from the run record's `cut`: a check whose verdict
  nobody read, a usage-limit stop (yard-followups, 2026-11-02).
- `helm send --text` refuses a brief over pickup's cap (60 lines, 4,000 characters) before anything is
  seeded, saying the cap and to put the design in docs/ with a short `--text` pointing at it
  (send-road-start; sendlib's `BRIEF_LINES`, `BRIEF_CHARS`, held to pickup's by test_helm.sh).
- stalls' `NET_RE` reads a login's usage-limit stop as S4 (relaunch), still character for character
  autofinish-run's `S4_RE`; the card reads "stopped: the network, sleep or a usage limit". The tick marks a
  relaunch refused because this Mac's own pick found no login with room (`no_account`, the refusal's own
  last line only), and such a refusal neither counts toward REFUSALS nor dates the backoff: the week check
  holds the next tick. A peer's relayed no-account counts as any refusal does. The S4 card's title names
  the usage limit.
- The skipper's session is named `steer-<scope>` (the core's session_name), its screen still `skipper-<scope>`.
- surfaces.json gains the `hail` seam, `hail.roads` (wharf-runs' hail reads it: which roads, in which order), in
  the schema and `ask backends`; `ask poll` runs `hail mail --pull` after the fulfil, on every host (the charterer
  design's S2). hail reads that row as narrowing only: a surfaces.json that does not parse, or a `hail` seam or
  `hail.roads` row of another shape, stops every hail on that Mac; `ask backends` names each such problem
  (`surfaces.file_problems`), and `--set` refuses a seam that is no object. helm's own seams (`ask.relay`, `notify.*`)
  keep helm's stance for a file that does not read: a seam that is no object reads as its defaults (it raised
  in every hook that loads surfaces.py before), named by `ask backends`; whether they should narrow as hail's
  does is open (TODO.md [charterer-s2]).
- stalls names a review stop `gate G1r` (task-shape S1 split step 1), not "stopped mid-work".
- stalls_tick's follow-up reads a fire-time `FAILED` that says "refused for good" (dispatch's spawn gate,
  confidential-reach S6's fourth landing review) as a spent retry, action `spent`, so the cap stops it; any
  other `FAILED` voids the retry as before.
- The README's issue road names lighthouse's CI budget alarm, filed through `ask`'s `issue_open`, and the `budget` label.
- The stall tick's retry keeps `dispatch --on` (here, or the peer with `--at` and `--fallback here`): since
  dispatch-queue S12 that is a preference, and the queue pins the retry to the host only when its worktree there
  holds what origin lacks — commits its gone session never pushed, uncommitted work, pending answers — for that
  step alone (a typed `--pin` would ride the whole chain after it). Its header says so.

- `ask` prints the marked WAITING (🛑) and RELAYED (⏳) lines; stalls' `ends_waiting` reads past a mark.
- dispatch-queue S9: a build step's dependency on another build step with a branch is met once that branch has
  landed (`landed`, `launched`, or proved by wharf-runs' `landed.py`, read without a fetch and asking GitHub at
  most once per 10 minutes per branch), not at `done`; a human task's, and one on a superseded step, keep `done`. `helm compile` reads each step's branch from its status line and maps `after: S<n>` to it
  (`after_branches`, never in the public copy). stalls raises the queue's `after-gone` and `after-overdue` cards
  as one S6 naming both branches, while the queue holds the step.
- "manager" is "skipper" in helm's words and names (helm-vocabulary H2, 2026-10-29): asklib's `standing_skipper`,
  `skipper_dir`, `peer_skipper`, `skipper_state`; ask's `skipper_name` and `--source` default `skipper`; stalls_tick's
  `skipper_road`; `new_plan(skipper=…)`; messages such as "no live skipper", "the skipper's session has ended",
  "closing line: RELAYED, its skipper gone", and a standing record's default name `skipper · <host>`. Env names,
  plan.json and run-record keys, `manager_road` in the tick log and the `manager` dir keep their old word; the
  readers of "waiting on manager" and `raise_to: manager` stay.

- stalls reads dispatch's queue through wharf-runs' `queue_holds` (dispatch-queue S4), the reader autofinish and
  sextant share: a torn node-local store of another scope no longer holds every branch on the pending line.

- stalls reads dispatch's queue before an S1 retry or an S2 start (dispatch-queue S3): a run that ended
  on the cap's waiting words whose branch the queue holds is `queued` (the result's `queued`, a line in
  its notes), never a stall; a queue that does not read holds every such branch. One `dispatch-queue list
  --all --json` per pass, only when a run's line asks. Its timeout is 90 s, not 45: `list`'s fetch may wait
  45 s for the clone's lock and 30 s for the home (S3's landing review, item 10). Since S3's third landing
  review it keys on dispatch's exact pending line (`queued <branch> (<priority>); the next step waits for a
  run to end`, a few link lines after it allowed), judged by the branch it names — the run's own, or one it
  queued — so the cap's words alone are S2 again even with the queue unreadable.
- The suite's two deletes of the run-records folder go through `rm_own` (the core's entry: a block of
  this suite, run in a shell with the real HOME, emptied a Mac's run records on 2026-10-25).
- The board drops a lookout card that says "that host's lookout acts" as it did "its own lookout acts"
  (keel's host rule wording, routed comments S3).
- The board's Intake column (lighthouse-ops S4): a card per open issue of the desk's intake, from lighthouse's
  `ops intake --json` where this host has an `intake-state.json`, grouped by kind (deadman, stall, contact,
  bug, other); titled by its kind and number, never the issue's own title, and linked to GitHub. Last of the
  columns, so the others keep their colours; `board_sig` never reads the issue's time.
- The board's ops row (lighthouse-ops S2): one line under the header from lighthouse's `ops status --json`
  where this host has an `ops.jsonl`, amber once the row is an hour old; `board_sig` counts it by the
  row's sig alone, never its line, which carries the sample's age and the gauges.
- `bin/ask listen` appends a REPORT once (helm-listen-replay, 2026-10-27): `talk listen --once` mints a new
  link each call and carries no cursor, and the service handed one skipper the same three REPORTs 1,729
  times in 37 minutes, each an event and a render. A REPORT's body, keys sorted, is hashed into the event's
  `wire` key (kept on a truncated line); a body the plan holds already is a replay, dropped and said once
  in the first body of a run of them. A body with nothing new pauses the loop (5 s doubling to 60 s), and
  more than `--replays N` (30) of them in a row end the listener with a re-arm line, as a stopped link's `--max` does. A plan with
  events from before this has no `wire` keys, so each of its replayed bodies is appended once more.
- `helm page [SHIP]`: the ship's page, published once, its space printed (peer-manager-relay S1, D1-A).
  No ship, it is made first (topic `skipper <id>`, the session as its skipper); a ship that has a page
  publishes nothing. Exit 3, one line on stderr, when no page may go: no sheep render, no CLI, key or Talk service named, an
  account without Talk, or helm's publish budget held; a refusal makes no ship. dispatch asks it for a typed
  skipper's first run, so a run on a peer Mac always has a Talk address.
- A skipper on another Mac is judged by that Mac's registry (peer-manager-relay,
  `docs/peer-manager-relay-2026-10-26.md`): where the config dir's `wharf-runs/ssh` names its host, one
  ssh reads the session's record there (`asklib.peer_skipper`). Live, `bin/ask relay` relays to it; with
  no plan page, the file road writes its own queue on that Mac, which its prompt hook prints, when the run
  has a page of its own to hear the answer on (else it parks, as before). A dead pid is gone, and the ask
  goes to the Mac's standing skipper, else waits for the owner. A host with no alias, one that does not
  answer, or no record there (the probe reads the login's registry and every Orca profile's) stays `remote` as
  before. The build box has no ssh alias for the laptop yet, so board-cleanup's direction (its D2 parked
  for about 3 h) still parks without a plan page: the record's D1. `asklib.peer_runs` gives keel's listen reminder the peers' runs. `ASK_SSH` stands in
  for ssh in the suite.
- `helm send --text --tier principal-architect|principal-worker` (principal tier S5): accepted, through
  wharf-runs' TIERS; a lower `--effort` or another `--model` is refused before any branch is seeded, and so is any
  `--model` or `--effort` with a principal tier, which its run would never carry. The stall tick's S2 start (the
  next step) passes no recorded model or effort: that step's brief decides.

- The stall class `start path dead` (orca-launcher S7, docs/orca-launcher-2026-10-24.md G2): `stalls.py` reads
  wharf-runs' `clock canary check --json` on this Mac (its own Orca and beat files: no peer, nothing on the laptop)
  and raises one stall per failing canary beat, keyed `[host, "canary", beat]`, titled `canary orca · start path
  dead`, in the owner's column. The stall road files it on a yard like any raise, with the mention; a pass that
  could not read the check (the brake, a hung or garbled answer, an Orca it could not read) closes no issue
  (`unread["canary"]`, `STALLS_CANARY`, 0 turns it off). Nor does one in the 90 minutes after the studio brake ends
  (it froze Orca serve, so no beat fired), or one whose Orca read already failed. A beat that fails again after it
  cleared is a new instance and waits the 10 minutes again; a beat whose login a confidential scope runs on is guarded.
  G2: 45 minutes from the missed beat to the issue (the record's arithmetic), up to 105 from the last good one.
- The board drops dead cards (board-cleanup S1, `docs/helm-board-noise-2026-10-25.md`): one cached
  `gh pr list` read per cloned repo (`helmlib.repo_prs`, every open PR and the newest 300 of any state,
  cached 10 minutes, the repos read in parallel) serves every reader, matched by `(repo, branch)`. A stall whose branch's PR is merged or closed,
  or whose content is on main with no PR (wharf's `branches.prove`, its "every changed file identical"
  proof only), is no card, nor one older than 7 days (`HELM_STALL_DAYS`): the header counts the old ones,
  with the oldest's age and the days it was told; `stalls.py --json` and the tick still see every record. Ask and lookout cards on a merged or
  closed branch drop off too, as do a template's and a test fixture's D-items, and one doc item on two
  branches is one card, the newest branch's.
- The ask poll skips a branch whose PR is merged or closed and any `TEMPLATE.md` or `tests/` doc, and
  rings one banner per doc item; `asks.json` rows carry the branch's `t` and `sha`, and keep every live
  branch's row (keel's lookout watches it per branch). `seen.json`'s keys are unchanged. `asks.json`'s
  `ended` lists each branch skipped for its PR, and `stalls.poll_asks` reads it as asked, so a WAITING run
  there raises no new S6 (the landing review). No guarded repo's PRs are read.
- PR cards cover every open PR in every cloned repo (no 8-repo, 10-PR cap); a WIP PR is Running only while
  a live session (`stalls.judge`'s new `live` list) or a running task holds its `(repo, branch)`, else a
  header count. Done today lists today's merged PRs and today's `launched` lines in each repo's
  autofinished log whose PR is not still open (one readied for a tap). The owner's column groups by kind (asks, stalls, sessions waiting, PRs, memos), five
  each with "+N more"; a waiting card names its branch's topic.

- The embark memo leads the owner's column (embark-on-helm, 2026-10-25): `helm_render.embark_first`
  puts the newest open `docs/embark/embark-<date>.md` first, titled and labelled Embark, whether it
  came from this Mac's `keel list` or a lookout card (this Mac's or a peer's).

- A run that ended on the hand-over line, with no launch record after it, is an S6 raised to the owner
  carrying dispatch's reason from the record's `launch`, never S1's retry: a re-dispatched build would
  end on the same line and meet the same gate (2026-10-25, yolo-launch review D1-B). One whose launch
  started is no card here; a launch that stops is S4 or S5 as before.

- The skipper asks for claude-host through wharf-runs' `launcherlib.py`, the one home of the launcher
  rule that `rc-hosts` and `clock` use too; its answers are the same (a non-executable path, an empty
  or a failed answer: a bare `claude`), and the argv it builds is the library's.
- The skipper's `claude` starts through `claude-host` where wharf-runs' `rc-hosts --launcher claude`
  names one, as dispatch's runs do: skipper-ears S1 (2026-10-24) saw a bare `claude` under launchd hang
  before its first turn on the yard, its binary denied Full Disk Access, and every case pass through
  `claude-host`. No grant on the host, or a launcher that is not executable: a bare `claude`, as
  before. The runner asks once, inside its own deadline, and its sign-in probe goes through the same
  launcher; its log names which. The record's pid is then `claude-host`'s, with `claude` its child, so
  `stop()` signals the registry's `claude` when the record's pid is it or its parent, and
  `--stand-down` adds the session's own registry pid.
- The ask poll fetches a mirror only when origin's branches moved (costs S10, 2026-10-24): one
  `ls-remote --heads` per mirror, compared with its own heads, before the fetch it replaces most
  ticks. A failing ls-remote or fetch now raises, so the poll says the repo was skipped and carries
  its last rows; the fetch's failure used to pass unseen.
- spacesheep plans (spacesheep-tiers, 2026-10-24): the Talk backend answers one line where the plan has
  no Talk ("Talk needs spacesheep Pro", or "Talk is off for this account") and the next backend takes the
  ask; a `plan_required` refusal says the same; no CLI and no key is "no spacesheep on this Mac". The
  board and the ship pages log each publish and stop redeploying above helm's share of the account's
  24-hour cap, or on a cap refusal the server sent, until its retry; the board's crossing deploy carries the note
  in its header (a ship page holds without the marker), a resume redeploys though no card moved, and a hand-run
  `helm board --deploy` says the pause; the board's header names a
  plan without Talk; the SessionStart nudge is silent on one read in the last hour. A running `spacesheep stream` is checked
  against the plan and the server's list (CLI 1.31.0 keeps a refused stream running), else the page
  redeploys. The README's "spacesheep plans" says what each plan gets.
- The stall road's repo key is `helm/logbook-repo` (was `helm/inbox-repo`, no longer read): `inbox`
  names strangers' contacts only, and operational issues land in a project's logbook (the owner,
  2026-10-24).
- `stalls_tick.py` asks `dispatch --cap` for the run cap instead of carrying a copy of it (6 on the
  dispatch host since 2026-10-25; wharf-runs' CHANGELOG says why). The copy also gave the dispatch host's
  cap to any `wharf-runs/ssh` peer, where dispatch reads `wharf-runs/dispatch-host`.
- The skipper's rotation: while a ship needs it, a skipper 8 h old, or past 200k tokens of context
  (its last main-thread call, `<synthetic>` entries skipped) once an hour old, hands over at its first
  quiet pass — its session idle 10 minutes by the registry's status stamp, no question of its own open
  — by the daily hand-over's road: ships to the yard, the next start, open questions re-hailed. The
  24 h hand-over at 04:00 stays as the ceiling for a scope that is never quiet. One skipper per scope
  still: a relay finds its skipper by (host, scope), and a skipper runs no builds that would need to
  drain.
- Skippers run Opus 5.5 `high`, not Sonnet 5.5: their work is judgement on unspec'd questions, and
  the rotation keeps their runs short.
- The second landing review of skipper-modes-followups-2 (2026-10-24): `yield_branch_entry` replaces
  `drop_branch_entry`; a key-less entry is never popped by an unattended write, and on a branch with no
  sent task it is no mode; `helm mode --branch` resolves a relative `--repo` to its checkout and refuses a
  branch the checkout lacks; `bin/ask relay` keeps no mode in asks.json or the plan event when the read was
  torn.
- `skipper-run` drops every `DISPATCH_*` and `RUN_SEED_*` variable by prefix: its fixed list had missed
  `DISPATCH_MODE` and `DISPATCH_BRIEF`, so a skipper started from a dispatched run inherited both.
  `test_helm.sh`'s "no run variable either" case caught it when the suite ran inside a dispatched run;
  the case now hands the runner `DISPATCH_MODE`, `_SCREEN`, `_BRIEF`, `_HOST` and a `RUN_SEED_*` and
  sees each gone. `ASK_ACCOUNT`, `ASK_SESSION` and `SKIPPER_GEN` are still unset by name.
- The follow-ups' landing review, its smaller findings (2026-10-23): `helm mode --branch` keys every entry
  by its repo (`--repo`, else the cwd's checkout; outside one, refused); a key-less entry from before is
  read as a lowering only (`helmlib.LEGACY`); `drop_branch_entry` for a newer `dispatch --mode`;
  `branch_mode` ends in `under_ship` as `fire_mode` does; `task_mode` parses repos.json once and names a
  torn read (`TORN_WHERE`, `torn_read`) so no writer keeps it.

skipper-resilience S13a, three fixes before sitting A arms the yard's tick.
- An Orca that does not answer reaches the dead-man's switch: with the brake off, the third pass in a row
  whose Orca read went unanswered, on a host where some ship has an Orca Run, pings `deadman ping <host>
  --fail --why "orca unread: <what>"`, `<what>` in `stalls.ORCA_DEAD`'s fixed words (no run id, path or
  message leaves, K6); one or two such passes, no such ship, a warning Orca answered with, or one Run's
  task-list unread while another answered stay plain. The count is `orca-unread.json` in the tick's state
  dir, reset by a read pass or a braked one, kept by a pass that raises, and written only by a tick that
  pings (deadman installed, launchd's tick).
- The skipper clocks through a brake: the tick records each pass's sight of the studio brake
  (`brake-windows.json`, `helmlib.note_brake_pass`; launchd's tick only, before the stall road) on a yard
  with a lease or a skipper record, and
  `leaselib.lapsed`, `skipperlib.deaf`, the skipper pass's two start clocks (a take within 5 minutes, a
  yard-held ship its sidecar should have taken in 15), the crash-after-start clock and the stall road's unanswered-relay clock
  subtract the time inside a window, so the first pass after a release no longer hands over, stops or
  escalates a skipper that was only frozen. A window runs from the pass before the
  first braked one to the first pass after; one left open credits at most 10 minutes past its last
  braked pass. Recording the window was the smaller change: pushing each lease's `until` on would still
  leave the deaf rule's hail times to rewrite.
- The ping's reserved time: on a host whose tick pings, the stalls', wharf's and the skippers' passes run
  under ask poll's kill time less 40 s (`stalls_tick.ping_reserved`), and the ping's timeout is what is
  left of the kill when a pass overran anyway. The judge's own Orca reads keep their fixed timeouts (TODO.md). No yard set: every host's passes keep the kill time as before.

skipper-resilience S11, the yard's tick pings the dead-man's switch and holds under the studio brake.
- `helm tick` ends with `deadman ping <host>` (lighthouse's `bin/deadman`, through `helmlib.peer`) on a host
  some scope's `yard` names (`helmlib.yard_hosts`; a torn registry reads no yard): after the Orca read, wharf's
  pass and the skippers', so a tick killed at its deadline never pings and the yard goes silent. (An Orca that
  does not answer is a time-limited read, not a hang: the ping still goes, plain, and the Orca source is
  marked unread; S13a above makes the third such pass in a row a `--fail`.) A pass that raises first runs `deadman ping --fail --why "<one line>"`, then fails as before. A ping
  that fails or a deadman that is absent is one line, never the tick's failure; `ask poll` copies every
  deadman line but a plain ping's into the yard's launchd log. A tick run inside a session or by an
  unattended caller pings nothing (the stall road's caller rule), and says so in one line. `--dry-run`, `--status` and the
  switch ping nothing; no yard set (every scope today), nothing changes on any host.
- While wharf's `brake_refusal()` holds (`helmlib.brake_refusal()` loads it, so one rule): no Orca read
  (`stalls.judge(orca_held=)` says so on a card; no stall escalation closes, as an unread stall's absence
  says nothing), no wharf pass (it reads Orca), no skipper start or stop (`ensure_skippers(brake=)`: one
  `skippers: held` line where a scope is held, none otherwise), no retry, relaunch or relay of the tick's own
  (each waits, unspent: dispatch and the harness do not read the brake), and the ping is `--braked`. The brake is
  read at the tick's start, returned in its result (`brake`), and read again before wharf's and the skippers' passes. The brake gates a tick on any host, yard or not.

skipper-resilience S8, the stall road and the yard's tick.
- `ask poll` ticks on a host some scope's `yard` names, as on the laptop (`helmlib.yard_hosts`): wharf's
  pass, the skippers' pass and its own stalls. Off the laptop a torn registry is no tick, one line. With
  no yard set nothing changes on any host.
- Each host acts on its own store: the laptop still reads and judges a yard over ssh (the board shows its
  stalls; its records and live sessions are shared facts), but its tick acts on none of them
  (`stalls.self_judging()`, read in `stalls_tick.acted_elsewhere`), and on no peer's at all while the
  registry does not read (fail closed). A RELAYED run whose skipper is on a host with no road from here
  (a yard's to the laptop) is unknown there, never "skipper gone"; the laptop's board still judges it.
- The `github-issue` notify backend (`bin/ask`'s `notice()`; `surfaces.KNOWN["notify.*"]` and the schema
  know the word): an issue in the config's `helm/logbook-repo` (named `helm/inbox-repo` until 2026-10-24), its body led by `helm/mention`, labelled
  `stall`, through the core's `api()` and `token()` (`ASK_GH_API` replaces it with a program called as
  `gh api` is). It carries stalls only; an ask's banner is unchanged. Absent values are road `none`.
- `stalls_tick.escalate()` after the decisions, on a yard only: a raised stall first seen 10 minutes ago
  (never one raised to a live skipper, nor `braked`), a block of a ship the yard holds gated on a decision
  doc or a person's task whose deps are done, quiet 10 minutes, and a question on such a ship by S5's owner
  rule — the owner's (`helm skipper --escalate`, mode ask or dnd) after 10 minutes, the skipper's once 15
  minutes pass unanswered, one answered in its doc never — each one row in `escalations.jsonl` (`open`, `class-changed`, `closed`) and one
  issue per key: a class change a second issue naming the first, which is closed once the second is open;
  a key missing 10 minutes with every store read a comment and the issue closed; the same class back
  later its issue reopened. A failed open or close is tried once more; a config that gives no road is
  `unrouted`, re-checked each pass without a call. At most 5 issues a pass, none within a minute of the
  tick's kill time. `--dry-run` prints `would escalate` and when each is due. A guarded repo's issue
  and its comments name its class and host only. GitHub is called only from an armed tick of launchd's
  (no session, not `CLAUDE_UNATTENDED`), one at a time (a lock), while the registry and keel's guarded
  list read (`helmlib.guard_unread`), before the judge and after; any other tick says `would …`. A key is
  closed only where its source (runs, launches, Orca, skippers, the ship) was read. What the road
  could not deliver or settle is a `road` card on the board (`helm_render.road_cards`).
- After the finish review: a key closes only once missing 10 minutes and on two passes in a row, and a
  refused pass keeps that clock; a second class move carries every followed issue still open (`also`)
  and closes it; a close retried closes only what failed; the open's row is written before the issues
  it follows are closed; a card names the issue left open and a failed close's card ages out after 7
  days; a banner without osascript fails and the next backend is tried; one unreadable ship costs its
  own keys; a yard acts on its own store only; no `regatta/guarded` at all is "the guarded list did not
  read"; the judge without wharf-runs reads as nothing read; every road fault reaches the poll's stderr.
- After the second finish review: a stall back before a partial close's retry reopens its own issue
  (closed by the first try) and follows only what is still open; back after a close that left a
  followed issue open carries it, still carded; a refused pass writes the absences' clock under the
  road's lock, or not at all; a ship that raises half-way opens none of its keys and the pass names the
  error's class; a card for a new issue that never opened says so, with the issue still open beside it;
  a successful close is no fault line. The suite's in-process road case ran for the first time (bash 3.2
  had skipped it: an apostrophe in a heredoc inside `"$(…)"`); its expectations follow the two-miss rule.

skipper-resilience S7, `helm send`: a task handed to its scope's skipper.
- `helm send <blueprint.md | claude/branch> | --text "<task>" --repo R` (bin/sendlib.py): a committed,
  pushed blueprint, the one blueprint a handoff branch adds (`--blueprint` names one of several), or a
  brief `pickup seed --no-start` commits with its one-block blueprint; the blueprint rewritten to
  `skipper: scope` and `sent_by: <session>` (a --text block also its tier, model, effort) by one plumbing
  commit, pushed, and read back from origin; then `wharf apply --yard` over the yard's ssh alias with
  `--pinned`, `--laid-by`, and `--no-merge` when given. A repo in no scope, a scope with no yard (`scopes set <s> --yard`)
  and a torn registry are refused before anything is seeded or laid.
- The pickup: the yard's `helm skipper --status --json` polled every 30 s for 10 min — `PICKED UP … this
  session may close` (exit 0) or `NOT PICKED UP` (exit 3, the ship the yard's; 1 is only a crash); `--detach` returns at
  `LAID`. Under `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` or `CLAUDE_UNATTENDED` --detach is forced and
  `laid_by` is unattended. A yard that does not answer, or whose helm has no `helm send`, is refused
  before anything is seeded or rewritten; a lay that left nothing on the yard is `NOT LAID`, exit 5,
  and one whose first apply failed after the plan was saved goes on as laid, saying so.
- The listener, `helm send --listen PLAN [BLOCK]`: one pull of `helm skipper --line` after `--every` minutes
  (5), then exit; ends with the session's claude; `--release` kills it by its pid file; `--status`.
- `helm skipper --line PLAN [BLOCK]`: `<ship>/<block>: <status>, worker <alive|gone> N min; k questions open,
  with <holder>; lease gen g held by <holder>`, or `ended: launched #N | failed: … | raised to <owner> (…)`.
- The send on the plan: the yard's `helm send --mark` (fenced by the lease) gives each open task `sent_by`,
  `sent_at`; `leaselib.take` writes `picked_up_at`; `state()` derives `send` (`sent` | `picked up`) and
  leaves `status` to wharf; `skipperlib.needs` counts a task sent and not picked up; `--ships` names it.
  `--status --json` gives each ship its session and whether it lives.

skipper-resilience S5, the per-scope skipper.
- `helm skipper --start SCOPE [--dry-run]` and `--stop SCOPE [--why W]`, both refused under
  `CLAUDE_CODE_SESSION_ID`: a one-shot launchd job per start (`dev.regatta.helm.skipper-<scope>-<start id>`,
  RunAtLoad, no KeepAlive) around `screen -D -m -S skipper-<scope>`, every older label booted out and the
  screen quit first; `--stop` hands the ships back to the yard first.
- `libexec/skipper-run` → `bin/skipperlib.py run`: a login every repo of the scope allows (the anchor's
  pick, else a denying repo's), refused at once when not signed in (`claude auth status`) or the anchor
  stays untrusted; the scope's Talk page, the record `<host>-<scope>.json`, then `exec claude` with the fixed brief.
- The tick's pass after wharf's (`ensure_skippers`, armed only): a lapse or a deaf skipper handed to the
  yard, a start with no ship taken in 5 minutes failed, open questions re-hailed once per (question, gen),
  the 30-minute belt, the 04:00 hand-over, at most one start per scope; three failed starts are the stall
  class `skipper won't start`. `helm skipper --ships` says when nothing but the owner's blocks is open.
- `asklib.standing_skipper(host, scope)`; `resolve` and `ask_guard` take the run's scope's skipper first.
- The finish review's fixes: `--stop --dry-run` stops nothing; the runner deletes its plist first and
  refuses a stale or judged start; `CLAUDE_UNATTENDED=skipper`; `--start` over a live skipper stops it
  first; screens quit by pid; an `account allowed` crash is "could not tell"; `ask relay`'s ship event
  carries `doc` and `to`, so the re-hail names the doc where it is and the deaf rule charges only a
  question that woke the holder; re-hails go by `talk` or `file` only, retried when no road took them;
  escalation is marked on the ask; a start that took before its record went is `took`; the belt's
  idle mark is per start; the pass that logs a third failure starts no fourth; asklib's scope reader
  matches through the core's `scope_of_repo`.
- Round 2: `--start`/`--stop` and the tick's acting pass refuse `CLAUDE_UNATTENDED` and any process below a
  live session; one TAKE_WITHIN window (no 290 s gap) and a grace for a claude not yet registered; a
  scope is read through a registry key only (a glob took a worktree path); only Talk wakes a skipper —
  no Talk page refuses the start, a queued re-hail is a try, deafness counts Talk alone, a dialog
  (`waiting`) is deafness too; the runner logs to its own file; `helm skipper --escalate PLAN REF`
  (checked, stamps nothing); the stall carries the anchor, is guarded for a guarded or confidential
  scope and goes once no ship is live; the re-hail keeps the relay's reply flags and leaves a question
  relayed to another Mac alone; hand-backs are compare-and-swap (`leaselib.hand_back`); the tick's start
  evicts no recordless holder; a hand start's own failure is not one of the tick's three.
- Round 3: a relay goes to a scope skipper only for a ship its scope leases (read from skipper.json, no
  path), never a skipper's own; the tick's stops hand back only the record's session's ships; a claude
  that ends within 30 minutes of its start is a failed start though it took; questions held by mode
  ask or dnd (the task's or the plan's mode, then the ask's recorded one, as `ask answer` reads it;
  the re-hail tags the same) or answered in the doc are the owner's; a hand stop before the take
  ends that start; the start makes SCREENDIR; one bad record costs one scope; the
  stall class's read failure is a note; wharf relays a `skipper: scope` ship's Orca question by Talk
  to its skipper, else the board, never the file road.
- Its review: any end within 30 minutes of a start (a lapse, deafness, a sidecar that takes nothing,
  a crash) is a failed start; after three the tick tries once an hour; record_alive and --stop check the
  registry's procStart (UTC) against the pid's start; the runner refuses itself a minute inside
  TAKE_WITHIN; the tick's pass re-reads the kill time before each scope; choose_login tries the walk's
  other rows before refusing; a crashed `dispatch-rc trusted` is "could not tell"; the stall needs a ship
  that needs a skipper; `--escalate` checks and marks under the plan's lock.
- The finish review: a relay `resolve()` hands to the scope skipper for a run whose own skipper is gone never takes
  the file road (wharf's yard-held or lapsed scope ship goes to the board); a skipper's own relay
  writes no ship event; the re-hail tags the mode the question is judged in; session_ancestor checks
  the registry's procStart; a torn lease costs that ship's hand-back only, and a holder whose every
  hand-back failed is not stopped.

- The skipper-modes follow-ups (2026-10-23): a person's `helm mode` on a ship, set or clear, drops a
  refused blueprint mode (`mode_refused`); `helm mode --branch … --clear` no longer asks for a ship;
  branch-modes.json is written under `branch-modes.lock`; `helmlib.branch_override` is the branch read
  dispatch asks first; `task_mode` reads a torn registry as `ask`.

crosstalk S11b, the helm side of the lookout's fixes before arming (S7's review; S6's landing review 19–22).
- The tick runs on the laptop only, as the sweep: `poll_tick` returns on any other host.
- The board reads each peer's lookout cards over the stall cards' ssh road (a probe that finds the peer's
  core and runs its `keel lookout --status --json`), their why led by the host; once a peer answers armed, this
  Mac's card that only says that host's own lookout acts, on that host's branch, gives way to it. A
  disarmed peer replaces nothing, and a peer's own such card (about this Mac's branch) is never shown.
- A repo whose scan fails keeps the last poll's rows in `asks.json`, marked `carried`, and the file's
  `partial` names it, so the lookout keeps the keys it watches. A failed mirror clone is now a failed scan
  (one line), not an empty repo; a malformed doc skips that doc alone, and a row is carried by its repo's
  path (`src`), so a public twin's answered item never comes back.
- One deadline bounds the poll (`ASK_POLL_BUDGET`, 20 min, about 75 min before): each job gets what is
  left, capped by its own limit, none starts with under a minute left, and each child is offered its
  own kill time as `ASK_POLL_DEADLINE` (nothing reads it yet). `hail subs --fulfil` runs first, before the repos' scan.
- `sweep()` and `lookout_hail()` are one loop, `run_jobs`, with one absent-peer rule (`peer_tool`): an
  absent keel is one line naming every job it skips.

crosstalk S6, the tick lines.
- `ask poll` runs `keel lookout --if-due` and `hail subs --fulfil` on every host, outside
  `sweep()`'s laptop gate (F7; same scope as the sweep: not on a dry run or with `--repos`). An
  absent keel or hail is one line in the poll log; a failure in one stops neither the other nor the
  poll. helm's tick stays disarmed on the build Mac (`stalls.jsonl` is laptop-local).
- The board shows the lookout's open cards in Needs <owner> (doc's repo, branch, path and items, the
  why), read with `keel lookout --status --json`; none without keel or with a keel that lacks the flag.
- A guarded card drops its `ref` too (K6), and a lookout card's guard fails closed on a doc not in
  `repo@branch:path` form. hail's `(kept)` rows stay out of the poll log.
- keel: `lookout --status` takes `--json` (the one change outside helm): the cards and the runs;
  `--json` without `--status` refuses.

skipper-modes S1, S3b, S5 and its landing review.
- The skipper-modes landing review (2026-10-22): a ship's mode is a ceiling — `helm mode <ship> m`
  clears each task mode above it and says so; `helm mode --branch B [--repo R] [m] [--clear]`, the
  lowering verb for a run with no ship (`branch-modes.json`, read first by `branch_mode`, which with a
  repo skips another repo's same-named branch); `ask answer` takes the owner's route from no unattended
  caller and reads a shipless run's mode from the doc's ask.json; the board deploys only on a change,
  under a 240 s timeout; stalls' WAITING read takes the core's line, link lines after it and markup
  around it, and never a guarded repo's reply.
- Default-path change, intended (skipper-modes S1): every ASK line names the run's mode, ` — mode:
  default` when nobody set one.
- Landing on the mode's ladder (skipper-modes S3b): `helmlib.raise_refusal` — only the owner raises a
  mode, an unattended caller keeps or lowers it — in `helm mode` (`--clear` judged by the next source);
  `branch_mode` skips a run record with no `task_mode` (autofinish's own launch); the board's held
  card names the class of a landing held at a ready PR (`held_cards`, from `autofinished`); stalls'
  tick knows rule M.
- Skipper modes (S1, S5; docs/skipper-modes-2026-10-21.md): `mode` on a sent task —
  `helmlib.task_mode` (plan.json's task, its ship, DISPATCH_MODE a hint, the scope's `mode`, then
  `default`), `run_mode` (none for a session the owner types in), `branch_mode`; `helm mode <ship> [m]
  [--task T] [--clear]`; ask_guard's denial per mode; `ask relay` names the run's mode, `ask answer`
  refuses a skipper's answer in mode `ask`. The board: WAITING cards from both Macs (repo, "waiting
  on <owner>", a link; stalls' probe reads the last line only), a peer's permission prompts, course
  and GitHub links on ask cards, held dnd items in the owner's column; `ask poll` renders and deploys it.
- Suite time (2026-10-23): `tests/test_helm.sh` runs its old-names and new-names passes side by
  side, and `tests/check.sh` runs `test_ask` beside it, each printed whole in order; the `--hold`
  sidecar's two cases and the listener's parent poll for the state (`until_`) where fixed 3, 1.5 and
  0.5 s sleeps stood (the first `--hold` case waits out two passes, as the 3 s did); the `--renew`
  case drops its 1 s sleep (`until` is a float `now + TTL`). Cut short, both check.sh and test_helm's
  two passes end their suites and print what each wrote so far. All 1931 cases kept, plus one. Timed
  under load 20 to 160 on 10 cores (no quiet Mac that day): main's test_helm 15.7 min beside this one's
  12.2 at the same load; the whole check 7.5 min before (sequential, load 20), 7.4 to 8.0 after (load
  50 to 125). On a quiet Mac the check should take about its slower pass, some 1.7 min (from 4;
  not measured).
- issue-loop S29 (2026-12-20): `stalls_tick` attaches a `<!-- regatta-subject: {json} -->` line (`asklib.with_subject`,
  through `common.subject_mark`) to opened issues and non-closing follow-up comments (`Back on …`,
  `Stuck past the caps…`) for step stalls (`kind: "step"`, carrying `common.repo_key` rather than `repo_name`'s
  basename, `branch`, current 40-hex `tip` and `job_id` from `queue_job_id`), landing and lander/stuck-ship stalls
  (`kind: "landing"`, carrying `repo`, `branch` and 40-hex `tip`), open-fleet queue stalls (`kind: "queue"`,
  including `queue-account` and `after` cards), and standing/ship/deaf-skipper asks (`kind: "ask"`, carrying `repo`,
  `branch`, 40-hex `ask_head`, `ref` and `helmlib.doc_decisions`' 16-hex `hash`, recorded by `ask relay` as `ask_hash` in
  `ask.json` and plan events, preserved on `skipper_record` plans; `helmlib.public` strips it with the ask's private
  addresses, so the board's own `hash`, the question as it reads now, is untouched, and `ask` banners omit the subject line,
  with a `git show <ask_head>:<rel>` fallback for older records). Guarded, confidential-scope, scoped and unread-guard
  stalls and asks, and closing comments, write no subject line. Cases: `tests/stuck_cases.py` (`tests/test_stuck.sh`).
- The issues writer runs on the home of the registry's role `desk`, else `helm/issues-host`; elsewhere its loaded timer says one
  line and exits 0, where a line names the role.

## 0.2.0 — 2026-10-22

Public: the scrub.
- No owner, host, person or overlay path in the module's text. The owner is the core's
  `regatta/owner`; the people a human task waits on are `helm/people`; the laptop is
  `regatta/laptop`, the peers and the build box's run cap `wharf-runs/ssh`; the Talk service's URL
  and hosts are `helm/talk-url` and `helm/talk-hosts` (`config-keys`).
- `asklib.relayed_by_owner` and `owner_source` replace the owner-named pair; an old
  `relayed_by_*` name still resolves. Relay-log rows go to the core's log dir.
- The board's people columns are `Needs <owner>` and `Needs <second person>` (or `others`); its
  state's header is `needs_owner` and `owner`. Its buttons mark the pressed one with `data-on`.
- Without keel, the guarded list is the core's (registry and `regatta/guarded`), not a copy.
- The suites run on a synthetic config dir (`tests/config_fixture.sh`) and need no overlay.

## 0.1.0 — 2026-10-20

The module, moved in from the overlay (regatta-modules B12), private until its scrub.
- `ask`, `asklib.py`, `helmlib.py`, `helm_render.py`, `stalls.py`, `stalls_tick.py`, `surfaces.py`
  in `bin/`; `helm` in `libexec/`, run as `regatta helm` (C1: an installed Kubernetes `helm` would
  win a bare call); `ask_guard.py` and `talk_nudge.py` in `hooks/`; the two suites in `tests/`.
- The core is found by `lib/find_core.py`, every peer through `common.tool()`; an absent peer is a
  line (`tests/peers.sh`). G26: no usage-report, no session cost; no tier_check, no week line; no
  attention, the relay row by hand. wharf-runs' harness adapters are found beside its `harness`.
- `surfaces.json` defaults to the config dir's `helm/surfaces.json` (C3); its shape is
  `surfaces.schema.json`, held equal to `surfaces.KNOWN` by the check.
- The login registry defaults to the config dir's `lighthouse/accounts.json`.
- `install.sh`: `--check`, `--plist`, `--schedule` (the ask poll, every 5 min), `--remove`.
