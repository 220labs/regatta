# Changelog — lighthouse

## Unreleased

- Spend guard S19, which no command calls yet: `lib/burst_admit.py` sends the guard's starts and SSH call-offs. Right before
  each one it reads the arm, config, budgets, prices, ledger and saved state again, asks a new Guard, and journals the intent;
  a changed authority or a failed save ends the tick's starts and call-offs. A start that went, or gave no clear answer, holds
  its room and is described before the next; only GCE's own refusal of one that still reads down gives it back. A call-off
  that never went keeps its drain; one that failed over ssh leaves none to stop the VM on. The tick's first journal no
  longer records a start or call-off that is only proposed.

- Spend guard S18's alarms: each yard debt and each account level has its own key, one missed read waits 15 minutes, the
  owner's own freeze is silent, a machine's fault files as a silent bug, and a repeat that failed to send stays queued.
  A torn ledger row the journal never held is kept, and a whole one without its newline is ended before the append.

- Spend guard S18 preserves derived queue validation alarms in its final evaluation and rejects malformed config
  before choosing prices, retaining remembered price drift. Journal recovery syncs already terminated ledger rows
  before clearing pending coverage or allowing admission, including idle retries after failed append fsync.

- `ops`: a confidential scope's issues leave nothing in the desk's shared log dir. The intake's rows and state, the
  classifier's state and its verdicts of its repos are kept in `.git/ops-desk` of one of the scope's own checkouts
  (`lib/ops_scopes.py`); what the shared files held moves there at the next `ops ingest`, each row read back before it
  goes. `ops classify` sends no such issue to a model, on the scope's yard neither, and `ops intake`, the board and
  `ops digest` leave them out. A scope with no checkout on the desk's host is no longer read there.
  The folder goes on to another of the scope's checkouts when its own leaves the scope or the registry.
  The job's line says when a folder is started, and how many marked ones stand that no pass reads.
  For the week after the move the desk's own spend reads lower by what the moved verdicts cost.

- Spend guard S18 normalizes journal-backed ledger tails even when their complete JSON row reads without a newline.
  Failed normalization retains pending coverage and blocks replay and admission; restart bills each interval once.

- Spend guard S18 recovers interrupted ledger tails from validated pending rows before replay, settles ledger
  write-failure alarms only after confirmed recovery, and retains the last good cache when full config decoding fails.

- Spend guard S18 adds the physical tick journal and final evaluation with an empty move adapter. Failed saves hold
  admissions, partial appends retain coverage, and the tail preserves fresh credit, freeze, disarm and source ages.
  Private hourly budget alarms cover unread evidence and retained unlisted machines; disarm includes their bills.
  Live guarded wiring and adoption remain with later steps.

- beacon: a site's config can name a newer Claude model. What the request says about thinking now comes from a table
  of known models (`MODELS` in `beacon/lib/bot.js`): Sonnet 5.6, which cannot turn thinking off, is asked at `low`
  effort with 1,024 tokens above `max_tokens` for the thinking, Sonnet 5.5 with `between_tools`, both priced in the
  built-in table. The default Haiku's request is unchanged. `beacon build` refuses a model it does not know by name.
  Both Sonnets list at 20 times Haiku's rates (10 times for a cache read), so a site's `cap_usd` holds far fewer
  conversations on one: raise it with the model.

- The overlay keeps a laptop's transcript receiver key when the laptops row is indented with spaces or tabs;
  generation, cleanup and checking share its normalized fields. The receiver suite aborts before cleanup on
  failed or empty temporary-directory creation or failed path resolution.

- Document the existing credential wall for `regatta/jev.env` and its `.jev.env.*.tmp` files in the chart and guard docstrings (jev-gates-split S9).
- ship-order S5 (2026-12-30, `docs/ship-order-2026-12-29.md`): `hosts`'s `ENTRY_KEYS` keeps `ship_at` on open queue
  entries while confidential entries still strip it (`tests/hosts.sh`).

- `burst describe` treats legacy preemptible VMs as Spot evidence with `STANDARD` or an omitted provisioning model.
  Torn yard paths respect their known project and zone, keeping same-named CI VMs elsewhere described, billed and
  counted; an unmatched scoped entry freezes target authority (spend-guard-s2-redo S16 fix round).
- `ops bound` can judge a later main commit naming a bug's exact key or logbook reference, including a side commit.
  Reporting branches, effective `Left:` claims and later sightings still defeat the proof; combined evidence shares
  one judgment and is revalidated at close (ops-prune S7). Every changed path is guarded before patch content is read;
  a change to relevant tree entries during judgment defers the close, and a new judgment sees the later diff.
  Missing ancestors and directory IDs do not invalidate deletion judgments when unrelated siblings change.
  Proofs through symlinks at the cited path or its ancestors defer before judgment and at close, since tree entries
  cannot track the target's contents. A file present in the cited commit that later leaves its path also defers,
  including directory replacements, since its moved contents are unbound; a deletion or directory replacement by the
  cited commit itself is judged. Changelogs, docs, rules and the allowlist are no part of what is bound, unless the bug
  names the file, so a line of other work buys no new judgment; a skill is bound as code is. The judge reads the files the bug names first, then other
  code, and what a long message says round the bug's key. A later main commit's `Left:` of the bug outlasts the key
  commits before it, and a later one that leaves the bug or gives no proof is named to the judge, as is a named file that moved, whichever proof is
  left. In a file the bug names, the hunks holding a symbol it names come first, and a reason naming a commit that is no proof closes
  nothing. Policy 8 invalidates earlier cached decisions. Both arming switches remain required.
- Spend guard evidence judges every machine by one yard list, so none is billed twice; ends a yard machine's old start
  request; drops the observation of a machine settled and gone; asks for no price of a family the Spot table never lists
  and says why a refresh failed. A VM moved to the yard list drains no account, a table named by `--prices` is used as it
  is, a reader names the VM whose units did not read, and an old queue reading is refused. A VM authorized again gets a whole unread grace for a start still open
  (spend-guard-s2-redo S16, landing review).
- Spend guard evidence scans malformed `gcp` containers for intact yard identities and resets relisted clocks and
  power after an empty saved binding, preserving requests, drains, holds and dead marks (spend-guard-s2-redo S16).
- `secrets_guard`: close `regatta/jev.env` and its `regatta/.jev.env.*.tmp` temp files to agents across every CLI (file tools, globs, Grep and recursive copies; jev-gates-split S8).
- `scope_console.health_one` calls `common.scope_sheep(..., mode="scope")` so a repository `sheep.repo_teams` override keeps the
  scope console receipt compared against the scope default after the same fences (repo-sheep-team S1).
- coding-scope S9 (2026-12-30): `health_ff.py` now discovers both `common.overlay_root()` and `atlas/layer` beside
  `lighthouse/ff`, registry repos, node clones and `regatta_root()`, so a flipped host fast-forwards both the new
  overlay and the layer (`tests/health_ff_test.py`, `tests/health.sh`). `libexec/overlay --check --overlay` grades a
  data-only overlay checkout on a scratch config dir (config tables, links, machine-file check on `$SELF`, settings,
  registry including `regatta/guarded`, script modes and workflow opt-in) while demoting host, Drive/vault and layer
  rows to `--`, failing a `links` row whose target the overlay lacks, and skipping the host's Claude settings,
  accounts, secrets, clock, LaunchAgents and scheduled jobs, for the overlay repo's CI; plain `--check` and
  `--check --own-repo` now check both `$SELF` and `$LT` (when split) for machine files and `.claude/workflow.json`,
  and `settings/user.json` validation clears any copied `env-keys.json` link before using `$SELF`'s copy.
  `tests/overlay.sh` runs on a data-only overlay without `bin/`, reading kept shims from `wharf-runs/launcher-bin`
  when present or reaching the modules and `regatta shim` directly.
- Spend guard evidence accepts fully yard-filtered empty caches, retains parser defaults in the decoded view while
  preserving raw inputs, excludes intact yard identities hidden in nested duplicate values, and resets skipped SSH
  unit clocks even on queue failure (spend-guard-s2-redo S16 review fixes).
- `burst`'s `describe()` preserves unrecognized provisioning models and malformed machine types as unknown in spend guard
  evidence, so they cannot stand for a confirmed non-Spot VM or an observed shape (spend-guard-s2-redo S16).
- `overlay` applies the transcript receiver list's per-laptop filter to indented value rows too;
  space and tab prefixes preserve destination stripping and the node's `--check` verdict.

- `overlay` wires plumb's `attention.py` on UserPromptSubmit, Stop and a question's PostToolUse too, for the owner's time in
  confidential scopes (`docs/owner-time-2026-12-29.md`), and `--check` names a login without it.
- `ops judge` exchange wired end to end (issue-loop S43): plain `ops judge` uses only the leased `refs/regatta/judge`
  exchange via `dispatch-queue judge` when `wharf-runs/queue-repo` is configured (bootstrapping `idle` once under a
  create-only empty lease paired with `ops-judge.json`, preserving existing `calls`; standalone S28 where never
  configured; failing closed if configuration is lost after activation). Added `ops judge --read` (Mac reader job,
  scheduled every 10 minutes from main by `install.sh --schedule-judge-read` with `LIGHTHOUSE_JUDGE_READ=1`,
  `ProcessType: Standard`, no `LIGHTHOUSE_DESK`, log `ops-judge-read.log`; `--remove-judge-read` unloads and removes it),
  read-only `ops judge --check-read` over SSH, and attended `ops judge --reset` on the desk host while off (exact-lease
  replace paired to the ledger, charging a full week's cap on a lost ledger). `ops arm` now passes `ops_land.switch` a
  fresh generation and `ops-arm.lock`; `--off` stops every later admission without needing the ref, while one turn
  admitted before `--off` may still finish preparation and run, counted (`tests/ops_judge.py`, `tests/ops.sh`).
  A first activation cut short is finished by the next pass (an id saved before the ref is created), and `--reset`
  keeps a ledger that did not read beside the new one. Until the desk's first armed pass creates the ref, `--read` exits 0
  saying so; a ref lost after that is the desk's exit 3.
- `account`: a Claude login whose usage answer lacks its week can still be refused by the last week it read
  (unread-primary-over-bar, 2026-12-31). A get_usage success with every window null replaced the cached reading, so the
  primary's and a tenant login's "limits unknown … runs it rather than nothing" roads started builds on a week already
  past its ceiling. Such an answer is still stored and judged as it is, and carries a note of the last week read
  (`last_week`), through further blank answers, until one has a week or that week resets. The note only refuses: a week
  at or over the bar for the work (soft, hard, overdraw, drain line or lend) does, with `(last read 14 min ago)`; so
  does a week read beside a lost 5-hour figure. Under the bar the login is "limits unknown", as before. An older
  version that writes the record drops the note (`tests/last_reading.py`).
  The note also ends 12 hours after it was read (week-note-expiry, 2026-12-31): a week refreshed early, or a soft bar
  whose pace has caught up with it, no longer keeps a login out for days of blank answers. A week read by a slower probe
  is noted on a blank answer begun after it, not dropped; a ship pinned to an unread login past its lend bar moves only
  off the primary, and waits elsewhere, as before the note; and an overdraw refused past the lend bar says so again
  where the login also has its own live `week-max` line.
- `account.judge` lets an ongoing caller relax the 5-hour pair's soft bar and pace while keeping every hard and
  weekly ceiling. The default verdict and pick's words stay the same; limits listings mark a refusal by that
  soft bar (`window_soft`) and give an Antigravity login's 5-hour hard ceiling (`window_hard`), every layer read.
- `libexec/overlay` (mirror-push-split S24, 2026-12-29): `config_values` writes `wharf/transcript-mirror-to` only on
  hosts listed in `regatta/laptops`, stripping each item's `<laptop>/` prefix for that laptop's own items and omitting
  the key elsewhere; `--config` removes the key on non-laptop hosts and on a laptop whose items or whole row left
  `values` (and refuses bad items), and `--check` fails such a laptop's standing key, any
  non-laptop holding `wharf/transcript-mirror-to` or any item in `values` naming no listed laptop.

- `ops judge`'s Mac reader pass (`ops_judge.run_read`, `read_pass`, `ref_call`; issue-loop S42, library only until S43)
  fetches the single offered ask, asks S41's desk preflight before any GitHub call, reconstructs the question locally
  with a stateless `Judge`, leases the ask only after preparation, confirms the winning row afresh, and asks S41's
  admission hook inside `turn()` right before launching Codex (`COUNCIL_SLOT_WAIT=0`) or Antigravity. Only a proven
  pre-start refusal falls back under a fresh admission; minimal S38 answers (including `no-start` and `unanswered`) are
  returned to the ref, with failed writes exiting 3, zero logbook writes, and no local judge state. A take that starts
  nothing is answered `no-start` at once, so the desk drops its charge instead of waiting two hours,
  unless the ref cannot be reached.
- `careen`'s live roll is connected (node-autoscale S12): `careen tick` runs only armed (`lighthouse/careen-arm.json`)
  on the desk host (refusing sessions first, roster nodes, non-desk hosts, `--fixture`/`--config`/`--now` and unreadable
  arm records), moving one due node from `lease` through two empty samples, last re-read of lease/rows/ssh, `sync`,
  `recreate-instances`, full roll proof (first four reads plus cgroup v2 `cpu.stat` ended-runs CPU at 0 and root `df` at
  or above `disk_min_gb`, default 20 GiB) and `lift`. Long phases renew the lease and ping `deadman` (`DEADMAN_HOST=careen`)
  under `careen.lock`; disarm during drain leaves the lease to expire while disarm between clean and proof holds the node
  with `off --only-why`; sessions seen from the lease on are recorded in the ledger for G3. A lane under a person's
  off that ends by itself is no hold: no `failed` row is written, and each tick tries again until careen holds the lane.
  A disarm never holds over a lane a person opened before the recreation; one the cloud never made is called off once
  `boot_max_min` is over, its group is stable and the node itself answers on its old boot, its hold lifted; an arm record
  that does not read holds a node between its clean and its proof; the pending alarms are filed on every tick that is
  not dry. A SIGTERM ends the tick at once, its children first, while it reads the fleet too.
  A stop that comes while a child is being started waits for its handle, and a second one never cuts the cleanup. The agent
  CLIs are counted alone once more right before the recreation. A node whose lanes open during its proof, by a person or
  a lease that ran out, is not judged on ended runs' CPU, which may be new work, unless
  the newest `failed` row in the ledger names that CPU; one lane a person opens beside careen's lease counts as opened. A
  proof that fails takes an earlier `passed` row back whatever the lanes read. An unarmed tick calls the drain off where a
  person opened one lane beside careen's hold before the recreation, and so does an armed one whose reads miss. The arm
  record is read once more right before the recreation. A node that passed and was lifted is not held because its boot
  does not read, and an unproved one left open past its grace is held while the hosts' rows do not read. `careen log` shows an armed tick's pending alarms and refused ping. Where
  the ledger does not read, careen's leases are renewed, or held once disarmed, and a lease or hold left on one lane becomes a
  hold on both as the other opens, and so they are where the ledger or the ticks' log does not open or mend; once it reads, an
  unarmed tick calls a held drain off only where the node answers on the boot from before it. A ledger row that cannot be
  written stops its own node alone (exit 2): the others are still renewed or held. A held roll a person opened while careen
  is unarmed ends as `rolled` once its proof passes. The lanes are read once more right before the recreation. A drain a disarm ended is called off as no miss. The `recreate` row keeps the
  drain's last `stray` and `df`, and `careen log` shows what a live tick did and its errors, not what it planned.
- `burst`'s spend guard has its one verdict (spend-guard-s2-redo S17), which no command calls yet: `lib/burst_decide.py` turns
  one snapshot and one evidence pass into the state to save, the limits, the moves and a summary with no private text, and
  saves or sends nothing itself. A machine taken out of `burst.json` that still runs counts once in vCPUs, region and burn
  until it is down, and one of unknown size holds both accounts. An unread VM of one account no longer stops the other's
  starts and drains; a queue read in part may start and never stops; an unread state or bill moves nothing. `overdue()` is split
  into what it changes and what it says. Without a guard the live tick does as before.
- `burst`'s spend guard separates evidence gathering from authorized targets (spend-guard-s2-redo S16), which no
  command calls yet: `lib/burst_evidence.py` excludes current and recorded yard identities (torn and extra lists
  included) from configured, cached last-good and detached inputs, limits SSH reads, pins, address refreshes, roster,
  cleanup and power to S1's `vms` and `drain` (and starts/call-offs to `vms` alone), keeps unnamed VMs for capacity
  without spurious `UNITS_UNREAD` alarms, refreshes dated Spot prices before describes (`max_age=0` past `review_by`,
  readers save-only), samples `asked_at` immediately before one canonical describe pass reading `scheduling.provisioningModel`,
  preserves failed observation ages/shapes and still-fresh cached units for unread VMs, follows removed async starts by
  `where` until settled and confirmed down, resets stale clocks and `power` on relisting, and settles a yard-joining
  machine's open CI bill once. Without a guard mark no move, bill or state changes; the `--json` answers gain `spot`.
- `ops issues`: a session starts on the login picked for its repo (`--account auto`), no longer on the desk's own.
- `ops issues` (`lib/ops_issues.py`, pr-desk S13): the desk answers issues and their comments, from the rows `ops ingest`
  wrote, on repos outside a confidential scope. Who wrote decides: a person the repo knows gets a session in the repo's own checkout, a
  stranger a draft the owner approves, ours and bots nothing, and `no-agent` wins. The desk posts, after a check that the
  reply tells nothing its readers may not see; money, access, promises and giving someone work are held as a card, which
  the owner's assignment of the machine account sends, and closing the card, or 14 days, drops. `prs.json`'s `issues`
  sets `rules` (the default), `all`, `notify` or `off` per repo or scope, and a name there that is neither stops the pass. **It is on where the desk is armed and `prs.json` stands**; the first
  pass is a baseline.
- `scratch_allow` approves the measured read-only sed and utility chains over the current
  session's own saved tool output. Its separate proof binds the active login, repository and
  session, requires a readable scope registry and refuses confidential repositories, links,
  redirects and writes; the scratch file-work allowance keeps its existing boundaries.
- The beacon redirect fixture publishes its bound port like the page and status fixtures; status readiness watches
  its own process. Careen's managed-stop regression now drives the cloud stand-in through stop and start writes,
  checking the provider's changing running/stopped counts without replacing the fixture between calls.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- `reef` never moves a run cap of 0, the owner's pause: neither back inside its bounds nor by load. It reads the
  cap again right before a write, and a 0 read there stands. `reef plan` names the key that paused the host. `reef seed` writes no line from a 0,
  and a new node's one seed waits for a positive cap. A builder's 0 that no key explains (its owner's cap does not read)
  is unread: reef used to write the range's floor over it. Ranges still start at 1, so reef makes no pause itself.
- `burst` caps its queue reads using the remaining budget reported by GitHub Actions. The probe,
  runs, jobs and stop checks share one login even when the desk supplies no token; a stored git
  credential that GitHub refuses moves them all to `gh`'s login. The gate that holds a new drain on a
  low budget judges the same number. The general
  rate limit can still show room when runs and jobs have spent their hourly allowance. Its role
  fixtures pin registry freshness so a containing scratch checkout cannot alter their role verdicts.
  The reading setup is factored out to keep the tick coordinator within the function-length limit.
- `burst`'s spend guard can bill and track its VMs by machine (spend-guard-s2-redo S15), which no command does yet:
  `lib/burst_bill.py` keeps the bill by `where`, so a rename or a swap moves no money and a machine that takes over a name
  pays for itself alone. One that `burst.json` lets go of while it runs, stops or still owes is described and billed on
  until it reads down. Each new ledger row says its machine and its name of now, and old rows are matched by the machine
  their name was. A re-arm bills a machine that was down for proved runs only. Without a guard mark nothing changes.
- The overlay's installer links the owner's account skills from the vault's `account-skills/`, one link a folder that
  holds a `SKILL.md`, once `account work-skills` says no employer login loads the shared folder; `--check` fails while such a
  link stands and one may. None on a yard node, whose logins share one folder, nor where the tenancy or the
  account registry is missing.
- `quiet-account` reads and writes a login's disabled agents through `user/<uid>` where it has no desktop session, so
  a quiet login on a Mac whose console another user holds reads `ok`, not `owed`. Where neither launchd domain gives a
  list it says `not verified` and exits 4. `--fleet` runs in this login itself, with no ssh, for the alias the fleet's
  keys give this host (a bare one ssh's config does not know is `not verified`: list it as `<user>@<host>`), and `health` posts an alias out of reach, or not verified, once a week, as it does an owed one.
- `careen` counts running, stopped and suspended targets when checking singleton group membership, so a managed
  stop's `0` running and `1` stopped permits starting the retained node. Invalid counts and partial lists still refuse.
- Lighthouse's CI fixtures publish HTTP stub ports after binding and create the submodule Git directory's parent
  before initializing it, avoiding the beacon port collision and account fixture error reported by the suite.
- `account` stops new work before the three-day sign-in end window: every reader uses
  `loginExpiresAt − 3 days`, with `login_min_left` still added before that cutoff. Refusals name
  the window's dates for each login. Health posts the shared renewal warning before the walk
  refuses the login, including with larger budgets; setup-token end dates stay at mint + 365 days.
- `vendor_hook.py` lets an unattended Antigravity turn's `run_command` leave its sandbox for one thing: one plain gh command
  started by the gh gate's own path, which the gate's policy passes in remote-only mode, from a turn whose run record says
  remote-only. Anything else with `BypassSandbox` is refused, a bare `gh` with that path as the hint, and so is a call a
  guard did not judge, or any on a login whose SHELL is not sh, dash, bash or zsh (vendor-github-parity-redo S6).
- `vendor_hook.py` refuses a vendor's file tool a write into `.git` in any case of its letters: a Mac's disk opens `.GIT` too.
- The overlay's installer, run from a login still on the shared `skills/`, links into that folder by its own path, so a
  login that `account work-skills` re-points in mid-run gets no link in its new folder.
- `careen` renews an intact parent lease when its builder lanes inherit `off:NODE`; builder exclusions apply only to
  the first lease. Renewal still checks both marked, unexpired parent lanes, and reads back the queue's switch write.
- `careen` has its writing adapters on stand-ins (node-autoscale S5): the group's three verbs, bounded ssh, and
  marker-matched lane writes with fresh reads before renewal and after a lift. Desk dry ticks hold `careen.lock`
  across their ledger/fleet reads, plan and log. Live callers heal ledger tails before reading; dry ticks mend only
  their log. Alarms have a durable outbox
  and adopt a filing whose receipt was lost. The live tick stays refused until the roll is connected.
- `careen` reads live (node-autoscale S11): `plan`, `tick --dry-run`, `status` and `log`, from dispatch's own verbs, gcloud
  describes and one ssh a node. A dry tick puts what a node's rows say waits beside the queue's entries it could start,
  and keeps that in the desk's own log, `careen-ticks.jsonl`, on the desk alone and never from a session. The live tick is
  refused still.
- `hosts` keeps slot-share membership and pool load unread when a listed entry cannot be inspected, instead of reporting zero peer load.
- `ops bound`'s prune has its git readers (ops-prune S3), which no pass calls yet: which commit of main may prove a bug
  over. It is on main at GitHub's own head, its own time is past the last sighting or reopening and, but for code that is
  gone, the filing, and neither it nor a merge that brought it in belongs to the pull request, or the topic, that reported the bug, or says
  `Left:` of it. The same is asked again, on nothing kept, as the bug is closed; what does not read defers that one bug.
- `burst`'s live tick picks its road from one reading of the config, the arm record and the state, taken under
  `burst.lock` (spend-guard-s2-redo S14). With no guard mark it is as before, but a state file that is a dangling link
  now takes the stateless road, since its target may have held the only mark. `spend_guard: true` before adoption keeps
  billing, drains and the ceiling's stops, holds every start, call-off and keep-alive wake, and alarms. A mark in the arm
  record or the state, or an arm record that does not read, moves and rewrites nothing, alarms and exits 2. On such a host
  `burst arm` and `--check` refuse, and `--off` keeps the map and the restart holds and refuses while a VM is up or unread,
  or while the config is gone, or it, the map or the state does not read, unless a person adds `--vms-stay-up`. Where the arm record does not read, or is lost beside a guarded state, `--off`
  refuses whatever the flags, until a person repairs it.
- `careen`, new: the rule that will roll the cloud agent nodes one a night in the quiet hours, and `careen plan --fixture
  DIR`, which says on kept readings what a tick would do and why.
- `ops judge`'s live check of the desk's switch, a library nothing calls yet (issue-loop S41): before a Mac reads an
  offered bug, and again right before each vendor starts, it asks the desk itself (`ops_judge.admission`, over ssh by
  orca-host's alias, or here on the desk). The desk answers from its own files alone: its role, `judge-max`, the
  logbook, the standing question and last the switch. An answer allows one start within five seconds. `ops arm
  --off` will be written at once and then wait out a start allowed before it, never a vendor. `ops arm` itself is unchanged until the last step.
- `ops judge`'s desk half of the exchange, a library nothing calls yet (issue-loop S40): `ops_judge.exchange` keeps one
  ledger beside the judge's own state, saves a question and its place in the week's cap before it is offered, and
  settles an answer only once it is saved, retired and acknowledged. A crash or a lost reply at any of these steps is
  finished by the next pass, with no second read, handover, close or comment. Targets and their bugs take turns, a
  reopen clears a bug's weekly delay, and switching the judge off stops a close or a handover up to its last write.
- The spend guard's pure input decoder tells a clean first use from lost adoption evidence (spend-guard-s2-redo S13):
  `lib/burst_decode.py` answers legacy, unadopted, guarded or fault from supplied file contents and read errors. A fault
  keeps every source and permits no move or save; one account's policy fault or bad saved entry stays that account's. A
  positive notice reading without its trip, a key lost from the saved guard and recursion after parsing are faults. A
  config that does not read beside a whole guarded record keeps the guard on, with no target named. Physical bindings
  and stop memory now count as marks of adoption. No command calls the decoder yet; adoption stays disabled.
- `burst`'s spend guard can keep the live state by machine (spend-guard-s2-redo S12): `lib/burst_guard.py` turns a state kept by
  project/zone/instance into one by the config's present names, and back on every save. A renamed VM keeps its requests,
  drains and holds, one that takes over a name starts with none, and what belongs to a machine the config let go stays on
  record until a person settles it. The first import takes only names the last tick billed on a verified machine. Nothing
  calls it yet, so `burst` runs as before.
- `hosts` includes an explicit `segments` limit in the headroom line it sends to the Engine room.
- `account`: an Antigravity quota bucket's window is read from its `window` field, then its `name`, never its
  `description`. A weekly bucket whose text said it refills in "6 days, 5 hours" was filed as the 5-hour window, so the
  week read none and the row's week ceiling was judged at 0 %. A cached reading is replaced by the row's next probe.
- `ops bound`'s prune has its judgment (ops-prune S4), which nothing reaches until a reader finds a commit (S5): one
  question to the model row `lighthouse.prune` for each new set of a bug's words, sightings and commits, at most 20 in any
  24 hours, failed ones too, its place saved before it starts. The answer closes the bug only where it cites one commit it
  was shown, proved again under the close's lock; the comment gives that commit, main's head and how to see it. A guarded
  logbook's or target's words go nowhere.
- `ops bound` closes a bug whose file is gone (ops-prune S5), where both arms stand: the commit that removed a file its
  `Where:` names from main for good, through a merge too, goes to the row `lighthouse.prune`, and the close proves it again. No
  proof: a file that moved, in one commit or several, whose lines other files of main now hold, that a longer path or a link
  may stand for, or that the branch the bug was found on may bring back. The judge is told of the
  other files the report names, and where lines of the removed one still stand. A change with a credential's shape in it is never
  sent, and any comment after the commit, bar a tool's own note (it ends with the tool's marker), leaves the bug open and unasked. Each
  git read gets the time the pass has left, and a pass goes on with the bug the last one stopped at, so neither a slow repo
  nor a spent day holds the others back. Cases: `tests/ops_prune_git.sh`.
- `reef` judges a line's cap by the load the line names (node-autoscale S2): `load=own`, or no word, is this login's
  runs' share as before; `load=pool` is the slot share's, read from a sixth number `hosts` now keeps in each history
  point; `load=whole` is the machine's. An owner row's cap is its machine's total, so on `whole` it steps down for the
  shells an ended run left, and its step names them. An older reef refuses a line with the word: update a host first.
- twin-green (2026-12-27): the node identity handover case prints a skip on installations without the held node installer;
  the private tree still exercises the handover.
- `health` drains the override read's report before judging a missing-notice alarm: an early `grep -q` exit under `pipefail` could lose the match and suppress its bulletin post; the case now forces that failure with a large report.
- `reef seed --rows`, on a node, writes each row's line from the machine's cores: the owner row's with `load=whole`, or
  `pool` where a CI runner runs, and each builder's as that user through sudo. It replaces a line reef seeded, keeps one
  set by hand, writes none where the owner took one off or the run cap is 0, and names a line keyed to a name no row
  carries. A run cap set by hand and held outside the old range stays held while it is outside the new one too; inside
  it, the seed and its dry run say reef moves it from then on.
- git-256-wording (2026-12-29): `account pin` reads git 2.56's words for a `.git` file whose folder is gone as it reads the older
  ones: no repo there, so a pin written for the worktree that was there no longer holds. Any other git error keeps the pin.
- `ops ingest` follows GitHub's pagination links on fresh and unchanged pages of issues and comments.
  Open registry repos on github.com use conditional GETs. Other hosts, a renamed repo, beacon's sink (its contacts are
  never kept on disk) and a listing that ends on a full page stay on `gh`.
  Unchanged pages cost no hourly allowance. A failed page leaves the repo's cursors in place and the summary says why.
  An ambiguous continuation refuses the repo instead of accepting a partial listing, and one deadline a listing covers
  its cache lookups, pages and retries.
- The primary fast-forward pass no longer counts an untracked session worktree folder as uncommitted work, in repos
  on the workflow or off it, with wharf or without. No ignore rule is written, so git still refuses a fast-forward that
  would overwrite session work; other untracked files and tracked changes still block the pass.
- `health` says once when a model-gate site failed every call for a day: 20 or more `error` rows in this host's
  `gate.jsonl` in 24 hours and none `ok`, the gate's own refusals not counted. The bulletin line names the sites, the
  day's counts stay in `health.log`. A posted site has recovered only once it answers. `HEALTH_GATE_ERRORS=off` skips it.
- `account`: an Antigravity row's `plan` is agy's quota description only when that is one line of at most 32 characters,
  else none. agy may answer with a help paragraph there, which `account limits` and `account check` showed as the plan. The
  row's windows read as before, and a reading cached with the paragraph is replaced by the row's next probe.
- north-star-readers (2026-12-28): the overlay's `--config` keeps a plain `sextant/north-star.json` that differs from the
  overlay's as `<file>.before-link.<time>` before it lays the link, says so, and `--check` names the copy until it is gone.
- The sessionpipe refusal names `/finish` or wharf's `reviewed` for a pull request's body, since checkpoint refuses the raw gh form.
- names-open S19 (2026-12-27): removed display name guards across `bin/hosts` (deleted `name_guard`, `spelt`, `.words`;
  exposing independently known repo and/or topic names and projecting in-hand eligible records confidential when only
  registry classification fails, while keeping unread samples unknown and local stores out), `bin/drain` (`host_runs()`
  now flags list-shaped `fence.unreadable` / `fence.runs_unread` host rows as unread without inflating `confined`),
  `lib/scope_console.py` (printing scope labels directly in `health()`), `bin/ops` and `lib/ops_intake.py` (sorted
  unique `repos` without `unnamed`, retaining unregistered Project `nameWithOwner` slugs with null local key and URL,
  listing all known fenced keys in `classify`), and `bin/drive-limits` (persisting established repo names separately
  from glob/unlisted folder counts so `note` renders without core or policy access, using root evidence only for old
  mixed `keys` records); switched `lib/ops_judge.py` vendor-fencing action checks to `common.repo_action_guard`;
  deleted `lib/said_names.py`. Closed S16's two overdraw-note gaps in `bin/account`: `repo_name`
  now resolves gone folders to the longest registered key above them or `(repo not known)` (R5), and `_overdraw_record`
  drops both host mentions on confidential nodes while keeping them in `overdraw.jsonl` and on ordinary hosts (D2-A);
  a registry missing where the host must have one fences the note as a torn one does. `hosts`' text says a registry did
  not read, and a queue entry's typed repo key keeps its name where no folder here can be asked and none
  above it is a checkout or a registered repo, whether the registry reads or not.
  `account`'s note does the same where the registry does not read, and no note waits for another registered key's folder, which may
  link onto a share that has stopped answering: a child resolves such links for 5 s, and no answer reads as fenced.

- An employer login gets a skills folder of its own (2026-12-26). Its `skills` used to link the default dir's one folder, so
  a private skill linked there loaded in the employer's sessions too. It now links `skills-work/`, which holds a link per
  shared skill, `synced/` included, bar those inside the vault (`lighthouse/vault`) and those that cannot be read. The new
  `account work-skills` fills it and re-points those logins (`--check` changes nothing); `account add`, `account setup`
  and `orca-sync` do so for the rows they wire, and `account check` and `doctor` report an employer login still on the
  shared folder, a vault skill found in `skills-work/`, and a missing `/finish` there. A login stays on the
  shared folder while `skills-work/` lacks a `/finish` it could link, never for one that does not read. The overlay's
  installer leaves that folder's `/text` to the verb.
- The outbound guard counts wharf's `pr close` among the `pr` verbs that write: a session inside a confidential scope
  may run it only in a checkout whose `origin` the scope owns, as `pr rerun` and `gh pr close` already were.
- vendor-github-parity-redo S4 (2026-12-26): `hooks/tool_path.py` writes idempotent shell lines to `$CLAUDE_ENV_FILE`
  putting wharf's `gate` folder first on Bash PATH, exporting `GH_TOKEN=gh-gate`, and setting `GIT_CONFIG_COUNT` to
  `!<gate>/git-credential` (preserving pre-existing entries) where the host's helper is `gh auth git-credential`; where
  git does not say whose helper it runs, neither the gate nor the no-token value is set. The package managers' lines are
  written first, so a core or a git that stalls costs the gate alone. `account run-with` refuses a GitHub token for `gh`
  behind the gate, which would drop it and answer with the host's login, and `tokenstore.warnings()` says so for any other
  command.

- `ops bound` shares its reversible `not_planned` close, recovery and `--reopen DATE` path between `expired` and `pruned`
  closes (`ops-prune` S1, no automatic prune caller yet): extracts `Pass.close_not_planned` from `Pass.expire` (forbidding
  `fixed`/`expired` on the prune route and verifying `not_planned` on readback), fixes the prune comment opening words
  (`PRUNE_HEAD`) and extends `ops_land.BOUND_MARK` with `pruned`, adds `logbook_confidential` to fence registered and
  unregistered confidential logbooks (aliases, basenames, case variants, globs and overlapping scopes) and torn guards in
  `plan` before any read (including `--reopen`), preserves target distinction for recurring bugs through `Pass.read`, skips
  bugs with any owed `ops judge` verdict in `Pass.alone`, bars repairs and relabelling on repos with unread fixed counts,
  and tracks `pruned` counts separately from `fixed`, `bound` and `forgotten`. Cases: `tests/ops_prune.sh`.
- `ops_judge` factors S28's candidate, prompt and verdict logic into shared desk/Mac helpers (`Judge.candidate`,
  `prepare_question`, `reconstruct_question`, `verify_answer`, `parse_verdict`, `question_digest`, `path_digest`,
  `file_guard`, `prompt_guard`, `repo_fenced_why`; issue-loop S39, dormant until S43). `git log -p` now pins
  `--full-index` and fixed `diff.*`/`log.*` settings so two clones of different size and git config produce the same
  question digest; both logbook and target repos are fenced through the core's full `repo_name_guard` and confidential
  scope checks across aliases, paths and main checkouts, failing closed on resolution errors, symlink
  loops and a checkout around the folder that git cannot read; pure file and prompt guards run without `council()`'s
  macOS seatbelt wall.
- remedy-wall S7 (2027-01-01): `account` counts a vendor build's remedy run on the Claude login dispatch picked for it
  (the record's `remedy_account`), never on the build's own provider, and `hosts` names that login on the run's row
  (`tests/drain_line.py`, `tests/hosts.sh`).
- `ops bound` closes a recurring bug whose key was quiet (`ops-prune` S2): once S13's table, its openings not drained yet
  and the bug's own comments and reopenings show its key quiet for seven days, none of them before the arming, the bug is
  labelled `pruned` and closed as not planned, with no model and no clone (the new `lib/ops_prune.py`). S13's intake and
  recurrence locks are held from the last look through the comment, a busy one leaves the bug to the next pass, and state
  that does not read, a failed intake of the logbook included, is an `unread` row, never a failed write. An outage GitHub
  shows since that intake keeps the bug open, and an intake that starts over (`began` in its state) starts the seven days
  anew. The comment names the class, the key and the dates; the desk's state keeps every date it was judged on. Dry until both `ops arm` and `ops bound --arm` stand.
- beacon serves a site that is not its makers': the built widget carries no comment, and no default credit, name or
  prefix where the config gives its own (`attribution`, `bot_name`, the new `prefix`, which names the widget's element
  ids and storage keys; the default leaves a live site's as they are). `form_only` is a site with no bot: `/widget.js`
  and every `/chat` route answer 404, no sitemap or model key is needed, and the form and the mail door work as before.
  `wrangler.toml` says `preview_urls = false`. The widget's stylesheet is built in script, so a site's style policy
  needs no `'unsafe-inline'` in a current browser.
- zero-limits-split S1 (2026-12-26): `hosts` names the run cap among the limits a paused host (a cap of 0) has met; a cap that
  did not read stays null (`tests/hosts.sh`).
- The overlay's installer carries its overlay's edits up to 2026-12-26 (coding-scope S6's carry). A Mac that owes its
  claude-host sitting fails `--check`, and `--schedule` ends with that sitting when run at a terminal there; a new
  Brewfile or host page in the layer fails `--check`; the rule that lets a session run the core's `secrets paste --hand` is in place; a role
  closed on its own home fails `--check`; `--hooks` wires `scratch_allow.py` in every login dir, in one place, and
  `--check` fails a login without it; `--schedule` leaves a reaper that is mid-pass alone; and a moved night no
  longer dates trim's stamp, so a failed week's trim is tried again on the new home. `--hooks` also wires atlas's
  `memory_links.py` at session start, once the vault's memory folder has its repo's new name, and `--check` then fails
  a login without it; a settings file `--hooks` would skip is named unreadable there and on `scratch_allow.py`'s row, not missing.
- `bin/health` runs `lib/stalls_archive.py` daily (`HEALTH_STALLS_ARCHIVE`, on by default), reading the fleet queue's
  whole moves log (`dispatch-queue moves --json`) and appending new `depart` and `put` rows, deduplicated by `uid`,
  to `$STALLS_ARCHIVE` (else `bench/stalls/moves.jsonl` in the core's log dir), logging the oldest row read; a non-zero
  exit or unreadable archive is logged and adds nothing (jev-gates-split S12).
- `--callers` and `--check` count an evolve findings file (`evolve/<day>.findings.json`) as a record that quotes paths, never a
  caller of them (coding-scope S6).
- `bin/health` runs `lib/jev_drift.py` daily (`HEALTH_JEV_DRIFT`, on by default), posting once when a Jev site in
  this host's `gate.jsonl` (`provider: "jev"`, `status: "ok"`) answered outside its measured `TAKES` in the last 7 days,
  whatever it answered since; an unreadable log exits 2 and keeps any posted state (jev-gates-split S3).
- `secrets_out` now guards `gh` and wharf's `pr` from inside a confidential scope (cr-s2-redo S3). What only reads passes
  anywhere: `gh`'s reading verbs, a plain `gh api` GET, a GraphQL query typed out, `pr`'s other verbs. A write passes only
  on repositories every enclosing scope owns; `gist`, `repo create|fork`, `repo edit --visibility` and their REST forms,
  `--org`, `--user` and a GraphQL mutation never do. A write that names no repository goes by the checkout's `origin`, and only where the call
  leaves no doubt of it: from its own folder or behind one literal `cd ABS &&`, with no other folder change, no option of
  `env`, and no mention of `GH_HOST`, of a `GIT_` override, of another `HOME=` or of `GH_REPO` but as an assignment in front of that `gh`.
  Anything else is refused with the form that passes, never followed through the shell.
- `account-tokens` tells the `link-logins` it runs on a node to test no held builder (`NODE_UP_NO_RETEST`): that test takes
  minutes, and the call is given 60 s, so a delivered token could be reported as failed (agy-node-ready).
- `ops bound`'s row a repo gains `filed_week`, the takeable bugs filed in the last seven days (null where
  `lighthouse/bug-bound-days` is under seven), and `lib/ops_land.py` gains `fix_costs`, each fix branch's cost in the usage
  records: helm's backlog starter reads both (backlog-flow S5). A fix run's `helm-riders` comment starts anew the expiry
  clock of each bug it names, so a latent bug being fixed as a rider does not expire meanwhile.
- The overdraw note names the repo in every scope. The logbook issue used to say "(not named here)" for a confidential
  scope's repo; it now gives the repo's name, a worktree's by its repo. The job, the path and the other logins' skip reasons
  stay out, and `overdraw.jsonl` keeps them on the host. The owner, 2026-12-25: "Names themselves are never confidential."
- vendor-github-parity-redo S12 (2026-12-26): the SessionStart hook (`tool_path.py`) stamps the start folder's GitHub
  repository and branch into the session's run record at every start event, for the gh gate (dormant until S4). A session
  start runs two more gits, two seconds each at most.
- `secrets_out` lets a push from inside a confidential scope name its checkout and its address (cr-s2-redo S12). One
  literal selector passes (`cd <absolute path> &&`, `GIT_DIR=<path>`, `-C <path>`, `--git-dir <path>` or
  `--git-dir=<path>`), and every Git query then reads that checkout; so does a direct HTTPS, SSH or scp address, typed or
  a default, judged once the login's longest `pushInsteadOf`, else `insteadOf`, is put in. Refused: two selectors, a
  relative `cd` or one with `..`, a path on or through the NAS root, an address that is a configured remote's name (or a
  legacy `remotes/` or `branches/` file's) too, an ssh address with an encoded user part, and rewrite rules that conflict. The hint now shows `git -C <absolute-path> push -u origin claude/<branch>`.
- `secrets_out` now guards `git push` from inside a confidential scope (cr-s2-redo S11): a recognized push passes only
  as one standalone literal call in the current checkout to a configured named or default remote whose effective push
  addresses (from `git remote get-url --push --all`, with NUL-delimited config checked first for embedded line breaks)
  all belong to every enclosing confidential scope (by the registry's `github` names, or for `origin` alone when the
  checkout's real Git common directory matches an unnamed member, still requiring a valid HTTPS/SSH/scp network address).
  Folder selectors (`cd`, `-C`, `--git-dir`, `GIT_DIR`), direct addresses (including in defaults), inherited
  `GIT_DIR`/`GIT_COMMON_DIR`/`GIT_WORK_TREE` (even empty), compound/wrapped calls, unknown flags and NAS-touched paths
  are refused (S12, above, lifts a single literal selector and direct addresses). `fence()` logs the refusing scope on `out` rows and
  counts unread push text as `out?`. Past the hook's budget no Git probe runs: only a selectorless call with no target or
  literal `origin` passes when the event cwd lies inside every enclosing scope by text. A Git probe that stalls refuses
  before that, and so does a remote with a `vcs` helper.
- `secrets_guard`'s refusal hands the road for a value: `secrets paste --hand <file> <KEY>`, by the path an allow rule names,
  in place of "name the key and the file and ask" (secrets-paste-split S3). Where no checkout gives that path, or past the
  budget, and for a file in any other folder than `regatta/secrets`, it says to ask, as before.
- `burst`'s drain no longer stops a runner that has just been given a job. Between taking a job and starting its Worker a
  listener reads idle to GitHub's busy list and to `pgrep` alike; the drain now also reads the listener's own log, and looks
  a second time with the listener frozen before it ends it. A listener that cannot be read is left up. Two CI jobs were lost
  so on 2026-12-25 ("The self-hosted runner lost communication with the server", no step run).
- `bin/agy-proof`: under `agy-kit`'s launcher (`AGY_KIT_COMMAND`) the commands it prints name that launcher (agy-kit S6).
- Lighthouse's own summaries name a confidential scope and its repos (names-open S15): the daily health lines name the scope,
  `ops ingest`'s skip row and line and `ops classify`'s line name the repos they left out, and `drive-limits note` the repos
  whose folders are not verified. A repo the guard list holds is a count (`1 unnamed`), and no repo is named where the guard
  list or the registry does not read. A health line gives the marker, as before, for a scope's name the list holds, and for
  every one while it does not read; `ops` keeps printing the scope's name, listed or not. A registry missing where one is
  required is posted as unreadable. The Drive note judges its repos when it is
  said, not when `ensure` saves it. A health line's failure is told by how the line ends, so a scope named `stalemate` is
  no stale document.
- `health --ff-only` frees a checkout's object store of the locks a killed git upkeep left (`objects/maintenance.lock` and
  the commit-graph's and pack index's), past an hour and with no git upkeep running. Beside such a lock every
  `git maintenance run --auto` exits 0 having done nothing: one Mac's regatta checkout went four weeks so, to 789 packs and
  188,692 loose objects, and each history question took 150 ms where 17 do, which made the fleet queue's sweep an hour long.
  A lock that may be live stays and holds the fast-forward back no more than before. A lock that a clone of a local repo
  hard-linked is freed too, in each copy by its own pass (2026-12-25). Issue [sweep-serial-judge].

- The overlay's `bootstrap.sh --check --own-repo` prints an address in this host's `regatta/guarded`, on which `scopes
  check` now fails, as a `--` line: no records branch can clear it. One in the registry's own `guarded` still fails.
- burst's live tick can make every stop job-safe (`tick_locked`'s `guard_of`; spend-guard-s2-redo S5). With a guard no VM is
  stopped at the ceiling, on a ledger or a state that does not read, or for an overdue boot, until its units are held
  down and read empty and a whole reread of the queue lists none of its runners busy. What the guard withdraws stays
  withdrawn through a hold, a cooling, a silent ssh, a busy runner and a stop refused or unanswered; a stop it sent is
  remembered by the machine (`guard_stops`) until that reads down, and one its tick cut short goes back to its drain. A
  drain that waits is alarmed past `drain_max_min`, one that cannot begin after an hour. Its next tries, and the steps of
  a VM that gave no answer, take turns at the end of a tick, so one that hangs keeps no other waiting, and steps that
  do not all fit in a tick take turns too. Each stop follows, in its own tick, a step that writes the
  units' hold again and reads them empty, whatever took it off since. No VM stops on its way up or in its boot's grace.
  A call-off waits for a tick whose state saves. A boot stuck before it runs is never stopped: its alarm asks for a hand.
  The drain steps of a stopping account's VMs go before the other's starts, within 60 s of the tick; a first hold that hangs
  may put those starts off for a few ticks. No VM is woken to keep its runners registered. The roster shows every alias
  asleep, so burst alone touches their units. Nothing live passes a guard yet, and a tick without one is as before.
- burst's rule can take each billing account's limits (`judge`'s `guard`, `burst_limits.Guard`; spend-guard-s2-redo S4). An
  account that holds starts and calls back nothing, and its nodes leave the start order before anything is sized, so the
  other account serves the queue. One that drains or stops has its VMs withdrawn at once, held or cooling or not, and no job, hold or
  timeout brings them back; each stops only once its units read empty. The month's ceiling no longer stops a busy VM there,
  and a VM whose state does not read holds its own account instead of the whole tick. Nothing live passes a guard yet, and a
  verdict without one is as before.
- `ops ingest` takes helm's records for no intake (queue-issues S10): an issue labelled `ship`, `step`, `job` or `jobs-day`
  that holds the writer's marker, in a repo or a Project, opens no card and writes no row, and its number is kept so a comment
  on it writes none either. The label alone, a repo's own word, hides nothing. A card that becomes a record is dropped with a
  row; one that stops being one is a card again. beacon's sink is left out of the rule:
  a visitor's contact is one whatever its labels say.

- The overlay installer wires comms' `contacts_scope.py` where the regatta checkout holds it, the overlay's own otherwise, and
  the next `--hooks` moves an entry from one to the other. `tests/overlay.sh` judges the overlay's real model table and its
  organization profiles through the modules that read them (coding-scope S5).
- `ops judge` (issue-loop S28): an open logbook bug whose `Where:` file changed on main since it was filed is read
  once by a vendor, Codex through council's arm, else Antigravity, with its text, the machine account's and the
  owner's comments and those changes. Only a commit after the last comment on the bug counts, whoever wrote it. A
  `fixed` that cites one of those commits, held by a merged pull request that has no `Left:` line for the bug, joins
  the bugs `ops land` follows, which closes it on the same proof unless someone commented on the bug meanwhile, and lets a merged pull request that names
  the bug itself take its place; a `gone`
  closes as not planned only when main held a symbol the bug names as it was filed and still at the last comment, and
  no file under `modules/` holds any it names now; any other answer keeps the bug, and so does a word on the issue
  since the read. A change too long for its share of the prompt is cut short, and no `fixed` may cite that commit. A bug
  whose file the secrets guard closes goes to no vendor. A verdict that cannot be acted on is tried again for a week, never asked again meanwhile. At most
  `lighthouse/judge-max` (new, 100) reads a week, by the desk's own hourly job, once `ops arm` armed the desk. No arm
  starts off macOS, so a desk on Linux reads nothing and says so. `ops judge --dry-run` lists the bugs due anywhere.
  `install.sh --schedule` loads the job: run it again on the desk's host.
- `secrets_guard`, `scratch_allow` and `vendor_hook` judge a path near the NAS root (`lighthouse/nas`) by the core's walk,
  so every spelling that leads there is one: the key's, a link above the root, a link elsewhere into it, a link and a `..`.
  Before, all but the key's own was looked up on the share, by a guard with a 5 s budget and an adapter with none, and a
  closed folder under the root was missed where the path and the folder were spelled two ways. Now nothing at or under the root
  is looked up for any of them, but for the four below, and refused where they were let through are a wildcard typed under the root that could reach a
  confidential scope or a login file (what follows a `cd` by one that fits several folders is judged by each), and a session whose start, or whose own transcript once it left its start, leads to the
  root or passes through it by a link or a `..`, which no longer counts as inside a scope;
  and, from inside it, a search, a copy, a `tar`, a `git add` or a `git clean` of a scope's own checkout that a local link into the root leads to: whether its login files are
  there cannot be looked up, so they count as there, as in the key's own spelling. A local `.env` that links under the root is refused by its own name.
  The session folders of a scope's removed worktrees are closed by the projects folder's real spelling too, with or without the key.
  `scratch_allow` approves nothing under it or on a way through it.
  Limits, each a refusal that rested on a lookup there: a link on the share into a closed folder is not followed, however the
  share is reached; a root that is itself a link is known by its name alone, so the key names the target; a walker's word on
  the share (`tree -L 2`) counts as a folder where the key goes through a link, so a key written by its real path is the cure,
  as it is for a session started on the share; names found by listing a folder there go unseen, so where a login's own folder
  is a link to the share, the session folders of a scope's removed worktrees and a login file in a subfolder are open by the
  share's path, the login file by a wildcard or a search of the subfolder through the login's own path too; so are a scope's mail
  logins where a local link leads to its checkout, by a search or a copy of a mail rig's folder there; and where a scope's checkout is reached by a local link into the root, its linked worktrees elsewhere, local
  ones too, and their sessions are open, since only git's records on the share name them. Still looked up, as before: what a
  wildcard before the root meets on its way, the guard's own search of the projects folder for `.regatta` included, a session's
  own folder on the share, and the git folder there of a scope's local checkout. A link loop that runs through the root is judged by the text left past it. Past the budget, and on a core from before
  the walk's `land()`, each answer is as it was. `tests/nas_walk.py` holds seeded paths against the old reading and the real
  path, and fails on a new function of the three hooks that resolves or folds a path by itself (vendor-nas-write-guard-redo S3).
- idea-start S6: the bug prune reads helm's `bl-doc-idea-v<number>…` name as the doc's own step, so its review is still
  known (`tests/ops_prune.py`).
- `libexec/overlay` places the standing jobs by the registry's `roles` (carried from the overlay's own
  installer). `--config` writes a clock job spelled `night:<job>` once per host of the night's list and `yard:evolve-<scope>`
  on that scope's yard, and leaves the file as it was where no line names a host; before, it wrote both as spelled and `--check`
  then failed. `--schedule` loads the night's, the intake's and the reaper's jobs by their lists, a laptop on the night's list
  the tidy census alone. `--check` fails a home without its jobs and only notes a standby's. The new `--role-home ROLE HOST
  --cut DATE` moves a home, with what the new one must not begin again. A registry with no line for a role keeps it on its
  old key (`aurora/host`, the intake config's `host`).
- backlog-flow S3 (2026-12-24): `ops bound` holds each repo's live bugs to what its fixer closes. The ingest job's new
  pass counts a repo's live, latent and held bugs and the ones a merged pull request fixed in 14 days (its bound, at
  least 40). Over the bound it moves the bugs seen longest ago to `latent`; it closes a latent bug unseen for 14 days and
  a held one of importance 1 to 3 unseen for 28 as not planned, labelled `expired`; and it labels proven fixes `fixed`. A
  latent bug is no longer classified or laid. Nothing is written until `ops bound --arm`; until then its rows say `would`,
  and `ops bound` prints the counts. Four live limits: `lighthouse/bug-bound-days`, `bug-bound-floor`, `bug-latent-days`,
  `bug-held-days`. A bug labelled `held` is no longer laid, and is judged anew once the label goes. `ops judge` and `ops land`
  take the pass's own comments for no word on a bug, and the pass leaves alone a bug they follow. `ops digest` shows the counts. A second `ops arm` while armed now says so and leaves the file alone.
- `vendor_hook` looks nothing up for a Codex or Antigravity write typed under the NAS root (`lighthouse/nas`). Its own
  `.git` refusal resolved every path with `realpath` before the guards ran, so a wedged share froze a vendor session
  that secrets_guard and checkpoint would have left alone. It now asks the core's `hooks/nolookup.py`, as they do: `.git`
  there is refused by its name, and a link there is not followed, so a write through a link on the share into a local
  `.git`, refused before, is now allowed (checkpoint already let it through). Off the root, with no key, or beside a core without
  `nolookup`, every path is looked up as before. Two limits stay, both older than this: the root by another case or the
  data-volume form is still looked up, and `.git` reached through a link and a `..` is read
  by its folded text. `tests/parity.sh` runs both CLIs' payloads under a spy that refuses any stat, open, listing or
  started program naming the root, in the adapter and in each guard (vendor-nas-write-guard-redo S1).
- `secrets_guard`: a slow git no longer opens the fence of a confidential scope's worktree outside its checkout. It outlived
  the guard's 5 s, and the fallback that judges by the text alone knew only the checkouts. The guard now reads git's own
  worktree records and runs no git for them. Where the locale is not UTF-8, it now reads a
  call with a non-ASCII path; that read failed, and the call went through.
- `issue_classes.json`: a stall issue closed last by the queue's comment ("Closed by the queue's sweep") counts as a
  recovery, since a queue card may now hold a stall's issue open (issue-loop S36).
- `secrets_guard`: where the registry holds a confidential scope, no session's tools read a Claude login's
  `history.jsonl`, `file-history/`, `paste-cache/` or `todos/`, which hold every project's text. Read, Grep, Edit, Write
  and Bash are refused, through a link, a `cd`, a glob or the home or config dir's variable too, from inside the scope as from outside;
  `ls`, the login's settings, skills and `projects/` stay open. A `cp`, `mv` or recursive walk that names the login's
  own folder, or one that holds it (the home folder), is refused with them; name the target file instead. `mdfind` is
  judged as a walk of each `-onlyin` folder, else of the whole disk, so from outside the scope it needs `-onlyin` a
  folder that holds none of it, and a Codex or Antigravity call one that holds none of atlas's vault (cr-s2-redo S4).
- idea-start S33 (2026-12-30): the secrets guard closes the host's idea grant key and unfinished key writes through
  the existing credential rules, including before creation. The CLI parity table covers reads, writes and relative reads.
- `vendor_hook`: a guard's refusal of a Codex or Antigravity call is no longer lost to an encoding, which let the call
  through. A refusal naming a path with a U+2028 or U+0085 was cut in two. Where the locale is not UTF-8, the hook could
  not read a call with a non-ASCII path or print a refusal, nor could the guard it runs, `checkpoint` among them.
  A path is now read by the bytes the tool will open. The trailer rewrites no commit whose text is not UTF-8.
- `secrets_guard`: a confidential scope's worktree whose path is not UTF-8 no longer opens the fence. Git's list of the
  worktrees raised as it was read, and a fence that raises lets the call through, for every confidential scope at once.
  The path is now read as it stands, as in the core's `scope_paths()` (cr-s4-redo S1). A refusal by any of the guard's
  walls also stands where its text holds such a byte, or where the hook's stdout is not UTF-8: it could not be
  encoded, so it was dropped and the call went through.
- `hosts sample` (queue-root-cause S34, 2026-12-24): a row carries `takes`, the least urgent priority the host would start
  a build of each CLI at now, and `waits`, the most urgent work it could claim, both from `dispatch-queue takes` at the
  cap `dispatch --slots` gave. Neither is there where the answer does not read.
- coding-scope S4: the overlay's installer lives here, `libexec/overlay` with its suite `tests/overlay.sh`: the same verbs
  and the same output (`regatta overlay --check`), its tables read from the overlay `REGATTA_OVERLAY`, the calling shim or
  the config dir's marker names. The layer's paths come from `atlas/layer` and the launchers' folder from
  `wharf-runs/launcher-bin`; with no `rc-hosts` there, or one that fails, `--schedule` refuses before it touches a
  plist or a job, where a plist could be written without its wrapper. `--check` names a script git holds as not
  executable in the overlay and in the layer. The suite skips where no overlay is named.
  `libexec/private_names.py`, on the check line: no published file holds a name of the overlay's private list, and a
  missing or empty list is refused.
- `ops sweep` (issue-loop S35): a writer's note that came in as the sweep closed its issue reopens it only while that
  writer's newest note there says `open`. One that says `cleared` since, as a writer leaves on an issue someone else
  closed, no longer brings the issue back.
- `ops land` closes the bugs a landing names (issue-loop S27): a merged pull request of a registry repo whose body says
  `Covers: issue [<key>]` (or `Covers: <ref> [<key>]`), the machine account's or the owner's and into the default
  branch, has each such open logbook bug followed as a taken one: closed on R9's proof with the same comment, reopened
  on a red run over the merge. Each repo has a cursor (`ops-land.json`'s `covers`; the first look goes back 7 days); a
  body or bug that does not read is asked again for two days and three looks, and a list too long for one look goes on
  at the next, further each time however slow GitHub is. While `helm/mention` does not read or names no login, no line is judged and one
  `unread` row says so. A bug a person reopened is free for a second fix merged after that. A bug the desk follows already, one labelled `ops:auto`,
  `ops:takeable` or `ops:failed`, an alarm, one of another repo or one filed after the merge is refused, one
  `covers refused` row; a `bl-bug-` branch keeps S23's road. `ops classify` labels no bug whose merged fix waits for proof.
- `hosts` names a confidential scope's runs and fleet entries (names-open S10, D1-A): each is a row marked `confidential`
  with its repo, topic, state and times, and no login, session, host, pin or reason. `fence.listed` counts those rows;
  `fence.confined` now counts only the runs with no name to say: a guard-listed repo, or a folder that is neither a
  registry key nor a checkout's root. A topic holding a guard-listed name reads null. A guard list that does not read
  names nothing, and a registry missing where one is required is read as torn: every run and entry is dropped. `drain`
  counts such a row as a confined run. Update the board's host and the desk's host first: until then an older helm lists a
  confidential run in an open repo, and an older `drain` does not count one. `tests/policy_lost.py` runs a tool whose guard list is lost after its start.
- `publish`'s own text says what a stat stuck in the kernel does: it keeps the process from exiting (reproduced on Linux
  with a FUSE mount that never replies). It said this was never tested (s9-defects).
- `install.sh --schedule`, `--check` and `--remove` work off a Mac: the sampler's, intake's and overflow tick's plists are
  loaded as systemd user timers by wharf-runs' `systemd-launchctl`. It printed the units' lines and exited 1. An intake
  running now is left as it is loaded.
- `ops sweep` (issue-loop S30): an open `stall` issue of the logbook closes on its own fresh reading: its queue job reads
  `done`; its row is gone and its branch's one pull request merged; a step's or landing's pull request ended; or its
  breaker reads `closed`, uncached. A pull request counts only where its head holds the issue's commit and that of every job still
  queued on the branch. Every writer's newest subject line must be covered; the title is never read. All else is kept, and
  a read that fails closes nothing. A writer's note that comes in as an issue closes reopens it (`sweep-owed.json` keeps
  what is left to check), and an issue that mentions the owner waits out helm's quiet hours. The ingest job runs it after `land`, once an hour, writing only once armed; `lighthouse/sweep-max`
  (new, 50) caps a pass, and `--dry-run` prints the verdicts anywhere.
- vendor-github-parity-redo S14: the SessionStart hook (`tool_path.py`) stamps, beside the start folder, the registry's key
  of the repository it is in (the core's `run_context.start_key`), a real path outside the projects folder. Only a
  process's first event gives one (`startup`, a `resume` or `fork` with no `prompt_id`): by any other the session has had the disk.
  Nothing reads it yet (the gh gate's fence, S11). A session start runs one more git, two seconds at most. `tests/hooks.sh`'s
  `mdfind` case no longer fails on a Mac's bash 3.2, which split its brace into a fourth argument.
- vendor-github-parity-redo S9: the SessionStart hook (`tool_path.py`) stamps the session's run record through the
  core's `run_context`: `CLAUDE_PID` when it is the hook's ancestor and Claude Code's session registry lists it with
  the same start, its unattended marker and its start folder; else nothing, which reads strictest
  unless a session above it is stamped, whose record it then reads. Nothing reads the record yet (the gh gate, S3). `burst-model` imports the core, so its own gh skips the gate once one is on PATH.
- `hosts sample` (2026-12-22): a row's `limits` holds the headroom line's own words, `battery`, `swapuse` and `disk`
  among them, never the defaults `headroom` adds, and the host's `high_slot_below`. `reef` grows no run cap while
  headroom refuses the host work, and `ops` reads a refusal with no memory reading as the memory unread.
- `account run-login LABEL -- /PROGRAM ARGS…` (2026-12-22) execs one program with a Claude login's token in
  `CLAUDE_CODE_OAUTH_TOKEN`, for a runner that starts Claude Code in containers. Closed by default: this host's
  `lighthouse/login-grant` line (new, live through `regatta limit`; `account login-grant HOST` reads it) must name the
  login, the program's real path and an end day. The program and its `#!` interpreter, with every folder on their way,
  must be this user's or root's and writable by nobody else; common shells, interpreters and printers are refused by name; a
  suite's overrides (HOME, REGATTA_CONFIG, ACCOUNTS_FILE…) are refused; the program's environment is built from nothing,
  its PATH the program's own folder, then the system folders nobody else could write; the start is judged in an environment cut to a keep list, so
  no variable of the caller's moves the core, the tenants file or git;
  each use is a row in `login-run.jsonl`. What stays open is in `bin/account`'s header (`tests/login_run.sh`).
- `ops_land.owner_of` reads the owner's login through the core's `owner_login` (issue-loop S34); its answer is unchanged.
- `account pick --no-notes`: a speculative pick logs none of the walk's, lift's or lend's rows, its own-work `starved`
  refusal still, from the live pick alone (with `--cached`, asked every pass, neither that nor a logged-out row's `claude
  auth status`; not with `--ship`) (wharf-runs' claim holds the entry from the pick that would say it: queue-root-cause S4). `hosts sample`
  puts the claim's login holds on the host's row (`login_holds`, from the same `dispatch-queue features` call).

- suite-stop-kill (2026-12-22): a stopped `tests/check.sh` passes only pids to `kill`. A second signal during its
  cleanup made bash 3.2 pass the suite logs' words instead, and a `-1` among them ended every process of the login (`tests/check_stop.sh`).
- cr-s2-redo S1 (2026-12-23): `secrets_guard` refuses a session inside a confidential scope four commands that send its
  text out: `bulletin.py --post`, `knowledge-commit`, `pbcopy`, and `hail` with `--text` or `--file`
  (`hooks/secrets_out.py`). `fence.log` gains a sixth field, `in`, `out` or `out?`. The log line and the fence's door
  moved to `hooks/secrets_door.py`; a missing or broken copy of either file costs its own rule alone.
- `burst`'s spend guard, first of eleven steps (docs/spend-guard-s2-redo-2026-12-22.md, S1): `lib/burst_policy.py` reads
  which billing account each CI VM belongs to and the reviewed credit, cost and rate figures from `ci-budgets.json`'s
  `gcp` object. A map fault freezes starts on both accounts, a bad figure is its own account's, and a VM is named as a
  target only on the map an attended arm recorded, the yard never. Nothing calls it yet: `burst` runs as before, but
  for a whole number too big for a float where it asks for a number (a price, a ceiling, a time), now refused instead
  of a traceback.
- `vendor-hooks profile [--product app|ide]` (agy-kit S3, 2026-12-24): what a person runs before editing in Antigravity's
  UI, one row per proof, exit 1 on a `FAIL`, 3 on an `owed`. It fails on an entry that is disabled, narrowed, doubled or
  not current, a hooks file agy skips whole (one handler it refuses, or one wrong type, under any key), a stale or
  doubled pointer, a home the app does not read, a python3 that cannot run the entry and a guard that does not refuse
  through it. It takes the UI's own proof from `agy-proof check`, which now says when a trial ran with regatta's global
  entry off (`profile`: owed). It writes nothing. `check` now fails on a guards entry narrowed to some tools, Codex's
  too, and on an Antigravity entry `apply` would rewrite: it called both ok. `apply` repairs a number where its entry
  holds a true or a whole number, which Python calls equal and agy refuses, and keeps an owner's `Enabled: false`, which
  agy reads as `enabled`.
- `burst`'s spend guard, S2: `lib/burst_window.py` adds up what each account's VMs cost since a credit reading, each row by
  the project in its `where`, and keeps apart the time no ledger row and no describe accounts for. A row no account owns,
  or a ledger that lost rows, gives no amount. Nothing calls it yet, so `burst` runs as before.
- `burst`'s spend guard, S3: `lib/burst_limits.py` turns the reviewed credit and that spending into each account's floors
  (drain at 48 hours of peak burn, stop at 24), holds or drains it on missing evidence, a rate or a machine that is not the
  reviewed one, or a credit reading past its date, projects the monthly ceiling, and says what refuses a start.
  `load_dated_prices` reads the Spot prices with their time. `ci-budgets.json`'s `gcp` and its accounts take an optional
  `warn_month_usd`, a warning alone. Nothing calls it yet, so `burst` runs as before.
- `burst`'s spend guard reads each account's vCPU cap from config (spend-guard-s2-redo S11): `vcpu_cap` in each
  `gcp.accounts` entry of `ci-budgets.json`, a whole number, in place of 24 on A and 96 on B in the code. One that is
  missing or does not read is that account's fault, never a default, and a changed one asks for no new record of the
  map. The 24 vCPUs in one project's region stay fixed. Nothing calls the reader yet.
- `burst`'s spend guard, S7: `lib/burst_notices.py` folds Google's budget notices into one saved record per billing
  account: the newest net figure (good for 24 hours), a trip on any net above zero, and a fault for a notice it refuses.
  A repeated or late delivery changes nothing it should not, a later zero lifts no trip, and only an attended re-arm does.
  It answers what to save apart from what to acknowledge. Nothing calls it yet, so `burst` runs as before.
- `agy-proof` (agy-kit S1, 2026-12-23): a scratch project, a logging hook and three prompts that show whether the
  Antigravity app or IDE on this Mac loads root, project and global rules, takes a SessionStart injection, honours a
  refused edit and signs a plain commit. The result is recorded against the build that ran it, so an upgrade is owed
  again (`check`).
- scope-host-names (2026-12-23): `hookwatch`'s revert branch and its commit name the host as `regatta host-word --own` and
  `commit-identity` print it, or `hookwatch` (the branch with the host's mark) where the core does not answer.

- `burst`: a queue read where GitHub lists fewer runs in progress than it counts is a partial read, not a failed one: it
  can start a VM and never drains or stops one. The listings are three seconds apart, as the two part for seconds at
  each run's start and end; under a full queue most ticks failed on it (the first live day, 2026-12-22). A tick that
  reads nothing now prints why. The runs' jobs are read with conditional GETs, free where nothing changed: about half
  of them, on a login whose hourly budget every node shares.
- memory-refusal-silent (2026-12-22): `health_procmem`'s reading is `top_rows`, which the fleet queue's memory alarm calls too.
- budgets-walk (2026-12-22): a top-level `"walk": [label, …]` in `lighthouse/budgets.json` names the logins
  `account pick` tries first, in that order, on every host, in every drain mode and for a ship's pick, so ceilings and
  walk order change in one file. An order, never a permission: a named primary whose limits do not read waits until
  every other row was tried, and a pinned ship stays where it is. A bad entry is skipped and said, and doctor names a
  label no row has and a row labelled `walk`.
- `burst`, before it is armed: a drain that begins and is given up each time is alarmed after an hour (`drain not
  finishing: <vm>`), until it goes through, is called off, or its VM is down, held or back at work; before, its VM stayed
  up and billed with only a printed line. A held VM an earlier drain had only let down is no longer put to drain when its
  call-off fails, so lifting the hold continues none. The keep-alive begins no drain on a queue read in part. A hold's
  marks are saved before its ssh, so a tick killed in between leaves no `Restart=no` drop-in that nothing takes off.
- `health --ff-only` (`lib/health_ff.py`): `gated_dirt` ignores untracked root-level `.merge_file_XXXXXX` git merge
  leftovers (with or without `sync.py`) without deleting them, while tracked files of that name, nested paths, and
  other dirt still hold the pass (`tests/health_ff_test.py`; issue [ff-merge-leftovers]).

- checks-ci-only (2026-12-22): the check slots are gone. `reef` moves the run cap alone (a line's old `check=` range is
  passed over, and `regatta limit set` takes no new one), `hosts` samples no `checks` and `ops` no `check`;
  `lib/ops_slots.py` is removed. A `check` running under a CI runner still counts as the runner's load.
- guard-runaway (2026-12-22): `secrets_guard` resolves each worktree once per call instead of once per earlier worktree
  (a repo with hundreds took it past its 5 s budget on every tool call, so each call waited 5 s and was judged by the
  text alone), and kills its own child, with the git it waits on, when the budget runs out, where the leftovers
  kept a busy Mac busy.
- `account` (`probe_agy`): on macOS when probing a secondary Antigravity row whose `HOME` differs from the caller's,
  wraps `agy` via `vendorbox.exec_deny` denying `/usr/bin/security` (probing the wall once with `/usr/bin/true`),
  stopping SecurityAgent keychain dialogs beside `login_road.environment`'s file-storage wall (`tests/login_road.py`).

- Named `account limits` preserves the pending-tenancy refusal instead of reporting a disabled login, so
  dispatch can wait through a temporary handover even with `--account-pin`. Owner disables remain in force afterward.
  It answers so with no walk there yet, and on stderr beside `--json`; `run`, `check` and `doctor` name the hold instead
  of a disabled login, and beside a core from before `node_tenancy_pending` account reads the two markers itself.
  `env --panel` on a token login and `vscode` name it too, and its fix line says how to lift the hold by hand where no handover will come.

- `account check` names the pending tenancy where the hold left no walk, `account tenant set` no longer blames
  accounts.json for the hold's closed tenant, and the by-hand way out names node-up's saved walk copy too.
- Account policy suspends every login while node-up's first tenancy handover remains pending, including rows
  newly admitted by a failed retry and the overlay walk exposed during configuration. Suspension is separate
  from desired `enabled` switches, so an owner's disable made before recovery remains in force afterward.
  The default-login prompt guard recognizes both pending markers before its tenant prefilter can skip policy;
  an unreadable account registry also retains the independent hold instead of allowing the unlisted login.
  Pending picks return refusal code 3 before the no-registry fallback, including missing and directory-shaped
  registries, so a launcher cannot interpret the hold as permission to start with its existing login.

- `lib/scope_console.py` yard resolution now follows the core's one yard rule through
  `sendlib.yard_alias` (any host with access to the scope, Mac or node, any fence).

- `ops prs` reads the whole repository at the pull request's head and its whole diff, in council's read-only sandbox
  (pr-desk S7, `lib/ops_pr_read.py`), instead of a diff cut at 60,000 characters and eight files pasted to a call with no
  tools. The two commits are fetched by id into a scratch repo, so the host needs no clone; the reply ends on what the
  round did not check. Where the sandbox cannot start the pass holds with the reason, and nothing is posted. `diff_max` in
  `prs.json` is read as nothing now. `ops prs --dry-round URL` takes a real round and writes nothing.
  Saved replies from the old partial reader are discarded on upgrade and their activity gets a fresh repository round.
  Fetch timeouts hold the pass without spending a pull request's retries. A fix-status post includes what the round
  did not check even when its reply is empty.
- `ops classify`'s pre-check finds `claude` as the core's gate now does (`gate.claude_bin()`: `CLAUDE_BIN`, PATH, then
  the installer's link in the home folder's `.local/bin`), so a launchd PATH without it no longer holds the queue
  while the gate would run (evolve-gate-login).
- issue-loop S22 (`lib/issue_classes.py`, `lib/health_ff.py`, `deadman/README.md`, `beacon/README.md`): `should_mention`
  and `is_machine_issue` classify logbook titles from S13's shared table (stripping zero-width spaces from `quiet()`ed
  titles; failing open to mentioning on unclassed titles or an unreadable table, and excluding non-machine labels such as
  `bug`), `health --ff-only` passes `mention=False` for machine-class titles and matches `quiet()`ed titles on recovery
  lookup, and the mention rule's READMEs reflect class-based mentions. Class-module path inspection failures keep the
  alarm's mention too.
- claim-lines-edges (2026-12-18): `ops land` reads a merged fix's claims in their key form too (`Covers: issue [<key>]`,
  `Duplicate: issue [<key>] of issue [<lead key>]`, `Left: issue [<key>] — why`), resolving each key through the
  starter's riders marker on the lead (`Rider: <ref> [<key>]`, every host's record) and the lead's own head, so a
  claim reaches the desk after a second curation or a landing on another host. Each bug's first line decides it, of
  any kind (a `Left:` or a malformed claim first takes back a later `Covers:`), by the list right after its keyword,
  never a ref or key in its why; a key the marker does not map leaves open each rider it gives no key for. An item
  that carries its own ref (`Left: <ref> [<key>] — why`, pr ready's resolved form) is decided by the ref, never sent
  through the marker, and a `Covers: … of <any ref>` names nothing. Only the branch's oldest trusted riders marker
  counts: a newer one, which a build on the machine account could post, adds no rider. The owner's login has one
  reader, `ops_land.owner_of`, which the lander's size cap shares.
- pr-desk (`ops prs`): `--round` on our own pull request records the fingerprint at the head it rounded (`head=True`, as
  `settled()` does for an opted-out one), so putting `needs-agent` back on that head after an owner `--round` at a new
  head runs no second round or post while a stranger's new word still rounds (issue [pr-desk-round-newhead]).
- `ops` intake (`bin/ops`, `lib/ops_intake.py`, `lib/ops_land.py`): `extra_repos()` now includes each
  non-confidential registry repo's `.helloworld/remote` public twin (kind `other`, read-only polling, same
  cursor rules; repos in any confidential scope are skipped unconditionally regardless of yard, twins spelled like a
  `repos.json` key are skipped (the logbook and beacon's sink are not: each wins such a key, as before), symlinked or non-GitHub remotes are skipped, and `ops classify`/`ops land`
  never fetch, label, unlabel, or comment on public twins: any registry repo's `.helloworld/remote` slug read
  from its clone on this host, a confidential one's on its yard too (off the yard its clone is never opened), judged on the bug's own repo and slug, so a registry key paired with a twin's slug
  after a repo split stays read-only; a land target's own slug is not judged, as on main). `ops ingest` submits per-repo reads
  oldest-reconciled first (never-read first, then key), so a repo `INTAKE_DEADLINE` cuts waits about a `RECONCILE`
  at most, never weeks; a twin whose `.helloworld/remote` one pass cannot read keeps its cursor and open set a
  `RECONCILE` (judged from the source key its listing recorded, so its source repo turned confidential or fenced drops it at once, its clone unread), so its return writes no second `seen`.
  `ops intake --check [--json]` (read-only) reports per-repo reconcile age and lists repos whose reconcile age
  passes `RECONCILE * 2` as stale and `since: None` as unread, a repo the last pass read and found empty excepted
  (`empty`, its first-pass read stamped as reconciled; exit 0 ok, 1 stale/unread, 3 unreadable). classify judges the
  slug it fetches from today's registry as well as the row's, before counting a fetch against `CLASSIFY_MAX`.
- owed-edges (2026-12-18): `secrets_guard.py`'s `DOOR_SHAPES["pickup"]` reads the shared `TOPIC_RE` pattern from
  `wharf-runs/lib/topicname.py` via `secrets_policy.topic_pattern` instead of compiling its own regex. The pickup door
  alone is shut when `wharf-runs` is absent, its file raises anything, or `TEXT_ONLY` is active; cases in `tests/hooks.sh`.
- `account-tokens` reaches a yard node folder's vendor builder (a `<node>-agent-agy` or legacy `-antigravity` row
  in `wharf-runs/features` or `run-cap`, or a vendor word in the folder's `wants`, `only` or `features`): one target
  per node and vendor, named by the current row and selected by `--host` or `token_skip_hosts` under either
  generation (a row spelled on the node's ssh alias too), its tenancy judged under each row the fleet lists (any one
  refusing holds it), reached over the node's `ssh` alias and `sudo -n -u <vendor> -H` under the node's `logins` fence. A
  labelled login goes to the builder's `.regatta-logins/<label>/<dir>`, the owner's native row to its native home by
  `login_road.builder_home` (a same-login file refreshed since the vault copy is kept), as on a Mac builder;
  `--host <node>` takes the node's builders too, and the node's own user stays skipped as routing only.
  A folder named for this host (by any of its names) never fences this host's own builder, and a `wharf-runs/ssh` line
  to its guest is a node under that folder's `logins` fence. Two folders whose names, aliases or `name` files collide
  each keep their own node and builder, in either sort order, and a `--host` and `--label` that never meet (another
  vendor's builder) is a fail, never an empty pass.
- `health --ff-only` (`lib/health_ff.py`): the sweep's own checkout (`common.regatta_root()`, else the cwd) comes
  first among the candidates and keeps main's 60 s per-call bound alone; the pass has a 120 s budget counted from its
  start (`PASS_BUDGET`, `HEALTH_FF_BUDGET` for tests; the daily `health` and the scheduled pass take it too), and the
  repos after the first start only within it, each git call capped to the time left. A repo with under 60 s left is
  skipped before its fetch or its tree is touched, and settle and merge are never cut by it, so no killed fetch leaves
  a `tmp_pack` and no killed merge leaves `index.lock` or half a tree. One line names the repos a pass skipped. Each reaches `track()`
  under the cause it was stuck on, so its clock holds, or as `pass budget` when it had none (a quiet one stays quiet),
  and alarms after two hours as a failed fetch does; the pass exits 0. Alarm and cleanup calls
  may run past the budget.
- ag-refresh-unknown (2026-12-19, logbook #3026): `account limits LABEL --repos-stdin --json [--cached]` reads one repo
  key or path per line on stdin, evaluates the row's registry, limits, refusal and identity state once, and emits
  `{input: row}` for every repo, matching single-repo `limits --repo`; `repo_of()` also skips spawning `git` for a
  path that is not a directory (returning `None` on `OSError` such as `EACCES`/`ENAMETOOLONG`); a repo that raises
  while judged (a symlink loop's `RuntimeError`) is left out of the batch with one stderr line, never every repo's
  verdict. `tests/account.sh` cases.

- account-tokens' `--vault-check` (token-login-first-row, 2026-12-19): a read-only probe, allowed unattended, that
  says whether a token row's vault secret reads and would pass every judge `deliver` makes before its ssh
  (`token_skip_hosts`, the node and builder logins fences, builder tenancy, one shared `target_refusal`), with no ssh,
  no write and a 12-character digest prefix, never the token; `yard-node up` asks it before admitting an empty login
  dir. On a yard node a fixed-home row now takes the node walk row's `home` before the Mac row's own.
- hosts-row-contended (2026-12-19): `PUT_TIMEOUT` (480 s) stays above `Hosts.put`'s bounded hosts-ref loop
  (`HOSTS_PUT_BUDGET` + its slowest try, 360 s by the timeouts' sum), and `tests/hosts.sh` asserts that a live host's
  publication leaves `refs/regatta/queue`, its entries and its retirement register untouched.
- reef's third sail, `ci=<floor>-<ceiling>` in a host's `lighthouse/reef` line (reef-ci-runners, 2026-12-01): how many
  of the repo's CI runners a Linux runner host has started, judged on the host's whole load (one fewer while hot, one
  more while cold and a unit is left to start, one change a host every 19 min, in a turn where run and check take no
  step bar a shrink while CI's runners made more of the load, a stale unit swapped in to keep its registration), read and moved through wharf's `ci-provider --runner fit` over `wharf/ci-runner-local` (in its own process group; a move
  answered with no count, a timeout, reads the count again, so a partial stop is never read back as a hand set). A line without
  it is read and judged as before, and asks nothing of ci-provider.

- size-checks (2026-12-16): `hosts`' queue view skips the value of `--size-why`, wharf-runs' new free-text reason flag,
  as it does `--note`'s, so a reason that reads `--login-pin` or `--login-prefer` never changes an entry's `pin_login`.
- account-tokens: `--check` and `--dry-run` print a builder row (a fleet-ssh `<host>-agy` or `-gpt` line, or a legacy `-antigravity` or `-codex` one) whose host
  matches no node folder under `wharf-runs/nodes/` as `owed` (`!!`, exit 1), naming `wharf-runs/nodes/<name>/{ssh,logins}` as the
  fix (`<name>` the row's host less its builder suffix and `-agent`, as yard-node names the folder: `newbox` for `newbox-agent-agy`), where it was a quiet `--` skip: that builder never got the walk's first login, so its own walk could not switch to it
  (agy-node-fence-silent). A builder on this Mac or a `wharf-runs/ssh` peer is no orphan; a deliver pass stays a skip that
  names the folder. builder-host's agy-logins step and `health` read the builder's own homes, not the Mac's node folders, so
  they do not see this skip (not changed).
- `burst-model` (new): the CI runner utilization model, kept to run again. `measure` (utilization from an autoscaler log), `jobs` (suite job run and queue times from GitHub), `replay` and `frontier` (the logged demand against a roster under the `peak` or `age` rule). Its first run (2026-12-18) measured 45% busy, replayed the rule then live at 50%, and chose the oldest-job rule at 8 minutes, 67%. `measure` and `replay` count on different scales (measure's paid adds a tiny runner a VM and guesses 8 a draining one), so the 45% and 50% are not like for like until issue [burst-model-paid-scale]; a replay's figures count logged queue time as work, an upper estimate. Bad input exits 2, named (a VM named twice, a count past any fleet, a flag of nan or inf, an unwritable `jobs --save`, a burst.json VM without `runners`, a log whose read lines have no want lines, an empty roster too, times in epoch ms or ns, a burst.json `runners` that is not a whole number); a series not by the minute replays on a one-minute grid of time-weighted mean demand, so a boot is its own minutes, not a tick, and a 30 s, 61 s or 90 s spacing replays as by the minute; the age rule keeps its last VM while any netted demand is left in the window, as live keeps one while its mean need rounds up (the model nets off-cloud runners before the mean, live after it, so with them online the model drains later); `jobs --save` leaves no empty file when it exits 2; `--roster` never reads REGATTA_CONFIG or the home folder; a mean demand keeps its fraction; `measure` bins a log by the hour it read, so after an autumn fall-back no hour is filed one late; `--rule peak` takes the peak rule's settings as it ran (its start sizing reads queued work, so it over-starts a sustained backlog); work a replay leaves undone counts as `unserved_runner_min` and in the waits.
- hand-seed-close (2026-12-18): `ops land` closes a hand-seeded fix's own logbook bug on R9's proof, as it closes a
  lead: a merged pull request of a registry target, by the machine account or the owner, from a `claude/*` branch that
  is no `bl-bug-` topic, with exactly one `Lead: <ref> [<key>]` line (wharf's `pr ready` writes it) joins its bug
  when it is an open bug of the logbook on that target whose head's `Key:` is the line's, filed before the merge and
  followed on no road of its own, and its body has no `Left:` naming that bug. The logbook is keyed as bin/ops keys
  it (the slug where the registry lists none), and only a target the registry routes to the logbook (its `issues`
  key) is read: one page of its recently updated pull requests a pass (`hand`), after the followed bugs, with a
  budget of its own.

- pr-desk (`ops prs`): the opt-out is broader: any label starting `no-agent`, or `no-agent` starting a word anywhere in the description (never inside one: `nano-agent`, `--no-agent`),
  so `no-agent`, `no-agents`, `no-agent-review` and `no-agent-reviews` all hold; the reply's footer now suggests `no-agent`.
  Its twin `needs-agent` (a label starting it, or the word in the description) asks for a round on each head of the
  pull request, our own included, and is never settled as met late; `no-agent` wins where both stand. Taking either
  label off rounds nothing on our own heads (one not yet answered included); someone else's new words still round. A
  record keeps the head its fingerprint was hashed at (`fp_sha`) apart from the head the desk last read.

- `burst` decides as the stand-in last ran (2026-12-22), and its drain ends without cutting a job. A drain first keeps
  every runner unit from restarting (a `Restart=no` runtime drop-in, read back; no drain starts where it does not
  take), and checks a container for a job and stops its unit in one remote command. A drained VM drops its untagged
  images before the stop. Draining nodes, and thin ones (fewer runner units up than slots, on the `runner_labels`
  road), are called back before any start, cheapest `$/runner-hour` first, for a queued job of any age; a start waits
  until the oldest job has waited `start_wait_s` and `start_gap_s` since the last, and is sized to clear the backlog in
  that time (`job_min`, `fit_pct`); the drain floor is the window's mean need (`window_mean`). New defaults:
  `window_min` 15, `min_up_min` 10, `max_start` 2, `calloff` true. A VM its project does not list is skipped and
  alarmed once (`VM not listed: <vm>`), a region in the new `not_offered` key is never priced or started, and the
  logged reason names the limit that held a move. `tests/burst_parity.py` gives the same worlds to the stand-in's script.
- `burst`, from the port's landing review: GitHub's queue is read whole (every page; a busy list short of GitHub's own
  count is no read) and eight runs at a time under one deadline, capped by the API budget left (a read cut short takes
  the oldest and the newest queued runs, counts no runner as idle, and may start a VM, never drain or stop one); a job
  no VM's runner could take starts nothing, and one any runner takes counts; a runner off the VMs that leaves a job it
  could take queued for 3 min stops counting as idle; the ceiling's projection counts booting VMs; a VM with
  `usd_per_hour` and no `spot` is refused; a host key is pinned under the ssh block's `HostKeyAlias`; a unit between
  two jobs reads up. Without `runner_labels`, a drain whose units never read stops at `drain_max_min` on GitHub's
  word. New alarms: GitHub's API budget unread for 15 min, the queue read only in part for an hour (`queue read in
  part`), a held VM whose call-off failed, and a VM no drain of which has started for an hour (`drain not started:
  <vm>`). A drain past the tick's deadline waits a tick instead of cooling; one given up takes its `Restart=no`
  drop-ins off, and its VM is called back when jobs come though no unit is left up. A held VM's busy runners, and idle
  light-only ones beside heavy jobs, no longer skew the size of a start.
- `burst` (`bin/burst`, `lib/burst.py`, `lib/burst_nodes.py`, `lib/burst_live.py`): ported the stand-in `rampctl5.sh`
  autoscaler rule (as tuned 2026-12-16) into lighthouse's `burst` as Regatta's non-GARM autoscaler for GCE Spot
  GitHub Actions runners of mixed sizes — peak `need`/`want` over a 30-minute down window with no floor, unserved
  scale-up with booting/turnover credit, `first_small` small nodes then live Spot `$/runner-hour` divided by family
  perf (bigger first on ties), dearest-first scale-down (never by busy count, sick first, `min_up_min`, `max_drain`,
  GitHub API budget gate, failed-drain cooldown), `linux-tiny` guard, per project-region and all-regions CPU quotas,
  verified guest-attribute SSH host key pinning, safe per-unit SSH drain without killing jobs, non-admin runner table
  building, live Spot pricing, and `--fixture` dry-run replay matching `rampctl5.sh --dry-run --once`. A VM's
  `runners` is its runner slots while price and CPU quotas count its machine type's vCPUs; on-demand, highcpu,
  highmem and custom VMs bill at `usd_per_hour`; a VM running unpriced 15 min drains (a held one stays up) with an
  alarm of its own (`VM unpriced: <vm>`); drain steps run after the tick's starts, a stop the reread vetoed stays
  draining, and a step the tick's deadline cut before any ssh answer leaves the unreach clock as it was. `disk_gb` is
  required again (0 for none); the Spot table is fetched whenever a Spot VM has no `usd_per_hour`; a running VM
  whose units stay unread over ssh three boot graces is stopped on each tick and alarmed (`units unread: <vm>`),
  its stop still behind the GitHub reread (a held one is alarmed, never stopped, on a start request's road too); a
  hold placed during a drain calls the drain off; a stop GCE refuses for 5 min is alarmed (`stop refused: <vm>`); on
  the `runner_labels` road a keep-alive counts a woken VM's runners connected only a boot grace after its start; an `ops_alias` two VMs share
  is refused. The old trigger's bars (`min_run_min`, `calm_min`, `calm_for_min`, `drain_min`,
  `wait_min`, `sustain_s`, `boot_grace_min`, …) are refused: the switch-over writes a new `burst.json`.

- Mac-red custody (2026-12-15): the secrets guard judges interpreter code against each credential file as it was
  spelled where it was found, as well as its real path, keeping a path as found and adding its lexically normalised
  form only when it resolves to the same target (never folding `..` across a link for anchor rows, spellings or home
  prefixes). A config, home or projects dir reached through a link (macOS's `/var` -> `/private/var`, a linked config
  dir) named a discovered `bot.json` by a longer name in `python3 -c` code that the guard passed, so the comms custody
  case failed on every Mac since 2026-12-06 while Linux, whose temp dir is no link, stayed green. That block now cleans
  its fixture up on any exit: its failure had left the suite's `regatta/projects` key pointing at its own projects dir,
  and about 80 fence and tenant cases after it read as failures of their own.
  A custody row whose lookup raises (a link chain past `realpath`'s recursion on Python 3.12 and older, a NUL in a
  Claude or Codex registry home) now drops only itself, as one anchor's failure did before: it had ended the whole hook with no
  answer, so the custody wall and the vault's were both lost for that call. A failing lookup on a lexically folded
  sibling (`normpath`) or `HOME` likewise keeps the valid row and its found spelling instead of dropping it or
  breaking `code_hit`.

- `ops bound` separates confidential logbook keys from local path matching, so a nested logbook's basename and
  relative glob parents cannot fence an unrelated logbook. Rejected close read-backs restore prior state;
  landed prunes with concurrent labels keep their audit trail and undo, and expiries still get their comment
  after losing the label. Conflicting not-planned closes are excluded from prune counts and later relabelling;
  a completed fix still gets `fixed` despite a stale `pruned` label. Local worktree scope entries protect their
  primary logbook, registered or unregistered. Parent traversal resolves before worktree folding, retaining
  the final confidential glob, and registered worktree aliases share their primary identity. Symlink targets inside
  the projects folder retain their relative key when matching a confidential scope on another host (ops-prune S10).
- `tests/secrets_budget.py` names its fixture's real folder by `realpath`: under a Mac's linked temp dir
  (`/var` -> `/private/var`) `tree-user-stall` and `memory-user-stall` compared against a spelling git never prints
  and failed on every Mac.

- `vendor_hook.in_git_dir()` checks for NUL bytes and lone surrogates explicitly before `os.path.realpath()` (and
  `_abs()` passes unexpandable `~` paths through to it): Apple's Python 3.9.6 `os.path.realpath()` swallows
  `ValueError` on NUL and lone-surrogate paths instead of raising, which let both Antigravity `.git`-write guard cases
  fail open on Macs while passing on Linux Python 3.12+. The surrogate test is `os.fsencode`, so a real
  Linux name holding a non-UTF-8 byte is still writable.

- `tests/hooks.sh` captures the two plain-tenants `account_guard` checks in `out=$(…)` before `check`, and
  `tests/parity.sh` assigns its Antigravity JSON payloads to `va` before `check "$(ag|agu …)"`, avoiding
  macOS bash 3.2 brace expansion of `{…, …}` inside `"$(…)"` (flagged as extra arguments by `check`
  after `keel-check-empty-ok`).

- `hosts sample` puts `claims` and `claims_pinned` on a builder host's row (vendor-draw-carry): the repo words it may
  claim from the fleet, from `dispatch-queue claims`, the sample's last call, 25 s at most, on a builder's row whatever
  its features and on a host whose features name `codex` or `agy`; absent where either list does not read (an older
  dispatch-queue, an answer that would be partial). A vendor draw counts on a builder only for those repos.

- `tests/login_road.py` verifies with a stateful stub `security` and stub `agy` that repeated macOS quota probes on
  non-builder native and secondary homes force file token storage and leave no `gemini`/`antigravity` item in the
  login keychain while keeping the shadow check and builder-keychain road intact (issue [agy-probe-reshadows]).

- spend-guard S4 (`billing-unlink/`): packaged the B-only Cloud Run billing-unlink function (`main.py`,
  `requirements.txt`, `iam-role.yaml`, `README.md`), default disarmed (`armed: false`: decides, logs structured JSON
  and alarms with no `updateBillingInfo` call). Validates authenticated Pub/Sub budget notices, schema, currency and
  finite positive actual `costAmount` (zero and forecast-only notices do nothing); loads exactly two distinct CI-only
  projects from private config (`UNLINK_CONFIG_FILE` / `UNLINK_CONFIG_JSON`), refusing mixed, changed, shared or yard
  targets before any write; removes billing and verifies detached state when armed; handles replays (`messageId` and
  `not_before`), already detached projects, permanent access refusals (no retry loop) and transient retries; specifies
  the project-scoped custom role (`resourcemanager.projects.get`, `resourcemanager.projects.deleteBillingAssignment`)
  and 7-step manual recovery runbook, and adds `modules/lighthouse/billing-unlink/` to `autofinish_exclude` and
  `docs/contract/live.md`. Every positive notice reads both targets' labels, against a nonempty policy that
  defaults to `spend-guard-role=ci-only`, before any write; a missing or forbidden scope alarms in report-only mode
  too. A retry pair whose HTTP retry budget for one call passes 60 s is refused, so an armed run's calls usually fit
  the 540 s timeout (a budget, not a hard limit: the timeout bounds each socket wait, not a whole attempt), and a metadata-server transport failure inside a token refresh retries. The deployment
  recipe selects the independent host project, enables the two APIs, binds the role, turns on event retries and adds a second alert policy on the service's errors; the
  recovery runbook says a re-arm inside the tripped budget period trips again. An optional `min_interval_start`,
  set at re-arm, refuses a late notice from the tripped period whose publish time passes `not_before`, and every
  record of a parsed notice carries its `publish_time` and `cost_interval_start`, which the re-arm copies; a failed
  read of the mounted config and, on Cloud Run, a credential lookup that finds no metadata server raise for
  redelivery, with credentials discovered once per process; the README proves the write grant on a throwaway
  project before arming. `tests/billing_unlink.sh`.

- `tests/login_road.py` imports the core after fixture setup, so incomplete or unreadable caller configuration
  cannot abort the synthetic suite before its tests run.

- `account-tokens` delegates `builder_tenancy_refusal` to `regatta`'s `common` module so token delivery and
  `builder-host` agree on confined-only tenants, open-scope vault-repo confinement, and node `agy-routing`.

- `account` labels reset, cooldown, login-end and Fable probe times with the host's time zone, including the zone
  at a reset across a daylight-saving change, so fleet refusal lines can be compared between hosts.

- `claude-settings` allows `syncClaudeAiSkills` (JSON boolean only) and `extraKnownMarketplaces`
  (entries must hold a `source` object, refusing `headers`, `headersHelper` and a URL with
  credentials in it at any depth so credentials never reach git, an http(s), ws(s) or ftp URL read
  as Node reads it, so a token after `https:` with no slashes or with backslashes is refused too; a declared entry is
  merged field by field, so a Mac's own `autoUpdate` stays and is never reported missing, while a
  field dropped from git leaves the live entry). `declare --remove` of a map prints its names
  alone, never the values given to it; a list's removal prints the entry it lifts.
- Token delivery discovers short and legacy builder rows through the core table, retaining each node’s login fence and host exclusions.

- issue-loop S24: the desk closes a rider whose `Where:` names another file when a `Related:` line links it to its
  lead either way (a `similar` filing's, wharf's todo-md), read by `related_of`, the one reader helm's rider pick
  takes through `bin/ops`; the starter's marker, the trusted login and every other gate stand.

- account-drain S7 (`bin/account`, `limits`): the drain line's shipped default is `on` (`lighthouse/drain`'s `mode=` column and `DRAIN_DEFAULT`), where it was `advise`. A host with no `lighthouse/drain` line of its own or a `*:` one now lifts week bars by the clock and walks by pressure (own rows first, the primary last, rows refused for tenancy or scope after the allowed ones, so a skip reason is written only for a row judged before the pick). The owner set the live lines to `on` with `regatta limit set --all` on 2026-12-06, so a host carrying that line keeps its behaviour; a host without one (a new node, a config dir the overlay has not written) moves. `off` and `advise` still read as set, and a line that does not read is still `off`.
- pr-desk S12 (`ops prs`, `lib/ops_prs.py`): a pull request labelled `no-agent-review`, or with the word in its
  description, is left alone (read as answered, so taking the opt-out away rounds only what comes after; the owner's
  `--round` or go still rounds), and every reply ends with a footer saying how to opt out. A confidential scope fences the
  desk on its own yard too, and every repo of a GitHub owner whose listed repos a confidential scope all fences is
  walled, its unlisted repos included. The watch's queries
  (the ops host's `prs.json`) become every pull request on the owner's repos and, elsewhere, `involves:` and
  `review-requested:` for the owner and the machine account (docs/pr-desk-2026-12-14.md).
- pr-desk S1's landing review (`ops prs`, `lib/ops_prs.py`): a pull request met late is judged from the first read of
  the queries that found it (`ops-prs.json`'s `queries`), so a query added months on rounds no settled thread, and one
  a pass missed (search lag, a query that did not read) still rounds; a refused post keeps the paid reply and the next
  pass posts it (`post-failed`, `posted-kept` rows), never a second round; a failure every round shares (a `claude`
  not on the job's PATH, a usage limit or login error, the CLI not starting) holds the pass with one line, spending no
  pull request's tries; a reply is cut under GitHub's body limit, and says so. A kept reply posts with the trust the
  pass judges then, survives an unarmed pass, gives up after three refused posts (`post-gave-up`), and is dropped with
  a line and a `kept-dropped` row when the thread moved, it landed after all, one of ours answered by hand since its
  round, or the owner's `--round` or go round has paid for the answer that replaces it (a held one leaves it owed);
  only the CLI's account-wide errors hold the pass (any "You've hit your … limit": 5-hour, weekly, a model's, spend),
  and a round held 36 passes on one fingerprint counts as a failed one. The suite brings its own stand-in `claude`.
  `tests/ops_prs.sh`.

- Queue no-eat S10: `hosts` carries a running queue job's uncertainty flag and unseen age to the board.

- `burst tick` runs in the armed minute desk job: configured cloud VMs start by price efficiency and stop after
  draining, with a monthly ledger/ceiling, budget alarms through helm, and pinned SSH
  alias address refresh. Failed Spot starts yield to the next tier; unread state/spend holds starts and enforces
  ceiling stops. `burst arm [--off|--check]`, `status` and `log` expose the switch, spend and moves.
  The tick judges by the overflow pass's fresh `ci-overflow-reading.json` on the same host, else reads GitHub;
  one live reread serves a tick's normal stops, none starts past the tick's 110 s, a start so held is no
  keep-alive attempt, and every alarm follows the moves and the saved roster and state while 65 s remain before
  ops' kill (the reads', a failed start's and an incomplete keep-alive's queued in the state); a ledger that does not write holds starts and alarms, its rows counted from the state. A whole last
  ledger line that parses but lacks its newline gets it and is judged as any row; only a torn fragment is cut. A VM the config gains is billed as installation bills it (in `burst plan` too), a renamed one keeps its bill.
  The owner's ramp (2026-12-14): a start round brings a VM for every 8 queued jobs, at most 4 (`node_runners`,
  `starts_max`). A drain waits for an empty queue for 10 minutes and a VM up 20, takes the VM with the fewest busy
  runners, and runs one VM at a time down to none. A drained VM stops once GitHub reads its runners offline
  and its own units read none running, or past `drain_max_min` (50) on GitHub reading every runner offline and none
  busy, its units unread or still up; a runner still online keeps it. Past the bar either way files a `bug` alarm,
  "drain stuck: <vm>", naming what was read, and a drain past the bar holds no other. A queue calls a drain off. Each start and stop row logs the queue and the VM's busy runners, the
  ceiling's and the unread state's stops included. `node_runners` and `starts_max` are common bars: a VM's own is
  refused. The shared reading is taken by the publishing repo's folder key, never the GitHub slug's name. A VM
  renamed while burst is off keeps its bill at the re-arm. `describe` waits 30 s (starts and stops 15); `status`,
  `plan` and `tick --dry-run` leave a ledger append in flight out, and `plan` screens a state that does not read.
  `plan` and the dry tick take the shared reading as the live tick does, units included; it is taken while under
  85 s old (the judge's 90 less 5), not 60. The describes run in one wave of up to 16, and one a sqlite "database
  is locked" refused is asked again once. A VM stopped as dead whose stop did not take is stopped again, never kept
  awake by a queue; a failed move's exit 1 outlasts a later hold; a stuck drain's alarm settles once the VM reads
  stopped, so the next stuck drain files again; an ssh address pending 15 minutes files `ssh address pending: <vm>`;
  an unread burst config alarms disarmed too. `burst arm` finds the overflow job under install.sh's
  `LIGHTHOUSE_LABEL`/`LIGHTHOUSE_LAUNCH_DIR`, or any plist that is the desk's `ops overflow`, and on Linux refuses a
  timer whose ops has no burst tick.

- pr-desk S11 (`ops prs`, `lib/ops_prs.py`): the fix road. The round also answers `fix_wanted` and `fix_brief`; a wanted
  fix is seeded on a branch from main (`pickup seed --no-start`, the round's words quoted under the desk's own `Task:`,
  within pickup's caps; someone else's head fetched pinned to the SHA the round read) and dispatched unattended and
  unpinned, when the author and everyone on the thread is trusted, or on the owner's go: an assignment of the machine
  account by one of ours other than the machine, read from the issue's events. A go not yet spent rounds at once past
  the cooldown and is spent by that round; it stands only with no untrusted word after it and, for an untrusted
  author, the head the desk last read. One fix in flight per pull request (its branch still on GitHub, a failed read
  counting as in flight); nothing is kept between rounds or retried. The reply carries a line saying what became of
  the fix (started, seeded and waiting, in flight, or which assignment starts it). Labels none: the first build's
  `desk:go` and `desk:wants-go` are gone with its kept briefs and retries (D4: A). `tests/ops_prs.sh`.

- issue-loop S23: `ops land` closes each bug a lead's merged pull request names `Covers:` (completed) or `Duplicate:
  <ref> of <lead>` (duplicate, its comment naming the lead) on the lead's own proof, each with its own comment and read
  back, and watches it for a reopen as the lead is; only one the starter's marker on the lead lists (the seed branch's,
  the machine account's or the owner's), an open bug of the lead's logbook and target whose `Where:` names the lead's
  file, at most `helm/bug-group-max`. The lead closes after every named ref is settled; an unread rider, marker or cap
  waits for the next pass, and a rider entry that ended with no attempt may ride. `ops`' `where_files` is the one
  reader of a head's files (file-like words only), and `read_group_max` the one reader of the cap (ASCII digits).
- ci-solid S8: deadman accepts per-yard silence limits; a CI desk yard can use ten minutes while existing yards retain their limits. A deployed override uses a minute cron, status reports each override, and a bad limit map never stops a ping (build and deploy refuse it).
- pr-desk S1 (`ops prs`, `lib/ops_prs.py`, `docs/pr-desk-2026-12-14.md`): the desk's pull-request round, run after
  `ops land` in the 10-minute ingest job while `lighthouse/prs.json` exists (lock-free `--dry-run` and the owner's
  attended `--round URL` in a session). Each open pull request a query finds gets one read-only `claude -p` round on
  the gate row `lighthouse.pr-triage` (`--tools ""`) when outside activity moved after the baseline pass (`when_off:
  skip` or gate errors hold without spending the 3-try fingerprint cap `round-gave-up`); the pass refuses when the
  registry lacks `machine_account` or `gh` is signed in outside our logins (logins stripped of whitespace and a
  leading `@`), and logs unarmed `would-round` rows once per fingerprint until a live pass clears them. Armed, the desk
  posts the reply as the machine account (once per fingerprint on ordinary passes, always on `--round URL`); an
  untrusted author's APPROVE or REQUEST_CHANGES posts as COMMENT. It labels nothing and merges nothing; the fix road
  is S11, above, split out after the first build's review loop kept growing (the owner's D4: A).
  `tests/ops_prs.sh`.

- test-env S1: `account-tokens` skips ephemeral trial nodes (`wharf-runs/nodes/<name>/ephemeral`) during a fleet-wide pass and reaches one only when `--host` names it; a `regatta/fleet-ssh` builder on such a node (by its name or alias, as its fence is matched) is left out alike.
- agy-fence-domain (2026-12-14): `account`'s Antigravity home log (`cli.log`, `log/cli-*.log`, `logs/agy.log`)
  refuses a row only while it is the newest evidence of the home's login. A node's agy home kept a week-old `cli.log`
  naming the login whose sign-in file had once been copied in; every failed live probe (one 8 s try under dispatch-rc's
  refresh) fell back to it and refused the row "agy is signed in as <the other>", though a probe moments later read the
  row's own address. The log now yields (`_agy_log_outdated`) to a cached probe of the home naming the row's login
  sampled after it, in the failed probe's fallback and Orca's card (`_orca_mm`) and the `--cached` read (`_agy_log_mm`).
  The home's sign-in file never outdates it: agy saves each refreshed token back into that file while runs log
  elsewhere, so its mtime is no evidence of a new login (the landing's review). With no such cache the log refuses.

- `account-tokens`: optional per-row `token_skip_hosts` preserves a host's own OAuth sign-in,
  skipping delivery, check and dry-run there before reading its home. Host names match without
  case: a Mac by its own name or LocalHostName (the name `account` uses), a node by its folder,
  configured name or guest identity, locally as well as remotely, and a builder user by its own
  name or its host's. Malformed policies and unreadable node identities refuse the row.
  `account` judges a row on its excluded host as an OAuth login: check, doctor and setup owe no
  token there, and a lapsed sign-in's fix is `claude auth login`, never a delivery, while the
  OAuth identity and health checks stay.

- `hosts`' park word: a `merge-conflict` park whose wake is set reads "conflicts with main" (queue-no-eat
  S11); past its wakes it reads as any job park.
- `ops`: the open `ops:auto` PR count skips a registry owner GitHub's search will not search for the
  machine account (HTTP 422, "cannot be searched") as 0, rather than reading the whole count as unread,
  which had refused every rung-1 bug on the `max_open_auto_prs` cap; another 422, any other refusal and a
  registry with no owner searched still read unread. The check slots' read moves to `lib/ops_slots.py`,
  keeping `bin/ops` under quality's giant line.
- node-sweep-starved (2026-12-13): `hosts sample --put --refresh` bounds its `hosts-sample.lock` wait to
  `REFRESH_LOCK_WAIT` (20 s, env `HOSTS_LOCK_WAIT`) instead of stacking behind an overrun sampler for 8 min,
  releases the lock before detached `reef_soon`/`reread_soon` helpers, and kills timed-out peer descendants in
  `hosts.run()` while staying in `hosts`'s process group so an outer sweep timeout stops the whole tree.
  `health_ff.py --scheduled` lowers its CPU and I/O priority on Linux nodes.

- Scoped facts and health resolve yards through helm's node-aware alias reader, including authorized
  shared guests; an unresolved configured yard remains unread. The 150-second budget also bounds
  local commands and Git membership reads, retaining completed rows on expiry. Login rows require
  a nonempty label and well-formed supplied limits before sanitization (a null `limits` is account's own
  "no reading"). Peer regression baselines refresh after the fixture's queue-ID change and keep timestamps fixed.
- token-store: the login registry is the one store of every account token a tool may use. Claude logins stay its
  `accounts` rows; any other token (a GitHub fine-grained token, an Atlassian key) is one entry of a new top-level
  `tokens` list — `name`, `provider`, `token_secret` (`<file>:<KEY>` in `_secrets`), optional `env`, `scope`,
  `expires` (ISO date), `enabled` (true or false; any other value refuses the token) — kept apart from the rows so pick, limits, doctor, the guards and
  account-tokens' delivery never meet a row that is no login (no host delivery for these: a tool resolves its token
  where it runs). `lib/tokenstore.py` resolves a name through account-tokens' own `resolve_secret` (one parser) and
  never prints, logs or puts a value on a command line. `account tokens [NAME] [--check] [--json]` lists names,
  providers, scope and expiry, never a value (`--check` reads each secret and drops it). A missing, unreadable,
  disabled or expired token is a refusal naming the key and the `_secrets` file (a disabled one, the registry); one ending
  within 14 days runs with a warning on stderr. For the runner's follow-up branch, the call:
  from a shell, `<checkout>/modules/lighthouse/bin/account run-with <name>:<ENV> [<name>:<ENV>…] -- <cmd> [args…]`
  (a bare `<name>` fills its entry's `env`; exit 2 on a refusal, 127 when the command does not start, else the
  command's own; `env`, `printenv`, `echo` and the like are refused as commands, an accident's guard: a child
  handed a token can still print it); from Python,
  `sys.path.append(f"{checkout}/modules/lighthouse/lib"); import tokenstore;
  env = tokenstore.token_env(["<name>:GH_TOKEN"])` then `subprocess.run(cmd, env=env)`, catching
  `tokenstore.Refused` (all or nothing, an unreadable registry or vault included; the caller's import path and
  module names are left as they were; `<checkout>` is the main checkout the config dir's `home` file names).
  From the landing review: `expires` is absent, a `YYYY-MM-DD` string, or refused, the same verdict on every Python, and a
  token works through that day in UTC; a token may not go into a variable a command reads as a path or a setting
  (HOME, PATH, TMPDIR, BASH_ENV and the like, or a name under a prefix such as `GIT_`, `LD_`, `NODE_` or `PYTHON`
  unless it ends `_TOKEN`, `_KEY`, `_SECRET` or `_PASSWORD`, as `NODE_AUTH_TOKEN` does, bar git's two key paths); a
  registry other than
  the config dir's own with no `SECRETS_DIR` is refused, so a fixture reads the live vault only when `SECRETS_DIR`
  names it; a secret is read in a child process for 20 s at most, then refused, since a vault on a synced drive may
  never answer an app without the grant, and is not tried again for a minute within one Python process (each `account run-with` is
  a fresh process, so a fresh 20 s try); the paths follow the environment at each call; the command
  run-with starts gets SIGPIPE's default back; `account tokens NAME --json` lists a disabled or malformed entry
  rather than printing nothing; a malformed `env` or a `token_secret` (or `env`) whose file or key starts with a known
  token prefix (`gh[pousr]_`, `github_pat_`, `ATATT`, `sk-`) is refused and left out of listings and refusals, never
  echoed; only a missing secret file or missing/empty key asks the owner to add it by hand (an unreadable file is
  reported as unread). The Python road prints no expiry warning itself: `tokenstore.warnings(specs)` gives the lines
  `account run-with` prints. From the second landing review: a field a listing prints is printed only once it
  validates, and a name, provider, scope or expires holding a vendor token's prefix anywhere a word starts
  (`GH_TOKEN=ghp_…`, a leading space, `token:ghp_…`, a string inside a list or an object; a name or provider of
  the name's own shape, such as `openai-sk-admin`, is judged by its start as `env` and `token_secret` are) is
  refused, never echoed, whichever problem is named first, and a name that does not validate is refused naming its
  problem when asked for by its text (a bad `expires` or
  `enabled` is named without its text); a vault file that is no UTF-8 text is refused as such, never with the
  decoder's byte of the file; every `<scheme>_proxy` in any case and the JVM's option variables join the reserved
  ones; every entry of a name given twice is refused, the first too; `token_env` keeps no value read before a later
  refusal, nor `run_with` after an exec that fails; `run_with` from a worker thread leaves the signals as they are.

- Scoped peers are the hosts the scope names (its yard and berths, else its repos' `hosts`), never the whole
  fleet: a builder login or another scope's node never hears the scope's name, and a peer with no member clone
  is left out rather than read unread (a clone a glob entry takes counts as a member, found by the core's own
  `entry_takes` at any depth, dot-named folders included, once no listed member is here; a members folder that will
  not list, a member behind a link or under a folder that will not open reads unread, and a peer's reply nested too
  deep for JSON is unread too). A peer collects within
  its caller's ssh call, less a 15-second margin (its connect, start-up and print), the yard first; only this
  scope's, the fleet's or an unnamed broken queue store marks its queue unread; the peer bootstrap reads `home`
  as the core does.
- Scope-console facts retain failed or malformed login reads as unread, including after a peer
  merge; healthy runs and queue entries remain available beside the unread source.
- `publish` and `drive-limits` stalled-probe regressions allow healthy lookups 2 seconds to answer
  on a loaded runner; the linked-config case retains its 15-second outer timeout.
- `hosts`: a park of class `handback` reads "handed back: waits for its cause", never "parked for a person": the
  queue's sweep wakes it once its cause is gone (park-prevention S4).
- `scratch_allow` removes only Git's terminating newline from the worktree root,
  preserving trailing whitespace and keeping trimmed sibling paths outside its allowance.
  It reads Git's answer as bytes (`os.fsdecode` after one `\n`): text mode had turned a
  root's own trailing `\r\n` into `\n`, trimming the root to its sibling's name. A regular
  file with a second hard link gets no answer (a uv venv's files share the cache's bytes on
  ext4), and a git root that is the home folder or holds it is no worktree.

- `scratch_allow` consumes printf `%s` and `%%` as complete format tokens, preserves
  success-gated pipelines after `cd`, and distinguishes reverse ordering (`sort -r`,
  `ls -r`) from recursive operations. Writes can use scratch-folder participation
  from any stage of their own pipeline; sequential groups cannot borrow it.

- `scratch_allow` validates the implicit current-directory operand of operandless `ls`
  calls. Recursive listings of the worktree defer to normal permissions; listings inside
  the scratch folder retain their allowance, and protected cwd components stay closed.

- Scope console S2: `hosts --json --scope NAME` reads only that confidential scope's runs, queue and
  login windows, inside the scope, including authorized peer reads; missing readers stay unread.
  Daily health checks document ages and Team receipts by scope marker, reporting stale documents
  and published pages left without their valid `sheep` block.
- `secrets_guard`'s child sends its verdict before its fence.log line, and the parent keeps a verdict it has
  read until the child exits or the budget ends: a logging stall never turns a decided deny into the text-only
  fallback (which compared a path's text with the fence's real-path forms, so a path through a link, a Mac's
  `/var/folders`, passed). The vault folders the Drive glob finds and atlas's vault (recorded before the walls for a
  vendor call) reach the fallback too. The budget and the relay move to `secrets_policy.py`, loaded before the
  fork. tests/secrets_budget.py builds its root through a link; hooks.sh stalls past the budget with a mounted
  Drive and an atlas vault. Every small policy file (accounts, the guarded dirs, the projects folder) is read
  before the Drive glob; past the budget the fence's retained real-path forms are joined by their text forms, a
  walker's word no longer counts as a walked folder, and a bulletin path counts as there; the parent closes the
  pipe when it gives up, so a late child logs nothing. Cases: secrets_budget's `*-user-stall` (retention) and
  `*-glob-stall`.

- `quiet-account --self [--check]` disables eleven per-user Apple indexing and knowledge agents
  without sudo or logging out. `--fleet [--check]` sends the script over ssh to the overlay's
  `lighthouse/quiet-logins`, including Macs with no checkout; unreachable aliases do not stop
  the run, and each alias is bounded (`QUIET_SSH_TIMEOUT`, 120 s) so a wedged host reads
  unreachable rather than stalling it. Both `=> disabled` and the older `=> true` read as off. Daily
  `health` reapplies it and posts once for settings still owed (`HEALTH_QUIET=off`
  skips it). Volume indexing remains the owner's separate `mdutil` step.

- agy-two-logins S2: account-tokens names a builder's home for a row through the core's `login_road.builder_home`,
  the rule builder-host reports by; login_road's cases run three agy rows, the first refused at 71% of its own 70%
  week bar and run at 69%.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs. Newer suites use the shared helpers while keeping their output variants.

- `secrets_guard` retains completed worktree discovery, fence roots and user-home expansions through timeout.
  Confidential external worktrees and linked memory stay closed if logging stalls; fallback never repeats
  `~user` database lookups. The missing-core connector fixture now copies both guard helpers.

- `secrets_guard` sends completed policy reads through its verdict pipe and uses only those snapshots and
  literal rules after a timeout. The parent never retries registry discovery or fence logging; tests stall
  the registry reads and logging directory themselves, including a configured home retained from policy.
  The local helper import now declares its required path load to the quality gate.

- `secrets_guard` keeps the NAS `.env` rules active when no Drive secrets folder is mounted: Read, Edit and Bash
  still refuse those names without looking up the NAS path. `.env.example`, link removal and ordinary paths
  keep their previous verdicts. Regression cases run with filesystem lookups trapped.
- The guard's pure shell parser moves unchanged into `hooks/secrets_shell.py`, loaded inside its existing
  budget. This keeps `secrets_guard.py` below the quality gate's 3,000-line limit; the vendor fixture carries
  the helper beside the guard.

- `publish` classifies failures reading source descriptor metadata as source errors, both before
  and after streaming. Fault-injection regressions verify no new queue entries, unchanged older
  entries, temporary-file cleanup and delivery of subsequent healthy files to both destinations.

- `publish` defers queue changes until destination attempts finish and the source passes its
  final check. A late source-read failure or replacement creates no retry entry and leaves older
  entries unchanged; source failures are reported for both destinations. Regressions combine
  NAS downtime with read failure, replacement and final identity failure, with and without an
  existing retry entry.

- `account pick` accepts `week_lend_finish_hard_max` in registry rules and budgets.json: a receipted finish uses
  that lend bar, including overdraw and held room, while builds and limits keep the plain bar. Invalid values
  fall back to the plain lend bar; finish ceilings and routing fences still apply.

- `scratch_allow` requires exact resolved containment, including copy destination names and
  implicit children, instead of relying on the deny fence's macOS case folding. Protected
  components are checked in the original absolute pathname as well as resolved spellings,
  so a parent symlink cannot hide them.

- `scratch_allow` defers removals before later commands or inside pipelines, validates copy
  destinations by their own name as well as their target, and treats `sort -o` and `uniq`'s
  output operand as writes requiring scratch-folder use in that command or pipeline.

- `scratch_allow` defers recursive copies, directory transfers, symlink moves and directory
  diffs to normal permission checks. A copy or move cannot install nested links under a new
  name before a later segment uses it, and `diff` cannot follow an unchecked implicit child.
  File moves check implicit destination children as copies do; ordinary file work still passes.

- `publish` retains the source and fails if its identity or streamed digest changes between destination
  copies; a move verifies its identity and digest again before deletion. Destination configuration bounds
  target inspection while accepting both folder symlinks and symlinks to files containing paths. An unanswered
  lookup counts as down without a second wait. Regression cases cover replacements, in-place rewrites,
  equal metadata with different digests, both link forms, and stalled target inspection.

- `account vscode` makes a token login's profile too (vscode-token-profiles): its panel starts through the new
  `bin/vscode-claude` (the extension's `claudeCode.claudeProcessWrapper`), which reads the login's `.oauth-token` at
  each start, so a token login no longer has to run in a Terminal. Doctor's profile check and tenant ties count a
  token login's profile once it has the wrapper, and the guard's way in names that profile; a stale tie to a token
  login's profile is now fixed by `account vscode`, not the Default profile. On a Mac with VS Code, doctor asks once
  for `account vscode <label>` per existing token login (orca-sync makes a profile only at a login's first sync), and
  a profile whose wrapper path no longer starts (a removed worktree's copy) is no longer counted as ready.

- `scratch_allow`: a Bash PreToolUse hook approves simple file work (cat, cp, ls, mkdir,
  redirects, pipes and the like) once every named path resolves inside this session's own
  scratch folder or current worktree, at least one in the folder. It reads the leading `S=`,
  `V=`, `SP=` and `d=` assignments the permission prompts showed, computes the folder for Claude
  Code 2.1.339's layout and the older one (the payload names none), and proves the command by a
  small raw-text grammar, since the Bash tool's zsh reads comments, quoted assignments, `$'…'`,
  `$S:h`, `=cmd` and `<->` otherwise than a lenient tokenizer. It stays silent on outside paths,
  symlink escapes, substitutions, traversal, interpreters, long options, the worktree's `.git`
  and `.claude` in any case, rm, rmdir and mv outside the folder, plan mode and unsandboxed
  calls. It never denies; deny rules and parallel deny hooks keep precedence. The plugin wires
  Bash only; an overlay wires it into login settings through its installer, and until it does
  only a plugin install runs it (`tests/scratch_allow.sh`).
- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py`, migrated identical test helpers to `modules/regatta/tests/lib/suite.sh`, and documented `mac_setup.sh` and `parity.sh`'s `check()` variants.
- `health` skips macOS's PID 0 `kernel_task` row in the process-memory snapshot, preserving other processes'
  footprint alarms and restart advice instead of marking a valid snapshot blind.

- `account-tokens` reads a builder line whose alias carries no user (an ssh-config alias) through `ssh -G`, which
  connects nowhere, and matches a peer Mac's builder by its host's name; a `*-<vendor>` line it still cannot read is
  printed as skipped. Where a builder is comes from the line's host part, never ssh's resolved HostName, and a
  builder takes a login only as builder-host's own rule lets it take that login's work: no tenants written passes,
  another tenant's login than the vault owner's never goes, a confined login only where its confinement holds the
  builder's open repos (a tenancy that does not read, no vault key or two owners refuse).
  A remote agent's write refusal is its JSON answer, not a traceback. A parked Claude token row is no longer refreshed until it is unparked (`account-tokens --label`).

- `account-tokens` skips a node's own user for a Codex or Antigravity row (routing only there; the node's builder
  user holds the sign-in), from the owner's Mac and on the node itself, its walk row's home left alone, names a builder by its alias's user (`<vendor>@host`) whatever its host is called, and
  takes a Drive link it may not open with no readable copy, or an entry whose address is there and empty, as an
  unknown login: an agy row then fails rather than deliver.

- `health` adds a daily process-memory watch beside kalloc: macOS `top` footprint (including compressed/swapped memory),
  warn at 4 GiB and alarm at 8 GiB, configurable through `lighthouse/procmem-warn-gb` and `lighthouse/procmem-alarm-gb`.
  Logs process names/pids and informational swap used/total; stable alarms and blind reads post once under separate
  records, warn retains an alarm and a clean reading clears it. Commands are bounded; restart advice never runs a
  restart. `HEALTH_PROCMEM=off` disables it; Linux is quietly n/a because RSS measures something different.

- `account`: a token row's Fable room is read, no longer refused as unknown (fable-room-token). Its get_usage answers no
  `limits[]` and its haiku headers name no Fable window, so `pick --room fable` (on a row judge would run), a ship's pick
  and the new `limits --room fable` read it by one minimal call of the `fable` alias: answered as Fable, the room is open;
  refused for the model (`model_not_found`, 403, 404), its plan lacks Fable (lasting); refused for limits, Fable's week
  reads 100 % until the refusal's reset (it waits). The answer stands an hour in `<home>/fable-probe.json`, stamped with
  its seat, an unclassified one 10 min before another call; `--cached` readers, doctor and plain `limits` read it and never
  call, and no other row calls. `limits` shows the source: "fable: yes (probed 21:02, allowed)".
  `seven_day_overage_included` is not read as Fable's week: what it measures is not known.

- `hosts`' queue view names built work (the queue row's `shown_built`) `built: its landing takes it` and counts it as
  `built`, apart from `parked`, in its text line too (park-prevention S5: built work is no person's park).
- health (red-main-card, the 11-30 sitting's D3-A parts 2-3): a failure line advising `bootstrap.sh --hooks` is
  run once and the check rechecked, `healed` printed only on a green recheck (`--config` is named, never run: from
  launchd it would drop Drive links and write the config table, so it stays sync.py's guarded road); a red check
  of a host-state fault class (advised `--hooks` or `--config`; never main's own content, red on every host)
  withholds `host-config` in health's own veto (`health-features.json`), so a repo whose check declares that need
  skips the host until a green pass empties it; health writes no features line and no live limit. The full pass
  reruns each open main-red card's command on main under the card's login and mode (wharf-runs' `main_red.py refresh`).

- `ops` no longer counts "a gated path" as a held class of an issue (the owner, 2026-12-05): a fix to a path on
  `autofinish_exclude` lands unattended as any other.
- `hosts`' park word reads a park's wake (park-prevention S2): a `ci` park "waits for its CI", and "waits for an
  answer" only where an answer wakes it (a vendor `ask` hold has no wake: "parked for a person").
- `account-tokens` fences a vendor builder on a yard node by that node's logins file (named `<node>-<vendor>`, or
  reached through the node's alias or host), and delivers a builder's Antigravity row to a home it reads: its
  native home for the owner's native row, else `.regatta-logins/<label>/.gemini` under its home folder. An agy row whose logins file
  exists and does not read fails rather than deliver past the identity check. `probe_agy` takes a Mac builder's
  own builder keychain as its native home's sign-in, never as a shadow; the secrets guard names each own home's
  `.regatta-logins/*/.gemini` sign-ins and hooks without a registry.

- `account-tokens` resolves expected emails in account's source order: a Drive link outside claude-host uses
  only its local copy; otherwise the file precedes its copy. Missing labels fall through, including with
  `ACCOUNT_LOGINS`, and the lookup reuses account's bounded Drive reader without updating cached metadata.

- Antigravity routing metadata includes opaque row and expected-email references for builder authorization.
  Login-road probe fixtures cover both platform selectors and mock keychain metadata; public fixture paths
  avoid a literal home-path spelling.

- Login-road shares vendor login facts with probes, delivery and build homes. Antigravity and Codex rows with
  separate homes can be enabled and picked independently; Orca's unnamed agy card stays at the native home.
  `account-tokens` delivers complete agy sign-in JSON to owners, peers, fenced nodes and vendor builders, retaining
  unattended-write refusal. Codex ChatGPT sign-ins stay per host because refresh rotates the auth bundle.
  Custom registry homes keep their credential files under the existing secrets guard, and vendor-hooks discovers
  every registered Antigravity home beside the native one.

- `hosts sample` puts `lookout` on the host's row: whether this host's keel lookout acts (`keel lookout armed`'s
  `live`): true armed with a pass within the hour, false disarmed, null armed with no recent pass (a Mac just awake)
  or when keel does not answer. keel's host rule acts for a branch's run host only where the row says false, and
  hands the event to it otherwise (lookout-dead-host).
- Mail custody guards include temporary client/token files in discovery and literal rules, for shared and confidential storage. Anchor Grep checks strip initial UTF-8 BOMs before detecting ignore-file negations, matching ripgrep; the existing denial matrix also covers temporary files and BOM-prefixed `.ignore`/`.rgignore` rules.
- `drain plan --json` carries the backlog's room beside the plan (account-drain S6), never published: per account the
  week points its drain line leaves unspent at its recorded burn, the fleet's committed builds counted (a lend row only
  its held room, in its last 48 h), 0 for the primary, a report row, a registry `rules.drain` or `rules.overdraw`
  present and not true, a routing login the tenants file confines, a login whose last probe reached no first turn
  (ops' weeks row and `drain record` carry `confined` and `probe` from `account limits --json`) and a row the desk read
  as not eligible, null where a figure does not read; `slack` sums it per provider.
- `account-tokens`, `account`, `orca-claude`: `"via": "orca"` Claude rows may carry `"token_secret"`. `account-tokens`
  resolves each host's target dir where it lives — on this Mac and peer Macs, `.claude/account-orca.json`'s Orca profile
  home (skipping Macs without the login in Orca on unscoped runs, and never creating a missing Orca dir or running
  `account add`); on fenced yard nodes (over ssh or `--local`), the node walk's `home` under `wharf-runs/node/logins`
  with `link-logins` — and `--check` and `--dry-run` report each host's dir or why it has none without sending secret
  bytes. While a `token_secret` row's `.oauth-token` is owed on a real dir, `account` falls back to the dir's own OAuth
  sign-in (with the login guard enforced and `account check` flagging `.oauth-token` owed) so sessions keep starting
  between the registry edit and delivery. `account doctor` and `allowed` omit VS Code profile expectations for token and
  fallback-token logins (flagging stale tied profiles), and `orca-claude` refuses `--remote-control` and `--chrome` in a
  token-only tenant's or scope's repo in one plain line naming the inference-only limit (`tests/account.sh`,
  `tests/orca-claude.sh`).
- Discord rig S2 review: credential file walls judge whole interpreter code as text, including comments, f-strings, Node regexes and template expressions. Discovered paths and their home-relative spellings refuse as substrings; code punctuation ends literal paths without widening shell matching. Spaced-root cases cover command-line code and heredocs; file tools and shell verbs still allow neighbouring files.
- Discord rig S2: the secrets guard closes `discord-rig/bot.json` in configured and native config dirs, and the channel plugin's `.env` in Claude homes or `DISCORD_STATE_DIR`. Existing credential denials and neighbouring-file allowances run beside the new cases, including all three CLIs' payloads.
- parity_rules.py's gh row (runs-gh-split S2): its allow case is `gh pr view 12`, which an unattended vendor run now
  reads through checkpoint's words road, beside `gh pr merge 12` still denied on every road.
- `tests/check.sh` (`ci-solid` S2, R16): when `LIGHTHOUSE_CHECK_JOBS` is unset, defaults to `min(6, cgroup CPU quota)`
  via `regatta`'s `hooks/cgroup.py`.

- `drain plan` (account-drain S5): the steer's weight per vendor, needed ÷ achieved over its draining logins (fixed
  week resets only; not the primary, a lend row, a row S6's room keeps out of every lift, or a login the registry
  narrows, read once with the room), ¼ to 4, expiring at the earliest of their
  resets, published as the plan's `vendors` by `drain apply`; `drain log` prints buildercoin's `steer` rows.
- `ops` (issue loop S13): adds `lib/issue_classes.json` & `lib/issue_classes.py` as the shared outage class table
  (reused by the census and recurrence probe scripts) and `lib/ops_s13.py`: `ops sample` closes open `Overdraw:`
  issues once fresh limits or `drain.jsonl` readings prove the week reset (stale `rolled()` caches kept open),
  `ops ingest` records closed issues' `recovery` vs `disposition` outcomes apart in `intake.jsonl` and `ops digest`,
  and desk recurrence files one quiet `bug` + `recurring` issue at a key's third opening in seven days outside
  landings and owner classes (later openings comment on it; gated on `ops arm`, and an unarmed desk logs
  `would` and queues nothing). A pass's openings wait in `ops-recur-pending.jsonl` until recurrence drains them
  under `recur.lock`; a filing is looked up by its op before any POST, so a lost reply never files twice.
- `secrets_guard` (comms S5): closed the remaining custody walk and bypass shapes (`anchor_logins`
  now unions disk `<projects>/*/.regatta/comms*` globs with the registry so a torn registry drops
  no anchor row; recursive readers with no path inside custody/anchor roots, `git clean -x`/`-X`,
  `git add -f`, `git diff --no-index`, `git grep --no-index`/`--untracked`/`-f`, `pushd`/`popd`,
  `env -C`, `xargs` pipelines (including `find ... | xargs` and `xargs ... <<<` here-strings),
  `<<<` here-string execution, `.reg*` globs and Darwin APFS case variants stay refused), while Claude's own `Grep` without `glob` passes on a clean git anchor
  root after an fsmonitor-safe, `GIT_*`-stripped verify that custody rows are untracked and
  git-ignored with no ancestor `.ignore`/`.rgignore` `!` negations or `RIPGREP_CONFIG_PATH`
  (`tests/hooks.sh`, `tests/parity.sh`; settles `[comms-anchor-walks]`). `bash_hit` runs origin/main's reader
  beside the new parser and either one's denial stands, so no denial main had is lost (the parser alone passed
  4,614 of main's 46,537 in a differential run of 95,625 generated commands, with the files and guarded walls; the
  shared walker helpers are the floor's too, so the fence's grep `-E`/`--color` shapes were lost until the S5 landing
  review kept rg's own value options to rg); git's custody reading (`git add -f`, `git clean -x`…) is the custody
  wall's alone, every other wall keeping main's git; the anchor check matches ignore lines by exact case, as
  ripgrep does, whatever `core.ignorecase` says, and refuses an anchor whose `.git` is a submodule's or a
  separate-git-dir's gitfile or that holds a nested repo above a custody row (rg skips the exclude there); a here-string
  that names a custody path stays refused, as main refused it. xargs's options are read as getopt reads them
  (`-Ipath`, `-i`, `-0I{}`, `-J`), an `-a` file is judged where xargs runs, a chained xargs keeps the first one's
  placeholder, git grep's `-3f` reads a file, a find's names count as handed to git, and an expanded xargs's
  output reaches the next pipe (the build review's narrow round).
- Held room (account-drain S4): `drain plan|apply|log`. The desk's `apply`, run by `ops sample` after `drain record`,
  publishes per account the held curve, burn rate, the fleet's committed runs and a backed-off drain_to (R15) at the
  hosts ref's root. A torn registry or no fresh sample publishes nothing. `account`'s `lend_bar` lends a lend row's held
  room in its week's last 48 h under the same mode line: `on` grants, logged as an overdraw is (`lend: true`); `advise`
  logs a `lend` row only; `off` never. The drain line takes the plan's rate, drain_to and fleet count; a plan copy that
  does not read lifts nothing. A lend row's own work refused while its loans stood writes a `starved` row, which hosts
  exports by stamp and `drain report`'s G3 counts. hosts' row adds unfenced granted lifts by login, a loan once
  `account overdraw-log` records its start (a pick's own `lend` row may be a judge's: a dry run, autofinish's week); a pinned loan past
  its soft week bar too stays a loan, and `drain log` prints a started loan as such. `host_runs` reads an
  unread hosts ref as unknown runs, never this host's own count. `ops sample` bounds `drain apply` at 260 s and stops
  its process group with it. `account pick --lend` marks a caller that logs a loan: in `on` held room lends to it (and
  to `--overdraw`) alone; `orca-claude` passes it. ops' overdraw closer also closes a `Lend lift: …` issue.

- `trust-projects` answers Claude Code's external-imports dialog No, ahead, for every dir that ends trusted (the
  projects folder, its repos, and any entry already trusted) where the entry holds no answer:
  `hasClaudeMdExternalIncludesWarningShown` true, and `hasClaudeMdExternalIncludesApproved` false where absent, the
  keys Claude Code itself writes for a No. A Yes a person gave is kept; `--no-external-imports` still answers No over it.
  An unattended start on a login dir whose CLAUDE.md is not the default dir's met that dialog with no one to answer it,
  and never began (regatta#1047). Under the No the login's own CLAUDE.md imports still load; only the default dir's,
  read as an ancestor's project memory, are held back (2.1.337 probed). `--check` lists such a dir as `unanswered`, and
  a run that writes only the answer says `answered`.
- `account pick` (account-drain S3) computes the base walk and pressure from cached readings, with registry order
  for ties and the primary last. Drain mode `advise` logs the proposed order only, `on` uses it, and `off` leaves
  the walk alone. Ships keep their order. `--prefer LABEL` tries that row under every normal refusal, then walks on;
  a label this host's registry lacks, a disabled row or another provider's is said on stderr and walked past.
  The hosts page reads a preference as no login pin.

- `account` reads a token row's `.oauth-token` through the core's `oauth_token_state`, the reader the core's
  `token_login_env` also uses (token-children).
- `burst` (ci-burst-vms S1): per-VM bars and a first spot tier, starting above one minute of
  drain without wait or sustain, draining only on an empty queue after its minimum run. A spot
  stop the rule did not plan is recorded as a preemption before a later retry; a planned stop
  that never takes is issued again. Billing keeps every gap on the over-count side (a run between
  two reads, STOPPING without a stop stamp, a stop and a start between reads) and splits at UTC
  month boundaries; dry ticks carry their uncommitted billing (a plan reads the live state, S4's).
  The hard ceiling stops booting VMs too and reads an unreadable ledger as spent; GCE's other
  states fold onto the rule's (STOPPED a stop, PENDING_STOP and DEPROVISIONING stopping, the
  rest unread), and two entries naming one instance are refused.
  The VMs' arch is read from their listed runners: a job of another arch is no backlog of theirs,
  and a usual runner of another arch counts in the pool only while an arch-less job waits.
- `health --ff-only` (evolve-in-place): stages a tracked in_place record that holds origin's very bytes before
  the fast-forward, through sync.py's rule, and names it in the pass's line.
- `secrets_guard` (comms S4): the existing file wall closes both mail rigs' per-account clients
  and tokens, both comms books, proposed contacts and hash keys, in configured and default
  directories and confidential scopes' anchor checkouts. File tools, relative reads, globs,
  links and copies are covered, with commit messages and `git diff` mentions allowed
  (`tests/hooks.sh`, `tests/parity.sh`). Relative writes before file creation are closed too;
  literal glob characters in config, state and anchor roots no longer hide custody files
  from discovery (`tests/hooks.sh`).
  A registry scope the anchor scan cannot read drops that scope's rows alone, and each wall is
  built as it is judged, so the `_secrets` wall never waits on the anchor scan.
  Regression cases through `vendor_hook` confirm agy's `grep_search`, `codebase_search` and
  `code_search` refuse anchor-root walks even with `Includes` and git excludes; searches
  limited to ordinary source files still pass (`tests/hooks.sh`).
- `bin/burst` and `lib/burst.py` (ci-burst-vms S1, docs/ci-burst-vms-2026-12-03.md): the rule that wakes a stopped
  cloud runner VM when the Linux CI queue outgrows the usual runners, drains it when the queue calms and holds the
  month's spend under a ceiling (disks counted from day 1), and a planner over it: `burst plan`, `tick --dry-run` (its
  own clocks, between dry runs) and `status`, reading GitHub through `ci-provider --overflow reading` and each VM
  through `gcloud compute instances describe` alone. The live tick is S4's and refuses; no `lighthouse/burst.json`,
  nothing read. Tests: tests/burst.sh, tests/burst_rule.py (the rule's cases and two replays of a backlog).
- `deadman`: the default `grace_s` is 1200 s (was 600). A yard's `ask poll` now runs wharf's pass as its own step
  before its tick, so one poll's ping can come up to the step's 600 s later than the last; at 300 + 600 a healthy
  busy yard read as silent. Takes effect at the Worker's next `deadman deploy`; a `grace_s` in `deadman.json` still wins.
- `health --ff-only` refuses to fast-forward a main whose in_place path origin adds while this checkout holds other bytes there, and names the file (sync.py's rule; where sync.py does not load, `--no-overwrite-ignore` for a repo naming in_place); an ignored file outside in_place, or a byte-identical copy, moves as before, so a git-ignored same-day draft is never replaced by origin's landed copy (evolve-in-place-followups).
- `hosts`: the queue view drops a done ledger job and gives a parked one its park in fixed words (`park`), counted apart (`parked`; queue-no-eat S3).
- The drain line (account-drain S2, 2026-11-28): where `account`'s `judge` refuses a login on a week bar alone, it judges
  the week again under `max(static bar, drain_to − rate × h)`, h the hours from the reading's own sample time to the
  week's reset: drain_to 97 for a build and 99 for a landing, rate 1.5 points an hour capped by the 5-hour bar. Every
  week bar is lifted, hard included (the owner's D2-A); a start must fit under it with what this host's live runs on
  the login commit, and in the 5-hour window, and nothing before the week (the login guard, a cooldown, paid overage)
  or after it (the 5-hour rules, the lend bar, a scope's login, tenancy, Fable's week) is passed. `may_overdraw` and
  `rules.drain` (registry only; `false` never lifts) narrow it. The mode line `lighthouse/drain` (`mode=on|advise|off`)
  ships `advise`: every verdict stays static and `pick` logs the first lift its walk would grant as a `lift` row in the
  log dir's `drain.jsonl`, which `hosts sample` counts in the host's row (`drain`); `on` grants it; a line that does
  not read is `off`. `account drain-mode` is its trial reader. A reading stamped after now is read as taken now, and
  one the line cannot read keeps the static verdict. Tests: tests/drain_line.sh.
- The account drain's record and report (account-drain S1, 2026-11-26): `bin/drain`. `drain record`, run by `ops sample`
  after its row (on the ops host, in the desk's job only), appends a row per account per sample to the log dir's
  `drain.jsonl` (two registry rows on one login share one), a reset row as each window's reset passes, with the last
  reading, its age, the waste and the hours it stood spent (a vendor's mid-week refresh is a row of its own, never
  waste; fixed or rolling learnt from two passes), the fleet's live runs per login from the hosts rows and a hash of the
  budgets file's rows. `drain report [--json]` prints the design's goals G1-G4. `ops`' weeks keep both reset times, an
  Antigravity reading's buckets, provider, primary, `same_as` and `rolled`: `account limits --cached --json` keeps,
  as `rolled_from`, the figure and reset of each window its roll read as 0, so a week ends on its last real reading.
  G4's open login counts a lend row while its week is under its bar. Cases: tests/drain.sh, tests/ops.sh, tests/account.sh.
- secrets_guard never freezes a session on a stuck mount (the home repo's NAS-hang record, D1 A+B). (A) A path
  under `lighthouse/nas` (the core's `hooks/nolookup.py`) is judged by its text, with no realpath, stat, glob or git,
  and a `.env` there is refused by its name (in any case, on a Mac's case-insensitive disk); one that only passes
  through the root has each passage through it cut
  out (the core's `nolookup.fold`: the parts outside kept as typed, so a `..` after a link still follows the link),
  then is followed as before. (B) The checks, the import's Drive glob included, run in a forked child
  under a 5-second budget (`SECRETS_GUARD_BUDGET` in tests; a bad value means 5). Past it the parent judges by the
  text alone: no lookups, a `.env` refused by its name, the fence by its paths as typed and its door shut. It says
  so on stderr and exits without waiting for the child, which then logs no fence refusal of its own. A fork that
  fails checks in place. Cost: median 237 to
  255 ms per call on a Linux node at load 50 (30 calls each, interleaved). Cases: tests/hooks.sh, "a stuck mount".
- `publish` streams (publish-stream-port): a copy goes to the temp name in 8 MB chunks, hashed as the bytes pass,
  and the read-back is a chunked sha256. A 1 GiB publish to two local scratch destinations peaked at 56.25 MiB RSS
  in 25.43 s (Linux, 2026-12-10, child `getrusage`; GNU time unavailable), below the 100 MB target even with both
  copies verified. A destination's root has `PUBLISH_PROBE_TIMEOUT`
  seconds (30) to answer a stat, in a thread: a root that does not answer, as a hung autofs mount, counts as down
  and is waited on once per call (the gate's look, put and `--status` share the verdict), so the other destination
  still takes its copies, and `--status` prints it `DOWN`; a root that answered is asked again at each use, so one
  unmounted mid-call is never made again. Configured destination links are inspected at startup in a thread bounded by
  `PUBLISH_PROBE_TIMEOUT`, relative links included; a lookup that does not answer counts as down for the call,
  with no second wait. Whether a thread
  stuck in the kernel holds up the exit is untested. A source that cannot be read, at the start or mid-copy, is named at each
  destination, never queued and never a destination down. Cases: tests/publish.sh, "streaming…", and
  tests/drive_limits.sh, the Drive share hung under the gate.
- `design_route`'s I/O-policy call and share-list read and `tool_path`'s stdin read name their types; the hooks'
  boundaries and `account`'s two registry reads carry a `cq: broad-silent` reason (code-quality S11).
- `ops` (the issue loop's S7, docs/issue-loop-2026-11-21.md): the desk judges and closes. `classify` reads a
  filed bug's head (wharf's `todo-md file`) from the block before its first blank line; `place_of` judges the
  head's `Repo:` target and drops the yard rule, never naming a confidential scope; rung 1 narrows to the machine
  account and the owner's login (`helm/mention`), the head's `Auto: yes`, Size xs or s and `Reversible: yes`, and no
  attempt before. A rung-1 verdict a day after the first at the same body is takeable, and labelled `ops:takeable`
  once `ops arm` armed the desk; the count caps count labels written. `ops land` (lib/ops_land.py, in the same job)
  finds the fix's pull request by its `bl-bug-<n>` topic, labels it `ops:auto`, links it, writes its run's cost back
  to the verdict log from the day CSVs, closes the bug on R9's three facts (merged, on main, every part of a
  scheduled run green at a commit holding it, a part skipped by its own `if:` no part), reopens it on a failed run
  whose range holds the merge, and marks a failed attempt (its pull request closed unmerged, or none two weeks after
  the take) `ops:failed` with a digest. A pull request made before the bug's label is never its fix. A comment is
  posted only after the issue's comments were read for its marker, and the state is saved after each bug; a close or
  reopen whose reply was lost is the desk's when the issue reads so; a failed write is tried the next pass, then
  hourly, and spent two days on (a `spent` row the digest counts). A bug that ended after an attempt stays a
  tombstone, never taken up twice; one gone with no attempt is followed again once classify labels it anew. Two bugs
  of one number aimed at one target each link only a pull request whose body names it, held meanwhile (TODO.md
  [il-twin-issue]). The desk takes back an `ops:takeable` it put once the bug is judged otherwise, retrying each pass
  while owed, the issue closed or not, and never a label it did not put; a label POST whose reply was lost is read
  back; the second pass judges the body it fetched. A pass stops taking bugs after five minutes. `ops arm` (now in
  lib/ops_land.py) refuses an unattended caller, the desk's own job and another host; `--off` from anyone on the ops
  host, and `--off` and `--check` on another host refuse, naming where the switch is. `digest` counts the takeable,
  the labels and the land events (`tests/ops.sh`).
- `ops bound`'s prune now proves a named `Where:` symbol disappeared on main (ops-prune S6), through the shared
  judgment and reversible close (`lib/ops_prune.py`): `ops_judge.symbols` and an extended `ops_judge.held` verify the
  whole identifier in the named parent file and absent across both the removing commit's child tree and main's tip
  tree, citing the actual removing side or main commit while rejecting substrings, moved symbols, renamed restorations,
  excluded commits and unlanded reporting branches that may bring the symbol back; failed tree reads defer that bug as
  `unread`. While `ops bound --arm` is off, quiet recurring keys are now previewed as `would pruned` with the seven-day
  wait noted.
- `ops` and `account` load their peers through the core's `common.load_source`; `orca-claude`, whose launcher read must not need the core, keeps the checked `_load_source` copy. Python 3.15 removed load_module (code-quality S4).
- `hosts` keeps scrubbed model/login pin reasons in the board's queue projection and maps divergent work
  to a fixed reconciliation marker, without exposing commit subjects (model-pin-why review, 2026-11-26).
- `account` (profile-themes, 2026-11-27): a login dir links `themes/` to the default dir's, as it links
  `rules/` and `skills/`, so the theme Orca's sync writes there once reaches logins made after its run. `add`
  and `setup` fold a real `themes/` folder into the shared one when its files match or are missing there,
  and leave it, said, when one differs. They also carry the default dir's `theme` into a login's
  `settings.json` that sets none, never over one it set; `check` names both (`tests/account.sh`).
- Token delivery applies a corrected earlier mint date even when the token is unchanged, locally and over ssh;
  `--check` reports the overstated lifetime and `--dry-run` plans its correction. Re-delivery keeps an older date.
- `secrets_guard` (`telegram-rig` S4, 2026-11-26): `cli_logins()` and the CLI-logins wall now guard
  `telegram-rig`'s credential files (`telegram-rig/bot.json` and `telegram-rig/api.json` in the config dir,
  `telegram-rig/user.session` in the state dir) across file tools and Bash on every host, keeping `ls`, `stat`,
  `ln -s` and `telegram-rig/config.json` allowed (`tests/hooks.sh`, `tests/parity.sh`).
- `hosts`'s `queue_view` passes a queued entry's validated `wip_hold` (`held: <repo> has N open PRs (limit 15)`) to the
  Engine room's rows (`wharf-runs/wip-limit`, 2026-11-25).
- `connector_guard`: the login is read only where a login's own row names the server, so an identity
  tear leaves every other server as `*`, the closed list or no row decide (R10); with the overlay
  installed a missing `accounts.json` refuses such a row, as `design_route` does; deeply nested rows
  or identity JSON refuse rather than crash, and `--explain` keeps its 0-or-3 exit on a failure to judge,
  a deleted current directory included; a dangling link on the rows file's folder or the config dir
  reads as unreadable rows, never as no file. The overlay's missing `accounts.json` is judged at the
  failed read, so a re-link (`ln -sfn`) between a check and the read cannot pass; and an unmatched session
  where a login named in the row has no home here (an Orca login not read back, with or without the core)
  refuses, naming `account orca-sync`. `--explain` refuses a tool name or a key holding `__` (verdict 7).
- `connector_guard`: a login whose recorded home is gone on this Mac (a stale Orca read-back) counts as
  no home here, so an unmatched session refuses its server rather than read `*`; `--explain` judges the
  session it names, its start folder `--project-dir` (default `--cwd`), never the caller's `CLAUDE_PROJECT_DIR`.
- `connector_guard`: where a login row names the server, failed accounts or Orca identity reads
  refuse rather than fall to a wildcard row; only successfully unlabeled sessions use `*`. Both core readers share a checked Orca snapshot,
  including the core-missing fallback, so a later failed read cannot erase a login's scope row.
- beacon: `/chat`'s `offer` no longer needs the hand-off sentence in English. Where the sink relays, the
  rules have the model start a reply it cannot answer with `[[handoff]]` and give the sentence in the
  visitor's language; the Worker strips the mark and offers the button. The resting line and a refusal
  are still found by the sentence. The suite renders the widget against a minimal document: the offer
  button and the `round` classes (2026-10-25).
- Token-only homes supply their token-derived seat ID to exhaustion records even without a stored OAuth account,
  so their recorded quota locks belong to the correct login. Parity fixtures clear the launcher's worktree path.
  A torn `.claude.json` reads as unknown, never as a leftover token file's seat, so the torn re-read still decides.

- `connector_guard`: a 20-second total budget explicitly refuses a slow check in user space before the
  outer timeout (a call stuck in the kernel falls to that timeout, which `onFailure: "block"` refuses); scope and scratch paths share their worktree reads, and hook failures block.
  `--explain --transcript PATH` retains the hook's start proof after a directory change.
- `connector_guard` (slack-rig S3): independent MCP scope guard, login rows over `*`, Slack closed by
  default, including the claude.ai connector. Invalid rows refuse every MCP call; confidential rows
  reuse the fence's session-start judgement and a checked registry snapshot; empty scope paths
  refuse. Open rows survive a missing core, but are forbidden for claude.ai keys.
  `--explain` reports the same numbered verdict;
  offline cases cover registry tears, scope paths, missing core, matcher isolation and median runtime.
- The fence's one door (fence-start-door, 2026-10-31): secrets_guard's `door_ok` lets an attended session outside
  a confidential scope run exactly `pickup seed TOPIC --file BRIEF --no-start --repo REPO` and `dispatch BRANCH
  --next --repo REPO` into it (REPO a checkout of the scope's repos, BRIEF outside every scope), as one simple
  command with no operator, redirection, substitution, variable or glob, the tool word bare (no runner before
  it) or this checkout's own wharf-runs tool by path, never another folder's copy. Every other shape, verb and
  unattended caller (peer-start's marker included) is refused as before. The tools' half (wharf-runs'
  `bin/door.py`) keeps their words inside the node. Border row 50. Cases: tests/hooks.sh, "the door".
- `account tenancy PATH|KEY [--provider P] [--json]`: the tenant whose logins alone may run a repo here, and which of
  them are set up (enabled, the home on this machine, a Claude row neither marked logged out nor refused by pick's login
  guard, the scope's `login` where one is set, an Antigravity row the one an agy run here uses); exit 3 when none is, 4 when no tenancy here names the repo (a tenants key that reads nothing, or two tenants
  holding it). Read-only; wharf-runs' queue asks it before a berth claims an entry of a scope fenced by its logins
  (scope-anywhere).
- hookwatch's `no_github` reads an ssh alias under git's `git+ssh://` and `ssh+git://` spellings and the fully
  qualified `github.com.` as GitHub, as the core does (github-optional S4).
- Without GitHub (github-optional S3, 2026-10-24): hookwatch's revert PR needs a GitHub origin and
  says so in one line (nothing pushed, gh never run); the pin stands either way. It reads GitHub as the core does:
  any case, ssh.github.com, and an ssh alias through git's own ssh command. beacon's sink
  refusals say the sinks need GitHub.
- Token-backed Claude logins (`"token_secret"` on an `accounts.json` row, a 1-year `claude setup-token` secret stored at
  `<home>/.oauth-token`, mode `0600`): `bin/account-tokens` delivers each row's token from `_secrets` (`<file>:<KEY>`,
  `<file>`, or `<KEY>`, with optional `<KEY>_MINTED` / `.minted` timestamp and preserved mtime on unchanged `sha256`)
  locally and over ssh stdin to peer Macs and fenced yard nodes, running `link-logins` there (a node's walk stays
  node-up's to write: the delivery names `yard-node up … --label` where it lacks the row) without printing or logging
  secret bytes (`--check`, `--dry-run`, `--local`, `--host`, `--label`, `--json`; live writes
  refuse `CLAUDE_UNATTENDED` and `REGATTA_UNATTENDED`). `secrets_guard` closes `<claude-home>/.oauth-token` beside the
  other CLI login files. `account`'s own starts (`account run`, `cc.zsh`, its probes) take `CLAUDE_CODE_OAUTH_TOKEN`
  from `.oauth-token` (`start_env`, stripping any caller token), while everything it prints names the file and never
  the token: `pick --json` and `limits --json` carry `token_file` (and `token_login`) beside an `env` without it, and
  `account env` prints a shell substitution that reads the file; reads token rows as signed in across `credential_held`, `t<7hex>` seat ids,
  logged-out guards (never `blind` over ssh on macOS), `check`, `setup` and `doctor`, computes login ends as `mint + 365 d`
  with a 30-day renewal warning and `login_min_left` refusal, probes `get_usage` first and falls back to `probe_haiku`
  unified rate-limit headers (`rate_limit_event` / `anthropic-ratelimit-unified-*`) when `get_usage` refuses or returns
  null windows, and enforces the CLI's inference-only limit by skipping or refusing `--remote-control`, `--chrome` and
  `--bound` on token rows. `orca-claude` starts a token login with its token read from the pick's `token_file`, and
  passes a session's `--remote-control` or `--chrome` to the pick, which `--pinned` honours too: a worktree pinned to a
  token login refuses such a session.
- health: a kernel-leak watch (the 2026-10-27 RAM-leak design in regatta's docs/, D3-A): `zprint data.kalloc.1024` and
  `data_shared.kalloc.1024` (macOS 26's script-chain leak filled one or the other, freed only by a restart), in-use
  count x 1 KiB summed; a warn at 2 GiB is logged, an alarm at 4 GiB is posted like a failing check (again after a week).
  Thresholds from `lighthouse/kalloc-warn-gb` and `lighthouse/kalloc-alarm-gb`. No `zprint` (Linux, CI) or neither zone:
  one quiet n/a line; a zprint that fails, lacks the `inuse` column or prints no row for the zone is posted as a blind watch, not an n/a.
  Read-only; health's own schedule runs it (2026-11-01; landed 2026-11-24).
- `quiet-account` (2026-11-04): a Mac account no one uses at the desktop stops indexing — media and photo analysis and
  Spotlight's per-user indexer disabled in its GUI domain, its desktop session logged out (`sudo sh quiet-account USER`),
  never the account holding the screen unless `--console` says so.
- `account vscode LABEL` copies the default profile's `python.analysis.*` settings into the login's profile at
  each run, beside `CLAUDE_CONFIG_DIR`: a profile with its own settings inherits none, so Pylance's light mode
  set in the default never reached a login's windows, and one ran full Pylance at 4.3 GB. A default
  `settings.json` with comments carries nothing and says so.
- A Claude login's lock yields to a newer reading of its own: `account`'s exhaustion record is outdated (`outdates`,
  shared with Antigravity's) by a cached probe of the record's own seat, begun after the record (`from`, which a Claude
  probe now caches) and not sampled in the future, that reads the window under 100 % and not locked; a spent,
  unreadable, older or unstamped reading leaves it standing, and the record stays in the log. A live `pick` or ship
  reads a cooled Claude row once more (`cooled`, one try per `CACHE_S`, stamped in `usage-probe.tried`, never a row
  marked logged out), a new lock after an outdated one of the same reset is recorded again, and `account reread` reads
  every cooled row here, which `hosts sample --refresh` (the queue sweep's sampler) starts at most hourly on every host
  (`account-reread.out`): a week Anthropic refreshes early puts the login back in the walk within the hour
  (claude-lock-reread, 2026-11-24).
- `orca-claude`, the Claude command Orca starts (orca-logins S6, docs/orca-logins-2026-11-19.md): a session Orca
  starts, a chat's start or resume (`ORCA_STRUCTURED_SESSION`) or a terminal agent's, runs on its worktree's pin, else
  `account pick --repo <cwd> --cached`; `CLAUDE_CONFIG_DIR` set (cleared for the default dir), Orca's selection
  variables, every token and another session's identity cleared, claude-host where `rc-hosts --launcher claude` says
  so. Orca's own calls pass through untouched, as S1 logged them (the rate-limit probe in `rate-limit-pty-cwd`, `-p`
  outside a chat, `--version`, a subcommand), so Orca's usage meter keeps reading its own selection. A refusal, or an
  `account` that cannot answer, exits 3 and starts nothing; no registry starts as Orca would. One JSON receipt per call
  (`ORCA_CLAUDE_LOG`): session id, pid, the dir set, the entrypoint as Orca set it, Claude Code's own flag names (any
  other dash-word as `?`: a one-word prompt `-refactor` is none); never a value of argv or a token.
  The pick runs without the tokens Orca hands on, so its walk's `claude auth status` never reads one.
  Suite: `tests/orca-claude.sh`. Nothing writes an Orca setting: the Command is the owner's (orca-logins S7).
- `account limits --json` rows carry `probe`, the last per-login probe's verdict (orca-launcher S6), apart
  from `eligible` so `--account L` still lets the next probe run; helm's skipper fallback skips such a row.

- `account` reads each Claude login's end date (`claude auth status`'s `loginExpiresAt`, Claude Code 2.1.318+), keeps it
  per home in `login-ends.json` (read at most once per 6 h, never under `--cached` nor over ssh on a Mac), and shows it in
  `check`, `doctor`, `limits --json` (`login_ends`, `login_ends_read`, `login_ends_why`, `login_end_off`) and the new `account expiring
  [--days N] [--cached] [--json]`. `pick` and a pinned ship refuse a row whose login ends within `login_min_left`
  (budgets.json, hours, 6 by default), right after the login guard: no at-once road or overdraw lifts it, a pinned
  ship moves; an end not known refuses nothing (docs/orca-logins-2026-11-19.md S2). A `login_min_left` that does not read
  (budgets.json's or a registry row's) is 720 h, the narrowest, named in the refusal; `account expiring --label L` reads
  one row alone. The read drops the caller's tokens, keys, federation pair, profile, socket and providers; an answer for
  a token or key whatever its road is no answer, so a known end still refuses, while the home's own apiKeyHelper or
  provider, or a Claude Code that names no date, leaves it unknown. ops' per-login refresh waits 100 s, not 70, for
  `account limits LABEL`, which reads the end date too.
- The check runs its suites side by side, `LIGHTHOUSE_CHECK_JOBS` at once (unset: 6), longest first, each log
  printed whole in name order: one after another they were 893 s on a Linux runner, `account` 381 of it
  (ci-parallel, 2026-11-22). `LIGHTHOUSE_CHECK_JOBS=1` runs them one at a time.
- `drive-limits`: every confidential scope's repo's folder in the data share on Drive is set to Limit access (the
  drive's Managers alone), read back and recorded per macOS user; a missing folder is made only by the repo's first
  `publish --data` (`apply --repo KEY --create`), as a limited folder's name stays visible to every member; its login is gcloud's own (`gcloud auth
  login --enable-gdrive-access`, the Drive scope read back), or one `login --client FILE` keeps in the Keychain; `check --live` reads them again. A confidential glob takes the folders on disk too, at every depth, by
  the core's rule over each folder's key (never its whole path), a folder that does not read skipped alone. `publish --data` refuses a confidential
  repo's file for the NAS, makes and limits its Drive folder on its first copy, and holds the copy while it cannot or while
  the Drive mount does not show the folder (it never makes that folder itself); it judges a path by the scopes' own rule
  and refuses a confidential repo named in another case; a registry that does not read refuses the whole `--data` call.
- Share health's primary-checkout pass with every host's ten-minute queue sweep: clean main only, stale git lock repair, confidential-scope exclusions, and logbook alarms after two hours with recovery closes.

- `hosts sample` puts `protocol` in each host's row: the fleet queue protocol this host's dispatch-queue speaks, read from
  the same `features` call (queue-no-eat S1), and none from an older dispatch-queue; the hosts ref's put refuses one that
  is no whole number.
- override-intent S1: health's daily pass reads every open repo's refs for an owner override no start site named (the core's `override_read`, `HEALTH_OVERRIDES`), and `health --check` names this host when it lacks `helm/logbook-repo`, `helm/mention` or a token; the daily pass posts that like a failing check where an override can matter (a confidential scope in this host's registry, or an override the read could not file), and only logs it elsewhere.
- beacon's topic commands: `sink.commands` binds `/<name>` in a conversation's Telegram topic to a
  URL, `/invite` the first. Only a sender on the command's `allow` list (Telegram user ids) is heeded; `/close` takes
  no list, as before. The Worker posts `{name, email, conversation}` with the bearer token the command's `secret` names,
  relays `say` and the returned link to the visitor by the open door alone (never the issue; queued only for a panel
  that polled in the last minute and is not closed: an owner's reply after `/close` goes by mail too), comments "<name> sent" on the issue without the link, and posts `confirm`; any failure is one line in the topic.
  The Conversation row keeps the visitor's name (a column added in place on a live object). `beacon` refuses a malformed
  `sink.commands` and uploads each command's secret from the secrets file.
- reef no longer cuts a host's run cap for a load its runs do not make (a 10-core Mac's sat at 1 for 20 h, 2026-11-19/20,
  under a load of 1.4-3.9 per core its one run likely did not make). `hosts` splits each sample's CPU by process tree (`load_by`:
  this login's runs and checks, CI's runners, other logins, this login's other work, the system; each process's CPU
  with its reaped children's, over a second) and keeps the runs' part
  as each history point's fifth number; reef's load rules read the runs' own share where 3 points of the window carry it:
  over load-max by another's load it holds, naming the source, and under it the runs' share decides growth. Memory and
  swapping are judged whole; an older sampler's points judge the whole load, as before.
- `account pin WORKTREE LABEL | --release`, `account pin [WORKTREE]`: a worktree's login, per Mac (`account-pins.json`
  in the default dir, keyed by real path), gone with its worktree. `account pick --repo PATH --pinned` answers PATH's pin
  first (PATH, else its git top level; never an outer folder's), refused (exit 3) only where no start may run on the row
  (not Claude, parked, not here, the login guard, its login's end, logged out, a probe start with no first turn, off by tenancy, a scope or a confinement, paid extra usage
  on, a week past its lend bar for a repo not its own, a ceiling nothing passes: `week_hard_max`, a set window hard max,
  a login's own live `week-max` line, the lift's own ceiling, the primary's week bar where pace does not lift it, a
  ceiling rule that does not read), never moved by a soft line the lift passes or an unread limit. A folder inside a
  worktree pins the worktree; a pin holds while the worktree is the one it was written for (a renamed branch keeps it;
  a git worktree whose token cannot be written refuses the pin),
  a pins file that does not read refuses rather than reads as none, and `--pinned` takes none of the walk's other flags.
  `account pin WORKTREE` with no pin exits 0 (`{}` under --json); a refused write exits 3, never 1, a crash's.
  A pin past the soft week bar the lift passes carries `overdraw` in its answer, which `orca-claude` hands to
  `account overdraw-log` as the session starts, as the walk's overdraw is logged.
  A git that cannot answer keeps a pin, and the list leaves out a pin whose worktree was made again at its path.
- `hosts` gives every laptop in `regatta/laptops` the `laptop` role, not only this Mac's (docs/two-laptops-2026-11-19.md).
- vendor-hooks gates what it writes (vendor-hooks-gated): `apply` ends by reading keel's `sheep check` and runs
  `sheep gate` as the same user where a Codex or agy hooks file reads never hooked, keeping the node clone unit's
  refusals (no sessionpipe, no core with sheep or a marketplace one, a registry that does not read, a scope node); a
  builder user is gated as any host (D1 of docs/vendor-hooks-gated-2026-11-07.md, built B: wharf-runs' pre-flights
  trust regatta's entry plus exactly sheep's gated ones, and builder-host's make runs the same gate).
  A failed gate that leaves an entry ungated takes sessionpipe's entries out. New `vendor-hooks sessions`, the
  read-only verdict (exit 3 on a dark file, 2 where it could not tell), which `bin/health` posts once a week
  (`HEALTH_SESSIONS`), keeping its posted state on a could-not-tell.

- The fence judges a Codex or Antigravity call by where its session started (vendor_hook's new `regatta_start`:
  the cwd Codex runs the hook in, as its event `cwd` is the call's workdir since codex-cli 0.166; each of Antigravity's local workspace paths, any one in a scope counting, else an unattended
  run's worktree), never by the `workdir` its model names per call. A vendor session started in a confidential scope
  keeps it after a `workdir` out; one started outside meets the scope's Bash rule for a `workdir` in it (before,
  that workdir made it inside). A vendor call with no recorded start is inside no scope.
- The fence lets a session that started in a confidential scope keep it after a `cd` out: a Claude Code call is
  also inside when its `CLAUDE_PROJECT_DIR` (Claude Code's own record of the start) is inside and its payload's
  `transcript_path` lies in one of the scope's own session folders (a login's `projects/<slug>/`), besides the cwd-and-`CLAUDE_PROJECT_DIR` rule (a vendor CLI's call: next entry). Not when
  `CLAUDE_CODE_PROJECT_DIR_NAME` is set (a command line naming the session folder). EnterWorktree into a scope's
  repo from outside, by path or by a name from a cwd in it, is refused like a read; hooks.json adds it to the matcher.
- `mac-setup --claude-plugins FILE`: Claude Code's marketplaces and plugins from a list (`marketplace NAME SOURCE`,
  `plugin NAME@MARKETPLACE`), each added and installed once into the default config dir's plugins folder every login
  dir links; enabling them per login stays the settings declaration's (`claude-settings`, `enabledPlugins`).
- `mac-setup`: bring a fresh Mac's user account to the point where the owner's installer runs (the command-line
  tools, Homebrew and a Brewfile, Claude Code, a new ssh key per identity, gh as git's credential helper, the first
  checkouts), each step `ok/made/owed/FAIL`, `--check` read only; `mac-setup authorize` vouches for the new Mac's keys
  from the old one (each identity `ssh -G` resolves, appended once by type and blob), a dry run until `--apply`.
  Suite: `tests/mac_setup.sh` (its setup cases need macOS; the argument and authorize cases run anywhere).

- `account`'s `worktree_hook` accepts `hooks/worktree_allow.py` wired on `PermissionRequest` without a tool matcher as
  well as with `EnterWorktree|ExitWorktree`, matching `wharf`'s `install.sh --hooks` (`unattended-ask-deny`).

- `reef`'s cold rule reads run demand from the queue too: the run cap grows one while the busy run slots plus the
  queued entries this host could claim now (wharf-runs' `dispatch-queue claimable`) reach the cap, so a host that
  shrank in a hot spell takes its room back while work waits for it, not only once every slot is taken. An idle host
  with nothing claimable holds, a queue that does not read counts no demand, the queue is read only when that step is
  judged, and the note and `plan --json` (`queued`) say what waits (`1 of 3 run slots busy, 2 more queued for here: run cap 3 → 4`). The busy count needed
  no change: the sampler already reads `dispatch --slots`, which counts the live runs, `vendor_slots()`,
  `peer_slots()` and the queue's reservations (probed on one Mac, 2026-11-17: `dispatch --slots` 4 4, the sample's
  slots busy 4 cap 4 reserved 0, no vendor or peer run then).

- `ops overflow`: the desk's minute job (install.sh `--schedule`, `<label>.overflow`) runs wharf's
  `ci-provider --overflow tick` over ops.json's `pick_repos` with the desk token for the runner list
  (runner-overflow); `--dry-run` prints each repo's plan anywhere. A tick's exit 4 (a registration GitHub
  dropped) files one logbook issue per repo, closed by the next clean tick.
- `reef` on a cold host whose check slots have room now goes on to judge the run cap instead of returning "no need to
  grow" at check slots: the run cap grows one while every run slot is busy, check slots still grow first when checks
  fill every slot, and the plan's note names the limit it judged last (`room, and 0 of 1 check slots busy; 1 of 1 run
  slots busy: run cap 1 → 2`).

- `hosts`' queue view counts `local_only`, the queued entries only one host may claim because their scope has no shared
  queue there (scope-queue), naming none of them; a run claimed from a scope's shared store (`scope=…`) counts as
  confined, as a node-local one does.
- `account logged-out --label LABEL --probe --json` recovers only that Claude login, so an unrelated slow
  authentication probe cannot consume dispatch's recovery budget. Listing can be scoped by label too;
  unknown or empty labels are refused. Recovery remains auth-only, with no usage probe.

- `reef` passes `--why` on every `regatta limit set` (apply and seed). `limit set` has refused a change without one
  since 2026-11-04, so every write reef tried since then failed and no host's check slots or run cap moved by load.
- `hosts sample` marks a row `builder: true` by `dispatch-rc`'s `builder_state` rule (`wharf-runs/builder-source`
  present, or `wharf-runs/only` with `wharf-runs/launchd-domain` `user` or unreadable) rather than `wharf-runs/host`,
  which `node-up` writes on a yard node's main user too.

- `account limits --repo … --json` reports routing permission separately as `fence`, so a builder can keep
  the owner's tenancy/confinement decision while judging its own sign-in's quota; an Antigravity row grants
  only as this host's one agy row (`antigravity_home_refusal`, the home half of `antigravity_refusal`). Quota probes close their
  output pipes after reaping the process, including repeated probes in the builder's launcher.

- `reef`'s writes carry no session id, so a reef move made from a sweep typed in a session no longer holds later
  reef moves for 24 h under limit's guard; reef's docs say what that guard holds (TODO.md [reef-limit-guard]).
- `hosts` keeps retired hosts out of its active rows, including a local sample, and reports their
  retirement separately with who declared it and why. The queue's `retire` and `unretire` verbs
  govern it, so a returning sampler cannot silently restore a retired host.
  An unreadable retirement register or missing hosts-get response also suppresses the local active
  sample, preserving unknown retirement status as null instead of treating it as an empty register.
  A host without wharf-runs (no queue, so no register) still shows its own row.

- A tenants or logins timeout with no local copy keeps its transient cause in pick's refusal, so dispatch
  can retain the fleet entry for a later try; `refresh` says no copy holds.
- The parity table holds the unattended check-line suite rule (checkpoint's, ci-line-every-repo) for Codex and
  Antigravity as for Claude.
- `account` bounds Drive-linked config opens and reads to 20 seconds, names a timeout once on stderr,
  and uses the existing local copy or refusal rules. A command never retries a timed-out link.
- An Antigravity row's exhaustion record no longer locks it past a newer agy reading of no other login that reads the
  window open (`agy_outdates`), and a live `pick` or ship reads a cooled Antigravity row by agy first, at most one try
  per `CACHE_S` (`cooled`, stamped in `usage-probe.tried`), which they
  never did, so the record could never be outdated: one answer that read a weekly bucket spent held an Antigravity row "cooling
  down until Sat 23:27" while its Antigravity was fine (agy-stale-cooldown, 2026-11-10). A newer answer that is spent,
  lacks the window's figure, names another login, is stamped in the future, or comes from a probe begun before the record (`from`) leaves
  the record standing.
- `account setup` links every existing secondary dir it carries as `add` does (`link_dir`), not only a missing one:
  a missing `rules` is linked, and a real `skills/` holding only `synced/` has its buckets moved into the shared
  `skills/synced/` (a name there kept), is renamed `skills.pre-link-<date>` and linked; a folder holding more keeps
  `⚠ left` (account-setup-links: a login's first run made that folder, and its unattended `/finish` was unknown). Its
  CLAUDE.md is pointed and an employer dir's `claudeMdExcludes` written there too, as add does; a `⚠` from that step,
  or a link that could not be made (`⚠ fail`), makes setup owed (exit 1), and add returns 1 on a failed link where it
  raised before. A skills/ folder the shared one is by another path is never linked to itself.
- `account setup` (and `setup --host`, which runs it on the peer) ends by linking every registered repo's
  auto-memory in every login dir here, through atlas's `knowledge-home adopt --all`; a repo it must refuse (a hand
  merge owed) makes setup exit 1, and atlas absent is a note (memory-links, embark 2026-11-09 D3). A confidential
  repo's lines are said only as a count (`--hold-confidential`): setup's output reaches whatever session runs it.
- `hosts` shows a `relayed` queue entry (ask-resume-road S1) labelled by its state, with `ran_on` and `relayed_at`,
  and counts it apart (`relayed`), never as a held or waiting step.
- `hosts` passes a typed pin's `pin_why` to the board, scrubbed of paths and addresses; a finish's (autofinish-run's
  ladder text, which quotes the landing's hold) and any other pin's never (pin-why).
- `account pick --for finish` (a landing's pick, with the launcher's receipt or not) skips a Claude login whose home
  lacks the /finish skill (wharf-runs' `has_finish`: `skills/finish/SKILL.md`, or wharf installed as its plugin),
  unprobed and before the primary's at-once road, a tenant's unread one and the overdraw pass, and a ship pinned to
  it moves: a landing there read "Unknown command: /finish" and ended never-started (yard nodes' logins made after
  boot, 2026-11-07..09). A build's pick never asks.
- `bin/health` watches the Monday Evolve barrier on the host that runs the Monday job (Evolve S6;
  `wharf-runs/clock-jobs`, `aurora/host`, or the single-host `dev.regatta.sextant` plist): past Monday's 02:00 deadline, a missing,
  unreadable or stale-cycle `evolve-barrier-latest.json` runs `deadman ping <yard> --fail --why "no evolve barrier this
  week"` so the Worker opens the alarm issue with the owner's mention (`.studio-brake` and `HEALTH_BARRIER=off` skip it,
  and a missing `deadman` logs one clean line). It is armed
  only once a barrier record has existed on the host (nothing writes one before S7), and the single-host fallback reads
  the label sextant's install.sh writes (`SEXTANT_LABEL`, default `dev.regatta.sextant`).
- `secrets_guard._trees` strips inherited `GIT_*` variables when listing a repo's worktrees, keeping stdlib
  `scope_paths()` parity with the core.
- vendor_hook decides two things of its own for an unattended Antigravity run (vendor-road-fixes):
  a tool allowlist (AG_TOOLS, plus agy's `command_status`, `wait` and `wait_5_seconds`, which touch no
  path; `read_url_content`, `run_command` with `BypassSandbox` and every other tool denied), and a deny
  of a file-tool write into a `.git` folder for Codex and agy alike. builder-host's sweep now re-applies
  the entry for agy too, so the note below on "no re-apply in its sweep" holds only for a host made before.

- Guard credential files in both the native Gemini home and `GEMINI_CLI_HOME`, including arbitrary override folders on Linux.

- Keep Linux agy's hooks, rules pointer and account routing on its native `.gemini` under HOME even when `GEMINI_CLI_HOME` names another folder; preserve the macOS override.

- The login guard (2026-11-06): `account` never picks a Claude row whose home is not signed in (`.claude.json` holds no
  `oauthAccount`, or neither `.credentials.json` nor, on a Mac, the keychain holds a login) or is signed in as another
  account than the logins file's entry for the row (its `email`, or an `account_uuid`). The refusal leads judge's
  reasons on every road: pick and `--cached`, a pinned ship (it moves), the overdraw pass, the primary's at-once road;
  `limits` (a `login_off` field), `check` and `doctor` say it. With neither the logins file nor its local copy, the
  primary is refused (its login cannot be checked) and the other rows are judged as before.
  A logins file or copy that is there but does not read refuses every row; where an entry writes `account_uuid`, it
  alone decides. dispatch reads the guard's refusals as host-local on an unpinned walk of a fleet entry, which is
  queued again; a pinned entry, a host-local store's or a named login fails plainly (wharf-runs' CHANGELOG).
  Where a row takes a shared login from a row the guard refuses, the duplicates marked before it name the row that
  took it (`same_as`), never the refused one.
- Design handoffs stay in the repo that owns the work; routing no longer asks for a sibling with a `physical:` contract field.

- vendor_hook answers Antigravity with nothing on an allow, and its trailer
  rewrite as `overwrite` beside `"decision": "allow"`: agy 1.5.2 denies a call
  on `{}` and on an `overwrite` with no decision (probed on a Linux node), so
  an Argon build whose only hook was regatta's would have every tool denied at
  its first turn, and agy's simple commits were refused on the laptop. The
  entry's launcher text is unchanged (its gone-adapter `{}` stays, a deny on
  agy): a change there rewrites every Codex and agy entry, and agy's builder
  compares its entry exactly with no re-apply in its sweep (TODO.md
  [agy-ff-reapply]).

- agy-pick-orca (2026-11-06): for an Antigravity row (`"provider": "antigravity"`), `account`'s `limits()` (live and
  `--cached`) reads Orca's `antigravity` card on this host (`session.usedPercent`, `weekly.usedPercent`, resets, and
  `updatedAt` as the reading's sample time, settled as percent used against Orca 1.4.245's `1 - remaining_fraction`),
  and `judge()` applies the row's week ceiling, window rules (`pace()` at sample time) and lock check as for a Codex
  row, so `account pick --provider antigravity` answers the row and wharf-runs' `harness run --harness agy` needs no
  stand-in. Reads only where the row's home exists and is `run_home("antigravity")` and at most one Antigravity row is
  enabled there (Orca's card names no account: two enabled rows refuse); a card over 1 h old (`ORCA_MAX_AGE_S`, matching
  `orca_wake`) or a headless Orca fails closed as unknown, and a live pick never runs such a row through the tenant's or
  the primary's unknown-limits fallback (a `--cached` pick, the vendor fence's ownership read, still does). `account
  check` marks an Antigravity row with no fresh card ⚠. `dispatch --harness agy` still has no registry or Orca reading on a
  builder host, which the builder arm owns. Cases in `tests/account.sh` and wharf-runs' `tests/test_agy.sh`.
  On a fenced repo the fence's `--cached` check now refuses an Antigravity row whose fresh cached card is past its
  ceiling or window rules, while a stale or missing card still passes through the tenant fallback, and the council's
  Gemini arm has no live pick after it. A lock's skip line names the latest reset among the locked windows, a Codex row's too.

- Antigravity rows (`"provider": "antigravity"`, home `$GEMINI_CLI_HOME`, else `~/.gemini`) are probed read-only through `agy -p /quota --output-format json` (`probe_agy`, `parse_agy`: `five_hour`, `seven_day` and their resets from the Gemini quota group when named, stamped with `agy_email(home)` and cached in `<home>/usage-probe.json`, a missing window treated as no window, a window bucket without its `remaining_fraction` (agy's `omitempty` at 0.0) read as spent, a 6-24 h bucket no 5-hour figure though a spent one locks the row, and `limits unknown` when nothing reads; signed-out `Authentication required` cut short without waiting on OAuth), falling back to Orca's `antigravity` card (`limits_antigravity`, `ORCA_SEEN`) when `agy` is absent or gave no reading (with a newer `ORCA_SEEN` entry superseding an older probe cache and failing closed when aged past `ORCA_MAX_AGE_S`), so `week_max`, `window_max`, pace, cooldown, margin, `lend_max` and `--overdraw` judge them like Claude and Codex rows, `limits --all` includes them (`--hide` honours provider names and `AGENT:FAMILY` bucket filters on Orca fallback, `--orca` wakes a stale unfocused Orca and skips a duplicate card only when an enabled row here covers the host, and parked rows yield when another row is enabled at `run_home`), and `pick --json` emits `email` from `logins.json` (refreshing `.logins.json.last` under `claude-host`, reading the local copy outside it, and failing closed on Antigravity rows when `logins.json` is unreadable or lacks a copy) while rejecting cached or live readings whose signed-in `agy` email disagrees with `row_email` (including under `pick --ship` and `limits`). wharf-runs' builder road (`run-vendor` / `agybuild.py` / `dispatch-rc`) enforces the same ceilings directly or via the owner's `slot-share` publication. A routing login's `confined` (`account tenant set --confine LABEL=KEY,…`) may name open repos (keys no tenant holds, such as `regatta`) beside its own tenant's repos, giving `owns: true` on those repos while still refusing any repo another tenant holds (in `tenant set` both ways, in `doctor`, and at runtime via `denied()`), the tenant's other repos (keeping the vault closed), and unlisted open repos. A confine entry with a `.` or `..` segment is refused and reads as nothing, and a glob in a confine never covers the vault (`tenant set` refuses one that matches it); an Antigravity row whose registry e-mail or logins entry is there but does not read is refused, as the login guard refuses a Claude row's.
- `ci-lanes.json`: a self-hosted lane's `share_runs_on` (README, Private values), read by wharf's ci-provider pick (mac-share-lane, 2026-11-06).
- Account limit pairs (account-limit-pairs, 2026-11-07): every account limit now has one shape — a `soft_max` (a lift
  may pass it: pace on either window, and `--overdraw` on the week) and a `hard_max` (nothing passes it) — across both
  windows: `week_soft_max` and `week_hard_max`, `week_finish_hard_max`, `week_lend_hard_max` (hard: neither pace nor
  `--overdraw` lifts a lent row past it), and `window_soft_max` (lowered by exhaustion margin) and `window_hard_max`
  (default 90, on a row the pair reaches: one with a new window key, budgets.json's `*` included; old keys keep their reading). Week pace lifts a row past `week_soft_max` while its week spend is under the week's elapsed share at the
  reading's own sample time and under `week_hard_max`; `--overdraw` lifts `week_soft_max` up to `week_hard_max` (100 when
  none is set), and `reserve` raises `week_soft_max` on `day` or `last_hours`. `budgets.json` takes `"*"` for global
  defaults (`budgets.json` row > `budgets.json` `*` > registry row > default). `modules/lighthouse/limits` declares
  `lighthouse/week-soft-max`, `lighthouse/week-hard-max`, `lighthouse/week-finish-hard-max`, `lighthouse/window-soft-max`
  and `lighthouse/window-hard-max` (`account limit-read`); old JSON keys (`week_max`, `window_max`, `free_below`,
  `pace_headroom`, `lend_max`, `reserve.week_max`) and old live keys (`week-max` own hard / `*:` soft, `week-max-finish`,
  `overdraw-max`) keep reading as aliases, with a single stderr warning when both old and new are set on the same row.
  A registry ceiling rule present but no number (`week_soft_max`, `week_max`, `week_hard_max`, `window_soft_max`,
  `window_max`, `window_hard_max`) refuses the row, naming the key, rather than read as its default.
- The vault fence (2026-11-06): `vendor-hooks`' rules pointer no longer names a file in atlas's vault or the
  bulletin, and says to stay out of the vault (reading the `atlas/vault` config key only, so an environment
  override never changes a host's pointer or makes `check` stale); `secrets_guard`'s `vault_wall` denies a Codex
  or Antigravity call that reads, writes or walks the vault, or runs atlas's bulletin, unless the session's own
  workspace is there; the paths are judged by `secrets_guard`'s fence engine (a `cd`, a glob, `$HOME`, a walk; a
  commit message is text), and the bulletin by a closed list of reader and inspection verbs (a reader, a diff, a
  copy, a checksum, a linter, a find whose `-exec` runs only those, across `\;`, `';'` and `\( … \)`), so any other
  verb naming it counts as a run, with a refusal of its own. A host's pointers change at `install.sh --vendor`. A
  builder session had read the vault's layer files at its start, as the pointer told it to. `parity.sh`: five
  cases whose JSON bash 3.2 brace-expanded inside `"$(…)"` printed `ok` without being judged; their payloads now
  sit in a variable, and all five pass.
  The wall guards both the `atlas/vault` key's folder (or, with no key and no overlay, atlas's default) and an
  environment override's, each exempted only by a workspace inside it, so an override in a CLI's environment never
  opens the configured vault. A command holding a quoted or escaped operator or paren word (`\;`, `';'`, `'('`) is
  judged on its joined words too, but for a harmless reader, find, test or a git that only reads (any other git is joined: a `!` alias hands its words to sh; so is a quoted redirect), as eval, ssh, parallel and watch parse them again (the new quoting would otherwise hide what
  follows it), and a GNU `find` with no path is judged as `find .` by every wall.
- `lighthouse/overdraw-max` (`<login>:<pct>`, `*:<pct>`, set live via `regatta limit`) caps the week bar `account`'s `lift()` judges a lifted row at in place of 100, naming `to the overdraw ceiling N%` (absent or invalid, 100, a login's bad own line leaving `*:` to serve it, an unreadable file said on stderr; finishes keep `lighthouse/week-max-finish` and own `week-max` or finish-ceiling rows stay unlifted).
- The lend bar (2026-11-05): `rules.lend_max`, in the registry or budgets.json, is a week ceiling for every repo
  that is not the login's own (its scope's or its tenant's); its own work keeps `week_max`. Past it, `pick` and
  `limits --repo` refuse another's repo in judge's week wording, and a ship pinned there moves to another login;
  `limits --repo` says `lends`, which dispatch's --next reads; a `lend_max` that is present but no number from 0 to
  100 lends nothing. `pick --overdraw` lifts a lent row last, after every other row past its own week ceiling, so
  the tenant's own room is spent last. First use: a tenant's login at 50% for anything but its tenant's repos.
- Finish ceilings keep the normal week ceiling when the live layer is inaccessible, including on
  Python 3.14 where path predicates suppress permission errors; a readable base never widens that failed read.

- `tests/account_finish.py` proves the finish week ceiling (`week-finish-hard-max`, alias `week-max-finish`)
  for a Claude, Codex and Antigravity row through the real account CLI, and the README says how to set it.

- `hosts --json` carries the queue's start floor hold and its judging host, and the landing floor's
  `finish_hold`, through the board's filtered view.

- `lighthouse/week-max-finish` gives launcher-proven finish picks a higher weekly ceiling, per login
  or `*:`, without admitting builds. `account pick --for finish` alone grants nothing: the launcher
  supplies a consumed pipe receipt. Invalid or unreadable values keep the normal ceiling; valid
  values never exceed 100 and only raise it. Verdicts name `finish ceiling`. A `*:` line reads as `week-max`'s, over a
  row that sets no ceiling of its own; a line that is no ceiling turns `*:` off; the overdraw never lifts a row this
  ceiling judged, so a line holds on the launchers' `--overdraw` road. Cases in `tests/account.sh`, a Codex login's
  among them.

- The Engine room's S4 (docs/engine-room-2026-11-02.md): `hosts sample`'s row carries `checks` (this login's wharf-runs
  check slots: busy, cap, waiting) and `features` (`dispatch-queue features`), and its `records.stale` counts what
  `dispatch-rc settle --stale` would end, so one Settle clears it. `hosts --json`'s queue entries, finish entries
  among them, carry `pin_kind`
  (`typed`, `login`, empty for none or held; an unknown kind null), `pinned_why` in fixed words (never the reason's
  text: no commit, path or branch) `by`, the waiting session's first 8, and `pin_login` (its run names a login, so repin never moves it; never the
  label). `ops`' check count skips a pid of 0 and check's ticket being written, as `hosts` does. Cases in `tests/hosts.sh`.

- `hosts sample`: a named node's row carries its scope as the core's `scope_marker` (`scope`, never the name;
  `confidential:unread` where `wharf-runs/node/scope` does not read, through the core's node reader, so a link whose target moved is unread), so hail's message discovery skips a confidential
  scope's node whatever it is named (node-hail); a named node rendered before that key takes the core's own verdict
  from its `wharf-runs/node/clones` (`nodes_here`). A builder user's row (`wharf-runs/host` set) carries `builder: true`.
- reef grows a host back once its median and newest load are under 0.6× load-max, with at most one sample at or over
  that and none over load-max (2026-11-04; it was every sample under half). A hold now names what kept it from cold:
  the laptop, at its floor all day, is held by memory (free never over 2× headroom's avail), not by load.
- overdraw (2026-11-04): `account pick --overdraw [--job TEXT]` — with no login under its week bar, the first in
  the walk refused by that bar alone runs the job while its week is under 100% (its callers ask for a build of priority
  high or force and for every finish); every earlier refusal and the
  5-hour rules still judge, a row with `rules.overdraw: false` is never lifted, a primary only with
  `rules.overdraw: true`, a login's own live week-max line holds, and a primary of unknown limits waits for the
  pass. The pick only decides; `account overdraw-log` logs it once the job started: a line in the log dir's
  overdraw.jsonl and a note in the logbook (helm's `issue_note`: one issue per login and week, then comments).
  The core's Orca row loses its 100% last-day reserve.
- tenant-unknown-last (2026-11-04): `pick --repo` of a tenant's repo runs an unreadable own login (one not
  signed in yet) only once every row was tried, so it no longer shadows a later login of the tenant that is
  eligible; `pick --ship` moves a ship pinned to such a login there too.
- The budgets file's edges (budgets-edges, 2026-11-02, from #360 and #401): an owner's cap is a cap — inside a row's
  `reserve` window (`day` or `last_hours`) a budgeted `week_max` that tightens the row (below the registry's own
  `week_max`) and is lower than the reserve's reads in its place, named `<the window>, capped by budgets.json`
  (before, the reserve lifted a tightening budget). The session's pick, reversible: the brief's min() is taken for a
  tightening budget only, so a loosening one (the live file's two rows) keeps its reserve as before, and on a row the
  budget tightens, a login's own live line (`regatta limit`) takes the budget's place there as on any day (a tighter
  one caps the reserve, a looser one leaves it); a row no budget tightens judges as before, a live line included. A label no row has is said on stderr outside
  `--json` (not for one the logins file lists for another host only) and by `doctor` (`budgets.json names <label>, which no login row
  has`: a fix, or info where the logins file lists that login for another host); no row changes. A removed source
  leaves no stale copy in force: past its gate, `refresh` removes `.budgets.json.last` where the key is gone, or its
  link's file is missing ("no such file", never another stat error) from a folder that is there; a drive away keeps
  the copy, and outside claude-host, where a key links into a drive, refresh still refuses. `doctor` names a copy with
  no source, and, outside claude-host, a copy that differs from its file and was refreshed within 30 min (an edit the
  tick has not copied yet: it copies only under claude-host). `budgets_candidate` runs once per pass
  (`budgets_link_text` folded into it); cases for `link_budgets`' FileExistsError race and the scratch link's OSError;
  comments cite #401 for "the build's round N". Not changed: a budgets link refresh made stays on the old vault's file
  after the tenants key is relinked (refresh never replaces a link; `doctor`'s info line offers the relink), and a
  file Drive deletes and recreates during a tick drops the copy until the next one. From the landing review: a
  later refresh that finds the source still removed and no copy left exits 0 (the tick's exit 1 stays a real
  outage's); doctor's dangling-link line outside the tenants target's folder is a fix where that folder is there
  (the vault moved); doctor's unmatched label listed for this host says to add its
  row; the not-copied-yet line offers no `refresh --force` (from a shell it opens the link outside claude-host);
  the live line is read in a reserve window only on a row a budget tightens, so a bad line's warning no longer
  names the registry's rule where the reserve judges; the core's G4 fixture names a label no row has. From the
  `/finish` review: a link whose file is gone while a budgets.json reads beside the tenants link's target (the vault
  moved) keeps its copy, so a tightening cap holds until a person relinks; refresh's line says so.
- `reef seed` (2026-11-04): a host with no `lighthouse/reef` line (nor `*:`) gets
  `mode=on,run=1-<cap>,check=1-<slots>` from its own limits; a new node's clone unit asks for it once as it joins the
  fleet, and its first sweep seeds (`reef apply --seed`). A hand set outside the bounds holds while its range stands.
- reef (2026-11-04): each host tunes its own check slots and run cap from its measured load, within the owner's
  `lighthouse/reef` bounds (a live limit); the sweep's `hosts sample --put --refresh` starts `reef apply` on a host
  with a line. Hosts at 2-6× their load limit while a new node idled was the cause (the owner, 2026-11-04).

- finish-as-task (2026-11-02): `hosts` keeps the fleet store alone, a finish being a fleet entry now; `local=_land`
  is gone with the Mac-local landing queue, and a run claimed from any `local=` store counts as confined.

- deny-drift (2026-11-03; the owner, 2026-11-02: "remove this denylist cruft and rely on confidential scopes only"):
  `account` reads no row's `"repos": {"deny": […]}` any more, in `pick`, `limits --repo`, `allowed`, `run` or
  `holds_denied`; tenancy (the vault's tenant included) and a scope's `login` route, and the walk's order says which
  login goes first. `doctor` names a row still carrying the key, and a `regatta/orca-deny` that names a repo, as a fix
  (`ignored since 2026-11-03`); the deny-list workspace roster (`denied_workspaces`) and the G3 line about deny entries
  tenancy derives are gone, `tenant_ties` covering a workspace that opens a git repo. `denied(…, routes=False)` and
  `holds_denied(…, deny_list=…)` keep their signatures for any caller. An Orca dir no row names is named so in a tenancy
  refusal; one signed in as a row's login keeps that row's label (the contact-book hook reads it). One wall a list
  may have been fails closed: a row whose ignored list names the vault, on a host where no tenant holds the vault,
  stays off it until one does, a shell moved into it included, and `doctor` (with or without a logins file) says to write the tenant first. account_guard's header says the same. A `regatta/orca-deny` naming the vault does not hold it: where no tenant does, doctor says so.

- An account's cooldown and margin count only its own exhaustion records (cooldown-account, 2026-11-02): the primary's
  week lock, in an Orca login's profile log, held that login a day past its own reset. A record whose `account` (or,
  where both carry one, `org`: a new record stamps it) is another seat's is ignored; one with no `account` (or a value
  that is no id), or a home whose login does not read, counts as before. Orca's profile setup mirrors the default
  config dir's top-level files into each profile at each selection (a copy, read live; a link is handled the same
  way), so a profile's `exhaustion.jsonl` may hold the primary's records, which are skipped; a write dedupes only
  against its own seat's records. The copy also drops the profile's own records until it records again (the doc's
  Left open). The same copy took `usage-probe.json`, so the profile's row read the
  primary's whole reading: a probe's cached reading is now stamped with the login it read (`account`, `org`), and
  `limits` reads one of another seat, or, on an Orca row, one with no stamp where the home's login reads, as no
  reading (an unstamped one elsewhere is the row's own, so the caches written before the stamp still read) — it probes
  again, or under `--cached` reads unknown, and a failed probe never falls back to it; `check` and `doctor` name such
  a cache (info).
  A write whose home's `.claude.json` reads no login (after one re-read) records nothing, and `account exhausted`
  exits 0 with a stderr line, so the status line does not retry at every render; a log that cannot be appended to
  records nothing and exits 1, so it tries again. A time written as a quoted number reads as that time. `check` and `doctor` name a log that is a
  link or holds another seat's records still in force (info; a fix for a link on a row whose login does not read).
- fork-read-token (2026-11-02): `ops pick` passes the desk's `GITHUB_TOKEN` to ci-provider as `WHARF_READ_TOKEN`,
  for the admin-only reads the machine login cannot make (the fork-PR setting, the runner list); the token needs
  `Administration: read` on the repo. A `WHARF_READ_TOKEN` the job inherited is dropped, never forwarded.
- `account refresh` links the budgets key itself (budgets-link, 2026-11-01): where `lighthouse/budgets.json` is
  neither a file nor a link, `tenants.json` is a link, and a `budgets.json` sits beside that link's target, it links
  the key there, past its own claude-host gate, so a new host or a rebuilt config dir reads the owner's budgets within
  the usage tick's 15 min with no hand-made link and no overlay line. It never replaces a file or a link; `doctor`
  names a key it would link (`budgets_candidate`), a sibling it refuses (itself a link, or one `drive_backed()` would
  judge otherwise than the tenants link), a budgets link that leads nowhere (an `rm` offered only where refresh would
  link it again, a fix only where the dead link pointed into that target's own folder) or no longer sits beside that
  target, a live link whose text reads as outside a drive while its file is in one (the hooks would open the drive
  outside claude-host; relinked by its real path), and stays quiet on a plain file. A deleted key is linked again: a plain `{}` keeps a host on the registry's
  rules.
- A live week ceiling (live-limits, 2026-11-01): `lighthouse/week-max`'s `<login>:<pct>` stands over that row's
  `rules.week_max` in `account`'s ceiling, `*:<pct>` only over a row that sets none (a reserve still first); `account week-max LOGIN` reads it, and
  `regatta limit` sets it.
- `account pick --room fable` (the principal tier's S6, docs/principal-tier-2026-10-26.md): only a Claude row
  whose reading carries a weekly window scoped to Fable, that week under the row's week ceiling; a row whose
  plan lacks Fable (the Pro fallback) is skipped, and one whose Fable is unknown too, the primary included (no
  "rather than nothing" for a head that may not run). Exit 3 when none has room. An unknown room, or `--room`
  with a Codex provider or kind, refuses with exit 3 before any probe, never the plain walk an unknown `--kind`
  falls back to (an unknown room before the registry is read). A ship pinned to a row whose plan lacks Fable, or whose
  Fable room is unknown, moves; one whose Fable week is full waits. A plan without Fable leads a row's skip.
- `account limits --hide AGENT:FAMILY` drops one bucket family of an Orca agent's card from that call's answer, its 5h
  and week taken again from the buckets left (`hide_families`); each Orca bucket carries its `family` and `win` in the
  cards' words (`bucket_words`: Gemini 5h, Claude/GPT week). The widget passes it; the desk never does (2026-11-01).
- A confined routing login is named in its tenant's `"confined": {label: [key or glob]}`, never in `logins`
  (agy-confine-fail-closed, 2026-11-01). The tenants file is one file in the shared drive and every Mac reads it at
  its own lighthouse: an account older than the confine read `logins` alone, so a label there owned the whole
  tenant, the vault included, on that Mac (the account before the first confine answered `owns: true` in the
  vault's repo; a case runs it from the history). Out of `logins`, an older account takes the row for no tenant's
  and refuses it the tenant's repos. `tenant set --confine LABEL=KEY,…` writes `confined` and refuses a label
  `--logins` also names; a set without the flag keeps and re-judges the confine (one that drops a covered repo is
  refused); a bare `--confine` drops it. The first form, `"confine"` beside `logins`, now confines each label it
  names to nothing until a set rewrites it, and no writer widens it: a set without the flag carries it over as
  `confined` once the label leaves `--logins` and refuses while it is still there, an explicit or bare `--confine`
  refuses the same, a label none of `logins` is never made a member, and `tenant drop`'s vault restore line moves
  it into `--confine` and leaves out the routing logins of an entry that does not read. A `confined` that is no object, or names a label no codex or antigravity row has (a typo, a seat),
  confines every routing login in the entry's `logins` to nothing. Doctor names each of these, a label in both
  keys and a Claude row in `confined`, and says where a label two tenants hold sits in each. vendor-hooks gives a
  confined login's home its tenant's layer, as one in `logins`, and reads a string `logins` as one label. `account add` on an Antigravity row says agy keeps
  its login itself, never Codex's sign-in line.
- `account`: a Claude reading whose `limits[]` names `weekly_all` and only weekly kinds has no 5-hour window and is
  judged on its week, as Codex prolite is (the primary's, 2026-11-01: get_usage's `five_hour` null and the inference
  headers' week alone, read as "limits unknown" and refused by `pick --ship`); `limits --json` says so per row,
  `no_five_hour`, and the text says "5h unknown" for a lost figure. `pick --ship` takes a primary whose reading lost its
  figures, as `pick` does. `limits --hide LABELS` leaves rows out, a hidden registry login unprobed (the widget's
  `plumb/widget-hide`).
- `bin/hosts` (the Engine room's S2, docs/fleet-page-2026-11-01.md): `hosts sample [--put]` builds this host's row from the
  run record files (never `dispatch-rc status`), headroom, the slots and the cached logins, fenced by the core's
  registry_unreadable() and scope_resolver (every scope walked; a confidential run a count), and `--put` hands it to
  `dispatch-queue hosts put` (`--refresh`, the sweep's: whatever the row says); `hosts --json` merges the ref's rows, the fleet queue and `local=_land`, the logins by label
  and the peer records. `tests/hosts.sh`.
- `ops sample`'s `weeks` carry each reading's `sampled` time, `here`, and Orca's agents (Antigravity, Cursor) as `report`
  rows; after the row the desk's job reads again, one `account limits LABEL` each, every login set up here whose reading
  is over 30 minutes old, at most once a half hour (account's probe: no model call, no new login), and says which
  came back fresh; `week_cap` leaves out report rows and readings over 6 hours old; `ops status` gives each reading's
  age (2026-11-01: the desk read whatever its host's last pick left).
- `lighthouse/ci-lanes.json`: a CircleCI lane takes `projects`, the project of its org per repo, which wharf's pick
  moves the Linux share to (ci-two-orgs, 2026-11-01).
- A tenant's logins may name an Antigravity row (agy-tenant, 2026-10-31: the owner's word to put another person's
  agy login, its telemetry off, in the owner tenant): `"provider": "antigravity"`, its home agy's own
  (`$GEMINI_CLI_HOME`, else `~/.gemini`). `pick --provider antigravity --repo` answers the tenant's own and says it
  `owns` the repo, the vendor fence's yes, as a Codex row does; `tenant set` takes the label only while its home is
  the one an agy run here uses. The row routes only: it sets no environment (agy picks its keychain login
  itself), is never probed, `limits --all` leaves it out (Orca's report card is its figure), `check` reads no
  login of it, `run` refuses it. The tenant routes, the skip line and doctor's roster name each routing vendor's
  rows (`codex`, `antigravity`), not Codex's alone. Its home binds no account, as a Codex home does: the row stands
  for whichever agy login the Mac's keychain holds. Cases in `tests/account.sh`.
- A tenant may confine a routing login to part of its repos (the first form, replaced by `"confined"` the next
  day, the entry above): `"confine": {label: [key or glob]}` in its tenants-file entry, written by `tenant set … --confine LABEL=KEY[,KEY…]` (kept by a later set without the flag, dropped with
  the label). The row then owns, and `pick` runs it on, only those of the tenant's repos; elsewhere in the tenant
  pick skips it saying so, so the vendor fence refuses. Why: the owner tenant holds the vault and the guarded repos
  beside the scope another person's login was meant for, and tenancy alone would have given it all of them. It only
  narrows: a malformed value confines to nothing, a Claude row is refused (a seat's guard reads its tenant
  whole), and so is a key the tenant's `--repos` do not cover. A `confine` that is no object, or names a label that
  is none of the tenant's logins, confines every routing login of it to nothing, and doctor names it; one on a
  Claude row, or on a registry row, is never read. The vault's restore line carries the confine, a repeated
  `--confine` adds, `pick --ship` and `limits LABEL --repo` read it too.
- CI budget alarms (ci-budgets, 2026-10-31): after each row `ops sample` files one logbook issue, through helm's
  `ask` (`helm/logbook-repo`, led by `helm/mention`, label `budget`), per account each time it crosses its week share
  or into its month reserve, on ci-provider's own terms, and closes it when the account is back under
  and the alarm is a day old (a step up closes the issue it supersedes; a refused close is retried)
  (`ci-budget-alarms.json` in the log dir). The intake reads `budget` as an alarm kind (rung 4, no model). `ops.json`
  gains `pick_repos` and `pick_apply`: the 15-minute job picks those repos, applying only when `pick_apply` is true.
  `ci-budgets.json`'s top-level `reserve` now reaches `ops` as it reaches the pick.
- The budgets file (the owner, 2026-10-31: "put the budget caps in a regatta config that I can edit myself,
  quickly"): `lighthouse/budgets.json`, `{label: {week_max, window_max, free_below}}`, overrides those rules of a
  registry row, and a ceiling it sets reads `week ceiling, budgets.json`. Optional: absent, the registry's rules;
  torn, its last good copy, else the registry's; a value that is no finite number from 0 to 100, or an unknown key, is
  skipped with a stderr line. Drive-backed like the tenants file (`refresh` keeps `.budgets.json.last`), except that a
  hook never opens the link to seed a missing copy. Cases in `tests/account.sh`; G4 in the core's check.
- A tenant's logins may name a Codex row (the owner, 2026-10-30: the vault's tenant "should also allow my codex"):
  `account tenant set` takes any claude or codex label (the refusal reads "no claude or codex row"), so
  `pick --provider codex --repo` runs a tenant's repo on its own Codex login and skips the others with the
  tenant's line, each vendor's pick naming its own vendor's rows. A Codex label is the vendor fence's yes for the
  tenant's confidential and guarded repos, and every Codex road runs on `CODEX_HOME` (or the default Codex home), so `tenant set`
  takes one only while its home is that one. Routing only: the guard, `allowed`, `run`,
  VS Code profiles and every line telling a Claude session where to go still read the Claude rows alone, `tenant set` refuses Codex labels alone, and doctor
  says when a tenant has a Codex login and no Claude one (its Claude sessions have nowhere to start). Cases in `tests/account.sh`.
- Free below (the owner, 2026-10-30: "if the window is under 70% then the pace rule doesn't apply. Under 70% we can run anything."): a 5-hour spend under a row's `rules.free_below`
  runs whatever `window_max`, the margin after an exhaustion or the pace say; those judge only from 70% up, and the
  week ceiling as before. Off by default (0); the owner's registry is to set 70 per row (the overlay's own free-below change; until it lands, off everywhere). The reason reads `5h 60% under 70% (runs whatever the pace)`. 6 cases in `tests/account.sh`.
- Pace (2026-10-30, the owner: "if the spend is lower than pace and we still have 5-10% to go, we should just
  launch"): `account`'s judge lets a row over its flat 5-hour limit run while its 5-hour spend is under the window's
  elapsed share, `100 * (1 - (reset - now) / 5 h)`, with `rules.pace_headroom` points left (default 10). The reason
  names it (`5h 55% under pace 92% (10 points headroom)`), so `pick`, `limits`, tier_check and dispatch's queue lines
  say why a row passed; a refusal names the pace it is over, or the headroom it lacks. No reset inside the window's
  future, the flat limit alone. The week ceiling, a cooldown, paid overage and the deny list judge as before. A Codex
  reading keeps its window's own length (`five_hour_window_s`) for the pace (an Orca report row's is shown, never judged). Every other reader of a 5-hour
  verdict takes this one, so none changed. 17 cases in `tests/account.sh`; the two margin cases moved off pace.
- Pace is read at the reading's sample time, not now (landing review, 2026-10-30): a failed probe's stale
  reading, which `pick` falls back to, stayed refused only until the clock lifted its pace. And a `free_below` or
  `pace_headroom` that is no number reads as its default, with one stderr line, rather than a TypeError in every
  pick. Pace prints at most 99%, so a window not yet over never reads "pace 100%". 6 cases.
- secrets_guard's fence covers a confidential scope's scratch folders (guard-scratch, 2026-10-29): Claude Code's
  `<tmp>/claude-<uid>/<slug>/` for each of the scope's trees and each removed worktree's
  (`<slug>--claude-worktrees-<topic>`), as the core's `scope_match` fences them for usage-report since
  trim-cross-host. A sibling slug (`<slug>-site`) and an open repo's own scratch stay open; a torn registry
  still fails open. A scratch cwd never makes a session the scope's own (inside is judged on the scope's paths),
  and a walker over the temp folder is refused while a confidential scratch folder exists. The root is Claude Code's: `CLAUDE_CODE_TMPDIR`, else `/tmp`; `SECRETS_GUARD_SCRATCH_ROOT` points the suite at a stand-in.
- The desk's jobs find `claude` (2026-10-29): `install.sh --schedule` ends both plists' PATH with the home
  folder's `.local/bin`, the native installer's home for `claude`, as helm's and hookwatch's do; and `ops classify`'s gate
  probe holds the queue, no try spent, when a row's provider command (`$CLAUDE_BIN`, else `claude`) is not on the
  job's PATH, naming the command and the PATH (the home as `~`), or when a row has no classify adapter in the gate (a
  `codex` row); the Linux face's printed units carry the same PATH. The desk's first pass had spent a try on each issue.
- Every CLI, one rule set (vendor-hooks, the owner's D2-A, 2026-10-29): `hooks/vendor_hook.py` runs a Claude
  PreToolUse guard unchanged inside Codex's and Antigravity's own hooks — Codex's `Bash` and `apply_patch` (each
  file of a patch judged), Antigravity's `run_command` and file tools, under both the names its docs give and the
  ones it sends — and answers in each CLI's shape; a `git commit` there gains `Co-Authored-By: <CLI> <model>`.
  `bin/vendor-hooks apply|check|homes` writes the entries for `secrets_guard` and wharf's checkpoint, and a rules
  pointer naming the files a Claude session loads, into every Codex home the registry names and Antigravity's,
  in place beside Orca's and sessionpipe's (Codex keys its review by position); `install.sh --vendor` runs it,
  `--check` reports it. `secrets_guard` closes Codex's `auth.json` and Antigravity's `oauth_creds.json` to every
  session, Claude's included. `tests/parity.sh`: each rule, a deny and an allow case, on all three CLIs.
  The landing review's fixes (2026-10-30): a Codex argv `[<sh>, -lc, <script>]` is judged as its script; the
  trailer rewrites only one simple `git commit` that both guards pass (Codex's rewrite needs an allow; agy's
  `overwrite` goes without a `decision`); agy's other readers and shell input (`view_code_item`,
  `read_url_content` for a `file:` URL, `codebase_search`, `send_command_input`, `write_stdin`, …) are judged; one
  25 s budget per call. The logins wall takes globs and agy's keychain fallback files
  (`jetski-standalone-oauth-token`, `mcp_oauth_tokens.json`, `plugin-secrets.json`), and each CLI's hooks and trust
  files are closed to a file tool. The pointer is the tenant's: its Claude seat's `rules/` and only the `@` files
  every seat loads (or `lighthouse/vendor-layer`), never the CLAUDE.md; a foreign AGENTS.md is never written,
  a group of ours is never dropped (Codex's review indexes), and an entry whose adapter moved fails open with one line.
  The finish review's (2026-10-31): the trailer's allow needs a clean pass from each guard (one out of time,
  absent, exiting abnormally or reporting its own crash is no pass, so no rewrite); its one-simple-commit test
  reads quotes in context (an apostrophe inside double quotes had let an operator ride along) and refuses
  ANSI-C `$'…'` quoting and any `${…}`; a commit with `--no-verify` (abbreviated too), `-n`, a `core.hooksPath`
  or any `-c` but the author's name and address gets no trailer; agy's `CodeEdit` is text; and the entry runs `python3 -I`, so a repo's own `json.py` never loads inside the hook.
- An adapter from before the one entry (no `ENTRIES` line in `vendor_hook.py`) read `guards` as a guard path and
  allowed every call: `vendor-hooks apply` refuses one and `check` reports it (vendor-hooks-names' finish review).
- One named entry per CLI (vendor-hooks-names, 2026-10-31; the owner read three indistinguishable PreToolUse
  entries in Codex's /hooks as a bug): `vendor_hook.py <cli> guards` runs `secrets_guard` and wharf's checkpoint at
  once (the first deny in that order the answer: one after another, a slow secrets_guard starved checkpoint, the finish
  review), then the trailer, under one 25 s deadline, so each Codex home and agy's `regatta` key
  hold one handler: one approval in Codex, one launcher start per tool call instead of three. Codex's carries
  `statusMessage` `regatta guards: secrets, checkpoint, trailer`, the name its /hooks lists (a handler without one
  reads "Unnamed hook"; probed live on codex-cli 0.166.0); agy has no such field, its key names it. `apply` merges
  the older one-per-guard shape into the first of its groups, never touching another tool's, and drops the emptied
  groups at the end; `check` calls that shape stale. Each Mac's owner trusts the one entry once in Codex's /hooks.
  The one-guard and `trailer` forms stay for a home not yet re-applied. Cases in `tests/parity.sh`, one on a copy
  of the older shape (`tests/fixtures/codex-hooks-2026-10-31.json`); the parity table runs through the one entry.

- The desk's sense, logged (lighthouse-ops S5, 2026-10-28): `ops classify` takes each new open issue the intake
  holds through four rows of the core's gate (`lighthouse.importance`, `.urgency`, `.cost`, `.clarity`; Sonnet in
  the shipped table), derives the ladder's rung from the labels and the issue's kind and author, judges every cap
  of `lighthouse/ops.json` before a lay (runs a day and a repo a day, open `ops:auto` PRs, the desk's share of
  the week against S2's token weeks, importance, cost, labels, repos, the place, the held-class scan), and
  appends one verdict row to `ops-verdicts.jsonl` — labels and metadata, never a title, a body or an address.
  Nothing is laid, commented, labelled or seeded: S6's `ops send` does that. A contact, a stall or an alarm is
  rung 4 by kind and never reaches a model; a confidential repo is classified only on its yard; a gate row that
  fails writes its reason and the pass goes on, the issue retried next pass. No `ops.json`, the desk is off. It
  runs in the 10-minute intake job after `ingest`. `ops digest [--days 7]` counts the logged week by rung, kind
  and would, the caps' refusals, rung-1 candidates on published paths (D4's fact) and the gate's spend.
- The intake, from S4's landing review (S5): `ingest` also reads `helm/logbook-repo` and beacon's `sink.repo`
  (an unlabelled issue there a contact), keyed by slug; `lighthouse/ops-bots` names the Apps that file for the
  issue road (author `bot`, not `stranger`); each repo's open set is re-read once a day, dropping a gone
  issue's card (`event: dropped`); the first cursor is the newest `updated_at` read, not this host's clock;
  and a pass that reads no repo at all exits 5.
- From S5's landing review: the first cursor is the newest update of any issue (one unpaginated page, read
  before the open set), so a second pass never replays a repo's history; every issue in beacon's sink is a
  contact whatever its labels, and the sink keeps that kind when the logbook or the registry names its slug; a
  gate that cannot resolve its four rows holds the queue and spends no try (exit 3); an issue GitHub answers
  from another repo (a transfer) is never sent; an issue closed at its fetch is not marked done, so reopened
  unchanged it is classified; every fetch counts against `CLASSIFY_MAX`; a named path loses a sentence's
  closing punctuation; an autofinish that exits at import is "unread", not the pass's end.

- account.sh deletes under HOME through `rm_own` (the core's lint, 2026-10-27).
- The desk's intake (lighthouse-ops S4, 2026-10-27): `ops ingest` reads every fleet repo in the registry (its
  `github`) for issues and comments since that repo's cursor, with the machine account's `gh`, and each Project
  `lighthouse/ops-projects` names with the desk's token, into the log dir's `intake.jsonl`: one row an event —
  repo, number, event, kind (deadman, stall, contact, bug, other, by label), label, state, created, seen, the
  author's kind (self, member, stranger), the body's hash and the scope; never a body, a title or an email. A
  first pass cards what is open and never reads the history; an unchanged repo writes nothing; a read that
  fails writes its reason once and the pass goes on. A confidential scope is read only on its own yard
  (`skipped: fenced` elsewhere), and a torn registry ingests nothing (exit 3). `intake-state.json` holds the
  cursors and the open set, which `ops intake [--json]` lists for helm's board, re-judged against the registry
  as it reads. Only in the desk's job on the ops host; `install.sh --schedule` loads it every 10 minutes beside
  the sampler, and on Linux prints its unit's lines.
- The desk's sampler (lighthouse-ops S2, 2026-10-27): `ops sample` appends one row to the log dir's
  `ops.jsonl` — the dispatch queue, the run slots, the 5-minute load per core, headroom's memory, the
  check slots, the CI budgets from S1's usage read (and `ci-usage.json` with it), the token's standing as
  `token.plan` and `token.project` (`ok`, `refused`, `absent`; a GraphQL read of the viewer's Projects,
  never a write), the token weeks and the week's cost — each read bounded, side by side, a failed one its
  field's null and why. Only in the desk's own job on `lighthouse/ops-host`; `--print` reads no token and
  writes nothing. `ops status` prints the last row, `--json` with its board line and its clock-free sig;
  `ops is-host` answers the host rule. `install.sh --schedule` loads the 15-minute LaunchAgent on the ops
  host alone, refusing any other, and on Linux prints the systemd unit's lines for yard-node S5.
- Tenancy that cannot be read fails closed (confidential-reach S7b, 2026-10-27): a tenants key that reads
  nothing with no last good copy (a new Mac, a drive away before its first read) refuses every repo to every
  row, the default dir's included, where it used to turn tenancy off and let the work seats into the vault
  once their deny lists went. Each refusal, stderr, `refresh` and `account doctor` say "closed" and name the
  read that opens it; only `{}` or no key at all turns tenancy off. `account setup` seeds the copy first.
  `account_guard` reads it the same way (every repo asked about), and asks `allowed` for a default-dir start in
  the home or the projects folder while the default dir is refused the vault, which its prefilter never did.
  `tenant drop` of the vault's tenant warns; doctor names a repo two tenants' entries both take (`tenant set`
  refuses two globs that take one cloned repo), the default dir outside the vault's tenant, and a dir signed in
  to a seat whose tenancy refusals it lacks, where only a deny list counted. While closed, no write outlives the
  state: claudeMdExcludes and trust's external-imports No wait until tenancy reads. `tenant set` that leaves the
  vault out warns as `drop` does, and a key inside another's folder counts as both tenants'.
- `ops usage` and `ops pick` (lighthouse-ops S1): CI minutes and credits per budgeted account from GitHub's
  billing usage endpoint and CircleCI's insights, with the owner's token read from `lighthouse/secrets/ops.env`
  (0700, 0600, no link) in the desk's own job only; `pick` runs wharf's `ci-provider --pick` per repo.
- `secrets_guard` closes the folders `lighthouse/guarded-dirs` lists, Drive mounted or not (the desk's token dir).
- `account limits --orca` runs `orca open` when Orca's newest agent reading is over an hour old
  (`orca_wake`): Orca reads limits only while its window is focused and keeps the last after it closes,
  so the widget's Antigravity card went 5 days stale. Once an hour at most (Orca takes focus), never
  under `CLAUDE_UNATTENDED`, waiting 30 s at most. An answer with no agent's reading keeps every last
  reading, where one agent left `unavailable` used to wipe the rest (2026-10-26).
- health: a free-disk line — under 50 GB free on the data volume fails and is posted once, naming the
  three biggest folders one `du -x` pass finds (Chrome's APFS clone folders left out);
  under 100 GB warns in the log. Read-only; `df` gives the free space (2026-10-25).
- The vault as a tenant (confidential-reach S7, 2026-10-26): `account tenant set NAME --repos … --logins …`
  and `tenant drop NAME`, the tenants file's one writer — through the link, read back, the hooks' copy
  refreshed; refused unattended (exit 2), and refusing a login another tenant has, a repo another tenant
  holds, an unknown label, or a file that does not read. `holds_denied` binds the vault's tenant
  (`lighthouse/vault`): a folder holding its repos is off every row but the tenant's, the default dir's and a
  dir no row names included; a row refused the vault by tenancy is an employer's (`employer()`). `account
  doctor` reports each tenant, a deny-list entry a tenant already refuses (G3), and a vault refused no
  login. `tenant_ties` counts the default profile as the default dir's login. `account_guard`'s prefilter
  leaves out the default dir's own tenant, so its prompts in the vault's repos start no subprocess. An
  unsynced Orca login's holds refusal is a ' holds ' line, so a `cd` into the projects folder is not refused.
- `account pick` skips a login whose last per-login probe start reached no first turn (orca-launcher S6,
  docs/orca-launcher-2026-10-24.md): wharf-runs' `dispatch --probe --account L` writes a start file (`probe@L` and `.start`) into the
  canary dir before its session and a beat file (`probe@L` and `.beat`) when the session answered, and a start older than 15 min
  with no beat from after it is a login whose interactive start blanks while its credential reads
  `loggedIn: true`. The primary is skipped too, and `pick --ship` moves a ship off such a login; `check` marks
  the row `PROBE:`. A Mac with no probe files, a torn file or a start still settling has no verdict, and
  `limits L` (what dispatch's `--account L` and the probe itself read) is never refused by it.
- deadman: `inbox_repo` defaults to the config dir's `helm/logbook-repo`, helm's renamed stall-road key;
  the old `helm/inbox-repo` is not read (2026-10-25).
- `account setup` writes the first-start keys into every login dir this Mac carries, Orca's and the
  default one included, and `account add` into a new one (orca-launcher S2, docs/orca-launcher-2026-10-24.md):
  `hasCompletedOnboarding`, `lastOnboardingVersion` (the installed `claude --version`), `numStartups`,
  `claudeInChromeDefaultEnabled` as the Chrome offer's own default (No; `/chrome` turns it on), and on each
  trusted project the external-imports dialog answered No ahead. Without them an interactive
  start waits at the theme picker though the login is good, which `-p` and `auth status` never show
  (a login dir on the always-on Mac, 2026-10-24). Only an absent key (or a not-yet-done false) is written; a Yes, or Approved in either form, is kept; a file that does
  not parse is left as it was; a Claude Code save that takes the keys is met by one read-back and one
  rewrite, as trust-projects does. `account check` fails a dir lacking any of them, naming each.
- beacon: `round_icon` — a config whose icon is a round badge of its own gets it filling the round pill
  (40px, a 4px rim) and larger and bare in the window's header (38px). `/chat` answers `offer: true` on a
  reply holding the hand-off sentence where the sink relays, and the widget puts a "Talk to a person"
  button under it; the footer's link stays (2026-10-24).
- Drive-backed reads local (orca-launcher S4, 2026-10-25): outside claude-host `allowed`, `limits` and every
  load_registry read the tenants file's local copy first, `allowed` the logins file's (`.logins.json.last`,
  new), and the link only with no copy yet; account_guard and design_route read the copies first. `account
  refresh` re-reads both links (exit 3 outside claude-host unless `--force`). `doctor` names a missing copy, and one
  that differs from its file 30 min after the last refresh: the tick is not running it through claude-host.
  Only a link into a cloud drive is read local-first: a plain tenants file reads as it is, so `{}` still ends
  tenancy at once on a host without claude-host; `refresh --force` refuses an unattended caller.
- hookwatch's suite builds the revert branch's date with `date -d @<epoch>` where BSD `date -r` fails, so
  the twin's ubuntu CI passes it (220labs/regatta#5, 2026-10-24).
- deadman's state moves from KV to one SQLite-backed Durable Object, `Yards` (skipper-resilience
  S10b): a ping is one request and one row, a cron pass one read and at most one write, so about 340
  yards fit the free plan where KV's 1,000 writes a day held three. Every rule and message stays.
  The issues come from the switch's own GitHub App, made by `deadman app` through GitHub's manifest
  flow (issues write, metadata read, no webhook, private; the owner clicks Create and Install), its
  record and key kept in the config dir at mode 600; a classic token remains the road without it.
  The mail fallback goes through Resend instead of the `send_email` binding. `deploy` makes the ping
  secret in the config dir when none is there, never reading the vault for it; `inbox_repo` and
  `mention` default to the config dir's `helm/inbox-repo` and `helm/mention`; `status` names the road
  the Worker holds. beacon's App JWT and Resend call move to `beacon/worker/outbound.js`, which both
  Workers import.
  After the finish review: `deploy` refuses to make a ping secret on a Mac that knows the switch
  deployed (a Worker URL set), unless `--new-secret`; a pass no longer closes what it raised for a
  yard heard from meanwhile, the object owes it to the next ping (`closing`), so a `/fail` that
  adopted it keeps an open alarm; `app_name` is judged by `deadman app` alone, never a ping; deploy
  says when a Worker may still hold an old App's secrets; `/apply` refuses a prototype key with 400.

- `account` sees paid overage (costs S8, 2026-10-24): the probe's cached reading carries `extra_usage`,
  parsed by the core's `extra_usage()`, and `judge` refuses a row whose extra usage is on, a later row
  of the walk and a pinned ship's login included, unless `account pick --allow-overage`, a person's yes,
  refused (exit 2) under CLAUDE_UNATTENDED. A reading without the field refuses nothing; extra usage the
  user switched off (`user_disabled`) cannot bill and refuses nothing either. `limits --json` carries an
  `overage` flag, which dispatch's `--force` reads (the landing review).
- `account pick --repo` and `limits --repo` take a registry key as well as a path, and refuse an argument that is
  neither (exit 3; `pick --json` prints JSON alone): a bare key was read as a path in the cwd, matched no deny
  list and picked as if none applied (found 2026-10-24).
- hookwatch after its landing review (autofinish-exclude, 2026-10-24): a fault counts only for a hook the
  move changed (its file, its imports, its traceback's files); the overlay's own hooks are no longer read
  (the `legacy` prefix is gone; a shim shows through its traceback); a `judge` fault needs an error or a
  deny, not printed words. A pass reads each transcript from its remembered offset; the clean sha is one
  hookwatch saw stand, never HEAD@{1}, and never a sha without hookwatch. The revert PR fetches first and
  opens as a draft when the range touches the base's `autofinish_leaks`, `in_place` or the list. The pin
  ends by itself once origin/main carries a fix; a person's checkout starts probation; a pin posts once
  per change of origin/main; `--dry-run` only prints. `replay` judges the last days' moves read-only
  (the always-on Mac, 2026-10-24: 0 of 59). The plist carries PATH, REGATTA_CONFIG and the HOOKWATCH_* seams.
- `health` names hookwatch's pin and posts it once, whichever check it runs.
- beacon held off the allowlist until the extensions design decides its home (2026-10-24); its
  exemptions left with it.
- beacon's publish-readiness review (2026-10-24), its fixes: the
  Telegram webhook answers 200 to another chat once its secret matches (Telegram retries every
  other reply); a `+token` mail reply counts against its sender's send limits; `build` refuses a
  sitemap page whose host, as listed or after redirects, is not one of `origins`' (a site whose
  apex redirects to `www.`, or back, lists both hosts), and with no word list anywhere warns and
  scans for local paths only (an empty or broken list, a broken link at either default or an
  unmounted config folder, is still refused); `deploy` refuses a `secrets_file` git tracks and a
  public `sink.repo`; a `+token` reply from anyone but the visitor also counts against the
  address's daily limit; the config refuses a `rest_at` outside 0 to 1, a `cap_usd` that is not a
  positive finite number, an unknown `limits` key or a limit that is not
  a positive whole number, and a `max_tokens` outside 1 to 4096; `status` warns, first, when
  `sink.repo` is public. The README gains "Before the first deploy" and says what a hand-off keeps on the server.
- `account doctor` reports the tenants file's own state (2026-10-23): a link that reads nothing with
  no copy (tenancy off), the last good copy in force and its age, a file that does not parse, a tenant
  whose `repos` match nothing or that has no enabled login, a label in two tenants' `logins`, and one no
  enabled row has (parked, off in Orca, a Codex row). Also with no logins file, since the tenants link
  points into the same drive. A refusal for a tenant whose listed labels give it no login names them.
  An `ACCOUNTS_FILE` naming the live key is no fixture; the guard's check after a `cd` passes a
  tenants-file refusal on with its own way in.
- `deadman ping` reads the secret from `lighthouse/deadman-ping-secret` in the config dir between
  `$DEADMAN_PING_SECRET` and the vault's secrets file (skipper-resilience S11): a yard's launchd job
  may be refused the vault's folder on Drive, and the owner can place the secret there once. The file is
  read only at mode 600 or stricter; a looser one is refused in one line that names the path and mode,
  never the value, and the vault is tried next.

- `hookwatch` (autofinish-exclude S3, S4; D3-B, 2026-10-23): reads the hook records of the last 30 min of
  transcripts and, within 30 min of the primary checkout's HEAD moving, pins it at the last clean sha
  (`git checkout --detach`) on a crash through `modules/`, a deny that cannot judge, one hook timing out
  in 3 sessions, or one denying over 80 % of 20 calls; then opens the revert PR, the clean tree on the
  pinned head (tree equality checked), ready for automerge, only while origin/main is that head.
  `scan`, `status`, `unpin`, `install` (the LaunchAgent, every 10 min; refused unattended). Stdlib, no
  core. `regatta check` reports a pin. Not installed on any Mac yet.
- deadman joins as lighthouse's switch for the unattended Macs (private until its scrub; chart:
  `deadman/README.md`): one Cloudflare Worker, cron every 5 minutes, one KV namespace; a Mac that
  pinged and went quiet past the period and grace is one GitHub issue that mentions the owner,
  closed by its next ping; a braked ping holds it off, a failed pass raises at once, a refused
  token falls back to one mail. `bin/deadman build|deploy|ping|status`; status names the GitHub
  token 14 days before it ends. Tested against stubs; not deployed anywhere.
- `health` reads the Orca serve agent: on a Mac with its LaunchAgent, launchd's pid for the label
  (`wharf-runs/serve-label`) and `orca orchestration run-list` answering, one line a day; a missing
  pid or a list that does not answer is posted once, under its own state file.
- beacon hands a visitor to a person when they ask (2026-10-22): with a relaying sink the bot hears
  a request for a person in any language and its reply says the people are busy and asks for an
  address; the chat takes it in the conversation, Skip beside Send, and the address is read from a
  sentence too. A hand-off with an address files an issue and opens a topic; without one, the topic
  alone. New config key `person_ask`, the chat's own line for "Talk to a person".
- beacon's `telegram` sink, two-way (2026-10-22): every form send, chat hand-off ("Talk to a person"
  in the widget) and mail to the site's address is a forum topic in the people's Telegram group,
  and an issue (a chat hand-off only when the visitor left an address); their reply in the topic reaches the visitor's chat panel while it polls, else
  their mailbox (Resend) with a `Reply-To` whose token is an HMAC of the conversation, and the
  visitor's mail reply comes back to the same topic. New: the Conversation Durable Object, the
  routes `/chat/handoff`, `/chat/say`, `/chat/poll` and `/telegram`, the Worker's email handler
  (forwards first, never throws past it), `/close` in a topic, and postal-mime, pinned and
  installed in the build dir only. Tested against a stub Bot API and mail sender in Node and,
  opt-in, under `wrangler dev`; not deployed by this change.

- The fence (knowledge-layers S2, 2026-10-21): `secrets_guard` refuses a confidential scope's paths
  — checkouts, `git worktree list` entries, the transcripts folder, each login's session folder
  (`projects/<slug>/`, its `.jsonl` logs and memory both: the digest's D1-A, as the core names it) — to a
  session whose cwd or start directory is outside the scope, by Read, Edit, Write, NotebookEdit,
  Grep, Glob and Bash (`ls`, `stat` and a command after a `cd` in refused too; git judged by its
  tree, a grep's pattern as text). It reads the registry's flag with the stdlib, names the way out,
  and logs one line per refusal to `<log-dir>/fence.log`. The hook's matcher gains Glob
  (`Read|Grep|Glob`).
  The landing review's gaps, closed (2026-10-22): a grep whose pattern rides its option (`-ex`,
  `--regexp=x`) and `rg --files`; a walker with no path from a folder that holds the scope (`grep -r`,
  `rg`, `find`, `ls -R`, `du`, `tree`) and find or `ls -R` over one; `echo`/`printf` of a glob into it;
  `git diff --no-index`; a removed worktree's session folder (`<slug>--claude-worktrees-<topic>`). A cwd
  inside a scope's paths is logged as `-`.
  A walker's folders are its arguments that exist, else its cwd unless it reads a pipe; only the scope
  folders this Mac has count, and a glob match that is a fenced folder's own name only names it
  (`ls -d`, `for` loops over the projects folder pass). Plain `git diff <path>`, clone and fetch of the
  scope, `GIT_DIR=` and `pushd` are judged too.
  A copier walks only its sources (`cp x <projects>/` passes), `rm`/`chmod` only with `-r`; `cd` and
  `git -C` take a glob's first match; `find -maxdepth` counts. The secrets wall no longer judges a
  grep's pattern as a folder (`ls -p ~ | grep -v /`).
- `account_guard` judges where the session started ($CLAUDE_PROJECT_DIR, else the event's cwd), not where
  its shell is now (2026-10-22). The event's cwd follows a `cd`, so a work-login session started in an open
  repo that later moved its shell to the projects folder had every following prompt blocked (it holds the vault): 18 in
  4 days on the owner's Macs. The deny list governs where sessions start (the hook's header), and
  CLAUDE_PROJECT_DIR keeps the start across a `cd` (a two-prompt headless probe).
  Where the shell went is judged too, bar the "holds" rule: a `cd` into a denied or a tenant's repo is still refused.
- `account pick --repo` honours a scope's `login` (knowledge-layers S1, 2026-10-21): a repo in a
  scope that names one is picked onto that row alone, waits (exit 3) when it cannot run rather
  than move to another seat, and a ship pinned elsewhere moves to it. `limits --repo` marks every
  other row ineligible and denied (dispatch's `--account` and `--force` never cross it); a folder
  that is no git repo finds its scope by path; a registry that does not read makes every pick wait.
- beacon joins as lighthouse's support part (private until its scrub; chart: `beacon/README.md`):
  a site's contact form and its bot as one Cloudflare Worker (`/contact`, `/chat/start`, `/chat`,
  `/status`), the Meter (a SQLite Durable Object), the `github` sink (an App's RS256 JWT by
  WebCrypto, PKCS#1 wrapped in code), the bot library `beacon/lib/bot.js`, and `bin/beacon
  build|deploy|status`. Tested against stubs in Node and, opt-in, under `wrangler dev`; not
  deployed anywhere.
- beacon, the review gate's fixes before it landed: the soft cap fails closed on an unpriced model
  and counts the long-prompt rates; the charge runs under `ctx.waitUntil`; upstream refusals reach
  `beacon status`; replies are signed and assistant turns must carry their signature; Turnstile's
  host and action are checked; IPv6 counts by /64 and `retry-after` stops at 00:00 UTC; a Meter
  error is 503 `busy`; the build scans pages for private words only, whole texts, `<url><loc>`
  only, and removes only its own build dir; secrets reach wrangler on stdin.
- lighthouse depends on `helloworld` too (beacon's build scans with its word list); `tests/check.sh`
  skips beacon's opt-in `dev.sh` and runs its Node suite where it is present.
- Tenants (multi-tenancy, 2026-10-20): the registry's `tenants` and a row's `tenant` send an
  organisation's repos to its own login. Every other row is refused them, the default dir's
  included. `pick --repo` routes there and waits rather than falls back. `allowed`, `run` and
  `account_guard` (now also on the default dir while a tenant exists) name the way in, and
  `doctor` checks the VS Code profile ties. Tenant entries may be globs, matched by repo key and
  by path. On the default dir the guard asks only inside a tenant's folder, and fails open there.
- The tenants file (2026-10-22): `lighthouse/tenants.json`, `{name: {repos, logins}}`, holds the
  whole of tenancy when written — the registry's `tenants` and rows' `tenant` are then ignored — so
  an organisation's list can live apart from the registry (the owner keeps it in the vault). Each good
  read is copied beside the key, and that copy holds while the link reads nothing or is gone, in
  `account` and the guard alike: never failing open onto another seat. A fixture `ACCOUNTS_FILE`
  reads its own `<it>.tenants`, never the live key.
- Carried from the overlay (the wharf rename's S5, 2026-10-20): the launch word in `claude-settings`
  and `tiling`'s prose and messages.
- health: a start-path canary line (orca-launcher S7, docs/orca-launcher-2026-10-24.md): `clock canary check
  --json` on this Mac, and a failing beat is posted like a failing check, under its own state file, naming
  the beats without their minutes (`HEALTH_CANARY`, `HEALTH_CANARY_CMD`). A Mac without wharf-runs' clock skips
  in one line; an exit that is not the failing verdict, or output that is not findings (exit 0 included), posts
  "could not tell". Under the studio brake (`~/.studio-brake`) it is not read: no beat fires while Orca is frozen.
  The privacy line names a refusal charged to Orca for a job it started (`rc-hosts --tcc-survey` counts them).
- roles: `ops`, `drain`, `burst` and the Monday barrier ask the registry's role `desk` (the barrier:
  `night`) before `lighthouse/ops-host`. A registry that does not read closes the desk: no row. Off the home a loaded `ops` job says one skip line and exits 0; `ops is-host` exits 6 on a
  standby, and `install.sh --schedule` loads there. The gate is `lib/desk_gate.py`.
  `burst arm --off` works on the armed host after the desk closed there or moved, as no tick there stops a VM any more.
  An armed host whose desk is closed for 15 minutes files an alarm: its cloud machines run unwatched.

## 0.1.0 — 2026-10-19

- First cut, moved in from the overlay: `bin/health`, `claude-settings`, `account` with
  `shell/cc.zsh`, `publish`, `trust-projects`, `tiling`; the hooks `account_guard.py`,
  `secrets_guard.py`, `design_route.py`, `tool_path.py`; their suites. Every private value
  (registry, declared settings, shares, vaults, hosts) comes through the config dir's
  `lighthouse/` keys (README, "Private values"); a missing peer (wharf, atlas, plumb) is a
  printed fallback, never a stack trace.
