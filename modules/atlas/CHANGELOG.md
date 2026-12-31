# Changelog — atlas

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- `docs-index` finds a record's banner anywhere above its first section, so a page's note on the title adds no second one
  (keel-save-notes S1).
- `knowledge-commit --in` holds a non-prose change for the pull request's CI where main's `.github/ci/line` lists any
  command (coding-scope S6's D3, 2026-12-26). The hold was keyed on `hooks/test_hooks.sh`, so once a layer drops that
  file a launch, online or offline, no longer waited for CI: only `bootstrap.sh --check` and `layer-check` stood before
  it. A repo with no origin has no CI to wait for and launches locally, that suite run here where it exists.
  `tests/atlas.sh` has the cases.
- `bin/linked-notes`: under `agy-kit`'s launcher (`AGY_KIT_COMMAND`) the commands it prints name that launcher, which clears an inherited
  `LINKED_NOTES`; before, a pasted one could write to another notes folder (agy-kit S6).
- The session start's Open line counts the approved plans on main with no step begun, where keel lists them
  (keel-approve-split S1).
- `bin/linked-notes` (agy-kit S5, 2026-12-24): local notes per project, and links that let another registered project
  recall one, for a person working in Antigravity. A project is its Git common directory, so worktrees share notes and a
  same-name clone does not. A note is saved and shared only by the token of the preview shown; an edit, its day,
  `unshare` or unregistering stops a link. `templates/agy/skills/` holds the `/remember` and `/recall` that run it. No
  hook: titles stay behind `/recall`. `tests/linked-notes.sh` has the cases.

- The bulletin's Stood line names every item a doc's stands took in the window, not the last stand's alone
  (no-skipper-stands: `keel stand --now` takes one item at a time).
- coding-scope S14's records (D7-A, 2026-12-22): `docs-index` leaves the folders on the checked repo's own `in_place` list
  (regatta's `dreams/` and `evolve/`) out of the stale-path check and `relink`: they hold evidence as written, straight
  to main, so an old path quoted there is no error. `docs/`, a file on that list and the `records` list stay live, and
  `move` rewrites and refuses as before. `tests/docs-index.sh` has the cases.

- kc-records-gate (2026-12-22): `knowledge-commit --in` launches a change of records alone (every path in the base's
  `records`) on `bootstrap.sh --check --own-repo`, for the layer and the vault: a red row about another repo or this
  host's config is shown and refuses nothing, a red row about the layer or the vault still does (the vault's half
  needs a `records` list in its workflow.json). A failed check names its red rows, with their details, before
  the log's tail. Any other change, a registration and a routine's deploy included, keeps the full check, and so does
  a records change where `bootstrap.sh`'s usage does not name the flag, said in one line. `tests/atlas.sh` has the
  cases.

- scope-host-names (2026-12-23): `knowledge-commit --open` names its branch by the core's `own_word`, its commits
  take `commit_identity`, and it makes neither where the scope registry does not read. Its rebase onto a main
  that moved takes it too, as do `knowledge-home init` and the session-end vault commit and rebase. A refusal gives the core's own reason, and
  a core from before the rule leaves the host's name and git's own identity.

- memory-links-cases (2026-12-22): `knowledge-home` takes three of the memory-links landing's four S3 findings. `adopt --all`'s
  unheld summary counts, unnamed, the held-back repos whose old notes are gone and not in the vault's git history;
  `"repos": null` in a confidential scope reads as no members, as the core reads it, never as a registry that does
  not read; `adopt --dry-run` says what `restore_gone` would put back and from which commit, or that the history holds
  none, writes nothing when that read fails, and counts the home it would fill, so a later login dir's line says merge
  as the real run does. The fourth is closed as no defect: a moved note names an entry renamed beside it by its
  planned name, which the next run makes when this one's move failed. `tests/knowledge-home.sh` has a case for each
  and the nine cases of the landing's cap fixes.

- `knowledge-commit --in`: checks for an empty `$base..HEAD` range right after rebasing and before running checks or
  `git push --force-with-lease`, so a rerun on a branch automerge already merged never recreates a remote branch GitHub
  deleted (pr-ready-empty-range); when online it asks `pr ready` without pushing and says merged on exit 3 (`ALREADY_MERGED`),
  pulling the primary; with no merge confirmed it leaves the primary alone and exits 1, naming a pull request still
  open. `tests/atlas.sh` has the cases.

- pr-ready-empty-range (2026-12-18): `knowledge-commit --in` reads `pr ready`'s exit 3 (the branch's pull request
  merged already, GitHub's word) as merged: it says so and pulls the primary as after its own merge, where a rerun
  after the PR's automerge workflow had landed it said "NOT merged — … with its PR open". tests/atlas.sh has the
  case.
- coding-scope S7: the README names atlas's third key, `atlas/records`, the checkout whose `docs/` holds the
  records and their map (regatta's once the overlay names it). `docs-index` never rewrites a module's `templates/`
  or `tests/` (fixture text naming a record) nor `docs/sextant/`'s moved-in records.

- `docs-index`'s skip set asks git about every branch at once (docs-index-skip-paths, 2026-12-23): `due`, `move` and
  `skips` started a git process per `claude/*` branch and per changed file, over eight minutes at 2,270 branches, and now
  take seconds with the same answers. The path limit `banner` and a keel stamp use picks from that same read, so a file
  hundreds of branches edit costs no more than any other, and a gitlink names its branch there too. A name starting with
  `:` or holding `*?[` is read as a name, not a pattern, and a branch whose history does not read is named on stderr and
  left out. Cases compare each caller with the original walk, and bound its git calls at 2,000 distinct branch tips, on
  a main with merges too.
- `knowledge-commit` commits only the explicit note paths during a redaction release, preserving unrelated
  staged changes so they cannot inherit the release's secret-check exemption. Releases without paths are refused, and one
  whose notes already match HEAD says nothing to commit, whatever else is staged.
- `layer-check` (coding-scope S1's landing review): the `s10-carry` exemption by CLI or env exits 2 for an unattended
  caller, and the freeze's FAIL line no longer names the trailer. Where neither `origin/main` nor `main` resolves, the
  trunk is a ref whose own workflow.json names it as `"main"` and that is not HEAD's tip (a branch naming itself or an
  older branch lifts nothing), and with none `--config-frozen` answers from HEAD's committed policy instead of
  refusing. Git's mount-point form of "not a git repository" counts as a confirmed non-repository; a dangling
  gitlink's "not a git repository: <gitdir>" stays a discovery failure.
- `vault_commit` names every record its rebase moves, at once and by host: a parked autostash is posted before the
  push (a hook killed in the push has named it), by the sha read before the resets; every blob of a reset path is
  listed, one taken again before each retry; a retried abort first writes the tracked files it will reset as blobs
  and names those written since the stop. A rebase cut by its timeout is named, and one a killed hook left open,
  HEAD detached, is named by a later SessionEnd once it has sat 10 minutes, once a day. Unmerged paths have a why
  of their own ("the vault holds unmerged paths"), once a day, never held by the push line. Lines naming a stash
  entry, a commit or an open rebase say on which host.
- checks-ci-only (2026-12-22): `knowledge-commit --in` runs no suite the repo's CI runs. Where main's `.github/ci/line`
  names `bash hooks/test_hooks.sh`, it pushes the branch and takes the pull request's verdict through wharf-runs'
  `check`, readying and merging only on a green; `bootstrap.sh --check` and `layer-check` still run here. No verdict
  within `KNOWLEDGE_CI_WAIT` minutes (8), or no way to GitHub, ends `PENDING — …`, exit 75, with the commit, the
  reviewed diff and the asked tip kept, so the same line run again reads the same CI run. The vault, and a layer with
  no such list, keep their check as it was.
- `layer-check` preserves Git discovery failures instead of reading a mutable local freeze policy;
  overlay mode requires comparison history even when no freeze flag is passed. Regression cases cover
  discovery errors, confirmed non-repositories, missing history and detached checkouts.
- `layer-check` rejects linked budget directories and bare config-directory entries under a freeze;
  `--config-frozen` refuses a trunk with no merge-base, with regression cases for all three.
- `layer-check` refuses missing or incomplete comparison history instead of skipping the ratchet or an active
  config freeze; a broken `origin/main` comparison cannot fall back to a local `main` ref.
- `bin/layer-check` (coding-scope S1): the knowledge layer's closed-set, ratchet, `docs/` freeze, config freeze (with
  the named `s10-carry` exemption via CLI, env, or commit trailer), `--overlay` mode, `--vault` mode (`me/` ≤ 100 lines
  alone), `--no-transitional` (post-S11), `--config-frozen` probe, and `rules/` ≤ 250 lines budget, reached directly or
  as `regatta layer-check <checkout>`; registered on `autofinish_exclude` and `path_classes.JUDGES`, with
  `tests/layer-check.sh`. `knowledge-commit` now runs `layer-check` beside `bootstrap.sh --check` (and `--vault` for
  vault launches) and guards `bash hooks/test_hooks.sh` on the file's presence so S6 can delete it.
- `knowledge-commit` posts a healed rebase's autostash as it exits, so the line in the vault's tracked bulletin no
  longer blocks the push of the run that healed, and names the host.
- coding-scope S13 (2026-12-30): `knowledge-commit` and `lib/atlaslib.py` gain a third role, `overlay`, keyed by the
  `regatta/overlay` marker (its folder name or the role word `overlay`, overridden by `ATLAS_OVERLAY` or
  `REGATTA_OVERLAY`), with the same worktree, review and CI launch road as the layer. Once the overlay resolves to a
  separate checkout from `atlas/layer`, overlay launches run `layer-check --overlay --base "$base" .` after
  `bootstrap.sh --check`, enforcing `config_freeze` (and S10's `s10-carry` exemptions, echoing `WAIVER` lines) without
  the layer's closed set or `rules/` budget; while `layer` and `overlay` still resolve to the same checkout before a
  host flips its marker, both that checkout's name and `overlay` keep the layer's full `layer-check --base "$base" .`
  so `docs_freeze`, the closed-set ratchet and the `rules/` budget stay enforced alongside `config_freeze`
  (`tests/atlas.sh`).
- `vault_commit` retries a conflicting rebase's abort that a held index lock refuses; a rebase still open
  after the retries is named in a bulletin line of its own ("the vault is left mid-rebase", never held by the
  day's push line), with a remedy that resets no file: resolve, commit, then wharf's `finish-stuck-rebase`.
- `vault_commit`'s push of the vault's main survives the SessionEnd race (embark 2026-11-02 D5): each of up to
  three attempts commits what is in the tree first, then fetches and rebases with `--autostash` (`pull --rebase
  --autostash`, split so offline stays quiet), then pushes; a parallel session's dirt now rides in the commit
  instead of leaving the records local. The note names the cause (the pre-push guard and its last words, a
  credential, the network, origin's rules, a conflict, or origin moving under all three pushes, which the vault's
  guard reports in its own words, read as such; its bypass line is never quoted); a refusal with origin unmoved is
  still reported at once. Another session's open rebase or merge is left alone, with no note (the hook judges a
  rebase its own only when no state dir existed before it). An autostash git keeps in the stash, on a conflict, over
  a tree that changed under the rebase, or in the abort of a conflicting one, is named, paths and the entry's sha, in
  a bulletin line of its own under its own why, so it and the day's push line never hold each other back; an ssh
  key refused reads as a credential, not the network; a conflicted path goes back to HEAD, or out of the tree where origin deleted
  it. No commit, and no gated-file line, is made while a path is unmerged, so no conflict marker is swept up, and a
  gated path is posted once per run. A push
  note goes to the bulletin **once per repo per day**: `bulletin.py --post … --once PREFIX`, checked under the
  append's lock (eight sessions posted the same refusal on 10-26/27).
  A rebase that dies between making its autostash and writing the rest of its state (an index lock at its reset)
  is quit, not aborted, when the autostash was made from this run's HEAD: the entry is stored and named, and the
  vault is no longer left with a state `rebase --abort` cannot read.
  Its note says the changes are in the tree as well as in the stash there. A push refused with git's own
  `error:`/`fatal:` line (a server's 500, a remote that hung up) quotes that line rather than blaming the pre-push
  guard; a rebase that could not start names an autostash git stored on the way out; before a conflicted path goes
  back to HEAD, the tree's copy is written as a blob and named, so a write that landed after git's apply is kept;
  and a `·` in a path no longer voids the bulletin line.
  SessionEnds on one Mac now take turns: an exclusive `flock` on the vault's git dir, waited for up to 10 s (a
  filesystem with no locks at all, ENOLCK, waits for nothing and goes on), so
  two hooks' rebases no longer read each other's state as their own and quit or abort it (which left HEAD
  detached); git runs under `LC_ALL=C`, so the refusals it reads are in English. A conflicted path is reset only
  once git really stored the autostash (a failed `stash store` exits 0 too): otherwise it is left unmerged and
  named with the change's commit. Paths are read with `-z`, so a name git would quote resets, and each reset is
  retried on a held index lock rather than left unmerged.
  Right before the rebase it sweeps again, in place, up to three times while the tree is still dirty; a tree still
  dirty after that is never rebased over, as git's autostash reset would lose a write landing in a file it set
  aside, and waits for the next SessionEnd, as before (a dirty tree with origin unmoved still pushes). A record
  those sweeps commit when main was level with origin is pushed in the same run. A rebase that died after its
  reset says the changes were set aside and the tree no longer holds them, never that they would not re-apply; an
  abort or a rebase that never started says they would not re-apply with main where it was, never "over origin's";
  an autostash git could not store (a held `refs/stash.lock`, where `rebase --quit` and `--abort` exit 0) is named
  by its commit on every road, in a line of its own under its own why, "a vault record is in no stash entry"; and
  the paths an autostash names are read literally, so a name starting `:` is not pathspec magic.
- `knowledge-home` gives two open repos of one folder name a home each, `memory/<key with / as ->` (memory-by-path,
  the owner's pick of 2026-12-28); a repo with no twin keeps its folder name. Before, `adopt --all` passed both by and
  their memory stayed in each login dir. A folder both wrote waits for the new verb `split <name>` (a dry run without
  `--apply`), which moves only a note that names one repo beyond doubt, keeps both versions of a clash, lists the rest
  and leaves the old index leading to each home. Each home names its repo in a `.home` file, by which `adopt --all`
  re-points a link, and which it writes itself for twins that never shared a folder. `vault_folders()` is the
  reader's list. `tests/memory-twins.sh` has the cases.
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
- `knowledge-commit`'s heal of a dead rebase no longer refuses a folder holding an `autostash` (vault_commit rebases
  with `--autostash`, so a killed one now holds it): `rebase --quit` stores the entry, and the line names it, as a
  copy where the tree still holds those changes, or by its commit where git could not store it, on stdout and on
  the bulletin (an unattended caller keeps only the commit's last line). A folder holding the autostash alone (a
  kill before git wrote head-name), untouched for 2 h, made from HEAD, is quit the same way.
- `knowledge-commit` refuses, naming them, while the tree holds unmerged paths with no operation open, the
  conflict of an autostash vault_commit leaves when git could not store the entry: its `add` would have marked
  the markers resolved, and the push carried them to the other Mac.
- `knowledge-commit` quits a rebase that provably died before its first pick — no `done`, HEAD attached to its head-name and equal to its orig-head, no index lock, the folder untouched for 2 h — and puts back the files its killed checkout of onto wrote (each onto's blob or a cut-short prefix of it, with its mode) or removed, refusing and naming any file it cannot tell from an edit (neither blob, unreadable, a case-folded twin in either tree), and refusing beside another open operation or a staged change, instead of refusing every call: one Mac's vault held one from 2026-11-14 to 11-28 (the 11-22 dream's D2).
- `docs-index` loads keel through the core's `common.load_source` (atlaslib's core), not load_module, which Python 3.15 removed (code-quality S4).
- The hooks' four broad-and-silent handlers name their types (a git or bulletin call's OSError, ValueError or
  SubprocessError; a resolve loop's RuntimeError; stdin's AttributeError, OSError, TypeError or ValueError): code-quality S11.
- `knowledge-home init` writes a plain PR repo: `autofinish: all`, `docs/` and `TODO.md` as records,
  `.claude/workflow.json` excluded, no `merge` key, and memory/ and dreams/ in place but git-ignored
  (no `memory/README.md`, which would track it); an existing checkout's missing ignore lines are named,
  as are a memory/ git still tracks and a `merge` key (the old shape, half converted), and an
  ignored memory/ a fresh clone lacks is made (the owner, 2026-10-31: every scope knowledge repo
  but the vault runs the PR workflow).
- memory-links' build review (2026-12-14): `adopt` leaves an empty old home an open twin still links to when it
  rehomes a confidential repo out of it, so the twin's link never dangles, and a confidential checkout two scope
  entries reach (a link key and its absolute path) is no twin of itself, never refused at every start.
- Every registered repo's auto-memory, in every login dir here, ends behind its link (memory-links, embark
  2026-11-09 D3, answered for every host): `knowledge-home adopt --all` links each repo checked out here in each
  login dir, and the new SessionStart hook `hooks/memory_links.py` runs it quietly at every session start. A plain
  folder beside a home that already holds files is now merged into it, never refused and never overwriting: a file
  the home lacks moves in, the same bytes are dropped, a different file moves in as `<stem>.from-<host>-<login>.md`, and
  `MEMORY.md`'s new lines are appended with a renamed file's pointer re-pointed. Every name is settled before a file
  moves, no two entries given one, and an error mid-merge puts `MEMORY.md` back where Claude Code reads it, naming
  only files that moved. `MEMORY.md`'s bytes pass through as they are, a non-UTF-8 byte included; a non-UTF-8 name
  prints escaped, never ending a run part-way; and the `.from-` tag names the host, so one login merging on two Macs
  never makes one name with two contents for the vault's sync to meet. An empty old home is rehomed beside a home another login filled first, never refused
  at every start, and a knowledge-home that crashes gives the hook one line naming the cause. A file is placed by a hard link, never over one another writer made since, and
  MEMORY.md's aside is rewritten through a sibling file, so a full disk never cuts it short. A confidential
  repo's lines are held back as `--quiet` holds them and the rest printed whole by default, so the plain dry run a
  session may run never prints a confidential name; `--show-confidential` prints them whole, and `--hold-confidential`
  (lighthouse's `account setup`) still says so. A login's link to a vault folder that names no registry key (a folder
  named after a checkout since renamed under the key's own leaf) is that repo's old home: `adopt` rehomes it and
  `check` notes it, never "left alone". `--scope NAME`
  prints one confidential scope's lines whole and holds every other's, the form the held summary names. A file a
  session replaced or edited mid-merge stays in the login folder for the next run; an open alias of a checkout is
  judged by the checkout's own key, by `check` as by `adopt --all`; a cut-short aside goes through the merge even into an empty home. A move to another volume renames its entry to a staging name first, so a file a session writes during the copy is never deleted, and a stage a cut-short run left is put back under its name, or merged in beside one a session made anew; `check` faults on such a stage and notes a cut-short copy. `knowledge-home check` (which
  `bootstrap.sh --check` runs) fails on a plain `memory/` folder of any repo outside a confidential scope in a login
  dir whose settings.json runs `memory_links.py`, notes one where it does not yet (the landing review's D1, answered
  B: a plain folder alone never turns a host's check red before the overlay wires the hook; a login-folder clash or a
  link to another home faults wired or not, since the hook clears neither), and notes one under a worktree's slug. One Mac had kept six projects' memory in plain folders the vault never saw. Passed
  by, never linked: two open repos of one folder name, whose one vault folder would hold both projects' memory
  (no home rule yet: TODO.md [memory-twins]); a vault not cloned here; a vault that is a sparse checkout without
  `memory/`; two checkouts whose paths give one Claude Code login folder (`acme/web`, `acme-web`), refused by
  adopt and faulted by check; a checkout an absolute confidential glob holds, as a relative one; an open repo whose vault folder a confidential repo of its name may own, by single
  adopt too. `adopt --all` (the hook, account setup) never moves a knowledge node's memory into the vault, as a
  scope read open by a slip would: a hand `adopt` does, and an empty plain folder is no fault for `check`.
  The hook runs once the overlay's `bootstrap.sh --hooks` wires it (its own change there). Each key's checkout
  and the registry's key sets are read once a run (21 s at 175 keys and 7 login dirs before, past the hook's 20 s
  bound; 1.9 s after); a checkout two open keys reach through links has one home whichever key a hand adopt names;
  an `ok` line is never counted as held, so a linked host's `account setup` reads ok; check names the hand merge
  where adopt --all refuses a plain folder beside a link to the full old home; and the hook keeps its whole output in
  the core's log dir (`memory-links.log`) and names that file when its line is cut. A merge in which a session
  changed an entry after the plan merges no index that run, so the home's MEMORY.md never points at a copy the
  kept file no longer matches; an open alias of a confidential checkout no longer blocks its rehome into the node;
  and the registry is parsed once a run, its tear judged on the dict every judge reads.
  The landing review of 2026-12-22: a repo only an absolute entry for another host's projects folder takes has no
  home here, where it read as open; a confidential flag of any value but false or null counts; a hand `adopt` takes
  the hook's lock, waiting 5 s; an old home two projects link to is refused, never moved to one of them; two members
  of one folder name under an absolute glob are refused by adopt and faulted by check; an open scope led by the
  vault no longer reads its home as an old one; a folder the home holds the same is dropped; a relative link out of
  the folder is made absolute before it moves; a renamed file's pointer follows in its `<…>`, `%20` and titled
  spellings; a mistyped `--config-dir` exits 2; and the hook names a crash that came after its first moves.
  Its round 2: MEMORY.md joins as one block, fences, blank lines, repeats and line ends kept, less the index lines
  the home holds; a repo whose old vault folder another host moved into its own node gets the last committed files
  back from the vault's git history, and says so; one login dir's error no longer leaves the later ones unlinked;
  an unregistered clone under another host's confidential glob is refused; a moved note's links follow a renamed
  neighbour; an open repo listed by another host's path too is no twin of itself; `check` reads where a twin's link
  goes; and the hook leaves a run stuck past its bound instead of waiting on it, and its log keeps earlier runs.
  Its last fixes: that restore runs once a repo, before any login dir, whole or not at all, and never for a folder
  another repo shared or over a home that holds files (the line names the commit); a rehome is refused while a
  registered repo of another name, or a checkout outside the projects folder, links to the folder; and only a path
  under another host's folder of our projects folder's name counts as the same repo.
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
