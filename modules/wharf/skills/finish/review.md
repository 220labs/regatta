# The review gate

Part of the finish skill (`SKILL.md` beside this file). Read when the review starts, never ahead: `build-review covers` does
not vouch for the change (step 1, or 11.1–11.2 when it no longer does after the rebase): two reviews in
parallel, then one merged list.

- **Plan.** `review-gate plan` (in the worktree) counts inserted code and test lines
  against `main` and reads the week. It names the reviewer agent (`reviewer-high`, or
  `reviewer` at xhigh for 1,500+ code or 4,000+ test lines by default or where the project has its own) and the
  arguments for the `code-reviewer` agent's `/code-review` run. A `⚠` line means the size
  is a guess: run it from the branch's worktree. A review its row in `settings/models.json`
  turns off prints `not spawned`: spawn only the other. `plan refused` (a bad table, a stray
  `GATE_*` variable): fix what it names, or run both as above and say so in the report.
  The small lane names one reviewer under 150 code and 400 test inserted lines off classes 1 and 2.
  Spawn only the named agents; write `[]` as the code-review report when that lane omits it.
  A principal build (the owner marked it principal: pass `--principal`; a branch whose brief names a
  principal tier is found without it) prints `principal:`: read `<this skill's base directory>/principal.md` now, in full, and follow it —
  never spawn a lower tier for a principal build.
- **Spawn the planned agents in one message.** The reviewer with `model: "opus"`, or `"fable"` where the
  project's own rules put an area this branch touched on Fable — never `inherit`, or a
  session that ran on Sonnet reviews its own work at Sonnet. Brief it with the branch, the
  worktree path and the intent in a few lines; its slice is `git diff main...HEAD` and the
  files that diff touches. The code reviewer with `model: "opus"`; brief: the worktree path
  and the plan's arguments, nothing else. Both read the diff, not this conversation, which
  is why this costs less than reviewing here.
  Each brief also names **its report path**: an absolute file of its own in the session scratchpad,
  never in a worktree (`<scratchpad>/review-<n>-reviewer.md` and `<scratchpad>/review-<n>-code-review.md`, `<n>`
  counting every review this session ran, never reused; `rm -f` each path before its agent is spawned). The agent writes its whole report there and hands back one line, its count and the path
  (its agent file says how), so a report enters this session's context once, when the merge prints it, never
  as the hand-back and again as a write (finish-spine-5k: a median report is about 2.8k tokens).
- **Merge.** Once both agents have ended, read each hand-back: a hand-back whose first line says the write failed and that carries the report after that line is written over the file; else a non-empty file stands; else, the file missing or empty, a hand-back that holds a report (a verdict: block, the no-findings report, or for the code reviewer a JSON list, [] included) is written to the path; else the review did not land: spawn the agent again with no report path and write its final message to the path unless that too is an error, empty or one line (never write a one-line hand-back, an error or an empty reply as a report) (the path was removed before spawning, so a file there is this round's). Then run
  `review-gate merge --phase finish --reviewer <file> --code-review <file>` with a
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
