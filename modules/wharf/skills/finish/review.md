# The review gate

Part of the finish skill (`SKILL.md` beside this file). Read when the review starts, never ahead: `build-review covers` does
not vouch for the change (step 1, or 11.1–11.2 when it no longer does after the rebase): route through
`landing-review`, or run today's two reviews in parallel and one merged list.

- **Vendor landing route?** Once `build-review covers` says no, run
  `build-review landing-review <this worktree> --base origin/<main>` (reads `wharf-runs/landing-reviewer`,
  `claude` by default):
  - **exit 1** with a `claude: …` line: run today's review below (plan, agents, merge); a failure inside the verb
    with the key at `claude` answers so too. Exit 1 without that line is a crash, not a verdict
    (an import-time one the verb cannot catch): read the key (`regatta limit get wharf-runs/landing-reviewer`, this
    host's row, whatever the command's exit; never with `--project`, which asks the crashed build-review). No row for
    this host, or a traceback: treat it as exit 3 (a `?` row is a peer that did not answer: ignore it). The row may hold
    several `<project>:<reviewer>` words: this project's own (the main checkout's folder name in lower case) decides,
    else `*:`'s, else `claude`. At `claude`, run today's review as before this road, and name the crash in the report;
    else treat it as exit 3.
  - **exit 0** (`vendor <cli>: …`): write the landing's intent (a few lines) to a file in the session
    scratchpad, run `build-review landing-review <this worktree> --base origin/<main> --write --intent <file>`
    (commits the `## Fix round` brief with `Review: landing <cli> <tip>` and prints its dispatch line),
    then push the branch. **Attended:** run the printed dispatch line and end with the `⏳` line naming
    the vendor landing review round. **Unattended:** run
    `build-review end <this worktree> --phase finish --outcome held --why "vendor landing review round owed: <cli>"`
    (a held finish end with 0 rounds is accepted, and that end is what fires the PR's fix-round line,
    helm's card and the lander's round, unless the branch's one lander round is spent: exit 5 below), then stop
    with a `⚠ step 1` line naming the vendor landing review (reads as `G1r`).
  - **exit 5** (`owed <cli>: …`): this code's round is already written and not run yet; never write or
    dispatch a second one. **Attended:** run the line's dispatch only if `dispatch --queue` lacks the branch,
    and end with the `⏳` line naming the round. **Unattended:** as exit 0's unattended branch, run
    `build-review end <this worktree> --phase finish --outcome held --why "vendor landing review round owed: <cli>"`
    (the lander sends one round per branch: where that one is spent, it answers stuck and sends none, and the
    owner's own `/finish` meets this exit attended), then stop with a `⚠ step 1` line naming the vendor landing
    review (`G1r`).
  - **exit 3** (`held: …`): stop with the hold (`⚠ step 1` quoting the hold — a vendor already read this
    code and no clean loop is credited, a standing hit or Cap park item, or a read that failed; never dispatch
    a second round on the same code or fall back to today's review). Name the unblock in that line: a new
    commit that changes the code (a fix the hold names, then `/finish` again), answering the standing item, or
    the owner setting `wharf-runs/landing-reviewer` back to `claude` for today's review. A crash (`could not
    judge (<error>)`, or exit 1 with a traceback) is build-review broken here: none of those clears it; name
    the error, fix `bin/build-review` (or wait for main's fix), then `/finish` again.
  - **exit 2** (`refused: …`): say what it refused (uncommitted work, a branch off `claude/*`), fix that,
    and ask again; it is asked only once the key names a vendor (bar a path that is no git checkout, which names no
    project to read the key for, and an `--intent` file that does not read: write it again as UTF-8).
  - **exit 4** (`covered: …`): read `covered.md` and follow it.

- **Plan.** `review-gate plan` (in the worktree) counts inserted code and test lines
  against `origin/main` (local `main` where there is none) and reads the week. It names the reviewer agent (`reviewer-high`, or
  `reviewer` at xhigh for 1,500+ code or 4,000+ test lines by default or where the project has its own) and the
  arguments for the `code-reviewer` agent's `/code-review` run. A `⚠` line means the size
  is unknown, so the review is the full one: run it from the branch's worktree (a binary diff stays unknown). A review its row in `settings/models.json`
  or the limit `wharf/review-readers` turns off prints `not spawned`: spawn only the other (a dropped reviewer's report
  is the one line `NO_FINDINGS`). `plan refused` (a bad table, a stray
  `GATE_*` variable): fix what it names, or run both as above and say so in the report.
  The small lane names one reviewer under 150 code and 400 test inserted lines off classes 1 and 2.
  Spawn only the named agents; write `[]` as the code-review report when that lane omits it.
  A principal build (the owner marked it principal: pass `--principal`; a branch whose brief names a
  principal tier is found without it) prints `principal:`: read `<this skill's base directory>/principal.md` now, in full, and follow it —
  never spawn a lower tier for a principal build.
- **Spawn the planned agents in one message.** The reviewer with `model: "opus"`, or `"fable"` where the
  project's own rules put an area this branch touched on Fable — never `inherit`, or a
  session that ran on Sonnet reviews its own work at Sonnet. Brief it with the branch, the
  worktree path and the intent in a few lines; its slice is `git diff origin/<main>...HEAD`
  (`<main>...HEAD` where there is no origin ref), the range the plan sized, and the
  files that diff touches. The code reviewer with `model: "opus"`; brief: the worktree path
  and the plan's arguments, nothing else. Both read the diff, not this conversation, which
  is why this costs less than reviewing here.
  Each brief also names **its report path**: an absolute file of its own in the session scratchpad,
  never in a worktree (`<scratchpad>/review-<n>-reviewer.md` and `<scratchpad>/review-<n>-code-review.md`, `<n>`
  counting every review this session ran, never reused; `rm -f` each path before its agent is spawned). The agent writes its whole report there and hands back one line, its count and the path
  (its agent file says how), so a report enters this session's context once, when the merge prints it, never
  as the hand-back and again as a write (finish-spine-5k: a median report is about 2.8k tokens).
- **Merge.** Once both agents have ended, read each hand-back: a hand-back whose first line says the write failed and that carries the report after that line is written over the file; else a non-empty file stands; else, the file missing or empty, a hand-back that holds a report (a verdict: block, the no-findings report, or for the code reviewer a JSON list, [] included) is written to the path; else the review did not land: spawn the agent again with no report path and write its final message to the path unless that too is an error, empty or one line (never write a one-line hand-back, an error or an empty reply as a report) (the path was removed before spawning, so a file there is this round's). Then run
  `review-gate merge --phase finish --reviewer <file> --code-review <file>` (plus `--principal` where the
  plan took it, so the line's review road is the one planned) with a
  Bash timeout of 600000 (its model call stops at 7 minutes). It prints one list,
  duplicates merged and sorted by severity, S1 first, with a `⚠` on any cited file:line
  that does not exist. It never fails the step: a `⚠` line at the top says what it could not
  do, and then both reports are read in full instead; so does no output at all (the log line it writes:
  about.md).
  Pass `--base <ref>` when the branch is not against `main`.
- **Check every finding against the code before fixing it**: the merge sorts, it does not
  judge (D5). A `/code-review` finding carries no evidence line, and the skill raised about
  2.4 false findings a run on the bench. Fix every real S1, S2 and `WRONG` now, and fix here first a real edge of
  size xs or s in a file this branch changed, in the same fix commit (fix here first, then file: 82% of
  review-filed bugs named a file their own branch changed; backlog-flow R1-R2, 2026-12-18); real edges
  left unfixed are routed through `todo-md route <this worktree>`: on `issues <dest>`, exit 0, write
  confirmed class A and B defects as one JSON list in the scratchpad, each object carrying `finding`, `where`,
  `found` naming this branch and the landing review, `class` `A|B`, `size` `xs|s|m|l`, `auto` `yes` or
  `no — <why>`, `reversible` `yes|no|unknown`, `done_means`, `key`, `body` of about 45 lines at most (the
  whole issue, its 9 head lines included, is held to 60 lines and 4,000 characters), and optional `more` for
  longer evidence, and run `todo-md file <this worktree> --json <file> --loop finish:<branch>`, which files at
  most `wharf/bug-file-max` quiet issues for the loop, class A first, and lists the rest one line each in one
  comment on its first, an `outbox` receipt counting as recorded and class C, class D and refuted items never
  filed; on `todo <why>`, exit 1, no `TODO.md` line, as before this road. Name them in the step 10 report,
  each as `next: desk — issue [<key>] checked: todo-md file → filed` (or its `outbox <op>` receipt) where filed
  (after a `seen again` line, cite the key it names: the open bug the finding went onto as a comment), and where
  filing is off under their own **Not filed (filing off here):** list, never the carried one, which takes only an
  item something moves (issue loop S4 keeps them off `TODO.md`); the rest (refuted, `OK-BUT`) are listed
  there as not real, and anything left unresolved is an open item for step 4.
- **Unattended, with an S1, S2, S? or `WRONG` item in the merged list**, the landing fixes what it can and
  lands: read `<this skill's base directory>/review-loop.md` now, in full, and follow it — its loop and cap, a split's carried
  findings (`build-review carried <this worktree>` exits 0) and a review stop's fix round. Attended,
  nothing there applies: the owner is there to answer a choice.
