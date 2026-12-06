# discord-rig — your Discord, from a session

## Limits

- The bot sees its DM with you and the channels you list where it was added: not your own DMs, not a server
  whose admin did not add it. A server you do not run is only read.
- No user credential: Discord's terms forbid automating a standard user account. Every call is HTTPS to
  Discord's API v10 as a bot, with no gateway connection and no UI automation.
- An idea waits up to 15 minutes; a message is at most 2,000 characters (UTF-16 units) and is never split.
- Discord holds every idea and notice; a DM with a bot is not end-to-end encrypted.
- The credential opens the bot. Reset it in the Discord Developer Portal if it leaks.

## Verbs

| Piece | What it does |
| --- | --- |
| `bin/discord-rig check` | eight checks from `bot.json` custody to Discord vouching, flags, pairing, DM, `comms` book and intake; exits 0 only with no `owed` and no `FAIL` |
| `bin/discord-rig bot set` | reads the bot credential on an attended terminal without echo, verifies it is a bot via `GET /users/@me`, and stores `bot.json` mode 0600 |
| `bin/discord-rig bot pair` | opens the DM with the application's owner (`--id` for a team app or explicit owner id; `--replace` to re-pair) on an attended terminal |
| `bin/discord-rig send --self TEXT` | asks `comms` (`API == 1`) with `self` and today's send count, sends once with `nonce` and `enforce_nonce`, exits 0 only on exact Message proof (3 if unproved); `--dry-run` |
| `tests/check.sh` | loopback stand-in suite covering error codes, custody, book rules, caps and output leak checks; macOS and Linux |

Exit codes follow the comms family contract: `0` done or ready, `1` `check` not ready, `2` refused, `3` not proved.
Intake (`ideas`) and scheduled runs come in later steps; listed-channel reads (`chats`, `read`) and `send --to` follow after.

## The book and custody

`discord-rig` loads `comms` in process at `API == 1` and keeps no config file of its own. Without `comms` or a
visible `discord` account in the book, only `check`, `bot set` and `bot pair` run; `check` reports the missing
account as `owed`.

- **Credential:** `$REGATTA_CONFIG/discord-rig/bot.json` (default `.config/regatta` in the home folder),
  regular file, mode `0600`, never a link. Holds the bot credential, bot id, paired owner id, DM channel id and
  pairing time.
- **State:** `$REGATTA_STATE/discord-rig/sends.jsonl` (default `.local/state/regatta` in the home folder),
  mode `0600`, recording time, caller kind, whether attended, verdict, text length and exit code for each send
  attempt, written before the call (a log that will not write sends nothing). Feeds the daily send cap, which
  counts unattended rows that went or may have gone, as comms does, and `check`'s DM proof line.
- **No leaks:** output, logs and state hold counts, lengths, times and message ids only — never a credential,
  user/server/channel name, owner id, DM id or message words. A 429 prints its wait and never retries; a 401
  stops the run and fails `check` until `bot set` runs again.

## Setting it up

1. In the Discord Developer Portal, create an application, generate a bot credential, turn Public Bot off, and
   add the bot to a server that holds only you.
2. In your own terminal: `discord-rig bot set` and paste the credential (echo is off).
3. In your own terminal: `discord-rig bot pair`. For a team application, pass `--id` (hidden prompt) or
   `--id team-owner` to confirm the team's `owner_user_id`.
4. Add a `discord` account to the `comms` book (`comms/book.json`), then run `discord-rig send --self "paired"`
   and `discord-rig check`.

Install as a plugin: `claude plugin install discord-rig@regatta` (depends on `regatta` and `comms`).
