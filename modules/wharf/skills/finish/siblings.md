# A sibling repo

Part of the finish skill (`SKILL.md` beside this file). Read at step 11 when this session also committed on a `claude/*` branch in another repo's worktree.

**A sibling repo.** A session opened in one repo may also have committed in another,
on a `claude/*` branch in that repo's own worktree (reached with `cd <repo> && git …`).
Launch each such branch too, after this one and the same way: first
`<home>/modules/regatta/bin/regatta commit-identity <that worktree>` (`<home>` as SKILL.md's head reads it),
whose answer goes before `git` in every commit, merge and rebase there, never step 5's, which was this repo's
(nothing printed, or `not installed`: none; exit 1: stop and name it); then its check, step 9's message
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
then step 11.4's `pr merge` (unless the landing ladder held that launch), one per PR. Report every PR it produced.
