# sextant — head towards your North Star

Sextant is Regatta's strategy module: what you are aiming at, which ideas get you there, and which
of them get built. Today it holds its **ideas intake, Sparks** — ideas in, one note per idea out,
filed where the strategy reads them — **`/sounding`**, which tests an idea before anything is
built, and **`/sextant`**, the weekly pass that audits the layer against the world and starts the
soundings the owner queued. **`sextant north-star`** holds the strategy half's one private file: the purpose,
goals of any kind, caps, weekly ceilings and non-goals the owner decided. Candidates and the portfolio join this same plugin later; there is never a separate Sparks plugin.

| Piece | What it does |
| --- | --- |
| `bin/sparks` | a recording, a written note or an Apple Note → one Markdown note per idea, filed into a folder or a project; `sparks drop` atomically drops text or audio into the ideas inbox |
| `lib/startword.py` | deterministic start-word parser (`<head> <when>`), configured by `sextant/start-word` (default `cast off {when}`), cut before shaping and stamped on `start:` |
| `lib/proposelib.py` | advisory kind, home, size and held acts per idea, validated against closed sets and keel's held rules; ways and pick built by code |
| `lib/promiselib.py` | the check on the promises a model finds in a meeting (`ASK`, `check`: the quote was said, where and by whom), the rule that makes two sources' candidates one action, and a small fallback for when no model may run (`plain_promises`) |
| `lib/recordingslib.py` | ended-meetings reader and ownership planner behind `navigate recordings plan\|whose`: narrowed organization/own-list placement, missing confidential scope profile check, per-source-calendar survey counts, and mode-0600 opaque state rows |
| `lib/reccutlib.py` | recording cutter behind `navigate recordings add`: own-only gate before opening a file, two-looks whole-file check, unfinished-sync waits, deduplication, start-ordered parts and versioning, and FFmpeg through an opaque link in a mode-0700 folder |
| `lib/rectranscribelib.py` | the transcriber behind `navigate recordings transcribe`: Sparks' whisper binary, model and silence filter over the cut sound, in windows that end at a pause and overlap; a checkpoint per window, timed lines in `transcript.json`, the sound deleted after |
| `lib/recledgerlib.py` | a meeting's ledger, `actions.json`: candidates from the transcript, navigator's lines, the captions and a vendor's notes on one clock, one entry per action with a key minted once, each disagreement kept, and the pairs no rule can judge left waiting |
| `lib/reclivelib.py` | whether a meeting holds this Mac (navigator running, the calendar, the microphone); any sign that cannot be read holds too |
| `bin/navigate` | the navigator: a meeting's live page fed by the mic and a brief, its notes, the launch link beside each calendar invite (`navigate --help`). It reads the organization profiles from `sextant/organizations`; without a folder there no meeting is taken as the owner's own. Held from the public copy until its publish review |
| `bin/redactions` | what Sparks' redaction step hid, per recording, and putting it back on the owner's word |
| `launcher.c.in`, `install.sh` | the launchd job that runs Sparks on a Mac, and the small launcher Full Disk Access is granted to |
| `bin/soundings` | the sounding queue: the proposals the owner chose to have sounded, three a week and five open at most, each started by Sextant at the weekly reset with the week read when it fires |
| `bin/sextant` | `sextant north-star init\|show\|check`: the deployment's North Star, `sextant/north-star.json` in the regatta config dir (a link to wherever the owner keeps it). `init` imports what is decided (the builds and soundings caps, the three weekly ceilings in the owner's units, goals from a Markdown file's Goals bullets, the ventures' gates) and infers nothing; `show` prints the optional `purpose` first, then each ceiling in both columns from `cost-ratio.json`; `check` exits 0 (strategic allocation permitted), 3 (no complete goal or no file: maintenance runs, strategic allocation is blocked) or 4 (unusable). Never validated by the core's config check: a typo fails only this verb |
| `bench/redaction/` | can a classifier find what a memo should not put in git? Five arms over an invented corpus |
| `skills/sounding/` | `/sounding <idea> [--light] [--yolo] [--principal]`: one architect-family agent picked by scope (`architect`, `sr-architect`, `sounder`) sounds the idea — a Landscape of what exists, a one-line Verdict — and the doc reaches the owner in full, as a chat questionnaire or with its reversible picks taken unattended; `--principal` runs `principal-architect` (a venture: `sounder` at `xhigh`) beside the council, a fresh synthesis, two `reviewer-high` passes and a Receipt |
| `bin/principal` | `/sounding --principal`'s council road: `run` (wharf's `council run`, beside the head's blind draft), `examine`, `receipt` (the council's rows for the doc's Receipt) and `check` (the doc's Receipt against the record), kept in the doc's folder, `<stem>/council/`; `run --check`, the preflight that stops the sounding before any head is spawned when any arm would not start (exit 3); `run` and `examine` stop at any failure (exit 4), naming each and its fix, every asset kept: `run --redo ARM` and `examine --arms ARM` redo only what failed, and `keep` puts the blind draft into the record; an arm the gate table turns off is the Receipt's stated limitation, never a stop |
| `agents/sounder.md` | the sounder: an architect for an idea outside any repo — a venture, a pitch, a tool to build or adopt — held to the gates the owner's ventures README names, with what keeps it going (who gives what) and a smallest test |
| `skills/sextant/` | `/sextant`: the weekly pass — research what changed, for the North Star's goals too, review the layer against it, adopt the small things, log the rest with verdicts, measure, and start the queued soundings (step 2c); unattended once a week |
| `libexec/sextant-run` | `where` (the paths `/sextant` uses: the core's CLI, atlas's layer and vault, the ideas pool, the North Star's file, plumb's usage reports, the owner's name) and `run` (the weekly job's own runner when aurora is not installed); off PATH, `regatta sextant-run …` |
| `bin/pitch`, `bin/pitchlib.py` | a document's renders held to one method: `pitch check <root\|doc>` refuses a deck or page that breaks a rule (words, type, fit, contrast, the page contract, claims the document makes, a captain review's shape, the sidecar), `pitch build <doc\|deck> [--deck admiral\|commodore\|all]` writes the admiral deck (spoken) and the commodore deck (sent, with links) from the ```` ```deck ```` fence at the document's end (the admiral also from the export's `slides.json`), `pitch memo <doc>` writes the captain page from the document, `pitch review <doc>` holds a captain review to its template, `pitch renders <doc> [--links]` lists the renders and their published links, `pitch publish <doc> [--render captain\|commodore\|admiral\|all] [--dry-run]` deploys checked HTML to spacesheep from the document's checkout, `pitch calibrate glyphs\|render` measures the deck's face and holds the fit estimate to headless Chrome (by hand, never in a check); config in `pitch.json` |
| `skills/pitch/` | `/pitch <doc> [captain\|admiral\|commodore\|all]`: a document rendered for its readers, the page read in full, the commodore deck sent and the admiral deck spoken over, built never typed, published only to spacesheep, the page first, a space id and URL per render in the sidecar; the decks are HTML pages (save HTML or print PDF, no native PPTX download). `method.md` is the method behind every rule, `config.md` every `pitch.json` key, the sidecar's shape and a pytest template |
| `skills/captain/` | `/captain <topic\|doc> [--for <reader>]`: a captain review, one document for the person who decides, written first in `TEMPLATE.md`'s shape (the answer, the plan with its dated steps, where things stand, why not another way, a D-list), fact-checked, then rendered by `/pitch` |
| `tests/check.sh` | the suite (macOS: it records real audio with `say`), the bench's `--help`, the launcher compiled, the queue's, the weekly job's, the North Star's and `principal`'s suites |

Install, from a clone (the shell and launchd face): `sh modules/sextant/install.sh --check` says
what is found, `--launcher` builds and schedules Sparks' job, `--remove` takes it out;
`--schedule` loads the weekly `/sextant` job (`--dry-run` prints its plist first, `--unschedule`
takes it out). As a plugin:
`claude plugin marketplace add <this repo>`, then `claude plugin install sextant@regatta` (it
needs the core, `regatta`); the plugin puts `sparks`, `redactions`, `soundings`, `sextant` and `pitch` on the Bash PATH.

The sounder's shared architect instructions use **step** for each unit of a blueprint,
matching Course action plans and the fleet's briefs.

## Sparks, the ideas intake

An idea arrives any of three ways, and each ends as a note:

1. **Spoken** — a recording lands in an inbox folder: an iCloud Drive folder a Shortcut copies
   Voice Memos into, or the Mac's own Voice Memos library (`"voice_memos"` in the config; an
   Action Button set to Voice Memo is then the whole capture). `whisper.cpp` transcribes it on
   the Mac, verbatim, in whatever language was spoken (`brew install whisper-cpp`, one model in
   `.cache/whisper` in the home folder). Optional: without whisper, recordings wait and written notes still file.
   Another tool may drop a recording there too (telegram-rig does with your voice notes, `.ogg`).
2. **Written** — a `.txt`, `.md`, `.rtf` or `.html` dropped into the inbox takes the same path
   minus whisper: in a `"split"` config, or a routed one that says `"written": true` (an inbox
   another tool writes notes into, a meeting's say; the note carries the config's `"source"`). That
   tool writes each note as a dot-file and renames it when whole: a dot-file waits.
3. **Apple Notes** — with `"apple_notes"`, each settled note in one folder (say `_ideas`) is
   exported into the inbox and moved to a second folder, so an idea is typed on any device.

Then one `claude -p` call, no tools, shapes the words into a note (a title, a summary, one
section per topic, translated as the prompt asks); with `"split": "topics"` each topic becomes
its own note with `status: new`. With `"route": true` a second, read-only call picks the project
and folder from the repos registry, and the note lands there through a pull request; otherwise it
lands in the config's `notes` folder. Nothing is deleted: the audio moves to an archive outside
every repo (audio is not text), and what a note proposes binning waits for a person.

**The config** is a JSON file in your own private place, never in this repo:
`$SPARKS_CONFIG`, else `sextant/sparks.json` in the regatta config dir (`$REGATTA_CONFIG`, else
`.config/regatta` in the home folder) — a link to wherever you keep it. The keys, with an example, are in
`bin/sparks`'s header: `inbox`, `notes`, `archive`, `prompt` (a file beside the config),
`language`, `split`, `route`, `written`, `source`, `host` (the one Mac that runs it; an inbox several Macs see must name it), `also` (more configs the same
job runs after this one), `redact_approved`, `apple_notes`, `voice_memos`, `intake`, `notify`, `publish`, `starts` (the
inbox's own files may carry the `memo` road) and `drop` (the inbox `sparks drop` writes into first).

**Command intake** runs before the inbox is listed, after the host check and under the config's
pass lock, so notes it writes can be filed in that pass:

```json
"intake": [{"command": ["<path-to-reader>", "ideas"], "label": "message ideas"}]
```

Each command is an argv list, with a nonempty label, run in order without a shell and with no
stdin. Stdout and stderr go directly to the Sparks log. An exit failure, missing command,
malformed entry or 60-second timeout (startup and execution together) adds one status line; the remaining commands and pass
continue. A timeout kills the command's process group. SIGINT, SIGTERM, SIGHUP or SIGQUIT sent to
the pass — or to `--chain`, which forwards the signal to its active pass, waits boundedly for it
to stop its intake group and starts no remaining config — kills that group before it exits and
releases its lock; cleanup never waits indefinitely to reap a child. A SIGKILL sent to the pass
itself, or the chain's own to a pass that does not stop, still leaves its intake running in its
own group; a SIGKILL of the chain leaves its pass running. Under `--chain` a command the pass
starts, `notify` among them, must finish before it returns or start in a session of its own:
what it leaves in the pass's group ends with the pass.
`--dry-run` reports the planned intake
without running it; lookup calls such as `--inboxes` never run intake. `SPARKS_INTAKE` overrides
the list as JSON (`[]` disables it for a run).

Under the launcher, these children inherit its Full Disk Access: use only trusted commands
from the private config, and have them report counts and status rather than private message
text. A command must not daemonize: one that starts its own session or process group escapes
the timeout and the cancel. This key needs no launcher rebuild or additional grant. Each `also`
config runs its own intake on its configured host, under its pass lock (its own where the config
names its own `state`).

**Private values** come through the config dir, one file each, written by whoever installs the
modules: `sextant/sparks.json` (the default config), `sextant/sextant.json` (a second root
config `redactions` reads), `sextant/log` (the log file's path, one line; else
`Library/Logs/sparks.log` in the home folder), `sextant/organizations` (the folder of organization profiles
`navigate` reads, one `<name>.md` each; an empty folder means none), `sextant/recordings-own` (optional list of the
owner's own contact addresses for `navigate recordings plan`; absent fails closed so unprofiled guests ask), `sextant/source` (the guarded source a recording counts as for
the core's model gate; where an overlay is installed it is required, and without it redaction
refuses rather than send under a name the gate does not guard) and `sextant/start-word` (optional;
lines joined into one `<head> <when>` template, defaulting to `cast off {when}`; a configured template
without `{when}` is refused).

**Start word and `sparks drop`**: `sparks drop --text | --audio [--source ROAD] [--start WHEN] [--config PATH] [--dry-run] [--json]`
writes a dot-file and renames it into the ideas config's inbox (the reachable config with `"drop": true`,
else a topic-split one with `"starts": true`, else the first topic-split one, else the root's; a named
`--config` is that file alone, its `also` not walked) beside a dot-file sidecar carrying its capture
road and any explicit `--start`; an editor's text also names this host and the digest of the path it was dropped at, so
that helm knows where to ask for its proof (a hint: it proves nothing). A text drop into an audio-only inbox (neither `"split": "topics"` nor
`"written": true`) is refused. Before shaping, `sparks` parses the start word through `lib/startword.py`,
cuts a parsed clause so shaping never sees it, and stamps `start:` in front matter with `when`, `strength`
(`clause` or `trailing`), `mode` (`spoken` or `typed`), and `road` (`--source` for a drop, `memo` only for an
inbox whose config says `"starts": true`, `inbox` for an unopted inbox, `unattended` for an unattended caller
whatever it passes). A memo split into several notes stamps none. A time already past when the pass reads it
(an Apple Note's export keeps its creation time) stamps `unparsed` and keeps the clause; a start word the parser
cannot read never holds the file: it is filed with no stamp. A copy of words filed already is archived as before,
and the pass says when its explicit `--start` was not applied. A `transcript: note` block shows the text after
the clause is cut. The road is the inbox's word, not proof of a person: a later step that starts work on it
checks it against something a process of the login cannot make.

**Proposals**: each filed topic gets one tools-disabled call on `sparks.propose`. The model supplies
only `kind` (`code`, `design`, `venture`, `task`, `question`, `none`), `home` (a candidate project or null),
`size` (`docs`, `xs`, `s`, `m`, `l`, or null), and `held` (`buy`, `send`, `schedule`, `publish`, `deploy`,
`delete`, `other`). Missing keel, an off or failed call, unknown fields, or an invented home leaves
the note filed without a proposal; `none` does too. Keel's held rules are a floor that adds: a held
act the model left out joins `held` and every way's owner steps. Code builds `ways` and a `pick`
way id; each way has `id`, `label`, `does`, `road`, and `owner_steps`. The single-line JSON `proposal:`
front-matter field is revalidated by `sparks acts`, which exports it beside any `start` on note items.
Estimates, answers and starts belong to the backlog; a proposal grants none of them.
The owner's `## Your notes` section stays local and is omitted from proposal prompts, including
after a redaction release; the held floor still reads the complete body written to the note.

**Redaction**: a split config with `"redact_approved": {"<vendor>": "<the owner's quote>"}` sends
the verbatim transcript, sentence by sentence, through the core's gate row `sparks.redact` before
Claude sees a word; flagged sentences become markers, the originals stay in a sidecar beside the
audio, and `redactions show / release / done` is the review. A missing quote, a row that is off or
a classifier that fails: nothing is shaped, the audio waits.

**The launcher** (`install.sh --launcher`): macOS keeps a launchd job out of iCloud Drive and
Google Drive unless the job has Full Disk Access, which TCC grants to the program the job starts.
`launcher.c.in` is that program, built with the script's and the config's paths compiled in, and
signed ad hoc. It needs two grants, which `--launcher` names after every build: Full Disk Access,
and Automation for Notes (only if a config reads Apple Notes). A rebuild loses both, so the build
runs only when its stamp — the template, both paths and the signing identifier — changes. The job
runs `sparks --chain` when an inbox changes and every 15 minutes. For its Claude calls, `sparks`
asks lighthouse's `account pick --repo` against the vault repo (passing `CLAUDE_CONFIG_DIR` through
`gate.claude_env()`) unless `CLAUDE_CONFIG_DIR` or a login token is already set, falling back to
the current environment with a log line when the tool or an eligible login is missing.

**Messages**: want a text when a recording arrives and when it is filed? Point the config's
`notify` at any command that texts you (a messenger with its own `install.sh` and Messages grant).

**What was already said**: `sparks related "<words>"` lists every note and proposal in the ideas
pool — the notes folder of each topic-split config, its `proposals/` and `research/` — that mentions one of
the words, whole words with a plural, most words matched first, then newest. A grep, no model;
dropped notes and a friend's count like the owner's. An architect agent runs it before it designs.
With `"sparks": "off"` in an optional `regatta/peers.json` in the config dir (`$REGATTA_PEERS`) it reads nothing and
says so in one line.

**What may be asked of the system**: `sparks acts [--days N]` prints, as JSON, the ideas pool's fresh `status: new` notes (14 days by default, a note's day its name's date or its front matter's `date:`) and each open promise the owner made under `## Promises` in a meeting note under a candidate repo's `docs/meetings/` (`- [me] …`, or navigate's `- <owner>: …` with `regatta/owner`), never from a note that has `## Actions`, nor from prose outside that section: the candidates a reader may turn into a card (keel's `routed notes`). A pool note whose front matter says `promise:` `plain`, `soft` or `accepted` carries that word as `promise`. No model. A note's `by:` and its git author are not read, since neither is the owner. It reads on the Mac the ideas pool's configs name and exits 3 on any other, so one Mac cards a note; an unreadable registry reads nothing (exit 4), a confidential scope's repo, a published repo and the vault's own are never read, and with an overlay but no `sextant/source` no pool note is read. A meeting note the router left in the vault's inbox is not read: it has no repo for a run. The same `peers.json` switch turns the pool read off. `sparks acts --key note-ID` prints that one note alone behind the same fences, its text whole rather than cut at 1,500 characters (its id hashes that text, so a reader can check it), and exits 5 when no fresh note it could read has the id. It alone adds `capture`, the private evidence of what the note was filed from (idea-start S13): never copy it to a shared surface.

## The weekly pass, `/sextant`

Once a week (Monday 02:00 unless the installer says otherwise) launchd starts `/sextant`
unattended in atlas's layer. It reads the previous entry first, so findings compound: research
along a fixed checklist, a verdict per finding (ADOPT, at most three, made in a worktree of their
own and launched reviewed; PROPOSE for the owner; WATCH; REJECT), the ideas backstop (2b), the
sounding queue (2c), the numbers, then one entry, `sextant/<date>.md`, launched through a pull
request. Every path it uses comes from `libexec/sextant-run where`: nothing in the skill names an
owner, a host or a folder.

Who runs it (the design's G29): **with aurora installed**, its `weekly-run sextant <layer>` — the
allow and deny lists the unattended session runs under, the check that the entry launched, the
retry on an unreachable API. **Without aurora**, this module's own runner, `sextant-run run`:
narrower on purpose, since it carries none of weekly-run's writer guards — it allows the queue's
reading verbs, the numbers and `knowledge-commit`, and denies every writer that starts work.
Either way it runs on one host: the home of the registry's role `night`, else the one the config key `aurora/host` names
(the core's host rule, `regatta weekly-host`; aurora's README); every other host skips with a line, and `install.sh
--schedule` refuses there, a standby of the role apart. Sparks files on the home of the role `intake`, else on the ideas config's `host`;
a config that names no `host` is filed by the Mac it is on, whichever holds the role
(a root's `host` still gates its whole `--chain`); where it routes, its notes wait while the registry does not read.
`install.sh --plist` prints the job for an installer that loads its own agents; its knobs (label,
log, the weekly-run path, the folder, the slot) are in the script's header.

Step 2c starts a queued sounding through three peers: wharf-runs' `pickup seed` and `dispatch
--at reset --if-room`, and keel (the sounding's own hand-over). **With any of them absent** — or
under the own runner — `soundings next` gives each candidate one `by hand` line instead of
commands: the `/sounding` the owner would type, and the `soundings mark … launched` that records
it (the design's G27). The pass carries that line to the triage file; nothing is started.

## Optional peers

Each is found through the core's `common.tool()`; absent, the pass says so in one line and the
note is still filed.

| Peer | What Sparks uses | Without it |
| --- | --- | --- |
| atlas (`knowledge-commit`) | commits the notes in the vault they were written to | "vault commit: atlas not installed" |
| lighthouse (`account`) | picks the Claude login for the vault repo when `CLAUDE_CONFIG_DIR` and login tokens are unset | falls back to the current Claude environment with one log line |
| lighthouse (`publish`) | `"publish": "vault"` copies what the pass wrote to a shared drive | "publish: lighthouse not installed" |
| a messenger (any command) | `notify`: a text to the owner | no texts |
| aurora (`weekly-run`) | runs the weekly `/sextant` with its lists, launch check and retry | the module's own runner, which starts no work |
| wharf-runs (`pickup`, `dispatch`), keel | step 2c seeds and schedules a queued sounding | `soundings next` prints the owner's line instead |
| keel (its held-class rules) | the floor under each proposal's held acts | notes are filed without a proposal |
| keel (`safe_svg`, figure reader, `mermaid_svgs`) | `pitch memo` embeds a standalone local SVG image line from the doc's own `<stem>/` folder (up to 4 MB), with its alt as caption, or draws a Mermaid fence at build time | figures are reported unplaced by line; prose still renders. Mermaid also stays unplaced where drawing is unavailable |
| keel (its shared page privacy policy) | `pitch publish` checks registry and guarded-document rules, and keel's `keel/never-mirrored` list (the document, a figure it links, a file a render is made of), before deploying open documents; Team publication is unavailable | publication refuses in one line |
| atlas (`knowledge-commit`, its layer and vault keys) | `/sextant`'s worktrees, its launch, where it works | `where` says MISSING and the pass stops |

The model for each call is a row in the core's gate table (`sparks.shape`, `sparks.route`,
`sparks.propose`, `sparks.redact`). The core's default table carries all four (redact off, the rest on Claude), so a
stranger's install runs them as they stand; your own table — `regatta/models.json` in the config dir, which wins
over the default row by row (a site it lacks runs the core's row) — changes any of them, for example:

```json
"sparks.shape":  {"kind": "generate", "provider": "claude", "model": "sonnet", "when_off": "fail"},
"sparks.route":  {"kind": "generate", "provider": "claude", "model": "sonnet", "when_off": "skip"},
"sparks.propose": {"kind": "generate", "provider": "off", "when_off": "skip"},
"sparks.redact": {"kind": "classify", "provider": "off", "when_off": "fail"}
```

`sparks.redact` off with `when_off: fail` refuses every pass of a config that asks for
redaction; give it a classifier (and the config its `redact_approved` quote) to turn it on.

## Without GitHub

Sparks needs GitHub: it files each note through a pull request it merges itself. On a plain git
remote the note's branch is pushed and left there unmerged; with no remote nothing is filed. The pass
says which in one line.
