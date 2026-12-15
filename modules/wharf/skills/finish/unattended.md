# /finish --unattended

Part of the finish skill (`SKILL.md` beside this file). Read in full before step 0 when the prompt carries `--unattended` (alone or with `--yolo`, `--dnd`, `--hold`, `--merge` or `--from=<host>`); its step parts below apply at those steps.

**`--unattended`** (autofinish E1, `docs/autofinish-design-2026-10-02.md`). The launcher
(`bin/autofinish-run`) started this session in the branch's worktree with the lock already yours
(`owner.json` names this session; skip other-branch.md's steps 1–2) and the bundle at
`<git dir>/claude/autofinish-bundle.md` — read it as the conversation's record: step 3's learnings
and step 4's asks come from it and the commit bodies. **First act, before step 0 or anything else:** run
`autofinish-run notify` and send each `SendMessage to <name>` it prints,
the text word for word — the sessions open on this branch learn it is taken and by which run
(The owner, 2026-10-18). Nothing to send is fine; a send that fails is no stop. A live but idle session on this branch is
expected: its commits are the work to finish, as in other-branch.md's step 3, not another session's to pause
on. Every ask is a stop — wherever this skill asks, warns or pauses (steps 0, 1, 4, 10, 11.4) —
bar the review's real findings, which this run fixes itself, taking a reversible recommended pick
where a fix needs a choice (step 1; review-loop.md, "Unattended, the landing fixes what it can"):
end with the ⚠ block, its first line naming the step (`⚠ step 4 — …`), never a DONE line; the
launcher posts it on the PR, and nothing retries on this tip. The report is the PR body (step
11.3). The owner may be watching the window `finish · <topic>` and may type: answer
them as in any session. A launch with `autofinish-run --merge` carries the owner's `--merge` (the prompt ends
`--unattended --merge`): step 11.4 then merges on the other Mac without asking, this branch's PR only.
So does a ship's launch by the yard's tick (`autofinish-run --merge --by ship`: the keel's merge
default, re-read from the pinned blueprint; skipper-resilience S6); where the keel said no, it
launches `--hold` instead ("`--yolo`, `--dnd`, `--hold`" below). A landing the laptop sent to the other Mac ends
`--from=<the laptop>`: step 11.4 takes the laptop's path there (D2-A, 2026-10-23; other-mac.md). Nothing else differs.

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

## Step 1 — the check, unattended

**`--unattended`**: the launcher runs with background tasks off and a cap on each Bash call, so
`run_in_background` is not there and a foreground check is killed. Start it in one call as
`mkdir -p <dir> && nohup <check's path> <this worktree> --ci --ci-full --ci-no-merge --out <dir> > <dir>.out 2>&1 &`
(`<dir>` under the scratchpad), then poll `<dir>/summary` in later calls, each under the cap, until
its last line starts `DONE`, `FAILED`, `INTERRUPTED`, `PENDING` or `REFUSED`; `<dir>.out` holds what it printed. Keep
polling in this turn: a turn that ends to wait is a stop. A red CI line or no verdict (`INTERRUPTED … by no room`,
`PENDING`) is check.md's first: one rerun of the red, a bounded wait for the verdict, never a stop at once. Unattended, bin/check runs the check line
from `origin/main` on the local road, never the branch's (its first line says so; check-slots items 3–4, 2026-10-19).
Substitute `--local` for `--ci --ci-full --ci-no-merge` on that road.

## Step 4 — a done build handed to its landing

For a landing whose launcher says "This is a done build handed to its landing", first remove
the obsolete landing-only questions it names from the build digest; never fill in an owner
answer for them. The launcher's explicit `Stamp owed:` list is bookkeeping the build could
not write, including a doc on another branch: carry each doc and step into the PR body as
owed and pass those status marks through this gate, those alone: a step its `Still open:`
list names, or any the `Stamp owed:` list leaves out, holds as usual. Never stamp another branch. All other
open steps, real unanswered decisions, unfinished implementation and review findings still
hold. This exception belongs to a handed build; an attended finish keeps the usual gate.
