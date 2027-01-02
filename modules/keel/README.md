# keel — decisions batched, answered inline, taken back as commits

A doc asks its owner for decisions as a numbered D-list (`➤ Recommended:`, an empty `➤ Answer:`);
the owner answers in the doc, on its form page or its spacesheep page, and the answers come back
to the session as commits. Was `memo` until 2026-10-14; moved in from the overlay on 2026-10-19
(regatta-modules B4).

`keel list` also reads a published rolling backlog directly from cached Course-branch refs and
its pin or `Routed:` identity. No checkout file is created or required. Such a row uses its
`repo@branch:path` key as `path` and carries branch and Course-link metadata for Helm.

`list` and `open` also read directories named by a repo's `.claude/workflow.json` `records` list:
Markdown files directly inside each directory and one child directory deeper. A plain
`docs/` entry adds nothing to keel's own doc homes; a folder under it can be named itself. Existing doc homes,
the `docs/record/` archive and worktree deduplication keep their usual behavior. File entries are
ignored. A worktree uses its own workflow file when present, otherwise its checkout's.
The same key is autofinish's: in a repo with no `autofinish` key, a non-empty list turns its mode from
`off` to `records`.

The `sheep_pull` API lets plumbing writers opt into `separate_saves`: comments first, then one
receipt commit per accepted Save with its own viewer and confirmed items. Explicit confirmations
can leave the blob unchanged. An answer already prefilled on the old page gains no new author
from an unchanged echo. Progress is recorded per commit; branch receipts recover an interruption
before its pin update. A `save_prepare` callback may restore a retained item and return either its
text or `(text, filtered_save)` before merging. Ordinary CLI pulls retain their combined commit.

An ordinary session pull on a `claude/*` branch also repairs missing notes from retained room events behind the pin.
Preview shows the same repair; `--write` commits only missing slots, separately with their source viewers. Other Save
fields stay outstanding. An uncertain room read repairs nothing and says so; the pull's own answers
and notes still go in, and the next pull tries again. A note taken in before receipts existed may be written once more. A new explicit Save settlement names its full
event; an old timestamp-only line needs an unambiguous source, otherwise the note is replayed.

Owner questions at a finish stop use `keel stop add --source docs/design.md#S1 --question '…'
--option 'A=…' --option 'B=…' --recommend A --why '…'` (one shell line). This commits a linted
temporary handoff doc; `--doc <ask doc>` adds to one (never the branch's dispatch brief, which preparation removes). `keel stop line <doc>` hands it over and names
a missing Course page explicitly. After an owner answer is acted on and its matching
`> **Applied.** Built on A.` record committed, `keel stop fold <doc>` verifies provenance,
folds each answer beside its source and removes the ask. Commit those changes together.
Nonempty Open feedback, open steps and unmet musts in a reused brief must be settled first. Folding preserves
the source item's own final record and removes the ask's `.review` and `.save` sidecars; a concurrent Save refuses
the fold. An option changed since the owner's answer requires the owner to pick again.
`Stop-Doc: yes` and each item's `Stop-Source: D1 docs/design.md#S1` identify these docs;
every item needs its source, so `add` refuses to mark an ask doc already holding D-items written another way. `TODO.md` is the source when no design exists.
`keel landing` refuses a surviving temporary doc, including marked saved intent whose file was removed.
Startup callers use `keel landing --startup`: a committed owner answer with its provenance may start the
finish, whose curation writes the Applied record and folds; nothing is written, and the final landing gate is unchanged.
Folding requires wharf-runs' build-review
for its existing owner provenance check; with that peer absent it refuses without writing.

| Piece | What it does |
| --- | --- |
| `bin/keel` | the D-list: `choice` (a one-item scaffold), `lint`, `line` (the one hand-over line), `pull`, `status`, `step`, `list`, `open`, `build` and `serve` (the form), `sheep` (the page) |
| Reels in decisions | An HTTPS link to `.mp4`, `.m4v`, `.mov` or `.webm` before a decision's options draws a native video player above them, on the form and the hosted page. Signed query strings and fragments stay intact; repeated links draw one player. HTTP, file and SMB links stay links. Focused players keep their play and seek keys |
| A stood answer changed | `keel status` reads `overruled` when the closed Answer pick differs from the last reply's recorded pick, including origin's ahead box against local records. Prose holds as `part-stood`. Redo the work, then append `> **Applied.** Built on B.` as the last reply (`A + C` or `none` for `Pick: any`); put the story above that record. `keel landing` refuses with `overruled:` or `unread answer:`; an unread box needs the listed letter alone |
| `## Requirements` | a design's section after Goals (docs/keel-requirements-2026-11-14.md): `- **R4 · must** — <one sentence>`, an optional `Why:` line, `⚠` and `✗` sub-bullets, must, should or could (`dropped` once retired, an id never reused); a step names what it `meets:` (R and G ids, `<slug> R3` across a set). `keel parse` prints `requirements` and each step's `meets`; `lint` errs on an unknown or doubled id or a word outside the four, and warns on a must no step meets, a session's step that meets nothing, a ✗ between equals naming no D-item, the section past 600 words or 40 non-blank lines (its own cap, outside the doc's), and an architect's design dated 2026-11-16 (`REQ_SINCE`) or later with an Action plan and no section. A design carries it, a proposal may, research does not (agents/architect.md). On the Course page (S4) each R-line is a row with its flags and the steps that meet it ("no step" on an unmet must), under a head that counts them by priority and flag, each count a filter; a step card's Meets block names what it meets; a note on a row is keyed by its id, so it survives a rewording. A builder's cut (S6, D2-B) is a `- not met: R<n> — why` sub-bullet under its step, which `keel step` never rewrites: `keel parse` prints it per step (`not_met`) and per requirement (`not_met_by`), its row and the step's card say it with the reason, the head counts it as a filter, lint errs on an id the doc lacks and warns on a must, and `keel landing` refuses a step marked done that names a must not met |
| An Action plan's step | written in parts (docs/keel-requirements-2026-11-14.md S2): `- **S3 — <what>** — <one sentence> · session … · after: … · lines: <n> · meets: … · status: not started`, every field on that first line and `status:` last, so `keel step`, helm and wharf-runs read it as before; then its parts, one sub-bullet each, at most 30 words a part. `keel lint` warns on unsized, under-300 (unless the plan has one code step) and 1,000-or-more code steps (`session` or `project`, not `human` and not `lines: 0`) through wharf-runs' `blueprintlib.plan_steps`. The Course page draws the step as a card (`step_card_html`, S1): the title, the sentence, the parts (an old one-line step's clauses where it has none), `after:` chips, who builds it and the status. A builder's cut is a `- not met: R<n> — why` sub-bullet (D2-B). The agents' shared body teaches the same shape (agents/architect.md) |
| `keel lookout` | the watch over the docs with open items, one pass per 15 min from helm's ask poll: a Save on the page, an answer on GitHub, new comments, new words in a thread a session talks in → the doc's session hailed once (a pointer); no run in sight on any host (the host rule, routed comments S3: a host acts where the branch's run is — a live session harness names here, the queue's `running_on` — and leaves a run elsewhere, a recent checkpoint push no host here reads included, to its host — where that host's row on the fleet's hosts ref says its lookout acts (`lookout`, which lighthouse's hosts sampler reads from `keel lookout armed`: true armed with a pass within the hour, false disarmed, null armed with no pass that recent; lookout-dead-host), or says nothing; where it says false (`dark`), this host acts for it without writing the branch, taking the event as any actor does: the run harness reads there (or a live session the branch names there) is hailed there (a Save left on the page for it; a sheep wait here keeps the event), a stop is carded for that host, a page mark or a carded answer acted on here, a session moved there that harness does not read carded, and with no run read there, or no hail reaching it, the event waits, rule 3 acting here once the run ends, an event deferred there before included, after any claim or wait in between), a job the fleet queue holds parked for these answers (a `cap-review` park too) → that job resumed; a peer this host has no ssh road to, of which the queue, the hosts ref (which lists dispatched runs, never a typed session) and the branch's pushes settle nothing (`noroad`) → the Save committed onto its branch at once, its `Run-Owed:` line (the event, and every Save the commit settles) leaving the run to a host that reads every peer; so too where they name no run while `keel/lookout-take` is off, as no row names a typed session; the answers on the branch and an open step waiting on them, or new words in a talking thread, → a claim, one full pass, then a seed off the branch's tip and one run (`pickup seed --beside`, `dispatch`; the branch never written, bar a Save on a page drawn with Approve; a talk run's brief quotes the thread and answers it with `sheep reply`), else a card; an event gated the same way for an hour is a card too, once. Every Save is taken in, its viewer recorded (`Saved-By:`). Ships disarmed (`--arm`); `--status` lists the cards, the runs and the latency by event kind, from each event's own time to its act. `--only <repo@branch:path>` is the one-doc pass (lookout-realtime S2): the same judge, lock and memory for the docs named alone, their state merged per key, the full pass's stamp left as it was. A full pass gives the lock up between two docs to whoever waits for it, then leaves the docs read meanwhile to that pass; a Save whose session is idle here is committed, pushed and its receipt shown as soon as its page is read, before the other docs' pages, any other host or the queue is asked (the named docs' branches are fetched first, and pages are read in key order). Each pass's line ends with its seconds by stage (`lock wait`, `git fetch`, `page reads`, `judging`, `commit and push`, `hail` and the rest). Each row carries the event's host-independent `key` (a Save's page and seq, an answer's commit, a thread's newest comment) and its `at`. `keel lookout watch` is the always-on half (lookout-realtime S3; one per armed host, its standing job S5's): it tells a page's open tabs that a Save was received, will be retried or needed nothing (a `live_push`, no doc or pin written), it holds the pages this host subscribed to (`lookout-subs.json`, 12 at most; picked up within seconds of `keel line` even before `asks.json` polls) in `live_events` long-polls, sweeps every other page the pass reads one read per 5 s (plus a backstop over held pages from the reads that sweep leaves, a hold unanswered for a `hold` and a `sweep` first (a held page whose sweeps answer while its long-poll fails among them), then the stalest stream, so a stalled, dropped or 500-ing hold stream still reports a Save within a sweep or so where the ceiling has room — at D2-A's full load a silent stall waits for its abandon, a failing one then takes every other sweep read for two back-offs before it backs off itself, its hold woken once a sweep of it answers again — and first reads or pre-drained pins never swallow a Save as baseline), reads a page's comments every 10 s while a reader's heartbeat is within 10 minutes, reads the watched branches' tips with one `ls-remote` per repo every 30 s, and hands an event waiting on a working session again once that session idles — each change a doc key handed to the one-doc pass, so a Save reaches its hail in seconds. Its reads stay under `keel/lookout-ceiling` and its share of the key's (the sweep slows first, then the oldest holds drop); three failures in a row across pages back off (one page failing alone backs off by itself: its hold renews its client on a back-off doubled once at most and its probes slow after two back-offs; a page whose read stalled the sweep waits out its own back-off); a call that stalls is abandoned from outside it; it exits once disarmed. Its heartbeat, `lookout-watch.json`, is on `--status`, and the 15-minute pass cards a watch silent for 30 minutes, once. Subscribing (lookout-realtime S4): `keel line` in a session writes its row, `{doc, session, host, at}`, to this host's `lookout-subs.json` and says so; the judge names a row's session before the worktree's owner and the branch's trailer (so two docs on one branch reach a session each); of two rows for one doc, one whose session harness reads live on the doc's branch comes first, newest first, then the one whose session the branch itself names (its owner, a trailer on any of its own commits, never main's below its fork, a run record; never its skipper); where the host rule reads the branch's run on another host (`elsewhere` or `dark`), the first row whose session is live decides: live here, that session is told read only, with no take, so the run's host still acts (`elsewhere`, or `elsewhere-answer` for a GitHub answer: read, reply in a thread, leave the branch to that run; a Save stays on the page, the row's `host_rule` saying what was overridden), once: the row is `told`, not settled, so the event stays the run's host's and is carded after OWNER_TTL with nothing taking it, as a plain hand-over is; live on another host, the rule stands (never for a request, a stop, a page mark or a carded answer, nor where the rule reads none, queued, unseen or a host's unknown; where the fleet queue could not be read, a subscriber live here is told read only (`unread`: write the branch only once no run holds it), once, never beside a sheep wait holding the doc's lock, and the pass that reads the queue acts); a row whose session no host runs is passed over; a row older than 14 days is read by no one and dropped at the next write; `keel lookout subs [--json]` lists the rows with what reads each. A doc off a claude/* branch (a vault record on `main`, lookout-main-doc) subscribes no session, and the lookout hails none for it. Where a doc has no page (a guarded repo is never mirrored), `keel line` in a session starts its detached `keel serve` form with `--hail <session>`, which tells that session through hail, a pointer naming the D-ids, once a Save changes the doc; it reuses only a form that tells this session (its own, or the session's background serve). With no session id or no hail on the host, `keel line` says at once that nothing wakes the session on the form's Save and names the background `keel serve` it starts itself; for a page off claude/* it says nothing hails the session and names `keel sheep wait`. Wake (lookout-realtime S6), on a host `keel/lookout-wake` names: an event no live session takes goes to the doc's own session — its first ref, never its skipper — resumed by `dispatch --start --resume --account <its login>` in its worktree, once its process is gone (harness, and every login's session registry here), its login may run, its worktree is free of any other session and of another wake, and its context, read from the transcript's last real usage (`<synthetic>` entries skipped), is under 200k tokens (D3); a `waking` row, then `woke` once it answers with real usage, or a card. Over the ceiling, a transcript elsewhere, a spent login or a wake that failed: today's seed, the row's `wake` saying why. A live session is hailed at any size; one held at a prompt is a card there. The take (lookout-realtime S7), once `keel/lookout-take` says `on`: before a hail, a wake or a seed the actor creates the event's create-only ref on the doc's origin (`refs/lookout/<branch>/h<doc>/<event key>/<n>`, wharf's pre-push row), so one host acts; any other writes nothing, waits while the take is not acted on and skips once its `…/acted` shows (pushed after the act); a take 10 minutes old with no act passes to the next actor, and a start re-reads its take before it acts; a session working here holds a `wait` take; on a wake host's branch a host that cannot see the run falls back once no take shows 180 s after the event; a host whose hook predates the namespace fails closed, a card naming `repos --hooks`. The notice (lookout-realtime S8): with the take on, the watch's `ls-remote` reads the takes of its claude/* branches and of those its lookout rows named within 7 days, so a host back up from sleep reads them within 30 s; another host's seed of an answer or a Save on such a doc, once acted, whose own session (the first of its refs with a transcript here) is found, is told to that session once through `hail --kind moved`: a line its next prompt prints, live or gone, and a hail while live — stop, read the seed branch and the doc's `Routed:` line on origin, write nothing more on the old branch. No notice for this host's own take, a take that started no fresh run, a talk or a request seed (a take names its event's kind, `event:`), one not acted on or a week old, or a session elsewhere; a take's host is said only in hail's host shape, else as another host; each notice is a row in `lookout-moved.jsonl`, with `window` when the session wrote after the take |
| `keel sheep wait`, `reply`, `threads` | a conversation on a course page: `wait` (the session's background shell) wakes within about 35 s of new words in a thread and prints each thread, taking nothing in (where the lookout's watch beat within 2 minutes, reads Spacesheep and the lookout already reads the page, it subscribes the session and stops at once: the watch hails it, lookout-realtime S4); `reply <doc> <thread id> <text\|->` answers in it as Claude Code, after which every pull leaves the thread alone until `--take`; `threads` prints the open ones |
| `keel routed check`, `line`, `mark`, `status`, `bench`; `keel settle` | routed comments (docs/routed-comments-2026-10-26.md, S2): a doc routed for work carries a `Routed:` line naming its page and branch, written by `pickup seed` and `pickup brief` in their own commit (`routed line`), so every host reads the page from the doc. `check` (exit 3) holds new work — `pickup seed` runs it — while an act thread on the page is unreflected, an owner thread unjudged (judged on the spot; held while the `keel.comment` gate row is absent or off) or a Save the doc lacks; `settle <doc> <id|Dn|save:seq> --why` is the attended way past it (a Save: a `> **Settled.** Save <savedAt>: [event <E>] <why>` line in the doc, which the verb writes; a pull's preview prints E for a lost page's Saves); `mark` posts one of the seven `memo:` marks, which count only as this tool's own (`via` claude, or an id in the pin's `sent`); `status` reads this host's routed.jsonl. The lookout reads a routed page on every host for 14 days, until its line is taken back; the line's page wins over a pin's own. The tiers (S4): the lookout judges an owner's new words in a thread (the rules, then one `keel.comment` call a page) and starts a plain ask on an unshared page (T1: a `request`, marked `routed into` once dispatched), offers a held or unclear one with a `would start` mark (T2: `go` starts it, `no` closes it), and ends a run on the owner's `stop` under its `starting:` reply; `bench` runs the judge's ten comments through it (it spends a call). After landing (S5): a routed doc `main` holds is read under `main`'s key — a T1 ask, or an answer committed on `main`, seeds a run off `main`; a question there hails this Mac's standing skipper (helm), else a card. Notes (S6): `notes` reads sextant's `sparks acts` (a fresh `status: new` note of the ideas pool, an open promise of the owner's in a meeting note's `## Promises`), drops a fenced source's notes once, holds a held verb by the rules, judges the rest with the same call and raises one card per act on `lookout --status`, naming the note's folder and day, never its words (T2 only: a note's author is not the owner); `notes go <id>` is the owner's yes in chat, a `pickup seed` in the note's repo after a fresh read, `notes dismiss <id>` drops the card (both take `--dry-run`); the lookout's pass runs it after its pages |
| `keel held`; the pick class | which listed option an answer picks (rabbit-holes D3-A): `letter`, `recommended` or `none`, in `parse`, `status --json` (`picks`, `held`) and `pull`'s lines, and `lint --strict` warns on a `none`. Intake (`pull`, every Save) writes `> **Reopened.** no listed option picked` under a `none`, which binds while the box picks nothing: a builder's `Revised.` or `Applied.` releases nothing. `held` (exit 3) holds a step a brief names (its `Steps:` lines, its `keel step` calls) whose `after:` names such an item, read from git — `dispatch` and `pickup` ask it; the owner's commit that changes the Answer, intake's `> **Picked.**` under a later answer naming an option, or a fresh architect's design pass (a `> **Design pass.**` reply under the item, or a commit carrying `Design-pass: <doc> D<n>`) releases it; a builder's other replies, its own edit of the box, a merge, a relay, keel yolo's take or — with the overlay's `keel/owner-viewers` listing the names the owner saves a page under — a plumbed Save under another name does not. Exit 4 is a named step it could not judge (its doc another repo's, absent, not parsing, or without the step), which dispatch and pickup refuse too. `held` also holds a step a land and split wrote (rabbit-holes S8, D11-B: wharf-runs' `build-review split`) while its `## Split from S<n> into S<m>` section holds no `> **Design pass.**` line and no commit on the doc's line carries `Design-pass: <doc> S<m>`, and the Course card draws that step waiting on a design pass (the line alone). The class is closed (rabbit-holes S6, D6-B): every road that grants a pick — a letter, the recommendation, a go-ahead, a delegation, a relay — accepts only a shape `pick_of`'s comment lists, and anything else is `none`. After a letter: nothing, the option's own words, a short listed phrase (`please`, `for now`, `is fine`, `no rush`, `no new config keys please`, `not C`), never a question mark, a trailing joiner, a session's attribution or a builder's reply run into the box. A letter stated as the answer's last sentence ("The choice is B.", "B is the choice.") picks too (keel-sentence-pick), the one road for words before it: each earlier sentence a statement ("the keel is broken"), naming no listed option (the pick's own letter included), with none of the listed negation, halt, condition or hedge words and no question (a list, D3-A: it can miss one), at most three sentences and 60 words in all; a statement that carries an instruction still passes, and no other letter may follow the pick ("The choice is B, not C" is none). A pick with an instruction after the letter is no pick: the letter goes alone, the instruction in a comment — bar the owner's own `B - <words>` (keel-letter-condition), which picks B where a judge read the words as a condition of going ahead with B: `lib/conditions.py`'s closed shape, then the `keel.letter-condition` gate row, asked only by an intake road, which writes intake's `> **Picked.** B, … (judged <grant>)` line; `pick_of` reads that line alone, so a refused or unjudged one is `none` and reopened, held in git until a later judged yes of the owner's own answer lifts it (where no judge reads the repo, the reopen asks for the letter alone, the condition in a comment; `keel conditions <doc> [--judge]` shows and asks; `keel conditions bench` runs the corpus, and spends). A relay's body, and a chat relay's or a delegation record's quote (the whole line a closed shape), are judged by the same shapes, bar one: a skipper's own take that helm's `ask answer --pick` writes, `Relayed from <who> (<source>, <date>): B — session <id>`, reads as B when the relay is not the owner's, on one line, in a new-shape item, with nothing after the session (its reason is in the ask log; relay-letter, 2026-11-24). helm's `ask` keeps a skipper's answer out of a `Reversible: no` item's box. The real picks that read `none` since S6 are listed below the table. The hold reads the doc's text and trailers, so it stops a builder that carries on by mistake, not one that writes intake's `Picked.` or `Design pass.` lines itself (intake commits under a session's trailer, so those lines cannot be told apart) |
| `Pick: any`; a set | an item marked `Pick: any` on a line of its own above `Reversible:` takes any of its options, or none (keel-answer-shapes S2, D1-D); unmarked, or under `Pick: one`, it takes one, read as before. Only a marked item reaches the set's roads, and they are closed as the pick-one roads are: listed letters joined by a plus, a comma, `&` or `and` (`A + C`, `A, C`, `A, B and D`, `C, A`; lowercase only where the letters stand alone), one letter (`B`, `B only`), `none` (`none of these`), then the same closed tail (`please`, `as recommended`, `A, not C`); the page's markers and the recommendation's words read `recommended`. `all` in any wording, letters run together or spaced, a slash, an unlisted or repeated letter, words after the set and a question read `none`, and intake's reopen names the letters to type. The class is `set`, its value as every tool writes it, `A + C` in listed order or `none`: `parse` gives each item's `pick_mode` and `set`, `status --json` a `sets` map beside `picks`, and a set starts no hold (a raw `A, C` the owner commits on GitHub included). A tool's take is closed harder: a chat tap `A + C — <label>; <label>` (each ticked chip's whole label) or `none — None of these`, a skipper's relay `A + C — session <id>`, keel yolo's take of a recommended set. The recommendation is the set's letters, then the line's end or a reason after a dash, a colon, a semicolon, a parenthesis or a full stop, never a comma (`rec_set`); a marked item with no recommended set stands for nobody: the stand, yolo and dnd stop on it, and its tier is yours (D2-A: who may take a letter takes a set). `pick_stats` compares whole sets. In a doc dated 2026-12-04 or later (its file name), lint errors on a `Pick:` line that is no mark, a marked item of under two options or with no recommended set (a condition or an order is a pick-one item's), and an unmarked recommendation led by two letters (`A + C`, `A, C`; never a conditional or "A, then C"); it warns past four options, on a set not written `A + C` (a comma above all: an older keel reads `A, C` as A), and on every option recommended. The unverified-claim check keeps every recommended letter's trade-offs row. On the Course page and helm's board (S3, S10; page format 23), a marked item draws checkboxes on its options and a "None of these" row (ticked state in words), toggles canonical sets in listed order, keeps focus, confirms a one-way item once, and offers to save words typed over a pick as a note; Accept all, the stand, dnd and yolo take a recommended set as they take a letter. `keel light` (S4) asks a marked item of two or three options with `multiSelect: true` and a "None of these" chip (four-option sets go to the page), refuses unattended callers and raw answer flags, and writes letters only when every ticked label matches whole and None stands alone; no verb writes a session's answer under `Taken in chat` (owner chat words go in as an attended, labelled relay through `ask answer --source`). Helm (S8–S11) relays `Pick: any` (`pick_mode`), takes `--pick A+C` or `none` in `ask answer`, carries the mark across re-hails and the git-road hail, and fails closed where no doc is read. The authoring rule (five tests, `A + C` or `none`, never "all") lives in the four architect-family agents' shared body (`agents/architect.md`, `sr-architect.md`, `principal-architect.md`, sextant's `sounder.md`) |
| A conditional pick, taken | a recommendation in a conditional form (`A if <probe>, else B`, `none until <probe>`) is no mode's to take, but the owner's: R or the card's *Take it as written* (Course page and helm's board) writes `= recommended`, which `pick_of` reads as class `recommended`; a one-way one (`Reversible: no`, or one of keel's held classes, `conditional_oneway`) asks for its confirm first, as a one-way letter does, and an unmarked one (no `Reversible:` line) is refused, as an unmarked plain pick is. The builder runs the probe the condition names and applies the branch it picks, saying which in its reply under the item (course-priority, 2026-12-13). |
| `Priority:`; `keel priority` | a doc's `Priority: low`, `normal`, `high` or `force` line, in its header (above the first `## `, and above the first D-item or feedback section under its Status line), is the rank its branch's untyped queue put runs at (the answer lookout's build, the design's landing; wharf-runs' `dispatch-queue enqueue`). `keel priority <repo> <branch>` prints the highest one among the docs the branch changes and the docs its briefs' `Steps:` lines name, and nothing for none or `normal`. On the Course page, a *Priority* switch beside Skipper mode lights the doc's word on every load (nothing stored in the browser); a click goes out once with the next Save carrying a fresh answer, note or feedback (a switch-only Save is refused), a pull writes the line from the newest owner's Save newer than the line's last change from a page commit the branch still holds (`normal` takes the line out), and the receipt updates an open tab's switch. The switch is disabled with its reason wherever a Save sets nothing: non-spacesheep pages, briefs (`docs/handoff/`), helm's rolling page, landed or non-`claude/*` branches, Team pages with `keel/owner-viewers` unset, and pages with no open decision. A line is believed only where an owner's commit set it (`owners_commit`: a GitHub edit, a plumbed take-in, never a commit an agent trailer marks, nor a relayed answer's, `Ask-Answered:`); any other reads as no line, a brief's own too. An owner's page Save that asks for a priority and was seeded beside a brief stands in for its doc's line, higher or lower, until the seed's run starts, unless the line changed after the Save. A landing waiting for an answer restarts where the same Save or GitHub edit also set the priority. Origin's copy of the branch, as last fetched, is read where the local one lacks its commits; a base or branch that does not resolve exits 1. A typed `--priority` wins, and so does a better rank the branch's entry holds (priority-carry); a `--next` from a run at low or high keeps that rank, and one from a force run goes at high. A `low` line never sets a landing's rank afresh, though a low build's landing carries its low. An edit of the line moves no queued entry: the branch's next untyped put reads it. `DISPATCH_DOC_PRIORITY=0` turns the read off (course-priority S2; course-priority-steps-s3-redo S1–S4). |
| `templates/agy/skills/keel/` | the `/keel` of an Antigravity window, which wharf's `agy-handoff bind` installs: it drafts and lints with `choice`, `lint`, `status` and `parse`, and never publishes or answers |
| `keel checkin` | the crew's mark on a Course doc's Status line: ` · crew: <who> since <date>`, then `done` |
| `keel merge-driver` | git's `merge=keel` for `docs/**/*.md`: derive count-bearing Status with the `status --stamp` reader and a cache of all merged set bodies; keep the branch's own Routed line (one it inherited unchanged yields to the other side's) and leave prose Status and body conflicts to ordinary merging. Wharf's `list-merge install` registers it. `--resolve <worktree>` resolves header conflicts and recounts complete sets. After a clean merge/rebase, `--recount <worktree> <base> [<other>]` recounts affected sets, including identical blobs Git skipped; with `<other>` only the sets of docs git content-merged. Both commands stage without committing |
| `keel sheep pull --plumb` | a page's Saves onto the doc's branch by plumbing — no checkout; fast-forwarded first, refused on a held or dirty worktree, pushed |
| `bin/paste-paths` | the Stop-hook reply lint: absolute paths and working SSH commands in a paste, a command handed inline with no fenced block, the hand-over line on a D-list, the closing and WAITING lines, the relay of an unattended run's ask, a memory written this turn whose description names a future date |
| `bin/owed` | is a thing a reply listed as owed already done? read-only |
| `bin/sheep` | sessionpipe on this Mac with the private repos gated out |
| `hooks/doc_answers.py` | UserPromptSubmit: a prompt that says a doc is answered fetches the branch first; a prompt of picks only gets a note (below) |
| `hooks/sheep_gate.py` | the gate in front of every sessionpipe hook entry: private repos stay on the machine; a confidential scope's Claude Code session sends its status (folder, repo, branch, title, model, machine, state: no prompt, assistant text, tool event or transcript turn) unless a valid `sheep.publish: all` opens it whole; guarded names, secrets, council arms, an invalid block and unread policy still send nothing; of an open Claude Code session, an event that names only its own auto-memory folder is held back alone, as is a subagent's start whose brief names a private path (its result repeats the brief and is judged as any event), and any other private path in an event's or the turn's text cuts the session to that status for good, its title as it was; a turn's end held back goes without its text; the event that fences a session which had sent something ends its row once, with no text; a Codex or Antigravity session whose launcher set `PLAN_SESSION_NAME` and `PLAN_SESSION_LAUNCH` shows that name from its first event (on sessionpipe 0.5.0 a Codex row until its turn ends); where sessionpipe would read the transcript, the turn's own words are judged by the same rule first (the last 32 MB, within 2 s, else that event is held back); a Codex tool refreshes its session's activity (once a minute), and Codex runs with their own auto-approver send no owner permission notification |
| `skills/keel` (`/keel`) | hand a doc's D-list over and take the answers back |
| `keel render` | a PNG per ```` ```mermaid ```` fence and per Excalidraw figure, offline in headless Chrome, so a session looks at its diagram before the hand-over; a figure's `docs/<stem>/<name>.excalidraw` → its committed `.svg`, in the doc's `Figure style:` (soft, clean, sketch) and `Figure palette:` (course, the page's dark theme; deck, white for outside; excalidraw). The page inlines a linked `.svg`, sanitised, with no library; `lint` fails a stale one. Excalidraw's drawing library, `@excalidraw/utils` (MIT, 19.6 MB), is fetched once into keel's cache folder, beside Mermaid's, and sha-pinned |
| Figure coverage | `lint` warns, never errors, when a doc dated 2026-12-11 or later by filename has over 800 words outside fences and no image line or Mermaid fence. It reads architect-family headers or titles naming research, proposal, design, vision, review or digest; ordinary handoffs and build records stay quiet. The warning suggests a diagram, mock-up, chart or timeline as SVG in the folder beside the doc (`<stem>/`, as `figure_lint` reads it) |
| `skills/figure` | draw that figure from Python: the emitter (bound labels, measured text, fixedPoint arrows), the palette and panel grid. Off the allowlist for now |
| `vendor/mermaid/` | the Mermaid pin (version, sha256, MIT license): fetched once into the cache; it draws each fence at build time, in headless Chrome, and the page carries the pictures, never the library |
| `ui/`, `keel ui` | the shared foundation of the Course page and helm's board (helm-ui S10): the helm council's tokens (`tokens.css`: paper and ink, the flag's blue, four tiers, five statuses, ship hues, the sky strip, every text pair at 4.5:1 or better in both themes), its hand-drawn art (`art.js`, `art/`: a buoy per tier, flags, the sloop, the finish, the fireworks) and the fx layer (`fx.js`, `fx.css`: the rainbow press light, settling buoys, the save strip's motion, ticking counts, the fireworks, reduced motion, `?fx=<show>&t=<ms>` frozen frames), the decision component (helm-ui S8: `decision.css`, `decision.js` as `window.KDC`, drawn by `decision_html(item, ctx)`), and the Action plan's step cards and the Requirements rows (keel-requirements S1 and S4: `plan.css`, drawn by `step_card_html` and `req_row_html`). Inlined into the Course page, which is built on its tokens since S9 (until then under `@layer foundation`); helm's board takes it through `foundation_head()` from S3; `keel ui list`, `cat`, `write <dir>`, `sheet [<file>]` (the whole set on one page) and `check` (the files, 156 contrast pairs over light, dark and night, the drawings against `art.js` with node, and in headless Chrome a frame per effect at 1440 and the still sheet at 720 and a true 390, both themes, and under reduced motion; `--shots <dir>` keeps a PNG of each) |
| `lib/chat_picks.py` | picks the owner types in chat: their grammar, the `ask answer` form that records one, the note beside a prompt of picks only, and `keel line`'s note that a local course's picks are taken there |
| `lib/lookout_feed.py` | what `keel lookout watch` hears from the account's event feed (`list_events`): which page was saved or read, and nothing else; the pages it may stand in for, its cursor, and a failed one-doc pass's second run |
| `lib/scope_publish.py` | whether a confidential scope's doc may go to its Team (`scope_sheep`'s block, the guarded names and `rules/` kept out), the CLI's Team floor, the check of a deploy's answer against the Team, where the server says a pinned page lives (`page_evidence`), and what a deploy says of one it will not write to (`settle_words`) |
| `tests/check.sh` | the suites; no network. `--list-shards` and `--shard NAME`: the groups CI runs, `test_lookout.sh` in four parts |

**Real picks that read `none` since S6** (the closed classifier, rabbit-holes D6-B; read 2026-11-10 over every answered
item with options in this repo's committed `docs/`, `docs/record/` and modules' docs: 166 of 274 moved, every one to
`none`, none the other way). 32 are words after a letter, the owner's own for most (`B, but …`, `A, and …`, `C if …`):
argon-builder-arm D2, b14a-repoint D1, b14a-repoint D2, bench-continuous D1, codex-agy-gaps D1, confidential-reach D11, confidential-reach-bridge D1, cooldown-account D1, crew-design D1, diagram-tools D1, dispatch-queue D1, dispatch-queue-requeue D9, excalidraw-eval D1, free-ci D4, goals-regatta D1, goals-regatta D2, helloworld-s2 D2, helm-board-ux D4, helm-board-ux-look D1, host-power D2, host-power-costs D1, linux-runner D1, peer-manager-relay D1, principal-tier D2, principal-tier D3, skipper-ears D1, skipper-followthrough D2, skipper-modes D1, skipper-modes-build D3, sounding-s1 D1, task-shape D1, tidy-pass D2. The other 134 are session-written: 51 attributions after a letter, 79 relays, 3 chat relays and 1 delegation
record, listed in the design doc's `out/s6-picks-none.md`. A `none` holds the step after it once intake takes its
answer in again (a relay's included, as main reopened every `none`), and an owner's at once on a branch not yet
landed, where `keel held` judges each owner commit with today's classifier (the review loop found one such open
branch; the design doc's record names it).

`keel choice <slug> [--options 2|3|4] [--topic TEXT]` writes a new `docs/<slug>-<date>.md` in the
current git checkout. Fill its four parts (eight lines with two options), commit, then run `keel line`.
A `<fill: …>` outside code makes `lint` and `line` refuse; `status` reads `blank` and `build` shows no
decision card. Helm's `ask relay` refuses the same unfinished doc.

An open item's options are `- A — …` bullets, the trade-offs table under them. Where they are only a table's rows, no
page or card can offer them, so `lint`, `line`, `ask relay`, the Stop hooks and a page's deploy refuse the doc, naming
the item and the table's line; an answer is still taken. `keel options <doc>` prints such an item with its options as
bullets and `--write` writes them, once keel's own readers take the result; one it cannot rewrite (a table under the
Recommended line, bare letters beside a column headed `Gets`) stays refused, with the reason, for its author.

Replies go under their decision item, before the next item, heading, `---` or Open feedback lead. `> **Done.**` records
completion; `> **Reopened.**` opens the item again. `> **Void.**` retires it and settles even an
intake no-pick reopen, so `parse` counts it answered and `open` leaves it out. A later `Reopened.`
opens it anew. `lint` reports a `Void.` outside an item's reply region with its line number;
fenced examples are ignored. Taking in a changed no-pick answer after `Void.` appends a fresh
`Reopened.` reply; an unchanged Save leaves the retirement intact. `keel pull` compares commit
order: a Void after the answer stays retired even when pulled together; a newer answer after an
old Void gets fresh intake, including after an external fast-forward. A Void quoted inside the
decision body is context, not a settling reply or an orphan.
An unchanged pull preserves a new working-copy Void too. Deleting an earlier reply does not
renew an old Void; a `Picked.` or `Design pass.` history release still counts when followed by Void.

Peers, each optional and found through the core's `tool()` (the design's G9–G11, G24, G33):
helm's `asklib.py`, `surfaces.py` and `ask` (without them no relay check and no listener
reminder, a relayed answer reads as the owner's, and `keel line` and `doc_answers` say nothing of picks typed in chat), wharf-runs' `dispatch-rc` (no run told alive),
atlas's `docs-index` (no record banner stamped), lighthouse's `claude-settings` (`sheep gate`
refuses to write settings), wharf-runs' `hail` and `harness` (the lookout reaches no session and
records the event as if none were live), `pickup`, `dispatch` and `autofinish` (no run starts: a
card; `LOOKOUT_HAIL`, `LOOKOUT_HARNESS`, `LOOKOUT_PICKUP`, `LOOKOUT_DISPATCH` and
`LOOKOUT_AUTOFINISH` stand in for them), and plumb's `attention.py` (shown Stop-hook wording and
deliverable corrections are not logged, while the verdict still blocks).
The stand sweep also reads autofinish's records rule: outside `dnd` and `yolo`, a due doc beside
code stays for the lander's stand after a G4 stop. Without autofinish, or with an unread diff or
workflow config, the sweep skips the due doc with a reason; `stand --list` and `stand --apply` stay available.

## spacesheep plans

keel's road back is the doc on GitHub; spacesheep adds the page (facts from spacesheep.dev/plans,
read 2026-10-24):

| Plan | What keel does |
| --- | --- |
| none (no CLI) | the hand-over line's GitHub link, and `keel serve`'s form on 127.0.0.1 for answering in a browser tab; `sheep` has nothing to gate |
| Free | the spacesheep page: the form, comments, versions, and its Save (`live_events`, not listed as paid: assumed on Free, unverified). Each publish goes in the core's `sheep/deploys.jsonl`, shared with helm; keel never skips a page, warns at 90 % of this Mac's part of the 400-a-day cap (360 on one machine, 180 on two), once per crossing, and names a refusal for the cap as one. In the checkpoint's hook the warning is the row's `note`, which the turn's 🐑 note shows, and the plan is read from its cache only. helm's redeploys pause first, at 75 %. A conversation in a page's threads (`sheep wait`, `sheep reply`) is the only one on Free: a comment publishes nothing, so it counts against no cap. The Session tab's Talk needs Pro, so `sheep check` reads a dead control daemon here as expected, not a failure |
| Pro | the same with a 2,000-a-day cap; sessionpipe's session reporting (Pro's session hooks), which `sheep gate` keeps the private repos out of |
| Max | nothing more for keel |

## Picks typed in chat are the answer

Since 2026-12-24: picks the owner types in the owner's own session (`D1: B / D2: A`) are the answer. The session records
each in the form [keel's skill](skills/keel/SKILL.md) gives ("An answer given in chat"), then says they are taken; it never
sends the owner to a page, GitHub or a commit to enter them again. `hooks/doc_answers.py` says so beside a prompt that holds
picks and nothing else, before the reply: a question, a lead-in or a request beside them is no pick. It cannot tell who
typed, so the note grants nothing, and it stays silent in an unattended run and where helm is not installed.

## paste-paths: paste blocks that would fail in the owner's terminal

`paste-paths --check-reply REPORT` checks a draft final reply with the same Stop checks and the
current turn's earlier messages and tool calls. Run inside the session, it takes the session id from
`CLAUDE_CODE_SESSION_ID`, finds that session's transcript by id under its config dir or any `.claude*` login
folder in the home folder, and judges from the current directory; `--transcript-path`, `--cwd` and `--session-id` override
each. Keep the session's environment: unattended and skipper markers affect what the reply owes.
It prints the findings as Stop JSON, worded for a draft not yet sent, and exits 3; it stays silent and
exits 0 for a clean draft; any other exit means it could not check (2: unreadable input, a check's
diagnostic or a crash). A finding that quotes only an earlier message of the turn cannot be fixed in the
draft, since the gate reads the whole turn: the live hook blocks once for it. Nor can one about a memory's future
date: take the date out of the memory's description, or, with the job scheduled, send the draft. It always checks, even after an earlier Stop block;
the live `--stop-hook` retains its one-block limit. `/finish` uses this before sending its final report.

`paste-paths` checks missing absolute command/input paths only in the Stop hook, on a host the core's
`is_laptop` names (`regatta/laptop`, `regatta/laptops`, or `REGATTA_LAPTOP`/`REGATTA_LAPTOPS`); a file read
(the CLI over a doc, as /finish runs it) never does, nor the wrong-login advice, which reads this host's
own SSH config: a record is an open item on every Mac or none. A missing input gets an existing-path or
`ssh -t <alias> '…'` fix; outputs and paths created earlier in the same block are allowed. The existence test
and the login advice judge only the block the owner copies, the last message's first fenced block, and not one that
opens with `#!` (a file's text shown); the relative-path and remote-PATH rules still read every block of the turn.
A read spelled with `~` or `$HOME` is probed as the login's home.
A command's prefix `VAR=` value (absolute, `~/` or `$HOME`) is probed as an input too; a name for a place a tool
makes (`*HOME`, `*DIR`, `*CACHE`, `KUBECONFIG`, a log or pid file) passes on its parent folder, and a command string
(a value with whitespace) on its program.
That includes parents made by `mkdir -p` or `install -d` and the filenames copied into a directory.
Any other command may make the absolute paths it is given (`git clone … DIR`, `python3 -m venv DIR`,
`tar -C DIR`, a recursive or glob copy), so a later missing path under one of them is uncertain, and after a
package manager, build, installer or mount (`brew`, `pip`, `npm`, `make`, `installer`, `hdiutil` …), an
interpreter running a script, stdin or `-m`, or a tool run by its absolute path, every later path is, and a
command run in a known directory may have made anything under it; a clone, an extraction or a download into an
unknown one (no target, `-C` or `-d`) makes the login's home uncertain, as a new terminal opens there. `tail -F` waits for its file, so its operand is no missing input.
A path the block tests first (`test -f P &&`, `[ -f P ]`) or reads with stderr sent to `/dev/null` is guarded,
and a path named in `sh -c`/`python3 -c` program text may be made by it. Since the Stop hook judges one
block, what an earlier block makes never vouches for it. A path's probe is `os.stat`: only ENOENT/ENOTDIR say it
is missing, so a folder this user cannot enter leaves it unknown. A one-segment `/word` is a
Claude Code command, a path followed by `:` is output naming a file, a ```text, `log` or `output` fence is
shown output (no existence or SSH finding, and it makes nothing for later blocks), only a sh/bash/zsh/shell
fence or one with no language is pasted (a plist, a diff, YAML, code or a console transcript is read, not run:
no existence or SSH finding),
a markup line (`<key>…</key>`) or a listing row (`/path  abc123 [main]`) is shown, a bare path alone on a line outside a sh/bash/zsh fence is shown,
and in a block of `$ ` prompts the unprompted lines are output: none of these is checked for existence.
Brace expansions are no literal paths. An open quote carries a command on until it closes, tracked in one
pass; still open at the fence's end, its lines are judged one by one. The Stop hook gathers every paste
finding into one entry, so the closing-line finding always fits the block.
Explicit `ln` destinations and `curl -o`/`--output` destinations are created paths too.
Created paths resolve against a literal `cd` in the block. If their directory is unknown,
dependent existence checks remain uncertain while unrelated missing inputs still produce findings.
Filesystem probes run in separate processes, with a 100 ms deadline per path and a 500 ms
budget per scan. A timeout leaves the evidence unknown and skips further probes in that scan;
a probe that raises (an unreadable folder) leaves only that path unknown. Closing-line checks still run. Workers detach standard streams before probing, so a surviving
worker cannot keep a capturing caller waiting for its output pipes to close.
On every host, a paste command invoking SSH discovers aliases once per scan, with a separate
100 ms external deadline covering config reads and Include globbing. It reads the user's SSH
config locally: `Host`, `User`, `HostName`, `Port` and `Include`,
with wildcard defaults, conditional inclusion and first-value precedence. A conditional `Match`
that could supply a login or destination keeps that value uncertain despite later defaults.
Include paths expand braced environment variables; unresolved variables and tokens supply no evidence. A `Host` or
`Match` inside an Included file never changes the including file's block, as in OpenSSH.
If a command uses another login's home or
`sudo -u` target and a matching login alias exists for the same destination, the finding names
that alias. Plain admin `sudo`, including absolute sudo paths, and output destinations stay valid. Remote `claude`, `codex` and
`agy` need an absolute executable path or an explicit `PATH`; a `.`, `source` or `eval` before them, or
`sudo -i`/`--login`, may set it. No SSH or network probe runs;
unknown logins and conditional `Match` settings supply no evidence for a login finding.
These checks share the existing Stop hook's one-block limit; the CLI and `--self-test` use them too.
Quoted SSH bodies can span lines; tab-stripping heredocs resume scanning after their delimiter.
Program expressions, search option arguments (including BSD sed's backup extension), interpreter
arguments and combined output redirects are not input files. Here-string operands are data;
`>&` filenames are outputs, while descriptor duplication creates no file.
Quoted operators remain arguments, interpreter stdin mode and shell command flags stop script-path
inference, and `tee` filenames are outputs. `echo` and `printf` operands are printed data;
input redirections still count as inputs. Heredoc bodies are consumed in declaration order.
Diff labels and regex option arguments are display data. Unclassified command operands supply no login-ownership evidence;
their executable paths and input redirections still do.
All SSH login spellings (`-o User`, `-l`, destination username) share the first value;
short-option clusters consume attached values (`install -dm755` too). URI destinations and grouped
`( … )` commands remain uncertain rather than supplying alias or path evidence for unsupported syntax;
a group's heredoc is still data. `$( … )`, `<( … )` and `>( … )` stay inside their word, which is never
judged as a path, and the rest of the line is checked as before.
An unresolved shell expansion in that value supplies no login-mismatch evidence.
Alias advice matches the effective `HostName` and `Port`, including command-line port overrides,
and is suppressed for a config destination containing tokens,
an uncertain destination or an alternate `-F` config. The remote PATH check still applies.
Remote `command -v` and `command -V` lookups pass; executing a vendor tool through `command`
still requires an absolute path or an explicit `PATH`.

## Private values

Nothing here names a host, a login, an account or a person. What is private reaches the module as
files in the regatta config dir (`$REGATTA_CONFIG`, else `.config/regatta` in the home folder),
written by whoever installs the modules (on the owner's Macs, the overlay's `bootstrap.sh --config`).
keel reads its own keys and three of its peers', each without loading the core where a hook needs that.

| Key | What | Read by | Absent |
| --- | --- | --- | --- |
| `regatta/owner` | the name answers, notes and replies are signed with (`**<owner>, <date>:**`, `Taken in chat (<owner>, …)`) and messages address | `keel`, `paste-paths`, `doc_answers` | `Owner` signs; messages say "the owner" |
| `regatta/laptop` | the terminal host where absolute paste inputs can be checked (`REGATTA_LAPTOP` overrides it) | `paste-paths` | core's neutral `laptop` default |
| `regatta/guarded` | the repos whose sessions never leave the Mac, beside `transcripts` | `sheep_gate`, so `sheep`, `keel sheep`, helm | only `transcripts`; where the overlay is installed, the gate drops every event |
| `keel/owed-next` | on/off, the carried-item rule: each owed or carried item names its `next:` home (off: the older rule, every item `checked:` or `not checked:`) | `paste-paths` | on |
| `lighthouse/vaults` | the vault folders whose `_secrets` never leaves | `sheep_gate`, `owed` | any `_secrets` folder |
| `atlas/layer`, `atlas/vault` | the two knowledge repos (first item: the name; the layer's checkout on the second line, `ATLAS_LAYER` overriding it) | `keel` (knowledge-commit's hint; the layer's `rules/` never mirrored; `list` and `open` drop the layer's copy of a record moved to the records' checkout) | no repo gets either |
| `atlas/records` | the records' checkout (`ATLAS_RECORDS` overrides it) | `keel` (`list` and `open` keep its copy of a record moved in from another repo) | the copy in the repo the records came from is kept |
| `keel/machines` | `<host>:<board name>` per line, sessionpipe's name for each Mac | `sheep` | the host name itself |
| `keel/reply-signature` | a line under every `keel sheep reply` (its lines joined with a space) | `keel` | no line |
| `keel/owner-email` | the owner's address, where no reply of this tool's on a page carries it: a comment from it is the owner's (routed comments) | `keel` | every comment no agent wrote reads as the owner's, as before; on a Team page none does, so no answer is taken there, no let-go happens and the routed gate refuses until it is set |
| `keel/owner-viewers` | the names the owner saves a page under, one per line: a Save under another name is a collaborator's (its words in, never a Picked) | `keel` | every viewer is the owner's; on a Team page none is, and its Saves are set aside |
| `keel/never-mirrored` | paths that never get a page, one `<repo>` or `<repo>/<path>` a line (a folder ends `/`, a `#` or `(` note cut on a hand-written line; the overlay's table row takes none, since bootstrap writes one word a line), case-folded: what of a repo stays home when its pages go into a Team. `<repo>` is the checkout's folder name, as keel's pin keys show it, never a nested registry key (`nest`, not `group/nest`); a line naming no such repo fences nothing. A path with a space cannot be listed: list its parent folder (hand-written on one line it fences every page; in the overlay's table it splits into two lines and fences neither); a name cut by its own ` (` or ` #` (`plan (draft).md`, `Board (private)/`) fences every page the same way, a note of its own after it included, but a folder written without its `/`, or a dotted name whose cut leaves a plain last word (`plan.final #2 notes.md`), reads as the part before it and a note: list the parent folder. After an entry that is a path with no extension, a note's words that end in `/` or a file name read as such a cut: end a folder's entry in `/`. An entry that is a link in the checkout names what it leads to there as well, for every page and figure, and for those page comments; a doc of another repo is listed under that repo's name. A listed figure is left out of an unlisted doc's page, from the next `keel sheep` on where the page is up already (`pitch publish` refuses that document instead). A checkout inside a listed folder is a repo of its own: list it too. A page already up stays up: pull its Saves, then delete it by hand. A path line also keeps that doc's page comments from the lookout's tiers (a `stop` there raises a plain comment event and stops no run); a line naming the whole repo holds every comment and answer of the repo from the judges; helm's board cards do not read the key | `keel` (every page reader, the Team grant included), sextant's `pitch publish` | none listed; a key that does not read, or a line of another shape, fences every page |
| `keel/course-site`, `keel/course-mcp` | the course page's web app and MCP endpoint | `keel` | spacesheep's public addresses |
| `keel/lookout-ceiling` | the Spacesheep reads a day this host's `keel lookout watch` may spend (one number) | `keel` | 80,000 |
| `keel/lookout-key-hosts` | how many hosts read with the one Spacesheep key: each watch takes that share of the key's 150,000 a day | `keel` | 1 |
| `keel/lookout-wake` | the hosts where `keel lookout` wakes a doc's own session before a fresh run (words, a comma or a line apart) | `keel` | wake is off: today's seed |
| `keel/lookout-take` | `on`: `keel lookout` takes each event on the doc's origin before it acts (`refs/lookout/claude/**`), so one host acts; set on every host at once, after `repos --hooks` reached each | `keel` | no take: today's rules |
| `regatta/overlay` | the overlay checkout (the core's marker): `sheep` reads a `.env` there last | `sheep` | none |

The suites run on a scratch config dir (`tests/config.sh`: the owner `Sam`), so they pass with no
overlay and an empty `REGATTA_CONFIG`.

Header normalization requires an exact generated Status line; added prose stays under ordinary
text merging. The index resolver replaces only untouched original conflict files. If any conflicted
file or clean companion has additional worktree edits, it refuses before writing or staging the set.

`sheep` uses the session gate for control folders, `forget-private` and `audit`: a confidential
scope's valid `publish: all` permits sessions; any other block that reads (none, `pages`, `status`)
sends their status only, and keeps them out of control folders and Talk (no road in). `forget-private`
keeps such a session's outbox while it holds status alone and forgets one that holds more; `audit`
counts it apart from its hits. What a status session sends: `hooks/sheep_gate.py`'s header, "Status". helm's board
retains the default confidential fence, and so do page mirrors, but for one road: a confidential scope whose block grants
pages (`pages` or `all`, with the Team the owner set by hand) gets its Course pages in that Team (sheep-teams S4,
`lib/scope_publish.py`). `keel sheep` and `keel line`'s plan ask `scope_publish` past `never_mirrored`; the deploy reads
the CLI's version first (1.35.0, the first with `--team`, or it stops before any deploy), adds `--team`, and trusts the
page only on the server's answer: a new page that names no `lives_in` or another team is deleted at once, the only
page keel ever deletes, as it is that deploy's own (read back gone with `get_space`; one that will not delete stays on
the pin's `team_strays`, the owner's to delete by hand, and no new page is made until `get_space` no longer finds it),
and a pinned page the server reports in another team is let go after draining its Saves and checking untaken owner
comment answers, and left up as it is (if the drain or untaken comments hold it, `team_miss` keeps it bound until
`keel sheep` lets it go). Who may open a page is no miss (confidential-doc-watch, 2026-12-07: the owner opens a
confidential scope's page on purpose): an update to a pinned page open beyond its Team (public, open, signed in,
listed, a Team's domain rule) keeps the page, writes to it, sets no hold, lets nothing go and prints one line naming
the audience; a new page that comes back so is set to the Team's audience (`share_space`, private) where keel can,
else named, and kept either way. No keel road deletes a page made before the deploy at hand or changes the audience of
any other page. `keel sheep watch [--json]` (read-only: `get_space`, and `list_teams` before a page reads gone) lists every Team pin's page with its live
audience, which helm's doc watch reads. The pin carries `team`, `team_id`, `account`, `checkout` (the common git dir it was made in: a
pin key names a folder, which two checkouts may share, and another checkout's Team pin or page is never deployed to,
pulled from, read, replied on, waited on or routed to, its checkout kept when its page is let go; a pin holding a stray
is never pruned) and `team_space`, the page the Team was checked on: a pin whose page no pin on this Mac checked into the Team (a routed line's, an adoption's, M19's carry) is never
written to under the block (a Routed line's page no pin here ever deployed is another host's, and only a deploy there updates it: no
second page is made here, and a page once let go is never taken back), and an old page spacesheep no longer has is let go as M19 lets one go.
A Team that is the repo's own (`sheep.repo_teams`; `team_entry` on the pin) is settled first, by `team_settle`: the server is asked
where the page lives, one in that Team keeps its address, one elsewhere stops the deploy with its owner's move
(`spacesheep spaces update <page> --team-id <id>`), and what does not read changes nothing. A page already settled there that its owner moves later still takes the next commit, and
the pin then lets it go for a new page (repo-sheep-team S4 ends that).
A new page that missed the Team holds that Team on the Mac for 6 hours (`team-holds.json` in keel's sheep state;
removing it lifts the hold sooner). A Team deploy no retry fixes, the CLI not signed in or the server refusing the Team
itself (a refusal that names a team and no retry, rate, quota or size), is recorded per Team for an hour
(`team-refusals.json` beside it): the checkpoint's hook deploys nothing into that Team, `keel sheep <doc>` by hand tries
again, and a deploy checked into the Team clears it. Such a refusal of a pinned page is asked of `get_space` first (and,
but for a `not_found`, of `list_teams`: a key off the Team finds none of its pages, and that is recorded): a page that is gone is made again as M19 has it, one that does not read is kept, and nothing is recorded for either;
of a page that stands, a refusal must name this Team itself, by its handle or in its code, and not speak of the page.
`keel line` owes no page where `keel sheep` would refuse one: a CLI below the
floor, a held Team, a Team whose refusal stands, another checkout's Team page under the doc's key, or a Routed page another host made. Saves come back through `keel sheep pull --write` (and
`--plumb`), but on a Team page only a viewer `keel/owner-viewers` lists counts, and a comment only by the owner's address (`keel/owner-email`); the lookout does not pull them yet, as helm's poll leaves out every confidential repo
(issue [sheep-teams-s4-left]). `sheep audit --pages` (read-only, exit 1 on a hit or an unread page) holds every
page this host pins for a private repo to its scope's Team, asking the scope on the pin's `repo_path`, else the
registry's clone, and reads each back through the CLI's `call` door (`get_space`, `list_teams`): a page counts as
gone only on the refusal's own `not_found` code, under a key `list_teams` puts on the page's Team. The thread judges, the lookout's tiers and the note passes keep `never_mirrored`'s
fence, so none of the scope's words reach a model provider. Guarded names, `transcripts`
and the layer's `rules/` stay fenced in such a scope too. `control_heal()` appends eligible repos on an
existing pairing even while its name or service needs repair; an unread policy or a listed private
folder prevents the write; `sheep check` fails on an unread policy, and `forget-private` and `audit`
refuse while it does not read. It never pairs, renames or restarts. `sheep check` reads the launchd
agent on macOS and `sessionpipe-control.service` in systemd's user units on Linux.

Install: `claude plugin install keel@regatta` once it is listed (it needs the core, `regatta`).
From a clone: `sh modules/keel/install.sh --check` says which peers are found and the lookout watch's job;
`--schedule` writes that job once, a launchd plist in the home folder's `Library/LaunchAgents` (on Linux wharf-runs'
`systemd-launchctl` loads it as an enabled user unit that restarts always), alive only while the lookout is armed;
`keel lookout --arm` and `--disarm` load and unload it; `--remove` deletes it (lookout-realtime S5). No host owes
`--schedule` by hand: the watch follows the arm, so `--arm` and each ask poll's pass (`--if-due`, about every 5 minutes)
write and load the job where it is missing or its keel moved, and restart a running watch when `keel` updated on disk since it started (`watchjob.ensure`; the config key `keel/watch-auto` set to
`off` turns that off on a host: a one-line file `keel/watch-auto` in the regatta config dir, `$REGATTA_CONFIG` where
set, holding `off`; deleting the file turns it back on at the next pass).

## Without GitHub

The hand-over line leaves out its `github` part and says why on stderr (the repo's forge); `course`
and the file still print, and nothing the Stop hooks demand goes missing.
