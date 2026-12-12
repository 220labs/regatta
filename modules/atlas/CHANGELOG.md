# Changelog — atlas

## Unreleased

- finish-spine-5k: `/promote`'s reviewer writes its report to the scratch-folder path its brief names and hands back
  one line; the path is removed before each spawn, and a hand-back whose first line says the write failed and that carries the report is written there; else a non-empty file stands; else, the file missing or empty, a hand-back holding a report is written there; else the review is run again with no path and its final message written there unless it too is an error, empty or one line.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- coding-scope S2: `docs-index`'s `NOT_LIVE` names `claude-host.c` and `sextant-host.c` by file name wherever they sit
  (including in `--also` repos), so moving records and rewriting prefixes never alters either launcher source's bytes.

- `knowledge-commit`'s mechanical registration vouches for hosts a scope's `berths` name, not only a repo's `hosts`
  (scope-hosts-readers).
- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py` and migrated identical test helpers to `modules/regatta/tests/lib/suite.sh`.
- `knowledge-home init` puts `evolve/` in in_place and the ignore lines beside memory/ and dreams/, and an existing home missing it is named, as dreams/ is (evolve-in-place-followups): aurora's `evolve where` reads an anchor without evolve/ as not ready, so every home init built read `ready no`.
- `docs-index` never rewrites `bin/claude-host.c`, `bin/sextant-host.c` or a file under a dated evidence folder (`docs/<topic>-<date>/`, at any depth under docs/): `relink` and `move` leave them as written in this repo (`move --also` still rewrites them in the other repo, as before), and `check` no longer calls their old paths an ERROR. A comment rewrite changes a host's whole-file stamp and puts every Mac's privacy grants due again, and the unattended charts run relinks until check is ok (#691's review, 2026-12-02).
- `knowledge-commit` quits a rebase that provably died before its first pick — no `done`, no `autostash`, HEAD attached to its head-name and equal to its orig-head, no index lock, the folder untouched for 2 h — and puts back the files its killed checkout of onto wrote (each onto's blob or a cut-short prefix of it, with its mode) or removed, refusing and naming any file it cannot tell from an edit (neither blob, unreadable, a case-folded twin in either tree), and refusing beside another open operation or a staged change, instead of refusing every call: one Mac's vault held one from 2026-11-14 to 11-28 (the 11-22 dream's D2).
- `docs-index` loads keel through the core's `common.load_source` (atlaslib's core), not load_module, which Python 3.15 removed (code-quality S4).
- The hooks' four broad-and-silent handlers name their types (a git or bulletin call's OSError, ValueError or
  SubprocessError; a resolve loop's RuntimeError; stdin's AttributeError, OSError, TypeError or ValueError): code-quality S11.
- `knowledge-home init` writes a plain PR repo: `autofinish: all`, `docs/` and `TODO.md` as records,
  `.claude/workflow.json` excluded, no `merge` key, and memory/ and dreams/ in place but git-ignored
  (no `memory/README.md`, which would track it); an existing checkout's missing ignore lines are named,
  as are a memory/ git still tracks and a `merge` key (the old shape, half converted), and an
  ignored memory/ a fresh clone lacks is made (the owner, 2026-10-31: every scope knowledge repo
  but the vault runs the PR workflow).
- `/survey` and `workflows/survey.js`: a code-grounded wiki built or refreshed by one workflow — survey,
  adversarial verify, a plan for new pages, writers on disjoint pages, fact-checkers, fixers that may
  refuse a wrong finding on evidence, then a consistency and a completeness pass across pages. The shape
  is the first engineering-wiki build's (77 agents over five repositories, 2026-10-22), whose script was
  never kept; the dossiers on disk and a `lost` list for every stage are what its mid-run outage taught (no retry: `agent()` retries API errors itself).
  `bin/workflow-check` holds a workflow script to what the Workflow tool loads, in `tests/atlas.sh`.

- `knowledge-commit --in` never launches a checkpoint's commit under the hook's line: a branch whose every
  commit is a checkpoint (a `wip:` or `wip(no-summary):` subject, or the hook's session trailer on a subject taken
  from the reply), this run's own commit aside, is folded into one commit under the caller's
  message, keeping their `Co-Authored-By` lines; a branch holding one beside its own commits is refused, naming
  both, with this run's commit taken back (G21). Checkpoints that net to nothing are "nothing to launch", and a
  relative message file is read where the caller is. With the edits already committed by the checkpoint hook,
  `-m` had committed nothing, and a layer PR merged `wip: changes between turns` onto main (2026-11-04).
- `knowledge-home init` on an existing anchor names a `dreams/` missing from its `in_place`, with the exact
  edit, and `check` says it as a note: aurora's scope-pass is not ready without it, and its message pointed at
  an init that said all was well (Evolve S2's landing review, finding 15).
- `knowledge-commit` never ends a rebase it did not start: a rebase, merge, cherry-pick or revert open
  in the repo or the worktree refuses either form before it commits, and a failed rebase of its own is
  aborted only when its orig-head is the HEAD the run started from. Its push step's `rebase --abort`
  had ended a leftover rebase on the vault's main and dropped the commit it had just made (F6,
  2026-10-25).

- `vault_commit`'s push of the vault's main tries once more, from the fetch, when it is refused and
  origin moved meanwhile (another SessionEnd landing between the fetch and the push makes a
  non-fast-forward). The vault is rechecked clean before each attempt; a refusal with origin unmoved
  is reported at once, never retried.

- The dream line at session start counts keel's D-shaped items (`- **D3 — P3.`) as well as the old
  `P3.` lines, which it read as "0 proposals" for three weeks, and names the embark memo's `keel line`
  when aurora's `embark-latest.json` covers the newest dream (the 2026-10-18 dream's D2, fix a).
- `archive_transcript.py` drops the per-request records (`api-request`, `-blob`, `-shape`) from the
  archived copy of each session and subagent transcript (embark 2026-10-24 D12).

- `knowledge-commit`'s code launch no longer runs the layer's `hooks/test_checkpoint.sh`: the
  checkpoint hook's suite is wharf's, which regatta's own `check:` line and CI run, and the layer deletes its copy
  with its shims (B14b's prerequisites, 2026-10-24). Its hooks suite and `bootstrap.sh --check` stay.

- `bin/knowledge-home` (knowledge-layers S3, 2026-10-21): a confidential scope's memory in its
  knowledge repo, the rest in the vault — `where`, `adopt`, `init`, `check`; `tests/knowledge-home.sh`.

- The wharf rename's S6 (2026-10-20): the launch word in `/promote` and `/routine`.
- Carried from the overlay (the wharf rename's S5, 2026-10-20): the launch word in `knowledge-commit`
  (its exit helper is `launched`), `docs-index` and `tests/docs-index.sh`.

## 0.1.0 — 2026-10-19

- First cut, moved in from the overlay: `hooks/bulletin.py`, `vault_commit.py`,
  `archive_transcript.py`, `bin/knowledge-commit`, `docs-index`, `routine`, `skill-frontmatter`,
  `/share`, `/promote`, `/routine` and their suites.
- The two knowledge repos come from the config dir (`atlas/layer`, `atlas/vault`: a name and a
  path each); `knowledge-commit` takes those names or the role words `layer` and `vault`.
- Keel (the bulletin's Open line, docs-index's sets) and wharf (`knowledge-commit --in`'s pull
  request) are optional peers found through the core, each with a fallback (G19, G20).
- `docs-index` without `--repo` acts on the checkout of the current directory.
