# meet-rig — Google Meet behind the recording-source interface

`meet-rig` holds what knows Google Meet for Regatta's meeting-recordings pass so `navigator` and
`sparks` stay platform-free. Other conferencing platforms (`teams-rig`, `zoom-rig`) implement the
same interface (`API = 1`) behind sextant's `lib/recsource.py`.

| Piece | What it does |
| --- | --- |
| `lib/meetlib.py` | `API = 1`, `PLATFORM = "meet"`, and the five recording-source calls (`listed`, `look`, `fetch`, `captions`, `notes`) |
| `bin/meet-rig check [--json]` | checks that `meetlib` loads at `API == 1`, that the `regatta` core resolves, and whether `drive-rig` is installed beside it; takes no token and reads no file |
| `tests/check.sh` | offline suite covering the interface, caption/notes readers, untrusted-data handling and `meet-rig check`; macOS and Linux |

## The interface (`API = 1`)

Loaded in process through the core (`sextant/lib/recsource.py`):

- `listed(token, since=None)` — Meet files shared with the login or in its own Meet folders (Drive transport in S17).
- `look(token, file_id, key=None)` — metadata row for one Meet file or shortcut target (Drive transport in S17).
- `fetch(token, file_id, into, key=None)` — checked download into `into` alone (Drive transport in S17).
- `captions(stream_text)` — turns a cut subtitle stream (SRT or WebVTT) into `[{"start", "end", "name", "words"}]`, keeping each block's own timestamps and preserving colons inside words.
- `notes(text)` — cuts Gemini's document text into its action items, `[{"text"}]`: each item's words with the bullet or checkbox mark removed, and no owner, date or time, which a model reads later. A document with no known next-steps heading is returned as one item so nothing is silently dropped.

Both readers treat their input strictly as untrusted data: no model, shell or subprocess runs, and
any planted instruction stays plain string data.

## Why there are no data verbs

`listed`, `look` and `fetch` are in-process calls for `navigator`, never CLI verbs: a recording row
carries an owner, a sharer and parts of a file's name, and an unplaced recording may belong to a
confidential scope. `bin/meet-rig` exposes `check` alone and refuses every other verb (exit 2).

Install as a plugin: `claude plugin install meet-rig@regatta` (requires `regatta`).
