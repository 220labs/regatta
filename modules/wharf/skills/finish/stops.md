# A ⚠ stop's ending

Part of the finish skill (`SKILL.md` beside this file). Read when a gate stops this run (a `⚠` block, attended or not): which closing line ends it and what its **Do this now** block holds. The reply is drafted and preflighted as step 10 says, sent before step 10 too.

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
- **The owner:** a check red that neither `check --main-red` cleared nor `main_red.py compare` put on a card, G11, a held launch, an unstandable item, a spent cap or a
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
external-finish command; its ⚠ evidence remains in the report.
