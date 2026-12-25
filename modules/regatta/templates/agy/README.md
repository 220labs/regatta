# The Antigravity kit

Linked notes per project (`/remember`, `/recall`), a trial that shows whether the Antigravity app obeys rules and hooks, and
the Spacesheep command line with its Antigravity connection. macOS 13 or newer, Git, Python 3.9; Node 20 for Spacesheep.

## Install

You need two things: the unpacked release folder, and the release key, one line that starts `agy-kit ssh-ed25519`. Get the
key from the person who told you about the kit, by a message or a call, never from the page the release came from. Save it
as `release-key` beside the folder. In a terminal, in the release folder, check it before anything of it runs:

```sh
ssh-keygen -Y verify -f ../release-key -I agy-kit -n agy-kit -s SHA256SUMS.sig < SHA256SUMS
shasum -a 256 -c SHA256SUMS
```

The first must say `Good "agy-kit" signature`, the second `OK` on every line. Then:

```sh
python3 -I -B modules/regatta/bin/agy-kit --signer ../release-key
```

Each row says `ok`, `made`, `owed` (yours to do: the row says how) or `FAIL`. Do what is owed and run
`~/.local/share/regatta-agy/bin/agy-kit` again; a second run changes nothing that is in place.
One row stays `owed` whatever you do: `Messages`. Its reader comes with a later release.

## After that

`agy-kit` below is `~/.local/share/regatta-agy/bin/agy-kit`.

- `agy-kit --check` says what is missing. It is offline and writes nothing.
- `agy-kit --from <folder>` installs a newer release. The kit checks it against the key it already has.
  When a row says a file of the installed release is not the one that was signed, the same release again puts it right.
- `agy-kit rollback` goes back to the release before.
- Signed out of Spacesheep, or its message says `npx -y spacesheep@latest install`? Run
  `~/.local/share/regatta-agy/bin/spacesheep login` instead: the other one connects every tool on the Mac.
- `agy-kit remove` takes the kit out, `/sheep` with it even where you edited that, as long as its
  `spacesheep-skill-version` line is still there. Your notes, your Spacesheep sign-in and
  the trial's records stay; sign out of Spacesheep yourself first (`~/.local/share/regatta-agy/bin/spacesheep logout`) if you
  want that gone too.

What a session recalls, and what you publish, goes to that service. Any program you run can read the notes folder, so keep
nothing there that Google may not see.
