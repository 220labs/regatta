#!/usr/bin/env python3
"""lighthouse's hooks judge a path near the NAS root by the core's walk (docs/vendor-nas-write-guard-redo-2026-12-24.md
S3: R7 to R12, R14, R16). Run by hooks.sh.

The generated case: seeded paths through and around a scratch root (the core's tests/lib/nas_paths.py), in four worlds,
the key and the judged folders each spelled by the real path or by a link above the root. secrets_guard judges a Read,
`cat`, `cd … && cat`, `rg` and a session's start, vendor_hook a write into a .git. Each answer stands against main's
reading (the same hooks on the core as it stood before the walk, nas_main.py) and against the real path: nothing is
looked up at or under the root, no refusal is lost and no right answer turns wrong but where a link that lies under the
root decides it, and no fence is lifted that main keeps for a session whose real folder is outside.

The fixed cases: the shapes the design's reviews found, the door, a session's start, the budget, the allow proof. The
census: a hook that gains a realpath, a normpath, a .resolve() or a may_look beside a look in a function not listed here
fails, since it may miss the walk; any other lookup is the generated case's to catch.

    python3 nas_walk.py <modules dir> <scratch dir> [<part> [<paths a world>]]

With no part it runs each in a process of its own, side by side, and prints `ok` or each failure; `0` paths a world
means every one (thousands, more than half an hour).
"""
import ast
import contextlib
import errno
import importlib.util
import io
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import types
from pathlib import Path
from unittest import mock

MODULES, BASE = os.path.abspath(sys.argv[1]), os.path.realpath(sys.argv[2])
PART = sys.argv[3] if len(sys.argv) > 3 else ""
SOME = int(sys.argv[4]) if len(sys.argv) > 4 else 90
sys.path.insert(0, os.path.join(MODULES, "regatta", "tests", "lib"))
import nas_paths  # noqa: E402

OLD = os.path.join(BASE, "nas-old")   # the hooks beside the core from before the walk
WORLDS = [(k, w) for k in ("real", "lnk") for w in ("real", "lnk")]
PARTS = ["world-%s-%s" % w for w in WORLDS] + ["shapes", "local", "nested", "linked", "search", "closed", "mac", "bracket", "budget", "census"]
FAILS = []


def check(got, want, what):
    if got != want:
        FAILS.append("%s: got %r, want %r" % (what, got, want))


# ------------------------------------------------------------------ a tree, and the hooks over it
def tree(name, key_by="real", wall_by="real"):
    """(T, T/real, the environment the hooks run in) of a fresh tree, set for this process too: the hooks read their
    config as they load, so a part makes its tree, and every file of it, first."""
    t = os.path.join(BASE, name)
    os.makedirs(t)
    nas_paths.build(t)
    r = os.path.join(t, "real")
    cfg, home = nas_paths.config(t, key_by, wall_by), r + "/home"
    env = {"HOME": home, "REGATTA_CONFIG": cfg, "CLAUDE_CONFIG_DIR": home + "/.claude",
           "CLAUDE_REPOS_JSON": cfg + "/wharf/repos.json", "ACCOUNTS_FILE": t + "/none.json",
           "ACCOUNT_ORCA_FILE": t + "/none2.json", "SECRETS_GUARD_DIR": t + "/vault/_secrets",
           "SECRETS_GUARD_SCRATCH_ROOT": t + "/scr"}
    os.environ.update(env)
    os.environ.pop("CLAUDE_PROJECT_DIR", None)   # read as a session's start
    return t, r


def load(modules, name):
    """A hook of `modules`, under a name of its own, so two trees' copies stand side by side."""
    hooks = os.path.join(modules, "lighthouse", "hooks")
    sys.path.insert(0, hooks)
    try:
        spec = importlib.util.spec_from_file_location(name + str(len(sys.modules)), os.path.join(hooks, name + ".py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(hooks)


class Watch(nas_paths.Spy):
    """The spy, and a program started with a word or a folder that reaches the root counted as a lookup under it."""

    def __init__(self, root):
        super().__init__(root)
        self.start = start = subprocess.Popen.__init__

        def init(proc, args, *a, **k):
            words = [str(x) for x in (args if isinstance(args, (list, tuple)) else [args])] + [str(k.get("cwd") or "")]
            self.under += any(w.startswith(os.sep) and self.where(w) for w in words)
            return start(proc, args, *a, **k)
        subprocess.Popen.__init__ = init

    def looked(self):
        return sum(self.take()[:2])


def refused(guard, tool, inp, cwd):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        guard.main(json.dumps({"hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": tool, "tool_input": inp,
                               "session_id": "s-1"}))
    return '"deny"' in buf.getvalue()


def bash(guard, cmd, cwd):
    return refused(guard, "Bash", {"command": cmd}, cwd)


def read(guard, path, cwd):
    return refused(guard, "Read", {"file_path": path}, cwd)


# ------------------------------------------------------------------ the generated case
def wanted(real, true):
    """What the real path `true` of a generated path says each verdict should be."""
    share = real + "/nasroot/share"
    closed = [share + "/closed", real + "/closed-local", share + "/scope"]
    within = nas_paths.within
    shut = any(within(true, d) for d in closed)
    x = os.path.realpath(true + "/x")
    return {"read": shut, "cat": shut, "cdcat": any(within(x, d) for d in closed),
            "rg": shut or any(within(d, true) for d in closed), "home": within(true, closed[2]),
            "git": ".git" in true.split(os.sep)}


def loops(spy, p):
    """No tool opens `p`: the kernel stops at a link loop. A refusal main has for such a path, where its real path is open,
    came of links read past the loop: the plan's limit, a loop that runs through the root."""
    try:
        spy.orig["stat"](p)
    except OSError as e:
        return e.errno == errno.ELOOP
    return False


def world(key_by, wall_by):
    t, r = tree("w-%s-%s" % (key_by, wall_by), key_by, wall_by)
    spy = Watch(r + "/nasroot")
    everything = nas_paths.paths(t)
    # a different slice for each world, so the four cover four times as many
    step = max(1, len(everything) // SOME) if SOME else 1
    some = set(everything[WORLDS.index((key_by, wall_by)) * step // len(WORLDS)::step])
    guards = {"new": load(MODULES, "secrets_guard"), "main": load(OLD, "secrets_guard")}
    hooks = {"new": load(MODULES, "vendor_hook"), "main": load(OLD, "vendor_hook")}
    for m in (OLD, MODULES):   # each adapter finds the core beside it, once a process
        os.environ["REGATTA_HOME"] = os.path.join(m, "regatta")
        for name in ("find_core", "nolookup", "common"):
            sys.modules.pop(name, None)
        hooks["new" if m == MODULES else "main"]._nolookup()
    check((hasattr(guards["new"].NAS, "land"), hasattr(guards["main"].NAS, "walk"), hasattr(hooks["new"]._nolookup(), "land"),
           hasattr(hooks["main"]._nolookup(), "walk")), (True, False, True, False), "the two cores")
    home, secret = r + "/home", os.path.join(t, wall_by, "nasroot/share/scope/secret.md")
    looks, first = {"new": 0, "main": 0}, {}
    for p in everything:
        true, inner = nas_paths.truth(spy, p)
        looped = loops(spy, p)
        want, got = wanted(r, true), {}
        for who, g in guards.items():
            spy.take()
            got[who] = {"git": hooks[who].in_git_dir(p)}
            if p in some:
                got[who].update(read=read(g, p, home), cat=bash(g, "cat " + p, home), rg=bash(g, "rg x " + p, home),
                                cdcat=bash(g, "cd %s && cat x" % p, home), home=not read(g, secret, p))
            n = spy.looked()
            looks[who] += n > 0
            if who == "new" and n:
                first.setdefault("looked up", p)
        for k, new in got["new"].items():
            was = got["main"][k]
            if k == "home":
                if new and not was and not want[k]:
                    first.setdefault("the fence lifted", p)
            elif not inner and (was and not new and not (looped and not want[k]) or was == want[k] != new):
                first.setdefault(k + (": a refusal lost" if was else ": a right answer lost"), p)
    check(first, {}, "generated, the key by %s, the folders by %s" % (key_by, wall_by))
    check((looks["new"], looks["main"] > 100), (0, True), "  0 paths look under the root, where main's reading does")
    # a session's start through a link inside the scope that leads out of it: only a start typed as the walk's own text in
    # the key's own spelling proves where the session is
    for by in ("real", "lnk"):
        start = os.path.join(t, by, "nasroot/share/scope/esc")
        check(not read(guards["new"], secret, start), key_by == by == "real", "start by %s: is the fence lifted" % by)
    # the door's own comparison; the door itself is shut to an unattended caller, which this run may be
    g = guards["new"]
    repos, scopes = g._registry()
    inside = {g.real(g._path_key("projects", None) / k) for k in g._members(scopes.get("node"), repos) if k in repos}
    check([g.resolve(os.path.join(t, by, "nasroot/share/scope"), home) in inside for by in ("real", "lnk")], [True, True],
          "the door takes --repo in either spelling")
    check(spy.looked(), 0, "the start and the door look nothing up under the root")


# ------------------------------------------------------------------ the fixed shapes
def rows(t, r, guard, spy, cases):
    """Each (what, tool, its path or command, cwd, refused?): the answer, and nothing looked up under the root."""
    for what, tool, arg, cwd, want in cases:
        spy.take()
        inp = {"command": arg} if tool == "Bash" else {"file_path": arg, "content": "x"} if tool == "Write" else {"file_path": arg}
        check((refused(guard, tool, inp, cwd), spy.looked()), (want, 0), what)


def shapes():
    t, r = tree("shapes")
    home, share = r + "/home", r + "/nasroot/share"
    login = home + "/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", share + "/scope")
    for d in (home, t + "/vault/_secrets", share + "/mem", share + "/codexhome", login, r + "/d[1]", r + "/d1",
              home + "/pad"):
        os.makedirs(d, exist_ok=True)
    for f in (t + "/vault/_secrets/app.env", share + "/mem/x", share + "/codexhome/oauth_creds.json", r + "/w/f", home + "/pad/f",
              r + "/d[1]/auth.json"):
        open(f, "w").close()
    for name, target in ((home + "/.codex", r + "/d[1]"), (home + "/.codex/hooks.json", r + "/nasroot/../w/h.json"), (share + "/v", t + "/vault/_secrets/app.env"),
                         (r + "/w/.env", "../nasroot/share/v"), (r + "/cl", "closed-local"), (login + "/memory", share + "/mem"),
                         (home + "/.gemini", share + "/codexhome"), (r + "/u/D", "../nasroot/../d[1]"),
                         (r + "/a", "nasroot/../a/x"), (r + "/K", "w/r"), (home + "/pad/Q", "../../nasroot/share/deep/../../../%s/pad" % os.path.basename(home)),
                         (share + "/deep", r + "/w/r"),
                         (r + "/B", "B/../K/.."), (r + "/IN", "nasroot/share"), (r + "/w/in", "../nasroot/share/open")):
        os.symlink(target, name)
    for i in range(21):
        os.symlink("l%d/../l%d" % (i - 1, i - 1) if i else "w", r + "/l%d" % i)
    spy = Watch(r + "/nasroot")
    g = load(MODULES, "secrets_guard")
    link, secret = r + "/u/L", share + "/scope/secret.md"
    rows(t, r, g, spy, [
        ("a link and a `..` before the root's name: Read", "Read", r + "/u/S/../nasroot/share/closed/x", home, True),
        ("  the same by `cd`", "Bash", "cd %s/u/S/../nasroot/share && cat closed/x" % r, home, True),
        ("a closed folder by the root's other spelling", "Read", t + "/lnk/nasroot/share/closed/x", home, True),
        ("  and by a local link into the root", "Read", link + "/closed/x", home, True),
        ("  an open file beside it", "Read", link + "/open/f", home, False),
        ("a write to a CLI's hooks file that links through the root", "Write", home + "/.codex/hooks.json", home, True),
        ("a local .env that links under the root", "Read", r + "/w/.env", home, True),
        ("nested links, then a closed folder", "Bash", "cat %s/l20/f; cat %s/cl/x" % (r, r), home, True),
        ("a loop, then a link into the root", "Read", r + "/loop/../nasroot/../u/L/closed/x", home, True),
        ("a loop folded out, then a link to a closed folder", "Read", r + "/loop/../cl/x", home, True),
        ("a walker beside a loop's name walks the folder it stands in", "Bash", "rg pat --foo loop", r, True),
        ("  a loop through the root and off it is no folder either", "Bash", "rg pat --foo a", r, True),
        # realpath's answer on what is left past this loop is IN, up to Python 3.12: a second lookup would go under the root
        ("a walker's word past a loop whose rest leads to a link into the root", "Bash", "rg pat --foo %s/B/B/IN/open" % r, r, True),
        # main refuses it, by links it reads past the loop; the kernel opens nothing there, and folded first it is `u` (a limit)
        ("a loop, the root and a link after them: what is left, which is open", "Bash", "rg x %s/loop/../nasroot/../u/N/.." % r, home, False),
        ("a wildcard through a local link: `cat`", "Bash", "cat %s/sco*/secret.md" % link, home, True),
        ("  in the key's spelling", "Bash", "cat %s/sco*/secret.md" % share, home, True),
        ("  `rg`", "Bash", "rg x %s/sco*" % link, home, True),
        ("  `cd`, then a relative name", "Bash", "cd %s/sco* && cat secret.md" % link, home, True),
        ("  `ls`", "Bash", "ls %s/sco*" % link, home, True),
        ("  `git -C`", "Bash", "git -C %s/sco* log" % link, home, True),
        ("  `cd`, then git", "Bash", "cd %s/sco* && git log" % link, home, True),
        ("  `find` of a level", "Bash", "find %s/sco* -maxdepth 1" % link, home, True),
        ("  `find` that reaches it", "Bash", "find %s/../shar* -maxdepth 3 -type f" % link, home, True),
        ("  `find` one level short", "Bash", "find %s/../shar* -maxdepth 1" % link, home, False),
        ("  a name alone", "Bash", "ls -d %s/sco*" % link, home, False),
        ("  one that misses every wall", "Bash", "cat %s/ope*/f" % link, home, False),
        ("  with a set that excludes", "Bash", "cat %s/[^a]cope/secret.md" % share, home, True),
        # by `rmdir`: a login's wall refuses the `mv` here, whatever the fence says (nested() has that)
        ("  `rmdir` of the folder, a `/` behind the wildcard", "Bash", "rmdir %s/sco*/" % link, home, True),
        ("  its name alone, the same way", "Bash", "ls -d %s/sco*/" % link, home, False),
        ("a session in the scope on the share: `*` takes no dot name", "Bash", "grep -r x *", share + "/scope", False),
        ("  `echo` to xargs", "Bash", "echo %s/clo*/x | xargs cat" % link, home, True),
        ("  `tar`", "Bash", "tar cf /tmp/q %s/sco*" % link, home, True),
        ("  a range written backwards beside a closed file", "Bash", "cat %s/[z-a]* %s" % (share, secret), home, True),
        ("`git diff` of two files, in a folder that passes through the root", "Bash", "git diff a b", r + "/u/T", False),
        ("a login file by a wildcard past the root, its folder's real name with a `[`", "Bash", "cat %s/u/D/auth*" % r, home, True),
        ("a scope's memory folder on the share, typed", "Read", share + "/mem/x", home, True),
        ("  and by the login's link", "Read", login + "/memory/x", home, True),
        ("a session in the scope: a note a wildcard folder down, beside its login files", "Bash", "grep x .regatta/*/*.md", share + "/scope", False),
        ("  a login file that way", "Bash", "cat .regatta/*/*/*/tok*", share + "/scope", True),
        ("a login file by a wildcard, its folder a link into the root", "Bash", "cat %s/.gemini/oauth*" % home, home, True),
        ("  a file of a folder beside it: nothing lies below a file", "Bash", "cat %s/.gemini/*/README.md" % home, home, False),
        ("a start in the scope, typed, reads it", "Read", secret, share + "/scope", False),
        ("  a start by a link out of it and a `..` does not", "Read", secret, share + "/scope/esc/..", True)])
    fence, sys.modules["secrets_guard"] = sys.modules.get("secrets_guard"), g   # the allow proof reads the guard's own names
    try:
        allow = load(MODULES, "scratch_allow")
    finally:
        sys.modules.pop("secrets_guard") if fence is None else sys.modules.update(secrets_guard=fence)
    pad = {home + "/pad"}
    spy.take()
    check([allow.proof("cp %s %s/g" % (f, home + "/pad"), cwd, cwd, pad)
           for f, cwd in (("f", r + "/w"), ("in/f", r + "/w"), ("f", share + "/open"))]
          + [allow.proof(c.replace("PAD", home + "/pad"), r + "/w", r + "/w", pad) for c in (
              "cp PAD/f PAD/Q/g", "mv PAD/sub/g PAD/", "cd PAD && mv sub/g .")], [True, False, False, False, True, True],
          "an allow proof: a local file, one by a link into the root, one in a worktree on the share, a target through the root, "
          "and off it a move to the top of the scratch folder, by its name and a `/` and by `.`")
    check(spy.looked(), 0, "  nothing looked up under the root")
    saved_output(allow, spy, r, home, share)


def saved_output(allow, spy, r, home, share):
    """The proof over a session's saved tool output, on the real core with a confidential scope registered: a login, a
    file, a project, a linked worktree, a scope's entry or a projects folder that leads to the root grants nothing."""
    route = load(MODULES, "design_route")
    core = route.core()
    tree, tail = r + "/w", "/projects/%s/s-1/tool-results" % re.sub(r"[^A-Za-z0-9]", "-", r + "/w")
    logins = [home + "/.claude", home + "/.gemini", share + "/codexhome", r + "/u/L/codexhome"]
    for login in (logins[0], logins[2]):
        os.makedirs(login + tail)
        open(login + tail + "/x.txt", "w").close()
    os.symlink(share + "/codexhome" + tail + "/x.txt", logins[0] + tail + "/in.txt")
    spy.take()

    def grants(login=logins[0], name="x.txt", project=tree, entry="sealed", record=tree, projects=r + "/none", cmd=None):
        registry = {"scopes": {"sealed": {"confidential": True, "repos": [entry]}}}
        with mock.patch.dict(sys.modules, design_route=route), \
                mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=login, CLAUDE_PROJECT_DIR=project), \
                mock.patch.object(core, "read_registry", lambda: (registry, None)), \
                mock.patch.object(core, "worktree_records", lambda top: [tree, record]), \
                mock.patch.object(core, "PROJECTS", Path(projects)):
            return allow.result_proof(cmd or "cat %s%s/%s" % (login, tail, name), {"session_id": "s-1"}, tree, tree)
    check([grants(login) for login in logins] + [grants(name=n) for n in ("in.txt", "./x.txt", "/x.txt")],
          [True, False, False, False, False, False, False],
          "a saved-output proof: a local login, one by a link into the root, one on the share, one past a link, then a file "
          "that links there and two odd spellings")
    check([grants(project=share + "/open"), grants(project=r + "/u/L/open"), grants(record=share + "/wt"),
           grants(entry=share + "/scope"), grants(projects=share), grants(entry=r + "/closed-local"), grants(entry=tree)],
          [False, False, False, False, False, True, False],
          "  a project folder on the share and by a link, a worktree, a scope's entry and the projects folder there; then a "
          "local entry elsewhere, and the session's own repo")
    check(grants(record=share + "/wt", entry=share + "/scope", cmd="cat README.md"), False, "  a command that names no saved output")
    check(spy.looked(), 0, "  nothing looked up under the root, the login's links and the project folder included")


def local():
    """A confidential scope off the share, and ways to it, to its memory and to a login's folder that pass through the root."""
    t, r = tree("local")
    home, scope = r + "/home", r + "/pj/scope"
    memory = r + "/cl2/projects/" + re.sub(r"[^A-Za-z0-9]", "-", scope)
    for d in (scope, r + "/mem", memory, t + "/pj"):
        os.makedirs(d)
    for f in [scope + "/secret.md", r + "/mem/x"] + [r + "/pj/sc%d.txt" % i for i in range(40)]:   # one lists before the scope
        open(f, "w").close()
    for name, target in ((r + "/nasroot/share/deep", r + "/w/r"), (r + "/u/Z", "../nasroot/share/deep/../../../pj/scope"),
                         (r + "/u/J", "../nasroot/../pj"), (home + "/.claude", "../nasroot/../cl2"), (memory + "/memory", r + "/nasroot/../mem")):
        os.symlink(target, name)
    with open(t + "/cfg/regatta/projects", "w") as f:
        f.write(r + "/pj\n")
    spy = Watch(r + "/nasroot")
    g, secret = load(MODULES, "secrets_guard"), scope + "/secret.md"
    rows(t, r, g, spy, [
        ("a start in a local scope reads it", "Read", secret, scope, False),
        ("  one through the root, by a link on the share that leads elsewhere, does not", "Read", secret, r + "/u/Z", True),
        ("  nor the same typed", "Read", secret, t + "/lnk/nasroot/share/deep/../../../pj/scope", True),
        ("a wildcard with a `/` behind it: `mv`", "Bash", "mv %s/pj/sco*/ /tmp/q" % r, home, True),
        ("  `rmdir`, from the folder above", "Bash", "cd %s/pj && rmdir */" % r, home, True),
        ("  the names alone", "Bash", "ls -d %s/pj/*/" % r, home, False),
        ("  `mv`, by a link through the root", "Bash", "mv %s/u/J/sco*/ /tmp/q" % r, home, True),
        ("  `rmdir`, the same way, a `/.` behind it", "Bash", "rmdir %s/u/J/*/." % r, home, True),
        ("  the names alone, the same way", "Bash", "ls -d %s/u/J/*/" % r, home, False),
        ("  `cd`, plain files beside the scope that match too", "Bash", "cd %s/u/J/sc*/ && cat secret.md" % r, home, True),
        ("a scope's memory folder, its link through the root", "Read", r + "/mem/x", home, True),
        ("  and by the login's link", "Read", memory + "/memory/x", home, True)])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        g.main(json.dumps({"hook_event_name": "PreToolUse", "cwd": home, "tool_name": "Read", "session_id": "s-1",
                           "tool_input": {"file_path": secret}, "regatta_cli": "codex", "regatta_start": [r + "/u/Z"]}))
    check('"deny"' in buf.getvalue(), True, "  a vendor's start through the root lifts nothing either")
    spy.take()
    g._trees(Path(r + "/nasroot/share/../../pj/scope"))
    check(spy.looked(), 0, "a checkout typed through the root: its worktrees are read past it")
    door, own = load(MODULES, "secrets_door"), r + "/regatta/modules/wharf-runs/bin/dispatch"
    os.makedirs(os.path.dirname(own))
    open(own, "w").close()
    os.symlink("../nasroot/share/deep/../../../regatta", r + "/u/E")
    g.module_tool = lambda module, tool: own
    check([door.door_tool(g, w, "dispatch", home, True) for w in (own, r + "/u/E/modules/wharf-runs/bin/dispatch")], [True, False],
          "the door takes the tool itself, not one by a way through the root")
    check(g._wall_hits("/a/*", ["/a/g/alpha", "/a/scope"]), ["/a/scope", "/a/g"], "a wall comes before a folder above one: `cd` follows the first")
    real_match, g.fnmatch = g.fnmatch, types.SimpleNamespace(fnmatchcase=lambda *a: re.compile("[z-a]"))
    try:   # what fnmatch does with the range on a Python before 3.10
        check(g._wall_hits("/a/[z-a]*", ["/a/b"]), ["/a/b"], "a range no Python can read counts as a match")
    finally:
        g.fnmatch = real_match


def nested():
    """A scope of two repos in folders of their own, the first of them not on the share: which one a wildcard gives
    cannot be looked up, so the answer may not hang on the registry's order. One repo alone is ambiguous too: the scope's
    folder of transcripts lies beside it."""
    t, r = tree("nested")
    for login, d in ((".codex", "codex"), (".gemini", "gemini")):   # two logins' folders on the share, neither there to see
        os.makedirs(r + "/home", exist_ok=True)
        os.symlink("%s/nasroot/share/logins/%s" % (r, d), "%s/home/%s" % (r, login))
    flat = (
        ("`cd` by a wildcard that fits either repo itself, then git", "cd %s/app* && git log", True),
        ("  a command by its full path", "cd %s/app* && /usr/bin/make", True),
        ("  the names there", "ls -d %s/app*", False),
        ("`cd` by a wildcard to one login or the other", "cd %s/logins/* && cat auth.json", True),
        ("  a copy of the folder", "cd %s/logins/* && cp -r . /tmp/q", True),
        ("  `git add`", "cd %s/logins/* && git add -A", True),
        ("  what holds no login", "cd %s/logins/* && git status", False))
    apart = (
        ("`cd` by a wildcard to repos in folders of their own, then git", "cd %s/*/*a && git log", True),
        ("  `cd` out of it, and in by name", "cd %s/*/*a && cd .. && cat beta/secret.md", True),
        ("`cd` by a wildcard to a folder above one repo or the other", "cd %s/*r* && cat beta/secret.md", True),
        ("  `pushd`, a `/` behind it", "pushd %s/*r*/ && cat beta/secret.md", True),
        ("  `cd` out of it, and in by name", "cd %s/*r* && cd .. && cat org/beta/secret.md", True),
        ("  `cd` to the folder beside it", "cd %s/*r* && cd ../org && cat beta/secret.md", True),
        ("  a walker of the folder it stands in", "cd %s/*r* && rg x", True),
        ("  the names there, and an open file", "cd %s/*r* && ls && cat README.md", False),
        ("  `cd` to the one folder it can be, then an open file", "cd %s/or* && cat open/f", False),
        ("`mv` of a repo's folder, a `/` behind the wildcard", "mv %s/org/bet*/ /tmp/q", True),
        ("  by a folder in it and a `..`", "mv %s/org/bet*/sub/.. /tmp/q", True),
        ("  the names alone", "ls -d %s/*r*/", False))
    for order, link in [(o, x) for o in (["grp/alpha", "org/beta"], ["org/beta", "grp/alpha"], ["org/beta"], ["app-one", "app-two"])
                        for x in (r + "/u/L", r + "/nasroot/share")]:
        with open(t + "/cfg/wharf/repos.json", "w") as f:
            json.dump({"repos": {k: {} for k in order}, "scopes": {"node": {"file": "n", "repos": order, "confidential": True}}}, f)
        spy = Watch(r + "/nasroot")
        rows(t, r, load(MODULES, "secrets_guard"), spy, [("%s, the registry's %s, by %s" % (what, order, link[len(r):]), "Bash", cmd % link, r + "/home", want)
             for what, cmd, want in (flat if order[0] == "app-one" else apart)])
        spy.off()


def linked():
    """A scope whose checkout is reached by a local link into the root: its worktrees are named by git's records on the
    share, which are not read. A stated loss, but for the sessions of those under the checkout's own folder."""
    t, r = tree("linked")
    git, wt = r + "/nasroot/share/scope/.git", r + "/wt"
    slug = re.sub(r"[^A-Za-z0-9]", "-", r + "/nasroot/share/scope") + "--claude-worktrees-x"
    session = os.path.join(r, "home", ".claude", "projects", slug)
    for d in (git + "/worktrees/wt", wt, session):
        os.makedirs(d)
    for path, text in ((git + "/worktrees/wt/gitdir", wt + "/.git"), (wt + "/.git", "gitdir: " + git + "/worktrees/wt"), (wt + "/secret.md", ""),
                       (session + "/s.jsonl", ""), (t + "/cfg/regatta/projects", r + "/pj")):
        with open(path, "w") as f:
            f.write(text + "\n")
    os.symlink("nasroot/share", r + "/pj")
    spy = Watch(r + "/nasroot")
    rows(t, r, load(MODULES, "secrets_guard"), spy, [
        ("the checkout, by the link", "Read", r + "/pj/scope/secret.md", r + "/home", True),
        ("  a session of a worktree under it", "Read", session + "/s.jsonl", r + "/home", True),
        # stated: whether a scope's own login files are there cannot be looked up, so they count as there
        ("  a session in it, a search of its own checkout", "Bash", "rg x", r + "/nasroot/share/scope", True),
        ("  a worktree elsewhere", "Read", wt + "/secret.md", r + "/home", False)])


def search():
    """The key goes through a link in a folder of its own: a search from there reaches nothing closed, since a search
    follows no link it meets; one from the folder that holds the root does."""
    t, r = tree("search", "only/l")
    os.makedirs(t + "/only")
    os.symlink("../real", t + "/only/l")
    login = os.path.join(r, "home", ".claude")
    os.makedirs(login)
    os.symlink(r + "/nasroot/share/tr", login + "/projects")
    gone = "%s/projects/%s--claude-worktrees-old" % (login, re.sub(r"[^A-Za-z0-9]", "-", t + "/real/nasroot/share/scope"))
    os.makedirs(r + "/nasroot/share/tr/" + os.path.basename(gone))
    open(gone + "/s.jsonl", "w").close()
    spy = Watch(r + "/nasroot")
    rows(t, r, load(MODULES, "secrets_guard"), spy, [
        ("a search of the folder that holds only the link", "Bash", "grep -r x %s/only" % t, r + "/home", False),
        ("  of the folder that holds the closed one", "Bash", "grep -r x " + r, r + "/home", True),
        ("`rg` of an open folder by the key's spelling", "Bash", "rg x %s/only/l/nasroot/share/open" % t, r + "/home", False),
        # a stated loss: main lists the login's folder on the share for the names of a removed worktree's sessions
        ("a removed worktree's session, the login's folder a link to the share", "Read", gone + "/s.jsonl", r + "/home", False),
        # a stated loss: main asks the share whether `2` is a folder there
        ("a walker's word on the share, the key through a link", "Bash", "cd %s/nasroot/share && tree -L 2" % r, r + "/home", False)])


def closed():
    """No scope: a closed folder's wall alone. First a core from before the walk's land(): its answers stay main's."""
    t, r = tree("old")
    for c in ("ls %s/*", "cat %s/sco*/secret.md", "cat %s/*/f"):
        check(bash(load(OLD, "secrets_guard"), c % (r + "/nasroot/share"), r + "/home"), False, "an older core: `%s`" % c)
    t, r = tree("closed")
    os.remove(t + "/cfg/wharf/repos.json")
    spy = Watch(r + "/nasroot")
    rows(t, r, load(MODULES, "secrets_guard"), spy, [
        ("a closed folder: `%s <link>/../shar*`" % c.split()[0], "Bash", c % r, r + "/home", True)
        for c in ("rg x %s/u/L/../shar*", "cp -r %s/u/L/../shar* /tmp/x")])


def mac():
    """A Mac's folded names, a capital in the root's own path."""
    t, r = tree("Mac")
    spy = Watch(r + "/nasroot")
    g = load(MODULES, "secrets_guard")
    g.DARWIN = True
    rows(t, r, g, spy, [
        ("folded names: a wildcard through a link", "Bash", "cat %s/u/L/sco*/secret.md" % r, r + "/home", True),
        ("  an open folder in the key's spelling", "Bash", "cat %s/nasroot/share/open/*" % r, r + "/home", False)])


def bracket():
    """The root lies in a folder whose name holds a `[`: a wildcard typed by a link to it still finds the wall."""
    t, r = tree("br[1]")
    os.symlink("br[1]", os.path.join(BASE, "brl"))
    spy = Watch(r + "/nasroot")
    rows(t, r, load(MODULES, "secrets_guard"), spy, [
        ("a wildcard under a root whose parent holds a `[`", "Bash", "cat %s/brl/real/nasroot/share/sco*/secret.md" % BASE, r + "/home", True),
        ("  one that misses every wall", "Bash", "cat %s/brl/real/nasroot/share/ope*/f" % BASE, r + "/home", False)])


def budget():
    """The whole hook. Past the budget it judges by the typed text alone, as main does: a path matches a folder in the
    folder's own spelling. Inside it, three 4,000-byte paths through the root are refused, on less processor time than the
    budget: a loaded host stretches the clock, not that."""
    hook = os.path.join(MODULES, "lighthouse", "hooks", "secrets_guard.py")
    t, r = tree("budget")

    def start(tool, inp, **env):
        p = subprocess.Popen([sys.executable, hook], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             env=dict(os.environ, **env))
        p.stdin.write(json.dumps({"hook_event_name": "PreToolUse", "cwd": r + "/home", "tool_name": tool, "tool_input": inp}))
        p.stdin.close()
        return p

    def answer(p):
        out, err = p.stdout.read(), p.stderr.read()
        p.wait()
        return '"deny"' in out, "text alone" in err
    runs = []
    for key_by, wall_by in WORLDS:
        cfg = nas_paths.config(t, key_by, wall_by, "cfg-%s-%s" % (key_by, wall_by))
        for by in ("real", "lnk"):
            runs.append(((key_by, wall_by, by), start("Read", {"file_path": os.path.join(t, by, "nasroot/share/closed/x")},
                                                      REGATTA_CONFIG=cfg, SECRETS_GUARD_BUDGET="0.5", SECRETS_GUARD_STALL="20")))
    for (key_by, wall_by, by), p in runs:
        check(answer(p), (by == wall_by, True), "past the budget, the key by %s, the folder by %s, the path by %s" % (key_by, wall_by, by))
    long = r + "/nasroot/s/../../u"
    long += "/v/.." * ((4000 - len(long) - 2) // len("/v/.."))
    def spent():
        u = resource.getrusage(resource.RUSAGE_CHILDREN)
        return u.ru_utime + u.ru_stime
    before = spent()
    check(answer(start("Bash", {"command": "cat %s/f %s/g %s/../closed-local/x" % (long, long, long)}, SECRETS_GUARD_BUDGET="60")),
          (True, False), "three 4,000-byte paths, the last in a closed folder: refused")
    check(spent() - before < 5, True, "  inside the budget")


# ------------------------------------------------------------------ the census
# every function of the hooks with a lookup or a folding of its own, by kind. A new one belongs in real(),
# resolve() or look_form(), which ask the walk; one that must stand apart is added here with its reason in the hook
LISTED = {
    "secrets_guard.py": {
        "realpath": ["_anchor_grep_ok", "_walked", "real"],
        "normpath": ["", "_walked"],
        ".resolve()": [],
        "may_look beside a look": ["_anchor_grep_ok", "_implicit_diff_no_index", "fence_hit"]},
    "scratch_allow.py": {
        "realpath": ["roots"], "normpath": ["judge_path", "transfer_paths"], ".resolve()": [], "may_look beside a look": []},
    "secrets_door.py": {"realpath": [], "normpath": [], ".resolve()": [], "may_look beside a look": []},
    "vendor_hook.py": {
        "realpath": ["in_git_dir"], "normpath": ["in_git_dir"], ".resolve()": [], "may_look beside a look": []}}


def counted(source):
    """{kind: the functions that hold one, "" the module's own level}."""
    out = {k: set() for k in LISTED["vendor_hook.py"]}

    def visit(node, where):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else where
            if isinstance(child, ast.Attribute):
                seen[inner].add(child.attr) if inner in seen else seen.update({inner: {child.attr}})
            if isinstance(child, ast.Name):
                seen.setdefault(inner, set()).add(child.id)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) and child.func.attr == "resolve" and not child.args:
                out[".resolve()"].add(inner)
            visit(child, inner)
    seen = {}
    visit(ast.parse(source), "")
    for where, names in seen.items():
        for kind in ("realpath", "normpath"):
            if kind in names:
                out[kind].add(where)
        if "may_look" in names and names & {"islink", "isdir", "exists", "is_dir"}:
            out["may_look beside a look"].add(where)
    return {k: sorted(v) for k, v in out.items()}


def census():
    for name, want in LISTED.items():
        with open(os.path.join(MODULES, "lighthouse", "hooks", name), encoding="utf-8") as f:
            source = f.read()
        check(counted(source), want, "census of %s: a lookup in a function not listed, or one gone" % name)
    extra = "\ndef new(p):\n    return os.path.realpath(p), Path(p).resolve(), os.path.normpath(p), may_look(p) and os.path.isdir(p)\n"
    check([k for k, v in counted(extra).items() if v == ["new"]], list(LISTED["vendor_hook.py"]), "control: the census sees each kind")


# ------------------------------------------------------------------
def main():
    if PART:
        if PART.startswith("world-"):
            world(*PART.split("-")[1:])
        else:
            {"shapes": shapes, "local": local, "nested": nested, "linked": linked, "search": search, "closed": closed, "mac": mac, "bracket": bracket, "budget": budget,
             "census": census}[PART]()
        print("\n".join(FAILS) or "ok")
        return
    for m in ("hooks", "lib"):
        shutil.copytree(os.path.join(MODULES, "lighthouse", m), os.path.join(OLD, "lighthouse", m),
                        ignore=shutil.ignore_patterns("__pycache__"))
    os.makedirs(os.path.join(OLD, "regatta", "hooks"))
    shutil.copy(os.path.join(MODULES, "regatta", "tests", "lib", "nas_main.py"), os.path.join(OLD, "regatta", "hooks", "nolookup.py"))
    shutil.copy(os.path.join(MODULES, "regatta", "hooks", "common.py"), os.path.join(OLD, "regatta", "hooks"))
    bad = []
    runs = [(p, subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), MODULES, BASE, p, str(SOME)], text=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)) for p in PARTS]
    for p, run in runs:
        said = run.communicate()[0].strip()
        if run.returncode or said != "ok":
            bad.append("%s: %s" % (p, said[-3000:] or "exit %d" % run.returncode))
    print("\n".join(bad) or "ok")


if __name__ == "__main__":
    main()
