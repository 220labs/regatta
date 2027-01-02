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

It also puts wharf's gh gate first on every session's Bash PATH, sets `GH_TOKEN` to the no-token value (`gh-gate`),
and names git's `!<gate>/git-credential` helper through `GIT_CONFIG_COUNT` where the host's helper is gh's
(docs/vendor-github-parity-redo-2026-12-21.md S4, R1, R20).

    TOOL_PATH_DIRS=a:b      replaces DIRS (the tests)
    TOOL_PATH_GH_GATE=dir   replaces the discovered wharf gate dir, empty to disable (the tests)
"""
import importlib.util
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
GH_NO_TOKEN = "gh-gate"
HEADLESS_ENTRYPOINTS = frozenset({"sdk-ts", "sdk-py", "claude-p", "headless"})
HEADLESS_KINDS = frozenset({"headless", "background", "scheduled", "sdk"})
_RUN_GH = None


def _sh_quote(text: str) -> str:
    return "'" + text.replace("'", "'\"'\"'") + "'"


def _valid_gate(path: str) -> bool:
    return bool(path and SAFE.fullmatch(path)
                and os.path.isfile(os.path.join(path, "gh")) and os.access(os.path.join(path, "gh"), os.X_OK)
                and os.path.isfile(os.path.join(path, "git-credential"))
                and os.access(os.path.join(path, "git-credential"), os.X_OK))


def missing(path, dirs):
    have = set(path.split(os.pathsep))
    return [d for d in (os.path.expanduser(x) for x in dirs)
            if SAFE.fullmatch(d) and d not in have and os.path.isdir(d)]


def lines(dirs):
    out = [f'case ":$PATH:" in *":{d}:"*) ;; *) PATH="$PATH:{d}" ;; esac' for d in dirs]
    return "\n".join(out + ["export PATH"]) + "\n"


def gate_dir() -> "str | None":
    """The wharf gh gate folder (holding executable `gh` and `git-credential`), or None."""
    if "TOOL_PATH_GH_GATE" in os.environ:
        cand = os.environ["TOOL_PATH_GH_GATE"]
        return cand if _valid_gate(cand) else None
    sib = str(Path(__file__).resolve().parents[2] / "wharf" / "gate")
    if _valid_gate(sib):
        return sib
    try:
        common, _ = core()
        w = common.module_path("wharf") if hasattr(common, "module_path") else None
        if w:
            s = str(Path(w) / "gate")
            if _valid_gate(s):
                return s
    except Exception:  # cq: broad-silent no gate found: leave PATH as it was
        pass
    return None


def _run_gh(gate: str) -> object:
    """Load wharf's run_gh.py once so tool_path and dispatch share one git credential rewriter."""
    global _RUN_GH
    if _RUN_GH is not None:
        return _RUN_GH
    cands = [Path(gate).parent / "hooks" / "run_gh.py",
             Path(__file__).resolve().parents[2] / "wharf" / "hooks" / "run_gh.py"]
    if not any(p.is_file() for p in cands):   # the core's import may stall: only where nothing nearer answers
        try:
            common, _ = core()
            w = common.module_path("wharf") if hasattr(common, "module_path") else None
            if w:
                cands.append(Path(w) / "hooks" / "run_gh.py")
        except Exception:  # cq: broad-silent no core: no run_gh, and gh_cred_overrides raises to its caller
            pass
    for p in cands:
        if p.is_file():
            try:
                spec = importlib.util.spec_from_file_location("_tool_path_run_gh", str(p))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)  # cq: path-load share wharf's run_gh credential rewriter
                    _RUN_GH = mod
                    return mod
            except Exception:  # cq: broad-silent unreadable run_gh: try next candidate
                continue
    return None


def gh_cred_overrides(extra_dirs: list, gate: str) -> "tuple | None":
    """(mark_key, mark_val, [(key, val), ...]) rewriting host git credential.*.helper chains via wharf's run_gh."""
    return _run_gh(gate).git_cred_overrides(os.path.join(gate, "git-credential"), extra_dirs=extra_dirs, timeout=2)


def gate_lines(gate: str, override: "tuple | None") -> str:
    """Idempotent POSIX sh lines putting GATE first on PATH, setting GH_TOKEN to GH_NO_TOKEN, and rewriting
    matched host git credential helper chains through GIT_CONFIG_COUNT while preserving sibling helpers,
    inherited global fallbacks, unrelated URL sections, and wrappers."""
    out = [f'case "$PATH:" in "{gate}:"*) ;; *) PATH="{gate}:$PATH" ;; esac',
           f'export PATH GH_TOKEN={GH_NO_TOKEN}']
    if override:
        mark_k, mark_v, entries = override
        out += [
            "_rg_set_git_cred() {",
            "  _rg_mk=$1 _rg_mv=$2 _rg_n=${GIT_CONFIG_COUNT:-0} _rg_i=0",
            "  shift 2",
            "  case $_rg_n in ''|*[!0-9]*) _rg_n=0 ;; esac",
            '  while [ "$_rg_i" -lt "$_rg_n" ]; do',
            '    eval "_rg_ek=\\${GIT_CONFIG_KEY_${_rg_i}-} _rg_ev=\\${GIT_CONFIG_VALUE_${_rg_i}-}"',
            '    [ "$_rg_ek" = "$_rg_mk" ] && [ "$_rg_ev" = "$_rg_mv" ] && return 0',
            "    _rg_i=$((_rg_i + 1))",
            "  done",
            '  while [ "$#" -ge 2 ]; do',
            "    _rg_k=$1 _rg_v=$2; shift 2",
            '    eval "GIT_CONFIG_KEY_${_rg_n}=\\$_rg_k; export GIT_CONFIG_KEY_${_rg_n}"',
            '    eval "GIT_CONFIG_VALUE_${_rg_n}=\\$_rg_v; export GIT_CONFIG_VALUE_${_rg_n}"',
            "    _rg_n=$((_rg_n + 1))",
            "  done",
            "  GIT_CONFIG_COUNT=$_rg_n; export GIT_CONFIG_COUNT",
            "}",
        ]
        flat = [mark_k, mark_v] + [item for pair in entries for item in pair]
        out.append("_rg_set_git_cred " + " ".join(_sh_quote(x) for x in flat))
        out.append("unset -f _rg_set_git_cred; unset _rg_mk _rg_mv _rg_k _rg_v _rg_n _rg_i _rg_ek _rg_ev")
    return "\n".join(out) + "\n"


def core():
    """The regatta core's hooks folder on sys.path (lib/find_core.py's places), then its run_context and common."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))  # cq: path-load lighthouse's lib finds the core, as in every lighthouse hook
    import find_core
    find_core.add()
    import common
    import run_context
    return common, run_context


def session_entry(rc: object, procs: object, env: dict) -> tuple:
    """(CLAUDE_PID, registry_dict) when CLAUDE_PID is this hook's ancestor and the session registry lists it with the
    same start, else (None, None)."""
    raw = env.get("CLAUDE_PID") or ""
    if not raw.isdigit():
        return None, None
    pid = int(raw)
    start = dict(rc.ancestors(None, procs)).get(pid)
    if not start:
        return None, None
    reg = Path(env.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "sessions" / ("%d.json" % pid)
    try:
        e = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None, None
    listed = isinstance(e, dict) and e.get("pid") == pid and isinstance(e.get("procStart"), str)
    return (pid, e) if listed and " ".join(e["procStart"].split()) == " ".join(start.split()) else (None, None)


def session_pid(rc, procs, env):
    """CLAUDE_PID when it is this hook's ancestor and the session registry lists it with the same start, else None."""
    return session_entry(rc, procs, env)[0]


def resolved_unattended(common: object, env: dict, entry: "dict | None" = None) -> "str | None":
    """Unattended marker for the session's run record: core markers plus explicit headless signals
    (`CLAUDE_CODE_SESSION_ATTENDED=0`, `WEEKLY_RUN`, `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`, and headless
    session-registry kinds/entrypoints). Remote Control (`entrypoint=sdk-cli`) and `kind=interactive` sessions are
    attended unless an unattended marker or headless kind is present, and `CLAUDE_CODE_SESSION_ATTENDED=1` marks
    attendance when no core unattended / `WEEKLY_RUN` / `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` marker is set."""
    marker = common.unattended_caller(env)
    if marker:
        return marker
    if env.get("CLAUDE_CODE_SESSION_ATTENDED") == "0":
        return "CLAUDE_CODE_SESSION_ATTENDED=0"
    for name in ("WEEKLY_RUN", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
        val = env.get(name)
        if val:
            return f"{name}={val}"
    if env.get("CLAUDE_CODE_SESSION_ATTENDED") == "1":
        return None
    kind = entry.get("kind") if isinstance(entry, dict) else None
    if isinstance(kind, str):
        kl = kind.strip().lower()
        if kl in HEADLESS_KINDS:
            return f"kind={kind.strip()}"
        if kl == "interactive":
            return None
    ep = (entry.get("entrypoint") if isinstance(entry, dict) else None) or env.get("CLAUDE_CODE_ENTRYPOINT")
    if isinstance(ep, str) and ep.strip().lower() in HEADLESS_ENTRYPOINTS:
        return f"entrypoint={ep.strip()}"
    return None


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
        pid, entry = session_entry(rc, procs, os.environ)
        if pid:
            where = os.environ.get("CLAUDE_PROJECT_DIR") or (event.get("cwd") if isinstance(event, dict) else None)
            early = at_start(event)
            key = start_key(common, rc, where) if early else None
            rc.stamp(pid, {"unattended": resolved_unattended(common, os.environ, entry), "folder": where, "key": key,
                           "own": start_own(common, rc, where), "late": not early, "session": True,
                           "gh_reads": bool(os.environ.get("REGATTA_GH_READS"))}, procs=procs)
    except Exception:  # cq: broad-silent the hook's boundary: no record reads strictest (or as a stamped session above it), and the session still starts
        pass


def path_hint():
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if not env_file:
        return
    dirs = os.environ["TOOL_PATH_DIRS"].split(":") if os.environ.get("TOOL_PATH_DIRS") else DIRS
    add = missing(os.environ.get("PATH", ""), dirs)
    if add:   # written before the gate is looked for: a core or a git that stalls there costs the gate, never these
        with open(env_file, "a") as f:
            f.write(lines(add))
    gate = gate_dir()
    if not gate:
        return
    try:
        text = gate_lines(gate, gh_cred_overrides(add, gate))
    except Exception:  # cq: broad-except whose helper git runs is not known: with GH_NO_TOKEN set gh's own would hand it to git as the password, so this session's gh stays the host's
        return
    with open(env_file, "a") as f:
        f.write(text)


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
