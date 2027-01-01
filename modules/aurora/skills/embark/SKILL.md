---
name: embark
description: The Monday sitting (was /weekly until 2026-10-03) — hands the owner the week's embark memo (the dream, its branches file, the /sextant entry and the night's failures as one course doc, written by weekly-run after the sextant and first on helm's board), waits for the answers, applies what is approved, commits, and leaves a feedback note both loops read next week.
disable-model-invocation: true
---

Embark on the week: the Monday sitting. $ARGUMENTS

The week's voyage starts here: the owner looks over what Aurora prepared overnight, approves the
course, and the week sets off (regatta's docs/record/regatta-2026-10-03.md, D1).

Paths: run `<base directory>/../../bin/weekly-run where` first, as one path from this skill's
base directory; every `<regatta>`, `<layer>`, `<layer-name>`, `<vault>`, `<vault-name>`,
`<logs>` and `<owner>` below is the value it prints, and a tool of another module is run as `<regatta> <tool> …`
(the aurora skill's "Where things are" says why).

Target: **ten minutes of the owner's attention**, not thirty (the layer's DESIGN section 8, D12).
Everything slow already happened overnight: Aurora's dream section (Sunday 21:00) wrote a
proposal, `/sextant` (Monday 02:00) wrote an entry, and `weekly-run`'s embark step turned both into
one memo on its own branch in regatta, whose course is the first card in the owner's column on helm's
board (the owner, 2026-10-24: "I want embark presented to me on the helm whenever it runs"). This
skill only hands it over, waits, and applies. It never asks through `AskUserQuestion`: every question
is a D-item in the memo, answered on its course (the 10-24 memo's D2-A, 2026-10-25).

## 1. The memo

- `<logs>/embark-latest.json` names it: `doc`, `branch`, `line` (its `keel line`) and the `dream` it
  covers. When that dream is the newest `<vault>/dreams/<date>.md` and the doc is there, it is this
  week's memo. On the other Mac the file is not there: the memo is on the branch it names,
  `claude/<host word>/<date>-embark` in regatta (find it by its topic: `git ls-remote origin
  'refs/heads/claude/*/<date>*-embark'`) — fetch it and open its worktree as any branch is picked up.
  If an earlier memo used an old dream and this week's dream landed later that day, both stay: the new one
  is `embark-<date>-late.md` on `<date>-late-embark`, titled `(late)` and first on the board.
- None yet (the night did not run, or ran before the sextant): write it the same way the night does,
  `<base directory>/../../bin/weekly-run embark <vault>` — one path from this skill's base directory.
  It prints `EMBARK <the keel line>` or `FAILED embark <why>`. `--dry-run` prints the memo and writes
  nothing. The memo is refused when the newest dream is older than this week's Sunday: say so, and offer to
  run the dream first (it takes a while) or to go on with the old one, `weekly-run embark <vault> --dream <its date>`.
  A sextant entry older than 8 days: say so, and offer the same choice (going on needs no flag).
- What code cannot know is added to the memo before it is handed over, as D-items in its shape, in
  its worktree, committed there:
  - the layer's own install check on this Mac, where it has one (`<layer>/bootstrap.sh --check`): each
    `⚠` line is one item. The Mac the owner sits at is checked here and nowhere else on a schedule;
    another Mac checks itself daily (lighthouse's `health`) and posts a failure to the bulletin.
  - first sitting of a month, or whenever a report names two instruction files that disagree:
    `/doctor prompt-audit` (Claude Code 2.1.283+); each finding is one item. Why here and not in
    Aurora: the unattended run has no Skill tool (sextant 2026-09-28 F1).
  Each such item carries its context as the memo's do: the evidence, what each option does.

## 2. Hand over

- One screen: the memo's hand-over line as `keel line <doc>` prints it, then three lines that matter
  most across its items, and how many items are `Reversible: no` (those are worth the minutes).
- The list the stand sweep cannot take is counted in the memo; each of those docs is answered on its
  own course (`keel line <doc>`), never here. The owner can move a doc's deadline with
  `keel stand <doc>`; the sweep still takes only its `Reversible: yes` picks.
- Then wait for the answers: `<regatta> keel sheep wait <doc>` as the session's background shell,
  whatever `keel line`'s stderr says of the lookout. An armed lookout hails the session its resolver
  names for the memo's branch (the worktree's owner, the newest commit trailer naming a session, a run record),
  and weekly-run made and committed the memo with none of these, so its pass never finds this sitting
  (line-lookout's landing review) — unless the sitting is subscribed: where the lookout's watch already
  reads the memo's page, the wait subscribes the sitting and stops at once, saying so, and the watch's
  hail is what wakes it (lookout-realtime S4); go on when that hail comes. It exits on a Save, taken in, or on new comments, printed and not taken in: answer a
  question with `keel sheep reply`, take answers in with `keel sheep pull <doc> --write`, as the keel
  skill says (`keel pull`), and go on to section 3. The owner may answer later, from the board or
  GitHub: a later `/embark` finds the memo answered and starts at section 3.

## 3. Read the answers

`<regatta> keel parse <doc>` gives each item's answer. An item regatta's view lists under "Left out on purpose" is answered in
the vault: a dream's item in the dream itself (`dreams/<day>.md`, where its pointer leads; every memory clean-up item is one),
any other in the vault's copy (`dreams/<date>-embark.md`, linked at the memo's head). `keel parse` both files and match a
dream's item by its D-number: the answer may sit in either, and two that differ are put to the owner, never picked between. The branches item
regatta's view keeps with rows left out ("1 row … (P3) is left out here"): its answer covers the rows it
lists, and each left-out row takes its verdict from the vault copy's branches item (its title starts "The branches
file's verdicts"; match by title, as a kept copy may number its items otherwise). The memo keeps the dream's D-numbers, and
each title names its source: the dream's P- or Q-item, the branches file, a sextant D-number, the
charts PR, a FAILED line, or an item section 1 added. An item with no answer stays open: it is
neither applied nor recorded as *not now*. The review prompts' answers sit under the memo's Review
section.

## 4. Apply

- Approved dream items (the chosen option applies the change: A on a P-item, or its B with the owner's note): apply the diffs exactly. A diff in the layer, or in the vault outside its
  records (`me/`, `routines/`, `AGENTS.md`, `sparks.json`… — everything not in `in_place` of its
  `.claude/workflow.json`), goes into a worktree: `<regatta> knowledge-commit
  <layer-name|vault-name> --open embark-<date>` prints its path, and every such file is edited
  **under that path**, never at `<layer>/…` or `<vault>/…`. Budget checks, where the layer has
  its install check: `<the layer worktree's path>/bootstrap.sh --check` (that worktree's rules)
  and, for the vault's `me/`, the same check with the vault's override pointed at `<the vault
  worktree's path>` (the variable atlas's `vault` key names). A diff to a vault record
  (`memory/`, `bulletin.md`, `inbox/`…) is applied in place.
- Before applying **every memory-file deletion**, account for all its material before changing the
  memory or its project's `MEMORY.md` index. When a destination replaces it, repeat the dream's
  comparison against the actual approved destination text:
  `<base directory>/../../bin/memory-diff <memory file> <file with approved text> --destination <destination rule path>`.
  Use the approved rule in its worktree, including the owner's edits; for a merge use the surviving
  memory as the destination. If a rule is still only a proposed diff, materialise its resulting text
  in a file inside a new folder from `mktemp -d` first (memory text is personal, and that folder is its owner's alone; remove it after the comparison), never under the vault or a checkout. `--destination` names the rule's original logical path (the primary-checkout
  absolute path for an absolute pointer, or its knowledge-root relative path), even when the text
  comes from scratch or a worktree. Never compare against the diff itself or an older live rule.
  Exit 0: read both texts to confirm they mean the same thing, then, unless the owner's note keeps a part in
  the file (below), retire the file and remove its index line (a pointer-only memory may retire too). Exit 1: each printed sentence, bullet or heading contains
  content words the destination lacks. Unless the owner approved retiring them (below), replace the deletion with a **trim** retaining those parts
  and their needed context (including unmatched headings), keep the index line, and list the memory, destination and every unmatched
  part (each opening with its `<path>:<line>:`, never its own text, which could read as a D-item) under "Memory clean-up" in the vault's copy of the memo (`dreams/<date>-embark.md`), never
  regatta's view, with the applied outcome. If a trim needs a decision, leave
  the whole file and its index line in place and list the parts in that vault copy for the owner. Exit 2 or a missing
  tool: keep the file and index line and list why the comparison could not
  run. No rule replaces the memory (no destination): compare it with `/dev/null`, which prints every part it has;
  the whole memory is unmatched.

  **What the owner approved.** With or without a destination, only the owner's approval of retiring the unmatched
  parts settles them, given to an item that lists those parts. Read the answer by what that item's own options say, never by
  its letter: B applies an edit on one item and keeps the file on another. Where the chosen option retires the parts, as written or edited,
  it approves every listed part its note does not keep, change or question ("B — keep the third"), in the memories that option retires; a note that names what to retire
  ("B — just the first two") approves only that. **What you would have to guess at is not approved**: an edit asked for but not
  given (a B alone), a position that may count memories or parts, a doubt, a condition not yet met. A part the note keeps stays in the file (a trim, as below) even where the destination
  has its words, after an exit 0 too. Judge part by part, on what is unmatched now (with a destination, after the repeated
  comparison and a reading for meaning):
  - every currently unmatched part was listed and approved, and the note keeps nothing in the file: delete it and its index line;
  - only some were: trim. Drop the listed and approved parts, and keep the others with their needed context, the frontmatter
    and the index line, that line reworded to what is kept. Take out of the `description` only what the owner approved retiring;
    where nothing is left of it, it names what is kept;
  - none was: with a destination, follow exit 1 above; with none, keep the file and its index line.

  Rewrite a part the note changes as it says, and correct the `description` and index line where they state the old fact.
  In that vault copy, record each part the owner's note keeps or changes as settled, never as a question again. List for the
  owner's answer, with the reason for retirement, only the parts left.

  An approval given before the parts were listed never discards unmatched material. This word-presence
  check retains dates, numbers and exemptions; it does not prove semantic equivalence.
- Approved mechanisms: small ones (a check, a rule turned into a hook) are built now if they
  fit in the sitting's remaining budget; the rest go through `<todo-md> route <that project's checkout>`
  (`<todo-md>` the path `<regatta> which todo-md` prints): a confirmed class A or B defect where it says
  `issues <dest>` (exit 0) goes through `<todo-md> file <that checkout> --json <file>` (its `issue [<key>]`
  or outbox receipt counting as recorded, as a seed does; never a second copy in `TODO.md`), and anything
  else (`todo <why>`, exit 1, non-defect work, or a `**Decide:**` for the owner) becomes a `TODO.md` item in
  the project it belongs to.
- **To start, not asked** (the memo's `## To start, not asked` section, and any lines left out of
  regatta's view in the vault's copy): these are not D-items and need no answer — the sitting turns
  each line into a `/todo handoff` in its repo the same hour and writes the branch under the line
  (on the memo, and in the vault's copy for any line left out of regatta's view).
- The branches item: `pickup archive --confirmed` is the owner's to type, never an agent's (the checkpoint
  hook refuses it, and `pickup archive` refuses a branch not shown to be on main). For each accepted
  `drop` give the owner the line (`<pickup> review <branch>`, then `<pickup> archive <branch> --confirmed`,
  `<pickup>` the absolute path `regatta which pickup` prints: it is not on an interactive shell's PATH);
  the night judged `archive would take it` on the weekly host, whose local branches, tips and worktrees
  are not the owner's: first run `<regatta> repos --branches --fetch --classify <the repo's checkout>` on
  the owner's host (a path, not the file's repo name; no `--reap`), give the archive line unless that line
  now ends `set aside — archive would refuse` (archive refuses the rest itself), and add each such drop to
  the newest branches file's `## Set aside — archive would refuse` section instead (drop-set-aside's
  landing review, 2026-11-12). Each `resume` becomes a `/todo handoff` in its repo; a `B`
  answer's note overrides the branches it names.
- The sextant's items: the owner's answer goes on that decision's `➤ Answer:` line in `<layer>/DESIGN.md`,
  in the layer's embark worktree (below). A FAILED line answered A: route through `<todo-md> route
  <regatta's checkout>` — `<todo-md> file <regatta's checkout> --json <file>` for the module the item
  names when it says `issues <dest>` (exit 0, its `issue [<key>]` or outbox receipt counting as recorded;
  after a `seen again` line, cite the key it names),
  else one item in regatta's `TODO.md` (`todo <why>`, exit 1, or where the failure is hands or a decision).
- Every `**Decide:**` in any project's `TODO.md` whose `Applies … on <date>` has passed:
  apply the default it names, unless the owner overruled it in the sitting (Q5, 2026-09-29).
- The charts PR (its memo item): *merge*, *merge after my edits* (the owner edits the chart on
  GitHub first, as with any memo), *close*. Merge: `cd
  <records>/.claude/worktrees/charts-<date> && <regatta> pr merge` (`<records>`: aurora's
  `weekly-run where`, the layer until atlas's `atlas/records` names another checkout; a PR there
  is labelled `hold`, which keeps automerge off it, never `pr merge`) — the owner at the keyboard is
  the approval. Close: close it on GitHub with the owner's reason. Either way, one line in the
  layer's `log.md` (with the embark line below): `- <date> charts feedback: merged clean |
  merged, corrected <what> | closed — <reason>`; the next run reads it first. Its "Moves waiting" (records a file outside `docs/` names) and any
  "relink at /embark" move **before** the merge, in the PR's own worktree (it has the new map
  rows): `<regatta> docs-index move <name>… --repo <that path>` and `<regatta> docs-index
  relink --repo <that path>`, then `docs-index check` must print `ok`; commit, and show the
  owner that diff — it rewrites code, and their merge is its review. A vault file naming one is
  fixed after the merge, in the vault's embark worktree. After the third `merged clean` line
  since the map began, ask once whether to flip `mode: dry` → `mode: live` in `docs/README.md`
  (D4: a one-line record commit).
- Write the owner's answers into each report's **Feedback from <owner>** section, verbatim,
  plus the decisions (`P3: never — reason`), and under each answered item of the memo a
  `> **Applied.** …` (or Superseded, Checked) line; commit it on the memo's branch, which lands by
  `/finish` like any doc.
- Append to both `log.md` files — the layer's under its worktree path, the vault's in place
  with the dream's feedback, as `- yyyy-mm-dd embark: …` (atlas's bulletin reads that line to
  stop naming the dream); commit (the first line takes only the vault's records; the vault's
  worktree exists only if a P-item touched `me/` or another gated path):
  ```bash
  <regatta> knowledge-commit <vault-name> -m "Embark: <date> — feedback and log"
  <regatta> knowledge-commit <vault-name> --in <the vault embark worktree path> [--review <report>] -m "Embark: <date> — <n> applied"
  <regatta> knowledge-commit <layer-name> --in <the layer embark worktree path> [--review <report>] -m "Embark: <date> — <n> applied"
  ```
  Anything but a record (`records` and `in_place` in the repo's `.claude/workflow.json`) launches only reviewed (`docs/record/coding-on-workflow-2026-09-25.md` D1, amended 2026-09-29). Run it without `--review` first: `NOT launched — unreviewed` (`NOT landed` before rename S3) names a diff file. Spawn the `reviewer` agent (`model: "opus"`) on that file, briefed as the refusal says — from another repo the name resolves to that repo's reviewer — its brief naming a report path in the scratchpad, which it writes itself, handing back one line (`rm -f` the path before spawning; once it ended, a hand-back whose first line says the write failed and that carries the report after that line is written over the file; else a non-empty file stands; else, the file missing or empty, a hand-back that holds a report (a verdict: block, the no-findings report, or for the code reviewer a JSON list, [] included) is written to the path; else the review did not land: spawn the agent again with no report path and write its final message to the path unless that too is an error, empty or one line (never write a one-line hand-back, an error or an empty reply as a report)) — fix its WRONGs, and run the same line again with `--review <report>` after the path.
  Each `--in` checks, opens the pull request and merges it; a `NOT launched` (or `NOT landed`) line means
  nothing merged — report it. `me/` changes always need the review.
- If `me/core.md` changed: print it in full and remind the owner to paste it into the claude.ai
  account instructions (the layer's DESIGN section 6) — the one copy that lives outside git.

## 5. Close

Three lines: what changed, what was deferred, what next week's loops should look at. Rules
reach sessions started from now on; `/share` anything running sessions need today.
