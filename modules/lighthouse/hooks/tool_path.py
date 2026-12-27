#!/usr/bin/env python3
"""SessionStart hook: put the host's package-manager tool directories on every session's Bash PATH.

Why (the overlay's lessons, "A session's PATH is its parent's"): a Claude session's Bash
tool takes PATH from the process that started `claude`, and no dotfile changes it. So a session
started with a bare PATH — bin/rc-hosts' Remote Control hosts until 2026-10-12, sshd's
`claude -p`, any starter yet to come — has /usr/bin:/bin:/usr/sbin:/sbin plus whatever its
parent wrote, and Homebrew's ffmpeg, gh, rclone and node read as "not installed". The
always-on Mac's bridge sessions concluded exactly that on 2026-10-12 and wrote a Swift decoder
instead.

Fixing each starter fixes the ones known; this reaches every one that runs the user hooks
(Claude Desktop's local agent mode does not). A SessionStart hook may
write shell lines to $CLAUDE_ENV_FILE, which Claude Code sources before each Bash command,
after the snapshot. Only the Bash tool's PATH changes; hooks and MCP servers keep the
parent's. Each directory in DIRS that exists here and is missing is APPENDED: a parent's
choice still wins (bin/dispatch prepends Homebrew on purpose; this only fills gaps). The lines
are idempotent (a continued or compacted session re-runs the hook into the same file), and a directory
whose name a shell would read as more than a name is skipped, since a parse error in this file
would fail every Bash command of the session. Prints nothing, always exits 0: a PATH hint must
never cost a session its start.

It also stamps the session's run record (docs/vendor-github-parity-redo-2026-12-21.md S9): the core's
run_context writes, for the session's own process, whether it runs unattended (the core's unattended_caller) and
the session's start folder (CLAUDE_PROJECT_DIR, else the event's cwd), which the gh gate reads back through its
ancestors (R19). A later start event (compact, clear, resume) carries the folder a `cd` left, and a record keeps every
folder it was given, so that cwd would fence a confidential repo's own session out of its scope. Beside the folder goes the
registry's key of the repository it is in (the core's start_key; S14), read as the session starts, before it has run
anything: the record keeps a folder's first answer, so a later event's changes nothing, and an event at_start() does not
know for a process's first gives none, since the session has had the disk (it matters where the start itself stamped
nothing). At every start event goes the folder's origin and the branch checked out in it too (the core's start_own; S12),
which the gate takes for the run's own repository and pull request: a record keeps each pair, and an event that gives
none leaves them unknown, as does one at_start() does not know for the first where no start was stamped. The session is CLAUDE_PID when it is
this hook's ancestor and Claude Code's session registry lists it with the same start; else nothing is stamped,
which reads as the strictest context where no session above it is stamped, and as the sessions above it say where
one is.

    TOOL_PATH_DIRS=a:b   replaces DIRS (the tests)
"""
import json
import os
import re
import sys
from pathlib import Path

# Homebrew on Apple silicon, Homebrew on Intel (and most hand installs), Linuxbrew system-wide
# and per user, then per-user installs (claude itself, pip --user scripts, a static ffmpeg).
DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/home/linuxbrew/.linuxbrew/bin",
        "~/.linuxbrew/bin", "~/.local/bin")
SAFE = re.compile(r"[A-Za-z0-9_@%+=,./-]+")   # written unquoted into a case pattern and an assignment


def missing(path, dirs):
    have = set(path.split(os.pathsep))
    return [d for d in (os.path.expanduser(x) for x in dirs)
            if SAFE.fullmatch(d) and d not in have and os.path.isdir(d)]


def lines(dirs):
    out = [f'case ":$PATH:" in *":{d}:"*) ;; *) PATH="$PATH:{d}" ;; esac' for d in dirs]
    return "\n".join(out + ["export PATH"]) + "\n"


def core():
    """The regatta core's hooks folder on sys.path (lib/find_core.py's places), then its run_context and common."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))  # cq: path-load lighthouse's lib finds the core, as in every lighthouse hook
    import find_core
    find_core.add()
    import common
    import run_context
    return common, run_context


def session_pid(rc, procs, env):
    """CLAUDE_PID when it is this hook's ancestor and the session registry lists it with the same start, else None."""
    raw = env.get("CLAUDE_PID") or ""
    if not raw.isdigit():
        return None
    pid = int(raw)
    start = dict(rc.ancestors(None, procs)).get(pid)
    if not start:
        return None
    reg = Path(env.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "sessions" / ("%d.json" % pid)
    try:
        e = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    listed = isinstance(e, dict) and e.get("pid") == pid and isinstance(e.get("procStart"), str)
    return pid if listed and " ".join(e["procStart"].split()) == " ".join(start.split()) else None


def at_start(event):
    """Whether EVENT comes before the session's process has run anything: `startup`, or a `resume` or `fork` with no
    `prompt_id`, which one typed inside a running session (`/resume`, `/branch`) carries (CLI 2.1.358). All else is late."""
    source = event.get("source") if isinstance(event, dict) else None
    return source == "startup" or (source in ("resume", "fork") and not event.get("prompt_id"))


def start_key(common, rc, where):
    """The key WHERE is recorded with, or None. Never raises: a key that cannot be made costs the record its key alone,
    not the record (without one a session reads as the session above it)."""
    try:
        read_key = getattr(rc, "start_key", None)   # a core older than S14 (plugins are not pinned) has none
        key = common.repo_key(read_key(where)) if read_key else None
        return os.path.realpath(key) if key and os.path.isabs(key) else key   # a link put there later moves no key
    except Exception:  # cq: broad-except no key fences every confidential scope, never a wider answer
        return None


def start_own(common, rc, where):
    """WHERE's [OWNER/NAME, branch], or None (no origin on github.com, no branch, a core older than S12). Never raises,
    as start_key."""
    try:
        read_own = getattr(rc, "start_own", None)
        url, branch = read_own(where) or (None, None) if read_own else (None, None)
        slug = common.repo_slug(url)   # which finds github.com anywhere in the address: only its host counts
        # a slash ends a URL's host (git takes `github.com:o` for one), a colon that of an address with no scheme (git
        # reads `github.com/o/r` as a folder here)
        at_host = re.match(r"(?:(?:https?|git|(?:git\+)?ssh)://(?:[^/?#]*@)?github\.com/|(?:[^/:]*@)?github\.com:)", url or "")
        return [slug, branch] if slug and at_host else None
    except Exception:  # cq: broad-except no pair brakes every write the gate could brake, never fewer
        return None


def stamp(event):
    """Write the session process's run record (header); never raises."""
    try:
        common, rc = core()
        procs = rc.Processes()
        pid = session_pid(rc, procs, os.environ)
        if pid:
            where = os.environ.get("CLAUDE_PROJECT_DIR") or (event.get("cwd") if isinstance(event, dict) else None)
            early = at_start(event)
            key = start_key(common, rc, where) if early else None
            rc.stamp(pid, {"unattended": common.unattended_caller(), "folder": where, "key": key,
                           "own": start_own(common, rc, where), "late": not early, "session": True}, procs=procs)
    except Exception:  # cq: broad-silent the hook's boundary: no record reads strictest (or as a stamped session above it), and the session still starts
        pass


def path_hint():
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if not env_file:
        return
    dirs = os.environ["TOOL_PATH_DIRS"].split(":") if os.environ.get("TOOL_PATH_DIRS") else DIRS
    add = missing(os.environ.get("PATH", ""), dirs)
    if add:
        with open(env_file, "a") as f:
            f.write(lines(add))


def main():
    try:
        event = json.load(sys.stdin)
    except (AttributeError, OSError, RecursionError, TypeError, ValueError):
        event = None
    try:
        path_hint()   # first: the core's import and the stamp never hold up the PATH hint
    finally:
        stamp(event)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # cq: broad-silent the hook's boundary: a PATH hint never costs a session its start
        pass
    sys.exit(0)
