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
```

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

`--target` defaults to `node`. Each adapter lives in `targets/<name>.py`; its `run(args, selected, state, cli)` owns setup, repository selection, truth readers and the red's destination. `node.py` wraps the existing guest adapters and memory/cleanup behavior. Its real build methods stay blocked until S5 (Claude) and S9 (vendors). A bare node run leaves those roads out (`ROADS_BUILT` in `targets/node.py` names the built ones); a typed `--only` runs one, blocked. The `live` adapter runs production builds in the canary slots; `env` refuses runs, including dry runs, until S32. `list` and `report` work for all three now.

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

Write verbs (`provision`, `run`, `drop`, `seed`, `scratch-pr`) refuse any caller carrying `CLAUDE_UNATTENDED`, `REGATTA_UNATTENDED`, or `AUTOFINISH_CALLER_UNATTENDED` unless `--dry-run` is passed. All per-run SSH configuration and trial config keys live per node under the shakedown state folder (`<state>/nodes/<NAME>/`, where `<state>` is `--state-dir`, else `SHAKEDOWN_STATE`, else `$REGATTA_STATE/shakedown`, else the home folder's `.local/state/regatta/shakedown`), never the live config dir or SSH config; a drop removes its own node's folder alone.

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

## Live builds and the fence

`shakedown run --target live` tests main through production's queue. It never provisions a node or edits a host's config. The owner writes `shakedown/live-rows`: one `SSH_ROW ROAD` per line (`claude`, `codex`, `agy`), up to six distinct rows. Order selects `canary/slot-1.py` through `slot-6.py`; retain that order between runs. Slots and their three invariant cases stay off the publish allowlist.

The two smokes read each row's start floor, which must be `low`, and CLI version. Vendor rows also run `builder-host check` and `probe` without a model; Claude rows use `regatta check` because builder-host has no Claude vendor. The report retains those outputs and the actual build claim from the queue's build history, separately from the landing host.

A setup check's exit 1 is red and retains its stdout and stderr in the smoke report; SSH failures remain blocked. The validated config reader preserves each live row's line and slot order.

A build seeds a brief with `Task: canary`, naming its one slot and forbidding CHANGELOG lines and learnings. It dispatches at low priority: vendor roads use `--harness` and `--pin ROW --why "canary: …"`, whose `canary` id this module declares in `settings/pin-reasons.json` for canary branches alone (wharf-runs' pin check reads a module's own declarations beside the owner's `wharf-runs/pin-reasons`, so the pin needs no host line); Claude uses `--on ROW`, which allows another eligible host to claim it, plus `--model sonnet --model-why …` to keep the builder rotation on Claude for this test. An open canary PR for a slot or a start floor above low blocks the build before seeding. Each shared scenario gets a separate `rN-<scenario>` result for each matching row, so a blocked row does not suppress another row on its road; a missing road is blocked. Live accepts main alone, with no node, keep or reuse flags. `night-max` is refused until a live spending reader exists; the wall limit uses `wall-min`.

Ground truth reads the merged PR, its confined diff, the slot's expected bytes on main, build claims and fallback evidence, and waits for the landing’s queue entry to settle before calling a build green. A vendor fallback is red at once and cancelled by branch. A merged diff outside the slot stops further builds. Cleanup runs on completion, wall limit and interruption: it cancels queued branches as the dispatcher and closes the run's open PRs. Claimed entries stay their host's to clear and are red in the report. Cleanup failures are visible reds. A real live run is the owner's S16 action; in an agent session use `--dry-run` only.

The seed includes the exact source bytes required by the landing reader. Each build records its scheduled peer before dispatch, so cleanup also cancels that peer's pending branch job when the queue is still empty, requiring a cancellation receipt. A proved vendor build in the `claude/shakedown/` canary namespace releases its builder pin when the queue converts it to a finish; ordinary typed pins and any explicit landing pin retain their meaning.

`shakedown fence .` is a required check-line command. With `GITHUB_HEAD_REF` and `GITHUB_BASE_REF`, it reads the detached PR merge's first parent as its base. A `canary-N-…` topic may change only slot N and `tests/test_slot-N.py`, at most 80 added plus deleted lines. Its dated seed brief, review and blueprint are exempt from the count. Other topics may change existing slots only with a fence edit or removal of the whole canary folder. Pushes and nightlies have no PR base and pass. This catches accidents; the live truth reader also checks the merged diff. Status publishing and the scheduled triggers belong to S7/S17.

The local contract guards this command on the fence implementation's presence so unattended checks of older branches can pass. PR CI retains its module-presence guard alone: an installed module must provide and pass the fence.
