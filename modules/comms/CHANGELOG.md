# Changelog — comms

## Unreleased

- coding-scope S9 (2026-12-30): `hooks/contacts_scope.py` (`seats_file()`) drops its S5 overlay-marker fallback now
  that S6's `links` row provides `comms/seats.json` on every host (`tests/contacts_scope.sh`).
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- `foreign_handles(book, caller, channel)` and `mail_hidden(…)`: the one judge of what a confidential scope hides outside it. whatsapp-rig,
  gmail-rig and outlook-rig ask it. `API` stays 1.

- An iMessage list back from the book (imessage-book-split S11): `comms migrate --rig imessage --rollback --check` compares this host's old
  list with the book and names each chat that would open, each old entry the book lacks and each contact added since, its chat in the store or not.
  `--apply --plan TOKEN`, at the owner's terminal, sets the record to `legacy` once each is accepted (`--accept '#4'`, `3` or a name), the public
  list first. The record of a move now holds a digest of the old list, `list`, beside `applied`. `API` stays 1.

- Moving an iMessage list to the book (imessage-book-split S10): `comms migrate --rig imessage --apply --plan TOKEN`, at the owner's terminal
  and with the preview's answers, writes the plan in one file: the list's contacts by key, its switch record and, for the public list, the
  account. It refuses a plan that has moved or is not settled, the public list before the scopes' here, a file that would close a live contact, and a
  host that could not remember the move; the preview now names these. A list on the book is not imported again. A shared contact that names a
  confidential scope stays, and a lost scope book's own chats are to be settled too; one of its contacts whose iMessage handle is no chat's key refuses the apply. Each rig has its own switch lock, so a stalled iMessage call no longer holds up Telegram's
  (imessage-book-split S13's note), and a scope's `.regatta/.tmp-*`, left by a write that was cut short, is kept out of git. Every write of
  a scope's book in its own checkout now refuses where git's exclude file cannot take that line, or where a line of the repo's puts the files back in git's sight. `API` stays 1.

- Settling an iMessage list's plan (imessage-book-split S9): `comms migrate --rig imessage --check` takes `--bind '2=#24,#17'` and
  `--drop '#24'`, `--drop 2` or `--drop all` at the owner's terminal, and shows the contacts the list would become, what a drop opens
  and what still waits. The plan token covers the answers. It still writes nothing.

- iMessage's account and `read: all` (imessage-book-split S7): `imessage_units` says in the public list's `notes` that the setting is
  not followed there, for imessage-rig's `check` to print. `API` stays 1.

- Switching Telegram, and back (imessage-book-split S15): `comms migrate --rig telegram --check` says what moving Telegram's list to the
  shared book changes (`chats`, `read` and `send --to` stop on every host that shares it; the daily cap), and `--apply --plan TOKEN`, at the
  owner's terminal, adds the account where there is none and writes the record. `--rollback` goes back by the same two steps. A plan
  is refused once the book, or anything it said, has moved. A plain `comms migrate` no longer adds Telegram's account: it says where the list is. `API` stays 1.

- One count per messenger send (imessage-book-split S14): `reserve_send` counts, asks `decide` and writes a send's ledger row (exit 3) under
  one lock before the rig sends, and `settle_send` settles it to 0 or 2 after. A send cut short or not proved stays at 3 and counts. `API` stays 1.

- Taking an iMessage chat off a list (imessage-book-split S6): `disallow_imessage(caller, unit, name=, key=)` takes the key off one
  contact of an attended caller's own list on the book; the contact stays where it has another channel. `comms contact remove
  --channel C` removes the handle by the same step: it now refuses one that changed since it was read, and reads the file back. `API` stays 1.
- The preview of an iMessage list's move (imessage-book-split S8): `comms migrate --rig imessage --check` shows the owner's terminal
  what each entry of the caller's old list grants and what it only hides, closed and repeated entries by their place, the other
  chats, and a plan token; a session sees counts. It writes nothing. A plain `comms migrate` no longer copies iMessage entries
  into contacts by name, nor adds iMessage's account: it prints where that list is, and a list that does not read no longer
  holds back WhatsApp and Telegram. `rig_source` and `imessage_units` take `peek=True`, which writes no memory.

- Listing an iMessage chat (imessage-book-split S5): `allow_imessage(caller, unit, key=, title=)` adds one `confirm` contact by a chat's
  key to a list on the book, in an attended caller's own list, under a free name, and reads it back; a chat listed already is
  left as it is. `comms contact add`, `propose` and `accept` refuse `--channel imessage` and name `imessage-rig allow`: a typed
  name is no key. A proposal for iMessage recorded before can no longer be accepted, and is no longer listed or counted as waiting. `API` stays 1.

- `hooks/contacts_scope.py` moves in with its cases (coding-scope S5): which contact books a session's login may text from,
  failing closed. The seat map is the config dir's `comms/seats.json`, else the
  overlay's own file until its links make the key.
- Every iMessage list at once (imessage-book-split S4): `imessage_units(reg)` gives, for the public list and each confidential
  scope's, `rig_source`'s answer and, on the book, its entries, all from one read of the files made after it. A shared contact that a scope's
  book closes grants nothing. It refuses a list whose file does not read or is not in force, and the public one also where a
  scope's book does not read or there is not exactly one valid public iMessage account. imessage-rig calls it. `API` stays 1.

- The reply call (comms-rigs S10): `reply_calls(book, caller, acct, threads, read=, send=)` makes one model call with no
  tools per new mail thread of an account with a `playbook`, once a day a thread and at most 100 a day, and hands the text
  to the rig's own reply. Its model is the `comms.reply` row of the new `settings/models.json`, its login the account's
  scope's. `machine_mail(headers)` names mail no unattended caller answers. `check` names a playbook that does not read.
  `API` stays 1.

- iMessage keys (imessage-book-split S2): `imessage_key(kind, identifier)` makes a chat's key, `group:<12 hex>` or
  `person:v1:<64 hex>`, or None; `imessage_entries(raw_book, unit, reg)` reads one raw book file and gives each iMessage
  handle as an `ImessageEntry`: its key or None, its place, name, the scopes it grants to and the scopes it hides from
  everyone outside. It sees handles the loader drops (another case of the channel, an unknown channel in a scope's book).
  `contact_problems` accepts a `person:v1:` handle on `imessage` alone; every other channel is judged as before.
  imessage-rig calls `imessage_key`; no rig calls `imessage_entries` yet. `API` stays 1.

- The switch record (imessage-book-split S1): `rig_source(rig, unit)` answers `old`, `book` or `refuse` for iMessage's and Telegram's lists, from the `switched` record in the unit's book file and this host's memory of it, `comms/on-book.json`, which it writes and clears by itself. A list with neither answers `old`. telegram-rig calls it (S13). `API` stays 1.

- Group proposals: `record_proposal(..., kind="group")` lets a rig propose, in process, a `kind: group` contact with a
  `group:<12 hex>` messenger handle. It refuses an unattended or mixed caller and returns the waiting row when the same
  group is proposed again. `contact accept` shows the kind and adds the contact as `send=confirm`; `add_contact` takes a
  group from a terminal alone, joins it to a same-named group contact, never to a person nor beside another contact of the same group. No command line types a
  `group:` handle. `API` stays 1. A loaded book keeps its closed contacts under `closed_contacts`, for a rig to see
  what an accept will meet in the file.

- Discord rig S8: `admin_yes`, an optional `YYYY-MM-DD` on a `group` contact (the day a server's admin said yes). A value present that does not read closes the entry; on a person it is dropped with a note. `API` stays 1.

- Robot signature (owner, 2026-12-08): `commslib.signature(scope)`, `sign(text, scope)`, `signoffs()`, `is_household(scope)` and `unsigned_scopes()` give every rig one robot signature (`DEFAULT_SIGNATURE`, `🤖 sent by an agent`, overridden by `comms/signature` with non-blank lines joined by spaces; an empty file turns it off), appended after a blank line and never twice. `scope` is a name, a `Caller`, a `Decision` (its account's scopes), an account entry or a list of those. A household scope keeps its own sign-off, so it is never signed: `comms/signature-unsigned` names the exempt scopes (an empty file leaves none exempt), and when it is absent any registry scope named `household` or listing a non-glob `household` repo is exempt by default. A caller that names no scope (open outside every scope, mixed, torn) signs. A text already ending in a fixed sign-off of another system (`comms/signoffs`, `|`-separated so multi-word loop-guard markers survive the overlay's one-word-per-line split, or one multi-word line each) is left alone (`DEFAULT_UNSIGNED_SCOPES` and `KNOWN_SIGNOFFS` hold no private names). `mentions=False` drops `@` before a handle in the configured signature, for Telegram. A note to self is never signed (the rigs skip it). `API` stays `1`.

- S9 review fixes: card summaries validate and retain pending contact-proposal counts, including accounts with proposals alone, and refuse linked or loosely permissioned managed custody parents without repairing them.
- S9 review fix: local card summaries carry the scope anchor already resolved by the custody reader, allowing Helm to determine private scope membership without using account keys or thread refs. The anchor is runtime metadata and is never written into `card.json`.
- S9: adds read-only `card_summaries` for Helm, projecting validated waiting-draft counts and timestamps from `card.json`. `load_book(include_state=False)` skips token permissions and send logs; confidential summaries stay on their berths and retain identity only for Helm's guarded-card scrub.
- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- code-quality S6: `lib/find_core.py` is `modules/regatta/templates/find_core.py` byte-for-byte (the core's parity case).
- Discord rig S2: adds `discord` accounts and handles at `API = 1`, and messenger `send` to `self` without a contact or returned handle, under the existing scope and daily-cap rules. Missing send permission keeps self notices enabled. Shared books now require a regular file, including an overlay link's target, so a FIFO refuses without blocking.
- S11: `migrate --check|--apply` previews each messenger rig, counts WhatsApp read reach without names, and imports public accounts and iMessage people/groups under the book lock. Apply requires the owner's terminal, merges handles without replacing policy, refuses invalid/conflicting entries, keeps legacy configs, and writes confidential lists only inside their own scope with 0600/git-excluded custody. Raw configured rig markers keep a closed account from restoring legacy access. An iMessage handle comms reads as the same (case, spacing) merges; inside a confidential scope, the shared WhatsApp and Telegram lines read `skip`, never `ok`. A confidential scope whose checkout is there but does not read (a link whose target moved) is a scope error, never a scope absent from this host, so its handles never drop out of a read=all listing.
- First release (S3): `modules/comms/` with `lib/commslib.py` (`API = 1`), `lib/find_core.py` and `bin/comms` (`check`, `accounts`, `contacts`). Reads the shared book (`comms/book.json`) and each confidential scope's `.regatta/comms.json`, enforces closed shapes and narrowing defaults, classifies the caller (`torn`, `conf`, `mixed`, `open`) from one registry read, and decides `send`, `reply` (by authentication verdict), `read`, `watch`, `ideas` and terminal hand verbs with per-day send counts handed in. No verb takes or prints an address or a number.
- S13 (`sender_ok`, custody ledgers, contact verbs and S3 hardening): split custody/state into `lib/comms_state.py` (re-exported by `commslib`); ported `sender_ok`, `one_from` and `authres` (Gmail DMARC/DKIM alignment and Outlook `compauth`/Internal mark, tested across all 33 `headers.json` fixtures, all 190 `cases.csv` rows and all 43 `mutate.py` rule mutations); added 32-byte `comms/salt`, keyed `account_key`/`account_paths` routing confidential state into `.regatta/comms-state/` (0700/0600, git-excluded), `sends.jsonl` send log & daily cap reading, `drafts.jsonl`/`card.json`/`verify_draft` 7-check draft custody, `proposals.json` & `contacts --proposed`, `contact add|set|remove|propose|accept` with `spec/verbs.md`'s terminal/attended gates (`accept` the one place a proposed address shows), `drafts`, `sends --report`, `check`'s R10 placement/custody walk, and all `comms`-owned S3 hardening fixes (leaving the core's `scope_paths`/`read_registry` item open under `[core-scope-worktree]`).
