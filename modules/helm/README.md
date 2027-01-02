# helm — project management

Helm breaks a large idea into **ships** (a piece of work with a due date and a cost), their
**steps** and **tasks**, and keeps one record of who is doing what: the agent sessions working
unattended, the **skipper** (the session that manages a ship's runs), and the people a task waits
on. It is the console, the tick that keeps unattended runs moving, the road an unattended run's
question takes instead of a prompt nobody would answer, and the board that shows it all.

| Piece | What it does |
| --- | --- |
| `regatta helm …` (`libexec/helm`) | the console: `ship`, `task`, `report`, `eta`, `show`, `state`, `board`, `render`, `digest`, `tick`. Off PATH: an installed Kubernetes `helm` would win a bare call, so the core's CLI runs it |
| `bin/helmlib.py` | the store: one directory per ship (`plan.json`, written by the skipper; `events.jsonl`, append-only), and `state()`, the merged view every page reads |
| `bin/leaselib.py` | the lease on a ship laid with `wharf apply --yard`: `plans/<id>/skipper.json` says whether the yard or the scope's skipper holds it, at which generation; every acting verb (`ask answer --plan`, `ask relay --plan`, `ask apply --plan`, `wharf apply --yard --plan`, `helm send --mark`, `autofinish-run` under `DISPATCH_SHIP`) refuses a caller at another one, exit 4. `regatta helm skipper --hold|--renew|--ships|--status|--stand-down` are the skipper session's verbs on it |
| `bin/adoptlib.py` | the yard's net, `regatta helm adopt [--dry-run] [--json]`, run on a scope's yard by ask poll's wharf step (`helm tick --wharf-only`, before the stall judge), else by the tick (ships-default S1): every build job on a queue the yard reads becomes a ship's task — a Course doc's steps one ship, any other job a ship of its own — held by the yard under an `adopted` lease, which needs the scope's skipper only once a run asks; every task with a branch takes its status from the queue as its ledger reads it and, once landed, `launched` from wharf-runs' `landed.py`; a task that reads built stays built until then, and never `failed`. A branch a plan already names, or a put naming a ship, is never adopted; a torn registry, a queue or moves log that does not read, or a repo two scopes list adopts nothing, in one line. A confidential scope's adopted ship (its scope flagged at adoption or since) is on no shared board, page or Talk, and its rows in `helm adopt --json` carry its ship, state and mark alone; a guarded repo's ship carries a fixed topic, named in no line by its branch or doc. A step whose build job is cancelled unbuilt, or whose branch is off origin unproved, leaves its ship, which ends without it until a new job of the branch reopens both; a failed step moves only to done (its job reads built, landing or a finish) or launched. The pass walks the plans from where a cut pass stopped, and judges a jobless branch landed.py did not prove at most hourly (`.adopt-judged.json` in the plan store). An owner's mode on an adopted ship is a ceiling `branch_mode` reads. `helm/adopt` (`regatta limit`): `off` (the default) stops it, `dry` logs the yard's pass while a hand `helm adopt` still acts, `on` acts |
| `bin/orphanlib.py`, `bin/orphan_reads.py` | `regatta helm orphans [--json]` (held-orphans-steps S1, S3, S6–S8): every open `hold` PR from a `claude/` branch that no live queue entry speaks for, in each repo cloned here, classified from its branch's docs with its head's age and its last entry's state. A repo is judged on one snapshot read whole or not at all: an input that does not read (the registry and guarded list, the queue, the PR list, the ask poll's mirror) prints the repo as unread with the input's name. The mirror is read at the head GitHub names and nothing is fetched: a branch it lacks, or holds at another head, is an `unread` row that says why, the others judged. Otherwise a row takes the first class that holds: `waits-on-owner` where a doc the branch added or changed since it left main holds an open D-item by keel's word and history (a sibling step's or older brief's too), in the branch's own copy (an answer given on main since does not show; a no-pick answer holds until the owner or a design pass releases it, a `Void.` over it or not); else, from its closed non-void standing own answers (generated titles naming this branch, or ordinary items in its topic's dated brief or `-ask` stop doc, ignoring a generated blank closed by reply alone), their common class (`retired` for `STOPS`, `run-owed` for `RUNS`, `answered` for any other), or `answered` with a disagreement warning when classes conflict (no answer is dated, and multiple answers list every source, D-number, kind and pick in path and numeric order); else `run-owed` when its brief holds an unfenced `##`/`### Build fix round` heading; else `unowned`. A doc keel cannot parse, a git that fails, or no keel leaves that branch `unread`, its head's age kept. The verb exits 3 for either, on a host with no queue home too, and 0 when all read. Two facts stand beside the class and change neither it nor the exit code: `owner-hold`, where the PR carries `lander-hold` or a `hold` that none of the core's `HOLD_NOTES` in its body explains, and how many of the lines the branch adds stand already, in the same files, on main or, where one itself adds more of them, in a later open PR, with how many of the lines it removes still stand there (briefs, `TODO.md`, the allowlist, changelogs, binaries and lines of three characters or fewer left out; a later PR that does not list, as the mirror trails GitHub and never holds a fork's head, is counted as not read, and any other failed read says `overlap not read`). A confidential or guarded repo's row shows its class, age, state and mark alone. A confidential scope's queue this host does not reach leaves that scope's repos unread, and a last line says so, as an open repo's build may sit there too. It writes no queue entry, PR or card. The tick runs the same sweep on a repo's owning yard (`bin/lander_tick.py`, S4) and raises one card per branch a person must move, once per head; it starts nothing. An input that has not read for 24 h is one card too (S5), on `[orphans, repo, branch, input]`: the repo's (`guard`, `queue`, `prs`, `mirror`), a branch's (`head`, `docs`), or the host's own where the pass reads it once for every repo (the queue, keel); a guard's own fault (the registry or the guarded list) is a log line and the tick's `escalations: none this pass` line, never an issue, since the same fault shuts the escalation road. It counts from the first `wait` line in the tick's log after the last `whole`, whatever the reason each pass gives; it closes once that input reads or nothing is left to read, and stands while an earlier input, or the pass itself, stopped before it. A fenced repo's names nothing |
| `bin/skipperlib.py`, `libexec/skipper-run` | the scope's skipper: one Claude session per scope on the yard host, started by the tick as a one-shot launchd job (`regatta helm skipper --start`, refused inside a session) when a ship the yard holds needs one, on a login every repo of the scope allows; run on Opus `high`; ended by `--stop` when no ship has needed it for 30 minutes, while a ship needs it, at its first quiet pass (idle 10 minutes, no question of its own open) once 8 h old or past 200k tokens of context after its first hour, at the 04:00 pass once 24 h old whether quiet or not, or when its lease lapses or it goes deaf — its ships back to the yard, its open questions re-hailed to the next one. Three failed starts in a row are the stall `skipper won't start` |
| `bin/helm_render.py` | the ship's page and the board (through its shell, below), served locally or deployed |
| `bin/board.html`, `board.css`, `board_voice.js`, `board_idea.js`, `board.js` | the board's shell, read at each render and inlined with keel's foundation (tokens, art, fx) and the first snapshot: the sky strip with a boat per ship, the views (Decide, Fleet, Ships, Skippers, Reports, and the Engine room's slot) with their counts, find, the theme, the `?` keys sheet, the save strip; Fleet as the ships board (a lane per ship, a column per status), Ships as the ladder of ETAs, a ship's page with its facts, mode switch, ladder and tasks; the 30 s poll reconciles by key and never replaces a focused field or a draft; prices effective only (`$0.07e`, a spend `spent/total`). Without keel it is the plain page |
| `bin/board_seen.js`, `board_seen.py` | how long the owner had the board on screen: the page's part, and the reader of its one room event an hour into `<log dir>/owner-time/` for plumb's `day-resources`; `helm_render.py` loads both |
| `bin/engine_adapter.js`, `engine.js`, `engine.css` | the Engine room, inlined with the shell: the adapter maps `engine.json` (the poll's `hosts --json`, `ops status --json`, `ops intake --json` and the two CI budget files, through the page's field allowlist, each source with its state and `at`) onto the view — the hosts, the fleet queue, the logins and CI, Intake, and what needs a hand — and a source that did not read says unread, never zero, as a host whose run cap is 0 says paused, never unread; a press goes to `helm act` by the page's road (engine-room S5: its receipt where the button stood), Limits opens a host's sheet and Ceiling a login's strip, and the Hosts tab draws each host's load from its row's `history` and each login's week from the usage log (`engine.json`'s `usage`, usage-report's plan samples) |
| `bin/scope_doc.py` | `regatta helm board --scope NAME`: a confidential scope's own document, written inside the scope to `console/` in its anchor's git common dir, never deployed; its cards whole, each guarded one keyed to the shared page's placeholder (`shared_key`), host and cost as typed fields. The shared board never opens it |
| `bin/scope_days.py`, `bin/scope_brief.py`, `bin/scope_page.py` | a confidential scope's daily report, whole: its landings by ship, finished ships with their docs' images, fixes, upkeep, decisions, tokens and time, in its document's `days`; the day's summary, written by a model on a login the scope may use, its words kept in the scope's `console/day/`; and `regatta helm report --scope NAME [--day YYYY-MM-DD] [--open]`, run inside the scope: the same report as one page, `console/report.html` |
| `bin/scope_reports.py`, `bin/scope_job.py` | the scope's reports, backlog and weekly passes, read inside its anchor by bounded children; its own five-minute job on the scope's yard, else the configured primary laptop (`install.sh --plist-scope`, attended `--schedule-scope` or `--remove-scope`) |
| `bin/idea_capture.py` | an idea said on the board, by `helm idea "<text>"` or in the VS Code extension's box (`helm idea --editor-act`): filed through `sparks drop`, started by nothing here, with its receipt and capture proof |
| `bin/board_inbox.py`, `board_input.py`, `board_room.py`, `board_drain.py`, `board_settle.py`, `durable.py` | the board's durable inbox (`board_inbox.py`), `regatta helm inbox` (`board_settle.py`: what it owes that no drain recovers, and a person's word that closes one record), checked persistent signed append, bounded log snapshots and raw envelope classifier (`board_input.py`), the board's room read as evidence (`board_room.py`), inbox narrowing delivery and authoritative settlement before receipt pruning (`board_drain.py`, connected to `act_drain` in idea-start S25), and the strict read and whole replacement (`durable.py`) shared with the Backlog's Course state |
| `bin/backlog.py`, `backlog_sources.py`, `backlog_ideas.py`, `backlog_idea_brief.py`, `backlog_attempt.py`, `backlog_answers.py`, `backlog_rows.py`, `backlog_board.py`, `backlog_road.py`, `backlog_course.py`, `backlog_start.py`, `backlog_bugs.py`, `backlog.js`, `backlog.css` | `regatta helm backlog`: the derived items, estimates and rank, the bugs' weekly line, the rolling Course branch and its words, the hourly starter; the board's read-only Backlog view, through an output field allowlist into `backlog.json` beside `state.json` |
| `bin/issues.py` | `regatta helm issues setup`: sets up and checks the GitHub Issues and Project home for ships, steps and jobs (`--check` anywhere: the keys, the 11 labels, the Project, its `Status` and `Host` fields and `Ships` and `Steps` views, no auto-add filter taking `job`, the machine account's `WRITER` role and its token's `project` scope; `--create` under the owner's login creates them) |
| `bin/issues_writer.py` | `regatta helm issues pass`: writes job issues under their step's issue, or their San Francisco day's where they implement no step, a step labelled with its newest job's state and closed once its doc on main reads it done, one comment of queue lines per job per pass, the job's queue state as one label (a person's labels kept), the issue closed at its entry's end and opened again at a re-put, a day's issue closed with its last job; a doc's ship above its steps, every step of the plan under it and blocked by the open or done steps its `after:` names, with a table edited every 15 minutes at most, closed once the doc on main reads built, measured or superseded; ships, steps and days on the Project with `Status` and `Host`; GitHub's limits waited out, a gone issue dropped or made anew, a refused write counted, a write whose answer was lost found by its marker; file/index cursors and quiet text, guarded repos skipped; on a host with no state the map is read back from the issues' markers and the log before anything is written; closed jobs leave the map after 60 days; on the issues host alone, once `helm/issues-armed` reads `yes`. `pass --dry-run` prints the writes on any host with no token; `issues report` reads delays and call counts from the writer's own record; `issues timer --plist\|--check\|--install\|--remove` (`bin/issues_timer.py`) is the 60-second job, for the issues host |
| `bin/sendlib.py` | `regatta helm send`: a blueprint file, a branch that adds a blueprint or a `--text` task handed to its scope's skipper — pinned on a pushed `claude/*` branch with `skipper: scope`, laid on the scope's yard over ssh (`wharf apply --yard`), then a charter of it (below) and a wait for the pickup (`PICKED UP … this session may close`); `--listen` pulls `helm skipper --line` every 5 minutes into the sending session instead of the charter, `--detach` returns once laid, neither |
| `bin/day_ships.py` | the daily report's join: a landing's ship and step from the Course docs, a finished ship's card, and what no ship claims sorted into fixes, upkeep and orphans. The report holds the fleet's own work alone: in a repo shared with other people a pull request is ours by its author, the registry's `owner_account` or `machine_account` (`gh_prs.ours`); their merges are a count, and ours still waiting for a merge a list of its own (`sent`) |
| `bin/day_brief.py` | the daily report's summary and resource numbers: a detached job (`run`) asks plumb's `day-resources` and a model for each day's words (about nine calls a day), the board's pass only reads what is kept |
| `bin/gh_prs.py` | one `gh pr list`, by the origin's own name, so a fork's clone reads the fork and not its parent |
| `bin/day_figures.py` | a finished ship's pictures for the daily report: its doc's own figure, its prototype's screen or its diagram, and a goal's numbers where they compare |
| `bin/dayview.py` | the Reports view's Day report: reads plumb's `day-report` folder on this Mac (usage-report's rendering Mac writes it), shows a day only while day-report's page still lists it and the fence and guarded list read as when it was written, and says why a day is unread |
| `bin/charterlib.py` | the charter, both sides. The yard's pass and rung: every tick on a yard, one `hail --kind report --when idle` summary per session chartering an open unguarded ship whose report changed since the last one sent (`report_pass`), a last `--kind event` when a ship ends, then the leave, and a leave when hail logs a mailbox charterer ended or lapsed; expired queued reports retry without lapse evidence; the `charterer` rung of `notify.question` (`ask_hail`: `PLAN: <question> …`, `--about` the doc and item; `settled_hail`). The charterer's side: `regatta helm charter PLAN…`, `--renew`, `--release`, `--status`, and `--answer` (below); the charterer's host poll renews non-mailbox charters while its local harness sees the session live, without waking it |
| `bin/digestlib.py` | the run-end digest (framework overhead S3): each tick writes one digest per skippered run that ended — outcome, the PR and its state, the check, the review loop's rounds, what is owed and by whom — into its ship (a task event the board's card shows) and `digests.jsonl`, and hails the skipper (`hail --kind report --when idle`) only where a decision is owed that no relay carried |
| `bin/stalls.py`, `bin/stalls_tick.py`, `bin/classify_tick.py` (the classifier of a stall the rules cannot tell) | the tick: finds unattended runs that stopped without their closing line (S1–S7, skipping ended or gone records of any class whose branches already landed, and unclosed S3 records older than `helm/s3-max-age-h` / `$STALLS_S3_MAX_AGE_H`, default 48 h, which the board counts apart from its old stalls (`stalls_aged`); an S3 with a closing line or open asks is still raised), and a start path whose canary beat fails (`start path dead`), retries a step at most twice, raises the rest to the skipper or the owner. It runs on the laptop and on each scope's yard, every host judging its own runs; on a yard a raised stall, a step waiting on the owner and a question unanswered 15 minutes go out by the stall road — one row in `escalations.jsonl` per rung of the notify ladder (below), the github-issue rung one issue in the config's `helm/logbook-repo` (mentioning `helm/mention` only for the owner's classes and unclassed titles by lighthouse's `issue_classes.py`, silent without quiet-hour hold for machine classes), closed when it clears, and with no wait once two passes in a row read its question answered. A yard's tick ends by pinging the dead-man's switch (`deadman ping`, lighthouse), `--braked` while the studio brake holds, `--fail` after three passes in a row Orca did not answer where a ship has an Orca Run; its passes leave the ping 40 s of the kill time; under the brake it reads no Orca and starts or stops no skipper, and the time the brake held is never charged to a skipper's clocks |
| `bin/ask`, `bin/asklib.py` | asks: an unattended run never prompts; it writes the question as a D-item and `ask relay` sends it to its skipper (Talk, SendMessage, a file, or git: an empty commit with `Ask-Skipper:`, which the skipper's host's poll hails via `hail --json`, retrying unreachable hails for three days); with no live skipper or no road to one, a run's item keel would stand stands at once on keel's road (`keel stand --now`) and the run goes on, unless its scope's skipper on the yard or its leased ship's next holder hears it, and any other waits for the owner; a dispatched run ends a minute after its RELAYED line (keeping its queue entry in state `relayed`), and `ask answer --branch` stores an open repo's answer in the fleet answer store (`dispatch --resume-entry --answer`) or keeps a guarded/confidential repo's as a pending row where the doc is (`--resume-entry --on here`), resuming the branch's entry with its attributes intact (refusals for now wait in `resume-outbox.jsonl` for `ask poll` to retry up to three days), and at the fresh run's fire `ask stored` writes waiting rows into the worktree for `ask apply` to commit, each row on its own, its outcome with `--json` and a row refused for good dropped from the store (`ask pend` writes a no-home host's row); `ask answer`, `listen`, `apply`, `stored`, `pend`, and `ask poll`, the 5-minute bell |
| `bin/main_check.py` | the laptop's ordinary `ask poll` reads each cloned repository with a scheduled `check.yml`: main's newest completed scheduled run, its attempt's jobs and named nightly suite steps. A red or cut run gives one `main-red` Decide card and one `bug` issue in `helm/logbook-repo`, with the failed/unfinished suites and run link, no mention. Later red nights update that issue; success closes it. API faults retain the finding; the first unanswered call ends the pass; an issue write is tried, then retried once per run, and the card says when it stops; a deleted or transferred issue is filed again and a hand-closed one reopened by the next red; a repository the poll no longer reads (gone from its list, or its schedule removed) has its issue closed and its row dropped; a torn cache is one `cache unreadable` card; the board reads only `ASK_CACHE_DIR/main-check.json`, with no GitHub call. Guarded repositories and unread guards are skipped; sessions, unattended builders, dry polls, explicit `--repos` and other hosts never send these issues |
| `bin/doc_pages.py` | where each doc's spacesheep page is: the board host's `ask poll`, at most every 10 minutes, reads each peer's keel pins over ssh (`asklib.peer_hosts()`; each pin's key, address, space and time, no word of a doc) into `ASK_CACHE_DIR/doc-pages.json`, and a render joins them with this host's. A card, a doc group, a memo, a lookout card and a doc ship link the doc's page whichever host deployed it; a doc whose own branch has none links the page last deployed from another branch, worded "Page" and naming that branch (a Save there answers that branch's doc); GitHub stands only for a doc no host deployed |
| `bin/doc_watch.py` | the doc watch (confidential-doc-watch): every host's ordinary `ask poll`, at most every half hour, reads keel's `sheep watch --json` (`get_space`, and `list_teams` before a page reads gone) into `ASK_CACHE_DIR/doc-watch.json`: each confidential scope's page keel pins here and who may open it now. The board host's poll reads each peer's cache too (`stalls.peers()`, over ssh as the lookout's cards come), so a page pinned on another Mac or a yard is a card on the board; a peer that does not answer keeps its pages as last read. A page open beyond its Team (public, open, signed in, listed; a domain where get_space's answer names one) is one guarded Decide card naming doc, page, audience and since when, the notify ladder's lowest rung (the board alone: no issue, no phone; the shared board shows its placeholder, the scope's document the page). `regatta helm doc-watch` lists (`--all`, `--json`), reads now (`poll`), `silence <page> [--for 2h|3d|1w]` (a span, or for good), `hide <page>` (off the board and the list) and `unsilence <page>`; both survive restarts and are spent by the first read of another audience, which raises it again (a later return to the old one too). The owner opens a page on purpose: the watch never deploys, shares or deletes. A read failing for a day (this host's, a page whose audience never reads, a peer this host cannot read or whose own poll stopped), or a torn cache, is one card; only the board host keeps a peer's rows, and a peer the peer list stops naming keeps them (and their silences) a week |
| `bin/tug.py` | the dry tug: `helm tug --dry --project SCOPE` (`--peek`: printed alone) gives each step of a scope its next move, its mover and its deadline, one pass a period under the scope's lease on the queue ref, and logs them; it moves nothing. `helm tug --report --since T [--publish --rollout T]` scores that log's week |
| `bin/tug_score.py` | the tug's dry week, scored: one prediction per decision (a job at one lease, until its next action) against the queue's moves log, and a verdict: `pass` from 70% matched, `fail` under 40% or where passes that ran over period fill more than half of any 24 hours, or are every pass of 24 hours with no hole, `repeat` between, `unread` for a week not read whole. Pure: rows in, a dict out; `helm tug --report` hands it its rows |
| `bin/surfaces.py`, `surfaces.schema.json` | which backend each seam takes (relay, render, live, notify, and hail's roads, which wharf-runs' `hail` reads), from `surfaces.json`; the notify ladder (below) |
| `hooks/ask_guard.py` | PreToolUse: denies AskUserQuestion in an unattended run, with the relay instruction; UserPromptSubmit: prints relays queued for the session, a moved notice (hail's `--kind moved`, a line asklib's file road keeps for a gone session's next prompt with `keep`) first under its own header; Notification: a banner for an ask nobody relays |
| `hooks/talk_nudge.py` | SessionStart: tells a session on a Talk host how to listen for the owner's Session-tab messages |
| `vscode/` | the VS Code extension `220labs.regatta`: the board (read from the file helm's poll writes; `helm board` only on its refresh button, or every 30 minutes at most while no board file exists; a title-bar action and a "Board on spacesheep" top row open the published board when `state.json` or `helm/board-url` names one) and the navigator's meetings in their own sidebar, and a box that files an idea (`regatta.idea`); it exports helm's notes on sessions (`RegattaApi`, apiVersion 1) for Sheepfold's rows and reads Sheepfold's session labels, marks and openers when that is installed, each whole without the other. `npm ci && npm run check` there builds the `.vsix`; `tests/check.sh` runs it |

The Idea button (or I key) opens `bin/board_idea.js`'s composer. It keeps one `helm-idea-draft` record in the browser:
the words, and after sending their id, start request, time and receipt. Unconfirmed sends keep the words read-only;
Send again keeps the same envelope, and is not offered for an idea that may be filed. A refusal unlocks the words and the next send gets a new id. Only a receipt
confirming filing clears them; the receipt and its Course link stay in the composer. Start a new idea warns that
the last one may be in Sparks before clearing it. With storage unavailable the page keeps its draft in memory
and says so. Decide shows one line opening an unanswered or refused idea; idea history belongs to the backlog.
The composer reads the configured start word and its time back while typing, in the words as typed. A trailing word
only asks; an unparsed time, or a date already past, asks for no start. Once sent, the receipt line takes its place. This preview leaves the parser and capture rules in charge of the start request.

On a board `helm open` serves, the composer also records (`bin/board_voice.js`), while no words are typed and where the page
may open a microphone. The page writes a 16 kHz mono WAV, five minutes at most, and File it posts it to this machine's
`/idea-audio`: the board's Origin and token, 10 MB at most, a whole WAV or nothing. The server files it with
`sparks drop --audio`, and whisper reads its words at Sparks' next pass, so the receipt says `kept` and a start word said
in it is stamped spoken and counted from when it was said, not when it was sent. Closing the composer stops the recording and keeps it. The sound lives in the page's memory alone:
a reload loses one not yet filed, which the browser asks about first. The board on spacesheep and VS Code's Simple Browser
offer no Record. A recording's capture proof has a road of its own, `board recording (signed)`, bound to the upload's digest.

Backlog includes the configured logbook's open bugs as `bug:<Key>`, fenced by the head's `Repo`.
Rows link to the issue and show the desk's verdict and waiting reason. The desk's local
`ops-verdicts.jsonl` supplies the verdict; an unavailable log says unread. Lighthouse absent skips
this source with a note. A bug is takeable only with its `ops:takeable` label, which a desk verdict may veto
but never stands in for; pending confirmations, cap refusals and failed attempts stay visible, and the
Course doc asks no word for a bug bar two: the release of a hold already on one, and the approve of a bug
outside the unattended class that your approve may start (the issue loop's S19, below).
A bug labelled `held` (or `imported`) starts on that approve alone, even beside an `ops:takeable`; a latent one (class B,
or labelled `latent`) is blocked and asked nothing: it only rides on a fix of its file (below).
A bug naming no registered repo is counted on the source's state. Size estimates use 20, 100,
400 and 1,081 lines for xs, s, m and l respectively, as assumptions; a bug's cost is the landed fix's, whatever its size (below). Issue briefs and `ops:auto`
fix pull requests mark existing work at sea; an `Issue:` line counts only qualified (`owner/name#N`, a key),
never a bare `#N`. This source starts nothing.

Decide's Open feedback box saves comments about the whole document, independently of decision answers.
Save appends them under the doc's Open feedback through keel, with the owner's name and date. A live session
holding the worktree takes feedback through `ask apply`; pending feedback holds landing until committed. Feedback apply
must drop (its doc gone) is kept whole in the git dir's `claude/feedback-dropped.jsonl`.

Blueprints use `steps:`; tasks in `plan.json` use `step`, set by `helm task --step ID`.
Legacy `blocks:` blueprints, `block` task fields and `--block` command lines remain readable.
A blueprint containing both list keys is refused. Store reads retain the old API aliases;
new writes use the step names.
Edits through legacy aliases are reconciled on save. `helm send` asks the yard's helm whether it
reads `steps:` (`send --status --step`) and, when it is older, asks for a regatta pull there before seeding.

Mail accounts with waiting drafts or contact proposals show one card in the owner's column,
with the account id, rig and both counts. Comms supplies `card.json` summaries; the board reads
no mail or thread refs and sends nothing. Two refreshed zero counts remove the card. Confidential accounts on this host's
berths use the board's guarded placeholder and salted identity, with no account name or scope
in shared JSON or HTML. Without comms, the board names the skipped source on stderr.

The lander pass reads completed build loops even when no finish ever wrote an `autofinished` line. With the
relaunch gate and tick armed, it starts `autofinish-run --by lander --road done` for a full loop on the current
tip, with no open findings and either a transient held end or no end after its run died. Queue claims must be
gone everywhere before it starts, and the build's session must not be live on either host. It takes only what the
build's own hand-over would have handed to dispatch: a `default` branch on a Mac whose landing switch is on, or a
fix round; a yolo or dnd branch lands by its mode's launch. The road rechecks those facts and spends at most one
start per tip; mode `ask`, owner holds and the existing landing gates still hold it. Dry and disarmed ticks start
nothing.

A live waiting or idle build whose current main-chain turn ended on a synthetic/API-error usage-limit
stop is a limit card, before the prompt and warm-idle rules. For 5-hour, weekly and session limits,
its tick waits for dispatch to end the process and requeue it while its watcher lives, and raises a stop
dispatch has not ended 30 minutes after the stop row's own time. Other limits, including per-model and bare limits, are raised
to the owner, live or ended: Helm starts no replacement for them, before or after dispatch ends the process.
A stop is judged by its first line, as the adapter and dispatch read it. The adapter's bounded
transcript read clears this terminal-stop fact on a new prompt or assistant activity. The last reply's
words and API-error flag alone cannot prove that a live waiting session is still stopped on that turn.

Parked queue jobs are answered by a person with
`ask answer queue:QID retry|cancel|brief --job JOB --park-at TIME --lease-n N --from NAME`.
The issue supplies the job, park timestamp and lease number. Retry starts a fresh budget while
retaining the job and its history; cancel records its proof. For `brief`, publish the changed
brief for the same branch topic first: dispatch reads its newest committed brief. A built park
keeps its landing/rebuild roads, and a finish has no build brief. Unattended answers and answers
to an older job or park are refused. The tick retries only branches the queue no longer holds.

The Engine room's queue digest shows the last 24 hours of puts and completions, the built jobs whose
landing nobody put yet, the landings that wait for their merge and the parked jobs now, and eaten zero only with a fresh, readable, non-cached audit verdict. Its health read uses this
host's last queue fetch. Audit incidents stay open until the owner closes them; a finding can
age out of the log without being repaired.

## spacesheep plans

Helm works with no spacesheep at all and uses what a paid plan adds (facts from spacesheep.dev/plans
and the CLI 1.31.0's source, read 2026-10-24; the plan is read by `spacesheep talk status`, cached an
hour in the core's `sheep/plan.json`, which cannot tell Pro from Max):

| Plan | What helm does |
| --- | --- |
| none (no CLI) | the board and each ship's page are local files (`regatta helm board` writes the board's and `--open` serves it on 127.0.0.1, where a decision's whole doc opens in place; `regatta helm open` serves a ship's); asks relay by SendMessage or the file backend on this Mac; Talk says "no spacesheep on this Mac" and is skipped |
| Free | the board and ship pages deploy, each publish logged in the core's `sheep/deploys.jsonl` beside keel's; above 75 % of this Mac's part of the 400-a-day cap (300 on one machine, 150 on two; the count is `sheep/machines` in the config dir, else the hosts `lighthouse/hosts` lists, else 1) they stop redeploying, the board's last deploy saying so (a ship page holds without it); a refusal for the cap from the server pauses them the same way until its retry, so keel's answer pages keep the rest; Talk relays answer "Talk needs spacesheep Pro" and the next backend takes the ask; the SessionStart nudge says nothing while the plan read is under an hour old |
| Pro | the same with a 2,000-a-day cap (750 a Mac before the pause); Talk relays to a skipper on any Mac, and sessions on the `helm/talk-hosts` Macs are told to listen |
| Max | Pro plus Streams: `helm.live stream` with a `spacesheep stream plans/<id>` process keeps a ship's page live with no redeploys. A refused stream (`plan_required`) keeps its process running, so helm also checks the server's list and redeploys while the stream is absent or silent for 2 minutes |

The count is this Mac's; the cap is the account's, and deploys from other tools are not counted.

## The notify ladder

`helm/skipper-wake` is a live limit in the `overhead` group. Its default, `on-change`, sends a charter
status only when the ship's report changes. `5min` also sends an unchanged status after five minutes;
`off` suppresses charter statuses, including ones already queued on Talk. Questions, answers, settled
events and decision-bearing digests keep their own roads. `regatta helm limit skipper-wake` is the
trial reader. The yard's dial decides what its charter pass sends, and a listener's own Mac's `off`
suppresses what reaches it: set it with `--all`. Under `off` the yard hails no charterer, so a mailbox
charterer whose session ended stands until the ship's next question reads its end, or the ship ends. A
listener acknowledges a REPORT once its ship holds it, by the Talk id confirmed by
the CLI, so a quiet link waits for new traffic. An older CLI that cannot confirm that id retains
the replay backoff. A shell listening on another session's id acknowledges nothing.

An ask outlives its skipper. A relay without a ship keeps a standing record in the ship store;
a typed session's existing ships keep theirs. When no skipper is live, or a remote skipper's
registry cannot be read, the question appears in the owner's board column immediately, unless it is a run's own ask
that keel would stand: that one stands at once (`ask relay`, above). An armed
tick where the record is stored mentions the owner through the logbook road after 15 minutes unanswered,
subject to the notify ladder's longer delays, quiet hours and cap. A live remote read during the
hold leaves the ask with its skipper; an answer withdraws the ask and closes its issue after two
answered passes. No replacement session is started for these records.
Workers with local unleased records run an asks-only tick from their five-minute poll, under the
existing per-host arming and privacy guards. That pass judges or starts no runs, ships or skippers.
A successful liveness read restarts the unread hold; a later failed remote read gets a full 15 minutes.
After a worktree's writer exits, a newer cached branch answer can settle its standing ask. Cleanup
archives and locally proved landings also count, with the question's content and commit lineage checked;
local edits and a live writer keep their own doc authoritative. Leased ships retain their lease's road,
including questions re-hailed to a replacement skipper.

A dispatched run has no skipper unless its dispatch asked for one (`dispatch --skipper`): its put names its ship and
its scope (`DISPATCH_SCOPE`), and that scope's skipper on the yard hears it. An ask its own relay found no skipper for
is taken by the tick at once: relayed to the scope's skipper live on the run's host, or noted in the yard's moved store,
which starts the skipper there and relays once it is live. One no skipper took within 30 minutes of that note is
raised to the owner; an ask in mode `ask` stays the owner's card.

Typed dispatches use the fleet queue, or direct scheduling where no queue home is configured. The yard's
net adopts their ships after the put. `helm send --handoff` is retired; explicit blueprint sends and
`--text` still lay ships, and wharf keeps starting the steps of ships already laid.

Which channel pings when is the owner's, in `surfaces.json`'s `notify` seam: a ladder per kind of message
(`update`, `question`, `stall`), each rung a channel with `after` (from the message's first moment) and an
optional `when: present`, plus quiet hours (in `quiet.tz`, an IANA zone, else the yard's own local time) and an hourly cap on
what reaches a phone. A `quiet` or `cap` that is there and does not read holds every phone rung until it does.

```json
"notify": {
  "question": [{"via": "charterer"}, {"via": "github-issue", "after": "10m"}],
  "stall":    [{"via": "github-issue", "after": "10m"}],
  "quiet":    {"hours": "22:00-07:00", "except": ["stall"]},
  "cap":      {"per_hour": 6}
}
```

A rung fires once per message while it is unanswered, one rung per channel; an answer (or a step that no
longer waits on the owner) withdraws the rest and closes the issue on the second pass in a row that reads it answered (one misread never closes it). Each firing is a row in the yard's `escalations.jsonl`. A kind with no ladder behaves as
before it: the host's `notify.<host>` row is read as one rung, sent as before (its backends in order, the first
that delivers), and a question's is `charterer` then that rung. Quiet hours and the cap hold the
comments of an issue that mentions, a close's included, and never a machine's silent card; a seam that does
not read holds every rung and is carded on the board. A host row
that names `github-issue` is held whole by quiet hours and the cap, its banner too, as `notice()` may fall
through to an issue that mentions (a machine's stall files silent, so its banner may ring at night). Write a
ladder, `quiet` or `cap` into the shared file only once every host runs this
version: an older `ask backends` cannot print a ladder (an older stall road reads only the host rows, and is
unaffected). The channels: `github-issue`, `banner` and `charterer` (a `hail` to each session chartering the question's ship) deliver
today; `vscode-question`, `claude-app`, `orca-app`, `telegram` and `spacesheep-app` are accepted and say why they have
no road yet.
`ask backends` prints the seam and any problem with it.

## Charters, and answering where the owner is

A session that sends a ship (`helm send`, unless `--detach` or `--listen`) or names one
(`regatta helm charter PLAN…`) is its *charterer*: the yard's tick hails it one `HAIL report` when a ship's report
changes, and every 5 minutes under `helm/skipper-wake` `5min` (none while it is `off`), by the socket, mailbox, Talk or
file road, whichever reaches its Mac; its questions for the owner as `HAIL ask`, their settling as a `HAIL event`,
and the ship's end as a last event, whatever the dial says. A hail is data, never the owner's word. The charterer
renews on each wake (`helm charter --renew`; the mailbox road reads its end, the others lapse after 15 minutes
unrenewed, and its own host's `ask poll` renews them while the harness sees the session live) and leaves with
`--release`.

No channel waits on another, and the first answer wins. The board, the course page, an answered issue and the
charterer all write the one place an answer lives, the item's `➤ Answer:` in the doc on the run's branch. From the
charterer's chat:

```
regatta helm charter --answer PLAN DOC Dn "<the owner's words>"
```

It runs `ask answer … --from <owner> --source "<owner>, chat" --plan PLAN` on the yard over ssh, with the relay's
own road back, so the run's own branch takes the commit and no second Mac writes it. Refused (exit 6): an
unattended caller (every marker, on the charterer's Mac before any ssh call); text that does not match a complete
message the owner typed in this session's transcript on this Mac (a fragment may omit a negation or condition;
a hail, tool output or paraphrase never answers); and, on the yard, an item already answered — by the ship's record
or in the doc, or waiting in the yard's resume outbox for a run — naming who answered and where. An accepted
charter or board answer also reserves the item while pending in a held worktree, so a later answer cannot replace
it before apply. A page Save made before that answer keeps git's (keel's take-in). Not yet held: a chat answer
handed to a fresh run lives only in the answer store until that run commits it, and the board's and page's drains
do not read the store, so a Save in that window can still win. Once the doc reads answered, the
stall road withdraws the ladder: the issue closes, or never opens, and each charterer hears it is settled.
The board names each ship's charterers (`<session>@<Mac>`, counted only for a guarded ship) and, on a question's
card, the rungs that have fired for it (`pinged: charterer, github-issue #N`).

`regatta helm charter --notify-probe [--json]` reports the local gates for the two
channels of charterer S7 without sending a message or recording a rung as fired. `vscode-question` needs
an attended Claude Code session in VS Code (its terminal's `TERM_PROGRAM=vscode`, or the side
panel's `CLAUDE_CODE_ENTRYPOINT=claude-vscode` where `TERM_PROGRAM` is empty; a panel in a VS Code
started with `code` from another terminal carries that terminal's name and is held) and a fresh
local window sample with both focus and activity. The Regatta extension writes those samples
every 15 seconds and on window-state changes, under `state/helm/presence/` in the regatta
config dir. Samples expire after 45 seconds; future, unreadable and malformed samples
establish no presence. Remote extension hosts publish none. `claude-app` needs the session's
config dir to match the account registry's one explicit primary Claude row; unreadable or
ambiguous registries hold it. Both gates hold every caller Claude Code does not mark attended
(`CLAUDE_CODE_SESSION_ATTENDED=1`): a `claude -p` one, which carries 0, and one with no marker at all; and
every caller an unattended marker names, such as a dispatched run, which carries 1.

Neither gate proves a tool exists or that a phone received anything. The `claude-app`
rung's call is Claude Code's `PushNotification` (the owner's pick, 2026-12-21); its
`not sent` result is no firing. An attended primary session must still observe a push
reach the phone, with Remote Control and mobile notifications on, before either sender
is wired into the ladder. Until that live probe (S8) is complete, both channels retain
their no-road behavior; quiet hours, the hourly cap and withdrawal continue to apply to
the existing channels.

## The board's state files

`helm act` keeps what it drained (`drained`), the snoozes and dones (`later`) and the receipts in `board-state.json` in
the board's cache, with a copy of the first two beside the persistent action log, `actions.drained.json` and
`actions.later.json`. A drain reads all three before it writes or acts. One that is torn or malformed stops the whole
pass, hails, holds, landings and Engine verbs included, since drained ids read as none would send every press in the
log again. `helm act --drain` and the ask poll's line then name the file (`board state unread: …; nothing drained`), and
the file is left as it is. A press sent from `helm open`'s page meanwhile is answered with that reason. A cache that is gone is read from the two copies, which must both be there.

To mend it, restore the file named. A torn `board-state.json` may also be moved aside: the next drain takes the two
copies, and only the receipts are lost. On a host with one board cache, a torn copy may be moved aside while
`board-state.json` still reads; with a second cache (`PLAN_CACHE_DIR`), first rebuild the drained copy from every cache's
`drained`. A host that never drained anything may lack `actions.drained.json` alone: write `{}` there. Never remove all
three, which drains the whole log again. The presses that waited run at the first drain after the mend, whatever their age;
an idea waits 16 minutes and is then filed without its token capture proof, unless it is sent again under the same id.

`actions.counted.jsonl` keeps the shared board's drained backlog answers for `helm act --stats` and the day report alone:
no drain reads it, and losing it costs counts, never an answer.

`actions.idea-proofs.json` holds one signed record per idea (`idea_capture.py`): what was filed, by which road, and
whether a verified press stood behind it (road `board (signed)`), or an act from the editor's text box in a focused
local window (road `editor (attended)`; plain `editor` for any other act), or a verified recording (road `board recording
(signed)`, whose `text_sha256` is the upload's digest). `actions.idea-proof-key` is its key and `.idea-proofs.initialized` makes a
missing file a loss. While one does not read, every idea is refused and nothing is filed. Restore the file named, then
say the idea again under a new id.

`actions.inbox.json` is the inbox (`board_inbox.py`): how far each source was read (with optional per-source prefix
digests against log truncation), the work still owed and the ids that are settled, in one file replaced whole. Its
`.initialized` marker makes a missing file a loss. `board_input.py` checks and syncs persistent signed appends before
`POST /action` succeeds (marking `actions.initialized`), snapshots persistent and cache logs through complete newline
boundaries, and classifies signed and room envelopes before filtering, all of it in each `act_drain` (idea-start S25). `board_room.py`
reads the board's room from its oldest event and saves the events that follow on from the saved position. Where a read that
came to the room's end shows a hole, a reset or anything else it cannot place, it reads the room again: a loss both reads
show is recorded as a gap and passed, a reset closes the old source and opens a new one, and where the two disagree it saves
nothing further and says so. An outstanding gap blocks the pass's `ok` until a person settles it: no yes on the
backlog is saved until then, while a stop still is. A yes committed on this host before the upgrade and never pushed goes
out with the next Save, a stop's included.

The first drain on a host that had none writes the inbox and freezes in it what the board had drained before. An old answer
on the backlog goes to its writer once more, so that no stop is lost, but no page is saved for it again. Its saved receipt and
the drain's lines name each question such a stop holds: answer it again if the idea should go on. A stop the page had taken in
already keeps the receipt it has. A duplicate acknowledgement names it only where the writer confirms the stop still stands, and
the row stays owed while the writer does not say. An old diverged refusal taken again by another cache whose
inbox already settled it asks for the answer again, instead of waiting as sent.

The page sends each waiting answer again with its next Save, under that Save's time: the same words under the same id are one
answer, and the first one's row stands. Other words under the id are a conflict a person settles. A backlog answer from a viewer
who is not the owner gets a refused receipt once and no drained mark, so the owner's own answer under that id still counts, and
takes that receipt away while it waits. A waiting backlog answer has a `retry` receipt that says what it waits on. For an answer
from the board's room, which every host reads, a wait on the inbox, the backlog host or a run of the branch stays on the host that
waits, since another may have saved the answer already; one on the branch's own git is shown to all. A deploy builds its files in a
folder of its own, so this host's board keeps such a wait and the shared page never holds it. Each drain
returns `complete`, `blocked`, `pending_stops` and the `proof` they come from (idea-start S26). A
commit that never left this host is dropped, and the branch is origin's again, once origin holds each of its answers or the board
refused them as conflicting; never while a worktree has the branch out or is in the middle of a rebase of it.

`board_origins.collect(attempt)` (idea-start S27) gives the backlog host a fresh proof from every configured origin.
Before admission can use it, each host needs the same private `helm/board-origins` JSON declaration, for example
`{"version":1,"complete":true,"hosts":["buildbox","laptop"]}`. The sorted, unique host list must include every host
that serves signed board input or reads an assigned room, nodes and offline hosts included. `complete: true` is the
operator's declaration that this inventory is whole; the Macs' `lighthouse/hosts` alone cannot establish that. The
collector also requires every configured Mac and fleet SSH host to be listed. Missing, unread or inconsistent membership
blocks. Deployment must update this inventory before adding a serving host. No live configuration is changed by S27.
To retire a host: stop its signed servers, remove it on every host from the declaration and from `lighthouse/hosts`,
`regatta/fleet-ssh` and `wharf-runs/ssh` (its saved ssh alias still reaches it for the last proof), run one complete
`collect` with its room still bound, and only then detach its room. A host that stays in one of those lists stays a
declared origin: a declaration without it is refused (`board origins uncovered`). Detached first, it can never give the last proof it owes (`board
room binding lost`). The complete declaration vouches that a removed host no longer serves input; its old durable work
still requires a fresh complete proof below.

The collector uses configured fleet SSH aliases first. Each peer runs only its own bounded backlog drain, with a new
request id per collection. No cached success or recursive collection counts. A peer without the document's checkout may
refuse its local Save only after a fresh, bound writer reply proves a recorded stop or an event already recorded there;
an unrecorded signed yes still waits; a room's yes or answer with no words, which grants nothing, ends there as forwarded.
`actions.origins.json` and its `.initialized` marker remember required hosts beside the
persistent action log. A removed host remains required until its fresh complete proof arrives. Restore a lost or torn
history; deleting it cannot excuse that host. It also keeps the ssh alias each host had, so one whose config line is gone
is still asked for that last proof; a host that never answers again has no way out yet, and S10 owes an attended one. A
vendor builder's row (a name with one of the core's reserved endings, or `<user>@localhost`) is no origin. A repo registry that does not read proves no
missing checkout, so its answers wait. No action outside the backlog runs through this road.

S10 must call `collect` outside starter and Course locks before seeding and before granting, and call `recheck` with the
current attempt and request id under starter then Course locks after pulling Saves. It compares the roster, local inbox
revision and positions, strict Course revision and monotone `stop_sequence` from disk without contacting peers. The
sequence covers stop ledgers, recorded input ids and releases; identical saves leave it alone. Any changed binding or
incomplete proof requires another collection outside both locks. The Course revision validates the whole state first,
then excludes only number leases' `seen` timestamps, so refreshing an unchanged selection keeps the proof valid.
Idea rows' consumed event ids, lease identities, actions, options and proposal bindings remain covered.
These functions enable no starts in S27.

An inbox that is torn, or gone while its marker stands, stops the whole pass (`board inbox unread: …; nothing drained`).
Restore `actions.inbox.json` from a backup. Never remove the marker to get past it: the next drain would then take every
answer the board has drained as one from before the upgrade, and lose what was still owed.

`regatta helm inbox [--json]`, on the host whose inbox it is, lists what no drain can recover (idea-start S28): a lost range
of the room, an input that did not read, and an answer whose number names nothing at the backlog's writer. Each line gives
the record's key, reason, road and position, none of its words, and whether the backlog's writer would let it be settled now. A list writes nothing and does not read the room.
`regatta helm inbox --settle KEY --why "<one line>"` closes one. It refuses an unattended caller, grants nothing and lifts no
stop, and saves who, when, why and the covered positions with the record's end in one replacement. First it asks the
backlog host's Course state, over `deliver`'s road:

| Record | Closed only when |
| --- | --- |
| an answer to a number | the writer knows no such number, or the answer was given on another page. Any other is the next drain's to deliver |
| an input that did not read, or an id used twice | a stop of the owner's stands on every idea it may name; the refusal prints the `helm backlog hold` line for each that lacks one, for the backlog host. Every question it names counts, and every number (`D4`, `#4`) and note key in its words. Only ideas are guarded: the list says where it names an item of another kind. Only the forms the board, its room and its logs write are read. Where the input is torn, gives a name twice, or holds a field, a value, a page or a question that is not one of those, or a note key the writer does not know, or where it was cut short and its log line is gone or is no text, every idea counts |
| a lost range of the room | the writer's state reads, and the room, read to the place this host has reached or past it, shows no event of that range again. An empty or shorter room proves nothing: run it after the room's next event. A room this host was bound to before another one is not asked |

A board moved to a different room leaves an open-ended lost-tail record on the old room (S27), including when that room
had been empty. Repeated drains keep the same record. The attended settlement above covers that tail alone and retains
earlier pending work; it allows a new room's proof to complete without treating the abandoned room as empty. Until it is
settled it holds every yes on the backlog on that host, as any lost range does. On each host whose board moved rooms,
earlier moves included, run `helm inbox` there once, a day or more after its first drain on this version: the record closes
no room before that. `actions.rooms.json`, beside the inbox, names the cache roots that drain here and
the last event read in each closed room: a room another recorded root is still bound to stays open, and a room come back to
goes on from that event where it still shows it. A root is recorded at its first drain on this version, so drain once in
each cache root in use within the first day: the room of one that has not drained by then may be closed, and its tail then
needs the settlement above. Where the file does not read, has stood for less than a day, or has not recorded
drains on two different days before this pass, no room is closed. The first drain after idle days records its day before
another pass can close a room. An older rooms record with no drain days starts this wait afresh. Nor is any room closed
while a recorded cache root stands without its room's pin (`overview-space.txt`) and no `helm/board-space` stands in for it:
put the pin back, or remove a cache folder no longer used. Restore a lost or torn `actions.rooms.json` from a backup,
as the inbox: without it a moved room stays uncovered.

It exits 0 when settled (or settled before, which changes nothing), 3 when refused, 4 when it could not tell or the write is
not known to be saved: run it again. A backlog host that never published its Course page could not tell. Nor can a host
that lost its room's name (`board room binding lost`), which is no record to settle: put `helm/board-space` or the pin back.

## Backlog

`regatta helm backlog [--repo DIR]… [--scope SCOPE] [--json]` reads the registry's repositories
(or the named checkouts), every Markdown action plan through keel, TODO items through `todo-md`,
soundings, and optional Evolve/tidy JSON. It folds explicit item-key citations and marks work at sea
from local and cached origin branches, pickup seeds, queue topics and open PR briefs. It fetches
no git refs. Missing peers and unread sources are reported; a torn registry fences the whole read.
The shared export also follows Helm's guarded-repository policy; unread guards suppress it.
Document locations and their enclosing directories, including resolved symlinks, are fenced
before their text is read. Their item counts remain unknown when the source cannot be read.
Confidential items are counted without units; all kept strings are scrubbed. A scoped confidential
read runs only inside that scope, on every host, and is never used by the shared board; an open
scope's read follows the guarded policy as the shared export does.

The nine `helm/backlog-*` live limits are declared in `limits`; `helm backlog --limit NAME` is
their trial reader. The first read seeds `state/helm/backlog-priors.json` in the config dir from
the measured tier medians (635/1,081 lines), fixed cost and per-line rate. The JSON names hours
and week points as assumptions; asks during a build stay unmeasured. Calibration is a later step.
Each read first takes trim's Size block (`trim report --night --json` over `aurora/trim-repos`, else the
core's checkout); a stored calibration trim's is not newer than stands. With no trim table, `sources.sizes`
says why and costs use the stored calibration or the linear prior; a band or arm with fewer than five priced
landings prices from the linear prior, which that estimate's own `basis` names. Each estimate names its size
band, wall and slot hours, the 2x hold, real money (list price only), a vendor arm's tokens and a basis per figure.
The read-only preview includes the Course pass's accepted words and starts nothing, even with
`backlog-arm` on. Sailing next previews the estimate envelope; the starter (below) judges the live
budgets and the guards. The Course link reads `state/helm/backlog-course.json`'s
`url` when published; until then it names the pending `docs/backlog/backlog.md`. Every board answer
button stays disabled.

Ideas from `sparks acts` carry generated proposal fields, estimates and opaque keys on every shared surface;
the note title, words, slug and path stay local. Guarded homes display as guarded. Their Course action is Go,
another generated way, hold or kill, bound to the offered proposal. Stamped ideas are asked immediately;
ordinary ideas use the weekly ask allowance and become held after seven unanswered days. Start-state lines
are advisory: the starter still verifies the word and reserves the budget before starting anything.

`backlog_idea_brief.prepare(item, choice)` makes the private brief a later step seeds; it starts nothing. The backlog
pass calls it through `eligibility(item)`, one `sparks acts --key` for each plain memo or editor idea with a parsed start word, to say on its
card why it asks. It reads the note again by key (`sparks acts --key`), refuses one that does not read back as it was offered, judges the home,
its checkout, the fences and the public-repo lists afresh, takes out the start words, and quotes the rest as
data under pickup's caps. A clipped quote says so, as does one that lost a start word, a fenced name
reads `<scope>`, and the note's `## Your notes` part is never quoted. A build of 300 lines or more takes `sr-worker`, any other way `worker`. The run stops before each act that
stays with the owner and ends with a `Yours:` line for it. Ways that need a sounding are refused.

`backlog_attempt.py` is one idea's start, split at each write outside the host; nothing calls it yet. `begin` keeps the
attempt on the idea's row (its own topic, the way's own price and size, the brief's digest) before anything is seeded.
`seed` runs `pickup seed --no-start` and binds the branch and tip git shows for that topic. `send` keeps the queue's
single-use grant, then runs `dispatch --queue-only`. `settle` reads the queue's receipt: an admission binds the job, and an
attempt nobody took is closed there, which gives the charge back and keeps a tapped choice for another attempt. A reply of
pickup or dispatch is never believed, so a lost one and a crash are one case. A worktree, a second commit, a pull request or
another copy of the seed, or an origin, GitHub or queue that does not answer, leaves the attempt and its charge as they are.

`regatta helm backlog publish [--only note-KEY]… [--course-repo DIR] [--repo DIR]…` runs the Course pass explicitly.
Each optional opaque idea key requests its card immediately while preserving the existing Course items; the first
publish, which picks the Course's repo, takes none.
It owns `docs/backlog/backlog.md` on `claude/<host>/<date>-backlog`, created from local main with
no worktree; it refuses a checked-out Course branch. Each pass first pulls its page's Saves through
`keel sheep pull --write --plumb`, reads the answer-changing commits, rewrites the Course blob by
git plumbing, publishes with `keel sheep`, and pushes only that branch. A failed pull holds the
rewrite. The branch stays in mode `ask`; the rolling folder is excluded from autofinish, and its
doc has no Action plan for the lookout to seed. A pass whose rewrite equals the branch tip commits,
pushes and deploys nothing while the page shows that tip; after a Save the pull committed it redeploys, uncommitted.
The Course pass opts into one commit per Save, so each word keeps its viewer and an accepted
hold survives a later refused widening word. Other Keel pulls keep their ordinary batch behavior.
Each Save is checked against the action, options and answer meaning on the page commit it names.
An old raise answer cannot become an approval after a pass changes the offer. Valid narrowing
answers in the same Save remain usable. Explicit owner confirmations can accept an unchanged
answer, without attributing unrelated answers echoed from the old page to that owner.
The page's identity is kept in Course state and in the branch's `Routed:` line. Once publication
has begun, unresolved page metadata holds every rewrite until its Saves can be pulled. `keel list`
discovers this published branch without a checkout file, and Helm carries its Course link.

The local Course state (`state/helm/backlog-course.json`, mode 0600) is read and written whole: a truncated file, a
doubled key, a number that is not finite, or a malformed lease, branch or idea row refuses the pass, which takes no word
and starts nothing (a malformed entry among the words or asks is not judged yet). Each save is on disk before it returns, and leaves `backlog-course.initialized` beside it. With that marker there
and the state gone, the pass refuses too: restore the file, or remove the marker to start afresh, which forgets every
hold and kill. Version 2 of the state adds one row per idea (`backlog_rows.py`), found by a digest of its note's
location, so an edited note keeps its stops. The first pass on which the ideas' source answers makes the rows (a note
without a readable proposal gets its row later, and a stop on it waits for that; a source that names no idea at all makes
none while earlier answers wait). It takes the holds and
kills recorded before over first, then a Go or a way where the proposal and the owner's commit on the branch still bear
it out; any other idea is asked again, and a recorded word no idea answers to is named under Refused answers.

An idea's answers are read by `backlog_answers.py`, on every road alike. Only the question's own words or their bare
letters count: go, another offered way, hold or kill. A Go or a way needs the question's current number and an owner
commit. Anything else said in the box holds the idea until the owner releases it: "not now", "A - but later" and the
page's `= recommended` included, on an old page, in a doc that does not parse (bar a question standing in it twice, or one whose title lost its key) or
after the lease ended too; but not a line typed on GitHub under the Answer line that starts with `>` or `#`, or is `---`, which keel reads as an empty box. The same words sent again from a tab left open, once the idea has moved on, are no new stop (bar after a stop the board committed, which is known by its event);
after other words on the same question they are a change of mind, and the last ones stand: words that hold, until the idea is released, or a yes Saved there and refused while a Go stood, from another open tab too (not a yes refused while nothing stood, nor a letter that page already showed, nor a release that counted already: to hold again then, answer the current question); a hold given again after its
release holds the idea until the next page asks afresh, also where an open tab only sent it again. A hold Saved on the page and a
release typed on GitHub within five minutes of each other have no known order, so the hold stands. A release Saved before a commit whose doc does not parse, where an agent has written its own release since, lifts nothing either: it is asked again. Words Saved from an older page, on a question that has
left the page or whose box shows another answer by the time the Save is read, hold the idea too, and go to Open feedback under that question's number, once. A second
choice of the owner's beside a first holds as well, whether or not a pass has read the first (not where it was typed in a doc that does not parse: only a stop is taken there, so answer again once the page is rewritten; until the first pass makes the rows, the last choice stands instead, bar a Save over a commit no pass has read, which holds); a choice of an agent's or a guest's gives way to the owner's. The box shows a standing Go by its letter, and a release question answered with a plain hold keeps its number (the board's hold too), and its box the hold as the doc has it: empty where a release stood there or the doc did not parse (answered with other words, it is asked again under a new number). A stop from a page Save is on disk before keel takes the Save. A hold
typed on the branch and read late holds the idea unless it is more than five minutes older than the owner's last release there; one Saved on
the page counts from when it is pulled, and a release Saved on the page covers no late hold. A kill read late holds the idea however old,
unless a release typed on the branch, or the recorded end of an earlier kill, came ninety days or more after it was given. A stop committed after a release is never older than it, whatever its clock says. Each new question,
release or not, has a new number and an empty box, so an old page's answer grants nothing. Two ideas with one location
stop the pass.

The Course page, `helm backlog --json` and the board show an idea by its row alone (`backlog_answers.show`, idea-start S4):
its state, when, the hold a build would take or the amount reserved or charged, the reason, and how many questions it owes
you. On the backlog host `--json` previews the rows its next pass will save.

| State | Group | Questions owed |
| --- | --- | --- |
| `waiting` or `refused`, no choice stands | Needs your word (Blocked where another guard holds it) | 1 |
| `waiting` for its time, `go`, `refused` and tried again | Ready | 0 |
| `starting`, `started`, a stop on it said too, as pending while starting | At sea | 0 |
| `held`, `ended` | Blocked | 0 |
| `unread`: the row is on another host, does not read, or is of another note text, proposal or start word than the card | Blocked | 0 |

An idea a branch or pull request already names is At sea and owes nothing, whatever its row but `ended` or `unread`.

A copy the board keeps (`backlog-pass.json`, its own build's) is brought to the rows again as it is written and as it is
read (`backlog_course.refresh`), so a pass that ends late never shows a running idea as waiting for Go.

An idea typed in VS Code is judged by its attended record, which stays with its key on the Mac it was typed on. The
backlog host looks in its own store first. With no record there it asks the host the note names, once, for the one record of that
drop: its file name and two digests go over ssh, never a word of the idea (`typed_elsewhere` in `backlog_idea_brief.py`,
`peer_proof` in `idea_capture.py`, idea-start S29). That host verifies the record with its own key and answers what it says of
itself. The name in the note proves nothing: only a host with an alias in `regatta/fleet-ssh` or `wharf-runs/ssh`, or a peer
helm knows, is asked, and the record must name that host. No answer in 15 seconds, or any other answer, leaves the idea
waiting for Go with the reason on its card. A host that no road reaches or that gave no answer is not asked again for a minute
by the same process; one that answered is asked for each idea.

A board answer is to reach the row through `backlog_board.py`'s `board_stop` (idea-start S20), on
the backlog host, before the board acknowledges it. It takes one event: its id, the document it was given on
(`repo@branch:path`), the D-number, the words, whether it was signed and when a host of ours received it. A number on
another document, or from before this state's numbers began, names nothing here. It never grants: a listed yes passes
for the document's commit to judge, a room's as `verify`. Anything else stops the idea, on an old number too, and so does a second signed choice beside a
standing Go or one that waits for its note. The writer's own lease says what a letter means. Once a number has no lease
and is no longer offered, a letter past A stops, and so does one on a number leased before the rows, which may answer
its release card, as an unclear answer. The stop, the event's id and the refusal card are saved together, or the stop
waits in the ledger for a note not yet read. A replay, the same id on the same idea, changes nothing, after a release
too. A plain hold given there on a release question is kept as its answer once its commit is read; a pass before that asks
again under a new number. The reply names the event, the item and the digest of what was read, with one outcome:

| Outcome | What it means |
| --- | --- |
| `applied`, `kept`, `stale`, `duplicate` | on disk: the idea stopped; the stop waits for its note; a release came surely after it (one the idea's row itself took); it was taken before |
| `yes`, `verify`, `silent`, `other` | nothing to stop: a listed yes, a room's yes, no words, another kind of item; the document's own handling is still owed |
| `busy`, `failed`, `away`, `malformed`, `unassigned` | not settled, keep the event: the Course lock is held; the state did not read or save; this is not the backlog host, or its registry or host key does not say so; the event does not read; no idea or item has that number, or it was asked on another document |

`deliver` in the same file (idea-start S24; nothing calls it yet) gives one event to `board_stop` from any host: called
directly where this host is the backlog's, else by the backlog host's own checkout over ssh. The road is the alias
`regatta/fleet-ssh` names for that host, else `wharf-runs/ssh`, and only then a peer helm found by its name. ssh gets
what is left of 30 seconds from the call's start, or of the caller's nearer deadline, once the host is found (git reads slow
enough to pass that alone are not cut short), and the far side ends itself after as long. It sends
the event's fields alone, on ssh's stdin, and passes on nothing the far side says but the outcome. An outcome is taken only from a
whole reply that names this event, its item and its digest. Four outcomes of its own leave the event owed, so the caller
sends the same one again, which stops the idea once:

| Outcome | What it means |
| --- | --- |
| `homeless` | no host is known to be the backlog's: the registry or `aurora/host` does not say |
| `roadless` | no ssh alias reaches the backlog host from here |
| `unanswered` | ssh failed, no answer came in time, or no time was left to ask: the stop may be on disk there or not |
| `unproved` | an answer came that is not this event's whole acknowledgement |

The board's drain commits the Course doc's answers by road (`backlog_road.py`, idea-start S23): signed ones and a room's
never share a commit, and the second reads the branch afresh. Each commit names its road (`Board-Road:`) and, for each
question, the event behind its answer (`Board-Item: D3 <id>`), beside the `Board-Event:` lines every board commit has.
A yes on this doc, a step's sail or approve too, is the owner's from the board only where the commit is signed and ties
that question to one event of its own. A board commit without the whole set, from an older helm too, grants nothing and is
asked again. An answer `ask apply` took from a pending row that an older helm left has none of these lines and reads as a
hand edit. A stop needs none of this. One whose event the idea took already, at the writer or by another commit, is not
taken again after its release. Any other event is a stop of its own, in the same words too. A plain hold on a release
question answers it, from the board as typed: the question keeps its number, and its box the hold.

A room's yes fills its box until the next pass empties it, and its card stays owed on the board. It gives way
(idea-start S32), on an idea and on a step, to the owner's signed answer or page Save and to a stop on either road; the
owner's yes in the same words makes the answer the owner's, though its commit changes no line. A Save of the same words from a page that already
shows them changes nothing and counts for nothing: the next pass asks again. A room's stop that picks
an option stands, bar its hold on a release question, which a later pass lifts by the owner's signed answer there. The
board lists a question answered with a hold no more, so its release is given on the page, by a Save from a page that
shows the hold: one from a page older than the owner's signed hold leaves it and gets a card. No board answer replaces an owner's answer, nor one whose commit does not prove it a room's. Of several
answers to one question in a pass a signed stop stands first, then a room's stop, a signed yes and a room's yes, and of
two alike the newer; the others are refused as superseded. Where the history does not read, the answers wait for the
next pass. While a session holds a worktree on the branch, or left work unfinished in it, the answers wait undrained
(`retry` on the card), since the commit `ask apply` makes of a pending row names neither road nor event. Behind
unfinished work they are refused seven days after they were sent, and behind a worktree whose git does not read once
that has lasted seven days. An unfinished rebase counts as unfinished work, under a session too, and a landing guard
that does not answer may start the count again.

The local Course state holds D-number leases for fourteen days after their last offer; numbers
are never reused. Every D-item title carries its key. A key mismatch produces a refusal card.
Sail, approve and raise require `keel.owners_commit`, and the signed road where the board wrote it; hold and kill accept any commit. Yolo/dnd
picks never count. A display-title edit keeps the unchanged answer's original provenance.
Except on an idea, an answer taking the recommendation uses the letter committed in that item's Recommended line.
While a lease lives, a late hold or kill can still narrow an item removed from the page: its old
page commit must identify the same D-number, key and offered action. Late widening is refused.
Held and killed candidates are removed before sailing slots are selected. An unanswered standing
sail gets its grace only after successful publication; `backlog-grace` is read live each pass.
Raise moves an item to the front of the backlog, without
changing the fleet queue. Hold lasts until an owner's release: a held item stays on the page as
a `release` D-item (A release, B hold), and release needs an owner commit, as approve does.
Kill holds for ninety days, then asks for a
new word. `backlog-decisions-week` bounds new Needs-your-word requests over seven days; the page
keeps already offered requests inside that allowance.
The final Needs-your-word group recalculates its ranks and visible rows after applying words.

`regatta helm backlog start [--dry-run [--repo DIR]...] [--json]` is the starter's pass (S4), run hourly at minute 25
by `install.sh --schedule-backlog` (node-up's `up` runs it on a node the registry's role `desk` lists) and at once by a landing's end on that host (autofinish-run's
kick). It acts only where `weekly_host("backlog")` says run, one pass at a time, and starts nothing on a node whose queue is
paused (`wharf-runs/queue-repo` `off`). It runs the Course
pass once a first `publish` bound the Course repo, then takes Sailing next's items whose sail stood
past the grace or that the owner answered sail, approve or raise. Each is judged afresh: a step of a
`worker` or `sr-worker` tier, `not started`, no hands, no open `Reversible: no`, no kind segment naming
another repo or a host, no decision owed, in a repo whose workflow.json names no physical work; a
TODO item only when tidy's sort called it `auto` twice a day apart on its text as it stands (D2-B), or
on your approve, at most `backlog-todo-starts` a pass; a logbook bug with `ops:takeable` (no `ops:failed`),
`Auto: yes`, `Size` `xs` or `s`, `Reversible: yes`, a `Done means` head field and an issue `node_id` (sharing
`backlog-todo-starts`). A logbook bug outside that class (`Size` `m` or `l`, `Auto` not yes, the desk's rung 2
or 3, a tightened class cap, a failed attempt) starts on your approve instead (the issue loop's S19), by the same
road: the Course doc asks
it of a bug whose head says `Reversible: yes`, that the desk judged on its current `Repo` (its place, no alarm, no
held class in its text) and that the machine account or you filed, a confidential target never listed at all. The
current title and body are scanned for held classes too, so an edit cannot borrow an older verdict's clearance. Your
approve overrides the class's own caps (`cost_auto`, `importance_auto_max`, and rung 1's `labels` and `repos`
allowlists, which a rung-2 verdict never carries); a room cap the desk's verdict refused
(the week's share on rung 2; on rung 1 the day's runs and the open PRs too) waits, unasked. Time-based caps wait
inside their windows (a week, a day); an open-PR refusal stays until a newer desk verdict reads capacity clear,
including when the old count was unread. Any other refused cap refuses. An approve of a failed bug is refused while
what reads it at sea is unread, and an approved start needs the head's `Done means` as a takeable one does. A start adds `ops:auto` (before removing
`ops:failed` where an attempt failed) and spends the
approve on either road, so one approve is one run; an `ops:failed` bug starts again only on an approve given after its
last attempt, and never while that attempt's pull request is open or its queue entry lives. A fresh approved
attempt gets a distinct topic while a dispatch refusal reuses its recorded branch, a second approve inside the
refusal's day waiting it out; neither a new approval nor
its age clears a label rollback error. Its branch, topic `bl-bug-`, lands under R7 as every fix does. A bug's
start carries up to `helm/bug-group-max` (default 4, lighthouse's one reader, ASCII digits alone) riders (the issue
loop's S23): open bugs of its target repo whose `Where:` names its file (a word with a `/` and an extension, or a repo
path like `modules/…`), the unattended class first, then by rank, each passing the desk's gate as if it sailed alone
(in the class only one labelled `ops:takeable`, or a latent one, last, with no held class in its text, filed by the
machine account or you; outside it only beside an approved bug, only `Reversible: yes`, and
only one the approve road takes), never one `ops:failed`, at sea, its own alias, held or killed on the Course doc, or
refused by the start record. A lead the desk does not follow (started on an approve alone, never labelled takeable)
carries none until issue [s19-desk-follow]: the desk would never close it, so its riders would read at sea for good.
Its brief names each on a `Rider:` line and asks for `Covers:` (the `Rider:` line's text copied), `Duplicate:` and
`Left:` lines; after the seed and before dispatch the starter posts a marker comment on the lead naming the seed
branch and each `Rider:` line (one that does not post gives the start back, as a refused dispatch, for a retry a day
on). The desk's `ops land` closes, on the lead's proof, only what the body names and the marker lists, and closes the
lead after them; the lander's size cap grows only by `Covers:` refs the seed brief's `Rider:` lines carried. A rider
reads at sea while its lead does, and is the backlog's again, as it was, after. A limit: that at-sea read comes from
the briefs on branches and open pull requests and from this host's start record, and `/finish` drops the brief when
it curates, so once a lead is curated only the record on the backlog's host holds its riders; after the
backlog moves (the role `desk`'s line, else `aurora/host`) a running lead's riders read free on the new host and may be started alone (the marker on the
lead would serve as the record there; no reader takes it yet). Then the
budgets, read live: every arm the
builder odds can draw passes its start floor for a normal entry (`dispatch-queue start-floor --check`,
D4-A) and has room (an eligible login; a vendor arm also a North Star ceiling above 0; the vendor's
week spend under it has no reader yet); the week's `backlog-week-list-usd` and each project's share
at the estimate of every start of the last seven days, a bug's apart (next paragraph); the backlog's own queued entries (topic `bl-`,
branch in `state/helm/backlog-started.json`) under `backlog-queue-max`; `backlog-starts-pass`; a
read CI lane for an item that reaches CI. The pass's room comes from lighthouse's `drain plan --json`
(account-drain S6): under this host's `lighthouse/drain` mode `on`, each 3 points of the logins' slack
(the week their drain line says they leave unspent) that every arm the builder odds draw holds its share
of is one more start, so `backlog-starts-pass` and `backlog-queue-max` rise for that pass to 6 at most
(your 0 stays 0) and Sailing next offers sails up to them, and a start past yours is taken only while
every arm its brief may draw holds its share of the slack; `advise` and `off` log the room in the pass's
`drain` row and start nothing more. Any at-sea read that did not answer (branches, PRs, seeds, the
queue) holds every start, as does an unread queue store or start record; a login whose last probe failed
grants no room. A repo whose checkout is behind origin's main holds its starts, and a step that reads `done`
(keel's own parse) on origin's main or an unmerged `claude/*` ref is barred before rank. A brief past
pickup's own cap (60 lines, 4,000 characters; bug prose clipped inside it as untrusted data) is not started,
a seed pickup refused waits a day, an item the starter seeded is not seeded again for 30 days, and a bug
attempt recorded by `node_id` is kept for good (adding `ops:auto` before removing `ops:takeable` on
start, restoring `ops:takeable` before deleting `ops:auto` on failure). A bug starts only where the desk's verdict
log reads on the backlog host, never into a public repo (`projects/oss/`, or a name in `wharf-runs/public-repos`,
whose absence holds every bug), and under `bugs` a takeable bug in ready is judged too, as rank's Sailing slots may
go to dry items; under `on` one in ready takes the slot of a sailing item, a step too, that started nothing before it. Two bug starts tried
and refused in a pass, a retried seed's among them, leave the ready bugs, and the seeds still to
retry, behind them for the next. A dispatch that refuses a seeded bug gives its label back and is retried a day on,
dispatching that same seed again, only while that seed alone reads it at sea, no live queue entry holds it and origin
still has it (gone, it is seeded afresh), and at most three times; a dispatch that does not answer, or whose queue put
may have landed, keeps `ops:auto` and is never retried; a failed label rollback (`label_error`) holds the bug until its
row is removed from `state/helm/backlog-started.json` by hand, once its labels are put right. A word on an item outside
D2's class (a doc revised back to proposed) starts it only if it is approve.

**The bugs' own line** (backlog-flow S5, `bin/backlog_bugs.py`). A bug start spends `helm/bug-week-list-usd` (list dollars a
week, 735 by default), never the envelope: one line for the fleet, split by `backlog-project-share`'s weights among the
projects that have an open bug, and a spent one refuses bugs while steps go on. Each start is charged the median landed fix
of the last 30 days of usage records, or $35 until ten are read: a `bl-bug-` branch whose pull request merged and whose
landing is in the records, summed over every host whose day files this host holds, Claude's calls alone (a vendor builder's
tokens are not priced). A pass reads it at most once a day into `state/helm/backlog-fix-price.json`; records that do not read, or that hold
fewer than ten fixes after a price was measured, keep the last price. A host that holds no other host's day files prices
from its own. The unattended starts of a day (24 hours, a project) follow the desk's count of takeable filings, the mean
of its last seven days rounded up, up to the line's own day (the share over seven, over the price, rounded up too).
No week passes the whole line, whoever's share it was charged to. That count is `filed_week` on `ops bound`'s row of the
verdict log; one absent or over two days old starts no unattended bug. A start on your approve meets the line alone,
also where the desk made the bug takeable since. Bugs lead by how often they were seen again (the filers' `Seen again`
comments, read for the bugs that could start unattended), then by how many bugs on their first file could ride, then by
cost and key. A bug whose line or day is spent holds no Sailing slot. Each armed pass puts `ops:auto` on the pull
request of each bug run of the last week, a start on your approve too, so the desk's `max_open_auto_prs` counts them all.
The pull request of a bug that wore `ops:takeable` at its start is left to `ops land` for a day, since the desk labels
those of the bugs it follows. A latent rider keeps its labels, since the desk closes no rider labelled `ops:auto`; the
marker comment that names it starts its expiry clock anew.

With `backlog-arm` `on` (or `bugs` for bugs alone while steps and TODO items stay dry; `off` by default) a start is
`pickup seed bl-<slug> --file <brief> --no-start`, then `dispatch <branch> --repo <repo>` (`--needs landings`
for a bug, queueing cleanly if no host's landing switch is on): unpinned,
normal, under `REGATTA_UNATTENDED` with `DISPATCH_DEPTH` one below `DISPATCH_MAX_DEPTH`, so the run
is its chain's last and its own `--next` meets dispatch's depth refusal. The brief carries `Task:
Build S<n> of <doc>`, `Backlog: <key>` (at-sea and calibration read it) and "this step only". No
doc is written. Off, the pass is the dry fortnight: it starts nothing. The non-dry pass fetches any
queued or running entry's missing branch into its remote-tracking ref (`origin/<branch>`); the
preview, the board's own build and `--dry-run` fetch no git refs and read a ref-less branch as unread.
Every pass appends what it
judged and a queue sample to the log dir's `backlog/passes.jsonl`, and writes the public backlog to
`state/helm/backlog-pass.json` (its starts at sea), which the board reads for two hours instead of
building its own. `--dry-run`, a session's form, pulls no Saves, takes no lock and publishes, records,
logs, fetches and writes for the board nothing; `--repo` narrows a dry run only.

`regatta helm backlog hold <key>` and `kill <key>` write the same answer on the Course branch;
an idea's goes straight into the Course state, onto its row, on the backlog host alone, and the next pass shows it (where
no idea reads under the key, it says that the stop waits);
a `bug:` key is refused (a bug is the desk's: remove its `ops:takeable` label),
bar answering the release of a hold already on one, and a hold or kill of a bug you approved.
They refuse every unattended marker, including dispatch's depth and ship markers. `regatta helm backlog approve
bug:<Key>` is your approve of a bug outside the unattended class, given in a session you attend on the backlog host
(the role `desk`'s home, else `aurora/host`, whose starter reads the word) (S19): it refuses off that host,
the same markers and a skipper's, any other key, a bug no approve starts, one at sea or barred and a hold or kill on
it, and writes the word
into the Course state, not the branch, since keel takes no session's commit as yours. Raise, sail and any other
approve are page answers or hand edits; a session cannot give them by CLI. The word ledger is the
branch's history; the CLI fetches and fast-forwards its branch before reading and committing a word.
A rewritten history or unreadable state holds the reader. The pass starts no
build, seed, merge or follow-up run.
Course state is applied before the public field projection and scrub; publication output and
the rewritten page are scrubbed too.

Optional inputs: `aurora/evolve/candidates.json` under the log dir (`EVOLVE_STATE` may move its
directory), with a `candidates` array; `tidy/last-report.json` there with a `followups` array.
Each row names `repo`, optional `scope` or `target_scope`, `title`, and an `action_id` (Evolve) or `class`/`key`
(tidy; `regatta tidy --apply` writes it on the weekly host, one row for each TODO item its sort called takeable, folded
under that item by `source_key`). `source_key` explicitly folds a row under an existing item. Unknown repo/scope identities
are counted as fenced. Every scope label on the row and its source envelope is checked; one
label cannot override another. Confidential paths are judged before resolving an enclosing repo.
An explicitly supplied null scope label is malformed and fences its row or envelope.
Both producer seams stay optional: a host with no file reads it as absent.
CI uses `ci-provider --pick --dry-run` on each read and the selected lane's optional
`usd_per_minute` in `lighthouse/ci-lanes.json`. A missing rate remains unread, including on
self-hosted lanes; no price is inferred from a lane's name.

The board shows one `main is red on <host>: <suite>` card for a local landing failure
reproduced on origin/main, with the shared fix brief's path. A landing waiting on a shown card has no
stall card of its own (the card does not list the landings that wait on it); one whose card is not shown keeps it. Health
clears the incident only after the suite passes on main; an armed tick then re-puts each waiting
landing through the normal landing gates.

## Install

```bash
sh modules/helm/install.sh --check      # the core, surfaces.json, each peer and what is lost without it
sh modules/helm/install.sh --schedule   # the ask poll, every 5 min (launchd)
sh modules/helm/install.sh --remove
```

Or `claude plugin install helm@regatta` for the session face.

## Private values

- `surfaces.json`: `$SURFACES_FILE`, else `helm/surfaces.json` in the regatta config dir
  (`${REGATTA_CONFIG:-~/.config/regatta}`); absent, the defaults in `bin/surfaces.py`. The shape
  is `surfaces.schema.json`. A row is switched with `ask backends --set relay=file` on a copy in a
  worktree, never through the config dir's link to a primary checkout (refused: a switch is
  reviewed and dated).
- The login registry (`ask`'s account labels): `$ACCOUNTS_FILE`, else `lighthouse/accounts.json`
  in the config dir, as lighthouse reads it.
- People: the core's `regatta/owner` names the owner (the WAITING line, the routes an answer of the
  owner's arrives on, the board's first column); `helm/people`, one name per line with the owner
  first, names everyone a human task may wait on (`--by`, `@name` in a TODO line, the board's second
  column). Absent, the owner alone.
- Hosts: the core's `regatta/laptop` (the ask poll's bell and its sweep run there; the default
  banner row) and `wharf-runs/ssh` (`<host>:<ssh alias>`: the peers stalls reads, and the hosts
  given a build box's run cap). Stalls also reads builder users' `regatta/fleet-ssh` rows
  (`antigravity@<host>`, `codex@<host>`, and `@localhost` only for this Mac's own `<host>-gpt` / `<host>-agy` (`<host>-cc` reserved for a Claude Code builder; the legacy `-codex` / `-antigravity` still read) rows);
  the launcher record supplies their last reply and end, with no Claude transcript or registry required.
  The stall judge raises one S6
  card per builder arm with positive weight (in the odds of a build, of a bug fix or of a principal brief) and a draw in the last 24 hours but no started turn
  on any read host in that window. It reads ISO-dated rotation ledgers, run records and queued
  arm words, names the latest refusal, and counts a fallback only as demand for the original arm. A redraw
  dates demand for the arm it brings in; the replaced arm keeps the entry's own put time.
  An entry that may not start now (parked, held on its repo's open PRs, before its retry time, or behind its branch's live run or an unmet `--after`) counts by its attempts alone.
  Hosts it does not read answer through the hosts ref's builder rows; where a peer, the queue or the ref did not
  read, or such a host's copy cannot show the turn of a run that ended there (none, older than the end, or a run that died), it raises no card and says so. The dispatch host, when it is a yard, owns the alarm.
  `helm send` enforces the core's one yard rule (`common.scope_yard_allowed`, see `modules/regatta/README.md`,
  "Scope yards") — any host with access to the scope, confidential or not, Mac or node — then resolves its ssh
  alias from `wharf-runs/nodes/<name>/ssh` first (via wharf-runs' orca-host), then `wharf-runs/node/agent-ssh`
  (never `node/ssh`), then `wharf-runs/ssh` and harness peers (never a node for a confidential scope or repo).
  Talk's peer relays and live-run reminders share hail's message peers through wharf-runs' shared message reader:
  the cached fleet hosts ref (`dispatch-queue hosts get --cached`), with configured aliases taking
  precedence. An added name (a kick alias, a node folder, a fleet row) that is a confidential yard or
  node, and a sample older than 24 hours, is skipped (a configured `wharf-runs/ssh` peer is reached as before); an unavailable
  registry drops every discovered name. Without that reader, they keep configured placement aliases.
  Stop-hook peer reads share one ten-second budget, every peer asked at once with the whole budget
  left, so an unreachable alias cannot starve the rest nor a slow live one be cut short. Stalls and placement keep their existing peer lists.
- `helm/board-origins`: the board origins an idea's start must hear from, one JSON object
  (`{"version":1,"complete":true,"hosts":[…]}`), the same copy on every serving host; the rules for its list stand with
  `board_origins.collect` above. Absent, no host can give a proof.
- The Talk service: `helm/talk-url` (else `$SPACESHEEP_URL`; absent, the talk relay is off and says
  so) and `helm/talk-hosts`, the Macs whose sessions are told to listen (`$CLAUDE_TALK_HOSTS` wins;
  absent, none). Optional `helm/board-url` names the published board's spacesheep URL for a machine
  that does not deploy the board itself (on the deploying machine `helm board --deploy` records the
  pinned space's URL beside `overview-space.txt` and in `state.json`'s `header.board_url`).
- The laptop remains the primary board publisher. To enable a backup, an attended session sets
  `helm/board-publisher` to `fallback` on that host and gives both publishers the existing page's
  `helm/board-space` and `helm/board-url`. The nightly host also needs `helm/board-url`. A host with
  `helm/board-space` alone, neither a publisher nor given the URL, only reads that room and keeps its own local
  road for actions and receipts. On a shared board the configured space goes before a pin the host kept from an
  earlier page of its own.
  Optional `helm/board-takeover-minutes` defaults to 120: the backup starts only after the
  published board is older than that, continues refreshing while it is the publisher, and stands
  by as soon as the laptop publishes again. Every shared deploy uses the server's live version as
  its base; a conflict waits for the next poll. No backup creates a new page or replaces a rival's
  version. A backup always strips guarded rows, even where its local `helm/board-guarded` says
  `whole`; the primary keeps its configured view. A shared primary publication also stamps a fingerprint
  of its guarded names, the registry's guarded repos (cloned there or not) and each confidential scope's
  members; a scope's other fields and what a host has cloned are no part of it. Takeover requires matching
  masking inputs on the backup, checked before rendering and against the live deploy base; an absent,
  unread or different policy holds publication. Receipt updates require the same proof. No guarded
  names are added to the published stamp. The backup reads the peers' page caches too.
  Room Hails, Holds and ideas run only on the published role, after recording their event IDs on the shared
  page. Both deploy roads carry those IDs through takeover and hand-back. The primary initializes
  this history from its local drained IDs; until that first publication, a backup can publish but
  leaves those room actions pending. Signed ideas retain their local capture proof and share the same event-ID
  history. A signed idea the shared page gave no claim for is not filed yet: its proof is kept, its receipt says so,
  and the next pass tries again. A Hail or Hold claimed by one host and never confirmed reads `unclear` after 15
  minutes, never as done. At spacesheep's 24-hour publish cap no claim can be written, so a room Hail or Hold waits for
  the cap to lift; its receipt says so and names the local board, where the press works at once. The same press made
  there on the publishing host settles the held one; made on another host's board, both run. A Hold waits two hours at
  most, so one the cap outlasts says it will not run. Set `helm/board-publisher` to `off` to stand a backup down. Where this host's own
  record of handled presses is damaged, the board still publishes with the page's history as it stands and the poll's
  line says so; a page with no history yet is held until the record is mended. An idea that may be filed is never captured again; a confirmed unfiled retry keeps its one-retry
  bound across hosts. Idea text, paths and capture proofs stay off the shared history.
  Receipt updates stay stripped on a fallback even after hand-back. A primary's streams show whole receipts
  only when both its local key and the current primary publication say whole. Where that policy does not read, what
  the host shows itself is stripped and a push to the room waits.
  `helm board --published` reads the deployed `state.json` clock, publisher role and guarded policy through
  Spacesheep's authenticated file API, which resolves normal dashboard URLs. Both publishers and the nightly
  reader need a key with access to the existing page (read-only access suffices for the nightly reader). A local
  render changes none of them. The poll stamps its role on publication; a by-hand deploy says `manual`, and the
  next poll of the host that made it, laptop or backup, puts its own role back.
- The guarded repos come from keel's gate; without keel, from the core's registry `guarded` and
  `regatta/guarded`.
- The board's clock and the Engine room's groups (board-fixes, 2026-11-14): `helm/time-zone` (an IANA
  zone; absent, the deploying Mac's own, and none on a UTC host, where the page uses the viewer's) is the zone
  every time on the board is shown in; `helm/ci-hosts` (globs, one or more a line; absent, `*runner*`) names the
  hosts the Engine room groups as CI runners, below the machines that build (a builder's row never counts; written empty, none).
- One issue a branch (issue-loop S36): a step or landing stall comments the branch's open logbook issue, whoever filed it,
  and labels it `topic-shared`. It closes once every writer there has cleared. A stall that waits on the owner joins no
  silent issue, and a stuck ship joins none.
- The stall road (a yard's tick, skipper-resilience S8): `helm/logbook-repo` (`owner/name`, the repo
  the issues open in: the logbook, a ship's record of every watch's alarms and stalls) and
  `helm/mention` (the line an owner-class issue's body starts with). Optional: absent, an escalation is
  written with road `none` and nothing is opened. The key was `helm/inbox-repo` until 2026-10-24
  and the old file is no longer read: `inbox` names strangers' contacts only. Where that repo is (the issue
  road): an operational issue (a stall, an outage, a bug) goes to the project's own private repo,
  never a public one and never the private inbox that holds strangers' contacts; for a deployment of
  Regatta, a private fork of it or a new private repo. Only a mention pushes to a phone: the owner's classes in lighthouse's `lib/issue_classes.py` (`is_owner_class`: stalls waiting on the owner or in a guarded repo, unanswered asks, lighthouse's CI budget alarm filed through `ask`'s `issue_open`, a login's first overdraw of a week through `ask`'s `issue_note` with labels `overdraw` and `budget`), any title the class table does not class (or when the table does not read), dead-man alarms and an owner override of the brief judge (the core's `override_notice`, through `issue_open`: one issue per code, label `override`, from each start site and lighthouse's daily health read) mention the owner; machine-class outages (`S1`–`S4`, machine `S5` gates, `start path dead`, any other `stall on …` title, `Queue: …`) file silent with every `@name` neutralized, hold for no quiet hour on open, comment or close, and are listed while open in `day-report` and the board's Reports view; a bug, bar helloworld's held-night alarm, mentions nobody (`issue_open(mention=False)`: every `@name` in it broken, its marker read back after a lost reply, wharf's `todo-md file` its filer). One GitHub Project can be the dashboard: a view
  per label (`contact`, `stall`, `deadman`, `budget`, `bug`, `ship`, `step`, `jobs-day`, `override`), fed by one auto-add workflow per repo, each
  filtered by its label (`job` is a label with no view and no auto-add, and `helm issues setup --check` fails an auto-add filter that would take a `job` issue; issues already open are added by hand once).
- The ships and jobs home (`regatta helm issues setup`): `helm/ships-repo` (`owner/name`, the private
  repo where `ship`, `step`, `job` and `jobs-day` issues live), `helm/ships-project`
  (`user/<login>/<n>` or `org/<login>/<n>`, the GitHub Project with `Status` and `Host` and the
  `Ships` board and `Steps` table views), `helm/issues-host` (the one host whose 60-second timer runs the writer where the registry's role `desk` has no line, S3,
  reconciles them), and optional `helm/auto-add` (one `<workflow name>: <filter>` record per line,
  for example `Auto-add to project: is:issue label:ship,step,jobs-day`; every non-blank line is a record, a `#` one
  included, as the core reads every config key). With no `helm/ships-project`, `--create` first looks for an open
  Project of that title already linked to the ships repo and adopts it only while it holds no item, archived ones
  counted (a filled one is the owner's: it fails, naming the key to write; two such fail, naming both), and looks once more
  after a lost `createProjectV2` answer, so a rerun never makes a second. `helm issues setup --check`
  fails enabled `Auto-add sub-issues to project`, which would add job sub-issues regardless of any
  recorded filter. Every other enabled workflow, bar the built-ins that add nothing (`Item closed`,
  `Pull request merged` and the like), stays `owed` until its name has a record: a duplicated auto-add
  workflow takes any name, and GitHub's API does not return filters, so copy them from the Project's
  workflow settings.
  Every recorded filter is checked for `job`; bare filters are still checked but verify no workflow.
  The writer also requires `helm/issues-armed=yes`, written only at the arming (S11 of docs/queue-issues-2026-11-14.md). Its first pass
  starts the cursor at the log's tip, reads the issue map back from the ships repo's issues and writes nothing there; no
  session runs a live pass unless the owner asked.
  Keep each record on one line, including spaces: split words are never joined.
  Both setup modes verify that the repository is private and Issues are enabled before any writes,
  and read all label pages. Disabled Issues stay `owed` with instructions to enable them in repository settings.
  The machine account's access is read with its own token (`viewerCanUpdate`: ProjectV2 has no
  collaborators field); where that token is another login's, or cannot read the Project without the
  `project` scope that would show a missing role, the role stays `owed` in both modes on an existing
  Project, and a blind WRITER grant is allowed only on a Project created by this invocation.
  The views require `label:ship` and `label:step` respectively; `--create` sets them through
  `updateProjectV2View`, whatever filter a required view held, and on a Project with no items turns the
  default view into `Steps` (on one it did not create, only a lone unfiltered table named `View <n>`) and
  completes the Status options (on one it did not create, keeping and naming every option it did not make), so a
  rerun finishes a broken first run whose default view is that table. A successful Project read without an authoritative `project` scope header
  leaves the machine token's write permission `owed`.

`config-keys` lists the three keys of helm's own that must be there, which `regatta check` reports
where missing; `helm/board-url`, the stall road's two and the ships home's keys are optional and not listed.

## Peers

Every edge goes through the core's `common.tool()`, and an absent peer is a line, never a stack
trace (`tests/peers.sh` runs helm with none):

| Peer | Used for | Without it |
| --- | --- | --- |
| keel (`keel`, `sheep`, `hooks/sheep_gate.py`) | reading and writing a doc's D-items; the spacesheep key; the guarded-repo list; the lookout's pass and cards (`lookout --if-due`, `lookout --status --json`) | `ask relay` refuses in one line; the board has no doc or lookout cards; the poll skips the lookout in one line; the guarded list is helmlib's fallback copy |
| wharf-runs (`dispatch`, `dispatch-rc`, `harness` and its adapters, `autofinish`, `autofinish-run`, `wharf`, `blueprintlib.py`, `hail`) | the runs the tick judges and retries; a ship's steps; the poll's `hail subs --fulfil` and `hail mail --pull`; the charter pass and `charterer` rung | stalls judges nothing and says so; the tick applies no ship; `--done-when` refuses; the poll skips the fulfil and the pull in one line; the charter pass skips in one line and the `charterer` rung has no road |
| plumb (`usage-report`, `tier_check.py`, `attention.py`) | a session's cost, the week line, the relay row | no cost, no week line, the row written by hand, with no detail (G26) |
| comms (`comms`, `lib/commslib.py`) | local waiting-draft summaries, without token or send state | no draft cards; one stderr line names the skipped source |
| wharf (`session_status.py`) | the Stop hook's reading of a closing line | an unread line counts as no line |
| the core's `gate` | the tick's classifier for an unsure stall | no label; the stall carries the load error |

## Tests

`bash modules/helm/tests/check.sh`: `peers.sh` (no peer, the schema, `install.sh` against a stub
launchctl), `hooks.sh` (both hooks fed their events), then `test_ask.sh` and `test_helm.sh`, each under rename S5's old and new names.

`HELM_TEST_SEND_ONLY=1 bash modules/helm/tests/test_helm.sh` runs send's scratch origin and yard
under both names, including explicit blueprint and text sends and rejection of the retired `--handoff` flag.

## Without GitHub

The lander's stuck ships keep a board card even without a yard notification road.
On an armed yard, their escalation issues offer `drop` and `architect`. Only an issue
label event by the login in `helm/mention` (with its optional leading `@` removed)
takes either road; the machine account's labels do nothing. Drop cancels pending work,
ends this host's branch runs, replaces `lander-hold` with the owner's `hold`, and removes
the tool's hold-ownership notes so a later `pr ready` preserves it. Architect resets the
source branch's caps and dispatches a committed design revision brief on a separate branch,
including the stopped finish's committed fix-round findings. A reset or the merge of the
current head closes the episode. A dispatch whose reply is lost stays carded for inspection,
without another put each tick. Guarded issues retain only class and host, with generic instructions.

Relays, the board and the ask's answer travel by the repo's path and need no GitHub; the ask card's
`github` link is left out. The pull request's "Asks" section and the `github-issue` stall road need
GitHub, and are skipped without it. The ask poll scans repos that have an origin.
