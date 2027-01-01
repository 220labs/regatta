#!/usr/bin/env python3
"""SessionEnd hook: commit whatever changed in the vault, then push its main to GitHub. (Until
2026-09-26 it pushed the layer's main too; the layer launches through pull requests, so an agent
hook never pushes its main.) Where the vault is: lib/atlaslib.py; none configured, it does nothing.

The vault collects episodic material all week without anyone deciding to commit it: Claude's
auto-memory for every adopted project (`memory/<project>/`), the bulletin, `inbox/` notes
from the phone. A hook versions it, because a session working in some other repo's worktree
cannot run git against the vault at all — Claude Code's worktree isolation refuses any git
command aimed outside the worktree. Hooks run outside that guard.

Since 2026-09-22 it also SENDS: the vault has no branch flow for its records — main is the
working branch on every machine — and its job is to be identical everywhere, so after the
commit it is `pull --rebase`d onto origin and pushed. A rebase that conflicts is aborted and
posted to the bulletin for the next session to resolve by hand — a hook never resolves a
conflict. The vault's pre-push guard allows main only as a fast-forward.

Since the vault joined the worktree workflow (2026-09-29), only the records listed in its
.claude/workflow.json `in_place` are meant to change on main; the rest launches through reviewed
PRs (knowledge-commit --open/--in). This hook still commits everything — a gated file left
dirty would never reach the other machine, and the vaults would drift — but a sweep that
took a gated path posts one bulletin line naming it (the owner's decision, 2026-09-29), before
the commit, so the line rides in it to the other machine. The owner changes gated files only
through PRs, so such a line means a write got past the gate: an edit by sed or a heredoc, or a
tool without Claude Code's hooks.

Only on the default branch, never while a merge or rebase is in progress. SessionEnds on one Mac
take turns (hold()); one that waits out LOCK_WAIT commits nothing and leaves its dirt to the
holder's next sweep, if it has one left, else to the next SessionEnd on this Mac. A push note goes to the bulletin once per
repo per day (embark 2026-11-02 D5: eight sessions posted the same refusal on 10-26/27).
A record the rebase moved, unmerged paths and a rebase left open each get a line under a why of
their own, naming this host, posted as soon as they are known (Lines).
Stdlib only. Never blocks a session from ending; offline is a quiet no-op.
"""
import errno
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import atlaslib  # noqa: E402

VAULT = atlaslib.repo("vault")   # None: the overlay wrote none — main() says so and does nothing
BULLETIN = Path(__file__).resolve().parent / "bulletin.py"
KNOWLEDGE_COMMIT = Path(__file__).resolve().parent.parent / "bin" / "knowledge-commit"
# wharf's tool for a rebase stuck on a primary that sessions keep writing: it resets no file. Named in a
# Stuck note only where it is installed beside atlas (atlas may run without wharf).
FINISH_STUCK = Path(__file__).resolve().parents[2] / "wharf" / "bin" / "finish-stuck-rebase"
BUSY = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD")
TRIES = 3   # pushes per SessionEnd: each from a fresh commit and fetch (the brief's bound)
SETTLE = (0.2, 0.4, 0)   # waits between the sweeps right before a rebase, while the tree is still dirty (push_main)
PUSH_WHY = "a knowledge repo needs a hand"
PARKED_WHY = "a vault record is parked in its stash"   # its own why: never the day's push line, never held by it
UNSTORED_WHY = "a vault record is in no stash entry"   # git could not store an autostash: the change is a bare commit
STUCK_WHY = "the vault is left mid-rebase"   # an abort that failed: every later SessionEnd skips the vault until a hand clears it
UNMERGED_WHY = "the vault holds unmerged paths"   # nothing is committed until a hand settles them: never held by the push line
STUCK_AGE = 600   # seconds a detached rebase sits untouched before a SessionEnd names it (left_open())


class Stuck(str):
    """A whole note in `stashed` posted under STUCK_WHY, never UNSTORED_WHY's words (push_main)."""


class Unmerged(str):
    """A note that main holds unmerged paths: posted under UNMERGED_WHY (push_main)."""


GIT_ENV = {**os.environ, "LC_ALL": "C"}   # git's words in English: its refusals are read below
LOCK_WAIT = 10   # seconds one SessionEnd waits for another's sweep and push on this Mac (main())


def identity(repo):
    """What a commit or a rebase in REPO adds to git's environment: the core's commit_identity, so an open repo's
    history holds no name of a confidential scope; a fixed name where the registry does not read; {} with no core."""
    core = atlaslib.core()
    return core.commit_names(repo, "vault-commit") if hasattr(core, "commit_names") else {}


def git(repo, *args, timeout=20):
    env = {**GIT_ENV, **identity(repo)} if args[0] in ("commit", "rebase") else GIT_ENV
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout, env=env)


def names(out):
    """Paths from a `-z` listing: never C-quoted, so a name with a quote or a tab reads as itself."""
    return [p for p in out.split("\0") if p]


def usable(repo):
    return (repo is not None and (repo / ".git").is_dir() and not any((repo / ".git" / m).exists() for m in BUSY)
            and git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() == "main")


def in_place_entries(repo=None):
    """The vault's records written on main (workflow.json `in_place`), or [] — no opt-in yet,
    or the no-workflow marker: then every path is a record, as before."""
    repo = repo or VAULT
    if (repo / ".claude" / "no-workflow").exists():
        return []
    try:
        v = json.loads((repo / ".claude" / "workflow.json").read_text()).get("in_place")
    except (OSError, ValueError, AttributeError):
        return []
    return [e.strip("/") for e in v if isinstance(e, str) and e.strip("/")] if isinstance(v, list) else []


def gated_dirt(repo=None):
    """Dirty paths outside in_place, read before the commit so the bulletin line can ride in it."""
    repo = repo or VAULT
    entries = in_place_entries(repo)
    if not entries or not usable(repo):
        return []
    items, out, skip = git(repo, "status", "--porcelain", "-z").stdout.split("\0"), [], False
    for item in items:
        if skip:
            skip = False
            continue
        if len(item) > 3:
            out.append(item[3:].rstrip("/"))
            skip = item[0] in "RC" or item[1] in "RC"
    return [p for p in out if not any(p == e or p.startswith(e + "/") for e in entries)]


def commit_vault(repo=None):
    """Commit everything on main (gated_dirt() already named what the gate would have stopped).
    A commit that loses the index lock to a parallel session fails quietly: its dirt stays."""
    repo = repo or VAULT
    if not usable(repo) or not git(repo, "status", "--porcelain").stdout.strip() or unmerged(repo):
        return   # unmerged paths hold conflict markers: never swept into a commit (push_main names them)
    if git(repo, "add", "-A").returncode != 0:
        return
    changed = names(git(repo, "diff", "--cached", "--name-only", "-z").stdout)
    if not changed:
        return
    areas = sorted({p.split("/", 1)[0] for p in changed})
    subject = f"Vault: {', '.join(areas)} ({len(changed)} file{'s' if len(changed) != 1 else ''})"
    git(repo, "commit", "-q", "-m", subject, "-m", "Auto-committed at session end by hooks/vault_commit.py.")


_GATED_POSTED = set()


def sweep(repo=None):
    """Name gated dirt on the bulletin (before the commit, so the line rides in it and reaches the
    other Mac: review), then commit everything. Run at the start and before each push attempt."""
    repo = repo or VAULT
    if unmerged(repo):
        return   # commit_vault refuses while a path is unmerged: no line may claim a commit (push_main names them)
    gated = [g for g in gated_dirt(repo) if g not in _GATED_POSTED]
    _GATED_POSTED.update(gated)   # sweep runs before each attempt: one line per path per run
    if gated:
        more = f" +{len(gated) - 4}" if len(gated) > 4 else ""
        post(f"Vault: {', '.join(gated[:4])}{more} committed on main without review at session end "
             f"(outside in_place, .claude/workflow.json) — if not the owner's own edit, read the latest "
             f"'Vault:' commit; launch the next one with {KNOWLEDGE_COMMIT} "
             f"{(atlaslib.key('vault') or ('vault',))[0]} --open/--in",
             why="a gated vault file changed without review")
    commit_vault(repo)


def one_line(text, limit=160):
    """git's message as one bulletin-safe line: no field separator, bounded length."""
    t = " ".join(text.split()).replace("·", "-")
    return t if len(t) <= limit else t[:limit - 1] + "…"


AUTH = ("authentication failed", "permission denied", "could not read username", "could not read password",
        "error: 403", "returned error: 401", "terminal prompts disabled", "access denied", "invalid username or password")
# ssh says a refused key in its own lines, before git's `fatal: Could not read from remote repository`
# (which alone reads as the network): read only beside that line, so a guard's words never count.
SSH_AUTH = ("permission denied (publickey", "denied to ", "marked as read only", "key is not authorized")
UNREACHABLE = ("unable to access", "could not resolve host", "could not read from remote repository",
               "connection timed out", "connection refused", "network is unreachable")


def push_cause(repo, stderr):
    """Why git refused a push, in a few words. git names a non-fast-forward (`[rejected]`), a
    credential or the network; a failing pre-push hook gets only `failed to push some refs`, after
    whatever the hook printed — so a refusal with none of those and no other `error:`/`fatal:` line
    of git's, from a repo with a pre-push hook, is the guard's (probed on git 2.54, 2026-11-11). The vault's guard refuses a non-fast-forward
    itself, before git's own check, in its words: that is origin moving, never a lasting refusal.
    The detail quoted is the guard's line naming the ref, never its bypass line."""
    lines = [l.strip() for l in stderr.splitlines() if l.strip()]
    gits = [l for l in lines if l.lower().startswith(("error:", "hint:", "to ", "fatal:", "remote:"))
            or "[rejected]" in l or "[remote rejected]" in l]
    own = [l for l in lines if l not in gits]
    low = "\n".join(gits).lower()   # git's own words: a guard's text never reads as a credential
    fatal = next((l for l in gits if l.lower().startswith("fatal:")), "")
    if ("[rejected]" in stderr and ("fetch first" in low or "non-fast-forward" in low)) \
            or any("not a fast-forward" in l.lower() or "non-fast-forward" in l.lower() for l in own):
        return "origin moved under it (not a fast-forward)"
    if any(k in low for k in AUTH):
        return "a credential: " + one_line(fatal or gits[-1], 120)
    if "could not read from remote repository" in low:
        said = next((l for l in lines if any(k in l.lower() for k in SSH_AUTH)), "")
        if said:
            return "a credential: " + one_line(said, 120)
    if any(k in low for k in UNREACHABLE):
        return "origin unreachable: " + one_line(fatal or gits[-1], 120)
    if "[remote rejected]" in stderr:
        return "origin's rules: " + one_line(next(l for l in lines if "[remote rejected]" in l), 120)
    # git's own error past the hook's bare `failed to push some refs` (a server's 500, a hung-up
    # remote): that is the cause, quoted, never the guard's.
    said_git = [l for l in gits if l.lower().startswith(("fatal:", "error:"))
                and "failed to push some refs" not in l.lower()]
    if said_git:
        return one_line(said_git[0], 120)
    hook = git(repo, "rev-parse", "--git-path", "hooks/pre-push").stdout.strip()
    hp = Path(hook) if Path(hook).is_absolute() else repo / hook
    if hook and hp.is_file() and os.access(hp, os.X_OK):
        said = [l for l in own if "GIT_PUSH_OK" not in l]
        detail = next((l for l in said if "refs/heads/" in l), said[0] if said else "")
        return "its pre-push guard refused" + (f" ({one_line(detail, 120)})" if detail else "") + " — see the repo's pre-push"
    return one_line(fatal or (lines[-1] if lines else "git gave no reason"), 120)


def unmerged(repo):
    return names(git(repo, "diff", "--name-only", "-z", "--diff-filter=U").stdout)


def push_main(repo, parked=None):
    """Commit, fetch, rebase (autostash), push: up to TRIES times, for a main with an origin.
    Returns a note naming the cause, or None (pushed, nothing to push, offline, busy, a tree still
    dirty after the sweeps, or a note moved to `parked`).

    SessionEnds on two Macs push the same main, and one that lands between this fetch and this
    push makes it a non-fast-forward; one session on this Mac may write the vault while another
    pushes. Until 2026-10-26 one refusal was the end of it; from then one retry, but only from a
    clean tree, so a parallel session's dirt left the records local (eight sessions on 10-26/27).
    Now each attempt starts by committing what is there (sweep), and, where origin moved, sweeps
    again right before the rebase while the tree is still dirty. A tree still dirty after those
    sweeps is left for the next SessionEnd, as before 2026-10-26: git's autostash resets the files it
    set aside, and a write to one of them between its snapshot and its reset is in neither (the
    review of 2026-12-09 lost 10 of 20 such appends). The rebase still runs with --autostash, for a
    write landing in the moment between the last sweep and git's own check.
    `fetch` then `rebase --autostash origin/main` is `pull --rebase --autostash`, split so an
    offline fetch stays a quiet no-op and a conflict is told from a network failure.

    A refusal with origin unmoved since (a guard, a credential) is lasting: reported at once, as a
    second push would fail the same way; only an origin that moved again is retried, at most TRIES
    pushes in all. A rebase that conflicts is aborted (only a rebase this call started) and named —
    a hook never resolves a conflict. A record an autostash parks in the stash is named in the note,
    or, given `parked` (anything with append; main() does), in a line of its own appended there as
    (why, line): the day's one push line must never hide where a record went. Those lines are appended
    as soon as the rebase ends, before the push: a hook killed in the push has named them already."""
    if os.environ.get("CLAUDE_HOOK_NO_PUSH"):
        return None
    stashed, moved = [], []   # (paths, stash sha, how, saved) an autostash git stored, or a whole note naming one

    def flush():
        """Move what `stashed` holds to `parked`, each under its why."""
        if parked is None:
            return
        whole = [e for e in stashed if isinstance(e, str)]
        entries = [e for e in stashed if not isinstance(e, str)]
        stashed.clear()
        moved.extend(whole)
        # In no stash entry: never PARKED_WHY's words; a rebase left open has words of its own.
        for w in whole:
            parked.append((STUCK_WHY if isinstance(w, Stuck) else UNSTORED_WHY, w))
        if entries:
            parked.append((PARKED_WHY, f"{repo.name}: {parked_text(entries)}"))

    note = _push_main(repo, stashed, flush)
    flush()
    if parked is not None:
        if isinstance(note, Unmerged):
            parked.append((UNMERGED_WHY, note))
            return None
        # A whole note moved to `parked` is that line alone: returned too, it would post twice (the
        # narrow round's review, 2026-12-08).
        return None if note in moved else note
    entries = [e for e in stashed if not isinstance(e, str)]
    whole = [e for e in stashed if isinstance(e, str)]
    part = parked_text(entries) if entries else ""
    # Without `parked`, every whole note rides in the text returned, beside the entries' words: none dropped.
    said = [x for x in (note, *(w for w in whole if w != note)) if x]
    if part:
        said.append(part if said else f"{repo.name}: {part}")
    return "; also ".join(said) or None


APPLY, BACK, GONE, KEPT = "apply", "back", "gone", "kept"   # how an autostash entry was left (stored(), parked_text())


def parked_text(stashed):
    """The words for stash entries an autostash left, by how: KEPT ones (a rebase quit before it began)
    still have their changes in the tree; GONE ones were set aside before the rebase died, and the tree
    no longer holds them; BACK ones would not re-apply over the tree with main where it was (an abort,
    a rebase that never started: HEAD never stayed on origin's); the rest (APPLY) would not re-apply over
    origin's. `saved` names the blobs the tree's copies of reset paths were written to just before the reset."""
    parts = []
    for how in (APPLY, BACK, GONE, KEPT):
        group = [e for e in stashed if e[2] == how]
        if not group:
            continue
        paths = [p for e in group for p in e[0]]
        shas = ", ".join(e[1][:12] for e in group if e[1]) or "the top autostash entry"
        more = f" +{len(paths) - 4}" if len(paths) > 4 else ""
        named = f"{', '.join(paths[:4]) or '(unnamed)'}{more}"
        if how == KEPT:
            parts.append(f"a copy of uncommitted changes to {named} is in its stash as {shas}; the tree still "
                         f"holds them — drop that entry once they are on main")
        else:
            said = {GONE: "were set aside before the rebase onto origin died, the tree no longer holds them, and they are",
                    BACK: "would not re-apply over the tree, main where it was before the rebase, and are"}.get(
                        how, "would not re-apply over origin's and are")
            text = (f"uncommitted changes to {named} {said} in its stash "
                    f"as {shas} — git stash show -p <sha>, apply it, then drop that entry")
            saved = [s for e in group for s in e[3]]
            if saved:
                # All of them, never `+N`: a blob no line names is unreachable and gets pruned.
                text += "; the tree's copies at the reset are blobs " + ", ".join(saved) + " (git cat-file -p <blob>)"
            parts.append(text)
    return "; ".join(parts)


def _push_main(repo, stashed, flush=lambda: None):
    name = repo.name
    cause = None
    try:
        if not usable(repo):
            return None   # a rebase, a merge or a pick open: its session owns the repo, unmerged paths too
        unm = unmerged(repo)
        if unm:   # left by a run before this one: never pushed past, never committed
            return Unmerged(f"{name}: {', '.join(unm[:4])} unmerged on main — resolve by hand")
        for attempt in range(TRIES):
            # Rechecked per attempt: a parallel session may have started a rebase or a merge while
            # the push before ran; that session owns the repo until it ends.
            if not usable(repo) or git(repo, "remote", "get-url", "origin").returncode:
                return None
            sweep(repo)   # commit first: a parallel session's records ride along rather than block
            if git(repo, "fetch", "-q", "origin", timeout=40).returncode:
                return f"{name}: push of main refused — {cause}; then origin went unreachable" if attempt else None
            if git(repo, "rev-parse", "--verify", "-q", "origin/main").returncode:
                ahead, behind = 1, 0  # origin has no main yet: the first push creates it
            else:
                counts = git(repo, "rev-list", "--left-right", "--count", "main...origin/main").stdout.split()
                ahead, behind = (int(x) for x in counts) if len(counts) == 2 else (0, 0)
            if attempt and not behind:
                return f"{name}: push of main refused — {cause}; origin unmoved, so not retried"
            if behind:
                # Commit what landed since the sweep, right before the rebase: git's autostash resets the
                # tree after it sets the dirt aside, and a write between the two is in neither (the landing
                # review, 2026-12-08). Re-swept in place while the tree is still dirty, a short wait between,
                # at most len(SETTLE) times; a tree still dirty then is left for the next SessionEnd (below),
                # and --autostash covers only a write landing after the last clean check.
                for wait in SETTLE:
                    sweep(repo)
                    if not git(repo, "status", "--porcelain").stdout.strip() or unmerged(repo):
                        break
                    time.sleep(wait)
                else:
                    # Still dirty: no rebase over it. git's autostash would reset the dirty files, and a
                    # write landing in one between its snapshot and that reset is in neither (the review
                    # of 2026-12-09, 10 of 20 appends). Left for the next SessionEnd, as before 2026-10-26;
                    # the commits made here stay on this main until then.
                    return None
                note = rebase(repo, name, stashed)
                flush()   # before the push: a kill there must not leave a parked record unnamed
                if note is OTHERS:
                    return None
                if note:
                    return note
                # Counted again: a sweep above may have committed a record when main was level with origin
                # (ahead 0), and that commit is pushed now, not at the next SessionEnd (the same review).
                ahead = int(git(repo, "rev-list", "--count", "origin/main..main").stdout.strip() or 0)
            if not ahead:
                return None
            r = git(repo, "push", "-q", "origin", "main", timeout=60)
            if not r.returncode:
                return None
            cause = push_cause(repo, r.stderr)
        return f"{name}: push of main refused {TRIES} times, origin moving under each — last: {cause}"
    except subprocess.TimeoutExpired:
        return None


OTHERS = object()   # rebase(): another session's rebase or merge holds the repo
RESET_WAITS = (0.2, 0.2, 0.4, 0.4, 0)   # a conflicted path's reset, retried on a held index lock


def rebase_dirs(repo):
    return [d for d in ("rebase-merge", "rebase-apply") if (repo / ".git" / d).exists()]


def stash_top(repo):
    return git(repo, "rev-parse", "-q", "--verify", "refs/stash").stdout.strip()


def stored(repo, before, paths, stashed, how=APPLY, saved=()):
    """Add (paths, sha, how, saved) to `stashed` when refs/stash gained an autostash entry since `before`."""
    after = stash_top(repo)
    if after and after != before and git(repo, "log", "-g", "-1", "--format=%gs", "refs/stash").stdout.strip() == "autostash":
        listed = paths or names(git(repo, "diff", "--name-only", "-z", f"{after}^1", after).stdout)
        stashed.append((listed, after, how, list(saved)))


def unstored(name, out, stashed, had):
    """When git printed `cannot store <sha>` (a parallel store held refs/stash.lock) and `stashed` gained
    nothing since it held `had` entries, add a whole note naming the change's commit: git exits 0 there,
    and the change is otherwise in an unreachable commit alone (the review of 2026-12-09, probed on 2.43)."""
    said = re.search(r"cannot store ([0-9a-f]{7,40})", out or "", re.I)
    if said and len(stashed) == had:
        sha = said.group(1)[:12]
        stashed.append(f"{name}: uncommitted changes git's autostash set aside could not be stored in the stash — "
                       f"its change is commit {sha} (git stash store -m autostash {sha}, then apply it)")


def keep_blob(repo, p, saved):
    """Write the tree's copy of `p` as a blob and add `p=blob` to `saved` unless it is there already.
    False only when a file that stands could not be written: the caller then leaves it as it is."""
    if not os.path.lexists(repo / p):
        return True
    blob = git(repo, "hash-object", "-w", "--", p).stdout.strip()
    if not blob:
        return False
    said = f"{p}={blob[:12]}"
    if said not in saved:
        saved.append(said)
    return True


def reset_conflicted(repo, paths):
    """The autostash would not re-apply: git keeps the whole change in the stash and leaves these
    paths unmerged, markers in them, with no MERGE_HEAD for usable() to see. Each goes back to
    HEAD, or out of the tree where HEAD has none (origin deleted it), one by one: a checkout of
    them all fails as a whole on the first path HEAD lacks. The tree's copy is written as a blob right
    before each try, named in the note: a parallel session's write since git's apply, or in a wait on
    the index lock, is in no stash entry. One that cannot be written is left unmerged, never reset.
    Returns those blobs as `path=blob` (rebase())."""
    saved = []
    for p in paths:
        done = False
        in_head = not git(repo, "cat-file", "-e", f"HEAD:{p}").returncode
        for wait in RESET_WAITS:   # a parallel `git add` or status holds the index lock for moments
            if not keep_blob(repo, p, saved):
                break
            if in_head:   # literal names: a path starting `:` would be pathspec magic
                done = not git(repo, "--literal-pathspecs", "checkout", "HEAD", "--", p).returncode
            else:
                done = not git(repo, "--literal-pathspecs", "rm", "--cached", "-q", "--", p).returncode
            if done:
                break
            time.sleep(wait)
        if done and not in_head and keep_blob(repo, p, saved):
            try:
                (repo / p).unlink()
            except OSError:
                pass
    return saved


def abort_ours(repo, name, stashed):
    """Abort the conflicting rebase rebase() started, retried on a held index lock; returns its note.
    Adds to `stashed` what the abort stored, the blobs of what a retried abort reset, or a Stuck note
    where the rebase stays open."""
    top, had = stash_top(repo), len(stashed)
    at_stop, saved = [], []
    for p in unmerged(repo):   # the conflicted files as the rebase left them: only a write since is worth naming
        keep_blob(repo, p, at_stop)
    a = git(repo, "rebase", "--abort")
    out = a.stdout + a.stderr
    # A held index lock fails the abort ("could not move back"): the rebase stays open, HEAD
    # detached, usable() then skips the vault on every SessionEnd and no heal takes a stopped
    # rebase. Retried as reset_conflicted retries, then named in a line of its own (STUCK_WHY,
    # never held by the day's push line), the one notice there will be (the landing review, 2026-12-11).
    for wait in RESET_WAITS:
        if not rebase_dirs(repo):
            break
        time.sleep(wait)
        # Each tracked file that differs from the index, as a blob: the abort resets them all, and a
        # parallel session may have written one in the wait. One that cannot be written ends the retries.
        if not all([keep_blob(repo, p, saved) for p in names(git(repo, "diff", "--name-only", "-z").stdout)]):
            break
        a = git(repo, "rebase", "--abort")
        out += a.stdout + a.stderr
    # The abort resets the tree to the old HEAD (a write made before the first try is lost, as on main)
    # and re-applies the autostash, or, where it will not apply, stores it instead: named, in
    # words of its own, as main is back where it was, never on origin's.
    stored(repo, top, [], stashed, how=BACK)
    unstored(name, out, stashed, had)
    late = [b for b in saved if b not in at_stop]
    if late and not rebase_dirs(repo):
        stashed.append(f"{name}: aborting the conflicting rebase onto origin took more than one try and reset "
                       f"tracked files written meanwhile; their copies are blobs {', '.join(late)} "
                       f"(git cat-file -p <blob>)")
    if rebase_dirs(repo):
        # The remedy resets no file: a hand `rebase --abort` would drop every tracked record sessions
        # wrote since the stop, and `rebase --continue` refuses over them (the landing review's round 2,
        # probed on git 2.54); finish-stuck-rebase replays the rest and keeps them as dirt.
        tail = (f"then {FINISH_STUCK} {repo}, which resets no file" if FINISH_STUCK.exists()
                else "then replay the rest of the rebase without resetting the tree")
        stashed.append(Stuck(
            f"{name}: the conflicting rebase onto origin could not be aborted — "
            f"{one_line(a.stderr or a.stdout, 120) or 'git gave no reason'}; main is left mid-rebase, "
            f"HEAD detached, and every SessionEnd skips the vault until a hand settles it: resolve what "
            f"`git -C {repo} diff --name-only --diff-filter=U` lists, add it, `git -C {repo} commit --no-edit`, "
            f"{tail}. A `rebase --abort` instead resets every tracked record written since the stop"))
    return f"{name}: main diverged from origin and the rebase conflicts — resolve by hand"


def rebase(repo, name, stashed):
    """Rebase main onto origin/main with --autostash. Returns a note when it stops, OTHERS when a
    parallel session's rebase or merge holds the repo, else None; adds to `stashed` (paths, sha, how, saved)
    for an autostash git kept in the stash instead of re-applying, or a whole note for one it could not store."""
    if any((repo / ".git" / m).exists() for m in BUSY):
        return OTHERS
    before = stash_top(repo)
    head = git(repo, "rev-parse", "-q", "--verify", "HEAD").stdout.strip()
    try:
        return _rebase(repo, name, stashed, before, head)
    except subprocess.TimeoutExpired:
        if rebase_dirs(repo):   # ours: none stood a moment ago. A kill of this hook itself is left_open()'s
            stashed.append(Stuck(f"{name}: the rebase onto origin ran out of time and was cut; {open_words(repo)}"))
        raise


def open_words(repo):
    """What a rebase left open means, where its autostash is, and the first step: no file is reset."""
    try:
        made = (repo / ".git" / "rebase-merge" / "autostash").read_text().strip()
    except OSError:
        made = ""
    return ("main is left mid-rebase and every SessionEnd skips the vault until a hand settles it"
            + (f"; its autostash, changes the tree no longer holds, is commit {made[:12]} "
               f"(git show {made[:12]})" if made else "")
            + f" — read `git -C {repo} status` first; a `rebase --abort` resets every tracked record written since")


def left_open(repo):
    """A note for a rebase some run left open, HEAD detached, its folder untouched for STUCK_AGE (a hook
    killed mid-rebase names nothing itself, and usable() skips the vault from then on), or None."""
    d = repo / ".git" / "rebase-merge"
    try:
        if not d.is_dir() or not git(repo, "symbolic-ref", "-q", "HEAD").returncode:
            return None
        if time.time() - max(f.stat().st_mtime for f in (d, *d.iterdir())) < STUCK_AGE:
            return None
    except (OSError, subprocess.TimeoutExpired):
        return None
    return Stuck(f"{repo.name}: a rebase was left open; {open_words(repo)}")


def _rebase(repo, name, stashed, before, head):
    """rebase()'s work, from a repo with nothing open; `before` and `head` are the stash top and HEAD read then."""
    r = git(repo, "rebase", "-q", "--autostash", "origin/main", timeout=60)
    if r.returncode:
        # Ours when this call's rebase left the state: none existed a moment ago (checked above).
        # git refuses to start one over another's ("already a rebase-merge directory"), which then
        # also shows a state dir — so that refusal is read first, as the other session's.
        out = (r.stdout + r.stderr).lower()
        if "already a rebase-merge directory" in out or "already a rebase-apply directory" in out:
            return OTHERS
        # A rebase that died between making its autostash and writing the rest of its state (an index
        # lock at its reset: "could not reset --hard") leaves rebase-merge/ holding `autostash` alone,
        # which `rebase --abort` cannot read and usable() would then skip for good; `rebase --quit`
        # stores the autostash and clears it (probed, git 2.50.1). Ours only when the autostash was made
        # from the HEAD read above, as a stash commit's first parent is.
        half = repo / ".git" / "rebase-merge"
        if half.is_dir() and not (half / "head-name").exists() and (half / "autostash").exists():
            try:
                made = (half / "autostash").read_text().strip()
            except OSError:
                made = ""
            if not made or not head or git(repo, "rev-parse", "-q", "--verify", f"{made}^1").stdout.strip() != head:
                return OTHERS
            # Kept only where the tree still holds the autostash's own paths as it set them aside: git may
            # have reset them before it died (a pre-rebase refusal, "You have unstaged changes"), when the
            # entry is the only copy. Other paths are left out: a record written since says nothing of these.
            own = names(git(repo, "diff", "--name-only", "-z", f"{made}^1", made).stdout)
            # Literal names: a path starting `:` would be pathspec magic (the narrow round's review, 2026-12-08).
            kept = bool(own) and not git(repo, "--literal-pathspecs", "diff", "--quiet", made, "--", *own).returncode
            top, had = stash_top(repo), len(stashed)
            q = git(repo, "rebase", "--quit")
            stored(repo, top, [], stashed, how=KEPT if kept else GONE)
            if not kept:   # the tree still holds the change: the commit git could not store is a copy, and the next sweep takes it
                unstored(name, q.stdout + q.stderr, stashed, had)
            return f"{name}: the rebase onto origin could not start — {one_line(r.stderr or r.stdout, 120) or 'git gave no reason'}"
        if rebase_dirs(repo):
            return abort_ours(repo, name, stashed)
        # git may have made, and stored rather than re-applied, its autostash before it gave up.
        had = len(stashed)
        stored(repo, before, [], stashed, how=BACK)
        unstored(name, r.stdout + r.stderr, stashed, had)
        return f"{name}: the rebase onto origin could not start — {one_line(r.stderr or r.stdout, 120) or 'git gave no reason'}"
    paths = unmerged(repo)   # read whatever git said (its wording, its language): the index decides
    if paths:
        # The reset below drops the tree's change, so it runs only once git stored the autostash: a
        # `stash store` that failed (a parallel store's refs/stash.lock) exits 0 too, the change then
        # in a dangling commit alone. Left unmerged and named instead, with the sha git printed.
        top = stash_top(repo)
        if not top or top == before or git(repo, "log", "-g", "-1", "--format=%gs", "refs/stash").stdout.strip() != "autostash":
            said = re.search(r"cannot store ([0-9a-f]{7,40})", r.stdout + r.stderr, re.I)
            note = (f"{name}: {', '.join(paths[:4])} left unmerged after the autostash, which git could not store"
                    + (f" (its change is commit {said.group(1)[:12]})" if said else "")
                    + " — resolve by hand, nothing pushed")
            stashed.append(note)   # names where the change went: its own line, never held by the day's push line
            return note
        # `top` as just checked, never read again after the resets: another session may stash meanwhile.
        entry = (paths, top, APPLY, [])
        stashed.append(entry)
        entry[3].extend(reset_conflicted(repo, paths))
        left = unmerged(repo)
        if left:
            return Unmerged(f"{name}: {', '.join(left[:4])} left unmerged after the autostash — resolve by hand, nothing pushed")
        return None
    # git stored its autostash rather than re-applying it with no path unmerged: the tree changed under
    # the rebase and git would not apply over it.
    had = len(stashed)
    stored(repo, before, paths, stashed)
    unstored(name, r.stdout + r.stderr, stashed, had)
    return None


def post(note, why=PUSH_WHY, once=None):
    """Post to the bulletin. With `once`, a prefix: no line when today already has one with this
    why starting so (the push notes: one per repo per day, whatever the cause)."""
    note = note.replace("·", "-")   # the bulletin's field separator: a path holding it would void the line
    try:
        subprocess.run([sys.executable, str(BULLETIN), "--post", why, note, *(("--once", once) if once else ())],
                       capture_output=True, text=True, timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


def host():
    """This Mac's name as the core gives it, else the socket's short one."""
    c = atlaslib.core()
    try:
        return (c.host_name() if c else "") or socket.gethostname().split(".")[0].lower()
    except (OSError, ValueError, subprocess.SubprocessError):
        return socket.gethostname().split(".")[0].lower()


class Lines:
    """main()'s `parked`: each (why, line) is posted as it is appended, its repo's name followed by
    this Mac's. The line names a stash entry, a commit or a state no other Mac has, and the bulletin
    reaches them all (the landing review, 2026-12-12). `daily`: at most one a day under that why."""

    def __init__(self, repo):
        self.name, self.at = repo.name, f"{repo.name} on {host()}: "

    def append(self, item, daily=False):
        why, line = item
        head = f"{self.name}: "
        line = self.at + (line[len(head):] if line.startswith(head) else line)
        post(line, why=why, once=self.at if daily or why == UNMERGED_WHY else None)


def hold(repo, wait=LOCK_WAIT):
    """One SessionEnd at a time on this Mac: an exclusive flock on the vault's git dir, held until the
    process ends. Two hooks' rebases can otherwise read each other's state as their own (both read
    one HEAD) and quit or abort it, leaving HEAD detached (the vault-push landing review, 2026-12-08).
    Returns the open file, or None once `wait` seconds pass; a lock that cannot be made at all
    (no git dir, a read-only one) is no reason to skip the push: an object stands in."""
    try:
        f = open(repo / ".git" / "vault_commit.lock", "a")
    except OSError:
        return object()
    end = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError as e:
            if e.errno not in (errno.EWOULDBLOCK, errno.EAGAIN):   # no lock to be had here (ENOLCK on NFS): as above
                f.close()
                return object()
            if time.monotonic() >= end:
                f.close()
                return None
            time.sleep(0.1)


def main() -> int:
    try:
        sys.stdin.read()  # the event payload; nothing in it changes what we do
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    if VAULT is None:
        print(atlaslib.missing("vault"), file=sys.stderr)
        return 0
    lock = hold(VAULT)
    if lock is None:
        return 0   # another SessionEnd here holds the vault: its next sweep, if any, else the next SessionEnd, takes our dirt
    lines = Lines(VAULT)   # each names where a change went: never held by the day's push line
    stuck = left_open(VAULT)
    if stuck:
        lines.append((STUCK_WHY, stuck), daily=True)
    sweep(VAULT)
    for repo in (VAULT,):  # the layer launches through its PRs; its main is never pushed from here
        note = push_main(repo, lines)
        if note:
            post(note, once=f"{repo.name}: ")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"vault_commit: {e}", file=sys.stderr)
        sys.exit(0)
