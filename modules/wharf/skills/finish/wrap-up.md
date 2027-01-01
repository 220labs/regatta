# Steps 2–5 — the wrap-up

Part of the finish skill (`SKILL.md` beside this file). Read at step 2, every run: the whole text of steps 2–5, which `SKILL.md` keeps in short.

2. **Does every new behaviour have a test case?** A new behaviour with no case is an open
   item for step 4.

3. **Learnings go into the repo** (not just memory — the repo is what survives). Review
   the branch's prompts, diffs and this conversation for anything a future session would
   otherwise re-learn the hard way, and route each by the contract's `learnings:` and the
   "Where a learning goes" table (rule: engineering):
   - project or domain facts → the project's own homes
   - true beyond this project → propose it with `/promote` (it asks before writing)
   - worth other live sessions knowing this week → `/share`
   - a correction that had to be given twice → propose the check or hook that ends it
   Update auto-memory only for cross-session state the repo shouldn't hold. Don't restate
   what the commit log already says.

4. **⚠ Gate — no open items left.**
   Unattended, a done build handed to its landing: read `<this skill's base directory>/unattended.md` now, in full,
   and follow its step 4 part first.

   First the **open steps** (entry D6-A of regatta's docs/design-docs-2026-10-14.md): `keel landing`
   (keel's own verb). Exit 0 (`landing: no brief on this branch names an open step`): none. Any other
   exit — `pending board feedback:`, `overruled:`, `unread answer:` or open-step lines: read `<this skill's base directory>/open-steps.md` now, in full, and follow it;
   a step still open stops here, listed as an open item. Then build one list, from four sources:
   - **This session's asks.** Go through every prompt in the branch (commit bodies) and
     the conversation: was each request fully done? Anything deferred ("later", "next
     session"), a question put to the owner that was never answered, a verification that was
     skipped, a step 1–2 finding not fixed.
   - **Open sections in the repo** — per the contract's `open-items:`, by default
     `TODO.md` and `grep -rn -iE '^#+ .*(open|still manual)' --include='*.md' .`
     Items this branch resolved → delete them or mark resolved now. Items this branch
     added, or in an area it touched → on the list.
   - **Auto-memory** project notes for the areas touched that say "still open".
   - **Relative paths in paste blocks** — `paste-paths $(git diff
     --name-only main...HEAD -- 'docs/*-20[0-9][0-9]-*.md')`: every line it prints is an open
     item (fix it now: spell the path out absolute). Dated digests only — a README's or
     CLAUDE.md's command reference is repo-relative by convention and is not a paste block
     for the owner.
   A review finding a land-split carried (`build-review carried <this worktree>` exits 0; rabbit-holes S8) is recorded
   already: the split's step in its Course doc holds it and owes its design pass, so it is carried forward, never an
   open item here — unless it is an S1, which stops the landing.
   If the list is empty, say so explicitly ("No open items"). If not, **stop here, before
   Phase 2**: read `<this skill's base directory>/open-items.md` now, in full, and follow it — the ⚠ warning, each item addressed,
   carried forward or dropped, and step 5 only once the owner has decided every item.

   **Nothing to launch** (docs/record/branch-reaping-2026-10-04.md E5): when `git rev-list --count
   main..HEAD` is 0, or every commit in it is a `Seed:` commit, and `git status --porcelain`
   is empty: read `<this skill's base directory>/nothing-to-launch.md` now, in full, and follow it — steps 5–11 are skipped.

5. First, once a run, and again in each sibling's worktree (`siblings.md`), `<home>/modules/regatta/bin/regatta commit-identity`
   (`<home>` as SKILL.md's head reads it): on most hosts it prints nothing. What it prints goes before `git` in **every commit, merge and rebase of this run
   in that repo**, steps 8 and 11 too (`GIT_AUTHOR_NAME=… GIT_AUTHOR_EMAIL=… … git commit …`), each value quoted (a name may hold spaces), since this host's git address names a confidential
   scope (scope-host-names); the answer differs per repo. Exit 1 is a torn scope registry: stop and name it.
   `not installed` (exit 2) is a core from before the command: nothing goes before `git`.
   **Commit the wrap-up** as one checkpoint: write `commit-summary.md` in the scratchpad,
   then `git add -A && git commit -F <scratchpad>/commit-summary.md`. A `docs/handoff/*.md`
   on the branch is the seed brief this session started from: `git rm` it first, or `git mv` it
   to `docs/<topic>-<date>.md` when it became the record — and either way `git rm` any `.review`
   (`pickup seed --from`, confidential-reach S5) or `.save` (the lookout's `pickup seed --save`,
   rabbit-holes S5) beside it: a `.review` left without its brief makes every later dispatch of
   the branch refused for good (S6's sixth review). A prepared spawn's `.review` sits on the tip with no brief
   beside it (overhead-s7 D7-A: preparation keeps it, and the seed commit that brought it, until here): `git rm`
   it too (prepared.md says why such a branch never takes the retained-preparation path).
   `docs/handoff/` never goes to `main`, and doing it here keeps step 9's proof clean.
   Then **take in what GitHub has**: `git fetch -q origin <branch>`, and if
   `git merge-base --is-ancestor origin/<branch> HEAD` fails, someone committed on GitHub —
   the owner answering a memo in the web editor (`/keel`) is the usual one. Run
   `keel pull <memo>` for a memo (it names the answers
   that changed), else `git rebase origin/<branch>`, and act on those answers before step 6:
   step 11 force-pushes, and a commit it never took in is gone (2026-09-25).
   Then, where the branch adds or changes a D-list record (a doc with `➤` lines), **stamp its review
   status**: read `<this skill's base directory>/review-stamp.md` now, in full, and follow it.
