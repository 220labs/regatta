# wharf-runs — runs that start with nobody at the keyboard

Everything that lets an agent execute on more than one Mac: the fleet, the harness, the runs
themselves. Requires the core (`regatta`); the rest of the module moves in piece by piece.

| Piece | What it does |
| --- | --- |
| `bin/orca-host` | Orca on this Mac kept to the registry: the app and its CLI, one project group per scope (anchor first, coloured, worktrees from local `main` in `.claude/worktrees/`), and the pairing to the Macs whose Orca it drives (`check`, `setup`, `scopes`, `pair PEER`, `--on PEER <verb>`); on a Linux peer the same verbs over `orca-ide`, its release `.deb` and the server's systemd user unit |
| `bin/orca-serve-agent` | a Mac's Orca run as a headless server under a LaunchAgent in the login session, so it survives a reboot and reaches the keychain (`HOST\|here [--remove] [--dry-run]`); the agent's label is a config key. On Linux the systemd user unit `orca-serve.service` with linger, the one the agent guest's cloud-init writes |
| `bin/dispatch`, `run-seed` | a seeded `claude/*` branch started with nobody at the keyboard: now, at a time, on another Mac (`--on`), or as the next step of a chain (`--next`); the run's records, its watcher and its window (`dispatch-rc`). Starts `claude` with wharf's `gate/` folder first on PATH, `GH_TOKEN=gh-gate`, and git's `!<gate>/git-credential` helper via `GIT_CONFIG_COUNT` where the host's helper is gh's (falling back to `Bash(gh:*)` when the gate file is missing). With a queue home `--on` (a host, or `here`) is a preference — that host claims the entry first, any eligible host once it has waited a sweep or that host finds no room — and `--pin` the hard pin, for a run only that host can do (dispatch-queue S12). `--account LABEL` prefers the login at fire time, then walks on under its normal rules; a usage-limit requeue drops that preference; a resume, requeue or re-put strips only an inherited login. `--account-pin LABEL` explicitly binds the login independently of the host. `--next` inherits no login (and no `bound` pin): every step draws its own login at fire time by the normal walk |
| `bin/dispatch-queue` | `dispatch`'s fleet queue: one git ref every host claims from by compare-and-swap, each confidential scope's own shared queue on a repo of the scope's (the registry's `queue_repo`, claimed by the scope's berths alone; a node-local folder on the putting host where it has none), the outbox and the sweep; `dispatch --queue`, `--sweep`, `--priority` are its faces, and `ship-priority set` holds a whole ship at one priority. Each host claims in its own order (shared-queue-scopes S3): priority, then its own scope's entries, then a finish ahead of a build and the ship that began first; pinned here, preferring here and the rest only break a tie (ship-order S3); a laptop has no own scope, and its unasked preference for itself goes to the dispatch host. A finish is an entry like a build (finish-as-task): one rank rule for every kind of task, a finish ahead of a build of the same priority, then the start of the entry's ship ahead of its own age (ship-order S1), a rank that goes on with its branch (priority-carry: a landing at its build's, an untyped re-put at its entry's, a waited-on step lifted to its waiter's in the order, and to its waiter's ship start inside that band), `--priority` taken as a build takes it (`autofinish-run --priority`, or `dispatch BRANCH --priority` raising one already queued), a host's last free slot from a cap of 2 up kept from builds below `force` while a finish it could claim now waits, and a tombstone per finished tip, so no host runs a tip twice. `hosts put` writes a host's row for the Engine room page to `refs/regatta/hosts` (the queue's lease, the one other ref under the owner's D6-A exception), `hosts get` reads them (`--cached` skips the fetch); the page's verbs (the Engine room's S4): `repin QID HOST|any` and `cancel QID`, each refused to an unattended caller, and `features`, `takes` (what the host would start now, and the most urgent work it could claim; the queue listing's takers line reads it off the row) and `claims` (a builder host's repos it may claim: a vendor draw counts on it only for those, and a repo no builder's row lets claim falls back to Opus, the sweep re-drawing such an entry whatever `wharf-runs/draw-override` says) for the row; `redraw QID ARM --why TEXT`, the owner's move of a queued build's drawn builder arm in place, refused to an unattended caller too; `dispatch-rc settle --stale` ends the old peer road's records no run is behind |
| `bin/systemd-launchctl` | launchctl's verbs (`bootstrap`, `bootout`, `print`, `kickstart`) over systemd's user manager: the launcher dispatch, dispatch-queue and `regatta check` use off macOS, so a Linux node runs the same plists — a RunAtLoad job as a transient unit, an interval or calendar job as a unit pair with an enabled timer, a KeepAlive job (keel's lookout watch) as an enabled unit that restarts always, its PathState a condition; a dispatched run's unit also gets its own memory cap (`wharf-runs/run-memory-cap`) and `OOMPolicy=continue` |
| `lib/ghgate.py` | a vendor turn's road to GitHub: wharf's gh gate first on its PATH with the no-token value, and a remote-only run record on the CLI's process, from the folder's repository and branch as read before the CLI first started |
| `bin/ghrelay.py` | Codex and Orca's GitHub folder relay: a client staged outside every folder the turn or a broker writes, read-only to the turn and on the tool shell's PATH alone, sends file bytes (16 MB aggregate input), the launcher's broker judges with wharf's one policy and runs gh in an empty folder with no git; builds and reviews get it independently of rendering, research does not, and missing peers leave a turn offline. Unsandboxed passes select guarded reads through the shared hook policy and get no gate, relay or stamp |
| `lib/run_leftovers.py` | stops runaway children left in an ended dispatched run's systemd cgroup v2 directory on Linux nodes (`dispatch` cleanup and `dispatch-queue`'s sweep) without changing `KillMode=process`: requires queue/record proof of the run's end and no live session (its `SESSION_NAMES`) or helper detached on purpose (its `HELPER_NAMES`) in the group; leaves non-run and unreadable groups alone in one line; logs each stop's run, process count, and CPU time; no-op on macOS |
| `bin/autofinish`, `autofinish-run` | the lander: a sweep that judges each idle `claude/*` worktree by the start rules in its header and, once armed on a Mac, starts a fresh unattended `/finish` on it (a claimed finish's clean, unheld stale worktree, on a claim of another host's put, is moved to its tip past the start's refusals, before `landing()`, the old HEAD kept on a local `<branch>-stale-<head7>`); `install.sh --schedule` adds the sweep. `autofinish arm --landings`, the landing switch apart from the sweep's, enables this host to claim handed landings. A done `default` build on a shared fleet queue hands its landing to dispatch, `--by handed`, even with its build host's switch off, unless its review loop prepared it there (`build-review prepare`) and origin is not proved to hold its evidence (`build-review evidence`); mode `ask` still parks for the owner |
| `bin/pickup` | a session's branch picked up, seeded, reviewed or moved between Macs (`/pickup`, `/move`, `/later`); `open --here --exact-tip COMMIT` opens one handed over by its tip, changing nothing it finds (`/finish --handoff`) |
| `bin/harness` | one set of verbs over every coding-agent CLI (Claude Code, Codex, Orca, Antigravity's `agy`), its adapters in `bin/harness_adapters/`; `dispatch BRANCH --harness agy` builds a seeded branch with agy on a builder host (its features line names `agy`); `harness run --harness agy|codex --mode pass` runs an owner-side job (Aurora's scope pass) on the owner's login with no vendor sandbox, its guards as its one wall, from a primary checkout on its primary branch alone, for an owner-side caller |
| `bin/hail` | a pointer delivered to any session `harness` names — Claude Code's inbox socket (only to one idle 60 s or more, read back from the receiver), `codex queue` by thread, Orca's mailbox, a peer Mac over ssh, else helm's Talk, the mailbox (a row the peer's bell pulls, where ssh runs only the other way) and the file road; a busy target is held as a subscription that `hail subs --fulfil` sends once it idles (the default; `--when now` refuses instead) |
| `bin/wharf`, `blueprintlib.py` | a ship's blueprint checked and applied, step by step (`wharf check`, `wharf apply`); `wharf check <doc.md>` lists a Course doc's step sizes and warns on unsized, under-300 (unless the plan has one code step) and 1,000-or-more code steps (`STEP_LINES`); `wharf apply --yard` lays it, pinned, on its scope's yard, and a plain apply of a ship whose scope has a yard is refused |
| `bin/rc-hosts` | one Remote Control host per scope (its anchor) and per repo in no scope on this Mac, at interactive priority, 2 sessions each; an anchor serving leaves spawns `same-dir` with a `--settings` file naming them in `permissions.additionalDirectories`; `--agents` also judges the clock's automations (what each one's launcher line starts, and whether its precheck fires it) |
| `bin/rc-hosts --job NAME` | runs one row of `launcherlib.py`'s `JOBS` (a rig's scheduled verb, fixed words) for a launchd job that starts it through claude-host, so a rig reads a cloud drive's files under the grant with no rebuild |
| `bin/launcherlib.py` | the one rule for starting a job through claude-host (ask `rc-hosts --launcher`, executable or bare); `rc-hosts`, `clock` and helm load it |
| `bin/jobguard.py` | the real-launcher rule: with the real `launchctl` (the bare word, or `/bin/launchctl`) or a `systemd-launchctl` whose bootstrap of that plist runs a real `systemctl` or `systemd-run`, a plist outside the real user's `Library/LaunchAgents` and run jobs' folder is refused (the home from the password database, never `$HOME`; the shim's unit folder likewise), so a suite's temp HOME never loads a job; dispatch-queue's job install and sweep/poll ensure, dispatch's two bootstraps, dispatch-rc's tidy-soon and the shim ask it. Also the run jobs' folder's one home (`.local/state/wharf-runs/jobs` under the home): a run's own jobs (dispatch's one-shots, the queue's claimed starts) are written there, never in LaunchAgents, so macOS raises no "may run in the background" notice per run; one RunAtLoad loader in LaunchAgents (`<prefix>.jobs-load`, written beside the first run job, registered once) runs `dispatch --load-jobs` at each login, which bootstraps every plist there launchd does not hold (`jobguard.py load`; Darwin only) |
| `bin/clock` | the calendar: every agent-run job as an Orca automation, one launcher line on haiku in a neutral workspace (`schedule`, or `--launchd` for the OS form kept), launchd left the script jobs and `dispatch --at`; `list` both Macs, `check` (G5: an agent-run job on launchd, a confidential pass without its `--account`), `board` one page, `fire` a long job detached through launchd, or as an automation's precheck (seam P: a scheduled run starts no claude in Orca); `canary beat|start|check` a start path's heartbeat (the hourly `canary` automation's precheck fires the beat through launchd, `check` fails a beat past its window and a run that never beat; a per-login probe's start with no beat after it fails too) |
| `bin/canary-probe` | the daily per-login canary: `dispatch --probe` of each enabled claude login on this Mac, judged at its first turn; `account pick` skips a login whose last probe never reached one; `install.sh --schedule-probe` adds the daily launchd job on a Mac that runs unattended work |
| `bin/yard-node`, `node/` | the yard node: a hypervisor host (Ubuntu 24.04 autoinstall, an Incus preseed) and its agent guest's `#cloud-config`, rendered from the config dir and driven over `ssh <alias> incus …` (`render`, `apply`, `launch`, `launch --node`, `drop --node`, `snap`, `check`; `launch --node` launches a named render on Incus marked `user.regatta.ephemeral` with its `volumes` and R18 `acl` attached, refused under R19's `size + 2 GiB` memory floor on the hypervisor (exit 3; 5 where the guest stands; a launch that fails removes the guest it made), reads back its bridge IPv4 address, writes a `ProxyJump` `Host` block plus per-run known-hosts file under `YARD_NODE_SSH_CONFIG`, and waits over that reach for ssh (`true`) and clean `cloud-init status` done without pinning `bootcmd`'s temporary host keys; `drop --node` removes only a guest whose node folder and Incus mark both say ephemeral, with its block and known-hosts file; `words`, the publish gate's word list and the Drive vault's `regatta/fleet/` values to a named node's config dir (one the node holds as a link that reads is left alone), and the vault's `regatta/budgets.json` to its `lighthouse/budgets.json` (FLEET_ALSO), which every host's queue sweep runs `--all` hourly, skipping ephemeral nodes); a new named node comes up from the scripts alone: `add --node NAME --like OTHER --address IP` writes this host's side (the node folder, its ssh alias, its `regatta/fleet-ssh` line) and prints the post-install and sign-in lines (`--role ROLE` writes a role profile's keys first, `node/profiles/`), and after the owner's one sign-in `up --node NAME` sends `node/node-up.py` over ssh (the clones to origin, the overlay's `--config` and `--hooks`, the node's own walk, the first run, the fleet keys, both timers, a verdict), copies the word list and names the registry's hosts and berths still owed; a named node (`--node NAME`) is the same guest as a cloud VPS, its scope's repos in it, bought and booted through OpenTofu (`cloud plan|apply|show`; `tofu/hostinger/`, the guest's render as a post-install script; `tofu/oci/`, one arm64 Oracle A1.Flex with its A1 quota and a budget alert, the render as its user-data); every guest gets Node and sessionpipe in `/usr/local`, and a named node's clone unit gates sessionpipe's hooks with keel's `sheep` and writes no sink until the owner adds the sessions key; once the node's config names a queue home, the same unit joins it to the fleet — the queue's jobs (`dispatch --queue-jobs`) and one request for lighthouse's reef bounds, which the first sweep seeds (`reef apply --seed`), rerun by `yard-join.path` when the key or an overlay's marker lands; every login dir gets the modules' skills and agents from the core's `node/link-logins`, at each start of that unit and from `yard-link.timer` every 5 minutes, so a login made after boot has /finish within minutes, and the same pass fast-forwards the node's clones (`node-up.py clones`), then, where the overlay's clone moved since its last `--config` there, runs it again with `up`'s put-backs (the node's pause, its own features rows, never the Macs' kick keys, and its walk re-derived from the overlay's `accounts.json` whenever that file's sha256 changed — keeping the node's own labels, Antigravity confinement and narrowing keys — or put back as it was when unchanged; changes to the Mac's tenants file's Antigravity confinement still wait for `up`); with `runner` set, the guest is also a CI runner's berth (`node/runner/`: its login, rootless podman's packages and ids, `MemoryHigh=65%`/`MemoryMax=75%` on its user slice, the nftables fence; the runner is wharf's `ci-provider --runner install`); `state plan --node NAME` reads the node as root and says what a rebuild would keep and lose there: files and GB kept, what each row of `node/state/agent.json` leaves out and what makes it again, the ten largest kept folders no row names, and the clones' stashes, detached HEADs, untracked files and pending answers (`node/node-state.py`: everything under a root is kept unless a row leaves it out; `node/state/ci.json` keeps nothing; exit 3 where a folder did not read); `node/crash-capture.sh`, run as root on an installed host, arms kdump and a 15 s journal sync so a crash leaves a record (`--check` compares only); `node/net-resilience.sh` installs `KeepConfiguration=dhcp` drop-ins, a minute default-route/link-recovery watchdog timer, `systemd-networkd` OOM protection, `MemoryLow` for `ssh` and zram/swap cushion (`--check` compares only; `up` applies it over `sudo -n`, owed with a line for an attended Mac where sudo asks; the guest template carries no copy, under the post-install cap); `watch --node NAME | --all [--dry-run] [--json]` resets a cloud VM named in `wharf-runs/nodes/<name>/reset` when all its GitHub runners read offline for 30 min while its provider reads it RUNNING and its ssh alias does not connect (`dispatch-queue`'s sweep runs `watch_tend` every sweep, with a 6 h cooldown and one logbook `bug` on a second miss) |
| `bin/check` | a checkout's check through its PR's CI, with private inputs checked here. Where the repo declares CI no whole suite runs on the machine, for any caller: no verdict is `PENDING CI`, exit 75; `--only <test file>` runs one targeted test (`--literal-file` too: that file even where the line names it), and `--local-why TEXT` is a person's logged way to the whole line |
| `bin/build-review` | the record of a build's own review loop: each dispatched build completes its wrap-up, curates and rebases before the last whole review, runs `/finish`'s planned reviewers, has a fresh reviewer verify each S1 and S2, fixes the confirmed ones, checks and repeats in its own session only while a round confirms a finding or its check is red (at most `wharf-runs/build-review-rounds`, banded by the diff's size: 2 by default), and records each round beside `autofinish.json` and the ended loop in the log dir's `build-review.jsonl`; a docs-only diff automatically skips the build loop, as does a brief's `Review: finish only` line. The planner names one reviewer under 150 code and 400 test inserted lines off classes 1 and 2; `build-review cap WORKTREE [--phase build|finish]` caps a loop at one full round under 150 code and 400 test inserted lines, including gated paths (the docs lane's build passes keep the configured cap for check repairs, while `--phase finish` caps `< 150` docs code lines at 1, a full-lane read keeps the configured cap if a later fix shrinks the diff, and a vendor build whose review was clean and whose check was fixed after it ends clean where the lane cut the loop below the configured cap), with the existing narrow round still available. `covers` tells `/finish` its review may be skipped (the loop ended clean on the same code, its last review on the tip it handed over; a later tests-only check fix kept); `--phase finish` keeps an unattended landing's own loop, and `picks` says which of its verified findings' choices it takes itself, which it asks of the run's skipper and which stop; `compare` sets the builds' review beside the finishes'. Each round is also a `Build-review:` commit on the branch's own round ref, `refs/build-review/<branch>` (pushed beside it, never on the branch), so its rounds count across sessions and hosts, build and finish rounds alike, and two rules judge each round on that count — A, findings that do not converge; B, a diff that grows — in shadow until `wharf-runs/diverge-mode` is `arm` (rabbit-holes S1). Armed, a hit asks the owner `Redesign?`: `redesign` writes the D-item from the ref's evidence, the run ends `diverging` and relays it, and the woken run's `answer` splits, continues one more cap or lands as is; the ref is the stop's only store (rabbit-holes S2); a pick counts only from the owner's commit or a skipper's relay of that item, never a builder's own (rabbit-holes S7). Since S8 (D11-B) the armed road is `wharf-runs/diverge-road`'s: `split` continues a first trip one more cap by itself and lands a second trip, or a next loop that did not fall, as `land-split` — `split` writes the open findings into the Course doc as a new step whose `## Split from S<n> into S<m>` section owes a fresh architect's design pass (keel holds it), and the landing's verifier reads them as that step's (`carried`, `verdict: CARRIED`, never an S1); an open S1, a live system or a `Reversible: no` choice stays the owner's `Redesign?`. A loop ended at its cap runs `park`: the first fix round of the branch, then further rounds only while the findings left open fall between capped loops (the confirmed count where neither left any or a cap carries no open count), up to three since the last clean, owner continue, land or split (a `## Build fix round` section in its brief, dispatched with `dispatch --next`, counted on the round ref). No progress, unreadable counts, the ceiling or a round that cannot start writes the park as a D-item in the brief, relayed with helm's `bin/ask relay` and carded by its `Ask:` trailer, so a capped run never idles until the reaper ends it (build-cap-park) |
| `bin/readerscore.py` | `build-review compare --readers`: each review reader (stage, role, CLI, model, effort) scored from the rounds' finding ledger, with a verdict under `wharf-runs/reader-rule`; a read only (its header has the terms) |
| `bin/armscore.py` | `build-review compare --ab`: the early redesign's half-and-half, explicit split ownership under the original step and recorded arm, whole-landing proofs against GitHub PRs, main and fenced `finisher-rotation.jsonl` links, fixed switch/due readiness, land fractions, landing reviews and audits from build-review.jsonl and review-gate.jsonl, both stops (land rate `3T < 2C`, gated landing findings `3T > 4C`), both arms and the control contrast within each stratum, unconfirmed reservations, excluded roots and coverage of main and round refs; read-only (its header has the terms) |
| `hooks/cold_prompt.py` | every typed `/finish` in a `claude/*` worktree handed to a fresh run: cold or Fable at once, warm after the session commits its summary |
| `hooks/force_mark.py` | the owner's typed message asking for "force", in any wording ("use the force", "force it"; never one with a refusing word within six words, a flag or rank named, a description or a git or OS force verb), marks the session for one `dispatch --priority force`, or for every item of the turn when the words take several ("force them all", "force both"); a message that is exactly "use the force" grants force at the session's discretion until "stop the force" (UserPromptSubmit; quoted, pasted, framed and subagent prompts never do) |
| `bin/check_scope.py` | which commands of the check line a change reaches: `check`'s scope (a module's suite by the module rule, and a sharded `tests/check.sh --shard <name>` by that shard's scripts, files outside `tests/` and the peers each names; in any repo, the commands a `.claude/check-scope.json` map gives globs, read from the check line's ref unattended), and what `.github/ci/share.sh scope` asks for the Linux PR check and `share.sh macos --scoped` or `whole --scoped` for the Macs' (Linux share on or off); `macos-scope` prints its first-parent input, which on a local merge is that merge's delta |
| `bin/queue_holds.py` | whether dispatch's queue holds a branch's next step: the one reader autofinish, helm's stalls and sextant's soundings share |
| `bin/answerspast.py` | whether a branch moved from one commit to another by answers alone: at most 20 single-parent commits, each naming its items in `Ask-Answered:` trailers and changing nothing else in those docs, the owner's own word on a `Reversible: no` item; anything it cannot prove reads as moved. The queue's resume and `autofinish-run`'s claim share it. Its `spawn_gate` asks the core's scope gate again under such answers, where origin holds them, stepping over a merge of main that git made alone; a read git could not answer refuses for now |
| `bin/answerapply.py` | the owner's waiting answers (the answer store's and a worktree's own pending rows) applied in a disposable worktree, pushed without force, and only then fast-forwarded into the branch's worktree; exit 0 applied, 1 will recur, 3 none waiting, 4 may pass next time, 5 busy. `dispatch` calls it at a fire (answer-road-redo S3); `autofinish-run` at a finish's start (S9) |
| `bin/queue_blame.py` | S7 blame and bounds for `dispatch-queue`: per-`(host, kind)`, `(host, arm)` and `(*, arm)` breakers folded from the moves log, cool-down canary probes (`canary-probe` for Claude, `vendorlib.preflight` for vendor arms) and single-claim half-open trials, poison-job and sole-host evidence parks guarded by the fleet-code rule, strike-and-unpark when a host breaker opens, the 6-hour unclaimed park, the live `wharf-runs/*` queue limits (`dispatch-queue limit <key>`), the tug's three per-scope switches and their effective view (`tug-s1`, `tug-s2`, `tug-live`; `dispatch-queue limit tug-live --project SCOPE --effective`), and `dispatch-queue health [--json] [--store NAME]` |
| `bin/redrive.py` | the queue's park pass (park-wakes-redo; [below](#the-park-pass)): `dispatch-queue lift --cleared --dry-run [--json]` says of every park this host's stores hold what moves it, the proof it waits for and why it stays; the sweep, or `lift --cleared` by hand, moves the ones whose cause is proved gone, through the ledger's conditional operation (a wake, or one reserved start or ask, three tries each per commit and stop code). It wakes a build parked for want of a brief once origin's branch holds one, and ends it at 14 days where no host said it could restore one (`brief_wakes`, `brief_kept`, `brief_gone`); it asks the scope's skipper, over Talk, about each park no machine can move, about any other machine park at 48 hours, and about a queued job whose `--after` branch is proved dead (`ask_skipper`) |
| `bin/ci_actions.py` | one bounded, read-only answer from GitHub Actions, a JSON object or one job's whole log with the digest of its raw bytes, for the CI comparison of a park whose red main shares (park-wakes-redo S41): a fixed set of GET paths, 4 MiB an answer, one deadline and 120 requests over all its calls, gh killed with its group and reaped; and, on top of it, whole listings (S42): a workflow's runs by exact head or by a window of creation times, halved where GitHub cuts it at 1,000 rows, a run's attempts, an attempt's jobs, a commit's statuses and check runs, in every state. Anything less than a whole answer is `Unknown`, with a fixed reason. `ci_build.py` and `ci_main.py` call it |
| `bin/ci_build.py` | the whole of a build's frozen red CI check, read back and held to the check lines of the commit it tested and of the main it saw (park-wakes-redo S48): each command covered by CI, passed here or named in `unrun`, else `Unknown`; and red-context resolution (S49, `resolve_red_context`): joins the frozen summary and `.check-ci.json` to O's branch protection and live Actions via `ci_actions.Actions`, proving a genuine successful full `check` job and its executed step (never a carried or round surrogate), resolving Linux aliases under `check_ci`'s round rules, cross-checking supplied captures, links and attempts, and resolving each failing `suite (<id>)` child independently from the aggregate. `validate_pr_attempt` (S50) then proves one complete latest attempt: the trigger matrix and zero carry, the gather's posted red, every child's setup and audited workflow, and no newer effective sibling or jobs retained from an earlier attempt. It returns every suite's profile and setup for S52; incomplete evidence is `Unknown`. No live caller yet |
| `bin/ci_log.py` | reads a GitHub Actions job's checkout, tools and suite result strictly from its own verified steps (park-wakes-redo S43, S44): binds step boundaries to the job's step list and timestamps, ignores echoed scripts (`ESC[36;1m`), accepts only the runner/workflow pairs saved in S40 (hosted PR, self-hosted PR, self-hosted nightly; a hosted nightly stays `Unknown`), verifies detached, branch (`git log -1 --format=%H`, quoted or not) and corroborated seed checkouts, extracts OS, shell, coreutils, runner class, architecture, Node, Claude CLI, Python environment and quality tools versions (`ruff`, `shellcheck`) apart from cache-status chatter and suite output, and parses the suite step's exact `share.sh` command, complete one-lane member/lane framing (or direct suite), outer `=== rc=` + trailing `fetch-meter` / Actions exit line, and `check_compare.cases`-normalized member cases keyed by `(member, case)` with the failure summary excluded. `ci_build.validate_pr_attempt` uses its checkout and setup readers |
| `bin/ci_main.py` | which one run of main a build's red is compared with, or a wait on a red main is released by (park-wakes-redo S51): the newest night on the main the build saw or an older commit, else the first later one; for a release the newest of all, on a later commit than each recorded red's and begun after it. The order is main's own first-parent line and the workflow's run numbers, never a result, and the first run that owed the Linux list decides. A push GitHub skipped whole and Sunday's Mac-only night are passed over on their own evidence; a run still going, cut short, rerun in part, off main's line, with a failed plan or a matrix that is not its revision's whole Linux list is `Unknown`. Gives that list's jobs, red or green, and judges none of them. `main_red.compare_ci` calls it |
| `bin/ci_profile_table.py` | the frozen table itself: the audited workflow and setup pins and the two shard reviews `bin/ci_profile.py` reads (park-wakes-redo S52), apart so an edit to the reader ends both reviews. |
| `bin/ci_profile.py` | the reader of the frozen table of audited workflow and setup files for the CI comparison (park-wakes-redo S45 to S47): checks a pull request's `suite (<id>)` job and the schedule's `nightly-linux (<id>)` job, each by itself, for the workflow its event ran, the setup files its checkout read, its step names and its `actions/checkout` revision, and reports the pair's differing exports. A pull request needs its merge commit and the base branch's tip; an unreviewed file, a shadowed import or two different runner lanes answer `Unknown`. `verify_shard` then admits the two reviewed ids, `wharf-runs-jobs` and `wharf-runs-landing`, by command, members, all of `modules/` but the paths a review names as unread, the names at the checkout's root, equal tools and architecture and a pinned reason per difference (S46); every other id is `Unknown`, green or red. `same_inputs` says whether a shard reads the same at two commits, by their whole trees but for the text of the paths its reviews name as unread, and `fork_of` binds a pull request to its one merge base with main (S47). `ci_main.py` uses its Git reader; `ci_build.validate_pr_attempt` calls `verify_pr` for every PR suite under the Actions reader's shared deadline |
| `bin/tugland.py` | the fence each write of the acting tug goes through: a landing's move and its receipt (`tug.json`) in one revision of the scope's queue ref, asked again on every try, or nothing; plus `Hub`, `not_ours`, `checks` and `Pass.settle` / `park` / `reconcile_card` for fresh protection/check reads, owned merge proofs and owed person-card recovery, and `Handover`, by which a finish takes one of a canary's ten places and hands its landing over (S48). No verb runs its acting pass yet; the claims and the short exclusion the other movers take around one action are in use |
| `bin/tugpublish.py` | the receipts of the tug's published verdicts (`tug.json` on a scope's queue ref): the pure rules `dispatch-queue tug publish`, `tug arm` and `tug receipt` judge by, a canary's places, and the lease on a scope's tug pass (`dispatch-queue tug pass`) |
| `bin/idea_receipts.py` | the rules of an idea's admission receipt (`idea-receipts.json` on a store's queue ref): the topic reserved for one attempt, the receipt's schema, the starter's signed grant, and `admit_put`, which judges one put; `dispatch-queue` commits a receipt with the job it admits |
| `bin/stalecopy.py` | whether origin's branch took in every change a branch's copy here has (history: every commit one origin held, so a curation's containment proof took it in; content, never patch-id, for the probe without a branch), and the reset to it with a local `<branch>-local-pre-reset[-N]` backup: the one test and settle the landing's origin gate and dispatch's build road share (`stalecopy.py judge|settle`) |
| `lib/judge_store.py` | `refs/regatta/judge` on the fleet queue's repo (`dispatch-queue judge get\|offer\|take\|answer\|retire\|bootstrap\|reset`): one leased question from the desk's `ops judge` to a Mac that reads for it, and its answer; `offer`/`retire`/`bootstrap` desk-only (`LIGHTHOUSE_DESK=1` on the desk host), `take`/`answer` reader-only (`LIGHTHOUSE_JUDGE_READ=1`, no `LIGHTHOUSE_DESK`), `reset` attended on the desk host, `get` read-only, no `--host` override or agent session writes; `Fleet.heal` heals dangling judge refs too |
| `lib/cycles.py` | the cycle store, `dispatch-queue cycles`: one entry a scope's pass and ISO week on `refs/regatta/cycles`, a confidential scope's on its own queue repo; the clock's word, the start's lock (a 3-hour claim a beat renews) and the pass's end. The rules are in its header; aurora's `weekly-run` claims through it for a scope on the queue road |
| `libexec/scratch-tidy` | what a pass would clear of the temp folders a Linux node's sessions and tools left (`regatta scratch-tidy`, which removes nothing), and with `--apply`, for an attended caller alone and one run at a time, its removal (which every queue sweep on Linux starts by itself as `--scheduled`: daily, tried again hourly until a pass is whole, and hourly while the disk is near headroom's floor, with a record `node-up --check` reads): each folder is asked about again right before it goes (held work, the folder itself by a second walk, processes, session records, a git root above it), an entry changed since the walk ends that folder's removal, an entry that will not go counts it as `failed` and the pass goes on. It skips folders the process table (`live`: paths, mounts, sockets, session IDs, 12-digit numbers, listed loose names anywhere in a command line, and any process of this login standing in `<tmp>` for all listed loose entries) or a login's / Orca profile's session registry (`live`: live or dubious PIDs, both layouts) shows in use. Queued, parked or running work holds both layouts and listed loose names by session ID or literal temp path: strict queue stores, pending/refused/kept operations, unfinished runs and ended runs of unfinished branches, and job/service files. Held readings refresh within 120 seconds, aged from before the read; expired or unread replacements never reuse an older answer. An unreadable or torn input, failed queue classification, or login/scope inventory that fails or changed since it chose the folders stops walking and keeps every remaining non-live session and tool's loose entry (`held`, `whole=false`, name-free `unread`; an unread queue alone still lets our suites' own loose names go first on a full disk). Looks at Claude Code's session folders in the temp folder, the login's own, in both layouts, plus listed loose entries straight under `<tmp>` (`OURS` suites' names, and `AGENTS` tools' working names fenced as nameless where a confidential scope runs or ran; agents' own `review-*`/`verify-*` stay unlisted), and walks each open one not held by a process or session record: where nothing in it changed for `wharf-runs/scratch-age` hours (12, a live limit), everything outside a git root would go (a listed plain file by one unlink; a link stays), and every git root (a folder with a `.git` entry, or a bare repository) stands whole, never judged: no git runs there, until a session folder's roots all pass `wharf-runs/scratch-root-age` hours (per host, default 0: off, takes no root; loose folders' roots never age out), and with a confidential scope about, a session on whose path a checkout stands that is not the open repo's own is never open. Prints one line of counts a pass (`--json` for bytes): `open`; `fenced`, a confidential scope's, never opened, sized or named; `unplaced`, on a host a confidential scope uses or left a trace on, those that are not surely an open repo's: its checkout, its `.claude` worktrees or a session's folder of either, or a tool's loose name (the scope's, so `fenced`, on its own host, unless another confidential scope may be there too); `unlisted`, this login's entries straight under `<tmp>` on neither list (counted by `lstat`, never opened); then the folders it would clear whole and trim, the git roots that stand and those aged out (`roots aged`), each with its GB, and those kept, by reason. A project folder that is fenced or unplaced counts once, whatever is in it. A scope's own folders are counted by a pass of its own (`own`) where the registry runs it (its yard, own node or berths), or by `--scope NAME` alone. A run stops at 45 minutes and says so. A registry that does not read ends the run (exit 5; a login registry, a node's own word, a checkout, or the process table / a live own process's `cmdline` or non-permission-refused entry, exit 4; the age, exit 2); a Mac does nothing |
| `libexec/tidy` | a read-only windowed census (`regatta tidy`) over thirteen classes of unfinished work across `--repo` and the window, printing a Markdown digest or `--json`, dry unless `--apply` (confidential scopes walked from one registry snapshot and failed closed; peers' worktrees and dispatched runs read over `ssh … bash -s` with nothing copied; a laptop is never read over ssh: its queue sweep runs `tidy --self-report --put` there every 12 h (`lib/laptop_report.py`'s shape, put by `dispatch-queue unpushed`), and a pass judges it by that report, GitHub standing in once it is two days old, absent or torn; the census reads `pr stuck --json --dry-run` for C1–C3 (S8); `--apply` takes C1, C8 and C9's actions (S2) and C2's lander refinish road where `pr stuck` asked it (S8), sorts C11's whole TODO items with Sonnet on the weekly host (the gate's `tidy.todo` row, off to turn it off) and files each `auto` one in the log dir's `tidy/last-report.json` as a candidate `helm backlog` reads, starting no build of it (S7), and writes its report and asks ledger on a report branch of its own (S3), pruned of reports over 30 days old; `--scheduled` is the daily run, the open pass and a pass of each confidential scope this host is the yard of (`--shards`), whose report stays on the scope's anchor repo, run by the overlay's launchd job and a node's `yard-tidy.timer` (S4)) |
| `hooks/close_reason.py` | a host session rc-hosts closed says why in its own last line (SessionEnd; wire it last, and give SessionEnd hooks 30 s) |

Planning sizes (`work-sizing` S1): `lines:` still estimates code plus tests, excluding docs/data.
New plans add nonnegative integers `test_lines:` and optional `doc_lines:` (default zero).
The pair is code = lines - test_lines + doc_lines, tests = test_lines; absent tests stays unknown,
and invalid pairs are refused. The core's `size_split.py` owns the classifier, ratios and
ordering unit, max(code/150, tests/400); sum each axis before computing a union's unit.
`wharf check --json` emits each step's versioned `sizing` observation in Course docs and blueprints.
`blueprintlib.plan_sizing(text, project)` exposes the same records to planners and trim.

Confidential scopes may set `shared_builders: none` through wharf's `scopes set`. Every builder
then refuses shared nodes, including Claude, a typed pin, a landing and a vendor reviewer pick.
A shared node is a berth that also carries other scopes' work; the scope's own yard or dedicated
node is excluded. Claims and starts re-read the policy. An unpinned put or resume may wait for
an allowed berth, and this policy never parks queued work or runs its unclaimed-work clock.
With no key the existing rules apply. Unknown values fail closed; this first slice also refuses
`all` until both vendors' confinement can travel inside their own tenant. Reading fences stay
unchanged. `berth REPO --shared-builders HOST` checks this placement policy without probing a
login, contacting a peer or writing a record.

Which work a run was (`work-sizing` S10): its run record's `work` is the one source, matched by exact repo and session
(`runwhy.py`'s `session_links`), never by branch or topic. A builder rotation row and a build's `build-review` record copy
its `original_id` as they are made, null for a session whose records disagree by then and left out where none says; a
finish's loop names the build it lands instead (S11, below). `build_tip` is HEAD as the loop ended, a brief its end put back included, and on a vendor
build's row the commit it handed over (a Claude build's row has none); a land-split names its child step, `split_ref`.
A fix round's run record and rows hold `fix_kind` (`build` or `landing`) and `fix_blob`, the brief as the round was first
written, so an owner's answer or a requeue's note changes neither. `build-review park` writes the stopped build's
`original_id` beside the same `fix_blob` on a log line of its own (`kind: fix-link`), which joins the two across hosts.
A merge run is handed the work of the build it serves (`relation: merge`), and handed none has none. No start, cap or review reads any of these.

Which build a landing was of (`work-sizing` S11): a finish freezes it as it starts, in `autofinish.json`'s `build_source`:
`build_tip`, the commit handed over, and the build's `original_id`. The id is the claimed entry's `work` (dispatch's
own hand-over on a host with no queue), what the run before froze when this one starts at a commit that run left, or the
worktree's build loop's, for the code it ended on however curated, or where nothing else says and only prose followed. Two
that differ leave it null, and where none says there is no key; a finish or a loop that ended here before the entry's work was first put
has no word (a fix round built on another host), and the record a finish leaves here when it ended elsewhere keeps the source,
and in `source_was` what each run whose record it replaced had frozen or landed; a start whose git reads ran out of time marks it
`unread`, and the next asks again; a queue entry takes the work its run planned, a changed brief's too, as that run starts; the finish's own task never stands in. The finish's review loop and its rotation row (the yard's too)
copy both; the row adds `pr_ref` and, once GitHub shows the merge, `landed_head`. A finish that stops and leaves a
landing's `## Fix round` brief logs the same `kind: fix-link` line a park does. A size on the row is null where it was
asked and did not read, and has no key where nothing could ask. A queued finish keeps the frozen `work` of the job it
replaces, but not of one that landed or was cancelled at another commit; from a parked one at another commit it keeps that
job's commits too (`work_tips`), and the start believes the work only on top of one of them. No start, gate or landing reads any of these.

`wharf-runs/bundle-units` is a project-shaped overhead dial, declared default `shadow`, bounded to
`shadow|1|2|3`; `wharf bundle-units --project NAME` is its trial/read-back command. Unset, it reads
the declared `shadow`; a malformed selection or an unreadable config reads `unknown` (exit 2) and leaves today's behavior. Set to `shadow`, each
observation records the advice for 1, 2 and 3 units, with no active advice: below one unit seek a
neighbour once; at either axis's ceiling seek an independent cut; otherwise within. Numeric values
only advise. Every value preserves the legacy step window, fix cap, review floors and divergence rules.
`wharf check` prints the observation; JSON preserves nulls for unknown axes. No live limit is set
by a build. Later lifecycle steps freeze and transport these observations on work records.
Project selection uses the repository folder name in both plan formats, including nested registry keys;
a Course doc in any worktree reads its primary checkout's name, and pair fields are read before `· status:` alone.

Tidy reads updated review overflow comments across pages, including comments on closed issues, as report evidence;
it starts no work from them. Its apply pass runs online TODO lint and saves a count-only daily census under the log
dir's `tidy/days/`, for the rendering host's day-report. Scoped and repository-limited passes leave that open snapshot
alone. Overflow findings alone are enough to publish the pass's report.

The tools after `orca-serve-agent` find the core as wharf does (`lib/core_path.py`) and every peer
through `common.tool()`: wharf (a hard edge: `branches`, `checkpoint`, `session_status`), keel,
plumb's `tier_check`, lighthouse's `account` and the project-management tools `ask`, `helm` and
`helmlib` (absent: a run's prompt drops the ask lines, `wharf check` refuses). Which Mac is which,
who the owner is and where an overlay lives are config, below; the code names none of them.

A landing meeting a build's unwritten split asks the owner through Redesign? (exit 5). It never takes over that
split: finish-phase `split` and `end --outcome land-split` require a recorded round in this session's own finish loop.

A vendor's build ends `land-split` only once origin proves it (a clone with no origin keeps the local road): the branch's
tip is there, and origin's round ref reads back as the split trailer. Anything else exits 2 with the loop open; run the same
`end` again and it sends the trailer already written, never a second one. Another host ends on the split origin holds, or
writes its own where none reached origin. Its hand-over (`vendorhandover`) proves the same tip, trailer and
committed section again when sent and when received; origin that does not answer then refuses nothing: the queue hands a
received finish back, and a send is tried again for about four minutes, then stays unjudged until
`run-vendor … --handover` is run again.

Codex and Antigravity caps use `build-review park` too, including on builder rows. The vendor record's `cap_park`
receipt lets the queue take its recorded fix round as the next step or park its question with `wake: answer`.
It keeps the capped loop's end and session: both cap roads require the session's own next put between that end
and park's receipt. An older vendor receipt without those fields keeps the cap parked for a person.
A Claude build's cap does the same through its supervisor: dispatch reads park's receipt from `build-review show`
and passes it as `dispatch-queue ended --cap-park`, and the settle takes the recorded `--next` only where that
session put it between the loop's cap end and park's record (`park_wrote_next`); else the cap parks for a person.
A Claude build's cap reached in full (as many rounds as the loop's cap allows; a cap ended early takes the fix round)
whose last round left no real finding, every one recorded fixed and each recorded fix showing in the code since the
commit its review read (`fix_slice`; outside prose where a finding names code), with its check green on the code still
at HEAD and no UNVERIFIABLE S1 from any round, takes park's land road instead, the narrow round on or off: no fix
round and no question, a `land` on the round ref (a standing split kept, as a build clean keeps it), the briefs the
cap's end restored taken off HEAD again as a clean end leaves them (kept beside an open owner ask), and the record's `landed` lifting gate's cap
hold, and the run marks the brief's steps done, then goes on to the next step as after a clean end, else hands over as
on a Redesign? answered land as is; /finish's own review reads the last round's fixes. A vendor's cap keeps the fix
round or the question.
A round records a green post-fix check green where the loop ends on it and on its last round, so a repaired green
check at the cap earns the narrow round; below the cap a check repaired after its review stays red, so its review is granted.

Normal dispatch briefs name `Tier: worker`, `sr-worker` or `principal-worker`; omit model, effort and
login flags. Exceptional `--model` or `--effort` pins need `--model-why TEXT`, and a named `--account`
(a preference) or `--account-pin` (a bind) needs `--account-why TEXT`. Reasons travel with the entry and appear in the queue and board;
`--why` remains the host pin's reason.

Typed dispatches schedule directly or put their builds on the fleet queue without laying a ship first
(ships-default S5). The put names the ship and scope the yard's net adopts; the scope's skipper hears
its asks unless `--skipper` names the typing session. Explicit `helm send` of a blueprint remains available,
and wharf's `start_sent` still starts the steps of ships already laid.

`dispatch --ship DOC` refuses when any open code step (`session` or `project`, not `human` and not `lines: 0`) has no `lines:` or a size outside 300–999 (a plan with one open code step is exempt from the under-300 check), listing each offending step; `--size-why TEXT` lets it through and records the reason on each queued entry (`size_why`).

A step whose session names another project F (`| project F`) ships as two branches: its build in F's clone, given the doc at
its fire, and its return in the doc's repo, which lands the stamp and the carry files and which later steps wait on. F's
clone sits beside the doc's under the projects folder, on the worktree workflow, in the same confidential scopes. A build
seeded by hand is adopted only where its brief says `Ship: <doc's repo>:<doc> S<n>`; any other branch of the step's topic
holds it, named. The step-size rule holds such a step alone, never the ship. An attended ship puts again a build or a return
that has no queue entry, in that order, and an unattended one holds the step; the plan names a parked build and the put
that clears it, and gives a lost build's step the line that puts its branch back.

`dispatch --ship DOC --at WHEN` (`"YYYY-MM-DD HH:MM"` or `@EPOCH`, under a year ahead) schedules that whole call, picks and `--size-why` included, as one one-shot on the dispatch host (`wharf-runs/dispatch-host`); nothing is seeded before it fires. Typed on another host it goes there over ssh, and `--dry-run` and `--cancel` look there as well as here; a dispatch host that does not answer, has no clone of the repo, or is left out by the repo's berths refuses it. `--on here` keeps the schedule on the host it is typed on, which must stay up and have a queue home, and asks no other for it: an earlier schedule on the dispatch host that no record names then fires too, as it says. The host that holds the job keeps the doc's row (host, label, fire time, picks, and how its last fire failed) on the fleet's hosts ref, none for a confidential repo: `dispatch --queue --all` lists it from any host, `overdue` an hour past its time, and a new schedule or a plain `--cancel` takes the doc's job off the host the row names. The row is for display: no fire decides by it, and a dead host's is cleared by hand (`dispatch-queue ship-schedule drop --of HOST --label LABEL`). One schedule per doc: a second `--at` replaces the first once the new job stands, `--ship DOC --dry-run` lists it and `--ship DOC --cancel` takes it off (exit 1, nothing stopped, once it is firing). A fire whose ship fails tries again about 5 minutes on, three tries in all, each a job of its own that `--cancel` finds; it does not after a refusal a wait does not mend (no queue home, the chain's bound, the step sizes, a pick, a doc not on origin's main, a confidential caller, no host for the repo), nor where a newer schedule of the doc stands on that host. The row then reads `retrying after try 1 of 3`, or `failed at try 3 of 3`, with why in a fixed phrase and the exit code, in `dispatch --queue --all` and the doc's `--dry-run`; a `failed` row has no job, is never `overdue`, and stays until a new `--at` or a `--cancel` takes it off. When a failing fire stops with no retry (try 3, a refusal, a launcher or lock failure, or a gone repo), it files one redacted host-only logbook card (`dispatch-queue ship-schedule card`, `Queue: a scheduled ship failed on <host> (ship-at-failed)`, `stall` label) pointing to `dispatch --queue --all` and that host's `Library/Logs/claude-weekly/` fire logs (which alone tell of a failure with no `failed` row: the repo is gone or confidential, a newer schedule of the doc stands on that host, or the row could not be written), never naming the repo, doc, label or error, and working with no queue home. A step held because the origin, doc or queue of the project that builds it did not read counts as a failure there, unless the picks leave it out or it waits on something else anyway. A person's retry puts back a step cancelled since the try before it, as any later `--ship` does; an unattended one cannot put a step the failed try seeded, so it ends as failed and names the command for a person. An unattended run never replaces or cancels a schedule a person made. A schedule holds no step: a plain `dispatch --ship DOC` before WHEN queues whatever is free then.

`dispatch --ship DOC` accepts owner picks. `--step S2=BRANCH` pins an existing `claude/*` branch
accepted by dispatch and its dependency reader; `--skip S2,S3` adds held steps, and
`--only S1,S4` replaces the included selection. Picks persist
on origin's `refs/ship-picks/<path-stem>-<sha256-of-full-path>` as an orphan commit with `picks.json`;
with `wharf-runs/neutral-side-refs` on, each pin is stored as `{branch: "claude/host/<rest>", key}`, the key the
SHA-256 of the branch's real name, and this clone keeps `{key: branch}` in `<git dir>/claude/ship-picks.json`;
later runs read them back. `--clear-picks` alone replaces that commit with empty picks, after
checking whether a previous pin's branch still has an active queue entry. Writes use the object read
while planning as an exact lease, under the store's own git identity. A stale lease stops before seeding; an unreadable store requires
`--clear-picks`. If the local pre-push hook rejects the store, refresh it with `repos --hooks`.

As a queued step starts, `shipqueue.py waits` checks the steps before it once more, since one can land part done. It judges
every step the branch builds together, found as the plan finds them, with the picks fetched anew. Where a fetch or the picks
store fails it reads this step's own `after:` in the doc alone: a refusal then ends in `[from the doc alone: <cause>]`, and
a pass is logged as "could not tell" and starts.

An older store with only a sanitized path has ambiguous document identity: normal reads refuse
it. Explicit `--clear-picks` creates this document's separate empty store, checking every pin the
old payload still names (even where the rest of it is invalid) for active work, and leaves the legacy ref untouched. Reapply reviewed
picks in a later call.

Typed picks require an attended caller; `--dry-run` previews them from any caller without writing
picks or queue entries. A pin conflicting with another branch's queue entry names that entry and
its waiting dependents to cancel first; the branch the step's status line or discovery would give it counts
too, even where that branch's brief has moved on to another step. A clear conflicts only where a step would leave the branch that
is running it. A pin decides its step until it is replaced, whatever the step's status line names: once its
branch has landed part done or is gone the step is held, and `--step` pins the branch of the rest. `--clear-picks` then ships every step no
longer held, so preview it with `--dry-run`. `--skip` and `--only` are judged per shared branch:
when a pick excludes every open step on an unqueued branch, or splits it (some steps included, some
excluded), every step on that branch is held (naming the split) rather than half-queued; already-queued
and live branches stay running with an explanatory note (`live work is never cancelled`). A step counts to the
branch it resolved to, not to every branch whose brief names it.

A caller that needs cancellation completed sets `DISPATCH_CANCEL_CONFIRM=1` on `dispatch BRANCH --cancel`.
It requires exit zero and the line `dispatch: cancellation confirmed`. The queue and each peer must
confirm completion; an unread queue, pending outbox, live entry, remaining job or unconfirmed peer returns 4.
Peers running an older dispatcher cannot supply a receipt. Ordinary cancellation retains its best-effort exit.

The armed helm tick also finds completed builds whose own finish never started. Its `--by lander --road done`
requires a full review loop on the exact tip with no open findings, held only for a recognized transient reason
or left without an end after its run died (its last check green). A current queue read must show no active entry
anywhere; a dead host's claim must be reaped first, and no live session may hold the build. Under the queue ledger
the held loop's job parks `review-held`; `parked_put` takes this road's finish over it at its tip only when its reason
is one of the transient words (queue_holds' `done_held_park`). It needs the consent the build's own hand-over
needs: a `default` branch dispatch started with a hand-over (`handed`: the switch on at its start, a fix round, or a
fleet hand-over), on a Mac whose landing switch is on, or a fix round. The road spends one start per tip in
`lander.json`, and keeps mode `ask`, owner holds (an unmarked `hold`; build CI's own is `/finish`'s to take off),
binary and launcher gates. `/finish` runs all its gates and judges review coverage afresh.

Before the last whole build review, complete the wrap-up and run `build-review prepare WORKTREE
--message-file FILE --brief FILE --base origin/main` (use the configured main ref). The message file
holds the final subject, why and co-author trailer. Preparation keeps checkpoints on `<branch>-raw`,
saves the brief's intent in the git directory, removes that brief and its sidecars, curates one completed
change without changing its wrap-up tree, rebases and publishes with an exact lease. It refuses a remote
edit this build lacks, a rebase conflict or a failed final message scan. It reads the open PR's hold first and waits
for GitHub's hourly limit to reset, up to 25 minutes (65 for a vendor launcher, `BUILD_REVIEW_HOLD_LIMIT` in seconds);
a later reset exits 75 with its time on stdout: a vendor build is queued again for it, a Claude build sleeps to it and
prepares again. A later whole round repeats
preparation without `--brief`; a narrow round retains its existing slice. Vendor launchers do this
before their whole reviews too. Prepared checks use `--ci-no-merge`; nothing here readies or merges a PR.
The vault (an `in_place` path `pr route` reads as tracked) keeps its checks and whole review on its existing
history road; a scope's knowledge home, its `in_place` git-ignored, is reviewed as a plain PR repo.
Before removing a brief, preparation pins its source commit and atomically saves a `phase: preparing`
receipt with its intent. Failures retain that evidence for tier, step and decision gates. Successful
publication atomically replaces it with `phase: published`; only published receipts prove preparation
completed. Unreadable receipts hold the gates and cannot be recorded as absent evidence at a clean end.
Both workflows are checked again after fetching, before any history rewrite. A held, capped, asked or diverging build,
or a clean or land-split one with an open owner ask, restores and commits its validated saved brief for redispatch;
the vendor launcher publishes that commit. Dispatch's ask-end settle publishes a brief still missing from origin, the
brief alone; where it cannot, the end settles `asked`, pinned to this host.
A build that stops before its end gets the brief back at dispatch's fire (`build-review restore-brief`), from this
host's receipt or, on any other host, from the intent preparation publishes to origin's
`refs/build-intent/<branch>` (overhead-s7 D2-C); the loop's end retires that ref (a clean or
land-split end, `checked`, or `park` sending a capped loop to its landing leaves in it what another host needs to land the build; `fetch_landing` there reads it back
verified whole, and the claim of a finish entry that names its commit, `finish.evidence`, installs it before it starts;
the claim of one that names none asks origin and installs what is there for
its tip, bar a host's own put from its own preparation; a resumed split's end leaves none, its brief standing at HEAD)
and archiving the branch deletes it
(wharf's pre-push allows `refs/build-intent/claude/**`).
Until then a spawn's `.review` left the branch with its brief, so the put-time spawn readers (the queue's route
and claim, dispatch's first judgement) judge the preparation's source commit in place of a tip without its brief
(`build-review prepared-source`, overhead-s7 D4-A): a prepared spawn queues in `local=_spawn` as it did before.
The commits of `refs/build-intent/<branch>` name no login, host or branch: a fixed `.invalid` identity and subject, and
with `wharf-runs/neutral-side-refs` on a `branch_key` for the branch. The briefs in it stay as written, live and ended,
and its bundles hold the branch's own source commits, so a host either one names shows until the archive. Once origin's
intent is retired, `intent_ref` leaves this host's receipt, and the queue sends the next step to no host that would find
no brief (node-identity-redo S11).
A finish put of a prepared landing names that commit and leaves its source host where `build-review evidence` proves it
(below) and nothing else pins the landing; else the landing stays pinned there, its pin's words giving the cause, and a
host that claims no finish, or whose landing switch is off for a handed one, refuses it. A handed fix round passes the
switch on any host: where the preparation took its brief off the tip, the put and the claim judge the brief's blob
against the commit the evidence says the preparation took it from. A claimer they do not convince hands the landing back
and skips it for an hour, and no other host waits. Vendor hand-over's existing evidence transport remains available.

The loop's text is one template, `lib/review-loop.md`, each line marked with who reads it. Dispatch puts what
`build-review prompt WORKTREE --mode build` prints in a build's prompt, handing its own values over as JSON on stdin, and
starts no run where that fails.

A person's own session can run the same loop before `/finish`, as the phase `attended`
(docs/attended-review-split-2026-12-22.md S11). `build-review start CHECKOUT` opens it against the repo's main, and
refuses, saying why, an unattended caller, a landing, a checkout another session is at work in, and a branch
with nothing past main. Then `round`, `narrow`, `cap`, `end` and `show` take `--phase attended`, as review-gate's `plan` and `merge` do. The loop reviews the branch's prose as well as its code: a
CHANGELOG line changed after a review owes a round, and main's own beside it does not (at the cap no round is left: the clean end takes it unread and says so). `covers` credits a clean one as it
does a build's (S3), to the session that ran it too, so `/finish` skips its review of the same code; code changed since is
reviewed again, bar a check's fix in tests/ alone. A stop on the round ref after it, another host's too,
takes the credit until a loop ends clean, lands or splits; a go-on does not give it back. A change with no code is held to
its prose, bar its own `docs/handoff/` files taken off and plan steps stamped done. Of a build's loop and an attended one
the newest is judged; the yard, which lands builds alone, looks past a clean attended one. `build-review compare` prints each attended loop's size, rounds and
reviewers, and which `/finish` skips stood on it.

`build-review prompt CHECKOUT` prints that loop for the session to follow, from any folder of the checkout: the wrap-up and
the pull request's text first, then `start`, the rounds with `--phase attended`, the check, and what to ask the user at a
stop. It is a build's text less its preparation, park and next dispatch. It refuses, saying why, a folder
outside git and a host without wharf's `review-gate`. No skill names it yet.

A loop that ends `cap`, `held` or `diverging` writes a `stop` on the branch's round ref, and `start` then opens no other,
in any session, worktree or clone that reads that ref, until the user says so: `build-review start CHECKOUT --go-on "<their
words>"` records their words there and opens a loop with a new count (S12). A build's `cap` and an armed divergence hit
nobody answered ask for the same word. A clean end, a land or a split lifts a stop too; a round never does. A held loop's
own session may go on with its next round while the cap leaves one, or at the cap to record the green its last round owed on the code it read, but never past another loop's stop. A cap or a held stop never holds a landing. An armed hit does until the go-on,
"land it as it is" included, or the owner's answer to the `Redesign?` item an unattended run wrote for it. The round ref reaches origin from a `claude/*` branch alone, so a stop on any other branch, or
one whose push failed, is seen in its own clone only; and where origin's ref does not read, `start` opens on what the clone
knows and says so. The user's words travel with the ref: whoever reads origin can read them.

An attended loop runs in a guest clone too, one whose origin is not the registry's `owner_account`'s or a twin's owner's
(S4). Nothing of it reaches that origin, and the loop asks it nothing: the round ref stays in the clone, so a stop made
in another clone of the same repo is not seen. A registry that does not read counts every origin as a guest's. A build's
round ref is pushed as before, until an attended loop has written on it; the push then says that it was not made.

`build-review covers CHECKOUT --handoff` is the read before a publication no `/finish` follows: exit 0 only when the
branch's newest loop, attended or a build's, ended clean, the checkout is clean, and HEAD holds what that loop ended on and its last review read,
prose and tests included. Fixes below the bar in the files their findings name, plan steps stamped done and the branch's own briefs taken off are the only
moves it takes; main moving on is none. A clean end at the cap over an unread change, which `/finish` would review, is no
yes here. It fetches nothing. With `--json` it prints `covered`, `why`, `tip`, `base` and `ours` (whether origin
is ours, not a guest's), and the yes is that tip's alone.

A Codex or Antigravity session a person sits at names itself, `--session codex:<id>` or `antigravity:<id>`, on `start`,
`prompt`, `round`, `narrow`, `cap` and `end`; every command those print carries it. The loop is then that session's own,
and `/finish` credits it only where the owner's word on that vendor's reviews allows, as for a build.

Each build loop's end saves `coverage` in its worktree record and durable log: `version: 1`,
`covered`, `why`, `at` (epoch seconds), `tip`, `base`, `base_tip`, `reviewed`, `code_hash` (the
whitespace-sensitive code diff hash). `preparation` carries the raw backup and prepared tip/base
when preparation ran. A negative result still ends the loop and leaves review to `/finish`.
The receipt also keeps `intent` (the brief text), `brief_path` (its original relative path) and
`brief_tip` (the original source commit, kept across later preparation), `older` (the older briefs of the
topic it took, with their `.review` and `.save`, as the HEAD it took them from held them) and `older_tip` (that
commit, pinned) for another host; its `brief` path is local to the source host. A restore commits each older brief
on its own, in date order, then the dispatch brief, and moves the branch once.
`build-review evidence WORKTREE` says whether a finish put of HEAD may name its evidence on origin: exit 0 and the commit
where origin holds, now, what this worktree's preparation and ended loop gave it; 3 not proved; 4 could not tell.
`build-review covers WORKTREE --json` returns a fresh object with the same shape, exit 0 only when
covered. A later landing must rejudge its current tip: a saved yes never grants credit for a move.
The build's end judges prospective credit for another session; an ordinary read still refuses
its own session's build record (an attended loop's it takes). Older records have no snapshot and keep the existing live judge.

On a node, `node-up` and `builder-host make` give each login a saved git identity:
`yard node agent`, with `<login>@yard-node.invalid`, never the node's tailnet DNS name.
An existing `<login>@<tailnet DNS name>` address from an earlier setup is rewritten to
`<login>@yard-node.invalid`, except one set in an included file or more than once: setup fails
until it is removed by hand. Any other name or address stays as set, a builder's earlier
`Regatta builder` identity included. Both setup verdicts
ask `git var GIT_COMMITTER_IDENT`, and `builder-host check` reads the builder's
saved identity independently of a temporary identity in its caller's environment.
Dispatch reports a failed `--after` merge's git error. Unmerged paths mean a
conflict, which goes to a merge run; other failures return a claimed entry to the fleet for another host.

Finish launches ask `account pick --for finish`: lighthouse's live `week-max-finish` may raise their
week ceiling without raising a build's. `autofinish-run` gives each pick attempt a fresh pipe receipt,
including the cached retry and a claimed finish (after the queue's `mine` check). Its detached
`dispatch --start` receives a separate receipt, consumed before its own auto or bound picks and
removed before the session starts. A bare purpose flag or environment word grants no allowance;
subsequent builds use the normal ceiling. No existing purpose marker was present on these roads.
The sweep and dispatch's completed-build handover also use finish receipts for their cached and
fresh landing preflights; a build's `--if-room` check keeps the normal ceiling. Since 2026-11-17 no
landing pauses on a tight week (the owner: no budget guard on autofinish): the account pick alone
decides rules A to M, dispatch's handover and helm's relaunch, while builds keep the pace rule. Past a
login's line a finish is refused, and the pick's `none` then stops every rule: a deployed branch waits there. Landings are Claude sessions: a Codex or agy login's line is judged by `account`, and has no effect
until a landing runs on that provider.

Blueprints written by `pickup seed` use `steps:`. `wharf check` and `wharf apply` accept
legacy `blocks:` too, refuse a blueprint containing both keys, and keep existing accepted
digests valid. New plan records use `steps` and task fields use `step`.

A ledger finish's `finished` word carries its PR, readied head, job ID and lease number. `pr ready` freezes
that head in the owning finish's protected state; a later commit in the same session cannot replace it, though the
word also carries the finish's other own heads (each earlier ready of that PR, each head `check --ci` pushed for that branch in the same session, and the head its session ended on where its own last push sent it, read from that push's report even once the PR's
merge has deleted the branch).
`launched` becomes `landing`, kept until that PR merges at one of those heads, or at a head `pr restack` made from one,
which its comment on the PR records (posted by the repo's OWNER, the registry's `machine_account` or the sweeping token's own login). A different merged head parks; a closed unmerged PR
or 48 hours without merge proof parks with the lander's wake. A stopped finish keeps its gate, and the lander's
existing road predicates and caps still judge a wake. A run that never started queues again under its host budget.
The supervisor's end and waiter's result fold into one attempt in either order. A hand landing needs
`landed.judge`; non-GitHub finishes verify their own session's recorded final head on local main (`none`)
or current origin main (`git`). Queued local-only work and a finish without a confirmed first push stay queued.
First-death parks reach the existing automatic retry; its second-death cap and same-tip refusals still hold.
Done entries alone expire after seven days. A vendor pre-flight
fallback and every automatic vendor failure retry settle the same job; retries use its common step budget and
backoff, and keep the sole builder eligible after that backoff. Held and review-capped vendor ends park as unfinished; a lifetime cut goes on twice.
A hold or failed end coded `merge`, or `sandbox` with a pushed snapshot, takes one Claude remedy run first, once per job, code and main tip (park-prevention S3,
`holdcode.REMEDY_READY`): it settles the merge or publishes the builder's snapshot, and the step goes back to its builder. A second
such end on that tip, or a remedy run that held, parks for a person.
A step parked because its `--after` merge of main conflicted at its start is queued again by any host's sweep once git's dry merge of
origin's two tips is clean, at most twice a step (queue-no-eat S11).
Redesign? questions answered A or still open, a Cap park answered B, and open or unread Cap park items require the Claude build prompt.
A `Redesign?` answered B (continue) or C (land as is) does not, while the newest brief's `work=` matches the armed `road=ask` round on the newest copies of the branch by ancestry:
- For B, once main is merged the vendor run takes it with `build-review answer --vendor`, which judges
  it again and goes on only where origin was read to hold the `continue`, bound to the hit, the item, the answer's commit and the branch's tip;
  the review loop then has one more cap, once.
- For C, before any builder turn or merge of the launcher's own (dispatch may have merged main before it started), `build-review answer --vendor` validates the clean worktree and answer, stamps the committed brief's S8/S9 step targets in a disposable clean checkout of the validated tip (adding a zero-change forward commit if none remain), validates again, writes one `Build-review: land` commit on the inspected round parent naming the session, full hit, doc, item, `pick=C`, answer commit, committed `brief=<path>@<blob>`, resulting `tip=<sha>` and `work=`, and pushes both refs atomically with dual exact leases (`--atomic` + `--force-with-lease` on both old tips), moving local refs only once origin is read back holding both SHAs. Any stale lease, dirty tree, changed choice, failed stamp or unsupported atomic push publishes nothing locally. Limit, retry and fresh reruns read `standing_land` across the newer of local and origin round refs (`build-review standing-land`) rather than trusting `state["review_mode"]`, keeping the original `land_session` and running zero builder turns; a park land, a legacy land or a `completion=` pilot trailer never stands, an uncommitted brief edit is ignored, and a later task on the branch proceeds normally. Dispatch asks `standing-land` before it merges main for a vendor's run, and leaves a landed tip as it stands (once `/finish` curates or rebases the branch on origin, `standing-land` clears so a vendor landing review can run). After a push timeout, `_land_publish` reads back both refs on origin (confirming a matching pair, revalidating and retrying once with dual exact leases if unchanged, and holding partial or unreadable state for reconciliation). Before handover (`run-vendor` and `vendorhandover.py`), both origin refs are read back and verified against the landed tip, committed brief, answer history and latest applicable decision (reconstructing the handover even in a fresh clone, ignoring stale receipts, rejecting park/legacy/pilot claims, quarantining an unfinished pilot claim to that attempt alone, and keeping `/finish`'s independent landing review uncovered by `build-review covers`).
A question nobody wrote yet (a run that died after its round's exit 5) is written, relayed and
held by the vendor run before any turn, and so is one whose item was committed here and never reached origin (a refused push). All three are only for a hit whose round ref says `road=ask`, on the newest copies of the branch by ancestry.
A B taken by a run cut before its first round is the next start's too, while the newest brief asks for the same work: a later step's brief, or a section added since (a fix round), is built as any.
A B or C whose hit was on other work than the newest brief's is a Claude run's, and `stands --vendor` says so too: each round a vendor run records holds the
digest of the brief that run was started on (`work=`), and the newest brief must have the same. A round without one, a Claude build's, never passes.
An unwritten question whose doc does not read, whose worktree has uncommitted changes, or whose builder's own pre-flight fails (a spent login too), stays a Claude run's.
A round ref, an origin or a copy of the branch that does not read is never "no question": the pre-flight waits (exit 4), and dispatch
draws and keeps no arm (`stands --vendor`'s exit 2), so a step not yet drawn goes to a Claude run.
The owner's stored answers do not require the Claude build prompt: every build's fire, Claude's, Codex's and Antigravity's alike, applies, commits and pushes them through
`bin/answerapply.py` before the run starts and before it merges main, and names them in the prompt.
A Cap park answered C ends the vendor run held before any turn, the branch unchanged (bar an `--after` merge dispatch made). The newest copy of the branch by
commit ancestry (here, `origin/<branch>`, origin now) holds the answer; copies that diverged must carry the same one.
An answered A passes `parked --read --vendor`: the vendor build records it as taken with `parked --vendor`
and fixes only the findings in the brief's Build fix round section before its review loop.
Their pre-flight refusals take that same-job fallback as waits even while a builder draw stands; no vendor turn
ran. A claimed entry whose pre-flight meets an open owner ask (an unanswered Redesign? question or Cap park item,
`open for the owner: <doc> <D>`), drawn or typed, parks on that ask instead (park code `ask`, wake `answer`,
carded), so no builder row claims it again until the answer's resume queues it. Host pins remain in force; an entry pinned by
type or login to a builder row, which no Claude run starts on, is refused for good with its card, and
an unconfirmed fallback skips this host the hour. A genuine vendor setup failure, or a
`build-review` that could not judge the branch (`parked --read`'s exit 2 counts as an item only with its
stands line), keeps its draw and arm classification.
These words and the moves log stay in the confidential scope's own shared store or local store when it has none.

## Idea receipts

`dispatch-queue idea read|close --repo REPO --attempt TOPIC` resolves an idea attempt without its branch name.
Both read authoritative storage; neither uses cached or speculative outbox evidence. JSON carries `state`,
`destination`, `attempt` and `idea_receipt`: `admitted`, `terminal`, `sealed`, or `absent` (read only). An unread
home or uncertain publication returns `unread`, `why`, and exit 4. Other states exit 0.

Close seals an unused attempt on admission's publication lease, or returns the receipt that won first. It permits
unattended narrowing, starts nothing and cannot cancel a job. A matching unreceipted job prevents a seal. Puts,
replays and resumes cannot cross it. Read is safe in a session; live close is the starter's or an explicitly
requested operation. `--why` records a one-line reason; optional `--branch` and `--seed-tip` retain known seed facts.
An idea lives in its repo's own queue alone: a put, read or close asked from inside a confidential scope for a repo outside
it is refused or `unread`. A linked worktree reads as its primary checkout.

Terminal receipts keep the admission plus `terminal: {at, by, job_id, entry_id, proof}`. The queue's proof road is
`landed`, `cancelled` or `superseded`; a parked job remains admitted. Cancelled work still held to a run or pull
request needs further proof, and a landing over it is refused. Ordinary cleanup never prunes receipts: they await Helm's explicit release, no
earlier than 90 days after the row ends. Recovery from an older writer remains a prerequisite to activation.

## Parked jobs

An attended owner can answer a parked ledger job with `dispatch-queue unpark QID --job JOB
--park-at TIME --lease-n N` (or `cancel` with the same identity). `--changed-brief` acknowledges
a newly published brief for that branch topic. `--dry-run` checks the answer without applying it.
The exact park is rechecked at the write and on outbox replay; an answer never resets another
job's budget. A typed `--why` reaches the fleet's moves log, so a confidential scope's session answers
without one. A landing whose run ended on its tip takes no `unpark`: a new commit, a fix round, or a cancel and
/finish goes on. Helm's `ask answer queue:QID retry|cancel|brief` is the owner-facing road.
`health --cached --json --store fleet` reports this host's last fetch without network access;
its `ledger_ready` is null because the live protocol switch was not read. `activity` counts the
last 24 hours' puts (the lander's landings among them), distinct jobs that reached done (landed, superseded or cancelled) and park transitions from the moves log.

### The park pass

One pass moves parked jobs once their cause is proved gone (docs/park-wakes-redo-2026-12-22.md): the sweep's, after its
claims, and `dispatch-queue lift --cleared` by hand, the same code under the same rules. `wharf-runs/redrive` switches it:
`off` looks at nothing, `dry` (the default) logs what it would do (`redrive-dry` in `queue.jsonl`) and moves nothing, `on`
moves at most `wharf-runs/redrive-per-pass` (3) parks a pass, of every store and kind together. It takes the oldest park
first, starts no proof past two minutes, says how many it did not reach and goes on from there next time. It holds, and says
why, while the studio brake is on or cannot be read (a builder user never can: its owner's pass reaches the same parks), on
a retired or writes-only host, in a DarkWake, for an unattended session, and while another pass of the host runs. The switch
and the brake are asked again before each park, after its proof, and once more, with the park itself, between a start's or an
ask's reservation and its going out. It never moves the owner's parks, nor built work but
a landing its own host has switched off, which an eligible peer takes once (D4-C below). `on` also moves the cards of machine parks: none at settlement, one from the pass
once the park is 48 hours old and nobody has taken it, asking its skipper first where this host can reach them, with cards outside the cap. The card
follows at once when that ask arrived or failed, and when the last ask before it failed. Where the ask told nobody, or how it ended is not known, or the next
try is not due yet, the card waits for another try, `wharf-runs/handback-wait-max` (2 hours, so to hour 50) at most. Switched back, a sweep files at 48 hours the cards
this host held back, and at hour 50 one a finish still owes by its queue entry, since another host may be `on` and ask first; `off` and `dry` card at settlement as before. An owner's park is carded at settlement in every mode, under a
receipt on its queue entry that peers read, and an `on` pass cards, outside the cap, one whose settlement could not. With `on`, a
finish that ends `failed`, refused before it started or failed as it ran, files no `queue-failed` card at once: the park the next
sweep makes of it takes the card as any park does, its 48 hours counted from that end. One whose `queue-failed` card went out in
`off` or `dry` is not carded again once the entry says so. Where another branch takes the key before that sweep, the put files the
`queue-failed` card of the finish it displaced. In `off` and `dry`
a receipt that cannot be written never costs the card, and a sweep shares the receipts of older cards, three at a time. A row moves only through
the proof `redrive.py`'s `HANDLERS` names for it. A handler that lands by a lander road names it
(`stop`, `restart`, `stand`: `autofinish-run`'s header), and `autofinish-run lander armed --road R` answers 0 only on a host whose own
sweep serves R: the landings switch and `wharf-runs/redrive` on, and a sweep's pass in the last two hours. `--dry-run` always lists, whatever the switch says;
under the brake or when the scope registry does not read, it probes nothing.

A finish stopped on open document items (G4) goes through `stand`: once every open item may stand and is due, the pass runs
`autofinish-run lander stand`, which commits the marks and stands in the branch's worktree, then puts the landing. An item that is
the owner's leaves the whole set alone; a deadline not reached, or a preparation that wrote nothing, gives the try back.

A stopped finish on its park host can put its landing through `stop` (G1, G1r, a cleared interruption or an unlanded
branch delta) or `restart` (G11, failed or died). The launcher proves the cause at the put and again under its start
lock. Required checks, current review coverage, the exact origin pair and existing holds still decide whether it
may run. The queue retains one reservation until the run starts or a refusal is confirmed; waits and expired
pre-start claims refund it once and retain backoff. A refunded queued retry regains its charge and a fresh
reservation atomically with its next claim. The same-tip death count survives replacement. Three stop tries per
code and tip, and one restart across the
restart family, bound it. A spent or terminal cause offers its skipper the landing again. A workflow refusal keeps
its pin and host exclusion until a fresh read verifies that repository's actual push credential; a changed credential
invalidates the clearance at claim and start. A new tip's or a person's put, a person's unpark and the pass's own put
mark the kept clearance for fresh proof: peers still read that host's word, and its claim proves the present credential
afresh and replaces the marked slot, regardless of a recent eligibility proof. The exclusion holds landings alone, never a
build, and passes a later tip whose diff was read and changes no workflow file (`wf_tip_moved`, `workflow_free`). Old workflow refusal stamps, including
saved text clipped after a long host name, do not override retained peer clearance; unrelated saved refusals still
hold. Every queued finish rechecks any consumed clearance under its start lock. Denied digests stay in `wf_denied`
independently of that slot: a credential GitHub
refuses after clearance never clears again on any host, through another host's claim or a later put. A token whose workflow permission cannot be proved is offered to the
skipper with the restart unspent. The shared pass remains dry by default.

Every refused host's claim needs its own fresh, non-denied workflow proof, even with an absent or peer-owned
clearance slot. A failed final proof submits no claim and frees its local reservation; the queue reducer checks
the proof independently before spending a lease or replacing the slot. Peers still read the retained clearance.

An accepted replacement finish uses its own start authority: an obsolete refunded retry is closed, with its
historical spend retained. A late refund of the previous finish neither delays the replacement nor grants it
the previous retry's authority. A changed entry that was never accepted as a replacement still fails the retry's
identity checks.

A build a failed service stopped (`transient`) wakes once that service answers the same read again (`transient_wake`). Its
launcher names the service on the run's record, from the stop's own type (`holdcode.transient_evidence`): GitHub, where
`build-review prepare`'s read of the branch's pull request ended on a 5xx, or the owner's Antigravity routing verdict, where
the fence could not say (a timed wait today, so no build parks on it). The proof is GitHub's fresh answer to that read, or a
routing verdict this host's owner published after the park. A park whose words alone say `HTTP 503` names nothing to read: it
is never woken, and at 48 hours its skipper is asked and its card comes. Once its three tries at one commit,
its two wakes or its step's attempts are spent, its skipper is asked.

A build parked with no brief (`no-brief`) wakes once origin's own branch holds the dated brief a dispatch would read there: a
plain file that says something, never one in a worktree alone. Its card goes out at 48 hours as any other's. At 14 days, and
only once that card is out, the job is done as `superseded` where the branch still holds none and nothing could bring one
back. What could may be on one host alone, so the entry carries a notice of the end two days before it (`redrive_end`), and
each host that can restore the brief, or cannot tell (an origin that did not answer it, a tree, a receipt or a probe that did
not read), puts its own word on it. No host ends the job while one stands, however long the host that gave it sleeps, and the
listing names one. That host's pass takes its word back once it reads every source and finds none, or has no clone of the
repo. A host the entry names, the one that put the job (`from`) or one that ran it (`ran_on`, its history), must say that it
looked and holds nothing before any host ends it; one asleep, or whose switch is not `on`, holds the park until then. A retired host is not waited
for. A host the entry does not name, whose pass did not run in those two days, is not asked again. A builder's home says
nothing, so a job that ran on a builder is never ended here, bar one that builder itself parked.

Each host asks `build-review restorable <repo> <branch> --tip SHA`, which reads what `restore-brief` restores from (a
preparation's receipt and record on this host, the newest build in the log it reads, origin's `refs/build-intent/<branch>`,
the `.review` kept on the branch) and changes nothing. It exits 0 where one of them holds, 3 where none does, 2 where it could
not tell; only 3 ends the job, and it is asked again just before the write. Where this host's copy of the branch is ahead of
origin, it asks for that copy. A brief that can be restored keeps the park: dispatch the branch to restore it.
The queue's closer then says the end on that same card.

The other move is the ask. A park no machine can move (a build that committed nothing or could not be proved, a
spent budget or remedy, a refusal, a vendor hold its remedy missed, a failure no row names) is told to its scope's
own skipper over Talk: what stopped it, how often it was tried, what it needs and what to offer. So is any other machine
park once it is 48 hours old, just before its card. The job stays parked and
nothing of it is approved. The first ask is due at once, the next ones 10 and 20 minutes after the last, three at most for
one job, stop code and commit, whichever hosts send them; a later park of the same three gets no fourth. The try is reserved
in the queue first, and a delivery is recorded only on Talk's own `sent`, for that park alone. A host with no Talk key,
address or plan, or no road to that scope's yard, leaves the ask to another; so does one that has no such road and found the
skipper the job's put named not there, once it has looked. Before those
48 hours, a cause whose own proof is not built yet only says what it waits for.

A queued job that waits on another branch (`--after`) is asked about in the same way once that branch is proved dead: every
job of it in every store has ended by no landing, and its work is not on main. The skipper is asked to offer a redo of that
branch from main. The job goes on waiting with its `--after` as it was, and nothing starts it. One delivery serves one end of
the branch, also where the job is put again or moves between its scope's shared store and a host's own folder: a new run of that branch that dies too is
asked about again. The branch, the job and origin are read once more between the reservation and the send. GitHub is asked about
a branch only where the ask could go out from this host now, and its answer serves this host's passes for 50 minutes
(`redrive-probed.json`). Where it cannot be told (a store, `after-seen.json` or this host's run records that do not read, an open
pull request, a branch never seen on origin, a run that may still be live), where a redo of the branch has merged already (the
by-hand listing names it, and so does an after-gone card filed after it merged), or where the branch's name may not leave the queue, nothing goes out, and `--dry-run` says so.

## Child links

A run dispatched from a Claude Code session nests under that session in Sheepfold. Once the run is
queued, scheduled or accepted by a peer, dispatch silently writes `<child session id>.json`, holding
`{"parent": "<calling session id>"}`, into the home folder's `.sheepfold/children/`. The parent and child
IDs travel with the job; the run writes the link again on the host where it starts and records its
`parent`. Link writes use a temporary file and rename, prune links older than 14 days, and never
prevent a run when the folder cannot be written.

Retries take a fresh child ID under the original parent. A rebuilt resume keeps its recorded parent;
a plain `--resume` keeps its existing session and link. Probes and dry runs write no links. `--start`
links only a calling session. Links live on the caller's and run's hosts: a chain crossing hosts, or a
step handed back after its first claim and run on another host, may show outside the original parent's
group on a machine that lacks that run's link. A run started through the confidential door carries no
parent: the door drops the caller's session.

## Declaring a host's pin reasons

A typed root `dispatch BRANCH --pin HOST --why "physical: needs the attached device"` keeps
its hard pin only when HOST declares `physical` in the enqueuing host's config map,
`wharf-runs/pin-reasons`. The key uses the
other host maps' form: `host:id description`, one short lower-case id (letters, digits and
hyphens, starting with a letter, at most 40 characters) and a description per line; repeat
the host for each reason. For example, `laptop:physical attached USB device` and
`buildbox:store host-local store`. The overlay may split those words over lines, and a bare
`host:id` with no description declares too (a trailing `# note` or `(note)` is the core's note
form). Host names compare case-blind; ids compare exactly. The reason id begins `--why`,
followed by a colon, whitespace or the end of the text. `--pin here` reads this host's
declarations. A module may also ship a reason in its own `settings/pin-reasons.json`
(`{"reasons":[{"id", "branch", "description"}]}`), valid on every host for the branches its
pattern matches: shakedown's `canary` keeps a canary build on the builder row it tests.
`dispatch-queue pin-check --pin HOST --why TEXT [--branch B]` prints the accepted id (exit 0)
or the demotion line (exit 3).

An unknown reason, a missing host list or an unreadable key demotes the pin to `--on HOST`.
Dispatch says so on one line with the accepted ids and declaration key. That preference
keeps HOST first, then any eligible host after PREFER_GRACE or once HOST finds no room.
Missing `--why` still refuses the call. The owner's force road is to declare the new reason
in config first, then retry the pin; sessions never write this live key themselves.
A demoted root request supersedes an older typed pin on the same queued or live step.

`dispatch --queue --all` marks existing typed build pins with no declared reason as
`pin reason undeclared`; `--json` exposes `pin_reason_undeclared`. Listing changes no entry.
An inherited `--next` keeps its pin and `pin_why` even if its old reason has no declaration;
so do the board's and `dispatch-queue repin`'s fixed reasons. The queue's `held_here`, helm's
stall retry, remote-less repos (a typed pin there takes the forge-none reason and is never
judged) and internal finish pins (including the lander's chain relaunch onto a ready PR) keep
their existing rules.

The internal marker `DISPATCH_HOST_PIN=1` is a hop word, honoured only on dispatch's own roads:
a fired one-shot's plist, the ssh hand-off (which adds `DISPATCH_HOP=peer`) and the lander's
fix-round build (`DISPATCH_HOP=lander`, so its host-local cap and hold still pin it). A caller
that sets the marker itself reads as a typed `--pin` and must declare its reason like one.
Harness `--on HOST` sends a typed `--pin HOST --why "harness: …"`: HOST keeps the run when it
declares `harness`; otherwise the record says `pin_demoted` and the run only prefers HOST.
Harness refuses `--on auto`. A blueprint step's `on:` prints `--why "blueprint: …"` alike.

## Switching a host's lanes off and on

`dispatch host off [HOST] [--lane builds|finishes] [--why TEXT]` holds HOST's new claims from every
queue it claims from (the fleet's, a scope's shared store, its own node-local queue) at its next claim, from any host (a phone session's included), with no config copied:
the word is `switches.json` at the root of `refs/regatta/hosts`, which every writer of that ref
keeps. `dispatch host on …` opens it again; `dispatch host` (`--json`) lists every host this host
knows of (the config's and the ref's) and its lanes. HOST defaults to this host. Lanes: `builds`
(every entry but a finish) and `finishes`; with no `--lane`, both. A host's name covers its builder
rows (`<host>-gpt`, `<host>-agy`): `off <host>` holds all three, `on <host>` opens all three,
and a row's own name switches that row alone. Off holds new claims only: a run already going
finishes. A switch entry that does not read holds its name, a file that does not read holds every
host, and a home this host never fetched holds it too (fail closed); no word opens a lane those hold
but the lane it names, and the owner's next word rewrites a torn file with every host this host
knows (its config's, the hosts ref's rows, and each builder row's host) switched off, then the word (a git read that fails writes nothing). Each lane records
who switched it off: an unattended run may switch a host off, and on only a lane its own session
switched off. An `on` keeps the entry, its `on` naming who opened each lane, when and why, so a
lost off reads in `dispatch host` (`<host>  on — switched on by …`) as someone's word, and each switch
commit's message names the word and its host (switch-wiped, 2026-11-21: two ons erased a host's off
and nothing said whose; no other writer of the ref has ever dropped the file).
An off may end by itself, and a program may be held to the off it wrote (node-autoscale S3). Each is judged on the
tip the write replaces, and a refusal writes nothing (exit 2; 4 where the switch file does not read):

- `dispatch host off HOST --for 30m --why MARKER` (`m`, `h` or `d`) is a lease: from its end on, its lanes read as on
  with nobody's `on`. The same line again renews it, until its end. It is refused where any lane of HOST is off under other words, or
  under the same words with no end. A first lease also counts a lane off on HOST's builder rows, or on the host a
  builder row belongs to; a renewal does not.
- `dispatch host off HOST --only-why MARKER` turns the lease into an off with no end, and is refused where a lane it
  names (both, with no `--lane`) is off under other words.
- `dispatch host on HOST --only-why MARKER` opens only the lanes these two wrote off under MARKER, and leaves the rest
  as they are, a person's off in the same words among them.

A plain off over a lease always replaces it, with no end; an unattended run's over another's lease is then nobody's
session's, so the run cannot open it again. A person's plain off takes an `--only-why` off as theirs too. An end that
does not read never comes. A copy of the switches older than an end it shows as past does not know whether the lease was
renewed: a claim fetches again, and a reader that fetches nothing still counts the lane as off. A host whose code is older than this holds an ended lane until an `on`, and answers `already
off` to a bare off typed there over a lease, which then still ends. No `--for` or `--only-why` rewrites a torn file.

The switch is the real-time layer; `wharf-runs/features`' `-finish-queue` stays the config's word.
It is judged in the claim alone, never in an enqueue's "no host meets the need" test, so work for a
host switched off still queues for it; a preference for such a host waits for nothing, and a vendor
arm's draw (`dispatch-queue fresh`) counts no builder whose builds lane is off.

An off says what it strands: each queued or parked fleet entry (one whose question is relayed too) pinned to HOST (or
to a builder row of it) on a lane now held, with the command that lifts its pin (`dispatch-queue repin … any`, or
`--cancel` and a new dispatch for a pin only the job's end lifts), and how many more a scope's or this host's own
queue holds, counted and never named. The off that strands them files one card for the lot (`queue-host-off`); a
second off prints them again and files none. A lease (`--for`) prints them and when it ends, and files none: they
wait for its end alone, and an off with no end written over it is the one that strands them. No pin is changed, and the closer ends the card once nothing waits on
that switch. A card the logbook did not take, or none filed while a queue did not read, stays owed: the next off
there, or that host's sweep, files it. One that counts entries of a queue other hosts may not read says so in its
title, and only the host that filed it closes it.

A repository's check names what it needs on main: `- check-needs: macos,host-config` in its AGENTS.md
(red-main-card, the 11-30 sitting's D3-A part 2). Every entry of that repo, a build or a finish, queued
before the line landed too, needs those features; a line that does not read holds its work. Both are the
code's own judgement of the claiming host, never a features grant: `macos` is met on Darwin alone (the
overlay's landing on a Linux node "always stops at G1"), `host-config` while health's veto in the core's
log dir (`health-features.json`, written by lighthouse's health) does not withhold it. `macos` is judged in eligibility, as
config (a host that is not a Mac never meets it); `host-config` is live state, judged in the claim alone
(`host_config_refusal`), so an enqueue never reads a red host as "no host meets". Health withholds `host-config`
while the host's own check (`bootstrap.sh --check`) is red for a host-state fault class and empties the veto once it is green, so only
the repos whose check reads the host's config skip a host red for its own state; nothing here writes the
owner's `wharf-runs/features` line or a live limit. A peer is judged by its own claim.

`workflow-scope` is the third such need: GitHub refuses a push that creates, changes or deletes a file under
`.github/workflows` from a token without its `workflow` scope, so a host whose token lacks it can run neither the
build nor the landing of a branch that changes one. No put stamps it: the claiming host reads the branch itself
(a finish at its tip, fetched once if missing; a build at its branch as the clone last fetched it) against main,
three dots, and only when that read finds a workflow change, or the entry typed `--needs workflow-scope`, asks
`gh auth status --json hosts` for its token's scopes, and only for a repo git pushes with gh's token (an https
github.com origin whose credential helper is `gh auth git-credential`; an ssh origin or a keychain's token is not
judged). That first read never reaches the network (a partial clone reads unread); a host lacking the scope judges
the branch again against origin's main now, its missing tip fetched once per process. Only GitHub's own word holds
work: a gh that is missing, too old, signed out or offline, or a token that lists no scopes, meets the need. Judged
in eligibility, as `macos`, so the sweep's `inelig_` word names it. A landing GitHub refuses after all (a token gh
could not describe) stops at G11 as before; autofinish-run reads GitHub's refusal from the stop or from a push's
answer in git's shape, only where the tree changes a workflow file, and says `finished --fault workflow-scope`. The
queue records the host on the entry (`wf_refused`, which keeps it from the entry for every reader) and puts the
entry back for another host; a pinned entry parks for the lander as any other stop does.

`check --main-red` compares a landing's red with main's on this host. Root `TODO.md` and `CHANGELOG.md`, and prose
under `docs/` (`.md`, `.markdown`, `.txt`, `.rst`), never count towards failing-suite ownership. A missing-key line
from `secrets check` (`KEY missing — in .env.example, not in the file (…)`) is host state even where the branch
edits a file the check reads, unless the branch introduced that key in a changed `.env.example`. The exception
requires every failure to be such a line; mixed failures keep ordinary ownership. The comparison still requires
matching failures, exit codes and complete runs on main. Only committed manifest blobs are read; host env files
are never opened by this judge.

A landing red the way main is red here waits on one card (part 1). When `check --main-red` stops,
`bin/main_red.py compare --worktree W --out <that run>` asks whether the red is main's on this host, by
check_compare's own rule 1 and rule 3 (every failing case of every red command fails the same way on
main's run here, the same exit, nothing main ran missing; every command ran to a verdict), never its rule on
touched files or CI: a wrong wait costs one more landing run once main is green, a wrong land a red merge.
It runs the red commands on a detached checkout of origin/main's tip through `check --local --fresh
--only`, bounded at two hours a command, with no store lock held. Exit 75 prints the
⏳ line naming the helm card "main is red on <host>: <command>": one card and one fix brief per repo, host
and command in the core log dir's `main-red/`, however many landings wait on it. A red CI line, an UNRUN
command or a run of part of the line is never main's red here. Health's full pass runs `bin/main_red.py
refresh`: each open card's command on main here again, under the login and mode that saw the red, and only a
pass clears it (a command main's line dropped, or a repo gone, clears with that reason). A host whose last
refresh is older than 26 hours (its stamp) opens no card and keeps the ordinary stop, as does a landing whose
main is older than one a card was cleared at. A card open past 48 hours hands its landings back to the owner
through the tick's three-hour bound, and so does every other `main-red` wait. The armed lander then
re-puts each waiting landing through its `main-red` road (one start per branch), with every tip, mode,
hold, origin and cap gate. No check failure becomes a pass.

Builds retain their own evidence when `wharf-runs/redrive` is `on` (park-wakes-redo S19). `check` writes a
same-session pointer beside the build record. Before a held end restores its brief, `build-review` freezes that
run's summary, metadata, command rows and logs in the core log dir's `main-red/captures/<digest>/run`. A lone `check
--only` rerun leaves the pointer on the whole run. Once the end is saved, the same verb compares a local red with
the main revision captured then, under the original host, login and mode, through `check` outside the queue lock; it
has 15 minutes in all, and a signal or the bound leaves the end standing with no local evidence. Only a committed
non-owner `review-held` settlement of that session can bind its `build_waits` record. An exact restoration adds the
saved briefs and sidecars, every one of them; any other change invalidates the capture. Build cards are separate
from landing cards and from other logins or modes, and need an actual passing refresh: a dropped command or missing
checkout leaves them open. A pending capture grants no wake. CI observations retain PR identity, contexts, run
attempts, jobs, logs and the original merge object and first parent when available. An unavailable original merge
stays unknown. Each workflow run is read when first seen, at each poll until its merge is pinned or known
lost, and once its rows settle; a red keeps the red jobs' logs alone. CI red never takes the local comparison or binds a wait here, nor does a CI-road run whose only red is a
local input; the CI readers and the build's release are later steps. `off` and `dry` create no capture.

## A predecessor that will not land

An entry's `--after` predecessor that is archived or gone from origin unlanded files an `after-gone` card at the first
look, and so does one still on origin that nothing is left to land: no live entry carries its branch, and its job was
cancelled or its pull request closed unmerged (`after_dead`; a commit pushed past the closed head is work that pull
request never held, so it waits). An open pull request, one merged with all the branch holds, or a queue or a GitHub
that did not answer, is no such word; 48 hours of waiting still files `after-overdue`. The card names the redo where a
branch `<topic>-redo…` of the same repo merged. Each host that may claim the entry files it (one pinned to a sleeping
host: at that host's next sweep), once in its own `queue.jsonl`, on a full host from the sweep, and helm's stalls
raise it. A predecessor that can land again (dispatched again, pushed again, its pull request reopened, which is read
within the hour), or that landed, withdraws it: `after-revived`. The entry stays queued on the same predecessor:
nothing is dropped, started or repointed.

## Retiring a gone host

From an attended terminal, `dispatch-queue retire HOST --why 'machine reclaimed' --dry-run`
previews the owner's declaration that a host is gone for good. Remove `--dry-run` to apply it.
Its last readable hosts sample must be at least six hours old, and none of its live queue entries,
including those in a scope's shared queue, may have been seen within those six hours. Scope activity is
read freshly on every retirement lease attempt; an unread configured scope queue refuses retirement.
Both `CLAUDE_UNATTENDED` and `REGATTA_UNATTENDED`
(and the peer caller marker) refuse the verb. It needs no change to `DISPATCH_HOST`.
Both verbs also refuse a confidential caller or an unreadable scope registry: the reason is
published to the fleet without a review.

One fleet queue lease records who declared it (the caller's OS login), when, why and from which host,
alongside freeing its fleet entries. Scope claims are reconciled against that declaration with writes
conditional on their entry id, claim, job and last activity. A retry of `retire`, a sweep (including a
writes-only sweep), or a peer's next claim retries interrupted scoped cleanup. Running builds end with a recovery card; running
finishes keep a `died` record, parked when the ledger recovers its outcome, with the existing one-retry limit for that tip. Claimed and
waiting entries, and a queued next step held for its run there, return to queued with their rank,
place and needs intact. Pins remain: a host-local login or work held on the gone disk still needs
recovery and a fresh dispatch. Cards name `refs/wip/<branch>`: fetch that ref from origin where it
exists before re-dispatching, since the next run may overwrite the dead host's only pushed copy.
Work never pushed from its disk cannot be recovered by this verb.

After the queue part, `retire` removes the host's machines from the tailnet, so a retired host leaves no
record anywhere. It lists the tailnet's devices through Tailscale's API and deletes each one whose
OS hostname is HOST, a second registration of one hostname (machine name `HOST-<n>`) included. It
deletes only a device whose answer says it is offline and that was unseen for the same six hours. It
keeps a device with no last-seen time, one shared in from another tailnet, one whose machine name reads
HOST while its own hostname is another (a console rename), one carrying another fleet host's name, and
every one of HOST's while the fleet has an unretired `HOST-<vendor>` row (a builder on that machine) or
the hosts ref does not read. Devices that do not match are never touched. `--dry-run` prints what
it would delete. The credential is a Tailscale OAuth
client with the `devices:core` write scope. It is read as `TAILSCALE_OAUTH_CLIENT_ID` and
`TAILSCALE_OAUTH_CLIENT_SECRET` from the config dir's `regatta/secrets/regatta.env`, exchanged for a
token, and never printed. Without the client the queue part still runs, and the verb prints one `owed:`
line naming the machines and the two keys. A failed API call, or a hosts ref that does not read, exits 4
with the same line; a device kept for a standing builder row is owed the same way, exit 0.
`retire HOST` on a host retired already runs only this tailnet step, so a host retired before the step
existed is finished by retiring it again.

The register is `retired.json` on `refs/regatta/queue`, outside the queue entries and under the same
lease as claims. Later claims by that host are refused, including a claim that loses a lease to
retirement. Its sweep and sampler leave it retired; `hosts get` hides its raw cached sample and
returns its declaration separately as `retired`. `lighthouse/bin/hosts` reports that declaration.
Changed host samples publish to `refs/regatta/hosts` under that ref's own lease (`HOSTS_PUT_TRIES` within
`HOSTS_PUT_BUDGET`), refusing a host its copy of the register, `retired.json` at the hosts ref's root, names while
the queue's register names it too; where that copy is absent, does not read or is contradicted by the queue's (a
queue ref deleted and made again), the sample writes the copy from the queue's register in the same commit, and
refuses when neither reads. `retire` and `unretire` update both refs atomically, leasing the hosts ref
at the very tip the age check read, so a sample arriving before retirement's push breaks its lease, and retirement
arriving first breaks the sampler's, whose next try refuses the row; a busy queue never contends with a live host's
row. A quiet host's sample (no row yet, or one 30 min old: half the lowest `wharf-runs/retire-floor`, 1 h) moves the queue ref in the same atomic
push too, which fences a retirer on older code that judges by the queue lease alone. A home without atomic-push
support refuses retirement and a quiet host's sample.
A silent card names the retirement command once both the hosts sample and entry cross the floor,
including a queued next step held by a peer's run.
When the queue home cannot answer, fleet claims and fired jobs wait for a current retirement
read, even for an entry only this host's outbox holds. Watch replay also respects retirement.
Before granting a fleet job permission to start, `mine` conditionally refreshes the claim's
activity on the queue ref. Retirement then sees recent activity, or wins first and makes that
permission write fail. A moved claim or failed publication grants no start permission.
Scoped start permission publishes host activity in `starts.json` beside the hosts rows and advances the fleet
queue ref in the same atomic push. Retirement takes that queue lease and checks the host activity on every retry,
so a scoped authorization either prevents retirement or is refused after retirement wins. This fence publishes
only a host name and timestamp; scope names, entries and job details remain in the scope's queue.
A cached retirement read without any cached queue ref reads the hosts ref's copy, and reports unknown status only
when neither ref holds a cached register; a fresh read that
verifies the ref is absent still reports a known empty register.

Reversible: the queue half only. `dispatch-queue unretire HOST --why 'machine restored' [--dry-run]` lets the host
sample and claim again and keeps its earlier declaration in the register. It is also owner-only;
it does not revive ended runs, nor the tailnet machines `retire` deleted: a returning host joins
the tailnet again with `tailscale up`, by the owner's hands. Retirement needs the queue home to answer and is never deferred
to an outbox. As with other queue protocol changes, fleet writers must run the updated code;
an older writer does not enforce the register, and any queue write it makes rebuilds the ref's root
without `retired.json`, erasing it. Every write of the updated code writes `retired.json`, `{}` included,
and `retire` and `unretire` also write a copy at the root of `refs/regatta/hosts` in the same atomic push
(older code keeps every entry beside `hosts/`), so a queue commit without the file is read through that
copy, which holds the owner's latest word, and the next updated write puts the file back.
`work.json`, each outcome's first planned observation (work-sizing S2), has the same copy beside `hosts/`; it is
advisory, so a copy that does not read is rebuilt and never stops a queue read or write.
Such a write also drops the moves log (`log/`) and `leases.json` (queue-no-eat S1); each host's next
updated write restores its own day files and lease numbers from its local copy. It drops `tug.json` too, which
nothing restores: a tug verdict without its receipt reads dry until it is published again, and a landing whose entry names
a lost receipt (`tug_receipt`, queue-root-cause S44) takes no tug write until a person settles it. That is why the file is first
written once every live host speaks queue protocol 4 (queue-root-cause S29). `ships.json`, each ship's priority word
(ship-priority S1), is dropped by such a write and restored by nothing either: every write of code on protocol 5 carries
its rows as they are, and a file that does not parse byte for byte, and no row is written there before every live host speaks 5.
Its `born` (ship-order S1) is when each ship began: the earliest put of any of its entries, kept past them for a doc's ship and
until the last one leaves for a branch's own. Every write round brings it up to date and stamps each live entry with it
(`ship_at`), which the order reads after the band, a host's own scope and landing-first, ahead of a pin or a preference. A start that does not read counts as none, and
the entry then stands by its own put. A node-local folder keeps no starts.
A redo takes the place of what it replaces (ship-order S2): `Replaces: <branch or doc>` in its brief gives its branch's ship
the start of that one, and the same line above the first section of the doc it writes gives the doc's steps the same, through
`dispatch --ship`. A replaced branch stands for its doc too, whichever began first. `pickup seed <topic>-redo` writes the
brief's line where the topic, the `Base:` line or the `--beside` branch names the branch, and asks for its copy in the doc's
head. `from` in `ships.json` keeps the link, so a redo of a redo walks to the first; the put says once what came of it, and the
moves log has a line of it (`ship-from`). The earlier of its row and
the log's lines of it is its start: a put reads two weeks of them. A start only moves earlier: a loop, another scope's ship, one that began later and one nothing knows
change nothing. By hand, only for a redo of what it names: `dispatch-queue ship-order from --repo R (--doc docs/<doc>.md |
--branch B) --of <doc or branch>`, which reads the whole log. A wrong link comes off with `ship-order drop --repo R (--doc … |
--branch B)`: the ship stands by its own entries again, or by the start it had before. Both take `--dry-run`.
`idea-receipts.json`, the admission receipts of the builds that ideas start (idea-start S6), is carried the same way by code
on protocol 6. An idea's first build put (S33) commits its receipt and job together, after verifying the starter's signed
`--idea-grant JSON` or attendance carried from dispatch, origin's `--seed-tip SHA`, and every live writer's protocol 6.
The reserved topic (`bl-idea-v<number>`, alone or followed by `-`) grants no authority. First puts never enter the outbox:
an unread queue, hosts ref, origin or uncertain write exits 4, `nothing is known to be queued; send it again`. Sending
the same put again returns its admitted receipt and job id; over this host's own claim it answers `claimed here`, or takes
over a dead one where its caller may continue the job. Later puts take ordinary rules and retain that job id;
an unattended caller with no grant cannot take over its first run after a failed claim. A landing needs no receipt,
but a seal or admission on another branch refuses it. The strict recovery copy remains S34, before starter activation.
`dispatch-queue ship-priority set --repo R --doc docs/<doc>.md [--branch B] low|normal|high|force` writes a ship's row, for a
person alone (ship-priority S2). The write round that takes it brings every live entry of the doc's steps to the word, up or
down, in the same commit, and every later round ends there: a put, a requeue, a machine road's `--priority`, a landing (never
at `low`). A rank a person types on one entry after the row (`dispatch --priority`, a raise) stands on that entry until the
ship's next word. `--branch` gives the doc's own branch the word too. An entry of a ship with a row no longer follows its
doc's `Priority:` line; a host without this code can still move one entry, until the next write of a host that has it.
`force` needs the owner's own word and spends it, as a typed raise's does (S3). `ship-priority get` prints a ship's word, the
entries a person typed another rank on and each entry off the word; `ship-priority live [--json]` lists every ship and branch
with a live entry from the last fetched copies, asking no network. `set --at EPOCH --by page` is for keel's watch alone: an
owner's Save on a Course page, with the time it was made; an unattended run's or job's marker, an agent's CLI among its
ancestors, one's variables in its environment, ancestors that do not read, or a time over five minutes ahead refuse it.
`dispatch-queue moves`
(`dispatch --queue --moves`) reads the log, `--audit` each host's copy against the ref, and a torn
hosts row, which holds the protocol switch S2 waits on, is cleared by retiring its host.
`dispatch-queue order` (ship-order S5; `--repo`, `--days`, `--since`, `--json`) reads the same log: each band's queued order, every
start that passed an older entry of its band with the first one's reason, and per repo and Pacific day what was put, landed,
cancelled, superseded and left open. It writes nothing.
Each line of an entry that builds a step of a doc's ship says which as `cohort` (queue-root-cause S25): the ship's `kind`
(`doc`) and id (`shipid.py`'s), the doc's `repo` key, the `doc`, the `step`, and the `id` and `at` of the step's first put.
A re-put, a retry, a landing or a ship run again keeps that first put for as long as the log holds a line of the step.
A landing is the step that last ran on its branch, whatever the newest brief names, until that step is proved landed; where
that step is not known it names none. Three shapes break this, each with two briefs on one branch: a start that was taken
back still counts as a run; after an answer whose brief named other work or did not read, the landing can name the step before;
and a landing put after the step landed, whose own brief did not read, names that step again. A landing of work the queue never saw is
its brief's step, where the topic's briefs name no other. A step whose brief has a `Steps:` line and no `Ship:` line, put by
hand, carries no `cohort`: its put line's `steps` name it.
A landed job's `word` line, or its `depart` line where the step's `--next` took the key, says the merge as `landed`
(queue-root-cause S42): `at`, GitHub's merge time as an epoch, `pr`, `head`, `merge`, and `base`, the branch it merged into
where that is not main (`?`: not read); a landing the queue holds no pull request for (proved from main's own content, or
merged by hand) has `tip` and `sha` and no time. None is promised, so `landed` may be `{}`. Without `landed.at`, the
line's own `at` is the time a sweep saw the landing, never earlier than the merge.

A tug verdict is published, never set by hand (queue-root-cause S29): `dispatch-queue tug publish tug-s1|tug-s2 --project
SCOPE --result pass|fail|off --rollout T --since T --until T --why TEXT`, attended only. It locks the key on the fleet's
ref, marks the writer's receipt `writing`, sets the line with `regatta limit set --all`, reads it back on every live host
(the hosts the queue protocol counts, so a retired one holds nothing), and only then marks the receipt `verified`. Its
exit says what stands: 2 changed no verdict, so what stood before it stands, a pass or a scope already dry (`tug receipt`
says which, and `*:off` on `tug-live` holds every scope at once); 3 is a host that reads another value, a write that was
cut, a lost lock, or a fail or an off that `regatta limit` refused (its text says why: `--over`, for another session's
change under a day old), the scope then dry, and running it again is the repair (a cut write keeps the key locked for 45
minutes at most); 4 could not tell, and `tug receipt` says. A pass is refused before any write while a live host does not
answer, and so is an off in a scope with no receipt; a fail or another off goes on, and `--dry-run` says it would end
in 3. A host that is not live and was not written is named: it keeps its earlier line, and reads dry where that differs
from the result. An older window or rollout is refused, and so is a pass while any window's miss report is owed
(`--report owed`; that window's line with `--report sent` marks it delivered and changes no verdict; where that fail was
itself not verified, exit 3, the line publishes it again and marks the report with it, and an exit 2 marked nothing: run
it again, never the delivery). An off by the scope's own line whose receipt is gone reads dry and takes no pass: publish
again every fail whose report is still owed, the oldest window first (a newer one's receipt refuses it), else that off
with `--report none`.
`dispatch-queue tug receipt --project SCOPE` exits 0 where the receipts agree with this host's switches, else 3.
A confidential scope's receipts stand in its own store.

A canary is ten landings of one armed rollout (queue-root-cause S47). `dispatch-queue tug arm --project SCOPE --rollout T
[--trial ID] --why TEXT`, attended only, names the rollout on the scope's queue ref: T is the `--rollout` both its receipts
carry, and a scope that two passes did not earn (no verdict, or an `off`) needs `--trial`, an id of your own for the trial. A
later rollout starts its count at none; an older one, or the same under another trial, is refused, and so is any while a
live host does not speak the tug's protocol. The rules of the ten places stand in
`tugland.py`, and no finish gets one before the live pass (S57). In `canary` a running finish
reserves a place, accepts it once its head is ready, and the tug moves no landing without an accepted one. The tug's own proof
of the merge completes the place. A park, a finish that ended before accepting, a merge that was not the landing's own, and one
the sweep proved before the tug did give it back and count nothing. Ten held or completed take no eleventh until a person sets
`tug-live` to `on`, which counts once ten are completed. `tug receipt` prints the count, the
places under way, and the mode they give with its reason; a place that does not read leaves no count, and the scope dry.

An unattended finish can end at its clean review (queue-root-cause S48). `autofinish-run lander handover` judges the pushed head,
the review, the check's local commands and the open steps, takes the landing's place, readies the PR, reads on GitHub that this very
head is ready, and then writes the acceptance (`handover` in the landing's receipt). That receipt is the one proof: the launcher
records `launched` and the head from it, and a closing line or the run's own file (`fleet-handover.json`) proves nothing. Exit 3
leaves the finish in charge, its place given back; exit 4 says nobody knows yet, and the same line asks again. `autofinish-run
lander linger` prints how long such a finish's check waits for CI. Until `tugland.PROTOCOL` names a released protocol (S57) the
first takes no place, the second prints 0, and a finish waits for CI as before.

The dry tug reads the queue through two more verbs (queue-root-cause S2). `dispatch-queue tug pass --project SCOPE --period S`
takes the scope's pass lease, beside its receipts in `tug.json`, and prints its entries; a holder silent for two periods
loses it, and exit 5 says another host has it. `dispatch-queue tug moves --project SCOPE` prints the moves log those entries
are in. `dispatch-queue tug claims [--repo REPO]` (queue-root-cause S45) is read-only and prints the PRs currently held by
a tug claim, hold acquisition, fix run or pending effect receipt (exit 4 on unread). What each step's next move is, who makes it and by when is `holdcode.tug_row`; helm's `tug` predicts by it, and no
gate, sweep or lander reads it.

Lifetime cuts (exit 4) settle as `unfinished`: two further lifetimes may continue the build, and a third
cut parks it at its existing budget. Landing refusals retain their reason as `launch-declined` or
`no-handover` parks, still woken by a finish put; an owner question is an `ask` park woken by an answer.
The judge's refusal travels with the built settle; a later refusal shares its session and lease, so it cannot
change a newer job. The fresh queue handler applies the cut and answer rules even when an older supervisor
still sends `--park`; an ask keeps any host pin protecting unpublished work until the answer arrives.
A missing brief first checks whether the current build tip landed; a proved tip settles `landed`, and
an absent brief without that proof refuses for good. The park sweep also settles landed branches that
remain on origin, or proves a park superseded by a closed unmerged PR holding every known tip. Open PRs,
later work, missing objects and unanswered reads keep that closed-PR proof from settling the park.

The same two proofs are asked before a build runs (S1 of docs/park-prevention-2026-12-06.md). A claim with room
reads its entry's own branch, outside the start lock: landed, the entry is proved done (`landed`) while still
queued, and no slot, job or start permission is taken; closed unmerged, it is proved `superseded`, but only for
an entry an unattended caller put (`put_unattended`): a person's put on a closed branch still runs. A read that
proves neither is not repeated for that job within `LANDED_RECHECK` (9 min, `landed-said.json`). An unattended
build put on such a branch queues nothing and answers `already landed: …` or `closed unmerged: …`, exit 0, which
dispatch says as done (`proved done, nothing runs`, which pickup and wharf read), in neither the cap's waiting
words nor a failure's. A finish, a branch not on origin, `waiting`, `gone` and `unknown` run as before; so does a
branch pushed past its landed or closed head, a brief committed past it included (judge's content road reads no
`docs/handoff/`, so the gate asks for a brief added after the branch's newest other work, on origin's tip or unpushed
here; a landing's own seed brief, one inherited from main or an older copy here is no new round), a closed branch whose pull request is open again, an entry held
here for what origin lacks (`pinned_why`), and one holding a recorded `--next`. Origin's tip is the tip a proof must
hold, so an older copy of the branch in this clone never proves work origin went on past. The log says
`claim-proved` and `put-proved`.

Built work (park-prevention S5) is a finished build parked for its landing: `land`, `launch-declined` or `no-handover`,
its last attempt `built` or a clean vendor end. It is shown as built, never as a park: no card, `built` in `dispatch
--queue` and on the Engine room, counted apart by `hosts` and `dispatch-queue health`. A build's proved settle records
its landing on the park (queue-root-cause S5: class `landing`, wake `lander-put`; a person's park only where no lander
takes it or its tries are spent; an older park is rewritten so by its host's next sweep). Past
`wharf-runs/land-put-bound` (600 s, one pass) the lander puts it (D4-C): the sweep of the host that holds its
worktree asks dispatch's hand-over, `autofinish-run <worktree> --by handed --rule C --finish-spec`, judged as any
hand-over (every /finish gate runs), then makes the entry that landing in one fenced write (the moves log's word `land`,
actor `sweep`), at the tip the build proved and no other, where the landing switch is on (`autofinish arm --landings`, the switch a handed finish's claim
reads; off, it spends no try and says so once, and with `wharf-runs/redrive` `on` this host judges the build's last reply,
mode, held work and origin tip, and keeps the approval on the entry, `land_put`'s `reply_approval`, two builds checked a pass, the oldest check
first). With that approval current, the source's hosts row fresh and origin at the built tip, a peer's park pass past the same
bound makes the entry a landing any eligible host may claim (`lib/land_transfer.py`, S17): once a tip, from a host with a clone,
landings on, default mode and no work of its own on the branch. Only a `default` build is put, as dispatch hands over only a default
one: `ask`, `yolo`, `dnd`, no mode or a mode that does not read declines before any put, and a clean vendor end (the
builder row's park) is left to a person. D4-C lifts the done road's promise for this work (a build started with the
switch off was told its landing is the owner's /finish); the mode and every /finish gate still hold. A refused put is
tried again after `wharf-runs/land-park-bound` (an hour), three tries at most (`LAND_PUT_TRIES`), two a pass; each is marked on the entry first (`land_put`, fenced on the park, so two
passes never both put), then what came of it; `dispatch --queue` says when the put comes or what the last try said. The
judging puts nothing, so no answer in 300 s is tried again like a refusal, and a landing its home did not take waits in the
outbox. The put pins, prefers and ranks as a finish's does (`land_meta`). One rule
decides it (`shown_built`), and `list --json` says it on each row for the other modules' readers. An end that proved
nothing (a person's `--end`) and a decline the build's own review gate wrote (`fixable`: findings open) are no built
work: they stay parks, carded past that bound. A build put over a proved build, `--person` included, exits 3 `busy built: its
landing takes it`, naming the landing's line and the rebuild's: a person's `--replace` (the same job again) or
`--cancel` and a new put. `--person` still takes an unproved end, and an owner's answer wakes either, as any park. Its landing's put takes it, and
the sweep proves it done once its branch landed or a closed unmerged pull request covers its work (a gone branch
re-parks `branch-gone`, a person's).

## A dead entry's card, and its one re-put

An entry that ends with nothing run (`queue-failed`, `queue-host-failed`, `queue-not-queued`) files one stall
issue in the logbook (`helm/logbook-repo`; with redrive `on` a finish's `queue-failed` waits as its park does, above): `Queue: fleet:<key> ended (<card>)`, and a later death of the same
entry comments on that open card whatever its kind, never a second issue; a death of another branch of the key
(another day's branch of the topic) files a card of its own. Where the branch has an open logbook issue already, such as
its stall's, the card is a comment on that one instead, ending in the title above (issue-loop S36): the issue gets the
label `topic-shared` and closes once every writer there has said it is done. The queue closes its own cards on
proof (S12 of docs/issue-loop-2026-11-21.md): each host's sweep, at most hourly, reads the logbook's open stall
issues and closes a fleet card, with a comment naming the proof, once the key's entry of the card's own branch
(a key drops the date and host, so another branch of the topic can share it) was claimed again and its run started
since the card's newest death (its opening, or its newest `Again on` comment: an entry running under a session for
ten minutes, a vendor build of it ended, a build of it relayed, or a build that left the queue `running`, each a
run that started since, in the ref's removal log, which now names each departure's repo, start and put), or once its
branch landed on main
(`landed.judge`, without a fetch). It reads the issue again before
closing, so two hosts that reach one proof close it once (two passes in the same seconds may both comment). A
close whose state change failed is retried with the state alone, and a card a person reopened after the queue
closed it (or closed and reopened between two passes: its events say so) stays open until a new death; a guarded repo's card closes with no names in
its comment, and none but a host's memory card, which names no repo, closes while the guard list does not read. A finish's tombstone is no start proof, and a
card whose title names no queue id (a guarded or node-local entry's) is never read.
A host whose memory refuses every start says so the same way: once its own headroom log shows two hours of checks,
five or more and every one refused, its sweep files `Queue: host <host> refuses every start on memory` with the reason,
how long and the largest process (lighthouse's `health_procmem`, on macOS), repeats it a day later while it still
refuses, and its closer closes it once room has stood for half an hour (two hours on a single check). Nothing is killed.
A landing pinned to one host that has had no room for over an hour (disk, memory, battery, run cap) files `Queue:
fleet:<key> waits for room`: that host's sweep right after its claim, or another host's once its row is silent. It closes
once the landing starts, leaves the queue or no longer waits for that room.
`dispatch-queue closers --dry-run` lists what it would close and why it keeps the rest, writing to no issue (it
fetches the queue ref, and landed's cached GitHub road may stamp its proof file).

The audit says whether any job was eaten: `dispatch-queue audit --no-eat` reads each queue ref this host reaches
(the moves log, the removal log, the entries, the lease numbers) and names every departure with no proof, every put
gone with no departure, a lease number handed out twice, two unended starts of one branch and a moves-log line lost
(`bin/no_eat.py`'s rules N1 to N5 and `cut`); it exits 3 on a finding. Each claiming host's sweep runs it at most hourly and
writes its verdict to `queue-audit.json` beside `queue.jsonl`, which `regatta check` reads; the host the weekly jobs
run on files each new finding once, in one `queue-audit` logbook issue (a second, counts only, for a confidential
store or a guarded repo). It judges only the days every host still keeps in the log, and an entry from before the
ledger, which never carried a proof, is listed as `LEGACY` and never fails it.

Each try to start a build or a landing leaves receipts (`bin/attempts.py`; queue-root-cause S18, S33): `attempts.jsonl`, beside the run logs
and `queue.jsonl` of the login that made the try, takes one JSON line an event, every scope's in the one file (`store` says
which). `attempt` opens a try under an id of its own, `confirmed` says its session was seen to take its prompt or its
vendor's CLI to be handed one, and one last line closes it: `ended` for a run that ran (its outcome, gate and end commit
are the queue's own words for that end), `failed` for a try that never ran (`refused`, `detach`, `unstart` or
`not-launched`). A try with no last line is unknown, never a failure. A line names the repo, branch, kind, store, actor,
start commit and, for a claim, its job and lease; what was not known then is left out, as the start commit is before the
run has its worktree. A count of starts reads `confirmed`, never the run log's text, a claim or a detach. A landing's
lines are `autofinish-run`'s: `kind` is `finish`, or `yard` for one with no session, and `by` is who started it. A claimed
one opens at its claim, a direct one with its run record, so what its caller refused before that is no try. Where a run
ended at another commit than it started from, `end_tip` differs from `tip`. Receipts are records alone: nothing is decided by them.

The dead fleet entry is put again once: the host that ended it keeps its snapshot (the queue cache's `dead.json`)
and, at its sweep a sweep later, puts it with a new id and `reputs` 1, under the queue's compare-and-swap into
an empty key alone. Nothing is put when the key holds anything (a person's new put, a tombstone), when another
entry of the key came and went since, when the branch landed or left origin, or a week after the death, or for a put the
home refused (`queue-not-queued`: its dispatcher was told, and a fired one-shot runs the step itself), a finish or a
refusal no wait fixes (any `refused for good`), nor on a host whose queue mode is `writes` (it enqueues nothing of its own); a home that does not
answer waits for the next pass, and so does an entry that held the key before the death: the dead one goes in once
it leaves. An entry that dies after its re-put is never
put a third time: its card stays open with a line saying so. A login's wait is no death (the cap, memory and a
login refuse and stay queued), so the host's next pass is the answer the re-put waits for.

## Install

As a plugin: `claude plugin install wharf-runs@regatta` (after the core). Its `bin/` is on the
Bash PATH while it is enabled. From a clone, `sh modules/wharf-runs/install.sh --check` says what
the tools here will find.

## What it reads

- **The registry**: the core's `repos_json()` — `CLAUDE_REPOS_JSON`, else
  `${REGATTA_CONFIG:-~/.config/regatta}/wharf/repos.json`. Its `repos` and `scopes` decide what
  each Mac's Orca holds.
  To preview a branch's edit of the registry, point `CLAUDE_REPOS_JSON` at that copy.
  A confidential scope's `queue_repo` (scope-queue, 2026-11-16) is the key of one of the scope's own repos, in no
  other confidential scope, that every berth clones (its knowledge or yard repo): `dispatch-queue` keeps the scope's
  queue on that repo's origin, as the fleet's ref (`refs/regatta/queue`, the same CAS and lease), so any of the scope's
  `berths` claims what any host of the scope put — its own runs, the spawns out of it and its landings — and no
  host off the berths ever does. A scope with no `queue_repo` or no `berths`, one whose repo is not cloned here or has
  no origin, or whose origin is the fleet's own home keeps the putting host's `queue-local/<scope>/` folder, as before;
  `dispatch --queue` names that scope and why per entry, and the Engine room counts such entries, naming none. Once a
  scope has one, each host's sweep moves its local entries into it, once (`scope-migrated` in `queue.jsonl`), including
  a host in queue-mode `writes`, which replays every scope's outbox and claims nothing. Migration reserves a local
  entry as `transferring` under its lock before publishing; an interrupted transfer stays unclaimable locally and is
  recovered by the next sweep to the same destination. Its shared entry carries a migration id, kept in its departure
  receipt without the ordinary log's expiry, so recovery never republishes a consumed entry. All writers must run this
  protocol before enabling `queue_repo`; an older writer would discard that receipt. A scoped job's `mine` also needs
  a successful fleet start fence before granting start permission. Unread held work keeps a put local, and a berth
  missing a requested feature still checks whether it holds work another berth lacks. An unread scope store's cached
  keys prove presence only: both queue holds and `has` follow scope routing, with missing keys treated as unknown.
  A local branch without a checked-out worktree still protects commits origin lacks. Migration rechecks automatic
  finish pins too, and checks held work and origin possession for every unpinned local finish, so a writes-only host
  can publish a landing once its work and tip reach origin; genuine typed pins keep their meaning. A fallback to a
  local folder reserves the branch in the shared queue as nonclaimable before activating the local entry. A live
  shared owner prevents the fallback, and an unread reservation drops the staged intent and refuses the put (exit 4,
  nothing scheduled). Interrupted reservations recover after restart; local departures release only their own
  reservation, and migration converts that reservation to the shared entry once its work is safe to share. A put of
  the branch from the host that holds the fallback (its run's own `--next`, a re-dispatch) goes to that folder and
  re-keys the reservation; a transferring local entry is cancelled by its branch, and a retired host's reservation is
  removed by the retirement, with a card. Trade-offs to weigh before enabling: a berth that cannot reach the scope's
  origin claims none of the scope's entries, its own pinned put included (the local folder ran those offline); an
  unread scope store holds every branch routing could place there, open repos included; and a scope's store is
  drained (`dispatch --queue` empty for it) before its `queue_repo` is removed, or its entries leave every reader.
  Example: `"scopes": {"acme": {"confidential": true, "repos": ["acme-knowledge", "acme-app"], "berths": ["host-a", "host-b"], "queue_repo": "acme-knowledge"}}`.
  A confidential scope's `"fence": "logins"` (scope-anywhere; the core's `scope_fence`, any other value reading as
  hosts) holds its runs to the logins of the tenant holding its repos rather than to hosts of its own: a berth claims an
  entry of the scope's repo only where lighthouse's `account tenancy` finds one of that tenant's logins, for the entry's
  own CLI, set up and signed in there, and a shared yard node its berths name may carry its repos (`yard-node`, whose
  `up` hands the node the tenancy). Its entries stay in its own store; the berths still decide which hosts may try.
  A confidential scope's `"store": "<GCP project>"` names where its machines' state may be backed up (`node/gcp-state.py`'s
  `store_of`). With none, `yard-node cloud plan --module gcp-state` plans no store for a node that holds the scope's work
  (its own node, or a shared one its berths, a repo's `hosts` or a carry line names) and says so.
- **Peers**, through the core's `common.tool()`: `scopes` (the scope order, the anchor, twins
  last; not yet in any published module — the wharf module will carry it, the overlay's
  checkout does until then) — without it `scopes` refuses and `check` names it as a fault;
  `account` (`orca-sync`, the logins Orca holds) — without it `setup`
  skips the sync and says so.
- **Private values**, one item per line in the config dir:

  | File | What it holds | Without it |
  | --- | --- | --- |
  | `wharf-runs/orca-pairs` | `<host>:<peer>` — PEER's Orca is an environment of HOST's; `check` expects exactly these and each node folder's `orca-pair` | no Mac pairs |
  | `wharf-runs/ssh` | `<peer>:<ssh alias>` — how `orca-host --on PEER` reaches it, and `wharf apply --yard` a yard | `--on` knows no peer; `--yard` falls back to `bin/harness`'s peers |
  | `wharf-runs/node/token-host-names` | on a guest, its parent's folder name, configured name and canonical guest identity, saved by `yard-node up` for token delivery exclusions and OAuth diagnostics; a saved identity naming another guest refuses setup | an older guest resolves its identities through a local node inventory; with exclusions and neither source, local token delivery refuses and names `yard-node up` |
  | `wharf-runs/node/*` | the yard node's values, one per line: `ssh`, `name`, `user`, `ssh-keys`, `tailscale` (`<role>:<address>`), `logins`, `size`, `pool`, `orca-release`, `runner` (the CI runner's login, free CI S6), `agent-ssh` (the shared guest's alias, which `up` without `--node` reaches) (`yard-node`'s header; `orca-host setup` on a Linux box without the guest's installer installs that release too) | `yard-node` names the missing key, exit 2; `orca-host setup`, the latest release |
  | `wharf-runs/nodes/<NAME>/*` | a named node's values (`yard-node --node NAME`): the keys above, `name` defaulting to NAME (never the guest's own row: a key holding `<NAME>-agent` is refused by `up` and `add`, bar an ephemeral node's; the row always `<name>-agent`), plus `orca-pair` (`<host>` per line: each HOST's Orca holds the node's guest, `<name>-agent`, as an environment; `orca-host` reads it beside `orca-pairs`, and its `--on` reaches the node by the folder's own `ssh`, never `wharf-runs/ssh`), `provider` (`hostinger`, `oci`, or `incus` for a guest on the yard's own hypervisor, which takes the shared node's `user` and `ssh-keys`), `ephemeral` (`yes`: a trial guest `launch --node` makes and `drop --node` removes; fleet-wide passes skip a folder holding the file at all), `clones` (`<repo key> <origin>` per line in place of the scope's; `./origin/<x>.git` a bare origin on the node), `volumes` (Incus volumes at `/mnt/<name>`, kept by drop), `acl` (R18 ACLs on eth0, required for an ephemeral launch), `scope` (the registry scope it serves; none: a shared node), `carry` (`<repo key> [<sparse path>]` per line, cloned beside the scope's), `marketplace` (`owner/repo`; an empty file, or an ephemeral node, adds none), `plan`, `price`, `data-center`, `template` (Hostinger's; `price` too for an Oracle size off the defaults), `region`, `ocpus`, `memory`, `boot`, `ubuntu`, `a1-cores`, `a1-memory`, `budget`, `alert-email`, `ssh-from` (Oracle's: `yard-node`'s header), `secrets` (the env file under the secrets folder holding `HOSTINGER_API_TOKEN`, or `OCI_TENANCY_OCID`, `OCI_USER_OCID`, `OCI_FINGERPRINT` and `OCI_PRIVATE_KEY_PATH`; default: the scope's first repo's), and `address`, `vps-id` that `cloud show` writes (`add` writes `address` and `ssh`); for `up`: `overlay` (the overlay's clone on the node; default this host's overlay checkout, where the node carries it), `features` (the names its `wharf-runs/features` line takes; none by default: a capable node meets `finish-queue` by its own readiness, and `add` never copies it) and `queue-repos` (its `wharf-runs/queue-repos`, written whole) | `yard-node` names the missing key, exit 2; no token: the file and the key, exit 2; no folder or no `orca-pair`: the node pairs with no Mac; a folder or key that does not read: `orca-host` names it, as a missing `orca-pairs` with an overlay |
  | `wharf-runs/node/nfs`, `wharf-runs/nodes/<NAME>/nfs`, `nfs-server`; `wharf-runs/nfs/server`, `root`, `options`, `refuse` | a node's NFS shares, one per line (an empty file: none, and `--apply` takes the node's block out), and a named node's own server spelling; the fleet's server (`<address>:<export folder>`, a share's source `<that>/<share>`), the folder the shares mount under, the mount options (default: NFSv3, hard, systemd's automount, a 10-minute idle unmount), and the exports no node may mount, judged on a source's whole path (`yard-node mounts`, which renders one fstab block; `--check` reads the node's fstab and units through `node/nfs-mounts.py` over ssh; `--apply` makes them under sudo; `yard-node check` judges them too) | no `nfs`: no mounts; shares with no server or root: `yard-node` names the key, exit 2 |
  | `wharf-runs/tofu/<NAME>/` | written, not read by hand: the node's OpenTofu state, 0600; `cloud apply` refuses unless this path resolves into a vault's `_secrets` (the state holds the VPS's root password, or the tenancy's OCIDs): link each `<NAME>`, not the whole `tofu/` folder, where `garm-gcp/` stays local | `cloud plan` and `show` make it; `apply` refuses |
  | `wharf-runs/tofu/garm-gcp/` | the state and `.tfvars` of `tofu/garm-gcp` (GARM's GCP account, roles and bindings), 0700, files 0600 when applied under the module header's `umask 077`; applied by hand with `tofu`, never by `yard-node` (which refuses a node named `garm-gcp`), and kept here, not in `_secrets`, as it holds names and no key | `tofu` would plan the account anew |
  | `wharf-runs/gcp-state/*` | what `yard-node cloud plan\|apply --module gcp-state` makes (`tofu/gcp-state`): `nodes` (the named nodes that get a store, one per line; a retired node keeps its line and folder while its bucket is kept, or the plan fails), `project` (the GCP project holding their buckets and accounts), `location` (the buckets' region), `operator` (the ops host's login as an IAM member, `user:…` or `serviceAccount:…`, the only one that mints a store's token), `image-users` (the CI projects that make disks from the images, one per line) and `image-project` (where the image families are; default `project`). A node's bucket is `<project>-state-<node>`, its account `state-<node>`, and `yard-node state backup --node NAME [--final]` reads its single-line restic password from `<secrets_folder>/state-<NAME>.password` (and requires a dated approval in `wharf-runs/nodes/<NAME>/shared-word` whenever `wharf-runs/nodes/<NAME>/shared` is present) | no `nodes` and no `image-users`: nothing to plan; else the missing key is named, exit 2 |
  | `wharf-runs/tofu/gcp-state/` | written, not read by hand: that module's OpenTofu state, 0700, files 0600, by `cloud plan` and `apply --module gcp-state`; it stays local, as `garm-gcp/` does: names and bindings, no key | `tofu` would plan every store anew |
  | `wharf-runs/gcp-nodes/*` | what `yard-node cloud plan\|apply\|import --module gcp-nodes` makes (`tofu/gcp-nodes`, `node/gcp-nodes.py`, vm-pipeline S16): `nodes` (the GCE build nodes whose templates and managed groups of one are defined in git, one per line), plus module defaults (`project`, `machine`, `boot`, `disk-type`, `arch`, `image-project`, `image-family`, `network` or `subnetwork`, `external-ip`, `tags`, `provisioning`) overridden per node under `wharf-runs/nodes/<NAME>/gcp-*` (and per-node `gcp-zone`, `gcp-group`, `gcp-base-name`). A network or subnetwork and `external-ip` (`yes` or `no`) have no default: a new template is a create in the plan, so one that differs from the live template shows only in the printed node line. `disk-type` defaults by `arch`: `pd-balanced`, or `hyperdisk-balanced` on `arm64`. A node in state keeps its line, or every node's plan fails; to retire one, `tofu state rm` its group and template first. `import --yes` records existing live groups in state with rendered vars; each template carries `yard-node render agent --node NAME --stage boot` as `user-data` and `enable-guest-attributes=TRUE` with no cloud identity; each group keeps its boot disk (`stateful_disk` `boot`, `NEVER`), `OPPORTUNISTIC` updates, `REPAIR` without forced template updates, and ignores runtime description/size shifts (`careen` stops). Saves and inspects the plan JSON in a private per-run temp dir, refusing any drop of the kept-disk policy, group delete/replace, size shift or unsafe template before apply runs | no `nodes` and no standing state: nothing to plan; else the missing key or refused plan is named, exit 2 |
  | `wharf-runs/tofu/gcp-nodes/` | written, not read by hand: that module's OpenTofu state, 0700, files 0600, by `cloud plan`, `apply` and `import --module gcp-nodes`; stays local (names, templates and group settings, no secrets) | `tofu` would plan every group anew |
  | `wharf-runs/image/*` | what `yard-node image bake ROLE --arch amd64\|arm64` reads (`image/<role>.pkr.hcl`, `node/image_bake.py`, vm-pipeline S9): `project` (GCP project holding image families; falls back to `gcp-state/image-project`, then `gcp-state/project`), `zone-<arch>` or `zone` (GCE builder zone; `arm64` needs a C4A zone), optional `machine-<arch>` (default `n2-standard-4` / `c4a-standard-4`), `disk-type-<arch>` (default `pd-balanced` / `hyperdisk-balanced`), `disk-size-<role>` (default 20 GB `agent`, 10 GB `ci`), `network`, `subnetwork-<arch>` or `subnetwork`, `external-ip` (`yes` for an ephemeral egress IP; default `no`, `omit_external_ip=true`), `use-iap` (default `yes`), `storage-location` and `tags`. Builds into `yard-<role>-<arch>-candidate` with no service account and runs `image/finalize.sh` (`cloud-init clean --logs --machine-id` + R1 scan); refuses unattended agent callers as `image.sh --apply` does | missing `project` or `zone`: named, exit 2 |
  | `wharf-runs/serve-label` | the LaunchAgent label `orca-serve-agent` installs, first non-blank line; read on the Mac the agent is installed on (not on Linux: the unit is `orca-serve.service`) | `org.regatta.orca-serve` |
  | `wharf-runs/serve-label-previous` | an older label `orca-serve-agent` boots out and removes first, so one agent serves | none |
  | `wharf-runs/tidy-report-repo` | the repo whose `.claude/worktrees/tidy-report` holds `regatta tidy --apply`'s report branch (`claude/<host>/<date>-tidy-report`: `docs/tidy/tidy-<date>.md` and the rolling `docs/tidy/asks.md`), an absolute path, its lines joined with spaces (the overlay writes one word a line); only a repo the pass read, never a fenced one; a `--scope` pass ignores it and reports on the scope's anchor repo (the first entry of its `repos`) | the checkout `tidy` runs from, when it is one the pass read; else no report |
  | `wharf-runs/dispatch-host` | the Mac a run goes to when `dispatch` names none (`--on`); it has no larger run cap since 2026-10-31 (`wharf-runs/run-cap` below). The queue's sweep judges vendor re-draws (the owed one, the aged principal one, the no-carrier and stranded turns, the wait stamps, the no-room one) on this host alone, or on every host but a builder row where no line is set; a line that does not read lets no host judge. While this host's `builds` lane reads off (`dispatch host off`), every other host but a builder row stands in for the owed one (it settles the build by its own window, odds and fence, as a put made there draws, one a pass; it asks no builder host, so it draws no Opus fallback, and draws no vendor whose builders' own rows all refuse the repo; with no firm verdict, `builder-odds` or `builder-rotation` unset here or the repo in no scope of this registry among them, it keeps the mark and cards a build owed for an hour, or handed back three times, as `queue-arm-owed`) and for the no-carrier turn (it strips a vendor road only where every unretired builder row of that vendor on the hosts ref refuses the repo, leaving it on no rows, a confidential scope, a torn registry or retirement register, or a row with no claims) | the first peer of `wharf-runs/ssh`, with one line on stderr; none, this Mac |
  | `wharf-runs/label-prefix` | the reverse-DNS prefix of the launchd jobs `dispatch`, `dispatch-rc`, `rc-hosts` and the sweep write and find (`<prefix>.dispatch.<repo>.<topic>…`, `<prefix>.autofinish`) | `org.regatta.claude` |
  | `wharf-runs/label-prefix-previous` | the prefix the jobs had before a label move, one word: its jobs are still ours while they drain. `dispatch` finds and clears a branch's job under it (`--cancel`, a reschedule), and the queue drops its `queue-sweep`, `queue-poll` and `gh-share` once the new sweep loads; `dispatch-rc refresh-tidy` relabels its tidier; `rc-hosts` relabels its hosts and reaper (a plain run, or `--reap`'s converge; a host's sessions end with it) and reports the count, and `--agents` reads its jobs as ours; the core's check reads its `queue-sweep` while the new one is absent. New jobs take `label-prefix` only. Equal to it: none | none: no job under another prefix is ours |
  | `wharf-runs/launcher-id` | claude-host's codesign identifier, which `rc-hosts --grant` signs it with and its build stamp holds; set it to the old `<prefix>-host` before a label move, so the move leaves the build and its grants as they are until the next signing | `<label-prefix>-host` |
  | `wharf-runs/rc-hosts` | where the registry's role `rc` has no line (its home alone runs them), the Macs that run Remote Control hosts (`rc-hosts`): host names, separated by spaces, commas or lines, compared lower-case. A Mac the key leaves out wants no host, and the plain run and the hourly `--reap` retire each one once its last session is gone; `--check` says the key keeps hosts off there. A key written empty names no Mac | absent: every Mac whose registry entry names it runs its hosts |
  | `wharf-runs/public-repos` | repo folder names a Codex or agy run through `harness` stays out of, beside anything under `projects/oss/` (the overlay's own checkout is private, never on it, since 2026-11-24) | `projects/oss/` only, with one line on stderr |
  | `wharf-runs/agy-mode` | the permission mode an interactive harness agy run starts in (dispatched builds use the explicit permission flag): `accept-edits` (edits only, every shell command soft-denied) or `auto` (agy's edits-and-safe-commands mode) | `accept-edits` |
  | `wharf-runs/agy-domain` | optional; the domain agy's own log must show the builder signed in to. Pre-flight checks the model catalog and refuses a logged address of another domain; each turn checks it again at init before sending anything (a fenced repo still needs a login its tenant owns); `builder-host make` copies this key | no Antigravity build; pre-flight falls back before sending a task |
  | `wharf-runs/brake-label` | the launchd job the studio brake stops (SIGSTOP), first non-blank line; a `wharf` start waits while that job's process is stopped, as it does while the brake's sentinel file (`.studio-brake` in the home folder) exists; on a Mac [the park pass](#the-park-pass) is held as well, and also where launchd does not list the job | only the file brakes |
  | `wharf-runs/headroom` | `<host>:avail=<min % free>,swap=<max GB>,rate=<max MB/s swapping>`, `*:` for any other host — the memory `headroom` lets `dispatch` start a run in, and a queue claim take one; the same names on macOS and Linux. A builder user's row (`<host>-gpt`) with no line of its own takes its host's, before `*:`: from its own file, else from its owner's slot-share publication (`dispatch-rc`), as its config holds no copy. Four more words have defaults when omitted. They are `battery=<min % charge>`, judged only on battery power (macOS, `pmset -g batt`; plugged in it never applies, whatever the charge), `swapuse=<max % of swap in use>`, `segments=<max % of memory compressor segments in use>` on macOS, and `disk=<min GB free>` on the home folder's volume. `battery=0`, `swapuse=100` or `disk=0` turns one off; a host's line stands whole, so name its memory words beside it (`<host>:avail=10,rate=50,disk=0`). Missing or invalid compressor counters leave the other checks intact. A battery or a disk that does not read refuses nothing and is said beside the verdict. The claim's no-room line starts with what held it, `power:`, `disk:` or `memory:`, and names each limit passed | 10 % free, 50 MB/s, no swap rule; `battery=30` and `disk=20` on every host, `swapuse=80` on a laptop (its builder users included) alone, `segments=70` on every Mac |
  | `wharf-runs/high-slot-below` | optional; changed live with `regatta limit set high-slot-below <host>:<n> --why '…'`, `<host>:<n>` or `*:<n>`, 0 to 32, `dispatch-queue high-slot-below` its reader. A run cap of 2 or more under it keeps its last free slot for a high or force entry: a normal or low claim, a finish's too, never takes it, whatever waits, and the no-room line says `last slot kept for a high or force entry`. On a builder user the cap judged is its Mac's total, never its own row. A live run's own `--next` still takes its run's slot, and a direct `dispatch` start meets the plain cap. With one slot left for normal work, a normal landing keeps none: whichever ranks first takes it. A builder user reads its own copy (`--with-builders`). 0 to 2 turn it off; a value that does not read keeps the default, said on stderr | 3 |
  | `wharf-runs/finish-linger` | optional; changed live with `regatta limit set finish-linger <host>:<n> --why '…'`, a fleet value of whole minutes from 0 to 240, `check --linger` its reader. How long an unattended finish's check waits for its head's CI before the summary ends `PENDING` (exit 4) and the session hands the head on (`check --ci-pending`, docs/finish-two-phase-2026-12-01.md S1); 0 is today's wait. A value with a leading 0 or one that is no number is refused | 30 |
  | `wharf-runs/verdict-wait` | optional; changed live with `regatta limit set verdict-wait <host>:<n> --why '…'`, a fleet value of whole hours from 1 to 168, `autofinish-run verdict-wait` its reader. How long a handed-over PR head waits for its verdict before `lander verdict` raises `overdue:` once while still watching (docs/finish-two-phase-2026-12-01.md R10, S3). A leading 0, 0, a number over 168 or non-digits is refused | 6 |
  | `wharf-runs/reserve-ttl` | optional; changed live with `regatta limit set reserve-ttl <host>:<n> --why '…'`, whole minutes from 1 to 240, `dispatch-queue reserve-ttl` its reader. How long an unstarted ledger reservation (`state == "claimed"`) waits before any peer sweep hands it back `queued` (`expire-reservation`, docs/queue-no-eat-2026-11-16.md S5, R8); a running lease is never expired by a peer. Three reservation expiries on one step park the job. A value with a leading 0 or outside 1–240 is refused | 30 |
  | `wharf-runs/run-cap` | optional; changed live with `regatta limit set run-cap <host>:<n> --why '…'` (as `headroom`, `load-max` and `load-margin`: this module's `limits` file; the core's README, Limits). `<host>:<n>`, a whole number from 0 to 999: the total busy slots that host holds at once (own + peers); 0 pauses the host: it claims and starts nothing (a pin, force and a direct start included; an owner's 0 pauses its builders too), its running work finishes and its queue entries are kept, and each refusal names the key (`dispatch-rc run-pause`). A running session's Codex or agy start, and an unattended council's Codex arm, wait at a 0 too, as at any full cap; so does the merge run of a vendor build that meets a conflict with main, which ends held at `merge` until the cap is positive; attended research goes on. reef never moves a 0, whatever the host's `lighthouse/reef` bounds. The host's first line wins; a value split one word per line reads as one, and a note after `#` or `(` as nothing; `DISPATCH_MAX_RUNS` over it, its 0 a pause too. `dispatch --cap` answers it for wharf and helm, and `--slots` for berth, so a peer reads what the host starts by. No `*` line: the default is `dispatch`'s own. A line that is no cap reads as none, said on stderr | 3 |
  | `wharf-runs/own-cap` | optional; `<host>:<n>`, 1 to 999, changed live with `regatta limit set own-cap 4 --on <host> --why 'reserve builder room'`. Caps the machine owner's own busy runs and reservations, including vendor runs, without counting peers. Claims, direct starts, vendor harness starts (ordinary, research and Orca retries) and a ship's Orca workers wait at this ceiling, including force starts; a queued landing keeps its last slot as it keeps the machine's. Builders are exempt from it: their own runs meet their row, and the Mac's total every user's (`wharf-runs/slot-share`). With own-cap 4 and run-cap 7, four owner runs leave three slots for builders whose rows permit them. The machine total still binds own + peers, so a smaller total can hold own starts before own-cap; reef can lower that total while leaving the configured own-cap alone, and never raises own-cap. `dispatch-rc own-cap` reads the configured value, and refuses (exit 2) one that does not read; malformed entries or unreadable layers hold starts. With the core unavailable, starts require both cap files to be absent | absent: no own ceiling |
  | `wharf-runs/run-memory-cap` | optional; changed live with `regatta limit set run-memory-cap <host>:<word> --why '…'`. On a systemd machine, each dispatched run's own `MemoryMax`, so a runaway process in it is killed alone: `auto`, a quarter of the machine's memory and never under 8 GiB; `<n>G`, 1 to 9999; `off` or `0`, no cap. `<host>:<word>`, a `*:` line serving a host with none; read at each start by `bin/systemd-launchctl` on the host that starts the run (a one-shot's unit holds the word of when it was scheduled). A builder row (`<host>-gpt`, `<host>-agy`) reads its own line, so set it with `--with-builders`. Standing jobs, CI runners and macOS are not capped. A user manager with no memory controller, or a `systemd-run` that will not start the run with it, starts the run without it, one line in its log. A value that does not read is `auto`, said in the run's log | `auto` |
  | `wharf-runs/start-floor` | optional provider floors: `<provider>:low`, `normal`, `high` or `force` (`claude:high`, `codex:normal`, `antigravity:high`; `agy` aliases `antigravity`, and either spelling replaces or unsets the same live line). `*:<floor>` serves providers without a line; a bare floor file reads as `*:`. Set one or more with `regatta limit set wharf-runs/start-floor claude:high codex:normal --on <host> --why 'reserve starts'` (`--all` for the fleet); `get` reads the table, and `unset wharf-runs/start-floor codex --on <host> --why 'restore starts'` removes one provider's live line. Each run meets its provider's floor, by its recorded harness, decoded arm or arm need; below it an entry stays queued, shown as `held: below the start floor (high)` on `dispatch --queue` and helm's board, with the judging host. The claim, sweep and direct fire path judge it; the next claim after the floor drops can take it, bar a builder coin's vendor arm, which the sweep re-draws as Opus once it has waited 30 minutes (`redraw_op`) and which then meets Claude's floor. A finish passes: a queued entry of kind `finish`, or autofinish-run's own `--start`, proved by its one-use receipt; a build's typed `--needs finish-queue` grants nothing. A malformed provider line uses `force` for that provider and says so once; a word that names no provider (`cladue:high`), or several values on one line (`claude:high,codex:normal`; one per line), holds every provider below force, and `regatta limit set` refuses it; an unreadable file, including the live layer, or one holding only a note, holds all providers below force. A vendor draw falling back to Claude meets Claude's floor again before it starts | `low`: nothing held |
  | `wharf-runs/claim-floor` | optional; the lowest priority this host claims from any queue, fleet or node-local: `<host>:low`, `normal`, `high` or `force`, `*:` for a host without a line. Set it with `regatta limit set wharf-runs/claim-floor force --on <host> --why '…'` (a builder user's row, `<host>-gpt` / `<host>-agy` (`<host>-cc` reserved for a Claude Code builder; the legacy `-codex` / `-antigravity` still read), is a host of its own); `regatta limit unset wharf-runs/claim-floor <host> --why '…'` restores the config's. An entry below the floor stays queued: a fleet entry for another host, a node-local one (a confidential scope's) until the floor is lifted; the sweep's `queue-unclaimed` card names the floor where no other host may take it. It is shown on `dispatch --queue` as `not here: wharf-runs/claim-floor is force here: …`; an entry pinned to this host (`--pin`, or the queue's own held-here pin; a named `--account` pins a login, not a host) is claimed whatever its priority, and a typed `--on` is a preference, not a pin. The priority is read as put (a low entry's age promotion orders the queue, it raises nothing). A value that does not read (outside the four, a line with no host, several values on one line, an empty or undecodable file, the live layer included) leaves the host claiming pinned entries only (`does not read here` for a file it cannot read, `is malformed here` for one it can), and `regatta limit set` refuses it | `low`: every priority |
  | `wharf-runs/wip-limit` | optional; per-repo open pull-request limit on unattended new design steps (`regatta limit get wharf-runs/wip-limit`; changed live with `regatta limit set wharf-runs/wip-limit 20 --all --why '…'` or with `<repo>=<n>` overrides such as `20,regatta=30` or `regatta=25`; `0` or unset means `15`). While a repo has more than `N` open PRs of ships that began no later than the step's own (ship-order S4: a PR stands at its queue entry's `ship_at`, else its branch's start in `ships.json`, else its creation; `gh pr list --state open --limit 1000 --json number,headRefName,createdAt` with `common.token()`, else GitHub's paged `/repos/<slug>/pulls` REST API, read once per repo per decision), or more open PRs of any age than the forced ceiling (`wharf-runs/wip-limit-force`; unset, that is `N`, so a step's age lets nothing past `N`), an unattended start of a new design step — a brief naming a design-doc step (`Steps: S<n>`, `Task: … S<n> … <doc>`, `Build [step] S<n> of\|in\|from <doc>`, or an un-negated `keel step <doc> S<n>`) that has not already started on the branch and is not a fix round, requeue, PR-landing brief, `kind: finish`, `relayed` or resumed entry, or a `stalls` mid-step `re-dispatched` retry, started via `--next`, an unattended caller, or a seed's own first start — stays queued as `held: <repo> has 73 open PRs, 52 of ships as old (limit 50)` (one number where every open PR counts) in the cap's waiting words (`dispatch --queue` and helm's board show the hold; without a queue home, `dispatch` refuses in the cap's waiting words) and starts once those drop to `N`; past the ceiling the hold names the whole count and the ceiling, `held: <repo> has 101 open PRs (limit 100)`. Fix rounds, finishes, continuations and attended dispatches still go; an unreadable count prints one stderr line and lets the step go (brake, not gate) | `15` |
  | `wharf-runs/wip-limit-force` | optional; the open pull-request ceiling for a new design step at `--priority force` (`regatta limit get wharf-runs/wip-limit-force`; the grammar of `wharf-runs/wip-limit`: a fleet number and/or `<repo>=<n>` overrides such as `100` or `100,regatta=120`). A forced step meets the higher of this and `wharf-runs/wip-limit`, counted as there, so it is held (the hold names the limit it met) only above that; unset, `0`, a number below the plain limit or a value that does not read leaves the plain limit. For any other priority it is the count of all the repo's open PRs past which an older ship's step waits too (`wharf-runs/wip-limit`'s row) | `0` (the plain limit) |
  | `wharf-runs/load-max` | `<load per core> [log]` — a host whose 5-minute load per core is at or over it is passed over for the next one its scope allows; `log` records the pick without acting on it | 1.5; log only while `load-margin` is unset or `log` too |
  | `wharf-runs/finisher-rotation` | `until YYYY-MM-DD`: the finisher rotation's switch and its last day. `autofinish-run` draws each finisher by coin, Opus or Sonnet at `medium`, and records the run in the log dir's `finisher-rotation.jsonl`; with the rotation off every finish run still writes its row, `arm` null (task-shape S1). A repo any of whose scopes says `"rotation": false` (or a `rotation` that is no bool), or one in no scope, keeps today's finisher; a confidential scope rotates unless it opts out so, its row carrying `scope` and `confidential: true` (the core's `scope_rotates`, since scope-rotation 2026-11-04; `autofinish-run`'s header; `autofinish-run rotation` reads the rows back) | today's finisher, dispatch's default model |
  | `wharf-runs/builder-rotation` | `until YYYY-MM-DD`: the builder rotation's switch and its last day (S6 of the Trim design). A run whose brief is sized — its `Tier:` line names `worker` or Sonnet (mid), `sr-worker` or Opus (big), reasons and effort included, or `principal-worker` (`principal-architect` stays off; since 2026-12-05; worker/sr-worker since 2026-11-14; specced or plain Opus before) — and that no `--model` or `--effort` was given for draws its builder once, by its size's weight per arm times the odds (`SIZE_ODDS`: worker 1:2:0:1:2:0:1:1:1:0:0, sr-worker 3:0:0:1:1:1:2:0:0:1:1 in coin order, the owner's 2026-12-05 odds: sr-worker Neon High 2 and Neon xhigh 1, worker Neon High and both Hydrogens 1 each; `principal-worker` reads its own `builder-odds-principal-worker` 1:1 `opus-xhigh=1,neon-xhigh=1` alone) where `dispatch` enqueues or schedules it, by `wharf-runs/builder-odds` (below; Opus, Sonnet, Gemini 4 Argon, Codex's GPT big and mid, and Gemini 4 Carbon; 3 in 5 Sonnet and no Argon until S3 of the Argon design, 1 in 5 before 2026-11-03); an Argon, Carbon, Neon or Hydrogen draw runs only on a builder host (its `wharf-runs/features` line names `agy`, its row on the hosts ref fresh) and adds `--needs agy`, else it waits for one until `wharf-runs/redraw-busy` (below) has it drawn again (or falls back to Opus — `opus-xhigh` for `principal-worker`, `opus-high` otherwise — principal-worker keeps this fallback by default; other classes require `draw-override`; the row says `fallback`; and whatever that key says where no builder host's row lets it claim the repo, its `claims`); the row's `brief_class` says which class (trim does not split by it yet: docs/todo-parked-2026-12-27.md [trim-brief-class]); every road carries the draw (`DISPATCH_ARM`), and the run's record and one row in the log dir's `builder-rotation.jsonl` keep it, which trim reads as `arm_source: coin`; a visible run's row is its watcher's, written once the start is known (`never_started` true for a run that sat at a first-run dialog, which trim leaves out of every tally). One arm per step: a re-dispatch, retry, requeue or another host's claim of a step runs the arm its first started draw ran (`DISPATCH_ARM_STEP`, the row's `kept_from`), a `--next` draws its own; each host's fenced rows (a confidential scope's stay) go onto `refs/regatta/hosts` as `rotation/<host>.json` (`dispatch-queue rotation put|get`), which another host's draw reads. A repo any of whose scopes says `"rotation": false` (or a `rotation` that is no bool), one in no scope or a registry that does not read draws nothing; a confidential scope draws unless it opts out so (the owner, 2026-11-04: one scope does, the others draw), and its row carries `scope` and `confidential: true`, which trim counts in its arm tallies only (the core's `scope_rotates`, since scope-rotation 2026-11-04); such a scope draws the claude arms only, never Argon or Carbon (Google), and a vendor word fires there as its Opus fallback. The fire path asks the key again on the host the run fires on, so every host that claims runs needs it (the overlay's config line on each, the Linux node included): a host without it drops the arm, said in the run's log (`bin/buildercoin.py`'s header) | today's builder: opus/high, or a principal tier's |
  | `wharf-runs/builder-odds` | optional; a fleet limit, changed live with `regatta limit set builder-odds 'opus-high=1,sonnet-high=1,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=1,neon-xhigh=1' --all --why '…'` (this module's `limits` file). The builder coin's whole weight per arm, by the arm's name, in any order, an arm left out weighing 0; or, as a live value only, positional in the coin's order `opus:sonnet:argon:gpt-big:gpt-mid:carbon:neon:hydrogen:hydrogen-xhigh:opus-xhigh:neon-xhigh` (three or five through eleven weights, e.g. `0:0:0:1:1` or `1:1:0:1:1:1:1:1:1:1:1`), read ahead of the named base line (a named base, never `1:1:1:1:1:1`: the config's grammar reads `1:` there as a host's word). A weight of 0 is never drawn; a sized brief draws by its size's weight per arm times these odds (`SIZE_ODDS`, live as `builder-odds-worker` and `builder-odds-sr-worker`; `principal-worker` reads `builder-odds-principal-worker` alone, while `principal-architect` stays Claude; `builder-rotation`, above). Read where a run is drawn and again where it fires: a weight of 0 for the drawn arm there runs today's builder, unrecorded; a claimed vendor word goes back to the queue instead, its re-draw owed to the dispatch host's sweep on the owner's own odds (no breaker strike; while that host's `builds` lane is off another host settles it by its own odds, or cards it, `wharf-runs/dispatch-host` above); and a value that does not read draws nothing. The row's `odds` writes the weights by `:`, which `buildercoin.py`'s `odds_of` reads in 3- and 5- through 11-weight forms beside #459's `n/d` (S3 of docs/argon-builder-arm-2026-11-03.md) | `opus-high=1,sonnet-high=1,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=1,neon-xhigh=1` (1:1:0:1:1:1:1:1:1:1:1, every host, Hydrogen in Argon's place by google-models D1-B; the owner, 2026-11-14, 2026-11-20 and 2026-11-23, Neon 1; 1:1:0:1:1:1:0:1 until hydrogen-xhigh, 1:2:0:1:1:2 before; Neon and Hydrogen appended at 0, google-models S3; Hydrogen xhigh appended at 1, and Opus xhigh at 1 by opus-xhigh, which an unsized brief draws too though the owner named sr-worker only) |
  | `wharf-runs/builder-odds-worker`, `wharf-runs/builder-odds-sr-worker`, `wharf-runs/builder-odds-principal-worker` | optional; fleet limits, changed live with `regatta limit set builder-odds-worker 'opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=2,carbon-high=0,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=0,neon-xhigh=0' --all --why '…'`: each arm's weight for a worker or sr-worker brief (multiplied into `builder-odds`), or for a `principal-worker` brief (read alone so Claude-off base odds keep its 1:1); 0 is never drawn for that size; read at the draw and again at fire, where a Claude word its size now weighs 0 runs today's builder and a vendor word fires as drawn (`bin/buildercoin.py` `SIZE_KEYS`; the owner, 2026-11-16, 2026-11-17 and 2026-12-05) | `SIZE_ODDS`: worker 1:2:0:1:2:0:1:1:1:0:0, sr-worker 3:0:0:1:1:1:2:0:0:1:1, principal-worker 0:0:0:0:0:0:0:0:0:1:1 (the owner, 2026-12-05: sr-worker Neon High / Neon xhigh, worker Hydrogen High / Hydrogen xhigh / Neon High, principal-worker Opus xhigh / Neon xhigh 1:1) |
  | `wharf-runs/builder-odds-fix` | optional; a fleet limit, changed live with `regatta limit set builder-odds-fix 'gpt-big=1,neon-high=1' --all --with-builders --why '…'` (the builder rows judge a vendor word by their own copy): a bug fix's weight per arm (a branch whose topic begins `bl-bug-`, autofinish's `fix_branch`), in builder-odds' forms, in place of `builder-odds` and the size keys (never a `principal-worker` brief's, which reads its own key alone); read at the draw, at fire, by the queue's redraw and sweep and by helm's backlog starter (`bin/buildercoin.py` `FIX_KEY`; `odds --fix` prints it; the owner, 2026-12-22) | `none`: a fix draws as every build does |
  | `wharf-runs/load-margin` | `<load per core> [log]` — how much lighter a later host must be than the ones passed over | 0.5; log only while `load-max` is unset or `log` too |
  | `wharf-runs/build-review-rounds` | optional; a project-shaped limit (overhead-roi S5), changed live with `regatta limit set build-review-rounds '*:docs=0,lt100=1,lt300=2,lt1000=2,ge1000=2' --on <host>` (or `<project>:…` for one project; a bare line written before S5 reads as `*:`). The build loop's round cap by trim's size band (review-gate's inserted lines; docs where every path is prose), a band left out reading the next larger band's; a plain number serves every band (1 to 5 by `regatta limit`; a hand-written 6 to 20 still reads). A judge's or a leak gate's own file, or a lane whose paths do not read, never takes fewer than the ge1000 word, and a loop that runs runs one round at least (the floors: wharf's `tests/test_floors.py`). Read at each round, so a change holds from the next one; a diff under 150 code and 400 test inserted lines caps each review loop at one full round (`build-review cap WORKTREE [--phase build|finish]`; the docs lane's build passes keep the configured cap for check repairs, while `--phase finish` caps `< 150` docs code lines at 1, and a loop read in the full lane keeps it), with the existing narrow round and answered continue kept; a value split one word per line reads as one, a note after `#` or `(` as nothing. A value that does not read is the default, said on stderr | `docs=0,lt100=1,lt300=2,lt1000=2,ge1000=2` (the owner's live cap of 2, 2026-11-12; 3 before S5) |
  | `wharf-runs/build-review-narrow` | optional; a project-shaped limit since overhead-roi S5, changed live with `regatta limit set build-review-narrow '*:off' --on <host>` (`<project>:off` for one project). `on` grants a review loop one narrow round past its round cap, in a build, a vendor build and /finish's own loop alike, where the capped round's real findings are all fixed and its check green: `build-review narrow` prints the range, the capped round's reviewed head to the fix tip, and its reviewers judge that diff alone; clean ends the loop clean, anything real keeps the cap (docs/finish-second-review-2026-11-02.md D2, the owner's 2026-11-08 pick). `off` keeps the plain cap and holds a gated cap fix. Anything else is the default, said on stderr, bar the gated cap fix, which reads it as `off` | on |
  | `wharf-runs/build-review-bar` | optional; a project-shaped limit since overhead-roi S5, changed live with `regatta limit set build-review-bar '*:any' --on <host>` (`<project>:any` for one project). What a confirmed finding must be to grant a review loop one more round, in a build, a vendor build and /finish's own loop alike (docs/review-economy-2026-11-10.md S1, D1-B): `code` a confirmed S1 or S2 on a code path (docs/, TODO.md, a CHANGELOG and `tests/` bar a suite runner are not; a skill, an agent, a README are; in the vault every path is), `any` every confirmed S1 or S2 (the loop before S1), `s1` a confirmed S1 on a code path, `class-a` a confirmed item of the verifier's class A, any severity, on a code path. A confirmed S1 or S2 on an `autofinish_exclude` path grants under every bar; a round whose confirmed findings all sit below it ends clean, their fixes in passing unread by another round. Anything else is the default, said on stderr | code |
  | `wharf-runs/build-review-cap-action` | optional; a project-shaped limit since overhead-roi S5, changed live with `regatta limit set build-review-cap-action '*:stop' --on <host>` (`<project>:stop` for one project). What /finish's own loop does after a narrow round that confirmed real findings (docs/review-economy-2026-11-10.md S2, D4-B): `fix-and-land` fixes them as `build-review picks` says (a `fix`, a `take` it writes under Taken unattended), checks the fix green, ends the loop `fixed-at-cap` (each finding's own file moved, no other code bar a suite `covers` vouches past, no code conflict with main resolved) and lands, the PR body listing each under **Fixed unreviewed at the cap**; `stop` keeps the cap and its fix round, as before S2. A head on an `autofinish_exclude` path instead gets `fix-and-review` (framework-overhead S5, D4-C): fix only the printed items, commit, check green and record the checked tip with `cap-action --phase finish --check green`; `narrow` grants one review over that fix, and over each conflict with main its rebase resolved, in the same run, then clean lands or a real finding holds, with no further fix or round. Narrow off holds this gated action. A `stop` pick, an `ask` pick (a `Reversible: yes` pick held by its class or condition, its skipper's: framework overhead S13), an S1, a head naming no readable file, an UNVERIFIABLE S1 left, or the vault holds under either (`build-review cap-action` says which). Anything else, or a key or core that does not read, is `stop`, said on stderr (a narrowing that does not read narrows) | fix-and-land |
  | `wharf-runs/free-share` | optional; a fleet limit, `regatta limit set wharf-runs/free-share 0.5` (S5's to arm). The share of hash-assigned vendor builds that run free, 0 to 1: a branch whose name's hash falls below it runs the machine's two ends with no review loop (bin/buildend.py). A value that does not read, or one outside 0..1, is 0, said on stderr | 0 (every build loops) |
  | `wharf-runs/diverge-mode` | optional; changed live with `regatta limit set diverge-mode <host>:arm` (a plain limit, the host the build runs on). What a hit of the build loop's divergence rules does (docs/rabbit-holes-2026-11-02.md S1): `shadow` records it on the round, logs a `kind: diverge` line with the evidence and runs on; `arm` stops the loop, `build-review round` exiting 5 with the evidence block, for the run to write the `Redesign?` item (`build-review redesign`), end it `diverging` and relay it, which dispatch's build prompt, `/finish`'s step 1 and run-vendor do since S2; since S8 that is `diverge-road ask`'s road, and the default `split` road continues a first trip and lands and splits a second (exit 6, below). Arming is the owner's, after S4's two weeks of every host's trips (D2-B). Anything else is the default, said on stderr | shadow (D2-B) |
  | `wharf-runs/diverge-floor` | optional, live as `diverge-mode`. Rule A: at the branch count's round 3 or later, real findings at least this and over half of round 1's; 0 turns A off. Like every count of findings the rules read, it leaves out what a third reader alone raised (`own` on the round) | 5 |
  | `wharf-runs/diverge-ratio` | optional, live as `diverge-mode`. Rule B: at round 2 or later, the branch's code lines added against main at least this times round 1's; 0 turns B off | 2.0 (1.5 until rabbit-holes S8) |
  | `wharf-runs/diverge-lines` | optional, live as `diverge-mode`. Rule B's second half: and at least this many more lines, scaled per axis by core `size_split.scaled_caps` (300 code, 800 tests at 200; an axis starting at 0 still meets its scaled bar alongside the combined ratio); 0 turns B off | 200 |
  | `wharf-runs/diverge-road` | optional, live as `diverge-mode`. Who takes an armed trip (rabbit-holes S8, D11-B): `split`, the step's first trip continues one more cap by itself (exit 0) and a second trip or a flat next loop lands and splits (exit 6: `build-review split`, then `end --outcome land-split`); `ask`, every trip the owner's `Redesign?` (D1-A, exit 5). An open S1, a live system (the brief's `Live:` line, or on a branch with no brief and no trace of a dispatched build its `Deployed:` commit record via `common.deployed`) or a `Reversible: no` choice is the owner's on either road | split |
  | `wharf-runs/diverge-second` | optional, live as `diverge-mode`. The rules a trip after the first counts on: `any`, `A`, `B`, or `off` (a later hit logged only) | any |
  | `wharf-runs/diverge-flat` | optional, live as `diverge-mode`. Rule F, the flat road: `on` lands and splits where the loop after a first trip's rule continue, at the cap it was granted, found no fewer real findings a round than the trip's loop and did not end clean; `off` lets it run to its cap | on |
  | `wharf-runs/diverge-early-mode` | optional, live as `diverge-mode`. The early signals (early-redesign S5), read at rounds 1 and 2 of the count: `shadow` records one on the round (`early_diverge`) and logs a `kind: diverge-early` line, and nothing acts on it; `off` records nothing. The wider words let `build-review approach` (S21) ask one judge at a time, on a signal or the fixer's proposal, before the fix (`early-redesign-max` looks a step): `triage` logs the ruling, `ab` acts on it for the steps in the treatment arm, `arm` on every step. A Claude build's loop asks it (S22), and a vendor's (S2). A round whose signal stands and whose step no judge may rule on logs one `kind: early-unjudged` line with its `why`, under those three words alone. `build-review suspect` previews the signal of a verified round without recording it | shadow |
  | `wharf-runs/diverge-r1-floor` | optional, live as `diverge-mode`. Round 1 signals at this many real findings; 0 off | 7 |
  | `wharf-runs/diverge-r2-pair-a`, `wharf-runs/diverge-r2-pair-b` | optional, live as `diverge-mode`. Round 2 signals where round 1 found at least the first and round 2 at least the second; either at 0 turns the pair off | 5, 4 |
  | `wharf-runs/diverge-r2-sum` | optional, live as `diverge-mode`. Or where both rounds together found this many, `diverge-r2-delta-floor` of them at round 2; 0 off | 10 |
  | `wharf-runs/diverge-r2-delta` | optional, live as `diverge-mode`. Or where the branch's code lines added grew by this many since round 1, from none too, with `diverge-r2-delta-floor` still found; 0 off. Rule B's growth signals as well, while anything is still found | 100 |
  | `wharf-runs/diverge-r2-delta-floor` | optional, live as `diverge-mode`. The round-2 findings the sum and the growth ask for; 0 turns both off | 3 |
  | `wharf-runs/early-redesign-max` | optional, live as `diverge-mode`. How many looks an early judge may take at one step, 0 to 2, with one accepted redesign (early-redesign S7) at most: it restarts the round count and grants one more cap (none for one asked at a step's second whole round after a cap of one, S26: it uses a review the loop already has); counted since the step's last clean, land or split, across continues and hosts. A judge's reservation (S16) spends one too, whatever the judge rules, and stays spent past the step's ends; the redesign it leads to is the same one. The second is a second look: a step not replaced at round 1 (a dropped replacement and a lost judge included) is judged again at round 2 where the signal still stands on the fixed code, never on a proposal alone; no step's approach is replaced twice. Only `build-review approach` reserves one, and never under `diverge-early-mode` `off` or `shadow` | 2 |
  | `wharf-runs/early-redesign-bloat-ratio`, `wharf-runs/early-redesign-bloat-lines` | optional, live as `diverge-mode`. After an early redesign, a round that still finds something keeps a `bloat` signal, logged as a `diverge-early` line, where the code lines added pass both this ratio of the replaced code's and this many more than it. A key at 0 leaves the other to judge, both at 0 none. Nothing acts on it, and `diverge-early-mode` `off` silences it | 1.25, 100 |
  | `wharf-runs/diverge-early-ab-share` | optional, live as `diverge-mode`. The early redesign's A/B (early-redesign S16): the share of steps, 0 to 1, in the treatment arm, where a judge's verdict acts; the rest are judged and logged alone. A hash of the project, doc and step ids draws it, so a step keeps its arm on every host with this same share and checkout folder name. Nothing is judged while `diverge-early-mode` is `shadow` | 0.5 |
  | `wharf-runs/diverge-early-gated` | optional, live as `diverge-mode`. Whether a judge's ruling may act where the build touches a gated path or its repo is `in_place`, beside what `diverge-early-mode` allows elsewhere: `off` never, `ab` for a step in the treatment arm, `on` as elsewhere. The ruling is asked and logged either way | off |
  | `wharf-runs/third-reader` | optional, live as `diverge-mode`. How many rounds the third blind reader's live trial takes over the whole fleet before it stops by itself, 0 to 1000 (third-reader-redo S2); `dispatch-queue trial status` counts them, and `build-review third-reader` starts one (S3), on a build's round 1 and on the review of its replacement in its copy (early-redesign S24). 0, or a value that does not read, is off | 30 |
  | `wharf-runs/builder-oversight` | optional, a project-shaped limit (overhead-roi S5). Per builder family (`claude`, `codex`, `antigravity`), `all` or the inserted lines under which `build-review covers` credits its clean loop after the usual clean-loop and unchanged-code proofs; `0` credits none (`claude` binds the yard road too, while a vendor build on the yard uses D3-C). A vendor's loop is never credited on a judge's or gated path, at any word; a value that does not read credits no one | `claude=all,codex=0,antigravity=0`: every Claude loop, no vendor's |
  | `wharf-runs/trust-vendor-review` | optional, the old key, read only while `builder-oversight` has no value. Exactly `on` credits Codex and Antigravity loops under 100 inserted lines (it meant any size before overhead-roi S5); anything else grants no vendor credit | off |
  | `wharf-runs/landing-road` | optional; a host limit by size band, changed live with `regatta limit set landing-road <host>:yard --why '…'` or a band list (`<host>:lt100=yard,ge1000=finish`; framework-overhead S8, D3-C; banded since overhead-roi S8). Who lands a done build's hand-over on this host: `finish`, today's unattended /finish run (`autofinish-run --by handed`); `yard`, dispatch hands over `--by yard` where any code band reads yard, which lands with no session and no model call a tip `build-review covers --road yard` vouches for (its loop's last whole review clean on that exact code hash, no gated path whoever built it, and a Codex or Antigravity build only under 150 code and 400 test changed lines off the judges' paths; a claimed vendor hand-over carrying its build record tries the claiming host's yard after importing that evidence) whose own size band reads yard, where nothing holds it as a hand-over (mode ask, handed_held, the landing switch, rule L, stamps owed, a fix round, an unprepared tip, open or landing-only D-items, moved publish gate inputs (`.helloworld/` or `.opensource/`)), readying the PR, restacking it on the list files and leaving the merge to automerge on CI green; anything else goes on to /finish. A value that does not read is `finish`, said on stderr | finish |
  | `wharf-runs/landing-audit` | optional, a project-shaped limit (overhead-roi S8). The audit share: the percent (0-100) of covered clean build loops whose landing still takes /finish's whole review on either road, chosen by a hash of the loop record's session id and start (not the branch's name, files or commit messages; the draw is the same on every host, while the share is the covering host's), so what a skipped review would find stays measured. A value that does not read audits every loop | 0: none (the lean and standard presets set 20) |
  | `wharf-runs/landing-reviewer` | optional, a project-shaped limit (review-vendors, landing half of S4 and S6). Who reviews an uncovered landing: `claude` runs today's `/finish` review; `codex` or `antigravity` routes through `build-review landing-review` to a vendor landing review round (`## Fix round` brief with `Review: landing <cli> <tip>`, dispatched `--harness`, no build turn, whole-diff loop with `review: landing` and `review=landing`), and `build-review covers` credits its clean end past `builder-oversight` while the key names a vendor. Principal builds, judge and gated paths (`autofinish_exclude`, `review_xhigh`), the vault, vendor-fenced scopes and the audit share keep today's review; a vendor round that already read the same code holds (exit 3) rather than looping or falling back to Claude. A value that does not read is `claude`, said on stderr | claude |
  | `wharf-runs/reader-rule` | optional, a live limit (review-quality S4). What a review reader must show in `build-review compare --readers` to read `keep`, `drop`, `swap` or `thin`: `NAME=NUMBER` pairs, one left out at its default (`looks=30,items=20,a=10,s=15,commits=20,pool=60,margin=15,noise=2,minutes=1.5,credit=0.2`); the four samples (`looks`, `items`, `commits`, `pool`) only rise. A value that does not read is the defaults, said on stderr. It changes no review by itself |
  | `wharf-runs/queue-repo` | the home of `dispatch`'s fleet queue (`dispatch-queue`'s header): `owner/name` on GitHub, or a path or URL; `off` turns the queue off. Every host that claims needs write on it; set the URL that host's git reaches | none: no queue, and `dispatch` runs as before it (`helm/logbook-repo` stands in once S2 lands) |
  | `wharf-runs/queue-repos` | the repos this host claims from the fleet queue, one repo key per line; `<key> pinned` takes that repo's entries only when pinned here (`--pin`; a login constraint or a preference is no host pin: dispatch-queue's `fleet_fence`) | every repo cloned here |
  | `wharf-runs/queue-repos-state` | written beside a builder's `queue-repos` by `builder-host make`: `whole`, or `narrowed` where that list is a placeholder (the owner's registry or tenancy did not read) or no Antigravity login is on; `dispatch-queue claims` then answers unknown, so no draw reads the builder as unable to claim a repo; absent on a builder, a list of one repo or none answers unknown too | `whole` |
  | `wharf-runs/pin-reasons` | optional host map: `host:id description`, one reason per line, repeating the host for each id. A typed root `--pin HOST --why "id: detail"` pins only for an id declared for HOST; otherwise it becomes `--on HOST`. The owner declares a new reason first to force a new pin. Inherited and automatic pins keep their rules | none: every typed root pin demotes to a preference |
  | `wharf-runs/queue-mode` | optional (dispatch-queue S10(g)). `writes`, or `<host>:writes` for one host: that host's queue home is for its own writes alone — `dispatch --requeue`'s ops, replayed from the outbox by its sweep at wake. It enqueues none of its own runs and claims nothing; `claim`, the default, as before. No host claims in a DarkWake (`pmset -g systemstate` without Graphics) | `claim` |
  | `wharf-runs/hosts-sample` | optional (the Engine room's S2). `off`: the sweep and the claims never start lighthouse's `hosts sample --put`, so this host puts no row on `refs/regatta/hosts` (`dispatch-queue hosts`); the suites' fixtures write it | on wherever a queue home and lighthouse are |
  | `wharf-runs/kick-roads` | optional (dispatch-queue S8, `bin/kicklib.py`): the kick's switch and its roads, `<host>:<road>[,<road>…]` (`sheep`, `orca`, `ssh`, tried in the order the line names them) or `<host>:none`; a value split one word per line, and a note after `#` or `(`, read as one line, a host's first line winning. The file's presence turns the kick on: a host that enqueued what it does not take kicks every eligible peer over the first road that takes it. A host with no line gets what exists: `orca` where `orca-pairs` names the pair this way, `ssh` where `wharf-runs/ssh` or `wharf-runs/kick-ssh` has its alias. This Mac's builder rows also use their configured `regatta/fleet-ssh` loopback aliases (`<host>-agy` / `<host>-gpt`, or the vendor's full name), with separate receivers; another Mac's loopback alias is never borrowed. A node's builder rows (`<name>-agent-agy`, `<name>-agent-gpt`, for the node `<name>-agent`) inherit its ssh road when they have no direct alias; `none` still disables inheritance. The node's receiver relays through its existing sudo to each configured builder's receiver, which starts its own suffixed sweep in its user manager; no builder ssh key or node kick config is needed. Each relay is logged as `builder-kick` in the node's `kicks.jsonl`, and the builder's `heard` row records `sweep_started`. `sheep` only where a line names it (a kicker cannot see a peer's listener; `dispatch --roads` prints what exists here, this host's listener included) | absent: no kick sent; receiving a kick still starts the local sweeps |
  | `wharf-runs/kick-ssh` | optional (`bin/kicklib.py`): `<host>:<ssh alias>`, read by the kick and message roads, after `wharf-runs/ssh`. For a host the ssh road may reach that no other reader of `wharf-runs/ssh` may: a scope's node, which berth would otherwise probe and place one-shots on, and pickup, stalls and `account doctor` would read. A line here is a road for `reached()`, as an alias in `wharf-runs/ssh` is; it reaches a host the entry's scope `berths` or a `wharf-runs/features` line name, since a repo with no berths takes its peers from `wharf-runs/ssh` alone | none: the ssh road reaches only what `wharf-runs/ssh` names |
  | `wharf-runs/kick-space` | optional (`bin/kicklib.py`): the space id of the private page that declares `kick/*` (`<meta name="ss-streams">`), published once under the kickers' full key's account. The sheep road presses over that space's stream socket, which presses only the streams its page declares; the kicker's python3 needs the `websockets` package (14.0+), and a host lacking either says so in `kicks.jsonl` and `dispatch --roads` and kicks over the next road | none: the sheep road is unavailable |
  | `wharf-runs/kick-stream` | optional (S8): `<host>:<stream>`, the spacesheep stream a host's kick listener hears on, for a listener shared through `--on-dir` (`dispatch-rc kick-listen install --shared DIR`) | `kick/<host>` |
  | `wharf-runs/power` | optional (S10(e), read by helm's stalls). `<host>:sleeps` for a host that may sleep, beside the core's laptops (`regatta/laptops`, else `regatta/laptop`), which may unless its line says otherwise: unreachable, with no queue word of its own younger than two sweeps, it reads `asleep`; any other host stays `unreachable` | only the laptops may sleep (`regatta/laptops`, else `regatta/laptop`) |
  | `wharf-runs/host` | optional: this user's fleet host row; `node-up` writes `<name>-agent` on a node so a transient hostname reset never renames its row, and `builder-host` writes `<host>-gpt` / `<host>-agy` (`<host>-cc` reserved for a Claude Code builder; the legacy `-codex` / `-antigravity` still read) for a builder user | the machine's host name |
  | `wharf-runs/only` | optional: features every locally claimed build must need; finishes are refused on this user | no extra claim filter |
  | `wharf-runs/launchd-domain` | optional: `user` loads jobs into `user/<uid>` with `LimitLoadToSessionType` Background | `gui/<uid>` |
  | `wharf-runs/slot-share` | optional: absolute shared folder with one owned directory per user. Each publish records live runs, reservations, the raw registry sha256 and this user's cap; an owner's also writes the registry's bytes into each builder's drop folder in its own (`for-<builder>/registry.json`, 0640 in a folder of the builder's group that `builder-host make` makes, 02750), which that builder's sweep re-copies from (`dispatch-rc builder-refresh`). Builders refuse claims when the owner's publication is missing, stale or differs from make's registry receipt; a builder has two bounds: its own row (the lower of it and the owner's published cap) bounds its own runs and reservations, and the owner's published cap, the Mac's total, bounds every user's runs together, so it claims while its own count is under its row and the Mac's under that total. The other users' runs count against its row only past the room its row leaves on the Mac (`peer_slots`, `peer_slack`), one count by which every reader of `busy()`, `dispatch-rc live` and `dispatch --slots` judges both bounds; a refusal names the bound that held, `its own runs hold it` or `the Mac's total holds it`, and force keeps one run over its row, the Mac's total, or both at once, never a second. Why: the owner's word is that builders share each Mac's run cap and that `own-cap` keeps the non-Claude slots (2026-11-11); counted whole against a row of 2, a Mac whose owner held 5 of 7 left its builder no room and slots 6 and 7 idle (builder-room, 2026-12-18). Owners select a peer's cap row through their first `regatta/fleet-ssh` binding of `<host>:<user>@localhost` (make prints it, including custom `--host` names), else for a builder user the first of its `<owner-host>-gpt` / `-agy` row and its legacy `-codex` / `-antigravity` row that the owner's run-cap names (the current one when neither does), else `<owner-host>-<user>` (dispatch-rc's `peer_row`; the slot share's reservations take the row the features name first, as their feature gate reads it); a missing or invalid cap inherits their own cap. A peer's published host or cap never narrows its count. An owner keeps one slot per live peer (that row, its publication fresh and under its own cap, its own count under its own published cap and the Mac's under the owner's: the owner stops at its cap less the slots kept) whose open-fleet build, one this host lacks a feature for, the peer's line grants and no run's own `--next`, ranks ahead of the owner's next; a peer that starts no run for 20 min of kept passes is passed over for an hour (`run-seed/peer-holds.json`; agy-claim-stall) | no sharing |
  | `wharf-runs/builder-gh-as` | optional, a Linux node's: the GitHub login whose token node-up's step 9 has `builder-host make --gh-as` share with each of the node's builder users (agy's, Codex's) (the owner's word: the access the node's own runs have, no second token), piped from the node user's gh, never printed. The owner's unlocked publications (never a count) also drop that login's token and the login (`for-<builder>/gh-token`, `gh-login`, 0640, only into a folder whose builder is still a user and whose group is still that user's primary one), from which a builder's sweep re-logs in when its gh fails (`dispatch-rc builder-gh-refresh`, refused unless the token and then its gh answer as that login); the owner's `gh-share` job writes a renewed token down within a minute, and a builder's git runs `dispatch-rc builder-gh-heal` before gh's helper, so a renewal in mid-run is waited out; with no key both drops are taken away | the builder's gh and everything that needs its clone owed; no drops |
  | `wharf-runs/builder-source` | optional: `builder-host make` receipt naming the owner, the raw and rewritten registry digests and the two homes the copy is rewritten between; the builder's sweep refreshes the copy and this receipt when the owner's published registry moves (since 2026-11-11: no make after a registry change), keeping the old copy on a drop file that is a link, not the owner's, group- or other-writable, torn or not the published digest. `check` reports registry and cap differences | no receipt; a builder configured with `only` and a user domain refuses claims until make |
  | `wharf-runs/features` | optional. One `<host>:<name>,<name>` line per host: the features that host has, lower-case opaque names a run asks for with `dispatch --needs a,b` or a brief's `needs: a,b` line in a leading `---` block (its first line `---`, closed by another), which every road that reads the brief joins: `dispatch`, `--next`, `pickup seed`, the yard's send; a line that is not names refuses. Only a branch's newest brief is read, so a later step's or fix round's brief repeats the line. A host claims a queued run only if every need is met by its feature line or a built-in rule; a need no host that may take the repo meets is refused at enqueue (exit 3), never queued. Example: `host-a:feat-a,feat-b`. A run that must stay on one host (its data or model store never leaves it) needs that host's own feature, `<host>-store` (`needs: host-a-store` for `host-a`), built in: that host alone meets it, with no line, so every host's copy judges it the same. A preference lapses when the host is at its cap, a need never does, so the entry waits for that host. A need no host this copy names meets (an unknown feature, a store of a host no line, berth or clone host names) is refused at enqueue, and a claiming host whose line lacks it skips the entry: it is never claimed. `finish-queue` is built in on Darwin and on a non-Mac with a loaded autofinish schedule, a valid publish word list and `/finish` in every enabled Claude login dir (the same probe as `install.sh --check`, once per queue pass). An explicit `finish-queue` grants it; `<host>:-finish-queue` overrides both grants. An unreadable features file holds finishes, and host samples omit negations. A missing prerequisite is named in the claim refusal and the queue row | none: only built-in needs |
  | `wharf-runs/base-merge` | optional, a live limit (fire-merge-main, 2026-12-09). `off`: a fired run with no `--after` starts on its branch as it stands; otherwise `dispatch` merges `origin/<main>` into the branch first (a merge, never a rebase), and a failed fetch or a merge git refuses is one `== base merge:` line in the run's log and the run starts unmerged. A conflict goes to one merge run (`run-vendor --merge-run`), and the step parks in `merge-conflict` only where that refuses; a vendor build's is left to `run-vendor`'s own merge, and one beside untracked files starts the run unmerged. A branch `/finish` curated (a ready PR, a `-raw` backup, a launched record) merges nothing. `dispatch --base-merge` prints what it reads. `--after`'s own merge (a conflict its merge run does not settle is FAILED) never reads it. A merge run whose launcher still works marks the tree, and a fire waits for it on either road | on |
  | `wharf-runs/neutral-side-refs` | optional, a live limit (node-identity-redo, 2026-12-22). `on`: what `wharf-runs` writes on side refs (a published intent, a vendor snapshot, a ship's pins, a requeue) names its branch or session by SHA-256 key, never by a name that holds a host's; every reader takes both forms, so turn it on only once every host's checkout holds those readers. Asked by a vendor snapshot (since S5), a ship's pins and `dispatch --requeue` (since S6; its commits and the brief's section then name no host: the fleet queue's entry keeps it in `requeued_sessions`, for `pickup transcript`) and a published intent, live or ended (since S11; its briefs stay as written). `dispatch-queue limit wharf-runs/neutral-side-refs` prints what it reads (`lib/siderefs.py`) | off |
  | `wharf-runs/deny-prompting` | optional, a live limit (deny-prompting, 2026-12-15). `off`: an interactive dispatched run's `--settings` drops `permissions.denyInsteadOfPrompting` and keeps `remoteControlAtStartup` false; read when the dispatch that launches the run starts. `dispatch --deny-prompting` prints what it reads | on |

  The core's own keys are read too: `regatta/laptop` (the Mac with a screen: a run's window opens
  there only), `regatta/owner` (the name the closing lines and refusals address, and the `by` of a
  marker the owner writes), `regatta/overlay` (the overlay checkout: a run's default repo, and the
  `bin/dispatch` its jobs name). With an overlay installed (that marker) `regatta check` names a missing key
  (bar the two `serve-label` keys, `brake-label`, `headroom`, `finisher-rotation` and `builder-rotation`, optional); the tools themselves never refuse over one they did
  not refuse over before: they take the default and say so on stderr. Host names are compared lower-case.
- **On a peer** (`--on PEER`): the copied script finds that Mac's own core (its `home` file or
  plugin) and reads that Mac's registry and config, so the peer needs the core installed, and
  the two keys where it has an overlay.

## Hail

`hail REF (--text T | --file F) [--kind event|report|ask|moved] [--about REPO:BRANCH:DOC[#Dn]] [--thread ID]
[--host here|<peer>] [--when idle|now] [--dry-run] [--json]` prints one record, `{road, verdict, target, at}`,
the verdict `delivered`, `queued`, `held`, `unreachable` or `refused`. By default a busy target is held as a
`hail-subs.jsonl` row (`queued`) that `hail subs --fulfil` sends once it idles; `--when now` refuses it instead. The frame is fixed text,
`HAIL <kind> from <sender> — <text> — about <repo>:<branch>:<doc>#<Dn> @<sha>`: a pointer, never an
answer's words (a text carrying one is refused). A hail is data to its receiver; it approves nothing.
It keeps `hail.jsonl` and the `--when idle` rows, `hail-subs.jsonl`, in keel's state dir
(`MEMO_STATE_DIR` moves it). Without helm's `asklib.py` the Talk and file roads
are skipped, said in the record. `--kind moved` (keel's lookout watch, lookout-realtime S8) tells a session its work
moved to a fresh run on another host: the file road first and always, a line kept for the session's next prompt on
this host whether its process lives or not (helm's prompt hook prints it under its own header), then the socket road
while the session is live; no Talk or mailbox road. It names the session by its full id, and refuses `--host`,
`--thread` and `--no-file`.

**Message peers** use the fleet's `refs/regatta/hosts`, read through `dispatch-queue hosts get --cached`
when `wharf-runs/queue-repo` is set. The sampler's `hosts put` refreshes that local ref (each claim and sweep starts it where
lighthouse is present and `wharf-runs/hosts-sample` is not `off`); hail and Stop hooks never fetch it. Fresh samples (at most 24 hours old, or up to 5 minutes ahead of the reader's clock) with bare fleet names become ssh destinations.
Configured aliases win in order: `wharf-runs/ssh`, `wharf-runs/kick-ssh`, then a named node's
`wharf-runs/nodes/<name>/ssh` (for its `<name>-agent` peer). An explicit `hail --host` tries aliases
before reading the fleet cache. No new message list needs maintaining.

Automatic discovery, mailbox pulls and helm's relays skip every name they add (kick aliases,
node folders, fleet rows) that is a confidential scope's yard or its own node (the core's
`nodes_here`, `<scope>-agent`, or a host whose fleet row is torn or whose `scope` marker, lighthouse's
sampler's, is no open scope here, however old the row); a kick alias alone is added only while a fresh,
unmarked row vouches for it; a node folder whose `scope` names no open scope here is blocked too, and a
builder user's row (`builder: true`) is reached only by a configured alias; a `wharf-runs/ssh` peer is
reached as before, a Mac yard included. A registry, a
yard or a node folder that does not read drops every added name. An explicit `hail --host <yard>` may still reach
that yard, under the sender and receiver fences and pointer-only rules. The caller needs ssh access
by its alias or fleet name (or the reverse mailbox road). Placement keeps its own readers of
`wharf-runs/ssh`; discovering a node grants no placement permission.

**The roads, in order:** socket (any Claude Code login on the target's Mac whose sessions share its
registry, as the login dirs do by link; idle only, read back from the receiver; a session whose record sits
in another registry, an unlinked login's or an Orca profile's, is unreachable by it), codex, orca, talk, mailbox, file. The target's own road goes first; the rest follow helm's
`surfaces.json` row `hail.roads` (missing: that order), and a road left out of it is never taken.

**The mailbox** is the Claude-only road between Macs where ssh runs one way (a yard reaches no laptop).
`hail REF --host PEER` that no ssh reaches writes a row, `hail-mailbox.jsonl` in the sending Mac's state
dir, addressed to the session on PEER. PEER's bell (`ask poll`, every 5 minutes on every host) runs
`hail mail --pull`: over its own alias to each peer it takes its rows (recorded there first, so two pulls
never take one row at once), posts each by the socket road under the same idle and read-back rules, records
the verdict in its own ledger and settles it there (a lost settle is settled from the ledger at the next take,
never posted twice). A row is written only for a host whose pull the sender saw within a day; otherwise the
record says `unreachable`.
A row whose session has ended on PEER comes back `ended`, a line in the sender's `hail.jsonl`; a busy
session's row, or one for a session PEER never ran, waits for the next bell, and expires unsent after
72 hours. `hail mail` lists a Mac's rows. Known limitation: a receiver with no ssh alias to the sender's
host and no Talk (a claude.ai/code cloud session) gets nothing; the record says `unreachable`.

## Schedule

`sh modules/wharf-runs/install.sh --schedule` writes and loads one launchd agent, `bin/autofinish
--sweep` every 10 minutes (it starts nothing until `autofinish arm` on that Mac); `--remove` takes it
away. Where an overlay is installed (its `regatta/overlay` marker in the config dir) it refuses on a Mac: the
overlay schedules the sweep itself. Off a Mac (the Linux node) the overlay schedules nothing, so the job goes
through `bin/systemd-launchctl` as a user timer, beside an overlay too, under `<wharf-runs/label-prefix>.autofinish`
where that key is set; a prefix moved (`label-prefix-previous`) boots the old job out. `--check` also names what a
`/finish` needs on the host: the publish gate's word list and the `finish` skill in each enabled Claude login dir.

`sh modules/wharf-runs/install.sh --schedule-probe` (with `--dry-run` first) writes and loads `dev.regatta.canary-probe`,
`bin/canary-probe` daily at 04:30, on this Mac: install it on a Mac that runs unattended work and nowhere else
(the install is what names the host); `--remove-probe` takes it and its beats away. It is a launchd job by choice, as
the sweep is: its start path is the one a fired job walks. An overlay's `wharf-runs/clock-scripts` replaces
`clock`'s default list, so it names `dev.regatta.canary-probe` there, or `clock check` reads the job as an agent-run one
still on launchd.

## Check

`main_red.compare_ci(worktree, capture_id, observed_main, ...)` is S52's read-only comparison for a frozen S19
capture. The caller fetches origin's main before the call. It returns `match`, `mismatch` or `unknown`; a match
carries versioned, digested evidence for S53/S21, with the original checked revision, qualified queue identity and
all failed job pairs. Case text and raw logs are absent. Supply one bounded `ci_actions.Actions` to replay reads
without a service. The default log bound is 4 MiB; an unsupported requested bound, unjudged contract command,
changed profile, partial run or incomplete log stays unknown. It creates no wait and grants no protection credit.


CI polling uses REST for PR lookup, head and mergeability reads, check runs and combined commit statuses.
The check and status endpoints use the exact head SHA. Each response page keeps its ETag, body and pagination
link for conditional requests; an unchanged 304 reuses that page, and a different head gets different cache
entries. Empty check and status lists keep waiting for required contexts. A rate-limit refusal waits at most
once per CI run, until the primary reset or at least 60 seconds for a secondary limit (longer if Retry-After
requires it), within the existing CI deadline, then retries only a read once. Local green-reuse probes never
wait. PR writes are never replayed, and captured headers and error bodies are not printed.

While waiting, check runs poll about every two minutes with a backlog and every thirty seconds once up to three
jobs remain and a required context has ended (a head with one required context keeps the two minutes). In the
window's last tenth, three minutes at most, both check runs and statuses are read about every fifteen seconds. Unfinished sibling
jobs count toward the backlog, including those behind an aggregate required context. Small random offsets spread
callers; no sleep passes the wait's deadline.
Near completion, commit statuses use a slower cadence and refresh before any terminal CI verdict. Routine PR
probes run every five minutes, with a fresh head check before a verdict.
Low-allowance backoff can extend check intervals until the reported reset.

**No whole suite runs on this machine where the repo declares CI** (checks-ci-only, 2026-12-22; the owner: "all
sessions should run any massive checks via CI by default, I shouldn't be telling that to anyone"). The rule holds for
every caller, attended, unattended, a vendor build or the lander, and `check` ends one of these ways:

| What `check <worktree>` meets | What it does |
| --- | --- |
| a verdict | `DONE n/n` or `FAILED`, exit 0 or 1 (3 with a command CI does not run, `UNRUN`) |
| no verdict: the `--ci-wait` window, a refused gh or push, no PR, a job GitHub never started, a run cancelled whole, a lost runner with no rerun left | `PENDING CI — <why>`, exit 75, neither a pass nor a red: run it again, the PR's CI goes on meanwhile |
| a vendor build's or a merge run's one test file, stopped at its time bound (below) | `PENDING CI — <file> …`, exit 75: left to the PR's CI, never run again there |
| a checkout CI cannot judge yet: uncommitted work ("commit first"), no `claude/*` branch, no gh, a branch already landed, a launched or readied PR main moved past | `REFUSED`, exit 2, with what to do first |
| `--local`, `--full`, `--fresh`, or `--only` of a command CI runs (a module's whole `tests/check.sh` included) | `REFUSED`; `--local-why TEXT`, a person's alone, runs it here with the reason logged |
| `--only <test file>`, or a line command CI does not cover | runs here |
| no CI road for the checkout: nothing declared, no PR workflow, no required checks, a branch that switches the CI provider (its own `main-protection.json` names none of main's checks), an origin that is not GitHub, a confidential or guarded scope | the check line runs here, its only check |

Before asking or waiting for CI, `check` runs the check line's `modules/wharf/bin/quality` command
in the worktree if the line names it. A finding ends the check with `FAILED` and a local log, leaving
any running CI alone. If the gate cannot start, crashes or exceeds 120 seconds, `check` says so and continues.
CI still runs its whole line after a local pass, which adds nothing to the count.

A merge run (below) gives its `--only <test file>` a time bound, five minutes (`FILE_BOUND_S` in `lib/mergeprompt.py`),
where CI is the road, or main brings it in: `run-vendor` leaves a mark in the worktree's git dir while the run works, and `check` stops a file
still running at the bound with its children (`bin/check_bound.py`; on a Mac, a helper in a session of its own whose
parent has ended is not found). The summary then ends `PENDING CI — <file> …`, exit
75: left to the PR's CI, neither a pass nor a failure. The prompt also gives all the run's test files 15 minutes together
(`TEST_BUDGET_S`, `VENDOR_MERGE_TEST_BUDGET`); no tool enforces that total. A file that had printed a failing case by then ends as a failure.
Near the end of the merge run's own time the bound is shorter, so the run can still write its verdict. While the
run works, every `--only <test file>` in its worktree has the bound, bar a person's `--local-why`; no other checkout has
one, nor has a line command CI does not cover: no CI run stands behind it.
A vendor's build or fix turn gives its test files a bound too, 20 minutes each (`BUILD_FILE_BOUND_S` in `bin/run-vendor`); a merge
inside it keeps its own five.

`check <worktree> --road` says which of the two a checkout is (`ci`, or `local — <why>`) and runs nothing. What does
run here ends with whoever started it: `bin/check_owner.py` watches the session or program that called `check` (through
its shells, and across a session resumed under a new process), and once it has been gone for a minute the script, its
children and the CI wait stop, the summary ending `INTERRUPTED <p>/<t> by its owner's end`.

`check <worktree> [--ci-wait MIN] --out <dir>` takes PR CI (`--ci` is also accepted) when
a PR workflow and required checks exist and every matching scope permits it. Commit
before calling it. A PR whose required checks are green on this exact tree counts as `PASSED <when> CI`
on both roads, before any fetch, push or label edit. Otherwise it fetches origin/main and merges it if needed, aborting a conflict and reporting
its files, then pushes only the current `claude/*` branch without force (bar a DIRTY curated PR's rebase, below, pushed
with a lease on the head it read). It finds or opens a non-draft
PR labelled `hold`, keeping automerge off, and waits for this exact head's required contexts from
origin/main's `.github/main-protection.json` (never the branch's own), else the branch protection API. The Linux matrix and scoped macOS share run in parallel, spending
CI minutes; each call may open or ready a PR. Dispatch asks both builders to use it in their
review → fix → check loops; `build-review round --check green|red` records the outcome as before.
`/finish` curates and rebases first, pushes, then runs `check --ci --ci-no-merge` on the tip to land,
with the review gate in parallel; on a moved main it starts unless GitHub reads the PR DIRTY, when it
fails and asks for a rebase. Its `pr ready` releases
the hold CI added; a hold already present before CI, or an explicit landing `--hold`, stays in place.

A PR already readied by `/finish` cannot receive a merge of main unless `--ci-merge-main` is given;
that flag is the owner's yes, refused unattended. With main moved, a ready landing is refused
unless `--ci-no-merge` starts on the head as it stands (failing `FAILED main moved;` if the PR
reads DIRTY), or the PR reads DIRTY (below: a held one is rebased, a launched one
is `PENDING CI`, naming it). Use `/finish` to rebase a landing PR.

`--ci-pending MIN` bounds an unattended finish's wait (finish-two-phase S1; MIN from `check --linger`,
`wharf-runs/finish-linger`, 0 off): MIN minutes from check's start, the shorter of it and `--ci-wait`. Once the head is
pushed with its PR open, no answer (the window, a refused or timed-out gh read) ends the summary `PENDING CI — <why>:
local inputs passed, the head's verdict is owed` and exits 4; a red inside the window,
CI's or a local input's, is `FAILED`, and a job GitHub never started, a PR reading DIRTY, a run cancelled whole and
a lost runner with no rerun left (none owes a verdict) end `PENDING CI`, exit 75, as without the flag. A checkout with no CI road runs its line whole. Never with `--builder`, `--local`
or the local-only options. A round recorded while the check is owed takes no `--check`; a loop whose last round found
nothing then ends `build-review end --outcome reviewed`, which vouches for nothing until `build-review checked
<worktree> --summary DIR` (any session, the tick's included) completes it to `clean` on the green a check run's folder
holds: `DONE n/n` with no UNRUN line, a whole line's run of a commit on the branch with the same code. The PENDING
line names the head and whether it is on origin (`<out>/ci-pushed`), and a helper killed after the push, once every local input passed (`ci-local-passed`), ends `PENDING CI` too.
Local inputs running beside CI stop at that same window, even after a CI green. A stopped input supplies no pass,
including one whose TERM handler exits zero; the check ends interrupted when those local inputs remain owed.
New PRs open as drafts, labelled before they are readied; a failed label call leaves a draft.
Once readied, later checkpoint pushes run the PR's CI too. A signal ends the helper with `INTERRUPTED`,
and build-review counts a clean merge of main as no new code.
Commands with inputs CI lacks are in check_ci.py's explicit
`LOCAL_COMMANDS` list: today the contract's private publish gate, `helloworld check . --ref HEAD`, the
core's `overlay_refs.py .` lint, whose name kind reads the caller's overlay marker, lighthouse's `private_names.py .`,
which reads the overlay's own list, and one more repo's private-word scan (`scripts/private_words.py`).
Unattended checks include listed commands from both main and the branch, so a new gate runs
before it lands and a branch cannot drop main's gate; each runs once. A listed command only main's
line names, whose script the branch lacks, reads `ABSENT`, as on the local road.
They run here beside the CI wait, including when CI was already green; their result
counts in the summary and a local failure fails the check. CI green ends `DONE n/n`; red or a moved PR head ends `FAILED`
and exits 1, with each failed job and its failing log lines in the summary, full failed-step logs
beside it where GitHub Actions provides them (external jobs retain their log link). No
network, a refused push, no PR or no verdict within `--ci-wait` (whole minutes, default 120) ends
`PENDING CI — <why>`, exit 75. Its reason (also `<out>/ci-unavailable`) names the call and its exit code,
`command refused: git push (exit 1)`, the program and its verb words only (no argument past them: no URL, ref or token),
and an OSError, ValueError, TypeError, KeyError or AttributeError check_ci did not expect names its type and line
(any other exception stays red, as before) (`internal error: KeyError at check_ci.py:<n> in hold`). A call that times out is no such answer yet: a gh read, the fetch or the push
of this head is tried again after 15, 30, then 60 s while the `--ci-wait` window lasts (PR writes never are), and a red
already read on the tree stays `FAILED` unless a later read reads it green (a rerun); a timeout or a pending read never
clears it. A PR GitHub reads DIRTY (it conflicts with main) runs no CI, so `check` reads its REST `mergeable_state` (a read of its own,
on a ready PR whose main moved, under `--ci-no-merge` on a moved main when the PR already holds this head; in the wait, while no required context reports, the head read's own reply, so about every five minutes and confirmed a minute or more on) and says `check: PR #<n> reads DIRTY: …` at once rather than wait out the window: where the caller owns
the branch (check's mark, a hold note or /finish's curation on it, never an unheld launch) it takes main once (a curated
PR rebased onto origin/main and pushed with a lease on the head it read, a build's PR merged as on its start) and waits on
the new head, a conflict aborted and `FAILED`; under `--ci-no-merge` it is `FAILED main moved; …`; anyone else's PR is
`PENDING CI` with the DIRTY reason named. A required run cancelled whole (every failed job `cancelled` by a person, a newer run or before any step ended; one GitHub cut at its timeout-minutes
stays red), once every other required context has ended, is no
verdict, never `FAILED` (dirty-pr-ci-wait, 2026-12-03). If every red was cancelled before any step ended,
`check` reruns the linked Actions runs with `gh run rerun <id> --failed` once and keeps waiting within the
original window. It validates every non-green job in each workflow, including nonrequired jobs, before rerunning.
Stale job links after an accepted rerun stay pending until the replacement job supplies a verdict. A second unrun cancellation,
a refused rerun, or a job that ran before cancellation is `PENDING CI`; a rerun that runs and fails stays `FAILED`. The same
waiter road covers a self-hosted runner lost mid-job (lost-runner-rerun, 2026-12-30): when every failed job in a completed
Actions run has no failed step and carries GitHub's own lost-communication annotation (never by runner name or missing log
alone), `check` reruns the run's failed jobs once with `gh run rerun <id> --failed` (after validating every non-green job in
the run, the PR head, and the run's head SHA) and keeps waiting within the original window; any real failure beside it stays
`FAILED`, and a second loss on the same run or a refused rerun is `PENDING CI`, never looped (a PR nobody waits on stays red
until its next ask, or `pr rerun-red` / `pr restack`). A checkout with no CI road
asks `headroom check --no-log` before its line: on a host over its headroom limits (memory, swap in use, battery or disk; exit 3) or its processors' load,
nothing runs, the summary ends `INTERRUPTED 0/0 by no room — …` and the exit is 75 (run `check` again later); room, or
a headroom that cannot tell, runs the line. Guarded repos and confidential ones (the core's `fenced_scopes`) have no
road, but for a confidential repo whose main (origin/main, else main; never the branch) holds a
`pull_request` workflow and a `.github/ci/line` declaring every command of its AGENTS.md check line: its code and PR
CI are on GitHub either way, so it takes CI (the owner, 2026-11-27: "ci yes").
A required failure returns red immediately, even while another job is pending
or missing. When gh reports no checks yet, check keeps polling
until a verdict or the wait limit. A CI green never fills the local pass memory.
CI's coverage comes from `.github/ci/share.sh line` where the repo has one (regatta), else from
`.github/ci/line`, any repo's declaration: one check-line command per line, written exactly as AGENTS.md writes
it, for each command its PR CI runs (`#` lines are notes; an exact match only, and a line naming no command of
the check line is said and ignored; unattended, origin/main's file, as the check line is). Contract commands
neither CI's line nor the explicit local list runs remain `UNRUN <command>`, exit 3. Without a CI line to
compare, check runs locally. An unattended run (any builder: Claude, Codex, Antigravity) that starts one of the
`.sh` suites CI's line covers by hand is denied by wharf's checkpoint hook, which points it at `check --ci`; the
UNRUN ones stay its to run.

With the landing switch on, a completed default build hands its landing to dispatch (`--by handed`). On a host
with a shared fleet queue it does so with the switch off too, the landing queued for a host whose switch is on,
unless the build was prepared there (`build-review prepare`), had a typed pin or routes to a host-local store:
those park for the owner, as on a host with no fleet queue.
The hand-over reads its changed documents and review result, and requires a clean tree whose exact tip
is on origin. A legacy landing-only question or a wait solely for a step stamp does not ask the owner:
the finish removes the obsolete question and lists owed doc/step stamps in the PR. A stamp is owed only
when its Course doc is not on the branch, or the build's ⏳ line (`Stamp owed: <doc> S<n>`) names that
doc and step and keel reads the step as `wip`; a step not started, blocked, without a status keel knows,
or missing from its doc holds, whatever the closing line says. A landing question counts only where the
branch added it, and one the owner answered hold holds. Real unanswered
decisions, warnings and unfinished waits hold. Every refusal records a `to land:` action in the run's
`launch` field, which helm shows in one S6 card independently of the closing line.

`bash modules/wharf-runs/tests/check.sh` — scratch paths only; no Orca, no network, no real launchd
(macOS). The core's shared launcher sentinel (`modules/regatta/tests/lib/suite.sh`: `launchctl`, and `systemctl` and
`systemd-run` where the host has them) sits first on every suite's PATH: it passes the reads that file lists, and
refuses and records anything else, so the check fails naming the call and the suite that made it. A case stubs its launcher with a path (`--launchctl`,
`DISPATCH_LAUNCHCTL`, both `SYSTEMD_LAUNCHCTL_SYSTEMCTL` and `_RUN`): `bin/jobguard.py` judges a bare word real. The suites run in three lanes at once (test_dispatch heads lane 1), each lane printed whole, in lane order,
when it ends; `WHARF_RUNS_CHECK_LANES=1` runs them one after another, and a one-lane run (that, or `--shard`)
prints as it runs. A suite the checkout lacks is
skipped with a line.

Vendor builds (`run_vendor`) keep the start cap, memory and provider floor checks: the CLI's own floor under the start lock, and Claude's floor again for an arm that falls back to Opus.

`bash modules/wharf-runs/tests/check.sh --list-shards` prints a partition of every script;
`--shard NAME` runs one group in one lane; off macOS it runs `LINUX_OK`'s suites only, and
`WHARF_RUNS_LINUX_PROOF=1` runs the group whole, to prove a candidate. The check line names the suite
once (a Mac's whole line runs it in lanes); `share.sh` splits it into one id per shard. The PR's
`check-linux` runs the eight that passed on Linux (#500, 2026-11-05; `pickup` waited a day for the self-hosted runners' `lsof`); and `queue` (five jobs, with test_queue in two parts on `queue-1` and `queue-3`, `TEST_QUEUE_PART=k/2`, test_ship on `queue-2` and `queue-5`, `TEST_SHIP_PART=k/2`, and the rest on `queue-2` and `queue-4`) since its finish cases judge a prepared host by
stand-ins (mac-share-speed, 2026-11-06); `check-ci` and `vendor` (three jobs, `vendor-1` through `vendor-3`, `TEST_VENDOR_PART=k/3`) since ci-parallel and vendor-linux (2026-11-22); test_build_review on `review-1` and `review-2`, `TEST_BUILD_REVIEW_PART=k/2` (2026-12-30); the macOS share runs `wharf-runs-macos`, only the suites' darwin parts (test_harness_mac.sh, test_rc_hosts_mac.sh, test_vendor_mac.sh; mac-light, 2026-11-22; test_remedy_mac.sh since mac-rounds-lighter, 2026-12-29).
`test_vendor` runs `TEST_VENDOR_JOBS` slices at once (unset: 6, or the cgroup's CPU quota where that is smaller), each in its own scratch dirs; `TEST_VENDOR_JOBS=1`
or a named class runs it in one process. `TEST_VENDOR_PART=k/n` runs one part of its cases in those slices, and `TEST_VENDOR_LIST=1` prints their ids and runs none.
`test_harness` needs macOS's research seatbelt, and `test_rc_hosts` compiles and signs the TCC
launcher; both stay in `macos`.
`share.sh` names a command ending in `tests/check.sh --shard NAME` as `<module>-NAME`, and a plain
`bash <module>/tests/check.sh` whose script answers `--list-shards` as one such id per shard, as it does that command inside
a file guard, `{ [ ! -f F ] || bash <module>/tests/check.sh; }` (keel's and helm's), the guard on each shard. Both Actions matrices
read `share.sh linux-ids`; CircleCI's static matrix must match `.github/ci/linux-ids`.

## The judged merge run

A build whose start meets a merge conflict with main takes one merge run (ships-default S2: `dispatch`'s
`merge_conflict` on the `--after` and base-merge roads, or a vendor build's own launcher), one per branch and main
tip (`.git/claude/merge-runs.json`); a vendor build's Claude remedy run (`run-vendor --remedy`) starts one more on that
tip, under a ledger slot of its own. A remedy that needs resolution uses one headless Claude turn (`sonnet`, `high`) in a disposable editor,
on dispatch's outer login pick and attempt. An ordinary start merge uses `dispatch --start`, or, on a builder row,
one turn of the build's own CLI. The launcher, never the resolver, proves the
prepared merge's state, runs the conflicted modules' suites through `check --only`, then asks a judge of another model to
read main's, the branch's and the merge's diffs against the merge base (a file only one side changed: from that
side's version to the merge's; `bin/remedy.py`, queue-no-eat S14, D4-A of `docs/queue-no-eat-2026-11-16.md`): Opus over the Claude merge run; on a builder row, the other vendor's CLI first
where declared, else another model on the builder's own CLI, never Claude (run-vendor's `MERGE_JUDGES`). A change
of Gemini effort alone is no different model. A merge whose decided diffs no one prompt holds is read in up to 24
pieces, one turn each, every one of which must pass; a later judge of `MERGE_JUDGES` that is ready there joins where
the first cannot take them all. A `sandbox` remedy is judged on a question of its own (`remedy.py judge --question sandbox`): is the builder's saved
snapshot still there, repaired and not weakened, with no unrelated change. Every path the snapshot changed, bar a
submodule's pointer, is read against its one parent, which must be the merge base, else the remedy holds before its run;
where only hunks fit one prompt, those the result carries as they stand are left out.
Only a `pass` with both sides kept is committed; a failed
check, `fail` or `unsure` holds and the step parks in `merge-conflict` with S11's dry-merge wake (a `sandbox` remedy's
hold keeps its own code, has no wake and parks for a person). Where no other model
may judge, the merge holds; a judge that gave no result is the host's failure, and the tip's run is not spent. A
person's merge state (a merge already open, a merge run left alive) parks as `merge-left`.
After a restart of the host, the next start clears a merge run begun over five minutes before it and
keeps its files, unverified, under `refs/merge-runs/restart-<commit>`; a sweep on that host wakes a build parked over one, once a boot. A merge it cannot tie to that run, one somebody worked in
since, or one with other files left beside it still waits for a person.

`merge_run` connects `remedy.private_merge`, `open_editor` and `editor_turn` for both remedies (remedy-wall S7).
The live conflict probe is captured before abort, with matching merge drivers and marker style. The prompt names
the exact parents, the copy's brief, a read-only inventory, affected paths and stage contents, and the bounded JSON resolution list.
The launcher captures regular bytes once; after launch no trusted Git enters the editor, including after a cut.
The turn uses one headless
`acceptEdits` turn with Read/Glob/Grep/Edit/Write, no hooks or MCP, an explicit read-only login, a real-root trial
and a private readiness pipe. A conflict under `.claude/` holds before launch. Only a launcher-minted `EditorWait`
authorizes an unspent refusal; its atomic common-dir receipt is consumed once. Prompt handoff confirms one attempt.
Its file tools are denied the login's home, where the checkouts, transcripts and logins are; the private folders must lie outside it.
Bounded group shutdown precedes import and cleanup; an unproved end retains the private roots. The path wall leaves
reads, network, services and Linux metadata changes outside its guarantee. The launcher supplies stop and accounting
callbacks and owns `import_edits`. The outer record keeps the pick and bounded turn receipt, never the raw prompt
or answer. No nested screen, child record, ownership transfer or remedy start receipt remains. Existing ordinary
start merges retain their separate start road. A fault of the host's before the prompt spends nothing; paid turns whose
judge gave no result are counted (`losses`) on the remedy's one ledger row, and the third on one tip holds.

What the turn left is then proved, checked and judged away from the live checkout:
`run-vendor`'s `candidate_proof` is `merge_run`'s own proof read in the private candidate, and `candidate_site` gives
`judge_merge`, the check and judge both roads share, its check, its commit and its repository there. Where CI is the
check's road, by the live checkout's word before the turn, nothing runs here. Else `remedy.check_copy` runs the
installed `check` on one fresh copy with its own git files, behind a wall of its own, with no login variable (files under HOME stay readable), no pass memory and
its logs in its box. Its exit code and printed lines come back by pipe; after a pass a git inside the box compares the copy with the
candidate's tree, submodules included, and nothing reads that copy afterwards. A changed copy, a failed
check, an unrun one or one with no bounded end holds; one this host could not run or finish is lost, unspent.
The commit has the pinned HEAD and tip as its parents, in that order, and is on no ref.

`run-vendor`'s `install_merge` puts that one commit into the live checkout. Its objects come
in as a single pack git checks whole. `remedy.live_takes` asks the checkout's own git what it would do with the changed paths, in an
empty folder first: a hook or setting of the checkout's content, an active filter or a converted file holds (an untracked `.gitattributes` is asked for its filters alone). So do local edits, a file (ignored
ones too) where the merge adds one, a submodule's files where it takes one away, a protected path, another operation open there, and a moved branch or owner. Then
`MERGE_HEAD` is written, the tree checked out, the branch moved from exactly the pinned HEAD, the result compared, the caller's ledger row
written and `MERGE_HEAD` removed, in that order. While it stands, the checkpoint hook, dispatch and the next remedy leave the tree
to a person, so a launcher killed at any step commits nothing. No lock of another git is cleared, no tip or edit of another writer is
put back. A git that refused before its first file leaves the checkout as it was, and that is the host's failure, unspent; where somebody changed it
meanwhile, or git stopped later, the mark stays and the hold gives the one way out that fits every such state:
save other edits, then `git read-tree <commit> && git reset --hard`.

## Vendor builds

Role shapes live in `settings/models.json`, read through `gate.module_table("wharf-runs")`;
a config `wharf-runs/models.json` replaces the whole file. Each `kind: role` row has
`shapes` (provider to model/effort, or `"off"`) and `prefer: other|same`; `provider: off`
disables the whole role. `gate show`, `check`, `set` and `GATE_VENDOR_*` overrides apply.
`vendor.build.arms` owns each arm's model/effort; the coin keeps its tokens, order and odds.
An `"off"` build shape stops that provider's drawn and typed builds (`off` for Claude holds
principal tiers too); a typed `--model` overrides a vendor's. A switch reaches a builder host
at its next `builder-host make`, which also removes an old copy once the owner's file is gone.
`vendorlib.resolve_role(site, builder, wt)` checks declared, installed CLIs and their limits.
Vendor builders keep the Claude-free road. Other-vendor roles end at the builder when the
other vendor cannot run; same-provider review keeps the builder's selected model (a Hydrogen build
no coin drew is reviewed on `vendor.review`'s own shape, Neon), and
review plans still choose each reviewer's effort. Rebuild callers pass `builder_shape`
to retain the build's model/effort. `model_for` only queries a shape, without login probes.
`role_turn` loads `prompts/<role>.md`, rejects resumed conversations, starts a fresh CLI and
returns a role receipt including `fallback: same|other`; a review saves its selection in
`role.json` beside its reports, plus each turn's actual model/effort in `<turn>.role.json`.
A vendor build's early redesign (early-redesign S2, `run-vendor`'s `early_road`) stands between a round's verifier and its
fix, under `ab` and `arm` (`triage` asks and only logs), never in a landing round or over an unsettled S1:
`build-review approach` gives the answer, and asks no judge in a round whose own rules arm a stop for the owner. `patch` is the ordinary fix; with no early signal and three findings or more, that fix turn is offered a proposal where a judge could rule on one, and
it goes to the judge. `split` takes exit 6's road. `rebuild` starts a fresh turn in a copy, hands what it left to `build-review
rebuild --made`, waits for the copy's own check (`--finish`; where main moved into a conflict with the copy GitHub runs no CI,
and the check is the build's own after the promotion: `candidate.unchecked`), reviews the copy's whole diff under the build's name and login
(`vendorreview.review(…, owner=)`) and promotes it as one commit where that review left no S1 and no more findings at the bar than the round it answers. That review is then the round's,
and the next fix turn is told whose code it reads. Anything short of that leaves the branch as it was and fixes the
reviewed code. An S1 confirmed with evidence goes to the judge like any other finding (S35, both roads), unless the round trips a rule of its own, a stop D11 gives the owner, or follows another session's round: a redesign's note names a
regression case for each, a replacement that lacks one is dropped, a split is not open, and the row says `confirmed_s1`.
A round whose check is red goes there as well: the judge is told so, a split is not open, the replacement's maker is told what failed, and the row says `reviewed_red`.
A held step is asked again every 10 minutes (`VENDOR_EARLY_WAIT_S`), and none starts with less than an hour of the run left. A
replacement whose turn or review fails, holds or runs out of time is dropped; a usage limit, a taint or a stop ends the run.

`vendorlib.design_pass(wt, branch, split, cli, identity_args_fn, …)` gives the step a `build-review split` wrote its
design pass, on `vendor.design-pass`'s shape. One fresh read-only turn answers in named fields (approach, what is
kept, evidence with a `path:line`, the regression proof). The launcher alone writes them as keel's `> **Design pass.**`
under the split's heading, commits them (`Design-pass: <doc> S<m>`), proves that only that step's hold cleared, then
marks the source steps done. A pass already in the section is kept and no turn runs. A split of work that was split
before must bring new evidence or a smaller cut, else it is refused and the owner is asked. A Claude build takes it by
`build-review design-pass`: a free vendor's turn, else a prompt for a fresh architect its session starts.

`run-vendor` takes a round's exit 6 through all of it with no Claude turn (its `split_road`): `build-review split`, the
design pass, the source steps' stamps, the branch's tip on origin, a check of that tip where code moved after the last
round, `end --outcome land-split`, then the hand-over. No next step is dispatched before that landing. Uncommitted work
in the worktree holds it before it writes. A split or a pass refused before the push is undone, this attempt's commits
alone, and becomes the owner's `Redesign?` as an exit 5 is; past the time cap, over a split committed before this run or
where two splits of the hit stand, what is written stays and nobody is asked. For a vendor `redesign` writes that item only once origin's
round ref holds the hit's `road=ask`. From the push on nothing is reset or asked: a refused push, check or end holds with the hit open,
and a check with no CI verdict yet ends `pending`, the hit open too.
Where the end is not proved on origin (its tries spent, or a stop inside it), the run leaves its review record open and
sends no other end. The split's trailer may then be on this clone's round ref alone, and the next `build-review` call here
that syncs (`hit`, a `round`, a new run's pre-flight) publishes it: that lifts origin's hit and queues no landing. So
first send the same `end` under that run's own session id (`CLAUDE_CODE_SESSION_ID`), then `/finish` the branch, since
that `end` queues no landing either. Another vendor build's session is taken too, on a record of its own; a session that
is no vendor's is refused, and still publishes the trailer; with no session id nothing is read or sent.
A branch whose newest brief names another step than the one this run built asks the owner too.

A vendor run that starts on a branch where such a split stands takes it up before anything else (early-redesign S19): no
build turn, no round again, whatever road its brief asks for. `build-review hit --item` prints `road: split` for the hit,
and `stands --vendor` and the pre-flight let it draw a vendor; a Cap park item, or a hit on the owner's road neither answered B or C on the newest brief's own work nor still unwritten, stops
them, as does one of a `/finish` or attended loop, and one whose round names steps and not what its run was started on (a
Claude build's). One whose `Redesign?` item is written, in any Markdown file at HEAD, stops the pre-flight alone
(`stands` reads no doc), which hands the build to a Claude run. A snapshot of unfinished work goes to its recovery ref,
never into the worktree. The run finds what the last one left: the findings in this worktree's record, a section on the branch, its pass, or a split trailer this worktree's record wrote and never ended, where only the end and
the hand-over are owed: that run stamped its own steps, so nothing is stamped again, and a step the brief gained since
stays open: one of another doc stops the hand-over, one of the split's own doc holds the resume at its `end`. Where keel holds the committed step for no pass (its commit's `Design-pass:` trailer alone released
it), the source steps are stamped and the split goes on; a step finished meanwhile holds. Any refusal over a section
committed before this run holds too, a second split of the step or a brief that names other steps among them: the section
stays, so a question beside it would contradict it. With no section yet, a brief that names other steps than the round's
run was started on asks the owner, as in that run: the round's trailer holds them (`built=`, `-` for none), beside the
`steps=` of the newest brief, which that builder may have written for the next step. A round with neither word is split by
the brief. No vendor run has a turn to fix a red check of the split's tip or to clear a file a check left, so either
holds, in the run that made the round too. After each of these holds over an open hit, and where two sections of it stand,
the split was killed as it wrote one, its `end` is refused for what the branch holds, or a step, its status, its doc or the section's pass does not read as keel's, the
next start in this clone is a Claude run's (`claude/split-stuck/<hit>` in the common git dir marks it, `hit --item` then
prints no `road: split` and `stands --vendor` answers as `stands` does); where the
trailer is written already, no hit stands and the hold names the `end`, the session
that holds the record by then and the `/finish` a person sends, for once the brief names the split's steps alone.
A split another worktree published is left alone: nothing there says whether its landing ran.

`dispatch BRANCH --harness agy|codex`, typed Gemini/GPT models and the vendor
coin arms use `run-vendor`. Every builder and harness runner (`vendorlib.py`,
`agybuild.py`, `harness_adapters/codex.py`, `harness_adapters/agy.py` and
`harness_adapters/orca.py`) composes its box (scratch home, temp folder, environment
and wrapped command) through `modules/regatta/hooks/vendorbox.py` (enforced by
`modules/regatta/tests/vendorbox_lint.py`), keeping only argv building and stream
parsing in the adapters. A build runs under its vendor's own wall with no proxy;
the seatbelt and its proxy are the council arms' (wharf's `council`, and
`harness_adapters/codex.py` when it runs one), and each arm stays on it by S1 and
S6: agy's ("`read_file` read a canary outside the workspace and the one beside the
login (agy's stream: 17 and 24 bytes)"), Claude's ("`Read` and the sandboxed `Bash`
read a canary no deny rule named; `WebFetch` connected to a loopback listener"), and
Codex's until a held host/user vendor verdict enables its own wall (D3-A / S6 / p10). A typed `--harness agy` with no model follows the brief's tier (the owner, 2026-12-22):
`gemini-4-hydrogen-high` where the tier table names Sonnet (a `worker` or Sonnet brief; `vendor.build`'s
`hydrogen-high` arm shape), `gemini-4-neon-high` where it names Opus or Fable, every fix round included
(the shipped `vendor.build` and `vendor.review` shapes; Carbon before
google-models S3). On Neon and Hydrogen a turn asked `xhigh` (a review the gate plans at xhigh) runs that family's
`-xhigh` id; Argon and Carbon top at `high` and run it there (the agy adapter's `model_for` and `effort_for`). The
`hydrogen-xhigh` and `neon-xhigh` coin arms run their own xhigh model ids, every turn at `--effort xhigh`.
The launcher owns fetch, the initial merge, explicit branch pushes, checks,
fresh reviews and the verifier, then resumes the builder thread for fixes.
While a builder turn runs, the launcher saves its current files as a local snapshot commit under
`refs/vendor-checkpoints/<branch>`, at most once per checkpoint `PUSH_EVERY` (600 seconds), and publishes
it to `refs/wip/<branch>` on origin only after the turn, behind the trust check: a Codex or Antigravity turn
can write the git dir, so while it lives no launcher git may run a hook, a clean filter or a signer it planted
(every snapshot call runs under `core.hooksPath=/dev/null`, blobs are hashed with `hash-object --no-filters`,
`commit-tree` with `--no-gpg-sign`). The trust check covers the hooks dirs and the config keys that run code,
by value: a change during a live turn holds it, one another process makes between turns is adopted, and
rescue or requeue compares against the run's last check. These snapshots include untracked files and use
a temporary index and `commit-tree`; the builder's HEAD and index stay as they were. The scope fence
still applies, protected paths and `.codex/` / `.gemini/` stay out, and conflict markers refuse a snapshot.
A cap, signal, refused continuation or crash takes a final snapshot before end handling or a reset.
Its ref, commit, file count and added/deleted line counts appear in the run record and end line.
A failed push retains the commit under `refs/vendor-checkpoints/<branch>` locally and records that publication is owed.
Each queue sweep rescues dead vendor worktrees before claiming work, respecting live process, launcher
and session locks and the turn's git trust proof; it also retries an owed snapshot push. A record with no
trust digest, a taint hold, or one from before vendor checkpoints is never pushed; a settled end and a
worktree unchanged since its confirmed rescue are not snapshotted again, and rescue writes only its own
keys over the record as it is on disk.
An automatic retry retains its claim while publication is owed, including when the end is replayed
from the outbox. It becomes claimable after the sweep confirms publication in the ended run's record.
A hard-crashed run without an end marker also keeps its claim until that sweep confirms its final
snapshot or a clean published tree. A skipped or failed rescue grants no release; this covers untracked work. Both holds are bounded
(`VENDOR_WAIT_BOUND`, six sweeps or an hour, whichever comes first): then the claim ends `died` with a card
naming rescue's last reason. A worktree that is gone confirms at once.
Vendor publications lease the last observed or successfully published side ref. If another host
has replaced it, the old host keeps its work separately at `refs/wip/claude/recovery-<sha>`
(locally and on origin when reachable), and leaves the successor's snapshot intact.

The next vendor build restores unfinished side-ref work before its first turn and tells the builder
where it came from. Completed turns replace their consumed snapshot with their committed head on the
side ref, so curation cannot make a later build restore an obsolete partial turn. This also retires
an adopted snapshot when the resumed turn is too short to create a new receipt. A failed completion
push keeps an owed receipt and local head ref for finalization or rescue to retry; consumption is
recorded after origin acknowledges it. A restart reconciles that receipt before selecting any saved work
and holds while retirement is still owed. Manual requeue and automatic retry keep the same hold,
including deferred queue operations, until publication succeeds or a successor replaces the old offer.
Finalization records an unpaid retirement as a checkpoint error. Already-incorporated snapshots
record adoption for the next turn to retire, including when the merged snapshot adds nothing to an advanced branch.
Reading a remote ref grants no replacement lease when
restoration refuses; explicitly discarding saved work observes and authorizes that replacement.
Merge drivers install before the first turn captures its trust digest, including a restored turn. A branch
past the snapshot's base merges the saved edits over its current tip, including an `--after` merge
or restored briefs (git 2.38 or newer, checked before this restoration). Already incorporated changes
need no restoration. Conflicting changes and divergent history never hold and are never dropped: the
snapshot goes to `refs/wip/claude/recovery-<sha>` (locally and on origin), the run's record names it
(`snapshot_recovery`), one line of the first prompt tells the builder, and the build starts from the
branch tip. An `--after` start clears a dead vendor run's edits before its merge, where origin holds all of them
(`vendorcheckpoint.py dead-dirt <worktree>`), and keeps them on the same kind of ref: `git show
refs/wip/claude/recovery-<sha>` reads them, and `dead-note <worktree>` prints what each Claude run there is told.
Different local edits still hold for inspection. An existing local snapshot newer than origin's
copy is retained. `run-vendor --discard-wip` retires saved work through the same durable publication
receipt as completion, replacing the side ref with the current branch head under its observed lease.
An owed discard publication holds the build before its first turn; the sweep retries it, so finalization
or a later host cannot resurrect an old unpublished receipt. A restored turn finishes
before the launcher's usual merge of current main. Completed turns still commit and push on the
branch. A cut continuation's half-finished files are snapshotted (`Reason: cut continuation`) before its
reset and are never restored: a clean end or rescue retires them from the side ref, keeping them under a
recovery ref, and another host that finds one there recovers it instead of restoring it. A restart whose
retirement publication is still owed is held, so no other host restores the obsolete snapshot.
The initial merge and check's later merge settle header-only plan conflicts through keel's
merge reader even when the builder cannot reach its configured driver. Status counts the merged
steps and Routed keeps the branch's own line (one inherited unchanged yields to main's); any other conflict goes to
one merge run (below).
Only a clean review/check end schedules a changed next brief.

The two ends (pipeline S2, `docs/bro/builder-pipeline-council-2026-11-15.md`; `bin/buildend.py`). Every builder gets
its brief and a card of about 1 KB: what to hand back, what is refused, its lifetime and, for a free build, a token
ceiling. It hands back commits as fast-forwards and a typed result, `python3 "$BUILD_RESULT_TOOL" done` or `blocked
--why … [--doc D --item Dn]` (`bin/build-result`, staged into each turn's scratch dir), which writes the worktree's
`.build-result.json` (cleared before/after each turn and excluded from snapshots, never `info/exclude`) bound to its
HEAD. No result, or a stale one, after one nudge on the same conversation ends the run `no result`, a stall card, never
done and never an ask; a blocked result's D-item is relayed through helm's `ask relay` once its commit is pushed. The
shape, free or loop, is the branch name's hash against `wharf-runs/free-share` (0 until the split is armed), written on
the queue entry at its first claim and carried by the lander's fix round with the build's arm. A loop build keeps the
review loop below; a free build meets the machine's end alone: the check, one fix turn with its red log, then `red`
(a parked stall for a person), or on green the brief's Course steps stamped by the launcher, the next brief and the
record. A brief's `Review: finish only` runs free outside the hash's population, and a completed diff on a gated path
(review-gate's classes 1 and 2) runs the loop whatever its hash, as does a resumed split (`population: split`) or a build the owner's B continues (`answered`); the record's `shape`, `population` and
`road` say which. A failed vendor build, a zero-commit one included, is never re-run as Claude. Landing stays
with `/finish`. A failed, held or capped build reports its reason, last round,
tip, host, log path and next move on its existing PR through the landing's
commenter; no PR is opened. A refused comment is one line in the run log.
The queue keeps the outcome and reason for `dispatch --queue --all`. A failed
ledger build that started a vendor turn retries within its step budget and backoff on the same branch
and arm, with the same priority, needs, routing and original note. Holds and review caps park as unfinished.
Legacy entries retain their one automatic retry and leave a second failure ended for inspection.
Failure
context travels separately to the retry's first prompt. A retry of a run that had committed
its build resumes it: the first turn may add nothing and the loop goes on at the check. The retry entry
retains the preceding end's details. Stops by signal or the queue
and before-turn waits neither comment nor request this retry.
A moved main that does not merge cleanly, at the start merge or at the check's CI-road merge, takes one road
(`merge_main`, merge-hold-heal; a Claude build's conflict at its fire, in `dispatch`'s base merge or `--after`'s, takes
the merge run too, through `run-vendor --merge-run`): a conflict confined to keel's plan headers is settled by keel's rule (`planmerge`);
any other goes to one merge run. On a builder row (`wharf-runs/only` names the arm's CLI, as on every vendor build's
host, whose user has no Claude login) that run is one fresh turn of the build's own CLI and model
(docs/merge-hold-heal-2026-11-17.md D1-B): the launcher merges that main tip and leaves the merge open, conflicts and
all, and the turn resolves each file keeping both sides' intent, runs the conflicted modules' suites through
`check --only` (where CI is the road, only the test files that cover the conflict, conflicted ones first, each within five minutes and all
of them within the prompt's 15) and writes
a one-line verdict; the launcher stages what it resolved. Where only the sandbox stops a test, the verdict is
`SANDBOX: <file> ...`, one to eight tests tracked on either tip, and the launcher runs each outside the sandbox before
the judge: a failure, or a file `check` refuses, holds the merge; one that cannot start here waits for a host. Elsewhere it is one Claude run,
`merge-<topic>`, through `dispatch --start` (Sonnet `high`, `--account auto`), which merges and resolves the same way,
its record `no_push` (dispatch-rc's `push_run` pushes nothing of it on any end road) and its checkpoint's push off.
Before a builder's turn the launcher records each conflict's working file hash (or absence) and index stages; an
untouched binary, binary-driver, symlink or modify/delete conflict holds with its path before the launcher stages
anything. An explicit staged choice counts as a resolution, as does a changed file or deletion. Submodule conflicts
hold persistently before a turn starts; text conflicts keep the marker proof using their configured marker length.
A Claude run still open at its time limit whose verdict already says `MERGED: suites passed` is ended, and once its
process is seen gone its merge is proved like any other; an exit that cannot be confirmed holds.
Either way the launcher proves the merge (the verdict, no unmerged path, no conflict marker, nothing unstaged or
untracked) and commits it with a `Merge-run: suites passed` line, and the build goes on from it; anything else is
aborted and reset (a commit kept as `refs/merge-runs/<session>`), on any other time-out or a stop too. A remedy run that ends with
nothing pushed takes a commit of its own that changes a protected path (an env file, a vault folder, `.codex/`, `.gemini/`)
off the branch the same way, so no later session's checkpoint pushes it, a local file in the way moved into
`claude/put-aside/` in the common git dir, which outlives the worktree. A Claude run past its
time that `dispatch --end` cannot end is never reset under: its merge stays open, a commit it made is kept as that ref
with the branch moved back, and the build's end pushes nothing. One merge run per (branch, main tip)
(`claude/merge-runs.json` in the common git dir; a refused Claude start is a wait, three on one tip a hold, except at
a Claude build's fire, which always waits and tries a stopped or killed run again); none
starts with under 900 s of the build's time left; an `ask` branch, the cap, or a run that does not settle it holds as
before, its reason in the hold line. `build-review review WORKTREE --cli antigravity|codex [--builder CLI]` runs one
review round (with no `--builder` its fallback is recorded `unknown`). Review roles prefer a second vendor whose CLI is installed and whose limits pass;
a missing, disabled or limits-blocked second road falls back to the builder in a fresh process. When the builder's own
limit is spent, unsure or not ready here as well, the round waits as a limit (the build kept and requeued).
A selected reviewer whose later pre-flight refuses waits as a limit (spent, the owner's unknown, or this host not
ready: requeued for another host); a fence or a refusal a person settles holds the loop. Each turn repeats the scope fence and scans its message before sending.

Antigravity uses the landed `harness_adapters/agy.py` argv helper with
`--dangerously-skip-permissions`, `--sandbox`, and stdin stream-json, without
a plan mode. On macOS the builder's own sign-in file is copied in (0600, the per-run
keychain left empty), else the builder keychain's item fills the per-run keychain; on Linux it copies the builder user's own native `.gemini/antigravity-cli/antigravity-oauth-token`
under the moved HOME (0600, its directory 0700; no links). An agy build never runs
as a node's own user (the Argon design's D1, answered B for Linux nodes on 2026-11-07):
on Linux `agybuild.builder_wall` refuses, before any turn, a uid with no make receipt
(`wharf-runs/builder-source`), the receipt's owner itself, or one that can list or search
its owner's home, so the wall is the kernel's permission denied, never a guard's word
(a pre-flight refusal: exit 3, the fallback). Linux agy ignores
`GEMINI_CLI_HOME`. Pre-flight starts agy with empty stdin and checks its native
sandbox startup without a model call. A `Terminal sandbox unavailable` diagnostic
holds the run even if agy also says it enabled the sandbox; missing startup
confirmation holds it too. Each turn repeats this check before sending a task.
On Ubuntu the refusal names the required per-binary AppArmor `userns` grant;
installing that profile is a host administration step. There is no unsandboxed fallback.
On both platforms,
the scratch home carries Regatta's guards and any verified sheep-gated reporting (a fresh turn's
`<verb>-<topic>` goes to it as `PLAN_SESSION_NAME`, with an id of the start as `PLAN_SESSION_LAUNCH`), a local AGENTS.md pointer
and the conversation state kept between build and fix turns. Reviewers and
verifier each start a fresh conversation, bar a reviewer (the plain one or the code reviewer) that
ran out of time with files unread: it is resumed once in its own. The common git directory is added
to the sandbox for commits in linked worktrees. No live vendor probe is part
of the test suite; real-user keychain and sandbox probes remain S2/S9's.

On a builder without `accounts.json`, pre-flight matches an authorized login against
the native agy home and the separate `.regatta-logins/<label>/.gemini` homes. Other home
layouts need registry rows so `account pick` can select them. Each candidate uses
lighthouse's quota probe, cache, exhaustion records and `judge()`.
A failed probe may use its own cached reading for at most 20 minutes; otherwise
it holds with `own login: limits unknown (…)`. Its 5-hour and weekly refusals say
`own login:` followed by the judge's reason, including cooldowns; a newer native
reading can outdate an old exhaustion record. The owner's slot publication grants
only routing permission, through a separate `antigravity.fence` verdict per open
repo with opaque row and expected-email references. The selected home must match an
authorized email, which is verified again before prompts; the conversation retains
that identity. Labels and addresses stay out of the shared publication. Each reference
also carries that login's own narrowing bars as its registry row writes them (`bars`: its
week and window maxima, old aliases as written; never budgets.json or a live week line), which the builder applies to its own probe of that home,
and the owner's limits verdict for the repo (`room`, with the sanitized reason when
false; absent where the owner cannot say). A home whose login is past its own bar (a
70% week at 71%) or refused by the owner's reading is skipped as spent, so the next home
runs and a build with none requeues. Once a run's first turn has succeeded, its login's
5-hour soft bar and pace no longer stop it; the hard and weekly ceilings, a lock, a
cooldown and a person's hold still do. That is for a login with bars of its own that the owner
judges by the pair (`window_soft_max`, `window_hard_max`) in any layer: its registry row,
budgets.json or a live line; one with only the old window keys in every layer keeps its flat bar. The owner sends
`window_hard`, the 5-hour hard ceiling it judges by, with every login that has bars: a running build
passes the soft bar, and an owner's refusal by it alone (`window_soft`), only under that number, and
stops at the soft bar where the number is missing. An owner's stricter week ceiling reaches a build
only through the owner's refusal. A home that passes with 30% or more of its 5-hour
window used, ahead of that window's pace when it was read, is passed over for another
authorized login known not to be ahead; the owner's walk decides when there is none, and
pre-flight goes back to it when the other login fails a later check. A bar that does not
read, a shared login or paid overage holds (agy-two-logins S2). builder-host make and check report each labelled
login in the builder's own `.regatta-logins/<label>/.gemini`: `ok`, `owed`
(`account-tokens --label <label>` delivers it from the vault; a bad file is owed too, as a
build only skips that home) or `--` (another tenant's login, one no repo the builder takes may run, or, on a
node, one in no home of its own, which `account-tokens --check` on the Mac reads).
Confidential scopes are omitted and tenancy/confinement still apply even
when the owner's quota is unknown or exhausted. A missing, stale or older publication
without the verdict and identity references holds with `owner's fence:`; no combined quota bit
grants permission. A publication is stale past `SLOT_FRESH` (1200 s). The owner keeps its block younger than
`AG_REFRESH` + the longer of `AG_TEND` and the gap to its next sweep's start + `AG_PROBE_BUDGET` + the publish wait
(300 + 600 + 120 + 60 s at most for a block that carries nothing; a count in the gap shortens it) whatever its sweep's length: every count, the
sweep's start and a ticker every 60 s while a sweep runs start a detached `dispatch-rc refresh` once the block is 300 s old, and a refresh runs
one `account limits LABEL --cached --repos-stdin --json` call per login across all open repos (reading Drive-backed config local copies first on the `claude-host` road, falling back to 8-at-a-time per-repo reads on older `account` binaries), starting none past its budget; on timeout or spent budget, a repo keeps its last good verdict while still inside `SLOT_FRESH` (preserving its original timestamp) and otherwise reads unavailable with the cause words. Owner publications retain their combined verdicts for older
readers, whose limits still hold them until they update. Hosts with `accounts.json`
keep their existing `account pick` road.

Headless Chrome will not start inside agy's seatbelt, and `--sandbox` stays on.
A builder turn (never a reviewer's) gets a render relay instead: its
`KEEL_CHROME` and `CHROME` name `bin/chrome-relay`, which hands Chrome's own
argv to a broker (`bin/renderrelay.py`) the launcher runs beside the turn,
outside the seatbelt, as the same builder user, through a folder in the turn's
own temp folder (`TMPDIR`), which no other turn is handed and the broker never
reads or writes for a call. The broker runs only the flags it lists, headless, one local
page under the worktree or that temp folder, the network off (a dead proxy, no
name resolves). A council arm's broker alone is handed ports, the arm's own
(`fence.claim_ports`): it also takes `http://127.0.0.1:<port>/…` at one of them,
and its Chrome connects to those and nowhere else. Chrome writes into a folder in the launcher's cache, and the
broker copies a plain file from there to a path under the same roots, walking
each folder from the root's descriptor and following no link. Every call runs
on a fresh profile of the broker's own, in place of any `--user-data-dir` asked
for, whose downloads go to the call's own folder: without one, a page's scripted
`<a download>` landed in the builder's Downloads folder (probed, 2026-11-08). On
a Mac, Chrome and its helpers run under a `sandbox-exec` file wall compiled by
`fence.profile` (`modules/regatta/hooks/fence.py`): no data read
under the builder's home or the launcher's temp folder (the run's agy box and its
sign-in token) but in the two roots and the call's own folder, with Chrome's own
sandbox off (`--no-sandbox`: it cannot start inside another), the renderer
sandbox traded for the file wall a page actually reaches. A worktree page read
the box's token by XHR and by an iframe before it (2026-11-08). Off a Mac there
is no wall; a Mac whose `sandbox-exec` is missing renders nothing. A
render ends when Chrome exits,
when its output is complete (Chrome may never exit), at the timeout (what it
wrote is kept), when its caller stops waiting, or at the turn's end. keel's
`chrome_path()` callers (its render, ui and decision cases) and helm's board
and engine cases reach it unchanged; keel.sh's cases that name the Mac's Chrome
by path do not, and pitchlib's pages load a web font the relay's network-off
flags block. The build prompt names it. The broker runs chrome-headless-shell
where `builder-host make` installed it (Chrome for Testing's build, pinned with
its hash, root's and read only in `/Users/Shared/regatta-chrome`): full Chrome
crashed as a builder on a Mac with no display, and the shell drew there.
Full Chrome is the fallback off a Mac; on a Mac the relay refuses it, since it
cannot start behind the file wall.

A yard node gets the same pinned build (node-chrome, 2026-11-10): `node-up.py`'s
step 2b runs `bin/chromeshell.py` (the install `builder-host make` shares) as the
node user, and where it reads short, through the node user's sudo, into
`/opt/regatta-chrome` (linux64, or linux-arm64; each zip's sha256 pinned in
`renderrelay.py`), with the apt packages its `ldd` reads as not found and a font
where fontconfig lists none. Then one headless screenshot as the node user: the
host's `wharf-runs/features` line carries `chrome-shell` only on that PNG, a
typed `chrome-shell` included (never `chrome`, which names the Claude in Chrome
extension since needs-chrome). `node-up.py chrome --host HOST` runs that step alone on an
existing node (the owner's, as `up` is: refused under an unattended caller). keel's `chrome_path()` takes the installed shell after a Mac's
Google Chrome and before a Chrome on PATH, and keel.sh's browser cases run it
on a node (with `--no-sandbox`, as keel passes on Linux: Ubuntu's AppArmor
refuses Chrome's own sandbox a user namespace). With no Chrome on the host there is no
relay, and the suites skip their render cases as before. A node's agy turns get
no relay even with the shell in: on Linux the relay has no file wall, so
`renderrelay.broker_chrome()` stays None until the owner's config holds
`wharf-runs/linux-relay` reading `on` and `builder-host make` has copied it to
the builder (TODO.md [node-relay-wall] decides it).
`REGATTA_RENDER_CHROME` names the Chrome the broker runs, and
`REGATTA_RENDER_TIMEOUT` (300 s, longer than any caller's own bound, so a
caller's timeout decides) bounds one render. A loopback server inside
the turn is still refused: the relay serves files only.

`node-up` never puts `agy` on a node's own row (it takes it off, and a typed one
fails the verdict). On a Linux node with agy in its `.local/bin` it makes the agy
builder user through the node user's sudo, as `builder-user` makes a Mac's: a user
and group named `antigravity`, no other group, none shared with the node user, no
sudo, its home 0700 and the node user's closed to others, agy copied into its
`.local/bin` by the builder itself; its sign-in, in its own `.gemini`, is the
owner's, said `owed` until there. It then probes the wall as the builder: the node
user's home, `.gemini`, `.codex`, `.claude`, `.claude.json`, config dir and
`projects` each answer permission denied. Its step 9 then makes the builder's own
host row `<host>-agy` (agy-linux-host): it writes the node's
`wharf-runs/slot-share` (`/var/lib/regatta-slots`) and runs `builder-host make
antigravity` through the node user's sudo, with no `--cap`: an existing builder run-cap row stays, and a new one
takes the owner's `wharf-runs/run-cap` row for the builder's row, else the node's own (neither, or the node's own 0: none is seeded, and
the row is held until the table names one; a 0 on the builder's own row is seeded). `up` then delivers the agy builder's sign-ins (`account-tokens`) and judges
it: its walk row, its feature, its pre-flight; the node's 5-minute pass tests a held row again about hourly. Where the
node's `wharf-runs/builder-gh-as` names one, it shares that gh account with the builder (the
owner's word; without it gh and the clone stay owed). `builder-host`'s Linux road
reads the user step 8 made (never makes it), gives the builder its config dir, its
own clone and the saved git identity described above (never the node
user's clone), agy's home and guards as the builder, its sweep as a timer in its
own user manager, which linger keeps running with nobody logged in, the shared cap's
folder and the node user's runs published there; and its agy feature only once its
own check passes there, the builder's sign-in included, taking it off when one does
not. node-up then names the row in the node's own `wharf-runs/features` exactly when
the builder's own line does. The registry's lists that leave the builder off Regatta (where
any do), the run-cap row and the fleet-ssh alias stay the owner's (owed). The harness road (`dispatch BRANCH
--harness agy`) meets the same wall on Linux as the vendor road (the adapter's
`builder_wall`, which `agybuild` and dispatch-queue's `agy_here` read too).

Open scopes without `berths` admit every fleet host: lighthouse's configured hosts, each host a
`wharf-runs/features` line names, and registered, non-retired nodes whose row on the locally cached
hosts ref was sampled within a day. Builders are eligible for every open scope's repo, under the open-repo rule
below (a repo no scope takes, the vault's, and one another tenant than the owner's may hold stay off them, so a
put with a vendor need there is refused rather than queued where no builder claims). A repo
without `hosts` inherits its scope's berths; `hosts: []` is GitHub-only. Every matching scope
narrows placement, so an open umbrella cannot hide a confidential scope. A confidential scope
without `berths` never inherits the fleet: its repos stay on the judging host (its node-local
queue) and clone only where their `hosts` name. A fleet row is taken when its name is a plain
host name; a row the sampler marks a builder counts for an open scope's repo alone, and this host goes last.

**The open-repo rule** (the owner, 2026-12-06: every open repo on every builder; builder-open-repos). A builder
host, a Mac's `<host>-gpt` / `<host>-agy` and a node's, made by `builder-host make` (node-up's step 9 on a
node, so `yard-node up` too), takes every repo of a scope not marked confidential: its `wharf-runs/queue-repos` lists
each and its projects folder clones each, as the builder through its gh. The set is the core's `open_scope_repos`
for the builder's host row (never a repo any confidential scope takes, an open umbrella's included; a repo's own
`hosts` and its scopes' `berths` narrow a builder as any host, `hosts: []` keeps a repo GitHub-only), less the
vault's repo (`lighthouse/vault`), less any repo a tenant other than the owner tenant may hold (yard-node's
tenancy rule, as a node's expansion reads it), and on a node less any repo the node user has no checkout of (its
clones are the rendering host's tenancy verdict). A registry or tenancy that does not read writes regatta alone.
`builder-host check` and `builder-host repos` (read only) FAIL on a builder missing an open repo from its list or its
clones, or holding a clone unfinished or without wharf's pre-push template, naming it, with exit 1 but its feature
kept; a list naming a confidential scope's repo or one the rule leaves out, or no list at all, is a failure that
holds the feature, as on main, and so is a checkout in the builder's projects folder that the rule no longer admits
(a scope turned confidential, the vault's repo, another tenant's): named, never deleted, as it may hold unpushed
work, so a node's `make` says it as owed (its feature check holds the builder) and a Mac's make FAILs and takes the
feature off, whatever its clone steps did, until a person moves it aside. An Antigravity builder's set is narrowed
further by the owner's routing confinement of its agy rows (the core's `antigravity_confinement`), as agybuild's start
gate would hold every build of a repo those rows are confined out of; berth leaves its row off such a repo. `repos` exits 3 where it reached no verdict (owed), never 0. `yard-node check` runs
`repos` as root in each running guest that holds a builder, from the node user's own checkout: the user is
yard-node's config, never the builder's receipt, and a tool path anyone but root or that user can write is not run. The rule needs root on a Mac (the builder's home and the owner's tenancy) and the guest's root on
a node, so neither health's daily pass nor the hourly sweep, which run as the owner, runs it: a drift shows at the
next `builder-host check`, `yard-node check` or `up`, never in the logbook by itself (TODO.md [builder-open-drift]).

`yard-node up` without `--node` makes a render-less shared guest's builders through its configured
`wharf-runs/node/agent-ssh` alias: node-up's builder steps 8 and 9 over the checkouts the guest holds. It clones
nothing into the node user's projects (each builder's make still clones the open repos the guest holds), since a node's tenancy names only the tenants of what it clones and so cannot vouch for a repo it lacks,
and it keeps the guest's tenancy and walk. A guest with a clone plan or scope (one rendered with `--node`)
refuses it: its builders reach the open repos through `yard-node up --node NAME` from the Mac holding its node
folder, whose clone plan carries that Mac's tenancy verdict. `--dry-run` prints the guest command without contacting it.

`yard-node up --node NAME` grows a non-builder node's clones to the open scopes' repos the owner tenant (the one
holding the configured vault) holds, and to the open scopes' repos no tenant holds (`CLONES_OPEN`: left in no
tenant on the node, open to every login of its walk as here; a Codex login a tenant confines stays off the node's
fence while they ride or stand), beside its own scope and carry list as the render clones them
(sparse paths kept, `hosts: []` left out); each added repo meets its explicit host and berth lists.
The owner tenant reaches the node in the one tenancy handover (scope-anywhere's `tenants_payload`: each
tenant holding a clone, under an opaque name, on stdin), trimmed to that expanded set,
so employer seats stay outside those repos there as here; the plan rides beside it on stdin, and
node-up writes it only once the handed tenancy holds every clone it adds bar those `CLONES_OPEN` names, which it
records (`clones.open`) and refuses to leave untenanted once the host gives them a tenant; a key a tenant later
takes stays bound to it on the node (`CLONES_KEPT`) while its checkout stands past the expansion's fences (never
cloned anew), and stays recorded in `clones.open` while the plan holds it; one the plan no longer takes and no tenant
may keep (`CLONES_CLOSED`: a confidential scope, a host policy, no tenant) is bound on the node with no login, off the
clones file and still recorded while it stands, until the owner moves it aside. The initial boot keeps its
rendered scope and carry list; builders keep their existing clone set. Unread or linked tenancy, a
tenant of the node's own or walk-level tenants stop the expansion alone (a FAIL line naming what
needs reconciliation; the rest of `up` still runs). `add --like` never copies queue-repos, and `up`
writes that fence only when the node folder explicitly supplies it. Existing node fences stay in
place until deliberately removed.

A scope node walks its scope's `login` and the labels its node folder's `logins` key names beside it (the owner,
2026-12-06); a label that is another confidential scope's login refuses the render. Such an extra login serves the
node's open repos alone (its carry, and while one walks the expansion below): `up` sends it only where the tenancy it hands over holds every repo of the scope by
tenants that do not name it (`scope_extras`), else holds it off `--fence`, `--label` and `--mapped` with an owed line,
and asks node-up (`FENCE_HOLD_UNBOUND`) to keep it off its fence where that handover does not stand on the node.
While one walks, `up` grows the node's clones as a shared node's (above: the owner tenant's open-scope repos and the
untenanted ones), the scope's repos bound to the scope's login in the handover and the owner tenant's to that tenant's
logins of the node; no other confidential scope's repo is added, nor one of its own scope that its render's set
lacks (an absolute entry, a glob over an unlisted key). Where the open repos' Codex hold would take the scope's own
login off its fence (a Codex login a tenant here confines), the node does not expand. A scope node with no `logins` key
walks its scope's login alone and keeps its scope and carry list, as before, and so does one none of whose extra logins
walks. The way back is not built: once expanded, an `up` that sends the render's set again is refused by node-up's
shrink guard while the expanded checkouts stand (as for a shared node that loses its owner tenancy), and the node keeps
its tenancy until they are moved aside there; meanwhile a login a tenant here confines as Codex, the scope's own
included, stays off its fence, `up` still reading the node's `clones.open` with no `logins` key. Where that read
fails, the scope's own login keeps its fence (held by node-up where the handover does not stand) unless this Mac's
tenants file is there but does not read, which holds it, failing closed.

The agy builder's fence reads the node owner's Antigravity verdict (dispatch-rc's
`_publish_antigravity`), which needs an Antigravity row in the node's own walk, while
the agy sign-in is the builder's, so no signed-in row carries one (node-agy-walk,
2026-11-20). `yard-node up` hands node-up each Antigravity row's confinement from the
Mac's tenants file (`--agy-route LABEL=KEY,…`: a routing login's `confined` entries), and on a node
with an agy builder node-up writes the overlay's row, for a label of the node's login
fence, at agy's native home (`.gemini` in the node user's home, made empty and closed
where it is missing), with that confinement in the node's `lighthouse/tenants.json`: inside the handed owner
tenant for a route it alone confines, else as the entry `agy-routing`. It fails closed: there an Antigravity row no route
confines is dropped, as is every confined one when the tenants file cannot hold the entry whole
(a link, an unreadable file, a tenant of the node's own, or walk-level `tenants`), and
with no route the builder's fence is said `owed`. With no route left, the entry is
taken out, and the file goes with it rather than staying as `{}`, which would end the
walk's own tenancy.

A full login of the owner tenant (its `logins` name the label, nothing confines it) needs no
entry (agy-owner-members, 2026-12-22): `yard-node up` names it with `--agy-member LABEL`, for a
shared node whose fence holds it, and node-up writes its row at the overlay's home for it where the
handed tenancy passes the core's `builder_tenancy_refusal`, the rule builder-host judges a
builder's sign-in by. Another tenant's repos stay off it as they stay off the owner's Claude logins
there: every clone on the node's list that another tenant holds is handed under that tenant, and a builder's queue takes
only repos the node has checked out. An `up` whose handover did not stand writes none, one it
refuses is said as `owed`, and the timer pass drops a row whose login the tenancy no longer
makes the owner tenant's, the overlay moved or not (while the node's clone of it is clean, on its
default branch). On a timer pass a rule that does not answer
keeps a standing row where the tenant naming its login carries the handed owner's name; an `up`
drops it and says so. A pass also keeps a row at the home it has where the overlay's home for it
does not read, and either road where another login's row holds that home (signed in, parked,
re-locked, or a full login standing there). A confined login standing at a full
one's home moves to a home of its own, its sign-in `owed` there, unless the node user is signed in
at that home, which is never vacated: a full login with no row yet then gets none, said as `owed`. A
row re-locked by hand on the node (`enabled: false`) is that lock, so no `up` and no pass drops it
over a home, nor while the overlay lacks or parks the login: a full login's holds its home against a newcomer (a confined one moves, still disabled), but beside an
enabled row standing there both stay, the re-locked one disabled. The one road past it is a hand's typed `--label` at that home on a
node with no agy builder, which replaces the row there. A lock lifted by hand while both share the home
gives each login a home of its own, its `repos.deny` with it, unless the overlay names that one home for
two full logins: one keeps it, the other gets no row, said as `FAIL` or `owed`. A full login's row that
holds the node's own narrowing (`repos.deny`, `tenant`, `routed`) is never dropped by a run that gives it
no row: it is switched off (`enabled: false`, `parked_by: node-up`) and comes back with its narrowing when
one does, an `up` alone where an `up`'s own handover did not stand or an `up` named the login no more (delete that `parked_by` to keep it off for good). A
builder-role node is handed no owner tenant, so it takes confined logins alone.

A Linux node with Codex in its `.local/bin` gets a `codex` builder beside it, by
the same two steps (linux-builder-host): step 8 makes the user and installs Codex
by npm as the builder, at the node user's release, into its own `.local` (npm's
bin is a link into that package), then loads its own AppArmor profile
`yard-codex-codex` granting userns wherever `/etc/apparmor.d` is (the payload's
`yard-codex-userns` asks for `apparmor_parser`, which the load needs too), never on the rule's sysctl (the payload's names the node
user's binary alone; step 8 writes and loads `yard-agy-antigravity` for the agy
builder the same way, and `yard-node check` fails a running guest whose agy or
Codex builder lacks its loaded profile); its sign-in is its own `codex login
--device-auth`, the owner's, once, never a copy of the node user's `auth.json`.
Step 9 makes the row `<host>-gpt` through `builder-host make codex`, whose
feature `codex` waits for `codex login status` and the vendor road's pre-flight to
pass as the builder (a refused pre-flight fails make, so `up` reads it). The vendor
road's Codex pre-flight meets the same wall on Linux, so a node's own row never
carries codex there; the Codex harness road does not yet (TODO.md
[agy-linux-host]). `builder-host probe codex` as root re-runs itself as the
builder: the vendor road's own pre-flight and one write under Codex's sandbox.

The default `wharf-runs/builder-odds` is `1:1:0:1:1:1:1:1:1:1:1` in coin order:
Opus High, Sonnet High, Argon High (0), GPT big, GPT mid, Carbon High, Neon High, Hydrogen High,
Hydrogen xhigh, Opus xhigh, Neon xhigh. Neon xhigh is appended as coin 10, running
`gemini-4-neon-xhigh` at `xhigh` through agy. Earlier positional values and named values omitting it
give it 0; every existing coin keeps its arm. Its base weight 1 also lets unsized briefs draw it.

At the default base odds, a worker brief draws Opus 1, Sonnet 2, GPT big 1, GPT mid 2,
Neon High 1, Hydrogen High 1 and Hydrogen xhigh 1. An sr-worker brief draws Opus 3,
Opus xhigh 1, GPT big 1, GPT mid 1, Carbon 1, Neon High 2 and Neon xhigh 1, never Hydrogen.
These are the owner's 2026-12-05 size defaults: "sr worker should be neon high / neon xhigh,
and worker brief should be hydrogen high / hydrogen xhigh / neon high".
The live limits `wharf-runs/builder-odds-worker` and `wharf-runs/builder-odds-sr-worker` replace
these size weights, multiplied by `builder-odds`; omitted and zero weights never draw.
A `principal-worker` brief draws its own 1:1 class (`wharf-runs/builder-odds-principal-worker`:
`opus-xhigh=1,neon-xhigh=1`, read alone rather than multiplied into `builder-odds` or vendor steering,
falling back to Opus `xhigh` with no fresh Antigravity host even without `draw-override`);
`principal-architect` keeps its Fable `xhigh` Claude route, and Codex stays
refused for every principal tier. Codex entries need `codex` on a fresh builder host;
Argon, Carbon, Neon or Hydrogen entries at either level need `agy`.

`dispatch --queue` says how long such an arm has waited: `on <arm> N min without a start`, and how long its breakers
have been open (queue-root-cause S35). The dispatch host's sweep stamps both on the entry at its own time:
`arm_busy_since` at the first sweep that finds the build free to start, `arm_shut_since` at the first that finds the
arm's breaker open or at its canary for the whole fleet or on every host the config lets take the build. A sweep that
finds a hold (a retry time, `--after`, the open-PR limit) clears both; a hold that starts and ends between two sweeps
clears neither. A breaker that closes, or a claim, clears the second alone, so a hand-back that sets no retry time (a
spent plan's) or a start lost to the lock keeps the first. A host with room changes neither. Only the coin's own draw
is timed: never a typed `--harness`, need or host, the owner's own redraw (a word whose last field is 1), or a step
whose arm ran.

Past a bound the same sweep draws the build again (queue-root-cause S36, the owner's D3-B): `wharf-runs/redraw-shut`
(1800 s) with the breakers open, `wharf-runs/redraw-busy` (7200 s) without a start, both live limits, each wait counted
no earlier than the last re-draw or the end of the branch's run elsewhere. The new arm is drawn by the odds of the
build's brief among the other agents that have room: some host's row says it would start a newcomer there now, and no
build was drawn into that arm in the last two sweeps and is still queued. While a host of the build's own arm says it
would start it, the draw stands until twice `redraw-busy` (4 h). A pass moves one build at most, the first in the
claim's order that a draw can move, and none beside another re-draw. With no arm with room, or odds, a brief or a
hosts ref that do not read, the draw stands. A move is one line of the moves log, its arms and its cause in `drawn`.

`dispatch-queue rotation redraws [--json] [--cached]` counts those moves over the moves log's 14 days, by cause
(`breakers`, `busy`) and by arms (`gpt-big to opus-high`); it exits 4 where the log does not read (queue-root-cause S37).
plumb's `trim report` prints the count under its Scorecard, since such a build's arm is no longer a random draw. The
other re-draws carry no `drawn` and are not counted: an owed or stranded one, the draw-override's and the owner's own
`redraw`.

A bug fix (a branch autofinish's `fix_branch` calls one: topic begins `bl-bug-`, the rule the fix's size
cap holds it by) draws by `wharf-runs/builder-odds-fix` alone where that live limit is set, in place of
`builder-odds` and of its size's key, neither multiplied in: with `builder-odds` at Opus only and
`builder-odds-fix` at `gpt-big=1,neon-high=1`, fixes draw GPT big and Neon High while every other build
draws Opus. Unset (`none`, the default) or unreadable, a fix draws as every build does. The draw, the
check where the run fires (`arm --repo` and `keeps`, given the branch), `dispatch-queue redraw` and the
sweep's owed re-draw, and helm's backlog starter all judge a fix's word by the same weights, and
`buildercoin.py odds --fix` prints the value in force. Principal tiers, a typed model, effort or
harness, a fenced or confidential repo and the rotation's end date keep their rules (a confidential
fix draws the Claude arms this limit weighs; where it weighs none, today's builder runs with no row). Each
`builder-rotation.jsonl` row says `fix` (true, false, or null where that rule does not load) and
`issue`, the fix's issue number, so fixes can be compared by model.

`yard-node up` tests Codex's sandbox under the vendor adapter's own `fence_profile`,
including its filesystem table and scratch environment, before offering the `codex` feature.
It also requires spacesheep's CLI and a signed-in handle on shared nodes. Install a missing
CLI with npm into a prefix the node user owns (its `.local`); node-up installs a CLI only where the node's role
wants it (`spacesheep@1.36.2`, agy, `uv` 0.13.7; below). When unsigned,
up starts `spacesheep login` detached on the node and prints its device approval link.
Approve it on any device within 5 minutes (a flow older than that is ended and started anew), then run up again for a clean verdict.
`--dry-run` describes the login without starting it. A node rendered for a confidential
scope gets no spacesheep check or login; a node whose scope cannot be told (no registry,
a dangling marker, a node rendered before the scope key) FAILs `not judged`, saying why,
and gets no check or login either. Vendor-only nodes (a nonempty login fence naming
exclusively known vendor accounts) report no sessions: their spacesheep verdict is `--`
and they start no login, even when the CLI is missing. A node with `wharf-runs/only` (a builder) is
the same, whatever its fence (builder provisioning S2, amending node-sheep-signin): its sink is the
carried sessions key in its config dir's `regatta/.env`, which the verdict names `ok` or `owed`.

Role profiles (builder provisioning S2): `node/profiles/<role>/` declares each role once — what it
wants, signs in, writes, takes as root, checks and joins — in a closed vocabulary its README lists.
`yard-node add --node NAME --role ROLE [--like OTHER] [--with addon-ci-runner]` writes the profile's
`role`, `only`, `wants`, `config`, `ephemeral`, `clones`, `volumes`, `acl`, `overlay` and `logins` (by
provider, this host's walk row) first, refusing a
folder value that differs, a `held` role, a Mac's and a builder `--like` a scope node; `--like` fills
the rest, and `--with` writes the CI add-on's `runner`. `node/profiles/shakedown/` (test-env S1) marks an
ephemeral Incus trial guest off the tailnet (`ephemeral` `yes`, bare-origin `clones`, empty `signins`
volume at `/mnt/signins`, `shakedown-out` R18 network ACL, no `registry` phase, no `spacesheep`). The render writes `only` into the guest at
first boot beside the login fence. `up` pushes the fence where the node's file differs, hands node-up
the role's `wants` (spacesheep at its pin by npm, agy by its own installer, uv and uvx at their pin by Astral's
standalone installer, so a finish node runs a `uvx pytest -q` check; into the node user's `.local`; each read
by `--version` in the verdict) and `orca off`, reads Codex's AppArmor profile as the node user and runs
`sudo -n /usr/local/sbin/yard-codex-userns` only where it is stale, and names the node's `queue-repo`
pause when the verdict of a host the registry lists is red.

A node rendered from this change heals sessionpipe's control folders in its clone unit, after each
clone and on later starts (the unit is written once, at first boot, so an older node heals through
`up` alone); `up` does the same after `sheep gate`. Eligible repos follow the session privacy gate, including a
confidential scope's valid `publish: all`. A name or service needing repair does not stop eligible
folders being added; a listed private folder or unread policy does. An unpaired node prints `owed`
with the exact `sessionpipe control pair` command, eligible folders, auto mode and the sessions'
machine name (config.json's `machine`, else keel/machines' row for the guest host), the name the
misnamed check compares with. Pairing stays in the owner's terminal. A paired name differing from the sessions' machine
fails the verdict and names `sheep gate` and `sheep control` as the repair.

`sudo builder-user codex --gh-as LOGIN` creates the vendor user and the same
home ACL wall as the other builder user. It uses the readable Homebrew CLI
and shares the sudo user's ChatGPT plan login (`--cli-from USER` selects a
trusted source), as gh access is shared. Login contents are never printed.
The runtime needs `wharf-runs/only` naming `codex`, the scope registry and a
signed-in CLI whose model catalog lists the requested model/effort; the pre-flight
refreshes the saved catalog once when it is missing, unreadable or lacks the model
or effort.
The builder's hooks must hold the generated Regatta PreToolUse handler
(`vendor-hooks apply`), optionally with the exact reporting entries `sheep gate`
writes. The launcher derives these from keel's writer, its installed gate path
and Claude Code's installed sessionpipe seed before trusting them headlessly.
Other hooks, wrappers, arguments and event entries are refused, and so is an
ungated sessionpipe `notify` in Codex's config.toml, judged by keel's own reader:
`sheep gate` refuses over one but leaves it in place.
Reviews grant the worktree read access, keeping the run fence.
An agy turn is never sent an `--effort` above the level its model's name fixes (`gemini-4-argon-high` runs
`high` when review-gate plans `xhigh`; agy 1.5.5 refuses the pair), and each review round keeps every turn's
effort as planned and as run (`xhigh planned, high run`: the round's `efforts.txt` and `merged.md`, the run
record's `review_efforts` and `effort_run`, the round's note where one ran lower); Codex runs what it is asked, up to `wharf-runs/codex-effort-max`
(`xhigh` by default, a live limit): an ask above it runs at the ceiling, said on stderr.
Host installation and real-user probes remain the owner's steps; the
builder-host installer includes S9's hardening.
`builder-host make` without `--cap` keeps the builder's existing run-cap row; an explicit `--cap` sets it.
A row above the owner's published cap passes check: dispatch enforces the lower cap. A row of 0 is a pause and passes;
`make` never copies the machine's own 0, which pauses the builder as it is published. Invalid rows fail;
check names a live-limit repair using the effective cap, or a Mac's explicit `make --cap` for a base row.
Matching owner and builder rows stay valid when the owner's shared cap drops.
`yard-node up` also keeps a node-owned Antigravity walk row outside the render's fence on an explicitly shared node
while its directory exists. Other rows still meet the fence. Its `logins` reports the native `.gemini` home and separate
`.regatta-logins/<label>/.gemini` homes once their sign-in files exist. Repeated setup preserves
each routed label and its exact confinement, allocating a separate home when the native one is occupied.
`builder-host make` installs PyYAML into the builder's user base for each
python3 its check runs (a turn reads it through `PYTHONUSERBASE`, which
agybuild carries in, its HOME being a scratch box) (the sweep's PATH's first, and `/usr/bin/python3`; a
PEP 668 Python takes `--break-system-packages`, still `--user`), and holds the
sweep when it cannot; `check` reads PyYAML and takes one headless-Chrome
screenshot as the builder (no Chrome: owed).
Builder row names come from the core's `BUILDER_ROWS`: `<host>-gpt` for Codex, `<host>-agy` for Antigravity,
and `<host>-cc` reserved for a Claude Code builder. Readers accept the old `-codex` and `-antigravity` suffixes.
Without `--host`, make keeps the builder's own `wharf-runs/host`; a new builder gets the short suffix. Node-up
keeps that existing binding too. Only an explicit `make --host NEW` renames a row: it prints old → new and owed
lines for old entries in the owner's run-cap, features, fleet-ssh and registry lists, plus `dispatch-queue retire OLD`.
The owner performs those moves and retirement after updating the fleet's tables.

`sudo builder-host make codex` (`check codex`, `probe codex`) wires `<host>-gpt` (`codex` feature and `only`), the builder's `.codex` hooks and `AGENTS.md` (written again after any sweep pass that moves its clone; another `CODEX_HOME` is refused), its own sweep LaunchDaemon, and the Mac's shared slot folder, checking `codex login status` as the builder with no model call. Both vendors' make also installs the builder's session reporting: sessionpipe (on the shared PATH, `/opt/homebrew/bin` or `/usr/local/bin`) with `--backfill 0 --claude-code` as the builder, then keel's `sheep gate`, which writes the CLI's gated reporting entries beside regatta's; the sessions-only key comes on stdin with `--sessions-key-stdin` (owed until then), and `check` fails a home whose CLI file lacks those entries or holds an ungated or extra one, or which lacks `regatta/guarded` or its registry (`wharf/repos.json`), and either refuses the reporting at make. `check` also reads lighthouse's `vendor-hooks sessions` as the builder: a hooks file keel's sheep reads never hooked fails it (docs/vendor-hooks-gated-2026-11-07.md).

Existing builders on Mac and Linux require an upgrade for checkout alarms. After the new code reaches
the primary checkout, rerun `builder-host make VENDOR` there as root for every existing builder, preserving
its `--owner`, `--host`, `--cap` and, where used, `--gh-as` settings. Then run
`builder-host check VENDOR --owner USER --host HOST` and require exit 0 with no FAIL. `make` copies the
owner's `helm/logbook-repo` and `helm/mention` and replaces the installed sweep command with the shared
health pass. A clone's fast-forward and the routine registry refresh do not install those keys or replace
that command. Rollout is incomplete until every existing builder has completed make and passed check;
missing owner alarm configuration or any failed check remains an outstanding upgrade.

`check WORKTREE --builder` keeps module suites and TODO lint, leaving
`claude plugin validate` and the private publish gate to the landing. It takes
the PR's CI first, as the default road does (check-ci-every-repo, 2026-11-11),
so a Codex or Argon round runs no CI-capable suite on a Mac: the PR is held
(`hold`) before it is readied, and a landing-only command CI does not cover is a
`SKIP` line, neither run nor UNRUN; a contract command CI's line does not carry
verbatim (regatta's TODO lint, which CI runs without `--base`) is UNRUN, exit 3,
for /finish. Once CI is the branch's road (its PR workflow, gh, a claude/* branch,
a GitHub origin and main's required checks read), a builder's check never runs the
local line: a CI with no verdict (the `--ci-wait` window, gh refusing four reads in
a row, no PR, the helper killed by a signal) or a local input past
`CHECK_CI_LOCAL_BOUND` (1800 s) ends the summary `PENDING CI — <why>` and exits 75,
and the run ends `pending`, which the queue requeues for a later look at CI and
then parks on its `ci` wake (builder-ci-only, 2026-11-28; vendor-pending-retry).
When origin still holds the checked commit, the pending run records it as
`checked_tip`. The queue carries the original brief and builder reply across
waits, plus the preparation's recovery bundle if origin refused the intent ref.
Dispatch checks owner holds against current main and can restore the brief in a
fresh clone. To read CI on the same commit, run-vendor takes back only that
launch's unpublished brief restores. A follow-up brief waits for its own step.
Green goes to review, red to the usual fix round. A changed branch or a PR
conflict takes the usual start merge and builder turn. A usage limit after a
committed turn, before its check or inside its first review, keeps the same
record and resumes there; a red check, a review that came back, a merge run, a
new note or answer, an open snapshot or an intent origin refused takes the
builder turn.
A CI run cancelled whole, one whose runner vanished with no rerun left, or one
that never started owes no verdict: that end pushes the restored brief, and the
new head asks CI again.

A refusal that clears by itself (a rate limit, an HTTP 5xx, the network) is waited
out within the window, a rate limit at 60, 120, then 300 s, and counts as none of
the four; so is a sign-in refused after a read of the same check was answered, for
15 minutes at most and never one that names a missing permission (ci-wait-auth-blip,
2026-12-24); the wait reads the checks about every two minutes, every thirty seconds with few
jobs left and every fifteen in the window's last tenth (ci-wait-asks-less, 2026-12-29), the PR about
every five minutes and before a verdict, and the checks up to five minutes apart while a reply says
under a tenth of GitHub's allowance is left (ci-wait-calls, 2026-12-26). run-vendor bounds the check's `--ci-wait` by what is
left of the build's time cap, and a cap that ends inside the check ends the build
`pending` with its work kept, never `failed`. Each input's watcher enforces its bound while CI waits; if no watcher
thread can start, the input is bounded before the CI wait. Timeout and signal
cleanup kills the input's process group, including children that ignore TERM
after their parent exits. A repo with no CI road for the checkout
(a confidential scope, no CI line) runs its line, with no headroom gate
for a builder, and on that road the omitted commands are reported as skipped and
never remembered as passed.
A red check's fix turn gets each failing command's line, its log's matched failure lines with two lines of context on
either side (from `ci-<n>.failures` for CI logs, falling back to the tail when absent or invalid, and `check_ci.py`'s
matcher for `NN-*.log` and `local-NN-*.log`), and its tail (60 lines for CI, 30 for local logs), with `…` marking gaps.
The 12,000-character check-block limit shares space across failing logs, prioritizes explicit failures over loose matches
ahead of context and tails (explicit failures' context first, and the last logs' first, as a cancelled job's row comes
before a failed one's), and counts omitted failure lines. On overflow a log may carry only a short label such as
`[ci-01]`, and an unmatched log or a command with no log shows only where room is left. A
conflict merging main, or a head moved under the wait, holds the run instead. A launcher
records its own PID across review gaps, a separate turn PID, the thread,
provider tokens and the final outcome. Pre-flight failure returns a claimed
entry to the fleet as its Claude fallback, keeping its hard pin. If the pinned
host cannot run Claude, the fallback stays queued there. A failure after a vendor starts
belongs to that vendor. Record readers and
the finish hand-over are S5.

## Image stages

`yard-node render agent|ci --stage bake|boot` selects blocks of the same role definition in `node/`.
Bake needs no machine config: packages and tools, plus `/etc/cloud/cloud.cfg.d/99-yard-first-boot.cfg`
with `ssh_deletekeys: false` and `manual_cache_clean: true`. Boot takes the usual `--node` keys and adds
names, public keys and machine setup; it installs no packages. Without `--stage`, the existing whole render stays.
Stage selection cannot be combined with `--meta-data` or `--post-install`. An absolute or home-relative reference
to the secrets folder is refused before interpolation, including a config file linked into that folder; no partial user-data is printed.

The CI bake keeps a generic `ci` login without keys or sudo, its subordinate ids and rootless Podman layers.
It builds ci-provider's pinned runner image through ci-provider's own rebuild script, with no runner registration,
unit or timer: an install then reuses every layer up to the repository's lockfiles and seed, which it builds itself,
and takes the baked image's tag off. The agent bake makes no login. `launch` and `check` do not know `ci` yet. Boot gives `ci` restricted public keys and configures the berth from `node/runner/`; `user`
names a separate admin login and `runner`, when present, must say `ci`. Later `ci-provider --runner install`
uses that login's cache and registers afresh. Agent tools are baked globally; the whole render keeps user installs.

`yard-node image bake ROLE --arch amd64|arm64` uses Packer 1.13 or newer, whose IAP tunnel needs gcloud and
application default credentials on the controller. An arm64 hyperdisk rejection automatically switches to a gcloud
bake, which also needs guest-attribute read access. `YARD_NODE_BAKE_WAIT` bounds the build (2400 s, and again for the
fallback) and `YARD_NODE_BAKE_CLEANUP_WAIT` Packer's own cleanup after a stop, a timeout or a hangup (300 s). The fallback uses the same bake render and cleanup/R1 scan, with no SSH login or
service account on the builder. It captures only a stopped VM whose guest attribute confirms
cleanup, into the same candidate family, then removes its marked VM and disk.

## Ephemeral cloud nodes

`yard-node launch --node NAME` and `drop --node NAME` also take `provider` `gcp`.
The controller needs `gcloud`, signed in to the environment's dedicated project; the instance
gets no service account or scopes. The same `render agent --node NAME` cloud-config boots an
Ubuntu 24.04 amd64 instance. Both write verbs refuse either unattended marker; `--dry-run`
validates the configuration without calling the provider or writing reach files.

Set these keys under `wharf-runs/nodes/<NAME>/`, beside `ephemeral` `yes`, `user`, `ssh-keys`
and optional `volumes` `signins`. Names start with a letter and have 2–40 characters.

| key | value |
| --- | --- |
| `gcp-project` | the environment's project ID; required on every provider call, never the CLI's default project |
| `gcp-zone` | its zone, for example `us-central1-a` |
| `gcp-machine` | the instance type, for example `e2-standard-4`; explicit so parallel builds can choose their memory; with `volumes`, a family that takes a `pd-standard` disk (E2, N2, N2D), not N4, C4 or C3 |
| `gcp-boot` | boot disk size, for example `40GB` |
| `gcp-controller` | the controller's public IPv4 `/32`, the sole inbound SSH source |
| `gcp-identity` | the controller's SSH private-key path, matching a public `ssh-keys` entry; written only into the controller's reach; it, or its `.pub` for an agent-held key, must be readable or launch refuses |

Each launch makes `<name>-trial`, a custom VPC with one IPv4 subnet and no peering or VPN.
Its firewall allows only the controller's SSH in, and denies private, tailnet, link-local and
controller destinations out. GCE's metadata service remains available to cloud-init; it has no
attached service account to issue credentials. Project SSH keys are blocked and OS Login disabled.
`tailscale` and `nfs` values refuse launch. Credentials for provisioning stay on the controller.

`YARD_NODE_SSH_CONFIG` and its per-node `known_hosts` remain the reach, both mode 0600;
`up --node` uses the same `ssh -F` road. After the first boot, launch reads the guest's host keys through the provider
(guest attributes, `hostkeys/`), writes them there and sets `StrictHostKeyChecking yes`; a guest that published none is
refused and undone. Launch waits for SSH and clean cloud-init completion.
Drop verifies provider ownership descriptions and the instance's ephemeral label, waits out a
related pending provider operation (`YARD_NODE_CREATE_WAIT`, 300 seconds here, within the
launch/drop bound) and refuses if it still runs, and removes only that instance,
its two firewall rules, subnet and VPC. Before any delete it lists the instances on `<name>-trial`
in every zone and refuses while one stands there that it would not delete (one launched before
`gcp-zone` changed, or anyone else's), so a guest never loses its firewall rules. A listing gcloud
answered only in part, or with nothing at all, is refused; a drop that met no resource says
`nothing found … in <project>/<zone>`, so a `gcp-project` or `name` changed since the launch shows.
A failed launch attempts the same undo, checked against its own launch ID on the instance and
every network resource: it removes only that launch's resources and leaves the rest, and waits only
on its own creates that may still run (one cut before it answered, a timeout or a Ctrl-C, or refused
for anything but "already exists"),
never a rival's. Exit 6 says something of that launch may still stand and a drop is owed; exit 2 names what it left as another
launch's (or unmarked), which no drop is owed for, as on the Incus road.
Network descriptions are `regatta-ephemeral:<node>:launch:<id>`: rollback requires its exact ID,
while explicit drop accepts a launch of that node. A kept instance refuses launch with exit 5.
The launch/drop time bound is `YARD_NODE_LAUNCH_WAIT` (1800 seconds); each provider call is capped
at 180 seconds. Retry drop after an unanswered provider operation finishes.

With `volumes` `signins`, `<name>-signins` is a separate 10 GB disk, attached with auto-delete off
and mounted at `/mnt/signins`; cloud-init formats only an unformatted disk. Drop and failed-boot
undo retain it. A rebuild reuses only a disk with this node's ownership description and no users;
launch refuses, making nothing, while the disk stands in a zone other than `gcp-zone`.
The owner retires retained disks separately when their sign-ins are no longer needed.
Give simultaneous hosts separate reach files: their per-node lifecycle locks serialize one node,
while editing a shared reach still has S1's whole-file race.

## Without GitHub

`check --verify` is the stand-in for CI before a merge without GitHub: it runs nothing and says
whether the whole check line passed for a commit's tree. A suite the branch deleted from both its line
and its tree is `DROPPED`, owed no pass; one only the branch's line names needs an attended `--full`.

The forge is the core's `forge()` (github-optional S4). On `git` (a plain remote) `dispatch` and `pickup`
work as on GitHub, through `git ls-remote` and fetches, with no pull request to read; on `none` (no remote)
`dispatch` runs every step on this host, pinned (`--on here` forced, a peer's name and `--after` refused),
pushes and fetches nothing, and makes the run's worktree from the local branch. `autofinish` judges the
same idle and reply rules there, its GitHub rule replaced (on `git` the branch pushed and origin's tip
ours; on `none` nothing remote), and the lander lands through `/finish`'s `pr merge` behind `check
--verify`; the yard never readies anything off GitHub, and a `none` repo's queued finish stays pinned here.
Not yet: pruning a landed `claude/*` branch from a plain remote, and sync's worktree tending on `none`.
