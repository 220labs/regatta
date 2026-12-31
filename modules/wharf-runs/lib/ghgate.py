"""An Antigravity turn's road to GitHub (docs/vendor-github-parity-redo-2026-12-21.md S6): wharf's gh gate first on its
PATH, and a run record that says remote-only on the CLI's process.

    facts = start(folder)            before the CLI first starts: whose repository and branch FOLDER is
    env = enter(env, folder)         the turn's environment, with the gate and the no-token value
    stamp(pid, folder, facts, env)   the CLI's process, before the prompt goes in

The turn owns its folder, so FACTS are read once a conversation and kept by the caller: a later turn's own look would read
what the turn before it left there. Each piece is lighthouse's own for a Claude session (hooks/tool_path.py). None raises: a
host without lighthouse, wharf or a readable git config gives a turn with no gate, whose sandbox has no network and whose
hook then lets no gh out of it."""
import os
import sys
from pathlib import Path

import common


def _tool_path():
    hooks = Path(__file__).resolve().parents[2] / "lighthouse" / "hooks"
    if not (hooks / "tool_path.py").is_file():
        hooks = Path(common.module_path("lighthouse") or hooks.parent) / "hooks"
    return common.load_source("ghgate_tool_path", str(hooks / "tool_path.py"))   # the name in the call: classes.sh reads it


def _said(what, why):
    print("gh gate: %s (%s)" % (what, type(why).__name__), file=sys.stderr)


def start(folder):
    """{"key", "own"}: FOLDER's registry key and its [OWNER/NAME, branch], each None where it does not read."""
    try:
        import run_context
        tool = _tool_path()
        return {"key": tool.start_key(common, run_context, folder), "own": tool.start_own(common, run_context, folder)}
    except Exception as e:  # cq: broad-except no facts brake every write and open no confidential scope
        _said("the run's repository is not known, so its writes are refused", e)
        return {}


def _inside(entry, folder):
    """Whether a PATH ENTRY is one the turn could write: under FOLDER, or no absolute path."""
    real = os.path.realpath(folder)
    return not os.path.isabs(entry) or (os.path.realpath(entry) + "/").startswith(real.rstrip("/") + "/")


def enter(env, folder):
    """ENV with the gate first on PATH, no entry of PATH in FOLDER (the gate runs outside the sandbox), GH_TOKEN the
    no-token value and git's gh helper the gate's; ENV as it is where there is no gate or git's helpers do not read.
    agy runs each command in `$SHELL -c`, one that leaves the sandbox too, so no startup file of the turn's is read: zsh
    looks for its .zshenv in the gate's own no-git folder, which holds none, and BASH_ENV and ENV go. A bash of level 1
    under ssh, or with a socket for its stdin, reads the home's .bashrc: SHLVL puts it at 2. A fish or tcsh reads its own
    whatever is set, so lighthouse's vendor_hook.py lets nothing out there. REGATTA_GH_REMOTE_ONLY has the gate refuse a
    call whose run record it does not find, which it would else run in the turn's folder."""
    try:
        tool = _tool_path()
        gate = tool.gate_dir()
        if not gate:
            return env
        rows = tool._run_gh(gate).git_cred_env(os.path.join(gate, "git-credential"))
        kept = [p for p in (env.get("PATH") or os.defpath).split(os.pathsep) if p != gate and not _inside(p, folder)]
        env = {**env, **dict(row.split("=", 1) for row in rows), "PATH": os.pathsep.join([gate, *kept])}
        env["GH_TOKEN"], env["REGATTA_GH_REMOTE_ONLY"] = common.GH_NO_TOKEN, "1"
        env["ZDOTDIR"], env["SHLVL"] = os.path.join(gate, "no-git"), "1"
        for name in ("BASH_ENV", "ENV"):
            env.pop(name, None)
        return env
    except Exception as e:  # cq: broad-except whose helper git runs is not known: no gate, so no gh, as dispatch does
        _said("off for this turn, which gets no gh", e)
        return env


def stamp(pid, folder, facts, env):
    """The run record of PID, the turn's CLI, from FACTS and whether nobody watches, by the signs a Claude session's stamp
    goes by, in ENV or in this launcher's own environment, which holds those a child's drops; whether it was written."""
    try:
        import run_context
        marker = _tool_path().resolved_unattended
        alone = marker(common, env) or marker(common, os.environ)
        return run_context.stamp(pid, {"unattended": alone, "folder": os.path.abspath(folder),
                                       "key": (facts or {}).get("key"), "own": (facts or {}).get("own"),
                                       "remote_only": True, "session": True})
    except Exception as e:  # cq: broad-except no record: the hook then lets no gh out of the sandbox
        _said("no run record, so this turn gets no gh", e)
        return False
