# When `pr merge` refuses

Part of the finish skill (`SKILL.md` beside this file). Read at step 11.4 when `pr merge` prints `NOT merged — …` or `merge refused — …`.

**`pr merge` refuses with `NOT merged — the required check … has not been reported`**: ask for it with
`check <worktree> --ci --ci-full`, then retry the merge once it passes. The full ask requests the protected
context; a round can pass as `check-linux: round`, and its Mac share as `check (round)`, while the required contexts
remain unreported. The ask takes `ci-round` off and,
with no run going, starts the round's Mac run again, whole, once in each full ask. Where the ask says a later check.yml run
hides the head's `check`, push a new tip: no rerun counts there. Otherwise, if that head still has no `check`, rerun all jobs
of the run that holds its `check (round)` (`gh run rerun <run id>`, the id from that row's link in `gh pr checks`; never
`--failed`, which keeps the lighter share). A PR labelled
`hold` without `ci-asked` skips the Linux share until that ask. `check-linux` runs on GitHub Actions under
the legacy protected context `ci/circleci: check-linux`; that name is no reason to wait on CircleCI.
An unreported check has no running job to wait for, so do not report that automerge will land it yet.

**`pr merge` refuses with `NOT merged — the required check … is still running`**, or with GitHub's own pending
words (`NOT merged — Required status check "…" is in progress.` or `… is expected.`; landing-ci-reds) (since
2026-10-23: it waits for the base's required checks on the head before merging, as the
protection would make a non-admin token wait, and gives up after its wait): read what the line says
about automerge, the first of these that matches:
- `will not land it` (it wins over a `not armed` in the same line): it is not landing at all. A draft: `pr ready`
  again (step 11.3), then `pr merge`. A `hold` or `lander-hold`: leave it on, and report the PR as held (holds.md
  says whose it is). A conflict: rebase on the branch and back to step 11.1.
- A repo without automerge.yml (`auto-merge is not armed`, or the suffix `no automerge.yml on the base`): nothing
  watches it. Wait for the check, then run `pr merge` again yourself.
- `automerge (armed) lands it` or `should arm or merge it`, and GitHub's own pending words on a repo with
  automerge.yml (they name no automerge state): the merge is automerge's once the check passes — say `merges by
  automerge once its check passes` in the report, remove the `finishing` marker, `ExitWorktree` `keep`, and end with
  the second closing line (the merge is owed to nobody, but the branch is not on `main` yet).
- `state unread`: GitHub could not be read, so it may be armed. Run `pr merge` once more and read its line again;
  still unread: end as for `not armed`, but the report says it is unknown whether automerge will land it.
- `not armed` or `does not read as armed`, on a repo with automerge.yml: the merge is still owed, and the report says
  so. Its item reads `next: watch — the lander` (`pr stuck` reruns an unarmed PR's automerge.yml run) with its
  `checked:`; then the marker, `ExitWorktree` `keep` and the second closing line as above.

A `merge refused — the required check … ended failure` is a failed check: fix on the branch,
back to step 5. A `merge refused — GitHub gave no reason` is read against the PR's required checks first: one
still pending is the wait above; else it is a refusal to quote in a ⚠ stop.
A `NOT merged — the PR's head moved after the check` is no automerge's to finish: someone pushed
after this landing's check (R11), and GitHub merged nothing. Never report it as `merges by
automerge`, never push or run `pr merge` again on it: remove the `finishing` marker, fetch, name the
PR's new head in the report as someone else's push to read, and go back to step 5.
