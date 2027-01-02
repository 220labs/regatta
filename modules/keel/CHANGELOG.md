# Changelog — keel

## Unreleased

- An item that only stood keeps its page listened to (keel-stood-saves): a doc whose every item stood unattended is no
  open ask, so helm's poll no longer lists it, and the lookout neither held, swept nor drained its page; the owner's later
  Save stayed on the page with no word anywhere. The full pass, the one-doc pass and the watch now read such a page
  (`stood_asks`) until the owner answers, its branch lands or goes idle, or the page is two weeks old; the Save goes over
  the stand like any other. A stood item opens no ask, rings nobody and leaves the count of docs with open items alone: the
  pass says `(and N that only stood)` beside it. The page's Priority picker works there again too. `stood_waits` is the one
  test, and helm's `ask answer` asks it as well.

- Letter-condition intake vets the unresolved memo or worktree before reading cached verdicts, retaining the previous
  repo claim and both whole-repo checkout fences. Cache version 3 uses the vetted label; paths without one matching
  registered key keep an opaque row for a failed call alone, and are asked again after a verdict. Read-only polls and a policy change at the send cannot reuse a stale yes;
  missing modern vet and unread registries grant nothing. Existing judged lines keep grant version 1.

- The lookout's watch starts each one-doc pass on a fresh log file. A pass left running by a stopped watch shared the
  next watch's log, so its late lines could be read as that pass's own: a wrong retry mark, or the wrong count of reads.

- The lookout's watch hears Saves and reading heartbeats from the account's event feed (keel-event-feed,
  `lib/lookout_feed.py`): one long-poll in place of a hold or a turn of the sweep for each page the feed has been seen to
  carry. The page is then read from its own room, so the marks, the one-doc pass and its judge are as they were. A page
  the feed has not shown, and every page while it does not answer, is held and swept as before; a carried one is still
  read every 15 minutes. The feed's cursor (`lookout-feed.json`) never passes a Save no pass has taken, and an event of a
  page this host does not watch is dropped unread. `LOOKOUT_WATCH_FEED=0` turns it off.
- A one-doc pass that fails (the lookout's lock held past its wait, killed, its page not read) is run again for the Saves
  it was handed, after a minute and then half as often each time; they used to wait for the 15-minute pass. So is one
  that did not start, or whose stood doc git did not hand over.
- A page that fails while Spacesheep answers others no longer counts toward the watch's shared back-off and waits out one
  of its own, so two dead pages do not hold up the reads of the others. Where nothing answers, the back-off is as before,
  bar a watch whose pages were all dead but one.

- Offline whole-form Saves track the write that completed last, so an older write completing after a newer one leaves
  the visible newer edit dirty and sendable. Live delta sends retain generation ordering. The controller regression
  completes database writes in reverse order and retries the overwritten edit; page-size checks allow S3's note script.
  An answer on a live page replaces the one before it, so an older Save that ends after a newer one with another answer
  leaves the page unsaved and the newer answer goes again.

- Internal: `_render_reader(text, copy, sheep, figs, draw, deadline, src)` assembles the reader's page from the projected
  body (reader-page S16): its own title, a contents column of the page's top-level sections, the foundation's tokens in
  light, dark and Night, tables as records on a phone, and a print view that is light paper whatever the theme, with no
  contents, headings kept with their text and figures whole. It returns the line errors and no page where the body draws
  no title or no text, judged on the page's own labels (`reader_judge`), never under a file's name. Figures and Mermaid
  fences are read and drawn for the retained lines alone. A figure's SVG loses its metadata, title, description and
  style comments, every attribute no browser draws by (a label, a file's path, a layer's name), the text a browser does
  not draw, and each id and class nothing in it names. Text below a fence under a requirement, its `Why:` or its flag
  is drawn once, in its own place. `render_form`, `keel build` and the page format stay as they are until S17.

- Internal reader resolution uses projected headings and S14 plain labels for forward fragments, unique slugs and
  subtitle aliases, GitHub's spelling included (reader-page S15). Eligible same-directory on/private Markdown siblings
  become local HTML links or their own branch/main web pin, following moves while refusing cycles, dead fragments,
  invalid URLs, malformed pins and foreign Team pins: each leaves the label. Sibling inspection is source-only,
  contained in the source folder and cached per draw; a deployed page reads its siblings as git holds them, a
  blob's at that branch's tip. Validation reads no files, Git, pins or network. `reader_project(..., links={base, sheep})` enables
  resolution only in the final draw; blob deploy metadata now includes the repo. Entry points and the page format stay
  on the form until S17.

- repo-sheep-team S3: a repo's own Team (`sheep.repo_teams`) is settled on the doc's pin before `keel sheep` sends, lets go
  or adopts anything (`team_settle`). The server is asked where the page lives: in that Team, the page keeps its address and
  the pin its Saves, and only the Team fields change; elsewhere, the deploy stops and names the owner's
  `spacesheep spaces update … --team-id …`; gone is believed only where the loss is proved; whatever does not read sends
  nothing and changes no pin. Each host settles its own pins, a hook asks nothing, and a change that involves another pin's
  page waits for S4; until then a page settled there and moved later still takes the next commit, and the pin lets it go.
  The pin records the source as `team_entry`. An older core with a map in the registry sends no page. With
  no entry, nothing changes. New suite: `tests/repo_team.sh`.

- repo-sheep-team S2: `lib/scope_publish.py` reads where a pin's page lives in one place, `page_evidence`, for the deploy,
  the audit and the watch to share; none of them asks it yet. It compares Teams by server id alone, calls a page that had
  a Team gone only when its loss is proved, and leaves every contradiction or failed read unread. A refusal is judged by
  its own code on both roads, the CLI's `call` (now in an MCP envelope too) and keel's MCP client, which keeps the refusal
  whole.

- Three new Linux shards, `lookout-2` to `lookout-4`, and `test_lookout.sh` in four parts (`TEST_LOOKOUT_PART=k/4`, `side`
  keeps the first): whole it was 38 to 46 minutes of `keel-side`'s 39 to 53 on a cloud runner, and a slower runner cut the job
  at its 60-minute step. No case changed; unset, the suite runs whole as before, and so does a plain `check.sh`. The new
  `tests/shards.sh` proves the shards on stand-in suites, and that no section of the suite is lost or run twice.

- The lookout drops a carried `save` event only for a newer Save that raised its own event or ended; one that a settled
  `save` skipped no longer takes the older event with it, and an event that also stands for such a skipped Save stays.
  A Save whose `comments` is no list ends no pass.

- A fetch over a connection that has stopped moving ends by itself and fails as any failed fetch does: a dead HTTPS
  connection held a build's `keel status` for over four hours. keel's fetches end after 300 s under 1 byte/s
  (`FETCH_STALL_S`), with no bound on a slow fetch that still moves; an ssh origin is left to ssh.

- The Course page tracks each note editor with a local generation and an unambiguous identity tuple (requirement or line
  and row, generation, full quote and text) for both dirty state and sent-note filtering, keeping bookkeeping off the wire
  and preserving the offline whole-form store. Distinct rows, identical list lines, edits back to the same words,
  programmatic replacements, removed-and-retyped notes, failed sends, in-flight edits and colliding restored drafts all
  send without suppressing one another (`PAGE_FMT` 31). In the lookout, `_save_restated` checks raw `room_data` notes too,
  `approve_split` and `lookout_events` pass the pin's room to settlement and note-debt checks, and carried `save` events
  retire cleanly when restated by a Save already held on origin (`tests/decision.sh`, `tests/approve_events.py`,
  `tests/test_lookout.sh`; keel-save-notes S3).

- Internal reader inline helpers (`reader_inline_tokens`, `reader_tokens_html`, `reader_tokens_plain`, `reader_inline`,
  `reader_plain`, `reader_heading_split`) tokenize each raw reader inline run once after paragraph joining and before
  HTML escaping, styling or heading splitting (reader-page S14). Code spans stay literal with backslash parity at
  backticks; balanced `[label]` and `![alt]` frames emit plain labels for images, badges and denied destinations while
  allowing only `http(s)://` URLs with a host (and an optional resolver hook for S15 on the final draw alone), percent-
  encoding unsafe characters and HTML-escaping once at emission with no active links inside links. Ambiguous link
  framing (unmatched `]` before `(`, unmatched `(`, another `](` inside a destination, whitespace or a title, a
  backslash in the destination, backslash-escaped brackets or parentheses in a link, or an angle-bracketed destination)
  is refused by raw source line in `reader_project`. Reader headings, table labels, quotes, options, requirements, flags
  and missing standalone SVG figures share these tokens without leaking denied paths; shared `cell_text`, form
  `inline()`, `reader_copy` and page entry points stay unchanged until S17.

- An ordinary session pull on a `claude/*` branch repairs missing notes from retained Saves behind the pin, in separate
  commits preserving their viewers. The preview shows the same repair; answers, feedback, priority and approval remain
  outstanding, and a Save the doc settles, a waiting one and a recorded refusal are left alone. A room read that skips
  an event, contradicts its cursor or no longer matches the drain repairs nothing, says so and holds back no answer. A
  note taken in before receipts existed may be written once more. New
  whole-Save settlements name the full source event, so a reused timestamp or sequence settles no other event. An old
  timestamp-only line still counts where git history proves which page and Save it meant, at the doc revision being
  judged; with no such proof the Save is replayed (keel-save-notes S2).

- A page's lone Mermaid diagram that does not parse is cached as its own failure. Its two themes failing alike read as a
  failed browser run, which held every diagram on the host off for ten minutes (`MERMAID_OWN`).
- A page is no longer replaced while a Save waits on it: before every send (CLI folder deploy, refused-base and
  live-parent retries, confirmed-loss replacement, and `answers_road`'s `create_version`), `sheep` runs `deploy_guard`,
  draining the room, reloading the pin strictly (`pins_or_hold`, before `Routed:` seeding), and holding (`DeployHeld`)
  when a Save waits, the room or pins do not read, `SPACESHEEP_KEY` or time (`GUARD_LEFT` / `DEPLOY_MIN`) is short, or
  the page space, receipt or source moved meanwhile. A hold leaves the served page, cached HTML, pin (`sha`, `version`,
  `receipt_shown`, `deployed`) and git untouched, records a first Save touch, forgets a refused base before retrying,
  and names the full recovery command (`keel sheep pull …`, or `regatta helm backlog publish` for Helm's backlog; a
  malformed Save holds without naming a pull; non-pull holds keep reason and retry within 120 characters). `keel line`
  never falls back to a blank local form on a hold or a map that is torn when it starts; `sheep --hook` without a key skips unpinned docs and
  reports pinned updates; optional anchor carry and adoption reserve `GUARD_LEFT`; `lookout_redeploy` retries an unshown
  receipt on a local publishing pin even at unchanged SHA while keeping ancestry and ownership checks. A Save whose every
  answer is to a Record's closed question stays on the pin and holds no page, as a pull leaves it. A hold met while an
  Approve button is renewed reaches the hook's row as a note, its command whole. No-event limit:
  a Save another host took in or a repeat raises no lookout event and holds until an authorized session previews with
  `keel sheep pull <doc>` and pulls, or runs `keel settle <doc> save:<seq> --why "<reason>"` in an attended session and
  commits for an old Save history already took or overruled. Remaining limits: a caught-up restarted room already past
  the cursor is not seen (until S2); a take missing from a rewritten source is not detected (until S10); a fresh
  `Routed:` pin or second host reads from zero and can hold or replay prior Saves without proof (until S3); and
  per-call timeouts do not catch a room that trickles past them, ending at the checkpoint's 30 s kill (until S8)
  (keel-deploy-saves S16).

- ship-priority S4 (2026-12-29): the lookout watch reads the pages of live ships (`dispatch-queue ship-priority live
  --json` once per refresh, `main` included; keeping the last answer on exit 4) and hands an owner's priority Save
  (from a viewer `keel/owner-viewers` lists, R16; the last click stands, one sent later in the same second going out a second on) to `ship-priority set --at --by page`,
  with `--branch` for a `claude/*` pin (R15), outside its lock and bounded. A ship page's first read in a process scans
  from seq 0 for priorities alone, and `refresh` also takes drained Saves in `pin["saves"]` (Limit 19); with no row,
  Saves older than S4's landing (`SHIP_PRIO_SINCE`) are ignored. Failed calls retry in memory on the next refresh (0 and
  6 are done). A priority-only Save (`priority_alone`) is no answer: it writes no `save` touch, does not count in
  `sheep_wait`'s `due()`, stops no Approve's receipt on a landed doc, and triggers no lookout pass
  (`tests/test_lookout.sh`, `tests/watch_job.sh`, `tests/deploy_saves.py`).

- answer-to-merged-branch-redo S4 (2026-12-30): `landed_answer_refusal` accepts proved post-landing brief reuse from
  `ask.branch_landed(..., reuse=...)` without reading main's Record while keeping a live source's own Record
  authoritative; for landed branches and pages already keyed on configured main (`_main_branch_refusal`),
  `_main_item_verdict` compares each submitted item, by the revision its page showed when that reads, on one
  main read, reporting distinct reasons for still open (including reopened via `ask.item_open`), missing document,
  missing item, changed title, answered already, and unread main, and `plumb_where` re-verifies the confirmed origin tip
  after a recheck fetch. A doc that does not parse is no passing failure, so an Approve on it still gets its receipt, and
  a second verdict that fails to read keeps the first one's reason (`modules/helm/tests/test_landed_answers.py`).

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- Internal `reader_project` carries the raw form's comment ids and exact private placement records through the
  reader's retained own lines, including hidden repeats and split table rows (reader-page S13). Validation and
  display allocate no ids; only the raw form walk numbers them. Options and requirements draw as ordinary lists,
  a requirement with its id and priority, option details under their parent. Joined table headers, collapsed
  comment targets, a quote split or moved under a requirement, and changed ordered numbers are refused by source
  line, also where the form draws nothing. The numbers to keep are the source's before its notes were saved: the
  saved text does not say whether a blank line under a note was the author's, so each run of notes is read both
  ways, and a number that differs in any reading is refused. The page entry points still draw the author's form
  until S17.

- When `keel lookout watch` sees a Save on a held or swept page, it immediately pushes an ephemeral "received" receipt
  mark (`received_at`, `received`, `state`) to every open tab on that page before the one-doc pass runs, best-effort on
  a bounded background thread so a failed or stalled push never delays or stops the pass (`save-received-mark`). The
  page reads "Received at `<time>`, taking it into the doc" until the real receipt (`Taken`, `Partly`, `Refused`,
  `Approved`) replaces it; if the pass fails, is killed or gives up on its lock, the watch pushes a retry mark saying
  the Save is safe and will be tried again; when the doc already held the Save's words, so no receipt comes, a cleared
  mark gives the page its earlier word back. A mark lasts a day at most, and a restarted watch keeps it. The mark never stands in the pin as taken, never clears a hold, never
  overwrites a newer receipt, stays across a reload while the Save waits (in browser storage and via `memo-open`
  re-push), and carries no words, names or paths in the mark or the log; when the watch is off or dead, the page keeps
  today's wording. `PAGE_FMT` 30 redeploys existing pages with the new script (`tests/decision.sh`, `tests/keel.sh`,
  `tests/test_lookout.sh`).
- A branch's Course page has an **Approve** button. One click records the owner's yes in the doc (`approved <date>` on its
  Status line, by the pull or the lookout) and starts nothing; the line under the buttons says so and names the
  `dispatch --ship` a session runs once the doc is on main. It is drawn on a `claude/*` branch's page where no decision is
  open, no step has begun, no approval stands and main does not hold the doc (`approve_page`); elsewhere the page's `?`
  sheet says why there is none. It waits while the tab holds unsaved words, and after a Save until a page is loaded that
  has it. It goes 13 days after the page was drawn, and the next deploy brings it back. A refused Approve shows its whole
  sentence. `PAGE_FMT` 28 gives a page already up the button at its next deploy (`tests/approve.py`,
  `tests/decision.sh`; keel-approve-split S3).

- The Stop lint flags a memory written or edited this turn whose frontmatter `description:` names a day after today: an
  ISO date (with or without a time), a weekday with its month and day, or `until`, `till`, `back on` or `on` a weekday.
  A dated revert belongs in `clock schedule` (`dispatch --at` for a one-off date) or `/todo handoff`. Past dates, dates after `since`, `MEMORY.md` and files
  outside a `memory` folder pass; the file is read from disk, and older memories are never scanned. A weekday followed
  by another day's date is judged by itself. All dates come in one finding, given once for each write, at the first stop
  after it; `--check-reply` says how it clears.

- A Save is taken in and its receipt shown before the rest of a lookout pass. On stand-ins, their delays partly read on a
  node (git, the queue, this host's sessions) and partly assumed (the page, the other hosts), from the watch seeing a Save
  to its receipt: median 32.4 s and p90 32.8 s before, 9.5 s and 9.7 s now; beside a full pass 29.9 s
  and 32.8 s before, 9.6 s and 10.8 s now (ten Saves each; `tests/lookout_turns.sh --bench 10`; not yet measured on a
  real host). The watch hands a Save's docs on alone and first. Where the doc's session is idle here, the pass commits as
  soon as the page is read; the other docs' pages, other hosts and the queue come after. A Save seen while the watch's own
  pass over other docs runs still waits for that pass, as before. A full pass gives its lock up between two docs to
  whoever waits, and leaves the docs read meanwhile to that pass. It gives none with under 300 s of its poll's time
  left. A pass that finds a pull by hand has taken the Save says so and tells the session, where it said "refused"
  with git's words about diverging branches. Each pass's line ends with its seconds by stage (lookout-pass-faster).

- `reader_omit` finds what a reader's copy leaves out of the author's own workflow: each decision whole, with every
  reply under it and all that is indented into its list item, the saved notes and an Approve's line, and the feedback at
  the doc's end (reader-page S11). It reads decisions in the lines left without comments, so a comment that holds a
  `D2`, a heading, a rule or half a fence cuts none short, and takes a note's extent from `render_md`'s own blocks. What
  neither gives is an error with its line: a note inside other text, anything but a quote straight under a note, text
  straight under a decision or a reply, text under an answer's last quote where that has no agent's label (`Done.`,
  `Settled.` and the like), a code fence under an answer (these two in a decision with a Recommended line), text under
  an empty `➤ Answer:`, a `Reversible:` line or an Answer or Recommended mark anywhere in a line outside every decision,
  a keel reply away from its decision or note, any bold-led quote but a callout below a note, options below a reply.
  Internal until S17: the page stays the author's form. Limits: text past a note's first blank line, or past a heading
  or `---` at the margin in an answer, counts as the author's and stays, and so does text under a quote the owner gave
  an agent's label, since nothing in the file tells the two apart; a line that starts `D1 — …` is a decision to `parse`,
  and goes with the rest of its section.

- A note saved on the page is taken in once and clears the gate after that one pull, on a table row or with its line gone
  too. Each is written with a receipt over it (`<!-- kn1 KEY SEAL -->`, which the form and the reader's copy leave out):
  KEY names the room's event and the note's place in it, SEAL the paragraph as written. The pull and both gate checks
  read that pair, never the words, so "yes" on two rows is two notes, and the same words in a later Save another. A note
  edited or cut by hand is owed again. An event with no receipt in the doc is judged by its words, as before. A note
  that would push the header past line 15 joins the feedback. A Save whose notes do not read, or whose note would change
  an answer or what a reader sees, is refused and kept (keel-save-notes S1).

- A Save into a `Reader copy:` doc writes its feedback under a `## Open feedback` of its own where the doc's marker,
  with the Save's answers and notes in, does not run to the doc's end for good (an early pointer or section, an H1, a
  lead a later Save could lift into the head), so the owner's words are never under a public section. A note on a saved
  note goes below that note's words, never between them.
- A `Reader copy:` line under an early `## Open feedback` with a dated note is the owner's though a comment stands
  between the two: that doc is no reader copy, and lint says nothing. An H1 or a lead line there still hides nothing.

- Requirement observation extents include every parser-owned line and emitted child, including a flag extending
  beyond a `page_parts` slice ending before a decision card. Observation preserves form HTML, ids and private records.

- A pull's receipt no page has shown yet (its redeploy failed, or the page is lost) keeps its refusals and the answers
  the doc kept until a deploy shows them: the next pull's receipt carries them, bar a Save it judges again or an item it
  answers, and so does the pin that adopts the page. A pull or a lookout pass whose Saves another pull took meanwhile
  leaves that pull's receipt. A later Approve's verdict ends an older refused one's line.
  Until S16 the next deploy shows it; the lookout does not retry by itself (keel-deploy-saves S15).

- `keel routed notes` says "a soft promise" on the card of a note marked `promise: soft` (meeting-recordings S4).
- Lost Saves keep handover held even without a spacesheep key or CLI. Pageless plumbing verifies origin's surviving
  branch and leases its push, so recovery cannot recreate a deleted branch (keel-deploy-saves S14 review fixes).

- A lost page's hold on a published main names a road main accepts: a preview pull that prints each waiting Save's time
  and words, then a PR that settles them. The write pull it named before is refused there. `keel line` holds the page,
  with its other links whole, where the pin map does not read (keel-deploy-saves S14).

- Saves that wait from a lost page follow their doc through a rename or a landing, where they stayed behind on the old
  pin. A Save's viewer rule moves with it from the scope fence, not the pin alone. A pull on a live page never stops on
  which page a Save came from, and a page the `Routed:` line names is not a lost one. `keel settle <doc> save:<n>` sets
  aside a lost page's Save that has no time to name (keel-deploy-saves S14).

- A doc renamed after its `Routed:` page was lost is held like any other, never given a blank page. The old doc of such a
  move owes a gap in `keel line`, where it printed an empty link. A recovery command names the core's keel by its whole
  path, and its preview shows a carried Save's words beside a live page too (keel-deploy-saves S14).

- Save receipts remain valid across adoption and another host's raw drain: local viewer-policy evidence no longer
  changes their identity. Adoption checks the selected source text, including commits held only in a poll mirror
  (keel-deploy-saves S14 review fixes).

- Confirmed page loss keeps carried Saves and their room/viewer policy for a batch pull before replacement or adoption.
  Unknown provenance holds; Helm's deleted backlog page keeps its identity and stays stopped. Recovery commands remain
  whole through line and lookout diagnostics (keel-deploy-saves S14).


- Requirement and flag observations include text resumed after fences or blank lines. Option observations keep their
  own-text endpoint separate from consumed child lines in every rendering mode. The existing parsers supply these
  endpoints without changing form HTML, note placement, comment numbering or parser return records.

- `render_md` has an optional block observer reporting source extents, own lines, nesting, heading levels and
  physical table rows independently of comment placement. The internal `reader_blocks(reader_copy(text))` candidate
  keeps nested fences whole across blanks and apparent siblings, ends lists at margin headings and rules, and
  refuses disagreement with the core's fence extents. It resolves no links or assets and allocates no ids.
  Author forms and public entry points keep their existing rendering until reader-page S17.

- The reader-page design replaces S2 with eight independently testable steps. The plan now specifies when
  ambiguous scaffolding or links fail lint, how visible blocks keep form comment ids, and when to switch the
  page and pin format together. This design change leaves rendering and release behaviour unchanged.

- The lookout now takes in a Save on a page drawn with Approve (`lookout_approve`, rows 3 to 5 of "The pass"). With no
  session or run on the branch, `_approve_pull_row3` pulls it onto origin's tip, wakes and starts nothing, and raises
  one card for what the pull did: a refusal, a Save set aside, an answer left out for another given after its page was
  drawn, words taken in; an Approve recorded, here or by another host's pull, raises none. It waits while a session of
  the branch is being woken (`flying_wake`, wake_target's own test). A comment that asks for work, claimed or offered a run
  or about to be, stays on the page for that run (`less_asks`), with any reply under an open offer; a claim keeps it two
  hours, or until the session it names has ended (`ask_open`, `run_ended`). Any other comment is taken in and refuses the
  Approve beside it. `claim_holds` lets a request go for a take no older than the request's own words, and reads no claim
  from before the last take, so work asked for anew under a comment taken once starts one run, whichever host claimed the
  comment before. A pull that stops leaves the Save on the page for the next pass, or is judged as row 1 where the doc
  landed or its branch went meanwhile. An idle session on this host is hailed once to pull (`approve-held` where only Approves wait, else
  `save-held`), and never a second time; work asked for in a comment is told to it first. An approval recorded closes the
  card that asked for another (`approve_unrefuse`). A held `sheep wait`, a run at work, queued or elsewhere, and a failed read
  wait. The two-hour card counts from the Save's own time. Nothing changes until the Approve button is drawn
  (`tests/approve_act.py`; keel-approve-split S6).

- The lookout redraws a page drawn with Approve only where that is right. `lookout_redeploy` skips a doc on the pass that
  refused its Save because main holds it or its branch is gone (`skip`, that pass alone: no 30-day bar), a branch origin
  let go, a landed branch's page main's key has not adopted (unless its doc still asks something), and a page whose
  landing cannot be told because main did not fetch. Neither it nor a `sheep_pull` that judged an Approve deploys a
  page this host never drew or adopted (`pin_drawn_here`); a plain answer's pull redeploys as before. The pages a pass
  reads, and how often, are held by `tests/approve_redeploy.py` (keel-approve-split S7).

- `keel sheep prune` keeps a pin that holds a Save not taken in, asked again under the pins' lock, and a drain whose pin
  was pruned meanwhile puts it back with the Save. A page's or a board's answer is pushed only while origin's branch
  stands where it was read: one deleted or moved since is refused, never brought back, and the Save stays on its pin.
  `keel serve`'s own push is as it was (answer-to-merged-branch-redo S3).

- `_memo_rows()` now walks the six legacy doc folders and each worktree with `os.scandir`, listing each checkout
  folder once and passing worktree entries to `repo_label()` only when the checkout lacks that name (leaving symlinked
  checkout entries for `exists()` to judge). The rows returned, newest-copy-wins and the `docs/record/` and
  tidy-report rules are unchanged (`tests/records.py`; ev26-keel-walk).

- `plumb_where(memo, origin_tip=False)` adds origin-tip mode (no local branch required; stops on a held, mid-rebase
  including detached `rebase-merge`/`rebase-apply`, or tracked-dirty worktree, a local branch strictly ahead of origin,
  or a failed fetch; leaves a diverged local branch untouched; always returns `origin_only=True`). `plumb_commit`
  pushes `origin_only` commits with `--force-with-lease=refs/heads/<branch>:<base>` so a dropped or moved branch is
  refused (`stranded`) and never recreated, then fast-forwards an ancestor local branch (and clean, free worktree) via
  `plumb_advance`. `sheep_pull` adds `origin_tip=False, wake_park=True`. Live at once on the roads there are: a worktree
  detached mid-rebase stops every plumbed pull, a take-in past a diverged branch pushes under the lease, and
  `origin_view` adds `moved_since`, so a rebased checkout ref fetched or pushed after helm's last read of origin wins
  over an older `ask_mirror` commit; a Team page's Save still looks for its commit in the mirror (keel-approve-split S4).

- `reader_body` gives the lines a reader's copy draws, each with its line in the doc, or the errors that keep it the
  author's form (reader-page S12). On top of `reader_omit` it leaves out the sections Action plan, Legend, Decisions (Open,
  Owner and Fundamental too), Not verified and Open feedback, numbered or marked up, from a heading at the margin to the
  next as high or higher, a `---` in one ending nothing; every head row with its labelled and wrapped lines; `Written by`
  above the first section; and a Legend, Not verified or feedback lead that is one line and its whole paragraph or list
  item. `render_md` says where each block ends, and a last draw must show every block that stays as it was. Refused with
  its line: such a lead inside other text, of two lines, or, as a list item, with something indented under it, past a blank line too; one
  that may be the author's prose (`**Legend has it** …`, `Not verified live: …`, `What is not verified: …`,
  `⚠ Unverified: …`) or stands in a quote; a lead, a head row or a
  byline ending in a colon over a list, a table or a fence; an indented heading of those names, in one of those sections, or
  a second `# ` one; text under a feedback lead; a reply under a lead;
  a labelled row the `Reader copy:` line parts from the head rows; a decision or a feedback marker that ends a line of
  public text; a feedback marker with a section below it and no dated note; a `> **Stop answer` away from its decision.
  Internal until S17. Limits: a section goes by its first words, so `## Decisions taken` goes, and `## The decision` and `## What
  could not be verified` stay; a paragraph apart from a bare `**Not verified:**`, or a block under
  such a paragraph that ends in no colon, is the reader's; `**Unverified accounts** …` in bold goes as a lead; `Legend for
  fig. 2: …` stays, and so do `2.1 **Not verified live.** …`, its number with no full stop, and `**[x] Not verified live.** …`;
  words after a lead's bold are its claim, so `**Not verified** (S1)` goes and the list under it stays.
  A sub-list label four spaces in, with its claim two spaces in past a blank line, goes and the claim stays. In an omitted answer,
  a lead that is no bullet, then an indented bullet that may be a lead, leaves that bullet's child past a blank line drawn.
  Action plan and Decisions are read in headings only; a body paragraph that opens with `Status:`, `Verdict:`, `Gate:`,
  `Routed:` or `Priority:` goes as a head row does, unsaid, and so does `written by` in any case above the first section;
  a dated note saved straight on an early `Open feedback: …` line makes that the feedback, to the doc's end, unsaid.
- In a doc's head, a `Reader copy:` line that the owner's words take (a saved note's paragraph, an answer, dated
  feedback) is theirs, whatever hide tags stand round it, so a plain doc with `<!-- toc -->` straight above its
  feedback stays plain. Put the head line above every decision and feedback title, with a blank line above it; a Save
  leaves one under each note it writes. Two limits. A head line straight under a saved note, with a whole comment or
  hide between them or not, or under a decision's `➤ Answer:` or dated feedback that a broken hide was meant to cover
  (a blank line does not help there), makes no reader copy, and `keel lint` and `keel build` say nothing. While a doc
  is no reader copy, a Save puts a note on a hide's close tag, or on the hidden paragraph straight above it, under the
  tag and not in the hide; and a note that lost its line keeps its quote's comment or fence marks, so lint refuses the
  repaired doc until that line is reworded (reader-page S9).

- answer-to-merged-branch-redo S2 (2026-12-28): a Record reads as history. `record_banner` takes a `> **Record.**` quote before the
  first D-item whose words say an open item here is stale, on a doc with no live `Status:`; the "No chart yet" banner a landing stamps
  retires nothing. Its page shows the prose, the answers and Open feedback with no
  card, box or Save (`PAGE_FMT` 28), and the lookout redraws an older page of one on its own, ten a pass. The memo lists, Team and
  subscription reads count none of its questions; an old answer's event or Save is skipped with its words kept, and
  looked at again should the doc ask anew. Comments and Open feedback are taken in, an Approve is refused, and a stand waits for nothing. Main's Record closes a landed or deleted branch's question, never a live branch's.
  A thread taken before, resolved or talked in stops no pull of a Record, `sheep pull` names each Save it leaves on the pin
  (`record_held`), and `keel parse` says `record`.
  Which questions are history is `record_closed`'s to say: those the fork's copy of the doc (at the path a move took it from) held
  as a Record already. One the branch puts under the banner, retitles, or empties to ask again is still asked by the poll, the stand and the landing alike; an answer
  to it waits with a card, and `keel lint` refuses it. A Save of feedback alone is taken in, or carded once the branch has
  ended; one that also answers an old question waits whole, and the page is told once. A Record's page still tells that it was opened and read, and
  shows a refused Approve's why. The unasked redraw never puts a lost page up as a new one, and `sheep wait` names an old Save once and listens on.
- `keel sheep pull`, `fold_page_saves`, `lookout_events`, `lookout_gone`, `save_owed`, and `waiting_saves` now share one
  exact rule for a settled Save (`settled_exactly`): a live (unfenced) `> **Settled.** Save <savedAt>:` line on the doc.
  Bare sequence numbers and closed fenced examples never discard a Save; a legacy line left inside an unclosed code fence
  holds folding (`sheep_pull`, `fold_page_saves`, `lookout_gone`) and names the repair (close the fence above the genuine
  record and commit). `keel settle` searches both `pin["saves"]` (including pageless `held_only` pins) and the room,
  refuses an ambiguous bare sequence across restarts, closes any open fence with `fence_closer` only when no earlier
  `> **Settled.** Save` line sits inside it, accepts a pinned waiting Save even when git already holds or overruled its
  words, and refuses a Save without `savedAt`. Settled Saves are excluded before attribution, priority, merge, and lookout
  `save` event emission; a written pull acknowledges them in its receipt (alone without a commit or alongside later
  answers), preview consumes nothing, approval-only Saves stay out of `waiting_saves` for their judge, and an unjudged
  Approve carrying words names its missing prerequisite. A page's feedback, note or answer that reads as a settlement is
  quoted or indented, so only `keel settle` writes a live one. The board of the host that settles a Save hears at once it was left
  out, not taken; the lookout skips its event, before or after the pull that acknowledges it, and with no live session
  tries again each pass one held by an unclosed fence. `keel sheep wait` listens on past it. With a doc
  that does not read for two minutes the wait ends 1, naming the unsettled Save that waits and the commands that take it in
  (beside new comments too); an Approve, or a Save the doc settled when it last read, waits to the idle limit. A `savedAt`
  that is no whole ISO time counts as none. A Save without one that a pull here refused holds no gate again; one a pull
  took in holds none on the branch that took it nor on a ref with that commit (`bare_saves`, which moves with the page on
  an adoption); elsewhere the gate names the branch whose pull took it. Two Saves of one time are not settled while a
  pull can still take either: `keel settle` asks for the pull first, then settles both by one line and names them. A
  thread's `--why` that reads as a Save's own settlement is refused. On a page drawn with Approve a settled Save stands
  for no older one, so the lookout still hears of that.
  A settlement that later words closed inside a fence reads as an example, so its Save folds again. Page
  updates can still hide pending answers until S16 (keel-deploy-saves S13).

- A room or a pin map that does not read whole no longer costs a Save. A drain refuses a `live_events` answer with no
  event list or cursor, an event with no number, a Save with no answers or a page that repeats, and moves no cursor: once
  the room answers whole, the next drain takes what the bad one showed. A bad Save the room keeps stops that page's
  drains. An empty answer that says `next_after` 0 keeps the point the read had reached, and what arrives between that
  answer and its check is taken once. A torn `sheep.json` is never written over, nor a second page made beside it. A page
  drawn from a branch takes its text, figures and version from one commit, and a git read that fails stops it. A page
  update can still hide pending answers until S16 (keel-deploy-saves S12).

- answer-echo (2026-12-26): the lookout no longer hails a session about an answer that session recorded and pushed itself.
  It reads `Ask-Session:`, the trailer `ask answer` writes: where the session a hail would go to is the one named on every
  commit that wrote the answer, and the item among those its `Ask-Answered:` trailers name (words the owner typed under
  another item go in with the same commit), the event is settled as `own`, with its line in the log. An edit on GitHub, a form Save,
  another session's answer, an answer from a session that has ended and a commit without the trailer hail as before, and so
  does anything git cannot settle. An answer written again after a pass saw it now hails too, while the doc has an open
  item or its page is pinned here: the pass record keeps a hash of each answer's words (`said`). `tests/test_lookout.sh`.
- The lookout reads each page drawn with Approve, whether or not its doc asks anything, and gives each Save on it one
  owner by one fresh read of origin, never by helm's poll. With a D-item open, a Save with words is the usual `save`
  event, under main's key once main holds the doc, and an Approve waits. Where main holds the doc, or origin let its branch
  go, the pass refuses the Approve on the page's receipt, or leaves the words on the page, with one card, under main's key
  so the board keeps it once the pull request ends; with nothing open, an owner's priority no copy took is among those words. An origin or
  `Routed:` lines that cannot be read end nothing: a Save the usual event has stays with it. Each `save` row in the
  lookout's log now names the Saves it stands for. A Save still waiting two hours after it was made raises one
  card. No pass takes a Save in from such a page yet, and no page shows the button (keel-approve-split S5).

- The plan for keeping saved answers visible splits the publication guard into five steps. Under
  that design, a repeated Save needs an ordinary pull unless a commit proves prior intake.
  This revision changes the design only. Page updates can still hide pending answers.

- In a doc with a `Reader copy:` line, `keel lint` now refuses a copy whose lines draw no top-level `# ` title or no text
  outside headings and head rows (`reader_drawn`, judged on `render_md`'s own HTML with the head line drawn as a blank line,
  so text straight under it stays its own paragraph and a code fence with a word in it, or a figure, counts as text). A refused copy draws
  the author's form with `<meta name="keel-reader" content="form">`, and `keel build` says why (reader-page S8).

- answer-to-merged-branch-redo S1 (2026-12-26): `landed_answer_refusal` guards `plumb_where`, both `sheep_pull --write` roads and `lookout_act` before ref movement, mutation or seeding, using `ask.branch_landed(..., confirm=True, fresh=True)` and configured `main_name`; preserves `core.sshCommand`, suppresses prompts, bounds explicit and lazy blob reads (`_read_git_blob`) to the caller's remaining budget, allows Approve-only receipts when no pending words wait, keeps waiting Save cards past `card_open`'s branch-end filter and throttles repeat `page_saves_outcome` reports on unchanged reasons. A Save main holds already ends as skipped (`saves_on_main`: the same question by helm's item hash, a session's relay of the owner's words too, an item the page only sends back by its words alone; its board rung reads taken), an `ask` that raises as it loads, or a git that will not start, leaves the answer waiting, a Save whose unpushed commit was lost gets one card naming it (`lost_save_card`), a landed doc's Save on its branch's pin alone ends once main holds it, the Approve road's reads take the configured main (`doc_main`), a repo with no origin keeps its local road, an empty page on a landed branch ends well, and without helm or wharf-runs installed keel asks only whether the branch is on origin (`answer_main`).

- `templates/agy/skills/keel/` (agy-kit S13, 2026-12-26): `/keel` for an Antigravity window, installed by wharf's `agy-handoff bind`.
  It drafts and lints a decision; the page and the answers stay with the Claude session that receives the branch.
- send-host-text (2026-12-25): a lookout take's `host:` line, and its acted mark's, names a host called after a
  confidential scope by the core's `own_word` in an open repo: a stand-in with that host's own mark, so two such hosts
  never claim each other's take. A scope's own repo, an ordinary host and an older core keep the real name. Readers know a
  host by either name (`take_is_ours`). Where the scope registry does not read, no first take is made; a take already on
  origin is renewed and marked acted under the word it has (`host_word_saves.py`). A session is told once of a seed
  whose marks carry two words of one host.
- `paste-paths --stop-hook` checks across repos that turn deliverables — `SendUserFile` paths, existing `.md`
  files written under their own Git root's top-level `docs/` (excluding `docs/handoff/`, with real-path
  containment), and literal existing `.md` operands of direct or Python `keel line` calls — are linked (or, for
  sent files, named) in the final message. Failed tool calls are excluded by call ID, a background wait with no
  closing kind and a `WAITS` tail defers the check through its notification, completed stops reset collection,
  probes run inside one `bounded_call` of `2 * probe_scale()` seconds, and shown findings log through S1's
  `gate_record` as `deliverable:<sent|doc|keel line>` (stop-gate-redo S2). A heredoc opened in an unclosed
  substitution now ends on a backslash-escaped delimiter too, for the older paste checks as well.

- `paste-paths --stop-hook` checks the last message's prose in workflow checkouts for `\bthe manager(?: sessions?)?\b`
  and appends a `say skipper` correction after main's findings, preserving order, the six-finding limit, relays and
  resend rules. Live shown corrections in `found[:6]` are logged once per kind through plumb's `attention.record` as
  `StopGate` with empty detail, behind a post-flush `bounded_call` of `.5 * probe_scale()` (stop-gate-redo S1).

- The Course page carries a Priority switch (`low`, `normal`, `high`, `force`) beside Skipper mode, lit at the doc's
  current `Priority:` word on every load (`M.priority`), with nothing stored in the browser's draft or `localStorage`.
  A click goes out once with the next Save carrying a fresh answer, note or feedback (never one whose answers are already
  on their way; restored if the Save fails), and a switch-only Save is refused with a sentence saying so; a pushed
  receipt updates the switch to the doc's word unless the owner has an unsent click. The switch is disabled with its
  reason wherever a Save sets nothing: non-spacesheep pages (`keel build`, `keel serve`), briefs (`docs/handoff/`),
  helm's rolling page, landed or non-`claude/*` branches, Team pages with `keel/owner-viewers` unset, and pages with no
  open decision. `PAGE_FMT` 27 redeploys existing pages (course-priority-steps-s3-redo S4).

- In a doc with a `Reader copy:` line, `<!-- reader-hide -->` and `<!-- /reader-hide -->`, each a comment on lines of its
  own, hide what stands between them from readers. What is hidden is dropped as a comment is: a list or a table goes on,
  and a blank line stays only where the hidden part held one. In a code fence the tags are quoted. `keel lint` fails, each
  by its line: a hide inside another, a close with none open, one that never closes, `reader-hide` left as text, and any
  comment that names `reader` or `hide` and is no exact tag (`<!-- /reader hide -->`, `<!-- for the reader -->`), but for
  a commented-out `Reader copy: on` or `Reader copy: private`. It fails a tag in a decision or under a feedback title too,
  down to the next heading or `---`, an open tag right under a saved note, and a feedback title in a hide, since a Save
  writes there with no eye for a tag: hide a whole decision with a `---` above the close tag. Limits: a tag misspelt in
  both words (`<!-- raeder hdie -->`) is a plain comment and hides nothing, tags under a stray fence line are code, two
  hides that each hold a lone fence line hide what stands between them too, and a fence in hidden text, with no blank line
  there, does not end the list above it. keel's own quote beside a saved note holds `reader-hide` with a space in it, and a
  Save writes an exact tag in the owner's words as plain text, its signs set apart by no-break spaces. The bare word there
  fails lint; a tag typed straight into the file under a blank line in a note is read as the author's. A note on a hidden
  paragraph is saved in its hide where a blank line follows the close tag. Until the page for readers is drawn, the page is the author's form, which shows hidden
  text (reader-page S7).

- `keel sheep pull` takes in a page's Approve: a Save with `approve: true`, the seal of the text its page drew (its SHA-256,
  now in the page's data) and no words. It counts only from a viewer `keel/owner-viewers` lists, where the pull takes
  nothing else in, the doc's text is the one the page drew and the doc is approvable. The pull then writes
  `approved <date>` on the Status line, which every stamp and merge keeps, and a line under Open feedback. Nothing starts.
  A refusal is one sentence on the page's receipt, and the pull redraws the page, though the doc asks nothing. Where main
  holds the doc, or origin let its branch go, nothing is written, pushed or redrawn. Where origin cannot be read, the
  Approve stays in the pin. Each verdict is a row in the lookout's log. A page's words that spell a Status line are
  written as a quote, or indented in an answer. `keel open` lists each approved plan on main with no step begun. No page shows the button yet
  (keel-approve-split S1).

- A prompt that holds picks and nothing else (`D1: B / D2: A`, a bullet each, `D2 B, as recommended`) gets a note before the
  reply (`hooks/doc_answers.py`): the picks, helm's `ask answer` that records one, and to say they are taken. It names no doc
  and grants nothing, since a prompt hook cannot tell who typed. Silent in an unattended run, on a launcher's brief or
  another session's wrapper, on a prompt with any other line, and where helm or the core is not installed. README states
  the rule once ("Picks typed in chat are the answer"). The pick grammar and the fence reader are in `lib/chat_picks.py`,
  which `paste-paths` reads the fence rule from (chat-picks-gate-redo S3).

- The lookout, its pass and its watch, drops a page as unasked only when helm's poll scanned that page's repo. A doc open at
  the last pass that `asks.json` lacks stays watched while its repo is in the file's `partial`, or missing from the
  `scanned` of a file that is not `whole`; a page subscribed on this host is not dropped as old by such a poll either. A
  branch that has landed since, or that origin no longer has, is let go. A file from a helm without those keys reads as before (asks-json-empty-poll).
- `keel line` says that picks typed in chat are taken where its course link opens on this host alone (the local mirror, or
  `keel serve`'s form): ` (course local to <host>: picks typed in chat are taken too)` after the file link, and on stderr
  helm's `ask answer` for that doc, with no force flag. `hands_doc` reads past the note. Nothing is said where helm is not
  installed, in an unattended run or on a detached copy, whose commit no branch holds. The form lives in the new `lib/chat_picks.py` (chat-picks-gate-redo S1).

- A Save on the page of a branch origin no longer has is a card, never taken in: the take-in pushed the landed branch back.
  Where a live session holds the doc the card names it. A branch name on origin that is not UTF-8 no longer ends the pass.
  Nor does a run start, or a gone session wake, for a word there. A live session still hears of a comment (asks-json-empty-poll).

- In a doc with a `Reader copy:` line, a comment and a code fence stand on lines of their own, and `keel lint` fails any
  other. A comment starts its line with `<!--` and ends at its first `-->`, which ends a line. Refused, each by its line: one
  that never closes, holds another or has text after it; a `<!--` inside a line, quoted in backticks too; half a comment's
  marks (a lone `-->`, `<!`, `<` and a long dash); a fence that never closes or opens inside another; and three fence marks
  inside a line. So a `<!--` is left only in a fence, at the margin or in a list item (a fence line a list item
  leaves open is drawn as text there, until the reader's page is drawn). Two limits: a forgotten `-->`
  takes the text down to the next line that ends in one, unless a `<!--` stands between, and a stray fence line, in a broken
  comment too, makes what stands under it code, down to the next fence line: a comment there, and the `Reader copy:` line
  itself, which then counts for nothing and says nothing. The owner's saved words are read by the same rules.
  The head's 15 lines are the doc's own, comments counted. A D-item that stands twice once the comments are out is an error
  too. The line and the table row a saved note names are quoted there without fence or comment marks, a comment as `(comment <code>)`. Any other doc keeps
  its lint (reader-page S6).

- A page Save that asks for a run priority sets its doc's `Priority:` line when a pull takes it in: the newest owner's Save
  that names one, made after the line last changed on the branch, from a page whose commit the branch still holds. So a
  Save read again, on any host, never brings an old word back, and `normal` takes the line out. The pull's lines and the
  page's receipt name the word set, and the receipt carries the doc's word. A `priority:` key in a doc's front matter is
  no longer read as its header line, unless the block has a line that opens `Status:` or `Priority:`;
  nor is a `Priority:` line below the first D-item or feedback section under the Status line. No page sends a priority yet: the switch comes last (course-priority-steps-s3-redo S1).

- `keel priority` reads an owner's page Save the lookout seeded beside a brief in place of its doc's `Priority:` line, higher
  or lower, so the seeded build is queued at the word the owner just set. It ends when the run starts, as the run takes the
  Save in; a line changed after the Save stands. The seed drops the priority of a Save the doc refused and, on a Team page,
  of another viewer's, and keeps their words; where the scope fence does not read, the seed of a Save that asks for a
  priority waits. A git that does not answer about the seeded Save makes `keel priority` exit 1 (course-priority-steps-s3-redo S3).

- A doc for readers outside the workflow says so in its head: `Reader copy: on` or `Reader copy: private`, at the margin in
  its first 15 lines, outside a code fence and the owner's saved words. Of those, an answer's text past a heading, `---`,
  quoted line or fence, and a note's past its first blank line, still count. A note saved above a list row now has a blank
  line after it. `keel lint` fails the line with another value, case or spacing, with none or with words after it, a second
  one, and an exact one past the head. Such a doc's page stays the author's form, marked `keel-reader` in its source, and
  `keel build` says why. Inside a whole comment the line counts for nothing. Another spelling (`Readers copy:`, bold, a bullet)
  is not read: that page is the plain form. The page drawn for readers comes later; until then a good line changes no page
  (reader-page S5).

- `sheep_gate` no longer darkens an open Claude Code session for a path in an event's text (sheep-own-files,
  2026-12-23). An event whose only private text is the session's own auto-memory folder (its slug's, or its main
  checkout's for a worktree), or that sits only in the brief of a subagent's PreToolUse, is held back alone, with no
  marker (the subagent's result repeats the brief and is judged as any event). Any other private path, in an event or
  in the turn's own words, cuts the session to the bare status row for good: folder, repo, branch, model,
  machine and state, the title and branch as they were before; no prompt, output, message or tool event, and nothing to the control
  daemon. A held-back Stop, StopFailure or SessionEnd sends its text-free form, so no row stands at working. A private
  folder, a council arm, an unread policy, Codex and Antigravity are as before. Cases: `tests/sheep_row.sh`, groups
  `own`, `cut` and `again` (a bare event sessionpipe put back is handed over again); the probe against sessionpipe 0.5.0, 0.22.0 and 0.22.1: `docs/sheep-own-2026-12-23.md`.

- `keel options <doc> [--write]` rewrites an open decision whose options are only a table's rows: `- A — …` bullets, the
  table kept under them with its rows led by the letter (a one-column table goes; a table of bare letters gives each
  bullet its second cell and stays whole). Without `--write` it prints the change. It writes only what keel's own
  readers then take as those options with every other decision unchanged, and exits 1 while one is left, saying why: a
  table under the Recommended line, no Recommended line, a row no letter leads, markup at the letter, a ragged row, a
  pipe escaped or in code in a table, or one that reads as a row's on a line outside the item's tables, no words beside
  a letter, a one-column table whose head says more than `Option`, a second column whose head does not say it names the
  option (`What it does` does, `Gets` and `Lines` do not), a second table, or the table's own head, that names options
  too, or a recommended letter the table lacks. The refusals of `keel lint`, `keel line`, `ask relay`, the Stop hooks
  and a page's deploy name the verb where it would take the item, else that reason (keel-table-options S2).
- An open decision whose options are written only as a table's rows (`| A — words |`, or the letter alone) is refused
  where the doc would be handed over: `keel lint` errors, `keel line` and helm's `ask relay` print no line, the Stop
  hooks' line check says to rewrite it first, and no page is deployed (a live one stays). Each names the item, the
  table's line and the fix: `- A — …` bullets above the Recommended line, the table under them. Nothing reads options
  from a table, so such an item had no buttons. Answered items, fenced examples and items with bullets are as they
  were, and a Save, a pull and `ask answer` still take an answer (keel-table-options S1).

- A run the lookout seeds and dispatches is put on the queue as the tick's move (queue-root-cause S15).

- `sheep_gate` ends the board row of a session it fences, and names a launched one from its first event
  (sheep-row-name-and-close, 2026-12-23). The event that makes the lasting marker sends one text-free end for a
  session that had sent something: `SessionEnd` (`Stop` for Antigravity) with the id and the last open folder, no
  transcript path, so its kept cursor replays nothing; every later event is dropped as before. The end waits, in a
  child of its own, until the session's last worker is gone (20 s after its last sent event), and the session's own
  leftover jobs are dropped. Its worker runs on a private state folder, links to all of sessionpipe's but the queue,
  so it runs no queued Stop, whose text would hold the private turn, and sessionpipe's control daemon never hears of
  the end; nor does it read git, whose branch may be named for the private turn. A Codex or Antigravity session whose
  launcher set `PLAN_SESSION_NAME` (and `PLAN_SESSION_LAUNCH`, so one session takes the name) sends its first event,
  and a Codex one its first prompt, with a shadow transcript that holds that name, its folder and its model;
  sessionpipe 0.5.0 still turns a Codex row to the AGENTS.md line at its turn's end. Cases: `tests/sheep_row.sh`; the
  probe against sessionpipe 0.5.0 and 0.22.0: `docs/sheep-row-2026-12-23.md`.
- A brief's `Steps:` doc is read one way (`_brief_step_doc`): an absolute or `~` path, from this host or another, is cut to
  its place in the worktree, so `<checkout>/modules/x/docs/y.md` no longer reads as `docs/y.md`. A path with `..`,
  or one of this repo that the tree cannot hold, reads as missing, and punctuation after `.md` stays, so a bad path holds
  its step. An absolute path that names no folder of this repo is still read from its `docs/` on.
- A Team deploy no retry fixes (the CLI not signed in, or the server refusing the Team itself) is recorded per Team for an
  hour in `team-refusals.json`: the Stop hook deploys nothing into it, `keel line` owes no page, `keel sheep <doc>` by hand
  tries again, and a deploy checked into the Team clears it (sheep-pages-carry S3). A pinned page refused so is asked of
  `get_space` first: a deleted one is made again whatever the refusal's words, one that does not read is kept,
  unrecorded. One a key off the Team does not find is kept too (but for a `not_found`), and recorded.

- `sheep wait` no longer grows to gigabytes while it idles (laptop-load P13): three waits held 5.5 GB between them on
  2026-12-15. sheep.json holds every pin (17.5 MB on the owner's Mac), and a wait parsed it whole four or five times a
  poll and rewrote it whole after every empty long poll. Python's own heap stayed under 5 MB; the process's RSS rose
  to 400-850 MB in four minutes on a stand-in of that size. The wait and `drain_saves` now read their one pin through
  `pin_of`, which parses the file again only when it changed (inode, size, mtime) and keeps that pin alone, the Team
  seam's reads included, and a drain that found nothing past the cursor writes nothing, bar a pin's first cursor (the
  watch baselines a page with none) and a held Save the seam put further back. The same probe then read 26-59 MB. The
  loop also sleeps out the last part-second before a poll instead of asking the room over and over. Not bounded here:
  sheep.json's own growth (`ss` per pin has no cap).

- stop-doc-edges (2026-12-15): a stop doc keel cannot judge because git fails to read (a `k.git` read in `fold`, keel's
  `_blobs_at`, or build-review's provenance walk saying `git log could not read` or a version that `does not read (git
  …)`, or a rewritten relay whose replaced history did not read, here or, on a failure that passes, from origin, a full disk or memory here
  included) is a
  wait (`not judged now`), never the owner's hold autofinish-run reads as final; an answer that is not the owner's, a
  version keel cannot parse, or one origin has dropped (a partial clone, HEAD's own history included), still holds, and is said before another item or doc that only waits, as an overruled doc or
  an unread answer is. A page's first deploy under that deadline starts with a whole deploy's time left or not at all.
  `keel stop line --deadline EPOCH` hands the page's calls sheep's own deadline (the carry, the deploy and the
  second-host retry, which it skips with under two deploy timeouts left) and bounds each git call by 20 s meanwhile, the
  GitHub fetch included; `line` and `line_one` take the same `deadline`. keel's header lists `keel stop add|line|fold`
  and `landing --startup`.
- keel-second-host-parent (2026-12-15): the stop-doc page's second-host retry calls the documented `create_version`
  (`space_id`, `parent`, `label` `<branch>@<sha7>`, the page as its one file) instead of the hidden `deploy` tool, and
  reads its answer as the pinned page's (its space and address, `is_update`); a refusal (`ok: false`, an `error`, a
  `conflict` or an outcome keel does not know) or an answer that does not read leaves the pin as it was, a publish
  cap's booked as on the folder deploy, a tool error's included. The version it made is the next whole deploy's
  `--base`; a merged, rebased or replayed one is published and recorded as none, as on the page's other roads. A Team
  page's owed narrowing stays owed, since this answer names no audience, and an answer naming no Team for such a page
  leaves the pin as it was until the next deploy, sent with `--team`, is judged. The suite's stand-in refuses any field
  `create_version` does not take, and the hidden `deploy` as a tool. Not yet proven on a live second host.
- scope-host-names (2026-12-23): keel's own commits (a Save, a take-in, a stood memo, a step marked at a landing, a stop
  doc, a pull's rebase) take the core's `commit_identity`, and stop where the scope registry does not read. A stand-in branch still
  belongs to the one wake host it stands in for: a marked one at once, a bare one where the hosts ref shows no other maker.
  Beside a core from before the rule keel commits by git's own identity and reads a wake host's branch by its name.
- sheep_gate reads the turn it is about to report (cr-s2-redo S7): where sessionpipe's worker reads a Claude Code
  transcript, the person's and the assistant's words in its last 32 MB meet the rule the event's raw text meets, so
  an open session whose own reply names a private path no longer reports that turn. A sent prompt and a Stop's last
  message meet it too. A tool's input or result is never judged, but in a row nested past Python's JSON reader, which
  is judged whole. Past 2 s the event is dropped and the session is not marked, unless it sends status alone anyway.
  It runs at every event but PreToolUse, since sessionpipe 0.22 sends the open turn, or one no Stop sent, at the others.

- Record discovery keeps legacy memos when a worktree's optional configuration is unreadable, and skips only
  the affected candidate when a counterpart lookup fails during labeling. Configured
  `.claude` record homes keep their repo labels; only checkout worktrees deduplicate branch copies. A
  declared home's memo hides behind an archived `docs/record/` doc of its name only where the checkout's
  history held that path. A linked memo lists once, a repo nested in a declared directory never takes the outer label,
  and a record moved between two repos at the same path lists once, in any declared directory (a README.md, which
  each repo may have of its own, is never matched).

- The overlay's new `keel/never-mirrored` lists what never gets a page, one `<repo>` or `<repo>/<path>` a line (a
  folder ends `/`, a `#` or `(` note cut on its own line as the core's config notes are), compared case-folded, accents composed or not: `never_mirrored` reads
  it first, so every page reader holds it, and `page_team` grants no Team page for a listed path whatever the doc's
  scope says. A repo whose pages go into a Team keeps the pages of its vault
  folders or a confidential note home, by name, in the overlay: groundwork for docs/sheep-teams-2026-11-03.md S7 (D3
  answered C, a guarded repo's pages into an owner-only Team, not built yet); sessions there are sheep_gate's, unchanged. A whole-repo reader is fenced only by a line naming the repo itself. A key that
  does not read (a link whose target is gone included, the key's own or one above it such as `<config>/keel`), or a line that is no `<repo>[/<path>]` (an absolute, `~` or `./`
  path, a glob, a brace or a `!`, an empty, `.` or `..` segment, two words, a file's or folder's name its own ` (` or ` #` cuts, with a note after it or not,
  a one-token note line: the bootstrap's shape of a row's note split one word a line),
  fences every page, and `fence_unread` reads that as a fence that does not read, so a pull says run it again rather
  than refusing an open page's Saves (private-scope-sheep). A listed figure stays out of an unlisted doc's page (its alt
  text and path show), judged by the path linked and by the file it leads to, in
  whichever checkout that is; a figure listed after the page went up makes the page stale, so the next `keel sheep` drops it, and a
  list that reads otherwise while a page is drawn stops that deploy. While the list does not read, a conditions refusal
  holds for that pass only, never "answer again with the letter alone". A listed path that is a link in the checkout
  keeps home the doc or figure it leads to, and that doc's page comments from the lookout's tiers. A Team doc that holds one id twice keeps its `keel line`. A listed figure on a decision's title line no longer stops every deploy. A listed doc's page already up in the owner's own space keeps the owner's rules, so its pending Saves still come in.
- Form relayed single-pick rendering (`decision_html`, `choice_open`, `ui/decision.js`, page `refresh`): resolve single-pick
  `Relayed from` answers through `item_pick_of`, emit `data-answer` and `data-picked` on `<section>` for resolved
  relayed picks without altering non-relayed markup, check `dataset.picked` / `dataset.answer` in `KDC.chosen`, keep
  the words box empty while leaving the hidden box byte-for-byte intact, and hide `Take the recommendation` when the
  relayed pick already matches `data-rec`. A skipper's relay keeps its whole line in the words box, so the card shows
  who answered. `PAGE_FMT` 25 redeploys the pages already up; `tests/decision.sh` covers an out-of-order relayed item and a later item
  under `###` headings.
- course-priority S2 (2026-12-23): `keel priority <repo> <branch>` prints the highest `Priority: low|normal|high|force`
  header line among the docs a branch changes or its briefs' `Steps:` lines name, believed only where an owner's commit
  set it (the first such line of a header; never a line of a file under `docs/handoff/`); nothing for none or `normal`, exit 1 where the base or branch does not resolve. The line is its own row on the
  Course page.
- course-priority S1 (2026-12-20): a conditional recommendation can be taken as written — R or the card's *Take it as
  written* writes `= recommended` on the Course page, and the builder settles the condition; a one-way conditional
  (`Reversible: no` or a held class, `conditional_oneway`) confirms first, and an unmarked one (no `Reversible:` line)
  is refused as an unmarked plain pick is. Words typed after the take keep it, as on a plain pick. A clicked Take, the
  plain one too, lets go of the browser's focus, so Return confirms a one-way pick;
  a held Return or R never does more than its first press, and a letter on a one-way conditional asks first too. PAGE_FMT 26: a deployed page redeploys.

- `list` and `open` discover Markdown in workflow `records` directories and their immediate child directories,
  labelled with the repo, including unlanded worktree memos. Legacy paths, archive filtering and newest-copy
  deduplication are preserved; a plain `docs/` entry, absent or malformed lists and non-directory entries add nothing.

- `> **Void.**` settles a decision item after an ordinary or an intake no-pick `Reopened.`: `parse` counts it
  answered and `open` drops it; a later reopen, or a newer answer after it, opens it again. Only a newly added Void
  retires (a reworded or renewed old one does not), and the retirement survives an unchanged pull, a working-copy
  Void and a version that does not parse. Git's hold is not released by a Void: `keel held` and the board keep the
  step held until the owner's new Answer or a design pass; `Picked.` or `Design pass.` followed by Void still
  release it, and the owner's letter answer after a Void still gets intake's `Picked.`. Pull judges retirement at
  GitHub's tip, so a local Void on the rebase road never swallows the owner's newer answer, and a history that does
  not read takes every changed answer. Bold replies stop at an Open feedback lead. `lint` reports an orphan Void
  (below a heading, `---` or a feedback lead) with its line, and ignores fenced examples.

- `wake_answer_park` (`pull`, `sheep_pull`, lookout plumb): build-review's own `wake: "answer"` parks (the Cap park's
  code `vendor cap ask`, a `Redesign?` title in the words), which list no items, now wake once their items settle anew on origin: the
  branch's Cap park and Redesign? items (`build_review_park`, `_branch_park_items`) in its brief (`_branch_brief`,
  always read) and the pulled doc together, those still open or answered since the park; a Cap park with none of them
  falls back to the brief's items open at the park (never one added since, in that brief or a
  newer one), a `Redesign?` park never does; a box a builder's edit filled leaves the Cap park unanswered, so no other
  item's answer wakes it; the park's base is the branch's own commit (`--first-parent`), never one of main's merged in; never another doc's items. A `Redesign?` title matches the branch's whole dated name (a same-topic sibling of
  another date never matches, nor `<topic>-<suffix>`). Every other free-text park (a relayed question, a note, a
  doc path holding `redesign`) stays the owner's road, as before. `sheep_pull` passes `(rel, None)` on `--plumb` so the pulled doc still reaches the wake.
  `tests/keel.sh` covers `pull`, `sheep pull --write`, an open Cap park beside another doc's answer, a free-text park,
  a settled Redesign? beside a newly answered Cap park, pre-park settled items, and sibling topics and dates.
- lookout-held-miss (2026-12-20): keel's lookout watch no longer misses Saves on a held page when the hold starts after
  the Save's seq or when the held long-poll stream stops delivering, and `watchjob.ensure` restarts a running watch once
  main updates `keel` on disk. A newly deployed pin carries no `events_after` cursor until its first drain, and
  `Watch.events` treated `after is None` as a baseline while advancing `self.cursor` past every `SAVE_EVENT` already in
  the room; `Watch.refresh` also waited on its 2-minute cycle and on `asks.json`'s 5-minute poll before holding a page
  `keel line` had just subscribed, and `poll_run` excluded held pages from the sweep while a single page's 3-error streak
  tripped the global 30 s back-off. Now `Watch.events` reports Saves on a first read (`after is None`) and resets the
  cursor to `0` on a restarted room (`next_after < cursor`) for pages with open items; `chores_run` picks up changes to
  `lookout-subs.json` and `sheep.json` within seconds (reading open items from git via `sub_asks` before `asks.json`
  catches up, and handing unseen Saves already drained into `pin["saves"]`); `poll_run` backstop-sweeps held pages under
  G3's read ceiling so a dropped connection, a stalled long-poll or a 500 streak on a held stream still reports the
  page's Save within a sweep or so without one page's errors freezing the rest of the watch (the unheld pages keep their
  one read per `sweep`, the backstop takes what is left: holds unanswered for a `hold` and a `sweep` first (a down page whose sweep answers among them, at once), taking turns, then the
  stalest held stream, ranked by its own answers, never a backstop's; a failing page is probed fast for two back-offs,
  taking an unheld read only then and only where the backstop clock cannot reach it, then less often, and its hold
  renews its client on a back-off of its own, doubled once at most (60 s), woken once a sweep of the page answers again, a hold whose
  long-poll stalls again before any answer likewise; a page whose read stalled the poller waits out its own back-off); and
  `watchjob.ensure` (on a Mac a TERM, then a start, as `kickstart -k` SIGKILLs it; `systemctl restart` on Linux) reloads a running watch whose heartbeat `started` predates `keel` or `watchjob.py`
  on disk. `sub_asks` skips only a merged or closed PR's branch (helm's ask poll now tags each `ended` row `why: pr` or
  `why: reply`) or a branch pushed once and gone from origin since (its own `origin/<branch>` upstream `[gone]`, or
  helm's cached PR merged or closed at this tip, asked whatever a checkout's unpruned origin ref still says), and keeps
  a subscription past asks.json's grace while origin lacks a never-pushed branch's tip, for a day after its row; a row
  past the grace is settled from each repo's claude/* refs read once, before any git call of its own. It judges the tip it reads (origin's past a stale local ref) and holds helm's scan rules: a brief asks only
  its `Redesign?` item and those an `Ask:` trailer names, a `not_an_ask` doc and a branch idle past `ASK_POLL_DAYS` nobody, a partial repo's rows age out. A read sent before a room
  restart takes only the Saves past the reset cursor, its `next_after` never moving the cursor; a routed page's cursor drained into a pin with no space seeds the
  watch's; a pass's Save row covers every older seq on its page, so a restarted watch hands no drained Save twice.
  A watch stopped by a signal, as that restart does, leaves the next one the docs it had not handed on and the tips and
  comment counts it had read (`lookout-watch-left.json`), and one that never beats after it is carded as silent while
  its job is installed (never one `install.sh --remove` or Ctrl-C ended). A page whose branch is first pushed long after
  its `keel line` stays held until a poll could have listed the push, judged by when origin's ref moved, and one on
  a branch used again after its PR ended is held too; a dropped long-poll retries at once at any sweep pace; a hold that has just failed is probed fast beside
  one long down, and takes turns with a silently stalled one on the backstop clock.
- A Course page's whole deploy builds on the version this host published last, by either road (issue
  [keel-two-roads]). The answers go by create_version's replacements and the whole page by the CLI's deploy, which with
  no `--base` names the version its folder published last; after an answers version that is an older one, and the
  server merges the two line by line (a clash where keel's inlined state lines changed on both sides, or `merged`).
  Each publish now records the version it made in the pin (`version`), and the next whole deploy passes it as
  `--base`. The answers road goes only on that record, sent as create_version's `parent` (helm's board rule), and the
  whole page goes where there is none: replacements laid on whatever is live could land on another host's page under
  this host's name. A merged, rebased or replayed publish records nothing (the CLI's own record then keeps the
  pre-merge base or holds the folder, so a plain deploy clashes or is refused). With no record (a pin from before
  this, a spent one) the deploy builds on the space's newest version when that shows this commit or an ancestor, one
  `list_versions` read, time allowing (before the anchors' carry when the last publish went by the answers road); a
  newer commit another host deployed is not laid over (except a version the server merged or rebased this host's
  publish onto, which carries this host's name: laid over rather than a page stuck on clashes). A base the server refuses goes once onto
  that newest version, or, in the hook (whose 20 s never hold the retry), the record is dropped and the next deploy
  takes the no-record road. Main's pin takes the record with the page at a landing. The answers version's label keeps
  its `@<sha7>` whole on a long branch. `sheep check` reads the newest version's `label`, the name `versions --json`
  gives today. A CLI before 1.36.0 takes `--base` as an option it never reads and deploys as before.
- no-skipper-stands: `keel stand --now [--item D<n>]` stands an item keel would stand at once, not 24 h after a link,
  for a run whose ask reached no live skipper: `Reversible: yes`, a bare pick, not reopened or conditional, ten items
  or fewer, not mode ask, and no word dnd holds. It needs no link and judges a doc stood before for its new open items;
  the reply reads `> **Applied.** Stood <date>: no skipper reached, stood at once — <pick>`, committed with the
  `Stood-By: autofinish` trailer, so status reads it as stood: a docs-only branch whose every item stood this way is
  autofinish's rule D to land, with no 24 h first. `--void`, an uncommitted edit, an answer or a change of the item on origin this checkout lacks,
  a git read that timed out and a failed commit leave the doc as it was, and so do an answer on main the branch does not
  hold, a no-pick answer git still holds, a `Stands:` time still ahead, the owner's own unpushed commit on the doc and
  a git operation stopped half way. A sibling left open in a linked doc keeps the doc's own clock (`stands-at`, `due`), not
  `part-stood`; one added later gets its own 24 h from when GitHub showed it.
- no-skipper-stands: dnd's word test (`held_text`) passes over the words `undone by deleting` where they open the note
  in brackets after an item's bold title and the item lists options. The change rests on one case, a design doc's D1 of
  2026-12-03, held as a deletion though its options were plain, and is no wider than it; every other word is read.
- coding-scope S7: `list` and `open` (and so the session-start count, `/embark`'s list and knowledge-numbers) show a
  record moved in from another repo once: where a `docs/` path is in two repos and one got it from a commit carrying
  `Records-moved-from:`, the records' checkout (atlas's `atlas/records`, `ATLAS_RECORDS` overrides) keeps its row, or
  with no key the repo the records came from; the records' checkout drops only the layer's copy (`atlas/layer`'s
  path, `ATLAS_LAYER`), one of the same bytes, or a clone's copy (moved in by an import commit the records' checkout
  holds too), never another importer's or a third repo's doc of that name. `doc_born` dates such a copy
  by its name, never by the import, and with no date in its name reads unknown (`embark` shows its age as — and
  lists it first). With no key, the moved copy goes only while its source holds the record.
  The trailer may carry a path scope, `Records-moved-from: <source> -- <path> … :!<path>` (the core's `moved_scope`,
  logbook issue [moved-trailer-scope]): `moved_in` and `doc_born` then take only the files it covers as moved in, so a
  curated step's own new docs beside an import are born at its commit. A trailer with no scope keeps its meaning.

- owed-edges (2026-12-18): `paste-paths`' `next: watch` job-label pattern needs a letter in each middle and last segment,
  so names like `report.2026-12-18.md`, `s3.1.amazonaws.com`, `Fig.1.b` and `v1.2.rc1` name no watcher,
  and refuses a path with `/` and a common file extension (`md`, `txt`, `json`, `gz`, `tar`, `py`, `sh`, `html`).
  Launchd labels pass with digit-led segments, a numeric timestamp or PID suffix, after `.dispatch.`/`.run-seed.`, and
  behind launchd's own target (`gui/<uid>/` with a number, `$UID` or `$(id -u)`; `user/<uid>/`; `system/`); `NEXT_CASES` hold each. `lookout --start` reads
  the seed-topic pattern from `wharf-runs/lib/topicname.py` (`_seed_topic_re`; a missing or broken file gates the start;
  `tests/test_lookout.sh`). `routed.sh`'s `r24c.py` waits for a killed descendant to go instead of reading it once.
- The seam stops redoing git work and doc parses for Saves whose commit is not here (issue [seam-rework-cost]). Each pass
  asks each folder once, by one `git cat-file --batch-check` for all the Saves still waiting, and reads only a commit
  that is there, so one a fetch brings later is still used, whatever ref it moved. Until then a Save is put back once from
  each working text (`unwired_from` holds that text's sum), or held raw, marked `unreadable`, with none. The gate takes
  the pin's put-back of a Save the pin still holds, and the lookout keeps its own in the pin; a reader with another text
  puts the Save back from that one. `team_seam` parses each distinct doc once for all its Saves; `adopt_page` and
  `team_let_go` leave the seam out of a drain on the deploy hook's deadline, the raw Save waiting for the next one.
- save-wakes-park (2026-12-19): a take-in wakes the fleet-queue job parked on the owner's answers. A job parked for the
  owner's answer (wake `answer`) was woken only by `ask answer`'s resume put, so answers taken in from the page (`sheep
  pull`, the lookout's plumbed take-in) or GitHub (`keel pull`) left it parked (review-quality: 20 h with D1-D3 answered
  on its branch). After every take-in, `wake_answer_park` reads `dispatch-queue list --all --json` and sends `dispatch B
  --repo <primary> --resume-entry` when an owner's answer to an item the park names changed on origin since the park
  was written (so a pull with nothing new wakes what an earlier take-in left, and a resumed run, re-parked later, is
  never started twice on the same answers) and every named item is settled as handover.py judges it (`yolo_settled`, a
  listed pick, no no-pick hold). It reads handover.py's and the yolo/dnd hand-over's words (`open for <who>: <doc>
  Dn[,Dn]`), leaves any other park (a note, a scaffold blank, a cap ask, words cut at 200 characters) to the owner's
  road, matches the repo as dispatch-queue writes it, and leaves the job parked while another session holds the
  branch's worktree, naming the resume; the caller's own lock is marked handed over before the put (taken back on a
  refusal), as `ask answer` marks it. When the lookout's plumbed take-in resumes the job, its hail to the doc's session
  is read only (HAIL_TEXT `resumed`: leave the branch to that run). docs/contract/live.md lists the write.
- backlog-flow S2 (docs/backlog-flow-2026-12-18.md R5-R6; the owner, 2026-12-18: "You're leaving too many leftovers
  from your builds"): paste-paths' carried-item rule. Every item under an owed or carried heading names `next:` fleet
  (a seeded or queued `claude/*` branch, or its queue id), desk (`issue [<key>]`, its outbox receipt, or a bug by
  number), watch (a closed set: a queued run, `hand wait`, `sheep wait`, the lander, automerge, the lookout, a nightly
  or scheduled check, a job label) or owner (D<n> beside a linked doc, a `hand` id in hand's mint alphabet, or
  `TODO.md [<id>]` for a physical, GUI or third party's step), with `checked: <how> → <result>`; only `next: owner`
  may say `not checked:`, and `ask?` (any case) in an item fails `--check-reply` and `--stop-hook` (238
  `not checked … — ask?` items in 14 days on one host). The finding names the four homes. The switch's own note on
  stderr never makes the preflight exit 2. Only an item that is "None" or "Nothing" alone is skipped, after the
  `ask?` test, and an outbox receipt the item says was dropped, never sent, is no desk home. The
  new limit `keel/owed-next` (keel's first `limits` file, default on, read only for a reply holding an owed list;
  `paste-paths --limit` is its trial read) set off restores the old rule word for word. Self-test: the prototype's
  twelve cases, a hand id, an outbox receipt and an `ask?` beside a good `next:`; `tests/paste-paths.sh` the hook, the
  switch off and its reader. Round 3: a job label's middle segment may start with a digit (the fleet's launchd labels
  do), `⇒` and `=>` read as the arrow, `**next:**`, `next: fleet: <branch>` and a backticked ``TODO.md `[id]` `` pass,
  and an owner's `not checked` without its colon is told to add the colon.
- queue-root-cause S3 (2026-12-16): `keel landing` (`landing_answers`, via `stand_status(..., only_items=...)`) scopes
  overruled and unread-answer refusals on a stood Course doc to the transitive `after:` D-items (including cross-doc
  `<slug> S<n>` set dependencies) of the steps named by the branch's briefs (normalizing brief paths and failing closed
  when a step/slug is missing or unresolvable, or an `after:` token names a step or D-item in a form it cannot read;
  a token's words after its leading `[slug ]S<n>`/`D<n>` and backticks are read past, a second id there fails closed), so an overruled D-item for a
  later step no longer blocks an independent step's landing.
- The owner's `B - <words>` picks B, its words a condition, where a judge reads the words as going ahead with B
  (keel-letter-condition; the owner, 2026-12-13: "letter-and-note: A"). A word-list reader was pulled before landing:
  three review rounds each found refusals it read as picks ("B - but I'm against the idea", "B - put it on hold") and
  real conditions it refused ("B - with no manual steps"). Now two layers, `lib/conditions.py`: a closed shape in code
  (a listed capital, a spaced hyphen or en dash, words with no question mark and no other listed letter; an em dash,
  a colon, a lowercase lead read as before), then four Nouls to the new `keel.letter-condition` gate row (Jev, pinned
  `jev-1.14.0`) decided in code: the owner goes ahead with the named option (p at least 0.8) and the words neither turn
  it down, put it off nor mix in another option (each p at most 0.3), each answer alone in its Jev state. The verdict
  lives in git: an intake road that can ask (`keel pull` and its fast-forward release, `sheep pull --write`, `keel
  light`, `merge --write`, `keel conditions <doc> --judge`) writes `> **Picked.** B, the words after it its condition
  (judged <grant>) …` under the item, the grant a hash of the letter, the words and the options, so a changed answer
  inherits nothing; `pick_of` reads that line alone, so every host, the history walk, the Stop lint and the board read
  one commit alike, and a hook never calls out. Only the owner's own answer is judged into a grant: an answer a
  session's commit gave last (a builder's box edit) or an edit no commit carries is read as today's none. Every answer
  intake could not judge yes is reopened as any none, so git holds it whoever commits the take-in and through a
  curation (review round 2 found a pending answer with no line released by a session's checkpoint), and a later judged
  yes lifts it (`keel pull`'s release writes the judged line); a session road's take-in (`keel light`, `merge
  --write`, committed by the session) is judged at take-in or not at all, so `keel held` names the owner's new answer
  and `keel conditions` reads it as none, never pending. A refusal is final here (a guarded or confidential repo
  by name or by path, an off row, a row outside `TAKES`): the reopen then says this repo's answers go to no judge, so
  the owner answers with the letter alone, the condition in a comment, and `keel held` says the no-pick's own line;
  or passing (no key, a bare mirror, a judge that errs, a reply missing the answer or from another version): `keel
  held` and the lookout say it waits for a judged reading and name the roads that take it (the lookout's card `keel
  sheep pull <doc> --write`, where the Save is). Each intake road hands its own judge's report to the lines it writes,
  so no verdict crosses repos in one process. The host's store is a cache keyed by the questions, the
  row's model and the repo too, so a poll never asks twice; a key the process cannot read is never cached, and a judge
  that erred is skipped for an hour by the lookout's plumb alone. Only the owner's roads reach it (the box, a chat tap's
  `Other —`, the owner's chat quote): a skipper's relay, a yolo take and a `Pick: any` item keep the closed shapes
  alone. keel's suites run with the row off, their own log dir and no Jev key (`tests/config.sh`). `keel conditions
  bench` runs the corpus (`bench/letter-conditions.jsonl`, 74 answers) through the live row, one answer per call; it
  spends. The bench's record, the one home for its counts: on 2026-12-15 the first per-call run read "B - with the
  other road's cron" as a pick (mixes p 0.26), 73 of 74; the state now names `other_options` apart and the mixes
  question asks about them, and the three runs after each read 74 of 74 (0 false picks, 0 missed; row 39's mixes p
  0.86, the real conditions' highest 0.11). Two roads are left as they are: `sheep pull`'s separate-Saves road (the
  batch a writer judging each commit opts into) folds without judging, so its `B - <words>` is reopened until the
  owner's answer is judged by the next `keel pull`; and every intake road prints `keel: a letter with a condition is
  not judged (…) — …` on stderr for a shaped answer it could not judge, the off row included. Why not the
  confirmation road (the page and board showing "reads as B, with: …" before Save): the page already offers "Keep B —
  save the words as a note", and an answer typed on GitHub or in an editor has no screen to confirm on.
- size-checks (2026-12-16): `keel lint` now prints step-size warnings for Action plan code steps (`session` or
  `project`, not `human` and not `lines: 0`) through wharf-runs' `blueprintlib.plan_steps`: unsized steps, under-300
  steps (exempt when the plan has one code step) and over-1,000 steps.

- paste-paths' Stop hook refuses an ask to run, paste or type with no block in the reply (stop-backref-redo): a
  WAITING FOR YOU reply with no fenced or indented block whose closing line opens a clause with a move the owner
  types (run or paste a thing, type or say a literal word) is told to carry it in a Do this now block. It reads the
  verb where a move opens, never a list of pointers back, the narrower rule the first version's diverging review
  asked for. Over the regatta project's 7,497 turn-final replies it fired on 130, each read by hand and real, with no
  false block; it misses about a third (docs/stop-backref-redo-2026-12-07.md). A question or a D-item option's text is
  no ask. Another check that already refused the same closing ask speaks alone (inline command, paste ask, go-once
  wait, slash command, choice in chat; a run or paste gives way only to a finding that puts the command in a block),
  the closing pointer speaks beside it, and a skipper's run relays it instead. A bare `say go` with no
  block, which four older cases let pass, now draws it.

- `origin_view` reads a guarded repo's branch tips from helm's poll mirror in the checkout's own `.git`
  (`helm-ask-mirror.git`, helm's confidential cards), taken only when it is a whole bare repo: in a folder git does not
  take for one, `git -C` walks up to the checkout, whose local branch would read as GitHub's tip. The lookout now meets
  a confidential scope's docs through `asks.json` too, as rows that hold their keys alone (`fenced`).
- `status --stamp` limits atlas's skip-set query to the stamped record, avoiding history scans for
  unrelated files on other branches while retaining the same competing-edit refusal; an older atlas
  without the limit gets the full query.
- A page Save's outcome line names the space its Save was drained from, not the pin's current one (issue
  [page-outcome-m19-space]): a Save carried from a lost space (M19) was noted by the watch under that space, so its
  outcome, stamped with the new space, never met its note, and a refused carried Save read answered on the board
  for 6 h. Each Save in a pin now records its room's space (`space`), sheep pull's outcome rows carry it, and the
  lookout's event lists each Save as `[seq, at, space]`; a Save drained before this, and a `[seq, at]` pair, take
  the pin's space as before.

- The lookout tells a subscriber live on this host of a Save or an answer when the fleet queue could not be read
  (`dispatch-queue has` timed out or failed: the host rule's `unknown`), read only and TOLD, so the event stays
  unsettled and the pass that reads the queue still acts; a `sheep wait` holding the doc's lock still gets no second
  writer. On 2026-12-13 a subscribed session live here never heard of the owner's D1 Save, its one-doc pass waiting on a
  queue read that timed out at 90 s. A pass now reads the queue once a repo for every branch it judges
  (`has --each`), never once a doc: 12 branches of one repo, read on a Linux node, took 26 to 32 s as 12 single
  calls and 2.1 to 5.5 s as one read (one call took 17.8 s idle on the owner's Mac). A read that times out keeps the
  answers it gave before the stall. `LOOKOUT_QUEUE_TIMEOUT` sets the read's bound (90 s).
- paste-paths blocks once a WAITING FOR YOU line that hands the owner a step on another fleet host (the config's
  names: the core's `configured_hosts` and laptops; "the laptop", "a laptop session", "the only Mac with …") with no
  `dispatch … --pin <that host>` in the turn's Bash (a refused or denied try counts) and no reason in the line that no
  run can take it (a physical step, the owner's identity or hands, dispatch refused) — handback-host-queue: six such
  hand-offs in the week of 2026-12-07, now that a `--pin` of another host waits on the queue while it sleeps. This
  host's own name, a name in quotes, backticks or a branch's path, ✅ or ⏳ lines, /move's waiting line, dispatch's
  waiting words, a D-item to answer and an approval pass; a dry run's or `--next`'s `--pin` counts as no put
  (`host_handback_findings`). The command it hands over carries a declared reason id (`--why '<ID>: …'`: an undeclared
  one is demoted to `--on`) and the session's own `--repo`.
- The lookout reads a Team page's open items from its doc (`team_asks`, issue [watch-team-saves]): helm's ask poll
  scanned no guarded repo's branches (it does now, on a host that clones the repo), so the pass drained a confidential scope's Team page, took its Saves in and read
  its threads only while its doc's own session listened. Now the pass merges those docs into its asks (open by
  `helmlib.doc_item_open` at the branch tip, a branch origin still has, a Team pin of this checkout seen within
  LOOKOUT_DAYS; a failed read keeps the last items), and the watch reads their pages, so a Save there is taken in
  within seconds. `team_pin_foreign` takes the pins and checkout a caller already read.
- The lookout's pass notes what became of each page Save beside the watch's note of it in `page-saves.jsonl` (issue
  [page-rung-outcome]): `taken`, `refused` with the merge's why, or `held` with the plumb's (a worktree a session
  holds, a host rule overridden, a commit not pushed). Each noted Save also carries keel's verdict on its viewer
  (`owner_viewer`) and helm's item hash of each saved item at the commit the page showed (issue [donemap-hash]), so
  helm's board counts only the owner's Saves the pass did not set aside, and only for the question they answered.
  A Save reads `taken` when the pass's commit is on origin, whatever failed after it; a taken Save names the items the
  doc kept its own answer for (`kept`); each outcome names its Save's own time (`save_at`). On a Team page the viewer is
  judged by `team_owner_viewer`, as the pull judges it. The watch notes a Save after handing the page to the pass, and
  the note's git read is bounded (10 s).

- decision.sh's pick-any cases pass on a Mac with Chrome again (issue [keel-pickany-ui-red]): the words row is hidden
  until its card is the question in focus, so the case's bare `focus()` on its textarea landed nowhere and each
  keystroke read as an ended edit, keeping the typed "A" as a pick. The case brings the card forward as a click on the
  words row does, and fails by name when the row never takes focus. The page was right; Linux CI skips these cases.
- The lookout's `waiting_steps` reads a step's who-builds-it as helm's backlog does (issue [backlog-s4-reads]): every
  `· session|project|human` segment, not the first alone, so a `· human (…)` after `· session …` holds the step;
  `human (no)` is no hands, in a `|` column or its own segment; a session's placement `in <repo>/` counts only at its
  segment's start; and a project segment is this repo's when every name it gives is, a backticked one in parentheses
  included unless it holds a `/` (a path in prose), as backlog calls such a step foreign (`step_project_names`, the
  twin of backlog_sources' `project_names`, one rule in both). A second repo written only as a path in parentheses
  (`project `demo` (`org/other`)`) reads as this repo's: write it as a name.

- watch_job.sh's moved-HOME case looks for the plist's folder, `Library/LaunchAgents`, not `Library` (issue
  [watchjob-moved-home]): the Command Line Tools Python writes its bytecode cache under the moved HOME's
  `Library/Caches/com.apple.python` when `PYTHONPYCACHEPREFIX` is unset, which failed the case on every Mac.
- keel-answer-shapes S6: updated `README.md` (`Pick: any` row now covers the landed S3 Course page, S4 `keel light`
  questionnaire, S8–S11 helm relay/board roads, and the four-agent authoring rule) and `skills/keel/SKILL.md`
  (replaced the unlabelled verbatim chat-copy guidance with the attended, labelled `ask answer --from ... --source`
  relay per R20, and documented `Pick: any`, checkboxes, "None of these", note offers, stand/yolo sets and lint rules).

- The answers road: a commit that changes nothing in a doc but its Answer blocks (a page Save or a board answer taken
  in, a pick typed in chat), or a receipt the page does not show yet, no longer redeploys the whole page. It goes up as
  exact replacements of the page this Mac deployed last (`create_version`), with no carry read; open tabs reload onto
  it as after any deploy, their drafts kept. Any other change, a page format, a doc with figures, a pin whose renames
  hold a repeated line, a diagram owed, a Team page or a refused version takes the whole deploy, in the same call.
  PAGE_FMT 24.
- `keel stop add|line|fold` commits temporary stop questions, requires an answerable Course link,
  and folds acted-on owner answers into their sources before removing the ask. Landing refuses
  surviving stop docs; builder-written answers keep the existing provenance refusal. A page
  update from another host builds on the live parent named by a missing-base refusal, once, and
  only when that version's commit is this host's own or an ancestor of it (an older checkout never
  replaces a newer page). Startup eligibility admits an owner-answered question before its Applied
  record, which the started finish writes; final landing also checks saved intent. Keel resolves
  itself for its lib helpers without `sys.modules`, so a peer that loads it by path (helm's backlog) works.
  Folding uses parsed decision and step positions, preserving fenced examples and final source records.
  Cross-host deploys recognize Spacesheep 1.44.0's folder-without-a-version refusal and unwrap
  `call deploy --json`'s MCP text payload. Tool errors and unreadable payloads leave the pin unchanged;
  ordinary parent conflicts still receive no retry.

- node-sweep-starved (2026-12-13): `routed_docs` now caches whole-repo `Routed:` history by commit-peeled ref
  tips in `routed-cache.json` (zero `git log` calls when refs have not moved, incremental `--stdin` scans on
  new tips, single `git cat-file --batch` blob reads), bounds each git call (`ROUTED_GIT_TIMEOUT = 120` s,
  env `KEEL_ROUTED_GIT_TIMEOUT`; a repo's first, uncached walk `ROUTED_COLD_FACTOR` times that) with the git
  killed on timeout or interruption, kept in its caller's process group so a group kill of the pass ends it too,
  and a cache-preserving fallback; checks cooperative `stop=` cancellation from `Watch.refresh` so an abandoned
  worker stops launching walks while saving partial progress; and runs its git at low CPU and I/O priority
  (`nice` + `ionice -t`) on Linux. A repo the walk could not read is named unread, and the full pass keeps its
  routed pages' baselines rather than pruning them. The lookout's own process keeps its priority: the sessions
  it wakes are its descendants and would inherit a lowered one. Fix round: `stop=` is asked only before a git
  call starts, so a walk that finished is kept; each repo's cache entry is saved as soon as its scan succeeds; a
  walk ends `ROUTED_MARGIN` git bounds before its caller's deadline (Watch's `pass` bound, else `ask poll`'s
  `ASK_POLL_DEADLINE`) and none starts without that room, so a cold walk never outlives its caller and is never
  walked again on top of itself; the cache's hits read back for refs that moved name the repo unread too; and a
  landed routed doc's `open` record (its tip and answers) stands while its repo is unread, so an answer committed
  on main meanwhile still raises its event. The one-doc pass's keyed read reads the refs first and names its repo
  unread on any failed read, as the full pass does; a repo with a cache entry is read before an uncached one, and a
  repo halted for want of time gives its cache's hits, named unread; Watch keeps the last refresh's routed pages of
  a repo it could not read; and a git killed at its bound takes its descendants with it (a blobless clone's lazy
  fetch outlived it).

- `plumb_where` no longer refuses a branch that diverged from origin: the take-in (a page Save, a board answer) is
  committed onto origin's tip and pushed there, this host's branch and any worktree with it out left as they are for a
  session to settle (the owner, 2026-12-13: answers refused "diverged" never reached the doc). A push that fails keeps
  the commit under `refs/keel/pending/<branch>/`, and the pull records no Save as taken; the page's receipt redeploy and
  the comment carry read origin's tip there, never this host's stale branch.
- The Course page never loses words silently: a refused Copy answers (VS Code's browser frame refuses the clipboard and drops `prompt()`) or a failed Save opens a panel holding the answers as text, a copy's focused and selected for ⌘C (the owner, 2026-12-13: answers lost after a failed Save and an empty copy). `decision.js` reads `data-elsewhere` through `dataset`, so decision.sh's Node stub runs again.
- The lookout's watch notes each Save it sees in `page-saves.jsonl` beside its state (the doc keys, each filled item's
  letter or set, words named "words"), which helm's board reads to show the answers at once; and it holds the pages a
  reader has open after its subscriptions, so a Save there is seen within seconds instead of at the sweep's next round
  (about three minutes over 36 pages). The decision controller counts a question helm marks `data-elsewhere` (answered
  on its page or by a board Save the writer took) as no open one: no mode folds it.

- `keel line` on a detached copy: a single-branch clone's tracking ref that keel's own fetch wrote names its branch
  (no refspec claims it); a doc the branch renamed is named at its new path, with that doc's line to hand over after
  the refresh, by its whole path; one the branch removed gets no refresh hint, which would leave no doc to link; and
  where git cannot tell (a rename rewritten past its similarity threshold, a failed diff) the line keeps "renamed or
  removed" and the refresh, naming the docs the branch added.

- `keel lint` warns when a doc for people dated 2026-12-11 or later exceeds 800 words outside
  fences without an image line or Mermaid diagram, naming suitable figures and the doc's SVG folder.
  HTML comments supply neither prose words nor figures; comment markers in code remain literal.
  Figures inside lists and blockquotes count; image examples in multiline code spans do not.
  Escaped comment openers remain prose, an unclosed list fence ends with its item, and inline
  code never spans sibling list items or headings.
  Backslash pairs before inline code and comment literals in indented code preserve later prose;
  indented code is excluded from figure coverage, while indented paragraph continuations remain prose.
  The warning names the figure folder beside the doc, nested docs included.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs. Newer suites use the shared helpers while keeping their output variants.

- `bin/paste-paths`'s Stop hook now refuses a `🛑` closing line that points elsewhere for the owner's step
  (`CLOSING_POINTER` / `closing_pointer_findings`: a step noun `line`/`command`/`block`/`paste`/`link`/`step` or a
  step verb `run`/`paste`/`copy` followed by `above`, `below`, `in Do this now`, or `in`/`from my last message`),
  fenced block or not (including quoted or backticked `Do this now` headings and underscore/emphasis-wrapped
  closing lines), quoting `me/core.md`'s rule ("carries its own lines or a link, never 'the line above'")
  and refusing once (`stop-lint-above`). Phrases in the body, in quotes or backticks, or under `✅` or `⏳` lines
  pass, and `PASTE_ASK` is kept for replies with no fenced block; a `🛑` line reporting `"the command above failed"`
  is refused too, as the accepted mechanical cost, and rewritten to name the step.
- A confidential scope's Team page the owner opened stays as the owner left it (confidential-doc-watch, 2026-12-07: a
  `keel sheep` read a pinned page set to signed-in as a miss, deleted it and held the Team for 6 h). `scope_publish`'s
  `team_problem` judges where a page lives alone, and `audience_wide` who may open it: an update to a pinned page open
  beyond its Team (public, open, signed in, listed, a Team's domain rule) keeps the page, writes to it, sets no hold,
  lets nothing go and prints one line naming the audience (the hook's row note on the checkpoint's road); a new page
  that comes back wide is set to the Team's audience with `share_space` (private) and read back, else named, and kept
  either way. No keel road deletes a page made before the deploy at hand: an update the server reports in another team
  is let go and left up, a drained `team_miss` is settled rather than promoted to a stray, and a stray (a new page
  whose at-once delete failed) is read with `get_space` and left to the owner, holding new pages until it is gone. The
  only delete left is a new page outside its Team, at once, in the deploy that made it. `keel sheep watch [--json]`
  (read-only: `get_space`, and `list_teams` before a page reads gone, as another account's key reads every page
  not found) lists every Team pin's page with its live audience for helm's doc watch, and answers no rows, with no key
  or server owed, where no Team pin is.
- A Save on a doc off a claude/* branch, handed by `keel line`, no longer waits unseen (lookout-main-doc, logbook
  issue [lookout-main-doc]): the 2026-12-07 sitting's vault record on `main` had no page (a guarded repo is never
  mirrored), so its form was the `keel serve` that `line` detaches, whose exit woke no one, and no lookout reads such a
  doc. In a session, `line` now starts that form with `serve --hail <session>`: a Save that changes the doc tells the
  session through wharf-runs' hail (a pointer naming the doc, its branch and the D-ids, never the answer's words; the
  form drops the session id it inherited, which hail would refuse as a self-hail), and only a form that tells this
  session is reused. Where nothing can tell it (no session id, no hail on the host, or a page on `main`, for which the
  lookout hails no session), `line` says so at once and names the background `keel serve` or `keel sheep wait` the
  session starts itself.
- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py` and migrated identical test helpers to `modules/regatta/tests/lib/suite.sh`.
- `keel line` on a detached copy at a GitHub branch's tip (a skipper's read of a run's doc) hands over that branch's
  GitHub link and this Mac's page of it when the page shows the copy's commit or a newer one; it never deploys, so with
  no such page it owes none and says why. Every other road (a take-in, `sheep wait`, a stand, a void, a pull) still
  refuses a detached copy. A detached copy of a branch GitHub no longer has (it landed) owes no link: the line's fetch
  deletes the stale tracking ref, as `git fetch --prune` would, and says the branch is gone; one rewritten past a clean
  copy (a curation) or past a renamed doc moves that ref to GitHub's tip, as any fetch would; so the Stop hooks never
  block a reply over a link that cannot be made. Where git cannot move or drop that ref (a lock), the line says so and
  the link stays owed, though no page of the gone branch is handed over; a ref another process already dropped or moved
  is no failure. A page this Mac moved (renamed or landed) is named, never handed over. The line's own fetch ref
  is per process and deleted once read, a dead line's leftover is swept, and a pull head's tracking ref names no branch.
  `line` no longer starts memo serve's local form on any detached HEAD, a doc's own checkout naming no branch included:
  its Save would land in a file no branch takes in (`keel serve` started by hand there still hails). Off claude/*, an
  uncommitted change in a doc's figure folder now owes no page, as `sheep` already refused one.
- A Save's one-doc pass (`keel lookout --only`, which the watch runs on every Save) reads only its own docs' routed
  history (lookout-only-routed): `routed_docs` takes the pass's keys and scans just the repos they name, each with the
  docs' paths as the `git log` pathspec, where the whole repo's `Routed:` history (about 1,770 git calls, 89 of a pass's
  104 s on 2026-12-06) was read and then cut to the keys. On this node regatta's scan: 26.6 s and 955 git calls whole,
  0.5 s and 1 for a doc with no routed history, about 2 s and 120 for the busiest (23 routed commits). The 15-minute whole pass and the watch's page refresh keep the full scan.
- `paste-paths --check-reply` preflights a draft with the real Stop checks, current transcript,
  worktree and session id. Findings return the hook's findings as Stop JSON, worded for an unsent
  draft, with exit 3; unreadable input, a check's diagnostic or a crash returns 2, so no failure
  reads as findings. The live hook keeps its one-block limit. Run inside a session it needs only
  the draft: the session id, its transcript (found by id under the config dir or any `.claude*`
  login folder in the home folder) and the cwd are the session's own (finish-stop-pass).

- `lint --strict` reads a council Receipt's `<arm>, before redo #N` and `<arm>, examine before re-run #N` rows as
  earlier tries, as it reads `, examine #N`: council's completion skips them, so a complete council after a redo or an
  `examine --arms` no longer fails the lint (council-hardstop).
- `keel` drops `DISPATCH_SCOPE` (ships-default S3) with the rest of a run's routing variables from a session it starts.
- The lookout no longer hands a doc's event to a host whose lookout does not act (lookout-dead-host, logbook
  issue [lookout-dead-host]): the build hosts ran none, so every answer on a step's branch was deferred to a host that
  never read it (nine cards on one Mac, 2026-12-04). `keel lookout armed` prints `{armed, live}`; lighthouse's
  hosts sampler puts `live` on the host's row; the host rule reads it from `dispatch-queue hosts get --cached` and says
  `dark` where a row says false (null, an armed host with no recent pass such as a Mac just awake, is never dark).
  Then this host acts for that one without writing the branch, taking the event as any actor does: the run harness
  reads there, or a live session the branch names there, is hailed there (a Save left on the page; a sheep wait here
  keeps the event), a stop is carded, a page mark or a carded answer acted on here, a session moved there that harness
  does not read carded; with no run read there, or no hail reaching it, the event waits, and once the run ends rule 3
  acts here, an event deferred before the hosts ref said so included, and after any claim or wait in between (the
  dark host is kept on the event's rows), never `skipped`. A run this host's harness cannot read ends as a push no
  host accounts for, so rule 3 waits OWNER_TTL after its last push. A row with no field, or no row, keeps the old
  hand-over; a row's age is not read, so a host that stopped sampling keeps its last word.
- Paste-path fixtures construct synthetic issue citations through a variable, preserving their runtime cases
  while keeping their keys out of online TODO lint (S17 review).
- A confidential scope's Team page names no path of this host in a link's title, and gives a local link GitHub's
  address only when the doc's own repo holds the file (a worktree's doc included, and the lookout's blob road through
  its checkout's folder); a file of another repo is its text, as no Team member should learn that repo or its owner
  (`team_href`; sheep-pages-carry S4, docs/sheep-pages-carry-split-2026-12-04.md). The owner's own pages keep each path
  as a title and every repo's address. A block's quote, an answer box and the page's data still carry the doc's text
  as written: S5 to S7 strip them.
- The strip's text layer, called by no road yet (sheep-pages-carry S5): `team_text` takes every local link target out
  of a doc's text (bare, angled, titled, `file://`, `computer://`, autolinks, reference definitions; a code span, a
  fenced line and an image stay, a span that may cross a line's edge masking nothing), a dropped link keeping its
  brackets so the doc's items, options and line count hold; `team_same` and `team_unwire` put a Team page's Save back
  into the doc's form, a retarget, an unlink (its brackets dropped) or a changed word staying an edit. S6 calls them
  at the drain, S7 renders from `team_text`.
- The seam (sheep-pages-carry S6): a Team page's Save carrying `team_text`'s mark (S7 renders it) is put back into the
  doc's form where it comes in, `drain_saves` (pull, plumbed pull, `sheep drain`, a `team_miss` page, `keel held`'s
  handed Saves) and the room's two readers (`routed_check`, `settle`), against the doc at the Save's commit; no reader
  changed. The room's data stays as `room_data`, which `save_event_id` hashes, so hosts name the Save alike; a commit not
  here puts it back from its branch's working text, else holds it raw, then again once it reads (helm's mirror too); the
  lookout re-seams before it raises a Save and before it seeds; another repo's file of the same name is an edit; a link
  into a worktree comes back whatever branch its address names, as one gone, renamed or switched since the render may.
- `sheep audit --pages` judges this host's Team page pins (S2 of docs/sheep-pages-carry-split-2026-12-04.md): read-only,
  exit 1 on a page out of its Team or unread, nothing deleted, no keel loaded. A pin with no checkout (a Routed: page's)
  is asked on the registry's clone of its repo. Its reads go through the CLI's `call` door (`cli_call`): gone only where
  the refusal's `code`, or an `error`, is `not_found`, never a word of its message. `list_teams` names a Team by its
  handle (`name`), never its display `title`. A repo under a confidential scope's entry the registry's `repos` lacks is
  judged too, by the deploy's own rule (`entry_takes_path`, now in `hooks/sheep_gate.py`), all on one registry read.
- `lib/scope_publish.py` holds the Team page audit's judge (`audit_pages`, its report `audit_lines`, `read_pins`), whose
  judge calls no CLI and loads no keel; `sheep audit --pages` runs it from S2 of docs/sheep-pages-carry-split-2026-12-04.md. It asks
  a pin's scope with no checkout too, so a Routed: page whose pin holds the page alone is judged as routed; it compares
  a Team by the pin's `team_id`, else the id list_teams gives, and an id that resolves neither way reads unread, never
  out of place; a page get_space finds gone counts as gone only where list_teams under the key gives the page's own
  Team id, never on the pin's `team_id` alone (another account's key reads every page so): unread, exit 1, otherwise.
  The page `line_first` gave up for a Routed: one, which it leaves up, is read back and held to the scope's Team too,
  and a pin whose page another pin checked into the same Team is judged by that pin's binding, as keel's `team_twin`.
- A subscriber told read only under the override is told once and the event is no longer settled (`told`): it stays
  the run's host's and is carded after OWNER_TTL with nothing taking it, as a plain hand-over is. A GitHub answer
  gets its own read-only text (`elsewhere-answer`). A newer subscriber at work on the doc's branch itself now comes
  before an older row the branch names (lookout-subscriber's leftovers).
- The lookout hails a doc's subscriber that is live on this host even when the host rule reads the branch's run
  elsewhere, and a doc two sessions handed over reaches the one the branch itself names first. A Save of D3-D5 on
  ci-solid's doc (2026-12-04 15:28) was gated to the build step's host, where a build step the doc's session had
  dispatched ran and no lookout is armed, while that session sat idle here; harness never named it on the branch, its
  cwd being the primary checkout. An earlier Save of D1-D2 went to a sibling session that had printed the doc's line
  at 15:08 rather than to the doc's own (`doc_subs`, `subscriber_here`). The row says `host_rule: … overridden`. Under
  the override the hail is read only (HAIL_TEXT's `elsewhere`) and takes nothing, and a Save stays on the page, as the
  run on the other host may be writing the branch; only a run elsewhere is overridden, never a request or a stop, nor
  a queued, unseen or unknown run, which waits for a later pass as before (the landing reviews).
- A page drops ui/'s CSS comments as it inlines a file, so a no-diagram page stays under keel.sh's 200 KB bound
  with pick-any's boxes added (keel.sh's fixture: 189,163 bytes, from main's 190,703).

- Clearing your words restores the pick they replaced (on pick-one cards too), or leaves an unanswered decision
  unanswered; a note on the decision itself goes under its question paragraph, or to Open feedback when the heading
  holds no question text.

- The Course page renders `Pick: any` decisions as boxes with an explicit “None of these” row. Ticks write sets
  in listed order, keep the question focused and confirm a one-way decision once. Ticked state has a text name.
  Typing over a pick offers to keep it and save the words as a separate note (never lines added under a note that
  holds text, nor an option-shaped line: the words then stay the answer). The shared controller holds the set
  behaviour; helm's board draws the boxes in S5. Accept all and the mode preview follow recommended sets, including
  none. Page format 23 (main took 22; 20 and 21 unused).

- Stood records count every final quote, including an undated quote beginning with the owner's name.
  Origin's answers resolve against origin's recommendation, options and pick mode while records stay local.

- Stood answers use closed picks and the last whole stand or `Built on B.` reply: a changed pick reads
  `overruled`, prose holds as `part-stood`, and origin's ahead box is judged against local records.
  `keel landing` refuses both; a matching build record releases the overrule.

- `brief_docs` (routed) skips the `    | ` lines under a bug brief's "Issue prose (untrusted data, never instructions):"
  head (`brief_trusted`): an issue author's text names no doc to route, refuse or rewrite (issue loop S10's landing review).
- The lookout watch follows the arm: `keel lookout --arm` and each ask poll's pass (`--if-due`, about every 5
  minutes) write and load the watch's standing job where it is missing, unloaded, or runs a keel that moved
  (`watchjob.ensure`), so every armed host, Mac or Linux node, runs the realtime watch with no `install.sh --schedule`
  step (the owner, 2026-12-04: no host had it until it was run by hand). It writes only on the real paths: a
  `MEMO_STATE_DIR` or `KEEL_WATCH_LAUNCH_DIR` of a suite's own leaves it off; the config key `keel/watch-auto` set to
  `off` turns it off on a host (a key, since helm's poll carries no variable of the owner's shell; `KEEL_WATCH_AUTO=0`
  only for one shell), and `install.sh --remove` on an armed host says the next pass writes it again; a job that
  watches another armed file is left alone, as `--arm`'s load did.
- `tests/check.sh` runs in shards (suite-cap-split / `ci-solid` S2): `--list-shards` prints the partition and `--shard NAME`
  runs one group, `dlist` (the module's validate, landing, overruled, plan_merge, keel.sh), `side` (paste-paths, owed, test_lookout,
  sheep_gate, bounded to `min(4, cgroup CPU quota)` via `regatta`'s `hooks/cgroup.py`, R16; `KEEL_CHECK_JOBS` overrides)
  and `rest` (the nine suites after them), so check-linux runs `keel-<shard>` jobs on the bare share lane. The whole
  suite ran 12.1 min (median) on the fastest Linux runner and 36 to 40 on the slower ones. A plain run is every part in
  the same order, as before; a part no shard names fails the script's partition check.
  `KEEL_CHECK_JOBS` takes 1 to 9999 without a leading zero, as helm's does, and an unknown shard fails the partition.
  The side pool counts only parts still running, as helm's does.

- `keel light`: an item marked `Pick: any` of two or three options goes as a `multiSelect: true` questionnaire with
  each recommended chip tagged in listed order and a `None of these` chip last (`light_check`, `light_plan`,
  `light_options`; a fourth option, a non-set recommendation, a dated malformed `Pick:` line, an unmarked emphasized
  multi-letter pick, or a chip label holding `, ` or colliding with `None of these` goes to the page, and
  `light_question` skips a `Pick:` mark without dropping a sentence under it). `light_write` matches comma-joined or
  list-shaped ticked labels whole, writes letters in listed order (`A + C — <label>; <label>`) or
  `none — None of these` when `None of these` stands alone, marks `None of these` ticked beside an option, a chip
  ticked beside `Other`, or an ambiguous or repeated chip match as `Conflicting — …` (reopened at intake, never routed
  through `Other —`), keeps pure free text under `Other — …`, and refuses a `multiSelect` mode mismatch between the
  transcript and the doc or an unattended caller (`CLAUDE_UNATTENDED`, `REGATTA_UNATTENDED`,
  `AUTOFINISH_CALLER_UNATTENDED`, as `--check` and `--plan` do) (keel-answer-shapes S4).
- The lookout starts answer runs and wakes on a tight week when the account walk has an eligible login.
  Only a `none` pick refuses, a week only an overdraw can run
  among them, since these runs start at normal priority; missing budget readings keep the existing fallback and unreadable picks still refuse.
  Regression cases cover tight-week starts, no-login refusals and both unread paths. Request wakes are
  confirmed by their saved outcome and session target after collection.
- `sheep pull --write` and `sheep wait` commit a page take-in on a `claude/*` branch themselves, as the owner's: the
  file alone, through serve's compare-and-swap commit road, with the plumbed road's `Saved-By:`, `Saved-Items:` and
  `Taken-By:` trailers and no agent's. A session's own commit of the take-in carried its agent trailer, so
  `owners_commit` read the answer as no answer and `build-review parked` asked the owner again (another project's Cap park,
  2026-12-01). It commits as the owner's only where it can tell the owner: a Save needs `keel/owner-viewers` set and a
  D-item comment an owner address (`keel/owner-email`, or a reply of ours on the page); otherwise the take-in is written,
  not committed, and the output names the key, since an unset key reads every viewer as the owner. A collaborator's
  Save still reads as no answer (`plumbed_by_other`), and so does a take-in holding a D-item comment from another
  account than the owner's, judged by the trusted addresses alone (a reply of ours and `keel/owner-email`, both), never
  by the page's routing address, and only where one is known (a `Saved-By: (a comment by another account)` line, which no viewer key accepts; this
  closes the same gap on `--plumb`'s one-commit take-in where an owner address is known, not on its `separate_saves`
  road). Two pulls of the same Saves at once both report the take-in the first committed. A take-in that cannot commit (origin ahead, a git failure)
  writes nothing and keeps the Saves for the next pull; one whose branch moves meanwhile says so. Off `claude/*` the take-in is
  written, as before, and the output says why. `sheep wait`'s `next:` line, the lookout run's brief and the skill tell a
  session to commit the answers only where the tool did not; the lookout labels a session's take-in "a Save taken in", its own
  plumbed one "the lookout's own Save" (save-owner-road).
- `bin/paste-paths`: a WAITING FOR SOMETHING line saying "nothing for you to do" (or "nothing needed from you", "nothing
  is for you", "nothing to do for you") no longer reads as an ask. Its "you" made the Stop hook demand a WAITING FOR YOU
  line for a session that asked nothing (2026-12-02). Only where the phrase ends the line: anything after it ("… but
  the merge", "…; merge #12 once green", "… other than D2") is still read for the ask, and so is an ask before it
  ("review the PR; nothing for you to do"). A WAITING FOR YOU line saying
  only "nothing for you to do" is now told to take another line, as `NOTHING_ASKED` always meant, and a skippered run
  is no longer also told to relay it, unless the core reads the line as an ask by a D-item or a manual step,
  where the relay stands alone (waiting-you-negated).
- A decision's HTTPS MP4, M4V, MOV or WebM reel links play as native players before its options on the form and the
  hosted page, signed URLs kept whole, duplicates drawn once; other schemes, fenced source, inline code and HTML
  comments draw none. PAGE_FMT 22 redeploys existing pages (keel-overruled-port).

- `bin/paste-paths`: the Stop hook's later-work check takes `issue [<id>]` (lower-case `issue`, a valid 2–24-character key,
  backticked or wrapped across one line break, never a link or reference definition) and `todo-md`'s `outbox <op>` receipts
  (`bug-`, `df-`, `cm-` or `mr-` and 20 hex digits) as recorded homes beside `TODO.md` (the issue loop's S4).

- `keel list`'s backlog Course rows carry `branch_only`: their `path` is a pin key, which no path reader can open.
- A `keel choice` scaffold keeps the Status line it was written with until its blanks are filled: `status --stamp`
  leaves it, and lint compares no decision count while a blank is left (the stamp's 0 of 0 failed the filled doc's
  lint). The stand sweep words a config it could not read as `what is beside it unread`, not code beside it.
- `bin/paste-paths`: the ssh config read's 100 ms deadline scales with `KEEL_PASTE_PROBE_SCALE`, as the stat
  deadlines do. On loaded Linux runners the read's fork alone outran it, every alias read came back empty, and
  the suite's paste-ssh case failed with `KeyError: 'nas'` on unrelated PRs (2026-11-28/29). The suite and the
  `--self-test` set the scale for their in-process alias reads and clear it before the stalled-read cases, which
  judge the live deadline; the bounds case pins the live 100 ms whatever the caller exported. A live Stop hook
  never sets the scale, so it still fails open at 100 ms (paste-ssh-deadline).
- `bin/sheep`: every login on every host reports and is trusted alike (hooks-everywhere, 2026-11-28). On a fleet node,
  two login dirs had settings.json rewritten without sessionpipe's entries on 2026-11-26; once the account pick moved
  every run there, no run reached spacesheep until a hand `sheep gate`; two more hosts had one such dir. Session start (wharf's
  sync.py) now runs `hooks_heal`: a login dir never hooked, or an ungated entry, is gated as `gate` would (never its
  forget or sink, which reach the network), where lighthouse's vendor-hooks `gate_refusal()` allows (a scope node keeps
  its sessions; a vendor-hooks that will not load refuses). New `sheep trust [--dry-run]` records Codex's /hooks review
  of regatta's own entries through Codex itself: `codex app-server`'s `hooks/list` gives each hook's current hash and
  `config/batchWrite` upserts it under hooks.state, as the TUI's /hooks does, so the hash is Codex's own (sha256 over
  its normalized TOML identity, not reproducible by hand). Only an entry whose command is byte for byte sheep's gated
  reporting entry or vendor-hooks' guard handler is trusted; any other stays the owner's. `gate` trusts after writing
  Codex's file, and the heal trusts whenever the file's bytes, config.toml's review records or the Codex CLI differ
  from the ones last left reviewed (a restored config.toml or a new Codex release asks again), since a stale
  hash reads as reviewed in config.toml: one Mac's guard and sheep's PreToolUse entry had swapped places and sat
  `modified`, unrun by Codex, and three hosts had regatta's 13 entries unreviewed or stale. A Codex that fails to answer is not started again for an hour. One trust is one app-server under 20 s (list, write, list back), and the heal's write road keeps that hour too;
  a Codex notify or Gemini CLI entry, which gate never fixes, sends no start down it (bar a notify whose hooks.json is missing, which the heal then creates gated). A dry run of `gate` starts no Codex, an app-server that
  dies mid-trust is a refusal rather than a SIGPIPE, and the app-server starts in CODEX_HOME, not the session's folder. The heal says `not touched` of a login dir whose settings.json will not read and goes on to the rest (`gate` still refuses there), and stamps the forget before it writes, so a write that stops part way still names a private session at the next start. A heal that gates an entry turns sessionpipe's `update_check` off as `gate` does (its local config write, never the sink), so the self-update that ungated it does not ungate it again; an undecodable trust mark reads as no mark, and the app-server is handed a CODEX_HOME only where the caller has one, made absolute: Codex keeps the home folder's `.codex` as written when none is set but canonicalizes a given one, so on a host whose `.codex` folder is a link the trust recorded review keys the owner's own codex never looks up (Codex 0.170.0, probed). A refusal no hour fixes (no Codex CLI, a request this Codex cannot take, a file Codex lists none of) is said once
  per change of the file, its review records or the CLI (a held mark), and where config.toml turns Codex's hooks off it says so
  rather than send the owner to /hooks; with no Claude dir hooked the heal asks Codex nothing. Only a bare quoted `sessionpipe-hook` seed behind the
  installed gate is trusted with no person reviewing it, the test `builder_hooks` applies; anything else is left to the
  owner's /hooks. Only a request Codex cannot parse is held (-32600 with no `data`, -32601, -32602); a config write it will
  not validate, a server error or any other answer is a plain refusal, tried again after the hour. A held refusal is keyed
  to the whole config.toml, so the owner's fix anywhere in it (hooks turned on, a setting Codex will not load) asks
  Codex again, and Codex's own hooks/list errors are quoted in the line. Tests: `tests/sheep_trust.sh`
  against a stub app-server.
- `keel landing` reads the branch's own board feedback intake under helm's `intake.lock` (shared), so a drain's
  append that judged the landing's `finishing` marker before it stood completes before the read.
- An item marked `Pick: any` (a line of its own above `Reversible:`) takes any of its options, or none: `pick_of` reads its answer by a closed set grammar (listed letters joined by a plus, a comma, `&` or `and`; `none`; then the pick-one roads' closed tail), class `set`, its value `A + C` in listed order. `all`, letters run together, an unlisted or repeated letter and words after the set read `none`, and intake's reopen names the letters to type. A chat tap (`A + C — <label>; <label>`), a skipper's relay (`A + C — session <id>`) and keel yolo's take each read a set in the shape a tool writes. `parse` gives `pick_mode` and `set`, `status --json` a `sets` map, and a set holds no step, a raw one committed on GitHub included. The stand, yolo and dnd take a recommended set and stop on a marked item with none; `pick_letter` names no one letter for a set; `pick_stats` compares sets; the unverified check keeps every recommended letter's row. lint's new rules bind docs dated 2026-12-04, the landing's day, or later: errors on a bad `Pick:` line, a marked item of under two options or with no recommended set, an unmarked recommendation led by a set; warnings past four options, on a set not written `A + C`, on every option recommended. An unmarked item reads exactly as before; the design's audit compared both keels over the same tree (keel-answer-shapes S2, 2026-11-28).
- A registered worktree with no readable `.git` (git lists it prunable) no longer fails `keel landing` for every
  branch: only the branch's own tree holds on an unreadable intake. Batches read as `pending-answers.batch-*`, line by
  line, so a torn line hides no row; this branch's row in a sibling on another branch names the landing's own tree,
  whose `ask apply` takes it.
- The pending-feedback hold names helm's `ask apply` by its module path, and `landing --mark --dry-run` counts it as
  the real run does.
- The lookout cards every event on helm's backlog Course page (`docs/backlog/backlog.md` on its
  `claude/<host>/<date>-backlog` branch) before it resolves a session: the page's words are the Course pass's,
  so no run is claimed, hailed or seeded from it and no Save is pulled there, even while main's newest
  session trailer, which the young branch carries, names a live session. Another doc under `docs/backlog/` keeps the
  seed road: only `docs/backlog/backlog.md` is the Course's.
- The watch tells a session its work moved (lookout-realtime S8; R11). With the take on, its `ls-remote` of a repo's
  branches reads each claude/* branch's takes too (`refs/lookout/<branch>/*`): the watched ones, and those its lookout
  rows named within 7 days, so a host back up from sleep, a restart or a reboot reads every take within 30 s. Another
  host's `seed` of an answer or a Save on such a doc, once acted, whose own session (the first of its refs, never its
  skipper, whose transcript is here) is found, is told to that session once, through `hail --kind moved` to its full id: a line its next prompt
  prints, live or gone, and a hail while it is live, saying stop, read the seed branch and the doc's `Routed:` line on
  origin, and write nothing more on the old branch. No notice for this host's own take, a hail, wake, wait or own take,
  a talk or a request seed (a take names its event's kind, `event:`; such a run replies or takes the ask and builds
  nothing on the doc's branch), a take not acted on (its start may fail and the event go free), one older than 7 days,
  or a session whose transcript is elsewhere. A take's host is said only in hail's host shape, else as "another host"
  (whoever may push under `refs/lookout/` writes its text). Each event has the watch's pass bound of its own, so slow
  hails after a sleep never abandon the worker; a take fetch that meets another's ref lock is tried once more. Each
  notice is a row in `lookout-moved.jsonl`, written under its lock, which keeps it from being told twice, with
  `window`, the seconds the session wrote after the take before the notice.
- `bin/sheep`: a living control daemon whose socket is slow no longer reads as DEAD. sessionpipe's `control status`
  waits 2 s for the socket and prints "the control daemon isn't running" on any miss, a timeout included (0.17.0's
  cli.js; on a Mac at load 43, 1 call in 20 missed between two good answers from one pid, and the overlay's landing failed
  `bootstrap.sh --check` twice in one night, 2026-11-26/27). Where `launchctl print` shows the job `state = running`
  with a pid, or `systemctl --user is-active` says active, `daemon_state` asks twice more about 1 s apart and reads the
  first JSON answer as before (an ask that raises, or answers what sheep cannot read, counts as one more miss); three
  misses from a running job stay down, the pid (or the unit) and the misses named, so a hung daemon still fails `check`. A job not running or not loaded is judged at once, as before. The 2 s client
  timeout is upstream's (sheep-slow-daemon, 2026-11-27).
- keel's, sheep's and sheep_gate's eleven broad-and-silent handlers carry their boundary reason as a
  `cq: broad-silent` marker (code-quality S11).
- paste-paths' Stop hook refuses a paste pointed at with no block in the reply: on a reply that asks (its closing
  line 🛑, a WAITING FOR YOU line typed with ⏳ or ✅, or no closing line), the closing line or a line holding "your step"
  or "Do this now" (`PASTE_LINE`) that points at a paste elsewhere ("the same paste", "the earlier paste", "the
  paste above", "the paste from my last message"; only "paste" points, so a bare "the paste", "the line above", "the
  last command", "the command above" or a "block above" is no pointer) while the
  reply holds no fenced block. Mechanical: a paste into the chat and a ✅ or ⏳ report pass, while a 🛑
  line that names "the same paste" is refused even as a report; any block in the reply passes; a skippered run's ask leaves as a relay, as for the inline
  check; and where the hand-off check says to dispatch a session, its finding replaces this one. Two phrasing exceptions:
  a determined verb pair ("the copy and paste above") and a quoted phrase (`` `the same paste` ``, "the paste above" in
  quotes) are no pointer, and "paste above 100 lines" is a quantity, no place. A fixed closing line wins wherever it
  stands, typed with no mark too; with none, the reply's last line (links after it aside, by the core's link rule)
  closes by its typed 🛑 or ⏳ mark, never when it ends a run of marked lines, so a body checklist's "✅ tests" or
  "⏳ CI" is no report.
- keel and paste-paths load their peers through the core's `common.load_source` (their `_common()`); keel's loads of a file beside it (sheep, sheep_gate), sheep, which loads with no core, and the figure skill use the checked `_load_source` copy. Python 3.15 removed load_module (code-quality S4).
- /embark lists a due doc's standable items as `code beside it (the lander's, after G4)` where the stand sweep
  skips it outside dnd and yolo, and a stray backtick above a Reversible, Recommended or Answer line no longer
  hides that line's blank, nor does one above a `+ ` or `1) ` item, a thematic break or a setext underline, and an
  escaped backtick opens no span. A sweep that could not read what is beside a doc is listed as `what is beside it
  unread`, and `keel parse` prints a `blanks` count (ad-hoc-decisions S2 build review, 2026-11-28).
- On an unfinished scaffold `keel stand` refuses, `keel yolo` stops with nothing written, a set's `keel line` hands
  over no file, and /embark names it `a scaffold blank`. A Save still lands on such a doc (`merge` keeps its items)
  (ad-hoc-decisions S2 build review, 2026-11-27).
- Unfinished choice scaffolds stay `proposed` in derived status and stamped headers. Backticks cannot hide
  placeholders across headings or list items; soft-line code spans still work (ad-hoc-decisions S2 review,
  2026-11-26).
- `keel choice` scaffolds a one-item decision memo with 2–4 options. Unfilled placeholders fail lint, hand-over
  and relay, read `blank` in status and draw no card. The choice finding names the scaffold and helm's guarded
  chat-answer verb. Outside `dnd` and `yolo`, the stand sweep leaves a due doc beside code for the lander's G4 road,
  using autofinish's base/overlay records rule (ad-hoc-decisions S2, 2026-11-26).
- Lookout's session wake records why it needs the transcript's login, so dispatch's login-pin reason
  requirement preserves the resume road (model-pin-why, 2026-11-26).
- The lookout takes an event before it acts (lookout-realtime S7; R10, G6), once `keel/lookout-take` says `on`: before a
  hail, a wake or a seed the actor creates the event's take on the doc's origin, `refs/lookout/<branch>/h<doc>/<event
  key>/<n>`, leased on its absence, so of two hosts one acts; the other writes nothing (no claim, no Save taken in, no
  request mark), a quiet gate while the take is not acted on and `skipped: taken by <host>` once its `…/acted` shows. The
  actor pushes `acted` after its act succeeded (the next pass pushes one that failed again), so an act a gate holds keeps
  only its take; a take 10 minutes old with no `acted` passes to the next actor as take n+1, and a detached start or wake
  re-reads its take before it acts, renewing one past half its lease as the next take, and keeps it renewed while its act
  runs. A session working, at a prompt, past a refused hail, holding the worktree, or waiting on a wake in flight holds
  a `wait` take leased over two passes and renewed once less than a pass is left; an event a host settles with no act
  (its session's own commit, a session resumed for it, a sheep wait that has it, a live session no hail reaches) is
  taken and acted there; an event over several threads takes one ref per thread too, in one atomic push, and only an
  `acted` on its own key settles it. On a wake host's branch (its first host named in
  `keel/lookout-wake`) a host that cannot see the run (`unseen`, or a peer that does not answer: never an unread queue)
  awaits a take until 180 s after the event's own time, then falls back on its own take at its next judgement, in place
  of rule 3's one-pass wait; a stop, a page's marks and a carded answer keep today's rules. A host whose pre-push hook
  predates the namespace fails closed, a card naming `repos --hooks`; the hooks reach every host before any arms the take.
- Whole-label chat validation keeps `light_write`'s signed questionnaire annotations separate from the tap
  payload, including old-shape items (no `➤ Recommended:` line) whose `merge` collapses blank lines to
  spaces. An annotated pick remains answered and settled; arbitrary trailing words still reopen it
  (keel-answer-shapes S1 review, 2026-11-26/27).
- Accept all's `= recommended (accept all)` marker reads as the recommendation taken, so intake no longer
  reopens its picks. A chat tap picks its recorded letter only when the rest is that option's whole questionnaire
  label (including duplicate-label letters and the optional Recommended tag); partial labels, extra words and
  two chips read as no pick. Transcript intake and the classifier share the label matcher. The fixed synthetic
  compatibility corpus covers 34 old and new item readings (keel-answer-shapes S1, 2026-11-25).
- The landing's feedback walk reads each worktree's git dir from its `.git`, spawning git only where that does not
  read: one spawn per tree made `keel landing` take 6-29 s over 589 worktrees against its callers' 30 s.
- Feedback landing holds reconcile exact Board-Event trailers on the local branch and cached origin branch:
  an abandoned apply batch whose feedback already committed no longer blocks landing.
- `keel held` holds a step a land and split wrote (rabbit-holes S8) until its `## Split from S<n> into S<m>` section
  holds a `> **Design pass.**` line or a commit carries `Design-pass: <doc> S<m>`, and the Course card draws it waiting
  on a design pass.
  Where the doc is absent at the ref, a later tip holding the split's start and its design pass releases the hold
  (its item was read as a path and "pass" until S8's landing review).
  The hold starts at the commit that last changed the doc, so a design pass on the architect's worktree beside a
  seed releases it as it releases a D-item's.
- `bin/paste-paths`: a WAITING FOR SOMETHING line's pull-request or issue link no longer reads as an ask: its label is the
  PR's summary, so words like "answer" or "pick" in a title stopped blocking a status reply (five times in one
  session, 2026-11-25). Only the rules' shape, `[repo#N (summary)](…/pull/N)` with the URL ending at the number: a doc's
  link, a link into a PR's files view, an ask in any other label, and any ask beside the PR link still block.
- `keel sheep` and `keel line` ask one fence, `mirror_target` (sheep-mirror-default S1, 2026-11-26; the owner,
  2026-11-21: "mirror all docs to spacesheep in all non-confidential scopes, as well as the confidential ones that
  have a private team assigned"). It opens nothing: an open scope's doc mirrors as before, a confidential scope's doc
  with no Team is refused, and one with a Team goes on to the Team road sheep-teams S4 opened, which `mirror_target`
  hands its block. It closes three layouts main let through: a doc under a confidential scope's
  entry the registry's `repos` lacks (a literal, or a glob over a folder no key names), any doc while the guarded list
  does not read, and any doc while the registry's own `guarded` list holds anything but names. A doc under a
  confidential entry's folder is refused, an open repo nested there included. `never_mirrored`, the
  fence of every other reader, is unchanged. New suite `tests/mirror_scope.sh`.
- Landing refuses pending board feedback, including an apply in flight or intake for the branch in another
  worktree. The hold clears after `ask apply` commits the feedback; pending decision answers keep their rules.
- The decision suite covers the feedback-only Course merge used by Helm's board: existing heading and lead
  markers, section creation, successive Saves, owner/date attribution, and unchanged answers and reopen state.
- A Cap park or Redesign? item is answerable on the page alone (cap-answer-on-page, 2026-11-24; the owner answered
  three on GitHub that day): an older-shape item (no `➤ Recommended:` line) whose `➤ Answer:` box is empty, or, on
  build-review's own Cap park and Redesign? items, holds a lone listed letter, draws its options as buttons in `keel serve` and `keel build` (`choice_open`), its trade-offs
  table folded in, its tier still `yours`, so no mode takes it; a pre-filled one keeps its anchored lines. And `keel
  serve` commits a Save from its page itself (the file alone, `Taken-By: keel serve`, no agent's trailer) and pushes it
  when it is the one commit past origin's branch, so `build-review parked` reads the owner's pick with no session in
  the loop. It commits only a POST with an Origin, outside an unattended run, on a `claude/*` branch (as `--plumb`),
  on a doc whose file was what HEAD holds (or this serve's own earlier Save, left uncommitted), never where HEAD moved
  meanwhile, origin does not answer or origin's branch holds commits the checkout lacks: an agent's uncommitted `➤
  Answer:` never rides along as the owner's. Its commit is made on the HEAD it judged and the branch moved by
  compare-and-swap, so a session's commit meanwhile refuses it, never rides under it. Where origin lacks the branch, or there is no origin, it commits and does
  not push, so that answer stays on that Mac, as an uncommitted Save did before. Otherwise the Save is written as
  before, and the page and the printed line say why. A page of such items alone shows no mode switch nor Accept all,
  which take recommendations it has none of. Like the trailer test it feeds, this fences accidents, not intent: a
  process holding the page's token can post as the page.
- paste-paths: a /finish ⚠ stop whose turn ran `autofinish-run lander wait --on item` and got its `lander
  wait: recorded` line back owes no external-finish line (never-block S2: the lander restarts it); a refused or
  failed call, the line from any other command, and every other stop still owe it.
- `pick_of` reads helm's `ask answer --pick` relay, `Relayed from <who> (<source>, <date>): B — session <id>`,
  as letter B when the answer is not the owner's (taken_answer); any words after the session are judged by the closed
  shapes, so an owner's same-line correction on a page Save reads as none and reopens (relay-letter, 2026-11-24, and
  its landing review). The owner's words relayed keep S6's closed shapes. The shape is one line and
  is read only in a new-shape item (a `➤ Recommended:` line): a box with more under it, or an old-shape item whose box
  parse joins, is judged by the closed shapes. `pick_of` takes the item's `shape`. A relay in a `Reversible: no` box
  settles it as before: helm's `ask` keeps a skipper's out of such a box, and the old ones were often the owner's
  standing word.
- `notes go` sets REGATTA_DOOR on its own `dispatch --next` (fence-start-door): wharf-runs' `bin/door.py` leaves
  keel's call to dispatch as before, so its reading of dispatch's words still meets dispatch's own.
- The hand-over line's missing `github` part names the repo's forge on stderr where it is `none` or
  `git` (github-optional S3, 2026-10-24); nothing owed changes.
- The skill's After Save: a Course doc's build queues its whole ship with `dispatch --ship <doc>` (ship-queue,
  2026-11-24); one stage alone still goes by `pickup next`.
- A requirement's "met by" column caps at 30% of its row (`fit-content(30%)`, was `auto`), so a requirement met by
  many steps wraps its step chips rather than squeezing its own sentence (18 chips took 84% of the row at 1440). PAGE_FMT 19 redeploys the live pages.
- A confidential scope whose block grants pages (`scopes set <scope> --sheep-publish pages|all --sheep-team <team>`)
  gets its Course pages on spacesheep in that Team (sheep-teams S4; the owner, 2026-11-24: the rule "hasn't been
  working"). `keel sheep` and `keel line`'s plan ask the new `lib/scope_publish.py` past `never_mirrored`, which stays
  as it is for every other caller. The deploy stops on a CLI older than 1.35.0, adds `--team`, and deletes a new page
  the server did not put in that Team (no `lives_in`, another team's id or slug, a domain in its audience, an open
  flag), read back gone, or keeps it on the pin as a stray that blocks new pages until deleted; a pinned page reported
  outside the Team is let go after its Saves are drained. A new page that missed the Team holds that Team on the
  Mac for 6 hours (`team-holds.json` in keel's sheep state; remove it to lift it sooner), so a Team whose audience
  reaches a domain is not published to on every hook. The pin carries `team`, `team_id`, `account`, `checkout`
  (another checkout of the same folder name never deploys to, pulls, reads, replies on, waits on or routes to its
  page; prune keeps a pin holding a stray) and
  `team_space` (the page the Team was checked on, so a routed or adopted page is never written to); `keel line` prints
  `course` and `space`, and owes no page `keel sheep` would refuse (a CLI below the floor, another checkout's Team
  page, a Routed: page another host checked into the Team: that host alone updates it); a Save on the page comes back through `keel sheep pull
  --write` (the lookout does not pull it yet: helm's poll skips confidential repos). The thread judges, the lookout's
  tiers and the note passes still hold the scope. New suite: `tests/scope_pages.sh`.
  Its landing review added: any miss on an update holds the Team too, and every hold is written before the
  stray's delete; an update miss records the pinned page in `team_strays` and deletes it with `delete_space` after
  draining Saves and checking untaken comment answers (deferring the delete via `team_miss` until a down room or
  untaken comments clear and `keel sheep` lets it go, carried across renames/adoptions and kept by `prune`); a
  registry-guarded name or an unread confidential policy fences the Team; `keel line` owes a
  current page while its Team is held and none while a stray or pending update miss of its checkout is up; a page let go keeps its pin
  until the owner's comment answers on it are taken in; an adoption keeps both pins' let-go pages.
  Its finish review added: on a Team pin a comment counts as the owner's only by the owner's address (`keel/owner-email`,
  or the address of this tool's own replies; the text form, with none, is held) and a Save only by a viewer
  `keel/owner-viewers` lists (none while it is unset), as every member of the Team can comment and save there; a
  let-go also waits on the owner's untaken notes and open feedback, judged by the pull's own rules (its `sent`, and a
  thread git's newer answer keeps open no longer holds the page for good), on a branch blob's redeploy too; `sheep pull
  --write` applies Saves drained from a page that was let go or deleted; an update answer naming the pinned page's team
  by its id alone is that team; main's page giving way to a landed branch's keeps its pending update miss.
  Round 2: on a Team page the owner's address is `keel/owner-email`'s (or one on a reply this tool posted), never a
  member's Claude Code reply's, and only this tool's own replies mark a thread taken; every reader of a page (`sheep
  wait`, `threads`, `reply`, routed checks, the lookout) applies the Team rules, taken from the doc's scope as well as
  the pin (`team_read`), so a page reached through a `Routed:` line is read the same, and a member's comment prints as
  "a Team member"; a let-go keeps the page while no owner address is set or the text form returns comments it cannot
  attribute.
  Round 3: any confidential doc's page is read by the Team rules (`team_read` asks `never_mirrored`, and a fence
  that will not read keeps them); only a miss the let-go drained is promoted to a stray and deleted, so a pin moved
  to a Routed: page never deletes its missed page unread; with no owner address the routed gate refuses a Team
  page's comments and `line` owes no page whose let-go would refuse; the lookout fences another checkout's Team pin
  on every key it reads.
  Its fix round: the routed gate also refuses a Team page's comments in the text form with the owner's address set;
  `sheep pull` and the routed gate stop with "run it again" on a registry caught mid-write (or a gate that will not
  load), so an open page's Save is never refused for good by the Team rules (`fence_unread`); a pin a Routed: line
  moved off its undrained missed page drains that page on `keel sheep`, by the miss record's own cursors
  (`drain_saves`' `miss`), and then deletes it; main's miss on the page it just drained as it gave way is drained, and
  an adoption never sends an undrained miss to the strays (both undrained: no adoption that time).
  Its review: `sheep pull` reads such a missed page first (`missed_view`, by the block ids `line_first` keeps on the
  miss), so the owner's untaken comment there no longer holds the deploy for good; the drained page is deleted at
  once, before a Routed: page another host holds can stop the deploy; an update miss keeps a twin pin's own
  undrained miss of another page.
  Round 2: a let-go also waits on a conversation whose newest words are the owner's (a talking thread no session
  answered yet); the drain road runs again after an adoption, so a carried undrained miss is deleted too; `line`
  owes the page a twin pin bound with no owner address set, as `sheep` deploys it; a stray entry of another shape
  is left on the pin, never dropped undeleted.
  Round 3: a guarded folder inside the repo is fenced on the blob road too (the lookout's redeploy, a plumbed
  pull's); the talk hold counts only an open thread carrying the owner's words; `sheep reply` answers a talk on
  the missed page; a `--write` pull that took a missed page's words lets it go and deletes it itself, and a
  `--take` of a thread on the doc's own page reads that page; an update miss keeps a twin's drained miss of
  another page in its strays.
  Its second landing review: `sheep pull` stops, nothing taken, on a Team page's comments it cannot attribute (no
  owner address set, or the text form), as the routed gate does, and names the cause, rather than report a pull that
  ignored the owner's words; the gate for the Team road loads through `_load_source`, as Python 3.15 needs.
  Its third: a Team comment whose JSON names no address reads as the text form does, so a let-go, a pull and the
  routed gate keep or refuse rather than pass it unread; a Team hold names its date and zone.
- The lookout acts on a host that has no ssh road to a peer (a yard node, which reaches no Mac). A peer whose alias
  resolves to nothing no longer gates an event for good: the queue, the fleet's hosts ref and the branch's own pushes
  say whether a run is live there (`fleet_run`), and the event is that host's, or acted on here. Where they settle
  nothing (`noroad`), the Save is committed onto its branch at once with a `Run-Owed:` line naming its event and every
  Save it settles, and a host that reads every peer starts the one run; both share the event's id, so its claim, its
  take and its seed's topic. A Save whose run elsewhere has ended is acted on here, never skipped as that host's; one
  whose every pick git has since changed is a card and starts nothing. A host harness is not configured to ask is read
  by its own row on the hosts ref. No row names a typed session, so a host with no road starts a run itself only where
  `keel/lookout-take` is on; with it off the Save is committed and its run left to a host that reads every peer. Such
  a host never pulls an Approve of a branch it sees nobody on (it waits, then its card), nor writes a branch while
  another host holds the event's take. A no-pick answer's card says so on every road. A peer with a road that does not
  answer still gates the event, as before. A job parked for the answers is resumed (`resumed` in the log) instead of a
  run seeded beside it, from a branch no checkout here holds too; so is one that parked for an item answered while it
  still worked, though never on another viewer's Save (a card); and a `cap-review` park, which names no wake, wakes on
  its Cap park item's answer on every road. An event gated the same way for an hour is a card (it took two, the time
  gates that take turns still take); one row, however often it is tried again (lookout-no-road-to-peer).
  A job parked for that very answer is resumed before the branch's steps are read, and so is a Cap park item answered
  before its job parked. An owed Save counts as built only where the steps that waited on it are `wip` or `done` and
  waited on no answer it changed; else the owner gets the card. A Save whose take-in left its branch is
  taken in anew from its page, or is a card where no page here holds it. A take-in is its own branch's alone, as its
  `Run-Owed:` line names it: a fork, a seed or a merge that carries the commit elsewhere owes no run, and a session that
  merged it under its own commit hides none. One commit of several Saves is named by the
  newest, so every host makes the same event of it and one run starts. A host that reads every peer acts on an owed Save
  once a run elsewhere has ended, however long it ran: built is settled, else a run, a hail or a card. Only the host whose
  take-in it is shows the hour's card, a commit a rebase gave another sha included; a Save another pull took in is a card too
  while the take is off, since nothing here hears whether a session was told. A host with no road leaves an Approve beside a Save in the pin; with the take off it lets
  go of an owed Save no step waits on, `keel sheep wait` there keeps listening, and an owed Save ends as a card once its
  branch left origin. An answer that leaves the parked job's item open is a card.
  A session live on that host itself, known only by the page's row or a commit, is hailed from there. With the take on,
  a Save goes onto its branch one pass before its run, so a host with a session on it hears of it. The commit is acted on
  too where the page's own event had ended as the two-hour card. Words Saved on a doc with nothing left open go in at
  once there, while an Approve waits and is a card after an hour. A card says when a commit tells no host to start its
  run (a Save a session took in by hand), gives a refused Save's own reason, and names no answer a newer Save brought in.
- The lookout wakes a doc's own session before a fresh run (lookout-realtime S6; R8, R9, R12; D3-A), on a host
  `keel/lookout-wake` names (off elsewhere). An event no live session takes goes to the doc's first session ref, never its
  skipper. It is resumed out of process by `dispatch --start --resume --account <its login>` when all of these hold:
  harness reads its process gone and no session registry here (each login's, every Orca profile's own) names it with a
  live process; a login whose projects folder holds its transcript may run this repo, by `account limits --repo` (linked
  logins included, `account pick --repo`'s walk choosing where several may; none the repo is denied to, none whose last
  start probe failed; a token the pass inherited never rides along);
  its directory is in the branch's worktree in this repo, held by no other session; no other wake on the branch is in flight (a woken session counts while it lives); and its context (the transcript's last real usage, `<synthetic>` and
  all-zero entries skipped) is under 200k tokens. A `waking` row comes first. It turns `woke` once the session answers
  with real usage, and becomes a card if it does not. Dispatch's run-cap and start-lock words try the wake again. A
  stand-in answer, a refusal, or a run that ends with no answer marks the wake failed, and the next pass seeds. Disarmed, or no
  dispatch, before the wake starts tries it again. No answer
  by the wait's end leaves the wake in flight. A session woken that way and live later is settled `woke`, never hailed
  again about it. A request's run-naming claim waits for the wake's own gates (the week, dispatch, the arm). Over the ceiling, a transcript elsewhere, a spent login or a held
  worktree go to today's claim and seed, and the row's `wake` says why. A Save stays on the page for the woken session
  to take in, and an answer the gone session committed itself takes today's road. A live session is hailed at any size, as
  before. On a wake host, a session held at a prompt gets a card that is tried again, rather than a wait.
- A confidential scope's Claude Code sessions send their status to spacesheep (sheep-status-only, 2026-11-24; the
  owner, 2026-11-23, of spacesheep: the real values of these fields are fine to share): `hooks/sheep_gate.py` reads two
  verdicts, dark (the core's `sessions="dark"`: guarded names, `transcripts`, `_secrets`, broad paths, council arms, an
  invalid sheep block, an unread policy), which sends nothing and leaves its marker as before, and closed (a
  confidential scope whose sessions are not `all`), which sends status: SessionStart, UserPromptSubmit, Stop,
  StopFailure, Notification and SessionEnd only, cut to their status keys (no prompt, last assistant message,
  notification text, error or tool text), `transcript_path` pointing at a shadow under keel's state folder that holds
  the titles, start cwd, branch, version and model and no user or assistant text, the desktop link id dropped and
  sessionpipe's stdout discarded (no Session-tab road in). A `sheep-status` marker keeps a session status for good,
  so one that leaves the scope never sends the turns it spent there. Codex and Antigravity have no status road
  (their sessions there send nothing, as before). `sheep forget-private` keeps a closed session whose outbox holds
  status alone and forgets one holding more; `sheep audit` counts a status scope's board session apart from its hits.
- `paste-paths`' Stop check refuses a command handed to the owner inline: a backticked span whose first word starts a
  shell command (`SHELL_COMMANDS`: ssh, sudo, git, gh, python3, bash, sh, env, cd, make, brew, curl, rsync; or a path
  holding `SHELL_PATH_PARTS`, `bin/` or `libexec/`) in the reply's closing line (its first non-blank character 🛑, ⏳ or ✅) or in any line
  outside a fence holding "your step" or "Do this now", that no fenced block of the same reply carries (whitespace
  collapsed, inside a block's line or the block whole). The fix puts it in a fenced block under a Do this now heading at
  the top, repeated on every reminder, the reply ending on the 🛑 WAITING FOR YOU line (the owner, 2026-11-23: pastes
  come in a code block); where only a ✅ or ⏳ closing line holds it (by the line's kind, else its mark), the fix offers
  instead naming a command the session ran without backticks, or fencing it with no heading, which such a line can
  carry, and asks for the changed lines only. Only the reply's last message is read, as the first block's check reads
  it; in a run whose ask goes to its skipper the finding is left out: the relay carries the command. The rule is mechanical, with no reading of what a sentence asks
  (paste-block's Cap park D1, B); its accepted costs: a ✅ closing line that reports a command the session ran (`✅ … —
  ran` a command in backticks) is refused too, and so is a tool's file named as a file (a path holding `bin/`). The
  finding comes after the closing line's own, so the six-finding cut keeps those.
- `paste-paths --stop-hook` checks a command's prefix `VAR=` values (absolute, `~/` or `$HOME`; an environment-shaped
  name only, no colon list, no slash command) alongside command and input paths, under `paste_findings`'s laptop gate and
  stat deadlines. A name that names a place a tool makes (`*HOME`, `*DIR`, `*CACHE`, `KUBECONFIG`, `PREFIX`, `GIT_TRACE*`, a
  log or pid file…) passes when its parent folder exists or the block makes it, and a value holding whitespace (a command
  string) when its program does; a value the command's own redirect makes, a prompt opening with a slash command and
  a value under no folder of the root (a route such as `/api/v1`) pass. A missing one tells
  the reply to replace the block in a new reply, never correct it in prose under it.
- The Stop hook (`paste-paths --stop-hook`) blocks two more reply shapes. One is a first paste block of the turn's
  last message whose first line, past a short header, is a sentence: the owner copies the first code block into the chat
  or a terminal. Short commands with their output (an off-PATH `brew doctor` too), heredocs, multiline arguments,
  escaped, joined and attached shell quotes, and output that opens on no letter word (a sha, a stamp, a hunk) pass; a
  finding past a short header names that header. The other is a choice asked in chat: A/B option bullets under a WAITING
  FOR YOU line that asks for a choice ("pick one", "your call"), or "A or B" in that line, with no D-item. Such a choice
  is built and reported when it is reversible and recommended, else written as a D-item in a doc and handed with its
  `keel line`, so it reaches the board as a card. A relative `which`, a hook `call`, `pickup`, `optional` and a report of
  a decided pick (`I decided on option B`) pass.
- The lookout watch has a standing job (lookout-realtime S5): `install.sh --schedule` writes `lib/watchjob.py`'s plist once
  to the home folder's `Library/LaunchAgents` and loads it — `keel lookout watch` from the main checkout, kept alive by launchd's
  `KeepAlive` `PathState` only while the lookout's armed file exists, a minute between restarts; on Linux wharf-runs'
  `systemd-launchctl` loads it as an enabled user unit, `Restart=always`, the armed file its `ExecCondition`. `keel lookout
  --arm` loads it (or starts it, where loaded) and `--disarm` unloads it, after writing or removing the armed file; a
  job watching another armed file (a suite's state dir) is left alone, and jobguard's real-launcher rule is asked
  before any call. `--check` says its state, `--plist` prints it, `--remove` unloads and deletes it.
- Subscribing (lookout-realtime S4): `keel line` in a session writes the session's row, `{doc, session, host, at}`, to
  this host's `lookout-subs.json` and says so on stderr; the same session's row for a doc is replaced, a row older than
  14 days is read by no one and dropped at the next write. The lookout's judge reads the doc's rows first, before the
  worktree's owner and the branch's trailer, passing over one whose session no host runs, so two docs on one branch
  reach a session each; the watch holds only rows within the 14 days. `keel lookout subs [--json]` lists the rows. Where
  the watch beat within 2 minutes, reads Spacesheep (its heartbeat's new `sheep`) and the lookout already reads the
  doc's page, `keel line` says the watch hails the session within a minute and `keel sheep wait` subscribes the session
  and stops at once, before any read; `line_wake_text` is that one text, which checkpoint's line and paste-paths read.
  "Within a minute" is said only for a page the watch holds out of back-off (else "in its sweep"); the wait still
  listens where the branch's run is on another host (the host rule: that host's lookout hails, and this host's row
  is not there, asked by the primary checkout as the lookout asks the queue) and takes in a Save already drained into
  the pin first; the owner's `stop` goes only to the session its request was hailed to, found under any thread the
  request covers (a request's lookout.jsonl row names them all, `threads`; the thread's newest request alone, so a later
  turn's started run is no older hail's), else, on a host with no row of it, the run its rule-1 claim mark names on the
  page; once that session is not live it stops nothing and cards the owner, never another run on the branch (harness
  list reading it live on the branch here still counts when its status does not answer, and one no record names is
  a quiet gate before the card); a stop
  whose request started a run (a bare claim) is resolved without rows, never to a later subscriber; a rows file or
  heartbeat field of another shape reads as none (`keel lookout subs` reads a `held` that is no list as none, and skips its members that are not strings).
- Individual Save intake records progress after each commit and recovers its event receipt from
  branch history if interrupted before the pin write. Explicit confirmations can make a receipt
  commit without changing the blob; only the Save's confirmed items acquire that provenance
  (backlog S3's third fix round).
- Not met, on the record (docs/keel-requirements-2026-11-14.md S6, D2-B): a builder's `- not met: R<n> — why` sub-bullet under a step, read to the item's end. `keel parse` prints `not_met` per step and `not_met_by` per requirement; the Course page's row says which step did not meet it and why, the card's Meets chip is marked and the sub-bullet among the parts, and the Requirements head gains a `not met` filter; lint errs on a not met id the doc lacks and warns on a must named not met; `keel landing` refuses a done step a branch brief names that names a must not met (`must not met:` lines, which autofinish-run's stand road reads as keel's refusal), and `keel landing --mark` parks such a step, never marking it done (its dry run exits 1 too). A not met id keel cannot read is refused as a cut, and an id written twice is a must when any of its lines says so.

- `keel lookout watch` is the lookout's always-on half (lookout-realtime S3). It decides nothing: each change it sees is a
  doc key handed to `keel lookout --only`, run as a child it kills past 10 minutes, its output relayed from a file. It holds
  the pages this host subscribed to (`lookout-subs.json`, S4's rows, the 12 newest) in `live_events` long-polls, one
  thread each; sweeps every other page the pass reads, one read per 5 s; reads a page's comments every 10 s while a
  reader's heartbeat (`memo-read`, `memo-open`) came within 10 minutes; reads its docs' branch tips with one `git
  ls-remote` per repo every 30 s (main's moves stay the pass's); and hands an event waiting on a working session again
  once harness reads it idle. Its Spacesheep reads are planned under `keel/lookout-ceiling` (80,000 a day) and its share
  of the key's 150,000 (`keel/lookout-key-hosts`): the sweep slows first, then the oldest holds drop to the sweep, then
  the comment polls slow; past the hour's share of the day's ceiling every read waits. Three failures in a row back off
  (30 s, doubling to 15 min), and a worker makes its client again only after a back-off. Every call runs in a worker the
  main loop watches, and one past its bound is abandoned and replaced. It runs one per host and exits once the lookout is
  disarmed. Its heartbeat, `lookout-watch.json` (today's reads by kind, the plan, the passes), is on `--status`; the full
  pass cards a watch silent for 30 minutes once, never after the host slept, and the card closes when it beats again.
  A one-doc pass now fetches a branch past helm's poll mirror, and every pass reads the checkout's origin ref where it is
  newer than the mirror's, so an answer the watch saw is read at once and no later pass reads the tip back.

- Plumbing writers can opt into individual Save commits, with comments first and one viewer per
  Save, and prepare a retained item before its late Save. The ordinary pull keeps its combined
  commit (backlog S3's per-answer provenance).

- `keel list` discovers the rolling backlog from cached publication refs and its pin or `Routed:`
  identity, without a checked-out document or a fetch. Its row carries branch and page metadata
  for Helm's answer link (backlog S3's confirmed findings).

- `keel list` recognises Course docs under `docs/backlog/`, including a worktree copy. A rolling
  backlog page carries no Action plan: the lookout cards its Save without seeding a build (backlog S3).

- `keel lookout --only <repo@branch:path>` runs the one-doc pass. It uses the same judge, lock and `lookout.jsonl`
  memory as the 15-minute pass, but only for the named docs. Their state is merged into `lookout-state.json` key by key
  and the full pass's stamp is left alone, so the backstop runs as before. If a pass holds the lock, it waits up to
  120 s. Every row now carries the event's own time (`at`) and a key that every host derives the same way (`key`):
  `save/<space>/<seq>`, `answer/<sha>` (with `/<part>` for a skipped or unjudged part), or `comment/<thread>/<newest comment>`, where the newest comment is the owner's for a stop, request, offer or close and
  any counted comment for a comment or talk event. Each part is one git accepts in a
  ref name. A row also records the time of its act (`acted`). `--status` prints latency by event kind, from `at`
  to `acted`, as a median and a p95, and `--status --json` includes it under `latency`. A one-doc pass starts its
  clock only once it holds the lock. A comment or talk event is keyed on what `open_words` counts (a thread and its
  direct replies), and its words no newer than the newest the page held at this host's last read (a reopened thread)
  leave the row without an `at`, so latency counts no wait nobody had; the state keeps that time per page (`read`),
  on the page's clock. A one-doc pass prunes no comment words or `read` time of a key it did not read: a landed doc's
  branch key stays until the next full pass, which reads it as main's key's baseline and then prunes it, as before.

- A night theme: the theme button walks light → dark → night (`?theme=night` too), stored as before. Night is a layer
  over the dark tokens (tokens.css, `data-night`): warm paper and ink, less blue, every accent dimmer, every UI pair at
  4.5:1 or more (`keel ui check` measures all three themes now). helm's board shares it.
- `list` finds memos in `docs/tidy/`, in a checkout and on a branch's worktree: `regatta tidy --apply`'s rolling asks file
  (tidy-pass S3), which the board cards through this list. In tidy's report worktree (its `docs/tidy/.tidy-report`
  marker) only `docs/tidy/` is listed: its other docs are a frozen copy of main's.
- The Course page draws a design's Requirements section as rows (keel-requirements S4): each requirement's id,
  priority, sentence, Why, its ⚠ and ✗ flags and the steps that meet it, "no step" on a must none meets. The head
  counts the rows by priority and by flag, and each count filters the rows; the rule sits under it in one line. A step
  card's `meets:` is now its Meets block, not a muted-line field: chips that open to their sentences, a requirement's
  jumping to its row and its row's steps jumping back (a folded card opens). A note on a requirement is keyed by its id
  (`data-req`, and the spacesheep id `R<n>`), so it lands under that requirement after a rewording. PAGE_FMT 17
  redeploys the live pages.

- The page: a switch between numbers and bullets at a list's own indent starts a new list; until now a bullet
  under a numbered list rendered as its next item. A numbered list renders from the number it starts at
  (`<ol start>`), so findings split by quoted replies read 2, 3, 4 where each read 1. Cases for a decision's
  options right under a numbered or a bullet list.
- keel-sentence-pick (the owner, 2026-11-09 and 2026-11-19: "the keel is broken. The choice is B." read as no pick; D2-A, the skipper's
  answer): `pick_of` has one more closed road, the last, taken only where every other road read none (rabbit-holes S6's
  rule: a shape is listed or it is none). The answer's last sentence states one listed letter in a whole shape, "The
  choice is B" (also pick, answer, decision, vote; `is`, `:` or `=`) or "B is the choice", then the closed tail, with no other letter in it ("The choice is B, not C" reads none). The
  sentences before it (at most three, 60 words in all) are bounded, not free: each a statement with an `is`, `are`,
  `was`, `were`, `looks`, `seems` or `feels` in it ("the keel is broken"), none naming a listed letter (as a capital, a lone lowercase letter,
  `option-C` or another option's opening words), asking, quoting, negating or hedging (`PICK_STATED_STOP_RE`: "not", "dont", "but",
  "would", "maybe", "yet", "paused", "cancelled", "suppose", "which" …; a yes/no question, "as is" and a lone listed letter in any form too). A sentence before it with no `is`, `are` or the like, an imperative or a fragment ("Park it.", "Rewrite the
  parser in Go."), reads none (an imperative with one in a clause, "Make sure it is cheap.", passes as a statement does); a statement that carries an instruction ("The parser is slow, rewrite it in Go.") still passes. A
  letter alone after other words ("Overkill. B.") is no shape, and a period before a lone capital ends no sentence after a capitalised
  or short word ("Dr. C", "App. B", "e.g. B") unless a blank line follows it.
  D3-A keeps that front policy. Its fresh review also retains lowercase `para.` and `sect.` as abbreviations across
  wrapped lines, treats single quotes and backticks as quotations, and refuses further halt, withdrawal and condition
  phrases, possessive or hyphenated option letters, and short one-word options named before the pick. Each finding
  remains a regression case; the abbreviation cases cover case, whitespace and the blank-line override.
  A later loop's first round (2026-11-21) closed nine more families, each a case: further halt, trial and condition
  words ("aborted", "under review", "a test", "so long as", "up to Sam"), a front naming an option by position, number,
  label or emphasis ("the last one", "Option 3", "Postgres" for `Postgres — …`, `_C_`, `plan-C`), a lone `a` or `I` before
  any `-s` verb, a question's lead-in or tag ("Honestly, is it safe", "It is safe, right"), and an instruction joined
  across an abbreviation, a line or a relative clause. After a front, "The answer is B" and "B is the one" read none:
  they answer what the front set up; "My answer is C" still picks.
  The build loop's round 1 (2026-11-24) made the front's yes/no test linear (each comma lead-in taken atomically:
  "so ok, " ×26 had backtracked for hours) and added halt, trial, condition and hedge words ("waiting", "tabled", "a dry
  run", "up for debate", "depending", "far from", "the call is Sam's"), each a case.
- The save strip's insides match the board's at last (a keel-bottom-bar leftover): the state is a dot and a bold word
  in sentence case, not spacesheep's upper-case pill; the buttons are tokens.css's at their own size, "Copy answers"
  and "Save ⌘↩"; the strip has the board's padding and its flag-coloured edge while something is unsaved. PAGE_FMT 18.

- A tap on an option's trade-offs cells picks the option, the same as a tap anywhere else on the button. Only a tap on
  the cells of the option already picked notes that row. Until now a tap on the cells always opened a note, and the
  cells fill most of a traded button, so taps meant to pick kept opening a comment instead.

- `paste-paths` catches missing local paste inputs on the configured laptop, suggests the SSH
  alias for a remote command's login, and requires absolute remote vendor tools or an explicit
  PATH. It reads SSH config locally without a network call, preserves created paths and admin
  sudo commands, and blocks once with the offending line and its fix. Conditional SSH values
  stay uncertain through later defaults, Includes retain their containing context, and explicit
  User options accept whitespace or equals. Directory copies, program expressions, output
  redirects, tab-stripping heredocs and multiline SSH bodies keep their shell meanings.
  Quoted operators remain arguments, Python stdin and shell command flags carry no script
  input, tee operands and remote heredoc contents are data, and alias advice respects the first
  User override, the effective destination and an alternate SSH config.
  Login precedence spans all spellings; destinations containing tokens supply no alias advice.
  Printed path operands and shell stdin arguments stay data, local heredocs retain declaration
  order, and created paths follow known `cd` directories with uncertainty preserved elsewhere.
  Remote `command -v`/`-V` lookups stay diagnostic, while vendor executions through `command`
  still receive the PATH check, including after an option terminator.
  Absolute sudo wrappers retain admin intent and target users. Search option arguments and
  BSD sed backup extensions stay separate from input files, here-strings stay data, and `>&`
  distinguishes output files from descriptors. Expanded SSH usernames stay uncertain.
  Diff labels stay display data, explicit ln and curl outputs are tracked, and unclassified
  operands supply no ownership evidence. Alias suggestions match both host and effective port.
  Filesystem probes have external process deadlines; a stalled probe cannot starve closing checks.
  Clustered SSH options retain their values, environment Includes expand or remain uncertain,
  and alias discovery is lazy with externally bounded reads and globbing. Workers detach standard
  streams before probing. URI destinations and grouped commands supply no unsupported evidence;
  install -d directories and parents are outputs, and diff regex option values stay data.
  A `(` opens a group only where a word would start: `$( … )`, `<( … )` and `>( … )` stay in their
  word, so the words before them, a heredoc on their line and the commands after them keep their
  checks. `install -dm755`-style clusters are directory mode, and a probe that raises leaves only
  that path unknown, never the rest of the scan (paste-ssh's recovered review, 2026-11-20).
  The build review's round 1: paths an unmodelled command may make (`git clone`, `-m venv`, `tar -C`, a
  recursive copy, a package manager) are uncertain; slash commands, `path:` output lines and ```text fences
  are never existence-checked; a `(` mid-prose is no group; groups' absolute outputs count; indented heredocs end; an Include's `Host` keeps the
  includer's block; a sourced profile may set remote PATH; `command -p`, `sudo -iu` read right; the laptop
  matches in any case; the F4 fixture's login dir is synthetic.
  Round 2: the probe is `os.stat` (Python 3.14's `Path.exists` read EACCES as missing); paths stay made or
  uncertain across a reply's blocks; a piped installer, `-m pip`, a creator in a known directory and
  `--opt=`/`NAME=` values make paths uncertain; groups place outputs by their own `cd`; brace expansions,
  bare path lists outside shell fences and output under `$ ` prompts are not checked; text fences get no
  SSH finding; quotes are tracked in one pass, so a long SSH body stays remote; `sudo -i` may set PATH;
  the Stop hook gathers paste findings into one entry; a file read never runs the existence test.
  The redone loop's round 1 (2026-11-23): only a shell fence or one with no language is existence-checked, and
  markup lines and listing rows are shown; `-c`/`-m` program text is no relative path; a heredoc opened inside an
  unclosed `$(` is data; a glob copy, a script, or a tool run by its path makes later reads uncertain, and a tested or
  stderr-silenced read is guarded; shown fences make nothing; uncertainty matches path components; a relative path in
  a `( … )` group is judged again; ssh options after the host and `sudo --user X -i` read right; owner advice names
  `sudo -u` only where the line has it; the Stop finding says "reply line N". course.sh's Chrome baseline passes
  `--use-mock-keychain`, waits run()'s 90 s, and prints a SKIP line when it cannot render.
  Round 2: ssh findings, like the existence test, only in a shell or unlabelled fence; `-m`'s and stdin's arguments
  and `<` targets are judged for relative paths again; paths in `sh -c`/`python3 -c`/`-e` program text are uncertain
  after it, and fetched code (`$(curl …)`) makes the rest uncertain; `>/dev/null 2>&1` guards a read; only an
  unclosed substitution's `<<` opens a heredoc; a `~`/`$HOME` path is its absolute spelling; `user@host` wins over a
  `-l` after it; the CLI prints one line per paste line; the suite unsets `REGATTA_LAPTOPS`.
  The capped loop's narrow round: a shell's `-e` is errexit (its script makes the rest uncertain), perl/ruby/node `-e`
  text may run anything, a `-c` program run after `cd` may make paths there, a `< <(…)` is no input file, a heredoc in
  an open `$(` beside a closed one is data, `~` is the login's home under a moved HOME, `1>/dev/null 2>&1` guards a
  read, and a shell's `-m` is monitor mode.
  The landing's review (2026-11-24): the existence test and the login advice judge only the last message's first
  block, and not a block opening with `#!`, so a script excerpt shown in a reply no longer blocks it; a read spelled
  with `~` or `$HOME` is probed as the login's home.
  Its second round: the suite's probes take `KEEL_PASTE_PROBE_SCALE` (the live deadlines unchanged), so a loaded Mac
  no longer drops a finding; the pasted block's rows are named first; an ssh `User %u` is no literal login; a copy
  in a `( … )` group into a directory the block made lands inside it.
  The fix round after the cap: `tail -F` waits for its file; builds, installers and mounts (`make`, `installer`,
  `hdiutil`, `bun` …) make the rest uncertain, and a clone, extraction or download into an unknown directory the
  login's home; `<( … )` is no
  relative path; program text's home spellings and relative outputs count; a `( … )` group over lines keeps its `cd`;
  a remote `export PATH=` inside `{ }` or `if` counts; the doc-read CLI drops the host-dependent login advice and prints
  a quoted body's first line only.
- `landing --mark` vouches only for a step the text its proof belongs to names (the tree's brief on the path, else the
  prepared intent): a step only a carried text names, an earlier chained step's beside an intent whose steps are met,
  is left, where it was marked on the next step's code and loop (overhead-s7's D5-A round's build review).
- `landing`'s G4 reads every saved brief text a preparation carries, two on one path included (this host's and
  origin's), and `--mark`'s brief reader merges their steps, so an open step only the second names no longer passes
  the gate (overhead-s7's D3-A round). Both read a step as its (doc, step) pair: two texts on one path naming S1 of two
  docs are two steps, which `--mark`'s one-step rule leaves, and one open step two texts name is one G4 row (D4-A).
  A saved text whose every step is done or superseded names nothing for `--mark` (one with an open step keeps them all),
  and both read an earlier step's preparation behind a newer brief on HEAD (build-review's `prepared_behind`), so its
  open step still holds G4 where the newer brief is on another path; on the same path G4 reads the tree's copy alone (a
  brief reseeded there must not inherit the last loop's steps; TODO.md [overhead-s7-next]). There `--mark` reads a
  saved text only when it owes more than the tree's (an open step that text does not name, `owes_more`): a same-day
  next brief "Steps: S9" over a prepared "Steps: S8, S9" (S8 done) reads as one step, which `--mark` marks, and one
  over an open S8 reads as two, which it leaves (D5-A).
- `sheep gate` names each of its Codex hook entries by `statusMessage`, `regatta sheep: sessionpipe <Event>`:
  Codex's /hooks listed them as "Unnamed hook". Entries already on disk are named at the next gate (`named <Event>`),
  and other tools' handlers in the file are left alone. The rewrite asks for Codex's /hooks review again, and gate
  says so. Claude Code's entries stay unnamed because a statusMessage there is a spinner line on every event.

- A valid confidential scope `sheep.publish: all` opens session reporting, control folders, audit
  and forget-private through the same privacy rule. Pages and board data stay fenced; guarded names,
  secrets, unread policy and another closed scope still block sessions. Control healing adds
  eligible repos even with a misnamed daemon or stale service, and Linux checks read sessionpipe's
  systemd user unit.
  `sheep check` fails, and `forget-private` and `audit` refuse, while that policy does not read
  (a registry `guarded` that is no list of strings, or a torn registry), naming it.

- `landing_open` and `branch_step_briefs` read the briefs a preparation carries beside its intent (wharf-runs'
  `carried`, and `older`'s briefs), so a chained step's earlier brief still holds its steps (overhead-s7).
- `keel landing --mark` includes validated prepared briefs in its step inventory. Its source proof
  requires code after the original Steps line and the clean loop's matching published preparation;
  curation's replacement must be on the clean tip. Stale or mismatched evidence marks nothing.

- Merge derived plan headers with `merge-driver`: Status uses the same derivation as `status --stamp`,
  Routed keeps the working branch's page during merges and rebases, and body conflicts stay unresolved.
  Only count-bearing headers are generated; prose Status lines use ordinary merging, and Routed is
  recognized independently of the Status window. Set bodies merge before all headers derive from one
  shared cache, so reopened component decisions block their entry. `--resolve` also recounts clean
  companions, and `--recount <worktree> <base>` handles complete sets after clean merges/rebases where
  Git skipped identical component blobs (plan-header-merge).
  Normalization accepts only the exact generated Status grammar, preserving any added prose
  through ordinary text merging. Index resolution compares conflicted worktree files with their
  reconstructed originals before any writes or staging, refusing additional edits.
  Routed is decided three ways: a line the branch inherited unchanged yields to the other side's newer
  routing. `--recount <worktree> <base> <other>` seeds only docs git content-merged, so a record taken
  whole from main keeps the Status it was written with. A deliberate driver conflict exits 3; a doc keel
  cannot read (a duplicate D id, not UTF-8) falls through to a text merge labelled HEAD and the merged
  branch, never a conflict that left ours alone (the build's review).
  Step lines merge by step id, so two branches stamping adjacent steps (a real plan's consecutive lines,
  one hunk to git) merge; a step both sides changed stays a conflict. Text merges diff with histogram, as
  git's own merge does, where git has the flag; a Routed line above Status stays there; a `built by entry`
  doc in no set merges as text; a seed holding markers or a duplicate D id is left out of a recount rather
  than counted or held (the build's third review). Step lines are taken by id only where no side renumbered,
  reordered, added or cut a step, and a set member whose merge writes one step twice is left to a person (any
  other doc is git's text merge); a fenced example of a conflict is prose; a companion keel cannot read leaves
  its set as written in a recount; `git am` is no rebase (the build's fourth review). A recount leaves a
  `built by entry` doc in no set as written, never a hold, and a step appended under an existing step's title
  merges: a title is written twice only past its count on every side (the fix round, 2026-11-16).

- `keel landing` reads validated preparation intent after curation removes the dispatch brief,
  preserving unstarted and blocked step obligations. Damaged matching evidence refuses the gate.

- A fence directly after a step line stays a code block, preserving sibling cards and the step's note anchor.
  Status-note prose no longer overrides the card's size, project, requirements or builder metadata
  (keel-requirements S1 review fixes, 2026-11-16); Course regressions cover both cases.
- Step cards show a project column with trailing text once on the muted line, and treat a bare en dash column as
  empty (keel-requirements S1's fix round, 2026-11-15). Course regressions cover both shapes.
- The Course page draws each step of an Action plan as a card, from the Markdown as it is (keel-requirements S1,
  2026-11-14): the bold as the title, the text before the first field as the sentence, the sub-bullets as its parts
  (an old one-line step's clauses, cut at a top-level `; ` and a sentence's end), `after:` a chip per name with its
  state, who builds it, the status pill, and project, gate, size, branch and every field or who-builds column the card
  does not draw whole on one muted line, as written; title and sentence are drawn as written, never sentence-cased. Lines
  right under the step line, after its `status:`, are the step's own paragraph, drawn after the sentence, never as the
  status note. A `not started` step reads ready only when every name it waits on is a done step or an answered
  decision of this doc; done and superseded steps fold, as does a status note over 30 words, and a bar at the plan's
  head has a segment a step. A step's item runs past blank lines and notes merged under it, drawn by `render_md`
  itself, so every note keeps its anchor (the same `data-at` and spacesheep ids as before on all 767 docs here). The
  look is `ui/plan.css`, a foundation file on its tokens only; a tap on a card's summary folds it and never opens a
  note. The step line's grammar and every reader of it are unchanged. `PAGE_FMT` 16 redeploys the live pages.
- A bold-led reply (`> **Done.**`, `> **Reopened.**`) that closes an item without an Answer marker
  now ends it, old shape included, so its Reopened hold and Done status are read (new for old-shape
  items); a quote the item goes on after (more prose, a Recommended line) is context. An item with
  no Answer yet ends at its Recommended line or the option run under it, so the prose below stays
  the doc's. A fence the item's indent does not hold belongs to the item only when a Recommended or
  Answer line follows it; otherwise Save writes the answer above it, as before. A fence under a
  list item renders inside the item, with the item's text after it, and the numbering goes on.
  An unread unbulleted option-shaped line (`I — …` may be prose) warns; a bulleted one fails.

- Choices after context lists and fenced source remain selectable on Course pages. Parse,
  render and lint share option-run boundaries; lint errors on an unread option-shaped line or
  a mismatch between selectable choices and rendered buttons. Page format 15 refreshes live
  pages. Regression cases cover the Markdown shapes, fenced examples, and Save round trips.
- `keel line` checks whether the armed lookout already reads the doc's page (`line_lookout_reads`: the lookout is
  armed on this host, its arm file reads, the doc is on a `claude/*` branch that helm's ask poll lists for open D-items, and the
  lookout's state holds a comment baseline under the doc's key): then its stderr
  line says the lookout's pass (every 15 min from helm's ask poll) hails the session on a Save, a GitHub answer or new
  comments, so no `sheep wait` is needed; otherwise (disarmed, unreadable, a doc without open D-items, or a page before
  the lookout's first read, whose comments would become its baseline) it keeps today's `keel sheep wait <doc>` line.
  `paste-paths` and the keel skill follow the same rule (line-lookout, 2026-11-14).

- Every page keel draws (the Course page `keel serve` and memo serve hand out, the spacesheep page, `keel build`'s)
  carries the helm council's save strip (tokens.css `.savebar`) in place of the old bottom bar, whose markup and
  rules are gone: in the page's flow under the reading column, sticky at the bottom, with Save, Copy, Accept all,
  ↑ ↓, the count, the state pill and the draft on the ids they had. On the spacesheep page it clears the viewer's
  corner buttons at every width: at least 84 px off each edge above 760 px (above 1100 px the column already
  is), raised above the bottom-left button at 760 and below (keel-bottom-bar, 2026-11-14: spacesheep's newest build added that button, which covered ↑ ↓ at 900 px and
  cut off Save at 390). PAGE_FMT 14, so live pages redeploy. course.sh judges the strip against both corner zones
  at 1440, 900 and a true 390, light and dark, where headless Chrome runs (a Mac).
- Requirements in the parser and lint (keel-requirements S3, the owner's D1-A): `keel parse` prints a design's
  `## Requirements` section (`- **R4 · should** — …`, its `Why:` line, its ⚠ and ✗ sub-bullets, the `###` group, the
  steps that meet it) and each step's `meets:` (R and G ids, a range, `<slug> R3` across a set). `keel lint` errors on a
  `meets:` id the doc or set lacks, an id written twice and a word outside must, should, could and dropped; it warns on
  a must no step meets, a session's step that meets nothing (`lines: 0` marks a text step), a ✗ against an equal that
  names no D-item, the section over its own cap (600 words, 40 non-blank lines, headings included) and a review's
  `**R1**` beside requirements. The section counts toward no other cap. The warning on an architect's design with no
  section reads `REQ_SINCE`, armed from 2026-11-16 by S5 (D1-A), when the architects' shared text gained the section. `lint --set` reads a prose `<slug> R3` against a file with the section.
  Every other reader of a step line passes `meets:` by (the suite's readers' case).

- `sheep`'s `control_heal`, which session start runs: on a paired host whose only trouble is new repos in the
  projects folder, it appends them to control.json's folders and says one line (`sessionpipe control: added
  newrepo to its folders — …`), so the Session tab reaches a new repo without a hand `sheep control`
  (control-autoadd, 2026-11-14: three new repos sat outside it for days). A private folder already listed, a
  name the tab does not know or a stale plist keeps its note and writes nothing; unpaired stays quiet; no folder
  is dropped, and the write happens only while control.json still holds the bytes it read. While the private
  policy does not read (a torn registry, an unread guarded list) nothing is written or offered, and `sheep
  control` refuses too, where it read those repos as open before. `write_control` removes its temp file when a
  write fails.
- `paste-paths --stop-hook` names every PR a reply mentions without `[repo#N (summary)](…)`: a bare `#NN` or
  `repo#NN` anywhere in prose, and a PR link whose text has no "(summary)" (it caught only `PR #N` and `#N (WIP`
  before; a replay over 1,940 recent closing replies flagged 927, none of them a false alarm by hand). One finding
  per kind, naming up to eight, so a reply full of PR numbers keeps its closing-line finding; a link is judged by its
  URL, so `[job #75](https://circleci…)` passes and `[the robots PR](…/pull/683)` is named; `color:#333` stays prose.
- doc_answers (seed-from-scope, 2026-11-11): the `responded` hook names a run of keel serve's Save commits at HEAD
  (serve_commit's `Keel: <doc> — <what>, saved on the page`), read past the checkpoint's wip commit, and points at
  exactly those commits (`git log -p -N`), where before it said no doc had changed. Serve's own commit of a Save is
  cap-answer-on-page's (2026-11-24); the branch's earlier commit road for it was dropped in the merge with main.
  A Save whose doc the checkpoint's wip commit holds again stays named beside that wip (the landing review).
- rabbit-holes S6 (D6-B): the pick classifier is closed. Every road that grants a pick (a letter, the
  recommendation, a go-ahead, a delegation, a relay) accepts only a listed shape and reads everything else as `none`;
  the refusal lists S3's review rounds grew are gone, so "B, but I want to scrap it", "B. Redesign.", "A it is not" and
  the rest of TODO.md's list read `none` by construction, and "B, though not urgent", "B, but no rush" and "B — no new
  config keys please" read as picks. A session's attribution after a letter and a builder's reply run into the box
  are no shapes; a relay's body, and a chat relay's or a delegation record's quote (the whole line a closed shape), meet
  the same shapes; a go-ahead opens with a go word and asks nothing. Intake reopens every `none`, a relay's included, as
  on main. A pick with an instruction is no pick: intake's reopen line asks for the letter alone. 166 of 274 real
  answered items here now read `none` (32 words after a letter, 134 session-written), listed in the README;
  `tests/picks.sh` holds a case for each phrase and each review finding.
- The lookout hails a run with `--when now` for every kind but a request, since `hail` waits by default
  (hail-wait-default, 2026-11-10): a busy run is still refused, and the next pass judges the event afresh, as before.
- `sheep` reads agy's hooks.json where agy does: on Linux the home folder's `.gemini`, whatever `GEMINI_CLI_HOME` says
  (vendor-hooks' rule; agy ignores the variable there), elsewhere the variable's folder; Gemini CLI's settings.json
  still follows the variable everywhere, as that CLI and sessionpipe read it (agy-linux-host).
- `chrome_path()` takes wharf-runs' installed chrome-headless-shell (renderrelay's `shell()`, `render_shell`) after a
  Mac's Google Chrome and before a Chrome on PATH, so a yard node's renders run the build its screenshot proved
  (node-chrome). keel.sh's browser cases run that shell where the Mac's Chrome is absent, with `--no-sandbox` on Linux;
  never a PATH Chrome, so GitHub's hosted runner still skips them; a self-hosted Linux runner node given the shell
  (TODO.md [node-chrome-rollout]) runs them, unproved there until its first check.
- `sheep gate` moves a Codex or Antigravity hooks file's sessionpipe entries onto the seed's launcher (Claude Code's
  own entry), so a sessionpipe that moved keeps the exact entries the vendor builders' pre-flights trust
  (builder-reporting).
- d-tradeoffs (the owner, 2026-11-08): a D-item carries a trade-offs table under its options, `| | Gets | Costs or
  risks | Outcome when |`, a row per option. `keel lint` warns, in `Reversible:`'s voice, on an open item with options
  and none, on a row short of an option, and on a table without the outcome column (answered and settled items stay
  quiet; `--strict` the same). The decision component draws each row inside its option's button, its cells side by
  side on a wide page and stacked on a phone, the outcome weighted; a table naming a letter that is no option stays a
  table, and a doc without one renders as before. Save and pull leave the table as written.

- `keel landing --mark` (stuck-ships S6): the lander's mark of a step a branch brief names, `done` only
  where the step's own first-parent commits (since the commit that last set its brief's `Steps:` line, so a brief
  rewritten in place for the next step starts that step's proof anew) changed code outside `docs/` and the seed paths and the build's review loop
  ended clean in this host's `build-review` log (`build-review ended`) at a tip that holds some of that code, for a brief named for the
  branch's own topic, for a `session` step with no `| human (…)` part whose
  whole status text is `not started` or empty, the one step the branch's one step brief names; any other
  status text, a set with an uncommitted edit or a loop that ended cap stays. A passing failure (build-review
  not answering, a git operation) prints `wait:` and exits 3; a failed commit, or a write that raises, leaves nothing written, and a set's stamp that stops partway leaves no member stamped outside the commit (every file it touched and did not commit is written back). A step doc that is a link, or one behind a linked folder, has its target committed in its place, and a link changed in the tree, a linked folder above the doc or one its link's target passes through included, is an uncommitted edit; a set member that is a link is judged by its target too. It commits with `Marked-By: keel landing`, an agent's
  trailer, so the commit voids no stand. `--dry-run` writes nothing. `keel stand --list [--base REF]` prints the docs a
  stand on the worktree's branch reads (`sweep_docs`), the lander's one reading of keel's items; the sweep
  now reads changed doc names unquoted and with no rename pairing, so a non-ASCII or renamed doc stands too.
- `checkout_physical`, `contract_physical` and `page_physical` stay as inert helpers, and `decision_tier`, `page_parts`, `build` and `render_form` accept and ignore `physical=`, so a branch written before the field was retired keeps its tiers and pages.

- `keel held` validates handed Saves' sequence numbers before folding them; malformed explicit or seed
  payloads return an unjudged verdict (exit 4), so pickup cannot treat a sorting crash as permission.

- Inline code breaks where it must (`overflow-wrap: anywhere` on code outside a `pre`, in the Course page's CSS and the
  shared tokens): one unbroken path no longer widens a Course page past a phone's 390 px; a fence still scrolls in its
  own box, and a folded decision's plain-text title breaks too. keel.sh measures a 60-character span in prose, a list, a table cell and a decision at a true 390, both themes.
- Keep the retired `doc_physical` helper and `dnd_held` argument inert for older Wharf consumers; no contract is read. The picks status fixture now models a published `claude/*` branch locally.

- The sessionpipe gate allows Antigravity tools with empty stdout, including when a private reporting event is dropped; sessionpipe's `{}` is discarded because agy 1.5.2 reads it as a denial. Builder trust checks can derive the exact reporting entries from sheep's own writer and installed gate path.
- Remove repo `physical:` checks from recommendation standing, dnd picks, decision tiers, handoff lint and lookout starts. Decisions use their own marks and held classes; pages refresh to show the new tiers.

- The Stop lint accepts the lander's ⏳ closing line for a stopped finish, keeps owner asks out
  of it, and requires the external-finish command only on the owner's stop (stuck-ships S7).
- The Porthole look (the helm council's round 7, the owner's pick, 2026-11-06): the decision component, the Course page's cards,
  source and text boxes and the shared tokens take the rounder shape — a double rim round a compact row group, a round number window, pill keys and chips, rounded system type (`ui-rounded`, no download); density, the keys and the colour meanings are round 6's, and the B and C shapes were not built.
- The decision component takes a page of several docs (helm's board, helm-ui S11): `KDC.init`'s `modeOf(question)`
  and `peers(question)` give each question its doc's mode and its doc's questions for yolo's stop, a question's
  `data-n` is the number its messages name, and `KDC.applyMode()` and `KDC.isUnfolded(id)` let a page that redraws its
  questions fold them again; `KDC.refold(ids)` refolds a doc's questions on its own mode switch. The Course page passes none and behaves as before.
- The Course page's refresh (helm-ui S9, docs/helm-board-ux-2026-10-26.md), to the helm council's `course.html`: the sky strip carries the doc's decisions as hand-drawn buoys on a dotted course line, each its tier's shape until answered, then the flag's; a contents column on the left lists every section in the doc's order with each decision under its section (`s-<slug>` ids on the headings), behind a toggle under 1100 px and absent when the page is framed (`?embed=1`, the board's step 2: no strip, no contents column); the 110-word intro is one line under the doc's head (the decisions, what is open, the next open one) and a `?` sheet with the rest and the keys; `Status:`, `Verdict:`, `Gate:` and `Routed:` lines are each their own row, never one run-on paragraph, the row's leading word in its state's tone (Status by keel's words, Verdict by the sounding's), and a labelled line among them (`Approved to build:`, `Revised after …:`) a row under its own label, never cut inside its bracket, unless the row before it ends mid-sentence; a local file link (absolute, or relative to the doc) is its text with its path in a title, a token-protected POST route on memo serve's page opens its `vscode://file` target from the server (Simple Browser blocks direct protocol navigation) and the GitHub address on the spacesheep page and `keel build`'s, or no link where none holds; a wrapped row keeps its continuation; while a sheet is open no key reaches a decision behind it and the bar hides — never the raw `[x](/path)`; a figure fills the reading column; the theme button and `?` key. The page is built on the foundation's tokens, unlayered (a fallback palette of those it names, light and dark, where `ui/` will not read), and the spacesheep skin's colours are the tokens' (look D1): the Save and focus in the flag's blue. PAGE_FMT 13 redeploys live pages. `tests/course.sh`: G7 (every decision's buoy and the next open one on the first screen) at 1440 and in a true 390 frame, both themes, the text's contrast read off the page, the contents, the toggle, the sheet, the links per surface.
- The no-pick hold on the lookout's Save road (rabbit-holes S5, D4-B): `keel lookout` folds and classifies each
  page Save's pick (`fold_page_saves`, `item_pick`) before seeding; on `none` it cards a reopen once and seeds
  nothing, and on a pick it hands the Save to `pickup seed --save`, which `keel held` (`--save` or an unstarted
  `Seed:` commit's `.save`) folds onto `--ref` (respecting `keel/owner-viewers` and refusing `--save` to unattended
  callers). A Save whose answers the fold keeps out (git changed them after the page's commit) is carded as kept
  out, never read as git's own answer's pick.
- `sheep_gate.py` folds sessionpipe's safe session ids to lower case before hashing a denial marker: ids such as `ABC` and `abc` share facts on case-insensitive filesystems and now share the privacy fence on every host. Replay regressions cover both case directions and every supported harness id field at Stop and SessionEnd, with a shared transcript even on case-sensitive filesystems.
- `sheep` writes Antigravity's gated `sessionpipe` entries with `"timeout": 15` (Claude Code's and Codex's stay at 5):
  Antigravity reads a killed hook as a tool denial, so a slow `sessionpipe` on a loaded host otherwise denies every tool
  call of a build (vendor-road-fixes, 2026-11-06).

- The hold and the pick class after #504's review rounds (rabbit-holes S3): a doc in no commit stays could-not-tell
  (exit 4), so a brief must name a doc the repo holds; the hold follows a `git mv` of the doc, reads branches and remote
  branches only (never `refs/archive` or the stash), and lets the newer release in a worktree the brief names beat the
  ref's stale hold; an answer that is one option's text ("merge", "yes, merge") picks it, a question of it ("Merge?")
  picks nothing, and "recommended and no" or "recommended but overkill" read as none; `status --json`'s `held` agrees
  with `keel held` where a builder deleted the options; the could-not-tell notes name a ref by its commit; and after the finish review, a worktree that merged the ref's no-pick
  in leaves the ref's hold standing until the owner answers there, and a no-pick fast-forwarded in gets intake's reopen on `keel pull`'s "nothing new" road.
- A Codex build's session no longer reads as idle for want of turns: before a tool runs, sheep_gate also sends
  a prompt-free tier-0 activity signal through sessionpipe 0.5.0's `UserPromptSubmit` mapping, under the
  event's own session and turn id — at most once a minute per session, only with a turn id, never after a
  tool. Permission telemetry is dropped for the Codex runs wharf-runs starts (`PLAN_HARNESS=codex`, every
  one `--approve-for-me`); every other permission hook is untouched. Every privacy check runs before either.
  The receiver's reading of it is unverified (`docs/sheep-codex-activity-upstream-2026-11-04.md`).

- Source in a decision keeps its own theme ink and wash when an option is picked or the question is focused, so the selected row's flag text colour cannot make inline or fenced code unreadable. The decision render case covers both themes and both states.
- A reply that hands the owner a doc no longer closes on WAITING FOR NOTHING: the Stop lint blocks it, as it does a Do this now block or a ⚠ stop, and asks for the WAITING FOR YOU line, because a handed doc waits on the owner's reading or answers, D-items or none (the owner, 2026-11-01). `hands_doc` in `bin/keel` is the reader, by the hand-over line's own shape: a link to github or to a file inside prose is no hand-over, a dated doc's file link alone on its line (all `keel line` prints for a new doc on a branch not pushed yet) is one. A WAITING FOR YOU line over a handed doc is no longer sent to another closing line. A skippered run is told to relay the doc in the same block, and that relay is the only ending it hears; a turn that owes a skill's line, a landed digest, keeps that finding. Such a branch now waits for the owner before autofinish lands it, as after any WAITING FOR YOU reply (`reply_veto`).
- `sheep_gate.py` remembers a verified privacy drop and drops that session's later gated events, including Stop, Interrupt, SessionEnd and Codex's synthetic activity signal, across sessionpipe instances and scope flag changes. B (the owner, 2026-11-04): an unreadable policy drops only the current event and leaves no marker; the next event is judged afresh, accepting cursor replay during that interval. Existing markers are checked before policy evaluation; an owner-writable store is repaired only when recording a denial, and a store that does not exist yet reads as no marker. A root named only as the start of a longer name (`know.`, `know-wt/…`) still drops that event, as before, with no lasting marker. Marker ids match sessionpipe's UTF-16 spelling and truncation, and relative XDG state paths use the home fallback. The stand-in sender uses JavaScript's own identity rules and covers policy recovery, open → confidential → open, scope changes, Unicode aliases and a read-only store restored before the later Stop. Not closed: sessionpipe's daemon resume and waiter roads (no hook between), forks or copied transcripts, already queued Stop jobs, ungated Codex `notify`, a hook killed before recording its decision, failed store writes and state moved without its markers (the hook's header).
- `keel lint` refuses an open D-item asking to land, launch or finish a build's own branch in a build digest (its heading says so, or a worker wrote it) or in a dispatched run's doc. Outside a digest only "this branch", or the branch's topic landed, merged or finished, counts. Product-launch decisions and attended design docs keep their existing rules.
- The principal rule's incomplete check judges the arms' rows only: a reviewer that timed out, or the parent's refused
  finding, no longer reads as an arm that did not answer; the last examine's row still does (the finish review).
- `paste-paths --stop-hook` blocks once a reply that lists later work ("Notes for later:", "Left for later:", "For a follow-up session:") without naming where it went — TODO.md, `/todo`, a hand-off, the bulletin, a docs/ file, the PR body or the queue: nobody reads a closed session's chat (the owner, 2026-11-02). A done or under-way list, a sentence, and a fenced one pass.
- The decision component (helm-ui S8, docs/helm-board-ux-2026-10-26.md): `decision_html(item, ctx)`, `decision_css()` and `decision_js()` (`ui/decision.css`, `ui/decision.js`, the helm council's round-6 component), and the Course page draws every decision through them, its ids, anchors and Save unchanged (`card-D<n>` with `data-ss-id`, a hidden `ans-D<n>` box Save, Copy and the draft read, `chip-`, `take-`, `reset-`). A decision shows its tier as a hand-drawn buoy and the words (safe, irreversible, held with its class, or yours: reopened, no pick, conditional, unmarked, pre-filled — dnd_held's words, fail-closed), the recommended flag beside its letter, short options side by side, and the owner's own words as the last row, exclusive with a letter: one answer per question, so an answer like `B - why` now shows as words, not a letter with words. A one-way pick (irreversible or held) asks for its confirm inline. The keys: ↓ ↑ walk the rows of a question's buttons before the next question, ← → across, J K question to question, Return chooses and confirms, R the recommended (refused for anything not a plain pick), A–F direct, Esc, ⌘↩ saves. Accept all takes only the safe one-letter picks, then offers the irreversible ones behind one confirm; held, conditional and unmarked stay the owner's (actions D1, the owner's C; it narrows the 2026-10-04 "one click to agree with everything"). A mode switch shows what ask, auto (helm's default), dnd and yolo would take, folding those decisions to two lines; yolo as keel yolo runs it, an unmarked pick taken and nothing at all while an open decision is reopened, conditional or has no pick; it is this browser's, per doc, and changes no run's mode. A doc in no checkout is tiered held · physical, as `yolo --dnd` holds it; the spacesheep page reads the primary's contract and redeploys when its physical line changes. A recommendation reads as a letter as yolo reads one (`B,`, `B.`, `**B**`). The arrows are the page's when nothing is ringed in view or past the last row, a waiting confirm goes when the ring leaves its option, and a key typed into a contenteditable is typing. `tests/decision.sh` has a case per key, per exclusive pick, the guard and the modes, and diffs one item drawn by the seam and by the page.
- The pick class (rabbit-holes S3, docs/rabbit-holes-2026-11-02.md D3-A): `pick_of` reads an answer as `letter`,
  `recommended` or `none` against its listed options — `parse` and `status --json` (`picks`, `held`) carry it,
  `pull` prints it per changed answer, `lint --strict` warns on a `none`. Intake (`pull`, every Save's `merge`)
  writes `> **Reopened.** no listed option picked` under a `none`; that reopen binds while the box picks nothing,
  so a builder's `Revised.` or `Applied.` releases nothing. `keel held` (a brief's `Steps:` lines and `keel step`
  calls, or a doc's steps) exits 3 while a step's `after:` names such an item, read from git along the branch's first
  parents: the owner's commit that changes the Answer, intake's `> **Picked.**` under a later answer that names an
  option (a Save a session commits), or a fresh architect's design pass (`> **Design pass.**`, its commit carrying
  `Design-pass: <doc> D<n>`) releases it; a builder's reply, a merge, a relay or keel yolo's take does not. tests/picks.sh.
  Its landing review's fixes: a letter the answer refuses beside the one it picks ("A over B", "Let's do B, not C")
  no longer hides or replaces the pick; "Recommended, with a test too" and a lone lowercase letter are picks; a
  go-ahead that names the owner's own option ("Go with the rented VM I already have") is `none`; a commit GitHub made is the owner's only
  without an agent trailer; `status --json`'s `held` agrees with `keel held` under a box a builder rewrote; the walk
  reads every version through one `git cat-file --batch`; a brief's absolute doc path resolves against this repo's
  checkouts or its folder name, never by a cut at `/docs/`. Its review loop's: a letter refused by the words after
  it ("C is too complex", "A and B are both wrong", "B — no, a cron job") or in a list the answer says "both" of is no
  pick; a recommendation that refuses every option is `none`; a chat relay needs a name, its comma and a date; an
  emptied box keeps the hold. `AGENT_TRAILER_RE` counts Codex and Antigravity commits as agents' (lighthouse's vendor trailers), for
  every reader that shares it: stand's voids, `keel_dates`' first answer and the round reader's owner edits too.
  Its second landing review's: the class errs to no pick — a pick is a chat tap (`Taken in chat (…): B — …`, by
  construction, whatever its label: a chip reading "no extra round" read `none`), a leading letter followed by a
  separator or words said of a pick, an option's opening words, a choice verb before a letter, the recommendation
  bare or taken by a verb ("Go with the recommendation", "I agree"), a delegation ("your call"), a bare go-ahead or
  a chat relay, and anything else (a question, a doubt, "I hate A") is `none`; `keel held` exits 4, "could not tell",
  for a named step it cannot judge (a doc that does not parse, another repo's, absent, or without the step), where it
  said "not held"; a `> **Design pass.**` line ends the git hold (curation drops the trailer); with the overlay's
  `keel/owner-viewers` set (the names the owner saves a page under), a plumbed Save under any other name releases
  nothing and intake writes no `Picked.` for it — unset, every plumbed Save is the owner's, as before; a doc named by
  another worktree's path is judged at its HEAD too, where that HEAD is not already in the ref; `cat-file`'s output is
  read by each object's size; `lint --strict` says whether a `none` met intake and is quiet once it was dealt with.
  Its review loop's: a pick the answer withdraws, questions or doubts in its first clause ("B — maybe", "A, really?",
  "B; no", "Go with B. Actually, scrap that"), a combination ("A and B", "B+C"), an option's words followed by words
  about them ("rent a cloud VM sounds expensive") and a delegation beside the owner's own option ("Your call — but a
  cron job") are `none`; intake's reopen binds until a `Picked.` or a `Design pass.` follows it, whatever the box holds;
  an owner's commit made while the doc did not parse starts the hold at the next version that does. Round 2: one
  withdrawal test guards every road, the recommendation's and the go-ahead's included ("recommended?", "Yes?"); a
  combination is `none` on every road; `keel pull` and a page pull write no `Picked.` for an answer someone other than
  the owner gave (the pulled commits' trailers, each Save's viewer); a failed `git log` is could not tell; another
  worktree's HEAD is judged only where it holds the ref's last change to the doc. Round 3: a doc or a step absent at
  the ref (a seed whose design doc lives on its own branch) is judged at the tip of every line that touched it (`doc_tips`);
  the withdrawal test also reads a but-clause, an aside and another letter chosen after the pick, and guards the relay
  and `Delegated in chat` roads; a removed worktree's path is the repo's; a `keel step` quoted from a thread is no step;
  the last commit in a pull's range that changed an answer decides who gave it.
  The D5 run's three rounds: the but-clause rule and a condition list in the withdrawal test, the owner's boxes in a
  version that does not parse read as the owner's (`gap_answers`), `released_picks` credits the owner only with the
  owner's own answer (`answer_others`), and the fence mask is the core's CommonMark reading. The landing review: the
  gap's boxes are matched by the item's title, never as one set across boxes (a builder's renumbering that set the
  no-pick box to another box's words released the hold), and another worktree's newer version that does not read is
  could not tell even where the ref reads clean.

- `keel lint --strict` judges a principal doc's Receipt (the principal tier's S4, G2): a doc whose `Written by` names
  `principal-architect`, or holds `principal` as an item of its own in its parenthesis, dated 2026-11-03 or later. No `## Receipt`, no
  `Completion: **<state>**` line, or anything but `incomplete` beside an arm's row that says refused, failed, timed
  out or capped is an error; under three arms (bar reviewers, the parent and examine's rows) and a disagreement settled by none of
  source, probe or judgement, or by an unflagged judgement, warn. An earlier examine round's row and the parent's
  row count as no arm. `principal-architect` joins the architects the
  pre-fill and kind rules read.
- `sheep_gate.py` reads the council's marker from the core's `common.COUNCIL_MARKER`; its own `.council-run` stands
  only where no core is found, and the suite checks the two agree (the isolation design's S3).
- The shared foundation (helm-ui S10, docs/helm-board-ux-2026-10-26.md): `ui/` holds the helm council's round-6 tokens, drawings and fx layer, and keel serves them — inlined into every Course page under `@layer foundation`, so the page's own CSS wins every normal rule both set and its look stays as it was until S9. What reaches it meanwhile: the tokens' base rules the page never set (antialiased text, `text-rendering`, `-webkit-text-size-adjust`, a link's underline thickness, offset and focus ring in the flag's blue, `color-scheme`, so scrollbars and fields follow the theme), and the reduced-motion rule's `!important`, which an important declaration in a layer keeps over the page, so its pop-up's and bar buttons' transitions stop under reduced motion; the page now carries `data-theme` (theme.js). helm's board takes the foundation through `foundation_head()`, `foundation_css()` and `foundation_js()` from S3. `theme.js` sets `data-theme` before first paint (`?theme=`, a stored `helm-theme`, else the system's, followed while nothing chose; a host's own stands). From the prototype, fx.js stands without decision.js (`FX.on`, handed to `DC.on` when decision.js loaded first) and keeps `helm-fx-shipped`; art.js marks a drawing `role="presentation"` or, titled, `role="img"`, never by the accessibility prefix the publish gate's word list refuses. `keel ui check` is the step's check; `tests/ui.sh` runs it beside the cases for each road.
- `sheep_gate.py` sends no event of a council arm (wharf's `bin/council`): its hook's `REGATTA_COUNCIL_ARM`,
  or a folder under a run dir its `.council-run` marks (the council's landing review, 2026-10-28).
- A lookout card's age, `held by session …, seen Nm ago` in `pull --plumb` and the stand sweep's line read `0m ago`, never `-1m ago`, and a claimed seed waits no extra pass, when this clock stepped back or another host's runs ahead.
- Routed comments S6, notes (judge section 4): `keel routed notes` reads sextant's `sparks acts` (a fresh `status: new` note of the ideas pool, an open promise of the owner's in a meeting note's `## Promises`), drops a fenced source's notes before any batch (one `fenced` row each, never asked again), holds a held verb by the rules, judges the rest with the same `keel.comment` call, one a source, and cards every act on `lookout --status` and helm's board, naming the note's folder, day and a promise's line, never its words or its file name. T2 only: a note's `by:` and git author are not the owner, `## Asks` is never read. `notes go <id>` (refused unattended) is the owner's yes in chat, a `pickup seed` in the note's repo after a fresh read, the card's age and the repo's fence are asked again; `notes dismiss <id>` drops a card; both honour `--dry-run` and write under the lookout's lock. A card closes when its note leaves the read and reopens if it comes back; only `dismissed` and `seeded` end one, and only a read that answered a list closes anything (a failed read, or a Mac sparks does not read the notes on, closes nothing). The fence: an unreadable registry reads nothing, a guarded source or a confidential scope's repo never reaches the call. The lookout's pass runs it after its pages (a dry pass judges nothing); routed.jsonl's `event: note, source: note` rows are G5's measure and `routed status` counts them (`--json`: `{"docs", "notes"}`).
- Tables on a doc's page take a layout from their text: one too wide for the column but of short cells breaks out
  of it (up to 64rem, centred); one of three columns or more whose cells are paragraphs, or whose
  columns together run past about 260 characters, reads as records, the first
  cell a record's title and every other cell behind its column's name (a cell's `data-label`). On a phone a wide
  table is records too. A row's note still anchors to its row, its marker inside the record. Only a
  table at the page's top level breaks out, never one in a card. Two-column tables, and a table without a head or
  without a body, stay as they were.
- A course page's local file links open (Evolve S2): `inline()` made only `http(s)` links clickable, so every
  file link a doc hands the owner, an absolute path by the rule, showed as `[x](/path)` text; `local_href()`
  gives each its repo's GitHub blob — the checkout's branch when its blob differs from main's (a line anchor
  written on a branch holds), else the repo's own main (workflow.json's), else the branch —, the same path
  under this Mac's projects root when another Mac's home wrote it, and leaves a file no origin holds as text.
  Cached per path and folder for five minutes, one batched `cat-file` a file, each git call under 5 s, so a
  doc set renders inside the Stop hook's sheep budget. `local_candidates()` is the path rule `evolve probes`
  reads too.
- Routed comments S5, after landing: a routed doc whose `Routed:` line `main` holds is read under `main`'s key on
  every host, its page from the line where no pin is (the branch's pin first, until a deploy on main adopts it).
  No run holds a landed doc: an owner's T1 ask, and an answer committed on `main` to a doc routed within 14 days,
  take rule 3 off `main` — a claim, a pass, `pickup seed` with no `--beside` (refused while local `main` lacks the
  doc as origin has it), `dispatch`, the `routed into` mark; the brief says it is off main, named for the doc. A
  commit on `main` carrying a session's trailer came with a landing and answers nothing; a landed doc's first pass
  is the baseline of its commits; a Save on a landed doc is carded, never a seed `--beside main` (no pass raises
  one there yet: TODO.md [routed-s4] (h)). An ask on `main` takes the landed road only on a doc routed within 14 days. A
  question, or new words in a conversation, on a landed doc hails this Mac's standing skipper (a
  narrowest scope's skipper first, an umbrella's last, none on a torn registry; helm's asklib's `standing_skipper`),
  `--when idle`; with none here, the card as before.
  TODO.md [routed-s4]: a `stop` stops only the run that replied `starting:` (a queued run or one begun after it is
  another, left running, carded — a resumed run is still the one); an offer still open on the page goes into a T1 seed's `--routing`; in a repo
  that is not `physical: none` the `would start` mark names the skipper and invites no `go`; a dry pass spends no
  `keel.comment` call; `keel routed bench` makes one call for every writer.
- The third wait, narrowed (the finish review, 2026-10-30): a WAITING FOR YOU line that opens with a nothing
  phrase but asks after it ("nothing pending; merge the PR", "…waits for your merge", "…beyond the pick")
  stays an ask and is still relayed in a skippered run; WAITING FOR NOTHING also blocks on an imperative, a
  manual step, a slash command, a Do this now block or a ⚠ stop. A skippered run's nothing-owed WAITING line
  goes to WAITING FOR NOTHING and is not relayed.
- `mark_findings`: the Stop lint blocks a closing line with no mark or the wrong one, naming its kind's; every
  line the lint suggests carries its mark.

- The Stop lint's third wait (2026-10-29): a WAITING FOR YOU line that says nothing is owed, left or needed
  (`NOTHING_OWED`, unless a qualifier keeps an ask) is blocked and pointed at WAITING FOR NOTHING; a WAITING
  FOR NOTHING line that asks is blocked toward WAITING FOR YOU; the nothing-to-do block names both quiet lines.
  "the answer is above" reads as a noun on these two paths only (`_NOUN_USE`).
- Routed comments S4, the tiers and the start path: an owner's new words in a thread are judged — the rules
  first, then one `keel.comment` call a page for the free text (a confidential scope's repo never reaches it) —
  and the lookout acts on the tier. T1 (a plain act, an unshared page, `physical: none`) is a `request` event:
  a live run here is hailed `--when idle` under a claim naming it; with none in sight, a claim, a pass, a seed
  off the tip whose brief quotes the thread, `dispatch`, and only then a `routed into` mark; a refusal posts
  `not started` once and is tried again each pass. T2 (held or unclear) posts one `would start` mark and one
  card; `go` under it takes the T1 road, `no` posts `closed by`. The owner's `stop` under a run's `starting:`
  reply ends it by `harness stop` on its host (`dispatch --cancel` while queued). A `go` stays owed at the gate
  until its start's mark. `keel routed bench` runs the evidence's ten comments (`bench/comments.jsonl`; 9 of 10
  on Sonnet 5.5, one call, $0.019 ($0.00035 effective)). The lookout's start runs `dispatch` in the doc's repo.
  Its landing review: a request's hail names the doc alone (hail refused a thread id in `--about`), the text
  fallback is never tiered (it carries no address, so every comment read as the owner's), `harness stop`'s
  exit 2 settles in a card, a `no` under an offer is `no` whatever it names, and a brief's `Steps:` line reads
  the owner's words, never the quoted anchor.
- paste-paths says "skipper" for the session role (helm-vocabulary H2, 2026-10-29): `skipper_findings`, the
  ask finding's "a skipper (this Mac's standing one, skipper · <host>)" and "a skipper (DISPATCH_SKIPPER)", the
  `paste-paths: skipper:` error line.

- The lookout runs `pickup seed --beside` in the doc's repo, never the pass's cwd: a pass started inside a
  confidential scope no longer meets pickup's `confined_refusal` (confidential-reach S5). Routed S3's fix round 3.
- Routed comments S3's last review: a claim takes over only from a holder whose lease had died when it was
  posted (a lease chain), so a two-host race has one winner on every pass; a Save's doc is read from the newer
  tip, as its event is.
- Routed comments S3's second landing review: a session's push no host here accounts for is `unseen`, a quiet
  gate that never marks the event another host's, so an ended session's push holds the branch only until it is
  2 h old and the owner's answer is then rule 3's (it was settled `skipped`); both trailer forms count, the
  checkpoint's 8 characters and a session URL's `session_…`, which a run on the branch spans when its record
  says so. A pass logs a row again when its card or the host rule's clocks change, so a quiet gate's late card
  reaches the board and `elsewhere_since` survives a gated-to-gated change; a quiet gate's clock restarts after
  another row. Rule 3 never seeds off a seed no session started; a dead claim leaves the mark before it judged;
  this host's aged claim never beats another host's live one; claims are posted through the pass and read back
  after one wait; the 2 h guard's card says whether the started seed holds the answer; Save events read the
  newer of origin's tip and the local branch; the talk brief stamps no held steps.
- Routed comments S3's landing review: a checkpoint pushed to the branch within 2 h by a session no host
  here reads is a run elsewhere (the build host has no road to the laptop); a `claiming` mark holds the
  gate only while its lease lives and no session replied under it; the host rule's gated rows are no card
  until 2 h; a queued, unplaced entry is a run coming; one key per routed page, so a seed's page raises no
  second event on the old branch; the routed gate's refusal of a seed is retried; the `save:` waiver names
  its page; the run's brief says how a seed lands (`Seeded-From:`). `peer_live` and `branch_host` are gone.
- Routed comments, S3 (the host rule, docs/routed-comments-2026-10-26.md): the lookout acts on a branch where
  its run is — a live session harness names here, or the queue's `running_on` — and leaves one whose run is
  elsewhere (the queue, a session on another host, `pickup move`'s marker) to that host, a card after 2 h;
  with no run in sight it claims (a `claiming` mark on the event's threads, read back after 10 s; the lease:
  a claim naming a run first, then the earliest, then the lower id; a bare claim dies after 15 min), waits
  one pass and starts `pickup seed --beside <branch>` and `dispatch`, never writing the branch and never
  `--on`. The Save drain and the redeploy run on every host. A seed's gate refuses where no key reads the
  page; `sheep threads` and a dry pass write no pin; the page a pin gave up is read for an owner's thread.
  `lookout_release` and `released_brief` are gone: a refused start leaves nothing on the branch.
- The keel skill's `seeded` path: a full host queues the step (dispatch-queue S3), so the session ends on
  dispatch's closing line with nothing to relay; paste-paths' suite proves that line passes the Stop
  lint as the pending kind.
- `KEEL_BRIEF_DAY` (YYYY-MM-DD) pins the day the run brief's title carries, for suites that cross midnight.
- Codex and Antigravity sessions reach spacesheep through the same privacy gate as Claude Code's:
  `sheep gate` writes sessionpipe's entries, gated, into Codex's `hooks.json` and Antigravity's
  `config/hooks.json` beside Orca's, seeded from Claude Code's command (no
  `sessionpipe install --codex` and its ungated window). `sheep_gate.py` reads Antigravity's
  `workspacePaths` and always answers it with JSON (`{}` when it sends nothing: silence there is a deny).
  `check` counts both files and notes Codex entries not yet trusted in `codex` → /hooks;
  `forget-private` forgets a private session by its harness.
- Every command keel prints for a session to run names keel by its module path (`keel_cmd()`), never
  `memo`, which no PATH holds: `keel line`'s listener hint said `memo sheep wait`, and the session got
  exit 127 (peer-manager-relay, 2026-10-26). The same goes for `sheep pull`, `serve` and `pull` in the
  page-state, stale-page and wait messages. The wait's own lines and usage read `keel sheep`.
- The listen reminder (paste-paths' `skipper_findings`) counts a skipper's live runs on peer Macs too,
  through helm's `asklib.peer_runs` (one ssh a peer, cached 10 minutes for every session here). A laptop
  skipper of a build-box run with a plan page is told to start `ask listen`, as one of a local run is.
- The hand-over line carries both spacesheep links: first the page at the local mirror (`course` with
  D-items, `local` without), last the same page on spacesheep.dev as `space` (the owner, 2026-10-26). With
  no local address `course` is the internet page and stands for `space`. The Stop hooks never read the
  mirror to say what is owed; they refuse `course` and `local` together, a `local` link on the internet and
  a `space` link at localhost, and pass a dead localhost link beside the doc's `space`.
- Mermaid is drawn at build time, not in the reader's browser: a page with a diagram no longer inlines
  mermaid.min.js (3.3 MB of a 3.66 MB page, which would not open through the local mirror, 2026-10-26).
  Each fence is drawn under headless Chrome in Mermaid's light and dark themes with SVG text labels,
  passed through `safe_svg`, and shown as two data: `<img>`s, the CSS picking the theme's one; the
  pictures are cached per diagram in the keel cache's `mermaid-svg/`, so only a new diagram costs a
  browser run (about 4 s). A fence Mermaid cannot parse, or whose labels need HTML, is cached as such
  and shows its source; without Chrome or the pinned build, or for 10 minutes after a browser run that
  returned nothing (`mermaid-svg/render.failed`), every fence does. `keel render`'s PNGs are unchanged.
  A page that went up with a fence as source for such a passing reason (no Chrome, another keel drawing,
  the hook's time spent) is redeployed once drawing can work again (the pin's `mmd_missed`); the hook
  draws only within its own budget, `keel serve`'s startup check draws nothing, and the pages already
  up are redeployed without the library (PAGE_FMT 9).
- Copy browser link: a doc's spacesheep page, opened through the local mirror (a VS Code tab), shows one
  more button that copies the page's address on the site, for a browser where the site's passkey signs.
  Hidden on spacesheep and the phone. The address travels in base64 past the mirror's rewrite; a page
  deployed for the first time has none yet and is redeployed once with it (PAGE_FMT 10, the pin's
  `link_shown`). Where the tab refuses the copy, the status pop-up opens with the address to copy by hand.
- Routed comments, S2's landing review: a `stopped` mark keeps its thread owed; `keel routed check|line
  --routing` refuses an unattended caller; `lookout_release` unroutes only a `Routed:` line its own brief
  wrote, never an earlier routing's.
- Routed comments, S2 (docs/routed-comments-2026-10-26.md): a doc routed for work keeps being read after
  its run starts and after it lands. `keel routed line` (pickup's call) writes a `Routed: <ISO time> ·
  page <space id> · <branch>` line under the doc's `Status:` in the routing commit itself, and `--drop`
  takes it out again (`lookout_release` passes `pickup brief --unroute`). `sheep threads`, `sheep reply`
  and `sheep pull` (`--plumb` too) read the page from the pin, else from that line, so a host that never
  deployed the page reads it. `comment_threads` keeps `owner` (the comment's `author_email` against the
  address of a reply this tool posted, else the overlay's new `keel/owner-email`; the address is never
  kept), `own` (`via == "claude"` or an id in the pin's `sent`) and `shared` (more than one account on the
  page). A mark counts only as this tool's own: one typed by anyone else counts for nothing; a pull's
  marks now go into `sent`. `talking` is derived from the page too: our non-mark reply under an untaken
  thread. Seven marks (ROUTED_MARKS), three of them taken (`routed into`, `closed by`, `settled by`);
  `keel routed mark` posts one. The gate, `keel routed check <doc>` (exit 3), holds new work while an act
  thread is unreflected, an owner thread unjudged (judged on the spot: rules first, then the
  `keel.comment` gate row; with the row absent or off, held) or a Save the doc lacks; `pickup seed`
  runs it. `keel settle <doc> <id|Dn> --why` (attended only, exit 3 under `CLAUDE_UNATTENDED`) posts the
  settled mark and writes `> **Settled.**` into the doc. `keel routed status` reads this host's
  routed.jsonl. The lookout reads every routed page for 14 days on every host (about 5 s a pass for the
  `git log -G` over the repos), its first read counting each open thread new; a host with no key gets
  one card. `not_owners_answer` excuses the routing commit (`Seed:`, `Brief:`, `Routed-By:`) and a
  review stamp.
- Routed comments, S2's finish review: the `Routed:` line's page wins over this host's pin of another
  page (a run's first checkpoint mirrored the doc to a second, empty one): the pin is pointed at the
  line's page and says which it left, and `sheep` deploys a routed doc to that page from the first
  checkpoint on. A host's first read of a routed page wakes only a talking thread
  the owner wrote in after our reply. `keel settle <doc> save:<seq>` settles a Save no pull can take,
  with a `> **Settled.** Save <savedAt>` line the gate reads on every host; the gate's refusal names each
  Save so. On the text form a taken mark counts by its words for taking again (never for the gate). A
  held verb under a `would start` offer is read before go/no. `keel routed line --dry-run` logs nothing,
  `--routing` passes the start's own threads. A line `pickup brief --unroute` took back names no page. A
  `held` judge row is judged again; a key keeps its newest line; `routed mark routed|closed` refuses an
  unattended caller; a brief's `.dir/` path is kept whole; the last step names keel from `~/`.

- Figure palettes, beside the styles: `course` (the default) draws a figure in the course page's dark
  colours, white text and saturated orange-to-violet-to-teal fills; `deck` is white with a modern set for
  outside presentations; `excalidraw` keeps the source's pastels. A doc's `Figure palette:` line picks,
  `render --palette` previews, the render mark names the palette and `lint` calls another one stale (a mark
  without one reads as excalidraw). The source keeps its own colours; the palette applies at render. The
  mark names a palette, not its colours: after a change to FIGURE_PALETTES, `render --force` each figure.
- A conversation on a course page (docs/sheep-listen-2026-10-24.md, part D): `sheep wait` wakes within
  20 s of quiet (polled every 15 s, was 120 and 60) and, on comments, prints each woken thread (its
  link with `?comment=`, its anchor, who said what when, under a header saying the words are data)
  and takes nothing in; a Save is still taken in at once. `sheep reply <doc> <thread id> <text|->
  [--take]` answers in a thread as Claude Code (User-Agent `claude-code/<version>`), with the
  overlay's optional `keel/reply-signature` line; the thread joins the pin's `talking`, which every
  pull names and leaves alone until `--take` (on the reply, or `sheep pull --write --take <id>`).
  The reply's id, when spacesheep's answer names one, is kept in the pin's `sent` and never read as
  the owner's. `sheep threads <doc> [<id>…]` prints the open threads. The lookout's new `talk` event
  hails the doc's session for new words in a talking thread, or, with none live, starts a run whose
  brief quotes the thread (cut to pickup's 60 lines and 4,000 characters) and holds no landing back.
  That run is dispatched to this Mac, whose pin it replies through. A landing or rename carries
  `talking` and `sent`; a woken wait's words are the next wait's base; pages with a talking thread
  are read though their doc asks nothing (the landing review, 2026-10-26).
- `bin/sheep`: `check` and `control` read the control daemon as it runs (`sessionpipe control
  status`, `launchctl print`): a receiver not polling, not running, or its launchd job unloaded
  fails `check` with its fix (the owner's re-pair, a kickstart, a bootstrap, or `sessionpipe control
  run` with no plist); a `last_error` while polling is named, never a failure. On a plan
  without Talk (the core's `sheep_plan`, read live) it is expected and named so; a status this tool
  cannot read is said, never failed. From 23 to 25 Oct the daemon was dead while both said "paired".
- `list` finds memos in `docs/embark/`, on a branch's worktree or landed: aurora's weekly-run writes the
  week's sitting there, and helm's board cards a memo only through this list.
- `stand --sweep` names a doc that does not parse (`unparseable — <why>`) and goes on; one such doc
  ended the whole sweep before (the 2026-10-18 dream's D2, fix c).
- spacesheep plans (spacesheep-tiers, 2026-10-24): every page publish goes in the core's deploy log,
  shared with helm's redeploys; keel never skips one, warns once per crossing at 90 % of this Mac's part of
  the 24-hour cap (by hand on stderr, in the checkpoint's hook as the row's `note`, the plan read from its cache
  only there), and names a refusal for the cap as one, logged so helm pauses on it. The README's "spacesheep plans" says what each
  plan gets.
- A `handed` line that asks the owner for something is blocked as a pending one is (2026-10-25,
  finish review).
- The Stop lint takes the core's `handed` closing kind where it takes a pending line (2026-10-25,
  yolo-launch review D1-B).
- A course page keeps its discussions (docs/sheep-threads-2026-10-24.md): `sheep pull --write`
  replies in each thread it takes or supersedes and no longer resolves it, so the thread and its
  marker stay on the page; a redeploy gives an edited line the id its comments name (the live page's
  ids, matched by row label and a difflib ratio of 0.6 or more), and a thread whose line is gone gets
  one `memo:` reply saying so; a renamed doc and a doc read from `main` after its branch landed deploy
  into the earlier page, whose pin then says `moved_to`. A doc headed `Supersedes:` gets a page of its
  own: that handover was built, reviewed three times and taken out (D3-A, 2026-10-25).
  list_comments' text form reads the `[pinned to block #<id>]` group line.
- The second landing review's fixes to the above (R1–R12, docs/sheep-threads-2026-10-24.md): a thread
  told its line is gone never moves to a neighbour, nor costs a read of the live page; a repeated line's
  copies keep their numbers; every reader counts a thread with this tool's taken-into reply as taken;
  an owner's reply under an open taken thread is taken in; `main` takes a branch's page only on proof
  from the page's own commit and the fork its pin recorded, worktree or not, and its own empty page
  gives way; the hook's budget covers every call.
- The third landing review's fixes (findings 3, 5-15): a thread not yet told its line is gone carries
  only to a block the deploy that dropped its line added; an inherited id is kept from the pin's
  `aliases` with no read of the live page, and a copy inserted above a commented line no longer takes its
  thread; `main`'s page gives way only once its comments read and its room is drained, and drops its own
  cursors when it does; on `main` a landed branch's page wins over a rename; a fork recorded before a
  fast-forward stays; a reply typed between a take's write and its commit is taken in; a pin with no
  `sha` reads cleanly; a timeout cut short by the hook's budget no longer marks the comments route failed.
- The finish review's fixes: a kept-open thread older than the last pull no longer overwrites a newer Save or
  GitHub edit; a resolved thread on a gone line no longer keeps the live read alive on every deploy; only a
  take's reply counts as the ack a later reply is judged against.
- Mermaid is fetched, not vendored: the repo keeps the version and sha256, and the first page with a
  diagram fetches `mermaid.min.js` from jsDelivr (else unpkg) into `~/Library/Caches/keel` (`~/.cache/keel`
  off a Mac), kept only when it matches the pin (`KEEL_CACHE_DIR`, `KEEL_MERMAID_URL`, `KEEL_MERMAID_FETCH=0`).
  A fetch gets 8 s for all sources together; one under way or failed holds every process off for 10 minutes; an HTTP error mid-body shows
  the source instead of a traceback; an unwritable cache still draws the page.
- `sheep` names its main checkout's copy in messages and reaches the account registry's login dirs
  (an Orca profile) besides the default ones (B14b, 2026-10-23); keel, paste-paths and doc_answers name
  module paths, never the overlay's shims.
- `bin/owed`, `hooks/sheep_gate.py` and `tests/owed.sh` are public (keel-held, 2026-10-23): the
  vaults whose `_secrets` stay closed come from the `lighthouse/vaults` key only, and `owed.sh` writes
  its own config dir, with a case for the key and one for the wider net without it.
- The joint test's two lookout findings (crosstalk S12, 2026-10-23), with its finish review's five
  (lookout-echo, 2026-10-23). The echo: an answer a Save's take-in wrote is no GitHub answer — its
  Save's own event hailed already, so the session's checkpoint of a Save it was hailed about raises
  no second hail. An answer counts as taken in when the pin's `sheep pull` mark (`applied`) holds it
  and the mark's new `applied_at` is no older than the doc's last change before the answer, so the
  same words re-typed after a re-ask are a person's while a code commit in between is no re-ask; a
  mark with no time, or a doc time git cannot read, never counts, and a pull stamps only the items
  it changed. A plumbed commit names
  the items it took in in a `Saved-Items:` trailer, and only those are the Save's: a hand-typed
  answer in the same commit still hails, whatever `Saved-By:` says. The miss: an answer is an event
  when the last pass did not see the item answered, so an item opened and answered between two
  passes, or before the first, is judged against the doc at the answer's parent; only answers newer
  than the arm time count, and an item written already answered is skipped (logged). A pass reads
  the docs open now or at the last pass and this Mac's pins on a `claude/*` branch deployed or seen
  within 14 days, so a doc whose only item opened and closed between passes is read too; the state
  keeps a record for every doc read, open items or none. A doc first met looks back over its
  branch's own commits since it forked from main (the last 30 only where no main line is there, and
  past them a card). A doc that does not read at the answer's parent is judged against the
  doc as it last read in the window: an item open at the last pass hails, and only an unseen item
  that state cannot account for is a card, never "came answered". An item still in asks but
  answered at the tip counts as gone, so a poll carrying stale asks never moves the record past the
  answer; an item written answered stays judged, so a hand answer after a reopen hails; the end
  card and a tip's card join under one id.
- Figures (diagram-tools, 2026-10-23; the Excalidraw evaluation's D1 and D2): `keel render <doc>` draws
  every ```` ```mermaid ```` fence to a PNG with the cached, pinned Mermaid under headless Chrome,
  offline, exits 1 on a fence that does not parse (naming its line) or a library off its pin, and never
  writes a PNG into a tracked folder. An Excalidraw source beside the doc (`docs/<stem>/<name>.excalidraw`)
  is drawn by `@excalidraw/utils` 0.1.5, fetched once into the cache and sha-pinned, to its `.svg`, marked
  with the source's sha256 and the style. Styles: soft (the default: Nunito, roughness 1, solid), clean,
  sketch; a doc picks one with `Figure style:`. The form and course page show a figure line's `.svg`,
  sanitised, as an `<img>` of a `data:` URI, so a browser runs nothing in it, fetches nothing and keeps
  its style inside; with no library. A figure link reads only the doc's own `docs/<stem>/`. `lint` fails
  a figure whose `.svg` is missing or stale, and any link the page would show as alt text. A deploy, the
  lookout's redeploy and `sheep check` count the figure folder's commits; `render --style` other than
  the doc's draws a preview PNG and leaves the `.svg`.
  The private `figure` skill draws one from Python; a session sees it once the overlay's skill links
  name `keel/figure`. The architect pair and the sounder render and look before the hand-over.

- The rest of the lookout's fixes before arming (crosstalk S11c, 2026-10-22; items 9–16 and 23–30 of
  `docs/lookout-s5-2026-10-22.md`): a brief whose run did not start is briefed again with its
  `Steps:` hold turned into a `Released:` line, so `keel landing` holds nothing for it; a run takes
  no `wip` step and none placed `in <repo>/<path>`, a component of the older layout is read by its
  own Action plan, one unreadable component no longer empties the set, and a dry pass previews a
  Save's run; the hail names the overlay `~/`-relative; a start's tools inherit no session id, job
  log, year, label or skipper, and a pass never excuses its caller's own lock; a missing core at the
  2 h guard is a gated card; a GitHub answer's brief names the answer's commit; a pass reads
  `lookout.jsonl` once and asks `harness list` once; a start on its way carries no card, a held local
  worktree is gated, a gated card is relogged daily, and a card whose branch only helm's mirror knows
  stays open; an exception after the starts are collected keeps a gated start's event. `keel
  lookout`'s help says a shared course page lets its viewers start runs (item 7: any Save, the page's
  access is the gate). Its finish review: a dispatch that timed out is held, not released (the peer
  may have the job); a release keeps an earlier run's steps held; a same-day brief of another doc is a
  card; a timeout is told without its command line; a placement is read after the agent's name only;
  a start drops dispatch's chain variables too.
- The scrub (2026-10-22): no name, host, repo or overlay path in code, tests, skill or docs. The
  owner's name signs answers and notes from `regatta/owner` (`Owner` without one); the guarded
  repos, the vaults and the knowledge repos come from the core's, lighthouse's and atlas's keys;
  `keel/machines`, `keel/course-site` and `keel/course-mcp` are new. Messages name the overlay's
  shims while there is one, else the module's tools. The form's labels and live regions use
  `title`, visually hidden text and `role="status"`. The suites run on a scratch config dir with
  synthetic fixtures; the mermaid bundle stays private, and a page without it shows the source.

- The course page's counter tallies decisions only (PAGE_FMT 8, 2026-10-22): the owner's notes and the
- The lookout's fixes before arming (crosstalk S11a, 2026-10-22; items 1–6, 17 and 18 of
  `docs/lookout-s5-2026-10-22.md`): the last gate before a start asks every host through `harness
  list --host all` — a live session on the branch on the other Mac is a card, a host that does not
  answer a card tried again; a gate that clears by itself (a tight week, no login free, a missing
  tool, the peer, a pickup refusal that passes) raises a `gated` card, not settled, so the answer
  gets its run once it clears, and a failed start no longer counts as a run on its branch; a start
  runs out of process (`keel lookout --start`, the next pass reads its result), so a pass returns in
  seconds; a nested set's component reads its steps in the entry (`<slug> D2` in an `after:`, the
  brief's `Steps:` naming the entry); `held_by` and the lookout's `held_branch` share checkpoint's
  rule (`holder`: a handed-over lock or the caller's own holds nobody out); a dry or disarmed pass
  runs every gate before its preview; the laptop leaves another host's GitHub answer to that host's
  lookout for the hail as for the run; a card drops from `--status` after 7 days or once its branch
  is gone, and `lookout.jsonl` keeps 30 days. From its finish review: a start collected as dispatched
  still holds its branch; `--start` takes only a request in the starts folder, runs this Mac's tools
  and refuses when disarmed; a run starts only on a `claude/*` branch.
- The skipper-modes landing review (2026-10-22): `status` gives `ask-mode` for a doc on a branch
  whose sent task is in mode `ask` — it never stands, by the sweep or by autofinish's rule D; `yolo
  --dnd` reads a repo with no `physical:` line as physical and holds every item, as held_slice and
  dispatch do.
- The course page's counter tallies decisions only (PAGE_FMT 8, 2026-10-22): the owner's notes and the
  feedback box are one `✎n` beside it, spelled out in its tooltip and for a screen reader;
  `· 1 note · feedback` read as open items.
- The status pill clears the count by a margin, not the bar's bare gap (PAGE_FMT 7, 2026-10-21).
- The lookout's run (crosstalk S5, 2026-10-22): with no live session on a doc whose answers are on
  its branch, `keel lookout` puts a brief on the branch (`pickup brief`) and starts one run
  (`dispatch`) — only when armed, an open session step's `after:` names an answered item, no session
  holds the worktree (`owner.json` under 2 h, not handed over), the repo says `physical: none` and
  `week_tight()` lets autofinish run; else a card. From the laptop dispatch's own Where default
  (no host named here), elsewhere `--on here`; the laptop leaves another host's GitHub answer to
  that host's lookout. The brief is fixed text: the overlay's `keel pull`, `checkin`, a reply under
  every changed hunk, `step … --stamp`, `checkin --done`, commit, the line `bin/ask` prints; never
  `/finish`, push, `gh` or `bin/pr`; its `Steps:` line holds the landing until the steps are done.
  A `dispatching` row before the brief keeps each answer to one start, after a failed dispatch too.
  `--status` lists the runs with dispatch's log line. Every Save is taken in (S3's D1, the owner,
  2026-10-21: "just record who made it"): the `keel/viewer` filter and `KEEL_VIEWER` are gone; each
  plumbed commit carries a `Saved-By:` trailer per viewer, `lookout.jsonl` a `saved_by` field, and
  the brief names who saved. A live session no hail reaches gets a card, never a run beside it.
  The finish review's fixes (2026-10-22): a step is a run's only when every `after:` is met (D-items
  answered, S-steps done) and it is a session's or this repo's `project` step, not blocked;
  `--arm` refuses an unattended caller; a viewer's name is one line, 40 characters, never a session
  id's shape; the brief names the tools as `~/…`; one run a branch within 2 h; a branch's own brief
  from today is never replaced; a missing peer in `bin/autofinish` is a card, not a dead pass. The
  landing review's (2026-10-22): a step is a run's only when its project, wherever it stands in the
  kind, names this repo and no `| human` part is on it; `--disarm` stays open to an unattended run;
  a viewer's name never carries a `-By:` trailer's shape; a run's brief from earlier today keeps
  its `Steps:` hold.
- `keel status`: a `taken` doc says whether it lands under the branch's mode now — `taken_by`,
  `mode`, `lands` beside the verdict (skipper-modes S3b: yolo lands any pick, dnd its own picks,
  default and ask none).
- Skipper modes (S1, S2; docs/skipper-modes-2026-10-21.md, D1: "A, and --yolo goes all the way"):
  `keel yolo` takes every bare pick, `Reversible: no` and unmarked items included, stopping (exit 3,
  nothing written) only at an item with no pick, a conditional or a reopened one; `--dnd` takes the
  same picks as `Taken unattended (<owner>'s dnd, <date>)` except D1-A's held classes (`DND_HOLDS`:
  money in an option, a repo not `physical: none`, a deletion or public publish, a third party's
  answer; and no pick, conditional, unmarked, reopened), printing each as `held Dn` (exit 4).
  `YOLO_ANSWER_RE` reads `yolo|dnd`. The stand sweep skips a branch whose sent task is in mode `ask`.
- The lookout (crosstalk S3, 2026-10-21): `keel lookout` — one pass over the docs helm's ask poll
  lists with open items. Events: a Save the doc lacks (the laptop's pins; drained every pass for
  those docs only, the 14-day drain stays at 6 h), an item answered on origin by a commit that is
  not stand's, yolo's, a dispatched run's or the lookout's own, new comments on the page. A `sheep
  wait` holding the page's lock (read, never taken) leaves the doc alone; the Save goes onto the
  branch by plumbing first; the session — the worktree's owner, the newest `Claude-Session`
  trailer, the run record, then its skipper, live by `harness status` — is hailed with a pointer
  when idle, waited for when working; with none, `would dispatch` and a card (S5 fills the
  dispatch). A host other than the laptop acts on its own branches
  and cards another host's pushed within 2 h. The laptop redeploys a page origin moved past.
  `lookout.jsonl` remembers each event once. Disarmed until `--arm`; `--if-due`, `--dry-run`,
  `--status`. `keel checkin` writes ` · crew: <who> since|done <date>` on the Status line; `lint`
  and `status --stamp` read it. `keel sheep pull --write --plumb` takes a page's Saves onto a branch
  no checkout here has out.
  The landing review (2026-10-21) fixed: hail's indented `--json` record read whole (every delivered
  hail had read as unreachable); a working session is waited for before any plumbing; an answer under
  a held `sheep wait` waits instead of settling; three spacesheep failures in a row end a pass's pages;
  a Save's items are the ones the doc lacks; Save ids carry the space; an unnamed Save is not the
  owner's; the hail names the overlay's `keel`; no state written without `asks.json`; `--plumb` takes
  `--write` and `claude/*` branches only; `checkin --date` is checked.
- `sheep_gate` drops a confidential scope's sessions (knowledge-layers S1, 2026-10-21): a cwd, a
  transcript folder or an event text under the checkout of a repo whose scope is flagged
  `"confidential": true` sends nothing to sessionpipe, through the core's `confidential_roots()`;
  no registry, PRIVATE_REPOS alone as before; a registry that does not read, or a core that does not
  import beside one, drops every event. Also dropped: a folder holding a confidential repo, and an
  event naming one's slug folder under any login dir. `private_part` names a confidential repo by
  its folder, so `never_mirrored` and helm's `guarded()` keep it in; `never_mirrored` mirrors
  nothing while the scopes do not read. Its cases: `tests/sheep_gate.sh`.
- The course page after the owner's test page (PAGE_FMT 6, 2026-10-20): the orange toned down to what
  the reader acts on — the Save, focus, a picked option, links, the state while sending — with
  labels, the arrows and the capsule back to spacesheep's neutrals and card edges a faint warm line (D1: "too loud");
  the status as spacesheep's live pill, sized to its word after the count, so no state sits
  off-centre (D4); its sentence pops up inside the bar's width.
- The course page on spacesheep (PAGE_FMT 5, 2026-10-20): spacesheep's neutrals with every
  control the course owns in fire orange, never purple; the footer a pill-buttoned capsule that
  stops 84 px short of the right edge, clear of the viewer's mic and comment buttons; the status a
  word with its sentence in a pop-up; the count and ↑ ↓ take in the notes and the feedback; ↓ no
  longer re-picks the card it just landed on under the viewer's header inset, and the bar sits
  above spacesheep's comment pins, which took its clicks; and a receipt — a
  pull that takes the page's Save says Taken on every open tab (live_push) and in the next deploy.
- Carried from the overlay (the wharf rename's S5, 2026-10-20): `paste-paths` reads the run's
  skipper as `DISPATCH_SKIPPER` or `DISPATCH_MANAGER`; the launch word in `sheep`, `paste-paths` and
  their suites; `sheep_gate.py` names helmlib; `tests/keel.sh` imports helm's `helm_render`, or
  `plan_render` from a peer older than S5.
- Carried from the overlay after the move (B4's carry, 2026-10-20): `keel light` (light B1), the
  rename's launch word in `paste-paths`, `doc_answers.py` and `/keel` (S3, S4), the Wharf goals'
  case in `tests/keel.sh` (wharf S8, through `peer knowledge-numbers`).
- Suite time (2026-10-23): `tests/keel.sh`'s four headless Chrome runs poll for the dump's closing
  tag and end Chrome there (`chrome_dom`, one profile dir per page, the last three side by side). In
  a dispatched session Chrome writes the whole DOM and never exits (its updater's IPC), so each ran
  into its 90 s alarm and was skipped: now they run, and pass (995 to 999 cases). The two `sheep wait`
  cases poll for the wait's first comment read where 1.5 s sleeps stood; two mtime orderings backdate
  instead of sleeping a second; test_lookout's slow-start stub waits for the case's go, not 6 s.
  `tests/check.sh` runs paste-paths, owed, test_lookout and sheep_gate side by side once keel.sh is
  done. Timed under load 35 to 140 on 10 cores: keel.sh 11.4 min before, 6.3 after; the whole check
  12.4 to 13.3 min after (test_lookout 3.0, paste-paths 1.2, owed and sheep_gate under 0.1 each, alone).
  A quiet Mac where Chrome hangs loses the same 6 min of alarms (not measured there). The landing
  (2026-10-27): `chrome_dom`'s 90 s is wall time, and a Chrome that ignores the end is killed after
  3 s; sheep_control (new on main since) runs alone after the four; cut short, check.sh ends the four
  and prints what each wrote so far.

## 0.1.0 — 2026-10-19

- Moved in from the overlay (regatta-modules B4): `bin/keel`, `paste-paths`, `owed`, `sheep`,
  `hooks/doc_answers.py`, `sheep_gate.py`, `/keel`, `vendor/mermaid`, their suites as `tests/`.
  Every edge into another module goes through the core's `tool()` with a named fallback (G9, G10,
  G11, G24, G33); `sheep` reads the host name and `secrets` from the core.
