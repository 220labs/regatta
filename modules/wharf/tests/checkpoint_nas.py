"""checkpoint near the NAS root, judged by the core's walk (docs/vendor-nas-write-guard-redo-2026-12-24.md S4: R7, R9-R11).

    python3 checkpoint_nas.py generated real|lnk     the key's spelling (half a minute each)
    python3 checkpoint_nas.py fixed|census           each prints `ok`, else each failure

generated: over the core's tests/lib/nas_paths.py's seeded paths, the key and the record folder each spelled by the link
above the root and by the real path, in_records, cd_dirs, in_git_dir and, on a sample, the whole hook on an unattended
Write: no lookup at or under the root, no refusal main gave lost and no verdict it had right turned wrong, but where a
link lying under the root decides (main followed it). Main's reading is its own lines, kept below, so the comparison
stands once the core's `under` and `fold` are the walk.
fixed: the shapes the design's reviews found, the limits, and this hook on a core from before the walk.
census: which functions of checkpoint.py resolve or fold a path; a new one is read against the root, then listed.
"""
import ast
import atexit
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(HERE, "..", "hooks")
CORE = os.path.join(HERE, "..", "..", "regatta")
FAILS = []


def check(got, want, what):
    if got != want:
        FAILS.append("%s: got %r, want %r" % (what, got, want))


def done():
    print("\n".join(FAILS) or "ok")
    sys.exit(1 if FAILS else 0)


# ------------------------------------------------------------------ the census (R11)
# The functions that call os.path.realpath, .resolve() or os.path.normpath, the hook's own file aside. Before adding one,
# say where its path comes from: one a tool call names goes through nas_form, on_nas or real_text first.
CALLS = {"nas_look", "real_text", "resolve_dir", "at", "CarryContext._hit_from", "ci_suite_run", "live_refusal", "walk",
         "_raw_step_dir", "nearest_dir", "in_place", "in_git_dir", "handle_file_write", "adoption_target", "whitelisted"}
TEXT = {"deletion_in"}   # folds words, looks nothing up
# git's own answers, the session's checkout, a check line's words, and the refusal on no core at all (no key to read)
OWN = {"_start_key", "CarryContext.is_linked_worktree", "CarryContext._held_elsewhere", "CarryContext.toplevel",
       "CarryContext.worktrees", "Target.common", "detached_primary", "check_line_suites", "judge_bash", "_top_arg_for",
       "remember_claim", "_branch_repo_key", "checkout_of", "main_checkout", "main", "in_git_tree"}


def census(source):
    """The functions of `source` that resolve or fold a path, each by its dotted name."""
    found = set()

    def visit(node, name):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                visit(n, (name + "." if name else "") + n.name)
                continue
            resolves = isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "resolve" and not n.args
            if (resolves and "__file__" not in ast.dump(n)) or getattr(n, "attr", "") in ("realpath", "normpath"):
                found.add(name)
            visit(n, name)
    visit(ast.parse(source), "")
    return found


if sys.argv[1:] == ["census"]:
    with open(os.path.join(HOOKS, "checkpoint.py"), encoding="utf-8") as f:
        SOURCE = f.read()
    check(sorted(census(SOURCE) ^ (CALLS | TEXT | OWN)), [], "functions that resolve or fold a path, listed here or found, not both")
    check(census("def a(p):\n    return Path(p).resolve()\ndef b(p):\n    f = os.path.realpath\ndef c(p):\n    return x.resolve(p)\n"),
          {"a", "b"}, "control: a call and a function handed on are seen, another object's resolve(token) is not")
    done()

# ------------------------------------------------------------------ the scratch tree, its config dir, the hook
signal.alarm(600)
sys.path[:0] = [HOOKS, os.path.join(CORE, "tests", "lib"), os.path.join(CORE, "tests")]
import nas_main  # noqa: E402
import nas_paths  # noqa: E402
import own_config  # noqa: E402

T = tempfile.mkdtemp(prefix="checkpoint-nas-")   # as made: a Mac's temp folder is itself reached by a link
atexit.register(shutil.rmtree, T, True)
ROOT = nas_paths.build(T)
REAL = os.path.realpath(os.path.join(T, "real"))
R, HOME, CFG = REAL + "/nasroot", REAL + "/home", os.path.join(T, "cfg")
for d in ("lighthouse", "regatta"):
    os.makedirs(os.path.join(CFG, d))
with open(os.path.join(CFG, "regatta", "owner"), "w") as f:
    f.write("Ada\n")
for name in [n for n in os.environ if n.startswith(("DISPATCH_", "CLAUDE", "REGATTA_"))]:
    del os.environ[name]
os.environ.update({"HOME": HOME, "REGATTA_CONFIG": CFG, "CLAUDE_CONFIG_DIR": HOME + "/.claude", "CLAUDE_HOOK_NO_BRANCH_LOG": "1",
                   "USAGE_DATA": os.path.join(T, "udata"), "CLAUDE_HOOK_NO_GITHUB": "1", "CLAUDE_HOOK_NO_MIDTURN_PUSH": "1", "GIT_CONFIG_GLOBAL": os.devnull})
own_config.own(T, "test_checkpoint.sh")
import checkpoint as c  # noqa: E402
nas = c.nolookup
STARTED = [0]   # programs started with a word or a folder that meets the root


def world(key_by, plans_by, t=T, share="nasroot/share"):
    """Name the root and the record folder, each by one spelling of the root's parent; the core reads the key afresh."""
    with open(os.path.join(CFG, "lighthouse", "nas"), "w") as out:
        out.write(os.path.join(t, key_by, "nasroot") + "\n")
    os.environ["PLANS_DIR"] = os.path.join(t, plans_by, share, "plans")
    nas._ROOTS = nas._SPELLED = nas_main._ROOTS = None


def hook(tool, inp, cwd, unattended=False):
    """The whole hook in this process: "deny" or "allow"."""
    os.environ.pop("CLAUDE_UNATTENDED", None)
    if unattended:
        os.environ["CLAUDE_UNATTENDED"] = "dispatch"
    buf, stdin, here = io.StringIO(), sys.stdin, os.getcwd()
    sys.stdin = io.StringIO(json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "cwd": cwd,
                                        "session_id": "sess-nas"}))
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(buf):
            c.main()
    finally:
        sys.stdin = stdin
        os.chdir(here)
    return "deny" if '"deny"' in buf.getvalue() else "allow"


def write(path, cwd=HOME, unattended=True):
    return hook("Write", {"file_path": path, "content": "x"}, cwd, unattended)


def spied(root):
    """The lookup spy, and beside it a count of the programs started there."""
    spy, popen = nas_paths.Spy(root), subprocess.Popen.__init__

    def init(self, args, *a, **k):
        words = [str(x) for x in (args if isinstance(args, (list, tuple)) else [args])] + [str(k.get("cwd") or "")]
        STARTED[0] += any(w.startswith(os.sep) and spy.where(w) > 0 for w in words)
        return popen(self, args, *a, **k)
    subprocess.Popen.__init__ = init
    return spy


def looks(spy):
    n, STARTED[0] = sum(spy.take()[:2]) + STARTED[0], 0
    return n


# ------------------------------------------------------------------ main's reading: its lines, as they stood before S4
main_under, main_fold = nas_main.under, nas_main.fold   # the core's, frozen


def main_form(path):
    return main_fold(path, os.path.realpath) if main_under(path) else path


def main_records(path):
    look = main_form(path)
    p = os.path.normpath(path) if look is None else os.path.realpath(look)
    return any(nas_paths.within(p, os.path.realpath(r)) for r in c.record_roots())


def main_git(path):
    return ".git" in os.path.normpath(path).split(os.sep) or (
        not main_under(os.path.normpath(path)) and ".git" in os.path.realpath(os.path.normpath(path)).split(os.sep))


def main_cd(path, then):
    """The folder `cd <path> && cd <then>` from the home ended in for main, or None."""
    here = HOME
    for arg in (path, then):
        there = os.path.join(here, arg)
        look = main_form(there)
        d = None if look is None else os.path.realpath(look)
        d = d if d and os.path.isdir(d) else None
        here = d or (os.path.normpath(there) if look is None else here)
    return d


# ------------------------------------------------------------------ the generated case (G2, G3)
def generated(key_by):
    spy = spied(ROOT)
    rows = [(p,) + nas_paths.truth(spy, p) for p in nas_paths.paths(T)]
    check(len(rows) > 5000, True, "the seeded paths")
    plans = R + "/share/plans"
    want = {}
    for p, true, _ in rows:
        lands = os.path.realpath(os.path.join(true, "../../repo"))
        want[p] = (nas_paths.within(true, plans), ".git" in true.split(os.sep),
                   lands if os.path.isdir(true) and os.path.isdir(lands) and not nas_paths.within(lands, R) else None)
    main_looked = 0
    for plans_by in ("real", "lnk"):
        world(key_by, plans_by)
        c.in_records(HOME)   # the root is resolved once, before the count
        count, first = dict.fromkeys(("lookups", "lost", "wrong", "whole lookups", "whole lost"), 0), {}

        def note(k, p, bad):
            count[k] += bool(bad)
            if bad:
                first.setdefault(k, p[len(T):])
        for i, (p, _, inner) in enumerate(rows):
            true = want[p]
            looks(spy)
            dirs = [str(d) for d in c.cd_dirs("cd %s && cd ../../repo" % p, HOME)]
            ours = c.in_records(p), c.in_git_dir(p), dirs
            note("lookups", p, looks(spy))
            theirs = main_records(p), main_git(p), main_cd(p, "../../repo")
            main_looked += looks(spy) > 0
            for o, m, w in zip(ours[:2], theirs[:2], true[:2]):
                note("lost", p, m and not o and not inner)
                note("wrong", p, m == w != o and not inner)
            note("lost", p, theirs[2] and theirs[2] == true[2] and theirs[2] not in dirs and not inner)
            if i % 60 == 0:
                looks(spy)
                got = write(p)
                note("whole lookups", p, looks(spy))
                note("whole lost", p, (theirs[0] or theirs[1]) and got != "deny" and not inner)
        check(count, dict.fromkeys(count, 0), "the key by %s, the record folder by %s (first: %r)" % (key_by, plans_by, first))
    check(main_looked > 1000, True, "control: main's reading looks under the root")


# ------------------------------------------------------------------ the fixed cases
def checkout(d, more=""):
    os.makedirs(d + "/.claude", exist_ok=True)
    with open(d + "/.claude/workflow.json", "w") as out:
        out.write('{"check": "true", "checkpoint": true, "main": "main"%s}\n' % more)
    open(d + "/f", "w").close()
    for a in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-C", d, "-c", "user.name=a", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null",
                        "-c", "maintenance.auto=false", "-c", "gc.auto=0", *a], check=True, capture_output=True)


def fixed():
    repo, other = REAL + "/repo", REAL + "/w/co2"
    checkout(repo, ', "unattended_deny_regex": "deploy"')
    checkout(other)
    checkout(R + "/share/co")
    os.makedirs(REAL + "/w/nw/.claude")
    open(REAL + "/w/nw/.claude/no-workflow", "w").close()
    for name, target in (("repo/loop", "loop"), ("repo/data.txt", "../nasroot/share/open/f"), ("repo/L", "../nasroot/share"),
                         ("repo/round", "../nasroot/../repo/round/x"), ("a", "nasroot/../a/x")):
        os.symlink(target, os.path.join(REAL, name))
    spy = spied(ROOT)

    def ask(got, want, what):
        """`got()` is `want`, with nothing looked up at or under the root."""
        looks(spy)
        check((got(), looks(spy)), (want, 0), what)

    def bash(command, cwd=HOME, unattended=False):
        return lambda: hook("Bash", {"command": command}, cwd, unattended)

    # key, PLANS_DIR and path, each by both spellings
    for key_by in ("real", "lnk"):
        for plans_by in ("real", "lnk"):
            world(key_by, plans_by)
            c.in_records(HOME)
            for by in ("real", "lnk"):
                ask(lambda: write(os.path.join(T, by, "nasroot/share/plans/x")), "deny",
                    "a record under the root: the key by %s, PLANS_DIR by %s, the path by %s" % (key_by, plans_by, by))
            ask(lambda: write(HOME + "/x"), "allow", "an unattended Write off the root, PLANS_DIR by %s under it" % plans_by)

    world("lnk", "real")
    ask(lambda: [str(d) for d in c.cd_dirs("cd %s/lnk/u/S/../nasroot/share && cd ../../repo" % T, HOME)], [repo],
        "a cd under the root past a link's `..`, then one out of it: the folder the second lands in")
    world("real", "real")
    ask(lambda: [str(d) for d in c.cd_dirs("cd %s/u/L && cd ../../repo" % REAL, HOME)], [repo], "  and through a local link")
    ask(lambda: write("L/q", repo), "allow", "a relative path through a link into the root")
    ask(lambda: write("L/plans/x", repo), "deny", "  and into the record folder")
    ask(lambda: write(REAL + "/u/G/config"), "deny", "a local link to a .git on the share")
    ask(lambda: write("../u/G/config", repo), "deny", "  and a relative one")

    # a `cd` folds a `..` after a link by its text, git -C follows the link
    os.makedirs(repo + "/d/e")
    os.symlink("../nasroot/share/open", repo + "/L2")
    for cd in ("L/../d", repo + "/L/../d", "L/.."):
        ask(bash("cd %s && git commit -qm x" % cd, repo), "deny", "a cd that comes back out beside the link, on main: " + cd)
    for step in ("cd L && git commit -qm x", "cd L/none && git commit -qm x", "git -C L/../d commit -qm x"):
        ask(bash(step, repo), "allow", "  and one that ends under the root: " + step)

    # a copy after a `cd` into the share: the folder may be missing, and the next word may lead back into the checkout
    two = os.path.join(repo, ".claude", "worktrees", "two")   # where the hook knows a worktree by its text
    subprocess.run(["git", "-C", repo, "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "-b", "claude/h/two", two],
                   check=True, capture_output=True)
    rel = os.path.relpath(two, repo)
    share, take, show = R + "/share", "cp %s/f new" % two, "git -C %s show HEAD:f > " % two
    for step in ("cd L/../d && " + take, "cd L && cd %s && %s" % (repo, take),
                 "cd L && cd - && " + take, "cd %s && ls && cd - && %s" % (share, take),
                 "cd %s && cd -P %s && %s" % (share, repo, take), "cd %s && cd -- %s && %s" % (share, repo, take),
                 "cd L && cd .. && " + take, "pushd L && cd .. && " + take, "cd L/open && cd ../.. && " + take,
                 "cd L && cd ../d && cp %s/f ../new" % two, "cd L && cd .. && %snew" % show,
                 "cd %s/gone; %s" % (R, take), "cd %s/gone\n%s" % (R, take), "cd %s/gone || %s" % (R, take), "cd L/gone; " + take,
                 "cd %s && cp %s/f %s/new" % (share, two, repo), "cd %s && %s%s/new" % (share, show, repo),
                 # a relative word is read from each folder the shell may stand in: the `cd` failed, or a later one led back
                 "cd %s/gone; git -C %s show HEAD:f > new" % (R, rel), "cd %s && git -C %s show HEAD:f > new" % (share, rel),
                 "cd L/gone; git -C %s show HEAD:f > new" % rel, "cd %s/gone; cd d && cp ../%s/f new" % (R, rel),
                 "cd L/gone; cd d && git -C ../%s show HEAD:f > new" % rel, "pushd %s/gone; cd d; cp ../%s/f new" % (R, rel),
                 "cd L && cd ../../repo/d && cp ../%s/f new" % rel, "cd L && cd ../d && cp ../%s/f ../new" % rel,
                 "cd %s/gone; cd ../nasroot/gone; git -C %s show HEAD:f > new" % (R, rel), "cd L/gone; cd L/gone; git -C %s show HEAD:f > new" % rel,
                 "cd %s/gone; cd ../nasroot/gone; cd d; cp ../%s/f ../new" % (R, rel), "cd d; cd %s/gone; cp ../%s/f ../new" % (R, rel),
                 "cd L && cd open && cd ../../d && cp ../%s/f ../new" % rel, "git -C L2 -C ../../../repo/%s show HEAD:f > new" % rel,
                 "cd d; cd %s/gone; cd d/e; cp ../../%s/f new" % (R, rel), "cd d; cd %s/gone; cd e; cp ../../%s/f ../../new" % (R, rel),
                 "cd L/.. || cd d; git -C %s show HEAD:f > new" % rel, "cd L && cd d; git -C %s show HEAD:f > new" % rel,
                 "cd d; cd %s/gone; cd %s/gone2; cp ../%s/f ../new" % (R, R, rel), "cd L/../d && cp ../%s/f ../new" % rel,
                 "cd d; cd %s/gone; cp %s/f ../loop/x %s" % (R, two, repo)):   # up to 3.12 the loop raises in resolve()
        ask(bash(step, repo), "deny", "a copy that lands in the checkout on main: " + step)
    for cd in ("L", share):
        ask(bash("cd %s && %s" % (cd, take), repo), "deny", "limit: a copy into the share from main, by " + cd)
    ask(bash("cd L && cd %s/w/nw && %s" % (REAL, take), repo), "allow", "  an absolute cd after it is read afresh")
    ask(bash("cd %s/gone; cd %s && cp ../two/f %s/new" % (R, rel, repo), repo), "allow", "  a worktree's own file is no carry")
    ask(bash("cd %s; cd %s/gone; git -C ../two show HEAD:f > new" % (rel, R), repo), "allow", "    nor by git -C")
    ask(bash("cd L/open && git -C . show HEAD:f > new", repo), "allow", "  nor is the folder it stands in")
    os.symlink(share, two + "/L")
    ask(bash("cd %s/L/.. && git commit -qm x" % two, repo), "allow", "a cd that comes back out in a free worktree is judged there")
    ask(bash("cd %s/L/.. && git commit -qm x" % repo, two), "deny", "  and one that comes back out in the checkout on main")
    inner = os.path.join(two, ".claude", "worktrees", "inner")
    subprocess.run(["git", "-C", two, "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "-b", "claude/h/inner", inner],
                   check=True, capture_output=True)
    for step in ("cp ../../../f new", "git -C %s show HEAD:f > new" % two):
        ask(lambda: [k[2] for v in c.carry_sources(step, inner).values() for k in v], ["claude/h/two"],
            "a copy from the worktree this one lies in is a carry, no NAS in it: " + step)

    # a refusal's own words: the dotenv file is known by its name
    os.symlink("gone", repo + "/.env")
    ask(lambda: c.env_link_line(repo), "", "a dotenv file that is a broken link: no advice to link it again")
    os.remove(repo + "/.env")
    os.symlink("../nasroot/share/../../repo/f", repo + "/.env")
    ask(lambda: ".env" in c.env_link_line(repo), True, "  one through the share and out: looked up where it comes out")
    os.remove(repo + "/.env")
    os.symlink("L/env", repo + "/.env")
    ask(lambda: ".env" in c.env_link_line(repo), True, "a dotenv file that links into the share")
    ask(lambda: write(repo + "/f", repo, False), "deny", "  and a refusal there")

    # past a link loop
    ask(lambda: write(REAL + "/loop/../nasroot/../u/L/plans/x"), "deny", "a loop folded out, then a link into the record folder")
    ask(lambda: write(repo + "/loop/../f", other), "deny", "a loop folded out inside a checkout on main")
    ask(lambda: write(repo + "/loop/../f", repo, False), "deny", "  from that checkout too")
    ask(bash("cd %s/loop/../repo && git commit -qm x" % REAL, repo), "deny", "  and a cd past one")
    ask(bash("cd %s/a/../repo && git commit -qm x" % REAL, repo), "deny",
        "a cd past a loop that runs through the root: no folder of the NAS, the session's checkout decides")
    ask(lambda: write(REAL + "/a/../repo/f", other), "deny", "  a Write past it, into the checkout a tool that folds `..` opens")
    ask(lambda: write(repo + "/round/f", other), "deny", "  and one at such a loop inside a checkout")
    ask(lambda: write(repo + "/round/f", repo, False), "deny", "  from that checkout too")
    for name, target in (("Y1", "Y1/../Y2/.."), ("Y2", "Y1/Y2/Y2/Y3/Y3"), ("Y3", "Y1/.."), ("Y4", "nasroot/share")):
        os.symlink(target, os.path.join(REAL, name))   # up to Python 3.12 realpath leaves Y4 of the path below, a link into the root
    for step in ("cd %s && git commit -qm x", "git -C %s commit -qm x"):
        ask(bash(step % (REAL + "/Y1/Y1/Y4/Y1/.."), repo), "deny", "  a second lookup, on realpath's answer, would meet the root: " + step)
    ask(lambda: str(c.nearest_dir(REAL + "/a/x/f")), REAL, "  the nearest folder that can be looked up")
    for typed in ("round/../deploy.js", "round/deploy.js", "loop/../deploy.js"):   # node folds the `..` itself
        ask(bash("node %s/%s" % (repo, typed), HOME, True), "deny", "  an unattended run's word past it, " + typed)
    ask(lambda: [str(d) for d in c.cd_dirs("cd %s/a/x && cd ../repo" % REAL, HOME)], [repo], "  a cd that fails there moves nothing")

    # a file whose own name links into the root, a passage through it
    for end in ("", "/", "/.", "//"):
        ask(lambda: write(repo + "/data.txt" + end, other), "deny",
            "a checkout's file that links into the root, from another checkout, ending %r" % end)
    ask(lambda: write(REAL + "/u/N/../u/G/f"), "deny", "  a `..` after a link, then a .git on the share")
    ask(lambda: write(repo + "/data.txt", repo), "allow", "  and from its own, as any link out of it")
    ask(lambda: write(repo + "/data.txt/../f", other), "deny", "  and a `..` after it")
    ask(lambda: write(REAL + "/u/T/nw/.claude/workflow.json"), "deny", "through the root and out: a no-workflow repo's opt-in file")
    ask(lambda: write(REAL + "/w/co2/f", repo), "deny", "control: another checkout's main")

    # what else reads a path a command names, through a link into the root
    ask(bash("node %s/L/x.js" % repo, HOME, True), "allow", "an unattended run's word on the share")
    for step in ("cd L/open; ls |& nice -n 5 node f x/y", "cd %s; ls |& timeout -k 1 5 bash -c 'node open/f'" % share):
        ask(bash(step, repo, True), "allow", "  and one the second reading offers there: " + step)
    ask(bash("cd L/open; ls |& nice -n 5 node deploy.py", repo, True), "deny", "  judged by the session's repo all the same")
    ask(lambda: c.ci_suite_run(["bash", "L/tests/check.sh"], repo, lambda d: repo, {}, repo), None, "a suite on the share")
    ask(lambda: c._raw_step_dir(repo, "L"), None, "the step recorder's folder")
    os.symlink("../nasroot/share/../../w/nw", repo + "/out")
    ask(lambda: str(c._raw_step_dir(repo, "out")), repo + "/out", "  through the share and out: as typed, for the `..` after it")
    kept, c.record_branch_session = c.record_branch_session, lambda state, top, branch, *a, **k: seen.append((str(top), branch))
    del os.environ["CLAUDE_HOOK_NO_BRANCH_LOG"]
    for step in ("cd out && cd ../%s && git commit -qm x", "cd out; cd ..; cd %s; git commit -qm x", "cd out && git -C ../%s commit -qm x"):
        seen = []
        ask(lambda: c.record_bash_branch_sessions(step % rel, repo, "sess-nas") or seen, [(two, "claude/h/two")],
            "  and the commit after it is recorded: " + step)
    os.environ["CLAUDE_HOOK_NO_BRANCH_LOG"], c.record_branch_session = "1", kept
    ask(lambda: c.in_place({"in_place": ["L"]}, repo, repo + "/L/x"), False, "an in-place record")
    ask(lambda: [c.in_place({"in_place": ["f"]}, repo, p) for p in (repo + "/f", R + "/share/../../repo/f", repo + "/L/../../repo/f")],
        [True, False, False], "  nor is a path through the share proof of one: a link there is not followed")
    ask(lambda: c.CarryContext(c.Path(repo)).worktree_hit(repo + "/L/x"), None, "a carry's source")
    os.makedirs(HOME + "/Library")
    os.symlink(REAL + "/u/L/caches", HOME + "/Library/Caches")
    for by in (HOME + "/Library/Caches", T + "/lnk/nasroot/share/caches"):
        ask(lambda: write(by + "/run-seed/force/s", unattended=False), "deny", "the force mark's folder on the share, by " + by[len(T):])

    # the limits
    os.symlink("../nasroot", repo + "/N")
    ask(bash("cd %s/N/../d && git commit -qm x" % repo, two), "allow", "limit: a cd by a link to the root itself, then a `..`: judged where the link leads")
    ask(lambda: c.in_place({"in_place": ["f"]}, repo, repo + "/loop/../f"), False, "limit: an in-place record past a link loop is not proven")
    ask(lambda: write(repo + "/loop/../../f", other), "allow", "limit: a loop, then a text that leaves the checkout")
    ask(lambda: write(repo + "/loop/../L/x", repo), "allow", "limit: a loop folded out before a link into the share: no kernel opens it")
    ask(lambda: write(REAL + "/u/L/co/f", repo), "allow", "limit: a checkout on the share, by a link: as one typed is")
    ask(lambda: write(R + "/share/co/f", repo), "allow", "  the one typed")
    ask(bash("cd %s/u/L/co && git commit -qm x" % REAL, repo), "allow", "  and a git write there")
    ask(bash("cd %s/L/.. && python3 deploy.py" % repo, HOME, True), "deny", "limit: the consent judge folds a cd by its text")

    # a core from before the walk: main's lines
    walked, plan = c.nolookup, R + "/share/plans/x"
    for key_by in ("real", "lnk"):
        for plans_by in ("real", "lnk"):
            world(key_by, plans_by)
            nas.roots()
            c.nolookup = types.SimpleNamespace(under=main_under, fold=main_fold, walk=None)   # S2's core had a walk and no land
            paths = [plan, T + "/lnk/nasroot/share/plans/x", REAL + "/u/L/plans/x", HOME + "/x"]
            check([c.in_records(p) for p in paths], [main_records(p) for p in paths],
                  "a core with no walk, the key by %s, PLANS_DIR by %s: main's answers" % (key_by, plans_by))
            check((c.nas_form(ROOT + "/x/../../w"), c.on_nas(ROOT + "/x"), c.in_git_dir(T + "/" + key_by + "/nasroot/x")),
                  (main_form(ROOT + "/x/../../w"), main_form(ROOT + "/x") is None, False), "  nas_form, on_nas, in_git_dir")
            for step, want in (("cd %s/gone; git -C ../../repo/%s show HEAD:f > new" % (share, rel), "allow"),
                               ("cd %s/gone; cp %s/f new" % (share, rel), "deny")):
                check(bash(step, repo)(), want, "  a copy after a cd into the share, main's answer: " + step)
            c.nolookup = walked
    c.nolookup = None
    check((c.in_records(plan), c.on_nas(plan), c.nas_form(plan)), (True, False, plan), "a core with no nolookup: every path looked up")
    c.nolookup = walked

    # a key that names the home by a link: no root in force, so every spelling of a record there is one
    with open(os.path.join(CFG, "lighthouse", "nas"), "w") as out:
        out.write(T + "/lnk/home\n")
    nas._ROOTS = nas._SPELLED = nas_main._ROOTS = None
    for by in ("lnk", "lnk2", "real"):
        check(write(os.path.join(T, by, "home", "Library/Logs/claude-weekly/plans/x")), "deny", "a key that names the home, a record by " + by)

    # a root that is itself a link: its name is never read, so the target's is another folder
    os.rename(R, REAL + "/mnt")
    os.symlink("mnt", R)
    world("real", "real")
    check(write(REAL + "/mnt/share/plans/x"), "allow", "limit: a record folder by the target of a root that is a link")
    check(write(plan), "deny", "  by the key's name")


{"generated": generated, "fixed": fixed}[sys.argv[1]](*sys.argv[2:])
done()
