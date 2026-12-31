"""A sandboxed vendor turn's road to GitHub (docs/vendor-github-parity-redo-2026-12-21.md S6, S7): wharf's gh gate first on
its CLI's PATH, and a run record that says remote-only on the CLI's process.

    facts = start(folder)            before the CLI first starts: whose repository and branch FOLDER is
    env = enter(env, folder)         the turn's environment, with the gate and the no-token value
    stamp(pid, folder, facts, env)   the CLI's process, before the prompt goes in

Antigravity's sandbox can be left for one plain command, so its turn needs no more. Codex's (alone or as an Orca worker)
cannot, and its tool shell finds the relay's client instead (bin/ghrelay.py):

    prepare(box)                           before the fence is drawn and before a detach: the client staged where the turn
                                           reads and cannot write; this process's records kept
    env = relay(box, env, folder, facts)   enter(), and the client's broker started on a queue in the scratch folder
    argv = shell_args(env)                 Codex's flags for its tool shell, where alone the client is on PATH

The turn owns its folder, so FACTS are read once a conversation and kept by the caller: a later turn's own look would read
what the turn before it left there. Each piece is lighthouse's own for a Claude session (hooks/tool_path.py). None raises: a
host without lighthouse, wharf or a readable git config gives a turn with no gate, whose sandbox has no network and whose
hook then lets no gh out of it."""
import os
import contextlib
import json
import shutil
import stat
import tempfile
import subprocess
import sys
from pathlib import Path

import common


# run_context's DAMAGED, spelled out: a core that does not load has none
UNREAD = {"unattended": "unreadable", "folders": [], "keys": {}, "fence_all": True, "own": [], "own_unknown": True,
          "remote_only": False, "session": False}


def _tool_path():
    hooks = Path(__file__).resolve().parents[2] / "lighthouse" / "hooks"
    if not (hooks / "tool_path.py").is_file():
        hooks = Path(common.module_path("lighthouse") or hooks.parent) / "hooks"
    return common.load_source("ghgate_tool_path", str(hooks / "tool_path.py"))   # the name in the call: classes.sh reads it


def _said(what, why):
    print("gh gate: %s (%s)" % (what, type(why).__name__), file=sys.stderr)


def start(folder, quiet=False):
    """{"key", "own"}: FOLDER's registry key and its [OWNER/NAME, branch], each None where it does not read."""
    try:
        import run_context
        tool = _tool_path()
        return {"key": tool.start_key(common, run_context, folder), "own": tool.start_own(common, run_context, folder)}
    except Exception as e:  # cq: broad-except no facts brake every write and open no confidential scope
        if not quiet:   # a relay start says once, at stage(), whether the whole road is available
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


def stamp(pid, folder, facts, env, above=None):
    """The run record of PID, the turn's CLI, from FACTS and whether nobody watches, by the signs a Claude session's stamp
    goes by, in ENV or in this launcher's own environment, which holds those a child's drops; whether it was written.
    ABOVE: the records of a caller PID no longer hangs from (above()), which narrow this one."""
    try:
        import run_context
        if above is not None:
            return _relay().imprint(run_context, pid, _record(env, [os.path.abspath(folder)], facts, above))
        marker = _tool_path().resolved_unattended
        alone = marker(common, env) or marker(common, os.environ)
        return run_context.stamp(pid, {"unattended": alone, "folder": os.path.abspath(folder),
                                       "key": (facts or {}).get("key"), "own": (facts or {}).get("own"),
                                       "remote_only": True, "session": True})
    except Exception as e:  # cq: broad-except no record: the hook then lets no gh out of the sandbox
        _said("no run record, so this turn gets no gh", e)
        return False


def _relay():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))  # cq: path-load this module's broker
    import ghrelay
    return ghrelay


_HELD = []   # above() as prepare() read it: a fork keeps it, and no file or command line shows it


def above():
    """The run records over this process, nearest first; the strictest one where they cannot all be read. A launcher that
    detaches its turn reads them first (prepare): a detached process hangs from pid 1, and its caller's fence would be lost."""
    if _HELD:
        return _HELD[0]
    try:
        import run_context
        chain, whole = run_context.chain()
        found = [r for p, s in chain if (r := run_context._found(run_context.folder(reading=True), p, s))]
    except Exception:  # cq: broad-except what does not read is the strictest, never none
        whole = False
    return found if whole else [dict(UNREAD)]


def prepare(box, detaches=True):
    """What a relay turn needs from before its fence is drawn and, where its launcher DETACHES, before that. One that fails
    says so at stage(). A launcher that stays and runs many turns holds no records: each turn reads its own."""
    with contextlib.suppress(Exception):
        if detaches:
            _HELD[:] = [above()]
        _client(box, box.temp)


def _client(box, scratch):
    """The folder the tool shell finds gh in, made with BOX and gone with it. Codex runs an approved command outside its
    sandbox with the tool shell's PATH, so whoever writes here chooses that command's git and python3: it stands in no
    folder the turn writes or a broker writes for it (ghrelay.client_home), and fence_profile gives it a read row where it
    finds it made. One try a BOX, so that a client whose row the fence could not draw is never used."""
    made = getattr(box, "_gh_client", None)
    if made is not None:
        if not made:
            raise ValueError("the GitHub client could not be made")
        return
    box._gh_client = False
    ghrelay, gate = _relay(), _tool_path().gate_dir()
    if not gate or not scratch:
        raise ValueError("the GitHub relay needs wharf's gate and the turn's scratch folder")
    home, tree = Path(ghrelay.client_home(scratch)), getattr(getattr(box, "spec", None), "tree", None)
    if tree and _inside(home, tree):
        raise ValueError("the relay's client would stand in the checkout, which the turn writes")
    if sys.platform != "darwin":   # under HOME
        if tree and not _inside(tree, home.parents[2]):   # HOME is denied whole there: a row in it would open the walk
            raise ValueError("the checkout is outside the home folder, where the relay's client stands")
        for level in (home.parents[1], home.parent):
            level.mkdir(mode=0o700, exist_ok=True)
            st = os.lstat(level)
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise ValueError("a level above the relay's client is not this user's own closed folder")
    home.mkdir(mode=0o700)
    if getattr(box, "_stack", None) is not None:
        box._stack.callback(shutil.rmtree, str(home), ignore_errors=True)
    for part in ("gate", "hooks", ".claude-plugin"):
        (home / part).mkdir()
    shutil.copy2(Path(gate) / "gh", home / "gate/gh")
    shutil.copy2(ghrelay.__file__, home / "gate/gh.py")
    (home / ".claude-plugin/plugin.json").write_text('{"name":"wharf"}')
    for name in ("gh_policy.py", "gh_reference.tsv", "run_gh.py"):
        shutil.copy2(Path(gate).parent / "hooks" / name, home / "hooks" / name)
    box._gh_client = True


def _record(env, roots, facts, over):
    """The context of a turn that may read ROOTS, under the records OVER it. Orca's stands on a command line, so it names no
    folder of a record above: a repository known by its path alone fences every scope instead."""
    import run_context
    facts, marker = facts or {}, _tool_path().resolved_unattended
    raw = dict(session=True, unattended=marker(common, env) or marker(common, os.environ), folders=roots,
               keys=dict.fromkeys(roots, facts.get("key")), fence_all=False, remote_only=True,
               own=[facts["own"]] if facts.get("own") else [], own_unknown=not facts.get("own"))
    got = run_context.strictest([raw, *over])
    keys = [k for k in got["keys"] if k in raw["keys"].values() or not os.path.isabs(k)]
    return {**got, "folders": roots, "keys": keys, "fence_all": got["fence_all"] or keys != got["keys"]}


def _offline(env, why):
    """ENV with no road to GitHub, and one line that says so: the turn itself still starts."""
    _said("off for this turn, which gets no gh", why)
    return {**{k: v for k, v in env.items() if k != "REGATTA_GH_RELAY_DIR"}, "GH_TOKEN": getattr(common, "GH_NO_TOKEN", "gh-gate")}


def stage(box, env, folder, facts, scratch=None, over=None):
    """An absent relay leaves the existing sandboxed turn offline, with one diagnostic."""
    try:
        return _stage(box, env, folder, facts, scratch, over)
    except Exception as e:  # cq: broad-except an older peer lacks a name this reads; a turn never waits on GitHub's road
        if getattr(box, "_gh_client", False):   # Orca's serve, which would remove it, never starts
            with contextlib.suppress(Exception):
                shutil.rmtree(_relay().client_home(scratch or box.temp), ignore_errors=True)
        return _offline(env, e), None


def _stage(box, env, folder, facts, scratch, over):
    """The turn's environment, its client staged, and the launcher's broker arguments. Codex finds the programs of its
    hooks, which run outside its sandbox, on this environment's PATH: it holds the gate itself, not the client."""
    ghrelay, gate = _relay(), _tool_path().gate_dir()
    scratch = scratch or box.temp
    _client(box, scratch)
    queue = tempfile.mkdtemp(prefix="gh-relay.", dir=scratch)   # the box's supervisor owns scratch after disown
    record = _record(env, [os.path.abspath(folder), scratch], facts, above() if over is None else over)
    env = enter(env, folder)
    env["PATH"] = os.pathsep.join(p for p in (env.get("PATH") or os.defpath).split(os.pathsep) if not _inside(p, scratch))
    # Codex's credential filter drops counted config. Derive its helper afresh, even if the launcher already
    # names the gate's helper (git_cred_env's idempotence would otherwise leave the child with no pairs).
    counted = lambda k: k == "GIT_CONFIG_COUNT" or k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    host = {k: v for k, v in os.environ.items() if not counted(k) and k != "GIT_CONFIG_PARAMETERS"}
    try:
        rows = subprocess.run([sys.executable, "-I", str(Path(gate).parent / "hooks/run_gh.py"), "git-cred-env",
                               str(Path(gate) / "git-credential")], env=host, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=10, check=True).stdout.splitlines()
    except (OSError, subprocess.SubprocessError) as e:
        raise ValueError("the GitHub relay could not read the host's git helpers") from e
    env = {k: v for k, v in env.items() if not counted(k)}
    env.update(dict(row.split("=", 1) for row in rows))
    env[ghrelay.RELAY], env["GH_TOKEN"] = queue, common.GH_NO_TOKEN
    return env, (queue, record, gate)


def relay(box, env, folder, facts, scratch=None, over=None):
    """GitHub's own lifetime, independent of vendorbox's render rows."""
    got, args = stage(box, env, folder, facts, scratch, over)
    if args:
        try:
            box._gh_stack = box._stack.enter_context(contextlib.ExitStack())
            box._gh_stack.enter_context(_relay().broker(*args))
        except Exception as e:  # cq: broad-except a broker that does not start leaves the turn offline
            return _offline(env, e)
    return got


# what Codex's tool shell keeps beside its core variables: the run's marks and check paths, a build's result tool, the
# renderer's client, the config a tool of ours reads, and who a commit is from
SHELL = ("GH_TOKEN", "TMPDIR", "LANG", "CHECK_LOGS", "CHECK_PASS_TTL", "PLAN_HARNESS", "CLAUDE_UNATTENDED", "DISPATCH_DEPTH",
         "DISPATCH_MAX_DEPTH", "BUILD_RESULT", "BUILD_RESULT_TOOL", "BUILD_RESULT_WORKTREE", "KEEL_CHROME", "CHROME",
         "CLAUDE_REPOS_JSON", "SESSIONPIPE_LAUNCHED_BY", "DEVELOPER_DIR", "CODEX_HOME")
SHELL_STARTS = ("GIT_CONFIG_", "GIT_AUTHOR_", "GIT_COMMITTER_", "LC_", "REGATTA_")


def shell_args(env):
    """Codex's core inheritance drops custom names: set the complete shell environment from the launcher's copy, the
    relay's client first on its PATH. No startup file may put another gh before it, so the shell is no login shell and a
    zsh looks for its .zshenv where enter() says. The folder Codex adds for its own `apply_patch` is not on this PATH: it
    takes a plain one, or one after `cd X &&`, itself, and one inside a script finds no such command."""
    pairs = {k: v for k, v in env.items() if k in SHELL or k.startswith(SHELL_STARTS)}
    login = []
    if env.get("REGATTA_GH_RELAY_DIR"):
        gate = os.path.join(_relay().client_home(os.path.dirname(env["REGATTA_GH_RELAY_DIR"])), "gate")
        pairs.update({k: env[k] for k in ("ZDOTDIR",) if k in env}, PATH=gate + os.pathsep + (env.get("PATH") or os.defpath))
        login = ["-c", "allow_login_shell=false"]
    elif "PATH" in env:
        pairs["PATH"] = env["PATH"]
    return ["-c", 'shell_environment_policy.inherit="core"', *login, "-c", "shell_environment_policy.set=" +
            "{" + ", ".join(json.dumps(k) + "=" + json.dumps(v, ensure_ascii=False) for k, v in sorted(pairs.items())) + "}"]
