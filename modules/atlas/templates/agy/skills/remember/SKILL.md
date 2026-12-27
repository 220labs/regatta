---
name: remember
description: Save one short fact about this project as a local note, share it with another of the user's registered projects, or stop sharing it. Use when the user says "remember this", "note that", "share this note with <project>" or "stop sharing it". Only on the user's word, never on your own.
---

A note is one Markdown file on this Mac, kept outside every repository. `@LINKED_NOTES@` is the only writer.
`remember` and `share` take one `--root '<folder>'` for **each** folder open in this workspace; the other commands take
none. A refusal is the answer: say it, and never work around it by leaving a folder out or editing the store.

**Save a note**

1. Write the fact in a sentence or two, with its source (a decision, a file and section, a date). Never a password, a
   private message or anything the user would not hand to Google: what a session recalls goes to the model.
2. Show it, saving nothing. `<note>` is a short name in a-z, 0-9 and `-`.

```sh
@LINKED_NOTES@ remember <note> --title='<title>' --source='<source>' --root '<folder>' <<'END_OF_NOTE_TEXT'
<the text>
END_OF_NOTE_TEXT
```

   The last line starts at the margin, or the shell never sees the end. Keep the single quotes: in double quotes the
   shell would run or replace part of the text. Write an apostrophe in a title, source or folder as `'\''`. If the text
   itself has a line `END_OF_NOTE_TEXT`, use another word in both places.

3. Show the user the whole output and ask whether to save it. Only on a yes, run the same command and text again with the
   `--save` and token it printed. Changed words need a new preview and a new yes.

**Share a note** with another project, from the project that owns it:

1. `@LINKED_NOTES@ projects` lists the project IDs. Two may have the same name: go by the folder.
2. `@LINKED_NOTES@ share <note> --to <id> --root '<folder>'` shows the text, the receiving project and the day the
   sharing stops. `--until YYYY-MM-DD` sets another day.
3. Show the user all of it. Only on a yes, run it again with the `--until` and `--approve` it printed.

An edited note stops being shared until the user has reviewed it: these same three steps.

**Stop sharing** at once, no preview: `@LINKED_NOTES@ unshare <from>/<note> --to <id>`.

A project that is not registered needs the user's own word and a short ID:
`@LINKED_NOTES@ register <id> '<folder>'`. A second clone of the same repository is a project of its own.
