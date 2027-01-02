# drive-rig

Share a Google Drive file with named people, read who has it and take it back, through Drive's API alone: no browser, so a locked screen or a closed window stops nothing.

```bash
drive-rig find <name or synced path>
drive-rig access <file>
drive-rig share <file> --to <address>... [--role viewer|commenter] [--quiet] [--dry-run]
drive-rig unshare <file> --from <address>... [--dry-run]
drive-rig download <file> <path>
drive-rig check
drive-rig login [--client <file>]
```

`<file>` is an id, a Drive or Docs link, or the path of a file in Drive for Desktop's folder. A copy made elsewhere, another cloud provider's folder included, is refused: it still carries the original's id, and sharing it would share the original. So is a file whose size is not the one Drive gives: a cut copy, or a change not synced yet.

- **`find`** lists up to 20 files by how a word in the name starts (Drive does not search inside a word), the exact name first, then the newest, each with its id and folder; a shortcut is marked, with the id it points at where this session may see that file, and no other verb takes one. A synced path gives its one id.
- **`access`** lists every person, group, domain and link, and marks what comes from the folder or drive above.
- **`share`** makes each person a viewer, or a commenter with `--role`. Google mails them unless `--quiet`. `--dry-run` shows the file, the people and the role, and writes nothing. A person who already has more, themselves or through a link or their whole domain, stops the whole share by name; nobody is lowered. Somebody listed by another address than the one given is found out only by the change: a bigger role is given back at once, and the share reported as failed. Each change is settled before the next person's, and Ctrl-C or a TERM waits for the one in hand, says what was done and tries nobody after it (after Ctrl-C the command then ends by that signal, so a shell's loop stops too); a KILL cannot be waited for, so read `access` after one. Where Drive's answer was lost too, the line names whoever changed meanwhile and leaves that to you. Afterwards the list is read back, and anyone missing is a failure, and it says when Google could not send its mail. Where Drive lists the person by another address, it says which.
- **`unshare`** takes back what stands on the file itself. Access from a folder or drive above is named and left, and so is the owner's. It says when a group, a domain or a link opens the file too. An address the list does not hold is a failure, since Drive may list the person by another one. It works on a file in the trash, which people can still open there.
- **`download`** writes the bytes, checked against Drive's size and checksum, or a Google Doc's text, to a new file. It never writes over one. A download that is killed leaves a `.drive-rig.<random>` folder beside the target, which git ignores; delete it. A folder that could not be deleted is named.
- **`check`** says whose login it is, until when as far as Google tells, or the one command that mends it.

Exit codes: `0` done, `1` `check` failed, `2` refused and nothing changed, `3` done in part or not proved (read `access` before another try), `4` no working login. After Ctrl-C a command ends by that signal (130 in a shell), even when what it had in hand was done: read its lines.

## What it refuses

- A link, a whole domain, a group, a folder, or a role above commenter. The owner gives those by hand. Drive tells a group's address from a person's only once it is on the file: such a share is taken back at once and reported as failed, and Google's mail may have gone out by then. Where Drive's answer was lost and it lists the group by another address, the share is reported as not proved, and `access` shows the group.
- `share`, `unshare` and `login` from an unattended caller. Reading and `--dry-run` work unattended.
- A file in a confidential scope's folder, outside that scope or on a host that is no berth of it. The refusal does not name the file, and `find` gives only a count of what it leaves out. Inside the scope, an open project's file is read and not shared, and the scope's file is downloaded into the scope's own folder alone.
- A file in a `_secrets` or `_contacts` folder, for everyone.

A file's scope is read from its folders in its shared drive, case ignored: a confidential repo's folder, or `transcripts/<repo>`. Any other folder under `transcripts` is refused in a drive that `lighthouse/shares` names as the projects' own, and with no such key in any of them. An open repo's name is no proof there: a confidential repo's worktree or nested checkout may be named the same. With two or more confidential scopes registered, no name is, and every folder there is refused. A file in a shared drive is refused where this login cannot read the drive or a folder above the file. On a host with an overlay and no scope registry every command stops. A drive's own name is not judged, only the folders in it. A file outside every shared drive, such as a recording in My Drive, has no scope this tool can know: the session that shares it answers for that. drive-rig keeps no log.

## The login

It is lighthouse's `drive-limits`' login, one for each macOS user: an OAuth client of your own, kept in the login Keychain, and with none gcloud's (`gcloud auth login --enable-gdrive-access`). The client is the better one. Google ends gcloud's sign-in on the Workspace's session length for Google Cloud, 1 to 24 hours where an admin sets one, and that setting covers [apps that require Google Cloud scopes](https://knowledge.workspace.google.com/admin/security/set-session-length-for-google-cloud-services). A client that asks for Drive alone has none of those. Its login ends when it is revoked, goes unused for six months, or an admin restricts Drive for it ([Google's list](https://developers.google.com/identity/protocols/oauth2#expiration)). Read 2026-12-28.

### Sign in once

No command makes a Desktop client, so this part is by hand, in a Google Cloud project of your organization:

1. Turn on the [Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com): pick the project, **Enable**.
2. Open [Google Auth platform, Branding](https://console.cloud.google.com/auth/branding). If it says it is not configured: **Get started**, an app name and your address, **Next**, Audience **Internal**, **Next**, your address, **Next**, agree, **Continue**, **Create**. Internal matters: an External app in testing is signed out after 7 days.
3. Open [Clients](https://console.cloud.google.com/auth/clients): **Create client**, Application type **Desktop app**, a name, **Create**, then download its JSON.
4. Run this in a terminal on the Mac that will share, with this module's folder (`drive-rig check` prints the line with it filled in: a terminal does not know the bare name) and the downloaded file's path, and allow Drive in the browser tab it opens:

```bash
<this folder>/bin/drive-rig login --client <the downloaded file>
```

It ends with `check`: `OK    login: <you>, by its own client`. While gcloud's login serves instead, `check` says `owed`. The client is kept with the login, so the file can be deleted, and a later `drive-rig login` needs no file.

`drive-limits` uses the same login from then on, so sign in as a Manager of the data share's drive.

## Tests

`bash modules/drive-rig/tests/check.sh` runs the real command against a stand-in Drive on 127.0.0.1. `bash modules/drive-rig/tests/live.sh <file> <address>` proves the round trip on Google's Drive from an attended session: it shares a scratch file of yours, takes it back, and compares who has it before and after. As of 2026-12-28 that has not been run: everything above is tested against the stand-in alone.
