#!/usr/bin/env python3
"""scratch-tidy's cases. Run by test_scratch_tidy.sh. Every case runs the real tool as a process against a scratch temp
root (SCRATCH_TIDY_TMP), HOME and config dir, so none reads anything of the machine's, and each run is held to have left
the temp root as it was. A file's ctime cannot be set back, so ages are made the other way: the tool's `time.time` is hours
ahead. Every name is synthetic."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
TOOL = MOD / "libexec" / "scratch-tidy"
UID = os.getuid()
HOUR = 3600
DROP = ("CLAUDE", "REGATTA", "AUTOFINISH", "HEADROOM", "DISPATCH", "ACCOUNT", "SCRATCH_TIDY", "GIT_")
# The tool on a clock T_AHEAD seconds on, with a case's own hook run on its module first
RUN = """
import importlib.machinery, importlib.util, os, sys, time
real, ahead = time.time, float(os.environ["T_AHEAD"])
time.time = lambda: real() + ahead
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


def entry_as(name, **kw):
    """A hook under which the walk sees the entry NAME with each attribute of KW as its expression gives it, ST the real lstat."""
    return ("real = os.scandir\nclass St:\n    def __init__(s, st): s.st = st\n    def __getattr__(s, k):\n"
            "        return eval(as_if[k], {'m': m, 'st': s.st}) if k in as_if else getattr(s.st, k)\n"
            "class E:\n    def __init__(s, e): s.e, s.name = e, e.name\n    def stat(s, **k):\n"
            "        st = s.e.stat(**k)\n        return St(st) if s.name == %r else st\n"
            "class It:\n    def __init__(s, p): s.i = real(p)\n    def __enter__(s): return (E(e) for e in s.i)\n"
            "    def __exit__(s, *a): s.i.close()\nm.os.scandir, as_if = It, %r" % (name, kw))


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

    def run_tool(self, *args, hook="", ahead=48 * HOUR, **env):
        e = clean_env()
        e.update(HOME=str(self.usr), REGATTA_CONFIG=str(self.cfg), SCRATCH_TIDY_TMP=str(self.tmp), SCRATCH_TIDY_OS="Linux", T_HOOK=hook,
                 T_AHEAD=str(ahead))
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
                               r"; would clear \d+, [\d.]+ GB, and trim \d+, [\d.]+ GB; git roots that stand \d+, [\d.]+ GB; kept \d+"
                               r"(?: \([a-z0-9, ]+\))?(?:; not whole: its time ran out)? \(dry: nothing is removed\)", line)
            self.assertTrue(got, line)
            out.append(tuple(int(g) for g in got.groups() if g is not None))
        return out

    def judged(self, **kw):
        """The open pass's counts."""
        r = self.run_tool("--json", **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)[0]

    def keeps(self, why, **kw):
        """The open pass would clear nothing, and says WHY once."""
        res = self.judged(**kw)
        self.assertEqual((res["kept"], res["cleared"], res["trimmed"]), ({why: 1}, 0, 0), res)
        return res

    def takes(self, **kw):
        """It would clear the one folder there is, whole."""
        res = self.judged(**kw)
        self.assertEqual((res["kept"], res["cleared"], res["trimmed"]), ({}, 1, 0), res)
        return res


class Frame(Case):
    def test_both_layouts_are_counted(self):
        self.session(1)
        self.session(2, numbered=True)
        base = self.tmp / ("claude-%d" % UID)
        for d in (base / "bundled-skills", base / "s" / "12", base / self.slug("shop") / "memory", self.tmp / "review-x"):
            d.mkdir()   # nothing a session's folder is named like
        self.assertEqual(self.passes(), [(2, 0, 0)])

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
        r = self.run_tool("--json", SCRATCH_TIDY_OS="Darwin", hook=self.no_temp())
        self.assertEqual((r.returncode, json.loads(r.stdout)), (0, []))

    def test_a_linked_project_folder_is_not_entered(self):
        d = self.session(1)
        self.assertEqual(self.passes(), [(1, 0, 0)])
        moved = self.t / "moved"
        os.rename(d.parent, moved)
        os.symlink(moved, d.parent)
        self.assertEqual(self.passes(hook=shut("how == 'list' and p in (%r, %r)" % (str(moved), str(d.parent)))), [(0, 0, 0)])


def disk(*paths):
    return sum(os.lstat(p).st_blocks * 512 for p in paths)


class Judged(Case):
    def test_dry_by_default_with_one_line_and_no_record(self):
        d = self.session(1)
        r = self.run_tool()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertRegex(r.stdout, r"^\S+ \S+ \S+ open pass: open 1, fenced 0, unplaced 0; would clear 1, 0\.00 GB, and trim 0, 0\.00 GB; "
                                   r"git roots that stand 0, 0\.00 GB; kept 0 \(dry: nothing is removed\)\n$")
        self.assertEqual((d.exists(), sorted(p.name for p in self.usr.iterdir())), (True, [".claude"]))

    def test_the_bytes_and_the_folders_that_go(self):
        d = self.session(1)
        everything = (d, d / "notes", d / "notes" / "a.txt")
        self.assertEqual(self.takes()["cleared_bytes"], disk(*everything))
        (d / "deep" / "c" / ".git").mkdir(parents=True)   # what leads to a root stands with it
        (d / "deep" / "c" / "f").write_text("x" * 5000)
        os.link(d / "notes" / "a.txt", self.t / "other")   # half of it is another name's
        res = self.judged()
        self.assertEqual((res["cleared"], res["trimmed"], res["kept"]), (0, 1, {}))
        self.assertEqual(res["trimmed_bytes"], disk(d / "notes") + disk(d / "notes" / "a.txt") // 2)
        self.assertEqual((res["roots"], res["roots_bytes"]), (1, disk(d / "deep" / "c", d / "deep" / "c" / ".git", d / "deep" / "c" / "f")))
        shutil.rmtree(d / "notes")
        self.assertEqual(self.keeps("roots")["roots"], 1)

    def test_each_shape_of_a_git_root(self):
        def bare(at):
            for n in ("HEAD", "objects", "refs"):
                (at / n).mkdir(parents=True)
        def nested(at):
            (at / ".git").mkdir(parents=True)
            bare(at / "sub" / ".git")
        def linked(at):
            at.mkdir()
            os.symlink(self.t / "nowhere", at / ".git")
        def named(at):
            at.mkdir()
            (at / ".git").write_text("gitdir: /nowhere\n")
        for n, make in enumerate((lambda at: (at / ".git").mkdir(parents=True), named, linked, bare, nested), 1):
            with self.subTest(shape=n):
                d = self.session(n)
                make(d / "r")
                res = self.judged()
                self.assertEqual((res["trimmed"], res["roots"], res["cleared"]), (1, 1, 0), res)
                shutil.rmtree(d)
        d = self.session(9)
        (d / ".git").mkdir()   # the session's folder itself: all of it stands
        self.assertEqual(self.keeps("roots")["roots"], 1)
        shutil.rmtree(d)
        (self.session(10) / "r" / "HEAD").mkdir(parents=True)   # no repository, only a name of one's
        self.takes()

    def test_a_file_newer_than_the_age(self):
        self.session(1)
        self.keeps("fresh", ahead=11 * HOUR)
        self.takes(ahead=13 * HOUR)

    def test_a_copy_with_old_times_is_as_new_as_the_copy(self):
        d = self.session(1)
        for p in (d / "notes" / "a.txt", d / "notes", d):
            os.utime(p, (1, 1))
        self.keeps("fresh", ahead=0)

    def test_a_file_dated_later_than_now(self):
        """Its mtime says nothing: the ctime stands in."""
        d = self.session(1)
        for names in (1, 2):
            os.utime(d / "notes" / "a.txt", (2000000000, 2000000000))
            self.keeps("fresh", ahead=11 * HOUR)
            self.takes(ahead=13 * HOUR)
            os.link(d / "notes" / "a.txt", self.t / ("other%d" % names))

    def test_hard_links_do_not_keep_each_other_fresh(self):
        """Another name made or removed moves a file's ctime: here one as the walk starts, 48 h after the folders. The last name left
        reads as changed then, a limit the header states."""
        a, shared = self.session(1), self.projects / "shared"
        shared.write_text("x")
        os.link(shared, a / "x")
        now = "m.time.time()"
        self.keeps("fresh", hook=entry_as("a.txt", st_ctime=now))
        self.takes(hook=entry_as("x", st_ctime=now))
        shared.unlink()
        self.keeps("fresh", hook=entry_as("x", st_ctime=now))

    def test_a_fresh_folders_git_roots_count(self):
        d = self.session(1)
        (d / "c" / ".git").mkdir(parents=True)
        self.assertEqual((self.keeps("fresh", ahead=0)["roots"], self.judged()["trimmed"]), (1, 1))

    @unittest.skipUnless(getattr(os, "O_NOATIME", 0), "no O_NOATIME here")
    def test_access_times_stand(self):
        """Read as the tool ends, since the case's own look would move them."""
        self.session(1, numbered=True, transcript=False)
        d = self.session(2)
        (d / "c" / ".git").mkdir(parents=True)
        look = ("import atexit, sys\nfrom pathlib import Path\nroot = Path(%r)\npaths = [p for p in [root] + sorted(root.rglob('*'))]\n"
                "for p in paths:\n    os.utime(p, ns=(10 ** 18, os.lstat(p).st_mtime_ns))\n"
                "atexit.register(lambda: print([str(p) for p in paths if os.lstat(p).st_atime_ns != 10 ** 18], file=sys.stderr))" % str(self.tmp))
        for sc in ({}, {"vault": {"confidential": True, "repos": ["hush"], "yard": "node-b", "berths": []}}):   # one that asks for traces
            self.registry(sc)
            r = self.run_tool(hook=look)
            self.assertEqual((r.returncode, r.stderr), (0, "[]\n"))
            self.assertIn("would clear 1, 0.00 GB, and trim 1,", r.stdout)

    def test_the_age_is_the_live_limit(self):
        self.session(1)
        key = self.cfg / "wharf-runs" / "scratch-age"
        key.write_text("72\n")
        self.keeps("fresh")
        for bad in ("soon\n", "1\n", "721\n", "12 24\n", "1" * 5000):
            key.write_text(bad)
            r = self.run_tool(hook=self.no_temp())
            self.assertEqual((r.returncode, r.stdout), (2, ""), bad)
            self.assertEqual(self.run_tool("--limit", "wharf-runs/scratch-age").returncode, 2)
        key.write_text("24\n")
        for name in ("wharf-runs/scratch-age", "scratch-age"):
            self.assertEqual(self.run_tool("--limit", name, SCRATCH_TIDY_OS="Darwin").stdout, "24\n")
        self.assertEqual(self.run_tool("--limit", "scratch-root-age").returncode, 2)
        self.takes()
        live = self.cfg / "live" / "wharf-runs" / "scratch-age"   # what `regatta limit set` writes wins
        live.parent.mkdir(parents=True)
        live.write_text("72\n")
        self.keeps("fresh")

    @unittest.skipIf(UID == 0, "root reads every folder")
    def test_an_unreadable_folder(self):
        d = self.session(1)
        (d / "c" / ".git").mkdir(parents=True)
        os.chmod(d / "notes", 0)
        self.assertEqual(self.keeps("unreadable")["roots"], 1)
        self.keeps("unreadable", ahead=0)   # said before `fresh`, which passes by itself

    def test_a_tree_deeper_than_a_path_may_be_long(self):
        d = self.session(1)
        at, size = os.open(d, os.O_RDONLY), disk(d, d / "notes", d / "notes" / "a.txt")
        self.addCleanup(lambda: os.close(at))
        for _ in range(45):
            os.mkdir("x" * 100, dir_fd=at)
            to = os.open("x" * 100, os.O_RDONLY, dir_fd=at)
            os.close(at)
            at = to
            size += os.fstat(at).st_blocks * 512
        self.tree = lambda: None   # its own look goes by whole paths
        self.assertEqual(self.takes()["cleared_bytes"], size)
        os.mkdir(".git", dir_fd=at)
        res = self.judged()
        self.assertEqual((res["trimmed"], res["roots"], res["kept"]), (1, 1, {}))

    def test_an_entry_that_does_not_stat(self):
        """Went since it was listed, or a mount that is dead: what stands beside it counts all the same."""
        d = self.session(1)
        (d / "c" / ".git").mkdir(parents=True)
        (d / "gone").write_text("x")
        for code, why in (("ENOENT", "fresh"), ("ENOTCONN", "unreadable")):
            fail = "(_ for _ in ()).throw(OSError(m.errno.%s, 'x'))" % code
            hook = entry_as("gone", st_mode="0").replace("return St(st) if s.name == 'gone' else st", "return %s if s.name == 'gone' else st" % fail)
            self.assertIn(code, hook)
            self.assertEqual(self.keeps(why, hook=hook)["roots"], 1)

    def test_a_folder_that_is_a_link_or_none(self):
        d = self.session(1)
        real = self.t / "elsewhere"
        os.rename(d, real)
        os.symlink(real, d)
        self.keeps("link", hook=shut("p.startswith(%r) or how == 'list' and p == %r" % (str(real), str(d))))
        d.unlink()
        d.write_text("x")
        self.keeps("file")

    def test_a_link_inside_is_not_followed(self):
        d, out = self.session(1), self.t / "outside"
        (out / ".git").mkdir(parents=True)
        os.symlink(out, d / "to")
        self.assertEqual(self.takes(hook=shut("p.startswith(%r) or how == 'list' and p == %r" % (str(out), str(d / "to"))))["roots"], 0)

    def test_the_folders_above_the_sessions(self):
        base = self.tmp / ("claude-%d" % UID)
        d = self.session(1)
        os.rename(d.parent, self.t / "moved")
        os.symlink(self.t / "moved", d.parent)
        self.keeps("link")
        d.parent.unlink()
        if UID:
            os.chmod(base / "s", 0)
            self.keeps("unreadable")
            os.chmod(base / "s", 0o700)
        os.rename(base, self.t / "base")
        os.symlink(self.t / "base", base)
        self.keeps("link")
        base.unlink()
        self.assertEqual(self.judged()["kept"], {})

    def test_another_filesystem_and_another_users(self):
        d = self.session(1)
        for name in ("a.txt", "notes"):
            closed = shut("how == 'list' and p == %r" % str(d / name)) + "\n"
            self.keeps("mount", hook=closed + entry_as(name, st_dev="st.st_dev + 1", st_uid="st.st_uid + 1"))
            self.keeps("foreign", hook=closed + entry_as(name, st_uid="st.st_uid + 1"))

    def test_a_folder_that_changes_as_it_is_read(self):
        """Another in its place is not read for it, and one that went leaves the folder fresh."""
        d, other = self.session(1), self.t / "other"
        (other / ".git").mkdir(parents=True)
        for to in (other, self.t / "gone"):
            hook = "real = os.open\nm.os.open = lambda p, *a, **k: real(%r if p == %r else p, *a, **k)" % (str(to), str(d / "notes"))
            self.assertEqual(self.keeps("fresh", hook=hook)["roots"], 0)
        link, plain = self.t / "link", self.t / "plain"   # a link or a file in its place
        os.symlink(other, link)
        plain.write_text("x")
        for to in (link, plain):
            self.keeps("fresh", hook="real = os.open\nm.os.open = lambda p, *a, **k: real(%r if p == %r else p, *a, **k)" % (str(to), str(d / "notes")))

    def test_the_pass_runs_out_of_time(self):
        self.session(1)
        self.assertIs(self.keeps("time", hook="m.PASS_S = -1")["whole"], False)
        self.assertIn("kept 1 (time 1); not whole: its time ran out", self.run_tool(hook="m.PASS_S = -1").stdout)
        self.assertIs(self.judged()["whole"], True)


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
        # any listing of a fenced folder, in the temp root or among the transcripts, fails the run, as asking its size does;
        # so does a look at an unplaced one, while the open repo's is walked
        self.assertEqual(self.passes(hook=shut("'hush' in p and (how == 'list' or p.startswith((%r, %r))) or p.startswith(%r) and %r in p" % (
            str(self.tmp), str(self.usr), str(self.tmp), number(sid(4))))), [(1, 3, 2)])
        self.assertEqual(self.judged()["cleared"], 1)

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
        numbers = self.tmp / ("claude-%d" % UID) / "s"
        os.rename(numbers, self.t / "s")
        os.symlink(self.t / "s", numbers)
        self.assertEqual([p["kept"] for p in json.loads(self.run_tool("--json").stdout)], [{"fenced": 1, "link": 1}, {}])   # said once
        self.assertEqual(json.loads(self.run_tool("--scope", "vault", "--json").stdout)[0]["kept"], {"link": 1})   # by the one pass there is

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

    def test_a_globs_worktree_wherever_it_stands(self):
        """In the open repo's worktrees home at any depth, straight under its `.claude`, in an open session's folder; and through a
        checkout that is a link."""
        base = self.tmp / ("claude-%d" % UID)
        inside, numbered = [os.path.relpath(base / d / "w", self.projects) for d in (self.slug("shop") + "/" + sid(8), "s/" + number(sid(8)))]
        for aside in (os.path.join("shop", ".claude", "worktrees", "x", "y"), os.path.join("shop", ".claude", "z"), inside, numbered):
            for entry, link in (("hu*", False), ("hu*", True), (str(self.projects) + "/hu*", False)):
                with self.subTest(aside=aside, entry=entry, link=link):
                    self.registry({"vault": dict(self.SECRET, repos=[entry])})
                    disk = self.t / "disk"
                    disk.mkdir()
                    if link:
                        os.symlink(disk, self.projects / "hush")
                    self.checkout("hush", aside=aside)
                    d, host = self.session(1, slug_of(os.path.normpath(self.projects / aside))), aside in (inside, numbered)
                    if host:   # session 8's own folder is open
                        self.session(8, numbered=aside == numbered)
                    self.assertEqual(self.passes(), [(int(host), 0, 1)])
                    if not link:   # an open key that links to the scope's checkout
                        self.registry({"vault": dict(self.SECRET, repos=[entry])}, ["pub"])
                        os.symlink(self.projects / "hush", self.projects / "pub")
                        self.assertEqual(self.passes(), [(int(host), 0, 1)])
                    self.empty(disk, d.parent, base / self.slug("shop"), base / "s", self.usr / ".claude" / "projects" / self.slug("shop"))

    def test_a_record_left_for_an_open_repos_path(self):
        """Nothing stands there: the scope's worktree is gone, not the open repo's clone."""
        for entry, want in (("hush", (0, 1, 0)), ("hu*", (0, 0, 1))):
            with self.subTest(entry=entry):
                self.registry({"vault": dict(self.SECRET, repos=[entry])}, ["pub"])
                self.checkout("hush", aside="pub")
                subprocess.run(["rm", "-rf", str(self.projects / "pub")], check=True)
                d = self.session(1, self.slug("pub"))
                self.assertEqual(self.passes(), [want])
                self.empty(d.parent)

    def test_a_relative_gitdir_behind_a_link(self):
        self.registry({"vault": dict(self.SECRET, repos=["hush"])}, ["pub"])
        real = self.t / "disk" / "deep" / "w"
        real.mkdir(parents=True)
        (real / ".git").write_text("gitdir: ../../../projects/hush/.git/worktrees/w\n")   # its repository is gone
        os.symlink(real, self.projects / "pub")
        self.session(1, self.slug("pub"))
        self.assertEqual(self.passes(), [(0, 0, 1)])

    def test_git_and_its_files_are_left_alone_in_the_temp_folder(self):
        """A stand-in `git` first on PATH writes down each call. Checkouts, a scope's and an open repo's, link into it, or are
        worktrees of a repository there. One an entry names by its path stops the run."""
        seen, tools = self.t / "calls", self.t / "tools"
        tools.mkdir()
        (tools / "git").write_text("#!%s\nimport json, os, sys\nopen(%r, 'a').write(json.dumps([os.getcwd()] + sys.argv[1:] + "
                                   "[v for k, v in os.environ.items() if k.startswith('GIT_')]) + '\\n')\n"
                                   "os.execv(%r, ['git'] + sys.argv[1:])\n" % (sys.executable, str(seen), shutil.which("git")))
        (tools / "git").chmod(0o755)
        self.registry({"vault": dict(self.SECRET, repos=["hush", "hu*", "qu*"])}, ["pub"])
        d = self.session(1)
        for name in ("a", "b"):
            (d / name).mkdir()
            self.git(d / name, "init", "-q")
        self.git(d / "a", "commit", "-q", "--allow-empty", "-m", "one")
        self.git(d / "a", "worktree", "add", "-q", "--detach", str(d / "w"))
        self.git(d / "a", "worktree", "add", "-q", "--detach", str(self.projects / "hulk"))
        self.git(self.projects, "init", "-q", "--separate-git-dir", str(d / "store"), "hull")
        self.git(d, "init", "-q", "--bare", "e.git")
        for name in ("a", "b"):   # git there would run what the repository names
            with open(d / name / ".git" / "config", "a") as f:
                f.write('[core]\n\tfsmonitor = "touch %s"\n' % (self.t / "marker"))
        for name, to in (("quiet", "a"), ("quiet-w", "w"), ("quill", "e.git"), ("pub", "w")):
            os.symlink(d / to, self.projects / name)
        self.checkout("hush")
        # an open of anything but a folder there, by the tool itself, fails the run
        hook = ("import sys\ndef opened(e, a):\n    if e == 'open' and isinstance(a[0], str) and not (a[2] or 0) & os.O_DIRECTORY:\n"
                "        assert not os.path.realpath(a[0]).startswith(%r), a\nsys.addaudithook(opened)" % (str(self.tmp) + "/"))
        path = "%s:%s" % (tools, os.environ["PATH"])
        res = self.judged(hook=hook, PATH=path)
        self.assertEqual((res["trimmed"], res["roots"]), (1, 5), res)
        for name in ("quiet", "quill", "hulk", "hull", "hulk/sub"):
            (self.projects / "hulk" / "sub").mkdir(exist_ok=True)
            self.registry({"vault": dict(self.SECRET, repos=["hush", name])}, ["pub"])
            r = self.run_tool(hook=hook, PATH=path)
            self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (4, "", 1), (name, r.stderr))
        self.assertFalse((self.t / "marker").exists())
        calls = [json.loads(l) for l in seen.read_text().splitlines()]
        self.assertTrue(calls)
        for word in [w for c in calls for w in c]:
            self.assertNotIn(str(self.tmp), os.path.realpath(word) + word)

    def test_an_open_path_that_links_into_the_temp_folder(self):
        """What stands there may be the scope's worktree: with a scope about, a session named by that path is not open."""
        d = self.session(1)
        self.session(2, self.slug("pub"))
        self.session(3, self.slug("shop", ".claude", "worktrees", "x"))
        for repos, want in (([], (3, 0, 0)), (["hu*"], (1, 0, 2))):
            self.registry({"vault": dict(self.SECRET, repos=repos)} if repos else {}, ["pub"])
            if repos:
                self.checkout("hush", aside=d / "w")
                (self.projects / "shop" / ".claude" / "worktrees").mkdir(parents=True)
                for at in (self.projects / "pub", self.projects / "shop" / ".claude" / "worktrees" / "x"):
                    os.symlink(d / "w", at)
            self.assertEqual(self.passes(), [want])

    def test_an_open_path_whose_repository_may_be_in_the_temp_folder(self):
        """Its `.git` is a link there, or names a clone there, or it is a link there: none is read, so whose the worktree is is
        not known, though the scope left no other trace."""
        for left in ("a link", "a clone", "a worktree", "a folder"):
            for trace in (False, True):
                with self.subTest(left=left, trace=trace):
                    d = self.session(1)
                    self.registry({"vault": self.SECRET}, ["pub"])
                    slug = self.slug(*(("shop", ".claude", "worktrees", "x") if left in ("a worktree", "a folder") else ("pub",)))
                    self.session(2, slug)
                    self.session(3, slug, numbered=True)
                    self.session(4, numbered=True, transcript=False)
                    if trace:
                        (self.projects / "hush-old").mkdir()
                    named = "gitdir: %s/.git/worktrees/pub\n" % (self.projects / "hush")
                    if left == "a link":
                        (d / "dot").write_text(named)
                        (self.projects / "pub").mkdir()
                        os.symlink(d / "dot", self.projects / "pub" / ".git")
                    elif left == "a clone":
                        self.git(d, "init", "-q", "r")
                        self.git(d / "r", "commit", "-q", "--allow-empty", "-m", "one")
                        self.git(d / "r", "worktree", "add", "-q", "--detach", str(self.projects / "pub"))
                    else:
                        (d / "w").mkdir()
                        if left == "a worktree":
                            (d / "w" / ".git").write_text(named)
                        (self.projects / "shop" / ".claude" / "worktrees").mkdir(parents=True)
                        os.symlink(d / "w", self.projects / "shop" / ".claude" / "worktrees" / "x")
                    self.assertEqual(self.passes(), [(1, 0, 3)])
                    # on a scope's own host they are its, unless another scope is registered
                    here, other = dict(self.SECRET, yard="node-a", berths=["node-a"]), dict(self.SECRET, repos=["mute"])
                    self.registry({"vault": here}, ["pub"])
                    self.assertEqual(self.passes(), [(1, 3, 0), (3,)])
                    self.registry({"vault": here, "crypt": other}, ["pub"])
                    self.assertEqual(self.passes(), [(1, 0, 3), (0,)])
                    self.registry({}, ["pub"])   # where no scope is, it is nobody's to hide
                    self.assertEqual(self.passes(), [(4, 0, 0)])
                    self.empty(self.tmp / ("claude-%d" % UID), self.usr / ".claude" / "projects")

    def test_an_open_checkout_whose_git_file_is_damaged(self):
        self.session(1)
        (self.projects / "pub").mkdir()
        (self.projects / "pub" / ".git").write_text("gitdir: /x\0y\n")
        for scopes in ({}, {"vault": self.SECRET}):
            self.registry(scopes, ["pub"])
            self.assertEqual(self.passes(), [(1, 0, 0)])

    def test_an_absent_open_path_below_a_repository_in_the_temp_folder(self):
        """It has no `.git` of its own, so one above it says nothing of it."""
        for trace in (False, True):
            d = self.session(1)
            self.session(2)
            (d / "dot").mkdir()
            os.symlink(d / "dot", self.projects / ".git")
            self.registry({"vault": self.SECRET}, ["pub"])
            if trace:
                (self.projects / "hush-old").mkdir()
            self.assertEqual(self.passes(), [(2, 0, 0)])
            self.empty(self.tmp / ("claude-%d" % UID))

    @unittest.skipIf(os.getuid() == 0, "root reads every folder")
    def test_a_glob_through_a_link_into_a_closed_folder(self):
        """What does not say whether it is there counts as a trace, so a folder that names no project stays."""
        shut = self.tmp / "priv"
        (shut / "sub").mkdir(parents=True)
        os.symlink(shut / "sub", self.projects / "mono")
        self.session(1)
        self.session(9, numbered=True, transcript=False)
        self.registry({"vault": dict(self.SECRET, repos=["mono/hu*"])})
        for mode in (0o700, 0):
            shut.chmod(mode)
            self.addCleanup(shut.chmod, 0o700)
            self.tree = lambda: None   # its own look would not read it
            self.assertEqual(self.passes(), [(1, 0, 1)])

    def test_a_link_to_every_sessions_folder(self):
        """One in the projects folder to the temp folder, or to the login's own in it, takes nothing from the open pass."""
        base = self.tmp / ("claude-%d" % UID)
        d = self.session(1)
        self.session(2, slug_of(d / "notes"))
        self.scope()
        for to in (self.tmp, base):
            (self.projects / "hush-old").mkdir()
            os.symlink(to, self.projects / "scratch")
            self.assertEqual(self.passes(), [(2, 0, 0)])
            self.empty()

    def test_a_link_that_hides_no_checkout(self):
        """With no trace of the scope: to a folder above the sessions, a plain file, or a folder whose name theirs goes on from. One
        that dangles may have led to a worktree."""
        d = self.session(1)
        self.session(2, slug_of(d / "notes"))
        self.session(3, numbered=True, transcript=False)
        (self.tmp / "build.log").write_text("x")
        (self.tmp / "claude").mkdir()
        self.registry({"vault": self.SECRET})
        for to, want in ((self.tmp, (3, 0, 0)), (d.parent.parent, (3, 0, 0)), (self.tmp / "build.log", (3, 0, 0)),
                         (self.tmp / "gone", (2, 0, 1)), (self.tmp / "claude", (2, 0, 1))):
            with self.subTest(to=to.name):
                os.symlink(to, self.projects / "scratch")
                self.assertEqual(self.passes(), [want])
                self.empty()

    def test_a_glob_through_a_link_lists_no_folder_in_the_temp_folder(self):
        d = self.session(1)
        os.symlink(d / "notes", self.projects / "mono")
        self.session(9, numbered=True, transcript=False)
        for yard, want in (("node-b", [(1, 0, 1)]), ("node-a", [(1, 1, 0), (1,)])):
            self.registry({"vault": dict(self.SECRET, repos=["mono/hu*"], yard=yard)})
            hook = "real = m.listing\ndef listing(p):\n    assert not os.path.realpath(p).startswith(%r), p\n    return real(p)\nm.listing = listing" % str(self.tmp)
            self.assertEqual(self.passes(hook=hook), want)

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
        walk = "m.walk = lambda *a: m.Verdict('fresh', 0, 0, 0)\n"
        self.assertEqual(self.passes(hook=walk + shut("re.match(%r, p)" % (re.escape(str(base)) + "/[^/]+/."))), [(1, 0, 0)])
        self.session(9, numbered=True, transcript=False)   # nor is the temp folder itself a trace of the scope
        self.registry({"vault": dict(self.SECRET, repos=[str(self.tmp) + "/*"])})
        self.assertEqual(self.passes(), [(2, 0, 0)])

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
