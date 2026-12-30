---
name: todo
description: Show, add, finish or defer an item in the repo's TODO.md, or keep a defect for the hand-over. Use when the user says "todo", "what is left", "note this for later" or "that one is done" in an Antigravity window.
---

If the repo has its own `/todo` (`.agents/skills/todo/SKILL.md`, `.claude/skills/todo/SKILL.md` or `.claude/commands/todo.md`),
follow it for the list. A defect goes by the next paragraph all the same.

**A defect** (something you saw fail) that you do not fix here has one home: the receipt `/finish` writes. Write no `TODO.md` line for it and
file no issue: the Claude session that takes the branch files it, once, where this repo keeps its bugs. Do not ask
`todo-md route` or run `todo-md file`: in this window they always answer that filing is off, which says nothing about the repo.
A defect that has a `TODO.md` item or an issue already keeps that one. Keep a new one at once, while you can still see it.

First, was this branch (`git branch --show-current`) handed over already? Run both, `<main>` being the `main` in the line the command further down prints:
`git log --invert-grep --grep='^Note for /finish' --format=%B HEAD --not origin/<main>` and
`git log -g --invert-grep --grep='^Note for /finish' --format=%B HEAD refs/heads/<branch>`. Where one prints an `Agy-Handoff:` line whose `"branch"` is
`<branch>`, ask the user whether its `/finish --handoff` line was pasted into Claude, and what came of it:

- pasted, and that landing is still open or is through: it cannot carry this defect. Make no commit for it and ask the user where to keep it;
- not pasted, or that landing stopped: keep the defect here, and tell the user not to paste the line printed earlier, which does not hold it: `/finish`
  here again prints a new one.

To keep it here, with your work committed:

```sh
python3 @REGATTA@/modules/wharf/bin/agy-handoff make --message --checks 'not run' --open '<what fails, where (file:line), how to see it>'
```

The text is one line of at most 500 characters, an apostrophe written `'\''`, and no secret: `/finish` pushes it, and everyone who can read the repo can
read it. Where it prints a `note:`, run it again with that item as one more `--open`, unless a commit here fixed it since. The item stands there as a JSON
string: pass the text it means, without the outer quotes, `\"` as `"` and `\\` as `\`. Write a file outside the
repo: `Note for /finish: <the defect in a few words>` as its first line, a blank one, then the one `Agy-Handoff:` line that was printed, unchanged. Then
`git commit --allow-empty -F <file>`, and push nothing. Run the command above again with `--open none`: a `note:` must name the defect. If none does, it is not kept.
The receipt `/finish` makes later names every item it would leave out.

If it refuses, for whatever reason, the defect is not kept yet: say it under `Open for /finish:` in your reply, with the refusal. On a branch with no work yet, do
this after the first commit. Where this folder can hand nothing over (a registered clone, a repo outside the registry, a repo whose own
`.claude/skills/finish/SKILL.md` or `.claude/commands/finish.md` does not take `--handoff`), make no such commit and ask the user where to keep it, a `TODO.md` item included.

**Anything else** (a decision, a step for a person, work that is no defect) is a line in this folder's `TODO.md`, the short list a session
starting cold needs: at most 10 items, in the shape of the ones there, each with an id and cited as `TODO.md [<id>]`, never by its
number. `T` below is `python3 @REGATTA@/modules/wharf/bin/todo-md`; write it out in each command.

- `T list .` prints the items. `T check-id <id> .` says whether an id is free for a new one.
- `T done <id> .` deletes a finished item and names the files that still cite it: mend each.
- To defer an item, move its text into the doc the user names, then `T done <id> .`.
- After every change run `T lint .`, mend what it names, then commit.

Handing work to another session (`/todo handoff`) is a Claude session's: name what is left with `--open` at `/finish`.
