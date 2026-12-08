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
install) — the paths the allow and deny rules name (an unattended launch's, autofinish-run's),
so an unattended run is never denied its own step and a yolo run's `pr merge` stays denied.
Since B14b (2026-10-23) no overlay keeps a copy. With no home file, wharf's own are named from this skill's base directory, as one
path, never through `cd`: `<this skill's base directory>/../../libexec/pr`,
`<this skill's base directory>/../../bin/review-gate`, `<this skill's base directory>/../../bin/todo-md`, `<this skill's base directory>/../../hooks/carried.py`. The closing lines below are written `<OWNER>, …`: `<OWNER>` is the
core's `regatta/owner`, upper-cased (`regatta check` shows the key); with none, a line starts
at its second word. "The other Mac" is any host but the laptop the config dir's
`regatta/laptop` names (`scutil --get LocalHostName`, lower-cased, says which this is; `hostname -s` off a Mac).

**Every PR or issue number is a link with its summary, in every message of this run** — a
progress line ("waiting on its CI"), the shipped line, a held or carried PR, a filed bug:
`[<repo>#<N> (<summary>)](https://github.com/<owner>/<repo>/pull/<N>)`, an issue's URL ending
`/issues/<N>`. Never `PR #N`, `#N`, a bare `<repo>#N`, nor `[<repo>#N](…)` with no summary. The
Stop gate reads the whole turn and refuses each, and step 10's preflight cannot clear one an
earlier message already sent: these were 22 of the 26 first-Stop refusals of finish runs in the
week to 2026-12-08 (docs/record/finish-stop-pass-2026-12-03.md).

**Why `effort: medium`** (the owner, 2026-09-22): `/finish` was 11% of all spend in its first two
weeks, and nearly all of it is mechanical and checks itself — step 9 proves the rewrite
changed nothing. The one judgement-heavy part, the diff review in step 1, runs in two agents
at the effort the review gate picks (`high` or `xhigh`) instead. On Opus 5.5, Sonnet 5.5 and Fable 5.1 on the subscription the effort switch
keeps the prompt cache; on other models it costs one uncached request
(code.claude.com/docs/en/prompt-caching). Never add `model:` here: a model switch always
rebuilds the cache, and cache reads are most of what a long session costs.

**Queue it behind a running turn** (code.claude.com/docs/en/interactive-mode, 2026-09-25):
`/finish` + Enter while the agent works holds it until the *turn* ends, then runs it. That is
"finish when done" from the keyboard. Turn, not task: a stop to ask a question runs it then, and
step 4's gate sees `TODO.md`, not a question left in chat — queue it once none is pending (Up
takes it back). Never Ctrl+Enter it: that sends now and backgrounds the running work.

**An agent may run it — on the owner's word, never its own** (the owner's D8, 2026-10-05,
docs/subagent-cache-2026-10-04.md: "why are we limiting finish to just myself if we're replicating
the agentic version anyways"; it was `disable-model-invocation` until then). The gates make a
launch safe, not who typed the command: step 4 stops on any open item, step 9 proves the
rewrite, and on the other Mac step 11.4 asks before merging — except in a `merge: auto` repo
(the two knowledge repos), where nothing asks, and for a landing the laptop sent there (`--from=<the laptop>`). So a main session calls it when
the owner's message said finish, land or launch, or when a chain the owner started ends green (the keel skill, `modules/keel/skills/keel/`, "After
Save, go on"). Not when the work merely looks done, not on "ship it" (rule: git-workflow — "ship
it" is not merge), and never from a subagent, whose prompt is the parent's, not the owner's. The
sibling repos this `/finish` launches by its own step ("A sibling repo", step 11) are part of it;
starting a `/finish` in another repo is not. Unattended runs stay autofinish E12's. Prose, not a
mechanism: a PreToolUse hook on `Skill(finish)` is the next step if this is ever misread.

**`/finish <branch> [--merge]` — finish work another session left** (D3,
`docs/record/shipping-and-pickup-2026-09-25.md`). The owner's route from the phone for a branch a session
paused on the other Mac: one message in any live session of that repo. `$ARGUMENTS` names a branch
only when, flags aside, it is ONE word — `claude/…`, `#N`/`prN`, or a topic — and
`pickup show '<word>'` resolves it to exactly one open branch;
anything longer is free text, as before (2 of 166 real `/finish` calls carried a sentence).
Name the branch it resolved to in your first line. When it names one this session is not on:

1. `pickup open '<branch>' --here` — the branch's worktree
   (from origin when that is the only copy), `.env` linked, a fast-forward, a stale lock
   released, and the context bundle. It refuses a launched branch. When it prints a ⚠ — the
   branch's session is still running, here or on the other machine; files there are not on
   origin; a divergence — stop, report it with the end-session line it printed, and go no
   further: finishing under a live writer rewrites its history.
2. `EnterWorktree` with the path it printed, and read the bundle: it is the only record of
   what the branch was for.
3. Phase 1–3 below, with two differences. Gate 0 accepts a lock that is free, or expired and
   held by a session step 1 did not report running — this session takes it at its first
   write. And the commits of the session(s) that made the
   branch are the work the owner asked to finish, not "commits from another session" to pause on
   (step 10); a third session's commits still pause.

Already on that branch: the argument changes nothing. `--merge` is the owner's explicit yes to merge
this branch's PR, given in the same message — on the other Mac step 11.4 then merges without asking.
It covers this PR only (never a sibling repo's, never a later `/finish` — bar the one unattended run
`autofinish-run --merge` starts on it, below) and never answers the
open-items gate in step 4, which still stops.

**`--unattended`** (autofinish E1, `docs/autofinish-design-2026-10-02.md`). The launcher
(`bin/autofinish-run`) started this session in the branch's worktree with the lock already yours
(`owner.json` names this session; skip steps 1–2 above) and the bundle at
`<git dir>/claude/autofinish-bundle.md` — read it as the conversation's record: step 3's learnings
and step 4's asks come from it and the commit bodies. **First act, before step 0 or anything else:** run
`autofinish-run notify` and send each `SendMessage to <name>` it prints,
the text word for word — the sessions open on this branch learn it is taken and by which run
(The owner, 2026-10-18). Nothing to send is fine; a send that fails is no stop. A live but idle session on this branch is
expected: its commits are the work to finish, as in step 3 above, not another session's to pause
on. Every ask is a stop — wherever this skill asks, warns or pauses (steps 0, 1, 4, 10, 11.4) —
bar the review's real findings, which this run fixes itself, taking a reversible recommended pick
where a fix needs a choice (step 1, "Unattended, the landing fixes what it can"):
end with the ⚠ block, its first line naming the step (`⚠ step 4 — …`), never a DONE line; the
launcher posts it on the PR, and nothing retries on this tip. The report is the PR body (step
11.3). The owner may be watching the window `finish · <topic>` and may type: answer
them as in any session. A launch with `autofinish-run --merge` carries the owner's `--merge` (the prompt ends
`--unattended --merge`): step 11.4 then merges on the other Mac without asking, this branch's PR only.
So does a ship's launch by the yard's tick (`autofinish-run --merge --by ship`: the keel's merge
default, re-read from the pinned blueprint; skipper-resilience S6); where the keel said no, it
launches `--hold` instead (below). A landing the laptop sent to the other Mac ends
`--from=<the laptop>`: step 11.4 takes the laptop's path there (D2-A, 2026-10-23). Nothing else differs.

**`--yolo`, `--dnd`, `--hold`** (with `--unattended` only; autofinish E12 and skipper-modes S3b —
`bin/autofinish-run --by yolo|dnd`, or the sweep's rule M, started this launch). Some of the branch's
answers read `Taken unattended (the owner's yolo, <date>): <pick>` or `Taken unattended (the owner's dnd,
<date>): <pick>`: `bin/keel yolo` wrote them — every bare pick under `yolo`, `Reversible: no`
included, and under `--dnd` all but the held classes (skipper-modes D1). Under `--yolo` or `--dnd`
step 4 counts them as answered, and the report lists them first. Whether this run merges is not
yours to judge: `autofinish-run` read the ship's mode from `plan.json` (only the owner raises it) and the
held slice before it started you, and said so in the prompt. **Without `--hold`** — the mode is the
yes: step 11 takes the laptop's path on any host, `bin/pr merge` included, and the report ends with
the rollback line `pr merge` prints. **With `--hold`** — mode `ask`, the dnd slice (money, a public
publish, a deletion of data), a mode lowered since, or the keel's no (a ship's `--hold`, S6): step 11.3 as `bin/pr
ready --hold --body-file <report>`, always `--hold` (automerge would otherwise launch what the owner never
saw; harmless where none runs), no step 11.4 — `bin/pr merge` is denied to this run. The reason is
`hold` in `<git dir>/claude/autofinish.json`; put it in the report's first line. Then `rm` the
`finishing` marker, `ExitWorktree` `keep`, and end with the ⚠ block `⚠ step 11 — held: [repo#N (summary)](…/pull/N) waits
for the owner's tap` — the launcher records it `held`, with the class, and the board cards it. In modes
`default` and `ask` a taken answer never lands: the sweep's rule D skips a `taken` doc, and a mode
launch whose ship was lowered is held (docs/yolo-veto-2026-10-07.md D1, kept there).

**`--here`** (autofinish E7): runs `/finish` in this session. Without it, `hooks/cold_prompt.py`
hands every typed `/finish` in a `claude/*` worktree to the launcher (`--by typed`; costs S7,
2026-10-24): a cold or Fable session's at once, blocking the prompt with where it runs; a warm one's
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
no Phase 1–3 to run. Do this instead, then stop:

- `git branch --list 'claude/*-raw'` — each one is the pre-curation backup step 8 makes,
  right before a merge, meant to be kept only until the plain branch is merged at step 11 and
  pruned at the next session start.
  A `-raw` branch with **no surviving plain counterpart** (`${name%-raw}` isn't a branch)
  **and no worktree** checked out on it is exactly that trail: an already-merged,
  already-cleaned-up branch whose backup nobody swept yet. List each one found this way. This
  is a repo-wide view — not scoped to branches this session itself created — since a `-raw`
  branch meeting both conditions can only have gotten that way via a completed merge, by any
  session.
- Leave alone anything with a living plain branch or a worktree — that's active or
  mid-flight work belonging to some session, not a leftover.
- The checkpoint hook sweeps those itself — on the first prompt in any hour, by the same two
  conditions, once a `-raw` is 2 h untouched, since a merge that went in minutes ago still needs its
  rollback (step 11). No agent deletes a branch by hand, `-raw` included (D1, 2026-09-25):
  report what the hook swept this session and what it will sweep within the hour.
- If nothing matches, say "nothing to clean up".
- Recap what has **shipped**: every branch merged at step 11 (this turn or since the last
  `/finish` in this checkout; its local copy is pruned at the next session start) is a change
  that is fully on `main` — name each one in a line. A merged branch is the definition of
  "done" here, so this is the list the owner can stop thinking about.
  The **Shipped:** label itself is preceded by a few ship emoji — three or four, picked
  at random from 🚢 ⛵ 🛳️ ⛴️ 🛥️ 🚤 🛶 ⚓ — e.g. `🛳️ ⛵ 🚢 **Shipped:**`. That is how the owner
  celebrates a launch; vary the pick, never the same three twice in a row.
- End with the closing line (see "The closing line", below). Then stop.

**The closing line.** Every completed `/finish` — this no-op path and Phase 3's report alike — ends
with exactly one of these two lines, on its own, in upper case, as the very last thing
said. The owner runs many sessions in parallel and loses track of which ones have really been
finished; a clear, always-identical marker is what tells a truly closed session from one
that still carries a thought worth reading:

- Nothing actionable remains — no open items, no suggestion, no manual step owed:
  `✅ <OWNER>, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING.`
- Everything is merged and nothing is *owed*, but there is a suggestion, an idea for later
  or a question left with the owner, written out just above the line:
  `✅ <OWNER>, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.`

Never use the first line when the second applies — a manual step the owner still owes counts as
a note, so it takes the second line. A ⚠ stop is not a finished session and gets neither.
A ⚠ stop's reply, sent before step 10 too, is drafted and preflighted as step 10 says.
Choose its line by who owns the next move (stuck-ships S7):

- **The lander:** a machine-class stop (G1r's fix round, a login or API/limit relaunch, a conflicting
  ready PR's re-finish, or a G4 wait whose open items are all standable). Read
  `autofinish-run lander armed` on this host before ending. Only exit 0 permits
  `⏳ <OWNER>, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: <road and round, in one line>`.
  This is the `lander` kind: this session ends and releases its lock; the tick owns the next move.
  A missing tool, a failed read, a gate without a tick, a tick without the lander's roads, a repo
  whose roads are dead (its `automerge.yml` does not read `lander-hold`), an empty road, or any
  other non-zero exit takes the owner's
  🛑 line and **Do this now** block below. Never arm anything to select a closing line.
- **A skipper:** an item actually relayed to a standing skipper ends on the line `ask relay` prints,
  `⏳ RELAYED TO <skipper> — <what was relayed>`. The relay must have succeeded; naming a skipper
  alone does not hand it over.
- **The owner:** a check red that `check --main-red` did not clear, G11, a held launch, an unstandable item, a spent cap or a
  refused road ends `🛑 <OWNER>, THIS SESSION IS WAITING FOR YOU — <the owner's next move>` with
  the **Do this now** block. An unknown class stays the owner's too.

For a machine-class stop, use this read and formatter. Set `AUTOFINISH_RUN` to the resolved tool's
absolute path, `FINISH_ADDRESS` to the upper-case owner followed by `, ` (empty with no owner),
`FINISH_ROAD` to the next machine move and its count (for example `fix round 1 of 3`), and
`FINISH_OWNER_MOVE` to the concrete owner action if the machine road is unavailable, and
`FINISH_WORKTREE` to this worktree's absolute path (a repo whose `automerge.yml` cannot hold the
lander's road reads not armed, stuck-ships S3). Keep the
⚠ block and its evidence above the line; the fallback also needs the **Do this now** block.

```bash
# finish-machine-closing (read only)
if [ -n "$FINISH_ROAD" ] && "$AUTOFINISH_RUN" lander armed ${FINISH_WORKTREE:+--worktree} ${FINISH_WORKTREE:+"$FINISH_WORKTREE"} >&2; then
  printf "⏳ %sTHIS SESSION IS WAITING FOR SOMETHING — the lander's road: %s\n" "$FINISH_ADDRESS" "$FINISH_ROAD"
else
  printf '🛑 %sTHIS SESSION IS WAITING FOR YOU — %s\n' "$FINISH_ADDRESS" "$FINISH_OWNER_MOVE"
fi
```

A turn that ends while its own work runs on — the reviewers, the check — asks the owner nothing and
ends `⏳ <OWNER>, THIS SESSION IS WAITING FOR SOMETHING — <what it waits on, in one line>`.
Each line opens with its mark and a space — ✅ closeable, ⏳ work goes on without the owner, 🛑 the
owner owes the next move (`hooks/common.py`'s `MARKS`) — so a panel of sessions reads at a glance.
Enforced, not described: `bin/paste-paths --stop-hook` blocks a `/finish` reply once when it
reports a launch (`Shipped:`, or the `finishing` marker touched this turn) and its last line
is not one of these, or when anything but links follows a closing line; the table is
`hooks/common.py`'s `CLOSING`.

**A ⚠ stop hands over its external finish** (the owner, 2026-10-11: "when blocking a finish, don't
forget to give me a line to run in a fresh window to do external finish"). Every ⚠ stop that
ends on the owner's `WAITING FOR YOU` line opens with a **Do this now** block holding one line (a review stop with
real findings left puts its fix round's dispatch above it: step 1): the launcher on this
worktree, for the owner to run in a fresh Terminal window once the WAITING item is settled —
`<autofinish-run's absolute path> <this worktree's absolute path>`; on the other Mac
`ssh <its alias, wharf-runs/ssh> <its autofinish-run> <the worktree's path there>`.
It is the one verb that finishes from outside with this session still open: it picks the login,
opens its own window `finish · <topic>`, takes an idle owner's lock and refuses a busy one, where
`/finish <branch>` in a new session meets this session's lock (`pickup open` stops on a live
writer). It refuses the tip a run already stopped on, so after an `--unattended` stop the line
works once the answers arrive as a commit (`memo pull`); say so beside it. Each such line is an
interruption — `bin/interruptions` counts it as a hand-off of kind `window` — so give it only where
the stop really needs the owner. `bin/paste-paths --stop-hook` blocks a `/finish` reply once when a
`⚠ step` ends on the owner's line without it. A lander or successful skipper relay owes no manual
external-finish command; its ⚠ evidence remains in the report.

**A Remote Control host's session keeps its slot until it ends** (D8, 2026-09-25): a host has a
fixed capacity, nothing in Claude Code ends an idle session, and the other Mac's home-repo host sat at
4/4 for two days on finished ones. When `$CLAUDE_CODE_ENTRYPOINT` is `sdk-cli` (how a host
starts its sessions), the line just above the closing line names the slot, with this
session's `$CLAUDE_CODE_SESSION_ID` cut to 8 characters and only the command for the machine
it runs on — the other Mac: `Slot: the hourly reaper ends this session after 12 h idle; to free it
now, from the laptop: ssh <its alias> <its rc-hosts> --end
<id8>`; the laptop: `… to free it now: <rc-hosts' absolute path> --end
<id8>`. That line is information, not a manual step owed, so it does not change which closing
line applies. Never run it from here: the session is still busy until its turn ends, and
ending a session is the owner's act.

## Phase 1 — Wrap up the session

**Order on every road (framework overhead S7).** Complete the wrap-up (steps 2–5),
curation and its proofs (6–9), and the rebase (11.1) before the last whole review
in step 1. Step 1 below describes the gates, not an instruction to review the raw
branch first. This order also applies to the local check road. A code fix in that
review loop repeats preparation before the next whole review; a narrow round
keeps its existing slice and cap rules. No code wrap-up or history curation follows
the last whole review. Prose step stamps may follow it. A later code or base move
still asks coverage again and, when it says no, runs the review on that tip.

**A build already prepared this tip.** Its build-review record may carry
`preparation` (raw backup, prepared tip and base) and `coverage` (version 1,
covered, reason, sampled tip, base, reviewed head and code hash). Read them as
evidence, never a saved permission: step 4's open-item gate, the current message
scan, strays proof, step 11's rebase, check and live `covers` read all still apply.
Keep the prepared commits when those gates pass and wrap-up adds only prose;
do not rebuild history again just to repeat the build's curation. A new code
wrap-up goes before this landing's own review. A missing or uncovered record
uses the ordinary preparation and review path. Never write the build's record
from this finish session.

0. **⚠ Gate — this session owns the checkout.** `cat "$(git rev-parse --git-dir)/claude/owner.json"`
   must name this session. If another session holds it, curating would rewrite history under
   that session: warn the owner and stop. Also `git worktree list`: a worktree branched from this
   one shares its history — mention it.

   Before any fetch or rebase, record this branch name and its locally accepted
   hand-over commit (`git rev-parse HEAD`) in this finish's scratch record. On a
   retained prepared build this commit includes any permitted prose stamps made
   after preparation. Keep it separate from the preparation receipt and the raw
   checkpoint backup. If step 5 accepts more local work, record that accepted
   local tip again before fetching; never set this baseline from a fetched ref.
   On the retained-preparation path, capture that same commit with
   `pr strays --accept-prepared <accepted local hand-over commit>` before any fetch
   or rebase. This requires this session's ownership, matching published preparation
   and raw backup, and only permitted prose changes since preparation. It pins the
   accepted commit separately and writes `<git dir>/claude/strays-accepted.json`.
   New prose paths can extend ownership; existing paths still need the raw proof.
   If step 5 accepts further prose, capture its new local tip again before fetching.
   New code uses ordinary curation; damaged or mismatched evidence needs resolution.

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
   deployment/drift command below stays local even when the code check uses CI. Unavailable CI
   explains its local fallback in one line. Local suites use the scoped line and pass memory
   under `CHECK_SLOTS`; `--only <script>…` reruns named failures locally, and `--full --fresh`
   reruns the whole line for changes outside what scope or memory can see. `SKIP` and `PASSED`
   count as passing. A killed script (`rc=137`, `rc=143`, `INTERRUPTED`) is rerun with `--only`.
   A prose `check:` is run by hand. The check-owned list of commands with private inputs runs
   here beside CI without a slot, including the publish gate `helloworld check . --ref HEAD`;
   their results count in the summary and a missing private word list fails the check.

   Run a long check with the Bash tool's `run_in_background`; its first line names the log
   folder. It passes only with exit 0 and a summary ending `DONE <n>/<n>`; `PASSED <when> CI`
   reuses CI, while still running the commands with local inputs.
   **`--unattended`**: the launcher runs with background tasks off and a cap on each Bash call, so
   `run_in_background` is not there and a foreground check is killed. Start it in one call as
   `mkdir -p <dir> && nohup <check's path> <this worktree> --ci --ci-no-merge --out <dir> > <dir>.out 2>&1 &`
   (`<dir>` under the scratchpad), then poll `<dir>/summary` in later calls, each under the cap, until
   its last line starts `DONE`, `FAILED`, `INTERRUPTED` or `REFUSED`; `<dir>.out` holds what it printed. Keep
   polling in this turn: a turn that ends to wait is a stop. Unattended, bin/check runs the check line
   from `origin/main` on the local road, never the branch's (its first line says so; check-slots items 3–4, 2026-10-19).
   Substitute `--local` for `--ci --ci-no-merge` on that road.
   An `ABSENT` line is a script main added after this branch forked; step 11.1's rebase brings it, and
   it is not a failure. An `UNRUN <command>` line (exit 3) is one only this branch's line has: run each
   by its own Bash call — `nohup` and poll the same way when it runs long — and the check passed only
   when each exits 0.
   **Off a Mac** (the Linux node; node-lands, 2026-10-31) wharf-runs' and sextant's macOS-only suites print
   `not run on this host (a macOS run of this line covers it; …)`: the check passing here, as a
   `SKIP` is — the pull request's `check` on a macOS runner runs them, and `pr merge` waits for it. Name them in the report. A publish
   gate that refuses with `no private word list` is a host missing its list (`wharf-runs/install.sh --check`
   names it): a failed check, the owner's to fix — never a skipped gate.
   **A red that main shares** (the finish-stops study's D2-B, the owner's pick of 2026-11-30): when the check ends
   red (exit 1) with no `rc=… CI <name>` line red, or an UNRUN command run by hand above fails, run `check <this
   worktree> --main-red <its --out folder>` before calling the check failed, never your own reading of main's red
   (attended: the Bash tool's `run_in_background`; unattended, in one call: `rm -f <that folder>/main-red.json && nohup
   <check's path> <this worktree> --main-red <that folder> > <that folder>.main-red.out 2>&1 & echo $! > <that
   folder>.main-red.pid` — never the check's own nohup line, whose `--out` and CI options it refuses — then poll in
   later calls until `<that folder>/main-red.json` exists or `kill -0 "$(cat <that folder>.main-red.pid)"` fails; an
   exit with no JSON is a stop, `<that folder>.main-red.out` quoted). It runs that run's UNRUN
   commands again under check's own rules (one only this branch's line has is refused there unattended: a stop; a run
   with UNRUN lines needs `--hand-failed <command>` for each whose hand run failed, or `--hand-all-passed`, and one
   named failed that passes on this rerun is a stop, as a failed hand run stays a failure), then
   the red ones on main's tree at the branch's base on this host, and compares by case. Exit 0 (`MAIN-RED LAND`): the
   check counts as passed; put
   `<that folder>/main-red.md` verbatim at the top of the step 10 report (step 11.3 makes it the PR body), so a reviewer
   sees why it landed. Exit 1 (`MAIN-RED STOP`): the check failed, as before, the reasons in that file quoted in the ⚠
   block. A red CI line, a command CI's line covers, a branch that touches a failing suite, a new failing case, and a
   command with no verdict all stop: never argue past one. A fix this run makes is a new tip: run the check again,
   then `--main-red` on that run.

   If the contract names a `live:` system:
   - Everything this branch meant to ship is deployed and the drift command shows it in
     sync. `NOT DEPLOYED` for something the branch meant to ship → deploy it; unclear why,
     or destructive (deletes, unlocks, notifies people) → ask. A live-only leftover from a
     file this branch renamed → remove it.
   - The live system's error log shows nothing new from what this branch deployed.
   - Anything this session set to a deliberately wrong value for a test is restored.
   - Surfaces that can't be deployed (UI-only config) that the branch touched: list each
     manual step still owed to the owner.

   Then **have the diff reviewed — the review gate** (docs/record/review-gate-2026-10-02.md, the owner's
   D1–D7, since 2026-10-02). Two reviews in parallel, then one merged list:
   - **Covered already?** Commit any fix this step made first (`covers` refuses a dirty tree), then
     `git fetch -q origin` and `build-review covers <this worktree> --base origin/<main>`. Exit 0
     (`covered: …`) means the build's own review loop ended clean and its last review read the same code
     change: skip the plan, the agents and the merge; run `review-gate skipped --why "build-reviewed clean"
     --base origin/<main>` (it asks `covers` again and logs nothing on a no) so the log still counts the
     landing, and say "review skipped: <its covered line>" in the step 10 report. Any other exit prints why
     not (a capped, held or died loop, code changed since the last review read it, no build-phase review
     line, a principal build, no record): review as below. docs/finish-second-review-2026-11-02.md's D1-B (the owner, 2026-11-02: on four
     build-reviewed landings this second review found no S1). A code fix this finish made (the check's)
     changes the code hash, so `covers` then says no and the review runs. A skip here is asked again after
     step 11.1's rebase.
   - **Plan.** `review-gate plan` (in the worktree) counts inserted lines
     against `main` and reads the week. It names the reviewer agent (`reviewer-high`, or
     `reviewer` at xhigh for over 1,000 lines or where the project has its own) and the
     arguments for the `code-reviewer` agent's `/code-review` run. A `⚠` line means the size
     is a guess: run it from the branch's worktree. A review its row in `settings/models.json`
     turns off prints `not spawned`: spawn only the other. `plan refused` (a bad table, a stray
     `GATE_*` variable): fix what it names, or run both as above and say so in the report.
     The small lane names one reviewer under 100 inserted lines off classes 1 and 2.
     Spawn only the named agents; write `[]` as the code-review report when that lane omits it.
     A principal build (the owner marked it principal: pass `--principal`; a branch whose brief names a
     principal tier is found without it) prints `principal:` and gets the top tier at any size; when
     it says the week holds it, its line routes the review (`account pick --repo`, pick's own room:
     the planned reviews are spawned on Opus; S6): spawn here when it names this session's login, start the
     finish on the login it names otherwise, by the `autofinish-run` line it prints (unattended: stop,
     naming it), wait for the reset when it
     says so, run `review-gate plan` once more, a minute on, when it says no login could be read (and
     stop if it says so again), and fix what it names when it says no reset lifts it. A reviewer the
     project's rules put on Fable for an area this branch touched (below) is outside the route, which
     reads Opus room: stop and say so (no project does today). Never spawn a lower tier for a principal
     build (docs/principal-tier-2026-10-26.md S5).
   - **Spawn the planned agents in one message.** The reviewer with `model: "opus"`, or `"fable"` where the
     project's own rules put an area this branch touched on Fable — never `inherit`, or a
     session that ran on Sonnet reviews its own work at Sonnet. Brief it with the branch, the
     worktree path and the intent in a few lines; its slice is `git diff main...HEAD` and the
     files that diff touches. The code reviewer with `model: "opus"`; brief: the worktree path
     and the plan's arguments, nothing else. Both read the diff, not this conversation, which
     is why this costs less than reviewing here.
   - **Merge.** Write each agent's final report verbatim to a file in the scratchpad, then run
     `review-gate merge --phase finish --reviewer <file> --code-review <file>` with a
     Bash timeout of 600000 (its model call stops at 7 minutes). It prints one list,
     duplicates merged and sorted by severity, S1 first, with a `⚠` on any cited file:line
     that does not exist. It never fails the step: a `⚠` line at the top says what it could not
     do, and then both reports are read in full instead; so does no output at all. Jev answers
     the same pairs in shadow and only the log sees it (D4, until 2026-10-16). The same log
     line records the branch's non-doc diff size, its confirmed (`WRONG`) findings by severity
     and the models that built it, read from its transcripts — zero tokens, nothing to do here;
     `usage-report numbers` turns it into WRONG per 100 lines (model-routing section 7, S-E).
     Pass `--base <ref>` when the branch is not against `main`.
   - **Check every finding against the code before fixing it**: the merge sorts, it does not
     judge (D5). A `/code-review` finding carries no evidence line, and the skill raised about
     2.4 false findings a run on the bench. Fix every real S1, S2 and `WRONG` now; real edges
     left unfixed are routed through `todo-md route <this worktree>` (item 5 below: `todo-md file
     --loop finish:<branch>` where filing is on; otherwise no `TODO.md` line, as before) and named in
     the step 10 report, the rest (refuted, `OK-BUT`) listed there as not real, and anything left
     unresolved is an open item for step 4.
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
        lowered: `verdict: WRONG` only for a defect this branch's diff brings in, shown on its `evidence:`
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
        text. Its report goes to a file in the scratchpad. Its `WRONG` blocks with evidence are the real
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
        the step 10 report, which step 11.3 makes the PR body, and fix by it.
     3. **Check** the committed fix through the PR as step 11.1–11.2 below: curate and rebase
        before its CI run, with the next review in parallel only when no ask or stop remains — except in the round
        at the cap, whose next review is the narrow round's: record the round (4) first, then step 6 (a review logged before the record reads
        as the round's own, and leaves the narrow round no fix to read). Use step 1's local road when CI
        cannot answer (`--fresh` when the fix left the tree as it was), and fix what fails.
        **Asks after the checked fix.** For an ordinary round, once the rest is fixed, curation is complete and the
        check is green, write each ask as a D-item in the fix round's brief, recreating `docs/handoff/<today>-<topic>.md` if curation
        removed the seed brief (the stop's shape below, its title quoting the `ask` line's reason,
        `— a deletion (delete)`). Commit it with an `Ask: <the brief>#D<n>` trailer (helm's ask poll reads a brief's
        D-items only by that trailer, and stalls' asked exemption only from the poll), then relay it — helm's
        `bin/ask relay <the brief> D<n>` (no skipper: S2's standing record files the card). Keep that path and D-item
        on the branch's tip: do not run curation or step 5's brief removal after relaying; go to 4 and the stop below.
        At the cap (7), use this commit/relay procedure after its already checked fix and recorded narrow round;
        fix nothing else and run no additional check, curation or round for the ask.
     4. **Record**: `build-review round <this worktree> --phase finish --verdicts <the verifier's file>
        --fixed <n> --left <n> --check green|red --reviewers <planned agents, comma-separated> --note '<S3s
        and refuted, counted; each pick taken>'` — `--phase finish` right after the worktree, once (the
        landing's allow rule names it so; the record is `build-review-finish.json`, never the build's,
        which `covers` reads); `--found 0` in place of `--verdicts` when the list held no S1, S2, S? or
        `WRONG` item.
        With asks and no stop, once the rest is fixed and checked and the asks committed and relayed as above,
        end the recorded loop `--outcome asked --why 'D<n> asked of the skipper'` (its own end: helm's stalls and
        the lander read it as an ask, never a fix round owed). End on the stop's ⚠ block, its first line
        `⚠ step 1 — review: D<n> asked of the skipper` (autofinish-run reads it as G1r, the gate stalls' asked
        exemption reads), naming D<n> and the relay's line in place of a fix round's dispatch, as the `Redesign?`
        road's block does, then the line `bin/ask relay` prints. The answer starts the branch's next run; skip 5
        and all later landing steps in this run. Beside a stop, its held/cap road holds and its brief carries the
        relayed D<n> too.
     5. **Again**, the review as above (plan, the named agents, `merge --phase finish`) then 1–4, while
        `build-review` grants a round: it refuses one (exit 4) once a round confirmed nothing with the check
        green and its review read the tip, or once a round's confirmed findings all sat below the bar
        (`wharf-runs/build-review-bar`, by default a confirmed S1 or S2 on a code path, docs and `tests/` left
        out) and their fixes touch only the paths those findings name, none on `autofinish_exclude` (the round's
        line says so: fix those in passing or record the unfixed ones — ask `todo-md route <this worktree>`: on
        `issues <dest>`, exit 0, write confirmed class A and B defects as one JSON list in the scratchpad, each
        object carrying `finding`, `where`, `found` naming this branch and the landing review, `class` `A|B`,
        `size` `xs|s|m|l`, `auto` `yes` or `no — <why>`, `reversible` `yes|no|unknown`, `done_means`, `key`,
        `body` of about 45 lines at most (the whole issue, its 9 head lines included, is held to 60 lines and
        4,000 characters), and optional `more` for longer evidence, and run `todo-md file <this worktree>
        --json <file> --loop finish:<branch>`, which files at most `wharf/bug-file-max` quiet issues for the
        loop, class A first, and lists the rest one line each in one comment on its first, an `outbox` receipt
        counting as recorded and class C, class D and refuted items never filed; on `todo <why>`, exit 1, no
        `TODO.md` line, as before this road — and name them in the step 10 report, citing `issue [<key>]` (or
        its `outbox <op>` receipt) where filed, then the clean end), and one past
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
        `covers` vouches past, never a runner, fixture or helper), or touches an `autofinish_exclude` path is refused by
        that end: end cap instead. **`fix-and-review`** (exit 0, the same key at `fix-and-land`, a finding naming an
        `autofinish_exclude` path): fix only its printed items as in 2, commit and check green as in 3, then run
        `build-review cap-action <this worktree> --phase finish --check green` to record the checked fix tip. Run
        `build-review narrow <this worktree> --phase finish`, following 6 over the range and findings it prints:
        one narrow review of this gated fix, in this same loop and run, with fresh verification, fixing nothing,
        recorded with `--fixed 0 --check green`. No real findings and no UNVERIFIABLE S1: end `--outcome clean`
        and continue to step 2; this run lands. Anything real, or the fix or review cannot be completed: end cap or
        held and take the stop below. No further fix, cap action or review follows this final round. A moved tip
        needs its own green check recorded again before the review; code outside the printed heads (bar a suite
        `covers` vouches past) refuses the grant. Never use `fixed-at-cap` for a gated fix.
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
     under 100 inserted lines, otherwise the configured cap; the
     build's own; never a second loop). Past it (and its narrow round, where one ran) with findings left that the cap's end
     (7) did not land, the stop's fix round below is the one the tick dispatches
     (`autofinish-run lander round`, S3's road: one round, `--priority high --pin here --why …`, the build's skipper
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
     starts the branch's next run, and that run acts on it (dispatch's build prompt). Attended or not alike.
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
     topic the branch's own (dispatch finds the brief by it), a `## Fix round <date>` section appended
     when that file is the seed brief itself, and the brief's last `#` or `##` section either way (each D-item in `agents/architect.md`'s `- **D<n> — …**` line shape, inside that section or under a `## D-list` right after it), so dispatch reads the round as one whose landing was asked already and hands it over whatever the landing switch says (framework-overhead S11) — holding each real finding left, verbatim from the
     verifier's report, each choice left as a D-item (its options' trade-offs table, `Reversible:`, `➤ Recommended:`, an empty
     `➤ Answer:`; the shape in `agents/architect.md`) and the picks this run took. Then the first **Do this now** block holds one line, that round's
     dispatch, at the landing's own priority (`priority` in `autofinish.json`), else `high`:
     `<dispatch's path> <branch> --repo <the primary checkout> --priority <it>` — a finish ranks ahead of
     a build of the same priority, and its fix round is the finish's tail, so never a plain `normal`
     dispatch that waits behind the fleet's builds. The launcher's line, for a fix made by hand instead, goes
     in a second **Do this now** block of its own, headed as the alternative: a block is pasted whole, so never
     both lines in one (the landing review: pasting one block ran the fix round and a second landing at once). `autofinish-run` puts the same dispatch line on the PR (`fix_round_line`),
     and helm's G1r card names it.

   Skip the review only when the diff changes no code or config (prose only), and say so —
   never in the vault, the repo `pr route` answers `route: vault` for (an `in_place` path git
   tracks on the base): every gated path there is reviewed, prose included, and it launches
   through `knowledge-commit` (step 11). There, also match `git diff --name-only main...HEAD`
   against `in_place` now, and take any hit off the branch before step 5: `--in` refuses it at
   the end. `route: pr` — no `in_place`, or every entry the base's `.gitignore` ignores or tracks nowhere, as a scope's knowledge
   home (`knowledge-home init`) keeps memory/, dreams/ and evolve/ — launches as a plain PR repo through
   11.1–11.4 (the owner, 2026-10-31: a scope's knowledge repo uses the PR workflow, not the vault's).
   Its review is a plain PR repo's too, a changed rule (evolve-in-place-followups, 2026-11-29): until
   then `review-gate` and `build-review` read any `in_place` as the vault's full review, prose
   included, and about 42 of one anchor's last 99 commits, docs only, paid it. Both now judge by the
   same judge as `pr route`: a `route: pr` repo takes the docs lane and the prose-only skip like any
   repo, and only the vault keeps the full review and its preparation road. Anything but a
   `route: pr` line (a traceback, no output) takes the vault's road.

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
   For a landing whose launcher says "This is a done build handed to its landing", first remove
   the obsolete landing-only questions it names from the build digest; never fill in an owner
   answer for them. The launcher's explicit `Stamp owed:` list is bookkeeping the build could
   not write, including a doc on another branch: carry each doc and step into the PR body as
   owed and pass those status marks through this gate, those alone: a step its `Still open:`
   list names, or any the `Stamp owed:` list leaves out, holds as usual. Never stamp another branch. All other
   open steps, real unanswered decisions, unfinished implementation and review findings still
   hold. This exception belongs to a handed build; an attended finish keeps the usual gate.

   First the **open steps** (entry D6-A of
   the layer's docs/design-docs-2026-10-14.md): `keel landing` (keel's own verb) — its
   `pending board feedback:` lines first: a board Save left feedback in a worktree's intake while a
   session held it. For a line naming this worktree, which this session holds, run the command it names
   (helm's `ask apply`) here, as a dispatched run does at its start, then run `keel landing` again; a row
   apply keeps says why and holds the branch as an open item, and so does a line naming another worktree.
   Then:
   `overruled:` and `unread answer:` lines are open items too: stop for the redo and build record, or the owner's listed pick, respectively.
   exit 1 lists each step a brief this branch added names (its `Steps:` line) that the Course doc
   does not mark done or superseded. An unattended finish then runs `keel landing --mark` once and
   reads its exit as `keel landing`'s (its exit 3, `wait:` lines, or a `memo:` error leave the step open: a
   refusal like 1): the lander's mark (stuck-ships S6), which writes `done` for a
   step only where the step's own commits changed code outside `docs/` and the seed paths and the
   build's review loop ended `clean` in this host's `build-review` log, commits with `Marked-By: keel
   landing`, and says why it left each other step. A step still open refuses this branch: write
   nothing yourself (no `keel step`, no Status line — only the build session, `plan digest`, Aurora
   and that mark write a step's status), stop here and list them as open items; the session that
   built the step marks it, or the owner decides. Then build one list, from four sources:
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
     for the owner. The owner's rule, given twice (2026-09-24, 2026-09-25).
   A review finding a land-split carried (`build-review carried <this worktree>` exits 0; rabbit-holes S8) is recorded
   already: the split's step in its Course doc holds it and owes its design pass, so it is carried forward, never an
   open item here — unless it is an S1, which stops the landing.
   If the list is empty, say so explicitly ("No open items"). If not, **stop here, before
   Phase 2**, and warn the owner:

   > ⚠ N open items before this branch can be finished:
   > 1. <item> — <where it's recorded, or "not recorded anywhere">

   For each: address it now, carry it forward (ask `todo-md route <this worktree>`: on `issues
   <dest>`, exit 0, file a confirmed class A or B defect with `todo-md file <this worktree>
   --json <file>`, using the JSON keys of step 1's review gate, item 5 — an `issue [<key>]` or its `outbox` receipt
   counts as recorded, as a seed does, and is never written to `TODO.md`; on `todo <why>`, exit 1,
   or for decisions, physical or owner steps and non-defect work, write it in the right doc's open
   section or `TODO.md` — never only in memory or chat — or hand it off with `/todo handoff` when
   it would earn a session of its own; a seed counts as recorded, name its branch), or
   drop it. When a stop hands over a doc with `keel line <doc>`, follow its stderr: where it
   says the lookout's watch or its pass hails this session (the lookout is armed on this host
   and already reads the doc's page), no wait is needed; start `keel sheep wait <doc>` where it
   names `sheep wait` instead. Continue to step 5 once the owner has decided every item.

   **Nothing to launch** (docs/record/branch-reaping-2026-10-04.md E5): when `git rev-list --count
   main..HEAD` is 0, or every commit in it is a `Seed:` commit, and `git status --porcelain`
   is empty, there is nothing to curate or merge — a seed whose task turned out done, a branch
   opened and never written to. Skip steps 5–11 and end with `Nothing to launch: <branch> is
   empty (<nothing committed | seed, nothing committed after it>) — the session-start hook reaps
   it after 7 days idle, kept 7 more as refs/archive; nothing for the owner`, then the fixed closing
   line. Never delete the branch or its worktree yourself: the hook is the only reaper.

5. **Commit the wrap-up** as one checkpoint: write `commit-summary.md` in the scratchpad,
   then `git add -A && git commit -F <scratchpad>/commit-summary.md`. A `docs/handoff/*.md`
   on the branch is the seed brief this session started from: `git rm` it first, or `git mv` it
   to `docs/<topic>-<date>.md` when it became the record — and either way `git rm` any `.review`
   (`pickup seed --from`, confidential-reach S5) or `.save` (the lookout's `pickup seed --save`,
   rabbit-holes S5) beside it: a `.review` left without its brief makes every later dispatch of
   the branch refused for good (S6's sixth review). A prepared spawn's `.review` sits on the tip with no brief
   beside it (overhead-s7 D7-A: preparation keeps it, and the seed commit that brought it, until here): `git rm`
   it too. Such a branch never takes the retained-preparation path: its prepared history holds that seed commit,
   which must not reach `main` (the core judges a later seed of the same path by the oldest commit adding it), so
   `pr strays --accept-prepared` refuses it and step 8's ordinary rebuild curates it away.
   `docs/handoff/` never goes to `main`, and doing it here keeps step 9's proof clean.
   On the retained-preparation path, commit any accepted prose and refresh
   `pr strays --accept-prepared <new locally accepted commit>` before the fetch below.
   Then **take in what GitHub has**: `git fetch -q origin <branch>`, and if
   `git merge-base --is-ancestor origin/<branch> HEAD` fails, someone committed on GitHub —
   the owner answering a memo in the web editor (`/keel`) is the usual one. Run
   `keel pull <memo>` for a memo (it names the answers
   that changed), else `git rebase origin/<branch>`, and act on those answers before step 6:
   step 11 force-pushes, and a commit it never took in is gone (2026-09-25).
   Then **stamp the review status** of each D-list record the branch adds or changes:
   `keel status --stamp <doc>` per record with `➤` lines
   (`docs/<topic>-<date>.md` or `docs/record/…`), and commit (`Docs: review stamp`) — the record keeps whether the owner looked at it
   (`· review: unseen → stood` on its banner line; E14 of docs/autofinish-design-2026-10-02.md).
   It prints "not a record" for any other doc, whose review banner it leaves alone; it does rewrite
   the Keel `Status:` line of the doc and of every file of its set, so commit what it changed.

## Phase 2 — Curate history

6. `touch "$(git rev-parse --git-dir)/claude/finishing"` — the checkpoint hook stands down.

   **If this `/finish` is abandoned from here on — interrupted, or the session ends —
   `rm` that marker.** While it exists checkpoints are off for every session in this
   checkout, not just this one. The hook ages it out after 2 h and reports that it did,
   but until then work goes uncommitted.

   Then run `keel landing` once more: from the marker on, helm's drain holds a board feedback Save
   back, but one saved between step 4 and here sits in this worktree's intake, which step 11's
   `ExitWorktree remove` would delete. A `pending board feedback` line naming this worktree: run
   the `ask apply` it names, commit what it wrote as wrap-up, and run `keel landing` again, before
   step 7.
   An `overruled:` or `unread answer:` line still holds here: stop for the redo and build record, or the owner's listed pick, respectively.

7. **Plan the final commits**: one change per commit in the repo's style (`Area: what
   changed` — see `git log main`), docs with the change they document, tooling on its own,
   copy-only changes in their own commit if the project keeps a voice. Checkpoint churn
   disappears (a change made then reverted on the branch isn't in any commit).

8. **Back up, then rebuild.**
   A prepared build whose current coverage still vouches for this code, with no new
   code wrap-up, keeps its prepared commits: skip the rebuild, retain its preparation
   receipt and raw backup, and run the current strays and message proofs in step 9.
   The build already proved curation preserved its wrap-up tree; its preparation receipt
   pins the seed brief it intentionally removed (the raw backup may be a later round's raw),
   so do not demand a second raw-tree equality proof against that brief. The ordinary path
   below applies otherwise, and always to a prepared spawn, whose prepared history holds
   its seed commit (overhead-s7 D7-A; `pr strays --accept-prepared` refuses it).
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
   tree, so the commit undoes everything main gained since, and step 9 still prints nothing —
   ec782b3 deleted five docs and a lessons section #276 had merged 82 seconds earlier
   (2026-10-11). Moving onto origin is step 11.1's rebase. Step 9's `pr strays` catches it
   before the push, and `bin/pr ready` and `merge` refuse it again (`--drops-ok` only when
   the PR truly means it, never unattended). Redoing a bad rebuild starts from
   `git reset -q --hard <branch>-raw` and skips the backup line: run again, it would save the
   bad tree as `-raw`, and every check here would then pass it.

9. **Prove nothing changed** on the ordinary rebuild: `git diff <branch>-raw HEAD` prints nothing.
   On the retained-preparation path, the validated accepted-local baseline accounts for permitted
   later prose; keep the original raw backup and skip that raw-tree equality check as step 8 says.
   **Then prove nothing
   of main's is undone**: `git fetch -q origin && pr strays` (`--local`
   for `/finish --local`, offline, and on a repo with no remote — `pr status` says `the forge is none` — run `pr strays --local` alone, no fetch) prints `strays: none` — the diff above cannot see a path
   main gained, so this one judges the PR against the validated accepted-local tip when retained,
   otherwise `-raw`. `strays`, `ready` and `merge` validate that same baseline anew; a damaged,
   foreign or stale record refuses the gate. A list: redo step 8 as it says.
   **Then, where the repo has a public twin, prove the curated messages publishable** (helloworld
   S7; the owner, 2026-10-20: "any repo that has a public twin applies these rules at private commit
   creation before PR merge … publishing should still check"). The publish replays each commit's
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
   here**, attended or not — the commits it names and each hit under them: reword that subject or
   body (a sha, a ref or an id said in words, a private word left out; Orca is public and passes).
   The last commit: `git commit --amend -F <msgfile>`; an earlier one: redo step 8 from
   `git reset -q --hard <branch>-raw` (skip the backup line) with the reworded message files. Then
   step 9 and this scan again; the trees are unchanged, so its diff still prints nothing. Exit 2
   (a word list that does not read, a variable naming a missing one, a repo git cannot read):
   `rm` the `finishing` marker and report it — never skip the scan past it. A sibling repo
   (step 11) with a public twin gets the same scan before its push, `--repo <its worktree>`.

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
   omitted when nothing launched; `<SHIP_EMOJI>` is three or four of the ship emoji, picked
   as the no-op path above says, never the same three twice in a row. Fill the outcome and evidence from the report obligations
   below; the template is their frame, not a reason to leave any out.

   Every PR or issue number in it is a link with its summary (the rule at the top).

   **Use the gate's own owed-items list.** Write the draft with the Write tool, then run this
   preflight in the session itself (keep its environment: the unattended and skipper markers
   change what the reply owes), `<draft>` being the draft's absolute path:

   <!-- finish-report-preflight -->
   ```bash
   paste-paths --check-reply <draft>
   ```

   This runs the same checks as `--stop-hook`, with the draft as its last message and the
   real turn's earlier messages and tool calls retained; it finds this session's transcript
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
   - a principal build (step 1's `principal:` line): the `principal-worker`'s pre-mortem and Receipt,
     verbatim from its hand-back, and the commit the review gate reviewed; a Receipt whose commit is
     older than the branch's tip says so. A dispatched principal run has no hand-back: quote them from
     its commit bodies or the bundle where the run wrote them, else say `no pre-mortem or Receipt
     recorded` — never write one here (docs/principal-tier-2026-10-26.md S5)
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
   - what this branch **carries**: `pr carried` prints one
     `Carries: <branch> (<kind>, [repo#n (title)](…/pull/n) | no PR)` line per other `claude/*` branch this session
     took content from — the checkpoint hook recorded each one, pinned to the commit it saw,
     when a `git merge`/`rebase` (a whole branch) or a `checkout <ref> -- …`, `cherry-pick`,
     `cp` from a sibling worktree (a part of one) was allowed to run (D2, 2026-09-24). Paste the
     lines verbatim; they reach the PR body through step 11.3. A record is a pointer, never
     proof: at step 11 the other branch's PR closes only if, after the merge, its content is
     proved on origin/main (an ancestor of it, or every file it changed identical there);
     otherwise it stays "not on main, carried by this branch, not proved" — say in the report
     whether its remainder is still wanted. Leave the record itself alone: `pr merge` proves
     before it closes, so a line you doubt costs nothing
   - what **shipped**: one line per branch this `/finish` launches (and any other plain
     branch merged since the last `/finish` here) — the list the owner can stop tracking.
     Lead the label with a few random ship emoji, as in the no-op path above
     (`⛴️ 🚤 ⛵ **Shipped:**`) — the owner's celebration, not decoration to skip

   Commits from another session are a reason to pause and ask before merging — this
   automatic step is for a session finishing its own solo work, not for folding in
   someone else's commits unreviewed. Everything else above is reporting, not a gate:
   proceed straight to step 11 in the same turn, and after the merge end with the
   closing line — the very last thing said.

    **The vault (`pr route` says `route: vault`) launches through `knowledge-commit`, not 11.1–11.4**
    (docs/record/personal-on-workflow-2026-09-29.md): it refuses a branch carrying an in-place record
    and commits and pushes the primary's in-place dirt before the merge; 11.1–11.4 do neither.
    Keep step 1's report in the session scratchpad, never under the worktree (`--in` commits
    everything there). Then:
    1. `knowledge-commit vault --in <this worktree> -m "<subject>"`
       refuses and writes `review.diff`: the curated, rebased form of what step 1 reviewed.
    2. Give the reviewer that file and step 1's report, asking only what differs; save its
       answer in the scratchpad. A new WRONG: `rm` the `finishing` marker, back to step 5.
    3. Rerun with `--review <answer>` after the path. Launched: copy its `rollback:` line into
       the report, `rm` the marker, `ExitWorktree remove`. The PR body is the commits plus the
       review; the step-10 report stays in chat. Any `NOT launched` (or `NOT landed`) / `NOT merged`: `rm` the
       marker and report it; a refused push means GitHub moved the branch — back to step 5.
    A third repo that tracks an `in_place` path needs `knowledge-commit` taught its name first; one
    whose `in_place` paths the base ignores (`route: pr`) takes 11.1–11.4 like any repo: its in-place
    files are local state, so there is no dirt to commit before the merge (a dream the scope's pass
    lands through its records PR is not dirt either).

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
       and commit any staged derived headers before pushing or checking. This recounts the complete sets of
       the docs the branch changes against main, including identical component blobs Git skipped (an earlier
       plain merge of main can leave one stale, which a recount narrowed to `ORIG_HEAD` never sees); it writes
       no step statuses or review stamps.
       **When a build's review covers the change** (`covers`), ask `build-review covers <this worktree> --base
       origin/<main>` again once the rebase is done: a rebase that conflicted, or main's changes beside
       the branch's, change the code hash. On a no, run step 1's review (plan, the named agents, `merge
       --phase finish`) on the rebased branch in parallel with 11.2's CI wait, and fix as step 1 says before 11.3; a code fix there is a
       commit, and step 9's `-raw` proof is not re-run (the rebase already moved the tree).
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
       branch is not on origin). On the retained-preparation path of step 8, validate
       both the same branch's preparation receipt and the accepted local hand-over
       commit recorded before any fetch or rebase in step 0, then run
       `git merge-base --is-ancestor origin/<branch> <accepted local hand-over tip>`.
       This accepts permitted prose commits published after preparation while
       rejecting remote work absent from the accepted local tip. Preserve the
       preparation receipt and `<branch>-raw` separately. A missing, mismatched or
       unreadable baseline stops this path; restart from accepted local work before
       fetching, never substitute a newly fetched remote tip or the older preparation tip.
       On the ordinary rebuild path run
       `git merge-base --is-ancestor origin/<branch> <branch>-raw`. If the applicable proof fails, GitHub gained a
       commit after step 5 — stop, `rm` the `finishing` marker, and go back to step 5. The
       lease alone never catches it: the fetch in 11.1 moved the ref it compares against. The
       named tip catches what the proof cannot, a push after it: refused `stale info`, the
       same stop and back to step 5.
       Keep the PR held throughout this push and wait. For an already-ready PR without a hold
       (a re-landing), run `pr hold` before pushing: check_ci.py's hold protocol through the
       token, as an unattended run may not call `gh` (its marker, `common.CI_HOLD_NOTE`, the
       label). A hold already present without the ownership note is the owner's: `pr hold`
       keeps it and claims nothing. A draft stays a draft until `check --ci` has labelled it.
       If `pr hold` exits non-zero on a ready PR, stop before pushing.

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
       This releases only a tool-owned hold: read check_ci.py's marker and its ownership note
       from the existing PR body, never treat `MARK` alone as ownership. `pr ready` carries
       that ownership through the report edit and spends it once. An owner's unmarked hold,
       or this landing's explicit `--hold`, stays. Since this tip is already green, `pr merge`
       and automerge consume that same run; do not start another local check.
       A `lander-hold` (the lander's brake while its road's session, this one, pushes onto a
       ready PR: stuck-ships S5) comes off here for any reason, with its record in this
       Mac's `lander.json`; `--hold` then leaves the owner's `hold` on, which no later ready removes.
    4. **On the laptop (this host is `regatta/laptop`)** — the owner's `/finish` (typed,
       or asked for: "An agent may run it" above) and the gate are the approval: `bin/pr merge` (a rebase merge, or a merge commit where the repo allows only that; GitHub deletes
       the branch on merge), then `carried.py <primary checkout> --pull`
       (fetch, then discard the owner's answers typed on the primary that the branch carried line
       for line, and untracked files origin holds byte for byte — they would block the pull — and
       nothing else, only when nothing else blocks it, then `merge --ff-only`; a
       script, so it runs from a worktree where `git -C <primary>` is refused), remove the
       `finishing` marker. **Do not delete the branch** — no agent may (`git branch -D
       claude/*` and `git worktree remove` are denied by the hook; D1, 2026-09-25): GitHub
       deletes the remote head on merge and `sync.py`'s `prune_gone` removes the local copy at
       the next session start, once no worktree holds it — hence `ExitWorktree` with `remove`
       below. `-raw` stays; the hook sweeps it later.
       `pr merge` then handles what this branch **carries** (step 10): it fetches origin and,
       for each carried branch whose content is proved on origin/main right then — an ancestor
       of it, or every file it changed identical there — and whose worktree no live session
       holds, the still-open PR gets the comment `Launched via #N` and is closed (a close, not a
       deletion), the launch is recorded with its commit in `<common git dir>/claude/launched` (`landed`
       before the rename's S4, still read),
       and it prints `Carried branches launched — archived at the next session start: …`; put
       that line in the report (the hook archives them; no agent deletes a branch, D1). A
       carried branch that does not prove — a part was taken, the merge dropped
       something, or it moved on — is reported as "carried by [repo#N (this landing)](…/pull/N) but not proved on main — left
       open" and nothing is written for it. On the tap path below nothing closes; the next
       session's start note lists what is proved, or a later `bin/pr carried --launched-via <N>`
       from this worktree does what `merge` would have — it checks first that #N is this
       branch's merged PR.
       **A repo whose `.claude/workflow.json` holds `"merge": "auto"`** is the standing yes:
       the laptop's path on every host, no question. Only the layer (the owner's D9, 2026-09-25: it
       merges once its check passes — docs/record/coding-on-workflow-2026-09-25.md) and the vault
       (the owner's D2, docs/record/personal-on-workflow-2026-09-29.md) carry it. Nothing else grants it, and
       no session adds the key to another repo. Copy the
       `rollback:` line `pr merge` prints into the report, on any repo.
       **`pr merge` refuses with `NOT merged — the required check … is still running`** (since
       2026-10-23: it waits for the base's required checks on the head before merging, as the
       protection would make a non-admin token wait, and gives up after its wait): on a repo with
       automerge.yml the merge is automerge's once the check passes — say `merges by automerge once
       its check passes` in the report, remove the `finishing` marker, `ExitWorktree` `keep`, and end
       with the second closing line (the merge is owed to nobody, but the branch is not on `main`
       yet); without automerge.yml, the same, and the note says `pr merge` again once it passes. A
       `merge refused — the required check … ended failure` is a failed check: fix on the branch,
       back to step 5.
       A `NOT merged — the PR's head moved after the check` is no automerge's to finish: someone pushed
       after this landing's check (R11), and GitHub merged nothing. Never report it as `merges by
       automerge`, never push or run `pr merge` again on it: remove the `finishing` marker, fetch, name the
       PR's new head in the report as someone else's push to read, and go back to step 5.
       **On any other host (the other Mac)** — ask, then merge only on an explicit yes (the owner,
       2026-09-24: "enable agents to auto-merge PR from /finish with my explicit approval").
       `/finish … --merge` in the message that started this `/finish` is that yes, given up
       front: skip the question and take the laptop's path (D3, 2026-09-25).
       **A landing another host put in the queue** — the prompt ends `--unattended … --from=<host>`,
       which `autofinish-run`'s claimed start on this host writes from the queue entry (its header,
       Where: the entry's `from` is the host that put it, which dispatch-queue refuses to be any other,
       and an unattended caller never puts a merge; but a prompt is text, so the words are believed as
       a `--merge` in it is) — takes `<host>`'s
       path, not this host's: `<host>` a laptop (the one `regatta/laptop` names, or any line of `regatta/laptops`) is the laptop's path above,
       no question, as the same landing would have merged there. The owner, 2026-10-22: "laptop is
       mobile … That's the reason why I've asked to dispatch all possible work to [the other Mac]";
       D2-A (regatta's private digest of the lander's move, 2026-10-22; the skipper's pick on those words,
       2026-10-23): the yes belongs to whoever started the landing, not to the host it runs on.
       Changed that day: until then a landing the laptop handed to the other Mac stopped here at a
       PR for the owner's tap. It grants nothing the run would not have had on `<host>` — `--yolo`
       still never reaches this step, step 4 still stops, and any other `--from` host asks as this
       one does.
       **A repo whose `origin/main` has `.github/workflows/automerge.yml`** asks nothing: the owner
       chose automerge for it (docs/ci-automerge-rollout-2026-10-06.md, D1 = B), and step 3's
       `pr ready` already armed it, so the question would come after the answer. Run `bin/pr
       merge`, which waits for automerge to launch it, and say `merged by automerge` in the
       report; to stop one, label the PR `hold` before step 3.
       Send the step-10 draft, preflighted, as a message first, then one `AskUserQuestion`: *"Merge PR #N (<title>) into main
       now?"* — options **Merge now** / **Leave it for my tap**. **Merge now** → exactly the
       laptop's path above. Anything else, or no answer (a non-interactive session) → stop
       after step 3: remove the `finishing` marker, keep the branch and `-raw`, report the PR
       URL just above the closing line; the merge is the owner's tap on github.com, and `sync.py` brings
       `main` down at the next session start. The yes is for this PR only: never carried to
       another PR, another repo or a later `/finish`, and never inferred from "ship it".
       A repo whose `live:` runs from `main` (household's launchd job) needs its restart
       after the pull — name it in the report, run it only if the contract says to.

    **A sibling repo.** A session opened in one repo may also have committed in another,
    on a `claude/*` branch in that repo's own worktree (reached with `cd <repo> && git …`).
    Launch each such branch too, after this one and the same way: its check, step 9's message
    scan where it has a public twin (`--repo <that worktree>`), then
    `git -C <that worktree> push --force-with-lease=refs/heads/<its branch>:<its tip> -u origin <its branch>`,
    `<its tip>` read with `git -C <that worktree> ls-remote origin refs/heads/<its branch>` (11.1 fetched this
    repo only; empty output: it is not on origin, and the lease is `--force-with-lease=refs/heads/<its branch>:`
    with nothing after the colon), its full sha written into the push as step 11.2 does, and proved contained with
    `git -C <that worktree> merge-base --is-ancestor <its tip> <its pre-rebase tip>` — its `-raw` where one was
    made, else `git -C <that worktree> rev-parse <its branch>` recorded before any rebase of it (a rebased tip no
    longer holds the commits the checkpoint pushed; fetch `<its tip>` first if the worktree lacks it) — never a
    bare lease or a `+` refspec — the push shape
    the checkpoint hook accepts for another repo (`cd <repo> && git push …` is refused) —
    then `cd <that worktree> && pr ready --body-file <report>`, and
    the same merge question, one per PR. Report every PR it produced.

    **Without GitHub — the default where `pr status` says `none (no pull request: the forge is none`
    or `… is git`** (github-optional S2, the owner's A2 and A3, 2026-10-24; the forge is the core's
    `forge()`: main's committed `.claude/workflow.json` `"forge"`, else the registry, else detected —
    a github.com origin is always `github`). There is no pull request, and the gate CI stands for on
    GitHub is the whole check line passed for the exact tree that lands:
    1. `git rebase main` on `none`; `git fetch -q origin && git rebase origin/main` on `git`.
    2. `check <this worktree> --verify` — `VERIFIED` when the whole line passed for this commit's tree
       (step 2's run counts only if it was `--full` and the rebase moved nothing); otherwise run
       `check <this worktree> --full` (the nohup form above when unattended) and verify again. A
       failure is a failed check: fix on the branch, back to step 5.
    3. On `git`, push the branch exactly as step 11.2 does (its named lease, `--force-with-lease=refs/heads/<branch>:<tip>`,
       and its ancestor test first); on `none` nothing is pushed.
    4. `carried.py <primary checkout> <branch>`, then `pr merge` — on the laptop at once, on the other
       Mac on the same one-question yes as above (no answer: stop, and name `pr merge` from this
       worktree as the owner's line). It refuses without step 2's pass, fast-forwards `main` in the
       primary checkout, and on `git` pushes `main` through the repo's pre-push, which admits it only
       there (A2); never `GIT_PUSH_OK=1`. Copy its `rollback:` line into the report; a `merged
       locally, NOT pushed` says `main` is ahead of origin — report it, never retry by another road.
    The `finishing` marker, `ExitWorktree` and the closing line are as on GitHub.

    **`/finish --local` — merge into local `main` instead**, for a machine that is offline:
    `git rebase main`, then `carried.py <primary checkout>
    <branch>` and from the primary checkout `git merge --ff-only <branch>`, remove
    the marker; the branch stays (no agent deletes one). Say so in the report: `main` is then
    ahead of origin until the owner pushes it, and the other machine will not see the work until
    then — and a never-pushed branch has no upstream for `prune_gone`, so the session-start
    hook archives it once it is idle and proved launched (coding-on-workflow D4).

    Then, if this session is in a worktree, **leave it with `ExitWorktree`** — `remove`
    when the branch has just been merged, `keep` if anything stopped short. This tool call is
    the one exception to "no agent removes a worktree or a branch": by its own schema, `remove`
    deletes the worktree directory *and its branch* (not verified against a merged branch in
    practice); if the branch survives, `sync.py` prunes it at the next session start.
    Exiting moves the session's transcript back to the repo's own project directory; a
    session closed while still inside a worktree leaves its transcript under
    `~/.claude/projects/<repo>--claude-worktrees-<name>/`, where the VS Code sidebar never
    looks and `claude -r` shows it only under `Ctrl+A` (the owner, 2026-09-21; five
    sessions had gone missing that way).

    If the owner objects after seeing the report — on the other Mac, unless they said **Merge now**, nothing has merged yet: rewrite
    from `-raw` after `rm`-ing the `finishing` marker and push it again in step 11.2's shape,
    `--force-with-lease=refs/heads/<branch>:<tip>` with `<tip>` the curated head this launch last pushed, the
    sha kept at that push, never a fresh read of origin; a fetch that shows any other `origin/<branch>` is
    someone else's push: stop and report it rather than rewrite. Never a bare lease or a `+` refspec.
    On the laptop the merge is on GitHub already; `git revert` as `pr merge`'s `rollback:` line says (the
    range after a rebase merge, `-m 1 <merge>` after a merge commit) on a new branch and launch that the same
    way — never rewrite `main`.
