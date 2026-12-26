# A build already prepared this tip

Part of the finish skill (`SKILL.md` beside this file). Read before step 0 when the branch's build-review record carries `preparation` (or a prepared spawn's `.review` sits on the tip with no brief beside it); its step parts apply at those steps, in place of the ordinary text they name.

**A build already prepared this tip.** Its build-review record may carry
`preparation` (raw backup, prepared tip and base) and `coverage` (version 1,
covered, reason, sampled tip, base, reviewed head and code hash). Read them as
evidence, never a saved permission: step 4's open-item gate, the current message
scan, strays proof, step 11's rebase, check and live `covers` read all still apply.
Keep the prepared commits when those gates pass and wrap-up adds only prose;
do not rebuild history again just to repeat the build's curation. A new code
wrap-up goes before this landing's own review. A missing or uncovered record
uses the ordinary preparation and review path. Never write the build's record
from this finish session.

## Step 0

On a retained prepared build this commit includes any permitted prose stamps made
after preparation.
On the retained-preparation path, capture that same commit with
`pr strays --accept-prepared <accepted local hand-over commit>` before any fetch
or rebase. This requires this session's ownership, matching published preparation
and raw backup, and only permitted prose changes since preparation. It pins the
accepted commit separately and writes `<git dir>/claude/strays-accepted.json`.
New prose paths can extend ownership; existing paths still need the raw proof.
If step 5 accepts further prose, capture its new local tip again before fetching.
New code uses ordinary curation; damaged or mismatched evidence needs resolution.

## Step 5

A prepared spawn (its `.review` on the tip with no brief beside it, which step 5 `git rm`s) never takes the
retained-preparation path: its prepared history holds the seed commit that brought that `.review`, which must not
reach `main` (the core judges a later seed of the same path by the oldest commit adding it), so
`pr strays --accept-prepared` refuses it and step 8's ordinary rebuild curates it away.
On the retained-preparation path, commit any accepted prose and refresh
`pr strays --accept-prepared <new locally accepted commit>` before step 5's `git fetch -q origin <branch>`.

## Step 8

A prepared build whose current coverage still vouches for this code, with no new
code wrap-up, keeps its prepared commits: skip the rebuild, retain its preparation
receipt and raw backup, and run the current strays and message proofs in step 9.
The build already proved curation preserved its wrap-up tree; its preparation receipt
pins the seed brief it intentionally removed (the raw backup may be a later round's raw),
so do not demand a second raw-tree equality proof against that brief. The ordinary path
(`SKILL.md`'s step 8) applies otherwise, and always to a prepared spawn, whose prepared history holds
its seed commit (overhead-s7 D7-A; `pr strays --accept-prepared` refuses it), and to a principal vendor build whose commit bodies hold
the builder's quoted answer (`curate.md`'s step 8): a kept preparation would land that block on `main`, and the publish
would replay it. Its coverage still stands, since the rebuild changes the message alone.

## Step 9

On the retained-preparation path, the validated accepted-local baseline accounts for permitted
later prose; keep the original raw backup and skip that raw-tree equality check as step 8 says.

## Step 11.2

On the retained-preparation path of step 8, validate
both the same branch's preparation receipt and the accepted local hand-over
commit recorded before any fetch or rebase in step 0, then run
`git merge-base --is-ancestor origin/<branch> <accepted local hand-over tip>`.
This accepts permitted prose commits published after preparation while
rejecting remote work absent from the accepted local tip. Preserve the
preparation receipt and `<branch>-raw` separately. A missing, mismatched or
unreadable baseline stops this path; restart from accepted local work before
fetching, never substitute a newly fetched remote tip or the older preparation tip.
