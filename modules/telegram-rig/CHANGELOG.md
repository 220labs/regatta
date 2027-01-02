# Changelog — telegram-rig

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- Switching to the comms book (imessage-book-split S15): `comms migrate --rig telegram --check` previews it and `--rollback` the way back; the
  refusals on the book now name them. `install.sh --check` also says when the scheduled job would not find comms: `owed` on the old
  list, its exit kept, and a failure on the book.

- One count per bot send (imessage-book-split S14): on the comms book `send --self` takes its place in comms' send ledger before
  the request, and settles it by Telegram's answer; a send not proved, or cut short, counts. An unattended send past the
  account's daily `cap` (10 unless the book says otherwise), a ledger or a confidential scope's book that does not read, and a comms too old to
  count each refuse it with no request, and `check` says so; `ideas` still runs. Nothing changes on the old list.

- The comms book (imessage-book-split S13): `send --self`, `ideas`, `chats`, `read` and `send --to` ask comms' switch
  before a credential or a request. Nothing changes until Telegram's list is switched, but for one `owed` line in
  `check` where the book, or a comms that is installed, does not answer. A book that never answers also costs each
  such verb 20 seconds, 40 where it starts again under the venv's python, and a `comms/on-book.json` that does not
  read refuses all five. On the book `send --self` and `ideas` need one valid public account and a caller outside
  every confidential scope, and the other three refuse; a switched list that does not read refuses all five. `setup`,
  `api set`, `login` and `bot` never ask. comms is asked in a process the rig stops waiting for after 20 seconds, so a
  book behind a drive that never answers cannot hang the scheduled intake. Where the job would not find
  a comms that knows the switch, as this session does, `install.sh --schedule` says so as `owed`, and refuses once the list is on the book. A
  plugin's job outside the default config folder now names that folder: run `install.sh --schedule` once more there.

- Saved Messages intake (S8): set `ideas.chats` to `["self"]` on a host with its own session, then run
  `check --as-job` and `ideas --dry-run`. The first run starts the cursor at the newest message and files
  nothing (`ideas --backfill N`, attended, files the last N); later runs of the existing schedule read text
  into `telegram-self-<id>.md`, oldest pending first in batches of 200, leaving forwards and messages sent
  through a bot, with a durable local cursor, the shared session lock and the existing timing log/report. Only this account read runs unattended; other user verbs still refuse.
  `check` names the selected road and the bot fallback (remove `ideas.chats`); on the intake's host it fails,
  naming each, when the user road's app, venv or session is missing. No new Telegram call type, reaction or read acknowledgement.

- Robot signature (owner, 2026-12-08): `send --to` appends a blank line and the robot's signature (`comms/signature`, by default `🤖 sent by an agent`, with any `@` before a handle dropped so Telegram never links `@acct-robot` as a mention of `@acct`) to a message to another chat (comms' `sign`, loaded through the core when it is there; with no comms the caller is non-household and the generic fallback line signs). Idempotent; `--to self` (Saved Messages), the bot road's `send --self`, a text ending in a marker from `comms/signoffs` stay unsigned (no per-message opt-out), and a household caller (`comms/signature-unsigned`, or when absent any registry scope holding `household`, which keeps its own sign-off) is never signed. Saved Messages named by its `#N` is signed: name it `self`. `lib/find_core.py` is the family's copy.

- The user road (S5 of the telegram-rig design, 2026-12-07): `setup [--check|--dry-run]`, `api set`, `login`, `chats`,
  `read` and `send --to` over Telegram's user API through Telethon 1.46.0, in a venv of the rig's own that `setup` builds
  from `requirements.txt` by sha256 (pyaes from its hashed sdist, unpacked, so nothing unhashed runs); the user verbs
  re-exec under it and the bot road never imports it. One adapter class makes the rig's five calls and no others (who
  am I, the dialog list, a history, a send, one message by id; Telethon's connect adds its handshake and update state),
  with no Markdown and no read receipt, one user verb at a time on a host; a FLOOD_WAIT is reported
  with its seconds and never retried. `send --to` exits 0 only when the message reads back with the same text. Chats
  are named by title or a local `#N`, and a phone-shaped name shows as `(number hidden)`. `api set` and `login` read on
  a terminal without echo; the user verbs and `login` refuse an unattended caller; the session is a 0600 file of this
  host's own, refused as a link or under a synced folder, and never overwritten. `check` reports both roads. The suite
  runs on a fake adapter and reads the real adapter's call list from its source; `tests/live.sh` is the opt-in proof.
- Scheduled intake, lag report, and skill (S3 of the telegram-rig design): `install.sh` with `--check`,
  `--schedule`, `--unschedule`, and `--dry-run` (every 15 minutes via launchd on macOS or a systemd user timer on
  Linux), running `telegram-rig check --as-job` (which writes and removes a dot-file in the inbox) and
  `ideas --dry-run` first; `ideas --report [--days N]` summarizing runs, counts, and message-to-filing lag from
  `$REGATTA_STATE/telegram-rig/ideas-log.jsonl` (times and counts only, never text); `skills/telegram/SKILL.md`
  with third-party send rules; and README documentation for Sparks' `notify`.
- `install.sh --schedule` refuses (exit 2) while the main checkout's `telegram-rig` differs from the one its pre-checks
  ran, and `--check` says so; on Linux `--check` owes linger when it is off and `--schedule` turns it on with
  `loginctl enable-linger` or refuses with the sudo line; `--check` owes a failed last run (launchd's last exit code,
  systemd's Result) with the log's folder; `check --as-job` judges the bot road alone, as the scheduled job runs it
  (S3's fix round, after S5's user road landed first).
- `install.sh --unschedule` keeps the plist when `launchctl bootout` fails (any exit but 0, 3 or 113) and keeps the
  systemd units while the timer stays active after disable or the user manager cannot be asked, exiting 1, so `--check` still sees a job that may be
  polling; clock's default script list holds `dev.regatta.telegram-rig.ideas` (an overlay's `wharf-runs/clock-scripts`
  replaces that list and must name it too) (S3's landing review).
- First release, the bot road (S1 of the telegram-rig design, 2026-11-26): `telegram-rig check|bot set|bot pair|send
  --self|ideas` over the Bot API, on the standard library alone. A bot the owner makes takes ideas typed to it into
  a Sparks inbox, one note per message with the message's time, a reaction as the receipt; only the paired owner's
  own text in the private chat is filed, and everything else is counted and left. Each run reads up to 100 updates Telegram holds,
  records what it filed and confirms in the same run, so no stored offset can pass over a quiet week's random update
  id or a new bot's, and a replayed update never files twice; one run at a time per host. `send --self` exits 0 only on the
  Message Telegram returns. The token is typed without echo on a terminal into a 0600 file that no verb prints;
  `bot set` and `bot pair` refuse an unattended caller. Its suite runs on a stub Bot API that refuses a method or a
  parameter the reference lacks.

- Voice notes: `read` prints a voice or round video note as `[voice 0:42] <transcript>`, made on this Mac by afconvert and
  whisper.cpp from audio that is gone when the verb ends, with a `voice` field of its own in `--json`. The newest 10 a run,
  each up to 15 minutes and 20 MB; one that cannot be transcribed prints with the reason. `ideas` files your own voice notes
  into the Sparks inbox as `.ogg`, on both roads, and words typed under one as a note beside it; one whose download fails
  is asked for again on each run (exit 2) while later ideas file, and `check` names one that a change of host, road or
  pairing left with no run to ask for it. One Telethon call is added, `download_media`; no read receipt and no "listened" mark is sent. `check` says
  whether this host can transcribe.
