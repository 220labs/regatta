# atlas — knowledge with three lifecycles

What a team of agent sessions learns, kept where it survives: a learning for this week (the
bulletin), a learning for good (promotion into the rules), and the record of the work itself (the
vault commit, the docs map of charts and records, routines kept in git). Aurora, the weekly
loop that consolidates all three, is a module of its own and builds on this one.

| Piece | What it does |
| --- | --- |
| `hooks/bulletin.py` | the bulletin: dated, expiring one-liners every session sees once (`--post`, `--list`, `--prune`; as a hook on SessionStart and UserPromptSubmit) |
| `skills/share` (`/share`) | posts one learning to the bulletin, with why it matters |
| `skills/promote` (`/promote`) | moves one learning into the layer's rules or lessons, or the owner's profile in the vault: searched, drafted, shown, landed reviewed |
| `hooks/vault_commit.py` | SessionEnd: commits the vault's records and pushes its main |
| `hooks/memory_links.py` | SessionStart: every registered repo's auto-memory, in every login dir here, behind its link (`knowledge-home adopt --all --quiet`; silent when all is linked) |
| `hooks/archive_transcript.py` | SessionEnd: copies the session's transcript out of Claude Code's 30-day sweep |
| `bin/knowledge-commit` | the one door from any session into the layer, the vault and the overlay: records in place, everything else through a reviewed branch |
| `bin/docs-index` | the docs map: charts say what is, records say why (`check`, `banner`, `move`, `relink`, `due`, `reads`) |
| `bin/knowledge-home` | where a repo's auto-memory lives by the registry: a confidential scope's in its knowledge repo, the rest in the vault, two repos of one folder name in a folder each (`where`, `adopt`, `adopt --all`, `split`, `init`, `check`) |
| `bin/linked-notes` | one person's notes per project, on their own Mac, and approved links that let another project recall one (`register`, `remember`, `share`, `unshare`, `recall`, `check`); one stdlib file, no core needed |
| `templates/agy/skills/` | `/remember` and `/recall` for Antigravity, which run `linked-notes`: templates the core's `agy-kit` fills in, not skills of this plugin |
| `bin/layer-check` | the knowledge layer's closed-set, ratchet, `docs/` and config freezes, and line budgets (`rules/` ≤ 250; `--vault`: `me/` ≤ 100; `--overlay`: config freeze alone) |
| `bin/routine` + `skills/routine` (`/routine`) | a scheduled cloud routine's prompt kept in git, in step with the live routine |
| `bin/skill-frontmatter` | does each skill's and agent's frontmatter parse |
| `workflows/survey.js` + `skills/survey` (`/survey`) | a wiki that documents code in other repositories, built or refreshed by a multi-agent workflow: readers per area write evidence dossiers, checkers correct them, writers own disjoint pages, fact-checkers re-derive the claims, fixers apply what holds; configured by a `survey.json` beside the wiki |
| `bin/workflow-check` | does each workflow script load as Claude Code's Workflow tool loads it: a literal meta, matching phases, a body that parses |
| `tests/check.sh` | the module's check; no network |

Install: `claude plugin marketplace add <this repo>`, then `claude plugin install atlas@regatta`
(it needs the core, `regatta`). From a clone: `sh modules/atlas/install.sh --check` says what is
found. The plugin ships no `hooks.json` yet: the hooks are wired by whoever installs the shell
face (on the owner's Macs, the overlay's `bootstrap.sh --hooks`), so a Mac that has both never
runs one twice.

## The layer, the vault and the overlay

- **The layer**: what every session loads — `rules/`, `lessons/`, skills, agents. It lands
  through reviewed pull requests.
- **The vault**: the records written in place on its main — the bulletin, auto-memory, inbox
  notes, dreams, `log.md` — and the owner's profile in `me/`, which lands reviewed.
- **The overlay**: the private configuration checkout — `values`, `links`, `board-keys`, `repos.json`,
  `settings/`, `organizations/`. It lands through reviewed pull requests (checked with
  `layer-check --overlay` once separate from the layer, so its branches meet the config freeze
  without the layer's closed set or `rules/` budget; while co-located with the layer, the layer's
  full check still runs).

The layer and the vault are each one file in the regatta config dir (`$REGATTA_CONFIG`, else
`.config/regatta` in the home folder): `atlas/layer` and `atlas/vault`, the name callers pass to
`knowledge-commit` on the first line, the primary checkout on the second. `knowledge-commit` also
takes the role words `layer` and `vault`. `ATLAS_LAYER` and `ATLAS_VAULT` override the paths for a
test suite or one shell, and so does the variable a key names on an optional third line (an
installer whose scripts already use one).
The overlay is keyed by the `regatta/overlay` marker (one line: its primary checkout; `knowledge-commit`
accepts its folder name and the role word `overlay`, overridden by `ATLAS_OVERLAY` or `REGATTA_OVERLAY`).
A fourth key, `atlas/records`, names on its one line the checkout whose `docs/` holds the records and their map
(regatta's, since coding-scope S7); aurora's charts section, plumb's `knowledge-numbers` and keel's `list` and `open`
read it, and `ATLAS_RECORDS` overrides it.
Where an overlay is installed (its `regatta/overlay` marker in the config dir), a missing `atlas/layer` or
`atlas/vault` is refused, never guessed; without one, the vault defaults to `atlas` in the XDG data folder. A
missing `atlas/records` is never refused: its readers read the layer as before.

`layer-check` compares a branch with `origin/main` (or local `main` without that ref; with neither, a ref whose own
`.claude/workflow.json` names it as `"main"`, never HEAD's tip), and a PR's
merge commit with its first parent. CI must supply that history: a missing comparison base fails
with exit 2. `--base REF` selects an explicit comparison; `--vault` only checks the worktree's `me/` budget.

## A scope's knowledge repo

A scope in the registry flagged `"confidential": true` is a node nothing outside it reads: its
repos' auto-memory lives in the scope's knowledge repo — its anchor, the scope's first repo,
`<scope>-knowledge` by convention — at `memory/<repo>/`, and the scope's docs in that repo's
`docs/`. `knowledge-home init <scope>` gives a new knowledge repo a `docs/` map and the plain PR
workflow (`autofinish: all`, no `merge` key), with `memory/`, `dreams/` and `evolve/` in `in_place` but
git-ignored, so /finish launches it through its PR as any repo (it lands unattended once its
`AGENTS.md` names a check; a fresh clone's absent memory/ is made by `adopt` or `init`; in an existing knowledge repo it names what is missing, for
a branch to add); `adopt <repo>` moves a repo's memory into its
home and links each login dir's `projects/<slug>/memory` to it; `check` fails where a confidential
repo's memory sits outside its node, or where any registered repo's memory is a plain folder in a
login dir whose settings.json runs the hook (a note in one that does not run it yet).
Every other repo's home is the vault's `memory/<repo>/`, its folder name; where two open repos have one
folder name, each one's is `memory/<key with / as ->/` (`x/film` and `oss/film`: `x-film` and `oss-film`). `adopt --all`, which the SessionStart
hook runs and lighthouse's `account setup` too, does it for every registered repo checked out
here in every login dir: a fresh login dir is linked, and a plain folder beside a home that holds
files is merged into it — a file the home lacks moves in, one that differs moves in as
`<stem>.from-<host>-<login>.md`, `MEMORY.md`'s new lines are appended — never overwriting the home.
It fails closed: a repo in a confidential scope and an open one is confidential, and a registry
that does not read, or a confidential scope with no anchor, is refused — never sent to the vault.

**When a twin appears later**, a repo that was alone keeps working from `memory/<name>/`: its links stay, and
nothing moves by itself. Neither repo is linked, moved or merged further while that folder holds notes; `check`
notes both and names the verb. `knowledge-home split <name>` prints what it would do and `--apply` does it: a note
that names one of the repos beyond doubt (its path under the projects folder, or its whole key, and not the bare folder name, which may mean any) moves to that repo's
home with its index line, and `](file.md)` links between notes follow (a `[[name]]` one is left as written, and so is one inside a subfolder); a different note of its name already there stays beside it,
the mover as `<stem>.from-<name>.md`; every other note, and the index's own text, is listed and stays for a person, or goes to the repo a person
names with `--rest <key>` (the usual word where one repo was alone until now), the text whole and in its order. The old
index then leads to each new home, and each home names its repo in a small `.home` file. Both travel with the vault, and
each host's next `adopt --all` re-points its links by them; twins that never shared a folder get them from `adopt` itself, and need no split. A note a session still writes through the old link is
named as `adopt` re-points that link, and by `check` until a person places it; where the folder is by now the home of a
repo at the projects folder's top, `check` names only a note that names another repo, as the rest may well be that repo's own. A repo whose twin goes keeps the home it has. A repo of the name that joins once the others are settled gets a home of its own the same way, from
`adopt` alone. A home of that name that already holds notes and says no owner is left by `adopt` until a person says whose they are; `check` names it, and `split` before it moves anything there.
Names that differ in case alone are one name here, on every host. Notes that a repo turned confidential since may have left in the shared
folder are a fault in `check` until a person sorts them. Two keys that give one path name (`x/film` beside a repo `x-film`) are both left until a
checkout is renamed, and a folder a confidential repo of the name may own is never split by the verb.

The scope readers are the core's (`common.scope_registry`, `scope_members`); this module never
reads the registry file itself.

## Linked notes, for a person working in Antigravity

`bin/linked-notes` keeps small notes outside every repository, in `.local/share/regatta-agy/notes` in the home folder
(`$LINKED_NOTES` names another place). It shares nothing with the vault, the layer or auto-memory, and loads nothing by
itself: a session sees a title only when `/recall` is asked. No hook, daemon or network.

- **A project** is a Git common directory registered under a short ID. Its worktrees share its notes; a second clone of
  the same name is unknown until it is registered under an ID of its own. The directory is known by its path, so
  `unregister` an ID before another repository takes its folder. The skills pass one `--root` per open folder,
  and folders of more than one project are refused.
- **A note** has one home, `memory/<ID>/<note>.md`. `remember` and `share` first print exactly what would be saved or
  shared, with a token; only the same command with that token writes.
- **A link** lives in the receiving project's `index/<ID>.json`: a relative path, both IDs, the day it stops and the digest of
  the approved text. An edit of the note, that day, `unshare`, or unregistering either project stops it at the next recall.
  Sharing it again is the review of an edit. A shared note cannot be passed on, and nothing inside a note is followed.
- **`check`** is offline and writes nothing: 0 all ok, 1 a `FAIL` (a filesystem link in the store, a file or a
  repository that does not read, a store open to other users or inside a repository), 3 something `owed` (a link to
  review, a checkout that is gone).

It chooses what a session recalls and is no wall: any program of the same user can read the files, so a note holds only
what may go to the model's vendor.

The two skills carry `@LINKED_NOTES@` where the tool's command goes. Whoever installs them puts the absolute path there.

## Optional peers

Found through the core's one lookup, `common.tool()`; each is a fallback when absent, never an error.

| Edge | With the peer | Without it |
| --- | --- | --- |
| G19 — `keel` for the bulletin's Open line | `📂 Open: …` once per session | no Open line |
| G19 — `keel` for `docs-index`'s nested sets | a set is one record row | every record needs its own row |
| G20 — wharf's `pr` and `carried.py` for `knowledge-commit --in` | pushed, PR readied and merged, the primary fast-forwarded | landed on the primary's main locally, said so; a non-prose change main's `.github/ci/line` holds for CI is refused |

## Without GitHub

`knowledge-commit` launches through wharf's `pr`, whose `pr merge` without GitHub asks for the whole
check line passed through wharf-runs' `check` on the tip (wharf's "Without GitHub"), a pass
`knowledge-commit`'s own checks do not record: run `check <worktree> --full` first. With no origin
or no token it fast-forwards the primary locally, as before; with an origin it cannot reach, a non-prose change stays
PENDING (exit 75) where main's `.github/ci/line` lists a command, since only the pull request's CI runs those. The
vault's SessionEnd commit pushes its main to any git origin, and does nothing without one.
