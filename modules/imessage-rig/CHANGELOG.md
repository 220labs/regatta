# Changelog — imessage-rig

## Unreleased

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
