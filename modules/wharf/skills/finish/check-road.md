# Step 1 — the check and the review gate

Part of the finish skill (`SKILL.md` beside this file). Read when the check starts, every run (after the road's rebase: step 11.1's, or `local.md`'s without GitHub and for `--local`), never ahead: the whole text of the step `SKILL.md` keeps in short — which road the check takes, when it and the review run, and how a long check is run and read. Step 11.2's check and review are these.

## The order on every road

**Order on every road (framework overhead S7).** Complete the wrap-up (steps 2–5),
curation and its proofs (6–9), and the rebase (11.1) before the last whole review
in step 1. Step 1 below describes the gates, not an instruction to review the raw
branch first. This order also applies to the local check road. A code fix in that
review loop repeats preparation before the next whole review; a narrow round
keeps its existing slice and cap rules. No code wrap-up or history curation follows
the last whole review. Prose step stamps may follow it. A later code or base move
still asks coverage again and, when it says no, runs the review on that tip.

## Step 1

1. **Check through the PR's CI on the tip that will land.** `check <this worktree>` now defaults
   to CI where a PR workflow, required checks and gh answer outside every confidential scope.
   An existing required green on this exact tree counts as `PASSED <when> CI`, including with
   `--local` where that road is open (unattended, or a repo declaring no CI); an attended `--local-why` run never
   takes the CI green, so where one may stand, run plain `check <this worktree>` first. For the CI road, apply the review-gate instructions below at step 11.2, after
   curation and rebase: start the CI wait, then plan/spawn/merge the review in parallel with it.
   The run `pr merge` and automerge wait on is that same run. No check or review of the raw tip
   is needed just to repeat it after curation. Step 4 can proceed with these two gates pending;
   step 11.3 cannot launch until the check passes and the review is clean. The local road
   also runs both after preparation, with the review alongside its check.

   A confidential repo, `/finish --local`, or a contract whose checks need deployed `live:`
   state uses `check <this worktree> --local` after preparation and after a changed rebase. A `live:`
   deployment/drift command (`live.md`, run before step 2) stays local even when the code check uses CI. Unavailable CI
   explains its local fallback in one line. Without GitHub (`local.md`'s first road, not `/finish --local`),
   `local.md`'s step 2 (`--verify`, else `--full`) is this check: start no other here.
   Local suites use the scoped line and pass memory under `CHECK_SLOTS`; `--full --fresh` reruns the whole
   line for changes outside what scope or memory can see.
   **Attended, in a repo that declares CI** (`.github/ci/share.sh` or `.github/ci/line`), check refuses an untargeted
   local run (`--local`, `--full`, `--fresh`) without a reason: every local form on this page and in `local.md`,
   `check.md` and `review-loop.md` then adds `--local-why "<the road: confidential | offline /finish --local |
   live: state | no CI verdict>"`; `--only` and `--verify` need none. Unattended runs keep the plain forms.
   `SKIP` and `PASSED` count as passing.
   A prose `check:` is run by hand. The check-owned list of commands with private inputs runs
   here beside CI without a slot, including the publish gate `helloworld check . --ref HEAD`;
   their results count in the summary and a missing private word list fails the check.

   Run a long check with the Bash tool's `run_in_background`; its first line names the log
   folder. It passes only with exit 0 and a summary ending `DONE <n>/<n>`; `PASSED <when> CI`
   reuses CI, while still running the commands with local inputs.
   **`--unattended`**: no `run_in_background` there; read `<this skill's base directory>/unattended.md` now, in full,
   and follow its step 1 part to start and poll the check.
   **Anything but plain passes** — a red (exit 1), a red CI line, no verdict (`INTERRUPTED … by no room`, `PENDING`), an `ABSENT` or `UNRUN` line, a `not run on this host`
   line, a killed script (`rc=137`, `rc=143`, `INTERRUPTED`), a publish gate refusing `no private word list`:
   read `<this skill's base directory>/check.md` now, in full, and follow it before calling the check failed — never your own
   reading of main's red; a red main shares is its `--main-red` road (the finish-stops study's D2-B).

   A `live:` system's step 1 part (`live.md`) ran before step 2 (`SKILL.md`, step 1): never again here.

   Then **have the diff reviewed — the review gate** (docs/record/review-gate-2026-10-02.md, the owner's
   D1–D7, since 2026-10-02). Two reviews in parallel, then one merged list:
   - **Covered already?** Commit any fix this step made first (`covers` refuses a dirty tree), then
     `git fetch -q origin` and `build-review covers <this worktree> --base origin/<main>`. Exit 0
     (`covered: …`): read `<this skill's base directory>/covered.md` now, in full, and follow it — the review is skipped
     here (this is already after the rebase). Any other exit prints why not.
   - **Not covered** (or no `covers` answer): read `<this skill's base directory>/review.md` now, in full, and follow it — the plan, the
     named agents spawned in one message, the merge, every finding checked against the code before it is
     fixed (every real S1, S2 and `WRONG` now) and, unattended, the fix loop.

   Skip the review only when the diff changes no code or config (prose only), and say so —
   never in the vault: where `pr route` answers `route: vault` (an `in_place` path git tracks on the
   base), or anything but a `route: pr` line (a traceback, no output), `<this skill's base directory>/vault.md`, read before step 2 (`SKILL.md`, step 1) —
   its full review, its `in_place` check before step 5 and its launch in place of 11.1–11.4. A
   `route: pr` repo (a scope's knowledge home among them) takes the docs lane and the prose-only skip
   like any repo, and launches through 11.1–11.4.
