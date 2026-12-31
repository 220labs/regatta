"""health's primary-checkout pass, shared by the daily job and the fleet sweep.

No directory walk: configured paths, registry keys and the node's clone manifest only.
Confidential paths are filtered before even looking for .git. Git and network calls
are bounded; uncertainty about a lock's owner always leaves the lock alone.
"""
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shutil
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

import find_core
sys.path.insert(0, find_core.hooks())
import common

BUSY = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
GIT_ENV = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
           "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
LOCK_AGE, ALARM_AGE, INTERVAL, PASS_BUDGET, CALL_TIMEOUT = 3600, 7200, 600, 120, 60
BUDGET_CAUSE = "pass budget"
_DEADLINE = None
_now = time.monotonic   # the budget's clock, one name a test can patch


class _BudgetExceeded(BaseException):
    """Raised when a pass exceeds its total wall budget; inherits BaseException so per-repo handlers keep it."""


def pass_budget() -> float:
    raw = os.environ.get("HEALTH_FF_BUDGET", "").strip()
    if not raw:
        return float(PASS_BUDGET)
    try:
        val = float(raw)
        return val if 0 < val <= 86400 else float(PASS_BUDGET)
    except ValueError:
        return float(PASS_BUDGET)


def run(args, timeout=CALL_TIMEOUT, **kw):
    deadline = _DEADLINE
    capped = False
    if deadline is not None:
        left = deadline - _now()
        if left <= 0:
            raise _BudgetExceeded()
        if left < timeout:
            timeout = left
            capped = True
    # no COLUMNS: a piped ps cuts its lines to an exported width
    env = {k: v for k, v in os.environ.items() if k not in GIT_ENV and k != "COLUMNS"}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", LC_ALL="C")   # C: git's own words, which in_the_way reads
    try:
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              encoding="utf-8", errors="surrogateescape",  # a non-UTF-8 path never raises
                              start_new_session=True, env=env, **kw) as proc:
            try:
                out, err = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                # Killing git alone leaves ssh/remote helpers holding the log pipes,
                # and communicate would then wait forever. Only our own group dies.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                out, err = proc.communicate()
                if capped:
                    raise _BudgetExceeded()
                return subprocess.CompletedProcess(args, 124, out, "timeout: " + err)
            return subprocess.CompletedProcess(args, proc.returncode, out, err)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(args, 124, "", type(exc).__name__)


def git(repo, *args):
    return run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                "-c", "merge.autoStash=false", "-C", str(repo), *args])


def candidates():
    reg, torn = common.read_registry()
    if torn:
        print("ff: registry unreadable — nothing opened")
        return []
    # A scope node with no registry yet (a fresh node, before the overlay's --config writes it) cannot tell
    # which of its clones are confidential: its manifest is left unopened, as the node payload's
    # registry_ready refuses it (the landing review, D-pick A). lighthouse/ff and the roots still move.
    manifest = True
    if reg is None:
        scope, why = common._node_key(common.NODE_KEY + "scope")
        if why or any(x.strip() for x in scope or []):
            print("ff: no registry on a scope node — its clones not opened")
            manifest = False
    reg = reg or {}
    # Put the checkout this job runs from (regatta's own) first so a slow sibling cannot
    # exhaust the pass budget before the sweep's own code fast-forwards.
    regatta = common.regatta_root()
    paths = [regatta] if regatta else []
    paths += list(common.config_lines("lighthouse/ff") or [])
    paths += [common.PROJECTS / k for k in reg.get("repos", {})]
    # A node rendered before a new registry row still carries its clone manifest.
    for line in (common.config_lines("wharf-runs/node/clones") or []) if manifest else []:
        if line.split():
            paths.append(common.PROJECTS / line.split()[0])
    overlay = common.overlay_root()
    if overlay:
        paths.append(overlay)
    layer = common.config_lines("atlas/layer") or []
    if len(layer) >= 2 and layer[1].strip():
        paths.append(layer[1].strip())
    scopes = common.confidential_scopes(reg=reg)
    # scope_match enumerates confidential worktrees with git: this pass must not
    # open them at all. Judge registry names and lexical roots instead.
    entries = [e for sc in scopes.values() for e in sc.get("repos", [])]
    roots = [Path(e).expanduser() if e.startswith(("/", "~")) else common.PROJECTS / e
             for e in entries if not any(c in e for c in "*?[")]
    # A confidential checkout may be a symlink. Collect every discovered root
    # before filtering aliases: a node's manifest can precede its registry row.
    roots += [common.PROJECTS / k for k in reg.get("repos", {})
              if any(common.entry_takes(e, k) for e in entries)]
    for value in paths:
        p = Path(value).expanduser()
        if p.is_absolute() and any(common.entry_takes(e, common.repo_key(p) or "") for e in entries):
            roots.append(p)
    roots = {str(p) for p in roots} | {os.path.realpath(p) for p in roots}
    out, seen = [], set()
    for value in paths:
        p = Path(value).expanduser()
        if not p.is_absolute():
            print("ff: relative checkout path — left")
            continue
        # Judge both spellings before inspecting a git directory.
        forms = (str(p), os.path.realpath(p))
        if any(f == r or f.startswith(r + os.sep) for r in roots for f in forms) or any(
                common.entry_takes(e, common.repo_key(f) or "")
                for e in entries for f in forms):
            continue   # no confidential names in the shared sweep log either
        p = Path(forms[1])
        if p in seen:
            continue
        seen.add(p)
        out.append(p)
    if not regatta and out:
        try:
            cwd = Path(os.path.realpath(os.getcwd()))
        except OSError:
            cwd = None
        if cwd in out:
            out.remove(cwd)
            out.insert(0, cwd)
    return out


def etime_seconds(text):
    """`ps -o etime` ([[dd-]hh:]mm:ss) in seconds; None when it does not read."""
    try:
        days, _, rest = text.strip().rpartition("-")
        parts = [int(x) for x in rest.split(":")]
        if not 2 <= len(parts) <= 3:
            return None
        while len(parts) < 3:
            parts.insert(0, 0)
        return (int(days) if days else 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]
    except ValueError:
        return None


def git_idle(repo, since=None):
    """True only after a successful process census with no git process that may own a lock.

    Git can use -C, --git-dir or inherited environment from any cwd, so the census is
    host-wide. A lock is written by the git that holds it, so a git started after the
    lock's mtime (`since`, epoch seconds) cannot own it: an owner Mac always runs some
    git (maintenance, fetches, hooks), and a rule of "no git at all" never repaired a
    lock there (the landing review, round 2). Without `since`, any git holds it.
    A refused ps, or an age that does not read, is unknown, never permission to unlink.
    """
    ps = run(["ps", "-axo", "etime=,comm="])
    if ps.returncode:
        return False
    wall = time.time()
    for line in ps.stdout.splitlines():
        etime, _, comm = line.strip().partition(" ")
        name = Path(comm.strip()).name
        if name != "git" and not name.startswith("git-"):
            continue
        if since is None:
            return False
        age = etime_seconds(etime)
        # Whole-second ages: a git started within a few seconds of the lock may own it.
        if age is None or wall - age <= since + 5:
            return False
    return True


def locks(repo, now):
    gd = repo / ".git"
    found = [gd / n for n in ("index.lock", "HEAD.lock", "packed-refs.lock", "shallow.lock", "config.lock", "FETCH_HEAD.lock")]
    refs = gd / "refs"
    if refs.is_symlink():
        return ["refs is a symlink — ownership unknown"]
    # Do not follow symlink directories or inspect another worktree's private git dir.
    for root, dirs, files in os.walk(refs, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
        found += [Path(root) / f for f in files if f.endswith(".lock")]
    return [str(p.relative_to(gd)) for p in found if lock_held(repo, p, now, lambda at: git_idle(repo, at))]


def lock_held(repo, p, now, idle, links=False):
    """False once no lock stands at P: none was there, or a leftover one was removed. A leftover is a plain file past
    LOCK_AGE whose writer IDLE(its mtime) says is gone; every doubt leaves it, held. A second name of the same file is a
    doubt too, unless LINKS."""
    try:
        before = p.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(before.st_mode) or (before.st_nlink != 1 and not links)
            or now - before.st_mtime <= LOCK_AGE or not idle(before.st_mtime)):
        return True
    # Re-read just before removal: a replaced or refreshed lock belongs to a later operation.
    try:
        after = p.lstat()
        if (before.st_ino, before.st_mtime_ns, before.st_size) != (after.st_ino, after.st_mtime_ns, after.st_size):
            return True
        p.unlink()
        print("ff %s: removed stale git lock %s" % (repo.name, p.relative_to(repo / ".git")))
    except FileNotFoundError:
        pass
    return False


# The locks git's own upkeep takes in the object store. A killed one leaves its lock, and from then on every
# `git maintenance run --auto` in that repo exits 0 having done nothing and said nothing: one Mac's checkout went four
# weeks so, to 789 packs and 188,692 loose objects, each history question took 150 ms for 17, and the fleet queue's
# sweep an hour for minutes (issue sweep-serial-judge). Five more checkouts on two Macs held one.
STORE_LOCKS = ("objects/maintenance.lock", "objects/info/commit-graph.lock",
               "objects/info/commit-graphs/commit-graph-chain.lock", "objects/pack/multi-pack-index.lock")
UPKEEP = {"maintenance", "gc", "repack", "pack-objects", "multi-pack-index", "commit-graph", "prune", "prune-packed"}


def upkeep_idle(_since=None):
    """True only after a successful process census with no git upkeep running, whatever its age or repo. An age proves
    nothing here, unlike git_idle: a detached `maintenance run` takes its lock and then forks, so the process that
    holds it is younger than it. Any other git, a fetch or a status, never takes these locks (a fetch does the
    commit-graph's under fetch.writeCommitGraph, off by default, and never for an hour).
    The program is read from comm, whose whole rest of the line is one path, spaces and all; only a git's own arguments
    are then read, so a process that merely quotes a git command holds nothing."""
    ps = run(["ps", "-ww", "-axo", "pid=,comm="])
    if ps.returncode or not ps.stdout.strip():
        return False
    pids = []
    for line in ps.stdout.splitlines():
        pid, _, comm = line.strip().partition(" ")
        name = Path(comm.strip()).name
        if name == "git" or name.startswith("git-"):
            pids.append(pid)
    if not pids:
        return True
    ps = run(["ps", "-ww", "-o", "args=", "-p", ",".join(pids)])
    if ps.returncode or not ps.stdout.strip():
        return False   # all gone since, or refused: the next pass asks again
    return not any(Path(w).name.removeprefix("git-") in UPKEEP for w in ps.stdout.split())


def free_store_locks(repo, now):
    """Remove STORE_LOCKS a killed upkeep left, so git's own upkeep runs again (the fetch this pass makes next starts
    it). One that stays is no cause to hold the checkout back: none of them stops a fast-forward, nor a fetch unless
    fetch.writeCommitGraph is on. A clone of a local repo hard-links its whole store, a leftover lock with it: each copy
    then holds a name of the one file, and taking this one's away leaves the other's."""
    gd = repo / ".git"
    for name in STORE_LOCKS:
        p = gd / name
        if os.path.realpath(p.parent) != os.path.join(os.path.realpath(gd), os.path.dirname(name)):
            continue   # a store shared by link: another checkout's to judge
        try:
            lock_held(repo, p, now, upkeep_idle, links=True)
        except OSError as exc:   # a store this login may not write
            print("ff %s: %s not judged (%s)" % (repo.name, name, type(exc).__name__))


_MERGE_LEFTOVER = re.compile(r"\.merge_file_[A-Za-z0-9]{6}")


def _drop_merge_leftovers(porcelain_z: str) -> str:
    """Drop untracked root-level git merge temp files (`.merge_file_XXXXXX`) from `status --porcelain -z`."""
    kept, skip = [], False
    for item in porcelain_z.split("\0"):
        if skip:
            kept.append(item)
            skip = False
            continue
        if item.startswith("?? ") and _MERGE_LEFTOVER.fullmatch(item[3:]):
            continue
        kept.append(item)
        if len(item) > 3 and (item[0] in "RC" or item[1] in "RC"):
            skip = True
    return "\0".join(kept)


def _drop_session_worktrees(repo, porcelain_z):
    """Drop the untracked session worktree folder from `status --porcelain -z`, where a repo's own ignore rules do
    not name it; None when git cannot list what else `.claude` holds. The answer is filtered and no ignore rule is
    written: git overwrites or deletes an ignored file in a fast-forward but refuses over an untracked one, so
    session work survives a tip that adds something there, and an Antigravity turn in a sibling worktree reads any
    change under .git/info as tampering (the landing review, 2026-12-27)."""
    kept, skip = [], False
    for item in porcelain_z.split("\0"):
        if skip:
            kept.append(item)
            skip = False
            continue
        if item.startswith("?? .claude/worktrees/"):
            continue
        if item == "?? .claude/":   # nothing in it is tracked, so status names the parent alone: list the rest
            rest = git(repo, "ls-files", "-z", "--others", "--exclude-standard", "--directory",
                       "--no-empty-directory", "--exclude=/.claude/worktrees/", "--", ".claude")
            if rest.returncode:
                return None
            kept += ["?? " + name for name in rest.stdout.split("\0") if name]
            continue
        kept.append(item)
        if len(item) > 3 and (item[0] in "RC" or item[1] in "RC"):
            skip = True
    return "\0".join(kept)


def gated_dirt(repo):
    """Dirt that keeps main from a fast-forward: sync.py's gated_dirt, so dirt under a repo's
    in_place records does not stop it (the owner's D3, 2026-09-29: git refuses a fast-forward
    that would overwrite a dirty file by itself), as health's bash `ff` did. Untracked root-level
    `.merge_file_XXXXXX` git merge leftovers are dropped with sync.py loaded and without it (and
    never deleted), and so is the untracked session worktree folder. Without wharf's sync.py any
    other dirt stops it; None when the status cannot be read."""
    # sync.py lends its rule only: the status runs through this file's git(), with optional
    # locks off, so a ten-minute pass never takes a primary's index.lock (the landing review,
    # round 2: sync's own git() rewrote .git/index each pass), and a failed status reads None.
    entries, dirty_paths = [], None
    path = common.tool("sync.py")
    if path:
        try:
            if "sync" not in _SYNC:
                from importlib.machinery import SourceFileLoader
                loader = SourceFileLoader("sync_for_health", str(path))
                mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
                loader.exec_module(mod)
                _SYNC["sync"] = mod
            entries = list(_SYNC["sync"].in_place_entries(Path(repo)))
            dirty_paths = _SYNC["sync"].dirty_paths
        except Exception as exc:
            print("ff %s: sync.py would not load (%s) — any dirt stops it" % (Path(repo).name, type(exc).__name__))
            entries, dirty_paths = [], None
    st = git(repo, "status", "--porcelain", "-z", "--untracked-files=normal")
    if st.returncode:
        return None
    filtered = _drop_session_worktrees(repo, _drop_merge_leftovers(st.stdout))
    if filtered is None:
        return None
    if dirty_paths is None:
        return [r for r in filtered.split("\0") if r.strip()]
    return [r for r in dirty_paths(filtered)
            if not any(r.rstrip("/") == e or r.startswith(e + "/") for e in entries)]


_SYNC = {}


def in_place_blockers(repo, ref):
    """sync.py's ff_in_place_blockers through this file's git(): the paths under the repo's in_place records that
    `ref` adds and this checkout holds with other bytes, which the pass refuses to overwrite, naming them
    (evolve-in-place-followups, 2026-11-29); [] for a repo without in_place, or where every such copy matches.
    None when it cannot judge: sync.py did not load (or lacks the rule) and the repo's workflow.json names
    in_place, or the rule failed; the merge then keeps every ignored file. A repo naming no in_place takes git's
    default either way."""
    mod = _SYNC.get("sync")
    try:
        if mod and hasattr(mod, "ff_in_place_blockers"):
            return mod.ff_in_place_blockers(Path(repo), ref, run=git)
    except Exception:  # noqa: BLE001  # cq: broad-except a rule that fails keeps every ignored file
        return None
    try:
        v = json.loads((Path(repo) / ".claude" / "workflow.json").read_text()).get("in_place")
    except (OSError, ValueError, AttributeError):
        return []
    return None if isinstance(v, list) and v else []


def settle_in_place(repo, ref):
    """sync.py's ff_settle_in_place through this file's git(): each tracked in_place file held modified here with
    exactly `ref`'s entry is staged, so the merge goes through rather than refusing over it (evolve-in-place's
    landing review, 2026-12-03). Nothing without sync.py, or where the rule fails: git then refuses over the file,
    as before. The paths staged."""
    mod = _SYNC.get("sync")
    try:
        if mod and hasattr(mod, "ff_settle_in_place") and hasattr(mod, "ff_unsettle_in_place"):
            return mod.ff_settle_in_place(Path(repo), ref, run=git)
    except Exception:  # noqa: BLE001  # cq: broad-except a rule that fails leaves git's own refusal
        pass
    return []


def unsettle_in_place(repo, ref, paths):
    """sync.py's ff_unsettle_in_place through this file's git(): a merge that did not go through gives the staged
    paths their HEAD entry back, so the next pass judges them afresh (the landing review's third round)."""
    mod = _SYNC.get("sync")
    try:
        if mod and hasattr(mod, "ff_unsettle_in_place"):   # the record's paths too, where paths is empty
            mod.ff_unsettle_in_place(Path(repo), ref, paths, run=git)
    except Exception:  # noqa: BLE001  # cq: broad-except the record stays, and the next settle gives it back
        pass


def forget_settled(repo):
    """sync.py's ff_settle_forget through this file's git(): after a merge that went through, the record of what
    the settle staged is dropped (the landing review's fourth round)."""
    mod = _SYNC.get("sync")
    try:
        if mod and hasattr(mod, "ff_settle_forget"):
            mod.ff_settle_forget(Path(repo), run=git)
    except Exception:  # noqa: BLE001  # cq: broad-except a stale record is given back only where it still matches
        pass


def in_the_way(stderr):
    """The untracked or ignored paths a refused merge names under git's untracked-files message (sync.py's
    ignored_in_the_way, read here without it); [] for any other refusal, local changes to tracked files included."""
    out, on = [], False
    for ln in (stderr or "").splitlines():
        if "untracked working tree files would be overwritten by merge" in ln:
            on = True
        elif on and ln.startswith("\t") and ln.strip():
            out.append(ln.strip())
        elif on:
            on = False
    return out

# Causes that never alarm: nothing a person could fix makes such a checkout a primary this pass moves.
QUIET = ("not a primary repo", "no primary on origin")


def primary(repo):
    """The repo's primary branch, by the core's rule (common.primary_branch): its workflow.json "main", else
    origin's HEAD, else `main`. Read here through the pass's own scrubbed git, so the caller's GIT_DIR never
    names another checkout's default (the finish review: a registry repo on `master` read as "fetch failed")."""
    try:
        v = json.loads((Path(repo) / ".claude" / "workflow.json").read_text(encoding="utf-8")).get("main")
        if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9._/-]+", v) and not v.startswith("-"):
            return v
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    h = git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    h = h.stdout.strip() if not h.returncode else ""
    return h.split("/", 1)[1] if "/" in h else "main"


def inspect(repo, now):
    """(cause, behind, detail). A failed fetch reports a cached distance explicitly."""
    global _DEADLINE
    gd = repo / ".git"
    if gd.is_symlink() or not gd.is_dir():
        return "not a primary repo", None, "not a repo or linked worktree — left"
    held = locks(repo, now)
    free_store_locks(repo, now)
    head = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = head.stdout.strip()
    busy = next((m for m in BUSY if (gd / m).exists()), None)
    main = primary(repo)
    if git(repo, "config", "--get", "remote.origin.url").returncode:
        return "no primary on origin", None, "no origin — left"
    # A fetch the budget cut would leave a tmp_pack behind (or, in its ref window, a lock locks() then holds for an
    # hour): with less than one call's bound left the repo is skipped before its fetch starts, as before the merge.
    if not held and not busy and _DEADLINE is not None and _DEADLINE - _now() < CALL_TIMEOUT:
        raise _BudgetExceeded()
    fetched = (git(repo, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (main, main))
               if not held and not busy else None)
    if fetched is not None and fetched.returncode and "couldn't find remote ref" in fetched.stderr:
        return "no primary on origin", None, "origin has no %s — left" % main
    counts = git(repo, "rev-list", "--left-right", "--count", "HEAD...origin/%s" % main)
    try:
        ahead, behind = map(int, counts.stdout.split()) if not counts.returncode else (None, None)
    except ValueError:
        ahead, behind = None, None
    if held:
        return "git lock", behind, "git lock left: %s (distance cached)" % ", ".join(held)
    if busy:
        return "git busy", behind, "%s in progress — left (distance cached)" % busy
    if fetched.returncode:
        return "fetch failed", behind, "fetch failed — left (distance cached)"
    if branch != main:
        return "not on main", behind, "not on %s — left" % main
    dirty = gated_dirt(repo)
    if dirty is None:
        return "status failed", behind, "could not read checkout status — left"
    if dirty:
        return "uncommitted changes", behind, "uncommitted changes — left"
    if ahead is None:
        return "history unreadable", behind, "could not compare origin/%s — left" % main
    if ahead:
        return "diverged", behind, "could not fast-forward (diverged, or git busy) — left"
    before = git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
    if behind:
        # Recheck the branch and dirt after the fetch, before touching the primary checkout.
        again = gated_dirt(repo)
        if (git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() != main
                or again is None or again):
            return "checkout changed", behind, "checkout changed during pass — left"
        # one tip for every step: a fetch meanwhile moves origin/<main>, and a give-back judged against a newer ref
        # would skip what was staged (the landing review's fourth round)
        tip = git(repo, "rev-parse", "-q", "--verify", "origin/%s^{commit}" % main).stdout.strip() or "origin/%s" % main
        blockers = in_place_blockers(repo, tip)
        if blockers:
            return "fast-forward failed", behind, ("origin/%s tracks %s, held here untracked or git-ignored — "
                                                   "move it aside, or land it; left" % (main, ", ".join(blockers[:5])))
        # The tree-moving steps are never cut by the budget: a merge killed partway leaves index.lock, an
        # unmoved HEAD and half a tree, which no rollback can give back. With less than one call's bound
        # left the repo is skipped before anything is touched; otherwise each step keeps the 60 s bound.
        saved = _DEADLINE
        if saved is not None and saved - _now() < CALL_TIMEOUT:
            raise _BudgetExceeded()
        _DEADLINE = None
        try:
            took = settle_in_place(repo, tip)
            moved = git(repo, "-c", "core.quotePath=false", "merge", "-q", "--ff-only",
                        *(["--no-overwrite-ignore"] if blockers is None else []), tip)
            if moved.returncode:
                unsettle_in_place(repo, tip, took)
                kept = in_the_way(moved.stderr)
                if kept:
                    return "fast-forward failed", behind, ("origin/%s tracks %s, held here untracked or git-ignored — "
                                                           "move it aside, or land it; left" % (main, ", ".join(kept[:5])))
                return "fast-forward failed", behind, "could not fast-forward (diverged, or git busy) — left"
            forget_settled(repo)
            after = git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
        finally:
            _DEADLINE = saved
        return None, 0, "%s → %s%s" % (before, after, "; took in %s%s, which held origin's bytes" % (", ".join(took[:5]), " …" if len(took) > 5 else "")
                                       if took else "")
    return None, 0, "current"


def helm_ask():
    path = common.tool("ask")
    if not path:
        raise RuntimeError("helm's ask is not installed")
    from importlib.machinery import SourceFileLoader
    loader = SourceFileLoader("ask_for_health", str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


_HELMLIB = {}


def guarded(repo):
    """True when this repo's name may not leave the host: helm's guarded(), or its list unread (helm's
    guard_unread, which the stall road's issues fail closed on). An alarm then names host and cause alone,
    as stalls_tick's K6 does. Any failure to judge reads as guarded."""
    try:
        if "mod" not in _HELMLIB:
            path = common.tool("ask")
            if not path:
                raise RuntimeError("helm is not installed")
            sys.path.insert(0, str(Path(path).parent))
            import helmlib
            _HELMLIB["mod"] = helmlib
        h = _HELMLIB["mod"]
        return bool(h.guard_unread() or h.guarded(str(repo)))
    except Exception:   # noqa: BLE001
        return True


def alarm_title(repo, host, cause, hidden=False):
    ident = hashlib.sha256((str(repo) + "\0" + host + "\0" + cause).encode()).hexdigest()[:12]
    if hidden:
        return "Checkout stale on %s: %s in a guarded repo [%s]" % (host[:40], cause, ident)
    return "Checkout stale: %s on %s: %s [%s]" % (repo.name[:60], host[:40], cause, ident)


_ISSUE_CLASSES = {}


def _alarm_mentions(title) -> bool:
    """True unless S13's class table reads, classes TITLE and puts it in a machine's class (issue loop S22)."""
    try:
        path = Path(__file__).resolve().with_name("issue_classes.py")
        key = str(path)
        mod = _ISSUE_CLASSES.get(key)
        if mod is None and path.is_file():
            mod = common.load_source("issue_classes_ff", key)
            _ISSUE_CLASSES[key] = mod
    except (AttributeError, OSError, ImportError, ValueError, SyntaxError, RuntimeError):
        mod = None   # AttributeError: an older core has no load_source
    fn = getattr(mod, "should_mention", None)
    if not callable(fn):
        return True
    return bool(fn(title))


def find_alarm(ask, title):
    # GitHub decides whether an alarm exists, including during recovery after a
    # lost creation response or a lost local write of its receipt.
    repo, why = ask.logbook()
    if not repo:
        return None, why
    quiet_fn = getattr(ask, "quiet", None)
    titles = {title} | ({quiet_fn(title)} if callable(quiet_fn) and isinstance(quiet_fn(title), str) else set())
    page = 1
    while True:
        _, rows, why = ask.gh_api("GET", "/repos/%s/issues?state=open&per_page=100&labels=stall&page=%d" % (repo, page))
        if why or not isinstance(rows, list):
            return None, why or "alarm lookup unreadable"
        for row in rows:
            if row.get("title") in titles and "pull_request" not in row:
                return row["number"], None
        if len(rows) < 100:
            return None, None
        page += 1


def raise_alarm(ask, title, body):
    number, why = find_alarm(ask, title)
    if number or why:
        return number, why
    if not _alarm_mentions(title):
        return ask.issue_open(title, body, labels=("stall",), mention=False)
    return ask.issue_open(title, body, labels=("stall",))


def track(repo, result, old, now, host, ask_factory=helm_ask, guard=None):
    cause, behind, detail = result
    hidden = (guard or guarded)(repo)
    old = dict(old)
    issues = old["issues"] = dict(old.get("issues", {}))
    closing = dict(old.get("closing", {}))
    pending = set(old.get("pending", []))
    recovered = cause is None or (behind == 0 and cause in ("uncommitted changes", "not on main", "diverged"))
    # Older recovery states kept failed closes in issues without a current cause.
    # They owe reconciliation too; their receipt alone cannot vouch for an alarm.
    if not old.get("cause"):
        closing.update(issues)
        issues.clear()
    # The last durable state can predate the creation attempt entirely. Keep its
    # possible alarm even if another cause now blocks the checkout.
    previous = old.get("cause")
    if (previous and previous not in QUIET and previous not in issues and previous not in closing
            and now - old.get("since", now) > ALARM_AGE):
        pending.add(previous)
    if recovered:
        for key in sorted(pending):
            if key in issues or key in closing:
                pending.discard(key)
                continue
            try:
                try:
                    ask = ask_factory()
                except RuntimeError as exc:
                    if "not installed" not in str(exc):
                        raise
                    ask = None
                # No helm or no logbook here: no alarm could have been filed, so nothing is owed a close
                # (the finish review: such a receipt was retried every pass, for good).
                if ask is None or not ask.logbook()[0]:
                    pending.discard(key)
                    continue
                number, why = find_alarm(ask, alarm_title(repo, host, key, hidden))
                if why:
                    print("ff %s: recovery alarm lookup failed (%s); retry next pass" % (repo.name, why))
                    continue
                if number:
                    issues[key] = number
                pending.discard(key)
            except Exception as exc:
                print("ff %s: recovery alarm lookup failed (%s); retry next pass" % (repo.name, exc))
        closing.update(issues)
        issues.clear()
    # A failed close can have succeeded on GitHub. Check its state on every pass,
    # including a recurrence, before reusing it as an active alarm or retrying.
    for key, number in list(closing.items()):
        try:
            ask = ask_factory()
            logbook, why = ask.logbook()
            if not logbook:
                raise RuntimeError(why)
            _, row, why = ask.gh_api("GET", "/repos/%s/issues/%d" % (logbook, number))
            if why or not isinstance(row, dict) or row.get("state") not in ("open", "closed"):
                raise RuntimeError(why or "alarm state unreadable")
            if row["state"] == "open":
                if not recovered and key == cause:
                    issues[key] = number  # the recurring failure still has an open alarm
                else:
                    ok, why = ask.issue_state(number, "closed", "Cleared: %s on %s caught up with origin/main." % (
                        "the checkout" if hidden else repo, host))
                    if not ok:
                        raise RuntimeError(why)
            del closing[key]
        except Exception as exc:
            print("ff %s: alarm close pending (%s); retry next pass" % (repo.name, exc))
    if closing:
        old["closing"] = closing
    else:
        old.pop("closing", None)
    if recovered:
        result = {"issues": issues}
        if closing:
            result["closing"] = closing
        if pending:
            result["pending"] = sorted(pending)
        return result if issues or closing or pending else {}
    if old.get("cause") != cause:
        old.update(cause=cause, since=now)
    # A backwards clock never creates an instant alarm.
    if now < old.get("since", now):
        old["since"] = now
    if (now - old["since"] > ALARM_AGE and cause not in issues and cause not in closing and cause not in QUIET
            and (behind is None or behind > 0 or cause in ("fetch failed", "git lock", "git busy"))):
        distance = "%s commits behind" % behind if behind is not None else "distance unknown"
        title = alarm_title(repo, host, cause, hidden)
        what = ("A primary checkout in a guarded repo on `%s` cannot catch up: %s. %s; the sweep's log there "
                "names it.\n\n" % (host, cause, distance) if hidden else
                "Primary checkout `%s` on `%s` cannot catch up: %s. %s (%s).\n\n" % (repo, host, cause, distance, detail))
        body = (what + "Blocked for over two hours. The ten-minute `health --ff-only` pass retries and closes this alarm "
                "when the checkout catches up. Resolve dirt, branch or history by hand; no reset of the tree is attempted "
                "(only an in_place record holding origin's bytes is staged, and that staging given back when the "
                "merge does not go through).")
        pending.add(cause)
        try:
            number, why = raise_alarm(ask_factory(), title, body)
            if number:
                issues[cause] = number
                pending.discard(cause)
                print("ff %s: alarm #%d (%s)" % (repo.name, number, cause))
            else:
                print("ff %s: alarm not filed (%s); retry next pass" % (repo.name, why))
        except Exception as exc:
            print("ff %s: alarm not filed (%s); retry next pass" % (repo.name, exc))
    if pending:
        old["pending"] = sorted(pending)
    else:
        old.pop("pending", None)
    return old


def _low_priority() -> None:
    """Lower CPU and I/O priority for scheduled primary upkeep on Linux nodes (best-effort, never raises)."""
    if not sys.platform.startswith("linux"):
        return
    try:
        cur = os.nice(0)
        if cur < 15:
            os.nice(15 - cur)
    except OSError:
        cur = None
    ionice = shutil.which("ionice")
    if ionice and hasattr(os, "posix_spawn"):
        try:
            pid = os.posix_spawn(
                ionice, ["ionice", "-t", "-c", "2", "-n", "7", "-p", str(os.getpid())], os.environ,
                file_actions=[(os.POSIX_SPAWN_OPEN, 0, os.devnull, os.O_RDONLY, 0),
                              (os.POSIX_SPAWN_OPEN, 1, os.devnull, os.O_WRONLY, 0),
                              (os.POSIX_SPAWN_OPEN, 2, os.devnull, os.O_WRONLY, 0)],
            )
            os.waitpid(pid, 0)
        except OSError:
            return


def main(scheduled=False):
    global _DEADLINE
    if scheduled:
        _low_priority()
    root = Path(os.environ.get("HEALTH_LOG_DIR") or common.LOG_DIR)
    root.mkdir(parents=True, exist_ok=True)
    with (root / "health-ff.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("ff: previous pass still running — left")
            return 0
        path = root / "health-ff.json"
        try:
            state = json.loads(path.read_text())
        except FileNotFoundError:
            state = {}
        except (OSError, ValueError):
            print("ff: state unreadable — left for repair")
            return 2
        if not isinstance(state, dict) or not isinstance(state.get("at", 0), (int, float)):
            print("ff: state malformed — left for repair")
            return 2
        now = time.time()
        if scheduled and 0 <= now - state.get("at", 0) < INTERVAL - 60:  # a margin for start jitter
            return 0
        host = common.host_name()
        budget = pass_budget()
        deadline = _now() + budget
        repos = candidates()
        skipped = []
        try:
            for i, repo in enumerate(repos):
                # The first candidate is the checkout the sweep runs from: it keeps main's per-call bound
                # alone, so the sweep's own code catches up even when the rest of the pass is cut.
                if i and _now() >= deadline:
                    skipped = repos[i:]
                    break
                _DEADLINE = deadline if i else None
                try:
                    result = inspect(repo, now)
                    print("ff %s: %s" % (repo.name, result[2]))
                    state[str(repo)] = track(repo, result, state.get(str(repo), {}), now, host)
                except _BudgetExceeded:
                    skipped = repos[i:]
                    break
                except Exception as exc:  # one repo's surprise never stops the repos after it
                    print("ff %s: %s: %s — left" % (repo.name, type(exc).__name__, exc))
                    old = state.get(str(repo))
                    try:
                        state[str(repo)] = track(repo, ("checkout unreadable", None, str(exc)),
                                                 old if isinstance(old, dict) else {}, now, host)
                    except Exception as exc2:
                        print("ff %s: state not kept (%s: %s)" % (repo.name, type(exc2).__name__, exc2))
                # Persist each result: a later stalled repo must not discard an alarm's receipt.
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(state, indent=2) + "\n")
                tmp.replace(path)
        finally:
            _DEADLINE = None
        if skipped:
            print("ff: budget exceeded (%gs) — skipped %s" % (budget, ", ".join(r.name for r in skipped)))
        # A repo the budget keeps from a pass still reaches its alarm. One already stuck keeps its own cause, so
        # its clock holds when only some passes reach it; a quiet one stays quiet; any other is "pass budget".
        for repo in skipped:
            old = state.get(str(repo))
            old = old if isinstance(old, dict) else {}
            prev = old.get("cause")
            if prev in QUIET:
                continue
            cause = prev or BUDGET_CAUSE
            try:
                state[str(repo)] = track(repo, (cause, None, "not reached this pass: the %gs budget ran out" % budget),
                                         old, now, host)
            except Exception as exc:  # noqa: BLE001  # cq: broad-except one skipped repo's track() never stops the next
                print("ff %s: state not kept (%s: %s)" % (repo.name, type(exc).__name__, exc))
        state["at"] = now
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2) + "\n")
        tmp.replace(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(scheduled="--scheduled" in sys.argv[1:]))
