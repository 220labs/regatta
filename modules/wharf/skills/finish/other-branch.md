# /finish <branch> — finish work another session left

Part of the finish skill (`SKILL.md` beside this file). Read when `$ARGUMENTS` names a branch or carries `--merge`.

**`/finish <branch> [--merge]` — finish work another session left**. `$ARGUMENTS` names a branch
only when, flags aside, it is ONE word — `claude/…`, `#N`/`prN`, or a topic — and
`pickup show '<word>'` resolves it to exactly one open branch;
anything longer is free text.
Name the branch it resolved to in your first line. When it names one this session is not on,
follow the numbered steps below.

Already on that branch: the argument changes nothing. `--merge` is the owner's explicit yes to merge
this branch's PR, given in the same message. Step 11.4 merges on every host without it (never-block S2), so
what it adds is the person's word carried into a hand-off (cold_prompt passes it on every host): autofinish-run
counts such a start as a person's, resetting the lander's caps.
It covers this PR only (never a sibling repo's, never a later `/finish` — bar the one unattended run
`autofinish-run --merge` starts on it, unattended.md) and never answers the
open-items gate in step 4, which still stops.

**A branch this session is not on** (D3,
`docs/record/shipping-and-pickup-2026-09-25.md`). The owner's route from the phone for a branch a session
paused on the other Mac: one message in any live session of that repo. When `$ARGUMENTS` names a branch this
session is not on:

1. `pickup open '<branch>' --here` — the branch's worktree
   (from origin when that is the only copy), `.env` linked, a fast-forward, a stale lock
   released, and the context bundle. `--here` does not refuse a launched branch: run
   `pickup show '<branch>'` first, and where it says `already on main`, stop: nothing is left to
   finish. When `open` prints a ⚠ — the
   branch's session is still running, here or on the other machine; files there are not on
   origin; a divergence — stop, report it with the end-session line it printed, and go no
   further: finishing under a live writer rewrites its history. One kind of line is exempt, up to three
   of them: `⚠ named by <branch> (<file>:<line>)`, another open branch's document that names this one.
   Read the line on that branch (`git show 'origin/<branch>:<file>'`, without `origin/` where its newest
   work is only local), report it, and go on unless a ⚠ of another kind stands beside it: it is a
   pointer, no proof that the work moved, and it clears none of the stops above.
2. `EnterWorktree` with the path it printed, and read the bundle: it is the only record of
   what the branch was for.
3. Phase 1–3 of `SKILL.md`, with two differences. Gate 0 accepts a lock that is free, or expired and
   held by a session step 1 did not report running — this session takes it at its first
   write. And the commits of the session(s) that made the
   branch are the work the owner asked to finish, not "commits from another session" to pause on
   (step 10); a third session's commits still pause.
