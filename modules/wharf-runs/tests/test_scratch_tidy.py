#!/usr/bin/env python3
"""scratch-tidy's cases. Run by test_scratch_tidy.sh. Every case runs the real tool as a process against a scratch temp
root (SCRATCH_TIDY_TMP), HOME and config dir, so none reads anything of the machine's, and each run is held to have left
the temp root as it was. Every name is synthetic."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
TOOL = MOD / "libexec" / "scratch-tidy"
UID = os.getuid()
DROP = ("CLAUDE", "REGATTA", "AUTOFINISH", "HEADROOM", "DISPATCH", "ACCOUNT", "SCRATCH_TIDY", "GIT_")
# The tool with a case's own hook run on its module first
RUN = """
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("scratch_tidy", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("scratch_tidy", ld))
ld.exec_module(m)
exec(os.environ["T_HOOK"], {"m": m, "os": os})
sys.exit(m.main(sys.argv[2:]))
"""


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith(DROP)}


def sid(n):
    return "%08x-0000-4000-8000-%012x" % (n, n)


def number(s):
    return "%012d" % (int(hashlib.sha256(s.encode()).hexdigest()[:16], 16) % 10 ** 12)


def slug_of(path):
    return "".join(c if c.isalnum() else "-" for c in str(path))


def shut(test):
    """A hook under which a run fails that lists, opens or (HOW is "stat") asks the size of a path P for which TEST, an
    expression, holds. An audit hook sees every open, `open()` and pathlib's too."""
    return ("import re, sys\ndef held(p, how):\n    p = str(p)\n    assert not (%s), (how, p)\n"
            "sys.addaudithook(lambda e, a: held(a[0], 'list') if e in ('open', 'os.listdir', 'os.scandir') else None)\n"
            "for name in ('stat', 'lstat'):\n    def shut(p, *a, real=getattr(os, name), **k):\n        held(p, 'stat')\n"
            "        return real(p, *a, **k)\n    setattr(m.os, name, shut)" % test)


class Case(unittest.TestCase):
    def setUp(self):
        # a slug holds the whole path, some twice over, and a file's name ends at 255 bytes
        root = "/tmp" if len(os.path.realpath(tempfile.gettempdir())) > 60 and os.path.isdir("/tmp") else None
        self.t = Path(os.path.realpath(tempfile.mkdtemp(prefix="scratch-tidy-case.", dir=root)))
        self.addCleanup(self.clear)
        self.tmp, self.usr = self.t / "tmp", self.t / "usr"
        self.cfg, self.projects = self.t / "cfg", self.t / "projects"
        for d in (self.tmp / ("claude-%d" % UID) / "s", self.usr / ".claude" / "projects",
                  self.cfg / "wharf-runs", self.cfg / "regatta", self.cfg / "wharf", self.projects):
            d.mkdir(parents=True)
        (self.cfg / "home").write_text(str(MOD.parent.parent) + "\n")
        (self.cfg / "regatta" / "projects").write_text(str(self.projects) + "\n")
        (self.cfg / "wharf-runs" / "host").write_text("node-a\n")
        self.registry({})

    def empty(self, *folders):
        """The projects folder, and FOLDERS, as before the case's first row."""
        subprocess.run(["rm", "-rf", str(self.projects)] + [str(f) for f in folders], check=True)
        self.projects.mkdir()

    def clear(self):
        subprocess.run(["chmod", "-R", "u+rwX", str(self.t)], capture_output=True)
        subprocess.run(["rm", "-rf", str(self.t)], capture_output=True)

    # ---- fixtures
    def registry(self, scopes, repos=(), **rows):
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps(
            {"repos": dict({r: {} for r in ("shop",) + tuple(repos)}, **rows), "scopes": scopes}))

    def slug(self, *parts):
        return slug_of(self.projects.joinpath(*parts))

    def node(self, scope):
        """This host's own word on whose node it is."""
        (self.cfg / "wharf-runs" / "node").mkdir(exist_ok=True)
        (self.cfg / "wharf-runs" / "node" / "scope").write_text(scope + "\n")

    def checkout(self, *parts, bare=False, aside="aside"):
        """A repository under the projects folder with a worktree ASIDE beside it: its path."""
        top = self.projects.joinpath(*parts)
        src = self.t / "src" if bare else top
        src.mkdir(parents=True, exist_ok=True)
        self.git(src, "init", "-q")
        self.git(src, "commit", "-q", "--allow-empty", "-m", "one")
        if bare:
            self.git(self.t, "clone", "-q", "--bare", str(src), str(top))
        self.git(top, "worktree", "add", "-q", "--detach", str(self.projects / aside))
        return top

    def session(self, n, slug=None, numbered=False, transcript=True):
        """An ended session's temp folder, one file in it, and its transcript: the folder."""
        slug, s, base = slug or self.slug("shop"), sid(n), self.tmp / ("claude-%d" % UID)
        d = base / "s" / number(s) if numbered else base / slug / s
        (d / "notes").mkdir(parents=True)
        (d / "notes" / "a.txt").write_text("x" * 9000)
        if transcript:
            t = self.usr / ".claude" / "projects" / slug
            t.mkdir(parents=True, exist_ok=True)
            (t / (s + ".jsonl")).write_text("{}\n")
        return d

    def git(self, cwd, *args):
        r = subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"] + list(args),
                           cwd=cwd, capture_output=True, text=True, env=dict(clean_env(), GIT_CONFIG_GLOBAL=os.devnull))
        self.assertEqual(r.returncode, 0, r.stderr)

    # ---- the run
    def no_temp(self):
        """A hook that fails a run which lists anything of the temp root."""
        return shut("p.startswith(%r) or how == 'list' and (p + '/').startswith(%r)" % (str(self.tmp / ("claude-%d" % UID)), str(self.tmp) + "/"))

    def tree(self):
        return sorted((str(p), os.lstat(p).st_mtime_ns) for p in self.tmp.rglob("*"))

    def run_tool(self, *args, hook="", **env):
        e = clean_env()
        e.update(HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg), SCRATCH_TIDY_TMP=str(self.tmp), SCRATCH_TIDY_OS="Linux", T_HOOK=hook)
        for k, v in env.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        before = self.tree()
        r = subprocess.run([sys.executable, "-B", "-c", RUN, str(TOOL)] + list(args), env=e, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(self.tree(), before, "a dry pass changed the temp root")
        return r

    def passes(self, *args, **kw):
        """A run's counts, one tuple a pass: (open, fenced, unplaced) of the open one, (own,) of a scope's."""
        r = self.run_tool(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = []
        for line in r.stdout.splitlines():
            got = re.fullmatch(r"\S+ \S+ \S+ (?:open pass: open (\d+), fenced (\d+), unplaced (\d+)|a scope's own pass: own (\d+))"
                               r" \(dry: nothing is removed\)", line)
            self.assertTrue(got, line)
            out.append(tuple(int(g) for g in got.groups() if g is not None))
        return out


class Frame(Case):
    def test_both_layouts_are_counted_and_no_session_folder_is_opened(self):
        self.session(1)
        self.session(2, numbered=True)
        base = self.tmp / ("claude-%d" % UID)
        for d in (base / "bundled-skills", base / "s" / "12", base / self.slug("shop") / "memory", self.tmp / "review-x"):
            d.mkdir()   # nothing a session's folder is named like
        self.assertEqual(self.passes(hook=shut("re.match(%r + '/(s/[0-9]{12}|-[^/]*/)', p)" % re.escape(str(base)))), [(2, 0, 0)])

    def test_the_hook_sees_each_way_to_look(self):
        d = str(self.session(1))
        (self.tmp / "review-x").mkdir()
        for look in ("os.listdir(%r)" % d, "open(%r + '/notes/a.txt')" % d, "os.lstat(%r)" % d, "os.listdir(%r)" % str(self.tmp),
                     "os.listdir(%r + '/')" % str(self.tmp), "os.listdir(%r)" % str(self.tmp / "review-x"),
                     "__import__('pathlib').Path(%r, 'notes/a.txt').read_text()" % d):
            self.assertIn("AssertionError", self.run_tool(hook=self.no_temp() + "\n" + look).stderr, look)

    def test_it_has_no_way_to_remove(self):
        self.session(1)
        for flag in ("--apply", "--scheduled"):
            self.assertEqual(self.run_tool(flag).returncode, 2)

    def test_a_scratch_home_beside_the_real_temp_folder_is_refused(self):
        r = self.run_tool(SCRATCH_TIDY_TMP=None)
        self.assertEqual((r.returncode, r.stdout), (3, ""))
        self.assertIn("HOME is not this login's own", r.stderr)

    def test_a_mac_is_left_alone(self):
        self.session(1)
        r = self.run_tool(SCRATCH_TIDY_OS="Darwin", hook=self.no_temp())
        self.assertEqual((r.returncode, len(r.stdout.splitlines())), (0, 1), r.stderr)
        self.assertIn("Linux nodes only", r.stdout)

    def test_a_linked_project_folder_is_not_entered(self):
        d = self.session(1)
        self.assertEqual(self.passes(), [(1, 0, 0)])
        moved = self.t / "moved"
        os.rename(d.parent, moved)
        os.symlink(moved, d.parent)
        self.assertEqual(self.passes(hook=shut("how == 'list' and p in (%r, %r)" % (str(moved), str(d.parent)))), [(0, 0, 0)])


class _Scoped(Case):
    SECRET = {"confidential": True, "repos": ["hush"], "yard": "node-b", "berths": ["node-b"]}

    def scope(self, **kw):
        self.registry({"vault": dict(self.SECRET, **kw)}, ["hush"])

    def refused(self, code, **kw):
        """The run ends at CODE before it lists the temp root, and names nothing."""
        r = self.run_tool(hook=self.no_temp(), **kw)
        self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (code, "", 1), r.stderr)
        for word in ("vault", "hush", "aside"):
            self.assertNotIn(word, r.stderr)


class Fenced(_Scoped):

    def test_a_scopes_folders_are_counted_and_never_read_elsewhere(self):
        self.scope()
        for n, p in enumerate((("hush",), ("hush", "trees", "t"), ("hush-site",)), 1):
            self.session(n, self.slug(*p))
        self.session(4, self.slug("hush"), numbered=True)
        self.session(5, slug_of(self.tmp / ("claude-%d" % UID) / "s" / number(sid(4)) / "x"))
        self.session(6)
        # any listing of a fenced folder, in the temp root or among the transcripts, fails the run, as asking its size does
        self.assertEqual(self.passes(hook=shut("'hush' in p and (how == 'list' or p.startswith((%r, %r)))" % (
            str(self.tmp), str(self.usr)))), [(1, 3, 2)])

    def test_the_scopes_own_host_judges_them_and_names_no_scope(self):
        self.scope(yard="node-a")
        self.session(1, self.slug("hush"))
        self.session(2, self.slug("hush"), numbered=True)
        self.session(3)
        self.assertEqual(self.passes(), [(1, 2, 0), (2,)])
        self.assertEqual(self.passes("--scope", "vault"), [(2,)])
        r = self.run_tool()
        for word in ("vault", "hush", "shop"):
            self.assertNotIn(word, r.stdout + r.stderr)

    def test_a_scoped_run_only_where_the_scope_runs(self):
        self.scope()
        self.session(1, self.slug("hush"))
        for name in ("vault", "nosuch"):
            r = self.run_tool("--scope", name)
            self.assertEqual((r.returncode, r.stdout), (3, ""))
            self.assertNotIn(name, r.stderr)

    def test_a_nameless_folder_is_open_where_no_scope_runs(self):
        self.scope()
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(1, 0, 0)])

    def test_a_nameless_folder_is_nobodys_where_a_scope_runs_or_ran(self):
        self.scope(berths=["node-a"])
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(0, 0, 1), (0,)])
        self.scope()   # its berth moved, its transcripts did not
        (self.usr / ".claude" / "projects" / self.slug("hush")).mkdir()
        self.assertEqual(self.passes(), [(0, 0, 1)])

    def test_a_slug_that_names_no_open_repo_is_nameless(self):
        base = "claude-%d" % UID
        odd = [slug_of(self.tmp / n) for n in ("review-x", "claude-2026-review", base + "/tasks")] + ["-var-tmp-review-x", "-"]
        for n, slug in enumerate(odd, 1):
            self.session(n, slug)
        self.session(8, odd[0], numbered=True)
        self.session(9, slug_of(self.tmp / base / self.slug("shop") / sid(8) / "x"))   # inside another session's: that names the project
        self.scope(berths=["node-a"])
        self.assertEqual(self.passes(), [(1, 0, 6), (0,)])
        self.scope()
        self.assertEqual(self.passes(), [(7, 0, 0)])

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_a_confidential_checkout_git_refuses(self):
        """Its own records fence it, worktrees and all. Records that do not read stop the pass."""
        self.scope()
        top = self.checkout("hush")
        self.session(1, self.slug("aside"))
        self.session(2)
        for config in (None, "[broken\n"):   # git's own list, then its records
            if config:
                (top / ".git" / "config").write_text(config)
            self.assertEqual(self.passes(), [(1, 1, 0)])
            for shut_one in (top / ".git" / "worktrees" / "aside" / "gitdir", top / ".git" / "worktrees", top):
                os.chmod(shut_one, 0)
                self.refused(4)
                os.chmod(shut_one, 0o700)
        subprocess.run(["rm", "-rf", str(top)], check=True)
        top.mkdir()
        (top / ".git").write_text("gitdir: /nowhere\n")
        self.refused(4)

    def test_a_bare_clone_and_a_repo_inside_a_checkout(self):
        for repo, bare in (("hush", True), ("mono/hush", False)):
            with self.subTest(repo=repo):
                self.registry({"vault": dict(self.SECRET, repos=[repo])}, [repo])
                self.checkout(*repo.split("/")[:1], bare=bare)
                d = self.session(1, self.slug("aside"))
                self.assertEqual(self.passes(), [(0, 1, 0)])   # the worktree may hold a folder this checkout does not
                (self.projects / repo).mkdir(exist_ok=True)
                self.assertEqual(self.passes(), [(0, 1, 0)])
                self.empty(d.parent)

    @unittest.skipIf(UID == 0, "root reads every file")
    def test_records_that_do_not_read_where_git_does_not_answer(self):
        """A bare clone's, and those of the checkout the scope's repo lies in."""
        for repo, bare, at in (("hush", True, "."), ("mono/hush", False, ".git")):
            with self.subTest(repo=repo):
                self.registry({"vault": dict(self.SECRET, repos=[repo])}, [repo])
                top = self.checkout(repo.split("/")[0], bare=bare)
                (self.projects / repo).mkdir(exist_ok=True)
                d = self.session(1, self.slug("aside"))
                (top / at / "config").write_text("[broken\n")
                self.assertEqual(self.passes(), [(0, 1, 0)])
                for shut_one in (top / at / "worktrees" / "aside" / "gitdir", top / at / "worktrees"):
                    os.chmod(shut_one, 0)
                    self.refused(4)
                    os.chmod(shut_one, 0o700)
                self.empty(d.parent)

    def test_a_confidential_checkout_through_a_link(self):
        self.scope()
        real = self.t / "disk" / "quiet"
        real.mkdir(parents=True)
        os.symlink(real, self.projects / "hush")
        self.session(1, slug_of(real))
        self.assertEqual(self.passes(), [(0, 1, 0)])
        self.registry({"vault": dict(self.SECRET, repos=["hu*"])})   # the registry does not list it: nobody's, never open
        self.assertEqual(self.passes(), [(0, 0, 1)])

    def test_a_worktree_of_a_repo_the_registry_does_not_list(self):
        """Its path goes on from the open repo's. An entry that names the checkout by path fences it; what a glob takes is
        nobody's, in whatever state the repository is."""
        whole = lambda top: None
        states = {"whole": whole, "no HEAD": lambda top: (top / ".git" / "HEAD").unlink(),
                  "gone": lambda top: subprocess.run(["rm", "-rf", str(top)], check=True)}
        absolute = str(self.projects)
        rows = [("hush", "hush", whole, 1), ("hush", absolute + "/hush/", whole, 1)] + [
            (repo, entry, state, 0) for state in states.values() for repo, entry in (
                ("hush", "hu*"), ("mono/hush", "mono/*"), ("mono/hush", "mono*"), ("mono/a/hush", "*/hush"),
                ("mono/hush", "*hush"), ("mono/hush", "mono?hush"), ("hush", absolute + "/hu*"))]
        self.session(1)
        self.session(2, self.slug("shop-x"))
        for repo, entry, state, fenced in rows:
            with self.subTest(entry=entry, state=state):
                self.registry({"vault": dict(self.SECRET, repos=[entry])})
                top = self.checkout(*repo.split("/"), aside="shop-x")
                (top.parent / (top.name + "-fix")).mkdir()
                state(top)
                self.assertEqual(self.passes(), [(1, fenced, 1 - fenced)])
                self.empty()

    def test_an_open_repo_stays_open_beside_a_scopes(self):
        """git answers for the repository above a plain folder, and lists what a stale record names."""
        def plain():
            (self.checkout("shop", aside=os.path.join("shop", ".claude", "worktrees", "t")) / "hush").mkdir()
        def absent():
            self.checkout("shop")
        def linked():
            self.checkout("store", aside="shop")
        def cloned():
            self.checkout("shop")
            self.checkout("shop", "hush", aside="shop-y")
        def above():
            self.git(self.t, "init", "-q")
            (self.projects / "hush").mkdir()
        def named_like():
            self.checkout("shop", aside="hush-shop")
        def torn():
            (self.checkout("shop") / ".git" / "HEAD").unlink()
        def torn_round():
            torn()
            (self.projects / "shop" / "hush").mkdir()
        def stale():
            subprocess.run(["rm", "-rf", str(self.checkout("hush", aside="shop") and self.projects / "shop")], check=True)
            self.checkout("shop")
        self.session(1)
        self.session(2, self.slug("shop", ".claude", "worktrees", "t"))
        self.session(3, slug_of(self.tmp / ("claude-%d" % UID) / self.slug("shop") / sid(1) / "notes"))
        self.session(4, numbered=True)
        # not entry `shop/*`: by their text these slugs are all that scope's
        for left, entry in ((plain, "shop/hush"), (absent, "shop/hush"), (torn, "shop/hush"), (torn_round, "shop/hush"), (linked, "shop/hush"), (cloned, "shop/hush"), (above, "hush"),
                            (above, "hu*"), (named_like, "hu*"), (stale, "hush"), (stale, "hu*")):
            with self.subTest(left=left.__name__, entry=entry):
                self.registry({"vault": dict(self.SECRET, repos=[entry])})
                left()
                self.assertEqual(self.passes(), [(4, 0, 0)])
                self.empty(self.t / ".git")

    def test_an_open_repo_inside_a_repository_with_a_scopes(self):
        self.registry({"vault": dict(self.SECRET, repos=["work/hush"], yard="node-a")}, ["work/site"])
        self.git(self.projects, "init", "-q", "work")
        self.checkout("work", "site")
        self.session(1, self.slug("work", "site"))
        for make in (lambda: None, (self.projects / "work" / "hush").mkdir):
            make()
            self.assertEqual(self.passes(), [(1, 0, 0), (0,)])

    def test_a_scopes_worktree_in_an_open_repos_place(self):
        """Or beside the checkouts, its repository gone: never open, and a trace of the scope."""
        lent = os.path.join("shop", ".claude", "worktrees", "x")
        gone = lambda top: subprocess.run(["rm", "-rf", str(top)], check=True)
        for entry, aside, left in (("hu*", lent, None), ("hush", lent, gone),
                                   ("hu*", "pub", None), ("hush", "aside", gone)):
            with self.subTest(entry=entry, aside=aside):
                self.registry({"vault": dict(self.SECRET, repos=[entry])}, ["pub"])
                self.checkout("shop", aside=lent + "2")
                top = self.checkout("hush", aside=aside)
                if left:
                    left(top)
                made = [self.session(1, self.slug(aside)), self.session(2, self.slug(lent + "2")),
                        self.session(3, numbered=True, transcript=False)]
                self.assertEqual(self.passes(), [(1, 0, 2)])
                self.empty(*[made[0].parent, made[1].parent, made[2]])

    def test_an_open_repos_own_clone_is_no_trace(self):
        self.session(9, numbered=True, transcript=False)
        for entry, key, link, want in (("hush", "hush-site", False, (1, 0, 0)), ("hush", "hush-site", True, (0, 0, 1)),
                                       ("shop/hush", "shop", False, (0, 0, 1))):
            with self.subTest(entry=entry, link=link):
                self.registry({"vault": dict(self.SECRET, repos=[entry])}, [key])
                if link:
                    os.symlink(self.t, self.projects / key)
                else:
                    (self.projects / key / "hush").mkdir(parents=True)
                self.assertEqual(self.passes(), [want])
                self.empty()

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_a_torn_repository_round_a_scopes_plain_folder(self):
        self.registry({"vault": dict(self.SECRET, repos=["mono/hush"])})
        top = self.checkout("mono")
        (top / "hush").mkdir()
        os.chmod(top / ".git", 0)
        self.refused(4)
        os.chmod(top / ".git", 0o700)
        (top / ".git" / "HEAD").unlink()
        self.refused(4)

    def test_an_open_key_that_links_to_a_scopes_checkout(self):
        for entry, target, want in (("hush", "hush", (0, 2, 1)), ("hu*", "hush", (0, 1, 2)), ("hush", "shop-x", (0, 2, 1))):
            with self.subTest(entry=entry, target=target):
                self.registry({"vault": dict(self.SECRET, repos=[entry])}, ["pub"])
                self.checkout("hush", aside="shop-x")
                os.symlink(self.projects / target, self.projects / "pub")
                made = [self.session(1, self.slug("hush")), self.session(2, self.slug("shop-x")), self.session(3, self.slug("pub"))]
                self.assertEqual(self.passes(), [want])
                self.empty(*[d.parent for d in made])

    def test_a_repo_of_one_scope_inside_anothers(self):
        self.registry({"vault": dict(self.SECRET, repos=["mono"], yard="node-a"), "crypt": dict(self.SECRET, repos=["mono/hush"])}, ["mono"])
        self.checkout("mono")
        self.session(1, self.slug("mono"))
        self.session(2, self.slug("aside"))
        self.assertEqual(self.passes(), [(0, 2, 0), (2,)])

    def test_a_scopes_checkout_that_is_an_open_repos_worktree(self):
        self.scope()
        self.checkout("shop", aside="hush")
        self.session(1)
        self.session(2, self.slug("hush"))
        self.assertEqual(self.passes(), [(1, 1, 0)])

    def test_a_key_an_absolute_glob_takes(self):
        self.registry({"vault": dict(self.SECRET, repos=[str(self.projects) + "/hu*"])}, hush={"hosts": ["node-a"]})
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(0, 0, 1)])
        self.checkout("hush")
        self.session(1, self.slug("aside"))
        self.assertEqual(self.passes(), [(0, 1, 1)])

    def test_a_folder_that_goes_while_its_like_are_read(self):
        self.scope(repos=["hu*"])
        (self.projects / "hush-b").mkdir()
        self.session(9, numbered=True, transcript=False)
        gone = "real = m.listing\nm.listing = lambda p: ['hush-a'] + real(p) if p == %r else real(p)" % str(self.projects)
        self.assertEqual(self.passes(hook=gone), [(0, 0, 1)])

    def test_an_entry_that_is_no_path(self):
        for entry in ("hu\0sh", "hu\ud800sh"):
            self.scope(repos=[entry])
            self.refused(4)

    def test_a_scopes_clone_where_its_other_repo_had_a_worktree(self):
        self.scope(repos=["hu*"])
        top = self.checkout("hush", aside="hush-b")
        subprocess.run(["rm", "-rf", str(self.projects / "hush-b")], check=True)
        self.checkout("hush-b", aside="shop-z")
        self.session(1, self.slug("shop-z"))
        self.assertEqual((self.passes(), top.is_dir()), ([(0, 0, 1)], True))

    def test_a_slug_the_cli_cut(self):
        long = "shop-" + "x" * 230
        self.scope()
        self.checkout("hush", aside=long)
        self.session(1, self.slug(long)[:200] + "-1a2b3c")
        self.assertEqual(self.passes(), [(0, 1, 0)])

    def test_a_glob_from_the_root_never_lists_the_temp_folder(self):
        base = self.tmp / ("claude-%d" % UID)
        self.session(1)
        self.registry({"vault": dict(self.SECRET, repos=[str(self.t) + "/*/*/*/*/hush", str(self.t) + "/*/hush"])})
        self.assertEqual(self.passes(hook=shut("re.match(%r, p)" % (re.escape(str(base)) + "/[^/]+/."))), [(1, 0, 0)])

    def test_a_scopes_transcript_mirror(self):
        self.session(1, self.slug("transcripts", "hush"))
        for entry in ("hush", "hu*"):
            self.registry({"vault": dict(self.SECRET, repos=[entry])}, ["transcripts"])
            self.assertEqual(self.passes(), [(0, 1, 0)])
        self.registry({"vault": dict(self.SECRET, repos=["cl/*"])}, ["transcripts"])   # a bare star names no repo
        self.assertEqual(self.passes(), [(1, 0, 0)])

    def test_a_mirror_the_core_made_is_no_trace(self):
        (self.projects / "transcripts" / "hush").mkdir(parents=True)
        self.session(9, numbered=True, transcript=False)
        for entry in ("hush", "hu*"):
            self.registry({"vault": dict(self.SECRET, repos=[entry])})
            self.assertEqual(self.passes(), [(1, 0, 0)], entry)

    def test_a_worktree_that_is_gone_is_never_open(self):
        """Nor one whose long slug the CLI cut."""
        self.scope()
        top = self.checkout("hush")
        self.session(1, self.slug("aside"))
        self.session(2)
        self.git(top, "worktree", "move", str(self.projects / "aside"), str(self.projects / ("long" * 50)))
        self.session(3, self.slug("long" * 50)[:200] + "-1a2b3c")
        self.assertEqual(self.passes(), [(1, 1, 1)])   # the long one is listed still

    def test_an_open_checkout_that_links_above_the_projects_folder(self):
        self.registry({"vault": dict(self.SECRET, berths=["node-a"])}, ["hush", "dots"])
        os.symlink(self.t, self.projects / "dots")
        self.session(1, self.slug("aside"))
        self.session(2, self.slug("shopping"))   # shop's letters, not its name
        self.session(3)
        self.assertEqual(self.passes(), [(1, 0, 2), (0,)])

    def test_a_nameless_folder_on_the_scopes_own_host_is_the_scopes(self):
        self.scope(yard="node-a", berths=["node-a"])
        self.session(9, numbered=True, transcript=False)
        self.session(1, numbered=True)
        self.assertEqual(self.passes(), [(1, 1, 0), (1,)])

    def test_a_scope_with_no_berths_gets_no_pass_away_from_its_yard(self):
        self.registry({"vault": {"confidential": True, "repos": ["hush"], "yard": "node-b"}}, ["hush"])
        self.session(1, self.slug("hush"))
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(0, 1, 1)])
        self.assertEqual(self.run_tool("--scope", "vault").returncode, 3)

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_what_says_whose_a_nameless_folder_is_does_not_read(self):
        self.scope()
        self.session(9, numbered=True, transcript=False)
        projects = self.usr / ".claude" / "projects"
        os.chmod(projects, 0o300)
        self.assertEqual(self.passes(), [(0, 0, 1)])
        os.chmod(projects, 0o700)
        self.node("vault")
        os.chmod(self.cfg / "wharf-runs" / "node" / "scope", 0)
        self.refused(4)

    def test_a_repo_that_is_not_here_and_a_glob(self):
        self.scope(repos=["hu*", "/srv/far/"])
        self.session(1, self.slug("hush", "deep"))
        self.session(2, "-srv-far")
        self.session(3, self.slug("HUSH"))   # a disk that ignores case may give either
        self.assertEqual(self.passes(), [(0, 3, 0)])

    def test_a_projects_folder_that_is_a_link(self):
        self.scope()
        os.symlink(self.projects, self.t / "work")
        (self.cfg / "regatta" / "projects").write_text(str(self.t / "work") + "\n")
        self.session(1, self.slug("hush"))
        self.session(2, slug_of(self.t / "work" / "hush"))
        self.assertEqual(self.passes(), [(0, 2, 0)])

    def test_a_slug_two_scopes_claim_is_nobodys(self):
        self.registry({"vault": dict(self.SECRET, yard="node-a"), "crypt": dict(self.SECRET, yard="node-a")}, ["hush"])
        self.session(1, self.slug("hush"))
        self.assertEqual(self.passes(), [(0, 0, 1), (0,), (0,)])

    def test_a_torn_registry_stops_the_pass(self):
        self.session(1)
        torn = [{"confidential": True, "repos": "hush"}, {"confidential": "true", "repos": ["hush"]}, ["hush"]]
        for text in ["{"] + [json.dumps({"repos": {}, "scopes": {"vault": sc}}) for sc in torn]:
            (self.cfg / "wharf" / "repos.json").write_text(text)
            self.refused(5)
        deep = "\ndef deep(*a, **k):\n    raise RecursionError\nm.common.json = type('J', (), {'loads': deep})"
        r = self.run_tool(hook=self.no_temp() + deep)
        self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (5, "", 1), r.stderr)
        (self.cfg / "wharf" / "repos.json").unlink()
        self.assertEqual(self.passes(), [(1, 0, 0)])   # no registry, no scope
        for key, text in (("overlay", "x"), ("owner", "T"), ("guarded", "none"), ("log-dir", str(self.t / "log"))):
            (self.cfg / "regatta" / key).write_text(text + "\n")
        self.refused(5)


class Hosts(_Scoped):
    """Which hosts a scope uses, and which are its own."""

    def test_its_own_node_by_the_nodes_word(self):
        self.scope(berths=[])
        self.node("vault")
        self.session(9, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(0, 1, 0), (1,)])   # with no trace of the scope but the word
        self.session(1, self.slug("hush"))
        self.assertEqual(self.passes(), [(0, 2, 0), (2,)])

    def test_a_node_whose_scope_the_registry_lacks(self):
        self.node("vault")
        self.session(1, self.slug("hush"))
        self.refused(4)
        (self.cfg / "wharf" / "repos.json").unlink()
        self.refused(4)

    def test_a_shared_node_that_is_its_yard_is_not_its_own(self):
        self.node("")
        self.session(1, self.slug("hush"))
        self.session(9, numbered=True, transcript=False)
        spec = {k: v for k, v in dict(self.SECRET, yard="node-a").items() if k != "berths"}
        for sc in (spec, dict(spec, berths=["node-a"])):
            self.registry({"vault": sc}, ["hush"])
            self.assertEqual(self.passes(), [(0, 1, 1), (1,)])
        node = self.cfg / "wharf-runs" / "node"
        (node / "scope").unlink()   # a node from before the key
        (node / "clones").write_text("shop\n")
        self.assertEqual(self.passes(), [(0, 1, 1), (1,)])
        (node / "clones").unlink()
        self.registry({"vault": dict(spec, berths=["node-a"]), "crew": {"repos": ["shop"]}}, ["hush"])
        self.node("crew")   # an open scope's own
        self.assertEqual(self.passes(), [(0, 1, 1), (1,)])
        (node / "scope").unlink()   # a builder's config dir has no word on its node
        (self.cfg / "wharf-runs" / "host").write_text("node-a-codex\n")
        self.assertEqual(self.passes(), [(0, 1, 1), (1,)])

    def test_a_builder_users_row_is_its_hosts(self):
        (self.cfg / "wharf-runs" / "host").write_text("node-a-codex\n")
        self.scope(berths=["node-a"])
        self.session(1, self.slug("hush"))
        self.session(2, self.slug("hush"), numbered=True)   # the scope's transcripts place it, in its own pass alone
        self.assertEqual(self.passes(), [(0, 1, 1), (2,)])
        self.session(3, numbered=True)
        self.session(4, slug_of(self.tmp / ("claude-%d" % UID) / "s" / number(sid(3)) / "x") + self.slug("hush"))
        self.assertEqual(self.passes(), [(1, 2, 1), (3,)])   # a scope's slug inside an open session's folder

    def test_each_way_a_scope_may_have_been_here(self):
        """Each leaves a nameless folder unplaced, and gives the scope no pass here."""
        def trace():
            (self.tmp / ("claude-%d" % UID) / self.slug("hush")).mkdir()
        def unreached():
            (self.cfg / "wharf-runs" / "nodes" / "n1").mkdir(parents=True)
            (self.cfg / "wharf-runs" / "nodes" / "n1" / "scope").write_text("vault\n")
        ways = {"a node nobody reaches": unreached, "the repo's own hosts": lambda: self.registry({"vault": self.SECRET}, hush={"hosts": ["node-a"]}),
                "berths that are no list": lambda: self.scope(berths="node-a"),
                "a checkout": (self.projects / "hush").mkdir,
                "a checkout a glob takes": (self.projects / "hush-2").mkdir,
                "a checkout inside another": (self.projects / "mono" / "hush").mkdir,
                "a sibling of the checkout": (self.projects / "hush-copy").mkdir,
                "a sibling inside another": (self.projects / "mono" / "hush.git").mkdir,
                "a link a glob takes": lambda: os.symlink(self.t / "nowhere", self.projects / "hush-l"),
                "a sibling of a glob's inside another": (self.projects / "mono" / "hush-fix").mkdir,
                "a slug in the temp folder": trace}
        self.session(9, numbered=True, transcript=False)
        for way, make in ways.items():
            with self.subTest(way=way):
                repo = "mono/hush" if way.endswith("inside another") else "hush"
                repo = repo[:-2] + "*" if "glob" in way else repo
                self.registry({"vault": dict(self.SECRET, repos=[repo])}, [repo])
                (self.projects / "mono").mkdir()
                (self.projects / "hush.txt").write_text("a file is none")
                self.assertEqual(self.passes(), [(1, 0, 0)])
                make()
                self.assertEqual(self.passes(), [(0, 1 if way.startswith("a slug") else 0, 1)])
                self.empty()
                subprocess.run(["rm", "-rf", str(self.cfg / "wharf-runs" / "nodes")], check=True)

    def test_a_torn_login_registry_stops_the_pass(self):
        self.scope()
        (self.cfg / "lighthouse").mkdir()
        accounts, orca = self.cfg / "lighthouse" / "accounts.json", self.usr / ".claude" / "account-orca.json"
        for text in ("{", "[]", "{}", '{"accounts": null}', '{"accounts": {}}', '{"accounts": ["x"]}', '{"accounts": [{"home": 5}]}',
                     '{"accounts": [{"label": ["a"], "home": "/x"}]}'):
            accounts.write_text(text)
            self.refused(4)
        accounts.write_text('{"accounts": [{"label": "acct-b", "home": "/nowhere"}]}')
        self.assertEqual(self.passes(), [(0, 0, 0)])
        for text in ("{", "[]"):
            orca.write_text(text)
            self.refused(4)
        orca.write_text('{"_default": false, "_v": 2, "acct-c": {"home": "/nowhere"}}')
        self.assertEqual(self.passes(), [(0, 0, 0)])
        deep = "\ndef deep(*a, **k):\n    raise RecursionError\nm.logins.__globals__['json'] = type('J', (), {'loads': deep})"
        r = self.run_tool(hook=self.no_temp() + deep)   # how deep is too deep is each Python's own
        self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (4, "", 1), r.stderr)

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_what_this_login_may_not_enter(self):
        """A glob's link into it is a trace; a login's home or a checkout named by its path there stops the run."""
        shut_one = self.t / "shut"
        (shut_one / "x").mkdir(parents=True)
        (self.projects / "cl").mkdir()
        os.symlink(shut_one / "x", self.projects / "cl" / "theirs")
        self.session(1)
        self.session(9, numbered=True, transcript=False)
        os.chmod(shut_one, 0)
        for entry in ("cl/*", str(shut_one) + "/x*", str(shut_one) + "/*/x"):
            self.registry({"vault": dict(self.SECRET, repos=[entry])})
            self.assertEqual(self.passes(), [(1, 0, 1)], entry)
        self.registry({"vault": dict(self.SECRET, repos=[str(shut_one / "x")])})
        self.refused(4)
        self.registry({})
        (self.cfg / "lighthouse").mkdir()
        (self.cfg / "lighthouse" / "accounts.json").write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(shut_one / "h")}]}))
        self.refused(4)
        self.assertIn("a login's folder", self.run_tool().stderr)

    @unittest.skipIf(UID == 0, "root reads every file")
    def test_a_host_key_that_does_not_read_stops_the_pass(self):
        os.chmod(self.cfg / "wharf-runs" / "host", 0)
        self.refused(4)

    def test_an_open_repos_numbered_sessions_on_the_scopes_own_host(self):
        self.scope(yard="node-a", berths=["node-a"])
        self.session(1, numbered=True)
        self.session(2, slug_of(self.tmp / ("claude-%d" % UID) / "s" / number(sid(1)) / "x"), numbered=True)   # inside the first's
        self.session(3, numbered=True, transcript=False)
        self.assertEqual(self.passes(), [(2, 1, 0), (1,)])
        (self.usr / ".claude" / "projects" / self.slug("shop") / sid(3)).mkdir()   # as Remote Control files one
        self.assertEqual(self.passes(), [(3, 0, 0), (0,)])

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_a_transcript_folder_that_does_not_list_places_nobody(self):
        self.scope(yard="node-a", berths=["node-a"])
        self.session(1, numbered=True)
        folder = self.usr / ".claude" / "projects" / self.slug("shop")
        os.chmod(folder, 0)
        self.assertEqual(self.passes(), [(0, 0, 1), (0,)])
        os.chmod(folder, 0o700)


if __name__ == "__main__":
    unittest.main()
