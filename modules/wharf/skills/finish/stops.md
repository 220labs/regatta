# A ⚠ stop's ending

Part of the finish skill (`SKILL.md` beside this file). Read when a gate stops this run (a `⚠` block, attended or not): which closing line ends it and what its **Do this now** block holds. The reply is drafted and preflighted as step 10 says, sent before step 10 too.

**Before an unattended stop asks the owner anything, commit its question in a light Course doc.** Decide routine,
reversible details yourself and record the choice; only `Reversible: no` needs a new owner D-item. Let
`keel stop add` create `docs/handoff/<date>-<topic>-ask.md`; never mark the branch's dispatch brief
(`docs/handoff/<date>-<topic>.md`): the next build's preparation removes that brief, and refuses a marked one.
A cap park keeps its own question in its brief, unmarked (build-review's park verb writes it, never a finish). One plain-language question per item, listed options,
`➤ Recommended:`, an empty `➤ Answer:`, and its source design doc and step. Never quote a confidential scope name
or an unsanitised gate diagnostic into a doc or card. For each decision:

```bash
keel stop add --repo . --source docs/design.md#S1 --question 'Which consequence should we accept?' --option 'A=the first consequence' --option 'B=the second consequence' --recommend A --why 'The irreversible tradeoff needs the owner'
```

Use `--doc <existing ask doc>` to add to this stop's `-ask.md`. The helper lints and commits the item with an `Ask:` trailer, so helm's
ask poll puts its Course and GitHub links on a board card. Where there is no design
doc, name `TODO.md` as the source and fold the answer into its settled record there. An existing cap park is already
an owner decision; never create a second permission to spend past the cap.

Run `keel stop line <doc>` after the commit. Copy its handover line unchanged into the ⚠ block and at the end of
the owner's WAITING line (after the concrete next move and the doc's D-item). A missing Course part is a failure:
keep the doc and report the helper's `stop doc: no course — <why>` beside the available links; never silently hand
over GitHub alone or claim the owner can answer on a page that did not deploy. The launcher keeps the same line
in its stop comment and ended-run detail. These temporary docs must be folded and removed before landing
(`open-steps.md`, "Stop docs"); an owner answer still passes the existing provenance gate, never the session's own pick.

A ⚠ stop's closing line: choose its line by who owns the next move (stuck-ships S7):

- **The lander:** a machine-class stop (G1r's fix round, a login or API/limit relaunch, a conflicting
  ready PR's re-finish, or a G4 wait whose open items are all standable). Read
  `autofinish-run lander armed` on this host before ending. Only exit 0 permits
  `⏳ <OWNER>, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: <road and round, in one line>`.
  This is the `lander` kind: this session ends and releases its lock; the tick owns the next move.
  A missing tool, a failed read, a gate without a tick, a tick without the lander's roads, a repo
  whose roads are dead (its `automerge.yml` does not read `lander-hold`), an empty road, or any
  other non-zero exit takes the owner's
  🛑 line and **Do this now** block below. Never arm anything to select a closing line.
- **A skipper:** an item actually relayed to a standing skipper ends on the line `ask relay` prints,
  `⏳ RELAYED TO <skipper> — <what was relayed>`. The relay must have succeeded; naming a skipper
  alone does not hand it over.
- **The owner, one move** (never-block S2, docs/never-block-redesign-2026-11-24.md R1): a G4 item only the
  owner answers (keel's stand never takes it), this run's own stop doc's included. Record the wait first, as a Bash
  call of its own that starts with the tool's absolute main-checkout path (the spelling a run's allow rule names):
  `<the tool> lander wait --worktree <this worktree> --on item --what <doc>#D<n>`; where that path is not known, one
  call that sets both variables (shell state does not carry between calls): `AUTOFINISH_RUN=<the tool>;
  FINISH_WORKTREE=<this worktree>; "$AUTOFINISH_RUN" lander wait --worktree "$FINISH_WORKTREE" --on item --what <doc>#D<n>` (the doc's path in the
  repo, committed; with several open, the first: a restart that stops on the next records that one, its own
  restart). Only its `lander wait: recorded …` line (exit 0) permits ending `🛑 <OWNER>, THIS SESSION IS WAITING FOR
  YOU — <the one move: answer D<n> on its page, with the doc's handover line>`, with no **Do this now** block and no
  lander line: helm's tick restarts the landing once when the item reads answered (`--road unblocked`; a restart
  that stops again on the same item is `stuck`, a card). Any other exit — the lander not armed here, a held launch,
  this wait's restart spent, a store that does not write — is the next class. Main's red is never such a wait: it
  is check.md's `main-red` card (a ⏳ line), else the next class.
- **The owner:** a check red that neither `check --main-red` cleared nor `main_red.py compare` put on a card (a CI red
  only once check.md's one `pr rerun-red` came back red, its line quoted; a check with no verdict only after check.md's
  hour of waiting), an unanswered item whose wait was not recorded, G11, a held launch, a spent cap or a
  refused road ends `🛑 <OWNER>, THIS SESSION IS WAITING FOR YOU — <the owner's next move>` with
  the **Do this now** block. An unknown class stays the owner's too.

For a machine-class stop, use this read and formatter. Set `AUTOFINISH_RUN` to the resolved tool's
absolute path, `FINISH_ADDRESS` to the upper-case owner followed by `, ` (empty with no owner),
`FINISH_ROAD` to the next machine move and its count (for example `fix round 1 of 3`), and
`FINISH_OWNER_MOVE` to the concrete owner action if the machine road is unavailable, and
`FINISH_WORKTREE` to this worktree's absolute path (a repo whose `automerge.yml` cannot hold the
lander's road reads not armed, stuck-ships S3). Keep the
⚠ block and its evidence above the line; the fallback also needs the **Do this now** block.

```bash
# finish-machine-closing (read only)
if [ -n "$FINISH_ROAD" ] && "$AUTOFINISH_RUN" lander armed ${FINISH_WORKTREE:+--worktree} ${FINISH_WORKTREE:+"$FINISH_WORKTREE"} >&2; then
  printf "⏳ %sTHIS SESSION IS WAITING FOR SOMETHING — the lander's road: %s\n" "$FINISH_ADDRESS" "$FINISH_ROAD"
else
  printf '🛑 %sTHIS SESSION IS WAITING FOR YOU — %s\n' "$FINISH_ADDRESS" "$FINISH_OWNER_MOVE"
fi
```

**A ⚠ stop hands over its external finish** (the owner, 2026-10-11: "when blocking a finish, don't
forget to give me a line to run in a fresh window to do external finish"). Every ⚠ stop that
ends on the owner's `WAITING FOR YOU` line opens with a **Do this now** block holding one line (a review stop with
real findings left puts its fix round's dispatch above it: step 1, review-loop.md): the launcher on this
worktree, for the owner to run in a fresh Terminal window once the WAITING item is settled —
`<autofinish-run's absolute path> <this worktree's absolute path>`; on the other Mac
`ssh <its alias, wharf-runs/ssh> <its autofinish-run> <the worktree's path there>`.
It is the one verb that finishes from outside with this session still open: it picks the login,
opens its own window `finish · <topic>`, takes an idle owner's lock and refuses a busy one, where
`/finish <branch>` in a new session meets this session's lock (`pickup open` stops on a live
writer). It refuses the tip a run already stopped on, so after an `--unattended` stop the line
works once the answers arrive as a commit (`memo pull`); say so beside it. Each such line is an
interruption — `bin/interruptions` counts it as a hand-off of kind `window` — so give it only where
the stop really needs the owner. `bin/paste-paths --stop-hook` blocks a `/finish` reply once when a
`⚠ step` ends on the owner's line without it. A lander or successful skipper relay owes no manual
external-finish command; its ⚠ evidence remains in the report. Nor does a stop whose `lander wait` printed its
recorded line (the owner's one move, above): the hook reads that call and its result in the turn.
