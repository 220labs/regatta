# Changelog — sextant

## Unreleased

- coding-scope S9 (2026-12-30): `bin/navigate` (`orgs_dir()`) drops its S5 overlay-marker fallback now that S6's `links`
  row provides `sextant/organizations` on every host (`tests/navigate.sh`).
- capture-alarm-lost (2026-12-31): a Voice Memos library read lets SIGALRM through while it runs (`lib/capturelib.py`), so its
  20 s bound holds in a process started with that signal blocked (`tests/capture.py`).
- imessage-rig S9 (2026-12-29): `sparks --chain` (`lib/chainlib.py`) now forwards SIGINT,
  SIGTERM, SIGHUP and SIGQUIT (preserving any signal inherited as ignored) to its active pass,
  waits boundedly for the pass to stop its intake group before releasing `chain.lock` and
  exiting, escalates to the pass's process group if it does not stop within its grace window
  (including blocked startup), and starts no remaining configs. The signal goes to the
  pass's children too, and what any pass leaves running, a git in the vault among them, is asked
  to end within that grace before it is killed.
  A pass now runs in a session of its own: a child that would prompt on the terminal fails at
  once, and a background child it leaves in its group ends with it. A dry chain neither takes
  nor waits on `chain.lock`; host selection is preserved; portable regressions live in
  `tests/intake.py`. Out of reach of any handler: a SIGKILL sent to the pass itself (`kill -9`,
  jetsam), or the chain's own to a pass that does not stop, leaves its intake running in its own
  group, and a SIGKILL of the chain leaves its pass running with `chain.lock` free.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- pitch-visuals-redo S2: a sent slide may draw checked `bars` from one outer body table, naming its first header as
  `table`, one later `metric`, and 2 to 8 exact `label` / string `value` rows. Plain headers and labels, whole rows and
  exact bounded decimal spelling are required; prose and `slides.json` supply no bar evidence. `commodore.evidence`
  names missing, ambiguous, malformed or mismatched sources and stops every build and publication before writing.
  Correct the named table cell or fence row and rebuild; for `38%`, write `38` in both copies and `%` in the header.
  Bars print the metric and unchanged values, scale from zero to the largest selected value, keep a 4 px nonzero floor,
  and accept a label `highlight`, boolean `sort`, `wide` and `caption`; no `unit`, `max` or row `text` override.
  The sample now covers all nine kinds; its visual on every slide is for test coverage only. The author still chooses
  where a visual helps. Other slides, the admiral and page rendering keep their existing output.
- meeting-recordings S1 (2026-12-29): added `lib/recordingslib.py` and `navigate recordings plan|whose` for ended
  calendar meetings. Organization profiles gain `scope:` (linking a confidential scope in `repos.json`) and `people:`
  (personal addresses outside an organization's domains), recognized by `orgs_for` as well. `recordings plan` reads
  ended timed events on the source calendars (read-only on Google), narrows placement with `sextant/recordings-own` and
  remembered `recordings whose` answers, prints confidential scopes lacking a profile, reports per-source-calendar
  survey counts (meetings, conference links, recording and notes attachments with a file id, and `network:` calls), and
  writes one mode-0600 opaque state row per meeting without logging or printing titles, names, or guests' addresses.
  File ids stand only in the rows of the owner's own meetings and are never printed; `whose` refuses an unattended
  caller, and no profile may be named `own` or `ask`.
  `docs/contract/live.md` lists `recordings plan` as a safe read form; portable stub-Google cases live in
  `tests/recordings.py`.
- meeting-recordings S1 follow-up (2026-12-30): `recordings plan` no longer takes the next field's text as the name of a
  `network:` mark when the cell, `dd` or list opened right after it is empty, so such a meeting is no longer left out as
  a network call.
- meeting-recordings S1 landing review fixes (2026-12-30): a guest, or a hidden or shortened list, that only a declined,
  cancelled or moved calendar copy shows still counts when the meeting is placed. A run waits 30 s for the state lock,
  then says so. `recordings whose <id> own` names the `--days` a plan needs when the meeting has left the default window.
  A damaged `whose.json` and a login that does not read are each said for what they are.
  A `network:` line is seen in a list, a table or a block after other text, also with its name in a list, block or
  table cell opened right after it (not in the next closed paragraph or line). A `whose` answer holds while the meeting's
  end stays the same; a moved event is placed again. A solo block of the owner's own is no meeting for hiding its guests.
- meeting-recordings S1 profile review fix (2026-12-30): read organization profiles and their errors under the
  plan lock too, so a delayed plan cannot restore own ownership and attachments after a newer organization
  placement. An overlapping CLI regression preserves existing action keys and checks that both profile reads
  hold the lock.
- meeting-recordings S1 review fixes (2026-12-30): hold the plan lock before collecting Calendar events through
  persistence, so an older overlapping read cannot undo a newer exclusion. Read cancelled calendar copies for
  network markers while keeping them ineligible as meetings. Socket-free CLI regressions cover both failures
  through the real event-list reader and planner, including preservation of existing action keys.
- meeting-recordings S1 fix (2026-12-30, D1-A): a saved event that leaves the plan inside its window becomes
  `owner: skipped`, with a closed reason and no attachments. Progress and action keys survive, `recordings whose`
  refuses the row, and a returning eligible event keeps its progress and remembered placement. Profiles cannot
  use the reserved name `skipped`. Repeated-plan regressions cover network calls, cancelled, declined and missing
  events, window boundaries, and accepted copies on another calendar.
- The suite runs in a fixed zone in which it is now midday (2026-12-28), as aurora's does: no midnight falls between a
  case's read of the day and a tool's.
- idea-start S13 fix review (2026-12-28): quote and bracket marks from any script, and a pasted quote's `> `,
  also make a parsed start clause ask for Go when they occur inside the clause. Ordinary start clauses retain
  the existing eligibility checks; this step still starts no work. A sentence that trails off asks when another end
  mark follows it too (`...!`), and so does a start word after an abbreviation's dot (`etc.`, `vs.`),
  one glued to a dot (`chrome.cast off now`), and one after any character that is not on a short list of plain marks.
- Navigator tests (2026-12-28): compare the far end's printed context spans at millisecond precision. Independent
  rounding can make the retained 0.2 s print as a 199 or 201 ms overlap; larger errors still fail the check.
- pitch-visuals-redo S9: a slide of the sent deck may take a `visual` of kind `figure`: an SVG file in the document's own
  `<stem>/` folder (`src`, `alt`, optional `caption` and `wide`), drawn into the slide beside the text or a cover's title,
  or full width. The document's body must show it too, on an image line of its own. `commodore.figure` refuses a file it cannot take whole and names
  the slide, the file and the element: give each label one `<text>` with one `x` and `y`, one complete number with its unit in it, and a
  `<text>` of its own for each separate line; draw with plain shapes, and take out a stylesheet, a mask, a scaled group or
  anything that loads. The figure's labels are the slide's words: numbers, plan dates, retired claims and pins read them,
  its alt pins nothing, and they count in the sixty label words. Colours are the palette's, unless the new
  `commodore.check_figure_palette` is `false`; a label is at least `commodore.label_px` as drawn. Two slides that would share an id refuse
  the build: rename one. `pitch publish` refuses a sent deck whose figure `keel/never-mirrored` lists. An SVG as an image (`data:` or a file)
  stays refused. All eight kinds the skill names now build. The test sample `rich/` has a visual on every slide for test coverage only: a
  deck needs none, and no check counts them. The admiral and every other slide build byte for byte as before.
- pitch-visuals-redo S8: a slide of the sent deck may take a `visual` of kind `screen`: a terminal's window with a
  `title` and 1 to 12 lines, typed (`lines`) or recorded (`from`, a UTF-8 `.txt` in the document's own `<stem>/` folder,
  and a `range` of it), beside the text or `wide`. A recording is drawn as it reads (`&lt;` stays four characters, a tab
  runs to the next stop, a byte-order mark and CRLF are no part of it), and a line is never wrapped or cut: one too long
  for the card refuses the build, so show other lines or go `wide`. The new rule `commodore.figure` refuses a recording that is missing,
  linked, outside that folder, over 1,000,000 bytes, not UTF-8, blank, or holds a control or hidden character: record it again
  without colour, into that folder, and rebuild. An edited recording is `deck.generator-drift` until the deck is rebuilt. Its
  numbers must be in the document, a plan's dates and sums too (`plan.carried`), and it states no plan date. `pitch publish` refuses a sent deck whose recording
  `keel/never-mirrored` lists. An address a drawn label shows is text, no longer `deck.external`. `layout.commodore`
  takes `screen` and `screen_ink`, the card's colours.
- pitch-visuals-redo S7: a slide of the sent deck may take four more drawings as its `visual`: a `table` (2 to 5
  `columns`, 1 to 6 `rows`, one row `highlight`ed, a column of figures set to its right edge), a `timeline` (2 to 6
  `steps` of `when` and `what`, one of them `now`), `options` (2 to 4 cards of a `name` and up to 4 `lines`, one `pick`
  marked Recommended) and a `flow` (2 to 4 `steps` of a `label` and an optional `body`, one `highlight`ed). Each is full
  width under the text; a cover takes a flow beside its title. A label that may not fit its cell, card or step, and a
  drawing taller than the room, refuse the whole build: shorten the text, drop a column or a step, or split the slide.
  Every label stands on a box of its own, so fit and contrast are judged there, and a rule, a dot and a card's edge need
  3:1 on the slide. `commodore.invented-number` reads two neighbours in one row, step or card as it reads a tile's value
  and label, and its message now says `“250” next to “million rows”`; it never joins one row or card with the next.
  Tiles and every other slide build byte for byte as before.
- meeting-recordings S3 (2027-01-01): `navigate recordings transcribe` writes a timed transcript for each part of a
  recording, on this Mac, with Sparks' whisper, model and silence filter (`lib/rectranscribelib.py`). Before each window of
  about five minutes it asks whether a meeting holds this Mac (`lib/reclivelib.py`: navigator hearing, the microphone in
  use, a call now or due within ten minutes), and what it cannot read holds; each window is a checkpoint, so a held run
  goes on from there. Windows overlap and are joined by sentences. In a generated case of a thousand invented talks, 20
  had a sentence cut and none lost one. Cancelling or timing out ends whisper's process group before the lock goes, and
  the cut sound goes after its transcript (`tests/rectranscribe.py`).
- meeting-recordings S5 (2027-01-01): `lib/recledgerlib.py` keeps a meeting's ledger, `actions.json`. It puts the transcript,
  navigator's lines and the captions on one clock, names the transcript's sentences from the captions, and makes one entry of
  each action whatever sources gave it, under a key that stays. What differs between sources is kept beside the entry; a pair
  that may be one action in other words waits to be settled. Merging again changes nothing. No verb calls it yet.
  `promiselib.match_candidates` tells two equal promises apart by their day too (`tests/recledger.py`).
- meeting-recordings S16: add `lib/recsource.py`, a platform-neutral recording-source loader (`API = 1`) that resolves a
  rig through the core by name, validates its API version and five interface calls (`listed`, `look`, `fetch`, `captions`,
  `notes`), and refuses any other API or incomplete rig; `tests/recsource.py` also verifies that `navigate`, `sparks`, and
  `recsource.py` name no conferencing platform.
- pitch-visuals-redo S6: a slide of the sent deck may take a `visual` of kind `stats`: two to four tiles, a big
  `value` over its `label`, one stressed with `key`, an `arrow` between two, full width under the text and never on a
  cover. The builder draws them as inline SVG and measures each label before it writes: a value that may not fit its
  tile, a label past three lines or tiles taller than the room refuse the whole build, so shorten the text or use
  fewer tiles. A drawn label counts in its own sixty words (`commodore.max_label_words`) and may be 28 px
  (`commodore.label_px`); the palette, contrast, fit and markup rules read inside the drawing.
  `commodore.invented-number` reads a value and its label as one number (`250` over `million rows` is 250M): the
  document says it, as that number or in those very words (`250 m of cable`), or holds the two side by side in one row
  of a table. A line of text that closes its paragraph to place an image or a drawing is refused at build. The admiral
  and every other slide build byte for byte as before.
- idea-start S13 (2026-12-27): bind Voice Memos' recording id and full audio digest to one exact filed note. Keyed acts
  recheck the independent library, inbox opt-in and speaker, while broad acts expose no capture proof. Changed copies,
  notes, quoted/repeated words, withheld text, shared inboxes and missing evidence ask. Portable capture cases also run
  from `sparks.sh`; nothing starts work. Capture metadata survives archival and the caller's final save, and its audio
  digest comes from the converter's private input copy. Writable cache claims never verify a memo's note/clause binding,
  even with matching library audio; those memos ask. A start word counts only as the text's own last sentence, and a typed
  drop's digest is of the bytes the note was made from. Shared notes folders yield one act across their configurations.
- Every kind of goal counts alike. The North Star takes an optional `purpose` text, which `sextant north-star show`
  prints first and `check` never asks for; a file without one keeps its revision. The sounder judges a venture by
  the gates the owner's ventures README names, and its "Money flow" section is now "What keeps it going: who gives
  what". The venture card and the idea classifier no longer assume a buyer. `/sextant`'s topic 6 follows the North
  Star's goals in place of side income, from the file `sextant-run where` now names (`north-star`); what it
  finds on a personal goal stays in the ideas pool (`goals.md`), a count in the entry.
- pitch-visuals-redo S5: a slide of the sent deck may take a `key` (its point, 14 words at most, in a tinted callout)
  and one `visual` of kind `image` (`url`, `alt`, optional `caption` and `wide`), beside the text, full width, or as a
  cover's art, at the height the slide leaves it. The new rule `commodore.image` holds an image to https on
  `publish.asset_host`, at build and on disk: put the file on that host and rebuild. A key or an image alone asks
  for the commodore deck; a `graphic` shares a slide with neither; a deck on disk that holds one and has lost its fence
  is `deck.generator-drift` whatever `builder.require_content_file` says. The skill tells the author to decide slide by
  slide, and no check counts visuals. The other kinds and SVG stay refused; the admiral and slides with neither key
  build byte for byte as before.
- meeting-recordings S2 (2026-12-30): added `lib/reccutlib.py` and `navigate recordings add <id> <file>` to cut
  16 kHz mono WAV sound chunks and any embedded caption stream from a local recording file. Refuses any meeting whose
  state row is not `own` before touching the file, never prints or logs input filenames or paths, enforces the
  two-looks 10-minute whole-file rule (`first_look`, `settling`, `growing`, `no_index`, `incomplete`, `not_downloaded`,
  `not_permitted`), deduplicates equal bytes across parts and prior versions, orders parts by start time, versions new
  bytes under a known part id (including late-arriving captions) while preserving meeting action keys, runs `ffprobe`
  and `ffmpeg` only through an opaque symlink inside a mode-0700 folder, and teaches `navigate setup` to install
  `ffmpeg` via Homebrew when missing. A cut-off file waits (`incomplete`), chunk times follow the container's clock
  through a late start or a gap (MP4 and MKV), other bytes at a used path are refused, bytes a later version replaced come back only
  with `--add-replaced`, and a caption stream ffmpeg cannot read never costs the sound. A `--started` given for a file
  already cut corrects its start and the parts' order, and later versions keep it. Portable stand-in cases and guarded
  real-FFmpeg cases live in `tests/recordings.py`.
- meeting-recordings S3 (2026-12-31): `navigate recordings transcribe [<id>]` (`lib/rectranscribelib.py`) runs Sparks' whisper
  binary, model and silence filter over the sound `add` cut, on this Mac alone. A window of about five minutes ends at the
  quietest half second near its end and reaches eight seconds past it on both sides; the join drops what both heard, so a
  sentence across an edge stands once and whole. Each window is a checkpoint, the timed lines land in `transcript.json`, and
  the sound goes after it, at the close and at the next run after a kill. `lib/reclivelib.py` holds it before every window
  while navigator runs, a timed event with a link or a guest is in progress or due within ten minutes, or the microphone is
  in use; a sign that cannot be read holds too. An all-day entry, a solo block and a declined invite hold nothing.
- meeting-recordings S4: `lib/promiselib.py` checks the promises a model finds in a meeting (`ASK`, `check`), holds the
  rule that makes two sources' candidates one action, and finds the owner's plainest promises when no model may run.
  `sparks acts` carries a pool note's `promise: plain|soft|accepted` and reads no promise from a note with `## Actions`.
- idea-start S5 (2026-12-27): `sparks acts --key note-ID` prints one fresh note with its body whole, behind the fences `acts`
  has; exit 5 when no fresh note has that id. Its note readers moved to `lib/actslib.py`. `startword.strip_phrases()` takes the start words out of a text to be quoted.
- pitch-visuals-redo S4: `pitchlib.py` adds `decode` (semicolon-terminated HTML character references only) and
  paired literal/browser entity readings for body, page and retired-claim checks, plus parsed HTML runs
  (with no 120-character tag bound and no visible-only filter) for `claims.retired` so retired claims split
  by long tags, raw legacy entities (`&pound250K`), numeric references, escaped queries (`id=9&amp;region=eu`),
  script escapes and broken markup are caught without double-decoding. On `commodore` decks, `check_claims`
  detects SVG, image and callout slides per slide, leaving plain slides on legacy matching even in a mixed
  deck; rich slides match pins only against single-parsed visible text (omitting markup, attributes, notes,
  SVG `<title>`/`<desc>` and `<script>`/`<style>`), preserving words across styled inline/`<tspan>` runs and
  phrases across labels or NBSP transcript lines; broken `<section>` commodore slides report `deck.index` and
  supply no pin; `Slide.figures` counts `<img alt>` numbers; and `claims.must-appear` names the deck folder.
  No new markup is admitted in the builder yet.

- vendor-github-parity-redo S4 (2026-12-26): `portfoliolib.RING0_PREFIXES` adds `modules/wharf/gate/`,
  `modules/wharf/hooks/gh_policy.py`, `gh_reference.tsv`, `run_gh.py`, `owner_mark.py`, and
  `modules/regatta/hooks/run_context.py`.
- pitch-visuals-redo S3: `pitch` registers `commodore.evidence` and refuses any `bars` visual by name
  ("Chart evidence is unavailable. Remove the chart and keep the table in the document.") in `build_all`
  (before `deck_source`), `check_documents` (even before a first build) and `publish`, on spoken or sent-only
  slides and in `slides.json`; pending visual kinds and `key` callouts are also refused explicitly until
  their steps land. `pitch build` validates and prepares every requested deck's `deck.json` ahead of any write:
  a missing first index is created on success, added/dropped/duplicate slide ids merge into `order` while
  keeping hand order and metadata, and a torn or malformed `deck.json` exits 1 with `deck.index` and a repair
  instruction leaving every deck untouched. The index is replaced whole, never cut short by a failed write, and
  `pitch build --check` exits 1 where a build would write it. A plain first build of a sent-only fence writes the commodore deck;
  lone surrogate escapes in slides are refused without writing, lone escapes in index titles stay ASCII on
  merge, CLI streams use `backslashreplace`, `check_folder_deck` validates `order`, `sections`, `faces` and
  duplicate ids without tracebacks, `deck_stylesheets` accepts a null `href`, and no check counts visuals
  (a legacy `commodore.min_visual_share` loads with no effect).
- `navigate companions` installs its hourly job as `dev.220labs.navigate.companions`. `--install` and `--remove` first boot
  out the job under its old label and delete its plist, so a Mac never runs two passes an hour; an old job that will not go
  stops `--install` before it touches the new one, and `calendar --status` names it.
- `bin/sparks`: the comment on the redaction taxonomy names the live `sparks.redact` row's threshold (0.5) beside the
  bench's 0.3, which it had given as the row's.
- Sparks no longer drops an intake command for a pass ("could not start (PermissionError)") when macOS refuses the
  worker's own setpgid a moment before the group its parent set shows: the worker waits for the group, up to a second.
- Sparks no longer logs "could not start (BlockingIOError)" for an intake command that ran: it keeps the exit code.
- `bin/navigate`, the navigator, and its suite move in from the layer (coding-scope S5). The organization profiles are read
  through the config dir's `sextant/organizations` (else the overlay's `organizations/` until its links make the key), and a
  folder that cannot be read is an error: no meeting reads as the owner's own for want of the profiles. The Google client
  is read from the config dir's `regatta/.env`. A companions pass that cannot read every profile stops before it writes
  (it deleted the companions, notes included), and each `claude -p`, the brief's included, takes a token login's token
  (an organization's login may now be one, refused at the start when its token does not read). A Mac's two jobs keep the
  old path until `navigate listen --install` and `navigate companions --install` run again from here; both refuse from a
  worktree whose primary checkout has no navigate yet, and the hourly one keeps the config dir it was installed under. A
  hung `say`, or `afconvert` reading a recording, is an error (the one that archives a stopped meeting's audio still has no
  limit), and a profile that cannot be opened is named. `NAVIGATE_SUITE=0` skips its suite, macOS only.
- north-star-readers (2026-12-28): `portfoliolib.RING0_PREFIXES` names `reports/north-star.json`, the North Star's place in a
  vault, beside `sextant/north-star.json`: a finding on it is an owner proposal, never an unattended build.
- idea-start S29 (2026-12-29): `sparks drop --source editor` writes this host's name and the digest of the path it dropped
  the text at into the drop's sidecar, and the filed note's private binding keeps both for `sparks acts --key`. They tell helm
  where to ask for the typed act's proof and prove nothing. No other road, a room's included, names a host.
- cr-s4-redo S2: Ring 0 (`lib/portfoliolib.py`) takes in wharf's `lib/scope_wall.py`, the wall around a confidential scope's file writes.
- Sparks files from a config that names no `host` on the Mac it runs on, whichever host holds the registry's role `intake`:
  such an inbox (an own meeting's notes) is that Mac's alone, and the role's gate skipped it on every other.
  One that routes waits while the registry does not read. A config's `host` matches in any letter case.
- launched-by-export: a typed `sextant-run run` names the session that typed it in `SESSIONPIPE_LAUNCHED_BY`, never that
  session's own launcher; one typed inside a confidential scope for a folder outside it names none.
- The portfolio counts the layer's repo (`atlas/layer`) as the framework beside the overlay's, now that the two may be two
  repos (coding-scope S4).
- scope-host-names (2026-12-23): Sparks files into an open repo under the core's `host_word` and `commit_identity`
  (the branch, the commit, the pull request's body), and files nothing where the scope registry does not read.

- Sparks' suite bounds every `say` and `afconvert` call it makes: past 60 s the call is killed and tried once more, and two
  hangs in a row fail the suite by the output file's name, where one hung `say` held the Mac check until the job's cap.
- idea-entry S4: stamped proposals kick helm's Course pass by the same opaque id `sparks acts` emits: one publish for
  all of a pass's stamped notes, after the vault commit and before the filed text, reading every ideas pool. The text
  goes out either way, with `card pending` where the publish was refused or cannot run here; note words never enter
  its argv.

- `evaluate_providers(record=False)` reads the providers' week without writing the reservations it reconciles.
- `portfolio`'s Codex week counts the meta rotation's turns (records named `evolve-meta-…`, Evolve S13) and dates a
  record by harness's own `started` where it carries no `started_at`.
- idea-entry S2's landing fixes: keel's held floor adds a held act the model left out to `held` and
  every way's owner steps instead of voiding the proposal (R5 over R6's void; closed sets and an
  invented home still void). Every proposal call of a filing or a release ends before its first
  write, so an interrupt leaves no note half written. `sparks acts` revalidates a home against the
  candidate projects, and a keel failing in any way at import or in its rules is no proposal.
  A reply in one code fence or after a lead-in line keeps its proposal; the prompt asks for no
  prose and no fence again, as the R5 probe did. A git that fails during a release leaves its commit
  owed; the floor reads "emailing", "mails" and "messages" as sends; a failed call, a refused reply
  and an over-long note each say so in one line; a note edited during the shaping call is refused.
  The floor also reads "invoices", "subscriptions" and "pay" as buy; a `proposal:` an editor rewrote as a
  YAML block no longer puts its `size` over the recording's; a release refused for an edited body names
  the two ways on (`--force`, or the sentence put back by hand).
  A release naming an audited and a shaped id is all or nothing: the audited sentence goes back only after
  the last refusal. The 40,000-character limit counts only what the model is sent.
- work-sizing S1: copied the architects' updated pair, shadow ceiling and bundling instructions to
  the sounder's shared body, preserving its byte-for-byte parity with all three architect heads.

- idea-entry S2's private-notes fix: proposal prompts omit the owner's `## Your notes` section
  while preserving it locally and validating held acts against the full final body. A release
  regression checks the model prompt for private numbers and prose, and adds an owner-held send
  the reply left out to `held` and the owner steps.
- idea-entry S2's release fix: redaction reshapes regenerate proposals for rewritten and added
  topics through the filing stamper, after preserving owner notes. Validation reads the final body;
  release regressions cover both paths, `acts`, and a reply that drops a newly restored held act.
- idea-entry S2: one advisory `sparks.propose` call per filed topic; closed kind, home, size and held
  validation with keel's held floor and code-owned ways/pick. Notes carry JSON `proposal:` and
  `sparks acts` exports it beside `start`; off, missing peers and failures keep filing. Added portable
  stub cases and the classifier probe's 14 synthetic fixtures. An empty ancestor `.git` marker no
  longer makes a scratch note a vault or invokes atlas during a redaction release.
- `pitch publish` refuses a doc the overlay's `keel/never-mirrored` lists, and every doc while that list does not
  read, through keel's own `listed_never` and keel's name for the repo (its git dir's, so a nested checkout is judged
  as keel judges it), before any deploy (private-scope-sheep's landing review). It refuses an unlisted doc too when
  it links a figure the list names (keel's `fig_listed`), or when a render of it is made of a listed file, a deck's `slides.json` included. For a captain
  page `pitch memo` wrote, the figures it placed count (each path as keel's image line reads it, an apostrophe or a bracket included), so an example in a fence or a comment counts for nothing; for a
  hand-written page or a deck, every `.svg` path the document names does, in any spelling (no scan runs while the list is empty, and a minified line naming hundreds takes no longer than its length asks). The suite's publish cases read and
  write only their scratch config dir, the core's `CONFIG` included when an earlier group loaded it.
- idea-entry S1: added `lib/startword.py` (deterministic `<head> <when>` parser defaulting to
  `cast off {when}`, reading `sextant/start-word` with lines joined and refusing templates without
  `{when}`), `sparks drop --text | --audio [--source] [--start WHEN] [--dry-run] [--json]` (atomic
  dot-file + rename into the ideas inbox, refusing text drops into audio-only inboxes and forcing
  road `unattended` for unattended callers), and pre-shaping start-word clause cutting and `start:`
  front-matter stamping (with strength, spoken/typed mode, and capture road; `memo` only for inboxes
  with `"starts": true`; none on several-note memos; exposed on `sparks acts` note items), with
  portable regressions in `tests/startword.py`.
- idea-entry S1's landing review: a start already past when the pass reads it stamps `unparsed`; the
  parser never holds a file (a year before 1000 is zero-padded, a non-ASCII digit is no number, any parse
  error files the note with no stamp); a copy archived as filed says its explicit `--start` was not applied;
  a named `sparks drop --config` is exact; README and AGENTS.md name `starts`, `drop` and `sextant/start-word`.
- `redactions` enforces the weekly sextant job's list-only rule after parsing, including when `--config`
  precedes the verb. Portable regressions cover every other verb and release commits beside an unrelated staged secret.
- keel-answer-shapes S6: added the settled `Pick one, or pick any` authoring rule to `agents/sounder.md` (kept
  byte-identical to wharf's shared architect body) and updated `skills/sounding/SKILL.md` for `Pick: any` in the brief,
  `--light` (two or three options, `multiSelect: true`, `"None of these"` chip, whole-label transcript reads,
  unattended refusal) and `--yolo` (recommended sets).

- sparks-login: `sparks` picks its Claude login through lighthouse's `account pick --repo` against
  its vault/ideas repo, keeps a caller `CLAUDE_CONFIG_DIR` or login token, passes picked homes
  through `gate.claude_env()` so token logins load `.oauth-token`, and falls back to the current
  environment with one log line when the tool, registry, or eligible login is absent (`SPARKS_ACCOUNT`
  override, README, and `check.sh` cases).
- finish-spine-5k: the weekly pass's knowledge-commit reviewer writes its report to the scratch-folder path its brief
  names and hands back one line; the path is removed before each spawn, and a hand-back whose first line says the write failed and that carries the report is written there; else a non-empty file stands; else, the file missing or empty, a hand-back holding a report is written there; else the review is run again with no path and its final message written there unless it too is an error, empty or one line.

- `pitch publish` refuses a page with a duplicate attribute (a browser keeps the first value, the
  check read the last) or a CSS escape outside a string (an escaped `url(` name hid its load).
  It reads each style text on its own in one pass, counts an unclosed `url(`, a table's
  `background` and a link's `imagesrcset`, and keeps its sidecar lock in the git dir.

- model-aliases: the sounder's probe line and the README's gate rows name `sonnet`, not a version id.
- `pitch memo` carries local SVG image lines as captioned data images through keel's folder,
  size and sanitizer rules. Mermaid fences use keel's build-time drawing in both themes when
  available; unsupported figures remain unplaced, with nothing written.
  Figure integration tests skip when the optional keel peer is absent; fallback tests run without it.
  The checks (`pitch check`, `pitch memo --check`) never draw: each drawn diagram carries a key of
  its fence's source and is compared by that key, so a page's verdict holds on a host without Chrome
  while an edited fence still drifts; a figure's caption is prose, never read as a network call.

- `pitch publish` refuses nonempty iframe `srcdoc` pages and checks SVG presentation attributes
  for local resource URLs. Internal SVG fragments remain supported.

- `pitch publish` refuses local `src` resources on image inputs and SVG `feImage` `href`/`xlink:href`
  resources before deployment. Live and dry-run cases cover both forms.

- `pitch publish` refuses nonempty inline module scripts before deploying its single-file page;
  bundle module dependencies into a classic inline script first. The overlapping-publish case
  compares resolved sidecar paths and exercises a symlinked checkout, covering macOS temp aliases.

- `pitch publish` passes the checkout's `.env` key to the CLI while preserving explicit environment
  precedence, and refuses local `object`, `embed`, `track` and CSS `image-set` dependencies. CSS
  comments no longer block publication. A per-sidecar lock prevents overlapping publishes from
  losing recorded IDs; each atomic save uses its own temporary filename.

- Pitch's privacy-policy fixtures use their own projects root and relative registry keys, so the
  authorized-Team refusal is exercised even when temporary directories sit under a worktree.

- `bench/redaction/run.py` (Jev gates split S18): passes the unresolved absolute script path with `bench` prior across all
  three Jev arms and `gate_claude`, routing Claude by that local path only when it has one registered key.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- `pitch publish` saves each render's source version and sends `--base` on updates across sessions
  and checkouts. Server merges retain their source base; unknown bases refuse updates, and incomplete
  version responses keep successful space links for recovery. SVG `image`/`use` references to local
  files now refuse before deployment, including `xlink:href`; inline fragments still pass.

- `redactions release` restores the caller's release flag after committing, including on failure. A release whose
  vault commit did not land exits 1 and says so (the notes repo's pre-commit would refuse any other commit carrying
  the note), and a re-run of the same id retries that commit while each note holds the bytes the release wrote (front matter and `## Your notes` included). The sidecar's `release_sha` lists the commits still owed: a later release or a `done` first settles one still owed, a landed commit clears its notes, a note whose release bytes are at the notes repo's HEAD (or whose tree bytes are, or gone from both) owes nothing, and a sidecar from before the record compares its notes with HEAD and refuses those that differ. A note edited since the release is refused with the way out that works (set the edit aside, undo it, re-run, put it back); `--force` commits it in its own commit without the exemption, so the hook judges every line it adds over HEAD. The exemption never covers a note adding a phone-, e-mail- or key-shaped line no released sentence accounts for (the owner's own, under `## Your notes`): that note commits without it. Inside a session `redactions list` names a recording by its key, never the audio's name. `sparks`' `commit_publish` reports whether knowledge-commit ran and committed (no atlas, no repo or its usage exit 2 is no failure).
  Portable tests cover the release scope, dry releases and trial dry-run privacy without audio or model calls.
- `sounder` and `/sounding` name the parent's prototype handover: deploy the folder to spacesheep where
  keel would mirror the doc (a confidential scope's to its Team, a vault's kept local) and share its link,
  never a claude.ai Artifact. The sounder still publishes nothing itself.

- `pitch publish` applies the shared privacy policy before deployment and refuses protected
  documents, including Team grants it cannot verify. Decks load the index's font stylesheets;
  unsupported font assets and local `img`/`source` `srcset` resources refuse before deployment.
  Stderr-only failures retain their diagnostics and shared publish-cap retry hold. Publish cases
  compare canonical checkout paths, including macOS's temporary-directory alias.

- `/pitch` publishes only to spacesheep: the captain page first, then each deck as a standalone
  HTML page with navigation, speaker notes and print CSS. `pitch publish --dry-run` prints the
  deploy commands; live publishes run from the document's checkout and record a separate space
  id per render, so another worktree updates the same page. Old Artifact sidecars keep their URLs
  with a republish note, and explicit migrations preserve the old entry. HTML or Print / Save PDF
  replaces the Slides artifact's native PPTX download. Portable page-quality checks remain in place.

- coding-scope S2: `libexec/sextant-host.c`, the Sparks launcher's source, copied byte-identical from the layer's `bin/`
  (off the allowlist, on `autofinish_exclude`), for S4's installer to build from.

- code-quality S6: unified `lib/find_core.py` to `modules/regatta/templates/find_core.py` and migrated identical test helpers to `modules/regatta/tests/lib/suite.sh`.
- `principal`'s whole-verb bound follows council's longest arm, now the Claude arm's 7,200 s.

- The portfolio predicts `lands: auto` for a build touching `autofinish_exclude` (it lands with the top-tier review
  since 2026-12-05); a torn workflow.json or unread paths still predict `held`.
- The sounding skill's preflight check requires refused runs to relay the printed ways forward
  and restart from the brief in a new session when that is the selected way (preflight-fix carry).
- Sparks takes `.ogg` recordings, the format of a Telegram voice note (telegram-rig files yours into the inbox).
- `principal` stops at any failure (council-hardstop, 2026-12-05: the owner's "you should never continue one if either
  component or step fails"): `run` and `examine` exit 4 when an arm did not answer ok, a paper or critique was held
  back, or critiques fall short of the arms that answered, naming each failure and its fix; the preflight stops when
  any arm would not start. `run --redo ARM` and `examine --arms ARM` resume with only the failed part redone, the
  other papers, critiques and labels kept; `run --redo ARM --check` judges the redo first, spending nothing, and
  `keep --doc DOC --draft FILE` puts the blind draft into the record so a stop before examine keeps it. A stop signal
  reaches council, which ends every arm; the record keeps council's run and says so. Council examines the record's
  own draft, byte for byte, so a resume from `<stem>/council/draft.md` passes its check; an arm the gate table turns
  off stays the Receipt's stated limitation, never a stop. /sounding's section 6b states
  the rule and the resume road. draft.md records where its text came from with whatever last wrote it (an
  examine, `keep`, a put-back), and that is the `--draft-from` council judges; the record's own draft.md holding a
  credential's shape gets the note written over it and no examine; a whole examine's resume line names draft.md
  where it holds the draft given, and never names the note; `examine` and `keep` refuse the note as a draft, and
  `keep` never writes over a draft that kept critiques read (council-hardstop-fix2).
- `sparks` restores intake stdin and both log streams even when its caller closed standard
  descriptors. A held intake pass lock stays quiet on a hand run unless verbose, and says
  the whole pass is left to its owner; background runs keep their dated status line.
- The weekly schedule suite checks its recorded capped child PID and leaves an unrelated
  matching process alive, so sibling suites cannot make its cleanup assertion fail. The main
  check prints the schedule's failing assertions and log tail instead of only its final count.

- An intake argv word starting `~` expands as `notify`'s command does (an unknown user's word
  fails its own entry, never the pass, and a label the log cannot encode is an invalid entry); an empty intake list opens
  no log; a wrong `intake` value in the config (`{}`, `null`, `false`) is logged as an invalid list,
  as the same value in `SPARKS_INTAKE` was.
- `sparks` runs the private config's `intake` argv commands before listing the inbox, after its
  host check and under its pass lock. Each gets 60 seconds under one deadline, startup included;
  stdout and stderr go to the log, and a failure leaves the pass running. SIGINT, SIGTERM, SIGHUP
  and SIGQUIT kill the intake's process group before the lock goes (one the caller ignored, as
  nohup does, stays ignored), a descendant in its process group never outlives its leader (a pass
  started with SIGCHLD ignored included), and cleanup never waits on a
  blocked exec. `SPARKS_INTAKE` supplies a JSON override, and `'[]'` takes no lock; dry runs and
  lookups execute nothing, and `--chain --dry-run` and `--session-start --dry-run` now start
  dry passes (they started real ones before). Portable cases in `tests/intake.py`.
- `sparks` runs whisper with `-mc 0` (no earlier text as the next window's prompt): two meeting recordings of 2026-11-25/27 fell into repetition loops with VAD on; rerun so, the 23-minute one came back loop-free.
- `sparks`' shaping and routing calls (`sparks.shape`, `sparks.route`) start `claude -p` in `gate.claude_env()`, so on a
  token login they carry its token (token-children).
- `sparks`, `sextant-run` and the redaction bench load through the core's `common.load_source` (sparks falling back to the loader's own steps on a core without it); `soundings` keeps the checked `_load_source` copy. Python 3.15 removed load_module (code-quality S4).
- idea-redaction S2–S4, ported from the overlay (2026-11-28): `sparks`' redaction definition (and the bench's) no longer
  reads as sensitive a kind of credential named without its value, the speakers' family without private facts, or how
  a company works in general, the speaker's employer included (not their NDA duties or unannounced plans); the bench
  gains t12 (en) and t13 (ru); `redactions release` commits under `REDACTIONS_RELEASE=1`, which wharf's notes-repo
  pre-commit reads; `redactions trial --dry-run` prints the key, never the audio name (a place); /sextant's step 2b
  carries markers verbatim, never opens a sidecar, and counts pending recordings with `redactions list`.
- `/sounding`'s Go on and the sounder's step rule name `dispatch --ship <doc>` for a Course doc's build, and the
  carry note a step's run leaves for a later step (ship-queue, 2026-11-24).
- `sparks`' memo launch merges its PR at the commit it pushed (`merge_pr_waiting`'s `head`), so a push onto that branch meanwhile is GitHub's 409, never merged (queue-no-eat R11).
- `principal run --commit REF` passes the commit to `council run`, so a re-run's arms read the brief's commit, not a HEAD
  holding the blind drafter's probes.
- The portfolio's `_repo_policy` no longer reads a contract's `physical:` line or a candidate's `physical` key (the
  field retired on 2026-11-07); of the target repo, `can_build` now asks only that it resolve, and a refusal says so.
- The architects' shared body teaches a step written in parts: a bold title, one sentence and every field on its first line,
  `status:` last, then its parts as sub-bullets of at most 30 words, which the Course page draws as a card (keel-requirements S2).
- google-models: the portfolio's Gemini default model, where the rate table names none, is `gemini-4-neon` (the
  typed agy build's), was `gemini-4-argon`.
- renders-plan S2: the decks carry the plan. `pitch check` gains `plan.carried`: each deck of a document holding
  `## The plan` shows its four anchors on screen (the total, the first step's date, the date to answer by, the date we
  will know by), and no slide, notes included, holds a whole date or money figure the body lacks; the anchors stand as
  the deck's pins, so `claims.table` asks no entry of a plan's deck. Failing roots `mixed` and `stale`; `undated`
  fires it too. The title rule passes a plan's sentences: some seventy plan verbs in their base form only, a numbered
  plural subject (`Steps 1 and 2 ship by 14 March`) unless a noun follows its verb, `May` after a day read as the month
  (the design's 70 held-out labels all refused now), and a refused title whose verb is known is told where the verb
  must sit, and keeps the `extra_verbs` road only where another word may be the verb (renders S7 (a)). `/captain` gives each part of the plan its slide;
  `/pitch`'s occasion table sends a reader alone the captain page, one who asks for something short the commodore
  re-cut to the plan (D2-C), and offers a room the silent read; method.md sections 1 and 2 follow, name their
  investor-sourced rows, and hold "Formats accumulate" (D3); config.md notes `layout.head_px` for a long title.
  The build review's round of 2026-11-21: a colon is a kicker only with a space after it and a plan word before it
  (`Members left: 12 of 40` and `8:30` pass, as on main); the steps are the table headed as the template heads it, and
  a non-review's other tables state no step; `$1.2 million` is `$1.2M`; a rate `a month` explains its figure; time in
  words is a cost; steps that cost no money name no money total; a malformed slide is the builder's refusal, not a
  crash; a non-review's date to answer by is its earliest; `pitch review` takes `--config`. Its second round: a dash
  between spaces is a kicker too, and a head holding its own verb (`Staff left: 3 of 12`) never one; a numbered subject's
  verb takes no closing year, bare month or time phrase as its object; steps that cost no money do not add up to money
  `It costs` spends; a total set apart after its parts counts once; a cell naming only a rate is a finding; a long
  cost wraps on a phone. Its last fix round undoes four regressions against main: a colon or dash, spaced or not, is a
  kicker unless a digit stands on both sides (`Plan—the next three months` is refused again, `Release 1 - 2 ships in
  March` passes again); a head ending on its plan word (`Costs review:`) is a kicker, not a clause; with no step money,
  `It costs` spends only a figure it opens with or takes `of` or `from`; and money after `at` is a rate only after a
  count or before its unit (`Phase 2 developer at $2.4K` is the step's amount). Its review: a head holding an auxiliary
  (`Can't launch:`) is no kicker, and the date to answer by is the need's earliest from the review on, never a date
  it refers to. The finish review: a closing ISO date or year-month is a closing year, a one-letter head (`S5`) is no
  plural subject and is told it names a step, a kicker's head counts toward a short title, a preposition between a
  count and its time word is no time spent (`two quotes by Friday`; `two on-call shifts` still is), a free word
  leading an unknown cost states none (`nothing; the shelf is donated` still does), a count times a figure (`2x $600`, `$1.2 million × 2`)
  is a rate unless `=` or an amount set apart first gives the step's amount, and in `It costs` a part after the first
  colon is no total; the sum of the parts before it is, wherever a colon stands (`$1.2K for tags, $2.4K for the page.
  Total: $3.6K`), and after the colon so is a figure named the total (`Total: $3.6K`, `$3.6K in all`), else behind
  a plain label the figure a spend word names (`The grant: $9K, of which we spend $3.6K`); what the money is drawn
  on (`Within the $9K grant:`, `$3.6K of the $9K grant`) and a rate never are, even where they equal the steps' sum,
  while a bare `of` before a figure is the spend's own (`A spend of $3.6K:`) and a rate is no part. A curly
  apostrophe in a kicker's head is the straight one, a pronoun and its verb are no kicker (`We launch — on 12 May`), a noun-like subject (`People review cycle`) holds a noun-like verb
  to its object, a Title Case `May` after a label's number (`Step 3 May Slip a Week`) is the auxiliary, a closed
  `## The plan ##` is the plan, and `plan.carried` holds a slide's ordinal or capitalised date (`by 29th March`,
  `BY 4 DECEMBER`) to the body; it ends the body at the first open-feedback marker keel reads after the last
  D-item (or, after one, a lead that says feedback goes `below`), and a range (`6–20 June`, `$1.3–1.7K`,
  `$1,200–1,500`) states both its ends. Its edges are TODO.md [renders-s2-edges].
- renders-plan S2's landing review: `plan.dated` refuses a month-first or ordinal date in the need or the
  `We will know by` label (write the day first), a month then a count (`the April 12-hour shift`) excepted;
  a step whose first cell is `-` is a step; `plan.carried` reads every fence but the deck's as stated, a date
  the body writes as an ordinal included, and no HTML comment; a title opening with a plan verb used as a
  noun keeps the `extra_verbs` road in its advice.
- renders-plan S1: the captain review puts the plan first (D1-A). `skills/captain/TEMPLATE.md` and `SKILL.md` hold five
  sections (The answer, The plan, Where things stand, Why not another way, Decisions), the plan's seven parts, a new test
  for a line (could the person who does step 1 start from it tomorrow), one capped step for an open question, and the deck
  fence behind a `---` rule above the open-feedback line, so keel's answer form no longer shows the slides as feedback.
  `pitch check` and `pitch review` gain `plan.block` and `plan.dated` (from the design's `plan_check.py`, its cells split by
  `_cells`, an unreadable title date read as before the cutover) and `captain.contrast`; `review.sections` and
  `review.options` follow the cutover, `review.plan_from` (2026-12-01 by default), so an older review checks as before.
  `pitch memo` gives the plan's steps table a class and its nowrap and 560 px CSS, only where `## The plan` is. Three
  plan-first passing roots (`plan`, `pilot`, `spike`) and four failing ones.
- council-arms-whole: `principal run` and `principal examine` no longer pass `--timeout` unless asked: council bounds each arm
  itself (1800 s for Claude and Codex, 3000 s for Gemini), where the 1200 s every arm had ended the first real sounding's Codex arm.
- `/sounding --principal` runs a preflight before any spawn: `principal run --check` asks wharf's `council run
  --check` and, when no arm would start (a confidential scope's home, broken fences, no CLI, off macOS), exits 3
  with each arm's reason and the ways forward, picked by what refused (a torn registry told from a confidential scope by the
  core's `registry_unreadable()`; a scope's council allowlist where that list refused), and the skill stops with nothing spent. No synthesis head is spawned on `principal
  examine`'s `answered: 0` unless the owner asks; examine prints each arm's state and reason there, and the ways
  forward, `principal run --again` for an arm that failed or timed out (principal-preflight, 2026-11-16).
- The architects' shared body gains `## Requirements` after Goals (a design carries it, a proposal may, research does not):
  the R family in the Legend, the line grammar, `meets:` on the step line, the priority rule and the section's own cap
  (keel-requirements S5).
- Align the sounder's shared architect instructions with blueprint step terminology.

- The captain template's D-items and the sounding brief carry the trade-offs table, a row per option with when its
  outcome shows (wharf's `agents/architect.md`; d-tradeoffs, 2026-11-08).

- Sounding candidates no longer require a `physical:` contract field; proposal readiness, local checkout and queue caps still gate starts. Shared architect guidance drops that repo-wide held class.

- `sextant portfolio` and `soundings admit` (Evolve S6): `portfolio` reads `candidates.json` and the North Star
  through S4's `sextant north-star check|show --json` (never parsing `north-star.json` directly), merges open-scope
  shared causes while keeping confidential scopes fenced and blocking cross-scope merges that touch them, applies
  `.studio-brake`, `<25%` headroom and 4-week `error_budgets` freezes, checks each provider's week-to-date loop spend
  (`claude` across hosts from `usage-report` CSVs with a missing loop host marked `unknown`, `codex` and `gemini`
  from the gate token log or S13's harness/agy records and `rates.json`, an unread provider marked `unknown`, refused
  and red on G6), writes and reconciles `RESERVATION` rows in plumb's state, ranks within each goal with non-scalar
  `goal_tradeoffs`, displacement, `framework_share`, one deterministic counterfactual `control` slot per week and a
  five-decision memo cap, and writes `plan.json`. `soundings admit` admits unattended soundings under `fcntl.flock`
  (its lock in this host's state, `SOUNDINGS_LOCK_DIR`, never beside the queue in the vault) with an append-only `START` ledger (`soundings-starts.jsonl`, dropped entries refunding no quota), enforcing 2
  admitted per rolling 7 days, 3 scheduled or launched per 7 days and 5 open while keeping the cap's waiting words.
  The landing review: the Claude meter reads usage-report's `cost`, `day` and `project` columns and only the loop's
  `evolve-<action_id>` branches, an unread usage folder is `unknown`; eligibility fails closed (unread headroom parks,
  a repo not readably `physical: none` is not built, a torn workflow.json lands held, a candidate naming no paths is
  proposed, `./` is dropped without eating a leading dot, the two predicate libs are Ring 0); a same-cycle re-run no
  longer counts its own held reservations twice and releases what it stops starting; an ask credit is kept only for
  a candidate that starts, keyed by its action so its own re-run keeps it; a control slot is taken only while the
  5-decision memo has room; and `admit` repairs a start row whose queue entry was never saved, for the proposal
  that row names only, still under the week and open caps.
- `bin/principal` refuses `$PRINCIPAL_COUNCIL` to an unattended caller, as council refuses its own override, and its
  `check` reads a row's `timed out` as the record's `timeout` (the finish review).
- `sextant north-star init|show|check` (Evolve S4): the deployment's North Star in `sextant/north-star.json` of the regatta config dir, a link to wherever the owner keeps it, never validated by the core's config check. `init` writes only what is decided: the builds cap (3 a week, $45 list), the soundings cap (2 a week), the three weekly ceilings in the owner's units (Claude $10 effective, Codex $150 list, Gemini $350 list; `show` prints the other column at the week's ratio; a provider key it does not know, or one left out, makes the file unusable, as a ceiling only narrows), one control slot a week and `meta.trials_in_flight` 1, both marked in their provenance as the design's defaults, no framework-share reservation, goals from a Markdown file's Goals bullets (outcome only), the ventures' status and gates; it refuses to overwrite without `--force` (which keeps the replaced file beside it as `north-star.json.prev`, an older one moved to `.prev.1`, `.prev.2` …), refuses a link into a folder that is missing (an unmounted drive) and writes through the config dir's link. `show` prints each ceiling in both columns from `cost-ratio.json` (a list figure for a Claude ceiling, an effective one for the others), never inventing a column: a ceiling whose ratio key (`ratio_key`, the provider's own by default; Gemini's is `agy-gemini`) the file does not name reads unknown, not pay-per-use. `init` exits 5 when it refused and wrote nothing. `check` exits 0 (a goal has an outcome, measure, horizon and a numeric priority: strategic allocation permitted), 3 (none, or no file: maintenance only, strategic allocation blocked) or 4 (unreadable, off-shape, or a link that leads nowhere). `status()` and `memo_line()` are the entry points for the barrier and the memo. Replaces the strategy record's `sextant goals --check`, `launch --arm` and `north-star.md`.

- `/sounding --principal` (the principal tier's S4, docs/principal-tier-2026-10-26.md): the head by scope
  (`principal-architect`; a venture's `sounder` at `xhigh`), its blind draft beside wharf's `council run`, `examine`, a
  fresh synthesis, two `reviewer-high` passes merged, and the Receipt; `--light` refused with it. `bin/principal` is
  its council road (`run`, `examine`, `receipt`, `check`), recorded in the doc's folder, `<stem>/council/` (state.json
  before the council starts, council's Receipt kept in it; the papers and critiques under shuffled labels from
  `examine` on, once the draft exists, each critique keyed to them; every D-item, answer box, Decide line, open checkbox and docs/handoff/ path
  rewritten so autofinish reads none as an open ask, and `check` refuses one left anywhere in `<stem>/`, and any file there holding a login's shape; a draft or brief
  holding one is never copied); a refused run, a refused, failed or timed-out arm, or no council installed is
  recorded, said in the Receipt and exits 0, so the sounding goes on. `check` holds the doc's Receipt to the record.
  Cases: `tests/principal.sh` against a council stand-in, any OS.
- `pitch check`: `claims.retired` normalises the scanned paths before `check <document>` keeps that
  document's, so a `retired_scan` glob that climbs out of the root (`../notes/*.md`) is read there as the
  root's check reads it; a planted retired claim passed. The paths are normalised, never resolved through
  a link, and a file under the root named from no document's stem is read by every document's check too. The rule
  now fires on a scan that reads no file, a guard that compares nothing, and, with
  `claims.require_retired: true` (new, opt-in, default false), on an empty `retired` list. An adopter whose
  `pitch.json` has no retired claim stays green.
  `require_pins` and `require_retired` take `true` or `false` only; anything else, or a `claims` that is
  no object, exits 2.

- `/pitch` and `/captain` (pitch-skill-wording, 2026-11-02): where the skill is linked in by hand, the
  tool is the module's `bin/pitch` by its real absolute path (`realpath "<base directory>/../.."`, now in
  both skills' `allowed-tools`; `cd -P` before macOS 13), typed in a call of its own, bare, never a
  relative `../../bin/pitch` from the link (which an allow rule on the module path never matches); `/pitch`'s `description:` is quoted, so its frontmatter
  parses as YAML; its hand-over wires a project's check through `PITCH`, as config.md section 13
  does, never a bare `pitch` or one machine's path.

- sparks: a recording's WAV is this pass's own (`memo-<hash>-<pid>.wav`), not one per recording. Two passes of one
  login given the same recording at once (two inboxes of one speaker, or two CI jobs on one Mac) wrote one file, and
  afconvert failed -48 or -54 in one of them; the memo stayed in the inbox (runner-interference, 2026-11-02).

- The sounder's shared body (wharf's architects') sizes a step by the block rule and writes `· lines: <n>` on each
  step line (trim S4, 2026-11-02).

- Off a Mac, the check's two macOS-only lines say they are not run on the host and, in regatta, run by the pull request's
  macOS check, which `pr merge` waits for (node-lands, 2026-10-31).

- `sparks acts [--days N]` (routed comments S6): the ideas pool's fresh `status: new` notes and the owner's open promises in a meeting note's `## Promises` (`- [me] …` or navigate's `- <owner>: …`, the line's own owner only, a ticked `[x]` line not) as JSON, for keel's notes reader, each with `rel`, the path as every Mac reads it, and an id from `rel` and the words. No model; a note's `by:` is not read; a note's day is its name's date or its front matter's `date:`, never its mtime. Read on the Mac the ideas pool's configs name (exit 3 elsewhere, so one host cards a note); an unreadable registry reads nothing and exits 4, a confidential scope's repo is never read, and with an overlay but no `sextant/source` no pool note is read.

- `soundings refresh` reads dispatch's queue through wharf-runs' `queue_holds` (dispatch-queue S4): one
  `list --all --json` per refresh, not one `has` per entry, and a torn store holds only its own branches.

- `pitch` (renders S6): the commodore, the deck that is sent and read alone, built from the same
  ```` ```deck ```` fence as the admiral: a slide may add `detail`, `links` (`{"text", "url"}`) and
  `"admiral": false`, which the admiral never shows. `build <doc> --deck admiral|commodore|all` (a
  document's default: the admiral, and the commodore once its folder exists) writes
  `<stem>-commodore-deck/`; every deck named is built in memory before any is written. A `commodore`
  section in `pitch.json` holds its limits (50 words, link text counted; 6 blocks; 3 lines; a 40 px
  floor; `link_prefixes`, https by default), `layout.commodore` its sizes, `claims.commodore_must_appear`
  its pins, `naming.commodore_suffix` its folder, which joins `folder_deck_suffixes` and is read as a
  member of any list. 15 new rule ids (59): every admiral slide rule as `commodore.*`, and
  `commodore.links` (a link outside the prefixes, or a URL neither the document's body nor its sidecar
  names). Three rules widen for the commodore alone: `deck.external` passes its own `<a href="https://…">`,
  the pins read its own list, and the markup grammar admits an `<a href>` in a `p` (the fit estimate
  reads it as its paragraph's text). The sidecar takes `published.commodore_deck`; `renders` lists it;
  `calibrate render` lays its slides out too. This interpreter's `deck.generator-drift` build now runs
  in the checker's process (an `extra_interpreters` entry still runs as a subprocess): the suite went
  from 12 s to 4 s with 19 more failing roots. The review fixture gains a sidecar and a commodore deck.
  The suite runs 338 cases.
- `soundings refresh` leaves a scheduled entry whose branch dispatch's queue holds (`dispatch-queue
  has`: queued at fire time, dispatch-queue S3); only one in no queue goes back to `queued`. Any answer
  but 0 holds it, a crash's exit 5 included (S3's landing review, item 5).
- `pitch` (renders S3): the document holds every render's words (D2-A). The admiral deck's slides live
  in one ```` ```deck ```` fence at the document's end, which `build <doc>` reads (a first build makes
  the deck folder and a `deck.json`); a `slides.json` deck still builds, and one with both is refused.
  The fence is cut from what `admiral.invented-number` and the pins read, so a stale fence and a pin
  only the fence carries both fail. `memo <doc> [--check] [--replace]` writes the captain page from the
  document, refusing a block it cannot place by line; `review <doc>` holds a captain review to
  `skills/captain/TEMPLATE.md` with no config; `renders <doc> [--links]` lists the renders and their
  published links. 14 new rule ids (44): `captain.contract.*` (title, tokens, dark-scheme, dark-theme,
  background, script-version, css-load: the artifact page contract), `captain.generator-drift`,
  `captain.unplaced`, `review.title|sections|options|decisions`, `sidecar.stale`; a sidecar's asset may
  be the upload's `/_blob/<id>`. `pitch.json` gains `naming.deck_fence` and `memo.dark`. New skills
  `/pitch` and `/captain` with the review template; a second passing root (an invented captain review
  holding every shape the converter places). The suite runs 285 cases.
- `pitch` (renders S2): `calibrate glyphs|render [<root>] [--shots DIR]`, the export's calibrator,
  by hand only (Chrome and the network; no check calls it). `glyphs` no longer reads the table it is
  about to write, so a first measurement and a changed face run; `render` refuses a root with no
  admiral deck (exit 2) rather than passing it. `pitch.json` gains `publish` (`design_system`,
  `brand`, `images`, `asset_host`; a memo may load from `asset_host`) and `naming.sidecar_suffix`; a
  value outside its set stops the check (exit 2). The sidecar `<stem>.pitch.json` is checked when
  present: a 30th rule id, `sidecar.shape`, with a passing sidecar and a failing root. The method and
  the config reference are public as `skills/pitch/method.md` and `config.md`, the latter with a
  15-line pytest template. The suite runs 206 cases.
- New tool: `bin/pitch` (renders S1) — `check <root|doc> [--json]` holds a document's renders to
  the method (the captain page, the admiral deck, every folder and single-file deck; 29 rule ids,
  exit 1 on a finding, 2 when it could not run), `build <deck|doc> [--check]` writes an admiral deck from its `slides.json`,
  refusing the whole deck when a slide breaks a rule. Its rules, checker and builder are
  `bin/pitchlib.py`, stdlib Python 3.9; its config `pitch.json`, found at or above the root,
  `extends` kept. `tests/pitch.sh` builds one failing root per rule at run time and runs 170 cases.
- `agents/sounder.md`'s shared marker and head name wharf's `principal-architect` as the body's fourth
  head (principal tier S2, 2026-10-26); the body itself is unchanged.


- `/sextant` step 1, item 8 (self-tuning S5, 2026-10-27): models, prices and published evals bearing on a
  pin plumb's `trim` judges, each with a `- trim: <job> — <metric> — <arm>` line, the tag `trim` reads as
  its intake; the check proves the skill's example parses as that intake.
- The host rule is the core's (2026-10-24): `sextant-run run` asks `common.weekly_host("sextant")`,
  so its skip line says `sextant`, as weekly-run's does, where it said `/sextant`; `install.sh
  --schedule` asks `regatta weekly-host sextant` (the core found through `lib/find_core.py`) before the
  runner's dry run, which still has to plan a run. A real run's refusal (the rule's, no folder, no claude) posts one bulletin line
  through atlas, as weekly-run's does; atlas absent, the log line alone says it. A core older than
  the rule, or one that crashes in it, is such a refusal, never a traceback; `--schedule` refuses a
  folder that does not exist, as the dry run did.
- `sextant-run run` (2026-10-24): runs only on the host `aurora/host` names, weekly-run's host rule
  (`host_rule`), skipping elsewhere with a line; the deprecated `aurora/skip-hosts` keeps its old
  meaning while `aurora/host` is absent, with a line saying so; neither beside an overlay, or an
  empty, unreadable or many-line `aurora/host`, refuses (exit 1). `install.sh --schedule` refuses on
  a skip or that refusal, quoting it, and when the runner's dry run could not tell. A new
  `config-keys` lists `aurora/host`, so `regatta check` asks for it with aurora absent too.
- New skill: `/sextant` (B13), moved in from the overlay and scrubbed as it moved — no owner,
  host or folder: its paths come from `libexec/sextant-run where`, every peer runs as `<regatta>
  <tool> …`. Step 2c's calls (`soundings`, `pickup seed`, `dispatch`) go through the core's CLI.
- New tool: `libexec/sextant-run` (B13) — `where`, the skill's placeholders, and `run`, the weekly
  job's own runner when aurora is absent (G29): claude with the queue's reading verbs, every writer
  that starts work denied, capped at three hours.
- `install.sh --plist`, `--schedule [--dry-run]`, `--unschedule` (B13, G29): the weekly `/sextant`
  job — aurora's `weekly-run sextant` when it is installed, else the own runner; behind wharf-runs'
  launcher when it answers for the program. `--check` names the runner and the launch's peers.
- `soundings next` (G27): with `pickup`, `dispatch` or `keel` not installed, or SOUNDINGS_BY_HAND
  set, one `by hand` line per candidate — the `/sounding` the owner would type and its `mark …
  launched` — instead of commands.
- New tool: `bin/soundings` (the Sounding's S7) — the queue of proposals the owner chose to have
  sounded: `add` (the owner's pick, refused to an unattended run; `--now` records a launch now),
  `next` (three gates, three a week, five open, the `reset` / `reset+30` / `reset+60` stagger and the
  commands), `brief`, `mark`, `refresh`, `list`. The queue is `soundings.json` beside the ideas pool.
- `/sounding --yolo` and the sounder's `Reversible:` paragraph say what `keel yolo` takes since
  skipper modes: every bare pick, `no` and unmarked included, stopping only at no pick, a conditional
  or a reopened item (the skipper-modes landing review, 2026-10-22).
- council-papers-walled (2026-12-28): each `principal` verb asks `council wall` first: a caller outside the confidential scope a
  run reads, or a doc outside it, is refused (exit 2; 3 from `run --check`, with the ways forward) before anything is written or read.
- New skill: `/sounding` (the Sounding's S4) — the head by scope (`architect`, `sr-architect`,
  `sounder`), the stance (`firm:` or sounded), the two peers' lines in the brief, the lint and
  `reviewer-high` before the owner sees the doc, and three paths: full (`keel line`), `--light`
  (`keel light`'s questionnaire, also unasked when its check passes) and `--yolo` (`keel yolo`).
  Public: it quotes none of the shared body.
- New agent: `agents/sounder.md` (the Sounding's S1) — the architects' method on an idea outside any
  repo; its body is the architects' shared one, byte for byte (wharf's `tests/test_agents.sh`), so it
  stays off the allowlist until that body is scrubbed.
- New verb: `sparks related "<words>"` — the ideas pool grepped for a brief's words, dropped notes
  and friends' notes included, the `sparks` peer's `off` honoured (the Sounding's S3, carried from
  the overlay, 2026-10-21).
- Carried from the overlay (the wharf rename's S5, 2026-10-20): the launch word in `sparks` and
  `tests/sparks.sh` — `launch_git`, `CFG["launch"]` (the config's `land` key and `SPARKS_LAND` still
  read), a note that "goes to" the inbox rather than lands there.
- Sparks: a routed config with `"written": true` takes written notes from its inbox too — shaped
  by its own prompt, routed and filed like a recording, with the config's `"source"` on the note
  and `"notify"`'s `filed` text. Without the key a routed inbox stays audio-only, as before.
- roles: `sparks` files, and `sparks acts` reads, on the home of the registry's role `intake` before the ideas
  config's `host`; a closed role files nothing and exits `acts` 4. `install.sh --schedule` loads the weekly job on a standby too.

## 0.1.0 — 2026-10-19

- First cut: Sparks, the ideas intake, moved in from the overlay's `bin/sparks`, `bin/redactions`,
  `test_sparks.sh` (now `tests/sparks.sh`) and `bench/redaction/`. Verbs unchanged. The private
  defaults moved to the config dir: the config (`sextant/sparks.json`, `$SPARKS_CONFIG` still
  wins), the log path (`sextant/log`), the guarded source for redaction (`sextant/source`); the
  repos registry through the core's `repos_json()` (`SPARKS_REPOS` still wins), the projects
  folder from the core. `knowledge-commit` and `publish` are optional peers through
  `common.tool()`, each with a one-line fallback. New: `launcher.c.in` and `install.sh`
  (`--launcher`, `--check`, `--remove`) for a stranger's Mac.
