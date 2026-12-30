# Dream — Aurora's weekly section (Sundays)

Weekly consolidation: read the week's prompts, memory, bulletin and inbox; propose ONE
reviewed change to the always-loaded layer (me/, rules/) plus memory clean-up, and a
mechanism for every correction the owner had to repeat. Was the `/dream` skill until 2026-10-03
(regatta's docs/record/regatta-2026-10-03.md); `/aurora dream` runs it on its own, `--days N`
widens the window. `<regatta>`, `<vault>` and the rest: the aurora skill's "Where things are".

**With `--scope <scope>`** this file is not the one: read `sections/evolve-scope.md` beside it
(`dream --scope` aliases `evolve --scope`) and follow that instead — one scope's pass, its findings
and dream on the scope's records branch (or `<vault>/evolve/` for `atlas`) and its generalised lines
in the vault's `inbox/upstream/<scope>.md` (knowledge-layers S5, Evolve S5).

The shape is Anthropic's "dreaming" for Managed Agents (the layer's DESIGN.md F2): read past sessions
and the current memory, write a *reorganised* version for human approval, never edit the
live layer directly. Here that means: **this section writes one proposal file and its
records (step 4: the log line, the bulletin prune), nothing else** in the vault or any checkout; the
only other files are section 3's scratch copies of proposed rule text, in a private `mktemp -d` folder. `/embark` walks the owner through it and applies what is approved. Scheduled for Sunday
night (DESIGN section 8); safe to run by hand any time.

## 1. Gather — bounded, in this order

weekly-run prepares four reports at zero tokens before starting this section, each under a time cap of its own.
Read `<dream-reads>-knowledge-numbers.txt`, `<dream-reads>-interruptions.txt`,
`<dream-reads>-branches.txt` and `<dream-reads>-github.txt` with the Read tool.
`<dream-reads>` comes from `weekly-run where`: the absolute prefix `<logs>/<night's start date>-dream`,
exported by the runner as `WEEKLY_DREAM_READS`;
keep that prefix if the night crosses midnight. The files hold the numbers (with interruptions left out to avoid
reading them twice), every interruption's question and answer, idle branches with their launch proofs and archives,
and GitHub settings (a `DIFFERS` line becomes a P-item), respectively. The interruptions report contains the
single collection's JSON summary **and** `rows` (`--json --list all`): use `total`, `channels` and
`predictable_pct` for its counts, and sum the lengths in `trust_waiting` for trust dialogs waiting, even when
`rows` is empty. The file is long: read it to the end of `rows`, with offset. Use `rows` for the questions, answers and clusters below; never derive summary counts from
that list alone. Read `coverage`, `partial`, `timed_out` and `unavailable_sources` alongside them.
A `FAILED` or `Partial result` line, or JSON `partial: true`, means
incomplete evidence: say which read failed or is partial, use only the available rows as partial, and never infer
zero or "none" from missing evidence. Do not rerun a failed read inside this session.

For a hand-typed `/aurora` where `<dream-reads>` is `none`, these reports are absent: mark those four inputs
unavailable in the proposal and continue with the evidence below. Do the same for any missing or empty report;
never substitute an earlier night's files. A hand run can obtain fresh bounded reports by running
`weekly-run aurora <vault>` with `AURORA_SECTIONS=dream` outside this session.

```bash
<module>/bin/week-digest --days 7                 # 7, or the --days Aurora was given; what the owner typed, per project; ✱ = maybe a correction; a confidential scope's sessions counted, not quoted
<regatta> bulletin.py --list                      # live bulletin entries
```

Then read:
- `<vault>/me/*.md` and `<layer>/rules/*.md` — the always-loaded layer under review.
- Every `<vault>/memory/<project>/MEMORY.md`, and the memory files changed this
  week: `ls -t <vault>/memory/*/*.md | head -40` (read those whose mtime is
  within the window).
- `<vault>/inbox/`. **Never touch `~/Library/Mobile Documents` (iCloud Drive)**
  — not even `ls`: macOS raises a permission dialog, and an unattended run stalls on it
  until someone clicks (2026-09-16). A phone inbox is read only if
  `<vault>/inbox/.icloud-inbox` exists and names its path, which the owner creates
  after granting Claude Code iCloud access once, by hand.
- `<module>/bin/week-digest --promote-tags` — tagged candidates (the `<!-- promote:` lines, as
  `grep -rn` prints them, stopping at a confidential scope's folders; never grep `<projects>` yourself:
  nothing reads down into a confidential node, knowledge-layers S4).
- plumb's weekly crew-report, `latest.md` in the `reports` folder its config names, else the published copy: the owner's
  hours, in the table that starts `| line | target |`. It is written on Monday mornings, so tonight's newest covers the
  week before the one under review; its first lines name the week.
- The last two entries of `<vault>/log.md` and the previous
  `<vault>/dreams/*.md` — what was already proposed, approved or rejected.
  A rejected proposal is not re-proposed unless something new supports it; say what.

## 2. Think — six questions, each answered with evidence

1. **Repeated corrections.** Which ✱ prompts correct the same behaviour twice or more
   (same week, or this week and a memory already on file)? For each: the quotes, the
   sessions, and the **mechanism** that would make the correction unnecessary — a hook, a
   test, a check in a skill, a template change. A third line of prose is not a mechanism
   (DESIGN F7).
2. **Promote.** Which memory entries, tags or bulletin items pass the test in rule:
   engineering (true in two projects or plainly project-independent; for `me/`, true in a
   chat with no code)? Draft each as the exact line and its destination.
3. **Retire and merge.** Which lines in `me/`, `rules/` or a `MEMORY.md` are duplicated,
   contradicted by a newer fact, or dated and unexercised for 90 days (grep the digest for
   their key words)? Apply the prune test to every always-loaded line: *would removing this
   cause a mistake?* Propose the cut when the answer is no.
4. **Inbox.** For each inbox item: where it goes (a `me/` line, a project TODO, a venture
   note, a project doc, the bin) — one line each. A memo stub with `filed:` is already in its
   project (D18): only say so if the home looks wrong; one with `route: … not filed:` carries
   the runner's proposal — confirm or correct it. An empty inbox (the phone one included,
   test files aside) is not reported at all — no section, no line (weekly 2026-09-29, Q4).
5. **What is the owner waiting on, and why?** Every open decision (`**Decide:**` items, open
   D-items, Q-items from last week): its age, and what the waiting ones have in common (a
   missing fact, a physical check, a question that could have had a default). Branches not on
   main are the branches section's, which ran before this one: count them and point at its
   file — the newest `dreams/*-branches.md` of this week, whose date may be yesterday's when
   the night crossed midnight (`ls`, never a date you compute); do not judge them again. Propose the change that would have
   avoided the wait. Then the usage-limit hits
   from `knowledge-numbers`: when they happened (the digest has the times), what was running,
   and whether a model or effort choice would have spread the load.
   Then the interruptions (number 6, the owner 2026-10-10: "continuously think how we can minimize
   unnecessary interruptions — where the outcome could have been predicted"). From the
   cached interruptions JSON's `rows`, group the `recommended` ones by what was asked (a launch,
   a model switch, a merge of carried work, a naming pick…) and read the `free-text` answers for
   "don't ask" and for an answer that was the same last time. For the two or three biggest
   clusters, propose the mechanism that answers them without the owner — a default in a skill, a
   standing yes in a `workflow.json`, a hook that refuses the question — as a P-item with the
   rows it would have spared. Name the questions asked with no pick (`unranked`) by session:
   each broke the one-recommendation rule. A cluster the owner overrules as often as accepts is
   not predictable; leave it. The rest of the class counts too ("they're all attention
   grabbers"): the permission dialogs by tool and command (an allowlist rule or a verb in
   `bin/` would end the cluster), the hand-offs (a paste a session could have run, a log-in a
   machine could keep, a WAITING line repeated turn after turn), and the trust dialogs waiting.
6. **Ventures.** For each file in `<vault>/ventures/`: which gate is it at, how
   long has it sat there, what does this week's digest say about it?
   The owner's hours are read, never asked: copy the crew-report's lines table under "## Ventures" (the embark
   memo reads any table under "Numbers" as two columns), with the week it covers, whatever its age, and say which line is short of its target. A vault note that says the dream asks for them is
   out of date. Only a line that reads "not measured" with no `Line … is not measured: …` note under the table may be a
   question, and only when no dream of the last four weeks asked it; such a note is a fault to report. With no report, one
   without that table, or one more than two weeks old, say so there and ask nothing.

## 3. Write the proposal — one file, nothing else (bar scratch copies outside the vault)

For **every memory file a proposed diff deletes**, account for all its material before writing the deletion.
When a destination replaces it, run
`<module>/bin/memory-diff <memory file> <file with proposed text> --destination <destination rule path>`
and follow the exit rules below; with no destination, follow **No rule replaces it** below.
Compare the original memory against the rule text after the proposed promotion: materialise that
text in a file inside a new folder from `mktemp -d` (memory text is personal, and that folder is its owner's alone; remove it
after the comparison where the run may) if it is not on disk yet (never under `<vault>` or a checkout:
the vault's SessionEnd hook commits and pushes whatever it holds), never feed the diff itself to the tool. `--destination`
names the rule's original logical path (the primary-checkout absolute path for an absolute pointer,
or its knowledge-root relative path), independent of the scratch or worktree file supplying text.
For a merge, name the surviving memory's logical path and compare against its proposed text.
Exit 0 permits a retirement after reading both for
meaning; a pointer-only memory may retire too. Exit 1 prints each sentence, bullet or heading with content
words the destination lacks: propose a **trim** keeping all those parts and their needed context,
with the project's `MEMORY.md` index line kept. Retain unmatched headings as context in the trim.
If the trim needs the owner's choice, propose keeping
the whole memory and list every unmatched part for that choice. The owner may approve retiring
those listed parts instead of keeping them; an approval given before they were listed does not cover them.
Exit 2 or a missing tool:
propose keeping the file and its index line, with the comparison failure listed.
**No rule replaces it** (stale, contradicted, or about work that is over): there is no destination to
compare with, so the whole memory is unmatched. List every part of it, as
`<module>/bin/memory-diff <memory file> /dev/null` prints them (the frontmatter `description` is one), but those an earlier
`<vault>/dreams/*-embark.md` records as settled, unless something new speaks against them; give the reason to retire it, and ask; the owner's approval of retiring them, given to an item that lists those parts, deletes the file and its
index line, once `/embark` confirms that every currently unmatched part was listed and approved. With or without a
destination, an approval of only some parts trims those: every other part stays in the file, with its index line.
Do not silently delete any unmatched material. Dates, numbers and exemptions count as content;
word presence alone does not prove the rule means the same thing. `/embark` repeats this check
against the approved text, since it may differ from this proposal.

Record each comparison in "Memory clean-up": memory and destination links, exit code, each
unmatched part on its own bullet as memory-diff prints it (a heading's `#` markers stripped, never
a raw heading: one would end the section early and leave the parts after it out of the vault's hold), and the proposed `retire / trim / merge / move-to-rules`
outcome (or `keep — comparison unavailable`; with no destination, `retire — no rule replaces it`, every part listed).
Every listed part opens with its `<path>:<line>:`, those of a memory no rule replaces included, never with its own
text: a bullet opening `D2 —` reads as a second D2, and `keel parse` refuses the dream. A D-item approving this clean-up must name
"Memory clean-up" in quotes so the sitting's memo copies the results under that item, and carries
`Vault only: yes`: memory is the vault's own, and its quoted sentences may be personal or a
household's, which regatta's view of the memo never holds for this section.

`<vault>/dreams/<yyyy-mm-dd>.md`:

```markdown
# Dream — <date> (<N> sessions, <M> prompts)

Numbering: D-items are what the owner answers (keel's shape); each title says whether it is a
proposed change (P1…) or a question (Q1…). Options are `- A — …` bullets, the recommendation
follows, the `➤ Answer:` line is empty. Open feedback at the bottom. Every file mentioned is a
markdown link (with line numbers where useful).

## Do this now
<anything the owner must run or paste — usually empty. Never a branch deletion: launched branches are
archived by the session-start hook (coding-on-workflow D4–D6, 2026-09-26)>

## Numbers
<knowledge-numbers table, its interruptions row filled from the interruptions report: `total`, `channels`,
`predictable_pct`, or which part was not read> · corrections repeated this week: <n>

## Branches
<per repo, from `repos --branches`: launched — count and the proof each rests on; **launched but
not finished** — its own list: each branch whose own added open items are still open on main (the
"open items: docs/x.md (N)" suffix), with the files, so the owner decides whether the work is done
or only merged; probably launched — the hint each rests on, with its `pickup review` line: the owner's
call, pick up or `pickup archive --confirmed`, which no agent runs; not on main — the count and
a link to the branches section's file (question 5 says which), where each has its verdict; archived — what the hook and
the classifier archived this week>

## P — proposed changes
- **D1 — P1. <one-line title>**
  <destination file, as a link>; why: <evidence: quotes + session ids>; the exact diff is the
  subsection "D1's diff" below.
  - A — apply as written
  - B — apply edited (say how in a note under this item)
  - C — not now
  - D — never

  Reversible: yes|no

  ➤ Recommended: A

  ➤ Answer:
...

### D1's diff
    ```diff
    <exact diff>
    ```

## Repeated corrections → mechanisms
<one block per correction: quotes, sessions, the mechanism, where it would live, effort>

## Memory clean-up
<per project: merge / retire / trim / move-to-rules; each deletion's destination comparison and exit
code, or its no-destination retirement reason and whole memory as unmatched; each unmatched
part kept in the file, with its index line, until the owner approves retiring it in an item that lists it>

## Inbox
<item → destination>

## Ventures
<venture: gate, days at gate, this week>
<the crew-report's lines table, and its week>

## Q — questions
- **D<n> — Q1. <question>** — why it matters
  - A — <one option>
  - B — <the other>

  Reversible: yes|no

  ➤ Recommended: <pick>

  ➤ Answer:

## To start, not asked
<work that needs no decision (each item one bullet, no D-item — `/embark` turns each into a
`/todo handoff` the same hour and writes the branch under the line); omit or leave empty when none>

## Feedback from <owner>
```

The sitting's memo is built from this file by code (aurora's `bin/embark-memo`, run by
`weekly-run` after the sextant), so four things are read as written:
- A section an item rests on is named in the item in quotes ("D1's diff"), or in its title
  ("Memory clean-up"): the memo copies that section under the item, which then carries its own
  context ("Memory clean-up" in the vault's copy only: regatta's view counts it instead). A diff stays in its own `###` section, never in the item: a fence ends a keel item.
- `## To start, not asked` is copied as its own section before `## Decisions` (filtered out of
  regatta's view for venture or household lines, and counted); keep its items as plain bullets,
  never D-items.
- An item about a venture or the household links its `ventures/` file or says `Vault only: yes`:
  the memo, in regatta, leaves it out with a one-line pointer, and it is answered here.
- Numbers cells read `<now> (<last week>)` where they compare: the memo adds the arrow.

Budget check in the Numbers line (`me/` ≤ 100, `rules/` ≤ 250); a proposal that would break
it must include the cut that pays for it.

## 4. Record

- Prune expired bulletin entries: `<regatta> bulletin.py --prune`.
- Append to `<vault>/log.md`:
  `- yyyy-mm-dd dream: <N> P-items, <n> repeated corrections, <the one that matters most>`
- Commit: `<regatta> knowledge-commit <vault-name> -m "Dream: <date>"`. Everything
  the dream writes is a vault record (`dreams/`, `log.md`, `bulletin.md`), written
  in place in the primary; the straight form commits only records and names anything else it
  left (docs/record/personal-on-workflow-2026-09-29.md). A proposal that changes `me/` is applied by
  `/embark`, through a reviewed PR — never here.

## 5. Report

Unattended: nothing else. Interactive: the three proposals that matter most, one line each,
and "run `/embark` to review".
