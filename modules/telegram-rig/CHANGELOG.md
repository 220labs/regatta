# Changelog — telegram-rig

## Unreleased

- First release, the bot road (S1 of the telegram-rig design, 2026-11-26): `telegram-rig check|bot set|bot pair|send
  --self|ideas` over the Bot API, on the standard library alone. A bot the owner makes takes ideas typed to it into
  a Sparks inbox, one note per message with the message's time, a reaction as the receipt; only the paired owner's
  own text in the private chat is filed, and everything else is counted and left. Each run reads up to 100 updates Telegram holds,
  records what it filed and confirms in the same run, so no stored offset can pass over a quiet week's random update
  id or a new bot's, and a replayed update never files twice; one run at a time per host. `send --self` exits 0 only on the
  Message Telegram returns. The token is typed without echo on a terminal into a 0600 file that no verb prints;
  `bot set` and `bot pair` refuse an unattended caller. Its suite runs on a stub Bot API that refuses a method or a
  parameter the reference lacks.
