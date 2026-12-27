---
name: todo
description: Show, add, finish or defer items in TODO.md — the project's small, honest list of what a fresh session must pick up. Keeps it short (5 comfortable, 10 hard cap) and every item actionable from cold. Use it too the moment a session finds follow-up work that belongs to another session (another repo, its own design, context that would drag along) — `/todo handoff` hands it over as a branch dispatch starts at once.
effort: medium
---

Manage `TODO.md` at the repo root. $ARGUMENTS

If the project has its own `/todo` (`.claude/commands/todo.md` or
`.claude/skills/todo/SKILL.md`), read it and follow it instead of this one.

`TODO.md` is the hand-off list between sessions: what a session that starts cold, with no
transcript, needs to know is still owed. It is not a backlog, not a roadmap and not a place
for learnings — those go in `docs/`, the project's `CLAUDE.md`, or `/promote`. Read it at the
start of any session the owner opens with "pick up", "continue" or "what's left". A project with
no `TODO.md` gets one on the first `add`, and `.gitattributes` gets the line `TODO.md merge=union`.

**Fix here first, then file** (backlog-flow R4, 2026-12-18): a small defect met in a file of a repo this session holds
a worktree in is fixed there, in this session; only what is left is routed. A session's last message carries each
routed item with its `next:` (finish's `report.md`), never an `ask?`; a `**Physical:**`, `**the owner:**` or `**Decide:**`
item kept here is carried as `next: owner — TODO.md [<id>]`.

**Where a follow-up goes: `todo-md route`** (the issue loop's S2 and S4). Ask `todo-md route <repo>` first
(run by its main-checkout module path from `regatta which todo-md`, as "Where the tools are" says, never a
worktree's copy). Exit 0 prints `issues <owner/name>`: a confirmed defect (class A, met in normal use, or
class B, latent or edge-case, with concrete evidence; never class C, which the check refuses, class D, text
only, or a refuted finding) is filed as a quiet logbook `bug` issue with `todo-md file <repo> --json <file>`,
never written to `TODO.md`, and cited `issue [<key>]` (`todo-md lint` checks the form offline). After a `seen again`
line (the finding was the same defect as an open bug, and went onto it as a comment), cite the key that line names. A send that
did not go through waits in the outbox (`outbox <op>: …`, drained by the next `file` or the ask poll) and
counts as recorded (a `dropped, never sent` line is no receipt) — never add a `TODO.md` line for it; on `FAIL [<key>] …` (exit 3, key held by another
defect) pick a fresh key, or cite `issue [<key>]` if it is the same defect (exit 4 is an unexpected error,
never the `TODO.md` road). Exit 1 (`todo <why>` — `issues` absent or `off`, or a fence or unreadable start
folder) keeps today's `TODO.md` road unchanged, as do decisions (`**Decide:**`), physical or owner-hands
steps (`**Physical:**`, `**the owner:**`), `@<person>` items and non-defect work (a cleanup, a follow-up
build, a measurement) even when filing is on — so the cap of 10 counts `TODO.md` lines again.

Every item has an id, and is cited by it, never by a position: `TODO.md [<id>]`, the one form, in docs,
briefs, code comments and the other items (another repo's item: its path, `<the repo>/TODO.md [<id>]`).
`todo-md` (wharf's `bin/todo-md`; a bare tool name here is its module path, as "Where the tools are"
says, and where a run is denied it the same edit by hand, then the check, does the same) reads the shape: `todo-md list <repo>` names the ids, `todo-md lint <repo>` fails
an item without an id, a duplicate id, a numbered citation anywhere (`TODO.md item <n>`, `TODO.md <n>`; a bare
`TODO <n>` or `TODO #<n>` in code is an issue number as often, and only `migrate` reads it), a live file citing an id `TODO.md`
lacks, or a missing union line. Run the lint after every change here. A `TODO.md` still numbered (from
before 2026-10-31) is converted at its first `add`, `done` or `defer`: `todo-md migrate <repo> --dry-run`
shows the ids it would give and every citation it would rewrite with the words before it, `--ids <file>`
(a JSON object, number to id) overrides a poor pick, then the same without `--dry-run`, and the change
continues from there. Read the citations first: one that names another repo ("<repo>'s TODO item <n>") is
that repo's item, and the number would map to this repo's; rewrite it by hand as the other repo's
`<the repo>/TODO.md` and its number, or its id once that repo has ids.

## Forms

- `/todo` — print the list, then the honesty check below.
- `/todo add <text>` — run `todo-md route <repo>`: on `issues <dest>` (exit 0) and a confirmed class A or B
  defect, write its JSON object into the scratchpad (`finding`, `where`, `found`, `class` `A|B`, `size`
  `xs|s|m|l`, `auto` `yes` or `no — <why>`, `reversible` `yes|no|unknown`, `done_means`, `key`, `body`
  of about 45 lines at most (the whole issue, its 9 head lines included, is held to 60 lines and 4,000
  characters), optional `more` for longer evidence, optional `not_here` `host <name>|landed|brief` for a
  small takeable class A in a file the branch changed) and run `todo-md file <repo>
  --json <file>` (no `TODO.md` line). Exit 5 is a fix-here refusal: fix it in the branch, or give
  `not_here`; exit 2 with a class line is a class B the loop's review called A: file it as A; nothing in
  the list was filed, so send the rest again. Otherwise (`todo <why>`, exit 1, or non-defect work, decisions,
  physical or `@<person>` items) append one item at the end of `TODO.md`, with an id (below). Refuse to add
  a `TODO.md` line if the list is at 10; warn at 6+. An item only a
  person can do carries its owner, `@<person>` (a name helm's board knows): it is then a card in that person's column
  of Helm's board (`bin/helm board`, docs/session-asks-2026-10-09.md section 3); an item
  with no tag is a session's and stays off the board.
- `/todo done <id>` — **delete** the item (git history is the record; no ticked ghosts):
  `todo-md done <id> <repo>`. It names each live file that still cites the id; rewrite each one in the
  same change (a record, under `docs/` or a CHANGELOG, keeps its citation as written; a handoff brief
under `docs/handoff/` is a run's input, so it is live). A number is
  refused: ask `todo-md list` for the id.
- `/todo defer <id> <doc path>` — move the item's substance into that doc (create a section
  if needed), then `todo-md done <id>`. Use this when an item has grown past one
  session's work or is really a design question.
- `/todo handoff <topic> — <task>` — a follow-up that earns a session of its own, handed over
  as a branch the next session starts from (below).
- `/todo handoff <topic> — <task> --send` — the same branch, sent to its repo's scope skipper on
  the scope's yard instead of a dispatched run, so it outlives this session (below).

## A follow-up found mid-session: here, handoff, or a line

Ask in this order, the moment the work turns up (docs/record/followup-handoff-2026-09-29.md):

1. **Does this branch need it before it can finish?** Then it is not a follow-up: do it here,
   or fan it out (the rules on working with the owner, "Parallel agents"). The only case for a subagent:
   a subagent ends with this session and cannot write outside this worktree.
2. **Would it earn a session name?** Another repo; its own design or more than about an hour;
   context that would have to be explained again; or it would drag this session's along.
   → **hand it off now**, while the evidence is fresh.
3. Otherwise `/todo add` (`todo-md route`: `todo-md file` for a confirmed defect where filing is on, a
   **TODO line** for the rest, which any later session does in passing).

Never a promise in chat ("I'll report when the ceiling is in"): nothing wakes this session to
keep it. Work that waits on something later is one of the three above (D6, A3, 2026-10-04).

**Handing off.** Write the brief into the scratchpad — at most 60 lines, 4,000 characters, these
headings, absolute paths:

```
# <topic> — handoff from <repo>: <this session's topic>, <date>
Task: <one sentence; becomes the branch's first prompt>
Tier: <Opus high | Fable high | Opus medium>, per the rules' tier table
Why: <the finding, with evidence — file:line, commit, command and what it printed>
Start here: <≤ 5 files or commands>
Done means: <the check that proves it — a test, a diff, a printed line>
Not this: <what it must leave alone, and why>
Steps: <S3, S4> of <docs/<course doc>.md>   (only when it builds steps of a Course doc's Action plan)
Base: <branch>                              (only for a redo, topic `<x>-redo`, that builds on that branch's unlanded code; seed it `--beside <branch>`)
Issue: <owner/name>#<n> [<key>]             (only when it serves a filed logbook issue; plain reference, never a closing keyword)
```

The `Steps:` line is what `/finish` and autofinish read (`keel landing`, entry D6-A): the branch
does not launch while one of those steps is open, so the build marks each one done itself. To build a
Course doc's whole plan, not one step, skip the brief: `dispatch --ship <doc> --repo <repo>` (wharf-runs)
seeds and queues every open step at once, each waiting on the steps its `after:` names. It reads the doc on
origin's main and refuses one that is not there yet ("land the doc first"): a ship handed on before its doc lands
gets a brief whose Task lands the doc and then runs `dispatch --ship <doc> --repo <repo>`, with no `Steps:` line
(no step is built on that branch).

A handoff started from a session that keeps a ship (`bin/helm ship`) is a task in it: add it with
`bin/helm task <ship> <topic> --branch <branch> --owns <path>…` before `dispatch`, so the run's
reports (`bin/helm report`) go to that task and its asks relay to this session.

**Where the tools are.** A bare tool name in a command below is a path: the module's file,
which `regatta which <name>` prints (`regatta` is the core's `bin/regatta`:
`<home>/modules/regatta/bin/regatta`, where `<home>` is the first line of the regatta config
dir's `home` file; on PATH in a plugin install) — the paths the allow rules name, so an
unattended run is never denied its own step.

Then `pickup seed <topic> --file <brief> --no-start` (`--repo
~/projects/<repo>` for another repo). It commits the brief to a new `claude/*` branch from local
`main` (or, where the brief's Course doc is only on this session's branch, from that branch's tip, which the
seed then carries: its `Seeded-From:` line names the sha its `/finish` rebases `--onto` if this branch lands
first; a doc on no branch it may base on is refused, naming the doc, and so is a `-redo` topic whose brief has no
`Base:` line for that branch) and pushes it — with the handoff as a one-step ship beside it, `docs/blueprints/<date>-<topic>.md`
(`provider: claude-code`, the brief as its section; wharf-on-orca S5): the brief is still what
`pickup` and `dispatch` read, the blueprint is what `bin/wharf check` and a later `wharf apply` read, and
the seed says so when a brief does not make a valid one (it keeps going without). Then start it yourself — nobody pastes it (the owner, 2026-10-04: "I don't have
time to copy-paste prompts for you"):

```
dispatch '<branch>' --next [--repo ~/projects/<repo>]
```

with a Bash timeout of 300000: a visible session (screen run-<repo>-<topic>, never
headless) **on the Mac dispatch picks for unattended runs** within two minutes — from the laptop too; the laptop only when that Mac does
not answer — confirmed from its log over ssh (dispatch's header, Where; the owner, 2026-10-13). Never a
pre-filled VS Code tab: dispatch is the default. dispatch refuses a chain past five runs, a full run
cap, and an unattended run's `--next` on the brief it started from: then end naming what it waits
on. The only other exceptions: the brief names a precondition — an answer from the owner, the owner's
identity, something to wait for — or the repo is outside the worktree workflow (pickup and the Stop lint do not dispatch there, and a run's work there is never pushed). A precondition: nothing starts, and the reply says what it waits on. A refused repo: `pickup
open '<branch>' --fresh` opens the pre-filled tab, the one place one is left. End the turn with one line:
`Follow-up handed off: <topic> — <branch> (<repo>); dispatch started it on <host>, log <path>` or
`… not dispatched, waits on <what>; start it with dispatch '<branch>' --next
--repo ~/projects/<repo>` (in a refused repo: `/pickup '<branch>' --fresh` in a <repo> window) — the
full name: a bare topic can match another branch.

**`--send`** (skipper-resilience S7): the seed as above, then in place of `dispatch`

```
helm send '<branch>' --detach --lay-timeout 150 [--repo ~/projects/<repo>]
```

always with `--repo` (a branch name repeats across repos; the bracket is only its exempted form) and
a Bash timeout of 300000: `--lay-timeout` keeps the lay, with its probes, inside the tool's (the lay's
own ceiling is 20 minutes). It rewrites the branch's blueprint to `skipper: scope` and `sent_by:`
this session (one commit, pushed), lays it on the scope's yard with `wharf apply --yard`, and returns
at `LAID on <yard>, plan <id>, step <b> — pickup by the tick`: the yard's tick drives the step and
starts the scope's skipper, which hears its questions — the task is safe on the yard from there, whatever
becomes of this session. Never `--listen` here: its pickup wait (10 minutes) outlasts the tool's
timeout. By exit code: 0, or 4 (`is LAID on`, only its mark refused) — sent, never dispatch it too;
2 (`refused`: a repo in no scope, a scope with no yard — `scopes set <scope> --yard` names the fix —,
this Mac being the yard, no alias) or 5 (`NOT LAID`) — nothing laid: `dispatch` as above; any other
exit — read the output before doing anything. End the turn with one line:
`Follow-up sent: <topic> — <branch> (<repo>); laid on <yard>, plan <id>`.

A `--next` from a run that is a step of a ship (its `DISPATCH_SHIP` (or `DISPATCH_PLAN`) and `DISPATCH_TASK` name a step
with a successor in the plan's blueprint) starts nothing: it names the blueprint's next step and
leaves the start to `wharf apply`. Any other `--next` — a handoff's seed, the ship's last step — runs as before.
Only a repo on the worktree workflow takes a handoff; elsewhere it is a TODO line or a doc. A handoff is recorded; never a TODO line for it as well.

## Shape of an item

One list item, at most two lines: its id, **what**, then *where the context lives* (a doc section, a
commit, a branch, a file:line). It must be actionable by a session with no memory of this
one. Bad: "fix the dimmer". Good: "- [dimmer-floor] **Dimmer turn-on floor** — pick the floor, then two
lines in `counter_dim.yaml` + a test. Context: `docs/audit-2026-09-16.md` section 3.1." A second line is
indented two spaces.

**The id** is picked at `add` from the item's subject: lower-case words and digits joined by hyphens, at
most 24 characters, short enough to type in a citation (`dimmer-floor`, `keel-b4`, `ci-scope`), and unique
in the file, and never used before: `todo-md check-id <id>` says so (exit 0 free, 1 in use or done). It
never changes while the item lives, and is never reused once the item is done: `lint --base` reads a done id
back in the list as an item a merge brought back.

Why ids and the union line (the owner, 2026-10-31): numbered items made every two branches that each added
one conflict on `TODO.md`, and each rebase restarted the check; and since two appends at the end of a file
conflict even without numbers, `.gitattributes` names `TODO.md merge=union` (and `CHANGELOG.md merge=union`,
release notes alike, 2026-11-02). In a repo whose `merge.union.driver` is wharf's `list-merge` (wharf's sync.py
sets it in each repo it tends at a session start; `list-merge install <repo> --check` says), both merge by item: a done stands,
a line stays under its item, a CHANGELOG line stays under `## Unreleased` when main cut a release, and two
edits of one item stop as a conflict around that item alone. Elsewhere (GitHub's server, a CI runner) git
merges them as plain union, which never drops a line but can keep one too many: a duplicate id, an item done
on main brought back (both named by `todo-md lint --base origin/main`), a `done` of the last item undone or a
line moved to the item main appended (named by nothing: read `git diff origin/main -- TODO.md`).

A TODO line is work under about an hour in this repo; anything that would earn a session
name is a handoff (above).

An item that is a *decision only the owner can make* says so up front (`**Decide:**`) and ends
with its default and a date: `Applies <recommendation> on <the Sunday after next> unless
overruled.` `/embark` applies every one whose date has passed and that the owner left standing
(weekly 2026-09-29, Q5: two Decide items waited 15 days with a recommendation attached).
An item that is a *physical check* says so (`**Physical:**`); one only the owner's hands can
do, `**the owner:**`. Anything else is work.

## The honesty check (run on every `/todo`)

1. **Length.** ≤ 5: fine. 6–10: say so, and propose which items to defer into a doc or
   merge into one. > 10: refuse to add a `TODO.md` line; something must be finished or
   deferred first (`todo-md file` adds no line, so the cap of 10 counts `TODO.md` lines; an
   item already on the list moves to the logbook only through the issue loop's S15 manifest,
   never one by one here).
2. **Staleness.** `todo-md stale <repo>` lists the items first dated over 30 days ago, oldest first: start there.
   For each item, is it still true? A TODO to deploy something the
   project's drift command (session contract, `live:`) now reports in sync is done — delete
   it. A TODO for a file that no longer exists is stale — say so.
3. **Actionability.** Would a cold session know where to start? If not, add the pointer
   or defer it.
4. **Duplication.** If the substance is already a rule in `CLAUDE.md` or a section in a
   doc, the TODO is at most a one-line pointer to it.

Report the list and the check's findings in under 15 lines. Do not restate the file's
rules back to the user.
