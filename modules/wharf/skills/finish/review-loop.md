# The unattended review loop

Part of the finish skill (`SKILL.md` beside this file). Read at step 1 under `--unattended` when the review gate's merged list holds an S1, S2, S? or `WRONG` item; its last two parts also when `build-review carried` exits 0 or the review stops.

- **Unattended, the landing fixes what it can, and lands** (`--unattended`; landing-fixes-in-run,
  the owner, 2026-11-03: "why isn't the fix round part of the build?"). Until then a stop here left
  every finding for a fix round queued as a new `normal` build, hours behind the fleet, though one S1's
  fix was a reversible pick the reviewer had recommended and five S2s were mechanical. Now, when the
  merged list holds an S1, S2, S? or `WRONG` item, this run loops in itself — the build's loop
  (dispatch's build prompt), its verifier and its cap, `build-review cap <this worktree> --phase finish` — as round 1, then each
  round again:
  1. **Verify** before fixing anything: spawn one fresh `reviewer-high` with `model: "opus"` (neither of
     this round's reviewers, never this session), briefed with the worktree, the base `origin/<main>`,
     the branch's brief or the bundle's intent (what it asks for is intended) and those items alone,
     verbatim (an S? goes as S2), asking for one block per item in its own format, a refuted item
     included (never a cleared list), headed `file:line — [S1|S2|S3] <claim>`, the severity kept or
     lowered — give the verifier this shape verbatim, the head on one line and nothing above it in its block
     (no `Item <n>` line), then its three lines and any `fix:`, a blank line between blocks:

     ```
     path/to/file:12 — [S2] <claim>
     verdict: WRONG|OK-BUT|UNVERIFIABLE
     class: A|B|C|D
     evidence: <what was run or traced, and what it gave>
     ```

     `verdict: WRONG` only for a defect this branch's diff brings in, shown on its `evidence:`
     line by a concrete input or state traced through the code or reproduced by a scratch probe;
     `OK-BUT` for intended behaviour, a hardening or style wish, or a defect main already has;
     `UNVERIFIABLE` when no concrete failure can be shown. In every block, on the line right after its
     `verdict:` line, `class: A|B|C|D` — A a behaviour defect a user, a run or a reader would meet in normal
     use (a wrong result, a wrong action, a leak, a hang, a red main), B a latent or edge-case defect (a
     hardening, something that fails closed, an input no caller produces today, a message detail), C a trip of
     the repo's own publish gate or check line that the check itself would refuse, D text only (a comment, a
     docstring, a header, a doc's consistency). And for a `WRONG` whose fix needs a choice
     (two or more fixes that behave differently), in this shape: the `fix:` line names the options as
     `A) …; B) …`, then a line `➤ Recommended: <one of them>` and a line `Reversible: yes|no`, plain
     text. Its report goes to a file in the scratchpad, `<scratchpad>/verify-<n>.md`, `<n>` as review.md
     counts: name that absolute path in its brief and `rm -f` it before spawning (it writes the report there and
     hands back one line; once it ended, a hand-back whose first line says the write failed and that carries the report after that line is written over the file; else a non-empty file stands; else, the file missing or empty, a hand-back that holds a report (a verdict: block, the no-findings report, or for the code reviewer a JSON list, [] included) is written to the path; else the review did not land: spawn the agent again with no report path and write its final message to the path unless that too is an error, empty or one line (never write a one-line hand-back, an error or an empty reply as a report)). Its `WRONG` blocks with evidence are the real
     findings; an `UNVERIFIABLE` S1 is neither fixed nor landed past (no later review reads it): it holds
     the loop, below; the rest (`OK-BUT`, an `UNVERIFIABLE` S2) go into the step 10 report as not real,
     and nothing changes for them (an S3 may be fixed in passing, never counted).
  2. **Fix** each real finding and commit (step 8 curates the commits), as `build-review picks <the
     verifier's file> <this worktree>` reads them, one line each: `fix` — no choice, fix it; `take` — a
     choice whose `➤ Recommended:` pick this run takes: marked `Reversible: yes`, no conditional pick,
     none of keel's held classes (`DND_HOLDS`: money, a deletion, a public publish, a third party's
     answer) in what the pick does, read as `build-review`'s header says (framework overhead S13).
     A measured dollar figure and a delete of a test line both ask the skipper under handoff D1-C;
     `ask` (exit 6 when no line stops; S13) — a `Reversible: yes` pick naming a listed option, held only by
     its class or its condition: its skipper's to answer, never the owner's; `stop` (exit 5) — `Reversible:
     no` or unmarked, no pick, a pick naming no listed option: the stop below, once the rest is fixed.
     Defer each ask to the ask paragraph after 3: finish curation and the check before committing or relaying its
     D-item. Write each pick taken as `Taken unattended
     (the landing by <the launch's by>, <date>): <pick> — <file:line>: <the claim>` (the `by` in
     `autofinish.json`; e.g. `the landing by handed`) under a **Taken unattended** heading at the top of
     the step 10 report, which step 11.3 makes the PR body, and fix by it. An item of the branch's docs that
     stood at once (`Stood <date>: no skipper reached …`) goes under that heading too, by doc and D<n>.
  3. **Check** the committed fix through the PR as step 11.1–11.2 (`launch.md`): curate and rebase
     before its CI run, with the next review in parallel only when no ask or stop remains — except in the round
     at the cap, whose next review is the narrow round's: record the round (4) first, then step 6 (a review logged before the record reads
     as the round's own, and leaves the narrow round no fix to read). A CI with no verdict
     is waited for (check.md), never replaced by a local run. Fix what fails.
     **Asks after the checked fix.** For an ordinary round, once the rest is fixed, curation is complete and the
     check is green, write each ask as a D-item in the fix round's brief, recreating `docs/handoff/<today>-<topic>.md` if curation
     removed the seed brief (the stop's shape below, its title quoting the `ask` line's reason,
     `— a deletion (delete)`). Commit it with an `Ask: <the brief>#D<n>` trailer (helm's ask poll reads a brief's
     D-items only by that trailer, and stalls' asked exemption only from the poll), then relay it — helm's
     `bin/ask relay <the brief> D<n> --no-stand` (no skipper: S2's standing record files the card, and the flag
     keeps the pick from standing as recommended, since this run ends on it). Keep that path and D-item
     on the branch's tip: do not run curation or step 5's brief removal after relaying; go to 4 and the stop below.
     At the cap (7), use this commit/relay procedure after its already checked fix and recorded narrow round;
     fix nothing else and run no additional check, curation or round for the ask.
  4. **Record**: `build-review round <this worktree> --phase finish --verdicts <the verifier's file>
     --items <how many items it was given> --fixed <n> --left <n> --check green|red --reviewers <planned
     agents, comma-separated> --note '<S3s and refuted, counted; each pick taken>'` — `--phase finish` right after the worktree, once (the
     landing's allow rule names it so; the record is `build-review-finish.json`, never the build's,
     which `covers` reads); `--found 0` in place of `--verdicts` when the list held no S1, S2, S? or
     `WRONG` item. `the verifier's report does not read whole` (exit 2, nothing recorded) names each block and why:
     have the verifier restate it as that line says, never edit its report, then record again.
     With asks and no stop, once the rest is fixed and checked and the asks committed and relayed as above,
     end the recorded loop `--outcome asked --why 'D<n> asked of the skipper'` (its own end: helm's stalls and
     the lander read it as an ask, never a fix round owed). End on the stop's ⚠ block, its first line
     `⚠ step 1 — review: D<n> asked of the skipper` (autofinish-run reads it as G1r, the gate stalls' asked
     exemption reads), naming D<n> and the relay's line in place of a fix round's dispatch, as the `Redesign?`
     road's block does, then the line `bin/ask relay` prints. The answer starts the branch's next run; skip 5
     and all later landing steps in this run. Beside a stop, its held/cap road holds and its brief carries the
     relayed D<n> too.
  5. **Again**, the review as review.md runs it (plan, the named agents, `merge --phase finish`) then 1–4, while
     `build-review` grants a round: it refuses one (exit 4) once a round confirmed nothing with the check
     green and its review read the tip, or once a round's confirmed findings all sat below the bar
     (`wharf-runs/build-review-bar`, by default a confirmed S1 or S2 on a code path, docs and `tests/` left
     out) and their fixes touch only the paths those findings name, none on `autofinish_exclude` (the round's
     line says so: fix those in passing, in the round's own fix commit, which adds no round (fix here first, then
     file; backlog-flow R2), or record the unfixed ones as review.md ("Check every
     finding") routes a real edge left unfixed — `todo-md route`, then `todo-md file … --loop finish:<branch>`
     with the JSON keys it names, or no `TODO.md` line — and name them in the step 10 report as review.md says:
     filed, `next: desk` items; filing off, the **Not filed** list, then the clean end), and one past
     the cap (exit 3). Any other fix committed after a round's review is reviewed by one more round before a
     clean end, as in the build; at the cap only a tests-only move (a check fix) still ends clean.
  6. **The narrow round** (review-narrow-round, the owner's pick of 2026-11-08): at the cap, where `build-review`
     says one narrow round over the fix is granted (the capped round's real findings all fixed, its check green),
     run `build-review narrow <this worktree> --phase finish` and do what it prints: one more review, plan and
     merge `--phase finish` as each round, the reviewer briefed with the slice it prints and, when named, the code
     reviewer given `<the plan's level> <from>..<to>`, each told to judge that diff and the code it touches, nothing older, and
     given the capped round's findings it prints: one the slice leaves unfixed is a real finding; verify
     its items as in 1, fix nothing and run no new check (the fix tip's check is green), and record it as in 4 with
     `--fixed 0 --check green`. Nothing real: the clean end below. Anything real: step 7.
  7. **The cap's end** (review-economy S2, D4-B; framework-overhead S5, D4-C): after a narrow round that confirmed real
     findings, `build-review cap-action <this worktree> --phase finish`. `fix-and-land` (exit 0, by default:
     `wharf-runs/build-review-cap-action`): fix each line it prints as in 2 (a `take` written under **Taken
     unattended**) and nothing else (an S3 stays unfixed here: the end refuses its file), commit, check the fix green
     as in 3 with no review after it and no round recorded (none follows the cap's end), then
     `build-review end <this worktree> --phase finish
     --outcome fixed-at-cap --check green`; put the block it prints, **Fixed unreviewed at the cap** and its items,
     verbatim at the top of the step 10 report (step 11.3 makes it the PR body), and go on to step 2: this run lands,
     no fix round, no ⚠. A fix that leaves a finding's own file unmoved, moves code no finding names (bar a suite
     `covers` vouches past, never a runner, fixture or helper), touches an `autofinish_exclude` path or resolves a code conflict with main is refused by
     that end: end cap instead. **`fix-and-review`** (exit 0, the same key at `fix-and-land`, a finding naming an
     `autofinish_exclude` path): fix only its printed items as in 2, commit and check green as in 3, then run
     `build-review cap-action <this worktree> --phase finish --check green` to record the checked fix tip. Run
     `build-review narrow <this worktree> --phase finish`, following 6 over the range and findings it prints:
     one narrow review of this gated fix, in this same loop and run, with fresh verification, fixing nothing,
     recorded with `--fixed 0 --check green`. No real findings and no UNVERIFIABLE S1: end `--outcome clean`
     and continue to step 2; this run lands. Anything real, or the fix or review cannot be completed: end cap or
     held and take the stop below. No further fix, cap action or review follows this final round. A moved tip
     needs its own green check recorded again before the review; code outside the printed heads (bar a suite
     `covers` vouches past, or a conflict with main that `narrow` then names: read its whole resolution) refuses the grant. Never use `fixed-at-cap` for a gated fix.
     `ask` (exit 6: asks alone hold it and every row it read is an ask; framework overhead S13): fix nothing
     past the cap, commit and relay each ask using the ask paragraph after 3, then take 4's asked stop without
     recording another round; never end cap.
     `stop` (exit 5: the key says stop, a `stop` pick, an `ask` pick beside any other hold or row, an S1, a head
     naming no readable file, an UNVERIFIABLE S1 left, the vault, or narrow rounds off for a gated fix): the cap
     stands, with those findings left: `… --outcome cap`, the stop below, any ask committed and relayed using the
     ask paragraph after 3 and its D<n>
     named in the fix round's brief (build-review refuses an asked end there). Exit 3: do what its line says (no narrow round with real findings: the cap stands as well; an armed
     hit: end it diverging, the `Redesign?` road below). Any other exit: the cap stands, `… --outcome cap`.
  This loop is stuck-ships S5's fix round in the finish: `--phase finish` is its `source: finish` (a
  line `compare` counts on the build's row and `covers` never reads), its cap `build-review cap <this worktree> --phase finish` (1
  under 150 code and 400 test inserted lines (scaled `wharf/review-tiers`' `one`), otherwise the configured cap; the
  build's own; never a second loop). Past it (and its narrow round, where one ran) with findings left that the cap's end
  (7) did not land, the stop's fix round below is the one the tick dispatches
  (`autofinish-run lander round`, S3's road: one round, `--priority high --on here` with the lander's host-pin hop, the build's skipper
  carried, a ready PR held `lander-hold` until that round's own `pr ready`).
  Clean — a round found nothing real at the bar, the check green — `build-review end <this worktree> --phase
  finish --outcome clean`, and go on to step 2: this run lands, its picks named in the report. A choice it
  may not take: finish the round (the rest fixed, the check, the round recorded with `--left` counting
  it), then `build-review end <this worktree> --phase finish --outcome held --why '<the item>'` (an
  `UNVERIFIABLE` S1 left in the last round holds it the same way: `build-review` refuses that clean end); the cap
  with real findings left: `… --outcome cap`; either way, the stop below. Attended, nothing here changes:
  the owner is there to answer a choice.
  **A round that exits 5 is a `Redesign?`, never a fix round** (rabbit-holes S2): an armed divergence
  rule found the branch's count, build and landing rounds alike, not converging. Never repeat that round
  and fix nothing more. A branch holding no brief (a re-landing whose earlier step 5 removed it) first commits
  one, `docs/handoff/<today>-<topic>.md` carrying its last brief's `Steps:` and `Task:` lines (from `git log -1
  --diff-filter=D -p HEAD <branch>-raw --not origin/main -- 'docs/handoff/*-<topic>.md'`: step 8's backup
  where this host has it, this topic's brief only, never one main removed, as build-review's own reader takes it),
  so the answer's run can be dispatched; then `build-review redesign <this worktree> --phase finish` writes the `Redesign?`
  D-item from the evidence the round ref holds (A split and redo, B continue one more cap, C land as is;
  no `➤ Recommended:` line, so neither this run nor a skipper's yolo or dnd takes it: the owner's, D1-A)
  in the doc the branch's brief names, commits it and prints D<n>; then `build-review end <this worktree>
  --phase finish --outcome diverging --why 'D<n> redesign'` and relay it — helm's `bin/ask relay <doc>
  D<n>`. The stop's ⚠ block names D<n> and the relay's line in place of a fix round's brief and dispatch
  (no fix round is written or dispatched); build-review's gate holds every launch until the answer, which
  starts the branch's next run, and that run acts on it (dispatch's build prompt). Attended or not alike, bar one: where
  the round's line names `start` with `--go-on` (an attended review loop's hit), the user here answers it, by the command
  that line gives and their own words, and no D-item is written.
  When `redesign` prints `answered` (the owner answered this hit's item already and no build acted on it yet),
  end no record and relay nothing: the stop's ⚠ block says D<n> is answered and the branch's next build run
  acts on it.
  **A round that exits 6 lands and splits** (rabbit-holes S8, D11-B): the branch's second trip, or a loop after
  its first that did not fall, with none of D11's exceptions (an open S1, a live system, a `Reversible: no`
  choice: exit 5's road above). Never repeat that round and fix nothing more: `build-review split <this worktree>
  --phase finish` writes the round's open findings into the doc the branch's brief names as a new step and its
  `## Split from S<n> into S<m>` section, which owes a fresh architect's design pass, commits it and prints S<m>
  (a branch whose brief does not read, or a briefless one where a dispatched build may have stood, never gets exit 6:
  its trip is the owner's, exit 5; a typed branch with no brief and no live `Deployed:` record does get it, and `split`
  then refuses for want of a Course doc: take exit 5's road, `redesign` needing `--doc`); then `build-review end
  <this worktree> --phase finish --outcome land-split` and go on to step 2: this run lands, the report naming S<m>
  as the step that carries those findings. Where the trip round fixed anything, `end` prints a **Fixed unreviewed
  at the split** block: put it verbatim at the top of the step 10 report (step 11.3 makes it the PR body), as
  fixed-at-cap's block. A `round` refused with exit 6 (a split-road hit whose split is not written yet) takes the
  same road; where this round's own report holds an S1 or a `Reversible: no` choice, `round` exits 5 instead,
  the owner's road. A landing that meets a build's unwritten split has no recorded round of its own and exits 5:
  take the owner's Redesign? road above, never take over the build's split. `split --phase finish` and
  `end --phase finish --outcome land-split` refuse without a recorded round in this session's own finish loop.
  Should `split` refuse (it refuses with nothing written where `end` would), take exit 5's road. An armed first trip that is no exception continues
  by itself (the round says so, exit 0, one more cap): the loop goes on.
- **A split's findings are its step's, never this landing's** (rabbit-holes S8): where `build-review carried <this
  worktree>` exits 0 (a land-split ended the branch's step), give each round's verifier what it prints: a raised
  item one of those findings names, below S1, is `verdict: CARRIED` (the split's step's, which owes its design
  pass), never fixed here; a finding about the landed fix of a carried item is this landing's. An S1 is never carried: `build-review` reads a CARRIED S1, or a CARRIED block where no
  split stands, as `WRONG`.
- **A review stop hands on its fix round, never a plain build** (unattended, the same step): before
  the ⚠ block, commit the fix round's brief on the branch — `docs/handoff/<today>-<topic>.md`, the
  topic the branch's own (dispatch finds the brief by it), the build's own `Tier:` line in it (without one the round
  reads as no tier's: a principal build's then loses its rules), its `Steps:` and `Ship:` lines where it has them, as written, and
  beside a `Built in:` line that one and its `Review:` line too (without them a ship step's round is told nothing of its step), a `## Fix round <date>` section appended
  when that file is the seed brief itself, and the brief's last `#` or `##` section either way (each D-item in `agents/architect.md`'s `- **D<n> — …**` line shape, inside that section or under a `## D-list` right after it), so dispatch reads the round as one whose landing was asked already and hands it over whatever the landing switch says (framework-overhead S11) — holding each real finding left, verbatim from the
  verifier's report, each choice left as a D-item (its options as `- A — …` bullets, the trade-offs table
  under them, a row per option led by its letter alone, `Reversible:`, `➤ Recommended:`, an empty
  `➤ Answer:`; the shape in `agents/architect.md`) and the picks this run took. Then the first **Do this now** block holds one line, that round's
  dispatch, at the landing's own priority (`priority` in `autofinish.json`), else `high`:
  `<dispatch's path> <branch> --repo <the primary checkout> --priority <it>` — a finish ranks ahead of
  a build of the same priority, and its fix round is the finish's tail, so never a plain `normal`
  dispatch that waits behind the fleet's builds. The launcher's line, for a fix made by hand instead, goes
  in a second **Do this now** block of its own, headed as the alternative: a block is pasted whole, so never
  both lines in one (the landing review: pasting one block ran the fix round and a second landing at once). `autofinish-run` puts the same dispatch line on the PR (`fix_round_line`),
  and helm's G1r card names it.
