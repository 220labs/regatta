---
name: finish
description: "End-of-session wrap-up — run the project's check, clean up test state, learnings into the right home — then curate this claude/* branch into clean history and, once no open items remain, launch it automatically through GitHub: pushed, readied as a pull request and merged on every host unless the landing ladder holds it; --local merges into local main instead (offline). Invoke it yourself only in a main session (never a subagent) when the owner's own message asked to finish, land or launch this work, or when a chain the owner started reaches its end with the check green (memo's After-Save rule) — never because the work merely looks done"
effort: medium
---

Finish the current `claude/*` branch — rule: git-workflow. $ARGUMENTS

This file is the spine: every step in run order, every gate, in short. Each step's whole text, and each branch,
is a file beside it in this skill's base directory; a file named after its condition means: read it then, in full,
and follow it. **Open a step's file when the run reaches that step, never ahead** (a run that stops earlier never
pays for it), once the gate before it passes, one Read call per file: a `cat` of two is cut. After a compaction
this file is attached again, those files are not: before the next step, read again each one this run is following —
the current step's, `unattended.md` under `--unattended`, `review.md` and `review-loop.md` partway through the
review, `stops.md` before ending a stop, any other its road named.

**Where the tools are.** A bare tool name in a command (`pr`, `check`, …) is the peer module's file in the
regatta checkout, as `regatta which <name>` prints it (`regatta` is `<home>/modules/regatta/bin/regatta`, `<home>` the first
line of the regatta config dir's `home` file); no home file: `no-home.md`. `<OWNER>` is the core's
`regatta/owner`, upper-cased (none: a line starts at its second word). "The other Mac" is any host but
`regatta/laptop` (`scutil --get LocalHostName`, lower-cased; `hostname -s` off a Mac).

**Every PR or issue number is a link with its summary, in every message of this run** — a
progress line ("waiting on its CI"), the shipped line, a held or carried PR, a filed bug:
`[<repo>#<N> (<summary>)](https://github.com/<owner>/<repo>/pull/<N>)`, an issue's URL ending
`/issues/<N>`. Never `PR #N`, `#N`, a bare `<repo>#N`, nor `[<repo>#N](…)` with no summary. The
Stop gate reads the whole turn and refuses each, and step 10's preflight cannot clear one an
earlier message already sent.

**An agent may run it — on the owner's word, never its own** (D8): when the owner's message said finish, land or
launch, or a chain the owner started ends green; never on "ship it", from a subagent, or because the work merely
looks done. Starting a `/finish` in another repo is no part of it. The reasons (and `effort: medium`): `about.md`.

**Arguments.** A branch (flags aside, ONE word — `claude/…`, `#N`/`prN` or a topic — that `pickup show '<word>'`
resolves to exactly one open branch; anything longer is free text) or `--merge`: name the branch in your first line,
read `other-branch.md` now, in full, and follow it. **`--unattended`** (alone or with `--yolo`, `--dnd`, `--hold`,
`--merge`, `--from=<host>`): read `unattended.md` now, in full, and follow it — its first act comes before step 0.
**`--here`**, or a `hooks/cold_prompt.py` context line handing this `/finish` to the launcher: `here.md`.

**Project override first.** If the project has its own `/finish` —
`.claude/commands/finish.md` or `.claude/skills/finish/SKILL.md` in the project — that file is
authoritative: read it in full now and follow it instead of this one.

**The session contract.** Read the `## Session contract` heading in the project's `AGENTS.md`
(else `CLAUDE.md`). It names:

- `check:` the read-only command this wrap-up must see pass. None named: say so in the report, an open item.
- `live:` what live system runs *deployed* state and the command that shows drift — or `none`.
- `learnings:` where each kind of finding goes in this project.
- `open-items:` where open items are recorded (default: `TODO.md` — plus quiet `bug` issues
  through `todo-md file`, cited `issue [<key>]`, where `todo-md route <this worktree>` says
  `issues` — and any heading matching `open|still manual`).

Three phases. Getting past step 4's open-items gate **is** the approval: Phase 3 launches with no further pause.

**Nothing to finish?** On `main`, no owned `claude/*` branch or worktree, `$ARGUMENTS` naming no branch:
`nothing-to-finish.md`, then stop.

**The closing line.** Every completed `/finish` — the no-op path and Phase 3's report alike — ends
with exactly one of these two lines, on its own, in upper case, as the very last thing
said:

- Nothing actionable remains — no open items, no suggestion, no manual step owed:
  `✅ <OWNER>, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING.`
- Everything is merged and nothing is *owed*, but there is a suggestion, an idea for later
  or a question left with the owner, written out just above the line:
  `✅ <OWNER>, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.`

Never use the first line when the second applies — a manual step the owner still owes counts as
a note, so it takes the second line. A ⚠ stop is not a finished session and gets neither.
A ⚠ stop's reply, sent before step 10 too, is drafted and preflighted as step 10 says.
A turn ending while its own work runs on (the reviewers, the check): `closing.md`.
**A ⚠ stop** — any gate below that stops this run, attended or not: when one does, read `stops.md` in full and follow it.
**On a Remote Control host** (`$CLAUDE_CODE_ENTRYPOINT` is `sdk-cli`): `rc-slot.md`, one line above the closing line.

## Phase 1 — Wrap up the session

**Order on every road (framework overhead S7):** the wrap-up (steps 2–5), curation and its proofs (6–9) and the
rebase (11.1) come before the last whole review; step 1 names the gates, never a review of the raw branch.

**A build already prepared this tip** (`<git dir>/claude/landing-ready.json` names this branch, or
`<git dir>/claude/build-review.json` holds a `preparation` key (read either with Read), or a prepared spawn's
`.review` sits on the tip with no brief beside it): read `prepared.md` now, in full, and follow it before step 0; its
parts add to steps 0 and 5 and replace the ordinary text of steps 8, 9 and 11.2.

0. **⚠ Gate — this session owns the checkout.** `cat "$(git rev-parse --git-dir)/claude/owner.json"`
   must name this session. If another session holds it, curating would rewrite history under
   that session: warn the owner and stop. Also `git worktree list`: a worktree branched from this
   one shares its history — mention it. Before any fetch or rebase, record the branch and its accepted hand-over
   commit (`git rev-parse HEAD`) in this finish's scratch record (`curate.md`, step 0's baseline); never from a
   fetched ref.

Read the whole branch first — it is the session's record:
`git log --reverse --format='%h %s%n%b' main..HEAD` and `git diff --stat main...HEAD`.
Every `wip(no-summary)` / `wip: changes between turns` commit: `git show` it, the diff is
the summary. Commits whose `Claude-Session:` trailer isn't this session's are another
session's work sharing the branch — note them; they're reported separately.

1. **Check, then review, on the tip that will land.** Before step 2: a `live:` system, `live.md`'s step 1 part;
   where `pr route` prints anything but a `route: pr` line, `vault.md` (its review then; its check is knowledge-commit's). When the check starts (after the road's rebase: 11.1 or `local.md`'s),
   read `check-road.md` in full and follow it: CI by default, plain `check <this worktree>` where the repo has no CI,
   CI's run at step 11.2. It passes only with exit 0 and a summary ending `DONE <n>/<n>` (`SKIP`, `PASSED` pass).
   Step 11.3 cannot launch until the check passes and the review is clean. Unattended: `unattended.md`'s
   step 1 part starts and polls it. Anything but plain passes (a red, `ABSENT`, `UNRUN`, `not run on this host`, a
   killed script, `no private word list`): read `check.md` now, in full, and follow it before calling the check
   failed.

   Then **the review gate** (docs/record/review-gate-2026-10-02.md): commit any fix first, `git fetch -q origin`,
   `build-review covers <this worktree> --base origin/<main>`. Exit 0 (`covered: …`): `covered.md`. Otherwise,
   when the review starts, read `review.md` in full and follow it — the named agents in one message,
   each writing its report to a file, the merge, every finding checked against the code, every real S1, S2 and
   `WRONG` fixed now and, unattended, the fix loop. Skip the review only when the diff changes no code or config
   (prose only), and say so — never in the vault.

Steps 2–5 in full: `wrap-up.md`; read it as step 2 starts.

2. **Does every new behaviour have a test case?** One with no case is an open item for step 4.

3. **Learnings go into the repo**, routed by the contract's `learnings:` and the "Where a learning goes" table
   (rule: engineering): the project's homes, `/promote`, `/share`, a check or hook for a correction given twice.

4. **⚠ Gate — no open items left.** Unattended, a done build handed to its landing: `unattended.md`'s step 4 part
   first. Then `keel landing`: nonzero (a `stop doc:` line too) — `open-steps.md`.
   An open step is an open item. List: this session's asks, the repo's open sections (`open-items:`),
   auto-memory notes saying "still open", and every line
   `paste-paths` prints for the dated docs the branch changed. A finding a land-split carried (`build-review
   carried <this worktree>` exits 0) is no open item unless it is an S1. Empty: say "No open items". Not empty:
   **stop here, before Phase 2**: read `open-items.md` now, in full, and follow it.

   **Nothing to launch** (`git rev-list --count main..HEAD` is 0 or all `Seed:` commits, `git status --porcelain`
   empty): `nothing-to-launch.md` — steps 5–11 are skipped.

5. **Commit the wrap-up** as one checkpoint: `git add -A && git commit -F <scratchpad>/commit-summary.md`. A
   `docs/handoff/` brief and its `.review` or `.save` go first, as `wrap-up.md` says. Local work accepted here:
   record its tip as step 0 did. Then take in what GitHub has: `git fetch -q origin <branch>`; if
   `git merge-base --is-ancestor origin/<branch> HEAD` fails, `keel pull <memo>` (a memo) or
   `git rebase origin/<branch>`, and act on those answers before step 6. A D-list record the branch adds or
   changes: `review-stamp.md`.

## Phase 2 — Curate history

Steps 6–9 in full: `curate.md`; read it as step 6 starts, past step 4's gate.

6. `touch "$(git rev-parse --git-dir)/claude/finishing"` — the checkpoint hook stands down. **If this `/finish`
   is abandoned from here on, `rm` that marker.** Then `keel landing` once more; any exit but 0: `open-steps.md`'s
   step 6 part, before step 7.

7. **Plan the final commits**: one change per commit in the repo's style (`Area: what changed`), docs with the
   change they document, tooling on its own, copy-only changes in their own commit.

8. **Back up, then rebuild** (a retained prepared build: `prepared.md`'s step 8 part instead). First
   `pr strays --forget-prepared`, then:
   ```bash
   git branch -f "$(git branch --show-current)-raw" HEAD
   git reset --soft "$(git merge-base main HEAD)" && git reset -q
   # per planned commit:
   git add <paths> && git commit -F <msgfile>
   ```
   Messages: subject + why, **no prompts**, a `Deployed:` trailer where a live system is involved, the
   Co-Authored-By trailer. **Never reset to `origin/main`.** Redo from `git reset -q --hard <branch>-raw`, skipping
   the backup line.

9. **Prove nothing changed**: `git diff <branch>-raw HEAD` prints nothing (retained: `prepared.md`'s step 9 part).
   **Then nothing of main's undone**: `git fetch -q origin && pr strays` (`pr strays --local` alone, no fetch, for
   `/finish --local` or forge `none`) prints `strays: none`; a list: redo step 8.
   **Then, where the repo has a public twin, the curated messages publishable** (helloworld S7):
   ```bash
   core="$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home" 2>/dev/null)"
   if hw="$(python3 "$core/modules/regatta/bin/regatta" which helloworld 2>/dev/null)"; then
     python3 "$hw" check-message --range origin/main..HEAD --repo "$PWD"
   else echo "message scan skipped: no helloworld"; fi
   ```
   (`main..HEAD` for `/finish --local` and forge `none`; a sibling repo's: `--repo <its worktree>`.) Quote its
   last line in the report. **Exit 1 or 2 stops here**, attended or not: `message-scan.md`.

## Phase 3 — Report and merge

10. Draft the complete final reply in a UTF-8 file in the session scratchpad, and read `report.md` at this step (or as a ⚠ stop drafts), in
   full, and follow it — the closing line by what is still owed, each field, every line the report must include.
   Start from this template, every `<…>` field replaced, empty optional lines omitted; stops and refusals too:

   <!-- finish-report-template -->
   ```markdown
   <DO_THIS_NOW_BLOCK>
   <OUTCOME>

   <SHIP_EMOJI> **Shipped:** [<repo>#<N> (<summary>)](https://github.com/<owner>/<repo>/pull/<N>) — <merged | readied, automerge running>

   Check: <CHECK_RESULT>
   Learnings: <LEARNINGS>

   **Open items carried forward:**
   <OPEN_ITEMS>

   <CLOSING_LINE>
   ```

   Write it with the Write tool, then preflight it in the session itself until exit 0 with no output (exit 2, it could not check: `report.md`), `<draft>`
   its absolute path:

   <!-- finish-report-preflight -->
   ```bash
   paste-paths --check-reply <draft>
   ```

   After step 11, put the launch's result in the draft, preflight it again, and send it unchanged as the last
   message. Commits from another session are a reason to pause and ask before merging. Everything else is
   reporting, not a gate: go straight on to step 11 in the same turn. The vault launches by `vault.md`.

11. **Launch it — automatic, no approval pause, on every host.** Read `launch.md` at this
    step, in full, and follow it (11.1–11.4). Without GitHub (`pr status` says the forge is `none` or `git`) or
    for `/finish --local`: `local.md` in place of 11.1–11.4.

    1. `git fetch -q origin && git rebase origin/main`; resolve a conflict here on the branch, never on `main`,
       and never merge main into a ready branch. `keel merge-driver --recount <this worktree> origin/main` where
       keel has it. A build's review covered the change: `covered.md`'s step 11.1 part.
    2. **Push** with the named lease (`--force-with-lease=refs/heads/<branch>:<tip>`) after the containment proof
       (a fail: stop, `rm` the `finishing` marker, back to step 5), the PR held (a ready PR or a `hold` label:
       `holds.md`). Then `check <this worktree> --ci --ci-full --ci-no-merge --out <dir>` beside step 1's review gate;
       red: fix, commit, rebase, repeat until both pass; no other push before `pr ready`.
    3. `pr ready --body-file <report>` (`--hold` in this `/finish`'s arguments: `pr ready --hold --body-file
       <report>`, then no 11.4).
    4. **On every host** (never-block S2: the other Mac's yes is retired) — the owner's
       `/finish` (typed, or asked for: "An agent may run it" above), or a launch the ladder did not hold, and the
       gate are the approval; `--hold` (11.3) is the only stop: `bin/pr merge`, then `carried.py <primary checkout>
       --pull`, remove the `finishing` marker. **Do not delete the branch** — no agent may. Carried branches:
       `carried.md`'s step 11.4 part. Copy the `rollback:` line `pr merge` prints into the report. `pr merge`
       refuses: `merge-refused.md`. Automerge, a `merge: auto` repo or a landing another host put: `other-mac.md`.
       A `live:` restart: `live.md`'s step 11.4 part.

    **A sibling repo** this session committed in: after this launch, `siblings.md`.
    Then, in a worktree, **leave it with `ExitWorktree`** — `remove` when the branch has just been merged, `keep`
    if anything stopped short: the one exception to "no agent removes a worktree or a branch".
    The owner objects after the report: `objection.md`.
