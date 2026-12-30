# What this branch carries

Part of the finish skill (`SKILL.md` beside this file). Read when `pr carried` prints a `Carries:` line (step 10), and act on its step 11.4 part after `pr merge`.

## Step 10 — the report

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

## Step 11.4 — after `pr merge`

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
open" and nothing is written for it. On a held launch (`--hold`) nothing closes; the next
session's start note lists what is proved, or a later `bin/pr carried --launched-via <N>`
from this worktree does what `merge` would have — it checks first that #N is this
branch's merged PR.

Either one then judges each open PR that this landing's body or a commit says it supersedes (`Supersedes #N` on a line
of its own, P2) or redid from the base (`Redo of #N at <head sha>` on a line of its own in the landing's body or
commits, or under the `Status:` line of a design doc on `origin/<base>` this landing belongs to, P3) as `pr close`
would, a carried one too, with or without a carry, and prints a `Supersedes:` line for each: closed, refused or not
now. For a redo planned as steps, each step's landing judges the design doc again so the last step's landing closes
once no open step remains anywhere on the base naming `#N` or its branch and `#N`'s head has not moved. That doc is
one in `docs/`, its `record`, `embark`, `tidy` or `backlog` folder, the root or a `records` folder: a line in another
folder is said to be not judged. Put those lines in the report.
