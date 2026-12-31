# comms

One book of accounts and contacts for every communication rig (`gmail-rig`, `outlook-rig`, `discord-rig`, and once migrated `whatsapp-rig`, `imessage-rig` and `telegram-rig`), with the caller and policy rules that decide who sees an entry, who reads an account, and whether a send goes out, becomes a draft or is refused.

## Verbs

```bash
comms check [--json]
comms accounts [--rig gmail|outlook|whatsapp|imessage|telegram|discord] [--json]
comms contacts [--channel mail|whatsapp|imessage|telegram|discord] [--match TEXT] [--proposed] [--json]
comms contact add NAME --channel mail|whatsapp|telegram|discord [--scope public|own|<open>]
comms contact set NAME --send auto|confirm
comms contact remove NAME [--channel mail|whatsapp|imessage|telegram|discord]
comms contact propose NAME --channel whatsapp|telegram|discord [--account ID] [--scope public|own|<open>]
comms contact accept ID
comms drafts [--json]
comms sends --report [--days N] [--json]
comms migrate --check|--apply
comms migrate --rig imessage --check [--bind ENTRY=#N[,#N...]]... [--drop ENTRY|#N|all]...
comms migrate --rig imessage --apply --plan TOKEN [--bind ENTRY=#N[,#N...]]... [--drop ENTRY|#N|all]...
comms migrate --rig imessage --rollback --check [--accept #N|ENTRY|NAME|opens]...
comms migrate --rig imessage --rollback --apply --plan TOKEN [--accept #N|ENTRY|NAME|opens]...
comms migrate --rig telegram [--rollback] --check
comms migrate --rig telegram [--rollback] --apply --plan TOKEN
```

Exit codes: `0` done or ready, `1` not ready (`check` when something is owed or `FAIL`), `2` refused or usage error.

No verb takes or prints an e-mail address or a phone number on stdout, stderr or `--json` (the single exception is `comms contact accept` on the owner's terminal before confirmation). Rigs load `modules/comms/lib/commslib.py` in process through the core (`common.module_path("comms")` and `common.load_source`), check `commslib.API == 1`, and receive resolved handles on `Decision.handles`.

Helm reads waiting-draft counts through `commslib.card_summaries(book)`, with
`load_book(include_state=False)` to omit tokens and send logs. This local board input reads
`card.json` without refreshing it, creating state or opening draft ledgers or thread refs.
It validates managed custody parents without changing them and returns only account identity,
rig, scope, the validated scope anchor, draft and contact-proposal counts and update time;
Helm uses the anchor for private scope membership and removes it before shared export.
Missing summaries or two zero counts add no card; malformed summaries refuse.

## The reply call

An account of a mail rig with a `playbook` (the path of a plain text or Markdown file with your instructions for that mailbox) has its new mail answered by its scheduled job. For each thread with new mail, `watch` makes one model call that holds that thread and the playbook and nothing else: no tool, no settings, no memory file. Of the thread it holds only the messages the person being answered wrote or got (From, To or Cc), under the names those messages show, never your book's. The answer is the text of a reply, or the word for no reply, and it goes the way of any unattended reply: `decide` sends it, drafts it or refuses it.

- One call per thread a day, whatever came of it, never a second one for the same message, and at most 100 a day per account. The attempts are in `reply-calls.json` beside the send log.
- Nothing is sent or drafted once a newer message, yours included, has come while the text was written.
- No call where you wrote last, where the newest message may not be read under the account's `read`, or for automatic mail. An unattended caller also leaves mail with `List-Unsubscribe`, an empty `Return-Path` or a rig's own mark unanswered.
- No call from a `watch` run by hand: mail that such a pass finds is listed and never answered.
- The model is the `comms.reply` row of `settings/models.json`, through the core's gate. To turn the calls off, take `playbook` out of the account in the book, or copy that file to the config dir's `comms/models.json` with the row's `provider` set to `off`; a `GATE_COMMS_REPLY_PROVIDER` you export does not reach the scheduled job. The login is the one lighthouse's `account pick` names for the account's scope; with none a confidential account makes no call, and any other uses the job's own login.
- Dates, amounts and other numbers may be masked in what the model sees, and attachments are not shown; it is told so, and to stay silent where the answer depends on one.
- A call that fails ends that pass's calls, and so do a damaged record of the attempts and a change of the account in the book; the mail stays listed. An answer that is cut or over 8,000 characters is dropped, for its own thread alone. Each call is a row of the send log, and `sends --report` sums their number and list cost.
- A pass holds its account until its replies are made, up to two minutes a thread. Meanwhile gmail-rig refuses a send from that account, naming the lock, and outlook-rig waits.
- `check` names a playbook that is missing, empty or over 16,000 characters, or a damaged `reply-calls.json`, on the host that watches the account.

## The work-contacts hook

`hooks/contacts_scope.py` (SessionStart) names, in the session's environment, the contact books the owner's texting
skill may use. The owner's own login gets every book; a seat gets the books the config dir's `comms/seats.json` lists
for its label (`{"seats": {"<label>": ["<book>", …]}}`); a login it cannot establish gets none, and while the map is
missing or names no seat a session with `CLAUDE_CONFIG_DIR` set gets none, the owner's too. It asks lighthouse's
`account` whose login the session is on. The overlay's installer wires it; a plugin install does not. It is held from
the public copy for now.

## Moving existing messenger configs

`comms migrate --check` writes nothing and reports `ok`, `owed` or `FAIL` per rig (inside a confidential scope, `skip` for the shared
WhatsApp and Telegram accounts, judged from outside). Exit `1`
means migration is owed or a source config does not read (an old iMessage entry that needs repair shows in the
preview below); exit `2` means the registry or a
book does not read. WhatsApp's preview counts today's readable chats and those remaining
after migration, without naming them. List contacts with `comms contact add NAME --channel
whatsapp`, or set the account's `read` to `all` to keep read reach; sends still need contacts.

The owner runs `comms migrate --apply` at a terminal on each host. It adds the public WhatsApp
account. iMessage's and Telegram's lists are not moved by it: a line for each says where that list is, `owed` on the
old one. `--check` exits `1` while one is owed; an apply does not. A host with none of telegram-rig's files has nothing to
move there. The rigs' old configs, self settings, ideas and transport settings stay in place. WhatsApp
starts using the book when its account is present; the other two integrate separately, a list at a time.

`comms migrate --rig telegram` moves Telegram's one list, the public one, from outside every confidential scope. It may as
well stay: the book holds no Telegram chats yet, so a switch stops `chats`, `read` and `send --to` on every host that shares
the book, and puts comms' daily cap on unattended `send --self`, counted on each host. `--check` says so, with what the account
will be, a scope's book that does not read (it holds `send --self` back, never the switch) and a shared book that is a link
into a cloud drive, where the scheduled intake may stop filing while `check` in a session is well. It writes nothing. At the
owner's terminal it ends with a plan token, sixteen letters over the book and all it said; `--apply --plan TOKEN` writes that plan
there and refuses once either has moved. Only Telegram's account, added where there is none, and its switch record change.
`--rollback` takes the same two steps back: the record becomes `legacy`, the account stays, and the three verbs return.
Exit `1` means there is a plan or something to mend, `0` that the list is where it was asked to be, `2` a refusal. A switch or a way back
reaches the other hosts at their next call that can read the book: after a way back, one whose job may not open a link into a
drive goes on refusing until `telegram-rig check` runs there in a session. On the host that runs the intake, look at its log after the first run on the book.

`comms migrate --rig imessage --check` previews the caller's own old iMessage list: the public one from outside every
confidential scope, a scope's from inside it. It writes nothing, not even the host's memory below. At the owner's terminal
each entry stands by its place with the chats it grants and those it only hides (a shared name, another spelling), by
imessage-rig's own rules; then the other chats that could be bound, what on the book would go on hiding after the move, what
is still to settle, and a plan token. The token is sixteen letters over the list, the book file (for a scope's list the shared one too), what would go wrong with it, the other contacts the move would close or bring back, and the
key behind each chat an entry names. Any other caller sees counts. Exit `1` means the list is not on the book, `0` that it is; `2` where it
cannot be judged: no Messages store, a list or book that does not read, another scope's list torn or its checkout missing,
another list's book lost, a session across scopes. A `FAIL` line there, or the scopes' lists that must move first, holds the apply back.

What the preview leaves open is settled there, at the terminal, and the answers are typed again each time (quote a `#`, which
a shell may read as a comment). A chat an entry grants is bound to it without a word. An entry that lists nothing, or nothing any
more, needs an answer of its own unless it is a repeat, and so does each chat an entry only names:

- `--bind '2=#24,#17'` lists chats for entry 2, beside those it grants: one it names, or any other shown.
- `--drop '#24'` lets a chat go, whichever entries name it. `--drop 2` lets an entry go, with a repeat of it alone and each chat no other
  entry names: one that a standing entry names waits for its own answer. `--drop all` lets the whole list go; a lost book whose old list holds nothing needs it.

The preview then shows the contacts the list would become, one for each key: named after the chat, `(2)` and on where the name is
taken, `Group (2)` or `Person (2)` where comms takes no such name. It says what is let go and, for a scope's list, what that
opens outside, and the token covers the answers. Refused: a chat bound to two entries, or bound and let go (two numbers of the store
may be one chat to the book), a chat with no key, an entry that is not there, any bind with no Contacts store, and, as a missing one,
a chat another scope hides or, in the public list's preview, one a scope's book holds a key for: of those the list grants now, the preview gives the count alone. In the preview of a public list whose book was lost, what a shared contact there hid for a
confidential scope stays hidden; it refuses where such a contact has no key. In that of a scope's list whose book was lost and whose
file still reads, each chat the file hid and no entry names is to be settled too, bar one that a listed chat's card keeps hidden; let go, the preview
says that another chat of that person, not shown here, may be seen outside. A contact there whose iMessage handle is no chat's key refuses the apply until it is mended or taken off. A contact with the key
of a chat that is not shown here stays, with that key, and goes on hiding it, after `--drop all` too: `comms contact remove NAME --channel imessage` takes it off, or, where comms
holds the contact closed or the key stands under another spelling of the channel (`iMessage`), neither of which that verb reaches, your own edit of the book file. A chat this scope's list hides is shown there even while a namesake's
key on the book hides it by its name alone. Where another scope's old list names it too it is not shown: the preview says that a chat such an entry names may be seen outside.

`comms migrate --rig imessage --apply --plan TOKEN`, with the same `--bind` and `--drop` as the preview that ended with that token, moves the
list, at the owner's terminal alone. **Scopes first, each from inside its own folder, on every host that shares the book; the public list last, once.**
Under imessage-rig's list lock and the book's, the plan is made again: a list, a book, a chat's key or an answer that has moved since refuses. So does

- an entry or chat still to settle, and any plan of a list with entries on a host with no Contacts store;
- the public list, while a scope's old list here holds entries;
- a file that would close a live contact, one scope's key closing the shared contact that has it, for every channel: let the chat go,
  or take the shared one's handle off first with `comms contact remove NAME --channel imessage`, outside the scope;
- a contact that would close iMessage outside, a public account that is not good, a book file git tracks, gone from the folder or not, or that a line of the repo's puts back in its sight, a scope's folder
  inside another checkout or shared with another confidential scope, and a host that could not remember the move.

A contact with other handles that the book holds closed now, by an iMessage handle the move takes away, is live again after it: the preview names its place, and the apply its new one.

One file is written, in one rename: a cut before it changes nothing, and after it the list is on the book. The plan's contacts take the place of
every iMessage handle there, bar a shared contact that names a confidential scope: that scope's, it stays and goes on hiding its chat. The record
says which old entry each key came from, and the public list gets its account where there is none. Other channels, accounts and records stay, and so does
the old list, which is read no more. A list on the book is never imported again (`ok`, exit `0`), so a chat taken off on another host stays off.

`comms migrate --rig imessage --rollback` takes the caller's own list back, by the same two steps. **The public list first, once, then each
scope's**: a scope's refuses while the public one is on the book. Every host that shares the book then reads its own old list again, so ask
`--rollback --check` on each of them first. Only the record changes, to `legacy`: the contacts stay in the book file, where the rigs read no list from
them, and a later move takes their place. An unedited move goes back to the access there was before it.

The preview compares this host's old list with the book, by imessage-rig's own rules, and shows the word that accepts each change:

- `--accept '#4'`: a chat that the old list would list and the book does not, or, for a scope's list, one that would be seen outside.
- `--accept 3`: an old entry that is not on the book, or not all of it: let go at the move, or taken off since, its chat here or not; or one
  that would list, inside a confidential scope, a chat not shown here. A group is judged by its id. A person is judged by the keys that came of the entry,
  and by whether the move let a chat of it go, while the old list is the one that moved (the record holds its digest), else by the chats here.
- `--accept 'Sam Sample'`: a contact the old list does not list, or, in a scope, may not hide any more, its chat here or not. A shared contact that
  names a confidential scope goes by its place, `--accept 'contact 4'`, and its chat is not named. For the public list, a contact that came with the
  move and that the old list may not hold is a note, as is a chat the book lists that would not be shown here: neither opens a thing.
- `--accept opens`: a scope's list here never moved, and closes iMessage outside its scope only while the public list is on the book. The preview counts
  the chats that would be seen here.

`--apply --plan TOKEN`, with the same words, refuses while one of these waits, or once anything the preview read has moved. It goes by the record
alone, so it is open where the book refuses for want of an account, or where this host's memory does not read, once every other list here has a
record of its own, on the book or back from it. It refuses where another list's book is lost or does not read, or has an entry with no name, or a contact with no
chat's key, that closes iMessage here, where a confidential scope's checkout is not on this host, where this host's old list does not read, and with no Contacts store where
that list names a person or, for a scope's, the book lists one.

## Where the book lives

- **Non-confidential entries**: `$REGATTA_CONFIG/comms/book.json` (by default `.config/regatta` in the home folder), supplied by the overlay.
- **A confidential scope's entries**: `.regatta/comms.json` inside that scope's anchor checkout (its first `repos` member in `repos.json`), mode `0600`, kept out of git through `.git/info/exclude`. Outside that scope, the file is read only to subtract its handles and ids from the shared file; another scope's entry answers word for word as a missing name.

Both books must be regular files. The shared book may link to a regular file supplied by the overlay; a directory, FIFO, device or a link to one refuses without reading it.

```json
{
  "v": 1,
  "accounts": [
    {
      "id": "me",
      "rig": "gmail",
      "address": "<user>@<domain>",
      "scopes": ["public"],
      "read": "listed",
      "cap": 10,
      "watch": "node-a"
    }
  ],
  "contacts": [
    {
      "name": "Sam Example",
      "scopes": ["public"],
      "send": "auto",
      "handles": {
        "mail": "<sam>@<domain>",
        "imessage": "person:v1:<64 hex>"
      }
    }
  ]
}
```

A confidential scope's file carries `"scope": "<scope>"` at the top level and entries whose `scopes` list is `[<scope>]`.

## The old list or the book

For `imessage` and `telegram`, a record in a list's book file says which list the rig reads, never both:
`{"switched": {"imessage": {"v": 1, "source": "book"}}}`, or `"source": "legacy"` for a list moved back. The
public list's record is in the shared book, a confidential scope's in its own. `commslib.rig_source(rig, unit)`
is the only judge of it: `imessage_units`, and `allow_imessage` before it writes, look at the record once more, in the file they then read, and `comms migrate --rig telegram` asks `comms_switch.look`, the same table for a preview, which writes nothing, says `lost` for a list this host remembers and the book holds no record of (as `comms migrate --rig imessage` does), and refuses a list on the book that this host could not remember. It answers `old`, `book` or `refuse`, with a reason that names no scope.

Each host remembers which lists it has seen on the book, in `$REGATTA_CONFIG/comms/on-book.json` (`0600`; a scope
stands there as a digest). `rig_source` writes it by itself before it first answers `book`, and clears the list's row
when the record reads `legacy`; with `peek=True`, a preview's form, it writes nothing and answers `lost` for a remembered list whose book holds no record. A remembered list whose book is lost or torn then refuses, and its outdated old list
does not come back; a scope not in the registry, or whose checkout is not on this host, answers `old` all the same. Without a record or a memory the answer is `old` and nothing is written. A memory that cannot be read, or whose folder
cannot, may hold any list: all refuse but one whose record reads `legacy`. imessage-rig asks through `imessage_units`;
telegram-rig asks before each verb that sends or reads. A call that settles a record with the memory holds its own rig's lock while it reads the book
(`.on-book-imessage.lock`, and Telegram's `.on-book.lock`), so one that stalls there holds up no call of the other rig.

## Rules

- **Messenger self notices**: `decide(book, caller, "send", account_id, "self", sends_today=count)` on a non-mail account needs no contact and returns no handle. The rig resolves its own destination. Scope checks, explicit send denial, attachments and the daily cap still apply. Missing `can_send` permits `self`, including when contact sends gain a draft default; at the cap an unattended caller refuses and an attended caller gets `send on the owner's word`. Mail still treats `self` as a contact name. `API` remains `1`.
- **One count per messenger send**: `reserve_send(book, caller, account_id, target)` takes a send's place in today's count before the rig makes it. Under the ledger's lock it counts, asks `decide` and writes the row with exit `3`, or raises `Refused`; `settle_send(ledger, row, exit_code=)` then says `0` (proved) or `2` (did not go, its place is free again). Two sends racing for the last place cannot both pass, a send cut short or not proved stays at `3` and counts, and a ledger that does not read refuses every caller. An attended send has its row too, which the cap does not count. `dry_run=True` judges the same and writes nothing. telegram-rig's bot sends go through it on the book.
- **The robot's signature** (since 2026-12-08): `sign(text, scope)` appends a blank line and the signature (`<config>/comms/signature`, non-blank lines joined with a space so an overlay that writes one word per line arrives whole; default `🤖 sent by an agent`; an empty file turns it off) to a message an agent sends to another person; a text already ending in it is left alone. Rigs call it on every send road but a note to self (`send --self`), with the caller and the account (or the `Decision`) as the scope. A household scope keeps its own sign-off, so ours is never added there: `<config>/comms/signature-unsigned` names the exempt scopes (one per line or whitespace-separated; an empty file leaves none exempt), and when that file is absent any registry scope named `household` or listing a non-glob `household` repo is exempt by default; one household scope among several keeps a message unsigned, and a caller with no scope (open outside every scope, mixed, torn) signs. A text that already ends in another system's fixed sign-off is left alone too (`<config>/comms/signoffs`, entries separated by `|` so multi-word markers survive a one-word-per-line overlay write, or one multi-word line per marker when written by hand). `sign(..., mentions=False)` drops a leading `@` before a handle (`🤖 @acct-robot` becomes `🤖 acct-robot`) for a channel that would link it as a mention.
- **Closed shapes**: an unknown `rig`, an account id off `[a-z0-9][a-z0-9-]{0,30}`, a mail account with no address, a confidential scope named in the shared file, another scope or `public` in a scope's file, an empty or unknown `scopes` list, a contact name shaped like an address or a number, a group with a mail handle or without a `group:<12 hex>` handle, a group whose `admin_yes` is present and no `YYYY-MM-DD` date (on a person it is dropped), duplicate ids, names or mail handles in one file, and a shared account id or contact handle that a confidential scope's book also lists (the scope's stands; outside that scope `check` prints only a count).
- **A group contact** is proposed by a rig in process (`record_proposal(..., kind="group")`: whatsapp-rig's `propose --chat`), with the `group:` digest of the group's id as its handle; no `comms` verb types one. An attended caller proposes it and the owner accepts it at a terminal, as `send=confirm`. It joins a same-named group contact that has no handle on that channel, and is refused where a person holds the name.
- **iMessage by key**: `handles.imessage` holds a chat's key, which `imessage_key` alone makes: `group:<12 hex>` of the group's id, or `person:v1:<64 hex>` of the person's one handle in the store. `imessage_entries(raw_book, unit, reg)` reads one book file's iMessage entries as they stand on disk. An entry grants only when its own file keeps the contact live, under the channel `imessage` exactly, with a key; a shared contact `load_book` closes because a scope's book lists any one of its handles must lose its grant in the caller, as `imessage_units` has it: the call a rig makes, for every list of the host, the entries all from one read of the files. A closed contact's key in a scope's book still hides its chat from outside; an entry there with no key (a typed number or name, an unknown channel, unreadable handles) grants nothing and may name any chat. A name that an older `migrate` wrote there is such a keyless entry. A shared contact that names a confidential scope hides and grants nothing. A shared contact of an open scope lists its chat for every caller, as `sees` has it. A key is guarded as a handle is and never printed.
- **Listing an iMessage chat**: `allow_imessage(caller, unit, key=, title=)` is the one way in, called by `imessage-rig allow` for a list on the book; `contact add`, `propose` and `accept` refuse the channel and name that verb. For an attended caller and its own list alone, under the book's lock, it reads every list on the book again (one still old is the rig's to judge first) and adds a `send=confirm` contact by the key, then reads it back. A key the list grants already is left as it is. The contact is named after the chat's title, `<title> (2)` where a contact of the file, a closed one too, or, for a scope's list, a live shared one has that name, and `Group (2)` or `Person (2)` where comms takes no such name or its digits would be masked; it never joins a contact of the same name.
- **Taking an iMessage chat off a list**: `disallow_imessage(caller, unit, name=, key=)`, called by `imessage-rig disallow` for a list on the book, takes the key off one contact, named as the caller read it, by the same rules of who may. The contact stays where it has another channel. One a scope's book closes goes like any other: `ImessageEntry.in_file` tells what the list's own file grants, apart from `grants`. Other contacts of that key are left, and the names of those that still list the chat are the answer. `contact remove NAME --channel C` takes one handle off in the same way, for a list on the book or not: both refuse where the handle changed since it was read, and read the file back.
- **Narrowing defaults**: an absent or unrecognised `send` reads as `confirm`, an absent or unrecognised `read` reads as `listed`, an invalid `cap` reads as `0`, `ideas` on a confidential account is off, and a confidential account's `playbook` outside its scope's paths is off. `check` names every invalid word and counts entries relying on the defaults.
- **The caller**: `torn` (the registry is present and unreadable: every verb but `check` refuses), `conf:<scope>` (every folder of `caller_dirs` is inside that one confidential scope: reads non-confidential and its own, sends only from its own accounts to its own contacts), `mixed` (folders touch a confidential scope without all lying inside one: reads non-confidential, sends nothing), `open:<scopes>` (every open scope taking the working checkout), or `open:` (outside every repo).
