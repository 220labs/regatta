---
name: keel
description: Draft a decision document with a D-list, or check one, in an Antigravity window. Use when a choice belongs to the user and should be written down, or for "write this up as a decision" and "lint this doc". It publishes nothing and records no answer.
---

`K` below is `python3 @REGATTA@/modules/keel/bin/keel`; write it out in each command.

1. **Draft.** For a choice met mid-work, `K choice <slug>` writes a one-item document and names its blanks: fill every `<fill: …>`. In a
   document that is there already, add the item as its others stand, opening with a line of its own, never a heading alone:
   `- **D<n> — <question>** (<why it comes up>).` Under it come the options as `- A — …` bullets, a table of what each gets, costs and
   when its outcome shows, `Reversible: yes` or `no`, `➤ Recommended:` with your letter, and an empty `➤ Answer:`.
2. **Check.** `K lint <doc>` after each change, and mend what it names. A wrong count in the `Status:` line is `K status <doc> --stamp`'s to
   mend, never yours by hand. `K parse <doc>` prints the items as they are read: the new one
   must be among them, with its options and no answer, or its shape is wrong and nobody will be asked.
3. **Commit** the document on this branch.

**The answer is the user's, and the Claude session that receives the branch takes it in.** Never write anything after `➤ Answer:`,
not even an answer said in this chat, and never build on an item that has none. Carry each open one to `/finish` as
`--open 'D<n> of <doc>: <question>'`, with what the user said about it here, if anything.

Publishing belongs to that session too: the page, the hand-over line `K choice` ends by naming, and the answers (`line`, `sheep`, `serve`,
`pull`, `light`, `stand`, `yolo`, helm's `ask`). Run none of them here.
