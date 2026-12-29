# Step 11.4 — automerge, `merge: auto` and a landing another host put

Part of the finish skill (`SKILL.md` beside this file). Read at step 11.4 in a repo with automerge or `"merge": "auto"`,
or for a landing another host put in the queue. Step 11.4 merges on every host (never-block S2,
docs/never-block-redesign-2026-11-24.md R3; the owner's D2-B of 2026-10-25: "let's make all machines merge their PRs").
Until then the other Mac asked "Merge now?" and merged only on the owner's explicit yes (the owner, 2026-09-24); that
question is retired, and what still stops at a ready PR is the ladder's `--hold` (step 11.3) and `pr merge`'s own
refusals. Never inferred from "ship it" either way.

An unattended `--yolo` or `--dnd` run without `--hold` merges here as every run does (unattended.md: the mode is the
yes).

**A repo whose `.claude/workflow.json` holds `"merge": "auto"`** is the standing yes for a yolo launch where no mode
holds (autofinish-run's E12); mode ask still holds it. Only the layer (the owner's D9, 2026-09-25: it
merges once its check passes — docs/record/coding-on-workflow-2026-09-25.md) and the vault
(the owner's D2, docs/record/personal-on-workflow-2026-09-29.md), and shakedown's two synthetic skiff seeds (test-env-canary D3-A) carry it. Nothing else grants it, and
no session adds the key to another repo.

**A landing another host put in the queue** — the prompt ends `--unattended … --from=<host>`,
which `autofinish-run`'s claimed start on this host writes from the queue entry (its header, Where) —
merges here as on every host: the yes belongs to whoever started the landing (D2-A, 2026-10-23), and since
never-block S2 every host's start carries it. `--yolo` still never reaches this step held, and step 4 still
stops.

**A repo whose `origin/main` has `.github/workflows/automerge.yml`**: the owner
chose automerge for it (docs/record/ci-automerge-rollout-2026-10-06.md, D1 = B), and step 3's
`pr ready` already armed it. Run `bin/pr merge`, which waits for automerge to launch it,
and say `merged by automerge` in the report; to stop one, label the PR `hold` before step 3.
