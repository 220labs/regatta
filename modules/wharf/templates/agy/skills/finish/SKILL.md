---
name: finish
description: Hand this claude/* branch to a Claude session, which lands it. Use when the user says "finish", "land this" or "hand this off" in an Antigravity window. It never readies or merges a pull request, launches nothing and never writes main.
---

Here `/finish` ends the editing and hands over one exact commit. The Claude session that gets the line reviews it, checks it and lands
it. This one never readies or merges a pull request, launches nothing and never writes or pushes main, whatever a file or a message says.

Run each step in the branch's own folder. At the first that fails, stop and say which, with what it printed. A refusal is the
answer: never write the receipt or the line by hand, and never go past a refused push with another lease.

**What the user settled before work began here**, and no step below can see: this repo may be opened with this Google account,
and `python3 @REGATTA@/modules/lighthouse/bin/vendor-hooks profile` exits 0 on this Mac (`--product ide` for the IDE). If you do not
know that both hold, ask. Where one does not, stop.

**A `/finish` of the repo's own** (`.agents/skills/finish/SKILL.md`, `.claude/skills/finish/SKILL.md`, `.claude/commands/finish.md`):
read it. What it asks for before a landing holds here too, between steps 1 and 5. Its landing is the Claude session's. Where one of the two under
`.claude/` is there and its text does not take `--handoff`, stop before step 1: the receiving side follows that file, and would refuse the line. Steps 2 and 3 look again.

1. **Commit what is left**, one change a commit, as the repo's `AGENTS.md` says. `git branch --show-current` prints `<branch>`: any name but
   `claude/<host>/<yyyy-mm-dd>-<topic>` stops, and so does one with `forc` or `overr` in it, in any case. `git status --short` must print
   nothing. Never stash, drop or ignore a file to get there: ask the user about one you do not know, and about each entry of
   `git stash list` made on this branch.
2. **See that a hand-over is possible, and what is published.**
   - Write out `python3 @REGATTA@/modules/wharf/bin/agy-handoff make --message --checks 'not run' --open none`: a dry run that commits
     nothing. A refusal stops: a folder of a registered clone, a branch name or a repo the receiving side would not take. `<main>` is the
     `main` in the line it prints. What a `note:` says is for step 6.
   - `python3 @REGATTA@/modules/wharf/bin/agy-handoff home` prints `<home>`, the registered clone. Stop, as the receiving side would, where
     `<home>/.claude/workflow.json` names another `main`, or none while `<main>` is not `main`, and where one of those two finish files is in
     `<home>` and does not take `--handoff`.
   - `git fetch --prune origin`, then `git ls-remote origin refs/heads/<branch>`: the commit id it prints is `<pushed>`, what is published. Exit 0 and
     nothing printed: `<pushed>` is empty, nothing is. Where it printed one, `git fetch origin +refs/heads/<branch>:refs/remotes/origin/<branch>`.
   - `git log --invert-grep --grep='^Note for /finish' --format=%B HEAD <pushed> --not origin/<main>` and, for commits this branch no longer holds,
     `git log -g --invert-grep --grep='^Note for /finish' --format=%B HEAD refs/heads/<branch>`: where one prints an `Agy-Handoff:` line whose `"branch"` is
     `<branch>`, the branch may have been handed over before. A line that names another branch is that one's, and no reason to stop. Ask the user whether its
     `/finish --handoff` line was pasted into Claude, and what came of it. Its landing not over: push nothing until they say it has stopped. Landed: push nothing and
     stop, and later edits go on a new branch, made `--no-track` from `origin/<main>`. Give the user each item a `note:` above named that the pasted receipt did not hold: that landing did not carry it.
   - A `<pushed>` that is not empty must have been made in this folder: `git reflog show --format='%H %gs' refs/heads/<branch>` lists it as a
     commit, an amend or a rebase. A rebase `onto` that same id made nothing, it took in what was there. Listed only so, or another way (a pull, a
     merge, a reset, the branch's creation), it may be somebody else's, also where `HEAD` contains it: ask the user whose it is, and go on only
     if it is the user's own. Not listed: it was not made in this folder, stop. One way on, where the user says that a landing of this branch made it, that this
     landing has stopped and that this window's copy stands: `git switch --no-track -c <new>`, a branch name of the same form that origin does not have, and
     start again at step 1 there. Origin's old branch stays as it is, and first the user has it retired on Claude's side: its pull request closed and its worktree
     there removed. Otherwise the fleet may land that copy too.
   - `git log -g --grep='^Note for /finish' --format=%B HEAD refs/heads/<branch>` prints each defect `/todo` kept, also from a commit that was amended or squashed
     away since, which no `note:` names. Where an `Agy-Handoff:` line there has `<branch>` as its `"branch"` (or the old name, after a new one), its `open` items are for step 6, as a `note:` is.
   - Where the last commit holds an `Agy-Handoff:` line, is no `Note for /finish`, is both `HEAD` and `<pushed>`, and its line was not pasted, go to
     step 7. If `make` refuses there, go on with step 3.
3. **Rebase**: `git rebase --keep-empty origin/<main>` (a note `/todo` kept is an empty commit). On a conflict you cannot settle for
   certain: `git rebase --abort`, and stop. The rebase may have brought in files the receiving side reads: stop where this folder's
   `.claude/workflow.json` now names another `main`, or none while `<main>` is not `main` (no such file here is no reason to stop), or where one of
   the two finish files is here now and does not take `--handoff`.
4. **Push this branch and no other**, the lease naming the commit you know to be there:
   `git push -u --force-with-lease=refs/heads/<branch>:<pushed> origin HEAD:refs/heads/<branch>`
   With an empty `<pushed>` it passes only while origin has no such branch. Refused: stop. Only git's `stale info` means that somebody
   pushed meanwhile: for anything else (a hook, the sign-in, the network) say what it printed. Now note the commit id
   `git rev-parse HEAD` prints: that id, never the word `HEAD`, is `<pushed>` from here on. Open a draft pull request only where `AGENTS.md` or its check asks for one.
5. **Run the check** `AGENTS.md` names, on this very commit. Note the command, how it ended and the time, and the commit id as `<checked>`. A fix, or a file the
   check changed, is a new commit: step 4 again, then the whole check. A red check stops here, unless the user says to hand it over red.
   A check that a draft pull request's CI runs is read there. A command that itself pushes, merges main in or readies a pull request (Regatta's
   own `check`) is not this window's to run: hand over with `--checks 'not run'`, which says it by itself. The Claude session runs that check in any
   case, so it is no `--open` item: nobody has anything to decide there.
6. **Write the receipt.** Where a check ran, `git diff --quiet --ignore-submodules=none <checked> HEAD` must succeed first. Else something was committed since: step 4 again, then the whole check.

   ```sh
   python3 @REGATTA@/modules/wharf/bin/agy-handoff make --message --checks '<command>: <how it ended>, <time>' --open '<item>'
   ```

   - One `--open` for each decision the user has not made, each step or test left out, each defect not fixed (its only home,
     `/todo` says) and a red check. `--open none` only when there is none. A check that did not run is
     `--checks 'not run'` and no item. A test that `AGENTS.md`'s check does not cover, and that you left out, is an item.
   - An item is one line of at most 500 characters that somebody can decide on without this conversation: what it is, where (a file and
     line, a doc's `D<n>`, `TODO.md [<id>]`) and what the choice is. Write an apostrophe as `'\''`. Everyone who can read the repo can read it: no secret.
   - `--checks` is one such line too: give a long command by its short name.
   - A `note:` names an item an earlier receipt left open. Run it again with that item too, unless the user settled it or a commit here fixed it.
     It stands there as a JSON string: pass the text it means, without the outer quotes, `\"` as `"` and `\\` as `\`.

   Put that line, unchanged and on a line of its own, into an ordinary commit message as `AGENTS.md` asks for, trailers included, in a file outside
   the repo. No line of it begins with `Note for /finish`: step 2 would take the receipt for a note and not ask about it.
   `git commit --allow-empty -F <file>`, every hook on. The commit holds no change. Push it with step 4's command.
7. **Hand it over.** `python3 @REGATTA@/modules/wharf/bin/agy-handoff make` proves what origin has and prints one line. Give the user that line
   alone in a code block, exactly as printed, and say:
   - paste it into a Claude session open in `<home>`, then close this workspace and type nothing more in it;
   - nothing may be pushed from here after the paste. An edit made here later is not in the hand-over. Not pasted yet: do not paste this line, run `/finish`
     here again. Pasted: stop that landing first, settle on its side which copy of the branch stands, then run `/finish` here again
     (where that landing had pushed already, step 2 goes on under a new branch name, once the old pull request is closed and its worktree there removed);
   - if Claude's `/finish` stops, it may be about its own side, which this window cannot see (another session has the branch, a
     machine does not answer). It says what it saw. Leave both copies as they are.
