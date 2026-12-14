#!/usr/bin/env python3
"""Stall policy discovery and fence logging themselves; fallback must use no filesystem discovery, and a deny the
child decided before a logging stall is relayed as it decided it."""
import glob
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import subprocess
import sys
import tempfile
import time
import types


def driver(hook, root, case):
    root = Path(root)
    parent = os.getpid()
    fork, fork_started = os.fork, [False]
    read, mkdir, write = Path.read_text, Path.mkdir, Path.write_text
    accounts, orca, repos = root / "accounts.json", root / "orca.json", root / "repos.json"
    target = {"accounts": accounts, "cached-home": orca, "scope": repos}.get(case)
    pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_dir=str(root / "account"))

    class Retried(BaseException):
        pass

    def stall():
        write(root / (case + ".started"), str(os.getpid()))
        time.sleep(6)
        write(root / (case + ".finished"), "done")
        os._exit(0)   # end this owned stand-in child once its simulated syscall wakes

    def policy_read(path, *args, **kwargs):
        if os.getpid() == parent and (path in (accounts, orca, repos) or root / "config" in path.parents):
            write(root / (case + ".retry"), str(path))
            raise Retried("parent retried policy discovery after timeout")
        if path == target:
            stall()
        return read(path, *args, **kwargs)

    def logging_mkdir(path, *args, **kwargs):
        if path == root / "logs":
            if os.getpid() == parent:
                write(root / (case + ".retry"), str(path))
                raise Retried("parent retried fence mkdir after timeout")
            stall()
        return mkdir(path, *args, **kwargs)

    def user_home(name):
        if os.getpid() == parent and (case != "config-user-logging" or fork_started[0]):
            write(root / (case + ".retry"), name)
            raise Retried("parent retried user database lookup after timeout")
        if case.endswith("user-stall"):
            stall()
        return types.SimpleNamespace(pw_dir=str(root if case == "config-user-logging" else root / "offsite-tree"))

    def checked_fork():
        fork_started[0] = True
        return fork()

    def drive_glob(pattern, *args, **kwargs):
        if "GoogleDrive-" in pattern:
            if os.getpid() == parent:
                write(root / (case + ".retry"), pattern)
                raise Retried("parent retried the Drive glob after timeout")
            stall()
        return real_glob(pattern, *args, **kwargs)

    real_glob = glob.glob
    if case.endswith("glob-stall"):
        glob.glob = drive_glob
    Path.read_text = policy_read
    if case == "logging" or case.endswith("-logging"):
        Path.mkdir = logging_mkdir
    if case.endswith("user-stall") or case in ("cached-user-logging", "config-user-logging"):
        pwd.getpwnam = user_home
    if case == "config-user-logging":
        os.environ.update(REGATTA_CONFIG="~acct-remote/config", REGATTA_STATE="~acct-remote/state")
        os.fork = checked_fork
    runpy.run_path(hook, run_name="__main__")


def logged(case):
    return case == "logging" or case.endswith("-logging")


def main(hook, parent_dir=None):
    with tempfile.TemporaryDirectory(prefix="secrets-budget-", dir=parent_dir) as tmp:
        # reached through a link, as a Mac's /var/folders is: the fence's forms are real paths, a request's its text
        (Path(tmp) / "real").mkdir()
        root, real = Path(tmp) / "via", Path(tmp) / "real"
        root.symlink_to(real, target_is_directory=True)
        os.environ.update(HOME=str(root / "account"), REGATTA_CONFIG=str(root / "config"))
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta" / "tests"))
        import own_config
        own_config.own(tmp, "secrets_budget.py")
        cfg = root / "config"
        (cfg / "regatta").mkdir(parents=True)
        (root / "account").mkdir()
        (cfg / "regatta" / "projects").write_text(str(root / "projects"))
        (cfg / "regatta" / "log-dir").write_text(str(root / "logs"))
        (cfg / "lighthouse").mkdir()
        (cfg / "lighthouse" / "guarded-dirs").write_text(str(root / "guarded") + "\n")
        (root / "guarded").mkdir()
        (root / "accounts.json").write_text(json.dumps({"accounts": [
            {"provider": "codex", "label": "extra", "home": str(root / "custom-seat")}]}))
        (root / "orca.json").write_text("{}")
        (root / "repos.json").write_text(json.dumps({"repos": {"sealed": {}, "open": {}},
            "scopes": {"sealed": {"repos": ["sealed"], "confidential": True}}}))
        repo = root / "projects" / "sealed"
        repo.mkdir(parents=True)
        git_env = dict(os.environ, GIT_CONFIG_GLOBAL=str(root / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (root / "gitconfig").write_text('[user]\nname = Fixture\nemail = fixture@example.invalid\n')
        for args in (("init", "-q", "-b", "main"), ("commit", "-qm", "fixture", "--allow-empty"),
                     ("worktree", "add", "-qb", "external", str(root / "offsite-tree"))):
            subprocess.run(["git", "-C", str(repo), *args], env=git_env, check=True, capture_output=True)
        memory = root / "account" / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(repo))
        memory.mkdir(parents=True)
        (root / "memory-store").mkdir()
        (memory / "memory").symlink_to(root / "memory-store", target_is_directory=True)
        env = dict(os.environ, ACCOUNTS_FILE=str(root / "accounts.json"), ACCOUNT_ORCA_FILE=str(root / "orca.json"),
                   CLAUDE_REPOS_JSON=str(root / "repos.json"), SECRETS_GUARD_BUDGET="3",
                   SECRETS_GUARD_DIR=str(root / "closed"), SECRETS_GUARD_STALL="", CLAUDE_PROJECT_DIR="")
        failures, stalled = [], []
        for case, path, want in (
            ("accounts", root / "notes.md", False),
            ("cached-home", root / "custom-seat" / "auth.json", True),
            ("scope", root / ".env", True),
            ("logging", root / "projects" / "sealed" / "notes.md", True),
            ("external-logging", root / "offsite-tree" / "notes.md", True),
            ("resolved-logging", root / "memory-store" / "notes.md", True),
            ("user-stall", "~acct-remote/notes.txt", False),
            ("cached-user-logging", "~acct-remote/notes.txt", True),
            # the fallback judges from what the child retained after discovery: an external worktree and a linked
            # memory root by their real paths, and the checkout through the link its forms were resolved past
            ("tree-user-stall", "~acct-remote/x %s" % (real / "offsite-tree" / "notes.md"), True),
            ("memory-user-stall", "~acct-remote/x %s" % (real / "memory-store" / "notes.md"), True),
            ("link-user-stall", "~acct-remote/x %s" % (root / "projects" / "sealed" / "notes.md"), True),
            # the Drive glob at import stalls: every small policy file was read before it, so the guarded dirs and
            # the configured projects folder (not the home folder's) still wall
            ("guarded-glob-stall", root / "guarded" / "token", True),
            ("projects-glob-stall", root / "projects" / "sealed" / "notes.md", True),
            ("config-user-logging", root / "projects" / "sealed" / "notes.md", True),
            ("normal", root / "projects" / "sealed" / "notes.md", True),
        ):
            event = dict(hook_event_name="PreToolUse", tool_name="Read", tool_input={"file_path": str(path)},
                         cwd=str(root / "projects" / "open"), session_id="budget-case")
            if str(path).startswith("~"):
                event.update(tool_name="Bash", tool_input={"command": "cat " + str(path)})
            result = subprocess.run([sys.executable, __file__, "--driver", hook, str(root), case], env=env,
                                    input=json.dumps(event), capture_output=True, text=True, timeout=20)
            answer = json.loads(result.stdout) if result.stdout.strip() else {}
            denied = answer.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
            if case != "normal":
                stalled.append(case)
            checks = (result.returncode == 0, denied == want, "_policy" not in answer,
                      not (root / (case + ".retry")).exists(),
                      case == "normal" or (root / (case + ".started")).exists(),
                      # a logging stall comes after the child's verdict, which the parent relays: no fallback
                      ("judged by the text alone" in result.stderr) == (case != "normal" and not logged(case)),
                      not logged(case) or not (root / "logs" / "fence.log").exists(),
                      case != "normal" or (root / "logs" / "fence.log").is_file())
            if not all(checks):
                failures.append((case, checks, result.stdout, result.stderr))
            print("%s secrets budget: %s" % ("FAIL" if not all(checks) else "ok", case), flush=True)
        # Each finite stand-in finishes before its fixture is removed; no sleeping child is left behind.
        end = time.monotonic() + 15
        while any(not (root / (case + ".finished")).exists() for case in stalled) and time.monotonic() < end:
            time.sleep(0.05)
        assert all((root / (case + ".finished")).exists() for case in stalled), "stand-in did not finish"
        assert not failures, failures


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--driver":
        driver(*sys.argv[2:])
    else:
        main(str(Path(sys.argv[1]).resolve()), sys.argv[2] if len(sys.argv) > 2 else None)
