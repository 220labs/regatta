# Stamp a record's review status

Part of the finish skill (`SKILL.md` beside this file). Read at step 5 when the branch adds or changes a D-list record (a doc with `➤` lines).

Then **stamp the review status** of each D-list record the branch adds or changes:
`keel status --stamp <doc>` per record with `➤` lines
(`docs/<topic>-<date>.md` or `docs/record/…`), and commit (`Docs: review stamp`) — the record keeps whether the owner looked at it
(`· review: unseen → stood` on its banner line; E14 of docs/autofinish-design-2026-10-02.md).
It prints "not a record" for any other doc, whose review banner it leaves alone; it does rewrite
the Keel `Status:` line of the doc and of every file of its set, so commit what it changed.
