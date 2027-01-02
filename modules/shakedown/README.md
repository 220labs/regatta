# shakedown

End-to-end verification of Regatta: one scenario set run across a nightly guest from zero, live builders, and an isolated environment.

## Commands

```bash
shakedown list [--target node|live|env] [--json]
shakedown report [--target node|live|env] [--run ID] [--json]
shakedown provision [--node NAME] [--tree REF] [--dry-run]
shakedown run [--target node|live|env] [--only a,b] [--keep] [--reuse] [--tree REF] [--node NAME] [--wall-min N] [--night-max USD] [--mem-floor-mib N] [--out DIR] [--fixture FILE] [--dry-run]
shakedown drop [--node NAME] [--dry-run]
shakedown seed [--state-dir DIR] [--dry-run]
shakedown scratch-pr [--state-dir DIR] [--dry-run]
shakedown env render --spec FILE --out NEW_DIR [--wordlist FILE]
shakedown env build [--hosts N] [--tree REF] [--wordlist FILE] [--dry-run]
shakedown env check [--owed [--hosts N]] [--json]
shakedown env drop [--dry-run]
```

`env render` writes `overlay/` and `vault/` locally, without GitHub or hosts. Its JSON spec has
exactly these fields (the names are invented, for reading only: they become the environment's own private words,
so a real spec picks names no published file holds):

```json
{"owner":"trial-org","node":"trial-node","logins":["acct-a"],"granted_at":"2026-12-20T00:00:00Z","night_max":1.5,"week_max":7}
```

`night_max` is the run's USD ceiling; `week_max` is each login's percentage ceiling (0 < value ≤ 100),
rendered as both the soft and the hard week bar, with account's drain line off, so neither pace nor drain lifts it.
The render takes the templates git tracks and scans every output file's content and path with helloworld's publisher scan, without exemptions,
using the controller's configured private word list (or `--wordlist`). An absent list or a finding refuses
before output is written. That list stays on the controller; the output holds invented environment words
only. The destination must be new. Local rendering is permitted unattended.

The registry names `skiff`, `overlay` and `vault` in one open scope, with the organization's `logbook` for
issues and the queue. `env build` makes these and `regatta` and `twin` from its ledger. Clone the rendered trees
as `projects/overlay` and `projects/vault` on the host, beside `projects/regatta`. The overlay's
`bootstrap.sh --config` writes explicit values, a plain local login walk, tenancy, budgets and a ratio of 1;
it closes `queue-repos` before changing the queue home, and a later pass on the same queue home keeps what bring-up
opened. Bring-up opens the skiff after stale probes are cancelled.
`--hooks` wires the default, selected and walked Claude homes, preferring the tested modules' manifests,
and, in an environment, copies its three synthetic rules into each login's `rules` with a manifest, so a rule the
overlay drops leaves at the next `--hooks` (a login's own file under another name stays) (S3's plain node gets none). In an environment `--config` writes the
landing switch once per grant, so a disarm holds over later passes. Portable login home names expand on the host; walked homes must stay
under that host's home folder. Existing local walks and sign-ins are preserved.

`bootstrap.sh --schedule` is an attended setup step: it delegates the sweep, ask poll, backlog, lookout watch
and usage sampler to their module installers, plus an optional configured transcript mirror. It schedules
health's daily pass through clock and its systemd shim off a Mac. It refuses a tree without wharf-runs' `clock`,
which the public file set does not carry yet. Installer failures stop setup. The backlog
and lookout remain unarmed; S26 adds the jobs that still need Linux support and arms the environment's jobs.
`--check` returns the real `regatta check` verdict under the host's own config dir. The vault starts with an
invented profile and empty bulletin, memory, dreams, ideas, log and reports, with their paths in `in_place`.

## An environment of its own

`env build --hosts 0` makes the namespace: six private repositories in a GitHub organization the owner opened for it,
through wharf's `github-repo --owner`, under the organization's token alone. `regatta` is the tested commit with its
history, packed from this checkout into a mirror in the state folder; `overlay` and `vault` are one render, kept;
`skiff` is the seed; `logbook` and `twin` hold a README. `--dry-run` prints all eight phases, the owner's hand steps
and the bill.

The ledger, `<state>/env/ledger.json`, lists what was made. Each phase ends `ok`, `made`, `owed` (a hand step is missing)
or `FAIL`; run the same line again to resume, `--hosts` included: a bare `env build` asks for two hosts. A resume keeps the ledger's commit wherever `main` has moved to, and makes
nothing twice. A repository the ledger did not make is never pushed to, whatever its name. Before anything is made, the
organization's credential must be refused on production's own private repositories (the queue's home, the logbook, this
checkout's origin), each read first with the controller's own, since a 404 on a mistyped name proves nothing. A public
one is skipped, as any credential reads it; an address that names no github.com repository stops the build. So does a git
`insteadOf` rule, an `http.extraHeader` or a `.netrc` entry for github.com that would send the push past the organization's
token, under a credential of this login's.

`env check` reads the environment back and writes nothing outside the state folder (its reach folders, and the logs and
token cache gcloud keeps under `<state>/env/gcloud`), so any caller may run it: each repository by its id, the
twins of production's surfaces a namespace and its hosts hold, and the fence both ways. A row it cannot read, or that rests on one, is
blocked: never green, never red. So is one that rests on a command a host did not finish in time; a tool missing there is red.
`env check --owed` lists the hand steps alone, from the controller's config and vault, without the network (`--json`:
as rows; `--hosts` goes with it alone).

With hosts (`--hosts N`, two by default) three phases follow the namespace, each host in turn, by `bin/shakedown_hosts.py`:

1. **hosts**: `yard-node add --role shakedown`, then `launch --node` on Google Cloud, in the environment's own project. The
   ledger names the host before the provider is asked. A launch that was cut is dropped by yard-node's own marks and made
   again; an instance of that name the ledger did not make stops the build, untouched.
2. **up**: the organization's token and the Claude token logins are delivered, over host keys the provider vouched for
   (`yard-node` pins them; a host with none gets no token), then `yard-node up`: its clones need the one, `up` the other.
3. **logins**: the organization's token and each login are delivered again, now that the host holds the core that wires a
   login dir.

A build that asks for fewer hosts than stand lets go of each surplus one that was never brought up, or is gone from the
project, and says so; one that is up stays. `--hosts 0` over a ledger that holds hosts runs that phase alone. A host's sign-in disk outlives it, in its own zone: after `env-zone` changed,
the build stops, `owed`, until that disk is deleted by hand (it prints the command) or the zone is set back. A zone the
project does not list is refused before any host has a row. A host that stands keeps the machine, boot disk, zone, project
and controller address it was launched with: where a key says otherwise now, the build warns, naming the key and both
values, and goes on. To apply it, delete the instance and build again, or `env drop`. While the host's sign-in disk stands
in the old zone, that host is not made in a new one: where no sign-in on it is wanted, delete the disk by hand too.

All of it runs under `<state>/env/`: its config dir, one reach folder per host, an ssh key and a gcloud folder signed in
with the project's service account key. gcloud keeps that key in `<state>/env/gcloud`, private to this login, until
`env drop` removes the folder: never sync or share the state folder. A build with hosts refuses one whose path holds a space
or another character ssh cannot dial with. The controller's own config, ssh config and
gcloud account are never written, nor read for a host beyond the keys below. A project that one of production's node
folders names, or that its build nodes' templates use, is refused. `env check` then proves six more twins on every host the ledger holds (`regatta check`, the
credentials it keeps, the queue's home, the provider's word that it runs, the logins, and node-up's tidy pass, whose
repositories must all be the organization's); a host that does not answer is blocked, a wrong answer red. `builder-host check`
is shown beside them and counts for nothing until test-env S23 signs the builders in.

`run --target env` drives the first host as the build left it: the three smokes, on the environment's `skiff` and its
logbook's queue. It launches and drops nothing, holds the ledger's lock, and refuses `--node`, `--keep`, `--reuse` and a
`--tree` other than the built commit (`main` too, once it has moved). A build road is blocked there until S23.

`env drop` drops the hosts first, each read back from the provider, and keeps their sign-in disks (`<host>-signins`, each
named, those of a host a build let go too); each is tried, on the project's key alone, and one that does not go keeps every repository. It then deletes the repositories the ledger made, by id, and
the state folder; the ledger's copy stays in
`<state>/env-ledgers/`. It reads the ledger alone, never today's config, for what to delete (where the token is kept is
today's key), and reads each delete back. A repository GitHub will not let it delete is `owed` and keeps the ledger; so
does a drop where every read is a 404 and nothing shows the organization is still readable. One that reads 404 while
others read is taken as deleted, and named.

The render's names are the environment's own: logins are `<org>-login-N`, since the publish scan holds the controller's
labels, and the ledger's `logins` maps each to the label it stands for. A build over a standing ledger refuses other
labels in `shakedown/logins`: set the key back, or `env drop` and build again.

## Scenarios

Each scenario is a single Python file under `scenarios/` named `NN-name.py` defining:

- `NEEDS`: scenario names that must finish `green` first
- `TIMEOUT_MIN`: maximum minutes `expect` may stay false before the scenario is `red` (wall-clock minutes since `expect` began, whatever `SHAKEDOWN_POLL_SECONDS` is; a stand-in run counts one poll as a minute)
- `SPENDS`: vendor logins spent (`claude`, `codex`, `agy`), empty for smokes
- `TARGETS`: targets where the scenario runs (`node`, `live`, `env`)
- `drive(node, run)`: commands driven on the target; its return value is never the verdict
- `expect(truth, run)`: list of `(what, got, want)` rows read from ground truth only

`TARGETS` must name at least one known target, without duplicates. `WHY_NOT` gives a nonempty reason for each omitted target, and only those targets. The three build roads run everywhere; `provision`, `queue`, `file`, `lane-switch`, `nightly` and `desk` can never run on `live`. An explicit `--only` naming an unsupported scenario refuses before driving anything.

The first three smokes (no model):

- `provision`: launches and brings up the guest; checks the guest's `RUNNING` state from the hypervisor and zero `FAIL` lines from `up`.
- `install`: checks `regatta check`'s exit on the node and that every hook file in the tree under test is wired on the node.
- `queue`: toggles the node's builds lane, puts and cancels a probe entry, and checks the skiff queue ref's `put` -> `removed` moves, zero entries left, and zero skiff entries on the live queue ref.

The three shared build scenarios, `build-claude`, `build-codex` and `build-agy`, call the driver's `seed_build(road, run)` then `start_build(road, run)`. Their `expect` calls `truth.landed(road, run)` for ground-truth rows about the merged pull request and expected files. They name no host, repository or target. `NEEDS` is empty because preparation belongs to each target: the live target starts from a seeded step and has no provision or design scenario.

## Targets

`--target` defaults to `node`. Each adapter lives in `targets/<name>.py`; its `run(args, selected, state, cli)` owns setup, repository selection, truth readers and the red's destination. `node.py` wraps the existing guest adapters and memory/cleanup behavior. Its real build methods stay blocked until S5 (Claude) and S9 (vendors). A bare node run leaves those roads out (`ROADS_BUILT` in `targets/node.py` names the built ones); a typed `--only` runs one, blocked. The `live` adapter runs production builds in the canary slots; `env` runs the smokes on the environment's first host. `list` and `report` work for all three now.

`--fixture` explicitly selects offline stand-ins, so all three targets and build roads can be tested before those adapters ship. Its command table answers `seed-build <road>` and `start-build <road>`; its truth table holds `build.<road>.merged` and `build.<road>.file`. Successful command output never proves a landing. Fixture reports carry `stand_in: true` and a visible stand-in label; latest reports retain that label. Automated readers must skip these records.

Reports carry the target, `shakedown/<target>` status context and red destination. Bug IDs carry `sd-n-`, `sd-l-` or `sd-e-`; filing bugs and publishing statuses join in S7. Node history keeps its existing `<state>/runs/<ID>` path; live and env use `<state>/targets/<target>/runs/<ID>`. `report --target` selects that target's latest or named run; `report --file` verifies the target using the JSON report (beside a Markdown report); a Markdown report kept alone prints unverified unless `--target` is typed.

## Verdicts and bounds

Three verdicts and no fourth:

- `green`: every row in `expect` held before `TIMEOUT_MIN`
- `red`: `drive` raised an execution error, an `expect` row still failed at `TIMEOUT_MIN`, or `expect` could not read the node or the tree under test (an invalid `hooks.json`, an unreadable queue entry); any other exception in `expect` is shakedown's own (exit 4)
- `blocked`: an unmet `NEEDS` prerequisite, a `Blocked` condition (e.g. a login out of its week or a silent vendor), a `Transport` error (lost node or hypervisor), host available memory below the 2 GiB floor (the run's own guest stopped, never one an earlier `--keep` run left; a guest whose stop fails twice is dropped, even under `--keep`), or a breached wall limit or `shakedown/night-max` cost ceiling (guest dropped), a guest of the node's name already standing when `provision` launches (read from the hypervisor before the launch; an earlier `--keep` run's: `shakedown drop` it or run with `--reuse`), or a run stopped by Ctrl-C or SIGTERM (the scenarios left are blocked, the queue smoke cancels its probe, the guest is dropped unless `--keep`, and the report is written; a SIGTERM once the scenarios end waits for the drop). Blocked scenarios file nothing. The report's Minutes column counts each scenario from its start, `drive` included.

## Exit codes

- `0`: all selected scenarios `green` (or read-only / `--dry-run` succeeded)
- `1`: at least one scenario finished `red`
- `2`: refused (e.g. unattended caller, invalid arguments or config)
- `3`: no scenario `red`, at least one `blocked`
- `4`: could not tell: shakedown itself failed (its traceback on stderr; mid-run, the scenarios left are blocked, the guest is dropped and the report is written first) or was interrupted outside a run (Ctrl-C before a guest or while the report is written; a SIGTERM there waits for the report); never `1`, which would read as a red

## Safety and config

Write verbs (`provision`, `run`, `drop`, `seed`, `scratch-pr`, `env build`, `env drop`) refuse any caller carrying `CLAUDE_UNATTENDED`, `REGATTA_UNATTENDED`, or `AUTOFINISH_CALLER_UNATTENDED` unless `--dry-run` is passed. All per-run SSH configuration and trial config keys live per node under the shakedown state folder (`<state>/nodes/<NAME>/`, where `<state>` is `--state-dir`, else `SHAKEDOWN_STATE`, else `$REGATTA_STATE/shakedown`, else the home folder's `.local/state/regatta/shakedown`), never the live config dir or SSH config; a drop removes its own node's folder alone.

Provision sends the full tested commit to the guest's bare `origins/regatta.git`, installs a synthetic folder overlay,
and delivers only the selected Claude token logins and the skiff's narrow GitHub token. The token reaches the guest's
`regatta/.env` (0600) through SSH stdin; it is never saved on the controller. Seven hook lists wire every Claude home,
preferring each tested module's own manifest. The overlay writes a skiff-only registry, queue home and logbook, and the
standing landing switch granted for the two synthetic skiffs.

`seed` pushes the bundled `skiff/` to an empty repository, refusing to reset an existing one. `scratch-pr` creates a draft,
readies and rebase-merges it, and reads its merged state back. A run pushes its own probe branch and brief before the
queue smoke; stale probes must be cancelled with confirmation before the builds lane reopens.
Repository eligibility stays closed through node-up, so a sweep started by the queue-home key cannot claim a stale probe.

Config keys under `REGATTA_CONFIG/shakedown/`:

- `hypervisor`: SSH alias of the hypervisor host
- `node`: guest name (default `shakedown-1`)
- `repo`: skiff repository (`owner/name`)
- `logins`: enabled Claude token login labels from the controller's account walk, one word per line
- `token-secret`: account-tokens secret spec for the skiff token (default `shakedown.env:GH_TOKEN`)
- `provider`: guest provider (default `incus`), written into the trial node folder for S1's launch
- `size`: guest size (default `4 4GiB 40GiB`), written into the trial node folder for S1's launch
- `wall-min`: run wall-clock limit in minutes (default `120`)
- `night-max`: optional maximum run spend in USD (a live run reads no spend yet: S5's first spending scenario brings the read)
- `mem-floor-mib`: host available memory floor in MiB (default `2048`)

The environment's own keys, beside `logins` (whose labels it maps) and, for a host, `env-project` and `env-space`:

- `env-org`: its GitHub organization, lower case; one that production's registry, queue home, logbook or origin names is refused
- `env-token-secret`, `env-space-secret`, `env-project-secret`: where the vault keeps its three credentials (default
  `shakedown-env.env:GH_TOKEN`, `:SPACESHEEP_KEY`, `:PROJECT_KEY`), as `<file>:<KEY>` or a file name with its suffix;
  any other value is refused unshown. A service account key is kept as one line of base64
- `env-node`: its first host's name (default `<org>-1`)
- `env-project`: the Google Cloud project its hosts run in, one of its own; `env-project-secret` (`<file>:<KEY>`) is where its
  service account key is kept, as one line of base64
- `env-controller`: this controller's public IPv4 address as a `/32`, the only one a host lets in over ssh
- `env-zone`, `env-machine`, `env-boot`: where a host runs, its type and its boot disk (defaults in `settings/env-manifest.json`)
- `env-max`: the run's USD ceiling (default `night-max`, else 30)
- `env-week-max`: each login's week, percent (default 10)

## Live builds and the fence

`shakedown run --target live` tests main through production's queue. It never provisions a node or edits a host's config. The owner writes `shakedown/live-rows`: one `SSH_ROW ROAD` per line (`claude`, `codex`, `agy`), up to six distinct rows. Order selects `canary/slot-1.py` through `slot-6.py`; retain that order between runs. Slots and their three invariant cases stay off the publish allowlist.

The two smokes read each row's start floor, which must be `low`, and CLI version. Vendor rows also run `builder-host check` and `probe` without a model; Claude rows use `regatta check` because builder-host has no Claude vendor. The report retains those outputs and the actual build claim from the queue's build history, separately from the landing host.

A setup check's exit 1 is red and retains its stdout and stderr in the smoke report; SSH failures remain blocked. The validated config reader preserves each live row's line and slot order.

A build seeds a brief with `Task: canary`, naming its one slot and forbidding CHANGELOG lines and learnings. It dispatches at low priority: vendor roads use `--harness` and `--pin ROW --why "canary: …"`, whose `canary` id this module declares in `settings/pin-reasons.json` for canary branches alone (wharf-runs' pin check reads a module's own declarations beside the owner's `wharf-runs/pin-reasons`, so the pin needs no host line); Claude uses `--on ROW`, which allows another eligible host to claim it, plus `--model sonnet --model-why …` to keep the builder rotation on Claude for this test. An open canary PR for a slot or a start floor above low blocks the build before seeding. Each shared scenario gets a separate `rN-<scenario>` result for each matching row, so a blocked row does not suppress another row on its road; a missing road is blocked. Live accepts main alone, with no node, keep or reuse flags. `night-max` is refused until a live spending reader exists; the wall limit uses `wall-min`.

Ground truth reads the merged PR, its confined diff, the slot's expected bytes on main, build claims and fallback evidence, and waits for the landing’s queue entry to settle before calling a build green. A vendor fallback is red at once and cancelled by branch. A merged diff outside the slot stops further builds. Cleanup runs on completion, wall limit and interruption: it cancels queued branches as the dispatcher and closes the run's open PRs. Claimed entries stay their host's to clear and are red in the report. Cleanup failures are visible reds. A real live run is the owner's S16 action; in an agent session use `--dry-run` only.

The seed includes the exact source bytes required by the landing reader. Each build records its scheduled peer before dispatch, so cleanup also cancels that peer's pending branch job when the queue is still empty, requiring a cancellation receipt. A proved vendor build in the `claude/shakedown/` canary namespace releases its builder pin when the queue converts it to a finish; ordinary typed pins and any explicit landing pin retain their meaning.

`shakedown fence .` is a required check-line command. With `GITHUB_HEAD_REF` and `GITHUB_BASE_REF`, it reads the detached PR merge's first parent as its base. A `canary-N-…` topic may change only slot N and `tests/test_slot-N.py`, at most 80 added plus deleted lines. Its dated seed brief, review and blueprint are exempt from the count. Other topics may change existing slots only with a fence edit or removal of the whole canary folder. Pushes and nightlies have no PR base and pass. This catches accidents; the live truth reader also checks the merged diff. Status publishing and the scheduled triggers belong to S7/S17.

The local contract guards this command on the fence implementation's presence so unattended checks of older branches can pass. PR CI retains its module-presence guard alone: an installed module must provide and pass the fence.
