# gmail-rig

Gmail sign-in, credential custody and mail reading over Google's API (`docs/comms-rigs-2026-11-28.md`, S5 and S14).
Depends on `regatta` (core) and `comms` (`commslib.API == 1`). Refuses every verb except `check` when `comms` is absent or at another API version.

## Commands

- `gmail-rig [--account ID] check [--json]` — checks `comms` API version, endpoint overrides, `comms/salt`, `client.json` (`0600`), `token.json` (`0600`), mailbox tag match, token refresh when expired, and berth placement across host and confidential scope anchors (prints only mismatch counts).
- `gmail-rig [--account ID] client set` — prompts at an interactive terminal with echo disabled for Google OAuth `client_id` and `client_secret` and writes `client.json` (`0600`) inside a `0700` folder.
- `gmail-rig [--account ID] login [--port N] [--wait S]` — binds `127.0.0.1` alone for one matching `state` callback using PKCE (`S256`), exchanges the code, verifies the mailbox via `users.getProfile` without storing on mismatch, and stores `token.json` (`0600`).
- `gmail-rig [--account ID] logout` — revokes the token at Google and deletes `token.json`.
- `gmail-rig [--account ID] chats [--limit N] [--json]` — lists readable threads newest first, with stable local `#N` references. The default limit is 20 (maximum 500).
- `gmail-rig [--account ID] chats --unlisted [--json]` — discovers the other threads by sanitized display name and domain. This does not grant permission to read them.
- `gmail-rig [--account ID] read --chat NAME|#N|self [--last N] [--since ISO] [--json]` — reads a thread, a contact's newest messages, or the owner's Sent messages. The default is the last 20 messages in chronological order. Dates without a timezone use UTC.

An account with `read: listed` authorizes messages individually: a message is readable only when sent by a proven visible contact or the owner's own Sent mail. In a mixed thread, `chats` orders, paginates and labels `#N` by those readable messages alone while `chats --unlisted` surfaces any non-listed messages by sanitized display name and domain, and `read` fetches and returns only the readable messages. `read: all` permits every message in every thread. Each invocation checks the current book; a saved reference grants no permission after a contact is removed, and `--chat NAME` matches the resolved contact's normalized mail handle. Listed discovery and contact reads narrow Gmail's thread list with a search over the handles (sent to Google only, never printed; each message is still authenticated), and `chats --unlisted` scans at most 500 threads, saying `more not scanned` past them. Discovery and contact/self reads stream pages lazily until the requested count or `--since` cutoff is satisfied (`--chat self` filters `SENT` at list time), fetching selected metadata with full ordered headers (no `metadataHeaders` filter; `Reply-To` is ignored), excluding unsent `DRAFT` messages, and fetching only the selected message bodies. Plain text is preferred, HTML is reduced to text, and attachments are never fetched.

Mail output carries an untrusted-data notice, including JSON. Every text row is quoted; addresses, phone numbers and control characters are scrubbed. Unknown sender labels and domains use comms' short-number and address sanitizers before truncation. MIME charset and attachment disposition follow the standard MIME parser; attachment parts are skipped even without filenames, and excessively nested MIME trees or externally stored text bodies explicitly refuse. The account's `refs.json` validates a strict v1 map of unique ordinals (`>= 1`) and provider thread/message ids under a separate `refs.lock`; unsent drafts, subjects and message bodies are never saved there. `--new` and the watch spool belong to S15.

## Custody and berths

- `<key>` and its folders are comms' own (`commslib.account_paths`, keyed from comms' `$REGATTA_STATE/comms/salt`, which comms alone writes), for open and confidential accounts alike; `token.json` carries the grant as `scope` and as the `scopes` list comms reads send permission from.
- Open/shared accounts keep `client.json` under `$REGATTA_CONFIG/gmail-rig/<key>/` and `token.json` under `$REGATTA_STATE/gmail-rig/<key>/`.
- Confidential scopes keep both under `<anchor>/.regatta/comms-state/gmail-rig/<key>/`, refusing a checkout that is another confidential scope's anchor too, refusing to write unless `<anchor>/.regatta/comms-state/` is untracked and git-ignored via `.git/info/exclude`, and enforcing scope `berths`.
- Test seams `GMAIL_RIG_OAUTH` and `GMAIL_RIG_API` accept loopback URLs (`127.0.0.1`, `localhost`, `::1`) or Google HTTPS endpoints (`accounts.google.com`, `oauth2.googleapis.com`, `gmail.googleapis.com`); any other host is refused before reading credentials.
- Credential requests refuse redirects, so an endpoint cannot forward a bearer header or OAuth credentials to another server.
- Login and check require both requested Gmail scopes. Refresh records any returned scope change and refuses an incomplete grant; omitted scope fields retain the requested or previous grant, following [OAuth2's token-response rules](https://www.rfc-editor.org/rfc/rfc6749#section-5.1).
- Login replacement, refresh and logout share `token.lock`. Logout checks the mailbox binding before revoking or deleting a token. Temporary credential files remain guarded and are removed if a write stage fails.
