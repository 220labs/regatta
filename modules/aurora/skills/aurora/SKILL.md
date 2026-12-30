---
name: aurora
description: Aurora Borealis — the night job. Runs the sections due tonight (today the weekly branches, charts and dream, Sundays), each from this skill's sections/; unattended from bin/weekly-run, or by hand with a section name. Writes proposals and records only; /embark applies them with the owner.
disable-model-invocation: true
model: fable
effort: high
argument-hint: "[<section>…] [--days N] [evolve|dream --scope <scope>]"
---

Aurora over: $ARGUMENTS

Aurora Borealis is the work that happens while the owner sleeps (regatta's
docs/record/regatta-2026-10-03.md, D2: named broad on purpose so more jobs fit under it). Each
job is a **section**: one file in `sections/` beside this file, with its own cadence. Aurora
itself only picks the sections and runs them in order; what a section reads and writes is in its file.

## Where things are

Run this first, as one path from this skill's base directory (never through `cd`, so a skill
linked in by hand still reaches its module):

```bash
<base directory>/../../bin/weekly-run where
```

It prints one `<name> <value>` line each; every `<module>`, `<regatta>`, `<layer>`,
`<layer-name>`, `<records>`, `<vault>`, `<vault-name>`, `<logs>`, `<dream-reads>`, `<projects>` (the projects folder) and `<owner>` (the name a report's "Feedback from <owner>" heading carries, read back by atlas's bulletin and keel) in this skill and its sections is that
value. `<layer>` and `<vault>` are atlas's two knowledge repos — the layer every session loads
(rules, skills, docs), the vault of records written in place (bulletin, memory, dreams,
`log.md`) — and `<layer-name>`, `<vault-name>` the names `knowledge-commit` takes for them.
`<records>` is the checkout whose `docs/` holds the map the charts section keeps: atlas's
`atlas/records` key (`$ATLAS_RECORDS` overrides), else the layer.
`<dream-reads>` is the whole-night dream's report prefix, inherited from the runner; `none` in a hand-typed session.
`<regatta>` is the core's command line: **every tool of another module is run as `<regatta>
<tool> …`** (`<regatta> knowledge-commit …`, `<regatta> bulletin.py --post …`), never by a path
of its own, so it works whichever module holds it; a tool it calls not installed answers
`<tool> not installed` — say so in the section's output and go on without it. `regatta` or
`vault` MISSING: stop, and say which. `layer` MISSING: a section that reads the layer says so and
goes on without it (charts is never due without one).

## Sections

| Section | Cadence | File | Writes |
| --- | --- | --- | --- |
| branches | weekly, Sunday night, first (`bin/weekly-run`'s `due`); `bin/weekly-run` runs the classifier and its `--reap` before any session | `sections/branches.md` | `<vault>/dreams/<date>-branches.md` when a branch waits — one verdict per C3–C6 branch archive would take or the owner should pick up, the "Set aside — archive would refuse" list carried week to week, and "B would have archived"; always its `log.md` line |
| trim | weekly, Sunday night, last; only where a repo holds a vertical file (`bin/weekly-run`'s `trim_repos`) and plumb's `trim` is installed | none, so a by-hand `/aurora` skips it: `bin/weekly-run` runs plumb's `trim` itself, zero tokens, no session (by hand: plumb's `trim collect`, `report --write` and `verdict --write`, each with `--repo <r> --vertical <v> --night`; `bin/weekly-run` with `AURORA_SECTIONS=trim` also runs the tend, marks the week tried and may wait until 00:30) | the night's trim ledger, report and `verdict.json` in the core's log dir (`<log dir>/<host>/trim/<repo>/<vertical>/`), outside every checkout; plumb's daily usage report reads the verdict |
| charts | weekly, Sunday night, before dream; only in a repo whose `docs/README.md` holds the map (`bin/weekly-run`'s `due`) | `sections/charts.md` | `<records>`' `docs/` in its own worktree — a dry-run PR `/embark` merges or closes; in mode live, in the layer, also its `log.md` line, launched reviewed, and elsewhere the same PR road, held for `/embark` |
| dream | weekly, Sunday night; a missed one runs at the next wake (`bin/weekly-run`'s `due` is the one home for when) | `sections/dream.md` | `<vault>/dreams/<date>.md` — the proposal `/embark` reviews |
| evolve `--scope <scope>` (`dream --scope` aliased) | weekly per scope, by whatever schedules it (`bin/weekly-run aurora --scope <scope>`); by hand any time | `sections/evolve-scope.md` | `<anchor>/evolve/<date>.md`, `<anchor>/evolve/<date>.findings.json` and `<anchor>/dreams/<date>.md` on the scope's records branch (`<vault>/evolve/` for `atlas`), and `<vault>/inbox/upstream/<scope>.md` — the generalised lines the global dream reads as inbox |

**The order of a night is fixed: tend, classify, `branches`, `charts`, review, `dream`, `trim`** —
mechanical and cheap first, the Fable judgement last, so the dream reads what the others left
(docs/record/aurora-sequence-2026-10-04.md). The tend (wharf's `tend`: every repo's
dead worktrees committed and pushed, launched and empty ones removed) and the classify (wharf's
`repos --branches --classify --reap`: superseded branches archived) are `bin/weekly-run`'s own
zero-token steps before any session; `charts` then reads the unmerged set that is left, and
`dream` lists what truly waits, the charts PR and the branches file among it. `trim` comes after
the dream because no section reads it and it may wait: each Mac collects a day's usage only after
the day ends, so on a Sunday night it waits until 00:30 for the other hosts' Sunday files. `bin/weekly-run
aurora <cwd> --dry-run` prints tonight's order. Planned (not built): a review of changes that
launched under-reviewed, between charts and dream, and the dailies. A new section is one file
here, one row above, its place in `bin/weekly-run`'s `ORDER` and its cadence in `due`; no new
skill, no new launchd job.

## Run

1. **Which sections.** The arguments name them (`/aurora dream`); otherwise the ones whose
   cadence matches today and that have a file in `sections/` (`trim` has none: never yours). `bin/weekly-run` passes the due ones explicitly, so an unattended
   run never guesses. Other arguments (`--days N`) go to every section: a section that takes one uses the value
   given here in place of its default. `--scope <scope>` (with `evolve` or `dream`, or alone) runs that
   scope's pass (`sections/evolve-scope.md`, aliased by `sections/dream-scope.md`), never the other sections.
2. **Each section in turn**, in the order above (unattended, `bin/weekly-run` gives each section
   a session of its own, `charts` run from `<records>`): Read its file and follow it to the end
   before starting the next. A section that fails says so in its own output, posts one bulletin
   line naming what it left — `<regatta> bulletin.py --post "Aurora's <section> section failed"
   "<what it left undone>"` — and the next still runs. `bin/weekly-run` also checks each
   section's proof (the charts PR, the branches `log.md` line, the dream on `main`) and posts the
   same kind of line for a miss.
3. **Nothing beyond the sections.** Aurora adds no step of its own; unattended, the sections'
   own Record steps are the whole trace (`log.md`, their files, `bin/weekly-run`'s log).
