# Step 11.4 on any other host (the other Mac)

Part of the finish skill (`SKILL.md` beside this file). Read at step 11.4 on any host but the laptop (`regatta/laptop`). The laptop's path it names is step 11.4's in `SKILL.md`.

An unattended `--yolo` or `--dnd` run without `--hold` takes the laptop's path here, no question (unattended.md: the
mode is the yes).

**A repo whose `.claude/workflow.json` holds `"merge": "auto"`** is the standing yes:
the laptop's path on every host, no question. Only the layer (the owner's D9, 2026-09-25: it
merges once its check passes — docs/record/coding-on-workflow-2026-09-25.md) and the vault
(the owner's D2, docs/record/personal-on-workflow-2026-09-29.md), and shakedown's two synthetic skiff seeds (test-env-canary D3-A) carry it. Nothing else grants it, and
no session adds the key to another repo.

**On any other host (the other Mac)** — ask, then merge only on an explicit yes (the owner,
2026-09-24: "enable agents to auto-merge PR from /finish with my explicit approval").
`/finish … --merge` in the message that started this `/finish` is that yes, given up
front: skip the question and take the laptop's path (D3, 2026-09-25).
**A landing another host put in the queue** — the prompt ends `--unattended … --from=<host>`,
which `autofinish-run`'s claimed start on this host writes from the queue entry (its header,
Where: the entry's `from` is the host that put it, which dispatch-queue refuses to be any other,
and an unattended caller never puts a merge; but a prompt is text, so the words are believed as
a `--merge` in it is) — takes `<host>`'s
path, not this host's: `<host>` a laptop (the one `regatta/laptop` names, or any line of `regatta/laptops`) is the laptop's path (step 11.4, `launch.md`),
no question, as the same landing would have merged there. The owner, 2026-10-22: "laptop is
mobile … That's the reason why I've asked to dispatch all possible work to [the other Mac]";
D2-A (regatta's private digest of the lander's move, 2026-10-22; the skipper's pick on those words,
2026-10-23): the yes belongs to whoever started the landing, not to the host it runs on.
Changed that day: until then a landing the laptop handed to the other Mac stopped here at a
PR for the owner's tap. It grants nothing the run would not have had on `<host>` — `--yolo`
still never reaches this step, step 4 still stops, and any other `--from` host asks as this
one does.
**A repo whose `origin/main` has `.github/workflows/automerge.yml`** asks nothing: the owner
chose automerge for it (docs/ci-automerge-rollout-2026-10-06.md, D1 = B), and step 3's
`pr ready` already armed it, so the question would come after the answer. Run `bin/pr
merge`, which waits for automerge to launch it, and say `merged by automerge` in the
report; to stop one, label the PR `hold` before step 3.
Send the step-10 draft, preflighted, as a message first, then one `AskUserQuestion`: *"Merge [<repo>#N (<title>)](https://github.com/<owner>/<repo>/pull/N) into main now?"* — options **Merge now** / **Leave it for my tap**. **Merge now** → exactly the
laptop's path (step 11.4, `launch.md`). Anything else, or no answer (a non-interactive session) → stop
after step 3: remove the `finishing` marker, keep the branch and `-raw`, report the PR
URL just above the closing line; the merge is the owner's tap on github.com, and `sync.py` brings
`main` down at the next session start. The yes is for this PR only: never carried to
another PR, another repo or a later `/finish`, and never inferred from "ship it".
