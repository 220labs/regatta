"""Offline sweep and builder alarm regressions, using stand-ins and local git histories."""
import importlib.machinery
import ast
import os
from pathlib import Path
import plistlib
import shutil
import sys
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

q = importlib.machinery.SourceFileLoader("dq_ff", sys.argv[1]).load_module()
q.session_unattended = lambda: False
q.ancestry = lambda: []
q.logdir = lambda: Path(sys.argv[2])
with patch.dict(os.environ, {}, clear=True), patch.object(q.common, "config_lines", return_value=[]), patch.object(q.common, "tool", return_value="/example/health"), patch.object(q.subprocess, "Popen") as child:
    q.primary_ff_soon()
    assert child.call_count == 1
    assert child.call_args.args[0] == ["bash", "/example/health", "--ff-only", "--scheduled"]
    assert child.call_args.kwargs["start_new_session"] is True
    q.session_unattended = lambda: True
    q.primary_ff_soon()
    assert child.call_count == 1
    q.session_unattended = lambda: False
    # Attended agents carry either a session marker or a recognizable ancestor.
    # No private checkout worker may be launched by either road.
    for marker in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_CI",
                   "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI",
                   "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
        with patch.dict(os.environ, {marker: "session"}):
            # Exercise the real unattended-marker reader as well as the attended markers.
            with patch.object(q, "session_unattended", lambda: bool(os.environ.get("REGATTA_UNATTENDED") or os.environ.get("CLAUDE_UNATTENDED"))):
                q.primary_ff_soon()
        assert child.call_count == 1, marker
    for command in ("/bin/claude", "/bin/codex", "/bin/agy", "/bin/gemini", "/bin/antigravity",
                    "/vendor/claude/versions/1", "/vendor/@openai/codex/cli.js", "/vendor/antigravity-cli/cli.js"):
        with patch.object(q, "ancestry", return_value=[(42, command)]):
            q.primary_ff_soon()
        assert child.call_count == 1, command
    with patch.object(q, "ancestry", return_value=None):
        q.primary_ff_soon()
    assert child.call_count == 1
    with patch.object(q.common, "config_lines", return_value=["off"]):
        q.primary_ff_soon()
    assert child.call_count == 1
# Even a writes-only early return, or a failed sweep, must start the upkeep.
q.primary_ff_soon, q.words_tend = Mock(), Mock()
q._sweep = lambda a, ctx, **_: 0   # cmd_sweep passes vendor_rescued= since vendor-checkpoints
assert q.cmd_sweep(None, None) == 0
assert q.primary_ff_soon.call_count == 1


def failed(a, ctx, **_):
    raise RuntimeError("offline")


q._sweep = failed
try:
    q.cmd_sweep(None, None)
except RuntimeError:
    pass
assert q.primary_ff_soon.call_count == 2

# The public twin omits builder-host. Its queue helper still runs every public
# regression above and exits successfully without reading that private tool.
builder = Path(sys.argv[1]).parent / "builder-host"
if not builder.is_file():
    print("ok")
    sys.exit(0)

# Repeat against a small public-file projection with builder-host absent. Its
# shared core comes from the normal module lookup; none of its private cases run.
with tempfile.TemporaryDirectory(dir=sys.argv[2]) as temp:
    root = Path(temp).resolve()
    target = root / "wharf-runs"
    for rel in ("bin/dispatch-queue", "lib/core_path.py", "lib/cycles.py", "lib/finish_capability.py", "lib/judge_store.py", "lib/laptop_report.py", "lib/records_ref.py", "lib/session_lineage.py", "lib/shared_builders.py", "lib/siderefs.py", "tests/primary_ff_test.py"):
        source = Path(sys.argv[1]).resolve().parent.parent / rel
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
    env = dict(os.environ, REGATTA_HOME=str(q.common.regatta_root()), PYTHONDONTWRITEBYTECODE="1")
    projected = subprocess.run([sys.executable, str(target / "tests/primary_ff_test.py"),
                                str(target / "bin/dispatch-queue"), str(root)],
                               capture_output=True, text=True, env=env, check=True)
    assert projected.stdout.strip() == "ok", projected.stdout + projected.stderr

# Run the builder's actual wrapper with stand-ins: health moves its clone, then
# the wrapper refreshes vendor/reporting hooks before dispatching the sweep.
tree = ast.parse((Path(sys.argv[1]).parent / "builder-host").read_text())
wrapper = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == "FF" for t in n.targets))
if len(sys.argv) > 3:
    with open(sys.argv[3], "rb") as stream:
        wrapper = plistlib.load(stream)["ProgramArguments"][2]
with tempfile.TemporaryDirectory(dir=sys.argv[2]) as temp:
    root = Path(temp).resolve()
    clone, bins, user = root / "clone", root / "bin", root / "user"
    bins.mkdir()
    user.mkdir()
    scripts = {
        bins / "git": '#!/bin/sh\n[ "$*" = "rev-parse HEAD" ] || exit 64\n[ -f "$FF_STATE_DIR/moved" ] && echo after || echo before\n',
        clone / "modules/lighthouse/bin/health": '#!/bin/sh\n[ "$*" = "--ff-only" ] || exit 64\necho health\ntouch "$FF_STATE_DIR/moved"\n',
        clone / "modules/lighthouse/bin/vendor-hooks": 'print("vendor-hooks")\n',
        clone / "modules/keel/bin/sheep": 'print("sheep")\n',
        clone / "modules/wharf-runs/bin/dispatch": '#!/bin/sh\n[ "$*" = "--sweep" ] || exit 64\necho sweep\n',
    }
    for path, text in scripts.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)
    env = dict(os.environ, HOME=str(user), PATH=str(bins) + os.pathsep + os.environ["PATH"], FF_STATE_DIR=str(root))
    subprocess.run(["/bin/sh", "-c", wrapper, str(clone)], check=True, env=env)
    log = user / "Library/Logs/claude-weekly/queue-jobs.log"
    assert log.read_text().splitlines() == ["health", "vendor-hooks", "sheep", "sweep"]

# Provisioning copies and whitelists both required alarm keys. Check validates
# the builder's own copies even where its wall hides the owner's config.
bh = importlib.machinery.SourceFileLoader("bh_ff", str(Path(sys.argv[1]).parent / "builder-host")).load_module()
with tempfile.TemporaryDirectory(dir=sys.argv[2]) as temp:
    root = Path(temp)
    owner = root / "owner-config"
    values = {"helm/logbook-repo": b"example/logbook\n", "helm/mention": b"@acct-owner\n"}
    for key, value in values.items():
        path = owner / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        assert key in bh.KEY_NAMES and key in bh.REQUIRED
        assert bh.alarm_config_valid(key, value)
        assert not bh.alarm_config_valid(key, b"")
        assert not bh.alarm_config_valid(key, b"invalid")
    h = SimpleNamespace(ocfg=owner, home=root / "builder", cfg=root / "builder-config", cap=None)
    h.value = lambda key, how: bh.Host.value(h, key, how) if how == "copy" else None
    written = {}
    def write(host, path, value, **kw):
        written[str(path.relative_to(h.cfg))] = value
        return "made"
    with patch.object(bh, "mkdir_as"), patch.object(bh, "write_as", side_effect=write), patch.object(bh, "say"):
        bh.step_config(h, SimpleNamespace(dry_run=False))
    assert written == values

# The real health command must see a clean scratch clone with its own core and
# tracked fixtures, rather than depend on the removed direct git fetch/merge.
with tempfile.TemporaryDirectory(dir=sys.argv[2]) as temp:
    root = Path(temp).resolve()
    origin, clone, user, config = (root / n for n in ("origin", "clone", "user", "config"))
    modules = Path(sys.argv[1]).resolve().parents[2]
    origin.mkdir()
    (origin / "modules").mkdir()
    shutil.copytree(modules / "regatta", origin / "modules/regatta", ignore=shutil.ignore_patterns("__pycache__"))
    scripts = {
        "modules/lighthouse/bin/health": (modules / "lighthouse/bin/health").read_text(),
        "modules/lighthouse/lib/health_ff.py": (modules / "lighthouse/lib/health_ff.py").read_text(),
        "modules/lighthouse/lib/find_core.py": (modules / "lighthouse/lib/find_core.py").read_text(),
        "modules/lighthouse/bin/vendor-hooks": 'from pathlib import Path\nPath("applied").open("a").write("apply\\n")\n',
        "modules/keel/bin/sheep": 'from pathlib import Path\nPath("gated").open("a").write("gate\\n")\n',
        "modules/wharf-runs/bin/dispatch": '#!/bin/sh\necho sweep >> swept\n',
        ".claude-plugin/marketplace.json": '{}\n',
        ".gitignore": 'applied\ngated\nswept\n',
    }
    for name, text in scripts.items():
        path = origin / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)
    (config / "wharf-runs").mkdir(parents=True)
    (config / "wharf-runs/host").write_text("buildbox-codex\n")
    env = dict(os.environ, HOME=str(user), REGATTA_CONFIG=str(config), REGATTA_HOME=str(clone),
               CLAUDE_REPOS_JSON=str(root / "absent-registry"), HEALTH_LOG_DIR=str(root / "logs"),
               GIT_CONFIG_GLOBAL=str(root / "gitconfig"), GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(name, None)
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=t@t", *map(str, args)],
                                       env=env, stderr=subprocess.DEVNULL, text=True).strip()
    git("init", "-q", "-b", "main", origin)
    git("-C", origin, "add", "-A")
    git("-C", origin, "commit", "-qm", "one")
    git("clone", "-q", origin, clone)
    subprocess.run(["/bin/sh", "-c", wrapper, str(clone)], env=env, check=True)
    assert not (clone / "applied").exists() and not (clone / "gated").exists()
    git("-C", origin, "commit", "-q", "--allow-empty", "-m", "two")
    subprocess.run(["/bin/sh", "-c", wrapper, str(clone)], env=env, check=True)
    assert git("-C", clone, "rev-parse", "HEAD") == git("-C", origin, "rev-parse", "HEAD")
    assert (clone / "applied").read_text().splitlines() == ["apply"]
    assert (clone / "gated").read_text().splitlines() == ["gate"]
    assert (clone / "swept").read_text().splitlines() == ["sweep", "sweep"]
    # D1-A: a landing that breaks health_ff.py is fetched past by the raw clean-main ff, so its fix still arrives.
    good = (origin / "modules/lighthouse/lib/health_ff.py").read_text()
    (origin / "modules/lighthouse/lib/health_ff.py").write_text("this is not python (\n")
    git("-C", origin, "commit", "-qam", "three: broken")
    subprocess.run(["/bin/sh", "-c", wrapper, str(clone)], env=env, check=True)
    assert git("-C", clone, "rev-parse", "HEAD") == git("-C", origin, "rev-parse", "HEAD")
    (origin / "modules/lighthouse/lib/health_ff.py").write_text(good)
    git("-C", origin, "commit", "-qam", "four: fixed")
    subprocess.run(["/bin/sh", "-c", wrapper, str(clone)], env=env, check=True)
    assert git("-C", clone, "rev-parse", "HEAD") == git("-C", origin, "rev-parse", "HEAD")
    assert (clone / "modules/lighthouse/lib/health_ff.py").read_text() == good
    assert (clone / "applied").read_text().splitlines() == ["apply"] * 3
    assert (clone / "swept").read_text().splitlines() == ["sweep"] * 4
print("ok")
