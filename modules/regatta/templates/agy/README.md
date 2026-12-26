# The Antigravity kit

Linked notes per project (`/remember`, `/recall`), a trial that shows whether the Antigravity app obeys rules and hooks, and
the Spacesheep command line with its Antigravity connection. A release may also bring a reader for your own Messages, off until
you turn it on. macOS 13 or newer, Git, Python 3.9; Node 20 for Spacesheep; Apple's command line tools for the reader.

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
The row `Messages: this release has no reader` stays `owed` whatever you do: the reader comes with a later release.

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
  want that gone too. The names of the chats you listed stay as well, in your home folder under `.config/regatta-agy/imessage-rig`: delete that
  folder if you want them gone. `Regatta Messages` stays on macOS's own Full Disk Access list until you take it out there.

What a session recalls goes to Google, and what you publish goes to Spacesheep. Any program you run can read the notes folder, so keep
nothing there that Google may not see.

## Reading your Messages

Only for a release whose `Messages` row says `the reader is off`. The reader shows chats you listed, in a window on this Mac.
Antigravity gets none of it: if you want it to see a message, you select those words and paste them yourself, and what you paste
goes to Google. The names of the chats you list are kept in a plain file in your home folder, as the notes are: any program you run
can read that file, and change it: what protects a chat is the question before each read, so look at the name in it.

1. `agy-kit messages on` builds a small app, `Regatta Messages`, with Apple's own compiler. If the row asks for the command line tools,
   run `xcode-select --install` first.
2. Give that app Full Disk Access: run the `open -R` line the row prints, then drag the app into System Settings > Privacy &
   Security > Full Disk Access. **That app alone.** Never add Antigravity, a terminal or Python there: each would let any program it starts read everything.
   Look under Screen Recording and Accessibility on the same page too: a program that has either can see the reader's window, or press its button.
   While the reader is on, Antigravity, a terminal and Python have neither.
3. `~/.local/share/regatta-agy/bin/imessage-rig check`. A window asks first, then says what it can read. The line
   `macOS judges this by Regatta Messages alone` must say `ok`.
   If the check fails for want of access right after you gave it, quit the window and run it once more.

Then, each time with a question in a window before anything is opened (`imessage-rig` is the same launcher as in step 3):

```sh
imessage-rig chats --unlisted --limit 10     # names you could list
imessage-rig allow '#3'                      # put one on your list; `disallow` takes it off
imessage-rig read --chat 'Climbing' --last 5 # up to 50; `self` is your chat with yourself, listed from the start
```

If a question appears that you did not ask for, press Cancel: any program on the Mac can start the app, and none is told the answer.
The terminal says the same whatever you press.

- Most releases build the app again, since it holds code that the whole kit shares. macOS then wants the access given again: take the old entry out first.
- To stop: take `Regatta Messages` out of Full Disk Access, and `imessage-rig check` must then fail. `agy-kit messages off` removes the app. Your list of
  chats stays.
