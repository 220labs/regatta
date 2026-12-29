---
name: sounding
description: Sound an idea before anything is built — a change to one project, to how every project runs, or an idea outside any repo (a venture, a pitch, a tool to build or adopt) — through one architect-family agent picked by scope (`architect`, `sr-architect`, `sounder`). Sounded unless the request starts `firm:`; the doc carries a Landscape of what exists and a one-line Verdict, passes the lint and `reviewer-high`, and reaches the owner by one of three paths — full (the hand-over line), `--light` (a chat questionnaire) or `--yolo` (the reversible picks taken unattended); `--principal` adds the council (blind arms from other vendors, a cross-examination, a fresh synthesis, two fact-checks, a Receipt). Use for "sound this out", "is this worth building", "propose …", a kept idea note or a ready proposal, and whenever the owner types /sounding (from a phone, `—light` and `—yolo` are the same flags).
argument-hint: "[firm:] <idea, brief or note path> [--light] [--yolo] [--principal]"
---

Sound it: $ARGUMENTS

If this project has its own `/sounding` (`.claude/skills/sounding`), run that instead and stop here.

A sounding measures the depth before the ship commits: it writes **one doc** that tests the idea
against what already exists, and builds nothing but what tests it (a prototype, a probe, a
measuring script, kept in the doc's folder). The doc is the record whichever path answers it.
The method is the agent's (the architects' shared body: the stance, the Landscape, the options on
fixed axes); this skill picks the agent, writes its brief, checks the doc and hands it over.

**Tools.** `keel` (keel module) and `sparks` (this module) are on the Bash PATH while their plugins
are enabled. Where this skill is linked in by hand, resolve this skill's base directory first
(`cd <base directory> && pwd -P`, since the link's own path leads elsewhere) and run
`../../bin/sparks` and `../../../keel/bin/keel` by absolute path, without leaving the session's
own directory. `keel`, `ask` (the helm module, for the unattended relay), `reviewer-high` and the
three heads are what this skill cannot run without: one that is not installed stops the run before
the spawn, saying which; nothing is substituted for it.

## 1. The head, by scope

| The idea changes … | Agent |
| --- | --- |
| one project: its code, its docs, its workflow | `architect` |
| how every project runs: sessions, repos, machines, models, tools, the workflow itself — or the owner calls it fundamental | `sr-architect` |
| nothing in a repo yet: a venture, a film or content pitch, a marketing project, a tool the owner might build or adopt | `sounder` |

Between two, take the narrower and put the wider question in the brief, for the doc to name. A
project's own agent of the same name wins (its `.claude/agents/`).

## 2. The stance

- The request starts `firm:` → the brief starts `firm:`: the idea is taken as given (probes and
  three options still), and the doc's Verdict reads `firm`.
- Anything else is **sounded**: the brief carries no `firm:`, however sure the request sounds.
  The agent names the idea as a hypothesis, steelmans the other side and writes `Verdict:
  validated | disproved | evolved` under `Status:`.
- Firm by shape, never sounded, and passed on as such: a worker's spec, an answered `➤ Answer:`,
  a `Taken in chat` answer, a `since:` line, the owner's own pushback on a recommendation.

## 3. The peers' two lines

Read the peers file — `$REGATTA_PEERS`, else `regatta/peers.json` in the regatta config dir
(`$REGATTA_CONFIG`, else `.config/regatta` in the home folder); an absent file or key is `auto`.
The brief carries exactly these two lines, one per peer:

```
Peer sparks: <on | off | auto> — <run `<absolute path to sparks> related "<the brief's nouns>"` | off: one line in the Landscape, nothing read | absent: one line in the Landscape>
Peer personal: <on | off | auto> — <one question, `semaphore ask "<q>" --why "<task>"` | off: one line | absent: one line>
```

Found means `sparks` (above) or `semaphore` resolves to a file. An `on` peer that is absent
stops the run before the spawn, naming the peer: the owner declared it, so a missing one is a
broken install, not a thinner Landscape. A repo an employer or another person shares reaches
neither peer: there both lines read `off: a shared repo`. Elsewhere a `personal` question names only
public or open-source work.

## 4. The brief, and the spawn

The brief holds, in this order: the stance (`firm:` or nothing); the idea quoted verbatim, with
where it came from (the chat line, the note's path, the proposal's path and its `## Launch test`
quoted); the kind (`proposal` unless the request names research or design); the doc to write, as
an absolute path, and its folder beside it (`<stem>/`, for what the subject owes: a prototype, the
scripts behind each number, each probe's output — never "one file only"); the path flag (full, light or yolo) and what it asks of the D-items (each with its trade-offs table, a row per option
with when its outcome shows; `Pick: any` above `Reversible:` only when all five tests hold, recommended as `A + C` or `none`, never "all": the shape and rule in the head's body, wharf's `agents/architect.md`);
the peers' two lines; any constraint the request names.

- **The file.** An idea in a repo: `docs/<slug>-<date>.md` in that repo's worktree on this
  session's `claude/*` branch (make the worktree first if the repo's workflow asks for one). An
  idea outside any repo: the knowledge vault, on a branch of its own — atlas's
  `knowledge-commit <vault> --open <slug>` prints where — outside its `ideas/` and `ventures/`
  folders, which are written in place on `main`, where an answer cannot be told from an agent's.
- **Under `--light`** the brief adds: at most four D-items, two to four options each (two or three
  options on a `Pick: any` item, since "None of these" takes the fourth chip — four-option sets go to
  the full path — with a recommended set `A + C` or `none` and no option label holding `, ` or
  matching "None of these"), no conditional pick, and a `Reversible: no` item's options each naming
  its cost (money, a dependency, a deletion) — what the questionnaire can carry.
- **A proposal the strategy pass made ready** (Sextant's queue or *launch now*): the doc's D1 is
  `Build: full · light chain · yolo · no`, `Reversible: no`; a `disproved` Verdict parks the
  proposal instead.

Spawn the head with the brief, in the foreground: the next step reads its doc.

## 5. The checks, before the owner sees it

1. `keel lint --strict <doc>`. Fix what is mechanical yourself (a link, a heading word, a cap);
   a missing Landscape, under three linked candidates, or no `Verdict:` line goes back to the
   agent — the same one within about five minutes, else a fresh one with the doc and the
   finding. The lint does not check those three yet: read the doc for them yourself.
2. `reviewer-high`, model opus, on the doc. Apply its fixes yourself; a finding that changes a
   premise goes to a fresh head with the doc and the finding. Ask it, too, for one verdict on the
   light path: `light-ok`, `redesign` (back to the head, then these checks again) or `promote`
   (the full path).
3. Commit the doc and its folder on its branch (in the vault, atlas's `knowledge-commit … --in`, naming both paths); so too every
   answer a path below writes into it. A `disproved` doc is still handed over: it is the record of why.

## 6. The three paths

Where keel would mirror the doc, the parent deploys any `<stem>/prototype/` folder to spacesheep (`spacesheep deploy <dir> --no-manifest`, `--space <id>` on a redeploy, `--team <the scope's team>` in a confidential scope; or the spacesheep plugin's `sheep` skill) and hands over its link, never a claude.ai Artifact; a vault or guarded repo's prototype stays local, its path named in the doc.

- **full** (the default): `keel line <doc>` and relay the line it prints; the owner answers on
  the doc's page or on GitHub, and `keel pull` takes the answers back as commits.
- **`--light`**, attended only: `keel light <doc> --check`. Nothing open (it says so): the full
  path. Passing, with `light-ok` from step 5:
  `keel light <doc> --plan --review light-ok` (a `Pick: any` item of two or three options sends
  `multiSelect: true` with a "None of these" chip), make each `AskUserQuestion` call exactly as
  printed, then `keel light <doc> --write --why "<the owner: --light | session: check passed>"
  --review light-ok` (reads ticks from the session's transcript alone — never raw CLI answers — and
  writes `A + C` or `none` only when every ticked label matches whole and None stands alone), then
  `keel line <doc>` all the same (the record reaches the phone; it owes
  no form). The check runs unasked after every attended sounding, flag or not — say in chat when
  it went light; `--yolo` skips it. Refused: `keel light <doc> --check --record` writes why. A
  `promote` verdict, a decision a co-maintainer shares (they read it on GitHub), or `--write`
  exiting 3 (an answer missing): `--record` writes only its own refusals, so put the line
  `Gate: memo — light refused: <why>` where it would (the doc's Gate line, else under the
  `Written by` paragraph). Either way the full path follows.
- **`--yolo`**, only when the owner typed it, and over `--light` when both are: `keel yolo <doc>
  --dry-run`, then `keel yolo <doc>`. It goes all the way (skipper modes, D1): every open item's
  bare pick — or, on a `Pick: any` item, its recommended set (`A + C` or `none`) — is taken,
  `Reversible: no` and unmarked items included. It stops (exit 3), writes
  nothing, and the whole list goes the full path only at an item with no pick (or a marked item with
  no recommended set), a conditional pick or a reopened one.

**Unattended** (a dispatched run, `CLAUDE_UNATTENDED`, `REGATTA_UNATTENDED` or `AUTOFINISH_CALLER_UNATTENDED` set): never the questionnaire — the check, plan and write refuse it (C4). The full path's hand-over is the run's relay (`ask relay <doc> <Dn>`), and the
run ends on the line it prints (none where it says the item stood as recommended: the run goes on).

## 6b. `--principal`: the council, the synthesis, the Receipt

Only when the owner typed `--principal` (or the request starts `principal:`): a sounding where an answer that
holds is worth a council's cost (docs/principal-tier-2026-10-26.md, "The council"). `--light` is refused with
it (say so in chat and go the full path); `--yolo` stays the owner's to type. Every step above holds; these
replace step 1's head and step 4's one spawn, and add to step 5.

- **The head.** One project's idea or one that changes how every project runs: `principal-architect`, the
  brief naming its scope (the project's, or the system's as `sr-architect` reads it). A venture (nothing in a
  repo yet): `sounder`, spawned with `effort: "xhigh"`, the brief asking for a header whose `Written by`
  line names `sounder` with `principal` in its parenthesis (`(Fable 5.1, xhigh, principal)`) — that word is
  what `keel lint --strict` reads; `principal-architect`'s own name is enough for the other two.
- **The council's tool.** `principal` (this module's `bin/`, resolved as `sparks` is above; wharf's
  `council` is its peer). Its record goes in the doc's folder, `<stem>/council/`. A council that would refuse
  every arm (a confidential scope's home, D2-B; broken fences; no arm installed; off macOS until the isolation
  design's S6) stops the sounding at step 2's preflight, before any head is spawned: nothing is spent until the
  owner picks a way forward (the owner, 2026-11-16: a blind draft spent twice on a council that refused). Never
  retry a refused arm by another road; a broken arm's way out is `council fences` (the owner's), or row C.
- **The hard stop** (council-hardstop, 2026-12-05). The owner: "I'm tired of half-working councils." / "you should
  never continue one if either component or step fails." / "you can finish any step that's not dependent on the
  failure, and keep all the assets. Then ask me. Usually the goal is to fix all the failures and resume, with as
  little duplicated or wasted work as possible." So any arm that did not answer ok, a paper or critique the secret
  scan held back (named by file and line, never the value), or fewer critiques than arms answered stops the
  sounding where it is: `principal run` and `principal examine` exit 4, printing each failure and its fix. Then
  finish only the steps that do not depend on the failure (the head's blind draft does not: let it end, then
  `<principal> keep --doc <doc> --draft <scratch>/draft.md`, which puts it in the record, since a scratch folder does
  not outlive the session), keep every asset (the record, the papers and critiques that answered, the draft), commit
  `<stem>/council/` and nothing new to the doc, and ask the owner: relay the printed lines and the fix commands.
  Once fixed, resume with the least rework: `<principal> run --redo <arm> --check --doc <doc>` judges the redo
  first (nothing spent), then `<principal> run --redo <arm> --doc <doc>` redoes only that arm's design into the same
  council run (the other papers and labels kept), and `<principal> examine --doc <doc> --draft <draft> --arms <arm>`
  re-runs only that examiner on the same draft (the other critiques kept; `<stem>/council/draft.md` where the
  scratch draft is gone, unless draft.md holds the not-copied note, when the draft is written again); a guarded home takes the owner's `--approved` again. Then go on from the step that
  stopped. A stopped run (a signal) ends every arm it started, keeps the council's run and says so; resume it the
  same way. Resume before the machine restarts: the answered papers live in council's run dir under the scratch
  root, which a restart empties, and then only `principal run --again`, every arm, is left (issue
  [council-run-snapshot]). An arm the gate table turns off is no failure: the Receipt names it as a limitation. Unattended, end the run on a `WAITING FOR YOU` line quoting the printed lines, the record committed.
- **The home.** The repo the doc is in, at its committed HEAD (council copies a commit, never the working
  tree: commit the brief first). A venture's is the vault's worktree; a guarded home needs the owner's quote
  per vendor (`--approved google=<quote>`, typed by the owner in this request), never an unattended caller's:
  without it those arms refuse, and the Receipt says so.

1. **The brief**, as step 4 writes it, saved to `<stem>/brief.md` and committed: the council's arms get it as
   it is — each designs in full, on the head's mandate, what the subject owes included (the owner, 2026-10-30:
   "the other 2 models should design as well, not just consult. then they try to agree") — and the head gets it
   with the doc's path. The head's copy also says: write the blind draft to `<scratch>/draft.md`, a path in
   this session's scratch folder (outside the repo), not the doc; no council paper reaches you yet. The brief
   itself holds no D-item, answer box, open checkbox or docs/handoff/ path: `<stem>/` is committed with the
   doc, and autofinish reads each as an open ask the owner never answers.
2. **The preflight, then the draft and the council, side by side.** First, before any spawn, Bash
   `<principal> run --check --doc <doc> --brief <stem>/brief.md --home <repo>` with the flags `run` will get
   (foreground; it copies nothing and calls no model). Exit 0: every arm would start, go on. Any other
   exit: **stop here** — spawn no head, start no `principal run`. Exit 2 is a usage error, the session's to fix
   (a record from an earlier try: a retry on the same doc passes `--again` to both `run --check` and `run`), then
   the preflight again. Any other exit: relay the lines it prints (each arm and why it would not start, and the
   ways forward it prints, picked by what refused — leaving an arm out is the owner's word, said as `--arms`
   naming the rest, never the session's), and spend nothing until the owner picks; after the pick, run
   the preflight again (a new home: from step 1; a new session, the way for the spawn gate's refusal: from step 1
   in that session). Unattended there is no one to relay to and no doc for `ask relay` yet: end the run on a
   `WAITING FOR YOU` line quoting the preflight's lines, nothing spent. Off macOS every arm refuses (no
   seatbelt), so a `--principal` sounding is dispatched with a `--needs` feature only the Macs'
   `wharf-runs/features` lines name, never left for the Linux node. On exit 0, Bash
   `<principal> run --doc <doc> --brief <stem>/brief.md --home <repo> [--files <named files>]
   [--research when the brief needs the web] [--approved …]` with `run_in_background: true`, then, in the same message after it, spawn the head on the draft (foreground):
   a Bash call that writes never runs beside another tool, so only the background start lets the two overlap.
   Where background work is off (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`, a dispatched run), the Agent call
   comes first and `principal run` after it, started detached in one call (`nohup <principal> run … > <scratch>/run.out 2>&1 &`), with `echo $! > <scratch>/run.pid` in the same call, then
   waited on by polling `kill -0 "$(cat <scratch>/run.pid)"` (each poll a call of its own under 30 minutes), and `<scratch>/run.out` read when it ends: a refusal (exit 2) is only there: council's longest arm
   is the Claude arm's 7,200 s (since 2026-12-06), past a foreground call's 1800000 (a Bash call past it is killed, its arms orphaned). Either way the head stays blind: `principal
   run` leaves the papers in the council's run dir, outside the doc's folder. Wait for the run to end before
   step 3. Exit 4 is the hard stop above: let the head's draft end, keep it, ask, and resume with `--redo`.
3. `<principal> examine --doc <doc> --draft <scratch>/draft.md [--research] [--approved …, as step 2]`, detached and polled as in step 2 where background work is off, else with
   `run_in_background: true`; wait for it to end before step 4: the draft and the papers reach `<stem>/council/` (`draft.md`, `papers/`), each D-item and answer
   box rewritten so none reads as an ask, then the agreement round — each arm that answered reads
   the draft and every design, blind, adopts what is better, and concedes, holds with evidence or compromises
   where they disagree. Each critique opens with a line saying which of its own labels is the draft and which
   `papers/<label>.md`. Exit 4 is the hard stop above: no step after it runs until the failures are fixed and
   resumed (`examine --arms` for an examiner, `run --redo` for a run arm, then examine again).
4. `<principal> receipt --doc <doc>`: the council's rows and completion line.
5. **The synthesis: a fresh head** — only when step 3's examine printed `answered:` above 0. On `answered: 0`
   (no arm answered the run) spawn none unless the owner asks for one: commit `<stem>/council/` (the blind draft
   and the incomplete Receipt are kept), relay that no arm answered with each arm's state and reason and the ways
   forward examine prints (an arm that failed or timed out: `principal run --redo <arm>` once the cause is fixed), and
   stop; on `answered: unknown` (the run dir does not read on this host) the same, relaying `principal run
   --again` as the way forward. Otherwise a fresh head (never the drafter, never continued), same agent and effort, briefed with
   the brief, `<stem>/council/draft.md`, `papers/` and `critiques/` (labels only: the key in
   `state.json` is not for it), and receipt 4's text verbatim. It writes up what the arms agreed, settles what
   they did not, and leaves as D-items only what the owner alone decides. It writes the doc whole, its probes in
   `<stem>/`; its `## Receipt` holds the council's rows as given (a refused or failed arm stays so), a row
   for the draft's pen and its own, a line per disagreement settled by source, probe or judgement (a
   judgement `flagged`), and its completion state as `Completion: **<state>** — <why>`: `incomplete`
   while an arm or examine did not answer.
6. **Two `reviewer-high` passes**, model opus, in one message, each on the doc alone (neither sees the
   other's report); merge their findings (one item per claim, the stronger severity) and apply them as
   section 5's check 2 says. Add a Receipt row per reviewer (requested Opus `high`; observed read from its transcript, else
   `unknown`), and one for this session, the parent.
7. `<principal> check --doc <doc>` (the Receipt against the council's record) and `keel lint --strict <doc>`
   (the principal rule: no Receipt, no completion state, or anything but `incomplete` beside an arm that did
   not answer is an error; under three arms and an unsettled or unflagged disagreement warn). `check` also
   refuses a file in `<stem>/` that autofinish would read as an open ask. Fix and re-run until both pass.
8. Commit the doc, `<stem>/` and `<stem>/council/` (draft, papers, critiques, `receipt.md`, `state.json`), then
   the path section 6 names: full, or `--yolo` when typed.

## 7. Go on

Once answered: apply the answers (a pick among the doc's options here; a changed premise to a
fresh head), then build by the doc's Action plan, one step per fresh session, through the
project's own finish: land the answered doc's branch first (`--ship` reads the doc on origin's main and
nothing runs it once the doc lands), then, in the same turn, `dispatch --ship <doc> --repo <repo>`
(wharf-runs) queues every open step at once, each waiting on its `after:` (`--dry-run` prints the plan);
where the doc cannot land this turn, hand the ship on with `/todo handoff`, never a promise. One step
alone still goes by `pickup seed` and `dispatch`. A `disproved` or `Build: no` doc ends here.
