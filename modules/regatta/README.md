# regatta — the core

What every Regatta module builds on. Install it first; every other module lists it as a
dependency by bare name.

| Piece | What it does |
| --- | --- |
| `hooks/common.py` | the shared library: host name, the GitHub client on the token git already holds, the worktree lock, the fixed closing lines and their readers, the money formatter, and discovery (below) |
| `hooks/login_road.py` | vendor login facts: sign-in paths, home selectors, private delivery and picked-home metadata shared by account, probes and build boxes; Codex ChatGPT auth stays per host |
| `hooks/path_classes.py` | the class 1/2 judges and leak gates, their import and exec walk shared by the class check and small review lane |
| `hooks/pass_slot.py` | the one rule that names a weekly pass's cycle, an ISO week in the zone of `aurora/pass-slot`: the cycle of an instant, its due, close and deadline, the newest closed one, and which cycle a receipt counts for |
| `hooks/size_split.py` | the code/test diff classifier (`CODE_RATIO = 1.5`, `TEST_RATIO = 4`), cap scaling, strict planning pairs, ordering units and advisory bundle counterfactuals shared by planners and diff readers |
| `hooks/runner_claim.py` | the shell text that takes an idle self-hosted Linux runner out of service and leaves one that holds a job, or cannot be read: it reads the listener's own log, looks again with the listener frozen, then ends it; sent to a runner host by lighthouse's `burst` drain and wharf's `ci-provider --runner fit` |
| `hooks/run_context.py` | a session's run record (unattended or not, its folder and whose repository that was in at the first stamp, the repository and branch each start had, and whether its shell is a sandboxed vendor's: remote-only), keyed on its process, the read that finds the strictest one among a process's ancestors, and `session()`, the nearest session's process; read by wharf's gh gate |
| `hooks/nolookup.py` | the NAS root (`lighthouse/nas`) whose paths lighthouse's secrets_guard, vendor_hook and wharf's checkpoint judge by their text and never look up (by `walk` and `land`, a realpath that stops there), so a wedged share cannot freeze a session through a hook; stdlib, loaded by path |
| `hooks/fence.py` | the macOS Seatbelt profile compiler (`profile`), the council arms' `CONNECT` and plain-http proxy (`Proxy`), the localhost ports of an arm's own, for the server of what it builds (`claim_ports`, `$REGATTA_ARM_PORTS`; `end_servers` at its end), and their scratch homes (`arm_home`); loaded by `vendorbox.py`, `wharf`'s `council`, `wharf-runs`' `harness`, its adapters, `builder-host` and `renderrelay.py` |
| `hooks/vendorbox.py` | the one turn-box composer (`Spec`, `Box` with its `wrap`, `run`, `command` and `seatbelt`, `listing`, `turn_env`) used by `wharf`'s `council` and `wharf-runs`'s builders and adapters (enforced by `tests/vendorbox_lint.py`). A throwaway `clone` runs behind the `writes` wall (Landlock on Linux, the seatbelt on macOS), which keeps its writes in the clone and the turn's temp folder and bounds neither reads nor the network (nor, on Linux, a file's mode, owner, times or xattrs); no tool uses it yet. The seatbelt is the council arms' wall (builds run under each vendor's own): agy's arm keeps the seatbelt because in S1 "`read_file` read a canary outside the workspace and the one beside the login (agy's stream: 17 and 24 bytes)"; Claude's arm keeps it because in S1 "`Read` and the sandboxed `Bash` read a canary no deny rule named; `WebFetch` connected to a loopback listener"; Codex's arm stays on the seatbelt by default (held off its own wall by S6's start probe, D3-A / p10) until a held `council fences --arms codex --wall vendor` verdict enables its wall |
| `hooks/agy_hook.py` | the council's Antigravity arm's pre-tool hook, copied into the arm's box by `fence.arm_home` |
| `bin/gate` | which provider and model each call site uses, including cross-vendor role shapes and build arms (`resolve_role`, `show`, `set`, `check`) |
| `bin/jev` | the client for TypeSafe's Jev, the gate's classifier |
| `bin/cost` | a model cost as list and effective, `$1.33 ($0.02 effective)`; `cost lint <doc>` |
| `bin/secrets` | each repo's `.env` against its `.env.example`, in a shared folder; `secrets paste NAME KEY` judges the file first (one plain line for KEY, else it stops before the prompt), reads a value at a hidden prompt in the owner's terminal (twice where it was typed), and on a yes writes it in place of the old one, no other byte changed, and reads the file back; its exit code says how it ended (`--dry-run` writes nothing); `secrets paste --hand NAME KEY` is a session's half: it makes a quiet `hand` step that runs that line, prints the line to hand and the watch, and says what each exit asks of the session |
| `bin/hand` | a step a session hands the owner, watched: `hand new` stores the script and prints one line to hand (an absolute path, an id and the script's digest), the owner pastes it in a terminal, and `hand wait ID` in the background wakes the session on its start and its end (exit, last output lines), so the owner types nothing back; the road for any loop or multi-line paste (a vault value goes through `secrets paste --hand`, whose step reads it from the owner's terminal). Where sessions run as another user than the owner's terminal, `regatta/hand-dir` names a shared folder and the line carries it (`--in`); `hand shared` says which |
| `bin/regatta` | `root`, `has <module>`, `which <tool>`, `check`, `shim <path>`, and `regatta <name>` for a tool kept off PATH |
| `libexec/flare`, `/regatta:flare` | a bug report, an idea or a question, filed as an issue on the fleet's private repo, or on Regatta's public repo on a yes to it, with the evidence attached (below) |
| `bin/agy-kit` | the small Antigravity kit on one person's Mac: linked notes, the UI trial, Spacesheep and, off by default, a Messages reader, from a signed release (`--from`, `--check`, `rollback`, `remove`, `messages on\|off`; below) |
| `libexec/agy-release` | `regatta agy-release REV VERSION OUT [--reader]`: the files of a kit release from one published revision, ready to sign (below) |
| `libexec/agy-rehearse` | `regatta agy-rehearse RELEASE [NEXT] [--signer FILE]`: that release tried in two empty homes before anyone gets it (below) |
| `libexec/attribution` | `regatta attribution add\|list`: count a session, or the sessions under a folder, to a project in every report of time or cost (below) |
| `libexec/gh-calls` | `regatta gh-calls [--hour RESET]`: this user's local GitHub reply counts, largest first, beside GitHub's last Used value (below) |

`cost tokens [--provider google|openai] [--model M] [--at YYYY-MM-DD] --input N --output N [--cache N]` prices the
Gemini 4 families' (Argon, Carbon, Neon, Hydrogen) and Codex's token totals per model (`--model`: `gemini-4-neon-high`,
Antigravity's own default, for Google (a Hydrogen build's tokens need its own `--model`), `gpt-6.1-sol` for OpenAI by default), at the rate of the day `--at` names
(today by default). A host's key wins whole, with no date: `wharf-runs/argon-price`, `wharf-runs/carbon-price`,
`wharf-runs/neon-price`, `wharf-runs/hydrogen-price`, `wharf-runs/openai-price` for OpenAI's gpt-6.1-sol
(`in=<dollars per million> out=<dollars per million>`, and `cache=<dollars per million>` for cache reads; one line
or split lines). No Google key stands in for another. Without its key, each is priced by `settings/prices.json` (read
date and source on each row): Google's entry is a dated list per family (`since`, `until`), read from Google's page on
2026-11-20 — Argon and Carbon $2 in / $10 out / $0.10 cache to 2026-11-30 and $4 / $20 / $0.20 from 2026-12-01, Neon
$3 / $15 / $0.15, Hydrogen $1.50 / $7.50 / $0.075 — and OpenAI's one row $2 / $10 / $0.10 from OpenAI's page on
2026-11-14. A Google model of no Gemini 4 family, a day no row of its family covers, an OpenAI model other than
gpt-6.1-sol, a key that exists and does not parse, and cache reads with no `cache` rate read `tokens only`. agy counts
cache reads apart from input; Codex counts cached input inside `input_tokens` (and reasoning inside
`output_tokens`), so its cached share is priced in place; `--cache` is counted apart from `--input` for either. It
prints list and effective, the effective at the ratio of the bag the tokens are bought through (each row's `ratio`:
`codex` for OpenAI, `agy-gemini` for Google; `common.price_ratio_key`). `common.token_cost` gives trim the same
reading; other providers may supply measured `list_usd` or `cost_usd` in their end rows, including TypeSafe's Jev.

## Install

From a clone (the shell face):

```bash
sh modules/regatta/install.sh            # writes ~/.config/regatta/home naming this clone
sh modules/regatta/install.sh --check    # regatta check: the config dir, each link and its target
```

As a plugin (the session face): `claude plugin marketplace add <this repo>`, then
`claude plugin install regatta@regatta`.

## Where things are found

- **The core**, from a file that moved out of an older checkout: `$REGATTA_HOME`, else the one
  line in `${REGATTA_CONFIG:-~/.config/regatta}/home`. A file, not the environment: hooks,
  launchd jobs and launchers that whitelist their child's environment never see a variable a
  shell exported.
- **A peer**, by `common.tool(name)` (and `regatta which` / `regatta has` in a shell): the
  checkout above the loaded core, `modules/*/{bin,libexec,hooks}/<name>`; else, from a plugin
  cache, the `installPath` of each `<plugin>@regatta` row in `installed_plugins.json` (user
  scope, and project scope when the cwd is inside it); else None — and the caller takes the
  fallback its README names, never a stack trace. (An overlay's checkout was a third place until
  the shims there went, 2026-10-23.)
- **An overlay**: `common.overlay_installed()` — the config dir's `regatta/overlay` marker, whose
  line `common.overlay_root()` reads: the overlay's checkout, for its own files and the few
  scripts a launcher of its starts, never a module's tool. Where it is true, a key the overlay
  owes and did not write is refused, never read as absent.
- **Private config**: every file keeps its environment override (for a test suite or one shell,
  never exported), and its default is `${REGATTA_CONFIG}/<module>/<file>`. For the core:
  `regatta/models.json` (the gate's table; a site it lacks runs the module's row beside the gate),
  `regatta/cost-ratio.json`, `regatta/.env`, `regatta/jev.env` and `regatta/.env.fallback` (Jev's key;
  `jev.env` is read first only where `.env` is a Drive link outside `claude-host`; `.env.fallback` is read
  only where neither exists), `regatta/laptop` (this Mac's laptop: its own name on a laptop, the primary elsewhere),
  `regatta/laptops` (every laptop, one per line, the primary first; absent, `regatta/laptop` alone),
  `regatta/secrets` (the shared `.env` folder), `wharf/repos.json` (the registry, read by
  `common.repos_json()`, `CLAUDE_REPOS_JSON` over it).
- **Private values**: one plain file each, one item per line (blank lines and a UTF-8 BOM
  ignored), read once when the core loads; `common.config_read` is the one reader. Whoever
  installs the modules writes them (on the owner's Macs, the overlay's `bootstrap.sh --config`).
  With an overlay installed (its `regatta/overlay` marker in the config dir), a key it left out is an
  ImportError naming each — the core fails closed rather than send a guarded source unrefused —
  and an empty file is a deliberate empty value. Without one, an absent file is the neutral
  default below. With or without an overlay, a key that exists but cannot be read (any error but
  "no such file", or not UTF-8), and a path value that is not absolute after `~`, are the same
  ImportError. `regatta check` lists each problem.

  | File | What it holds | Without it |
  | --- | --- | --- |
  | `regatta/owner` | the owner's name: the closing lines address it (upper-cased, then `, `), the gate and Jev ask for its say-so, `/autofinish`'s marker carries it lower-cased as `by` | the lines open on their first word; "the owner's say-so"; `by` is `owner` |
  | `regatta/guarded` | the repos whose data goes to a model vendor only on the owner's quote (`jev.GUARDED`, the gate reads it); every repo of a confidential scope is guarded the same way for every vendor but Anthropic (`jev.refusal`). Write a repo by its registry key, and one in a group folder by its own folder name too (keel's doc pages compare that alone; Jev and the gate compare every name and folder of the source's path); a folder above a key refuses guarded operations (`repo_action_guard`) and keeps their sessions home, needs the quote for every Jev and gate call from below it, and stops no other vendor run, and no doc page but one going to a scope's Team. An address (a scheme, `host:path`, `user@host`, or `github.com/…`) fences no contents, bar `github.com/…` with no scheme, which fences a clone under that very path (register that path as the key), and one no registry entry's `github` gives makes guarded operations refuse every repo on the host (`repo_action_guard`); `scopes check` fails on any address | none guarded |
  | `regatta/log-dir` | where `jev.jsonl` and `gate.jsonl` go, and `sheep/`: the account's spacesheep plan as last read (`plan.json`, an hour) and this Mac's 24-hour deploy log keel and helm share (`deploys.jsonl`); a leading `~` is the home folder of the moment | `.local/state/regatta` in the home folder |
  | `regatta/hand-dir` | the folder `hand` keeps its steps in, for a host whose sessions run as another user than the owner's terminal: group-owned by a group both users are in, mode 2770 (`hand shared` checks it and prints the line that makes it); each user's config names it, and a handed line carries it as `--in`. Read by `hand`, and by `secrets paste --hand` to tell whose `secrets` the step runs: a folder that is not so refuses `hand`, never an ImportError | `hand` in `regatta/log-dir`, 0700: only the handing user reaches it |
  | `regatta/hand-tool` | the owner's own copy of `hand`, by absolute path, in the session user's config on a host where `regatta/hand-dir` names a shared folder: the handed line names it, never the session user's copy (code that user may rewrite, which the owner's run refuses). It is the file in that core's own `bin/`, no link elsewhere: `secrets paste --hand` has the step run the `secrets` beside it. Read by those two | the core's `hand` as `common.tool` finds it |
  | `regatta/projects` | the projects folder `secrets` reads repo names under, `~` as above | `projects` in the home folder |
  | `regatta/attribution` | where the attribution file is (an absolute path, `~` as above); written empty it turns attribution off (below). Optional even with an overlay, and read only when a report asks: a relative or unreadable value turns attribution off with one stderr line, never an ImportError | `.local/state/regatta/attribution.jsonl` in the home folder, whatever `regatta/log-dir` says |
  | `regatta/council-agy-user` | the macOS user the council's Gemini arm runs as on each host, `<host>:<user>` a line (`fence.arm_user`; `<host>:-` keeps the runner's road there): agy through sudo, the OS's wall beside the seatbelt; a line that does not read, a user not on that Mac, root, the runner, another vendor's builder user, another CLI's arm's user or one with no `sudo -n` refuses the arm there, never runs it as the runner. wharf's `council-arm-user` makes the account | no host has one: the Gemini arm runs as the runner |
  | `regatta/council-claude-user`, `regatta/council-codex-user` | the same, for the Claude and the Codex arm (council-arm-users) | the CLI's builder user (`claude`, `codex`) where that Mac has one, run through sudo (wharf-runs' `builder-user <vendor> --runner <runner>` makes the user and the rule; a Mac with that user and no rule refuses the arm, naming that command), else the runner |
  | `regatta/board-keys` | the passkeys a board land is verified against (helm-board-ux S5, coding-scope S2): one `<credential id>.<public key>` word per enrolled browser (the board's `/enrol` shows it), base64url, no space. Read from the overlay's committed `board-keys` file (never `values`), on its `main`, through git, and refused when the config dir's copy differs: a key written only here pins nothing (wharf-runs' `boardsign.py`). Read when a land is judged, never an ImportError | nothing lands from the board |
  | `sheep/machines` | how many machines publish from the spacesheep account: each Mac's part of the 24-hour publish cap is the cap divided by it (`common.sheep_budget`; read when used, never an ImportError) | the hosts `lighthouse/hosts` lists, else 1 |
- **A module's own private values** are listed in its `config-keys` file (one key per line, `#`
  comments); `regatta check` reports each one that is unreadable, or missing where an overlay is
  installed. The core's import never refuses on them: the module refuses when it uses one.
- `gate set` writes the real file behind a config symlink, and refuses one on a `main` checkout.

`jev key --sync [--from FILE]` copies only `TYPESAFE_API_KEY` from the config dir's `regatta/.env`
(or `FILE`) into the local `regatta/jev.env`, atomically at mode 0600. Run it in a terminal on
each host: an unattended caller is refused, one that has `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` set or
neither says `CLAUDE_CODE_SESSION_ATTENDED=1` nor has a terminal included. A config folder
inside a cloud drive is refused too. Repeating it with the same key and mode leaves the file
unchanged. Status goes to `jev-key.jsonl` in the log dir (`JEV_KEY_LOG` overrides it), without values
or digests. Agents cannot open the copy or its `.jev.env.*.tmp` files.
`jev key [--check] [--from FILE]` is read-only: it checks the local file and compares key digests
where the source reads, including in a terminal and with `--from`. An unattended check outside
`claude-host` skips the default Drive source and says it was not checked; an unreadable or absent
default source is also named. A stale or invalid copy exits 1; sync refuses an unattended caller
with exit 2. A 401/403 from the copy names it and asks for `jev key --sync`.

## Limits: changed live, on one host or the fleet

`regatta limit set run-cap buildbox:5 --why '…'`, `regatta limit set claim-floor normal --all --why '…'`, `regatta limit get run-cap --all`,
`regatta limit list`, `regatta limit unset run-cap buildbox --why '…'`: a fleet limit changed on its next read, with no build,
no landing and no overlay run (live-limits, 2026-11-01). The verb writes each host's own **live layer**,
`<config>/live/<key>`, which `config_read` merges in front of `<config>/<key>`: a layer line `<word>:<value>` (a
host, a login, `*`) replaces the config's entry for that word, on whatever line, and stands first; a layer line with no word replaces
the config's plain lines. Nothing but the verb writes `live/`, so an overlay that rewrites the config keeps the
value; `regatta check` prints one note per live key. Which keys are limits, their shape and how a value is tried
before it is written are in each module's `limits` file and `libexec/limit`'s header; a value the key's own reader
would read as anything else is refused (a run cap of 0 is a value: it pauses the host's starts), and a host the verb cannot reach is named, its value unchanged.

Local read-back (`get`, `list` and after a write) runs the reader from the checkout named in the config dir's
`home` file, as it does on a peer. A missing or unreadable home, or a checkout without that module, falls back
to the running checkout with a stderr note. A set's scratch trial keeps the running checkout's reader: it
validates the value this version would write, while read-back reports what the host actually reads.

A module's `limits` file can declare a `provider` shape for `<provider>:<value>` lines (`*:` for a default).
The writer normalizes CLI aliases (`agy` to `antigravity`) when setting, unsetting and reading history, so
either spelling replaces the same live line. Login limits keep their login names unchanged.

A `repository` shape changes an Actions repository variable through wharf's `ci-provider`:
`regatta limit set check-timeout 180 --repo . --why 'allow a longer check'` or
`regatta limit set ci-share-jobs 3 --repo . --why 'three commands at once'`.
`get KEY --repo CHECKOUT` reads the live value and `list --repo CHECKOUT` reads both; the checkout's GitHub
origin identifies the repository (default checkout: `.`). A plain `list` names these keys without contacting
GitHub. These limits reject `--on` and `--all`, and write no host config. Timeout accepts 1–360 minutes;
share jobs accepts 1–9999, as the share's reader does. `unset KEY --repo . --why 'restore default'` deletes the
variable, restoring 120 minutes or 2 commands. Each write is read back; an unread variable or a workflow
without the supported consumer refuses. The same reason, history and recent-undo guard apply, keyed by
repository across the fleet's logs, and unattended callers cannot write through either tool.
An acknowledged mutation's row is written at GitHub's acknowledgement (`verified` null, with the rollback),
before the core reads it back; a failed or stalled read-back exits 3 and names the rollback on stderr. A
SIGTERM, SIGHUP or SIGINT during the write stops the adapter and settles it as a cut write; one at any other moment of
the write waits until its row is written (SIGINT exiting 130 after it; peer copies run in their own session), a dead
stderr silences stderr alone rather than dropping the row, and an inherited ignore (`nohup`) is kept. A peer whose history cannot be read, or a host `lighthouse/hosts` names with no road from here, holds a write unless `--over` (recorded as `blind` on the row unless an undo was overridden too), and each row is copied to
every reachable peer. Share concurrency history uses the share's effective value (2 for an invalid
existing variable), with the raw previous value retained for rollback.
The adapter saves a receipt before the write and again on its acknowledgement, so history and rollback also
survive a stall that reaches the core's 25-second deadline; a write cut with no answer is settled by a fresh
read, or said as unknown with its rollback (exit 3).
Before writing, the adapter compares its raw reading with the guarded snapshot. A change refreshes both the
value and history and reruns the guard; three changing snapshots refuse without writing.

Lighthouse's account limits are login pairs (`week-soft-max`, `week-hard-max`, `week-finish-hard-max`,
`window-soft-max`, `window-hard-max`), each `<login>:<pct>` or `*:<pct>` (a `*:` line serves any login that sets no
own rule in `accounts.json` or `budgets.json`; `week-finish-hard-max` raises the week ceiling for a launcher's
receipted finish pick alone). The older `week-max` (own line hard, `*:` soft), `week-max-finish` and `overdraw-max`
keep reading and are marked as aliases in `regatta limit list`.

  | File | What it holds | Without it |
  | --- | --- | --- |
  | `regatta/fleet-ssh` | the peers `regatta limit` writes over ssh, `<host>:<alias>` a line; wharf-runs also uses `<host>:<user>@localhost` to select a local builder user's peer cap row, and fence's `builder_why` reads a builder host's `<host>:<user>@…` line, and plumb's trim reads each peer's builder rotation ledger, never a confidential scope's own node (`nodes_here`; a registry or node folder that will not read leaves the collect unanswered); a node's alias here reaches no other reader | for limits, the peers `wharf-runs/ssh` names; for peer caps, `<owner-host>-<user>` |

An overhead group is declared on the next key by `# group: overhead` and `# bounds: …` in a module's
`limits` file. `regatta limit list --group overhead [--all]` prints those keys, their bounds and last changes,
then a `DRIFT` line per differing value across the hosts it reached. `--all` also names every features-table
host with no fleet SSH road, whose values are not compared; such a builder login holds no history a repository
write must read, so it never holds one. Its `ADVICE` lines are trim's standing advice (plumb's `trim advise
--standing`: each tuned repo's newest night line, a confidential scope's never); the core stores no advice, and
where plumb's trim is absent or does not answer the line says so.

The `project` shape takes `PROJECT:VALUE` lines and `*:` for the rest. For example,
`regatta limit set KEY 'shop:lt300=1,ge1000=2' --all --why 'tune this project'` changes only shop's line;
`get KEY --project shop` selects it and `unset KEY shop --all --why 'restore default'` removes it.
An own project line wins over `*:`, including an own config line under a live wildcard. Without either,
the declaring file's default wins. One key differs: `*:off` on `wharf-runs/tug-live` is the brake, and stands over
every scope's own line until `*` is unset. The trial probe can use `{project}` for the project being read.
`hooks/limit_values.py` supplies `project_value(entries, project, default)` to consumers, with the entries
`common.config_read_project(key)` reads (a bare line is `*:`, a run of bare tokens one value).

A banded value uses `docs`, `lt100`, `lt300`, `lt1000`, `ge1000`; an omitted band takes the next larger
explicit band's value. `lt300=1,ge1000=2` therefore reads 1 for docs and under 300, 2 from 300 on. It must
include `ge1000`; duplicate or unknown band names in a banded value are refused. A scalar serves every band.
Consumers share `limit_values.band_value(value, band)`. Simple numeric or enum bounds are checked in the
writer for every resolved band; detailed field bounds and all floors stay in each consumer's trial read.

`regatta limit preset overhead lean|standard|thorough --all --why '…'` applies a write recipe, with
`--project shop` to target shop's project-shaped keys (otherwise `*:`), refused before any write while a recipe
key is not project-shaped, since it would reach every project; `--on` may replace `--all`.
It preflights every value and history guard before writing any key, skips matching values and records
each changed row's `preset` and the shared why in `limits.jsonl`. It writes ordinary live keys: a later
`set` always takes effect, with no preset layer left to mask it. Unreachable hosts are named with exit 3;
reachable writes still take effect. Presets require every recipe key and reader to be installed; S4
supplies the core recipes, while the overhead readers and floors ship in their later steps. A missing key
or an unsupported value refuses the entire preset before writes. Like `set`, `preset` refuses unattended callers.

Every change carries its history (limit-history, 2026-11-02). A set or unset takes `--why`, one line kept in its row
of `limits.jsonl` with the value before and after and the session id; before it writes it prints each host's last
change (when, by whom, old → new, why), the newest of the fleet's rows and the overlay's last commit to the key's
row; and it refuses to undo a change under 24 h old that another session made, quoting it, unless `--over`. `get`
and `list` end each value's line with its last change.

## Roles: which host runs a standing job

The registry's top-level `roles` names, per role, the hosts that keep its jobs loaded: the home first, its standbys after it.

```json
"roles": {"night": ["studio", "laptop"], "intake": ["studio"], "rc": ["studio"], "desk": ["node-1"], "publish": ["node-1"]}
```

Every listed host loads the jobs and only the home runs them: a start on a standby, or on a host off the list, says one
skip line and exits 0. So a role moves by one line in the registry, which each host's own fast-forward brings. `night` is the
weekly jobs, tidy's fleet-wide census, the queue audit and health's Monday barrier; `desk` is lighthouse's `ops`, the CI
pick, the drain, burst's cloud machines, the hourly backlog pass and the issues writer; `intake` is Sparks; `rc` the Remote Control hosts;
`publish` helloworld's nightly.

- A line beats the config key the job read before (`aurora/host`, `lighthouse/ops-host`, `helm/issues-host`,
  `wharf-runs/rc-hosts`, the ideas config's `host`). No line: that key decides, as before. A Sparks config that names no
  `host` is outside the role: its inbox is its own Mac's.
- A registry or a line that does not read closes the role on that host: its jobs refuse there, and no key stands in.
- A host back from an outage holds the old lists, so a role is closed there until its registry's checkout has fetched from
  origin since the host booted, and while origin's main, as last fetched, names other hosts for the role than the file
  does (a role's first line included). A registry that is no git checkout with an origin is taken as it stands.

`regatta role` prints each role and this host's part in it; `regatta role NAME` exits 0 on the home, 6 on a standby, 3
elsewhere, 5 closed, 7 where no line names it. `regatta role [NAME] --check` also looks for each job on this host and
exits 1 on a home that lacks one (a standby that does is a note). In code: `common.role_host(role)` for a job's start,
`common.role_host_heard(role, wait_s)` for a daily job a boot may start (it fetches the registry's checkout and waits),
`common.role_home(role, key)` for a reader that needs the home's name, `common.weekly_host(job)` for a weekly job.

## Shims

A file that moved keeps a shim at its old path, made by `regatta shim <path>` and never edited:
a Python file gets a **source shim** (the module's source run in the shim's own module with
`__file__` set to the module's path — `import`, `load_module`, `exec_module` and a run as a
script behave as the file itself), any other file an **exec shim**. With the core absent a
shim fails in one line: `ImportError: regatta: core not found: …`.

## Flare: report a bug

In a session, `/regatta:flare <what went wrong>`: the agent writes the report, attaches the failing
output, shows you the issue, and sends it on your yes. From a shell:

```bash
regatta flare --dry-run "keel line prints nothing for a doc without D-items" --client-id keel-line-001 --tag keel --attach out.log
regatta flare "keel line prints nothing for a doc without D-items" --client-id keel-line-001 --tag keel --attach out.log --json
```

It files through `gh` as you; signed out, it cannot read whether a repo is private, so only a send given
`--public` falls back to a prefilled new-issue link. The same
`--client-id` again returns the first issue, never a second. `regatta/flare-repo` in the config dir
sends flares to another repo, a fleet's private one. flare reads the destination's visibility from
GitHub and refuses a send or a link to any repo GitHub does not say is private, exit 2, unless
`--public` is given: a bug found inside never goes public by a default, and a stranger with no config
line adds `--public` to the send above on their yes. Whatever the destination, the text meets
helloworld's file scan first (machine and home paths, addresses, credential shapes, a private word
list where there is one) and a finding stops it, exit 3; an unattended run only dry-runs or links, never with `--public`. Without
Claude Code: the repo's Bug and Idea forms on GitHub.

## Attribution: whose time and money was it

A session in one repo that did work for another project (a lean repo chosen because the other's
context is heavy) is counted to the other in every report of time or cost by project. One file of JSON
lines, `~/.local/state/regatta/attribution.jsonl` (`regatta/attribution` moves it; written empty it
turns attribution off), appended to and never rewritten. The file is the Mac's own: a report counts the
rows of the Mac it runs on, so add a row where the weekly report runs, or point both Macs' key at one
plain file:

```json
{"ts": "2026-10-27T12:00:00Z", "project": "proj-b", "session": "<sessionId>", "why": "…"}
{"ts": "2026-10-27T12:00:00Z", "project": "proj-b", "path": "proj-a/.claude/worktrees/topic", "why": "…"}
```

`project` is a folder under the projects folder, as a report names it. `path` is a glob relative to the
projects folder, a worktree's `.claude/worktrees/<topic>` part kept; it matches that folder and every
folder under it. Per (session, folder) a `session` row wins, else a `path` row, else nothing: the
reader keeps its own project. Among rows of one kind the newest `ts` wins; a row without a readable
`ts` is the oldest. The rows name sessions, so the file is private state: never published.

```bash
regatta attribution add proj-b                                      # this session ($CLAUDE_CODE_SESSION_ID)
regatta attribution add proj-b --path 'proj-a/.claude/worktrees/topic' --why 'lean repo, proj-b work'
regatta attribution list
```

`add` exits 2, with one line, for a PROJECT that is no folder holding `.git` under the projects folder,
for a `--path` given as an absolute, `~` or `./` path outside it (stored relative when inside), for no
session to attribute, and when attribution is off. A `path` row has no time bound: it also counts a
later session in that folder.

A reader asks `common.attribution(session, cwd, root=None)`: the project, or `None`. It reads the
file once per process; a line that is no row is skipped with one warning on stderr. `crew-report`'s
weekly report uses it; a new reader of per-project time or cost goes through it, never its own copy.

## Builder row names

`common.BUILDER_ROWS` maps vendor keys to fleet row suffixes: `codex` → `-gpt`, `antigravity` → `-agy`,
and `claude` → reserved `-cc`. `builder_row(base, vendor)` makes a new name; `split_builder_row(row)` returns
`(base, vendor)` and accepts `-codex` and `-antigravity` too. `BUILDER_SUFFIXES` lists all accepted suffixes.
Hyphenated suffixes are reserved: `buildbox-codex` is a builder row, while `codex` and `mycodex` are plain hosts
(the split returns vendor `None`). Exactly one suffix is removed. Vendor keys, feature names and Unix users keep
their names. The table is defined in `hooks/login_road.py`, which imports no config, so `account-tokens` and
node setup's bundle (sent before the receiver has a core checkout) read it without `common`.

## Session names

A session a launcher starts is named `<verb>-<topic>`, so a list of runs reads as a list of jobs:
`build-queue-rank`, `design-evolve`, `finish-vendor-hooks-names`, `steer-regatta`. The verb says
which agent runs it or what it is for; `regatta session-name --verbs` lists them (build, design,
finish, steer, work, probe, see, sound, evolve, merge, fix: a bug's run, its brief carrying an `Issue:` line). The name fits a soft cap, 27 characters by default
(`Regatta: arm yard remaining`): whole words go from the end first, and the verb and the topic's first
word always stay whole. A session the owner works in keeps `<repo>: <topic>`, whole: dispatch-rc ties a
pickup window to its session by that name, so it must stay unique in its repo.

```bash
regatta session-name build principal-council-fences      # build-principal-council
regatta session-name --lead work "finish · vendor-hooks"  # finish-vendor-hooks: a name that leads with a verb keeps it
```

`regatta/session-name-max` in the config dir sets the cap; a value under 12, or not a number, is one
stderr line and the default. A launcher names a session through `common.session_name(verb, topic)`,
never its own format; an agent that names one (`/rename`, `--name`) follows the same shape and cap.
A dispatched run opens no Remote Control session of its own; its window keeps the whole topic,
`run · <topic> · <repo>`. The skipper's Remote Control name stays `skipper · <scope>`, which asks are addressed to.

A launcher also uses `common.session_launch_env(base, ...)` to reset inherited session identity and set
`SESSIONPIPE_LAUNCHED_BY` for sessionpipe 0.10.0+. `common.session_launched_by(harness, id)` builds the
`<harness>:<id>` value: IDs take 1–128 ASCII letters, digits or `._:-`. Pass the known child's harness and ID
to omit self-links, and `subagent=True` for a subagent (whose native parent supplies its lineage).
`common.session_launch_env_into(root, base)` also omits a launcher whose id would leave a confidential scope.
With no known caller the variable is absent. Never reuse the caller's inherited value: it names an earlier
launcher. Queue and peer transports carry an explicitly captured value until the actual process starts.

## Scope publishing

`common.scope_sheep(path, reg=None)` reads the publishing policy the owner set by hand on a confidential
scope (`scopes set <scope> --sheep-publish … --sheep-team …`): `{"publish": "pages" | "status" | "all", "team": "<slug>"}`,
or `None`, which writes nothing to spacesheep. It infers no Team from a path's spelling: git names the main
checkout of the file the OS opens (a link is its target, a relative path the cwd's file), the registry's keys
whose folder is that checkout are the repository, and the core's entry rule over every scope judges those keys,
so a glob takes configured keys only, never a folder on disk. It answers the one confidential scope that takes
them and carries a valid block; anything else is `None`: a missing path, no key, keys the scopes place
differently, two confidential takers (an open umbrella hides none), a taker of the checkout's own key or the
file's path as given that is not that scope, a toplevel none of the checkout's worktrees (a `.git` link or `gitdir:`
file elsewhere), a guarded name in a key or a file or checkout at or under a guarded folder (`transcripts`
always), a guarded list that does not read (a registry `guarded` that is no list of names too), a hard-linked file, a submodule or a path outside git, and a torn
registry (one read; `reg` may pass that snapshot). It never raises and returns a copy. Why the rule is this
narrow: `docs/sheep-scope-rule-2026-11-07.md`. Wharf's `scopes set` writes the policy.

`pages` permits Course pages in that Team. `all` also opens the scope's session reporting on every
host holding its repos, using the existing sessions sink without Team routing. `scope_sessions(scope)`
says what a scope's sessions send: `all`; `status` for no block, `pages` or `status` (keel's gate sends a
Claude Code session's state, never its transcript; `status` names the default explicitly); `none` for an
invalid block. Session-tab control folders and Talk nudges share `confidential_roots(sessions=True)`,
which fences every scope but `all`; the gate's full drop, audit and forget-private read
`sessions="dark"`, which passes the status scopes too (a core before it reads it as `True`: everything
fenced). Any other closed confidential scope taking a repo keeps it fenced. Guarded names,
`transcripts`, secrets and unread policy still fence sessions. The default roots, page mirrors and
the shared board retain the confidential fence; Course pages still use `scope_sheep`'s Team.

## Scope yards

One rule governs which host may be a scope's yard: **any host that has access to the scope may be its yard,
confidential or not, Mac or node.** One function enforces it — `common.scope_yard_allowed(scope, host, reg=…)` —
called by `scopes set --yard`, `scopes configure`, `scopes check`, `regatta check`, `helm send`, `helm charter`,
`helm yard-on`, `wharf apply --yard` and the tick (`helmlib.yard_hosts`, `adoptlib`, `typedask`):

- **Dedicated node isolation:** a node bound to another scope on this host (`wharf-runs/nodes/<name>/scope`,
  `wharf-runs/node/scope`, or an older render's `node/clones` on the host named `<scope>-agent`), and a confidential
  scope's `<scope>-agent`, by its name whatever a folder says, is refused for every other scope,
  even when listed in `lighthouse/hosts` or `berths`. A node folder with no `ssh` key is never counted as a shared
  node and refuses as a yard.
- **Builder rows:** `<host>-gpt`, `<host>-agy` or `<host>-cc` is a vendor login on a host, not a host: never a yard, though
  `berths` and `wharf-runs/features` list it.
- **Explicit `berths`:** when a scope lists `berths`, any host in `berths` (case-blind) has access; `[]` or a
  malformed value admits none.
- **Berthless confidential scope:** never inherits the fleet (`repo_host_policy`); only its own dedicated node told
  here or a host in its anchor repo's explicit `hosts` list has access.
- **Berthless open scope:** inherits the fleet (`scope-only-berths`); any host not dedicated to another scope has
  access (`require_known=True` at `scopes set` and `regatta check` also requires a known fleet host so typos fail;
  `regatta check` prints a note instead for an `-agent` yard no folder on this host gives).

Transport stays separate from access: once the rule admits a yard, `helm send` resolves its ssh alias from a named
node folder's `ssh` first (refusing a folder without `ssh`), then `wharf-runs/node/agent-ssh` for the shared node
this host drives (never `wharf-runs/node/ssh`, the Incus host's), then `wharf-runs/ssh` and harness peers (never a
node for a confidential scope or repo: only the node's own keys name it). When
sending a repo, `helm send` checks access for the named scope and every confidential scope taking that repo (an open
umbrella taking the repo does not refuse a confidential scope's send to its own yard).

A scope's `"pass_road": "queue"` moves its weekly pass off the yard: any of its hosts may run it, under a claim
(`common.pass_road`; aurora's README). Absent or null is the yard's road, and any other word starts no pass at all.

## The Antigravity kit

For a person who works in Antigravity and has no Regatta: atlas's `linked-notes` with `/remember` and `/recall`, lighthouse's
`agy-proof`, one always-on rule, Spacesheep and, in a release made with `--reader`, imessage-rig behind a window. `templates/agy/README.md` is what that person reads, and ships in the release.

- **A release** holds the files `templates/agy/release.txt` lists (with `--reader`, `release-reader.txt`'s too) and no other, taken from Git's objects at one revision.
  `SHA256SUMS` covers every file and is signed with `ssh-keygen -Y sign -n agy-kit`, so a Mac's own `ssh-keygen` and `shasum` can check it before
  anything of it runs. The person gets the key by another road; the kit pins it at the first install and refuses any other.
- **Whole or not at all.** A missing or unlisted file, a link, a path out of the folder, a changed byte or an older version
  refuses the release before a file is written. A new one is staged, verified again and switched to by one rename; the one before
  it stays for `agy-kit rollback`. An upgrade
  or a rollback killed at any point leaves the old release current or the new one, each with its own way back.
- **What is a person's stays theirs.** The kit replaces a file only while it holds what the kit wrote. `remove` leaves notes,
  the Spacesheep sign-in and the trial's records. `/sheep` brings itself up to date, so one the kit put there and that still carries
  the package's mark counts as the kit's. A move of the pin keeps what the person set on the MCP entry, an off switch included.
- **Nothing comes in from the environment.** The kit's paths are fixed, and its launchers pass on a short list of variables, the
  marks of an unattended run among them.
- **Spacesheep** is pinned by version, tarball digest and tree digest (`SHEEP_PIN`; the three move together). Its own installer
  runs in a scratch home folder, without the three official skills, whose install would also start a daily refresh. The kit takes the MCP
  entry and `/sheep` it made there, so no other tool's file is within its reach. The text of `/sheep` is fetched from
  spacesheep.dev and is not pinned. The launcher refuses the commands that would install, update, connect or disconnect other tools,
  report sessions or leave a background job behind.
- **Messages** are read by an app of their own, `Regatta Messages`, so that Full Disk Access goes to nothing else: a grant to a terminal, Python
  or Antigravity reaches whatever they start. `agy-kit messages on` seals the rig, the core it needs and the kit's registry into one program
  (`imessage-rig/window/`), compiles and signs it on that Mac and starts its self-test. The app runs Apple's Python, from a root-owned path, on
  that sealed text: it loads nothing else from disk but Python's own library. Each command asks in a window before a store is opened, `self` too, takes at most 50 rows and
  answers in that window; the caller gets one fixed line. It refuses while the kit's `wharf/repos.json` is gone or edited, since a missing one means open,
  and goes by the copy sealed in it. In its own two folders it follows no link, it reads no other setting, and it starts no other program: each would lend its access to whoever put it there.
  Those folders lie in `.config` and `.local/state`, which may be links themselves.
  macOS ties the access to the exact build: a changed reader is built again and asks for it again, an unchanged one keeps it.
- **`--check` opens no note**: `linked-notes check` does, and the kit names that command instead of running it.

**Making a release** is a person's, at a Mac, in a terminal. `regatta agy-release REV VERSION OUT --repo <a clone of the public
repository>` writes the files. `regatta agy-rehearse OUT` then installs them in two empty homes, one after the other at the same path, and
upgrades each to the same files under the next number, rolls that back, upgrades again and removes the kit. Each home holds planted files the kit must not open (another configuration, keys,
notes, a Messages store), with a random word of its own in every one and in the variables around each command. It passes when no planted file
was read (by its access time; a release with the reader has it built and self-tested in both homes, with no window and no store), no word came out in the output or in a written file, nothing but a person's own steps stayed `owed`,
a rollback left what the older release had put in, a removal left the notes and nothing else of the kit's, and both
homes hold the same byte for byte after each part. The notes, Spacesheep's own folder, the home's `Library` and the temp folder are searched for
the words and not compared. What is not planted, is found by another way than `HOME` or is written elsewhere on the Mac is not watched, and of the notes tool only `register`, `check`,
`projects` and `recall` are run. It needs
Node 20, the network and, for the reader, Apple's command line tools, as the kit does: exit 2 says that this host lacks something, exit 1 that the release failed. An access time does not
say who read, and a Spacesheep service or a package registry that is down, or a disk that fills, looks like a fault of the release, so run a failure
again before blaming it. It signs its copy with a key made for the run, so it comes before the release key is used.

Then sign with the command `agy-release` printed, pack with `COPYFILE_DISABLE=1 tar -czf <name>.tgz <folder>` (a Mac's `tar` else may add files
the kit refuses) and publish. `{ printf 'agy-kit '; cat <the key>.pub; } > release-key` makes the file a person gets of the key. Download the release again as
anyone would, compare its `SHA256SUMS` with the one signed, and run `regatta agy-rehearse <the unpacked download> --signer release-key` before
anyone is told of it. For a later release run `agy-rehearse OLDER NEWER` as well, which tries the
real upgrade and not NEWER's first install, both unsigned: `agy-release` gives the older one's bytes again. A release with the Messages reader is made with
`--reader`, and so is each one after it: without the flag an upgrade takes the reader out. The output says which it made.

## Check

`bash modules/regatta/tests/check.sh` — scratch paths only; it runs `tests/flare.sh` and
`tests/attribution.sh` too (a stand-in `gh`, nothing reaches GitHub), and `tests/agy-kit.sh` (the kit and its rehearsal, on stand-ins for macOS, Apple's compiler, curl, Node and
the Spacesheep package; on a Mac with Apple's command line tools it also builds and self-tests the real reader app). With `AGY_KIT_SPACESHEEP_TGZ` naming the pinned npm tarball, that last one also runs the package itself,
against a server on loopback: run it so when the pin moves.

## Without GitHub

The core reads each repo's forge with `common.forge(repo)`: `none` (no remote), `git` (any plain
git remote) or `github`. `.claude/workflow.json`'s `"forge"` key on main's committed copy sets it, else
the registry entry's `forge`, else detection (no origin: `none`; a github.com origin: `github`, whatever
a setting says; any other: `git`). The checkpoint, sync, `pr`, keel's line, helloworld and ci-provider
ask it before they call GitHub (hookwatch keeps a copy of its reading, as it loads no core); dispatch, pickup and the lander still go by the
origin's GitHub slug until github-optional S4.

## GitHub's REST limit

`common.api()` and wharf-runs' ghpoll REST road keep best-effort reply counts in
`regatta/gh-calls/<uid>/calls.sqlite3` in the user's cache folder, beside the ETag bodies below (`REGATTA_GH_CALLS_DIR`
names another folder for one process or a suite; it must be the user's alone, 0700, or nothing is recorded). `regatta gh-calls` reads the current windows in full
and names each earlier one it still keeps, a line each;
`regatta gh-calls --hour RESET` reads the window whose `X-RateLimit-Reset` epoch the report prints.
Each resource/window lists programs and routes by counted replies, then free replies, largest first,
with their total, the last observed `X-RateLimit-Used`, and the difference (`unseen`, clamped at zero).
GraphQL replies already sent through `common.api()` are recorded too; their Used value is points,
so the report prints it beside the reply count without inferring an unseen count.
This is this Unix user's view on this machine; multiple credentials may contribute, and calls outside the
two readers remain unseen. A window is GitHub's reset time, which need not be a wall-clock hour boundary.

The core owns the recorder and read-only command because both API readers share it. Only the reset,
resource, Used, program basename with a known plain verb, placeholder route, counted/free totals and
observation time are stored. Queries and bodies never reach the record; owners, repos, ids, SHAs and
whole branch/ref/content tails become placeholders. Unknown routes lose their tail too, including
for confidential repositories. A 304 or a rate-limit refusal with zero remaining allowance is free, GraphQL's
(a 200 whose `errors` name the limit) included.
A permission 403 that consumes the last allowance is counted: the error message is classified in memory,
and only the resulting flag reaches the recorder. Counts with
missing or malformed rate headers are dropped. Writes prune resets older than 48 hours, reuse freed
pages, cap the database at about 2 MiB, wait at most 20 ms for each lock and never for the disk; a full, busy or
unwritable record drops the observation, and a damaged one (a power cut can tear it) is removed so that the next
reply starts a new one. The report opens the database read-only, waits up to two seconds for a writer, says so and
exits 1 when it cannot read the record, and makes no API call.

`common.api`, the core's one REST caller, makes a GET of an open registry repo conditional on the ETag of its
last answer (gh-etag, 2026-12-10). GitHub answers an unchanged resource with 304, which costs nothing of a login's
5,000 calls an hour, and the core reads it as the kept body. The bodies stay in the user's cache folder (Library/Caches
in the home folder on a Mac, `$XDG_CACHE_HOME` or .cache in the home folder elsewhere), under `regatta/gh-etag`, in a
folder only that user may read; a confidential scope's repo is never cached. The config key `regatta/gh-etag` reading
`off` turns it off; `REGATTA_GH_ETAG=0` does too, for one process.

A POST that speaks on GitHub (a new issue, a comment on an issue or pull request, a review or a review comment)
goes out as the registry's `machine_account` where this host holds its login, in git's credential file or as a
second gh account, and the machine may push to the repo (machine-voice, 2026-12-14): automated replies read as the
machine's, not the owner's. A token the caller passes other than this host's usual one, a `GH_TOKEN` or `GITHUB_TOKEN` in the environment, and every other request keep theirs; a POST
the machine is refused or rate-limited goes out once more with the usual token. On a host whose usual login is not the
machine (the owner's Mac), add the machine as a second gh account only: `token()` takes the first github.com line of
git's credential file, so a machine line there would make every call the machine's. `gh auth login` makes the account
it adds the active one, which `token()` then reads, so switch back to the usual login after it (`gh auth switch
--user <usual login>`).
