# Landing without a pull request

Part of the finish skill (`SKILL.md` beside this file). Read at step 11 when `pr status` names no GitHub forge, or for `/finish --local`: in place of 11.1–11.4.

**Without GitHub — the default where `pr status` says `none (no pull request: the forge is none`
or `… is git`** (github-optional S2, the owner's A2 and A3, 2026-10-24; the forge is the core's
`forge()`: main's committed `.claude/workflow.json` `"forge"`, else the registry, else detected —
a github.com origin is always `github`). There is no pull request, and the gate CI stands for on
GitHub is the whole check line passed for the exact tree that lands:
1. `git rebase main` on `none`; `git fetch -q origin && git rebase origin/main` on `git`; step 5's identity before
   `git rebase`, asked again by `<home>/modules/regatta/bin/regatta commit-identity` where it is not in view.
2. `check <this worktree> --verify` — `VERIFIED` when the whole line passed for this commit's tree
   (this is step 1's check on this road: never a second run of `check-road.md`'s `check`); otherwise run
   `check <this worktree> --full` (unattended.md's nohup form when unattended; `/finish --local` in a repo that declares CI is attended only, and adds `--local-why`) and verify again. A
   failure is a failed check: fix on the branch, back to step 5. Beside it, step 1's review gate (`check-road.md`'s
   review part: `review.md`, or `covered.md`) on the rebased tip, before the merge.
3. On `git`, push the branch exactly as step 11.2 does (its named lease, `--force-with-lease=refs/heads/<branch>:<tip>`,
   and its ancestor test first); on `none` nothing is pushed.
4. `carried.py <primary checkout> <branch>`, then `pr merge` — on every host, as step 11.4 (never-block
   S2), unless the ladder held the launch (`--hold`: stop, and name `pr merge` from this worktree as the
   owner's line). It refuses without step 2's pass, fast-forwards `main` in the
   primary checkout, and on `git` pushes `main` through the repo's pre-push, which admits it only
   there (A2); never `GIT_PUSH_OK=1`. Copy its `rollback:` line into the report; a `merged
   locally, NOT pushed` says `main` is ahead of origin — report it, never retry by another road.
The `finishing` marker, `ExitWorktree` and the closing line are as on GitHub.

**`/finish --local` — merge into local `main` instead**, for a machine that is offline:
`git rebase main`, then step 1's check and review (`check-road.md`) on the rebased tip, its `review-gate plan`
and `merge` with `--base refs/heads/<main>` and the reviewer's slice `git diff <main>...HEAD` (a bare `<main>` reads
as `origin/<main>`, which lacks what an earlier `--local` landing left unpushed), then
`carried.py <primary checkout> <branch>` and from the primary checkout `git merge --ff-only <branch>`, remove
the marker; the branch stays (no agent deletes one). Say so in the report: `main` is then
ahead of origin until the owner pushes it, and the other machine will not see the work until
then — and a never-pushed branch has no upstream for `prune_gone`, so the session-start
hook archives it once it is idle and proved launched (coding-on-workflow D4).
