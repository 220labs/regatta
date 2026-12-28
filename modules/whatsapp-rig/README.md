# whatsapp-rig — your WhatsApp, from a session

whatsapp-rig lets a session read your WhatsApp chats, send a message as you, and turn your own idea
messages into Sparks notes (sextant's ideas intake). An idea you type in WhatsApp lands where the
strategy reads it, and an idea or a digest can be sent back to your phone. It runs through WhatsApp
Desktop on the Mac. It is the first messenger rig; Telegram and iMessage follow as `telegram-rig` and
`imessage-rig`, with the same verbs (below).

| Piece | What it does |
| --- | --- |
| `bin/whatsapp-rig check` | finds the app, the store and your own id, the chat with yourself, the send road (the app's Intents extension and the two shortcuts) and the ideas inbox; exits 0 when ready |
| `bin/whatsapp-rig install --schedule [--check]` | installs a daily standing ideas job; `--check` reports readiness without writing |
| `bin/whatsapp-rig install --shortcuts [--check]` | writes the send road's missing shortcuts, unsigned, for you to sign and add; `--check` reports them without writing |
| `bin/whatsapp-rig chats` | your chats, newest first, each with an id (`#N`), its kind and its message count; `--json` |
| `bin/whatsapp-rig read --chat NAME\|#N\|self` | a chat's messages: `--last N` (default 30), `--since ISO`, `--all` adds group events, `--json` |
| `bin/whatsapp-rig send (--self \| --to NAME\|#N) TEXT` | sends as you through the app's own Siri intent, to you, a person or a group `send.groups` names; exits 0 only once the message shows in the store as yours in that chat, 3 if it never does or lands elsewhere; `--dry-run`; a message to a person or a group ends with the robot's signature (below) |
| `bin/whatsapp-rig propose --chat '#N' [--name CONTACT]` | under the comms book, proposes a group by its id's digest, which you accept at a terminal; writes no book and refuses an unattended caller |
| `bin/whatsapp-rig ideas` | files your own idea messages into a Sparks inbox, one note each, with a cursor; `--dry-run`, `--backfill N` |
| `skills/whatsapp/` | `/whatsapp`: read a chat, message yourself, or message a person or a named group on your word |
| `tests/check.sh` | the suite: a synthetic store, with stand-ins for the app, `shortcuts` and the keystroke; macOS and Linux |

## The robot's signature

A message to another person, or to a named group, ends with a blank line and the robot's signature (`comms/signature`, joined
across lines, by default `🤖 sent by an agent`; an empty file turns it off), so a reader never takes an
agent's words for yours (the owner's rule, 2026-12-08). It is comms' `sign`: the text is signed before the
send and the proof, and a text that already ends in it is left alone. Not signed: `--self` and `--to self`
(your own chat), a household caller (the scopes named in `comms/signature-unsigned`, or when absent any
registry scope holding `household`: household keeps its own sign-off), a text that already ends in another
system's fixed sign-off (`comms/signoffs`); a send to a person or a group has no opt-out.

## Reach from comms

Until the book holds a WhatsApp account, reach and `send.unattended_to` work as before;
`check` prints `owed  not on the book: comms migrate --check`. The owner previews and applies
migration at a terminal on each host. Its default account uses `read=listed`: `chats` and
`read` reach self and contacts whose WhatsApp handle names the stored chat. Use
`chats --unlisted [--match TEXT]` to discover others, then `comms contact add NAME --channel whatsapp`
for a person, or `whatsapp-rig propose --chat '#N'` for a group (below).
`read=all` widens reads; sends still require a listed contact. Contact names and `#N` both work. A
contact named in `--to` keeps its own policy: another contact's `auto` for the same chat never lifts
its `confirm`, a name your own book holds only as a closed entry sends to nobody, and the name of a contact
with no WhatsApp handle sends to nobody unattended. A contact whose handle fits two chats reaches neither,
and a placeholder such as `(unnamed)` names no chat: use `#N`.

After migration, comms supplies scope and send policy: unattended sends need `send=auto`
and room under the account's daily cap. A `confirm` contact needs the owner's word in an
attended session. A confidential caller reads public chats and cannot send from the public
account, including to self. Other confidential scopes' handles stay hidden, including on
`read=all`. The switch is the shared book's raw account: before it, a registry or another
scope's book that does not read leaves the rig as it was; after it, a closed account or an
unreadable book refuses, and legacy reach never returns on an invalid entry. A placeholder
name or a name two chats share is never a listed chat. The core and comms API 1 are required. Ideas and transport settings stay
in the rig's own config; confidential or mixed callers cannot file ideas after migration.

## How WhatsApp is reached, and its limits

WhatsApp has no API for a personal account. whatsapp-rig uses only the WhatsApp Desktop app that is
already signed in on the Mac.

- **Reading** opens the app's own store read-only: `ChatStorage.sqlite` in the
  `group.net.whatsapp.WhatsApp.shared` group container. Nothing is linked as a new device and
  nothing leaves the Mac. The store is undocumented and may change shape with any app update.
  If a column the tool reads disappears, the tool refuses and names the column; it never answers
  with an empty list.
- **Sending** goes through the app itself, by the road `send.road` names in the config:
  - **`intent`, the default.** WhatsApp Desktop ships a Siri Intents extension that handles
    `INSendMessageIntent`. Two shortcuts hand it a message, and the rig runs them with `shortcuts
    run`. Nothing comes to the front: no window opens, no key is pressed, and no Accessibility grant
    is needed. On the first Mac (2026-11-27) a send went through with another app in front and with
    WhatsApp's window closed. `whatsapp-rig self` takes the text and sends it to your own number;
    `whatsapp-rig send` takes a JSON dictionary `{"to": <number>, "text": <text>}`, for a person
    chosen when the rig runs (or `"to"` a named group's id). The input goes through a temp file only the rig can read, removed after
    the run, and the shortcut's own output is never printed, since an error can quote its input.
    The run is cut off after 60 seconds (a sheet or a prompt waiting): the first run after the
    shortcuts are added took 11 to 13 seconds.
    With WhatsApp quit, a shortcut exits 0 without starting the app, and the message waits in a queue
    until the app runs. So when WhatsApp is not running, the road first starts it hidden
    (`open -g -j -a WhatsApp`) and waits up to 45 seconds longer for the proof.
    The shortcuts are made once per Mac: `whatsapp-rig install --shortcuts` writes the missing ones
    into a fresh private temp folder (never the checkout, as `whatsapp-rig self` holds your number),
    reading the number from the app's preferences without printing it. You sign each with
    `shortcuts sign --mode anyone`, open the signed file, click Add, and delete the folder. `check` reports the extension, the
    shortcuts and the road. A send refuses by name (exit 2) when the extension or a shortcut is
    missing, and it never falls back to the keystroke.
  - **`keys`, the old road.** The `whatsapp://send` link opens the chat with your text in the box,
    and a Return keystroke sends it. The keystroke goes through System Events, so the process running
    the rig needs Accessibility (System Settings → Privacy & Security). The Return is pressed only
    once WhatsApp is in front with exactly the text being sent in its message box. Otherwise nothing
    is typed and the send refuses (exit 2): another app keeping the focus, a closed window, or another
    draft in the box. A key press goes to whichever app is in front, and Return sends whatever the box
    holds, so the rig checks both first. A link does not replace a draft already open in that chat at
    once: on the first live send the old draft went out before the new text arrived.

  On both roads:
  - A group is refused unless the config's `send.groups` names it, by its name, its `#N` or its
    `…@g.us` id (prefer the name or the id: a re-link renumbers `#N`). A named group goes by the
    intent road only (the link reaches no group): the shortcut receives the group's id from the store,
    shaped `<digits>@g.us` or `<digits>-<digits>@g.us`; any other shape refuses before it runs.
    Shared, empty and number-shaped names work too: name such a group in `send.groups` by its id, and
    pick it with `--to '#N'`.
    The message carries the robot's signature, is proved under the group's own id, and its
    `--dry-run` prints the text the group would read. `check`
    names each group the list allows and says `owed` for an entry that does not resolve, which
    authorizes nothing and holds no other entry's group:

    ```json
    {"send": {"road": "intent", "groups": ["Harbour crew"]}}
    ```

    Under the comms book the group must also be listed, by a `kind: group` contact whose WhatsApp handle
    is `group:` and the first 12 hex of the SHA-256 of the group's id. `whatsapp-rig propose --chat '#2'`
    records that contact as a proposal, never the id itself, and you accept it at a terminal
    (`comms contact accept ID`). A group listed so stays listed when it is renamed, shares its name or has
    none, and is sent to by the contact's name or its `#N`. Where the group's name cannot be a contact's
    (none, one comms reads as a number or an address, or one another contact or chat has), pass `--name`.
    A contact whose handle is the group's name still lists it, while one chat has that name; where both
    exist, the id's contact decides, though a send by the other's name keeps that one's `confirm`. `check` says `owed` for a named group the book does not list, with
    the command for its case. A chat another scope's book holds reads as a missing one, in `check`, in
    `propose` and in a send: an entry naming it does not resolve, and no line names its row or kind. The
    book then judges the send as a person's: `confirm` takes the owner's yes, and only an `auto` contact, which the owner sets at a terminal, sends unattended.
  - Some contacts are known to WhatsApp only by a private id (`@lid`). Those are reachable only
    where the app's own contact store pairs the id with a number. On the first Mac probed, 9 of 40
    such chats were paired.
  - **An unattended caller** (the core's unattended markers, a dispatched run, the scheduled ideas
    job) sends only to you, or to a chat `send.unattended_to` names, since a headless send shows
    nothing on screen. A name there that does not resolve refuses the send, and `check` fails it.
    Prefer a chat's name to its `#N`: the number is the store's row, which a re-link renumbers, and
    `check` names each chat the list allows so a moved `#N` shows:

    ```json
    {"send": {"road": "intent", "unattended_to": ["Ada"]}}
    ```
- **Never printed:** a phone number or group id. A group-id config entry shows as `group:` plus
  its 12-hex SHA-256 digest when unresolved. You name a chat by its name or its `#N`, and the number is
  looked up only when a message is sent. A chat or a sender WhatsApp has no name for is stored
  under the number itself (144 of 313 chats on the first Mac probed); such a name shows as
  `(number hidden)`, and that chat is named by its `#N`.
- **Proved** means the message is in the store as yours, in the chat asked for. It may still be on
  its way to WhatsApp's servers at that moment; delivery is not checked. A row with exactly that text
  that lands in another chat is reported as **misrouted** (exit 3), naming that chat's `#N` and kind.
  A row not yet filed under a chat is neither proof nor a misroute; the rig waits for it to be filed
  (the ideas intake for up to an hour, so a row never filed cannot stop it).
  A shortcut that fails or runs out of time is not proved either (exit 3), unless its row is in the
  store anyway.
- **Ideas are messages you sent.** The intake reads only your own outgoing messages, never one
  another person sent you. A message you forward is one you sent, so it is filed too, though the
  words are someone else's: no forward mark has been proved yet (TODO.md [whatsapp-rig-next]),
  so no note is labelled a forward. The rig's own sends (`send`) are never filed.
- **A launchd job** that reads the store needs Full Disk Access, as Sparks' does. An interactive
  session reads the store with whatever access its terminal has.

The roads not taken, for the record:
- **A companion-device library** (whatsmeow, Baileys) can do everything, groups included. It
  breaks WhatsApp's terms, and the number it runs on can be banned.
- **The WhatsApp Business Cloud API** is official, but it serves a separate business number as a
  bot. It sees only the chats people open with that bot, never your own chats.

## Ideas into Sparks

Point the intake at a Sparks inbox that takes written notes: a split config's inbox (`"split":
"topics"`, which takes a written note as it takes a recording), or a routed config with
`"written": true` (see sextant's README). Sparks skips the dot-file the rig writes first, so it reads
only whole notes:

```json
{"ideas": {"inbox": "/path/to/a/sparks/inbox", "chats": ["self"], "prefix": "idea:"}}
```

The config lives at `$REGATTA_CONFIG/whatsapp-rig/config.json`, by default under `.config/regatta`
in the home folder.
- `chats` lists the chats in which every message you send is an idea. `"self"` is WhatsApp's chat
  with yourself, every row of it (the app may keep one under your number and one under your private id).
- `prefix` makes a message you send in any chat an idea. The prefix is cut before filing.

Each idea becomes `whatsapp-<message id>.md`. It is written as a dot-file first and renamed once
whole, so Sparks never reads half a note. The first run sets the cursor at the newest message and
files nothing; `--backfill N` files the last N instead. The cursor lives in
`$REGATTA_STATE/whatsapp-rig/`, by default under `.local/state/regatta` in the home folder. A
cursor past the store's newest message means the store was rebuilt (a re-link starts its rows
again): `ideas` refuses and names the cursor file, which you remove to start again from now.

`ideas` and `check` fail if WhatsApp is not running, the store has no messages, or its newest
message is older than `ideas.stale_days` (default 7, a positive number of days). A failed intake
keeps its cursor and files no notes, including on a first run and with `--dry-run`.

`whatsapp-rig install --schedule` installs one standing launchd agent, daily at 09:00 local time,
in the home folder's Library/LaunchAgents. It uses the main checkout's tool when installed from a
worktree, keeps the configured config and state folders, and logs to `ideas-launchd.log` in the
rig's state folder. Repeating the install leaves an identical, loaded job alone; a running job
refuses an update. `install --schedule --check` prints `ok/owed/FAIL` per step and writes nothing;
the installer prints `made` for changes. Both require `ideas.inbox` to expand to an absolute path,
since a launchd job does not inherit the installer's working directory. Both run the intake's
dry run in the installer's own process, and check logbook reporting with the environment saved for the job:
authentication, repository access, enabled issues and the
`bug` label must all be available there (the job's PATH is `WHATSAPP_RIG_JOB_PATH` at install, else the
system folders and Homebrew's). A successful install initializes a missing cursor at the
preflight store position, so messages received before the first scheduled intake are filed.
Existing cursors are kept. Link WhatsApp Desktop and leave it open before installing; grant Full Disk Access to
the job's Python interpreter if the store refuses access.

Scheduled failures file one open `bug` issue titled “WhatsApp ideas intake failed” in the configured
`helm/logbook-repo`, through `gh` on PATH. Existing open issues suppress repeats. The job needs
GitHub authentication and that repository's `bug` label. Lighthouse's health job does not read
arbitrary agents' last exits, so the issue is the failure notice; a reporting failure remains a
failed run and prints `FAIL` to the job log. Issue text contains no message or recipient.

Every `send` attempt except `--dry-run` appends time (UTC), road (`intent` or `keys`), kind (`self`, `person`,
`group`, or `unknown` before resolution), exit and elapsed seconds to
`sends.jsonl` in the state folder, including refusals before opening the app. It holds no message
text or recipient. `check` prints the last 30 days' tried/proved/refused/not-proved/other counts;
`check --json` includes them under `sends`, with group counts under `sends.group`, even when readiness fails.
Older rows without a kind count only in the totals. `--no-verify` exits 3 because the send is unproved.
The separate `sent.json` record lets intake skip rig sends, storing ids as 12-hex SHA-256 digests;
intake also recognizes older raw-id records until they prune.

## The next rigs

- **Telegram** is `telegram-rig`, on both of Telegram's official roads, with these verbs and exit codes:
  a bot of its own for `ideas` and `send --self` (the Bot API, no dependency), and the user API through
  Telethon, pinned by hash, for `chats`, `read` and `send --to` on a session of your own account. Telegram
  Desktop's local store is encrypted, so there is no store-reading road like WhatsApp's.
- **iMessage** is read from Messages' own `chat.db` and sent through Messages.

Install as a plugin: `claude plugin install whatsapp-rig@regatta` (it needs the core, `regatta`).
The plugin puts `whatsapp-rig` on the Bash PATH.
