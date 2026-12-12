---
name: finish
description: "End-of-session wrap-up — run the project's check, clean up test state, learnings into the right home — then curate this claude/* branch into clean history and, once no open items remain, launch it automatically through GitHub: pushed and readied as a pull request, merged too on the laptop, left for the owner's tap on the other Mac; --local merges into local main instead (offline). Invoke it yourself only in a main session (never a subagent) when the owner's own message asked to finish, land or launch this work, or when a chain the owner started reaches its end with the check green (memo's After-Save rule) — never because the work merely looks done"
effort: medium
---

Finish the current `claude/*` branch — rule: git-workflow. $ARGUMENTS

**Where the tools are.** A bare tool name in a command below (`pickup`, `keel`, `check`,
`autofinish-run`, `rc-hosts`, `paste-paths`, `owed`, `knowledge-commit`, `pr`, `review-gate`,
`todo-md`, `build-review`, `carried.py`, `dispatch`) is a path: the peer module's file in the regatta checkout, which `regatta which
<name>` prints (`regatta` is the core's `bin/regatta`: `<home>/modules/regatta/bin/regatta`,
where `<home>` is the first line of the regatta config dir's `home` file; on PATH in a plugin
install).
With no home file: read `<this skill's base directory>/no-home.md` now, in full, and follow it. The closing lines below are written `<OWNER>, …`: `<OWNER>` is the
core's `regatta/owner`, upper-cased (`regatta check` shows the key); with none, a line starts
at its second word. "The other Mac" is any host but the laptop the config dir's
`regatta/laptop` names (`scutil --get LocalHostName`, lower-cased, says which this is; `hostname -s` off a Mac).

**Every PR or issue number is a link with its summary, in every message of this run** — a
progress line ("waiting on its CI"), the shipped line, a held or carried PR, a filed bug:
`[<repo>#<N> (<summary>)](https://github.com/<owner>/<repo>/pull/<N>)`, an issue's URL ending
`/issues/<N>`. Never `PR #N`, `#N`, a bare `<repo>#N`, nor `[<repo>#N](…)` with no summary. The
Stop gate reads the whole turn and refuses each, and step 10's preflight cannot clear one an
earlier message already sent.

Why `effort: medium` and never a `model:` line, how to queue `/finish` behind a running turn, and the
reasons behind "An agent may run it": `about.md` beside this file — for whoever edits this skill or types
the command; a run needs none of it.

**An agent may run it — on the owner's word, never its own** (the owner's D8, 2026-10-05). A main session
calls it when the owner's message said finish, land or launch, or when a chain the owner started ends green
(the keel skill's "After Save, go on"). Not when the work merely looks done, not on
"ship it" (rule: git-workflow — "ship it" is not merge), and never from a subagent, whose prompt is the
parent's, not the owner's. The sibling repos this `/finish` launches by its own step ("A sibling repo", step 11)
are part of it; starting a `/finish` in another repo is not. Unattended runs stay autofinish E12's.

**`/finish <branch> [--merge]` — finish work another session left**. `$ARGUMENTS` names a branch
only when, flags aside, it is ONE word — `claude/…`, `#N`/`prN`, or a topic — and
`pickup show '<word>'` resolves it to exactly one open branch;
anything longer is free text.
Name the branch it resolved to in your first line. When it names one this session is not on,
read `<this skill's base directory>/other-branch.md` now, in full, and follow it.

Already on that branch: the argument changes nothing. `--merge` is the owner's explicit yes to merge
this branch's PR, given in the same message — on the other Mac step 11.4 then merges without asking.
It covers this PR only (never a sibling repo's, never a later `/finish` — bar the one unattended run
`autofinish-run --merge` starts on it, unattended.md) and never answers the
open-items gate in step 4, which still stops.

**`--unattended`** (alone or with `--yolo`, `--dnd`, `--hold`, `--merge`, `--from=<host>`): `bin/autofinish-run`
started this run. Read `<this skill's base directory>/unattended.md` now, in full, and follow it — its first act comes before step 0,
and its step parts apply at steps 1 and 4.

After a compaction this file is attached again but the files it sent you to are not. Before the next step, read
again in full each one this run is following: `unattended.md` under `--unattended`, `review.md` and `review-loop.md`
partway through the review, `stops.md` before ending a stop, and any other this run's road named.

**`--here`** (autofinish E7): runs `/finish` in this session. Without it, `hooks/cold_prompt.py`
hands every typed `/finish` in a `claude/*` worktree to the launcher: a cold or Fable session's at once, blocking the prompt with where it runs; a warm one's
through a context line that asks this session to commit its commit summary and then run the
launcher itself — follow that line, not these phases, unless the launcher refuses. With `--here`,
nothing differs from a plain `/finish`.

**Project override first.** If the project has its own `/finish` —
`.claude/commands/finish.md` or `.claude/skills/finish/SKILL.md` in the project — that file is
authoritative: read it in full now and follow it instead of this one. (A personal skill wins
the name, so this hand-off is how a project keeps a specialised version.)

**The session contract.** Read the `## Session contract` heading in the project's `AGENTS.md`
(else `CLAUDE.md`). It names:

- `check:` the read-only command this wrap-up must see pass — safe at any hour, triggers
  nothing live. None named: say so in the report; the project has no automated check yet,
  which is itself worth an open item.
- `live:` what live system runs *deployed* state and the command that shows drift — or
  `none` (git is the only state).
- `learnings:` where each kind of finding goes in this project.
- `open-items:` where open items are recorded (default: `TODO.md` — plus quiet `bug` issues
  through `todo-md file`, cited `issue [<key>]`, where `todo-md route <this worktree>` says
  `issues` — and any heading matching `open|still manual`).

Three phases. Phase 1 stops early on a ⚠ gate if open items remain. If it doesn't stop —
i.e. no open items — Phase 3 launches the branch automatically; there is no separate approval
pause. The open-items gate in Phase 1 **is** the approval: getting past it, for a session
working solo on this checkout, means the launch happens without a further check-in. The
launch goes through GitHub (step 11): the pull request is readied on every host, merged too
on the laptop, and on the other Mac merged on the owner's explicit yes to one question — or left for their
tap. A sibling repo this session committed in launches the same way, in the same turn.

**Nothing to finish?** If the current checkout is already on `main`, with no owned
`claude/*` branch or worktree, and `$ARGUMENTS` names no branch (above) — the branch this
session would finish was already curated and merged, this turn or an earlier one — there's
no Phase 1–3 to run: read `<this skill's base directory>/nothing-to-finish.md` now, in full, and follow it, then stop.

**The closing line.** Every completed `/finish` — this no-op path and Phase 3's report alike — ends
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

**A ⚠ stop** — any gate below that stops this run, attended or not: read `<this skill's base directory>/stops.md` now, in full, and follow it —
its closing line by who owns the next move (the lander, a skipper or the owner) and its **Do this now** block.

A turn that ends while its own work runs on — the reviewers, the check — asks the owner nothing and
ends `⏳ <OWNER>, THIS SESSION IS WAITING FOR SOMETHING — <what it waits on, in one line>`.
Each line opens with its mark and a space — ✅ closeable, ⏳ work goes on without the owner, 🛑 the
owner owes the next move (`hooks/common.py`'s `MARKS`) — so a panel of sessions reads at a glance.
Enforced, not described: `bin/paste-paths --stop-hook` blocks a `/finish` reply once when it
reports a launch (`Shipped:`, or the `finishing` marker touched this turn) and its last line
is not one of these, or when anything but links follows a closing line; the table is
`hooks/common.py`'s `CLOSING`.

**On a Remote Control host** (`$CLAUDE_CODE_ENTRYPOINT` is `sdk-cli`): read `<this skill's base directory>/rc-slot.md` now, in full, and follow it —
one information line just above the closing line.

## Phase 1 — Wrap up the session

**Order on every road (framework overhead S7).** Complete the wrap-up (steps 2–5),
curation and its proofs (6–9), and the rebase (11.1) before the last whole review
in step 1. Step 1 below describes the gates, not an instruction to review the raw
branch first. This order also applies to the local check road. A code fix in that
review loop repeats preparation before the next whole review; a narrow round
keeps its existing slice and cap rules. No code wrap-up or history curation follows
the last whole review. Prose step stamps may follow it. A later code or base move
still asks coverage again and, when it says no, runs the review on that tip.

**A build already prepared this tip** — `<git dir>/claude/landing-ready.json` names this branch, or
`<git dir>/claude/build-review.json` holds a `preparation` key (read either with Read), or a prepared spawn's `.review`
sits on the tip with no brief beside it: read `<this skill's base directory>/prepared.md` now, in full, and follow it
before step 0; its step 0 and 5 parts add to those steps, its step 8, 9 and 11.2 parts replace the ordinary text they
name. A missing or uncovered
record uses the ordinary preparation and review path below.

0. **⚠ Gate — this session owns the checkout.** `cat "$(git rev-parse --git-dir)/claude/owner.json"`
   must name this session. If another session holds it, curating would rewrite history under
   that session: warn the owner and stop. Also `git worktree list`: a worktree branched from this
   one shares its history — mention it.

   Before any fetch or rebase, record this branch name and its locally accepted
   hand-over commit (`git rev-parse HEAD`) in this finish's scratch record. Keep it separate from the preparation receipt and the raw
   checkpoint backup. If step 5 accepts more local work, record that accepted
   local tip again before fetching; never set this baseline from a fetched ref.
   On the retained-preparation path, read `<this skill's base directory>/prepared.md` now, in full, and follow its
   step 0 part, which captures it before any fetch or rebase.

Read the whole branch first — it is the session's record:
`git log --reverse --format='%h %s%n%b' main..HEAD` and `git diff --stat main...HEAD`.
Every `wip(no-summary)` / `wip: changes between turns` commit: `git show` it, the diff is
the summary. Commits whose `Claude-Session:` trailer isn't this session's are another
session's work sharing the branch — note them; they're reported separately.

1. **Check through the PR's CI on the tip that will land.** `check <this worktree>` now defaults
   to CI where a PR workflow, required checks and gh answer outside every confidential scope.
   An existing required green on this exact tree counts as `PASSED <when> CI`, including with
   `--local`. For the CI road, apply the review-gate instructions below at step 11.2, after
   curation and rebase: start the CI wait, then plan/spawn/merge the review in parallel with it.
   The run `pr merge` and automerge wait on is that same run. No check or review of the raw tip
   is needed just to repeat it after curation. Step 4 can proceed with these two gates pending;
   step 11.3 cannot launch until the check passes and the review is clean. The local road
   also runs both after preparation, with the review alongside its check.

   A confidential repo, `/finish --local`, or a contract whose checks need deployed `live:`
   state uses `check <this worktree> --local` after preparation and after a changed rebase. A `live:`
   deployment/drift command (live.md, below) stays local even when the code check uses CI. Unavailable CI
   explains its local fallback in one line.
   Local suites use the scoped line and pass memory under `CHECK_SLOTS`; `--full --fresh` reruns the whole
   line for changes outside what scope or memory can see.
   `SKIP` and `PASSED` count as passing.
   A prose `check:` is run by hand. The check-owned list of commands with private inputs runs
   here beside CI without a slot, including the publish gate `helloworld check . --ref HEAD`;
   their results count in the summary and a missing private word list fails the check.

   Run a long check with the Bash tool's `run_in_background`; its first line names the log
   folder. It passes only with exit 0 and a summary ending `DONE <n>/<n>`; `PASSED <when> CI`
   reuses CI, while still running the commands with local inputs.
   **`--unattended`**: no `run_in_background` there; read `<this skill's base directory>/unattended.md` now, in full,
   and follow its step 1 part to start and poll the check.
   **Anything but plain passes** — a red (exit 1), an `ABSENT` or `UNRUN` line, a `not run on this host`
   line, a killed script (`rc=137`, `rc=143`, `INTERRUPTED`), a publish gate refusing `no private word list`:
   read `<this skill's base directory>/check.md` now, in full, and follow it before calling the check failed — never your own
   reading of main's red; a red main shares is its `--main-red` road (the finish-stops study's D2-B).

   If the contract names a `live:` system: read `<this skill's base directory>/live.md` now, in full, and follow it.

   Then **have the diff reviewed — the review gate** (docs/record/review-gate-2026-10-02.md, the owner's
   D1–D7, since 2026-10-02). Two reviews in parallel, then one merged list:
   - **Covered already?** Commit any fix this step made first (`covers` refuses a dirty tree), then
     `git fetch -q origin` and `build-review covers <this worktree> --base origin/<main>`. Exit 0
     (`covered: …`): read `<this skill's base directory>/covered.md` now, in full, and follow it — the review is skipped
     here and asked again after step 11.1's rebase. Any other exit prints why not.
   - **Not covered** (or no `covers` answer): read `<this skill's base directory>/review.md` now, in full, and follow it — the plan, the
     named agents spawned in one message, the merge, every finding checked against the code before it is
     fixed (every real S1, S2 and `WRONG` now) and, unattended, the fix loop.

   Skip the review only when the diff changes no code or config (prose only), and say so —
   never in the vault: where `pr route` answers `route: vault` (an `in_place` path git tracks on the
   base), or anything but a `route: pr` line (a traceback, no output), read `<this skill's base directory>/vault.md` now, in full, and follow it —
   its full review, its `in_place` check before step 5 and its launch in place of 11.1–11.4. A
   `route: pr` repo (a scope's knowledge home among them) takes the docs lane and the prose-only skip
   like any repo, and launches through 11.1–11.4.

2. **Does every new behaviour have a test case?** A new behaviour with no case is an open
   item for step 4.

3. **Learnings go into the repo** (not just memory — the repo is what survives). Review
   the branch's prompts, diffs and this conversation for anything a future session would
   otherwise re-learn the hard way, and route each by the contract's `learnings:` and the
   "Where a learning goes" table (rule: engineering):
   - project or domain facts → the project's own homes
   - true beyond this project → propose it with `/promote` (it asks before writing)
   - worth other live sessions knowing this week → `/share`
   - a correction that had to be given twice → propose the check or hook that ends it
   Update auto-memory only for cross-session state the repo shouldn't hold. Don't restate
   what the commit log already says.

4. **⚠ Gate — no open items left.**
   Unattended, a done build handed to its landing: read `<this skill's base directory>/unattended.md` now, in full,
   and follow its step 4 part first.

   First the **open steps** (entry D6-A of the layer's docs/design-docs-2026-10-14.md): `keel landing`
   (keel's own verb). Exit 0 (`landing: no brief on this branch names an open step`): none. Any other
   exit — `pending board feedback:`, `overruled:`, `unread answer:` or open-step lines: read `<this skill's base directory>/open-steps.md` now, in full, and follow it;
   a step still open stops here, listed as an open item. Then build one list, from four sources:
   - **This session's asks.** Go through every prompt in the branch (commit bodies) and
     the conversation: was each request fully done? Anything deferred ("later", "next
     session"), a question put to the owner that was never answered, a verification that was
     skipped, a step 1–2 finding not fixed.
   - **Open sections in the repo** — per the contract's `open-items:`, by default
     `TODO.md` and `grep -rn -iE '^#+ .*(open|still manual)' --include='*.md' .`
     Items this branch resolved → delete them or mark resolved now. Items this branch
     added, or in an area it touched → on the list.
   - **Auto-memory** project notes for the areas touched that say "still open".
   - **Relative paths in paste blocks** — `paste-paths $(git diff
     --name-only main...HEAD -- 'docs/*-20[0-9][0-9]-*.md')`: every line it prints is an open
     item (fix it now: spell the path out absolute). Dated digests only — a README's or
     CLAUDE.md's command reference is repo-relative by convention and is not a paste block
     for the owner.
   A review finding a land-split carried (`build-review carried <this worktree>` exits 0; rabbit-holes S8) is recorded
   already: the split's step in its Course doc holds it and owes its design pass, so it is carried forward, never an
   open item here — unless it is an S1, which stops the landing.
   If the list is empty, say so explicitly ("No open items"). If not, **stop here, before
   Phase 2**: read `<this skill's base directory>/open-items.md` now, in full, and follow it — the ⚠ warning, each item addressed,
   carried forward or dropped, and step 5 only once the owner has decided every item.

   **Nothing to launch** (docs/record/branch-reaping-2026-10-04.md E5): when `git rev-list --count
   main..HEAD` is 0, or every commit in it is a `Seed:` commit, and `git status --porcelain`
   is empty: read `<this skill's base directory>/nothing-to-launch.md` now, in full, and follow it — steps 5–11 are skipped.

5. **Commit the wrap-up** as one checkpoint: write `commit-summary.md` in the scratchpad,
   then `git add -A && git commit -F <scratchpad>/commit-summary.md`. A `docs/handoff/*.md`
   on the branch is the seed brief this session started from: `git rm` it first, or `git mv` it
   to `docs/<topic>-<date>.md` when it became the record — and either way `git rm` any `.review`
   (`pickup seed --from`, confidential-reach S5) or `.save` (the lookout's `pickup seed --save`,
   rabbit-holes S5) beside it: a `.review` left without its brief makes every later dispatch of
   the branch refused for good (S6's sixth review). A prepared spawn's `.review` sits on the tip with no brief
   beside it (overhead-s7 D7-A: preparation keeps it, and the seed commit that brought it, until here): `git rm`
   it too (prepared.md says why such a branch never takes the retained-preparation path).
   `docs/handoff/` never goes to `main`, and doing it here keeps step 9's proof clean.
   Then **take in what GitHub has**: `git fetch -q origin <branch>`, and if
   `git merge-base --is-ancestor origin/<branch> HEAD` fails, someone committed on GitHub —
   the owner answering a memo in the web editor (`/keel`) is the usual one. Run
   `keel pull <memo>` for a memo (it names the answers
   that changed), else `git rebase origin/<branch>`, and act on those answers before step 6:
   step 11 force-pushes, and a commit it never took in is gone (2026-09-25).
   Then, where the branch adds or changes a D-list record (a doc with `➤` lines), **stamp its review
   status**: read `<this skill's base directory>/review-stamp.md` now, in full, and follow it.

## Phase 2 — Curate history

6. `touch "$(git rev-parse --git-dir)/claude/finishing"` — the checkpoint hook stands down.

   **If this `/finish` is abandoned from here on — interrupted, or the session ends —
   `rm` that marker.** While it exists checkpoints are off for every session in this
   checkout, not just this one. The hook ages it out after 2 h and reports that it did,
   but until then work goes uncommitted.

   Then run `keel landing` once more: from the marker on, helm's drain holds a board feedback Save
   back, but one saved between step 4 and here sits in this worktree's intake, which step 11's
   `ExitWorktree remove` would delete. Any exit but 0: read `<this skill's base directory>/open-steps.md` now, in
   full, and follow its step 6 part, before step 7.

7. **Plan the final commits**: one change per commit in the repo's style (`Area: what
   changed` — see `git log main`), docs with the change they document, tooling on its own,
   copy-only changes in their own commit if the project keeps a voice. Checkpoint churn
   disappears (a change made then reverted on the branch isn't in any commit).

8. **Back up, then rebuild.**
   A prepared build whose current coverage still vouches for this code, with no new
   code wrap-up, keeps its prepared commits: read `<this skill's base directory>/prepared.md` now, in full, and
   follow its step 8 part, not the rebuild below.
   Before an ordinary rebuild, run `pr strays --forget-prepared`: its stray proof
   then uses the raw backup this rebuild creates. The retained path keeps both records.
   ```bash
   git branch -f "$(git branch --show-current)-raw" HEAD
   git reset --soft "$(git merge-base main HEAD)" && git reset -q
   # per planned commit:
   git add <paths> && git commit -F <msgfile>
   ```
   Hunks of one file split across commits: `git diff <file> > p`, trim, `git apply --cached p`.
   Final messages: subject + why; **no prompts** (they stay in `-raw`, local only); a
   `Deployed: yes|no|<what>` trailer where a live system is involved; the Co-Authored-By
   trailer. To redo, reset to the same merge-base again — `-raw` is the reference.
   **Never reset to `origin/main`** (or any base newer than `-raw`'s): `--soft` keeps `-raw`'s
   tree, so the commit undoes everything main gained since, and step 9 still prints nothing. Moving onto origin is step 11.1's rebase. Step 9's `pr strays` catches it
   before the push, and `bin/pr ready` and `merge` refuse it again (`--drops-ok` only when
   the PR truly means it, never unattended). Redoing a bad rebuild starts from
   `git reset -q --hard <branch>-raw` and skips the backup line: run again, it would save the
   bad tree as `-raw`, and every check here would then pass it.

9. **Prove nothing changed** on the ordinary rebuild: `git diff <branch>-raw HEAD` prints nothing.
   On the retained-preparation path, read `<this skill's base directory>/prepared.md` now, in full, and follow its
   step 9 part, which says what stands for it.
   **Then prove nothing
   of main's is undone**: `git fetch -q origin && pr strays` (`--local`
   for `/finish --local`, offline, and on a repo with no remote — `pr status` says `the forge is none` — run `pr strays --local` alone, no fetch) prints `strays: none` — the diff above cannot see a path
   main gained, so this one judges the PR against the validated accepted-local tip when retained,
   otherwise `-raw`. `strays`, `ready` and `merge` validate that same baseline anew; a damaged,
   foreign or stale record refuses the gate. A list: redo step 8 as it says.
   **Then, where the repo has a public twin, prove the curated messages publishable** (helloworld S7). The publish replays each commit's
   subject and body, so a private word, a sha, a cross-repo ref (`owner/repo#N`, `repo#N`) or a
   session id written here would reach the twin, or stall its next publish:
   ```bash
   core="$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home" 2>/dev/null)"
   if hw="$(python3 "$core/modules/regatta/bin/regatta" which helloworld 2>/dev/null)"; then
     python3 "$hw" check-message --range origin/main..HEAD --repo "$PWD"
   else echo "message scan skipped: no helloworld"; fi
   ```
   (`main..HEAD` for `/finish --local` and forge `none`.) It scans every curated commit that changes a published
   file, checkpoints skipped as the replay skips them, and quotes its last line into step 10's
   report. A repo without `.helloworld/` at HEAD prints "no public twin, nothing to scan" — exit
   0, go on. A Mac without the word list runs the patterns alone and its last line says
   "patterns only": go on, and say so in the report. "message scan skipped: no helloworld": say
   that in the report and go on. **Exit 1 stops
   here**, attended or not, and so does exit 2 (a word list that does not read, a variable naming a
   missing one, a repo git cannot read) — never skip the scan past it: read `<this skill's base directory>/message-scan.md` now, in full, and follow it.
   A sibling repo (step 11) with a public twin gets the same scan before its push, `--repo <its worktree>`.

## Phase 3 — Report and merge

10. Draft the complete final reply in a UTF-8 file in the session scratchpad. Account for
   what is still owed before choosing its closing line: no owner action takes the completed
   line after a merge, an automatic merge still running takes the note line (step 11), a
   machine stop takes the proved lander's line, and a refused road takes the owner's line
   with its **Do this now** block. An unattended run owes the same report, checks and ending.
   Start from this template, replacing every `<…>` field and omitting empty optional lines;
   use it for stops and refusals too, with only the evidence reached so far:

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

   `<DO_THIS_NOW_BLOCK>` is empty unless the owner owes a command; then it is the heading
   and fenced command at the top, including the external-finish line for a ⚠ owner stop.
   `<OPEN_ITEMS>` is `None.` or one bullet per recorded item, each with its own
   `checked: <how> → <result>` or `not checked: <why> — ask?`. `<CLOSING_LINE>` is verbatim
   from "The closing line", with the matching mark, and is last. The **Shipped** line is
   omitted when nothing launched; `<SHIP_EMOJI>` is three or four ship emoji, picked
   at random from 🚢 ⛵ 🛳️ ⛴️ 🛥️ 🚤 🛶 ⚓ — the owner's celebration of a launch; vary the pick, never the same three twice in a row. Fill the outcome and evidence from the report obligations
   below; the template is their frame, not a reason to leave any out.

   Every PR or issue number in it is a link with its summary (the rule at the top).

   **Use the gate's own owed-items list.** Write the draft with the Write tool, then run this
   preflight in the session itself (keep its environment: the unattended and skipper markers
   change what the reply owes), `<draft>` being the draft's absolute path:

   <!-- finish-report-preflight -->
   ```bash
   paste-paths --check-reply <draft>
   ```

   It finds this session's transcript
   by its id and judges from the current directory, as the hook does (after a `/clear`, pass
   `--session-id` and `--transcript-path` of the session the hook will judge). Exit 3 prints
   the gate's owed corrections as Stop JSON: fix each named item in the draft or its source,
   then rerun until exit 0 with no output. A finding that quotes only text an earlier message
   of this turn sent cannot be fixed in the draft: fix the rest, then send it, and the hook's
   one block takes it. Any other exit (2) means the preflight could not check: rerun once,
   then send the draft and name the preflight's error above the closing line. Never use
   `stop_hook_active` to skip it. After step 11, update the draft with the actual launch
   result and run the preflight again from wherever the session now is (the primary checkout
   after `ExitWorktree`); send the passing draft unchanged, and write no other text after the
   last preflight: the draft is the turn's last message. A later edit needs another
   preflight. The real Stop hook still runs normally.

   Include in the report:
   - `git log --stat main..HEAD`
   - the `check:` result: all-pass, or exactly what failed and why; past main's red, step 1's `main-red.md` first
   - **evidence per claim**: every "works" / "verified" in this report names how it was
     seen — `trace`, `test`, `the owner confirmed`, or `inferred` (a call returned success, a
     state toggled, nothing in the log). `inferred` items go in their own **Unverified**
     list. A notification, a sound or a physical movement nobody observed is always
     `inferred`, whatever the system's state says.
   - a principal build (step 1's `principal:` line): read `<this skill's base directory>/principal.md` now, in full,
     and follow its step 10 part
   - learnings captured (file → one line each), and anything proposed via `/promote` / `/share`
   - manual steps still owed by the owner, and open items carried forward — each with where it is
     recorded (`TODO.md [<id>]`, `issue [<key>]` or its `outbox` receipt, a doc section, or a seed
     branch) **and** `checked: <how> → <result>` or `not checked: <why> — ask?` — or "No open
     items". The owner routinely does these without saying so, or in another running session, on
     another branch, in another shape (four wrong items in one recap, 2026-10-02): check the
     outcome, not the route. The cheap probe is `owed '<path, KEY@file.json,
     branch or command>'`, which reads only what changed after this session first asked (an
     item carried in from `TODO.md` or an earlier session: add `--since <when it was recorded>`);
     an expensive check is a question to the owner, never an assumption. The Stop hook blocks the list without it.
   - **seeds** (the owner's D2 c, 2026-09-29): `pickup seeds --mine
     --open --no-fetch` (Bash timeout 600000: dispatch confirms each start, up to about 4 min a
     seed) starts each seed this session made in this repo that no session has started and
     dispatch has not already sent off — through dispatch, on the other Mac, where the repo takes it;
     else a pre-filled tab, and prints each; paste its lines under open items carried
     forward. A seed this session made in another repo (the conversation shows it): `--repo
     ~/projects/<repo>` instead, which prints its start line and opens nothing
   - commits from another session (`Claude-Session:` ≠ this one), if any
   - what this branch **carries**: run `pr carried`; when it prints a `Carries:` line,
     read `<this skill's base directory>/carried.md` now, in full, and follow it (here and after step 11.4's `pr merge`)
   - what **shipped**: one line per branch this `/finish` launches (and any other plain
     branch merged since the last `/finish` here) — the list the owner can stop tracking.
     Lead the label with a few random ship emoji, as the template's `<SHIP_EMOJI>` says
     (`⛴️ 🚤 ⛵ **Shipped:**`) — the owner's celebration, not decoration to skip

   Commits from another session are a reason to pause and ask before merging — this
   automatic step is for a session finishing its own solo work, not for folding in
   someone else's commits unreviewed. Everything else above is reporting, not a gate:
   proceed straight to step 11 in the same turn, and after the merge end with the
   closing line — the very last thing said.

    **The vault (`pr route` says `route: vault`) launches through `knowledge-commit`, not 11.1–11.4**:
    vault.md says how — read `<this skill's base directory>/vault.md` now, in full, and follow it if step 1 did not.

11. **Launch it — automatic, no approval pause (on the other Mac, one merge question).** Reaching this step already means Phase 1's
    ⚠ gate found no open items, and step 9 proved the curated branch matches `-raw`
    exactly; that is the approval. Since 2026-09-22 (D3, `docs/record/repo-sync-2026-09-22.md`) the
    launch goes **through GitHub on every machine**, and only the last step differs by host (a repo
    without GitHub — `pr status` names its forge — takes "Without GitHub" below instead):

    1. `git fetch -q origin && git rebase origin/main` (non-interactive) — `main` on one
       machine is routinely behind origin, and a stale base merges the work in the wrong
       place. If the rebase conflicts, resolve it here on the branch; never on `main`.
       Never merge main into a ready branch; it must remain rebaseable.
       After the rebase, if keel supports it, run `keel merge-driver --recount <this worktree> origin/main`
       and commit any staged derived headers before pushing or checking.
       **When a build's review covers the change** (`covers`): once the rebase is done, read `<this skill's base
       directory>/covered.md` now, in full, and follow its step 11.1 part.
    2. `git push --force-with-lease=refs/heads/<branch>:<tip> -u origin <branch>` — the checkpoint hook already pushed
       the raw checkpoints and opened a `WIP:` pull request; the rewrite replaces them.
       `<tip>` is `git rev-parse origin/<branch>` as step 11.1 fetched it, the commit the proof below
       reads (empty, `refs/heads/<branch>:`, when the branch is not on origin: the push then needs the
       ref absent). Read it in a call of its own and write the full sha into the push: the checkpoint hook
       allows a lease of one word, so a `$(git rev-parse …)` inside the push is denied. Never a lease without its `=…:<tip>` (a bare one leases whatever this clone last fetched) and
       never a `+<branch>` refspec (a `+` forces past the lease): a host that lost its claim and came
       back must not overwrite a newer push (the queue-no-eat design's R11). That tip is the first push's
       only: every later push of this landing (`--ci-no-merge`'s rebase again, a red round's repeat, the
       rewrite after an objection below) leases on the sha this landing last pushed. Right after each
       successful push of this landing, the first included, write `git rev-parse <branch>` (the sha that
       push sent) to the scratchpad, and a `check --ci` that pushed the local head counts as a push of this
       landing, so write it again after one. Every later push leases on the newest sha written there, never
       on the local tip it is about to send and never on a fresh read of origin. After a
       later fetch, an `origin/<branch>` that is not that sha is someone else's push: stop, `rm` the
       `finishing` marker, and go back to step 5. The containment proof below is the first push's too.
       First prove remote containment (origin as step 11.1 just fetched it; skip when the
       branch is not on origin). On the retained-preparation path of step 8, read `<this skill's base
       directory>/prepared.md` now, in full, and follow its step 11.2 part for the proof.
       On the ordinary rebuild path run
       `git merge-base --is-ancestor origin/<branch> <branch>-raw`. If the applicable proof fails, GitHub gained a
       commit after step 5 — stop, `rm` the `finishing` marker, and go back to step 5. The
       lease alone never catches it: the fetch in 11.1 moved the ref it compares against. The
       named tip catches what the proof cannot, a push after it: refused `stale info`, the
       same stop and back to step 5.
       Keep the PR held throughout this push and wait. A draft stays a draft until `check --ci` has labelled it.
       A PR ready before this push (a re-landing), or one carrying a `hold` or `lander-hold` label:
       read `<this skill's base directory>/holds.md` now, in full, and follow it before pushing.
       Before pushing, on every landing (not only a re-landing), run `pr ask-ci` (through the token):
       it adds `ci-asked` without touching `hold` or the body so the held PR's push runs `check-linux`
       (a quiet no-op when no open PR exists yet; `check --ci` and `pr ready` remove `ci-asked` afterward).

       After the push, `check <this worktree> --ci --ci-no-merge --out <dir>` on this curated,
       rebased tip, using step 1's background/polling instructions. Then apply step 1's review
       gate here (including its `covers` check), so the review and CI wait run in parallel.
       On the local road keep a completed step 1 review unless the rebase changed its code.
       `--ci-no-merge` fails
       if main moved and a merge would be needed: rebase again, push, and check the new tip.
       An exact-tree green says `PASSED <when> CI`; the explicit local-input list still runs
       here without slots. CI or review red: fix in this run, commit, rebase and repeat this
       step until both pass. Do not push another tip between this green and `pr ready`.
       Step 1's local cases use `check <this worktree> --local` instead. Carry their results
       and this final summary into the report; include the measured Mac slots held before
       and after this landing (CI uses zero; do not invent an unobserved baseline).
    3. `pr ready --body-file <report>` (`--hold` in this `/finish`'s arguments: `pr ready --hold --body-file <report>`, then no 11.4) — renames the PR from `WIP: …`
       to the first commit's subject and puts the step-10 report in its body; opens the PR
       when the hook could not. No `gh` needed (a Mac may have none).
       It releases only a tool-owned hold (holds.md, read at step 11.2 when a hold applies). An owner's unmarked hold,
       or this landing's explicit `--hold`, stays. Since this tip is already green, `pr merge`
       and automerge consume that same run; do not start another local check.
    4. **On the laptop (this host is `regatta/laptop`)** — the owner's `/finish` (typed,
       or asked for: "An agent may run it" above) and the gate are the approval: `bin/pr merge` (a rebase merge, or a merge commit where the repo allows only that; GitHub deletes
       the branch on merge), then `carried.py <primary checkout> --pull` (about.md says what it does), remove the
       `finishing` marker. **Do not delete the branch** — no agent may (about.md says why); hence `ExitWorktree` with `remove`
       below. `-raw` stays; the hook sweeps it later.
       `pr merge` then handles what this branch **carries** (step 10): read `<this skill's base directory>/carried.md`
       now, in full, and follow its step 11.4 part, which says what to report.
       Copy the `rollback:` line `pr merge` prints into the report, on any repo.
       No session adds `"merge": "auto"` to a repo's workflow.json (other-mac.md).
       **`pr merge` refuses** (`NOT merged — …` or `merge refused — …`): read `<this skill's base directory>/merge-refused.md` now, in full, and follow it.
       **On any other host (the other Mac)**: read `<this skill's base directory>/other-mac.md` now, in full, and follow it —
       it says when this host takes the laptop's path above (`--merge`, a `--yolo` or `--dnd` run without `--hold`
       (unattended.md), a `merge: auto` repo, a landing a laptop put in the queue, automerge) and otherwise asks the
       one merge question.
       A `live:` system's restart after the pull: read `<this skill's base directory>/live.md` now, in full, and follow
       its step 11.4 part.

    **A sibling repo** — this session also committed on a `claude/*` branch in another repo's own worktree:
    after this one's launch, read `<this skill's base directory>/siblings.md` now, in full, and follow it.

    **Without GitHub** — `pr status` says `none (no pull request: the forge is none` or `… is git` — or
    **`/finish --local`** (offline): read `<this skill's base directory>/local.md` now, in full, and follow it in place of 11.1–11.4.

    Then, if this session is in a worktree, **leave it with `ExitWorktree`** — `remove`
    when the branch has just been merged, `keep` if anything stopped short. This tool call is
    the one exception to "no agent removes a worktree or a branch".
    Exiting moves the session's transcript back to the repo's own project directory (about.md says why it matters).

    If the owner objects after seeing the report: read `<this skill's base directory>/objection.md` now, in full, and follow it.
