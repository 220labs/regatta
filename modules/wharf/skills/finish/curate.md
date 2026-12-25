# Steps 6–9 — curate history

Part of the finish skill (`SKILL.md` beside this file). Read at step 6, every run: the whole text of steps 6–9, which `SKILL.md` keeps in short, and of the baseline step 0 records for step 9's strays proof.

## Step 0's baseline (recorded at step 0, read by step 9)

   Before any fetch or rebase, record this branch name and its locally accepted
   hand-over commit (`git rev-parse HEAD`) in this finish's scratch record. Keep it separate from the preparation receipt and the raw
   checkpoint backup. If step 5 accepts more local work, record that accepted
   local tip again before fetching; never set this baseline from a fetched ref.
   On the retained-preparation path, read `<this skill's base directory>/prepared.md` now, in full, and follow its
   step 0 part, which captures it before any fetch or rebase.

## Steps 6–9

A temporary stop doc (`Stop-Doc: yes`) is settled before step 6's check: `open-steps.md`, "Stop docs", which
step 4's and step 6's `keel landing` send it to.

6. `touch "$(git rev-parse --git-dir)/claude/finishing"` — the checkpoint hook stands down.

   **If this `/finish` is abandoned from here on — interrupted, or the session ends —
   `rm` that marker.** While it exists checkpoints are off for every session in this
   checkout, not just this one. The hook ages it out after 2 h and reports that it did,
   but until then work goes uncommitted.

   Then run `keel landing` once more: from the marker on, helm's drain holds a board feedback Save
   back, but one saved between step 4 and here sits in this worktree's intake, which step 11's
   `ExitWorktree remove` would delete. Any exit but 0: read `<this skill's base directory>/open-steps.md` now, in
   full, and follow its step 6 part, before step 7.

7. **Plan the final commits**: one change per commit in the repo's style (`Area: what
   changed` — see `git log main`), docs with the change they document, tooling on its own,
   copy-only changes in their own commit if the project keeps a voice. Checkpoint churn
   disappears (a change made then reverted on the branch isn't in any commit).

   **Then the open bugs this branch fixes** (issue loop S27; any branch but a `bl-bug-` one, whose riders step 8's
   lines name): `todo-md touched <this worktree> --base origin/<main>` lists the open logbook bugs whose `Where:` names a
   file the branch changed and that a line can close. Exit 1: the desk closes none of this repo's, nothing to do;
   another exit: say in the report that they were not read, and go on. Read each listed bug whose title is about what the branch changed, and check its `Done means:`
   against the diff. A bug the diff fixes gets one line at column 0 in the PR body, `Covers: issue [<key>]`: in the
   report (`report.md`) and in the message of the commit that fixes it. A bug the branch only touches, fixes in part or
   may fix gets nothing. Never a GitHub closing keyword (`Fixes`, `Closes`): the desk closes the bug once main's
   scheduled check passes over the merge, which such a word would do unproven.

8. **Back up, then rebuild.**
   A prepared build whose current coverage still vouches for this code, with no new
   code wrap-up, keeps its prepared commits: read `<this skill's base directory>/prepared.md` now, in full, and
   follow its step 8 part, not the rebuild below. One whose bodies hold a principal vendor build's answer (below)
   is never kept: it takes the rebuild.
   Before an ordinary rebuild, run `pr strays --forget-prepared`: its stray proof
   then uses the raw backup this rebuild creates. The retained path keeps both records.
   A principal vendor build's answer: before this finish's first backup line, when `git log --format=%b
   origin/<main>..HEAD` holds a block of `> ` lines under "The builder's final answer (its pre-mortem and Receipt):",
   copy that block once into this finish's scratch record; a later step 8 (a review-loop fix) never replaces it, and
   the block stays out of the final messages: `principal.md` quotes it at step 10.
   ```bash
   git branch -f "$(git branch --show-current)-raw" HEAD
   git reset --soft "$(git merge-base main HEAD)" && git reset -q
   # per planned commit:
   git add <paths> && git commit -F <msgfile>
   ```
   Step 5's identity goes before each `git commit`; not in view any more (a compaction): ask `<home>/modules/regatta/bin/regatta commit-identity` again.
   Hunks of one file split across commits: `git diff <file> > p`, trim, `git apply --cached p`.
   Final messages: subject + why; **no prompts** (they stay in `-raw`, local only); a
   `Deployed: yes|no|<what>` trailer where a live system is involved; a fix branch's (`bl-bug-`) `Covers:`,
   `Duplicate:` and `Left:` lines at column 0 in their key form, `Covers: issue [<key>]` (`Duplicate: issue [<key>]
   of issue [<lead key>]`, `Left: issue [<key>] — <why>`), each bug's newest word (a claim taken back is a `Left:` line, never left out): step 9's message scan refuses a ref, `pr ready` writes the ref form into the PR body from these and
   `-raw`'s (a key no brief resolves there as it stands, for the desk to resolve through the lead's riders marker), and the lander's size cap counts the `Covers:` ones the marker lists (S23, covers-lines-dropped, claim-lines-edges); a records import's `Records-moved-from:` line, byte for byte, in the message's last paragraph with
   Co-Authored-By and no blank line between them, on every commit that carries part of the import (the core's
   `moved_scope` reads that paragraph alone: lost or set apart, the import reads as the docs' birth to
   crew-report, keel and the decisions corpus, with no warning); each `Stood-Item:` line, byte for byte,
   in the last paragraph of the commit that carries the doc it names, or of any for a brief the branch removed (lost,
   an item that stood reads open to the owner again); the Co-Authored-By trailer.
   To redo, reset to the same merge-base again — `-raw` is the reference.
   **Never reset to `origin/main`** (or any base newer than `-raw`'s): `--soft` keeps `-raw`'s
   tree, so the commit undoes everything main gained since, and step 9 still prints nothing. Moving onto origin is step 11.1's rebase. Step 9's `pr strays` catches it
   before the push, and `bin/pr ready` and `merge` refuse it again (`--drops-ok` only when
   the PR truly means it, never unattended). Redoing a bad rebuild starts from
   `git reset -q --hard <branch>-raw` and skips the backup line: run again, it would save the
   bad tree as `-raw`, and every check here would then pass it.

9. **Prove nothing changed** on the ordinary rebuild: `git diff <branch>-raw HEAD` prints nothing.
   On the retained-preparation path, read `<this skill's base directory>/prepared.md` now, in full, and follow its
   step 9 part, which says what stands for it.
   **Then prove the records-import trailers survived.** Where `-raw` holds a `Records-moved-from:` trailer,
   read Git's trailer block on both histories:
   ```bash
   git log --format='%h %(trailers:key=Records-moved-from,valueonly,separator=%x20)' origin/main..HEAD
   git log --format='%h %(trailers:key=Records-moved-from,valueonly,separator=%x20)' "$(git merge-base main <branch>-raw)..<branch>-raw"
   ```
   (`main..HEAD` for `/finish --local` and forge `none`.) Each rebuilt import commit must show a value, and
   the set of values must equal the raw history's. A line in the body, or separated from Co-Authored-By by a
   blank line, does not count. A missing or changed value: redo step 8, keeping each import's trailer byte
   for byte on every rebuilt commit that carries part of it.
   Prove `Stood-Item:` the same way (`key=Stood-Item`, over `origin/main..HEAD` and `origin/main..<branch>-raw`):
   every value the raw history holds is on a rebuilt commit, else redo step 8.
   **Then prove nothing
   of main's is undone**: `git fetch -q origin && pr strays` (`--local`
   for `/finish --local`, offline, and on a repo with no remote — `pr status` says `the forge is none` — run `pr strays --local` alone, no fetch) prints `strays: none` — the diff above cannot see a path
   main gained, so this one judges the PR against the validated accepted-local tip when retained,
   otherwise `-raw`. `strays`, `ready` and `merge` validate that same baseline anew; a damaged,
   foreign or stale record refuses the gate. A list: redo step 8 as it says.
   **Then, where the repo has a public twin, prove the curated messages publishable** (helloworld S7). The publish replays each commit's
   subject and body, so a private word, a sha, a cross-repo ref (`owner/repo#N`, `repo#N`) or a
   session id written here would reach the twin, or stall its next publish:
   ```bash
   core="$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home" 2>/dev/null)"
   if hw="$(python3 "$core/modules/regatta/bin/regatta" which helloworld 2>/dev/null)"; then
     python3 "$hw" check-message --range origin/main..HEAD --repo "$PWD"
   else echo "message scan skipped: no helloworld"; fi
   ```
   (`main..HEAD` for `/finish --local` and forge `none`.) It scans every curated commit that changes a published
   file, checkpoints skipped as the replay skips them, and quotes its last line into step 10's
   report. A repo without `.helloworld/` at HEAD prints "no public twin, nothing to scan" — exit
   0, go on. A Mac without the word list runs the patterns alone and its last line says
   "patterns only": go on, and say so in the report. "message scan skipped: no helloworld": say
   that in the report and go on. **Exit 1 stops
   here**, attended or not, and so does exit 2 (a word list that does not read, a variable naming a
   missing one, a repo git cannot read) — never skip the scan past it: read `<this skill's base directory>/message-scan.md` now, in full, and follow it.
   A sibling repo (step 11) with a public twin gets the same scan before its push, `--repo <its worktree>`.
