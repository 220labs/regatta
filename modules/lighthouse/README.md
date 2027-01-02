# lighthouse — upkeep of the machines

The module that keeps the Macs a Regatta install runs on in order: a daily health pass, Claude
Code settings declared in git and applied to every config dir, several logins on one Mac, files
published to shared drives, folder trust, tiled windows — and the guards that keep an agent away
from the secrets folders, the live settings file and the repos a login may not open.

| Piece | What it does |
| --- | --- |
| `bin/health` | `--ff-only`: every host's ten-minute primary-checkout pass, through the queue sweep; clean `main` only, stale git locks repaired (the object store's too, which stop git's own upkeep in silence), persistent failures alarmed through helm. The daily pass also runs wharf's tend, the privacy survey, the Orca serve agent's process and answer, free disk (fail under 50 GB, naming the three biggest folders; warn under 100), the kernel-leak watch (wired memory in the two `kalloc.1024` zones, warn at 2 GiB, alarm at 4), a Codex or agy hooks file sheep reads never hooked (`vendor-hooks sessions`), the override read (every open repo's refs, a logbook mention for an owner override no start site named: override-intent S1), Jev's answers in this host's `gate.jsonl` from a version its site never measured (`HEALTH_JEV_DRIFT=off` skips it), a gate site there with 20 or more failed calls in 24 hours and none answered (`HEALTH_GATE_ERRORS=off` skips it), the fleet queue's `depart` and `put` moves archived for the stalls bench (`HEALTH_STALLS_ARCHIVE=off` skips it), the overlay's check (else `regatta check`); a failure posted once to the bulletin. `health --check`: whether this host can file the override notice |
| `libexec/overlay` | The private overlay's installer, run as `regatta overlay <verb>`: the config dir's values and links (`--config`), the hooks and settings of every login dir (`--hooks`), the standing jobs on the hosts the registry's `roles` list (`--schedule`), a role's move to another host (`--role-home`), and `--check`, which only reads. Its tables are the overlay's; without one it refuses. Private until its own scrub. |
| `bin/claude-settings` | the declared settings (`check`, `apply`, `declare`): one declaration in git, applied to each config dir, drift reported |
| `bin/account` | several Claude Code (and Codex, Antigravity) logins on one Mac: the registry, `pick`, `limits`, `run`, `setup`, `check`; `pick` never takes a home not signed in, or signed in as another account than the logins file says (the login guard). A Claude row with `"token_secret"` runs on a 1-year `claude setup-token` token (`<dir>/.oauth-token`, mode 0600; inference-only: cannot serve Remote Control, Claude in Chrome or `--bound` work); while `.oauth-token` does not read yet, a dir that holds its own OAuth sign-in keeps serving on that sign-in (with the login guard enforced and `account check` flagging `.oauth-token` owed); the drain line lifts a login's week bars by the clock in its last hours behind `lighthouse/drain`, `on` by default since account-drain S7 (header, "The drain line") |
| `bin/account` `tokens`, `run-with` | the named non-login tokens (the registry's `tokens` list, `lib/tokenstore.py`): `account tokens` lists names, providers, scope and expiry, never a value; `account run-with NAME[:ENV]… -- CMD` execs a command with them in its environment, and a Python tool imports `lib/tokenstore.py` by path for `token_env([...])`; a missing or expired token is a refusal naming its key and `_secrets` file |
| `bin/account` `run-login`, `login-grant` | `account run-login LABEL -- /PROGRAM ARGS…` execs one program with that Claude login's token in `CLAUDE_CODE_OAUTH_TOKEN`, for a runner that starts Claude Code itself; refused unless this host's `lighthouse/login-grant` line names the login, the program's real path and a day not yet past, and each use is a row in the log dir's `login-run.jsonl`. The program gets a small environment made for it: of the caller's, its language, terminal and time zone alone; what stays open is in `bin/account`'s header ("A login's token for one program"). `account login-grant HOST` prints a host's line |
| `bin/account-tokens` | delivers `token_secret` logins using the core's `login_road.py` table: Claude setup-tokens and complete Antigravity JSON sign-ins, private files on this host, peer Macs, fenced nodes and vendor builders (a node's builder user, `<node>-agent-agy` in `wharf-runs/features` or `run-cap` or a vendor word in its folder's `wants`, `only` or `features`, through its node's ssh alias and `sudo -n -u <vendor> -H`, under the node's `logins` fence; `--check`, `--dry-run`, `--vault-check`: the vault and pre-ssh judges alone, `--label`, `--host`, `--local`; refuses unattended writes). Codex ChatGPT sign-ins stay per host because refresh rotates their bundle; no API-key fallback. Claude Orca profiles still resolve per host and retain their onboarding rules |
| `bin/orca-claude` | the Claude command Orca starts (its saved Command, set by the owner): a chat's or a terminal agent's session runs on the worktree's pin (`account pin WORKTREE LABEL`), else `account pick --repo <cwd> --cached`, with `CLAUDE_CONFIG_DIR` set and Orca's selection and every token cleared (`CLAUDE_CODE_OAUTH_TOKEN` loaded from `<dir>/.oauth-token` when active), through claude-host where `rc-hosts` allows it; Orca's own calls (its rate-limit probe, the `-p` helper, `--version`, a subcommand) pass through untouched; a refusal exits 3 and starts nothing (in a tenant's or scope's repo whose only Claude login is a delivered setup-token login, `--remote-control` and `--chrome` refuse in one plain line naming that login's inference-only limit, without listing logins routed off the repo); one JSON receipt per call in the home's `Library/Logs/claude-weekly/orca-claude.log` (session id, pid, the dir set; never a token) |
| `bin/vscode-claude` | the Claude Code panel's process wrapper in a token login's VS Code profile (`account vscode` sets it): the bundled claude started with the login's token from `<dir>/.oauth-token` (`account env --panel`), every inherited credential cleared; a token owed stops the panel with the deliver line, and a dir no row names starts it on the dir's own sign-in |
| `shell/cc.zsh` | `cc <label> [claude args]`: start Claude Code on a chosen login |
| `bin/publish` | copy a file from a project to a shared drive (and a NAS), queued when a destination is away; a confidential scope's repo goes to Drive only once `drive-limits` verified its folder, never to the NAS |
| `bin/drive-limits` | each confidential scope's repo's folder in the data share on Drive limited to the drive's Managers (Drive's Limit access), read back and recorded per macOS user for publish's gate; a missing folder is made only by the repo's first `publish --data`: its login is gcloud's (`gcloud auth login --enable-gdrive-access`, once per user), or one `login --client FILE` keeps in the Keychain; verbs: `apply`, `check [--live]`, `ensure` (wharf's sync.py starts it at each session start), `note` (what the last `ensure` could not verify, rendering saved established repo names without core or policy access and counting unverified folders) |
| `bin/mac-setup` | a fresh Mac's user account up to the owner's installer: the command-line tools, Homebrew and one Brewfile (`brew bundle`: formulae, casks, npm and uv globals, VS Code extensions), Claude Code's native build and the plugins a list names (`--claude-plugins`: marketplaces added, plugins installed once), a new ssh key per identity the ssh config names, gh signed in as git's credential helper, the first checkouts; `ok/made/owed/FAIL` per step, `--check` writes nothing; `authorize` (run on the Mac being replaced) appends the new Mac's public keys to each ssh host's authorized_keys, a dry run until `--apply` |
| `bin/trust-projects` | accept Claude Code's folder-trust dialog for every repo under the projects folder |
| `bin/tiling` | yabai's window layout, applied at every yabai start |
| `bin/ops` | the operations desk's own verbs: `usage` reads CI minutes and credits per budgeted account with the owner's token, in the desk's job only; `pick` runs wharf's `ci-provider --pick` over the repos (lighthouse-ops S1); `sample` appends the desk's metrics row to the log dir's `ops.jsonl` — queue, run slots, load, memory, budgets, the token's standing (`token.plan`, `token.project`), token weeks (each reading's age, Orca's agents as report rows; a login here read over 30 minutes before is read again after the row by `account`'s probe, at most once a half hour, no tokens), cost — every 15 minutes on the ops host (`install.sh --schedule`), and `status` prints the last row, which helm's board shows as its ops row (S2); `ingest` appends every fleet repo's new issues and comments (plus each non-confidential repo's `.helloworld/remote` public twin, read-only, polled oldest-reconciled first so a repo the deadline cuts waits about a day at most, never weeks; a twin whose remote one pass cannot read keeps its cursor a day), and the configured Projects' items, to the log dir's `intake.jsonl` — a row an event, metadata and the body's hash, never a body, and none for helm's records (an issue labelled `ship`, `step`, `job` or `jobs-day` that holds the writer's marker, and its comments) — every 10 minutes on the ops host, a confidential scope's repos only on its own yard, their rows and state in `.git/ops-desk` of one of the scope's checkouts there and never in the log dir (`lib/ops_scopes.py`), which `classify`, `intake` and `digest` leave out, and nothing on a torn registry, and `intake` lists the open issues, a card each on helm's board (S4), while `intake --check [--json]` checks per-repo reconcile age and flags stale or unread (`since: None`, a repo the last pass read and found empty excepted) repos; `classify`, in the same job, takes each new open issue through four gate rows (`lighthouse.*`), the ladder and every cap of `lighthouse/ops.json` into the log dir's `ops-verdicts.jsonl`, and, since the issue loop's S7, a rung-1 bug (filed by the machine account or the owner, its filer's head saying `Auto: yes`, Size xs or s, `Reversible: yes`) judged so on two passes a day apart is takeable, labelled `ops:takeable` once `ops arm` armed the desk; `land`, after it in the same job (`lib/ops_land.py`), follows each labelled bug: its fix's pull request found by topic, labelled `ops:auto` and linked, its run's cost written back, the bug closed on proof (merged, on main, every part of a scheduled run green at a commit holding it), reopened on a red run over its merge, `ops:failed` on a failed attempt; it also follows each logbook bug a merged pull request of the machine account or the owner names on a `Covers:` line, whoever started that run, and closes it on the same proof (issue-loop S27: a cursor a repo; a bug on another road keeps it); `bound`, after sweep and at most once an hour (`lib/ops_bound.py`, backlog-flow S3), holds each repo's live takeable bugs to those the fixer closed in `lighthouse/bug-bound-days` (at least `lighthouse/bug-bound-floor`): over it the ones seen longest ago get `latent`, which no pass classifies or lays, an unseen latent bug and an unseen held one of importance 1 to 3 are closed as not planned with the label `expired`, a `recurring` bug whose key S13's table shows quiet for seven days since the arming is closed the same way with the label `pruned` (`lib/ops_prune.py`, previewed before arming with that wait noted), and so is any other bug whose `Where:` file or symbol one commit of main removed for good, or whose exact key a later main commit names, once the model row `lighthouse.prune` has judged from that commit that the defect is gone (at most 20 judgments a day; never by a commit of the branch that reported it, nor while that branch may still bring the file or symbol back; the pass goes on where the last one stopped), and `fixed` goes on a completed close once a merged pull request names it or is linked in its closing comment; dry until `ops bound --arm`, and `ops bound` prints the counts and the moves on the ops host; `sweep`, after land and at most once an hour (`lib/ops_sweep.py`, issue-loop S30), closes an open `stall` issue of the logbook once every writer's newest subject line on it is covered by a fresh reading (its queue job reads `done`, its branch's one pull request ended holding its commit, or its breaker reads `closed`), at most `lighthouse/sweep-max` a pass, and keeps every other; a note that comes in as it closes reopens the issue, and one that mentions the owner waits out helm's quiet hours (`ops sweep --dry-run` prints each verdict anywhere); `judge`, an hourly job of its own (`lib/ops_judge.py`), has a vendor read each open bug whose `Where:` file changed on main since it was filed, once, beside those changes (council's Codex arm, else its Antigravity one; at most `lighthouse/judge-max` a week, once armed): when `wharf-runs/queue-repo` is configured it runs the leased exchange on `refs/regatta/judge` (the desk offers and settles, never calling a local vendor; a scheduled Mac running `ops judge --read` via `install.sh --schedule-judge-read` reads behind macOS's seatbelt and writes no logbook or local judge state; see [below](#the-judge-exchange)); standalone where never configured. A `fixed` that cites a listed commit is handed to `land`, which closes it on the same proof, `gone` closes as not planned only when main held a symbol the bug names as it was filed and still at the last word on it and no file under `modules/` holds any it names now, and anything else keeps the bug (`judge --dry-run` lists the bugs due anywhere; `judge --limit` prints the cap; `judge --reset` is attended desk recovery while off); `prs`, after land in the same job (`lib/ops_prs.py`, docs/pr-desk-2026-12-14.md), gives each open pull request `lighthouse/prs.json`'s queries find one read-only maintainer round (gate row `lighthouse.pr-triage`; the whole repository at its head and its whole diff, in council's read-only sandbox, `lib/ops_pr_read.py`: where the sandbox cannot start, the pass holds) when someone else's activity on it moved, and posts the round's reply as the machine account; a fix the round wants is seeded and dispatched (pickup seed, then dispatch, unpinned) when the author and the whole thread are trusted, or on the owner's go, an assignment of the machine account by one of ours (S11); it merges nothing; `issues`, next in that job (`lib/ops_issues.py`, the same doc's S13), answers issues and their comments from the rows `ingest` wrote: a session in the repo's own checkout for people the repo knows, a draft by a round with no tools for a stranger, posted after a check for leaks or held as a card for the owner (money, access, promises, giving someone work), as `prs.json`'s `issues` says per repo (`issues --dry-run` says what a pass would do); `arm` is the owner's word on the ops host, refused to an unattended caller; `digest` counts the logged week; after each sample the job files one logbook issue (label `budget`, through helm's `ask`, led by `helm/mention`) per account each time it crosses its week share or into its month reserve, closing it when the account is back under (the log dir's `ci-budget-alarms.json`), and picks `ops.json`'s `pick_repos` (ci-budgets, 2026-10-31); `overflow`, a minute job on the ops host, runs wharf's `ci-provider --overflow tick` over the same `pick_repos`, filing one logbook issue (label `bug`, no mention: a bug mentions nobody) per repo while a tick says GitHub dropped an overflow runner's registration (runner-overflow) |
| `bin/drain` | the account drain's recorder and report (account-drain S1): `record`, run by `ops sample` after each desk row on the ops host only, appends to the log dir's `drain.jsonl` a row per account (two registry rows signed in to one login share one), a reset row as each window's reset passes (a vendor's mid-week refresh told apart; fixed or rolling learnt from two passes), each host's live runs per login from the hosts rows and a hash of the budgets file's rows, so a hand edit of it is a row; `report [--json]` prints the design's four goals — week points unspent at each reset, hand moves a week (`regatta limit`'s history, the budgets file, the registry's walk), runs stopped on a usage limit, hours no open login could take a build — read-only, anywhere; `plan --json` also carries the backlog's room (S6): each account's slack, the week points its drain line leaves unspent at its recorded burn, and its sum per provider, never published |
| `bin/hosts` | the fleet's hosts for the Engine room page (docs/fleet-page-2026-11-01.md, S2): `sample` builds this host's row — load, memory and headroom's verdict, its limits and slots, its live runs with their login, its stale peer records (what `dispatch-rc settle --stale` ends), its feature names (S4 of docs/engine-room-2026-11-02.md) — fenced (a run in a confidential scope — or any run already in hand when only registry classification fails, keeping `fence.unreadable` true — is a row marked `confidential` with its independently known repo and/or topic, state and times, never its login or session, and a count when neither is known; an unread sample keeps `runs` null), and `--put` hands it to wharf-runs' `dispatch-queue hosts put` for `refs/regatta/hosts`, only when it changed; every claim starts it, and the queue's sweep after its claims with `--refresh`, which puts the row whatever it says. `hosts --json` merges every host's row with the fleet queue (the fleet store, a finish among it; a confidential or unclassified fleet entry by its independently known repo and/or topic, state, kind, priority and times alone, keeping local stores out; a pin's kind, a held pin's why in fixed words and the waiting session's first 8 since S4) and the logins: the page's state |
| `bin/reef` | each host reefs its own sails: the queue's sweep hands `hosts`' row to `reef apply`, which moves this host's `wharf-runs/run-cap`, one step a turn and at most one change per host every 19 min, judged on at least 3 samples taken since the last change, through `regatta limit set`: down while their median load per core is above `wharf-runs/load-max` (or free memory or swapping crosses headroom's line), up while their median and newest are under 0.6× of it, at most one sample over that and none over it, with free memory over twice headroom's line, while every run slot is busy. A limit set by hand is the owner's word: reef records it and holds a cooldown, and limit's guard refuses reef's step against one made from a session or another host for 24 h (one typed in a terminal on the host itself holds only that cooldown; a session, or a terminal on another host, that undoes a reef move within a day needs `--over`: issue [reef-limit-guard]). Within the owner's bounds, `lighthouse/reef` (`regatta limit set reef <host>:mode=on,run=1-3 --why '…'`; no line is advise, never a write; a `check=` range from before 2026-12-22 is passed over); a run cap of 0, the owner's pause, is never moved nor seeded from, and `reef plan` names the key that set it; `reef plan` says what it would do, `reef log` what it did, and `reef seed` writes a host's first line from its own cap (a new node's clone unit asks once; its first sweep seeds through `reef apply --seed`); `reef seed --rows`, on a node, gives each of its rows a line from the machine's cores, each builder's as that user, replacing only a line reef seeded and naming a line no row carries (node-up runs it once the builders stand). The line's `load=` word says whose load moves the cap: `own` (no word) the runs' share, `pool` the slot share's, `whole` the machine's, which an owner row, whose cap is the machine's total, needs where an ended run's shells load the node. The load is attributed: `hosts` splits each sample's CPU by process tree (this login's runs and checks, CI's runners, other logins, this login's other work, the system), and where 3 samples of the window carry the split the load rules read the runs' own share (load per core × their part of the CPU): a host over load-max by a load its runs did not make holds, its line naming what made it, and one whose runs' share is cold grows beside a CI's or a builder's load; memory and swapping are judged whole, and a window without the split judges the whole load. A second sail, `ci=<floor>-<ceiling>` in the same line (optional; reef-ci-runners, 2026-12-01), owns how many of this repo's CI runners a Linux runner host has started: judged on the host's whole load (CI's runners are the load it moves), one runner fewer while hot, one more while cold (while a unit is left to start), in a turn where the run cap takes no step (one change a turn), bar a shrink while CI's runners made more of the load than the runs (load_by), which a runner gives first (and where no runner comes free within fit's wait, the run step is made instead); a unit down past 7 days is swapped in for an idle one, the count kept (GitHub drops a runner unconnected for 14 days); read and moved through wharf's `ci-provider --runner fit --host <wharf/ci-runner-local>` (a stop only of a runner with no job; wharf's README, "Runner count by load"); a count read otherwise inside the range (a runner started by hand) holds one cooldown, as a hand-set limit does, and one over the ceiling (a host restarted with every unit enabled) is clamped at once |
| `bin/burst` | Regatta's non-GARM autoscaler for self-hosted GitHub Actions runners on GCE Spot VMs of mixed sizes (beside wharf-runs' GARM road; `lib/burst.py`, `lib/burst_nodes.py`, `lib/burst_live.py`). Tracks `need` (busy suite runners + suite jobs queued >= `age_s`) and `want`, the drain floor (mean `need` over `window_min`, never under the need now, plus `head_pct` less online off-GCP runners, 0 is fine). Scales up only on unserved suite jobs: its own draining and thin nodes come back first (`calloff`, cheapest `$/runner-hour` first, at once and for a job of any age), then up to `max_start` starts a tick, once the oldest job has waited `start_wait_s` and `start_gap_s` has passed since the last start, sized to clear the backlog in `start_wait_s` (`job_min` a job) and ordered by `$/runner-hour` (live Spot prices + IP divided by family perf) among the nodes the shortfall fills to `fit_pct`, respecting per project-region and all-regions CPU quotas; plus the `linux-tiny` guard. Scales down on empty suite queue, nothing booting and warm history: `per_tick_drain` a tick, sick nodes first then dearest `$/runner-hour` (never by busy count; ties bigger, then longest up), never under `min_up_min`, at most `max_drain` in flight, none while the GitHub API budget is low; a drain keeps every runner unit from restarting, then stops each once GitHub and its container read idle, its listener's log quiet for a minute and read again with the listener frozen, as a job is taken seconds before its Worker shows (one remote command), never killing a job, and prunes untagged images before the VM's stop; it pins ephemeral IP + verified guest-attribute ed25519 SSH host key before every SSH, builds the runner table without admin rights (`runner_labels` + pull-only runs/jobs + SSH units), and cools failed drains for `cool_min`. Its monthly ledger includes disks and enforces a hard credit ceiling with budget alarms through helm. `plan`, `status`, `log` and `tick --dry-run` (with `--fixture DIR` / `--prices FILE`) are session reads; `arm [--off [--vms-stay-up]|--check]` installs the minute desk job and switch (unattended refused; beside a spend guard mark it refuses, and `--off` waits for every VM down or a person's `--vms-stay-up`). `spend_guard: true` before adoption holds every start. Live `tick` runs only in that armed job, under a lock, with bounded gcloud verbs (`describe`, `get-guest-attributes`, `start`, `stop`). No config means no calls or moves; failed reads exit 3 |
| `bin/careen` | the roll of the fleet's cloud agent nodes, one a night in the quiet hours: lanes off, wait until empty, clean, recreate on the kept disk, prove, lanes on (`lib/careen.py`, the pure rule; the config, the readings and the ledger's rows are in the two files' headers). It reads through `lib/careen_live.py` (dispatch's own verbs, gcloud describes, one ssh a node): `careen plan` says each node's phase, the moves a tick would make and every refusal; `tick --dry-run` adds what waits for each node, by its rows' `waits` and by the queue's entries, and keeps one row in the desk's own log, on the desk alone and never from a session; `status` says since when each node stands as it does, `log` how often the two signals agreed. `--fixture DIR` judges kept readings instead. `careen tick` alone is live (`lib/careen_roll.py`): on the desk, and only while `lighthouse/careen-arm.json` says `live`, it drains, recreates, proves and lifts one node; disarmed it settles a node caught mid-roll (holds it, lifts it, or ends its roll in the ledger) and files the alarms still pending. `lib/careen_hands.py` holds its writes: only the managed group’s three verbs, bounded ssh, marker-matched switch writes with fresh readbacks, a stable tick lock and a durable alarm outbox. Desk dry ticks share that lock over reads, planning and logging. A drain begins for a node 6 days past its last clean and proof, never by its boot, and only while every other node is up, proved and claiming; a node is empty when every row and ssh say so in two different readings since the lease. |
| `billing-unlink/` | Cloud Run function (Gen 2, Python) adapting Google's billing-disable recipe for billing account B's two configured CI-only projects alone (spend-guard S4, `billing-unlink/README.md`): default disarmed (`armed: false`, decides, logs structured JSON and alarms with no `updateBillingInfo` call), validates authenticated Pub/Sub budget notices and finite positive `costAmount`, verifies both billing associations before acting (refusing changed, mixed, shared or yard targets), removes billing and verifies detached state when armed, treats already detached targets as completed, retries transient failures and ships its project-scoped custom role (`iam-role.yaml`) and manual recovery runbook |
| `bin/burst-model` | how busy the cloud CI runners are and what an autoscaling rule would make them (lib/burst_model.py): `measure` reads an autoscaler log for utilization (busy over paid runners, by tenth and by hour, the demand's burstiness, the perfect-foresight ceiling); `jobs` reads a workflow's suite job run and queue times from GitHub; `replay` and `frontier` play the logged demand (or any `epoch<TAB>demand` series) against a roster and a rule (`peak`, or `age`: start on the oldest job's wait, drain to the mean demand), giving cost a day, utilization, waits, starts and flip-flops. Reads only |
| `bin/quiet-account` | disables eleven Apple media, photo, Spotlight and knowledge agents: `--self [--check]` runs as the service login (refuses root, never logs out); `--fleet [--check]` sends itself over ssh to configured service logins, without a remote checkout or sudo, one `ok`, `made`, `owed`, `not verified` or `unreachable` line per alias. The existing `sudo sh quiet-account USER` also logs the desktop out unless `--keep-session`; never a system account or sudo's caller, never the screen's account unless `--console` |
| `hooks/account_guard.py` | refuses a prompt in a repo the session's login may not open |
| `hooks/secrets_guard.py` | closes the secrets folders, the coding CLIs' own logins, `regatta/jev.env` and its `.jev.env.*.tmp` files, telegram-rig's credentials (`bot.json`, `api.json`, `user.session`), the mail rigs' clients and tokens, comms' books, proposed contacts and hash key, and the live settings file to agents, a confidential scope's paths to a session outside it (the fence), each login's prompt history, file history, pastes and todos where a scope is confidential, and atlas's vault to a Codex or Antigravity call |
| `hooks/scratch_allow.py` | approves simple Bash file operations within the current worktree and this session's scratch folder, plus read-only chains over its own saved tool output; anything outside either proof's small grammar gets no answer |
| `hooks/connector_guard.py` | refuses MCP calls outside their server row's confidential scope; Slack server keys, including `claude_ai_Slack`, require a row; `--explain SERVER` prints the same numbered verdict |
| `hooks/vendor_hook.py` | runs the Claude PreToolUse guards unchanged, at once, inside Codex's or Antigravity's own hooks (`<cli> guards`): their payload in, one answer out; and adds the CLI's `Co-Authored-By` to its commits; lets an unattended Antigravity command out of its sandbox only as one plain gh command started by the gh gate's own path |
| `bin/vendor-hooks` | `apply`, `check`, `homes`, `sessions`, `profile`: that one named entry and a rules pointer in every Codex and Antigravity home this Mac has (`install.sh --vendor`), then keel's `sheep gate` where a hooks file reads never hooked; `sessions` is sheep's verdict on those files; `profile` is what a person asks before editing in Antigravity's UI |
| `bin/agy-proof` | does the Antigravity app or IDE on this Mac load rules and obey hooks? `make [--global]` a scratch project and three prompts to paste, `read` one row per proof (`ok`, `owed`, `FAIL`) into a record, `check` whether the installed build is the one proven, `clean` |
| `hooks/design_route.py` | a new design artifact is made on the primary login, and shared as it is made |
| `hooks/tool_path.py` | the package managers' bin dirs on every session's Bash PATH, plus wharf's gh gate first on PATH with `GH_TOKEN=gh-gate` and git's `!<gate>/git-credential` helper via `GIT_CONFIG_COUNT` where the host's helper is gh's; stamps the session's run record, its start folder's repository and own repo/branch with it (the core's `run_context`) |
| `tests/check.sh` | every suite; scratch dirs only, no network |
| `tests/parity.sh` | each guard rule, a deny and an allow case, against Claude Code's, Codex's and Antigravity's payloads (`parity_rules.py`, the table): a rule a CLI cannot meet is a red row |

`hosts` omits a retired host from its active rows, including its local sample when this host is
retired, and says who retired it and why in the text listing (`retired` in JSON). The owner's
`dispatch-queue retire HOST --why TEXT [--dry-run]` records that declaration on the fleet queue
after at least six hours without a hosts sample or live entry sighting. A later sample cannot
bring the host back; `dispatch-queue unretire HOST --why TEXT` allows it again. Both verbs refuse
unattended callers. The raw hosts sample may stay on the hosts ref; the queue's register governs
every `hosts get`, so a stale sampler cannot re-list it.
If the retirement register or hosts-get response does not read, `hosts` suppresses its local
active sample and reports `retired: null` with the ref error. A verified empty register still permits
local sampling; with no queue configured there is no shared retirement register.

Browser sign-ins stop taking new work three days before `claude auth status`'s `loginExpiresAt`,
the earliest end Claude Code 2.1.329–2.1.331 names. The `login_min_left` budget adds its hours
before that cutoff (six by default: 78 hours before the vendor date); zero still refuses at the
window's start. `check`, `doctor`, `limits` and `expiring` show the same usable end, while the
cache keeps the vendor date. Refusals name both dates. Setup-tokens retain their mint + 365-day end.
Health's daily pass, on the Mac that runs it and for that Mac's sign-ins, posts `account expiring --json`'s
renewal warning once before the login leaves the walk: five days before its usable end (30 for a setup-token), or at least a day before
a larger budget refuses it. `HEALTH_LOGIN_ENDS=off` skips that warning.

`account logged-out --label LABEL --probe --json` runs auth-only recovery for that Claude login and
reports any marker remaining on it. An unrelated login is never auth-probed by this command. Unknown
or empty labels are refused. Without `--label`, the existing command lists or probes every marked home.

For quiet service logins, the overlay writes `lighthouse/quiet-logins` with only the intended
service-login ssh aliases, one word per line. Leave desktop owner logins out. The daily `health`
pass applies `quiet-account --fleet` idempotently, logs each result and posts to the bulletin, once
a week while it lasts, an alias still owed after apply or not verified, and, in a post of its own, one
out of reach; `HEALTH_QUIET=off` skips it. Unreachable aliases do not fail the fleet run or prevent
other logins being quieted. `--fleet --check` writes nothing, exits 1 for an owed login, 4 where none
is owed but one is not verified, and exits 0 when all reachable logins are quiet. An empty or
absent key does nothing. `--self --check` prints `ok` or `owed` per label and exits 1 if any is owed.
An `ok` was read from launchd's list of disabled agents (`launchctl print-disabled`) for that login: its
`gui/<uid>` domain where it has a desktop session, its `user/<uid>` domain where it has none. Where neither
gives a list, the answer is `not verified` and exit 4, never `ok` and never `owed`, and nothing is written;
an apply that no domain reads back is `not verified` too, and says it wrote.
An alias that names the host and login `--fleet` runs in is checked there, with no ssh: one that
`wharf-runs/ssh` or `regatta/fleet-ssh` gives this host, or the host's own name, bare or as `<this user>@`.
The run names that login on stderr. A bare alias counts only where that host's ssh config knows it and gives
this user. One it does not know could be another login's, so it is `not verified` and nothing is written:
list it as `<user>@<host>`, the form for a host's own alias and for a second login there.
Disabling a label absent on this macOS is harmless. Existing processes may keep running until
their session ends: these two modes never boot out a session or stop its runners.

Spotlight's volume indexing is system-wide and stays an owner's separate step on each host:
`sudo mdutil -a -i off`. It is never run by `quiet-account` or the daily health pass.

`hosts --json --scope NAME` is a separate read, allowed only inside that confidential scope.
It returns its runs, queue entries and login windows, including configured ssh peers; a missing
reader or unreachable peer stays unread. A worker needs a member clone, while the console writer
needs its anchor. Sampler flags are refused with `--scope`. The shared sampler names
confidential work by its repo and topic alone. Daily health reads document ages on the scope's yard, or the primary laptop
for a scope with no yard, and reports stale or missing documents and Team pages left without a
valid `sheep` block. These health lines name the scope directly, never a path.

## Finish ceilings

Finishes may use a separate week ceiling for a login of any provider:
`regatta limit set lighthouse/week-finish-hard-max acct-codex:100 --on <host> --why 'reserve for finishes'`
(its older alias `lighthouse/week-max-finish` still reads).
A launcher's `account pick --for finish` with its one-use receipt applies that login's finish line,
including with `--provider codex` or `--provider antigravity`. A bare `--for finish` or `--kind finish`
grants no allowance, and `account limits` reports the ordinary ceiling. The private-values table below
describes when `*:<pct>` may raise a login without its own line. Without a finish line the ordinary ceiling
applies. Cooldowns, provider locks, paid-usage rules and the 5-hour window still judge the pick.
`regatta limit get lighthouse/week-finish-hard-max --on <host>` reads the table;
`account week-max <login> --for finish` reads one login's line.

## Tenants

Work for several organisations from one Mac without mixing their seats. Name each organisation's
repos as a tenant in the registry and mark its login's row:

```json
{"accounts": [{"label": "acme", "home": "<its config dir>", "tenant": "acme"},
              {"label": "me", "home": "<your config dir>", "tenant": "me"}, …],
 "tenants": {"acme": {"repos": ["acme-*"]}, "me": {"repos": ["<your private vault>"]}}}
```

A tenant's repos then run on its own login, and only there. `account pick --repo` takes every
dispatched, picked-up or self-landing run there, and waits when that login has no room instead of
borrowing another seat. A session started by hand on any other login, the default one included, is
stopped at its first prompt by `account_guard`, which names the way in: that login's VS Code
profile (`account vscode acme`) or `cc <letter>`. `account doctor` checks that VS Code opens each
tenant folder, and each workspace holding one, in that profile. A tenant's login may still open
any repo no other tenant holds — so make your private repos a tenant of your own logins, as above,
and they are off an organisation's seat. Nothing bans a repo from a login: there is no deny list
(a row's old `"repos": {"deny": …}` is read by nothing since 2026-11-03, bar an entry naming a vault no tenant holds, which keeps
the vault off that row until one does, and `account doctor` names it). Free work follows the registry's order in drain
mode `off` or `advise`; `on` tries own rows, open secondaries, then loans, by pressure within those groups, with the
primary last and registry order for ties. `advise` logs that proposed order without applying it. `account pick --prefer
LABEL` tries that row under every normal refusal before walking on, in every mode. Ships keep their order. The
budgets file's `walk` list goes before all of these orders, a ship's first pick included, and after `--prefer`; it
takes exact labels, holds a named primary whose limits do not read until every other row was tried, and moves no ship
off the login it is pinned to (`account ships --release KEY` does).

A tenant's `repos` entry is a repo key or a glob (`*` spans `/`).

To keep the list apart from the registry (in a private drive, say), write the tenants file
instead, naming each tenant's logins there; once written it is the whole of tenancy, and the
registry's `tenants` and rows' `tenant` are ignored:

```json
{"acme": {"repos": ["acme-*"], "logins": ["acme"]}}
```

`account tenant set acme --repos 'acme-*' --logins acme` writes one entry and `account tenant drop acme`
removes one: through the link, read back, the hooks' copy refreshed at once. They refuse a login already
in another tenant (each login is one tenant's), a repo another tenant holds, a label no claude, codex or antigravity row has, a
file that does not read (writing would drop the rest), and an unattended caller (`CLAUDE_UNATTENDED`).

A tenant may name several Codex or Antigravity rows with separate homes. The picker returns the
selected row's home and selectors; the CLI or build box uses that home. Codex keeps one sign-in per
host, while Antigravity can receive its complete sign-in JSON through `account-tokens`. A tenant
still needs a Claude seat for Claude sessions, and only a routing row may be confined.

When a tenant's only Claude login is a `"token_secret"` row (including `"via": "orca"`), sessions keep starting on
the dir's own OAuth sign-in between the registry edit and `account-tokens` delivery; once `<dir>/.oauth-token` is
delivered, every plain chat, terminal and dispatched run uses the setup-token, while an Orca session asking for
`--remote-control` or `--chrome` in the tenant's repos exits 3 without starting and prints one plain line naming
why (`<label>: setup-token login (inference-only): cannot serve Remote Control` or `Claude in Chrome`).

A token login has a VS Code profile as any login does (`account vscode <label>`): besides `CLAUDE_CONFIG_DIR`, the
profile's `claudeCode.claudeProcessWrapper` names `bin/vscode-claude` in the checkout the config dir's `home` file
names, which asks `account env --panel` at each panel start and hands that claude the login's token from
`<dir>/.oauth-token`, so no token is written into a settings file or its backups. The extension also runs its
`auth status` through the wrapper, so the panel reads the token's login; for a wrapped claude it leaves out its
terminal-commands tool and refuses to delete sessions. Before delivery the dir's own sign-in serves only where it is
the row's own (the OAuth fallback `account run` allows); otherwise the panel stops with the deliver line. `account vscode`
on a row that is no longer a token row takes the wrapper away; doctor counts a token login's profile as its own only
with the wrapper (vscode-token-profiles, 2026-12-09).

### Keeping OAuth on selected hosts

A token-capable row may keep its own OAuth sign-in on selected hosts by adding
`"token_skip_hosts": ["laptop"]`. Record the reason in the row's `note`, for example, keeping
full OAuth on that host for Remote Control while delivering its setup-token elsewhere.
Names match without case: this host's name (as `account-tokens` names it, or as `account` does,
a Mac's LocalHostName), a peer's name in `wharf-runs/ssh`, or a node's folder name, configured
`name` or `<name>-agent` guest identity; a builder user `<host>-gpt` / `<host>-agy` (`<host>-cc` reserved for a Claude Code builder; the legacy `-codex` / `-antigravity` still read) matches by its own
name or its host's, since a host's exclusion covers every login on it. The core's login table shares
that rule between delivery and diagnostics. `yard-node up` saves all three identities in the
node's `wharf-runs/node/token-host-names` key. An older guest can resolve them from a local
node inventory; without either, local delivery with exclusions refuses and names `yard-node up`.
An unreadable identity file also refuses delivery. The list takes exact names, never globs;
a malformed list refuses that row before delivery. An absent or empty list keeps existing fan-out.

`account-tokens` reports those targets as `skipped` in delivery, check and dry-run modes,
including when explicitly selected by `--host` or `--local`. It resolves no vault copy when
all selected targets are excluded, and never reads an excluded local home's token for mint
metadata. Exclusion prevents delivery; it removes no existing token and changes no active
sign-in. On an excluded host `account` judges the row as an OAuth login: check, doctor and
setup owe no token, a default-dir row is the default VS Code profile's login, and a lapsed
sign-in's fix is `claude auth login`, never a delivery.
Remote Control judges the local token file: a token-capable home without a readable
setup-token is eligible only while it holds its own OAuth sign-in (`.claude.json`'s
`oauthAccount`, whose e-mail is the row's), while one with a valid delivered token remains inference-only even if
subsequently added to the skip list.
`account check` and `account doctor` omit token-delivery debt for an intentionally excluded
OAuth home; its identity, login status and live-call health still receive their usual checks.

### How to deliver and probe (`via: orca` token logins)

Unlike a fixed-`home` row, a `"via": "orca"` login has no `home` in the main registry: each Mac resolves its own
Orca profile dir from `.claude/account-orca.json` in the home folder (skipping Macs where the login is not in Orca),
and each fenced yard node resolves the label's `home` from its node walk (`wharf-runs/nodes/<node>/logins` and the
node's `lighthouse/accounts.json`):

1. Ensure `account orca-sync` has recorded the Orca profile on each Mac that carries `<label>`, and any fenced yard
   node has `<label>`'s home wired in its walk (if `<dir>` on the node has no sign-in yet, run
   `CLAUDE_CONFIG_DIR=<dir> claude auth login` on the node first, then
   `yard-node up --node <node> --label <dir>=<label>` from the Mac).
2. Store the `claude setup-token` secret in `_secrets` (with optional `MINTED` timestamp), then add `"token_secret"`
   to the `"via": "orca"` row in `accounts.json`, sync config on the Macs, and re-run
   `yard-node up --node <node> --label <dir>=<label>` for any fenced node so its walk carries `"token_secret"` too;
   existing OAuth sign-ins keep sessions starting until `.oauth-token` lands.
3. Preview per-host resolution without sending secret bytes: `account-tokens --dry-run --label <label>`.
4. Deliver and verify: `account-tokens deliver --label <label>` and `account-tokens --check --label <label>`.
5. Probe quota and standing: `account check` and `account limits <label>`.

An Antigravity row is probed with `agy -p /quota --output-format json` in its own state directory.
On Linux its home ends in `.gemini`, with a separate parent per login; the CLI ignores
`GEMINI_CLI_HOME` there, so the launcher sets `HOME` to that parent. macOS agy ignores it too, so a row
home other than the native `~/.gemini` also ends in `.gemini` and gets `HOME` moved to its parent. Probes refuse an existing `gemini`/`antigravity` keychain item because it would
shadow the row's file; an unknown keychain state also refuses, with no deletion or unlock.
Linux probes use the file fallback without a Secret Service item. Build boxes copy the picked
row's file into their scratch home and leave their keychain empty.

Each row has its own `usage-probe.json`, quota windows, identity check and budget/exhaustion
judgement. A newer reading of the same login can outdate its lock. Orca's agy card has no
account identity: fallback applies only to the native-home row, with the existing freshness
and error checks. Another row's figure is never replaced by that card. Two enabled rows sharing
a home are refused; several rows with separate homes can be picked independently. The JSON
pick includes `home`, `env` and the row's expected `email` where known.

A routing login (Codex or Antigravity) can be confined to named repos: `account tenant set owner --repos
… --logins … --confine agy-x='scope-*,regatta'` writes `"confined": {"agy-x": ["scope-*", "regatta"]}`, naming
repos of its own tenant and open repos (keys no tenant holds), never a repo another tenant holds. The row then
`owns`, and `pick` runs it on, only the repos those entries cover, refusing both the tenant's other repos
(keeping your private repos closed) and unlisted open repos — the way to admit someone else's login to one scope
and an open repo on a tenant that also holds your vault. The label goes in `--confine` alone, never in
`--logins`: every Mac reads the one tenants file at its own lighthouse, and one older than the confine reads
`logins` whole, while a label out of it is no tenant's there and is refused the tenant's repos (and the vendor
fence refuses a guarded open repo). It only narrows; a malformed value confines the row to nothing, `account
doctor` flags an unreadable or clashing confine entry, and a Claude row is never confined. A bare `--confine`
drops every confine.

`limits --repo … --json` (and `limits LABEL --repos-stdin --json [--cached]`, which evaluates
one repo key or path per line on stdin from a single row check) also carries `fence: {eligible, why}`: routing permission
from tenancy, confinement, scope login and the row's enabled switch, independent
of its quota or sign-in. Each Antigravity row grants only its own tenant/confinement;
its home must be usable by the CLI, with no other enabled row sharing it. The slot publisher uses that field for builders,
which probe and judge their own agy sign-in. The ordinary `eligible` verdict and
`pick` walk keep all their existing checks.

Your own private repos can be a tenant too: name your vault and its siblings, on your own logins, and
every other seat — an organisation's, one Orca holds that no row names — is refused them. The vault's tenant is the one tenancy also binds where a session starts *above* a repo: your
default config dir's `CLAUDE.md` imports from the vault, so a folder holding the vault's tenant's repos
(the projects folder, the home folder) is off every login but the tenant's, and a row refused the vault
links the work memory, and a skills folder of its own: `skills-work/` beside the shared `skills/`, one link per shared
skill bar those inside the vault. `account work-skills` fills it and points those logins at it, one Orca holds too (`--check` says what is
owed and changes nothing); run it after adding a shared skill. (On a yard node
every login keeps the shared folder, which holds the modules' skills alone.) `account doctor` lists each tenant, flags a row still carrying a deny list and a
`regatta/orca-deny` that names a repo (neither widens anything), and flags a vault no tenant holds.

Each good read is copied beside the key (`.tenants.json.last`), and while the link reads nothing or
is gone (the drive behind it away) that copy holds: tenancy never fails open onto another seat. A Mac
whose link has never read has no copy either, and there tenancy is closed: every repo is refused to every
login, the default dir's included, until the link reads (`account setup` seeds the copy on a new Mac, and the
usage tick's `refresh` or any reader allowed to open the link does it unasked). That is said on stderr, in
each refusal and by `account doctor`, which also names a copy in force, a file that does not parse, a tenant
left with no login, and a repo two tenants both take (it runs on neither). To end tenancy, write `{}`;
removing the key ends it only where no copy is left. `tenant drop` of the vault's tenant warns: it is
what keeps the vault off every other seat.

Where the key is a link into a cloud drive (the core's `drive_backed()`: macOS's File Provider folder, or
`REGATTA_DRIVE_ROOTS`), a hook's reader opens it only under claude-host (the core's `claude_host()`): a hook
runs in whatever app started the session, and one with no grant for the drive waits on a privacy prompt
nobody sees. So outside claude-host the readers a hook reaches — `account allowed`, `account limits`,
`account pick`, `account_guard`, `design_route` — take the copies first (`.tenants.json.last`, `.logins.json.last`,
`.budgets.json.last`), and the link only once, to seed a missing copy (never the budgets file's, and never `pick`'s
logins copy: with no copy budgets' overrides wait for `refresh`, and `pick` refuses rather than omit `email`); doctor, setup and `refresh --force` read the links themselves. A
plain file, or a link elsewhere, is read as it is, so an edit takes effect at once. Every `account` command
gives each Drive-linked config read 20 seconds, including its open. A timeout names the key once on
stderr, then readers use its last good copy or refuse where one is required; optional budgets keep the
registry's ceilings when no copy exists. The same command never retries a timed-out link. `account refresh`
re-reads the links; plumb's usage tick runs it every 15 min through claude-host, so a change reaches the
hooks within 15 min. Where the budgets key is neither a file nor a link and the tenants key is a link, it
also links the budgets key to a `budgets.json` beside the tenants file's real target, so a new host needs no
hand-made link; doctor names a key it would link, and one whose link leads nowhere. Where the budgets
source is removed (the key gone, or its link's file gone from a folder that is there), refresh removes its copy,
so no stale cap stays in force; a drive away keeps it.

Install: `claude plugin marketplace add <this repo>`, then `claude plugin install lighthouse@regatta`
(it needs the core, `regatta`, and `helloworld`, which beacon's build scan uses). From a clone: `sh modules/lighthouse/install.sh --check`.

After the configuration check, health follows explicit `bootstrap.sh --hooks` advice on failure
lines (`lib/health_faults.py`), once per pass, and rechecks. It prints `healed` only after that
recheck passes. `--config` advice is named as a fault but never run from health's launchd job: there
Drive reads fail and `--config` would drop every Drive-backed link and rewrite the config table's
values, so it stays wharf's sync.py's guarded config-on-move road. Local Network consent and
privacy-plugin refusals receive no automatic repair. The check's red/green verdict replaces health's
own `health-features.json` in the core log directory: a red of a host-state fault class (a failure
line advising `--hooks` or `--config`) withholds `host-config`, while a red of main's own content (a
budget, a frontmatter), red on every host at that main, withholds nothing; so a repo whose
check declares it (wharf-runs' README, `check-needs`) takes no new build or landing on this host;
green empties the veto. Health writes no feature grant and no live limit. Health also reruns the
command behind each of this host's open main-red cards on main, under the login and mode that saw
the red (wharf-runs' `bin/main_red.py refresh`, up to two hours a command); a pass clears its card
so the lander can re-put the landings waiting on it, and its stamp is what lets this host's landings
wait on a card at all. These reads and repairs run in the full scheduled pass, never in `--ff-only`.

## Private values

The queue sweep runs `health --ff-only` on Mac and Linux; builder jobs use the same pass before
their sweep. Existing nodes receive it with their core's next fast-forward, and new nodes get
the sweep when their payload joins the fleet. Existing builder users also require rerunning
`builder-host make` with their existing settings, followed by a passing `builder-host check`;
the builder upgrade procedure is in wharf-runs' README. Rollout is incomplete until every existing
builder passes that upgrade: a fast-forward alone supplies neither its alarm keys nor its installed
sweep command. The pass runs without a Claude session and independently
of a queue claim's success. Its output is `primary-ff.log` beside the queue logs; the daily job
keeps its output in `health.log`. No session-start sync rules change.

An untracked session worktree folder does not count as dirt, in repos on the workflow or off it,
with wharf or without. The pass writes no ignore rule for it: git overwrites ignored files in a
fast-forward but refuses over untracked ones, so session work stays if origin adds something there.
Other untracked or modified files still hold the checkout back.

Only regular, singly linked git locks older than one hour are removed. A fresh lock, a live git
process started before the lock (conservatively, any on the host), or a failed process census keeps a lock. Each
removal is logged. A checkout blocked for over two hours while behind, or unable to fetch its
distance, opens one `stall` alarm per cause through helm's `helm/logbook-repo` and `helm/mention`.
The alarm names its host, path, cause and distance (cached or unknown when fetch cannot run);
a guarded repo's (or any, while the guarded list does not read) names host, cause and distance only.
It closes after recovery. Failed filings and closes retry, and a lost receipt adopts the open
issue. `health-ff.json` and `health-ff.lock` in the core's log folder (`regatta/log-dir`, else
`.local/state/regatta` in the home folder) keep the cadence, incident
clock and issue receipts across restarts and exclude overlapping passes.

Nothing here names a host, a login, an account or a person. What is private reaches the module
as files in the regatta config dir (`$REGATTA_CONFIG`, else `.config/regatta` in the home folder),
under `lighthouse/`, written by whoever installs the modules (on the owner's Macs, the overlay's
`bootstrap.sh --config`). Each keeps the environment override it had, for a suite or one shell;
an override is never exported.

| Key | What | Read by | Override | Absent |
| --- | --- | --- | --- | --- |
| `lighthouse/accounts.json` | the login registry and token store: labels, config dirs, rules (a link); a top-level `tokens` list of named non-login tokens (`name`, `provider`, `token_secret` `<file>:<KEY>` in `_secrets`, optional `env`, `scope`, `expires`, `enabled`; read by `lib/tokenstore.py`, never delivered to a host); per row optional `token_secret` (`<file>:<KEY>`, `<file>`, or `<KEY>` in `_secrets`, delivered by `account-tokens` to `<dir>/.oauth-token` — the row's `home`, or for `"via": "orca"` each Mac's Orca profile dir and each fenced node's walk `home` — mode 0600, 365 d from mint, doctor warning 30 d before; falls back to the dir's own OAuth sign-in while `.oauth-token` is owed; once active, cannot serve Remote Control, Claude in Chrome or `--bound` work), and the soft/hard pairs `week_soft_max` (lifted by week pace at the reading's own sample time and by `pick --overdraw` up to `week_hard_max`; `reserve` raises it on `day` or `last_hours`, capped by a tightening per-row `budgets.json` or own live line), `week_hard_max` (lifted by nothing), `week_finish_hard_max` (launcher-receipt finish ceiling; lifted by nothing), `week_lend_finish_hard_max` (optional receipted-finish lend bar, 0–100 and at least the readable plain lend bar; absent or invalid keeps the plain bar), `week_lend_hard_max` (hard week ceiling for repos outside the login's own scope or tenant, never lifted by pace or `--overdraw`; a value that is no number from 0 to 100 lends nothing), `window_soft_max` (5-hour soft ceiling, less 10 points per exhaustion in 7 days up to 30, lifted by 5-hour pace up to `window_hard_max`), `window_hard_max` (default 90 once the row, budgets.json's `*` or a live line sets a new window key; a row with old keys only keeps their reading; lifted by nothing), plus `overdraw` (true or false: whether `pick --overdraw` may lift the row past `week_soft_max`; absent, every row but the primary; any other value, never). Old keys (`week_max`, `window_max`, `free_below`, `pace_headroom`, `lend_max`, `reserve.week_max`) read as aliases; when a row sets both, the new key wins with one stderr note | `account`, `account-tokens`, `lib/tokenstore.py`, `account_guard`, `design_route`, `connector_guard` | `ACCOUNTS_FILE` | one login, the default config dir; where the overlay is installed, an error: `account` stops, the three guards block (`connector_guard` only where a login's own row names the server) |
| `lighthouse/tenants.json` | the tenants: `{name: {repos, logins}}` (a link, kept off git) | `account`, `account_guard` | `TENANTS_FILE`; an `ACCOUNTS_FILE` other than the live key reads `<it>.tenants` | its last good copy, else the registry's own `tenants`, else none |
| `lighthouse/connectors.json` | `{closed: [name fragments], servers: {login: {server: scope-or-open}}}`, copied whole from the overlay; a login's row beats `*`; `claude_ai_*` keys require a confidential scope | `connector_guard` | — | Slack names closed, no rows; unreadable or malformed, every MCP call refused |
| `lighthouse/budgets.json` | the owner's ceilings, over the registry's rules: `{label: {week_soft_max, week_hard_max, week_finish_hard_max, week_lend_hard_max, week_lend_finish_hard_max, window_soft_max, window_hard_max}}`, with `"*"` for global defaults across every row (precedence: `budgets.json` row, `budgets.json` `*`, registry row, code default; old `week_max`, `window_max`, `free_below`, `pace_headroom`, `lend_max` read as aliases; a `free_below` alone over a lower layer's `window_soft_max` keeps that soft line and its hard 90 and stays a floor below which the row runs whatever the pace), each 0–100 (`week_finish_hard_max` > 0), and `login_min_left` (hours, 0–720, 6 by default: hours before the usable end, three days before loginExpiresAt for a browser sign-in; a row ending sooner is refused); `_` keys are comments (a link `account refresh` makes beside the tenants link's target; `{}` keeps the registry's rules); a top-level `"walk": [label, …]` names the logins every pick tries first, in that order, in every drain mode and for ships (an order, never a permission: each still meets its ceilings, lend bar and tenancy); no login may be labelled `walk`; a per-row `week_soft_max` that tightens the row also caps its `reserve` window where lower, and an unmatched label other than `"*"` is named by doctor | `account`, `account_guard` | `ACCOUNT_BUDGETS`; an `ACCOUNTS_FILE` other than the live key reads `<it>.budgets` | the registry's own rules; torn, its last good copy, else those; a bad value is skipped, said on stderr (a bad `login_min_left` narrows to 720 h instead; a bad `week_lend_finish_hard_max` keeps the plain lend bar) |
| `lighthouse/week-soft-max`, `lighthouse/week-hard-max`, `lighthouse/window-soft-max`, `lighthouse/window-hard-max` | live soft/hard ceilings (`<login>:<pct>`, `*:<pct>` for any login that sets no own rule in `accounts.json` or `budgets.json`, 0–100; `regatta limit set <key> '<login>:<pct>' --all --why '…'`), read by `account` over `budgets.json` and `accounts.json` on that host (`limit-read` is the trial reader) | `account` | — | `budgets.json` and `accounts.json` rules; a login's bad own line is no line, said once on stderr: on a soft key the lower of its `*:` line and the row's own rule serves, on a hard key its `*:` serves, and `limit-read` exits 2; a bad `*:` line serves nobody |
| `lighthouse/login-grant` | the one program on a host that may be started with a login's token: `<host>:login=<label>,until=<YYYY-MM-DD>,program=</absolute/path>`, one line a host, the day included, in UTC (it limits when the program may start, not how long a started one keeps the token); the program's real path, on folders with no group or other write (a checkout under umask 002 has it), and no space, comma or colon in the path, no space or comma in the label (`regatta limit set login-grant '<host>:…' --why '…'`, taken back with `unset`) | `account run-login`, read at each call | — | no program is handed a login's token; so with a line that does not read |
| `lighthouse/week-finish-hard-max` | a landing's live hard week ceiling (`<login>:<pct>`, `*:<pct>`, above 0 and at most 100; `regatta limit set week-finish-hard-max '<login>:80' --all --why '…'`), read only on a launcher's `account pick --for finish` with its one-use pipe receipt where higher than the normal week ceiling (`finish ceiling`); lifted by nothing | `account pick`, from wharf-runs' finish launchers | — | `week_finish_hard_max` in `budgets.json` / `accounts.json`, else the normal week ceiling; malformed lines turn `*:` off with one stderr warning |
| `lighthouse/week-max` | legacy alias of `lighthouse/week-soft-max` (`*:`) and `lighthouse/week-hard-max` (`<login>:`); listed as an alias by `regatta limit list`, a login's own line stands over a `week_hard_max` in `budgets.json` or `accounts.json`, keeps the row unlifted (neither week pace nor `--overdraw` passes it), and a `week-soft-max` line may only lower it; only the login's own live `week-hard-max` line supersedes it (a `*:` one does not, and the `week-max` `*:` line then serves as soft); inside a `reserve` window the reserve's ceiling judges, capped by `week_hard_max`, and the row stays unlifted; a `week-soft-max` line supersedes the `*:` one | `account` | — | unset |
| `lighthouse/week-max-finish` | legacy alias of `lighthouse/week-finish-hard-max`: `<login>:<pct>`, else `*:<pct>` (only for a login that sets no week rule of its own, never a row kept out of the overdraw), above 0 and at most 100; listed as an alias by `regatta limit list`, overridden when `lighthouse/week-finish-hard-max` is set | `account pick`, from wharf-runs' finish launchers | — | the normal week ceiling; unreadable or malformed, that ceiling stands with one stderr warning, never a fallback from a bad own line onto `*:` |
| `lighthouse/overdraw-max` | legacy alias of `lighthouse/week-hard-max` for lifted rows: `<login>:<pct>`, else `*:<pct>`, above 0 and at most 100; listed as an alias by `regatta limit list`, read by `account` where no `week_hard_max` is set | `account pick --overdraw` | — | `week_hard_max` if set, else 100; a bad own line leaves `*:` to serve it, and an unreadable file is said once on stderr |
| `lighthouse/logins.json` | the logins file: per label the e-mail, plan, payer, Macs; `share.design` (a link, kept off git) | `account setup`/`doctor`/`allowed`/`refresh`, `design_route`, `pick`'s login guard and its Antigravity e-mail (its local copy `.logins.json.last` too) | `ACCOUNT_LOGINS` | setup and doctor refuse; no share line; `pick` refuses an Antigravity row when it is present and unreadable; with no copy either, `pick` refuses the primary (its login cannot be checked): seed the copy |
| `lighthouse/vault` | the owner's private vault, a repo key under the projects folder: a row refused it is an employer's, and a skill inside it stays out of `skills-work/`; health commits the bulletin there | `account`, `health` | — | no employer rows, but where the overlay is installed `add` and `orca-sync` stop; the bulletin line posted, not committed |
| `lighthouse/user.json` | the declared settings (a link to a file in git) | `claude-settings` | `CLAUDE_SETTINGS_DECLARED` | no declaration: every verb a no-op |
| `lighthouse/env-keys.json` | the install's own declarable `env` names: `{name: [values]}` | `claude-settings` | — | only CLAUDE_CODE_SUBAGENT_MODEL |
| `lighthouse/hosts` | the Macs' host names, one per line, for a declaration's `hosts` sections | `claude-settings` | `CLAUDE_SETTINGS_HOST` (this host) | any lowercase name |
| `lighthouse/vaults` | the shared drives whose `_secrets`/`_contacts` are closed, by name, for a path behind a variable | `secrets_guard` | `SECRETS_GUARD_DIR` (the folder; `SECRETS_GUARD_SCRATCH_ROOT`, the fence's scratch root, in tests) | the mounted shared drives that hold one |
| `lighthouse/guarded-dirs` | absolute local folders closed to agents like `_secrets`, one per line (`~` the home folder; a relative line is dropped), on every platform, Drive or none: the desk's token dir first | `secrets_guard`; `ops usage` warns when the token dir is not listed | — | none guarded |
| `lighthouse/secrets/ops.env` | the owner's token for the billing read (`GITHUB_TOKEN`, `CIRCLECI_TOKEN`; `GITHUB_TOKEN` also reads each picked repo's fork-PR setting and runner list, admins' reads, passed to ci-provider as `WHARF_READ_TOKEN`): on the ops host only, its dir 0700 and the file 0600, neither a link, written by the owner over ssh | `ops`, in the desk's own job only (`LIGHTHOUSE_DESK=1`, no session); wharf's `ci-provider --pick`, as `WHARF_READ_TOKEN`, for those two reads | — | every account `absent`: the pick holds every hosted lane of a private repo over budget, and refuses the self-hosted lane where the gh login is no admin |
| `lighthouse/ci-lanes.json` | the runner lanes: `{"lanes": [{name, provider, runs_on, runs, account}]}`; a self-hosted lane that runs check.yml may take `share_runs_on`, a label list the pick writes to `CI_RUNS_ON` while the Linux share (`CI_LINUX_ELSEWHERE`) is on, where check.yml is the split form and `CI_RUNS_ON_FULL` holds a label list (the share runner online before the field is added), the PR check then running only the macOS share (a runner with no desktop session can take it); off, or with no field, `runs_on` (wharf's ci-provider, The pick); a CircleCI lane also takes `projects`, `{"<owner>/<repo>": "<project slug>"}`, the project of that org the Linux share moves to; a hosted Actions lane may take `projects` too, `{"<owner>/<repo>": "actions"}`: the share then runs on GitHub's hosted runners, judged by the lane's minutes (a self-hosted Linux lane may take it as well, its `runs` and `runs_on` naming linux and never macOS, judged by its runner: wharf's ci-provider, The pick), and the CircleCI lanes are never chosen for that repo | wharf's `ci-provider --pick` | — | `--pick` refuses, naming the file |
| `lighthouse/ci-budgets.json` | per account a month cap (`month_minutes` or `month_credits`), `week_share`, `reserve` (default 0.2), `margin`; `user`, `org` or `org_slug` to read it by; beside `accounts`, `gcp` holds burst's spend guard policy (two billing accounts, each with its vCPU cap, the reviewed CI VMs, the yard, the credit figures: `lib/burst_policy.py`'s text), which the live tick and `burst arm` read and nothing acts on yet | `ops usage`, `ops sample`'s budget alarms, `ci-provider --pick` (a CircleCI lane's account also switches the Linux share, `CI_LINUX_ELSEWHERE`, and with several such lanes moves it, `CI_LINUX_TARGET`) | — | every hosted lane of a private repo over budget, the Linux share off, no alarm |
| `lighthouse/ci-queue-max` | a self-hosted lane's queued-seconds p50 the pick still sends work to | `ci-provider --pick` | — | 600 |
| `lighthouse/ops-host` | the one host the desk runs on and the pick writes from, where the registry's role `desk` has no line (a line wins; a standby's jobs stay loaded and skip) | `ci-provider --pick --apply`, `ops sample`, `ops ingest`, `ops classify`, `ops land`, `ops prs`, `ops sweep`, `ops bound`, `ops judge`, `ops arm`, `ops overflow`, `ops is-host`, `install.sh --schedule` | — | the desk is off: `--apply`, `sample`, `ingest`, `classify`, `land`, `ops prs`, `ops sweep`, `ops bound`, `ops judge`, `arm`, `overflow` and `--schedule` refuse (`arm --off` still writes this host's file) |
| `lighthouse/ops-projects` | the GitHub Projects the intake reads, one a line: `user/<login>/<number>` or `org/<login>/<number>`; read with the desk's token (`GITHUB_TOKEN`), which needs the Projects read `token.project` probes | `ops ingest` | — | no Project read; the repos' issues still are |
| `lighthouse/ops.json` | the desk's sense (S5): `dry` (true; since S7 kept on each verdict and gating nothing: `lighthouse/ops-arm.json` alone lets the desk write), the caps `max_auto_runs_day` (3), `max_auto_runs_repo_day` (1), `max_open_auto_prs` (3), `week_share` (0.1, the desk's share of the week's list spend), `importance_auto_max` (3), `cost_auto` (`["xs", "s"]`), `labels` (`["bug"]`), `repos` (registry keys, `"*"` all; default none), `pick_repos` (registry keys the 15-minute job picks and the minute `ops overflow` ticks; default none) and `pick_apply` (false: the job's pick reports only); an unknown key refuses the file | `ops classify`, `ops land`, `ops digest`, `ops sample`, `ops overflow` | — | the desk is off: `classify` and `land` write nothing |
| `lighthouse/burst.json` | the non-GARM GCE Spot runner autoscaler (`bin/burst`): `repo` (registry key), optional `github_repo` (`<owner>/<repo>` for pull-only runs/jobs API reads), `month_ceiling_usd`, `disk_usd_per_gb_month` (0.10), optional top-level `gcloud_configuration`, `gcloud_account`, `runner_labels` (JSON `{runner: [labels]}` for non-admin runner-table builds), `prices_file` (live Spot prices TSV), `shapes` (`{family: perf}`, default `c4a: 1.0`, `n4a: 0.84`), `fallback_prices`, `not_offered` (regions, or `{region: why}`: never priced from a table, never started), `quotas` (`region_vcpu`, `project_vcpu`, `other_vcpu`), `exclude_labels` (`["X64", "macOS"]`), `bars` (`window_min` 15, `window_mean` true, `head_pct` 0, `min_up_min` 10, `boot_s` 300, `age_s` 45, `start_wait_s` 480, `start_gap_s` 180, `job_min` 8, `fit_pct` 75, `turn` 3, `max_start` 2, `max_drain` 3, `first_small` 2, `cool_min` 30, `small_size` 8, `per_tick_drain` 1, `tiny_age_s` 120, `calloff` true, `gh_budget_min` 1500, `gh_budget_per_drain` 700, `ip_usd_per_hour` 0.0025, `drain_max_min` 90, `drain_tail_min` 10, `keepalive_days` 7, `unit_max_age_s` 600, `seen_s` 1800, `unreach_max_min` 5), and `vms` (`name`, `alias`, optional `ops_alias`, `project`, `zone`, `instance`, `runner_prefix`, `disk_gb` (required, 0 for none: R4 counts the disks from day 1), optional `gcloud_configuration`/`gcloud_account`, `machine_type`, `family`, `runners`, `usd_per_hour`, `spot` (default true; required beside `usd_per_hour`), `held`, `retired`, per-VM `bars`; `runners` is the runner slots, price and quotas count the machine type's vCPUs, and an on-demand (which needs `usd_per_hour`), highcpu, highmem or custom VM bills at its `usd_per_hour`); name `fallback_prices`, or `usd_per_hour` with `spot: true`, where the live Spot fetch may fail, since an unpriced VM never starts and one running unpriced 15 min drains (a held one stays up), alarmed per VM; the live tick fetches the Spot table when `prices_file` or `runner_labels` is named or a Spot VM has no `usd_per_hour`; an unknown key or unreadable value refuses the file | `burst` | — | nothing read, nothing moves |
| `lighthouse/careen.json` | the roll of the cloud agent nodes (`bin/careen`): `nodes` (two or more `{name, builders, ssh, project, zone, group, instance, logins}`, every key required), optional `window` (`{from, to}`, 03:00 to 05:00), `tz` (America/Los_Angeles), `bars`, `marker`, `gcloud_account`, `gcloud_configuration`; an unknown key refuses the file | `careen` | — | nothing to do: `careen` says so and exits 0 |
| `lighthouse/careen-arm.json` | whether `careen tick` may roll: `mode` (`live`, `advise`, `off`), optional `armed` (true or false, and agreeing with `mode`) | `careen` | — | off: nothing rolls; one that does not read is refused, and a node between its clean and its proof is held |
| `lighthouse/prs.json` | the pull-request round (`ops prs`, lib/ops_prs.py, docs/pr-desk-2026-12-14.md): `queries` (GitHub search qualifiers, each run as `is:pr is:open <query>`; none: no pull request watched; a confidential scope's repos, on its own yard too, and every repo of an owner whose listed repos all are, are never watched, and a pull request with a label starting `no-agent`, or `no-agent` starting a word in its description, is left alone; one with a label starting `needs-agent`, or the word, is rounded on each head, ours included, at most once a cooldown, and taking it off rounds nothing; our own pull requests on our repos come in only by a `label:` query naming the spellings), `self` (more logins counted ours beside the registry's machine account and `helm/mention`'s login), `trusted` (logins whose APPROVE or REQUEST_CHANGES the desk posts as given, an untrusted author's posting as COMMENT, and whose thread starts a wanted fix without the owner's go), `trusted_roles` (`["OWNER", "MEMBER", "COLLABORATOR"]`) counted only on repos whose owner `role_owners` names (default none), `max_rounds_pass` (2), `cooldown_min` (30); a `diff_max` left from before 2026-12-29 is read as nothing, since a round reads the whole diff; `issues` for the issue round (`ops issues`): a map from a repo's registry key, a scope or `default` to `rules` (who wrote decides; the default), `all` (another organisation's repos too, uninvolved), `notify` (a card for the owner, no answer) or `off`, the strictest of a repo's scopes where it has no word of its own, and a name the registry does not hold refuses the issue pass; an unknown key refuses the file | `ops prs`, `ops issues`, the ingest job | — | the pass is off and silent |
| `lighthouse/ops-arm.json` | the desk's switch (the issue loop's S7): `{"armed": true}` lets `ops classify` label takeable bugs, `ops land` label, link, comment on, close, reopen and fail them, `ops sweep` comment on and close the logbook's stall issues and reopen one it closed as a note came in, `ops judge` read bugs through a vendor and close one whose code is gone, and `ops prs` run rounds, post replies and start fixes; written by `ops arm` alone, the owner's word on the ops host (refused to an unattended caller, to the desk's own job and on another host), `ops arm --off` from anyone there | `ops classify`, `ops land`, `ops sweep`, `ops judge`, `ops prs`, `ops arm --check` | — | not armed: every verdict and land row says what it would write, `ops prs` logs `would-round` without running a round or writing, and nothing is written |
| `lighthouse/ops-bound.json` | the bound's own switch (backlog-flow S3): `{"armed": true, "at": <when>}` lets `ops bound`'s pass move, close and label bugs, while `lighthouse/ops-arm.json` is armed too; every clock starts at `at`, which a second arming keeps; written by `ops bound --arm` alone, as `ops arm`'s is, `--off` from anyone there | `ops ingest`, `ops bound` | — | not armed: its rows say `would`, and nothing is written |
| `lighthouse/bug-bound-days` | the days whose fixes a repo's bound counts, and whose filings its line does; under 7, helm's backlog starter reads no week's count and starts no unattended bug | `ops bound` | `regatta limit` | 14; a value of the four that does not read stops the pass, and nothing moves or closes |
| `lighthouse/bug-bound-floor` | the least a repo's bound is | `ops bound` | `regatta limit` | 40 |
| `lighthouse/bug-latent-days` | the days an unseen latent bug stays open | `ops bound` | `regatta limit` | 14 |
| `lighthouse/bug-held-days` | the days an unseen held bug of importance 1 to 3 stays open; `off`: for good. A quiet recurring bug is pruned whatever its label | `ops bound` | `regatta limit` | 28 |
| `lighthouse/sweep-max` | the most logbook issues one `ops sweep` pass closes; 0 pauses it | `ops sweep` | `regatta limit` | 50; a value that is no whole number closes nothing |
| `lighthouse/judge-max` | the most bugs `ops judge` has a vendor read in any seven days, a seventh of them in a day; 0 pauses it | `ops judge` | `regatta limit` | 100; a value that is no whole number reads nothing |
| `lighthouse/ops-bots` | the GitHub Apps that file for the issue road (beacon's, deadman's), one login a line as GitHub prints it (`<app>[bot]`) | `ops ingest` | — | their issues read as a stranger's |
| `lighthouse/gated-tools` | the session-sync tool, then its front end, one per line: the tools whose ungating verbs are refused | `secrets_guard` | — | `sessionpipe`, no front end |
| `lighthouse/ff` | extra primary checkout paths, one per line, beside this host's cloned registry repos, node clone manifest, overlay, layer (`atlas/layer`) and core. Confidential paths are excluded before opening a checkout; a torn registry stops the pass. Linked worktrees, dirt outside the repo's in_place records (sync.py's `gated_dirt`; any dirt without wharf; git's untracked root-level `.merge_file_XXXXXX` merge leftovers never count, and are never deleted), an active git operation and off-primary checkouts stay put (the primary: the repo's workflow.json `main`, else origin's HEAD, else `main`); a clone with no origin, or whose origin lacks that branch, is left with no alarm | `health` | — | the discovered primaries only |
| `lighthouse/ff-sweep` | `off` disables the queue sweep's detached primary-checkout pass (also used by suites) | `dispatch-queue` | — | on |
| `lighthouse/quiet-logins` | service-login ssh aliases to quiet, one word per line; never a desktop owner's login | `quiet-account --fleet`, daily `health` | `HEALTH_QUIET=off` skips health's section | nothing to do |
| `lighthouse/kalloc-warn-gb`, `lighthouse/kalloc-alarm-gb` | the kernel-leak watch's lines, in GiB (a positive number, decimals allowed) | `health` | — | 2 and 4; a value that is no positive number is the default, and when warn is not under alarm both are (an alarm key alone must be over 2) |
| `lighthouse/procmem-warn-gb`, `lighthouse/procmem-alarm-gb` | the process-footprint watch's lines, in GiB (positive numbers, decimals allowed); macOS `top` MEM includes compressed/swapped memory. Logs the largest process, every offender in its top 20 and swap used/total; alarm and blind reads each post once, ok clears their records and warn retains the alarm. Restart advice only; Linux is quietly n/a because RSS measures something different | `health` | `HEALTH_PROCMEM=off` disables the watch | 4 and 8; invalid values use their defaults, and warn at or above alarm resets both |
| `lighthouse/design-host` | where a design start is dispatched | `design_route` | — | the hand-off stays on this Mac |
| `lighthouse/cc-prefix` | what `cc X` puts before X to make a label | `cc.zsh` | — | none: X is the label |
| `lighthouse/shares` | each scope's share, `data:<name>`, `vault:<name>` | `publish` | — | `data`, `vault` |
| `lighthouse/nas`, `lighthouse/drive` | publish's two roots: the NAS mount, the Drive's folder of shares; the NAS root is also where the deny hooks judge a path by its text and never look it up (the core's `hooks/nolookup.py`) | `publish`; `lighthouse/nas` also `secrets_guard`, `vendor_hook` and wharf's checkpoint | `PUBLISH_NAS`, `PUBLISH_DRIVE` (publish only) | that destination left out; none: refused; no `lighthouse/nas`: the hooks look up every path |
| `lighthouse/yabairc` | the yabai rc `.yabairc` links to (a link) | `tiling` | — | this module's `settings/yabairc` |
| `wharf-runs/ssh` | `<host>:<ssh alias>` per peer Mac (wharf-runs' key, read here) | `account` | — | no peer: doctor and setup stay local |
| `wharf-runs/serve-label` | the Orca serve agent's launchd label (wharf-runs' key, read here) | `health` | — | `org.regatta.orca-serve`; no such LaunchAgent on the Mac: the line is skipped |

The core's own keys are read as the core reads them: `regatta/owner` (the name in a refusal),
`regatta/projects`, `regatta/log-dir` (where the fence
writes `fence.log`); and wharf's `wharf/repos.json` (`CLAUDE_REPOS_JSON`), whose scopes' `confidential`
flag the fence reads. `install.sh --check` lists each key
found or not.

A peer is found through the core (`common.tool()`): wharf's `fork_claude_session.py`,
`worktree_allow.py`, `tend` and `sync.py`, wharf-runs' `rc-hosts`, atlas's `bulletin.py` and
`knowledge-commit`, plumb's `usage-report`, keel's `sheep` (named in a refusal). Without one, the
verb that needs it says so in one line and the rest runs (the design's G16–G18).

## The guards

`account_guard`, `secrets_guard`, `connector_guard` and `design_route` are deny hooks. `secrets_guard` imports
nothing from the core, so it guards where the core is missing too; `account_guard` and
`design_route` fail closed when the core is missing or broken (a refusal naming the repair). They
stop accidents, not intent: each header says what it does not see. A refusal of `secrets_guard`'s for a vault's folder names the
road a value goes in by: the core's `secrets paste --hand`, which hands the owner a step and never reads the value.

`scratch_allow` is a separate Bash PreToolUse hook. It answers allow only for a command it
proves stays in the current git worktree and the session's own scratch folder, which it computes
for Claude Code 2.1.339's layout (a folder named from the session id's sha256) and the older
per-project one, respecting `CLAUDE_CODE_TMPDIR`; the payload names no such folder, so a CLI that
moves it again leaves the hook silent. The proof reads the raw text by a small grammar of its own,
because the Bash tool runs zsh and a lenient tokenizer reads comments, quoted assignments, `$'…'`,
`$S:h`, `=cmd` and `<->` otherwise than the shell: plain and double-quoted words, `;`, newline,
`&&` and `|`, standalone `<`, `>` and `>>`, leading `S=`, `V=`, `SP=` or `d=` assignments of an
absolute path, and file utilities with the short options BSD and GNU read alike before their
operands (no `=` in an argument, printf `%s` and `%%` only, one unary test). The fence engine judges
every path, symlinks included. Each write uses the scratch folder in its own words or its
pipeline; an unused assignment grants nothing. An allow also skips auto mode's classifier, so no
interpreter or shell runs a script through it, rm, rmdir and mv act on scratch-folder paths only,
recursive copies (`cp -R` and `cp -r`), directory transfers, moving symlinks and directory diffs
get no answer: they can introduce links at names later segments use, or read implicit children.
File copies and moves check the implicit child of a directory destination too. Other
recursion needs every operand in the scratch folder and no option follows links, and nothing under `.git`,
`.claude` or a listed tool config (`.gemini`, `.codex`, `.mcp.json` and others), in the worktree
or the scratch folder, is an operand or an implicit copy/move target, in any letter case. The list is no wall: a
worktree file a later command runs stays writable. Plan mode and a call asking to leave the
sandbox get no answer, as do malformed input and lookup errors. It never denies or rewrites a call.
Removals must finish the command and stay outside pipelines: removing and recreating a link or
ancestor can invalidate later path checks. Copy destinations and their implicit children must
also lie inside an allowed root by their own name, since a forced copy may replace a link.
Containment uses exact resolved paths on every platform; case aliases defer to normal checks.
Protected components are checked in the original absolute pathname too, before parent symlinks
can erase them during resolution. A regular file with a second hard link gets no answer (its
bytes may be a file outside both roots, as a uv venv's cache files are on ext4), and a git root
that is the home folder or holds it is no worktree.
`sort -o` and `uniq` with an output operand meet the same per-write scratch-folder requirement.
Claude Code combines concurrent hook results with deny first, and permission deny rules still
block hook approvals ([hook contract](https://code.claude.com/docs/en/hooks#pretooluse-decision-control));
this hook requires no result from another hook. The plugin wires it on Bash only; an overlay
wires it into each login's settings through its installer, and until it does only a plugin
install runs it.
The same hook separately proves read-only chains over this session's own `tool-results/`
under the active login's config directory. It accepts `sed -n` with one quoted address-print
program (a number, `$` or `/regex/`, alone or as a range), and the measured `grep -n`, `cut -c`,
`head`, `tail`, `wc`, `cat` and blank `echo` stages, leading path variables and `LC_ALL=C sed`.
Single quotes and regex backslashes qualify only in that sed program. A space-bearing variable
must stay double-quoted. The scope registry must read, and any confidential scope owning the
repository or a folder above it withholds this allowance, as does a repo, scope entry or login
reached by the NAS root. A Remote Control session, whose transcript lies deeper, gets no answer. The session id, active login and same-repository project
slug bind each file; a supplied transcript path must agree. Only one tool-results root may
participate, with regular, singly linked files directly under it: no symlinked paths, traversal,
JSONL logs, subagent logs, redirects, copies or other writes. Nothing extends the scratch
proof's write roots or changes a deny hook.
Tests: `tests/scratch_allow.sh` (included in `tests/check.sh`).

## The judge exchange

When `wharf-runs/queue-repo` is configured, `ops judge` runs as a two-host leased exchange on `refs/regatta/judge` (`lib/ops_judge.py` and wharf-runs' `lib/judge_store.py`): the desk picks one bug per hourly pass, pins main and verifies answers; any scheduled Mac with matching clones, council's seatbelt and SSH reach to the desk reads that single standing ask and posts a minimal verdict with no words of any bug. Where `wharf-runs/queue-repo` was never configured, `ops judge` keeps standalone local reads; missing configuration after activation fails closed (exit 3).

**Callers and jobs.**
- Desk (`ops judge`, hourly via `install.sh --schedule`, `LIGHTHOUSE_DESK=1`): offers, verifies, settles and retires; never calls a local vendor in exchange mode. A standby of role `desk` exits 0; sessions and missing/mixed job markers exit 2; wrong host, closed/stale role or unreadable config exit 3.
- Mac reader (`ops judge --read`, every 10 min via `install.sh --schedule-judge-read`, `LIGHTHOUSE_JUDGE_READ=1`, `ProcessType: Standard`, no `LIGHTHOUSE_DESK`, log `ops-judge-read.log`; removed by `--remove-judge-read`): macOS only, writes no logbook and no local judge state. Never satisfies `regatta role desk --check`. Refused in any agent session or with `LIGHTHOUSE_DESK` (exit 2).
- Admission check (`ops judge --check-read`, read-only over SSH via `orca-host`'s `reach()` or locally on a Mac desk, no `judge.lock` or desk marker): asked before GitHub reads and again immediately before each vendor launch.
- Safe session reads: `ops judge --dry-run` and `ops judge --limit`.

**Switch behaviour (`ops arm` / `ops arm --off`).** Each `ops arm` writes a fresh generation under `ops-arm.lock` (`ops-arm.json`; legacy armed files remain valid by bytes until switched). `ops arm --off` writes `armed: false` immediately and waits out the bounded admission lock (`ADMIT_S`, 5 s), stopping every later admission without depending on a working ref. It does **not** stop the one turn already admitted before `--off`: council's and harness's preparation runs after `launch()`, usually seconds and several minutes at worst on a busy Mac (harness may wait 60 s for dispatch's start lock twice, with probes between), and that one turn is still counted.

**Failure table (scheduled `ops judge` and `ops judge --read`).** Exit 0 is a clean stop (not armed, cap 0, no work, for the reader a ref the desk has not created yet, lost take, day/week full, expired ask, arm generation changed, issue changed/closed/fenced/followed, proven pre-start refusal); exit 3 is an error (torn ref or unknown id, for the desk a ref lost after activation, lost/torn local state, unreachable ref/SSH/GitHub, unreadable config/role/cap/arm/dangling link, clock skew over 30 s, refused/ambiguous/contended push, unanswered started turn, missing council wall or non-macOS reader). No error falls back to a local vendor, uses a cached approval or rebuilds an empty ledger. The standalone pass keeps S28's exits: another host or a closed role is exit 2, and a disarmed desk exit 0.

**Installation, desk moves and recovery.** On the desk host, run `install.sh --schedule` and verify `regatta role desk --check`. On a Mac reader, verify SSH reachability to the desk (measure one `--check-read` round trip; `ProcessType: Standard` avoids background git throttling) and matching clones, run `install.sh --schedule-judge-read` and check `install.sh --check`; no install arms the desk. On a desk move, stop the old desk's `ops judge` job and copy `ops-judge.json` and `ops-judge.jsonl` to the successor before enabling its job. To recover from a torn ref, mismatched lease or lost ledger, turn the desk off (`ops arm --off`) and run attended `ops judge --reset` on the desk host: it replaces `refs/regatta/judge` by exact lease with a fresh `idle` paired to the ledger, charging a full week's cap if the ledger was lost or unreadable (an unreadable file is kept beside it as `ops-judge.json.lost-<time>-<id>`; a whole ledger that was never paired keeps its reads, history and owed verdicts). A first activation cut short needs none of this: the desk saves an id before it creates the ref, and its next pass finishes the pairing with the ref that names it.

**A stuck mount** (`secrets_guard`, since 2026-11-29): a wedged NAS share once left every lookup
into it asleep in the kernel, the guard's `realpath` among them, and the session waited on its hook
until a reboot. A path under `lighthouse/nas` is judged by its text and never looked up, through the
core's `hooks/nolookup.py`, which the guard loads by its path: it follows each link outside that root and stops
at the root's name, so a link that leads there is the same path. A `.env` there is refused by its name,
including when no Drive secrets folder is mounted. Write the key by its real path: a session on the share is
then known by its folder.
`vendor_hook`'s own `.git` refusal, which runs before both guards for a Codex or Antigravity write, makes the same skip,
and so does wharf's checkpoint. The guard's checks also run in a forked child under a
5-second budget: past it the parent uses literal rules and the child's completed policy snapshots, says so
on stderr and exits without filesystem discovery, fence logging or waiting for the child. A fork that fails
checks in place, unbounded, as before.
Its pure shell parser lives beside it in `hooks/secrets_shell.py`, loaded inside that budget. Two more files there
are loaded only when asked for, so a missing or broken copy costs its own rule and no other: `hooks/secrets_out.py`
(what a session inside a confidential scope may not send) and `hooks/secrets_door.py` (`fence.log`'s line and the
fence's one door).

The credential wall also closes `regatta/jev.env` and its `.jev.env.*.tmp` files in the config dir,
`discord-rig/bot.json` in the config dir and the Discord channel
plugin's `.env` under the home folder's `.claude/channels/discord` (other Claude homes and
`DISCORD_STATE_DIR` included). Neighbours such as `.env.example` and `access.json` stay open.
Interpreter code is checked as whole text, including comments, for credential paths. A discovered
credential path anywhere in that text refuses, even as a prefix of a longer filename; file tools and
shell verbs still allow neighbouring files.

The mail and comms file wall also applies inside a confidential scope: its clients, tokens,
proposed contacts and book stay closed in the anchor checkout's `.regatta` folder, including
recursive walks without an explicit path, `git clean -x/-X`, `git add -f`, `git diff --no-index`,
`git grep --no-index`, `pushd`/`env -C`, `xargs`, `<<<` here-strings, globs and macOS case
variants; Claude's own `Grep` without `glob` is allowed on the anchor root when git cleanly ignores
all custody rows and no ancestor `.ignore`/`.rgignore` negates them. The scope's
fence closes the remaining state to outsiders. A commit message may name these paths; use the rigs' and comms' verbs to read mail and work with contacts.

**Connector scopes.** `connector_guard` runs independently on `mcp__.*`. The server key is between
`mcp__` and the next `__`; a malformed MCP name is refused. Rows in `lighthouse/connectors.json`
give a server on a login to `open` or to a confidential scope. The label is the account registry's
label for the session's Claude config dir (Orca homes included). A successful lookup with no
label uses only `*`. The label is read only where a login's own row names the server: there,
malformed or unreadable accounts or Orca identity data (or, with the overlay installed, a missing
accounts file, judged at the read itself so a re-link cannot pass, or a login named there with no home
on this Mac, such as an Orca login not read back, when the session matches no login) refuses with verdict 6 rather
than fall to a wildcard row; other servers are judged by
`*`, the closed list or nothing (R10). The label's identity read is once, and the core consumes the
checked Orca snapshot; a confidential row's scope paths re-read the registry, where a tear can only
refuse. Truly absent identity files otherwise retain their unconfigured behavior; dangling links refuse.
A missing row refuses a key containing a closed fragment, without case, and prints the JSON row
to add once the owner identifies the sign-in's scope. Other unlisted servers pass.
No `open` row may name `claude_ai_*`: a connector shared across an account requires a scope.

```json
{"closed": ["slack"], "servers": {
  "*": {"plugin_example_slack": "open"},
  "acct-w": {"plugin_example_slack": "scope-w", "claude_ai_Slack": "scope-w"}
}}
```

Scope rows need a readable core registry and a confidential scope; the imported `secrets_guard`
start judgement decides inside, including project-dir and transcript proof, against a single scope
snapshot and the core's scope paths. A missing or broken core refuses scope rows; open rows still
pass. An empty set of scope paths never grants a row. A rows file that does not parse, a wrong
key shape or a dangling rows link refuses every MCP call. Both top-level keys are required;
unknown or duplicate keys are refused.
The judge has a 20-second total budget, including login and scope lookups. Scope and scratch
paths share one worktree cache; expiry emits verdict 6. The independent hook keeps its
30-second timeout and sets `onFailure: "block"` for an outer timeout or startup failure
([hook failure policy](https://code.claude.com/docs/en/hooks.md#block-the-action-when-a-hook-fails)).
Nothing reads tool arguments, keeps replies or writes a connector log.
`python3 <module>/hooks/connector_guard.py --explain SERVER [--cwd DIR] [--project-dir DIR] [--login LABEL] [--transcript PATH]`
prints JSON (`verdict`, `decision`, `reason`), exiting 0 for pass or 3 for refusal. Hook passes are
silent, refusals are PreToolUse deny JSON. Supply the hook's `transcript_path` to preserve its
start proof after changing directory outside the scope, and `--project-dir` the folder the session
started in (default `--cwd`; the caller's own `CLAUDE_PROJECT_DIR` is never read). The overlay must wire this hook in each login's settings
before it protects those sessions; the plugin's hooks.json wires installed-plugin sessions.
The guard sees local Claude Code tool calls, never Duet or claude.ai chats. A server renamed so its
key has no closed fragment needs the rig's separate address check to discover it.

**The fence** (`secrets_guard`, since 2026-10-21): a scope the registry flags `"confidential": true`
(wharf's `scopes set <scope> --confidential`) is closed to every session that started outside it
(its cwd and `CLAUDE_PROJECT_DIR` inside, or, for a Claude Code call, that project dir inside and its transcript in one of
the scope's session folders, so a `cd` out keeps a scope and a `cd` in opens none; a Codex or Antigravity call by its
session's start as vendor_hook reads it, so a `workdir` moves neither way, and with none recorded inside nothing): its checkouts and worktrees, its transcripts folder and each login's
session folder for them (`projects/<slug>/`: the session logs and the memory dir), and Claude Code's scratch
folder of each (`<tmp>/claude-<uid>/<slug>/`, a removed worktree's included), by Read, Edit,
Write, NotebookEdit, Grep, Glob and Bash. A session inside the scope reads all
of it, open scopes stay open, and each refusal adds one line (time, scope, tool, cwd, session, kind;
never the path) to `<log-dir>/fence.log`. The paths are the core's `scope_paths()`, mirrored in the stdlib, plus removed worktrees' session
and scratch folders; a scratch folder walls the scope but never makes a session inside it. A walker over
the temp folder (`find /tmp`) is refused while such a scratch folder exists, as one over the projects folder is;
`tests/hooks.sh` proves the two agree.

**The way out** (`hooks/secrets_out.py`, since 2026-12-23): a session inside a confidential scope is refused a closed
list of commands that send text out and name no file path: atlas's `bulletin.py --post` and `knowledge-commit`,
`pbcopy`, and wharf-runs' `hail` with `--text` or `--file`; each by its file name, after a `cd`, a pipe, `bash -c` or
`regatta` too. Reading forms pass, and so does a tool that runs one of them itself (`scope-pass record`). The refusal
names the way to hand work out, `pickup seed --from <scope>`. Its `fence.log` line has the kind `out`, the cwd `-` and
the tool's name; the fence's own lines say `in`, and `out?` marks text that names a listed tool, a `git push`, `gh` or a writing
`pr` and could not be read whole, whose command stands in a variable it cannot tell, or that hands a listed tool a list (`"$@"`) or a
variable set to its sending flag, which passes. It holds past the budget (without a log line), and stops accidents: a script that posts by
itself is not seen.

`git push` from inside passes only as one literal call by itself, to a remote (named, or Git's default) or a direct
address whose every push address belongs to each enclosing scope: a repo the registry names under `github`, or the
checkout's own `origin` where it names none. It is judged in the current checkout or in the one a single literal selector
names: `cd <absolute path> &&` or `GIT_DIR=<path>` in front, `-C <path>` or `--git-dir <path>`. A direct address is judged
after the login's `pushInsteadOf` and `insteadOf` rewrites; one that is also a configured remote's name, or that two
rules rewrite apart, is refused. A second selector, a variable, a wrapper or any other joined command is refused with a
hint to push by itself, a foreign address with the hand-out road. Past the budget no Git runs: only a push with no
selector and no target, or to `origin`, passes there, from a folder inside every enclosing scope. A Git query that stalls
within the budget refuses. Wharf's checkpoint judges a push on its own and still denies some of these forms.

`gh` and wharf's `pr` from inside follow the same border. What only reads passes anywhere: `gh`'s reading verbs (`view`,
`list`, `status`, `diff`, `checks`, `watch`, `download`, `repo clone`, `search`, `auth status`), a plain `gh api` GET (its fields in the URL, not by `-f`), a
GraphQL query typed out, and `pr`'s verbs that write nothing. A write passes only on repositories every enclosing scope
owns. It may name them by `-R`, a GitHub URL, `repos/<owner>/<name>` in `gh api`, or `GH_REPO=` right in front of `gh`;
both ends of an `issue transfer` count. `gh` verbs that act on no repository (`gist`, `project`, `codespace`, `ssh-key`, `copilot`,
`repo create|fork`), `--org`, `--user`, `gh repo edit --visibility` and a GraphQL mutation (use the REST form) are always
refused, as are the REST calls that fork, transfer or open a repository (`forks`, `transfer`, `generate`, `keys`,
`visibility`). A write that names no repository, wharf's `pr ready`, `merge`, `hold` and the like among them, goes by the
checkout's `origin`: the call's own folder, or that of one literal `cd <absolute-path> &&` in front. The guard follows no
shell there. Another folder change, an option of `env`, a list (`"${args[@]}"`), an `export` or any other mention of
`GH_REPO`, of a `GIT_` override or of another `HOME=` in the call refuses it, even in a comment's text, and the refusal says to name the
repository with `-R`. `GH_HOST`, a verb held in a variable and a variable the call sets to `-R …` (by a plain `NAME=` or `NAME[0]=`) refuse a named one too; a text
that only mentions `GH_HOST` goes in a file (`--body-file`). A link held in a variable is not seen: type it out.
A checkout where `gh` may pick another remote than `origin` (`gh repo set-default`, a remote named `upstream` or
`github`) needs all its GitHub remotes owned; `gh secret` and `gh variable` do not read `set-default`. `pr restack` and `pr merge`
may push, so `origin`'s push address must be owned too; where there is no remote, `pr` passes, as it then stays local. A member with no `github` name in the registry passes only
unnamed, from its own checkout. Past the budget no Git runs: a named repository is judged by the registry,
and the folder passes only without a `cd`, inside every enclosing scope.

**Every CLI, one rule set** (since 2026-10-29, the owner's D2-A in docs/codex-agy-gaps-2026-10-29.md): a Codex
or Antigravity session, hand-started or Orca's, meets `secrets_guard` and wharf's checkpoint through its own
PreToolUse hooks. `bin/vendor-hooks apply` (or `install.sh --vendor`) writes one
entry into each Codex home's `hooks.json` (`$CODEX_HOME`, `~/.codex`, each Codex row of the account registry),
named `regatta guards: secrets, checkpoint, trailer` by its `statusMessage` (what Codex's /hooks lists), and our
`regatta` key into Antigravity's `config/hooks.json`, whose key is its name; `hooks/vendor_hook.py <cli> guards`
translates the payload, runs each guard as it is, both at once, and answers once, the first deny in their order, in the
CLI's own shape. A home holding the older one-entry-per-guard shape is merged in place; `check` calls it stale. Beside them a rules pointer —
`<codex home>/AGENTS.md`, `~/.gemini/GEMINI.md` — names, never copies, what a Claude session of the same tenant
loads that may leave for another vendor: its seat's `rules/`, the `@` files every seat's CLAUDE.md loads (or the
config key `lighthouse/vendor-layer`); never a file only one seat loads, never the CLAUDE.md, never a file in atlas's
vault, and no bulletin, which prints the vault's. `secrets_guard`'s vault wall denies a Codex or Antigravity call
that reads, writes or walks the vault or runs the bulletin, unless the session's own workspace is in the vault (the owner, 2026-11-06,
after a builder session read the vault's layer files at its start). Codex runs a hook only once it is
reviewed (`codex` → /hooks, once per Mac for the one entry); `vendor-hooks check` (and `install.sh --check`) counts the entries waiting for it.
What differs, and why: wharf's worktree lock is Claude's alone (a vendor session reports no end that would free
it; checkpoint's VENDOR), and dispatch's launch-time deny list (pushes, GitHub, ssh, deploys, the queue's verbs)
is checkpoint's rule for an unattended vendor run, where Claude's own permission rules carry it for a Claude run.
GitHub parity (docs/vendor-github-parity-redo-2026-12-21.md S4): Claude sessions now run `gh` through wharf's
`gate/gh` first on PATH (put there by `dispatch` and `hooks/tool_path.py` with `GH_TOKEN=gh-gate` and
`gate/git-credential`), with wharf's `hooks/run_gh.py` keeping Claude deny rules for every verb `gh_policy` refuses
unattended plus the confidential fence. When `common.GH_GATE_FIRST` is true, checkpoint passes bare `gh` through to the
gate from one plain command or simple lines (still refusing path-qualified `gh`, `pr merge|ready`, and a gh beside a
heredoc, a substitution or `bash -c`); without the gate first on PATH checkpoint
refuses `gh`, bar a pass's one plain read. Codex's and Orca's tool shells find the gate's relay client instead (S7).
Antigravity's sandbox has no network, so its turn asks to leave it (`BypassSandbox`) for a gh call, and `vendor_hook.py`
grants that to one plain command alone whose first word is `gate/gh`'s own path, judged by the gate's policy in
remote-only mode, from a turn wharf-runs stamped remote-only (`lib/ghgate.py`). A bare `gh`, a pipe, a redirect, a second
command and a verb or flag that touches this host's files are refused there, the first with the path to use.
Antigravity keeps its login in the macOS keychain first, which no file guard reaches; its fallback files are walled. `tests/parity.sh` runs each rule on each CLI.
On Linux, `vendor-hooks apply` writes agy's hooks and `GEMINI.md` under `.gemini`
in HOME even when `GEMINI_CLI_HOME` is set: the native Linux CLI ignores that
variable. An allow or fail-open hook emits no stdout; a commit rewrite carries
an explicit `decision: allow`, because agy denies `{}` and a bare overwrite.
**Proven per build, by a person** (agy-kit S1, 2026-12-23): Antigravity's user hooks fail open, so an entry in place is
no proof that the UI honours it. `bin/agy-proof make --global` makes a scratch project whose rules and hook carry random
words, and prints three prompts for the UI; `read` then says, from what the hook logged and the files, which app and build
ran it, whether each rule and the SessionStart injection reached the answer, whether a refused edit left its file
as it was, and who a plain commit is co-authored by. `check` (0, 1 on a FAIL, 3 owed) is owed again once the app's build
changes. It is one stdlib file that runs without this checkout. `make`, `read` and `clean` refuse an unattended run.
**Before editing in the Antigravity app or IDE** (agy-kit S3, 2026-12-24), run `vendor-hooks profile --product app` (or
`ide`). It prints one row per proof: the home an app from the Dock reads, the rules pointer, a hooks file agy does not skip
with one enabled entry for every tool, the python3 the app and this shell find, both guards refusing one call each through
that entry, and `agy-proof`'s verdict on the installed build. On a `FAIL` (exit 1) close the project and use Claude. `owed`
(exit 3) means no person has seen this build obey yet, or only in a trial made while regatta's entry was off. `check` asks
less: it passes an entry its owner turned off, reads no other tool's entry and only notes a stale pointer, where `profile`
fails all three. `profile` writes nothing, so an owner's `enabled: false` stays. It does not judge whether the UI reads
`GEMINI.md`, the account signed in, the folder's scope or what may go to Google.
**Gated the moment it exists** (vendor-hooks-gated, 2026-11-07; docs/vendor-hooks-gated-2026-11-07.md): sessionpipe's entries in a
Codex or agy hooks file are keel's `sheep gate`'s to add, and a node gated at first boot, before either file existed, left
their sessions unreported. `apply` ends by reading `sheep check`: a hooks file there that reads never hooked (sheep counts
it only while a Claude dir is hooked) gets `sheep gate`, as the same user, unless the gate is refused here (no sessionpipe; no core with sheep, or one outside the projects
folder; a registry that does not read; a scope node). A failed gate that leaves an entry ungated takes sessionpipe's
entries out (`sessionpipe uninstall --keep-state`). `vendor-hooks sessions` is the read-only verdict: exit 3 and a
`FAIL` naming the file and `sheep gate`, which `bin/health`, wharf-runs' node-up verdict and `builder-host check` read;
exit 2 where it could not tell (a refusal that is a read that failed: a torn registry, a key that will not read).
A builder user is gated as any host (D1, built B): its pre-flights trust regatta's entry plus exactly sheep's gated ones.

## beacon — support: a site's contact form and its bot

Lighthouse's second job is the people who meet a business from outside: beacon answers a site's
visitors from the site's own pages (Claude Haiku, one Cloudflare Worker on the free plan) and
hands what it cannot answer to the people behind the site: the contact form files each message
as a GitHub issue, and with the `telegram` sink each form send, chat hand-off or mail to the
site's address opens a topic in the people's Telegram group (a chat hand-off files the issue only
when the visitor left an address), where their reply goes back to the visitor in the chat or by
mail. A visitor who asks the bot for a person is handed over the same way. `bin/beacon` builds, deploys and reads it; it needs `helloworld`,
whose word list scans what it builds. Its chart is `beacon/README.md`: read "What it cannot do"
and "Before the first deploy" there first. beacon's files stay in the private repo until its home
is decided: it is no Claude Code plugin, and may move to a repo of its own.

## deadman — the switch for the Macs nobody watches

A Mac that runs unattended work cannot report its own death. deadman is one Cloudflare Worker on
the free plan that each such Mac pings every few minutes; one that goes quiet past a grace becomes
a GitHub issue that mentions its owner, opened by the switch's own GitHub App and closed again by
its next ping, with a mail through Resend as the fallback when GitHub refuses. Its state is one
SQLite-backed Durable Object, a row a Mac. Its chart is `deadman/README.md`.

## Without GitHub

hookwatch pins without GitHub; its revert pull request needs it, and one line says so (nothing is
pushed, gh never runs). On a plain git origin the pin still ends by itself once origin/main carries a
fix; with no origin, `hookwatch unpin` ends it. beacon's sinks file a GitHub issue as their record:
without GitHub, leave `sink` out. deadman opens GitHub issues and needs it.
