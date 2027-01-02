# aurora — Aurora Borealis, the night job

Aurora Borealis is the work that happens while the owner sleeps: the weekly loop that reads the
week back and leaves proposals for the morning. Each job is a **section** with its own cadence;
a night runs the ones that are due, mechanical and cheap first, the judgement last. **Embark**
is the Monday sitting that walks the owner through what the night left and applies what they
approve.

| File | What it is |
| --- | --- |
| `bin/weekly-run` | what launchd runs: `weekly-run aurora <cwd>` picks tonight's sections, runs the tend and the classify (zero tokens), then one `claude -p "/aurora <section>"` per section under a time cap, then the trim section (zero tokens, under the same cap; on a Sunday night it waits until 00:30 for every host's day files), and checks each section's proof; `--dry-run` prints tonight's order, `--due` is the same as a precheck (exit 3 when nothing would run); `weekly-run where` prints where things are; `weekly-run aurora --scope <scope>` runs one scope's pass instead, from the scope's anchor and on its login (or, for an open scope naming none, walking `account pick --room fable` and `account allowed` across the scope's repos, vault and layer after `evolve open --quiet-exit`), on Claude or, as `aurora/scope-pass-harness` says, on agy or codex through wharf-runs' `harness run --mode pass` |
| `bin/embark-memo` | the week's `/embark` sitting as one course memo, by code: the dream's D-items with the sections they quote copied under them, `## To start, not asked` before `## Decisions` (filtered through `keep_public` in regatta's view), the branches file as one item (a table per class), the sextant's PROPOSE items, the charts dry run, one item per FAILED line; refuses a dream dated before the latest Sunday on or before `--date` unless `--dream` is given; vault first (Evolve S2): the whole memo goes to `<vault>/dreams/<day>-embark.md`, and regatta's view leaves out every item, copied section and Do-this-now line about a venture or the household (a venture's name, a personal path, `Vault only: yes`), and the dream's "Memory clean-up" whatever it says, with a pointer or a count. `weekly-run embark <cwd>` (the sextant job after its session, and `aurora` after its dream launches when the sextant already ran this week) commits regatta's view as `docs/embark/embark-<day>.md` in regatta on `claude/<host>/<day>-embark`, pushes it and runs `keel line`; helm's board puts it first in the owner's column; `--dry-run` prints it |
| `bin/week-digest` | what the owner typed this week, per project and session, this host's transcripts and the other hosts' that wharf's `tend --mirror` pulled or that they pushed here (each labelled by host, with one line naming the mirrored hosts read and the last pull or push of each, 0 sessions included, or `"mirror: not configured"` when `wharf/transcript-mirror` names none and the mirror holds no host's folder) — the raw material the dream reads, a launcher's prompts left out and counted; the text digest prints session times in the owner's zone (`helm/time-zone`, else `TZ` or `/etc/localtime`, named once in the header) and a paste as `[paste N chars]`, its words never marked `✱`, while `--json` keeps UTC and the paste — and `--promote-tags`, the tagged lines in primary checkouts (no `.claude/worktrees`, linked worktrees or dependency/build trees) under a `--timeout` deadline (180 s by default); a confidential scope's counted, never quoted, `--scope` for one scope; read-only |
| `bin/memory-diff` | `memory-diff MEMORY RULE [--destination PATH]`: read-only retirement check; prints each memory sentence, bullet or heading whose content words the destination lacks (exit 1), exits 0 when covered or pointer-only, 2 on failure to read, compare or print; dream proposes a trim and embark repeats the check before deleting |
| `bin/scope-pass` | the code half of a scope's pass: `where` (what it reads and writes, and whether it may run), `check` (a confidential scope's draft names none of its paths, files (by `listing`'s read of each repo, less what an open repo here has), a confidential node's host name that holds the scope's or a repo's, or explicit words — bare scope, repo and branch names pass; `<anchor>/.claude/words.txt` holds the node's own, a `re:` line a family of ids, read across hard wraps; `--judge` adds the gate's `scope.brief` judge for a brief leaving the node, `pickup seed --from`'s review, or `scope.upstream` on the pass's draft; `--own-name` asks no judge and reads the files' rule on the lines alone that name the scope or a repo of its, for chunked packet screening; `--json` names the scope and uses fixed codes for confidential errors and reasons while keeping full diagnostics on stderr; plain clean output without `--judge` says no judge ran), `listing` (how many files git lists in each repo of a confidential scope here, and how many names its history holds, or why it lists none; how many each open repo's local main holds, one that shares a git dir with any folder a confidential scope names never read; one plain clone layout is read, nothing is fetched, no file is named, and `SCOPE_PASS_LIST_SECONDS` (30) bounds git's time, in `check` and `record` too), `record` (the export gate, Evolve S2: the dream on the anchor's records branch `claude/<host>/<day>-scope-pass`, pushed, its pull request made ready for the anchor's own merge to land; the draft under the export-safe heading `# Upstream — <day>`, scanned and, for a confidential scope, judged on the gate's `scope.upstream` row, written to the vault's inbox as the exact bytes judged; a receipt (cycle, records ref, sha256, the judge's revision) beside the dream; `log.md` gets a word, never a count; a hit or a leak holds the draft inside the anchor), `proof` (LAUNCHED only on a verified receipt and the dream on the anchor's main, WAITING while its pull request is open; `LEAKED` when a confidential file on the vault's main is bytes no complete receipt of the day named; exit 2 when the node's word list cannot judge and the receipts settle nothing), record's exits (0 recorded, 3 held, 1 retry, 2 a word list that cannot judge, 4 leaked), `receipt` (the verified receipt as JSON, for weekly-run's log and the barrier) |
| `bin/evolve` | the code half of Evolve, the self-improvement loop (docs/self-improvement-2026-10-30.md in regatta): `probes` walks the owner's answer surface — board, link, render, saved, ingested, resumed — through keel's own verbs on a synthetic doc in a scratch repo, at zero tokens, and with `--doc`/`--board` the link and render stages of real docs, read-only, `--board` also failing when the published helm board's scheduled clock is at least 3 hours old, even past 7 days; a local render cannot hide a stopped publisher, and an unread configured page or a manual publication fails too (no configured board: says so and passes); fenced confidential docs are never read or named, while their repo keys appear in `fenced_repos` unless the registry is torn; one record line a run in `<log dir>/aurora/evolve/probes.jsonl`; aurora's nightly job runs it after the tend, a broken stage a `FAILED probes` line. S3: `coverage` builds the register (each lens × source × scope: `observed`, `stale`, `source_missing`, `unread`, `inaccessible`, `excluded`, `not_applicable` or `fenced`) from `lenses.json` and each scope's profile (`<config>/aurora/scopes/<scope>.json`), names the surface nothing reads (every registry repo, the log dir's and the config dir's entries, minus what a source reads; confidential registry repos and slug-named log entries matching registered keys or verified git roots are named without opening them, while profile-declared folders, symlinks, descendant slugs and torn-profile entries stay withheld, unresolved ones counted in `unobserved_unnamed`), and writes each scope's collector manifest, which a `quiet` receipt needs, judged against the last complete pass's, whichever host ran it: `record` commits it to the scope's records home as `evolve/<day>-manifest.json`, naming no host and no repo. Wake sensors use member-scoped verdict content, owner prompts, a host's own local heads and origin's, which `open` fetches first. Clone policy excludes off-yard members from local coverage; their usage day rows still wake their scope, except in a confidential scope, or where a confidential word names the member or its folder holds a confidential checkout: such a member stays `inaccessible`; `conformance` sorts the declared rules (`<config>/aurora/conformance.json`, a profile's `conformance`) against the transcripts' tool calls into dead, holds, violated and worked around; `validate` and `schema` hold the finding, coverage, receipt and ledger records to their schemas; `action-id` is hash(finding id, action version, target scope). Every verb reads the registry once and walks every scope; display outputs name confidential scopes directly while stored receipts, manifests, findings, staging paths and `action_id` keep the core's scope marker, and a confidential scope's transcripts are never read outside its own `--scope`, nor its mirrored ones there (an archived mirrored file is opened as far as its first cwd, which fences it) |
| `lenses.json` | the fourteen lenses (Ring 1, on `autofinish_exclude`): each lens's question, the sources it reads under `{log}`, `{config}`, `{anchor}`, `{repo}` or `{pool}` (every host's published copy; `role` names the one host that writes it), a verb or git, who reads each into a lens, how fresh it must be; the collectors a quiet receipt rests on; the outcome classes and their observation windows; the conformance thresholds |
| `lib/evolve_meta.py` | `evolve meta`, the Sunday rotation: the loop's own slices (lenses and prompts; routes, gates, budgets and the knee; scorecard, cadence and Ring 0) each reviewed by a different designer (the gate rows `evolve.meta.*`), one slice also by a second as a paired shadow, and one open scope's findings by a blinded challenger (`evolve.challenger.codex`) once its pass has a receipt. One slice a week by default; all three with `--every-slice`, or where the North Star's `meta.slices_per_week` is 3. A packet holds allowlisted files as `main` has them and counts, each file judged by `scope-pass check --judge`; a vendor starts on macOS alone, through wharf's council's fenced arms, after its first case held and inside its week's ceiling. It stages at most one candidate a slice in `<state>/evolve-meta-<sunday>.json` and promotes nothing. Schedule it with `clock schedule`, as `clock fire meta -- <this module>/bin/evolve meta --every-slice`; `--dry-run` says who would take what |
| `rates.json` | the designers' dated list prices, with their source; `evolve meta` seeds plumb's `evolve/rates.json` from it and never touches a row already there |
| `lib/scope_council.py` | the weekly council's roster and parallel supervision (S2, S6): the one reader of the `aurora/scope-pass-*` keys (weekly-run's single pass reads through it), what a list of models asks for, the plan that authorizes each model as an arm and as the pen, and bounded preparation and concurrent arm starts/stops on one monotonic `WEEKLY_CAP` clock; no scheduled run starts a council yet |
| `lib/scope_packet.py` | the weekly council's evidence: one packet at one commit, the same bytes for every arm — the opening, the lenses, carried findings, the section's scoped readers, each member's commits and diffs — with what names a confidential scope or holds a credential's shape held back, and every gap listed; then `assemble` (S8), the arms' papers for the pen: those this attempt's results and the owner's record both name, read and screened again, under labels drawn by lot above the pass's own prompt, or why no pen may start; no run prepares either yet |
| `lib/scope_owner.py` | exclusive per-scope ownership for Aurora's weekly council (council-pass-redo S4): a nonblocking `flock` on a stable, never-unlinked, non-inheritable lock inode and one durably synced JSON owner record keyed by canonical scope, reserving the scratch root before creation, binding every writer/worker/pen/debt transition to the active token, and deleting the record last once every handle and debt is settled; no run claims one yet |
| `lib/scope_recovery.py` | the way back from a council owner that died (S7), from its record alone: `recover <scope>` proves the owner ended, stops what it left running by number and birth, erases its private scratch by device and inode, and deletes the record last (exit 0 clear or settled, 1 held, 3 an owner lives); what cannot be proved keeps the mark. `show <scope>` and `release <scope> --mark ID --why TEXT` are the owner's alone and refuse an unattended caller; nothing outside the scratch is ever written; no run calls it yet |
| `lib/scope_supervisor.py`, `lib/scope_supervisor.sh` | S11's private shell pipes and S6's bounded lifecycle supervision: token and receipt checked requests (`prepare`, `run_arms` and owner transitions), durable acknowledgements, interruptible waits, child descriptor closure, concurrent bounded lifecycle shutdown before marking `recovering` and releasing flock; no scheduled run starts this supervisor yet |
| `lib/scope_arm.py` | one arm of the weekly council (S5): the owner's side starts a worker, records it and lets it go; the worker asks the plan's gates again, runs one model once in wharf's fenced box and writes its checked answer outside it as the paper; no run starts one yet |
| `lib/evolve_people.py` | `evolve people --scope S`, lens 7's reader: the open items of the scope's committed `TODO.md` and docs that say they wait on a named person ("waits on", "awaiting", "blocked by", "owed by", "still owes", `Waiting-On:`, `Owed-By:`, helm's `@name`), each with its date and age, oldest first; one with no date is counted. Left out: a `CHANGELOG.md`, and what lies under a dot folder or one named dreams, evolve, meetings, handoff, memory, rules, record(s), archive, vendor or node_modules; a document or section that says of itself it is done, whatever stands in it; a folder the secrets guard or another confidential scope's fence closes is never read, and its files are counted. `helm/people` is a file of names: they mark who is listed and who is the owner, and an absent one is said to be absent. A name it lacks is a guess by its shape and is marked so (`McCarthy`, or `June`, is found only when it is on the list); a wait said in other words (`waiting for a reply from Sam`) is not found, nor is a second name past words of the first one's own (`waits on Sam for the key and Rita`), or past a bare comma when it is not on the list, nor one whose verb stands in a column's or a section's heading. A table with no leading `|` and an underlined heading are read as plain text, so what they call done is still listed. A later paragraph of an item may close it, but dates nothing above it and closes no earlier paragraph or sub-item. A tick that opens an item, or a done word with its date in one sentence after the wait, closes the item and what hangs under it, whatever else it says. It matches set phrasings and does not understand English: a wait in other words is missed without a word, of several dates the wrong one may be taken (it is printed), and where a wait it read may or may not be over it errs towards listing it. It reads each repo's HEAD and that file, writes nothing, says what it could not read (exit 1), and never opens another confidential scope's repo |
| `lib/evolve_baseline.py` | Evolve's baseline on the records home: the fetch before a pass, branch heads under hashed keys, and the newest committed manifest a complete receipt names, of the passes that ran under this host's profile, lenses file, North Star and registry entry |
| `lib/evolve_pool.py` | the fleet's records as Evolve reads them on any host: this one's own log beside each other host's published copy, the grade of a `{pool}` source over them (a late host named), and the per-host marks, off each host's published copy, by which the desk's verdicts and the calls of repos not cloned here wake a scope |
| `lib/evolve_wakes.py` | Evolve's wake sensors: owner sessions, a repo's clones and whose project a call is; the bounded child that reads what may lie on a share |
| `lib/evolve_schema.py` | the records as data a validator walks: the finding (its lifecycle in three families — proposal, execution, outcome — `found_by` and `also_found_by` for the knee rule, `action_id`), the findings file (at most its scope's cap: 5, or the profile's `findings_max` up to 20), the coverage record and its cells, the manifest, the receipt, and the ledgers (asks, themes, overrules, reservations, starts, conformance rows) |
| `skills/aurora/` | `/aurora`, and its `sections/`: `branches` (a verdict per idle branch code could not settle), `charts` (`<records>`' docs map and charts kept current, one PR), `dream` (one reviewed proposal for the always-loaded layer), `evolve-scope` (`/aurora evolve --scope <scope>`, aliased by `dream --scope`: reconcile first, fourteen lenses from `lenses.json` with one rotating deep lens, blinded critic, quiet receipt, `templates/meeting.md` for committed meeting notes, `atlas` records in `<vault>/evolve/` and open/confidential generalised lines in `<vault>/inbox/upstream/<scope>.md`) |
| `skills/embark/` | `/embark`, the Monday sitting: hands over the embark memo's course, waits for the answers (`keel sheep wait`), applies them |
| `install.sh` | `--check` what aurora finds; `--schedule` the nightly launchd job (21:00); `--remove` it |

## Where things are

Immediately before the whole-night dream, `weekly-run` collects four reports, spending no tokens. They are
knowledge-numbers (`--no-interruptions`), interruptions (`--days 7 --json --list all --timeout 810`), repos
(`--branches --fetch`) and repos (`--github`). Each has a cap of its own, 900 seconds for interruptions and 300 for
the others (`WEEKLY_DREAM_READ_CAP` sets one for all four in a rehearsal), and writes `<logs>/<night's start date>-dream-<name>.txt`, where the
names are `knowledge-numbers`, `interruptions`, `branches` and `github`. Failed, empty and timed-out reads keep an
explicit failure in their report and log `FAILED`; the next read still runs. The same rule applies to branch fetch
failures and missing parked-branch evidence reported in text despite an exit of zero. Interruptions keeps its
summary (including waiting trust dialogs) and rows together in that one collection. The section reads the files through
the exported `WEEKLY_DREAM_READS` prefix, including across midnight. A hand-typed section with no reports marks
these inputs unavailable and continues; it never takes an earlier night's file for a fresh reading.
GitHub policy drift (`DIFFERS`, exit 1) is a complete reading for a P-item when every report row is readable;
CI settings must give an affirmative `ok` or `DIFFER` verdict, or a `HAZARD` on a main that was itself read. A plan that
refuses protection (`Upgrade to GitHub …`, or any 403 on a repo the baseline never applies to), an empty repo and a
registry overlay that does not read are definite answers too, and no registered GitHub repo is nothing to check. The
same judge reads a report that exits 0, where an unread protection can hide. Refusals such as `no check.yml on main`
cannot distinguish an absent workflow from a failed read, so they retain the failure marker and their evidence.
The collaborator verdict `has no push` also conflates absent rights and failed API reads, and stays incomplete.
Unreadable inputs and failed collections retain their failure markers too.

Nothing in the module names a path of the owner's. `weekly-run` finds, and `weekly-run where`
prints for the skills:

| Name | What | From |
| --- | --- | --- |
| `module` | this module | the script's own path |
| `regatta` | the core's CLI; `regatta <tool> …` runs any module's tool | `modules/regatta` beside this module, else `$REGATTA_HOME`, else the config dir's `home` file |
| `layer`, `layer-name` | the knowledge layer every session loads (rules, skills, docs) | atlas's `atlas/layer` key in the config dir (`$REGATTA_CONFIG`, else `.config/regatta` in the home folder); `$ATLAS_LAYER` overrides |
| `records` | the checkout whose `docs/` holds the map the charts section keeps (coding-scope S7) | atlas's `atlas/records` key, its first line a path; `$ATLAS_RECORDS` overrides; unset, the layer |
| `vault`, `vault-name` | the vault of records written in place (bulletin, memory, dreams, `log.md`) | atlas's `atlas/vault` key; `$ATLAS_VAULT` overrides; without an overlay, atlas's default |
| `logs` | the night's logs | `$WEEKLY_LOG_DIR`, else `Library/Logs/claude-weekly` in the home folder |
| `dream-reads` | the prefix of the dream's four report paths; `none` for a hand-typed section | `$WEEKLY_DREAM_READS`, exported by the runner with the night's start date |
| `projects` | the projects folder | the core's `regatta/projects`, else `projects` in the home folder |

Where the registry's role `night` has a line, its home runs the whole-night jobs and a standby keeps them loaded (the
core's README, "Roles"); `install.sh --schedule` loads on both. With no line, a config key of aurora's own decides
(listed in `config-keys`, so `regatta check` reports it): `aurora/host`, the one
host (its name as the core's `host_name()` prints it, case-blind) the whole-night jobs run on —
`weekly-run aurora`, `weekly-run sextant`, and sextant's own runner. Every other host skips with a
line, and `install.sh --schedule` refuses there; a host that gets the overlay later never runs
them by default (two hosts each writing the week's dream in place conflict on push). A scope's pass,
`weekly-run aurora --scope <scope>`, runs on that scope's yard (the registry's `yard`), else on
the night's host; a registry that does not read refuses it. Where an overlay is installed (the config
dir's `regatta/overlay` marker) and `aurora/host` is absent, the run refuses. `aurora/trim-repos`, optional: the repos the night's
`trim` section tunes, one absolute path a line, read as the core reads a key; absent, the core's own checkout; written empty, none; and only a repo holding
`trim/<vertical>.json` counts. `aurora/skip-hosts`, the old
deny-list (the hosts never to run on, one per line), is deprecated: read only while `aurora/host` is
absent, with a line saying so. The rule is the core's (`common.weekly_host`; `regatta weekly-host` in a
shell), so weekly-run, sextant's runner and both installers read it alike.

A scope whose registry entry says `"pass_road": "queue"` is off that rule: its pass starts under a claim on the week's entry
in wharf-runs' cycle store (`dispatch-queue cycles`) alone, so one host runs it, whichever it is. `weekly-run aurora --scope
<scope> --cycle <week> --claim <id>` is a claimer's start; `WEEKLY_ANY_HOST=1` by hand claims for itself, or stops where
another start holds the week; `WEEKLY_AGAIN=1` reopens an ended entry. That road needs `aurora/pass-slot`. Take the line out
and the scope is back on its yard.

A scope has one pass a week, on whichever host: before any session `weekly-run --scope` asks `scope-pass proof --cycle`,
which fetches and reads every host's records branches, and ends at a pass it finds; `WEEKLY_AGAIN=1` runs a second one on
purpose. `aurora/pass-slot`, optional (a weekday, a time and an IANA zone: `sat 07:00 Europe/Berlin`), names the week by
that zone's date on every host (the core's `pass_slot`). A slot that does not read refuses the pass; with no key the
tools name a pass by the host's own date, as before it, and say so. `evolve reconcile` does not read the slot yet: until it
does, it takes a Sunday pass named by the slot for one of the week before.

Optional, one word each: `aurora/scope-pass-harness` (`claude`, the default when absent, `agy` or `codex`) picks
what runs a scope's pass; for a vendor, `aurora/scope-pass-model`, `aurora/scope-pass-effort` and
`aurora/scope-pass-account` (the login, as `account pick --prefer`) shape its `harness run --mode pass`. A value
that does not read, or names another harness, refuses the pass in one line; `--dry-run` names all four.

The whole-night dry run names an absent `aurora/trim-repos`, an explicit empty key,
or a list with no vertical files. The latter two mean no framework-overhead refresh;
set the key to one absolute repository path per line on the configured night host.

## Peers

| Peer | Used for | Without it |
| --- | --- | --- |
| the core (`regatta`) | the CLI, `host_name()` | nothing runs: the run refuses in one line |
| atlas | the bulletin, `knowledge-commit`, `docs-index` (charts) | no bulletin lines (the log still says it); the quiet week's line and the dream's commit fail their step; charts is never due; a scope's pass reads each member's memory by its folder name, said on stderr |
| wharf | `tend`, `repos` (classify), `pr` (the charts PR), `branches.py` | that step fails with one line; the branches section gathers for itself |
| wharf-runs | `rc-hosts --launcher` (a stable launcher for `claude`) | `claude` runs directly |
| plumb | `knowledge-numbers`, `interruptions` (the dream's numbers); `trim` (the trim section) | the dream says the numbers are missing; trim is never due, and the dry run says why |
| lighthouse | `account pick --repo` (the login a scope's pass runs on, `weekly-run aurora --scope`; with `--room fable`, and `account allowed` on the scope's paths, for an open scope naming no login) | an open scope runs on the login it started on; a confidential one with a login does not run |
| sextant | `weekly-run sextant <cwd>` runs `/sextant` until the sextant module ships its own runner | — |

A peer is found through `regatta which <tool>` (the core's `common.tool()`): a module of the
same checkout, an installed plugin, else an overlay's old path.

## Install

`claude plugin install aurora@regatta` for the skills. For the night: `sh install.sh
--schedule` writes and loads `dev.regatta.aurora` (`AURORA_LABEL` overrides), nightly at 21:00,
running `bin/weekly-run aurora <vault>`; a night with nothing due ends before `claude` starts.
An install with an overlay of its own (the config dir's `regatta/overlay` marker) schedules the night
itself, so `--schedule` refuses there. On other harnesses the skills' text and `bin/` work; the
schedule is launchd's (macOS).

## Check

`bin/memory-diff` compares case-folded words without stemming, against every word the destination
file states (read as the memory is: its list markers and bookkeeping frontmatter cover nothing); dates, numbers (a time or a grouped number, `09:30`, `1,000`, as one word; a number with its
comparison, sign, currency, `%` or `+`), an option letter (`picked A`, `**D2:** A.`; missed where a bold label or dash comes before it and a word after, or where it opens a sentence with a word after it), negations and
exception words count. A memory's leading `**Why:**` and `**How to apply:**` labels do not; the text after them does. It joins hard wraps, keeps bullets whole and checks fenced examples too, and a fence's info string
of more than one word. In a leading YAML frontmatter block only the bookkeeping keys (`name`, `metadata` and the like) and their
indented lines are skipped; the description and any other key (a spaced, quoted or dotted one included,
compared whole), every column-0 line that is no key and every other continuation are compared, and a
`---` block not opening on a `key:` line is body text. Each sentence is cited at the line holding its first word.
Heading text is checked after stripping Markdown markers; unmatched headings stay as context in a trim.
Separators are ignored. A whole `See`, `Promoted to`, `Moved to`, `Now in`
or `Covered by` pointer to the supplied Markdown rule is exempt; any trailing explanation is checked.
Link-label content is compared too, apart from the generic labels `rule` and `rules`. Triple-backtick
inline spans keep their contents. `--destination PATH` gives the rule's logical identity when `RULE`
supplies proposed or approved text from scratch or a worktree; without it, `RULE` supplies both.
Two relative destination paths must match exactly; a relative pointer may match the suffix of an
absolute destination path.
This catches omitted detail, not changes of meaning using the same words: `on` for `off` (`on` and `in` are never compared), a
comparison before a word or split from its number by Markdown, and symbols or emoji alone are left to the reading. A spelled-out date and a number's separate unit are compared
word by word, so their pieces may stand apart in the rule; a wrapped number Markdown reads as a list marker is not compared. A trim keeps the unmatched
parts the owner did not approve retiring, their context and the project's `MEMORY.md` index line; the memo lists the comparison. A memory no
rule replaces has nothing to compare with: it is listed whole, and retires only on the owner's approval of that list.

`bash tests/check.sh` — tonight's plan, the refusals, the peers missing, the skills' commands
held to the allowlist, `--schedule` against a scratch launchd. Scratch paths only; no network,
no `claude`.

## Without GitHub

The charts pull request needs GitHub: weekly-run reads the pull request's URL from `pr ready`, which
names none without GitHub, so there the charts wait for a person; `repos --github` has nothing to check there. weekly-run proves a launch by files on
main, origin's or the local one.
