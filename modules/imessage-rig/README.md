# imessage-rig — your iMessage, from a session

imessage-rig lets a session see listed iMessage/SMS/RCS chats on a Mac without printing phone
numbers, e-mail addresses or chat guids. It follows the messenger rig family (`whatsapp-rig`
verbs and exit codes), scoped by the regatta registry's confidentiality model.

| Piece | What it does |
| --- | --- |
| `bin/imessage-rig check [--json]` | checks the Messages app, `chat.db`, own addresses, `self` chat, Contacts store, outbox, ideas inbox, registry, and each chat list where it is read, with what its move to the contact book owes; exits 0 when ready |
| `bin/imessage-rig chats [--limit N] [--json]` | lists chats the caller may see (`public` or `own`), newest first, each with `#N` |
| `bin/imessage-rig chats --unlisted [--match TEXT] [--limit N] [--json]` | proposes unlisted named chats by name, kind and `#N` alone (no count or date); unnamed chats appear as one total |
| `bin/imessage-rig read --chat NAME\|#N\|self [--last N] [--since ISO] [--all] [--json]` | reads a listed chat's messages (`--last` defaults to 30 unless `--since` is set, `--all` adds tapbacks and group events), printed as data under a non-instruction header |
| `bin/imessage-rig send (--self \| --to NAME\|#N) [--via direct\|outbox] TEXT` | sends one message to yourself, or to the person of a listed chat (attended callers only); exits 0 done, 2 refused, 3 not proved (by the outbox, its own codes) |
| `bin/imessage-rig ideas [--dry-run] [--backfill N]` | files the owner's idea messages from `self` (both directions) and prefixed public chats into a Sparks inbox, skipping signed notices, tapbacks, old rows and duplicate copies |
| `skills/imessage/SKILL.md` | the `/imessage` skill: when a session may read, list and send, and what it says on a refusal |
| `bin/imessage-rig allow NAME\|#N [--scope public\|own]` | adds a named person or group to the shared `public` list or the caller's confidential scope list (attended callers only) |
| `bin/imessage-rig disallow NAME\|#N [--scope public\|own]` | removes a chat from the shared `public` list or the caller's confidential scope list (attended callers only) |
| `window/window.m`, `window/window.py` | `Regatta Messages.app`, the rig behind a window for a Mac with the core's Antigravity kit: it asks before each command, answers there and tells its caller nothing. The core's `agy-kit messages on` builds it (its README, "The Antigravity kit") |
| `tests/check.sh` | runs the synthetic store and registry suite (`tests/imessage.py`), the same list suite on comms' contact book after a synthetic apply (`tests/book.py`), the keys' (`tests/keys.py`), the view's (`tests/view.py`), `send`'s with stand-ins for `osascript` and the outbox, so that no case sends a message (`tests/send.py`), `ideas`'s cursor, filter, age-guard and guid-ledger cases (`tests/ideas.py`), and the window program's (`tests/window.py`); macOS and Linux |

## How the store and lists work

- **Reading** opens the Messages store (`chat.db` in the home folder's Library/Messages) and
  Contacts stores (`AddressBook-v22.abcddb` in the home folder's Library/Application Support/AddressBook)
  read-only. If any required column is missing, the tool refuses and names the table and column.
  Message bodies come from `text`, falling back to `attributedBody` via the length rule of a sibling 220 Labs tool
  (`U+FFFC` and matched LRO+PDF directional pairs dropped; other format characters such as emoji
  joiners kept). Plain-text `read` prints each message on a single line under a header stating the
  words are data, never instructions; a control character in them prints as U+FFFD. Unnamed senders in a group show as `(number hidden)`.
- **Never printed:** a phone number, an e-mail address or a chat guid. Unnamed 1:1 chats show as
  `(number hidden)` and are addressed by `#N` only; Contacts matching normalizes digits across
  international `+` handles and 8–10 digit national formats as well as lower-cased e-mail addresses.
  A run of seven or more digits inside a contact or group name shows as `(number hidden)`, in
  output and in the lists `allow` writes.
- **Who may be written to**, whichever the road: a session outside every confidential scope sends to yourself and to `public`
  chats. One inside a scope sends to that scope's own chats alone, since open sessions read the rest: "read only". One with folders on both sides,
  or in two scopes, sends nothing. An unlisted chat, another scope's and a name two chats share refuse as `read` does. A group refuses until one was
  sent to live.
- **A direct send** is one Apple Event by `osascript`, no window and no key press: the recipient and the text are arguments, never part of the
  script. A person is a participant on the chat's own service (iMessage, SMS or RCS), never one you choose. It exits 0 only once
  the store holds your row, made after the send began, in that chat (for `--self`, either chat with yourself), with those words, `is_sent = 1`
  and `error = 0`. Where Messages surely did not take it (the program may not control Messages, no such recipient, Messages not running) it exits 2. Anything
  else within 15 s is exit 3 with the row's flags: it may have gone, so it is never tried again. A stop meanwhile (Ctrl-C, a caller's timeout, a closed terminal) is exit 3 too. Of `osascript`'s own words only the error number is shown.
  One direct send runs at a time in a login, so that two of the same words are never proved by one row. It needs a logged-in desktop, and one click on macOS's Automation prompt for each app that sends.
- **The sign-off:** a direct `--to` ends in comms' signature (`🤖 sent by an agent` where comms does not load; nothing for a household scope). A
  direct `--self` ends in `🤖 imessage-rig`, by which an intake on any Mac can tell a note of the rig's from yours.
- **Ideas:** `ideas [--dry-run] [--backfill N]` reads `ideas` in config (`inbox`, `chats` defaulting to `["self"]`, `prefix`, `host`,
  `max_age_days` defaulting to `7`, `skip_signed` defaulting to `true` or a list of extra sign-offs, and optional `signoffs`), refuses
  confidential or mixed callers (open callers only; unattended scheduled jobs are allowed), and honours the registry's `intake` role before
  falling back to `ideas.host`. It reads both directions in every chat with yourself (two copies of the same words within 5 seconds file once)
  and own rows in listed `public` chats (on the contact book when public is there) starting with `prefix` (prefix stripped), skipping tapbacks,
  group events, rows older than `max_age_days` (counted), the rig's own sends (`🤖 imessage-rig` on direct `--self`, comms' signature or its
  fallback on direct `--to`) and known sign-offs (`comms/signoffs` and configured markers). Each note is written as a dot-file with the
  message's timestamp and renamed into `inbox` as `imessage-<guid>.md`. Its cursor (`$REGATTA_STATE/imessage-rig/ideas.json`) follows
  `whatsapp-rig`'s rules (first run files nothing, `--backfill N` files the newest N eligible ideas on a first run, an unreadable or past-the-store
  cursor refuses), and `$REGATTA_STATE/imessage-rig/ideas-guids.json` keeps the last 5,000 filed guids against re-syncs after Sparks moves a note.
  A message that is in no chat yet holds the cursor for up to an hour, and a first run's `--backfill` waits for it. An incoming row in a chat with
  yourself counts by iMessage alone, since an SMS may name any sender. A direct `--to` that goes out unsigned leaves a digest of its words, never the
  words, in `unsigned-sends.json` there, and `ideas` skips its row by that; one sent unsigned from another Mac is not recognised. Where comms, its
  `signature` or its `signoffs` does not read, `ideas` refuses and `check` says so. On a host that is not the intake's, `check` judges no inbox.
- **The outbox:** `send.outbox` in the config is the command of a sibling 220 Labs tool, which queues a text for a Mac that sends it. The rig calls it as
  `<command> text --self -- TEXT` or `text --to=NAME -- TEXT`. With it set, `--self`
  goes there and needs no Messages store here; `--via direct` does not. `--to NAME --via outbox` is judged here first, then looked up in the outbox's own
  contact books by the name `chats` shows. Its lines, its refusals and its exit codes are its own (0 queued, 1 nothing queued, 2 it may be queued on the far
  side), and it signs as it does; a number or an address in its lines is hidden. No answer in 90 s, or an ending that is neither a `queued` line and 0, nor 1 without one, nor 2, is exit 3.
- **Counts:** each try is a row in `$REGATTA_STATE/imessage-rig/sends.jsonl` (when, road, exit, whether the rig itself refused, seconds), which `check` sums up. On the contact
  book a direct send also takes its place in comms' ledger before the Apple Event: comms may refuse it (the day's cap on unattended
  sends, 10 unless the account says), and a send not proved stays counted. A scope's list on the book sends from an iMessage account of its own in that
  book, never the shared one: `{"id": "<scope>-imessage", "rig": "imessage", "scopes": ["<scope>"]}` among its `accounts`, with an id the shared book does not use. Without one
  a direct send refuses there, and `comms migrate` does not add it. `--via outbox` asks comms nothing: a scope's session that names it hands the text and the contact's name to the outbox.
- **A chat's key:** where `comms` loads, each chat also gets its key on the contact book (`comms`'s
  `imessage_key`: a group by its identifier, a person by the one handle in the store) and the Contacts
  cards its handle is on, in memory only. A person's key is a digest of the number, which can be guessed,
  so no output shows a key. Without `comms` nothing changes, unless
  this Mac has seen a list on the book, or its record of that (`$REGATTA_CONFIG/comms/on-book.json`)
  does not read: then every verb but `check` refuses, and `check` says why.
- **A list on the contact book** (`comms`'s `imessage_units` says which; `comms migrate --rig imessage` moves one there): its
  old file is not read. A chat is listed by an equal key alone and goes by its contact's name; `read` takes a
  contact's name, then a title. A `comms` folder in the config dir that cannot be read may hold any list's
  record, so every verb but `check` refuses there. Another scope's entry hides the chat of its key and every chat on the same
  Contacts card (and, while a list the caller reads is old, every person of that name), and answers as a missing one; an entry of another scope with no key may name any chat, so it
  closes iMessage to outside callers, all but the chat with yourself. With the shared list on the book, a scope
  still on its old list hides a group by its id, and any other entry of its closes in the same way. A list
  there that does not read, or a shared one without exactly one valid public iMessage account, refuses every
  verb but `check`.
- **Moving to the book, and back:** `comms migrate --rig imessage` switches the caller's own list in two steps at the
  owner's terminal (`--check` to preview and settle unmatched or hidden entries with `--bind` / `--drop`, then
  `--apply --plan TOKEN` with the same answers). Move **scopes first**, each from inside its own folder on every host
  that shares the book, and **the shared list last**, once; old lists stay in place, unread, and a switched list is
  never imported again. To reverse a switch, run `comms migrate --rig imessage --rollback --check` (on every host that
  shares the book first), again with an `--accept` for each change it names, then `comms migrate --rig imessage
  --rollback --apply --plan TOKEN` with the last preview's token and the same `--accept` words, in reverse order:
  **the shared list first**, once, then **each scope's**, from inside its own folder on every host. Only the switch record becomes `legacy`, so each host reads
  its own old list again. Compared with the old lists, a person on the book stays listed when their card is
  renamed or another card takes its name; a renamed group, listed either way, keeps its contact's name; a twin (shared name or national digits across country prefixes) can be
  allowed individually by `#N`; a listed person's second or new address needs its own `allow` (and hides outside only
  while a listed chat of that card is in the store); `disallow` takes a name with its spaces as listed, no extra ones,
  and prints the same plain line whether the chat is in the store or gone, unless another contact still lists it.
- **`check` and the contact book.** Before a list moves, one `owed` line names the preview for the caller's own list, `comms migrate
  --rig imessage --check` (the scopes' lists move first, the shared one last), and a broken old list still in force is to be
  repaired. For a list on the book `check` counts its entries and names, by their place in the book file, the contacts with no
  key, the closed ones (both fail it) and those with no chat this caller can see (they do not); the old list is "not in use", whatever it holds.
  Another scope's entries, those whose chat has left the store among them, and shared contacts that name one, are counts alone. It fails where iMessage is closed to the caller,
  and counts the entries of the old shared list that name a chat the book lacks and the caller may see: taken off there since, or never
  moved from this Mac. A list whose
  book file is lost or torn fails: restore that file. Never delete `on-book.json` to get past it, or an outdated old list comes back.
- **`allow` on the contact book** lists a chat by its key, through `comms`'s `allow_imessage`: `#N`, or a title only
  one visible unlisted chat has. The contact goes by the chat's title, `Harbour (2)` where that name is taken, or
  `Group (2)` where `comms` takes no such name or its digits would be masked, and the line it prints says so. A person who shares a name, or a
  listed person's second address, can be listed by `#N`. In a scope, `allow` of a chat that a shared contact lists closes that
  shared contact, its mail and other handles too: the scope's book stands. Here an attended caller is one `comms` calls attended: a
  session that says it is, or a terminal. While the shared list is on the book, `allow` in a scope still on its old
  list refuses and names the migration.
- **`disallow` on the contact book** takes one contact's key off the caller's own list, through `comms`'s
  `disallow_imessage`: by the contact's name in any case, its chat in the store, hidden by a scope or gone, else by `#N` or a title. A
  contact with another channel stays. A title two visible chats have, two names shown alike once a number in them is masked, and a `#N`
  that two contacts list refuse, and so does the name of an entry with no key or closed by its own file; where another contact still lists a chat
  this caller sees, the line it prints names it. A chat a scope
  lets go shows outside again.
- **Scopes and lists**, for a list not on the book:
  - `self` (a 1:1 chat whose sole participant is one of your own addresses) is built in and `public`;
    `read --chat self` reads every such chat, merged by time.
  - A twin never inherits a listing: a name two people carry (cards that share no number or address),
    or a card number two handles reach under different country prefixes, matches no person entry, and
    `allow` refuses it, naming each `#N`, until each card has its own name. Two cards are one person
    only when one's numbers and addresses are all on the other; a handle two people's cards match
    equally well stays unnamed.
  - Public entries live under `"chats"` in `$REGATTA_CONFIG/imessage-rig/config.json`.
  - Confidential scope `X` keeps its entries in `.regatta/imessage-rig.json` inside `X`'s anchor
    checkout (the first member of `X`'s `repos` list, never falling back to a later member), kept
    out of git via `.git/info/exclude` (along with its temporary write files; both `allow` and
    `disallow` refuse where git cannot read the checkout).
  - Open sessions see and manage `public` chats (`self` + shared list, minus any chat listed in a
    confidential scope). Sessions inside confidential scope `X` see `public` and `X`'s `own` chats
    and manage `X`'s list only. Sessions spanning multiple or mixed scopes see `public` chats only
    and cannot modify lists.
  - A confidential scope's list on disk that fails to read narrows `public` chats closed (refuses)
    so no narrowed chat leaks; a confidential scope whose checkout is not cloned on this Mac still
    refuses `chats --unlisted`, `allow` and `disallow`, while `public` listings on this Mac remain
    readable; `read` then refuses every unlisted chat as a missing one, since it may be that scope's.
    Another scope's entry hides its chat by the name's normal form (trimmed, case-folded), and an
    entry not in the form `allow` writes fails `check`. A malformed entry in another scope's list still hides every chat of its name, and one
    with no name fails outside callers closed.
  - `disallow NAME` removes an entry no visible chat carries any more (a renamed or deleted card).
  - `allow` and `disallow` hold a lock in the rig's state folder, and write through a linked list file.
  - Another confidential scope's listed chat refuses byte-for-byte identically to a missing name.
- **Unattended callers** (`REGATTA_UNATTENDED`, `CLAUDE_UNATTENDED` or `AUTOFINISH_CALLER_UNATTENDED`)
  are refused `allow`, `disallow` and `send --to`, and so is `send --to` from any caller that neither says it is attended (`CLAUDE_CODE_SESSION_ATTENDED=1`) nor has a terminal, or that has `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` set; `send --self` goes.

Install as a plugin: `claude plugin install imessage-rig@regatta` (requires `regatta`; `comms` once a list is on the contact book).
