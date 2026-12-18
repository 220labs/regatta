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
   `<OPEN_ITEMS>` is `None.` or one bullet per recorded item, each with its own
   `checked: <how> → <result>` or `not checked: <why> — ask?`. `<CLOSING_LINE>` is verbatim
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
   - manual steps still owed by the owner, and open items carried forward — each with where it is
     recorded (`TODO.md [<id>]`, `issue [<key>]` or its `outbox` receipt, a doc section, or a seed
     branch) **and** `checked: <how> → <result>` or `not checked: <why> — ask?` — or "No open
     items". The owner routinely does these without saying so, or in another running session, on
     another branch, in another shape (four wrong items in one recap, 2026-10-02): check the
     outcome, not the route. The cheap probe is `owed '<path, KEY@file.json,
     branch or command>'`, which reads only what changed after this session first asked (an
     item carried in from `TODO.md` or an earlier session: add `--since <when it was recorded>`);
     an expensive check is a question to the owner, never an assumption. The Stop hook blocks the list without it.
   - **seeds** (the owner's D2 c, 2026-09-29): `pickup seeds --mine
     --open --no-fetch` (Bash timeout 600000: dispatch confirms each start, up to about 4 min a
     seed) starts each seed this session made in this repo that no session has started and
     dispatch has not already sent off — through dispatch, on the other Mac, where the repo takes it;
     else a pre-filled tab, and prints each; paste its lines under open items carried
     forward. A seed this session made in another repo (the conversation shows it): `--repo
     ~/projects/<repo>` instead, which prints its start line and opens nothing
   - commits from another session (`Claude-Session:` ≠ this one), if any
   - a fix branch (topic `bl-bug-<n>`) whose brief carried `Rider:` lines (the issue loop's S23): which riders it
     fixed, left or found duplicate, in words. The body's `Covers:`, `Duplicate:` and `Left:` lines are `pr ready`'s
     (from the commits, `-raw`'s and the seed brief); the desk closes each bug the merged body names `Covers:` or
     `Duplicate:` on the fix's proof (covers-lines-dropped)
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
