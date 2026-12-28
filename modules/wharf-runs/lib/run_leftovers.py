#!/usr/bin/env python3
"""run_leftovers — stop leftover processes of ended dispatched runs on Linux systemd nodes.

Dispatched run units run with `KillMode=process` on purpose (`bin/systemd-launchctl`), so
purposefully detached helpers (autofinish-run's /finish waiter, upkeep helpers) and detached
sessions (screen + claude, codex, agy) outlive the unit's main process. When a run leaves
runaway descendants behind (e.g. an unbounded test child re-parented to the user manager),
those processes stay in the unit's cgroup v2 directory after the run ends.

This module cleans a run's cgroup ONLY when EVERY proof holds (fail closed):
  1. Linux cgroup v2 (macOS has no cgroup proof; this is a no-op off Linux unless a test
     points `RUN_LEFTOVERS_CGROUP` at a fixture tree).
  2. The cgroup is a dispatched run unit (`<prefix>.dispatch.<repo>.<topic>.(q<digits>|<12 digits>).service`),
     never a standing job (`queue-sweep`, `lookout-watch`, etc.) or non-run group.
  3. The unit is not active (or in `clean --self-pid PID`, `dispatch` itself is exiting now).
  4. The queue and run records positively prove this run ended (not claimed/waiting/running,
     no live claim reservation, no open run record, and positive queue/record proof of end).
  5. Every process in the cgroup and its sub-cgroups is readable (no foreign-namespace pid 0,
     no symlink in the cgroup, no unreadable `/proc/<pid>`).
  6. No live session process (claude, codex, agy, screen, tmux, or recorded session/harness pid) and
     no purposefully detached helper (`autofinish-run` waiter, run wrapper/upkeep helper)
     remains in the cgroup.

Every stop is logged (stdout and `queue.jsonl`) with the run, process count, and total CPU time.
Any process in no run's group, or any group that does not read, is left alone and reported in
one line.

    python3 modules/wharf-runs/lib/run_leftovers.py sweep [--prefix P]... [--host H] [--json]
    python3 modules/wharf-runs/lib/run_leftovers.py clean LABEL [--self-pid PID] [--prefix P]... [--host H] [--json]

Python 3.9+, stdlib only.
"""
import argparse
import importlib.machinery
import importlib.util
import json
import math
import os
import re
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

LIB = Path(__file__).resolve().parent
MOD = LIB.parent
BIN = MOD / "bin"

DEFAULT_PREFIX = "org.regatta.claude"
LIVE_STATES = frozenset(("claimed", "waiting", "running"))
ENDED_STATES = frozenset(("ended", "done", "parked", "relayed", "landing"))
ACTIVE_UNIT_STATES = frozenset(("active", "activating", "deactivating", "reloading", "maintenance"))
INACTIVE_UNIT_STATES = frozenset(("inactive", "failed"))
STAMP_RE = re.compile(r"^(?:q[0-9]+|[0-9]{12})$")

SESSION_NAMES = frozenset((
    "claude", "claude-host", "claude-code", "codex", "codex-cli",
    "agy", "antigravity", "gemini", "screen",
    # one server for the whole login: a run that happened to start it may hold a person's panes in its group
    "tmux", "tmux: server",
))
SESSION_SCRIPTS = frozenset((
    "claude", "claude.js", "claude-code", "codex", "codex.js", "codex-cli",
    "agy", "agy.js", "antigravity", "antigravity.js", "gemini", "gemini.js",
))
# tools the CLIs ship: Claude Code's `rg` is the claude binary itself under argv[0] `rg`, Codex's `rg` and `bwrap` sit
# in its package folder, so the path of the program says "session" for a search left waiting on its stdin
BUNDLED_TOOLS = frozenset(("rg", "bwrap"))
SESSION_PATH_MARKERS = (
    "/claude/versions/",
    "/@openai/codex/",
    "/antigravity-cli/",
    "/@google/gemini-cli/",
)
HELPER_NAMES = frozenset((
    "autofinish", "autofinish-run", "checkpoint.py", "sync.py", "attention.py", "drive-limits",
    "sheep_gate.py", "sessionpipe-hook", "sessionpipe",
    "systemd-launchctl", "dispatch", "dispatch-rc", "run-vendor", "harness", "dispatch-queue",
    "hosts", "reef", "yard-node",
    # keel's `serve --by-line` form (the owner may still be answering it) and `lookout --start`; ask's log child, a
    # fork that keeps ask's own command line; orca-claude's `account overdraw-log`; the board's `serve` and `listen`
    "keel", "ask", "account", "helm_render.py",
))
SHELL_INTERPRETERS = frozenset(("sh", "bash", "zsh", "dash", "ksh"))
NODE_INTERPRETERS = frozenset(("node", "bun", "deno"))
SESSIONPIPE_SCRIPTS = frozenset(("worker.js", "hook.js"))

QUEUE_END_EVENTS = frozenset((
    "ended", "finished", "failed", "refused", "if-room-skip", "run-died",
    "claim-stalled", "obsolete-claim-stopped", "claim-dead",
    "vendor-fallback", "arm-redraw", "vendor-ask-park", "reservation-expired",
))
SETTLED_RESULTS = frozenset((
    "removed", "set", "queued", "replaced", "parked", "done", "relayed", "landing",
))


def _cgroup_overridden():
    return bool(os.environ.get("RUN_LEFTOVERS_CGROUP") or os.environ.get("SYSTEMD_LAUNCHCTL_CGROUP"))


def _cgroup_root():
    return Path(
        os.environ.get("RUN_LEFTOVERS_CGROUP")
        or os.environ.get("SYSTEMD_LAUNCHCTL_CGROUP")
        or "/sys/fs/cgroup"
    )


def _proc_root():
    return Path(os.environ.get("RUN_LEFTOVERS_PROC") or "/proc")


def _proc_overridden():
    return bool(os.environ.get("RUN_LEFTOVERS_PROC"))


def _self_cgroup_path():
    raw = os.environ.get("RUN_LEFTOVERS_SELF_CGROUP") or os.environ.get("SYSTEMD_LAUNCHCTL_SELF_CGROUP")
    return Path(raw) if raw else (_proc_root() / "self" / "cgroup")


def _systemctl_bin():
    return (
        os.environ.get("RUN_LEFTOVERS_SYSTEMCTL")
        or os.environ.get("SYSTEMD_LAUNCHCTL_SYSTEMCTL")
        or "systemctl"
    )


def _term_wait():
    try:
        return max(0.05, float(os.environ.get("RUN_LEFTOVERS_TERM_WAIT") or 2.0))
    except ValueError:
        return 2.0


def _kill_wait():
    try:
        return max(0.05, float(os.environ.get("RUN_LEFTOVERS_KILL_WAIT") or 2.0))
    except ValueError:
        return 2.0


def _hold_wait():
    """Seconds `clean` waits for a helper to leave an exiting run's group: the run's own end starts short ones there
    (its watcher's claim, `hosts sample --put`, about 20 s on a busy node), which would otherwise hold every exit."""
    try:
        return max(0.0, float(os.environ.get("RUN_LEFTOVERS_HOLD_WAIT") or 45.0))
    except ValueError:
        return 45.0


def _clk_tck():
    raw = os.environ.get("RUN_LEFTOVERS_CLK_TCK")
    if raw:
        try:
            v = int(raw)
            if v > 0:
                return v
        except ValueError:
            pass
    try:
        return int(os.sysconf("SC_CLK_TCK"))
    except (AttributeError, OSError, ValueError):
        return 100


def _logdir():
    return Path.home() / "Library" / "Logs" / "claude-weekly"


def _claims_dir():
    return Path.home() / "Library" / "Caches" / "run-seed" / "queue" / "claims"


def _load_bin(name):
    path = BIN / name
    if not path.is_file():
        return None
    mod_name = "rl_%s" % re.sub(r"[^A-Za-z0-9_]", "_", name)
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    loader = importlib.machinery.SourceFileLoader(mod_name, str(path))
    spec = importlib.util.spec_from_loader(mod_name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    loader.exec_module(mod)  # cq: path-load load sibling wharf-runs bin scripts without package import
    return mod


def active_here(launchctl=None):
    """True when leftover reaping should run here: Linux with real systemd-launchctl and the
    real login's HOME (never a moved or temp test HOME), or any host where a test explicitly
    points RUN_LEFTOVERS_CGROUP at a fixture."""
    if _cgroup_overridden():
        return True
    if sys.platform != "linux":
        return False
    if launchctl is not None and os.path.basename(str(launchctl)) != "systemd-launchctl":
        return False
    jg = _load_bin("jobguard.py")
    if jg is not None:
        home = str(Path.home())
        if jg.in_temp(home):
            return False
        try:
            if os.path.realpath(home) != os.path.realpath(jg.real_home()):
                return False
        except (OSError, KeyError):
            return False
    return True


def default_prefixes():
    """Label prefixes this host's dispatched runs may carry."""
    out = []
    cfg = Path(os.environ.get("REGATTA_CONFIG") or (Path.home() / ".config" / "regatta"))
    for key in ("wharf-runs/label-prefix", "wharf-runs/label-prefix-previous"):
        p = cfg / key
        try:
            lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines()
                     if ln.strip() and not ln.strip().startswith("#")]
            if lines:
                out.append(lines[0].split()[0])
        except (OSError, UnicodeDecodeError):
            pass
    out.append(DEFAULT_PREFIX)
    return tuple(dict.fromkeys(p for p in out if p))


def run_unit_info(unit_name, prefixes):
    """Parse a systemd unit name (`<label>.service`) if it is a dispatched run's unit, else None.
    Returns dict(label, repo, topic, stamp, is_queue, run) or None."""
    if not isinstance(unit_name, str) or not unit_name.endswith(".service"):
        return None
    label = unit_name[:-8]
    matched_prefix = None
    for p in prefixes:
        head = p + ".dispatch."
        if label.startswith(head):
            matched_prefix = p
            break
    if matched_prefix is None:
        return None
    rest = label[len(matched_prefix) + len(".dispatch."):]
    body, dot, stamp = rest.rpartition(".")
    if not dot or not STAMP_RE.fullmatch(stamp):
        return None
    # One-shot probe labels end in `.probe.<12 digits>` (never queued `q`-stamps, and never when
    # `probe` is the entire topic after `<repo>.`)
    if not stamp.startswith("q") and body.endswith(".probe") and "." in body[:-6]:
        body = body[:-6]
    repo, dot2, topic = body.partition(".")
    if not dot2 or not repo or not topic:
        return None
    return {
        "label": label,
        "body": body,
        "repo": repo,
        "topic": topic,
        "stamp": stamp,
        "is_queue": stamp.startswith("q"),
        "run": "%s/%s" % (repo, topic),
    }


def _ctl(*args, timeout=15):
    env = dict(os.environ, XDG_RUNTIME_DIR=os.environ.get("XDG_RUNTIME_DIR") or ("/run/user/%d" % os.getuid()))
    try:
        return subprocess.run(
            [_systemctl_bin(), "--user", *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess([_systemctl_bin(), *args], 1, "", str(exc))


def unit_state(label):
    """Return (active_state, load_state, main_pid, err) for LABEL.service."""
    r = _ctl("show", "%s.service" % label, "-p", "ActiveState", "-p", "LoadState", "-p", "MainPID")
    if r.returncode != 0 or not (r.stdout or "").strip():
        why = " ".join((r.stderr or "systemctl exit %d" % r.returncode).split())[:160]
        return None, None, 0, why or "systemctl did not answer"
    props = {}
    for ln in r.stdout.splitlines():
        if "=" in ln:
            k, _, v = ln.partition("=")
            props[k.strip()] = v.strip()
    if not props:
        return None, None, 0, "systemctl returned no unit properties"
    try:
        mpid = int(props.get("MainPID") or 0)
    except ValueError:
        mpid = 0
    return props.get("ActiveState") or "", props.get("LoadState") or "", mpid, None


def self_cgroup_rel():
    """Return the `0::` cgroup v2 relative path of this process (e.g. '/user.slice/...'), or None."""
    try:
        text = _self_cgroup_path().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for ln in text.splitlines():
        if ln.startswith("0::"):
            rel = ln[3:].strip()
            if rel.startswith("/"):
                return rel
    return None


def user_cgroup_dir():
    """Locate the systemd user manager's cgroup v2 directory. Returns (Path, err)."""
    cg_root = _cgroup_root()
    candidates = []
    r = _ctl("show", "-p", "ControlGroup", "--value")
    cg_val = (r.stdout or "").strip() if r.returncode == 0 else ""
    if cg_val.startswith("/"):
        candidates.append(cg_root / cg_val.lstrip("/"))
    rel = self_cgroup_rel()
    uid = os.getuid()
    marker = "user@%d.service" % uid
    if rel and marker in rel:
        head = rel[:rel.index(marker) + len(marker)]
        candidates.append(cg_root / head.lstrip("/"))
    candidates.append(cg_root / ("user.slice/user-%d.slice/user@%d.service" % (uid, uid)))
    if _cgroup_overridden():
        candidates.append(cg_root)

    seen = set()
    last_err = "no user cgroup directory found under %s" % cg_root
    for cand in candidates:
        key = str(cand)
        if key in seen:
            continue
        seen.add(key)
        try:
            st = os.lstat(cand)
        except FileNotFoundError:
            continue
        except OSError as exc:
            last_err = "%s: %s" % (cand, exc)
            continue
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            last_err = "%s is not a real cgroup directory" % cand
            continue
        try:
            os.listdir(cand)
        except OSError as exc:
            last_err = "%s: %s" % (cand, exc)
            continue
        return cand, None
    return None, last_err


def read_cgroup_pids(cg_dir):
    """Read all PIDs in CG_DIR and any sub-cgroups without following symlinks.
    Returns (list[int] | None, err | None).
    Fails closed on any symlink, permission error, malformed line, or pid <= 1 (e.g. pid 0)."""
    try:
        st = os.lstat(cg_dir)
    except FileNotFoundError:
        return [], None
    except OSError as exc:
        return None, str(exc)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        return None, "cgroup is not a real directory"

    pids = set()
    stack = [(Path(cg_dir), True)]
    while stack:
        cur, is_root = stack.pop()
        procs_file = cur / "cgroup.procs"
        try:
            pst = os.lstat(procs_file)
            if stat.S_ISLNK(pst.st_mode):
                return None, "%s is a symlink" % procs_file
            raw = procs_file.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            if is_root:
                return [], None
            continue
        except OSError as exc:
            return None, str(exc)
        for ln in raw.splitlines():
            s = ln.strip()
            if not s:
                continue
            if not s.isdigit():
                return None, "unreadable pid %r in cgroup.procs" % s
            pid = int(s)
            if pid <= 1:
                return None, "pid %d in cgroup.procs (outside namespace or init)" % pid
            pids.add(pid)
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    if entry.is_symlink():
                        return None, "symlink %s inside cgroup" % entry.name
                    if entry.is_dir(follow_symlinks=False):
                        stack.append((Path(entry.path), False))
        except FileNotFoundError:
            if is_root:
                return [], None
            continue
        except OSError as exc:
            return None, str(exc)
    return sorted(pids), None


def _parse_stat_text(text, clk_tck):
    """Parse `/proc/<pid>/stat` safely even when comm contains spaces or `)`."""
    lpar = text.find("(")
    rpar = text.rfind(")")
    if lpar < 0 or rpar <= lpar:
        raise ValueError("malformed stat")
    comm = text[lpar + 1:rpar]
    rest = text[rpar + 2:].split()
    if len(rest) < 20:
        raise ValueError("short stat")
    state = rest[0]
    ppid = int(rest[1])
    utime = int(rest[11])
    stime = int(rest[12])
    starttime = int(rest[19])
    cpu_s = (utime + stime) / float(clk_tck)
    return comm, state, ppid, starttime, cpu_s


def read_proc(pid, proc_root=None, clk_tck=None):
    """Read process metadata from `/proc/<pid>`.
    Returns (dict | None, err | None):
      - (None, None) if the process has already exited (ENOENT/ESRCH)
      - (None, err) if unreadable (EACCES, malformed, etc.) -> caller fails closed
      - (info, None) on success."""
    pr = Path(proc_root) if proc_root is not None else _proc_root()
    tck = clk_tck if clk_tck is not None else _clk_tck()
    pdir = pr / str(pid)
    try:
        stat_text = (pdir / "stat").read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, ProcessLookupError):
        return None, None
    except OSError as exc:
        return None, "pid %d stat: %s" % (pid, exc)
    try:
        comm, state, ppid, starttime, cpu_s = _parse_stat_text(stat_text, tck)
    except (ValueError, IndexError) as exc:
        return None, "pid %d stat: %s" % (pid, exc)

    try:
        comm_text = (pdir / "comm").read_text(encoding="utf-8", errors="replace").strip()
        if comm_text:
            comm = comm_text
    except (FileNotFoundError, ProcessLookupError):
        pass
    except OSError as exc:
        return None, "pid %d comm: %s" % (pid, exc)

    try:
        raw_cmd = (pdir / "cmdline").read_bytes()
    except (FileNotFoundError, ProcessLookupError):
        return None, None
    except OSError as exc:
        return None, "pid %d cmdline: %s" % (pid, exc)
    parts = raw_cmd.split(b"\0")
    if parts and parts[-1] == b"":
        parts = parts[:-1]
    argv = [p.decode("utf-8", errors="replace") for p in parts if p]

    cg_rel = None
    cg_path = pdir / "cgroup"
    try:
        for ln in cg_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.startswith("0::"):
                cg_rel = ln[3:].strip()
                break
    except (FileNotFoundError, ProcessLookupError):
        pass
    except OSError as exc:
        return None, "pid %d cgroup: %s" % (pid, exc)

    exe_path = ""
    try:
        exe_path = os.readlink(pdir / "exe")
        if exe_path.endswith(" (deleted)"):
            exe_path = exe_path[:-10]
    except OSError:
        exe_path = ""

    return {
        "pid": pid,
        "comm": comm,
        "state": state,
        "ppid": ppid,
        "starttime": starttime,
        "cpu_s": cpu_s,
        "argv": argv,
        "exe": exe_path,
        "cgroup": cg_rel,
    }, None


def _script_target(argv):
    """When ARGV invokes an interpreter on a script file (not `-c` / `-m` inline code),
    return the script path; otherwise None. Unwraps `env` prefixes."""
    if not argv:
        return None
    i = 0
    while i < len(argv):
        base = os.path.basename(argv[i]).lower()
        if base == "env":
            i += 1
            while i < len(argv):
                tok = argv[i]
                if tok in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                    i += 2
                elif tok.startswith("-") or "=" in tok:
                    i += 1
                else:
                    break
            continue
        break
    if i >= len(argv):
        return None
    base = os.path.basename(argv[i]).lower()
    rest = argv[i + 1:]
    if not rest:
        return None
    if base.startswith("python"):
        j = 0
        while j < len(rest):
            tok = rest[j]
            if tok in ("-c", "-m", "-"):
                return None
            if tok in ("-W", "-X", "--check-hash-based-pycs"):
                j += 2
                continue
            if tok == "--":
                return rest[j + 1] if j + 1 < len(rest) else None
            if tok.startswith("-"):
                j += 1
                continue
            return tok
        return None
    if base in SHELL_INTERPRETERS:
        j = 0
        while j < len(rest):
            tok = rest[j]
            if tok == "-c" or (tok.startswith("-") and not tok.startswith("--") and "c" in tok[1:]):
                return None
            if tok == "--":
                return rest[j + 1] if j + 1 < len(rest) else None
            if tok == "-o" or tok == "+o":
                j += 2
                continue
            if tok.startswith("-") or tok.startswith("+"):
                j += 1
                continue
            return tok
        return None
    if base in NODE_INTERPRETERS:
        j = 0
        while j < len(rest):
            tok = rest[j]
            if tok in ("-e", "--eval", "-p", "--print"):
                return None
            if tok in ("-r", "--require", "--import", "--loader"):
                j += 2
                continue
            if tok == "--":
                return rest[j + 1] if j + 1 < len(rest) else None
            if tok.startswith("-"):
                j += 1
                continue
            return tok
        return None
    return None


def _exec_arg(argv):
    """First effective executable argument after unwrapping leading `env`."""
    if not argv:
        return ""
    i = 0
    while i < len(argv) and os.path.basename(argv[i]).lower() == "env":
        i += 1
        while i < len(argv):
            tok = argv[i]
            if tok in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                i += 2
            elif tok.startswith("-") or "=" in tok:
                i += 1
            else:
                break
    return argv[i] if i < len(argv) else ""


def _exec_basename(argv):
    """Effective executable basename after unwrapping leading `env`."""
    arg = _exec_arg(argv)
    return os.path.basename(arg) if arg else ""


def _matches_session_path(path):
    """True if PATH names a coding-agent CLI binary/script or known packaged CLI location."""
    if not path:
        return False
    low = str(path).lower()
    base = os.path.basename(low)
    if base in SESSION_NAMES or base in SESSION_SCRIPTS:
        return True
    if any(m in low for m in SESSION_PATH_MARKERS):
        return True
    if "claude-code" in low and base in ("cli.js", "claude.js"):
        return True
    return False


def is_session_proc(info, live_session_pids=()):
    """True if INFO is a live session process (claude, codex, agy, gemini, screen, tmux, or recorded pid)."""
    if info["state"] == "Z":
        return False
    if info["pid"] in live_session_pids:
        return True
    if info["argv"] and os.path.basename(info["argv"][0]) in BUNDLED_TOOLS:
        return False
    comm_low = info["comm"].lower()
    if comm_low in SESSION_NAMES or any(m in comm_low for m in SESSION_PATH_MARKERS):
        return True
    if _matches_session_path(info.get("exe")):
        return True
    if _matches_session_path(_exec_arg(info["argv"])):
        return True
    if _matches_session_path(_script_target(info["argv"])):
        return True
    return False


def _is_inline_usage_report_helper(argv):
    """True when ARGV is a purposefully detached inline usage-report writer spawned by
    `checkpoint.py` (`record_branch_session` -> `branch-sessions.jsonl`) or `sync.py`
    (`record_account` -> `accounts.jsonl`)."""
    if not argv:
        return False
    i = 0
    while i < len(argv) and os.path.basename(argv[i]).lower() == "env":
        i += 1
        while i < len(argv):
            tok = argv[i]
            if tok in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                i += 2
            elif tok.startswith("-") or "=" in tok:
                i += 1
            else:
                break
    if i >= len(argv) or not os.path.basename(argv[i]).lower().startswith("python"):
        return False
    rest = argv[i + 1:]
    j = 0
    while j < len(rest):
        tok = rest[j]
        if tok == "-c":
            break
        if tok in ("-W", "-X", "--check-hash-based-pycs"):
            j += 2
            continue
        if tok.startswith("-") and tok not in ("-m", "-", "--"):
            j += 1
            continue
        return False
    if j + 4 >= len(rest):
        return False
    code, ur_arg = rest[j + 1], rest[j + 2]
    if os.path.basename(ur_arg) != "usage-report":
        return False
    if "SourceFileLoader('usage_report', sys.argv[1])" not in code:
        return False
    return "branch-sessions.jsonl" in code or "accounts.jsonl" in code


def _is_sessionpipe_node_helper(argv):
    """True when ARGV is a purposefully detached Node sessionpipe worker (`worker.js`) or
    hook (`hook.js`) process under a `sessionpipe` package/data directory."""
    if _exec_basename(argv).lower() not in NODE_INTERPRETERS:
        return False
    target = _script_target(argv)
    if not target:
        return False
    parts = Path(os.path.normpath(target)).parts
    if len(parts) < 2 or parts[-1] not in SESSIONPIPE_SCRIPTS:
        return False
    return any(
        p.lower() == "sessionpipe" or p.lower().startswith(("sessionpipe@", "sessionpipe-"))
        for p in parts[:-1]
    )


def _is_git_upkeep(argv):
    """True for git's own detached upkeep (`git gc --auto`, `git maintenance run --auto`) on the store every worktree
    shares: killed, it can leave a lock that stops that store's upkeep. Never a bare `git`."""
    return (_exec_basename(argv) == "git" and "--auto" in argv
            and ("gc" in argv or "maintenance" in argv))


def _is_git_tree_move(argv):
    """True for the git `stalecopy.tree_move` leaves moving a worktree past its wait (`git -C WT reset --keep …`,
    `git -C WT merge --ff-only …`): stopped, it leaves half a tree. Never another `git reset` or `git merge`."""
    if _exec_basename(argv) != "git":
        return False
    rest = argv[1:]
    if len(rest) > 2 and rest[0] == "-C":
        rest = rest[2:]
    return bool(rest) and ((rest[0] == "reset" and "--keep" in rest) or (rest[0] == "merge" and "--ff-only" in rest))


def is_detached_helper(info, live_waiter_pids=()):
    """True if INFO is a purposefully detached helper (autofinish-run's /finish waiter,
    run wrapper/watcher, detached hook writer, sessionpipe worker/hook, or queue upkeep helper)."""
    if info["state"] == "Z":
        return False
    if info["pid"] in live_waiter_pids:
        return True
    if info["comm"] in HELPER_NAMES:
        return True
    exe = _exec_basename(info["argv"])
    if exe in HELPER_NAMES:
        return True
    target = _script_target(info["argv"])
    if target and os.path.basename(target) in HELPER_NAMES:
        return True
    if _is_inline_usage_report_helper(info["argv"]):
        return True
    if _is_sessionpipe_node_helper(info["argv"]):
        return True
    if _is_git_upkeep(info["argv"]) or _is_git_tree_move(info["argv"]):
        return True
    return False


def _git_dir_of_worktree(wt):
    """Read the `.git` directory of WT without spawning git; returns Path or None."""
    if not wt:
        return None
    dot = Path(wt) / ".git"
    try:
        if dot.is_dir():
            return dot
        if dot.is_file():
            raw = dot.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
            if raw.startswith("gitdir:"):
                gd = Path(raw[7:].strip())
                return gd if gd.is_absolute() else (Path(wt) / gd)
    except (OSError, IndexError):
        return None
    return None


def _valid_pid(val):
    return isinstance(val, int) and not isinstance(val, bool) and val > 1


def _pid_running_with_start(pid, start):
    """True when PID is alive and matches recorded UTC start string START (via dispatch-rc.running)."""
    if not _valid_pid(pid):
        return False
    rc = _load_bin("dispatch-rc")
    if rc is None:
        return True
    if start:
        return bool(rc.running(pid, str(start)))
    return bool(rc.alive(pid))


def _record_process_alive(rec):
    """True when unended run record REC still has a live (or unverified) session/watcher/turn process.
    Fails closed (True) if no pid/watcher/turn_pid was recorded or dispatch-rc cannot inspect it."""
    rc = _load_bin("dispatch-rc")
    if rc is None:
        return True
    has_pid = _valid_pid(rec.get("pid"))
    has_watcher = _valid_pid(rec.get("watcher"))
    has_turn = _valid_pid(rec.get("turn_pid"))
    if not has_pid and not has_watcher and not has_turn:
        return True
    if has_pid:
        ps = rec.get("proc_start")
        if ps:
            if rc.running(rec["pid"], str(ps)):
                return True
        elif rc.alive(rec["pid"]):
            return True
    if has_watcher and not rc.watcher_gone(rec):
        return True
    if has_turn:
        tps = rec.get("turn_proc_start")
        if tps:
            if rc.running(rec["turn_pid"], str(tps)):
                return True
        elif rc.alive(rec["turn_pid"]):
            return True
    return False


def _waiter_pids_for_records(recs):
    """Collect live PIDs recorded in `autofinish-waiter.json` for matched run records,
    verifying start time against PID reuse and skipping waiters superseded/ended in autofinish.json."""
    out = set()
    for r in recs or ():
        gd = _git_dir_of_worktree(r.get("wt"))
        if not gd:
            continue
        wf = gd / "claude" / "autofinish-waiter.json"
        try:
            data = json.loads(wf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        pid = data.get("pid")
        if not _valid_pid(pid):
            continue
        # Skip stale waiter files when autofinish.json records an ended run or a newer session.
        sf = gd / "claude" / "autofinish.json"
        try:
            st = json.loads(sf.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                if st.get("ended"):
                    continue
                if data.get("session") and st.get("session") and st.get("session") != data.get("session"):
                    continue
        except (OSError, ValueError):
            pass
        if not _pid_running_with_start(pid, data.get("start")):
            continue
        out.add(pid)
    return out


def _harness_live_pids():
    """Collect live PIDs of unended harness-runs records (codex/agy wrappers and CLIs),
    verifying recorded start times against PID reuse."""
    out = set()
    hdir = Path(os.environ.get("HARNESS_RUNS_DIR") or (_logdir() / "harness-runs"))
    try:
        files = sorted(hdir.glob("*.json"))
    except OSError:
        return out
    for p in files:
        try:
            rec = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict) or rec.get("ended"):
            continue
        for pid_k, start_k in (("pid", "proc_start"), ("wrapper", "wrapper_start")):
            v = rec.get(pid_k)
            if _valid_pid(v) and _pid_running_with_start(v, rec.get(start_k)):
                out.add(v)
    return out


def _read_claims():
    """Read claim reservation files. Returns (list[dict] | None, err | None)."""
    cdir = _claims_dir()
    try:
        st = os.lstat(cdir)
    except FileNotFoundError:
        return [], None
    except OSError as exc:
        return None, "claims dir: %s" % exc
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        return None, "claims dir is not a real directory"
    out = []
    try:
        with os.scandir(cdir) as it:
            entries = sorted((e for e in it if e.name.endswith(".json")), key=lambda e: e.name)
    except FileNotFoundError:
        return [], None
    except OSError as exc:
        return None, "claims dir: %s" % exc
    for entry in entries:
        try:
            if entry.is_symlink():
                return None, "claim %s is a symlink" % entry.name
            data = json.loads(Path(entry.path).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return None, "claim %s is not an object" % entry.name
            out.append(data)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as exc:
            return None, "claim %s: %s" % (entry.name, exc)
    return out, None


def _read_queue_events():
    """Read `claude-weekly/queue.jsonl` best-effort (newest-inclusive list of dicts)."""
    qlog = _logdir() / "queue.jsonl"
    out = []
    try:
        text = qlog.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for ln in text.splitlines():
        if not ln.strip():
            continue
        try:
            ev = json.loads(ln)
            if isinstance(ev, dict):
                out.append(ev)
        except ValueError:
            continue
    return out


def _scope_stores_unread(dq, reg):
    """True when any confidential scope declaring a queue_repo cloned on this host failed to resolve
    its origin or could not stat its .git directory."""
    for sc_name, (sc_st, sc_why) in (dq.scope_stores(reg) or {}).items():
        if sc_st is not None or not sc_why:
            continue
        if sc_why.endswith("has no origin here"):
            return True
        if sc_why.endswith("is not cloned here"):
            sc = dq.common.confidential_scopes(reg=reg).get(sc_name)
            qr = sc.get("queue_repo") if isinstance(sc, dict) else None
            if isinstance(qr, str) and qr.strip():
                try:
                    os.stat(dq.repo_path(qr) / ".git")
                except (FileNotFoundError, NotADirectoryError):
                    pass
                except OSError:
                    return True
    return False


def _local_stores_unreadable(qlocal_dir, old_land="land"):
    """True when `queue-local/` or any `queue-local/<scope>/` directory is unreadable or symlinked."""
    d = Path(qlocal_dir)
    try:
        st = os.lstat(d)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        return True
    try:
        with os.scandir(d) as it:
            for entry in it:
                if entry.name == old_land:
                    continue
                if entry.is_symlink():
                    return True
                if entry.is_dir(follow_symlinks=False):
                    os.listdir(entry.path)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return False


def _read_cached_queue_state(since=None):
    """Load cached queue entries across all stores without network fetches, plus local records
    (SINCE: records()'s, so a torn record older than the runs judged holds nothing).
    Returns (entries_by_qid, stores_unreadable, recs, err)."""
    dq = _load_bin("dispatch-queue")
    if dq is None:
        return {}, True, [], "dispatch-queue is missing"
    entries = {}
    unread = False
    errs = []
    try:
        _, home_why = dq.common.config_read("wharf-runs/queue-repo")
        if home_why:
            unread = True
            errs.append("wharf-runs/queue-repo: %s" % home_why)
        reg, reg_torn = dq.common.read_registry()
        if reg_torn:
            unread = True
            errs.append("scope=*: registry did not read")
        elif _scope_stores_unread(dq, reg or {}):
            unread = True
            errs.append("scope=*: a cloned scope queue_repo did not resolve")
        if _local_stores_unreadable(dq.cache() / "queue-local", dq.OLD_LAND):
            unread = True
            errs.append("local=*: queue-local directory did not read")
        all_stores = dq.stores({} if reg_torn else (reg or {}))
    except Exception as exc:   # noqa: BLE001  # cq: broad-except fail closed on store discovery errors
        return {}, True, [], "stores: %s" % exc
    for s in all_stores:
        try:
            if isinstance(s, dq.Fleet):
                sha = s.cached()
                if not sha and dq.open_fleet(s):
                    raise dq.Torn("never fetched here")
                data = s.read(sha, cached=True)
            else:
                data = s.entries()
            for k, e in (data or {}).items():
                entries["%s:%s" % (s.name, k)] = e
        except Exception as exc:   # noqa: BLE001  # cq: broad-except fail closed when any queue store does not read
            unread = True
            errs.append("%s: %s" % (s.name, exc))
    try:
        recs = dq.records(strict=True, since=since)
    except Exception as exc:   # noqa: BLE001  # cq: broad-except fail closed on unreadable run records
        unread = True
        recs = []
        errs.append("records: %s" % exc)
    return entries, unread, recs, ("; ".join(errs) if errs else None)


def _branch_topic(branch):
    """Exact topic of BRANCH, matching common.branch_topic()."""
    return re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", str(branch or "").rsplit("/", 1)[-1])


def _entry_run_desc(e, fallback):
    if isinstance(e, dict) and e.get("repo") and e.get("branch"):
        topic = _branch_topic(e["branch"])
        repo = os.path.basename(str(e["repo"]))
        if repo and topic:
            return "%s/%s" % (repo, topic)
    return fallback


def _qid_run_desc(qid, fallback):
    key = str(qid or "").partition(":")[2]
    if "--" in key:
        repo, _, topic = key.partition("--")
        if repo and topic:
            return "%s/%s" % (repo, topic)
    return fallback


def _stamp_epoch(stamp):
    """Best-effort local epoch from a queue stamp `qYYYYmmddHHMMSS...`, or None."""
    if not stamp.startswith("q") or len(stamp) < 15 or not stamp[1:15].isdigit():
        return None
    try:
        return time.mktime(time.strptime(stamp[1:15], "%Y%m%d%H%M%S"))
    except (OverflowError, ValueError):
        return None


def _records_since(run_units):
    """The epoch before which no record can be one of RUN_UNITS' runs (a record is written after its label's stamp), or
    None where a stamp does not read. Two hours of slack: a stamp is wall-clock time, which a clock change moves."""
    out = []
    for _label, uinfo, _d in run_units:
        stamp = uinfo["stamp"]
        ep = _stamp_epoch(stamp)
        if ep is None and re.fullmatch(r"[0-9]{12}", stamp):
            ep = _stamp_epoch("q%s00" % stamp)
        if ep is None:
            return None
        out.append(ep)
    return min(out) - 7200 if out else None


def _q_stamp_key(stamp):
    """Comparable tuple for a queue label stamp `qYYYYmmddHHMMSS<us><attempts>`, or None."""
    if not isinstance(stamp, str) or not stamp.startswith("q") or len(stamp) < 15 or not stamp[1:15].isdigit():
        return None
    tail = stamp[15:]
    us = tail[:6] if len(tail) >= 6 and tail[:6].isdigit() else ""
    att = int(tail[6:]) if len(tail) > 6 and tail[6:].isdigit() else 0
    return (stamp[1:15], us, att)


def _finite_float(val):
    """Parse VAL as a finite float (rejecting bool, None, NaN, Inf, non-numeric), else None."""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _claim_anchor(claimed_ev, uinfo):
    """Anchor epoch for CLAIMED_EV: `claimed_at` (the pre-push claim stamp written into queue
    entries/history) when present, else the label's own stamp when within 600s before `at`
    (for older claimed events lacking `claimed_at`), else `at`. Returns None if unreadable."""
    ev_at = _finite_float(claimed_ev.get("at"))
    if ev_at is None or ev_at <= 0:
        return None
    ev_cat = _finite_float(claimed_ev.get("claimed_at"))
    if ev_cat is not None and ev_cat > 0:
        return min(ev_cat, ev_at)
    lbl_ep = _stamp_epoch(uinfo["stamp"])
    if lbl_ep is not None and 0 < ev_at - 600 <= lbl_ep <= ev_at:
        return lbl_ep
    return ev_at


def _entry_moved_past_claim(e, label, uinfo, claimed_ev, host):
    """True when queue entry E positively shows a state transition strictly after CLAIMED_EV
    (preventing stale pre-claim and same-second snapshots from proving a freshly claimed run ended)."""
    st = e.get("state")
    claim_t = _claim_anchor(claimed_ev, uinfo)
    if claim_t is None:
        return False
    h_low = (host or "").lower()

    if st in LIVE_STATES:
        ejob = e.get("job")
        if not ejob or ejob == label:
            return False
        e_claimed_at = _finite_float(e.get("claimed_at"))
        if e_claimed_at is not None and e_claimed_at > 0:
            if e_claimed_at > claim_t:
                return True
            if e_claimed_at < claim_t:
                return False
        # Local wall-clock label stamps are only comparable on the same host (different hosts may use different timezones).
        e_host = str(e.get("claimed_by") or e.get("running_on") or "").lower()
        if h_low and e_host and e_host != h_low:
            return False
        e_key = _q_stamp_key(str(ejob).rsplit(".", 1)[-1])
        l_key = _q_stamp_key(uinfo["stamp"])
        if e_key is not None and l_key is not None:
            return e_key > l_key
        return False

    for att in e.get("history") or ():
        if not isinstance(att, dict):
            continue
        att_end = _finite_float(att.get("end"))
        if att_end is None or att_end <= claim_t:
            continue
        att_at = _finite_float(att.get("at"))
        if att_at is None or att_at < claim_t - 1:
            continue
        att_host = str(att.get("host") or "").lower()
        if att_at <= claim_t and h_low and att_host and att_host != h_low:
            continue
        return True

    if st in ENDED_STATES:
        park = e.get("park") if isinstance(e.get("park"), dict) else {}
        for ts in (
            e.get("ended_at"),
            e.get("done_at"),
            e.get("relayed_at"),
            park.get("at"),
            e.get("landed_at"),
            e.get("launched_at"),
        ):
            v = _finite_float(ts)
            if v is not None and v > claim_t:
                return True
        return False

    if st == "queued":
        for ts in (
            e.get("freed_at"),
            e.get("prefer_off"),
            e.get("fallback_at"),
            e.get("redrawn_at"),
            e.get("redraw_owed_at"),
            e.get("requeued_at"),
        ):
            v = _finite_float(ts)
            if v is not None and v > claim_t:
                return True
        for field in (e.get("refused_by"), e.get("handed_back_at")):
            if isinstance(field, dict):
                for ts in field.values():
                    v = _finite_float(ts)
                    if v is not None and v > claim_t:
                        return True
            else:
                v = _finite_float(field)
                if v is not None and v > claim_t:
                    return True
        return False

    return False


def _post_claim_end_event(events_after, qid, label):
    """First post-claim end event for QID explicitly naming LABEL with an online settling result, or None."""
    for ev in reversed(events_after):
        if ev.get("event") not in QUEUE_END_EVENTS or str(ev.get("key") or "") != qid:
            continue
        if ev.get("offline"):
            continue
        ev_lab = ev.get("job") or ev.get("label")
        if ev_lab != label:
            continue
        if "result" in ev and ev.get("result") not in SETTLED_RESULTS:
            continue
        return ev
    return None


def _prove_via_history(label, uinfo, entries, host, matched):
    """Fallback when queue.jsonl lacks a claimed event (e.g. log rotation): match ended entry
    history by exact `<repo>.<topic>` + host + claim/end timestamps."""
    lbl_ep = _stamp_epoch(uinfo["stamp"])
    h_low = (host or "").lower()
    if lbl_ep is None or not h_low:
        return None
    want_body = uinfo.get("body") or ("%s.%s" % (uinfo["repo"], uinfo["topic"]))
    for qid, e in (entries or {}).items():
        if not isinstance(e, dict) or e.get("job") == label or e.get("state") not in ENDED_STATES:
            continue
        e_repo = os.path.basename(str(e.get("repo") or ""))
        e_topic = _branch_topic(e.get("branch") or "")
        if not e_repo or not e_topic or want_body != "%s.%s" % (e_repo, e_topic):
            continue
        for att in e.get("history") or ():
            if not isinstance(att, dict):
                continue
            att_host = str(att.get("host") or "").lower()
            att_at = _finite_float(att.get("at"))
            att_end = _finite_float(att.get("end"))
            if att_at is None or att_end is None:
                continue
            if att_host == h_low and att_end > lbl_ep and lbl_ep - 1 <= att_at <= lbl_ep + 120:
                return True, False, "queue history confirms %s ended" % qid, "%s/%s" % (e_repo, e_topic), matched
    return None


def prove_run_ended(label, uinfo, entries, stores_unreadable, recs, claims, queue_events, host):
    """Prove whether dispatched run LABEL has ended.
    Returns (ended: bool, unreadable: bool, why: str, run_desc: str, matched_recs: list[dict])."""
    run_desc = uinfo["run"]
    if stores_unreadable:
        what = " (%s)" % stores_unreadable if isinstance(stores_unreadable, str) else ""
        return False, True, "queue or run records did not read" + what, run_desc, []
    if claims is None:
        return False, True, "claim reservations did not read", run_desc, []

    for c in claims:
        if c.get("label") == label:
            return False, False, "claim reservation still held", run_desc, []

    for qid, e in (entries or {}).items():
        if isinstance(e, dict) and e.get("job") == label and e.get("state") in LIVE_STATES:
            return False, False, "queue entry %s is still %s" % (qid, e.get("state")), run_desc, []

    matched = [r for r in (recs or ()) if isinstance(r, dict)
               and (r.get("queue_job") == label or r.get("label") == label)]
    all_recs_ended = bool(matched)
    for r in matched:
        if r.get("repo") and r.get("topic"):
            run_desc = "%s/%s" % (os.path.basename(str(r["repo"])), r["topic"])
        if not r.get("ended"):
            if _record_process_alive(r):
                return False, False, "run record %s has not ended" % (r.get("session") or "?"), run_desc, matched
            all_recs_ended = False

    # Path 1: run with ended run record(s) AND queue agrees (not live for this job/session)
    if all_recs_ended:
        for r in matched:
            rq = r.get("queue")
            if rq:
                e = (entries or {}).get(rq)
                if isinstance(e, dict) and e.get("state") in LIVE_STATES:
                    if e.get("job") == label or (
                        r.get("session") and e.get("session") == r.get("session")
                        and str(e.get("running_on") or "").lower() == (host or "").lower()
                    ):
                        return False, False, "queue entry %s is still %s" % (rq, e.get("state")), run_desc, matched
        return True, False, "queue and run record confirm end", run_desc, matched

    # Path 2: queue-claimed run without an ended local run record (e.g. failed before record,
    # crashed/OOM-killed with dead recorded processes, or record pruned)
    if uinfo["is_queue"]:
        events_list = list(queue_events or ())
        claimed_idx, claimed_ev = -1, None
        for idx in range(len(events_list) - 1, -1, -1):
            ev = events_list[idx]
            if ev.get("event") == "claimed" and ev.get("label") == label:
                claimed_idx, claimed_ev = idx, ev
                break
        if claimed_ev is not None:
            qid = str(claimed_ev.get("key") or "")
            e = (entries or {}).get(qid)
            post_ev = _post_claim_end_event(events_list[claimed_idx + 1:], qid, label)
            if isinstance(e, dict):
                run_desc = _entry_run_desc(e, _qid_run_desc(qid, run_desc))
                st = e.get("state")
                if _entry_moved_past_claim(e, label, uinfo, claimed_ev, host):
                    if st in ENDED_STATES and e.get("job") != label:
                        return True, False, "queue entry %s is %s" % (qid, st), run_desc, matched
                    if st == "queued" and e.get("job") != label:
                        return True, False, "queue entry %s returned to queued past %s" % (qid, label), run_desc, matched
                    if st in LIVE_STATES and e.get("job") and e.get("job") != label:
                        return True, False, "queue entry %s moved to newer job" % qid, run_desc, matched
                if post_ev is not None and e.get("job") != label:
                    return True, False, "queue log confirms %s %s" % (qid, post_ev.get("event")), run_desc, matched
            else:
                run_desc = _qid_run_desc(qid, run_desc)
                if post_ev is not None:
                    return True, False, "queue log confirms %s %s" % (qid, post_ev.get("event")), run_desc, matched
            return False, False, "no queue proof that this run ended", run_desc, matched

        hist = _prove_via_history(label, uinfo, entries, host, matched)
        if hist is not None:
            return hist

    return False, False, "no queue proof that this run ended", run_desc, matched


def fmt_cpu(seconds):
    s = max(0.0, float(seconds))
    if s < 60.0:
        return "%.1fs" % s
    if s < 3600.0:
        return "%.1fm" % (s / 60.0)
    return "%.1fh" % (s / 3600.0)


def _record_event(kind, host, **kw):
    try:
        _logdir().mkdir(parents=True, exist_ok=True)
        row = dict(at=int(time.time()), event=kind, host=host, **kw)
        with open(_logdir() / "queue.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    except OSError:
        pass


def _same_cgroup(proc_cg, unit_rel):
    if not unit_rel or not proc_cg:
        return False
    return proc_cg == unit_rel or proc_cg.startswith(unit_rel.rstrip("/") + "/")


def _verified_signal(pid, want_start, unit_rel, sig, proc_root, clk_tck, check_cgroup):
    """Send SIG to PID only after re-verifying its starttime (and cgroup when real)."""
    info, err = read_proc(pid, proc_root=proc_root, clk_tck=clk_tck)
    if err or info is None or info["state"] == "Z":
        return False
    if info["starttime"] != want_start:
        return False
    if check_cgroup and not _same_cgroup(info.get("cgroup"), unit_rel):
        return False
    try:
        os.kill(pid, sig)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False


def _pid_dead_os(pid):
    """True when PID is definitely gone or a zombie in the real OS (used when /proc is stubbed in tests)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    if sys.platform == "linux":
        try:
            txt = Path("/proc/%d/stat" % pid).read_text(encoding="utf-8", errors="replace")
            rpar = txt.rfind(")")
            if rpar > 0 and txt[rpar + 2:rpar + 3] == "Z":
                return True
        except (FileNotFoundError, ProcessLookupError):
            return True
        except OSError:
            pass
    else:
        try:
            r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=5)
            st = (r.stdout or "").strip()
            if r.returncode != 0 or not st or st.startswith("Z"):
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


def _alive_with_start(pid, want_start, proc_root, clk_tck):
    if _proc_overridden() and _pid_dead_os(pid):
        return False
    info, err = read_proc(pid, proc_root=proc_root, clk_tck=clk_tck)
    if err:
        return True
    return info is not None and info["state"] != "Z" and info["starttime"] == want_start


def _ancestor_chain(pid, top_pid, proc_root, clk_tck):
    """PIDs on the parent chain from PID up to TOP_PID (inclusive of both)."""
    out = {pid}
    if not top_pid or top_pid <= 1:
        return out
    out.add(top_pid)
    cur = pid
    for _ in range(32):
        if cur == top_pid or cur <= 1:
            break
        info, err = read_proc(cur, proc_root=proc_root, clk_tck=clk_tck)
        if err or info is None:
            break
        nxt = info["ppid"]
        if nxt <= 1 or nxt in out:
            break
        out.add(nxt)
        cur = nxt
    return out


def _unit_rel_from_dir(cg_dir):
    root = _cgroup_root()
    try:
        rel = Path(cg_dir).relative_to(root)
        return "/" + str(rel).lstrip("/")
    except ValueError:
        return None


def _collect_victims(candidate_pids, live_session_pids, live_waiter_pids, pr, tck):
    """Classify candidate PIDs in a cgroup.
    Returns (victims_dict, hold_kind_or_None, detail). Beside a detached helper the plain processes are still
    returned, for the caller to say or wait on; a hold of any kind means none of them may be signalled."""
    victims, helper = {}, None
    for pid in candidate_pids:
        info, perr = read_proc(pid, proc_root=pr, clk_tck=tck)
        if perr is not None:
            return None, "unread", perr
        if info is None or info["state"] == "Z":
            continue
        if is_session_proc(info, live_session_pids):
            return None, "live-session", pid
        if is_detached_helper(info, live_waiter_pids):
            helper = helper or pid
            continue
        victims[pid] = info
    return victims, ("detached-helper" if helper else None), helper


def _stop_victims(cg_dir, label, victims, exclude, live_session_pids, live_waiter_pids,
                  unit_rel, self_pid, pr, tck, check_cgroup):
    """SIGTERM -> wait -> SIGKILL survivors (and newly forked non-protected children) -> optional cgroup.kill.
    Returns (total, stopped, survivors, cpu_s)."""
    seen_victims = {pid: (info["starttime"], info["cpu_s"]) for pid, info in victims.items()}
    for pid, info in victims.items():
        _verified_signal(pid, info["starttime"], unit_rel, signal.SIGTERM, pr, tck, check_cgroup)

    deadline = time.monotonic() + _term_wait()
    while time.monotonic() < deadline:
        if not any(_alive_with_start(p, st, pr, tck) for p, (st, _) in seen_victims.items()):
            break
        time.sleep(0.05)

    for rnd in range(3):
        now_pids, rerr = read_cgroup_pids(cg_dir)
        if rerr is not None or not now_pids:
            break
        rem = [p for p in now_pids if p not in exclude]
        to_kill, hold, _ = _collect_victims(rem, live_session_pids, live_waiter_pids, pr, tck)
        if hold is not None or not to_kill:
            break
        for pid, info in to_kill.items():
            prev = seen_victims.get(pid)
            seen_victims[pid] = (info["starttime"], max(prev[1], info["cpu_s"]) if prev else info["cpu_s"])
            _verified_signal(pid, info["starttime"], unit_rel, signal.SIGKILL, pr, tck, check_cgroup)
        kdead = time.monotonic() + (_kill_wait() if rnd == 0 else 0.5)
        while time.monotonic() < kdead:
            if not any(_alive_with_start(p, inf["starttime"], pr, tck) for p, inf in to_kill.items()):
                break
            time.sleep(0.05)

    if self_pid is None and check_cgroup:
        tail_pids, terr = read_cgroup_pids(cg_dir)
        if terr is None and tail_pids and not any(p in exclude for p in tail_pids):
            tail_victims, hold, _ = _collect_victims(tail_pids, live_session_pids, live_waiter_pids, pr, tck)
            if hold is None and tail_victims:
                for pid, info in tail_victims.items():
                    prev = seen_victims.get(pid)
                    seen_victims[pid] = (info["starttime"], max(prev[1], info["cpu_s"]) if prev else info["cpu_s"])
                kill_file = Path(cg_dir) / "cgroup.kill"
                try:
                    if os.path.islink(kill_file):
                        raise OSError("cgroup.kill is a symlink")
                    kill_file.write_text("1\n", encoding="utf-8")
                    time.sleep(0.2)
                except OSError:
                    _ctl("kill", "--signal=KILL", "%s.service" % label, timeout=15)

    survivors = sum(1 for p, (st, _) in seen_victims.items() if _alive_with_start(p, st, pr, tck))
    total = len(seen_victims)
    return total, total - survivors, survivors, sum(c for _, c in seen_victims.values())


def _judge_now(cands, matched_recs, pr, tck):
    """CANDS classified against the sessions and waiters recorded as live now: (sessions, waiters) and
    _collect_victims' three."""
    sessions = set(_harness_live_pids())
    for r in matched_recs:
        for pid_k, start_k in (("pid", "proc_start"), ("watcher", "watcher_start"), ("turn_pid", "turn_proc_start")):
            if _valid_pid(r.get(pid_k)) and r.get(start_k) and _pid_running_with_start(r[pid_k], r[start_k]):
                sessions.add(r[pid_k])
    waiters = _waiter_pids_for_records(matched_recs)
    return (sessions, waiters) + _collect_victims(cands, sessions, waiters, pr, tck)


def _judge_group(cg_dir, cands, exclude, matched_recs, pr, tck, wait=0.0):
    """_judge_now, asked again on the group as it reads then, for up to WAIT seconds, while a detached helper beside
    plain processes is all that holds it."""
    out = _judge_now(cands, matched_recs, pr, tck)
    until = time.monotonic() + wait
    while out[3] == "detached-helper" and out[2] and time.monotonic() < until:
        time.sleep(min(1.0, max(0.05, until - time.monotonic())))
        pids, cg_err = read_cgroup_pids(cg_dir)
        if cg_err is not None:
            return out[0], out[1], None, "unread", cg_err
        out = _judge_now([p for p in pids if p not in exclude], matched_recs, pr, tck)
    return out


def _inspect_and_stop(cg_dir, label, uinfo, entries, stores_unreadable, recs, claims, queue_events,
                      host, self_pid=None, log_lines=None, proc_root=None, clk_tck=None):
    """Judge one dispatched run's cgroup and stop its leftover processes if all proofs hold."""
    pr = Path(proc_root) if proc_root is not None else _proc_root()
    tck = clk_tck if clk_tck is not None else _clk_tck()
    check_cgroup = not _cgroup_overridden() and not _proc_overridden()
    unit_rel = _unit_rel_from_dir(cg_dir)

    def note(line):
        if log_lines is not None:
            log_lines.append(line)

    pids, cg_err = read_cgroup_pids(cg_dir)
    if cg_err is not None:
        line = "run-leftovers: left %s.service alone — group did not read (%s)" % (label, cg_err)
        note(line)
        _record_event("run-leftovers-unread", host, label=label, why=cg_err[:200])
        return {"label": label, "action": "unread", "why": cg_err, "line": line}

    exclude = _ancestor_chain(os.getpid(), self_pid, pr, tck) if self_pid else {os.getpid()}
    candidate_pids = [p for p in pids if p not in exclude]
    if not candidate_pids:
        return {"label": label, "action": "empty"}

    act, _load, _mpid, st_err = unit_state(label)
    if st_err is not None:
        line = "run-leftovers: left %s.service alone — unit state did not read (%s)" % (label, st_err)
        note(line)
        _record_event("run-leftovers-unread", host, label=label, why=st_err[:200])
        return {"label": label, "action": "unread", "why": st_err, "line": line}
    if act not in ACTIVE_UNIT_STATES and act not in INACTIVE_UNIT_STATES:
        why_act = "unexpected ActiveState=%r" % (act,)
        line = "run-leftovers: left %s.service alone — unit state did not read (%s)" % (label, why_act)
        note(line)
        _record_event("run-leftovers-unread", host, label=label, why=why_act[:200])
        return {"label": label, "action": "unread", "why": why_act, "line": line}
    if (self_pid is None and act in ACTIVE_UNIT_STATES) or (
        self_pid is not None and (act in ("activating", "reloading", "maintenance") or (act in ACTIVE_UNIT_STATES and self_pid not in pids))
    ):
        return {"label": label, "action": "active"}

    ended, q_unread, why, run_desc, matched_recs = prove_run_ended(
        label, uinfo, entries, stores_unreadable, recs, claims, queue_events, host,
    )
    if q_unread:
        line = "run-leftovers: left %s.service alone — %s" % (label, why)
        note(line)
        _record_event("run-leftovers-unread", host, label=label, why=why[:200])
        return {"label": label, "action": "unread", "why": why, "line": line}
    if not ended:
        return {"label": label, "action": "kept", "why": why, "run": run_desc}

    live_session_pids, live_waiter_pids, victims, hold, detail = _judge_group(
        cg_dir, candidate_pids, exclude, matched_recs, pr, tck, wait=_hold_wait() if self_pid is not None else 0.0)
    if hold == "unread":
        line = "run-leftovers: left %s.service alone — group did not read (%s)" % (label, detail)
        note(line)
        _record_event("run-leftovers-unread", host, label=label, why=str(detail)[:200])
        return {"label": label, "action": "unread", "why": detail, "line": line}
    if hold is not None:
        res = {"label": label, "action": hold, "run": run_desc, "pid": detail}
        if hold == "live-session" and len(candidate_pids) > 1:
            res["line"] = "run-leftovers: kept %s (unit %s.service) — its run ended, but session pid %d is still in the group" % (
                run_desc, label, detail)
            note(res["line"])
        if hold == "detached-helper" and victims:
            res["line"] = "run-leftovers: kept %d process(es) of %s (unit %s.service) — helper pid %d is still in the group" % (
                len(victims), run_desc, label, detail)
            note(res["line"])
            if self_pid is not None:   # once a run, at its exit; a sweep says the line alone, every pass
                _record_event("run-leftovers-held", host, run=run_desc, label=label, procs=len(victims), pid=detail)
        return res
    if not victims:
        return {"label": label, "action": "empty"}

    total, stopped, survivors, cpu_s = _stop_victims(
        cg_dir, label, victims, exclude, live_session_pids, live_waiter_pids,
        unit_rel, self_pid, pr, tck, check_cgroup,
    )
    suffix = "; %d survivor(s)" % survivors if survivors else ""
    line = "run-leftovers: stopped %d leftover process(es) of %s (unit %s.service, %s CPU%s)" % (
        stopped, run_desc, label, fmt_cpu(cpu_s), suffix,
    )
    note(line)
    _record_event(
        "run-leftovers-stopped", host,
        run=run_desc, label=label, procs=total, stopped=stopped, survivors=survivors,
        cpu_s=round(cpu_s, 3),
    )
    return {
        "label": label, "run": run_desc, "action": "stopped",
        "procs": total, "stopped": stopped, "survivors": survivors,
        "cpu_s": round(cpu_s, 3), "line": line,
    }


def _discover_cgroups(root_dir, prefixes):
    """Walk ROOT_DIR (bounded depth, no symlinks) to find dispatched run units, unreadable entries,
    and non-run cgroups holding processes.
    Returns (run_units: list[(label, uinfo, Path)], unreadable: list[(name, why)],
             non_run_groups: int, non_run_procs: int)."""
    run_units = []
    unreadable = []
    non_run_groups = 0
    non_run_procs = 0
    self_rel = self_cgroup_rel()
    self_dir = (_cgroup_root() / self_rel.lstrip("/")) if self_rel else None

    def _count_direct_procs(d):
        if self_dir is not None and Path(d) == self_dir:
            return 0
        pf = Path(d) / "cgroup.procs"
        try:
            st = os.lstat(pf)
        except FileNotFoundError:
            return 0
        except OSError as exc:
            unreadable.append((Path(d).name, str(exc)))
            return 0
        if stat.S_ISLNK(st.st_mode):
            unreadable.append((Path(d).name, "cgroup.procs is a symlink"))
            return 0
        try:
            raw = pf.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return 0
        except OSError as exc:
            unreadable.append((Path(d).name, str(exc)))
            return 0
        return sum(1 for ln in raw.splitlines() if ln.strip().isdigit() and int(ln.strip()) != os.getpid())

    stack = [(Path(root_dir), 0)]
    while stack:
        cur, depth = stack.pop()
        if depth > 4:
            continue
        direct = _count_direct_procs(cur)
        if direct > 0:
            non_run_groups += 1
            non_run_procs += direct
        try:
            entries = sorted(os.scandir(cur), key=lambda e: e.name)
        except FileNotFoundError:
            continue
        except OSError as exc:
            unreadable.append((cur.name, str(exc)))
            continue
        for entry in entries:
            uinfo = run_unit_info(entry.name, prefixes)
            if entry.is_symlink():
                if entry.name != "cgroup.procs":
                    unreadable.append((entry.name, "unit cgroup is a symlink" if uinfo is not None else "cgroup entry is a symlink"))
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError as exc:
                unreadable.append((entry.name, str(exc)))
                continue
            if not is_dir:
                continue
            if uinfo is not None:
                run_units.append((uinfo["label"], uinfo, Path(entry.path)))
            else:
                stack.append((Path(entry.path), depth + 1))
    run_units.sort(key=lambda item: item[0])
    return run_units, unreadable, non_run_groups, non_run_procs


def sweep(entries=None, stores_unreadable=False, recs=None, prefixes=None, host=None,
          launchctl=None, log_lines=None):
    """Scan this user's systemd cgroups for ended dispatched runs with leftover processes.
    RECS may be a function of `since` (records()'s): it is called once the units to judge are known."""
    lines = log_lines if log_lines is not None else []
    if not active_here(launchctl=launchctl):
        return {"active": False, "results": [], "lines": lines}

    pref = tuple(dict.fromkeys(prefixes)) if prefixes else default_prefixes()
    h = (host or os.environ.get("DISPATCH_HOST") or "").strip().lower()
    if not h:
        dq = _load_bin("dispatch-queue")
        h = dq.host_name() if dq is not None and hasattr(dq, "host_name") else "host"

    root_dir, root_err = user_cgroup_dir()
    if root_err is not None:
        line = "run-leftovers: left alone — cgroup root did not read (%s)" % root_err
        lines.append(line)
        _record_event("run-leftovers-unread", h, label="", why=root_err[:200])
        return {"active": True, "results": [{"action": "unread", "why": root_err, "line": line}], "lines": lines}

    run_units, disc_unread, non_run_groups, non_run_procs = _discover_cgroups(root_dir, pref)
    results = []
    for name, why in disc_unread:
        line = "run-leftovers: left %s alone — group did not read (%s)" % (name, why)
        lines.append(line)
        _record_event("run-leftovers-unread", h, label=name, why=why[:200])
        results.append({"label": name, "action": "unread", "why": why, "line": line})

    if non_run_procs > 0:
        line = "run-leftovers: left %d process(es) in %d non-run group(s) alone" % (non_run_procs, non_run_groups)
        lines.append(line)
        results.append({
            "action": "non-run",
            "procs": non_run_procs,
            "groups": non_run_groups,
            "line": line,
        })

    if not run_units:
        return {"active": True, "results": results, "lines": lines}

    since = _records_since(run_units)
    if callable(recs):
        try:
            recs = recs(since)
        except Exception as exc:   # noqa: BLE001  # cq: broad-except fail closed on unreadable run records
            recs, stores_unreadable = [], stores_unreadable or str(exc) or True
    if entries is None or recs is None:
        c_entries, c_unread, c_recs, c_err = _read_cached_queue_state(since)
        c_unread = c_unread and (c_err or True)
        if entries is None:
            entries = c_entries
            stores_unreadable = stores_unreadable or c_unread
        if recs is None:
            recs = c_recs
            stores_unreadable = stores_unreadable or c_unread

    claims, claims_err = _read_claims()
    if claims_err is not None:
        claims = None
    queue_events = _read_queue_events()

    for label, uinfo, cg_dir in run_units:
        res = _inspect_and_stop(
            cg_dir, label, uinfo, entries, stores_unreadable, recs, claims, queue_events,
            host=h, self_pid=None, log_lines=lines,
        )
        results.append(res)
    return {"active": True, "results": results, "lines": lines}


def clean_run(label, self_pid=None, entries=None, stores_unreadable=False, recs=None,
              prefixes=None, host=None, launchctl=None, log_lines=None):
    """Stop leftover processes of one specific dispatched run LABEL (e.g. from dispatch's cleanup)."""
    lines = log_lines if log_lines is not None else []
    if not active_here(launchctl=launchctl):
        return {"active": False, "result": None, "lines": lines}

    pref = tuple(dict.fromkeys(prefixes)) if prefixes else default_prefixes()
    h = (host or os.environ.get("DISPATCH_HOST") or "").strip().lower()
    if not h:
        dq = _load_bin("dispatch-queue")
        h = dq.host_name() if dq is not None and hasattr(dq, "host_name") else "host"

    uinfo = run_unit_info("%s.service" % label, pref)
    if uinfo is None:
        line = "run-leftovers: left alone — %s is in no dispatched run's group" % label
        lines.append(line)
        return {"active": True, "result": {"label": label, "action": "non-run", "line": line}, "lines": lines}

    # Locate LABEL.service's cgroup directory: self cgroup first, else systemctl ControlGroup, else scan.
    cg_dir = None
    cg_root = _cgroup_root()
    srel = self_cgroup_rel()
    if srel and Path(srel).name == "%s.service" % label:
        cg_dir = cg_root / srel.lstrip("/")
    if cg_dir is None:
        r = _ctl("show", "%s.service" % label, "-p", "ControlGroup", "--value")
        val = (r.stdout or "").strip() if r.returncode == 0 else ""
        if val.startswith("/") and Path(val).name == "%s.service" % label:
            cand = cg_root / val.lstrip("/")
            if os.path.lexists(cand):
                cg_dir = cand
    if cg_dir is None:
        root_dir, root_err = user_cgroup_dir()
        if root_err is not None:
            line = "run-leftovers: left %s.service alone — cgroup root did not read (%s)" % (label, root_err)
            lines.append(line)
            _record_event("run-leftovers-unread", h, label=label, why=root_err[:200])
            return {"active": True, "result": {"label": label, "action": "unread", "why": root_err, "line": line}, "lines": lines}
        found, disc_unread, _, _ = _discover_cgroups(root_dir, pref)
        for u_label, _, u_dir in found:
            if u_label == label:
                cg_dir = u_dir
                break
        if cg_dir is None:
            for u_name, u_why in disc_unread:
                if u_name == "%s.service" % label:
                    line = "run-leftovers: left %s.service alone — group did not read (%s)" % (label, u_why)
                    lines.append(line)
                    _record_event("run-leftovers-unread", h, label=label, why=u_why[:200])
                    return {"active": True, "result": {"label": label, "action": "unread", "why": u_why, "line": line}, "lines": lines}
    if cg_dir is None:
        if srel:
            line = "run-leftovers: left alone — process is in no dispatched run's group (%s)" % srel
            lines.append(line)
            return {"active": True, "result": {"label": label, "action": "non-run", "line": line}, "lines": lines}
        return {"active": True, "result": {"label": label, "action": "empty"}, "lines": lines}

    if entries is None or recs is None:
        c_entries, c_unread, c_recs, c_err = _read_cached_queue_state(_records_since([(label, uinfo, cg_dir)]))
        c_unread = c_unread and (c_err or True)
        if entries is None:
            entries = c_entries
            stores_unreadable = stores_unreadable or c_unread
        if recs is None:
            recs = c_recs
            stores_unreadable = stores_unreadable or c_unread

    claims, claims_err = _read_claims()
    if claims_err is not None:
        claims = None
    queue_events = _read_queue_events()

    res = _inspect_and_stop(
        cg_dir, label, uinfo, entries, stores_unreadable, recs, claims, queue_events,
        host=h, self_pid=self_pid, log_lines=lines,
    )
    return {"active": True, "result": res, "lines": lines}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="run_leftovers")
    sub = ap.add_subparsers(dest="cmd")

    p_sw = sub.add_parser("sweep")
    p_sw.add_argument("--prefix", action="append", default=[])
    p_sw.add_argument("--host", default="")
    p_sw.add_argument("--json", action="store_true")

    p_cl = sub.add_parser("clean")
    p_cl.add_argument("label")
    p_cl.add_argument("--self-pid", type=int, default=None)
    p_cl.add_argument("--prefix", action="append", default=[])
    p_cl.add_argument("--host", default="")
    p_cl.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help(sys.stderr)
        return 2
    prefixes = tuple(a.prefix) if a.prefix else None
    if a.cmd == "sweep":
        out = sweep(prefixes=prefixes, host=a.host or None)
    else:
        out = clean_run(a.label, self_pid=a.self_pid, prefixes=prefixes, host=a.host or None)
    if a.json:
        print(json.dumps(out, sort_keys=True))
    else:
        for ln in out.get("lines") or ():
            print(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
