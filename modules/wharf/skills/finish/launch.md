# Step 11 — launch it

Part of the finish skill (`SKILL.md` beside this file). Read at step 11, every run: the whole text of steps 11.1–11.4 and what follows them, which `SKILL.md` keeps in short.

**The vault (`pr route` says `route: vault`) launches through `knowledge-commit`, not 11.1–11.4**:
vault.md says how — read `<this skill's base directory>/vault.md` now, in full, and follow it if step 1 did not.

11. **Launch it — automatic, no approval pause, on every host.** Reaching this step already means Phase 1's
    ⚠ gate found no open items, and step 9 proved the curated branch matches `-raw`
    exactly; that is the approval. Since 2026-09-22 (D3, `docs/record/repo-sync-2026-09-22.md`) the
    launch goes **through GitHub on every machine**, and only the last step differs by host (a repo
    without GitHub — `pr status` names its forge — takes "Without GitHub" below instead):

    1. `git fetch -q origin && git rebase origin/main` (non-interactive; step 5's identity before `git rebase`, asked
       again by `<home>/modules/regatta/bin/regatta commit-identity` where it is not in view) — `main` on one
       machine is routinely behind origin, and a stale base merges the work in the wrong
       place. If the rebase conflicts, resolve it here on the branch; never on `main`.
       Never merge main into a ready branch; it must remain rebaseable.
       After the rebase, if keel supports it, run `keel merge-driver --recount <this worktree> origin/main`
       and commit any staged derived headers before pushing or checking.
       **When a build's review covers the change** (`covers`): once the rebase is done, read `<this skill's base
       directory>/covered.md` now, in full, and follow its step 11.1 part.
    2. `git push --force-with-lease=refs/heads/<branch>:<tip> -u origin <branch>` — the checkpoint hook already pushed
       the raw checkpoints and opened a `WIP:` pull request; the rewrite replaces them.
       `<tip>` is `git rev-parse origin/<branch>` as step 11.1 fetched it, the commit the proof below
       reads (empty, `refs/heads/<branch>:`, when the branch is not on origin: the push then needs the
       ref absent). Read it in a call of its own and write the full sha into the push: the checkpoint hook
       allows a lease of one word, so a `$(git rev-parse …)` inside the push is denied. Never a lease without its `=…:<tip>` (a bare one leases whatever this clone last fetched) and
       never a `+<branch>` refspec (a `+` forces past the lease): a host that lost its claim and came
       back must not overwrite a newer push (the queue-no-eat design's R11). That tip is the first push's
       only: every later push of this landing (`--ci-no-merge`'s rebase again, a red round's repeat, the
       rewrite after an objection below) leases on the sha this landing last pushed. Right after each
       successful push of this landing, the first included, write `git rev-parse <branch>` (the sha that
       push sent) to the scratchpad, and a `check --ci` that pushed the local head counts as a push of this
       landing, so write it again after one. Every later push leases on the newest sha written there, never
       on the local tip it is about to send and never on a fresh read of origin. After a
       later fetch, an `origin/<branch>` that is not that sha is someone else's push: stop, `rm` the
       `finishing` marker, and go back to step 5. The containment proof below is the first push's too.
       First prove remote containment (origin as step 11.1 just fetched it; skip when the
       branch is not on origin). On the retained-preparation path of step 8, read `<this skill's base
       directory>/prepared.md` now, in full, and follow its step 11.2 part for the proof.
       On the ordinary rebuild path run
       `git merge-base --is-ancestor origin/<branch> <branch>-raw`. If the applicable proof fails, GitHub gained a
       commit after step 5 — stop, `rm` the `finishing` marker, and go back to step 5. The
       lease alone never catches it: the fetch in 11.1 moved the ref it compares against. The
       named tip catches what the proof cannot, a push after it: refused `stale info`, the
       same stop and back to step 5.
       Keep the PR held throughout this push and wait. A draft stays a draft until `check --ci` has labelled it.
       A PR ready before this push (a re-landing), or one carrying a `hold` or `lander-hold` label:
       read `<this skill's base directory>/holds.md` now, in full, and follow it before pushing.
       Before pushing, on every landing (not only a re-landing), run `pr ask-ci --full` (through the token):
       it takes off the `ci-round` label a build's rounds left, then adds `ci-asked` pinned to `HEAD` without
       touching `hold`, so the held PR's push runs `check-linux`'s full road, never a round (a quiet no-op when no
       open PR exists yet; `check --ci` and `pr ready` remove `ci-asked` and its pin afterward).

       After the push, `check <this worktree> --ci --ci-full --ci-no-merge --out <dir>` on this curated,
       rebased tip, using step 1's background/polling instructions. Then apply step 1's review
       gate here (including its `covers` check), so the review and CI wait run in parallel.
       In a repo with no CI road keep a completed step 1 review unless the rebase changed its code.
       `--ci-no-merge` starts on a moved main unless GitHub reads the PR DIRTY, when it fails
       with `FAILED main moved;`: rebase again, push, and check the new tip.
       An exact-tree green says `PASSED <when> CI`; the explicit local-input list still runs
       here. CI or review red: fix in this run, commit, rebase and repeat this
       step until both pass. A CI red in a case this branch does not reach, or no verdict, is check.md's first (its
       one `pr rerun-red`, its bounded wait) — never a stop at once, never a fix for a red the branch did not cause. Do not push another tip between this green and `pr ready`.
       **Unattended**: unattended.md's step 11 part comes before this check. Where the scope's tug takes the head, a clean
       review ends this session with no wait for CI, and no 11.3 and 11.4.
       Step 1's repos with no CI road use the plain `check <this worktree> --out <dir>` instead (check-road.md). Carry its results
       and this final summary into the report.
    3. `pr ready --body-file <report>` (`--hold` in this `/finish`'s arguments: `pr ready --hold --body-file <report>`, then no 11.4) — renames the PR from `WIP: …`
       to the first commit's subject and puts the step-10 report in its body; opens the PR
       when the hook could not. No `gh` needed (a Mac may have none).
       **`pr ready` here and `pr merge` in 11.4 are each a Bash call of their own**, from the worktree: the full path
       `<home>/modules/regatta/bin/regatta which pr` prints, a space, the verb; no variable, `cd`, `;`, `&&` or pipe
       around it. The launcher's allow rule matches the command's text: a call it misses, such as one with a variable
       for the path, goes to auto mode's classifier, which has refused landings every gate had passed. A refused call
       is still a stop, never a reason to try another spelling. A sibling repo's calls keep `siblings.md`'s form.
       It releases only a tool-owned hold (holds.md, read at step 11.2 when a hold applies). An owner's unmarked hold,
       or this landing's explicit `--hold`, stays. Since this tip is already green, `pr merge`
       and automerge consume that same run; do not start another local check.
    4. **On every host** (never-block S2, docs/never-block-redesign-2026-11-24.md R3; the owner's D2-B of 2026-10-25:
       "let's make all machines merge their PRs. I don't recall any significant issues from merges, our CI is
       robust" — the explicit-yes question the other Mac asked from 2026-09-24 is retired) — the owner's `/finish`
       (typed, or asked for: "An agent may run it" above), or a launch the ladder did not hold, and the gate are the
       approval; `--hold` (step 11.3) is the only stop: `pr merge` (a rebase merge, or a merge commit where the repo allows only that; GitHub deletes
       the branch on merge), then `carried.py <primary checkout> --pull` (about.md says what it does), remove the
       `finishing` marker. **Do not delete the branch** — no agent may (about.md says why); hence `ExitWorktree` with `remove`
       below. `-raw` stays; the hook sweeps it later.
       `pr merge` then handles what this branch **carries** (step 10): read `<this skill's base directory>/carried.md`
       now, in full, and follow its step 11.4 part, which says what to report.
       Copy the `rollback:` line `pr merge` prints into the report, on any repo.
       In another team's repo (its `repos.json` entry says `"merge": "theirs"`) `/finish` ends at the ready PR of step 11.3,
       with no `hold` label and no `pr merge`, and reports that merging is theirs; then remove the `finishing` marker
       and leave with `ExitWorktree` `keep`.
       No session adds `"merge": "auto"` to a repo's workflow.json (other-mac.md).
       **`pr merge` refuses** (`NOT merged — …` or `merge refused — …`): read `<this skill's base directory>/merge-refused.md` now, in full, and follow it.
       **A repo with automerge, a `merge: auto` repo, or a landing another host put in the queue**: read `<this
       skill's base directory>/other-mac.md` now, in full, and follow it. No host asks "Merge now?" any more.
       A `live:` system's restart after the pull: read `<this skill's base directory>/live.md` now, in full, and follow
       its step 11.4 part.

    **A sibling repo** — this session also committed on a `claude/*` branch in another repo's own worktree:
    after this one's launch, read `<this skill's base directory>/siblings.md` now, in full, and follow it.

    **Without GitHub** — `pr status` says `none (no pull request: the forge is none` or `… is git` — or
    **`/finish --local`** (offline): read `<this skill's base directory>/local.md` now, in full, and follow it in place of 11.1–11.4.

    Then, if this session is in a worktree, **leave it with `ExitWorktree`** — `remove`
    when the branch has just been merged, `keep` if anything stopped short. This tool call is
    the one exception to "no agent removes a worktree or a branch".
    Exiting moves the session's transcript back to the repo's own project directory (about.md says why it matters).

    If the owner objects after seeing the report: read `<this skill's base directory>/objection.md` now, in full, and follow it.
