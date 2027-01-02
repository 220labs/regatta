# Step 10 — the report

Part of the finish skill (`SKILL.md` beside this file). Read at step 10, every run: the whole text of step 10, which `SKILL.md` keeps in short beside the template and the preflight block it holds.

10. Draft the complete final reply in a UTF-8 file in the session scratchpad. Account for
   what is still owed before choosing its closing line: no owner action takes the completed
   line after a merge, an automatic merge still running takes the note line (step 11), a
   machine stop takes the proved lander's line, and a refused road takes the owner's line
   with its **Do this now** block. An unattended run owes the same report, checks and ending.
   Start from this template, replacing every `<…>` field and omitting empty optional lines;
   use it for stops and refusals too, with only the evidence reached so far:

   (The template: `SKILL.md`, step 10.)

   `<DO_THIS_NOW_BLOCK>` is empty unless the owner owes a command; then it is the heading
   and fenced command at the top, including the external-finish line for a ⚠ owner stop.
   `<OPEN_ITEMS>` is `None.` or one bullet per recorded item, each naming its `next:` (below) and its own
   `checked: <how> → <result>`; only a `next: owner` item may say `not checked: <why>`. `<CLOSING_LINE>` is verbatim
   from "The closing line", with the matching mark, and is last. The **Shipped** line is
   omitted when nothing launched; `<SHIP_EMOJI>` is three or four ship emoji, picked
   at random from 🚢 ⛵ 🛳️ ⛴️ 🛥️ 🚤 🛶 ⚓ — the owner's celebration of a launch; vary the pick, never the same three twice in a row. Fill the outcome and evidence from the report obligations
   below; the template is their frame, not a reason to leave any out.

   Every PR or issue number in it is a link with its summary (the rule at the top).

   **Use the gate's own owed-items list.** Write the draft with the Write tool, then run this
   preflight in the session itself (keep its environment: the unattended and skipper markers
   change what the reply owes), `<draft>` being the draft's absolute path:

   (The preflight block: `SKILL.md`, step 10.)

   It finds this session's transcript
   by its id and judges from the current directory, as the hook does (after a `/clear`, pass
   `--session-id` and `--transcript-path` of the session the hook will judge). Exit 3 prints
   the gate's owed corrections as Stop JSON: fix each named item in the draft or its source,
   then rerun until exit 0 with no output. A finding that quotes only text an earlier message
   of this turn sent cannot be fixed in the draft: fix the rest, then send it, and the hook's
   one block takes it. Any other exit (2) means the preflight could not check: rerun once,
   then send the draft and name the preflight's error above the closing line. Never use
   `stop_hook_active` to skip it. After step 11, update the draft with the actual launch
   result and run the preflight again from wherever the session now is (the primary checkout
   after `ExitWorktree`); send the passing draft unchanged, and write no other text after the
   last preflight: the draft is the turn's last message. A later edit needs another
   preflight. The real Stop hook still runs normally.

   Include in the report:
   - `git log --stat main..HEAD`
   - the `check:` result: all-pass, or exactly what failed and why; past main's red, step 1's `main-red.md` first
   - **evidence per claim**: every "works" / "verified" in this report names how it was
     seen — `trace`, `test`, `the owner confirmed`, or `inferred` (a call returned success, a
     state toggled, nothing in the log). `inferred` items go in their own **Unverified**
     list. A notification, a sound or a physical movement nobody observed is always
     `inferred`, whatever the system's state says.
   - a principal build (step 1's `principal:` line): read `<this skill's base directory>/principal.md` now, in full,
     and follow its step 10 part
   - learnings captured (file → one line each), and anything proposed via `/promote` / `/share`
   - manual steps still owed by the owner, and open items carried forward — or "No open items". First, a small
     defect in a file this branch changed is fixed here when a round can still take it, otherwise filed as review.md
     routes it (fix here first, then file; backlog-flow R1, R4),
     and work the session can do is done. Each item left names who moves it next, with the thing that moves it
     (backlog-flow R5-R6, the owner 2026-12-18: "You're leaving too many leftovers from your builds"):
     - `next: fleet — <a seeded or queued claude/* branch, or its queue id>`: a run that needs no one (one seed a session, the seeds line below)
     - `next: desk — issue [<key>]` (or its `outbox` receipt): a filed bug the fixer takes
     - `next: watch — <what already watches it>`: a queued `claude/*` run, `hand wait <id>`, `sheep wait`, the lander or
       automerge, the lookout, a nightly or scheduled check, a job's label
     - `next: owner — D<n> in <its doc's link> | hand <id> | TODO.md [<id>]`: a `Reversible: no` choice, money, the
       owner's terminal (`hand`), or, as a `TODO.md [<id>]` item, a step no terminal or doc carries (physical, GUI, a
       third party)

     Each also says `checked: <how> → <result>`; only a `next: owner` item may say `not checked: <why>` (a state only
     the owner sees). Never `— ask?`: an item the session can do is done, one it can check is checked (238 asks in 14
     days, 2026-12-18). The owner routinely does these without saying so, or in another running session, on
     another branch, in another shape (four wrong items in one recap, 2026-10-02): check the
     outcome, not the route. The cheap probe is `owed '<path, KEY@file.json,
     branch or command>'`, which reads only what changed after this session first asked (an
     item carried in from `TODO.md` or an earlier session: add `--since <when it was recorded>`). A `TODO.md [<id>]`
     or doc section names where an item is written, never what moves it, bar an owner's step no terminal or doc carries.
     A review edge left unfixed where filing is off (`todo-md route` says `todo`) is no carried item: it is named
     under its own **Not filed (filing off here):** list, as review.md says. The Stop hook blocks an item without its
     `next:` and check, and any `ask?` (`keel/owed-next` off: only the check).
   - **seeds** (the owner's D2 c, 2026-09-29): `pickup seeds --mine
     --open --no-fetch` (Bash timeout 600000: dispatch confirms each start, up to about 4 min a
     seed) starts each seed this session made in this repo that no session has started and
     dispatch has not already sent off — through dispatch, on the other Mac, where the repo takes it;
     else a pre-filled tab, and prints each; paste its lines under open items carried
     forward, each as `next: fleet — <its branch>`. Reversible work that earns its own run goes into one seed a
     session (backlog-flow R7), never an item asking the owner. A seed this session made in another repo (the conversation shows it): `--repo
     ~/projects/<repo>` instead, which prints its start line and opens nothing
   - commits from another session (`Claude-Session:` ≠ this one), if any
   - a fix branch (topic `bl-bug-<n>`) whose brief carried `Rider:` lines (the issue loop's S23): which riders it
     fixed, left or found duplicate, in words. The body's `Covers:`, `Duplicate:` and `Left:` lines are `pr ready`'s
     (from the commits, `-raw`'s and the seed brief; a key it cannot resolve stays in its key form, which the desk
     resolves through the lead's riders marker); the desk closes each bug the merged body names `Covers:` or
     `Duplicate:` on the fix's proof (covers-lines-dropped, claim-lines-edges)
   - a fix seeded by hand (its brief's `Issue: <ref> [<key>]`, or its Task line's `issue [<key>], <issue URL>`): which
     bug it fixes, in words. `pr ready` writes its one `Lead:` line, which the desk closes on the fix's proof
     (hand-seed-close); never write a `Lead:` line yourself: `pr ready` drops it
   - any branch but a `bl-bug-` one, a fix seeded by hand included (its own bug is the `Lead:` line's): each other open
     bug step 7 found it fixes (`curate.md`), one `Covers: issue [<key>]` line each, at
     column 0 as a paragraph of its own above the closing line, never inside a bullet: the desk reads the merged body
     and closes each on the fix's proof (issue loop S27). No bug fixed: no line
   - what this branch **carries**: run `pr carried`; when it prints a `Carries:` line,
     read `<this skill's base directory>/carried.md` now, in full, and follow it (here and after step 11.4's `pr merge`)
   - what **shipped**: one line per branch this `/finish` launches (and any other plain
     branch merged since the last `/finish` here) — the list the owner can stop tracking.
     Lead the label with a few random ship emoji, as the template's `<SHIP_EMOJI>` says
     (`⛴️ 🚤 ⛵ **Shipped:**`) — the owner's celebration, not decoration to skip

   Commits from another session are a reason to pause and ask before merging — this
   automatic step is for a session finishing its own solo work, not for folding in
   someone else's commits unreviewed. Everything else above is reporting, not a gate:
   proceed straight to step 11 in the same turn, and after the merge end with the
   closing line — the very last thing said.
