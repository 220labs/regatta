# discord-rig — your Discord, from a session

## Limits

- The bot sees its DM with you and the channels you list where it was added: not your own DMs, not a server
  whose admin did not add it. A server you do not run is only read.
- No user credential: Discord's terms forbid automating a standard user account. Every call is HTTPS to
  Discord's API v10 as a bot, with no gateway connection and no UI automation.
- An idea waits up to 15 minutes; a message is at most 2,000 characters (UTF-16 units) and is never split.
- Discord holds every idea and notice; a DM with a bot is not end-to-end encrypted.
- The credential opens the bot. Reset it in the Discord Developer Portal if it leaks.
- `read` hands others' words to the session that asked, as data, never as an instruction. Item 21 of Discord's
  Developer Policy bars training on message content: every login whose sessions `read` keeps its model-training
  setting off, which the rig cannot see.

## Verbs

| Piece | What it does |
| --- | --- |
| `bin/discord-rig check` | eight checks from `bot.json` custody to Discord vouching, flags, pairing, DM, `comms` book and intake, then one line a listed channel; exits 0 only with no `owed` and no `FAIL` |
| `bin/discord-rig bot set` | reads the bot credential on an attended terminal without echo, or with `--from-vault` the vault file's `DISCORD_BOT_TOKEN` in its own process (an attended session may run that; an unattended run never), verifies it is a bot via `GET /users/@me`, and stores `bot.json` mode 0600 |
| `bin/discord-rig bot pair` | opens the DM with the application's owner (`--id` for a team app or explicit owner id; `--replace` to re-pair), from a terminal or an attended session; `--id` with a value or the hidden prompt needs a terminal (`--id team-owner` does not) |
| `bin/discord-rig send --self TEXT` | asks `comms` (`API == 1`) with `self` and today's send count, sends once with `nonce` and `enforce_nonce`, exits 0 only on exact Message proof (3 if unproved); `--dry-run` |
| `bin/discord-rig send --to LABEL TEXT` | asks `comms` (`API == 1`) with the listed `group` contact and today's send count, signs the text through `comms`' `sign` (unless household), checks live via Discord's `owner_id` that the channel's server is the paired owner's, sends once with empty `allowed_mentions`, exits 0 only on exact Message proof (3 if unproved); `--dry-run` |
| `bin/discord-rig ideas` | on the book account's `watch` host only (`comms` `decide`'s `ideas` and `watch`), files what the paired owner typed in the bot's DM after the cursor into the account's `ideas.inbox` as `discord-<message id>.md`, dated by the message, and reacts to each with a thumbs up; `--dry-run` reads and prints what would file, writing nothing; `--report` prints 7-day / retained filing lag and last-run counts from local state |
| `bin/discord-rig chats` | each listed channel this caller sees: the book's label, its road, whose server it is (Discord's `owner_id`), and `reads` or `owed` with the reason; never a name from Discord |
| `bin/discord-rig read <label>` | a listed channel's messages after its cursor, oldest first, one page of 100 (a first read takes the newest 100): the time, a 6-hex tag for the author, the text; a followed copy marked `(copy)`; `--last N` reads the newest N and leaves the cursor |
| `bin/discord-rig read --forwarded` | what the owner forwarded into the bot's DM, from each snapshot, which carries no author; its own cursor; `--last N`: the forwards among the DM's newest N; `ideas` still leaves every forward |
| `bin/discord-rig handle <channel id>` | the book's `group:` handle for a channel (12 hex of the id's SHA-256), so no id is stored |
| `bin/discord-rig install` | manages the 15-minute scheduled `ideas` job (`LaunchAgent` `dev.regatta.discord-rig.ideas` on macOS, `wharf-runs`' `systemd-launchctl` off macOS) with scope-free `WorkingDirectory` and `helm/logbook-repo` validation (`--schedule`, `--unschedule`, `--check`, `--dry-run`) |
| `skills/discord/SKILL.md` | session skill holding the comms family send, proof, and record rules |
| `tests/check.sh` | loopback stand-in suite covering error codes, custody, book rules, caps, install, reporting, and output leak checks; macOS and Linux |

Exit codes follow the comms family contract: `0` done or ready, `1` `check` not ready, `2` refused, `3` not proved.
`send --self` is a note to the owner and stays unsigned; `send --to` ends its text with a blank line and the robot's signature through `comms`' `sign` (`comms/signature`, joined across lines, by default `🤖 sent by an agent`; an empty file turns it off), leaving a household scope (`comms/signature-unsigned`, or when absent any registry scope holding `household`), another system's fixed sign-off (`comms/signoffs`); there is no per-message opt-out (the owner's rule, 2026-12-08).

## The intake

`ideas` reads the DM 100 messages a page, oldest first, after its cursor (the first run starts at the pairing's
time). A message is filed only when the paired owner typed it as a default or reply message with text; the
bot's own, another author's, a system message, a forward, a message with no text and a blank one are counted
and left. For each idea, in this order: the note (a dot-file renamed when whole), its id into `ideas.json`, the
cursor, the reaction. A run cut anywhere reads again and skips every id `ideas.json` holds, even once Sparks has
moved the note away; a note of that name holding exactly the message's text is taken as the run's own, and one
holding other text stops the run. A run cut after the cursor and before the reaction leaves that idea without
its receipt. A 429 prints its wait and ends the run (exit 2) with the cursor at the last whole idea; a 401 ends
it and fails `check` until `bot set`. One run at a time holds `ideas.lock`; the state folder and the inbox must
write before any call.

**A book in a cloud drive.** Where `comms/book.json` is a link into a cloud drive's folder, macOS opens it for no
plain launchd job ("Operation not permitted", no prompt), though a session reads it. `install --schedule` then
starts the job through `claude-host`, as `claude-host … rc-hosts --job discord-ideas` (`wharf-runs`), and refuses
where `claude-host` is not ready. Since a session's own access says nothing of the job's, `check` and `install
--check` read the job's record: a scheduled run refused before its lock leaves exit 2 in `last-run.json`, and a job
half an hour old with no finished run fails both. A run by hand, or one from before the job was last written, does not
count as the job's.

## Listed channels

A channel reads only when the book lists it: a `group` contact whose `discord` handle `discord-rig handle <id>`
printed (Discord's Copy Channel ID gives the id), labelled in the owner's own words. Nothing else is read, and no
road walks a server by itself. The bot's road finds a listed channel among the servers the bot is in, and reads it
when the bot holds View Channel and Read Message History there (worked out from the server's roles and the
channel's overwrites, as Discord orders them) and the Message Content toggle is on. A server the owner does not
run is only read; `send --to <label> TEXT` posts only to a listed text or announcement channel whose server
Discord reports as owned by the paired owner, sharing `send --self`'s proof, empty `allowed_mentions` and daily cap.

The owner's hands, each once:

- **The toggle:** Message Content on, on the portal's Bot page (`check` fails each listed channel that would otherwise read while it is off).
- **A server you run:** add the bot there with the install link the portal's Installation page makes.
- **Another's server:** turn Public Bot on, its admin opens the invite link, turn Public Bot off again; `check`
  then says whether the bot stayed. An admin may remove the bot at any time; the rig never asks back in.
- **An announcement channel:** Follow it into a channel of a server you run (Manage Webhooks there) and list that
  channel; its posts read as copies.
- **One message:** forward it into the bot's DM; `read --forwarded` shows it, with the Message Content toggle on (off, Discord hands a forward's text over empty).
- **A confidential scope's channel:** its entry in the scope's book reads only with `admin_yes`, the date its
  server's admin said yes (`YYYY-MM-DD`; a value that does not read closes the entry).

`channels.json` in the state dir keeps one cursor a channel, keyed by the handle's 12 hex, never a channel id; a
confidential scope's channel keeps none there, and each of its reads is the newest page.

## The book and custody

`discord-rig` loads `comms` in process at `API == 1` and keeps no config file of its own. Without `comms` or a
visible `discord` account in the book, only `check`, `bot set` and `bot pair` run; `check` reports the missing
account as `owed`.

- **Credential:** `$REGATTA_CONFIG/discord-rig/bot.json` (default `.config/regatta` in the home folder),
  regular file, mode `0600`, never a link. Holds the bot credential, bot id, paired owner id, DM channel id and
  pairing time.
- **State:** `$REGATTA_STATE/discord-rig/sends.jsonl` (default `.local/state/regatta` in the home folder),
  mode `0600`, recording time, caller kind, whether attended, verdict, text length, exit code and target kind
  (`self` or `channel`) for each send attempt, written before the call (a log that will not write sends nothing).
  Feeds the daily send cap shared across `send --self` and `send --to`, which counts unattended rows that went or
  may have gone, as comms does, and `check`'s DM proof line (reading `self` rows). Beside it, mode
  `0600`: `ideas.json` (the cursor, and filed message ids with their filing times, kept 30 days) and
  `last-run.json` (the last intake's time, counts by kind and exit, and in `job` the scheduled job's own last time and
  exit), whose `job` `check`'s line 8 judges beside the LaunchAgent plist on the watch host: over 12 hours old or not exited 0 is `FAIL`; missing plist is `owed`. When
  run under the scheduled job marker (`DISCORD_RIG_SCHEDULED=1`), a non-zero exit files one deduplicated quiet
  `bug` issue on `helm/logbook-repo` with counts and exit code only. Use `ideas --report` for p50/p90 lag
  minutes from message snowflake time to filing time.
- **No leaks:** output, logs and state hold counts, lengths, times and message ids only — never a credential,
  user/server/channel name, owner id, DM id or message words, bar `read`'s text, which goes to the asking
  session alone. A 429 prints its wait and never retries; a 401
  stops the run and fails `check` until `bot set` runs again.

## Setting it up

1. In the Discord Developer Portal, create an application, generate a bot credential, turn Public Bot off, and
   add the bot to a server that holds only you.
2. In your own terminal: `discord-rig bot set` and paste the credential (echo is off). Or store it once as
   `DISCORD_BOT_TOKEN=` in the vault file (`regatta/secrets/discord-rig.env` in the config dir) and let a session
   run `discord-rig bot set --from-vault`: the rig reads the file itself and prints nothing of it.
3. `discord-rig bot pair`, in a terminal or a session. For a team application, pass `--id` (hidden prompt, terminal only) or
   `--id team-owner` to confirm the team's `owner_user_id`.
4. Add a `discord` account to the `comms` book (`comms/book.json`), then run `discord-rig send --self "paired"`
   and `discord-rig check`.
5. To read channels: turn the Message Content toggle on, list each channel in the book (`discord-rig handle`),
   then `discord-rig chats`.

Install as a plugin: `claude plugin install discord-rig@regatta` (depends on `regatta` and `comms`).
