# Nothing to launch

Part of the finish skill (`SKILL.md` beside this file). Read at step 4 when `git rev-list --count main..HEAD` is 0, or every commit in it is a `Seed:` commit, and `git status --porcelain` is empty.

**Nothing to launch** (docs/record/branch-reaping-2026-10-04.md E5): when `git rev-list --count
main..HEAD` is 0, or every commit in it is a `Seed:` commit, and `git status --porcelain`
is empty, there is nothing to curate or merge — a seed whose task turned out done, a branch
opened and never written to. Skip steps 5–11 and end with `Nothing to launch: <branch> is
empty (<nothing committed | seed, nothing committed after it>) — the session-start hook reaps
it after 7 days idle, kept 7 more as refs/archive; nothing for the owner`, then the fixed closing
line. Never delete the branch or its worktree yourself: the hook is the only reaper.
