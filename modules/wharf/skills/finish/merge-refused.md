# When `pr merge` refuses

Part of the finish skill (`SKILL.md` beside this file). Read at step 11.4 when `pr merge` prints `NOT merged — …` or `merge refused — …`.

**`pr merge` refuses with `NOT merged — the required check … has not been reported`**: ask for it with
`check <worktree> --ci --ci-full`, then retry the merge once it passes. The full ask requests the protected
context; a round can pass as `check-linux: round` while the required context remains unreported. A PR labelled
`hold` without `ci-asked` skips the Linux share until that ask. `check-linux` runs on GitHub Actions under
the legacy protected context `ci/circleci: check-linux`; that name is no reason to wait on CircleCI.
An unreported check has no running job to wait for, so do not report that automerge will land it yet.

**`pr merge` refuses with `NOT merged — the required check … is still running`**, or with GitHub's own pending
words (`NOT merged — Required status check "…" is in progress.` or `… is expected.`; landing-ci-reds) (since
2026-10-23: it waits for the base's required checks on the head before merging, as the
protection would make a non-admin token wait, and gives up after its wait): on a repo with
automerge.yml the merge is automerge's once the check passes — say `merges by automerge once
its check passes` in the report, remove the `finishing` marker, `ExitWorktree` `keep`, and end
with the second closing line (the merge is owed to nobody, but the branch is not on `main`
yet); without automerge.yml, the same, and the note says `pr merge` again once it passes. A
`merge refused — the required check … ended failure` is a failed check: fix on the branch,
back to step 5. A `merge refused — GitHub gave no reason` is read against the PR's required checks first: one
still pending is the wait above; else it is a refusal to quote in a ⚠ stop.
A `NOT merged — the PR's head moved after the check` is no automerge's to finish: someone pushed
after this landing's check (R11), and GitHub merged nothing. Never report it as `merges by
automerge`, never push or run `pr merge` again on it: remove the `finishing` marker, fetch, name the
PR's new head in the report as someone else's push to read, and go back to step 5.
