# Changelog — regatta (the core)

## Unreleased

- `gate.classify(..., registered_path=True)` on `plan.stall`'s Claude row routes by the single key from its own vet, bypassing bare-name expansion. Unknown, ambiguous or unregistered paths and missing login picks refuse before Claude starts; bound logins and successful default-directory picks keep their environments. Other sites and Jev retain their existing routing policy (jev-gates-split S20).
- `jev.ask`, `gate.classify` and `gate.vet` take `prior`, the name a source was sent under before its caller passed the path: judged beside the source on one registry read, guarded first, it can refuse and never admits or lends a key; one that names nothing is held. `("common-dir", …)` and `("session-cwd", …)` pairs, taken as `prior` alone, spell the two names callers used to fold themselves. A refusal's `GateError` (`JevError` from `ask`) now carries the judge's reason, torn flag and name in `refused`, None on any other failure, and one with a `prior` shows the label or `?`, never an absolute path (jev-gates-split S17; `tests/jev_refusal.py`).
- Repository Team resolution's subfolder compare keeps its boundary for a checkout at `/` (one read from another
  working folder is still not resolved as `/`); resolution ignores a folder `samefile` alone cannot encode
  (a key `realpath` refuses, or an entry that does not read, still holds every page), recognizes raw origin aliases
  and address spellings, takes a local origin by its last part alone, and holds a page when its origin cannot be
  read while treating an unset origin as absent (repo-sheep-team S1 follow-up).
- `jev key --check | --sync [--from FILE]`: read-only digest comparison and an idempotent atomic 0600 local copy, refusing a sync from an unattended caller (a marker, or neither `CLAUDE_CODE_SESSION_ATTENDED=1` nor a terminal), into a cloud drive or over a non-regular target, with status-only logs. Copy authentication failures and Drive errors name `jev key --sync`; empty copies are named without reading the fallback. Every key path is read, compared and replaced where the kernel finds it, through a symlink followed by `..` as well; an explicit `JEV_ENV_FILE` that names no file falls through to the copy; and a personal copy always blocks the partner fallback (jev-gates-split S9).
- `jev`: read the local non-Drive key copy (`regatta/jev.env`) ahead of a Drive-backed `regatta/.env` outside `claude-host`, keep `.env` first wherever it reads without Drive so rotated keys take effect, keep trying a Drive-backed `.env` while `jev.env` is absent, refuse symlinked or non-regular `jev.env`, and name `jev.env` on a 401/403 from the copy (jev-gates-split S8).
- `common.scope_sheep(path, reg=None, *, mode=None)` and `common.sheep_repo_problems(name, scope, reg)` (repo-sheep-team S1):
  resolve optional `sheep.repo_teams` per-repository Teams from exact registered/literal keys under `mode="document"` (returning
  `repo_team` provenance), withhold mapped checkouts from legacy callers, return the scope default under `mode="scope"`, fence
  scope-wide faults (malformed map or unknown `sheep` field) and wrong or misplaced entries meaning a checkout without changing `scope_sessions`,
  and emit fixed field diagnostics (`tests/sheep_repo_team.py`).
- coding-scope S9 (2026-12-30): dropped the two temporary S5 `root` rows for `comms/hooks/contacts_scope.py` and
  `sextant/bin/navigate` from `tests/overlay_refs.txt` along with their overlay-marker fallbacks.
- Worktree owner writes share a stable lock with checkpoint claims and interrupted merge cleanup.

- `regatta role desk --check` (`job_held`, issue-loop S43): narrows the `ops judge` match to plain `ops judge` so a
  loaded Mac reader job (`ops judge --read`) or other flagged `ops judge` invocation never satisfies the desk's
  `ops judge` job (`tests/check.sh`).
- The open-berth missing-registry fixture places its overlay marker after core import, so the case reaches
  its refusal check without demanding unrelated overlay keys.

- `common.AGENT_MARKS` and `agent_mark()` (2026-12-29): what an agent's shell carries, whichever agent, in one list; it was
  helm's `idea_capture.py`'s, and plumb's readers of a confidential scope now refuse on it too.
- `common.open_berths` (mirror-push-split S24, 2026-12-29): lists the sorted lower-cased known fleet hosts admitted by
  `scope_yard_allowed(scope, host, reg=..., require_known=True, nodes=snap)` for at least one non-confidential scope,
  using one registry read and one node snapshot, failing closed on a torn registry, a missing
  registry beside an overlay or an unreadable `repos` pattern, and giving its reason beside the hosts it can tell where
  node config does not read.

- `run_context`: a record holds `remote_only`, which a sandboxed vendor turn's launcher stamps and no later stamp takes
  back; the read gives `roots`, the folders such a call may read files under (vendor-github-parity-redo S6).
- suite-job-guard (2026-12-28): moved the launcher sentinel into one shared home in `tests/lib/suite.sh` (`launcher_sentinel_init`,
  `launcher_sentinel_report`, `launcher_sentinel_run`, `launcher_sentinel_wrap`) and wired every module's `tests/check.sh` (and
  `tests/classes.sh`), `.github/ci/share.sh`, and `modules/wharf-runs/bin/check` (including `--only <file>`) to run under it;
  `tests/check.sh` checks that every module's `tests/check.sh` uses the sentinel and verifies refusal without reaching the stand-in behind it.
- Known open sources pass a confidential scope whose member list is absent, null or empty; null is a valid empty
  list, with vendor and allowlist exceptions preserved (jev-gates-split S5 review).
- `common.shared_builders_refusal` (builders-by-scope, first slice, 2026-12-29): one placement rule for every builder on a
  confidential scope's work. `shared_builders: none`, and any value it does not know, refuses shared nodes; the scope's own
  yard and dedicated node stay open, and a missing key keeps the placement there was. Sharing counts another scope's local
  fallback and its unregistered glob members (`_glob_uncovered`, bounded, failing towards shared), and a peer inventory that
  does not read keeps this node's own evidence (`test_shared_builders.py`).
- Preserve resolved guarded paths when source naming fails, bound absolute-scope lookups outside the caller,
  and treat registry decoder recursion as unreadable while keeping vendor exemptions (jev-gates-split S5 review).
- Jev and the model gate share `jev.refusal()` over every source name and path, preserving guarded checks for
  every vendor and confidential checks outside Anthropic or a council allowlist. The CLI judges its state path
  through the same rule; both request logs keep `named()`'s label (jev-gates-split S5).
  A folder below what an absolute scope entry takes is held at any depth, a plain file's own name meets no glob, a cwd's
  confidential half is judged by its repo's name and never the folder's, as is its login route, a hook's `GIT_DIR` misleads no checkout read, and `..` out of a guarded folder leaves it.
- twin-green (2026-12-27): the existing off-allowlist note fails on public sources' missing module imports and literal
  file dependencies. Optional references carry a printed reason at the guarded use; unrelated held files remain notes.
  Skip decorators prove presence from their condition alone; function defaults execute before a skip, and a handler
  around a function's definition cannot excuse missing dependencies in its later body.
  It also reads a tool with no extension that a public shell file runs by a joined path (`"$B/tool"`, `"$M/../peer/bin/tool"`)
  or a Python one loads or reads (`HERE / "tool"`). Text that looks like a heredoc, inside quotes too, hides nothing after it, Python that
  does not parse is a finding, and the usual presence guards are read (`and`, `continue`, `[ -f x ] &&`, `elif`, `! [`).
  It reads what a file runs too: Python's `subprocess` and `os.exec` calls, a script after `sh`, `zsh` or `node`, by name or by path (`/usr/bin/python3`), one named by
  the script's own folder (`$(dirname "$0")/x.py`) or under a folder in an f-string, and the code of `python3 -c`.
  Each word of a command is judged alone, so a scratch argument hides no script; `os.path.join`, `joinpath`, `with_name`, `+`
  and `%` join as `/` does, `from pkg import sub` names the submodule, `shutil` copies count, and an `except` that ends the
  program with a failing code is no fallback. A shell skip (`[ -f x ] || exit 0`) proves what follows it. On the public
  tree the check prints that the audit was skipped, never an `ok`.
- `hooks/pass_slot.py`: one rule names a weekly pass's cycle from `aurora/pass-slot` (a weekday, a time and an IANA zone); a slot with
  no zone is refused (evolve-any-node S1, 2026-12-27).
- zero-limits-split S1 (2026-12-26): `regatta limit set run-cap <host>:0` is accepted, since dispatch now reads the 0 back as
  the host's pause (`tests/limit.sh`).
- names-open S19 (2026-12-27): replaced `common.repo_name_guard` with `common.repo_action_guard` for guarded
  operation refusals only (preserving full matcher, snapshot, alias and 28-layout address parity; old API removed
  without stub), deleted `_ov_guarded` and `branch_sans_host`, added `common.confidential_host` for D2-A host
  withholding, and updated override notices to always print the full repo slug and branch on first filing and retry
  while dropping the separate host on confidential, confidential-node or uncertain notices. Renamed
  `tests/repo_name_guard.py` to `tests/repo_action_guard.py`.

- `common.merge_theirs()`, `merge_theirs_why()` and `merge_theirs_slugs()` read `"merge": "theirs"` on a repo's `repos.json`
  entry: another team's repo, matched by GitHub slug in any case, with or without a `workflow`. No registry restricts
  nothing; one that does not parse gives a reason naming the file. `merge_pr()` and `merge_pr_waiting()` refuse such a repo
  before any call to GitHub, and `open_pr()` puts no `hold` label there (ev26-guest-merge, 2026-12-28).
- The GitHub call record holds up under threads and load: it never opens its database outside SQLite (which dropped
  another thread's lock), replaces a damaged one, waits for no disk sync and no program, lives in the user's cache folder
  (a file in the config dir fails a builder's check), loads once however many threads ask first, allows for a slow clock, and counts a GraphQL refusal at an exhausted limit as free. `regatta gh-calls` waits for
  a writer, says when it cannot read the record, and lists the earlier windows it keeps (gh-call-record, 2026-12-26).
- vendor-github-parity-redo S4 (2026-12-26): `common.repos_json()` and `read_registry()` use `os.lstat`
  (`_lstat_there`) so an unsearchable registry folder fails closed as unreadable rather than absent on Python 3.14
  (`issue [registry-shut-314]`). `common.gated_env()` is a child's environment with the gh gate and no-token this
  core's import dropped. `hooks/fence.py`: `clean_env()` drops git's `GIT_CONFIG_COUNT`, `KEY_<n>` and `VALUE_<n>`
  together (council's git refused a count without its keys), and the holders scan passes a `GH_TOKEN` that holds the
  no-token value and a `GIT_CONFIG_KEY_<n>` naming a credential helper, no other key. `hooks/path_classes.py` (`SH`, `JOIN`, `MODJOIN`), `tests/gate_sites.py` and
  `tests/token_children.py` include each module's `gate/` folder.

- vendor-github-parity-redo S5 (2026-12-26): `run_context.session()` names the process of the nearest session a caller is in, for the mark
  of wharf's `gh-owner`.
- GitHub call accounting keeps `build-review prepare` distinct and classifies exhausted-limit refusals from transient error messages, so a permission 403 consuming the final allowance is charged; error bodies stay off disk (gh-call-record review fixes, 2026-12-26).
- `common.api()` records redirect replies before urllib consumes them, with one observation for each terminal reply; GitHub call attribution keeps established `pr` verbs including `restack` (gh-call-record review fixes, 2026-12-26).
- `libexec/agy-rehearse` stops on a Ctrl-C, a TERM or a closed window that lands while Python finalises a command it ran (it went on
  to the end and could exit 0), and no longer stands still for good on one that lands as it starts to wait for a command.
- The run record holds `gh_reads`, a run that only reads GitHub; once true it stays true, and an older record reads as false.
- `common.api()` records GitHub reply counts by reset, resource, program and redacted route; `regatta gh-calls` reads the local 48-hour record, largest first, beside GitHub's last Used value (gh-call-record, 2026-12-26).
- vendor-github-parity-redo S12 (2026-12-26): the run record keeps the run's own repository and branch, each
  `[OWNER/NAME, branch]` pair a stamp gives (`own`), and `own_unknown`, which stays once a session's stamp gave none, its
  first came late (`late`) or a record older than the field stood. `run_context.start_own(folder)` reads the origin and the branch, two seconds each.
- The model table has a row `lighthouse.prune` (ops-prune S4): Sonnet, a classify row, off skips.
- `bin/jev`: `named(source)` maps a path, key or nothing to its registered keys, every name it carries and a non-path
  label via an innermost-`.git` walk, worktree verification, mount-safe `readlink` lookup and peer-path rules (jev-gates-split S4; `tests/jev_named.py`).
- `hooks/nolookup.py`: the old text walker (`_walk` and `_spelled`) is retired; `under()` and `fold()` are now wrappers
  of `walk()` (vendor-nas-write-guard-redo S5). Limit: a lighthouse or wharf from before S3 or S4 on this core judges a
  path it no longer looks up by its typed text, so it can lose a refusal it gave by following a local link into the
  root (a closed folder, a `.git`): update lighthouse and wharf with the core. One checkout holds no such pair.
- `secrets paste --hand NAME KEY [--host]` (secrets-paste-split S3): a session's half of a paste. It makes a quiet `hand` step
  that runs `secrets paste NAME KEY` in the owner's terminal, prints the line to hand and the `hand wait` to run in the
  background, and says what each exit asks of the session. It reads no value and opens no vault file. In a shared steps'
  folder the step runs the `secrets` beside `regatta/hand-tool`, the owner's own copy.
- `hand`: a step killed after an interrupt leaves the owner's terminal as it was before the step, bracketed paste off and
  nothing queued. One killed while `secrets paste` held its stops left the terminal with no echo and no Backspace.
- `hand`: a Ctrl-C that landed as the run asked whether the step had ended could leave the run waiting for good, with no end
  recorded, so the session's watch never woke. The owner's signals are held over that question. Ctrl-\ ends a run with its
  end recorded, as a closed window does, and a step no kill reaches is recorded as `not-killed` after 5 s. A Ctrl-C at
  `hand`'s own "run again?" is a no, recorded.
- `tests/agy_kit_test.py` starts no more cases at once than the container's CPU quota (`cgroup.pool_jobs`): a runner capped at 3
  processors saw its host's 28, and the kernel killed a case's process for memory. Its stand-in app says how the program ended.
- `own_word()`, `host_word()` and `commit_env()` answer where a confidential scope lists an absolute path through a
  symlink loop, which stopped them for every repo before Python 3.13: such an entry places no repo there. Every fence still
  judges the entry itself (`tests/host_word.py`). `repo_name_guard()` withholds a path through a loop on every Python, and
  so does wharf's `scopes`. An entry that cannot be judged (a folder this login may not search, a NUL) ends in
  `HostWordError`.
- `gate._finish_dir` (2026-12-29): the login walk, and where it says no login has room the walk under a landing's week
  bars, for a site that asks by that name; every other call on a gate keeps the usual ones (`tests/token_children.py`).
- `bin/agy-kit messages on|off` (agy-kit S8, 2026-12-25): a kit release may bring a Messages reader, off until a person turns it on. The kit builds and signs an app of
  its own for it on that Mac, the one thing given Full Disk Access; the launcher `imessage-rig` opens it and gets no text back. `agy-release --reader` makes
  such a release (`templates/agy/release-reader.txt`), and `agy-rehearse` turns the reader on in both homes. Built and tested with stand-ins on Linux; no Mac has built the app yet.
- `hooks/runner_claim.py`: the check that takes an idle self-hosted runner out of service and never one that holds a job,
  moved here from lighthouse's `burst` so that wharf's `ci-provider --runner fit` runs the same text.
- `libexec/agy-rehearse` (agy-kit S7, 2026-12-25): `regatta agy-rehearse RELEASE [NEXT] [--signer FILE]` installs a kit release and its
  upgrade in two empty homes that hold planted files, rolls back and removes, and fails on a planted file read or changed, a planted word in any
  output or written file, a step left `owed` that is no person's, a second run that writes, a rollback or a removal that leaves
  something behind, or two homes that end unlike. It refuses a disk that records no reads. Unsigned releases get a key made for the run;
  a signed one is judged as it lies, by the release key. `tests/agy-kit.sh` runs its cases.
- `common._on_github` gives the `git` and `ssh -G` it asks about an ssh alias no stdin, so neither can read what the caller
  was sent (vendor-github-parity-redo S11, 2026-12-25).
- `settings/models.json`: `lighthouse.judge.codex` and `lighthouse.judge.antigravity`, the two vendors `ops judge` has read a
  bug whose file changed since it was filed (issue-loop S28). `regatta role desk --check` knows its job.
- The suites of `jev`, `gate`, `cost` and `secrets` move in from the layer (`tests/<name>.sh`), each on a config dir of its
  own; `tests/check.sh` runs the four side by side (coding-scope S5).
- `common.repo_name_guard()` withholds every name while a guard list (`regatta/guarded`, the registry's `guarded`) holds
  an address no registry entry's `github` gives: an ssh alias, another host (spelt with its scheme or user), a port, an unregistered repo (names-open S14).
  Such a repo's name showed before. The predicate is the one a torn list gives, so a tool that asks it for leave
  (`github-repo`) refuses there too. A list of registry keys, or of folders above them, reads as before; a ghq layout's
  `github.com/<owner>/<name>` is listed by registering that key. `common.guard_kinds()` says what each line is.
- `common.api_page` reads one page of a repo's GET with its pagination link, which the kept answer holds too, repeated
  `Link` fields combined on a 200 and a 304 alike. It refuses redirects, so a transferred repository's data is never
  cached under its former name, and an optional deadline bounds each request after the cache lookups and across retries.
  An ordinary `common.api` GET still follows a redirect, but its answer is no longer kept.
- The model table gains navigate's four rows (`navigate.fast`, `.research`, `.notes`, `.brief`), each `skip` when off.
- `bin/agy-kit` and `libexec/agy-release` (agy-kit S6, 2026-12-24): the small Antigravity kit, installed on one person's Mac from
  a signed release. It verifies the whole release before writing, stages it, refuses one that does not start, switches by one link and keeps the one before
  for `rollback`; `--check` is offline and writes nothing; `remove` leaves what is the person's. It puts in atlas's linked notes
  and their two skills, one global rule, lighthouse's UI trial and the pinned Spacesheep command line, which it connects to
  Antigravity alone: that package's installer runs in a scratch home folder, and the kit takes only what it made there. The Messages reader stays `owed`. `tests/agy-kit.sh` has the cases.
- `common.scope_paths()`: a git that runs out of time or refuses the repo no longer takes a confidential scope's linked
  worktrees out of every fence built on it. They are then read from git's own records (`worktree_records()`), which adds
  no wait on a disk that answers and has no time bound of its own on a mount that does not. A worktree path holding a
  U+2028 is read whole; one holding a carriage return or a newline is still cut where git answers.
- `nolookup.land(path)`: where a path lands by the walk, and whether that lies under the NAS root. Past a link loop it is the
  text left, never `realpath`'s reading of it: up to Python 3.12 that could end at a link into the root, below which a
  caller's next lookup went (vendor-nas-write-guard-redo S3).
- `topic_join()`, `topic_opened()` and `issue_shared()` (issue-loop S36): a second writer joins a topic's open issue, its
  `topic-shared` label first and then its note. `topic_issue`'s `seen` also holds each issue's title and whether it is shared.
- `nolookup.walk(path)`, called by lighthouse's hooks and wharf's checkpoint (vendor-nas-write-guard-redo S2, S4): a realpath that stops at the NAS root. It
  gives the text a hook may look up (None where the path ends under the root, or where a lookup past a link loop would
  still meet it) and the text it is judged by, one spelling however the path reaches the root. Limits: the key (`lighthouse/nas`) names the mount or a folder above it; one naming a folder below the mount
  has its parent looked up by every hook that walks, and one whose parent is reached through the root itself has the
  root's own name, and what that way passes below it, looked up once a process.
- Past a link loop `nolookup.walk` also gives no text to look up where `realpath`'s answer, up to Python 3.12, is a link
  into the root, which a second lookup would follow (vendor-nas-write-guard-redo S4).
- `common.scope_paths()` reads a worktree path that is not UTF-8 as it stands (`surrogateescape`). It raised, so one such
  worktree in a confidential scope's repo stopped `scopes write` at every session start.
- `tests/classes.sh` holds a gated `libexec/<name>` tool to `autofinish_exclude` as it does a `bin/<name>` one
  (coding-scope S4: the overlay's installer).
- `login_road.picked(…, notes=False)` passes `account pick --no-notes`: a plan that may start nothing logs no pick.
- `common.role_host_heard(role, wait_s)`: `role_host` for a daily job. A missed run starts at a node's boot, where the role is
  closed until the registry's checkout has heard from origin: it fetches that checkout and asks again, for a bounded time.
- issue-loop S35: `note(…, once=True)` posts nothing where the writer's newest note says that state already, and only
  settles, and `save=` is handed what a run killed at that point would owe; `notes_count()` tells a
  writer, before it posts, whether this host's notes count at all; `note_gone()` tells an issue that is gone from a logbook
  the token lost; `filing_writer()` names a subject line's writer, or none where the config can name no login whose notes
  count; `line_writer()` takes a queue card's line that names none for the card's own.

- vendor-github-parity-redo S14 (dormant until the gh gate's fence, S11): the run record keeps whose repository each folder
  it names was in. `run_context.start_key(folder)` gives the top git names, only where that is also the nearest folder
  holding a `.git`; the folder itself where neither finds one; else none, a git past two seconds included. That git gets
  `PATH`, the login's home and the C locale alone. `stamp()` takes the registry's `key` of it, and a folder's first answer
  stands, none included, so nothing a run does to its disk moves it. `read()` returns `keys`, and `fence_all` where a
  folder has no key, a record written before the field among them. `tests/start_key.py` holds the design's layouts.
- vendor-github-parity-redo S9 (dormant until S4): new `hooks/run_context.py`, a session's run record.
  `stamp(pid, fields)` writes a 0600 record keyed on the process's pid and start in the login's
  `.local/state/regatta/run-context/`; `read()` gives the strictest of every record the reader's ancestors hold
  (`/proc` on Linux, one `/bin/ps -A` on macOS) once one is a session's, and with none unattended and every
  confidential scope fenced, as does a chain it cannot follow to the top; its folder never comes from the environment.
  A reused pid never matches, a live ancestor's torn or open file only narrows, only an explicit None stamps attended, a
  stamp never widens, gone processes' records are swept. `common` at import
  sets `GH_GATE_FIRST` and drops wharf's gh gate folder from PATH and a `GH_TOKEN` holding `GH_NO_TOKEN`, so a module
  tool's own gh stays the host's (R4). `tests/run_context.py` runs probe a2's texts on a stand-in session;
  `tests/gh_core.py` fails a module tool that starts gh without importing the core and is not named with why.
- landing-review-edges (2026-12-22): `tests/limit.sh` covers `limit get landing-reviewer --project` over a `*:` line, and the
  plain read and the `--project` one with `build-review` broken.

- `limit`: a trial read hands the key's reader the caller's own registry (`CLAUDE_REPOS_JSON`) beside its scratch config,
  so a reader that clears a scope's name (the tug's switches) judges it by the config dir in use. An `unset` of a tug switch logs no confidential scope's name, nor one the registry lacks: it
  is refused where no line stands under it, and logged by its marker's hex where one does. A set under the `*:off` brake
  says so. A set or unset of a tug switch leaves alone, and names (exit 3), a host whose live layer does not read as lines,
  since every scope is held off there. `get` says off for it. `get --project` of a confidential scope's name reads the
  line under its hex, and hands no peer the name where this host has a registry. A `--why` naming one is refused,
  and with a torn registry none is kept.
  `tests/limit.sh` has the cases.
- `common.mirror_transcripts(since, reg)`: the transcript mirror's files for a reader of whole transcripts, each with its
  host and its repo: an archived file's by its first cwd, a live one's by the folder's name after `-projects-` for a home `/Users/<anyone>`, `/home/<anyone>` or
  `/root` (a home anywhere else reaches no repo). A confidential scope's files are counted and never handed out, a
  link is never read through, an unreadable registry gives none; `crew-report` and `evolve conformance` read it
  (evolve-mirror-readers).

- `transcript.machine_start` reads the meta rotation's prompt (aurora's `evolve meta`) as a launcher's, so asks and
  week-digest never count it as the owner's.
- `limit`: a key marked `# builders: inherit` (headroom) names a builder row as differing only where it has a line of its
  own; one without reads its host's (memory-refusal-silent).
- `secrets paste NAME KEY [--host]` writes (secrets-paste-split S6). After the hidden read it shows the old and the new
  value's length and last four characters and asks `[y/N]`; on a yes it reads the file again, puts the value in place of
  KEY's old one, reads the file back and clears the clipboard (not over ssh). No other byte changes, no line is added and
  no file is made. Ctrl-C, Ctrl-Z, a hangup, TERM and QUIT wait until the write is read back. The exits: 0 written, 2
  refused, 3 the file changed while asking, 4 the write or its read-back failed (restore the file from Drive's history),
  5 `no-key`, 6 `by-hand`, 130 stopped before the write. `--dry-run` stays as the rehearsal and stops before the question.
- `secrets paste` drops what is queued on its terminal on every way out: a refusal of the caller (an agent's shell, an
  unattended run, no terminal) and a stop inside its own clean-up left a paste for the shell. A refused run started with
  `&` says its refusal and ends, where the flush had stopped it without a word. The echo stays off until the write and the
  clipboard's clear are done, so a value pasted again meanwhile never shows.
- `secrets paste` (secrets-paste-split S5) judges the vault file before the prompt. The file must hold one plain line for KEY,
  `KEY=` or `KEY=value` (`export ` may stand before it), and KEY as a word on no other line but a comment. No such line, or
  no file for this host, is refused `no-key` (exit 5); any other shape `by-hand` (exit 6), with the line's number and never
  its text. A file Drive has not fetched is `not-downloaded`, one that is not UTF-8 `unreadable`. The dry run's line gains
  the old value's length and last four characters, or "no value yet". A refusal of NAME, KEY or the file drops what was
  typed or pasted ahead of it, as one after the prompt does.
- `secrets check` prints a name only when `.env.example` holds it: the others are a count (`3 names not in .env.example`),
  since a line of a value over several lines reads as a name and is part of a secret. A per-host key with an empty line
  reads "empty on this host", and "not on this host" is left for one with no line. A vault file or a `.env.example` that is
  not UTF-8 is a finding in fixed words, no longer a traceback that quotes a byte of it and ends the run.
- `secrets paste` (secrets-paste-split S4): a line with no paste marker, typed or from a terminal that marks no paste, is asked
  for a second time and the two must match (`no-match`), so a piece of a paste begun before the prompt is not taken for
  the value. A one-line paste holding a Ctrl-D byte is refused for that byte (`control`), no longer as several lines. A
  value that starts with KEY and `=` is refused `key-in-value`, one with a character other than letters, digits and
  `_./:@%+,=-` `not-plain`, and `--host` with a NAME that already ends in this host `host-twice`.
- `secrets paste NAME KEY [--host] --dry-run` (secrets-paste-split S1): the owner's read of one vault value, in a
  terminal, at a prompt with the echo off. The terminal's own paste markers bound the read, so the lines of a paste do
  not stay queued for the owner's shell (the usage text names the cases where they can); a value of more than one
  line, 1,000 bytes or more, with whitespace, a quote, a backslash, a control character or one outside ASCII, or typed
  text beside the paste, is refused. It prints the length and the last
  four characters. An agent's shell, an unattended run and a run with no terminal
  are refused.

- Topic notes (issue-loop S34): one logbook issue several writers can hold. `topic_issue` finds a topic's open stall issue,
  `notes_of` reads each writer's newest note, `settle` judges close, reopen, stand or closed-under-me from them, and `note`
  (`note_owed` for one that stopped) posts and settles in one call. `subject_mark` and `subject_of` take `writer` and
  `state`; `unmark_subject` breaks a quoted settle marker too. Nothing calls `note` yet (S35). `owner_login` is the core's.
- scope-host-names (2026-12-23): `common.host_word(repo)` is this host as a branch, an attribution line or a pull
  request of an open repo may name it: a neutral stand-in (`node`, `host`, `node1` …, the first that names no
  confidential scope) where the host's name holds a confidential scope's, the host's own name otherwise and in a
  scope's own repo. `commit_identity(repo)` gives git the same stand-in where the name or address it would write
  names a scope, and `commit_env(repo)` the whole environment (or the one handed to it), without a stand-in the process
  has from a run begun in an open repo where REPO is a scope's own; there `commit_identity` gives git's own names, so a
  caller that only adds its settings puts that stand-in off too (where git has none there, the work is saved under it). All read the registry once and raise `HostWordError`
  when it does not read; `commit_names(repo, fallback)` gives a fixed name of the caller's then
  (`COMMIT_FALLBACKS`), after asking again for `wait` seconds where one is given; a process that wears such a name puts it
  off once the registry reads. `own_word(repo)` marks the stand-in
  as one host's (`node-x1a2b3c4d`), for a branch whose topic every host uses alike, and `standin_hosts(repo, word, hosts)` tells
  whose a stand-in may be (a builder's row under its own mark, its machine under the bare word), where `may_stand_in(repo, word)` says it is one. `regatta host-word [--own]
  [repo [host]]` prints the word and `regatta commit-identity [repo [fallback]]` the settings, for a shell caller. The core's
  check fails a module line that names a branch by `host_name()`.

- launched-by-export (2026-12-23): `common.session_launched_by` and `common.session_launch_env` spell and validate
  sessionpipe's launcher (`<harness>:<id>`, the harness a lowercase letter first and up to 40 characters), reset
  inherited lineage and caller ids, and omit subagent and self links.
  `common.session_launch_env_into` drops a launcher whose id would leave a confidential scope (`common.scope_crossing`). `gate.claude_env` uses them, so a gate row's
  `claude -p` names the session that asked, and drops the vendor builder marker after its caller is read.

- Four rows in `settings/models.json` for aurora's `evolve meta` (Evolve S13): `evolve.meta.fable`, `evolve.meta.codex`,
  `evolve.meta.gemini` and `evolve.challenger.codex`. `off` takes a designer out of the rotation.
- `transcript.machine_start` reads a sandbox remedy run's prompt (run-vendor's) as dispatch's too, so asks, week-digest
  and Evolve no longer count it as the owner's; the template check reads it (evolve-quiet-wakes).

- `limit`: `show_host` and `get`/`list` last-change lookup now read a renamed builder row's host keys, live reader
  probe and history under its own `wharf-runs/host` rather than its fleet ssh name, showing `(as <name>)` when they
  differ. `tests/limit.sh` has the case.
- checks-ci-only (2026-12-22): `regatta limit` no longer knows `wharf-runs/check-slots` (wharf-runs dropped it). A host that
  still holds the value lists and checks clean: `regatta check` notes the live file as read by nobody, `get` names no
  such limit.
- `hooks/fence.py`: python3 and git run inside the seatbelt on a Mac with a full Xcode selected. New `tools_env()`
  (in `arm_env()`) names CommandLineTools in `DEVELOPER_DIR` there, as Xcode's shims need its licence record in
  `/Library/Preferences`, which stays closed. No read opens; nothing changes with CommandLineTools selected or absent.
- idea-entry S2: added the `sparks.propose` generate row, with off falling back to filing without
  a proposal; protected the proposer and its loaded keel held-class floor on `autofinish_leaks`.
- One scope yard rule (`common.scope_yard_allowed`, documented in `README.md` under `## Scope yards`):
  any host that has access to a scope may be its yard, confidential or not, Mac or node. Replaces
  `scope_yard_hosts` and `berth_shared_nodes` (removed) and drops the open-scope node ban and the
  `fence: logins`-only restriction on `shared_yard` (positive evidence of a shared node in `berths`
  still required). `nodes_here` now also fills `scoped` and `held_peers` so a dedicated node folder
  without `ssh` is never counted as a shared node and remains isolated from every other scope; the
  repo `key` walk checks only confidential scopes so an open berthless umbrella (`repos: ["*"]`)
  never blocks a confidential scope's send to its own node while still refusing an unauthorized yard
  for a confidential repo. `regatta check`'s yard rows now judge through `scope_yard_allowed`. A builder row
  (`<host>-gpt`, `<host>-agy`) is never a yard; `scope_yard` and `scope_yards` strip the value; `refused_yards` and
  `yard_drives` tell a tick, `stalls` and `pr stuck` which named yard the rule refuses, a confidential scope's own node
  told by its name from any host. `regatta check` prints a note for an open berthless scope's shared node that no folder
  here gives, as it does for a confidential one's.

- `hooks/vendorbox.py`: new `exec_deny(argv, paths, platform=None)` wraps `argv` in macOS's `sandbox-exec` denying
  `process-exec` for each resolved absolute path (refusing relative paths, strings, non-Darwin platforms, empty lists
  and `/`, with unit and macOS seatbelt cases in `tests/vendorbox_cases.py`), keeping seatbelt profile composition
  inside `vendorbox.py` and `fence.py` (`tests/vendorbox_lint.py`).

- The gate's `claude -p` takes a login with room (evolve-gate-login). Where its environment names no login (no
  `CLAUDE_CONFIG_DIR`, no login token), `gate.claude_env(repo=…)` asks lighthouse's `account pick --cached --provider
  claude --repo <route>` and sets the picked dir (its `.oauth-token` too, as before). A classify call routes by its
  source: a registry key, an issue's `owner/name` (the key whose `github` it is, case aside; another owner's
  same-named repo is no route), a bare name (every key whose last part it is, a top-level key of that name included), the project's logbook (the framework's checkout) or a path; several routes count only where every pick
  agrees, the walk ending at the first that does not, all within one 15 s deadline, a wait on another thread's pick included (a pick that hung is cached as no answer). No route means no pick: an unrouted pick skips the tenants' rules. A pick that cannot answer keeps the
  environment's login, one answer serves a route for 5 minutes, and `GATE_ACCOUNT` names the tool (empty: no pick).
  `gate.claude_bin()` resolves the binary: `CLAUDE_BIN` (empty still runs nothing), PATH, then `~/.local/bin/claude`,
  so a launchd job's bare PATH finds it. Measured 2026-12-20 on the ops host: 59.0 % of `ops
  classify` calls in 7 days (1,680 of 2,848) failed on one login's weekly limit while another had room.

- review-quality S2 (2026-12-21): `agy_hook.py` (`--read-only`) and `fence.py` (`arm_home`/`record` `read_only=True`)
  deny native agy write tools (`WRITES`) and fail F5 if an undenied write step ran during a read-only `council read`.
- work-sizing S1: `size_split` now validates planning pairs, computes their ordering unit from the
  existing cap ratios, and emits versioned advisory bundle observations. Legacy scalar estimates
  retain unknown test counts; neither these observations nor the new dial grant a diff allowance.

- moved-trailer-scope (logbook issue [moved-trailer-scope]): `common.moved_scope` reads a commit's
  `Records-moved-from:` trailer for crew-report, the decisions corpus and keel. `Records-moved-from: <source>` moved
  in every file the commit adds; `Records-moved-from: <source> -- <path> … :!<path>` only those its literal paths
  cover (git's pathspec, `:!`/`:^` excludes), so a curated step's own new docs beside an import stay its own. A glob
  or other pathspec magic reads as no scope. The trailer is read in the trailer block alone (the message's last
  paragraph, beside `Co-Authored-By:` with no blank line between); a line elsewhere in the body is no move. An
  absolute path, a path out of the repo or an empty exclude does not read and covers every file the commit adds.

- `transcript.machine_start` recognises dispatch's merge-run frames for Claude and vendor builds, so
  `week-digest` and `asks` agree that these launcher prompts are machine content.
  Its template regression also runs against the allowlisted tree, using the public prompt helper without
  importing the launcher's private dependencies.

- `hooks/common.py`: `merge_pr_waiting`'s pending-check message (`_pending_check_message`) now checks `automerge.yml`'s
  run state at the PR's head instead of printing `"automerge (not armed) lands it when the check passes"` (pr-ready-empty-range,
  its second point): a queued or running workflow says it should arm or merge once the check passes and to run `pr merge`
  again if it does not; a run that concluded success reads the PR once more and says armed only where it now is; an
  unarmed conflicting PR says automerge will not land it; a draft/held PR, a failed/absent workflow run or a repo without
  `automerge.yml` says auto-merge is not armed without promising it will land. The automerge part never says "ended ",
  which `pr`'s deferred road reads as a required check's failure. `modules/wharf/tests/test_repos.sh` and `test_pr.sh`
  have the cases.

- `limit`: a host key's line on a builder row goes under the name the builder's readers take, its own
  `wharf-runs/host`, not the fleet's ssh name (limit-builder-host-name). While a row is renamed (builder-short-names)
  the two can differ, and `set`/`unset` (`--with-builders`, a builder row named by `--on`, a preset) wrote a line the
  builder never read, while the drift check compared the wrong line. Each builder row's `wharf-runs/host` is read
  first (in the drift check, in the same ssh as the key's layers); a differing name is said on stderr, and the trial,
  the read-back and the drift compare ask the reader under it. A line an older `limit` left under the fleet name is
  taken away in the same `set` or `unset`, said on stderr (a preset leaves it): left, it would become what the
  builder reads once the rename completes. tests/limit.sh has the case.
- `limit`: a change to a host's owner row no longer misses its builder rows silently (limit-builder-rows). After a
  `set` or `unset`, each builder row (`<host>-gpt`, `<host>-agy`, or a legacy `-codex`, `-antigravity` row the fleet has not moved yet: the core's builder row table, bar claude's reserved `-cc`)
  that reads another value for the same key and word is named on stderr with its value, its last change (when, by whom,
  old → new, why) and the command that aligns it, for a key its module's `limits` file marks `# builders: same` (one a
  builder user reads: the floors, headroom, the coin's odds, the build loop's words, the landing road, lighthouse's
  drain mode, which a fired word's steer reads, a number such as `build-review-rounds`' plain cap compared as a word is;
  helm's, plumb's and lighthouse's other keys and the per-row caps, `run-cap` and `own-cap`, go without); `--with-builders` writes the same change to those rows in the same
  call, each with the same `--why`, and says a builder row the registry knows with no road from here (exit 3). `get` and
  `list --on H` show H's builder rows beside it; one that cannot be read is a note on stderr, and the exit answers for
  the hosts named alone, so reef's and helm's `get --on <owner row>` still read 0. Why: the `wharf-runs/start-floor` of a host and its builder rows was set
  to force on 2026-11-14 and the owner row alone lifted on 2026-11-23, so that host's agy and Codex builders refused
  every build below force for 25 days. Cases: `tests/limit.sh`, "builder rows".
- `autofinish_leaks` includes `shipqueue.py` (beside `landed.py`, already listed), loaded through the vendor build's
  effective ship-tier reader, restoring the core and class coverage checks for principal draws.

- review-vendors (2026-12-18): `tests/limit.sh` covers `wharf-runs/landing-reviewer` (`claude` default, vendor name
  read-back, unknown reviewer refusal, unset).
- model-aliases: every Claude row of `settings/models.json` asks by its family's alias (`opus`, `sonnet`), so a new
  generation needs no edit. `hooks/common.py` gains `model_family()`, `same_family()` and `served_models()`, the one
  place an asked name meets a served id; the gate returns and logs `model_served`, the ids the call's own output names.
- `hooks/size_split.py`: shared code-vs-test path classifier (`tests/` dir component, basename `test_*`, or `_test.py`,
  `_test.sh`, `.test.js`, `.test.ts`; everything else code), `CODE_RATIO = 1.5`, `TEST_RATIO = 4`, `split_counts`, and
  numstat/cap scaling helpers used by `wharf`'s `review-gate` and `wharf-runs`' `autofinish` and `build-review`;
  registered in `.claude/workflow.json` (`autofinish_leaks`) and `.helloworld/allowlist.txt`, with unit cases in
  `tests/check.sh`.

- `bin/hand`: a step made where sessions run as another user than the owner's terminal is found (logbook issue
  [hand-other-user]). `regatta/hand-dir` names a shared folder (its group both users', 2770, files 0660); a step made there
  hands a line carrying `--in <folder>`, so the owner's run reads the session's folder whatever its own config says, and the
  session's watch wakes. Every step file opens without following a link and refuses a FIFO or a second name, so a name
  another group member planted cannot turn the owner's write elsewhere; a folder the key names that is not shared is
  refused, never made private; a step made in a folder the owner cannot enter says so; a watch another user runs reads
  as alive. `hand shared` says where steps go and prints the line that makes a shared folder. In a shared folder the line
  names the owner's own copy (`regatta/hand-tool`) and carries a 32-hex digest; the owner's run refuses a copy of `hand`
  another user owns, shows every field read from a step's files (the script's listing too) with its control characters as
  `?`, and records a script that does not read, so the watch wakes. A sticky folder, one under a parent others may write,
  one this user cannot use and a relative or unreadable key are refused. A `\r` in a script no longer breaks its digest
  (no newline translation). Cases: `tests/hand.py`, one user playing both; no run with two real users yet.
- `common.reads_lander_hold` and its two regexes share automerge's payload and live label-read checks
  between wharf's repository audit and repair command and wharf-runs' lander refusal.

- `bin/hand`: a step a session hands the owner, watched (the owner, 2026-12-18: "you know when it's pasted and when
  it's done … no extra words"). `hand new` stores the step's script (0700 folder, 0600 files under the log dir) and prints
  the one line to hand, the tool's path, the id and the script's digest; `hand ID SUM` is the owner's run in a terminal
  (an agent's, a vendor's, an unattended or a terminal-less caller refused, unrecorded; a script that no longer matches
  the digest refused), which shows the step, runs it with bash in the folder it was made in, its output on a pty of its
  own (a prompt with no newline shows, programs see a terminal), and records its start and its end (exit, seconds, the
  last 60 output lines per run, none with `--quiet`), a closed window recorded as `hangup`, a background child never
  holding the run open, a run with no end asking before another; `hand wait ID [--for start|end]` wakes the session on
  either, a run before the watch counting once; `hand status`, `hand list`. The reply that hands the line still ends on
  🛑: the watch spares the owner typing back, not the move. Cases: `tests/hand.py`.

- `hooks/fence.py`: a `pass` use in `CODEX_USE`/`CODEX_USES` (no approvals, no sandbox, hooks on and trusted; its
  `CODEX_FEATURES` column a copy of the build's) and in `AGY_USE` (`--dangerously-skip-permissions --print-timeout 0`),
  for harness's `--mode pass`: the session guards are its one wall (the owner, 2026-12-18: "don't handicap the vendors").

- `login_road.environment` sets `AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1` for Antigravity rows on the file road (Linux,
  secondary homes, Mac non-builder homes, and Mac builder homes that hold a sign-in file) so `agy` quota probes and
  token refreshes stay on file storage and never recreate the `gemini`/`antigravity` item in a Mac user's login
  keychain (issue [agy-probe-reshadows]); Mac builders whose native home has `builder-agy.keychain-db` and no sign-in
  file keep the builder keychain road, and `fence.env_holders` exempts `AGY_CLI_FORCE_FILE_TOKEN_STORAGE` alongside
  `FD_NAMES` so file-road `agy` runs never block concurrent macOS council arms.

- `scope_paths()` drops a repeated worktree by resolving each tree's real path once, not each earlier tree's again
  for every one: on a Mac with 527 worktrees of one repo the pairwise form made about 141,000 `realpath` calls (34 s at a
  load of 50). lighthouse's stdlib copy (`_trees`) had the same form; both keep the first spelling of a folder.

- The core owns builder row suffixes: `gpt` (Codex), `agy` (Antigravity) and reserved `cc` (Claude Code). Row readers and delivery exclusions also accept legacy `codex` and `antigravity` suffixes. The table is `login_road`'s, which imports no config; `common` re-exports it.

- Required checks with no run or status stay pending as unreported. The merge wait names check-linux's
  GitHub Actions road and asks for full CI (`--ci --ci-full`), explaining a held PR's skip without promising automerge.

- early-redesign S4: `gate` validates and resolves cross-vendor role shapes, disabled providers and named build arms, using the existing module-table, override, show and set roads. Ordinary site rows keep their semantics.

- `common.builder_tenancy_refusal` puts one shared tenancy rule in the core for `builder-host` and `account-tokens`:
  confined-only tenant entries count as members on every host except a node's routing-only `agy-routing`,
  owner-tenant confinement resolves against `open_scope_repos` (including the vault repo), and `confine` keeps its
  role as first-form confinement.

- machine-voice: `common.api` sends a POST that speaks on GitHub (a new issue, an issue or pull-request comment, a
  review, a review comment) as the registry's `machine_account` where this host holds its login (git's credential
  file, else `gh auth token --user`) and the machine may push to the repo (read once per repo; without push GitHub
  drops a new issue's labels), so a note or logbook comment sent through `common.api` reads as the machine's, not
  the owner's. Tools that post through the gh CLI (helloworld's `logbook_issue`, whatsapp-rig, discord-rig) are
  unchanged. A token the caller chose, a `GH_TOKEN` or `GITHUB_TOKEN` in the environment, and every other request (a merge, a
  pull request opened, an edit, a read) keep theirs; a POST the machine is refused or rate-limited (401, 403, 404, 429) goes out once more
  as before. Off: no `machine_account` in the registry, or no login of it on the host.

- `fence.py`'s `security` calls share one floor, `SECURITY_S` (20 s, as before), which a suite's stand-in raises:
  a loaded CI runner stalled one stand-in start past 20 s and an agy narrow round read it as a keychain that hung.

- issue-loop S24: `settings/models.json` adds the `todo.same` classify row (Sonnet 5.5, `when_off: skip`) for wharf's
  `todo-md file`, and the gate's Claude adapter honours `attempts` (one, for a caller whose whole wait is bounded).

- The suites' shared `check` fails a call with no description, and `has` one with no description or an empty
  needle (issue [keel-check-empty-ok]): a case whose arguments broke (bash 3.2 brace-expanding a `{a, b}` inside
  `"$(…)"`, the Python behind it then failing) printed a bare `ok`, so a suite passed with a case that never ran,
  and an empty needle matches any file. Also a call with other than three arguments, since a two-word expansion
  shifts them. The rule is one function, `broke`, whose FAIL line names the rule that broke. Every suite's own
  `check`, `has`, `hasnt` and `lacks` (148 copies kept for their own output, atlas's `assert_has` among them)
  starts with it and counts the failure its own way. 15 suites that never loaded the library now do, at their
  top; the core's check lints every copy, and a suite calling `broke` unloaded, where it would be a "command not
  found" that fails nothing (`tests/suite_helpers.py`, issue [suite-local-helpers]).

- pr-desk S1: `settings/models.json` adds the `lighthouse.pr-triage` generate row (Opus 5.5 `high`, `when_off: skip`)
  for lighthouse's `ops prs` read-only pull-request round.

- names-open S1: added `common.repo_name_guard(parsed=None, path=None)` — a fresh, single-snapshot
  naming-policy predicate (`withhold(*names) -> bool`, with `.unreadable`) separating repo-name permission from
  content fencing. Checks config `regatta/guarded`, registry `guarded`, `transcripts`, whole group/child keys,
  symlinks and known `repos.json` GitHub slug aliases, without withholding confidential scope membership or scope
  labels (D1-A); fails closed on unreadable, torn, malformed, dangling or required-missing (explicit `path`,
  configured `CLAUDE_REPOS_JSON`, or post-import overlay `regatta/guarded` / `wharf/repos.json`) guard policies. Updated `gather_fence`'s docstring (verdicts unchanged) and `_ov_guarded` so override notices
  name non-guarded confidential repos and branches while keeping guard-listed repos and unreadable/incompatible
  peers anonymous. Kept `scope_marker()` as the `confidential:<8 hex>` wire/protocol token for queue stores,
  `.review` origins and host-fence rows. A one-segment guard on a repo's GitHub name withholds its registered local
  key too, and a symlink loop in a guarded entry, a key or a name reads withheld, never a crash. Added isolated core
  cases in `tests/repo_name_guard.py`. A `(None, False)` snapshot fails closed whenever a registry path is named,
  never on a second look at the disk, and a parsed snapshot in hand is judged without reading the config dir. Added
  `branch_sans_host()`: an override notice for a confidential scope's repo writes its branch as `claude/…/<rest>`,
  since a scope's own node may have run it and node host names stay withheld (R2); its `Seen by` line names no host
  either. A guarded clone below another repo's worktree, and a guarded path ending in `github.com/<owner>/<name>`, are
  withheld; a `github.com/…` text with no scheme is judged as an address and as a folder under the projects folder.

- `transcript`: `LAUNCHED` names the launchers whose whole session nobody sits at (plumb's crew-report and the daily
  report's attention part read it), and `machine_start` answers `probe` for a start's one-word probe, whatever the word and its first letter's case
  (it answered `dispatch`, for the lower-case `ok` alone).
- ci-solid S7: suite worker counts respect CPU affinity as well as cgroup quotas, including Incus CPU pinning.

- The overlay-reference inventory includes shakedown's synthetic guest marker and its required config keys.

- queue-no-eat S14: `vendorbox`'s clone box counts hard links by inode, so two names of one file inside the clone (a
  resolver's own `ln`) no longer refuse the next box over it, while a link out still does; a clone folder the walk
  cannot list is refused (`Refused`, not a raw PermissionError). The writes wall opens the devices fence.py's seatbelt
  does (`/dev/fd`, the random devices, a pty; `/dev/shm` on Linux), so a turn or check writing `>/dev/stderr` behind
  it no longer fails. Its first caller is wharf-runs' merge judge (`bin/remedy.py`).

- queue-no-eat S11: `vendorbox` learns the tree kind `clone` and the wall `writes`, always together: the turn and its
  children write in the clone and the turn's temp folder only (Landlock on Linux, the seatbelt on macOS), and a host
  that cannot raise the wall starts nothing. It bounds writes, not reads or the network, and on Linux not a file's mode, owner, times or xattrs (Landlock
  handles none of them; macOS's seatbelt does); a clone holding a file with a
  second hard link is refused. On macOS it allows `/dev/fd/N`, so `> /dev/stderr` works inside it. No tool uses it yet.

- The login table shares token-host exclusion validation and node identity matching between
  delivery and diagnostics, distinguishing absent identity configuration from unreadable state.

- agents-md-cap: the core's check caps AGENTS.md at 20,000 bytes (it loads into every session; skipped where
  there is none, the public twin), and `classes.sh` reads the gated `bin/` tools from `docs/contract/autofinish.md`'s
  "The gated tools" section, failing when the doc, the section or its `bin/` names are missing, instead of AGENTS.md's
  autofinish bullet.

- Core finder fixtures resolve their temporary root, keeping sibling checkout expectations consistent
  when the temp directory is reached through a symlink; a linked-root regression covers every platform.

- agy-two-logins S2: `login_road.builder_home`, the home a vendor builder takes an owner's row in (native for the
  owner's native row, else `.regatta-logins/<label>/<dir>`), one rule for account-tokens' delivery and builder-host's
  report.

- Path classification follows `spec_from_file_location` with computed paths, tracing literal Python filenames
  through local assignments. The NAS predicate is explicitly on the leak review list; classification cases prove
  that its dynamic import remains detectable even without explicit coverage.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs. Compatibility cases run beside the finder parity check.

- The core's confinement cases keep JSON arguments outside a nested quoted command substitution, so Bash 3.2
  runs every case and compares its answer instead of reporting success after JSON parsing errors.

- gh-etag: `common.api` makes a GET of an open registry repo conditional on its last 200's ETag, kept per user in
  the user's cache folder (Library/Caches in the home folder on a Mac, `$XDG_CACHE_HOME`, else .cache in the home
  folder, elsewhere; `regatta/gh-etag`, the folder 0700) and keyed by path and the token's hash. GitHub's 304 costs
  nothing of the 5,000-an-hour REST limit, so the sweeps', claims' and `pr stuck`'s re-reads of unchanged PRs,
  branches and check runs stop spending the shared machine login's hour; a 304 reads as 200 with the kept body. A
  confidential scope's repo, or any when the registry is torn, is never cached. Off: the config key `regatta/gh-etag`
  reading `off`, or `REGATTA_GH_ETAG=0`.

- `node_tenancy_pending` shares the node-up suspension verdict between account policy and queue claims. A marker
  survives configuration relinking the account walk; a pending record also suspends a saved walk on its own,
  for the queue and the finish road (which pass no registry) as for account.

- `hooks/path_classes.py` (coding-scope S1): added `modules/atlas/bin/layer-check` to `JUDGES` so `classes.sh` and
  `review-gate`'s small lane keep the knowledge layer's closed-set gate on `autofinish_exclude`.
- coding-scope S2: `common.launcher_bin()` reads `wharf-runs/launcher-bin` (else the overlay's `bin/`), and
  `common.launcher_repo()` parses the launcher repo's folder name from wharf-runs' `claude-host.c` (`projects/<name>/bin`
  in C string literals only), never from `launcher-bin` or the overlay marker. `libexec/limit` reads a row's overlay
  history across its current holder and `PAST_HOLDERS` (`values` and `bootstrap.sh`) so moving rows out of `bootstrap.sh`
  does not date every row anew. `tests/overlay_refs.py` reads `wharf-runs/launcher-bin` (parent folder name) before
  falling back to `regatta/overlay` when given no `--name` or `--marker`, `tests/own_config.py` skips its sibling
  read-only linter `overlay_refs.py`, and `tests/overlay_refs.txt` drops the removed `overlay_root` references.

- park-wake-review: the spawn gate reads a `.review`'s `restamps` (`pickup restamp`'s judgement of text appended to a
  seed's brief since its review), each held to the review's own clean rule, the last vouching for the brief's hash;
  `review_override_keys` names every owner's override a review rests on, a restamp's too, at the gate and in the
  daily read. The sha256 refusal names the restamp road.

- code-quality S6: added shared suite library `tests/lib/suite.sh` (`check`, `has`, `rm_own`, `sedi`, `dateat`) and canonical core-finder template `templates/find_core.py` (with `--suite-lib` for isolated plugin copies and a parity case in `tests/check.sh`); migrated identical core suites and documented `gate_sites.sh`'s `check()` variant.
- Limit-reader cases cover `wharf-runs/builder-odds-principal-worker` (`principal-worker` 1:1 `opus-xhigh` and
  `neon-xhigh` defaults).

- `hooks/limit_presets.py`: `overhead()` now places `wharf-runs/landing-audit` before `wharf-runs/landing-road` so a
  partial preset write never turns the yard road on ahead of its audit share, keeping `wharf/review-tiers` as the last
  recipe entry (logbook #1019).

- `hooks/fence.py`: an agy subagent step whose last update is ERROR naming no subagent ran nothing and passes F5; one
  that ran, was cut ACTIVE, or whose info does not read still fails the arm.

- `hooks/common.py` (`ci-solid` S13 / `ci-linux-scope` S5): added `CI_ASKED` (`ci-asked`) label definition beside `HOLD`
  for the asked CI road on held pull requests.

- `tests/limit.sh` covers `wharf-runs/reserve-ttl` (queue-no-eat S5: 1–240 min bounds, default 30).
- `login_road.write` sets the sign-in to 0600 and each home folder it makes to 0700 whatever the umask.

- one-sandbox S9: `tests/vendorbox_lint.py`, wired into `tests/check.sh` and allowlisted, fails any Seatbelt profile,
  proxy, or vendor CLI turn composed outside `hooks/vendorbox.py` and `hooks/fence.py` (`renderrelay.py` keeps
  `fence.profile`), checks callers keep routing through `vendorbox` (their code, never their comments), and keeps CLI
  argv/stream parsing in the adapters. It reads an argv through a variable, `args=`, an import alias or a module's own
  wrapper, and reports a code file it cannot decode or parse; its header names what it exempts by name and what it
  does not read.
  Updated `README.md`, `AGENTS.md` (explicit `wharf-runs/bin/` entries in `.claude/workflow.json`) and isolation docs
  with each arm's S1 seatbelt verdict.

- `open_scope_repos(reg, host)`: the repos a builder host takes, every open scope's repo bar one a confidential scope
  takes, one the guarded list names (`guarded=`, default this process's), one with no GitHub remote and one the repo's
  own lists leave the host out of (builder-open-repos). `confidential_takes(reg, key, projects_dir)`: a confidential
  scope takes KEY, its absolute entries read against the owner's projects folder, one outside it taking each key a tail
  with literal text matches (`client-*`). `antigravity_confinement(accounts, tenants)` and `confinement_holds(key,
  entries)`: the entries the owner's routing confinement narrows an Antigravity builder to (None for none; fails
  closed), as builder-host's set and berth's builder rows read it.

- `login_road.shadow_refusal` takes the probed home: an item in the caller's own builder-agy keychain stands for
  the native home's sign-in (a Mac builder's keychain road) and still refuses for any other home.

- Clarify that `login_road.picked` keeps the native home when no enabled Codex or Antigravity row exists.
  The Drive audit also covers account-tokens' expected-email lookup and its bounded reader under claude-host.

- The leak gate's dependency list includes Helm's stuck-ship escalation library.

- one-sandbox S7: one Codex table in `hooks/fence.py`. `CODEX_FEATURES` gives each feature a verdict per use (build,
  arm, vendor), `in_app_browser` judged once for all three, and `CODEX_USE` each use's wall, flags and closed folders;
  `codex_off`, `codex_flags(use)` and `codex_closed(use)` read a column (`codex_flags()` stays the arm's, `CODEX_NEVER`
  the vendor column's flags). `AGY_USE` does the same for agy's build, harness and arm. Every flag set is unchanged.

- `regatta check` reads the queue's audit (queue-no-eat S6): a verdict with findings is a finding; legacy findings,
  none yet, an old one (its findings too), a store unread or one read from this host's last fetch a note, and "no job
  eaten" only where a store read fresh and none was missed.
- Login-road exposes opaque identity references for shared builder routing; the selected-secret expression
  keeps the public credential scan clear.

- `login_road.py` is the common vendor login table and private-file delivery seam. Fence homes accept an explicit
  picked source home for Codex and Antigravity; a selected agy file is copied without a shadowing keychain item,
  kept read-only and withdrawn through the existing credential lifecycle. `signin_why` takes the picked home, so a
  preflight reads the sign-in the run will copy.

- fence: `leave_where` names the file and line each credential shape sits on (never the value), and `signin_why`
  reads a CLI's sign-in for the council's preflight: agy's keychain item by its length alone, Codex's auth.json, the
  Claude login and its expiry (council-hardstop).

- Limit-reader cases cover eleven builder weights, named Neon xhigh and the 2026-12-05 size defaults.

- `hooks/cgroup.py` (`ci-solid` S2, R16): `cgroup_quota`, `cgroup_cpus` and `pool_jobs` read cgroup v2 `cpu.max`
  (walking the active `/proc/self/cgroup` ancestor chain when no override directory is named) and bound a suite's
  default worker pool to `min(default, ceil(quota))`, at least 1, covered in `tests/check.sh`. A path holding `..` (the
  process outside the namespace's cgroup root) reads no quota, so the default stands.
- `tests/jobs_refusal.py` (`ci-solid` S2's fix round): the core's suite runs helm's and keel's check.sh with a worker count
  of 00, 01 and twenty digits, each bounded from outside, and expects the refusal before any part runs.

- one-sandbox S6's round 1: a vendor start whose rows stall or will not compose falls back or refuses; `wrap()`
  refuses after any refusal and wants the probed rows whole; `codex_policy` refuses every sandbox and profile override.
- `spawn_gate`'s final refusals past the split check carry `caller`, the first caller's folder inside a confidential
  scope, as a start does: dispatch names it to a direct caller from the gate's one registry read (overhead-roi's
  landings, 2026-12-03).

- one-sandbox S6: the start probe also makes a later arm's box beside the arm's dir, after the rows compile, and
  reads its own box. No Codex row closes a box made after the arm starts (p10, on the PR check's Mac), so the
  vendor start fails closed to the seatbelt, or refuses a candidate; the Course doc's D3 kept that (A).

- one-sandbox S6 review: the shared start probe creates a readable sibling after vendor rows are compiled.
  A vendor wall that can read it falls back only to a freshly probed seatbelt; candidate turns refuse instead.
  The upstream-door check now snapshots after outside controls, immediately before the sandboxed request.
  Wall overrides require the live monthly run's matching source, arm, prompt, id and wall.

- one-sandbox S6 review: startup verifies a refused CONNECT (curl exit 56 and `http_connect` 403) before
  authentication, preserving F7's closed research door until withdrawal. The monthly turn checks public web
  access afterward. Vendor closures now cover every directory in the shared probe's `VAR_DB_PROBED`.

- A scope's pass has one road (evolve-any-node S3): the registry's `pass_road: queue` takes it off the yard rule, and only a
  start with a claim on the week's entry runs it. `common.pass_road` reads the line, `weekly_host(…, claimed=True)` answers
  for a claimed start, and `regatta check` gives each such scope a row: a word that is no road, a missing or unread
  `aurora/pass-slot`, or a name the cycle store takes no job for is a fault. With no line nothing changes.
- one-sandbox S6: the vendor box composes a Codex arm's vendor wall from the builders' rows and the start probe's
  closures, pins approval policy never, and probes through `codex sandbox` as the arm user. Both walls keep the
  proxy and login withdrawal; a failed vendor or upstream-door probe can fall back to a freshly probed seatbelt.
  Verdict reading and wall keys are shared with council; missing probe results refuse the start.
- `tests/fence.sh` refuses a failed temp-directory creation before resolving or removing that path.

- `settings/models.json` gains the sites `todo.kind` and `todo.class` (wharf's `todo-md manifest`, the issue loop's
  S15).

- A confidential scope fenced by its logins may name as its yard a shared node its `berths` name
  (`berth_shared_nodes`, logins-fenced-yard): `scope_yard_hosts` and `regatta check`'s yard rows admit it,
  and `nodes_here(…, shared=set())` fills the peers told as a shared node this host reaches (a node folder with no
  `scope` and an `ssh`, the shared node a Mac drives with its guest's alias in `wharf-runs/node/agent-ssh`, never
  `node/ssh`, the Incus host's; this host with an empty payload scope), and that no other road tells otherwise; never
  an open scope's node, a held folder's, one an older render tells by its clones, or another scope's. The guest key
  is read only for a caller asking for `shared`. `shared_yard(name, sc, peers, shared)` serves a reader that fences
  every confidential `-agent` yard: such a yard is no scope's node only where this host tells it as a shared node the
  berths name (positive evidence; one it cannot tell stays fenced). `scope_yard_hosts(…, shared_out=[])` names those
  shared nodes apart from the scope's own, whose held folder keeps its reason.
- one-sandbox S5: `hooks/fence.py` adds `render_dir()`, `stage_render()`, and `unstage_render()` to stage
  `renderrelay.py` and `fence.py` read-only beside an arm dir for the arm's own macOS user (`unstage_render` cleans
  writable subfolders as that user via `_rmtree_ro`; `drop_box()` and `unstage_install()` share `_rmtree_ro`).
  `hooks/vendorbox.py` refuses a render relay on the runner's road, strips inherited `RELAY_KEYS` in `turn_env()` and
  `Box.command()` when no relay runs, integrates `ArmBroker` into `Box.seatbelt()`
  (staging `box/.relay` before `share_box`, `profile`, and `probe`, entering only once the probe holds, and merging
  `broker.env()` into `arm_env`, exposing `Box.relay_env`), and adds `relay=` on `Box.command()` for Orca terminal brokers running in
  their own session.

- The core's quality check forwards captured `WAIVER shellcheck` lines on success and failure, keeping
  memory fallbacks and their affected files visible in Linux CI. Regression coverage runs its actual reporting
  statements against quality exits 0, 1 and 2.

- The fence environment fixture sets and checks its allowed `LC_ALL`, so a caller's locale
  cannot change the expected environment key list.

- A token login's children get its token (token-children): `common.token_login_env(env)` gives a child `claude` the
  `CLAUDE_CODE_OAUTH_TOKEN` of a `claude setup-token` login, read from `<home>/.oauth-token` by `common.oauth_token_state`
  (the core's reader; launchers reading `token_file` from `account pick --json` keep their own), when the env holds no
  login credential and its `CLAUDE_CONFIG_DIR` is a token row's home in
  lighthouse's accounts.json (an OAuth home with a stray file gets nothing). A run's children never inherit the token
  (CLI 2.1.332). The gate's Claude classifier takes it, `gate.claude_env()` is the env for a script's own `claude -p` on a
  gate row, and the fence's Claude arm (the council's) hands a token home's token on its pipe. `tests/token_children.py`:
  a stub Messages API sees the token from a child started with `CLAUDE_CONFIG_DIR` alone, the real CLI too where one is
  installed, and an AST walk fails a module's `claude -p` on a gate row's flags that skips `claude_env()`. A module on
  an older core (installed plugins are unpinned) keeps its old environment where the gate has no `claude_env`, and
  lighthouse's account its own reader where the core has no `oauth_token_state`; the suite walks every such call for
  its `hasattr` and holds account's reader to the core's.
- `common.repo_clones_on` is the clone rule (an explicit `hosts` list as written, else `repo_host_policy`; a repo no scope
  takes clones nowhere) and `common.configured_hosts` the host names this host's config gives; `regatta check`'s berth
  check knows a host by them too, so a registry that drops the open repos' `hosts` names no false berth fault
  (scope-hosts-readers).
- `tests/limit.sh`: trial-read, live-layer, unreadable-base, unset and refusal cases for `wharf/bug-file-max` (the issue
  loop's S4).

- `hooks/fence.py`: a `chmod +a` refusal names chmod's reason ahead of the path (`_acl_reason`), where a 200-character
  cut of a long box path had dropped it, and `_acl` runs a failed batch once more, said on stderr, before the
  FenceError refuses the arm (a council's codex arm, 2026-11-30, refused once and passed on the next run).
- `in_place_ignored` judges a .gitignore with a negation rule against main's tree (evolve-in-place-followups): an entry counts as ignored when every probe and every file main tracks under it is ignored, as `pr`'s base_ignores judges it; a reader's `tree(entry)` lists those files (contents_reader through one recursive trees read, None on a truncated one), and a negation with no tree, or a tree that does not read, still ignores none. A knowledge home beside `!.env.example` (220labs) had read as writing main in place, so `repos --github --apply` left its main unprotected.
- `common.repo_host_policy` shares scope inheritance for berths and clones: missing lists inherit,
  explicit lists narrow (`berths: []` admits nobody), and a confidential scope never inherits the fleet:
  without berths it stays on the judging host alone and clones nothing by inheritance, an open umbrella's
  berths included.
- `account_rows` and `account_home` accept a checked Orca snapshot, allowing connector_guard
  to preserve identity-read errors and use the same data for row order and home lookup.
  Other callers retain the default file readers.
- one-sandbox S4: council's arms enter `hooks/vendorbox.py`. A Spec's copy tree (the caller's git-made copy), seatbelt,
  proxy and withdrawn login are built (`NOT_BUILT` is empty), a Claude or agy arm off the seatbelt is refused, and any arm's copy needs the proxy and a withdrawn login (R4); `Box.seatbelt()` raises an arm's wall in council's old order (the box shared
  to the arm's user and the CLI staged, the proxy, the profile, the start probe failing closed, the arm's environment),
  `Box.wrap()` puts the CLI's argv under it and `Box.net()` reads the proxy's decisions; `vendorbox.listing()` is an
  arm's no-model CLI start. `hooks/fence.py`: the start probe gains an exec case, a script outside the reads refused at
  exec (its interpreter `/bin/echo`, so only the exec rule refuses it), walled on the user road; `mcp_servers()` reads
  `claude mcp list`'s text apart from starting it.
- `SESSION_VERBS` gains `fix`: a bug's run, whose brief carries an `Issue:` line, is named `fix-<topic>` by dispatch
  (the issue loop's S6; its topic `bl-bug-<n>-<slug>`).
- `common.job_not_started(job, annotations=(), queue_bound=None, now=None)` (hosted-ci-never-blocks): why an Actions job never got a
  runner, from the jobs API's object and its check run's annotations (`NOT_STARTED_RE`: GitHub's billing-stop words), or
  "" when it ran or may yet; its queue bound applies only where every label names a GitHub-hosted image
  (`HOSTED_LABEL_RE`, ci-provider's HOSTED_IMAGE). check_ci and `pr merge` both judge by it.
- `merge_pr_waiting(…, before_put=None)` (hosted-ci-never-blocks): a callable run once the wait ends, just before the
  PUT; a line it returns refuses the merge with that line (`pr merge`'s local road re-reads the check runs its posted
  pass stands in for, which the wait cannot watch).
- overhead-roi S8: the overhead presets write seven keys, the audit share `wharf-runs/landing-audit` added (lean and
  standard 20, thorough 100). limit.sh: a real lean preset now passes every reader's trial (landing-road reads bands),
  writes a row a key it changed under the one why, keeps every key on a second run, and is unset again.
- `common.load_source(name, path)` (code-quality S4): the one loader of a peer's file, doing what a `SourceFileLoader`'s load_module() did, which Python 3.15 removed (the same sys.modules entry, a reload into the same object re-bound to its path, no entry left by a failed first load). A file that runs without the core keeps a `_load_source` copy, held to its body by the new `tests/load_source.py`, which also probes it against load_module where the interpreter still has it and fails any code outside the suites that calls load_module. `bin/gate` loads jev through its copy, `vendorbox` the fence, `fence` agy's hook through the core; `path_classes` reads `load_source(` as it read `SourceFileLoader(` (the judge and leak walks unchanged). A module calling it needs a core at this version or later; review-gate, council and sparks, which load the gate at import, fall back to the loader's own steps on an older core (`_core_load`), and `tests/gate_sites.py` reads that spelling too.
- `hooks/nolookup.py`: the NAS root, the config dir's `lighthouse/nas` (a file's first line or a link's target,
  never followed), whose paths lighthouse's secrets_guard and wharf's checkpoint judge by their text and never look
  up. A path counts whether it lies there as typed, once `..` is folded, or only on the way through, as realpath
  would walk it; `fold()` gives the text a hook may look up for one that only passes through: each passage through
  the root cut out and the parts outside kept as typed, so a `..` after a link still follows the link; with the
  resolver the hooks pass (realpath), a `..` after a link before the root is resolved first, so a path whose text
  only seems to enter the root is followed where it lands. No key, no root; a relative root, `/` and the home folder or above are dropped. Stdlib, loaded by its path (the home repo's
  NAS-hang record, D1 A).
- `write_owner(..., handover_by=)`: the lock's hand-over can say who made it; `dispatch` for a typed dispatch's
  (typed-send Do 4), which checkpoint does not withdraw on a prompt for OWNER_TTL (2 h) from the hand-over.

- The gate's table has a `tidy.todo` row (classify, Claude Sonnet 5.5, `when_off: skip`): `regatta tidy --apply`'s
  sort of TODO.md items into the backlog's candidates (tidy-pass S7).
- `common.host_name()` and `token()` name a subprocess call's types and `cost_ratio()` a malformed entry's
  (LookupError, OverflowError, TypeError, ValueError); `live_keys()`' import-time roots carry a `cq: broad-silent` reason
  (code-quality S11).
- overhead-roi S5: a project-shaped key's bare line (a value written while the key was plain, such as a live round cap)
  reads as `*:` everywhere: `limit_values.project_value`, `regatta limit`'s writer, drift and `get`, and the new
  `common.config_read_project`; a run of bare tokens (one line, or one word per line) is one `*:` value
  (`common.config_project_entries`). A key that takes the project shape keeps its live value and its `word: null` history
  guard. limit.sh: a real overhead preset's preflight refuses, nothing written, while landing-road reads no band (S8's).
  `path_classes`: `import X` reaches a package `X/__init__.py` and its folder too, so a package that shadows a judge's
  module is a judge's path.

- `regatta limit list --group overhead` prints trim's standing advice as its `ADVICE` lines (plumb's `trim advise
  --standing`), or one line saying it was not read; the core still stores no advice (overhead-roi S9).
- `merge_pr` and `merge_pr_waiting` take the merge method from the repo's settings (`merge_method`): rebase
  wherever it is allowed, as before; a merge commit where rebase is off and merge commits on; a refusal naming
  the allowed methods otherwise, read once before any wait and with nothing PUT (a PR merged meanwhile reads back
  as merged, and an armed auto-merge of the owner's is waited for). A field REST leaves out (a push-only token) is read from GraphQL. Squash is never chosen, no setting
  is changed, and settings that do not read keep the old rebase call.
- `scope_paths` accepts an optional worktree reader so connector_guard can share its cached
  tree listings with the imported fence's scratch lookup; other callers keep the existing Git reader.
- `regatta limit`: group and bounds declarations, a group list with drift, size bands, project overrides
  and preflighted flat presets (`lean`, `standard`, `thorough`). Preset changes carry the recipe and why in
  ordinary history rows; `--all` names builder logins with no road (naming only: a repository write's guard reads lighthouse's hosts as before). A scalar and its banded spelling compare equal, and `preset --project` refuses a recipe key that would reach every project. A repository `unset` whose adapter
  cannot launch now exits 2, since nothing was written, even when the failed call was its initial read.
- The core's fixture-ownership case honors `TMPDIR` for its outside-root fixture, so a sandbox with a
  writable temp directory under a read-only temp parent can run the same ownership checks.
- `regatta limit get` and `list` read back local values through the home checkout's module, so a stale worktree
  no longer reports a false refusal. A missing or unreadable home or absent module falls back to the running
  checkout with a note; post-write read-back follows the same road, while set's trial keeps the running reader.
  Local read-back also checks that checkout's `limits` file and key declaration (its first token, indented or not, as
  the table reads it) before probing with that declaration's own probe, reporting an
  older checkout like a peer instead of mistaking an unsupported command for a config refusal.
- `regatta flare`: a send or a `--web` link goes only to a repo GitHub says is private unless `--public` is given
  (an unreadable answer counts as public); the dry run's `seen:` line and the receipt's `visibility` say which. A
  scan refusal on a private repo no longer calls the issue public. Signed out or without `gh`, a repo's privacy
  does not read, so a send asks for `gh auth login` (the link fallback needs `--public`), and any other failed read
  quotes gh's error; the issue calls name `github.com/OWNER/NAME`, as the read does; any unattended caller
  (`common.unattended_caller()`) is refused `--public`.
- `scope_fence(sc)`: a confidential scope whose registry entry says `"fence": "logins"` is held to the logins of the
  tenant that holds its repos rather than to its own hosts (scope-anywhere, an owner's word of 2026-11-11 on one of
  their scopes: its accounts limited, its infrastructure anywhere). Any other value reads as hosts, the narrower; the
  scope stays confidential to every text fence and its entries in its own store.
- `hooks/common.py`: `forge_read(repo)` / `forge(repo)` (github-optional S1-S4) — `none`, `git` or `github`, one
  reader: a GitHub origin URL (any case, ssh.github.com, the fully qualified `github.com.`, an ssh alias resolved),
  else main's committed `.claude/workflow.json` `"forge"`, else the registry, else detection; a tear reads `github`.
- `tests/vendorbox_cases.py`: the terminal interrupt case reads with a 10 s bound, so a missed INT fails in
  seconds rather than at the job's cap, and on Linux skips with the group's signal masks for TODO.md
  [terminal-int-linux].
- `tests/vendorbox_cases.py`: the terminal's interrupt case writes its stand-in's answer with `os.write`, so an INT
  that lands mid-flush no longer kills the stand-in with a reentrant `print` (red on a self-hosted Linux runner,
  2026-11-24).
- `regatta/board-keys` (README's table): the passkeys a board land is verified against, one `<credential id>.<public
  key>` word per enrolled browser, read as the overlay commits it (helm-board-ux S5; wharf-runs' `boardsign.py` reads it).
- `hooks/common.py`: `sheep.publish` takes `status` too (`SHEEP_PUBLISH`), and `scope_sessions(scope)` says what a
  confidential scope's sessions send: `all`, `status` (no block, `pages` or `status`: keel's gate sends their state,
  never a transcript) or `none` (an invalid block). `confidential_entries`/`confidential_roots` take
  `sessions="dark"`, the full-drop reader that passes status scopes too; `True` still fences every scope but `all`
  (sheep-status-only, 2026-11-24).
- one-sandbox S3: `Box.command()` supervises a terminal's CLI and keeps its scratch until exit, including failed
  exec and HUP, INT or TERM. `disown()` hands cleanup to a detached wrapper or an accepted terminal; a failed
  registration still closes the caller's box. Specs accept a scratch parent, and harness environments can keep
  their existing dispatch keys and markers.
- `hooks/fence.py`: agy 1.5.14's bare `checkpoint` step (its context checkpoint, carrying only `usage`) is talk, not an
  unjudged tool, in F5 and F7; a checkpoint carrying any key no bare step was seen with (a tool's field) still fails the arm.
- one-sandbox S2: `hooks/vendorbox.py`, the one launcher a vendor turn's box is composed in. `Spec` says what a turn's
  box is made of (CLI, tree, user, wall, door, login, review, the caller's relay broker, the temp folder's prefix) and
  its refusal table refuses a Claude turn on a worktree, the seatbelt off macOS, a relay on the runner's road, in a
  review or with no temp folder, and a withdrawn login with no proxy (a user given to `run()` meets it too); a part only a later step builds (a git-made copy, the seatbelt, the
  proxy) is refused as not built yet. `Box` makes the turn's temp folder, its environment (`turn_env`: no dispatch
  identity but the depth, the unattended marker, the worktree), starts the caller's broker inside it, runs the CLI
  (`run(user=)`: sudo and a group of its own for a user of its own) and stops it (`stop`: the group TERMed, then
  KILLed as that user first, or the process alone), and takes the broker down before the folder, which rmtree's
  own walk removes with no mode or flag changed and nothing raised: a folder the turn shut stays, and no link it
  left (symbolic or hard) carries a change outside the box. `home()` is a home
  that outlives one turn. Its own suite: `tests/vendorbox_cases.py`, run by the core's check.
- common: the transcript mirror's one scope rule (transcript-mirror). `MIRROR_DIR` is the config dir's
  `wharf/transcripts`. `mirror_patterns` gives a scope's folder-name globs: each entry as written and case-folded,
  plus every registry key it takes (entry_takes), so a glob's nested key and an absolute entry's key are matched on
  any host's home. `mirror_filters` gives rsync's arguments, with every confidential scope excluded before the
  includes. `mirror_fence` gives gather_fence's verdicts for a mirrored path; an unknown layout is `unknown`, never
  quoted or counted, and a torn registry fences everything. wharf's tend filters with it and aurora's week-digest
  judges with it.

- `hooks/fence.py`'s seatbelt allows `process-exec` only under the arm's read roots (fence-exec): a principal
  sounding's Codex arm ran a probe that started `/Applications/Google Chrome`, which the open exec rule let start and
  the read rule then killed in dyld, four macOS crash reports and a "quit unexpectedly" dialog in one second. Refused
  at exec, the call fails with "Operation not permitted" and nothing is filed. fence.sh's case: a copy of `/bin/echo`
  outside the reads refused, a box script and `/usr` still run.
- tests: `overlay_refs.py`, a lint over every module, its own command on the check line and a case in the core's
  suite: each reference a module makes into the overlay's checkout (its folder name in the text or a link's path; a
  mention of `overlay_root`, or a call of a module's own `overlay()`/`_overlay()` wrapper; the `regatta/overlay` marker
  spelt out) is counted per file against `tests/overlay_refs.txt`, 44 lines each with its reason (40 at the branch's fork, four main added before it landed), and a count
  above or below its line fails, so a new dependency on the overlay is a reviewed line, never a quiet one. The name is
  read from the caller's marker, never spelt (a private word): CI has none, so wharf-runs' check runs the command on the
  Mac beside CI, and the suite's CI run judges the other kinds. A marker or list that does not read exits 2, never a
  pass. Both files are on `autofinish_exclude`. Its other half, the overlay's `bootstrap.sh --check` refusing a new
  `settings/` link a module reads, is the overlay's own branch, coding-deps-settings, which landed on 2026-11-22 (coding-deps-test).
- `hand_over_lock` and `take_back_lock` beside `write_owner`: mark a worktree's lock handed over when it names the
  caller's session and carries no mark, and undo it after a refused put; dispatch's every put and helm's `ask answer`
  share them (seed-lock-handover, 2026-11-22).
- queue-no-eat S9 (R11): `merge_pr` takes `sha`, the head the check judged, and passes it in the merge PUT; a 409 reads the PR once: merged is merged, a head other than `sha` returns a `HEAD_MOVED` line, on which `merge_pr_waiting` (which passes its `head`) ends at once, no retry, and any other 409 is an ordinary refusal it reads back.
- override-intent S1 (the owner's D1-E): `spawn_gate`'s verdict carries `override` ({code, seed}) when the review it passed says `override: owner`, and `override_notice` files one logbook mention per code (the judged hash's first 8 hex) through helm's `issue_open`, label `override`, looked up first in a local record and the logbook's open and closed issues; it names the open repo, the branch and the code, never the reason or the brief. A notice not filed is owed (`override-owed.json`) and filed again by the daily read where it runs (a start retries none); a host with no `helm/mention` files nothing and owes it; a guarded repo is named by code and host alone, asked by its slug and registry keys. `override_read` is lighthouse's daily read of every open repo's refs; `override_notice_gaps` its `health --check`. A relative checkout path is read as that checkout (an `owner/name` stays a slug; anything else names nothing), the branch is the one holding the seed though its tip moved, and a code on this host's record answers named already before any key is read. A checkout with no GitHub origin is owed by its path; an owed entry nothing could file by is dropped with one line.
- `hooks/fence.py`'s `CODEX_FEATURES` judges codex-cli 0.171.0's ten new stable features (a laptop's
  `council fences` refused the Codex arm on nine of them), all ten kept, one line each quoting codex's own source at
  rust-v0.171.0; the three it removed stay pinned for 0.166.0.
- council-macs: the council's Claude arm takes, of its login's keychain item and `.credentials.json`, the sign-in with
  an access token that expires last (one naming no expiry as never expiring; the item on a tie), and an expiry refusal
  names the store it read, what else was tried, and the date of a time past or not today. `security`'s exit 36 is named
  a locked keychain or an access list that would ask, never a missing item.
- The gate's `classify(..., reason=True)` asks the Claude adapter for `{label, reason}` per item and returns each
  item's `reason`, one line why; a bare-label reply still reads (reason None), and Jev gives none. The core's
  `spawn_review_ok` takes a `.review` whose judge said `leak` beside `override: owner`, never a scan hit
  (scope-judge-override).
- google-models S2: `settings/prices.json`'s `google` row is a `models` map of dated rows per Gemini 4 family
  (`gemini-4-argon`, `-carbon`, `-neon`, `-hydrogen`; `since`, `until`, `source`), read from Google's page on 2026-11-20:
  Argon and Carbon step from $2 / $10 / $0.10 to $4 / $20 / $0.20 on 2026-12-01, Neon $3 / $15 / $0.15, Hydrogen
  $1.50 / $7.50 / $0.075. `common.token_rate` and `token_cost` take `at`, the day the tokens were spent (today when
  absent), and a day no row covers prices nothing; `google_family` and the new keys `wharf-runs/neon-price` and
  `wharf-runs/hydrogen-price` beside Argon's and Carbon's. `cost tokens --at YYYY-MM-DD`, and its Google default is
  `gemini-4-neon-high`, the typed agy build's.
- Two laptops: `regatta/laptops` lists every laptop, the primary first (`REGATTA_LAPTOPS` over it, comma-separated;
  absent, `regatta/laptop` alone). The core reads it as `LAPTOPS`, `is_laptop()` and `primary_laptop()`; `regatta/laptop`
  keeps its meaning, this Mac's laptop; a `regatta/laptops` that is there but does not read names no primary. `moved_reason` names a move to or from any laptop as the laptop's road
  (docs/two-laptops-2026-11-19.md).
- `spawn_gate`'s NODE may be a scope's marker as well as its folder name: dispatch-queue's shared scope store
  (scope-queue) names a scope by its marker, never its name, and the claim and the fired dispatch judge its entries
  as that node's.
- council-arms-whole: agy's hook allows its native `write_file` and `edit_file` beside `write_to_file` (the seatbelt, not
  the list, decides where an agy write lands), and F5 reads agy's `error_message` step as a note, not an unknown step: an
  upstream error agy got past no longer fails the arm, and `upstream` in the record says where it stood.
- The confidential-root reader accepts a sessions switch and a registry snapshot. Valid
  `sheep.publish: all` scopes open sessions; default readers keep every confidential scope fenced.

- spawn-gate-lstree: the spawn gate's own git reads are strict (`_git_req`, `GitUnread`): the listing of a
  branch's `docs/handoff/`, its history and its commit lookups are tried again once, and a read git could not
  answer twice refuses for now. Before, a timeout read as "no review here": from inside a node a refusal for
  good, and from an open caller an open run of a confidential spawn, without its origin marker.
  `spawn_reviews`, `newest_brief`, `seed_commit` and `spawn_review_ok` take `strict`; their other callers read
  as before. With it, review-read's landing review: the no-seed road keeps `_review_verdict`'s for-now refusal
  (it was read as final); a seed whose review is not listed again refuses for now (it raised TypeError, or read
  as "more than one origin"); the listings read from the tree's root (`--full-tree`), so a REPO named by a
  subfolder no longer lists no review and runs open; and `_git_blob` names git's own failure (exit 128 for a
  blob the clone lacks, never "timed out"). Cases in wharf-runs' `test_seed_from.sh`.

- council-allowlist: the core's `council_key`/`council_problem` read a confidential scope's `council` key; bin/jev's
  `confidential_holders` names the scopes a source may hold (confidential() keeps its verdicts) and `council_scope` judges a
  council run's sources against their allowlists from one read; bin/gate's `vet(..., allowlisted=True)` takes that
  allowlist for the confidential part alone (a guarded source keeps its quote); `vendor_refusal(..., login=)` refuses a
  pick that names another login than the one allowlisted; under `pin_unfenced` a path the fence names nothing for (a brief, a draft,
  a checkout below a scope member) is judged by the nearest ancestor the fence names, else its checkout (`file_checkout`), so
  the tenant-owns rule holds for it as for the home.
- The fence's arm-user fixtures pin their runner identity and exercise both vendor-named runners, so the core
  check judges the same behavior when it runs under a `codex` login (2026-11-16).
- review-read: the spawn gate's review read (`_review_verdict`) tells a read git could not answer from a review that is
  not one. `_git_blob` tries a failed `cat-file` once more and asks the tree whether the path is there; a review or
  brief git could not read on the seed's road refuses for now, so the queue hands the entry back, where a timeout on a loaded Mac had
  refused a sound seed for good, "does not read as a review" (cr-s2-node's claim, 2026-11-14). Cases in wharf-runs'
  `test_seed_from.sh`.

- `SESSION_VERBS` gains `merge`: a vendor build's merge run, `merge-<topic>` (wharf-runs' run-vendor, merge-hold-heal).
- `common.ORIGIN_RC` (6): one home for `autofinish-run`'s origin-gate exit and `cold_prompt`'s block on it
  (finish-stale-tip (g)).

- Worktree ownership can keep a HEAD snapshot bound to its session and branch before release. The shared
  writer refuses a non-owner; the reader leaves absent, malformed or mismatched snapshots unknown. Cases in
  `tests/check.sh` support the landing waiter's stop proof.

- council-arm-users: every council arm may run as a macOS user of its own, not the Gemini arm alone. `fence.arm_user` reads a key per CLI (`regatta/council-claude-user`, `regatta/council-codex-user`, and `regatta/council-agy-user` as before), with `<host>:-` for the runner's road. With no line for a host, it takes the CLI's builder user where the Mac has one (`claude`, `codex`). An arm may run as its own CLI's builder user, never another vendor's, and two arms never share one user. `pipe_argv` hands Claude's login across sudo on stdin, then onto a pipe. Codex's `auth.json` stays removable by the arm's user. F7's scan skips a link before `realpath`: agy 1.5's `cli.log` is a link its user made, `readlink` refused it, and the arm crashed (principal-s7's lost Gemini paper).
- `path_classes` follows a sibling a script names by its own folder (`$(dirname "$0")/x`) and a path joined from
  the repo root by parts, so `check_scope.py` and `check_ci.py` are judges (S6's landing review).

- `gather_fence` takes `reg=`, one `read_registry()` parse the caller judged already, and builds the fence from
  it alone, so a torn read between the caller's judgement and the fence's own reads cannot leave a confidential
  scope without a matcher (plumb's node export, trim-node-usage).
- limit: the `repository` shape (framework overhead S9) changes CI's check timeout and share pool, GitHub
  repository variables, through wharf's `ci-provider`: `--repo CHECKOUT`, validation, read-back, history keyed by
  repository and copied to every reachable peer, and the recent-undo guard, which also holds a write while a peer's
  history is unread or a known host has no road (named beside any undo, and recorded as `blind` rather than `over` on a
  blind-only override); a write whose snapshot changed meanwhile refreshes and is judged again. Its row is written at
  GitHub's acknowledgement, before the read-back, which exits 3 with the rollback where it fails or stalls past the
  deadline; a write cut with no answer (a deadline, an interrupt, SIGTERM or SIGHUP, a 5xx) is settled by a fresh
  read even on a hung-up terminal or a closed stderr (a SIGTERM, SIGHUP or SIGINT outside the adapter's wait is held
  until the row, SIGINT exiting 130 after it, peer copies run in their own session, and `nohup`'s ignore is kept), the adapter's whole process group stopped, and an interrupted read stops at once (exit 130). A get or list
  whose adapter dies, or whose value the workflow cannot read, exits 3, and list goes on past a key a checkout
  refuses. Unset restores the workflow's defaults. Cases in wharf's `tests/test_ci_provider.sh --limits`.

- `path_classes` shares the class 1/2 import and exec walk between `classes.sh` and review planning;
  the small review lane uses the same judges, leak gates and data tables (framework overhead S6).

- cost: `common.token_cost` and `cost tokens [--model M]` price Google tokens per model (`gemini-4-argon*` from
  `wharf-runs/argon-price`, `gemini-4-carbon*` from `wharf-runs/carbon-price`, defaulting `--model` to
  `gemini-4-carbon-high`; carbon-arm, 2026-11-10), never one model's key for the other; since vendor-prices (below)
  both fall back to `settings/prices.json`'s `google` row while their key is unset.

- `regatta scope-of <marker>` (seed-from-scope, 2026-11-11): the confidential scope a `confidential:<8 hex>` marker
  stands for, by this host's registry; a Seeded-By value reads as its marker; exit 1 none, 2 no marker or a torn registry.
- G4 audits isolated Python workers as well as their parent hooks, keeping their isolated mode and
  attributing actual Drive opens to the worker's launch site.
- fence: probe()'s outside run bounds each read case at `OUTSIDE_READ_S` (4 s, `bounded_read`), so one stalled read
  no longer costs the whole run its 20 s; a read killed at its bound (`KILLED`) is still judged inside (`MADE_OUTSIDE`),
  so a seatbelt that lets it through is named as before; writes and renames stay unbounded. On a runner Mac (a launchd job, likely with no Full Disk Access) `ls
  /var/db/CoreDuet` sometimes stalled the whole 20 s run, so every Codex research start failed closed and
  wharf-runs' test_harness lost its 34 research cases in the macOS share (main-red-harness, 2026-11-11).

- cost: `cost ratio`'s Anthropic line names how many weeks the ratio rests on and the first, where the entry lists
  them, so a plan that just started (Ultra, from 2026-11-02) reads as one week's figure (cost-ratios-ultra-sol).
- The council's seatbelt (`fence.profile`) closes LaunchServices' own services (`com.apple.lsd…`, `launchservicesd`) and
  the Apple events one: on one macOS build (27.2.1, 26B131) the kernel's `lsopen` denial did not hold an arm on a user of
  its own, which could start an app as the user logged in at the screen, outside the seatbelt. The start probe asks for
  such a start on every road now, a runner with no GUI login included.
- A council arm can run the prototype it builds. Its profile (`fence.profile(own=)`) opens three localhost ports of its
  own, named in `$REGATTA_ARM_PORTS`, so its server answers its own `curl` or browser; every other port, another arm's
  among them, stays refused both ways. `fence.claim_ports` holds them for the arm's life. The start probe asks each, and
  refuses an arm that could listen on another arm's port or connect to it. A server the arm left running on its ports is
  ended with the box (`fence.end_servers`), and `Box.ports_record` says which ports it had, or why none.
  `node` starts there again: Homebrew's OpenSSL config folder reads whatever its version, never its `private/`, on the
  seatbelt and on Codex's own wall, which has no way to open one port and so gives none.
- fence: a probe run that does not end within its time says where its time ran out (`ProbeTimeout: the run's 20 s
  ran out at read <path>, 2 of its 18 cases answered before it`), read from the run's partial output, rather than the
  whole script, which a caller's 400-character cut left nameless. The time is the whole run's: the case named was
  running at its end, not alone the slow one. It still refuses.

- fence: `read_arm_file`, the one road by which the runner reads a file a council arm left: its own read first, never a
  link nor a FIFO as the file itself, and where the OS refuses it on the user road, the same read as the arm's own user
  (`read_as`: `sudo -n`, `env -i`, our hook's interpreter, no shell). F7's scan reads through it, so a 0600 file the
  arm's user wrote (agy's `cli.log`) is judged rather than skipped, a folder the runner may not list is listed as that
  user, and a file or folder that does not read even as that user fails the arm (`files_unread`); a file gone reads as
  missing, never a crash (council-agy-log).
- fence: a builder's own agy sign-in file (`.gemini/antigravity-cli/antigravity-oauth-token` in its home, agy 1.5.3 signed in
  as the builder over ssh) is copied into each run's box, 0600, with the per-run keychain left empty, since agy reads
  a keychain item before the file; F7 withdraws it as before. The owner's own arm keeps its login item
  (agy-builder-signin; probes in docs/agy-builder-signin-2026-11-08/).
- `settings/prices.json`: default list prices for vendor tokens, each with its read date and source: Google $2 in /
  $10 out / $0.10 cache per million for both Argon and Carbon (Google's page, read 2026-11-14, which steps both to
  $4 / $20 / $0.20 on 2026-12-01; Carbon at that row is the owner's word of 2026-11-14, so Carbon no longer reads
  `tokens only` while `wharf-runs/carbon-price` is unset), and OpenAI (Codex) $2 / $10 / $0.10 (OpenAI's page, read
  2026-11-14). `common.token_cost` and `cost tokens` price OpenAI too, from the new `wharf-runs/openai-price` key or
  the default (cached input priced in place, as Codex counts it inside `input_tokens`); a host key overrides the
  default whole (Argon's and Carbon's keys still never stand in for each other), and one that does not parse prices
  nothing. A Google model neither Argon nor Carbon, and an OpenAI model other than gpt-6.1-sol, has no price. `common.token_rate(provider, model)` says which
  price applies and where it came from.
  Each row names the cost-ratio entry its tokens are bought through (`codex`, `agy-gemini`), which
  `common.price_ratio_key` gives `cost tokens` and trim for the effective figure.

- `cost tokens --provider google --input N --output N [--cache N]` and `common.token_cost` read the optional
  `wharf-runs/argon-price` key (`in`, `out`, and `cache` for cache reads, which agy counts apart from input;
  cache reads with no `cache` rate read `tokens only`). Amounts use the provider's effective ratio; malformed prices
  read `tokens only`, never zero (a missing key reads the default table since, above). Vendor end rows may also carry measured list spend by provider.

- `regatta limit` supports lighthouse's five account limit pair keys (`week-soft-max`, `week-hard-max`,
  `week-finish-hard-max`, `window-soft-max`, `window-hard-max`), marks `# alias:` keys as aliases in `regatta limit list`
  (`week-max`, `week-max-finish`, `overdraw-max`), and detects peer checkouts whose `limits` file predates a newly added key.
- Limits can declare a `provider` shape: `agy` and `antigravity` share one target for sets, unsets, base-layer precedence and history guards. Existing live lines under either spelling are replaced or removed together; login names retain their own identity.

- Copy Linux agy's native sign-in into a private per-run home; validate file ownership, permissions and shape without a keychain fallback.

- Closing lines have a `lander` kind with ⏳ for a stopped finish whose next move belongs to the
  armed lander, distinct from work the session watches itself (stuck-ships S7).
- `regatta limit` supports lighthouse's `overdraw-max` login limit and notes its overdraw-only effect.
- `ready_pr` releases build CI's owned hold as well as the draft fallback's, spending either
  ownership note once so later manual holds remain in place.

- Plain live limit values retain colons through their trial read and `--all`/`--on` targeting, so five positional builder weights can override named base weights.
- `regatta limit` supports lighthouse's `week-max-finish` login limit and reports its finish-only
  effect. The core carries one-use finish receipts between launchers and account picks without
  passing them to sessions; `run_group` can pass the receipt descriptor through a timed probe.

- `scope_rotates(primary, reg)` (scope-rotation, 2026-11-04): the coins' one scope rule, which both rotation fences ask — a repo
  rotates when some scope lists it and every scope that lists it, each judged alone, has no `rotation` key or `rotation: true`;
  `rotation: false`, a `rotation` that is no bool, no scope or a registry it cannot walk fences. `confidential` alone no
  longer fences. `rotation_problem` names a `rotation` that does not read, and `regatta check` lists it as a finding.

- `scope_sheep(path, reg=None)` reads the publishing policy and Team the owner set by hand on a confidential scope,
  or None (nothing written to spacesheep). No Team is inferred from a path's spelling (the owner, 2026-11-07;
  docs/sheep-scope-rule-2026-11-07.md): git names the main checkout of the file the OS opens, the registry's keys
  whose folder is that checkout are the repository, and `entry_takes` over every scope judges those configured
  keys, globs included, never a folder on disk. Fenced: no key, keys placed differently, two confidential takers,
  another scope taking the checkout's own key or the file's path as given, a toplevel `git worktree list` does not name,
  a guarded name in a key or a guarded folder holding the file or checkout (`transcripts` always), a guarded list
  that does not read or is gone on an overlay host (a registry `guarded` that is no list of names too), a hard-linked file, a missing path, a submodule, a path outside
  git, an invalid block and a torn registry (one snapshot). `guarded_names` is shared with `fenced_scopes`; `GIT_*`
  is ignored across `scope_sheep`, `git_checkout` and `scope_paths`. It never raises, and returns a copy of the block.

- `launchd_session_keys()` supplies Background session keys beside `launchd_domain()` for jobs bootstrapped into a user domain.
- `hooks/transcript.py`: `machine_start(text)`, the one rule for a user prompt a launcher typed (dispatch's brief,
  autofinish-run's `/finish … --unattended`, a pickup tab's prefill and orientation, helm's skipper brief, a council
  arm, weekly-run's and sextant-run's `/aurora`, `/sextant` and `/embark`, a `Task:` brief or the gate's labelling
  prompt, hail's frame, dispatch-rc's nudge, clock's head, dispatch's `--probe`), anchored at the prompt's start so an
  owner's look-alike stays the owner's; a raw slash command is read as `/name args` whatever its tags' order. plumb's
  `asks` and aurora's `week-digest` read it. The core's check renders the launcher templates it can import or read (where
  their modules are in the tree: ten today) and fails on one the rule reads as a person's. An orientation that carries the owner's
  `--note` (`. Then: <note>`) stays the owner's.
- `host_name()` reads `wharf-runs/host` first (a builder host's row; absent everywhere else). `launchd_domain()`: `gui/<uid>`, or `user/<uid>` where `DISPATCH_LAUNCHD_DOMAIN` (else
  `wharf-runs/launchd-domain`) says `user` — a builder user's jobs (the Argon arm's S2). fence.py's builder keychain:
  `builder_signin_put` / `builder_signin_read` (a keychain file in a builder's home holding agy's item, its random
  password in a 0600 file beside it, every password and secret on `security -i`'s stdin), and `agy_secret()`, which
  `_home_agy`'s per-run keychain now reads: the builder keychain where the home has one, else the login's item.
- `regatta limit` carries each limit's history (limit-history): `set` and `unset` take `--why` (required, one line,
  in the row with the value before and after and the session id), print each host's last change before writing (the
  fleet's `limits.jsonl` rows and the overlay's last commit to the key's row), and refuse to undo a change under
  24 h old from another session unless `--over`; `get` and `list` show each value's last change on its line.
  The guard judges another session's newest change past this session's own, holds a host whose history will not
  read, and reads the overlay's upstream too (the finish review).

- `hooks/fence.py` (agy-own-user): the council's Gemini arm may run as a dedicated macOS user of its own, named per host
  by `regatta/council-agy-user` (`<host>:<user>` lines; no line for this host, or no key, is off). A key that does not
  read (a line that is not `<host>:<user>`, two users for this host, a link to nothing) or a user that will not hold
  (none such, root, the runner, a builder host's user by `BUILDER_USERS` (antigravity, codex), `regatta/fleet-ssh` (one
  that does not read refuses) or a builder's keychain, codex login or gh login in its home, a user in wheel, admin, sudo
  or root, no `sudo -n` to it, asked once per process) refuses the arm, never runs it as the runner. `arm_user`, `builder_why`,
  `share_box` (the box shared by ACL, inherited, the hook and configs read-only and held in place at the OS too, the
  way to it search only and never through a home; `box-user` written beside it before anything is shared),
  `open_way`/`close_way`, `stage_install` (install_of's files cloned beside the arm's dir, out of F7's scan),
  `wrap_as` (sudo, the environment from nothing), `user_holders`, `kill_as`. `probe` runs inside as the user, the
  walled cases (tagged where they are made) with no seatbelt as the user and under the profile as the runner, and
  removes the launchd case's job as the user too. `drop_box` takes the road from `box-user` (a file there that does
  not read leaves the box as it is), never raises, and removes the staged CLI; the withdrawal runs as the user. The
  Claude and Codex arms stay the runner's. F7's trigger is per CLI: agy's is every vendor host but its flag host
  (`NO_TRIGGER`), which agy 1.4.10 asks before it reads its keychain (probe U3, both roads). REGATTA_FENCE_SUDO stands
  in for sudo in an attended suite.

- `scope_yard_hosts(scope)` and `nodes_here(reg)` (scopes-node-yard): the hosts a scope may name as its yard —
  `lighthouse/hosts`, the fleet's Macs, plus, for a confidential scope, its own node: the peer of a
  `wharf-runs/nodes/<name>/` folder here whose `scope` names it and whose `ssh` is set, or this host itself where its
  payload's `wharf-runs/node/scope` names it (a node rendered before that key: its `wharf-runs/node/clones` on the
  registry's own flags, and its name `<scope>-agent`). Never another scope's node, never an open scope's, never the
  shared node; a folder or key that will not read tells no node. `regatta check`'s yard rows read through it: a confidential scope's
  own node is `ok`, a node no folder here gives is a note (another Mac), another scope's node a finding. A node
  `lighthouse/hosts` lists too is still its own scope's only.

- deny-drift (2026-11-03): `ORCA_ROW`'s deny list is always empty (`repos.deny`, kept read by nothing while the overlay's
  suite still prints it), and `regatta/orca-deny` leaves `OVERLAY_KEYS`: an unnamed Orca login is still a secondary
  seat, kept off the vault by lighthouse's tenancy (it is no tenant's). The overlay keeps writing the key empty until
  no older core runs (an older core still requires it); `regatta check` notes it as read by nothing.
- `hooks/fence.py`'s seatbelt narrowed by the council's landing reviews: `/dev` to Apple's pty shape (an arm opens its
  own ptys, never the owner's terminals), the OS's db folder to its timezone, the pasteboard's mach service and
  Homebrew's `var` and `etc` denied; F4's probe asks for each.

- The gate's module table (`settings/models.json`) carries a row for every site the modules name as a constant (evolve S11): `scope.brief`,
  `plan.stall` (classify, Sonnet 5.5, fail), `review-gate.reviewer` and `review-gate.code-review` (review, Claude),
  `review-gate.merge` (generate, Opus 5.5 `medium`, skip), `review-gate.same-shadow` (off, skip), `sparks.shape` (generate, fail),
  `sparks.route` (generate, skip) and `sparks.redact` (off, fail until a vendor is approved); nine of eighteen had none, and
  a stranger's install met "no row for" at each. New `tests/gate_sites.sh` (run by `check.sh`; `tests/gate_sites.py` is its AST walk)
  finds every site by the syntax tree, never a regex (a name in a comment or a docstring is no site), and resolves each under an
  empty config with every `GATE_*` variable cleared; an `off` row is a row.
- `hooks/fence.py` (the isolation design's S5): `outcomes(cli, log)`, the shell commands a CLI's own log shows run
  with their output and exit; `offered(cli, log)`, the tools its init event offers; `features_diff(listing)`,
  `codex features list` against the pinned `CODEX_FEATURES` (new, gone), which `codex_features` now reads through.
  F5: a Claude call outside the start's tools that claude refused itself ("No such tool available") is recorded as
  denied, not as a tool that ran; one with any other result, or none, still fails the arm. An agy step outside our
  hook's list still running when the log ends fails the arm. F4's probe also asks, inside the box only, to submit a
  launchd job and (in a GUI session) to open an app through LaunchServices: each would run outside the seatbelt.
  `codex_ro()`: the Codex arm's scratch configs and `auth.json`, read-only to it.
- `common.autofinish_landings()`: this Mac's landing switch (task-shape S3), beside `autofinish_armed()`.
- `regatta limit list|get|set|unset` (live-limits, 2026-11-01): a fleet limit changed on one host or every host,
  read on its next call. `config_read` merges the config dir's live layer (`live/<key>`, which only the verb writes)
  in front of the config, so a value outlives the overlay's `--config`; each value is tried on the key's own reader
  first and refused when it reads otherwise; an unreachable host is named (exit 3). `regatta check` notes each live key.
  After a write, and in `get`/`list`, each host's own reader is asked, a peer's through its `home` file (a set exits 3
  when it reads another value, refuses, or runs a checkout that predates the layer; `get` shows what it reads).
- Session names (the owner, 2026-11-01): `common.session_name(verb, topic)` and `regatta session-name
  [--lead] VERB TOPIC…` name a launched session `<verb>-<topic>`, fitted to `regatta/session-name-max` (27 by default; the verb and
  the first word stay whole); `SESSION_VERBS` lists the verbs, and `--lead` keeps the verb of a `<verb> · <topic>`
  NAME. `autofinish_window`'s fallback is the landing's session name, `finish-<topic>`, by dispatch's own call.
- `hooks/fence.py` (the isolation design's S4, from its live turns): the seatbelt reads none of `/Library` but
  the developer dir git and python3 run from (`/Library/Developer/CommandLineTools`, or what `xcode-select -p`
  names: `developer_dir()`), and F4's probe refuses an arm whose profile reads `/Library/Preferences`. agy 1.4.12's
  `antigravity-oauth-token`, which it wrote beside its state in the scratch HOME once F7 had deleted its
  per-run keychain, is read-only to the arm and one of agy's login files, so F7 withdraws and names it.
- `hooks/fence.py`'s `CODEX_FEATURES` judges codex-cli 0.166.0's nine new stable features (the isolation design's
  S4: its live turn was refused on them): five off, four kept.
- `hooks/common.py` holds `unattended_caller()` and `COUNCIL_MARKER` (the isolation design's S3, finding
  24): council, harness, autofinish-run and keel's sheep_gate read them, never a copy. `hooks/fence.py`'s `box_why`
  is harness's one rule over a research run's cwd. `bin/gate set` writes the table that holds the site, a module's
  included; `kind=` on a module's site no longer makes a dead row in the core's table. `tests/classes.sh` checks
  every module table a leak gate reads is on both autofinish lists.
- F7 in `hooks/fence.py` (the isolation design's S1, amended 2026-10-30): an arm's login leaves the disk once its
  CLI has signed in — the proxy's `on_vendor` runs `Credential.withdraw()` at the first request for a vendor host,
  before it resolves or answers (Codex's `auth.json`, agy's per-run keychain); Claude's never enters the box, its
  access token handed on a pipe (`CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR`, or the API-key one), and a token that
  expires before the run's end refuses the arm. `FirstTool` reads what is on disk at the first tool call, `f7()`
  judges it with a scan of every file the arm leaves for the login's strings (counted, never shown).
  `codex_plugins` and the text-only flags are gone. `agy_hook.py` reads agy 1.4.11's `toolCall.name` beside
  1.4.10's `tool_name`: the hook denied every tool of 1.4.11's arm.
- `hooks/fence.py` and `hooks/agy_hook.py` (the council isolation design's S1,
  docs/principal-council-isolation-2026-10-29.md): where a council arm runs — one macOS seatbelt over the arm's
  box (`profile`, `wrap`) with `probe()`, its no-model check, run before every start; one proxy per arm as its
  only door (the CLI's vendor hosts by exact name, any public host with research on, never loopback, the LAN or
  the tailnet); a scratch home per CLI holding its login alone (agy's with a per-run keychain); an environment
  from an allowlist; the plugin, MCP and feature gates read from each CLI's own listing; the record (F5) from
  each CLI's own log; and what may not leave (a vault folder, an env file, a credential's shape in a paper).
  `tests/fence.sh`, run by `tests/check.sh`: the seatbelt and keychain cases on macOS only.
- `jev.named()` suppresses a link holder only where the source repeats the configured PROJECTS prefix's own links and
  parent hops and stays beneath PROJECTS, so another parent traversal ends it (independent holders and unread metadata
  failures stay) while a relative prefix link (`-> ../home`) keeps its ceiling, and excludes pointer filenames
  throughout metadata file-link chains (jev-gates-split S16 review fixes).
- `jev.named()` excludes a Git metadata pointer file's bare filename when reached through a directory
  alias, retaining its parents' scope names and the owning checkout's registered key (jev-gates-split S16 fix round 2).
- `jev.named()` keeps higher logical ancestors of Git metadata for scope matching and preserves a plain
  folder alias across outgoing file links, while retaining checkout suppression and actual grouping exclusions
  (jev-gates-split S16 scoped review fixes).
- `jev.named()` preserves directory requirements in trailing-slash link targets, distinguishes repeated
  PROJECTS-prefix occurrences, and keeps logical plain-folder suffix names without naming checkout subdirectories
  (jev-gates-split S16 confirmed review fixes).
- `jev.named()` keeps metadata alias suffixes across ordinary parent hops, applies the PROJECTS ceiling to
  chained prefix passages, and excludes grouping basenames through linked intermediate checkouts and their subfolders
  (jev-gates-split S16 fix round 1).
- `jev.named()` applies the PROJECTS ceiling to prefix links, excludes grouping aliases across intermediate
  unregistered checkouts, and retains enclosing aliases and valid relative suffixes in Git metadata traces (S16 review findings 1–4).
- `jev.named()` fails closed for missing and dangling paths into a store whose owners cannot be resolved, and
  retains absolute intermediate link-holder paths, including Git metadata, while excluding PROJECTS and its ancestors (jev-gates-split S16).
- `jev.named()` keeps missing plain-folder holder names independent of the PROJECTS spelling, omits unrelated
  grouping basenames, and retains enclosing checkout aliases across outgoing links (jev-gates-split S16 review findings 1 and 4).
- `jev.named()` omits a grouping symlink's bare alias when reaching a descendant checkout, preserving
  link-holder and enclosing-checkout names (jev-gates-split S16 review finding 1).
- `jev.named()` retains every symlink hop in one resolver and collects enclosing checkouts, plain folders and
  worktree owners together, including missing suffixes and dangling chains; bounded linked keys can own separate
  Git stores, and a direct far-store query fails closed on an unresolved owner (jev-gates-split S16).
- The gate: an `antigravity` provider (Google's `agy`, VENDOR `google`) for generate and review rows;
  `vet(row, source, approved)`, the guarded-source rule alone, which `classify` now calls; and a
  module's own table, `module_table(<module>)` — the config dir's `<module>/models.json`, else the
  module's `settings/models.json`, the module found as the core's `module_path` finds it (an installed
  plugin's own folder too) — which `check` and `show` cover beside the core's, an override of a
  module's site left to that table's load (principal tier S3; the owner, 2026-10-27: no new regatta
  dependency in the overlay).
- confidential-reach S6's sixth landing review (2026-10-31): `spawn_gate` refuses a caller in two confidential
  scopes whose review vouches for one, and a node queue's entry whose scope no longer reads confidential (for good);
  `entry_takes` lets an absolute entry under the projects folder take its relative key; `scope_of_repo` raises
  only for a confidential scope; `_same_repo` needs both checkouts; `caller_dirs` adds the folder the session
  started in, read from its transcript's first `cwd` (`session_start_dirs`): a persisted `cd` moves the cwd
  Claude Code writes, never the transcript's start. The loop's later passes: `target()` splits only where the
  folder names a scope the checkout is not in; `scope_of_repo` raises only for a registry handed to it;
  `primary_branch()` (the workflow's "main", else origin's HEAD) names the branch in the unpushed refusal,
  which stays final.
- confidential-reach S6's fifth landing review, on the owner's accident standard (2026-10-30): `read_registry`
  reads a confidential scope whose `repos` is no list as torn, so every fence asking `registry_unreadable()`
  fails closed on it, not only S6's gates; `scope_of_repo` raises on a string as on `5`. `spawn_gate`: a
  caller in two scopes is a scope's own run only where every scope it is in takes the repo (main refused the
  rest); a node queue's claim runs the unpushed check; `unpushed_beyond` reads a merge by `--cc`, so a local
  merge of origin's work is no unpushed path while an evil merge's own text is; a review that arrived inside
  a merge is judged at the tip by the newest-brief rule. `_same_repo` uses `git_checkout`: one checkout rule.
- Gate row `evolve.critic` in `settings/models.json` (evolve S5): aurora's `evolve critic`, the scope pass's
  blinded critic over a findings artefact, never told the owner's preference (`claude-sonnet-5-5`, `high`,
  `when_off: skip`).
- Gate rows `evolve.ask`, `evolve.theme` and `evolve.match` in `settings/models.json` (evolve S1): plumb's `asks`
  classifies the owner's prompts, names themes and matches asks to findings through them. Their prompts and label
  set are the owner's (Ring 0).
- `ORCA_ROW`, an Orca login no registry row names, takes `free_below` 70: under 70% of its 5-hour window it
  runs whatever the limit or pace, as every registry row (the owner, 2026-10-30; lighthouse's pace-window).
- `regatta check`'s kick listener row (dispatch-queue S8): where this host's `wharf-runs/kick-roads` line names
  sheep, launchd must hold the spacesheep listener service on its kick stream; a finding when it does not.
- council-papers-walled (2026-12-28): `common.council_wall`, `council_caller_why` and `council_run_why` say where a confidential
  scope's council run lives and who may touch it; `fence.open_above` lets an arm's own user pass there while it runs.
  `vendor_refusal`, given a login, and `jev council_scope` judge a path by every folder above it (`fenced_above`), and a login
  pin asks that the tenant owns the login there too. Update wharf and wharf-runs with it: an older wharf's council passes that pin for every
  home, so beside this core its Codex and Gemini arms need an owned login on an open repo too.
- `cost ratio` lists every provider's entry with the date it was measured (subscription-bags D3-B,
  2026-10-29); `--json` gains `others`. An entry `cost --provider` would not apply reads "no usable ratio",
  a hand-written field that is no number `$?`. With Anthropic's entry alone the output is the one line as before.
  `cost <amount> --provider P` names a hand-measured entry's date on stderr.

- A mark before every closing line (the owner, 2026-10-29): `MARKS` (✅ done and idle, ⏳ pending, handed and
  relayed, 🛑 waiting), `marked(kind, line)` for a producer, `mark_of()` and `ending_mark()` for the lint.
  `bare()` drops a leading pictograph run, so `ending()` and every comparison read a marked line as before.
  A mark with no space after it still strips, and the lint names the space; `mark_for(line)` gives 🛑 to a
  done line that leaves the owner a step (a move not proved running, a prepared move, a teleport).

- A fourth waiting line, `IDLE_PREFIX` (`THIS SESSION IS WAITING FOR NOTHING — <what was settled>`), an
  `idle` kind in `CLOSING` (the owner, 2026-10-29): a plain answer, nothing owed and nothing running. No ask
  (`unrelayed_ask`, `asks_answers` skip it); dispatch-rc reads it as an end, autofinish as no veto.

- The gate's module rows hold a `keel.comment` row (routed comments S4): Sonnet 5.5, `when_off: skip`, keel's
  lookout's one call on an owner's free-text page comments; a Mac whose table lacks the site runs it as a
  module default.

- A label move (label-move, 2026-10-30): `regatta check`'s queue-sweep row reads the job under
  `wharf-runs/label-prefix-previous` while none is under `wharf-runs/label-prefix`, and says the next
  dispatch relabels it (wharf-runs' README, the key).
- The gate's module rows (gate-module-rows, 2026-10-29): a site the config table lacks runs the row in
  `settings/models.json` beside the gate, filled from that table's own defaults, so a module ships its call
  sites' rows and the owner's table names only what it changes. A site in both runs the config row whole; a
  site in neither is refused as before. `show` marks such a row `(module default)`, `resolve()` gives it a
  `table` key and classify logs it; a `GATE_<SITE>_<KEY>` override reaches it; `set` copies it into the
  config table before changing it, `GATE_TABLE`'s copy too; `check` validates both tables. A broken module
  row, or one whose override variables clash with a config site's, refuses fallback sites, `show` and
  `check`, never a config site. `GATE_TABLE` resolves as one file, no fallback. `settings/` joins
  `autofinish_exclude`: every gate call on the Macs now reads it. Lighthouse's four `lighthouse.*` rows met "no row" on the Macs, whose config table links to the overlay's.

- `spawn_review_ok(seed_commit, repo)` and `spawn_gate(repo, commit, cwd, origin)`
  (confidential-reach S6): whether a seed leaving a confidential scope carries a `.review` whose sha256 is
  its brief's, both verdicts clean, its origin a marker this host's registry reads back (one
  `read_registry()`, a torn one refusing); whether a run is such a spawn at all, judged by the caller's
  directory, the origin and the branch. No `--settings` for a spawned run: the outward fence's D5 was
  answered A, not E, so a spawn starts unconfined and keeps its ssh.
- S6's landing review (2026-10-28): `spawn_gate` returns a `Spawn(why, mark, scope, final)` from one
  registry read (the origin's scope with it; `final` when no wait fixes the refusal), and judges whose
  brief by who asks — a caller inside a confidential scope needs the newest brief (`newest_brief`, the one
  dispatch hands the run) reviewed and may send no `--note` or `--start` prompt; an open caller needs the
  seed's own brief reviewed (`seed_commit`: the commit that brought the branch's review, its blob judged,
  never the tip's file of that path), so a spawned run's same-day `--next`, a re-dispatch and the lander
  pass. `scope_resolver(reg)` is the one answer to "which confidential scope is this path in" for the gate
  and the queue's `route()`: the fence's paths, then the repo key of the path and its checkout against
  every confidential scope's entries and globs, so a caller in an unregistered repo a confidential glob
  takes is inside it. `spawn_reviews` and `spawn_review_ok` take a `topic`.
- S6's fourth landing review (2026-10-30): one rule of which `.review` counts — its run's own topic's
  (`branch_topic(branch)`), for `spawn_gate`, the queue's `has_review` and pickup's `branch_origin` alike: a
  seed beside a spawn is an open run. `spawn_gate` refuses an open caller's seed whose newest brief is not
  the reviewed one, and a caller inside a node whose branch holds anything origin lacks beyond the seed's own
  files (`unpushed_beyond`); takes `here_only` (a host-local queue's entry: an unknown marker is final); reads
  a confidential scope whose `repos` is no list as torn (`registry_malformed`) and judges a missing registry
  from its one read. `caller_dirs(here, sid)` and `caller_and_target(at, cwds, repo)` are the caller rule
  dispatch, pickup and harness share; `session_dir` takes the newest record (`updatedAt`) and reads the
  caller's own `CLAUDE_CONFIG_DIR` first; `entry_takes` matches an absolute key by real path. `scope_paths` and
  `scope_match` take `reg` again (S8's removal took it out with the bridge; the resolver reads one parse). The `.review`
  stays unsigned: a guard against accidents, not intent (S6b, later).
- S6's third landing review (2026-10-29): `scope_resolver(reg)` gains `scopes(p)` (every confidential scope a
  path is in: a repo may be in two) and `target(p)`, a run's repo judged by the checkout its git names
  (`git_checkout()`), with a refusal where its folder says other scopes — a worktree or a clone of an open
  repo inside a node's folder read as the node's own run and pushed to the open repo. `spawn_gate` judges
  every run's target so, takes several caller directories (any one inside a scope places the caller),
  compares scopes by membership, refuses a review whose origin is not the caller's scope, and returns the
  caller's directory inside a scope (`Spawn.caller`); `Spawn` is a namedtuple. `session_dir(sid)` and
  `session_dirs()` read a session's folder from its record in every login's and Orca profile's
  `sessions/`. `entry_takes()` is the one entry-or-glob rule (`scope_of_repo` uses it); the resolver
  passes `reg` to `scope_match`, and `_registry_file` is gone.
- `scope_marker(name)` and `scope_of_marker(marker)` (confidential-reach S5's landing review, 2026-10-26):
  what text bound for an open repo says in place of a confidential scope's name, `confidential:<first 8
  hex of sha256(name)>`, and its reading back by this host's registry (None for an open scope, an unknown
  marker or two scopes sharing it). Unkeyed: it hides the name, not one already guessed.
- The check lints every module's suites (`tests/home_rm.py`): a recursive `rm` (the flag anywhere in its
  flags), an `rm` of a glob or a `find -delete` of a path under `$HOME` (directly, by `~/`, or through
  variables built from it) goes through the suite's `rm_own`, which deletes only under the suite's own `$T`,
  refuses `..` and `//`, and does not exist in a block run outside the suite. On 2026-10-25 a session ran a
  sed range of helm's suite in a shell whose HOME was the real one, and its `rm -rf "$R"` emptied the build
  Mac's run records; every such delete, in nine suites, now goes through it. A single named file is not
  linted.
- `scope_match` (so `gather_fence`) matches a scope's slug in any path part, whatever folder holds it, no
  longer only one under a `projects/` folder: a session's scratch folder (`<tmp>/claude-<uid>/<slug>/…`)
  is the scope's (trim-cross-host D2, 2026-10-28: 11 of a confidential scope's rows were quoted by the global
  usage report for it).
- `common.landed_pr(slug, branch, base=, timeout=5)`: the merged pull request from a head branch at
  any sha (into `base` when given, head.ref checked), while none from it is open (`merged_pr` matches
  one sha); wharf's checkpoint asks it before every push.
- Attribution (attribution, 2026-10-27): a session, or every session under a folder glob, is
  counted to another project in every report of time or cost by project. `common.attribution(session,
  cwd, root=None)` is the one reader (the project or `None`; `attribution_match` gives the row) of
  `~/.local/state/regatta/attribution.jsonl`, whatever `regatta/log-dir` says (`regatta/attribution` in the
  config dir moves it, written empty turns it off; a relative or unreadable value turns it off with one
  stderr line, never an import error in a hook), rows `{"ts", "project", "session" | "path",
  "why"}`: a session row beats a path row, the newest `ts` wins among rows of a kind, a bad line is skipped
  with one stderr warning, read once per process. `regatta attribution add PROJECT [--session ID | --path
  GLOB] [--why T]` and `regatta attribution list` are the verb; suite `tests/attribution.sh`. The helpers
  `under_projects` and `projects_rel` (a path under the projects folder, another home's prefix read as this
  one's) moved in from crew-report. `hooks/common.py` is in `autofinish_exclude`: this lands by `/finish`.
- The gate's confidential stopgap (2026-10-26): `classify` treats a repo of any confidential scope as
  a guarded source for every vendor but Anthropic, so Jev (review-gate's same-shadow) or Codex gets its
  text only on the owner's per-vendor quote; a torn registry guards every source. The rule is
  `jev.confidential()`, and `jev.ask` applies it too, so a bench's direct call is refused alike; it also
  guards an unknown source (none, `?`) while a scope is confidential, a folder holding a confidential
  checkout (the projects folder, a group folder), any case of a name, and reads the registry once.

- `claude_host()` (orca-launcher S4, 2026-10-25): whether this process's responsible process, the one tccd
  charges, is claude-host — read from the kernel, 0.4 ms; `REGATTA_CLAUDE_HOST=0|1` pins it. The core's check
  gains G4: each hook reader runs under an `open` audit against a stand-in drive and fails naming the line
  that opens a Drive-backed file outside claude-host (main's readers: 5 of 5; this branch: 0).
  `drive_backed(p)`: whether a config key is a link into a cloud drive (macOS's File Provider folder, or
  `REGATTA_DRIVE_ROOTS`), judged from the link's text; only such a key is read local-first.
- The weekly jobs' host rule (2026-10-24): `common.weekly_host(job, scope=None)` is the one copy of the
  rule weekly-run's `HOST_RULE` and sextant-run's `host_rule` held, kept in step by two suites until
  now; `regatta weekly-host <job> [--scope <scope>]` is the installers' face (exit 0 run, 3 skip, 4
  refuse, 5 closed). `regatta check` reports an `aurora/host` that names no host or several, or a host
  `lighthouse/hosts` does not list where that key exists, as it checks yards, or one no host name can
  be (outside `[a-z0-9-]`). A dangling `aurora/host` link refuses, never reads as no key. The rule's
  branches are this suite's cases now.
- `regatta flare` and `/regatta:flare` (2026-10-24): a bug report, an idea or a question filed as an issue on
  the public repo, the evidence attached, a `--client-id` retry returning the first receipt, helloworld's
  file scan before the send, a prefilled link without `gh`; the repo's Bug and Idea issue forms beside it.
- spacesheep plans (spacesheep-tiers, 2026-10-24): `sheep_plan()` reads the account's plan through
  `spacesheep talk status`, cached an hour in `LOG_DIR/sheep/plan.json` (no CLI is the plan `none`, an
  unknown plan is budgeted as Free); `sheep_record()` and `sheep_count()` keep this Mac's 24-hour deploy
  log, shared by keel and helm; `sheep_budget()` gives each its line (helm stops at 75 %, keel warns at
  90 % of the cap divided by `sheep/machines`, else the hosts `lighthouse/hosts` lists, else 1); `sheep_talk_refusal()` and `sheep_cap_line()`
  are the words. `REGATTA_SHEEP_DIR` and `REGATTA_SHEEP_PLAN` stand in for a suite; a stand-in CLI
  (`MEMO_SHEEP_BIN`) with no sheep dir of its own reads and writes nothing. A failed plan read keeps the
  last good plan; a cap refusal is logged with its retry (`sheep_refused_until()`); the log keeps 25 h, pruned
  by a rename about once a day; `sheep_plan_words()` says a plan never read as "Free, as far as this Mac knows".

- `extra_usage(xu)`: a usage answer's paid-overage object in one parse, for plumb's usage-report and
  lighthouse's account (costs S8, 2026-10-24).

- `hooks/transcript.py`: one reader of a session transcript's last main-chain call (`call`, `call_line`, `last_call`: epoch, model, context; skips sidechains, `<synthetic>` and zero totals). wharf-runs needs it.
- A closing kind of its own for the hand-over (2026-10-25, yolo-launch review D1-B): `handed`, a
  WAITING FOR SOMETHING line whose what is dispatch's launch, `HANDOVER_LINE` or the two free forms
  of 2026-10-24 (`HANDED_WHAT`). dispatch launches on it, dispatch-rc ends the run on it, and helm
  raises a declined launch instead of retrying the build.
- The list's cases moved to `tests/classes.sh`, on `autofinish_exclude` (autofinish-exclude landing review,
  2026-10-24): class 1's walk follows a shell's `$(tool x)` (weekly-run's tend), and a class-2 walk fails on
  any import of a leak gate's that is off `autofinish_leaks`.

- The overlay marker `regatta/overlay` is the only one (B14b, 2026-10-23): `overlay_root()` reads it
  (`legacy_root` is its old name), the `legacy` file and `REGATTA_LEGACY` are read by nothing, and
  `tool()` no longer falls back to the overlay's checkout. `regatta check` fails on a `legacy` file
  with no marker, whose keys would otherwise fail open.
- `regatta check` reports a primary hookwatch pinned (autofinish-exclude S4, 2026-10-23), from
  `lighthouse/hookwatch.json` in the config dir, as a finding.
- The core's check derives class 1 (autofinish-exclude S1, 2026-10-23): it walks what the eleven judges
  import or exec and fails on a file off `autofinish_exclude`, and prints the week's landings the list
  held (G1). The coverage case no longer counts a `libexec/` file live by itself; the class-1 walk does.
- `read_registry(path)` (2026-10-23): the registry and registry_unreadable's verdict from one parse;
  `scope_of_repo(..., reg=)` takes the parsed registry, so a caller judging the tear reads one file once.
- `gather_fence(scope)` and `scope_match(scope)` (knowledge-layers S4, 2026-10-22): what a Gather
  reader may do with an item, by the paths it came from — `quote`, `fenced` (a confidential scope's:
  count it, never quote it) or `outside` (not the scope asked for); a scope's folders matched by
  path or by slug folder name under any `projects/`; an unreadable registry fences everything.
- `scope_yard(name)` and `scope_yards()` (skipper-resilience S2, 2026-10-22): a scope's `yard`, the
  host that drives its ships, `None` for absent or `null`; `regatta check` prints one row per scope,
  its yard or none, and counts a yard `lighthouse/hosts` does not list as a finding.
- `repo_key` and `scope_of_repo` (skipper-modes S1, S6): a path or key to its registry key, and the
  scope that lists it with its data (`mode`, `berths`); `regatta check` names a scope's berth that no
  repo is cloned on, or berths that are no list.
- A third waiting line, `PENDING_PREFIX` (`THIS SESSION IS WAITING FOR SOMETHING — <what>`), a
  `pending` kind in `CLOSING`: the session waits on its own work and carries on by itself, so the
  owner has nothing to do. It is no ask (`unrelayed_ask`, `asks_answers` skip it); keel's Stop lint
  blocks one that asks, and a WAITING FOR YOU line that says there is nothing to do.
- Scopes' one reader (knowledge-layers S1, 2026-10-21): `scope_registry()`, `scope_members()`
  (globs matched), `scope_of_key()`, `confidential_scopes()` (a scope with `"confidential": true`),
  `scope_login()` (the label its runs start on), `confidential_roots()` (each flagged repo's
  checkout, no git call, for hooks), `login_dirs()` and `scope_paths(scope)` — a scope's checkouts,
  their worktrees, transcripts folders and each login's slug folder (transcripts and memory), the
  paths the fence keeps out. Never raise, a malformed scope included; an unreadable registry reads
  as no scopes, and `registry_unreadable()` tells a fence so, to fail closed on it.
- `regatta shim --deny-prompt <path>`: `--deny`'s shim, and with no core a UserPromptSubmit in a
  secondary login dir (`CLAUDE_CONFIG_DIR` set) is blocked too. Made for lighthouse's `account_guard`
  (B9 review: its `--deny` shim let every prompt through where the overlay's old hook blocked); `--deny`
  keeps letting a prompt pass, as checkpoint's B5 choice wants. The deny shims' repair (`git -C <dir>
  fetch` / `pull --ff-only`) no longer takes a word starting with a dash, so `--upload-pack <program>`
  is refused.
- `regatta shim --deny <path>`: a deny hook's source shim. Run as a hook with no core to load
  from, it denies a PreToolUse call in one line and exits 0 instead of dying with exit 1, which
  Claude Code reads as no objection (C4); imported, it raises as the plain shim does. Made for
  wharf's `checkpoint.py` (B5). The plain shim's text is unchanged. Any load failure denies, a
  conflicted pull's SyntaxError or an unreadable file as well as a missing core; a plain
  `git -C <dir> fetch` or `pull --ff-only` passes, so a stale checkout is repaired from the session.
- `regatta shim --hook <path>`: any other hook's shim. Run with no core, one line on stderr and
  exit 0 (C4's quiet exit), where the plain shim's traceback and exit 1 showed at every session
  start. For wharf's `sync.py`, `branches.py`, `carried.py` and `worktree_allow.py` (B5).
- `common.tool()` never raises on a plugin registry of the wrong shape: it reads none.

- `regatta check` also reports a module's own private values, listed in its `config-keys`:
  unreadable, or missing where an overlay is installed. The core's import never refuses on them.
- The private values come from the config dir, one file each, with a neutral default where one
  is absent: `regatta/owner` (the closing lines' address, the say-so the gate and Jev ask for,
  `/autofinish`'s `by`), `regatta/guarded` (`jev.GUARDED`), `regatta/orca-deny` (`ORCA_ROW`'s
  deny list), `regatta/log-dir` (jev's and the gate's logs), `regatta/projects` (`secrets`).
  Jev's second key file is `regatta/.env.fallback`. README, "Private values".
- With an overlay installed (`legacy`), a missing key is an ImportError naming each (fail
  closed); with or without one, so is an unreadable key or a relative path key. `regatta check`
  reports them. Jev loads the core under a private name, never `import common`. One reader for the core
  and Jev (`config_read`), one projects folder (`common.PROJECTS`) and log folder (`LOG_DIR`).
- The land→launch rename's readers take both words: `DECLARED_LINES`, `RUN_LAUNCHED` (with
  `RUN_LANDED` kept as its old name: launched and landed lines alike), `LAUNCHED_OUTCOMES`,
  `REFUSED`, `NOT_LAUNCHED`, `REFUSED_GATES`. No writer or message changes in this step.
- The rename's messages: `autofinish_outcome` and `autofinished_phrase` say "launched as #N" for
  either outcome word, and the prose says launch and skipper. `HOLD_NOTE` keeps its text: open PRs
  carry it and are matched as exact text inside the body. No writer changes (`RUN_END`'s outcome is the caller's).
- The rename's writer step (S4, the core's half; the overlay's launcher and skill are the other):
  `DECLARED_LINE` is now `DECLARED_LINES[0]`, "IT LAUNCHES BY ITSELF."; the old line stays second,
  so `CLOSING` still reads it until S8 drops the aliases. Landed after the overlay's half, which accepts either line.
- issue-loop S29 (2026-12-20): `hooks/common.py` gains `subject_mark(d)`, `subject_of(text)` and
  `unmark_subject(text)` for versioned `<!-- regatta-subject: {json} -->` lines (`v: 1`) across the five producer
  kinds (`queue`, `breaker`, `step`, `landing`, `ask`). Missing fields are omitted, `tip` and `ask_head` are
  written and accepted only when 40 lowercase hex, `<`/`>`/`@` are JSON-escaped inside the HTML comment, and
  `subject_of` returns `None` on zero or multiple markers, malformed JSON, duplicate keys or unknown versions.
  Cases: `tests/check.sh`.
- roles: the registry's `roles` names each standing role's hosts, the home first, and a role moves by one
  registry line. `common.role_host` answers home, standby, skip or closed; a line beats the job's old config key, and no
  line falls back to it. A registry that does not read closes the role, the whole night's too, where `aurora/host` alone
  decided before; so does one the host has not fetched since it booted. `weekly_host` asks the job's role first.
  New `regatta role [NAME] [--check]`; `regatta weekly-host` exits 6 on a standby.

## 0.1.0 — 2026-10-17

- First cut: `common.py`, `gate`, `jev`, `cost`, `secrets` moved in, with discovery (`tool()`,
  `regatta_root()`, `repos_json()`, `guarded_repos()`), the config directory for private files,
  and the `regatta` CLI (`root`, `has`, `which`, `check`, `shim`, `regatta <name>`).
