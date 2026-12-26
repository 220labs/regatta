"""Per-call policy snapshots for secrets_guard's supervised checks and text-only fallback, and its wall budget
and verdict relay (loaded before the fork, from the guard's own folder).

Only completed policy reads and discovered policy roots are sent to the parent, never credential files.
The parent consumes these records itself, relaying only the hook's verdict to the caller.
"""
import importlib.util
import json
import os
import re
import shlex
import signal
import stat
import sys
from functools import wraps
from pathlib import Path
from typing import Callable, Optional


def remember(cache, wire, key, value):
    if key in cache and cache[key] == value:
        return
    cache[key] = value
    if wire is None:
        return
    data = (json.dumps({"_policy": [key, value]}) + "\n").encode("utf-8")
    try:
        while data:
            data = data[os.write(wire, data):]
    except OSError:
        return   # the parent already stopped waiting; the child must not delay its caller


def read_policy(path, encoding, text_only, cache, wire):
    key = "file:" + os.fspath(path)   # preserve spelling: even expanding another user's ~ can query the filesystem
    if text_only:
        return cache.get(key, "")
    # os.path's expanduser leaves an unknown ~user as typed, a missing file as on main; Path.expanduser raises
    value = Path(os.path.expanduser(os.fspath(path))).read_text(encoding=encoding)
    remember(cache, wire, key, value)
    return value


def expand_home(path, cache, wire, text_only):
    """Expand once in the child; an unknown ~user stays literal after timeout."""
    key = "expand:" + path
    if key in cache:
        return cache[key]
    if text_only:
        home = os.environ.get("HOME")
        return home + path[1:] if home and (path == "~" or path.startswith("~/")) else path
    value = os.path.expanduser(path)
    remember(cache, wire, key, value)
    return value


def snapshot(context, paths=False, union=False):
    """Retain completed root discovery and resolved fence forms, including links outside a checkout. With `union`,
    past the budget the retained list is joined by the function's own text-only answer (a path as typed matches)."""
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            cache, wire, text_only = context()
            key = "roots:" + fn.__name__ + json.dumps([args, kwargs], default=str, sort_keys=True)
            if text_only and key in cache:
                if union:
                    return cache[key] + [f for f in fn(*args, **kwargs) if f not in cache[key]]
                return tuple(map(Path, cache[key])) if paths else cache[key]
            value = fn(*args, **kwargs)
            if not text_only:
                remember(cache, wire, key, list(map(str, value)) if paths else value)
            return value
        return wrapped
    return decorate


def worktrees(top: "str | os.PathLike") -> "list[str]":
    """What `git worktree list` names for TOP (the main checkout, then each linked one by path), read from git's own
    records and never by running git: one that hung outlived the budget, and the text-only fallback then knew no
    worktree outside a checkout. [] outside a repo. Never raises. The core's worktree_records(), copied since the guard
    imports no core (tests/hooks.sh proves the two and git agree)."""
    def read(*at):
        try:
            with open(os.path.join(*at), "rb") as f:
                return os.fsdecode(f.read().split(b"\0")[0].rstrip(b"\r\n"))   # as git: a path may end in a space
        except OSError:
            return ""
    top = os.path.realpath(top)
    for d in (top, *map(str, Path(top).parents)) if os.path.isdir(top) else ():   # as git climbs: TOP may be a repo's folder
        git = os.path.join(d, ".git")
        try:
            kind = os.stat(git).st_mode
        except (FileNotFoundError, NotADirectoryError):
            kind, git = 0, d   # maybe a bare repo
        except OSError:
            return []
        if stat.S_ISREG(kind):   # a linked worktree's or a submodule's: it names the folder
            named = read(git)
            git = os.path.join(d, named[len("gitdir: "):]) if named.startswith("gitdir: ") else git
        git = os.path.realpath(os.path.join(git, read(git, "commondir")))
        if all(os.path.lexists(os.path.join(git, n)) for n in ("HEAD", "objects", "refs")):
            break
        if kind and not stat.S_ISDIR(kind):   # git stops at a file that names no repo; a folder that is none it climbs past
            return []
    else:
        return []
    try:
        records = [os.path.join(git, "worktrees", n) for n in os.listdir(os.path.join(git, "worktrees"))]
    except OSError:   # no linked worktree
        records = []
    named = [(r, read(r, "gitdir")) for r in records]   # empty: half made, and git skips it too
    linked = sorted(os.path.normpath(os.path.join(r, at)) for r, at in named if at)   # may be relative to its record
    return [t[:-len("/.git")] if t.endswith("/.git") else t for t in [git] + linked]


DEFAULT_BUDGET = 5.0   # not D1's 2: a cold start on a busy Mac took over 1 s, and a false timeout weakens the guard


def budget() -> float:
    """Seconds the checks may take: SECRETS_GUARD_BUDGET for the tests; anything but a positive number below an
    hour means the default."""
    try:
        b = float(os.environ.get("SECRETS_GUARD_BUDGET") or DEFAULT_BUDGET)
    except ValueError:
        return DEFAULT_BUDGET
    return b if 0 < b < 3600 else DEFAULT_BUDGET   # nan fails both comparisons


def complete(got: bytes) -> bool:
    """`got` is one verdict, not a policy record."""
    try:
        answer = json.loads(got.decode("utf-8"))
        return isinstance(answer, dict) and "_policy" not in answer
    except ValueError:
        return False


def stop(pid: int) -> None:
    """Kill the child that overran the budget, with the git it waits on (it leads its own group), never waiting: one
    asleep in the kernel dies only once its call returns. Left alone, one still computing burns a core for an answer
    nobody reads, and the leftovers push the next calls past the budget too (about 60 of them, a load of 150,
    2026-12-22). The parent has not reaped it, so the pid is never a reused one. A caller that kills the hook's own
    group no longer reaches the child, which then ends with its checks."""
    for kill in (os.killpg, os.kill):   # the pid alone where it had not made its group yet
        try:
            return kill(pid, signal.SIGKILL)
        except OSError:
            continue


def relay(got: bytes, pid: int) -> None:
    """The child's verdict on stdout, and out: never back into the guard, whose import the child ran."""
    try:
        os.waitpid(pid, os.WNOHANG)   # reaped if gone; never waited for
    except OSError:
        pass
    try:
        sys.stdout.write(got.decode("utf-8", "replace") if complete(got) else "")
        sys.stdout.flush()
    finally:
        os._exit(0)


def topic_pattern(
    tools_dir: str,
    home_lines: list,
    expand: Callable[[str], str],
    text_only: bool,
    may_look: Callable[[str], bool],
) -> Optional[re.Pattern]:
    """The shared pickup seed-topic pattern from wharf-runs' lib/topicname.py, or None when absent."""
    if text_only:
        return None
    bases = [Path(tools_dir).parent / "wharf-runs"] + [
        Path(expand(h)) / "modules" / "wharf-runs" for h in home_lines[:1]]
    for base in bases:
        f = str(base / "lib" / "topicname.py")
        if may_look(f) and os.path.isfile(f):
            try:
                spec = importlib.util.spec_from_file_location("secrets_guard_topicname", f)
                if spec is None or spec.loader is None:
                    return None
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)   # cq: path-load wharf-runs' stdlib topicname, by its path
                pat = getattr(mod, "TOPIC_RE", None)
                return pat if isinstance(pat, re.Pattern) and isinstance(pat.pattern, str) else None
            except (Exception, SystemExit):   # cq: broad-except a broken peer file shuts the pickup door, never the guard
                return None
    return None


def path_spellings(path: str, resolved: str, resolve_fn: object, text_only: bool = False) -> set:
    """Absolute spellings of `path` that resolve to `resolved`: as found (no lexical `..` fold across a link),
    plus `normpath` only when it resolves to the same target."""
    if not path:
        return set()
    try:
        raw = path if os.path.isabs(path) else ("" if text_only else os.path.join(os.getcwd(), path))
    except OSError:
        return set()
    if not raw:
        return set()
    norm = os.path.normpath(raw)
    if norm != raw:
        try:
            if resolve_fn(norm) == resolved:
                return {raw, norm}
        except (OSError, ValueError, RecursionError, RuntimeError):
            return {raw}
    return {raw}


def home_prefixes(home: str, resolve_fn: object, text_only: bool = False) -> set:
    """Real and as-found spellings of `home`, each ending in `os.sep`, for `code_hit`'s `~`/`$HOME` forms."""
    if not home:
        return set()
    try:
        rhome = resolve_fn(home)
    except (OSError, ValueError, RecursionError, RuntimeError):
        return set()
    return {h.rstrip(os.sep) + os.sep for h in ({rhome} | path_spellings(home, rhome, resolve_fn, text_only)) if h}


def resolved(paths: list, resolve_fn: object, text_only: bool = False) -> tuple:
    """The rows' real paths, and the other spellings they were found by, both sorted. A row whose lookup raises (a
    link chain past realpath's recursion, a NUL in a registry home) drops only itself, never the whole wall."""
    rows, spelled = set(), set()
    for f in paths:
        try:
            r = resolve_fn(f)
        except (OSError, ValueError, RecursionError, RuntimeError):
            continue
        rows.add(r)
        spelled |= path_spellings(f, r, resolve_fn, text_only)
    return sorted(rows), sorted(spelled - rows)


ROAD = ("hand {owner} a paste step with `{secrets} paste --hand <file> <KEY>` (`--host` after them for this host's own file), "
        "which prints the line to hand and the `hand wait` to run in the background. It writes the config dir's regatta/secrets "
        "alone and knows a file there by its name: for a file in any other folder, name the key and the file and ask.")


def value_road(secrets, owner):
    """The refusal's sentence on how a value goes in. SECRETS: the core's tool by the path an allow rule names; a bare name,
    where the guard found none, matches no rule, so the road is then to ask. Filled by replace, never format: a brace in
    the path must not raise, which the hook's fail-open boundary would turn into an allow."""
    if not os.path.isabs(secrets):
        return "name the key and the file and ask."
    return ROAD.replace("{owner}", owner).replace("{secrets}", shlex.quote(secrets))


def _rg_reads_git_dir(top: str) -> bool:
    """ripgrep reads `info/exclude` where git does: `top/.git` is a real folder, or a linked worktree's
    gitfile whose gitdir holds `commondir`. A submodule's or a `--separate-git-dir` clone's gitfile is
    neither, and rg then ignores the exclude git honours (comms-s5's landing review)."""
    gitp = os.path.join(top, ".git")
    if os.path.isdir(gitp) and not os.path.islink(gitp):
        return True
    if not os.path.isfile(gitp) or os.path.islink(gitp):
        return False
    try:
        with open(gitp, encoding="utf-8") as f:
            line = f.readline().strip()
    except (OSError, UnicodeDecodeError):
        return False
    if not line.startswith("gitdir:"):
        return False
    gd = line[len("gitdir:"):].strip()
    gd = gd if os.path.isabs(gd) else os.path.join(top, gd)
    return os.path.isfile(os.path.join(gd, "commondir"))
