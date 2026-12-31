# modules/keel — the D-list

Read `README.md` first: it is the chart. For an agent:

- Public since its scrub (2026-10-22): every file is on `.helloworld/allowlist.txt`. Mermaid is
  fetched into the cache, never committed (`vendor/mermaid/README.md`: the gate's word list matches
  inside the minified code). A name, host, repo or overlay path is a config key (README, "Private
  values"), never a literal; a suite's fixture is synthetic (`tests/config.sh`).
  The vaults whose secrets folder `sheep_gate.py` and `owed` keep closed come from the
  `lighthouse/vaults` key only; `tests/owed.sh` uses `vault-a` and `vault-b` (the owner's hand edit,
  2026-10-23: the secrets guard refuses an agent's edit of a line naming a real vault's secrets path).
- The core is found by `lib/find_core.py`; a peer in another module through `common.tool(name)`,
  never a path beside this file, and each such call takes the fallback the README names on None.
  Same-module loads (`sheep`, `hooks/sheep_gate.py`, `vendor/mermaid`) stay beside the file.
- The overlay keeps source shims at its old paths (`bin/keel`, `bin/memo`, `bin/paste-paths`,
  `bin/owed`, `bin/sheep`, `hooks/doc_answers.py`, `hooks/sheep_gate.py`): every caller that
  loads one as a module or runs it keeps working. Edit here, never the shim.
- `tests/keel.sh` runs alone: it races under load ("a wait wakes on a Save a pull drained" is a
  known flake). Its headless-Chrome case is bounded at 90 s and skips when Chrome never returns.
  A missing pin's `KeyError` can hide an earlier fixture failure: use `deployspace` for a setup
  deploy that sets a pin's `space`, and `sdeploy` for one whose output or pin the case reads next.
  Both retain the command's output and stop at its refusal;
  `mkclone` likewise stops on failed setup. A case expecting no file change asserts that directly,
  rather than trying a commit and ignoring its failure.
  Its bare remote can auto-pack after a push: `mkclone` uses `--no-local` so git's transport
  serves reachable objects, instead of hardlinking a temporary pack index that changes mid-copy
  ("hardlink different from source"). Keep that flag on a local GitHub stand-in that receives pushes.
- The lookout (crosstalk S3, `docs/crosstalk-2026-10-20.md`) never takes a `sheep wait` lock to test
  it: a `LOCK_EX|LOCK_NB` take ends a wait starting that instant. `lock_held` reads it (F_GETLK on
  macOS, which sees a flock; /proc/locks on Linux; lsof elsewhere). Its run (S5, `lookout_gone`) writes a `dispatching`
  row before `pickup seed`, so a pass that dies mid-start or a failed dispatch never starts the
  same answer twice. Since routed comments S3 no host is special (`run_where`): a branch is acted on
  where its run is (harness list, the queue's `running_on`), left to the host its run is on, and with
  none in sight claimed, then a pass later seeded off its tip (`pickup seed --beside`), never written, bar a Save on a page drawn with Approve, pulled onto origin's tip (`lookout_approve`);
  dispatch places the run (no `--on`). A rule-3 start therefore takes two passes in a case: the claim's,
  then the start's (`LOOKOUT_CLAIM_PASS=0` drops only the wait between them). `tests/test_lookout.sh`
  stubs hail, harness, pickup, dispatch, dispatch-queue, autofinish and spacesheep; nothing there may
  reach a real one, and a suite that runs the lookout without `LOOKOUT_DISPATCH_QUEUE` set asks the
  Mac's real queue.
- `skills/figure/` is private-first, off the allowlist until its scrub: its example names a host and a
  person. `bin/keel`'s figures section (render, safe_svg, restyle) is public; the skill loads keel as a
  module for the style table and the text measure, so the two never disagree.
- `keel render`'s cases (tests/keel.sh, "figures") run Chrome on a Mac outside CI only; the
  Excalidraw half also needs the library in keel's cache folder (the first render fetches it) and says
  so when it skips. Chrome is started without `--user-data-dir`: with a fresh one it did not exit
  on one of the Macs (2026-10-23).
- A contrast fixture must assert `data-shape="new"` before testing a picked option. A fence
  indented to the item's content column, or followed by the item's Recommended or Answer line,
  stays in the item and is skipped when reading choices; any other fence still ends the item.
  Keep real source in the fixture so parse and the Course renderer are both exercised
  (option-buttons, 2026-11-14; before it a fence silently made the item older and non-selectable).
- check: `bash modules/keel/tests/check.sh` (on a Mac: some cases read the overlay's peers).
- A short first line in a paste block can start a command, its output or a multiline argument. Skipping it as a
  header makes the Stop lint block the body instead. Probe an empty PATH for short commands with output as well as
  quoted arguments, then a controlled command PATH; assert a finding's named start as well as its presence. Choice-word
  probes pair asks with reports of completed picks: open regex endings also match `pickup`, `optional` and `decided`.
- Choice words need request syntax too: a relative `which` and a command's `call` can occur in ordinary instructions
  after a completed pick. Pair those with direct requests (`pick one`, `your call`) in the self-test and Stop-hook suite.
- An unfilled scaffold's item id is not a D-item: no parsed items alone would read `answered`. Check `blanks()`
  before granting a status or hand-over, and before relay; render no decision card until the doc is filled.
  The stand sweep's records come from autofinish's base/overlay reader, never a worktree's workflow file or a
  suffix-only fallback: no records list makes even a Markdown doc beside code. prose: these are cross-reader contracts.
  The derived summary and stamped header use `keel_derive`, so a blank verdict alone cannot keep them proposed.
  Code spans share soft-line continuations, never a heading or another option's list item.
- A pick-any card uses `item_pick_of` for saved answers: a second set parser would lose S2's closed tails and
  labelled relays. Only the first option run is interactive; later runs are context, or their duplicate letters
  could produce a set S2 refuses. A title's note goes after `.dq-h`, never inside its grid. The decision suite
  covers the reader seam, later runs and the note's real merge; browser cases cover both widths and all themes.
  prose: the reader's classification and a header grid's layout depend on the supplied item and DOM.
- Reel extraction preserves explicit Markdown targets exactly. Only bare URLs lose prose punctuation:
  a period, comma or semicolon can be part of a signed query. Exercise both page rendering roads.
- A stood item's build record is its last unfenced reply: `> **Applied.** Built on B.` (a marked set uses
  `A + C` or `none`). Put the story above it; later prose makes the recorded pick unknown. Intake's
  Reopened, Picked and Design pass lines are bookkeeping, skipped by this judge.
  Every quote counts, including an undated bare owner name. Origin's answer uses origin's recommendation,
  options and pick metadata; only the build records come from the local item.
  prose: which reply is last depends on the edited doc, not the writer's intent.
