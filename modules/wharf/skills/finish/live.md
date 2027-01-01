# A `live:` system

Part of the finish skill (`SKILL.md` beside this file). Read at step 1 when the session contract names a `live:` system; its step 11.4 part applies after the pull.

## Step 1

If the contract names a `live:` system:
- Everything this branch meant to ship is deployed and the drift command shows it in
  sync. `NOT DEPLOYED` for something the branch meant to ship → deploy it; unclear why,
  or destructive (deletes, unlocks, notifies people) → ask. A live-only leftover from a
  file this branch renamed → remove it.
- The live system's error log shows nothing new from what this branch deployed.
- Anything this session set to a deliberately wrong value for a test is restored.
- Surfaces that can't be deployed (UI-only config) that the branch touched: list each
  manual step still owed to the owner, each as `next: owner — TODO.md [<id>]` (`/todo add`, a `**the owner:**` or
  `**Physical:**` item; report.md), or `hand <id>` where a command does it.

## Step 11.4

A repo whose `live:` runs from `main` (household's launchd job) needs its restart
after the pull — name it in the report, run it only if the contract says to.
