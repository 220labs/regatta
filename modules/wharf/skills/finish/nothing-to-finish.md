# Nothing to finish

Part of the finish skill (`SKILL.md` beside this file). Read when the checkout is already on `main` with no owned `claude/*` branch or worktree and `$ARGUMENTS` names no branch: the branch this session would finish was already curated and merged, this turn or an earlier one. There is no Phase 1–3 to run. Do this instead, then stop:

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
  The **Shipped:** label itself leads with three or four ship emoji, as step 10 of `SKILL.md` says (`<SHIP_EMOJI>`).
- End with the closing line (`SKILL.md`, "The closing line"). Then stop.
