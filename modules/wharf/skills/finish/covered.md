# A build's review covers the change

Part of the finish skill (`SKILL.md` beside this file). Read when the review gate's `build-review covers` exits 0 (`covered: …`), after the road's rebase: its step 1 and step 11.1 parts then apply together.

## Step 1

- **Covered already?** Commit any fix this step made first (`covers` refuses a dirty tree), then
  `git fetch -q origin` and `build-review covers <this worktree> --base origin/<main>`. Exit 0
  (`covered: …`) means the build's own review loop, an attended loop a person's session ran before /finish (this one's
  own included; a change of prose alone counts by its prose) or a vendor landing review round
  (`review: landing`, while `wharf-runs/landing-reviewer` names a vendor and the diff is off principal,
  judge and gated paths) ended clean and its last review read the same code
  change: skip the plan, the agents and the merge; run `review-gate skipped --why "build-reviewed clean"
  --base origin/<main>` with a Bash timeout of 600000 (it asks `covers` again and logs nothing on a no) so the log still counts the
  landing, and say "review skipped: <its covered line>" in the step 10 report. Any other exit prints why
  not (a capped, held or died loop, code changed since the last review read it, no build-phase review
  line, a principal build, no record): review as review.md says. docs/finish-second-review-2026-11-02.md's D1-B (the owner, 2026-11-02: on four
  build-reviewed landings this second review found no S1). A code fix this finish made (the check's)
  changes the code hash, so `covers` then says no and the review runs.

## Step 11.1

**When a build's review, or an attended loop's, covers the change** (`covers`), ask `build-review covers <this worktree> --base
origin/<main>` again once the rebase is done: a rebase that conflicted, or main's changes beside
the branch's, change the code hash. On a no, run step 1's review (review.md: plan, the named agents, `merge
--phase finish`) on the rebased branch in parallel with 11.2's CI wait, and fix as step 1 says before 11.3; a code fix there is a
commit, and step 9's `-raw` proof is not re-run (the rebase already moved the tree).
