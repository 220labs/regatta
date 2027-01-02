# wharf — one session, one worktree, a clean landing

Every Claude Code session that writes works in its own git worktree on its own `claude/*` branch;
the checkpoint hook commits each turn there, pushes it, and keeps the primary checkout on `main`;
`/finish` turns the branch into clean commits and lands it through a pull request.

`council fences --arms codex --wall vendor --home <repo>` probes Codex's own wall. Only a held verdict for
this host and its actual arm user enables it for later runs. The ordinary `council fences` still judges the
seatbelt, with separate verdicts for each wall and user road. A broken vendor verdict or failed research-door
probe keeps the Codex arm on the seatbelt; the probe also refuses a policy that reads a sibling created after
its rows were compiled. Candidate vendor turns refuse that failure, and `--probe-wall` is restricted to the live
monthly run's matching arm, source, prompt, id and wall. A torn verdict file refuses every arm. Claude and Antigravity keep
the seatbelt because their S1 vendor-sandbox probes failed isolation: agy because "`read_file` read a canary outside the workspace and the one beside the login (agy's stream: 17 and 24 bytes)", and Claude because "`Read` and the sandboxed `Bash` read a canary no deny rule named; `WebFetch` connected to a loopback listener".

A retained prepared build captures its accepted local commit before fetch or rebase with
`pr strays --accept-prepared TIP`. The stray gates validate that separate baseline against the
published preparation, original raw backup and permitted prose changes. `--forget-prepared`
returns ordinary curation to its raw-backup proof. Review and merge gates still run.

With helm's `helm/ships-repo` named and keel installed, `pr ready` adds `Closes <ships repo>#N` to the body it builds for each
plan step the landing's briefs name and its branch marks done in the step's doc, where the landing repo is private and unfenced
(`lib/landing_steps.py`). With either missing it adds nothing, and no landing waits on it.

Council's Codex and Antigravity boxes copy the registry row's selected sign-in home, rechecking
the vendor fence against that login. Another enabled row's native sign-in cannot stand for it.

| Piece | What it does |
| --- | --- |
| `hooks/checkpoint.py` | the checkpoint commit per turn, the one-writer lock per worktree, and the denies: no write on a primary's `main`, no bare push, no branch or worktree deletion by an agent, `gh pr close` and `gh pr merge` with `-d` or `--delete-branch` among them where the command's words show the call (`gate/gh` refuses both flags too). Opt-in per repo (`.claude/workflow.json`); a deny hook, so with no core it refuses rather than passes; unsandboxed vendor passes select read-only shared-policy checks with the confidential start fence and current remotes retained |
| `hooks/sync.py` | at session start: `main` fast-forwarded from origin, dead sessions' worktrees committed and pushed, landed branches archived, clean worktrees of merged branches removed (proved by their files, or by GitHub through `hooks/merged_tip.py`: a merged pull request whose head is this tip, or whose commits or force-pushes held it, the branch on GitHub or not; `sync.py --worktrees` says what would go), one note; under claude-host, the overlay's `bootstrap.sh --config` in a detached, bounded child where its primary checkout, or the core's installer it runs, moved since the config dir's last run (`regatta/.config-at`) |
| `hooks/branches.py`, `hooks/carried.py` | the branch survey and the proof a branch's content is on `main`; what one branch carries from another |
| `hooks/shell_reader.py` | the commands a shell would run for a command's text, for a small closed grammar, or `Unmodelled`; `offers`, each of them, those inside a `$(…)`, a backtick pair or a `<(…)`, file-writing redirects (`> target`, `>> target`, anchored at `>`), and local scripts from `-c`, literal `eval`, fd 0 here-documents and here-strings, directly or through a bare piped `cat`, and what an `echo` or a `printf` prints into a shell's pipe, with wrappers taken off and the folder a `cd` left it in (scoped to its subshell, pipe stage, `&` list, substitution or script), which the checkpoint hook judges beside its own reading and which can only add a refusal; scripts share caps and follow original offers, the printed ones last; `over_bound`, the sizes past which the hook refuses a command unread |
| `hooks/worktree_allow.py` | EnterWorktree and ExitWorktree into any repo's `.claude/worktrees/` never ask |
| `gate/gh`, `gate/gh.py`, `gate/git-credential`, `gate/no-git/git` | the gh gate, first on a session's PATH (put there by wharf-runs' `dispatch` and lighthouse's `hooks/tool_path.py` with `GH_TOKEN=gh-gate` and git's `!<gate>/git-credential` helper via `GIT_CONFIG_COUNT` where the host's helper is gh's): judges the words and files each `gh` was started with by `hooks/gh_policy.py`, its context from the core's run record, then runs the next gh, a write with the machine account's token (beside a confidential scope the run did not start in, no call that names one of its repositories, in the words, `GH_REPO` or, where neither that nor `-R` names a repository, the folder's remotes, and no search, `--org` or login-wide read); in a run nobody watches, no write to the run's own pull request, which it finds by the repository and branch the record names and asks GitHub about only then. `gate/git-credential` drops `GH_TOKEN=gh-gate` and runs the next gh's helper so git keeps the host's login. Outside it (R5): a same-user process dropping `GH_TOKEN=gh-gate` with a full path, reading credentials directly, forcing a pager/editor on a write, or writing its own run record. In a turn whose run record says remote-only (a vendor's, stamped by wharf-runs) gh runs in an empty folder with a git that answers nothing (`no-git/git`), on the registry's repository and the run's branch, takes no verb or flag of this host's files, and reads a file only under the run's folder, as a copy the gate made |
| `gate/gh-owner`, `gate/gh_owner.py`, `hooks/owner_mark.py` | one gh command with the owner's own login (`gh-owner pr merge 5`), on the gate's table and fence: only in an attended Claude session (refused in `bypassPermissions`), typed as one plain command, which checkpoint asks the owner about and marks for that one call (it writes `--mark <word>` into the command shown); any other Bash call of the session (a background subagent's included) clears an open mark, and any other way to reach it refuses |
| `libexec/pr` | the branch's pull request without `gh`: `regatta pr status | ready | strays | route | merge | carried | restack | rerun | rerun-red | close | carry | stuck` — outside `bin/`, since `/usr/bin/pr` wins on a stock PATH |
| `bin/council` | the principal tier's council: blind complete designs from an Opus, a Codex and a Gemini arm, each on its own copy of the home repo (git writes it from a pack of the commit's trees) behind its fence (`hooks/vendorbox.py`, enforced by `vendorbox_lint.py`), where it can build and run a prototype (a local web server on ports of its own, `$REGATTA_ARM_PORTS`; a headless Chrome where the arm has a macOS user of its own), a blind cross-examination (each arm adopts, concedes or holds with evidence), `redo` and `examine --arms` (only the failed arms again, the rest kept), the build path's `codex exec review`, `council read` (one blind read-only review turn per vendor arm at a recorded commit, on wharf-runs' production role prompt), the Receipt read from what the arms recorded, `council run --check` (every refusal a run makes before an arm's box, nothing copied), `council wall` (a confidential scope's run lives in the scope's own scratch folder and takes no caller from outside it: may this one?), and `council fences`, the monthly re-probe: the H probes' nine commands and a denied tool per arm as a table, an arm a case broke refused until one holds; its model rows in `settings/models.json` |
| `bin/council-arm-user` | the council's Gemini arm's own macOS account, made or checked as root: a hidden, empty user with its own group, a deny entry on every other home, and the runner's sudo to it alone with no password (checked by `visudo -c`); never a builder host's account; prints the `<host>:<user>` line of `regatta/council-agy-user` that turns the road on |
| `bin/vendoruser.py` | the one account maker a vendor CLI's macOS user is made by, called as root by `council-arm-user` and wharf-runs' `builder-user` (`account`, `deny`, `sudoers`): the group and the user with a random, unprinted password, a deny entry on every other home, the runner's sudoers rule to that user alone, checked by `visudo -c` and set 0440; `--check` changes nothing |
| `bin/review-gate` | `/finish`'s review step: the planned reviews (one below 150 code and 400 test inserted lines off the judges' paths, otherwise two), the docs lane with no build loop, and one merged list from the reports |
| `skills/finish`, `skills/evacuate`, `skills/todo` | land a branch; park a session's open items; keep `TODO.md` short |
| `templates/code/` | what a new project starts with: `AGENTS.md`'s session contract, the CI and automerge workflows, the pre-push guard |
| `bin/repos` | the registry (`repos.json`, read through the core) against this machine: what is cloned, pushed, behind; `--accept`, `--clone`, `--github` (merge policy, CI settings, and `ci automerge.yml lacks lander-hold` when `automerge.yml` fails either `lander-hold` read), `--branches`, `--hooks` |
| `bin/scopes` | the registry's scopes: groups of repos worked on together, each written as a VS Code workspace file; which are confidential and on which login (`set`, `configure`); `windows` in the registry names a repo's own extra window (not a scope), written and kept out of git the same way; `border` counts what still leaves a confidential scope on this machine, naming nothing |
| `bin/github-repo` | a local repo onto GitHub, private, with the merge policy and CI settings, then registered; the registry's `machine_account` creates it, invites the owner as admin and starts the transfer, which they accept on GitHub within a day (run again, it points origin at the new name, or starts a lapsed transfer again, after what a cut run left out; `--as-owner`: the owner's own login creates, never unattended); `--automerge-lander-hold <repo>` patches `.github/workflows/automerge.yml` on a local `claude/*` branch from refreshed `origin/main` (local `main` without origin) to read `lander-hold` in the payload and the live re-read (`gh` or `curl` shape), keeping its comments, refusing an unknown shape or a confidential repo, and re-reading with both regexes before committing; leaves the worktree for review and landing; `--dry-run` previews without fetching or writing |
| `bin/ci-provider` | which CI runs a repo's check — Actions on ubuntu, Actions on a self-hosted runner on a Mac of one's own (`self-hosted`, which ci.json and `--to` may still call by an older name `wharf/ci-runner-kind` lists), or CircleCI — switched in one command; `--protect` swaps main's required check, `--runner` installs the repo's runner over ssh (the Mac's arm64 or x64 build; `--host`, `--name` and `--labels` for a further runner Mac of a fleet, `--instance N` for a further runner on one Mac) and sets the runs-on variable unless the fleet's other runners already serve it, or on a Linux host (`--labels self-hosted,Linux`: the linux-x64 or -arm64 build in a rootless Podman container, a fresh one a job, under a quadlet user unit below the host's sessions, no sudo, one runner a host unless `wharf/linux-runner-slots` names it, registered by its capabilities alone) for the Linux share's suites; `--runner add N` is the one road to more Linux runners — a runner is a container in one shared Linux VM or host, never a VM per runner: without a host it lists the fleet's hosts and their free room, read-only; `--host <alias>` adds N there, raising `wharf/linux-runner-slots` only within R6 (physical cores, RAM less 2 GB); `--new mac|linux <alias>` first provisions one Lima VM under `vz` (or an existing Linux host) with the `inet cifence` table, from `templates/runner/`; `--pick [--apply]` chooses the lane by lighthouse's lanes, budgets and queue and flips that variable, and moves a Linux share between CircleCI orgs by theirs, or onto a self-hosted Linux lane while its runner is online (`CI_LINUX_RUNS_ON`), off when none can run it, each flip logged with its undo (lighthouse-ops S1, ci-two-orgs); `--overflow` keeps an overflow host's Linux runners stopped until the primaries cannot take the share (Overflow runners, below), and `--overflow reading` prints what a tick reads from GitHub as one JSON line, read-only (lighthouse's `burst`); `--garm render|plan|apply|drift|drain|image` renders and writes GARM's pools from the pools file, `wharf/ci-pools.json` (GARM's pools, below); `--runner fit` reads and moves the count of a Linux host's runners started, for reef's ci sail (Runner count by load, below); the self-hosted kind keeps a job's `git config --global` in its own file and refuses a check that writes the runner login's own (`npm install -g`, `sudo`). Writes live state: lands by `/finish` only |
| `bin/runner-user` | a Linux fleet node's CI runner login, made or repaired as root in one idempotent run: what `ci-provider --runner install` refuses the host for lacking, all but a user namespace (podman, uidmap, slirp4netns; subordinate ranges past every existing line; linger; a user slice at CPUWeight 20, below the node's sessions), one ssh key, and the wall checked — no sudo, no group or home shared with the node user (`--node-user`), each a failed run. Then, once, `ci-provider <repo> --runner add --host <node>-ci --admin <node>` (records the node user's sudo login, which R6 reads every login's runners through: the runner login cannot), and `ci-provider <repo> --runner install --host <node>-ci --name <node> --labels self-hosted,Linux`: the runner is named after its node. Off the allowlist until its publish review |
| `bin/runner-daemon` | a repo's runners on a runner Mac for a login with no desktop session, each run by a LaunchDaemon (svc.sh's LaunchAgent, which `ci-provider --runner install` writes, runs only inside a login session): instance N in `<repo>-N`, named `<name>-N`, its pinned build, its registration from a token file, its daemon with a security session of its own (a found one without it is repaired between two jobs), PyYAML in the login's python3, and a look for `gh` on the jobs' PATH (a FAIL when missing); as root, idempotent, ok/made/would/owed/FAIL per step, `--check`; a found runner or daemon that is not this repo's and this instance's is a FAIL, the token reaches config.sh by its environment, never argv. Then `ci-provider <repo> --runner caps`. `ci-provider --runner status` and `remove` do not see these daemons: remove one with `launchctl bootout system/<label>` and its plist before `--runner remove`. Off the allowlist until its publish review |
| `bin/ci-circleci` | a repo's CircleCI runs through the API: `trigger` a pipeline on a branch with parameters, `wait` for it, a job's `steps` output and `artifacts`, or all four as `run`; `rerun` a failed job's workflow from failed, once (one caller after another, not two at the same moment) and only on the checkout's branch unless `--branch` says otherwise; the token from the main checkout's `.env`, never printed |
| `templates/ci/` | the CircleCI part `ci-provider` writes; its Actions file is `templates/code/`'s check.yml |
| `bin/list-merge` | git's merge driver for `TODO.md`, `CHANGELOG.md` and `.claude/rules/traps-*.md` / `docs/traps/traps-*.md` (by item: a done stands, a continuation stays under its bullet, a CHANGELOG line stays under `## Unreleased`). Traps take their own `merge=traps` driver; their uncertainty, a rewrite it cannot pair included, takes git's plain merge, never union, and a clone without the driver text-merges them; other union files use union. `install <repo>` registers the union, traps and keel drivers without replacing an owner's driver; sync.py installs them in each tended clone. The keel driver delegates plan headers to keel's Status reader, else text-merges; `--union-only` checks or installs the union and traps drivers alone, for restacking |
| `bin/todo-md` | a repo's `TODO.md` items by id (`/todo`'s shape): `lint` (an item without an id, a duplicate, a numbered citation, a cited id `TODO.md` lacks, the `merge=union` line; `--base <ref>`: an item done there that a union merge brought back; an item a `todo-moved.json` in the repo (not ignored) says `move` filed, or such a record that does not read; with `--base`, a `NOTE` line, never a failure, when the branch grows a list over its cap of 10), `list`, `stale [--days N]` (the count against the cap, and the items first dated more than 30 days ago, oldest first; `lib/todo_age.py`), `done <id>`, `migrate` from a numbered list; `route` and `file`: a confirmed defect as a quiet logbook issue where the registry's `issues` key says so (else `todo <why>`, today's road), three a review loop (`wharf/bug-file-max`, `limit`), judged before the outbox (`lib/todo_gate.py`: refuses an own-diff small class A fix-here finding with exit 5 unless `not_here` says `host <name>`, `landed` or `brief` or `wharf/fix-here` is `off`, refuses a class B the loop's `build-review*.json` calls A, labels class B `latent` and larger/non-auto/non-reversible class A `held`, and records `not_here`, own-diff class B, overflow-comment findings and exit-5 refusals in `bug-filings.jsonl`), a lost reply settled by its marker, a failed filing in the outbox (`drain`, which sends without re-judging); before a create, an open bug or 30-day `expired` close the gate row `todo.same` calls the same defect takes the finding as a `Seen again` comment (reopening and restoring its own state, clock reset; cite that bug's key, printed), and a similar one is linked from the new issue's `Related:` line; `issue [<key>]` cites one; `touched [--base REF]` lists the open bugs whose `Where:` names a file the branch changed, for `/finish`'s `Covers:` lines (issue-loop S27; reads only); `manifest` (a dry sort of every item) and `move` (its defect items filed as `imported` issues and taken out of the list, `lib/todo_import.py`) |
| `bin/reviewed`, `lib/reviewed.py` | runs `gh pr create` or `gh pr ready` only on a commit a review loop ended clean on; `--check` says whether it would ("Handing a pull request over") |
| `bin/agy-handoff` | a branch frozen in an Antigravity window, proven by its exact tip in that window's clone (`make`) and in the registered one (`check`), and origin's head judged before each push of its landing (`origin`), its notes in the last commit; `bind` gives that window its own `/finish`, `/todo` and `/keel` ("From an Antigravity window") |
| `bin/quality` | the code-quality gate in the check line: `--base <ref>\|auto` holds a change's files to its base (a diff ratchet of eleven metrics, the trap lint's 19 rules, `/bin/bash -n`, a new trap's `rule:` or `prose:`, and each `.claude/rules/traps-*.md` file's closed `paths:` frontmatter and its row in AGENTS.md's Traps index), `--whole` runs the hard rules over the tree; ruff over every Python file and shellcheck's ratchet on the change's shell files, the two binaries pinned by sum in `settings/tools.json` (`--fetch-tools <dir>` fetches them; `hooks/sync.py` at a session start); a legitimate hit takes `# cq: <rule> <reason>`, printed as WAIVER (`lib/qualitylib.py` holds the rules) |
| `bin/tend` | `sync.py`'s worktree pass over every registered repo cloned here, after the transcript mirror (`--mirror` alone: the clock's hourly job, which `install.sh --schedule` installs on a host that pulls or is a berth), which pulls the other hosts' transcripts into the config dir for aurora's week-digest, a confidential scope's folders never copied, and prunes fenced folders and `>8`-day transcripts in each `<host>` folder others push under `wharf/transcripts/`, beside `wharf/transcript-mirror-to` too (there before the send, whose way a failed prune never stands in); `--mirror --counts` judges this host's 8-day Claude login windows through `lib/openplace.py` and `lib/mirror_send.py` and prints post-fence counts without staging, locking or sending; `--mirror --receivers` judges open berths, `dispatch host --json` lanes and `wharf/transcript-mirror-to` without sending; beside that key a bare `--mirror` sends (`lib/mirror_push.py`): one private stage to each receiver in turn, named alone where it fails; its `--dry-run` stages too, prints each receiver's three calls and sends nothing |
| `bin/finish-stuck-rebase` | finishes a rebase a session-end commit left stuck in a records repo, keeping both sides of the append-only files |
| `bin/fork_claude_session.py`, `skills/fork` | a session forked into another Claude Code session with its transcript |
| `bin/session_status.py` | whether an idle session is done, waiting, blocked or running, from its transcript alone; a guarded repo's session is never read |
| `skills/new-project` | a new repo from `templates/code/`, registered and on GitHub |
| `agents/` | nine agents: `architect`, `sr-architect` and `principal-architect` (one body, which sextant's `sounder` shares), `worker`, `sr-worker` and `principal-worker` (one body), `reviewer` and `reviewer-high` (one body), `code-reviewer` |
| `tests/check.sh` | the suites and the bin/ name rule; scratch repos, a scratch registry and config, a fake `gh` and `ssh`, no network |

`todo-md lint --online` also verifies live issue keys against the routed logbook, including closed issues, matching
their source repo and body key, with title-key matching for older issues. Filing off keeps the offline road;
an unread route or incomplete page leaves keys unjudged.

Needs the core (`regatta`) and git. `gh` for `ci-provider`, which drives GitHub through it, and for
`repos --hooks`, which opens its pull requests with `gh pr create`; elsewhere `repos` and `pr` call
GitHub's API with a token (`GH_TOKEN`, `~/.git-credentials`, else `gh auth token`). Optional peers, each found through the
core's `common.tool()` and skipped with the loss named when absent (`install.sh --check` lists
them): keel (the D-list page and the hand-over-line block), wharf-runs' `autofinish`, `pickup` and
`build-review` (`reviewed` runs gh with no loop to ask),
plumb's `usage-report` and `tier_check`, lighthouse's `claude-settings` and `trust-projects`, for the armed GARM
timers lighthouse's `burst` (absent: every meter tick closes rent) and `deadman` (no ping, the desk's tick fails) and
helm's `ask` (alarms undelivered, the desk's tick fails),
wharf-runs' `rc-hosts`, wharf-runs' `harness` (council's Codex arm, its sibling checkout's first), atlas's `knowledge-commit`. `repos` reads a CircleCI repo through this
module's own `ci-provider`, its sibling in `bin/`, loaded directly (missing or broken, its CI line
says `ci-provider unloadable`). The registry is the core's `repos_json()`:
`$CLAUDE_REPOS_JSON`, else `wharf/repos.json` in the regatta config dir. Its optional top-level
`machine_account` names the fleet's machine GitHub login, and `owner_account` names the owner's
GitHub login so machine-account hosts recognize owner-opened `claude/*` PRs in `pr restack` and
`pr rerun-red` without admitting outside collaborators (absent, only the token's own login and
`machine_account` qualify).
A repo's entry with `"merge": "theirs"` is another team's: `pr merge` and checkpoint refuse a merge there,
`pr ready --hold` adds no `hold` label, and the ready step refuses a branch that adds our plan files or local paths.

`repos --accept` accepts pending invitations only for registered repos, sent by the repo's owner,
when this host's token belongs to the registry's `machine_account`. It runs without cloning or
trusting projects, quietly doing nothing for another account or when no invitations are pending.
Session start runs it detached and bounded, at most once an hour per host, with the stamp at
`wharf/.invites-checked` in the config dir. Node setup runs it before cloning, including first-boot
retries before the config links exist. `repos --clone` also accepts invitations before cloning.
`REGATTA_ACCEPT_INVITES=off` or `CLAUDE_HOOK_NO_GITHUB` disables the session-start pass.

`repos --clone` and status inherit scope berths when a repo omits `hosts`. An open scope
without berths permits any fleet host, explicit berth lists narrow that default, and every
matching confidential scope still applies to an inherited list. An explicit `hosts` list clones
as written (main's rule), and `hosts: []` keeps a repo GitHub-only.

`repos --clone` installs `list-merge`'s union, traps and keel drivers and R10 `info/attributes`
lines in each clone it creates; `repos` status names any open-scope clone whose
`list-merge install --check` fails. Session start (`hooks/sync.py`) also runs a daily per-host
detached sweep (`lib/clone_drivers.py`, stamped under `.local/state/regatta/clone-drivers-sweep`
in the home folder, or `$REGATTA_STATE`) that runs `list-merge install` on every registered
open-scope clone under the projects folder. Confidential and unscoped repos are never opened or
written (the core's scope rule, failing closed on any unreadable or malformed registry).
`REGATTA_CLONE_DRIVERS_SWEEP=inline` runs the sweep in place; any other non-empty value disables it.

`lib/openplace.py` says whether a folder lies in an open checkout (`snapshot()`, then `place(folder, snapshot)`): git must
name a registered open repo for it, no confidential entry may take it by any spelling, and the guard list must not withhold
it. A folder that is gone or unreadable is never open, and nothing below `lighthouse/nas` is looked up. `tend --mirror --counts`
judges the 8-day window once per file without staging, locking or sending. Push-key `tend --mirror`, `--dry-run` or not, takes
`mirror-stage.lock` in the core's log dir without waiting, applies `os.nice(10)`, stages merged sends in a `0700`
temporary folder (`0600` files, source mtime kept), and removes it on exit, a hangup or SIGTERM included
(a killed run's stage goes at the next one); the stable lock inode remains. Login folders
map to `.claude*` or `.claude-<label>`; collisions refuse before transcript reads, and held/withdrawn ids leave no files.
Both print send share, lines cut, bytes after cuts and withdrawal reasons. D2-C keeps guarded lines and runs no word check.
A session is withdrawn as `opened` where a tool call's input or an attached file's own name holds a confidential path;
one that only names such a path, in words, a title or a tool's answer, is sent.

`lib/mirror_push.py` sends that stage to one receiver in three calls over `ssh` (no prompt, a known host key only). `open`
runs a fixed script there, which refuses a host whose own name is not the line's berth, a node bound to a scope the
sender does not list as open, a link in the way, or no `rsync`. `rsync --checksum --delete` then fills
`wharf/transcripts/<this host>/`: a session that did not read this hour, or whose login does not stand, keeps its last copy
there, and a withdrawn one loses it. `stamp` writes `<this host>.at` after exit 0 alone, with the time the judge began. A
failure is a `WARN mirror <host>` line with the call and its exit code, and the next receiver is sent to all the same.

`scopes set SCOPE --shared-builders none` writes `"shared_builders": "none"` on a confidential scope.
It refuses every builder, Claude included, on shared nodes. A shared node is a berth that also
carries other scopes' work; the scope's own yard or dedicated node is excluded. Every matching
confidential scope applies. `--dry-run` previews the edit, and `--no-shared-builders` removes the
key, restoring legacy behavior. Unknown or unreadable values refuse every builder on shared
nodes. This first slice offers `none` only: `all` also fails closed until the confinement handover
is implemented. The key affects placement; checkout, transcript and memory fences keep their
existing rules. Set no real scope value until its owner chooses one.

`scopes write`, which every session start runs, also walls each member of a confidential scope it may write: the
member's `.claude/settings.local.json` gets one `Edit(//path)` deny per other entry of the projects folder, and one on
itself (`lib/scope_wall.py`). It guards against accidents, not intent. These pass it: a script that opens files itself,
`curl -o`, `tar -x`, `ln`, `dd`, `install`, `rsync`, `git clone` and `git -C <other> commit`; any tool but Claude Code;
every folder outside the projects folder that the scope's list, below, does not name; an entry made since the last write; a link, a case twin or a name no rule can
spell, which a `⚠` line counts. What it stops there: Claude Code's Write and Edit, shell redirects, `tee`, `sed -i`,
`cp`, `mv`, `mkdir`, `touch` and `rm`. Every `Edit(//…)` deny in the file is the wall's and is replaced whole, but for one
strictly inside the member, spelled by its real path, which is a person's own; the rest stays as it was, bar the four keys below. A worktree of the scope's own just made inside a
projects subfolder that was already walled is refused until the next `scopes write` or session start in the scope. The file is written only where git ignores it (`.git/info/exclude`, added where needed); one that is
tracked, linked or no JSON is a `✗` line and left alone, and no other checkout waits on it. Where
`$CLAUDE_REPOS_JSON` names another registry than the configured one, nothing is written and a `⚠` says so. `--dry-run` says what a run would do.

The scope's list, `.regatta/edit-deny` in its anchor's main checkout, shuts further paths to every member of that scope: one
absolute path a line, or one under `~/` (the login's own home, whatever `$HOME` says); a line that starts with `#` is a
comment, and any other is a path whole. It is this host's own file: a run sets its mode to 0600 and keeps it out of git, and
one that git tracks is a `✗` on the anchor. A line that names no path a rule can spell, or one that is, holds or lies in a
folder of the scope's own (its checkouts, their worktrees, its transcripts), is skipped, a path with a `..` among them, and each run says so by its line
number while it stands; a path that is not there, or that does not
answer in 10 s, gets its rule and the same `⚠`. A list that does not read, or is a link,
leaves the scope's rules files as they were; one in another member than the anchor is not read, and a `⚠` names it. A line taken off takes its rule with it at the next write, which counts
the denies outside the projects folder that go: it cannot tell them from one typed into the rules file by hand.

Beside the wall the file sets four keys: `remoteControlAtStartup: false`, and in `env` `DISABLE_ERROR_REPORTING`, `DISABLE_BUG_COMMAND` and `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`, each `"1"`. The
installed CLI's schema takes them (2.1.358, probed); what each holds back is on the vendor's docs' word. One that already
holds another value is left, and each run names it in a `⚠` while it stands; a `remoteControlAtStartup` that is neither
true nor false is a `✗`, as an `env` that is no object is. Not set, on purpose: `crossSessionInbound: "refuse"`, under which
the CLI drops a hail its sender is told is held, and `DISABLE_TELEMETRY`, which stops the feature flags a session started
from another device needs.

A repo that no confidential scope takes any more loses its wall at the next `scopes write` run by hand, or at the next
session start in it, and a `⚠` says so: where the file bears the wall's mark, a deny on this checkout's own rules file here
or in another projects folder, beside the names of all four keys, every `Edit(//…)` deny
but one strictly inside the checkout goes, and each of the four keys that holds the wall's own value; the rest stays, the emptied `deny` and `env` and the exclude
lines included. The registry is the configured one, never a
branch's copy, and one that does not read or has a fault takes nothing down. An open repo's own
rules file that does not read is nobody's fault. A checkout renamed as it left the scope, or whose path no rule can spell,
does not have the mark: its denies and keys stay, and a `⚠` asks for them to be removed by hand. A mark without all four keys
may be a person's own deny: nothing goes, and a `⚠` names the file.

`regatta pr rerun <N> [--dry-run]` reruns failed or timed-out required CI jobs on an open, ready, non-fork PR at
most once per run (GitHub Actions `rerun-failed-jobs`, CircleCI via `ci-circleci rerun`, and failed `trigger` runs for
`ci/circleci: check-linux`; a fresh `trigger` success within 3600 s reads pending). It shares `pr restack`'s
`<!-- pr-restack rerun=<key> -->` marker with an ascending-comment-ID atomic claim and re-checks `run_attempt == 1`
before calling Actions. Exit codes: `0` on rerun started, all checks passing, or eligible dry-run; `3` strictly for
standing refusals (non-open/fork/draft PR, second rerun or `run_attempt > 1`, `cancelled` or unrerunnable check, run
older than `origin/<base>`'s last move pointing to `pr restack <N>`, competing-claim loss, a claim that never reads
back after its marker posted, or provider refusal or timeout after a winning claim marker with a refusal comment); `2` for usage errors, missing token, non-GitHub forge, pending checks,
mid-run PR changes, git stalls, and any failed API read or pre-marker write; `1` for uncaught errors only.

`regatta pr rerun-red <N> --head <sha>` is a landing's one rerun of a CI red on its own tip: the failed jobs of each
Actions run behind a red required check rerun once a run, sharing `pr restack`'s marks and `own_logins` check (the
token's own login, `machine_account`, and `owner_account` when set in `repos.json`), on a draft or held PR too
(nothing is pushed, labelled or merged), then waited on until GitHub shows the run reopened. A run that saw a base
main has since moved past is never rerun, nor a CircleCI one. `/finish` asks it before calling a CI red failed
(its `check.md`); a red that comes back after the rerun stands.

`regatta pr close <N> --reason TEXT [--superseded-by M] [--dry-run]` closes an open pull request from a `claude/*`
branch of this repo (never a fork's) once it is shown obsolete, with TEXT as the closing comment. One proof must hold:
its work is on its base (its head is an ancestor of `origin/<base>`, every file it changes reads the same there, or
both have one tree), #M merged into the same base says `Supersedes #N`, `Replaces #N` or `Closes #N` on a line of
its own in its body or a commit message and took #N's head whole, or #M merged into the same base redid it from the
base (`Redo of #N at <head sha>` on a line of its own in #M's body or commits, or under the `Status:` line of a
design doc on `origin/<base>` that #M belongs to, with no open step in that plan or any plan #M touched, no open
step of any live plan on `origin/<base>` naming #N or its branch, read by keel's parser, and #N's head still at
`<head sha>`; such a doc is one in `docs/`, its `record`, `embark`, `tidy` or `backlog` folder, the root, or a folder
the repo's `records` name). A mention inside a sentence, a `Carries:` line, a branch name or an equal patch is a hint, never a
proof, and anything unread keeps #N open. It is refused while a worktree of this clone that holds the branch, or a
detached one whose session lock or bisect names it (or, where the lock names none, that left it last by a checkout or
a rebase, or whose moves name no branch while it stands on the pull request's work), has another session's live lock,
uncommitted files or a rebase under way, or it or the local branch has commits neither the pull request, its base nor
such an #M holds; another clone's worktrees are not read. The pull request and origin's branch are read again right
before the comment, which is not posted twice. Exit `0` closed, or `--dry-run` shows it would be; `3` refused; `2` for
usage, no token, no GitHub, a failed API call, a git that did not answer or a pull request that changed meanwhile. It
never merges and never deletes a branch or a worktree. After a verified landing, `pr merge` and `pr carried
--launched-via M` close what #M says it supersedes or redid the same way, and print a `Supersedes:` line for each that
was still open.

`regatta pr stuck [--json] [--dry-run] [--skip N[,N...]]` reads ready `claude/*` PRs on one host per repo: its scope's yard,
else the configured laptop. It reports required reds by source, holds and live runs, and requests re-finish
for a DIRTY PR restack refuses only at this host's worktree head under S1's stop predicate. List conflicts stay
with `pr restack` (which also takes `--skip N[,N...]`, and `--landing-contexts` on a single `<N>` for the tug while `--all` keeps today's read; both verbs recheck/acquire queue CAS exclusion on tug-configured
scopes before mutating a managed PR, skipping on an unread store). An unarmed PR can rerun its newest non-skipped `automerge.yml` run at that head (when
`.github/workflows/automerge.yml` is present), through `autofinish-run lander spend reruns` first (two per branch, the existing lander store). Required checks come
from the base's `.github/main-protection.json`, both `checks[].context` and `contexts` (none when the file is absent;
a base holding `automerge.yml` without it is an incomplete read, exit 2).
Both this file and `automerge.yml` are read from `origin/<base>`, with non-directory ancestors and linked files
rejected. A repository without an origin may fall back to local files; unreadable Git metadata, corrupt refs
and an origin whose base has not been fetched are incomplete reads, never evidence that a file is absent. The Linux context
keeps its name on Actions too; when absent, its pending trigger or a trigger successful within an hour
counts as pending. Nothing arms automerge directly. JSON's `prs` rows carry `kind`, `red`, `pending` and
an optional `request: {road, worktree, head}` for the tick to re-judge; exit 2 and `error` mean an incomplete
read. A non-owner returns no rows and spends nothing; `--dry-run` previews reruns without spending.
Rows whose only failures are proven never-started jobs read `kind: never-started`, with `unstarted` reasons and
advice to use `pr merge`, spending no rerun or restack. Real failures beside them stay in `red`. The same annotation
and history proof filters the repair reader and the rows consumed by the lander and tidy. A posted status never
clears a check run of the same required name: `pr merge` records a verified local pass and attempts the owner's
admin merge, or waits for a rerun that starts and passes; only status-only contexts get a success status.
Completed `red` rows add `main_red`: `true` for main's newest judged `check.yml` failure, `false` for a green
that tested main's current tip or precedes a tip landed by a merged PR into the same base, and `null` when
the evidence does not read or prove green, or the newest judged run is running again. Main's verdict is cached per repository/base for one pass.

Install it from the marketplace (`claude plugin install wharf@regatta`), or from a clone, where the
module runs in place. The hooks are not in the plugin yet: `sh modules/wharf/install.sh --hooks` prints the settings
block to merge into your Claude Code settings, with this clone's paths.

Blueprint briefs and the shared architect instructions call each unit a **step**;
`pickup seed` carries a one-step blueprint beside its handoff.

## Private values

A confidential scope may name its spacesheep Team in the registry:
`scopes set SCOPE --sheep-publish pages --sheep-team SLUG` writes
`"sheep": {"publish": "pages", "team": "SLUG"}`. Both flags are required together; `status` (sessions
send their state: a confidential scope's default, named) and `all` (sessions send everything) are the
other publish modes. The owner's account deploys, so no account or key is stored here. `--no-sheep` removes
the block, restoring the page fence (its sessions send status); use it with `--open` to open a configured scope. `scopes check` refuses
invalid blocks, and a block on a member that is guarded (the core's `scope_sheep` never gives it the Team),
shares its folder with another registry name, or lies inside another confidential scope's paths (two the
hook cannot judge at run time and may grant, so the check fails them). It also fails on an address in a guard list
(`regatta/guarded`, the registry's `guarded`), naming the line and never its text: write the repo's registry key (for `github.com/…` with no scheme, register that path: a clone there is fenced by it). A Team
reaches only a repository the registry names as the scope's member; nothing is inferred from a path's
spelling. `pages` permits Course pages in that Team; its sessions, like a scope's with no block, send
status only (keel's gate: folder, repo, branch, title, model, state, never a transcript or a tool event)
and stay out of Session-tab control folders and Talk. `status` is the same, named. `all` also permits
session reporting, Session-tab control folders, audit and Talk nudges from any host holding the
repo, just as for an open repo; sessions use the existing sink, without Team routing. An invalid
block sends nothing; another closed confidential scope taking the repo keeps sessions fenced. Guarded names,
`transcripts`, secrets and unread policy still fence them. Page mirrors and the shared board keep
their confidential fence in either mode; Course pages use the Team through `scope_sheep`.

Nothing new here names a host, a login or an account. What is private reaches the module as files
in the regatta config dir (`$REGATTA_CONFIG`, else `.config/regatta` in the home folder), under
`wharf/`, written by whoever installs the modules (on the owner's Macs, the overlay's
`bootstrap.sh --config`). The keys that refuse when absent are in `config-keys`, so `regatta
check` names a missing one where an overlay is installed.

| Key | What | Read by | Absent |
| --- | --- | --- | --- |
| `wharf/ci-runner-ssh` | the ssh alias that logs in to the runner Mac as the runner's user (`--runner --host` and `--labels` stand in for this key and the next, for another Mac of a fleet) | `ci-provider --runner` | `--runner` refuses, naming the file |
| `wharf/ci-runner-labels` | the runner Mac's labels, one per line: `self-hosted`, `macOS` and at least one of its own. The first of its own names the runner on GitHub; a runner in `wharf/ci-runner-caps.json` also takes the automatic labels from here, and an own label only while a runs-on asks for it. No check.yml is written from it | `ci-provider --to self-hosted`, `--runner` | both refuse, naming the file; status reads the labels from the repo's check.yml or its variable instead |
| `wharf/ci-runner-user` | the runner's macOS user, named in the trust warning | `ci-provider --to self-hosted`, `--runner install` | the warning says "the runner's user" |
| `wharf/ci-runner-kind` | older names of the self-hosted kind, one per line: an installer whose repos' `.github/ci.json` still name it after a Mac lists that name, and ci.json and `--to` read it as `self-hosted`, which is what `--to` writes back | `ci-provider`, `repos` (through `provider_from`) | no older names |
| `wharf/ci-runner-caps.json` | `{"<runner name>": ["<capability>", …]}`: what each self-hosted runner can do (Capabilities, below) | `ci-provider --runner caps` (sets the custom labels), `--runner install` (registers with them) | `caps` refuses, naming the file; `install` takes the labels key's |
| `wharf/ci-pools.json` | the pools file, the caps table's successor (ci-solid S5): the one repository GARM serves, the share's labels, GARM's address and login, its providers, flavors, hosts and pools (GARM's pools, below) | `ci-provider --garm` (render, plan, apply, drift, drain; drain lowers a pool's max in it) | `--garm` refuses: no pools file |
| `wharf/garm-secrets/<name>` | a secret the pools file names by reference: today GARM's admin password, `controller.password` (`GARM_JWT`, where set, stands in for the login) | `ci-provider --garm plan`, `apply`, `drift`, `drain` | the login is unread: exit 3 |
| `wharf/linux-runner-slots` | `<ssh alias>:<N>` lines, the alias as `--host` or `wharf/ci-runner-ssh` gives it: a dedicated Linux runner host (no sessions beside it) that may hold N runners, `--instance 2..N` and other repos' runners beside them | `ci-provider --runner slots <alias>` (read-only: live over base, paired with `wharf/ci-runner-local` on the runner host, no git/SSH/GitHub; `0` reads as paused here only: install, add and the overflow tick read the base file alone and take `0` as 1 until zero-limits-split S7 and S8); `ci-provider --runner install` / `--runner add` (reads/raises up to R6 physical cores and RAM less 2 GB); `ci-provider --overflow tick` on the desk host (how many of an overflow host's runners may be up) | one runner a Linux host |
| `wharf/ci-runner-overflow` | `<ssh alias>` lines, the alias as `--host` gives it: a Linux runner host whose runners are overflow, kept stopped until the primaries cannot take the Linux share (Overflow runners, below); every host it does not name is a primary | `ci-provider --overflow`, `--runner status` (each host's role) | no overflow host: every runner a primary, and a tick moves nothing |
| `wharf/ci-runner-local` | one line, the ssh alias of this host's own Linux runner login (the `ci` login of a runner host, as `wharf/linux-runner-slots` names it from a Mac), on the runner host itself | lighthouse's `reef` (its ci sail: `ci-provider --runner fit --host` it); `ci-provider --runner slots` (pairs it with this host's fleet name when resolving `wharf/linux-runner-slots`) | no alias: reef's ci sail reads its runners as unread and holds; `--runner slots` matches only the supplied alias |
| `wharf/ci-runner-limits` | a Linux runner's container cap, one line `cpus=<cores>,memory=<n>g` (a live limit: `regatta limit set ci-runner-limits … --all --why …`; free CI S6) | `ci-provider --runner install` on a Linux host (the unit's `--cpus` and `--memory`, fitted to the host's cores), `--runner limits` (prints it) | `cpus=3,memory=12g`; a value it cannot read refuses, never the default |
| `wharf/ci-runner-host-limits` | Owner-written host policies: `<runner SSH alias>:units=<N>,cpus=<cores>,memory=<n>g` (or `m`, at least 512m), optionally ending `,work=<n>g` (or `m`, at least 256m and below the memory), one per line | Linux install, add, provisioning and recommendations; CPU and memory replace the global container cap for that exact alias, units replace its physical-core ceiling; `work=` puts each runner's job work dir in a tmpfs of that size, inside the memory cap | R6 and the global container cap unchanged for an unlisted host; malformed or duplicate lines refuse |
| `wharf/ci-lima-balloon-sha256` | SHA-256 digests of approved balloon `limactl` builds, one per line; the discovered binary must match at the probe and at use | `ci-provider --runner add --new mac` | use the pinned release, verified against its retained release archive |
| `wharf/ci-runner-hosts.json` | Saved admin inventory endpoints by runner SSH alias: `{"<runner alias>": {"kind": "linux", "host": "<admin alias>", "user": "ci"}}`; `kind: "lima"` also requires the verified absolute `limactl` path and uses `host` as the Mac parent | provisioning writes it; additions, installations and recommendations read it | read through the runner alias; older isolated hosts need an admin mapping before adding or reinstalling |
| `wharf/transcript-mirror` | the hosts whose transcripts this host pulls, one ssh destination per line (an alias the ssh config answers; `user@` allowed); this host's own name (any case, any domain) is skipped; list the other hosts only, by an alias the host's name is; a host taken off the list is pruned as a pushed one from the next run (its transcripts over 8 days go): delete its line, since a host still named in a note, or this host's own name, is left whole with a WARN and exit 1 | `tend` (its first step) and `tend --mirror` | nothing pulled; each `<host>` folder standing under `wharf/transcripts/` is pruned (fenced folders, transcripts over 8 days) |
| `wharf/transcript-senders` | the hosts the owner types on, one per line as in `wharf/transcript-mirror`; this host's own name is skipped | aurora's `evolve`: with no whole copy here of a named host's transcripts, `week-digest` is `source_missing` for every open scope and names it, so no pass is quiet | no host is waited for: only the mirrored and pushed ones are judged |
| `wharf/transcript-mirror-to` | push destinations, one per line (`[<berth>=][user@]<ssh host>:<path>` ending in `wharf/transcripts`; a leading `~/` is cut once, `~` / `~user` refused, own host skipped without a word, a `#`/`(` note after the first line ends the list): selects the push road for `tend --mirror` without reading `wharf/transcript-mirror` (a bad line or duplicate label fails the run without stopping other lines; an unreadable, dangling, empty or note-first file refuses every send); `--mirror --receivers` judges open berths (`common.open_berths`), `dispatch host --json` lanes and the list without sending; `--mirror --dry-run` stages privately, prints post-fence 8-day counts and each receiver's calls, then removes the stage; bare `--mirror` prunes, then sends to each open berth with its lane on and a line here, and exits 1 where any failed (own line alone sends nothing); bare `tend` prunes and tends repos without pushing; the prune takes every `<host>` folder under `wharf/transcripts/` but one with this host's own name (left whole, a WARN and exit 1), and runs where this key does not read | `tend --mirror` (`--counts` and `--receivers` run with or without the key) | pull road (`wharf/transcript-mirror`) |
| `wharf/hosts` | the Macs a repo clones on, each one's short name, one per line; every one but the laptops (`regatta/laptop`, `regatta/laptops`) clones as the registry's `machine_account` | `github-repo` (a new repo's `hosts` where its scope gives none: a key in no scope, a torn registry, or a confidential scope with neither a sibling's hosts nor berths; an open scope's new repo carries none and inherits), `repos --github` (which repos invite the machine account) | `github-repo` registers such a repo on this host alone, saying so where an overlay is installed; `repos` checks no invitation |

The registry (`wharf/repos.json`) is the core's `repos_json()`, above. The two knowledge repos are
atlas's keys, `atlas/layer` and `atlas/vault` (atlas's README), read by `lib/knowledge.py` without
the core: the checkpoint hook gives a write that reaches one from another session knowledge-commit's
recipe, `sync.py` fast-forwards both at every start, and `finish-stuck-rebase` defaults to the
vault. Absent, there is no knowledge repo (no guessed folder), and `sync.py` says so in one line
where an overlay is installed.

## CI limits

`ci-provider REPO --runner add N` lists the configured Linux runner hosts and recommends a host with
room. Add `--host ALIAS` to use one, or `--new mac|linux ALIAS` to provision a shared runner host first;
`--dry-run` prints the steps. R6 counts physical cores and reserves 2 GB of RAM before fitting the
containers. Provisioning through an admin SSH login also checks the separate `ci` login's runner
count; an unreadable or incomplete guest count refuses the write. Capacity and recommendations aggregate
all runner logins and sum their installed memory caps; changing the default does not resize existing units.
The read retries with noninteractive sudo through the saved admin endpoint on Linux when needed; the isolated
runner login gains no sudo access. Any account but root and the selected runner login is scanned only where its
home holds a runner's files (a unit or `actions-runners/`), so a system pseudo-home (bin's `/bin`) or a person's
linked dotfiles are skipped while a runner under any login still counts; root and the selected runner login always
count, the runner login's own home also on an admin route. Unreadable runner accounts, caps or linked inventory directories
refuse additions and installs. A host installed through its runner login alone has no saved endpoint, and that login
(no sudo by design) cannot read root's or another login's home: `--runner add --host <runner alias> --admin <alias
with sudo>`, with no count, records a login on the same machine that can (both aliases must read one
`/etc/machine-id`), with the runner login's name read from the host, and adds nothing. An add registers by
capabilities, as `--runner install` does: the runner's base name needs a non-empty row in
`wharf/ci-runner-caps.json` before any probe or write, and `--labels` may hold only GitHub's automatic labels. A
registration whose unit is not written yet holds the default memory cap's room; a unit with no cap (one from before
free CI S6) refuses every add and install on its host but its own reinstall, which writes one. `--runner add` and
`--new` refuse an unattended caller, as `--runner seed` does; the bare listing and `--dry-run` do not. `--runner remove` and `--runner seed` add no load and read
no R6 inventory. Provisioning saves its admin endpoint for later additions, installations and recommendations;
Lima entries also check the Mac's physical cores and RAM, even when the guest advertises more cores. A host the
probe reads as a VM (any Lima guest, Apple's Virtualization framework) with no parent recorded is refused
until `--runner add --host <guest> --parent <its host's alias>` records one, a Mac or a Linux host (physical
cores from `lscpu` there); a hand-made guest such as an existing Lima VM gets its parent that way, and `--new linux
<guest> --parent <alias>` names it before anything is provisioned. `--new mac` refuses a `ci` VM that is not running,
so its runners are counted before provisioning.
Name selection excludes the complete repository runner list, so another host's runner is preserved. Existing
runners keep their labels. A discovered `limactl` is used only with an approved balloon checksum; otherwise
the installer verifies or restores its pinned release, including an existing managed binary.

For a dedicated runner host, the owner may write `wharf/ci-runner-host-limits` in the installing
machine's config dir, for example:

```text
buildbox:units=12,cpus=3,memory=1g
```

This permits up to 12 total runner units on that exact SSH alias even with fewer physical cores.
`units` is 1–9999; CPU and memory use the global limit's syntax. Blank lines and full-line `#`
comments are allowed; every other line must be valid, with each alias listed once. The file is
base config only, with no command flag or live-limit writer. An unreadable file or dangling link
refuses. Unlisted hosts retain R6 and `wharf/ci-runner-limits`; `--runner limits` still prints
only that global value. `wharf/linux-runner-slots` remains the separate instance allowance for
install and overflow; add raises it after successful installs as before.

The override retains the RAM reserve of 2 GB, counts all logins' installed memory caps, and
keeps every recorded parent host's R6 bound. CPU is still fitted to the host's available cores.
Changing this file resizes no existing runner: install or reinstall writes the new Podman CPU,
memory and swap caps. Reinstall larger old units with the smaller cap first when their installed
memory leaves too little room for additions. Dry runs print the effective caps and ceiling;
they retain their existing plan-only behavior and perform no hardware capacity probe.

A line may end `,work=<n>g` (or `m`), for example `buildbox:units=2,cpus=8,memory=28g,work=16g`: each runner's
job work dir (`/runner/actions-runner/_work`: the checkout, each step's scripts and `RUNNER_TEMP`) then lives in a tmpfs of that
size, the unit's `Tmpfs=` line, so a node's boot disk holds the system, the runners' image and each one's build context
(one image for all the host's runners with the same inputs, two while a container still holds last week's; the weekly
rebuilds share one lock and one build without cache a week, and `--runner check` fails once a host has had no room for
one for 14 days), and the node's RAM, paid for and idle, holds the
checkout and the steps' files. The tmpfs counts against the container's memory cap, so `work` must be at least 256m
and below the line's memory, leaving the job's processes the rest; a job that fills it fails with no space left, as a
full disk would, and one whose files and processes together pass the memory cap is killed as out of memory.
A stop or restart empties it, which the runner, a fresh container for every job, never relied on keeping.
A line without `work=`, and an unlisted host, keep the work dir on disk: there is no default.
Like the caps, it reaches a runner at its next install; `--runner check` runs its cases with the same tmpfs, and its
mount case takes a tmpfs at the work dir as the container's own only when the unit's `Tmpfs=` declares it and the
mount reads that size; any other mount there (a disk, or a host tmpfs of another size; podman refuses a
second mount at the `Tmpfs=` destination) still fails. What a step
writes outside the work dir (`/tmp`, the runner user's home `/runner`) and the runner's `_diag` logs stay in the
container's writable layer, on disk, until the container exits. Quadlet's `Tmpfs=` key needs podman 4.5 or later
(4.4's generator refuses the unit), so install and add refuse `work=` on a host whose podman is older, before any
token; the nodes run 4.9.

Guest provisioning loads cifence through its own `cifence.service`, which replaces only the `inet cifence`
table. It never loads or reloads the host's `/etc/nftables.conf`: Ubuntu's starts with `flush ruleset`, which
would drop every table it does not name, a VPN's or a container network's included ([Ubuntu's nftables
page](https://documentation.ubuntu.com/security/security-features/network/firewall/nftables/)); an include an
earlier provisioning added there is removed without a reload. The unit is `PartOf` and
`ReloadPropagatedFrom` `nftables.service`, so a restart or reload of the host's firewall loads the fence again,
and the runner user manager requires and starts after `cifence.service`. Provisioning starts or reloads the
fence (`reload-or-restart`), never restarts it: a restart would restart the runner user manager that requires
it and cut every running job on a re-provision.

CI's numeric limits are live repository variables: `regatta limit set check-timeout 180 --repo . --why 'longer check'`
sets `CI_CHECK_TIMEOUT` (1–360 minutes; unset: 120), and `regatta limit set ci-share-jobs 3 --repo . --why 'more commands'`
sets `CI_SHARE_JOBS` (1–9999; unset: 2). `ci-provider --limit get|set|unset|trial --key check-timeout|ci-share-jobs`
is the JSON adapter used by the core (`--value N` for set or trial). Trial validates offline; other verbs require
a checkout whose check.yml reads the supported variable form. Writes verify their result, print a rollback,
and refuse unattended callers; the core adds the reason, fleet history and recent-change guard. No runner or
host config changes, and a fork with neither variable keeps the defaults.
The consumer check parses the actual workflow fields as YAML (PyYAML, else ruby); text inside a shell block does
not qualify. Acknowledged mutations return a receipt even when verification fails, with a failure exit, so the
core can preserve their history. Existing invalid share counts read as 2; rollback keeps their raw value.
The core supplies a receipt file, written before the mutating call and again on GitHub's acknowledgement, so a
deadline or an interrupt cannot lose a write: the core records an acknowledged one and settles an unanswered one
by a fresh read.
Share concurrency requires the variable binding in every supported `share.sh macos|whole|rest` step's effective
environment: workflow, then job, then step overrides. Bindings on unrelated steps do not qualify.

## Runner count by load

A Linux runner host may hold more runners than its load can bear at once (a runner host's nine runners on 26 cores, 2026-11-30).
The count of this repo's runners started there is lighthouse's `reef`'s to judge: its `ci=<floor>-<ceiling>` sail,
within the owner's bounds in `lighthouse/reef` (`regatta limit set reef <host>:mode=on,run=…,check=…,ci=4-9 --why '…'`),
one runner fewer while the host's whole load per core is over its `wharf-runs/load-max` (or its memory or swapping
under pressure), one more while it is cold, one step per host every 19 minutes (lighthouse's README, the `bin/reef`
row). The moves are this module's: `ci-provider REPO --runner fit --host ALIAS [--up N] [--dry-run]` over the ssh
alias of the host's own runner login (`wharf/ci-runner-local` on that host), the overflow tick's unit list and its
`systemctl --user start --no-block`, and a stop only of a runner the host reads with no job:

- **up** is a unit active, activating or reloading, deactivating with no job queued on it, or inactive waiting out
  its `RestartSec` (SubState `auto-restart`, as systemd 254's `RestartMode=normal` reads it): a one-job runner between
  its containers, about to restart (`restarting`); one with a stop job queued is going down;

- **busy** is read on the host, not from GitHub: a job's `Runner.Worker` runs inside its unit's cgroup (the
  container's payload cgroup under `ci-runner-<name>.service`), so a unit whose cgroup holds one has a job; a cgroup
  whose pid list or a process list that does not read, or that is not under the root read, counts as busy (a unit
  with no cgroup at all has left active and holds no job). The stop asks on the host, in one shell, every 2 s for up to 60 s, and stops the first candidate (the
  highest instance first) that reads no job right then: a job taken since the read keeps its runner, and a one-job
  runner coming free between its containers is caught. A runner has its job a second or more before its Worker runs, so
  the stop also looks at the runner's listener, in its container, and ends it itself (the core's `runner_claim`, which
  lighthouse's `burst` drains by too): a listener that wrote its log in the last minute, or cannot be read, keeps its
  runner. What is left is a message that lands in the milliseconds of that look, which a rerun of the one job covers;
- **start** the lowest instance down first (never one failed with the entry's exit 3, nor one whose quadlet has no
  `WantedBy=`: a unit its owner left off at boot is never started, by growth or the keep-alive), **stop** the highest instance
  up with no job first; another repo's units on the host (`.runner`'s `gitHubUrl`) are never counted or moved;
- **keep-alive**: GitHub drops a runner unconnected for 14 days, so fit keeps, on the calling host, when it last saw
  each unit up (`ci-fit.json` in the state folder, a clock a host and repo; a unit first seen counts as up then); in a
  same-count call that moves nothing else, an idle runner is stopped and a unit down past 7 days started, the count kept
  (exit 5, and nothing started, where no idle runner could be stopped), and reef asks for that step in a turn with nothing else to do, where fit read
  an idle runner;
- the answer, one JSON line: `up`, `busy`, `units`, `startable` (down, not failed with exit 3), `failed`, `stale`, the
  moves (`[verb, unit, said, ok]`, judged by `ok`, never by the text); exit 0 reached (or read only), 5 not reached with every runner up holding a job through the wait (or its listener's log under a minute old, or its state unread, which the answer says by name), 6 not
  reached with no unit left to start, 3 unread, 1 a move failed, 2 refused: a live `--up` from a session or an
  unattended caller (reef's turn from the queue's sweep is the writer; a session runs it without `--up`, or with
  `--dry-run`), or a host this caller's own `wharf/ci-runner-overflow` names. On reef's road, the runner host itself,
  the desk's overflow list is not read, so a host is given a `ci=` range or made an overflow host, never both. Each move
  is a row in that host's `limits.jsonl`, key `wharf/ci-runners`.

A stopped unit stays stopped until reef starts it, or until the host restarts, when every enabled quadlet starts
again: reef reads a count inside the range as the owner's word and holds one cooldown before it steps from there, and
clamps a count over the ceiling at once (no file holds the count: the range is the owner's word on it).

Setting it up on a host is the owner's: the node's session login needs an ssh road to the runner login on the same host
(a key the runner login takes, best a `restrict`ed one), which runner-user's wall keeps apart otherwise; its alias in
`wharf/ci-runner-local`; then the `ci=` range in the host's reef line.

## Overflow runners

Lighthouse's configured burst VMs also count as overflow hosts of burst.json's own repo; another repo's tick reads
only the burst aliases its overflow list names. Its local `burst-roster.json` marks sleeping
hosts (no ssh) and draining hosts (no unit starts, every unit up stopped but one GitHub reads busy, with the usual
busy reread; another repo's unit is read in that repo's list, and kept where it does not read). A failed
burst ssh read skips that host; runner prefixes from the private burst config keep it out of the primary pool
even before the first roster. A VM the roster says nothing of reads asleep; past 150 seconds an awake entry is a
plain host, and a drain holds until that VM's drain_max_min plus ten minutes. Without a burst config, the original
overflow behavior holds. burst.json's own repo's live tick publishes `ci-overflow-reading.json` beside its state
after the GitHub reads, `--overflow reading`'s own line stamped with the repo's folder key (`repo`), which
lighthouse's burst tick takes in place of its own GitHub read while it is fresh; another repo's tick never writes it.
It adds `burst_units`, the unit states of each burst host read that minute: burst stops a drained VM once its units
read none running, or past drain_max_min on GitHub's word that every runner is offline and none busy. The burst hosts are read, drained and
published on every road of that repo's tick: its switch off, a share on a hosted image, no overflow host named.

GitHub Actions has no runner preference: any idle runner whose labels hold every label a queued job asks for
may take it, and a job must match every label, so no label set says "this host only when the others are busy".
An overflow host (`wharf/ci-runner-overflow`) is one whose runners stay stopped, offline to GitHub, so no job
reaches them, until the primaries (every runner of the repo on a host the key does not name) cannot take the
Linux share. The rule (`lib/overflow.py`), judged once a minute:

- **start** one or two runners a tick, up to the host's `wharf/linux-runner-slots` (every runner up on the host
  counts, another repo's too), while a Linux-share job has waited 60 s or more with no primary online and idle
  (any idle primary that carries the job's labels, its architecture label included, holds the start, however many jobs wait: the primaries first, the overflow only while they
  are all busy or unavailable, docs/runner-overflow-2026-11-17.md D1) and no overflow runner up and idle to take
  it (one free runner a job, the job fewest free runners carry first, a tie the older); each waiting job gets one
  start at most, by a runner that carries its labels, the job with the fewest such runners first; with no primary
  online at all (all offline, or none registered) on two ticks in a row, 30 s apart or more (a one-job primary
  reads offline between its containers), the overflow takes the whole share, started up to its slots with or
  without a job queued; a job only an overflow runner can carry, whose carriers are down for lack of room, has
  idle runners up on that host that can take no queued job stopped to make room, one a waiting job, and the next
  tick starts the carrier; a runner up that GitHub lists offline (booting, or between its one-job containers)
  counts as a carrier on its way for one reading, so a waiting job gets no second start; a unit whose start
  failed is skipped for 15 minutes, so the next carrier is tried; and while quiet, with none up, the runner longest
  unconnected past 7 days is started once (keep-alive: GitHub drops a runner unconnected for 14 days), and the
  quiet rule stops it again;
- **stop** one or two runners a tick, each one GitHub reads online and not busy, asked again for that runner
  right before the stop, only once the primaries have had an online idle runner and no Linux-share job has been
  queued for 5 minutes (bar the stops that make room, above); a busy runner, or one GitHub lists offline, is
  never stopped;
- **hold** otherwise; a read that fails (the runners, the queued jobs, a host's units, `CI_LINUX_RUNS_ON`, a
  runner, run or job list longer than its one page of 100, a runner of this repo's a unit on two overflow hosts)
  moves nothing and starts the quiet clock again, and so does a
  tick that comes more than 150 s after the last one (the desk asleep, the switch off): a minute nobody saw is no
  quiet minute.

The Linux share is what `CI_LINUX_RUNS_ON` asks for (check-linux.yml's `suite` jobs run on it): a queued job
whose labels are all among its labels is a share job, a primary is a runner on no overflow host that carries
every one of them, and an overflow runner counts only when it carries them too, so a label either side has
beyond them (a capability) changes nothing and a Mac's runner is neither; a job's architecture label or
logical pool (`.github/ci/linux-fast.json` adds `linux-heavy` or `linux-light` to every share job since 2026-12-14,
an arch before) is set aside to judge it a share job, yet only a primary carrying it holds its start, and a job of
an arch or pool no live overflow runner carries is none of the overflow's; a queued job only an
overflow runner can carry (a label no primary has) counts as a share job too, so a runner is started for it
whatever the primaries do, and none stopped while it waits; a runner left alone as failed (below) is no carrier,
so a job only such a runner could take holds nothing. Unset, or a hosted image's
name (empty reads as ubuntu-latest, as the `suite` job reads it), the share has no self-hosted runner to overflow
and the tick moves nothing. A unit is this repo's only where the `.runner` under the host's `actions-runners/`
whose agentName is the unit's name names this repo: a runner is named by its capabilities, never its host, so
another repo's unit may share a primary's name, and a match by name alone would stop it. A unit that failed with the
entry's exit 3 is left alone (the entry stops a runner that can take no job, such as a version GitHub retired)
and named in the tick's line and in `--runner status`; one failed any other way (a stop past podman's timeout)
is reset and started like any stopped unit. A start or stop is `systemctl --user start|stop --no-block
ci-runner-<name>.service` over the key's ssh alias (the units `--runner install` writes), and a row in the desk
host's own `limits.jsonl` (the file the core's `regatta limit` keeps its rows in, old and new as strings as it
writes them; no `regatta limit` verb shows these, the key being no declared limit):
`key` `wharf/ci-runner-overflow`, `verb` start or stop, `word` the runner, `host`, `old` and `new` (the host's
runners up before and after), `why`, `by`; `--runner status` prints each host's role, how many of an overflow
host's runners are up, and the last moves from its own host's file: the tick's on the desk host only (elsewhere
it says where they are).

Where the tick runs: lighthouse's `ops overflow`, a desk job every minute on the desk's host (its
install.sh `--schedule`), over ops.json's `pick_repos`; a live tick anywhere else is refused, as `--pick --apply`
is. The desk is the one host that brokers CI routing, so no
two hosts start and stop one runner, and its token's Administration: read lists the runners (the runner list is
an admin's read); the queue's sweep and reef, which rides it, run every ten minutes on every host and hold no
such token. The desk host needs ssh to each overflow alias, and its own `wharf/linux-runner-slots` line for it:
the tick reads the slots there, and without the line a host may hold one.

The switch, per repo: the repository variable `CI_RUNNER_OVERFLOW` (`on` or `off`), set by
`ci-provider REPO --overflow on|off` (`--check`: exit 0 when it reads that already, 4 when not, 3 unread; `--dry-run`: the
write it would make; logged with its undo; an unattended caller is refused); unset, the repo's committed
`.github/ci/overflow` (`on` or `off`); neither, off. Regatta's file says `on`; every other repo is off until it
says otherwise. Off moves nothing: the runners stay as they are, so turning it off is no way to stop them
(`--runner remove` is). `ci-provider REPO --overflow tick --dry-run` prints a tick's plan anywhere where the gh
login can list the runners, from that host's own clocks (off the desk it says so: the quiet and offline clocks are
the desk's); a live tick refuses a session and an unattended run (the desk's job runs it). A live tick sends no
move past 80 s, each GitHub read bounded at 15 s and each ssh at 20 s, so ops' 110 s kill never lands between a
move and its row.

Limits to know. The units are the ones `--runner install` writes, `Restart=always` and wanted by the login's
default target, so a reboot of the overflow host, or an install, brings every runner up; the tick stops them once
the primaries have been idle with nothing queued for 5 minutes, two a minute. GitHub drops a non-ephemeral runner
that has not connected for 14 days (its docs, from recollection, not probed): the keep-alive above starts each
runner once a week while quiet. Should one still drop, a runner the tick once saw listed (`known` in its state)
whose unit stays makes the tick exit 4, and `ops overflow` files one logbook issue (label `bug`, no mention) for the repo,
closed by the next clean tick; a drop the tick never saw listed exits 3 saying so. `--runner status` counts the
units that are not this repo's listed runners, and `--runner install` registers each again (and starts it).

## GARM's pools

GARM (D5 C of docs/ci-solid-2026-12-04.md) admits every Linux share runner: a runner a job, a pool kept warm
(`min_idle` = `max`) on the fixed host, and the next pool by priority for a job queued past the backoff. One file
says what every pool is, `wharf/ci-pools.json`, and `ci-provider --garm apply` alone writes GARM's pools from it
(R9). `lib/garm.py` holds its rules; `tests/test_garm.py` a whole file and a stub GARM.

- **The file.** `repository` (owner/name), `share_labels` (the Linux share's labels, which every pool carries),
  `controller` (`url`, `username`, `password`, `jwt_secret`, `db_passphrase`, `job_age_backoff_s`, `balancer`,
  `garm`: the version tools.json pins; `port`, `bind`, and the absolute `config_dir`, `secrets_dir`, `providers_dir`
  and `db_file` where render's defaults do not serve), `providers` (`kind` incus or gcp and that provider's fields;
  an Incus provider's `instance_type` is `container` unless the file says `virtual-machine`, and it names a
  `unix_socket_path` or an https `url` with `client_certificate` and `client_key`, as the provider itself requires,
  and a GCP
  provider's `external_ip_access` renders `true` unless the file says `false`, as the quota rows count it; the
  provider's own default is false, no address and so no road to GitHub without Cloud NAT), `flavors`
  (`cpus`, `ram_gb`), `hosts` (`class` fixed, slow or rented, fixed and slow on an Incus provider, rented on a
  GCP one; `cores`, `ram_gb` and a measured
  `runner_need_gb_p90` on a fixed or slow host; `quota` rows `cpus`, `addresses`, `instances` on a rented one),
  `pools` (`name`, GARM's runner prefix, `host`, `tags`, `arch_tags` while a queued job still asks an architecture,
  `priority`, `max`, `min_idle`, `flavor`, `image`, `os_arch`, `extra_specs`, `enabled`, and `canary`: true for a
  pool under a label no check asks, which must not carry the share's labels and carries no share job for R2; any other
  key is refused, bar a note's starting `_`), and
  `outside_garm`
  (`prefix`, `pool`: runners kept outside GARM, the floor's units, and the pool whose tags they carry). A secret
  is always `{"secret": "<name>"}`, never a value.
  Each provider maps to exactly one host row: duplicate mappings cannot grant a physical host or quota boundary
  another allocation. Different provider names also cannot grant duplicate allowances for the same configured
  Incus host (the URL's hostname, case, a trailing dot and the port aside; a socket by its path) or GCP project.
  An IP and its name, or a socket and a URL to one daemon, are not told apart: name one host one way. Incus projects and GCP zones share their respective capacity boundary; keep one
  host/provider row for it. A canary must match none of the actual routed label sets, even if `share_labels` adds labels.
- **`--garm render --out DIR`** writes GARM's `config.toml`, each provider's toml and `secrets.txt`: a value
  GARM reads inline (the JWT secret, the database passphrase) is `@@secret:<name>@@`, a file a provider reads is
  a path under `controller.secrets_dir`; the install fills both from the vault (S6). It reads nothing secret.
- **`--garm plan`** prints the difference to GARM's pools (create, update, disable a pool the file lacks, never
  delete it), the repository's balancer and the controller's backoff, and what apply would refuse. **`--garm
  apply`** writes it and reads it back, what adds carriage (a create, an enable, a raise) before what takes it away
  (a disable, a lowered max, a label removal), splitting mixed label edits so a refused create leaves old
  capabilities in place; it refuses, before any write: R2
  (every label set the share asks,
  `CI_LINUX_RUNS_ON` widened by `.github/ci/linux-fast.json`, carried by an enabled pool, one holding a capability
  of `.github/ci/linux-capabilities` by a pool on a fixed host; not judged while every pool but a canary is
  disabled), R6 (the
  summed max of a host's pools within its cores, their memory within its RAM less 2 GB, runner_add's `r6_fit`), a
  rented host's max past a quota row, a `min_idle` off a fixed host (R6, the quota rows and `min_idle` judge
  enabled pools; a disabled pool's residents are the transition's below), a tag naming a host, a pool without the
  share's labels, a provider moved, and an unattended caller.
  Before growing capacity, it also reads each existing pool's instances: old enabled pools still count at
  their max, disabled pools at their resident count, and a lowered max at no less than its resident count.
  This transition must fit R6 and quota rows too. Stage the old pool's reduction first and wait for enough
  runners to leave before adding replacement capacity; keep its host, provider and flavor in the file meanwhile.
  A flavor change is refused while any of that pool's residents remain, so a later growth cannot charge old
  runners at a reduced flavor. Label additions are also split from max reductions and disables: additions
  complete before any previous carrier loses its tags or capacity.
  An enable, including one combined with a lowered max, completes before old-carrier removals. GARM's
  routing read retains bare-lane rows as well as heavy rows for canary isolation, while eligibility callers
  of `routed_label_sets` keep their existing maximal-set behavior. Plan, apply and drift also compare
  `os_type` against the required `linux` value, independently of a pool's tags.
  GARM's safety reads of checkout routing and capabilities are strict, as the reads of origin's main already
  were: a failed file read exits 3 before any pool write. Origin's default branch is fetched before it is read
  (origin unreached or a failed fetch exits 3, never a stale local ref taken for main), and the bare lane stays a
  routed row beside `rest_labels`, where CI's own fallbacks still route. The shared routing planner retains its R19 fallback.
- **`--garm drift`** reads GARM and GitHub's runners against the file: exit 0 clean, 4 drift, 3 unread (every
  `--garm` verb exits 3 where GARM, GitHub or git could not be read, 2 on a refusal). A GARM runner carries its
  pool's tags, including `self-hosted`, OS and architecture tags where configured. Extra labels are ignored
  only when GitHub marks them `type: read-only`, or they are GARM's `runner-pool-id=` and
  `runner-controller-id=` labels; a runner outside GARM with
  any actual routed job's labels is drift unless `outside_garm` names it. The routing read includes the bare
  light lane; additional declared `share_labels` cannot hide an unlisted production runner. Unread routing
  exits 3 before reporting drift.
- **`--garm drain POOL`** halves the pool's max in the file (rounded down, or up to R20's half for a fixed pool
  while a job may be queued; a dated backup beside it, both keeping the file's mode, `drained_from` kept) and
  applies that pool: only max/min-idle lowered (R10). Pending non-capacity edits, an absent pool, or a drain
  that would raise GARM's current capacity are refused before writing the file; two drains at once take turns on a
  lock beside the file. A drain judges its own pool's change alone: a refusal elsewhere in the file, or an origin
  it cannot read, never blocks lowering a max. Symlinked pools files are
  refused too: pass their target explicitly with `--pools` to retain the link. R20: a fixed pool never past half of the max
  its drain started from while a job it would take (every label the job asks among the pool's tags) is queued,
  nor while the queue is unread; the file is lowered only if it still reads as the drain read it; a max raised by hand above
  `drained_from` starts a new drain from itself. The baseline also includes GARM's live max, read before choosing
  the target: an unapplied file reduction cannot reset the halfway protection. GARM's least max is 1; a pool carrying nothing is `enabled:
  false`, and GARM leaves a disabled pool's idle runners standing until each takes a job: set its `min_idle` to 0
  and apply first where none may.
- GARM v0.2.2 and its Incus and GCP providers v0.1.6 are pinned by URL and sha256 in `settings/tools.json`'s
  `garm` section, apart from the quality gate's `tools`.

`ci-provider REPO --garm image POOL --out DIR [--install-dir DIR] [--dry-run]` renders an image context locally, without fetching
or contacting a host. It uses the local `refs/remotes/origin/main`, the same lockfile archive, pinned runner,
Containerfile and tool cache as `--runner seed`; an absent seed refuses the render. Dry-run writes nothing.
The checkout must be the one the pools file serves, since the bake holds its whole history. Copy the rendered
folder to the one root alone owns and writes, `--install-dir` (default `/opt/garm-images/POOL`): the weekly unit
runs `image.sh` as root from there, and `image.sh` refuses, before it reads `image.env`, a folder holding a link
or a file another login owns or may write. Two enabled pools on one GCE family or one Incus alias are refused:
each bake keeps one rollback, which the other's prune would delete. Review `DIR/image.sh`'s plan; its `--apply` bake is an owner/installed weekly timer action on a native Linux host.
Incus imports a cloud-init container in the provider's project. GCE captures an existing clean, dedicated builder
in `GCE_IMAGE_PROJECT`, named by `GCE_BUILDER` and `GCE_ZONE`; it creates no VM. The builder must already be
on matching-architecture Ubuntu 26.04 with cloud-init and its boot disk named after the VM. The bake starts
and stops it. A rented pool's image must be `projects/PROJECT/global/images/family/FAMILY`, with that image
project matching `GCE_IMAGE_PROJECT`; grant its GARM service accounts image read/use there. The generated
per-pool weekly units of a GCE pool read `/etc/garm-images.env` for the builder values; an Incus pool's need no
such file. Only a container provider takes an Incus bake (a `virtual-machine` provider is refused), and each
bake prunes the dangling runner images its build leaves in root's podman store.
Install each pool's timer separately; review fresh seed contexts weekly so the bake follows main's lockfiles.
A bake is live at once, as today's weekly runner rebuild is: Incus moves the pool's own alias and GCE adds the
family's newest image; each keeps the bake before it for a rollback and deletes older ones. The GCE bake waits
for the builder's SSH and never pins its host key, which `cloud-init clean` renews at every start, and clears
the builder's last `/opt` before unpacking this week's. The Incus seed template's default user-data lives in
the template entry's `properties`: Incus's pongo2 strings take no escape but `\"` and `\\`.
Merge the generated `extra-specs.json` into that pool's `extra_specs`, then use `--garm apply`; its base64 JIT
install template elevates once, consumes the cached runner, takes the runner login out of every group
(GARM's cloud-config adds sudo, lxd, docker and adm), removes sudo's grant and binaries and loads the egress
fence (`garm-fence.nft`: no login reaches the tailnet, a private range, link-local or cloud metadata; loopback
and public addresses stay open, and a fence that does not load fails the bootstrap) before starting GARM's own metadata-provided service; a failed bootstrap step posts GARM a `failed` status and powers
the guest off (GARM still reaps it one bootstrap timeout later), while the callbacks after the listener starts
are best-effort. A GCE pool's bake waits for its builder: one builder bakes one pool at a time. A moved runner version falls
back to its GARM download. GCE's image enables a root timer with `OnBootSec=75min` (R22) and loses Ubuntu's LXD installer. Both images mask
apt's daily timers and the tmpfs `/tmp`, which would count suites' files against R6's RAM. On the Incus profile,
enable `security.nesting=true` for suites that create user namespaces, and `boot.autostart=false`: after a reboot
Incus would restart GARM's guests without a listener, holding the slots the floor needs, so the floor refuses its
tick while a GARM guest lacks it; retain unprivileged containers.

The fixed host's root `garm-floor.timer` runs `lib/garm_floor.py`, installed with `garm.py` and `runner_add.py`
under `/opt/garm-floor`. `/etc/garm-floor.json` holds `pools_file` (the deployed pools file), `pool`, `login`
(the existing user units' login), and `units` (runner name to user `.service`). Declare those names in
`outside_garm`; leave the registered units stopped. The timer stops every idle unit `units` names while the pool
is at half its max or more, so while units still carry the pool name only those already handed over to GARM. `/etc/garm-floor.env` supplies `GH_TOKEN` with repository
runner read permission only, never GARM's App or cloud keys. The config, environment and code are root-owned.
The host needs Python 3, `gh`, Incus, and the existing lingering user manager.
Install `garm-floor.conf` under `/etc/systemd/user/UNIT.d/` for each floor unit, then reload its user manager.
The root timer refuses an unguarded unit. Its root-owned permits in `/run/garm-floor` are created only after
reservation and disappear on reboot, so enabled legacy units cannot race GARM's boot for capacity.
Keep the deployed pools file current with every rollout. The Incus project must be dedicated to CI on this
host: its container quota reserves R6's cores/RAM for fallback units before starting them. All residents count,
including stopped containers. Completed one-job guests power off; five minutes into an outage the last good
tick saw, the timer reaps stopped GARM guests at least five minutes old (never one GARM created and has not yet
started), without `--force`, then reserves capacity; a guest Incus will not delete stays a resident. A refused
reservation starts nothing. A unit that every good tick of five minutes shows active, not online and not busy is stopped; failed
ticks in between start the count again. GitHub is asked once more about each unit just before its stop, and one
that took a job meanwhile stays. One unit that fails to start or stop is reported by the tick's exit 3 and holds
back no other; a unit that did not come online on its last start goes last.
Below half the pool online for five minutes, the timer fills the shortage, always leaving GARM one slot: a
restored half-pool or a newly provisioned listener proves recovery, and old surviving listeners below half do
not. Recovery starts no more units, stops idle ones and releases their reservation, leaving busy units alone.
It lasts five minutes past the last new listener, each counted once: a controller that came back and died again
is an outage again, however long that listener's job runs. A stopping unit keeps its reservation until a later
tick reads it inactive.
Each registration connects weekly, one at a time, within R6's room; where GARM holds every slot (`min_idle` =
`max` = capacity) it runs only while at most half of GARM's online runners are busy, one unit past R6 until the
next tick stops it. Only GitHub's online observation resets its age; one that did not connect is tried again a day later, after the
others due, and the plan's `unreached` names it. A registration carries every tag of its
pool and no custom label beyond them; GitHub's read-only labels (self-hosted, the OS, the architecture) are allowed.
A missing or drifting registration is never started (the plan's `refused`), while stops and the reservation's
release go on.
An incomplete GitHub/Incus/unit read makes no move. Without `--apply` the helper prints its plan and writes
nothing; it runs as root or as the units' login (then from an empty state where the root's is unreadable).
Install/arm these root timers only during the owner's rollout; sessions use the plans.

The Spot patch and its Go cases are in `patches/garm-provider-gcp/spot.patch` (`git apply` on the commit
`settings/tools.json`'s `garm_provider_candidate` records). It adds `extra_specs.provisioning_model` (`STANDARD` or
`SPOT`; omitted keeps the project's default), on the zonal insert and the regional bulk insert alike; a Spot VM
does not restart and is deleted on take-back. Upstream's `go test ./...` passes with it and both Linux builds
succeed, but no release carries it yet: a maintainer-owned fork publishes it and offers it upstream, then the
`garm-provider-gcp` pin moves to that release (ci-solid's S14). Never set `SPOT` on v0.1.6, which rejects the key.

## Capabilities

CI routes on what a runner can do, never on which machine it is (the owner, 2026-10-31). A job's
runs-on lists the capabilities it needs, beside `self-hosted` and `macOS`: through a variable
(`CI_RUNS_ON`, `CI_RUNS_ON_FULL`, `CI_RUNS_ON_AUTOMERGE`), or on the line itself for a repo with no
public twin, where `.github/ci.json`'s `needs` says what the check needs (`["macos", "browser"]`;
with no OS named, or absent: macOS; another OS takes the variable form) and `ci-provider <repo> --to self-hosted` writes `runs-on: [self-hosted, macOS,
browser]` from it. A runner's custom labels are its capabilities; GitHub gives the job to a runner
carrying every label it asks for. The lanes' pick reads the same `needs`: a capability there is met
only by a self-hosted lane whose label list names it. The capabilities live in
`wharf/ci-runner-caps.json`, and `ci-provider <repo> --runner caps` makes GitHub's labels equal to it
with one PUT per runner: a change in the file reaches the queue as soon as it runs, with no
re-registration and no workflow edit. It fetches and reads the workflows of origin's default branch beside
this checkout's, as GitHub runs those until a branch lands, and refuses a change that would leave a runs-on, a variable or a literal list
(flow, the label alone, or block), with no runner, so a move goes: add the new capability,
point the variable at it (GitHub's variables API, `gh api -X PATCH
repos/<owner>/<repo>/actions/variables/<NAME> -f value='<JSON list>'`: `caps` writes labels only) or the
literal (add it to `needs`, then `--to self-hosted`, which also replaces a literal it wrote naming the
Mac), and once that is on main drop the old label. A runs-on it cannot read (a matrix's expression, a
runner group, an anchor, a variable mixed with labels: anything but plain labels) refuses the change when its
text names a label leaving every runner, and is otherwise said and not judged. `--runner install` reads the
same, fetching for a listed runner alone, and registers it with its capabilities, plus any own label a runs-on or a variable still asks for, which `--runner caps` then
refuses to drop until none asks for it: list it in the table meanwhile. Both read repository variables
only: an organization's or an environment's reads as unset, so `caps` does not judge it. `--to self-hosted` warns of a `needs` label no runner in the file lists, as `needs` is
open to any label and a typo reads as a capability.

| Capability | The runner… | Why a job asks for it |
| --- | --- | --- |
| `browser` | has a desktop login session, where headless Chrome runs | keel's in-Chrome cases; Chrome under a daemon with no session dumps the DOM and segfaults on exit |
| `git-2.43` | has git 2.43 or newer | `merge-tree --write-tree` (2.38), `--merge-base` (2.40), `merge_adds`' `-X` (2.43): wharf's rebase cases, plumb's trim cases and its landing-report suite (`--attr-source`) |
| `whole-line` | runs the whole check line inside the `check` job's limit in check.yml (its `timeout-minutes`) | a push, the nightly run, a hand start, and a pull request while the Linux share is off |
| `linux-share` | is a Linux host's runner, the only one on its host, for the Linux share | check-linux.yml's `suite` jobs, where `CI_LINUX_RUNS_ON` names it (the pick's self-hosted Linux lane; the name is an example: the lane's list is what counts) |
| `linux-heavy` | carries the heavy Linux suites within half their step cap | check-linux.yml's `suite` and check.yml's `nightly-linux` heavy ids once `.github/ci/linux-fast.json` asks for it (checked against `.github/ci/linux-capabilities`; `CI_LINUX_ROUTING=off` routes every id onto the bare share lane) |
| `linux-light` | carries the light Linux suites (every Linux id `linux-fast.json` does not name heavy) | check-linux.yml's `suite` and check.yml's `nightly-linux` other ids, through `rest_labels`; which runners hold it (either arch) is the caps table's alone |
| `automerge` | is kept for automerge.yml's short job alone | so that job never queues behind hour-long checks (docs/ci-queue-health-2026-10-27.md); give it nothing else |

The OS and the architecture are GitHub's own labels (`macOS`, `Linux`, `ARM64`, `X64`), read-only,
and a job names them directly. A runner's name stays an identity for people: no variable names one.
A repo may use a capability of its own; the table above is wharf's vocabulary, not a closed list.
A capability is what a job needs from the machine, never whether the machine is there: being awake
or on the network is availability, which no label routes on (the owner, 2026-10-31).

## Handing a pull request over

A pull request in someone else's repo has a reader before anything of ours reviews it. So an attended session runs the review loop
first (wharf-runs' `build-review prompt CHECKOUT`), its title and body in files the reviewers read, and publishes through the verb:

    reviewed gh pr create --title "$(cat TITLE)" --body-file BODY
    reviewed gh pr ready [NUMBER | URL | BRANCH]

It asks `build-review covers --handoff` whether a loop ended clean on all that HEAD holds, then runs gh with those words
(prompts off, the head named where they name none, and a pull request by its address) if the pull request is of origin's own repository, onto the main the loop read, and its head, as origin or GitHub
says it now, is that very commit. Else it exits 1 with one line that says why; with no loop, the line names the command that prints
the loop's text. `reviewed --check [DIR]` gives the verdict on the checkout alone.

Refused whatever the loop says: a body on the command line, a template, a browser or an editor (that text no reviewer saw); joined
short flags, and a flag given twice that gh takes once; `--dry-run`, `--help` and `--undo`, which publish nothing (run gh itself); a run marked unattended;
for `create`, a head that is on a fork alone, which someone who cannot push to origin opens by hand;
and a workflow repo of ours, which `/finish` opens and readies. A guest's clone that carries a `workflow.json` is no such repo:
whose origin it is decides. With no wharf-runs there is no loop to ask about: it says so and runs gh; one that is
recorded as installed and not found refuses.

Each call that ran is a line of `reviewed.jsonl` in the core's log dir, with the repo, the commit and a hash of the title and body
(what `--fill` takes is hashed as the commits' messages, whole; gh reads those itself, a moment later). The hash marks the text handed to gh (a body file's bytes go on its stdin as they were hashed), not that a reviewer read it.

The checkpoint hook names the verb: in an attended session it refuses a Bash command that runs `gh pr create` (or `new`) or
`gh pr ready`, in any folder, and prints `reviewed`'s whole path. A draft, `--dry-run`, `--help` and a text that only
mentions the form pass, as does a run marked unattended. It reads the command's words and one switch, so it is a guard
against an accident, not a lock: a script, a variable, `gh api`, backticks, a `"$(…)"` in quotes or the owner's `gh-owner` it does not see.
`regatta limit set wharf/publish-redirect HOST:off --why TEXT` lets the raw forms run on that host.

## From an Antigravity window

An Antigravity window gets no checkpoint, no lock and no landing, and nothing says when a person stopped typing in it. So it
edits in a clone of its own, outside the registry. wharf-runs' `autofinish` lands a worktree idle 40 min in registered clones
alone; `sync.py` rescues a dirty one idle 2 h in whichever clone a Claude session starts in, so start none in the window's.

1. In that clone, on `claude/<host>/<yyyy-mm-dd>-<topic>`: the work is committed and the repo's check was run.
   `agy-handoff make --message --checks TEXT --open TEXT …` prints one `Agy-Handoff:` line. `--checks "not run"` is an answer,
   and `--open none` alone says nothing is open. A receipt that replaces another carries its open items on: it names the ones left out.
2. The line goes into the message of a final `git commit --allow-empty`, and that branch alone is pushed. Everyone who can
   read the repo can read the line.
3. `agy-handoff make` proves the pushed tip and prints `/finish --handoff BRANCH TIP`. Editing has ended: close the window.
4. Paste that line into a Claude session of the repo's registered clone (`agy-handoff home` names it). `/finish` (`skills/finish/handoff.md`)
   runs `agy-handoff check`, opens the branch at that commit with `pickup open --here --exact-tip`, and runs `check --here` inside
   its worktree before the first write. Then it lands as any branch, no gate left out: each open item of the receipt waits for
   the owner, and the sender's checks count for nothing.
5. During the landing `agy-handoff origin` answers before anything replaces what origin has: `lease COMMIT` where that is the
   handed commit, or one after it that the branch or its `-raw` backup here holds and no other session's checkpoint made. It
   refuses anything else. A foreign commit with no checkpoint trailer would pass once merged in here, so `/finish` takes nothing in.

`agy-handoff bind`, run by a person in a terminal of the main checkout, writes three skills to `.gemini/config/skills/` in the home folder:
`/finish` does steps 1 to 3 (rebase, a push under an explicit lease, the check, the receipt) and lands nothing, and a check that itself pushes or readies a pull request is left to the receiving side; `/todo` keeps `TODO.md`, and
puts a defect in the receipt alone, since `todo-md route` cannot judge that window and always answers off; `/keel` drafts and lints a
decision, and neither publishes it nor takes an answer. `bind --check` says whether each is there and current (0, or 3 where one is
owed) and writes nothing; `bind --remove` takes them away. A skill it did not write, a link anywhere on the way and a file it
cannot read are `FAIL` rows, left as they are. The skills name that checkout's path: run `bind` again after a move or a change to `templates/agy/`.
That the app lists them is not proven here: no UI was opened.

Each proof fetches origin's main and the branch and compares them with the receipt: the repo's registry key, the branch, main,
the one merge base and the checked parent. Main may move on; a rewritten base stops it. The registered clone must hold no copy of the
branch, or the exact tip with at most one worktree that is intact, clean, settled and free. Anything else is refused
as it was seen, and the person decides which copy stands: the tool never says a side lacks work and never repairs one. Both
clones need the same single origin address, letter for letter, and the registry must read whole on both hosts. A refusal never
quotes git or an address.

What it cannot see: an edit made in the window's folder after the push, work left there in `git stash`, a file git ignores or was
told to pass over (`assume-unchanged`, `skip-worktree`), a second registered clone whose origin is spelled another way, a login
in a note whose password starts with digits and a `/` (that reads as a port) or, without a scheme, whose host is one bare word, a
token or a password written any other way than as a login in an address, a submodule's commit that was never pushed, a
`/finish` under way whose session let the owner file go stale, a commit another machine's clean copy holds and never pushed, a
writer that takes no lock, and which of several machines under confidential names made a branch whose name says only `node` or `host`. The checks and open items are
the sender's words. A refusal in `/finish` stops the landing: compare the copies, then paste the line again or make a new one. A
machine that may hold the branch and does not answer is such a refusal too, so wake it first: every one `wharf-runs/ssh` names is
asked, a lock, a `finishing` mark, a rebase of the branch or a read that failed there stops it as here, and the one in the branch's name has to be this one or among them.

## Without GitHub

On `git`: the checkpoint pushes each `claude/*` branch and opens no pull request; `pr merge` lands the
branch on main here once wharf-runs' `check --verify` finds the whole check line passed for its tree,
then pushes main through pre-push's one door (`"forge": "git"` committed on main and on the remote's main, a
fast-forward, a remote that is not GitHub); on any other `git` it merges nothing. On `none`: nothing is pushed or fetched, and nothing said about it; `pr
merge` lands locally behind the same check. `ci-provider --protect` and `--runner` need GitHub and
refuse in one line; `github-repo` refuses an origin off GitHub, and `repos --github` passes over a repo
the registry names no GitHub slug for.

## GARM's meter and CI desk

`ci-provider REPO --garm meter|desk|fit --pools FILE --dry-run` reads and reports without
writing or pinging. The installed forms omit `--dry-run`; every session is refused them.
The meter bills rented compute, disks and external addresses, plus the separate image
builder's runtime, disks and images. Its reader uses full-project `gcloud compute … list`
and Cloud Logging insert/delete lifetimes; it has no cloud write verb. Keep audit records
for the whole UTC month and preserve the atomic `meter.json` receipt across upgrades.
A partial/unread inventory closes rented pools; the ledger cursor is retained for recovery.

Add `money` to the deployed pools file (prices below are illustrative list USD/hour):

```json
{"money": {
  "host": "controller-host", "armed": false, "desk_armed": false,
  "yard": "ci-desk", "state_dir": "/var/lib/garm-ci",
  "floor_ssh": "fixed-host", "floor_state": "/var/lib/garm-floor/state.json",
  "ceiling_usd_month": 100, "priced": "2026-12-01",
  "infrastructure_projects": ["image-project"],
  "usd_hour": {
    "n4a-standard-2": {"demand": 0.077, "spot": 0.025},
    "disk_gb": 0.00011, "image_gb": 0.00007,
    "address": {"demand": 0.005, "spot": 0.0025}
  }
}}
```

Price every machine type, including the image builder's and any legacy VM's in a rented project (billed by its
status; GARM's own VMs stay charged until deletion); `priced` is an ISO date. A key `money` does not know refuses the
file, unless it starts with `_`. When a rented provider's rows leave the file, the meter reads its project until each VM
of that pool's is deleted, powered off or not, and any other there has stopped: keep the cloud access and the machine type's price until then, or rent stays closed. Image
projects must differ from rented projects. Omit `floor_ssh` only when the floor receipt is
local. The desk judges its modification time, never its last online-runner observation.
The provider remains on demand until a Spot-capable release is explicitly pinned.
The meter prices one rented pool per GCP project (a deleted VM's lifetime takes its project's
pool; one it saw alive keeps its receipt row's rate and is billed to its audited delete, and one no pool prices, the image builder's
among them, bills at the dearest priced slot). Any read or judgement it cannot make closes rent, a refused pools file too (from `<pools file>.meter-last`, the copy its last whole tick kept; a tick that
reads the file disarmed, or armed for another host, drops it), a checkout whose origin does not read among
them (from the pools file itself, then from that copy). The timers judge routing by origin's main, never by the checkout's own files. GARM's `/metrics` takes only a metrics token (`garm-cli metrics-token create`), never the
admin login's: name it as `controller.metrics_token`, a reference under `wharf/garm-secrets/`
(or `GARM_METRICS_JWT`); without one the desk reads GARM as silent.

The owner installs the `garm-meter`, `garm-desk` and `garm-fit` service/timer pairs in
`templates/runner/` on the configured controller host. `/etc/garm-ci.env` supplies
`CI_CHECKOUT`, `CI_POOLS` (a real file target, never a symlink), `REGATTA_CONFIG`,
`CI_FIT_SEED`, and credentials for GARM, complete GitHub reads, cloud inventories/audit and
helm's private logbook. Keep it mode 0600, owned by the service owner, and the pools/state
directories writable only by that owner. Enable `desk_armed` for the fixed rollout and `armed` for the rented rollout;
the meter/desk timers run each minute and fit runs weekly. Installing templates arms nothing.

At the cumulative daily allowance, including carried money, or once the spend and a 90-minute
reservation for every slot and resident reach the month's ceiling, the
meter sets rented pools' `enabled: false`, applying only that field through apply. Only its
own `meter_disabled` rows and closures recorded in `meter.json` reopen when a later day's
allowance permits, in GARM first and in the file once GARM took it. The receipt preserves
ownership if the file mark fails; an unmarked operator stop in the file still wins.
Operator-disabled pools stay off, in the file or in GARM alone (the
desk's pool-drift bug names the latter). A GARM pool on a provider no fixed or slow host names
counts as rent, unless the file calls it fixed or slow; the file is read again for that as it stands, so a fixed
pool added and applied during a tick, or since the last good copy, stays on. Before any of that, GARM's own provider
list settles it where it says the kind (the description `--garm render` writes), so an edit saved and not applied yet
takes no fixed pool down. Reopening checks fixed carriers, quotas and residents; pending shape/tag
edits, and a rented row GARM does not hold yet, need a separate attended apply. Busy jobs finish; idle deletion goes through GARM.
Pool labels never change as part of a budget stop.

The desk finishes every page before raising alarms or pinging `deadman ping <yard>`. A
partial GitHub read produces no fleet alarm and no success ping. Set that yard's
`yard_limits_s` to 600 in deadman's config and deploy it before the silence drill. Clogs,
controller/meter/floor silence, a cloud unread for five minutes beside a disarmed meter, orphan/old VMs and 80% spend mention the owner through ask;
drift and idle carriers are quiet bugs (pool drift and an idle carrier once two ticks in a row see it, so neither a meter toggle nor a runner about to take its job is one). A clog, an unserved set or an idle carrier beside queued
jobs is one issue per label set, its jobs listed, and each closes after 15 clear ticks in a row, as a half-down fixed pool's does once the pool is back, whatever the queue (its runners online with every tag the file gives it); runner drift is one issue per pool, its runners listed. Delivery failures retry from a durable outbox; a recovery whose issue is gone
drops its key on 410, or on 404 only after the logbook repository still reads successfully.
An unread logbook keeps the recovery owed and withholds the tick's success ping.

Each desk tick also reads at most ten minutes of runs created 26 hours ago, long enough for a job
that queued for hours to end (a cursor in `fit-rows.json` under the state dir, nine days kept), so the fit's samples never cost a bulk read
of GitHub; a failed read keeps its window for the next tick and never withholds the ping.
`--garm fit --fit-seed CSV` judges that store's seven whole days merged with S1's CSV columns
`pool,suite,created,seconds,conclusion` (`created` is epoch seconds), and refuses a store the
desk has not advanced for an hour. Samples start when the desk is armed. It reports green
median/p90/count, failure rates and tag advice per pool/id. A heavy id's green p90 above half the step
cap, or any id's failure rate at least twice the fast fixed pool's, opens a quiet bug. Ten green
samples per heavy id permit join advice; a missing baseline holds it for an id the pool ran. A session edits the
pools file from this advice; nothing adds or drops a tag automatically.
