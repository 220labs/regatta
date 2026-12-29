#!/usr/bin/env python3
"""SessionStart hook: bring `main` down from GitHub — in the repo the session opens and in
the two knowledge repos every session loads. The other half of "GitHub is the source of
truth between the two machines" (docs/record/repo-sync-2026-09-22.md, flow C); the checkpoint hook
sends work up, this brings `main` back. Before it existed the other Mac ran sessions against a
CLAUDE.md four commits stale, silently.

Per repo, in its PRIMARY checkout only (a session in a worktree still moves the primary's
main, never its own branch): fetch with prune; if HEAD is main and the tree is clean,
fast-forward to origin/main; say what moved. Never rebases, stashes or resets the tree — a main with
commits origin lacks is reported, not touched (the one reset is ff_unsettle_in_place's, of an index entry its own
settle staged). Beside carried.py's discard and git's own index refresh, the one
index write is ff_settle_in_place's staging of an in_place record that already holds origin's bytes, given back
when the merge does not go through. Also deletes local claude/* branches whose
upstream is gone (merged on GitHub, auto-deleted there) and no worktree holds — the one
deletion here, of a branch GitHub already removed. A repo whose forge (common.forge) is `none`
is passed over as one with no origin: nothing fetched, nothing said (github-optional S3).

At every start, unthrottled, a repo that keeps its opt-in in the layer's repos.json rather than in git (a
repo shared with people off this workflow: a shared repo) gets it written into its primary checkout
as an untracked, git-excluded .claude/workflow.json (overlay_workflow), after the layer's fast-forward.

Then lighthouse's `drive-limits ensure` runs detached (spawn_drive_limits): each confidential repo's
folder that exists in the data share on Drive is limited to the drive's Managers once the registry names
one this host has not verified (a missing one is made by its first publish, never here), and what it
could not do is said once at a later start, by registered repo names alone (an unverified folder is a count).
REGATTA_DRIVE_LIMITS works as REGATTA_SCOPE_FILES does (off, or inline).

Then every scope's VS Code workspace is written from the registry (spawn_scope_files): wharf's
`bin/scopes write --from <the session's primary>` in a detached child — every open scope, a
confidential one only from a session in it. What it refused is kept in that repo's git dir and said
once at its next start there. REGATTA_SCOPE_FILES=off (any value but empty or inline) skips it, =inline runs it in place.

Before pruning, the same pass tends the repo's `claude/*` worktrees that nobody is in — no
fresh lock, no running session owning, queued in or standing in them, no rebase or /finish
under way (docs/record/shipping-and-pickup-2026-09-25.md, the owner's D4 and D5):
  - one a dead session left DIRTY — it died mid-turn, so no Stop committed and no SessionEnd
    pushed, and nothing looked at it again (household `imessage-setup`: 3 files, 2.5 days) —
    gets one checkpoint through checkpoint.py's own path (secrets refused, the session's
    queued prompts quoted, its Claude-Session trailer), then one push, which opens its WIP PR
    if it had none. Only in a repo on the checkpoint workflow, and only when no dirty file
    changed within 2 h: a writer neither the lock nor the registry shows (a subagent writing
    through Bash, the owner by hand) is still at it. A push that fails or runs out of time leaves
    `sync-unpushed` in the worktree's state and is retried at the next start. A branch GitHub
    already merged and deleted is committed but never pushed: that would put it back, with a
    WIP PR of commits main has. What git's config hides (untracked files, a submodule's new commit)
    is never committed, and alone it only keeps the worktree. D5 refuses a checkpoint that would
    delete most of the tracked tree (more than half its files), or that git cannot preview: no
    commit, and once per start it says that the worktree lost its files, or why. A push rejected
    non-fast-forward on a branch whose PR GitHub closed or merged is said once with the PR and not
    retried. From then on the branch is complete on origin and /pickup sees everything.
  - one that is CLEAN, whose branch GitHub deleted (`[gone]`: merged there) and whose tip is
    proved on main — hooks/branches.py's proof (an ancestor, or every changed file identical),
    else GitHub's word as in the next kind (hooks/merged_tip.py) — is removed with `git worktree
    remove`, so prune_gone takes the branch in the same pass and checkpoint.py's sweep the
    `-raw` within the hour. The third deletion the hooks make, same class as the other two:
    only what a merge already made redundant. Kept: a worktree holding any ignored file but a
    `.env` link and caches (a screenshot, a database), one whose tip is not proved (commits
    after the merge), and one whose `carries` record names a branch whose PR is still open,
    which `bin/pr carried` would close (carries_open).
    Kept ones say nothing: the branch note below lists their branch anyway.
  - one that is CLEAN, whose branch is STILL on GitHub (a merge by the automerge workflow's token leaves
    it there), when a merged PR's head is exactly this tip, or held it (among its commits, or replaced by a
    force-push), GitHub's branch is still at that head and no open PR is from it or based on it
    (hooks/merged_tip.py, one question per batch) — removed through the same guards. This pass leaves
    the branch, here and there. The exact proof alone (for a branch that reads `[gone]` too) also lets a worktree go whose lock
    or queued prompt names a session that still runs, but elsewhere (merged_tip's `left`): one long-lived session
    held 104 of them (2026-12-22). Then the lock and the queue must also be untouched for OWNER_TTL (2 h).
    Every removal, whatever proved it, keeps a worktree git has locked (a live agent's) or a process of this
    login stands in, and reads the sessions again right before it (drop).
  - one that is CLEAN, whose branch NEVER had an upstream (so it can never read `[gone]`),
    whose tip is proved on main and moved off where it was created, and that nothing touched
    for UNPUSHED_GRACE (7 days: last commit, reflog entry or lock) — removed through the same
    guards (carries, ignored files), and the branch archived in the same pass (the owner's D3,
    2026-09-29; docs/record/landed-indicator-2026-09-29.md).
    If its commits cannot be proved on main (nor by GitHub's merged-PR lookup), the repo is on
    the checkpoint workflow, the worktree is not moved, and it is idle past OWNER_TTL (2 h), it
    gets one push through checkpoint.py's push path (and its WIP PR), leaving `sync-unpushed`
    marked `rescue` on failure, which a start judges again in full once it is 2 h idle (a
    rescued branch is a pushed one: autofinish may land it, through its gates). Only a tip that is
    this branch's alone is pushed (_held_elsewhere): no other ref holds it and no launched line or
    carries record names the branch; a local holder that will not push it either is said with a
    ⚠ each start. "Never pushed" is read from absences, so the push also needs positive signs: a
    reflog that shows the branch was made here and never names origin/<name> (_not_born_here),
    and on GitHub an answer naming no PR from it (_pr_census). A D5 commit's missed push (no
    rescue mark) is retried as on main.
  - one that is CLEAN and whose branch holds NOTHING (hooks/branches.py empty(): made and never
    committed to, commits that net to nothing, or a `Seed:` commit with nothing after it), idle
    UNPUSHED_GRACE by branches.last_touch — removed through the same guards, its branch archived
    in the same step with the reason `empty: …`; a branch on GitHub only once GitHub said its PR
    is `WIP:` or absent (docs/record/branch-reaping-2026-10-04.md E2).
  - one carrying the /move marker (common.MOVED_FILE: its branch went on on another machine or
    in the cloud) is never committed or pushed — what is left in it went with the move — and
    `--worktrees` names it `moved to <host>`, and files changed in it after the move are said at
    every start. Clean, it is removed like the rest, marker and all, once its tip proves on main —
    which a tip the target went on from rarely does; `move --from` (E3) is what retires it
    (teleport design E4 and R7, 2026-10-02).
TEND_BUDGET seconds per repo, checked between steps; a live pass keeps a cursor (the last
worktree tended, `<common git dir>/claude/worktree-cursor`) and resumes after it on the next
start, wrapping round so every worktree is reached across starts (`--worktrees` walks them all,
bounded by TEND_DRY_BUDGET); a fault costs only that repo's tending.
`git status` runs with --no-optional-locks here: it never refreshes another worktree's index.

After the fetch, the same pass takes the repo's idle `claude/*` branches (hooks/branches.py):
a launched one that nothing holds is ARCHIVED — moved to refs/archive/… with its proof as the
reason, its GitHub copy removed under a lease — and each archive is pruned seven days later
(The owner, 2026-09-26: branches are a last-resort backup, and managing them is never the owner's job;
coding-on-workflow D4–D6). Also archived, nothing holding them and idle REAP_AFTER: empty
branches (a seed nobody started after SEED_TTL, the owner's D1 = B) with each seed's task said once,
and C1-superseded ones — every commit's patch, every added line and a three-way merge on main
(docs/record/branch-reaping-2026-10-04.md E2, E8). Probably launched ones are listed with the `pickup
review` line for the owner; not on main, as before. No paste reaches the owner. Bounded by REPORT_BUDGET seconds per
repo, bar one read of dispatch's queue (QUEUE_HOLD_TIMEOUT), made only for an empty branch reap_guard would let go;
imported lazily, so a fault in it can never cost the fast-forward. The same note opens with
the autofinish runs that ended since the last start — launched as #N, stopped at a gate, died — each said
once (autofinished_line; bin/autofinish's header has the file). Before it, a stopped landing whose PR
merged after the stop gets its `launched` line there (settle_landed), so helm's stalls let it go.

  sync.py --report [<repo>]   print that branch note for one repo and nothing else: no fetch,
                              no prune, no fast-forward, no marker (read-only; the one network
                              call is a GET of the repo's open PRs for their numbers)
  sync.py --indicator off [<repo>]
                              one-time cleanup for the retired landed indicator: remove its
                              `git.branchProtection` entries (keeping owner entries) and its
                              `worktree-states` files
  sync.py --worktrees [<repo>]
                              what the worktree pass would do to each claude/* worktree, and
                              why — acts on nothing, and reads [gone] and origin's branches as
                              of the last fetch
  sync.py --tend <repo>       the session start's pass for that one repo only — sync(), the same
                              JSON out — without the knowledge repos, the
                              declared user settings, `secrets check --fix` or the sessionpipe
                              check: bin/tend's call, for a repo no session opens (launchd cannot
                              read Drive's _secrets; aurora-sequence open feedback, 2026-10-05)

At every start too, the quality gate's pinned binaries for this system (wharf's settings/tools.json, each tool's
`sync` list: ruff on a Mac) are fetched into the config dir's tools/<name>-<version>/ when
missing or of another version, by a detached child that checks each archive's sum (code-quality S3); what it
could not fetch is said once at a later start, one line a tool. REGATTA_TOOLS_FETCH=inline runs it in place, any
other non-empty value skips it, and so does CLAUDE_HOOK_NO_GITHUB (a suite keeps the hooks offline).

At every start too, after the fast-forwards, `bin/repos --accept` runs in a detached, bounded child at most once
an hour per host (stamped at `wharf/.invites-checked` in the config dir): wherever this host's GitHub token is
`repos.json`'s `machine_account`, pending owner invitations for registered repos are accepted automatically
(quiet no-op on other tokens, without a registry, or offline). REGATTA_ACCEPT_INVITES=inline runs it in place,
any other non-empty value skips it, and so does CLAUDE_HOOK_NO_GITHUB.

At every start too, after the session's own `merge_driver_note`, `lib/clone_drivers.py` runs `bin/list-merge install`
in a detached, bounded child at most once a day per host (stamped under `.local/state/regatta/clone-drivers-sweep`)
on every registered open-scope clone under the projects folder so every open-scope clone carries list-merge's union,
traps and keel drivers and their R10 `info/attributes` lines without a hand step (ships-default G3). Confidential and
unscoped repos are never opened or written. REGATTA_CLONE_DRIVERS_SWEEP=inline runs it in place, any other non-empty
value skips it.

At every start too, after the fast-forwards, the overlay's `bootstrap.sh --config` where its checkout moved since the
config dir's last --config (config-on-move, 2026-12-02: the owner's "config reaches every host with no new tool";
nothing re-ran it after a pull, so values drifted from the table): the overlay is the `regatta/overlay` marker's
checkout, only its primary on its main branch with no tracked edits (never a worktree's copy of the table, nor an
unlanded one), and "moved" is its HEAD, or the bytes of the installer its bootstrap.sh hands on to once coding-scope S6
lands (lighthouse's `libexec/overlay` in the core these hooks run from, so an installer change is no commit of the
overlay's), against
`regatta/.config-at`, the `<overlay> <sha> <installer hash>` its last --config here ran at, so a move by any road counts (this pass,
/finish's merge, health --ff-only) and a first start after this landed runs it once. An installer edited in that core,
a core checked out on a branch other than its main one, or one where git does not answer, holds the run as the overlay's own edits do; a hold is said once from a record of its own (`regatta/.config-run.held`),
judged again before it is said and emptied when nothing is held. A detached child runs it,
bounded by REGATTA_CONFIG_BUDGET seconds (300; its process group killed past that, never waited on), one at a time
(a lock beside the stamp), its output in `regatta/.config-run.log` (0600); the stamp is written whatever --config did,
so a failing table is said once at a later attended start (never an unattended one), then waits for the next move. Never
while `lighthouse/drive` dangles or its probe gives no answer within 10 s (Drive away: --config would drop every Drive
link and exit 0): no run, no stamp, the next start tries again. Only under claude-host, the core's
claude_host(): --config opens the config dir's Drive links, which an ungranted responsible process blocks on with a
prompt nobody sees (the root AGENTS.md's Drive-link trap); off macOS it is never True, so a Linux node's sessions leave
it to node-up's timer pass, which puts the node's own keys back around it. REGATTA_CONFIG_ON_MOVE works as
REGATTA_TOOLS_FETCH does (off, or inline).

Rate-limited to once per SYNC_EVERY per repo, since many sessions start in a day. Stdlib
only; never blocks a session from starting; offline is a quiet no-op.

One exception to the rate limit, costing the start nothing: every start also runs
`bin/scopes write --from <the session's primary>` detached (scope_files, below).
"""
# cq: new-giant one session-start hook whose passes share its git reads, locks and notes; a split is a change of its own
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import List, NamedTuple, Optional, Set, Tuple

SYNC_EVERY = 600
# Seconds of git work per repo for the branch note; the rest is "unchecked". The hook keeps 6;
# the test suite raises it (CLAUDE_REPORT_BUDGET) so its counts do not depend on machine load.
REPORT_BUDGET = float(os.environ.get("CLAUDE_REPORT_BUDGET") or 6)
BUSY = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
# Seconds for the worktree pass per repo, checked before each worktree, each push and each
# GitHub lookup — not a hard cap: a first push that opens its WIP PR can take ~85 s on a bad
# network. Claude Code gives a command hook 600 s (2.1.282), so a slow start, never a killed
# one; what is left over waits for the next session start. The tests raise it.
TEND_BUDGET = float(os.environ.get("CLAUDE_TEND_BUDGET") or 20)
# `--worktrees` walks every worktree, but under its own bound below bin/tend's 600 s per repo, so a
# hanging GitHub ends it with an "out of time" line instead of tend killing it and losing every
# line (the landing review, 2026-12-11)
TEND_DRY_BUDGET = float(os.environ.get("CLAUDE_TEND_DRY_BUDGET") or 480)
UNPUSHED = "sync-unpushed"  # per worktree: a D5 commit or never-pushed rescue whose push failed or ran out of time
RESCUE_MARK = "rescue "  # UNPUSHED's prefix for a rescue's miss: only it is judged again before a retry; a D5 commit's
#                          miss (a dead session's own work) is retried as on main (the finish review, 2026-12-09)
PUSH_STOPPED = "sync-push-stopped"  # per worktree: non-fast-forward push on a branch whose PR GitHub closed or merged
TEND_CURSOR = "worktree-cursor"  # per repo (common git dir): last worktree tended; next start resumes after it
OWNER_TTL = 2 * 3600      # == common.OWNER_TTL, a copy: common is imported only lazily here — a lock idle this long has gone
CORE_MISSING = ("regatta core not found — clone the regatta repo, then write the config dir "
                "(the core's install.sh, or the overlay's bootstrap.sh --config)")
UNPUSHED_GRACE = 7 * 86400  # the owner, 2026-09-29 D3: a never-pushed branch on main goes after 7 days idle
FINISHING_TTL = 2 * 3600  # == checkpoint.FINISHING_TTL: an older marker is an abandoned /finish
# A repo's or a login's status.showUntrackedFiles=no, or an ignored submodule, hides files a removal would lose
SEE_ALL = ("--untracked-files=normal", "--ignore-submodules=none")
RUNNING = "its session is running"  # attended()'s one reason merged_tip's `left` may answer
# Ignored files a merged worktree may hold and still be removed: regenerated, or a link.
DISPOSABLE = {".DS_Store", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules"}
REGISTRY = Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "sessions"
# The regatta core's hooks/ on the path (lib/core_path.py, C2), for the lazy `import common`s
# below; nothing when there is none, and main() says so in one line.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import core_path  # noqa: E402
import knowledge  # noqa: E402 — stdlib only: atlas's two keys, read before the core is known
core_path.add()
# The knowledge repos, fast-forwarded at every start beside the session's own (lib/knowledge.py:
# atlas's `atlas/layer` and `atlas/vault` keys, each with its own override variable); none
# without the keys, and main() says so in one line where an overlay should have written them.
KNOWLEDGE = knowledge.paths()


def git(repo, *args, timeout=30, env=None, errors=None):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=timeout, env=env, errors=errors)


def git_paths(repo, *args, timeout=30, env=None):
    """git() for output that names paths: a byte that is not UTF-8 reads as a surrogate, never a
    UnicodeDecodeError that ends the whole hook (the landing review's round 2), as health_ff's run() reads,
    and a carriage return in a name stays one (text mode makes it a newline)."""
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=timeout, env=env)
    r.stdout, r.stderr = os.fsdecode(r.stdout), os.fsdecode(r.stderr)
    return r


def git_must(repo, *args, env=None):
    """git_paths()' output, or a ValueError with git's own words."""
    r = git_paths(repo, *args, env=env)
    if r.returncode:
        raise ValueError(" ".join(r.stderr.split()) or f"git {args[0]} exited {r.returncode}")
    return r.stdout


def primary(cwd):
    """The primary checkout that owns this directory (through any worktree), or None."""
    r = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if r.returncode:
        return None
    common = Path(r.stdout.strip())
    return common.parent.resolve() if common.name == ".git" else None


def main_branch(repo):
    try:
        cfg = json.loads((repo / ".claude" / "workflow.json").read_text())
        return cfg.get("main") or "main"
    except (OSError, ValueError):
        return "main"


def prune_gone(repo):
    """claude/* branches whose upstream no longer exists — merged and auto-deleted on GitHub —
    and that no worktree has checked out. Each is archived first (refs/archive/…, pruned after
    seven days, D4), then removed. Returns the names."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import branches  # noqa: E402
    refs = git(repo, "for-each-ref", "--format=%(refname:short) %(objectname) %(upstream:track)", "refs/heads/claude/")
    held = set(re.findall(r"^branch refs/heads/(\S+)$", git(repo, "worktree", "list", "--porcelain").stdout, re.M))
    gone = []
    for line in refs.stdout.splitlines():
        name, _, rest = line.partition(" ")
        sha, _, track = rest.partition(" ")
        if track.strip() == "[gone]" and name not in held:
            b = branches.Branch(name)
            b.local = sha
            # "gone", not "merged": a reaped seed's twin on the other machine reads [gone] too
            ok, _ = branches.archive(repo, b, "gone on GitHub")
            if ok:
                gone.append(name)
    return gone


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def live_sessions():
    """{session id: its cwds} for every Claude Code process running on this machine: its registry
    record (~/.claude/sessions/<pid>.json) with the pid alive, in every login's registry: this login's own
    would hide another's session standing in a worktree. bin/pickup's test without the
    procStart match — a reused pid can only make this pass more careful. A resumed session may have
    two records, so every cwd is kept."""
    dirs = [REGISTRY]
    try:
        import common  # noqa: E402
        dirs += common.session_dirs()
    except ImportError:
        pass  # no core: main() says so
    live = {}
    for f in {os.path.realpath(f): f for d in dirs for f in d.glob("*.json")}.values():
        e = read_json(f)
        if not isinstance(e, dict) or not e.get("sessionId"):
            continue
        try:
            os.kill(int(e.get("pid")), 0)
        except PermissionError:
            pass  # alive, another user's
        except (OSError, TypeError, ValueError):
            continue
        live.setdefault(e["sessionId"], set()).add(e.get("cwd") or "")
    return live


def inside(child, parent):
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except (ValueError, OSError):
        return False


def session_in(path, live):
    """Whether a running session (live_sessions) stands in this worktree."""
    return any(cwd and inside(cwd, path) for cwds in live.values() for cwd in cwds)


def attended(path, gitdir, live, now):
    """Why someone may still be in this worktree, or None. Any doubt counts as someone."""
    state = gitdir / "claude"
    if any((gitdir / m).exists() for m in BUSY):
        return "a rebase or merge is in progress"
    finishing = state / "finishing"
    if finishing.exists() and now - finishing.stat().st_mtime < FINISHING_TTL:
        return "a /finish is running"
    owner = read_json(state / "owner.json") or {}
    if now - float(owner.get("seen") or 0) < OWNER_TTL:
        return "its lock is fresh"
    queued = {e.get("session") for e in (read_json(state / "prompts.json") or []) if isinstance(e, dict)}
    if ({owner.get("session")} | queued) & set(live):
        return RUNNING
    if session_in(path, live):
        return "a running session is in it"
    return None


def checkpointing(repo):
    """Whether the checkpoint hook commits in this repo — D5 commits only where it would."""
    if (repo / ".claude" / "no-workflow").exists():
        return False
    return bool((read_json(repo / ".claude" / "workflow.json") or {}).get("checkpoint"))


OVERLAY_PATH = ".claude/workflow.json"


def overlay_workflow(repo):
    """Write, refresh or remove the opt-in a repo keeps out of git (common.workflow_overlay:
    the repo's `workflow` in the registry, repos.json) as an untracked .claude/workflow.json in its
    primary checkout, listed in the clone's .git/info/exclude so `git status` stays clean and
    the fast-forward is never blocked by it. Runs at every start, unthrottled, after the
    registry's own fast-forward (main()): it must exist before the first prompt's checkpoint. Never touches
    a repo that tracks its own workflow.json or a hand-made one (no OVERLAY_MARK); removes its
    own beside .claude/no-workflow; keeps it when repos.json cannot be read. Readers that look
    only at the primary's file (bin/pickup's seed) see the repo from its first session start."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import common  # noqa: E402
    target = repo / OVERLAY_PATH
    if not git(repo, "ls-files", "--error-unmatch", OVERLAY_PATH).returncode:
        return []
    current = read_json(target) if target.exists() else None
    ours = isinstance(current, dict) and common.OVERLAY_MARK in current
    if target.exists() and not ours:
        return []
    cfg = None if (repo / ".claude" / "no-workflow").exists() else common.workflow_overlay(repo)
    if cfg == common.UNREADABLE:
        return [f"⚠ {repo.name}: the registry (repos.json) or the origin could not be read — "
                f"the workflow opt-in is {'kept as it was' if ours else 'not written'}"]
    if cfg is None:
        if ours:
            target.unlink()
            return [f"{repo.name}: off the worktree workflow — the registry (repos.json) no longer opts it in"
                    if not (repo / ".claude" / "no-workflow").exists()
                    else f"{repo.name}: off the worktree workflow — it carries .claude/no-workflow"]
        return []
    if not exclude(repo, "/" + OVERLAY_PATH):  # every start: a lost line would dirty main
        return [f"⚠ {repo.name}: {OVERLAY_PATH} is not ignored (a .gitignore un-ignores it?) — "
                "the workflow opt-in is not written"]
    # The note names the registry as the config dir's `wharf/repos.json` (before the scrub, by the
    # overlay's path): an opt-in written by an older sync.py is rewritten once, at its next start.
    want = {common.OVERLAY_MARK: "wharf/repos.json, written by hooks/sync.py; not in git, "
                                 "edit repos.json instead", **cfg}
    if current == want:
        return []
    write_atomic(target, json.dumps(want, indent=2) + "\n")  # checkpoint.py may read it any moment
    return [f"{repo.name}: on the worktree workflow from the registry (repos.json) "
            f"({'refreshed' if ours else 'written'}: {OVERLAY_PATH}, untracked, not in git)"]


def dirty_paths(porcelain_z):
    """The paths in `git status --porcelain -z` output; a rename's source (the field after it)
    is skipped."""
    items, out, skip = porcelain_z.split("\0"), [], False
    for item in items:
        if skip:
            skip = False
            continue
        if len(item) > 3:
            out.append(item[3:])
            skip = item[0] in "RC" or item[1] in "RC"
    return out


def in_place_entries(repo):
    """The records an opted-in repo writes on its main (workflow.json `in_place`; the vault's
    memory/, bulletin.md …), normalized; [] for a repo without them."""
    if not checkpointing(repo):
        return []
    v = (read_json(repo / ".claude" / "workflow.json") or {}).get("in_place")
    return [e.strip("/") for e in v if isinstance(e, str) and e.strip("/")] if isinstance(v, list) else []


def ff_in_place_blockers(repo, ref, run=None, entries=None):
    """The paths a fast-forward to `ref` would overwrite under a repo's in_place records: each path `ref` adds
    that this checkout already holds (untracked or git-ignored) with other bytes, such as a scope's same-day
    dream or evolve draft, git-ignored, while origin's main gained the landed copy. git's default overwrites an
    ignored file in silence, so the caller refuses and names these, never merging over them (evolve-in-place-
    followups, 2026-11-29: reproduced by 220labs' landing review). Only in_place paths, and only differing
    bytes: an ignored file outside them (sync's own info/exclude'd overlay) or a byte-identical copy goes by
    git's default as before (the landing review's pick A). [] for a repo without in_place; None when the added
    paths cannot be read, where the caller keeps every ignored file (`--no-overwrite-ignore`)."""
    run = run or git_paths
    entries = in_place_entries(repo) if entries is None else entries
    if not entries:
        return []
    added = run(repo, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", "HEAD", ref, "--", *entries)
    if added.returncode:
        return None
    out = []
    for p in (added.stdout or "").split("\0"):
        if not p or not any(p == e or p.startswith(e + "/") for e in entries):
            continue
        here = Path(repo) / p
        if not os.path.lexists(here):
            # a file or link standing where origin adds a folder above p is overwritten in silence too
            parts = p.split("/")
            above = ["/".join(parts[:i]) for i in range(1, len(parts))]
            stand = next((a for a in above if os.path.lexists(Path(repo) / a)
                          and (os.path.islink(Path(repo) / a) or not os.path.isdir(Path(repo) / a))), None)
            if stand and stand not in out:
                out.append(stand)
            continue
        if here.is_symlink():   # the same link origin adds changes nothing of it (the landing review's round 2)
            mode = run(repo, "ls-tree", ref, "--", p)
            blob = run(repo, "cat-file", "blob", f"{ref}:{p}")
            try:
                target = os.readlink(here)
            except OSError:
                target = None
            if (not (mode.returncode or blob.returncode) and mode.stdout.startswith("120000 ")
                    and target is not None and blob.stdout == target):
                continue
        elif here.is_file():
            mine, theirs = run(repo, "hash-object", "--", p), run(repo, "rev-parse", "--verify", "-q", f"{ref}:{p}")
            if not (mine.returncode or theirs.returncode) and mine.stdout.strip() == theirs.stdout.strip():
                continue   # the same bytes: the merge changes nothing of it
        out.append(p)
    return out


def ff_settle_journal(repo, run=None):
    """The file that records what `ff_settle_in_place` staged, path to blob, under the checkout's git dir
    (`claude/ff-settled.json`): written before each staging, so a pass killed or timed out between the staging and
    the merge leaves the record, and the next pass gives its own leftover back rather than read it as the owner's
    staged text (the landing review's fourth round). None where the git dir cannot be read."""
    gd = (run or git_paths)(repo, "rev-parse", "--absolute-git-dir")
    return None if gd.returncode or not (gd.stdout or "").strip() else Path(gd.stdout.strip()) / "claude" / "ff-settled.json"


def ff_journal_read(path):
    try:
        v = json.loads(path.read_text()) if path else {}
    except (OSError, ValueError):
        return {}
    return {k: b for k, b in v.items() if isinstance(k, str) and isinstance(b, str)} if isinstance(v, dict) else {}


def ff_journal_write(path, rec):
    """Write the settle's record whole (atomically), or remove it when empty. True once the record on disk says `rec`;
    False where it could not be written (a read-only or full .git/claude), so a caller stages nothing unrecorded."""
    if path is None:
        return False
    try:
        if rec:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(rec, sort_keys=True))
            os.replace(tmp, path)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def ff_settle_forget(repo, run=None):
    """After a merge that went through: the staged entries are HEAD's now, and the record of them is dropped."""
    ff_journal_write(ff_settle_journal(repo, run), {})


def ff_settle_in_place(repo, ref, run=None, entries=None):
    """Stage each tracked in_place file this checkout holds modified with exactly `ref`'s entry, so a fast-forward to
    `ref` finds its index already at those bytes and goes through rather than refusing with "Your local changes …
    would be overwritten". A scope pass's same-day record rewrites its tracked receipt in place and lands that copy
    through its records PR, so the primary then holds origin's very bytes as local dirt (evolve-in-place's landing
    review, 2026-12-03: regatta's hooks checkout would stop fast-forwarding). Staged, never checked out (the review's
    second round): the index takes exactly `ref`'s entry (`--cacheinfo`), so a write landing meanwhile stays working
    dirt, never dropped. Only a regular file origin changed, whose index still holds HEAD's blob (a staged text stays
    the owner's), whose working bytes and owner's executable bit equal `ref`'s entry; every path is literal, never a
    glob. Any other change stays, and git refuses over it as before. A caller stages only once nothing else holds the
    merge, and hands a refused merge's paths to `ff_unsettle_in_place` (the third round). The paths staged."""
    run = run or git_paths
    entries = in_place_entries(repo) if entries is None else entries
    if not entries:
        return []
    journal = ff_settle_journal(repo, run)
    if ff_journal_read(journal):   # an earlier pass's staging, never given back: give it back first
        ff_unsettle_in_place(repo, ref, [], run=run)
    lit = "--literal-pathspecs"
    names = ("diff", "--name-only", "-z", "--no-renames")
    work = run(repo, lit, *names, "--diff-filter=M", "HEAD", "--", *entries)
    theirs = run(repo, lit, *names, "--diff-filter=M", "HEAD", ref, "--", *entries)
    held = run(repo, lit, *names, "--cached", "HEAD", "--", *entries)
    if work.returncode or theirs.returncode or held.returncode:
        return []
    changed = set((theirs.stdout or "").split("\0")) - {""}
    staged = set((held.stdout or "").split("\0")) - {""}
    same = []
    for p in (work.stdout or "").split("\0"):
        if not p or p not in changed or p in staged or not any(p == e or p.startswith(e + "/") for e in entries):
            continue
        here = Path(repo) / p
        if here.is_symlink() or not here.is_file():
            continue
        tree = run(repo, lit, "ls-tree", "-z", ref, "--", p)
        meta = (tree.stdout or "").split("\t", 1)[0].split()
        if tree.returncode or len(meta) != 3 or meta[1] != "blob" or meta[0] not in ("100644", "100755"):
            continue
        if bool(here.stat().st_mode & 0o100) != (meta[0] == "100755"):   # git reads the owner's x bit alone
            continue
        mine = run(repo, lit, "hash-object", "--", p)
        if not mine.returncode and mine.stdout.strip() == meta[2]:
            same.append((p, meta[0], meta[2]))
    put, rec = [], ff_journal_read(journal)
    for p, mode, blob in same:
        if journal is None:
            break   # no record could be kept: stage nothing a killed pass could leave behind
        rec[p] = blob
        if not ff_journal_write(journal, rec):   # recorded before the staging, so a kill between them is given back
            rec.pop(p, None)
            break   # unrecorded (the finish review): a killed pass would leave a staging read as the owner's
        if run(repo, lit, "update-index", "--cacheinfo", f"{mode},{blob},{p}").returncode == 0:
            put.append(p)
        else:
            rec.pop(p, None)
            ff_journal_write(journal, rec)
    return put


def ff_unsettle_in_place(repo, ref, paths, run=None):
    """After a merge that did not go through, give each path `ff_settle_in_place` staged its HEAD entry back in the
    index, where the index still holds the blob the settle staged (its record; `ref`'s for a path it lacks), so the
    next pass judges it afresh rather than skipping it as the owner's staged text and holding main (the landing
    review's third round). Every path the record holds is given back too, so a staging a killed or timed-out pass
    left is not lost; a path whose entry has changed since is someone's newer word and leaves the record. A reset
    that fails (a held index.lock) keeps its path in the record for the next pass (the fourth round). Working bytes
    are never touched. The paths given back."""
    run = run or git_paths
    lit = "--literal-pathspecs"
    journal = ff_settle_journal(repo, run)
    rec = ff_journal_read(journal)
    back = []
    for p in dict.fromkeys([*paths, *rec]):
        now = run(repo, lit, "rev-parse", "-q", "--verify", f":{p}")
        if now.returncode not in (0, 1):   # unread (health's 124: a timeout, a failed fork): keep it for the next pass
            continue
        want = rec.get(p)
        if want is None:
            theirs = run(repo, lit, "rev-parse", "-q", "--verify", f"{ref}:{p}")
            if theirs.returncode not in (0, 1):
                continue
            want = None if theirs.returncode else theirs.stdout.strip()
        if now.returncode or not want or now.stdout.strip() != want:
            rec.pop(p, None)
            continue
        if run(repo, lit, "reset", "-q", "HEAD", "--", p).returncode == 0:
            back.append(p)
            rec.pop(p, None)
    ff_journal_write(journal, rec)
    return back


def ff_keep_ignored(blockers):
    """The fast-forward's flag once `ff_in_place_blockers` has read none: `--no-overwrite-ignore` only where it
    could not read (None), so no ignored file is overwritten unseen; [] otherwise, git's default."""
    return ["--no-overwrite-ignore"] if blockers is None else []


UNTRACKED_IN_THE_WAY = "untracked working tree files would be overwritten by merge"


def ignored_in_the_way(stderr):
    """The paths git names when a merge refuses to overwrite untracked or ignored files, from that message's
    tab-indented list; [] for any other refusal, git's "Your local changes … would be overwritten" (tracked files
    modified here) included, which keeps the plain note. The merge runs under LC_ALL=C, so the words are git's own."""
    lines, out, on = (stderr or "").splitlines(), [], False
    for ln in lines:
        if UNTRACKED_IN_THE_WAY in ln:
            on = True
        elif on and ln.startswith("\t") and ln.strip():
            out.append(ln.strip())
        elif on:
            on = False
    return out


def gated_dirt(repo):
    """Dirty paths of `repo` outside its in-place records — what keeps main from a fast-forward.
    Dirt under in_place does not (the owner's D3, 2026-09-29): git refuses a fast-forward that would
    overwrite a dirty file by itself (probed, docs/record/personal-on-workflow-2026-09-29.md section 1),
    and a record nobody else touched rides along untouched. bin/health uses this too."""
    entries = in_place_entries(repo)
    rels = dirty_paths(git_paths(repo, "status", "--porcelain", "-z").stdout)
    return [r for r in rels if not any(r.rstrip("/") == e or r.startswith(e + "/") for e in entries)]


def recently_touched(path, rels, now, cap=500):
    """Whether any dirty path changed within OWNER_TTL — a writer the lock and the registry
    cannot see (a subagent writing only through Bash, a session editing a sibling worktree by
    path, the owner by hand) is still at it (review, 2026-09-25). A dead session's files are older
    than its lock. An untracked folder is walked: its own mtime misses edits deeper down."""
    seen = 0
    for rel in rels:
        top = path / rel.rstrip("/")
        for p in ([top] + (list(top.rglob("*"))[:cap] if top.is_dir() and not top.is_symlink() else [])):
            try:
                mtime = p.lstat().st_mtime
            except OSError:
                continue  # deleted: nothing to date it by
            seen += 1
            if now - mtime < OWNER_TTL:
                return True
            if seen > cap:
                return True  # too much to date cheaply: count it as someone's
    return False


def non_fast_forward(note: Optional[str]) -> bool:
    """True when checkpoint.publish()'s failure note is a non-fast-forward or fetch-first refusal."""
    if not note or "push of " not in note or " failed: " not in note or "! [remote rejected]" in note:
        return False
    if "(non-fast-forward)" in note or "(fetch first)" in note:
        return True
    if "! [rejected]" not in note:
        return False
    # Long branch names can truncate the reason at publish()'s 160-char slice; reject another explicit `(...)` reason.
    tail = note.split("! [rejected]", 1)[1]
    return re.search(r"\(([^)]+)\)\s*$", tail) is None


def closed_or_merged_pr(repo: Path, branch: str, main: Optional[str] = None) -> Optional[dict]:
    """The merged or closed PR from `branch` on GitHub while no PR from it is open, else None.
    On a non-fast-forward refusal this lets sync say so once with the PR instead of retrying."""
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB") or forge_of(repo, main) != "github":
        return None
    import common  # noqa: E402
    slug = common.repo_slug(git(repo, "remote", "get-url", "origin").stdout.strip())
    tok = common.token() if slug else None
    if not tok:
        return None
    owner = slug.split("/")[0]
    st, prs = common.api("GET", f"/repos/{slug}/pulls?state=all&per_page=10&head="
                                f"{owner}:{urllib.parse.quote(branch, safe='')}", tok=tok, timeout=5)
    if st != 200 or not isinstance(prs, list):
        return None
    prs = [p for p in prs if isinstance(p, dict) and (p.get("head") or {}).get("ref") == branch]
    if any(p.get("state") == "open" for p in prs):
        return None
    reused_before = max(
        (int(p["number"]) for p in prs
         if p.get("merged_at") and p.get("number") and p.get("merge_commit_sha")
         and git(repo, "merge-base", "--is-ancestor", p["merge_commit_sha"], "HEAD").returncode == 0),
        default=0,
    )
    after = sorted(
        (p for p in prs if p.get("number") and int(p["number"]) > reused_before),
        key=lambda p: int(p["number"]),
        reverse=True,
    )
    merged = next((p for p in after if p.get("merged_at")), None)
    if merged:
        return merged
    return next((p for p in after if p.get("state") == "closed" and not p.get("merged_at")), None)


def push_stopped(state: Path, branch: str, head: Optional[str] = None) -> Optional[dict]:
    """Kept record of a non-fast-forward refusal whose PR GitHub closed or merged, valid while
    branch matches and HEAD has not moved (when `head` is given)."""
    rec = read_json(state / PUSH_STOPPED)
    if not isinstance(rec, dict) or rec.get("branch") != branch or not rec.get("number"):
        return None
    if head is not None and rec.get("head") != head:
        return None
    return rec


def write_push_stopped(state: Path, branch: str, head: str, number: int, how: str) -> bool:
    """Record a settled non-fast-forward refusal so later starts neither retry nor repeat it."""
    try:
        write_atomic(state / PUSH_STOPPED, json.dumps({"branch": branch, "head": head,
                                                       "number": number, "state": how}) + "\n")
        return True
    except OSError:
        return False


LOST = "lost its files — not committed; restore it with git checkout or retire it"


def _staged_deletions(path: Path, gitdir: Optional[Path], add: tuple, push: bool = True) -> Tuple[int, Optional[str]]:
    """(HEAD files `git add` with `add`'s arguments would delete in `path`, net of files it adds;
    checkpoint's refusal of a forbidden name). Works on a scratch index and object dir (the repo's
    objects as alternate): no ref, index or object is written, but clean filters run. `-M`
    pairs a move; past diff.renameLimit git stops pairing renamed-and-edited files, so the count is
    deletions less added regular files: a large move still nets to nothing, and a wiped tree, or a
    folder swapped for a link, still reads as lost (the finish review, 2026-12-08). Raises where git
    cannot say, or where the add would change a path `add` keeps out."""
    import tempfile
    import checkpoint as cp  # noqa: E402
    common = git_must(path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    gitdir = gitdir or git_must(path, "rev-parse", "--path-format=absolute", "--git-dir").strip()
    real_objs = os.environ.get("GIT_OBJECT_DIRECTORY") or str(Path(common) / "objects")
    if os.pathsep in real_objs or '"' in real_objs:
        real_objs = '"' + real_objs.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        real_objs += os.pathsep + os.environ["GIT_ALTERNATE_OBJECT_DIRECTORIES"]
    kept_out = {cp.kept_out(a) for a in add if a.startswith(cp.KEEP_OUT)}
    with tempfile.TemporaryDirectory(prefix="sync-idx-") as td:
        objs, idx = Path(td) / "objects", Path(td) / "index"
        objs.mkdir()
        shutil.copy2(Path(gitdir) / "index", idx)
        env = dict(os.environ, GIT_INDEX_FILE=str(idx), GIT_OPTIONAL_LOCKS="0",   # nor a submodule's index
                   GIT_OBJECT_DIRECTORY=str(objs), GIT_ALTERNATE_OBJECT_DIRECTORIES=real_objs)

        def held():
            rows = git_must(path, "ls-files", "-s", "-z", env=env).split("\0") if kept_out else []
            return [row for row in rows if row.partition("\t")[2] in kept_out]

        before = held()
        git_must(path, "-c", "core.fsmonitor=false", "-c", "core.fsync=none", "add", *add, env=env)
        if held() != before:   # a folder above it is a file now: git drops the entry, exclusion or not
            raise ValueError("it would drop a submodule change git's config hides")
        diff = git_must(path, "diff", "--cached", "-M", "--no-ext-diff", "--no-textconv",
                        "--ignore-submodules=none", "--raw", "-z", "--diff-filter=AD", env=env)
        refused = cp.refused_save(path, env, push)
    # `:<old mode> <new mode> <old> <new> <status>` then the path; an added link or
    # submodule offsets nothing (a folder swapped for a link to elsewhere is still lost).
    heads = [w for w in diff.split("\0")[0::2] if w.startswith(":")]
    gone = sum(1 for h in heads if h.split()[-1] == "D")
    added = sum(1 for h in heads if h.split()[-1] == "A" and h.split()[1] in ("100644", "100755"))
    return max(0, gone - added), refused


def git_said(exc: Exception) -> str:
    """One short printable line for a git call that failed or ran out of time."""
    if isinstance(exc, subprocess.TimeoutExpired):
        return f"git took over {exc.timeout:.0f} s"
    said = os.fsdecode(getattr(exc, "stderr", None) or str(exc))
    return " ".join(said.split())[:160].encode("utf-8", "replace").decode()


def plan_left(path: Path, gitdir: Optional[Path] = None, push: bool = True) -> Tuple[tuple, Optional[str]]:
    """(`git add`'s arguments for D5 in `path`, why it must not run): LOST when it would delete most of
    HEAD's tracked tree (more than half its entries), a forbidden name (refused here, the index still holds
    what was staged by name; `push` False: the save stays local), git's own words when the preview failed, else None."""
    import checkpoint as cp  # noqa: E402
    try:
        add = cp.staging_args(path)
        born = not git(path, "rev-parse", "-q", "--verify", "HEAD").returncode   # no commit yet: nothing to lose
        entries = git_must(path, "ls-tree", "-r", "-z", "--name-only", "HEAD").count("\0") if born else 0
        lost, refused = _staged_deletions(path, gitdir, add, push)
        return add, LOST if lost * 2 > entries else refused and f"holds files a dead session left — {refused}"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return (), ("holds files a dead session left, not committed: the preview failed, what git would save could not be "
                    f"read ({git_said(exc)})")


def worktree_sid(state: Path, cp: object) -> str:
    """Session id for a dead worktree's D5 commit or never-pushed rescue."""
    owner = read_json(state / "owner.json") or {}
    queue = cp.load_queue(state / "prompts.json")
    return (owner.get("session")
            or next((e["session"] for e in reversed(queue) if e.get("session")), None)
            or "unknown")


def push_left(cp, state, name, sid):
    """publish(), then whether origin has the branch's tip — or, for a branch that already landed (publish refuses
    it, cp.landed) or whose push was rejected non-fast-forward while its PR on GitHub is closed or merged, True with a
    one-line note: it is never retried. A miss leaves the UNPUSHED marker, so the next session start tries again —
    the worktree is clean by then and nothing else would look at it (review, 2026-09-25)."""
    state.mkdir(parents=True, exist_ok=True)
    # no wait for another push of the checkout (a dead run's detached verb): its ↷ leaves UNPUSHED, and the
    # pass keeps its TEND_BUDGET (run-push-midturn's round 5)
    pushed = cp.publish(state, name, sid, force=True, lock_wait=0, hold=lambda: cp.end_held(state))
    spent = cp.landed(state, name, ask=False)  # publish already asked GitHub and kept any yes
    if spent:
        (state / UNPUSHED).unlink(missing_ok=True)
        (state / PUSH_STOPPED).unlink(missing_ok=True)
        return f"kept local: {name} already landed as #{spent['number']}, its worktree is spent", True
    ahead = git(cp.ROOT, "rev-list", "--count", "@{u}..HEAD")
    if ahead.returncode == 0 and ahead.stdout.strip() == "0":
        (state / UNPUSHED).unlink(missing_ok=True)
        (state / PUSH_STOPPED).unlink(missing_ok=True)
        return pushed, True
    if non_fast_forward(pushed):
        pr = closed_or_merged_pr(Path(cp.ROOT), name, main=cp.MAIN)
        if pr:
            how = "merged" if pr.get("merged_at") else "closed"
            head = git(cp.ROOT, "rev-parse", "HEAD").stdout.strip()
            (state / UNPUSHED).unlink(missing_ok=True)
            if head:
                write_push_stopped(state, name, head, int(pr["number"]), how)
            return f"kept local: push of {name} rejected non-fast-forward; PR #{pr['number']} is {how} — not retried", True
    (state / UNPUSHED).write_text(sid)
    return pushed, False


def commit_left(repo, main, path, name, gitdir, deadline, merged=False):
    """D5: checkpoint what a dead session left in `path`, through checkpoint.py's own path, and push it — unless its
    branch was merged and deleted on GitHub (`merged`): a push would put the branch back, with a WIP PR of commits
    main already has, so that commit stays local and the note says so. Refuses a checkpoint that deletes most of the
    tracked tree, or that git could not preview. What git's config hides is never staged. Returns a note."""
    import checkpoint as cp  # noqa: E402 — lazily: only a dirty dead worktree pays for it
    state = gitdir / "claude"
    held, stays = cp.kept_local(path, main, state, name)  # held: what a run `push --end` held back left is half-done too
    push = not (merged or stays)
    add, unsafe = plan_left(path, gitdir, push)
    if push and "would push" in (unsafe or "") and cp.landed_kept(state, name):
        stays, push = True, False   # GitHub, asked only here, says it landed: publish() would not push it
        add, unsafe = plan_left(path, gitdir, push)
    if unsafe:
        return f"{'' if unsafe == LOST else '⚠ '}{repo.name}: {path.name} {unsafe}"
    queue = cp.load_queue(state / "prompts.json")
    sid = worktree_sid(state, cp)
    fallback = (f"wip: left by session {sid[:8]}, committed at session start "
                f"({cp.host_word(path) or 'a host unnamed here'}, {time.strftime('%Y-%m-%d %H:%M')})")
    try:
        note, made = cp.checkpoint(None, [e["prompt"] for e in queue], fallback,
                                   claude_made_it=False, session=sid, add=add, push=push)
    except subprocess.SubprocessError as exc:
        return f"⚠ {repo.name}: {path.name} holds files a dead session left; committing failed: {git_said(exc)}"
    if not made:
        return f"⚠ {repo.name}: {path.name} ({name}) holds files a dead session left — {note}" if note else None
    cp.save_queue(state / "prompts.json", [])
    sha = git(path, "rev-parse", "--short", "HEAD").stdout.strip()
    said = f"{repo.name}: committed what session {sid[:8]} left in {path.name} ({sha})"
    if merged:
        return said + f" — kept local: {name} was merged and deleted on GitHub; look before pushing"
    if held:
        state.mkdir(parents=True, exist_ok=True)
        (state / cp.END_HELD).write_text(git(path, "rev-parse", "HEAD").stdout.strip() + "\n")
        return said + f" — kept local: {held}"
    if time.monotonic() > deadline and not stays:   # that one owes no push: push_left says why, asking no one
        state.mkdir(parents=True, exist_ok=True)
        (state / UNPUSHED).write_text(sid)
        return said + " — not pushed yet, out of time; the next session start pushes it"
    pushed, ok = push_left(cp, state, name, sid)
    return said + (f" · {pushed}" if pushed else "") + ("" if ok else " — not on origin yet; retried next start")


def push_again(repo, main, path, name, gitdir):
    """The retry for a D5 commit or never-pushed rescue whose push missed (UNPUSHED). Returns a note."""
    import checkpoint as cp  # noqa: E402
    state = gitdir / "claude"
    cp.ROOT, cp.MAIN = str(path), main
    sid = (state / UNPUSHED).read_text().strip()
    sid = (sid[len(RESCUE_MARK):] if sid.startswith(RESCUE_MARK) else sid).strip() or "unknown"
    pushed, ok = push_left(cp, state, name, sid)
    head = git(path, "rev-parse", "HEAD").stdout.strip()
    if cp.landed(state, name, ask=False) or push_stopped(state, name, head) or (pushed or "").startswith("kept local:"):
        return f"{repo.name}: what session {sid[:8]} left in {path.name} · {pushed}"
    if ok:
        return f"{repo.name}: pushed what session {sid[:8]} left in {path.name}" + (f" · {pushed}" if pushed else "")
    return f"⚠ {repo.name}: {path.name} ({name}) still not on origin" + (f" — {pushed}" if pushed else "")


def push_unpushed(repo: Path, main: str, path: Path, name: str, gitdir: Path) -> Optional[str]:
    """Push a clean never-pushed worktree whose commits cannot be proved on main, through
    checkpoint.py's own push path (WIP PR, landed check, UNPUSHED on failure)."""
    import checkpoint as cp  # noqa: E402
    state = gitdir / "claude"
    state.mkdir(parents=True, exist_ok=True)
    sid = worktree_sid(state, cp)
    cp.ROOT, cp.MAIN = str(path), main
    pushed, ok = push_left(cp, state, name, sid)
    head = git(path, "rev-parse", "HEAD").stdout.strip()
    if cp.landed(state, name, ask=False) or push_stopped(state, name, head) or (pushed or "").startswith("kept local:"):
        return f"{repo.name}: {path.name} ({name}) · {pushed}"
    if ok:
        return f"{repo.name}: pushed {path.name} ({name})" + (f" · {pushed}" if pushed else "")
    if (state / UNPUSHED).exists():
        (state / UNPUSHED).write_text(RESCUE_MARK + sid)  # a rescue's miss: judged again in full next start
    return (f"⚠ {repo.name}: {path.name} ({name}) not on origin yet"
            + (f" — {pushed}" if pushed else "") + "; retried next start")


def keepers(path):
    """Ignored files in a worktree that removing it would lose — everything but DISPOSABLE and
    a `.env` link — or None when git could not say."""
    r = git_paths(path, "--no-optional-locks", "status", "--porcelain", "--ignored", *SEE_ALL, "-z")
    if r.returncode:
        return None
    kept = []
    for item in r.stdout.split("\0"):
        if not item.startswith("!! "):
            continue
        rel = item[3:].rstrip("/")
        leaf = Path(rel).name
        if leaf in DISPOSABLE or leaf.endswith(".pyc") or (leaf == ".env" and (path / rel).is_symlink()):
            continue
        kept.append(rel)
    return kept


def carries_open(repo, name, gitdir, deadline):
    """Why this worktree's carries record still has a job, or None once it is spent. `bin/pr
    carried --launched-via N` reads the record here to close the open PRs of the branches it took
    content from; removing the worktree would take the record along (review, 2026-09-24). What
    only it can still do is that close: the source's `launched`-file line (`landed` before S4) it also writes is a proof
    survey() makes for itself at the next start, from the source's own commits. So the record
    is spent once no source it names has an open PR.

    Six of the home repo's worktrees sat for days on records whose job was over (2026-09-29): `bin/pr
    merge` had run carried at each merge, found the partly carried source not yet on main, and
    left it open; each source then launched through its own PR, or the owner closed it. Nothing reads
    a record again after the merge, so a record that must be spent by hand is never spent.

    A source with no ref on origin has no open PR — GitHub closes a PR whose head is deleted —
    so only the rest cost a GitHub GET. In the hook that ref is as of this pass's pruning fetch;
    `--worktrees` fetches nothing, so it reads the last one. Offline, out of time or an answer
    that is not a list: kept, as before. The pointer itself survives the removal: remove_merged
    copies the record into the common dir's `carried` file, which branches.py reads too — a
    source closed unmerged (the home repo's serenade-script, #27) keeps its "carried by" note."""
    import branches  # noqa: E402
    sources = sorted({s for _, _, s in map(branches.parse_record,
                                             branches.read_lines(gitdir / "claude" / branches.CARRIES_NAME))
                      if s != name})
    on_origin = [s for s in sources
                 if git(repo, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{s}").returncode == 0]
    if not on_origin:
        return None
    slug = branches.common.repo_slug(git(repo, "remote", "get-url", "origin").stdout.strip())
    tok = None if not slug or os.environ.get("CLAUDE_HOOK_NO_GITHUB") else branches.common.token()
    owner = (slug or "").split("/")[0]
    for s in on_origin:
        if not tok or time.monotonic() > deadline:
            return f"it carries {s}, and GitHub was not asked whether its PR is open"
        st, prs = branches.common.api("GET", f"/repos/{slug}/pulls?state=open&per_page=5&head="
                                             f"{owner}:{urllib.parse.quote(s, safe='')}", tok=tok)
        if st != 200 or not isinstance(prs, list):
            return f"it carries {s}, and GitHub did not say whether its PR is open"
        if prs:
            return f"it carries {s}, whose PR #{prs[0].get('number')} is still open"
    return None


def remove_merged(repo, main, path, name, gitdir, deadline, dry=False, tips=None):
    """D4: remove a clean worktree whose branch is gone on GitHub and proved on main. Returns a
    note for a removal or a failure; None when it is kept (dry: a line either way). `tips`: the pass's
    merged_tip.Pass, asked in place of the REST read, which a caller without one still gets."""
    import branches  # noqa: E402
    import merged_tip  # noqa: E402
    tip, why = git(path, "rev-parse", "HEAD").stdout.strip(), None
    tgt = branches.target(repo, main)
    proof = None
    if tip and tgt:
        b = branches.Branch(name)
        b.local = tip
        proof = branches.prove(repo, b, tgt)
    if tips and not proof:
        proof, why = tips.here(path, name, history=True)
    elif tip and not proof and time.monotonic() < deadline and not os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        # The file proof fails once main edits the same files again — the usual state of a
        # worktree left a day after its merge (a home-automation repo). GitHub knows better.
        slug = branches.common.repo_slug(git(repo, "remote", "get-url", "origin").stdout.strip())
        pr = branches.common.merged_pr(slug, name, tip) if slug else None
        if pr:
            proof = f"PR #{pr['number']} merged with this tip"
    # Offline the line ends at the branch: the overlay's hook suite reads it so
    why = f": {why}" if why and why != merged_tip.NOT_ASKED else ""
    return drop(repo, path, name, gitdir, proof, dry, "merged",
                None if proof else f"gone on GitHub, but not proved on {main}{why}", deadline)


def cached_spent(state: Path, branch: str) -> Optional[dict]:
    """Read a cached landed-branch record in `state / spent.json` for a never-pushed branch
    (remote ref absent), matching checkpoint.landed(..., ask=False)."""
    held = read_json(state / "spent.json")
    if isinstance(held, dict) and held.get("branch") == branch and held.get("number") and held.get("origin", "") == "":
        return held
    return None


def landed_for_branch(repo: Path, main: str, path: Path, name: str, slug: str) -> Optional[dict]:
    """Read-only check for `--worktrees` (dry): whether GitHub has a merged PR from `name` into
    `main` (with no open PR) whose merge commit is not already an ancestor of `path`'s HEAD."""
    import common  # noqa: E402
    tok = common.token()
    pr = common.landed_pr(slug, name, tok, base=main) if tok else None
    if not pr or not pr.get("number"):
        return None
    merged = pr.get("merge_commit_sha")
    if merged and git(path, "merge-base", "--is-ancestor", merged, "HEAD").returncode == 0:
        return None
    return pr


def _refs_containing(repo: Path, tip: str, *patterns: str) -> List[str]:
    """Refs under `patterns` whose history holds `tip`; [] when git cannot say."""
    r = git(repo, "for-each-ref", "--format=%(refname)", "--contains", tip, *patterns)
    if r.returncode != 0:
        return []
    return [ln for ln in r.stdout.splitlines() if ln and not ln.endswith("/HEAD")]


def _held_elsewhere(repo: Path, name: str, tip: str) -> Optional[Tuple[str, bool]]:
    """Why a never-pushed tip is not this branch's alone to rescue, as (reason, warn), or None.
    The rescue pushes only a tip no other ref holds and no record names: any other holder means
    the content is accounted for (or landing) elsewhere, and a push would at most open a
    duplicate WIP PR (the finish review, 2026-12-08: each "pushes itself" exception round 1 tried
    was wrong one way or the other, so the test is inverted). Read in this order: bin/pr's launched
    lines (survey's rule: the tip is an ancestor of the sha recorded), a carries record of any
    worktree or the common `carried` file naming the branch, an origin ref, then any other branch,
    archived branch or tag (a curated parent's -raw, local main after `/finish --local`, a merged
    parent kept in refs/archive). `warn` is set when the only holder is a local claude/* branch that
    will not push it either (gone on GitHub, or ahead of its upstream): the work stays local, and
    every start says so."""
    import branches  # noqa: E402
    for line in branches.launched_lines(repo):
        lname, sha, via = branches.parse_launched(line)
        if lname == name and sha and branches.is_ancestor(repo, tip, sha):
            return f"recorded launched {via}", False
    state_dirs = [gd for _p, _n, gd in branches.worktrees(repo) if gd]
    records = []
    for gd in state_dirs:
        records += [branches.parse_record(ln) for ln in branches.read_lines(gd / "claude" / branches.CARRIES_NAME)]
    for line in branches.read_lines(branches.common_dir(repo) / "claude" / branches.CARRIED_NAME):
        _carrier, _, rest = line.partition(" ")
        if rest.strip():
            records.append(branches.parse_record(rest))
    for _kind, _sha, source in records:
        if source == name:
            return "carried by another branch (its carries record names it)", False
    refs = [r for r in _refs_containing(repo, tip, "refs/heads", "refs/remotes", "refs/archive", "refs/tags")
            if r != f"refs/heads/{name}"]
    for r in refs:
        if r.startswith("refs/remotes/origin/"):
            return f"its commits are on origin as {r[len('refs/remotes/'):]}", False
    for r in refs:
        if not r.startswith("refs/heads/"):
            return f"held by {r}", False
        other = r[len("refs/heads/"):]
        if not other.startswith("claude/"):
            return f"held by {other}", False
    # Every holder left is a local claude/* branch; all are judged before answering (the landing
    # review, 2026-12-11: returning on the first let an empty copy hide the warning). A copy made at
    # this tip that committed nothing holds nothing of its own; a curated parent's -raw backup, or a
    # never-pushed branch strictly ahead with a worktree of its own (rescued from there, carrying
    # this tip), lets this one defer quietly; any other holder will not push it either, and every
    # start says so.
    in_worktree = {n for _p, n, _gd in branches.worktrees(repo) if n}
    warn_why = None
    for r in refs:
        other = r[len("refs/heads/"):]
        other_tip = git(repo, "rev-parse", "--verify", "-q", r).stdout.strip()
        if not git(repo, "config", "--get", f"branch.{other}.merge").stdout.strip():
            if other.endswith("-raw"):
                return f"held by {other}", False  # a curated parent's backup: its landing holds it
            if other in in_worktree and other_tip == tip and branches.committed_nothing(repo, other, tip):
                continue
            if other in in_worktree and other_tip and other_tip != tip:
                return f"held by {other}", False
            warn_why = warn_why or f"held by {other}, which will not push it either — kept local with it"
        elif not git(repo, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{other}").stdout.strip():
            warn_why = warn_why or f"held by {other}, gone on GitHub — kept local with it"
        else:
            ahead = git(repo, "rev-list", "--count",
                        f"refs/remotes/origin/{other}..refs/heads/{other}").stdout.strip()
            warn_why = warn_why or f"held by {other}, {ahead or 'some'} ahead of origin — kept local with it"
    return (warn_why, True) if warn_why else None


def _not_born_here(repo: Path, name: str, gitdir: Optional[Path] = None) -> Optional[str]:
    """Why `name` may not be a branch made on this machine, or None when its reflog shows it was.
    "Never pushed" is read from absences (no upstream, no origin ref), which a `--no-track` copy of
    a branch origin had and later deleted shares; so the rescue asks for a positive sign first: a
    reflog that never names origin's same branch, as `origin/<name>` (created from, reset to,
    including revision suffixes such as `^0`, `~1` or `@{0}`) or
    `origin [+][refs/heads/]<name>` (a pull or fetch of it). No reflog at all is no sign either
    (the finish review, 2026-12-09: four such worktrees on one host). Read as git_paths reads:
    a commit subject that is not UTF-8 must not end the pass. The worktree's own HEAD log (its
    `gitdir`'s logs/HEAD) is read for the tie too: a rebase onto origin's branch, or a reset that
    left the ref where it was, writes the tie there alone (the landing review, 2026-12-11)."""
    r = git_paths(repo, "reflog", "show", "--format=%gs", f"refs/heads/{name}")
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()] if r.returncode == 0 else []
    if not lines:
        return "no reflog shows it was made here"
    head_lines: List[str] = []
    if gitdir is not None:
        try:
            raw = (gitdir / "logs" / "HEAD").read_bytes().decode("utf-8", "surrogateescape")
        except OSError:
            raw = ""
        head_lines = [ln.partition("\t")[2] for ln in raw.splitlines() if "\t" in ln]
    tied = re.compile(r"(?:^|[\s:/])origin[/\s]+\+?(?:refs/heads/)?"
                      + re.escape(name) + r"(?:$|[\s:~^]|@\{)")
    if any(tied.search(ln) for ln in lines + head_lines):
        return f"its reflog ties it to origin/{name}, which origin no longer has"
    return None


def _pr_census(repo: Path, name: str, main: str) -> Optional[Tuple[str, bool]]:
    """Why a rescue may not push `name` by GitHub's word, or None when it may: on a github forge only
    an answer of 200 naming no PR from the branch, in any state, lets it through; no token, an error,
    or any PR (open, closed, merged) keeps the worktree. Off GitHub there is no one to ask: None.
    Returns (reason, merged): `merged` when the newest PR from it merged."""
    if forge_of(repo, main) != "github":
        return None
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return "GitHub not asked (CLAUDE_HOOK_NO_GITHUB) — not pushed", False
    import common  # noqa: E402
    slug = common.repo_slug(git(repo, "remote", "get-url", "origin").stdout.strip())
    tok = common.token() if slug else None
    if not tok:
        return "GitHub could not be asked whether it had a PR — not pushed", False
    owner = slug.split("/")[0]
    st, prs = common.api("GET", f"/repos/{slug}/pulls?state=all&per_page=10&head="
                                f"{owner}:{urllib.parse.quote(name, safe='')}", tok=tok, timeout=5)
    if st != 200 or not isinstance(prs, list):
        return "GitHub did not say whether it had a PR — not pushed", False
    prs = [p for p in prs if isinstance(p, dict) and (p.get("head") or {}).get("ref") == name]
    if prs:
        p = max(prs, key=lambda q: int(q.get("number") or 0))
        how = "merged" if p.get("merged_at") else p.get("state") or "known"
        return f"GitHub has PR #{p.get('number')} from it ({how}) — not pushed", bool(p.get("merged_at"))
    return None


def _unpushed_not_on_main(repo: Path, main: str, path: Path, name: str, gitdir: Path, tip: str,
                          last: float, now: float, dry: bool, deadline: float,
                          commits: bool, went: Optional[dict],
                          timed: Optional[list] = None) -> Tuple[Optional[str], Optional[str]]:
    """Decide a clean never-pushed worktree whose commits `branches.prove` cannot prove on main.
    Returns `(proof, note)`: a non-None `proof` means GitHub's merged-PR lookup proved this exact
    tip landed (caller applies UNPUSHED_GRACE / drop); else `note` is the dry line or action note."""
    import branches  # noqa: E402
    import common  # noqa: E402
    if went:
        return None, (f"  keep    {path.name} ({name}): {common.moved_line(went)}" if dry else None)
    if not commits:
        return None, (f"  keep    {path.name} ({name}): never pushed, not on {main}, "
                      "but the repo is off the checkpoint workflow" if dry else None)
    state = gitdir / "claude"
    stopped = push_stopped(state, name, tip)
    if stopped:
        return None, (f"  keep    {path.name} ({name}): never pushed, PR #{stopped['number']} is "
                      f"{stopped['state']} — not pushed" if dry else None)
    spent = cached_spent(state, name)
    if spent:
        return None, (f"  keep    {path.name} ({name}): never pushed, already landed as "
                      f"#{spent['number']}" if dry else None)
    if not last or now - last < OWNER_TTL:
        return None, (f"  keep    {path.name} ({name}): never pushed, not on {main}, "
                      "touched within 2 h — someone may be at it" if dry else None)
    held = _held_elsewhere(repo, name, tip)
    if held:
        why, warn = held
        if dry:
            return None, f"  keep    {path.name} ({name}): never pushed, {why}"
        (state / UNPUSHED).unlink(missing_ok=True)  # a rescue push that failed earlier: not retried
        return None, (f"⚠ {repo.name}: {path.name} ({name}) never pushed, {why}" if warn else None)
    born = _not_born_here(repo, name, gitdir)
    if born:
        if not dry:
            (state / UNPUSHED).unlink(missing_ok=True)
        return None, (f"  keep    {path.name} ({name}): never pushed, {born}" if dry else None)
    origin_url = git(repo, "remote", "get-url", "origin").stdout.strip()
    forge = forge_of(repo, main) if origin_url else "none"
    if not origin_url or forge == "none":
        return None, (f"  keep    {path.name} ({name}): never pushed, not on {main}" if dry else None)
    if not dry and time.monotonic() >= deadline:
        if timed is not None:
            timed.append(True)
        return None, None
    slug = None
    if forge == "github" and time.monotonic() < deadline and not os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        slug = branches.common.repo_slug(origin_url)
        pr = branches.common.merged_pr(slug, name, tip) if slug else None
        if pr and (pr.get("head") or {}).get("ref", name) == name:
            base_ref = (pr.get("base") or {}).get("ref")
            if base_ref in (None, main):
                return f"PR #{pr['number']} merged with this tip", None
            return None, (f"  keep    {path.name} ({name}): never pushed, PR #{pr['number']} "
                          f"merged into {base_ref}" if dry else None)
    if dry:
        if slug and time.monotonic() < deadline and not os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
            lpr = landed_for_branch(repo, main, path, name, slug)
            if lpr:
                return None, f"  keep    {path.name} ({name}): never pushed, already landed as #{lpr['number']}"
        census = _pr_census(repo, name, main)
        if census:
            return None, f"  keep    {path.name} ({name}): never pushed, {census[0]}"
        return None, f"  push    {path.name} ({name}): never pushed, not on {main}"
    if time.monotonic() >= deadline:
        if timed is not None:
            timed.append(True)
        return None, None
    census = _pr_census(repo, name, main)
    if census:
        (state / UNPUSHED).unlink(missing_ok=True)
        if census[1]:
            # merged: kept as checkpoint's landed record, as publish's own refusal keeps it, so the
            # worktree reads spent and later starts ask GitHub no more
            import checkpoint as cp  # noqa: E402
            state.mkdir(parents=True, exist_ok=True)
            cp.ROOT, cp.MAIN = str(path), main
            spent = cp.landed(state, name, ask=True)
            if spent:
                return None, (f"{repo.name}: {path.name} ({name}) · kept local: {name} already landed as "
                              f"#{spent['number']}, its worktree is spent")
        return None, None
    if time.monotonic() >= deadline:
        if timed is not None:
            timed.append(True)
        return None, None
    return None, push_unpushed(repo, main, path, name, gitdir)


def remove_unpushed(repo, main, path, name, gitdir, now, dry=False, deadline=float("inf"),
                    commits=None, went=None, timed=None):
    """Handle a clean worktree whose branch never had an upstream (no upstream, no origin ref).
    Proved on main (git proof, or GitHub merged PR with this tip) and idle UNPUSHED_GRACE: removed
    (the owner's D3 of 2026-09-29). Not proved on main, on the checkpoint workflow, not moved,
    idle past OWNER_TTL (2 h), and not merged on GitHub: pushed once through checkpoint.py's push
    path (and its WIP PR), recording UNPUSHED on failure for the next start."""
    import branches  # noqa: E402
    import common  # noqa: E402
    if commits is None:
        commits = checkpointing(repo)
    if went is None:
        went = common.moved(gitdir / "claude")
    tip = git(path, "rev-parse", "HEAD").stdout.strip()
    tgt = branches.target(repo, main)
    if not tip or not tgt:
        return f"  keep    {path.name} ({name}): never pushed, nothing committed yet" if dry else None
    if branches.committed_nothing(repo, name, tip):
        # Nothing committed here, as on main: a tip the branch was made at is its source's work (local
        # main ahead of origin, a sibling, a dispatched run's --no-track copy of origin's branch), never
        # this branch's to push (the finish review, 2026-12-08).
        return f"  keep    {path.name} ({name}): never pushed, nothing committed yet" if dry else None
    b = branches.Branch(name)
    b.local = tip
    proof = branches.prove(repo, b, tgt)
    last = branches.last_touch(repo, name, gitdir, [tip])  # the one idle clock (branch-reaping E1)
    if not proof:
        proof, note = _unpushed_not_on_main(repo, main, path, name, gitdir, tip, last, now,
                                            dry, deadline, commits, went, timed)
        if not proof:
            return note
    if now - last < UNPUSHED_GRACE:
        left = int((UNPUSHED_GRACE - (now - last)) // 86400) + 1
        return (f"  keep    {path.name} ({name}): on {main}, never pushed — removed after "
                f"{UNPUSHED_GRACE // 86400} days idle ({left} d left)") if dry else None
    return drop(repo, path, name, gitdir, proof, dry, "never pushed, on main", deadline=deadline)


def remove_empty(repo, main, path, name, gitdir, b, found, now, prs, dry=False, deadline=float("inf"), reaped=None):
    """docs/record/branch-reaping-2026-10-04.md E2: a clean worktree whose branch holds nothing —
    made and never committed to, a seed adopted with nothing after it, or commits that net to
    nothing — goes after UNPUSHED_GRACE idle (branches.last_touch: tip, reflogs, the worktree's
    logs/HEAD, lock, state files), through drop()'s guards, and its branch is archived in the
    same step: report() would no longer know the branch had been adopted. [gone] is not needed —
    a seed reaped on the other machine leaves its twin here. A branch with a GitHub copy waits
    while GitHub has not answered (`prs()`, asked lazily, is None) or its PR is no longer `WIP:` (a /finish in
    flight). `found` is branches.empty()'s (reason, task); `reaped` collects (branch, reason,
    task) for the session note. Returns a note (dry: a line either way; else None when kept)."""
    import branches  # noqa: E402
    reason, task = found
    label = f"empty ({reason})"
    idle = now - branches.last_touch(repo, name, gitdir, b.tips)
    if idle < UNPUSHED_GRACE:
        left = int((UNPUSHED_GRACE - idle) // 86400) + 1
        return (f"  keep    {path.name} ({name}): {label} — removed after {UNPUSHED_GRACE // 86400} days "
                f"idle ({left} d left)") if dry else None
    # GitHub asked only now, when it matters
    held = branches.reap_guard(b, prs() if b.remote else None) or (branches.based_on(repo, name) if b.remote else None)
    if held:
        return f"  keep    {path.name} ({name}): {label}, but {held}" if dry else None
    note = drop(repo, path, name, gitdir, f"idle {int(idle // 86400)} d", dry, label, deadline=deadline)
    if dry or path.exists():
        return note  # dry, or kept by drop()'s guards, or its removal failed (a ⚠ note)
    ok, phrase = branches.archive(repo, b, f"empty: {reason}")
    if not ok:
        return f"⚠ {repo.name}: removed empty worktree {path.name}; {phrase}"
    if reaped is not None:
        reaped.append((phrase, reason, task))
        return None
    return note


def drop(repo, path, name, gitdir, proof, dry, label, unproved=None, deadline=float("inf"), left=False):
    """The guards every removal shares, then `git worktree remove`. `proof` None = kept with
    `unproved` as the reason. Returns a note (dry: a line either way; else None when kept). `left`: its
    session is known to run, but elsewhere (merged_tip's Pass.left)."""
    import merged_tip  # noqa: E402
    locked = (gitdir / "locked").exists()  # git would refuse, and a ⚠ at every start would say nothing new
    carries = carries_open(repo, name, gitdir, deadline) if proof and not locked else None
    kept = keepers(path) if proof and not locked and not carries else None
    torn = kept == [] and merged_tip.torn(gitdir)
    inside = merged_tip.process_in(path) if kept == [] and not torn else False  # last: it may cost a second
    if dry:
        why = (unproved if not proof else f"{label}, but git has it locked" if locked else
               f"{label}, but {carries} — bin/pr carried reads it here" if carries else
               f"{label}, but holds ignored {', '.join(kept[:3])}" if kept else
               f"{label}, but git could not list its ignored files" if kept is None else
               f"{label}, but its lock or prompt queue does not read" if torn else
               f"{label}, but a process stands in it" if inside else
               f"{label}, but its processes could not be read" if inside is None else
               f"{label}: {proof}")
        goes = proof and kept == [] and not torn and inside is False
        return f"  {'remove' if goes else 'keep':<7} {path.name} ({name}): {why}"
    if not proof or kept != [] or torn or inside is not False:
        return None
    # The pass read the sessions at its start; whoever came since keeps it (the landing review, 2026-12-22)
    live, now = live_sessions(), time.time()
    why = attended(path, gitdir, live, now)
    if why and not (left and why == RUNNING and not session_in(path, live) and not merged_tip.used(gitdir, now)):
        return None
    if merged_tip.torn(gitdir):   # attended() reads a torn lock as none
        return None
    if not keep_carries(repo, name, gitdir):
        return None
    # git looks for uncommitted files itself, by the config SEE_ALL overrides
    r = git(repo, "-c", "status.showUntrackedFiles=normal", "worktree", "remove", str(path))
    if r.returncode:
        return f"⚠ {repo.name}: could not remove {label} worktree {path.name}: {r.stderr.strip()[:160]}"
    return f"{repo.name}: removed {label} worktree {path.name} ({name}: {proof})"


def keep_carries(repo, name, gitdir):
    """Copy a worktree's carries record into the common dir's `carried` file before the worktree
    goes, so branches.py still says where a source's content went (carries_open). False when it
    could not be written: then the worktree stays."""
    import branches  # noqa: E402
    lines = branches.read_lines(gitdir / "claude" / branches.CARRIES_NAME)
    if not lines:
        return True
    record = branches.common_dir(repo) / "claude" / branches.CARRIED_NAME
    try:
        branches.free_carried(repo, record.parent.parent)  # sync() moved it already; a caller of drop() may not have
        have = set(branches.read_lines(record))
        new = [f"{name} {l.strip()}" for l in lines if f"{name} {l.strip()}" not in have]
        record.parent.mkdir(parents=True, exist_ok=True)
        with record.open("a") as f:
            f.writelines(l + "\n" for l in new)
        return True
    except OSError:
        return False


def free_carried_note(repo, gitdir):
    """branches.free_carried() for one repo's common dir, as the owner's line: the old stash folder
    moved aside once (TODO.md carried-old-folder's fix, 2026-11-24), or the reason it could not be."""
    import branches  # noqa: E402
    try:
        went = branches.free_carried(repo, gitdir)
    except OSError as exc:
        return [f"⚠ {repo.name}: .git/claude/{branches.CARRIED_NAME} is an old stash folder and could not be moved "
                f"aside ({exc}) — merged worktrees stay until it is"]
    if not went:
        return []
    return [f"{repo.name}: moved the old stash folder .git/claude/{branches.CARRIED_NAME} to "
            f".git/claude/{went.relative_to(gitdir / 'claude')}, contents kept — the carries record writes there again"]


def _wt_key(path: Path, gitdir: Optional[Path]) -> str:
    """Stable sort/cursor key for a linked worktree."""
    return gitdir.name if gitdir is not None else str(path)


def _ordered_worktrees(repo: Path, wts: list, dry: bool) -> Tuple[list, Path]:
    """Sort worktrees deterministically by `_wt_key`; in a live pass (`not dry`), rotate to start
    after the last worktree tended in `<common git dir>/claude/worktree-cursor`, wrapping round.
    `--worktrees` (dry) stays a whole walk from the beginning."""
    import branches  # noqa: E402
    ordered = sorted(wts, key=lambda item: _wt_key(item[0], item[2]))
    cursor_path = branches.common_dir(repo) / "claude" / TEND_CURSOR
    if dry or not ordered:
        return ordered, cursor_path
    try:
        cur = cursor_path.read_text().strip()
    except (OSError, UnicodeDecodeError):
        cur = ""
    if cur:
        idx = next((i for i, item in enumerate(ordered) if _wt_key(item[0], item[2]) > cur), 0)
        if idx:
            ordered = ordered[idx:] + ordered[:idx]
    return ordered, cursor_path


def _save_cursor(cursor_path: Path, last: Optional[str], timed_out: bool, eligible: bool) -> bool:
    """Persist the last worktree tended, or drop a stale cursor when no eligible worktrees remain."""
    try:
        if last is not None:
            write_atomic(cursor_path, last + "\n")
        elif not timed_out and not eligible:
            cursor_path.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _tend_unpushed(repo: Path, main: str, path: Path, name: str, gitdir: Path, now: float,
                   deadline: float, commits: bool, dry: bool, b: object, went: object,
                   hidden: Optional[str], timed: Optional[list]) -> Optional[str]:
    """The retry a clean worktree's UNPUSHED mark asks for; a note line or None. `hidden`: what git's config
    hides in it, which keeps the worktree, its mark and its idle clock, whatever is proved: only a D5
    commit's push is retried there, never a rescue's."""
    import branches  # noqa: E402
    keep = f"  {'keep':<7} {path.name} ({name}): {hidden}"
    mark = (gitdir / "claude" / UNPUSHED).read_text(errors="replace").strip()
    if hidden and mark.startswith(RESCUE_MARK):
        return keep if dry else None
    if branches.never_pushed(repo, name):
        if hidden:   # the caller judged no emptiness
            b = branches.Branch(name)
            b.local = git(path, "rev-parse", "HEAD").stdout.strip() or None
        tgt = branches.target(repo, main) if b and b.local else None
        proved = tgt and branches.prove(repo, b, tgt)
        if hidden and (proved or not b.local):
            return keep if dry else None
        # Proved, the mark stays until the worktree goes with it: unlinking it here moved the claude/ dir's mtime,
        # the idle clock remove_unpushed reads, and restarted the 7-day grace (the landing review, 2026-12-11).
        # A rescue push that missed: its holders, records and GitHub's answer may have changed since, so it is judged
        # again in full, never retried blind (the finish review, 2026-12-08); a push it still owes writes the mark
        # again, and a keep for a holder, a record or GitHub's word clears it. A D5 commit's miss (a dead session's
        # own work, no rescue mark) is retried as on main (the review, 2026-12-09).
        if proved or (b and b.local and mark.startswith(RESCUE_MARK)):
            return remove_unpushed(repo, main, path, name, gitdir, now, dry, deadline,
                                   commits=commits, went=went, timed=timed)
    if dry:
        owed = "a commit made at an earlier session start is not on origin yet"
        return f"{keep}; its push is retried: {owed}" if hidden else f"  {'push':<7} {path.name} ({name}): {owed}"
    if time.monotonic() >= deadline:
        if timed is not None:
            timed.append(True)
        return None
    return push_again(repo, main, path, name, gitdir)


def _tend_one(repo: Path, main: str, path: Path, name: str, gitdir: Path, now: float,
              deadline: float, commits: bool, gone: set, dry: bool,
              emptiness: object, asked: object, reaped: Optional[list],
              timed: Optional[list], tips: object) -> Optional[str]:
    """Tend one unattended claude/* worktree. Returns a note line or None."""
    import branches  # noqa: E402
    import common  # noqa: E402
    # Plain status says what to save. What only SEE_ALL shows is the owner's to keep here: it is never
    # committed, and it stops every removal below.
    look = ("--no-optional-locks", "status", "--porcelain", "-z")
    plain = git_paths(path, *look)
    seen = plain if plain.returncode or plain.stdout else git_paths(path, *look, *SEE_ALL)
    if seen.returncode:
        return None
    rels = dirty_paths(plain.stdout)
    files, unseen = len(rels), 0 if plain.stdout else len(dirty_paths(seen.stdout))
    hidden = f"{unseen} uncommitted, hidden by git config" if unseen else None
    went = common.moved(gitdir / "claude")

    def say(verb: str, why: str) -> str:
        return f"  {verb:<7} {path.name} ({name}): {why}"

    # Empty (docs/record/branch-reaping-2026-10-04.md): only for a clean worktree the /move marker
    # does not hand elsewhere — a moved branch may be growing on the other machine.
    b, found = (None, None) if files or hidden or went else emptiness(path, name)
    if went and (files or (gitdir / "claude" / UNPUSHED).exists()):
        # The /move marker: the branch goes on elsewhere — never committed or pushed here (a commit would fork the
        # branch from the one growing there). Visible files changed after the move are said at every start: nothing
        # else would carry them. Clean, it goes the way any other does below — but only once its tip proves, and a
        # tip the target rewrote rarely does (review, 2026-10-02: E3's return leg is the real cleanup).
        if dry:
            return say("keep", common.moved_line(went)
                       + (f" — {files} uncommitted left behind" if files else f" — {hidden}" if hidden else ""))
        if files:
            return (f"⚠ {repo.name}: {path.name} ({name}) {common.moved_line(went)}, "
                    f"but {files} file(s) changed here since — not committed; carry them over or drop them")
        return None
    if files and not commits:
        return say("keep", f"{files} uncommitted, but the repo is off the checkpoint workflow") if dry else None
    if files and recently_touched(path, rels, now):
        return say("keep", f"{files} uncommitted, changed within 2 h — someone may be at it") if dry else None
    if files:
        if dry:
            import checkpoint as cp  # noqa: E402
            stays = cp.kept_local(path, main, gitdir / "claude", name)[1]
            unsafe = plan_left(path, gitdir, push=not (stays or name in gone))[1]
            kept = " — kept local: merged on GitHub" if name in gone else ""
            return say("keep", unsafe) if unsafe else say("commit", f"{files} uncommitted, nobody in it{kept}")
        return commit_left(repo, main, path, name, gitdir, deadline, merged=name in gone)
    if commits and (gitdir / "claude" / UNPUSHED).exists() and name not in gone:
        return _tend_unpushed(repo, main, path, name, gitdir, now, deadline, commits, dry, b, went, hidden, timed)
    if hidden:
        return say("keep", f"{common.moved_line(went)} — {hidden}" if went else hidden) if dry else None
    if name in gone and not (found and found[0].startswith("seed")):
        return remove_merged(repo, main, path, name, gitdir, deadline, dry, tips)
    if found:
        return remove_empty(repo, main, path, name, gitdir, b, found, now, asked, dry, deadline, reaped)
    if branches.never_pushed(repo, name):
        return remove_unpushed(repo, main, path, name, gitdir, now, dry, deadline,
                               commits=commits, went=went, timed=timed)
    proof, unproved = tips.here(path, name, history=True)
    if proof:
        return drop(repo, path, name, gitdir, proof, dry, "merged", deadline=deadline)
    if dry:
        if went:
            return say("keep", common.moved_line(went))
        head = git(path, "rev-parse", "HEAD").stdout.strip()
        stopped = push_stopped(gitdir / "claude", name, head) if head else None
        if stopped:
            return say("keep", f"push rejected non-fast-forward; PR #{stopped['number']} is "
                       f"{stopped['state']} — not retried")
        return say("keep", f"clean, its branch is not gone on GitHub, {unproved}")
    return None


def kept_line(path: Path, name: str, gitdir: Path, why: str) -> str:
    """`--worktrees`' line for a worktree someone is in."""
    import common  # noqa: E402
    went = common.moved(gitdir / "claude") if path.is_dir() else None
    return f"  {'keep':<7} {path.name} ({name}): {why}" + (f" — {common.moved_line(went)}" if went else "")


def tend_worktrees(repo, main, cwd, dry=False, reaped=None, stats=None):
    """D5, then D4, for every claude/* worktree nobody is in. Returns notes. `dry`: act on
    nothing and return one line per worktree saying what would happen and why (a whole walk,
    ignoring and not updating the cursor). `reaped` collects empty branches archived here,
    `stats` (a dict) what the pass asked GitHub for a pull request's history (merged_tip.summary)."""
    import branches  # noqa: E402
    import common  # noqa: E402 — the /move marker's reader
    deadline = time.monotonic() + (TEND_DRY_BUDGET if dry else TEND_BUDGET)
    now, live, here = time.time(), live_sessions(), Path(cwd) if cwd else None
    commits = checkpointing(repo)
    tgt, prs = branches.target(repo, main), []

    def emptiness(path, name):
        b = branches.Branch(name)
        b.local = git(path, "rev-parse", "HEAD").stdout.strip() or None
        b.remote = branches.out(repo, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{name}") or None
        return b, (branches.empty(repo, b, tgt, worktree=path) if b.local and tgt else None)

    def asked():  # one GET of the open PRs per pass, only once a branch with a GitHub copy needs it
        if not prs:
            prs.append(branches.open_prs(repo, strict=True) if time.monotonic() < deadline else None)
        return prs[0]

    tracks = git(repo, "for-each-ref", "--format=%(refname:short) %(upstream:track)", "refs/heads/claude/")
    gone = {l.partition(" ")[0] for l in tracks.stdout.splitlines() if l.partition(" ")[2].strip() == "[gone]"}
    notes = []
    wts, cursor_path = _ordered_worktrees(repo, branches.worktrees(repo)[1:], dry)
    import merged_tip  # noqa: E402
    tips = merged_tip.Pass(repo, main, [n for _, n, _ in wts if n], deadline, gone)
    last, timed_out, eligible = None, False, False
    try:
        for path, name, gitdir in wts:
            if not name or not name.startswith("claude/") or name.endswith("-raw") or gitdir is None:
                continue
            eligible, key = True, _wt_key(path, gitdir)
            why = ("missing on disk" if not path.is_dir() else "the session opens in it"
                   if here and inside(here, path) else attended(path, gitdir, live, now))
            left = why == RUNNING and not session_in(path, live)  # its session runs elsewhere: judged below
            if why and not left:
                if dry:
                    notes.append(kept_line(path, name, gitdir, why))
                else:
                    last = key
                continue
            if time.monotonic() > deadline:
                notes.append(f"{repo.name}: worktree pass out of time at {path.name}; "
                             + ("the rest unchecked" if dry else "the rest next start"))
                timed_out = True
                break
            timed = []
            in_worktree = True
            try:
                if left:
                    proof, kept = tips.left(path, name, gitdir, now)
                    notes.append(drop(repo, path, name, gitdir, proof, dry, "merged", deadline=deadline, left=True)
                                 if proof else kept_line(path, name, gitdir, f"{why} ({kept})") if dry else None)
                else:
                    notes.append(_tend_one(repo, main, path, name, gitdir, now, deadline, commits,
                                           gone, dry, emptiness, asked, reaped, timed, tips))
                in_worktree = False
            finally:
                if in_worktree and not dry and last is None:
                    last = key
            if not dry and (timed or tips.late):
                notes.append(f"{repo.name}: worktree pass out of time at {path.name}; the rest next start")
                timed_out = True
                if last is None:
                    last = key
                break
            last = key
    finally:
        if not dry:
            _save_cursor(cursor_path, last, timed_out, eligible)
    if stats is not None:
        stats.update(tips.stats)
    return [n for n in notes if n]


QUEUE_HOLD_TIMEOUT = 15   # seconds for dispatch's queue, asked only once an empty branch is past its clock


def queue_holder(repo):
    """held(branch) -> why dispatch's queue holds BRANCH, or None: wharf-runs' queue_holds, one read per repo a
    start tends, made only at its first question. A seed `dispatch --ship` (or a typed --after) queued waits there for days with
    no worktree and no PR, and reaping it deleted the step the queue would fire (ship-queue's fifth landing review).
    The readers' rule: a queue that gives no answer, or a reader that will not load, holds; no dispatch-queue at all
    holds nothing, as before the queue. SYNC_DISPATCH_QUEUE is the tests' stand-in."""
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB") and not os.environ.get("SYNC_DISPATCH_QUEUE"):
        # no GitHub, so no fleet queue to ask: reap_guard keeps every pushed branch then (open_prs is None), and a
        # queued seed is pushed; only an unpushed branch, which no queue entry can hold, reaps as before the queue
        return lambda name: None
    try:
        import common  # noqa: E402 — lazily, as everywhere here
        dq = os.environ.get("SYNC_DISPATCH_QUEUE") or common.tool("dispatch-queue")
        if not dq:
            return lambda name: None
        qh = common.load_source("queue_holds", str(common.tool("queue_holds.py")))
        h = qh.Holds(dq, timeout=QUEUE_HOLD_TIMEOUT)
        return lambda name: h.why(repo, name)
    except Exception:  # noqa: BLE001  # cq: broad-except an unloadable reader holds every branch
        return lambda name: "dispatch's queue reader did not load: a queued step counts as there"


def reap_candidates(branches, maybe, pending, now, held=None):
    """(branch, reason, task, group) that report(act) may archive besides the launched ones
    (docs/record/branch-reaping-2026-10-04.md E2, E8): empty branches — a seed nobody started after
    SEED_TTL, the rest after REAP_AFTER idle — and C1-superseded ones after REAP_AFTER. Never one
    a worktree holds (tend_worktrees has those), a fresh lock, or a carries pointer names, nor an empty
    one HELD (queue_holder's) names: its step waits in dispatch's queue."""
    found = []
    for group in (pending, maybe):
        for b in group:
            # touched 0 is "the clock was not read", never "idle since 1970" (review, 2026-10-04)
            if b.worktree is not None or b.live or b.carried or not b.checked or not b.touched:
                continue
            if group is pending and b.empty:
                reason, task, ttl, clock = branches.reap_reason(b)
                if now - clock >= ttl and not (held and held(b.name)):
                    found.append((b, reason, task, group))
            elif group is maybe and b.superseded and now - b.touched >= branches.REAP_AFTER:
                found.append((b, b.superseded, "", group))
    return found


AUTOFINISHED_SHOWN = 6  # ended runs named per start; the rest are in `bin/repos --branches`
SETTLE_MAX = 12  # stopped landings asked of GitHub per pass, newest stop first
SETTLE_BUDGET = 10  # seconds for those questions


def settle_landed(repo, main):
    """Append `<now> launched <branch> #N` to the repo's autofinished for each landing whose last line
    there is `stopped`, `died` or `never-started` and whose pull request into main merged after it:
    a stop that landed later by another road (a typed /finish, the other Mac) leaves the branch's
    head on the Mac it stopped on, and helm's stalls raised it for good (83 such on 2026-10-31, the
    lines written by hand then; issue [arm-yard]). Sync is the one writer, once: the line makes the
    branch's last entry a launch. Only a branch whose GitHub copy the fetch pruned is asked (the
    repos delete a branch on merge), so an open stop costs no request. Returns the branch names."""
    import common  # noqa: E402
    import datetime
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return []
    cdir = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    last = {}
    for e in common.autofinished(cdir):
        last[e["branch"]] = e
    heads = set(git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/claude/", "refs/remotes/origin/claude/").stdout.split())
    stops = sorted((e for b, e in last.items() if e["outcome"] in ("stopped", "died", "never-started")
                    and f"refs/heads/{b}" in heads and f"refs/remotes/origin/{b}" not in heads),
                   key=lambda e: e["ts"], reverse=True)[:SETTLE_MAX]
    if not stops:
        return []
    slug = common.repo_slug(git(repo, "remote", "get-url", "origin").stdout.strip())
    tok = common.token() if slug else None
    if not tok:
        return []
    deadline, lines = time.monotonic() + SETTLE_BUDGET, []
    for e in stops:
        if time.monotonic() > deadline:
            break
        pr = common.landed_pr(slug, e["branch"], tok=tok, base=main)
        if not pr or not merged_after(pr.get("merged_at"), e["ts"]):
            continue
        now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")   # autofinish-run's stamp
        lines.append((e["branch"], f"{now} launched {e['branch']} #{pr['number']}"))
    if lines:
        with open(cdir / "claude" / common.AUTOFINISHED, "a", encoding="utf-8") as f:
            f.write("".join(l + "\n" for _, l in lines))
    return [b for b, _ in lines]


def merged_after(merged_at, ts):
    """GitHub's merged_at (`…Z`) is later than an autofinished stamp (local, with its offset)."""
    import datetime
    try:
        m = datetime.datetime.fromisoformat((merged_at or "").replace("Z", "+00:00"))
        return m > datetime.datetime.fromisoformat(ts)
    except (ValueError, TypeError):   # TypeError: a stamp with no offset (aware against naive)
        return False


def autofinished_line(repo, act):
    """The repo's autofinish runs that ended since the last start said them — the lines E1's
    runner appends to <common git dir>/claude/autofinished (bin/autofinish's header) — as one
    line, or None. Each is said once: `act` (a session start) records how many were said; the
    read-only --report shows the unsaid ones and records nothing. Design section 7: "the next
    session start in that repo says it once"."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import common  # noqa: E402 — lazily, like branches: a fault here costs only this line
    cdir = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    ended = common.autofinished(cdir)
    said_path = cdir / "claude" / (common.AUTOFINISHED + ".said")
    try:
        said = int(said_path.read_text().strip() or 0)
    except (OSError, ValueError):
        said = 0
    if said > len(ended):
        said = 0  # the file was cut short: what it holds now is new
    new = ended[said:]
    if act and new:
        said_path.write_text(f"{len(ended)}\n")
    if not new:
        return None
    shown = new[-AUTOFINISHED_SHOWN:]
    more = f" (+{len(new) - len(shown)} more: bin/repos --branches)" if len(new) > len(shown) else ""
    return f"🤖 {Path(repo).name} autofinish: " + " · ".join(common.autofinished_phrase(e) for e in shown) + more


def report(repo, main=None, act=False, reaped=None):
    """(note for the owner, context for the model) about the repo's idle branches, or (None, None).
    With `act` (the session start, never --report), launched branches nothing holds are archived,
    then empty and superseded ones past their idle time (reap_candidates; each with a GitHub
    copy only once GitHub said its PR is `WIP:` or absent), and old archives pruned. `reaped`
    holds what tend_worktrees already reaped, for the same note. Any failure is one line for
    the owner and never a lost session start. The PR lookup is skipped when nothing is idle, so a
    quiet repo costs no network. The runs autofinish ended since the last start come first
    (autofinished_line), for both readers."""
    try:
        af = autofinished_line(repo, act)
    except Exception as exc:
        af = f"⚠ autofinish lines for {Path(repo).name} failed: {exc}"
    user, model = _report(repo, main, act, reaped)
    if not af:
        return user, model
    return "\n".join(x for x in (af, user) if x), "\n".join(x for x in (af, model) if x)


def _report(repo, main, act, reaped):
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import branches  # noqa: E402 — lazily: a fault here must not reach the fast-forward
        main = main or main_branch(repo)
        deadline = time.monotonic() + REPORT_BUDGET
        done, maybe, pending = branches.survey(repo, main, deadline=deadline, reaping=act)
        archived, pruned, failed, reaped, gone_super = [], 0, [], list(reaped or []), []
        prs = None
        if (maybe or pending) and time.monotonic() < deadline:
            prs = branches.open_prs(repo, strict=True)
            for b in maybe + pending:
                b.pr = (prs or {}).get(b.name)
        if pending and time.monotonic() < deadline:  # E14: what the PR lookup left of the budget
            branches.add_reviews(repo, pending, main, deadline=deadline)
        if act:
            for b in [b for b in done if b.worktree is None and not b.live]:
                ok, phrase = branches.archive(repo, b, f"launched: {b.proof}")
                if ok is None:
                    continue  # an open PR is based on it, or GitHub did not say: quietly, looked at again next start
                (archived if ok else failed).append(phrase)
                if ok:
                    done.remove(b)
            held = None
            for b, reason, task, group in reap_candidates(branches, maybe, pending, time.time()):
                if branches.reap_guard(b, prs):
                    continue  # offline, or a /finish in flight: the next start looks again, quietly
                if group is pending:
                    # the queue is asked only now, for an empty branch nothing else keeps (offline asks nothing: a
                    # slow queue read never stalls a start whose GitHub did not answer; the build review's round 2)
                    held = held or queue_holder(repo)
                    if held(b.name):
                        continue
                why = reason if reason.startswith("superseded") else f"empty: {reason}"
                ok, phrase = branches.archive(repo, b, why)
                if ok is None:
                    continue
                if not ok:
                    failed.append(phrase)
                    continue
                group.remove(b)
                if group is maybe:
                    gone_super.append(phrase)
                else:
                    reaped.append((phrase, reason, task))
            pruned = branches.prune_archive(repo)
        user, model = branches.session_note(repo, done, maybe, pending, archived=archived, pruned=pruned,
                                            reaped=reaped, superseded_=gone_super)
        if failed:
            user = (user or f"🌿 {Path(repo).name}:") + "\n   ⚠ " + "; ".join(failed)
        return user, model
    except Exception as exc:
        return f"⚠ branch report for {Path(repo).name} failed: {exc}", None


def forge_of(repo, main=None):
    """The repo's forge (common.forge): `none` keeps sync from fetching an origin the repo said it does
    not use. A fault reads `github`, today's path (fetch as before)."""
    try:
        import common  # noqa: E402 — lazily, as everywhere here
        return common.forge(repo, main or main_branch(repo))
    except Exception:  # noqa: BLE001  # cq: broad-except a fault reads github
        return "github"


def ff_main(repo, main, name, behind):
    """The primary's fast-forward to origin's main once nothing gated holds it: one tip read for every step, the
    in_place blockers, the settle and its give-back (ff_settle_in_place). The notes it says."""
    notes = []
    # one tip for every step: a fetch landing meanwhile (health's, another worktree's) moves
    # origin/<main>, and a give-back judged against a newer ref would skip what was staged (the
    # landing review's fourth round)
    tip = ((git(repo, "rev-parse", "-q", "--verify", f"origin/{main}^{{commit}}").stdout or "").strip()
           or f"origin/{main}")
    try:
        blockers = ff_in_place_blockers(repo, tip)
    except (subprocess.SubprocessError, OSError, ValueError):
        blockers = None   # could not judge: the merge keeps every ignored file
    landed, moved = [], None
    try:
        if not blockers:   # staged only right before a merge that may go through
            try:
                landed = ff_settle_in_place(repo, tip)
            except (subprocess.SubprocessError, OSError, ValueError):
                landed = []   # its record keeps what it staged; the finally below gives it back
            moved = git_paths(repo, "-c", "core.quotePath=false", "merge", "-q", "--ff-only",
                              *ff_keep_ignored(blockers), tip, env=dict(os.environ, LC_ALL="C"))
    finally:
        try:
            if moved is not None and moved.returncode == 0:
                ff_settle_forget(repo)
            elif not blockers:
                ff_unsettle_in_place(repo, tip, landed)
        except (subprocess.SubprocessError, OSError, ValueError):
            pass   # the record stays, and the next pass gives the staging back
    kept = blockers or (ignored_in_the_way(moved.stderr) if moved.returncode else [])
    if moved is not None and moved.returncode == 0:
        notes.append(f"{name}: main +{behind} from origin")
        if landed:
            notes.append(f"{name}: took in {', '.join(landed[:5])}{' …' if len(landed) > 5 else ''} — "
                         "this checkout held origin's main's very bytes")
    elif kept:
        notes.append(f"{name}: main could not fast-forward to origin — origin's main tracks "
                     f"{', '.join(kept[:5])}{' …' if len(kept) > 5 else ''}, which this checkout "
                     f"holds untracked or git-ignored: move each aside (or land it), then it moves")
    else:
        notes.append(f"{name}: main could not fast-forward to origin")
    return notes


def sync(repo, cwd=None):
    """One repo. Returns (notes for the owner, notes for the model), each possibly empty. `cwd` is
    where the session opens: a worktree it is in is never tended."""
    name = repo.name
    if git(repo, "remote", "get-url", "origin").returncode:
        return [], []
    gitdir = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    marker = gitdir / "claude" / "synced"
    if marker.exists() and time.time() - marker.stat().st_mtime < SYNC_EVERY:
        return [], []
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    if any((gitdir / m).exists() for m in BUSY):
        return [], []
    if forge_of(repo) == "none":
        return [], []  # the repo says it has no remote to use (github-optional S3): as with no origin
    try:
        if git(repo, "fetch", "-q", "--prune", "origin", timeout=40).returncode:
            return [], []  # offline: nothing to report, try again in SYNC_EVERY
    except subprocess.TimeoutExpired:
        return [], []
    notes, reaped = [], []
    main = main_branch(repo)
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        notes += free_carried_note(repo, gitdir)  # before the pass: keep_carries writes the record
        notes += tend_worktrees(repo, main, cwd, reaped=reaped)
    except Exception as exc:  # the fast-forward below must still happen
        notes.append(f"⚠ {name}: the worktree pass failed: {exc}")
    pruned = prune_gone(repo)
    if pruned:
        notes.append(f"{name}: archived merged {', '.join(pruned)} (kept 7 days)")
    head = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    counts = git(repo, "rev-list", "--left-right", "--count", f"{main}...origin/{main}")
    if head == main and not counts.returncode:
        ahead, behind = (int(x) for x in counts.stdout.split())
        if behind and not ahead:
            try:  # answers typed here that a launched branch carried (hooks/carried.py)
                import carried  # noqa: E402 — lazily, and a fault in it never costs the fast-forward
                settled = carried.settle(repo, f"origin/{main}", whole=True)
                if settled:
                    notes.append(f"{name}: discarded the primary's copy of {', '.join(settled)} — "
                                 "main carries it, line for line or recorded verbatim (copy in .git/claude/carried-stash/)")
            except Exception as exc:
                notes.append(f"⚠ {name}: the carried-answers check failed: {exc}")
            if gated_dirt(repo):
                notes.append(f"{name}: main is {behind} behind origin, left alone — the tree is dirty")
            else:
                notes.extend(ff_main(repo, main, name, behind))
        elif ahead and not behind:
            notes.append(f"{name}: main has {ahead} commit{'s' if ahead != 1 else ''} origin lacks — push it")
        elif ahead and behind:
            notes.append(f"{name}: main diverged from origin ({ahead} here, {behind} there) — resolve by hand")
    elif not head:
        notes.append(pinned_note(repo, name))
    try:  # before report(): its autofinished line then says each one launched
        settle_landed(repo, main)
    except Exception as exc:
        notes.append(f"⚠ {name}: settling landed stops failed: {exc}")
    for_model = list(notes)
    user_note, model_note = report(repo, main, act=True, reaped=reaped)
    if user_note:
        notes.append(user_note)
    if model_note:
        for_model.append(model_note)
    return notes, for_model


def pinned_note(repo, name):
    """A detached primary is never fast-forwarded: say so, naming lighthouse's hookwatch pin when its
    state (read as text: no core) names this checkout (autofinish-exclude landing review, finding 14)."""
    cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
    try:
        pin = json.loads((cfg / "lighthouse" / "hookwatch.json").read_text()).get("pinned")
    except (OSError, ValueError, AttributeError):
        pin = None
    if isinstance(pin, dict) and pin.get("root") and Path(pin["root"]).resolve() == Path(repo).resolve():
        return (f"⚠ {name}: pinned by hookwatch at {str(pin.get('to'))[:12]} ({pin.get('why') or 'a hook fault'})"
                f"{'; revert PR ' + str(pin['pr']) if pin.get('pr') else ''} — main is not fast-forwarded until "
                f"the pin ends (by itself once origin/main carries a fix, or `hookwatch unpin`)")
    return f"⚠ {name}: the primary is on a detached HEAD — main is not fast-forwarded until it is checked out again"


def exclude(repo, line):
    """Add the line to the repo's info/exclude (shared by every worktree) once. True when git
    then ignores the file: a `!` rule in a .gitignore beats info/exclude (gitignore(5)), and an
    unignored file would dirty `main` and stop its fast-forward."""
    gitdir = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    path = gitdir / "info" / "exclude"
    text = path.read_text() if path.exists() else ""
    if line not in text.splitlines():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + ("" if not text or text.endswith("\n") else "\n") + line + "\n")
    return git(repo, "check-ignore", "-q", line.lstrip("/")).returncode == 0


def write_atomic(path, text):
    """Replace the file in one step: a reader (VS Code, the home repo's workspace script, which
    rebuilds from nothing on a JSON error) never sees it half-written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            if path.exists():
                os.fchmod(f.fileno(), path.stat().st_mode & 0o777)  # the mode it had
            f.write(text)
        os.replace(tmp, path)
    except (OSError, ValueError):
        tmp.unlink(missing_ok=True)  # untracked, it would hold main
        raise


LOCK_KEY = "git.branchProtection"
LOCK_DATED = re.compile(r"claude/[\w.-]+/\d{4}-\d\d-\d\d-[^\s*?\[\]{}()!]+")  # a launched branch's shape, never a glob


class LockNames(NamedTuple):
    """Which entries are the hook's: the names its record holds and, where it wrote a window file (`dated`), any
    name of a launched branch's shape, as it judged them itself. Every other entry is the owner's."""
    recorded: Set[str]
    dated: bool

    def holds(self, name: object) -> bool:
        return isinstance(name, str) and (name in self.recorded or self.dated and bool(LOCK_DATED.fullmatch(name)))

    def in_text(self, raw: bytes) -> bool:
        """Whether a file that does not parse holds the key and one of them, as quoted strings in its text."""
        text = raw.decode("utf-8", "replace")
        return f'"{LOCK_KEY}"' in text and (
            any(json.dumps(n, ensure_ascii=False) in text for n in self.recorded)
            or self.dated and bool(re.search(f'"{LOCK_DATED.pattern}"', text)))


def _strip_locks(settings: dict, ours: LockNames) -> bool:
    """Remove hook-owned entries from settings['git.branchProtection']; whether it changed."""
    raw = settings.get(LOCK_KEY)
    if isinstance(raw, str):
        if ours.holds(raw):
            settings.pop(LOCK_KEY, None)
            return True
        return False
    if isinstance(raw, list):
        kept = [x for x in raw if not ours.holds(x)]
        if kept == raw:
            return False
        if kept:
            settings[LOCK_KEY] = kept
        else:
            settings.pop(LOCK_KEY, None)
        return True
    return False


def _load_indicator_record(record: Path) -> Tuple[dict, set, Optional[str]]:
    """Read `<git dir>/claude/worktree-states` when present, failing closed on links or bad data."""
    if not os.path.lexists(record):
        return {}, set(), None
    if record.is_symlink():
        return {}, set(), "worktree-states is a link — left untouched"
    if not record.is_file():
        return {}, set(), "worktree-states is not a regular file — left untouched"
    try:
        parsed = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        return {}, set(), f"worktree-states cannot be read ({getattr(e, 'strerror', None) or e}) — left untouched"
    if not isinstance(parsed, dict):
        return {}, set(), "worktree-states is not a JSON object — left untouched"
    raw_names = parsed.get("names")
    if raw_names is not None and (not isinstance(raw_names, list) or not all(isinstance(x, str) for x in raw_names)):
        return {}, set(), "worktree-states has a non-list names field — left untouched"
    return parsed, set(raw_names or ()), None


def _clean_lock_file(path: Path, label: str, ours: LockNames, nested: bool,
                     remove_empty: bool) -> Tuple[Optional[str], Optional[str]]:
    """Strip hook-owned `git.branchProtection` from one untracked JSON file: (cleaned_msg, error_msg)."""
    try:
        raw = path.read_bytes()
    except OSError as e:
        return None, f"{label}: cannot be read ({getattr(e, 'strerror', None) or e}) — left untouched"
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        if ours.in_text(raw):
            return None, f"{label}: is not plain JSON (comments?) and names a launched branch — left untouched"
        return None, None
    target = data.get("settings") if nested else data
    if nested and "settings" in data and not isinstance(target, dict):
        if ours.in_text(raw):
            return None, f"{label}: settings is not a JSON object — left untouched"
        return None, None
    changed = isinstance(target, dict) and _strip_locks(target, ours)
    drop = not nested and not data and remove_empty
    try:
        if (changed or drop) and path.read_bytes() != raw:
            return None, f"{label}: changed while this ran — left untouched, run it again"
        if drop:
            path.unlink(missing_ok=True)
            return f"{path} (removed)", None
        if changed:
            write_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            return str(path), None
    except (OSError, ValueError, RecursionError) as e:
        return None, f"{label}: not written ({getattr(e, 'strerror', None) or e})"
    return None, None


def _hidden_settings(repo: Path) -> List[Path]:
    """Every worktree's untracked .vscode/settings.json: info/exclude is shared by all of them. OSError when git
    does not answer for one."""
    listed = git(repo, "worktree", "list", "--porcelain", "-z")
    if listed.returncode:
        raise OSError("git worktree list failed")
    found = []
    for tree in (x[len("worktree "):] for x in listed.stdout.split("\0") if x.startswith("worktree ")):
        path = Path(tree) / ".vscode" / "settings.json"
        if os.path.lexists(path):
            rc = git(tree, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", ".vscode/settings.json").returncode
            if rc == 1:
                found.append(path)
            elif rc:
                raise OSError(f"git ls-files failed in {tree}")
    return found


def _unhide_folder(repo: Path, common_dir: Path, recorded: bool) -> Tuple[Optional[str], Optional[str]]:
    """Take the hook's `/.vscode/settings.json` out of info/exclude: (done, warning). The line stays, named, where an
    untracked file is still hidden by it (shown, it would hold main, or be committed from a worktree), where
    no record says the hook was here, and in a linked file."""
    path = common_dir / "info" / "exclude"
    line = "/.vscode/settings.json"
    if not path.is_file():
        return None, None
    rows = path.read_text(encoding="utf-8").split("\n")
    if line not in rows:
        return None, None
    if path.is_symlink():
        return None, f"{path} is a link — its line {line} left in place"
    hidden = _hidden_settings(repo)
    if hidden:
        return None, (f"{', '.join(map(str, hidden))} stays hidden by {path}: git overwrites it unsaid once main tracks"
                      f" that path; keep a copy, or take the line {line} out")
    if not recorded:
        return None, f"{path} holds {line}, and no record says the hook wrote it — left in place"
    write_atomic(path, "\n".join(r for r in rows if r != line))
    return f"{line} out of {path}", None


def _same_file(recorded: object, path: Path) -> bool:
    """Whether a recorded path names PATH, however its folder was spelt; the file itself may be a link."""
    if not isinstance(recorded, str) or not recorded:
        return False
    rec = Path(recorded)
    return rec.name == path.name and rec.parent.resolve() == path.parent.resolve()


def clear_indicator(repo: Path) -> Tuple[List[str], bool, List[str], bool]:
    """_clear_indicator under the lock every indicator run held: one started before the change reached this
    checkout may still be writing."""
    import fcntl  # noqa: E402 — POSIX only, as every machine running these hooks is
    common_dir = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    if not common_dir:
        raise OSError(f"{repo}: git names no git dir")
    claude = Path(common_dir) / "claude"
    if not claude.is_dir():
        return _clear_indicator(repo, Path(common_dir))
    with open(claude / "worktree-states.lock", "a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return [], False, ["an indicator run from before the change is still writing — run this again in a minute"], True
        return _clear_indicator(repo, Path(common_dir))


def _clear_indicator(repo: Path, common_dir: Path) -> Tuple[List[str], bool, List[str], bool]:
    """One-time cleanup for the retired landed indicator (`sync.py --indicator off [<repo>]`,
    docs/record/landed-indicator-2026-09-29.md): strip hook `git.branchProtection` entries,
    keeping owner entries, and delete `<common git dir>/claude/worktree-states`."""
    claude = common_dir / "claude"
    prev, names, rec_err = _load_indicator_record(claude / "worktree-states")
    if rec_err:
        return [], False, [rec_err], True
    cleaned, warnings, failed = [], [], False
    prob = str(prev.get("problem") or "")

    def add(done: Optional[str], err: Optional[str]) -> None:
        nonlocal failed
        if done:
            cleaned.append(done)
        if err:
            warnings.append(err)
            failed = True

    ws = repo / f"{repo.name}.code-workspace"
    ws_rec = _same_file(prev.get("file"), ws) or ws.name in prob
    ws_plain = ws.is_file() and not ws.is_symlink()
    rc_ls = git(repo, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", ws.name).returncode if ws_plain else 1
    rc_ig = git(repo, "check-ignore", "-q", "--", ws.name).returncode if ws_plain and rc_ls == 1 else 1
    own_window = ws_plain and rc_ls == 1 and rc_ig == 0  # the only window file the hook wrote
    ours = LockNames(names, ws_rec or own_window)
    if ws.is_symlink():
        if ws_rec:
            add(None, f"{ws.name} is a link — left untouched")
    elif ws_plain:
        if rc_ls == 0:
            if ws_rec:
                warnings.append(f"{ws.name} is tracked — left untouched")
        elif rc_ls != 1:
            add(None, f"{ws.name}: git ls-files failed (exit {rc_ls}) — left untouched")
        else:
            if rc_ig == 0:
                add(*_clean_lock_file(ws, ws.name, ours, True, False))
            elif rc_ig == 1:
                if ws_rec:
                    add(None, f"{ws.name} is not ignored by git — left untouched")
            else:
                add(None, f"{ws.name}: git check-ignore failed (exit {rc_ig}) — left untouched")

    folder = repo / ".vscode" / "settings.json"
    in_folder = _same_file(prev.get("folder"), folder)
    in_rec = (in_folder or _same_file(prev.get("file"), folder)
              or ".vscode/settings.json" in prob or (prev.get("file") is None and bool(names)))
    if folder.parent.is_symlink() or folder.is_symlink():
        if in_rec:
            add(None, ".vscode/settings.json is a link — left untouched")
    elif folder.is_file():
        rc_ls = git(repo, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", ".vscode/settings.json").returncode
        if rc_ls == 0:
            if in_rec:
                warnings.append(".vscode/settings.json is tracked — left untouched")
        elif rc_ls != 1:
            add(None, f".vscode/settings.json: git ls-files failed (exit {rc_ls}) — left untouched")
        else:
            add(*_clean_lock_file(folder, ".vscode/settings.json", ours, False,
                                  bool(prev.get("created")) or in_folder or own_window and bool(prev)))

    warnings.extend(f"{p} is a copy of settings once in .vscode/settings.json — yours to keep or delete"
                    for p in sorted(claude.glob("folder-settings*.json")))
    if not failed:
        try:
            done, hidden = _unhide_folder(repo, common_dir, bool(prev))
            if hidden:
                warnings.append(hidden)
            add(done, None)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            add(None, f"info/exclude: not cleaned ({getattr(e, 'strerror', None) or e})")
    removed_state = False
    if not failed:
        for name in ("worktree-states", "worktree-states.said", "worktree-states.lock", "folder-settings.lock"):
            p = claude / name
            if os.path.lexists(p):
                try:
                    p.unlink(missing_ok=True)
                    removed_state = removed_state or name == "worktree-states"
                except OSError as e:
                    add(None, f"{name}: not removed ({getattr(e, 'strerror', None) or e})")
    return cleaned, removed_state, warnings, failed


SCOPE_FILES = "scope-files"   # per repo (common git dir): what the last detached `scopes write` there refused
# REGATTA_SCOPE_FILES: unset or empty runs the step detached; `off` (or any value but `inline`) skips it (a suite whose config copies the live registry link:
# the knowledge layer's hook suite), `inline` runs it in place (this module's tests read its record)
SCOPE_FILES_ENV = "REGATTA_SCOPE_FILES"
SCOPES_NOT_RUN = 3   # `scopes write --from`'s exit when another write held its lock past its wait


def scope_files_record(repo):
    """Where `repo`'s scope-files record lives: its own git dir, so what a run there refused is said
    only in that repo's sessions — a confidential scope's refusal never reaches an open session's
    start (the /finish review, 2026-11-01). None outside git."""
    d = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    return Path(d) / "claude" / SCOPE_FILES if d else None


def spawn_scope_files(repo):
    """`bin/scopes write --from REPO` in a detached child: every scope has its VS Code workspace and
    it follows the registry — a scope added to repos.json gets its file at the next start on each
    Mac, with nobody running `write` by hand (the owner, 2026-10-31: "make sure every new scope
    created, as well as the existing ones, have a VS workspace of their own"; one scope's had
    missed three repos). Detached: its `code --status` reading can take 30 s."""
    mode = os.environ.get(SCOPE_FILES_ENV, "")
    if mode not in ("", "inline") or repo is None:
        return   # `off`, and any value it cannot read (`0`, `no`, a typo): the safe side is no write
    try:
        import common  # noqa: E402
        no_registry = common.repos_json() is None
    except Exception:   # a missing core: the run's own ✗ line says so
        no_registry = False
    if no_registry:
        return   # no registry on this host (the public twin's users): nothing to write, nothing to say;
        #          a link whose target is gone is returned, so its ✗ line stays (the second finish review)
    if mode == "inline":
        scope_files(repo)
        return
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--scope-files-run", str(repo)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def scope_files(repo):
    """Run the write; keep its ✗ and ⚠ lines (an open window refused, a bad registry) for the next
    start in this repo. A run that fails without one (a torn registry, a missing core, a crash) is a
    ✗ line of its own: never an empty record, which would read as clean and drop a line not yet said."""
    record = scope_files_record(repo)
    if record is None:
        return
    tool = Path(__file__).resolve().parent.parent / "bin" / "scopes"
    try:
        r = subprocess.run([sys.executable, str(tool), "write", "--from", str(repo)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == SCOPES_NOT_RUN:
            return   # another write held the lock throughout: nothing judged, the record stands
        out = (r.stdout + r.stderr).splitlines()
        bad = [l for l in out if l.startswith(("✗", "⚠"))]
        if r.returncode != 0 and not bad:
            bad = [f"✗ bin/scopes write exited {r.returncode}: {(out or ['no output'])[-1]}"]
    except Exception as exc:
        bad = [f"✗ bin/scopes write: {exc}"]
    was, said = (f.read_text() if f.exists() else "" for f in (record, record.with_name(SCOPE_FILES + ".said")))
    # a ⚠ is printed by the one run that did the thing: kept until a start has said it, where two came close together
    bad = [l for l in was.splitlines() if l.startswith("⚠") and l not in said.splitlines() and l not in bad] + bad
    text = "".join(l + "\n" for l in bad)
    if was != text:
        record.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(record, text)


def scope_files_notes(repo):
    """What the last scope-files run in `repo` refused, once per distinct set of lines."""
    record = scope_files_record(repo) if repo is not None else None
    if record is None:
        return []
    said = record.with_name(SCOPE_FILES + ".said")
    text = record.read_text() if record.exists() else ""
    if text == (said.read_text() if said.exists() else ""):
        return []
    write_atomic(said, text)
    return [f"scope workspaces: {l}" for l in text.splitlines()]


DRIVE_LIMITS_ENV = "REGATTA_DRIVE_LIMITS"   # unset or empty: detached; `inline` in place; anything else skips it


def drive_limits_notes():
    """lighthouse's `drive-limits note` (fast, offline): what the last `ensure` on this host could not
    verify, said once per change. The note names established repos (and counts unverified folders),
    never what they hold (names-open S19), so every session's start may carry it."""
    if os.environ.get(DRIVE_LIMITS_ENV, "") not in ("", "inline"):
        return []
    if os.environ.get("CLAUDE_UNATTENDED") or os.environ.get("REGATTA_UNATTENDED"):
        return []   # said once per host: a dispatched run nobody reads would take it (its landing review)
    try:
        import common  # noqa: E402
        tool = common.tool("drive-limits")
    except Exception:
        return []
    if tool is None:
        return []   # lighthouse not installed: nothing publishes, nothing to say
    try:
        r = subprocess.run([sys.executable, str(tool), "note"], capture_output=True, text=True, timeout=10)
    except Exception:
        return []
    return [l for l in r.stdout.splitlines() if l.strip()]


def spawn_drive_limits():
    """lighthouse's `drive-limits ensure` in a detached child (the owner, 2026-11-20): each confidential
    repo's folder in the data share on Drive is limited to the drive's Managers (none is made: its first
    publish does) once the registry this start just fast-forwarded names one this host has not verified. Quiet and offline
    when all is verified or the host publishes nothing to Drive; its note waits for the next start."""
    mode = os.environ.get(DRIVE_LIMITS_ENV, "")
    if mode not in ("", "inline"):
        return
    try:
        import common  # noqa: E402
        tool = common.tool("drive-limits")
    except Exception:
        return
    if tool is None:
        return
    argv = [sys.executable, str(tool), "ensure"]
    if mode == "inline":
        subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        return
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def secrets_notes(repo):
    """`secrets check --fix` for the session's repo (the core's bin/secrets): a key its
    .env.example names and Drive's file lacks becomes an empty `KEY=` there, and the lines worth
    a look come back — `!!` failures, `--` waiting. Quiet when all is well; a missing tool or a
    slow Drive never blocks the start. The tool through common.tool(), never beside a knowledge
    repo (the B5 review: that path breaks once the overlay's shims go, B14).
    Where `.env` or the secrets folder is a link into a cloud drive, only under claude-host (the core's
    drive_backed() and claude_host(); docs/orca-launcher-2026-10-24.md, S4): the check opens it, and a
    session whose responsible process holds no grant for the drive (Orca's app, 2026-10-24) would block its
    start on a privacy prompt nobody sees. There it is skipped in silence outside claude-host; `secrets
    check` by hand still runs it. Not every session claude-host launches is charged to it (an autofinish
    run's claude is its own responsible process, the S4 finish review). A plain `.env` is checked as before.
    A core older than claude_host() checks as before too: a version skew must not fail the whole start."""
    if not repo or not (repo / ".env.example").exists():
        return []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import common  # noqa: E402
    try:
        skip = (not common.claude_host()
                and any(common.drive_backed(f) for f in (repo / ".env", common.CONFIG / "regatta" / "secrets")))
    except AttributeError:
        skip = False
    if skip:
        return []
    tool = common.tool("secrets")
    if not tool:
        return []
    try:
        r = subprocess.run([sys.executable, str(tool), "check", str(repo), "--fix"],
                           capture_output=True, text=True, timeout=20)
    except Exception as exc:
        return [f"secrets check: {exc}"]
    return [line for line in (r.stdout + r.stderr).splitlines() if line.startswith(("!!", "--"))][:6]


def user_settings_notes():
    """The declared user settings (docs/record/machine-settings-2026-09-29.md): apply them when
    settings/user.json changed since this Mac last did, and tell the model about drift. No
    network, three small JSON reads when nothing changed; outside the per-repo rate limit.
    It runs after the knowledge repos' fast-forward above, so a declaration that merged
    elsewhere is applied at the session start that pulls it (the one that pulls a new sync.py
    still runs the old one — R2)."""
    import common  # noqa: E402 — claude-settings is lighthouse's: through common.tool(), absent → nothing (G8)
    tool = common.tool("claude-settings")
    if not tool or not tool.exists():
        return [], []
    try:
        r = subprocess.run([sys.executable, str(tool), "session-start"], capture_output=True,
                           text=True, timeout=5)
        out = json.loads(r.stdout or "{}")
        return out.get("user") or [], out.get("model") or []
    except Exception as exc:  # a settings note is never worth a session start
        return [f"⚠ settings: {exc}"], []


def sitting_notes() -> list:
    """A Mac that owes claude-host's sitting, at every session start until it is done (wharf-runs'
    `rc-hosts --owed`): its jobs start claude bare, and macOS asks the privacy prompts again after
    each Claude Code update. Every other reader stays quiet before a Mac's sitting by design, so a
    laptop that never had one went a week unflagged (the owner, 2026-11-25: "make sure this is not
    skipped in the next laptop config"). On a Mac only; one rc-hosts call (about 0.2 s), and anything
    it cannot answer, or no wharf-runs, is no note."""
    if sys.platform != "darwin":
        return []
    if os.environ.get("CLAUDE_UNATTENDED") or os.environ.get("REGATTA_UNATTENDED"):
        return []   # the sitting needs the owner at the screen: a dispatched run can neither sit it nor tell anyone
    import common  # noqa: E402 — rc-hosts is wharf-runs': through common.tool(), absent → nothing (G8's way)
    tool = common.tool("rc-hosts")
    if not tool or not tool.exists():
        return []
    try:
        r = subprocess.run([sys.executable, str(tool), "--owed"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):  # a note is never worth a session start
        return []
    line = r.stdout.strip() if r.returncode == 0 else ""
    return [f"⚠ {line}"] if line else []


def merge_driver_note(repos):
    """Each tended repo's own union, traps and keel drivers name wharf's list-merge (bin/list-merge's header: a
    TODO.md, CHANGELOG.md or traps file merged by item, any other union file as union; per repo, never global, and
    never over a driver the repo set itself). The keel driver delegates header derivation to keel, else text-merges.
    A few `git config` reads per repo when set; a repo without them merges list files as plain union and traps as
    plain text, so a failure here is one line, never a stop."""
    tool = Path(__file__).resolve().parent.parent / "bin" / "list-merge"
    if not tool.exists():
        return []
    notes = []
    for repo in repos:
        try:
            r = subprocess.run([sys.executable, str(tool), "install", str(repo)], capture_output=True, text=True,
                               timeout=5)
        except Exception as exc:
            notes.append(f"⚠ list-merge install {repo.name}: {exc}")
            continue
        if r.returncode != 0:
            notes.append(f"⚠ list-merge install {repo.name}: {(r.stderr or r.stdout).strip()[:200]}")
        elif r.stdout.strip():
            notes.append(r.stdout.strip())
    return notes


def sheep_notes():
    """sessionpipe hook entries without the vault's gate (bin/sheep; orchestration proposal
    E1, R1): a `sessionpipe install` or `update` rewrites every entry ungated, and from then on
    a vault session reports like any other. One read of settings.json while sessionpipe is
    not installed; quiet while every entry is gated. On a Mac where the control daemon is paired,
    also what `sheep control` would fix and a plist only `pair` repairs (session-listen B1); a new
    repo, when it is the only thing to fix, is added to the daemon's folders here, one line saying so
    (sheep's control_heal; control-autoadd, 2026-11-14). A login dir never hooked or an entry ungated is gated
    here, and regatta's Codex entries trusted through Codex (sheep's hooks_heal; hooks-everywhere, 2026-11-28)."""
    if os.environ.get("CLAUDE_HOOK_NO_SHEEP"):  # the suites (the switch checkpoint.py and keel use for the page mirror too): this Mac's hooks and daemon are not theirs
        return []
    import common  # noqa: E402 — sheep is keel's: through common.tool(), absent → nothing
    tool = common.tool("sheep")
    # a login dir never hooked has no "sessionpipe"; any hooked one lets the heal seed the dark ones (hooks-everywhere)
    lives = [Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "settings.json",
             Path("~/.claude/settings.json").expanduser()]

    def hooked(p):  # one login dir's file that will not read skips itself, never the heal for the rest
        try:
            return p.exists() and "sessionpipe" in p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False
    try:
        lives += sorted(Path("~").expanduser().glob(".claude[-_.]*/settings.json"))
        if not tool or not tool.exists() or not any(hooked(p) for p in lives):
            return []
        mod = common.load_source("sheep", str(tool))
    except Exception as exc:  # never worth a session start
        return [f"⚠ sheep check: {exc}"]
    out = []
    try:  # sheep's hooks_heal (hooks-everywhere, 2026-11-28): a login dir never hooked or an ungated entry is gated,
        # and regatta's Codex entries trusted through Codex, where vendor-hooks' rule gates this host's sessions; the
        # notes below then read what is left. A sheep from before it only notes, as before.
        heal = getattr(mod, "hooks_heal", None)
        out.extend(heal() if heal else [])
    except Exception as exc:  # cq: broad-except a heal never blocks a session start
        out.append(f"⚠ sessionpipe heal: {exc}")
    try:
        total, _, _, _, dark = mod.hook_totals()
    except Exception as exc:  # cq: broad-except never worth a session start
        return out + [f"⚠ sheep check: {exc}"]
    if total["ungated"]:
        out.append(f"⚠ sessionpipe: {total['ungated']} hook entr{'y' if total['ungated'] == 1 else 'ies'} "
                   f"without the vault's gate — run {tool} gate")
    if dark:
        out.append(f"⚠ sessionpipe: {', '.join(str(p.parent) for p in dark)} never hooked — "
                   f"its sessions do not reach the page mirror; run {tool} gate")
    try:  # the control daemon on a paired Mac (session-listen B1): a repo it cannot reach, a stale plist
        heal = getattr(mod, "control_heal", None)   # a sheep from before control-autoadd only notes
        out.extend(heal() if heal else mod.control_notes())
    except Exception as exc:
        out.append(f"⚠ sheep control: {exc}")
    return out


TOOLS_FETCH_ENV = "REGATTA_TOOLS_FETCH"   # unset or empty: detached; `inline`: in place (the suite); else off
TOOLS_FAILED = "fetch-failed"             # in the tool dir: what the last fetch could not get, one line a tool
TOOLS_STARTED = "fetch-started"           # in the tool dir: touched when a detached fetch starts
TOOLS_EVERY = 3600                        # seconds between detached fetches: a failing or running one is not
                                          # started again at every session start (offline, or ten starts at once)


def fetch_due(d):
    """True, and the start stamped, when no detached fetch started in the last TOOLS_EVERY seconds. A stamp
    that will not read or write says no: a start never forks a download it cannot account for."""
    stamp = Path(d) / TOOLS_STARTED
    try:
        age = time.time() - stamp.stat().st_mtime
        if 0 <= age < TOOLS_EVERY:
            return False
    except FileNotFoundError:
        pass
    except OSError:
        return False
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
        os.utime(stamp)
    except OSError:
        return False
    return True


def tools_wanted():
    """(qualitylib, its tools table, [names]) of the quality gate's binaries this system fetches at a session
    start (each tool's `sync` list) and lacks at the pinned version."""
    import qualitylib as Q
    env = os.environ
    tools = Q.load_tools(env)
    d = Q.tool_dir(env)
    want = [n for n, t in sorted(tools.items()) if Q.os_name(env) in t.get("sync", [])
            and not Q.fetched(Q.pinned_path(d, n, t["version"]))]
    return Q, tools, want


def fetch_tools():
    """Fetch what tools_wanted() names, drop each tool's other versions, and keep what failed for the next start."""
    Q, tools, want = tools_wanted()
    d = Path(Q.tool_dir(os.environ))
    for old in d.glob(".fetch-*"):   # a killed fetch's work folder (its own cleanup never ran), once a day old
        try:
            if old.is_dir() and time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    bad = []
    for n in want:
        try:
            Q.fetch_tool(n, str(d), os.environ, tools)
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            bad.append(f"✗ {n} {tools[n]['version']} not fetched: {exc}")
            continue
        for old in d.glob(n + "-*"):
            if old.is_dir() and old.name != f"{n}-{tools[n]['version']}":
                shutil.rmtree(old, ignore_errors=True)
    record = d / TOOLS_FAILED
    if bad or (want and record.exists()):   # emptied, never unlinked: a parallel start's tools_notes may be reading it
        d.mkdir(parents=True, exist_ok=True)
        write_atomic(record, "".join(b.replace("\n", " ") + "\n" for b in bad))


def spawn_tools():
    """fetch_tools() in a detached child, so the start never waits on a download; nothing when nothing is
    missing, when the hooks are kept offline, or when REGATTA_TOOLS_FETCH says off."""
    mode = os.environ.get(TOOLS_FETCH_ENV, "")
    if mode not in ("", "inline") or os.environ.get("CLAUDE_HOOK_NO_GITHUB") or not tools_wanted()[2]:
        return
    if mode == "inline":
        fetch_tools()
        return
    import qualitylib as Q
    if not fetch_due(Q.tool_dir(os.environ)):
        return
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--tools-run"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def tools_notes():
    """What the last fetch could not get, once per distinct set of lines (scope_files_notes' way)."""
    import qualitylib as Q
    record = Path(Q.tool_dir(os.environ)) / TOOLS_FAILED
    said = record.with_name(TOOLS_FAILED + ".said")
    try:
        text = record.read_text()
    except FileNotFoundError:
        text = ""
    if text == (said.read_text() if said.exists() else ""):
        return []
    said.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(said, text)
    return [f"quality tools: {l}" for l in text.splitlines()]


CONFIG_ON_MOVE_ENV = "REGATTA_CONFIG_ON_MOVE"   # unset or empty: detached; `inline`: in place (the suite); else off
CONFIG_AT = "regatta/.config-at"            # in the config dir: config_stamp() of its last --config (node-up's too)
INSTALLER = "modules/lighthouse/libexec/overlay"   # in the core: what the overlay's bootstrap.sh runs
CONFIG_LOG = "regatta/.config-run.log"      # the last run's output, whole up to 64 KB
CONFIG_FAILED = "regatta/.config-run.failed"   # one line while the last run failed, said once (CONFIG_FAILED.said)
CONFIG_HELD = "regatta/.config-run.held"    # one line while a run is owed and held, said once the same way


def config_budget():
    try:
        return float(os.environ.get("REGATTA_CONFIG_BUDGET") or 300)
    except ValueError:
        return 300.0


def config_core():
    """The checkout these hooks run from: config_run hands it to bootstrap.sh, so its installer is the one that runs."""
    import common  # noqa: E402
    return Path(common.__file__).resolve().parents[3]   # <checkout>/modules/regatta/hooks/common.py


def config_stamp(root, sha):
    """`<overlay> <sha>`, and the installer's hash where the core has one (its bytes, never the core's HEAD: that
    would run --config on every host at every landing there)."""
    import hashlib
    try:
        mark = " " + hashlib.sha256((config_core() / INSTALLER).read_bytes()).hexdigest()[:12]
    except OSError:
        mark = ""   # a core without lighthouse: the overlay's HEAD alone, as before
    return f"{Path(root).resolve()} {sha}{mark}"


def installer_unlanded():
    """Why the core's installer is no landed one, or "": tracked edits to it, a core where git does not answer, or the
    core's primary on a branch other than its main one. A detached HEAD is a pin, and a worktree's hooks run in suites
    alone: neither holds."""
    core = config_core()
    silent = f"git did not answer in {core.name}'s checkout, whose installer it runs"
    try:
        edits = git(core, "--no-optional-locks", "status", "--porcelain", "-uno", "--", INSTALLER)
        if edits.returncode and (core / ".git").exists():
            return silent
        if edits.stdout.strip():
            return f"{INSTALLER} edited in {core.name}'s checkout"
        on = git(core, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
        if on and primary(core) == core and on != main_branch(core):
            return f"{core.name}'s primary, whose installer it runs, is on {on}"
    except subprocess.TimeoutExpired:
        return silent
    return ""


def config_hold(why):
    """The hold standing now, or "" for none: said once at an attended start (config_notes), never silently. Its own
    record, so it never replaces a failure not said yet; one that ended takes its .said along, so the same edit made
    again later is said again."""
    import common  # noqa: E402
    held, record = f"config on move held: {why}\n" if why else "", common.CONFIG / CONFIG_HELD
    for f in (record,) if held else (record, record.with_name(record.name + ".said")):
        try:
            if (f.read_text() if f.is_file() else "") != held:
                f.parent.mkdir(parents=True, exist_ok=True)
                write_atomic(f, held)
        except OSError:
            pass


def config_due():
    """(overlay checkout, its HEAD) where its bootstrap.sh --config is owed here (the header), else None; the hold's
    record brought up to date on the way."""
    import common  # noqa: E402 — lazily, as everywhere here
    if not common.claude_host():
        return None
    due, why = config_judged()
    config_hold(why)
    return due


def config_judged():
    """config_due's answer, and why a run owed is held ("" where none is)."""
    import common  # noqa: E402
    root = common.overlay_root()
    if root is None or not (root / "bootstrap.sh").is_file():
        return None, ""
    prim = primary(root)
    if prim is None or prim != root.resolve():
        return None, ""   # a worktree's copy (or no checkout): only the primary's table is the one the owner landed
    if git(prim, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() != main_branch(prim):
        return None, ""   # a detached (pinned) or other branch: its table is no landed one
    sha = git(prim, "rev-parse", "-q", "--verify", "HEAD").stdout.strip()
    if not sha:
        return None, ""
    try:
        if (common.CONFIG / CONFIG_AT).read_text().strip() == config_stamp(prim, sha):
            return None, ""
    except OSError:
        pass
    # tracked edits on the primary: what --config would read is no landed table either. `.claude/` is left out: it
    # holds the project's Claude Code settings, which Claude Code itself edits there and --config never reads
    dirt = [l[3:] for l in git(prim, "--no-optional-locks", "status", "--porcelain", "-uno", "--", ".",
                                 ":(exclude).claude").stdout.splitlines() if l.strip()]
    if dirt:
        return None, (f"{', '.join(dirt[:3])}{' …' if len(dirt) > 3 else ''} edited on "
                      f"{prim.name}'s primary; its --config waits until that is committed or reverted")
    why = installer_unlanded()
    if why:
        return None, f"{why}; {prim.name}'s --config waits until that is landed or put back"
    return (prim, sha), ""


def drive_away(link, wait=10):
    """True where the config dir's lighthouse/drive link dangles, or a stat through it gives no answer within WAIT
    seconds (a wedged File Provider): probed in a child never waited on past that, so the lock is never held on a stat
    that does not return. A plain file or no link: False (not a Drive host)."""
    if not os.path.islink(link):
        return False
    try:
        p = subprocess.Popen(["test", "-e", str(link)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        return p.wait(timeout=wait) != 0
    except subprocess.TimeoutExpired:
        return True
    except OSError:
        return True


def config_run(root, sha):
    """The overlay's --config at SHA, once (the lock; a second child finds the stamp current), bounded, logged; the
    stamp written whatever it did, and a failure kept for config_notes. Never raises past a lock it holds."""
    import fcntl
    import signal
    import common  # noqa: E402
    root = Path(root)
    cfg = common.CONFIG
    (cfg / "regatta").mkdir(parents=True, exist_ok=True)
    with open(cfg / "regatta" / ".config-run.lock", "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return   # another start's child has it, and stamps it
        stamp = config_stamp(root, sha)   # read before the run: an installer that moves during it is owed again
        try:
            if (cfg / CONFIG_AT).read_text().strip() == stamp:
                return
        except OSError:
            pass
        if git(root, "rev-parse", "-q", "--verify", "HEAD").stdout.strip() != sha:
            return   # moved again since the start judged it: the next start runs the newer one
        if drive_away(cfg / "lighthouse" / "drive"):
            # Drive away (a start before it mounts): --config removes every link whose target is missing and exits 0,
            # so a run now would drop lighthouse/drive, regatta/secrets and the rest until the next move. No run, no
            # stamp: the next start tries again.
            return
        log = cfg / CONFIG_LOG
        tmp = log.with_name(f".{log.name}.{os.getpid()}.tmp")
        budget, why = config_budget(), None
        # output to a file, never a pipe: a grandchild stuck in a Drive read would hold a pipe open past the kill
        with open(tmp, "w") as out:
            os.chmod(tmp, 0o600)
            out.write(f"== {time.strftime('%Y-%m-%d %H:%M:%S')} {root}/bootstrap.sh --config at {sha[:12]}\n")
            out.flush()
            try:
                # the overlay and the core config_due judged, whatever HOME says (a suite that moves HOME would
                # otherwise have bootstrap.sh rewrite the marker to a projects folder under the moved home)
                env = dict(os.environ, REGATTA_OVERLAY=str(root))
                core = config_core()
                if (core / "modules" / "regatta").is_dir():
                    env["REGATTA_CHECKOUT"] = str(core)
                p = subprocess.Popen(["bash", str(root / "bootstrap.sh"), "--config"], cwd=str(root), env=env,
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                     start_new_session=True)
                try:
                    rc = p.wait(timeout=budget)
                    why = None if rc == 0 else f"exit {rc}"
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)   # the whole group; never waited on after (a Drive read may not die)
                    except OSError:
                        pass
                    why = f"no end within {budget:.0f} s"
            except OSError as exc:
                why = f"{type(exc).__name__}: {exc}"
            out.write(f"== {why or 'ok'}\n")
        try:
            text = tmp.read_text(errors="replace")
            if len(text) > 65536:
                text = text[:2048] + "\n…\n" + text[-60000:]
            write_atomic(log, text)
            os.chmod(log, 0o600)
        finally:
            tmp.unlink(missing_ok=True)
        write_atomic(cfg / CONFIG_AT, stamp + "\n")
        failed = cfg / CONFIG_FAILED
        if why:
            last = [l.strip() for l in text.splitlines()[1:-1] if l.strip()][-1:] or [""]
            mark = stamp.removeprefix(f"{root.resolve()} {sha}").strip()   # a new installer failing alike is a new line
            write_atomic(failed, f"{root.name}'s bootstrap.sh --config at {sha[:8]}{mark and f', installer {mark}'}: {why}"
                         + (f" — {last[0][:200]}" if last[0] else "") + f" (the log: {log})\n")
        elif failed.exists():
            write_atomic(failed, "")   # emptied, never unlinked: a parallel start's config_notes may be reading it


def spawn_config():
    """config_run() in a detached child where config_due() says one is owed; nothing under REGATTA_CONFIG_ON_MOVE=off."""
    mode = os.environ.get(CONFIG_ON_MOVE_ENV, "")
    if mode not in ("", "inline"):
        return
    due = config_due()
    if not due:
        return
    if mode == "inline":
        config_run(*due)
        return
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--config-run", str(due[0]), due[1]],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def config_notes():
    """The last --config's failure and the hold standing now, each once per distinct line (tools_notes' way). Never to an unattended start: a
    dispatched run nobody reads would take the one telling (drive_limits_notes' and sitting_notes' rule)."""
    if os.environ.get("CLAUDE_UNATTENDED") or os.environ.get("REGATTA_UNATTENDED"):
        return []
    import common  # noqa: E402
    held = common.CONFIG / CONFIG_HELD
    records = [common.CONFIG / CONFIG_FAILED, held]
    try:
        if held.is_file() and held.stat().st_size:
            # judged again, outside claude-host too (it opens no Drive link): an edit put back since is no hold to say
            config_hold(config_judged()[1])
    except (OSError, subprocess.SubprocessError):
        records.pop()   # not judged (git out of time): the hold waits for the next start, a failure is said all the same
    notes = []
    for record in records:
        said = record.with_name(record.name + ".said")
        try:
            text = record.read_text()
        except FileNotFoundError:
            continue
        if text == (said.read_text() if said.exists() else ""):
            continue
        write_atomic(said, text)
        notes += [f"⚠ the overlay's config: {l}" for l in text.splitlines() if l.strip()]
    return notes


INVITES_ACCEPT_ENV = "REGATTA_ACCEPT_INVITES"   # unset or empty: detached; `inline`: in place (the suite); else off
INVITES_STAMP = "wharf/.invites-checked"        # in the config dir: touched when an accept pass starts
INVITES_EVERY = 3600                            # seconds between passes: at most once an hour per host
INVITES_BUDGET = 60                             # seconds: bounded child wait for bin/repos --accept


def invites_due(stamp):
    """True, and STAMP touched, when no accept pass started in the last INVITES_EVERY seconds.
    A nonblocking lock covers the check and touch across simultaneous session starts.
    A stamp that will not read or write says no: a start never forks a network pass it cannot throttle."""
    import fcntl
    stamp = Path(stamp)
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        with open(stamp.with_name(stamp.name + ".lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                if time.time() - stamp.stat().st_mtime < INVITES_EVERY:
                    return False
            except FileNotFoundError:
                pass
            stamp.touch()
            os.utime(stamp)
    except OSError:
        return False
    return True


def accept_invitations_run():
    """Run `bin/repos --accept`, bounded: accepts pending owner invitations for listed repos when
    this host's token is the machine account; quiet no-op otherwise."""
    tool = Path(__file__).resolve().parent.parent / "bin" / "repos"
    if not tool.is_file():
        return
    try:
        subprocess.run([sys.executable, str(tool), "--accept"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=INVITES_BUDGET)
    except (OSError, subprocess.SubprocessError):
        pass


def spawn_accept_invitations():
    """accept_invitations_run() in a detached child at most once an hour per host (after the layer's
    fast-forward), so a repo github-repo created becomes cloneable on machine-account hosts without
    running repos --clone by hand. Quiet no-op without a registry, offline, or under
    REGATTA_ACCEPT_INVITES=off / CLAUDE_HOOK_NO_GITHUB."""
    mode = os.environ.get(INVITES_ACCEPT_ENV, "")
    if mode not in ("", "inline") or os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return
    try:
        import common  # noqa: E402
        if common.repos_json() is None:
            return
        stamp = common.CONFIG / INVITES_STAMP
    except (ImportError, OSError):
        return
    if not invites_due(stamp):
        return
    if mode == "inline":
        accept_invitations_run()
        return
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--accept-invites-run"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def clone_drivers_run() -> None:
    """Install list-merge drivers on every registered open-scope clone under PROJECTS, bounded."""
    import clone_drivers  # noqa: E402
    clone_drivers.sweep_run()


def spawn_clone_drivers() -> bool:
    """clone_drivers_run() in a detached child at most once a day per host (stamped under
    .local/state/regatta/clone-drivers-sweep); quiet no-op on a fresh stamp, without a readable
    registry, or under REGATTA_CLONE_DRIVERS_SWEEP=off."""
    import clone_drivers  # noqa: E402
    return clone_drivers.spawn_sweep(Path(__file__).resolve())


def main():
    if sys.argv[1:2] == ["--tools-run"]:  # spawn_tools' detached child
        fetch_tools()
        return
    if sys.argv[1:2] == ["--accept-invites-run"]:  # spawn_accept_invitations' detached child
        accept_invitations_run()
        return
    if sys.argv[1:2] == ["--clone-drivers-run"]:  # spawn_clone_drivers' detached child
        clone_drivers_run()
        return
    if sys.argv[1:2] == ["--config-run"] and len(sys.argv) == 4:  # spawn_config's detached child (common: core_path)
        config_run(Path(sys.argv[2]), sys.argv[3])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--worktrees":
        repo = primary(Path(sys.argv[2] if len(sys.argv) > 2 else ".").expanduser())
        if repo is None:
            sys.exit("sync.py --worktrees: not inside a git repo")
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import merged_tip
        stats = {}
        lines = tend_worktrees(repo, main_branch(repo), Path.cwd(), dry=True, stats=stats)
        print("\n".join([f"{repo.name}: {'on' if checkpointing(repo) else 'off'} the checkpoint workflow"]
                        + (lines or ["  no claude/* worktrees"]) + [merged_tip.summary(stats)]))
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--scope-files-run":  # spawn_scope_files' detached child
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        scope_files(Path(sys.argv[2]))
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--indicator":
        if sys.argv[2:3] != ["off"]:
            sys.exit("sync.py --indicator: retired; use `sync.py --indicator off [<repo>]` to clean a repo")
        rest = sys.argv[3:]
        if len(rest) > 1:
            sys.exit("usage: sync.py --indicator off [<repo>]")
        try:
            repo = primary(Path(rest[0] if rest else ".").expanduser())
            if repo is None:
                sys.exit("sync.py --indicator off: not inside a git repo")
            cleaned, removed_state, warnings, failed = clear_indicator(repo)
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as e:
            sys.exit(f"sync.py --indicator off: {getattr(e, 'strerror', None) or e}")
        parts = ([f"cleaned {', '.join(cleaned)}"] if cleaned else []) + (
            ["removed worktree-states"] if removed_state else [])
        head = f"{repo.name}: {', '.join(parts) if parts else 'nothing to clean'}"
        if warnings:
            head += " — " + "; ".join(f"⚠ {w}" for w in warnings)
        print(head)
        if failed:
            sys.exit(1)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--report":
        repo = primary(Path(sys.argv[2] if len(sys.argv) > 2 else ".").expanduser())
        if repo is None:
            sys.exit("sync.py --report: not inside a git repo")
        user_note, model_note = report(repo)
        print(user_note or f"{repo.name}: no idle claude/* branches")
        if model_note:
            print("[context] " + model_note)
        return
    if sys.argv[1:2] == ["--tend"]:
        if len(sys.argv) < 3:  # never fall through to the whole session start
            sys.exit("usage: sync.py --tend <repo>")
        repo = primary(Path(sys.argv[2]).expanduser())
        if repo is None:
            sys.exit("sync.py --tend: not inside a git repo")
        u, m = tend_repo(repo, repo)
        emit(u, m)
        return
    if len(sys.argv) > 1:
        sys.exit(f"sync.py: unknown option {sys.argv[1]}")
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = {}
    # The session start needs the core (common, and checkpoint and branches, which import it).
    # Without it every step below would fail on its own and say so: one line instead, a quiet
    # exit (docs/regatta-modules-2026-10-16.md C4).
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import common  # noqa: F401,E402
    except ImportError as exc:
        print(f"sync: {CORE_MISSING} ({exc})", file=sys.stderr)
        return
    gone = knowledge.missing()
    if gone:
        print(f"sync: {', '.join(gone)} missing from the regatta config dir — no knowledge repo "
              "fast-forwarded (the overlay's bootstrap.sh --config writes them)", file=sys.stderr)
    record_account(data)
    cwd = Path(data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or ".")
    repos, seen = [], set()
    for repo in [primary(cwd), *[p for p in KNOWLEDGE if (p / ".git").is_dir()]]:
        if repo and repo.resolve() not in seen:
            seen.add(repo.resolve())
            repos.append(repo)
    for_user, for_model = [], []
    for r in repos:
        u, m = tend_repo(r, cwd)
        for_user.extend(u)
        for_model.extend(m)
    for r in repos:  # after the loop: the layer's repos.json has just been fast-forwarded
        try:
            overlaid = overlay_workflow(r)
        except Exception as exc:  # a missing opt-in only costs checkpoints, never the start
            overlaid = [f"⚠ {r.name}: the repos.json opt-in failed: {exc}"]
        for_user.extend(overlaid)
        for_model.extend(overlaid)
    try:  # after the fast-forward too: the registry it writes from is current; never costs the start
        scopes = scope_files_notes(primary(cwd))
        spawn_scope_files(primary(cwd))
    except Exception as exc:
        scopes = [f"⚠ scope workspaces: {exc}"]
    for_user.extend(scopes)
    for_model.extend(scopes)
    try:  # after the fast-forward: the confidential set is the registry's current one; never costs the start
        drive = drive_limits_notes()
    except Exception as exc:
        drive = [f"⚠ Drive limits: {exc}"]
    try:  # its own try: a slow inline ensure must not drop the note just read (and marked said)
        spawn_drive_limits()
    except Exception as exc:
        drive.append(f"⚠ Drive limits: {exc}")
    for_user.extend(drive)
    for_model.extend(drive)
    # The secrets lines are for both readers: the owner acts on a `!!`, the model must not
    # build on a key that is still `--` waiting.
    secrets = secrets_notes(primary(cwd))
    for_user.extend(secrets)
    for_model.extend(secrets)
    u, m = user_settings_notes()
    for_user.extend(u)
    for_model.extend(m)
    tools = []   # the quality gate's binaries: a detached fetch, a failure said once at a later start (code-quality S3)
    for step in (tools_notes, spawn_tools):   # apart: a spawn that raises never drops the notes already marked said
        try:
            tools += step() or []
        except Exception as exc:  # cq: broad-except a fetch fault never costs the session start
            tools.append(f"⚠ quality tools: {exc}")
    for_user.extend(tools)
    for_model.extend(tools)
    config = []   # the overlay's --config where its checkout moved (config-on-move): after every fast-forward above
    for step in (config_notes, spawn_config):   # apart, as the tools': a spawn that raises never drops a note said
        try:
            config += step() or []
        except Exception as exc:  # cq: broad-except a config fault never costs the session start
            config.append(f"⚠ the overlay's config: {exc}")
    for_user.extend(config)
    for_model.extend(config)
    try:
        spawn_accept_invitations()
    except (OSError, subprocess.SubprocessError):
        pass
    for_user.extend(merge_driver_note(repos))  # the owner's: set once per repo, said once
    try:
        spawn_clone_drivers()  # daily per-host detached sweep over registered open-scope clones (ships-default G3)
    except Exception as exc:  # cq: broad-except a clone-drivers sweep fault never costs the session start
        for_user.append(f"⚠ clone drivers sweep: {exc}")
    sheep = sheep_notes()  # both readers: the model can run the fix, the owner sees the leak
    for_user.extend(sheep)
    for_model.extend(sheep)
    sitting = sitting_notes()  # both readers, attended only: the owner sits it, the model can start it at the owner's screen
    for_user.extend(sitting)
    for_model.extend(sitting)
    emit(for_user, for_model)


def record_account(data):
    """Which account this session runs on, for usage-report (work-account E6): one line
    {"session", "account", "t"} in <data>/<host>/accounts.jsonl — usage-report's own data folder,
    which `pull` already brings from the other Macs. The label is the registry row whose dir this
    session runs under (CLAUDE_CONFIG_DIR, else ~/.claude); none known → nothing written. The
    registry is lighthouse's: the config dir's `lighthouse/accounts.json`, $ACCOUNTS_FILE in tests,
    as the core's login_dirs() reads it. Never raises."""
    try:
        sid = (data or {}).get("session_id")
        if not sid:
            return
        home = Path.home()
        here = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude").expanduser().absolute()
        label = None
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import common
        reg = Path(os.environ.get("ACCOUNTS_FILE") or common.CONFIG / "lighthouse" / "accounts.json")
        for a in common.account_rows(json.loads(reg.read_text()).get("accounts"), home):
            if (a.get("provider") or "claude") == "claude" and common.account_home(a, home) == here:
                label = a.get("label")
                break
        if not label:
            return
        # The write goes to a detached child: data_dir() is the NAS share when it is mounted, and a
        # stale SMB mount blocks is_dir/open for tens of seconds — session start must never wait on
        # it (review 2026-10-06). The child loads usage-report for data_dir() and this_host().
        script = (
            "import importlib.machinery, importlib.util, json, sys, time\n"
            "ld = importlib.machinery.SourceFileLoader('usage_report', sys.argv[1])\n"
            "ur = sys.modules['usage_report'] = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))\n"
            "ld.exec_module(ur)\n"  # cq: path-load a fresh child with no core loads one peer
            "f = ur.data_dir() / ur.this_host() / 'accounts.jsonl'\n"
            "f.parent.mkdir(parents=True, exist_ok=True)\n"
            "with f.open('a') as fh:\n"
            "    fh.write(json.dumps({'session': sys.argv[2], 'account': sys.argv[3], 't': int(time.time())}) + '\\n')\n")
        ur = common.tool("usage-report")  # plumb's (G7): absent → no record, as any failure here
        if not ur:
            return
        ur_path = str(ur)
        p = subprocess.Popen([sys.executable, "-c", script, ur_path, sid, label], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        if os.environ.get("SYNC_RECORD_WAIT"):  # tests read the file right after the hook
            p.wait(timeout=30)
    except Exception:  # cq: broad-silent the account record is a side note: a session start never fails over it
        pass


def tend_repo(repo, cwd):
    """sync() for one repo: (notes for the owner, notes for the model)."""
    return sync(repo, cwd)


def emit(for_user, for_model):
    """The SessionStart hook's JSON, or nothing when both lists are empty."""
    if for_user or for_model:
        out = {}
        if for_user:
            out["systemMessage"] = "⇣ " + " · ".join(for_user)
        if for_model:
            out["hookSpecificOutput"] = {"hookEventName": "SessionStart",
                                        "additionalContext": "⇣ " + " · ".join(for_model)}
        print(json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # a name that is not UTF-8 costs no message
    try:
        main()
    except Exception as exc:
        print(json.dumps({"systemMessage": f"⚠ sync hook failed: {exc}"}))
    sys.exit(0)
