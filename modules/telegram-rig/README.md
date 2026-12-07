# telegram-rig — your Telegram, from a session

telegram-rig turns the ideas you type to a bot of your own into Sparks notes (sextant's ideas intake),
and lets a session message you back on Telegram. It is the second messenger rig, after whatsapp-rig, with
the same verbs, flags and exit codes. Today it has one road, the bot. Reading your own chats and sending as
you (`chats`, `read`, `send --to`) come later, through Telegram's user API.

| Piece | What it does |
| --- | --- |
| `bin/telegram-rig check` | the token's file and its mode, the bot's answer, no webhook, the pairing, and the ideas intake on its host; exits 0 when ready |
| `bin/telegram-rig bot set` | reads the bot's token on a terminal without echo, has Telegram vouch for it, and keeps it in a 0600 file |
| `bin/telegram-rig bot pair` | prints a `t.me` link; the account that taps Start with it becomes the bot's owner; `--wait S`, `--replace`, `--skip-backlog` |
| `bin/telegram-rig send --self TEXT` | a message from the bot to you; exits 0 only on Telegram's own copy of it, 3 if that never comes; `--dry-run` |
| `bin/telegram-rig ideas` | files your messages to the bot into a Sparks inbox, one note each, with a reaction as your receipt; `--dry-run` |
| `tests/check.sh` | the suite: a stub Bot API on the loopback address; macOS and Linux |

## How Telegram is reached, and its limits

- **A bot of the rig's own.** You make it at BotFather. Its token opens that bot's chats and nothing else:
  not your account, not your chats. A bot cannot list chats or read history, so the bot road has no `chats`
  or `read`; it sees only what is sent to it. A bot that already has a webhook (a bot another tool serves)
  cannot be polled: `check` fails on it, and `ideas` refuses.
- **Only you count.** Anyone can find a bot and message it. `bot pair` fixes the one account whose messages
  count. `ideas` files only text that account typed in its private chat with the bot. Everything else is
  counted and left: anyone else's message, a forward, an edit, a command, a group message and a message with
  no text (a voice note, a photo). No one else is ever answered.
- **24 hours.** Telegram keeps an update the bot has not fetched for 24 hours at most. So the intake runs
  on a schedule, and `check` fails on the intake's host when its last run is over 12 hours old.
- **One poller.** Two hosts polling one bot would split the ideas between them. `ideas.host` names the one
  host, spelt as its short name (case aside); `ideas` refuses anywhere else, and runs once at a time there.
- **Proved** means Telegram returned the sent Message, with the same text, in your chat. A message is
  never split: text over Telegram's 4,096 characters (counted as Telegram counts them) is refused.
- **Never printed:** the token, a message's text (by `ideas`; `send` prints only a count) and anyone's name.
  Telegram's own error words are quoted with the token cut out.
- **Not end-to-end encrypted.** A chat with a bot is a cloud chat: Telegram's servers hold its text.
- **The owner's hands.** `bot set` and `bot pair` are yours. Both refuse under an unattended marker
  (`REGATTA_UNATTENDED`, `CLAUDE_UNATTENDED`, `AUTOFINISH_CALLER_UNATTENDED`), so a run can never change the
  token or who the owner is, and `bot set` reads the token only on a terminal. `check`, `send --self` and
  `ideas` run anywhere.

## Setting it up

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

Each run reads the updates Telegram still holds, up to 100 a run (one page; a flood of strangers' messages
delays an idea by a run per 100), and keeps no offset between runs: after a week with no
updates Telegram numbers the next one at random, and a new bot numbers its own, so a kept offset could pass
over them unread. Each filed message is recorded, without its text, in `$REGATTA_STATE/telegram-rig/ideas.json`
(by default under `.local/state/regatta` in the home folder) before its receipt. Only then does the run
confirm the updates it read, and Telegram drops them. A run cut before that reads them again and skips each
message it recorded, even once Sparks has moved the note away, so nothing is filed twice. A state folder the
run cannot write refuses before any note, and a state file that does not read is refused: fix it, or remove
it once Telegram holds nothing it filed (it holds an update 24 hours). When another message's note already
holds a name (a new bot numbers its messages from 1 again), the new note takes `-2`, `-3`, and so on; a note
of that name holding exactly the message's text is taken as its own (a run cut between the note and its
record) and never written twice. A fresh `/start` with a pairing's code, and every update after it, stays
unconfirmed for ten minutes, so a `bot pair` polling meanwhile, on this host or another, still sees it.

## The roads not taken, for the record

- **lighthouse's beacon bot** receives by webhook, so its token cannot be polled. A house bot already
  served by another router is the same.
- **A connected business bot** sees only new private messages, has no history, and may reply only within
  24 hours.

Install as a plugin: `claude plugin install telegram-rig@regatta` (it needs the core, `regatta`). The plugin
puts `telegram-rig` on the Bash PATH.
