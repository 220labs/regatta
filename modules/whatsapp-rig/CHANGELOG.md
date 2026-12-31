# Changelog — whatsapp-rig

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- What another scope hides is read through comms' `foreign_handles`; nothing changes in what shows. An older comms refuses.

- Groups on the comms book list by id: a `kind: group` contact holding the digest of the group's id lists it
  through a rename, a shared name or none, and decides over a contact of the group's name, which still lists.
  `propose --chat '#N' [--name CONTACT]` records that contact as a proposal for the owner to accept at a
  terminal; it writes no book, prints and keeps no id, and refuses an unattended, mixed or off-book caller.
  `check`'s `owed` line for an unlisted group names the command. A `group:` handle matches ids alone, so a
  chat that takes such a text for its name is not the group. A contact named in `--to` keeps comms' verdict on it:
  the group's `auto` contact never lifts another's `confirm`, and a closed contact's name, or unattended the name
  of one with no WhatsApp handle, sends to nobody. `propose` and `check` name what an accept would refuse: a name or
  an id a closed contact holds, two contacts of one id, a name that is `self` or `#N`. A contact whose handle
  fits two chats reaches neither, a printed placeholder names no chat, and a chat another scope hides counts
  as no twin of a visible one.

- Verification retains matching unfiled row identities for intake exclusion. A send filed into
  another chat after the proof wait expires no longer becomes an idea; it remains unproved.

- Ideas intake separates chat resolution from cursor and filing work, keeping the command
  within the function-size gate while retaining its refusals and backfill behavior.

- First-run ideas backfill defers while an own text row awaits its chat, without filing older
  ideas or saving a cursor. Retrying after filing selects the requested last N eligible ideas.

- Group sends hand the installed shortcut the store's group id, accepting digits or dashed digits
  before `@g.us` and refusing any other shape. Shared, empty and number-shaped names now work;
  a printed placeholder such as `(unnamed)` in `send.groups` authorizes nothing.
  Unfiled rows are neither proof nor misroutes; intake waits before them, for up to an hour, so a rig send is not taken for an idea while WhatsApp files it.
  New `sent.json` rows hash ids (old rows still match); config diagnostics show digests. The ledger adds target kinds; `check [--json]` adds group counts.

- Group sends (the owner, 2026-12-13: a team follows a thread a one-to-one message hides): `send --to` reaches a
  group that `send.groups` names (by its name, `#N` or `…@g.us` id), through the intent road only: the `whatsapp-rig
  send` shortcut is handed the group's id (above), the message carries the robot's signature as a person send does, and it
  is proved under the group's own jid (a row elsewhere is misrouted). Every other group stays refused; the keys
  road and a list that does not read refuse (an entry that resolves to no single chat sends nothing and holds no other); the unattended gate is a person's (without the comms book a group
  goes headless only where `send.unattended_to` names it; under it, only as an `auto` contact). A group's dry run
  prints the text. `check` names the groups it may send to, fails a list that does not read, and under the book says
  `owed` for a named group no contact lists, with the way out for its case, and names no group another
  scope's book holds. Person sends are unchanged. The rig's own first live send is not yet run.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs.

- Robot signature (owner, 2026-12-08): `send --to` appends a blank line and the robot's signature (comms' `sign`: `comms/signature`, by default `🤖 sent by an agent`) to the text, on both roads, before the proof looks for it; a text already ending in it is not signed twice. `--self` (and `--to self`) notes stay unsigned, a household caller (`comms/signature-unsigned`, or when absent any registry scope holding `household`, which keeps its own sign-off) is never signed, nor is a text already ending in another system's fixed sign-off (`comms/signoffs`); there is no per-message opt-out. Without a book account the signature still applies (comms is loaded for the caller's scope); with no comms at all it signs with the generic fallback line as a non-household caller. Not run on the keystroke road against the real app: its multi-line box compare is covered by the stand-in only.

- code-quality S6: `lib/find_core.py` is `modules/regatta/templates/find_core.py` byte-for-byte (the core's parity case).
- S11: once its account is on the comms book, chats/read use listed contacts (or `read=all`), `chats --unlisted --match` discovers others, and sends use comms' scope, confirmation and daily-cap rules. Self stays built in; public-account sends and ideas refuse confidential/mixed callers. Legacy reach and the unattended list remain until migration. Ideas and transport config stay in place; migrated sends also record comms ledger metadata. Declares the comms dependency and checks API 1. The switch is the shared book's raw account (its rig folded for case and spacing, so a closed "WhatsApp " never restores legacy reach; an account moved to another rig name is an account removed); before it, a registry or scope book that does not read leaves the rig as it was. A chat stored under a placeholder, or a name two chats share, is never listed; a closed scope contact still hides its chat; a send refuses when the contact's name names another entry; a ledger that cannot be written keeps the send's exit code, and an auto send waits until it can be written; a dangling link on the shared book's way (the book, its folder or the config dir itself), or a book path that cannot be read, refuses; `self` and `#N` resolve before any contact's name; `chats --unlisted` before migration says why it lists nothing. A dry run of an auto send writes no comms state; a comms that does not load (or predates the book keys this rig reads) leaves the rig as it was before migration and refuses after it.

- `install --shortcuts [--check]` writes the intent road's missing shortcuts, unsigned, into a fresh
  private temp folder, the own number read from the app's preferences and never printed; `--check`
  writes nothing, and it prints one sign-and-open command per file. An install of this module alone can
  now make them; a missing shortcut's refusal and `check` name the verb. `check` names each chat
  `send.unattended_to` allows (a `#N` follows the store's row), the send wait must be finite and 0 or more
  on both roads, and only this user's running WhatsApp counts as running.
- `send` goes through WhatsApp's own Siri intent by default (`send.road: intent`, design S3,
  2026-11-27): the shortcuts `whatsapp-rig self` (text) and `whatsapp-rig send` (a `{to, text}`
  dictionary) run under `shortcuts run`, bounded at 60 s, with no window, no keystroke and no
  Accessibility; a quit WhatsApp is started hidden first, since the intent only queues without it.
  The keystroke road stays behind `send.road: keys`. On both roads a row that lands in another chat
  reads as misrouted (exit 3), a group stays refused, and an unattended caller sends only to the
  owner or to a chat `send.unattended_to` names. `check` reports the road, the app's Intents
  extension and the two shortcuts; `sends.jsonl` records the road each send took.
- Both installer modes refuse a relative `ideas.inbox` with a clear diagnostic before any
  job or cursor is written, so accepted inboxes work from the scheduled job's working directory.
- The own id reads where Python cannot parse the app's preferences (2026-11-25): the first Mac's file
  holds a date in year 0, which `plistlib` refuses whole, so `check` said "no number" and `send --self`
  refused. The rig now falls back to `plutil -extract`, one key at a time (`WHATSAPP_RIG_PLUTIL`, the test
  seam); with no plutil (Linux) the own id stays unknown, as before. The README names a split Sparks
  config as an inbox that takes the rig's notes.
- Dictionary intent probes classify both own ids as self. Installation refuses logbooks with
  issues disabled and resolves launchd log paths when the state folder is configured relatively.
- Installation initializes a missing intake cursor and verifies logbook access and its `bug`
  label using the saved job environment. Readiness refusals still return `check --json`'s
  object and send counts. The S1 intent probe requires an expected chat and rejects misrouting.
- A daily standing ideas agent via `install --schedule [--check]`, with read-only readiness checks,
  main-checkout paths and logbook failure notices. `ideas` and `check` refuse a stopped app or a
  stale/empty store (`ideas.stale_days`, default 7). `sends.jsonl` records outcome metadata for each
  real send attempt; `check [--json]` reports 30-day counts. Skipped proof exits 3, and keystroke
  diagnostics no longer echo command output that could hold message text.
- First release (2026-11-14): `whatsapp-rig check|chats|read|send|ideas` over WhatsApp
  Desktop's own store on the Mac, read-only. `send` goes through the app's `whatsapp://send` link and a
  Return keystroke, proved only once the message shows in the store as the owner's own. `ideas` files the
  owner's own messages (the chat with yourself, or any chat with a prefix) into a Sparks inbox, with a
  cursor. No number is ever printed.
- The first live send (2026-11-14): Return is keyed only once WhatsApp is in front with exactly the
  text in its focused message box, else the send refuses with nothing typed. A self send is proved under
  every own id, since the app made the chat with yourself under the private one.
- A name that is the number itself (a chat or a group sender WhatsApp has no name for) shows as
  `(number hidden)`. An ideas cursor past the store's newest message refuses (the owner's pick on the fix round, 2026-11-15).
- The landing's second review: `ideas` reads every chat with yourself (the number's and the private
  id's); the rig's own sends are skipped by their row once proved, else by text in their own chat and
  window, and the record is pruned by the cursor (a 5,000-record cap guards only the file's size); `--backfill` below 0 and `chats
  --limit` below 1 refuse, a broadcast chat refuses as one, and the proof's wait counts from the Return. A send is proved only by a row made after it began, and
  `--to` the chat with yourself takes `--self`'s road.
