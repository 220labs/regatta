---
name: new-project
description: "Provision a new project — or adopt an existing folder — onto the shared workflow: git, the AGENTS.md + CLAUDE.md shim with a session contract, TODO.md, .gitignore, the checkpoint opt-in, its GitHub twin, then on both Macs a clone, workspace trust and a Remote Control host, and auto-memory in the vault. Verification command first."
disable-model-invocation: true
argument-hint: <path> [--adopt]
---

Provision a project: $ARGUMENTS

Template: regatta's `modules/wharf/templates/code/` (since B5; `regatta has wharf` prints the module's path). Every project gets the same thin start; what
makes it *this* project is written by hand afterwards, starting with its `check` command —
the thing that lets a session prove its work (DESIGN F8).

**Where the tools are.** A bare tool name in a command below (`github-repo`, `repos`,
`knowledge-commit`, `autofinish`) is a path: the module's file, which `regatta which <name>`
prints (`regatta` is the core's `bin/regatta`: `<home>/modules/regatta/bin/regatta`, where
`<home>` is the first line of the regatta config dir's `home` file; on PATH in a plugin install).

## 0. Where this runs, and on what

Run from a session opened in the target folder or in `~/projects` — or from any session the
target is an additional working directory of; what matters is the path, not the window. If
this session is isolated in another repo's worktree, Claude Code will refuse the git commands
below — stop and say so rather than working around it.

**Resolve the argument to an absolute path and print it before anything else**, then look for
the marker:

```bash
P=$(cd "<path>" 2>/dev/null && pwd -P) && echo "$P" && ls "$P/.claude/no-workflow" 2>/dev/null
```

A `.claude/no-workflow` there means the repo must never join the workflow: **stop**, quote its
first line, and name the project that was probably meant instead. `.` resolves to whichever
session happens to be open, which is how the knowledge layer was adopted by accident on
2026-09-17 when the target was another project (DESIGN.md D17). The layer joins the
workflow by decision (D9, 2026-09-25) in its own commit — never through this skill; so did
the vault (2026-09-29, docs/record/personal-on-workflow-2026-09-29.md), with its records in place.
No repo carries the marker now; the rule stays for one that wants it. The checkpoint hook
denies the write too, but this skill should never get that far.

## 1. Look before writing

- New path: create it.
- Existing folder (`--adopt`, or the path exists): list what is there. **Never overwrite.**
  An existing `CLAUDE.md` with no `AGENTS.md` → propose moving its tool-neutral content into
  `AGENTS.md` and leaving the shim, and show the split before doing it. An existing
  `.gitignore` → append the template's missing lines only. An existing `TODO.md` → keep.
- Already a git repo: note its default branch; the opt-in's `"main"` must match it.

## 2. Ask what only the owner knows — one question

With `AskUserQuestion`: the one-line purpose, and the `check` command if one exists (tests,
build, lint, a script). "None yet" is allowed; it becomes the first TODO item, `- [check] …`.

## 3. Lay down the files

Copy from the template, replacing `{{PROJECT}}`, `{{ONE_PARAGRAPH}}`, `{{COMMAND}}` with
what the owner said; anything unknown stays as a visible `{{…}}` for the first real session.
`AGENTS.md`, `CLAUDE.md`, `TODO.md`, `.gitattributes` (`TODO.md merge=union`, which `/todo` needs), `.gitignore`, `.claude/settings.json`, and the whole
`.github/` — CI and automerge (regatta's `docs/record/ci-automerge-rollout-2026-10-06.md`). The
`{{COMMAND}}` in `.github/workflows/check.yml` is the same `check:`; left unfilled, the job
fails on purpose, so once step 4's protection requires it nothing automerges unproved. `.github/ci/line` holds the
same command split on ` && `, one command per line, exactly as `AGENTS.md` writes it (wharf-runs' `check` reads
it to take the PR's CI for those commands; without it a landing's check runs the local line and waits on a busy
host): fill its `{{CI_COMMAND}}` line alike, and drop a command CI does not run. A check that reads a macOS tool changes
`runs-on`, and then `main-protection.json`'s context, to what `gh pr checks` reports.

Then add this line as the last item of `AGENTS.md`'s session contract, below `open-items:`
(an adopted repo keeps the rest of its contract as it is):

```markdown
- autofinish: all — a branch launches by itself through `/finish`, every gate run, by the start
  rules in `bin/autofinish`'s header (wharf-runs; A records, B small, E any text diff, L a
  deployed branch at once, D a design doc that stood); never a binary. A branch touching this
  repo's `in_place` or `autofinish_exclude` lands by the same roads, its review at the top tier
  (`review-gate`). `autofinish --dry-run <repo>` says what would start
  today. Why: regatta's `docs/record/autofinish-everything-2026-10-11.md`.
```

It matches the keys step 4 writes. **Every new repo starts at `"all"`**, with `docs/` and
`TODO.md` as its records (the owner, 2026-10-11: "autofinish everything"; since 2026-10-14 for new
repos; and since 2026-10-31 a repo without a check too — "we should have autofinish:all by default,
I'm not really doing much between build and finish steps"). Without a check — step 2's "None yet",
`{{COMMAND}}` still in the contract — the line above is unchanged, and nothing lands unproved
anyway: the template's `check.yml` runs `{{COMMAND}}` and fails on purpose, step 4 makes `main`
require that `check`, and `pr merge` waits for main's required checks on the PR's head before it
merges, an admin token included (wharf's `libexec/pr`, `required_contexts`), as automerge does. So
until its TODO.md's `[check]` item fills the check, every launch stops at a ready PR whose `check` is red; say so in the
step 6 report. Until `main` requires `check` (a repo the machine account made: the owner sets it on
the laptop), a merge has no check to wait for — which is why that path removes `automerge.yml`
too. A repo narrows it with `"records"` or `"small"`, or adds `autofinish_exclude` for files
whose every change gets the top-tier review (autofinish-everything-2026-10-11, D1-A; since the
owner's word of 2026-12-05 no road holds them for a typed `/finish`). The exclude starts with
`.claude/workflow.json` itself, so a branch that widens the next one's rules meets that review. The line points at
the rules instead of restating them: a copy in every repo's `AGENTS.md` goes stale with the
next rule (rule L launched the day this default did). A shared repo starts at `"all"` too: the safety
is its CI, not a slower launch (the owner's D2-B there, on the first shared repo).

## 4. Git, opt-in and first commit — in ONE command, opt-in last

A repo other people work in (a collaborator who does not run this workflow) keeps the opt-in
out of it: the same keys go into its registry entry (`repos.json`) as `"workflow": {…}` instead
of the `printf` below — through `knowledge-commit layer`, reviewed
(an entry carrying `workflow` is never the unreviewed add-only case) — and `hooks/sync.py`
writes them into each clone, untracked, at the first session start after it launches
(the first shared repo, 2026-10-05). The rest of this step stays, minus the opt-in.

First ask `regatta commit-identity <path>` (`regatta` as above): on most hosts it prints nothing. What it
prints goes before `git commit` below, on its one line, since this host's git address names a confidential
scope; where it exits 1 (a torn scope registry), stop; `not installed` is a core from before it: nothing.

The checkpoint hook denies writes on `main` from the moment `.claude/workflow.json` exists,
so the file is created inside the same Bash call that commits:

`autofinish` is `all` in every repo, a check or none (step 3):

```bash
cd <path> && { [ -d .git ] || git init -q -b main; } \
  && printf '{\n  "checkpoint": true,\n  "main": "main",\n  "autofinish": "all",\n  "records": ["docs/", "TODO.md"],\n  "autofinish_exclude": [".claude/workflow.json"]\n}\n' > .claude/workflow.json \
  && git add -A && git commit -q -m "Project: provisioned from wharf's templates/code" \
  && git log --oneline -1
```

(Adopting a repo whose default branch isn't `main`: put its name in `"main"`.)

Then give it its GitHub twin — every new repo gets one (the owner, 2026-09-26):

```bash
github-repo <path>
```

It creates the private repo as the machine account (`repos.json`'s `machine_account`; rebase merge only, head deleted on merge),
pushes `main`, installs the pre-push guard, invites the owner (the registry's own repo's owner) as admin, starts the transfer to them, and
registers the repo at `<owner>/<name>` in the registry's `repos.json` through a pull request. **The owner accepts the transfer on GitHub
within one day: put that in the report**; until then no host clones it by that name. Once it is accepted, run `github-repo <path>`
again: it points this checkout's origin at the owner's name (GitHub redirects the old one for reads, not for a new pull request), and
starts a transfer that lapsed again. With `--as-owner` (on the laptop), or where the host holds no machine login, the owner's own login creates it and the machine account is invited with push; an unattended run may not. An adopted repo whose
origin is already the owner's gets only that invitation and the registration.
An employer's project passes `--owner <org>` (2026-10-18), on the laptop: the repo is made
in that org, laptop-only, the machine account uninvited, and its registration is reviewed.

Then bring **each host the new entry names or inherits** up to the registry — every project gets the same settings on each
(the owner, 2026-10-07): each other Mac accepts the invitation (none is owed for a repo the machine account made), each Mac clones the repo, trusts it in
every Claude Code login, and runs a Remote Control host for it (`<name> · <host>` on each;
`"rc": false` in its `repos.json` entry opts out). This Mac first, then each other one of the entry's `hosts`
(none in an open scope: its scope's berths, or the fleet, take it) that the ssh alias `wharf-runs/ssh` names; a Linux node
takes the clone through its own clone plan (wharf-runs' `yard-node`) and runs no Remote Control host:

```bash
repos --clone
ssh <alias> 'git -C <its layer checkout> pull -q --ff-only && <its repos> --clone'
```

The first line runs once `github-repo` has said `registered` and, for a repo the machine account made, the owner has accepted its transfer (a registration that grows a scope's list prints
knowledge-commit's review step instead: run it, then this); the other Mac's pull brings that line
over. Read each output for the new repo: `cloned` (the other Mac), `trust … trusted`, and
`missing <name> · … → writing and loading` then `running`. A clone that says "Repository not
found" means the transfer to the owner, or else the invitation, was not accepted — `bin/repos --github` on the
laptop says which side is missing.

`github-repo` also sets the GitHub settings automerge needs, once `main` with the workflows is
pushed: the `hold` label (automerge's only brake — `gh pr edit --add-label hold` fails on a repo
without it), `main` protected with `.github/main-protection.json`'s required `check`, and
`.github/repo-settings.json` (`allow_auto_merge`), in that order — the label created (201),
protection and settings read back, and `allow_auto_merge` only once protection holds. Its
`ci settings set: …` line goes in the report, and a `⚠` line names what GitHub refused or what
it would not apply (a `main-protection.json` context no job in `check.yml` has, say).
Every repo's `main` is protected, with or without CI (2026-11-17): where `main-protection.json`'s
required `check` cannot apply, `github-repo` gives `main` the baseline instead (a pull request
required, no force-push, no deletion), and never overwrites protection that exists; a `⚠` line
says what GitHub refused (an org's private repo on GitHub Free answers 403), and `repos --github`
reports any repo whose `main` is still unprotected.
The machine account sets them while it holds the repo, by its own plan, which may refuse a private repo's protection.
Where it creates the repo, `git rm` `.github/workflows/automerge.yml` before step 4's commit anyway: an automerge with
no required check merges a ready PR at once, unchecked (gh's `isImmediatelyMergeable`). Once the owner has accepted the
transfer, in this order on the laptop: `gh api -X PUT repos/<owner>/<name>/branches/main/protection --input
.github/main-protection.json`, whose answer names the required `check`; the file back by a pull request; then
`repos --github --apply`, for the `hold` label and `allow_auto_merge`. The baseline protection alone requires no check.

The first pull request's `gh pr checks` must show a `check` context; if it reports another
name, put that name in `main-protection.json`, launch it, and run
`repos --github --apply` on the laptop. The same command sets an
adopted repo (one that already had an origin) once `.github/` is on its `main` through a pull
request; `repos --github` alone says what differs.

The hook denies this command outright in a repo carrying `.claude/no-workflow`. If that
happens, step 0 was skipped — don't work around it; stop and read the marker.

## 5. Memory into the vault

```bash
<the overlay>/bootstrap.sh adopt-memory <path>
```

Moves (or creates) the project's auto-memory directory into
the vault's `memory/<name>/` (by path where another open repo has that name) and links it back, so Aurora's dream sees it.

## 6. Report

What was created or kept, the `check` command (or that there is none — its TODO.md's `[check]` item), the two
Remote Control hosts (or the line that left one missing), and the next step: the first working session in this project creates its own worktree when it first
writes (the hook says how). If the project has a `.env`, that session links it into the
worktree.
