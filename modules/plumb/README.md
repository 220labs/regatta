# plumb — measure

Plumb measures: model usage and cost, interruptions, the tier hint, and the owner's own time per
project. crew-report and its weekly job are below; usage-report, interruptions, knowledge-numbers,
the statusline, the tier hint (`hooks/tier_check.py`), the attention log (`hooks/attention.py`), the
limits widget and the benches (`bench/`) read their private values as the next section says.
`trim collect|report|verdict` reads whether each pin still earns its place: one row per outcome from the
ledgers above, a scorecard per job and arm, and a verdict against a floor that never trades (`bin/trim`'s header). A confidential scope that
rotates (the core's `scope_rotates`: no `"rotation": false`) is collected nameless and counts in the arm tallies alone; one
that opts out is refused, as every confidential scope was before scope-rotation (2026-11-04).
Aurora's night runs it weekly with `--night`, its ledger under usage-report's data folder and host name, and usage-report's daily report
carries the verdict's state in one `Trim:` line.
`step-report [--scope NAME] [--logs DIR] [--moves FILE] [--queue FILE] [--since T] [--until T] [--days N] [--json]` says who moved each step of the queue and when
(queue-root-cause S20 to S27). It says how many lines of each input a scope may read: every input passes one fence
(`lib/step_report.py`), which leaves out and counts a line whose owner it cannot name, and hands a confidential scope's
lines to that scope's name alone. It prints counts, never a repo, a path or a line's text, and refuses (exit 3) where the
scope registry does not read. The queue's own moves log keeps 14 days, so `step-report capture` saves a dated copy of this
host's logs and of that log (`lib/step_capture.py`): `install.sh --schedule-captures` takes two a week, on every host and
builder login that writes the queue. Of the doc steps first put in the window it says how many merged into main, by GitHub's time or by a bound, where the
rest stand, whose merge is not known, and who answered or moved them (`lib/step_outcomes.py`), each from the moves log's own lines.
The report joins the captures it is given, one row a line, and says whether they hold
the whole window: every host that wrote in it captured before it opened and ten minutes or more after it closed, its own
ledger lines audited. It then counts the window's runs, starts that failed and stops, each once, from one timeline a step
(`lib/step_timeline.py`): the queue's moves joined to the attempts' receipts by entry, branch and job. From that timeline
(`lib/step_verdict.py`) it says who moved the window's stops on and how long after, by which gate they stopped, a person's
moves by week, two actors at one job within a minute, runs by who started them, and the wait from a run's end to the step's
next run (G2). Its verdict is `pass` where more than half of the judged stops waited over an hour or were a person's to
move, else `fail`, and `unread` where the window is not all there, lost over 2 % of its lines for want of an owner, holds under 20 such stops, or turns on moves nobody is known to have made or on landings nobody knows the time of.
What stands is counted as of the newest capture, not of the hour the report is asked.
`--json` holds every goal's key (`G1`–`G6`), null with its reason under `pending` only when its inputs or denominator are absent. Over S43's outcomes it scores G1 (`cohort`, `G1_clean_48h_pct`, `G1_inconclusive`): clean (merged into main within 48 h, no person move or person/unknown answer through the merge), missed, unknown (kept in the denominator), outstanding (not merged into main), `pct`, and `max_pct` with every unknown clean, marking G1 inconclusive when immature (under 49 h past the window's end), follow-up coverage over `[since, until + 49 h)` is incomplete, captured moves unplaced exceeds 2 %, fewer than 20 steps, or unknowns bracket 70 % or 85 %. Over S22's timeline it measures G3 (`runs_per_step`: confirmed `Step.runs` through main merge per landed build step, median and mean, with `landing_only`, `no_runs`, `unknown_base` and `cut_off` (the log does not go back to its start) and `unread` (a start on its way that no receipt read here says ran or failed), left out of it, and `no_cohort` and `untimed`, some of them in it), G5 (`overhead`: wall time from first build start through exact main merge less the union of `build` intervals over that build time, excluding builds under 6 minutes, untimed merges, unended builds, `cut_off` and `unread` steps), G6 (`attempts`: distinct `failed` tries over confirmed runs across all steps, excluding pre-claim capacity waits, with `unknown` tries and `unread` starts), and `retire` (uses in the window of every road, park name and `queue-no-room` card S12 may delete, zeros included; `tick_unsaid`, the tick's finish puts that name no road (a chain's or a ship's landing, or a lander's from a host before S27; the lander's `round` road is in no count); and `ci_waits_unanswered`, the in-run waits for a check that ended with no verdict: an answered one leaves no word, so 0 there is no proof of disuse). With `--queue FILE` (`dispatch-queue list --all --json`, fenced by `Fence.slice`) it measures G4 (`parks`, `G4_parks_no_wake`: parked entries without a wake, null when absent or unread, or for a confidential scope with no entry of its own store there, 0 for an empty queue, with `unplaced` beside it).
`step-report --write-limit --scope NAME --rollout T --since T [--dry-run]` publishes that verdict for one scope (`lib/step_publish.py`,
S24): a person's own call, for the 14 days from `--since`, closed at most 7 days ago. `pass` or `fail` goes out through wharf-runs' `dispatch-queue tug publish`
as `wharf-runs/tug-s1`, `unread` not at all. A `fail` is told to the live skipper that holds the scope's ships on this host (`helm skipper --status`,
`hail`), once, with the counts and dates; until a road takes it the scope's receipt keeps it owed, the scope stays dry and the call exits 5: the same line
again, on the same host, delivers it. Its counts are kept in `step-verdicts` beside the captures.
`day-report` is the daily report of sessions (the issue loop's S5): the owner's own beside the ones a launcher started,
each with its reason, cost (list and effective), outcome and pull request, from usage-report's day CSVs, dispatch's run
records here and on the ssh peers, the brief in git, `gh` and the logbook (`helm/logbook-repo`); a source that did not read
says unread, a confidential scope is counted and never named. usage-report's daily render runs it and deploys the page
(`lib/day-report.html`) to one stable space; its header says the rest.
`day-resources` gives helm's daily report what each day cost: the owner's active time and interruptions, with the titles and
links of the day's longest open sessions and the key of the fence they were read under,
infra in real dollars, and tokens per vendor, each `ok`, `partial` or `unread`; its header says the rest.
Completed work (issue loop S20) joins closed logbook issues to merged pull requests and retained run records,
showing the start road (`backlog`, `session`, `owner`, `closer`) separately from the landing (`unattended`, `typed`).
The headline counts unattended fixes against all fixes, beside the preceding calendar week's share; a closer's
disposition or a not-planned close reads `moved on` and is no fix. A PR joins only on fix evidence (a closing keyword,
its run's issue reason, ops' proof, a `bl-bug-<n>` topic); unplaced joins and unread sources stay explicit (a
yard landing, which leaves no run record here, reads unplaced). Main's TODO removals appear beside them, with moves to the
logbook distinguished from completed items. Historical fix records supply evidence without adding daily sessions.
The same rows reach the standalone page, Markdown and Helm's Reports view; fenced work is counted without names.
Open machine-class issues (S22) join beside them from the logbook's open list and lighthouse's shared class table:
silent machine-class outages still open are listed on the page, Markdown and Helm's Reports view, with confidential
scopes, guarded repos and unread-host rows counted and never named, and an unavailable read marked unread, never zero.
Each repo's backlog line (backlog-flow S6) joins too: the desk's live takeable bugs against their bound, and beside it the
filer's counts (`not_here` by reason, class B from a branch's own diff, findings left in a comment, refusals left unfixed).
A count that did not read says unread. The desk keeps no row for a confidential or guarded repo and their filings stay in
their own git dir, unread, so both are normally missing here; a stray row for one is counted, never named.
The vendor builders' spend (S21) joins it beside the Claude spend: each Codex or agy run priced on the day it ended by its
vendor's own ratio, labelled by vendor; a run that settles after its day's report was written is counted on the day it
settles, named so, and the earlier day is never rewritten.
Tidy's count-only daily census joins the JSON, Markdown and page, read on the host its open pass runs on (here, or
over ssh where the fenced peer list holds that host); a missing or torn census says unread, and a scoped or
repository-limited tidy pass never replaces the open snapshot.

Collection has a 600-second deadline (`--timeout SECONDS` overrides it): a source that
does not answer leaves the ledger untouched and exits 4, while an unexpected worker
crash exits 1. The worker and its git/ssh children are stopped at the deadline. Night
collections refresh from fourteen days before the ledger's newest UTC landing that
already carries `overhead` (or is fenced), capped at the earliest in-window landing
still lacking `overhead`, retaining history, backfilling pre-overhead weeks from the
vertical's `since`, and catching up after missed nights. Use
`--since YYYY-MM-DD` for an explicit backfill. `collect --dry-run --json` prints the
collected rows as JSON without internal merge markers; diagnostics go to stderr.
Transcript reads memoize directory checks, byte-prefilter `tool_result` lines without
decoding them, and index branch evidence once per collection.

Trim's `builders` sources can include `fleet`: collect reads `builder-rotation.jsonl` over each
`regatta/fleet-ssh` alias (else `wharf-runs/ssh`), including builder users on the same machine.
These reads write nothing on a peer; an unavailable peer leaves collect unanswered (exit 4).
A confidential scope's own node is never read, whether a line's label or its alias names it (a node
folder's peer or `ssh`, or the scope's `yard`); a registry or node folder that will not read, or such a
folder with no `ssh`, leaves collect unanswered too. A builder user's file (`<user>@localhost`) speaks
only for that user's own agent's runs, never a fallback, and never for a session the owner's own rows
or Claude usage name: vendor code runs as that user.
Local files and synced copies can be listed beside it. Rows are joined by session, with an end
winning over a start even after the run record expires. Failed vendor attempts count as failed
builder outcomes alongside landings, in the rates but never the cost median (their spend is build
only); a later landing of that same failed attempt adds no second trial. A run stopped by a person,
the queue or a signal (`stopped` on its end row) is no outcome for its arm, nor is a `failed` end row
written before that flag (it cannot tell a stop); a `cap` one still counts if it ended before 2026-11-09 04:46:50 UTC,
as until then only a loop that ran out wrote one (after it, a stop during the narrow round past the cap kept `cap`). Pre-flight fallbacks
leave every arm's sample.

The end's `cost` maps provider names to token counts or measured `list_usd`/`cost_usd`.
Google's and OpenAI's tokens are priced by the core's `token_cost`, per model: a host's
`wharf-runs/argon-price` (Argon), `wharf-runs/carbon-price` (Carbon), `wharf-runs/neon-price` (Neon),
`wharf-runs/hydrogen-price` (Hydrogen) or `wharf-runs/openai-price` key, `in=<dollars per million> out=<dollars per
million>` and `cache=<dollars per million>` for cache reads (one line or split lines), no Google key standing in for
another; without its key, the core's default table (`settings/prices.json`), whose `google` entry holds dated rows per
Gemini 4 family, read at the build's own day (its coin row's start), so a November landing keeps November's rate after
Carbon's and Argon's step on 2026-12-01. Cross-vendor
reviews price by the end row's `review_model`: Antigravity's on Codex builds, Codex's on Gemini builds. A key that does not parse, a Google model
of no Gemini 4 family, a day before its family's first row, an OpenAI model other than gpt-6.1-sol (the one its key and row price), or cache reads with no `cache` rate leaves spend unknown: `tokens only`. Such a vendor
landing still counts in the Size table and G4's wall, its money cells reading `tokens only` (beside the priced
landings' median as `+ N tokens only`); a vendor build that recorded no token count at all is unmeasured, not tokens
only, and stays out, as does a row collected before vendor-prices, which cannot tell the two apart. A vendor end row carries its run's `started`, so its wall is known once
the run's record has expired.
The build vendor-share column (Argon G4, list spend) adds the end's provider spend, including
TypeSafe for Jev, to Claude CSV spend joined to the build session; finish spend stays outside
that denominator. Effective amounts apply each provider's own ratio, a vendor's tokens that of the bag they are bought through
(`codex`, `agy-gemini`: the core's `price_ratio_key`). Confidential rows keep
only fixed provider names and numbers and never appear in this share column. A builder job's
`era_since` adds two incumbent cuts to the report, all rows and since that date; this repo uses
2026-10-30, when the build review loop began. Re-collect after seven days to make censored
rework readings known, including pinned incumbent rows.

`trim report` also prints framework overhead weekly for dispatched landings,
with typed-only landings and moves apart. Cost overhead is
`100 * (total cost / initial cost - 1)`, aggregated by sums, against a 500% target.
Wall runs from the first queue put to merge: median hours, with its overhead
ratio beside it. Initial work ends at the first reviewer spawn (a plan/show call
does not cut it); a run without a reviewer ends at its last real call. A short
run under ten minutes with no reviewer is a retry when a later build exists.
Ratios exclude initial spans under five minutes. Slot-hours are the union of
initial build, review tail, retries and finish spans; queue and CI waits do not
hold a run slot. Wall buckets partition the put-to-merge span by that priority,
then typed activity, CI and idle waits. Providers use their own prices; an
unpriced provider, missing cut or missing put stays unknown, with counts beside
each figure. The study's skipper remainder is split over all branches managed
by that session, including branches not yet landed.

`trim collect` also files, in the same weekly files, what it read of each start, review, finish, pull request and day of
usage (`family`, `family-fact` and `family-seal` rows; `lib/families.py`). `trim report` says in one line what they make: how many
original outcomes, each with its fix rounds, its merges of main and the steps a review split off, and how many starts and landings no id or link
ties to one (missing coverage). No other count includes them. `families.judged(rows, T)` says what came of an outcome by
fourteen days after its work was first put, from the events up to then alone: a step is delivered by its merges, a bug by its logbook issue closed on the proof of a pull request of its own and not
reopened. For that a collect asks the logbook (`sources.issues`, the repository of `helm/logbook-repo`) about the issues the works name, until one read covers those days, and keeps when each was
closed or reopened and on what proof, never a comment or a name. A session a confidential scope holds is taken out of every week, as is what names a landing kept nameless, and a seal,
which is a digest and names nothing, keeps an old copy of the file from restoring it.

From those, `trim report` prints "Original outcomes" (`lib/scorecard.py`): the shared goals by kind of work, over every outcome judged at day 14. An outcome counts once,
however many retries, merges or split steps it took. One given up, or that nobody could read, stays in the denominator; only `active` (younger than 14 days) and `moved`
(nothing was owed) stand apart. A share is printed twice, over the known outcomes and `at worst`, with each unknown one read as a failure. Beside the goals stand the holds by
cause, how far each plan was from the size that landed (code and tests, by the plan's source; docs count in code), and the spend at list and effective, with how many outcomes were
priced whole. Spend a useful outcome keeps the failures in its sum, and leaves out, by count, an outcome nobody could read.
A share, a mean or a median over fewer than 20 known says `thin`, whatever the column holds. A session two outcomes hold leaves both unpriced, and a hold of a landing both hold is in both.
A build on an outcome's own branch that nobody can place leaves its stops and extra runs unknown.

The planning ceiling (`wharf-runs/bundle-units`) is read by those outcomes alone, since no landing carries a stamp of it. `trim advise` brings a first trial of it only once 20 steps
and 20 bugs planned in `shadow` are judged, their first try known, and priced whole, with 95 % of each kind priced as judge asks, over 28 days, and no rail holds it; the owner takes it, as any line. A trial is for every later plan at once:
nothing assigns an outcome to an arm, so its control is the time before, and a change of model or builder in the same weeks reads as the ceiling's. `trim judge` compares the outcomes planned under each
value: a crossed rail first, then delivery, first tries and abandonment, each read on 20 outcomes of a kind on both sides, then spend, once 95 % of each side are priced whole (its
line says how many were not). A dearer arm that delivered more, or a return to a looser ceiling that was live before, is not undone for its cost. Advice and judgment read a landing's band the same way, from the stamp its review left.

Under the Scorecard, `trim report` says how many drawn arms that did not start their build the queue's sweep drew again,
by cause and by arms (wharf-runs' `dispatch-queue rotation redraws`, the last 14 days of the whole fleet's queue, as this
host last fetched it): those assignments are not random. A queue that does not read, or a wharf-runs without the verb, is `not read here`, never a
zero; a confidential scope's report leaves the line out.

`trim report` prints "Bug fixes by arm" (fix-odds S2, `lib/fixes.py`; `report --json` carries it under `fixes`): which
builder fixes bugs better, from the rotation rows of each branch with one marked `fix: true`, joined to their landings as
the builder table joins its own. A fix is one branch; the ledger keeps its runs and its landing as facts (`unit: fix`, read by no other table),
and the report judges them:

- **Fixes drawn**: the arm was drawn and at least one run started. Drawn by the coin and pinned by a person are two
  tables, a fix in that of its arm's first started run; only the first is ranked, by the first-try share, then the
  landed share. Under 10 settled fixes an arm prints "too few". The table moves no odds.
- **Landed on the first try**, **landed at all**: of the settled fixes, those the arm's own build landed, with one run
  or any number. A fix another arm or a person finished is not landed for the arm drawn: a typed session whose first
  write on the branch came after a run that did not end clean, and before the merge, took it over. A look, a push, a
  visit after the merge or a skipper's hand (a session that a run record or helm's plan names as its manager) is no
  takeover. Only a session's first write in a worktree is dated, so one that had written before that run ended (the
  brief's writer) and finished the fix itself is not seen, and the arm keeps the landing. Nor is one titled `/finish`,
  nor a vendor's
  review round of the landing (its review loop says so), whatever it fixed: the first is taken for the landing alone as the builder table takes it, and a session with no title of its own is named by its last
  prompt, so a person who did the work there and typed `/finish` last leaves the arm its landing. A later run that never
  started, was stopped, was dispatch's merge of main or, a vendor's, added no commit is not the build that landed: the run
  before it is. One that took turns still is where it ended clean, or finished a failed run's build or its own arm's
  that had not ended clean; one that itself failed never is, and one cut short by a limit or another wait only over a
  failed run's build. With no build before it, the run that added no commit landed nothing, but where its own arm's stopped
  run came first. That a run added none is read from its run record, this host's or a node's export: a vendor's builder user
  exports none and its rotation row does not say it, so such a run there still counts as the build. A fix is settled once it landed, went to another arm, or had no run for 7 days, but one
  whose runs of the arm were all waits only once it landed; until then it is open and in neither share. A run that ended on a usage
  limit, an API error, a requeue, a pending CI or a stop at work is no try, unless it landed; `dispatch --end` on an
  idle run is a plain end. A Claude run's end is read from its run record or its dispatch log (a stop from the record
  alone), on the collecting host and in the nodes' exports, though a log whose header has a 12-hour date (a node's, by its
  locale) is not read; the last reading of a session resumed under its own id stands. A cut run on another Mac, or a `--headless` one, whose
  record says only its exit code, counts as a try. An earlier arm's failed run is that arm's, not the next one's.
  A build run with no rotation row, as build-review's fix round after a cap is dispatched, is a further run of the last arm
  drawn before it where its record or log names that arm's model and effort: a second try, with its landing, time, spend and
  review. A round by another model is nobody's, one after a fallback is no arm's, and a vendor's that added no commit is not
  counted; a vendor's spend is in no record, so its fix is in no cost median. A vendor's round leaves its record with the
  builder user, so it is mostly not read. Its arm's capped run cannot have landed alone, so such a fix is landed, by
  whichever model ran the round, but not on the first try, and in no median; its review figures are the capped run's own.
- **Held or capped**: fixes with a run that ended so (`asked` and a loop that did not converge too), with its two commonest reasons (from its review loop,
  where one was read), whatever then cut the run's last turn. A vendor's red check after its one fix turn, or an end with
  no typed result, is a failure and not among them; a run ended at its lifetime cap is a try like any other.
- **Review S1 / S2 a fix**, **fix rounds**: the findings the build loop's verifiers confirmed plus the first landing
  review's of the build that landed, and the rounds something was fixed after. A finding confirmed in two
  rounds counts twice. A fix no review was read for is in no mean, nor is one with a round whose severities do not all read. An open fix
  whose review loop has ended counts here.
- **Build** and **build cost**: medians over the settled fixes, the arm's own runs of a fix summed, list and effective. A run whose time or
  spend was not read leaves its fix out, never counted short; a Claude run's time is its session's, within
  its run records' summed, and its cost its whole session's.
- **Came back in 14 days**: landed fixes whose issue was reopened, or whose added code lines a later bug fix removed,
  within 14 days, counted once those are over and both were read to their end. The vertical's `sources.issues` says where reopenings are read:
  `logbook` (the repo `helm/logbook-repo` names, whose numbers a fix's topic carries) or a JSON file; unread is unknown. A fix that covered further
  issues is asked about its topic's alone.
- **Never started**: runs that sat at a first prompt or never got a turn, and fallbacks (Opus in a vendor's place, no
  builder host free), whose drawn arm never ran. A fix with nothing else is not among the arm's drawn. A start that
  wrote no rotation row cannot be counted: a host lost before the first turn, a vendor's pre-flight refusal or a limit
  before its first turn. Nor can a fix's first run typed with `--model` or `--effort`, which draws nothing: "pinned" is a named arm.

A confidential scope's fixes are not collected: their row would name the work. An open repo's fix whose only builder was such
a scope's session keeps no landing in its row, as its landing's own row is redacted, and the report leaves it out, counted.

`trim advise` (overhead-roi S9) turns the kinds table into advice on the owner's
overhead dials, spending no tokens and setting nothing: at most `max` lines a
night, each one dial and one step with its evidence and n, the command that takes
it and what will judge it, then every rule it considered and why it printed no
line, then the one line the embark memo and the board's card carry. Its budget,
rails and rules are plumb's three live limits (`limits`: `plumb/overhead-target`,
`plumb/overhead-rails`, `plumb/advise`), changed with `regatta limit set`. An
align brings a host back to the value the owner set elsewhere; a crossed rail
tightens first (`rework` and `landing-s1` against their absolute bars, `escapes`
only when a standing change's new cohort reads above the rail and worse than its
old one or the four-week baseline before it, with confirmed S1/S2 printed apart
from Traps); a band over its budget gets one loosening only while every rail
reads and holds, the dial is out of its window and none is in flight. A
project-shaped dial (the round cap, the narrow round) is read at this repo's own
line, else `*:`, and advised as `<project>:<value>`. `--take N --run DATE`, in an
attended session, runs line N of the run filed on DATE (the memo's `take trim N of
DATE`) through `regatta limit set`; `--filed` prints that newest run whole. The
night's step runs `--night --write`, which files the run in `advice.jsonl` beside
the night ledger, never a night whose live values went unread. A confidential
scope's repo is refused, and its rows, nodes and project lines (by registry key or
folder name) never reach a line.

`trim judge` (overhead-roi S10, `lib/judge.py`) evaluates every change of a
`# group: overhead` dial in `limits.jsonl` / synced `limit-changes.jsonl` and in
each module's `limits` file git history against the dial stamps the landings'
loops, finish/yard records and review gates read (`dials` and `audit`, carried
onto open ledger rows by `trim collect`), never by merge date alone: old vs new
cohorts, mechanism, the three rails (`rework`, `landing-s1`, `escapes`) and the
finish audit sample (`audit: true` on finish reviews). Each change gets `held`,
`revert` or `thin` in `trim judge`, in `trim report`'s `## Dial changes — judged` section and
in one summary line (`--write` files `judge.json`, re-fenced at read by
`--filed`); an active `revert` becomes a `revert` tightening line in `trim advise`
and holds new loosenings back. Any confidential scope's repo and any torn registry
are refused (exit 3), unreadable node folders fail closed (exit 4), and
confidential nodes, builder logins, scopes and project words never enter a line.

The put is the earliest any road gives at or before the first build's start: this
login's queue log, or a build run's record (dispatch's `put_at`, read only on the
host that ran it; a claimed finish's put, or a retry's, is never the landing's, a
merge of two hosts' rows included). `trim report`'s kinds table (overhead-roi S3) splits
each dispatched landing's overhead by kind, in points of its initial build: the
first build's review rounds (round 1, round 2, round 3 and later, the narrow
round, from build-review's loop records in the usage data folder and each host's
copy, by the time each round was recorded; a vendor loop's spend stays unsplit),
retries, the skipper, the landing's main thread apart from its gate, and typed
work. Beside each reviewing kind it prints its rounds and their class-A a round;
then the same split by band (trim's own, from the code lines), builder and judge's
path (the rounds' stamps), with dollars a landing and per 1,000 code lines; a
cut's loop column prices the whole loop, an unsplit one included, and a finish
priced by its rotation row or its CSV share alone, or never read as a finish here
(typed in a fresh session, run on a peer), or typed branch spend past a finish's
end, reads its gate and its main thread unknown. Check runs are read from
the transcripts (a command whose word is `wharf-runs/bin/check`, never a quoted or
heredoc mention nor a read of the file such as `bash -n`, to the first tool result
showing its summary's last line: DONE or INTERRUPTED with counts, FAILED or REFUSED
beside check's own rows, or last in a call that read the summary or ran check; the
end its own call printed or read from its `--out` folder first, so two runs at
once keep their own; else its next check on any branch or round within 180 minutes; a summary read past six hours, no end), and the union of their
spans inside the put-to-merge wall; a landing with a run whose end reads nothing
stays out of the minutes and the share, and one with a session whose transcript
no collect read (a peer's finish, a CSV share alone, a row collected before S3)
reads its checks unknown; a skipper's allocated share, its work on main, is no
such session. The
put's reach prints a merge week. The escape line counts, over the last four merge
weeks, the confirmed S1 and S2 the loops' verifiers sent back as already on main
and the Traps added or re-dated on main, per 10 landings; rework within 7 days
is printed apart.

The vertical's `sources.queue` lists queue event logs, alongside `runs`,
`dispatch_logs`, `transcripts`, `usage` and `builders`; synced copies can be
listed too. Raw transcripts supply the time cut and costs before it, deduped by
request across streams, archives and forks after inherited records are removed,
with subagents included. For synced transcripts whose original checkout path
differs, the vertical's `transcript_roots` maps explicitly trusted absolute roots
to repository keys, outside `sources`: for example,
`"transcript_roots": {"/srv/peer/checkout": "team/project"}`. Only roots mapped to
the collected repository are accepted; a more specific foreign mapping remains
foreign. No mapping is inferred from a checkout's basename.
Queue events must identify the full repository key and
branch: old topic-only
events cannot prove which dated branch was put and leave wall time unknown.
Vendor end rows
carry their start and initial-cost snapshot; older rows without these remain
unmeasured where a cut is needed. `usage-report numbers` reads night ledgers
beside their verdicts under its data folder and the core log dir, dedupes peers
by outcome, fences each repo first, and reports the preceding seven complete
days by merge date. Weeks use trim's UTC ISO-week boundary. Re-collect to backfill
old ledgers; a later collect with fewer logs retains the richer measurement.
Peer joins retain request identities, so a partial read adds new calls without
erasing calls already measured. The earliest qualifying build across peers owns
the denominator; later builds are retries. A measured reviewer cut takes priority
over an inferred last-call cut for that same build. Rotation costs fill in a
finish session only when neither raw calls nor CSVs price it; either missing
rotation component leaves its cost unknown. Re-collect older ledgers to gain
this request and build evidence.
CSV coverage remains a cost floor even when only some raw calls are available.
Beside raw calls, CSV and raw are compared over the whole session (every branch,
main included), and the landing's branch takes only its raw share of the deficit
as `unallocated` (under $0.001 reads as the CSV's 4-place rounding); if that
remainder belongs to the initial build, its pre-cut cost is unknown. A host with
no build record retains its partial observation, including finish costs and the
put, until joined peer evidence establishes the dispatched cohort and denominator.

`knowledge-numbers` counts blueprint steps from either `steps` or legacy `blocks` in a
ship's plan record, with `steps` taking precedence.
Its interruptions cell uses the tool's JSON summary, including a measured zero. A missing reading
says whether the tool timed out, failed, printed no rows or returned unreadable JSON; the JSON report
keeps that reason under `interruptions_7d.error`. `--no-interruptions` leaves that slow half out: the cell says
so, and `interruptions_7d` is then `{"skipped": true, "why": …}`, with no `total` or `channels`.
The interruptions child gets `--timeout` at 90% of the outer wait (900 seconds by default, the child at 810).
A collector timeout keeps completed counts with `partial` and `timed_out` in JSON and a partial label in the cell,
where D-items and trust dialogs, collected last, read `not read` instead of 0; with no row at all it is an error.
Under `--scope`, project discovery and memory-name mapping list only member roots and their ancestors; registry
globs expand over registered keys, so an unrelated projects folder is never listed to find the scope's repos. A repo
kept outside the projects folder is found through a registered link, a link in the projects folder (to it or to its
parent) or one beside another member; stderr counts any other as not counted.
A transcript whose `stat` fails is in no count but `transcripts_skipped`; one that cannot be read still counts as a
session, and `transcripts_unread` says how many files' usage-limit hits are unknown.

`interruptions` dates document answers from their introducing commits across historical paths,
including edited renames. A delete/add that cannot be followed, or a shallow history that cannot
prove an answer's date, stays outside dated windows. `--days 0 --list all` retains those answers as
`undated` (`ts: null` in JSON); a recommendation's date never substitutes for an unproved answer date.

`interruptions` also counts the transcripts other hosts' mirror holds (wharf's `tend --mirror`), so its ask, hand-off and
repeat rows cover every mirrored host; the permission log, relays, gate corrections, memo items, trust and run records are
this host's alone, and its closing line (`coverage` in JSON) says so with each host's copy age. A row two hosts hold counts
once, as this host's. A confidential scope's mirrored transcript is never read, and its own `--scope` pass reads no mirror;
an open `--scope` keeps a mirrored transcript by its repository. A mirror no registry can judge is left out and the result
is `partial`.

`interruptions --scope S` selects member transcript folders and memo files by full checkout
paths before opening them. A flat archive folder whose basename a registered repo outside the
scope shares is omitted, as is a live folder (or its worktree folders) two registered repos' paths
slug alike and an unreadable transcript source, with `partial: true` and a fixed
`unavailable_sources` label in JSON, a stderr line and exit 0. The shared logs no repo owns
(attention, outbox, run records) are read and each record judged by the core fence, the old
post-filter's verdict. A member's transcript keeps the post-filter's verdict per row, a session
that moved to another repo or started in a member's subfolder included; lines written while its
cwd was another confidential scope's are skipped unparsed, bar the answer to a question asked
before the move. A
session started outside the members that moved into one is not read (its folder is another
repo's): 2 of 1,192 rows on the regatta scope over 7 days (2026-12-20).
`--timeout SECONDS` (none by default; positive, at most 3600) bounds collection; a timeout retains
completed, fenced channels, sets `timed_out: true` and exits 4. Complete output retains its
existing shape and exit 0.

## crew-report

`crew-report week` prints one ISO week: per project, the prompts the owner typed into Claude Code
and the minutes they span, the time spent reading the replies they answer, the voice recordings about the project, the time actually spent on the
docs' course pages (measured reading), an estimate of the reading the week's new docs would take,
and the week's model cost when usage-report is found; then the week on one clock, the overhead spread
over the other projects, and the owner's own lines against their targets.
Zero tokens and stdlib only. It writes its report and its cache, and its drain (below) writes
keel's `reads.jsonl`; `CREW_REPORT_NO_DRAIN=1 crew-report week` is the pass that changes nothing
else.

```bash
crew-report week                                  # the last complete week, to stdout
crew-report week --week 2026-W42                  # one week
crew-report week --week 2026-W42 --until 2026-10-18T15:17   # a replay cut short; prints only
crew-report week --write                          # <reports>/<week>.md, and latest.md for the last complete week
crew-report week --write --publish                # the weekly job's flags: the files to publish too
crew-report week --this-host                      # this Mac alone: its calls' cost, no mirrored host's minutes
regatta attribution add PROJECT                   # count this session ($CLAUDE_CODE_SESSION_ID) to PROJECT
regatta attribution add PROJECT --path 'repo/.claude/worktrees/topic'   # every session under a folder
regatta attribution list                          # the rows (the core's verb; the report reads them)
```

**Whose hosts.** The cost covers every host usage-report collects. The minutes cover this Mac and each host
whose transcripts wharf's mirror holds, read through the core's `mirror_transcripts`: another
username's session (a home under `/Users` or `/home`, or `/root`) lands on its repo's row, a session both hosts
hold counts once, and a confidential scope's mirror is never read (a prompt typed in its repo from an open repo's
mirrored session is on the `?` row). A host with interactive calls in the week (a
dispatched build's too) that is not pulled is named on the `unmirrored_interactive:` line with the calls and cost of
its sessions no transcript read here holds (one `pickup` moved here once is held up to the day of its last prompt
here; a confidential scope's, or its node's, as `(confidential)`), so a row short of minutes is not read as an idle
week. Only a host `wharf/transcript-mirror` names, its folder here, counts as pulled whole. One that pushes its own transcripts sends
some of them, so its sessions that stayed home, or whose copies aged out, are on that line. A pulled host
whose mirror folder has another name (its ssh alias) is known while a pulled folder no host of the week has for its own name holds
more sessions with calls on it alone than on any other host. Where two hosts tie, or none of the folder's own host's
sessions is held, the calls cannot tell whose folder it is: a tie names both, the other case may leave a host out.

**What counts as typed.** A user event with `origin.kind == "human"`, or a local slash command
(`/model`, `/login`: they carry no origin) typed in VS Code or the CLI. Everything else is
counted separately and shown under the table: relays (the Session-tab message, Talk answers),
interrupts, AskUserQuestion answers, task notifications, hand-backs, and machine starts. A
machine start is a prompt a launcher sent with a human origin. The defaults cover dispatch's
unattended preamble, autofinish's `/finish … --unattended` and a pickup prefill, and config adds
more. The core's `transcript.machine_start`, the one list of launchers' words, judges beside them (a
skipper's relaunch, a merge run, a one-word probe; `weekly`'s words are the owner's too and stay). So
do prompts that reach two sessions less than a second apart: a launcher's. A session that opens
unattended, by the config's patterns or the core's `LAUNCHED`, counts nothing.

**Time.** One timeline per project. Prompts no more than 20 minutes apart count as time, a longer
gap is a break, and a burst adds only its reply, below. The 10- and 30-minute gaps print beside it for
sensitivity. Weeks are ISO weeks in the local zone, so a gap across Sunday midnight splits there.
A session started in a repo's subfolder counts for the repo.

**Replies.** A typed prompt also covers the time before it that went on the reply it answers: the
words of the session's last assistant text at `words_per_minute`, plus the prompt's own at 40 a minute
(150 words at most: past that it is a paste), never longer than the reply had stood, 10 minutes at
most. It is one union with the prompts, so a prompt inside a run adds nothing and a lone one adds its
minutes; the `replies` column is what it adds. A session's first prompt answers none, nor does a
command the app ran itself (`/exit`, `/model`); a second prompt after the same reply, in a fork of the session too, adds
its typing alone; and the cache keeps word counts, never text.

**One clock.** The total counts each project's own time, so an hour with two sessions side by side
is two project hours. `On one clock:` is the union over all the projects.

**Overhead.** The projects `overhead` lists are spread over the other rows in proportion to their
time: a second table gives each row's direct time and its time with the overhead, and the line under
it the overhead's own total and the factor. A week with no direct time says the overhead is not spread. A
project of a confidential scope is no overhead: it stays in its scope's row, and the report says so.

**Lines.** `lines` is the owner's own split of the week: each entry a name, a `target` in hours and
the `projects` or `scopes` it sums, printed as `| line | target | direct | with overhead |`, then
`everything else`. A line that names no source (conversations), or a scope that lists no repository, reads "not measured", never 0, and so
does one whose scope is not in the registry or cannot be read. A confidential scope is summed whole,
by the scope's name; a project of one, named alone, is refused. An overhead project on a line adds
nothing to it: its time is in the spread.

**Sources.** Every Claude login dir in the accounts registry (`$ACCOUNTS_FILE`, else
`lighthouse/accounts.json` in the regatta config dir; Orca's logins through the core), else
`~/.claude`; plus the transcript archive. Each real file is read once, and events are deduped
by `uuid` because the archive copies live files.

**Recordings.** `notes` is a folder of idea notes, each with front matter `recorded: YYYY-MM-DD
HH:MM`, `audio: <path>` and optionally `size:` (bytes, or `39.9 MB` as the notes write it) and `by:`.
Only a voice recording's note counts: `audio:` names an audio file (`.m4a`, `.mp3`, `.wav`, `.aiff`,
`.aifc`, `.caf`, `.mp4`, `.ogg`, the ones sextant's `sparks` takes), and a `source: written note` with no
`size:` is a written note. `notes_by` lists the `by:` values that count, case-blind; empty, the
default, counts everyone's. A note with no `by:` always counts (`sparks` writes it only in a split
inbox that names a `speaker` or `people`); its other values `both` and `unclear` count only when listed.
The Recordings line says how many of the week's matching notes `notes_by` left out, and how many
folders and notes under `notes` could not be read: counts only.
A project's `terms` (case-blind regexes)
select its notes by title, file name and body. Notes are grouped by audio file: a file counts once
per project, and two different files with the same `recorded:` minute both count (the second is
laid back to back before the first). `audio_roots` maps a prefix to a folder: an `audio:` path that
starts with the prefix is looked up under the folder. A file's length comes from `afinfo`, else
`ffprobe` (also looked up in `/opt/homebrew/bin` and `/usr/local/bin`, which a launchd job's PATH
lacks), else `size` x 8 / 64 kbit/s, marked est. in the report, else 0 and "n files unresolved".
The recording is the interval `[recorded - length, recorded]` in the local zone. Recordings and
prompts are one union per project, so the total counts talk during a session once. The report
names counts and minutes, never a title, term or file name. `CREW_REPORT_AFINFO` names a script
to use in place of `afinfo`, for tests.

**Estimated reading.** The `est. reading` column is for reference and is never added to the total.
For each project the repos in `projects.<name>.repos` (default `<projects_root>/<name>`) are asked,
across all refs, for the `*.md`, `*.html` and `*.htm` files added in the week by author date (the
log is widened by a week because the repo filters on the committer date); each path counts once. The
text is the file at the newest ref that holds it, not the add-commit. Files matching `exclude`
(basename anywhere when the glob has no `/`, a path glob otherwise, `**` allowed) or the project's
`reading.exclude` are skipped. Words: prose 1.0, fenced code and table rows 0.5, link text kept,
URLs and markup dropped, at `words_per_minute`. HTML is rendered by headless Chrome (`--dump-dom`,
5 s of virtual time) from `chrome`, else the standard macOS app path or a Chrome on PATH; with
none, or if it fails, the file is stripped statically. The report counts "docs added: n" per
project, and how many HTML files were rendered or static.

**Measured reading.** keel's course page for a doc emits a heartbeat a minute while it is visible and
touched; keel files each as a row of `reads.jsonl`: `{"doc", "repo", "branch", "path", "ts", "who"}`,
`ts` the event's own time in UTC (ending in Z; epoch seconds are read too, as `opens.jsonl` writes them), `who` the viewer's display name. A row says the
viewer was active on that doc's page in the minute up to `ts`. `reads` is a list of such files
(default `["~/.local/state/memo/reads.jsonl"]`, so a copy pulled from another Mac can join).
Per project and doc, heartbeats no more than `read_gap_minutes` apart (default 5) are one run
spanning `[first - 1 min, last]`; a gap over it is a break. Two tabs, or two docs of one project, in
the same minute are one minute. The project is the row's `repo` mapped as a prompt's working folder
is (a repo outside `projects_root` is the "?" row). A run is split at Sunday midnight like a prompt
gap, and `--until` drops the rows after the cut.

- The `reading` column is the project's measured minutes. The total is prompts, replies, recordings and
  measured reading as one union, so reading a design while its session waits counts once: under
  the table, `reading raw: n min` is the reading before overlap removal (each doc's runs summed) and
  how much of it the prompts, replies and recordings already held. The 10 / 30 columns move the prompt gap
  only; reading stays at `read_gap_minutes`.
- `est. reading` stays a reference column and is never added.
- `viewer` is the `who` to charge. Empty counts every viewer and prints the distinct count; set,
  another name's rows are never charged and print as `other viewers: n min` (minutes only, never a
  name). The filter is the display name, not an account.
- `docs added: n; with a course: m` per project: m is the added docs with a heartbeat row in the
  week, so the gap between the two reading columns can be read.
- `drained: <time>` when this run's drain succeeded; `newest heartbeat: <time>` is the newest row
  in the files, and a line says when there was no drain this run and that row is over 6 h old.
- `Opened without a heartbeat (docs): <project> n`: docs whose page keel logged an open for in the
  week (its `opens.jsonl`, beside each reads file) with no heartbeat: a page deployed before it
  learned to heartbeat, or heartbeats refused. With `viewer` set and no minutes while docs were
  opened, the count of distinct names in the rows is printed (never the names).
- **Drain first.** `week` starts by running `keel sheep drain` once (keel found through
  `common.tool("keel")`, 300 s at most, in an empty scratch folder: a keel without the subcommand
  reads "drain" as a doc to deploy) so the rooms' heartbeats are in the file. Any failure,
  including a keel that has no such subcommand yet, is one line in the report (`drain: failed — …`,
  `drain: keel not found`) and the report goes on with the file as it is.
  `CREW_REPORT_NO_DRAIN=1` skips it; the tests set it.
- **Not measured**, and the estimate does not stand in: calls, reading on GitHub or in an editor, the
  comment box on the page, a doc with no course page (notes, rules, transcripts; a Mac without the
  CLI), a page not redeployed since it learned to heartbeat, and a course re-read after its branch
  landed and keel pruned the pin (about 14 days). The report says so in one line.

**Attribution.** A prompt and a cost row belong to the project their working folder names. Work done
in one repo for another project (a session in a lean repo, because the other's context is heavy) is
moved by the core's attribution file: `regatta attribution add PROJECT [--session ID | --path GLOB]
[--why TEXT]` appends a row and `regatta attribution list` shows them (the rows, the resolution rules,
the file and its `regatta/attribution` key are the core README's; this tool asks `common.attribution`
for each prompt and cost row and keeps no rules of its own). A `path` glob is matched against
`projects_root`. A subagent's cost follows its parent's session. Time and cost move together, and show
in the target's row. usage-report's rows carry only a project key, so a `path` row is matched against
each folder the row's session worked in, read from its transcript (the key itself when the session is
not on disk; usage-report strips a worktree part from it, so there only a repo-wide glob moves cost). One line under the totals says what moved:
`attributed: <n> sessions, <m> path rules — <minutes> min, <cost> moved` (minutes gross, per source
project). `regatta attribution add` checks a PROJECT and a `--path` against the core's projects folder
(`regatta/projects`): keep `projects_root` the same folder, as both defaults are. The rows name sessions, so the
file is private state: it is never published with a report.

**Config.** `$CREW_REPORT_CONFIG`, else `plumb/crew-report.json` in the regatta config dir. Without
it the defaults apply: prompts, and measured reading when `reads` holds rows; gap 20, sensitivity
10/30, read gap 5, every viewer, no recordings.

```json
{"projects_root": "~/projects", "transcripts": "~/projects/transcripts",
 "reports": "~/.local/state/regatta/crew-report", "tz": "",
 "gap_minutes": 20, "sensitivity": [10, 30],
 "machine_prompts": [], "unattended_prompts": [],
 "notes": "", "notes_by": [], "audio_roots": {}, "chrome": "", "words_per_minute": 200,
 "reads": ["~/.local/state/memo/reads.jsonl"], "viewer": "", "read_gap_minutes": 5,
 "publish": "", "cache": "~/.cache/regatta/plumb", "confidential_rows": "scope",
 "exclude": ["TODO.md", "AGENTS.md", "CLAUDE.md", "README.md", "CHANGELOG.md", "**/sources/**", "docs/handoff/**",
             ".claude/rules/**"],
 "projects": {"<name>": {"terms": [], "repos": [], "reading": {"include": [], "exclude": []}}},
 "overhead": [], "lines": [{"name": "<line>", "target": 10, "projects": [], "scopes": []}]}
```

A project with prompts but no entry still gets a row; an entry adds terms, repos, excludes and
includes (`reading.include` brings a doc back over any exclude). A key
set in the file replaces the default whole, so `"exclude": []` removes every default exclude.

**Privacy.** The report holds aggregates only: no prompt text, note title, file name or session
id. The first-prompt line names slash commands, and a text opening by `(text #<digest of its first 40
characters>)`, so a launcher's repeated preamble shows as one count without its text.

**The fence** (confidential-reach S3, 2026-10-26). A project whose checkout, or a repo its entry lists,
is a confidential scope's (the core's `gather_fence`), and one in a folder holding a confidential
checkout, is counted in every total and named nowhere. Its row, its recordings, its reading lines and
its sessions among the first prompts read `(confidential #n)`, numbered per scope: every project of
one confidential scope adds up to one row (scope-rows, 2026-11-07), each figure the sum of its
projects' as they were counted alone, so every total is what per-project rows gave. An attribution row
that moves a session or a path onto such a project lands on that one row, time and cost together. A
project of two confidential scopes is a row of its own, and so is a fenced one whose scope cannot be told
(a registry that cannot be read fences every project, each its own row). `"confidential_rows": "repo"`
keeps the earlier shape: a numbered row per project, and the sessions opening in any of them as one
`(confidential)`; another value stops the run. A project in no scope, or in a scope that is not
confidential, is named as before. `?` names nothing and stays.

**A scope's own report** (usage-report's reports rule). `week --write` also writes each confidential
scope's own report into its node: its projects by name, its rows alone, their total the figure of its
one row in the shared report, and the openings of its sessions by name, to `reports/crew/<week>.md`
(and `latest.md` for the last complete week) under its anchor, the scope's first repo as checked out on
this Mac, which its checkout ignores (`info/exclude`). A week with no row of the scope writes nothing, bar a
node that keeps its reports already: it gets the week's file with no rows, so its `latest.md` never stays an
older week's. A scope's entries are read as the core's `entry_takes` reads them: an absolute path counts as its key
(linked spellings included), a glob as the registry's keys it takes (an absolute glob writes no node
report until issue [fence-abs-glob]). The rows and the node are judged by the week's one registry
read. Never published; the week's other lines (the
attributed line, what was not counted, measured reading) stay in the shared report. Written only
where the fence calls the folder the scope's, never through a link that leads out; an anchor not on
this Mac, a registry that cannot be read, or ignore protection Git cannot verify writes none and says
so without a name. Literal path characters are escaped in the exclude pattern; an anchor without a
checkout never writes a report into an enclosing open repository (the checkout git finds above the
anchor must be the anchor, a checkout the scope lists, or one the registry does not list under any
spelling of its key, and so must the checkout whose exclude is written, the main checkout of a worktree). A relative scope entry names keys under
the projects folder alone, never an absolute path. A project of two
scopes is in neither node's report. Group membership includes the core's discovered Git worktrees
for every expanded scope key and unregistered literal root, including relative aliases and
absolute-glob matches, even outside their checkout and the projects folder, and the folders a scope glob
takes on disk, and compares literal roots with group paths in both directions, including equality after
resolving links. Destination ownership also resolves other scopes' literal entries and glob prefixes,
including unregistered aliases of the anchor or reports folder, and checks the same expanded roots
and discovered worktrees used for group membership. Glob-owned checkouts are found through a
bounded directory census that reads metadata alone, including unregistered checkouts and aliases
and a matched subfolder's containing checkout. It stops at a matched checkout (a nested checkout's
own outside worktrees are not looked for, as for a literal entry) and counts folders only; its
worktree discovery never climbs to a repo at or above the projects folder or HOME: membership asks a
bounded `scope_match` (the core's `scope_paths` under those ceilings), and only whether a project is
fenced at all is the core's own `scope_match`, which may climb, and so fences more, never less. A
registered checkout not on this Mac has no worktrees to read and fails nothing. The census prunes a
folder's children by name before it reads any, so a link elsewhere (into a hung mount) is never touched,
and it never follows a link. A link the glob could take is a suspect: its own path and its target as the
link names it (never resolved) and, when that target is a checkout, its worktrees (read by git in a child
abandoned after 10 s). A suspect under a folder the census read (a checkout's `.env` link to a file, a
loop back into it) leaves nothing unread; any other makes each project near it its own unattributed row,
in no node, and no node report is written into it. The rest of the census stands and the nodes are written.
A glob with a wildcard before a later path part (`*-x`, `*/name`) walks the checkouts it does not take
in full, and one taking a checkout's children (`<checkout>/*`) walks that checkout's whole tree: on a
real machine such a glob can exhaust the bound, and then no scope report is written. Unreadable
directories, a checkout git refuses or an exhausted bound fail the census: it fences by text, reading
nothing more, so each project the fence calls confidential, each a confidential glob could reach and
each near a link met before the failure is its own unattributed row (any other project stays named),
and every node's named report is withheld: a node is judged by the week's one census. Each destination filename, including
`latest.md` when written, is checked in both lexical and resolved form before ignore-file changes or
report writes. Full paths and uncollapsed relative forms are checked alongside repository keys,
so filename claims beneath a checkout's own worktrees folder retain their meaning. usage-report keeps the same rule for
its daily report, adds a count per scope
(a confidential one by its place, `(confidential scope N)`), and writes each confidential scope's own,
named report into its node, `<anchor>/reports/usage/` (usage-report's docstring). A host's push sends its
day CSVs and its loop, gate and dial records (`build-review.jsonl`, `review-gate.jsonl` and the core's dial log
as `limit-changes.jsonl`; overhead-roi S2) under the same rule: a confidential scope's row or line stays on the
host, and a registry that cannot be read sends nothing. A pull fetches the two logs, and from a host it reaches over
ssh the dial log too, raw, as it fetches the CSVs (`review-gate.jsonl` without its findings' words). Embedded paths and confidential GitHub names in record text
are fenced too, including unregistered bare names a top-level pattern matches, Markdown emphasis, `file:line[:column]` and `file#L12-L15`
references; an unencodable record
stays on its host without stopping the other lines. Relative references are also judged against the record's
repo and worktree. Validated confidential record paths fence their whole session across CSVs and every record
file before export, with that taint retained in the pushed session state. The hourly push repeats the fence even without changed
CSVs, so newer Codex rollouts and thread stores can remove a newly confidential session. Verified session taint (a
record's, a Codex transcript's, or one saved from those) can send header-only days and empty records to remove the
prior export; an unreadable registry still sends nothing, and a push whose every row is dropped on the CSV fence's own
verdict is refused, the target keeping its copy, as that taint is saved apart (`csv_hot`) and vouches for no empty
export; where some of those rows are a verified session's, the records still go (`calls/` excluded, so the target's
days stay as they were) to remove that session's earlier lines. A path in a record is also judged by its part after
any `projects` folder, whatever stands before it (the home variable, `~user`, another root), and a cached clean verdict holds
only while the confidential scopes' checkouts and worktrees on this disk are unchanged. Saved taint never shrinks: after a registry that fenced too much is fixed, `rm <data>/<host>/.pushed-sessions`
is the reset. A record that will not read keeps its old copy only at a target already sent; a cleanup mirror removes it.
Colon-prefixed relative references are judged too. When session taint expands, each target loses protection for
pruned historical days until its cleanup transfer succeeds; a failed cleanup remains pending on the next push. Taint
survives a fence change; a session state file that will not read refuses the push. Each record line's path verdict is
kept under the fence print, so an hourly push judges only new lines. A day CSV row is judged as the render judges it:
the outside-projects rule is for record lines only.

Every host's tick also publishes a fenced, closed-key copy of the last 14 days onto its own ref on the queue's home,
at most every 6 hours (`usage-report publish`), with a `copy.json` naming each class that did not read there (`left_out`), the days it holds (`window`), whether rows wait for one (`held`), and a verdict log with a torn line (`torn`). The tick also
fetches every host's copy into `<data>/refs/<host mark>/`, at most hourly and whatever `pull` lists (`usage-report pull --refs`),
and stamps `<data>/refs/.fetched`: the last fetch the home answered, and each copy's commit, time and host. `<data>/<host>/` stays the ssh
road's, whose `--delete` never reaches `refs`. A node's `tick --export` writes its fenced copy under `<data>/export/<host>/`, including `build-review.jsonl`
beside the gate and rotation logs. Loop rows retain their rounds and findings only when their repo, text and
session pass the export fence; a confidential loop also fences that session's calls and other records. The night
pull reads this export alone, with deletion, so a loop log removed by a newer fence leaves its night copy too.
A run record leaves with its plan (`put_at`, `why`, `work`, `fix_round`) and the optional links between the runs of one
piece of work; they and the sizing stamps on loop, gate and rotation rows pass one set of validators (`RUN_INPUTS`,
`SIZE_STAMPS`), which `trim` reads its local rows through too: closed words, counts, references and digests, what does not
read as null.
Its embedded-path verdicts are kept beside the held list, outside the pulled folder, under the fence and disk
prints, so an unchanged line is judged once.

A pull preserves records inside the requested host folder. Parent and home logs fill missing records only
when a remote source's SSH hostname matches that folder; a local source supplies its in-folder records only. A relay or an unreadable hostname supplies only its in-folder records; a different `USAGE_HOST`
override grants no parent-log ownership. The check is read-only and bounded at 15 seconds.
The staged merge compares checksums, so filtered contents replace old records even when size and mtime match.

Each host's `pull` list in `plumb/usage.json` takes source strings, whose CSV folder must answer. A source that
supplies records alone must be declared explicitly, for example
`{"source": "me@node:logs/node1/", "records_only": true}`. Only literal `true` permits a missing CSV folder,
and only when that source has never supplied CSVs and at least one record answers. A readable dial log never
stands in for a CSV-producing peer's missing spend or permits a partial weekly ratio to be committed.

**Publishing.** `publish` is `""` (the default: the report stays on this Mac), `"vault"` or `"data"`,
the scope of lighthouse's `publish` tool. With `--write --publish` (the weekly job's flags) and a
scope set, `crew-report` runs that tool (found through the core's `common.tool("publish")`) on the
files it wrote, for Google Drive alone (`--dest drive`: under launchd the network-volume copy never
lands, `python3` lacking Network Volumes access; so publishing needs `lighthouse/drive` configured),
and its output lines go into the job's log. A hand `--write` never publishes: a
published file has one publisher, the job, and says so in one line. A person's hours per project are private: choose
`data` only for a share whose members may read them. The tool absent: the report's last line
reads "publish: lighthouse not installed — local only" and nothing else happens. The tool failing
or timing out: one `publish FAILED` line in the log, the local files stand, the exit code stays 0.
The tool places a file by its path under the projects folder and refuses one outside it, so a
deployment that publishes sets `reports` to a folder there (the tool's own root: `~/projects`, or
its `PUBLISH_PROJECTS`); the default, in the core's default state folder, keeps an unpublished
report off every share.

**Cache.** `cache` is a folder (default `~/.cache/regatta/plumb`; `""` turns it off) holding two
things a weekly pass would otherwise recompute, so that it stays under two minutes as the transcript
archive grows. `render-v2.json`: the word count of each rendered HTML doc by the hash of its text,
so a doc is rendered once, ever (renders also run four at a time). `transcripts-<digest>.json`: for
each transcript file, by real path, size and mtime, the prompt candidates in it: time, working
folder, kind, a digest of the first 100 characters and whether the launcher patterns match. A file
is read again only when it grew or changed, and the digest in the file name covers the patterns,
so editing `machine_prompts` starts a new file. No prompt text and no doc text or title is stored.
Deleting the folder is always safe. Measured on a week of 1,800 transcript files (6 GB) on a loaded
Mac: about 90 s with an empty cache, 6 s with a warm one.

## asks

The owner's typed asks as the weekly loop's miss signal: every improvement the owner has to ask for by hand is
evidence the loop missed something. Aurora's weekly night runs `asks run` once a week after the dream (no session,
about a dollar of gate calls); `asks numbers` and `knowledge-numbers` print what it found.

```bash
asks run [--days 7] [--no-model] [--dry-run]   # the week's pass: intake, sieve, gate, themes, match, ledger
asks numbers [--json]                          # asks per 100 prompts, detectable share, repeat share, recall, cost
asks baseline [--corpus DIR] [--model]         # replay a labelled corpus; agreement per dimension, counts only
asks ship <theme> <ref>                        # a mechanism shipped for a theme
asks merge [--dry-run] [--force]               # the theme ledger's merge pass: one evolve.theme call a month over the slugs
asks cusum [--days 60] [--json]                # the memo-acceptance CUSUM replayed on the owner's answers, timestamp order
asks golden add|list|check                     # the fixture behind a change to the evolve.ask prompt or labels
```

`run` reads `week-digest --json` (a confidential scope's sessions are counted and never opened), drops what a launcher
typed (the core's `transcript.machine_start`, the rule week-digest applies first), and classifies every other prompt through the gate's rows `evolve.ask` (target, kind, level, detectability: one
batched call each), `evolve.theme` (a slug naming the need) and `evolve.match` (a detectable ask against the findings
dated before it, idle until a findings folder exists; an ask an earlier pass left unjudged is tried again while the
digest holds it, and `numbers` prints recall beside the eligible, the matcher's J and the not-yet-matched counts; a
prompt an earlier pass left to the sieve is classified again once the gate answers). The ledger in plumb's state dir (`asks/`, or `ASKS_STATE`) holds
ids, labels, counts, model theme slugs and short unsalted word hashes, never a prompt's text (a word list can reverse a hash: the state dir is the owner's alone); a prompt from a guarded repo (jev's GUARDED) is refused per repo and keeps the sieve's labels; with a gate row off or failing the sieve's labels stand and each row
says so. The prompts and label set are the owner's to change, not the loop's.

The model names one need with different slugs across weeks (255 slugs over 386 asks on the first baseline), so the
repeat share reads low until a merge pass groups them: `merge` sends the slugs (never the owner's words) to the
`evolve.theme` row in one call, folds each group into the slug most sessions raised, and keeps old → kept in
`theme-merges.json`, which `numbers` follows. `run` makes the pass itself once a month, for a ledger of twenty slugs
or more; a group of more than thirty slugs is held, not folded. `numbers` reports G1's rows apart: recall of the E
asks and of the N asks (an N sensor never moves E's), residual asks per 100 owner prompts, and lead time as the
finding's day minus the ask's, negative when the loop was first; J, unknown and not-yet-matched asks are counted
beside them. `cusum` replays the per-item CUSUM (slack 0.10, threshold 8 items, trailing eight weeks) on the owner's
memo and chat answers in the order of their timestamps, with ties by id; it says whether it would have fired and how
high the deficit went, and how high a day's overrules read first would have taken it (the replay that fired).
`golden` is the Ring 0 fixture: `golden/manifest.json` holds ids and the owner's verified labels, the prompts' text
lives only in the state dir (`add` writes the manifest of the checkout the tool runs from, and refuses one on `main`, what the shims run: run it from a worktree, or name the file with `ASKS_GOLDEN`), `add` refuses an unattended run, and `check` runs the live prompt and labels over the
fixture and exits 3 under precision 0.80 or recall 0.85 of the detectable class (E or N), 4 when it cannot tell
(fewer than thirty labels with their text, a gate that gave nothing). The bars are provisional.

## Private values

Nothing here names a host, a login, an account or a person. What is private reaches the module as
files in the regatta config dir (`$REGATTA_CONFIG`, else `.config/regatta` in the home folder),
written by whoever installs the modules (on the owner's Macs, the overlay's `bootstrap.sh --config`).
plumb's own keys are under `plumb/`; the rest are the core's or a peer's, read here as their owner
writes them. Each keeps the environment override it had; an override is never exported.

| Key | What | Read by | Override | Absent |
| --- | --- | --- | --- | --- |
| `plumb/usage.json` | usage-report's settings: per host the renderer, its pulls and pushes, the notifier, the data folder; the NAS share, the reports folder, the plan, the watched projects ("shares") (a link) | `usage-report` | `USAGE_CONFIG` | every host collects, none renders, pulls, pushes or sends; where the overlay is installed, one line on stderr |
| `plumb/dispatch-host` | `<host>:<ssh alias>`, the Mac dispatch runs on, whose logs G3 reads | `knowledge-numbers` | — | the first line of `wharf-runs/ssh`, said on stderr; neither: G3 not measured |
| `plumb/widget-hide` | labels whose card the limits widget leaves out, one a line: a login's label or an Orca agent's name (`cursor`); a hidden registry login is not probed, so its cached reading ages for every `--cached` reader (pick probes for itself); a line `<agent>:<family>` (`antigravity:Claude/GPT`) drops one bucket family of that card from the widget's call (account's `--hide`), its 5h and week taken from the rest; nothing else passes it | `widgets/claude-limits.jsx` (passed as `account limits --hide`) | — | every card shown |
| `plumb/owner-time` | one line, `block=5,gap=10`, either of them: the minutes at the end of a run of messages, the minutes of silence, or away from VS Code, that still belong to a run | `day-resources` | `OWNER_TIME_DIR` (the folder of the times the hook and the board log) | those two |
| `plumb/tier-rules` | where the tier table lives, as the tier hint names it (its words, one per line) | `tier_check.py` | — | "your model-routing rules" |
| `regatta/log-dir` | the core's log folder: usage data, the attention log, the benches' data | every tool | `USAGE_DATA`, `ATTENTION_LOG_DIR`, `BENCH` | `~/.local/state/regatta` |
| `regatta/projects`, `regatta/guarded` | the projects folder; the repos whose text never leaves the Mac (the core's) | `interruptions`, `knowledge-numbers`, the benches, `crew-report` (its fence), `usage-report` (a confidential scope's anchor, where its node report goes) | `INTERRUPTIONS_PROJECTS`, `CORPUS_ROOT` | the home folder's `projects`; none guarded |
| `atlas/layer`, `atlas/vault` | the two knowledge repos: name, checkout, the variable that moves it (atlas's) | `knowledge-numbers`, `usage-report` (the ratio's commit), `bench/decisions` | the variable the key names | their numbers say not measured; the ratio is written, not committed |
| `atlas/records` | the checkout whose `docs/` holds the records (regatta's since coding-scope S7): the Course and Wharf goals' entry docs | `knowledge-numbers` | `ATLAS_RECORDS` | the counted checkout's `docs/` alone (with the key, where the records' checkout lacks a doc) |
| the scopes registry (wharf's `repos.json`) | which scopes are confidential: both reports' fence | `crew-report`, `usage-report` | `CLAUDE_REPOS_JSON` | no scopes, nothing fenced; unreadable: everything fenced, no node report |
| `lighthouse/accounts.json` | the login registry (lighthouse's) | `usage-report`, `interruptions`, `knowledge-numbers`, `tier_check.py` | `ACCOUNTS_FILE` | one login: the default config dir |

## How it runs weekly

```bash
sh <this module>/install.sh --check       # what crew-report will read, and whether the job is loaded
sh <this module>/install.sh --schedule    # write and load the weekly job
sh <this module>/install.sh --remove      # unload it and delete the plist
```

`--schedule` writes one launchd agent, `dev.regatta.plumb.crew-report` (`PLUMB_LABEL` names another),
that runs `crew-report week --write --publish` on Mondays at 07:30 local time, after usage-report's morning
render so the cost CSVs are complete. A Mac asleep at 07:30 runs it at the first wake. Its PATH
holds `/opt/homebrew/bin`, `/usr/local/bin` and `/usr/bin`; its log is `crew-report.log` in the
core's log folder (`regatta/log-dir`, default `~/.local/state/regatta`). The plist records the path
of the `crew-report` it was installed from: run the script from the main checkout or the installed
plugin, never from a worktree that will be removed. `PLUMB_LAUNCH_DIR` (default
`~/Library/LaunchAgents`) and `PLUMB_LAUNCHCTL` move the plist and the launchctl it calls; the tests
use both and never touch the real ones. Nothing runs the job until someone runs `--schedule`.

## Without GitHub

`crew-report` reads transcripts, git and the config dir without GitHub. `day-report` also reads pull requests
and the logbook through `gh`; `--no-gh` skips those reads and marks both sources unread while writing the report.
