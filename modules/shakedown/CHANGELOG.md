# Changelog

## Unreleased

- vm-pipeline S16 (2027-01-02): `shakedown/env-project` is refused when it is the project of the build nodes' templates too
  (`wharf-runs/gcp-nodes/project`, or `gcp-state/project`), not only one a node's own folder names.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- twin-green (2026-12-27): publish the synthetic canary pin-reason declaration its public live-target tests read.
- vendor-github-parity-redo S4 (2026-12-28): the runner's git drops the gh gate's no-token value (`GH_TOKEN=gh-gate`), which
  gh's own helper would hand to git as the password.
- test-env S32: `env build` makes, brings up and signs in cloud hosts from its ledger, resumes a cut launch, and `env drop`
  removes them first; six more twins are proven on every host. `run --target env` is real: provision, install and queue on
  the first host, against the organization's own logbook. New key `shakedown/env-controller`. A cloud key changed
  while a host stands is named, with both values, and the build goes on with the host as it is. A ledger built before this with
  no host names its host row without `-agent`: `env drop` and build again before asking for hosts.

- The environment's hook list gains comms' `contacts_scope.py` (`overlay/hooks/comms.json`; coding-scope S5).

- test-env S21: `env build`, `env check` and `env drop` over a GitHub organization of the environment's own. A resumable ledger makes six private repositories through wharf's `github-repo --owner`; the check reads back 12 twins and the fence both ways; the drop deletes by the ledger's ids alone. `build` and `drop` refuse a marked caller, and a build with hosts waits for S32 (`--dry-run` prints the whole plan and its bill). Cases run wharf's real `github-repo` against a GitHub of folders.

- S20's landing review, second pass: `--hooks` wires every login before it copies a rule, and one login's `rules` it cannot write stops no other; the vault is registered as a knowledge repository, so its records can be pushed to main; a hand-typed pause (`Off`, or `off` with a comment under it) holds as `off` does; config files are replaced whole, never truncated in place; the spec refuses a login labelled `walk` and a `granted_at` without its time; `--schedule` also refuses a headless session that carries no unattended marker.

- `shakedown` imports the sibling core where it finds one, so its own gh (the node and live targets') skips the gh
  gate once a launcher puts one on PATH (vendor-github-parity-redo S9, R4).
- S20's landing fix round: in an environment, `--config` writes the landing switch once per grant (`shakedown/.landings-granted` holds the `granted_at` it wrote, after the switch), so a disarm survives node-up's later passes and a new grant arms again; S3's plain node writes it as before. `--hooks` copies the rules with a `.shakedown-rules` manifest inside each login's `rules`, and drops a rule the overlay no longer has; a login's own files stay. The answer's links rested on a session loading a linked rule; probes left out links outside an unapproved project, and a login dir's own was not probed, so the rules are copies. A walk row outside the home no longer leaves the other logins unwired, the manifest keeps a spaced name whole and is written before the copies, and `env render` without helloworld beside it says so.

- The node overlay wires atlas's `memory_links.py` at SessionStart, so every tree hook still runs in the guest (memory-links).

- S20's landing review: `week_max` renders as the soft and the hard week bar with account's drain line off, so it is a ceiling; no rendered login is `primary`; a later `--config` keeps an opened `queue-repos` until the queue home moves; the environment's rules stay off S3's plain node; only tracked templates render, and the word list's sentinel is spelled in no published file; `--schedule` refuses a tree without clock before its first installer, lists the lander's Mac label and reads a comment-only `transcript-mirror` as unset. Cases judge the installed budget through account. A pause no longer closes the opened lane, a git that does not answer refuses the render, an incomplete config is a refusal, and the usage job keeps node-up's `--export`.

- S20 review fixes: health receives the vault's repository name while atlas retains its path; both rendered knowledge repositories ignore review worktrees. Consumer regressions post and commit a health bulletin entry and open review worktrees without global ignores.

- S20 review fixes: give the generated scope its workspace filename, keep the synthetic vault free of standing merge permission, and split hook wiring from config rendering to stay within the function-size gate. The scope case uses the real consumer; the repository-name tuple no longer resembles a config-marker reference.

- test-env S20: `env render` creates a publish-scanned synthetic overlay and vault with explicit config, a registry, local login walk, tenancy, week budgets, rules and empty in-place records. Bootstrap adds installer-backed schedules, a daily health pass and the core check, preserving the closed queue and fail-closed hooks from S3.

- S15 review fixes: preserve configured live rows' line boundaries; retain failed setup output as red; specify exact slot source in seeds; cancel recorded peer jobs even before queue entry. Vendor canary finishes release their builder pin after proved completion, and the local fence command tolerates older branches while PR CI still requires it.

- test-env S1: `LiveNode` reads `yard-node launch --node` exit 6 (`YARD_NODE_GUEST_UNKNOWN_RC`, a failed launch whose guest could not be removed) as a guest of this run's to drop on `Transport`, and keeps a `cloud-init` degraded or error launch failure `red` even when its guest error text quotes `ssh` or `exists on` words. An exit 6 after the guest's own cloud-init ended degraded or in error stays `red` and its guest is still dropped (`provision` too); one after a wait ran out stays `Transport`.
- A failed guest-side preparation step (the tree push, the overlay, the token, a sign-in, the skiff clone) and a pack the controller cannot stage are blocked, never a red; a queue probe whose setup fails after the builds lane went off says so in the report, naming `queue-repos` once it was opened.

- A live vendor fallback stays red immediately even if cancellation fails or exhausts the wall limit; subsequent GitHub reads cannot turn the proven fallback into a blocked verdict.

- Live target (test-env S15): production canary builds use six fenced slots, low-priority vendor pins and Claude host preferences, with read-only setup/version smokes, merged-PR and queue-history verdicts, immediate fallback reds, and branch cancellation/PR cleanup on limits and interrupts. The required `shakedown fence` confines PR diffs; fixture reports are visibly marked as stand-ins.

- Targets (test-env S31): `run`, `list` and `report` take `--target node|live|env`; node setup moves into `targets/node.py`, while live and env refuse until their implementation steps. Shared Claude, Codex and Antigravity build scenarios use target-owned seeding, starting and landing readers, proven on stand-ins. Scenario declarations explain omitted targets and reject live lane changes; reports, status contexts and bug names carry their target, with separate report histories. A bare node run leaves out the build roads node has not built yet, so three green smokes still exit 0.
- A failure on the controller while preparing a node (a secret that does not resolve, the delivery tool, the pack) is blocked, never a Regatta red, and the run's secrets resolve before any launch; the overlay reaches the guest from the tested commit; the guest's PreToolUse guards fail closed and Stop runs paste-paths, as on the fleet; a parked, relayed, landing or ended stale probe is cancelled, only a live one holds the lane off; the skiff's attributes ship as `gitattributes`, so this repo's landings are not held. A skiff token of the wrong shape refuses the run (exit 2) at preflight, before the trial config or a guest is made. The node-up case is `tests/test_node_up.py`, off the twin as node-up.py is; check.sh skips it there.

- Preserve separate authorized-key lines in the controller's trial config, and ignore completed ledger probes when preparing another run; claimed probes still hold the builds lane off.

- Model node-up's installed queue sweep in the synthetic core-check fixture, keeping its macOS check independent of the host's launchd.

- S3: isolated controller and guest config, a synthetic seven-list hook overlay, exact tested-commit delivery to the guest's bare origin, fenced Claude sign-ins and a narrow skiff token piped over SSH; `seed` refuses a nonempty remote, `scratch-pr` verifies a merged probe, and a run seeds its queue probe only after confirming stale probe cancels. The two synthetic skiffs carry the granted automatic merge and landing switch.

- First release (test-env S2): `shakedown` module with `provision`, `run`, `report`, `drop`, and `list`; scenario runner with three verdicts (`green`, `red`, `blocked`), per-minute host memory sampling (2 GiB floor), wall and cost limits, unattended caller refusal, three smoke scenarios (`provision`, `install`, `queue`), and an offline stand-in suite; exit 4 for shakedown's own failure, never 1.
- A run stopped by Ctrl-C or SIGTERM drops the guest it launched and still writes its report; a scenario's `TIMEOUT_MIN` is wall-clock minutes whatever the poll interval; a guest of the node's name left by an earlier `--keep` run makes `provision` blocked, never red.
- A launch reads the hypervisor's list first, so a cut launch never drops a kept guest; the queue smoke cancels its probe on an interrupt; a SIGTERM after the scenarios waits for the drop; shakedown's own error mid-run still drops, reports and exits 4; a memory stop that failed twice drops the guest under an interrupt too; the Minutes column counts `drive`; output that is not UTF-8 reads with replacement characters.
- A memory trip stops only the run's own guest, never one an earlier `--keep` run left; a live run's SIGTERM while its report is written waits for the report; an `expect` that cannot read the controller's own tree is blocked, and any exception in `expect` other than a failed read of the node or the tree under test is shakedown's own (exit 4), never a red.
