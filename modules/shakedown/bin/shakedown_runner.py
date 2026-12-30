"""shakedown_runner — scenario loader, verdict engine, memory monitor, adapters and reporting.

Implements the scenario contract of docs/test-env-2026-12-05.md and docs/test-env-canary-2026-12-05.md:
  - R6: one file `NN-name.py` per scenario holding NEEDS, TIMEOUT_MIN, SPENDS, TARGETS, drive, expect.
  - R7: expect reads ground truth only; drive's return value is never the verdict.
  - R8: three verdicts (green, red, blocked); unmet needs, Blocked, Transport, memory floor and limits
        all yield blocked and file nothing.
  - R16: wall limit and shakedown/night-max ceiling end blocked and drop the guest.
  - R19: host available memory sampled each minute; under the floor (default 2048 MiB) the guest is
         stopped and the run ends blocked with nothing filed.

Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

VERDICTS = ("green", "red", "blocked")
DEFAULT_MEM_FLOOR_MIB = 2048
DEFAULT_WALL_MIN = 120
DEFAULT_FILE_MAX = 2
SSH_TIMEOUT_S = 30
DRIVE_TIMEOUT_S = 2400
# A cleanup command (a drop, a queue cancel) runs past a spent wall budget: R16 drops the guest anyway, and a cleanup
# cut at one second would strand what it was cleaning up (a probe entry left queued on the skiff's ref).
CLEANUP_TIMEOUT_S = 300
GIT_TIMEOUT_S = 60
DEFAULT_BG_JOIN_S = 120.0
YARD_NODE_MEMORY_REFUSED_RC = 3
# yard-node launch's refusal of a name that already stands (a kept guest): S1's own exit code, carry/S1-from-S2.md.
# A yard-node before S1 refuses with exit 2 and "<name> exists on <alias>: …", which LAUNCH_EXISTS_RE reads the same.
YARD_NODE_EXISTS_RC = 5
# yard-node launch that failed and could not remove the guest it may have made: this run's to drop.
YARD_NODE_GUEST_UNKNOWN_RC = 6
QUEUE_REF = "refs/regatta/queue"
REQUIRED_SCENARIO_ATTRS = ("NEEDS", "TIMEOUT_MIN", "SPENDS", "TARGETS", "drive", "expect")
TARGET_NAMES = ("node", "live", "env")
NEVER_LIVE = ("provision", "queue", "file", "lane-switch", "nightly", "desk")
SCENARIO_FILE_RE = re.compile(r"^(\d{2})-([a-z0-9][a-z0-9-]*)\.py$")
HOOK_PATH_RE = re.compile(r"modules/[a-z0-9-]+/hooks/[A-Za-z0-9_.-]+\.(?:py|sh)")
PLUGIN_HOOK_RE = re.compile(r"hooks/([A-Za-z0-9_.-]+\.(?:py|sh))")
UP_FAIL_RE = re.compile(r"^\s*FAIL(?:\s|$)")
SSH_TRANSPORT_RE = re.compile(
    r"ssh\b.*(?:exit 255|no answer within|timed out|connection refused|connection reset|unreachable|no route)",
    re.I,
)
# yard-node launch's existence check, before anything is launched: a lost ssh there made no guest, so it never
# marks one as this run's (a kept guest of that name stays). Its wording is S1's to keep (carry/S1-from-S2.md).
LAUNCH_PRECHECK_RE = re.compile(r"\bssh \S+ incus list\b")
LAUNCH_EXISTS_RE = re.compile(r"\bexists on \S+")
CLOUD_INIT_END_RE = re.compile(r"\bcloud-init (?:ended|is disabled)\b")
# yard-node launch --node's guest waits: the hop to the hypervisor answered moments before in the same launch, so a
# fresh guest that takes no ssh login, or whose cloud-init never finishes, is the render's or the fence's fault, red
# like a cloud-init end, never a lost transport (the landing review, round 1; yard-node removed the guest itself).
GUEST_WAIT_END_RE = re.compile(r"\b(?:ssh \S+ did not answer within|cloud-init did not finish within)\b")
# yard-node up's own line when its ssh to the node failed (its verdict unread): a lost node, whatever FAIL lines
# other steps printed. Any other ssh error on stderr is a step's, beside a verdict that finished.
UP_VERDICT_LOST_RE = re.compile(r"the node(?:'s)? verdict is not clean \((.*)\)")
# Files under a module's hooks/ that no login's settings.json wires as a Claude hook on the node.
# close_reason.py is not here: every login wires it on SessionEnd.
NON_CLAUDE_HOOKS = frozenset({
    "modules/keel/hooks/sheep_gate.py",  # wraps sessionpipe's entries; the node profile has no spacesheep
    "modules/regatta/hooks/agy_hook.py",  # Antigravity's council-arm hook, not Claude's
    "modules/regatta/hooks/cgroup.py",  # a library: the cgroup v2 CPU-quota reader
    "modules/regatta/hooks/fence.py",  # the council's seatbelt, run by the vendor box
    "modules/wharf/hooks/carried.py",  # a library: settle() before a primary fast-forwards
    "modules/wharf/hooks/run_gh.py",  # a library checkpoint imports
})
NODE_TOOL_MODULES = {
    "regatta": "regatta",
    "dispatch": "wharf-runs",
    "dispatch-queue": "wharf-runs",
}


class Blocked(Exception):
    """No verdict: login out of its week, silent vendor, unmet need, or limit reached."""


class Transport(Exception):
    """No verdict: controller lost the node or hypervisor (ssh timeout, dropped pipe)."""


class MemoryLow(Blocked):
    """R19: host available memory fell below the floor; the guest is stopped (or dropped), nothing filed."""


class LimitReached(Blocked):
    """R16: wall limit or shakedown/night-max ceiling reached; guest dropped, nothing filed."""


class Interrupted(BaseException):
    """SIGTERM turned into an exception (install_term_handler), so a stopped run still drops its guest and reports."""


def install_term_handler() -> Any:
    """Raise Interrupted on the first SIGTERM and ignore later ones while the run cleans up; returns the old handler."""

    def _on_term(signum: int, _frame: Any) -> None:
        signal.signal(signum, signal.SIG_IGN)
        raise Interrupted("SIGTERM")

    _on_term.shakedown_term = True  # type: ignore[attr-defined]
    return signal.signal(signal.SIGTERM, _on_term)


def _quiet_term() -> None:
    """Once the scenarios end, a SIGTERM waits for the drop: ignored where shakedown's own handler is armed."""
    if getattr(signal.getsignal(signal.SIGTERM), "shakedown_term", False):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)


def _interrupt_reason(e: BaseException) -> str:
    if isinstance(e, Interrupted):
        return "interrupted (%s)" % (e.args[0] if e.args else "signal")
    return "interrupted (Ctrl-C)"


class ScenarioError(Exception):
    """Invalid scenario file or contract violation."""


class TargetError(Exception):
    """Unknown or not yet implemented target: a refusal, never a red."""


def load_target(name: str) -> Any:
    if name not in TARGET_NAMES:
        raise TargetError("unknown target %r" % name)
    path = Path(__file__).resolve().parents[1] / "targets" / (name + ".py")
    spec = importlib.util.spec_from_file_location("shakedown_target_" + name, str(path))
    if spec is None or spec.loader is None:
        raise TargetError("could not load target %s" % name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # cq: path-load loads the named target adapter
    return mod


def status_context(target: str) -> str:
    return "shakedown/" + target


# ---------------------------------------------------------------- scenario discovery


def discover_scenarios(scenarios_dir: Path) -> list[tuple[str, Path]]:
    """Return sorted (scenario_name, path) pairs for every NN-name.py in scenarios_dir."""
    if not scenarios_dir.is_dir():
        return []
    found: list[tuple[str, str, Path]] = []
    for entry in sorted(os.listdir(scenarios_dir)):
        m = SCENARIO_FILE_RE.match(entry)
        if m:
            found.append((m.group(1), m.group(2), scenarios_dir / entry))
    return [(name, path) for _, name, path in found]


def validate_scenario(path: Path, mod: Any) -> None:
    """Enforce R6: NEEDS, TIMEOUT_MIN, SPENDS, TARGETS, drive, expect."""
    missing = [a for a in REQUIRED_SCENARIO_ATTRS if not hasattr(mod, a)]
    if missing:
        raise ScenarioError("%s missing required attribute(s): %s" % (path.name, ", ".join(missing)))
    if not isinstance(mod.NEEDS, list) or not all(isinstance(x, str) for x in mod.NEEDS):
        raise ScenarioError("%s: NEEDS must be a list of strings" % path.name)
    if not isinstance(mod.TIMEOUT_MIN, int) or isinstance(mod.TIMEOUT_MIN, bool) or mod.TIMEOUT_MIN < 0:
        raise ScenarioError("%s: TIMEOUT_MIN must be a non-negative int" % path.name)
    if not isinstance(mod.SPENDS, list) or not all(isinstance(x, str) for x in mod.SPENDS):
        raise ScenarioError("%s: SPENDS must be a list of strings" % path.name)
    if not isinstance(mod.TARGETS, list) or not all(isinstance(x, str) for x in mod.TARGETS):
        raise ScenarioError("%s: TARGETS must be a list of strings" % path.name)
    if not mod.TARGETS or len(set(mod.TARGETS)) != len(mod.TARGETS) or set(mod.TARGETS) - set(TARGET_NAMES):
        raise ScenarioError("%s: TARGETS must name distinct known targets, at least one" % path.name)
    why_not = getattr(mod, "WHY_NOT", {})
    if (not isinstance(why_not, dict) or set(why_not) != set(TARGET_NAMES) - set(mod.TARGETS)
            or not all(isinstance(v, str) and v.strip() for v in why_not.values())):
        raise ScenarioError("%s: WHY_NOT must explain exactly the omitted targets" % path.name)
    name = path.stem.split("-", 1)[-1]
    if name in NEVER_LIVE and "live" in mod.TARGETS:
        raise ScenarioError("%s must never run on the live target" % name)
    if name in ("build-claude", "build-codex", "build-agy") and set(mod.TARGETS) != set(TARGET_NAMES):
        raise ScenarioError("%s must run on every target" % name)
    if not callable(mod.drive) or not callable(mod.expect):
        raise ScenarioError("%s: drive and expect must be callable" % path.name)


def load_scenario(path: Path) -> Any:
    """Load and validate one scenario file."""
    mod_name = "shakedown_scenario_" + path.stem.replace("-", "_")
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    if spec is None or spec.loader is None:
        raise ScenarioError("could not load scenario %s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # cq: path-load loads scenario plugin files from scenarios/
    validate_scenario(path, mod)
    return mod


# ---------------------------------------------------------------- hook discovery


def discover_tree_hooks(tree_root: Path, ref: str | None = None) -> list[str]:
    """Discover Claude hook entrypoints under modules/*/hooks/ at ref (or filesystem when ref is None)."""
    if ref is not None:
        return _discover_tree_hooks_at_ref(tree_root, ref)
    modules_dir = tree_root / "modules"
    if not modules_dir.is_dir():
        return []
    hooks: set[str] = set()
    for mod_dir in sorted(modules_dir.iterdir()):
        hooks_dir = mod_dir / "hooks"
        if not hooks_dir.is_dir():
            continue
        manifest = hooks_dir / "hooks.json"
        if manifest.is_file():
            try:
                manifest_text = manifest.read_text(encoding="utf-8")
            except OSError as e:
                raise Blocked("could not read the tree under test on the controller: %s: %s" % (manifest, e)) from None
            hooks.update(_hooks_from_manifest_text(mod_dir.name, manifest_text))
        else:
            hooks.update(_hooks_from_dir(mod_dir.name, hooks_dir))
    return sorted(hooks)


def _read_file_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _git_env() -> dict[str, str]:
    """Sanitized git environment: drop caller GIT_* (except SSH transport) and force C locale."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in ("GIT_SSH", "GIT_SSH_COMMAND")}
    if env.get("GH_TOKEN") == "gh-gate":   # the gh gate's no-token value: with the gate's helper pairs dropped, gh's own would hand it to git
        del env["GH_TOKEN"]
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _discover_tree_hooks_at_ref(tree_root: Path, ref: str) -> list[str]:
    try:
        r = subprocess.run(
            ["git", "-C", str(tree_root), "ls-tree", "-r", "--name-only", ref, "--", "modules/"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_git_env(),
            timeout=GIT_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        raise Blocked("could not read the tree under test on the controller: git ls-tree %s timed out" % ref) from None
    except OSError as e:
        raise Blocked("could not read the tree under test on the controller: git ls-tree %s failed: %s" % (ref, e)) from None
    if r.returncode != 0:
        # An unreadable tree is no empty hook set: an empty set would read as nothing to check. The read is the
        # controller's own: no verdict on the tree under test (blocked), and no lost node either
        detail = (r.stderr or r.stdout).strip() or ("exit %d" % r.returncode)
        raise Blocked("could not read the tree under test on the controller: git ls-tree %s failed: %s" % (ref, detail))
    by_mod: dict[str, list[str]] = {}
    for rel in r.stdout.splitlines():
        parts = rel.split("/")
        if len(parts) == 4 and parts[0] == "modules" and parts[2] == "hooks":
            by_mod.setdefault(parts[1], []).append(rel)
    hooks: set[str] = set()
    for mod_name, rels in sorted(by_mod.items()):
        manifest_rel = "modules/%s/hooks/hooks.json" % mod_name
        if manifest_rel in rels:
            hooks.update(_hooks_from_manifest_text(mod_name, _tree_blob_text(tree_root, ref, manifest_rel)))
            continue
        for rel in sorted(rels):
            if _is_claude_hook_candidate(mod_name, rel, _tree_blob_text(tree_root, ref, rel)):
                hooks.add(rel)
    return sorted(hooks)


def _tree_blob_text(tree_root: Path, ref: str, rel: str) -> str:
    """A file of the tree under test, read on the controller: a failed read is blocked, never a lost node."""
    try:
        return _git_blob_text(tree_root, ref, rel, strict=True)
    except Transport as e:
        raise Blocked("could not read the tree under test on the controller: %s" % e) from None


def _git_blob_text(
    tree_root: Path,
    ref: str,
    rel: str,
    *,
    git_bin: str = "git",
    strict: bool = False,
) -> str:
    try:
        r = subprocess.run(
            [git_bin, "-C", str(tree_root), "show", "%s:%s" % (ref, rel)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_git_env(),
            timeout=GIT_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        if strict:
            raise Transport("git show %s:%s timed out" % (ref, rel)) from None
        return ""
    except OSError as e:
        if strict:
            raise Transport("git show %s:%s failed: %s" % (ref, rel, e)) from None
        return ""
    if r.returncode != 0:
        if strict:
            detail = (r.stderr or r.stdout).strip() or ("exit %d" % r.returncode)
            raise Transport("git show %s:%s failed: %s" % (ref, rel, detail))
        return ""
    return r.stdout


def _hooks_from_manifest_text(module_name: str, text: str) -> set[str]:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise RuntimeError("invalid hooks.json for module %s: %s" % (module_name, e)) from None
    if not isinstance(data, dict):
        raise RuntimeError("invalid hooks.json for module %s: expected JSON object" % module_name)
    hooks_obj = data.get("hooks")
    if hooks_obj is not None and not isinstance(hooks_obj, dict):
        raise RuntimeError("invalid hooks.json for module %s: 'hooks' must be an object" % module_name)
    found: set[str] = set()
    for cmd in _iter_hook_commands(hooks_obj):
        for m in PLUGIN_HOOK_RE.finditer(cmd):
            found.add("modules/%s/hooks/%s" % (module_name, m.group(1)))
    return found


def _is_claude_hook_candidate(module_name: str, rel: str, text: str) -> bool:
    if module_name == "regatta" or rel in NON_CLAUDE_HOOKS:
        return False
    if rel.endswith(".sh"):
        return True
    if not rel.endswith(".py"):
        return False
    has_main = '__name__ == "__main__"' in text or "__name__ == '__main__'" in text
    has_claude = "sys.stdin" in text or "CLAUDE_" in text
    return has_main and has_claude


def _hooks_from_dir(module_name: str, hooks_dir: Path) -> set[str]:
    found: set[str] = set()
    for path in sorted(hooks_dir.iterdir()):
        if not path.is_file() or path.suffix not in (".py", ".sh"):
            continue
        rel = "modules/%s/hooks/%s" % (module_name, path.name)
        if _is_claude_hook_candidate(module_name, rel, _read_file_text(path)):
            found.add(rel)
    return found


def _iter_hook_commands(obj: Any) -> list[str]:
    cmds: list[str] = []
    if isinstance(obj, dict):
        if isinstance(obj.get("command"), str):
            cmds.append(obj["command"])
        for val in obj.values():
            cmds.extend(_iter_hook_commands(val))
    elif isinstance(obj, list):
        for item in obj:
            cmds.extend(_iter_hook_commands(item))
    return cmds


def parse_wired_hooks(settings_texts: list[str]) -> list[str]:
    """Return sorted `modules/<m>/hooks/<file>` paths wired in EVERY login settings.json text (fail closed)."""
    if not settings_texts:
        return []
    common: set[str] | None = None
    for text in settings_texts:
        try:
            data = json.loads(text)
        except ValueError:
            return []
        if not isinstance(data, dict):
            return []
        per_file: set[str] = set()
        for cmd in _iter_hook_commands(data.get("hooks")):
            for m in HOOK_PATH_RE.finditer(cmd):
                per_file.add(m.group(0))
        common = per_file if common is None else (common & per_file)
    return sorted(common or set())


# ---------------------------------------------------------------- stand-in adapters


class FixtureNode:
    """Stand-in node driven from a JSON command table."""

    def __init__(self, table: dict[str, Any]) -> None:
        self.table = table
        self.ran: list[str] = []

    def seed_build(self, road: str, run: dict[str, Any]) -> None:
        self.sh("seed-build " + road)

    def smoke(self, name: str, run: dict[str, Any]) -> None:
        self.sh("smoke " + name)

    def start_build(self, road: str, run: dict[str, Any]) -> None:
        self.sh("start-build " + road)

    def sh(self, cmd: str) -> Any:
        self.ran.append(cmd)
        got = self.table.get(cmd)
        if got is None:
            raise RuntimeError("the node has no answer for: " + cmd)
        if isinstance(got, dict) and got.get("blocked"):
            raise Blocked(str(got["blocked"]))
        if isinstance(got, dict) and got.get("transport"):
            raise Transport(str(got["transport"]))
        if isinstance(got, dict) and got.get("error"):
            raise RuntimeError(str(got["error"]))
        return got


class FixtureTruth:
    """Stand-in ground truth by key; lists advance one entry per poll unless named in _lists."""

    def __init__(self, table: dict[str, Any]) -> None:
        self.table = table
        self.poll = 0
        self._lists = set(table.get("_lists", []))

    def landed(self, road: str, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
        return [
            ("the build's pull request merged", self.read("build.%s.merged" % road), True),
            ("the build's file on origin", self.read("build.%s.file" % road), True),
        ]

    def smoke(self, name: str, run: dict[str, Any]) -> list[tuple[str, Any, Any]]:
        return [(name, self.read("smoke." + name), True)]

    def read(self, key: str) -> Any:
        got = self.table.get(key)
        if isinstance(got, list) and key not in self._lists:
            if not got:
                return None
            got = got[min(self.poll, len(got) - 1)]
        if isinstance(got, dict) and got.get("blocked"):
            raise Blocked(str(got["blocked"]))
        if isinstance(got, dict) and got.get("transport"):
            raise Transport(str(got["transport"]))
        return got


class FixtureMemory:
    """Stand-in host available memory sampler (MiB)."""

    def __init__(self, samples: Any) -> None:
        self._samples = samples
        self._idx = 0

    def sample(self) -> int | None:
        if self._samples is None:
            return None
        if isinstance(self._samples, list):
            if not self._samples:
                return None
            val = self._samples[min(self._idx, len(self._samples) - 1)]
            self._idx += 1
        else:
            val = self._samples
        if isinstance(val, dict) and val.get("transport"):
            raise Transport(str(val["transport"]))
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise Transport("invalid memory sample: %r" % (val,))
        return int(val)


# ---------------------------------------------------------------- live adapters


def _run_ssh(ssh_bin: str, args: list[str], timeout_s: float = SSH_TIMEOUT_S) -> subprocess.CompletedProcess[str]:
    try:
        r = subprocess.run(
            [ssh_bin] + args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        raise Transport("ssh timed out after %g s" % timeout_s) from None
    except OSError as e:
        raise Transport("ssh failed to start: %s" % e) from None
    if r.returncode == 255:
        detail = r.stderr.strip() or "connection failed"
        raise Transport("ssh exited 255: %s" % detail)
    return r


class LiveMemorySampler:
    """Samples host MemAvailable in MiB over ssh using a single quoted remote command."""

    def __init__(self, hypervisor: str, ssh_bin: str = "ssh", timeout_s: int = SSH_TIMEOUT_S) -> None:
        self.hypervisor = hypervisor
        self.ssh_bin = ssh_bin
        self.timeout_s = timeout_s

    def sample(self) -> int:
        remote = "awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo"
        args = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=%d" % self.timeout_s, self.hypervisor, remote]
        r = _run_ssh(self.ssh_bin, args, timeout_s=self.timeout_s)
        if r.returncode != 0:
            raise Transport("memory probe failed (exit %d): %s" % (r.returncode, r.stderr.strip()))
        line = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
        if not line.isdigit():
            raise Transport("unexpected MemAvailable output: %r" % line)
        return int(line)


def _node_exec_tool(module: str, tool: str, argv: list[str]) -> str:
    """Build a remote command resolving <regatta_home>/modules/<module>/bin/<tool> without relying on SSH PATH."""
    code = (
        "import os, pathlib, re, sys; "
        "c = pathlib.Path(os.environ.get('REGATTA_CONFIG') or (pathlib.Path.home() / '.config' / 'regatta')); "
        "ls = [re.sub(r'(?:^|\\s+)#.*$', '', ln).strip() for ln in (c / 'home').read_text(encoding='utf-8-sig').splitlines()]; "
        "e = c / 'regatta/.env'; "
        "kv = dict(ln.split('=', 1) for ln in (e.read_text().splitlines() if e.is_file() else []) if '=' in ln); "
        "os.environ.update({k: v for k, v in kv.items() if k == 'GH_TOKEN'}); "
        "h = os.path.expanduser(next(x for x in ls if x)); "
        "p = os.path.join(h, 'modules', sys.argv[1], 'bin', sys.argv[2]); "
        "os.execv(p, [p] + sys.argv[3:])"
    )
    parts = ["python3", "-c", shlex.quote(code), shlex.quote(module), shlex.quote(tool)]
    parts += [shlex.quote(a) for a in argv]
    return " ".join(parts)


def _repo_git_url(repo: str) -> str:
    """The queue repo as dispatch-queue's `home()` reads it, never by what the caller's cwd holds."""
    s = repo.strip()
    if s.startswith(("/", "~", "file:", "git@", "ssh:", "http:", "https:")) or s.endswith(".git"):
        return os.path.expanduser(s)
    return "https://github.com/%s.git" % s


def _fetch_queue_snapshot(
    repo: str,
    git_bin: str = "git",
    *,
    include_logs: bool = True,
    credential_env: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch refs/regatta/queue from repo (bare temp clone, --refmap=) and return (entries, log_moves)."""
    tmp = Path(tempfile.mkdtemp(prefix="sd-qread-"))
    env = _git_env()
    if credential_env:
        env.update(credential_env)
    try:
        init_r = subprocess.run(
            [git_bin, "init", "--bare", "-q", str(tmp)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=GIT_TIMEOUT_S,
        )
        if init_r.returncode != 0:
            detail = (init_r.stderr or init_r.stdout).strip() or ("exit %d" % init_r.returncode)
            raise Transport("git init --bare failed: %s" % detail)
        r = subprocess.run(
            [git_bin, "-C", str(tmp), "fetch", "--no-tags", "--refmap=", _repo_git_url(repo), QUEUE_REF],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=GIT_TIMEOUT_S,
        )
        if r.returncode != 0:
            err = (r.stderr or r.stdout).strip()
            if "couldn't find remote ref" in err.lower() or "no matching remote head" in err.lower():
                return [], []
            raise Transport("git fetch %s %s failed: %s" % (repo, QUEUE_REF, err))
        return _parse_queue_tree(tmp, git_bin, include_logs=include_logs)
    except subprocess.TimeoutExpired:
        raise Transport("git fetch %s %s timed out" % (repo, QUEUE_REF)) from None
    except OSError as e:
        raise Transport("git failed to start: %s" % e) from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _parse_queue_tree(
    git_dir: Path,
    git_bin: str,
    *,
    include_logs: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    paths = ["queue/", "log/", "removals.jsonl"] if include_logs else ["queue/"]
    ls = subprocess.run(
        [git_bin, "-C", str(git_dir), "ls-tree", "-r", "--name-only", "FETCH_HEAD", "--", *paths],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
            encoding="utf-8",
            errors="replace",
        env=_git_env(),
        timeout=GIT_TIMEOUT_S,
    )
    if ls.returncode != 0:
        detail = (ls.stderr or ls.stdout).strip() or ("exit %d" % ls.returncode)
        raise Transport("git ls-tree FETCH_HEAD failed: %s" % detail)
    entries: list[dict[str, Any]] = []
    moves: list[dict[str, Any]] = []
    for rel in sorted(ls.stdout.splitlines()):
        blob = _git_blob_text(git_dir, "FETCH_HEAD", rel, git_bin=git_bin, strict=True)
        if rel.startswith("queue/") and rel.endswith(".json"):
            try:
                obj = json.loads(blob)
            except ValueError as e:
                raise RuntimeError("unreadable queue entry blob %s: %s" % (rel, e)) from None
            if not isinstance(obj, dict):
                raise RuntimeError("unreadable queue entry blob %s: expected JSON object" % rel)
            obj.setdefault("_key", Path(rel).stem)
            entries.append(obj)
        elif include_logs and rel.startswith("log/") and rel.endswith(".jsonl"):
            moves.extend(_parse_jsonl_dicts(blob))
        elif include_logs and rel == "removals.jsonl" and not moves:
            moves.extend(_parse_jsonl_dicts(blob))
    return entries, moves


def _parse_jsonl_dicts(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def _branch_topic(branch: str) -> str:
    m = re.match(r"^claude/[^/]+/\d{4}-\d{2}-\d{2}-(.+)$", branch)
    return m.group(1) if m else ""


def _entry_matches_branch(row: dict[str, Any], probe_branch: str) -> bool:
    if not probe_branch:
        return False
    explicit = row.get("branch")
    if isinstance(explicit, str) and explicit:
        return explicit == probe_branch
    key = str(row.get("key") or row.get("_key") or "")
    if probe_branch in key:
        return True
    topic = _branch_topic(probe_branch)
    return bool(topic and (key == topic or key.endswith("--" + topic)))


def _entry_names_skiff(row: dict[str, Any], skiff_repo: str | None, probe_branch: str | None) -> bool:
    if probe_branch and _entry_matches_branch(row, probe_branch):
        return True
    if not skiff_repo:
        return False
    raw_short = skiff_repo.rstrip("/").split("/")[-1]
    shorts = {raw_short}
    if raw_short.endswith(".git") and len(raw_short) > 4:
        shorts.add(raw_short[:-4])
    for field in ("repo", "repo_key", "key", "_key", "url"):
        val = str(row.get(field) or "")
        # the full name as a whole value, never a substring: `acct/skiff` must not match `acct/skiff-docs`
        full = skiff_repo.rstrip("/")
        base = val[:-4] if val.endswith(".git") else val
        if base == full or base.endswith("/" + full) or any(val.startswith(full + sep) for sep in (".git", "/", ":")):
            return True
        for short in shorts:
            if short and (val == short or val.endswith("/" + short) or val.startswith(short + "--") or val.startswith(short + ":")):
                return True
    return False


def _bare_queue_key(raw: str) -> str:
    """Strip dispatch-queue's `<store>:` prefix (e.g. `fleet:<key>`) when present."""
    if ":" in raw:
        _, _, rest = raw.partition(":")
        if rest:
            return rest
    return raw


def _move_sort_key(raw: Any) -> tuple[int, float, str]:
    """Chronological sort key supporting integer/float epoch timestamps and ISO-8601 strings."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return (0, float(raw), "")
    s = str(raw or "").strip()
    if not s:
        return (2, 0.0, "")
    try:
        return (0, float(s), "")
    except ValueError:
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        try:
            parsed = dt.datetime.fromisoformat(iso)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return (0, parsed.timestamp(), "")
        except ValueError:
            return (1, 0.0, s)


def _extract_branch_moves(
    moves: list[dict[str, Any]],
    probe_branch: str,
    entries: list[dict[str, Any]] | None = None,
) -> list[str]:
    matched_keys: set[str] = set()
    for row in list(entries or []) + list(moves):
        if _entry_matches_branch(row, probe_branch):
            key = str(row.get("key") or row.get("_key") or "")
            if key:
                matched_keys.add(key)
                matched_keys.add(_bare_queue_key(key))
    # A row with no branch (a ledger `word: cancel`) under a shared key counts only from this branch's own first
    # row on: an earlier night's probe at the same time shared the key once.
    own_stamps = [
        _move_sort_key(m.get("at") if m.get("at") is not None else m.get("when"))
        for m in moves
        if m.get("branch") == probe_branch
    ]
    own_start = min((s for s in own_stamps if s[0] == 0), default=None)
    ordered: list[tuple[tuple[int, float, str], int, str]] = []
    for idx, m in enumerate(moves):
        row_key = str(m.get("key") or m.get("_key") or "")
        bare_key = _bare_queue_key(row_key) if row_key else ""
        explicit = m.get("branch")
        if isinstance(explicit, str) and explicit and explicit != probe_branch:
            continue  # another branch's row under a shared key (an earlier night's probe) is never this run's
        if not explicit and own_start is not None:
            stamp = _move_sort_key(m.get("at") if m.get("at") is not None else m.get("when"))
            if stamp[0] == 0 and stamp < own_start:
                continue
        if not (_entry_matches_branch(m, probe_branch) or (row_key and (row_key in matched_keys or bare_key in matched_keys))):
            continue
        mv = str(m.get("move") or "")
        action = str(m.get("action") or "")
        word = str(m.get("word") or "")
        if mv == "put":
            label = "put"
        elif (mv == "depart" and action == "removed") or mv == "removed" or (mv == "word" and word == "cancel"):
            label = "removed"
        elif not mv and (m.get("at") is not None or m.get("when") is not None) and m.get("key") and action in ("", "removed"):
            label = "removed"
        elif mv in ("claim", "start", "held"):
            label = mv
        elif mv == "word":
            label = ("word:" + word) if word else "word"
        elif mv == "depart":
            label = ("depart:" + action) if action else "depart"
        else:
            continue
        ts = _move_sort_key(m.get("at") if m.get("at") is not None else m.get("when"))
        ordered.append((ts, idx, label))
    ordered.sort(key=lambda t: (t[0], t[1]))
    labels: list[str] = []
    for _, _, label in ordered:
        # Ledger mode records `word: cancel` first and may later record `depart: removed` on prune
        if label == "removed" and labels and labels[-1] == "removed":
            continue
        labels.append(label)
    return labels


class LiveNode:
    """Runs yard-node commands locally under the trial config, and node commands over per-run ssh."""

    def __init__(
        self,
        node_name: str,
        yard_node_bin: str,
        trial_config: Path,
        ssh_dir: Path,
        ssh_bin: str = "ssh",
    ) -> None:
        self.node_name = node_name
        self.yard_node_bin = yard_node_bin
        self.trial_config = trial_config
        self.ssh_dir = ssh_dir
        self.ssh_bin = ssh_bin
        self.ran: list[str] = []
        self.last_up_stdout: str = ""
        self.up_completed: bool = False
        # True once this run's launch made a guest, or may have: a launch cut by a timeout or a lost
        # ssh has an unknown outcome, and a guest it left must still be dropped (R16). A launch that
        # exits non-zero by itself made none (S1's contract, carry/S1-from-S2.md): its refusal of an
        # existing (kept) guest must never drop that guest.
        self.guest_launched: bool = False
        # True once the launch precheck read no guest of that name and the launch began: a guest standing from
        # then on is this run's, so R19 may stop it mid-launch (never a drop: that stays guest_launched's)
        self.launch_begun: bool = False
        self._wall_budget_fn: Callable[[], float | None] | None = None
        # R19: once memory tripped, no further command reaches the node but cleanup (a drop, a queue cancel)
        self._abort_check: Callable[[], None] | None = None

    def owns_guest(self, run: dict[str, Any]) -> bool:
        """True only if this run launched (or may have launched) a guest, or explicitly --reuse'd one."""
        return bool(self.guest_launched or run.get("reuse"))

    def set_timeout_budget(self, fn: Callable[[], float | None] | None) -> None:
        self._wall_budget_fn = fn

    def set_abort_check(self, fn: Callable[[], None] | None) -> None:
        self._abort_check = fn

    def set_launch_precheck(self, fn: Callable[[], str] | None) -> None:
        """fn reads the guest's state on the hypervisor ("" when none stands); a launch runs it first."""
        self._launch_precheck = fn

    def _effective_drive_timeout(self, cleanup: bool = False) -> float:
        timeout: float = float(DRIVE_TIMEOUT_S)
        if self._wall_budget_fn is not None:
            rem = self._wall_budget_fn()
            if rem is not None:
                # Round up so a wall-capped timeout expires at or past wall_min * 60, never early.
                timeout = min(timeout, max(1.0, float(math.ceil(rem))))
        if cleanup:
            timeout = max(timeout, float(CLEANUP_TIMEOUT_S))
        return timeout

    def sh(self, cmd: str) -> str:
        cleanup = cmd.startswith("yard-node drop") or cmd.endswith(" --cancel")
        if self._abort_check is not None and not cleanup:
            self._abort_check()
        self.ran.append(cmd)
        if cmd.startswith("yard-node "):
            return self._run_yard_node(cmd, cleanup=cleanup)
        return self._run_on_node(cmd, cleanup=cleanup)

    def tool_env(self) -> dict[str, str]:
        """What yard-node runs under: the trial's config dir and reach, never the controller's."""
        return dict(os.environ, REGATTA_CONFIG=str(self.trial_config), YARD_NODE_SSH_CONFIG=str(self.ssh_dir / "ssh_config"))

    def _run_yard_node(self, cmd: str, cleanup: bool = False) -> str:
        parts = shlex.split(cmd)[1:]
        is_up = bool(parts and parts[0] == "up")
        is_launch = bool(parts and parts[0] == "launch")
        precheck = getattr(self, "_launch_precheck", None)
        if is_launch and precheck is not None:
            # read-only, before anything is launched: a guest that stands is a kept one, blocked and never dropped,
            # so a launch cut later (an interrupt, a timeout) can only be one over no guest of that name
            standing = precheck()
            if standing:
                raise Blocked(
                    "a guest named %s already stands (%s): drop it (shakedown drop) or run with --reuse"
                    % (self.node_name, standing)
                )
            self.launch_begun = True
        if is_up:
            self.last_up_stdout = ""
            self.up_completed = False
            before_up = getattr(self, "before_up", None)
            if before_up is not None:
                before_up()
        env = self.tool_env()
        timeout_s = self._effective_drive_timeout(cleanup)
        try:
            r = subprocess.run(
                [self.yard_node_bin] + parts,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            encoding="utf-8",
            errors="replace",
                env=env,
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            if is_launch:
                self.guest_launched = True
            raise Transport("yard-node timed out after %g s" % timeout_s) from None
        except (KeyboardInterrupt, Interrupted):
            if is_launch:
                self.guest_launched = True  # cut mid-launch: the outcome is unknown, so the run drops it
            raise
        except OSError as e:
            # shakedown's own tool, not the system under test: blocked, nothing filed, never a red
            raise Blocked("yard-node failed to start: %s" % e) from None
        if r.returncode != 0:
            detail = (r.stderr or r.stdout).strip()
            # An up that printed its own FAIL lines finished, and its verdict is red, even when a step's
            # ssh to a peer left a timeout on stderr; only its own lost-node line (or rc 255) makes it a
            # lost node.
            node_lost = any(
                (m := UP_VERDICT_LOST_RE.search(ln)) and SSH_TRANSPORT_RE.search(m.group(1))
                for ln in r.stderr.splitlines()
            )
            if (
                is_up
                and r.returncode == 1
                and not node_lost
                and any(UP_FAIL_RE.match(ln) for ln in r.stdout.splitlines())
            ):
                self.last_up_stdout = r.stdout
                self.up_completed = True
                return r.stdout
            if is_launch and r.returncode == YARD_NODE_GUEST_UNKNOWN_RC:
                self.guest_launched = True
                if CLOUD_INIT_END_RE.search(detail):
                    # the guest's own cloud-init ended badly before the undo lost its ssh: Regatta's red, and the
                    # guest is still this run's to drop (the landing review, round 2). A wait that ran out stays
                    # transport here: the undo's lost ssh says the hop itself may be what failed.
                    raise RuntimeError("yard-node launch failed (exit 6, its guest may stand): %s" % detail)
                raise Transport("yard-node launch failed and its guest may stand: %s" % (detail or "exit 6"))
            ci_end = is_launch and bool(CLOUD_INIT_END_RE.search(detail) or GUEST_WAIT_END_RE.search(detail))
            if not ci_end and (r.returncode == 255 or (
                r.returncode in (1, 2)
                and (SSH_TRANSPORT_RE.search(r.stderr) or SSH_TRANSPORT_RE.search(detail))
            )):
                if is_launch and not LAUNCH_PRECHECK_RE.search(detail):
                    self.guest_launched = True
                raise Transport("yard-node %s lost ssh: %s" % (" ".join(parts), detail))
            if is_launch and r.returncode == YARD_NODE_MEMORY_REFUSED_RC:
                raise Blocked("yard-node launch refused (host memory below R19 floor): %s" % (detail or "exit 3"))
            if is_launch and not ci_end and (r.returncode == YARD_NODE_EXISTS_RC or LAUNCH_EXISTS_RE.search(detail)):
                # a guest of that name stands (an earlier --keep run's): an unmet precondition, never Regatta's red
                raise Blocked(
                    "a guest named %s already stands: drop it (shakedown drop) or run with --reuse: %s"
                    % (self.node_name, detail or "exit %d" % r.returncode)
                )
            raise RuntimeError("yard-node %s failed (exit %d): %s" % (" ".join(parts), r.returncode, detail))
        if is_launch:
            self.guest_launched = True
        if is_up:
            self.last_up_stdout = r.stdout
            self.up_completed = True
        return r.stdout

    def _run_on_node(self, cmd: str, cleanup: bool = False) -> str:
        parts = shlex.split(cmd)
        remote = cmd
        if parts and parts[0] in NODE_TOOL_MODULES:
            remote = _node_exec_tool(NODE_TOOL_MODULES[parts[0]], parts[0], parts[1:])
            if parts[0] == "dispatch" and parts[-1] == "--cancel":
                # an outboxed or unread cancel exits 0 unless confirmation is asked (dispatch's header): a probe's
                # cancel must hold before its builds lane reopens, so an unconfirmed one exits 4 here
                remote = "env DISPATCH_CANCEL_CONFIRM=1 " + remote
        ssh_cfg = self.ssh_dir / "ssh_config"
        known = self.ssh_dir / "known_hosts"
        args = [
            "-F", str(ssh_cfg),
            "-o", "UserKnownHostsFile=%s" % known,
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=%d" % SSH_TIMEOUT_S,
            self.node_name,
            remote,
        ]
        r = _run_ssh(self.ssh_bin, args, timeout_s=self._effective_drive_timeout(cleanup))
        if r.returncode != 0:
            detail = (r.stderr or r.stdout).strip()
            raise RuntimeError("node command failed (exit %d): %s" % (r.returncode, detail))
        return r.stdout


class LiveTruth:
    """Reads ground truth from the hypervisor, the guest over per-run ssh, queue refs and the tested ref."""

    def __init__(
        self,
        hypervisor: str,
        node_name: str,
        tree_root: Path,
        ssh_dir: Path,
        live_node: LiveNode | None = None,
        ssh_bin: str = "ssh",
        *,
        tree_ref: str | None = None,
        skiff_repo: str | None = None,
        live_queue_repo: str | None = None,
        probe_branch: str | None = None,
        git_bin: str = "git",
    ) -> None:
        self.hypervisor = hypervisor
        self.node_name = node_name
        self.tree_root = tree_root
        self.tree_ref = tree_ref
        self.ssh_dir = ssh_dir
        self.live_node = live_node
        self.ssh_bin = ssh_bin
        self.skiff_repo = skiff_repo
        self.live_queue_repo = live_queue_repo
        self.probe_branch = probe_branch or ""
        self.git_bin = git_bin
        self.poll = 0

    def read(self, key: str) -> Any:
        if key == "incus.state":
            return self._incus_state()
        if key == "node.up_fails":
            return self._up_fails()
        if key == "node.regatta_check":
            return self._node_regatta_check()
        if key == "tree.hooks":
            return discover_tree_hooks(self.tree_root, ref=self.tree_ref)
        if key == "node.hooks_wired":
            return self._node_hooks_wired()
        if key == "queue.moves":
            return self._queue_moves()
        if key == "queue.entries":
            return self._queue_entries()
        if key == "live.queue.skiff_entries":
            return self._live_queue_skiff_entries()
        return None

    def _incus_state(self) -> str:
        remote = "incus list --format json"
        args = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=%d" % SSH_TIMEOUT_S, self.hypervisor, remote]
        r = _run_ssh(self.ssh_bin, args, timeout_s=SSH_TIMEOUT_S)
        # "" means only "the list read and holds no such guest"; a list that does not read is an unhealthy host,
        # blocked (R8), never a guest absent for 40 minutes and a red
        if r.returncode != 0:
            detail = (r.stderr or r.stdout).strip() or ("exit %d" % r.returncode)
            raise Blocked("incus list on the hypervisor failed: %s" % detail)
        try:
            instances = json.loads(r.stdout or "[]")
        except ValueError:
            raise Blocked("incus list on the hypervisor answered something that is not JSON") from None
        if not isinstance(instances, list):
            raise Blocked("incus list on the hypervisor answered no list")
        for item in instances:
            if isinstance(item, dict) and item.get("name") == self.node_name:
                return str(item.get("status") or "").strip().upper()
        return ""

    def _up_fails(self) -> int | None:
        # an up that finished with nothing on stdout printed no FAIL line: 0, never "no verdict yet"
        if self.live_node is None or not self.live_node.up_completed:
            return None
        return sum(1 for ln in self.live_node.last_up_stdout.splitlines() if UP_FAIL_RE.match(ln))

    def is_terminal(self, rows: list[dict[str, Any]]) -> bool:
        """True when a failing row reads immutable post-up FAIL lines that cannot change on later polls."""
        if self.live_node is None or not self.live_node.up_completed:
            return False
        fails = self._up_fails()
        if fails is None or fails <= 0:
            return False
        return any(not r["ok"] and r["got"] == fails and r["want"] == 0 for r in rows)

    def _node_ssh_args(self, remote: str) -> list[str]:
        return [
            "-F", str(self.ssh_dir / "ssh_config"),
            "-o", "UserKnownHostsFile=%s" % (self.ssh_dir / "known_hosts"),
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=%d" % SSH_TIMEOUT_S,
            self.node_name,
            remote,
        ]

    def _node_regatta_check(self) -> int:
        remote = _node_exec_tool("regatta", "regatta", ["check"])
        r = _run_ssh(self.ssh_bin, self._node_ssh_args(remote), timeout_s=60)
        return r.returncode

    def _node_hooks_wired(self) -> list[str]:
        remote = (
            "python3 -c "
            + shlex.quote(
                "import json; from pathlib import Path; h = Path.home(); "
                "dirs = [d for d in [h / '.claude'] + sorted(p for p in h.glob('.claude-*') "
                "if p.is_dir() and not p.is_symlink() and ((p / '.claude.json').is_file() or (p / '.oauth-token').is_file())) "
                "if d.is_dir()]; "
                "print(json.dumps([((d / 'settings.json').read_text(encoding='utf-8') if (d / 'settings.json').is_file() else '') for d in dirs]))"
            )
        )
        r = _run_ssh(self.ssh_bin, self._node_ssh_args(remote), timeout_s=SSH_TIMEOUT_S)
        if r.returncode != 0:
            return []
        try:
            texts = json.loads(r.stdout)
        except ValueError:
            return []
        return parse_wired_hooks(texts) if isinstance(texts, list) else []

    def _queue_moves(self) -> list[str] | None:
        if not self.skiff_repo:
            return None
        reader = getattr(self, "skiff_snapshot", None)
        entries, moves = reader() if reader else _fetch_queue_snapshot(self.skiff_repo, self.git_bin)
        return _extract_branch_moves(moves, self.probe_branch, entries=entries)

    def _queue_entries(self) -> int | None:
        if not self.skiff_repo:
            return None
        reader = getattr(self, "skiff_snapshot", None)
        entries, _ = reader() if reader else _fetch_queue_snapshot(self.skiff_repo, self.git_bin, include_logs=False)
        return sum(
            1
            for e in entries
            if _entry_matches_branch(e, self.probe_branch)
            and str(e.get("state") or "") not in ("done", "tombstone")
        )

    def _live_queue_skiff_entries(self) -> int:
        if not self.live_queue_repo or self.live_queue_repo.lower() == "off":
            return 0
        entries, _ = _fetch_queue_snapshot(self.live_queue_repo, self.git_bin, include_logs=False)
        return sum(1 for e in entries if _entry_names_skiff(e, self.skiff_repo, self.probe_branch))


# ---------------------------------------------------------------- memory monitor


def _interpret_action_result(res: Any) -> tuple[bool, str]:
    """Normalize stop_guest/drop_guest return values: None/True/(True, _) -> ok; False/(False, why) -> fail."""
    if res is None or res is True:
        return True, ""
    if res is False:
        return False, "returned False"
    if isinstance(res, tuple) and len(res) == 2 and isinstance(res[0], bool):
        return res[0], str(res[1] or "")
    return True, ""


class MemoryMonitor:
    """Samples host available memory (R19) each minute and stops the guest below floor_mib."""

    def __init__(
        self,
        sampler: Callable[[], int | None] | None,
        floor_mib: int = DEFAULT_MEM_FLOOR_MIB,
        stop_guest: Callable[[str], Any] | None = None,
        join_timeout_s: float = DEFAULT_BG_JOIN_S,
    ) -> None:
        self._sampler = sampler
        self.floor_mib = floor_mib
        self._stop_guest = stop_guest
        self._join_timeout_s = join_timeout_s
        self.samples: list[dict[str, int]] = []
        self.min_avail_mib: int | None = None
        self.stopped = False
        self.stop_reason: str = ""
        self.stop_error: str = ""
        self.transport_errors: int = 0
        self._stop_attempted = False
        self._stop_done = threading.Event()
        self._tripped: MemoryLow | None = None
        self._lock = threading.Lock()
        self._bg_stop: threading.Event | None = None
        self._bg_thread: threading.Thread | None = None

    @property
    def tripped(self) -> MemoryLow | None:
        with self._lock:
            return self._tripped

    def check_now(self, minute: int) -> None:
        existing = self.tripped
        if existing is not None:
            raise existing
        if self._sampler is None:
            return
        avail = self._sampler()
        if avail is None:
            return
        should_stop = False
        trip_err: MemoryLow | None = None
        reason = ""
        with self._lock:
            self.samples.append({"minute": minute, "avail_mib": avail})
            if self.min_avail_mib is None or avail < self.min_avail_mib:
                self.min_avail_mib = avail
            if avail < self.floor_mib:
                # the stop's outcome is the report's Stop line, never this reason: a stop can fail
                reason = "host available memory %d MiB below %d MiB floor" % (avail, self.floor_mib)
                if self._tripped is None:
                    self._tripped = MemoryLow(reason)
                trip_err = self._tripped
                if not self._stop_attempted:
                    self._stop_attempted = True
                    self.stop_reason = reason
                    should_stop = True
        if should_stop:
            self._invoke_stop(reason)
        if trip_err is not None:
            raise trip_err

    def _invoke_stop(self, reason: str) -> None:
        try:
            if self._stop_guest is None:
                with self._lock:
                    self.stopped = True
                return
            try:
                ok, err = _interpret_action_result(self._stop_guest(reason))
            except Exception as e:  # cq: broad-except record stop_guest failure instead of masking MemoryLow
                ok, err = False, str(e)
            with self._lock:
                self.stopped = ok
                if not ok:
                    self.stop_error = err or "stop failed"
        finally:
            self._stop_done.set()

    def start_background(self, interval_s: float, minute_fn: Callable[[], int]) -> None:
        if self._sampler is None or interval_s <= 0:
            return
        if self._bg_thread is not None and self._bg_thread.is_alive():
            self.stop_background()
            if self._bg_thread is not None and self._bg_thread.is_alive():
                return
        stop_ev = threading.Event()
        self._bg_stop = stop_ev

        def _loop() -> None:
            while not stop_ev.wait(interval_s):
                try:
                    self.check_now(minute_fn())
                except MemoryLow:
                    return
                except Transport:
                    with self._lock:
                        self.transport_errors += 1

        t = threading.Thread(target=_loop, daemon=True)
        self._bg_thread = t
        t.start()

    def stop_background(self) -> None:
        if self._bg_stop is not None:
            self._bg_stop.set()
        if self._bg_thread is not None:
            self._bg_thread.join(timeout=self._join_timeout_s)
        with self._lock:
            attempted = self._stop_attempted
        if attempted:
            self._stop_done.wait(timeout=self._join_timeout_s)
        if self._bg_thread is None or not self._bg_thread.is_alive():
            self._bg_stop = None
            self._bg_thread = None

    def raise_if_tripped(self) -> None:
        err = self.tripped
        if err is not None:
            raise err

    def retry_stop(self) -> bool:
        """One more stop of a tripped guest whose first stop failed; True once the guest is stopped."""
        with self._lock:
            if self._tripped is None or self.stopped:
                return self.stopped
            reason = self.stop_reason or str(self._tripped)
            self._stop_done.clear()
        self._invoke_stop(reason)
        with self._lock:
            if self.stopped:
                self.stop_error = ""
            return self.stopped


# ---------------------------------------------------------------- runner


def _read_cost(truth: Any, run: dict[str, Any]) -> float:
    raw = truth.read("run.cost_usd")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    fallback = run.get("cost_usd", 0.0)
    if isinstance(fallback, (int, float)) and not isinstance(fallback, bool):
        return float(fallback)
    return 0.0


def _check_limits(
    elapsed_min: int,
    wall_min: int | None,
    night_max: float | None,
    truth: Any,
    run: dict[str, Any],
    memory: MemoryMonitor | None,
) -> None:
    if memory is not None:
        memory.check_now(elapsed_min)
    if wall_min is not None and elapsed_min >= wall_min:
        raise LimitReached("wall limit reached (%d min >= %d min)" % (elapsed_min, wall_min))
    if night_max is not None:
        cost = _read_cost(truth, run)
        if cost >= night_max:
            raise LimitReached("night-max ceiling reached ($%.2f >= $%.2f)" % (cost, night_max))


def _eval_expect_rows(mod: Any, truth: Any, run: dict[str, Any]) -> list[dict[str, Any]]:
    raw_rows = mod.expect(truth, run)
    if not raw_rows:
        raise ScenarioError("expect returned no rows")
    return [{"what": str(w), "got": g, "want": x, "ok": g == x} for w, g, x in raw_rows]


def _check_abort_override(
    ctx: dict[str, Any],
    truth: Any,
    run: dict[str, Any],
    memory: MemoryMonitor | None,
) -> tuple[str, str] | None:
    """Return ('memory'|'limit', reason) if R19 memory floor or R16 wall/cost limit already tripped."""
    if memory is not None and memory.tripped is not None:
        return ("memory", str(memory.tripped))
    wall_min: int | None = ctx["wall_min"]
    if wall_min is not None:
        elapsed = ctx["elapsed_fn"]()
        if elapsed >= wall_min:
            return ("limit", "wall limit reached (%d min >= %d min)" % (elapsed, wall_min))
    night_max: float | None = ctx["night_max"]
    if night_max is not None:
        try:
            cost = _read_cost(truth, run)
        except (Blocked, Transport, OSError, RuntimeError):
            cost = None
        if cost is not None and cost >= night_max:
            return ("limit", "night-max ceiling reached ($%.2f >= $%.2f)" % (cost, night_max))
    return None


def _abort_result(out: dict[str, Any], kind: str, reason: str, minutes: int | None = None) -> tuple[dict[str, Any], str]:
    res = dict(out, verdict="blocked", why=reason)
    if minutes is not None:
        res["minutes"] = minutes
    if kind == "memory":
        res["memory_blocked"] = True
        return res, "memory:" + reason
    res["limit_blocked"] = True
    return res, "limit:" + reason


def _run_one(
    name: str,
    mod: Any,
    node: Any,
    truth: Any,
    run: dict[str, Any],
    done: dict[str, str],
    ctx: dict[str, Any],
) -> tuple[dict[str, Any], str | None]:
    out: dict[str, Any] = {"name": name, "spends": list(mod.SPENDS), "rows": [], "minutes": 0}
    start = ctx["clock"]()
    res, tag = _run_one_body(name, mod, node, truth, run, done, ctx, out)
    if ctx["poll_seconds"] > 0:
        # the report's Minutes (canary G1 reads provision's) count drive too; TIMEOUT_MIN counts from expect's start
        res["minutes"] = int((ctx["clock"]() - start) // 60)
    return res, tag


def _run_one_body(
    name: str,
    mod: Any,
    node: Any,
    truth: Any,
    run: dict[str, Any],
    done: dict[str, str],
    ctx: dict[str, Any],
    out: dict[str, Any],
) -> tuple[dict[str, Any], str | None]:
    unmet = [n for n in mod.NEEDS if done.get(n) != "green"]
    if run.get("target", "node") not in mod.TARGETS:
        return dict(out, verdict="blocked", why="scenario does not support this target"), None
    if unmet:
        why = "needs " + ", ".join("%s (%s)" % (n, done.get(n, "not run")) for n in unmet)
        return dict(out, verdict="blocked", why=why), None
    memory: MemoryMonitor | None = ctx["memory"]
    poll_s: float = ctx["poll_seconds"]
    wall_min: int | None = ctx["wall_min"]
    night_max: float | None = ctx["night_max"]
    try:
        _check_limits(ctx["elapsed_fn"](), wall_min, night_max, truth, run, memory)
        if memory is not None and poll_s > 0:
            memory.start_background(poll_s, ctx["elapsed_fn"])
        try:
            mod.drive(node, run)
        finally:
            if memory is not None:
                memory.stop_background()
        if memory is not None:
            memory.raise_if_tripped()
        _check_limits(ctx["elapsed_fn"](), wall_min, night_max, truth, run, memory)
    except MemoryLow as e:
        return _abort_result(out, "memory", str(e))
    except LimitReached as e:
        aborted = _check_abort_override(ctx, truth, run, memory)
        if aborted and aborted[0] == "memory":
            return _abort_result(out, "memory", aborted[1])
        return _abort_result(out, "limit", str(e))
    except Blocked as e:
        aborted = _check_abort_override(ctx, truth, run, memory)
        if aborted:
            return _abort_result(out, aborted[0], aborted[1])
        return dict(out, verdict="blocked", why=str(e)), None
    except Transport as e:
        aborted = _check_abort_override(ctx, truth, run, memory)
        if aborted:
            return _abort_result(out, aborted[0], aborted[1])
        return dict(out, verdict="blocked", why="transport: %s" % e, transport=True), None
    except Exception as e:  # cq: broad-except scenario drive failure is a red verdict
        aborted = _check_abort_override(ctx, truth, run, memory)
        if aborted:
            return _abort_result(out, aborted[0], aborted[1])
        return dict(out, verdict="red", why="drive: %s" % e), None
    return _poll_expect(out, mod, truth, run, ctx)


def _poll_expect(
    out: dict[str, Any],
    mod: Any,
    truth: Any,
    run: dict[str, Any],
    ctx: dict[str, Any],
) -> tuple[dict[str, Any], str | None]:
    memory: MemoryMonitor | None = ctx["memory"]
    wall_min: int | None = ctx["wall_min"]
    night_max: float | None = ctx["night_max"]
    truth.poll = 0
    clk: Callable[[], float] = ctx["clock"]
    real = ctx["poll_seconds"] > 0
    t0 = clk()

    def mins() -> int:
        # TIMEOUT_MIN is minutes (README): on a real clock, the minutes since expect began, whatever the poll interval;
        # a simulated run (poll_seconds 0, the stand-ins) counts one poll as a minute
        return int((clk() - t0) // 60) if real else truth.poll

    def timed_out(timeout_min: int) -> bool:
        return (clk() - t0) >= timeout_min * 60.0 if real else truth.poll >= timeout_min

    while True:
        try:
            rows = _eval_expect_rows(mod, truth, run)
        except MemoryLow as e:
            return _abort_result(out, "memory", str(e), minutes=mins())
        except LimitReached as e:
            return _abort_result(out, "limit", str(e), minutes=mins())
        except Blocked as e:
            aborted = _check_abort_override(ctx, truth, run, memory)
            if aborted:
                return _abort_result(out, aborted[0], aborted[1], minutes=mins())
            return dict(out, verdict="blocked", minutes=mins(), why=str(e)), None
        except Transport as e:
            aborted = _check_abort_override(ctx, truth, run, memory)
            if aborted:
                return _abort_result(out, aborted[0], aborted[1], minutes=mins())
            return dict(out, verdict="blocked", minutes=mins(), why="transport: %s" % e, transport=True), None
        except RuntimeError as e:
            # a failed read of the node or of the tree under test (a node command's exit, an invalid hooks.json) is
            # red; any other exception is shakedown's or a scenario's own bug and reaches run_scenarios' own-error
            # road (exit 4), never a red to file
            aborted = _check_abort_override(ctx, truth, run, memory)
            if aborted:
                return _abort_result(out, aborted[0], aborted[1], minutes=mins())
            return dict(out, verdict="red", minutes=mins(), why="expect: %s" % e), None
        out["rows"] = rows
        if all(r["ok"] for r in rows):
            return dict(out, verdict="green", minutes=mins()), None
        terminal_fn = getattr(truth, "is_terminal", None)
        if timed_out(mod.TIMEOUT_MIN) or (callable(terminal_fn) and terminal_fn(rows)):
            bad = next(r for r in rows if not r["ok"])
            spent = mins()
            why = "%s: got %r, want %r after %d min" % (bad["what"], bad["got"], bad["want"], spent)
            return dict(out, verdict="red", minutes=spent, why=why), None
        truth.poll += 1
        ctx["tick_fn"]()
        try:
            _check_limits(ctx["elapsed_fn"](), wall_min, night_max, truth, run, memory)
        except MemoryLow as e:
            return _abort_result(out, "memory", str(e), minutes=mins())
        except LimitReached as e:
            return _abort_result(out, "limit", str(e), minutes=mins())
        except Blocked as e:
            aborted = _check_abort_override(ctx, truth, run, memory)
            if aborted:
                return _abort_result(out, aborted[0], aborted[1], minutes=mins())
            return dict(out, verdict="blocked", minutes=mins(), why=str(e)), None
        except Transport as e:
            aborted = _check_abort_override(ctx, truth, run, memory)
            if aborted:
                return _abort_result(out, aborted[0], aborted[1], minutes=mins())
            return dict(out, verdict="blocked", minutes=mins(), why="transport: %s" % e, transport=True), None


def run_scenarios(
    scenarios: list[tuple[str, Any]],
    node: Any,
    truth: Any,
    run: dict[str, Any],
    *,
    memory: MemoryMonitor | None = None,
    poll_seconds: float = 0.0,
    wall_min: int | None = None,
    night_max: float | None = None,
    drop_guest: Callable[[str], None] | None = None,
    keep_node: bool = False,
    clock: Callable[[], float] | None = None,
) -> list[dict[str, Any]]:
    """Run scenarios in order, enforcing NEEDS, R8 verdicts, R16 limits and R19 memory floor."""
    clk = clock or time.monotonic
    start_t = clk()
    sim_min = [0]

    def _elapsed() -> int:
        if poll_seconds > 0:
            return int((clk() - start_t) // 60)
        return sim_min[0]

    def _remaining_wall_s() -> float | None:
        if wall_min is None or poll_seconds <= 0:
            return None
        return max(0.0, wall_min * 60.0 - (clk() - start_t))

    def _tick() -> None:
        if poll_seconds > 0:
            time.sleep(poll_seconds)
        else:
            sim_min[0] += 1

    ctx: dict[str, Any] = {
        "memory": memory,
        "poll_seconds": poll_seconds,
        "wall_min": wall_min,
        "night_max": night_max,
        "elapsed_fn": _elapsed,
        "tick_fn": _tick,
        "clock": clk,
    }
    set_budget = getattr(node, "set_timeout_budget", None)
    if callable(set_budget):
        set_budget(_remaining_wall_s)
    set_abort = getattr(node, "set_abort_check", None)
    if callable(set_abort) and memory is not None:
        set_abort(memory.raise_if_tripped)
    done: dict[str, str] = {}
    results: list[dict[str, Any]] = []
    abort_tag: str | None = None
    try:
        for name, mod in scenarios:
            if abort_tag is not None:
                kind, _, reason = abort_tag.partition(":")
                extra = {"memory_blocked": True} if kind == "memory" else {"limit_blocked": True}
                r = {"name": name, "spends": list(mod.SPENDS), "rows": [], "minutes": 0, "verdict": "blocked", "why": reason}
                r.update(extra)
                done[name] = "blocked"
                results.append(r)
                continue
            r, abort_tag = _run_one(name, mod, node, truth, run, done, ctx)
            done[name] = r["verdict"]
            results.append(r)
    except (KeyboardInterrupt, Interrupted) as e:
        # a stopped run (Ctrl-C, or SIGTERM from a job's timeout) still drops its guest and writes its report
        reason = _interrupt_reason(e)
        run["interrupted"] = reason
        abort_tag = "interrupt:" + reason
        _block_the_rest(scenarios, results, reason)
    except Exception as e:  # cq: broad-except shakedown's own error still drops the guest and reports, exit 4
        run["error"] = "%s: %s" % (type(e).__name__, e)
        run["error_trace"] = traceback.format_exc()
        abort_tag = "error:shakedown's own error"
        _block_the_rest(scenarios, results, "shakedown's own error (%s)" % run["error"])
    finally:
        if callable(set_budget):
            set_budget(None)
        if callable(set_abort):
            set_abort(None)
    _quiet_term()
    owns_fn = getattr(node, "owns_guest", None)
    owns_guest = bool(owns_fn(run)) if callable(owns_fn) else True
    try:
        _finalize_run(run, memory, abort_tag, drop_guest, keep_node, owns_guest=owns_guest)
    except (KeyboardInterrupt, Interrupted) as e:
        run["interrupted"] = _interrupt_reason(e)
        run["node_dropped"] = False
        run["drop_failed"] = True
        run["drop_reason"] = "the drop was %s" % run["interrupted"]
    return results


def _block_the_rest(scenarios: list[tuple[str, Any]], results: list[dict[str, Any]], why: str) -> None:
    ran = {r["name"] for r in results}
    for name, mod in scenarios:
        if name not in ran:
            results.append({"name": name, "spends": list(mod.SPENDS), "rows": [], "minutes": 0, "verdict": "blocked", "why": why})


def run_scenarios_under_term(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
    """run_scenarios with SIGTERM raising Interrupted, so a job's timeout still drops the guest and reports."""
    old = install_term_handler()
    try:
        return run_scenarios(*args, **kwargs)
    finally:
        signal.signal(signal.SIGTERM, old)


def _call_drop(drop_guest: Callable[[str], Any] | None, reason: str, run: dict[str, Any]) -> None:
    if drop_guest is None:
        run["node_dropped"] = True
        run["drop_reason"] = reason
        return
    try:
        ok, err = _interpret_action_result(drop_guest(reason))
    except Exception as e:  # cq: broad-except record drop failure in report instead of crashing finalize
        ok, err = False, str(e)
    if ok:
        run["node_dropped"] = True
        run["drop_reason"] = reason
    else:
        run["node_dropped"] = False
        run["drop_failed"] = True
        run["drop_reason"] = err or "drop failed"


def _finalize_run(
    run: dict[str, Any],
    memory: MemoryMonitor | None,
    abort_tag: str | None,
    drop_guest: Callable[[str], Any] | None,
    keep_node: bool,
    *,
    owns_guest: bool = True,
) -> None:
    if memory is not None:
        run["memory_samples"] = list(memory.samples)
        run["min_avail_mib"] = memory.min_avail_mib
        if memory.tripped is not None and not memory.stopped and keep_node and owns_guest:
            memory.retry_stop()  # a guest kept below the floor must be stopped; one more try before a drop
        if memory.tripped is not None:
            run["node_stopped"] = memory.stopped
            run["stop_reason"] = memory.stop_reason
            if memory.stop_error:
                run["stop_error"] = memory.stop_error
    if not owns_guest:
        run["node_dropped"] = False
        run["drop_reason"] = "not launched"
        return
    if memory is not None and memory.tripped is not None and not (abort_tag or "").startswith("limit:"):
        # R19 holds under an interrupt or an error too: a guest whose stop failed twice is dropped, even under --keep
        abort_tag = "memory:%s" % memory.tripped
    if abort_tag and abort_tag.startswith("limit:"):
        _call_drop(drop_guest, abort_tag.split(":", 1)[1], run)
    elif abort_tag and abort_tag.startswith("memory:"):
        reason = abort_tag.split(":", 1)[1]
        if (not keep_node or not run.get("node_stopped")) and drop_guest is not None:
            # R19: a guest whose stop failed twice is dropped even under --keep, as R16's limits drop
            _call_drop(drop_guest, reason if not keep_node else reason + "; stop failed", run)
        else:
            run["node_dropped"] = False
            run["drop_reason"] = "stopped (memory low)" if run.get("node_stopped") else "stop failed (memory low)"
    elif keep_node:
        run["node_dropped"] = False
        run["drop_reason"] = "--keep"
    elif abort_tag and abort_tag.startswith(("interrupt:", "error:")):
        _call_drop(drop_guest, abort_tag.split(":", 1)[1], run)
    else:
        _call_drop(drop_guest, "run complete", run)


# ---------------------------------------------------------------- reporting


def bug_key(name: str, run: dict[str, Any]) -> str:
    """sd-<target[0]>-<scenario>-<yymmdd><seq>: at most 24 chars and valid todo-md ID_RE."""
    raw_target = re.sub(r"[^a-z]", "", str(run.get("target", "node") or "node").lower()) or "n"
    run_id = str(run.get("id", "000000"))
    m = re.search(r"20(\d{6})", run_id)
    if m:
        yymmdd = m.group(1)
    else:
        digits = "".join(ch for ch in run_id if ch.isdigit())
        yymmdd = digits[2:8] if len(digits) >= 8 else digits[-6:].zfill(6)
    seq_str = "%02d" % max(0, int(run.get("seq", 1)))
    prefix = "sd-%s-" % raw_target[0]
    suffix = "-%s%s" % (yymmdd, seq_str)
    budget = max(1, 24 - len(prefix) - len(suffix))
    slug = re.sub(r"[^a-z0-9-]+", "-", name.lower())
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    slug = slug[:budget].rstrip("-") or "s"
    return prefix + slug + suffix


def _one_line(text: str) -> str:
    return " ".join(text.splitlines())


def report_md(run: dict[str, Any], results: list[dict[str, Any]]) -> str:
    """Render the run's markdown report in the prototype's shape."""
    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in VERDICTS}
    node_note = "reused for this run" if run.get("reuse") else "built from zero for this run"
    node_suffix = " Node: %s." % node_note if run.get("target", "node") == "node" else ""
    lines = [
        "# Shakedown %s — %d green, %d red, %d blocked" % (run["id"], counts["green"], counts["red"], counts["blocked"]),
        "",
        "Tree: `%s` at `%s`.%s" % (run.get("tree", "main"), run.get("sha", "unknown"), node_suffix),
        "Target: `%s`. Status: `%s`." % (run.get("target", "node"), status_context(run.get("target", "node"))),
        "",
        "| Scenario | Verdict | Minutes | Spends | What decided it |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in results:
        spends = ", ".join(r.get("spends", [])) or "—"
        raw_why = r.get("why") or "every row held (%d)" % len(r.get("rows", []))
        why = " ".join(str(raw_why).splitlines()).replace("|", "\\|")
        lines.append("| %s | %s | %d | %s | %s |" % (r["name"], r["verdict"], r["minutes"], spends, why))
    if run.get("stand_in"):
        lines += ["", "Stand-in run: offline fixture; does not prove a live build."]
    if run.get("target") == "live":
        lines += ["", "Live evidence:", "", "```json", json.dumps(
            {k: run.get(k) for k in ("smokes", "builds")}, indent=2), "```"]
    file_max = int(run.get("file_max", DEFAULT_FILE_MAX))
    reds = [r for r in results if r["verdict"] == "red"]
    filed = ", ".join("`%s`" % bug_key(r["name"], run) for r in reds[:file_max]) or "nothing"
    over = len(reds) - file_max
    extra = "; %d more red, over the run's cap of %d, listed in the first" % (over, file_max) if over > 0 else ""
    # S2 files nothing: filing is S7's (canary R13), which turns this back to "Filed:" once its call reads the issue back
    lines += ["", "To file: " + filed + extra + "."]
    lost = sum(1 for r in results if r.get("transport"))
    if lost:
        lines.append("Transport: %d scenario(s) blocked because the controller lost the node; nothing filed for them." % lost)
    samples = run.get("memory_samples") or []
    if samples and run.get("min_avail_mib") is not None:
        lines.append("Memory: lowest host available %d MiB (%d sample(s))." % (run["min_avail_mib"], len(samples)))
    if run.get("stop_error"):
        lines.append("Stop: failed (%s)." % run["stop_error"])
    if run.get("interrupted"):
        lines.append("Interrupted: %s." % run["interrupted"])
    if run.get("error"):
        lines.append("Error: %s (shakedown's own, exit 4)." % _one_line(str(run["error"])))
    if run.get("left_queued"):
        lines.append("Left queued: %s." % _one_line(str(run["left_queued"])))
    if run.get("lane_left_off"):
        lines.append("Builds lane: left off on the node (%s)." % _one_line(str(run["lane_left_off"])))
    if "node_dropped" in run and run.get("target", "node") == "node":
        if run.get("drop_failed"):
            state = "drop failed"
        else:
            state = "dropped" if run["node_dropped"] else "kept"
        lines.append("Node: %s (%s)." % (state, run.get("drop_reason", "")))
    return "\n".join(lines) + "\n"


def write_report(dest: Path, run: dict[str, Any], results: list[dict[str, Any]]) -> str:
    """Write report.json and report.md into dest and return the markdown text."""
    dest.mkdir(parents=True, exist_ok=True)
    md = report_md(run, results)
    (dest / "report.json").write_text(
        json.dumps({"run": run, "results": results}, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (dest / "report.md").write_text(md, encoding="utf-8")
    return md


def verdict_exit_code(results: list[dict[str, Any]]) -> int:
    """0 all green, 1 any red, 3 no red and at least one blocked."""
    if any(r["verdict"] == "red" for r in results):
        return 1
    if any(r["verdict"] == "blocked" for r in results):
        return 3
    return 0
