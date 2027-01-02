# bench/ — model benchmarks on this machine's own work

**Which model takes a gate** (the owner, 2026-10-02, D6 of `docs/record/jev-pipeline-2026-10-02.md`):
data-driven, on a benchmark over our own data. A gate goes to Jev — or any cheaper model —
when it beats Opus or Fable on precision and recall, or matches them within the measured
interval and costs less in money or plan tokens; otherwise the Claude model stays. Two
lessons from the first Jev bench (`decisions/README.md`): define the label at the level where
the behaviour happens, run the trivial baseline before any model — and read an answered sheet
line by line, never by its arrow lines: two benches on 2026-10-02 scored the wrong labels
before a reviewer caught it.

**The void gate runs before any owner scoring** (`voidgate.py`, `bench void-check <run dir>`; since 2026-11-10).
A bench that hands the owner a blinded comparison or any score to give first asks whether the run measured what it
set out to measure: a protocol whose distinguishing part produced nothing in every case (a council whose papers never
reached the synthesis), a blinded copy that still names how it was made, a protocol with more than half its rows void
by the bench's own rule, or a pair whose sides did not run the protocols the key names. Any one ends the run void: a
`VOID.md` (`VOID.<stem>.md` for another rows file) with what broke, what each blocker needs and the spend so far, no
scoring item, exit 3. Why: a small bench
of 2026-11-09 handed the owner two blinded pairs to compare by hand after its own record showed the council never ran
and one pair was not blind; the owner called the result inaccurate and unhelpful, its tokens wasted, and asked that
the next such run stop instead. So a bench's scoring doc is written by `bench score-doc`, which runs the gate first,
never by hand; `bench table` runs it too. The labelling sheets of `decisions/` and `sessions/` give the owner labels
for a corpus, not a comparison of a run's arms, and have no such premise to fail.

- `builders/` — which model and effort builds a specced task: an arm rebuilds a landed task from its brief, graded by the landed tests (2026-10-24)
- `decisions/` — can a model tell which decisions the owner will write on (2026-10-02)
- `sessions/` — can a model tell a session's state from its transcript (2026-10-02)
- `stalls/` — does the shadow stall classifier beat raising everything, from raised stalls and archived queue moves
- `docs/` — how the owner reads and answers docs: a measurement, re-run by hand

Two runs moved out as records (the plumb scrub, 2026-10-22): the design run of 2026-10-04 and the
reviewer model bench of 2026-09-29, both bound to the owner's repos and cases. They are in the
private repo's `docs/plumb/`, never published.

A folder of captured model output is evidence, kept as written: add it to `NOT_LIVE_DIRS` in
`bin/docs-index` (else `relink` rewrites its paths), and save any captured doc with a D-list as
`.md.txt` (else the checkpoint hook mirrors it as a page for the owner to answer and `branches.py`
counts its D-items as open; both happened on 2026-10-04).
