# Notes on /finish

Part of the finish skill (`SKILL.md` beside this file). For whoever edits the skill or types the command, and the reasons behind a few of its rules; a run needs none of it.

**Why `effort: medium`** (the owner, 2026-09-22): `/finish` was 11% of all spend in its first two
weeks, and nearly all of it is mechanical and checks itself — step 9 proves the rewrite
changed nothing. The one judgement-heavy part, the diff review in step 1, runs in two agents
at the effort the review gate picks (`high` or `xhigh`) instead. On Opus 5.5, Sonnet 5.5 and Fable 5.1 on the subscription the effort switch
keeps the prompt cache; on other models it costs one uncached request
(code.claude.com/docs/en/prompt-caching). Never add `model:` here: a model switch always
rebuilds the cache, and cache reads are most of what a long session costs.

**Queue it behind a running turn** (code.claude.com/docs/en/interactive-mode, 2026-09-25):
`/finish` + Enter while the agent works holds it until the *turn* ends, then runs it. That is
"finish when done" from the keyboard. Turn, not task: a stop to ask a question runs it then, and
step 4's gate sees `TODO.md`, not a question left in chat — queue it once none is pending (Up
takes it back). Never Ctrl+Enter it: that sends now and backgrounds the running work.

**An agent may run it — on the owner's word, never its own** (the owner's D8, 2026-10-05,
docs/subagent-cache-2026-10-04.md: "why are we limiting finish to just myself if we're replicating
the agentic version anyways"; it was `disable-model-invocation` until then). The gates make a
launch safe, not who typed the command: step 4 stops on any open item, step 9 proves the
rewrite, and step 11.4 merges on every host only past the landing ladder (a held launch stops at a ready PR for
the owner's tap; never-block S2). So a main session calls it when
the owner's message said finish, land or launch, or when a chain the owner started ends green (the keel skill, `modules/keel/skills/keel/`, "After
Save, go on"). Not when the work merely looks done, not on "ship it" (rule: git-workflow — "ship
it" is not merge), and never from a subagent, whose prompt is the parent's, not the owner's. The
sibling repos this `/finish` launches by its own step ("A sibling repo", step 11) are part of it;
starting a `/finish` in another repo is not. Unattended runs stay autofinish E12's. Prose, not a
mechanism: a PreToolUse hook on `Skill(finish)` is the next step if this is ever misread.

**The review gate's log** (step 1's merge). Jev answers
the same pairs and decides those it is confident on, from a version in review-gate's `TAKES`;
any other version is shadow, and the log keeps both answers. The same log
line records the branch's non-doc diff size, its confirmed (`WRONG`) findings by severity
and the models that built it, read from its transcripts — zero tokens, nothing to do here;
`usage-report numbers` turns it into WRONG per 100 lines (model-routing section 7, S-E).

**Why step 11 leaves the worktree with `ExitWorktree`.** Exiting moves the session's transcript back to the repo's own project directory; a
session closed while still inside a worktree leaves its transcript under
`~/.claude/projects/<repo>--claude-worktrees-<name>/`, where the VS Code sidebar never
looks and `claude -r` shows it only under `Ctrl+A` (the owner, 2026-09-21; five
sessions had gone missing that way).

**Why a tool is named by its path.** (SKILL.md, "Where the tools are".) They are the paths the allow and deny rules name (an unattended launch's, autofinish-run's), so an unattended run is never denied its own step and a yolo run's `pr merge` stays denied. Since B14b (2026-10-23) no overlay keeps a copy.

**Why every message's PR is a link.** The Stop gate's refusals of a bare PR number were 22 of the 26 first-Stop refusals of finish runs in the week to 2026-12-08 (docs/record/finish-stop-pass-2026-12-03.md).

**Why `/finish <branch>` takes one word only.** Anything longer is free text, as before: 2 of 166 real `/finish` calls carried a sentence.

**Where the chain rule lives.** The keel skill, `modules/keel/skills/keel/`, "After Save, go on".

**Why a fixed closing line.** The owner runs many sessions in parallel and loses track of which ones have really been finished; a clear, always-identical marker is what tells a truly closed session from one that still carries a thought worth reading.

**Why step 9 scans the curated messages.** The owner, 2026-10-20: "any repo that has a public twin applies these rules at private commit creation before PR merge … publishing should still check" (helloworld S7).

**What step 11.1's recount does.** `keel merge-driver --recount` recounts the complete sets of the docs the branch changes against main, including identical component blobs Git skipped (an earlier plain merge of main can leave one stale, which a recount narrowed to `ORIG_HEAD` never sees); it writes no step statuses or review stamps.

**What step 11.4's `carried.py <primary checkout> --pull` does.** Fetch, then discard the owner's answers typed on the primary that the branch carried line for line, and untracked files origin holds byte for byte — they would block the pull — and nothing else, only when nothing else blocks it, then `merge --ff-only`; a script, so it runs from a worktree where `git -C <primary>` is refused.

**What `ExitWorktree remove` deletes.** By its own schema, the worktree directory *and its branch* (not verified against a merged branch in practice); if the branch survives, `sync.py` prunes it at the next session start.

**Why step 11.4 never deletes the branch.** `git branch -D claude/*` and `git worktree remove` are denied by the hook (D1, 2026-09-25): GitHub deletes the remote head on merge and `sync.py`'s `prune_gone` removes the local copy at the next session start, once no worktree holds it — hence `ExitWorktree` with `remove`.

**Why step 8 never resets to `origin/main`.** ec782b3 deleted five docs and a lessons section #276 had merged 82 seconds earlier (2026-10-11).

**What step 10's preflight is.** It runs the same checks as `--stop-hook`, with the draft as its last message and the real turn's earlier messages and tool calls retained.

**Step 4's relative paths.** The owner's rule, given twice (2026-09-24, 2026-09-25).

**`--here`.** The launcher takes a typed `/finish` as `--by typed` (costs S7, 2026-10-24).

**`/finish <branch>`.** D3, `docs/record/shipping-and-pickup-2026-09-25.md`.

**Why a project override is a hand-off.** (A personal skill wins the name, so this hand-off is how a project keeps a specialised version.)

**The session contract's keys, in full.** `check:` the read-only command this wrap-up must see pass — safe at any hour, triggers
nothing live. None named: say so in the report; the project has no automated check yet,
which is itself worth an open item. `live:` what live system runs *deployed* state and the command that shows drift — or
`none` (git is the only state).

**Why the spine is short** (finish-spine-5k, 2026-12-11). Claude Code attaches again only the first 5,000 tokens of
an invoked skill after a compaction (code.claude.com/docs/en/context-window, "what survives compaction"), so a
`SKILL.md` over that continued on a truncated spine; and a load stays in context for the rest of the session. So
`SKILL.md` stays at most 16,384 bytes (`wc -c`; test_finish.py's bound, under 5,000 tokens): every step in order
with its gates and commands in short, each step's
whole text in `check-road.md`, `wrap-up.md`, `curate.md`, `report.md` and `launch.md`, each branch in its own file.

**The three phases, as first written.** Three phases. Phase 1 stops early on a ⚠ gate if open items remain. If it doesn't stop —
i.e. no open items — Phase 3 launches the branch automatically; there is no separate approval
pause. The open-items gate in Phase 1 **is** the approval: getting past it, for a session
working solo on this checkout, means the launch happens without a further check-in. The
launch goes through GitHub (step 11): the pull request is readied and merged on every host, unless
the landing ladder held it (`--hold`), which leaves it for the owner's tap (never-block S2). A sibling repo this session committed in launches the same way, in the same turn.
