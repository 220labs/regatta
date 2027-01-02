# telegram-rig — your Telegram, from a session

telegram-rig turns the ideas you type or speak to a bot of your own into Sparks notes (sextant's ideas intake),
and lets a session message you back on Telegram. On a Mac you sit at it also reads your own chats and
sends as you, through Telegram's user API. It is the second messenger rig, after whatsapp-rig, with the
same verbs, flags and exit codes. Two roads: the bot (`check`, `send --self`, `ideas`), with no dependency
and nothing of your account; and the user road (`chats`, `read`, `send --to`), through Telethon, on a
session of your account that one host holds. That session can also take ideas from Saved Messages.

| Piece | What it does |
| --- | --- |
| `bin/telegram-rig check [--as-job]` | both roads and the selected ideas intake; `--as-job` requires only that intake's credentials and proves its inbox writable with a dot-file; exits 0 when ready (missing user credentials fail only when ideas needs them) |
| `bin/telegram-rig bot set` | reads the bot's token on a terminal without echo, has Telegram vouch for it, and keeps it in a 0600 file |
| `bin/telegram-rig bot pair` | prints a `t.me` link; the account that taps Start with it becomes the bot's owner; `--wait S`, `--replace`, `--skip-backlog` |
| `bin/telegram-rig send --self TEXT` | a message from the bot to you; exits 0 only on Telegram's own copy of it, 3 if that never comes; `--dry-run` |
| `bin/telegram-rig ideas` | files your text and voice notes from the bot or Saved Messages into a Sparks inbox; the bot reacts as your receipt; `--dry-run`, `--report [--days N]` |
| `bin/telegram-rig setup` | the user road's venv: Telethon and its dependencies, each by its pinned sha256; `--check` (the pins, the venv, how old PyPI's newest Telethon is), `--dry-run` |
| `bin/telegram-rig api set` | reads your app's `api_id` and `api_hash` on a terminal without echo into a 0600 file |
| `bin/telegram-rig login` | signs this host in to your account: the number, the code and the two-step password typed without echo; the session a 0600 file of this host's own |
| `bin/telegram-rig chats` | your chats in Telegram's order, pinned first, each with a local `#N`: unread count, kind, name; `--limit N`, `--match TEXT`, `--json` |
| `bin/telegram-rig read --chat NAME\|#N\|self` | one chat's messages, oldest first, a voice or round video note as its transcript; no read receipt; `--last N` (default 20), `--since 6h\|2026-12-01`, `--json` |
| `bin/telegram-rig send --to NAME\|#N\|self TEXT` | a message as you; exits 0 only when it reads back from Telegram with the same text, 3 otherwise; `--dry-run` |
| `install.sh` | schedules the 15-minute intake job (`--check`, `--schedule`, `--unschedule`, `--dry-run`) via launchd on macOS or a systemd user timer on Linux |
| `requirements.txt` | the user road's pins: Telethon, rsa and pyasn1 by version and sha256 |
| `skills/telegram/SKILL.md` | `/telegram`: send to yourself, pull ideas, and keep third-party message rules |
| `tests/check.sh` | the suite: a stub Bot API on the loopback address, a fake of the user API in place of Telethon, `install.sh` on a scratch home, which list each verb runs on (`tests/book.py`), and voice notes on stand-ins for afconvert and whisper (`tests/voice.py`); macOS and Linux |
| `tests/live.sh` | opt-in, attended, never in the check: the real adapter on your account (five chats, Saved Messages read, one send there proved) |

## The bot road: how Telegram is reached, and its limits

- **A bot of the rig's own.** You make it at BotFather. Its token opens that bot's chats and nothing else:
  not your account, not your chats. A bot cannot list chats or read history, so the bot road has no `chats`
  or `read`; it sees only what is sent to it. A bot that already has a webhook (a bot another tool serves)
  cannot be polled: `check` fails on it, and `ideas` refuses.
- **Only you count.** Anyone can find a bot and message it. `bot pair` fixes the one account whose messages
  count. `ideas` files only what that account typed or spoke (a voice note) in its private chat with the bot.
  Everything else is counted and left: anyone else's message, a forward, an edit, a command, a group message,
  a photo, a round video note or any other media, and a voice note over 20 MB (the most the Bot API hands
  over). No one else is ever answered.
- **24 hours.** Telegram keeps an update the bot has not fetched for 24 hours at most. So the intake runs
  on a schedule, and `check` fails on the intake's host when its last run is over 12 hours old.
- **One poller.** Two hosts polling one bot would split the ideas between them. `ideas.host` names the one
  host, spelt as its short name (case aside); `ideas` refuses anywhere else, and runs once at a time there.
- **Proved** means Telegram returned the sent Message, with the same text, in your chat. A message is
  never split: text over Telegram's 4,096 characters (counted as Telegram counts them) is refused.
- **Never printed by the bot road:** the token, a message's text (by `ideas`; `send` prints only a count) and anyone's name.
  Telegram's own error words are quoted with the token cut out.
- **Not end-to-end encrypted.** A chat with a bot is a cloud chat: Telegram's servers hold its text.
- **The owner's hands.** `bot set` and `bot pair` are yours. Both refuse under an unattended marker
  (`REGATTA_UNATTENDED`, `CLAUDE_UNATTENDED`, `AUTOFINISH_CALLER_UNATTENDED`), so a run can never change the
  token or who the owner is, and `bot set` reads the token only on a terminal. `check`, `send --self` and
  `ideas` run anywhere.

## Setting up the bot road

1. In Telegram, open BotFather, send `/newbot` and follow it. It gives you a token.
2. In your own terminal: `telegram-rig bot set`, and paste the token at the prompt. It does not show as you
   type. The token goes to `$REGATTA_CONFIG/telegram-rig/bot.json` (by default `.config/regatta` in the home
   folder), mode 0600. A looser mode, or a link in its place, is refused.
3. `telegram-rig bot pair`, then open the link it prints on your phone and tap Start. A bot already
   holding 100 or more unread messages may hide your start behind them: `bot pair --skip-backlog` confirms
   them away first. It is refused while an owner is paired, whose unfiled ideas may be among them: run
   `telegram-rig ideas` first, then `bot pair --replace`. Pair, and re-pair with `--replace`, on the host
   that runs `ideas`: that host holds the owner its runs judge by, and after a re-pairing elsewhere it would
   read the new owner's ideas as a stranger's and drop them once the start is ten minutes old. `--replace`
   is refused on a host whose config names another `ideas.host`.
4. `telegram-rig send --self "paired"` arrives on your phone from the bot.
5. Now keep a copy of `bot.json` where you keep secrets, and copy it to each other host that sends: only the
   file as it is after pairing holds the owner, so a copy made before step 3 reads as not paired. Copy
   `config.json` beside it too, with `ideas.host` set (below): it is what lets a host know it is not the
   intake host, and refuse a re-pairing there.

## Ideas into Sparks

Point the intake at a Sparks inbox that takes written notes (a routed config with `"written": true`, see
sextant's README). The config names the one host that polls the bot; put it on every host that holds
`bot.json`, where `ideas` and `check` leave another host's inbox alone:

```json
{"ideas": {"inbox": "/path/to/a/sparks/inbox", "host": "<that host's short name>"}}
```

The config lives at `$REGATTA_CONFIG/telegram-rig/config.json`. Each idea becomes
`telegram-bot-<message id>.md`, dated by the message's time. It is written as a dot-file first and renamed
once whole, so Sparks never reads half a note. Then the bot puts a reaction on your message: that is your
receipt. The first run files whatever Telegram still holds.

**Voice notes** go in as their audio, `telegram-bot-<message id>.ogg`, by the same dot-file and rename. Sparks
then does with it what it does with a memo: transcribes it on that host, redacts, files and archives it. The
rig transcribes nothing here and prints no words. The host Sparks runs on needs whisper (`check` there says
so); without it Sparks keeps the recording waiting. A voice note whose download fails goes on the `held` list in
`ideas.json` (its file's id at Telegram, never a word typed under it), and its update is confirmed with the rest, so
the ideas after it file now and only once. Every run asks for it again, those not yet tried first; such a run says so
and exits 2, and `check` counts what is held. One that has not come 7 days after it was sent is given up, and the run
says that too: record it again. On this road and on Saved Messages (below) alike, a held note stays with the host and the
road that hold it, and a bot's with its pairing too: let the list empty before you change `ideas.host`, `ideas.chats` or
the bot. `check` on that host, where the bot token and the `ideas` block are still set, names what a change left behind,
the bot road's until its 7 days are up. Words typed under a voice note file beside it, as `telegram-bot-<message id>.md`.
A round video note is not an idea: record a voice note.

Each run reads the updates Telegram still holds, up to 100 a run (one page; a flood of strangers' messages
delays an idea by a run per 100), and keeps no offset between runs: after a week with no
updates Telegram numbers the next one at random, and a new bot numbers its own, so a kept offset could pass
over them unread. Each filed message is recorded, without its text, in `$REGATTA_STATE/telegram-rig/ideas.json`
(by default under `.local/state/regatta` in the home folder) before its receipt. Only then does the run
confirm the updates it read, and Telegram drops them. A run cut before that reads them again and skips each
message it recorded, even once Sparks has moved the note away, so nothing is filed twice. Each real run also appends
a timing and count entry (never text) to `$REGATTA_STATE/telegram-rig/ideas-log.jsonl`; `telegram-rig ideas --report`
(default 7 days, `--days N`) summarizes runs, counts and message-to-filing lag (`p50`, `p90`, `max` in minutes).

**Scheduling the intake.** On the host named by `ideas.host`, `sh install.sh --schedule` validates readiness with
`telegram-rig check --as-job` (which writes and removes a dot-file in the inbox) and `telegram-rig ideas --dry-run`,
then installs one standing 15-minute job: a launchd agent (`dev.regatta.telegram-rig.ideas`) in the home folder's
Library/LaunchAgents on macOS, or a systemd user timer under `.config/systemd/user` on Linux. Use `install.sh --check`
to inspect readiness and job state, `install.sh --schedule --dry-run` to preview without writing, and `install.sh --unschedule`
to remove it. The job runs the main checkout's tool, so `--schedule` refuses while it differs from the one its
checks ran (land the branch first). It also refuses where Telegram is on the comms book and the job would not find
a comms that knows the switch, as this session does; before the switch that is one `owed` line. On Linux the timer needs linger to run with nobody logged in: `--schedule` turns
it on, or names the `sudo loginctl enable-linger` line. `--check` also reads the job's last run and owes a failed one.

**Saved Messages instead.** On a host with its own user session (set up below), add `"chats": ["self"]`
inside `ideas` in the same config, keeping its inbox and host:

```json
{"ideas": {"inbox": "/path/to/a/sparks/inbox", "host": "<that host's short name>", "chats": ["self"]}}
```

Run `telegram-rig check --as-job` and `telegram-rig ideas --dry-run` before the next scheduled intake.
The existing 15-minute job uses this config on its next run. This is the one account read permitted
unattended; `chats`, `read` and `send --to` still refuse. It holds the shared session lock and requires
the same credential modes, local session custody and venv. `ideas` and `check --as-job` need no bot token in
this mode; plain `check` still judges the bot, which `send --self` and the fallback use. On the intake's host
`check` fails on a missing app, venv or session; on any other host it owes them.
Remove `ideas.chats` to use the bot fallback; `check` names the selected road. Other `chats` values refuse.

The first run sets the cursor at the newest message and files nothing, as whatsapp-rig's does: years of Saved
Messages are no backlog of ideas. `telegram-rig ideas --backfill N`, in your own terminal on a first run (no
cursor yet), files the last N (up to 200) instead; it refuses under an unattended marker. Each later run reads
the oldest 200 pending messages and reports any backlog for the next run. Text becomes
`telegram-self-<message id>.md` and a voice note `telegram-self-<message id>.ogg`, dated by its message, with
no reaction or read receipt. A forward, a message sent through an inline bot, other media (including captions)
and blank messages are counted and left, as on the bot road. A message a session sends with `send --to self` is your text in Saved Messages and is filed like any other.
The note is whole before `$REGATTA_STATE/telegram-rig/ideas-self.json` records its id: `last_id` is the newest
filed message, `scanned_id` also passes skipped media and service messages so they cannot block later text.
A voice note whose download fails does hold `scanned_id` before it: it goes on the state's `held` list and every
run asks for it again, while `read_id` moves on, so later ideas file at once and never twice. Such a run exits 2
and `check` counts what is held; deleting the message in Telegram gives it up. One over 20 MB is counted and left here too. Words typed under a voice note
file beside it, as `telegram-self-<message id>.md`.
The cursor survives Sparks moving a note away; a cut before recording recovers the existing note.
The same timing log and `ideas --report` cover both roads. A dry run leaves notes, cursor and log alone
(opening the session and taking its lock can still write local session files).

**Sparks' `notify`.** Sparks can message you through this bot: point its config's `"notify"` `"command"` at
the full path to `bin/telegram-rig`, `["<path-to-regatta>/modules/telegram-rig/bin/telegram-rig", "send", "--self"]`
(or a link in `.local/bin` under your home folder: `telegram-rig` is only on Bash `PATH` inside a Claude
session while the plugin is enabled, not in launchd's `PATH`). Sparks appends the message text as the last
argument, and its launcher runs with the default `REGATTA_CONFIG` (`bot.json` in `.config/regatta/telegram-rig`
under your home folder).

A state folder the
run cannot write refuses before any note, and a state file that does not read is refused: fix it, or remove
it once Telegram holds nothing it filed (it holds an update 24 hours); a voice note held there is then not asked for again. When another message's note already
holds a name (a new bot numbers its messages from 1 again), the new note takes `-2`, `-3`, and so on; a note
of that name holding exactly the message's text is taken as its own (a run cut between the note and its
record) and never written twice. A fresh `/start` with a pairing's code, and every update after it, stays
unconfirmed for ten minutes, so a `bot pair` polling meanwhile, on this host or another, still sees it.

## The user road: your own chats, and sending as you

### The robot's signature

`send --to` ends a message to another chat with a blank line and the robot's signature (`comms/signature`, by
default `🤖 sent by an agent`; the owner's rule, 2026-12-08), so a reader never takes an agent's words for
yours. It is comms' `sign(..., mentions=False)`, loaded through the core when it can be (the rig still needs
no comms to run: without it the caller counts as non-household and signs with the generic fallback). Not
signed: `--to self` (Saved Messages; name it `self`, a `#N` of it is signed), the bot road's `send --self`, a
household caller (`comms/signature-unsigned`, or when absent any registry scope holding `household`: household
keeps its own sign-off), a text ending in a marker from `comms/signoffs`. Any
leading `@` before a handle in `comms/signature` is dropped (`🤖 @acct-robot` becomes `🤖 acct-robot`) because
Telegram would auto-link `@acct-robot` as a mention of `@acct` (a username has no hyphen); no live message was
sent to test it.

### Its limits

- **A key to the whole account.** A session of the user API is your account: every chat, every contact,
  sending as you. Telegram puts accounts that log in from unofficial clients "under observation", and
  answers a flood of requests with a ban. So the rig makes few calls and no loops, obeys every wait, and
  sends only on your word. Your phone ends the session: Settings, Devices, the one named telegram-rig.
- **Six calls of the rig's own, no others.** Who am I, the dialog list, a chat's history, send a text, one
  message by id, the download of one voice or round video note (and, for `login`, the sign-in). All of them live in one class, `TelethonAdapter`; the suite
  reads its source and fails on any other call. Telethon's own connect adds its handshake (help.getConfig) and,
  on a signed-in session, a who-am-I and the update state (updates.getState, updates.getDifference); the rig
  listens for no updates. No deletes, no edits, no contacts, no secret chats, and no
  download of a photo, a file, a sticker or music.
- **One run at a time.** Telethon holds its session's database open from connect to disconnect, so a second
  user verb on the same host is refused until the first ends.
- **No read receipts.** `read` takes the history and marks nothing read.
  Their messages stay unread on their side. There is no flag to mark a chat read: that would be a seventh call.
  Nor is a voice note marked listened to: Telegram sets that mark by a request of its own
  (`messages.readMessageContents`), which neither the rig nor Telethon 1.46.0's download makes. A download is
  `upload.getFile`; for a file Telegram keeps in another datacentre, Telethon first reads the config and signs
  this same session in there over a second connection.
- **Voice notes are heard on this Mac.** `read` downloads the voice and round video notes among the messages it
  prints, in the chat you named, and no other: the newest 10, each up to 15 minutes and 20 MB, never one its
  sender lets be heard once. The length its app wrote is checked first, and the audio itself once converted. afconvert (part of macOS) and whisper.cpp turn them into text; nothing is sent to
  a speech service. It takes `brew install whisper-cpp` and a model at `.cache/whisper/ggml-large-v3-turbo.bin`
  in the home folder (`WHISPER_BIN`, `WHISPER_MODEL` and `WHISPER_VAD` name others, as for Sparks). The audio
  lies in a folder of mode 0700 in the state dir while they run and is removed on every exit; a run killed
  outright leaves it to the next user verb, which removes it. A note that cannot be transcribed prints as
  `[voice 0:42, not transcribed: <why>]`, on Linux always, and every message still prints. Words typed under a
  transcribed note follow it after `[typed under it]`. A `read` with voice notes holds this host's session until
  they are transcribed, minutes for ten long ones, and `ideas` and `send --to` are refused meanwhile. A transcript is the
  words of whoever spoke, as a speech model heard them: it goes to your screen, never to a log or a file.
- **Your own terminal, never a run.** `api set` and `login` read on a terminal only, without echo, and
  `chats`, `read`, `send --to` and `login` refuse under an unattended marker (`REGATTA_UNATTENDED`,
  `CLAUDE_UNATTENDED`, `AUTOFINISH_CALLER_UNATTENDED`). The sole exception is `ideas` reading Saved Messages
  with `ideas.chats` set to `["self"]`. `setup` builds the venv only under your eye too (its `--check` and `--dry-run` run
  anywhere). The bot road still runs there.
- **One host, one session.** The session lives in `$REGATTA_STATE/telegram-rig/user.session` (by default
  under `.local/state/regatta` in the home folder), mode 0600. Telegram invalidates a key used from two
  places at once, so a session is never copied: each host signs in for itself. A session file that is a
  link, or one in a folder a sync service carries (Dropbox, iCloud Drive, Google Drive, OneDrive and the
  like, or any folder under the home folder's Library/CloudStorage), is refused. `login` never overwrites
  a session: end it from the phone and remove the file first.
- **No numbers printed.** A chat is named by its title or by a local `#N`, which `chats` gives it and keeps
  in `$REGATTA_STATE/telegram-rig/chats.json` (a chat keeps its number on this host). No Telegram id is
  printed. A name shaped like a phone number (a contact saved by its number) shows as `(number hidden)`;
  name that chat by its `#N`. The number you type at `login` goes to Telegram and into the session file
  only.
- **Proved** means the message reads back from Telegram by its id, from you, with the same text. The text
  is sent as typed: no Markdown is read into it. The same 4,096-character cap as the bot road applies.
- **A wait is reported, never slept through.** When Telegram asks for a wait (FLOOD_WAIT), the verb stops
  with the seconds it asked for and does not try again.
- **Pinned, by hash.** `setup` builds a venv of the rig's own in `$REGATTA_STATE/telegram-rig/venv` and
  installs Telethon, rsa and pyasn1 from `requirements.txt` with `pip install --require-hashes --no-deps
  --only-binary :all:`. pyaes, which Telethon also needs, ships only a source archive; building it would
  run an unpinned setuptools, so `setup` downloads that archive itself, checks its sha256 and copies its
  four Python files in. The user verbs restart themselves under the venv's python (`-I`, so no PYTHONPATH
  puts another Telethon first); the bot road never touches it. `setup --check` says how old PyPI's newest
  Telethon release is: past 90 days, the design's plan is TDLib behind the same adapter.

### Setting it up

On the Mac you sit at, in your own terminal:

1. At my.telegram.org, sign in, open "API development tools" and fill in the form. It gives an `api_id`
   and an `api_hash`.
2. `telegram-rig api set`, and type both at the prompts. They do not show as you type, and go to
   `$REGATTA_CONFIG/telegram-rig/api.json`, mode 0600.
3. `telegram-rig setup`. It needs Python 3.8 or later with its `venv` module (on Debian or Ubuntu, the
   `python3-venv` package), and the network to PyPI once.
4. `telegram-rig login`. Type your number with its country code, then the code Telegram sends to your
   Telegram app. Type that code here only: a code typed into any Telegram chat stops working. With two-step
   verification on, it asks for that password too.
5. `telegram-rig chats`, then `telegram-rig read --chat self`. `bash tests/live.sh` proves the whole road,
   ending with one message to your Saved Messages.

## On the comms book

Until the shared comms book holds a switch record for Telegram, everything above holds and `check` says nothing
about it, but for one `owed` line where a book is there and cannot be read, or an installed comms does not answer. Each of `send --self`, `ideas`, `chats`, `read` and `send --to` first asks comms (`rig_source`) which
list it is on, before it opens a credential or calls Telegram:

| comms answers | What runs |
| --- | --- |
| the old list | everything, as above |
| the book | `send --self` and `ideas`, with exactly one valid public Telegram account on the book and a caller outside every confidential scope (`--report` included); `chats`, `read` and `send --to` refuse: the book holds no Telegram chats yet |
| it cannot tell (a switched list whose book is lost or torn, a record it does not read) | nothing but `check`, which fails and says why |

`setup`, `api set`, `login`, `bot set` and `bot pair` never ask. The rig still needs no comms: where comms is absent
or does not load, the old rules hold, unless this host has seen the list on the book (`comms/on-book.json` in the
config dir); then all five refuse. The question is put in a process of its own, which the rig stops waiting for after
20 seconds (`chats`, `read`, `send --to` and `ideas` on Saved Messages start again under the venv's python and ask
twice), because the shared book may be a link into a drive that never answers a scheduled job; no answer counts
as a comms that does not load, but if a call holds comms' switch lock at that moment, all five refuse. A
`comms/on-book.json` that does not read may hold any list, so it refuses all five too, on a host never switched as well, unless the
book's own record says the list went back (`legacy`).

On the book each `send --self` is written once in comms' send ledger (`comms sends --report`): its row is written before
the request, then settled to sent or refused by Telegram's answer; one that is not proved, or was cut short, counts as
sent and is never made again. Past the account's `cap` (10 a day, UTC, unless the book says otherwise) an unattended send refuses,
and an attended one goes on your word; attended sends stand in the ledger but use up none of the cap. comms has the last word on a send, so it also refuses while the ledger or any
confidential scope's book does not read; `ideas` does not wait on either, and `check` names what holds the send.
`--dry-run` judges the same and writes no row.

The owner switches the list at a terminal: `comms migrate --rig telegram --check` says what changes, and its plan token goes to
`--apply --plan TOKEN`; `--rollback` with the same two steps goes back. Until the book holds Telegram chats a switch costs more
than it gives, so the list may stay. Run `install.sh --check` on the intake's host first: it says if the job would not find comms.
After the switch, look at the job's log once it has run: where the shared book is a link into a cloud drive, a job that may
not open it keeps the old rules until this host remembers the switch and then files nothing, while `check` in a session is well.

## The roads not taken, for the record

- **lighthouse's beacon bot** receives by webhook, so its token cannot be polled. A house bot already
  served by another router is the same.
- **A connected business bot** sees only new private messages, has no history, and may reply only within
  24 hours.

Install as a plugin: `claude plugin install telegram-rig@regatta` (it needs the core, `regatta`). The plugin
puts `telegram-rig` on the Bash PATH.
