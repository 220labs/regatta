# shakedown

End-to-end verification of Regatta: one scenario set run across a nightly guest from zero, live builders, and an isolated environment.

## Commands

```bash
shakedown list [--json]
shakedown report [--run ID] [--json]
shakedown provision [--node NAME] [--tree REF] [--dry-run]
shakedown run [--only a,b] [--keep] [--reuse] [--tree REF] [--node NAME] [--wall-min N] [--night-max USD] [--mem-floor-mib N] [--out DIR] [--fixture FILE] [--dry-run]
shakedown drop [--node NAME] [--dry-run]
```

## Scenarios

Each scenario is a single Python file under `scenarios/` named `NN-name.py` defining:

- `NEEDS`: scenario names that must finish `green` first
- `TIMEOUT_MIN`: maximum minutes `expect` may stay false before the scenario is `red` (wall-clock minutes since `expect` began, whatever `SHAKEDOWN_POLL_SECONDS` is; a stand-in run counts one poll as a minute)
- `SPENDS`: vendor logins spent (`claude`, `codex`, `agy`), empty for smokes
- `TARGETS`: targets where the scenario runs (`node`, `live`, `env`)
- `drive(node, run)`: commands driven on the target; its return value is never the verdict
- `expect(truth, run)`: list of `(what, got, want)` rows read from ground truth only

The first three smokes (no model):

- `provision`: launches and brings up the guest; checks the guest's `RUNNING` state from the hypervisor and zero `FAIL` lines from `up`.
- `install`: checks `regatta check`'s exit on the node and that every hook file in the tree under test is wired on the node.
- `queue`: toggles the node's builds lane, puts and cancels a probe entry, and checks the skiff queue ref's `put` -> `removed` moves, zero entries left, and zero skiff entries on the live queue ref.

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

Write verbs (`provision`, `run`, `drop`) refuse any caller carrying `CLAUDE_UNATTENDED`, `REGATTA_UNATTENDED`, or `AUTOFINISH_CALLER_UNATTENDED` unless `--dry-run` is passed. All per-run SSH configuration and trial config keys live per node under the shakedown state folder (`<state>/nodes/<NAME>/`, where `<state>` is `--state-dir`, else `SHAKEDOWN_STATE`, else `$REGATTA_STATE/shakedown`, else the home folder's `.local/state/regatta/shakedown`), never the live config dir or SSH config; a drop removes its own node's folder alone.

Config keys under `REGATTA_CONFIG/shakedown/`:

- `hypervisor`: SSH alias of the hypervisor host
- `node`: guest name (default `shakedown-1`)
- `repo`: skiff repository (`owner/name`)
- `provider`: guest provider (`incus`; read by `provision --dry-run` only until S1's `launch --node` takes it)
- `size`: guest size (default `4 4GiB 40GiB`; read by `provision --dry-run` only until S1's `launch --node` takes it)
- `wall-min`: run wall-clock limit in minutes (default `120`)
- `night-max`: optional maximum run spend in USD (a live run reads no spend yet: S5's first spending scenario brings the read)
- `mem-floor-mib`: host available memory floor in MiB (default `2048`)
