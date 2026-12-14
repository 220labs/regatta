"""Per-call policy snapshots for secrets_guard's supervised checks and text-only fallback, and its wall budget
and verdict relay (loaded before the fork, from the guard's own folder).

Only completed policy reads and discovered policy roots are sent to the parent, never credential files.
The parent consumes these records itself, relaying only the hook's verdict to the caller.
"""
import json
import os
import sys
from functools import wraps
from pathlib import Path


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
