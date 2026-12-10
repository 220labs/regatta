# The message scan refused

Part of the finish skill (`SKILL.md` beside this file). Read at step 9 when the message scan exits 1 or 2.

**Exit 1 stops
here**, attended or not — the commits it names and each hit under them: reword that subject or
body (a sha, a ref or an id said in words, a private word left out; Orca is public and passes).
The last commit: `git commit --amend -F <msgfile>`; an earlier one: redo step 8 from
`git reset -q --hard <branch>-raw` (skip the backup line) with the reworded message files. Then
step 9 and this scan again; the trees are unchanged, so its diff still prints nothing. Exit 2
(a word list that does not read, a variable naming a missing one, a repo git cannot read):
`rm` the `finishing` marker and report it — never skip the scan past it.
