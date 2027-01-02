# meet-rig — Google Meet behind the recording-source interface

`meet-rig` holds what knows Google Meet for Regatta's meeting-recordings pass so `navigator` and
`sparks` stay platform-free. Other conferencing platforms (`teams-rig`, `zoom-rig`) implement the
same interface (`API = 1`) behind sextant's `lib/recsource.py`.

| Piece | What it does |
| --- | --- |
| `lib/meetlib.py` | `API = 1`, `PLATFORM = "meet"`, and the five recording-source calls (`listed`, `look`, `fetch`, `captions`, `notes`) |
| `bin/meet-rig check [--json]` | checks that `meetlib` loads at `API == 1`, that the `regatta` core resolves, and whether `drive-rig` is installed beside it; takes no token and reads no file |
| `tests/check.sh` | offline suite covering the interface, caption/notes readers, untrusted-data handling, `meet-rig check` and the Drive calls on a stand-in Drive; macOS and Linux |

## The interface (`API = 1`)

Loaded in process through the core (`sextant/lib/recsource.py`):

- `listed(token, since=None)` — a row for each Meet file that came to the login at or after `since` (a time with its zone): shared with it, or its own, a shortcut followed to its file. Every page of both lists is read, and an answer that fails ends the call, so a part never stands for the whole. The two are read one after the other: ask again from some time before the newest row and skip by `id`, or a file that came between them is missed. The list's `refused` counts what was left out, by word.
- `look(token, file_id, key=None)` — one such row for one file or shortcut.
- `fetch(token, file_id, into, key=None)` — the file into the folder `into`, a full path, and nowhere else, as `<id>.mp4` or, a document's text, `<id>.txt`; checked against Drive's size and checksum, never over a file that stands. Returns the path. A fetch that is killed, or whose cleanup fails, leaves its part in a `.drive-rig.<random>` folder in `into`: the caller clears those before a fetch and when it is done with the folder. An `OSError` (a full disk) passes through, and its text may name the folder: show its `strerror` alone.
- `captions(stream_text)` — turns a cut subtitle stream (SRT or WebVTT) into `[{"start", "end", "name", "words"}]`, keeping each block's own timestamps and preserving colons inside words.
- `notes(text)` — cuts Gemini's document text into its action items, `[{"text"}]`: each item's words with the bullet or checkbox mark removed, and no owner, date or time, which a model reads later. A document with no known next-steps heading is returned as one item so nothing is silently dropped.

### Drive

A row is `platform`, `kind` (`recording`, `transcript`, `notes`, or `""` for a document whose name does not say), `id` and the resource `key` that opens it, `name`, `size`, `checksum`, `changed`, `length` in seconds, `owner` and `sharer` (addresses), `shared` (when it came to this login), `code` and `start` (UTC). What Drive or the name does not say is `""`, a number `None`. A start is given only where the zone reads as one offset (`CST`, `PST` and `BST` as America's and Britain's; `IST`, India's or Ireland's, gives none): a wrong one would place the recording in another meeting.

The three calls go through drive-rig's client and checked download, with no login of their own. `token` is the caller's access token, or a function that returns one; it is read once a call and kept nowhere. Nothing is logged. `key` is Drive's resource key for a file shared by link alone, sent in Google's header.

**What counts as Meet's.** Drive has no field and no search term for it. The scope `drive.meet.readonly` lists and opens only what Meet made or edited, so the caller's token must carry that Drive scope and no wider one: with all of Drive, any shared MP4 or document would pass. The rig refuses a folder and any other kind of file itself. Whether that scope shows a file another account owns is not proven on Google's Drive yet; everything here is tested against a stand-in.

A refusal's `why` is one closed word: `argument`, `login`, `scope`, `shared-drive`, `folder`, `not-meet`, `not-found`, `trashed`, `no-download`, `unfinished`, `mismatch`, `broke-off`, `exists`, `drive` or `drive-rig`. Its message names no file, person or key. A file in a shared drive is refused before that drive is asked for, since Google answers that under no Meet-files scope.

### The readers

Both readers treat their input strictly as untrusted data: no model, shell or subprocess runs, and
any planted instruction stays plain string data.

## Why there are no data verbs

`listed`, `look` and `fetch` are in-process calls for `navigator`, never CLI verbs: a recording row
carries an owner, a sharer and parts of a file's name, and an unplaced recording may belong to a
confidential scope. `bin/meet-rig` exposes `check` alone and refuses every other verb (exit 2).

Install as a plugin: `claude plugin install meet-rig@regatta` (requires `regatta` and `drive-rig`).
