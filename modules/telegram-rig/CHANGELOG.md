# Changelog — telegram-rig

## Unreleased

- Robot signature (owner, 2026-12-08): `send --to` appends a blank line and the robot's signature (`comms/signature`, by default `🤖 sent by an agent`, with any `@` before a handle dropped so Telegram never links `@acct-robot` as a mention of `@acct`) to a message to another chat (comms' `sign`, loaded through the core when it is there; with no comms the caller is non-household and the generic fallback line signs). Idempotent; `--to self` (Saved Messages), the bot road's `send --self`, a text ending in a marker from `comms/signoffs` stay unsigned (no per-message opt-out), and a household caller (`comms/signature-unsigned`, or when absent any registry scope holding `household`, which keeps its own sign-off) is never signed. Saved Messages named by its `#N` is signed: name it `self`. `lib/find_core.py` is the family's copy.

- The user road (S5 of the telegram-rig design, 2026-12-07): `setup [--check|--dry-run]`, `api set`, `login`, `chats`,
  `read` and `send --to` over Telegram's user API through Telethon 1.46.0, in a venv of the rig's own that `setup` builds
  from `requirements.txt` by sha256 (pyaes from its hashed sdist, unpacked, so nothing unhashed runs); the user verbs
  re-exec under it and the bot road never imports it. One adapter class makes the rig's five calls and no others (who
  am I, the dialog list, a history, a send, one message by id; Telethon's connect adds its handshake and update state),
  with no Markdown and no read receipt, one user verb at a time on a host; a FLOOD_WAIT is reported
  with its seconds and never retried. `send --to` exits 0 only when the message reads back with the same text. Chats
  are named by title or a local `#N`, and a phone-shaped name shows as `(number hidden)`. `api set` and `login` read on
  a terminal without echo; the user verbs and `login` refuse an unattended caller; the session is a 0600 file of this
  host's own, refused as a link or under a synced folder, and never overwritten. `check` reports both roads. The suite
  runs on a fake adapter and reads the real adapter's call list from its source; `tests/live.sh` is the opt-in proof.
- First release, the bot road (S1 of the telegram-rig design, 2026-11-26): `telegram-rig check|bot set|bot pair|send
  --self|ideas` over the Bot API, on the standard library alone. A bot the owner makes takes ideas typed to it into
  a Sparks inbox, one note per message with the message's time, a reaction as the receipt; only the paired owner's
  own text in the private chat is filed, and everything else is counted and left. Each run reads up to 100 updates Telegram holds,
  records what it filed and confirms in the same run, so no stored offset can pass over a quiet week's random update
  id or a new bot's, and a replayed update never files twice; one run at a time per host. `send --self` exits 0 only on the
  Message Telegram returns. The token is typed without echo on a terminal into a 0600 file that no verb prints;
  `bot set` and `bot pair` refuse an unattended caller. Its suite runs on a stub Bot API that refuses a method or a
  parameter the reference lacks.
