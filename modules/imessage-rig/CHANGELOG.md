# Changelog — imessage-rig

## Unreleased

- `ideas` (imessage-rig S4): `bin/imessage-rig ideas [--dry-run] [--backfill N]` files the owner's idea messages from
  both directions of every `self` chat (deduplicating copies within 5 seconds across runs too) and own prefixed rows in
  listed `public` chats (on comms' contact book when public is there) into a Sparks inbox as atomic dot-files named by
  message guid, skipping tapbacks, group events, rows older than `max_age_days` (7 by default, counted), the rig's own
  sends (`🤖 imessage-rig`, comms' `signature`, fallback) and known sign-offs (`comms/signoffs` and configured markers).
  Enforces `whatsapp-rig`'s cursor rules, keeps the last 5,000 filed guids in `ideas-guids.json`, refuses confidential
  and mixed callers, and follows the registry's `intake` role before `ideas.host` (`tests/ideas.py`). A direct `--to` that
  goes out unsigned now leaves a digest in `unsigned-sends.json`, by which `ideas` skips it.

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- The whole list suite on the contact book (imessage-book-split S12): `tests/book.py` runs `tests/imessage.py`'s full
  synthetic suite again after a real `comms migrate --rig imessage --apply` (scopes first, then the shared list),
  with a case of the book's own where it differs from the old lists; `README.md` now describes the
  switch and its reversal.

- `window/` (agy-kit S8, 2026-12-25): `Regatta Messages.app`, the rig behind a window for the core's Antigravity kit. It holds the rig and the core in its
  signed body, asks before each `check`, `chats`, `read`, `allow` or `disallow`, takes at most 50 rows, refuses while the kit's registry is gone or edited,
  and answers in its window alone. The rig itself is unchanged.

- A scope's list and git (imessage-book-split S10): `allow` and `disallow` also keep `.regatta/.imessage-rig.json.*`, what a write that was
  cut short leaves beside the list with the same names, out of git. Both refuse, with nothing written, where git does not read the scope's checkout or its
  exclude file cannot be written.

- `check` and the contact book (imessage-book-split S7): each list is reported from where it is read. A list not moved gets one `owed`
  line that names the preview, `comms migrate --rig imessage --check`; a broken one is to be repaired first. For a list on the book
  `check` counts the entries, names by their place the contacts with no key, the closed ones and those with no chat to
  see, and calls the old list "not in use" without judging it; another scope's entries are counts. It also says when iMessage is
  closed to the caller, which scopes have yet to move, what the old shared list names that the book lacks, that `read: all`
  is ignored, and why `comms` does not load.

- `send` and the `/imessage` skill (imessage-rig S3): `send --self` and `send --to NAME|#N`, to the chats the caller's lists allow, by an Apple
  Event proved in the Messages store (exit 0, 2 refused, 3 not proved and never retried) or by an outbox (`send.outbox`, `--via outbox`).
  `--to` refuses a caller with no sign of a person at it, and a group refuses. On the contact book each direct send is counted by comms. `check` counts queued sends apart.

- `disallow` on the contact book (imessage-book-split S6): on a list that is on the book, `disallow` takes one contact's key off it, by
  the contact's name, `#N` or a title, once the chat has left the store too. Another chat of the same title stays listed. An
  old list is edited as before.
- `allow` on the contact book (imessage-book-split S5): on a list that is on the book, `allow` lists the chat by its key, by `#N` or
  by a title only one visible unlisted chat has, under a name of its own (`Harbour (2)` where one is taken), so a person who
  shares a name can be listed. It needs a session that says it is attended, or a terminal. An old list is
  edited as before.

- The view (imessage-book-split S4): `chats` and `read` ask `comms` where each list is. One on the contact book lists and
  hides a chat by its key alone, hides the other chats of the same Contacts card too, and shows its contact's name; one that
  cannot be read there refuses, and its old file never stands in. `allow` and `disallow` refuse a list on the book for now.
  No verb moves a list, so nothing changes on a Mac where none was moved but one `owed` line in `check` for a book file that
  does not read; where the `comms` folder of the config dir cannot be read, every verb but `check` refuses, since it may
  hold the memory of a moved list.

- Keys (imessage-book-split S3): with `comms` loaded, every chat carries its key on the contact book and the Contacts cards
  its handle is on, in memory only; no list is read from the book yet. Without `comms` the rig works as before, except on a Mac
  that has seen an iMessage list on the book, or whose record of that does not read: there every verb but `check` refuses. The
  header now says that a person's key on the book is a digest of the number, which can be guessed.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- code-quality S6: `lib/find_core.py` is `modules/regatta/templates/find_core.py` byte-for-byte (the core's parity case).
- `read` (S8): `bin/imessage-rig read --chat NAME|#N|self` with `--last`, `--since`, `--all`
  (tapbacks and group events) and `--json`, decoding `text` and `attributedBody` via
  a sibling 220 Labs tool's `body_of` under its MIT notice (dropping `U+FFFC` and matched LRO+PDF pairs while
  keeping emoji joiners), printing messages as one-line data under R6's non-instruction header,
  showing unnamed group senders as `(number hidden)`, and enforcing `Lists`' read rules.
- First release (S2): `modules/imessage-rig/` with `check`, `chats` (`--unlisted`, `--match`), `allow`
  and `disallow` over a read-only Messages store (`chat.db`, column map under that tool's MIT
  notice) and Contacts store (`AddressBook-v22.abcddb`), scoped by the core's registry (`Caller`
  and `Lists` with shared `public` entries and confidential `.regatta/imessage-rig.json` anchor
  lists). No phone number, e-mail address or chat guid is ever printed or stored in a list.
